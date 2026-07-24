# rules 先上线 — 部署说明

本目录提供 **CPU / rules 模式优先** 的服务化部署方案，方便把项目搬到 Linux 服务器。

| 目标 | 说明 |
|------|------|
| 运行形态 | Docker 容器内 `uvicorn api.main:app` |
| 默认模式 | **rules**（无 GPU、无 API Key） |
| 输出格式 | **scenario_mini.json** |
| 后续扩展 | 本镜像不预装 torch；LoRA 需另做 GPU 部署 |

接口文档：[`../../docs/API.md`](../../docs/API.md)  
Swagger：服务启动后访问 `/docs`

---

## 1. 目录内容

```
deploy/rules-first/
├── README.md                 # 本目录入口
├── DEPLOY.md                 # 本文档
├── Dockerfile                # CPU 镜像（轻量依赖）
├── docker-compose.yml        # 一键启动
├── .env.example              # 环境变量模板
├── requirements-rules.txt    # rules 专用依赖（无 torch）
├── nginx.conf.example        # 可选反向代理
└── scripts/
    └── smoke_test.sh         # 健康检查 + 接口冒烟（可选）
```

---

## 2. 服务器要求

| 项目 | 最低建议 |
|------|----------|
| 系统 | Linux（推荐 Ubuntu 22.04） |
| CPU / 内存 | 2 核 / 4 GB |
| 磁盘 | ≥ 5 GB（镜像 + 输出） |
| 软件 | Docker 24+、Docker Compose v2 |
| GPU | **不需要**（本版为 rules） |

安装 Docker（Ubuntu 示例）：

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# 重新登录后生效
docker version
docker compose version
```

---

## 3. 一键启动（推荐）

在开发机或服务器上，进入本目录：

```bash
cd /path/to/internship5.23/report_extractor/deploy/rules-first

# 首次：复制环境变量
cp .env.example .env

# 构建并后台启动
docker compose up -d --build

# 查看状态
docker compose ps
docker compose logs -f --tail=100
```

验证：

```bash
curl http://127.0.0.1:8000/health
# 期望包含 "status":"ok"

# 浏览器打开
# http://服务器IP:8000/docs
```

停止 / 重启：

```bash
docker compose stop
docker compose start
docker compose down          # 停止并删除容器（数据卷在宿主机 data/ 仍保留）
```

---

## 4. 不使用 Compose 时（纯 docker）

在 **仓库根目录** `internship5.23/` 执行：

```bash
cd /path/to/internship5.23

docker build \
  -f report_extractor/deploy/rules-first/Dockerfile \
  -t report-extractor:rules \
  .

mkdir -p report_extractor/data/outputs report_extractor/data/parsed

docker run -d --name report-extractor-rules --restart unless-stopped \
  -p 8000:8000 \
  -e REPORT_EXTRACTOR_LORA_PRELOAD=0 \
  -e REPORT_EXTRACTOR_CORS_ORIGINS='*' \
  -v "$(pwd)/report_extractor/data/outputs:/app/data/outputs" \
  -v "$(pwd)/report_extractor/data/parsed:/app/data/parsed" \
  report-extractor:rules
```

---

## 5. 环境变量

| 变量 | 默认 | 说明 |
|------|------|------|
| `HOST_PORT` | `8000` | 宿主机端口（compose） |
| `REPORT_EXTRACTOR_CORS_ORIGINS` | `*` | CORS；生产改为具体域名 |
| `REPORT_EXTRACTOR_LORA_PRELOAD` | `0` | 本部署保持 `0` |

本镜像 **未安装** torch / peft。若请求 `mode=lora` 会报依赖缺失；请使用 `mode=rules`（默认）。

---

## 6. 调用示例

### 单文件抽取

```bash
curl -X POST "http://服务器IP:8000/api/v1/extract" \
  -F "file=@报告.docx" \
  -F "mode=rules" \
  -F "save_output=true"
```

### 批量 — 合并为一个 JSON

```bash
curl -X POST "http://服务器IP:8000/api/v1/extract/batch" \
  -F "files=@报告1.docx" \
  -F "files=@报告2.docx" \
  -F "mode=rules" \
  -F "batch_style=merged" \
  -F "save_output=true" \
  -F "output_filename=my_batch.json"
```

### 批量 — 逐文件返回

```bash
curl -X POST "http://服务器IP:8000/api/v1/extract/batch" \
  -F "files=@报告1.docx" \
  -F "files=@工作日志.docx" \
  -F "mode=rules" \
  -F "batch_style=separate" \
  -F "save_output=true"
```

结果文件默认写在宿主机：

- `report_extractor/data/outputs/`
- `report_extractor/data/parsed/`

---

## 7. Nginx（可选）

需要 80 端口或域名时：

```bash
sudo cp nginx.conf.example /etc/nginx/sites-available/report-extractor
sudo nano /etc/nginx/sites-available/report-extractor   # 改 server_name
sudo ln -sf /etc/nginx/sites-available/report-extractor /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

注意：`proxy_read_timeout` 已设为 300s，批量上传时客户端超时建议同样 ≥ 300s。

---

## 8. 防火墙

```bash
# Ubuntu ufw 示例
sudo ufw allow 8000/tcp
# 若只用 Nginx 对外
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
```

---

## 9. 健康检查与排障

| 现象 | 处理 |
|------|------|
| `curl /health` 失败 | `docker compose logs`；确认端口未被占用 |
| 构建 pip 超时 | 检查 Dockerfile 内清华源，或换网络 |
| 上传失败 413 | Nginx `client_max_body_size` 调大 |
| `mode=lora` 报错 | 预期行为；本镜像仅保证 rules |
| 找不到 scenario 字段 | 确认镜像构建上下文是仓库根目录且包含 `scenario_mini.json` |

查看容器内文件：

```bash
docker exec -it report-extractor-rules ls /app
docker exec -it report-extractor-rules ls /scenario_mini.json
```

---

## 10. 与业务系统对接

1. 把本服务部署到内网 Linux 服务器  
2. 将 `docs/API.md` 与 `http://IP:8000/docs` 发给对接方  
3. 联调优先：`mode=rules` + 单文件 `POST /api/v1/extract`  
4. 生产：收紧 CORS；按需加 Nginx + HTTPS  

给 Leader 的说明可写成：

> 报告抽取已服务化：Docker 一键部署到 CPU 服务器，默认 rules 模式，HTTP API 输出 scenario_mini；后续可在 GPU 机扩展 LoRA。

---

## 11. 后续：LoRA / GPU（不在本目录范围）

本目录刻意做成 **轻量 CPU 镜像**。若要上 LoRA：

1. 准备 GPU 服务器 + NVIDIA Container Toolkit  
2. 另建 `deploy/lora-gpu/`（完整 `requirements.txt` + 模型挂载 + `LORA_PRELOAD=1` + `workers=1`）  
3. 或拆成两个服务：rules（本目录）对外默认，lora 内网专用  

---

## 12. 冒烟脚本

```bash
chmod +x scripts/smoke_test.sh
./scripts/smoke_test.sh http://127.0.0.1:8000
```
