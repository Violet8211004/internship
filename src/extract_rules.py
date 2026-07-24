"""基于规则的信息抽取（Baseline，无需 API Key）。"""

import re
from typing import Any, Optional

from .rules_areas import clean_areas, extract_admin_regions
from .rules_postprocess import postprocess_scenario
from .text_preprocess import preprocess_text
from .document_type import detect_document_type
from .extract_briefing_rules import extract_briefing_compilation
from .extract_daily_report_rules import extract_daily_report
from .extract_work_log_rules import extract_work_log
from .scenario_mapper import map_report_to_scenario, map_work_log_to_scenario
from .split_sections import extract_header, split_sections
from .time_normalize import extract_report_year, normalize_chinese_date, normalize_datetime, parse_time_range


def extract_all(text: str, filename: str | None = None) -> dict[str, Any]:
    """按文档类型抽取并输出 scenario_mini.json 结构。"""
    doc_type = detect_document_type(text, filename)
    if doc_type == "work_log":
        result = map_work_log_to_scenario(extract_work_log(text))
    elif doc_type == "briefing_compilation":
        result = extract_briefing_compilation(text, filename)
    elif doc_type == "daily_report":
        result = extract_daily_report(text)
    else:
        result = map_report_to_scenario(extract_repair_report(text))
    return postprocess_scenario(result, text)


def extract_repair_report(text: str) -> dict[str, Any]:
    text = preprocess_text(text)
    year = extract_report_year(text)
    header = extract_header(text)
    sections = split_sections(text)

    return {
        "report_meta": _extract_report_meta(header, year),
        "disaster_overview": _extract_overview(
            sections.get("disaster_overview", ""), year, header
        ),
        "disaster_development_process": _extract_timeline(
            sections.get("disaster_development_process", ""), year, text
        ),
        "grid_impact": _extract_grid_impact(sections.get("grid_impact", "")),
        "disaster_disposal_overview": _extract_disposal_overview(
            sections.get("disaster_disposal_overview", ""), year
        ),
        "disaster_disposal_details": _extract_disposal_details(
            sections.get("disaster_disposal_details", ""), year
        ),
        "shortcomings_and_suggestions": _extract_suggestions(
            sections.get("shortcomings_and_suggestions", "")
        ),
        "meteorological_warning_info": _extract_warning_info(
            sections.get("meteorological_warning_info", ""), year, text
        ),
    }


def _extract_report_meta(header: str, year: int) -> dict[str, Any]:
    lines = [ln.strip() for ln in header.splitlines() if ln.strip()]
    report_name_parts: list[str] = []
    started = False
    meta_file_number = _search(r"报告编号[：:]\s*(.+)", header)
    for ln in lines:
        if ln.startswith("编制单位") or ln.startswith("文件版本") or ln.startswith("报告日期"):
            break
        if ln.startswith("报告编号"):
            meta_file_number = _search(r"报告编号[：:]\s*(.+)", ln)
            continue
        if ln.startswith("模拟演练"):
            started = True
            continue
        if not started and ("公司" in ln or "电网" in ln or "报告" in ln or "灾害" in ln or "地震" in ln):
            started = True
        if started:
            report_name_parts.append(ln)

    report_name = _clean("".join(report_name_parts)) if report_name_parts else None
    if report_name and "报告编号" in report_name:
        report_name = report_name.split("报告编号")[0].strip()
    if report_name and report_name.startswith('"'):
        report_name = report_name.strip('"')

    responsible = (
        _search(r"编报主责[：:]\s*(.+)", header)
        or _search(r"模拟主责[：:]\s*(.+)", header)
        or _search(r"主责单位[：:]\s*(.+)", header)
    )
    if responsible and "报告日期" in responsible:
        responsible = responsible.split("报告日期")[0].strip()

    meta = {
        "report_id": None,
        "report_name": report_name,
        "version": _search(r"文件版本[：:]\s*(.+)", header),
        "compilation_unit": _search(r"编制单位[：:]\s*(.+)", header),
        "report_date": normalize_chinese_date(
            _search(r"报告日期[：:]\s*(\d{4}年\d{1,2}月\d{1,2}日)", header)
            or _search(r"报告日期[：:]\s*(.+)", header)
            or "",
            year,
        ),
        "file_number": meta_file_number or _search(r"报告编号[：:]\s*(.+)", header),
        "scenario_id": None,
        "responsible_unit": responsible,
    }
    return meta


