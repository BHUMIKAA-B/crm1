"""WhatsApp sharing, Cloud API automated delivery, webhooks, OG previews, and admin activity."""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

import auth as auth_utils
import db
from models import (
    WhatsAppSendDetailsRequest,
    WhatsAppShareRequest,
    new_id,
    now_iso,
)
from services.whatsapp_cloud import (
    DEFAULT_OG_IMAGE,
    build_property_cover_image_url,
    build_property_url,
    build_property_whatsapp_message,
    build_wa_me_url,
    format_area_str,
    format_location_str,
    format_price_inr,
    get_cloud_api_config,
    get_public_site_url,
    hash_phone,
    mask_phone,
    normalize_phone_e164,
    send_property_via_cloud_api,
)

log = logging.getLogger("visitsarva.whatsapp_router")

router = APIRouter(prefix="/api", tags=["whatsapp"])

CONSENT_TEXT = (
    "I agree to receive the selected property details and related communication "
    "from Visit Sarva through WhatsApp."
)


# ── Legacy Twilio inbound webhook (preserved) ─────────────────────────────────

@router.post("/whatsapp-webhook")
async def inbound_whatsapp(request: Request) -> Response:
    """Handle incoming WhatsApp messages from Twilio (preserved legacy route)."""
    form = await request.form()
    from_number = form.get("From", "")
    body = form.get("Body", "")

    log.info("Received inbound Twilio WhatsApp from %s", mask_phone(str(from_number)))
    _ = body  # acknowledged

    reply_text = (
        "Thank you for contacting VisitSarva. "
        "We'll get back to you shortly."
    )
    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response><Message>" + html.escape(reply_text) + "</Message></Response>"
    )
    return Response(content=twiml, media_type="application/xml")


# ── Public WhatsApp configuration readiness (non-sensitive) ───────────────────

@router.get("/whatsapp/config-status")
async def whatsapp_public_config_status():
    cfg = get_cloud_api_config()
    return {
        "cloud_api_enabled": cfg["sending_configured"],
        "template_configured": cfg["template_configured"],
        "click_to_chat_enabled": True,
    }


# ── Customer-initiated property share (click-to-chat) ─────────────────────────

@router.post("/whatsapp/property-share")
async def create_property_share(payload: WhatsAppShareRequest):
    """Fetch authoritative property from MongoDB and return formatted wa.me click-to-chat payload."""
    prop = await db.properties().find_one({"id": payload.property_id}, {"_id": 0})
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    if prop.get("status") != "published":
        raise HTTPException(status_code=403, detail="Only published properties can be shared")

    message = build_property_whatsapp_message(prop)
    whatsapp_url = build_wa_me_url(message)
    property_url = build_property_url(prop["id"])

    try:
        await db.whatsapp_share_events().insert_one({
            "id": new_id(),
            "property_id": prop["id"],
            "property_title": prop.get("title", ""),
            "source": payload.source,
            "channel": "wa_me",
            "created_at": now_iso(),
        })
    except Exception:
        log.warning("Could not persist whatsapp_share_event for %s", prop["id"])

    return {
        "ok": True,
        "property_id": prop["id"],
        "property_title": prop.get("title", ""),
        "property_url": property_url,
        "message": message,
        "whatsapp_url": whatsapp_url,
    }


# ── Automated Cloud API delivery ("Send Details to My WhatsApp") ──────────────

