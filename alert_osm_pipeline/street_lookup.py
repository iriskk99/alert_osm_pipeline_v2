from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import geopandas as gpd
import osmnx as ox
from shapely.geometry import Point


def _norm_street(s: Optional[str]) -> Optional[str]:
    """Normalize street names to improve matching."""
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None

    # common normalization
    s = s.replace("St.", "St").replace("Ave.", "Ave").replace("Blvd.", "Blvd")
    s = re.sub(r"\s+", " ", s)

    # unify ordinal/avenue variants a bit (optional; keep conservative)
    s = s.replace("Third Ave", "3rd Ave").replace("Second Ave", "2nd Ave").replace("First Ave", "1st Ave")

    return s


def build_manhattan_street_centroids(cache_gpkg: Path | None = None) -> gpd.GeoDataFrame:
    """
    Build a lookup table: street_name -> geometry (dissolved) + representative point.
    If cache_gpkg is provided and exists, load it to avoid re-downloading OSM.
    """
    if cache_gpkg is not None and cache_gpkg.exists():
        gdf = gpd.read_file(cache_gpkg)
        return gdf

    # Download Manhattan drivable street network
    G = ox.graph_from_place("Manhattan, New York City, New York, USA", network_type="drive")
    edges = ox.graph_to_gdfs(G, nodes=False, edges=True).reset_index(drop=True)

    # Keep only named streets
    edges = edges[edges["name"].notna()].copy()

    # OSM name can be list-like; keep first if so
    def _pick_name(x):
        if isinstance(x, (list, tuple)):
            return x[0] if x else None
        return x

    edges["street_name"] = edges["name"].apply(_pick_name).astype(str)
    edges["street_name"] = edges["street_name"].map(_norm_street)

    edges = edges[edges["street_name"].notna()].copy()
    edges = edges.set_geometry("geometry")
    edges = edges.to_crs(epsg=4326)

    # dissolve segments by street name
    streets = edges.dissolve(by="street_name", as_index=False)[["street_name", "geometry"]].copy()

    # representative point is guaranteed to lie on geometry
    streets["rep_point"] = streets.geometry.representative_point()
    streets["lon"] = streets["rep_point"].x
    streets["lat"] = streets["rep_point"].y
    streets = streets.drop(columns=["rep_point"])

    if cache_gpkg is not None:
        cache_gpkg.parent.mkdir(parents=True, exist_ok=True)
        streets.to_file(cache_gpkg, driver="GPKG")

    return streets


def attach_latlon_by_street(df, street_col="primary_street", cache_gpkg: Path | None = None):
    """Attach alert_lat/alert_lon by matching primary_street to OSM street_name."""
    streets = build_manhattan_street_centroids(cache_gpkg=cache_gpkg)

    df2 = df.copy()
    df2["_street_norm"] = df2[street_col].map(_norm_street)

    # left join
    joined = df2.merge(
        streets[["street_name", "lat", "lon"]],
        left_on="_street_norm",
        right_on="street_name",
        how="left",
    )
    joined = joined.rename(columns={"lat": "alert_lat", "lon": "alert_lon"}).drop(columns=["street_name"])
    return joined
