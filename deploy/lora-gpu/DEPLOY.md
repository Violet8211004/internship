# GPU LoRA 完整版 — 部署说明

本目录为 **GPU + LoRA 预加载** 的完整服务镜像，支持：

- `mode=rules` / `mode=lora` / `mode=llm`（llm 需配置 API Key）
- 批量接口 `POST /api/v1/extract/batch`（rules / lora）
- 统一输出 **scenario_mini.json**

与 [`../rules-first/`](../rules-first/) 的关系见文末 **「两套部署是否冲突」**。

---

## 1. 目录内容

```
deploy/lora-gpu/
├── README.md
├── DEPLOY.md                 # 本文档
├── Dockerfile                # CUDA 12.1 + PyTorch 基础镜像
├── docker-compose.yml        # GPU 设备 + 模型挂载 + HF 缓存卷
├── .env.example
├── requirements-gpu.txt      # 完整 Python 依赖（torch 由基础镜像提供）
├── nginx.conf.example
└── scripts/
    ├── smoke_test.sh
    ├── check_gpu.sh          # 宿主机 GPU / Docker GPU 自检
    └── download_base_model.sh  # 预下载 Qwen 基座到 models/base_model
```

---

## 2. 硬件与软件要求

| 项目 | 建议 |
|------|------|
| GPU | NVIDIA，显存 ≥ 16 GB（3B + LoRA） |
| 驱动 | 与 CUDA 12.1 兼容的最新驱动 |
| 系统 | Linux（Ubuntu 22.04 常见） |
| Docker | 24+，已安装 **NVIDIA Container Toolkit** |
| 磁盘 | ≥ 15 GB（镜像 + 基座缓存 + 输出） |

安装 NVIDIA Container Toolkit（Ubuntu 示例）：

```bash
# 参考官方文档，简版：
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

验证：

```bash
nvidia-smi
docker run --rm --gpus all nvidia/cuda:12.1.0-base-ubuntu22.04 nvidia-smi
```

---

## 3. 模型文件准备（重要）

### 3.1 LoRA 适配器

默认挂载宿主机目录：

`report_extractor/models/lora_scenario_extractor/`

**必须包含**（Peft 加载所需）：

- `adapter_config.json`
- `adapter_model.safetensors`（或 `adapter_model.bin`）
- `tokenizer.json` / `tokenizer_config.json` 等

若训练产物只在 `checkpoint-XX/` 子目录，请复制到适配器根目录，例如：

```bash
cd report_extractor/models/lora_scenario_extractor
cp checkpoint-81/adapter_model.safetensors .
cp checkpoint-81/adapter_config.json .
# tokenizer 等若根目录已有可不动
```

### 3.2 基座模型（二选一）

| 方式 | 说明 |
|------|------|
| **A. 预下载（推荐生产）** | 宿主机 `models/base_model/`，`.env` 设 `REPORT_EXTRACTOR_LORA_BASE_MODEL=/app/models/base_model` |
| **B. 首次启动自动下载** | `REPORT_EXTRACTOR_LORA_BASE_MODEL` 留空，从 `train_meta.json` 读 `Qwen/Qwen2.5-3B-Instruct`，写入 `huggingface_cache` 卷 |

预下载脚本（在宿主机，需已装 `huggingface_hub` 或于临时容器内执行）：

```bash
chmod +x scripts/download_base_model.sh
./scripts/download_base_model.sh
```

---

## 4. 一键启动

```bash
cd report_extractor/deploy/lora-gpu
cp .env.example .env
# 编辑 .env：端口、BASE_MODEL、挂载路径

docker compose up -d --build
docker compose logs -f --tail=200
```

首次启动若需下载基座，**健康检查通过可能需 3–10 分钟**（`start_period: 180s`）。

验证：

```bash
chmod +x scripts/check_gpu.sh scripts/smoke_test.sh
./scripts/check_gpu.sh
./scripts/smoke_test.sh http://127.0.0.1:8000
```

`GET /health` 期望：

```json
{
  "status": "ok",
  "lora_preloaded": true,
  "lora_model_dir": "/app/models/lora_scenario_extractor",
  "lora_output_format": "scenario_mini"
}
```

---

## 5. 调用示例

### 单文件 LoRA

```bash
curl -X POST "http://服务器IP:8000/api/v1/extract" \
  -F "file=@报告.docx" \
  -F "mode=lora" \
  -F "save_output=true"
```

### 批量 LoRA — 合并 JSON

```bash
curl -X POST "http://服务器IP:8000/api/v1/extract/batch" \
  -F "files=@报告1.docx" \
  -F "files=@工作日志.docx" \
  -F "mode=lora" \
  -F "batch_style=merged" \
  -F "save_output=true"
```

### 批量 — 逐文件 scenario_mini

```bash
curl -X POST "http://服务器IP:8000/api/v1/extract/batch" \
  -F "files=@报告1.docx" \
  -F "files=@报告2.docx" \
  -F "mode=lora" \
  -F "batch_style=separate" \
  -F "save_output=true"
