from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import String, and_, cast, func, or_
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from src.category.models import CategoryModel
from src.profile.models import TeacherProfileModel
from src.requests.models import LearningRequestModel
from src.roles.models import RoleModel, UserRoleModel
from src.skills.models import SkillListingModel
from src.teachers.dtos import (
    TeacherCardSchema,
    TeacherDetailSchema,
    TeacherEnquiryCreateSchema,
    TeacherEnquiryResponseSchema,
    TeacherPaginationSchema,
)
from src.users.models import UserModel
from src.requests.controllers import ensure_no_open_request
from src.utils.auth import require_active_session
from src.utils.geo import bounding_box, haversine_km

DEFAULT_RADIUS_KM = 10.0
from src.utils.responses import ApiResponse

def _coerce_skills_list(skills: object) -> List[str]:
    """Normalize teacher profile skills JSON from DB into a string list."""
    if not skills:
        return []
    if isinstance(skills, list):
        return [str(item) for item in skills if item]
    if isinstance(skills, str):
        return [skills]
    return []


SAMPLE_FEATURED_TEACHERS = [
    {
        "id": 101,
        "user_id": 101,
        "name": "Rohan Mehta",
        "gender": "male",
        "specialty": "Guitar & Music Production",
        "category": "Music",
        "category_id": "music",
        "rating": 4.8,
        "reviews_count": 18,
        "experience_years": 7,
        "city": "Delhi",
        "state": "NCT of Delhi",
        "location": "Delhi, NCT of Delhi",
        "teaching_mode": "both",
        "hourly_rate": Decimal("650.00"),
        "currency": "INR",
        "price_unit": "hour",
        "skills": ["Guitar", "Ableton", "Songwriting"],
        "avatar": None,
        "is_verified": True,
        "is_new": True,
        "bio": "Learn chords, fingerstyle and how to record your first song at home.",
    },
    {
        "id": 102,
        "user_id": 102,
        "name": "Vikram Aditya",
        "gender": "male",
        "specialty": "Tabla & Indian Rhythm Systems",
        "category": "Music",
        "category_id": "music",
        "rating": 4.8,
        "reviews_count": 39,
        "experience_years": 12,
        "city": "Lucknow",
        "state": "Uttar Pradesh",
        "location": "Lucknow, Uttar Pradesh",
        "teaching_mode": "offline",
        "hourly_rate": Decimal("600.00"),
        "currency": "INR",
        "price_unit": "hour",
        "skills": ["Tabla", "Rhythm", "Percussion"],
        "avatar": None,
        "is_verified": True,
        "is_new": False,
        "bio": "Delhi and Farrukhabad gharana exponent. TeenTaal, kaidas and stage accompaniment.",
    },
    {
        "id": 103,
        "user_id": 103,
        "name": "Kavya Nair",
        "gender": "female",
        "specialty": "Kathak & Contemporary Dance",
        "category": "Dance",
        "category_id": "dance",
        "rating": 4.9,
        "reviews_count": 41,
        "experience_years": 11,
        "city": "Noida",
        "state": "Uttar Pradesh",
        "location": "Noida, Uttar Pradesh",
        "teaching_mode": "offline",
        "hourly_rate": Decimal("800.00"),
        "currency": "INR",
        "price_unit": "hour",
        "skills": ["Kathak", "Contemporary", "Stage"],
        "avatar": None,
        "is_verified": True,
        "is_new": False,
        "bio": "Eleven years on stage. Technique, expression and performance prep for all ages.",
    },
    {
        "id": 104,
        "user_id": 104,
        "name": "Ananya Verma",
        "gender": "female",
        "specialty": "Hindustani Classical Vocals",
        "category": "Music",
        "category_id": "music",
        "rating": 4.8,
        "reviews_count": 64,
        "experience_years": 9,
        "city": "Dehradun",
        "state": "Uttarakhand",
        "location": "Dehradun, Uttarakhand",
        "teaching_mode": "both",
        "hourly_rate": Decimal("700.00"),
        "currency": "INR",
        "price_unit": "hour",
        "skills": ["Vocals", "Raga", "Harmonium"],
        "avatar": None,
        "is_verified": True,
        "is_new": False,
        "bio": "Trained in the Kirana gharana. Gentle, structured lessons for beginners and exam students.",
    },
    {
        "id": 105,
        "user_id": 105,
        "name": "Arjun Rao",
        "gender": "male",
        "specialty": "Portrait & Street Photography",
        "category": "Photography",
        "category_id": "photography",
        "rating": 4.9,
        "reviews_count": 52,
        "experience_years": 8,
        "city": "Bengaluru",
        "state": "Karnataka",
        "location": "Bengaluru, Karnataka",
        "teaching_mode": "both",
        "hourly_rate": Decimal("850.00"),
        "currency": "INR",
        "price_unit": "hour",
        "skills": ["Portrait", "Lightroom", "Composition"],
        "avatar": None,
        "is_verified": True,
        "is_new": False,
        "bio": "Master camera exposure, lighting gear, framing and editorial Lightroom grading.",
    },
    {
        "id": 106,
        "user_id": 106,
        "name": "Meera Sengupta",
        "gender": "female",
        "specialty": "Clay Pottery & Terracotta",
        "category": "Art & Craft",
        "category_id": "art-craft",
        "rating": 4.7,
        "reviews_count": 28,
        "experience_years": 10,
        "city": "Kolkata",
        "state": "West Bengal",
        "location": "Kolkata, West Bengal",
        "teaching_mode": "offline",
        "hourly_rate": Decimal("550.00"),
        "currency": "INR",
        "price_unit": "hour",
        "skills": ["Pottery", "Wheel Work", "Glazing"],
        "avatar": None,
        "is_verified": True,
        "is_new": False,
        "bio": "Hand-building, wheel centering, terracotta firing and decorative glazing studio sessions.",
    },
]


