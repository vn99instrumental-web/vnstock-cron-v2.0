"""SSI production indicators through scripts/ssi_quant (ADR-040, E12).

The library, called with the parameters config/ssi_features.json pins, gives
the same numbers as the code it replaces (dual run), on ordinary bars and on
the edge cases: short history, a flat window, zero volume. Disagreement keeps
the old value and is recorded; nothing here may move a score.
"""
from __future__ import annotations

import copy
import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import ssi_feature_engine as engine
from scripts import ssi_independent_pipeline as pipeline
from scripts import ssi_raw_features as features
from scripts import ssi_v5_scoring as v5
from scripts.ssi_quant import registry as q
from tests.test_ssi_raw_features import FeatureTransport

ROOT = Path(__file__).resolve().parents[1]
BAR_FIELDS = [item["field"] for item in engine.fields("bars", "production")]
# ADR-058, ADR-060, ADR-066: computed for every row, scored by no published profile.
SHADOW_FIELDS = {
    "zero_return_ratio_252", "choppiness_14", "squeeze_on", "linreg_r2_20",
    "floor_hit_ratio_120", "hurst_rs_126", "up_ratio_252", "max_return_21",
    "bank_nim", "dso_days", "cash_cycle_days",
}


def bars(n: int, *, flat_from: int | None = None, zero_volume: bool = False) -> list[dict]:
    sample = q.sample_bars()
    rows = []
    for i in range(n):
        row = {
            "date": sample["time"][i], "open": sample["open"][i], "high": sample["high"][i],
            "low": sample["low"][i], "close": sample["close"][i],
            "volume": 0.0 if zero_volume else sample["volume"][i],
        }
        if flat_from is not None and i >= flat_from:
            row.update({"open": 50.0, "high": 50.0, "low": 50.0, "close": 50.0})
        rows.append(row)
    return rows


def technical(rows: list[dict]) -> dict:
    return features.technical_features(rows, None, rows[-1]["date"])


class Spec(unittest.TestCase):
    def test_spec_is_valid_and_complete(self) -> None:
        spec = engine.load_spec()
        self.assertEqual(spec["parity"]["mode"], "dual_run")
        self.assertEqual(sum(item["stage"] == "production" for item in spec["fields"]), 25)
        self.assertEqual(set(engine.load_spec_shadow_fields()), SHADOW_FIELDS)
        self.assertEqual(
            set(BAR_FIELDS),
            {"ema20", "ema50", "ema200", "rsi_14", "atr_14", "obv", "macd", "macd_signal", "willr_14",
             "stoch_k", "bb_mid", "bb_lower", "bb_upper", "cmf", "adx", "supertrend"},
        )
        self.assertEqual(len(engine.fields("statements", "production")), 6)
        self.assertEqual(len(engine.fields("index_bars")), 3)

    def test_every_bar_output_exists(self) -> None:
        sample = q.sample_bars()
        for item in engine.fields("bars") + engine.fields("index_bars"):
            outputs = q.compute(item["entry"], sample, **item["params"])
            self.assertIn(item["output"], outputs, item["field"])

    def test_bad_specs_are_refused(self) -> None:
        base = json.loads(engine.SPEC_PATH.read_text(encoding="utf-8"))

        def field(spec: dict, name: str) -> dict:
            return next(item for item in spec["fields"] if item["field"] == name)

        cases = {
            "unknown param": lambda s: s["fields"][0]["params"].update(seedx="first"),
            "bad stage": lambda s: s["fields"][0].update(stage="live"),
            "bad role": lambda s: s["fields"][0].update(role="other"),
            "shadow may not score": lambda s: s["fields"][2].update(stage="shadow"),
            "duplicate field": lambda s: s["fields"].append(dict(s["fields"][0])),
            "unknown entry": lambda s: s["fields"][0].update(entry="ta.nope"),
            "statements take no params": lambda s: field(s, "ratio_roe").update(params={"frequency": "year"}),
            "unknown sector rule": lambda s: field(s, "ratio_roe").update(none_for=["utility"]),
            "loose tolerance": lambda s: s["parity"].update(relative_tolerance=0.01),
            "rolling field needs its window": lambda s: field(s, "up_ratio_252").update(params={}),
            "rolling field needs window + 1 bars": lambda s: field(s, "up_ratio_252").update(min_bars=252),
            "other features functions are not bar fields": lambda s: field(s, "up_ratio_252").update(
                entry="features.volatility", params={"window": 252}),
            "a production field belongs to no single profile": lambda s: field(s, "adx").update(used_by=["x"]),
            "used_by names at least one profile": lambda s: field(s, "choppiness_14").update(used_by=[]),
        }
        for name, change in cases.items():
            spec = copy.deepcopy(base)
            change(spec)
            with self.subTest(name), self.assertRaises((engine.SpecError, Exception)):
                engine._validate(spec)

    def test_used_by_names_the_trial_profiles_that_score_the_field(self) -> None:
        config = json.loads(pipeline.CONFIG_PATH.read_text(encoding="utf-8"))
        named = {name for item in engine.load_spec()["fields"] for name in item.get("used_by") or ()}
        self.assertTrue(named)
        # A trial that production switched off keeps its fields; every trial that runs is named here.
        running = {name for name, profile in config["profiles"].items() if pipeline.profile_scorer(profile) != pipeline.V4_SCORER}
        self.assertLessEqual(running, named)
        for name in named:
            self.assertTrue(name not in config["profiles"] or pipeline.is_shadow_profile(config["profiles"][name]), name)
            self.assertEqual(engine.shadow_fields_of(name), set(v5.SHADOW_INPUTS))
        self.assertEqual(engine.shadow_fields_of("ssi-v4.18-independent"), set())

    def test_rolling_shadow_fields_equal_the_full_series(self) -> None:
        """The engine passes ``window + 1`` bars; the last value must not change."""
        for n in (14, 15, 20, 21, 120, 121, 126, 127, 252, 253, 300, 400):
            values, errors = engine.bar_values("bars", bars(n), stage="shadow")
            self.assertEqual(errors, {})
            full = engine._bars(bars(n))
            for item in engine.fields("bars", "shadow"):
                with self.subTest(bars=n, field=item["field"]):
                    if n < item["min_bars"]:
                        self.assertIsNone(values[item["field"]])
                        continue
                    expected = engine._last(q.compute(item["entry"], full, **item["params"])[item["output"]])
                    self.assertTrue(engine._same(values[item["field"]], expected, 1e-12))


