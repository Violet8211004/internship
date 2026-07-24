"""校验 capability_rule.json 结构及与 scenario_mini.json 的 fault_type 对齐。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CAPABILITY = ROOT / "capability_rule.json"
SCENARIO = ROOT / "scenario_mini.json"

REQUIRED_TOP_KEYS = [
    "repair_rules",
    "road_repair_rules",
    "comm_repair_rules",
    "survey_rules",
    "comm_range_rules",
    "power_rules",
    "vehicle_rules",
    "lighting_rules",
    "personnel_level_rules",
]


def collect_scenario_fault_types(scenario: dict) -> set[str]:
    found: set[str] = set()

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            if isinstance(obj.get("fault_type"), str):
                found.add(obj["fault_type"])
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(scenario)
    return found


def collect_capability_fault_types(cap: dict) -> set[str]:
    groups = [
        cap.get("repair_rules", {}).get("equipment_rules", []),
        cap.get("road_repair_rules", {}).get("equipment_rules", []),
        cap.get("comm_repair_rules", {}).get("equipment_rules", []),
    ]
    return {item["fault_type"] for rules in groups for item in rules if "fault_type" in item}


def main() -> int:
    cap = json.loads(CAPABILITY.read_text(encoding="utf-8"))
    scenario = json.loads(SCENARIO.read_text(encoding="utf-8"))

    errors: list[str] = []
    for key in REQUIRED_TOP_KEYS:
        if key not in cap:
            errors.append(f"缺少顶层字段: {key}")

    repair_types = [r["fault_type"] for r in cap["repair_rules"]["equipment_rules"]]
    if len(repair_types) != len(set(repair_types)):
        errors.append("repair_rules.equipment_rules 存在重复 fault_type")

    scenario_faults = collect_scenario_fault_types(scenario)
    capability_faults = collect_capability_fault_types(cap)
    missing = sorted(scenario_faults - capability_faults)
    if missing:
        errors.append(f"scenario_mini 中有但规则库缺失的 fault_type: {missing}")

    if errors:
        for err in errors:
            print("ERROR:", err)
        return 1

    print("capability_rule.json 校验通过")
    print(f"  repair 规则: {len(repair_types)} 条")
    print(f"  scenario fault_type 覆盖: {len(scenario_faults)}/{len(scenario_faults)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
