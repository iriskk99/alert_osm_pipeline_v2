from __future__ import annotations
from pathlib import Path
import pandas as pd

def load_alerts_only_from_csv(csv_path: str | Path) -> pd.DataFrame:
    """Load Manhattan alerts from a CSV.

    Expected columns:
      - entity_id (will be renamed to alert_id)
      - header_text / description_text (or 'text' as fallback)
      - collection_time (string datetime) optional
      - active_period_start, active_period_end (epoch seconds) optional

    Output:
      DataFrame with at least ['alert_id', 'notes'] plus any existing columns.
    """
    csv_path = Path(csv_path)
    df = pd.read_csv(csv_path)

    if "entity_id" not in df.columns and "alert_id" not in df.columns:
        raise ValueError("Input CSV must contain 'entity_id' (preferred) or 'alert_id'.")

    if "alert_id" not in df.columns and "entity_id" in df.columns:
        df = df.rename(columns={"entity_id": "alert_id"})

    # choose notes
    if "notes" in df.columns:
        notes = df["notes"].fillna("")
    elif "description_text" in df.columns and df["description_text"].notna().any():
        notes = df["description_text"].fillna("")
    elif "header_text" in df.columns and df["header_text"].notna().any():
        notes = df["header_text"].fillna("")
    elif "text" in df.columns:
        notes = df["text"].fillna("")
    else:
        # create empty notes column
        notes = pd.Series([""] * len(df))

    df = df.copy()
    df["notes"] = notes.astype(str)

    return df


def coerce_time_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce common time columns to tz-aware UTC datetimes.

    - collection_time: parsed as datetime
    - active_period_start / active_period_end: parsed as epoch seconds
    """
    out = df.copy()

    if "collection_time" in out.columns:
        out["collection_time"] = pd.to_datetime(out["collection_time"], utc=True, errors="coerce")

    for c in ["active_period_start", "active_period_end"]:
        if c in out.columns:
            # Some datasets store these as seconds; others already ISO strings.
            # Try epoch seconds first; fall back to generic parsing.
            s = out[c]
            coerced = pd.to_datetime(s, unit="s", utc=True, errors="coerce")
            if coerced.isna().all():
                coerced = pd.to_datetime(s, utc=True, errors="coerce")
            out[c] = coerced

    return out
