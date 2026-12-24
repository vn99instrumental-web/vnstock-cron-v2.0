"""Direct SSI/FHSC collector for the standalone SSI pipeline.

Only provider payloads are persisted. This module intentionally has no
vnstock, Gen6, shared-raw, signal, score, or dashboard dependency.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from scripts.ssi_raw_store import (
    CONFIG_PATH, ENDPOINTS, RAW_ROOT, RELEASE_RE, canonical_bytes, content_hash,
    derive_market_session, publish_pointer, verify_release, write_jsonl,
)
from scripts.ssi_trade_tape import select_tape

UTC = timezone.utc
ICT = timezone(timedelta(hours=7))


def _snake(name: str) -> str:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name)).replace("-", " ")
    return re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").lower()


def _number(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip().replace(",", "")
    if not text:
        return value
    try:
        return float(text) if any(character in text.lower() for character in (".", "e")) else int(text)
    except ValueError:
        return value


def normalize_row(row: dict[str, Any]) -> dict[str, Any]:
    item = {_snake(key): _number(value) for key, value in row.items()}
    aliases = {
        "trading_date": "time", "trading_time": "time", "date": "time",
        "open_price": "open", "highest_price": "high", "high_price": "high",
        "lowest_price": "low", "low_price": "low", "close_price": "close",
        "matched_price": "close", "total_match_volume": "volume", "total_volume": "volume",
        "buy_foreign_value": "foreign_buy_value", "sell_foreign_value": "foreign_sell_value",
        "buy_foreign_quantity": "foreign_buy_volume", "sell_foreign_quantity": "foreign_sell_volume",
        "net_foreign_value": "foreign_net_value", "net_foreign_quantity": "foreign_net_volume",
        "stock_symbol": "symbol", "ticker": "symbol", "code": "symbol",
        "total_buy_trade_vol": "total_buy_trade_volume",
        "total_sell_trade_vol": "total_sell_trade_volume",
    }
    for source, target in aliases.items():
        if (target not in item or item[target] in (None, "")) and source in item:
            item[target] = item[source]
    if "time" in item:
        time_text = str(item["time"])
        if re.fullmatch(r"\d{2}/\d{2}/\d{4}", time_text):
            item["time"] = datetime.strptime(time_text, "%d/%m/%Y").date().isoformat()
        else:
            item["time"] = time_text.replace("/", "-")
    return item


def extract_rows(payload: Any) -> list[dict[str, Any]]:
    value = payload
    for _ in range(4):
        if isinstance(value, list):
            return [normalize_row(row) for row in value if isinstance(row, dict)]
        if not isinstance(value, dict):
            return []
        candidate = next((value[key] for key in ("data", "items", "rows", "result", "content") if key in value), None)
        if candidate is None:
            return [normalize_row(value)] if value else []
        value = candidate
    return []


def _http_error_detail(exc: HTTPError) -> str:
    """Return a short provider message without echoing request headers or secrets."""
    try:
        payload = json.loads(exc.read(2048).decode("utf-8", errors="replace"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    candidates: list[Any] = [payload.get(key) for key in ("code", "message", "msg")]
    error = payload.get("error")
    if isinstance(error, str):
        candidates.append(error)
    elif isinstance(error, dict):
        candidates.extend(error.get(key) for key in ("code", "message", "msg"))
    text = next((str(value) for value in candidates if value not in (None, "", {})), "")
    return re.sub(r"[^a-zA-Z0-9_.:/ -]+", "_", text)[:120]


class RateLimiter:
    def __init__(self, rate: float) -> None:
        self.interval = 1.0 / max(rate, 0.01)
        self.next_at = 0.0
        self.lock = threading.Lock()

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            delay = max(0.0, self.next_at - now)
            self.next_at = max(now, self.next_at) + self.interval
        if delay:
            time.sleep(delay)

    def pause(self, seconds: float) -> None:
        """Apply one provider cooldown to all concurrent requests on this client."""
        with self.lock:
            self.next_at = max(self.next_at, time.monotonic() + seconds)


class JsonClient:
    def __init__(self, base_url: str, *, timeout: int, attempts: int, rate: float, default_headers: dict[str, str] | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout, self.attempts = timeout, attempts
        self.default_headers = dict(default_headers or {})
        self.limiter = RateLimiter(rate)

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, body: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        query = {key: value for key, value in (params or {}).items() if value is not None}
        if query:
            url += "?" + urlencode(query)
        merged = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "vn99instrumental-ssi-direct/1.0",
            **self.default_headers,
            **(headers or {}),
        }
        data = None
        if body is not None:
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
            merged["Content-Type"] = "application/json"
        last: Exception | None = None
        for attempt in range(1, self.attempts + 1):
            self.limiter.wait()
            try:
                with urlopen(Request(url, data=data, headers=merged, method=method), timeout=self.timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except HTTPError as exc:
                detail = _http_error_detail(exc)
                suffix = f":{detail}" if detail else ""
                last = RuntimeError(f"PROVIDER_HTTP_{exc.code}{suffix}")
                if exc.code not in {408, 429, 500, 502, 503, 504}:
                    raise last from None
                if attempt == self.attempts:
                    break
                retry_after = exc.headers.get("Retry-After")
                body_retry = re.search(r"retry after\s+(\d+(?:\.\d+)?)\s+seconds?", detail, re.I)
                provider_delay = max(
                    float(retry_after) if retry_after and re.fullmatch(r"\d+(?:\.\d+)?", retry_after) else 0.0,
                    float(body_retry.group(1)) if body_retry else 0.0,
                )
                if exc.code == 429:
                    self.limiter.pause(min(60.0, max(provider_delay, 5.0 * attempt)))
                else:
                    time.sleep(min(8.0, max(provider_delay, 2 ** (attempt - 1))))
            except (URLError, TimeoutError, json.JSONDecodeError) as exc:
                last = RuntimeError(f"PROVIDER_TRANSPORT_{type(exc).__name__}")
                time.sleep(min(8.0, 2 ** (attempt - 1)))
        raise last or RuntimeError("PROVIDER_REQUEST_FAILED")


class SsiClient:
    def __init__(self, config: dict[str, Any], key: str | None = None, secret: str | None = None) -> None:
        self.key, self.secret = key or os.getenv("SSI_API_KEY"), secret or os.getenv("SSI_API_SECRET")
        if not self.key or not self.secret:
            raise RuntimeError("SSI_CREDENTIALS_MISSING")
        self.http = JsonClient("https://api.ssi.com.vn", timeout=int(config["http_timeout_seconds"]), attempts=int(config["http_max_attempts"]), rate=float(config["ssi_rate_per_second"]))
        self.token: str | None = None
        self.lock = threading.Lock()

    def _headers(self) -> dict[str, str]:
        if not self.token:
            with self.lock:
                if not self.token:
                    payload = self.http.request(
                        "POST",
                        "/api/v3/auth/token",
                        body={"apiKey": self.key, "apiSecret": self.secret},
                    )
                    token = payload.get("accessToken") or payload.get("access_token") or (payload.get("data") or {}).get("accessToken")
                    if not token:
                        raise RuntimeError("SSI_TOKEN_MISSING")
                    self.token = str(token)
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, path: str, params: dict[str, Any]) -> Any:
        try:
            return self.http.request("GET", path, params=params, headers=self._headers())
        except RuntimeError as exc:
            if "_401" not in str(exc):
                raise
            with self.lock:
                self.token = None
            return self.http.request("GET", path, params=params, headers=self._headers())


class SsiV2Client:
    """Optional FastConnect Data v2 access with credentials distinct from v3."""

    def __init__(self, config: dict[str, Any], consumer_id: str, consumer_secret: str) -> None:
        self.consumer_id, self.consumer_secret = consumer_id, consumer_secret
        self.http = JsonClient(
            "https://fc-data.ssi.com.vn", timeout=int(config["http_timeout_seconds"]),
            attempts=int(config["http_max_attempts"]), rate=float(config["ssi_rate_per_second"]),
        )
        self.token: str | None = None
        self.lock = threading.Lock()

    def _headers(self) -> dict[str, str]:
        if not self.token:
            with self.lock:
                if not self.token:
                    payload = self.http.request("POST", "/api/v2/Market/AccessToken", body={
                        "consumerID": self.consumer_id, "consumerSecret": self.consumer_secret,
                    })
                    token = (payload.get("data") or {}).get("accessToken") or payload.get("accessToken")
                    if not token:
                        raise RuntimeError("SSI_V2_TOKEN_MISSING")
                    self.token = str(token)
        return {"Authorization": f"Bearer {self.token}"}

    def daily_stock_price(self, symbol: str, day: str) -> list[dict[str, Any]]:
        date_text = date.fromisoformat(day).strftime("%d/%m/%Y")
        params = {
            "symbol": symbol, "fromDate": date_text, "toDate": date_text,
            "pageIndex": 1, "pageSize": 10,
        }
        try:
            payload = self.http.request(
                "GET", "/api/v2/Market/DailyStockPrice", params=params, headers=self._headers(),
            )
        except RuntimeError as exc:
            if "_401" not in str(exc):
                raise
            with self.lock:
                self.token = None
            payload = self.http.request(
                "GET", "/api/v2/Market/DailyStockPrice", params=params, headers=self._headers(),
            )
        return extract_rows(payload)


class DirectTransport:
    SSI_PATHS = {
        "index_ohlcv": "/api/v3/data/ohlc", "ohlcv": "/api/v3/data/ohlc",
        "ohlcv_intraday": "/api/v3/data/ohlc", "index_ohlcv_intraday": "/api/v3/data/ohlc",
        "foreign_flow": "/api/v3/data/securitiesSummary",
        "session_stats": "/api/v3/data/securitiesSummary",
    }
    FHSC_PATHS = {
        "foreign_flow_fhsc": "/market/stocks/{symbol}/trading/foreign/history",
        "active_session": "/market/stocks/{symbol}/trading/orders",
        "order_book": "/market/quotes/stocks/{symbol}/order-book",
        "proprietary_flow": "/market/stocks/{symbol}/trading/proprietary/history",
        "insider_deal": "/market/stocks/{symbol}/trading/insider",
        "balance_sheet": "/market/v2/financial-statement/statement",
        "income_statement": "/market/v2/financial-statement/statement",
        "income_statement_annual": "/market/v2/financial-statement/statement",
        "cash_flow": "/market/v2/financial-statement/statement",
        "cash_flow_annual": "/market/v2/financial-statement/statement",
    }

    def __init__(self, config: dict[str, Any], *, ssi: SsiClient | None = None, fhsc: JsonClient | None = None, ssi_v2: SsiV2Client | None = None, require_fhsc: bool = True) -> None:
        self.ssi = ssi or SsiClient(config)
        v2_id, v2_secret = os.getenv("SSI_V2_CONSUMER_ID"), os.getenv("SSI_V2_CONSUMER_SECRET")
        self.ssi_v2 = ssi_v2 or (SsiV2Client(config, v2_id, v2_secret) if v2_id and v2_secret else None)
        fhsc_key = os.getenv("FINHAY_API_KEY") or os.getenv("FHSC_API_KEY")
        if require_fhsc and fhsc is None and not fhsc_key:
            raise RuntimeError("FHSC_CREDENTIAL_MISSING")
        self.fhsc = fhsc or (JsonClient(
            "https://open-api.fhsc.com.vn", timeout=int(config["http_timeout_seconds"]), attempts=int(config.get("fhsc_http_max_attempts", config["http_max_attempts"])),
            rate=float(config["fhsc_rate_per_second"]), default_headers={"X-FH-APIKEY": fhsc_key},
        ) if fhsc_key else None)
        # Each response is kept with the moment the provider answered (ADR-048).
        self._response_cache: dict[str, tuple[Any, datetime]] = {}
        self._cache_lock = threading.Lock()
        self._pagination: dict[tuple[str, str], dict[str, Any]] = {}
        self._received_at: dict[tuple[str, str], datetime] = {}

    def _cached(self, source: str, path: str, params: dict[str, Any], received: list[datetime]) -> Any:
        """One response per request key; its answer time is added to ``received``."""
        key = json.dumps([source, path, params], ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        with self._cache_lock:
            cached = self._response_cache.get(key)
        if cached is None:
            if source == "FHSC" and self.fhsc is None:
                raise RuntimeError("FHSC_CREDENTIAL_MISSING")
            payload = self.ssi.get(path, params) if source == "SSI" else self.fhsc.request("GET", path, params=params)
            cached = (payload, datetime.now(UTC))
            with self._cache_lock:
                self._response_cache[key] = cached
        received.append(cached[1])
        return cached[0]

    @staticmethod
    def _ssi_params(symbol: str, parameters: dict[str, Any]) -> dict[str, Any]:
        interval = str(parameters.get("interval") or "1D").lower()
        timeframe = "5m" if interval == "5m" else "1d"
        start = str(parameters.get("start") or "").replace("-", "/")
        end = str(parameters.get("end") or "").replace("-", "/")
        start = f"{start} 00:00:00" if len(start) == 10 else start
        end = f"{end} 23:59:59" if len(end) == 10 else end
        return {"symbol": symbol, "from": start, "to": end, "timeFrame": timeframe, "pageIndex": 1, "pageSize": 1000}

    @staticmethod
    def _ssi_summary_params(symbol: str, parameters: dict[str, Any]) -> dict[str, Any]:
        # securitiesSummary follows SSI's slash-date contract. Hyphenated dates
        # return provider error 400213 and remove foreign flow plus the average
        # trade-size denominator required by the liquidity-wall signal.
        start = str(parameters.get("start") or "").replace("-", "/")
        end = str(parameters.get("end") or "").replace("-", "/")
        return {
            "symbol": symbol, "from": start, "to": end,
            "pageIndex": 1, "pageSize": 1000,
        }

    # FHSC insider history is served 20 rows per page (probe run 50731544617:
    # page_size is fixed, ``page`` selects the page, ``total_pages`` reports
    # the count; MBB had 8 pages). Without paging, 24/100 symbols were cut at
    # exactly 20 rows while Gen 6 (vnstock) already reads every page.
    FHSC_PAGED_ENDPOINTS = frozenset({"insider_deal"})
    FHSC_MAX_PAGES = 30

    def pagination_for(self, endpoint: str, symbol: str | None) -> dict[str, Any] | None:
        with self._cache_lock:
            value = self._pagination.get((endpoint, str(symbol or "")))
        return dict(value) if value else None

    def received_at_for(self, endpoint: str, symbol: str | None) -> datetime | None:
        """When the provider answered this request; the last page for a paged one.

        ``session_stats`` reads the response ``foreign_flow`` already received,
        so the time belongs to the response, not to the moment it was read.
        """
        with self._cache_lock:
            return self._received_at.get((endpoint, str(symbol or "")))

    def _fhsc_paged_rows(self, endpoint: str, symbol: str, path: str, received: list[datetime]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        total_pages: int | None = None
        page = 0
        while page < self.FHSC_MAX_PAGES:
            page += 1
            payload = self._cached("FHSC", path, {"page": page}, received)
            data = payload.get("data") if isinstance(payload, dict) else None
            pagination = data.get("pagination") if isinstance(data, dict) else None
            reported = pagination.get("total_pages") if isinstance(pagination, dict) else None
            if isinstance(reported, (int, float)) and not isinstance(reported, bool) and reported >= 0:
                total_pages = int(reported)
            batch = extract_rows(payload)
            for row in batch:
                key = str(row.get("disclosure_id") or "") or json.dumps(row, sort_keys=True, ensure_ascii=True, default=str)
                if key in seen:
                    continue
                seen.add(key)
                rows.append(row)
            if not batch or total_pages is None or page >= total_pages:
                break
        meta = {
            "page_size_observed": 20,
            "pages_fetched": page,
            "total_pages": total_pages,
            "truncated": bool(total_pages is not None and total_pages > page),
            "verified_empty": bool(total_pages == 0 and not rows),
        }
        with self._cache_lock:
            self._pagination[(endpoint, symbol)] = meta
        return rows

    def fetch(self, endpoint: str, source: str, symbol: str | None, parameters: dict[str, Any]) -> list[dict[str, Any]]:
        received: list[datetime] = []
        rows = self._fetch_rows(endpoint, source, symbol, parameters, received)
        if received:
            with self._cache_lock:
                self._received_at[(endpoint, str(symbol or ""))] = max(received)
        return rows

    def _fetch_rows(self, endpoint: str, source: str, symbol: str | None, parameters: dict[str, Any], received: list[datetime]) -> list[dict[str, Any]]:
        if endpoint == "reference":
            rows = []
            for board in ("HOSE", "HNX", "UPCOM"):
                rows.extend(extract_rows(self._cached("SSI", "/api/v3/data/securitiesByBoard", {"board": board}, received)))
            return rows
        if source == "SSI":
            if not symbol:
                raise ValueError("SSI_SYMBOL_REQUIRED")
            if endpoint == "session_trade_counts":
                if self.ssi_v2 is None:
                    raise RuntimeError("SSI_V2_CREDENTIALS_MISSING")
                return self.ssi_v2.daily_stock_price(symbol, str(parameters["end"]))
            params = (
                self._ssi_params(symbol, parameters)
                if endpoint in {"index_ohlcv", "ohlcv", "ohlcv_intraday", "index_ohlcv_intraday"}
                else self._ssi_summary_params(symbol, parameters)
            )
            return extract_rows(self._cached("SSI", self.SSI_PATHS[endpoint], params, received))
        if not symbol:
            raise ValueError("FHSC_SYMBOL_REQUIRED")
        path = self.FHSC_PATHS[endpoint].format(symbol=symbol)
        if endpoint in self.FHSC_PAGED_ENDPOINTS:
            return self._fhsc_paged_rows(endpoint, symbol, path, received)
        params: dict[str, Any]
        statement_endpoint = endpoint.removesuffix("_annual")
        if statement_endpoint in {"balance_sheet", "income_statement", "cash_flow"}:
            statement = {
                "balance_sheet": "balance-sheet",
                "income_statement": "income-statement",
                "cash_flow": "cash-flow",
            }[statement_endpoint]
            # FHSC's direct statement endpoint uses these wire values. Keep
            # the same values in the raw envelope for exact request provenance.
            period = "annual" if endpoint.endswith("_annual") else "quarterly"
            if parameters.get("period", period) != period:
                raise ValueError("FHSC_STATEMENT_PERIOD_MISMATCH")
            params = {"symbol": symbol, "type": statement, "period": period, "page": 1}
        else:
            params = {"from": parameters.get("start"), "to": parameters.get("end"), "resolution": parameters.get("interval", "1D")}
        return extract_rows(self._cached("FHSC", path, params, received))


def _specs(config: dict[str, Any], signal_date: date, cadence: str, *, enable_ssi_v2: bool = False) -> dict[str, list[tuple[str | None, dict[str, Any]]]]:
    end = signal_date.isoformat()
    market_days = int(config["history_calendar_days"] if cadence == "history" else config["market_history_calendar_days"])
    market_start = (signal_date - timedelta(days=market_days)).isoformat()
    flow_start = (signal_date - timedelta(days=int(config["flow_history_calendar_days"]))).isoformat()
    symbols = sorted({str(symbol).upper() for symbol in config["universe"]})
    specs = {
        "reference": [(None, {})], "index_ohlcv": [("VNINDEX", {"start": market_start, "end": end, "interval": "1D"})],
        "ohlcv": [(symbol, {"start": market_start, "end": end, "interval": "1D"}) for symbol in symbols],
        "foreign_flow": [(symbol, {"start": flow_start, "end": end, "interval": "1D"}) for symbol in symbols],
        "foreign_flow_fhsc": [(symbol, {"start": flow_start, "end": end, "interval": "1D"}) for symbol in symbols],
        "session_stats": [(symbol, {"start": flow_start, "end": end, "interval": "1D"}) for symbol in symbols],
        "active_session": [(symbol, {}) for symbol in symbols],
    }
    if cadence == "history":
        return {endpoint: specs[endpoint] for endpoint in ("index_ohlcv", "ohlcv")}
    if enable_ssi_v2:
        specs["session_trade_counts"] = [(symbol, {"start": end, "end": end}) for symbol in symbols]
    if cadence == "intraday":
        specs.update({"ohlcv_intraday": [(symbol, {"start": end, "end": end, "interval": "5m"}) for symbol in symbols], "order_book": [(symbol, {}) for symbol in symbols]})
        # ADR-019: today's VNINDEX level for the live market regime.
        specs["index_ohlcv_intraday"] = [("VNINDEX", {"start": end, "end": end, "interval": "5m"})]
    if cadence in {"daily", "weekly"}:
        specs.update({"proprietary_flow": [(symbol, {"start": flow_start, "end": end}) for symbol in symbols], "insider_deal": [(symbol, {}) for symbol in symbols]})
    if cadence in {"daily", "weekly"}:
        # BCTC refresh once per trading day (daily 23:30 ICT) plus the weekly
        # run, so a statement FHSC publishes late is picked up within a day
        # instead of up to a week. Intraday never requests statements.
        specs.update({endpoint: [(symbol, {"period": "quarterly"}) for symbol in symbols] for endpoint in ("balance_sheet", "income_statement", "cash_flow")})
        specs.update({endpoint: [(symbol, {"period": "annual"}) for symbol in symbols] for endpoint in (
            "income_statement_annual", "cash_flow_annual",
        )})
    if cadence == "weekly":
        specs["order_book"] = [(symbol, {}) for symbol in symbols]
    return specs


def _envelope(transport: DirectTransport, endpoint: str, source: str, symbol: str | None, parameters: dict[str, Any]) -> dict[str, Any]:
    """One provider answer as received.

    ADR-048: ``fetched_at`` is when the provider answered for this symbol, so no
    row is newer than it. It used to be the start of the whole collection, 8 to
    11 minutes before the last symbols of a live run were read. The release's
    ``created_at``/``collected_at`` stay the start of the collection.
    """
    try:
        rows = transport.fetch(endpoint, source, symbol, parameters)
        error = None
    except Exception as exc:
        rows, error = [], {"type": type(exc).__name__, "code": str(exc)[:160]}
    returned_at = datetime.now(UTC)
    received_at_for = getattr(transport, "received_at_for", None)
    received_at = received_at_for(endpoint, symbol) if callable(received_at_for) and error is None else None
    fetched_at = (received_at or returned_at).isoformat()
    envelope = {
        "schema_version": 1, "source": source, "endpoint": endpoint, "symbol": symbol,
        "parameters": parameters, "fetched_at": fetched_at, "status": "success" if rows else ("error" if error else "empty"),
        "row_count": len(rows), "raw_sha256": content_hash(rows), "rows": rows, "error": error,
    }
    pagination_for = getattr(transport, "pagination_for", None)
    pagination = pagination_for(endpoint, symbol) if callable(pagination_for) and error is None else None
    if pagination:
        envelope["provider_pagination"] = pagination
    return envelope


def trade_tape_envelopes(
    symbols: list[str], trading_date: date, not_after: datetime, fetched_at: str, tape_root: Path,
) -> list[dict[str, Any]]:
    """Embed the newest published same-session SSI trade-tape observation.

    ADR-016: the tape is collected from the SSI V3 stream by a separate job and
    published as immutable snapshots. Only an observation made no later than
    this collection's start is eligible, so a release never sees the future and
    a rescore of the release reads exactly the counters embedded here. Its
    ``fetched_at`` is that same cut-off: no counter here is newer.
    """
    parameters = {
        "trading_date": trading_date.isoformat(),
        "not_after": not_after.astimezone(ICT).isoformat(timespec="seconds"),
    }
    try:
        selected = select_tape(trading_date.isoformat(), not_after.astimezone(ICT), tape_root)
        error = None
    except Exception as exc:
        selected, error = None, {"type": type(exc).__name__, "code": str(exc)[:160]}
    rows_by_symbol, selection = selected if selected else ({}, None)
    envelopes = []
    for symbol in symbols:
        rows = [rows_by_symbol[symbol]] if symbol in rows_by_symbol else []
        envelope = {
            "schema_version": 1, "source": "SSI", "endpoint": "trade_tape", "symbol": symbol,
            "parameters": parameters, "fetched_at": fetched_at,
            "status": "success" if rows else ("error" if error else "empty"),
            "row_count": len(rows), "raw_sha256": content_hash(rows), "rows": rows, "error": error,
        }
        if selection:
            envelope["tape_selection"] = selection
        envelopes.append(envelope)
    return envelopes


def _release_id(created_at: datetime, signal_date: date, symbols: list[str], cadence: str) -> str:
    seed = content_hash({"date": signal_date.isoformat(), "symbols": symbols, "cadence": cadence, "created_at": created_at.isoformat()})[:8]
    return f"{created_at.strftime('%Y%m%dT%H%M%SZ')}-{seed}"


def collect_release(config: dict[str, Any], transport: DirectTransport, output_root: Path = RAW_ROOT, *, cadence: str = "weekly", signal_date: date | None = None, created_at: datetime | None = None, release_id: str | None = None, tape_root: Path | None = None) -> dict[str, Any]:
    if cadence not in {"intraday", "daily", "weekly", "history"}:
        raise ValueError("SSI_RAW_CADENCE_INVALID")
    created_at = (created_at or datetime.now(UTC)).astimezone(UTC)
    query_end = signal_date or created_at.astimezone(ICT).date()
    symbols = sorted({str(symbol).upper() for symbol in config["universe"]})
    if not symbols or any(not re.fullmatch(r"[A-Z0-9]{2,5}", symbol) for symbol in symbols):
        raise ValueError("SSI_RAW_UNIVERSE_INVALID")
    release_id = release_id or _release_id(created_at, query_end, symbols, cadence)
    if not RELEASE_RE.fullmatch(release_id):
        raise ValueError("SSI_RAW_RELEASE_ID_INVALID")
    final = output_root / "releases" / release_id
    staging = output_root / f".staging-{release_id}"
    if final.exists() or staging.exists():
        raise FileExistsError(f"SSI_RAW_IMMUTABLE_RELEASE_EXISTS:{release_id}")
    staging.mkdir(parents=True)
    started_at, datasets, values_by_endpoint = created_at.isoformat(), [], {}
    minimum = min(len(symbols), int(config["minimum_ohlcv_symbols"]))
    try:
        for endpoint, calls in _specs(config, query_end, cadence, enable_ssi_v2=bool(getattr(transport, "ssi_v2", None))).items():
            source, relative = ENDPOINTS[endpoint]
            values = []
            with ThreadPoolExecutor(max_workers=max(1, int(config.get("max_workers", 4)))) as pool:
                futures = [pool.submit(_envelope, transport, endpoint, source, symbol, params) for symbol, params in calls]
                values.extend(future.result() for future in as_completed(futures))
            values.sort(key=lambda value: str(value.get("symbol") or ""))
            values_by_endpoint[endpoint] = values
            metadata = write_jsonl(staging / relative, values)
            metadata["path"] = relative
            datasets.append(metadata)
            if endpoint == "index_ohlcv" and metadata["successful"] != 1:
                item = values[0] if values else {}
                detail = (item.get("error") or {}).get("code", "no_rows")
                raise RuntimeError(f"SSI_RAW_VNINDEX_MISSING:{detail}")
            if endpoint == "ohlcv" and metadata["successful"] < minimum:
                examples = [
                    f"{item.get('symbol')}={item.get('status')}:{(item.get('error') or {}).get('code', 'no_rows')}"
                    for item in values if item.get("status") != "success"
                ][:5]
                detail = "|".join(examples) or "no_failure_examples"
                raise RuntimeError(
                    f"SSI_RAW_OHLCV_COVERAGE_BELOW_MINIMUM:{metadata['successful']}:{minimum}:{detail}"
                )
            if cadence == "history" and endpoint == "index_ohlcv":
                short = [value.get("symbol") for value in values if value.get("status") == "success" and len({str(row.get("time") or "")[:10] for row in value["rows"]}) < 252]
                if short:
                    raise RuntimeError(f"SSI_HISTORY_INSUFFICIENT_BARS:{endpoint}:{len(short)}:{','.join(str(x) for x in short[:5])}")
        by_path = {item["path"]: item for item in datasets}
        ohlcv, index = by_path[ENDPOINTS["ohlcv"][1]], by_path[ENDPOINTS["index_ohlcv"][1]]
        if ohlcv["successful"] < minimum:
            examples = [
                f"{item.get('symbol')}={item.get('status')}:{(item.get('error') or {}).get('code', 'no_rows')}"
                for item in values_by_endpoint["ohlcv"]
                if item.get("status") != "success"
            ][:5]
            detail = "|".join(examples) or "no_failure_examples"
            raise RuntimeError(
                f"SSI_RAW_OHLCV_COVERAGE_BELOW_MINIMUM:{ohlcv['successful']}:{minimum}:{detail}"
            )
        if index["successful"] != 1:
            raise RuntimeError("SSI_RAW_VNINDEX_MISSING")
        session = derive_market_session(values_by_endpoint, query_end_date=query_end, cadence=cadence, collected_at=created_at, minimum_symbols=minimum)
        if cadence != "history":
            # ADR-041: the tape belongs to the market session this release
            # observes, not to the calendar day of collection. A run before the
            # open (a daily dispatched in the morning, the Sunday weekly)
            # observes the previous session and must embed that session's tape;
            # asking for today's date found none and scored depth from the book.
            values = trade_tape_envelopes(
                symbols, date.fromisoformat(session["market_signal_date"]), created_at, started_at,
                tape_root if tape_root is not None else output_root / "trade-tape",
            )
            values_by_endpoint["trade_tape"] = values
            metadata = write_jsonl(staging / ENDPOINTS["trade_tape"][1], values)
            metadata["path"] = ENDPOINTS["trade_tape"][1]
            datasets.append(metadata)
        history_coverage = sum(
            value.get("status") == "success" and len({str(row.get("time") or "")[:10] for row in value["rows"]}) >= 252
            for value in values_by_endpoint["ohlcv"]
        ) if cadence == "history" else None
        manifest = {
            "schema_version": 1, "namespace": "ssi-independent-raw", "release_id": release_id,
            "created_at": started_at, "collected_at": started_at, "collection_query_end_date": query_end.isoformat(),
            "signal_date": session["market_signal_date"], **session, "cadence": cadence,
            "sources": {"market": "SSI_DIRECT"} if cadence == "history" else {"market": "SSI_DIRECT", "fundamental": "FHSC_DIRECT"}, "universe": symbols,
            "datasets": datasets, "qc": {"status": "passed", "checks": {"ohlcv_successful": ohlcv["successful"], "ohlcv_minimum": minimum, "index_ohlcv_successful": index["successful"], **({"history_symbols_ge252": history_coverage} if cadence == "history" else {})}},
            "contract": {"payload": "provider_rows_only", "calculated_fields": [], "immutable": True, "gen6_dependency": False, "vnstock_dependency": False},
        }
        (staging / "manifest.json").write_bytes(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n")
        final.parent.mkdir(parents=True, exist_ok=True)
        staging.rename(final)
        verify_release(final)
        if cadence != "history":
            publish_pointer(output_root, release_id, started_at)
        return manifest
    except Exception:
        if staging.exists():
            shutil.rmtree(staging)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("collect", "verify"))
    parser.add_argument("--cadence", choices=("intraday", "daily", "weekly", "history"), default="daily")
    parser.add_argument("--history-days", type=int, default=1100)
    parser.add_argument("--raw-release-id")
    parser.add_argument("--signal-date")
    args = parser.parse_args()
    if args.command == "verify":
        release = RAW_ROOT / "releases" / str(args.raw_release_id)
        result = verify_release(release)
    else:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if args.cadence == "history":
            if not 400 <= args.history_days <= 1300:
                raise ValueError("SSI_HISTORY_DAYS_OUT_OF_RANGE")
            config["history_calendar_days"] = args.history_days
        result = collect_release(config, DirectTransport(config, require_fhsc=args.cadence != "history"), cadence=args.cadence, signal_date=date.fromisoformat(args.signal_date) if args.signal_date else None)
    print(json.dumps({"release_id": result["release_id"], "signal_date": result["signal_date"], "cadence": result["cadence"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
