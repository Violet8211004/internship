"""对比 gold / rules / LoRA 在简报汇编上的抽取结果。"""

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.scenario_output import extract_to_scenario
from src.scenario_lora import align_to_template
from src.scenario_template import empty_scenario

GOLD_PATH = ROOT / "data" / "gold" / "bawi-typhoon-2026-full.json"
PARSED_PATH = ROOT / "data" / "parsed" / "整合梳理_parsed.txt"
OUTPUT_PATH = ROOT / "data" / "outputs" / "bawi_gold_rules_lora_compare.json"


def field_count(obj: Any) -> int:
    if isinstance(obj, dict):
        return sum(field_count(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(field_count(v) for v in obj) if obj else 0
    return 1 if obj not in (None, "", [], {}) else 0


def pick_summary(scenario: dict[str, Any]) -> dict[str, Any]:
    basic = scenario.get("scenario_basic_description") or {}
    meteo = scenario.get("meteorological_information") or {}
    overview = meteo.get("overview") or {}
    entities = scenario.get("entities") or {}
    squads = entities.get("squads") or []
    grid_lines = entities.get("grid_line") or []
    enterprises = entities.get("enterprises") or []
    return {
        "disaster_name": basic.get("disaster_name"),
        "scenario_type": basic.get("scenario_type"),
        "scenario_name": basic.get("scenario_name"),
        "affected_areas_count": len(basic.get("affected_areas") or []),
        "affected_areas_sample": (basic.get("affected_areas") or [])[:8],
        "creation_time": basic.get("creation_time"),
        "disaster_start_time": basic.get("disaster_start_time"),
        "disaster_end_time": basic.get("disaster_end_time"),
        "meteo_description_len": len(overview.get("meteorological_file_description") or ""),
        "squads_count": len(squads),
        "squads_sample": [
            {
                "squad_name": s.get("squad_name"),
                "members_count": s.get("members_count"),
                "squad_type": s.get("squad_type"),
            }
            for s in squads[:3]
        ],
        "grid_line_count": len(grid_lines),
        "enterprises_count": len(enterprises),
        "non_null_fields": field_count(scenario),
    }


def diff_keys(gold: dict[str, Any], other: dict[str, Any], prefix: str = "") -> list[str]:
    diffs: list[str] = []
    keys = set(gold.keys()) | set(other.keys())
    for key in sorted(keys):
        path = f"{prefix}.{key}" if prefix else key
        gv, ov = gold.get(key), other.get(key)
        if isinstance(gv, dict) and isinstance(ov, dict):
            diffs.extend(diff_keys(gv, ov, path))
        elif gv != ov:
            if gv in (None, "", [], {}) and ov in (None, "", [], {}):
                continue
            diffs.append(f"{path}: gold={_short(gv)} | other={_short(ov)}")
    return diffs


def _short(value: Any, limit: int = 80) -> str:
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    return text if len(text) <= limit else text[: limit - 3] + "..."


def main() -> None:
    text = PARSED_PATH.read_text(encoding="utf-8")
    filename = "整合梳理.docx"

    gold_raw = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    gold = align_to_template(gold_raw)
    rules = extract_to_scenario(text, mode="rules", filename=filename)
    lora = extract_to_scenario(
        text,
        mode="lora",
        filename=filename,
        model_dir=ROOT / "models" / "lora_scenario_extractor",
        base_model=str(ROOT / "models" / "base_model"),
    )

    compare = {
        "source": str(PARSED_PATH),
        "gold_file": str(GOLD_PATH),
        "summary": {
            "gold": pick_summary(gold),
            "rules": pick_summary(rules),
            "lora": pick_summary(lora),
        },
        "diff_rules_vs_gold_basic": diff_keys(
            gold.get("scenario_basic_description") or {},
            rules.get("scenario_basic_description") or {},
        )[:30],
        "diff_lora_vs_gold_basic": diff_keys(
            gold.get("scenario_basic_description") or {},
            lora.get("scenario_basic_description") or {},
        )[:30],
        "rules_result": rules,
        "lora_result": lora,
        "gold_result": gold,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(compare, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== 整合梳理：gold / rules / LoRA 对比 ===")
    for name in ("gold", "rules", "lora"):
        s = compare["summary"][name]
        print(
            f"\n[{name}] "
            f"非空字段={s['non_null_fields']} | "
            f"disaster={s['disaster_name']} | "
            f"areas={s['affected_areas_count']} | "
            f"squads={s['squads_count']} | "
            f"grid_line={s['grid_line_count']}"
        )
        print(f"  scenario_type: {s['scenario_type']}")
        print(f"  areas_sample: {s['affected_areas_sample']}")

    print(f"\nrules vs gold 基础字段差异数: {len(compare['diff_rules_vs_gold_basic'])}")
    for line in compare["diff_rules_vs_gold_basic"][:8]:
        print(f"  - {line}")

    print(f"\nlora vs gold 基础字段差异数: {len(compare['diff_lora_vs_gold_basic'])}")
    for line in compare["diff_lora_vs_gold_basic"][:8]:
        print(f"  - {line}")

    print(f"\n完整结果: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
