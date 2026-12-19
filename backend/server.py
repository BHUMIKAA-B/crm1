"""VisitSarva — main FastAPI application."""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
for candidate in (str(BACKEND_DIR), str(ROOT_DIR)):
    if candidate in sys.path:
        sys.path.remove(candidate)
for candidate in (str(ROOT_DIR), str(BACKEND_DIR)):
    sys.path.insert(0, candidate)

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from starlette.middleware.cors import CORSMiddleware

import asyncio
from backend.services.whatsapp_queue import process_pending_jobs

# Import after env is loaded
from routers.auth_router import router as auth_router  # noqa: E402
from routers.properties_router import router as properties_router  # noqa: E402
from routers.seller_router import router as seller_router  # noqa: E402
from routers.admin_router import router as admin_router  # noqa: E402
from routers.admin_reset_router import router as admin_reset_router  # noqa: E402
from routers.enquiries_router import router as enquiries_router  # noqa: E402
from routers.services_router import router as services_router  # noqa: E402
from routers.ai_router import router as ai_router  # noqa: E402
from routers.cms_router import router as cms_router  # noqa: E402
from routers.chat_router import router as chat_router  # noqa: E402
from routers.brochure_router import router as brochure_router  # noqa: E402
from seed import ensure_seed  # noqa: E402

from routers.crm_auth_router import router as crm_auth_router
from routers.crm_leads_router import router as crm_leads_router
from routers.crm_properties_router import router as crm_properties_router
from routers.crm_deals_router import router as crm_deals_router
from routers.crm_customers_router import router as crm_customers_router
from routers.crm_tasks_router import router as crm_tasks_router
from routers.crm_employees_router import router as crm_employees_router
from routers.crm_teams_router import router as crm_teams_router
from routers.crm_reports_router import router as crm_reports_router
from routers.crm_search_router import router as crm_search_router
from routers.crm_requirements_router import router as crm_requirements_router
from routers.crm_owners_router import router as crm_owners_router
from routers.crm_brokers_router import router as crm_brokers_router
from routers.crm_followups_router import router as crm_followups_router
from routers.crm_site_visits_router import router as crm_site_visits_router
from routers.crm_property_shares_router import router as crm_property_shares_router
from routers.crm_negotiations_router import router as crm_negotiations_router
from routers.crm_documents_router import router as crm_documents_router
from routers.crm_payments_router import router as crm_payments_router
from routers.crm_commissions_router import router as crm_commissions_router
from routers.crm_notifications_router import router as crm_notifications_router
from routers.crm_audit_logs_router import router as crm_audit_logs_router
from routers.crm_settings_router import router as crm_settings_router
from routers.crm_org_router import router as crm_org_router
from routers.crm_learning_router import router as crm_learning_router
from routers.crm_loan_enquiries_router import router as crm_loan_enquiries_router
from routers.crm_interior_router import router as crm_interior_router
from routers.crm_painting_router import router as crm_painting_router
from routers.crm_packers_movers_router import router as crm_packers_movers_router
from routers.certified_deed_copy_router import router as certified_deed_copy_router, crm_router as crm_certified_deed_copy_router
from routers.painting_router import router as painting_router
from routers.packers_movers_router import router as packers_movers_router
from routers.crm_renovation_router import router as crm_renovation_router
from routers.renovation_router import router as renovation_router
from routers.otp_router import router as otp_router
try:
    from routers.calling_router import router as calling_router  # AI Calling Agent
except ModuleNotFoundError as exc:
    if exc.name != "routers.calling_router":
        raise
    calling_router = None
    logging.getLogger("visitsarva").warning("Optional AI calling router is not installed")
from routers.whatsapp_router import router as whatsapp_router  # WhatsApp inbound webhook
from routers.blogs_router import router as blogs_router
from routers.pcc_router import router as pcc_router
from routers.showcase_router import router as showcase_router
from services.pcc_auth import ensure_pcc_owner


app = FastAPI(title="VisitSarva API")


from fastapi.responses import RedirectResponse, JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import re
import db as _db
from routers.whatsapp_router import render_property_og_html
from services.whatsapp_cloud import get_public_site_url

def _find_build_dir() -> Path:
    candidates = [
        ROOT_DIR.parent / "frontend" / "build",
        Path.cwd() / "frontend" / "build",
        Path("/app/frontend/build"),
        ROOT_DIR / "static_build",
        Path.cwd() / "backend" / "static_build",
        Path("/app/backend/static_build"),
    ]
    for c in candidates:
        if c.exists() and (c / "index.html").exists():
            return c
    return ROOT_DIR / "static_build"


BUILD_DIR = _find_build_dir()


