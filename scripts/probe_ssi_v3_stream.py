"""One-shot, read-only SSI V3 stream scope probe. Never log tokens or ticks."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path
from typing import Any

from scripts.ssi_direct_collector import SsiClient

ROOT = Path(__file__).resolve().parents[1]


def _jwt_client_id_present(token: str) -> bool:
    try:
        body = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return isinstance(claims, dict) and any(claims.get(key) for key in ("client_id", "clientId", "cid"))
    except (IndexError, ValueError, TypeError):
        return False


def scope_summary(message: dict[str, Any]) -> dict[str, Any] | None:
    """Return only permission flags, never account identifiers or raw scope text."""
    candidates = [message]
    for key in ("data", "result", "message"):
        if isinstance(message.get(key), dict):
            candidates.append(message[key])
    for candidate in candidates:
        data, trading = candidate.get("data"), candidate.get("trading")
        if not isinstance(data, str) or not isinstance(trading, str):
            continue
        topics = {item.strip().lower() for item in data.split(";") if item.strip()}
        return {
            "status": "scope_received",
            "trade_scope": any(item.startswith("trade.") for item in topics),
            "trade_wildcard": "trade.*" in topics,
            "quote_scope": any(item.startswith("quote.") for item in topics),
        }
    return None


def main() -> None:
    from websocket import create_connection

    config = json.loads((ROOT / "config" / "ssi_raw.json").read_text(encoding="utf-8"))
    try:
        bearer = SsiClient(config)._headers()["Authorization"]
        token = bearer.removeprefix("Bearer ")
        client_id_present = _jwt_client_id_present(token)
    except Exception as exc:
        print(json.dumps({"status": "v3_auth_failed", "error_type": type(exc).__name__}))
        raise SystemExit(1) from None

    try:
        # The token stays in the TLS request header; no token-bearing URL or
        # provider message is written to the public Actions log.
        socket = create_connection(
            "wss://stream.ssi.com.vn", timeout=8,
            header=[f"Authorization: {bearer}"],
        )
        try:
            socket.send(json.dumps({"method": "LIST_SUBSCRIPTION"}))
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                socket.settimeout(max(.5, deadline - time.monotonic()))
                payload = json.loads(socket.recv())
                if not isinstance(payload, dict):
                    continue
                if payload.get("method") == "PING" and payload.get("channel") == "HEARTBEAT":
                    socket.send(json.dumps({
                        "method": "PONG", "channel": "HEARTBEAT", "time": payload.get("time"),
                    }))
                    continue
                summary = scope_summary(payload)
                if summary is not None:
                    print(json.dumps({**summary, "v3_jwt_client_id_claim": client_id_present}, sort_keys=True))
                    return
                if payload.get("error") or payload.get("code"):
                    print(json.dumps({"status": "stream_rejected", "v3_jwt_client_id_claim": client_id_present}))
                    raise SystemExit(1)
            print(json.dumps({"status": "scope_response_timeout", "v3_jwt_client_id_claim": client_id_present}))
            raise SystemExit(1)
        finally:
            socket.close()
    except SystemExit:
        raise
    except Exception as exc:
        # Exception strings may contain request headers. Print only the type.
        print(json.dumps({
            "status": "stream_connection_failed", "error_type": type(exc).__name__,
            "v3_jwt_client_id_claim": client_id_present,
        }, sort_keys=True))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
