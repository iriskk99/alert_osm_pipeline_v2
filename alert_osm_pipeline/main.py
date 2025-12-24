from __future__ import annotations
import argparse
from pathlib import Path

from .config import PipelineConfig
from .pipeline import run_pipeline

def parse_args():
    p = argparse.ArgumentParser(description="Alerts → (optional GPT corridor) → Geocode → CSV + interactive map")
    p.add_argument("--alerts_csv", required=True, type=Path, help="Path to alerts CSV (entity_id + text columns).")
    p.add_argument("--out_csv", required=True, type=Path, help="Path to output CSV.")
    p.add_argument("--out_dir", required=False, type=Path, default=Path("./outputs"), help="Directory for outputs.")
    p.add_argument("--out_map_html", required=False, type=Path, default=None, help="Path to output HTML map. Defaults to out_dir/alerts_map.html")
    p.add_argument("--use_gpt", action="store_true", help="Enable OpenAI corridor extraction.")
    p.add_argument("--model", default="gpt-4.1-mini", help="OpenAI model name.")
    p.add_argument("--max_rows", type=int, default=None, help="Process only first N rows.")
    return p.parse_args()

def main():
    args = parse_args()
    cfg = PipelineConfig(
        alerts_csv=args.alerts_csv,
        out_csv=args.out_csv,
        out_map_html=args.out_map_html,
        out_dir=args.out_dir,
        use_gpt=args.use_gpt,
        openai_model=args.model,
        max_rows=args.max_rows,
    )
    run_pipeline(cfg)

if __name__ == "__main__":
    main()
