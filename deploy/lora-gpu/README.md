# deploy / lora-gpu

**GPU + LoRA 完整版** Docker 部署（rules + lora + 批量，scenario_mini 输出）。

## 快速开始

```bash
# 1. 确认 GPU
nvidia-smi

# 2. 准备 LoRA（确保有 adapter_model.safetensors，见 DEPLOY.md）
# 3. 可选：预下载基座
./scripts/download_base_model.sh

# 4. 启动
cp .env.example .env
docker compose up -d --build
./scripts/smoke_test.sh http://127.0.0.1:8000
```

## 文档

| 文件 | 说明 |
|------|------|
| [DEPLOY.md](./DEPLOY.md) | **完整部署步骤**（GPU 工具链、模型、排障） |
| [Dockerfile](./Dockerfile) | CUDA 12.1 + PyTorch + 全依赖 |
| [docker-compose.yml](./docker-compose.yml) | GPU 设备、模型挂载、HF 缓存 |
| [../rules-first/](../rules-first/) | CPU 轻量版（可并行部署） |

## 完整版包含什么

- **镜像**：`report-extractor:lora-gpu`（含 torch、transformers、peft）
- **模式**：`rules` / `lora` / `llm`；批量 `separate` / `merged`
- **输出**：scenario_mini.json
- **启动**：`REPORT_EXTRACTOR_LORA_PRELOAD=1`，单 worker
- **挂载**：LoRA 适配器、可选本地基座、HF 缓存、data 输出

## 与 rules-first 并存？

**不冲突。** 同一套代码、同一套 API；不同机器或不同端口各跑一套即可。详见 [DEPLOY.md §8](./DEPLOY.md)。