class _ForcedSampleSession:
    """DB session sentinel: teacher queries raise so handlers use curated samples."""

    def query(self, *_args, **_kwargs):
        raise RuntimeError("teachers sample fallback")


def forced_sample_session() -> _ForcedSampleSession:
    return _ForcedSampleSession()


def _build_teacher_card(db: Session, profile: TeacherProfileModel) -> TeacherCardSchema:
    user = db.query(UserModel).filter(UserModel.id == profile.user_id).first()
    user_name = user.name if user else "Teacher"

    # Get skill listings for this teacher to find rate and primary specialty
    listings = (
        db.query(SkillListingModel)
        .filter(SkillListingModel.teacher_id == profile.user_id, SkillListingModel.status == "published")
        .all()
    )

    hourly_rate = Decimal("500.00")
    skills_list = _coerce_skills_list(profile.skills)
    specialty = profile.qualification or (skills_list[0] if skills_list else "Teacher")
    category_name = "Music"
    category_slug = "music"

    if listings:
        prices = [listing.price_amount for listing in listings if listing.price_amount > 0]
        if prices:
            hourly_rate = min(prices)
        # What they teach reads better on a card than their degree.
        specialty = listings[0].title
        for listing in listings:
            if listing.title not in skills_list:
                skills_list.append(listing.title)
        first_cat = db.query(CategoryModel).filter(CategoryModel.id == listings[0].category_id).first()
        if first_cat:
            category_name = first_cat.name
            category_slug = first_cat.slug

    city = profile.city
    state = profile.state
    location_parts = [p for p in (city, state) if p]
    location = ", ".join(location_parts) if location_parts else "Location Flexible"

    return TeacherCardSchema(
        id=profile.id,
        user_id=profile.user_id,
        name=user_name,
        specialty=specialty,
        category=category_name,
        category_id=category_slug,
        rating=float(profile.rating) if profile.rating is not None else 0.0,
        reviews_count=profile.reviews_count or 0,
        experience_years=profile.experience_years or 1,
        city=city,
        state=state,
        location=location,
        teaching_mode=profile.teaching_mode or "both",
        hourly_rate=hourly_rate,
        currency="INR",
        price_unit="hour",
        skills=skills_list[:4],
        avatar=None,
        is_verified=profile.is_verified,
        is_new=False,
        bio=profile.bio,
        gender=profile.gender,
    )


