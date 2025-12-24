#!/usr/bin/env bash
set -e

# ==========================
# CONFIG
# ==========================
ALERTS_CSV="/Users/ke/Desktop/alerts_manhattan_all.csv"
OUT_DIR="./outputs"
OUT_CSV="$OUT_DIR/alerts_enhanced.csv"
OUT_MAP="$OUT_DIR/alerts_map.html"

MAX_ROWS=30        # 调试阶段建议 20~50；正式可删掉
USE_GPT="--use_gpt"

# ==========================
# RUN
# ==========================
echo "Running alert OSM pipeline..."
echo "Input:  $ALERTS_CSV"
echo "Output: $OUT_CSV"
echo "Map:    $OUT_MAP"
echo "----------------------------------"

python -m alert_osm_pipeline.main \
  --alerts_csv "$ALERTS_CSV" \
  --out_csv "$OUT_CSV" \
  --out_dir "$OUT_DIR" \
  --out_map_html "$OUT_MAP" \
  $USE_GPT \
  --max_rows $MAX_ROWS

echo "----------------------------------"
echo "Done."
echo "Opening map..."
open "$OUT_MAP"
