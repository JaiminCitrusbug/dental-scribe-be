"""End-to-end auth verification against a running server (real single-loop pool)."""

import uuid

import httpx

BASE = "http://localhost:8000/api/v1"
EMAIL = f"clinic.{uuid.uuid4().hex[:8]}@yopmail.com"
PASSWORD = "Dental#2026"


def show(label: str, resp: httpx.Response) -> None:
    body = resp.json()
    print(f"{label:40} -> {resp.status_code} | {body.get('message')}")


with httpx.Client(timeout=15) as c:
    show(
        "register (valid, unique yopmail)",
        c.post(
            f"{BASE}/auth/register",
            json={
                "clinic_name": "Bright Smile Dental",
                "contact_name": "Dr. Sarah Mitchell",
                "email": EMAIL,
                "password": PASSWORD,
            },
        ),
    )
    show(
        "register (weak password blocked)",
        c.post(
            f"{BASE}/auth/register",
            json={"clinic_name": "X", "contact_name": "Dr X", "email": "w@gmail.com", "password": "weak"},
        ),
    )
    show(
        "register (test.com blocked)",
        c.post(
            f"{BASE}/auth/register",
            json={"clinic_name": "X", "contact_name": "Dr X", "email": "a@test.com", "password": "Dental#2026"},
        ),
    )
    show(
        "register (duplicate -> 409)",
        c.post(
            f"{BASE}/auth/register",
            json={"clinic_name": "Dup", "contact_name": "Dr D", "email": EMAIL, "password": PASSWORD},
        ),
    )

    login = c.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    show("login", login)
    access = login.json()["data"]["access_token"]
    refresh = login.json()["data"]["refresh_token"]

    show(
        "login (wrong password -> 401)",
        c.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": "Wrong#1234"}),
    )

    me = c.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {access}"})
    show("me (authenticated)", me)
    print("     me.data =", me.json()["data"])

    show("me (no token -> 401/403)", c.get(f"{BASE}/auth/me"))
    show(
        "refresh (new tokens)",
        c.post(f"{BASE}/auth/refresh", json={"refresh_token": refresh}),
    )
    show(
        "forgot-password (TEST sink logs link)",
        c.post(f"{BASE}/auth/forgot-password", json={"email": EMAIL}),
    )
