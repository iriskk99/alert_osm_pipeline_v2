from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class PipelineConfig:
    # ===== required (no default) =====
    # Inputs
    alerts_csv: Path

    # Outputs
    out_csv: Path

    # Optional: save intermediate artifacts
    out_dir: Path

    # ===== optional (with default) =====
    # Optional: interactive HTML map output (Folium)
    # If None, the pipeline will write to out_dir / "alerts_map.html".
    out_map_html: Optional[Path] = None

    # OpenAI
    use_gpt: bool = False
    openai_model: str = "gpt-4.1-mini"
    openai_api_key_env: str = "OPENAI_API_KEY"

    # Geocoding
    geocoder_user_agent: str = "mta-alert-geocoder"
    geocode_min_delay_s: float = 1.0

    # Performance / safety
    max_rows: Optional[int] = None
    gpt_batch_size: int = 20
    gpt_sleep_s: float = 0.0  # if you want a pause between batches