class DualRunTechnical(unittest.TestCase):
    def assert_clean(self, result: dict) -> None:
        parity = result["quant_parity"]
        self.assertEqual(parity["checked"], len(BAR_FIELDS))
        self.assertEqual(parity["mismatched"], 0, parity["mismatches"])
        self.assertEqual(parity["errors"], {})

    def test_library_matches_old_code_at_every_history_length(self) -> None:
        for n in (1, 2, 5, 13, 14, 15, 19, 20, 21, 27, 28, 29, 49, 50, 60, 199, 200, 201, 260, 400):
            with self.subTest(bars=n):
                self.assert_clean(technical(bars(n)))

    def test_flat_window_and_zero_volume(self) -> None:
        flat = technical(bars(80, flat_from=40))
        self.assert_clean(flat)
        self.assertIsNone(flat["willr_14"])
        self.assertIsNone(flat["stoch_k"])
        still = technical(bars(30, flat_from=0))
        self.assert_clean(still)
        self.assertEqual(still["rsi_14"], 100.0)
        quiet = technical(bars(60, zero_volume=True))
        self.assert_clean(quiet)
        self.assertIsNone(quiet["cmf"])

    def test_disagreement_keeps_the_old_value(self) -> None:
        rows = bars(300)
        expected = technical(rows)
        real = engine.bar_values

        def skewed(data_kind, data, **kwargs):
            values, errors = real(data_kind, data, **kwargs)
            if data_kind == "bars" and kwargs.get("stage", "production") == "production":
                values["willr_14"] = (values["willr_14"] or 0) + 1.0
                values["adx"] = None
                errors["adx"] = "RuntimeError: boom"
            return values, errors

        with patch.object(engine, "bar_values", side_effect=skewed):
            result = technical(rows)
        # The old code's own numbers (the library's agree to ~1e-14).
        self.assertAlmostEqual(result["willr_14"], expected["willr_14"], places=9)
        self.assertAlmostEqual(result["adx"], expected["adx"], places=9)
        self.assertAlmostEqual(result["stop"], expected["stop"], places=9)
        self.assertEqual(result["quant_parity"]["mismatched"], 2)
        self.assertEqual({item["field"] for item in result["quant_parity"]["mismatches"]}, {"willr_14", "adx"})
        self.assertIn("adx", result["quant_parity"]["errors"])

    def test_shadow_field_is_computed_but_never_scored(self) -> None:
        spec = copy.deepcopy(engine.load_spec())
        spec["fields"].append({
            "field": "rsi_7", "data": "bars", "entry": "ta.rsi", "params": {"length": 7},
            "output": "RSI_7", "stage": "shadow", "role": "evidence",
        })
        engine._validate(spec)
        rows = bars(120)
        plain = technical(rows)
        with patch.object(engine, "load_spec", return_value=spec):
            result = technical(rows)
        self.assertIn("rsi_7", result["shadow_features"])
        self.assertIsNotNone(result["shadow_features"]["rsi_7"])
        self.assertNotIn("rsi_7", result)
        for field in BAR_FIELDS:
            self.assertEqual(result[field], plain[field], field)


