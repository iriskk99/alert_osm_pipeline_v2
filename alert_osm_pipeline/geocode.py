from __future__ import annotations
from typing import Dict, Tuple, Optional

from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter

def make_geocoder(user_agent: str, min_delay_seconds: float = 1.0):
    geocoder = Nominatim(user_agent=user_agent)
    geocode_rl = RateLimiter(geocoder.geocode, min_delay_seconds=min_delay_seconds)
    return geocode_rl

def geocode_in_manhattan(
    geocode_rl,
    query: str,
    cache: Dict[str, Tuple[Optional[float], Optional[float]]],
) -> Tuple[Optional[float], Optional[float]]:
    if not query:
        return (None, None)
    if query in cache:
        return cache[query]

    full_q = f"{query}, Manhattan, New York, NY"
    try:
        r = geocode_rl(full_q, addressdetails=False, exactly_one=True, timeout=10)
        if r and r.latitude is not None and r.longitude is not None:
            out = (float(r.longitude), float(r.latitude))
            cache[query] = out
            return out
    except Exception:
        pass

    cache[query] = (None, None)
    return (None, None)

def build_geocode_query(row: dict) -> str | None:
    street = (row.get("primary_street") or "").strip()
    from_st = (row.get("primary_from") or "").strip()
    to_st = (row.get("primary_to") or "").strip()
    if street and from_st and to_st:
        return f"{street} between {from_st} and {to_st}"
    if street and from_st:
        return f"{street} at {from_st}"
    loc = (row.get("alert_location") or "").strip()
    return loc or None
