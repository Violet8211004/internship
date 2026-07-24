# 离线部署（方式 B）

**本地构建镜像 → 导出 tar → 拷到服务器 → `docker load` 启动**

服务器**不需要**项目源码、Python、CUDA 手动配置（GPU 版仍需宿主机 NVIDIA 驱动 + Container Toolkit）。

## 选哪个包

| 脚本 | 镜像 | 适用 |
|------|------|------|
| **`pack-lora-gpu.ps1`** | `report-extractor:lora-gpu` | GPU 完整版（rules + lora） |
| `pack-rules.ps1` | `report-extractor:rules` | 仅 CPU rules 轻量版 |

## 在你电脑上（Windows）

```powershell
cd f:\internship5.23\report_extractor\deploy\offline

# GPU 完整版（推荐）
.\pack-lora-gpu.ps1

# 镜像已构建过，只重新打离线包
.\pack-lora-gpu.ps1 -SkipBuild

# 额外生成 zip，方便 U 盘 / 内网传输
.\pack-lora-gpu.ps1 -Zip
```

输出目录：`dist/report-extractor-lora-gpu-bundle-YYYYMMDD-HHmm/`

## 发给服务器什么

把整个 **`report-extractor-lora-gpu-bundle-*`** 文件夹（或 zip）拷过去即可，**不必发整个 internship5.23 仓库**。

包内结构：

```
report-extractor-lora-gpu-bundle-*/
├── image/report-extractor-lora-gpu.tar   # Docker 镜像
├── docker-compose.yml                    # 仅 run，无 build
├── .env.example
├── models/lora_scenario_extractor/       # LoRA 权重
├── models/base_model/                    # 可选基座（有则免联网）
├── data/outputs, data/parsed/
├── scripts/load_and_run.sh               # 一键启动
└── README_OFFLINE.md
```

## 在服务器上（Linux）

```bash
cd /path/to/report-extractor-lora-gpu-bundle-*

chmod +x scripts/*.sh
./scripts/load_and_run.sh
```

或手动：

```bash
docker load -i image/report-extractor-lora-gpu.tar
cp .env.example .env
docker compose up -d
curl http://127.0.0.1:8000/health
```

## 详细说明

- GPU 完整版离线流程：[`../lora-gpu/DEPLOY.md`](../lora-gpu/DEPLOY.md) §「方式 B 离线部署」
- 在线 build 部署：仍用各目录下的 `docker compose up -d --build`
