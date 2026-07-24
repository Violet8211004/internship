from src.text_preprocess import preprocess_text


def test_merge_broken_pdf_lines():
    raw = "7 月8 日，公司电网运行正常，电力建设、供电服务、网络\n与信息系统运行正常，安全生产形势总体平稳。"
    out = preprocess_text(raw)
    assert "网络与信息系统" in out.replace(" ", "")


def test_strip_page_markers():
    raw = "--- 第1页 ---\n正文内容。\n--- 第2页 ---\n续写。"
    out = preprocess_text(raw)
    assert "第1页" not in out
    assert "正文内容" in out
