"""Tests for sold-property showcase and client feedback APIs."""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("JWT_SECRET", "test-showcase-jwt-secret")
os.environ.setdefault("ENVIRONMENT", "production")

import auth as auth_utils
import db
from mock_db import AsyncDatabaseMock
from server import app

db._db = AsyncDatabaseMock("showcase-tests")
db._client = None
client = TestClient(app)


def _clean():
    async def run():
        for collection in (
            db.users(),
            db.properties(),
            db.get_db()["sold_properties"],
            db.get_db()["sold_property_video_uploads"],
            db.get_db()["sold_property_video_chunks"],
            db.get_db()["client_feedback"],
        ):
            await collection.delete_many({})
        await db.users().insert_one({
            "id": "showcase-admin",
            "name": "Showcase Admin",
            "email": "showcase-admin@visitsarva.test",
            "phone": "9999999999",
            "role": "admin",
            "is_active": True,
        })
    asyncio.run(run())


def _headers():
    token = auth_utils.create_access_token("showcase-admin", "admin")
    return {"Authorization": f"Bearer {token}"}


def test_sold_properties_admin_public_and_security():
    _clean()
    unauth = client.get("/api/admin/sold-properties")
    assert unauth.status_code == 401

    upload = client.post(
        "/api/admin/sold-property-images",
        headers=_headers(),
        files={"file": ("villa.png", b"\x89PNG\r\n\x1a\nshowcase-test", "image/png")},
    )
    assert upload.status_code == 200
    image_url = upload.json()["url"]
    image = client.get(image_url)
    assert image.status_code == 200
    invalid_upload = client.post(
        "/api/admin/sold-property-images",
        headers=_headers(),
        files={"file": ("not-an-image.png", b"<html>not an image</html>", "image/png")},
    )
    assert invalid_upload.status_code == 400

    headers = _headers()
    created = client.post(
        "/api/admin/sold-properties",
        headers=headers,
        json={
            "title": "Greenwood Villa",
            "location": "Whitefield, Bengaluru",
            "property_type": "Villa",
            "price": "₹2.5 Cr",
            "images": [image_url],
            "is_active": True,
            "display_order": 1,
        },
    )
    assert created.status_code == 200
    property_id = created.json()["id"]

    public_items = client.get("/api/sold-properties/public").json()
    assert len(public_items) == 1
    assert public_items[0]["title"] == "Greenwood Villa"
    assert "created_by" not in public_items[0]
    assert public_items[0]["images"] == [image_url]

    updated = client.put(
        f"/api/admin/sold-properties/{property_id}",
        headers=headers,
        json={
            "title": "  Greenwood Villa Updated  ",
            "location": "Whitefield, Bengaluru",
            "property_type": "Villa",
            "price": "₹2.7 Cr",
            "images": [],
            "sold_date": "2026-12-01",
            "is_active": True,
            "display_order": 2,
        },
    )
    assert updated.status_code == 200
    assert client.get("/api/sold-properties/public").json() == []

    duplicate = client.post(
        "/api/admin/sold-properties",
        headers=headers,
        json={"title": "Greenwood Villa Updated", "location": "Whitefield, Bengaluru", "is_active": True},
    )
    assert duplicate.status_code == 409

    deactivated = client.patch(
        f"/api/admin/sold-properties/{property_id}/active",
        headers=headers,
        json={"is_active": False},
    )
    assert deactivated.status_code == 200
    assert client.get("/api/sold-properties/public").json() == []

    deleted = client.delete(f"/api/admin/sold-properties/{property_id}", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/api/sold-properties/public").json() == []


def test_sold_property_video_upload_validation_and_byte_ranges():
    _clean()
    headers = _headers()
    video_bytes = b"\x00\x00\x00\x18ftypisomtest-video-content"
    unauthorized = client.post(
        "/api/admin/sold-property-videos/uploads",
        json={"filename": "home.mp4", "content_type": "video/mp4", "size": len(video_bytes)},
    )
    assert unauthorized.status_code == 401
    session = client.post(
        "/api/admin/sold-property-videos/uploads",
        headers=headers,
        json={"filename": "home.mp4", "content_type": "video/mp4", "size": len(video_bytes)},
    )
    assert session.status_code == 200
    upload_id = session.json()["upload_id"]
    chunk = client.put(
        f"/api/admin/sold-property-videos/uploads/{upload_id}/chunks/0",
        headers={**headers, "Content-Type": "application/octet-stream"},
        content=video_bytes,
    )
    assert chunk.status_code == 200
    uploaded = client.post(
        f"/api/admin/sold-property-videos/uploads/{upload_id}/complete",
        headers=headers,
    )
    assert uploaded.status_code == 200
    response = client.get(uploaded.json()["url"], headers={"Range": "bytes=4-7"})
    assert response.status_code == 206
    assert response.content == b"ftyp"
    assert response.headers["content-range"] == f"bytes 4-7/{len(video_bytes)}"
    created = client.post(
        "/api/admin/sold-properties",
        headers=headers,
        json={
            "title": "Video property",
            "location": "Bengaluru",
            "video_url": uploaded.json()["url"],
            "is_active": True,
        },
    )
    assert created.status_code == 200
    assert client.get("/api/sold-properties/public").json()[0]["video_url"] == uploaded.json()["url"]

    oversize = client.post(
        "/api/admin/sold-property-videos/uploads",
        headers=headers,
        json={"filename": "large.mp4", "content_type": "video/mp4", "size": 100 * 1024 * 1024 + 1},
    )
    assert oversize.status_code == 422

    invalid_bytes = b"not a video"
    invalid_session = client.post(
        "/api/admin/sold-property-videos/uploads",
        headers=headers,
        json={"filename": "fake.mp4", "content_type": "video/mp4", "size": len(invalid_bytes)},
    )
    invalid_id = invalid_session.json()["upload_id"]
    client.put(
        f"/api/admin/sold-property-videos/uploads/{invalid_id}/chunks/0",
        headers={**headers, "Content-Type": "application/octet-stream"},
        content=invalid_bytes,
    )
    invalid = client.post(
        f"/api/admin/sold-property-videos/uploads/{invalid_id}/complete",
        headers=headers,
    )
    assert invalid.status_code == 400


def test_linked_sold_property_reuses_live_record_and_is_filtered_by_status():
    _clean()
    property_image = "/cdn/verified-property.jpg"
    async def insert_sold_property():
        await db.properties().insert_one({
            "id": "verified-sold-property",
            "title": "Verified property",
            "status": "sold",
            "is_active": True,
            "category": "apartment",
            "price": 25000000,
            "location": {"city": "Bengaluru", "state": "Karnataka"},
            "images": [{"url": property_image}],
            "listed_by_email": "private@example.test",
        })
    asyncio.run(insert_sold_property())

    linked = client.post(
        "/api/admin/sold-properties",
        headers=_headers(),
        json={
            "title": "Property",
            "location": "Bengaluru",
            "property_id": "verified-sold-property",
            "images": [],
            "is_active": True,
        },
    )
    assert linked.status_code == 200
    public = client.get("/api/sold-properties/public").json()
    assert len(public) == 1
    assert public[0]["title"] == "Verified property"
    assert public[0]["images"] == [property_image]
    assert public[0]["property_id"] == "verified-sold-property"
    assert "private@example.test" not in str(public)

    duplicate = client.post(
        "/api/admin/sold-properties",
        headers=_headers(),
        json={
            "title": "Property duplicate",
            "location": "Bengaluru",
            "property_id": "verified-sold-property",
            "is_active": True,
        },
    )
    assert duplicate.status_code == 409

    async def mark_property_live():
        await db.properties().update_one(
            {"id": "verified-sold-property"},
            {"$set": {"status": "published"}},
        )
    asyncio.run(mark_property_live())
    assert client.get("/api/sold-properties/public").json() == []


def test_live_properties_only_returns_published_active_records_with_images():
    _clean()
    async def insert_properties():
        await db.properties().insert_many([
            {
                "id": "live-visible",
                "title": "Published residence",
                "status": "published",
                "is_active": True,
                "images": [{"url": "/photos/live.jpg"}],
                "location": {"city": "Bengaluru"},
                "owner_email": "private@example.test",
            },
            {
                "id": "live-legacy",
                "title": "Existing published listing",
                "status": "published",
                "images": ["/photos/legacy.jpg"],
            },
            {
                "id": "live-inactive",
                "title": "Inactive listing",
                "status": "published",
                "is_active": False,
                "images": [{"url": "/photos/inactive.jpg"}],
            },
            {
                "id": "live-sold",
                "title": "Sold listing",
                "status": "sold",
                "is_active": True,
                "images": [{"url": "/photos/sold.jpg"}],
            },
            {
                "id": "live-no-photo",
                "title": "Listing without property photograph",
                "status": "published",
                "is_active": True,
                "images": [],
            },
        ])
    asyncio.run(insert_properties())

    response = client.get("/api/properties/live?limit=8")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert {item["id"] for item in payload["items"]} == {"live-visible", "live-legacy"}
    assert "owner_email" not in payload["items"][0]

    unauthorized = client.patch(
        "/api/admin/properties/live-visible/status",
        json={"status": "sold"},
    )
    assert unauthorized.status_code == 401
    marked_sold = client.patch(
        "/api/admin/properties/live-visible/status",
        headers=_headers(),
        json={"status": "sold"},
    )
    assert marked_sold.status_code == 200
    assert [item["id"] for item in client.get("/api/properties/live").json()["items"]] == ["live-legacy"]

    returned_live = client.patch(
        "/api/admin/properties/live-visible/status",
        headers=_headers(),
        json={"status": "published"},
    )
    assert returned_live.status_code == 200
    assert len(client.get("/api/properties/live").json()["items"]) == 2


def test_feedback_admin_public_rotation_and_security(monkeypatch):
    _clean()
    headers = _headers()
    from routers import showcase_router

    shuffle_count = 0

    def rotate(items):
        nonlocal shuffle_count
        shuffle_count += 1
        offset = shuffle_count % len(items)
        items[:] = items[offset:] + items[:offset]

    monkeypatch.setattr(showcase_router.random, "shuffle", rotate)

    for index in range(5):
        created = client.post(
            "/api/admin/feedback",
            headers=headers,
            json={
                "client_name": f"Client {index + 1}",
                "message": f"Genuine feedback message {index + 1}",
                "rating": 5 - (index % 2),
                "location": "Bengaluru",
                "service_category": "Property purchase",
                "display_order": index,
                "is_active": True,
                "is_approved": True,
            },
        )
        assert created.status_code == 200

    public_items = client.get("/api/feedback/public?limit=10").json()
    assert len(public_items) == 5
    assert all(set(item) <= {
        "id", "client_name", "message", "rating", "location", "service_category",
        "property_id", "property_title", "feedback_date", "is_sample",
    } for item in public_items)

    rotated = client.get("/api/feedback/public?limit=10").json()
    assert len(rotated) == 5
    assert {item["id"] for item in public_items[:3]} != {item["id"] for item in rotated[:3]}
    public_items = client.get("/api/feedback/public?limit=3").json()
    assert len(public_items) == 3
    assert len({item["id"] for item in public_items}) == 3

    unauth = client.post(
        "/api/admin/feedback",
        json={"client_name": "Blocked", "message": "Blocked"},
    )
    assert unauth.status_code == 401

    listed = client.get("/api/admin/feedback", headers=headers).json()
    feedback_id = listed[0]["id"]
    edited = client.put(
        f"/api/admin/feedback/{feedback_id}",
        headers=headers,
        json={
            "client_name": "Updated client display name",
            "message": "Updated approved feedback",
            "rating": 4,
            "location": "Bengaluru",
            "service_category": "Property purchase",
            "display_order": 0,
            "is_active": True,
            "is_approved": True,
        },
    )
    assert edited.status_code == 200
    assert edited.json()["message"] == "Updated approved feedback"

    duplicate = client.post(
        "/api/admin/feedback",
        headers=headers,
        json={
            "client_name": "Updated client display name",
            "message": "Updated approved feedback",
        },
    )
    assert duplicate.status_code == 409

    unapproved = client.patch(
        f"/api/admin/feedback/{feedback_id}/status",
        headers=headers,
        json={"is_approved": False},
    )
    assert unapproved.status_code == 200

    public_ids = {item["id"] for item in client.get("/api/feedback/public?limit=3").json()}
    assert feedback_id not in public_ids

    for record in listed[1:4]:
        deactivated = client.patch(
            f"/api/admin/feedback/{record['id']}/status",
            headers=headers,
            json={"is_active": False},
        )
        assert deactivated.status_code == 200
    public_result = client.get("/api/feedback/public?limit=3").json()
    assert public_result == []


def test_property_wise_feedback_priority_and_sample_visibility(monkeypatch):
    _clean()
    async def insert_property():
        await db.properties().insert_one({
            "id": "feedback-property",
            "title": "Premium 3 BHK Apartment",
            "status": "published",
            "is_active": True,
            "location": {"city": "Whitefield", "state": "Karnataka"},
        })
    asyncio.run(insert_property())

    headers = _headers()
    for index in range(2):
        response = client.post(
            "/api/admin/feedback",
            headers=headers,
            json={
                "client_name": f"Property Client {index + 1}",
                "message": f"Property-specific genuine feedback {index + 1}",
                "rating": 5,
                "property_id": "feedback-property",
                "is_active": True,
                "is_approved": True,
                "is_sample": False,
            },
        )
        assert response.status_code == 200

    for index in range(3):
        response = client.post(
            "/api/admin/feedback",
            headers=headers,
            json={
                "client_name": f"General Client {index + 1}",
                "message": f"General genuine feedback {index + 1}",
                "rating": 4,
                "is_active": True,
                "is_approved": True,
                "is_sample": False,
            },
        )
        assert response.status_code == 200

    property_result = client.get(
        "/api/feedback/public",
        params={"limit": 3, "property_id": "feedback-property"},
    ).json()
    assert len(property_result) == 3
    assert len({item["client_name"] for item in property_result}) == 3
    assert len({item["message"] for item in property_result}) == 3
    assert sum(item["property_id"] == "feedback-property" for item in property_result) == 2

    monkeypatch.setenv("VERCEL_ENV", "preview")
    missing_property = client.get(
        "/api/feedback/public",
        params={"limit": 3, "property_id": "missing-property"},
    )
    assert missing_property.status_code == 404
    asyncio.run(db.get_db()["client_feedback"].delete_many({}))
    sample_result = client.get(
        "/api/feedback/public",
        params={"limit": 3, "property_id": "feedback-property"},
    ).json()
    assert len(sample_result) == 3
    assert len({item["id"] for item in sample_result}) == 3
    assert all(item["is_sample"] for item in sample_result)
    assert all(item["property_id"] == "feedback-property" for item in sample_result)

    generated = client.post(
        "/api/admin/feedback/generate-samples",
        headers=headers,
        json={"property_id": "feedback-property"},
    )
    assert generated.status_code == 200
    assert generated.json()["generated"] == 3


def test_sample_feedback_is_blocked_in_production(monkeypatch):
    _clean()
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    async def insert_property():
        await db.properties().insert_one({
            "id": "production-property",
            "title": "Production property",
            "status": "published",
        })
        await db.get_db()["client_feedback"].insert_many([
            {
                "id": f"production-sample-{index}",
                "property_id": "production-property",
                "client_name": f"Sample Client {index}",
                "message": f"Sample message {index}",
                "is_sample": True,
                "is_active": True,
                "is_approved": True,
            }
            for index in range(3)
        ])
    asyncio.run(insert_property())

    public = client.get(
        "/api/feedback/public",
        params={"limit": 3, "property_id": "production-property"},
    )
    assert public.status_code == 200
    assert public.json() == []

    headers = _headers()
    sample_payload = {
        "client_name": "New sample",
        "message": "This is sample feedback",
        "property_id": "production-property",
        "is_sample": True,
        "is_active": True,
        "is_approved": True,
    }
    assert client.post("/api/admin/feedback", headers=headers, json=sample_payload).status_code == 403
    assert client.post(
        "/api/admin/feedback/generate-samples",
        headers=headers,
        json={"property_id": "production-property"},
    ).status_code == 403
    assert client.post(
        "/api/admin/feedback/generate-samples/all-properties",
        headers=headers,
    ).status_code == 403


def test_bulk_sample_feedback_for_published_properties(monkeypatch):
    _clean()
    monkeypatch.setenv("VERCEL_ENV", "preview")
    async def insert_properties():
        await db.properties().insert_many([
            {
                "id": "sample-property-1",
                "title": "Premium 3 BHK Apartment",
                "status": "published",
                "location": {"city": "Whitefield", "state": "Karnataka"},
            },
            {
                "id": "sample-property-2",
                "title": "Garden Villa",
                "status": "published",
                "location": {"city": "Sarjapur", "state": "Karnataka"},
            },
        ])
    asyncio.run(insert_properties())

    response = client.post(
        "/api/admin/feedback/generate-samples/all-properties",
        headers=_headers(),
    )
    assert response.status_code == 200
    assert response.json()["properties"] == 2
    assert response.json()["generated"] == 6

    second_response = client.post(
        "/api/admin/feedback/generate-samples/all-properties",
        headers=_headers(),
    )
    assert second_response.status_code == 200
    assert second_response.json()["generated"] == 0

    public_result = client.get(
        "/api/feedback/public",
        params={"limit": 3, "property_id": "sample-property-1"},
    ).json()
    assert len(public_result) == 3
    assert all(item["is_sample"] for item in public_result)


def test_startup_does_not_seed_customer_transactions_or_testimonials():
    _clean()
    async def counts():
        return [
            await db.customers().count_documents({}),
            await db.leads().count_documents({}),
            await db.deals().count_documents({}),
            await db.site_visits().count_documents({}),
            await db.get_db()["client_feedback"].count_documents({}),
            await db.get_db()["sold_properties"].count_documents({}),
        ]

    assert asyncio.run(counts()) == [0, 0, 0, 0, 0, 0]
