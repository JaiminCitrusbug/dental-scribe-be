"""End-to-end auth smoke test against the real DB via TestClient."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

API = "/api/v1"
client = TestClient(app)

EMAIL = "clinic.tester@yopmail.com"
PASSWORD = "Dental#2026"


def show(label: str, resp) -> None:
    print(f"{label:38} -> {resp.status_code} {resp.json().get('message')}")


# 1. Register (201, or 409 if already present from a previous run)
r = client.post(
    f"{API}/auth/register",
    json={
        "clinic_name": "Bright Smile Dental",
        "contact_name": "Dr. Sarah Mitchell",
        "email": EMAIL,
        "password": PASSWORD,
    },
)
show("register (valid, yopmail allowed)", r)

# 2. Validation: weak password -> 422
r_weak = client.post(
    f"{API}/auth/register",
    json={"clinic_name": "X Clinic", "contact_name": "Dr X", "email": "weak@gmail.com", "password": "weak"},
)
show("register (weak password blocked)", r_weak)

# 3. Validation: disposable/test domain -> 422
r_block = client.post(
    f"{API}/auth/register",
    json={"clinic_name": "X Clinic", "contact_name": "Dr X", "email": "someone@test.com", "password": "Dental#2026"},
)
show("register (test.com domain blocked)", r_block)

# 4. Login
r_login = client.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD})
show("login", r_login)
tokens = r_login.json().get("data", {})
access = tokens.get("access_token")

# 5. Wrong password -> 401
r_bad = client.post(f"{API}/auth/login", json={"email": EMAIL, "password": "Wrong#1234"})
show("login (wrong password rejected)", r_bad)

# 6. /me with token
r_me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {access}"})
show("me (authenticated)", r_me)
print("   me.data =", r_me.json().get("data"))

# 7. /me without token -> 401/403
r_noauth = client.get(f"{API}/auth/me")
show("me (no token rejected)", r_noauth)

# 8. Forgot password (logs reset link via TEST sink)
r_forgot = client.post(f"{API}/auth/forgot-password", json={"email": EMAIL})
show("forgot-password (TEST sink)", r_forgot)
