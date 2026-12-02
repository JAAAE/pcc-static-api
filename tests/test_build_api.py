from __future__ import annotations

import json
from typing import Any

from scripts.build_api import build_date_json, rebuild_indexes
from scripts.config import extract_price
from scripts.sources.base import ProcurementSource


class FakeSource(ProcurementSource):
    name = "fake"

    def __init__(self) -> None:
        self.list_calls: list[str] = []
        self.detail_calls: list[tuple[str, str]] = []
        self.by_date: dict[str, list[dict[str, Any]]] = {
            "20261202": [
                {
                    "date": "20261202",
                    "unit_id": "3.15.22",
                    "job_number": "115-001",
                    "unit_name": "臺北市政府地政局",
                    "brief": {"type": "決標公告", "title": "115年度高精度光達測繪作業"},
                    "tender_api_url": "https://example.invalid/tender?unit_id=3.15.22&job_number=115-001",
                },
                {
                    "date": "20261202",
                    "unit_id": "3.76.41",
                    "job_number": "115-002",
                    "unit_name": "臺中市政府水利局",
                    "brief": {"type": "決標公告", "title": "河川清淤工程"},
                    "tender_api_url": "https://example.invalid/tender?unit_id=3.76.41&job_number=115-002",
                },
                {
                    "date": "20261202",
                    "unit_id": "3.99.10",
                    "job_number": "115-003",
                    "unit_name": "高雄市政府工務局",
                    "brief": {"type": "招標公告", "title": "道路測繪招標案"},
                    "tender_api_url": "https://example.invalid/tender?unit_id=3.99.10&job_number=115-003",
                },
            ],
            "20261201": [
                {
                    "date": "20261201",
                    "unit_id": "3.76.41",
                    "job_number": "115-000",
                    "unit_name": "臺中市政府水利局",
                    "brief": {"type": "決標公告", "title": "地形圖資建置作業"},
                    "tender_api_url": "https://example.invalid/tender?unit_id=3.76.41&job_number=115-000",
                }
            ],
        }
        self.details: dict[tuple[str, str], dict[str, Any]] = {
            ("3.15.22", "115-001"): {
                "records": [
                    {
                        "date": "20261202",
                        "brief": {"type": "決標公告", "title": "115年度高精度光達測繪作業"},
                        "detail": {
                            "type": "決標公告",
                            "機關資料:機關代碼": "3.15.22",
                            "機關資料:機關名稱": "臺北市政府地政局",
                            "機關資料:機關地址": "110臺北市信義區市府路1號",
                            "url": "https://web.pcc.gov.tw/example/1",
                            "決標品項:決標金額是否公開": "否",
                            "決標品項:決標金額": "$1,250,000元",
                        },
                    }
                ]
            },
            ("3.76.41", "115-000"): {
                "records": [
                    {
                        "date": "20261201",
                        "brief": {"type": "決標公告", "title": "地形圖資建置作業"},
                        "detail": {
                            "type": "決標公告",
                            "機關資料:機關代碼": "3.76.41",
                            "機關資料:機關名稱": "臺中市政府水利局",
                            "機關資料:機關地址": "420臺中市豐原區陽明街36號",
                            "url": "https://web.pcc.gov.tw/example/0",
                            "採購資料:預算金額": "3,500,000元",
                        },
                    }
                ]
            },
        }

    def list_by_date(self, date_str: str) -> list[dict[str, Any]]:
        self.list_calls.append(date_str)
        return self.by_date.get(date_str, [])

    def get_tender_detail(
        self,
        unit_id: str,
        job_number: str,
        tender_api_url: str | None = None,
    ) -> dict[str, Any] | None:
        self.detail_calls.append((unit_id, job_number))
        return self.details.get((unit_id, job_number))


def test_extract_price_ignores_non_numeric_fields() -> None:
    detail = {
        "決標品項:決標金額是否公開": "否",
        "決標品項:決標金額說明": "不公開",
        "決標品項:決標金額": "$2,480,000元",
        "採購資料:預算金額": "3,000,000元",
    }
    assert extract_price(detail) == 2480000.0


def test_build_date_json_filters_and_extracts_details(tmp_path) -> None:
    out_dir = tmp_path / "api"
    fake = FakeSource()

    res = build_date_json(
        date_str="20261202",
        out_dir=out_dir,
        sources=[fake],
        only_award=True,
        keywords=["測繪", "光達"],
        fetch_details=True,
        force=False,
    )
    assert res["status"] == "ok"
    assert res["total"] == 1
    assert len(fake.detail_calls) == 1

    date_file = out_dir / "listbydate" / "20261202.json"
    data = json.loads(date_file.read_text(encoding="utf-8"))
    assert data["total"] == 1
    assert data["records"][0]["region"] == "北部"
    assert data["records"][0]["price"] == 1250000.0
    assert data["records"][0]["url"] == "https://web.pcc.gov.tw/example/1"

    # Without force, second call skips
    res_skip = build_date_json(
        date_str="20261202",
        out_dir=out_dir,
        sources=[fake],
        only_award=True,
        keywords=["測繪"],
        fetch_details=True,
        force=False,
    )
    assert res_skip["status"] == "skipped"
    assert len(fake.list_calls) == 1

    # With force=True, re-fetches
    res_force = build_date_json(
        date_str="20261202",
        out_dir=out_dir,
        sources=[fake],
        only_award=True,
        keywords=["測繪"],
        fetch_details=True,
        force=True,
    )
    assert res_force["status"] == "ok"
    assert len(fake.list_calls) == 2


def test_rebuild_indexes_creates_index_latest_and_stats(tmp_path) -> None:
    out_dir = tmp_path / "api"
    fake = FakeSource()

    build_date_json(
        date_str="20261201",
        out_dir=out_dir,
        sources=[fake],
        only_award=True,
        keywords=["圖資"],
        fetch_details=True,
    )
    build_date_json(
        date_str="20261202",
        out_dir=out_dir,
        sources=[fake],
        only_award=True,
        keywords=["光達"],
        fetch_details=True,
    )

    stats = rebuild_indexes(out_dir)
    assert stats["total_dates"] == 2
    assert stats["total_records"] == 2
    assert stats["min_date"] == "20261201"
    assert stats["max_date"] == "20261202"

    index_data = json.loads((out_dir / "index.json").read_text(encoding="utf-8"))
    assert index_data["total_dates"] == 2
    assert index_data["dates"][0]["date"] == "20261202"
    assert index_data["dates"][0]["url"] == "api/listbydate/20261202.json"

    latest_data = json.loads((out_dir / "latest.json").read_text(encoding="utf-8"))
    assert latest_data["latest_date"] == "20261202"
    assert latest_data["records"][0]["job_number"] == "115-001"
