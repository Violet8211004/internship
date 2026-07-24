#!/usr/bin/env bash
# 冒烟测试：健康检查 + 模式列表
# 用法：./scripts/smoke_test.sh [BASE_URL]
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:8000}"

echo "==> GET $BASE_URL/health"
curl -fsS "$BASE_URL/health" | tee /tmp/report_extractor_health.json
echo

echo "==> GET $BASE_URL/api/v1/modes"
curl -fsS "$BASE_URL/api/v1/modes" | tee /tmp/report_extractor_modes.json
echo

echo "==> GET $BASE_URL/"
curl -fsS "$BASE_URL/"
echo
echo
echo "OK: 服务可达。请用 Swagger $BASE_URL/docs 上传 docx 做抽取验证。"
