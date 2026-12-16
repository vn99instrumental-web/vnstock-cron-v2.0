import unittest

from scripts.probe_ssi_v3_stream import scope_summary


class StreamScopeTests(unittest.TestCase):
    def test_direct_scope_response(self):
        self.assertEqual(scope_summary({"trading": "order.123", "data": "trade.*;quote.*"}), {
            "status": "scope_received", "trade_scope": True,
            "trade_wildcard": True, "quote_scope": True,
        })

    def test_nested_scope_response(self):
        self.assertEqual(scope_summary({"data": {"trading": "", "data": "trade.FPT"}}), {
            "status": "scope_received", "trade_scope": True,
            "trade_wildcard": False, "quote_scope": False,
        })

    def test_market_event_is_not_a_scope_response(self):
        self.assertIsNone(scope_summary({"data": {"s": "FPT", "q": "1000"}}))


if __name__ == "__main__":
    unittest.main()
