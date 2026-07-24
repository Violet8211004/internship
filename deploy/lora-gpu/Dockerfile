# syntax=docker/dockerfile:1
# 报告抽取服务 — GPU LoRA 完整版
#
# 构建上下文必须是仓库根目录 internship5.23/：
#   docker build -f report_extractor/deploy/lora-gpu/Dockerfile -t report-extractor:lora-gpu .
#
# 运行需 NVIDIA Container Toolkit + 驱动；LoRA 权重与基座模型建议挂载，不打进镜像。

FROM pytorch/pytorch:2.4.0-cuda12.1-cudnn9-runtime

LABEL org.opencontainers.image.title="report-extractor-lora-gpu"
LABEL org.opencontainers.image.description="电网文档信息抽取 API（rules + lora，GPU，scenario_mini）"
LABEL org.opencontainers.image.version="1.3.0"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_ENDPOINT=https://hf-mirror.com \
    HF_HUB_DISABLE_SYMLINKS_WARNING=1 \
    REPORT_EXTRACTOR_LORA_PRELOAD=1 \
    REPORT_EXTRACTOR_LORA_MODEL_DIR=/app/models/lora_scenario_extractor \
    REPORT_EXTRACTOR_CORS_ORIGINS=*

WORKDIR /app

COPY report_extractor/deploy/lora-gpu/requirements-gpu.txt /tmp/requirements-gpu.txt
RUN pip install --upgrade pip \
    && pip install -r /tmp/requirements-gpu.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

COPY report_extractor/api /app/api
COPY report_extractor/src /app/src
COPY report_extractor/prompts /app/prompts
COPY report_extractor/schemas /app/schemas
COPY report_extractor/run.py /app/run.py
COPY report_extractor/scripts /app/scripts

COPY scenario_mini.json /scenario_mini.json

RUN mkdir -p \
    /app/data/outputs \
    /app/data/parsed \
    /app/data/labels \
    /app/models/lora_scenario_extractor \
    /app/models/base_model \
    /root/.cache/huggingface

EXPOSE 8000

# 预加载 LoRA 时启动较慢
HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5)"

# GPU 推理必须单 worker，避免重复占满显存
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--timeout-keep-alive", "300"]