@app.get("/")
async def root_spa():
    target_dir = _find_build_dir()
    index_file = target_dir / "index.html"
    if index_file.exists():
        return FileResponse(index_file, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
    return JSONResponse({"app": "VisitSarva", "tagline": "Buy property, pay no brokerage."})


@app.get("/health")
async def health():
    """Health check endpoint."""
    return JSONResponse({"status": "ok"})


@app.get("/api/")
async def api_root():
    return {"app": "VisitSarva", "tagline": "Buy property, pay no brokerage."}


app.include_router(auth_router)
app.include_router(properties_router)
app.include_router(seller_router)
app.include_router(admin_router)
app.include_router(enquiries_router)
app.include_router(services_router)
app.include_router(ai_router)
app.include_router(cms_router)
app.include_router(chat_router)
app.include_router(brochure_router)
app.include_router(blogs_router)

# CRM Routers
app.include_router(crm_auth_router)
app.include_router(crm_leads_router)
app.include_router(crm_customers_router)
app.include_router(crm_requirements_router)
app.include_router(crm_tasks_router)
app.include_router(crm_followups_router)
app.include_router(crm_employees_router)
app.include_router(crm_teams_router)
app.include_router(crm_properties_router)
app.include_router(crm_owners_router)
app.include_router(crm_brokers_router)
app.include_router(crm_site_visits_router)
app.include_router(crm_property_shares_router)
app.include_router(crm_negotiations_router)
app.include_router(crm_deals_router)
app.include_router(crm_documents_router)
app.include_router(crm_payments_router)
app.include_router(crm_commissions_router)
app.include_router(crm_notifications_router)
app.include_router(crm_reports_router)
app.include_router(crm_search_router)
app.include_router(crm_audit_logs_router)
app.include_router(crm_settings_router)
app.include_router(crm_org_router)
app.include_router(crm_learning_router)
app.include_router(crm_loan_enquiries_router)
app.include_router(crm_interior_router)
app.include_router(crm_painting_router)
app.include_router(crm_packers_movers_router)
app.include_router(crm_certified_deed_copy_router)
app.include_router(certified_deed_copy_router)
app.include_router(painting_router)
app.include_router(packers_movers_router)
app.include_router(crm_renovation_router)
app.include_router(renovation_router)
app.include_router(otp_router)
if calling_router is not None:
    app.include_router(calling_router)  # AI Calling Agent
app.include_router(admin_reset_router)

# WhatsApp inbound webhook
app.include_router(whatsapp_router)

# Private Personal & Business Command Centre
app.include_router(pcc_router)
app.include_router(showcase_router)




app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
log = logging.getLogger("visitsarva")


if (BUILD_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=BUILD_DIR / "static"), name="static")

_CRAWLER_UA_RE = re.compile(
    r"(whatsapp|facebookexternalhit|facebot|twitterbot|linkedinbot|slackbot|telegrambot|discordbot|applebot|skypeuripreview|embedly)",
    re.IGNORECASE,
)


@app.get("/{full_path:path}")
async def serve_spa(full_path: str, request: Request):
    if full_path.startswith("api") or full_path.startswith("health") or full_path == "docs" or full_path == "openapi.json":
        return JSONResponse({"detail": "Not Found"}, status_code=404)

    # Serve dynamic Open Graph metadata to link-preview crawlers on /properties/{pid}
    m = re.fullmatch(r"properties/([^/]+)", full_path.strip("/"))
    if m:
        ua = request.headers.get("user-agent", "")
        if _CRAWLER_UA_RE.search(ua):
            pid = m.group(1)
            prop = await _db.properties().find_one({"id": pid, "status": "published"}, {"_id": 0})
            base_url = str(request.base_url).rstrip("/") if request.base_url else get_public_site_url()
            if request.headers.get("x-forwarded-proto") == "https" and base_url.startswith("http://"):
                base_url = base_url.replace("http://", "https://", 1)
            return HTMLResponse(
                content=render_property_og_html(prop, pid, request_base_url=base_url),
                status_code=200 if prop else 404,
            )

    target_dir = _find_build_dir()
    if target_dir.exists():
        file_path = target_dir / full_path
        if file_path.is_file():
            return FileResponse(file_path)
        index_file = target_dir / "index.html"
        if index_file.exists():
            return FileResponse(index_file, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
    return JSONResponse({"app": "VisitSarva", "tagline": "Buy property, pay no brokerage."})


@app.on_event("startup")
async def on_start():
    try:
        await ensure_seed()
        await ensure_pcc_owner()
        log.info("Seed complete.")
        # Start background task for processing WhatsApp jobs
        asyncio.create_task(process_pending_jobs())
    except Exception as e:
        log.exception("Seed failed: %s", e)
