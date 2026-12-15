"""Regression tests for bugs found in the route audit."""
import pytest
from fastapi import status
from fastapi.testclient import TestClient

from src.category.models import CategoryModel
from src.profile.models import TeacherProfileModel
from src.skills.models import SkillListingModel
from src.users.models import UserModel


def _token(client: TestClient, email: str, teacher: bool = False) -> str:
    client.post(
        "/api/v1/users/register",
        json={"name": email.split("@")[0], "email": email, "password": "secret1234"},
    )
    token = client.post(
        "/api/v1/users/login", json={"email": email, "password": "secret1234"}
    ).json()["data"]["access_token"]
    if teacher:
        client.post("/api/v1/users/become-teacher", headers=_auth(token))
    return token


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _user_id(client: TestClient, token: str) -> int:
    return client.get("/api/v1/users/me", headers=_auth(token)).json()["data"]["id"]


@pytest.fixture
def category_id(db) -> int:
    cat = CategoryModel(name="Music", slug="music")
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat.id


def _listing(client: TestClient, token: str, category_id: int, title: str, publish: bool = True) -> int:
    resp = client.post(
        "/api/v1/skills",
        json={"title": title, "description": "Weekly", "category_id": category_id},
        headers=_auth(token),
    )
    skill_id = resp.json()["data"]["id"]
    if publish:
        client.patch(f"/api/v1/skills/{skill_id}/status", json={"status": "published"}, headers=_auth(token))
    return skill_id


def _deactivate(db, email: str) -> None:
    user = db.query(UserModel).filter(UserModel.email == email).first()
    user.is_active = False
    db.commit()


# --- users / auth -----------------------------------------------------------

def test_logout_twice_is_ok(client: TestClient):
    token = _token(client, "twice@example.com")
    assert client.post("/api/v1/users/logout", headers=_auth(token)).status_code == 200
    assert client.post("/api/v1/users/logout", headers=_auth(token)).status_code == 200
    assert client.get("/api/v1/users/me", headers=_auth(token)).status_code == 401


def test_deactivated_account_token_stops_working(client: TestClient, db):
    token = _token(client, "gone@example.com")
    _deactivate(db, "gone@example.com")
    assert client.get("/api/v1/users/me", headers=_auth(token)).status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.parametrize("email", ["not-an-email", "a@b", "two words@example.com"])
def test_register_rejects_invalid_email(client: TestClient, email: str):
    resp = client.post(
        "/api/v1/users/register", json={"name": "X", "email": email, "password": "secret1234"}
    )
    assert resp.status_code == 422


def test_login_with_non_argon_hash_is_401_not_500(client: TestClient, db):
    db.add(UserModel(name="Guest", email="guest@example.com", password_hash="no_login"))
    db.commit()
    resp = client.post("/api/v1/users/login", json={"email": "guest@example.com", "password": "no_login"})
    assert resp.status_code == 401


def test_become_teacher_repairs_missing_profile(client: TestClient, db):
    token = _token(client, "repair@example.com", teacher=True)
    user_id = _user_id(client, token)
    db.query(TeacherProfileModel).filter(TeacherProfileModel.user_id == user_id).delete()
    db.commit()
    resp = client.post("/api/v1/users/become-teacher", headers=_auth(token))
    assert resp.status_code in (200, 201)
    assert resp.json()["data"]["user_id"] == user_id


def test_authenticated_responses_are_not_publicly_cached(client: TestClient):
    token = _token(client, "cache@example.com")
    resp = client.get("/api/v1/users/me", headers=_auth(token))
    assert resp.headers["cache-control"] == "private, no-cache"
    assert "Authorization" in resp.headers.get("vary", "")
    assert "public" in client.get("/api/v1/categories").headers["cache-control"]


# --- profile -----------------------------------------------------------------

