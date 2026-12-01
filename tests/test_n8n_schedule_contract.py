import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / "n8n" / "shared-raw-ssi-fhsc-schedule.json"
UNIFIED = ROOT / ".github" / "workflows" / "shared_raw_ssi_fhsc.yml"


class N8nScheduleContractTests(unittest.TestCase):
    def test_cadences_dispatch_only_unified_workflow(self):
        value = json.loads(WORKFLOW.read_text(encoding="utf-8"))
        self.assertFalse(value["active"])
        self.assertEqual(value["settings"]["timezone"], "Asia/Ho_Chi_Minh")
        nodes = {node["name"]: node for node in value["nodes"]}
        expected = {
            "Intraday ICT weekdays": [
                "25 9 * * 1-5", "25 10 * * 1-5", "25 11 * * 1-5",
                "25 13 * * 1-5", "25 14 * * 1-5",
            ],
            "Daily ICT weekdays": ["5 15 * * 1-5"],
            "Weekly ICT Sunday": ["15 7 * * 0"],
        }
        for name, expressions in expected.items():
            actual = [item["expression"] for item in nodes[name]["parameters"]["rule"]["interval"]]
            self.assertEqual(actual, expressions)
        for cadence in ("intraday", "daily", "weekly"):
            node = nodes[f"Dispatch unified {cadence}"]
            params = node["parameters"]
            self.assertEqual(params["method"], "POST")
            self.assertTrue(params["url"].endswith("/shared_raw_ssi_fhsc.yml/dispatches"))
            self.assertEqual(json.loads(params["body"]), {
                "ref": "main", "inputs": {"cadence": cadence, "engine": "both"},
            })
            self.assertEqual(params["authentication"], "predefinedCredentialType")
            self.assertEqual(params["nodeCredentialType"], "githubApi")
            self.assertNotIn("credentials", node)
            self.assertNotIn("token", json.dumps(node).lower())

    def test_canonical_n8n_does_not_reference_legacy_workflows(self):
        export = WORKFLOW.read_text(encoding="utf-8")
        for filename in (
            "vnstock6_native_production.yml",
            "vnstock6_daily_maintenance.yml",
            "vnstock6_fundamental_refresh.yml",
            "ssi_independent_production.yml",
        ):
            self.assertNotIn(filename, export)
            workflow = (ROOT / ".github" / "workflows" / filename).read_text(encoding="utf-8")
            self.assertNotIn("\n  schedule:", workflow)

    def test_unified_supports_both_and_calculator_only_retries(self):
        text = UNIFIED.read_text(encoding="utf-8")
        self.assertIn("name: Unified SSI FHSC data production", text)
        self.assertIn("options: [both, gen6, ssi]", text)
        self.assertIn('if [ "$CALC_ENGINE" != "both" ] && [ -z "$REQUESTED_RAW_RELEASE_ID" ]', text)
        self.assertIn('test "$CALC_ENGINE" = "both"', text)
        self.assertIn("inputs.engine == 'gen6'", text)
        self.assertIn("inputs.engine == 'ssi'", text)
        self.assertNotIn("gh workflow run", text)
        self.assertNotIn("actions: write", text)
        self.assertEqual(text.count("Revalidate dashboard once"), 1)

    def test_gen6_runs_and_publishes_before_ssi(self):
        text = UNIFIED.read_text(encoding="utf-8")
        ordered = (
            "Persist provider raw before any calculation",
            "Calculate Gen 6 from stored raw",
            "Publish Gen 6 calculation storage",
            "Calculate SSI from the same stored raw",
            "Publish SSI calculation storage",
            "Validate same raw snapshot and 17-signal contract",
        )
        positions = [text.index(name) for name in ordered]
        self.assertEqual(positions, sorted(positions))

    def test_calculators_share_raw_but_publish_independently(self):
        text = UNIFIED.read_text(encoding="utf-8")
        self.assertIn('RAW_RELEASE_ID: ${{ steps.release.outputs.release_id }}', text)
        self.assertIn("git add -- output/history/vnstock6", text)
        self.assertIn("git add -- output/history/ssi-independent output/serving/ssi", text)
        self.assertIn("id: publish_gen6", text)
        self.assertIn("id: publish_ssi", text)
        self.assertIn("steps.gen6.outcome == 'success'", text)
        self.assertIn("steps.ssi.outcome == 'success'", text)
        self.assertIn("Record independent calculation and parity status", text)
        self.assertIn("scripts/calculation_status.py engine --engine gen6", text)
        self.assertIn("scripts/calculation_status.py engine --engine ssi", text)
        self.assertIn("scripts/calculation_status.py pair", text)
        self.assertIn("Enforce Gen 6 and SSI signal formula parity", text)
        self.assertIn("python -m scripts.validate_gen6_ssi_parity", text)

    def test_failed_engine_does_not_block_other_engine_publish(self):
        text = UNIFIED.read_text(encoding="utf-8")
        self.assertIn("if: always() && (inputs.engine == 'both' || inputs.engine == 'gen6') && steps.gen6.outcome == 'success'", text)
        self.assertIn("if: always() && (inputs.engine == 'both' || inputs.engine == 'ssi') && steps.ssi.outcome == 'success'", text)
        gen6_publish = text[text.index("Publish Gen 6 calculation storage"):text.index("Calculate SSI from the same stored raw")]
        self.assertNotIn("steps.ssi.outcome", gen6_publish)
        self.assertEqual(text.count("git reset --mixed origin/main"), 4)

    def test_manual_ssi_retry_uses_serialized_writer_and_never_collects(self):
        ssi = (ROOT / ".github" / "workflows" / "ssi_independent_production.yml").read_text(encoding="utf-8")
        self.assertIn("group: vnstock-main-writer", ssi)
        self.assertIn("cancel-in-progress: false", ssi)
        self.assertIn('python -m scripts.ssi_raw_features --raw-release-id "$RAW_RELEASE_ID"', ssi)
        self.assertIn("python -m scripts.ssi_independent_pipeline build", ssi)
        self.assertNotIn(" collect --cadence ", ssi)
        self.assertNotIn("gh workflow run shared_raw_ssi_fhsc.yml", ssi)


if __name__ == "__main__":
    unittest.main()
