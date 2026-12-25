"""Admin and public APIs for sold-property showcase and client feedback."""
from __future__ import annotations

import os
import random
from datetime import datetime, timedelta, timezone
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Header, Request, Response
from gridfs.errors import NoFile
from motor.motor_asyncio import AsyncIOMotorGridFSBucket
from pydantic import BaseModel, Field, StrictBool, field_validator

import auth as auth_utils
import db
from models import new_id, now_iso

router = APIRouter(prefix="/api", tags=["showcase"])

admin_guard = auth_utils.require_roles("admin")
VIDEO_MAX_BYTES = 100 * 1024 * 1024
VIDEO_CHUNK_BYTES = 3 * 1024 * 1024
VIDEO_CONTENT_TYPES = {"video/mp4", "video/webm", "video/quicktime"}


class SoldPropertyIn(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=3000)
    location: str = Field(min_length=1, max_length=300)
    property_id: Optional[str] = Field(default=None, max_length=100)
    property_type: str = Field(default="", max_length=100)
    price: str = Field(default="", max_length=100)
    images: list[str] = Field(default_factory=list, max_length=20)
    video_url: Optional[str] = Field(default=None, max_length=500)
    sold_date: str = Field(default="", max_length=20)
    display_order: int = Field(default=0, ge=0, le=100000)
    is_active: bool = True

    @field_validator("title", "location")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field is required")
        return cleaned

    @field_validator("description", "property_type", "price", "sold_date")
    @classmethod
    def trim_optional_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("images")
    @classmethod
    def clean_images(cls, images: list[str]) -> list[str]:
        return list(dict.fromkeys(image.strip() for image in images if image.strip()))

    @field_validator("property_id")
    @classmethod
    def clean_property_id(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value and value.strip() else None

    @field_validator("video_url")
    @classmethod
    def validate_video_url(cls, value: Optional[str]) -> Optional[str]:
        cleaned = value.strip() if value and value.strip() else None
        if cleaned and not cleaned.startswith("/api/sold-property-videos/"):
            raise ValueError("Video must use the sold-property video upload endpoint")
        return cleaned


class FeedbackIn(BaseModel):
    client_name: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=2000)
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    location: str = Field(default="", max_length=200)
    service_category: str = Field(default="", max_length=120)
    property_id: Optional[str] = Field(default=None, max_length=100)
    property_title: str = Field(default="", max_length=180)
    feedback_date: str = Field(default="", max_length=20)
    is_sample: bool = False
    display_order: int = Field(default=0, ge=0, le=100000)
    is_active: bool = True
    is_approved: bool = False

    @field_validator("client_name", "message")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field is required")
        return cleaned

    @field_validator("location", "service_category")
    @classmethod
    def trim_optional_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("property_id")
    @classmethod
    def clean_property_id(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value and value.strip() else None


class ActiveUpdate(BaseModel):
    is_active: StrictBool


class VideoUploadStart(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str
    size: int = Field(gt=0, le=VIDEO_MAX_BYTES)


class FeedbackStatusUpdate(BaseModel):
    is_active: Optional[StrictBool] = None
    is_approved: Optional[StrictBool] = None


def _matches_image_type(contents: bytes, content_type: str) -> bool:
    signatures = {
        "image/jpeg": contents.startswith(b"\xff\xd8\xff"),
        "image/png": contents.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": contents.startswith(b"RIFF") and contents[8:12] == b"WEBP",
    }
    return signatures.get(content_type, False)


def _property_location(value) -> str:
    if isinstance(value, str):
        return value.strip()
    if not isinstance(value, dict):
        return ""
    return ", ".join(filter(None, [
        value.get("address", ""),
        value.get("city", ""),
        value.get("state", ""),
    ]))


def _property_images(images) -> list[str]:
    if not isinstance(images, list):
        return []
    result = []
    for image in images:
        url = image.get("url") if isinstance(image, dict) else image
        if isinstance(url, str) and url.strip():
            result.append(url.strip())
    return result


def _matches_video_type(contents: bytes, content_type: str) -> bool:
    return (
        content_type in {"video/mp4", "video/quicktime"}
        and len(contents) >= 12
        and contents[4:8] == b"ftyp"
    ) or (
        content_type == "video/webm"
        and contents.startswith(b"\x1a\x45\xdf\xa3")
    )


def _gridfs_bucket(database):
    return database.get_gridfs_bucket() if hasattr(database, "get_gridfs_bucket") else AsyncIOMotorGridFSBucket(database)


def _sample_feedback_enabled() -> bool:
    environment = (
        os.environ.get("VERCEL_ENV")
        or os.environ.get("ENVIRONMENT")
        or os.environ.get("APP_ENV")
        or "development"
    ).strip().lower()
    return environment not in {"production", "prod"}


# Sold properties
@router.get("/sold-properties/public")
async def public_sold_properties():
    records = await (
        db.get_db()["sold_properties"]
        .find(
            {"is_active": True, "status": "sold"},
            {
                "_id": 0,
                "id": 1,
                "property_id": 1,
                "title": 1,
                "description": 1,
                "location": 1,
                "property_type": 1,
                "price": 1,
                "images": 1,
                "video_url": 1,
                "sold_date": 1,
            },
        )
        .sort([("display_order", 1), ("sold_date", -1), ("created_at", -1)])
        .to_list(length=1000)
    )
    linked_ids = list(dict.fromkeys(
        record["property_id"] for record in records if record.get("property_id")
    ))
    linked_properties = {}
    if linked_ids:
        linked_properties = {
            prop["id"]: prop
            for prop in await db.properties().find(
                {
                    "id": {"$in": linked_ids},
                    "status": "sold",
                    "is_active": {"$ne": False},
                },
                {
                    "_id": 0,
                    "id": 1,
                    "title": 1,
                    "location": 1,
                    "category": 1,
                    "price": 1,
                    "images": 1,
                },
            ).to_list(length=1000)
        }
    items = []
    for record in records:
        linked_property = linked_properties.get(record.get("property_id"))
        if record.get("property_id") and not linked_property:
            continue

        property_images = (linked_property or {}).get("images") or record.get("images") or []
        images = _property_images(property_images)
        video_url = record.get("video_url")
        if not images and not video_url:
            continue

        items.append({
            "id": record.get("id"),
            "property_id": record.get("property_id"),
            "title": (linked_property or {}).get("title") or record.get("title"),
            "description": record.get("description", ""),
            "location": (linked_property or {}).get("location") or record.get("location"),
            "property_type": (linked_property or {}).get("category") or record.get("property_type", ""),
            "price": str((linked_property or {}).get("price") or record.get("price") or ""),
            "images": images,
            "video_url": video_url,
            "sold_date": record.get("sold_date", ""),
        })
    return items


async def _linked_sold_property(property_id: Optional[str]):
    if not property_id:
        return None
    prop = await db.properties().find_one({"id": property_id}, {"_id": 0})
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    if prop.get("status") != "sold" or prop.get("is_active") is False:
        raise HTTPException(status_code=400, detail="Only active sold properties can be added to the reel")
    return prop


@router.get("/admin/sold-properties")
async def list_sold_properties(_: dict = Depends(admin_guard)):
    return await (
        db.get_db()["sold_properties"]
        .find({}, {"_id": 0})
        .sort([("display_order", 1), ("created_at", -1)])
        .to_list(length=1000)
    )


@router.post("/admin/sold-properties")
async def create_sold_property(payload: SoldPropertyIn, admin: dict = Depends(admin_guard)):
    doc = payload.model_dump()
    linked_property = await _linked_sold_property(doc.get("property_id"))
    if linked_property:
        doc["title"] = linked_property.get("title") or doc["title"]
        doc["location"] = _property_location(linked_property.get("location")) or doc["location"]
        doc["property_type"] = linked_property.get("category") or doc["property_type"]
        doc["price"] = str(linked_property.get("price") or doc["price"])
        doc["images"] = _property_images(linked_property.get("images")) or doc["images"]
    duplicate = await db.get_db()["sold_properties"].find_one({
        "$or": [
            {"property_id": doc["property_id"]} if doc.get("property_id") else {"id": {"$exists": False}},
            {"title": doc["title"].strip(), "location": doc["location"].strip()},
        ],
    })
    if duplicate:
        raise HTTPException(status_code=409, detail="A sold property with this title and location already exists")
    doc.update({
        "id": new_id(),
        "status": "sold",
        "created_by": admin["id"],
        "created_at": now_iso(),
        "updated_at": now_iso(),
    })
    await db.get_db()["sold_properties"].insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/admin/sold-properties/{property_id}")
async def update_sold_property(property_id: str, payload: SoldPropertyIn, admin: dict = Depends(admin_guard)):
    updates = payload.model_dump()
    linked_property = await _linked_sold_property(updates.get("property_id"))
    if linked_property:
        updates["title"] = linked_property.get("title") or updates["title"]
        updates["location"] = _property_location(linked_property.get("location")) or updates["location"]
        updates["property_type"] = linked_property.get("category") or updates["property_type"]
        updates["price"] = str(linked_property.get("price") or updates["price"])
        updates["images"] = _property_images(linked_property.get("images")) or updates["images"]
    duplicate = await db.get_db()["sold_properties"].find_one({
        "id": {"$ne": property_id},
        "$or": [
            {"property_id": updates["property_id"]} if updates.get("property_id") else {"id": {"$exists": False}},
            {"title": updates["title"], "location": updates["location"]},
        ],
    })
    if duplicate:
        raise HTTPException(status_code=409, detail="A sold property with this title and location already exists")
    updates["status"] = "sold"
    updates["updated_at"] = now_iso()
    updates["updated_by"] = admin["id"]
    res = await db.get_db()["sold_properties"].update_one({"id": property_id}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Sold property not found")
    return await db.get_db()["sold_properties"].find_one({"id": property_id}, {"_id": 0})


@router.patch("/admin/sold-properties/{property_id}/active")
async def set_sold_property_active(property_id: str, body: ActiveUpdate, admin: dict = Depends(admin_guard)):
    res = await db.get_db()["sold_properties"].update_one(
        {"id": property_id},
        {"$set": {"is_active": body.is_active, "updated_at": now_iso(), "updated_by": admin["id"]}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Sold property not found")
    return {"ok": True}


@router.delete("/admin/sold-properties/{property_id}")
async def delete_sold_property(property_id: str, _: dict = Depends(admin_guard)):
    res = await db.get_db()["sold_properties"].delete_one({"id": property_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Sold property not found")
    return {"ok": True}


@router.post("/admin/sold-property-images")
async def upload_sold_property_image(file: UploadFile = File(...), _: dict = Depends(admin_guard)):
    allowed_types = {"image/jpeg", "image/png", "image/webp"}
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Upload a JPEG, PNG, or WebP image")
    contents = await file.read(8 * 1024 * 1024 + 1)
    if len(contents) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Maximum image size is 8 MB")
    if not _matches_image_type(contents, file.content_type):
        raise HTTPException(status_code=400, detail="The uploaded file does not match its image type")
    database = db.get_db()
    if hasattr(database, "get_gridfs_bucket"):
        fs = database.get_gridfs_bucket()
    else:
        fs = AsyncIOMotorGridFSBucket(database)
    grid_id = await fs.upload_from_stream(
        file.filename or "sold-property-image",
        contents,
        metadata={"content_type": file.content_type},
    )
    return {"url": f"/api/sold-property-images/{str(grid_id)}"}


@router.post("/admin/sold-property-videos/uploads")
async def start_sold_property_video_upload(payload: VideoUploadStart, admin: dict = Depends(admin_guard)):
    if payload.content_type not in VIDEO_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Upload an MP4, WebM, or QuickTime video")
    database = db.get_db()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    uploads = database["sold_property_video_uploads"]
    stale = await uploads.find({"created_at": {"$lt": cutoff}}, {"id": 1}).to_list(length=1000)
    if stale:
        await database["sold_property_video_chunks"].delete_many({
            "upload_id": {"$in": [upload["id"] for upload in stale]},
        })
        await uploads.delete_many({"id": {"$in": [upload["id"] for upload in stale]}})
    upload_id = new_id()
    chunk_count = (payload.size + VIDEO_CHUNK_BYTES - 1) // VIDEO_CHUNK_BYTES
    await uploads.insert_one({
        "id": upload_id,
        "filename": payload.filename,
        "content_type": payload.content_type,
        "size": payload.size,
        "chunk_size": VIDEO_CHUNK_BYTES,
        "chunk_count": chunk_count,
        "created_by": admin["id"],
        "created_at": now_iso(),
    })
    return {"upload_id": upload_id, "chunk_size": VIDEO_CHUNK_BYTES, "chunk_count": chunk_count}


@router.put("/admin/sold-property-videos/uploads/{upload_id}/chunks/{chunk_index}")
async def upload_sold_property_video_chunk(
    upload_id: str,
    chunk_index: int,
    request: Request,
    admin: dict = Depends(admin_guard),
):
    database = db.get_db()
    uploads = database["sold_property_video_uploads"]
    upload = await uploads.find_one({"id": upload_id, "created_by": admin["id"]})
    if not upload:
        raise HTTPException(status_code=404, detail="Video upload session not found")
    if chunk_index < 0 or chunk_index >= upload["chunk_count"]:
        raise HTTPException(status_code=400, detail="Video chunk index is out of range")
    contents = await request.body()
    expected_size = min(upload["chunk_size"], upload["size"] - chunk_index * upload["chunk_size"])
    if len(contents) != expected_size:
        raise HTTPException(status_code=400, detail="Video chunk size does not match the upload session")

    chunks = database["sold_property_video_chunks"]
    existing = await chunks.find_one({"upload_id": upload_id, "index": chunk_index})
    if existing:
        if existing["contents"] != contents:
            raise HTTPException(status_code=409, detail="This video chunk was already uploaded with different data")
        return {"ok": True}
    await chunks.insert_one({
        "upload_id": upload_id,
        "index": chunk_index,
        "contents": contents,
    })
    return {"ok": True}


@router.post("/admin/sold-property-videos/uploads/{upload_id}/complete")
async def complete_sold_property_video_upload(upload_id: str, admin: dict = Depends(admin_guard)):
    database = db.get_db()
    uploads = database["sold_property_video_uploads"]
    upload = await uploads.find_one({"id": upload_id, "created_by": admin["id"]})
    if not upload:
        raise HTTPException(status_code=404, detail="Video upload session not found")
    chunks = await (
        database["sold_property_video_chunks"]
        .find({"upload_id": upload_id})
        .sort("index", 1)
        .to_list(length=upload["chunk_count"])
    )
    if len(chunks) != upload["chunk_count"] or any(
        chunk.get("index") != index for index, chunk in enumerate(chunks)
    ):
        raise HTTPException(status_code=400, detail="One or more video chunks are missing")

    contents = b"".join(chunk["contents"] for chunk in chunks)
    if len(contents) != upload["size"] or not _matches_video_type(contents, upload["content_type"]):
        raise HTTPException(status_code=400, detail="The uploaded file does not match its declared video type")

    grid_id = await _gridfs_bucket(database).upload_from_stream(
        upload["filename"],
        contents,
        metadata={"content_type": upload["content_type"]},
    )
    await database["sold_property_video_chunks"].delete_many({"upload_id": upload_id})
    await uploads.delete_one({"id": upload_id})
    return {"url": f"/api/sold-property-videos/{str(grid_id)}"}


@router.delete("/admin/sold-property-videos/uploads/{upload_id}")
async def cancel_sold_property_video_upload(upload_id: str, admin: dict = Depends(admin_guard)):
    database = db.get_db()
    uploads = database["sold_property_video_uploads"]
    upload = await uploads.find_one({
        "id": upload_id,
        "created_by": admin["id"],
    })
    if not upload:
        raise HTTPException(status_code=404, detail="Video upload session not found")
    await database["sold_property_video_chunks"].delete_many({"upload_id": upload_id})
    await uploads.delete_one({"id": upload_id, "created_by": admin["id"]})
    return {"ok": True}


@router.get("/sold-property-images/{file_id}")
async def sold_property_image(file_id: str):
    database = db.get_db()
    try:
        if hasattr(database, "_gridfs"):
            fs = database.get_gridfs_bucket()
            grid_out = await fs.open_download_stream(file_id)
        else:
            try:
                object_id = ObjectId(file_id)
            except InvalidId as exc:
                raise HTTPException(status_code=404, detail="Image not found") from exc
            fs = (
                database.get_gridfs_bucket()
                if hasattr(database, "get_gridfs_bucket")
                else AsyncIOMotorGridFSBucket(database)
            )
            grid_out = await fs.open_download_stream(object_id)
        contents = await grid_out.read()
    except NoFile as exc:
        raise HTTPException(status_code=404, detail="Image not found") from exc
    metadata = getattr(grid_out, "metadata", None)
    content_type = metadata.get("content_type") if isinstance(metadata, dict) else None
    if content_type not in {"image/jpeg", "image/png", "image/webp"}:
        content_type = "image/jpeg"
    return Response(
        content=contents,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/sold-property-videos/{file_id}")
async def sold_property_video(file_id: str, range_header: Optional[str] = Header(default=None, alias="Range")):
    database = db.get_db()
    try:
        if hasattr(database, "_gridfs"):
            fs = database.get_gridfs_bucket()
            grid_out = await fs.open_download_stream(file_id)
        else:
            try:
                object_id = ObjectId(file_id)
            except InvalidId as exc:
                raise HTTPException(status_code=404, detail="Video not found") from exc
            fs = _gridfs_bucket(database)
            grid_out = await fs.open_download_stream(object_id)
    except NoFile as exc:
        raise HTTPException(status_code=404, detail="Video not found") from exc

    metadata = getattr(grid_out, "metadata", None)
    content_type = metadata.get("content_type") if isinstance(metadata, dict) else None
    if content_type not in {"video/mp4", "video/webm", "video/quicktime"}:
        raise HTTPException(status_code=404, detail="Video not found")
    total_length = grid_out.length
    start, end = 0, total_length - 1
    status_code = 200
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "public, max-age=86400",
        "X-Content-Type-Options": "nosniff",
    }
    if range_header:
        try:
            unit, value = range_header.split("=", 1)
            if unit != "bytes" or "," in value:
                raise ValueError
            first, last = value.split("-", 1)
            if first:
                start = int(first)
                end = int(last) if last else total_length - 1
            else:
                suffix_length = int(last)
                start = max(0, total_length - suffix_length)
            if start < 0 or start >= total_length or end < start:
                raise ValueError
            end = min(end, total_length - 1)
        except ValueError as exc:
            raise HTTPException(
                status_code=416,
                detail="Requested video range is not satisfiable",
                headers={"Content-Range": f"bytes */{total_length}"},
            ) from exc
        grid_out.seek(start)
        contents = await grid_out.read(end - start + 1)
        status_code = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{total_length}"
        headers["Content-Length"] = str(len(contents))
    else:
        contents = await grid_out.read()
        headers["Content-Length"] = str(len(contents))
    return Response(content=contents, media_type=content_type, status_code=status_code, headers=headers)


# Feedback
@router.get("/feedback/public")
async def public_feedback(limit: int = 3, property_id: Optional[str] = None):
    limit = max(3, min(limit, 10))
    clean_property_id = property_id.strip() if property_id and property_id.strip() else None
    allow_samples = _sample_feedback_enabled()
    query = {"is_active": True, "is_approved": True}
    if not allow_samples:
        query["is_sample"] = {"$ne": True}
    if clean_property_id:
        prop = await db.properties().find_one(
            {"id": clean_property_id},
            {"_id": 0, "id": 1, "title": 1},
        )
        if not prop:
            raise HTTPException(status_code=404, detail="Property not found")
        property_title = prop.get("title") or ""
    else:
        property_title = ""
    items = await (
        db.get_db()["client_feedback"]
        .find(query, {"_id": 0})
        .sort([("display_order", 1), ("created_at", -1)])
        .to_list(length=500)
    )

    property_items = []
    general_items = []
    for item in items:
        if clean_property_id and item.get("property_id") == clean_property_id:
            property_items.append(item)
        elif not item.get("property_id"):
            general_items.append(item)

    candidates = []
    seen_clients = set()
    seen_messages = set()

    def append_unique(source):
        for item in source:
            client = str(item.get("client_name") or "").strip().lower()
            message = str(item.get("message") or "").strip().lower()
            if not client or not message or client in seen_clients or message in seen_messages:
                continue
            seen_clients.add(client)
            seen_messages.add(message)
            candidates.append({
                "id": item.get("id"),
                "client_name": item.get("client_name"),
                "message": item.get("message"),
                "rating": item.get("rating"),
                "location": item.get("location") or "",
                "property_id": item.get("property_id"),
                "property_title": item.get("property_title") or "",
                "feedback_date": item.get("feedback_date") or "",
                "service_category": item.get("service_category") or "",
                "is_sample": bool(item.get("is_sample")),
            })

    property_genuine = [item for item in property_items if not item.get("is_sample")]
    general_genuine = [item for item in general_items if not item.get("is_sample")]
    if property_genuine:
        random.shuffle(property_genuine)
    if general_genuine:
        random.shuffle(general_genuine)
    append_unique(property_genuine + general_genuine)

    if allow_samples and clean_property_id and len(candidates) < 3:
        property_samples = [item for item in property_items if item.get("is_sample")]
        random.shuffle(property_samples)
        append_unique(property_samples)

    if allow_samples and clean_property_id and len(candidates) < 3:
        property_label = property_title or "your selected property"
        sample_templates = [
            ("Ananya R.", f"Finding a suitable option at {property_label} was easier with clear property details and helpful guidance throughout."),
            ("Rahul M.", f"The property visit was well coordinated, and the team helped clarify our questions about {property_label} and the area."),
            ("Priya S.", f"Our property search experience was convenient. We appreciated the clear communication and assistance for {property_label}."),
        ]
        for index, (name, message) in enumerate(sample_templates):
            if len(candidates) >= 3:
                break
            if name.lower() in seen_clients or message.lower() in seen_messages:
                continue
            seen_clients.add(name.lower())
            seen_messages.add(message.lower())
            candidates.append({
                "id": f"sample-{clean_property_id}-{index}",
                "client_name": name,
                "message": message,
                "rating": 5,
                "location": "",
                "property_id": clean_property_id,
                "property_title": property_title,
                "feedback_date": "",
                "service_category": "Property assistance",
                "is_sample": True,
            })

    if len(candidates) < 3:
        return []
    return candidates[:limit]


@router.get("/admin/feedback")
async def list_feedback(
    _: dict = Depends(admin_guard),
    property_id: Optional[str] = None,
    is_sample: Optional[bool] = None,
    is_approved: Optional[bool] = None,
    is_active: Optional[bool] = None,
    search: Optional[str] = None,
):
    query = {}
    if property_id:
        query["property_id"] = property_id
    if is_sample is not None:
        query["is_sample"] = is_sample
    if is_approved is not None:
        query["is_approved"] = is_approved
    if is_active is not None:
        query["is_active"] = is_active
    if search:
        query["$or"] = [
            {"client_name": {"$regex": search, "$options": "i"}},
            {"property_title": {"$regex": search, "$options": "i"}},
        ]
    items = await (
        db.get_db()["client_feedback"]
        .find(query, {"_id": 0})
        .sort([("display_order", 1), ("created_at", -1)])
        .to_list(length=1000)
    )
    return items


@router.get("/admin/feedback/{feedback_id}")
async def get_feedback(feedback_id: str, _: dict = Depends(admin_guard)):
    item = await db.get_db()["client_feedback"].find_one({"id": feedback_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return item


@router.post("/admin/feedback")
async def create_feedback(payload: FeedbackIn, admin: dict = Depends(admin_guard)):
    doc = payload.model_dump()
    if doc.get("is_sample") and not _sample_feedback_enabled():
        raise HTTPException(status_code=403, detail="Sample feedback can only be created outside production")
    if doc.get("property_id"):
        prop = await db.properties().find_one(
            {"id": doc["property_id"]},
            {"_id": 0, "title": 1, "location": 1, "status": 1},
        )
        if not prop:
            raise HTTPException(status_code=400, detail="Associated property not found")
        doc["property_title"] = prop.get("title") or doc.get("property_title", "")
        if not doc.get("location"):
            doc["location"] = _property_location(prop.get("location"))
    duplicate = await db.get_db()["client_feedback"].find_one({
        "client_name": doc["client_name"].strip(),
        "message": doc["message"].strip(),
    })
    if duplicate:
        raise HTTPException(status_code=409, detail="This feedback record already exists")
    doc.update({
        "id": new_id(),
        "created_by": admin["id"],
        "created_at": now_iso(),
        "updated_at": now_iso(),
    })
    await db.get_db()["client_feedback"].insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/admin/feedback/{feedback_id}")
async def update_feedback(feedback_id: str, payload: FeedbackIn, admin: dict = Depends(admin_guard)):
    updates = payload.model_dump()
    if updates.get("is_sample") and not _sample_feedback_enabled():
        raise HTTPException(status_code=403, detail="Sample feedback can only be managed outside production")
    if updates.get("property_id"):
        prop = await db.properties().find_one(
            {"id": updates["property_id"]},
            {"_id": 0, "title": 1, "location": 1, "status": 1},
        )
        if not prop:
            raise HTTPException(status_code=400, detail="Associated property not found")
        updates["property_title"] = prop.get("title") or updates.get("property_title", "")
        if not updates.get("location"):
            updates["location"] = _property_location(prop.get("location"))
    else:
        updates["property_title"] = ""
    duplicate = await db.get_db()["client_feedback"].find_one({
        "id": {"$ne": feedback_id},
        "client_name": updates["client_name"],
        "message": updates["message"],
    })
    if duplicate:
        raise HTTPException(status_code=409, detail="This feedback record already exists")
    updates["updated_at"] = now_iso()
    updates["updated_by"] = admin["id"]
    res = await db.get_db()["client_feedback"].update_one({"id": feedback_id}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return await db.get_db()["client_feedback"].find_one({"id": feedback_id}, {"_id": 0})


@router.patch("/admin/feedback/{feedback_id}/status")
async def set_feedback_status(feedback_id: str, body: FeedbackStatusUpdate, admin: dict = Depends(admin_guard)):
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="is_active or is_approved is required")
    updates["updated_at"] = now_iso()
    updates["updated_by"] = admin["id"]
    res = await db.get_db()["client_feedback"].update_one({"id": feedback_id}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return {"ok": True}


@router.post("/admin/feedback/generate-samples")
async def generate_sample_feedback(payload: dict, admin: dict = Depends(admin_guard)):
    if not _sample_feedback_enabled():
        raise HTTPException(status_code=403, detail="Sample feedback can only be generated outside production")
    property_id = str(payload.get("property_id") or "").strip()
    prop = None
    if property_id:
        prop = await db.properties().find_one(
            {"id": property_id},
            {"_id": 0, "title": 1, "location": 1},
        )
        if not prop:
            raise HTTPException(status_code=400, detail="Associated property not found")
    property_title = prop.get("title", "") if prop else "VisitSarva property"
    location = _property_location(prop.get("location")) if prop else ""
    templates = [
        ("Ananya R.", "Finding a suitable apartment was much easier with clear property details and helpful guidance throughout."),
        ("Rahul M.", "The property visit was well coordinated, and the team helped clarify our questions about the location and facilities."),
        ("Priya S.", "The overall property search experience was convenient. We appreciated the clear communication and assistance."),
    ]
    created = []
    for index, (client_name, message) in enumerate(templates):
        duplicate = await db.get_db()["client_feedback"].find_one({
            "client_name": client_name,
            "message": message,
            "property_id": property_id or None,
        })
        if duplicate:
            continue
        doc = {
            "id": new_id(),
            "client_name": client_name,
            "message": message,
            "rating": 5 - (index % 2),
            "location": location,
            "property_id": property_id or None,
            "property_title": property_title,
            "service_category": "Property assistance",
            "feedback_date": "",
            "is_sample": True,
            "is_approved": True,
            "is_active": True,
            "display_order": 1000 + index,
            "created_by": admin["id"],
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }
        await db.get_db()["client_feedback"].insert_one(doc)
        doc.pop("_id", None)
        created.append(doc)
    return {"generated": len(created), "items": created}


@router.post("/admin/feedback/generate-samples/all-properties")
async def generate_sample_feedback_for_all_properties(admin: dict = Depends(admin_guard)):
    if not _sample_feedback_enabled():
        raise HTTPException(status_code=403, detail="Sample feedback can only be generated outside production")
    properties = await db.properties().find(
        {"status": "published"},
        {"_id": 0, "id": 1, "title": 1, "location": 1, "category": 1},
    ).to_list(length=1000)
    templates = [
        ("Ananya R.", "Finding a suitable apartment was much easier with the assistance provided. The property details and guidance were helpful throughout."),
        ("Rahul M.", "The property visit was well coordinated, and the team helped clarify our questions about the location and available facilities."),
        ("Priya S.", "The overall property search experience was convenient. We appreciated the clear communication and assistance."),
    ]
    created = 0
    for prop in properties:
        property_id = prop.get("id")
        if not property_id:
            continue
        location = _property_location(prop.get("location"))
        property_title = prop.get("title") or "Property"
        for index, (client_name, message) in enumerate(templates):
            duplicate = await db.get_db()["client_feedback"].find_one({
                "client_name": client_name,
                "property_id": property_id,
                "is_sample": True,
                "message": message,
            })
            if duplicate:
                continue
            doc = {
                "id": new_id(),
                "client_name": client_name,
                "message": message,
                "rating": 5 - (index % 2),
                "location": location,
                "property_id": property_id,
                "property_title": property_title,
                "service_category": "Property assistance",
                "feedback_date": "",
                "is_sample": True,
                "is_approved": True,
                "is_active": True,
                "display_order": 1000 + index,
                "created_by": admin["id"],
                "created_at": now_iso(),
                "updated_at": now_iso(),
            }
            await db.get_db()["client_feedback"].insert_one(doc)
            created += 1
    return {"properties": len(properties), "generated": created}


@router.delete("/admin/feedback/{feedback_id}")
async def delete_feedback(feedback_id: str, _: dict = Depends(admin_guard)):
    res = await db.get_db()["client_feedback"].delete_one({"id": feedback_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return {"ok": True}
