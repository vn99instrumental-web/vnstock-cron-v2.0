"""Diagnostic only: compare Gen 6 vnstock_quant results between two vnstock stacks.

``measure`` runs inside one virtualenv and writes, for every symbol, the
technical indicators Gen 6 computes (``vnstock6_quant.technical_indicators``
on the stored OHLC history) and the six BCTC ratios it computes with
``vnstock_quant.fa`` on the FHSC statements of one shared SSI raw release,
together with the statement signature. For the few ``--provider-symbols`` it
also runs the daily BCTC refresh function itself, which fetches statements
from FHSC through vnstock (one retry on a provider error). It never writes
production storage.

``compare`` reads two ``measure`` outputs (old stack, new stack) and prints the
largest differences per indicator and ratio, so an upgrade can be judged on
the same inputs before any pin changes.
"""
from __future__ import annotations

import argparse
import importlib.metadata as metadata
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

PACKAGES = ("vnstock", "vnstock-oapi", "vnstock_quant", "vnai")
TECHNICAL_KEYS = ("ema20", "ema50", "ema200", "rsi14", "atr14", "obv", "adx14", "supertrend")


def installed_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in PACKAGES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def measure(raw_release_id: str, output: Path, limit: int | None, provider_symbols: list[str], provider_only: bool = False) -> dict[str, Any]:
    import pandas as pd
    import vnstock
    from vnstock_quant import fa

    from vnstock6_quant import RATIO_IDS, _statement_signature, fundamental_factors, technical_indicators
    from vnstock6_raw_adapter import RawRelease, fundamental_frames

    api_key = os.environ.get("VNSTOCK_API_KEY", "").strip()
    if api_key:
        status = vnstock.login(api_key)
        tier = str((status or {}).get("tier") or "")
    else:
        tier = "not_logged_in"
    raw = RawRelease.load(raw_release_id)
    symbols = sorted(path.stem for path in (ROOT / "output" / "ohlc").glob("*.json") if path.stem.isalpha() and path.stem != "VNINDEX")
    if limit:
        symbols = symbols[:limit]
    if provider_only:
        symbols = []
    result: dict[str, Any] = {
        "versions": installed_versions(), "account_tier": tier,
        "raw_release_id": raw_release_id, "technical": {}, "fundamental": {},
        "provider_fundamental": {}, "errors": {},
    }
    for symbol in symbols:
        try:
            rows = json.loads((ROOT / "output" / "ohlc" / f"{symbol}.json").read_text(encoding="utf-8"))
            frame = pd.DataFrame(rows).sort_values("date")
            indicators = technical_indicators(frame)
            result["technical"][symbol] = {
                **{key: _finite(indicators.get(key)) for key in TECHNICAL_KEYS},
                "fallback_indicators": indicators.get("fallback_indicators") or [],
                "errors": indicators.get("errors") or {},
            }
        except Exception as exc:  # diagnostic: record and continue
            result["errors"][f"technical:{symbol}"] = f"{type(exc).__name__}: {exc}"
        try:
            frames = fundamental_frames(raw, symbol)
            if not all(len(frame) for frame in frames):
                continue
            table = fa.ratios(fa.Dataset.from_frames({symbol: frames}), ids=list(RATIO_IDS), period="quarter", format="long")
            ratios: dict[str, float | None] = {}
            if table is not None and not table.empty:
                table = table.sort_values("period")
                for ratio_id in RATIO_IDS:
                    selected = table[table["id"] == ratio_id].copy()
                    selected["value"] = pd.to_numeric(selected["value"], errors="coerce")
                    selected = selected.dropna(subset=["value"])
                    ratios[ratio_id] = float(selected.iloc[-1]["value"]) if not selected.empty else None
            result["fundamental"][symbol] = {"ratios": ratios, "statement_signature": _statement_signature(frames)}
        except Exception as exc:
            result["errors"][f"fundamental:{symbol}"] = f"{type(exc).__name__}: {getattr(exc, 'code', '')} {exc}"
    # The daily BCTC refresh fetches statements through vnstock itself, so a
    # few symbols go through the production function with a real FHSC call.
    provider_keys = ("fundamental", "growth", "growth_revenue_yoy", "growth_profit_yoy", "cash_flow_score", "fundamental_reason")
    for symbol in provider_symbols:
        factors = fundamental_factors(symbol, "fhsc")
        retried = False
        if factors.get("error"):
            first_error = factors["error"]
            time.sleep(5)
            factors = fundamental_factors(symbol, "fhsc")
            retried = True
            result["errors"][f"provider_first_try:{symbol}"] = json.dumps(first_error)
        result["provider_fundamental"][symbol] = {
            "retried": retried,
            "ratios": {**(factors.get("ratios") or {}), **{key: factors.get(key) for key in provider_keys}},
            "statement_signature": factors.get("statement_signature"),
            "latest_statement_periods": factors.get("latest_statement_periods"),
            "statements": factors.get("statements"),
            "error": factors.get("error"),
        }
        if factors.get("error"):
            result["errors"][f"provider:{symbol}"] = json.dumps(factors["error"])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps({
        "versions": result["versions"], "account_tier": tier,
        "technical_symbols": len(result["technical"]), "fundamental_symbols": len(result["fundamental"]),
        "errors": len(result["errors"]), "fallback_symbols": sum(bool(v["fallback_indicators"]) for v in result["technical"].values()),
    }, ensure_ascii=False))
    for key, value in list(result["errors"].items())[:20]:
        print("ERROR", key, value[:300])
    return result


