"""Read-only, one-symbol probe for SSI session and FHSC annual contracts."""
from __future__ import annotations

import argparse
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.ssi_direct_collector import DirectTransport, JsonClient, extract_rows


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

    # SSI's older DailyStockPrice contract has explicit order-count and share-
    # volume fields absent from V3 securitiesSummary. Probe one symbol only;
    # never print credentials or tokens and never persist the provider response.
    try:
        legacy = JsonClient(
            "https://fc-data.ssi.com.vn", timeout=int(config["http_timeout_seconds"]),
            attempts=1, rate=1,
        )
        token_payload = legacy.request("POST", "/api/v2/Market/AccessToken", body={
            "consumerID": os.environ["SSI_API_KEY"],
            "consumerSecret": os.environ["SSI_API_SECRET"],
        })
        token = (token_payload.get("data") or {}).get("accessToken") or token_payload.get("accessToken")
        if not token:
            raise RuntimeError("SSI_V2_TOKEN_MISSING")
        day_text = args.day.strftime("%d/%m/%Y")
        payload = legacy.request(
            "GET", "/api/v2/Market/DailyStockPrice",
            params={"symbol": args.symbol, "market": "HOSE", "fromDate": day_text,
                    "toDate": day_text, "pageIndex": 1, "pageSize": 10},
            headers={"Authorization": f"Bearer {token}"},
        )
        rows = extract_rows(payload)
        fields = {
            key: value for key, value in (rows[0] if rows else {}).items()
            if any(term in key for term in ("date", "time", "trade", "match"))
        }
        print(json.dumps({"source": "SSI_V2", "endpoint": "DailyStockPrice", "rows": len(rows), "fields": fields}, sort_keys=True))
    except Exception as exc:
        print(json.dumps({"source": "SSI_V2", "endpoint": "DailyStockPrice", "error": str(exc)[:160]}, sort_keys=True))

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