def _extract_overview(content: str, year: int, header: str = "") -> dict[str, Any]:
    body = re.sub(r"^灾情概述\s*", "", content.strip())
    summary_lines: list[str] = []
    for ln in body.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith("二、") or ln.startswith("时间阶段") or ln.startswith("阶段"):
            break
        summary_lines.append(ln)
    summary = _clean("".join(summary_lines))
    disaster_type = None
    if "泥石流" in content or "泥石流" in header:
        disaster_type = "泥石流"
    elif "地震" in content or "地震" in header:
        disaster_type = "地震"
    elif "暴雨" in content or "洪涝" in content:
        disaster_type = "暴雨洪涝"
    elif "冰灾" in content or "覆冰" in content or "冰冻" in content:
        disaster_type = "冰灾"
    elif "台风" in content:
        disaster_type = "台风"

    affected_areas = extract_admin_regions(content + header)

    disaster_name = None
    name_source = header + content
    if "汶川" in name_source and "地震" in name_source:
        disaster_name = "汶川8.0级特大地震"
    elif "鲁甸" in name_source and "地震" in name_source:
        disaster_name = "鲁甸6.5级地震"
    elif "舟曲" in name_source and "泥石流" in name_source:
        disaster_name = "舟曲特大泥石流"
    elif "泥石流" in name_source:
        m = re.search(r"[\"\"]?([^\"\"\n]{2,24}泥石流)[\"\"]?", name_source)
        disaster_name = _clean(m.group(1)) if m else None
    elif "台风" in name_source:
        m = re.search(r"台风[“\"\"]?([^”\"\"\s]+)[”\"\"]?", name_source)
        if m:
            disaster_name = f"台风{m.group(1)}"
        elif "利奇马" in name_source:
            disaster_name = "台风利奇马"
        elif "莫兰蒂" in name_source:
            disaster_name = "台风莫兰蒂"
        elif "丹娜丝" in name_source:
            disaster_name = "台风丹娜丝"
    elif "暴雨" in name_source or "洪涝" in name_source:
        m = re.search(r"(\d+[·\.]\d+).{0,20}(特大暴雨|洪涝)", name_source)
        disaster_name = f"{m.group(1)}{m.group(2)}" if m else None
    elif "冰灾" in name_source or "覆冰" in name_source:
        m = re.search(r"(.{2,20}(?:冰灾|覆冰|冰冻))", name_source)
        disaster_name = _clean(m.group(1)) if m else None

    return {
        "disaster_name": disaster_name,
        "disaster_type": disaster_type,
        "affected_areas": clean_areas(affected_areas),
        "summary": summary,
    }


def _extract_timeline(content: str, year: int, full_text: str = "") -> list[dict[str, Any]]:
    """从章节正文或表格行抽取灾情发展过程。"""
    phases = _extract_timeline_from_table(content, year)
    if not phases and full_text:
        phases = _extract_timeline_from_table(full_text, year)
    if phases:
        return phases

    phases = _extract_timeline_from_phase_blocks(content, year)
    if phases:
        return phases
    if full_text:
        phases = _extract_timeline_from_phase_blocks(full_text, year)
    return phases


