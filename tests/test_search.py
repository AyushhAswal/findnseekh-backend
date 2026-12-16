"""Tests for teacher search, class search and location suggestions."""
from fastapi import status
from fastapi.testclient import TestClient

from src.category.models import CategoryModel


def _teacher(client: TestClient, email: str, name: str = "Real Teacher", profile: dict | None = None) -> str:
    """Register a teacher, fill their profile, and return the token."""
    client.post(
        "/api/v1/users/register",
        json={"name": name, "email": email, "password": "secret1234"},
    )
    token = client.post(
        "/api/v1/users/login",
        json={"email": email, "password": "secret1234"},
    ).json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/v1/users/become-teacher", headers=headers)
    resp = client.put("/api/v1/profile/teacher/me", json=profile or {}, headers=headers)
    assert resp.status_code == status.HTTP_200_OK
    return token


def _category(db, name: str = "Music", slug: str = "music") -> int:
    cat = db.query(CategoryModel).filter(CategoryModel.slug == slug).first()
    if cat is None:
        cat = CategoryModel(name=name, slug=slug)
        db.add(cat)
        db.commit()
        db.refresh(cat)
    return cat.id


def _published_class(client: TestClient, token: str, category_id: int, **fields) -> int:
    headers = {"Authorization": f"Bearer {token}"}
    body = {"description": "Weekly sessions", "category_id": category_id, **fields}
    resp = client.post("/api/v1/skills", json=body, headers=headers)
    assert resp.status_code == status.HTTP_201_CREATED, resp.text
    skill_id = resp.json()["data"]["id"]
    client.patch(f"/api/v1/skills/{skill_id}/status", json={"status": "published"}, headers=headers)
    return skill_id


def _teacher_names(client: TestClient, **params) -> list[str]:
    resp = client.get("/api/v1/teachers", params=params)
    assert resp.status_code == status.HTTP_200_OK
    return [t["name"] for t in resp.json()["data"]["teachers"]]


def test_teacher_search_matches_class_title(client: TestClient, db):
    """A teacher is found by the title of their class even if the bio doesn't mention it."""
    token = _teacher(client, "guitar@example.com", "Asha Rawat", {"bio": "Music teacher", "city": "Dehradun"})
    _published_class(client, token, _category(db), title="Guitar Class")

    assert _teacher_names(client, q="guitar") == ["Asha Rawat"]


def test_teacher_search_matches_profile_skills(client: TestClient, db):
    _teacher(client, "skills@example.com", "Vikram Negi", {"skills": ["Tabla", "Harmonium"]})
    assert _teacher_names(client, q="tabla") == ["Vikram Negi"]


def test_no_match_returns_empty_not_samples(client: TestClient, db):
    """With real teachers in the database, an unmatched search must not show sample teachers."""
    token = _teacher(client, "piano@example.com", "Meera Joshi", {"city": "Dehradun"})
    _published_class(client, token, _category(db), title="Piano Basics")

    resp = client.get("/api/v1/teachers", params={"q": "guitar"})
    data = resp.json()["data"]
    assert data["total"] == 0
    assert data["teachers"] == []


def test_city_filter_matches_class_city(client: TestClient, db):
    """A teacher with no profile city is found through the city on their class."""
    token = _teacher(client, "nocity@example.com", "Kabir Sen")
    _published_class(client, token, _category(db), title="Guitar Class", city="Dehradun")
    _teacher(client, "elsewhere@example.com", "Other Teacher", {"city": "Mumbai"})

    assert _teacher_names(client, city="dehradun") == ["Kabir Sen"]


def test_unknown_category_does_not_return_everyone(client: TestClient, db):
    music = _category(db)
    guitar = _teacher(client, "g@example.com", "Guitar Teacher")
    _published_class(client, guitar, music, title="Guitar Class")
    piano = _teacher(client, "p@example.com", "Piano Teacher")
    _published_class(client, piano, music, title="Piano Class")

    assert _teacher_names(client, category="Guitar") == ["Guitar Teacher"]

    featured = client.get("/api/v1/teachers/featured", params={"category": "Guitar", "limit": 6})
    real_names = {t["name"] for t in featured.json()["data"]} & {"Guitar Teacher", "Piano Teacher"}
    assert real_names == {"Guitar Teacher"}


