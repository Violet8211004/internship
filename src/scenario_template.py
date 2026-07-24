"""scenario_mini.json 空模板生成。"""

import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

SCENARIO_MINI_PATH = Path(__file__).resolve().parent.parent.parent / "scenario_mini.json"


@lru_cache(maxsize=1)
def _load_reference() -> dict[str, Any]:
    with open(SCENARIO_MINI_PATH, encoding="utf-8") as f:
        return json.load(f)


def _blank_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _blank_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return []
    return None


def empty_scenario() -> dict[str, Any]:
    """返回与 scenario_mini.json 同结构、字段全为 null/[] 的模板。"""
    return _blank_value(_load_reference())


def empty_squad() -> dict[str, Any]:
    squads = _load_reference()["entities"]["squads"]
    return _blank_value(deepcopy(squads[0]))


def empty_grid_facility() -> dict[str, Any]:
    items = _load_reference()["entities"]["grid_facilities"]
    return _blank_value(deepcopy(items[0]))


def empty_grid_line() -> dict[str, Any]:
    items = _load_reference()["entities"]["grid_line"]
    return _blank_value(deepcopy(items[0]))


def empty_enterprise() -> dict[str, Any]:
    items = _load_reference()["entities"]["enterprises"]
    return _blank_value(deepcopy(items[0]))


def empty_equipment_item() -> dict[str, Any]:
    squad = _load_reference()["entities"]["squads"][0]
    return _blank_value(deepcopy(squad["equipment_inventory_info"][0]))


def empty_fault_record() -> dict[str, Any]:
    facility = _load_reference()["entities"]["grid_facilities"][0]
    return _blank_value(deepcopy(facility["fault_records"][0]))


def empty_location_info() -> dict[str, Any]:
    return {"name": None, "coordinates": None}


def empty_road_fault() -> dict[str, Any]:
    items = _load_reference()["roaddata"]["road_faults"]
    return _blank_value(deepcopy(items[0]))
