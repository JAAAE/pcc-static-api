from __future__ import annotations

from typing import Any

from .base import ProcurementSource


class PccDirectSource(ProcurementSource):
    """
    Direct web.pcc.gov.tw scraper blueprint (Route 3 future replacement).

    Implement list_by_date() and get_tender_detail() here when you are ready
    to stop relying on pcc-api.openfun.app, then set DATA_SOURCE=pcc_direct.
    """

    name = "pcc_direct"
    base_url = "https://web.pcc.gov.tw"

    def list_by_date(self, date_str: str) -> list[dict[str, Any]]:
        raise NotImplementedError(
            "PccDirectSource 尚未實作，請在此填入 web.pcc.gov.tw 解析邏輯或將 DATA_SOURCE 設為 openfun"
        )

    def get_tender_detail(
        self,
        unit_id: str,
        job_number: str,
        tender_api_url: str | None = None,
    ) -> dict[str, Any] | None:
        raise NotImplementedError(
            "PccDirectSource 尚未實作，請在此填入 web.pcc.gov.tw 解析邏輯或將 DATA_SOURCE 設為 openfun"
        )
