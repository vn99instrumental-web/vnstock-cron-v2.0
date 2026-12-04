from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts import migrate_ssi_bctc_history_bootstrap as migration
from scripts import ssi_raw_store as raw


ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / ".tmp" / "ssi-bctc-bootstrap-tests"
TEMP_ROOT.mkdir(parents=True, exist_ok=True)


def source_payload(cfo: float = 200.0) -> dict:
    return {
        "schema_version": 9,
        "source": "VCI",
        "generated_at": "2026-11-09T08:09:12+07:00",
        "symbols": {
            "ACB": {
                "fetched_at": "2026-11-09T08:01:21+07:00",
                "period": "2026-Q3",
                "cashflow": {"cf_operating": cfo, "cf_quality": 2.0},
                "income": {"net_profit_year": 100.0},
                "finance_score": {"cashflow": 10},
            },
            "FPT": {
                "fetched_at": "2026-11-09T08:03:23+07:00",
                "period": "2026-Q3",
                "cashflow": {"cf_operating": -50.0, "cf_quality": -0.5},
                "income": {"net_profit_year": 100.0},
                "finance_score": {"cashflow": -10},
            },
        },
    }


class MigrateSsiBctcHistoryBootstrapTests(unittest.TestCase):
    def tearDown(self) -> None:
        raw.verify_bctc_history_bootstrap.cache_clear()

    def test_copies_statement_values_once_without_scores(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as directory:
            root = Path(directory)
            source = root / "source.json"
            universe = root / "universe.json"
            raw_root = root / "raw"
            source.write_text(json.dumps(source_payload()), encoding="utf-8")
            universe.write_text(json.dumps({"universe": ["ACB", "FPT"]}), encoding="utf-8")

            manifest = migration.migrate(
                cutoff=date(2026, 12, 1),
                source_cache=source,
                universe_config=universe,
                output_root=raw_root / "bctc-bootstrap",
            )
            self.assertFalse(manifest["source_scores_copied"])
            self.assertEqual(manifest["calculated_fields"], [])
            self.assertFalse(manifest["runtime_gen6_dependency"])
            self.assertEqual(manifest["symbol_count"], 2)

            raw.verify_bctc_history_bootstrap.cache_clear()
            seed, verified = raw.load_bctc_history_seed(raw_root)
            self.assertEqual(verified["bootstrap_id"], manifest["bootstrap_id"])
            self.assertEqual(seed["ACB"]["cash_flow_operating"], 200.0)
            self.assertEqual(seed["ACB"]["net_profit_annual"], 100.0)
            dataset = raw.read_dataset(
                raw_root / "bctc-bootstrap" / manifest["bootstrap_id"],
                raw.BCTC_SEED_PATH,
            )
            serialized = json.dumps(dataset)
            self.assertNotIn("finance_score", serialized)
            self.assertNotIn('"cashflow": 10', serialized)

            repeated = migration.migrate(
                cutoff=date(2026, 12, 1),
                source_cache=source,
                universe_config=universe,
                output_root=raw_root / "bctc-bootstrap",
            )
            self.assertEqual(repeated["bootstrap_id"], manifest["bootstrap_id"])

    def test_refuses_replacing_initialized_snapshot(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as directory:
            root = Path(directory)
            source = root / "source.json"
            universe = root / "universe.json"
            output = root / "raw" / "bctc-bootstrap"
            universe.write_text(json.dumps({"universe": ["ACB"]}), encoding="utf-8")
            source.write_text(json.dumps(source_payload()), encoding="utf-8")
            migration.migrate(
                cutoff=date(2026, 12, 1),
                source_cache=source,
                universe_config=universe,
                output_root=output,
            )
            source.write_text(json.dumps(source_payload(cfo=300.0)), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "ALREADY_INITIALIZED"):
                migration.migrate(
                    cutoff=date(2026, 12, 1),
                    source_cache=source,
                    universe_config=universe,
                    output_root=output,
                )

    def test_verifier_rejects_cutoff_mismatch_and_oversized_dataset(self) -> None:
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as directory:
            root = Path(directory)
            source = root / "source.json"
            universe = root / "universe.json"
            raw_root = root / "raw"
            output = raw_root / "bctc-bootstrap"
            source.write_text(json.dumps(source_payload()), encoding="utf-8")
            universe.write_text(json.dumps({"universe": ["ACB", "FPT"]}), encoding="utf-8")
            manifest = migration.migrate(
                cutoff=date(2026, 12, 1),
                source_cache=source,
                universe_config=universe,
                output_root=output,
            )
            manifest_path = output / manifest["bootstrap_id"] / "manifest.json"
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))

            payload["cutoff_date"] = "2026-11-01"
            manifest_path.write_text(json.dumps(payload), encoding="utf-8")
            raw.verify_bctc_history_bootstrap.cache_clear()
            with self.assertRaisesRegex(ValueError, "CUTOFF_ID_MISMATCH"):
                raw.verify_bctc_history_bootstrap(manifest_path.parent)

            payload["cutoff_date"] = "2026-12-01"
            payload["datasets"][0]["bytes"] = raw.BCTC_SEED_MAX_COMPRESSED_BYTES + 1
            manifest_path.write_text(json.dumps(payload), encoding="utf-8")
            raw.verify_bctc_history_bootstrap.cache_clear()
            with self.assertRaisesRegex(ValueError, "DATASET_SIZE_INVALID"):
                raw.verify_bctc_history_bootstrap(manifest_path.parent)


if __name__ == "__main__":
    unittest.main()