```

---

## 6. 环境变量说明

| 变量 | 默认 | 说明 |
|------|------|------|
| `HOST_PORT` | `8000` | 对外端口 |
| `REPORT_EXTRACTOR_LORA_PRELOAD` | `1` | 启动即加载 LoRA |
| `REPORT_EXTRACTOR_LORA_MODEL_DIR` | `/app/models/lora_scenario_extractor` | 容器内 LoRA 路径 |
| `REPORT_EXTRACTOR_LORA_BASE_MODEL` | 空 | 设为 `/app/models/base_model` 使用本地基座 |
| `LORA_ADAPTER_HOST_DIR` | `../../models/lora_scenario_extractor` | 宿主机 LoRA 挂载 |
| `BASE_MODEL_HOST_DIR` | `../../models/base_model` | 宿主机基座挂载 |
| `HF_ENDPOINT` | `https://hf-mirror.com` | 国内镜像 |
| `REPORT_EXTRACTOR_CORS_ORIGINS` | `*` | 生产请收紧 |

---

## 7. 与 rules-first 的差异

| 对比项 | rules-first | lora-gpu（本目录） |
|--------|-------------|-------------------|
| 镜像 | `report-extractor:rules` | `report-extractor:lora-gpu` |
| 基础镜像 | python:3.11-slim | pytorch CUDA 12.1 |
| GPU | 不需要 | **必须** |
| torch / peft | 无 | 有 |
| workers | 2 | **1**（显存） |
| LoRA 预加载 | 关闭 | **开启** |
| 模型挂载 | 无 | LoRA + 基座 + HF 缓存卷 |
| 适用 | 快速上线、CPU 机 | 完整效果、GPU 机 |

---

## 8. 两套部署是否影响后续使用？

**不影响，且推荐并存。**

| 问题 | 答案 |
|------|------|
| 代码是否要改两套？ | **否**。同一套 `api/` + `src/`，只是 Docker 打包不同 |
| 能否只跑一套？ | **能**。CPU 机只跑 rules-first；GPU 机只跑 lora-gpu |
| 能否同机跑两套？ | **能**，但需 **不同端口**（如 rules `8000`、lora `8001`）和 **不同容器名** |
| 接口是否一致？ | **是**。路径、请求体、scenario_mini 输出格式相同 |
| 业务怎么选？ | 默认调 CPU rules；要更好效果再调 GPU lora 地址 |
| 后续升级 | 各目录独立 `docker compose build`，互不影响 |

典型架构：

```
业务系统
   ├─→ http://cpu-server:8000   (rules-first，轻量兜底)
   └─→ http://gpu-server:8000   (lora-gpu，增强抽取)
```

---

## 9. Nginx / 防火墙 / 排障

与 rules-first 相同，见 `nginx.conf.example`。注意：

- `proxy_read_timeout` ≥ 300s
- `client_max_body_size` ≥ 50m

| 现象 | 处理 |
|------|------|
| `could not select device driver` | 未装 NVIDIA Container Toolkit |
| `lora_preloaded: false` 长期 | 看日志；LoRA 目录缺 `adapter_model.safetensors` |
| CUDA OOM | 保持 `workers=1`；勿多容器抢同一 GPU |
| 基座下载失败 | 检查 `HF_ENDPOINT`；改用 `download_base_model.sh` 预下载 |
| 健康检查 unhealthy | 首次加载慢，等 3–10 分钟或增大 `start_period` |

```bash
docker compose logs -f
docker exec -it report-extractor-lora-gpu nvidia-smi
docker exec -it report-extractor-lora-gpu ls -la /app/models/lora_scenario_extractor
```

---

## 10. 给 Leader 的说明

> 完整版已容器化：GPU 服务器 Docker 一键部署，启动预加载 scenario LoRA，HTTP API 与 rules 版接口一致，输出 scenario_mini；可与 CPU rules 版并行，按场景分流。

接口文档：[`../../docs/API.md`](../../docs/API.md)

---

## 11. 方式 B：离线镜像包（推荐内网/U 盘交付）

**不在服务器上 build**，只 `docker load` 预构建镜像。

### 11.1 开发机打包（Windows 示例）

```powershell
cd report_extractor\deploy\offline
.\pack-lora-gpu.ps1
# 可选：.\pack-lora-gpu.ps1 -Zip
```

产物：`deploy/offline/dist/report-extractor-lora-gpu-bundle-*/`

### 11.2 交付内容

| 发给服务器 | 不必发 |
|------------|--------|
| 整个 `*-bundle-*` 文件夹或 zip | 完整 git 仓库 |
| 内含镜像 tar + compose + LoRA 权重 | 开发机 `.venv` |

### 11.3 服务器启动

```bash
cd report-extractor-lora-gpu-bundle-*
chmod +x scripts/*.sh
./scripts/load_and_run.sh
```

脚本会：`docker load` → 检查/补全 LoRA adapter → `docker compose up -d`

### 11.4 离线基座模型

若服务器**不能访问外网**：

1. 打包前在开发机运行 `scripts/download_base_model.sh`，将 `models/base_model/` 填满  
2. 重新 `pack-lora-gpu.ps1`，包内会带上基座并自动启用 `REPORT_EXTRACTOR_LORA_BASE_MODEL=/app/models/base_model`

更多说明见 [`../offline/README.md`](../offline/README.md)。
