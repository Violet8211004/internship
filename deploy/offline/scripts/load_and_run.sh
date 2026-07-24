#!/usr/bin/env bash
# 服务器端：加载离线镜像并启动服务（方式 B）
#
# 用法（在离线包根目录）：
#   chmod +x scripts/*.sh
#   ./scripts/load_and_run.sh
#
# 可选环境变量：
#   IMAGE_TAR=image/report-extractor-lora-gpu.tar
#   SKIP_LOAD=1          镜像已 load 过则跳过
#   SKIP_START=1         只 load 不启动

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

IMAGE_TAR="${IMAGE_TAR:-image/report-extractor-lora-gpu.tar}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"

echo "==> 离线包目录: $ROOT"

if [[ "${SKIP_LOAD:-0}" != "1" ]]; then
  if [[ ! -f "$IMAGE_TAR" ]]; then
    echo "ERROR: 找不到镜像文件: $IMAGE_TAR"
    exit 1
  fi
  echo "==> docker load -i $IMAGE_TAR"
  docker load -i "$IMAGE_TAR"
else
  echo "==> 跳过 docker load (SKIP_LOAD=1)"
fi

if [[ -x scripts/prepare_lora_adapter.sh ]]; then
  ./scripts/prepare_lora_adapter.sh ./models/lora_scenario_extractor || true
fi

if [[ ! -f .env ]]; then
  echo "==> 创建 .env（来自 .env.example）"
  cp .env.example .env
fi

if [[ "${SKIP_START:-0}" == "1" ]]; then
  echo "==> 跳过启动 (SKIP_START=1)"
  exit 0
fi

if [[ -f scripts/check_gpu.sh ]]; then
  echo "==> GPU 自检"
  ./scripts/check_gpu.sh || {
    echo "WARN: GPU 自检未通过，LoRA 模式可能无法运行"
  }
fi

echo "==> docker compose -f $COMPOSE_FILE up -d"
docker compose -f "$COMPOSE_FILE" up -d

PORT="$(grep -E '^HOST_PORT=' .env 2>/dev/null | cut -d= -f2- || echo 8000)"
PORT="${PORT:-8000}"

echo
echo "=========================================="
echo " 服务已启动"
echo " 健康检查: curl http://127.0.0.1:${PORT}/health"
echo " Swagger:  http://127.0.0.1:${PORT}/docs"
echo " 日志:     docker compose -f $COMPOSE_FILE logs -f --tail=100"
echo "=========================================="
