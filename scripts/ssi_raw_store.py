"""SSI-owned immutable raw storage with no Gen 6 or vnstock dependency."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
import os
import re
from functools import lru_cache
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "ssi_raw.json"
RAW_ROOT = ROOT / "output" / "ssi" / "raw"
BOOTSTRAP_ROOT = RAW_ROOT / "history-bootstrap"
BCTC_BOOTSTRAP_ROOT = RAW_ROOT / "bctc-bootstrap"
UTC = timezone.utc
ICT = timezone(timedelta(hours=7))
RELEASE_RE = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")
BOOTSTRAP_RE = re.compile(r"^history-[0-9]{8}-[0-9a-f]{8}$")
BCTC_BOOTSTRAP_RE = re.compile(r"^bctc-[0-9]{8}-[0-9a-f]{8}$")
BCTC_SEED_PATH = "fundamental/annual-cash-flow-seed.jsonl.gz"
GIT_BLOB_SAFETY_BYTES = 95 * 1024 * 1024
BCTC_SEED_MAX_COMPRESSED_BYTES = 1 * 1024 * 1024
BCTC_SEED_MAX_UNCOMPRESSED_BYTES = 8 * 1024 * 1024

ENDPOINTS = {
    "reference": ("SSI", "reference/equity-list.jsonl"),
    "index_ohlcv": ("SSI", "market/vnindex-ohlcv.jsonl"),
    "ohlcv": ("SSI", "market/equity-ohlcv.jsonl"),
    "ohlcv_intraday": ("SSI", "market/equity-ohlcv-intraday.jsonl"),
    # ADR-019: VNINDEX in-session 5m bars. SSI's daily index series has no
    # bar for the open session, and the live market regime compares today's
    # index level with yesterday's close. Optional: a failure never blocks a
    # release, the regime then falls back to the prior-close classifier.
    "index_ohlcv_intraday": ("SSI", "market/vnindex-ohlcv-intraday.jsonl"),
    "foreign_flow": ("SSI", "market/foreign-flow.jsonl"),
    "foreign_flow_fhsc": ("FHSC", "market/foreign-flow-fhsc.jsonl"),
    "session_stats": ("SSI", "market/session-stats.jsonl"),
    "session_trade_counts": ("SSI", "market/session-trade-counts.jsonl"),
    "active_session": ("FHSC", "market/active-session.jsonl"),
    "balance_sheet": ("FHSC", "fundamental/balance-sheet.jsonl.gz"),
    "income_statement": ("FHSC", "fundamental/income-statement.jsonl.gz"),
    "income_statement_annual": ("FHSC", "fundamental/income-statement-annual.jsonl.gz"),
    "cash_flow": ("FHSC", "fundamental/cash-flow.jsonl.gz"),
    "cash_flow_annual": ("FHSC", "fundamental/cash-flow-annual.jsonl.gz"),
    "order_book": ("FHSC", "market/order-book.jsonl"),
    "proprietary_flow": ("FHSC", "market/proprietary-flow.jsonl"),
    "insider_deal": ("FHSC", "market/insider-deal.jsonl"),
    # ADR-016: same-session SSI V3 trade-tape counters embedded at collection
    # time from an immutable published snapshot (depth_wall input, ADR-017).
    "trade_tape": ("SSI", "market/trade-tape.jsonl"),
}

FALLBACK_RAW_ENDPOINTS = {
    "balance_sheet", "income_statement", "income_statement_annual", "cash_flow", "cash_flow_annual",
    "proprietary_flow", "insider_deal", "order_book",
}


def json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return str(value)


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(json_safe(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def row_date(row: dict[str, Any]) -> date | None:
    for key in ("time", "date", "trading_date"):
        text = str(row.get(key) or "")[:10]
        try:
            return date.fromisoformat(text)
        except ValueError:
            continue
    return None


def row_timestamp(row: dict[str, Any]) -> datetime | None:
    for key in ("time", "datetime", "timestamp"):
        text = str(row.get(key) or "").strip()
        if len(text) <= 10:
            continue
        try:
            value = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            continue
        return value.replace(tzinfo=ICT) if value.tzinfo is None else value.astimezone(ICT)
    return None


def derive_market_session(
    endpoint_values: dict[str, list[dict[str, Any]]], *, query_end_date: date,
    cadence: str, collected_at: datetime, minimum_symbols: int,
) -> dict[str, Any]:
    index_dates = {
        day for envelope in endpoint_values.get("index_ohlcv", [])
        for row in envelope.get("rows") or []
        if (day := row_date(row)) is not None and day <= query_end_date
    }
    equity_coverage: dict[date, int] = {}
    for envelope in endpoint_values.get("ohlcv", []):
        days = {
            day for row in envelope.get("rows") or []
            if (day := row_date(row)) is not None and day <= query_end_date
        }
        for day in days:
            equity_coverage[day] = equity_coverage.get(day, 0) + 1
    daily = sorted(day for day in index_dates if equity_coverage.get(day, 0) >= minimum_symbols)
    intraday_times: dict[date, list[datetime]] = {}
    intraday_symbols: dict[date, set[str]] = {}
    for envelope in endpoint_values.get("ohlcv_intraday", []):
        symbol = str(envelope.get("symbol") or "")
        for row in envelope.get("rows") or []:
            stamp = row_timestamp(row)
            if stamp is None or stamp.date() > query_end_date:
                continue
            intraday_times.setdefault(stamp.date(), []).append(stamp)
            intraday_symbols.setdefault(stamp.date(), set()).add(symbol)
    live = sorted(day for day, symbols in intraday_symbols.items() if len(symbols) >= minimum_symbols)
    if cadence == "intraday" and live:
        market_date = live[-1]
        times = intraday_times[market_date]
        coverage = len(intraday_symbols[market_date])
    else:
        if not daily:
            raise RuntimeError("SSI_RAW_MARKET_SESSION_NOT_FOUND")
        market_date = daily[-1]
        times = intraday_times.get(market_date, [])
        coverage = equity_coverage[market_date]
    local = collected_at.astimezone(ICT)
    if cadence == "intraday" and times:
        observed = max(times)
    elif local.date() == market_date and local.time() < datetime.strptime("15:00", "%H:%M").time():
        observed = local
    else:
        observed = datetime.combine(market_date, datetime.strptime("15:00", "%H:%M").time(), ICT)
    return {
        "market_signal_date": market_date.isoformat(),
        "market_observed_at": observed.isoformat(),
        "market_snap_time": observed.strftime("%H:%M"),
        "market_session_ohlcv_symbols": coverage,
    }


def write_jsonl(path: Path, values: list[dict[str, Any]]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = b"".join(canonical_bytes(value) + b"\n" for value in values)
    body = gzip.compress(raw, compresslevel=9, mtime=0) if path.suffix == ".gz" else raw
    if len(body) > GIT_BLOB_SAFETY_BYTES:
        raise RuntimeError(f"SSI_RAW_DATASET_EXCEEDS_GIT_BLOB_LIMIT:{path.name}:{len(body)}")
    path.write_bytes(body)
    return {
        "path": path.as_posix(), "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body), "records": len(values),
        "successful": sum(value.get("status") == "success" for value in values),
        "empty": sum(value.get("status") == "empty" for value in values),
        "errors": sum(value.get("status") == "error" for value in values),
    }


def read_dataset(release_dir: Path, relative: str) -> list[dict[str, Any]]:
    path = release_dir / relative
    body = path.read_bytes()
    payload = gzip.decompress(body) if path.suffix == ".gz" else body
    return [json.loads(line) for line in payload.splitlines() if line.strip()]


def _integrity_body(path: Path) -> bytes:
    body = path.read_bytes()
    return body if path.suffix == ".gz" else body.replace(b"\r\n", b"\n")


def verify_release(release_dir: Path) -> dict[str, Any]:
    if release_dir.is_symlink():
        raise ValueError("SSI_RAW_RELEASE_SYMLINK_FORBIDDEN")
    manifest_path = release_dir / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise FileNotFoundError("SSI_RAW_MANIFEST_MISSING")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1 or manifest.get("namespace") != "ssi-independent-raw":
        raise ValueError("SSI_RAW_CONTRACT_MISMATCH")
    if release_dir.name != manifest.get("release_id") or not RELEASE_RE.fullmatch(release_dir.name):
        raise ValueError("SSI_RAW_RELEASE_ID_MISMATCH")
    if manifest.get("cadence") not in {"intraday", "daily", "weekly", "history"}:
        raise ValueError("SSI_RAW_CADENCE_INVALID")
    if manifest.get("cadence") == "history":
        paths = {item.get("path") for item in manifest.get("datasets", [])}
        if paths != {ENDPOINTS["index_ohlcv"][1], ENDPOINTS["ohlcv"][1]} or manifest.get("sources") != {"market": "SSI_DIRECT"}:
            raise ValueError("SSI_HISTORY_SOURCE_CONTRACT_INVALID")
    if manifest.get("qc", {}).get("status") != "passed":
        raise ValueError("SSI_RAW_QC_NOT_PASSED")
    if manifest.get("contract", {}).get("calculated_fields") != []:
        raise ValueError("SSI_RAW_CALCULATED_FIELDS_FORBIDDEN")
    if manifest.get("contract", {}).get("gen6_dependency") is not False:
        raise ValueError("SSI_RAW_GEN6_DEPENDENCY_FORBIDDEN")
    if manifest.get("contract", {}).get("vnstock_dependency") is not False:
        raise ValueError("SSI_RAW_VNSTOCK_DEPENDENCY_FORBIDDEN")
    universe = manifest.get("universe")
    if not isinstance(universe, list) or not universe or any(not re.fullmatch(r"[A-Z0-9]{2,5}", str(x)) for x in universe):
        raise ValueError("SSI_RAW_UNIVERSE_INVALID")
    for item in manifest.get("datasets", []):
        relative = str(item.get("path") or "")
        if not relative or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ValueError("SSI_RAW_UNSAFE_DATASET_PATH")
        raw_path = release_dir / relative
        path = raw_path.resolve(strict=True)
        if path != raw_path.absolute() or not path.is_relative_to(release_dir.resolve()):
            raise ValueError("SSI_RAW_DATASET_SYMLINK_FORBIDDEN")
        body = _integrity_body(path)
        if len(body) != int(item["bytes"]) or hashlib.sha256(body).hexdigest() != str(item["sha256"]):
            raise ValueError(f"SSI_RAW_DATASET_INTEGRITY_MISMATCH:{relative}")
        payload = gzip.decompress(body) if path.suffix == ".gz" else body
        for line in payload.splitlines():
            envelope = json.loads(line)
            if envelope.get("source") not in {"SSI", "FHSC"}:
                raise ValueError(f"SSI_RAW_SOURCE_INVALID:{relative}")
            if envelope.get("raw_sha256") != content_hash(envelope.get("rows", [])):
                raise ValueError(f"SSI_RAW_ENVELOPE_HASH_MISMATCH:{relative}")
    return manifest


def load_current_manifest(output_root: Path = RAW_ROOT) -> tuple[Path, dict[str, Any]]:
    pointer = json.loads((output_root / "current.json").read_text(encoding="utf-8"))
    release_id = str(pointer.get("release_id") or "")
    if not RELEASE_RE.fullmatch(release_id):
        raise ValueError("SSI_RAW_CURRENT_RELEASE_ID_INVALID")
    release_dir = output_root / "releases" / release_id
    return release_dir, verify_release(release_dir)


def resolve_market_session(release_dir: Path, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    manifest = manifest or verify_release(release_dir)
    keys = ("market_signal_date", "market_observed_at", "market_snap_time")
    if all(manifest.get(key) for key in keys):
        return {
            "market_signal_date": str(manifest["market_signal_date"]),
            "market_observed_at": str(manifest["market_observed_at"]),
            "market_snap_time": str(manifest["market_snap_time"]),
            "market_session_ohlcv_symbols": int(manifest.get("market_session_ohlcv_symbols") or 0),
        }
    endpoint_values = {
        endpoint: read_dataset(release_dir, ENDPOINTS[endpoint][1])
        for endpoint in ("index_ohlcv", "ohlcv", "ohlcv_intraday")
        if (release_dir / ENDPOINTS[endpoint][1]).exists()
    }
    return derive_market_session(
        endpoint_values,
        query_end_date=date.fromisoformat(str(manifest.get("collection_query_end_date") or manifest["signal_date"])),
        cadence=str(manifest["cadence"]),
        collected_at=datetime.fromisoformat(str(manifest["created_at"]).replace("Z", "+00:00")),
        minimum_symbols=int(manifest.get("qc", {}).get("checks", {}).get("ohlcv_minimum") or 1),
    )


@lru_cache(maxsize=1024)
def _verified(path_text: str) -> dict[str, Any]:
    return verify_release(Path(path_text))


def verified_manifest(release_dir: Path) -> dict[str, Any]:
    """The manifest of a release whose files passed ``verify_release``, checked once per process: a
    published release never changes. Treat it as read-only, the readers of one run share it."""
    return _verified(str(release_dir.resolve()))


def _usable(value: dict[str, Any] | None) -> bool:
    return bool(isinstance(value, dict) and value.get("status") == "success" and value.get("rows"))


def _verified_empty(value: dict[str, Any] | None) -> bool:
    """An empty answer the provider itself confirmed (paged total_pages == 0).

    FHSC keeps roughly twelve months of insider disclosures. When the last deal
    ages out, the current answer is a confirmed empty list; falling back to an
    older release would resurrect a deal from outside the provider window.
    """
    pagination = value.get("provider_pagination") if isinstance(value, dict) else None
    return bool(
        isinstance(value, dict) and value.get("status") == "empty" and not value.get("rows")
        and isinstance(pagination, dict) and pagination.get("verified_empty") is True
    )


# ADR-023: a release without its own order book (the daily) reuses the book of
# an earlier release of the same session, and only a book observed while the
# session was open (continuous trading or the closing auction). The last
# scheduled intraday run (14:25) reads its book during the closing auction; an
# evening re-run reads the post-close book, which holds only orders that did
# not match, so it is skipped. The choice no longer depends on re-runs.
SESSION_CLOSE_ICT = (14, 45)


def order_book_observed_at(value: dict[str, Any] | None) -> datetime | None:
    """When the provider last updated the book: the row's ``updated_at``, else the fetch time."""
    if not isinstance(value, dict):
        return None
    rows = value.get("rows") or []
    last = rows[-1] if rows and isinstance(rows[-1], dict) else {}
    text = str(last.get("updated_at") or value.get("fetched_at") or "")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=ICT)).astimezone(ICT)


