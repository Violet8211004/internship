#!/usr/bin/env bash
# 若 LoRA 根目录缺少 adapter_model，从最新 checkpoint-XX 复制到根目录
set -euo pipefail

LORA_DIR="${1:-./models/lora_scenario_extractor}"

if [[ ! -d "$LORA_DIR" ]]; then
  echo "ERROR: LoRA 目录不存在: $LORA_DIR"
  exit 1
fi

has_adapter() {
  [[ -f "$LORA_DIR/adapter_model.safetensors" || -f "$LORA_DIR/adapter_model.bin" ]]
}

if has_adapter; then
  echo "OK: LoRA 适配器已就绪 ($LORA_DIR)"
  exit 0
fi

latest_ckpt=""
latest_num=-1
for d in "$LORA_DIR"/checkpoint-*; do
  [[ -d "$d" ]] || continue
  num="${d##*/checkpoint-}"
  if [[ "$num" =~ ^[0-9]+$ ]] && (( num > latest_num )); then
    latest_num=$num
    latest_ckpt=$d
  fi
done

if [[ -z "$latest_ckpt" ]]; then
  echo "ERROR: 未找到 adapter_model，且无 checkpoint-XX 目录: $LORA_DIR"
  exit 1
fi

echo "==> 从 $latest_ckpt 复制适配器到 $LORA_DIR"
for f in adapter_model.safetensors adapter_model.bin adapter_config.json; do
  if [[ -f "$latest_ckpt/$f" ]]; then
    cp -f "$latest_ckpt/$f" "$LORA_DIR/"
    echo "    copied $f"
  fi
done

if ! has_adapter; then
  echo "ERROR: 复制后仍缺少 adapter_model.safetensors / .bin"
  exit 1
fi

echo "OK: LoRA 适配器已准备完成"
