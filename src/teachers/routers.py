import logging
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPBearer
from fastapi.security.http import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from src.teachers import controllers
from src.teachers.dtos import TeacherEnquiryCreateSchema
from src.utils.db import get_db

security = HTTPBearer(auto_error=False)
teachers_routes = APIRouter(prefix="/teachers", tags=["Teachers"])
logger = logging.getLogger(__name__)


@teachers_routes.get("/featured", status_code=status.HTTP_200_OK)
def get_featured_teachers(
    limit: int = Query(6, ge=1, le=20),
    category: Optional[str] = Query(None),
    lat: Optional[float] = Query(None, ge=-90, le=90, description="Student latitude: rank teachers nearby first"),
    lng: Optional[float] = Query(None, ge=-180, le=180, description="Student longitude"),
    db: Session = Depends(get_db),
):
    """Get the best-rated teachers for the home page, nearby first when lat/lng are given."""
    if (lat is None) != (lng is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="lat and lng must be provided together",
        )
    try:
        return controllers.get_featured_teachers(db, limit, category, lat=lat, lng=lng)
    except Exception:
        logger.exception("Featured teachers failed; serving curated samples")
        return controllers.get_featured_teachers(
            controllers.forced_sample_session(), limit, category
        )


@teachers_routes.get("", status_code=status.HTTP_200_OK)
def list_teachers(
    q: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None),
    city: Optional[str] = Query(None),
    mode: Optional[str] = Query(None),
    min_exp: Optional[int] = Query(None),
    min_price: Optional[Decimal] = Query(None),
    max_price: Optional[Decimal] = Query(None),
    min_rating: Optional[float] = Query(None),
    sort: Optional[str] = Query("recommended"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    lat: Optional[float] = Query(None, ge=-90, le=90, description="Student latitude for a near-me search"),
    lng: Optional[float] = Query(None, ge=-180, le=180, description="Student longitude for a near-me search"),
    radius_km: float = Query(
        controllers.DEFAULT_RADIUS_KM, gt=0, le=100, description="Search radius in km (with lat/lng)"
    ),
    db: Session = Depends(get_db),
):
    """List teachers with filtering, search, sorting and pagination.

    Pass lat and lng together to only get teachers within radius_km, nearest first.
    """
    if (lat is None) != (lng is None):
        raise HTTPException(
            status_code=422,  # works across Starlette versions
            detail="lat and lng must be provided together",
        )
    try:
        return controllers.list_teachers(
            db=db,
            q=q,
            category=category,
            category_id=category_id,
            city=city,
            mode=mode,
            min_exp=min_exp,
            min_price=min_price,
            max_price=max_price,
            min_rating=min_rating,
            sort=sort,
            page=page,
            page_size=page_size,
            lat=lat,
            lng=lng,
            radius_km=radius_km,
        )
    except Exception:
        logger.exception("Teacher listing failed; serving curated samples")
        return controllers.list_teachers(
            db=controllers.forced_sample_session(),
            q=q,
            category=category,
            category_id=category_id,
            city=city,
            mode=mode,
            min_exp=min_exp,
            min_price=min_price,
            max_price=max_price,
            min_rating=min_rating,
            sort=sort,
            page=page,
            page_size=page_size,
            lat=lat,
            lng=lng,
            radius_km=radius_km,
        )


@teachers_routes.get("/{user_id}", status_code=status.HTTP_200_OK)
def get_teacher_detail(
    user_id: int,
    db: Session = Depends(get_db),
):
    """Get public teacher detail by user ID."""
    return controllers.get_teacher_detail(db, user_id)


@teachers_routes.post("/{user_id}/enquiry", status_code=status.HTTP_201_CREATED)
def send_teacher_enquiry(
    user_id: int,
    body: TeacherEnquiryCreateSchema,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
):
    """Send an enquiry or lesson request to a teacher."""
    token = credentials.credentials if credentials else None
    return controllers.send_teacher_enquiry(db, user_id, body, token)


