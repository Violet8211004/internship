"""对照 scenario_mini.json 与 capability_rule.json 的差异。"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SCENARIO = ROOT / "scenario_mini.json"
CAPABILITY = ROOT / "capability_rule.json"


def collect_faults(obj, out: set[tuple[str, str]]) -> None:
    if isinstance(obj, dict):
        if "fault_type" in obj and isinstance(obj["fault_type"], str):
            out.add((obj["fault_type"], obj.get("fault_name") or ""))
        for value in obj.values():
            collect_faults(value, out)
    elif isinstance(obj, list):
        for item in obj:
            collect_faults(item, out)


def main() -> None:
    scenario = json.loads(SCENARIO.read_text(encoding="utf-8"))
    cap = json.loads(CAPABILITY.read_text(encoding="utf-8"))

    scenario_faults: set[tuple[str, str]] = set()
    collect_faults(scenario, scenario_faults)

    repair = {r["fault_type"] for r in cap["repair_rules"]["equipment_rules"]}
    road = {r["fault_type"] for r in cap["road_repair_rules"]["equipment_rules"]}
    comm = {r["fault_type"] for r in cap.get("comm_repair_rules", {}).get("equipment_rules", [])}
    all_cap = repair | road | comm

    print("=== fault_type 对照 ===")
    for fault_type, fault_name in sorted(scenario_faults):
        status = "OK" if fault_type in all_cap else "MISSING"
        print(f"  {fault_type} ({fault_name}): {status}")

    cap_only = sorted(all_cap - {t for t, _ in scenario_faults})
    if cap_only:
        print("\n规则库有但 scenario 未用的 fault_type:", cap_only[:10], "...")

    models: set[tuple[str, str]] = set()
    vehicles: set[str] = set()
    for squad in scenario["entities"]["squads"]:
        if squad.get("vehicle"):
            vehicles.add(squad["vehicle"])
        for eq in squad.get("equipment_inventory_info", []):
            models.add((eq.get("name") or "", eq.get("model") or ""))

    cap_veh = {r["vehicle_name"] for r in cap["vehicle_rules"]["equipment_rules"]}
    print("\n=== 车辆 ===")
    print("scenario:", sorted(vehicles))
    print("missing:", sorted(vehicles - cap_veh))

    cap_comm_models = {(r.get("equipment_name"), r.get("model")) for r in cap["comm_range_rules"]["equipment_rules"]}
    print("\n=== 通信装备 model ===")
    for name, model in sorted(models):
        if any(k in name for k in ("通信", "对讲", "卫星", "基站")) or model in {"radio", "satellite", "HY-2000S"}:
            hit = any(model and model in m for _, m in cap_comm_models if m)
            print(f"  {name} / {model}: {'OK' if hit or model == 'radio' else 'CHECK'}")

    cap_light = {(r.get("equipment_name"), r.get("model")) for r in cap["lighting_rules"]["equipment_rules"]}
    print("\n=== 照明装备 ===")
    for name, model in sorted(models):
        if "照明" in name or "LIGHT" in model:
            print(f"  {name} / {model} -> cap: {cap_light}")

    cap_power = {(r.get("equipment_name"), r.get("model")) for r in cap["power_rules"]["equipment_rules"]}
    print("\n=== 发电装备 ===")
    for name, model in sorted(models):
        if "发电" in name:
            print(f"  {name} / {model} -> cap: {cap_power}")


if __name__ == "__main__":
    main()
