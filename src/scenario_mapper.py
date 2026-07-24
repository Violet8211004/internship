"""将内部抽取结果映射为 scenario_mini.json 格式（仅填原文有据字段）。"""

import re
from typing import Any, Optional

from .rules_areas import clean_areas as _clean_areas_impl
from .scenario_template import (
    empty_enterprise,
    empty_equipment_item,
    empty_location_info,
    empty_scenario,
    empty_squad,
)


def map_report_to_scenario(data: dict[str, Any]) -> dict[str, Any]:
    scenario = empty_scenario()
    meta = data.get("report_meta") or {}
    overview = data.get("disaster_overview") or {}
    timeline = data.get("disaster_development_process") or []
    warning = data.get("meteorological_warning_info") or {}
    disposal = data.get("disaster_disposal_overview") or {}
    actions = data.get("disaster_disposal_details") or []

    basic = scenario["scenario_basic_description"]
    basic["scenario_id"] = meta.get("scenario_id")
    basic["scenario_name"] = meta.get("report_name")
    basic["description"] = overview.get("summary")
    basic["creation_time"] = _date_to_iso(meta.get("report_date"))
    basic["scenario_type"] = None
    basic["disaster_name"] = overview.get("disaster_name")
    basic["disaster_type"] = overview.get("disaster_type")
    basic["affected_areas"] = _clean_areas(overview.get("affected_areas") or [])
    basic["creator"] = meta.get("compilation_unit") or meta.get("responsible_unit")
    basic["version"] = meta.get("version")

    start_time, end_time = _timeline_bounds(timeline)
    basic["disaster_start_time"] = start_time
    basic["disaster_end_time"] = end_time
    basic["simulation_start_time"] = start_time
    basic["simulation_end_time"] = end_time

    _fill_meteorological_overview(scenario, warning)
    scenario["entities"]["squads"] = [_action_to_squad(action) for action in actions]

    enterprise = _build_enterprise_from_report(meta, disposal)
    if _has_any_value(enterprise, skip_keys={"subordinate_squads", "prepared_resources", "equipment"}):
        scenario["entities"]["enterprises"] = [enterprise]

    return scenario


def map_work_log_to_scenario(data: dict[str, Any]) -> dict[str, Any]:
    scenario = empty_scenario()
    meta = data.get("log_meta") or {}
    summary = data.get("disaster_summary") or {}
    phases = data.get("phases") or []

    basic = scenario["scenario_basic_description"]
    basic["scenario_id"] = meta.get("log_id")
    basic["scenario_name"] = meta.get("log_title")
    basic["description"] = summary.get("summary")
    basic["creation_time"] = _date_to_iso(meta.get("archive_date"))
    basic["scenario_type"] = None
    basic["disaster_name"] = summary.get("disaster_name")
    basic["disaster_type"] = summary.get("disaster_type")
    basic["affected_areas"] = []
    basic["creator"] = meta.get("recording_unit") or meta.get("organization")
    basic["version"] = None
    basic["disaster_start_time"] = _date_to_iso(meta.get("log_period_start"))
    basic["disaster_end_time"] = _date_to_iso(meta.get("log_period_end"), end_of_day=True)
    basic["simulation_start_time"] = basic["disaster_start_time"]
    basic["simulation_end_time"] = basic["disaster_end_time"]

    squads: list[dict[str, Any]] = []
    for phase in phases:
        for entry in phase.get("entries") or []:
            if entry.get("is_daily_summary"):
                continue
            squad = _work_log_entry_to_squad(entry)
            if squad:
                squads.append(squad)
    scenario["entities"]["squads"] = squads

    enterprise = empty_enterprise()
    enterprise["enterprise_name"] = meta.get("organization")
    enterprise["enterprise_des"] = summary.get("summary")
    if enterprise["enterprise_name"]:
        scenario["entities"]["enterprises"] = [enterprise]

    return scenario


def _fill_meteorological_overview(scenario: dict[str, Any], warning: dict[str, Any]) -> None:
    overview = scenario["meteorological_information"]["overview"]
    nodes = warning.get("warning_nodes") or []
    times = [n.get("time") for n in nodes if n.get("time")]

    overview["meteorological_file_count"] = None
    overview["meteorological_file_span"] = None
    overview["meteorological_file_time_start"] = times[0] if times else None
    overview["meteorological_file_time_end"] = times[-1] if times else None
    overview["meteorological_file_coverage"] = _clean_areas(warning.get("coverage_areas") or [])
    agency = warning.get("agency_source")
    overview["meteorological_file_description"] = agency if _looks_like_agency(agency) else None


