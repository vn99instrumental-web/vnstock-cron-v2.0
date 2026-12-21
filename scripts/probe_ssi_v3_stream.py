"""One-shot, read-only SSI V3 stream scope probe. Never log tokens, topics or ticks.

Protocol follows the official SSI Node SDK ``@ssi.developer/ssi-sdk`` 3.4.2
(maintainer ssidevelopment@ssi.com.vn, published 2026-12-10):

* URL ``wss://stream.ssi.com.vn/ws/v3`` with ``Authorization: Bearer <token>``
  plus JSON ``Content-Type``/``Accept`` headers on the upgrade request.
* Token: ``POST /api/v3/auth/token`` with apiKey/apiSecret and no OTP, as the
  SDK does for market-data access (``auth.authenticate()``).
* Requests: ``{"method": "subscribe", "channel": "DATA", "topics": [...]}``,
  ``{"method": "list_subscription"}`` and
  ``{"method": "ping_pong", "channel": "HEARTBEAT", "topics": []}``.
* Frames: an ack has ``method`` and ``status`` but no ``topic``; a refusal has
  ``code`` plus ``msg``/``message``; a list reply has ``data``/``trading``
  strings joined by ``;`` and no ``topic``; a trade event has
  ``topic`` ``trade.<SYMBOL>`` and a ``data`` object with ``q`` (matched
  quantity per tick) and ``v`` (cumulative volume).

``list_subscription`` lists only this connection's current topics, not account
permissions, so scope is decided by the ack of a real ``trade`` subscribe.
"""
from __future__ import annotations

import argparse
import base64
import json
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STREAM_URL = "wss://stream.ssi.com.vn/ws/v3"
PROBE_SYMBOL = "FPT"
TRADE_TOPIC = f"trade.{PROBE_SYMBOL}"
# Allowlisted ack refusal categories from the SDK; server text is never printed.
ACK_CATEGORIES = (
    "Denied (account)", "Denied (scope)", "Invalid", "Rejected (subscription limit reached)",
)


def _jwt_client_id_present(token: str) -> bool:
    try:
        body = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return isinstance(claims, dict) and any(claims.get(key) for key in ("client_id", "clientId", "cid"))
    except (IndexError, ValueError, TypeError):
        return False


def is_ack(message: dict[str, Any]) -> bool:
    return "method" in message and "status" in message and "topic" not in message


def is_refusal(message: dict[str, Any]) -> bool:
    return not message.get("channel") and "code" in message and ("msg" in message or "message" in message)


def is_list_reply(message: dict[str, Any]) -> bool:
    return (
        not message.get("channel") and "topic" not in message and "id" not in message
        and ("trading" in message or "data" in message)
        and all(isinstance(message.get(key, ""), str) for key in ("trading", "data"))
    )


def ack_category(message: dict[str, Any]) -> str | None:
    """Return an allowlisted refusal category, ``"error"`` or ``None`` for an accepted ack."""
    text = " ".join(str(message.get(key) or "") for key in ("message", "msg")).lower()
    for category in ACK_CATEGORIES:
        if category.lower() in text:
            return category
    return "error" if str(message.get("status", "")).lower() != "ok" else None


def refusal_code(message: dict[str, Any]) -> int | None:
    try:
        code = int(message.get("code"))
    except (TypeError, ValueError):
        return None
    return code if 100 <= code <= 999_999 else None


def list_reply_counts(message: dict[str, Any]) -> dict[str, int]:
    def count(value: Any) -> int:
        return len([part for part in value.split(";") if part]) if isinstance(value, str) else 0
    return {"data_topics": count(message.get("data")), "trading_topics": count(message.get("trading"))}


def trade_payload(message: dict[str, Any]) -> dict[str, Any] | None:
    topic = message.get("topic")
    if not isinstance(topic, str) or not topic.upper().startswith(TRADE_TOPIC.upper()):
        return None
    data = message.get("data")
    return data if isinstance(data, dict) else None


def _positive(value: Any) -> bool:
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


