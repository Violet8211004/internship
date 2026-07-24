"""对比规则 Baseline 与 LoRA 模型抽取效果。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.extract_with_lora import extract_with_lora
from src.extract_rules import extract_all
from src.main import parse_document
from src.split_sections import split_sections


def field_count(obj) -> int:
    if isinstance(obj, dict):
        return sum(field_count(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(field_count(v) for v in obj) if obj else 0
    return 1 if obj not in (None, "", [], {}) else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="对比 Baseline 与 LoRA 抽取")
    parser.add_argument("file", type=Path, help="报告 docx/pdf")
    parser.add_argument("--model-dir", type=Path, default=ROOT / "models" / "lora_report_extractor")
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "data" / "outputs" / "compare_result.json")
    args = parser.parse_args()

    text = parse_document(args.file)
    rules_result = extract_all(text)
    lora_result = extract_with_lora(text, args.model_dir)

    compare = {
        "report": args.file.name,
        "sections_detected": list(split_sections(text).keys())[:8],
        "rules_non_null_fields": field_count(rules_result),
        "lora_non_null_fields": field_count(lora_result),
        "rules_result": rules_result,
        "lora_result": lora_result,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(compare, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(
        {
            "report": compare["report"],
            "rules_non_null_fields": compare["rules_non_null_fields"],
            "lora_non_null_fields": compare["lora_non_null_fields"],
            "output": str(args.output),
        },
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