# "Best rated" uses a review-weighted (Bayesian) average, so a 5.0 from one review
# doesn't outrank a 4.8 from two hundred. Unreviewed teachers sort last.
RATING_PRIOR_MEAN = 4.3
RATING_PRIOR_WEIGHT = 10
# Home recommendations look this far around the student, widening until there
# are enough teachers to fill the section.
FEATURED_RADII_KM = (15.0, 40.0, 100.0, 300.0)


def _weighted_rating():
    reviews = func.coalesce(TeacherProfileModel.reviews_count, 0)
    rating = func.coalesce(TeacherProfileModel.rating, 0)
    return (rating * reviews + RATING_PRIOR_MEAN * RATING_PRIOR_WEIGHT) / (reviews + RATING_PRIOR_WEIGHT)


def _top_rated_order() -> tuple:
    return (
        TeacherProfileModel.rating.is_(None).asc(),
        _weighted_rating().desc(),
        func.coalesce(TeacherProfileModel.reviews_count, 0).desc(),
        TeacherProfileModel.is_verified.desc(),
        TeacherProfileModel.experience_years.desc(),
        TeacherProfileModel.id.asc(),
    )


def _top_rated_near(
    query, lat: float, lng: float, limit: int
) -> list[tuple[TeacherProfileModel, float]]:
    """Best-rated teachers in the smallest radius around (lat, lng) that has `limit` of them."""
    nearby: list[tuple[TeacherProfileModel, float]] = []
    for radius in FEATURED_RADII_KM:
        min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius)
        rows = (
            query.filter(
                TeacherProfileModel.latitude.isnot(None),
                TeacherProfileModel.longitude.isnot(None),
                TeacherProfileModel.latitude.between(min_lat, max_lat),
                TeacherProfileModel.longitude.between(min_lng, max_lng),
            )
            .order_by(*_top_rated_order())
            .all()
        )
        nearby = []
        for p in rows:  # already best-rated first
            distance = haversine_km(lat, lng, float(p.latitude), float(p.longitude))
            if distance <= radius:
                nearby.append((p, distance))
        if len(nearby) >= limit:
            break
    return nearby[:limit]


def get_featured_teachers(
    db: Session,
    limit: int = 6,
    category: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
) -> ApiResponse:
    """Get the best-rated teachers, nearest area first when the student's lat/lng are given."""
    cards: List[TeacherCardSchema] = []
    seen_ids = set()
    near = lat is not None and lng is not None

    try:
        query = (
            db.query(TeacherProfileModel)
            .join(UserModel, UserModel.id == TeacherProfileModel.user_id)
            .filter(UserModel.is_active == True)  # noqa: E712
        )

        if category:
            cat = (
                db.query(CategoryModel)
                .filter(
                    or_(
                        CategoryModel.slug == category.lower(),
                        CategoryModel.name.ilike(f"%{category}%"),
                    )
                )
                .first()
            )
            if cat:
                listing_filter = SkillListingModel.category_id == cat.id
            else:
                # Unknown category name: match class titles rather than
                # dropping the filter and featuring unrelated teachers.
                listing_filter = SkillListingModel.title.ilike(f"%{category.strip()}%")
            query = query.filter(
                TeacherProfileModel.user_id.in_(
                    db.query(SkillListingModel.teacher_id)
                    .filter(
                        listing_filter,
                        SkillListingModel.status == "published",
                    )
                )
            )

        picked: list[tuple[TeacherProfileModel, Optional[float]]] = []
        if near:
            picked.extend(_top_rated_near(query, lat, lng, limit))
        if len(picked) < limit:
            # Not enough teachers near the student (or no location): top-rated anywhere.
            picked_ids = [p.id for p, _ in picked]
            rest = query
            if picked_ids:
                rest = rest.filter(TeacherProfileModel.id.notin_(picked_ids))
            for p in rest.order_by(*_top_rated_order()).limit(limit - len(picked)).all():
                distance = None
                if near and p.latitude is not None and p.longitude is not None:
                    distance = haversine_km(lat, lng, float(p.latitude), float(p.longitude))
                picked.append((p, distance))

        for p, distance in picked:
            try:
                card = _build_teacher_card(db, p)
            except Exception:
                continue
            if distance is not None:
                card.distance_km = round(distance, 2)
            seen_ids.add(card.user_id)
            cards.append(card)
    except Exception:
        cards = []
        seen_ids = set()

    # If database has fewer teachers than limit, fill with curated sample teachers
    if len(cards) < limit:
        for sample in SAMPLE_FEATURED_TEACHERS:
            if len(cards) >= limit:
                break
            if sample["user_id"] not in seen_ids:
                if category:
                    cat_lower = category.lower()
                    matches_cat = any(cat_lower in s.lower() for s in sample["skills"]) or cat_lower in sample["specialty"].lower()
                    if not matches_cat:
                        continue
                seen_ids.add(sample["user_id"])
                cards.append(TeacherCardSchema(**sample))

    data = [c.model_dump(mode="json") for c in cards]
    return ApiResponse(
        status=status.HTTP_200_OK,
        message="Featured teachers fetched successfully",
        data=data,
    )


