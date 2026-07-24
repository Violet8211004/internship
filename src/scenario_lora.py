"""LoRA 按 scenario_mini 分块推理与结果合并。"""

import json
from copy import deepcopy
from typing import Any, Optional

from .document_type import detect_document_type
from .finetune_scenario_data import SYSTEM_PROMPT
from .scenario_template import empty_scenario
from .split_daily_report import extract_daily_appendix, extract_daily_header, split_daily_report
from .split_sections import extract_header, split_sections
from .split_work_log import split_work_log_body, split_work_log_phases
from .validate_json import load_json_safely

SCENARIO_TASKS_DAILY = [
    ("scenario_basic_description", lambda h, s, a: f"{h}\n{s.get('overview','')}\n{s.get('important_items','')}"),
    ("meteorological_information", lambda h, s, a: s.get("warning_response", "")),
    ("entities_squads", lambda h, s, a: f"{s.get('emergency_work','')}\n{s.get('disaster_response','')}"),
    ("entities_grid_line", lambda h, s, a: s.get("safety_grid", "")),
    ("entities_enterprises", lambda h, s, a: f"{h}\n{a[:1500]}"),
]

SCENARIO_TASKS_REPORT = [
    ("scenario_basic_description", lambda h, s: f"{h}\n{s.get('disaster_overview','')}"),
    ("meteorological_information", lambda h, s: s.get("meteorological_warning_info", "")),
    ("entities_squads", lambda h, s: s.get("disaster_disposal_details", "")),
    ("entities_enterprises", lambda h, s: f"{h}\n{s.get('disaster_disposal_overview','')}"),
    ("entities_grid", lambda h, s: s.get("grid_impact", "")),
]

SCENARIO_TASKS_WORK_LOG = [
    ("scenario_basic_description", lambda preface, phases, appendix: preface),
    ("entities_squads", lambda preface, phases, appendix: phases),
    ("entities_enterprises", lambda preface, phases, appendix: appendix),
]


def get_scenario_chunks(text: str, filename: str | None = None) -> list[tuple[str, str]]:
    doc_type = detect_document_type(text, filename)
    chunks: list[tuple[str, str]] = []

    if doc_type == "daily_report":
        header = extract_daily_header(text)
        sections = split_daily_report(text)
        appendix = extract_daily_appendix(text)
        for section, fn in SCENARIO_TASKS_DAILY:
            chunk = fn(header, sections, appendix).strip()
            if chunk:
                chunks.append((section, chunk))
        return chunks

    if doc_type == "work_log":
        preface, phases_text, appendix = split_work_log_body(text)
        phase_text = "\n\n".join(
            f"{title}\n{content}" for _, title, content in split_work_log_phases(phases_text)
        )
        for section, fn in SCENARIO_TASKS_WORK_LOG:
            chunk = fn(preface, phase_text, appendix).strip()
            if chunk:
                chunks.append((section, chunk))
        return chunks

    header = extract_header(text)
    sections = split_sections(text)
    for section, fn in SCENARIO_TASKS_REPORT:
        chunk = fn(header, sections).strip()
        if chunk:
            chunks.append((section, chunk))
    return chunks


def _is_empty(value: Any) -> bool:
    return value in (None, [], {}, "")


def filter_partial_to_template(partial: dict[str, Any], template: dict[str, Any]) -> dict[str, Any]:
    """只保留与 scenario_mini 模板一致的字段。"""
    filtered: dict[str, Any] = {}
    for key, value in partial.items():
        if key not in template:
            continue
        tpl_val = template[key]
        if isinstance(tpl_val, dict) and isinstance(value, dict):
            nested = filter_partial_to_template(value, tpl_val)
            if not _is_empty(nested):
                filtered[key] = nested
        elif not _is_empty(value):
            filtered[key] = value
    return filtered


def _coalesce_into(base: dict[str, Any], overlay: dict[str, Any]) -> None:
    """将 overlay 中非空字段覆盖到 base。"""
    for key, value in overlay.items():
        if key not in base:
            continue
        if isinstance(value, dict) and isinstance(base[key], dict):
            _coalesce_into(base[key], value)
        elif isinstance(value, list):
            if value:
                base[key] = value
        elif not _is_empty(value):
            base[key] = value


def coalesce_scenario(primary: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    """优先采用 primary 的非空字段，其余用 fallback 补齐。"""
    result = deepcopy(fallback)
    _coalesce_into(result, filter_partial_to_template(primary, fallback))
    return result


def align_to_template(data: dict[str, Any], template: dict[str, Any] | None = None) -> dict[str, Any]:
    """输出严格符合 scenario_mini 顶层结构。"""
    template = template or empty_scenario()
    result = deepcopy(template)
    _coalesce_into(result, filter_partial_to_template(data, template))
    return result


def merge_scenario_partial(base: dict[str, Any], partial: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    partial = filter_partial_to_template(partial, base)
    for key, value in partial.items():
        if key == "entities" and isinstance(value, dict):
            entities = result.setdefault("entities", {})
            for sub_key, sub_val in value.items():
                if sub_key not in entities:
                    continue
                if isinstance(sub_val, list) and sub_val:
                    entities[sub_key] = sub_val
                elif not _is_empty(sub_val):
                    entities[sub_key] = sub_val
        elif isinstance(value, dict) and isinstance(result.get(key), dict):
            nested = deepcopy(result[key])
            _coalesce_into(nested, value)
            result[key] = nested
        elif not _is_empty(value):
            result[key] = value
    return result


def extract_with_lora_scenario(
    text: str,
    *,
    model: Any,
    tokenizer: Any,
    filename: str | None = None,
) -> dict[str, Any]:
    """分块推理并合并为完整 scenario_mini 结构。"""
    import torch

    scenario = empty_scenario()
    use_cuda = torch.cuda.is_available()
    device = model.device if hasattr(model, "device") else None

    for section, chunk in get_scenario_chunks(text, filename):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"请从以下文本中抽取 scenario_mini.json 对应字段，严格输出 JSON：\n\n{chunk}",
            },
        ]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, return_tensors="pt")
        if use_cuda and device is not None:
            inputs = {k: v.to(device) for k, v in inputs.items()}

        with torch.no_grad():
            output_ids = model.generate(
                **inputs,
                max_new_tokens=1536,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        generated = tokenizer.decode(
            output_ids[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True
        )
        parsed = load_json_safely(generated)
        if parsed:
            scenario = merge_scenario_partial(scenario, parsed)

    return align_to_template(scenario)


def section_hint_for_training(section: str) -> str:
    return section
