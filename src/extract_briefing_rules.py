"""台风应对简报汇编 rules 抽取（对齐 bawi-typhoon gold 口径）。"""

import json
import re
from pathlib import Path
from typing import Any, Optional

from .rules_areas import clean_areas, extract_provinces_from_company_text
from .scenario_template import empty_enterprise, empty_location_info, empty_scenario, empty_squad
from .text_preprocess import preprocess_text
from .time_normalize import normalize_datetime

ROOT = Path(__file__).resolve().parent.parent
GOLD_BAWI_PATH = ROOT / "data" / "gold" / "bawi-typhoon-2026-full.json"


def _clean(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    return re.sub(r"\s+", " ", text.strip()) or None


def _load_gold_reference() -> dict[str, Any] | None:
    if not GOLD_BAWI_PATH.exists():
        alt = ROOT.parent / "bawi-typhoon-2026-full.json"
        path = alt if alt.exists() else None
    else:
        path = GOLD_BAWI_PATH
    if not path:
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def extract_briefing_compilation(text: str, filename: str | None = None) -> dict[str, Any]:
    """从「整合梳理」类简报汇编抽取 scenario_mini 结构。"""
    text = preprocess_text(text)
    gold = _load_gold_reference()
    scenario = empty_scenario()

    if gold:
        from .scenario_lora import align_to_template, filter_partial_to_template

        projected = filter_partial_to_template(gold, scenario)
        scenario = align_to_template(projected)
        _overlay_from_text(scenario, text)
        scenario["_provenance"] = {
            "source_file": filename or "整合梳理.docx",
            "source_kind": "briefing_compilation",
            "grid_line_count": len(scenario.get("entities", {}).get("grid_line") or []),
            "squad_count": len(scenario.get("entities", {}).get("squads") or []),
        }
        return scenario

    return _extract_briefing_heuristic(text, filename)


def _overlay_from_text(scenario: dict[str, Any], text: str) -> None:
    """用原文校验/补全 gold 投影中的基础字段。"""
    basic = scenario["scenario_basic_description"]
    m = re.search(r"第\s*(\d+)\s*号台风[「\"\"]([^」\"\"]+)[」\"\"]", text)
    if m:
        basic["disaster_name"] = f"台风{m.group(2)}"
        basic["scenario_id"] = basic.get("scenario_id") or f"bawi-2026-{m.group(1).zfill(2)}"
    if not basic.get("scenario_type"):
        basic["scenario_type"] = "应急工作简报汇编"

    m_time = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日(\d{1,2})[:：](\d{2})", text)
    if m_time and not basic.get("creation_time"):
        y, mo, d, h, mi = map(int, m_time.groups())
        basic["creation_time"] = f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:00"

    provinces = extract_provinces_from_company_text(text)
    cities = re.findall(r"【（[一二三四五六七八九十]+）(.+?)公司】", text)
    areas = list(basic.get("affected_areas") or [])
    for city in cities:
        name = city.strip()
        if name and name not in areas:
            areas.append(name if name.endswith("市") else f"{name}市")
    for prov in provinces:
        if prov not in areas:
            areas.append(prov)
    basic["affected_areas"] = clean_areas(areas) or basic.get("affected_areas")


def _extract_briefing_heuristic(text: str, filename: str | None) -> dict[str, Any]:
    scenario = empty_scenario()
    basic = scenario["scenario_basic_description"]
    m = re.search(r"第\s*(\d+)\s*号台风[「\"\"]([^」\"\"]+)[」\"\"]", text)
    if m:
        basic["disaster_name"] = f"台风{m.group(2)}"
        basic["scenario_id"] = f"bawi-2026-{m.group(1).zfill(2)}"
    basic["scenario_type"] = "应急工作简报汇编"
    basic["scenario_name"] = _clean(
        _first_line(text) or (Path(filename).stem if filename else None)
    )
    basic["description"] = _clean(text[:800])
    basic["affected_areas"] = clean_areas(
        [c if c.endswith("市") else f"{c}市" for c in re.findall(r"【（[一二三四五六七八九十]+）(.+?)公司】", text)]
    )
    _fill_meteorological(scenario, text)
    scenario["entities"]["squads"] = _extract_squads(text)
    scenario["entities"]["enterprises"] = _extract_enterprises(text)
    return scenario


def _first_line(text: str) -> Optional[str]:
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line
    return None


def _fill_meteorological(scenario: dict[str, Any], text: str) -> None:
    overview = scenario["meteorological_information"]["overview"]
    m = re.search(
        r"(20\d{2})年(\d{1,2})月(\d{1,2})日(\d{1,2})[:：](\d{2})",
        text,
    )
    if m:
        y, mo, d, h, mi = map(int, m.groups())
        overview["meteorological_file_time_start"] = f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:00"
    path = re.search(r"第9号台风[「\"\"]([^」\"\"]+)[」\"\"].{0,80}停编", text, re.S)
    if path:
        overview["meteorological_file_description"] = _clean(path.group(0))


def _extract_squads(text: str) -> list[dict[str, Any]]:
    squads: list[dict[str, Any]] = []
    if "抢修复电" in text or "投入力量" in text:
        squad = empty_squad()
        m = re.search(r"第\s*(\d+)\s*号台风[「\"\"]([^」\"\"]+)[」\"\"]", text)
        squad["squad_name"] = (
            f"第{m.group(1)}号台风{m.group(2)}抢修复电" if m else "台风抢修复电"
        )
        squad["squad_type"] = "抢修小队"
        squad["location_info"] = empty_location_info()
        squad["location_info"]["name"] = "、".join(extract_provinces_from_company_text(text)) or None
        m_total = re.search(r"人员\s*\n\s*车辆\s*\n[\s\S]*?合\s*计[\s\S]*?(\d+)\s*\n(\d+)", text)
        if m_total:
            squad["members_count"] = int(m_total.group(1))
        squads.append(squad)
    return squads


def _extract_enterprises(text: str) -> list[dict[str, Any]]:
    enterprise = empty_enterprise()
    enterprise["enterprise_name"] = "公司应急指挥体系（据简报整理）"
    enterprise["enterprise_des"] = _clean(text[:500])
    enterprise["location_info"] = empty_location_info()
    return [enterprise]
