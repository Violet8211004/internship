#!/usr/bin/env bash
# 方式 B：本地构建 GPU 完整版镜像并打包离线部署包（Linux / macOS / Git Bash）
#
# 用法：
#   cd report_extractor/deploy/offline
#   chmod +x pack-lora-gpu.sh
#   ./pack-lora-gpu.sh
#   ./pack-lora-gpu.sh --skip-build
#   ./pack-lora-gpu.sh --zip
set -euo pipefail

SKIP_BUILD=0
MAKE_ZIP=0
OUTPUT_NAME=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-build) SKIP_BUILD=1; shift ;;
    --zip) MAKE_ZIP=1; shift ;;
    -o|--output) OUTPUT_NAME="$2"; shift 2 ;;
    *) echo "未知参数: $1"; exit 1 ;;
  esac
done

OFFLINE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$OFFLINE_DIR/../../.." && pwd)"
LORA_GPU_DIR="$REPO_ROOT/report_extractor/deploy/lora-gpu"
TEMPLATES_DIR="$OFFLINE_DIR/templates"
SCRIPTS_DIR="$OFFLINE_DIR/scripts"
DIST_ROOT="$OFFLINE_DIR/dist"

IMAGE_NAME="report-extractor:lora-gpu"
IMAGE_FILE="report-extractor-lora-gpu.tar"

if [[ -z "$OUTPUT_NAME" ]]; then
  OUTPUT_NAME="report-extractor-lora-gpu-bundle-$(date +%Y%m%d-%H%M)"
fi
BUNDLE_DIR="$DIST_ROOT/$OUTPUT_NAME"

command -v docker >/dev/null || { echo "ERROR: 未找到 docker"; exit 1; }

echo "==> 仓库根: $REPO_ROOT"

if [[ "$SKIP_BUILD" -eq 0 ]]; then
  echo "==> docker build $IMAGE_NAME"
  docker build -f "$REPO_ROOT/report_extractor/deploy/lora-gpu/Dockerfile" -t "$IMAGE_NAME" "$REPO_ROOT"
else
  docker image inspect "$IMAGE_NAME" >/dev/null
fi

rm -rf "$BUNDLE_DIR"
mkdir -p "$BUNDLE_DIR/image" "$BUNDLE_DIR/models/lora_scenario_extractor" \
  "$BUNDLE_DIR/models/base_model" "$BUNDLE_DIR/data/outputs" "$BUNDLE_DIR/data/parsed" \
  "$BUNDLE_DIR/scripts"

echo "==> docker save"
docker save "$IMAGE_NAME" -o "$BUNDLE_DIR/image/$IMAGE_FILE"

cp "$TEMPLATES_DIR/docker-compose.lora-gpu.yml" "$BUNDLE_DIR/docker-compose.yml"
cp "$TEMPLATES_DIR/env.lora-gpu.example" "$BUNDLE_DIR/.env.example"
cp "$SCRIPTS_DIR/load_and_run.sh" "$SCRIPTS_DIR/prepare_lora_adapter.sh" "$BUNDLE_DIR/scripts/"
cp "$LORA_GPU_DIR/scripts/check_gpu.sh" "$LORA_GPU_DIR/scripts/smoke_test.sh" "$BUNDLE_DIR/scripts/"
chmod +x "$BUNDLE_DIR/scripts/"*.sh

LORA_SRC="$REPO_ROOT/report_extractor/models/lora_scenario_extractor"
if [[ -d "$LORA_SRC" ]]; then
  cp -a "$LORA_SRC/." "$BUNDLE_DIR/models/lora_scenario_extractor/"
fi

chmod +x "$BUNDLE_DIR/scripts/prepare_lora_adapter.sh"
"$BUNDLE_DIR/scripts/prepare_lora_adapter.sh" "$BUNDLE_DIR/models/lora_scenario_extractor" || true

BASE_SRC="$REPO_ROOT/report_extractor/models/base_model"
if [[ -d "$BASE_SRC" ]] && [[ -n "$(ls -A "$BASE_SRC" 2>/dev/null || true)" ]]; then
  cp -a "$BASE_SRC/." "$BUNDLE_DIR/models/base_model/"
  sed -i 's|# REPORT_EXTRACTOR_LORA_BASE_MODEL=/app/models/base_model|REPORT_EXTRACTOR_LORA_BASE_MODEL=/app/models/base_model|' "$BUNDLE_DIR/.env.example" 2>/dev/null || \
    sed -i '' 's|# REPORT_EXTRACTOR_LORA_BASE_MODEL=/app/models/base_model|REPORT_EXTRACTOR_LORA_BASE_MODEL=/app/models/base_model|' "$BUNDLE_DIR/.env.example"
fi

cat > "$BUNDLE_DIR/README_OFFLINE.md" <<EOF
# GPU LoRA 离线部署包（方式 B）

\`\`\`bash
chmod +x scripts/*.sh
./scripts/load_and_run.sh
\`\`\`

镜像: \`docker load -i image/$IMAGE_FILE\`
EOF

if [[ "$MAKE_ZIP" -eq 1 ]]; then
  echo "==> zip"
  (cd "$DIST_ROOT" && zip -r "$OUTPUT_NAME.zip" "$OUTPUT_NAME")
fi

echo "OK: $BUNDLE_DIR"
