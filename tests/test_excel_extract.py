from pathlib import Path

from src.extract_excel_rules import extract_excel_damage
from src.extract_rules import extract_all
from src.parse_excel import parse_excel
from src.scenario_merge import merge_scenarios

ROOT = Path(__file__).resolve().parent.parent
PARSED = ROOT / "data" / "parsed"


def _find_xlsx(token: str) -> Path:
    for path in ROOT.parent.rglob("*.xlsx"):
        if token in path.name:
            return path
    raise FileNotFoundError(f"未找到测试 Excel: *{token}*.xlsx")


def test_parse_excel_damage_detail_rows():
    parsed = parse_excel(_find_xlsx("fj"))
    assert parsed["damage_details"]
    first = parsed["damage_details"][0]
    assert first.get("设备名称")
    assert first.get("故障时间")


def test_extract_excel_rules_grid_lines():
    result = extract_excel_damage(_find_xlsx("fj"))
    grid_lines = result["entities"]["grid_line"]
    assert len(grid_lines) >= 10
    fault_time = grid_lines[0]["fault_records"][0]["fault_time"]
    assert fault_time and fault_time.startswith("202")


def test_merge_briefing_with_excel_rules():
    briefing_text = (PARSED / "整合梳理_parsed.txt").read_text(encoding="utf-8")
    briefing = extract_all(briefing_text, filename="整合梳理.docx")
    excel = extract_excel_damage(_find_xlsx("ln"))
    merged = merge_scenarios([briefing, excel])

    assert merged["scenario_basic_description"]["disaster_name"] == "台风巴威"
    assert len(merged["entities"]["grid_line"]) >= len(excel["entities"]["grid_line"])


def test_merge_three_excel_files():
    parts = [extract_excel_damage(_find_xlsx(token)) for token in ("fj", "ln", "sh")]
    merged = merge_scenarios(parts)
    assert merged["scenario_basic_description"]["disaster_name"] == "台风巴威"
    total = sum(len(p["entities"]["grid_line"]) for p in parts)
    assert len(merged["entities"]["grid_line"]) >= min(total, 100)