def _extract_timeline_from_phase_blocks(text: str, year: int) -> list[dict[str, Any]]:
    """从「阶段一：…」段落块抽取时间线（支持跨行时间与表格列）。"""
    headers = list(re.finditer(r"阶段[一二三四五六七八九十\d]+[：:][^|\n\d]+", text))
    if not headers:
        return []

    result: list[dict[str, Any]] = []
    for i, match in enumerate(headers):
        phase_name = match.group(0).strip()
        start = match.end()
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        block = text[start:end].strip()
        if not block:
            continue

        time_text = meteo = grid = None
        if "|" in block:
            parts = [p.strip() for p in re.split(r"\|", block, maxsplit=2)]
            if len(parts) >= 3:
                time_text, meteo, grid = parts[0], parts[1], parts[2]
            elif len(parts) == 2:
                time_text, meteo = parts[0], parts[1]
        else:
            meteo, grid = _split_phase_content(block)

        if time_text:
            time_text = re.sub(r"\s+", " ", time_text.replace("\n", " "))
            start_time, end_time, time_range = parse_time_range(time_text, year)
        else:
            start_time = end_time = None
            time_range = None

        result.append(
            {
                "phase_name": phase_name,
                "time_range": time_range or time_text,
                "start_time": start_time,
                "end_time": end_time,
                "meteorological_evolution": _clean(meteo),
                "grid_status_evolution": _clean(grid),
            }
        )
    return result


def _extract_timeline_from_table(text: str, year: int) -> list[dict[str, Any]]:
    phases = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    i = 0
    while i < len(lines):
        line = lines[i]
        if re.match(r"阶段[一二三四五六七八九十\d]+[：:]", line) and "|" not in line:
            m_phase = re.match(r"阶段[一二三四五六七八九十\d]+[：:][^|\n\d]+", line)
            phase_name = m_phase.group(0).strip() if m_phase else line
            time_text = meteo = grid = None
            if i + 1 < len(lines) and "|" in lines[i + 1]:
                parts = [p.strip() for p in lines[i + 1].split("|")]
                if len(parts) >= 3:
                    time_text, meteo, grid = parts[0], parts[1], parts[2]
                    i += 1
            if time_text:
                start, end, time_range = parse_time_range(time_text, year)
                phases.append(
                    {
                        "phase_name": phase_name,
                        "time_range": time_range or time_text,
                        "start_time": start,
                        "end_time": end,
                        "meteorological_evolution": _clean(meteo),
                        "grid_status_evolution": _clean(grid),
                    }
                )
        elif "阶段" in line and "|" in line:
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 4 and re.search(r"阶段", parts[0]):
                time_text = parts[1]
                start, end, time_range = parse_time_range(time_text, year)
                phases.append(
                    {
                        "phase_name": parts[0],
                        "time_range": time_range or time_text,
                        "start_time": start,
                        "end_time": end,
                        "meteorological_evolution": _clean(parts[2]),
                        "grid_status_evolution": _clean(parts[3]),
                    }
                )
        i += 1
    return phases


def _split_phase_content(snippet: str) -> tuple[Optional[str], Optional[str]]:
    """从阶段片段中分离气象演变与电网态势。"""
    text = re.sub(r"阶段[一二三四五六七八九十\d]+[：:][^\n]+\n", "", snippet)
    text = re.sub(
        r"\d{1,2}月\d{1,2}日[\s\d:：\-月日]+",
        "",
        text,
        count=1,
    )
    text = _clean(text) or ""
    split_keywords = ["低洼配电", "多条骨干", "工作重心"]
    for kw in split_keywords:
        if kw in text:
            idx = text.find(kw)
            return _clean(text[:idx]), _clean(text[idx:])
    mid = len(text) // 2
    return _clean(text[:mid]), _clean(text[mid:])


def _extract_grid_impact(content: str) -> dict[str, Any]:
    main_grid = _between(content, "主网设施：", "配网设备：")
    distribution = _between(content, "配网设备：", "负荷影响：")
    load = _after(content, "负荷影响：")

    return {
        "main_grid_facilities": _clean(main_grid),
        "distribution_facilities": _clean(distribution),
        "load_impact": _clean(load),
        "damaged_facilities": [],
        "damaged_lines": [],
        "user_load_impact": _parse_load_impact(load),
    }


def _parse_load_impact(text: Optional[str]) -> Optional[dict[str, Any]]:
    if not text:
        return None
    result: dict[str, Any] = {
        "max_load_loss": None,
        "affected_users": None,
        "affected_areas": None,
    }
    m = re.search(r"最大损失负荷约([\d.]+)万千瓦", text)
    if m:
        result["max_load_loss"] = f"{m.group(1)}万千瓦"
    m = re.search(r"影响停电用户达([\d.]+)万户", text)
    if m:
        result["affected_users"] = f"{m.group(1)}万户"
    m = re.search(r"涉及(.+?)[。；]", text)
    if m:
        result["affected_areas"] = m.group(1).strip()
    return result