def test_skill_search_mode_includes_both(client: TestClient, db):
    """Classes taught in both modes appear in online and offline searches."""
    token = _teacher(client, "modes@example.com")
    category_id = _category(db)
    _published_class(client, token, category_id, title="Hybrid Guitar", teaching_mode="both")
    _published_class(client, token, category_id, title="Studio Guitar", teaching_mode="offline")

    def titles(mode: str) -> set[str]:
        resp = client.get("/api/v1/skills/search", params={"query": " guitar ", "mode": mode})
        return {s["title"] for s in resp.json()["data"]}

    assert titles("online") == {"Hybrid Guitar"}
    assert titles("offline") == {"Hybrid Guitar", "Studio Guitar"}
    assert titles("all") == {"Hybrid Guitar", "Studio Guitar"}


def test_location_suggestions_count_teachers(client: TestClient, db):
    category_id = _category(db)
    _teacher(client, "d1@example.com", "One", {"city": "Dehradun", "state": "Uttarakhand"})
    _teacher(client, "d2@example.com", "Two", {"city": " dehradun "})
    three = _teacher(client, "d3@example.com", "Three")
    _published_class(client, three, category_id, title="Guitar Class", city="Dehradun")

    resp = client.get("/api/v1/locations/suggestions", params={"q": "dehra"})
    items = resp.json()["data"]
    dehradun = [i for i in items if i["city"].lower() == "dehradun"]
    assert len(dehradun) == 1
    assert dehradun[0]["teacher_count"] == 3
    assert dehradun[0]["state"] == "Uttarakhand"


# ---------------------------------------------------------------------------
# Near-me (distance) search
# ---------------------------------------------------------------------------
# Clock Tower, Dehradun. 0.0009 degrees of latitude is roughly 100 m.
HOME_LAT, HOME_LNG = 30.3245, 78.0418


def _near(client: TestClient, **params):
    return client.get(
        "/api/v1/teachers", params={"lat": HOME_LAT, "lng": HOME_LNG, **params}
    )


def test_near_me_finds_teacher_100m_away(client: TestClient, db):
    """The exact scenario: teacher saves coordinates, student searches ~100 m away."""
    token = _teacher(
        client, "near@example.com", "Nearby Guitarist",
        {"latitude": HOME_LAT + 0.0009, "longitude": HOME_LNG},
    )
    _published_class(client, token, _category(db), title="Guitar Class")

    resp = _near(client, q="guitar", radius_km=1)
    assert resp.status_code == status.HTTP_200_OK
    teachers = resp.json()["data"]["teachers"]
    assert [t["name"] for t in teachers] == ["Nearby Guitarist"]
    assert 0.09 < teachers[0]["distance_km"] < 0.11


def test_near_me_excludes_far_and_unlocated_teachers(client: TestClient, db):
    _teacher(client, "far@example.com", "Mussoorie Teacher", {"latitude": 30.4598, "longitude": 78.0644})  # ~15 km
    _teacher(client, "noloc@example.com", "No Location Teacher", {"city": "Dehradun"})
    _teacher(client, "close@example.com", "Close Teacher", {"latitude": HOME_LAT + 0.01, "longitude": HOME_LNG})

    data = _near(client, radius_km=5).json()["data"]
    assert [t["name"] for t in data["teachers"]] == ["Close Teacher"]
    assert data["total"] == 1

    wider = _near(client, radius_km=20).json()["data"]["teachers"]
    assert [t["name"] for t in wider] == ["Close Teacher", "Mussoorie Teacher"]  # nearest first


def test_near_me_respects_explicit_sort(client: TestClient, db):
    _teacher(client, "a@example.com", "Closer Junior",
             {"latitude": HOME_LAT + 0.001, "longitude": HOME_LNG, "experience_years": 1})
    _teacher(client, "b@example.com", "Farther Senior",
             {"latitude": HOME_LAT + 0.02, "longitude": HOME_LNG, "experience_years": 9})

    names = [t["name"] for t in _near(client, sort="experience").json()["data"]["teachers"]]
    assert names == ["Farther Senior", "Closer Junior"]


def test_near_me_with_no_teachers_returns_no_samples(client: TestClient):
    data = _near(client).json()["data"]
    assert data["total"] == 0 and data["teachers"] == []


