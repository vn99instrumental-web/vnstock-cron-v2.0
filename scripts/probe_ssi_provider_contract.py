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
    current_fields = {
        key: value for key, value in (current[0] if current else {}).items()
        if any(term in key for term in ("buy", "sell", "trade", "match"))
    }
    return {
        "rows": len(rows), "first_date": min(dates) if dates else None,
        "last_date": max(dates) if dates else None,
        "current_rows": len(current), "current_positive_buy_sell_volumes": len(positive),
        "current_trade_fields": current_fields,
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

    # ADR-019: does SSI serve VNINDEX 5m bars for the session? Counts and
    # unit only; no prices are logged.
    try:
        bars = transport.fetch("index_ohlcv_intraday", "SSI", "VNINDEX", {"start": end, "end": end, "interval": "5m"})
        stamps = sorted(str(row.get("time") or row.get("trading_date") or "").replace("/", "-") for row in bars)
        closes = [float(row["close"]) for row in bars if isinstance(row.get("close"), (int, float))]
        print(json.dumps({
            "source": "SSI", "endpoint": "index_ohlcv_intraday", "rows": len(bars),
            "session_rows": sum(stamp[:10] == end for stamp in stamps),
            "first_time": stamps[0] if stamps else None, "last_time": stamps[-1] if stamps else None,
            "close_in_point_range": bool(closes) and all(500 <= value <= 5000 for value in closes),
        }, sort_keys=True))
    except Exception as exc:
        print(json.dumps({"source": "SSI", "endpoint": "index_ohlcv_intraday", "error": str(exc)[:160]}, sort_keys=True))

    try:
        active = transport.fetch("active_session", "FHSC", args.symbol, {})
        row = active[-1] if active else {}
        fields = {
            key: value for key, value in row.items()
            if any(term in key for term in ("date", "time", "buy", "sell", "volume", "count"))
        }
        print(json.dumps({"source": "FHSC", "endpoint": "active_session", "rows": len(active), "fields": fields}, sort_keys=True))
    except Exception as exc:
        print(json.dumps({"source": "FHSC", "endpoint": "active_session", "error": str(exc)[:160]}, sort_keys=True))

    for statement, period in (("cash-flow", "annual"), ("income-statement", "annual")):
        try:
            payload = transport.fhsc.request(
                "GET", "/market/v2/financial-statement/statement",
                params={"symbol": args.symbol, "type": statement, "period": period, "page": 1},
            )
            rows = extract_rows(payload)
            result = {
                "source": "FHSC", "statement": statement, "period": period,
                "status": "success", "rows": len(rows),
                "first_row_fields": sorted(rows[0]) if rows else [],
            }
        except Exception as exc:
            result = {"source": "FHSC", "statement": statement, "period": period, "status": "error", "error": str(exc)[:160]}
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
