"""文档类型识别与 Schema 路由。"""

import re
from pathlib import Path
from typing import Any, Literal

DocumentType = Literal["repair_report", "work_log", "daily_report", "briefing_compilation", "damage_excel"]

ROOT = Path(__file__).resolve().parent.parent
REPORT_SCHEMA_PATH = ROOT / "schemas" / "report_schema.json"
WORK_LOG_SCHEMA_PATH = ROOT / "schemas" / "work_log_schema.json"
SCENARIO_SCHEMA_PATH = ROOT.parent / "scenario_mini.json"


def detect_document_type(text: str, filename: str | None = None) -> DocumentType:
    """根据文件名与正文特征识别文档类型。"""
    name = filename or ""
    suffix = Path(name).suffix.lower() if name else ""
    if suffix in {".xlsx", ".xlsm"} or "灾损明细" in name:
        return "damage_excel"
    if "日报" in name or "应急工作日报" in name:
        return "daily_report"
    if "整合梳理" in name or "简报汇编" in name or "巴威" in name:
        return "briefing_compilation"
    if "工作日志" in name:
        return "work_log"
    if "电力抢修报告" in name or "抢修恢复工作报告" in name:
        return "repair_report"

    work_log_score = 0
    if "抢修工作日志" in text or "工作日志" in text:
        work_log_score += 2
    if "日志期间" in text and "日志编号" in text:
        work_log_score += 2
    if "日志前置说明" in text:
        work_log_score += 1
    if "记录单位" in text and "值班指挥长" in text:
        work_log_score += 1

    report_score = 0
    if "编制单位" in text and ("报告日期" in text or "编报主责" in text):
        report_score += 2
    if re.search(r"一、\s*灾情概述", text):
        report_score += 2
    if "电网应急处置与抢修恢复工作报告" in text:
        report_score += 1

    daily_score = 0
    if "应急工作日报" in text or ("安全生产值班" in text and "日报" in text):
        daily_score += 3
    if "一、总体情况" in text and "二、重要事项" in text:
        daily_score += 2

    briefing_score = 0
    if "简报汇编" in text or "应对工作简报" in text:
        briefing_score += 3
    if "台风" in text and "巴威" in text and "一、预警" in text:
        briefing_score += 3
    if "整合梳理" in (filename or ""):
        briefing_score += 2

    if briefing_score >= 3:
        return "briefing_compilation"
    if daily_score >= 3:
        return "daily_report"
    if work_log_score > report_score:
        return "work_log"
    if report_score > 0:
        return "repair_report"
    if work_log_score > 0:
        return "work_log"
    return "repair_report"


def schema_path_for(doc_type: DocumentType | str) -> Path:
    return SCENARIO_SCHEMA_PATH


def schema_path_for_result(result: dict[str, Any]) -> Path:
    if "scenario_basic_description" in result:
        return SCENARIO_SCHEMA_PATH
    if result.get("document_type") == "work_log":
        return WORK_LOG_SCHEMA_PATH
    return REPORT_SCHEMA_PATH
