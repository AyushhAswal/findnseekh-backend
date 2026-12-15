from typing import Optional
from sqlalchemy.orm import Session
from fastapi import status

from src.locations.dtos import LocationSuggestionSchema
from src.profile.models import TeacherProfileModel
from src.skills.models import SkillListingModel
from src.utils.responses import ApiResponse

MAJOR_INDIAN_LOCATIONS = [
    {"city": "Delhi", "state": "NCT of Delhi", "display": "Delhi, NCT of Delhi"},
    {"city": "Bengaluru", "state": "Karnataka", "display": "Bengaluru, Karnataka"},
    {"city": "Mumbai", "state": "Maharashtra", "display": "Mumbai, Maharashtra"},
    {"city": "Pune", "state": "Maharashtra", "display": "Pune, Maharashtra"},
    {"city": "Dehradun", "state": "Uttarakhand", "display": "Dehradun, Uttarakhand"},
    {"city": "Noida", "state": "Uttar Pradesh", "display": "Noida, Uttar Pradesh"},
    {"city": "Gurugram", "state": "Haryana", "display": "Gurugram, Haryana"},
    {"city": "Lucknow", "state": "Uttar Pradesh", "display": "Lucknow, Uttar Pradesh"},
    {"city": "Hyderabad", "state": "Telangana", "display": "Hyderabad, Telangana"},
    {"city": "Chennai", "state": "Tamil Nadu", "display": "Chennai, Tamil Nadu"},
    {"city": "Kolkata", "state": "West Bengal", "display": "Kolkata, West Bengal"},
    {"city": "Jaipur", "state": "Rajasthan", "display": "Jaipur, Rajasthan"},
    {"city": "Chandigarh", "state": "Punjab & Haryana", "display": "Chandigarh"},
    {"city": "Ahmedabad", "state": "Gujarat", "display": "Ahmedabad, Gujarat"},
]


def get_location_suggestions(
    db: Session,
    query: Optional[str] = None,
    limit: int = 10,
) -> ApiResponse:
    """Get autocomplete suggestions for cities and states where teachers teach."""
    q_str = query.strip().lower() if query else ""

    # Gather cities from teacher profiles and published listings, counting
    # distinct teachers per city (case-insensitive, whitespace-trimmed).
    profile_rows = (
        db.query(TeacherProfileModel.user_id, TeacherProfileModel.city, TeacherProfileModel.state)
        .filter(TeacherProfileModel.city.isnot(None))
        .all()
    )
    listing_rows = (
        db.query(SkillListingModel.teacher_id, SkillListingModel.city)
        .filter(
            SkillListingModel.city.isnot(None),
            SkillListingModel.status == "published",
        )
        .all()
    )

    city_info: dict[str, dict] = {}
    for teacher_id, city, state in profile_rows:
        c_clean = (city or "").strip()
        if not c_clean:
            continue
        entry = city_info.setdefault(
            c_clean.lower(), {"city": c_clean, "state": None, "teachers": set()}
        )
        if not entry["state"] and state and state.strip():
            entry["state"] = state.strip()
        entry["teachers"].add(teacher_id)
    for teacher_id, city in listing_rows:
        c_clean = (city or "").strip()
        if not c_clean:
            continue
        entry = city_info.setdefault(
            c_clean.lower(), {"city": c_clean, "state": None, "teachers": set()}
        )
        entry["teachers"].add(teacher_id)

    results = []
    seen = set()

    for key, entry in sorted(city_info.items(), key=lambda kv: -len(kv[1]["teachers"])):
        c_clean = entry["city"]
        s_clean = entry["state"]
        if q_str and (q_str not in c_clean.lower() and (not s_clean or q_str not in s_clean.lower())):
            continue
        seen.add(key)
        results.append(
            LocationSuggestionSchema(
                city=c_clean,
                state=s_clean,
                display=f"{c_clean}, {s_clean}" if s_clean else c_clean,
                teacher_count=len(entry["teachers"]),
            ).model_dump(mode="json")
        )

    # Supplement with major locations
    for loc in MAJOR_INDIAN_LOCATIONS:
        if len(results) >= limit:
            break
        key = loc["city"].lower()
        if key not in seen:
            if not q_str or (q_str in loc["city"].lower() or (loc["state"] and q_str in loc["state"].lower())):
                seen.add(key)
                results.append(
                    LocationSuggestionSchema(
                        city=loc["city"],
                        state=loc.get("state"),
                        display=loc["display"],
                        teacher_count=0,
                    ).model_dump(mode="json")
                )

    return ApiResponse(
        status=status.HTTP_200_OK,
        message="Location suggestions fetched successfully",
        data=results[:limit],
    )

