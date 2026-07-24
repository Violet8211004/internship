#!/usr/bin/env bash
# rules-first 离线包：加载镜像并启动
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

IMAGE_TAR="${IMAGE_TAR:-image/report-extractor-rules.tar}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"

echo "==> 离线包目录: $ROOT"

if [[ "${SKIP_LOAD:-0}" != "1" ]]; then
  [[ -f "$IMAGE_TAR" ]] || { echo "ERROR: 找不到 $IMAGE_TAR"; exit 1; }
  docker load -i "$IMAGE_TAR"
fi

[[ -f .env ]] || cp .env.example .env

docker compose -f "$COMPOSE_FILE" up -d

PORT="$(grep -E '^HOST_PORT=' .env 2>/dev/null | cut -d= -f2- || echo 8000)"
echo "OK: http://127.0.0.1:${PORT}/health  |  /docs"