def test_teacher_profile_null_required_fields_are_ignored(client: TestClient):
    token = _token(client, "nulls@example.com", teacher=True)
    client.put("/api/v1/profile/teacher/me", json={"experience_years": 4}, headers=_auth(token))
    resp = client.put(
        "/api/v1/profile/teacher/me",
        json={"experience_years": None, "teaching_mode": None, "skills": None, "bio": "Hi"},
        headers=_auth(token),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["experience_years"] == 4
    assert data["teaching_mode"] == "both"
    assert data["skills"] == []
    assert data["bio"] == "Hi"


def test_public_teacher_profile_hides_deactivated(client: TestClient, db):
    token = _token(client, "hidden@example.com", teacher=True)
    user_id = _user_id(client, token)
    assert client.get(f"/api/v1/profile/teacher/{user_id}").status_code == 200
    _deactivate(db, "hidden@example.com")
    assert client.get(f"/api/v1/profile/teacher/{user_id}").status_code == 404
    assert client.get(f"/api/v1/teachers/{user_id}").status_code == 404


# --- skills ------------------------------------------------------------------

def test_unpublished_listing_only_visible_to_owner(client: TestClient, category_id):
    owner = _token(client, "owner@example.com", teacher=True)
    other = _token(client, "other@example.com")
    draft_id = _listing(client, owner, category_id, "Secret Draft", publish=False)

    assert client.get(f"/api/v1/skills/{draft_id}").status_code == 404
    assert client.get(f"/api/v1/skills/{draft_id}", headers=_auth(other)).status_code == 404
    assert client.get(f"/api/v1/skills/{draft_id}", headers=_auth(owner)).status_code == 200

    client.patch(f"/api/v1/skills/{draft_id}/status", json={"status": "published"}, headers=_auth(owner))
    assert client.get(f"/api/v1/skills/{draft_id}").status_code == 200


def test_deactivated_teacher_listings_are_hidden(client: TestClient, db, category_id):
    token = _token(client, "quit@example.com", teacher=True)
    user_id = _user_id(client, token)
    skill_id = _listing(client, token, category_id, "Sitar Lessons")
    _deactivate(db, "quit@example.com")

    def titles(path, **params):
        return [s["title"] for s in client.get(path, params=params).json()["data"]]

    assert "Sitar Lessons" not in titles("/api/v1/skills")
    assert "Sitar Lessons" not in titles("/api/v1/skills/search", query="sitar")
    assert "Sitar Lessons" not in titles(f"/api/v1/skills/categories/{category_id}")
    assert client.get(f"/api/v1/skills/{skill_id}").status_code == 404
    assert client.get(f"/api/v1/skills/teachers/{user_id}").status_code == 404


def test_popular_skills_counts_listings(client: TestClient, category_id):
    a = _token(client, "pa@example.com", teacher=True)
    b = _token(client, "pb@example.com", teacher=True)
    _listing(client, a, category_id, "Ukulele")
    _listing(client, b, category_id, "ukulele ")
    _listing(client, b, category_id, "Flute")
    data = client.get("/api/v1/skills/popular", params={"limit": 3}).json()["data"]
    assert data[0]["name"].lower() == "ukulele"
    assert data[0]["count"] == 2


# --- requests and enquiries -------------------------------------------------

def test_duplicate_open_request_rejected(client: TestClient, category_id):
    teacher = _token(client, "rt@example.com", teacher=True)
    student = _token(client, "rs@example.com")
    skill_id = _listing(client, teacher, category_id, "Drums")
    body = {"skill_listing_id": skill_id, "message": "Hi"}

    first = client.post("/api/v1/requests", json=body, headers=_auth(student))
    assert first.status_code == 201
    assert client.post("/api/v1/requests", json=body, headers=_auth(student)).status_code == 409

    client.patch(f"/api/v1/requests/{first.json()['data']['id']}/cancel", headers=_auth(student))
    assert client.post("/api/v1/requests", json=body, headers=_auth(student)).status_code == 201


def test_enquiry_uses_chosen_listing(client: TestClient, category_id):
    teacher = _token(client, "et@example.com", teacher=True)
    teacher_id = _user_id(client, teacher)
    student = _token(client, "es@example.com")
    _listing(client, teacher, category_id, "Older Class")
    chosen = _listing(client, teacher, category_id, "Chosen Class")

    resp = client.post(
        f"/api/v1/teachers/{teacher_id}/enquiry",
        json={"skill_listing_id": chosen, "message": "Hello"},
        headers=_auth(student),
    )
    assert resp.status_code == 201
    req = client.get(f"/api/v1/requests/{resp.json()['data']['id']}", headers=_auth(student)).json()["data"]
    assert req["skill_listing_id"] == chosen

    # Asking again while the first is open is a duplicate.
    again = client.post(
        f"/api/v1/teachers/{teacher_id}/enquiry",
        json={"skill_listing_id": chosen, "message": "Hello"},
        headers=_auth(student),
    )
    assert again.status_code == 409


def test_enquiry_rejects_listing_of_other_teacher(client: TestClient, category_id):
    teacher = _token(client, "e1@example.com", teacher=True)
    teacher_id = _user_id(client, teacher)
    _listing(client, teacher, category_id, "Mine")
    stranger = _token(client, "e2@example.com", teacher=True)
    foreign = _listing(client, stranger, category_id, "Not Theirs")
    resp = client.post(
        f"/api/v1/teachers/{teacher_id}/enquiry", json={"skill_listing_id": foreign}
    )
    assert resp.status_code == 404


def test_enquiry_never_creates_a_listing(client: TestClient, db):
    teacher = _token(client, "nolist@example.com", teacher=True)
    teacher_id = _user_id(client, teacher)
    student = _token(client, "asker@example.com")
    resp = client.post(f"/api/v1/teachers/{teacher_id}/enquiry", json={"message": "Hi"}, headers=_auth(student))
    assert resp.status_code == 400
    assert db.query(SkillListingModel).count() == 0


@pytest.mark.parametrize("mode,expected", [(None, 201), ("OFFLINE", 201), ("telepathy", 422)])
def test_enquiry_teaching_mode_validation(client: TestClient, category_id, mode, expected):
    teacher = _token(client, f"m{expected}{mode}@example.com".lower(), teacher=True)
    teacher_id = _user_id(client, teacher)
    _listing(client, teacher, category_id, "Mode Class")
    resp = client.post(f"/api/v1/teachers/{teacher_id}/enquiry", json={"teaching_mode": mode})
    assert resp.status_code == expected
