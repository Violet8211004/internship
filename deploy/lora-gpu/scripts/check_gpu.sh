#!/usr/bin/env bash
# 检查宿主机 GPU 与 Docker GPU 是否可用
set -euo pipefail

echo "==> nvidia-smi (host)"
if command -v nvidia-smi >/dev/null 2>&1; then
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
else
  echo "WARN: nvidia-smi 未找到，请安装 NVIDIA 驱动"
  exit 1
fi

echo
echo "==> docker GPU smoke"
docker run --rm --gpus all nvidia/cuda:12.1.0-base-ubuntu22.04 nvidia-smi -L

echo
echo "OK: GPU 与 Docker --gpus 可用。可执行 docker compose up -d --build"