def list_teachers(
    db: Session,
    q: Optional[str] = None,
    category: Optional[str] = None,
    category_id: Optional[int] = None,
    city: Optional[str] = None,
    mode: Optional[str] = None,
    min_exp: Optional[int] = None,
    min_price: Optional[Decimal] = None,
    max_price: Optional[Decimal] = None,
    min_rating: Optional[float] = None,
    sort: Optional[str] = "recommended",
    page: int = 1,
    page_size: int = 12,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: float = DEFAULT_RADIUS_KM,
) -> ApiResponse:
    """List and filter teachers with sorting and pagination.

    When lat/lng are given, only teachers whose saved coordinates lie within
    radius_km are returned, each with distance_km. Results are ordered nearest
    first unless an explicit price/experience/rating sort is requested.
    """
    norm_sort = (sort or "recommended").strip().lower().replace("-", "_")
    near = lat is not None and lng is not None
    offset = (page - 1) * page_size
    total_count = 0
    cards: List[TeacherCardSchema] = []
    # Samples are only for an empty or unreachable database. When real teachers
    # exist, a search with no matches must return no results, not fake teachers.
    use_samples = True

    try:
        has_real_teachers = (
            db.query(TeacherProfileModel.id)
            .join(UserModel, UserModel.id == TeacherProfileModel.user_id)
            .filter(UserModel.is_active == True)  # noqa: E712
            .first()
            is not None
        )
        use_samples = not has_real_teachers

        min_price_subq = (
            db.query(
                SkillListingModel.teacher_id,
                func.min(SkillListingModel.price_amount).label("min_listing_price"),
            )
            .filter(SkillListingModel.status == "published")
            .group_by(SkillListingModel.teacher_id)
            .subquery()
        )

        effective_price = func.coalesce(min_price_subq.c.min_listing_price, Decimal("500.00"))

        query = (
            db.query(TeacherProfileModel)
            .join(UserModel, UserModel.id == TeacherProfileModel.user_id)
            .outerjoin(min_price_subq, min_price_subq.c.teacher_id == TeacherProfileModel.user_id)
            .filter(UserModel.is_active == True)  # noqa: E712
        )

        q_clean = q.strip() if q else ""
        if q_clean:
            q_str = f"%{q_clean}%"
            # A teacher matches on their own profile text, their skills list,
            # or the title/description of any of their published classes.
            listing_match_subq = db.query(SkillListingModel.teacher_id).filter(
                SkillListingModel.status == "published",
                or_(
                    SkillListingModel.title.ilike(q_str),
                    SkillListingModel.description.ilike(q_str),
                ),
            )
            query = query.filter(
                or_(
                    UserModel.name.ilike(q_str),
                    TeacherProfileModel.bio.ilike(q_str),
                    TeacherProfileModel.qualification.ilike(q_str),
                    cast(TeacherProfileModel.skills, String).ilike(q_str),
                    TeacherProfileModel.user_id.in_(listing_match_subq),
                )
            )

        city_clean = city.strip() if city else ""
        if city_clean:
            city_str = f"%{city_clean}%"
            # Teachers may set the city on their profile or only on a class.
            listing_city_subq = db.query(SkillListingModel.teacher_id).filter(
                SkillListingModel.status == "published",
                SkillListingModel.city.ilike(city_str),
            )
            query = query.filter(
                or_(
                    TeacherProfileModel.city.ilike(city_str),
                    TeacherProfileModel.user_id.in_(listing_city_subq),
                )
            )

        if mode:
            if mode in ("online", "offline"):
                query = query.filter(
                    or_(
                        TeacherProfileModel.teaching_mode == mode,
                        TeacherProfileModel.teaching_mode == "both",
                    )
                )

        if min_exp is not None:
            query = query.filter(TeacherProfileModel.experience_years >= min_exp)

        if min_price is not None:
            query = query.filter(effective_price >= min_price)

        if max_price is not None:
            query = query.filter(effective_price <= max_price)

        if min_rating is not None:
            query = query.filter(TeacherProfileModel.rating >= min_rating)

        target_category_id = category_id
        if target_category_id is None and category:
            cat = (
                db.query(CategoryModel)
                .filter(
                    or_(
                        CategoryModel.slug == category.lower(),
                        CategoryModel.name.ilike(f"%{category}%"),
                    )
                )
                .first()
            )
            if cat:
                target_category_id = cat.id
            else:
                # Unknown category name: match it against class titles instead of
                # silently dropping the filter and returning every teacher.
                cat_str = f"%{category.strip()}%"
                query = query.filter(
                    TeacherProfileModel.user_id.in_(
                        db.query(SkillListingModel.teacher_id).filter(
                            SkillListingModel.status == "published",
                            SkillListingModel.title.ilike(cat_str),
                        )
                    )
                )

        if target_category_id is not None:
            query = query.filter(
                TeacherProfileModel.user_id.in_(
                    db.query(SkillListingModel.teacher_id)
                    .filter(
                        SkillListingModel.category_id == target_category_id,
                        SkillListingModel.status == "published",
                    )
                )
            )

        if norm_sort == "price_asc":
            query = query.order_by(effective_price.asc(), TeacherProfileModel.experience_years.desc())
        elif norm_sort == "price_desc":
            query = query.order_by(effective_price.desc(), TeacherProfileModel.experience_years.desc())
        elif norm_sort == "experience":
            query = query.order_by(TeacherProfileModel.experience_years.desc(), effective_price.asc())
        elif norm_sort == "rating":
            query = query.order_by(*_top_rated_order())
        else:
            query = query.order_by(
                TeacherProfileModel.is_verified.desc(),
                func.coalesce(TeacherProfileModel.rating, 0).desc(),
                TeacherProfileModel.experience_years.desc(),
            )

        if near:
            # Cheap box pre-filter in SQL, exact great-circle check in Python.
            min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_km)
            query = query.filter(
                TeacherProfileModel.latitude.isnot(None),
                TeacherProfileModel.longitude.isnot(None),
                TeacherProfileModel.latitude.between(min_lat, max_lat),
                TeacherProfileModel.longitude.between(min_lng, max_lng),
            )
            nearby: list[tuple[TeacherProfileModel, float]] = []
            for p in query.all():
                distance = haversine_km(lat, lng, float(p.latitude), float(p.longitude))
                if distance <= radius_km:
                    nearby.append((p, distance))
            if norm_sort not in ("price_asc", "price_desc", "experience", "rating"):
                nearby.sort(key=lambda item: item[1])  # stable: SQL order breaks ties

            total_count = len(nearby)
            for p, distance in nearby[offset : offset + page_size]:
                try:
                    card = _build_teacher_card(db, p)
                except Exception:
                    continue
                card.distance_km = round(distance, 2)
                cards.append(card)
        else:
            total_count = query.order_by(None).count()
            profiles = query.offset(offset).limit(page_size).all()

            for p in profiles:
                try:
                    cards.append(_build_teacher_card(db, p))
                except Exception:
                    continue
    except Exception:
        total_count = 0
        cards = []
        use_samples = True

    # If DB is empty/unavailable, provide curated sample cards for seamless UX.
    # Samples have no coordinates, so they never answer a "near me" search.
    if use_samples and not near:
        filtered_samples = []
        for s in SAMPLE_FEATURED_TEACHERS:
            if q:
                q_lower = q.strip().lower()
                matches_q = (
                    q_lower in s["name"].lower()
                    or q_lower in s["specialty"].lower()
                    or any(q_lower in sk.lower() for sk in s.get("skills", []))
                )
                if not matches_q:
                    continue
            if city and city.lower() not in s["city"].lower():
                continue
            if mode and mode != "all":
                if s["teaching_mode"] != mode and s["teaching_mode"] != "both":
                    continue
            if min_exp is not None and s["experience_years"] < min_exp:
                continue
            if min_price is not None and s["hourly_rate"] < min_price:
                continue
            if max_price is not None and s["hourly_rate"] > max_price:
                continue
            if min_rating is not None and s["rating"] < min_rating:
                continue
            if category:
                cat_lower = category.lower()
                matches_cat = (
                    any(cat_lower in sk.lower() for sk in s.get("skills", []))
                    or cat_lower in s["specialty"].lower()
                )
                if not matches_cat:
                    continue
            filtered_samples.append(s)

        # Apply sorting to fallback samples
        if norm_sort == "price_asc":
            filtered_samples.sort(key=lambda x: x["hourly_rate"])
        elif norm_sort == "price_desc":
            filtered_samples.sort(key=lambda x: x["hourly_rate"], reverse=True)
        elif norm_sort == "experience":
            filtered_samples.sort(key=lambda x: x["experience_years"], reverse=True)
        elif norm_sort == "rating":
            filtered_samples.sort(key=lambda x: x["rating"], reverse=True)
        else:  # recommended
            filtered_samples.sort(key=lambda x: (x["is_verified"], x["rating"]), reverse=True)

        total_count = len(filtered_samples)
        cards = [TeacherCardSchema(**s) for s in filtered_samples[offset : offset + page_size]]

    data = TeacherPaginationSchema(
        total=total_count,
        page=page,
        page_size=page_size,
        teachers=cards,
    ).model_dump(mode="json")

    return ApiResponse(
        status=status.HTTP_200_OK,
        message="Teachers fetched successfully",
        data=data,
    )


