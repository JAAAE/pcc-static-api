from __future__ import annotations

import random
import re
import time
from typing import Any
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from scripts.config import parse_date_yyyymmdd

from .base import ProcurementSource

PCC_BASE_URL = "https://web.pcc.gov.tw"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) "
    "Gecko/20100101 Firefox/132.0"
)
BLOCK_MARKERS = (
    "Web Page Blocked",
    "為預防惡意程式針對本系統進行大量",
)

_LEADING_INDEX_RE = re.compile(r"^<\d+>\s*")


class PccBlockedError(RuntimeError):
    """Raised when web.pcc.gov.tw returns a WAF block or CAPTCHA challenge page."""


def _check_not_blocked(html: str) -> None:
    for marker in BLOCK_MARKERS:
        if marker in html:
            raise PccBlockedError(f"政府電子採購網暫時阻擋或要求驗證（偵測到: {marker}），停止請求")


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def to_roc_date_str(date_str: str) -> str:
    """Convert YYYYMMDD (e.g. '20261201') to ROC date string (e.g. '115年12月01日')."""
    norm = parse_date_yyyymmdd(date_str)
    year = int(norm[:4]) - 1911
    month = int(norm[4:6])
    day = int(norm[6:8])
    return f"{year:03d}年{month:02d}月{day:02d}日"


def parse_link_text(text: str) -> tuple[str, str, str]:
    """Parse '<N> 機關名稱：案號 - 標案名稱' into (unit_name, job_number, title)."""
    cleaned = _LEADING_INDEX_RE.sub("", _clean_text(text))
    unit_name = ""
    rest = cleaned

    if "：" in cleaned:
        unit_name, rest = cleaned.split("：", 1)
    elif ":" in cleaned:
        unit_name, rest = cleaned.split(":", 1)

    unit_name = unit_name.strip()
    rest = rest.strip()

    if " - " in rest:
        job_number, title = rest.split(" - ", 1)
        return unit_name, job_number.strip(), title.strip()

    return unit_name, "", rest


def _extract_summary(anchor_tag: Any) -> str:
    table = anchor_tag.find_parent("table")
    if table is None:
        return ""
    summary_td = table.find("td", class_="summary")
    if summary_td is None:
        return ""
    return _clean_text(summary_td.get_text(" ", strip=True))


def parse_publish_html(html: str, date_str: str) -> list[dict[str, Any]]:
    """Parse readPublish HTML from web.pcc.gov.tw into normalized tender records."""
    _check_not_blocked(html)
    norm_date = parse_date_yyyymmdd(date_str)
    soup = BeautifulSoup(html, "html.parser")

    records: list[dict[str, Any]] = []
    current_section = ""

    for tag in soup.find_all("a"):
        classes = tag.get("class") or []
        if "tenderLinkPublish" in classes:
            href = str(tag.get("href") or "").strip()
            if not href:
                continue
            unit_name, job_number, title = parse_link_text(tag.get_text(" ", strip=True))
            summary = _extract_summary(tag)
            if href.startswith("http://") or href.startswith("https://"):
                detail_url = href
            elif href.startswith("/"):
                detail_url = f"{PCC_BASE_URL}{href}"
            else:
                detail_url = (
                    f"{PCC_BASE_URL}/prkms/tender/common/noticeDate/redirectPublic"
                    f"?ds={norm_date}&fn={quote(href)}"
                )

            records.append(
                {
                    "date": norm_date,
                    "unit_id": "",
                    "job_number": job_number,
                    "unit_name": unit_name,
                    "url": detail_url,
                    "tender_api_url": detail_url,
                    "brief": {
                        "type": current_section,
                        "title": title,
                        "summary": summary,
                    },
                }
            )
        elif tag.get("id"):
            current_section = _clean_text(str(tag["id"]))

    return records


def _resolve_unpublish_url(href: str) -> str | None:
    if href.startswith("http://") or href.startswith("https://"):
        return href
    if href.startswith("/"):
        return f"{PCC_BASE_URL}{href}"

    mappings = (
        ("unPublish.award.", "/prkms/urlSelector/common/atm?pk="),
        ("unPublish.tender.", "/prkms/urlSelector/common/tpam?pk="),
        ("unPublish.nonAward.", "/prkms/urlSelector/common/nonAtm?pk="),
        ("unPublish.tpRead.", "/prkms/urlSelector/common/tpRead?pk="),
    )
    for prefix, endpoint in mappings:
        if href.startswith(prefix):
            pk = href[len(prefix) :]
            return f"{PCC_BASE_URL}{endpoint}{quote(pk)}"
    return None


