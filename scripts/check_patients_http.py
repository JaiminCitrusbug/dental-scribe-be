"""End-to-end patients + dashboard verification against a running server."""

import uuid

import httpx

BASE = "http://localhost:8000/api/v1"
EMAIL = f"clinic.{uuid.uuid4().hex[:8]}@yopmail.com"
PASSWORD = "Dental#2026"


def show(label: str, resp: httpx.Response) -> None:
    print(f"{label:44} -> {resp.status_code} | {resp.json().get('message')}")


with httpx.Client(timeout=15) as c:
    c.post(
        f"{BASE}/auth/register",
        json={"clinic_name": "Bright Smile Dental", "contact_name": "Dr. Sarah Mitchell", "email": EMAIL, "password": PASSWORD},
    )
    access = c.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD}).json()["data"]["access_token"]
    h = {"Authorization": f"Bearer {access}"}

    # Create
    created = c.post(
        f"{BASE}/patients",
        headers=h,
        json={"first_name": "Mark", "last_name": "Johnson", "email": "mark@yopmail.com", "phone": "+15550100", "date_of_birth": "1985-04-12"},
    )
    show("create patient", created)
    pid = created.json()["data"]["id"]
    print("     full_name =", created.json()["data"].get("full_name"))

    c.post(f"{BASE}/patients", headers=h, json={"first_name": "Robert", "last_name": "Fox"})

    # List + search
    listed = c.get(f"{BASE}/patients?page=1&page_size=10", headers=h)
    show("list patients", listed)
    print("     meta =", listed.json().get("meta"))

    searched = c.get(f"{BASE}/patients?search=mark", headers=h)
    print(f"{'search patients (mark)':44} -> {searched.status_code} | found {len(searched.json()['data'])}")

    # Get one
    show("get patient", c.get(f"{BASE}/patients/{pid}", headers=h))

    # Update
    show("update patient", c.put(f"{BASE}/patients/{pid}", headers=h, json={"phone": "+15559999"}))

    # Ownership: no token -> 401
    show("list without token (401)", c.get(f"{BASE}/patients"))

    # Dashboard summary
    summary = c.get(f"{BASE}/dashboard/summary", headers=h)
    show("dashboard summary", summary)
    d = summary.json()["data"]
    print("     total_patients =", d["total_patients"], "| new_this_month =", d["new_patients_this_month"], "| recent =", len(d["recent_patients"]))

    # Delete (soft)
    show("delete patient", c.delete(f"{BASE}/patients/{pid}", headers=h))
    after = c.get(f"{BASE}/patients", headers=h)
    print("     patients after delete =", after.json()["meta"]["total"])
