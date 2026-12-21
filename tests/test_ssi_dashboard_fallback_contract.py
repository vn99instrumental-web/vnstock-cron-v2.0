import gzip
import hashlib
import json
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SSI_VERSIONS = (
    "ssi-v4.17-independent",
    "ssi-v4.18-independent",
    "ssi-v4.19-shadow-independent",
)
BOOTSTRAP_ROOT = ROOT / "output" / "serving" / "ssi" / "history-bootstrap"
SSI_SOURCE = ROOT / "web" / "lib" / "data-source" / "ssi-serving.ts"
SSI_UI = ROOT / "web" / "components" / "ssi-aligned-dashboard.tsx"
TABLE = ROOT / "web" / "components" / "signals-table.tsx"


class SsiDashboardHistoryBootstrapContractTests(unittest.TestCase):
    def test_history_bootstrap_is_immutable_ssi_owned_and_past_only(self):
        pointer = json.loads((BOOTSTRAP_ROOT / "current.json").read_text(encoding="utf-8"))
        manifest_path = BOOTSTRAP_ROOT / pointer["path"]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        cutoff = date.fromisoformat(pointer["cutoff_date"])

        self.assertEqual(manifest["namespace"], "ssi-independent-serving-history-bootstrap")
        self.assertEqual(manifest["bootstrap_id"], pointer["bootstrap_id"])
        self.assertTrue(manifest["historical_only"])
        self.assertTrue(manifest["immutable"])
        self.assertFalse(manifest["runtime_gen6_dependency"])

        datasets = {item["version"]: item for item in manifest["datasets"]}
        self.assertEqual(set(datasets), set(SSI_VERSIONS))
        for version in SSI_VERSIONS:
            with self.subTest(version=version):
                item = datasets[version]
                body = (manifest_path.parent / item["path"]).read_bytes()
                self.assertEqual(len(body), item["bytes"])
                self.assertEqual(hashlib.sha256(body).hexdigest(), item["sha256"])
                payload = json.loads(gzip.decompress(body))
                self.assertEqual(payload["namespace"], manifest["namespace"])
                self.assertEqual(payload["bootstrap_id"], manifest["bootstrap_id"])
                self.assertEqual(payload["version"], version)
                self.assertTrue(payload["rows"])
                keys = set()
                for row in payload["rows"]:
                    key = (row["signal_date"], row["symbol"])
                    self.assertNotIn(key, keys)
                    keys.add(key)
                    self.assertLess(date.fromisoformat(row["signal_date"]), cutoff)
                    self.assertEqual(row["scoring_version"], version)
                    self.assertEqual(row["breakdown"]["display_source"], "ssi_history_bootstrap")
                    self.assertFalse(row["breakdown"]["runtime_gen6_dependency"])

    def test_runtime_reads_ssi_bootstrap_and_never_gen6_history(self):
        source = SSI_SOURCE.read_text(encoding="utf-8")
        history_block = source[source.index("async history("):source.index("async analysis(")]
        self.assertIn("ssiHistoryBootstrap(nativeKeys, version)", history_block)
        self.assertIn('SSI_HISTORY_BOOTSTRAP_ROOT = "output/serving/ssi/history-bootstrap"', source)
        self.assertIn('display_source: "ssi_history_bootstrap"', source)
        self.assertIn("nativeKeys.has(key)", source)
        self.assertNotIn("output/serving/vnstock6", source)
        self.assertNotIn("gen6HistoryFallback", source)
        self.assertNotIn("ssiHistoryBootstrap", source[source.index("async today("):source.index("async history(")])
        # Analysis/IC stays SSI-native only. Chart markers (ADR: Gen 6 past rows are
        # display-only history) may fill missing (date, symbol) cells from the bootstrap.
        self.assertNotIn("ssiHistoryBootstrap", source[source.index("async analysis("):source.index("async chart(")])
        chart_block = source[source.index("async chart("):]
        self.assertIn("ssiHistoryBootstrap(nativeKeys, version)", chart_block)
        self.assertIn("historical_only: true", chart_block)

    def test_current_dashboard_normalizes_price_units_and_preserves_depth_reason(self):
        source = SSI_SOURCE.read_text(encoding="utf-8")
        self.assertIn("function kvndPrice", source)
        self.assertIn('price_unit: "kVND"', source)
        self.assertIn("evidenceDepthStatus", source)

    def test_ui_labels_immutable_bootstrap_and_does_not_claim_ssi_ic(self):
        ui = SSI_UI.read_text(encoding="utf-8")
        table = TABLE.read_text(encoding="utf-8")
        self.assertIn("Snapshot lịch sử SSI bất biến", ui)
        self.assertIn("Runtime không đọc lại Gen 6", ui)
        self.assertIn("không tham gia score hoặc IC của SSI", ui)
        self.assertIn("SSI bootstrap lịch sử", table)
        self.assertIn("dashboard.ic", ui)


if __name__ == "__main__":
    unittest.main()