@router.post("/whatsapp/send-property-details")
async def send_property_details_whatsapp(payload: WhatsAppSendDetailsRequest):
    """Validate consent, phone, and property visibility, then send via official Meta Cloud API."""
    if payload.consent is not True:
        raise HTTPException(
            status_code=400,
            detail="Explicit WhatsApp communication consent is required.",
        )

    try:
        e164_phone = normalize_phone_e164(payload.phone_number)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    prop = await db.properties().find_one({"id": payload.property_id}, {"_id": 0})
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")
    if prop.get("status") != "published":
        raise HTTPException(
            status_code=403,
            detail="Private or unpublished properties cannot be shared via automated messaging.",
        )

    message = build_property_whatsapp_message(prop)
    fallback_url = build_wa_me_url(message, e164_phone)
    phone_h = hash_phone(e164_phone)
    masked = mask_phone(e164_phone)

    # Anti-spam / policy check: avoid repeatedly sending the same property within 5 minutes
    cutoff_recent = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    recent = await db.whatsapp_messages().find_one({
        "property_id": prop["id"],
        "recipient_hash": phone_h,
        "status": {"$in": ["sent", "delivered", "read"]},
        "created_at": {"$gte": cutoff_recent},
    })
    if recent:
        return JSONResponse(
            status_code=429,
            content={
                "ok": False,
                "sent": False,
                "status": "rate_limited",
                "code": "duplicate_recent_send",
                "detail": "Property details were already sent to this number recently. Please check WhatsApp or use click-to-chat.",
                "fallback_url": fallback_url,
            },
        )

    # Check if customer has an open 24-hour customer service window via inbound webhook
    within_24h = False
    session = await db.whatsapp_sessions().find_one({"phone_hash": phone_h})
    if session and session.get("last_inbound_at"):
        try:
            last_in = datetime.fromisoformat(str(session["last_inbound_at"]).replace("Z", "+00:00"))
            if datetime.now(timezone.utc) - last_in <= timedelta(hours=24):
                within_24h = True
        except Exception:
            within_24h = False

    msg_id = new_id()
    created_ts = now_iso()
    record = {
        "id": msg_id,
        "property_id": prop["id"],
        "property_title": prop.get("title", ""),
        "recipient_masked": masked,
        "recipient_hash": phone_h,
        "consent_given": True,
        "consent_text": CONSENT_TEXT,
        "consent_timestamp": created_ts,
        "delivery_method": "cloud_api",
        "status": "pending",
        "wa_message_id": None,
        "error_code": None,
        "error_reason": None,
        "created_at": created_ts,
        "updated_at": created_ts,
    }
    await db.whatsapp_messages().insert_one(record)

    result = await send_property_via_cloud_api(
        to_e164=e164_phone,
        prop=prop,
        within_24h_window=within_24h,
    )

    updated_ts = now_iso()
    if result.get("sent"):
        await db.whatsapp_messages().update_one(
            {"id": msg_id},
            {
                "$set": {
                    "status": "sent",
                    "wa_message_id": result.get("wa_message_id"),
                    "delivery_mode": result.get("delivery_mode"),
                    "updated_at": updated_ts,
                }
            },
        )
        return {
            "ok": True,
            "sent": True,
            "message_id": msg_id,
            "wa_message_id": result.get("wa_message_id"),
            "status": "sent",
            "recipient_masked": masked,
            "property_id": prop["id"],
            "property_title": prop.get("title", ""),
            "delivery_mode": result.get("delivery_mode"),
            "fallback_url": fallback_url,
        }

    code = result.get("code", "delivery_failed")
    reason = result.get("error_reason", "WhatsApp Cloud API could not deliver this message.")
    await db.whatsapp_messages().update_one(
        {"id": msg_id},
        {
            "$set": {
                "status": "failed",
                "error_code": code,
                "error_reason": reason,
                "updated_at": updated_ts,
            }
        },
    )

    if code in ("cloud_api_not_configured", "template_required", "outside_24h_window"):
        http_status = 503
    elif code == "invalid_recipient":
        http_status = 400
    elif code == "rate_limited":
        http_status = 429
    else:
        http_status = 502

    return JSONResponse(
        status_code=http_status,
        content={
            "ok": False,
            "sent": False,
            "message_id": msg_id,
            "status": "failed",
            "code": code,
            "detail": reason,
            "recipient_masked": masked,
            "fallback_url": fallback_url,
        },
    )


# ── Message status polling ────────────────────────────────────────────────────

@router.get("/whatsapp/message-status/{message_id}")
async def get_whatsapp_message_status(message_id: str):
    doc = await db.whatsapp_messages().find_one(
        {"id": message_id},
        {"_id": 0, "recipient_hash": 0},
    )
    if not doc:
        raise HTTPException(status_code=404, detail="WhatsApp message record not found")
    return doc


# ── Official Meta WhatsApp Cloud API Webhook ──────────────────────────────────

