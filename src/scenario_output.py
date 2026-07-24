"""统一抽取入口：所有模式均输出 scenario_mini.json 结构。"""

from pathlib import Path
from typing import Any, Literal, Optional

from .document_type import detect_document_type
from .extract_daily_report_rules import extract_daily_report
from .extract_rules import extract_all as extract_with_rules
from .extract_work_log_rules import extract_work_log
from .extract_with_llm import extract_with_llm
from .extract_with_lora import DEFAULT_MODEL_DIR, extract_with_lora, load_lora_model
from .scenario_lora import coalesce_scenario, extract_with_lora_scenario
from .scenario_mapper import map_report_to_scenario, map_work_log_to_scenario

ExtractMode = Literal["rules", "llm", "lora"]


def to_scenario_output(result: dict[str, Any], doc_type: str) -> dict[str, Any]:
    """将内部 report/work_log 结构转为 scenario_mini 结构。"""
    if "scenario_basic_description" in result:
        return result
    if result.get("document_type") == "work_log" or doc_type == "work_log":
        return map_work_log_to_scenario(result)
    return map_report_to_scenario(result)


def extract_to_scenario(
    text: str,
    mode: ExtractMode = "rules",
    *,
    filename: str | None = None,
    model_dir: Path | None = None,
    base_model: str | None = None,
    lora_model: Any = None,
    lora_tokenizer: Any = None,
) -> dict[str, Any]:
    """按模式抽取文档，统一返回 scenario_mini.json 结构。"""
    doc_type = detect_document_type(text, filename)

    if mode == "rules":
        return extract_with_rules(text, filename=filename)

    if doc_type == "daily_report" and mode == "llm":
        return extract_daily_report(text)

    if mode == "llm":
        if doc_type == "work_log":
            return map_work_log_to_scenario(extract_work_log(text))
        return map_report_to_scenario(extract_with_llm(text))

    if mode == "lora":
        if lora_model is None or lora_tokenizer is None:
            lora_model, lora_tokenizer = load_lora_model(model_dir or DEFAULT_MODEL_DIR, base_model)
        lora_result = extract_with_lora_scenario(
            text,
            model=lora_model,
            tokenizer=lora_tokenizer,
            filename=filename,
        )
        rules_result = extract_with_rules(text, filename=filename)
        return coalesce_scenario(lora_result, rules_result)

    raise ValueError(f"不支持的抽取模式: {mode}")
