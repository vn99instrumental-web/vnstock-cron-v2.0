from __future__ import annotations

import unittest

from scripts.ssi_direct_collector import DirectTransport, extract_rows, normalize_row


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


class SsiDirectCollectorTests(unittest.TestCase):
    def setUp(self):
        config = {"http_timeout_seconds":1, "http_max_attempts":1, "ssi_rate_per_second":100, "fhsc_rate_per_second":100}
        self.ssi, self.fhsc = FakeSsi(), FakeFhsc()
        self.transport = DirectTransport(config, ssi=self.ssi, fhsc=self.fhsc)

    def test_camel_case_payload_is_normalized_to_feature_contract(self):
        row = normalize_row({"tradingDate":"2026-11-25", "openPrice":"100", "highestPrice":"103", "lowestPrice":"99", "closePrice":"102", "totalMatchVolume":"1000"})
        self.assertEqual((row["time"], row["open"], row["high"], row["low"], row["close"], row["volume"]), ("2026-11-25",100,103,99,102,1000))

    def test_ssi_ohlcv_uses_official_v3_endpoint(self):
        rows = self.transport.fetch("ohlcv", "SSI", "FPT", {"start":"2026-01-01","end":"2026-11-25","interval":"1D"})
        self.assertEqual(self.ssi.calls[-1][0], "/api/v3/data/ohlc")
        self.assertEqual(self.ssi.calls[-1][1]["symbol"], "FPT")
        self.assertEqual(rows[0]["close"], 102)

    def test_foreign_and_session_reuse_one_ssi_summary_response(self):
        params = {"start":"2026-11-01", "end":"2026-11-25", "interval":"1D"}
        self.transport.fetch("foreign_flow", "SSI", "FPT", params)
        self.transport.fetch("session_stats", "SSI", "FPT", params)
        summary_calls = [call for call in self.ssi.calls if call[0] == "/api/v3/data/securitiesSummary"]
        self.assertEqual(len(summary_calls), 1)
    def test_fhsc_fundamental_uses_direct_statement_endpoint(self):
        self.transport.fetch("balance_sheet", "FHSC", "FPT", {})
        _, path, params = self.fhsc.calls[-1]
        self.assertEqual(path, "/market/v2/financial-statement/statement")
        self.assertEqual(params["type"], "balance-sheet")
        self.assertEqual(params["symbol"], "FPT")

    def test_nested_provider_data_extracts_rows_without_metadata(self):
        self.assertEqual(extract_rows({"data":{"items":[{"netValue":"12"}]}}), [{"net_value":12}])


if __name__ == "__main__":
    unittest.main()