def _diff(left: float | None, right: float | None) -> tuple[str, float]:
    if left is None and right is None:
        return "both_null", 0.0
    if left is None or right is None:
        return "null_changed", math.inf
    scale = max(abs(left), abs(right), 1e-12)
    return "value", abs(left - right) / scale


def compare(old_path: Path, new_path: Path, tolerance: float) -> int:
    old = json.loads(old_path.read_text(encoding="utf-8"))
    new = json.loads(new_path.read_text(encoding="utf-8"))
    print("OLD", json.dumps(old["versions"]), "tier", old.get("account_tier"))
    print("NEW", json.dumps(new["versions"]), "tier", new.get("account_tier"))
    changed = 0
    for section, keys, getter in (
        ("technical", TECHNICAL_KEYS, lambda row, key: row.get(key)),
        ("fundamental", None, lambda row, key: (row.get("ratios") or {}).get(key)),
        ("provider_fundamental", None, lambda row, key: (row.get("ratios") or {}).get(key)),
    ):
        symbols = sorted(set(old[section]) | set(new[section]))
        names = keys or sorted({key for row in list(old[section].values()) + list(new[section].values()) for key in (row.get("ratios") or {})})
        for name in names:
            worst: list[tuple[float, str, Any, Any]] = []
            nulls = over = 0
            for symbol in symbols:
                left = getter(old[section].get(symbol) or {}, name)
                right = getter(new[section].get(symbol) or {}, name)
                kind, relative = _diff(_finite(left), _finite(right))
                if kind == "null_changed":
                    nulls += 1
                if relative > tolerance:
                    over += 1
                    worst.append((relative, symbol, left, right))
            worst.sort(reverse=True)
            changed += over
            print(f"{section}.{name}: symbols={len(symbols)} over_tolerance={over} null_changed={nulls} worst={[(s, l, r) for _, s, l, r in worst[:3]]}")
        if section in {"fundamental", "provider_fundamental"}:
            signatures = sum(
                (old[section].get(symbol) or {}).get("statement_signature") != (new[section].get(symbol) or {}).get("statement_signature")
                for symbol in symbols
            )
            print(f"{section}.statement_signature_changed={signatures} of {len(symbols)}")
            for symbol in symbols:
                left_row = old[section].get(symbol) or {}
                right_row = new[section].get(symbol) or {}
                if left_row.get("statement_signature") != right_row.get("statement_signature"):
                    print(f"  signature {symbol}: periods old={left_row.get('latest_statement_periods')} new={right_row.get('latest_statement_periods')} error_old={bool(left_row.get('error'))} error_new={bool(right_row.get('error'))}")
                    if section == "provider_fundamental":
                        rows_old = {k: (v or {}).get("rows") for k, v in (left_row.get("statements") or {}).items()}
                        rows_new = {k: (v or {}).get("rows") for k, v in (right_row.get("statements") or {}).items()}
                        print(f"    statement rows old={rows_old} new={rows_new}")
            changed += signatures
    fallbacks = sum(bool(row.get("fallback_indicators")) for row in new["technical"].values())
    print(f"new_stack_quota_fallback_symbols={fallbacks} old={sum(bool(row.get('fallback_indicators')) for row in old['technical'].values())}")
    print(f"errors old={len(old['errors'])} new={len(new['errors'])}")
    print("RESULT", "IDENTICAL" if changed == 0 else f"CHANGED({changed})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("measure")
    run.add_argument("--raw-release-id", required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--limit", type=int, default=None)
    run.add_argument("--provider-symbols", default="", help="comma list fetched through vnstock Fundamental")
    run.add_argument("--provider-only", action="store_true", help="skip the stored-input measurements")
    cmp_parser = sub.add_parser("compare")
    cmp_parser.add_argument("old", type=Path)
    cmp_parser.add_argument("new", type=Path)
    cmp_parser.add_argument("--tolerance", type=float, default=1e-9)
    args = parser.parse_args()
    if args.command == "measure":
        symbols = [item.strip().upper() for item in args.provider_symbols.split(",") if item.strip()]
        measure(args.raw_release_id, args.output, args.limit, symbols, args.provider_only)
        return 0
    return compare(args.old, args.new, args.tolerance)


if __name__ == "__main__":
    raise SystemExit(main())