class ProbeState:
    """Aggregates only counts and booleans that are safe for a public log."""

    def __init__(self) -> None:
        self.ack: dict[str, Any] | None = None
        self.refusal: int | None = None
        self.list_counts: dict[str, int] | None = None
        self.heartbeat_ack = False
        self.trade_frames = 0
        self.positive_quantity = 0
        self.cumulative_volume_present = 0
        self.other_frames = 0

    def observe(self, message: dict[str, Any]) -> None:
        if is_refusal(message):
            self.refusal = refusal_code(message) or 0
            return
        if is_ack(message):
            method = str(message.get("method", "")).lower()
            if message.get("channel") == "HEARTBEAT" or method == "ping_pong":
                self.heartbeat_ack = True
            elif method == "subscribe" and self.ack is None:
                category = ack_category(message)
                self.ack = {"ack_status": "ok" if category is None else "refused", "ack_category": category}
            return
        if is_list_reply(message):
            self.list_counts = list_reply_counts(message)
            return
        data = trade_payload(message)
        if data is None:
            self.other_frames += 1
            return
        self.trade_frames += 1
        self.positive_quantity += int(_positive(data.get("q")))
        self.cumulative_volume_present += int(_positive(data.get("v")))

    def summary(self) -> dict[str, Any]:
        if self.refusal is not None:
            status = "stream_refused"
        elif self.ack is None:
            status = "subscribe_ack_timeout"
        elif self.ack["ack_status"] != "ok":
            status = "trade_scope_denied"
        else:
            status = "trade_scope_granted"
        result: dict[str, Any] = {
            "status": status,
            "probe_topic": TRADE_TOPIC,
            "refusal_code": self.refusal,
            "heartbeat_ack": self.heartbeat_ack,
            "trade_frames": self.trade_frames,
            "trade_frames_positive_quantity": self.positive_quantity,
            "trade_frames_cumulative_volume": self.cumulative_volume_present,
            "other_frames": self.other_frames,
            "list_subscription": self.list_counts,
        }
        result.update(self.ack or {"ack_status": None, "ack_category": None})
        return result


def _send(socket: Any, payload: dict[str, Any]) -> None:
    socket.send(json.dumps(payload))


def run_session(socket: Any, state: ProbeState, window_seconds: float) -> None:
    _send(socket, {"method": "ping_pong", "channel": "HEARTBEAT", "topics": []})
    _send(socket, {"method": "subscribe", "channel": "DATA", "topics": [TRADE_TOPIC]})
    listed = False
    deadline = time.monotonic() + window_seconds
    while time.monotonic() < deadline and state.refusal is None:
        if state.ack is not None and state.ack["ack_status"] != "ok":
            break
        if state.ack is not None and not listed:
            _send(socket, {"method": "list_subscription"})
            listed = True
        socket.settimeout(max(.5, min(5.0, deadline - time.monotonic())))
        try:
            raw = socket.recv()
        except Exception as exc:  # timeout between ticks is normal
            if type(exc).__name__ == "WebSocketTimeoutException":
                continue
            raise
        try:
            message = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if isinstance(message, dict):
            state.observe(message)
    if state.ack is not None and state.ack["ack_status"] == "ok":
        _send(socket, {"method": "unsubscribe", "channel": "DATA", "topics": [TRADE_TOPIC]})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--window-seconds", type=float, default=30.0)
    args = parser.parse_args()
    window = min(max(args.window_seconds, 5.0), 120.0)

    from websocket import WebSocketBadStatusException, create_connection

    from scripts.ssi_direct_collector import SsiClient

    config = json.loads((ROOT / "config" / "ssi_raw.json").read_text(encoding="utf-8"))
    try:
        bearer = SsiClient(config)._headers()["Authorization"]
        client_id_present = _jwt_client_id_present(bearer.removeprefix("Bearer "))
    except Exception as exc:
        print(json.dumps({"status": "v3_auth_failed", "error_type": type(exc).__name__}))
        raise SystemExit(1) from None

    base = {"stream_url": STREAM_URL, "window_seconds": window, "v3_jwt_client_id_claim": client_id_present}
    try:
        # The token stays in the TLS request header; no token-bearing URL or
        # provider message is written to the public Actions log.
        socket = create_connection(
            STREAM_URL, timeout=15,
            header=[
                f"Authorization: {bearer}",
                "Content-Type: application/json",
                "Accept: application/json",
            ],
        )
    except WebSocketBadStatusException as exc:
        status = getattr(exc, "status_code", None)
        print(json.dumps({**base, "status": "handshake_rejected",
                          "handshake_http_status": status if isinstance(status, int) else None}, sort_keys=True))
        raise SystemExit(1) from None
    except Exception as exc:
        # Exception strings may contain request headers. Print only the type.
        print(json.dumps({**base, "status": "stream_connection_failed",
                          "error_type": type(exc).__name__}, sort_keys=True))
        raise SystemExit(1) from None

    state = ProbeState()
    try:
        run_session(socket, state, window)
    except Exception as exc:
        print(json.dumps({**base, **state.summary(), "status": "stream_session_failed",
                          "error_type": type(exc).__name__}, sort_keys=True))
        raise SystemExit(1) from None
    finally:
        socket.close()

    summary = {**base, **state.summary(), "handshake_http_status": 101}
    print(json.dumps(summary, sort_keys=True))
    if summary["status"] != "trade_scope_granted":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
