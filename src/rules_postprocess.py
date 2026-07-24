"""rules 抽取结果的后处理与一致性修正。"""

import re
from typing import Any, Optional

from .rules_areas import clean_areas
from .time_normalize import is_valid_iso_datetime


def postprocess_scenario(scenario: dict[str, Any], source_text: str = "") -> dict[str, Any]:
    """对 scenario_mini 结构的 rules 输出做统一后处理。"""
    basic = scenario.get("scenario_basic_description")
    if isinstance(basic, dict):
        _postprocess_basic(basic, source_text)

    meteo = scenario.get("meteorological_information")
    if isinstance(meteo, dict):
        overview = meteo.get("overview")
        if isinstance(overview, dict):
            coverage = overview.get("meteorological_file_coverage")
            if isinstance(coverage, list):
                overview["meteorological_file_coverage"] = clean_areas(coverage)
            for key in (
                "meteorological_file_time_start",
                "meteorological_file_time_end",
            ):
                if not is_valid_iso_datetime(overview.get(key)):
                    overview[key] = None

    entities = scenario.get("entities")
    if isinstance(entities, dict):
        squads = entities.get("squads")
        if isinstance(squads, list):
            entities["squads"] = _dedupe_squads(squads)

    return scenario


def _postprocess_basic(basic: dict[str, Any], source_text: str) -> None:
    areas = basic.get("affected_areas")
    if isinstance(areas, list):
        basic["affected_areas"] = clean_areas(areas)

    for key in (
        "creation_time",
        "simulation_start_time",
        "simulation_end_time",
        "disaster_start_time",
        "disaster_end_time",
    ):
        if not is_valid_iso_datetime(basic.get(key)):
            basic[key] = None

    name = basic.get("disaster_name")
    if name and source_text and not _disaster_name_supported(name, source_text):
        basic["disaster_name"] = _recover_disaster_name(source_text) or name

    desc = basic.get("description")
    if isinstance(desc, str) and len(desc) > 4000:
        basic["description"] = desc[:4000].rstrip() + "…"


def _disaster_name_supported(name: str, source_text: str) -> bool:
    core = re.sub(r"\s+", "", name)
    flat = re.sub(r"\s+", "", source_text)
    if core in flat:
        return True
    if "台风" in core:
        m = re.search(r"台风[“\"\"]?([^”\"\"]+)[”\"\"]?", core)
        if m and m.group(1) in flat:
            return True
    return False


def _recover_disaster_name(text: str) -> Optional[str]:
    if "汶川" in text and "地震" in text:
        return "汶川8.0级特大地震"
    m = re.search(r"台风[“\"\"]([^”\"\"]+)[”\"\"]", text)
    if m:
        return f"台风{m.group(1)}"
    m = re.search(r"[\"\"']?([^\"\"'\n]{2,24}泥石流)[\"\"']?", text)
    if m:
        return m.group(1).strip()
    m = re.search(r"(\d+[·\.]\d+).{0,16}(特大暴雨|洪涝)", text)
    if m:
        return f"{m.group(1)}{m.group(2)}"
    return None


def _dedupe_squads(squads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for squad in squads:
        if not isinstance(squad, dict):
            continue
        key = (squad.get("squad_name") or "", squad.get("squad_type") or "")
        if key in seen:
            continue
        seen.add(key)
        result.append(squad)
    return result
