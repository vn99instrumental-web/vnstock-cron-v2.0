import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_PAIRS = (
    ("ssi-v4.17-independent", "v6.4.17"),
    ("ssi-v4.18-independent", "v6.4.18"),
    ("ssi-v4.19-shadow-independent", "v6.4.19-shadow"),
)
SSI_SOURCE = ROOT / "web" / "lib" / "data-source" / "ssi-serving.ts"
SSI_UI = ROOT / "web" / "components" / "ssi-aligned-dashboard.tsx"
TABLE = ROOT / "web" / "components" / "signals-table.tsx"


class SsiDashboardFallbackContractTests(unittest.TestCase):
    def test_current_history_can_be_composed_without_backfill(self):
        for ssi_version, gen6_version in VERSION_PAIRS:
            with self.subTest(ssi_version=ssi_version):
                ssi_path = ROOT / "output" / "serving" / "ssi" / "current" / "history" / f"{ssi_version}.json"
                gen6_path = ROOT / "output" / "serving" / "vnstock6" / "current" / "history" / f"{gen6_version}.json"
                ssi_rows = json.loads(ssi_path.read_text(encoding="utf-8"))["rows"]
                gen6_rows = json.loads(gen6_path.read_text(encoding="utf-8"))["rows"]
                native_keys = {(row["signal_date"], row["symbol"]) for row in ssi_rows}
                fallback = {}
                for row in gen6_rows:
                    key = (row.get("signal_date"), row.get("symbol"))
                    if key in native_keys:
                        continue
                    previous = fallback.get(key)
                    if previous is None or str(row.get("snap_time") or "") >= str(previous.get("snap_time") or ""):
                        fallback[key] = row
                self.assertTrue(native_keys)
                self.assertTrue(fallback)
                self.assertTrue(native_keys.isdisjoint(fallback))
    def test_fallback_is_history_only_and_keeps_gen6_provenance(self):
        source = SSI_SOURCE.read_text(encoding="utf-8")
        history_block = source[source.index("async history("):source.index("async analysis(")]
        self.assertIn("gen6HistoryFallback(nativeKeys, version)", history_block)
        self.assertIn('display_source: "gen6_fallback"', source)
        self.assertIn('calculation_engine: "gen6"', source)
        self.assertIn('scoring_version: SSI_HISTORY_FALLBACK_VERSIONS[version]', source)
        self.assertIn("nativeKeys.has(key)", source)
        self.assertNotIn("gen6HistoryFallback", source[source.index("async today("):source.index("async history(")])
        self.assertNotIn("gen6HistoryFallback", source[source.index("async analysis("):])

    def test_current_dashboard_normalizes_price_units_and_preserves_depth_reason(self):
        source = SSI_SOURCE.read_text(encoding="utf-8")
        self.assertIn("function kvndPrice", source)
        self.assertIn('price_unit: "kVND"', source)
        self.assertIn("evidenceDepthStatus", source)

    def test_ui_labels_fallback_and_does_not_claim_ssi_ic(self):
        ui = SSI_UI.read_text(encoding="utf-8")
        table = TABLE.read_text(encoding="utf-8")
        self.assertIn("Lịch sử tham chiếu Gen 6", ui)
        self.assertIn("không tham gia score hoặc IC của SSI", ui)
        self.assertIn("Gen 6 lịch sử", table)
        self.assertIn('dashboard.ic[`ret_${horizon}d`]', ui)


if __name__ == "__main__":
    unittest.main()
