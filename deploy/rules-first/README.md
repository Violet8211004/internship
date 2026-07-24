# deploy / rules-first

**rules 模式优先** 的服务部署包（Docker + Compose + Nginx 示例）。

面向 Leader 目标：「做成服务 → 方便弄到服务器」。

## 快速开始

```bash
cd report_extractor/deploy/rules-first
cp .env.example .env
docker compose up -d --build
curl http://127.0.0.1:8000/health
```

浏览器打开：http://服务器IP:8000/docs

## 文档

| 文件 | 说明 |
|------|------|
| [DEPLOY.md](./DEPLOY.md) | **完整部署步骤**（安装 Docker、启动、排障、对接） |
| [Dockerfile](./Dockerfile) | CPU 轻量镜像（不含 torch） |
| [docker-compose.yml](./docker-compose.yml) | 一键启动 |
| [nginx.conf.example](./nginx.conf.example) | 可选反向代理 |
| [requirements-rules.txt](./requirements-rules.txt) | rules 专用依赖 |
| [../../docs/API.md](../../docs/API.md) | HTTP 接口说明 |

## 本版范围

- 支持：`mode=rules` 单文件 / 批量（separate、merged）
- 输出：`scenario_mini` 结构
- 不包含：GPU LoRA 镜像（后续可加 `deploy/lora-gpu/`）
