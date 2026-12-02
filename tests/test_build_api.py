from __future__ import annotations

import json
from typing import Any

import pytest

from scripts.build_api import build_date_json, rebuild_indexes
from scripts.config import extract_price
from scripts.sources.base import ProcurementSource
from scripts.sources.pcc_direct import (
    PccBlockedError,
    _check_not_blocked,
    parse_detail_html,
    parse_link_text,
    parse_publish_html,
    parse_unpublish_html,
    to_roc_date_str,
)


class FakeDirectSource(ProcurementSource):
    name = "pcc_direct"

    def __init__(self, block_on_detail: bool = False) -> None:
        self.block_on_detail = block_on_detail
        self.list_calls: list[str] = []
        self.detail_calls: list[str] = []
        self.by_date: dict[str, list[dict[str, Any]]] = {
            "20261202": [
                {
                    "date": "20261202",
                    "unit_id": "",
                    "job_number": "115-001",
                    "unit_name": "臺北市政府地政局",
                    "url": "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261202&fn=BDM-1-100.xml",
                    "tender_api_url": "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261202&fn=BDM-1-100.xml",
                    "brief": {"type": "決標公告", "title": "115年度高精度光達測繪作業"},
                },
                {
                    "date": "20261202",
                    "unit_id": "",
                    "job_number": "115-002",
                    "unit_name": "臺中市政府水利局",
                    "url": "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261202&fn=BDM-1-101.xml",
                    "tender_api_url": "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261202&fn=BDM-1-101.xml",
                    "brief": {"type": "決標公告", "title": "河川清淤工程"},
                },
                {
                    "date": "20261202",
                    "unit_id": "",
                    "job_number": "115-003",
                    "unit_name": "高雄市政府工務局",
                    "url": "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261202&fn=BDM-1-102.xml",
                    "tender_api_url": "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261202&fn=BDM-1-102.xml",
                    "brief": {"type": "招標公告", "title": "道路測繪招標案"},
                },
            ],
            "20261201": [
                {
                    "date": "20261201",
                    "unit_id": "",
                    "job_number": "115-000",
                    "unit_name": "臺中市政府水利局",
                    "url": "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261201&fn=BDM-1-099.xml",
                    "tender_api_url": "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261201&fn=BDM-1-099.xml",
                    "brief": {"type": "決標公告", "title": "地形圖資建置作業"},
                }
            ],
        }
        self.details: dict[str, dict[str, Any]] = {
            "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261202&fn=BDM-1-100.xml": {
                "records": [
                    {
                        "detail": {
                            "type": "決標公告",
                            "機關資料:機關代碼": "3.15.22",
                            "機關資料:機關名稱": "臺北市政府地政局",
                            "機關資料:機關地址": "110臺北市信義區市府路1號",
                            "url": "https://web.pcc.gov.tw/tps/atm/AtmAwardWithoutSso/QueryAtmAwardDetailHist?fkPmsMainHist=1",
                            "決標品項:決標金額是否公開": "否",
                            "決標品項:決標金額": "$1,250,000元",
                        }
                    }
                ]
            },
            "https://web.pcc.gov.tw/prkms/tender/common/noticeDate/redirectPublic?ds=20261201&fn=BDM-1-099.xml": {
                "records": [
                    {
                        "detail": {
                            "type": "決標公告",
                            "機關資料:機關代碼": "3.76.41",
                            "機關資料:機關名稱": "臺中市政府水利局",
                            "機關資料:機關地址": "420臺中市豐原區陽明街36號",
                            "url": "https://web.pcc.gov.tw/tps/atm/AtmAwardWithoutSso/QueryAtmAwardDetailHist?fkPmsMainHist=0",
                            "採購資料:預算金額": "3,500,000元",
                        }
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
        self.detail_calls.append(tender_api_url or "")
        if self.block_on_detail:
            raise PccBlockedError("Web Page Blocked")
        return self.details.get(tender_api_url or "")


def test_to_roc_date_and_link_text() -> None:
    assert to_roc_date_str("20261201") == "115年12月01日"
    unit, job, title = parse_link_text("<1> 衛生福利部國民健康署：A1151005 - 116年癌症防治計畫")
    assert unit == "衛生福利部國民健康署"
    assert job == "A1151005"
    assert title == "116年癌症防治計畫"


def test_parse_publish_and_unpublish_html() -> None:
    pub_html = """
    <html><body>
      <a id="招標公告"><div class="font_title">□招標公告□</div></a>
      <table class="tenderCase">
        <tr><td><a class="tenderLinkPublish" href="TDM-1-111.xml">&lt;1&gt; 甲機關：J-01 - 道路工程</a></td></tr>
      </table>
      <a id="決標公告"><div class="font_title">□決標公告□</div></a>
      <table class="tenderCase">
        <tr><td><a class="tenderLinkPublish" href="BDM-1-222.xml">&lt;1&gt; 乙機關：J-02 - 光達測繪作業</a></td></tr>
        <tr><td class="summary">[採購金額級距]巨額</td></tr>
      </table>
    </body></html>
    """
    pub_records = parse_publish_html(pub_html, "20261201")
    assert len(pub_records) == 2
    assert pub_records[0]["brief"]["type"] == "招標公告"
    assert pub_records[1]["brief"]["type"] == "決標公告"
    assert pub_records[1]["unit_name"] == "乙機關"
    assert pub_records[1]["job_number"] == "J-02"
    assert pub_records[1]["brief"]["summary"] == "[採購金額級距]巨額"
    assert pub_records[1]["url"].endswith("redirectPublic?ds=20261201&fn=BDM-1-222.xml")

    unpub_html = """
    <html><body>
      <a id="決標公告(不刊公報)"><font class="font_title">□決標公告(不刊公報)□</font></a>
      <table class="tenderCase">
        <tr><td>
          <a class="tenderLinkUnPublish" title="丙機關：J-03 - 地形測量" href="unPublish.award.ABC=">&lt;1&gt; 丙機關：J-03 - 地形測量</a>
        </td></tr>
      </table>
    </body></html>
    """
    unpub_records = parse_unpublish_html(unpub_html, "20261201")
    assert len(unpub_records) == 1
    assert unpub_records[0]["brief"]["type"] == "決標公告"
    assert unpub_records[0]["brief"]["raw_type"] == "決標公告(不刊公報)"
    assert unpub_records[0]["url"] == "https://web.pcc.gov.tw/prkms/urlSelector/common/atm?pk=ABC%3D"


def test_parse_detail_html_strips_scripts_and_reads_amounts() -> None:
    detail_html = """
    <html><body>
      <div class="title_1">決標公告</div>
      <table class="tb_01 tableShow">
        <tr class="tb_s06">
          <td class="tbg_1">機關代碼 </td>
          <td class="tbg_2"><div class="tbc1L">A.21.4</div></td>
        </tr>
        <tr class="tb_s06">
          <td class="tbg_1">機關名稱</td>
          <td class="tbg_2"><div class="tbc1L">衛生福利部國民健康署</div></td>
        </tr>
        <tr class="tb_s06">
          <td class="tbg_1">機關地址 </td>
          <td class="tbg_2">
            <div class="tbc1L">
              103 臺北市 大同區 <span id="addrDetl">塔城街36號</span>
              <script>$(function() { console.log("should be stripped"); });</script>
            </div>
          </td>
        </tr>
        <tr class="tb_s06">
          <td class="tbg_4">預算金額</td>
          <td class="tbg_4R"><div class="tbc1L"><input id="budgetAmount" type="hidden" value="70,580,000"/></div></td>
        </tr>
        <tr class="tb_s06">
          <td class="tbg_9">總決標金額是否公開</td>
          <td class="tbg_4R"><div class="tbc1L">是</div></td>
        </tr>
        <tr class="tb_s06">
          <td class="tbg_9">總決標金額</td>
          <td class="tbg_4R"><div class="tbc1L">52,709,960元<input id="awardPrice" type="hidden" value="52,709,960"/></div></td>
        </tr>
      </table>
    </body></html>
    """
    payload = parse_detail_html(detail_html, "https://web.pcc.gov.tw/example")
    detail = payload["records"][0]["detail"]
    assert detail["type"] == "決標公告"
    assert detail["機關資料:機關代碼"] == "A.21.4"
    assert detail["機關資料:機關名稱"] == "衛生福利部國民健康署"
    assert "should be stripped" not in detail["機關資料:機關地址"]
    assert "臺北市" in detail["機關資料:機關地址"]
    assert extract_price(detail) == 52709960.0


def test_check_not_blocked_raises() -> None:
    with pytest.raises(PccBlockedError):
        _check_not_blocked("<html><title>The URL you requested has been blocked</title>Web Page Blocked!</html>")
    with pytest.raises(PccBlockedError):
        _check_not_blocked("<html>為預防惡意程式針對本系統進行大量存取</html>")


def test_build_date_json_and_graceful_block_handling(tmp_path) -> None:
    out_dir = tmp_path / "api"

    # When fetch_details=False, list url is still preserved
    fake_fast = FakeDirectSource()
    res_list_only = build_date_json(
        date_str="20261202",
        out_dir=out_dir,
        sources=[fake_fast],
        only_award=True,
        keywords=["測繪"],
        fetch_details=False,
    )
    assert res_list_only["status"] == "ok"
    data_list_only = json.loads((out_dir / "listbydate" / "20261202.json").read_text(encoding="utf-8"))
    assert data_list_only["records"][0]["url"].endswith("BDM-1-100.xml")
    assert len(fake_fast.detail_calls) == 0

    # When fetch_details=True with force=True, fills unit_id, region, price
    res_full = build_date_json(
        date_str="20261202",
        out_dir=out_dir,
        sources=[fake_fast],
        only_award=True,
        keywords=["光達"],
        fetch_details=True,
        force=True,
    )
    assert res_full["status"] == "ok"
    data_full = json.loads((out_dir / "listbydate" / "20261202.json").read_text(encoding="utf-8"))
    assert data_full["records"][0]["unit_id"] == "3.15.22"
    assert data_full["records"][0]["region"] == "北部"
    assert data_full["records"][0]["price"] == 1250000.0

    # If WAF blocks detail page, build_date_json still saves list records safely
    fake_blocked = FakeDirectSource(block_on_detail=True)
    res_blocked = build_date_json(
        date_str="20261201",
        out_dir=out_dir,
        sources=[fake_blocked],
        only_award=True,
        keywords=["圖資"],
        fetch_details=True,
        force=True,
    )
    assert res_blocked["status"] == "ok"
    assert res_blocked["total"] == 1
    assert len(fake_blocked.detail_calls) == 1

    stats = rebuild_indexes(out_dir)
    assert stats["total_dates"] == 2
    assert stats["total_records"] == 2