def order_book_observed_in_session(value: dict[str, Any] | None, session_date: str) -> bool:
    observed = order_book_observed_at(value)
    if observed is None:
        return False
    day = date.fromisoformat(session_date)
    return observed <= datetime(day.year, day.month, day.day, *SESSION_CLOSE_ICT, tzinfo=ICT)


def read_earlier_order_books(release_dir: Path, sessions: int) -> list[list[dict[str, dict[str, Any]]]]:
    """Order books of the last ``sessions`` market sessions before the one of ``release_dir`` that
    have any: per session, newest first, one ``{symbol: book row}`` for each of its releases (ADR-064).

    Only books observed while the market was open count, as in ADR-023. Releases are ordered by
    collection time and hold the newest session of that time, so older ones hold older sessions."""
    relative = ENDPOINTS["order_book"][1]
    current = resolve_market_session(release_dir, verified_manifest(release_dir))["market_signal_date"]
    books: dict[str, list[dict[str, dict[str, Any]]]] = {}
    for manifest_path in sorted(release_dir.parent.glob("*/manifest.json"), reverse=True):
        candidate = manifest_path.parent
        if candidate.name >= release_dir.name or not (candidate / relative).exists():
            continue
        day = resolve_market_session(candidate, verified_manifest(candidate))["market_signal_date"]
        if day >= current:
            continue
        if day not in books and len(books) == sessions:
            break
        book = {
            str(value.get("symbol") or "").upper(): value["rows"][-1] for value in read_dataset(candidate, relative)
            if _usable(value) and order_book_observed_in_session(value, day)
        }
        if book:
            books.setdefault(day, []).append(book)
    return list(books.values())


