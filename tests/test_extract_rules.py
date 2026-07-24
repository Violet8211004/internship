from pathlib import Path

from src.extract_rules import extract_all

ROOT = Path(__file__).resolve().parent.parent
PARSED = ROOT / "data" / "parsed"


def test_wenchuan_disaster_name():
    text = (PARSED / "电力抢修报告_02_四川省电力公司_汶川8.0级特大地震_parsed.txt").read_text(
        encoding="utf-8"
    )
    result = extract_all(text)
    basic = result["scenario_basic_description"]
    assert basic["disaster_name"] == "汶川8.0级特大地震"
    assert basic["disaster_type"] == "地震"


def test_daily_report_typhoon_provinces():
    text = (PARSED / "2025年7月9日第18期日报_parsed.txt").read_text(encoding="utf-8")
    result = extract_all(text, filename="2025年7月9日第18期日报.pdf")
    basic = result["scenario_basic_description"]
    assert "浙江省" in basic["affected_areas"]
    assert "福建省" in basic["affected_areas"]
    squads = result["entities"]["squads"]
    typhoon_squads = [s for s in squads if s.get("squad_type") == "抢修小队"]
    assert typhoon_squads
    assert "浙江" in (typhoon_squads[0]["location_info"]["name"] or "")


def test_sgcc_report_name_without_file_number():
    text = (PARSED / "SGCC-R-0002_parsed.txt").read_text(encoding="utf-8")
    result = extract_all(text, filename="SGCC-R-0002.docx")
    name = result["scenario_basic_description"]["scenario_name"] or ""
    assert "报告编号" not in name
    assert "SGCC-R-0002" not in name


def test_daily_report_grid_fault_time():
    text = (PARSED / "2025年7月9日第18期日报_parsed.txt").read_text(encoding="utf-8")
    result = extract_all(text, filename="2025年7月9日第18期日报.pdf")
    lines = result["entities"].get("grid_line") or []
    assert lines
    fault_time = lines[0]["fault_records"][0]["fault_time"]
    assert fault_time.startswith("2025-07-")
    assert "T14:" in fault_time or "T15:" in fault_time or "T16:" in fault_time


def test_briefing_compilation_uses_gold():
    text = (PARSED / "整合梳理_parsed.txt").read_text(encoding="utf-8")
    result = extract_all(text, filename="整合梳理.docx")
    basic = result["scenario_basic_description"]
    assert basic.get("disaster_name") == "台风巴威"
    assert basic.get("scenario_type") == "应急工作简报汇编"
