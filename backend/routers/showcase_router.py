"""Admin and public APIs for sold-property showcase and client feedback."""
from __future__ import annotations

import random
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Response
from gridfs.errors import NoFile
from motor.motor_asyncio import AsyncIOMotorGridFSBucket
from pydantic import BaseModel, Field, StrictBool, field_validator

import auth as auth_utils
import db
from models import new_id, now_iso

router = APIRouter(prefix="/api", tags=["showcase"])

admin_guard = auth_utils.require_roles("admin")


class SoldPropertyIn(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=3000)
    location: str = Field(min_length=1, max_length=300)
    property_type: str = Field(default="", max_length=100)
    price: str = Field(default="", max_length=100)
    images: list[str] = Field(default_factory=list, max_length=20)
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


class FeedbackIn(BaseModel):
    client_name: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=2000)
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    location: str = Field(default="", max_length=200)
    service_category: str = Field(default="", max_length=120)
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


class ActiveUpdate(BaseModel):
    is_active: StrictBool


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


# Sold properties
@router.get("/sold-properties/public")
async def public_sold_properties():
    items = await (
        db.get_db()["sold_properties"]
        .find(
            {"is_active": True, "status": "sold"},
            {
                "_id": 0,
                "id": 1,
                "title": 1,
                "description": 1,
                "location": 1,
                "property_type": 1,
                "price": 1,
                "images": 1,
                "sold_date": 1,
            },
        )
        .sort([("display_order", 1), ("sold_date", -1), ("created_at", -1)])
        .to_list(length=100)
    )
    return items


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
    duplicate = await db.get_db()["sold_properties"].find_one({
        "title": doc["title"].strip(),
        "location": doc["location"].strip(),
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
    duplicate = await db.get_db()["sold_properties"].find_one({
        "id": {"$ne": property_id},
        "title": updates["title"],
        "location": updates["location"],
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


# Feedback
@router.get("/feedback/public")
async def public_feedback(limit: int = 3):
    limit = max(3, min(limit, 10))
    items = await (
        db.get_db()["client_feedback"]
        .find(
            {"is_active": True, "is_approved": True},
            {
                "_id": 0,
                "id": 1,
                "client_name": 1,
                "message": 1,
                "rating": 1,
                "location": 1,
                "service_category": 1,
            },
        )
        .sort([("display_order", 1), ("created_at", -1)])
        .to_list(length=200)
    )
    if len(items) < 3:
        return []
    random.shuffle(items)
    return items[:limit]


@router.get("/admin/feedback")
async def list_feedback(_: dict = Depends(admin_guard)):
    return await (
        db.get_db()["client_feedback"]
        .find({}, {"_id": 0})
        .sort([("display_order", 1), ("created_at", -1)])
        .to_list(length=1000)
    )


@router.post("/admin/feedback")
async def create_feedback(payload: FeedbackIn, admin: dict = Depends(admin_guard)):
    doc = payload.model_dump()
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


@router.delete("/admin/feedback/{feedback_id}")
async def delete_feedback(feedback_id: str, _: dict = Depends(admin_guard)):
    res = await db.get_db()["client_feedback"].delete_one({"id": feedback_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return {"ok": True}