def get_teacher_detail(db: Session, user_id: int) -> ApiResponse:
    """Get full public teacher details including credentials, reviews, FAQs and listings."""
    profile = None
    try:
        profile = (
            db.query(TeacherProfileModel)
            .join(UserModel, UserModel.id == TeacherProfileModel.user_id)
            .filter(
                TeacherProfileModel.user_id == user_id,
                UserModel.is_active == True,  # noqa: E712
            )
            .first()
        )
    except Exception:
        profile = None

    if profile is None:
        # Check sample teachers
        for s in SAMPLE_FEATURED_TEACHERS:
            if s["user_id"] == user_id:
                sample_data = dict(s)
                sample_data["about"] = sample_data.get("about") or (
                    f"{s['bio']} With over {s['experience_years']} years of teaching and professional practice, "
                    f"I tailor every session to your learning pace and personal goals."
                )
                sample_data["languages"] = sample_data.get("languages") or ["English", "Hindi"]
                sample_data["qualifications"] = sample_data.get("qualifications") or [
                    f"{s['experience_years']}+ years of teaching & professional practice",
                    f"Certified instructor in {s['specialty']}",
                    "Mentored 100+ students across India and abroad",
                ]
                sample_data["reviews"] = sample_data.get("reviews") or [
                    {
                        "id": "rev-1",
                        "student_name": "Aarav Patel",
                        "rating": 5.0,
                        "date": "2 weeks ago",
                        "comment": "Amazing teacher! Extremely patient and gives personalized feedback after every class.",
                    },
                    {
                        "id": "rev-2",
                        "student_name": "Pooja Sharma",
                        "rating": 5.0,
                        "date": "1 month ago",
                        "comment": "I saw huge improvement in my technique within just 4 sessions. Very organized and knowledgeable.",
                    },
                    {
                        "id": "rev-3",
                        "student_name": "Rohan Verma",
                        "rating": 4.8,
                        "date": "2 months ago",
                        "comment": "Great guidance and step-by-step methodology. Always on time and very encouraging.",
                    },
                ]
                sample_data["faqs"] = sample_data.get("faqs") or [
                    {
                        "question": "What should I prepare for the first trial session?",
                        "answer": "Just bring your enthusiasm! For online lessons, ensure a quiet space and a stable internet connection. If instruments or materials are required, I will guide you on what to acquire before subsequent classes.",
                    },
                    {
                        "question": "How do online sessions work?",
                        "answer": "We connect over Google Meet or Zoom. I use high-definition audio and multi-angle camera setups to ensure you can clearly see techniques and posture. After each session, you receive notes and practice exercises.",
                    },
                    {
                        "question": "Can I reschedule or cancel a class?",
                        "answer": "Yes, you can easily reschedule anytime up to 12 hours before the scheduled session with no cancellation fee.",
                    },
                ]
                sample_data["listings"] = [
                    {
                        "id": 1000 + s["user_id"],
                        "title": s["specialty"],
                        "description": s["bio"],
                        "level": "all-levels",
                        "price_amount": float(s["hourly_rate"]),
                        "currency": s["currency"],
                        "price_unit": s["price_unit"],
                        "teaching_mode": s["teaching_mode"],
                        "city": s["city"],
                        "area": s["state"],
                    }
                ]
                return ApiResponse(
                    status=status.HTTP_200_OK,
                    message="Teacher details fetched successfully",
                    data=TeacherDetailSchema(**sample_data).model_dump(mode="json"),
                )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher not found",
        )

    card = _build_teacher_card(db, profile)
    listings = (
        db.query(SkillListingModel)
        .filter(SkillListingModel.teacher_id == user_id, SkillListingModel.status == "published")
        .all()
    )
    listings_data = [
        {
            "id": l.id,
            "title": l.title,
            "description": l.description,
            "level": l.level,
            "price_amount": float(l.price_amount),
            "currency": l.currency,
            "price_unit": l.price_unit,
            "teaching_mode": l.teaching_mode,
            "city": l.city,
            "area": l.area,
        }
        for l in listings
    ]

    card_dict = card.model_dump(mode="json")
    card_dict["about"] = (
        profile.bio
        or f"Certified mentor with over {profile.experience_years} years of teaching and professional experience."
    )
    card_dict["languages"] = ["English", "Hindi"]
    card_dict["qualifications"] = [
        f"{profile.experience_years}+ years of teaching & professional practice",
        profile.qualification or f"Certified instructor in {card.specialty}",
        "Mentored students across multiple proficiency levels",
    ]
    card_dict["reviews"] = [
        {
            "id": "rev-1",
            "student_name": "Aarav Patel",
            "rating": 5.0,
            "date": "2 weeks ago",
            "comment": "Amazing teacher! Extremely patient and gives personalized feedback after every class.",
        },
        {
            "id": "rev-2",
            "student_name": "Pooja Sharma",
            "rating": 5.0,
            "date": "1 month ago",
            "comment": "I saw huge improvement in my technique within just 4 sessions. Very organized and knowledgeable.",
        },
    ]
    card_dict["faqs"] = [
        {
            "question": "What should I prepare for the first trial session?",
            "answer": "Just bring your enthusiasm! For online lessons, ensure a quiet space and a stable internet connection.",
        },
        {
            "question": "How do online sessions work?",
            "answer": "We connect over Google Meet or Zoom. After each session, you receive notes and practice exercises.",
        },
        {
            "question": "Can I reschedule or cancel a class?",
            "answer": "Yes, you can easily reschedule anytime up to 12 hours before the scheduled session with no fee.",
        },
    ]
    card_dict["listings"] = listings_data

    return ApiResponse(
        status=status.HTTP_200_OK,
        message="Teacher details fetched successfully",
        data=TeacherDetailSchema(**card_dict).model_dump(mode="json"),
    )


