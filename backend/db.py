"""Database connection and collection accessors for VisitSarva."""
from __future__ import annotations

import logging
import os
from urllib.parse import urlparse
import certifi
from motor.motor_asyncio import AsyncIOMotorClient

log = logging.getLogger("visitsarva")

_client: AsyncIOMotorClient | None = None
_db = None


def _resolve_db_name() -> str:
    """Return DB name from DB_NAME env var, MONGO_URL path, or default."""
    if os.environ.get("DB_NAME"):
        return os.environ["DB_NAME"]
    mongo_url = os.environ.get("MONGO_URL", "")
    if mongo_url:
        path = urlparse(mongo_url).path.lstrip("/")
        if path:
            return path.split("?")[0] or "visitsarva"
    return "visitsarva"


def get_db():
    """Return the database handle. Uses a module-level cached client for
    connection re-use across serverless invocations (warm starts).

    The synchronous ping is intentionally removed: pymongo's sync client
    blocks the event loop in Vercel's serverless environment and causes a
    1.5-second timeout that silently falls back to the in-memory mock DB,
    breaking authentication and all real data access.  AsyncIOMotorClient
    establishes its connection lazily on the first actual async operation.
    """
    global _client, _db
    if _db is None:
        mongo_url = os.environ.get("MONGODB_URI") or os.environ.get("MONGO_URL", "")
        if not mongo_url:
            log.warning("MONGO_URL not set — using in-memory mock DB (no persistence)")
            from mock_db import AsyncDatabaseMock
            _db = AsyncDatabaseMock(_resolve_db_name())
        else:
            try:
                _client = AsyncIOMotorClient(
                    mongo_url,
                    serverSelectionTimeoutMS=5000,
                    connectTimeoutMS=5000,
                    socketTimeoutMS=10000,
                    tlsCAFile=certifi.where(),
                )
                _db = _client[_resolve_db_name()]
                log.info("AsyncIOMotorClient created for DB: %s", _resolve_db_name())
            except Exception as e:
                log.error("Failed to create MongoDB client: %s — using in-memory mock", e)
                from mock_db import AsyncDatabaseMock
                _db = AsyncDatabaseMock(_resolve_db_name())
    return _db


def users():
    return get_db()["users"]


def properties():
    return get_db()["properties"]


def enquiries():
    return get_db()["enquiries"]


def loan_enquiries():
    return get_db()["loan_enquiries"]


def interior_enquiries():
    return get_db()["interior_enquiries"]


def painting_enquiries():
    return get_db()["painting_enquiries"]


def packers_movers_enquiries():
    return get_db()["packers_movers_enquiries"]


def renovation_enquiries():
    return get_db()["renovation_enquiries"]


def deed_copy_enquiries():
    return get_db()["deed_copy_enquiries"]


def renovation_vendors():
    return get_db()["renovation_vendors"]


def renovation_files():
    return get_db()["renovation_files"]


def service_requests():
    return get_db()["service_requests"]


def notifications():
    return get_db()["notifications"]


def brochure_downloads():
    return get_db()["brochure_downloads"]


def project_enquiries():
    return get_db()["project_enquiries"]


def otp_verifications():
    return get_db()["otp_verifications"]


def blog_categories():
    return get_db()["blog_categories"]


def blog_articles():
    return get_db()["blog_articles"]


# CRM Collections
def employees():
    return get_db()["employees"]


def leads():
    return get_db()["leads"]


def customers():
    return get_db()["customers"]


def requirements():
    return get_db()["requirements"]


def tasks():
    return get_db()["tasks"]


def audit_logs():
    return get_db()["audit_logs"]


def timeline_events():
    return get_db()["timeline_events"]


def owners():
    return get_db()["owners"]


def brokers():
    return get_db()["brokers"]


def site_visits():
    return get_db()["site_visits"]


def deals():
    return get_db()["deals"]


def negotiations():
    return get_db()["negotiations"]


def property_shares():
    return get_db()["property_shares"]


def crm_documents():
    return get_db()["crm_documents"]


def payments():
    return get_db()["payments"]


def commissions():
    return get_db()["commissions"]


def crm_notifications():
    return get_db()["crm_notifications"]


def crm_settings():
    return get_db()["crm_settings"]


def teams():
    return get_db()["teams"]


def learning_content():
    return get_db()["learning_content"]


def learning_recipients():
    return get_db()["learning_recipients"]


def learning_security_events():
    return get_db()["learning_security_events"]

def whatsapp_jobs():
    return get_db()["whatsapp_jobs"]


def whatsapp_messages():
    return get_db()["whatsapp_messages"]


def whatsapp_share_events():
    return get_db()["whatsapp_share_events"]


def whatsapp_sessions():
    return get_db()["whatsapp_sessions"]


# ── Personal & Business Command Centre (isolated collections) ────────────────

def pcc_users():
    return get_db()["pcc_users"]


def pcc_tasks():
    return get_db()["pcc_tasks"]


def pcc_routines():
    return get_db()["pcc_routines"]


def pcc_routine_logs():
    return get_db()["pcc_routine_logs"]


def pcc_accounts():
    return get_db()["pcc_accounts"]


def pcc_transactions():
    return get_db()["pcc_transactions"]


def pcc_budgets():
    return get_db()["pcc_budgets"]


def pcc_recurring_payments():
    return get_db()["pcc_recurring_payments"]


def pcc_receivables_payables():
    return get_db()["pcc_receivables_payables"]


def pcc_business_activities():
    return get_db()["pcc_business_activities"]


def pcc_failure_logs():
    return get_db()["pcc_failure_logs"]


def pcc_founder_decisions():
    return get_db()["pcc_founder_decisions"]


def pcc_activity_tracker():
    return get_db()["pcc_activity_tracker"]


def pcc_goals():
    return get_db()["pcc_goals"]


def pcc_journals():
    return get_db()["pcc_journals"]


def pcc_notifications():
    return get_db()["pcc_notifications"]


def pcc_archive():
    return get_db()["pcc_archive"]


def pcc_audit_logs():
    return get_db()["pcc_audit_logs"]

def chat_conversations():
    """Return the Mongo collection for chat conversations."""
    return get_db()["chat_conversations"]

def chat_messages():
    """Return the Mongo collection for chat messages."""
    return get_db()["chat_messages"]

def report_download_history():
    """Tracks report downloads for baseline calculation (work since last report)."""
    return get_db()["report_download_history"]


def report_uploads():
    """Stores uploaded report data from Executive and Team Leader uploads."""
    return get_db()["report_uploads"]



def get_gridfs_bucket():
    database = get_db()
    if hasattr(database, "get_gridfs_bucket"):
        return database.get_gridfs_bucket()
    from motor.motor_asyncio import AsyncIOMotorGridFSBucket
    return AsyncIOMotorGridFSBucket(database, bucket_name="learning_files")



