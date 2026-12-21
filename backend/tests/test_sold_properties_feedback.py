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
            db.get_db()["sold_properties"],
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
    refreshed = client.get("/api/sold-properties/public").json()[0]
    assert refreshed["title"] == "Greenwood Villa Updated"
    assert refreshed["images"] == []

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
    assert all(set(item) <= {"id", "client_name", "message", "rating", "location", "service_category"} for item in public_items)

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
    assert client.get("/api/feedback/public?limit=3").json() == []

    deleted = client.delete(f"/api/admin/feedback/{feedback_id}", headers=headers)
    assert deleted.status_code == 200

    fewer_than_three = db.get_db()["client_feedback"]
    asyncio.run(fewer_than_three.delete_many({"is_approved": True}))
    assert client.get("/api/feedback/public?limit=3").json() == []


def test_startup_does_not_seed_customer_transactions_or_testimonials():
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