def read_endpoint_with_fallback(release_dir: Path, endpoint: str) -> tuple[list[dict[str, Any]], str | None]:
    if endpoint not in ENDPOINTS:
        raise ValueError(f"SSI_RAW_ENDPOINT_UNKNOWN:{endpoint}")
    relative = ENDPOINTS[endpoint][1]
    manifest = verified_manifest(release_dir)
    current = read_dataset(release_dir, relative) if (release_dir / relative).exists() else []
    if endpoint not in FALLBACK_RAW_ENDPOINTS:
        return current, release_dir.name if current else None
    by_symbol = {str(value.get("symbol") or "__all__").upper(): dict(value) for value in current}
    resolved_source_id = release_dir.name if any(_usable(value) for value in current) else None
    expected = {str(symbol).upper() for symbol in manifest.get("universe") or []} or set(by_symbol)
    missing = {
        symbol for symbol in expected
        if not _usable(by_symbol.get(symbol)) and not _verified_empty(by_symbol.get(symbol))
    }
    current_session = resolve_market_session(release_dir, manifest) if endpoint == "order_book" else None
    for manifest_path in sorted(release_dir.parent.glob("*/manifest.json"), reverse=True):
        candidate = manifest_path.parent
        if not missing or candidate.name >= release_dir.name or not (candidate / relative).exists():
            continue
        candidate_manifest = verified_manifest(candidate)
        if endpoint == "order_book" and resolve_market_session(candidate, candidate_manifest)["market_signal_date"] != current_session["market_signal_date"]:
            continue
        values = {str(value.get("symbol") or "__all__").upper(): value for value in read_dataset(candidate, relative)}
        for symbol in sorted(missing):
            # A newer provider-confirmed empty answer ends the search: older
            # rows are outside the provider window, not missing data.
            if not _usable(values.get(symbol)) and not _verified_empty(values.get(symbol)):
                continue
            if endpoint == "order_book" and not order_book_observed_in_session(
                values.get(symbol), current_session["market_signal_date"],
            ):
                continue
            resolved = dict(values[symbol])
            resolved["resolved_from_release_id"] = candidate.name
            resolved["resolution_policy"] = "same_session_open_book" if endpoint == "order_book" else "latest_usable_ssi_cache"
            by_symbol[symbol] = resolved
            missing.remove(symbol)
            resolved_source_id = resolved_source_id or candidate.name
    if missing and endpoint != "order_book":
        bootstrap_values, bootstrap_id = read_history_bootstrap_endpoint(release_dir.parents[1], endpoint)
        bootstrap_by_symbol = {str(value.get("symbol") or "__all__").upper(): value for value in bootstrap_values}
        for symbol in sorted(missing):
            if not _usable(bootstrap_by_symbol.get(symbol)):
                continue
            resolved = dict(bootstrap_by_symbol[symbol])
            resolved["resolved_from_release_id"] = bootstrap_id
            resolved["resolution_policy"] = "historical_ssi_bootstrap"
            by_symbol[symbol] = resolved
            missing.remove(symbol)
            resolved_source_id = resolved_source_id or bootstrap_id
    return [by_symbol[key] for key in sorted(by_symbol)], resolved_source_id

