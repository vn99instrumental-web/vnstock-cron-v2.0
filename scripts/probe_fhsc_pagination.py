"""Probe how FHSC paginates the insider-deal endpoint.

The direct SSI collector requests ``/market/stocks/{symbol}/trading/insider``
without paging parameters. 24 of 100 symbols then return exactly 20 rows,
which looks like a provider page cap. This probe asks the same endpoint with a
small set of candidate paging parameters and prints only structure: the
top-level payload keys, any paging metadata, row counts, distinct disclosure
ids and the execution-date range. It never prints names, share counts, tokens
or keys.
"""
from __future__ import annotations

import argparse
import json
import os
from typing import Any

from scripts.ssi_direct_collector import JsonClient, extract_rows

PATH = "/market/stocks/{symbol}/trading/insider"
PAGING_KEYS = (
    "page", "pageIndex", "page_index", "pageSize", "page_size", "size", "limit",
    "total", "totalCount", "total_count", "totalElements", "totalPages",
    "total_pages", "hasNext", "has_next", "next", "nextPage", "offset", "count",
)
VARIANTS: tuple[dict[str, Any], ...] = (
    {},
    {"page": 1},
    {"page": 2},
    {"page": 1, "size": 100},
    {"page": 1, "pageSize": 100},
    {"page": 1, "limit": 100},
    {"pageIndex": 1, "pageSize": 100},
    {"page": 0, "size": 100},
    {"offset": 20, "limit": 20},
)


def _paging_metadata(payload: Any) -> dict[str, Any]:
    found: dict[str, Any] = {}

    def walk(value: Any, prefix: str, depth: int) -> None:
        if depth > 3 or not isinstance(value, dict):
            return
        for key, item in value.items():
            if key in PAGING_KEYS and isinstance(item, (int, float, bool, str)) and len(str(item)) < 40:
                found[f"{prefix}{key}"] = item
            if isinstance(item, dict):
                walk(item, f"{prefix}{key}.", depth + 1)

    walk(payload, "", 0)
    return found


def _top_keys(payload: Any) -> list[str]:
    return sorted(payload)[:20] if isinstance(payload, dict) else [type(payload).__name__]


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ids = {str(row.get("disclosure_id") or row.get("id") or "") for row in rows}
    dates = sorted(
        str((row.get("execution") or {}).get("date") or "")[:10]
        for row in rows if isinstance(row.get("execution"), dict) and (row.get("execution") or {}).get("date")
    )
    return {
        "rows": len(rows),
        "distinct_ids": len(ids - {""}),
        "first_date": dates[0] if dates else None,
        "last_date": dates[-1] if dates else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", default="DXG,MBB,VHM,BID")
    args = parser.parse_args()
    key = os.getenv("FINHAY_API_KEY") or os.getenv("FHSC_API_KEY")
    if not key:
        print(json.dumps({"status": "FHSC_CREDENTIAL_MISSING"}))
        return 2
    client = JsonClient(
        "https://open-api.fhsc.com.vn", timeout=30, attempts=2, rate=2.0,
        default_headers={"X-FH-APIKEY": key},
    )
    for symbol in [item.strip().upper() for item in args.symbols.split(",") if item.strip()]:
        baseline_ids: set[str] = set()
        for variant in VARIANTS:
            record: dict[str, Any] = {"symbol": symbol, "params": variant}
            try:
                payload = client.request("GET", PATH.format(symbol=symbol), params=variant)
                rows = extract_rows(payload)
                ids = {str(row.get("disclosure_id") or "") for row in rows} - {""}
                if not variant:
                    baseline_ids = ids
                record.update({
                    "top_keys": _top_keys(payload),
                    "paging": _paging_metadata(payload),
                    **_summary(rows),
                    "new_ids_vs_default": len(ids - baseline_ids),
                })
            except Exception as exc:  # report the provider error class only
                record["error"] = str(exc)[:120]
            print(json.dumps(record, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
