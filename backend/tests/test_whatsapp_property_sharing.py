"""Comprehensive tests for VisitSarva WhatsApp property sharing & Cloud API integration."""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("JWT_SECRET", "test-jwt-secret-visitsarva-whatsapp")
os.environ.setdefault("ADMIN_EMAIL", "admin@visitsarva.in")
os.environ.setdefault("ADMIN_PASSWORD", "AdminTest#123")

import auth as auth_utils  # noqa: E402
import db  # noqa: E402
from models import new_id, now_iso  # noqa: E402
from server import app  # noqa: E402

client = TestClient(app)

PUBLISHED_ID = "prop-wa-published-001"
PENDING_ID = "prop-wa-pending-002"
REJECTED_ID = "prop-wa-rejected-003"
TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _seed_test_properties():
    import asyncio

    async def _run():
        await db.properties().delete_many({"id": {"$in": [PUBLISHED_ID, PENDING_ID, REJECTED_ID]}})
        await db.whatsapp_messages().delete_many({"property_id": {"$in": [PUBLISHED_ID, PENDING_ID, REJECTED_ID]}})
        await db.whatsapp_sessions().delete_many({})

        await db.properties().insert_one({
            "id": PUBLISHED_ID,
            "title": "3 BHK Sky Villa & Terrace — Indiranagar",
            "description": (
                "Luxury 3 BHK home with private deck, Italian marble & 24/7 security. "
                + ("Very spacious living room with natural light. " * 20)
            ),
            "category": "apartment",
            "sub_category": "3 BHK",
            "price": 24500000,
            "price_negotiable": True,
            "location": {
                "address": "100 Feet Road, Indiranagar",
                "city": "Bengaluru",
                "state": "Karnataka",
                "pincode": "560038",
            },
            "area": {"size": 2150, "unit": "sqft"},
            "bedrooms": 3,
            "bathrooms": 3,
            "amenities": ["Swimming Pool", "Gym", "Clubhouse", "EV Charging"],
            "images": [{"url": f"data:image/png;base64,{TINY_PNG_B64}"}],
            "status": "published",
            "created_at": now_iso(),
            "updated_at": now_iso(),
        })
        await db.properties().insert_one({
            "id": PENDING_ID,
            "title": "Unpublished Pending Plot",
            "description": "Private draft listing",
            "category": "plot",
            "price": 5000000,
            "location": {"city": "Bengaluru", "state": "Karnataka"},
            "area": {"size": 1200, "unit": "sqft"},
            "status": "pending_verification",
            "created_at": now_iso(),
            "updated_at": now_iso(),
        })
        await db.properties().insert_one({
            "id": REJECTED_ID,
            "title": "Rejected Private Property",
            "description": "Should never be shared",
            "category": "residential",
            "price": 7500000,
            "location": {"city": "Mysuru", "state": "Karnataka"},
            "area": {"size": 1500, "unit": "sqft"},
            "status": "rejected",
            "created_at": now_iso(),
            "updated_at": now_iso(),
        })

    asyncio.run(_run())


@pytest.fixture(autouse=True)
def setup_data():
    _seed_test_properties()
    yield


def _admin_headers():
    import asyncio

    async def _ensure_admin():
        await db.users().delete_many({"id": "admin-wa-test-id"})
        await db.users().insert_one({
            "id": "admin-wa-test-id",
            "name": "Test Admin",
            "email": "admin-wa-test@visitsarva.in",
            "role": "admin",
            "is_active": True,
        })

    asyncio.run(_ensure_admin())
    token = auth_utils.create_access_token("admin-wa-test-id", "admin")
    return {"Authorization": f"Bearer {token}"}


def test_public_config_status_exposes_no_secrets(monkeypatch):
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "secret-token-should-never-leak")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "1234567890")
    res = client.get("/api/whatsapp/config-status")
    assert res.status_code == 200
    body = res.json()
    assert body["cloud_api_enabled"] is True
    assert body["click_to_chat_enabled"] is True
    assert "secret-token-should-never-leak" not in res.text


