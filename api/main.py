"""FastAPI 应用入口。

本地开发（在项目根目录 report_extractor/ 下）::

    uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

服务器部署::

    rules 先上线（CPU）: deploy/rules-first/DEPLOY.md
    GPU LoRA 完整版:     deploy/lora-gpu/DEPLOY.md

可选环境变量：
    REPORT_EXTRACTOR_LORA_PRELOAD=1   启动时预加载 LoRA 模型
    REPORT_EXTRACTOR_LORA_MODEL_DIR   LoRA 权重目录，默认 models/lora_scenario_extractor
    REPORT_EXTRACTOR_LORA_BASE_MODEL  基座模型 HuggingFace ID 或本地目录（默认 Qwen/Qwen2.5-3B-Instruct）
    REPORT_EXTRACTOR_CORS_ORIGINS     逗号分隔的 CORS 来源，默认 *
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.extract_with_lora import DEFAULT_MODEL_DIR

from .lora_engine import LoraEngine, get_lora_engine
from .schemas import (
    BatchExtractResponse,
    BatchMode,
    BatchStyle,
    ErrorResponse,
    ExtractMode,
    ExtractResponse,
    HealthResponse,
    ModeInfo,
    ModesResponse,
)
from .service import batch_extract_from_upload, extract_from_upload

LORA_PRELOAD = os.getenv("REPORT_EXTRACTOR_LORA_PRELOAD", "").lower() in {"1", "true", "yes"}
LORA_MODEL_DIR = Path(os.getenv("REPORT_EXTRACTOR_LORA_MODEL_DIR", str(DEFAULT_MODEL_DIR)))
LORA_BASE_MODEL = os.getenv("REPORT_EXTRACTOR_LORA_BASE_MODEL") or None
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("REPORT_EXTRACTOR_CORS_ORIGINS", "*").split(",")
    if origin.strip()
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.lora_engine: LoraEngine | None = None
    if LORA_PRELOAD:
        engine = get_lora_engine(LORA_MODEL_DIR, base_model=LORA_BASE_MODEL)
        engine.load()
        app.state.lora_engine = engine
    yield


app = FastAPI(
    title="电网文档信息抽取 API",
    description=(
        "上传 Word/PDF/Excel 文档（可多个），按 rules / llm / lora 模式抽取，"
        "自动合并为单一 scenario_mini.json 结构。"
    ),
    version="1.4.0",
    lifespan=lifespan,
    responses={
        400: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS if CORS_ORIGINS != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["系统"])
async def root() -> dict:
    return {
        "service": "report-extractor",
        "docs": "/docs",
        "health": "/health",
        "extract": "POST /api/v1/extract",
        "extract_batch": "POST /api/v1/extract/batch",
    }


@app.get("/health", response_model=HealthResponse, tags=["系统"])
async def health() -> HealthResponse:
    engine: LoraEngine | None = getattr(app.state, "lora_engine", None)
    return HealthResponse(
        lora_preloaded=bool(engine and engine.loaded),
        lora_model_dir=str(LORA_MODEL_DIR),
        lora_output_format=engine.output_format if engine else "scenario_mini",
    )


@app.get("/api/v1/modes", response_model=ModesResponse, tags=["抽取"])
async def list_modes() -> ModesResponse:
    return ModesResponse(
        modes=[
            ModeInfo(
                name="rules",
                description="基于规则抽取，支持 Word/PDF/Excel，多文件自动合并为 scenario_mini",
            ),
            ModeInfo(
                name="llm",
                description="大模型抽取后映射为 scenario_mini（需 OPENAI_API_KEY，仅电力抢修报告）",
                requires_api_key=True,
            ),
            ModeInfo(
                name="lora",
                description=(
                    "scenario 格式 LoRA 分块抽取（Word/PDF），Excel 走结构化 rules；"
                    "多文件自动语义合并，输出 scenario_mini 结构"
                ),
                requires_gpu=True,
            ),
        ]
    )


@app.post(
    "/api/v1/extract",
    response_model=ExtractResponse,
    tags=["抽取"],
    summary="上传文档并抽取为 scenario_mini 结构",
)
async def extract(
    files: list[UploadFile] = File(
        ...,
        description="一个或多个 Word (.docx) / PDF (.pdf) / Excel (.xlsx) 文档，自动合并为一个 JSON",
    ),
    mode: ExtractMode = Form("rules", description="抽取模式：rules | llm | lora"),
    model_dir: str | None = Form(
        None,
        description="LoRA 模型目录（仅 mode=lora 时生效）",
    ),
    base_model: str | None = Form(
        None,
        description="LoRA 基座模型路径或 HuggingFace ID（仅 mode=lora 时生效）",
    ),
    save_output: bool = Form(
        False,
        description="是否将 parsed txt 与合并后的 scenario_mini output json 写入 data/ 目录",
    ),
    output_filename: str | None = Form(
        None,
        description="save_output=true 时的合并 JSON 文件名（默认 merged_时间戳_output.json）",
    ),
) -> ExtractResponse:
    lora_engine = getattr(app.state, "lora_engine", None)
    resolved_model_dir = Path(model_dir) if model_dir else LORA_MODEL_DIR
    resolved_base_model = base_model or LORA_BASE_MODEL

    if (
        mode == "lora"
        and lora_engine
        and lora_engine.model_dir == resolved_model_dir
        and lora_engine.base_model == resolved_base_model
    ):
        engine = lora_engine
    elif mode == "lora":
        engine = get_lora_engine(resolved_model_dir, base_model=resolved_base_model)
    else:
        engine = None

    return await extract_from_upload(
        files,
        mode,
        model_dir=resolved_model_dir if mode == "lora" else None,
        base_model=resolved_base_model if mode == "lora" else None,
        save_output=save_output,
        lora_engine=engine,
        output_filename=output_filename,
    )


@app.post(
    "/api/v1/extract/batch",
    response_model=BatchExtractResponse,
    tags=["抽取"],
    summary="批量上传并抽取为 scenario_mini（rules/lora，支持逐文件或合并返回）",
)
async def extract_batch(
    files: list[UploadFile] = File(
        ...,
        description="多个 Word (.docx) / PDF (.pdf) / Excel (.xlsx) 文档，单次最多 20 个",
    ),
    mode: BatchMode = Form("rules", description="批量抽取模式：rules | lora"),
    batch_style: BatchStyle = Form(
        "merged",
        description="返回方式：separate=逐文件；merged=合并为一个 JSON",
    ),
    model_dir: str | None = Form(
        None,
        description="LoRA 模型目录（仅 mode=lora 时生效）",
    ),
    base_model: str | None = Form(
        None,
        description="LoRA 基座模型（仅 mode=lora 时生效）",
    ),
    save_output: bool = Form(
        False,
        description="separate：逐文件写入 data/outputs/{文件名}_output.json；merged：写入单个合并 JSON",
    ),
    output_filename: str | None = Form(
        None,
        description="batch_style=merged 且 save_output=true 时的合并文件名（默认 batch_时间戳_output.json）",
    ),
) -> BatchExtractResponse:
    lora_engine = getattr(app.state, "lora_engine", None)
    resolved_model_dir = Path(model_dir) if model_dir else LORA_MODEL_DIR
    resolved_base_model = base_model or LORA_BASE_MODEL

    if mode == "lora":
        if (
            lora_engine
            and lora_engine.model_dir == resolved_model_dir
            and lora_engine.base_model == resolved_base_model
        ):
            engine = lora_engine
        else:
            engine = get_lora_engine(resolved_model_dir, base_model=resolved_base_model)
    else:
        engine = None

    return await batch_extract_from_upload(
        files,
        mode,
        batch_style,
        model_dir=resolved_model_dir if mode == "lora" else None,
        base_model=resolved_base_model if mode == "lora" else None,
        lora_engine=engine,
        save_output=save_output,
        output_filename=output_filename,
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(error=detail).model_dump(),
    )
