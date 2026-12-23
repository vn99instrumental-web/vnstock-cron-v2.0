"""SSI-owned same-session trade tape from the SSI V3 WebSocket stream.

Collector: it records direct SSI trade ticks and per-symbol session
aggregates in ``output/ssi/raw/trade-tape/<trading_date>/``. It does not change
any production score. ADR-016: intraday snapshots of the aggregates are frozen
and embedded into SSI raw releases as the same-session average-trade-size
denominator of ``depth_wall`` (``depth_tape_*``; production since ADR-017).

Protocol (official ``@ssi.developer/ssi-sdk`` 3.4.2): connect to
``wss://stream.ssi.com.vn/ws/v3`` with a key/secret V3 data token, subscribe
``trade.<SYMBOL>`` on channel ``DATA``. Each trade event carries ``q`` (matched
quantity of this tick), ``v`` (cumulative session volume) and ``si`` (B/S/U).
The server does not replay ticks after a reconnect, so every symbol is
reconciled against the cumulative ``v``: any jump larger than ``q`` is a gap
and the symbol is not marked complete.

No Gen 6, vnstock or FHSC data is read. Tokens, topics of accounts and raw
provider messages are never printed.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import signal
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "ssi_raw.json"
TAPE_ROOT = ROOT / "output" / "ssi" / "raw" / "trade-tape"
STREAM_URL = "wss://stream.ssi.com.vn/ws/v3"
ICT = timezone(timedelta(hours=7))
SCHEMA_VERSION = 1
SOURCE = "SSI_V3_STREAM_TRADE"
MAX_TOPICS_PER_CONNECTION = 100
MARK_EVERY_MINUTES = 5
CHECKPOINT_SECONDS = 60
HEARTBEAT_SECONDS = 30
ACK_CATEGORIES = (
    "Denied (account)", "Denied (scope)", "Invalid", "Rejected (subscription limit reached)",
)
COUNTER_FIELDS = (
    "ticks", "buy_trades", "sell_trades", "unclassified_trades",
    "buy_volume", "sell_volume", "unclassified_volume",
    "duplicates", "out_of_order", "inconsistent", "gap_events", "missed_volume",
    "no_cumulative_ticks",
)


class StreamRefused(RuntimeError):
    """The server refused the socket or the subscription."""

    def __init__(self, reason: str, code: int | None = None) -> None:
        super().__init__(reason)
        self.code = code


def _int(value: Any) -> int | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return int(round(number))


def now_ict() -> datetime:
    return datetime.now(ICT)


# ── frame classification (same contract as scripts/probe_ssi_v3_stream.py) ──
def is_ack(message: dict[str, Any]) -> bool:
    return "method" in message and "status" in message and "topic" not in message


def is_refusal(message: dict[str, Any]) -> bool:
    return not message.get("channel") and "code" in message and ("msg" in message or "message" in message)


def ack_category(message: dict[str, Any]) -> str | None:
    text = " ".join(str(message.get(key) or "") for key in ("message", "msg")).lower()
    for category in ACK_CATEGORIES:
        if category.lower() in text:
            return category
    return "error" if str(message.get("status", "")).lower() != "ok" else None


def trade_event(message: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    topic = message.get("topic")
    data = message.get("data")
    if not isinstance(topic, str) or not topic.lower().startswith("trade.") or not isinstance(data, dict):
        return None
    if "@" in topic or topic.lower().startswith("trade.index"):
        return None  # interval candles and index ticks are not equity trade ticks
    symbol = str(data.get("s") or topic.split(".", 1)[1]).strip().upper()
    return (symbol, data) if symbol else None


def side_of(data: dict[str, Any]) -> str:
    side = str(data.get("si") or "").strip().upper()
    return side if side in ("B", "S") else "U"


# ── per-symbol tape ─────────────────────────────────────────────────────────
class SymbolTape:
    """Session counters for one symbol, reconciled against cumulative volume."""

    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.counts = dict.fromkeys(COUNTER_FIELDS, 0)
        self.first_cumulative: int | None = None
        self.last_cumulative: int | None = None
        self.pre_join_volume: int | None = None
        self.first_tick_at: str | None = None
        self.last_tick_at: str | None = None

    def apply(self, data: dict[str, Any], received_at: str) -> bool:
        """Apply one tick. Return True when it was accepted (not a duplicate)."""
        quantity = _int(data.get("q"))
        cumulative = _int(data.get("v"))
        if quantity is None or quantity <= 0:
            self.counts["inconsistent"] += 1
            return False
        if cumulative is None:
            self.counts["no_cumulative_ticks"] += 1
        elif self.last_cumulative is None:
            self.first_cumulative = cumulative
            self.pre_join_volume = max(cumulative - quantity, 0)
        else:
            if cumulative == self.last_cumulative:
                self.counts["duplicates"] += 1
                return False
            if cumulative < self.last_cumulative:
                self.counts["out_of_order"] += 1
                return False
            expected = self.last_cumulative + quantity
            if cumulative > expected:
                self.counts["gap_events"] += 1
                self.counts["missed_volume"] += cumulative - expected
            elif cumulative < expected:
                self.counts["inconsistent"] += 1
        if cumulative is not None:
            self.last_cumulative = cumulative
        side = side_of(data)
        key = {"B": "buy", "S": "sell"}.get(side, "unclassified")
        self.counts["ticks"] += 1
        self.counts[f"{key}_trades"] += 1
        self.counts[f"{key}_volume"] += quantity
        self.first_tick_at = self.first_tick_at or received_at
        self.last_tick_at = received_at
        return True

    @property
    def captured_volume(self) -> int:
        return self.counts["buy_volume"] + self.counts["sell_volume"] + self.counts["unclassified_volume"]

    def complete(self) -> bool:
        """Every share of the cumulative session volume is accounted for by captured ticks."""
        return (
            self.last_cumulative is not None and self.last_cumulative > 0
            and self.pre_join_volume == 0 and self.counts["missed_volume"] == 0
            and self.counts["no_cumulative_ticks"] == 0 and self.counts["inconsistent"] == 0
            and self.captured_volume == self.last_cumulative
        )

    def row(self, trading_date: str, observed_at: str) -> dict[str, Any]:
        counts = self.counts
        active_trades = counts["buy_trades"] + counts["sell_trades"]
        active_volume = counts["buy_volume"] + counts["sell_volume"]
        reference = self.last_cumulative
        return {
            "symbol": self.symbol,
            "trading_date": trading_date,
            "observed_at": observed_at,
            "source": SOURCE,
            # session_trade_counts-compatible fields (active buy/sell trades only)
            "total_buy_trade": counts["buy_trades"],
            "total_sell_trade": counts["sell_trades"],
            "total_buy_trade_volume": counts["buy_volume"],
            "total_sell_trade_volume": counts["sell_volume"],
            "unclassified_trade": counts["unclassified_trades"],
            "unclassified_trade_volume": counts["unclassified_volume"],
            "average_active_trade_size": active_volume / active_trades if active_trades else None,
            "average_trade_size_all": self.captured_volume / counts["ticks"] if counts["ticks"] else None,
            "captured_volume": self.captured_volume,
            "reference_cumulative_volume": reference,
            "volume_coverage": self.captured_volume / reference if reference else None,
            "pre_join_volume": self.pre_join_volume,
            "missed_volume": counts["missed_volume"],
            "gap_events": counts["gap_events"],
            "duplicates": counts["duplicates"],
            "out_of_order": counts["out_of_order"],
            "inconsistent": counts["inconsistent"],
            "no_cumulative_ticks": counts["no_cumulative_ticks"],
            "first_tick_at": self.first_tick_at,
            "last_tick_at": self.last_tick_at,
            "complete": self.complete(),
        }

    def to_state(self) -> dict[str, Any]:
        return {
            "counts": dict(self.counts), "first_cumulative": self.first_cumulative,
            "last_cumulative": self.last_cumulative, "pre_join_volume": self.pre_join_volume,
            "first_tick_at": self.first_tick_at, "last_tick_at": self.last_tick_at,
        }

    @classmethod
    def from_state(cls, symbol: str, state: dict[str, Any]) -> "SymbolTape":
        tape = cls(symbol)
        for field in COUNTER_FIELDS:
            tape.counts[field] = int((state.get("counts") or {}).get(field) or 0)
        for field in ("first_cumulative", "last_cumulative", "pre_join_volume"):
            setattr(tape, field, _int(state.get(field)))
        tape.first_tick_at, tape.last_tick_at = state.get("first_tick_at"), state.get("last_tick_at")
        return tape


SAMPLE_SYMBOLS = ("FPT", "HPG", "VCB", "SSI", "MBB")


def _quantiles(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    ordered = sorted(values)
    pick = lambda share: ordered[min(len(ordered) - 1, int(share * (len(ordered) - 1) + .5))]
    return {"p10": round(pick(.1), 1), "p50": round(pick(.5), 1), "p90": round(pick(.9), 1)}


def quality(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate-only quality evidence that is safe for a public log."""
    totals = {key: sum(int(row[key] or 0) for row in rows) for key in (
        "total_buy_trade", "total_sell_trade", "unclassified_trade",
        "duplicates", "out_of_order", "inconsistent", "no_cumulative_ticks", "gap_events", "missed_volume",
    )}
    trades = totals["total_buy_trade"] + totals["total_sell_trade"] + totals["unclassified_trade"]
    return {
        **totals,
        "side_share": {
            "buy": round(totals["total_buy_trade"] / trades, 3) if trades else None,
            "sell": round(totals["total_sell_trade"] / trades, 3) if trades else None,
            "unclassified": round(totals["unclassified_trade"] / trades, 3) if trades else None,
        },
        "average_active_trade_size": _quantiles([
            row["average_active_trade_size"] for row in rows if row["average_active_trade_size"]]),
        "sample_average_active_trade_size": {
            row["symbol"]: round(row["average_active_trade_size"], 1)
            for row in rows if row["symbol"] in SAMPLE_SYMBOLS and row["average_active_trade_size"]
        },
    }


