from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.config import extract_price, extract_region, parse_date_yyyymmdd
from scripts.sources import PccBlockedError, ProcurementSource, get_sources_chain

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("pcc-static-api")
TW_TZ = timezone(timedelta(hours=8))


def _tw_now_iso() -> str:
    return datetime.now(TW_TZ).isoformat(timespec="seconds")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extract_detail_fields(
    detail_payload: dict[str, Any] | None,
    preferred_type: str = "決標公告",
) -> dict[str, Any]:
    """Extract normalized unit_id, unit_name, place, region, price, and url from detail payload."""
    result: dict[str, Any] = {
        "unit_id": "",
        "unit_name": "",
        "place": "",
        "region": "其他",
        "price": 0.0,
        "url": "",
    }
    if not detail_payload or not isinstance(detail_payload, dict):
        return result

    blocks = detail_payload.get("records") or []
    if not blocks:
        return result

    target_block = None
    for block in blocks:
        block_type = (block.get("detail") or {}).get("type", "")
        if block_type == preferred_type:
            target_block = block
            break
    if target_block is None:
        target_block = blocks[0]

    detail = target_block.get("detail") or {}
    unit_id = str(detail.get("機關資料:機關代碼") or detail_payload.get("unit_id") or "").strip()
    unit_name = str(detail.get("機關資料:機關名稱") or detail_payload.get("unit_name") or "").strip()
    address = str(detail.get("機關資料:機關地址") or "").strip()
    place, region = extract_region(address)
    url = str(detail.get("url") or "").strip()
    price = extract_price(detail)

    result.update(
        {
            "unit_id": unit_id,
            "unit_name": unit_name,
            "place": place,
            "region": region,
            "price": price,
            "url": url,
        }
    )
    return result


def _fetch_list_with_fallback(
    date_str: str,
    sources: list[ProcurementSource],
) -> tuple[list[dict[str, Any]], ProcurementSource]:
    last_exc: Exception | None = None
    for src in sources:
        try:
            return src.list_by_date(date_str), src
        except Exception as exc:
            logger.warning("資料源 %s 抓取 %s 清單失敗: %s", src.name, date_str, exc)
            last_exc = exc
    assert last_exc is not None
    raise last_exc


def _fetch_detail_with_fallback(
    unit_id: str,
    job_number: str,
    sources: list[ProcurementSource],
    tender_api_url: str | None = None,
) -> dict[str, Any] | None:
    for src in sources:
        try:
            payload = src.get_tender_detail(unit_id, job_number, tender_api_url=tender_api_url)
            if payload is not None:
                return payload
        except PccBlockedError:
            raise
        except Exception as exc:
            logger.warning("資料源 %s 抓取明細 (%s/%s) 失敗: %s", src.name, unit_id, job_number, exc)
    return None


