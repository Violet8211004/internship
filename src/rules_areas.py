"""rules 模式共用的区域名称清洗与抽取。"""

import re

COMPANY_SKIP_TOKENS = (
    "地市",
    "县",
    "省公",
    "总部",
    "公司系统",
    "国家",
    "国网",
)

AREA_BAD_TOKENS = (
    "出动人员",
    "发布",
    "此时",
    "组织",
    "导致",
    "紧急",
    "撤离",
    "通知",
    "下游",
    "台区",
    "以上",
    "总理",
    "水淹",
    "视察",
    "除",
    "变电",
    "地市",
    "省公",
    "等省",
    "古交",
)


def clean_areas(areas: list[str]) -> list[str]:
    """过滤明显非行政区划的名称。"""
    cleaned: list[str] = []
    for area in areas:
        if not area:
            continue
        area = re.sub(r"\s+", "", area.strip())
        if len(area) < 2 or len(area) > 24:
            continue
        if area.endswith("公司") or area.endswith("省公"):
            continue
        if not re.search(r"(?:省|自治区|市|县|州|盟)$", area) and not re.search(
            r"(?:省|自治区|市|州|盟)", area
        ):
            continue
        if area.endswith("区") and len(area) < 6:
            continue
        if any(bad in area for bad in AREA_BAD_TOKENS):
            continue
        if area not in cleaned:
            cleaned.append(area)
    return cleaned


def extract_provinces_from_company_text(text: str) -> list[str]:
    """从「浙江、福建公司」等表述抽取省名。"""
    provinces: list[str] = []
    for block in re.findall(
        r"(?<![\u4e00-\u9fa5])"
        r"((?:[\u4e00-\u9fa5]{2,4}(?:[、，,][\u4e00-\u9fa5]{2,4})*)公司)",
        text,
    ):
        body = block[:-2]
        for part in re.split(r"[、，,]+", body):
            part = part.strip()
            if not part or not re.fullmatch(r"[\u4e00-\u9fa5]{2,4}", part):
                continue
            if any(token in part for token in COMPANY_SKIP_TOKENS):
                continue
            name = part if part.endswith(("省", "市", "区", "县")) else f"{part}省"
            if name not in provinces:
                provinces.append(name)
    return clean_areas(provinces)


def extract_admin_regions(text: str, *, limit: int = 12) -> list[str]:
    """从正文抽取省/市/县等行政区划。"""
    areas: list[str] = []
    pattern = (
        r"([\u4e00-\u9fa5]{2,12}(?:省|自治区)[\u4e00-\u9fa5]{0,12}(?:市|州|盟)?[\u4e00-\u9fa5]{0,12}(?:县|区)|"
        r"[\u4e00-\u9fa5]{2,12}(?:市|州|盟)[\u4e00-\u9fa5]{0,12}(?:县|区)|"
        r"[\u4e00-\u9fa5]{2,12}(?:县|区))"
    )
    for match in re.finditer(pattern, text):
        area = match.group(1).strip()
        if area not in areas:
            areas.append(area)
        if len(areas) >= limit:
            break
    return clean_areas(areas)
