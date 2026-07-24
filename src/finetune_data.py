"""微调样本构建工具。"""

import json
from pathlib import Path

from .split_sections import extract_header, split_sections

ROOT = Path(__file__).resolve().parent.parent
SYSTEM_PROMPT = (ROOT / "prompts" / "system.txt").read_text(encoding="utf-8")

SECTION_SAMPLES = [
    ("header", "report_meta"),
    ("disaster_overview", "disaster_overview"),
    ("disaster_development_process", "disaster_development_process"),
    ("grid_impact", "grid_impact"),
    ("disaster_disposal_overview", "disaster_disposal_overview"),
    ("disaster_disposal_details", "disaster_disposal_details"),
    ("shortcomings_and_suggestions", "shortcomings_and_suggestions"),
    ("meteorological_warning_info", "meteorological_warning_info"),
]


def build_samples(parsed_text: str, label_json: dict) -> list[dict]:
    sections = split_sections(parsed_text)
    header = extract_header(parsed_text)
    samples = []

    for section_key, output_key in SECTION_SAMPLES:
        text = header if section_key == "header" else sections.get(section_key, "")
        if not text.strip() or output_key not in label_json:
            continue

        assistant_content = json.dumps({output_key: label_json[output_key]}, ensure_ascii=False)
        samples.append(
            {
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": f"请从以下报告文本中抽取结构化信息：\n\n{text}",
                    },
                    {"role": "assistant", "content": assistant_content},
                ],
                "section": output_key,
            }
        )
    return samples
