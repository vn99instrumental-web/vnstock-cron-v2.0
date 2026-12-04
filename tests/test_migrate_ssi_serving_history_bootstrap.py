import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.migrate_ssi_serving_history_bootstrap import VERSION_PAIRS, migrate


class MigrateSsiServingHistoryBootstrapTests(TestCase):
    def test_copy_once_is_past_only_deduplicated_and_locked(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source_root = root / "source"
            output_root = root / "ssi-history"
            source_root.mkdir()
            for source_version, _ in VERSION_PAIRS:
                payload = {
                    "version": source_version,
                    "rows": [
                        {
                            "id": "early",
                            "symbol": "FPT",
                            "signal_date": "2026-11-28",
                            "snap_time": "10:00",
                            "score_trade": 1,
                            "breakdown": {"price": 100},
                        },
                        {
                            "id": "late",
                            "symbol": "FPT",
                            "signal_date": "2026-11-28",
                            "snap_time": "15:00",
                            "score_trade": 2,
                            "breakdown": {"price": 101},
                        },
                        {
                            "id": "after-cutoff",
                            "symbol": "FPT",
                            "signal_date": "2026-12-01",
                            "snap_time": "15:00",
                            "score_trade": 3,
                            "breakdown": {"price": 102},
                        },
                    ],
                }
                (source_root / f"{source_version}.json").write_text(
                    json.dumps(payload),
                    encoding="utf-8",
                )

            source_commit = "1" * 40
            manifest = migrate(
                cutoff=date(2026, 12, 1),
                source_commit=source_commit,
                source_root=source_root,
                output_root=output_root,
            )
            self.assertEqual([item["rows"] for item in manifest["datasets"]], [1, 1, 1])
            self.assertFalse(manifest["runtime_gen6_dependency"])
            self.assertTrue(manifest["immutable"])

            repeated = migrate(
                cutoff=date(2026, 12, 1),
                source_commit=source_commit,
                source_root=source_root,
                output_root=output_root,
            )
            self.assertEqual(repeated["bootstrap_id"], manifest["bootstrap_id"])

            with self.assertRaisesRegex(
                RuntimeError,
                "SSI_SERVING_HISTORY_BOOTSTRAP_ALREADY_INITIALIZED",
            ):
                migrate(
                    cutoff=date(2026, 12, 1),
                    source_commit="2" * 40,
                    source_root=source_root,
                    output_root=output_root,
                )
