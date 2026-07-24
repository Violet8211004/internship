"""scenario_mini.json 格式 LoRA 微调样本构建。"""

import json
from pathlib import Path
from typing import Any, Callable

from .document_type import detect_document_type
from .split_daily_report import extract_daily_appendix, extract_daily_header, split_daily_report
from .split_sections import extract_header, split_sections
from .split_work_log import split_work_log_body, split_work_log_phases

ROOT = Path(__file__).resolve().parent.parent
SYSTEM_PROMPT = (ROOT / "prompts" / "system_scenario.txt").read_text(encoding="utf-8")


def build_scenario_samples(parsed_text: str, scenario: dict[str, Any], filename: str = "") -> list[dict]:
    doc_type = detect_document_type(parsed_text, filename)
    if doc_type == "briefing_compilation":
        return _build_briefing_samples(parsed_text, scenario)
    if doc_type == "daily_report":
        return _build_daily_report_samples(parsed_text, scenario)
    if doc_type == "work_log":
        return _build_work_log_samples(parsed_text, scenario)
    return _build_repair_report_samples(parsed_text, scenario)


def _squads_for_section(section: str, chunk_text: str, squads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按 chunk 语义过滤小队，避免把全局值守力量贴到无关段落。"""
    if not squads:
        return []
    if section != "entities_squads":
        return squads

    selected: list[dict[str, Any]] = []
    text = chunk_text
    for squad in squads:
        name = squad.get("squad_name") or ""
        if "28021" in str(squad.get("members_count") or "") or "值守力量" in name:
            if "28021" in text or "值守" in text or "预警响应" in text:
                selected.append(squad)
            continue
        if "台风" in name and "台风" in text:
            selected.append(squad)
            continue
        if "泥石流" in text and ("泥石流" in name or "应急处置" in name or "救援" in name):
            selected.append(squad)
            continue
        if ("救援" in text or "处置" in text) and ("救援" in name or "处置" in name):
            selected.append(squad)
    return selected


def _grid_lines_for_training(grid_lines: list[dict[str, Any]], limit: int = 8) -> list[dict[str, Any]]:
    """训练标签中限制 grid_line 条数，避免超长 JSON。"""
    if not grid_lines:
        return []
    return grid_lines[:limit]


def _build_briefing_samples(parsed_text: str, scenario: dict[str, Any]) -> list[dict]:
    """简报汇编：按 scenario 各块拆分，grid_line 仅保留少量代表样本。"""
    basic = scenario.get("scenario_basic_description") or {}
    meteo = scenario.get("meteorological_information") or {}
    squads = scenario.get("entities", {}).get("squads", [])
    enterprises = scenario.get("entities", {}).get("enterprises", [])
    grid_lines = _grid_lines_for_training(scenario.get("entities", {}).get("grid_line", []), limit=5)

    chunks: list[tuple[str, dict[str, Any], str]] = []
    intro = parsed_text[:2500]
    if intro.strip() and basic:
        chunks.append(("scenario_basic_description", {"scenario_basic_description": basic}, intro))
    if "气象" in parsed_text or "预警" in parsed_text:
        meteo_text = _extract_briefing_section(parsed_text, ["气象", "预警", "台风"])
        if meteo_text.strip() and meteo:
            chunks.append(("meteorological_information", {"meteorological_information": meteo}, meteo_text))
    if squads:
        squad_text = _extract_briefing_section(parsed_text, ["队伍", "值守", "应急", "处置"])
        filtered = _squads_for_section("entities_squads", squad_text or intro, squads)
        if filtered:
            chunks.append(("entities_squads", {"entities": {"squads": filtered}}, squad_text or intro[:2000]))
    if enterprises:
        ent_text = _extract_briefing_section(parsed_text, ["企业", "用户", "供电"])
        if ent_text.strip():
            chunks.append(("entities_enterprises", {"entities": {"enterprises": enterprises}}, ent_text))
    if grid_lines:
        grid_text = _extract_briefing_section(parsed_text, ["线路", "停电", "故障", "电网"])
        if grid_text.strip():
            chunks.append(
                ("entities_grid_line", {"entities": {"grid_line": grid_lines}}, grid_text[:2000])
            )

    samples: list[dict] = []
    for section, payload, text in chunks:
        if not text.strip() or _payload_empty(payload):
            continue
        samples.append(_make_sample(text.strip(), payload, section))
    return samples


def _extract_briefing_section(text: str, keywords: list[str]) -> str:
    lines = text.splitlines()
    hits: list[str] = []
    for line in lines:
        if any(k in line for k in keywords):
            hits.append(line)
    return "\n".join(hits[:40])


def _make_sample(chunk: str, payload: dict[str, Any], section: str) -> dict:
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"请从以下文本中抽取 scenario_mini.json 对应字段，严格输出 JSON：\n\n{chunk}"
                ),
            },
            {"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "section": section,
    }


def _build_repair_report_samples(parsed_text: str, scenario: dict[str, Any]) -> list[dict]:
    header = extract_header(parsed_text)
    sections = split_sections(parsed_text)
    samples: list[dict] = []

    chunks: list[tuple[str, Callable[[], dict[str, Any]]]] = [
        (
            "scenario_basic_description",
            lambda: (
                header + "\n" + sections.get("disaster_overview", ""),
                {"scenario_basic_description": scenario.get("scenario_basic_description")},
            ),
        ),
        (
            "meteorological_information",
            lambda: (
                sections.get("meteorological_warning_info", ""),
                {"meteorological_information": scenario.get("meteorological_information")},
            ),
        ),
        (
            "entities_squads",
            lambda: (
                sections.get("disaster_disposal_details", ""),
                {
                    "entities": {
                        "squads": _squads_for_section(
                            "entities_squads",
                            sections.get("disaster_disposal_details", ""),
                            scenario.get("entities", {}).get("squads", []),
                        )
                    }
                },
            ),
        ),
        (
            "entities_enterprises",
            lambda: (
                header + "\n" + sections.get("disaster_disposal_overview", ""),
                {"entities": {"enterprises": scenario.get("entities", {}).get("enterprises", [])}},
            ),
        ),
        (
            "entities_grid",
            lambda: (
                sections.get("grid_impact", ""),
                {
                    "entities": {
                        "grid_facilities": scenario.get("entities", {}).get("grid_facilities", []),
                        "grid_line": scenario.get("entities", {}).get("grid_line", []),
                    }
                },
            ),
        ),
    ]

    for section, builder in chunks:
        text, payload = builder()
        if not text.strip():
            continue
        if _payload_empty(payload):
            continue
        samples.append(_make_sample(text.strip(), payload, section))
    return samples


def _build_daily_report_samples(parsed_text: str, scenario: dict[str, Any]) -> list[dict]:
    header = extract_daily_header(parsed_text)
    sections = split_daily_report(parsed_text)
    appendix = extract_daily_appendix(parsed_text)
    samples: list[dict] = []

    mapping = [
        (
            "scenario_basic_description",
            header + "\n" + sections.get("overview", "") + "\n" + sections.get("important_items", ""),
            {"scenario_basic_description": scenario.get("scenario_basic_description")},
        ),
        (
            "meteorological_information",
            sections.get("warning_response", ""),
            {"meteorological_information": scenario.get("meteorological_information")},
        ),
        (
            "entities_squads",
            sections.get("emergency_work", "") + "\n" + sections.get("disaster_response", ""),
            {
                "entities": {
                    "squads": _squads_for_section(
                        "entities_squads",
                        sections.get("emergency_work", "") + "\n" + sections.get("disaster_response", ""),
                        scenario.get("entities", {}).get("squads", []),
                    )
                }
            },
        ),
        (
            "entities_grid_line",
            sections.get("safety_grid", ""),
            {
                "entities": {
                    "grid_line": _grid_lines_for_training(
                        scenario.get("entities", {}).get("grid_line", [])
                    )
                }
            },
        ),
        (
            "entities_enterprises",
            header + "\n" + appendix[:1500],
            {"entities": {"enterprises": scenario.get("entities", {}).get("enterprises", [])}},
        ),
    ]

    for section, text, payload in mapping:
        if not text.strip() or _payload_empty(payload):
            continue
        samples.append(_make_sample(text.strip(), payload, section))
    return samples


def _build_work_log_samples(parsed_text: str, scenario: dict[str, Any]) -> list[dict]:
    preface, phases_text, appendix = split_work_log_body(parsed_text)
    samples: list[dict] = []

    if preface.strip():
        samples.append(
            _make_sample(
                preface.strip(),
                {"scenario_basic_description": scenario.get("scenario_basic_description")},
                "scenario_basic_description",
            )
        )

    phase_chunks = []
    for _, title, content in split_work_log_phases(phases_text):
        phase_chunks.append(f"{title}\n{content}")
    if phase_chunks:
        samples.append(
            _make_sample(
                "\n\n".join(phase_chunks[:2]),
                {"entities": {"squads": scenario.get("entities", {}).get("squads", [])}},
                "entities_squads",
            )
        )

    if appendix.strip():
        samples.append(
            _make_sample(
                appendix.strip(),
                {"entities": {"enterprises": scenario.get("entities", {}).get("enterprises", [])}},
                "entities_enterprises",
            )
        )
    return samples


def _payload_empty(payload: dict[str, Any]) -> bool:
    if not payload:
        return True
    for value in payload.values():
        if value is None:
            continue
        if isinstance(value, dict):
            if not _payload_empty(value):
                return False
        elif isinstance(value, list):
            if value:
                return False
        else:
            return False
    return True
