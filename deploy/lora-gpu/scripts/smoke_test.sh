#!/usr/bin/env bash
# GPU 完整版冒烟：健康检查应显示 lora_preloaded=true（预加载完成后）
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:8000}"

echo "==> GET $BASE_URL/health"
BODY=$(curl -fsS "$BASE_URL/health")
echo "$BODY" | tee /tmp/report_extractor_gpu_health.json
echo

if echo "$BODY" | grep -q '"lora_preloaded":true'; then
  echo "OK: LoRA 已预加载"
else
  echo "WARN: lora_preloaded 不为 true，可能仍在加载或 PRELOAD=0"
fi

echo "==> GET $BASE_URL/api/v1/modes"
curl -fsS "$BASE_URL/api/v1/modes" | head -c 500
echo
echo
echo "Swagger: $BASE_URL/docs"
