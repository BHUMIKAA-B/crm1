"""Private Personal & Business Command Centre (PCC) API router.

Completely isolated from Visit Sarva CRM and public property routes.
Every private endpoint requires a valid PCC-scoped JWT from pcc_auth.
"""
from __future__ import annotations

import csv
import hmac
import io
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from fpdf import FPDF

import db
from models import new_id, now_iso
from services.pcc_auth import (
    check_rate_limit,
    clear_failed_attempts,
    create_pcc_token,
    ensure_pcc_owner,
    get_client_ip,
    get_current_pcc_owner,
    hash_pcc_password,
    record_failed_attempt,
    verify_pcc_password,
)

log = logging.getLogger("visitsarva.pcc")

router = APIRouter(prefix="/api/pcc", tags=["personal-command-centre"])


def _today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _month_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


async def _audit(owner_id: str, action: str, entity: str, entity_id: str, details: str = "") -> None:
    try:
        await db.pcc_audit_logs().insert_one({
            "id": new_id(),
            "owner_id": owner_id,
            "action": action,
            "entity": entity,
            "entity_id": entity_id,
            "details": details,
            "created_at": now_iso(),
        })
    except Exception:
        log.warning("PCC audit log insert failed for %s:%s", entity, entity_id)


# ══════════════════════════════════════════════════════════════════════════════
# 1. AUTHENTICATION & SECURITY
# ══════════════════════════════════════════════════════════════════════════════

@router.post("/auth/login")
async def pcc_login(body: dict, request: Request):
    email = str(body.get("email") or "").strip().lower()
    password = str(body.get("password") or "")
    if not email or not password:
        raise HTTPException(status_code=400, detail="Login ID (email) and password are required.")

    ip = get_client_ip(request)
    rate_key = f"{ip}:{email}"
    check_rate_limit(rate_key)

    # Ensure initial owner from env vars if DB is empty
    await ensure_pcc_owner()

    owner_count = await db.pcc_users().count_documents({})
    if owner_count == 0:
        raise HTTPException(
            status_code=503,
            detail="Command Centre owner account is not initialized. Configure PCC_OWNER_EMAIL and PCC_OWNER_PASSWORD.",
        )

    user = await db.pcc_users().find_one({"email": email})
    if not user or not verify_pcc_password(password, user.get("password_hash", "")):
        record_failed_attempt(rate_key)
        raise HTTPException(status_code=401, detail="Invalid Command Centre login ID or password.")

    if not user.get("is_active", True):
        raise HTTPException(status_code=403, detail="Command Centre account is deactivated.")

    clear_failed_attempts(rate_key)
    token = create_pcc_token(user["id"], user["email"])
    await _audit(user["id"], "login", "auth", user["id"], f"Login from {ip}")

    safe_user = {k: v for k, v in user.items() if k not in ("_id", "password_hash")}
    return {"access_token": token, "token_type": "bearer", "user": safe_user}


@router.get("/auth/me")
async def pcc_me(owner: dict = Depends(get_current_pcc_owner)):
    return owner


@router.post("/auth/logout")
async def pcc_logout(owner: dict = Depends(get_current_pcc_owner)):
    await _audit(owner["id"], "logout", "auth", owner["id"])
    return {"ok": True}