def build_date_json(
    date_str: str,
    out_dir: str | Path,
    sources: list[ProcurementSource],
    only_award: bool = True,
    keywords: list[str] | None = None,
    fetch_details: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    normalized_date = parse_date_yyyymmdd(date_str)
    out_path = Path(out_dir)
    date_file = out_path / "listbydate" / f"{normalized_date}.json"

    if date_file.exists() and not force:
        existing = json.loads(date_file.read_text(encoding="utf-8"))
        return {
            "date": normalized_date,
            "status": "skipped",
            "total": int(existing.get("total", len(existing.get("records", [])))),
            "source": existing.get("source", ""),
        }

    try:
        raw_records, used_source = _fetch_list_with_fallback(normalized_date, sources)
    except Exception as exc:
        logger.error("日期 %s 無法從任何資料源取得清單: %s", normalized_date, exc)
        return {
            "date": normalized_date,
            "status": "failed",
            "total": 0,
            "error": str(exc),
        }

    kw_list = [k.strip() for k in (keywords or []) if k.strip()]
    filtered: list[dict[str, Any]] = []
    for rec in raw_records:
        brief = rec.get("brief") or {}
        award_type = str(brief.get("type") or "")
        title = str(brief.get("title") or "")
        if only_award and award_type != "決標公告":
            continue
        if kw_list and not any(kw in title for kw in kw_list):
            continue
        filtered.append(rec)

    records_out: list[dict[str, Any]] = []
    detail_blocked = False
    for rec in filtered:
        brief = rec.get("brief") or {}
        unit_id = str(rec.get("unit_id") or "")
        job_number = str(rec.get("job_number") or "")
        award_type = str(brief.get("type") or "")
        unit_name = str(rec.get("unit_name") or "")
        default_url = str(rec.get("url") or "")
        tender_api_url = str(rec.get("tender_api_url") or "")

        extracted = {
            "unit_id": unit_id,
            "unit_name": unit_name,
            "place": "",
            "region": "其他",
            "price": 0.0,
            "url": default_url,
        }
        if fetch_details and not detail_blocked and (tender_api_url or (unit_id and job_number)):
            try:
                detail_payload = _fetch_detail_with_fallback(
                    unit_id,
                    job_number,
                    sources,
                    tender_api_url=tender_api_url or None,
                )
            except PccBlockedError as exc:
                logger.warning("明細抓取觸發官方阻擋或驗證（%s），停止後續明細抓取並保留已收錄清單", exc)
                detail_blocked = True
                detail_payload = None

            if detail_payload is not None:
                parsed = extract_detail_fields(
                    detail_payload,
                    preferred_type=award_type or "決標公告",
                )
                extracted["unit_id"] = parsed["unit_id"] or unit_id
                extracted["unit_name"] = parsed["unit_name"] or unit_name
                extracted["place"] = parsed["place"]
                extracted["region"] = parsed["region"]
                extracted["price"] = parsed["price"]
                extracted["url"] = parsed["url"] or default_url

        records_out.append(
            {
                "date": normalized_date,
                "unit_id": extracted["unit_id"],
                "job_number": job_number,
                "unit_name": extracted["unit_name"],
                "place": extracted["place"],
                "region": extracted["region"],
                "price": extracted["price"],
                "url": extracted["url"],
                "brief": brief,
                "tender_api_url": tender_api_url,
            }
        )

    payload = {
        "date": normalized_date,
        "generated_at": _tw_now_iso(),
        "source": used_source.name,
        "total": len(records_out),
        "records": records_out,
    }
    _write_json(date_file, payload)
    logger.info("已寫入 %s（%d 筆）", date_file, len(records_out))
    return {
        "date": normalized_date,
        "status": "ok",
        "total": len(records_out),
        "source": used_source.name,
    }


def rebuild_indexes(out_dir: str | Path) -> dict[str, Any]:
    out_path = Path(out_dir)
    list_dir = out_path / "listbydate"
    date_files = sorted(list_dir.glob("*.json"), key=lambda p: p.stem, reverse=True) if list_dir.exists() else []

    dates_meta: list[dict[str, Any]] = []
    region_stats: dict[str, dict[str, Any]] = {}
    total_records = 0
    latest_payload: dict[str, Any] | None = None

    for idx, file_path in enumerate(date_files):
        data = json.loads(file_path.read_text(encoding="utf-8"))
        date_str = str(data.get("date") or file_path.stem)
        records = data.get("records") or []
        count = len(records)
        total_records += count

        dates_meta.append(
            {
                "date": date_str,
                "total": count,
                "source": data.get("source", ""),
                "url": f"api/listbydate/{date_str}.json",
            }
        )

        if idx == 0:
            latest_payload = dict(data)
            latest_payload["latest_date"] = date_str

        for rec in records:
            region = str(rec.get("region") or "其他")
            price = float(rec.get("price") or 0.0)
            if region not in region_stats:
                region_stats[region] = {"region": region, "count": 0, "total_price": 0.0}
            region_stats[region]["count"] += 1
            region_stats[region]["total_price"] += price

    generated_at = _tw_now_iso()

    index_payload = {
        "generated_at": generated_at,
        "total_dates": len(dates_meta),
        "dates": dates_meta,
    }
    _write_json(out_path / "index.json", index_payload)

    if latest_payload is None:
        latest_payload = {
            "latest_date": None,
            "date": None,
            "generated_at": generated_at,
            "source": "",
            "total": 0,
            "records": [],
        }
    _write_json(out_path / "latest.json", latest_payload)

    by_region = sorted(region_stats.values(), key=lambda x: x["count"], reverse=True)
    stats_payload = {
        "generated_at": generated_at,
        "total_dates": len(dates_meta),
        "total_records": total_records,
        "min_date": dates_meta[-1]["date"] if dates_meta else None,
        "max_date": dates_meta[0]["date"] if dates_meta else None,
        "by_region": by_region,
    }
    _write_json(out_path / "stats.json", stats_payload)
    return stats_payload


def recent_weekdays(days: int) -> list[str]:
    today = datetime.now(TW_TZ).date()
    result: list[str] = []
    cursor = today
    while len(result) < max(1, days):
        if cursor.weekday() < 5:
            result.append(cursor.strftime("%Y%m%d"))
        cursor -= timedelta(days=1)
    return list(reversed(result))


def _parse_bool_env(name: str) -> bool | None:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return None
    return val.strip().lower() in {"1", "true", "yes", "y", "on"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build static JSON API files directly from web.pcc.gov.tw")
    parser.add_argument("--out-dir", default="docs/api", help="Output directory (default: docs/api)")
    parser.add_argument("--date", default="", help="Sync single date (YYYYMMDD)")
    parser.add_argument("--days", type=int, default=5, help="Sync recent N weekdays (default: 5)")
    parser.add_argument(
        "--source",
        default=os.getenv("DATA_SOURCE", "pcc_direct"),
        help="Primary data source (default: pcc_direct)",
    )
    parser.add_argument(
        "--fallback-source",
        default=os.getenv("FALLBACK_DATA_SOURCE", ""),
        help="Optional fallback data source",
    )
    parser.add_argument(
        "--keywords",
        default=os.getenv("SYNC_KEYWORDS", ""),
        help="Comma-separated title keyword filter (empty = keep all)",
    )
    parser.add_argument("--all-types", action="store_true", help="Include non-award announcements")
    detail_group = parser.add_mutually_exclusive_group()
    detail_group.add_argument("--fetch-details", action="store_true", help="Fetch detail HTML per tender")
    detail_group.add_argument("--no-details", action="store_true", help="Skip fetching detail HTML")
    parser.add_argument("--force", action="store_true", help="Overwrite existing date JSON files")
    parser.add_argument("--delay-min", type=float, default=1.0, help="Min request delay in seconds")
    parser.add_argument("--delay-max", type=float, default=2.0, help="Max request delay in seconds")

    args = parser.parse_args(argv)
    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]

    if args.fetch_details:
        fetch_details = True
    elif args.no_details:
        fetch_details = False
    else:
        env_fd = _parse_bool_env("FETCH_DETAILS")
        fetch_details = env_fd if env_fd is not None else bool(keywords)

    sources = get_sources_chain(
        primary=args.source,
        fallback=args.fallback_source,
        delay_min=args.delay_min,
        delay_max=args.delay_max,
    )

    target_dates = [parse_date_yyyymmdd(args.date)] if args.date.strip() else recent_weekdays(args.days)
    results = []
    for d in target_dates:
        results.append(
            build_date_json(
                date_str=d,
                out_dir=args.out_dir,
                sources=sources,
                only_award=not args.all_types,
                keywords=keywords,
                fetch_details=fetch_details,
                force=args.force,
            )
        )

    stats = rebuild_indexes(args.out_dir)
    logger.info("索引更新完成：共 %d 天、%d 筆資料", stats["total_dates"], stats["total_records"])

    if results and all(r.get("status") == "failed" for r in results):
        logger.error("所有目標日期皆抓取失敗")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
