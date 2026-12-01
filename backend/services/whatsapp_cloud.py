"""Official Meta WhatsApp Business Platform Cloud API service & message formatter."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import re
from typing import Any, Optional
from urllib.parse import quote

import httpx

log = logging.getLogger("visitsarva.whatsapp_cloud")

DEFAULT_PUBLIC_SITE_URL = "https://www.visitsarva.com"
DEFAULT_API_VERSION = "v21.0"
DEFAULT_OG_IMAGE = (
    "https://images.pexels.com/photos/36676879/pexels-photo-36676879.jpeg"
    "?auto=compress&cs=tinysrgb&w=1200"
)

REQUIRED_ENV_VARS = (
    "WHATSAPP_ACCESS_TOKEN",
    "WHATSAPP_PHONE_NUMBER_ID",
    "WHATSAPP_BUSINESS_ACCOUNT_ID",
    "WHATSAPP_API_VERSION",
    "WHATSAPP_VERIFY_TOKEN",
)

CATEGORY_LABELS = {
    "residential": "Residential",
    "commercial": "Commercial",
    "plot": "Plot",
    "agriculture": "Agriculture",
    "apartment": "Apartment",
    "rental": "Rental",
    "industrial": "Industrial",
    "construction_interior": "Construction & Interior",
}

STATUS_LABELS = {
    "published": "Available (Published)",
    "verified": "Verified",
    "sold": "Sold",
    "rented": "Rented",
}


def get_public_site_url() -> str:
    url = os.environ.get("PUBLIC_SITE_URL", DEFAULT_PUBLIC_SITE_URL).strip()
    return (url or DEFAULT_PUBLIC_SITE_URL).rstrip("/")


def get_cloud_api_config() -> dict[str, Any]:
    """Return non-sensitive readiness flags for Meta WhatsApp Cloud API."""
    access_token = os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    business_account_id = os.environ.get("WHATSAPP_BUSINESS_ACCOUNT_ID", "").strip()
    api_version = os.environ.get("WHATSAPP_API_VERSION", "").strip()
    verify_token = os.environ.get("WHATSAPP_VERIFY_TOKEN", "").strip()
    template_name = os.environ.get("WHATSAPP_TEMPLATE_NAME", "").strip()
    template_lang = os.environ.get("WHATSAPP_TEMPLATE_LANG", "en").strip() or "en"

    missing = []
    if not access_token:
        missing.append("WHATSAPP_ACCESS_TOKEN")
    if not phone_number_id:
        missing.append("WHATSAPP_PHONE_NUMBER_ID")
    if not business_account_id:
        missing.append("WHATSAPP_BUSINESS_ACCOUNT_ID")
    if not api_version:
        missing.append("WHATSAPP_API_VERSION")
    if not verify_token:
        missing.append("WHATSAPP_VERIFY_TOKEN")

    sending_configured = bool(access_token and phone_number_id)
    webhook_configured = bool(verify_token)
    fully_configured = len(missing) == 0

    return {
        "configured": fully_configured,
        "sending_configured": sending_configured,
        "webhook_configured": webhook_configured,
        "template_configured": bool(template_name),
        "template_name_set": bool(template_name),
        "template_lang": template_lang,
        "api_version": api_version or DEFAULT_API_VERSION,
        "missing_env_vars": missing,
    }


def normalize_phone_e164(raw_phone: str) -> str:
    """Validate and normalize an international WhatsApp number with country code to E.164."""
    if not isinstance(raw_phone, str):
        raise ValueError("Phone number is required.")

    cleaned = raw_phone.strip()
    if cleaned.lower().startswith("whatsapp:"):
        cleaned = cleaned[9:].strip()

    # Allow only digits, +, spaces, dashes, parentheses, and dots
    if re.search(r"[^\d+\s\-().]", cleaned):
        raise ValueError("Phone number contains invalid characters.")

    compact = re.sub(r"[\s\-().]+", "", cleaned)
    if compact.startswith("00"):
        compact = "+" + compact[2:]

    if not compact.startswith("+"):
        # Require explicit country code: 11-15 digits starting with [1-9]
        # (10-digit numbers without +91/country code are rejected so country code is explicit)
        if re.fullmatch(r"[1-9]\d{10,14}", compact):
            compact = "+" + compact
        else:
            raise ValueError(
                "Please enter a valid WhatsApp mobile number including country code (e.g., +91 9876543210)."
            )

    digits = compact[1:]
    if not re.fullmatch(r"[1-9]\d{9,14}", digits):
        raise ValueError(
            "Please enter a valid WhatsApp mobile number with country code (10 to 15 digits, e.g., +91 9876543210)."
        )

    # Reject obviously fake all-zero or single-repeated-digit subscriber numbers
    if len(set(digits)) == 1 or digits[2:] == "0" * len(digits[2:]):
        raise ValueError("Please enter a valid WhatsApp mobile number.")

    return f"+{digits}"


def mask_phone(e164_phone: str) -> str:
    """Mask middle digits of an E.164 phone number for admin display and logs."""
    if not e164_phone:
        return "—"
    s = str(e164_phone).strip()
    if len(s) <= 6:
        return s[:2] + "•" * max(1, len(s) - 2)
    prefix = s[:3]
    suffix = s[-4:]
    masked_len = max(2, len(s) - len(prefix) - len(suffix))
    return f"{prefix}{'•' * masked_len}{suffix}"


def hash_phone(e164_phone: str) -> str:
    """One-way HMAC-SHA256 hash so we can enforce rate limits/24h window without storing raw numbers."""
    secret = os.environ.get("JWT_SECRET", "visitsarva-wa-salt").encode("utf-8")
    return hmac.new(secret, e164_phone.encode("utf-8"), hashlib.sha256).hexdigest()


def format_price_inr(price: Any, category: Optional[str] = None) -> str:
    if price is None or price == "":
        return ""
    try:
        n = float(price)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    if n >= 1e7:
        formatted = f"₹ {n / 1e7:.2f} Cr"
    elif n >= 1e5:
        formatted = f"₹ {n / 1e5:.2f} L"
    else:
        formatted = f"₹ {int(round(n)):,}"
    if category == "rental":
        formatted += " /month"
    return formatted


def format_area_str(area: Any) -> str:
    if not isinstance(area, dict):
        return ""
    size = area.get("size")
    if size is None or size == "":
        return ""
    try:
        num = float(size)
    except (TypeError, ValueError):
        return ""
    if num <= 0:
        return ""
    unit = (area.get("unit") or "sqft").strip()
    if num.is_integer():
        return f"{int(num):,} {unit}"
    return f"{num:,.2f} {unit}"


def format_location_str(location: Any) -> str:
    if not isinstance(location, dict):
        return ""
    parts = [
        str(location.get("address") or "").strip(),
        str(location.get("city") or "").strip(),
        str(location.get("state") or "").strip(),
        str(location.get("pincode") or "").strip(),
    ]
    return ", ".join(p for p in parts if p)


def build_property_url(property_id: str) -> str:
    return f"{get_public_site_url()}/properties/{property_id}"


def build_property_cover_image_url(prop: dict, base_url: Optional[str] = None) -> str:
    """Return a public HTTPS image URL for Open Graph previews."""
    site_base = (base_url or get_public_site_url()).rstrip("/")
    images = prop.get("images") or []
    if isinstance(images, list) and images:
        first = images[0]
        raw_url = first.get("url") if isinstance(first, dict) else (first if isinstance(first, str) else "")
        raw_url = (raw_url or "").strip()
        if raw_url.startswith("https://"):
            return raw_url
        if raw_url.startswith("http://"):
            return raw_url
        if raw_url.startswith("data:image/") and prop.get("id"):
            return f"{site_base}/api/whatsapp/property-image/{prop['id']}"
    return DEFAULT_OG_IMAGE


def build_property_whatsapp_message(prop: dict, max_desc_chars: int = 500) -> str:
    """Format a complete, readable WhatsApp property message from an authoritative DB property record."""
    pid = str(prop.get("id") or "").strip()
    title = str(prop.get("title") or "").strip()
    category = str(prop.get("category") or "").strip()
    sub_category = str(prop.get("sub_category") or "").strip()

    prop_type = CATEGORY_LABELS.get(category, category.replace("_", " ").title() if category else "")
    if sub_category and sub_category.lower() not in prop_type.lower():
        prop_type = f"{prop_type} ({sub_category})" if prop_type else sub_category

    listing_type = "Rent" if category == "rental" else ("Buy" if category else "")
    location_str = format_location_str(prop.get("location"))
    price_str = format_price_inr(prop.get("price"), category)
    if price_str and prop.get("price_negotiable"):
        price_str += " (Negotiable)"

    bedrooms = prop.get("bedrooms")
    bhk_str = f"{int(bedrooms)} BHK" if isinstance(bedrooms, (int, float)) and bedrooms > 0 else ""

    area_str = format_area_str(prop.get("area"))

    raw_desc = re.sub(r"\s+", " ", str(prop.get("description") or "").strip())
    if max_desc_chars and len(raw_desc) > max_desc_chars:
        raw_desc = raw_desc[: max_desc_chars - 3].rstrip() + "..."

    amenities_list = [str(a).strip() for a in (prop.get("amenities") or []) if str(a).strip()]
    amenities_str = ", ".join(amenities_list)

    raw_status = str(prop.get("status") or "").strip()
    status_str = STATUS_LABELS.get(raw_status, raw_status.replace("_", " ").title() if raw_status else "")

    lines = [
        "Hello! I found this property on Visit Sarva.",
        "",
        "PROPERTY DETAILS",
        "",
    ]
    if title:
        lines.append(f"Property Name: {title}")
    if prop_type:
        lines.append(f"Property Type: {prop_type}")
    if listing_type:
        lines.append(f"Listing Type: {listing_type}")
    if location_str:
        lines.append(f"Location: {location_str}")
    if price_str:
        lines.append(f"Price: {price_str}")
    if bhk_str:
        lines.append(f"BHK: {bhk_str}")
    if area_str:
        lines.append(f"Area: {area_str}")
    if raw_desc:
        lines.append(f"Property Description: {raw_desc}")
    if amenities_str:
        lines.append(f"Amenities: {amenities_str}")
    if status_str:
        lines.append(f"Property Status: {status_str}")
    if pid:
        lines.append(f"Property ID: {pid}")

    property_url = build_property_url(pid) if pid else get_public_site_url()
    lines.extend([
        "",
        "View Complete Property Details:",
        property_url,
        "",
        "Visit Sarva",
        get_public_site_url(),
    ])
    return "\n".join(lines)


def build_wa_me_url(message: str, recipient_phone: str = "") -> str:
    """Build an official wa.me click-to-chat URL."""
    digits = re.sub(r"\D", "", recipient_phone or "")
    encoded = quote(message, safe="")
    if digits:
        return f"https://wa.me/{digits}?text={encoded}"
    return f"https://wa.me/?text={encoded}"


def _clean_template_param(val: str, max_len: int = 180) -> str:
    """Meta template variables disallow newlines, tabs, and >4 consecutive spaces."""
    s = re.sub(r"[\r\n\t]+", " ", val or "").strip()
    s = re.sub(r" {2,}", " ", s)
    if len(s) > max_len:
        s = s[: max_len - 3].rstrip() + "..."
    return s or "—"


def _classify_meta_error(status_code: int, payload: Any) -> tuple[str, str, bool]:
    """Return (code, user_friendly_reason, is_retryable) from Meta Graph API error JSON."""
    err = payload.get("error", {}) if isinstance(payload, dict) else {}
    meta_code = err.get("code")
    meta_msg = str(err.get("message") or "").strip()
    err_data = err.get("error_data") if isinstance(err.get("error_data"), dict) else {}
    details = str(err_data.get("details") or "").strip()

    if status_code == 429 or meta_code in (4, 17, 80007, 130429, 131056):
        return (
            "rate_limited",
            "WhatsApp API rate limit reached. Please try again shortly or open WhatsApp directly.",
            True,
        )
    if status_code >= 500 or meta_code in (1, 2):
        return (
            "upstream_temporary_error",
            "WhatsApp Cloud API is temporarily unavailable. Please use the WhatsApp click-to-chat option.",
            True,
        )
    if meta_code in (190, 10):
        return (
            "auth_error",
            "WhatsApp Business API authentication failed. Please contact Visit Sarva support.",
            False,
        )
    if meta_code in (131026, 131051, 131052, 131009) or "not a valid" in meta_msg.lower():
        return (
            "invalid_recipient",
            "This mobile number is not registered on WhatsApp or cannot receive messages.",
            False,
        )
    if meta_code in (131047,):
        return (
            "outside_24h_window",
            "Automated text messaging requires an approved template outside the 24-hour customer service window.",
            False,
        )
    if meta_code in (132000, 132001, 132005, 132007, 132012, 132015):
        return (
            "template_error",
            f"WhatsApp template rejected or not yet approved ({details or meta_msg or meta_code}).",
            False,
        )
    reason = details or meta_msg or f"WhatsApp Cloud API rejected the request (HTTP {status_code})."
    return (f"meta_error_{meta_code or status_code}", reason, False)


async def send_property_via_cloud_api(
    to_e164: str,
    prop: dict,
    within_24h_window: bool = False,
) -> dict[str, Any]:
    """Send property details via the official Meta WhatsApp Cloud API.

    Policy compliance:
    - Uses an approved template (`WHATSAPP_TEMPLATE_NAME`) when outside the 24h service window.
    - Uses `text` with `preview_url: True` when inside an active 24h customer service window.
    - Never fabricates delivery success; returns exact status and error classification.
    """
    cfg = get_cloud_api_config()
    if not cfg["sending_configured"]:
        return {
            "sent": False,
            "status": "failed",
            "code": "cloud_api_not_configured",
            "error_reason": "WhatsApp Business Cloud API credentials are not configured on the server.",
            "missing_env_vars": cfg["missing_env_vars"],
        }

    access_token = os.environ["WHATSAPP_ACCESS_TOKEN"].strip()
    phone_number_id = os.environ["WHATSAPP_PHONE_NUMBER_ID"].strip()
    api_version = cfg["api_version"]
    template_name = os.environ.get("WHATSAPP_TEMPLATE_NAME", "").strip()
    template_lang = cfg["template_lang"]

    recipient_digits = to_e164.lstrip("+")
    message_text = build_property_whatsapp_message(prop)
    property_url = build_property_url(str(prop.get("id") or ""))

    if within_24h_window:
        request_body: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "text",
            "text": {
                "preview_url": True,
                "body": message_text,
            },
        }
        delivery_mode = "session_text"
    elif template_name:
        title = _clean_template_param(str(prop.get("title") or "Property"))
        location_str = _clean_template_param(format_location_str(prop.get("location")) or "Visit Sarva")
        price_str = _clean_template_param(format_price_inr(prop.get("price"), prop.get("category")) or "Price on Request")
        request_body = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": template_lang},
                "components": [
                    {
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": title},
                            {"type": "text", "text": location_str},
                            {"type": "text", "text": price_str},
                            {"type": "text", "text": _clean_template_param(property_url, 250)},
                        ],
                    }
                ],
            },
        }
        delivery_mode = "template"
    else:
        return {
            "sent": False,
            "status": "failed",
            "code": "template_required",
            "error_reason": (
                "An approved Meta message template (WHATSAPP_TEMPLATE_NAME) or an active 24-hour "
                "customer service window is required for business-initiated WhatsApp delivery."
            ),
        }

    url = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    last_error: dict[str, Any] = {}
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.post(url, headers=headers, json=request_body)
            data = {}
            try:
                data = resp.json()
            except Exception:
                data = {}

            if 200 <= resp.status_code < 300:
                messages = data.get("messages") if isinstance(data, dict) else None
                wa_id = messages[0].get("id") if isinstance(messages, list) and messages else None
                if not wa_id:
                    return {
                        "sent": False,
                        "status": "failed",
                        "code": "missing_message_id",
                        "error_reason": "WhatsApp API did not return a message confirmation ID.",
                    }
                log.info(
                    "WhatsApp Cloud API accepted message wamid=%s to=%s mode=%s",
                    wa_id,
                    mask_phone(to_e164),
                    delivery_mode,
                )
                return {
                    "sent": True,
                    "status": "sent",
                    "wa_message_id": wa_id,
                    "delivery_mode": delivery_mode,
                }

            code, reason, retryable = _classify_meta_error(resp.status_code, data)
            log.warning(
                "WhatsApp Cloud API rejected (%s) to=%s code=%s",
                resp.status_code,
                mask_phone(to_e164),
                code,
            )
            last_error = {
                "sent": False,
                "status": "failed",
                "code": code,
                "error_reason": reason,
                "http_status": resp.status_code,
            }
            if retryable and attempt < 2:
                retry_after = resp.headers.get("Retry-After")
                delay = min(float(retry_after), 3.0) if retry_after and retry_after.isdigit() else (0.5 * (attempt + 1))
                await asyncio.sleep(delay)
                continue
            return last_error
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            log.warning("WhatsApp Cloud API transport error on attempt %d: %s", attempt + 1, type(exc).__name__)
            last_error = {
                "sent": False,
                "status": "failed",
                "code": "network_error",
                "error_reason": "Could not reach WhatsApp Cloud API due to a temporary network error.",
            }
            if attempt < 2:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            return last_error
        except Exception as exc:
            log.exception("Unexpected error calling WhatsApp Cloud API: %s", type(exc).__name__)
            return {
                "sent": False,
                "status": "failed",
                "code": "unexpected_error",
                "error_reason": "Unexpected error while contacting WhatsApp Cloud API.",
            }

    return last_error