class Reconcile(unittest.TestCase):
    def test_rules(self) -> None:
        chosen, record = engine.reconcile(
            {"a": 1.0 + 1e-12, "b": 2.0, "c": None, "d": None},
            {"a": 1.0, "b": 1.0, "c": 3.0, "d": None},
        )
        self.assertEqual(chosen, {"a": 1.0 + 1e-12, "b": 1.0, "c": 3.0, "d": None})
        self.assertEqual(record["mismatched"], 2)
        library_only = copy.deepcopy(engine.load_spec())
        library_only["parity"]["mode"] = "library_only"
        chosen, record = engine.reconcile({"b": 2.0}, {"b": 1.0}, spec=library_only)
        self.assertEqual(chosen, {"b": 2.0})
        self.assertEqual(record["checked"], 0)

    def test_tolerance_is_relative_to_the_value(self) -> None:
        self.assertTrue(engine._same(1e9, 1e9 + 0.5, 1e-9))
        self.assertFalse(engine._same(0.1, 0.1 + 2e-9, 1e-9))
        self.assertTrue(engine._same(None, None, 1e-9))
        self.assertFalse(engine._same(None, 0.0, 1e-9))


# A release verified clean in E12 (FHSC wide statements, 100 symbols).
VERIFIED_RELEASE = ROOT / "output" / "ssi" / "raw" / "releases" / "20261223T163225Z-883807df"


class DualRunStatements(unittest.TestCase):
    @unittest.skipUnless((VERIFIED_RELEASE / "manifest.json").exists(), "verified SSI release not checked out")
    def test_fhsc_wide_ratios_match_on_real_statements(self) -> None:
        from scripts.ssi_raw_store import read_dataset, read_endpoint_with_fallback, ENDPOINTS  # noqa: PLC0415
        maps = {}
        for endpoint in ("balance_sheet", "income_statement", "cash_flow"):
            values, _ = read_endpoint_with_fallback(VERIFIED_RELEASE, endpoint)
            maps[endpoint] = {str(value.get("symbol") or "").upper(): value for value in values}
        reference = read_dataset(VERIFIED_RELEASE, ENDPOINTS["reference"][1])
        industries = features.industry_map_from_reference(list(reference[0].get("rows") or []))
        # A bank, a life insurer, a securities firm and three companies.
        for symbol in ("ACB", "BVH", "SSI", "HPG", "FPT", "VNM"):
            with self.subTest(symbol=symbol):
                rows = [features._rows(maps[endpoint], symbol) for endpoint in ("balance_sheet", "income_statement", "cash_flow")]
                result = features.fundamental_features(*rows, "2026-12-23", industries.get(symbol))
                parity = result["quant_parity_statements"]
                self.assertEqual(parity["checked"], 6)
                self.assertEqual(parity["mismatched"], 0, parity["mismatches"])
                self.assertEqual(parity["library_period"], "2026-Q3")
        acb = features.fundamental_features(
            *[features._rows(maps[e], "ACB") for e in ("balance_sheet", "income_statement", "cash_flow")],
            "2026-12-23", industries.get("ACB"),
        )
        self.assertIsNone(acb["ratio_net_margin"])

    def test_old_value_kept_where_the_library_reads_no_line(self) -> None:
        """The one-item fixture has no parent-company profit line: the library
        gives no ROE/ROA, the dual run keeps the old numbers and says so."""
        transport = FeatureTransport()
        income = transport.fetch("income_statement", "FHSC", "FPT", {})
        balance = transport.fetch("balance_sheet", "FHSC", "FPT", {})
        cash = transport.fetch("cash_flow", "FHSC", "FPT", {})
        result = features.fundamental_features(balance, income, cash, "2026-11-25", "Technology")
        self.assertAlmostEqual(result["ratio_roe"], 51 / 225)
        self.assertAlmostEqual(result["ratio_roa"], 51 / 555)
        parity = result["quant_parity_statements"]
        # The library reads the one-item rows (bootstrap shape), stops at the
        # signal quarter (the 2027-Q1 row is ignored) and agrees on the rest.
        self.assertEqual({item["field"] for item in parity["mismatches"]}, {"ratio_roe", "ratio_roa"})
        self.assertEqual(parity["library_period"], "2026-Q3")

    def test_bootstrap_parent_profit_alias(self) -> None:
        from scripts.ssi_quant import fhsc_fields  # noqa: PLC0415
        rows = [
            {"report_period": "2026Q3", "item_id": "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY", "item_value": 7},
            {"report_period": "2026-Q2", "item_id": "IS_NET_REVENUE", "item_value": 70},
            {"report_period": "bad", "item_id": "IS_NET_REVENUE", "item_value": 1},
            {"report_period": "2026-Q2", "item_id": "BS_EQUITY", "item_value": 5},
        ]
        self.assertEqual(fhsc_fields.expand(rows, "income"), [
            {"period": "2026-Q2", "id": "IS_NET_REVENUE", "value": 70.0},
            {"period": "2026-Q3", "id": "IS_NET_PROFIT_AFTER_TAX_OF_PARENT", "value": 7.0},
        ])

    def test_report_period_after_the_signal_quarter_is_ignored(self) -> None:
        transport = FeatureTransport()
        income = transport.fetch("income_statement", "FHSC", "FPT", {})
        balance = transport.fetch("balance_sheet", "FHSC", "FPT", {})
        cash = transport.fetch("cash_flow", "FHSC", "FPT", {})
        values, _, period = engine.statement_values(
            balance, income, cash, "2026-06-30", "Technology", sector_rules=features.STATEMENT_SECTOR_RULES,
        )
        self.assertLessEqual(period or "", "2026-Q2")