def _extract_disposal_overview(content: str, year: int) -> dict[str, Any]:
    body = re.sub(r"^灾情处置概况\s*", "", content.strip())
    response_level = None
    if "Ⅰ级" in body or "I级" in body or "一级" in body:
        response_level = "防汛Ⅰ级应急响应"

    start_time = None
    m = re.search(
        r"(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[:：点](\d{1,2})分?",
        body,
    )
    if m:
        mo, d, h, mi = map(int, m.groups())
        mi = mi if m.group(4) else 0
        start_time = f"{year:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:00"

    summary_line = body.split("\n")[0] if body else None
    if summary_line and summary_line.startswith("灾害期间"):
        summary_line = _clean(summary_line)
    else:
        summary_line = _first_sentence(body)

    return {
        "emergency_response_level": response_level,
        "response_start_time": start_time,
        "response_end_time": None,
        "resource_summary": _extract_resource_summary(body),
        "disposal_summary_statement": summary_line,
    }


def _first_sentence(text: str) -> Optional[str]:
    m = re.search(r"^(.+?[。])", text.replace("\n", ""))
    return _clean(m.group(1)) if m else _clean(text[:200])


def _extract_resource_summary(content: str) -> Optional[str]:
    match = re.search(r"累计出动(.+?)。", content)
    return match.group(0) if match else None


def _extract_disposal_details(content: str, year: int) -> list[dict[str, Any]]:
    actions = []
    pattern = re.compile(
        r"【行动([一二三四五六七八九十\d]+)】(.+?)\n执行小队[：:]\s*(.+?)\n执行地点[：:]\s*(.+?)\n详细过程[：:]\s*(.+?)(?=\n【行动|\n六、|\Z)",
        re.S,
    )
    cn_nums = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}

    for match in pattern.finditer(content):
        idx_cn, title, squad, location, process = match.groups()
        idx = cn_nums.get(idx_cn, int(idx_cn) if idx_cn.isdigit() else len(actions) + 1)
        members = _extract_members(squad)
        restoration = _find_restoration_time(process, year)

        actions.append(
            {
                "action_index": idx,
                "action_title": title.strip(),
                "squad_name": squad.strip(),
                "members_count": members,
                "execution_location": location.strip(),
                "task_description": _clean(process),
                "restoration_timestamp": restoration,
            }
        )
    return actions


def _extract_members(squad_text: str) -> Optional[int]:
    nums = [int(n) for n in re.findall(r"（(\d+)人）", squad_text)]
    if nums:
        return sum(nums)
    m = re.search(r"(\d+)人", squad_text)
    return int(m.group(1)) if m else None


def _find_restoration_time(process: str, year: int) -> Optional[str]:
    flat = process.replace("\n", "")
    patterns = [
        r"(\d{1,2}月\d{1,2}日\d{1,2}[:：]\d{2})，正式恢复",
        r"(\d{1,2}月\d{1,2}日\d{1,2}[:：]\d{2})，新杆塔组立完成并成功接线",
        r"正式恢复[^。]*?(\d{1,2}月\d{1,2}日\d{1,2}[:：]\d{2})",
    ]
    for pat in patterns:
        m = re.search(pat, flat)
        if m:
            return normalize_datetime(m.group(1), year)

    if "应急电源" in flat or "发电车" in flat:
        m = re.search(r"直至(\d{1,2})月(\d{1,2})日(\d{1,2})[:：](\d{2})", flat)
        if m:
            mo, d, h, mi = map(int, m.groups())
            return f"{year:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:00"
        return None

    m = re.search(r"(\d{1,2}月\d{1,2}日\d{1,2}[:：]\d{2})，站内\s*积水彻底排空", flat)
    if m:
        return normalize_datetime(m.group(1), year)
    return None


