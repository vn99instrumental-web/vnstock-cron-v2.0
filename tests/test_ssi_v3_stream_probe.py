import json
import unittest

from scripts.probe_ssi_v3_stream import (
    STREAM_URL, TRADE_TOPIC, ProbeState, ack_category, is_ack, is_list_reply,
    is_refusal, list_reply_counts, run_session,
)


class FakeSocket:
    def __init__(self, frames):
        self.frames = [json.dumps(frame) for frame in frames]
        self.sent = []

    def send(self, text):
        self.sent.append(json.loads(text))

    def settimeout(self, _seconds):
        pass

    def recv(self):
        if not self.frames:
            raise type("WebSocketTimeoutException", (Exception,), {})()
        return self.frames.pop(0)


class FrameClassificationTests(unittest.TestCase):
    def test_official_v3_url(self):
        self.assertEqual(STREAM_URL, "wss://stream.ssi.com.vn/ws/v3")

    def test_ack_frames(self):
        self.assertTrue(is_ack({"method": "subscribe", "channel": "DATA", "status": "ok"}))
        self.assertFalse(is_ack({"method": "subscribe", "status": "ok", "topic": "trade.FPT"}))

    def test_ack_category_is_allowlisted(self):
        self.assertIsNone(ack_category({"status": "ok", "message": "Subscribed to 1 topic(s)"}))
        self.assertEqual(ack_category({"status": "error", "message": "Denied (scope): trade.FPT"}), "Denied (scope)")
        self.assertEqual(ack_category({"status": "error", "message": "provider text"}), "error")

    def test_refusal_and_list_reply(self):
        self.assertTrue(is_refusal({"code": 403, "msg": "Forbidden"}))
        self.assertFalse(is_refusal({"channel": "DATA", "code": 1, "msg": "x"}))
        self.assertTrue(is_list_reply({"trading": "", "data": "trade.FPT;quote.FPT"}))
        self.assertFalse(is_list_reply({"topic": "trade.FPT", "data": {"q": 1}}))
        self.assertEqual(list_reply_counts({"trading": "", "data": "trade.FPT;quote.FPT"}),
                         {"data_topics": 2, "trading_topics": 0})


class SessionTests(unittest.TestCase):
    def test_granted_scope_counts_ticks_without_values(self):
        socket = FakeSocket([
            {"method": "ping_pong", "channel": "HEARTBEAT", "status": "ok", "message": "pong"},
            {"method": "subscribe", "channel": "DATA", "status": "ok", "message": "Subscribed to 1 topic(s)"},
            {"trading": "", "data": TRADE_TOPIC},
            {"channel": "DATA", "topic": TRADE_TOPIC, "data": {"s": "FPT", "q": 100, "v": 12000, "p": 48.3}},
            {"channel": "DATA", "topic": TRADE_TOPIC, "data": {"s": "FPT", "q": 0, "v": 12000}},
        ])
        state = ProbeState()
        run_session(socket, state, window_seconds=1)
        summary = state.summary()
        self.assertEqual(summary["status"], "trade_scope_granted")
        self.assertTrue(summary["heartbeat_ack"])
        self.assertEqual(summary["trade_frames"], 2)
        self.assertEqual(summary["trade_frames_positive_quantity"], 1)
        self.assertEqual(summary["list_subscription"], {"data_topics": 1, "trading_topics": 0})
        self.assertNotIn("48.3", json.dumps(summary))
        methods = [frame["method"] for frame in socket.sent]
        self.assertEqual(methods, ["ping_pong", "subscribe", "list_subscription", "unsubscribe"])
        self.assertEqual(socket.sent[1], {"method": "subscribe", "channel": "DATA", "topics": [TRADE_TOPIC]})

    def test_denied_scope_stops_early(self):
        socket = FakeSocket([{"method": "subscribe", "channel": "DATA", "status": "error",
                              "message": "Denied (scope): 1 topic(s)"}])
        state = ProbeState()
        run_session(socket, state, window_seconds=1)
        self.assertEqual(state.summary()["status"], "trade_scope_denied")
        self.assertEqual(state.summary()["ack_category"], "Denied (scope)")

    def test_refusal_frame(self):
        state = ProbeState()
        run_session(FakeSocket([{"code": 401, "msg": "Unauthorized"}]), state, window_seconds=1)
        self.assertEqual(state.summary()["status"], "stream_refused")
        self.assertEqual(state.summary()["refusal_code"], 401)


if __name__ == "__main__":
    unittest.main()
