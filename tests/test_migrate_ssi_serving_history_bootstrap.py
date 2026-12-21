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


class SupersedeServingHistoryBootstrapTests(TestCase):
    def _source(self, root: Path) -> Path:
        source_root = root / "source"
        source_root.mkdir()
        for source_version, _ in VERSION_PAIRS:
            rows = [
                {"symbol": "FPT", "signal_date": day, "snap_time": "15:00", "breakdown": {"price": 100}}
                for day in ("2026-11-28", "2026-12-18", "2026-12-21")
            ]
            (source_root / f"{source_version}.json").write_text(
                json.dumps({"version": source_version, "rows": rows}), encoding="utf-8")
        return source_root

    def test_supersede_requires_current_id_and_later_cutoff(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source_root, output_root = self._source(root), root / "out"
            first = migrate(cutoff=date(2026, 12, 1), source_commit="1" * 40,
                            source_root=source_root, output_root=output_root)
            with self.assertRaisesRegex(RuntimeError, "ALREADY_INITIALIZED"):
                migrate(cutoff=date(2026, 12, 21), source_commit="2" * 40,
                        source_root=source_root, output_root=output_root, supersede="serving-history-x")
            with self.assertRaisesRegex(RuntimeError, "NEEDS_LATER_CUTOFF"):
                migrate(cutoff=date(2026, 11, 30), source_commit="2" * 40,
                        source_root=source_root, output_root=output_root, supersede=first["bootstrap_id"])
            second = migrate(cutoff=date(2026, 12, 21), source_commit="2" * 40,
                             source_root=source_root, output_root=output_root, supersede=first["bootstrap_id"])
            self.assertEqual([item["rows"] for item in second["datasets"]], [2, 2, 2])
            self.assertEqual(second["supersedes"]["bootstrap_id"], first["bootstrap_id"])
            pointer = json.loads((output_root / "current.json").read_text(encoding="utf-8"))
            self.assertEqual(pointer["bootstrap_id"], second["bootstrap_id"])
            self.assertTrue((output_root / first["bootstrap_id"] / "manifest.json").is_file())