def _extract_suggestions(content: str) -> list[dict[str, Any]]:
    body = re.sub(r"^不足与建议\s*", "", content.strip())
    body = re.sub(r"通过本次.+?重点改进：\s*", "", body)
    body = re.sub(r"\d+\.\s*", "", body)
    body = _clean(body.replace("\n", "")) or ""

    pattern = re.compile(
        r"([^：]+)[：:](.+?)建议[：:](.+?)(?=(?:部分|应急|通信|物资)[^：]*[：:]|$)"
    )
    items = []
    for i, match in enumerate(pattern.finditer(body), 1):
        issue, fact, suggestion = match.groups()
        items.append(
            {
                "serial_number": i,
                "core_issue": issue.strip(),
                "factual_description": fact.strip(),
                "improvement_suggestion": suggestion.strip(),
            }
        )
    return items


def _extract_warning_info(content: str, year: int, full_text: str = "") -> dict[str, Any]:
    nodes = _extract_warning_nodes(content, year)
    if not nodes and full_text:
        nodes = _extract_warning_nodes(full_text, year)

    coverage = []
    for area in re.findall(r"([\u4e00-\u9fa5]{2,12}(?:市|县|州|区))", content + full_text):
        if area not in coverage and len(area) >= 3:
            coverage.append(area)

    agencies = {n.get("agency_source") for n in nodes if n.get("agency_source")}
    agency_source = " / ".join(sorted(agencies)) if agencies else None

    return {
        "agency_source": agency_source,
        "coverage_areas": coverage[:5],
        "warning_nodes": nodes,
    }


def _extract_warning_nodes(text: str, year: int) -> list[dict[str, Any]]:
    nodes = []
    for line in text.splitlines():
        if "|" not in line:
            continue
        if "发布时间" in line or "发布单位" in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3:
            continue
        time_text = parts[0]
        if not re.search(r"\d{1,2}月\d{1,2}日", time_text):
            continue
        agency = parts[1]
        action = _clean(" ".join(parts[2:]))
        nodes.append(
            {
                "time": normalize_datetime(time_text, year),
                "warning_type": _infer_warning_type(action or ""),
                "intensity_level": _infer_intensity(action or ""),
                "grid_linkage_action": action,
                "agency_source": agency,
            }
        )

    if nodes:
        return nodes

    rows = re.findall(
        r"(\d{1,2}月\d{1,2}日\s*\d{1,2}[:：]\d{2})\s*(市气象台|市防汛抗旱指挥部|中国地震局)(.+?)(?=\d{1,2}月\d{1,2}日|\n签发|\Z)",
        text,
        re.S,
    )
    for time_text, agency, body in rows:
        body_clean = _clean(body)
        nodes.append(
            {
                "time": normalize_datetime(time_text.replace("\n", ""), year),
                "warning_type": _infer_warning_type(body_clean),
                "intensity_level": _infer_intensity(body_clean),
                "grid_linkage_action": body_clean,
                "agency_source": agency,
            }
        )
    return nodes


def _infer_warning_type(text: str) -> Optional[str]:
    for key in ["暴雨红色", "暴雨橙色", "暴雨黄色", "超警戒水位"]:
        if key in text:
            return key
    if "暴雨" in text:
        return "暴雨"
    if "水位" in text:
        return "水文告警"
    return None


def _infer_intensity(text: str) -> Optional[str]:
    for level in ["红色", "橙色", "黄色", "蓝色", "最高级别"]:
        if level in text:
            return level
    return None


def _search(pattern: str, text: str) -> Optional[str]:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def _between(text: str, start: str, end: str) -> Optional[str]:
    s = text.find(start)
    if s < 0:
        return None
    s += len(start)
    e = text.find(end, s)
    return text[s:e] if e >= 0 else text[s:]


def _after(text: str, marker: str) -> Optional[str]:
    idx = text.find(marker)
    if idx < 0:
        return None
    result = text[idx + len(marker) :]
    for stop in ["三、", "四、", "内部测试", "---"]:
        pos = result.find(stop)
        if pos >= 0:
            result = result[:pos]
    return result


def _clean(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    return re.sub(r"\s+", " ", text).strip()
