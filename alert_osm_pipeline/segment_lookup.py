from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, Tuple

import geopandas as gpd
import osmnx as ox
from shapely.geometry import Point
from shapely.ops import linemerge, nearest_points, substring


def _norm_street(s: Optional[str]) -> Optional[str]:
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    s = s.replace("St.", "St").replace("Ave.", "Ave").replace("Blvd.", "Blvd")
    s = re.sub(r"\s+", " ", s)

    # light normalization (optional)
    s = s.replace("Third Ave", "3rd Ave").replace("Second Ave", "2nd Ave").replace("First Ave", "1st Ave")
    return s


def _pick_name(x):
    if isinstance(x, (list, tuple)):
        return x[0] if x else None
    return x


def build_streets_gdf(cache_gpkg: Optional[Path]):
    """
    Cache as Parquet instead of GPKG to avoid fiona/pyogrio/GDAL issues.
    Returns GeoDataFrame with columns: street_name, geometry (EPSG:4326)
    """
    # use .parquet cache path
    cache_parquet = None
    if cache_gpkg is not None:
        cache_parquet = Path(str(cache_gpkg)).with_suffix(".parquet")

    if cache_parquet is not None and cache_parquet.exists():
        return gpd.read_parquet(cache_parquet)

    G = ox.graph_from_place("Manhattan, New York City, New York, USA", network_type="drive")
    edges = ox.graph_to_gdfs(G, nodes=False, edges=True).reset_index(drop=True)

    edges = edges[edges["name"].notna()].copy()
    edges["street_name"] = edges["name"].apply(_pick_name).astype(str)
    edges["street_name"] = edges["street_name"].map(_norm_street)
    edges = edges[edges["street_name"].notna()].copy()

    edges = edges.set_geometry("geometry").to_crs(epsg=4326)
    streets = edges.dissolve(by="street_name", as_index=False)[["street_name", "geometry"]].copy()

    if cache_parquet is not None:
        cache_parquet.parent.mkdir(parents=True, exist_ok=True)
        streets.to_parquet(cache_parquet, index=False)

    return streets



def _as_point_on_line(intersection_geom, line_geom) -> Optional[Point]:
    """
    Convert an intersection geometry into a single point, robustly.
    If not point-like, snap via nearest_points.
    """
    if intersection_geom is None or intersection_geom.is_empty:
        return None
    gt = intersection_geom.geom_type
    if gt == "Point":
        return intersection_geom
    if gt in ("MultiPoint", "GeometryCollection"):
        pts = [g for g in getattr(intersection_geom, "geoms", []) if g.geom_type == "Point"]
        if pts:
            return pts[0]
    # fallback: snap intersection geom to nearest point on the line
    p_on_line, _ = nearest_points(line_geom, intersection_geom)
    return p_on_line


def _get_street_geom(streets: gpd.GeoDataFrame, name: Optional[str]):
    if not name:
        return None
    name = _norm_street(name)
    if not name:
        return None
    hit = streets.loc[streets["street_name"] == name]
    if hit.empty:
        return None
    return hit.iloc[0].geometry


def compute_alert_segment(
    streets: gpd.GeoDataFrame,
    primary_street: Optional[str],
    primary_from: Optional[str],
    primary_to: Optional[str],
) -> Tuple[Optional[object], Optional[Point], str]:
    """
    Returns (segment_geometry, representative_point, status)
    status:
      - "ok"
      - "missing_street"
      - "missing_from_or_to"
      - "no_intersection"
      - "substring_fail"
    """
    street_geom = _get_street_geom(streets, primary_street)
    if street_geom is None:
        return None, None, "missing_street"

    # Need both from/to to define a segment
    if not primary_from or not primary_to:
        return None, street_geom.representative_point(), "missing_from_or_to"

    from_geom = _get_street_geom(streets, primary_from)
    to_geom = _get_street_geom(streets, primary_to)
    if from_geom is None or to_geom is None:
        return None, street_geom.representative_point(), "missing_from_or_to"

    # Intersection points on the main street
    p1 = _as_point_on_line(street_geom.intersection(from_geom), street_geom)
    p2 = _as_point_on_line(street_geom.intersection(to_geom), street_geom)

    if p1 is None or p2 is None:
        return None, street_geom.representative_point(), "no_intersection"

    # Make a single line for linear referencing
    try:
        line = linemerge(street_geom)
        if line.geom_type == "MultiLineString":
            # choose the longest piece as a pragmatic fallback
            line = max(list(line.geoms), key=lambda g: g.length)

        d1 = line.project(p1)
        d2 = line.project(p2)
        if d1 == d2:
            return None, p1, "substring_fail"

        seg = substring(line, min(d1, d2), max(d1, d2))
        if seg is None or seg.is_empty:
            return None, street_geom.representative_point(), "substring_fail"

        rep = seg.representative_point()
        return seg, rep, "ok"

    except Exception:
        return None, street_geom.representative_point(), "substring_fail"


def attach_segments(df, out_dir: Path):
    """
    Add:
      - segment_wkt (optional; for CSV storage)
      - seg_lat, seg_lon (point for quick marker)
      - segment_status
    """
    cache_gpkg = Path(out_dir) / "manhattan_streets.gpkg"
    streets = build_streets_gdf(cache_gpkg)

    seg_wkt = []
    seg_lat = []
    seg_lon = []
    status = []

    for _, row in df.iterrows():
        seg, rep, st = compute_alert_segment(
            streets,
            row.get("primary_street"),
            row.get("primary_from"),
            row.get("primary_to"),
        )
        status.append(st)

        if seg is None:
            seg_wkt.append(None)
        else:
            seg_wkt.append(seg.wkt)

        if rep is None:
            seg_lat.append(None)
            seg_lon.append(None)
        else:
            seg_lat.append(rep.y)
            seg_lon.append(rep.x)

    out = df.copy()
    out["segment_wkt"] = seg_wkt
    out["seg_lat"] = seg_lat
    out["seg_lon"] = seg_lon
    out["segment_status"] = status
    return out