class Reporting(unittest.TestCase):
    def test_summary_and_annotation(self) -> None:
        rows = [
            {"symbol": "AAA", "quant_parity": {"checked": 22, "mismatched": 0, "mismatches": [], "errors": {}}},
            {"symbol": "BBB", "quant_parity": {"checked": 22, "mismatched": 1, "mismatches": [
                {"field": "ratio_roe", "legacy": 0.1, "library": None}], "errors": {}}},
        ]
        summary = engine.summarize(rows, {"checked": 3, "mismatched": 0, "mismatches": []})
        self.assertEqual((summary["checked"], summary["mismatched"], summary["status"]), (47, 1, "mismatch"))
        self.assertEqual(summary["mismatched_by_field"], {"ratio_roe": 1})
        line = pipeline.report_quant_parity(summary)
        self.assertTrue(line.startswith("::error title=SSI quant parity (ADR-040)::"))
        clean = engine.summarize(rows[:1], {"checked": 3, "mismatched": 0, "mismatches": []})
        self.assertEqual(clean["status"], "clean")
        self.assertIsNone(pipeline.report_quant_parity(clean))
        self.assertEqual(pipeline._compact_parity(rows[1]["quant_parity"])["mismatched"], 1)


class LibraryDefaultsUnchanged(unittest.TestCase):
    """The E12 convention parameters default to the golden (TA-Lib) behaviour."""

    def test_defaults(self) -> None:
        sample = q.sample_bars()
        for name, convention in (
            ("ta.ema", {"seed": "sma"}), ("ta.macd", {"seed": "sma"}), ("ta.atr", {"first_tr": False}),
            ("ta.rsi", {"flat_value": 0.0}), ("ta.willr", {"flat_value": 0.0}), ("ta.stoch", {"flat_value": 0.0}),
            ("ta.cmf", {"min_periods": None}), ("ta.adx", {"method": "talib"}),
        ):
            with self.subTest(name):
                default, explicit = q.compute(name, sample), q.compute(name, sample, **convention)
                for key in default:
                    for a, b in zip(default[key], explicit[key]):
                        self.assertTrue(a == b or (a is None and b is None) or (isinstance(a, float) and math.isnan(a) and math.isnan(b)))


if __name__ == "__main__":
    unittest.main()
