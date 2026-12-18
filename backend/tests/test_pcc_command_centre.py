"""Comprehensive tests for the Private Personal & Business Command Centre (PCC)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["JWT_SECRET"] = "test-jwt-secret-visitsarva"
os.environ["PCC_JWT_SECRET"] = "test-pcc-isolated-secret"
os.environ["PCC_OWNER_EMAIL"] = "founder@private-pcc.test"
os.environ["PCC_OWNER_PASSWORD"] = "FounderSecret#2026"
os.environ["PCC_OWNER_NAME"] = "Founder Owner"

import auth as crm_auth_utils  # noqa: E402
import db  # noqa: E402
from server import app  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_pcc_collections():
    import asyncio

    async def _clean():
        for coll in (
            db.pcc_users(),
            db.pcc_tasks(),
            db.pcc_routines(),
            db.pcc_routine_logs(),
            db.pcc_accounts(),
            db.pcc_transactions(),
            db.pcc_business_activities(),
            db.pcc_founder_decisions(),
            db.pcc_goals(),
            db.pcc_journals(),
            db.pcc_audit_logs(),
        ):
            await coll.delete_many({})

    asyncio.run(_clean())
    yield


def _login_pcc(email="founder@private-pcc.test", password="FounderSecret#2026"):
    res = client.post("/api/pcc/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_pcc_auth_isolation_and_password_change():
    # Unauthenticated blocked
    assert client.get("/api/pcc/dashboard").status_code == 401
    assert client.get("/api/pcc/tasks").status_code == 401

    # Visit Sarva CRM/admin token cannot access PCC
    crm_token = crm_auth_utils.create_access_token("some-crm-admin", "admin")
    assert client.get("/api/pcc/dashboard", headers={"Authorization": f"Bearer {crm_token}"}).status_code == 401

    # Dedicated PCC login works
    headers = _login_pcc()
    me = client.get("/api/pcc/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "founder@private-pcc.test"

    # Change password
    ch = client.post(
        "/api/pcc/auth/change-password",
        headers=headers,
        json={"current_password": "FounderSecret#2026", "new_password": "NewFounder#2026"},
    )
    assert ch.status_code == 200

    # Old password fails, new password succeeds
    assert client.post("/api/pcc/auth/login", json={"email": "founder@private-pcc.test", "password": "FounderSecret#2026"}).status_code == 401
    new_headers = _login_pcc(password="NewFounder#2026")
    assert client.post("/api/pcc/auth/logout", headers=new_headers).status_code == 200


def test_pcc_tasks_routines_and_dashboard():
    headers = _login_pcc()

    t = client.post("/api/pcc/tasks", headers=headers, json={"title": "Review Q4 numbers", "priority": "high"}).json()
    assert t["status"] == "pending"
    client.put(f"/api/pcc/tasks/{t['id']}", headers=headers, json={"status": "completed"})

    r = client.post("/api/pcc/routines", headers=headers, json={"title": "Morning 5km Run", "category": "fitness"}).json()
    tog = client.post(f"/api/pcc/routines/{r['id']}/toggle", headers=headers, json={}).json()
    assert tog["completed"] is True
    assert tog["streak"] == 1

    dash = client.get("/api/pcc/dashboard", headers=headers).json()
    assert dash["today_total_tasks"] == 1
    assert dash["today_completed_tasks"] == 1
    assert dash["daily_discipline_score"] == 100


def test_pcc_finance_separation_exports_and_audit():
    headers = _login_pcc()

    p_acc = client.post("/api/pcc/finance/accounts", headers=headers, json={"scope": "personal", "name": "HDFC Personal", "balance": 10000}).json()
    client.post("/api/pcc/finance/transactions", headers=headers, json={"scope": "personal", "type": "expense", "amount": 1500, "category": "Groceries", "account_id": p_acc["id"]})
    client.post("/api/pcc/finance/transactions", headers=headers, json={"scope": "business", "type": "income", "amount": 50000, "category": "Consulting"})

    p_sum = client.get("/api/pcc/finance/summary?scope=personal", headers=headers).json()
    b_sum = client.get("/api/pcc/finance/summary?scope=business", headers=headers).json()
    assert p_sum["total_expense"] == 1500.0
    assert p_sum["total_income"] == 0.0
    assert b_sum["total_income"] == 50000.0
    assert b_sum["total_expense"] == 0.0

    csv_res = client.get("/api/pcc/finance/export/csv?scope=personal", headers=headers)
    assert csv_res.status_code == 200
    assert "Groceries" in csv_res.text

    pdf_res = client.get("/api/pcc/finance/export/pdf?scope=business", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"

    audits = client.get("/api/pcc/audit-logs", headers=headers).json()
    assert len(audits) >= 2


def test_pcc_business_goals_journal_reports_and_backup():
    headers = _login_pcc()

    assert client.post("/api/pcc/business/activities", headers=headers, json={"activity_type": "site_visit", "title": "Whitefield Inspection"}).status_code == 200
    assert client.post("/api/pcc/business/decisions", headers=headers, json={"title": "Expand Bengaluru", "decision": "Open East zone"}).status_code == 200
    assert client.post("/api/pcc/goals", headers=headers, json={"goal_type": "business", "title": "100 Deals", "target_value": 100, "current_value": 25}).status_code == 200
    assert client.post("/api/pcc/journals", headers=headers, json={"completed_summary": "Shipped PCC", "lessons_learned": "Keep modules isolated"}).status_code == 200

    analytics = client.get("/api/pcc/reports/analytics", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["goals_total"] == 1

    backup = client.get("/api/pcc/backup/export", headers=headers)
    assert backup.status_code == 200
    assert "Whitefield Inspection" in backup.text


def test_pcc_finance_edit_delete_and_account_balance_recalculation():
    headers = _login_pcc()

    account = client.post(
        "/api/pcc/finance/accounts",
        headers=headers,
        json={"scope": "personal", "name": "Test Savings", "balance": 10000},
    ).json()

    expense = client.post(
        "/api/pcc/finance/transactions",
        headers=headers,
        json={
            "scope": "personal",
            "type": "expense",
            "amount": 5000,
            "category": "Travel",
            "account_id": account["id"],
            "date": "2026-12-18",
        },
    ).json()
    assert account["balance"] == 10000

    account_after_create = client.get(
        "/api/pcc/finance/accounts?scope=personal", headers=headers
    ).json()
    created_account = next(a for a in account_after_create if a["id"] == account["id"])
    assert created_account["balance"] == 5000

    updated = client.put(
        f"/api/pcc/finance/transactions/{expense['id']}",
        headers=headers,
        json={"amount": 3000, "category": "Local Travel", "date": "2026-12-19"},
    )
    assert updated.status_code == 200

    accounts = client.get("/api/pcc/finance/accounts?scope=personal", headers=headers).json()
    updated_account = next(a for a in accounts if a["id"] == account["id"])
    assert updated_account["balance"] == 7000

    summary = client.get("/api/pcc/finance/summary?scope=personal", headers=headers).json()
    assert summary["total_expense"] == 3000

    deleted = client.delete(
        f"/api/pcc/finance/transactions/{expense['id']}", headers=headers
    )
    assert deleted.status_code == 200

    accounts = client.get("/api/pcc/finance/accounts?scope=personal", headers=headers).json()
    restored_account = next(a for a in accounts if a["id"] == account["id"])
    assert restored_account["balance"] == 10000

    archive = client.get("/api/pcc/archive", headers=headers).json()
    assert len(archive) == 1
    restored = client.post(
        f"/api/pcc/archive/{archive[0]['archive_id']}/restore",
        headers=headers,
    )
    assert restored.status_code == 200

    accounts = client.get("/api/pcc/finance/accounts?scope=personal", headers=headers).json()
    restored_account = next(a for a in accounts if a["id"] == account["id"])
    assert restored_account["balance"] == 7000
