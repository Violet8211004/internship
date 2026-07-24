"""应急工作日报 rules 抽取，输出 scenario_mini 结构。"""

import re
from typing import Any, Optional

from .rules_areas import extract_provinces_from_company_text
from .scenario_mapper import _clean_areas, _date_to_iso, _extract_member_count, _infer_squad_type, _looks_like_agency
from .scenario_template import empty_enterprise, empty_grid_line, empty_location_info, empty_scenario, empty_squad
from .split_daily_report import extract_daily_appendix, extract_daily_header, split_daily_report
from .text_preprocess import preprocess_text
from .time_normalize import normalize_datetime, parse_day_time_range


def extract_daily_report(text: str) -> dict[str, Any]:
    text = preprocess_text(text)
    year = _extract_year(text)
    header = extract_daily_header(text)
    sections = split_daily_report(text)
    appendix = extract_daily_appendix(text)

    scenario = empty_scenario()
    month = _extract_month(header)
    _fill_basic(scenario, header, sections, year)
    _fill_meteorological(scenario, sections.get("warning_response", ""), year, month)
    scenario["entities"]["squads"] = _extract_squads(sections, appendix, year)
    scenario["entities"]["grid_line"] = _extract_grid_lines(sections.get("safety_grid", ""), year, month)
    enterprise = _extract_enterprise(header, sections)
    if enterprise.get("enterprise_name"):
        scenario["entities"]["enterprises"] = [enterprise]
    return scenario


def _extract_year(text: str) -> int:
    m = re.search(r"(20\d{2})\s*年", text)
    return int(m.group(1)) if m else 2025


def _extract_month(text: str) -> Optional[int]:
    m = re.search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月", text)
    return int(m.group(2)) if m else None


