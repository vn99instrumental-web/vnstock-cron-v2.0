"""Read-only probe: can vnstock_quant.fa compute Gen 6 ratios from shared raw?

Feeds the shared SSI/FHSC raw statements (expanded to long rows) into
vnstock_quant.fa.ratios and compares the result with Gen 6's native
vnstock_quant cache. Prints counts only; writes nothing.
"""
from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import pandas as pd
from vnstock_quant import fa

from scripts.vnstock6_quant import RATIO_IDS, _growth
from scripts.vnstock6_raw_adapter import RawRelease, fundamental_frames, reference_industries

ROOT = Path(__file__).resolve().parents[1]


def _close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-release-id", required=True)
    parser.add_argument("--native-cache", default=str(ROOT / "output/vnstock6/fundamental-factors.json"))
    args = parser.parse_args()
    raw = RawRelease.load(args.raw_release_id)
    native = json.loads(Path(args.native_cache).read_text(encoding="utf-8"))["symbols"]
    industries = reference_industries(raw)
    same, diff, errors, examples = collections.Counter(), collections.Counter(), collections.Counter(), {}
    columns_seen = None
    for symbol in sorted(native):
        frames = fundamental_frames(raw, symbol)
        columns_seen = columns_seen or [list(frame.columns) for frame in frames]
        try:
            table = fa.ratios(fa.Dataset.from_frames({symbol: frames}), ids=list(RATIO_IDS), period="quarter", format="long")
        except Exception as exc:  # probe only
            errors[f"{type(exc).__name__}:{str(exc)[:80]}"] += 1
            continue
        ratios = {}
        if table is not None and not table.empty:
            table = table.sort_values("period")
            for ratio_id in RATIO_IDS:
                rows = table[table["id"] == ratio_id].copy()
                rows["value"] = pd.to_numeric(rows["value"], errors="coerce")
                rows = rows.dropna(subset=["value"])
                if not rows.empty:
                    ratios[ratio_id] = float(rows.iloc[-1]["value"])
        reference = native[symbol].get("ratios") or {}
        for ratio_id in RATIO_IDS:
            if _close(ratios.get(ratio_id), reference.get(ratio_id)):
                same[ratio_id] += 1
            else:
                diff[ratio_id] += 1
                examples.setdefault(ratio_id, []).append(
                    (symbol, industries.get(symbol), ratios.get(ratio_id), reference.get(ratio_id)))
        for name, codes in (("growth_revenue_yoy", ("IS_NET_REVENUE", "IS_OPERATING_INCOME")),
                            ("growth_profit_yoy", ("IS_NET_PROFIT_AFTER_TAX_OF_PARENT", "IS_NET_PROFIT_AFTER_TAX"))):
            value = _growth(frames, codes)
            if _close(value, native[symbol].get(name)):
                same[name] += 1
            else:
                diff[name] += 1
                examples.setdefault(name, []).append((symbol, industries.get(symbol), value, native[symbol].get(name)))
    print(json.dumps({
        "raw_release_id": args.raw_release_id, "symbols": len(native),
        "frame_columns": columns_seen, "same": dict(same), "diff": dict(diff),
        "errors": dict(errors), "examples": {key: value[:4] for key, value in examples.items()},
    }, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