@router.get("/whatsapp/webhook")
async def verify_meta_whatsapp_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
):
    """Handle Meta WhatsApp Cloud API webhook verification handshake."""
    expected_token = os.environ.get("WHATSAPP_VERIFY_TOKEN", "").strip()
    if (
        hub_mode == "subscribe"
        and expected_token
        and hub_verify_token
        and hmac.compare_digest(hub_verify_token, expected_token)
    ):
        return PlainTextResponse(content=hub_challenge or "", status_code=200)
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@router.post("/whatsapp/webhook")
async def receive_meta_whatsapp_webhook(request: Request):
    """Receive delivery status updates (sent/delivered/read/failed) and inbound customer replies."""
    raw_body = await request.body()

    app_secret = os.environ.get("WHATSAPP_APP_SECRET", "").strip()
    if app_secret:
        sig_header = request.headers.get("X-Hub-Signature-256", "")
        expected_sig = "sha256=" + hmac.new(
            app_secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        if not sig_header or not hmac.compare_digest(sig_header, expected_sig):
            raise HTTPException(status_code=403, detail="Invalid webhook signature")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    entries = body.get("entry") if isinstance(body, dict) else None
    if not isinstance(entries, list):
        return {"ok": True}

    status_map = {
        "sent": "sent",
        "delivered": "delivered",
        "read": "read",
        "failed": "failed",
    }

    for entry in entries:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}

            # Delivery status updates
            for st in value.get("statuses") or []:
                wa_id = st.get("id")
                raw_st = str(st.get("status") or "").lower()
                mapped_status = status_map.get(raw_st)
                if not wa_id or not mapped_status:
                    continue
                updates: dict = {
                    "status": mapped_status,
                    "updated_at": now_iso(),
                }
                if mapped_status == "failed":
                    errs = st.get("errors") or []
                    if errs and isinstance(errs, list):
                        first_err = errs[0] if isinstance(errs[0], dict) else {}
                        updates["error_code"] = str(first_err.get("code") or "webhook_failed")
                        updates["error_reason"] = str(
                            first_err.get("message") or first_err.get("title") or "Delivery failed"
                        )
                await db.whatsapp_messages().update_one(
                    {"wa_message_id": wa_id},
                    {"$set": updates},
                )

            # Inbound customer messages -> opens 24-hour customer service window
            for msg in value.get("messages") or []:
                sender_digits = re.sub(r"\D", "", str(msg.get("from") or ""))
                if sender_digits:
                    p_hash = hash_phone(f"+{sender_digits}")
                    await db.whatsapp_sessions().update_one(
                        {"phone_hash": p_hash},
                        {
                            "$set": {
                                "phone_hash": p_hash,
                                "last_inbound_at": now_iso(),
                                "updated_at": now_iso(),
                            }
                        },
                        upsert=True,
                    )

    return {"ok": True}


# ── Open Graph link preview & cover image proxy for crawlers ──────────────────

@router.get("/whatsapp/property-image/{pid}")
async def property_cover_image(pid: str):
    """Serve a public HTTPS image for a published property (decodes base64 data URIs if needed)."""
    prop = await db.properties().find_one({"id": pid, "status": "published"}, {"_id": 0, "images": 1})
    if not prop:
        return RedirectResponse(url=DEFAULT_OG_IMAGE, status_code=302)

    images = prop.get("images") or []
    raw_url = ""
    if isinstance(images, list) and images:
        first = images[0]
        raw_url = first.get("url") if isinstance(first, dict) else (first if isinstance(first, str) else "")
        raw_url = (raw_url or "").strip()

    if raw_url.startswith("https://") or raw_url.startswith("http://"):
        return RedirectResponse(url=raw_url, status_code=302)

    m = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", raw_url, re.DOTALL)
    if m:
        mime = m.group(1)
        try:
            raw_bytes = base64.b64decode(m.group(2))
            return Response(
                content=raw_bytes,
                media_type=mime,
                headers={"Cache-Control": "public, max-age=86400"},
            )
        except Exception:
            pass

    return RedirectResponse(url=DEFAULT_OG_IMAGE, status_code=302)


