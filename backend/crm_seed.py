import asyncio
import os
from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import db
from crm_models import Employee, Team
from auth import hash_password

async def seed_crm():
    print("Seeding real CRM users & business entities...")
    
    users = [
        {"email": "sanjayj@visitsarva.com", "role": "founder", "name": "Sanjay J", "dept": "Executive Board", "phone": "+919876540001"},
        {"email": "lakshmi@visitsarva.com", "role": "bdo", "name": "Lakshmi", "dept": "Business Development", "phone": "+919876540002"},
        {"email": "varun@visitsarva.com", "role": "team_lead", "name": "Varun", "dept": "Sales Management", "phone": "+919876540003"},
        {"email": "ramachari@visitsarva.com", "role": "executive", "name": "Ramachari", "dept": "Residential Sales", "phone": "+919876540004"},
        {"email": "rehan@visitsarva.com", "role": "trainee", "name": "Rehan", "dept": "Sales Trainee", "phone": "+919876540005"},
    ]
    
    password = hash_password(os.environ.get("CRM_DEFAULT_EMPLOYEE_PASSWORD", "Password123!"))
    emp_ids = {}
    
    for i, u in enumerate(users):
        existing = await db.employees().find_one({"email": u["email"]})
        if not existing:
            emp = Employee(
                employee_id=f"VS-EMP-{(i+1):06d}",
                name=u["name"],
                email=u["email"],
                phone=u["phone"],
                role=u["role"],
                department=u["dept"]
            )
            doc = emp.model_dump()
            doc["password_hash"] = password
            await db.employees().insert_one(doc)
            emp_ids[u["role"]] = emp.id
            print(f"Created real employee: {u['role']} - {u['email']}")
        else:
            # Always sync the password on startup so .env changes take effect immediately
            await db.employees().update_one(
                {"email": u["email"]},
                {"$set": {"password_hash": password, "role": u["role"], "name": u["name"]}}
            )
            emp_ids[u["role"]] = existing["id"]
            print(f"Updated password for: {u['role']} - {u['email']}")
            
    # ── Organizational Hierarchy & Team Achievers Setup ───────
    founder_id = emp_ids.get("founder")
    bdo_id = emp_ids.get("bdo")
    team_lead_id = emp_ids.get("team_lead")
    exec_id = emp_ids.get("executive")
    trainee_id = emp_ids.get("trainee")

    # 1. BDO reports to Founder
    if bdo_id and founder_id:
        await db.employees().update_one(
            {"id": bdo_id},
            {"$set": {"reporting_manager": founder_id, "created_by": founder_id}}
        )

    # 2. Verify / Seed TEAM ACHIEVERS team
    team_achievers = await db.teams().find_one({"name": "TEAM ACHIEVERS"})
    if not team_achievers and team_lead_id:
        team_obj = Team(
            team_id="VS-TEAM-000001",
            name="TEAM ACHIEVERS",
            team_leader_id=team_lead_id,
            created_by=bdo_id or founder_id,
            status="active"
        )
        await db.teams().insert_one(team_obj.model_dump())
        team_achievers_id = team_obj.id
        print("Created team: TEAM ACHIEVERS")
    elif team_achievers:
        team_achievers_id = team_achievers["id"]
        if team_lead_id:
            await db.teams().update_one(
                {"id": team_achievers_id},
                {"$set": {"team_leader_id": team_lead_id}}
            )
    else:
        team_achievers_id = None

    # 3. Team Leader reports to BDO & is linked to TEAM ACHIEVERS
    if team_lead_id:
        await db.employees().update_one(
            {"id": team_lead_id},
            {"$set": {
                "reporting_manager": bdo_id or founder_id,
                "team_id": team_achievers_id,
                "created_by": bdo_id or founder_id
            }}
        )

    # 4. Executive and Trainee report to Team Leader & belong to TEAM ACHIEVERS
    if team_lead_id:
        if exec_id:
            await db.employees().update_one(
                {"id": exec_id},
                {"$set": {
                    "reporting_manager": team_lead_id,
                    "team_id": team_achievers_id,
                    "created_by": team_lead_id
                }}
            )
        if trainee_id:
            await db.employees().update_one(
                {"id": trainee_id},
                {"$set": {
                    "reporting_manager": team_lead_id,
                    "team_id": team_achievers_id,
                    "created_by": team_lead_id
                }}
            )
            
    print("CRM seed completed successfully!")

if __name__ == "__main__":
    asyncio.run(seed_crm())
