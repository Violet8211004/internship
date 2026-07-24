# 部署说明入口

本项目提供 **两套独立 Docker 部署**，共用同一套 `api/` 与 `src/` 代码，**互不影响、可并行使用**。

| 目录 | 镜像 | 场景 |
|------|------|------|
| [**rules-first/**](./rules-first/) | `report-extractor:rules` | CPU 先上线，仅保证 **rules** 轻量可用 |
| [**lora-gpu/**](./lora-gpu/) | `report-extractor:lora-gpu` | **GPU 完整版**：rules + **lora** 预加载 + 批量 |

## 快速选择

- 没有 GPU、要先给业务联调 → `rules-first`
- 有 GPU、要 scenario LoRA 效果 → `lora-gpu`
- 两者都要 → 两台机器各跑一套，或同机 **不同端口**（如 8000 / 8001）

## 接口

两套服务 HTTP API **完全一致**，见 [`../docs/API.md`](../docs/API.md)。

## 并存说明

- 不需要维护两套业务代码
- 升级、回滚各自 `docker compose build`，互不覆盖
- 业务可按 URL 分流：CPU 兜底 / GPU 增强

## 离线交付（方式 B）

不想在服务器上 build、也不想发整个仓库 → 用 **[offline/](./offline/)** 打包脚本：

```powershell
cd report_extractor/deploy/offline
.\pack-lora-gpu.ps1      # GPU 完整版
.\pack-rules.ps1         # CPU rules 版
```

生成可拷到服务器的离线包（镜像 tar + compose + 模型挂载目录）。
