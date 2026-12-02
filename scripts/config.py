from __future__ import annotations

import re
from datetime import datetime

REGIONS: dict[str, list[str]] = {
    "北部": ["基隆市", "新北市", "臺北市", "台北市", "桃園市", "新竹縣", "新竹市"],
    "中部": ["苗栗縣", "臺中市", "台中市", "彰化縣", "雲林縣", "南投縣"],
    "南部": ["嘉義縣", "嘉義市", "臺南市", "台南市", "高雄市", "屏東縣"],
    "東部": ["宜蘭縣", "花蓮縣", "臺東縣", "台東縣"],
    "離島": ["澎湖縣", "金門縣", "連江縣"],
}
CITY_TO_REGION: dict[str, str] = {
    city: region for region, cities in REGIONS.items() for city in cities
}

PRICE_KEYWORDS: list[str] = [
    "決標金額",
    "採購金額",
    "預算金額",
    "預估金額",
    "金額",
]

_NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")


def extract_region(address: str | None) -> tuple[str, str]:
    """Extract 3-char city/county prefix and mapped Taiwan region from address."""
    if not address:
        return "", "其他"
    cleaned = "".join(ch for ch in str(address) if not ch.isdigit()).strip()
    prefix = cleaned[:3]
    return prefix, CITY_TO_REGION.get(prefix, "其他")


def extract_price(detail: dict | None) -> float:
    """Extract numeric amount by priority keywords, ignoring non-numeric fields."""
    if not isinstance(detail, dict):
        return 0.0

    best_idx = len(PRICE_KEYWORDS)
    best_price = 0.0

    for key, value in detail.items():
        if value is None:
            continue
        raw = str(value).replace(",", "").replace("$", "").replace("元", "").strip()
        if not any(ch.isdigit() for ch in raw):
            continue

        match = _NUMBER_PATTERN.search(raw)
        if not match:
            continue

        for idx, kw in enumerate(PRICE_KEYWORDS):
            if kw in str(key) and idx < best_idx:
                best_idx = idx
                best_price = float(match.group(0))
                break

    return best_price


def parse_date_yyyymmdd(date_str: str) -> str:
    """Validate YYYYMMDD date string and return normalized 8-digit string."""
    normalized = str(date_str).strip()
    if len(normalized) != 8 or not normalized.isdigit():
        raise ValueError("日期格式必須為 8 碼 YYYYMMDD，例如 20261202")
    datetime.strptime(normalized, "%Y%m%d")
    return normalized
