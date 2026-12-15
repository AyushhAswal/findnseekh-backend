"""Distance helpers for location-based search."""
import math

EARTH_RADIUS_KM = 6371.0088
KM_PER_DEGREE_LAT = 111.32


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two points, in kilometres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def bounding_box(lat: float, lng: float, radius_km: float) -> tuple[float, float, float, float]:
    """A lat/lng box that contains every point within radius_km of (lat, lng).

    Used as a cheap SQL pre-filter; the exact distance check happens afterwards.
    Returns (min_lat, max_lat, min_lng, max_lng).
    """
    d_lat = radius_km / KM_PER_DEGREE_LAT
    cos_lat = max(math.cos(math.radians(lat)), 0.01)
    d_lng = min(radius_km / (KM_PER_DEGREE_LAT * cos_lat), 180.0)
    return lat - d_lat, lat + d_lat, lng - d_lng, lng + d_lng