def _looks_like_agency(text: Optional[str]) -> bool:
    if not text:
        return False
    keywords = ("气象台", "气象局", "防指", "防汛", "地震局", "应急", "政府", "国家电网")
    return any(k in text for k in keywords)


def _action_to_squad(action: dict[str, Any]) -> dict[str, Any]:
    squad = empty_squad()
    squad["squad_name"] = action.get("action_title") or action.get("squad_name")
    squad["members_count"] = action.get("members_count")
    squad["squad_type"] = _infer_squad_type(action.get("squad_name") or action.get("action_title") or "")
    squad["squad_affiliation"] = _extract_affiliation(action.get("squad_name"))

    location = empty_location_info()
    location["name"] = action.get("execution_location")
    squad["location_info"] = location
    squad["equipment_inventory_info"] = []
    squad["material_inventory_info"] = []
    return squad


def _work_log_entry_to_squad(entry: dict[str, Any]) -> Optional[dict[str, Any]]:
    if not any([entry.get("title"), entry.get("personnel_deployed"), entry.get("content")]):
        return None

    squad = empty_squad()
    squad["squad_name"] = entry.get("title")
    squad["members_count"] = _extract_member_count(entry.get("personnel_deployed"))
    squad["squad_type"] = _infer_squad_type(
        (entry.get("title") or "") + (entry.get("personnel_deployed") or "")
    )
    squad["squad_affiliation"] = _extract_affiliation(entry.get("personnel_deployed"))
    squad["location_info"] = empty_location_info()
    squad["equipment_inventory_info"] = _parse_equipment_line(entry.get("equipment_deployed"))
    squad["material_inventory_info"] = []
    return squad


def _build_enterprise_from_report(meta: dict[str, Any], disposal: dict[str, Any]) -> dict[str, Any]:
    enterprise = empty_enterprise()
    enterprise["enterprise_name"] = meta.get("compilation_unit") or meta.get("responsible_unit")
    enterprise["enterprise_des"] = disposal.get("disposal_summary_statement")
    enterprise["location_info"] = empty_location_info()
    enterprise["location_info"]["name"] = meta.get("responsible_unit")
    return enterprise


def _timeline_bounds(timeline: list[dict[str, Any]]) -> tuple[Optional[str], Optional[str]]:
    starts = [item.get("start_time") for item in timeline if item.get("start_time")]
    ends = [item.get("end_time") for item in timeline if item.get("end_time")]
    return (starts[0] if starts else None, ends[-1] if ends else None)


def _date_to_iso(value: Optional[str], *, end_of_day: bool = False) -> Optional[str]:
    if not value:
        return None
    if "T" in value:
        return value
    suffix = "T23:59:59" if end_of_day else "T00:00:00"
    return f"{value}{suffix}"


def _clean_areas(areas: list[str]) -> list[str]:
    return _clean_areas_impl(areas)


def _infer_squad_type(text: str) -> Optional[str]:
    if not text:
        return None
    if "勘灾" in text or "勘查" in text or "巡线" in text:
        return "堪灾小队"
    if "通信" in text:
        return "通信保障小队"
    if "通路" in text or "道路" in text:
        return "通路小队"
    if "照明" in text:
        return "照明小队"
    if "保电" in text or "营销" in text or "发电车" in text:
        return "保电小队"
    if "物资" in text:
        return "物资保障小队"
    if "抢修" in text or "运检" in text or "支援" in text:
        return "抢修小队"
    return None


def _extract_affiliation(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    m = re.search(
        r"([\u4e00-\u9fa5]{2,20}(?:供电公司|电业局|电网|电力公司)[\u4e00-\u9fa5]{0,10})",
        text,
    )
    return m.group(1).strip() if m else None


def _extract_member_count(text: Optional[str]) -> Optional[int]:
    if not text:
        return None
    nums = [int(n) for n in re.findall(r"(\d+)\s*人", text)]
    if nums:
        return max(nums)
    return None


def _parse_equipment_line(text: Optional[str]) -> list[dict[str, Any]]:
    if not text:
        return []
    items: list[dict[str, Any]] = []
    for part in re.split(r"[、,，;；]", text):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(.+?)(\d+)\s*(台|辆|套|部|架|米|公里|km|人)?$", part)
        if not m:
            continue
        item = empty_equipment_item()
        item["name"] = m.group(1).strip()
        item["quantity"] = int(m.group(2))
        item["unit"] = m.group(3) or None
        items.append(item)
    return items


def _has_any_value(obj: dict[str, Any], skip_keys: set[str] | None = None) -> bool:
    skip = skip_keys or set()
    for key, value in obj.items():
        if key in skip:
            continue
        if value not in (None, "", [], {}):
            return True
    return False
