from __future__ import annotations

import io
import json
import tempfile
import unittest
from unittest import mock
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError

from scripts.ssi_direct_collector import (
    DirectTransport, JsonClient, SsiClient, SsiV2Client, _envelope, _specs, collect_release,
    extract_rows, normalize_row,
)


class FakeSsi:
    def __init__(self): self.calls = []
    def get(self, path, params):
        self.calls.append((path, params))
        if "securitiesByBoard" in path:
            return {"data": [{"stockSymbol":"FPT", "exchange":"HOSE"}]}
        return {"data": [{"tradingDate":"2026-11-25", "openPrice":"100", "highestPrice":"103", "lowestPrice":"99", "closePrice":"102", "totalMatchVolume":"1000"}]}


class FakeFhsc:
    def __init__(self): self.calls = []
    def request(self, method, path, params=None):
        self.calls.append((method, path, params))
        return {"data": [{"tradingDate":"2026-11-25", "netValue":"123"}]}


class FakeAuthHttp:
    def __init__(self): self.calls = []
    def request(self, method, path, **kwargs):
        self.calls.append((method, path, kwargs))
        return {"accessToken": "test-token"}


class FakeV2:
    def __init__(self): self.calls = []
    def daily_stock_price(self, symbol, day):
        self.calls.append((symbol, day))
        return [{"time": day, "total_buy_trade": 25, "total_buy_trade_volume": 5000}]