@lru_cache(maxsize=8)
def verify_history_bootstrap(root: Path) -> dict[str, Any]:
    if root.is_symlink() or (root / "manifest.json").is_symlink():
        raise ValueError("SSI_HISTORY_BOOTSTRAP_SYMLINK_FORBIDDEN")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if root.name != manifest.get("bootstrap_id") or not BOOTSTRAP_RE.fullmatch(root.name):
        raise ValueError("SSI_HISTORY_BOOTSTRAP_ID_MISMATCH")
    if manifest.get("historical_only") is not True or manifest.get("immutable") is not True:
        raise ValueError("SSI_HISTORY_BOOTSTRAP_CONTRACT_INVALID")
    if manifest.get("runtime_gen6_dependency") is not False:
        raise ValueError("SSI_HISTORY_BOOTSTRAP_RUNTIME_DEPENDENCY_FORBIDDEN")
    for item in manifest.get("datasets", []):
        relative = str(item.get("path") or "")
        if not relative or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ValueError("SSI_HISTORY_BOOTSTRAP_UNSAFE_PATH")
        raw_path = root / relative
        path = raw_path.resolve(strict=True)
        if path != raw_path.absolute() or not path.is_relative_to(root.resolve()):
            raise ValueError("SSI_HISTORY_BOOTSTRAP_DATASET_SYMLINK_FORBIDDEN")
        body = _integrity_body(path)
        if len(body) != int(item["bytes"]) or hashlib.sha256(body).hexdigest() != str(item["sha256"]):
            raise ValueError(f"SSI_HISTORY_BOOTSTRAP_INTEGRITY_MISMATCH:{relative}")
    return manifest

