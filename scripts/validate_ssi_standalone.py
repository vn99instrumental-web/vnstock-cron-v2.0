"""Fail closed if the SSI production runtime regains a Gen6/vnstock dependency."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.ssi_raw_store import load_current_manifest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILES = (
    ROOT / "scripts" / "ssi_direct_collector.py",
    ROOT / "scripts" / "ssi_raw_store.py",
    ROOT / "scripts" / "ssi_normalization.py",
    ROOT / "scripts" / "ssi_raw_features.py",
    # ADR-040: production indicators through the SSI library.
    ROOT / "scripts" / "ssi_feature_engine.py",
    ROOT / "config" / "ssi_features.json",
    ROOT / "scripts" / "ssi_independent_pipeline.py",
    # ADR-058: the v5 scorer (shadow profile).
    ROOT / "scripts" / "ssi_v5_scoring.py",
    # ADR-066: indicators measured beside the scores, in none of them.
    ROOT / "scripts" / "ssi_watched_indicators.py",
    ROOT / "scripts" / "ic_cohorts.py",
    ROOT / "scripts" / "forward_ic_snapshot.py",
    ROOT / "scripts" / "signal_outcome_analysis.py",
    # ADR-074: the buy plan walked on the same bars.
    ROOT / "scripts" / "trade_plan_outcomes.py",
    ROOT / "scripts" / "paper_portfolio.py",
    ROOT / "config" / "paper_portfolio.json",
    ROOT / "scripts" / "eval_forward_ic.py",
    ROOT / "scripts" / "ssi_serving_freshness.py",
    # ADR-068: counts what is missing after every run; read only.
    ROOT / "scripts" / "ssi_data_check.py",
    ROOT / "config" / "ssi_data_check.json",
    ROOT / ".github" / "workflows" / "ssi_data_check.yml",
    # ADR-044: intraday snapshots, stability vs the official row, volume-curve shadow.
    ROOT / "scripts" / "ssi_intraday_stability.py",
    ROOT / "scripts" / "ssi_intraday_snapshot_backfill.py",
    ROOT / "scripts" / "ssi_volume_curve_fit.py",
    ROOT / "config" / "ssi_volume_curve_shadow.json",
    # ADR-082: the scored rows cut by symbol, for a reader outside the repository.
    ROOT / "scripts" / "ssi_ticker_files.py",
    # ADR-045: dated checkpoint for the default profile and the rank rule.
    ROOT / "scripts" / "ssi_version_review.py",
    ROOT / "scripts" / "rescore_ssi_historical_release.py",
    ROOT / "scripts" / "ssi_trade_tape.py",
    ROOT / "scripts" / "ssi_trade_tape_run.sh",
    ROOT / ".github" / "workflows" / "ssi_trade_tape.yml",
    ROOT / ".github" / "workflows" / "ssi_trade_tape_leg.yml",
    ROOT / ".github" / "workflows" / "ssi_e2e_production.yml",
    ROOT / ".github" / "workflows" / "ssi_history_backfill.yml",
    ROOT / ".github" / "workflows" / "ssi_historical_rescore.yml",
    ROOT / ".github" / "workflows" / "unified_raw_gen6_ssi.yml",
    ROOT / "web" / "lib" / "ssi-independent.ts",
    ROOT / "web" / "lib" / "data-source" / "ssi-serving.ts",
    # SSI's own calculation library (ADR-035): standard library only.
    ROOT / "scripts" / "ssi_quant" / "__init__.py",
    ROOT / "scripts" / "ssi_quant" / "ta.py",
    ROOT / "scripts" / "ssi_quant" / "candles.py",
    ROOT / "scripts" / "ssi_quant" / "cdl.py",
    ROOT / "scripts" / "ssi_quant" / "features.py",
    ROOT / "scripts" / "ssi_quant" / "risk.py",
    ROOT / "scripts" / "ssi_quant" / "fa.py",
    ROOT / "scripts" / "ssi_quant" / "prices.py",
    ROOT / "scripts" / "ssi_quant" / "micro.py",
    ROOT / "scripts" / "ssi_quant" / "backtest.py",
    ROOT / "scripts" / "ssi_quant" / "portfolio.py",
    ROOT / "scripts" / "ssi_quant" / "fhsc_fields.py",
    ROOT / "scripts" / "ssi_quant" / "registry.py",
    ROOT / "scripts" / "ssi_quant" / "data.py",
    ROOT / "scripts" / "ssi_quant" / "__main__.py",
)
FORBIDDEN = (
    "import vnstock", "from vnstock", "shared_raw_collector", "shared_normalization", "output/serving/vnstock6",
    "output/history/vnstock6", "output/vnstock6", "output/finance/cache", "output/ohlc", "output/market/vnindex",
    "ssi-fhsc-raw", "migrate_ssi_history_bootstrap", "migrate_ssi_serving_history_bootstrap",
    "migrate_ssi_bctc_history_bootstrap",
)


def _normalized(text: str) -> str:
    return text.lower().replace("\\", "/").replace("'", "").replace('"', "").replace(" ", "")


def validate(*, require_release: bool = True) -> dict:
    violations = []
    for path in RUNTIME_FILES:
        if not path.is_file():
            violations.append(f"missing:{path.relative_to(ROOT).as_posix()}")
            continue
        text = _normalized(path.read_text(encoding="utf-8"))
        for token in FORBIDDEN:
            if _normalized(token) in text:
                violations.append(f"{path.relative_to(ROOT).as_posix()}:{token}")
    config = json.loads((ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))
    if config.get("input_layer") != "ssi_independent_raw" or config.get("raw_namespace") != "ssi-independent-raw" or config.get("feature_engine") != "ssi":
        violations.append("config:ssi_input_boundary")
    versions = config.get("scoring_versions") or [config.get("version")]
    if config.get("version") not in versions or set(versions) != set((config.get("profiles") or {}).keys()):
        violations.append("config:ssi_profile_registry")
    # ADR-058: a profile still in its forward trial cannot be the primary one.
    if ((config.get("profiles") or {}).get(config.get("version")) or {}).get("stage") == "shadow":
        violations.append("config:ssi_primary_profile_in_shadow_stage")
    release_id = None
    if require_release:
        _, manifest = load_current_manifest()
        release_id = manifest["release_id"]
        contract = manifest.get("contract", {})
        if contract.get("gen6_dependency") is not False or contract.get("vnstock_dependency") is not False:
            violations.append("raw_manifest:standalone_dependency")
    if violations:
        raise RuntimeError("SSI_STANDALONE_BOUNDARY_VIOLATION:" + ",".join(violations))
    return {"status": "passed", "release_id": release_id, "runtime_files": len(RUNTIME_FILES)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-release", action="store_true")
    args = parser.parse_args()
    print(json.dumps(validate(require_release=not args.no_release), sort_keys=True))