@router.post("/auth/change-password")
async def pcc_change_password(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    current = str(body.get("current_password") or "")
    new_pwd = str(body.get("new_password") or "")
    if not current or not new_pwd:
        raise HTTPException(status_code=400, detail="current_password and new_password are required.")
    if len(new_pwd) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters.")

    user = await db.pcc_users().find_one({"id": owner["id"]})
    if not user or not verify_pcc_password(current, user.get("password_hash", "")):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    await db.pcc_users().update_one(
        {"id": owner["id"]},
        {"$set": {"password_hash": hash_pcc_password(new_pwd), "updated_at": now_iso()}},
    )
    await _audit(owner["id"], "change_password", "auth", owner["id"])
    return {"ok": True, "message": "Password updated successfully."}


@router.post("/auth/reset-password")
async def pcc_authorized_reset_password(body: dict):
    """Authorized password reset requiring server-side PCC_RESET_TOKEN."""
    expected_token = os.environ.get("PCC_RESET_TOKEN", "").strip()
    provided_token = str(body.get("reset_token") or "").strip()
    email = str(body.get("email") or "").strip().lower()
    new_pwd = str(body.get("new_password") or "")

    if not expected_token:
        raise HTTPException(status_code=503, detail="Password reset token is not configured on the server.")
    if not provided_token or not hmac.compare_digest(provided_token, expected_token):
        raise HTTPException(status_code=403, detail="Invalid authorization reset token.")
    if len(new_pwd) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters.")

    user = await db.pcc_users().find_one({"email": email})
    if not user:
        raise HTTPException(status_code=404, detail="Owner account not found.")

    await db.pcc_users().update_one(
        {"id": user["id"]},
        {"$set": {"password_hash": hash_pcc_password(new_pwd), "updated_at": now_iso()}},
    )
    await _audit(user["id"], "reset_password", "auth", user["id"])
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# 2. DASHBOARD OVERVIEW
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/dashboard")
async def pcc_dashboard(owner: dict = Depends(get_current_pcc_owner)):
    oid = owner["id"]
    today = _today_str()
    month = _month_str()

    all_tasks = await db.pcc_tasks().find({"owner_id": oid}, {"_id": 0}).to_list(1000)
    today_tasks = [t for t in all_tasks if t.get("due_date") == today]
    completed_today = [t for t in today_tasks if t.get("status") == "completed"]
    pending_tasks = [t for t in all_tasks if t.get("status") in ("pending", "in_progress")]
    overdue_tasks = [
        t for t in pending_tasks
        if t.get("due_date") and t.get("due_date") < today
    ]

    routines = await db.pcc_routines().find({"owner_id": oid, "is_active": True}, {"_id": 0}).to_list(200)
    today_logs = await db.pcc_routine_logs().find(
        {"owner_id": oid, "date": today, "completed": True}, {"_id": 0}
    ).to_list(200)
    routine_done_ids = {r["routine_id"] for r in today_logs}
    routine_pct = round((len(routine_done_ids) / len(routines)) * 100) if routines else 0

    task_pct = round((len(completed_today) / len(today_tasks)) * 100) if today_tasks else 100
    discipline_score = round((task_pct * 0.5) + (routine_pct * 0.5)) if (today_tasks or routines) else 0

    # Finance calculations (strictly separated)
    txns = await db.pcc_transactions().find({"owner_id": oid}, {"_id": 0}).to_list(5000)
    today_income = sum(float(t.get("amount", 0)) for t in txns if t.get("date") == today and t.get("type") == "income")
    today_expenses = sum(float(t.get("amount", 0)) for t in txns if t.get("date") == today and t.get("type") == "expense")
    monthly_personal_expenses = sum(
        float(t.get("amount", 0)) for t in txns
        if str(t.get("date", "")).startswith(month) and t.get("scope") == "personal" and t.get("type") == "expense"
    )
    monthly_business_expenses = sum(
        float(t.get("amount", 0)) for t in txns
        if str(t.get("date", "")).startswith(month) and t.get("scope") == "business" and t.get("type") == "expense"
    )

    # Today's schedule (tasks due today + business activities today)
    biz_activities = await db.pcc_business_activities().find(
        {"owner_id": oid}, {"_id": 0}
    ).sort("scheduled_at", 1).to_list(200)
    today_biz = [a for a in biz_activities if str(a.get("scheduled_at", "")).startswith(today)]

    schedule = []
    for t in today_tasks:
        schedule.append({
            "id": t["id"],
            "kind": "task",
            "title": t.get("title"),
            "time": t.get("due_time") or "Anytime",
            "status": t.get("status"),
            "priority": t.get("priority"),
        })
    for a in today_biz:
        schedule.append({
            "id": a["id"],
            "kind": a.get("activity_type", "business"),
            "title": a.get("title"),
            "time": str(a.get("scheduled_at", ""))[11:16] or "Scheduled",
            "status": a.get("status"),
            "client_name": a.get("client_name"),
        })

    unread_notifs = await db.pcc_notifications().count_documents({"owner_id": oid, "read": False})

    return {
        "date": today,
        "today_total_tasks": len(today_tasks),
        "today_completed_tasks": len(completed_today),
        "pending_tasks": len(pending_tasks),
        "overdue_tasks": len(overdue_tasks),
        "today_income": round(today_income, 2),
        "today_expenses": round(today_expenses, 2),
        "today_net_cash_flow": round(today_income - today_expenses, 2),
        "monthly_personal_expenses": round(monthly_personal_expenses, 2),
        "monthly_business_expenses": round(monthly_business_expenses, 2),
        "daily_discipline_score": discipline_score,
        "routine_completion_pct": routine_pct,
        "schedule": schedule,
        "unread_notifications": unread_notifs,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 3. MY TASKS
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/tasks")
async def list_tasks(
    status: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    owner: dict = Depends(get_current_pcc_owner),
):
    q: dict[str, Any] = {"owner_id": owner["id"]}
    if status and status != "all":
        q["status"] = status
    if category and category != "all":
        q["category"] = category
    if priority and priority != "all":
        q["priority"] = priority
    return await db.pcc_tasks().find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)


@router.post("/tasks")
async def create_task(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    title = str(body.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Task title is required.")
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "title": title,
        "description": str(body.get("description") or "").strip(),
        "priority": body.get("priority", "medium"),
        "category": body.get("category", "personal"),
        "due_date": body.get("due_date") or _today_str(),
        "due_time": body.get("due_time") or "",
        "reminder_at": body.get("reminder_at") or "",
        "recurring": body.get("recurring", "none"),
        "status": body.get("status", "pending"),
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await db.pcc_tasks().insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/tasks/{tid}")
async def update_task(tid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = {
        "title", "description", "priority", "category",
        "due_date", "due_time", "reminder_at", "recurring", "status",
    }
    upd = {k: v for k, v in body.items() if k in allowed}
    if "title" in upd and not str(upd["title"]).strip():
        raise HTTPException(status_code=400, detail="Task title is required.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_tasks().update_one({"id": tid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Task not found.")
    return await db.pcc_tasks().find_one({"id": tid, "owner_id": owner["id"]}, {"_id": 0})


@router.delete("/tasks/{tid}")
async def delete_task(tid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_tasks().delete_one({"id": tid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Task not found.")
    await db.pcc_notifications().delete_many({"owner_id": owner["id"], "ref_id": tid})
    await _audit(owner["id"], "delete_task", "task", tid)
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# 4. DAILY ROUTINE & HABITS
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/routines")
async def list_routines(date: Optional[str] = None, owner: dict = Depends(get_current_pcc_owner)):
    target_date = date or _today_str()
    routines = await db.pcc_routines().find({"owner_id": owner["id"]}, {"_id": 0}).sort("created_at", 1).to_list(200)
    logs = await db.pcc_routine_logs().find(
        {"owner_id": owner["id"], "date": target_date}, {"_id": 0}
    ).to_list(200)
    done_map = {l["routine_id"]: l.get("completed", False) for l in logs}
    for r in routines:
        r["completed_today"] = done_map.get(r["id"], False)
    return routines


@router.post("/routines")
async def create_routine(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    title = str(body.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Routine title is required.")
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "title": title,
        "category": body.get("category", "habit"),  # habit | fitness | daily | weekly
        "frequency": body.get("frequency", "daily"),
        "target_time": body.get("target_time") or "",
        "streak": 0,
        "is_active": True,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await db.pcc_routines().insert_one(doc)
    doc.pop("_id", None)
    doc["completed_today"] = False
    return doc


@router.post("/routines/{rid}/toggle")
async def toggle_routine(rid: str, body: dict = None, owner: dict = Depends(get_current_pcc_owner)):
    target_date = (body or {}).get("date") or _today_str()
    routine = await db.pcc_routines().find_one({"id": rid, "owner_id": owner["id"]})
    if not routine:
        raise HTTPException(status_code=404, detail="Routine not found.")

    existing = await db.pcc_routine_logs().find_one({
        "owner_id": owner["id"],
        "routine_id": rid,
        "date": target_date,
    })
    new_completed = not (existing.get("completed", False) if existing else False)
    await db.pcc_routine_logs().update_one(
        {"owner_id": owner["id"], "routine_id": rid, "date": target_date},
        {"$set": {
            "id": existing["id"] if existing else new_id(),
            "owner_id": owner["id"],
            "routine_id": rid,
            "date": target_date,
            "completed": new_completed,
            "updated_at": now_iso(),
        }},
        upsert=True,
    )
    delta = 1 if new_completed else -1
    new_streak = max(0, int(routine.get("streak", 0)) + delta)
    await db.pcc_routines().update_one(
        {"id": rid, "owner_id": owner["id"]},
        {"$set": {"streak": new_streak, "updated_at": now_iso()}},
    )
    return {"ok": True, "completed": new_completed, "streak": new_streak}


@router.put("/routines/{rid}")
async def update_routine(rid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("title", "description", "category", "frequency", "target_time", "target_value", "reminder_at", "is_active")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "title" in upd and not str(upd["title"]).strip():
        raise HTTPException(status_code=400, detail="Routine title is required.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_routines().update_one({"id": rid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Routine not found.")
    await _audit(owner["id"], "update_routine", "routine", rid)
    return await db.pcc_routines().find_one({"id": rid, "owner_id": owner["id"]}, {"_id": 0})


@router.delete("/routines/{rid}")
async def delete_routine(rid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_routines().delete_one({"id": rid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Routine not found.")
    await db.pcc_routine_logs().delete_many({"routine_id": rid, "owner_id": owner["id"]})
    await _audit(owner["id"], "delete_routine", "routine", rid)
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# 5. FINANCE MANAGEMENT (STRICT PERSONAL vs BUSINESS SEPARATION)
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/finance/accounts")
async def list_accounts(scope: Optional[str] = None, owner: dict = Depends(get_current_pcc_owner)):
    q: dict[str, Any] = {"owner_id": owner["id"]}
    if scope in ("personal", "business"):
        q["scope"] = scope
    return await db.pcc_accounts().find(q, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.post("/finance/accounts")
async def create_account(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    scope = body.get("scope", "personal")
    if scope not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    name = str(body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Account name is required.")
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "scope": scope,
        "name": name,
        "account_type": body.get("account_type", "bank"),  # bank | cash | wallet | credit | investment
        "institution": str(body.get("institution") or "").strip(),
        "balance": float(body.get("balance") or 0),
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await db.pcc_accounts().insert_one(doc)
    await _audit(owner["id"], "create_account", "finance_account", doc["id"], f"{scope}:{name}")
    doc.pop("_id", None)
    return doc


@router.put("/finance/accounts/{aid}")
async def update_account(aid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("name", "account_type", "institution", "balance", "scope")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "scope" in upd and upd["scope"] not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    if "name" in upd and not str(upd["name"]).strip():
        raise HTTPException(status_code=400, detail="Account name is required.")
    if "balance" in upd:
        try:
            upd["balance"] = float(upd["balance"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid balance.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_accounts().update_one({"id": aid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Account not found.")
    await _audit(owner["id"], "update_account", "finance_account", aid)
    return await db.pcc_accounts().find_one({"id": aid, "owner_id": owner["id"]}, {"_id": 0})


@router.delete("/finance/accounts/{aid}")
async def delete_account(aid: str, owner: dict = Depends(get_current_pcc_owner)):
    linked = await db.pcc_transactions().count_documents({
        "owner_id": owner["id"],
        "$or": [{"account_id": aid}, {"to_account_id": aid}],
    })
    if linked:
        raise HTTPException(
            status_code=409,
            detail="This account is used by transactions. Edit or remove the linked transactions before deleting the account.",
        )
    res = await db.pcc_accounts().delete_one({"id": aid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Account not found.")
    await _audit(owner["id"], "delete_account", "finance_account", aid)
    return {"ok": True}


@router.get("/finance/transactions")
async def list_transactions(
    scope: Optional[str] = None,
    type: Optional[str] = None,
    owner: dict = Depends(get_current_pcc_owner),
):
    q: dict[str, Any] = {"owner_id": owner["id"]}
    if scope in ("personal", "business"):
        q["scope"] = scope
    if type in ("income", "expense", "transfer"):
        q["type"] = type
    return await db.pcc_transactions().find(q, {"_id": 0}).sort("date", -1).to_list(1000)


@router.post("/finance/transactions")
async def create_transaction(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    scope = body.get("scope", "personal")
    tx_type = body.get("type", "expense")
    if scope not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    if tx_type not in ("income", "expense", "transfer"):
        raise HTTPException(status_code=400, detail="type must be 'income', 'expense', or 'transfer'.")
    try:
        amount = float(body.get("amount") or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid amount.")
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be greater than zero.")

    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "scope": scope,
        "type": tx_type,
        "amount": round(amount, 2),
        "category": str(body.get("category") or "General").strip(),
        "account_id": body.get("account_id") or "",
        "to_account_id": body.get("to_account_id") or "",
        "date": body.get("date") or _today_str(),
        "notes": str(body.get("notes") or "").strip(),
        "created_at": now_iso(),
    }
    await db.pcc_transactions().insert_one(doc)

    # Update linked account balance(s)
    if doc["account_id"]:
        delta = amount if tx_type == "income" else -amount
        await db.pcc_accounts().update_one(
            {"id": doc["account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": delta}, "$set": {"updated_at": now_iso()}},
        )
    if tx_type == "transfer" and doc["to_account_id"]:
        await db.pcc_accounts().update_one(
            {"id": doc["to_account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": amount}, "$set": {"updated_at": now_iso()}},
        )

    await _audit(owner["id"], "create_transaction", "finance_transaction", doc["id"], f"{scope}:{tx_type}:{amount}")
    doc.pop("_id", None)
    return doc


@router.delete("/finance/transactions/{tid}")
async def delete_transaction(tid: str, owner: dict = Depends(get_current_pcc_owner)):
    tx = await db.pcc_transactions().find_one({"id": tid, "owner_id": owner["id"]})
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    amount = float(tx.get("amount") or 0)
    tx_type = tx.get("type")
    if tx.get("account_id"):
        if tx_type == "income":
            delta = -amount
        elif tx_type == "expense":
            delta = amount
        else:
            delta = amount
        await db.pcc_accounts().update_one(
            {"id": tx["account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": delta}, "$set": {"updated_at": now_iso()}},
        )
    if tx_type == "transfer" and tx.get("to_account_id"):
        await db.pcc_accounts().update_one(
            {"id": tx["to_account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": -amount}, "$set": {"updated_at": now_iso()}},
        )
    archived = {**tx}
    archived.pop("_id", None)
    archived.update({
        "archive_id": new_id(),
        "owner_id": owner["id"],
        "entity": "finance_transaction",
        "deleted_at": now_iso(),
        "restored": False,
    })
    await db.pcc_archive().insert_one(archived)
    await db.pcc_transactions().delete_one({"id": tid, "owner_id": owner["id"]})
    await _audit(owner["id"], "delete_transaction", "finance_transaction", tid, f"{tx.get('scope')}:{tx.get('amount')}")
    return {"ok": True}


@router.put("/finance/transactions/{tid}")
async def update_transaction(tid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    old = await db.pcc_transactions().find_one({"id": tid, "owner_id": owner["id"]})
    if not old:
        raise HTTPException(status_code=404, detail="Transaction not found.")

    allowed = ("scope", "type", "amount", "category", "account_id", "to_account_id", "date", "notes")
    upd = {k: v for k, v in body.items() if k in allowed}
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    scope = upd.get("scope", old.get("scope", "personal"))
    tx_type = upd.get("type", old.get("type", "expense"))
    if scope not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    if tx_type not in ("income", "expense", "transfer"):
        raise HTTPException(status_code=400, detail="type must be 'income', 'expense', or 'transfer'.")
    if "amount" in upd:
        try:
            upd["amount"] = round(float(upd["amount"]), 2)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid amount.")
        if upd["amount"] <= 0:
            raise HTTPException(status_code=400, detail="Amount must be greater than zero.")
    if "category" in upd:
        upd["category"] = str(upd["category"]).strip() or "General"
    if "notes" in upd:
        upd["notes"] = str(upd["notes"]).strip()
    upd["updated_at"] = now_iso()

    # Reverse the old account effects, then apply the updated effects.
    old_amount = float(old.get("amount") or 0)
    old_type = old.get("type")
    if old.get("account_id"):
        if old_type == "income":
            old_delta = -old_amount
        elif old_type == "expense":
            old_delta = old_amount
        else:
            old_delta = old_amount
        await db.pcc_accounts().update_one(
            {"id": old["account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": old_delta}, "$set": {"updated_at": now_iso()}},
        )
    if old_type == "transfer" and old.get("to_account_id"):
        await db.pcc_accounts().update_one(
            {"id": old["to_account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": -old_amount}, "$set": {"updated_at": now_iso()}},
        )

    merged = {**old, **upd}
    merged.pop("_id", None)
    await db.pcc_transactions().update_one(
        {"id": tid, "owner_id": owner["id"]},
        {"$set": upd},
    )
    new_amount = float(merged.get("amount") or 0)
    if merged.get("account_id"):
        delta = new_amount if tx_type == "income" else -new_amount
        await db.pcc_accounts().update_one(
            {"id": merged["account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": delta}, "$set": {"updated_at": now_iso()}},
        )
    if tx_type == "transfer" and merged.get("to_account_id"):
        await db.pcc_accounts().update_one(
            {"id": merged["to_account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": new_amount}, "$set": {"updated_at": now_iso()}},
        )
    await _audit(owner["id"], "update_transaction", "finance_transaction", tid, f"{scope}:{tx_type}:{new_amount}")
    return await db.pcc_transactions().find_one({"id": tid, "owner_id": owner["id"]}, {"_id": 0})


@router.get("/finance/budgets")
async def list_budgets(scope: Optional[str] = None, owner: dict = Depends(get_current_pcc_owner)):
    q: dict[str, Any] = {"owner_id": owner["id"]}
    if scope in ("personal", "business"):
        q["scope"] = scope
    return await db.pcc_budgets().find(q, {"_id": 0}).to_list(200)


@router.post("/finance/budgets")
async def create_budget(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    scope = body.get("scope", "personal")
    if scope not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "scope": scope,
        "category": str(body.get("category") or "General").strip(),
        "monthly_limit": float(body.get("monthly_limit") or 0),
        "month": body.get("month") or _month_str(),
        "created_at": now_iso(),
    }
    await db.pcc_budgets().insert_one(doc)
    await _audit(owner["id"], "create_budget", "finance_budget", doc["id"], f"{scope}:{doc['category']}")
    doc.pop("_id", None)
    return doc


@router.delete("/finance/budgets/{bid}")
async def delete_budget(bid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_budgets().delete_one({"id": bid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Budget not found.")
    await _audit(owner["id"], "delete_budget", "finance_budget", bid)
    return {"ok": True}


@router.put("/finance/budgets/{bid}")
async def update_budget(bid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("scope", "category", "monthly_limit", "month")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "scope" in upd and upd["scope"] not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    if "monthly_limit" in upd:
        try:
            upd["monthly_limit"] = float(upd["monthly_limit"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid monthly limit.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_budgets().update_one({"id": bid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Budget not found.")
    await _audit(owner["id"], "update_budget", "finance_budget", bid)
    return await db.pcc_budgets().find_one({"id": bid, "owner_id": owner["id"]}, {"_id": 0})


@router.get("/finance/recurring")
async def list_recurring_payments(scope: Optional[str] = None, owner: dict = Depends(get_current_pcc_owner)):
    q: dict[str, Any] = {"owner_id": owner["id"]}
    if scope in ("personal", "business"):
        q["scope"] = scope
    return await db.pcc_recurring_payments().find(q, {"_id": 0}).sort("next_due_date", 1).to_list(200)


@router.post("/finance/recurring")
async def create_recurring_payment(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    scope = body.get("scope", "personal")
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "scope": scope if scope in ("personal", "business") else "personal",
        "title": str(body.get("title") or "").strip(),
        "amount": float(body.get("amount") or 0),
        "frequency": body.get("frequency", "monthly"),
        "next_due_date": body.get("next_due_date") or _today_str(),
        "status": body.get("status", "active"),
        "created_at": now_iso(),
    }
    await db.pcc_recurring_payments().insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.delete("/finance/recurring/{rid}")
async def delete_recurring_payment(rid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_recurring_payments().delete_one({"id": rid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Recurring payment not found.")
    await db.pcc_notifications().delete_many({"owner_id": owner["id"], "ref_id": rid})
    await _audit(owner["id"], "delete_recurring", "finance_recurring", rid)
    return {"ok": True}


@router.put("/finance/recurring/{rid}")
async def update_recurring_payment(rid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("scope", "title", "amount", "frequency", "next_due_date", "status")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "scope" in upd and upd["scope"] not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    if "amount" in upd:
        try:
            upd["amount"] = float(upd["amount"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid amount.")
        if upd["amount"] <= 0:
            raise HTTPException(status_code=400, detail="Amount must be greater than zero.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_recurring_payments().update_one({"id": rid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Recurring payment not found.")
    await db.pcc_notifications().delete_many({"owner_id": owner["id"], "ref_id": rid})
    await _audit(owner["id"], "update_recurring", "finance_recurring", rid)
    return await db.pcc_recurring_payments().find_one({"id": rid, "owner_id": owner["id"]}, {"_id": 0})


@router.get("/finance/receivables-payables")
async def list_receivables_payables(scope: Optional[str] = None, owner: dict = Depends(get_current_pcc_owner)):
    q: dict[str, Any] = {"owner_id": owner["id"]}
    if scope in ("personal", "business"):
        q["scope"] = scope
    return await db.pcc_receivables_payables().find(q, {"_id": 0}).sort("due_date", 1).to_list(200)


@router.post("/finance/receivables-payables")
async def create_receivable_payable(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "scope": body.get("scope", "business") if body.get("scope") in ("personal", "business") else "business",
        "kind": body.get("kind", "receivable") if body.get("kind") in ("receivable", "payable") else "receivable",
        "party_name": str(body.get("party_name") or "").strip(),
        "amount": float(body.get("amount") or 0),
        "due_date": body.get("due_date") or _today_str(),
        "status": body.get("status", "pending"),
        "notes": str(body.get("notes") or "").strip(),
        "created_at": now_iso(),
    }
    await db.pcc_receivables_payables().insert_one(doc)
    await _audit(owner["id"], "create_rp", "finance_rp", doc["id"], f"{doc['kind']}:{doc['amount']}")
    doc.pop("_id", None)
    return doc


@router.put("/finance/receivables-payables/{rpid}")
async def update_receivable_payable(rpid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("scope", "kind", "party_name", "status", "amount", "due_date", "notes")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "scope" in upd and upd["scope"] not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    if "kind" in upd and upd["kind"] not in ("receivable", "payable"):
        raise HTTPException(status_code=400, detail="kind must be 'receivable' or 'payable'.")
    if "amount" in upd:
        try:
            upd["amount"] = float(upd["amount"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid amount.")
        if upd["amount"] <= 0:
            raise HTTPException(status_code=400, detail="Amount must be greater than zero.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_receivables_payables().update_one({"id": rpid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Record not found.")
    await _audit(owner["id"], "update_rp", "finance_rp", rpid)
    return await db.pcc_receivables_payables().find_one({"id": rpid, "owner_id": owner["id"]}, {"_id": 0})


@router.delete("/finance/receivables-payables/{rpid}")
async def delete_receivable_payable(rpid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_receivables_payables().delete_one({"id": rpid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Record not found.")
    await _audit(owner["id"], "delete_rp", "finance_rp", rpid)
    return {"ok": True}


@router.get("/finance/summary")
async def finance_summary(scope: str = "personal", month: Optional[str] = None, owner: dict = Depends(get_current_pcc_owner)):
    if scope not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    m = month or _month_str()
    txns = await db.pcc_transactions().find({"owner_id": owner["id"], "scope": scope}, {"_id": 0}).to_list(5000)
    month_txns = [t for t in txns if str(t.get("date", "")).startswith(m)]
    income = sum(float(t.get("amount", 0)) for t in month_txns if t.get("type") == "income")
    expense = sum(float(t.get("amount", 0)) for t in month_txns if t.get("type") == "expense")
    accounts = await db.pcc_accounts().find({"owner_id": owner["id"], "scope": scope}, {"_id": 0}).to_list(200)
    total_balance = sum(float(a.get("balance", 0)) for a in accounts)
    return {
        "scope": scope,
        "month": m,
        "total_income": round(income, 2),
        "total_expense": round(expense, 2),
        "net_savings": round(income - expense, 2),
        "total_balance": round(total_balance, 2),
        "transaction_count": len(month_txns),
    }


@router.get("/finance/export/csv")
async def export_finance_csv(scope: str = "personal", owner: dict = Depends(get_current_pcc_owner)):
    if scope not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    rows = await db.pcc_transactions().find({"owner_id": owner["id"], "scope": scope}, {"_id": 0}).sort("date", -1).to_list(5000)
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for Excel compatibility
    fields = ["date", "scope", "type", "category", "amount", "notes", "id"]
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="pcc_{scope}_finance.csv"'},
    )


@router.get("/finance/export/pdf")
async def export_finance_pdf(scope: str = "personal", owner: dict = Depends(get_current_pcc_owner)):
    if scope not in ("personal", "business"):
        raise HTTPException(status_code=400, detail="scope must be 'personal' or 'business'.")
    rows = await db.pcc_transactions().find({"owner_id": owner["id"], "scope": scope}, {"_id": 0}).sort("date", -1).to_list(200)

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, f"Personal & Business Command Centre - {scope.title()} Finance Report", ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 7, f"Generated: {now_iso()[:19]}Z", ln=True)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(28, 8, "Date", border=1)
    pdf.cell(24, 8, "Type", border=1)
    pdf.cell(42, 8, "Category", border=1)
    pdf.cell(32, 8, "Amount (INR)", border=1)
    pdf.cell(64, 8, "Notes", border=1, ln=True)

    pdf.set_font("Helvetica", "", 9)
    for r in rows[:100]:
        pdf.cell(28, 7, str(r.get("date", ""))[:10], border=1)
        pdf.cell(24, 7, str(r.get("type", "")).title(), border=1)
        pdf.cell(42, 7, str(r.get("category", ""))[:20], border=1)
        pdf.cell(32, 7, f"{float(r.get('amount', 0)):,.2f}", border=1)
        pdf.cell(64, 7, str(r.get("notes", ""))[:32], border=1, ln=True)

    raw_pdf = bytes(pdf.output())
    return StreamingResponse(
        io.BytesIO(raw_pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="pcc_{scope}_finance.pdf"'},
    )


# ══════════════════════════════════════════════════════════════════════════════
# 6. BUSINESS MANAGEMENT
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/business/activities")
async def list_business_activities(owner: dict = Depends(get_current_pcc_owner)):
    return await db.pcc_business_activities().find({"owner_id": owner["id"]}, {"_id": 0}).sort("scheduled_at", -1).to_list(500)


@router.post("/business/activities")
async def create_business_activity(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    title = str(body.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Activity title is required.")
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "activity_type": body.get("activity_type", "meeting"),  # meeting | site_visit | follow_up | deal_review
        "title": title,
        "client_name": str(body.get("client_name") or "").strip(),
        "location": str(body.get("location") or "").strip(),
        "scheduled_at": body.get("scheduled_at") or now_iso()[:16],
        "status": body.get("status", "scheduled"),
        "outcome": str(body.get("outcome") or "").strip(),
        "notes": str(body.get("notes") or "").strip(),
        "created_at": now_iso(),
    }
    await db.pcc_business_activities().insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/business/activities/{aid}")
async def update_business_activity(aid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("activity_type", "title", "client_name", "location", "status", "outcome", "notes", "scheduled_at")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "title" in upd and not str(upd["title"]).strip():
        raise HTTPException(status_code=400, detail="Activity title is required.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_business_activities().update_one({"id": aid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Activity not found.")
    return {"ok": True}


@router.delete("/business/activities/{aid}")
async def delete_business_activity(aid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_business_activities().delete_one({"id": aid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Activity not found.")
    return {"ok": True}


@router.get("/business/failures")
async def list_failures(owner: dict = Depends(get_current_pcc_owner)):
    return await db.pcc_failure_logs().find({"owner_id": owner["id"]}, {"_id": 0}).sort("date", -1).to_list(300)


@router.post("/business/failures")
async def create_failure(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "title": str(body.get("title") or "").strip(),
        "what_happened": str(body.get("what_happened") or "").strip(),
        "root_cause": str(body.get("root_cause") or "").strip(),
        "lesson_learned": str(body.get("lesson_learned") or "").strip(),
        "action_item": str(body.get("action_item") or "").strip(),
        "date": body.get("date") or _today_str(),
        "created_at": now_iso(),
    }
    await db.pcc_failure_logs().insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/business/failures/{fid}")
async def update_failure(fid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("title", "what_happened", "root_cause", "lesson_learned", "action_item", "date")
    upd = {k: v for k, v in body.items() if k in allowed}
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_failure_logs().update_one({"id": fid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Failure log not found.")
    return await db.pcc_failure_logs().find_one({"id": fid, "owner_id": owner["id"]}, {"_id": 0})


@router.delete("/business/failures/{fid}")
async def delete_failure(fid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_failure_logs().delete_one({"id": fid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Failure log not found.")
    return {"ok": True}


@router.get("/business/decisions")
async def list_decisions(owner: dict = Depends(get_current_pcc_owner)):
    return await db.pcc_founder_decisions().find({"owner_id": owner["id"]}, {"_id": 0}).sort("created_at", -1).to_list(300)


@router.post("/business/decisions")
async def create_decision(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "title": str(body.get("title") or "").strip(),
        "context": str(body.get("context") or "").strip(),
        "decision": str(body.get("decision") or "").strip(),
        "expected_outcome": str(body.get("expected_outcome") or "").strip(),
        "review_date": body.get("review_date") or "",
        "status": body.get("status", "active"),
        "created_at": now_iso(),
    }
    await db.pcc_founder_decisions().insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/business/decisions/{did}")
async def update_decision(did: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("title", "context", "decision", "expected_outcome", "review_date", "status")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "title" in upd and not str(upd["title"]).strip():
        raise HTTPException(status_code=400, detail="Decision title is required.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_founder_decisions().update_one({"id": did, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Decision not found.")
    return await db.pcc_founder_decisions().find_one({"id": did, "owner_id": owner["id"]}, {"_id": 0})


@router.delete("/business/decisions/{did}")
async def delete_decision(did: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_founder_decisions().delete_one({"id": did, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Decision not found.")
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# 7. ACTIVITY TRACKER, GOALS & PROGRESS, DAILY JOURNAL
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/activity-tracker")
async def list_activity_tracker(owner: dict = Depends(get_current_pcc_owner)):
    return await db.pcc_activity_tracker().find({"owner_id": owner["id"]}, {"_id": 0}).sort("date", -1).to_list(500)


@router.post("/activity-tracker")
async def create_activity_tracker(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "title": str(body.get("title") or "").strip(),
        "category": body.get("category", "deep_work"),
        "duration_minutes": int(body.get("duration_minutes") or 30),
        "date": body.get("date") or _today_str(),
        "notes": str(body.get("notes") or "").strip(),
        "created_at": now_iso(),
    }
    await db.pcc_activity_tracker().insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/activity-tracker/{aid}")
async def update_activity_tracker(aid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("title", "category", "duration_minutes", "date", "notes")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "duration_minutes" in upd:
        try:
            upd["duration_minutes"] = int(upd["duration_minutes"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid duration.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_activity_tracker().update_one({"id": aid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Activity record not found.")
    return await db.pcc_activity_tracker().find_one({"id": aid, "owner_id": owner["id"]}, {"_id": 0})


@router.delete("/activity-tracker/{aid}")
async def delete_activity_tracker(aid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_activity_tracker().delete_one({"id": aid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Activity record not found.")
    return {"ok": True}


@router.get("/goals")
async def list_goals(owner: dict = Depends(get_current_pcc_owner)):
    return await db.pcc_goals().find({"owner_id": owner["id"]}, {"_id": 0}).sort("created_at", -1).to_list(300)


@router.post("/goals")
async def create_goal(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "goal_type": body.get("goal_type", "personal"),  # personal | business | long_term
        "title": str(body.get("title") or "").strip(),
        "target_value": float(body.get("target_value") or 100),
        "current_value": float(body.get("current_value") or 0),
        "unit": str(body.get("unit") or "%").strip(),
        "deadline": body.get("deadline") or "",
        "milestones": body.get("milestones") or [],
        "status": body.get("status", "in_progress"),
        "created_at": now_iso(),
    }
    await db.pcc_goals().insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/goals/{gid}")
async def update_goal(gid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("goal_type", "title", "description", "target_value", "current_value", "unit", "deadline", "priority", "status", "milestones")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "title" in upd and not str(upd["title"]).strip():
        raise HTTPException(status_code=400, detail="Goal title is required.")
    for field in ("target_value", "current_value"):
        if field in upd:
            try:
                upd[field] = float(upd[field])
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"Invalid {field}.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_goals().update_one({"id": gid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Goal not found.")
    return {"ok": True}


@router.delete("/goals/{gid}")
async def delete_goal(gid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_goals().delete_one({"id": gid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Goal not found.")
    return {"ok": True}


@router.get("/journals")
async def list_journals(owner: dict = Depends(get_current_pcc_owner)):
    return await db.pcc_journals().find({"owner_id": owner["id"]}, {"_id": 0}).sort("date", -1).to_list(365)


@router.post("/journals")
async def create_journal(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "date": body.get("date") or _today_str(),
        "completed_summary": str(body.get("completed_summary") or "").strip(),
        "missed_summary": str(body.get("missed_summary") or "").strip(),
        "lessons_learned": str(body.get("lessons_learned") or "").strip(),
        "tomorrow_priorities": str(body.get("tomorrow_priorities") or "").strip(),
        "mood": body.get("mood", "focused"),
        "energy_score": int(body.get("energy_score") or 8),
        "created_at": now_iso(),
    }
    await db.pcc_journals().insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/journals/{jid}")
async def update_journal(jid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("date", "completed_summary", "missed_summary", "lessons_learned", "tomorrow_priorities", "mood", "energy_score")
    upd = {k: v for k, v in body.items() if k in allowed}
    if "energy_score" in upd:
        try:
            upd["energy_score"] = int(upd["energy_score"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid energy score.")
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_journals().update_one({"id": jid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Journal entry not found.")
    return await db.pcc_journals().find_one({"id": jid, "owner_id": owner["id"]}, {"_id": 0})


@router.delete("/journals/{jid}")
async def delete_journal(jid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_journals().delete_one({"id": jid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Journal entry not found.")
    await _audit(owner["id"], "delete_journal", "journal", jid)
    return {"ok": True}


# ══════════════════════════════════════════════════════════════════════════════
# 8. REPORTS, NOTIFICATIONS, SETTINGS & BACKUP
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/reports/analytics")
async def reports_analytics(owner: dict = Depends(get_current_pcc_owner)):
    oid = owner["id"]
    month = _month_str()
    tasks = await db.pcc_tasks().find({"owner_id": oid}, {"_id": 0}).to_list(2000)
    completed = sum(1 for t in tasks if t.get("status") == "completed")
    goals = await db.pcc_goals().find({"owner_id": oid}, {"_id": 0}).to_list(200)
    txns = await db.pcc_transactions().find({"owner_id": oid}, {"_id": 0}).to_list(5000)

    p_inc = sum(float(t.get("amount", 0)) for t in txns if t.get("scope") == "personal" and t.get("type") == "income" and str(t.get("date", "")).startswith(month))
    p_exp = sum(float(t.get("amount", 0)) for t in txns if t.get("scope") == "personal" and t.get("type") == "expense" and str(t.get("date", "")).startswith(month))
    b_inc = sum(float(t.get("amount", 0)) for t in txns if t.get("scope") == "business" and t.get("type") == "income" and str(t.get("date", "")).startswith(month))
    b_exp = sum(float(t.get("amount", 0)) for t in txns if t.get("scope") == "business" and t.get("type") == "expense" and str(t.get("date", "")).startswith(month))

    return {
        "month": month,
        "tasks_total": len(tasks),
        "tasks_completed": completed,
        "task_completion_rate": round((completed / len(tasks)) * 100) if tasks else 0,
        "goals_total": len(goals),
        "personal_finance": {"income": round(p_inc, 2), "expense": round(p_exp, 2), "net": round(p_inc - p_exp, 2)},
        "business_finance": {"income": round(b_inc, 2), "expense": round(b_exp, 2), "net": round(b_inc - b_exp, 2)},
    }


@router.get("/notifications")
async def list_notifications(owner: dict = Depends(get_current_pcc_owner)):
    oid = owner["id"]
    today = _today_str()
    # Dynamically surface overdue tasks & due recurring payments
    overdue = await db.pcc_tasks().count_documents({
        "owner_id": oid,
        "status": {"$in": ["pending", "in_progress"]},
        "due_date": {"$lt": today},
    })
    due_payments = await db.pcc_recurring_payments().count_documents({
        "owner_id": oid,
        "status": "active",
        "next_due_date": {"$lte": today},
    })
    stored = await db.pcc_notifications().find({"owner_id": oid}, {"_id": 0}).sort("created_at", -1).limit(50).to_list(50)
    return {
        "items": stored,
        "alerts": {
            "overdue_tasks": overdue,
            "due_recurring_payments": due_payments,
        },
    }


@router.post("/notifications/check-reminders")
async def check_and_generate_reminders(owner: dict = Depends(get_current_pcc_owner)):
    """Generate persistent in-app reminder notifications for due tasks & recurring payments."""
    oid = owner["id"]
    today = _today_str()
    created = 0
    due_tasks = await db.pcc_tasks().find({
        "owner_id": oid,
        "status": {"$in": ["pending", "in_progress"]},
        "due_date": {"$lte": today},
    }, {"_id": 0}).to_list(50)
    for t in due_tasks:
        exists = await db.pcc_notifications().find_one({"owner_id": oid, "ref_id": t["id"], "date": today})
        if not exists:
            await db.pcc_notifications().insert_one({
                "id": new_id(),
                "owner_id": oid,
                "ref_id": t["id"],
                "date": today,
                "kind": "task_reminder",
                "title": f"Task Due: {t.get('title')}",
                "read": False,
                "created_at": now_iso(),
            })
            created += 1
    return {"ok": True, "created": created}


@router.delete("/notifications/{nid}")
async def delete_notification(nid: str, owner: dict = Depends(get_current_pcc_owner)):
    res = await db.pcc_notifications().delete_one({"id": nid, "owner_id": owner["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found.")
    return {"ok": True}


@router.put("/notifications/{nid}")
async def update_notification(nid: str, body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = ("title", "read")
    upd = {k: v for k, v in body.items() if k in allowed}
    if not upd:
        raise HTTPException(status_code=400, detail="No valid fields provided.")
    upd["updated_at"] = now_iso()
    res = await db.pcc_notifications().update_one({"id": nid, "owner_id": owner["id"]}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found.")
    return await db.pcc_notifications().find_one({"id": nid, "owner_id": owner["id"]}, {"_id": 0})


@router.get("/settings")
async def get_pcc_settings(owner: dict = Depends(get_current_pcc_owner)):
    return owner.get("settings") or {}


@router.put("/settings")
async def update_pcc_settings(body: dict, owner: dict = Depends(get_current_pcc_owner)):
    allowed = {"theme", "currency", "daily_review_hour", "browser_notifications"}
    upd = {f"settings.{k}": v for k, v in body.items() if k in allowed}
    if not upd:
        raise HTTPException(status_code=400, detail="No valid settings provided.")
    upd["updated_at"] = now_iso()
    await db.pcc_users().update_one({"id": owner["id"]}, {"$set": upd})
    return {"ok": True}


@router.get("/audit-logs")
async def list_pcc_audit_logs(owner: dict = Depends(get_current_pcc_owner)):
    return await db.pcc_audit_logs().find({"owner_id": owner["id"]}, {"_id": 0}).sort("created_at", -1).limit(200).to_list(200)


@router.get("/archive")
async def list_archived_finance(owner: dict = Depends(get_current_pcc_owner)):
    rows = await db.pcc_archive().find(
        {"owner_id": owner["id"], "restored": False},
        {"_id": 0},
    ).sort("deleted_at", -1).to_list(500)
    return rows


@router.post("/archive/{archive_id}/restore")
async def restore_archived_transaction(archive_id: str, owner: dict = Depends(get_current_pcc_owner)):
    archived = await db.pcc_archive().find_one({
        "archive_id": archive_id,
        "owner_id": owner["id"],
        "restored": False,
    })
    if not archived:
        raise HTTPException(status_code=404, detail="Archived record not found.")

    restored = {k: v for k, v in archived.items() if k not in (
        "_id", "archive_id", "entity", "deleted_at", "restored",
    )}
    restored["restored_at"] = now_iso()
    restored["updated_at"] = now_iso()
    await db.pcc_transactions().update_one(
        {"id": restored["id"], "owner_id": owner["id"]},
        {"$set": restored},
        upsert=True,
    )

    amount = float(restored.get("amount") or 0)
    tx_type = restored.get("type")
    if restored.get("account_id"):
        delta = amount if tx_type == "income" else -amount
        await db.pcc_accounts().update_one(
            {"id": restored["account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": delta}, "$set": {"updated_at": now_iso()}},
        )
    if tx_type == "transfer" and restored.get("to_account_id"):
        await db.pcc_accounts().update_one(
            {"id": restored["to_account_id"], "owner_id": owner["id"]},
            {"$inc": {"balance": amount}, "$set": {"updated_at": now_iso()}},
        )
    await db.pcc_archive().update_one(
        {"archive_id": archive_id, "owner_id": owner["id"]},
        {"$set": {"restored": True, "restored_at": now_iso()}},
    )
    await _audit(owner["id"], "restore_transaction", "finance_transaction", restored["id"])
    return {"ok": True, "transaction": restored}


@router.get("/backup/export")
async def export_full_backup(owner: dict = Depends(get_current_pcc_owner)):
    oid = owner["id"]
    payload = {
        "exported_at": now_iso(),
        "owner_email": owner.get("email"),
        "tasks": await db.pcc_tasks().find({"owner_id": oid}, {"_id": 0}).to_list(5000),
        "routines": await db.pcc_routines().find({"owner_id": oid}, {"_id": 0}).to_list(500),
        "accounts": await db.pcc_accounts().find({"owner_id": oid}, {"_id": 0}).to_list(500),
        "transactions": await db.pcc_transactions().find({"owner_id": oid}, {"_id": 0}).to_list(10000),
        "archived_transactions": await db.pcc_archive().find({"owner_id": oid}, {"_id": 0}).to_list(5000),
        "budgets": await db.pcc_budgets().find({"owner_id": oid}, {"_id": 0}).to_list(500),
        "business_activities": await db.pcc_business_activities().find({"owner_id": oid}, {"_id": 0}).to_list(1000),
        "goals": await db.pcc_goals().find({"owner_id": oid}, {"_id": 0}).to_list(500),
        "journals": await db.pcc_journals().find({"owner_id": oid}, {"_id": 0}).to_list(1000),
    }
    raw = json.dumps(payload, indent=2, default=str)
    return StreamingResponse(
        io.BytesIO(raw.encode("utf-8")),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="pcc_backup_{_today_str()}.json"'},
    )
