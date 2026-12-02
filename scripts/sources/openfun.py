from __future__ import annotations

import random
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .base import ProcurementSource


def _build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
    )
    retry = Retry(
        total=3,
        backoff_factor=1.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class OpenFunSource(ProcurementSource):
    """Data source adapter for https://pcc-api.openfun.app."""

    name = "openfun"

    def __init__(
        self,
        base_url: str = "https://pcc-api.openfun.app",
        delay_min: float = 0.3,
        delay_max: float = 0.8,
        timeout: int = 15,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.delay_min = max(0.0, delay_min)
        self.delay_max = max(self.delay_min, delay_max)
        self.timeout = timeout
        self.session = _build_session()

    def _polite_sleep(self) -> None:
        if self.delay_max > 0:
            time.sleep(random.uniform(self.delay_min, self.delay_max))

    def list_by_date(self, date_str: str) -> list[dict[str, Any]]:
        self._polite_sleep()
        url = f"{self.base_url}/api/listbydate?date={date_str}"
        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        payload = resp.json()
        raw_records = payload.get("records") or []
        normalized: list[dict[str, Any]] = []
        for item in raw_records:
            unit_id = str(item.get("unit_id") or "")
            job_number = str(item.get("job_number") or "")
            tender_api_url = str(item.get("tender_api_url") or "")
            if (not unit_id or not job_number) and tender_api_url:
                qs = parse_qs(urlparse(tender_api_url).query)
                unit_id = unit_id or (qs.get("unit_id") or [""])[0]
                job_number = job_number or (qs.get("job_number") or [""])[0]
            normalized.append(
                {
                    "date": str(item.get("date") or date_str),
                    "unit_id": unit_id,
                    "job_number": job_number,
                    "unit_name": str(item.get("unit_name") or ""),
                    "brief": item.get("brief") or {},
                    "tender_api_url": tender_api_url,
                }
            )
        return normalized

    def get_tender_detail(
        self,
        unit_id: str,
        job_number: str,
        tender_api_url: str | None = None,
    ) -> dict[str, Any] | None:
        self._polite_sleep()
        if tender_api_url:
            url = tender_api_url.replace("http://", "https://", 1)
        else:
            url = f"{self.base_url}/api/tender?unit_id={unit_id}&job_number={job_number}"
        resp = self.session.get(url, timeout=self.timeout)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()