def _history_bootstrap_root(raw_root: Path = RAW_ROOT) -> tuple[Path | None, dict[str, Any] | None]:
    pointer_path = raw_root / "history-bootstrap" / "current.json"
    if not pointer_path.exists():
        return None, None
    pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
    bootstrap_id = str(pointer.get("bootstrap_id") or "")
    if not BOOTSTRAP_RE.fullmatch(bootstrap_id):
        raise ValueError("SSI_HISTORY_BOOTSTRAP_ID_INVALID")
    root = raw_root / "history-bootstrap" / bootstrap_id
    return root, verify_history_bootstrap(root)


def read_history_bootstrap_endpoint(raw_root: Path, endpoint: str) -> tuple[list[dict[str, Any]], str | None]:
    if endpoint not in FALLBACK_RAW_ENDPOINTS or endpoint == "order_book":
        return [], None
    root, manifest = _history_bootstrap_root(raw_root)
    if root is None or manifest is None:
        return [], None
    relative = ENDPOINTS[endpoint][1]
    declared = {str(item.get("path") or "") for item in manifest.get("datasets") or []}
    if relative not in declared or not (root / relative).is_file():
        return [], None
    return read_dataset(root, relative), str(manifest["bootstrap_id"])


def _bctc_period_end(value: Any) -> date | None:
    match = re.fullmatch(r"(\d{4})-?Q([1-4])", str(value or "").strip().upper())
    if not match:
        return None
    year, quarter = int(match.group(1)), int(match.group(2))
    month = quarter * 3
    next_month = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return next_month - timedelta(days=1)