class TapeBook:
    """All symbols of one trading date plus stream health counters."""

    def __init__(self, trading_date: str, universe: list[str]) -> None:
        self.trading_date = trading_date
        self.universe = sorted({symbol.upper() for symbol in universe})
        self.tapes = {symbol: SymbolTape(symbol) for symbol in self.universe}
        self.health = {
            "connections": 0, "reconnects": 0, "frames": 0, "trade_frames": 0,
            "foreign_symbol_frames": 0, "subscribe_acks_ok": 0, "subscribe_refusals": 0,
            "heartbeat_acks": 0, "runs": 0,
        }
        self.marks: list[dict[str, Any]] = []
        self.ticks: list[dict[str, Any]] = []
        self.store_ticks = True

    def observe(self, message: dict[str, Any], received_at: str) -> None:
        self.health["frames"] += 1
        if is_refusal(message):
            code = _int(message.get("code"))
            raise StreamRefused(f"STREAM_REFUSED_{code if code is not None else 'UNKNOWN'}", code)
        if is_ack(message):
            method = str(message.get("method", "")).lower()
            if message.get("channel") == "HEARTBEAT" or method == "ping_pong":
                self.health["heartbeat_acks"] += 1
            elif method == "subscribe":
                category = ack_category(message)
                if category is None:
                    self.health["subscribe_acks_ok"] += 1
                else:
                    self.health["subscribe_refusals"] += 1
                    raise StreamRefused(f"SUBSCRIBE_REFUSED:{category}")
            return
        event = trade_event(message)
        if event is None:
            return
        symbol, data = event
        tape = self.tapes.get(symbol)
        if tape is None:
            self.health["foreign_symbol_frames"] += 1
            return
        self.health["trade_frames"] += 1
        if tape.apply(data, received_at) and self.store_ticks:
            self.ticks.append({
                "symbol": symbol, "received_at": received_at, "t": data.get("t"),
                "p": data.get("p"), "q": data.get("q"), "v": data.get("v"), "si": data.get("si"),
            })

    def mark(self, observed_at: str) -> None:
        for symbol in self.universe:
            row = self.tapes[symbol].row(self.trading_date, observed_at)
            self.marks.append({key: row[key] for key in (
                "symbol", "observed_at", "total_buy_trade", "total_sell_trade",
                "total_buy_trade_volume", "total_sell_trade_volume", "unclassified_trade",
                "unclassified_trade_volume", "reference_cumulative_volume", "captured_volume",
                "pre_join_volume", "missed_volume", "complete",
            )})

    def rows(self, observed_at: str) -> list[dict[str, Any]]:
        return [self.tapes[symbol].row(self.trading_date, observed_at) for symbol in self.universe]

    def summary(self, observed_at: str) -> dict[str, Any]:
        rows = self.rows(observed_at)
        traded = [row for row in rows if row["reference_cumulative_volume"]]
        return {
            "trading_date": self.trading_date, "observed_at": observed_at,
            "symbols": len(rows), "symbols_with_ticks": sum(1 for row in rows if row["first_tick_at"]),
            "symbols_traded": len(traded), "symbols_complete": sum(1 for row in rows if row["complete"]),
            "symbols_with_gaps": sum(1 for row in rows if row["missed_volume"]),
            "symbols_joined_late": sum(1 for row in rows if row["pre_join_volume"]),
            "ticks": sum(tape.counts["ticks"] for tape in self.tapes.values()),
            "quality": quality(rows),
            "health": dict(self.health),
        }

    def to_state(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION, "trading_date": self.trading_date,
            "universe": self.universe, "health": dict(self.health),
            "tapes": {symbol: tape.to_state() for symbol, tape in self.tapes.items()},
        }

    @classmethod
    def from_state(cls, state: dict[str, Any], universe: list[str]) -> "TapeBook":
        book = cls(str(state["trading_date"]), universe)
        for key, value in (state.get("health") or {}).items():
            if key in book.health:
                book.health[key] = int(value or 0)
        for symbol, tape_state in (state.get("tapes") or {}).items():
            if symbol in book.tapes:
                book.tapes[symbol] = SymbolTape.from_state(symbol, tape_state)
        return book