def parse_unpublish_html(html: str, date_str: str) -> list[dict[str, Any]]:
    """Parse readUnPublish HTML from web.pcc.gov.tw into normalized tender records."""
    _check_not_blocked(html)
    norm_date = parse_date_yyyymmdd(date_str)
    soup = BeautifulSoup(html, "html.parser")

    records: list[dict[str, Any]] = []
    current_section = ""

    for tag in soup.find_all("a"):
        classes = tag.get("class") or []
        if "tenderLinkUnPublish" in classes:
            href = str(tag.get("href") or "").strip()
            detail_url = _resolve_unpublish_url(href)
            if not detail_url:
                continue

            raw_text = str(tag.get("title") or tag.get_text(" ", strip=True))
            unit_name, job_number, title = parse_link_text(raw_text)
            summary = _extract_summary(tag)

            normalized_type = current_section
            if normalized_type.endswith("(不刊公報)"):
                normalized_type = normalized_type[: -len("(不刊公報)")].strip()

            records.append(
                {
                    "date": norm_date,
                    "unit_id": "",
                    "job_number": job_number,
                    "unit_name": unit_name,
                    "url": detail_url,
                    "tender_api_url": detail_url,
                    "brief": {
                        "type": normalized_type,
                        "raw_type": current_section,
                        "title": title,
                        "summary": summary,
                    },
                }
            )
        elif tag.get("id"):
            current_section = _clean_text(str(tag["id"]))

    return records


def parse_detail_html(html: str, url: str) -> dict[str, Any]:
    """Parse a web.pcc.gov.tw tender detail page into structured detail payload."""
    _check_not_blocked(html)
    soup = BeautifulSoup(html, "html.parser")

    award_input_el = soup.find("input", id="awardPrice")
    budget_input_el = soup.find("input", id="budgetAmount")
    award_input = _clean_text(str(award_input_el.get("value", ""))) if award_input_el else ""
    budget_input = _clean_text(str(budget_input_el.get("value", ""))) if budget_input_el else ""

    for noise in soup(["script", "style"]):
        noise.decompose()

    notice_type = ""
    title_div = soup.find("div", class_="title_1")
    if title_div is not None:
        notice_type = _clean_text(title_div.get_text(" ", strip=True))
    if not notice_type:
        ff_el = soup.find(["span", "font"], class_="ff")
        if ff_el is not None:
            notice_type = _clean_text(ff_el.get_text(" ", strip=True))
    if not notice_type:
        notice_type = "決標公告"

    kv_pairs: dict[str, str] = {}
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 2:
            continue
        label = _clean_text(tds[-2].get_text(" ", strip=True))
        val = _clean_text(tds[-1].get_text(" ", strip=True))
        if label and label not in kv_pairs and val:
            kv_pairs[label] = val

    award_price = award_input if any(ch.isdigit() for ch in award_input) else (
        kv_pairs.get("總決標金額") or kv_pairs.get("決標金額") or ""
    )
    budget_amount = budget_input if any(ch.isdigit() for ch in budget_input) else (
        kv_pairs.get("預算金額") or kv_pairs.get("採購金額") or ""
    )

    detail: dict[str, Any] = dict(kv_pairs)
    detail.update(
        {
            "type": notice_type,
            "url": url,
            "機關資料:機關代碼": kv_pairs.get("機關代碼", ""),
            "機關資料:機關名稱": kv_pairs.get("機關名稱", ""),
            "機關資料:機關地址": kv_pairs.get("機關地址", ""),
            "決標品項:決標金額": award_price,
            "採購資料:預算金額": budget_amount,
        }
    )
    return {"records": [{"detail": detail}]}


def _build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
    )
    retry = Retry(
        total=3,
        backoff_factor=1.5,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class PccDirectSource(ProcurementSource):
    """Self-built direct crawler fetching daily bulletins & details from web.pcc.gov.tw."""

    name = "pcc_direct"

    def __init__(
        self,
        delay_min: float = 1.0,
        delay_max: float = 2.0,
        timeout: int = 30,
    ) -> None:
        self.delay_min = max(0.0, delay_min)
        self.delay_max = max(self.delay_min, delay_max)
        self.timeout = timeout
        self.session = _build_session()

    def _polite_sleep(self) -> None:
        if self.delay_max > 0:
            time.sleep(random.uniform(self.delay_min, self.delay_max))

    def list_by_date(self, date_str: str) -> list[dict[str, Any]]:
        roc_date = to_roc_date_str(date_str)
        encoded_date = quote(roc_date)

        pub_url = f"{PCC_BASE_URL}/prkms/tender/common/noticeDate/readPublish?dateStr={encoded_date}"
        self._polite_sleep()
        pub_resp = self.session.get(pub_url, timeout=self.timeout)
        pub_resp.raise_for_status()
        records = parse_publish_html(pub_resp.text, date_str)

        unpub_url = f"{PCC_BASE_URL}/prkms/tender/common/noticeDate/readUnPublish?dateStr={encoded_date}"
        self._polite_sleep()
        unpub_resp = self.session.get(unpub_url, timeout=self.timeout)
        unpub_resp.raise_for_status()
        records.extend(parse_unpublish_html(unpub_resp.text, date_str))

        return records

    def get_tender_detail(
        self,
        unit_id: str,
        job_number: str,
        tender_api_url: str | None = None,
    ) -> dict[str, Any] | None:
        if not tender_api_url:
            return None
        self._polite_sleep()
        resp = self.session.get(
            tender_api_url,
            headers={"Referer": f"{PCC_BASE_URL}/prkms/tender/common/noticeDate/readPublish"},
            timeout=self.timeout,
            allow_redirects=True,
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return parse_detail_html(resp.text, str(resp.url))
