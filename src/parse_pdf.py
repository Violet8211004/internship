"""PDF 文档解析模块。"""

import fitz


def parse_pdf(path: str) -> str:
    doc = fitz.open(path)
    pages: list[str] = []
    for i, page in enumerate(doc):
        text = page.get_text("text")
        pages.append(f"--- 第{i + 1}页 ---\n{text}")
    return "\n".join(pages)


def is_scanned_pdf(text: str, threshold: int = 100) -> bool:
    return len(text.strip()) < threshold
