#!/usr/bin/env bash
# Upload embed input as a private Kaggle dataset and run the bge-m3 GPU kernel.
# Usage (repo root): bash backend/kaggle/run_job.sh   (needs KAGGLE_API_TOKEN in .env)
set -euo pipefail
set -a; . ./.env; set +a
USER_NAME=$(kaggle config view | awk '/username/{print $NF}')
[ -n "$USER_NAME" ] || USER_NAME=$(kaggle kernels list --mine --csv | sed -n 2p | cut -d/ -f1)
DS=data/processed/embed
WORK=data/processed/kaggle_job
mkdir -p "$WORK"
cat > "$DS/dataset-metadata.json" <<JSON
{"title": "isnad-embed-input", "id": "$USER_NAME/isnad-embed-input", "licenses": [{"name": "other"}]}
JSON
if kaggle datasets status "$USER_NAME/isnad-embed-input" >/dev/null 2>&1; then
  (cd "$DS" && kaggle datasets version -p .  -m "refresh" -q)
else
  (cd "$DS" && kaggle datasets create -p . -q)
fi
cp backend/kaggle/embed_bge_m3.py "$WORK/"
cat > "$WORK/kernel-metadata.json" <<JSON
{"id": "$USER_NAME/isnad-bge-m3-embed", "title": "isnad-bge-m3-embed", "code_file": "embed_bge_m3.py",
 "language": "python", "kernel_type": "script", "is_private": true, "enable_gpu": true,
 "enable_internet": true, "machine_shape": "NvidiaTeslaT4",
 "dataset_sources": ["$USER_NAME/isnad-embed-input"]}
JSON
(cd "$WORK" && kaggle kernels push -p .)
echo "pushed $USER_NAME/isnad-bge-m3-embed"