def test_property_share_endpoint_published_and_encoding():
    res = client.post("/api/whatsapp/property-share", json={"property_id": PUBLISHED_ID, "source": "card"})
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert data["property_url"] == f"https://www.visitsarva.com/properties/{PUBLISHED_ID}"

    msg = data["message"]
    assert "Hello! I found this property on Visit Sarva." in msg
    assert "Property Name: 3 BHK Sky Villa & Terrace — Indiranagar" in msg
    assert "Property Type: Apartment (3 BHK)" in msg
    assert "Listing Type: Buy" in msg
    assert "Location: 100 Feet Road, Indiranagar, Bengaluru, Karnataka, 560038" in msg
    assert "Price: ₹ 2.45 Cr (Negotiable)" in msg
    assert "BHK: 3 BHK" in msg
    assert "Area: 2,150 sqft" in msg
    assert "Amenities: Swimming Pool, Gym, Clubhouse, EV Charging" in msg
    assert f"Property ID: {PUBLISHED_ID}" in msg
    assert f"https://www.visitsarva.com/properties/{PUBLISHED_ID}" in msg
    assert "..." in msg  # Long description truncated cleanly

    wa_url = data["whatsapp_url"]
    assert wa_url.startswith("https://wa.me/?text=")
    assert "%20" in wa_url
    assert "%26" in wa_url  # '&' properly URL-encoded
    assert len(wa_url) < 3500


def test_unpublished_or_missing_property_cannot_be_shared():
    for pid in (PENDING_ID, REJECTED_ID):
        r1 = client.post("/api/whatsapp/property-share", json={"property_id": pid, "source": "detail"})
        assert r1.status_code == 403
        r2 = client.post("/api/whatsapp/send-property-details", json={
            "property_id": pid,
            "phone_number": "+919876543210",
            "consent": True,
        })
        assert r2.status_code == 403

    r_missing = client.post("/api/whatsapp/property-share", json={"property_id": "non-existent", "source": "card"})
    assert r_missing.status_code == 404


def test_send_property_details_validation_and_consent():
    # Missing consent
    res_no_consent = client.post("/api/whatsapp/send-property-details", json={
        "property_id": PUBLISHED_ID,
        "phone_number": "+919876543210",
        "consent": False,
    })
    assert res_no_consent.status_code == 400

    # Invalid phone numbers (missing country code, too short, letters, all zeros)
    for bad_phone in ("9876543210", "12345", "+91abc123", "+910000000000"):
        res_bad = client.post("/api/whatsapp/send-property-details", json={
            "property_id": PUBLISHED_ID,
            "phone_number": bad_phone,
            "consent": True,
        })
        assert res_bad.status_code == 422


def test_send_property_details_unconfigured_returns_503_with_fallback(monkeypatch):
    for var in (
        "WHATSAPP_ACCESS_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "WHATSAPP_BUSINESS_ACCOUNT_ID",
        "WHATSAPP_API_VERSION",
        "WHATSAPP_VERIFY_TOKEN",
        "WHATSAPP_TEMPLATE_NAME",
    ):
        monkeypatch.delenv(var, raising=False)

    res = client.post("/api/whatsapp/send-property-details", json={
        "property_id": PUBLISHED_ID,
        "phone_number": "+91 98765 43210",
        "consent": True,
    })
    assert res.status_code == 503
    data = res.json()
    assert data["sent"] is False
    assert data["status"] == "failed"
    assert data["code"] == "cloud_api_not_configured"
    assert data["fallback_url"].startswith("https://wa.me/919876543210?text=")

    # Verify status endpoint reflects failed accurately
    st = client.get(f"/api/whatsapp/message-status/{data['message_id']}")
    assert st.status_code == 200
    st_data = st.json()
    assert st_data["status"] == "failed"
    assert st_data["consent_given"] is True
    assert "9876543210" not in st_data["recipient_masked"]
    assert st_data["recipient_masked"].endswith("3210")


