from __future__ import annotations

from pathlib import Path
import pandas as pd

from .config import PipelineConfig
from .io_utils import load_alerts_only_from_csv, coerce_time_columns
from .text_features import (
    extract_routes_regex,
    classify_notes,
    regex_tokenize,
    extract_streets_regex,
)
from .gpt_extract import build_openai_client, gpt_extract_corridor_batch
from .map_viz import build_interactive_map


def run_pipeline(cfg: PipelineConfig) -> pd.DataFrame:
    cfg.out_dir.mkdir(parents=True, exist_ok=True)

    # Map output path
    out_map_html = cfg.out_map_html or (cfg.out_dir / "alerts_map.html")

    # ======================================
    # 1) Load
    # ======================================
    alerts = load_alerts_only_from_csv(cfg.alerts_csv)
    if cfg.max_rows:
        alerts = alerts.head(cfg.max_rows).copy()

    alerts = coerce_time_columns(alerts)

    # ======================================
    # 2) Basic text features
    # ======================================
    alerts["routes_extracted"] = alerts["notes"].apply(extract_routes_regex)
    alerts["alert_classification"] = alerts["notes"].apply(classify_notes)
    alerts["tokens"] = alerts["notes"].apply(regex_tokenize)
    alerts["streets_extracted"] = alerts["notes"].apply(extract_streets_regex)

    # simple heuristic (kept for compatibility / debugging)
    def _location_heuristic(streets: list[str]) -> str | None:
        if not streets:
            return None
        return streets[0]

    alerts["alert_location"] = alerts["streets_extracted"].apply(_location_heuristic)

    # ======================================
    # 3) GPT corridor extraction (optional)
    # ======================================
    if cfg.use_gpt:
        client = build_openai_client(cfg.openai_api_key_env)
        uniq_notes = alerts["notes"].dropna().unique().tolist()
        note2corridor = {}

        for i in range(0, len(uniq_notes), cfg.gpt_batch_size):
            batch = uniq_notes[i : i + cfg.gpt_batch_size]
            infos = gpt_extract_corridor_batch(client, batch, cfg.openai_model)
            for n, info in zip(batch, infos):
                note2corridor[n] = info

        def _extract_primary(note: str):
            info = note2corridor.get(note, {}) or {}
            primary = info.get("primary") or {}
            return pd.Series(
                {
                    "primary_street": primary.get("street"),
                    "primary_from": primary.get("from"),
                    "primary_to": primary.get("to"),
                }
            )

        alerts[["primary_street", "primary_from", "primary_to"]] = (
            alerts["notes"].apply(_extract_primary)
        )
    else:
        for c in ["primary_street", "primary_from", "primary_to"]:
            if c not in alerts.columns:
                alerts[c] = None

    # ======================================
    # 4) Final CSV (semantic only)
    # ======================================
    alerts["timestamp"] = pd.Timestamp.utcnow().isoformat()

    out_cols = [
        "alert_id",
        "collection_time",
        "active_period_start",
        "active_period_end",
        "agency_id",
        "route_id",
        "header_text",
        "description_text",
        "language",
        "notes",
        "routes_extracted",
        "alert_classification",
        "tokens",
        "streets_extracted",
        "alert_location",
        "primary_street",
        "primary_from",
        "primary_to",
        "timestamp",
    ]

    for c in out_cols:
        if c not in alerts.columns:
            alerts[c] = None

    final = alerts[out_cols].copy()
    final.to_csv(cfg.out_csv, index=False)

    # ======================================
    # 5) Build interactive map (NOTEBOOK METHOD)
    # ======================================
    build_interactive_map(
        df=alerts,
        out_html=str(out_map_html),
    )

    return final
