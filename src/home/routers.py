from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from src.home import controllers
from src.utils.db import get_db

home_routes = APIRouter(prefix="/home", tags=["Home"])


@home_routes.get("/overview", status_code=status.HTTP_200_OK)
def get_home_overview(
    lat: Optional[float] = Query(
        None, ge=-90, le=90, description="Student latitude: recommend best-rated teachers nearby"
    ),
    lng: Optional[float] = Query(None, ge=-180, le=180, description="Student longitude"),
    db: Session = Depends(get_db),
):
    """Fetch complete aggregated home page data with ETag support.

    With lat and lng, featured teachers are the best-rated teachers closest to the student.
    """
    if (lat is None) != (lng is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="lat and lng must be provided together",
        )
    return controllers.get_home_overview(db, lat=lat, lng=lng)
