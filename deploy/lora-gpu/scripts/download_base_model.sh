#!/usr/bin/env bash
# 预下载 Qwen 基座模型到 report_extractor/models/base_model
# 在宿主机执行（需 pip install huggingface_hub），或于已构建的 GPU 容器内执行。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${SCRIPT_DIR}/../../../models/base_model"
MODEL_ID="${1:-Qwen/Qwen2.5-3B-Instruct}"

mkdir -p "$TARGET"
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

echo "==> 下载 $MODEL_ID -> $TARGET"
python - <<'PY' "$MODEL_ID" "$TARGET"
import os
import sys
from huggingface_hub import snapshot_download

model_id = sys.argv[1]
target = sys.argv[2]
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
path = snapshot_download(
    repo_id=model_id,
    local_dir=target,
    local_dir_use_symlinks=False,
)
print("saved:", path)
PY

test -f "$TARGET/config.json" && echo "OK: config.json 存在" || echo "WARN: 请检查下载是否完整"
