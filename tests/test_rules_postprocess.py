from src.rules_areas import clean_areas, extract_provinces_from_company_text
from src.rules_postprocess import postprocess_scenario
from src.scenario_template import empty_scenario


def test_clean_areas_filters_noise():
    areas = clean_areas(["浙江省", "地市公司", "出动人员", "成都市"])
    assert "浙江省" in areas
    assert "成都市" in areas
    assert "地市公司" not in areas
    assert "出动人员" not in areas


def test_extract_provinces_from_company_text():
    text = "8 日，浙江、福建公司受第4 号台风“丹娜丝”影响"
    provinces = extract_provinces_from_company_text(text)
    assert provinces == ["浙江省", "福建省"]


def test_postprocess_truncates_long_description():
    scenario = empty_scenario()
    scenario["scenario_basic_description"]["description"] = "测" * 5000
    out = postprocess_scenario(scenario)
    desc = out["scenario_basic_description"]["description"]
    assert len(desc) <= 4001
    assert desc.endswith("…")
