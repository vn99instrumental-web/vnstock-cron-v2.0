"""ADR-029: revenue YoY for financial firms and the decision cuts, SSI and Gen6 alike.

Both engines read the same FHSC wide income rows (total operating income for a
bank) with their own code and must give the same revenue YoY, growth value and
decision at the -10 / -25 cuts. The Gen6 raw adapter imports vnstock, so this
runs in the Gen6 test environment (gen6_e2e_production.yml).
"""
from __future__ import annotations

import unittest

import pandas as pd

from scripts import ssi_independent_pipeline as ssi
from scripts.ssi_normalization import canonical_fundamental_features
from scripts.ssi_raw_features import normalize_fhsc_statement
from scripts.validate_gen6_ssi_parity import NUMBER_SETS, shares_definition
from scripts.vnstock6_raw_adapter import _normalize_statement
from scripts.vnstock6_signal_definitions import SIGNAL_DEFINITIONS as GEN6_DEFINITIONS
from scripts.vnstock6_v4_scoring import _decision as gen6_decision, growth_value, statement_revenue_growth

ALL_SECTOR_GROWTH = "revenue_profit_yoy_mean_all_sectors_v4"

SIGNAL_DATE = "2026-12-22"
QUARTERS = ((2026, 3), (2026, 2), (2026, 1), (2025, 4), (2025, 3))


def bank_income(operating_income: tuple[float, ...], profits: tuple[float, ...]) -> list[dict]:
    """FHSC wide bank rows, newest first, as the provider returns them."""
    return [
        {"year": year, "quarter": quarter, "tongthunhaphoatdong": income,
         "thunhaplaithuan": income * .8, "loinhuansauthue": profit, "codongcuacongtyme": profit * .99}
        for (year, quarter), income, profit in zip(QUARTERS, operating_income, profits)
    ]


def ssi_growth(rows: list[dict], industry: str) -> dict:
    income = normalize_fhsc_statement(rows, "income")
    return canonical_fundamental_features([], income, [], SIGNAL_DATE, industry)


def gen6_revenue(rows: list[dict]) -> float | None:
    return statement_revenue_growth(_normalize_statement(pd.DataFrame(rows), "income"), SIGNAL_DATE)


class FinancialRevenueGrowthTests(unittest.TestCase):
    def test_bank_revenue_yoy_is_total_operating_income_in_both_engines(self):
        # VCB, 2026-Q3 FHSC raw: 25,431.1 bn against 18,052.1 bn a year earlier.
        rows = bank_income((25431.117e9, 26371.601e9, 21179.81e9, 19269.531e9, 18052.128e9),
                           (9041.121e9, 9200e9, 8800e9, 8500e9, 9028.0e9))
        features = ssi_growth(rows, "Ngân hàng")
        expected = 25431.117e9 / 18052.128e9 - 1
        self.assertAlmostEqual(features["growth_revenue_yoy"], expected, places=12)
        self.assertAlmostEqual(gen6_revenue(rows), expected, places=12)
        self.assertEqual(features["growth_input_count"], 2)

    def test_growth_value_matches_the_ssi_signal(self):
        rows = bank_income((130e9, 120e9, 110e9, 105e9, 100e9), (12e9, 11e9, 10e9, 10e9, 15e9))
        features = ssi_growth(rows, "Ngân hàng")
        revenue, profit = features["growth_revenue_yoy"], features["growth_profit_yoy"]
        self.assertAlmostEqual(revenue, .3)
        self.assertAlmostEqual(profit, 12 / 15 - 1)
        ssi_signal = ssi._growth_signal({"growth_revenue_yoy": revenue, "growth_profit_yoy": profit})
        self.assertAlmostEqual(round(growth_value(gen6_revenue(rows), profit) * 5, 4), ssi_signal, places=4)

    def test_a_falling_or_negative_base_keeps_the_provider_sign_rule(self):
        rows = bank_income((-40e9, 10e9, 10e9, 10e9, -50e9), (1e9,) * 5)
        expected = -40e9 / 50e9 + 1  # prior < 0: current / |prior| + 1
        self.assertAlmostEqual(ssi_growth(rows, "Ngân hàng")["growth_revenue_yoy"], expected)
        self.assertAlmostEqual(gen6_revenue(rows), expected)

    def test_fewer_than_five_quarters_has_no_revenue_growth(self):
        rows = bank_income((130e9, 120e9, 110e9, 105e9), (12e9, 11e9, 10e9, 10e9))
        self.assertIsNone(ssi_growth(rows, "Ngân hàng")["growth_revenue_yoy"])
        self.assertIsNone(gen6_revenue(rows))

    def test_quarters_after_the_signal_date_are_ignored(self):
        rows = bank_income((130e9, 120e9, 110e9, 105e9, 100e9), (12e9, 11e9, 10e9, 10e9, 15e9))
        rows.insert(0, {"year": 2027, "quarter": 1, "tongthunhaphoatdong": 999e9, "loinhuansauthue": 1e9})
        self.assertAlmostEqual(gen6_revenue(rows), .3)
        self.assertAlmostEqual(ssi_growth(rows, "Ngân hàng")["growth_revenue_yoy"], .3)

    def test_no_growth_input_gives_no_value(self):
        self.assertIsNone(growth_value(None, None))
        self.assertAlmostEqual(growth_value(.5, None), 1.0)


class DefinitionAndParityTests(unittest.TestCase):
    def test_both_engines_declare_all_sector_growth(self):
        self.assertEqual(ssi.SIGNAL_DEFINITIONS["growth_core"], ALL_SECTOR_GROWTH)
        self.assertEqual(GEN6_DEFINITIONS["growth_core"], ALL_SECTOR_GROWTH)
        self.assertEqual(ssi.SIGNAL_DEFINITION_VERSION, "ssi-signal-defs-7")

    def test_parity_compares_growth_inputs_only_when_both_declare_it(self):
        both = {"signal_definitions": {"growth_core": ALL_SECTOR_GROWTH}}
        old = {"signal_definitions": {"fund_core": "six_ratio_mean_plus_pe_pb_bands_v4"}}
        self.assertTrue(shares_definition("growth_core", both, both))
        self.assertFalse(shares_definition("growth_core", both, old))
        growth_inputs = {field for when, fields in NUMBER_SETS if when == "growth_core" for field in fields}
        self.assertLessEqual({"growth_revenue_yoy", "growth_profit_yoy"}, growth_inputs)


class DecisionCutTests(unittest.TestCase):
    def test_each_cut_belongs_to_the_band_above_it(self):
        thresholds = {"strong_buy": 50, "buy": 25, "sell": -10, "strong_sell": -25}
        cases = {
            50.0: "STRONG BUY", 49.99: "BUY", 25.0: "BUY", 24.99: "NEUTRAL",
            -10.0: "NEUTRAL", -10.01: "SELL", -25.0: "SELL", -25.01: "STRONG SELL",
        }
        for score, decision in cases.items():
            with self.subTest(score=score):
                self.assertEqual(ssi._decision(score, thresholds), decision)
                self.assertEqual(gen6_decision(score), decision)


if __name__ == "__main__":
    unittest.main()
