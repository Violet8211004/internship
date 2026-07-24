"""扫描 lora_scenario_train.jsonl 中的常见坏样本。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> None:
    path = ROOT / "data" / "labels" / "lora_scenario_train.jsonl"
    issues: list[str] = []
    for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        sample = json.loads(line)
        section = sample.get("section", "")
        user = sample["messages"][1]["content"]
        assistant = json.loads(sample["messages"][2]["content"])

        if section == "scenario_basic_description":
            basic = assistant.get("scenario_basic_description") or {}
            name = basic.get("scenario_name") or ""
            if "报告编号" in name or "SGCC-R-" in name:
                issues.append(f"#{idx} scenario_name 粘连报告编号: {name[:60]}")
            areas = basic.get("affected_areas") or []
            if "日报" in user and "浙江" in user and "浙江省" not in areas:
                issues.append(f"#{idx} 日报缺浙江省: {areas}")

        if section == "entities_squads":
            squads = (assistant.get("entities") or {}).get("squads") or []
            for squad in squads:
                if "28021" in str(squad.get("members_count") or "") and "28021" not in user:
                    issues.append(
                        f"#{idx} 28021值守小队与 chunk 不匹配: {squad.get('squad_name')}"
                    )
                if "泥石流" in user and "28021" in str(squad.get("members_count") or ""):
                    issues.append(f"#{idx} 泥石流 chunk 误标值守小队")

        if section == "entities_grid_line":
            lines = (assistant.get("entities") or {}).get("grid_line") or []
            for gl in lines[:3]:
                for rec in gl.get("fault_records") or []:
                    ft = rec.get("fault_time") or ""
                    if ft.endswith("-08-14T00:00:00") or ft.endswith("-01-14T00:00:00"):
                        issues.append(f"#{idx} grid fault_time 异常: {ft}")

    if issues:
        print("发现潜在坏样本:")
        for item in issues:
            print(" ", item)
        raise SystemExit(1)
    print("未发现已知坏样本模式，共扫描", idx + 1, "条")


if __name__ == "__main__":
    main()
