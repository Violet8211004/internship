# 报告信息抽取 API 接口文档

版本：**v1.2.0**  
Base URL 示例：`http://localhost:8000`

交互式文档（Swagger）：`http://localhost:8000/docs`  
OpenAPI JSON：`http://localhost:8000/openapi.json`

---

## 1. 概述

本 API 将 `report_extractor` 项目的三种抽取模式暴露为 HTTP 服务，**所有模式统一输出 `scenario_mini.json` 结构**。

| 模式 | 说明 | 依赖 |
|------|------|------|
| `rules` | 规则抽取，自动识别电力抢修报告 / 工作日志 | 无 GPU、无 API Key |
| `llm` | 大模型抽取后映射为 scenario_mini（仅电力抢修报告） | `OPENAI_API_KEY` |
| `lora` | scenario 格式 LoRA 分块抽取 + rules 补全（抢修报告/工作日志/应急日报） | GPU 推荐 |

**输入**：`.docx` 或 `.pdf`（电力抢修报告、抢修工作日志、应急工作日报）
**输出**：符合 `scenario_mini.json` 的场景结构，顶层字段包括：

| 字段 | 说明 |
|------|------|
| `scenario_basic_description` | 场景基本信息（灾害名称、时间、描述等） |
| `meteorological_information` | 气象信息 |
| `lighting_points` | 照明点 |
| `entities` | 实体（`squads` 小队、`enterprises` 企业等） |
| `roaddata` | 路网数据 |
| `global_env_models` | 全局环境模型 |

Schema 参考：项目根目录 `scenario_mini.json`

---

## 2. 启动服务

### 生产 / 服务器（推荐：rules 先上线 Docker）

完整步骤见：

- CPU / rules 先上线：[`deploy/rules-first/DEPLOY.md`](../deploy/rules-first/DEPLOY.md)
- GPU / LoRA 完整版：[`deploy/lora-gpu/DEPLOY.md`](../deploy/lora-gpu/DEPLOY.md)

```bash
cd report_extractor/deploy/rules-first
cp .env.example .env
docker compose up -d --build
# http://服务器IP:8000/docs
```

### 本地开发

在项目根目录 `report_extractor/` 下执行：

```powershell
cd f:\internship5.23\report_extractor
.\.venv\Scripts\Activate.ps1
pip install fastapi uvicorn[standard] python-multipart

# 开发模式（热重载）
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

### 环境变量（可选）

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `REPORT_EXTRACTOR_LORA_PRELOAD` | 设为 `1` 时启动即加载 LoRA，避免首请求慢 | 不预加载 |
| `REPORT_EXTRACTOR_LORA_MODEL_DIR` | LoRA 权重目录（scenario 格式） | `models/lora_scenario_extractor` |
| `REPORT_EXTRACTOR_CORS_ORIGINS` | CORS 允许来源，逗号分隔 | `*` |
| `OPENAI_API_KEY` | `mode=llm` 时必填 | — |
| `OPENAI_BASE_URL` | LLM API 地址（可选） | OpenAI 官方 |
| `OPENAI_MODEL` | LLM 模型名（可选） | `gpt-4o-mini` |
| `HF_ENDPOINT` | HuggingFace 镜像（LoRA 用） | 建议 `https://hf-mirror.com` |

**LoRA 生产建议**：

```powershell
$env:REPORT_EXTRACTOR_LORA_PRELOAD = "1"
$env:HF_ENDPOINT = "https://hf-mirror.com"
uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1
```

> LoRA 模式请保持 `--workers 1`，避免多进程重复占满 GPU 显存。

---