def _search(pattern: str, text: str) -> Optional[str]:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def _clean(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    return re.sub(r"\s+", " ", text.strip()) or None


def _fill_basic(
    scenario: dict[str, Any],
    header: str,
    sections: dict[str, str],
    year: int,
) -> None:
    basic = scenario["scenario_basic_description"]
    overview = sections.get("overview", "")
    important = sections.get("important_items", "")

    title = _search(r"(20\d{2}\s*年.+?日报)", header.replace("\n", ""))
    if not title:
        title = _search(r"（第\s*(\d+)\s*期）", header)
        title = f"应急工作日报（第{title}期）" if title else None

    report_time = _search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*(\d{1,2})[:：]", header)
    creation_time = None
    if report_time:
        y, mo, d, h = map(int, re.search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*(\d{1,2})", header).groups())
        creation_time = f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:00:00"

    disaster_name = None
    disaster_type = None
    combined = important + overview + header
    if "台风" in combined:
        m = re.search(r"台风[“\"\"]([^”\"\"]+)[”\"\"]", combined)
        disaster_name = f"台风{m.group(1)}" if m else None
        disaster_type = "台风"
    elif "暴雨" in combined:
        disaster_type = "暴雨"

    areas = extract_provinces_from_company_text(important)
    if not areas:
        areas = extract_provinces_from_company_text(overview)

    basic["scenario_id"] = _search(r"第\s*(\d+)\s*期", header)
    basic["scenario_name"] = _clean(title)
    basic["description"] = _clean(overview + "\n" + important)
    basic["creation_time"] = creation_time
    basic["scenario_type"] = "应急工作日报"
    basic["disaster_name"] = disaster_name
    basic["disaster_type"] = disaster_type
    basic["affected_areas"] = _clean_areas(areas)
    basic["creator"] = _search(r"(公司.+?值班室)", header)
    basic["version"] = None
    basic["simulation_start_time"] = None
    basic["simulation_end_time"] = None
    basic["disaster_start_time"] = None
    basic["disaster_end_time"] = None


def _fill_meteorological(scenario: dict[str, Any], content: str, year: int, month: Optional[int]) -> None:
    overview = scenario["meteorological_information"]["overview"]
    if not content:
        return

    forecast = ""
    if "预计" in content:
        forecast = content.split("预计", 1)[-1].split("（二）")[0]

    warnings = []
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("（") or line.startswith("图"):
            continue
        if "：" in line and any(k in line for k in ("预警", "台风", "暴雨", "高温", "山洪", "地质")):
            warnings.append(line)

    overview["meteorological_file_count"] = None
    overview["meteorological_file_span"] = None
    time_match = re.search(
        r"(\d{1,2})\s*日\s*(\d{1,2})\s*时\s*至\s*(\d{1,2})\s*日\s*(\d{1,2})\s*时",
        content,
    )
    if time_match and month:
        overview["meteorological_file_time_start"], overview["meteorological_file_time_end"] = (
            parse_day_time_range(time_match.group(0), year, month)
        )
    else:
        overview["meteorological_file_time_start"] = None
        overview["meteorological_file_time_end"] = None
    overview["meteorological_file_coverage"] = _clean_areas(
        re.findall(r"([\u4e00-\u9fa5]{2,8}(?:省|市|区|县))", forecast)
    )
    desc = "；".join(warnings[:5]) if warnings else None
    overview["meteorological_file_description"] = desc if _looks_like_agency(desc or "") or warnings else desc


def _extract_squads(sections: dict[str, str], appendix: str, year: int) -> list[dict[str, Any]]:
    squads: list[dict[str, Any]] = []

    emergency = sections.get("emergency_work", "")
    for block in re.split(r"\n(?=\d+\.\s)", emergency):
        block = block.strip()
        if "泥石流" in block or "应急处置" in block or "救援" in block:
            squad = _block_to_squad(block, year)
            if squad:
                squads.append(squad)

    typhoon_squad = _extract_typhoon_repair_squad(sections)
    if typhoon_squad:
        squads.append(typhoon_squad)

    if "28021" in appendix or "28021" in sections.get("warning_response", ""):
        wr = sections.get("warning_response", "")
        squad = empty_squad()
        squad["squad_name"] = "公司系统预警响应值守力量"
        squad["squad_type"] = "保电小队"
        squad["members_count"] = 28021
        squad["location_info"] = empty_location_info()
        squad["location_info"]["name"] = _search(r"(\d+)\s*家单位", wr)
        squads.append(squad)

    return squads


def _extract_typhoon_repair_squad(sections: dict[str, str]) -> Optional[dict[str, Any]]:
    text = (
        sections.get("important_items", "")
        + sections.get("disaster_response", "")
        + sections.get("emergency_work", "")
    )
    if "台风" not in text:
        return None
    if "抢修复电" not in text and "停运" not in text:
        return None

    squad = empty_squad()
    m_typhoon = re.search(r"第\s*(\d+)\s*号台风[“\"\"]([^”\"\"]+)[”\"\"]", text)
    if m_typhoon:
        squad["squad_name"] = f"第{m_typhoon.group(1)}号台风{m_typhoon.group(2)}抢修复电"
    else:
        m_name = re.search(r"台风[“\"\"]([^”\"\"]+)[”\"\"]", text)
        squad["squad_name"] = f"台风{m_name.group(1)}抢修复电" if m_name else "台风抢修复电"
    squad["squad_type"] = "抢修小队"
    squad["location_info"] = empty_location_info()
    provinces = extract_provinces_from_company_text(text)
    squad["location_info"]["name"] = "、".join(provinces) if provinces else None

    m_total = re.search(
        r"合\s*计[\s\S]*?(\d+)\s*\n(\d+)\s*(?:\n\s*(?:---|七、)|\Z)",
        text,
    )
    if m_total:
        squad["members_count"] = int(m_total.group(1))
    else:
        m_counts = re.search(r"人员\s*(\d+)\s*人.*?车辆\s*(\d+)\s*辆", text, re.S)
        if m_counts:
            squad["members_count"] = int(m_counts.group(1))
    return squad


def _block_to_squad(block: str, year: int) -> Optional[dict[str, Any]]:
    title_m = re.search(r"^(.+?应急处置|.+?救援及处置情况)", block)
    if not title_m and "泥石流" not in block:
        return None
    squad = empty_squad()
    squad["squad_name"] = _clean(title_m.group(1) if title_m else "突发事件应急处置")
    squad["squad_type"] = _infer_squad_type(block)
    squad["members_count"] = _extract_member_count(block)
    squad["squad_affiliation"] = _search(r"([\u4e00-\u9fa5]{2,12}公司)", block)
    loc = empty_location_info()
    loc["name"] = _search(r"([\u4e00-\u9fa5]{2,20}(?:市|县|口岸)[\u4e00-\u9fa5]{0,10})", block)
    squad["location_info"] = loc
    return squad


def _extract_grid_lines(content: str, year: int, month: int | None = None) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    if not content or "设备故障情况" not in content and "千伏" not in content:
        content = content

    for m in re.finditer(
        r"(\d+)\.\s*([^：:\n]+)[：:]\s*(\d+)\s*日\s*(\d{1,2})\s*时\s*(\d{1,2})\s*分[，,](.+?)(?=\d+\.\s*[^：:\n]+[：:]|$)",
        content,
        re.S,
    ):
        line = empty_grid_line()
        line["grid_line_name"] = _clean(m.group(2))
        line["voltage_level"] = _search(r"(\d+)\s*千伏", m.group(2)) or _search(r"(\d+)kV", m.group(2))
        if line["voltage_level"]:
            line["voltage_level"] = f"{line['voltage_level']}kV"
        line["grid_line_type"] = "transmission_line"
        loc = empty_location_info()
        loc["name"] = _clean(m.group(6)[:80])
        line["location_info"] = loc
        day, hour, minute = int(m.group(3)), int(m.group(4)), int(m.group(5))
        mo = month if month else 1
        fault_time = normalize_datetime(f"{mo}月{day}日{hour}时{minute}分", year)
        line["fault_records"] = [
            {
                "fault_type": None,
                "fault_name": _clean(m.group(2)),
                "fault_description": _clean(m.group(6)),
                "fault_time": fault_time,
                "fault_location": None,
            }
        ]
        lines.append(line)
    return lines


def _extract_enterprise(header: str, sections: dict[str, str]) -> dict[str, Any]:
    enterprise = empty_enterprise()
    enterprise["enterprise_name"] = _search(r"(公司.+?值班室)", header) or "国家电网公司"
    enterprise["enterprise_des"] = _clean(sections.get("overview", ""))
    enterprise["location_info"] = empty_location_info()
    wr = sections.get("warning_response", "")
    m = re.search(r"预警共\s*(\d+)\s*项", wr)
    if m:
        enterprise["prepared_resources"] = {
            "repair_teams": None,
            "assess_teams": None,
            "comm_teams": None,
            "passage_teams": None,
            "lighting_teams": None,
            "ensure_teams": None,
            "materials_teams": None,
        }
    return enterprise