# ── storage ─────────────────────────────────────────────────────────────────
def _atomic_write(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(body)
    os.replace(temp, path)


def _jsonl_gz(rows: list[dict[str, Any]]) -> bytes:
    text = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for row in rows)
    return gzip.compress(text.encode("utf-8"), mtime=0)


def _read_jsonl_gz(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in gzip.decompress(path.read_bytes()).decode("utf-8").splitlines() if line]


def day_dir(trading_date: str, root: Path = TAPE_ROOT) -> Path:
    return root / trading_date


def save(book: TapeBook, run_label: str, observed_at: str, root: Path = TAPE_ROOT, final: bool = False) -> dict[str, Any]:
    directory = day_dir(book.trading_date, root)
    _atomic_write(directory / "state.json", json.dumps(book.to_state(), sort_keys=True).encode("utf-8"))
    existing_marks = _read_jsonl_gz(directory / "marks.jsonl.gz")
    seen = {(row["symbol"], row["observed_at"]) for row in existing_marks}
    merged_marks = existing_marks + [row for row in book.marks if (row["symbol"], row["observed_at"]) not in seen]
    _atomic_write(directory / "marks.jsonl.gz", _jsonl_gz(merged_marks))
    book.marks = []
    if book.store_ticks and book.ticks:
        _atomic_write(directory / "ticks" / f"{run_label}.jsonl.gz", _jsonl_gz(book.ticks))
    rows = book.rows(observed_at)
    _atomic_write(directory / "session-trade-counts.jsonl", "".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows).encode("utf-8"))
    summary = book.summary(observed_at)
    files = sorted(path for path in directory.rglob("*") if path.is_file() and path.name != "manifest.json" and not path.name.endswith(".tmp"))
    manifest = {
        "schema_version": SCHEMA_VERSION, "namespace": "ssi-trade-tape", "source": SOURCE,
        "stream_url": STREAM_URL, "final": final, "summary": summary,
        "contract": {"gen6_dependency": False, "vnstock_dependency": False, "fhsc_dependency": False,
                     "scoring_input": True, "shadow": False},
        "files": {path.relative_to(directory).as_posix(): {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size,
        } for path in files},
    }
    _atomic_write(directory / "manifest.json", json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8"))
    return summary


def load_or_create(trading_date: str, universe: list[str], root: Path = TAPE_ROOT) -> TapeBook:
    state_path = day_dir(trading_date, root) / "state.json"
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("trading_date") == trading_date and state.get("schema_version") == SCHEMA_VERSION:
            return TapeBook.from_state(state, universe)
    return TapeBook(trading_date, universe)


def verify_day(trading_date: str, root: Path = TAPE_ROOT) -> dict[str, Any]:
    directory = day_dir(trading_date, root)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    for relative, meta in manifest["files"].items():
        body = (directory / relative).read_bytes()
        if hashlib.sha256(body).hexdigest() != meta["sha256"] or len(body) != meta["bytes"]:
            raise RuntimeError(f"TRADE_TAPE_HASH_MISMATCH:{relative}")
    contract = manifest.get("contract") or {}
    if contract.get("gen6_dependency") is not False or contract.get("vnstock_dependency") is not False:
        raise RuntimeError("TRADE_TAPE_BOUNDARY")
    return manifest["summary"]


# ── intraday snapshots (ADR-016) ────────────────────────────────────────────
# The collector rewrites session-trade-counts.jsonl every checkpoint. Before
# each intraday SSI run the workflow freezes a copy as snapshots/<HHMM>.jsonl
# and publishes it, so a raw release can embed one immutable, hash-verified
# same-session tape observation. A snapshot is written once and never replaced.
SNAPSHOT_DIR = "snapshots"
# Rows embedded into a raw release keep only provider-derived counters and
# their quality evidence, never averages: depth_wall is calculated downstream.
EMBEDDED_ROW_FIELDS = (
    "symbol", "trading_date", "observed_at", "source",
    "total_buy_trade", "total_sell_trade", "total_buy_trade_volume", "total_sell_trade_volume",
    "unclassified_trade", "unclassified_trade_volume", "captured_volume", "reference_cumulative_volume",
    "pre_join_volume", "missed_volume", "gap_events", "duplicates", "out_of_order", "inconsistent",
    "no_cumulative_ticks", "first_tick_at", "last_tick_at", "complete",
)


def _valid_label(label: str) -> bool:
    return len(label) == 4 and label.isdigit() and 0 <= int(label[:2]) <= 23 and 0 <= int(label[2:]) <= 59


def _parse_rows(body: bytes) -> list[dict[str, Any]]:
    return [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]


def write_snapshot(
    trading_date: str, label: str, source_root: Path = TAPE_ROOT, dest_root: Path | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Freeze the current session aggregates as an immutable snapshot."""
    if not _valid_label(label):
        raise ValueError("TRADE_TAPE_SNAPSHOT_LABEL_INVALID")
    body = (day_dir(trading_date, source_root) / "session-trade-counts.jsonl").read_bytes()
    rows = _parse_rows(body)
    if not rows:
        raise RuntimeError("TRADE_TAPE_SNAPSHOT_EMPTY")
    if any(row.get("trading_date") != trading_date for row in rows):
        raise RuntimeError("TRADE_TAPE_SNAPSHOT_DATE_MISMATCH")
    directory = day_dir(trading_date, dest_root or source_root) / SNAPSHOT_DIR
    rows_path, meta_path = directory / f"{label}.jsonl", directory / f"{label}.json"
    if rows_path.exists() or meta_path.exists():
        raise FileExistsError(f"TRADE_TAPE_SNAPSHOT_IMMUTABLE:{trading_date}/{label}")
    meta = {
        "schema_version": SCHEMA_VERSION, "namespace": "ssi-trade-tape-snapshot", "source": SOURCE,
        "trading_date": trading_date, "label": label,
        "observed_at": max(str(row.get("observed_at") or "") for row in rows),
        "rows_file": rows_path.name, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
        "symbols": len(rows),
        "symbols_traded": sum(1 for row in rows if row.get("reference_cumulative_volume")),
        "symbols_complete": sum(1 for row in rows if row.get("complete") is True),
        "run_id": run_id,
        "contract": {"gen6_dependency": False, "vnstock_dependency": False, "fhsc_dependency": False,
                     "immutable": True, "shadow": False},
    }
    _atomic_write(rows_path, body)
    _atomic_write(meta_path, json.dumps(meta, indent=2, sort_keys=True).encode("utf-8"))
    return meta


def _snapshot_candidates(trading_date: str, root: Path) -> list[dict[str, Any]]:
    directory = day_dir(trading_date, root)
    candidates: list[dict[str, Any]] = []
    for meta_path in sorted((directory / SNAPSHOT_DIR).glob("*.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        body = (meta_path.parent / str(meta.get("rows_file") or "")).read_bytes()
        if hashlib.sha256(body).hexdigest() != meta.get("sha256") or meta.get("trading_date") != trading_date:
            raise RuntimeError(f"TRADE_TAPE_SNAPSHOT_HASH_MISMATCH:{meta_path.name}")
        candidates.append({"kind": "intraday_snapshot", "label": meta.get("label"),
                           "observed_at": str(meta["observed_at"]), "sha256": meta["sha256"],
                           "run_id": meta.get("run_id"), "body": body})
    manifest_path = directory / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        meta = (manifest.get("files") or {}).get("session-trade-counts.jsonl")
        if manifest.get("final") is True and meta:
            body = (directory / "session-trade-counts.jsonl").read_bytes()
            if hashlib.sha256(body).hexdigest() != meta.get("sha256"):
                raise RuntimeError("TRADE_TAPE_HASH_MISMATCH:session-trade-counts.jsonl")
            candidates.append({"kind": "session_final", "label": "final",
                               "observed_at": str((manifest.get("summary") or {}).get("observed_at") or ""),
                               "sha256": meta["sha256"], "run_id": None, "body": body})
    return candidates


def select_tape(trading_date: str, not_after: datetime, root: Path = TAPE_ROOT) -> tuple[dict[str, dict[str, Any]], dict[str, Any]] | None:
    """Newest same-session tape observation made no later than ``not_after``.

    Returns per-symbol embedded rows and the selection evidence, or None when
    no published observation of that trading date exists yet. Deterministic for
    a given repository state: snapshots are immutable and ordered by time.
    """
    usable = []
    for candidate in _snapshot_candidates(trading_date, root):
        try:
            observed = datetime.fromisoformat(candidate["observed_at"])
        except ValueError:
            continue
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=ICT)
        if observed <= not_after:
            usable.append((observed, candidate))
    if not usable:
        return None
    _, chosen = max(usable, key=lambda item: (item[0], item[1]["kind"] == "session_final"))
    rows = {}
    for row in _parse_rows(chosen["body"]):
        if row.get("trading_date") == trading_date and row.get("symbol"):
            rows[str(row["symbol"]).upper()] = {key: row.get(key) for key in EMBEDDED_ROW_FIELDS}
    evidence = {key: chosen[key] for key in ("kind", "label", "observed_at", "sha256", "run_id")}
    evidence["trading_date"] = trading_date
    return rows, evidence


# ── collection legs ─────────────────────────────────────────────────────────
# One session is collected in two GitHub Actions jobs (morning, afternoon) so
# each job stays far below the 6-hour job limit and the morning tape is
# committed at the lunch break. The morning leg ends with a resumable
# checkpoint (not the session final); the afternoon leg resumes state.json.
LEG_MAX_MINUTES = 290
LEGS = ("morning", "afternoon")


def _hhmm(value: str) -> tuple[int, int]:
    text = str(value or "").strip()
    if len(text) != 5 or text[2] != ":" or not (text[:2] + text[3:]).isdigit():
        raise ValueError(f"TRADE_TAPE_TIME_INVALID:{text}")
    hour, minute = int(text[:2]), int(text[3:])
    if hour > 23 or minute > 59:
        raise ValueError(f"TRADE_TAPE_TIME_INVALID:{text}")
    return hour, minute


def plan_leg(leg: str, stop_at: str, split_at: str, max_minutes: str | int, now: datetime) -> dict[str, Any]:
    """Collection window of one leg of the session (pure; ``now`` is ICT)."""
    if leg not in LEGS:
        raise ValueError(f"TRADE_TAPE_LEG_INVALID:{leg}")
    stop, split = _hhmm(stop_at), _hhmm(split_at)
    cap = int(str(max_minutes).strip())
    if not 1 <= cap <= 345:
        raise ValueError(f"TRADE_TAPE_MAX_MINUTES_INVALID:{cap}")
    two_legs = stop > split
    if leg == "morning":
        leg_stop, interim = min(stop, split), two_legs
    else:
        leg_stop, interim = stop, False
    leg_stop_text = f"{leg_stop[0]:02d}:{leg_stop[1]:02d}"
    current = now.astimezone(ICT)
    plan = {"leg": leg, "stop_at": leg_stop_text, "max_minutes": min(cap, LEG_MAX_MINUTES),
            "interim": interim, "collect": True, "reason": "collect"}
    if leg == "afternoon" and not two_legs:
        plan.update(collect=False, reason="single_leg_session")
    elif (current.hour, current.minute) >= leg_stop:
        plan.update(collect=False, reason="leg_window_passed")
    return plan


# ── stream loop ─────────────────────────────────────────────────────────────
def subscribe_frames(symbols: list[str]) -> list[dict[str, Any]]:
    if len(symbols) > MAX_TOPICS_PER_CONNECTION:
        raise ValueError("TOO_MANY_TOPICS_FOR_ONE_CONNECTION")
    return [{"method": "subscribe", "channel": "DATA", "topics": [f"trade.{symbol}" for symbol in symbols]}]


def next_mark(after: datetime) -> datetime:
    minute = (after.minute // MARK_EVERY_MINUTES + 1) * MARK_EVERY_MINUTES
    return after.replace(second=0, microsecond=0) + timedelta(minutes=minute - after.minute)


def run_stream(
    book: TapeBook, stop_at: datetime, token_provider: Callable[[bool], str],
    connect: Callable[[str], Any], run_label: str, root: Path = TAPE_ROOT,
    clock: Callable[[], datetime] = now_ict, sleep: Callable[[float], None] = time.sleep,
    log: Callable[[dict[str, Any]], None] = lambda item: print(json.dumps(item, sort_keys=True), flush=True),
    final: bool = True,
) -> dict[str, Any]:
    """Stream until ``stop_at``. ``final=False`` ends with a resumable
    checkpoint instead of the session final, for a collection leg that a later
    leg of the same session resumes from ``state.json``."""
    stopping = {"flag": False}

    def _stop(*_args: Any) -> None:
        stopping["flag"] = True

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, _stop)
        except ValueError:  # not the main thread (tests)
            pass

    book.health["runs"] += 1
    attempt, auth_retried, force_refresh = 0, False, False
    mark_at = next_mark(clock())
    checkpoint_at = time.monotonic() + CHECKPOINT_SECONDS
    while not stopping["flag"] and clock() < stop_at:
        try:
            socket = connect(token_provider(force_refresh))
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            if status in (401, 403) and not auth_retried:
                auth_retried, force_refresh = True, True
                continue
            if status in (401, 403):
                raise StreamRefused(f"HANDSHAKE_{status}") from None
            attempt += 1
            wait = 30.0 if status == 429 else min(60.0, 2.0 * 2 ** min(attempt, 5))
            log({"event": "connect_failed", "error_type": type(exc).__name__, "http_status": status,
                 "attempt": attempt, "retry_in_seconds": wait})
            sleep(wait)
            continue
        force_refresh = False
        book.health["connections"] += 1
        if book.health["connections"] > 1:
            book.health["reconnects"] += 1
        connected_at = time.monotonic()
        try:
            for frame in subscribe_frames(book.universe):
                socket.send(json.dumps(frame))
            heartbeat_at = time.monotonic()
            while not stopping["flag"] and clock() < stop_at:
                if time.monotonic() >= heartbeat_at:
                    socket.send(json.dumps({"method": "ping_pong", "channel": "HEARTBEAT", "topics": []}))
                    heartbeat_at = time.monotonic() + HEARTBEAT_SECONDS
                socket.settimeout(2.0)
                try:
                    raw = socket.recv()
                except Exception as exc:
                    if type(exc).__name__ == "WebSocketTimeoutException":
                        raw = None
                    else:
                        raise
                current = clock()
                if raw:
                    try:
                        message = json.loads(raw)
                    except (TypeError, ValueError):
                        message = None
                    if isinstance(message, dict):
                        book.observe(message, current.isoformat(timespec="seconds"))
                if current >= mark_at:
                    book.mark(mark_at.isoformat(timespec="seconds"))
                    mark_at = next_mark(current)
                if time.monotonic() >= checkpoint_at:
                    summary = save(book, run_label, current.isoformat(timespec="seconds"), root)
                    log({"event": "checkpoint", **{k: summary[k] for k in (
                        "symbols_with_ticks", "symbols_complete", "symbols_with_gaps", "ticks")},
                        "reconnects": book.health["reconnects"]})
                    checkpoint_at = time.monotonic() + CHECKPOINT_SECONDS
        except StreamRefused as exc:
            if exc.code == 429:
                log({"event": "stream_rate_limited", "retry_in_seconds": 30})
                sleep(30.0)
                continue
            if exc.code in (401, 403) and not auth_retried:
                auth_retried, force_refresh = True, True
                continue
            raise
        except Exception as exc:
            log({"event": "stream_dropped", "error_type": type(exc).__name__})
            if time.monotonic() - connected_at >= 10:
                attempt = 0
            attempt += 1
            sleep(min(60.0, 2.0 * 2 ** min(attempt, 5)))
        finally:
            try:
                socket.close()
            except Exception:
                pass
    final_at = clock().isoformat(timespec="seconds")
    book.mark(final_at)
    return save(book, run_label, final_at, root, final=final)


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect the SSI V3 trade tape (depth_wall input, ADR-017).")
    sub = parser.add_subparsers(dest="command", required=True)
    collect = sub.add_parser("collect")
    collect.add_argument("--stop-at", default="14:50", help="ICT HH:MM to stop collecting today")
    collect.add_argument("--max-minutes", type=float, default=350.0)
    collect.add_argument("--no-ticks", action="store_true", help="Keep aggregates only, not the tick file")
    collect.add_argument("--interim", action="store_true",
                         help="End with a resumable checkpoint, not the session final (a later leg resumes it)")
    verify = sub.add_parser("verify")
    verify.add_argument("--date", default=None)
    snapshot = sub.add_parser("snapshot", help="Freeze current aggregates as an immutable intraday snapshot")
    snapshot.add_argument("--label", required=True, help="Slot label HHMM (ICT)")
    snapshot.add_argument("--date", default=None)
    snapshot.add_argument("--dest", default=None, help="Trade-tape root to write into (a publish worktree)")
    plan = sub.add_parser("plan", help="Collection window of one leg (morning/afternoon)")
    plan.add_argument("--leg", required=True, choices=LEGS)
    plan.add_argument("--stop-at", required=True, help="ICT HH:MM end of the whole session collection")
    plan.add_argument("--split-at", required=True, help="ICT HH:MM where the morning leg hands over")
    plan.add_argument("--max-minutes", required=True)
    args = parser.parse_args()

    if args.command == "plan":
        result = plan_leg(args.leg, args.stop_at, args.split_at, args.max_minutes, now_ict())
        output = os.getenv("GITHUB_OUTPUT")
        if output:
            with open(output, "a", encoding="utf-8") as handle:
                for key in ("collect", "stop_at", "max_minutes", "interim"):
                    value = result[key]
                    handle.write(f"{key}={str(value).lower() if isinstance(value, bool) else value}\n")
        print(json.dumps(result, sort_keys=True), flush=True)
        return

    if args.command == "verify":
        print(json.dumps(verify_day(args.date or now_ict().date().isoformat()), sort_keys=True))
        return
    if args.command == "snapshot":
        meta = write_snapshot(args.date or now_ict().date().isoformat(), args.label,
                              dest_root=Path(args.dest) if args.dest else None,
                              run_id=os.getenv("GITHUB_RUN_ID"))
        print(json.dumps({key: meta[key] for key in (
            "trading_date", "label", "observed_at", "symbols", "symbols_traded", "symbols_complete")},
            sort_keys=True), flush=True)
        return

    from websocket import create_connection

    from scripts.ssi_direct_collector import SsiClient

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    universe = [str(symbol).upper() for symbol in config["universe"]]
    start = now_ict()
    hour, minute = (int(part) for part in args.stop_at.split(":"))
    stop_at = min(start.replace(hour=hour, minute=minute, second=0, microsecond=0),
                  start + timedelta(minutes=max(1.0, args.max_minutes)))
    if stop_at <= start:
        print(json.dumps({"status": "nothing_to_collect", "stop_at": stop_at.isoformat()}))
        return
    client = SsiClient(config)

    def token_provider(force_refresh: bool) -> str:
        if force_refresh:
            client.token = None
        return client._headers()["Authorization"]

    def connect(bearer: str) -> Any:
        return create_connection(STREAM_URL, timeout=15, header=[
            f"Authorization: {bearer}", "Content-Type: application/json", "Accept: application/json",
        ])

    book = load_or_create(start.date().isoformat(), universe)
    book.store_ticks = not args.no_ticks
    run_label = start.strftime("%H%M%S") + f"-{os.getenv('GITHUB_RUN_ID', 'local')}"
    print(json.dumps({"event": "start", "trading_date": book.trading_date, "symbols": len(book.universe),
                      "stop_at": stop_at.isoformat(timespec="minutes"), "resumed_runs": book.health["runs"],
                      "interim": args.interim}), flush=True)
    try:
        summary = run_stream(book, stop_at, token_provider, connect, run_label, final=not args.interim)
    except StreamRefused as exc:
        save(book, run_label, now_ict().isoformat(timespec="seconds"))
        print(json.dumps({"status": "stream_refused", "reason": str(exc)}), flush=True)
        raise SystemExit(1) from None
    print(json.dumps({"status": "interim_checkpoint" if args.interim else "done", **summary}, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