## 3. 接口列表

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/` | 服务索引 |
| GET | `/health` | 健康检查 |
| GET | `/api/v1/modes` | 可用抽取模式 |
| POST | `/api/v1/extract` | **核心**：上传单个报告并抽取 |
| POST | `/api/v1/extract/batch` | **批量**：rules/lora，separate 或 merged 返回 scenario_mini |

---

## 4. GET /health

### 响应 200

```json
{
  "status": "ok",
  "service": "report-extractor",
  "version": "1.2.0",
  "lora_preloaded": false,
  "lora_model_dir": "models/lora_scenario_extractor",
  "lora_output_format": "scenario_mini"
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `lora_preloaded` | boolean | LoRA 是否已在启动时预加载 |
| `lora_model_dir` | string | 当前配置的 LoRA 模型目录 |
| `lora_output_format` | string | LoRA 输出结构，固定 `scenario_mini` |

---

## 5. GET /api/v1/modes

### 响应 200

```json
{
  "modes": [
    {
      "name": "rules",
      "description": "基于规则的 Baseline 抽取，无需 GPU 与 API Key，适合快速集成",
      "requires_gpu": false,
      "requires_api_key": false
    },
    {
      "name": "llm",
      "description": "调用 OpenAI 兼容 API（需配置 OPENAI_API_KEY）",
      "requires_gpu": false,
      "requires_api_key": true
    },
    {
      "name": "lora",
      "description": "scenario 格式 LoRA 分块抽取，LoRA 非空字段优先、rules 补全，支持抢修报告/工作日志/应急日报",
      "requires_gpu": true,
      "requires_api_key": false
    }
  ]
}
```

---

## 6. POST /api/v1/extract（核心接口）

上传报告文件，返回结构化 JSON。

### 请求

- **Content-Type**：`multipart/form-data`

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `file` | file | 是 | — | `.docx` 或 `.pdf` 报告 |
| `mode` | string | 否 | `rules` | `rules` \| `llm` \| `lora` |
| `model_dir` | string | 否 | `models/lora_scenario_extractor` | 仅 `mode=lora` 生效 |
| `save_output` | boolean | 否 | `false` | 为 `true` 时将 parsed txt 与 output json 写入 `data/` |

### 响应 200

```json
{
  "success": true,
  "data": {
    "scenario_basic_description": {
      "scenario_id": "CZ-YJ-2008-001",
      "scenario_name": "汶川8.0级特大地震电网应急处置报告",
      "disaster_name": "汶川8.0级特大地震",
      "disaster_type": "地震",
      "disaster_start_time": "2008-05-12T14:28:00",
      "disaster_end_time": "2008-05-25T23:59:00"
    },
    "meteorological_information": { "overview": {}, "meteorological_files_info": [] },
    "lighting_points": [],
    "entities": {
      "squads": [
        { "squad_name": "都江堰220kV变电站抢修任务", "members_count": 180 }
      ],
      "enterprises": []
    },
    "roaddata": {},
    "global_env_models": {}
  },
  "warnings": [],
  "meta": {
    "filename": "电力抢修报告_02.docx",
    "mode": "rules",
    "output_format": "scenario_mini",
    "document_type": "repair_report",
    "scenario_id": "CZ-YJ-2008-001",
    "disaster_name": "汶川8.0级特大地震",
    "squad_count": 5,
    "lora_model_dir": "models/lora_scenario_extractor",
    "lora_enhanced": true,
    "parsed_path": null,
    "output_path": null
  }
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `success` | boolean | 是否成功完成抽取 |
| `data` | object | **scenario_mini.json 结构** |
| `warnings` | string[] | Schema 校验告警，不阻断返回 |
| `meta.output_format` | string | 固定为 `scenario_mini` |
| `meta.document_type` | string | `repair_report` / `work_log` / `daily_report` |
| `meta.lora_model_dir` | string \| null | `mode=lora` 时使用的适配器目录 |
| `meta.lora_enhanced` | boolean | `mode=lora` 时是否已用 rules 基线补全空字段 |
| `meta.scenario_id` | string \| null | 场景 ID |
| `meta.disaster_name` | string \| null | 灾害名称 |
| `meta.squad_count` | int | 抽取到的小队数量 |

### 错误响应

| HTTP 状态码 | 场景 | 示例 |
|-------------|------|------|
| 400 | 文件为空、类型不支持、缺少文件名 | `{"success": false, "error": "不支持的文件类型: .txt"}` |
| 422 | 文档解析失败、LLM JSON 解析失败 | `{"success": false, "error": "..."}` |
| 503 | LoRA 目录不存在、未配置 API Key | `{"success": false, "error": "LoRA 模型目录不存在: ..."}` |

---

## 7. POST /api/v1/extract/batch（批量接口，rules / lora）

一次上传多个文档，按 **rules** 或 **lora** 模式抽取，统一输出 **scenario_mini** 结构。  
通过 `batch_style` 选择两种返回方式：

| batch_style | 说明 |
|-------------|------|
| `separate` | **逐文件**：`results[]` 中每项 `data` 为独立 scenario_mini JSON；`save_output=true` 时各写 `{文件名}_output.json` |
| `merged` | **合并**：`merged_data` 为单一 JSON（含 `items[]`）；`save_output=true` 时写一个合并文件 |

### 请求

- **Content-Type**：`multipart/form-data`

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `files` | file[] | 是 | — | 多个 `.docx` 或 `.pdf`，**单次最多 20 个** |
| `mode` | string | 否 | `rules` | `rules` \| `lora`（不支持 `llm`） |
| `batch_style` | string | 否 | `merged` | `separate` \| `merged` |
| `model_dir` | string | 否 | — | 仅 `mode=lora` 生效 |
| `base_model` | string | 否 | — | 仅 `mode=lora` 生效 |
| `save_output` | boolean | 否 | `false` | 是否写入 `data/outputs/` |
| `output_filename` | string | 否 | `batch_时间戳_output.json` | 仅 `batch_style=merged` 且 `save_output=true` 时生效 |

### 响应 200 — batch_style=separate（逐文件）

```json
{
  "success": true,
  "mode": "rules",
  "batch_style": "separate",
  "output_format": "scenario_mini",
  "total": 2,
  "succeeded": 2,
  "failed": 0,
  "results": [
    {
      "filename": "报告1.docx",
      "success": true,
      "data": {
        "scenario_basic_description": { "disaster_name": "5·12洪涝" },
        "entities": { "squads": [] }
      },
      "warnings": [],
      "meta": {
        "output_format": "scenario_mini",
        "document_type": "repair_report",
        "output_path": "data/outputs/报告1_output.json"
      }
    },
    {
      "filename": "工作日志_01.docx",
      "success": true,
      "data": { "scenario_basic_description": {}, "entities": { "squads": [] } },
      "meta": { "document_type": "work_log" }
    }
  ],
  "merged_data": null,
  "output_path": null,
  "output_paths": ["data/outputs/报告1_output.json", "data/outputs/工作日志_01_output.json"]
}
```

### 响应 200 — batch_style=merged（合并）

```json
{
  "success": true,
  "mode": "lora",
  "batch_style": "merged",
  "output_format": "scenario_mini",
  "total": 2,
  "succeeded": 2,
  "failed": 0,
  "results": [ "..." ],
  "merged_data": {
    "output_format": "scenario_mini",
    "mode": "lora",
    "total": 2,
    "succeeded": 2,
    "failed": 0,
    "generated_at": "2026-07-07T11:45:00",
    "items": [
      {
        "filename": "报告1.docx",
        "success": true,
        "data": { "scenario_basic_description": {}, "entities": { "squads": [] } }
      }
    ]
  },
  "output_path": "data/outputs/my_batch.json",
  "output_paths": []
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `batch_style` | string | `separate` 或 `merged` |
| `results` | array | 逐文件结果，每项 `data` 均为 scenario_mini |
| `merged_data` | object \| null | 仅 `merged` 模式有值 |
| `output_path` | string \| null | 合并文件路径（merged + save_output） |
| `output_paths` | string[] | 逐文件路径（separate + save_output） |

### 错误响应（整批请求级别）

| HTTP 状态码 | 场景 |
|-------------|------|
| 400 | 未上传文件、超过 20 个、mode/batch_style 非法 |
| 503 | LoRA 模型目录不存在 |

---

## 8. 调用示例

### cURL（rules 模式）

```bash
curl -X POST "http://localhost:8000/api/v1/extract" \
  -F "file=@电力抢修报告_02.docx" \
  -F "mode=rules"
```

### cURL（lora 模式 + 保存中间文件）

```bash
curl -X POST "http://localhost:8000/api/v1/extract" \
  -F "file=@报告.docx" \
  -F "mode=lora" \
  -F "save_output=true"
```

### cURL（批量 separate — 逐文件 scenario_mini）

```bash
curl -X POST "http://localhost:8000/api/v1/extract/batch" \
  -F "files=@报告1.docx" \
  -F "files=@报告2.docx" \
  -F "mode=rules" \
  -F "batch_style=separate" \
  -F "save_output=true"
```

### cURL（批量 merged — 合并为一个 JSON）

```bash
curl -X POST "http://localhost:8000/api/v1/extract/batch" \
  -F "files=@报告1.docx" \
  -F "files=@报告2.docx" \
  -F "mode=lora" \
  -F "batch_style=merged" \
  -F "save_output=true" \
  -F "output_filename=my_batch.json"
```

### Python requests（单文件）

```python
import requests

url = "http://localhost:8000/api/v1/extract"
with open("报告.docx", "rb") as f:
    resp = requests.post(
        url,
        files={"file": ("报告.docx", f, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"mode": "rules", "save_output": "false"},
        timeout=300,
    )
resp.raise_for_status()
body = resp.json()
print(body["data"]["report_meta"])
print(body["warnings"])
```

### Python requests（批量）

```python
from pathlib import Path
import requests

url = "http://localhost:8000/api/v1/extract/batch"
paths = ["报告1.docx", "报告2.docx", "报告3.pdf"]

multipart = [("files", (Path(p).name, open(p, "rb"))) for p in paths]
resp = requests.post(
    url,
    files=multipart,
    data={
        "mode": "rules",
        "batch_style": "merged",
        "save_output": "true",
        "output_filename": "my_batch.json",
    },
    timeout=600,
)
body = resp.json()
if body["batch_style"] == "merged":
    print("合并 JSON:", body.get("output_path"))
    print(body["merged_data"])
else:
    for item in body["results"]:
        print(item["filename"], item.get("data", {}).get("scenario_basic_description"))
```

### JavaScript (fetch)

```javascript
const form = new FormData();
form.append("file", fileInput.files[0]);
form.append("mode", "rules");

const resp = await fetch("http://localhost:8000/api/v1/extract", {
  method: "POST",
  body: form,
});
const json = await resp.json();
```

---

## 9. 输出 Schema 顶层字段（scenario_mini）

| 字段 | 类型 | 说明 |
|------|------|------|
| `scenario_basic_description` | object | 场景基本信息（灾害名称、时间、描述等） |
| `meteorological_information` | object | 气象信息 |
| `lighting_points` | array | 照明点列表 |
| `entities` | object | 小队 squads、企业 enterprises 等 |
| `roaddata` | object | 路网数据 |
| `global_env_models` | object | 全局环境模型 |

完整 Schema 参考：项目根目录 `scenario_mini.json`

---

## 10. 集成建议

1. **联调阶段**：使用 `mode=rules`，响应 `data` 即为 scenario_mini 结构
2. **文档类型**：`meta.document_type` 区分 `repair_report` / `work_log` / `daily_report`
3. **生产增强**：切换 `mode=lora`，默认使用 `models/lora_scenario_extractor`（53 条 scenario 样本、3 epochs 微调），并设置 `REPORT_EXTRACTOR_LORA_PRELOAD=1`
4. **超时**：`mode=lora` 单报告约数分钟，客户端/网关超时建议 ≥ 300s
5. **批量**：`POST /api/v1/extract/batch` 合并为单一 JSON，`save_output=true` 写盘
6. **告警处理**：检查响应中 `warnings` 数组，按业务决定是否人工复核

---

## 11. 目录结构（API 层）

```
report_extractor/
├── api/
│   ├── __init__.py
│   ├── main.py          # FastAPI 应用、路由、生命周期
│   ├── schemas.py       # 请求/响应 Pydantic 模型
│   ├── service.py       # 抽取业务逻辑
│   └── lora_engine.py   # LoRA 模型常驻与复用
├── src/                 # 核心抽取逻辑（CLI 与 API 共用）
├── docs/
│   └── API.md           # 本文档
└── schemas/
    └── report_schema.json
```
