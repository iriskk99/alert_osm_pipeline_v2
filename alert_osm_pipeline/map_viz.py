from __future__ import annotations

import math
from typing import Optional, Dict, Tuple, List

import pandas as pd


def build_interactive_map(
    df: pd.DataFrame,
    out_html: str,
    # columns
    time_start_col: str = "active_period_start",
    time_end_col: str = "active_period_end",
    # geopy settings
    geocoder_user_agent: str = "mta-alert-viz",
    geocode_min_delay_s: float = 1.0,
    # time window (optional)
    start_lower_utc: Optional[str] = None,  # e.g. "2025-06-06"
    start_upper_utc: Optional[str] = None,  # e.g. "2025-06-30 23:59:59"
    # animation granularity
    freq: str = "1H",
    # buffers
    buffer_m: int = 500,
) -> str:
    """
    Notebook-method map:
    1) time coercion + optional filter window
    2) split: intersections vs corridors (using primary_street/from/to)
    3) geocode:
       - intersections: "street & from"
       - corridors: endpoints "street & from", "street & to"
    4) build features: point + buffer, line + midpoint buffer
    5) TimestampedGeoJson time slider

    Key: expand [start,end] into frames so slider actually animates.
    """
    import folium
    from folium.plugins import TimestampedGeoJson
    from geopy.geocoders import Nominatim
    from geopy.extra.rate_limiter import RateLimiter
    from geopy.distance import distance as geopy_distance

    d = df.copy()

    # ---- time columns -> UTC datetimes
    d[time_start_col] = pd.to_datetime(d[time_start_col], utc=True, errors="coerce")
    d[time_end_col] = pd.to_datetime(d[time_end_col], utc=True, errors="coerce")

    d = d[d[time_start_col].notna()].copy()

    # ---- optional time filter (like your notebook)
    if start_lower_utc is not None and start_upper_utc is not None:
        start_lower = pd.Timestamp(start_lower_utc, tz="UTC")
        start_upper = pd.Timestamp(start_upper_utc, tz="UTC")
        d = d[(d[time_start_col] >= start_lower) & (d[time_start_col] <= start_upper)].copy()

    # ==========================
    # 1) split intersections/corridors
    # ==========================
    street = d.get("primary_street")
    from_st = d.get("primary_from")
    to_st = d.get("primary_to")

    mask_intersection = (
        street.notna()
        & from_st.notna()
        & (to_st.isna() | (to_st == from_st))
    )
    mask_corridor = (
        street.notna()
        & from_st.notna()
        & to_st.notna()
        & (to_st != from_st)
    )

    df_inter = d[mask_intersection].copy()
    df_corr = d[mask_corridor].copy()

    # ==========================
    # 2) geocoding with cache
    # ==========================
    geocoder = Nominatim(user_agent=geocoder_user_agent)
    geocode_rl = RateLimiter(geocoder.geocode, min_delay_seconds=geocode_min_delay_s)
    GEO_CACHE: Dict[str, Tuple[Optional[float], Optional[float]]] = {}

    def geocode_str(q: str) -> Tuple[Optional[float], Optional[float]]:
        if not q or (isinstance(q, float) and math.isnan(q)):
            return (None, None)
        if q in GEO_CACHE:
            return GEO_CACHE[q]
        try:
            r = geocode_rl(q, exactly_one=True, timeout=10)
            if r:
                GEO_CACHE[q] = (r.latitude, r.longitude)
                return GEO_CACHE[q]
        except Exception:
            pass
        GEO_CACHE[q] = (None, None)
        return GEO_CACHE[q]

    def make_intersection_query(row) -> Optional[str]:
        s = row.get("primary_street")
        c = row.get("primary_from")
        if pd.isna(s) or pd.isna(c):
            return None
        return f"{s} & {c}, Manhattan, New York, NY"

    def make_from_query(row) -> Optional[str]:
        s = row.get("primary_street")
        f = row.get("primary_from")
        if pd.isna(s) or pd.isna(f):
            return None
        return f"{s} & {f}, Manhattan, New York, NY"

    def make_to_query(row) -> Optional[str]:
        s = row.get("primary_street")
        t = row.get("primary_to")
        if pd.isna(s) or pd.isna(t):
            return None
        return f"{s} & {t}, Manhattan, New York, NY"

    # intersections
    df_inter["geo_query"] = df_inter.apply(make_intersection_query, axis=1)
    uniq_q_inter = df_inter["geo_query"].dropna().unique().tolist()
    for q in uniq_q_inter:
        geocode_str(q)
    df_inter["lat"] = df_inter["geo_query"].map(lambda q: GEO_CACHE.get(q, (None, None))[0] if q else None)
    df_inter["lon"] = df_inter["geo_query"].map(lambda q: GEO_CACHE.get(q, (None, None))[1] if q else None)
    df_inter = df_inter[df_inter["lat"].notna() & df_inter["lon"].notna()].copy()

    # corridors endpoints
    df_corr["from_query"] = df_corr.apply(make_from_query, axis=1)
    df_corr["to_query"] = df_corr.apply(make_to_query, axis=1)
    uniq_q_corr = pd.concat([df_corr["from_query"].dropna(), df_corr["to_query"].dropna()]).unique().tolist()
    for q in uniq_q_corr:
        geocode_str(q)
    df_corr["from_lat"] = df_corr["from_query"].map(lambda q: GEO_CACHE.get(q, (None, None))[0] if q else None)
    df_corr["from_lon"] = df_corr["from_query"].map(lambda q: GEO_CACHE.get(q, (None, None))[1] if q else None)
    df_corr["to_lat"] = df_corr["to_query"].map(lambda q: GEO_CACHE.get(q, (None, None))[0] if q else None)
    df_corr["to_lon"] = df_corr["to_query"].map(lambda q: GEO_CACHE.get(q, (None, None))[1] if q else None)
    df_corr = df_corr[df_corr["from_lat"].notna() & df_corr["to_lat"].notna()].copy()

    # ==========================
    # 3) helpers: time, color, buffer
    # ==========================
    def to_iso_nyc(dt):
        if pd.isna(dt):
            return None
        return dt.tz_convert("America/New_York").strftime("%Y-%m-%dT%H:%M:%S")

    def expand_times(start_dt, end_dt, freq=freq) -> Optional[List[str]]:
        if pd.isna(start_dt):
            return None
        if pd.isna(end_dt) or end_dt <= start_dt:
            one = to_iso_nyc(start_dt)
            return [one] if one else None
        rng = pd.date_range(start_dt, end_dt, freq=freq)
        out = [to_iso_nyc(t) for t in rng]
        out = [x for x in out if x]
        return out if out else None

    CLASS_COLORS = {
        "detour": "red",
        "planned_work": "orange",
        "stop_bypassed": "purple",
        "delay": "blue",
        "other": "green",
    }
    DEFAULT_COLOR = "black"

    def get_color(row):
        return CLASS_COLORS.get(row.get("alert_classification", ""), DEFAULT_COLOR)

    def make_circle_polygon(lat, lon, radius_m=buffer_m, n_points=36):
        coords = []
        center = (lat, lon)
        step = max(1, int(360 / n_points))
        for bearing in range(0, 360, step):
            p = geopy_distance(meters=radius_m).destination(center, bearing)
            coords.append([p.longitude, p.latitude])
        if coords:
            coords.append(coords[0])
        return coords

    # ==========================
    # 4) build features
    # ==========================
    features = []

    # intersections -> point + buffer
    for _, row in df_inter.iterrows():
        times = expand_times(row[time_start_col], row[time_end_col])
        if not times:
            continue
        lat, lon = float(row["lat"]), float(row["lon"])
        color = get_color(row)
        popup_html = (
            f"<b>{row.get('alert_id','')}</b><br>"
            f"<b>{row.get('alert_classification','')}</b><br>"
            f"{row.get('primary_street','')} & {row.get('primary_from','')}<br>"
            f"{row[time_start_col]} → {row[time_end_col]}"
        )

        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {
                "times": times,
                "popup": popup_html,
                "style": {"color": color, "weight": 2},
                "icon": "circle",
                "iconstyle": {
                    "fillColor": color,
                    "fillOpacity": 0.9,
                    "stroke": True,
                    "color": color,
                    "radius": 6,
                },
            },
        })

        circle_coords = make_circle_polygon(lat, lon)
        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [circle_coords]},
            "properties": {
                "times": times,
                "popup": popup_html,
                "style": {"color": color, "weight": 1, "opacity": 0.7, "fillColor": color, "fillOpacity": 0.15},
            },
        })

    # corridors -> straight line between endpoints + midpoint buffer
    for _, row in df_corr.iterrows():
        times = expand_times(row[time_start_col], row[time_end_col])
        if not times:
            continue

        from_lat, from_lon = float(row["from_lat"]), float(row["from_lon"])
        to_lat, to_lon = float(row["to_lat"]), float(row["to_lon"])
        color = get_color(row)

        popup_html = (
            f"<b>{row.get('alert_id','')}</b><br>"
            f"<b>{row.get('alert_classification','')}</b><br>"
            f"{row.get('primary_street','')}<br>"
            f"{row.get('primary_from','')} → {row.get('primary_to','')}<br>"
            f"{row[time_start_col]} → {row[time_end_col]}"
        )

        features.append({
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[from_lon, from_lat], [to_lon, to_lat]],
            },
            "properties": {
                "times": times,
                "popup": popup_html,
                "style": {"color": color, "weight": 5, "opacity": 0.9},
            },
        })

        mid_lat = (from_lat + to_lat) / 2
        mid_lon = (from_lon + to_lon) / 2
        circle_coords = make_circle_polygon(mid_lat, mid_lon)
        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [circle_coords]},
            "properties": {
                "times": times,
                "popup": popup_html,
                "style": {"color": color, "weight": 1, "opacity": 0.5, "fillColor": color, "fillOpacity": 0.15},
            },
        })

    # ==========================
    # 5) render
    # ==========================
    m = folium.Map(location=[40.78, -73.96], zoom_start=12, tiles="OpenStreetMap")

    geojson_data = {"type": "FeatureCollection", "features": features}

    TimestampedGeoJson(
        data=geojson_data,
        transition_time=200,
        loop=False,
        auto_play=False,
        add_last_point=False,
        period="PT1H",
        date_options="YYYY-MM-DD HH:mm",
        time_slider_drag_update=True,
    ).add_to(m)

    m.save(out_html)
    return out_html