def test_send_property_details_cloud_api_success_and_webhook_updates(monkeypatch):
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "test-access-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "10987654321")
    monkeypatch.setenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "20987654321")
    monkeypatch.setenv("WHATSAPP_API_VERSION", "v21.0")
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "my-verify-token-123")
    monkeypatch.setenv("WHATSAPP_TEMPLATE_NAME", "property_details_share")
    monkeypatch.setenv("WHATSAPP_TEMPLATE_LANG", "en")

    captured = {}

    async def mock_post(self, url, headers=None, json=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return httpx.Response(
            200,
            json={
                "messaging_product": "whatsapp",
                "contacts": [{"input": "919876543210", "wa_id": "919876543210"}],
                "messages": [{"id": "wamid.HBgMOTE5ODc2NTQzMjEwFQIAERgSMTIz"}],
            },
        )

    with patch.object(httpx.AsyncClient, "post", new=mock_post):
        res = client.post("/api/whatsapp/send-property-details", json={
            "property_id": PUBLISHED_ID,
            "phone_number": "+91 98765 43210",
            "consent": True,
        })

    assert res.status_code == 200
    data = res.json()
    assert data["sent"] is True
    assert data["status"] == "sent"
    assert data["wa_message_id"] == "wamid.HBgMOTE5ODc2NTQzMjEwFQIAERgSMTIz"
    assert captured["url"] == "https://graph.facebook.com/v21.0/10987654321/messages"
    assert captured["json"]["type"] == "template"
    assert captured["json"]["template"]["name"] == "property_details_share"

    # Webhook verification handshake
    v_ok = client.get(
        "/api/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "my-verify-token-123", "hub.challenge": "998877"},
    )
    assert v_ok.status_code == 200
    assert v_ok.text == "998877"

    v_bad = client.get(
        "/api/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "998877"},
    )
    assert v_bad.status_code == 403

    # Webhook status update: delivered -> read
    for status_name in ("delivered", "read"):
        wh = client.post("/api/whatsapp/webhook", json={
            "entry": [{
                "changes": [{
                    "value": {
                        "statuses": [{
                            "id": "wamid.HBgMOTE5ODc2NTQzMjEwFQIAERgSMTIz",
                            "status": status_name,
                        }]
                    }
                }]
            }]
        })
        assert wh.status_code == 200
        st = client.get(f"/api/whatsapp/message-status/{data['message_id']}").json()
        assert st["status"] == status_name

    # Duplicate send within 5 minutes blocked cleanly
    dup = client.post("/api/whatsapp/send-property-details", json={
        "property_id": PUBLISHED_ID,
        "phone_number": "+919876543210",
        "consent": True,
    })
    assert dup.status_code == 429
    assert dup.json()["fallback_url"].startswith("https://wa.me/919876543210?text=")


def test_send_property_details_cloud_api_failure_handled(monkeypatch):
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "test-access-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "10987654321")
    monkeypatch.setenv("WHATSAPP_TEMPLATE_NAME", "property_details_share")

    async def mock_post_err(self, url, headers=None, json=None):
        return httpx.Response(
            400,
            json={
                "error": {
                    "message": "Recipient phone number not in allowed list",
                    "code": 131026,
                }
            },
        )

    with patch.object(httpx.AsyncClient, "post", new=mock_post_err):
        res = client.post("/api/whatsapp/send-property-details", json={
            "property_id": PUBLISHED_ID,
            "phone_number": "+919111122223",
            "consent": True,
        })

    assert res.status_code == 400
    data = res.json()
    assert data["sent"] is False
    assert data["status"] == "failed"
    assert data["code"] == "invalid_recipient"
    assert data["fallback_url"].startswith("https://wa.me/919111122223?text=")


def test_og_preview_and_image_proxy():
    res = client.get(f"/api/whatsapp/property-preview/{PUBLISHED_ID}")
    assert res.status_code == 200
    assert 'property="og:title"' in res.text
    assert 'property="og:description"' in res.text
    assert f'property="og:url" content="https://www.visitsarva.com/properties/{PUBLISHED_ID}"' in res.text
    assert f'property="og:image" content="http://testserver/api/whatsapp/property-image/{PUBLISHED_ID}"' in res.text

    # Crawler UA on /properties/{id}
    crawler = client.get(f"/properties/{PUBLISHED_ID}", headers={"User-Agent": "WhatsApp/2.23.20.0 A"})
    assert crawler.status_code == 200
    assert 'property="og:title"' in crawler.text

    # Base64 cover image decoded cleanly as PNG
    img_res = client.get(f"/api/whatsapp/property-image/{PUBLISHED_ID}")
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/png"
    assert img_res.content == base64.b64decode(TINY_PNG_B64)

    # Unpublished property preview returns 404
    unpub = client.get(f"/api/whatsapp/property-preview/{PENDING_ID}")
    assert unpub.status_code == 404


def test_admin_whatsapp_messages_endpoint(monkeypatch):
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "super-secret-token")
    unauth = client.get("/api/admin/whatsapp/messages")
    assert unauth.status_code in (401, 403)

    # Seed one record
    client.post("/api/whatsapp/send-property-details", json={
        "property_id": PUBLISHED_ID,
        "phone_number": "+919876543210",
        "consent": True,
    })

    auth = client.get("/api/admin/whatsapp/messages", headers=_admin_headers())
    assert auth.status_code == 200
    data = auth.json()
    assert "items" in data
    assert "counts" in data
    assert "config" in data
    assert "super-secret-token" not in auth.text
    assert len(data["items"]) >= 1
    assert "recipient_hash" not in data["items"][0]
    assert data["items"][0]["recipient_masked"].endswith("3210")


def test_legacy_twilio_webhook_preserved():
    res = client.post("/api/whatsapp-webhook", data={"From": "whatsapp:+919876543210", "Body": "Hello"})
    assert res.status_code == 200
    assert "<Response><Message>" in res.text
