import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import validate_ssi_standalone as boundary


class ValidateSsiStandaloneTests(TestCase):
    def test_current_runtime_and_orchestrator_pass_boundary(self) -> None:
        result = boundary.validate(require_release=False)

        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["runtime_files"], len(boundary.RUNTIME_FILES))

    def test_a_profile_in_its_trial_cannot_be_the_primary_one(self) -> None:
        config = json.loads((boundary.ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))
        trial = next(name for name, profile in config["profiles"].items() if profile.get("stage") == "shadow")
        with (
            patch.object(boundary.json, "loads", return_value={**config, "version": trial}),
            self.assertRaisesRegex(RuntimeError, "ssi_primary_profile_in_shadow_stage"),
        ):
            boundary.validate(require_release=False)

    def test_scheduled_migration_reference_is_rejected(self) -> None:
        for tool in (
            "migrate_ssi_history_bootstrap",
            "migrate_ssi_serving_history_bootstrap",
            "migrate_ssi_bctc_history_bootstrap",
        ):
            with self.subTest(tool=tool), TemporaryDirectory(dir=boundary.ROOT) as directory:
                runtime = Path(directory) / "workflow.yml"
                runtime.write_text(f"run: python scripts/{tool}.py\n", encoding="utf-8")
                with (
                    patch.object(boundary, "RUNTIME_FILES", (runtime,)),
                    self.assertRaisesRegex(RuntimeError, tool),
                ):
                    boundary.validate(require_release=False)

    def test_web_runtime_gen6_history_reference_is_rejected(self) -> None:
        with TemporaryDirectory(dir=boundary.ROOT) as directory:
            runtime = Path(directory) / "ssi-serving.ts"
            runtime.write_text("output/serving/vnstock6/current/history", encoding="utf-8")
            with (
                patch.object(boundary, "RUNTIME_FILES", (runtime,)),
                self.assertRaisesRegex(RuntimeError, "output/serving/vnstock6"),
            ):
                boundary.validate(require_release=False)
