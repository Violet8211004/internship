"""简单评估脚本：对比预测结果与标注。"""

import argparse
import json
from pathlib import Path
from typing import Any


def flatten(obj: Any, prefix: str = "") -> dict[str, Any]:
    items: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            items.update(flatten(v, f"{prefix}.{k}" if prefix else k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            items.update(flatten(v, f"{prefix}[{i}]"))
    else:
        items[prefix] = obj
    return items


def evaluate(pred: dict, label: dict) -> dict[str, float]:
    pred_flat = flatten(pred)
    label_flat = flatten(label)

    common_keys = set(pred_flat) & set(label_flat)
    if not common_keys:
        return {"field_accuracy": 0.0, "matched_fields": 0}

    matched = sum(1 for k in common_keys if pred_flat[k] == label_flat[k])
    return {
        "field_accuracy": matched / len(common_keys),
        "matched_fields": matched,
        "total_compared_fields": len(common_keys),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="评估抽取结果")
    parser.add_argument("--pred", type=Path, required=True)
    parser.add_argument("--label", type=Path, required=True)
    args = parser.parse_args()

    pred = json.loads(args.pred.read_text(encoding="utf-8"))
    label = json.loads(args.label.read_text(encoding="utf-8"))
    metrics = evaluate(pred, label)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
