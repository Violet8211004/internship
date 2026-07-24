"""JSON 校验与后处理模块。"""

import importlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .time_normalize import is_valid_iso_datetime

DATETIME_FIELD_NAMES = {
    "report_date",
    "timestamp",
    "start_time",
    "end_time",
    "fault_time",
    "response_start_time",
    "response_end_time",
    "restoration_timestamp",
    "time",
    "simulation_start_time",
    "simulation_end_time",
    "disaster_start_time",
    "disaster_end_time",
    "creation_time",
    "meteorological_file_time_start",
    "meteorological_file_time_end",
    "recovery_time",
    "outage_time",
}


def _require_jsonschema() -> Any:
    try:
        return importlib.import_module("jsonschema")
    except ImportError as exc:
        raise ImportError(
            "JSON Schema 校验需要 jsonschema，请运行: pip install -r requirements.txt"
        ) from exc


def load_json_safely(text: str) -> Optional[dict[str, Any]]:
    text = text.strip()
    if text.startswith("```"):
        text = _remove_fence(text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None
    return None


def _remove_fence(text: str) -> str:
    lines = text.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines)


def validate_result(result: dict[str, Any], schema_path: Path) -> list[str]:
    if "scenario_basic_description" in result:
        return _validate_scenario_structure(result)
    errors: list[str] = []
    with open(schema_path, encoding="utf-8") as f:
        schema = json.load(f)

    validator = _require_jsonschema().Draft7Validator(schema)
    for error in sorted(validator.iter_errors(result), key=lambda e: list(e.path)):
        errors.append(f"{list(error.path)}: {error.message}")

    _walk_datetime_fields(result, errors)
    if result.get("document_type") == "work_log":
        _check_work_log_entry_order(result, errors)
    else:
        _check_timeline_order(result, errors)
    return errors


def _validate_scenario_structure(result: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required_top = [
        "scenario_basic_description",
        "meteorological_information",
        "lighting_points",
        "entities",
        "roaddata",
        "global_env_models",
    ]
    for key in required_top:
        if key not in result:
            errors.append(f"缺少顶层字段: {key}")

    entities = result.get("entities")
    if entities is not None and not isinstance(entities, dict):
        errors.append("entities: 应为对象")

    _walk_datetime_fields(result, errors)
    return errors


def _walk_datetime_fields(obj: Any, errors: list[str], path: str = "") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            child_path = f"{path}.{key}" if path else key
            if key in DATETIME_FIELD_NAMES and value is not None:
                if key == "report_date":
                    if not _is_valid_date(value):
                        errors.append(f"{child_path}: 日期格式应为 YYYY-MM-DD")
                elif not is_valid_iso_datetime(value):
                    errors.append(f"{child_path}: 时间格式应为 ISO 8601")
            _walk_datetime_fields(value, errors, child_path)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _walk_datetime_fields(item, errors, f"{path}[{i}]")


def _is_valid_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except (ValueError, TypeError):
        return False


def _check_timeline_order(result: dict[str, Any], errors: list[str]) -> None:
    timeline = result.get("disaster_development_process", [])
    if not isinstance(timeline, list):
        errors.append("disaster_development_process: 应为数组")
        return
    timestamps = []
    for i, item in enumerate(timeline):
        if not isinstance(item, dict):
            errors.append(
                f"disaster_development_process[{i}]: 应为对象，实际为 {type(item).__name__}"
            )
            continue
        ts = item.get("start_time") or item.get("timestamp")
        if ts:
            try:
                timestamps.append(datetime.fromisoformat(ts))
            except ValueError:
                pass
    if timestamps != sorted(timestamps):
        errors.append("disaster_development_process: 时间轴未按升序排列")


def _check_work_log_entry_order(result: dict[str, Any], errors: list[str]) -> None:
    timestamps: list[datetime] = []
    for pi, phase in enumerate(result.get("phases", [])):
        if not isinstance(phase, dict):
            continue
        for ei, entry in enumerate(phase.get("entries", [])):
            if not isinstance(entry, dict):
                continue
            ts = entry.get("timestamp")
            if not ts or entry.get("is_daily_summary"):
                continue
            try:
                timestamps.append(datetime.fromisoformat(ts))
            except ValueError:
                errors.append(f"phases[{pi}].entries[{ei}].timestamp: 时间格式应为 ISO 8601")
    if timestamps and timestamps != sorted(timestamps):
        errors.append("phases: 部分日志条目的时间未按升序排列")


def normalize_empty_fields(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: normalize_empty_fields(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [normalize_empty_fields(v) for v in obj]
    if isinstance(obj, str) and obj.strip() == "":
        return None
    return obj