def render_property_og_html(prop: Optional[dict], pid: str, request_base_url: Optional[str] = None) -> str:
    """Render crawler-readable Open Graph HTML for a property URL."""
    site_url = get_public_site_url()
    canonical_url = f"{site_url}/properties/{pid}"

    if not prop or prop.get("status") != "published":
        title = "Property Listing | Visit Sarva"
        desc = "Explore verified zero-brokerage properties on Visit Sarva."
        img = DEFAULT_OG_IMAGE
    else:
        raw_title = str(prop.get("title") or "Property Listing").strip()
        price_str = format_price_inr(prop.get("price"), prop.get("category"))
        loc_str = format_location_str(prop.get("location"))
        area_str = format_area_str(prop.get("area"))
        bedrooms = prop.get("bedrooms")
        bhk_str = f"{int(bedrooms)} BHK" if isinstance(bedrooms, (int, float)) and bedrooms > 0 else ""

        title_parts = [raw_title]
        if price_str:
            title_parts.append(price_str)
        title = " | ".join(title_parts) + " — Visit Sarva"

        meta_bits = [bit for bit in [bhk_str, area_str, loc_str] if bit]
        raw_desc = re.sub(r"\s+", " ", str(prop.get("description") or "").strip())
        summary_prefix = " · ".join(meta_bits)
        if summary_prefix and raw_desc:
            desc = f"{summary_prefix} — {raw_desc}"
        else:
            desc = summary_prefix or raw_desc or "Verified zero-brokerage property on Visit Sarva."
        if len(desc) > 220:
            desc = desc[:217].rstrip() + "..."

        img = build_property_cover_image_url(prop, base_url=request_base_url or site_url)

    e_title = html.escape(title, quote=True)
    e_desc = html.escape(desc, quote=True)
    e_url = html.escape(canonical_url, quote=True)
    e_img = html.escape(img, quote=True)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>{e_title}</title>
  <meta name="description" content="{e_desc}" />
  <link rel="canonical" href="{e_url}" />
  <meta property="og:site_name" content="Visit Sarva" />
  <meta property="og:type" content="website" />
  <meta property="og:title" content="{e_title}" />
  <meta property="og:description" content="{e_desc}" />
  <meta property="og:url" content="{e_url}" />
  <meta property="og:image" content="{e_img}" />
  <meta property="og:image:secure_url" content="{e_img}" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{e_title}" />
  <meta name="twitter:description" content="{e_desc}" />
  <meta name="twitter:image" content="{e_img}" />
</head>
<body>
  <h1>{e_title}</h1>
  <p>{e_desc}</p>
  <p><a href="{e_url}">View Complete Property Details on Visit Sarva</a></p>
</body>
</html>"""


@router.get("/whatsapp/property-preview/{pid}", response_class=HTMLResponse)
async def property_og_preview(pid: str, request: Request):
    """Serve Open Graph HTML metadata for WhatsApp and social link-preview crawlers."""
    prop = await db.properties().find_one({"id": pid, "status": "published"}, {"_id": 0})
    base_url = str(request.base_url).rstrip("/") if request.base_url else get_public_site_url()
    if base_url.startswith("http://") and "visitsarva.com" in base_url:
        base_url = base_url.replace("http://", "https://", 1)
    html_doc = render_property_og_html(prop, pid, request_base_url=base_url)
    status = 200 if prop else 404
    return HTMLResponse(
        content=html_doc,
        status_code=status,
        headers={"Cache-Control": "public, max-age=300"},
    )


# ── Admin Dashboard WhatsApp Activity endpoints ───────────────────────────────

@router.get("/admin/whatsapp/messages")
async def admin_list_whatsapp_messages(
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100,
    _: dict = Depends(auth_utils.require_roles("admin")),
):
    """List automated WhatsApp property messages (masked numbers, no tokens) for Admin Dashboard."""
    query: dict = {}
    if status and status != "all":
        query["status"] = status
    if search:
        s = search.strip()
        query["$or"] = [
            {"property_title": {"$regex": s, "$options": "i"}},
            {"property_id": {"$regex": s, "$options": "i"}},
            {"recipient_masked": {"$regex": s, "$options": "i"}},
        ]

    safe_limit = max(1, min(limit, 500))
    items = await (
        db.whatsapp_messages()
        .find(query, {"_id": 0, "recipient_hash": 0})
        .sort("created_at", -1)
        .limit(safe_limit)
        .to_list(safe_limit)
    )

    counts = {
        "total": await db.whatsapp_messages().count_documents({}),
        "pending": await db.whatsapp_messages().count_documents({"status": "pending"}),
        "sent": await db.whatsapp_messages().count_documents({"status": "sent"}),
        "delivered": await db.whatsapp_messages().count_documents({"status": "delivered"}),
        "read": await db.whatsapp_messages().count_documents({"status": "read"}),
        "failed": await db.whatsapp_messages().count_documents({"status": "failed"}),
    }

    return {
        "items": items,
        "counts": counts,
        "config": get_cloud_api_config(),
    }