class MissingOhlcvTransport:
    def __init__(self): self.endpoints = []

    def fetch(self, endpoint, source, symbol, parameters):
        self.endpoints.append(endpoint)
        if endpoint == "reference":
            return [{"symbol": "FPT"}, {"symbol": "SSI"}]
        if endpoint == "index_ohlcv":
            return [{"time": "2026-12-01", "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
        if endpoint == "ohlcv":
            return []
        raise AssertionError(f"slow endpoint called after OHLC failure: {endpoint}")


class HistoricalSsiTransport:
    def __init__(self): self.calls = []

    def fetch(self, endpoint, source, symbol, parameters):
        self.calls.append((endpoint, source, symbol, parameters))
        if source != "SSI" or endpoint not in {"index_ohlcv", "ohlcv"}:
            raise AssertionError("history may only fetch SSI OHLC")
        from datetime import timedelta
        return [{"time": (date(2025, 1, 1) + timedelta(days=day)).isoformat(),
                 "open": 10000, "high": 10000, "low": 10000, "close": 10000, "volume": 1000}
                for day in range(260)]


class DailyAfterHistoryTransport:
    def fetch(self, endpoint, source, symbol, parameters):
        if endpoint in {"index_ohlcv", "ohlcv"}:
            return [{"time": "2025-09-18", "open": 10000, "high": 10000,
                     "low": 10000, "close": 10000, "volume": 1000}]
        return []


class SsiDirectCollectorTests(unittest.TestCase):
    def setUp(self):
        config = {"http_timeout_seconds":1, "http_max_attempts":1, "ssi_rate_per_second":100, "fhsc_rate_per_second":100}
        self.ssi, self.fhsc = FakeSsi(), FakeFhsc()
        self.transport = DirectTransport(config, ssi=self.ssi, fhsc=self.fhsc)

    def test_camel_case_payload_is_normalized_to_feature_contract(self):
        row = normalize_row({"tradingDate":"2026-11-25", "openPrice":"100", "highestPrice":"103", "lowestPrice":"99", "closePrice":"102", "totalMatchVolume":"1000"})
        self.assertEqual((row["time"], row["open"], row["high"], row["low"], row["close"], row["volume"]), ("2026-11-25",100,103,99,102,1000))

    def test_fastconnect_v2_daily_trade_counts_normalize_date_and_units(self):
        row = normalize_row({
            "TradingDate": "10/12/2026", "TotalBuyTrade": "25", "TotalBuyTradeVol": "5000",
            "TotalSellTrade": "15", "TotalSellTradeVol": "3000", "Time": None,
        })
        self.assertEqual(row["time"], "2026-12-10")
        self.assertEqual((row["total_buy_trade"], row["total_buy_trade_volume"]), (25, 5000))
        self.assertEqual((row["total_sell_trade"], row["total_sell_trade_volume"]), (15, 3000))

    def test_fastconnect_v2_uses_separate_optional_credentials(self):
        config = {"http_timeout_seconds": 1, "http_max_attempts": 1, "ssi_rate_per_second": 100,
                  "fhsc_rate_per_second": 100}
        v2 = FakeV2()
        transport = DirectTransport(config, ssi=self.ssi, fhsc=self.fhsc, ssi_v2=v2)
        rows = transport.fetch("session_trade_counts", "SSI", "FPT", {"end": "2026-12-10"})
        self.assertEqual(v2.calls, [("FPT", "2026-12-10")])
        self.assertEqual(rows[0]["total_buy_trade"], 25)

    def test_fastconnect_v2_auth_and_daily_request_contract(self):
        config = {"http_timeout_seconds": 1, "http_max_attempts": 1, "ssi_rate_per_second": 100}
        client = SsiV2Client(config, "v2-id", "v2-secret")
        client.http.request = mock.Mock(side_effect=[
            {"data": {"accessToken": "v2-token"}},
            {"data": [{"TradingDate": "10/12/2026", "TotalBuyTrade": "25"}]},
        ])
        rows = client.daily_stock_price("FPT", "2026-12-10")
        self.assertEqual(rows[0]["time"], "2026-12-10")
        auth, daily = client.http.request.call_args_list
        self.assertEqual(auth.args, ("POST", "/api/v2/Market/AccessToken"))
        self.assertEqual(auth.kwargs["body"], {"consumerID": "v2-id", "consumerSecret": "v2-secret"})
        self.assertEqual(daily.args, ("GET", "/api/v2/Market/DailyStockPrice"))
        self.assertEqual(daily.kwargs["params"]["fromDate"], "10/12/2026")
        self.assertEqual(daily.kwargs["params"]["toDate"], "10/12/2026")
        self.assertEqual(daily.kwargs["headers"], {"Authorization": "Bearer v2-token"})

    def test_fastconnect_v2_is_not_scheduled_without_credentials(self):
        config = {"market_history_calendar_days": 90, "flow_history_calendar_days": 45,
                  "universe": ["FPT"]}
        self.assertNotIn("session_trade_counts", _specs(config, date(2026, 12, 10), "daily"))
        enabled = _specs(config, date(2026, 12, 10), "daily", enable_ssi_v2=True)
        self.assertEqual(enabled["session_trade_counts"], [("FPT", {
            "start": "2026-12-10", "end": "2026-12-10",
        })])

    def test_history_collects_only_ssi_ohlc_without_changing_current_pointer(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = {"history_calendar_days": 1100, "market_history_calendar_days": 90,
                      "flow_history_calendar_days": 45, "minimum_ohlcv_symbols": 1,
                      "max_workers": 1, "universe": ["FPT"]}
            transport = HistoricalSsiTransport()
            manifest = collect_release(config, transport, root, cadence="history",
                                       signal_date=date(2025, 9, 17),
                                       created_at=datetime(2025, 9, 17, 9, tzinfo=timezone.utc))
            self.assertEqual([call[0] for call in transport.calls], ["index_ohlcv", "ohlcv"])
            self.assertEqual(manifest["sources"], {"market": "SSI_DIRECT"})
            self.assertFalse((root / "current.json").exists())
            self.assertEqual(manifest["datasets"][1]["successful"], 1)
            self.assertEqual(manifest["qc"]["checks"]["history_symbols_ge252"], 1)
            daily = collect_release(config, DailyAfterHistoryTransport(), root, cadence="daily",
                                    signal_date=date(2025, 9, 18),
                                    created_at=datetime(2025, 9, 18, 9, tzinfo=timezone.utc))
            from scripts.ssi_raw_features import load_ssi_market_history_through
            equity, index = load_ssi_market_history_through(root / "releases" / daily["release_id"])
            self.assertEqual(len(equity["FPT"]), 261)
            self.assertEqual(len(index), 261)

    def test_ssi_ohlcv_uses_official_v3_endpoint(self):
        rows = self.transport.fetch("ohlcv", "SSI", "FPT", {"start":"2026-01-01","end":"2026-11-25","interval":"1D"})
        self.assertEqual(self.ssi.calls[-1][0], "/api/v3/data/ohlc")
        self.assertEqual(self.ssi.calls[-1][1]["symbol"], "FPT")
        self.assertEqual(self.ssi.calls[-1][1]["from"], "2026/01/01 00:00:00")
        self.assertEqual(self.ssi.calls[-1][1]["to"], "2026/11/25 23:59:59")
        self.assertEqual(rows[0]["close"], 102)

    def test_ssi_v3_auth_uses_api_key_contract(self):
        config = {"http_timeout_seconds":1, "http_max_attempts":1, "ssi_rate_per_second":100}
        client = SsiClient(config, key="key", secret="secret")
        client.http = FakeAuthHttp()
        self.assertEqual(client._headers(), {"Authorization": "Bearer test-token"})
        body = client.http.calls[0][2]["body"]
        self.assertEqual(body, {"apiKey": "key", "apiSecret": "secret"})

    def test_ssi_intraday_uses_timestamp_contract(self):
        self.transport.fetch("ohlcv_intraday", "SSI", "FPT", {"start":"2026-11-25","end":"2026-11-25","interval":"5m"})
        params = self.ssi.calls[-1][1]
        self.assertEqual(params["from"], "2026/11/25 00:00:00")
        self.assertEqual(params["to"], "2026/11/25 23:59:59")

    def test_foreign_and_session_reuse_one_ssi_summary_response(self):
        params = {"start":"2026-11-01", "end":"2026-11-25", "interval":"1D"}
        self.transport.fetch("foreign_flow", "SSI", "FPT", params)
        self.transport.fetch("session_stats", "SSI", "FPT", params)
        summary_calls = [call for call in self.ssi.calls if call[0] == "/api/v3/data/securitiesSummary"]
        self.assertEqual(len(summary_calls), 1)
        self.assertEqual(summary_calls[0][1]["from"], "2026/11/01")
        self.assertEqual(summary_calls[0][1]["to"], "2026/11/25")
    def test_fhsc_fundamental_uses_direct_statement_endpoint(self):
        self.transport.fetch("balance_sheet", "FHSC", "FPT", {})
        _, path, params = self.fhsc.calls[-1]
        self.assertEqual(path, "/market/v2/financial-statement/statement")
        self.assertEqual(params["type"], "balance-sheet")
        self.assertEqual(params["symbol"], "FPT")
        self.assertEqual(params["period"], "quarterly")

    def test_fhsc_annual_cashflow_uses_provider_period(self):
        self.transport.fetch("cash_flow_annual", "FHSC", "FPT", {})
        _, path, params = self.fhsc.calls[-1]
        self.assertEqual(path, "/market/v2/financial-statement/statement")
        self.assertEqual(params["type"], "cash-flow")
        self.assertEqual(params["period"], "annual")
        self.assertEqual(params["symbol"], "FPT")

    def test_nested_provider_data_extracts_rows_without_metadata(self):
        self.assertEqual(extract_rows({"data":{"items":[{"netValue":"12"}]}}), [{"net_value":12}])

    def test_runtime_ohlcv_window_is_incremental(self):
        config = {
            "market_history_calendar_days": 90, "flow_history_calendar_days": 45,
            "universe": ["FPT"],
        }
        calls = _specs(config, date(2026, 12, 2), "daily")
        self.assertEqual(calls["ohlcv"][0][1]["start"], "2026-09-03")
        self.assertEqual(calls["ohlcv"][0][1]["end"], "2026-12-02")
        # BCTC is refreshed once per trading day by the daily cadence.
        self.assertEqual(calls["cash_flow_annual"][0][1]["period"], "annual")
        self.assertEqual(calls["balance_sheet"][0][1]["period"], "quarterly")
        self.assertNotIn("order_book", calls)
        intraday = _specs(config, date(2026, 12, 2), "intraday")
        self.assertFalse({
            "balance_sheet", "income_statement", "cash_flow",
            "income_statement_annual", "cash_flow_annual", "insider_deal",
        } & set(intraday))
        weekly = _specs(config, date(2026, 12, 2), "weekly")
        self.assertEqual(weekly["cash_flow_annual"][0][1]["period"], "annual")
        self.assertEqual(weekly["income_statement_annual"][0][1]["period"], "annual")
        self.assertEqual(weekly["balance_sheet"][0][1]["period"], "quarterly")

    def test_http_error_detail_is_sanitized_and_has_no_request_context(self):
        client = JsonClient("https://example.invalid", timeout=1, attempts=1, rate=100)
        error = HTTPError(
            "https://example.invalid/path?apiKey=secret", 400, "bad request", {},
            io.BytesIO(b'{"code":"INVALID_RANGE","message":"from/to exceeds limit"}'),
        )
        with mock.patch("scripts.ssi_direct_collector.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, r"PROVIDER_HTTP_400:INVALID_RANGE") as raised:
                client.request("GET", "/path", params={"apiKey": "secret"})
        self.assertNotIn("secret", str(raised.exception))

    def test_fhsc_429_body_pauses_shared_client_before_retry(self):
        client = JsonClient("https://example.invalid", timeout=1, attempts=2, rate=100)
        limited = HTTPError(
            "https://example.invalid/market", 429, "rate limited", {},
            io.BytesIO(b'{"message":"Rate limit exceeded. Retry after 3 seconds."}'),
        )
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"data":[]}'
        with mock.patch("scripts.ssi_direct_collector.urlopen", side_effect=[limited, response]), \
             mock.patch.object(client.limiter, "wait"), \
             mock.patch.object(client.limiter, "pause") as pause:
            self.assertEqual(client.request("GET", "/market"), {"data": []})
        self.assertGreaterEqual(pause.call_args.args[0], 5.0)

    def test_ohlcv_failure_stops_before_slow_fhsc_endpoints(self):
        config = {
            "market_history_calendar_days": 90, "flow_history_calendar_days": 45,
            "minimum_ohlcv_symbols": 2, "max_workers": 1, "universe": ["FPT", "SSI"],
        }
        transport = MissingOhlcvTransport()
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(RuntimeError, "SSI_RAW_OHLCV_COVERAGE_BELOW_MINIMUM"):
                collect_release(
                    config, transport, Path(temp), cadence="daily", signal_date=date(2026, 12, 2),
                    created_at=datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc),
                )
        self.assertEqual(set(transport.endpoints), {"reference", "index_ohlcv", "ohlcv"})


class PagedInsiderFhsc:
    """FHSC insider pages of 20 rows with data.pagination.total_pages."""

    def __init__(self, total_rows: int):
        self.total_rows = total_rows
        self.calls = []

    def request(self, method, path, params=None):
        self.calls.append((method, path, dict(params or {})))
        page = int((params or {}).get("page") or 1)
        total_pages = (self.total_rows + 19) // 20
        start = (page - 1) * 20
        items = [
            {"disclosure_id": f"dc_{index}", "side": "TRADE_BUY", "execution": {"date": "2026-12-01", "shares": 1}}
            for index in range(start, min(start + 20, self.total_rows))
        ]
        return {"data": {"items": items, "pagination": {"page": page, "page_size": 20, "total_pages": total_pages}}}


class FhscInsiderPagingTests(unittest.TestCase):
    def test_insider_reads_every_provider_page(self):
        fhsc = PagedInsiderFhsc(45)
        transport = DirectTransport({}, ssi=FakeSsi(), fhsc=fhsc)
        rows = transport.fetch("insider_deal", "FHSC", "MBB", {})
        self.assertEqual(len(rows), 45)
        self.assertEqual(len({row["disclosure_id"] for row in rows}), 45)
        self.assertEqual([call[2] for call in fhsc.calls], [{"page": 1}, {"page": 2}, {"page": 3}])
        self.assertEqual(transport.pagination_for("insider_deal", "MBB"), {
            "page_size_observed": 20, "pages_fetched": 3, "total_pages": 3,
            "truncated": False, "verified_empty": False,
        })

    def test_insider_page_cap_marks_truncation(self):
        transport = DirectTransport({}, ssi=FakeSsi(), fhsc=PagedInsiderFhsc(20 * 40))
        rows = transport.fetch("insider_deal", "FHSC", "MBB", {})
        self.assertEqual(len(rows), 20 * DirectTransport.FHSC_MAX_PAGES)
        self.assertTrue(transport.pagination_for("insider_deal", "MBB")["truncated"])

    def test_confirmed_empty_insider_is_recorded_in_envelope(self):
        transport = DirectTransport({}, ssi=FakeSsi(), fhsc=PagedInsiderFhsc(0))
        envelope = _envelope(transport, "insider_deal", "FHSC", "BID", {})
        self.assertEqual(envelope["status"], "empty")
        self.assertTrue(envelope["provider_pagination"]["verified_empty"])
        self.assertEqual(envelope["provider_pagination"]["total_pages"], 0)

    def test_non_paged_fhsc_endpoints_keep_their_request(self):
        fhsc = FakeFhsc()
        transport = DirectTransport({}, ssi=FakeSsi(), fhsc=fhsc)
        transport.fetch("proprietary_flow", "FHSC", "FPT", {"start": "2026-11-01", "end": "2026-12-01"})
        self.assertEqual(fhsc.calls[0][2], {"from": "2026-11-01", "to": "2026-12-01", "resolution": "1D"})
        self.assertIsNone(transport.pagination_for("proprietary_flow", "FPT"))


class StepClock(datetime):
    """``datetime`` whose ``now`` moves one minute on every call."""

    current = datetime(2026, 12, 24, 6, 27, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        cls.current += timedelta(minutes=1)
        return cls.current


class FetchTimeTests(unittest.TestCase):
    """ADR-048: ``fetched_at`` is when the provider answered for that symbol.

    On 24/12/2026 all 100 symbols of the 13:25 run carried 06:27:24Z, the start
    of the run, while 39 of them had a last bar at 13:30 and 58 at 13:35."""

    START = datetime(2026, 12, 24, 6, 27, tzinfo=timezone.utc)

    def setUp(self):
        StepClock.current = self.START
        patcher = mock.patch("scripts.ssi_direct_collector.datetime", StepClock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def minute(self, envelope):
        return (datetime.fromisoformat(envelope["fetched_at"]) - self.START).total_seconds() / 60

    def test_a_shared_response_keeps_the_time_it_was_received(self):
        transport = DirectTransport({}, ssi=FakeSsi(), fhsc=FakeFhsc())
        params = {"start": "2026-11-01", "end": "2026-12-24", "interval": "1D"}
        foreign = _envelope(transport, "foreign_flow", "SSI", "FPT", params)
        other = _envelope(transport, "foreign_flow", "SSI", "VCB", params)
        # session_stats reads FPT's foreign_flow response again, minutes later.
        stats = _envelope(transport, "session_stats", "SSI", "FPT", params)
        self.assertLess(self.minute(foreign), self.minute(other))
        self.assertEqual(stats["fetched_at"], foreign["fetched_at"])
        self.assertEqual(foreign["fetched_at"], transport.received_at_for("foreign_flow", "FPT").isoformat())

    def test_a_paged_answer_is_dated_by_its_last_page(self):
        transport = DirectTransport({}, ssi=FakeSsi(), fhsc=PagedInsiderFhsc(45))
        envelope = _envelope(transport, "insider_deal", "FHSC", "MBB", {})
        self.assertEqual(envelope["provider_pagination"]["pages_fetched"], 3)
        self.assertEqual(self.minute(envelope), 3)

    def test_a_failed_request_is_dated_when_it_failed(self):
        fhsc = FakeFhsc()
        transport = DirectTransport({}, ssi=FakeSsi(), fhsc=fhsc)
        good = _envelope(transport, "order_book", "FHSC", "FPT", {})
        with mock.patch.object(transport, "_cached", side_effect=RuntimeError("PROVIDER_HTTP_503")):
            failed = _envelope(transport, "order_book", "FHSC", "FPT", {})
        self.assertEqual(failed["status"], "error")
        self.assertGreater(self.minute(failed), self.minute(good))


class ReleaseFetchTimeTests(unittest.TestCase):
    def test_release_keeps_its_start_and_every_symbol_its_own_time(self):
        class Transport:
            """Two symbols; FPT is answered at 06:29, VCB at 06:36."""
            answered = {"FPT": "2026-12-24T06:29:00+00:00", "VCB": "2026-12-24T06:36:00+00:00"}

            def fetch(self, endpoint, source, symbol, parameters):
                if endpoint == "reference":
                    return [{"symbol": "FPT"}, {"symbol": "VCB"}]
                return [{"time": "2026-12-24", "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]

            def received_at_for(self, endpoint, symbol):
                return datetime.fromisoformat(self.answered.get(symbol, "2026-12-24T06:28:00+00:00"))

        started = datetime(2026, 12, 24, 6, 27, 24, tzinfo=timezone.utc)
        config = {"market_history_calendar_days": 90, "flow_history_calendar_days": 45,
                  "minimum_ohlcv_symbols": 2, "max_workers": 2, "universe": ["FPT", "VCB"]}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = collect_release(config, Transport(), root, cadence="intraday",
                                       signal_date=date(2026, 12, 24), created_at=started)
            release = root / "releases" / manifest["release_id"]

            def read(name):
                return [json.loads(line) for line in (release / name).read_text().splitlines()]

            for name in ("market/equity-ohlcv.jsonl", "market/order-book.jsonl"):
                self.assertEqual({row["symbol"]: row["fetched_at"] for row in read(name)}, Transport.answered)
            # The release keeps its start, and so does the embedded tape: that is
            # the cut-off its snapshot was selected by.
            self.assertEqual(manifest["created_at"], started.isoformat())
            self.assertEqual(manifest["collected_at"], started.isoformat())
            self.assertEqual({row["fetched_at"] for row in read("market/trade-tape.jsonl")}, {started.isoformat()})


if __name__ == "__main__":
    unittest.main()