def test_near_me_requires_both_coordinates(client: TestClient):
    assert client.get("/api/v1/teachers", params={"lat": HOME_LAT}).status_code == 422
    assert _near(client, radius_km=0).status_code == 422
    assert _near(client, radius_km=500).status_code == 422


def test_plain_search_has_no_distance(client: TestClient, db):
    _teacher(client, "plain@example.com", "Plain Teacher", {"latitude": HOME_LAT, "longitude": HOME_LNG})
    teachers = client.get("/api/v1/teachers").json()["data"]["teachers"]
    assert teachers[0]["distance_km"] is None


def _rate(db, email: str, rating: float | None, reviews: int) -> None:
    """Ratings come from reviews, not the teacher's own profile form: set them directly."""
    from src.profile.models import TeacherProfileModel
    from src.users.models import UserModel

    user = db.query(UserModel).filter(UserModel.email == email).one()
    profile = db.query(TeacherProfileModel).filter(TeacherProfileModel.user_id == user.id).one()
    profile.rating = rating
    profile.reviews_count = reviews
    db.commit()


def _home_teacher_names(client: TestClient, **params) -> list[str]:
    resp = client.get("/api/v1/home/overview", params=params)
    assert resp.status_code == status.HTTP_200_OK
    return [t["name"] for t in resp.json()["data"]["featured_teachers"]]


DEHRADUN = {"lat": 30.3165, "lng": 78.0322}


def test_home_recommends_best_rated_teachers_near_student(client: TestClient, db):
    """Nearby teachers come first, best rated first; far teachers only fill the gap."""
    near = {"city": "Dehradun", "latitude": 30.32, "longitude": 78.03}
    _teacher(client, "good@example.com", "Good Nearby", near)
    _teacher(client, "great@example.com", "Great Nearby", near)
    _teacher(client, "new@example.com", "New Nearby", near)
    _teacher(client, "far@example.com", "Top Far Away", {"city": "Chennai", "latitude": 13.04, "longitude": 80.23})
    _rate(db, "good@example.com", 4.5, 40)
    _rate(db, "great@example.com", 4.9, 120)
    _rate(db, "new@example.com", None, 0)
    _rate(db, "far@example.com", 5.0, 300)

    names = _home_teacher_names(client, **DEHRADUN)
    assert names[:3] == ["Great Nearby", "Good Nearby", "New Nearby"]
    assert "Top Far Away" in names[3:]

    # Without a location, the best rated anywhere leads.
    assert _home_teacher_names(client)[0] == "Top Far Away"


def test_home_weights_rating_by_review_count(client: TestClient, db):
    """A 5.0 from one review does not outrank a 4.8 from two hundred."""
    near = {"city": "Dehradun", "latitude": 30.32, "longitude": 78.03}
    _teacher(client, "one@example.com", "One Review", near)
    _teacher(client, "many@example.com", "Many Reviews", near)
    _rate(db, "one@example.com", 5.0, 1)
    _rate(db, "many@example.com", 4.8, 200)

    assert _home_teacher_names(client, **DEHRADUN)[:2] == ["Many Reviews", "One Review"]


def test_home_requires_both_coordinates(client: TestClient):
    resp = client.get("/api/v1/home/overview", params={"lat": 30.3})
    assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_min_rating_filters_on_real_rating(client: TestClient, db):
    _teacher(client, "high@example.com", "High Rated")
    _teacher(client, "low@example.com", "Low Rated")
    _rate(db, "high@example.com", 4.8, 50)
    _rate(db, "low@example.com", 4.1, 50)

    assert _teacher_names(client, min_rating=4.5) == ["High Rated"]
    assert _teacher_names(client, sort="rating") == ["High Rated", "Low Rated"]


def test_teacher_gender_is_saved_and_shown_on_cards(client: TestClient):
    token = _teacher(client, "saurav@example.com", "Saurav Rana", {"gender": "male"})
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/profile/teacher/me", headers=headers).json()["data"]["gender"] == "male"

    card = client.get("/api/v1/teachers").json()["data"]["teachers"][0]
    assert card["gender"] == "male"

    # Clearing it and bad values.
    assert client.put("/api/v1/profile/teacher/me", json={"gender": ""}, headers=headers).json()["data"]["gender"] is None
    bad = client.put("/api/v1/profile/teacher/me", json={"gender": "robot"}, headers=headers)
    assert bad.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
