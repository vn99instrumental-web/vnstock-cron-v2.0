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

    def test_scheduled_migration_reference_is_rejected(self) -> None:
        with TemporaryDirectory(dir=boundary.ROOT) as directory:
            runtime = Path(directory) / "workflow.yml"
            runtime.write_text(
                "run: python scripts/migrate_ssi_history_bootstrap.py\n",
                encoding="utf-8",
            )
            with (
                patch.object(boundary, "RUNTIME_FILES", (runtime,)),
                self.assertRaisesRegex(
                    RuntimeError,
                    "migrate_ssi_history_bootstrap",
                ),
            ):
                boundary.validate(require_release=False)
