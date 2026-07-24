# syntax=docker/dockerfile:1
# 报告抽取服务 — rules 先上线（CPU）
#
# 构建上下文必须是仓库根目录 internship5.23/：
#   docker build -f report_extractor/deploy/rules-first/Dockerfile -t report-extractor:rules .

FROM python:3.11-slim

LABEL org.opencontainers.image.title="report-extractor-rules"
LABEL org.opencontainers.image.description="电网文档信息抽取 API（rules 模式优先，CPU）"
LABEL org.opencontainers.image.version="1.3.0"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    REPORT_EXTRACTOR_CORS_ORIGINS=*

WORKDIR /app

# 国内构建可改用清华源；外网环境可去掉 -i 参数
COPY report_extractor/deploy/rules-first/requirements-rules.txt /tmp/requirements-rules.txt
RUN pip install --upgrade pip \
    && pip install -r /tmp/requirements-rules.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 只拷贝运行 API / rules 所需代码，避免把 .venv、models、大数据打进镜像
COPY report_extractor/api /app/api
COPY report_extractor/src /app/src
COPY report_extractor/prompts /app/prompts
COPY report_extractor/schemas /app/schemas
COPY report_extractor/run.py /app/run.py

# scenario_mini 位于仓库根目录；代码中路径为 report_extractor 的上一级
COPY scenario_mini.json /scenario_mini.json

RUN mkdir -p /app/data/outputs /app/data/parsed /app/data/labels

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

# rules 模式可用多 worker；LoRA 请勿在本镜像中启用 PRELOAD
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
