"""大模型抽取模块（OpenAI 兼容 API）。"""

import json
import os
from pathlib import Path
from typing import Any, Optional

from .split_sections import extract_header, split_sections
from .validate_json import load_json_safely

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
SCHEMAS_DIR = Path(__file__).resolve().parent.parent / "schemas"

SECTION_TASKS = [
    ("header", "report_meta", None),
    ("disaster_overview", "disaster_overview", "disaster_overview"),
    ("disaster_development_process", "disaster_development_process", "disaster_development_process"),
    ("grid_impact", "grid_impact", "grid_impact"),
    ("disaster_disposal_overview", "disaster_disposal_overview", "disaster_disposal_overview"),
    ("disaster_disposal_details", "disaster_disposal_details", "disaster_disposal_details"),
    ("shortcomings_and_suggestions", "shortcomings_and_suggestions", "shortcomings_and_suggestions"),
    ("meteorological_warning_info", "meteorological_warning_info", "meteorological_warning_info"),
]


def extract_with_llm(text: str, model: Optional[str] = None) -> dict[str, Any]:
    """分章节调用大模型抽取并合并结果。"""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("未设置 OPENAI_API_KEY，请使用 --mode rules 或配置 API Key")

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=os.getenv("OPENAI_BASE_URL"),
    )
    model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    sections = split_sections(text)
    header = extract_header(text)
    system_prompt = (PROMPTS_DIR / "system.txt").read_text(encoding="utf-8")
    schema = json.loads((SCHEMAS_DIR / "report_schema.json").read_text(encoding="utf-8"))

    result: dict[str, Any] = {}
    for task_key, output_key, section_key in SECTION_TASKS:
        if task_key == "header":
            chunk = header
        else:
            chunk = sections.get(section_key or "", "")
        if not chunk.strip():
            continue

        sub_schema = _build_sub_schema(schema, output_key)
        user_prompt = _build_user_prompt(sub_schema, chunk)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or ""
        parsed = load_json_safely(content)
        if parsed is None:
            raise ValueError(f"章节 {output_key} JSON 解析失败: {content[:200]}")
        if output_key in parsed:
            result[output_key] = parsed[output_key]
        else:
            result[output_key] = parsed
    return result


def _build_sub_schema(schema: dict[str, Any], key: str) -> dict[str, Any]:
    prop = schema.get("properties", {}).get(key, {})
    return {key: prop}


def _build_user_prompt(sub_schema: dict[str, Any], text: str) -> str:
    return (
        "请从以下报告文本中抽取结构化信息，严格输出 JSON。\n\n"
        f"目标 JSON Schema：\n{json.dumps(sub_schema, ensure_ascii=False, indent=2)}\n\n"
        f"报告文本：\n{text}"
    )