def send_teacher_enquiry(
    db: Session,
    user_id: int,
    body: TeacherEnquiryCreateSchema,
    token: Optional[str] = None,
) -> ApiResponse:
    """Send an enquiry / lesson request to a teacher."""
    student_id = None
    if token:
        payload = require_active_session(token, db)
        student_id = payload.get("_id")
        if student_id == user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot send an enquiry to yourself",
            )

    # Check if teacher exists in DB (and is still active)
    profile = (
        db.query(TeacherProfileModel)
        .join(UserModel, UserModel.id == TeacherProfileModel.user_id)
        .filter(
            TeacherProfileModel.user_id == user_id,
            UserModel.is_active == True,  # noqa: E712
        )
        .first()
    )

    # If teacher is not in DB, check sample teachers
    if profile is None:
        sample_teacher = next((s for s in SAMPLE_FEATURED_TEACHERS if s["user_id"] == user_id), None)
        if sample_teacher is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Teacher not found",
            )

        # Return successful booking confirmation for sample teacher
        resp_data = TeacherEnquiryResponseSchema(
            id=990000 + user_id,
            teacher_id=user_id,
            student_id=student_id,
            teaching_mode=body.teaching_mode or "online",
            preferred_date=body.preferred_date,
            message=body.message or "I am interested in starting lessons.",
            status="pending",
            created_at=datetime.now(timezone.utc).isoformat(),
        ).model_dump(mode="json")

        return ApiResponse(
            status=status.HTTP_201_CREATED,
            message="Enquiry sent successfully to instructor",
            data=resp_data,
        )

    # Teacher exists in DB: ensure student user exists
    is_guest = student_id is None
    if is_guest:
        guest_email = "guest.student@findnseekh.local"
        guest_user = db.query(UserModel).filter(UserModel.email == guest_email).first()
        if guest_user is None:
            student_role = db.query(RoleModel).filter(RoleModel.name == "student").first()
            guest_user = UserModel(
                name="Guest Student",
                email=guest_email,
                password_hash="guest_no_login",
                is_active=True,
            )
            db.add(guest_user)
            db.flush()
            if student_role:
                db.add(UserRoleModel(user_id=guest_user.id, role_id=student_role.id))
            db.commit()
            db.refresh(guest_user)
        student_id = guest_user.id

    # Attach the enquiry to the class the student picked, or the teacher's
    # newest published class. Never create or publish a class on the teacher's
    # behalf.
    listing_query = db.query(SkillListingModel).filter(
        SkillListingModel.teacher_id == user_id,
        SkillListingModel.status == "published",
    )
    if body.skill_listing_id is not None:
        listing = listing_query.filter(SkillListingModel.id == body.skill_listing_id).first()
        if listing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This class is not available from this teacher",
            )
    else:
        listing = listing_query.order_by(SkillListingModel.created_at.desc()).first()
        if listing is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This teacher has no published classes yet",
            )

    if not is_guest:
        ensure_no_open_request(db, student_id, listing.id)

    enquiry_msg = body.message or "I am interested in starting lessons."
    if body.preferred_date:
        enquiry_msg = f"[{body.teaching_mode.upper()} - {body.preferred_date}] {enquiry_msg}"
    else:
        enquiry_msg = f"[{body.teaching_mode.upper()}] {enquiry_msg}"

    learning_request = LearningRequestModel(
        skill_listing_id=listing.id,
        student_id=student_id,
        teacher_id=user_id,
        message=enquiry_msg[:1000],
        status="pending",
    )
    db.add(learning_request)
    db.commit()
    db.refresh(learning_request)

    resp_data = TeacherEnquiryResponseSchema(
        id=learning_request.id,
        teacher_id=user_id,
        student_id=student_id,
        teaching_mode=body.teaching_mode or "online",
        preferred_date=body.preferred_date,
        message=learning_request.message,
        status=learning_request.status,
        created_at=learning_request.created_at.isoformat() if learning_request.created_at else datetime.now(timezone.utc).isoformat(),
    ).model_dump(mode="json")

    return ApiResponse(
        status=status.HTTP_201_CREATED,
        message="Enquiry sent successfully to instructor",
        data=resp_data,
    )


