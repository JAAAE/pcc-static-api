from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class ProcurementSource(ABC):
    """Abstract upstream procurement data source for Route 3 pluggable architecture."""

    name: str = "base"

    @abstractmethod
    def list_by_date(self, date_str: str) -> list[dict[str, Any]]:
        """Fetch raw tender brief records for a given YYYYMMDD date."""

    @abstractmethod
    def get_tender_detail(
        self,
        unit_id: str,
        job_number: str,
        tender_api_url: str | None = None,
    ) -> dict[str, Any] | None:
        """Fetch detailed tender payload containing 'records'."""
