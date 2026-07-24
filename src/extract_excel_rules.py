"""Excel 灾损明细 rules 抽取，映射为 scenario_mini 结构。"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .parse_excel import parse_excel
from .scenario_template import empty_grid_line, empty_location_info, empty_scenario, empty_squad
from .time_normalize import normalize_datetime

DEFAULT_YEAR = 2026
PROVINCE_HINTS = {
    "fj": "福建省",
    "ln": "辽宁省",
    "sh": "上海市",
}


def extract_excel_damage(file_path: str | Path) -> dict[str, Any]:
    """从灾损明细 xlsx 抽取 scenario_mini 结构。"""
    parsed = parse_excel(file_path)
    scenario = empty_scenario()
    basic = scenario["scenario_basic_description"]
    filename = parsed["filename"]

    basic["scenario_type"] = basic.get("scenario_type") or "灾损明细台账"
    basic["disaster_name"] = basic.get("disaster_name") or _infer_disaster_name(filename)
    basic["disaster_type"] = basic.get("disaster_type") or "台风"
    basic["description"] = parsed["text_summary"]

    province = _infer_province(filename, parsed["damage_details"])
    if province:
        areas = list(basic.get("affected_areas") or [])
        if province not in areas:
            areas.append(province)
        basic["affected_areas"] = areas

    grid_lines = rows_to_grid_lines(parsed["damage_details"], source_file=filename)
    squads = rows_to_squads(parsed["repair_forces"], source_file=filename)

    scenario["entities"]["grid_line"] = grid_lines
    if squads:
        scenario["entities"]["squads"] = squads

    scenario["_provenance"] = {
        "source_file": filename,
        "source_kind": "damage_excel",
        "grid_line_count": len(grid_lines),
        "squad_count": len(squads),
    }
    return scenario


def rows_to_grid_lines(rows: list[dict[str, Any]], *, source_file: str) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        device_name = _clean(row.get("设备名称"))
        if not device_name:
            continue

        line = empty_grid_line()
        line["grid_line_id"] = f"LINE_XL_{source_file[:2].upper()}_{idx:04d}"
        line["grid_line_name"] = device_name
        line["grid_line_type"] = _map_line_type(row.get("设备类型"))
        line["voltage_level"] = _normalize_voltage(row.get("电压等级"))
        line["location_info"] = empty_location_info()
        loc_name = _clean(row.get("所属县") or row.get("所属地市") or row.get("单位名称"))
        line["location_info"]["name"] = loc_name

        fault_time = parse_excel_datetime(row.get("故障时间"))
        restore_time = parse_excel_datetime(row.get("复电时间"))
        reason = _clean(row.get("故障原因")) or "台风"
        users = row.get("停电用户数")
        transformers = row.get("停电配变数")
        description_parts = [f"{reason}造成线路故障"]
        if transformers not in (None, ""):
            description_parts.append(f"停电配变{transformers}台")
        if users not in (None, ""):
            description_parts.append(f"影响用户{users}户")
        if restore_time:
            description_parts.append(f"复电时间{restore_time}")

        line["fault_records"] = [
            {
                "fault_type": "fault",
                "fault_name": f"故障-{reason}",
                "fault_description": "，".join(description_parts),
                "fault_time": fault_time,
                "fault_location": {
                    "name": f"{device_name}故障段",
                    "coordinates": None,
                },
            }
        ]
        lines.append(line)
    return lines


def rows_to_squads(rows: list[dict[str, Any]], *, source_file: str) -> list[dict[str, Any]]:
    squads: list[dict[str, Any]] = []
    for row in rows:
        unit = _clean(row.get("单位名称"))
        if not unit:
            continue
        squad = empty_squad()
        squad["squad_name"] = f"{unit}抢修力量（Excel台账）"
        squad["squad_type"] = "抢修小队"
        squad["squad_affiliation"] = unit
        squad["location_info"] = empty_location_info()
        squad["location_info"]["name"] = unit
        members = _to_int(row.get("投入人员（人次）") or row.get("投入人员"))
        if members is not None:
            squad["members_count"] = members
        squads.append(squad)
    return squads


def parse_excel_datetime(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M:%S")
    text = str(value).strip()
    if not text:
        return None

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
    ):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue

    normalized = normalize_datetime(text, DEFAULT_YEAR)
    if normalized:
        return normalized
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return f"{text}T00:00:00"
    return None


def _infer_disaster_name(filename: str) -> str:
    if "巴威" in filename or "灾损明细" in filename:
        return "台风巴威"
    return "灾损明细"


def _infer_province(filename: str, rows: list[dict[str, Any]]) -> str | None:
    lower = filename.lower()
    for key, province in PROVINCE_HINTS.items():
        if f"-{key}." in lower or f"_{key}." in lower or filename.endswith(f"{key}.xlsx"):
            return province
    for row in rows[:5]:
        unit = _clean(row.get("单位名称")) or ""
        if "福建" in unit:
            return "福建省"
        if "辽宁" in unit or "沈阳" in unit or "大连" in unit:
            return "辽宁省"
        if "上海" in unit:
            return "上海市"
    return None


def _normalize_voltage(value: Any) -> str | None:
    text = _clean(value)
    if not text:
        return None
    if text.lower().endswith("kv"):
        return text if text.lower().endswith("kv") else text
    match = re.search(r"(\d+)\s*(?:kV|kv|千伏)?", text)
    if match:
        return f"{match.group(1)}kV"
    return text


def _map_line_type(value: Any) -> str:
    text = _clean(value) or ""
    if "配电" in text or "台区" in text or "10kV" in text or "0.4kV" in text:
        return "distribution_line"
    if "输电" in text or "220kV" in text or "110kV" in text or "500kV" in text:
        return "transmission_line"
    return "transmission_line"


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value).strip())
    return text or None


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", "")))
    except ValueError:
        return None
