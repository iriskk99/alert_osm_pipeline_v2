from __future__ import annotations
from typing import Tuple, Optional
import osmnx as ox
import geopandas as gpd
from shapely.geometry import Point
import pandas as pd

def build_manhattan_edges(place: str = "Manhattan, New York, USA", network_type: str = "drive"):
    G = ox.graph_from_place(place, network_type=network_type)
    G_proj = ox.project_graph(G)
    edges = ox.graph_to_gdfs(G_proj, nodes=False, edges=True).copy()
    edges["edge_id"] = edges.index  # (u,v,key)
    return G_proj, edges

def edgeid_to_str(edge_tuple) -> Optional[str]:
    try:
        u, v, k = edge_tuple
        return f"({u},{v},{k})"
    except Exception:
        return None

def nearest_edge_join(
    alerts_df: pd.DataFrame,
    edges: gpd.GeoDataFrame,
    lon_col: str = "alert_lon",
    lat_col: str = "alert_lat",
) -> pd.DataFrame:
    df = alerts_df.copy()
    # build points
    gdf_alerts = gpd.GeoDataFrame(
        df,
        geometry=[Point(xy) if (xy[0] is not None and xy[1] is not None) else None
                  for xy in zip(df[lon_col], df[lat_col])],
        crs="EPSG:4326",
    )
    # project to edges CRS
    gdf_alerts_proj = gdf_alerts.to_crs(edges.crs)

    # spatial join nearest
    joined = gpd.sjoin_nearest(
        gdf_alerts_proj,
        edges,
        how="left",
        distance_col="dist_to_edge",
    )

    # keep edge cols
    keep_edge_cols = ["edge_id", "u", "v", "key", "name", "highway", "length"]
    for c in keep_edge_cols:
        if c not in joined.columns:
            joined[c] = None

    joined["nearest_edge_id"] = joined["edge_id"].map(edgeid_to_str)
    joined["nearest_edge_name"] = joined["name"]
    # drop geometry to return a plain DataFrame
    out = pd.DataFrame(joined.drop(columns=[col for col in ["geometry"] if col in joined.columns]))
    return out
