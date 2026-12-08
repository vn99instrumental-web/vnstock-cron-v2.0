"""Read-only, one-symbol probe for SSI session and FHSC annual contracts."""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.ssi_direct_collector import DirectTransport, extract_rows


def _summary(rows: list[dict], day: date) -> dict:
    dates = [str(row.get("time") or row.get("trading_date") or "")[:10].replace("/", "-") for row in rows]
    current = [row for row, observed in zip(rows, dates) if observed == day.isoformat()]
    positive = [row for row in current if (row.get("total_buy") or 0) + (row.get("total_sell") or 0) > 0]
    return {
        "rows": len(rows), "first_date": min(dates) if dates else None,
        "last_date": max(dates) if dates else None,
        "current_rows": len(current), "current_positive_trade_counts": len(positive),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--day", type=date.fromisoformat, default=datetime.now(ZoneInfo("Asia/Bangkok")).date())
    parser.add_argument("--symbol", default="FPT")
    args = parser.parse_args()
    config = json.loads((Path(__file__).resolve().parents[1] / "config" / "ssi_raw.json").read_text(encoding="utf-8"))
    transport = DirectTransport(config)
    end = args.day.isoformat()
    for days in (45, 7):
        parameters = {"start": (args.day - timedelta(days=days)).isoformat(), "end": end, "interval": "1D"}
        rows = transport.fetch("session_stats", "SSI", args.symbol, parameters)
        print(json.dumps({"source": "SSI", "days": days, "page": 1, **_summary(rows, args.day)}, sort_keys=True))
        if days == 45:
            params = transport._ssi_summary_params(args.symbol, parameters)
            params["pageIndex"] = 2
            page_two = extract_rows(transport.ssi.get("/api/v3/data/securitiesSummary", params))
            print(json.dumps({"source": "SSI", "days": days, "page": 2, **_summary(page_two, args.day)}, sort_keys=True))

    for period in ("annual_", "annual", "year"):
        try:
            payload = transport.fhsc.request(
                "GET", "/market/v2/financial-statement/statement",
                params={"symbol": args.symbol, "type": "cash-flow", "period": period, "page": 1},
            )
            rows = extract_rows(payload)
            result = {"source": "FHSC", "period": period, "status": "success", "rows": len(rows)}
        except Exception as exc:
            result = {"source": "FHSC", "period": period, "status": "error", "error": str(exc)[:160]}
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