def _read_bctc_seed_dataset(root: Path, item: dict[str, Any]) -> list[dict[str, Any]]:
    raw_path = root / BCTC_SEED_PATH
    path = raw_path.resolve(strict=True)
    if path != raw_path.absolute() or not path.is_relative_to(root.resolve()):
        raise ValueError("SSI_BCTC_BOOTSTRAP_DATASET_SYMLINK_FORBIDDEN")
    declared_bytes = int(item.get("bytes") or 0)
    if declared_bytes <= 0 or declared_bytes > BCTC_SEED_MAX_COMPRESSED_BYTES:
        raise ValueError("SSI_BCTC_BOOTSTRAP_DATASET_SIZE_INVALID")
    if path.stat().st_size != declared_bytes:
        raise ValueError("SSI_BCTC_BOOTSTRAP_DATASET_SIZE_MISMATCH")
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != str(item.get("sha256") or ""):
        raise ValueError("SSI_BCTC_BOOTSTRAP_DATASET_INTEGRITY_MISMATCH")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
            payload = stream.read(BCTC_SEED_MAX_UNCOMPRESSED_BYTES + 1)
    except (EOFError, OSError) as exc:
        raise ValueError("SSI_BCTC_BOOTSTRAP_DATASET_GZIP_INVALID") from exc
    if len(payload) > BCTC_SEED_MAX_UNCOMPRESSED_BYTES:
        raise ValueError("SSI_BCTC_BOOTSTRAP_DATASET_DECOMPRESSED_SIZE_INVALID")
    try:
        return [json.loads(line) for line in payload.splitlines() if line.strip()]
    except (TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("SSI_BCTC_BOOTSTRAP_DATASET_JSON_INVALID") from exc


@lru_cache(maxsize=8)
def verify_bctc_history_bootstrap(root: Path) -> dict[str, Any]:
    """Verify the one-time SSI-owned historical BCTC seed.

    The seed contains only normalized historical statement values. It must not
    contain a score, signal, decision, or a runtime dependency on Gen6/vnstock.
    """
    manifest_path = root / "manifest.json"
    if root.is_symlink() or manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("SSI_BCTC_BOOTSTRAP_SYMLINK_FORBIDDEN")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if root.name != manifest.get("bootstrap_id") or not BCTC_BOOTSTRAP_RE.fullmatch(root.name):
        raise ValueError("SSI_BCTC_BOOTSTRAP_ID_MISMATCH")
    if manifest.get("schema_version") != 1 or manifest.get("namespace") != "ssi-independent-bctc-history-bootstrap":
        raise ValueError("SSI_BCTC_BOOTSTRAP_CONTRACT_MISMATCH")
    if manifest.get("historical_only") is not True or manifest.get("immutable") is not True:
        raise ValueError("SSI_BCTC_BOOTSTRAP_NOT_IMMUTABLE")
    if manifest.get("runtime_gen6_dependency") is not False or manifest.get("runtime_vnstock_dependency") is not False:
        raise ValueError("SSI_BCTC_BOOTSTRAP_RUNTIME_DEPENDENCY_FORBIDDEN")
    if manifest.get("calculated_fields") != [] or manifest.get("source_scores_copied") is not False:
        raise ValueError("SSI_BCTC_BOOTSTRAP_CALCULATED_FIELDS_FORBIDDEN")
    try:
        cutoff = date.fromisoformat(str(manifest["cutoff_date"]))
    except (KeyError, ValueError) as exc:
        raise ValueError("SSI_BCTC_BOOTSTRAP_CUTOFF_INVALID") from exc
    if root.name[5:13] != cutoff.strftime("%Y%m%d"):
        raise ValueError("SSI_BCTC_BOOTSTRAP_CUTOFF_ID_MISMATCH")
    datasets = manifest.get("datasets") or []
    if len(datasets) != 1 or str(datasets[0].get("path") or "") != BCTC_SEED_PATH:
        raise ValueError("SSI_BCTC_BOOTSTRAP_DATASET_CONTRACT_MISMATCH")
    item = datasets[0]
    envelopes = _read_bctc_seed_dataset(root, item)
    if int(item.get("records") or -1) != len(envelopes):
        raise ValueError("SSI_BCTC_BOOTSTRAP_RECORD_COUNT_MISMATCH")
    symbols: set[str] = set()
    envelope_keys = {
        "schema_version", "source", "endpoint", "symbol", "status",
        "row_count", "observed_at", "raw_sha256", "rows",
    }
    row_keys = {"report_period", "item_id", "item_value", "item_unit", "basis"}
    for envelope in envelopes:
        symbol = str(envelope.get("symbol") or "")
        if not re.fullmatch(r"[A-Z0-9]{2,5}", symbol) or symbol in symbols:
            raise ValueError("SSI_BCTC_BOOTSTRAP_SYMBOL_INVALID")
        symbols.add(symbol)
        if set(envelope) != envelope_keys or envelope.get("schema_version") != 1:
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_ENVELOPE_FIELDS_INVALID:{symbol}")
        if envelope.get("source") != "SSI_HISTORY_BOOTSTRAP" or envelope.get("endpoint") != "annual_cash_flow_seed":
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_ENVELOPE_INVALID:{symbol}")
        if envelope.get("status") != "success" or envelope.get("raw_sha256") != content_hash(envelope.get("rows") or []):
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_ENVELOPE_HASH_MISMATCH:{symbol}")
        rows = envelope.get("rows") or []
        if envelope.get("row_count") != 2 or len(rows) != 2 or any(set(row) != row_keys for row in rows):
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_ROW_CONTRACT_INVALID:{symbol}")
        metrics = {str(row.get("item_id") or "") for row in rows}
        if metrics != {"CF_OPERATING_ANNUAL", "IS_NET_PROFIT_ANNUAL"}:
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_METRICS_INVALID:{symbol}")
        periods = {str(row.get("report_period") or "") for row in rows}
        period_end = _bctc_period_end(next(iter(periods), ""))
        if len(periods) != 1 or period_end is None or period_end >= cutoff:
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_PERIOD_INVALID:{symbol}")
        if any(
            finite(row.get("item_value")) is None
            or row.get("item_unit") != "VND"
            or row.get("basis") != "annual_last_known_good"
            for row in rows
        ):
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_VALUE_INVALID:{symbol}")
        try:
            observed = datetime.fromisoformat(str(envelope["observed_at"]).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_OBSERVED_AT_INVALID:{symbol}") from exc
        if observed.date() >= cutoff:
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_OBSERVED_AT_AFTER_CUTOFF:{symbol}")
    if (
        int(manifest.get("symbol_count") or -1) != len(symbols)
        or int(manifest.get("metric_count") or -1) != len(symbols) * 2
        or int(item.get("successful") or -1) != len(symbols)
        or int(item.get("empty", -1)) != 0
        or int(item.get("errors", -1)) != 0
    ):
        raise ValueError("SSI_BCTC_BOOTSTRAP_MANIFEST_COUNTS_INVALID")
    return manifest


def _bctc_history_bootstrap_root(raw_root: Path = RAW_ROOT) -> tuple[Path | None, dict[str, Any] | None]:
    pointer_path = raw_root / "bctc-bootstrap" / "current.json"
    if not pointer_path.exists():
        return None, None
    if pointer_path.is_symlink() or not pointer_path.is_file():
        raise ValueError("SSI_BCTC_BOOTSTRAP_POINTER_INVALID")
    pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
    bootstrap_id = str(pointer.get("bootstrap_id") or "")
    if not BCTC_BOOTSTRAP_RE.fullmatch(bootstrap_id):
        raise ValueError("SSI_BCTC_BOOTSTRAP_ID_INVALID")
    if pointer.get("schema_version") != 1 or pointer.get("path") != f"{bootstrap_id}/manifest.json":
        raise ValueError("SSI_BCTC_BOOTSTRAP_POINTER_CONTRACT_INVALID")
    root = raw_root / "bctc-bootstrap" / bootstrap_id
    return root, verify_bctc_history_bootstrap(root)


def load_bctc_history_seed(
    raw_root: Path = RAW_ROOT,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any] | None]:
    """Load SSI-owned historical CFO/profit values; never read a Gen6 path."""
    root, manifest = _bctc_history_bootstrap_root(raw_root)
    if root is None or manifest is None:
        return {}, None
    result: dict[str, dict[str, Any]] = {}
    for envelope in _read_bctc_seed_dataset(root, manifest["datasets"][0]):
        rows = {str(row.get("item_id") or ""): row for row in envelope.get("rows") or []}
        cfo = rows["CF_OPERATING_ANNUAL"]
        profit = rows["IS_NET_PROFIT_ANNUAL"]
        result[str(envelope["symbol"])] = {
            "period": str(cfo.get("report_period") or profit.get("report_period") or ""),
            "cash_flow_operating": finite(cfo.get("item_value")),
            "net_profit_annual": finite(profit.get("item_value")),
            "observed_at": envelope.get("observed_at"),
            "bootstrap_id": manifest["bootstrap_id"],
        }
    return result, manifest

def load_history_bootstrap(raw_root: Path = RAW_ROOT) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]], dict[str, Any] | None]:
    root, manifest = _history_bootstrap_root(raw_root)
    if root is None or manifest is None:
        return {}, [], None
    cutoff = date.fromisoformat(str(manifest["cutoff_date"]))
    equity = read_dataset(root, "market/equity-ohlcv.jsonl.gz")
    index_envelopes = read_dataset(root, "market/vnindex-ohlcv.jsonl.gz")
    by_symbol: dict[str, list[dict[str, Any]]] = {}
    for envelope in equity:
        rows = [row for row in envelope.get("rows") or [] if (row_date(row) or cutoff) < cutoff]
        by_symbol[str(envelope.get("symbol") or "").upper()] = rows
    index_rows = [
        row for envelope in index_envelopes for row in envelope.get("rows") or []
        if (row_date(row) or cutoff) < cutoff
    ]
    return by_symbol, index_rows, manifest

def publish_pointer(output_root: Path, release_id: str, published_at: str) -> None:
    pointer = {
        "schema_version": 1, "namespace": "ssi-independent-raw", "release_id": release_id,
        "path": f"releases/{release_id}/manifest.json", "published_at": published_at,
    }
    output_root.mkdir(parents=True, exist_ok=True)
    temporary = output_root / ".current.json.tmp"
    temporary.write_bytes(json.dumps(pointer, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n")
    os.replace(temporary, output_root / "current.json")
