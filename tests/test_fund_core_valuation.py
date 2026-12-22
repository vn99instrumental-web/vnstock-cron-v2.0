"""ADR-026 (E9.17, hybrid): P/E and P/B bands in fund_core, SSI and Gen6 alike.

Both engines must give the same band part for the same P/E or P/B, read the
same parent-company profit and equity from the same FHSC statement rows, and
produce the same fund_core. Neither module here imports vnstock.
"""
from __future__ import annotations

import unittest

import pandas as pd

from scripts import ssi_independent_pipeline as ssi
from scripts.shared_normalization import expand_fhsc_wide_statement
from scripts.ssi_normalization import canonical_fundamental_features
from scripts.ssi_raw_features import listed_shares_from_reference, normalize_fhsc_statement, valuation_features
from scripts.vnstock6_raw_adapter import _normalize_statement, reference_listed_shares
from scripts.vnstock6_signal_definitions import LEGACY_CONTRACT, SIGNAL_DEFINITIONS as GEN6_DEFINITIONS
from scripts.vnstock6_v4_scoring import (
    fund_core_signal, pb_band_part as gen6_pb, pe_band_part as gen6_pe, valuation_inputs, valuation_metrics,
)

RATIOS = {
    "RT_PRT_ROE": .18, "RT_PRT_ROA": .07, "RT_PRT_GROSS_MARGIN": .3,
    "RT_PRT_NET_MARGIN": .12, "RT_LQD_CR": 1.4, "RT_LEV_DE": .9,
}
SSI_RATIO_KEYS = {
    "RT_PRT_ROE": "ratio_roe", "RT_PRT_ROA": "ratio_roa", "RT_PRT_GROSS_MARGIN": "ratio_gross_margin",
    "RT_PRT_NET_MARGIN": "ratio_net_margin", "RT_LQD_CR": "ratio_current", "RT_LEV_DE": "ratio_debt_equity",
}


def ssi_row(ratios: dict, pe=None, pb=None) -> dict:
    return {**{SSI_RATIO_KEYS[key]: value for key, value in ratios.items()}, "pe_ttm": pe, "pb": pb}


class BandTests(unittest.TestCase):
    # Old v4 points divided by the band's maximum (10 for P/E, 5 for P/B).
    PE_CASES = (
        (None, None), (0, None), (-3, -.5), (.1, 1.0), (9.99, 1.0), (10, .7), (14.99, .7),
        (15, .3), (25, .3), (25.01, -.5), (80, -.5),
    )
    PB_CASES = (
        (None, None), (0, None), (-.4, -1.0), (.5, 1.0), (.999, 1.0), (1, .6), (2, .6),
        (2.01, 0.0), (3, 0.0), (3.01, -.6), (9, -.6),
    )

    def test_pe_bands_match_old_points_in_both_engines(self):
        for pe, expected in self.PE_CASES:
            with self.subTest(pe=pe):
                self.assertEqual(ssi.pe_band_part(pe), expected)
                self.assertEqual(gen6_pe(pe), expected)

    def test_pb_bands_match_old_points_in_both_engines(self):
        for pb, expected in self.PB_CASES:
            with self.subTest(pb=pb):
                self.assertEqual(ssi.pb_band_part(pb), expected)
                self.assertEqual(gen6_pb(pb), expected)


class FundCoreTests(unittest.TestCase):
    def test_hybrid_mean_is_equal_in_both_engines(self):
        parts = [
            (RATIOS["RT_PRT_ROE"] - .08) / .15, (RATIOS["RT_PRT_ROA"] - .03) / .08,
            (RATIOS["RT_PRT_GROSS_MARGIN"] - .15) / .25, (RATIOS["RT_PRT_NET_MARGIN"] - .05) / .15,
            (RATIOS["RT_LQD_CR"] - 1) / 1, (1.5 - RATIOS["RT_LEV_DE"]) / 1.5,
        ]
        parts = [max(-1, min(1, part)) for part in parts] + [.7, .6]  # P/E 12, P/B 1.5
        expected = round(sum(parts) / len(parts) * 8, 4)
        self.assertEqual(ssi._fundamental_signal(ssi_row(RATIOS, 12, 1.5)), expected)
        self.assertEqual(fund_core_signal({"ratios": RATIOS, "pe_ttm": 12, "pb": 1.5}), expected)

    def test_without_valuation_fund_core_keeps_the_six_ratio_mean(self):
        mean = .5
        ssi_value = ssi._fundamental_signal(ssi_row(RATIOS))
        gen6_value = fund_core_signal({"ratios": RATIOS, "fundamental": mean})
        self.assertEqual(ssi_value, gen6_value)
        # A caller with no ratio table keeps the stored mean (native Gen6 cache shape).
        self.assertEqual(fund_core_signal({"fundamental": mean}), 4.0)

    def test_loss_and_negative_equity_count_against_the_score(self):
        for pe, pb in ((-5, 1.5), (12, -.3), (-5, -.3)):
            with self.subTest(pe=pe, pb=pb):
                self.assertEqual(
                    ssi._fundamental_signal(ssi_row(RATIOS, pe, pb)),
                    fund_core_signal({"ratios": RATIOS, "pe_ttm": pe, "pb": pb}),
                )
        self.assertLess(
            ssi._fundamental_signal(ssi_row(RATIOS, -5, -.3)), ssi._fundamental_signal(ssi_row(RATIOS)),
        )

    def test_valuation_alone_scores_when_ratios_are_missing(self):
        self.assertEqual(ssi._fundamental_signal(ssi_row({}, 8, .8)), 8.0)
        self.assertEqual(fund_core_signal({"ratios": {}, "pe_ttm": 8, "pb": .8}), 8.0)
        self.assertIsNone(ssi._fundamental_signal(ssi_row({})))
        self.assertIsNone(fund_core_signal({"ratios": {}}))

    def test_both_engines_declare_the_hybrid_definition(self):
        self.assertEqual(ssi.SIGNAL_DEFINITIONS["fund_core"], "six_ratio_mean_plus_pe_pb_bands_v4")
        self.assertEqual(GEN6_DEFINITIONS["fund_core"], ssi.SIGNAL_DEFINITIONS["fund_core"])
        self.assertEqual(LEGACY_CONTRACT["definitions"]["fund_core"], ssi.SIGNAL_DEFINITIONS["fund_core"])


def wide_quarter(year: int, quarter: int, **fields) -> dict:
    return {"year": year, "quarter": quarter, **fields}


INCOME = [
    wide_quarter(2025, 3, **{"loinhuansauthuecuacongtyme": 90.0}),
    wide_quarter(2025, 4, **{"loinhuansauthuecuacongtyme": 100.0}),
    wide_quarter(2026, 1, **{"loinhuansauthuecuacongtyme": 110.0}),
    wide_quarter(2026, 2, **{"loinhuansauthuecuacongtyme": 120.0}),
    wide_quarter(2026, 3, **{"loinhuansauthuecuacongtyme": 130.0}),
    wide_quarter(2027, 1, **{"loinhuansauthuecuacongtyme": 999.0}),  # after the signal quarter
]
BALANCE = [
    wide_quarter(2026, 2, vonchusohuu=1_000.0, loiichcodongkhongkiemsoat=50.0),
    wide_quarter(2026, 3, vonchusohuu=1_200.0, loiichcodongkhongkiemsoat=80.0),
]


class StatementInputTests(unittest.TestCase):
    def ssi(self, income, balance, industry):
        result = canonical_fundamental_features(
            normalize_fhsc_statement(balance, "balance"), normalize_fhsc_statement(income, "income"), [],
            "2026-12-22", industry,
        )
        return {key: result[key] for key in ("net_profit_ttm", "equity_parent_latest")}

    def gen6(self, income, balance, industry):
        return valuation_inputs(
            _normalize_statement(pd.DataFrame(balance), "balance"),
            _normalize_statement(pd.DataFrame(income), "income"), "2026-12-22", industry,
        )

    def test_profit_field_exists_in_the_shared_table(self):
        rows = expand_fhsc_wide_statement(INCOME[:1], "income")
        self.assertEqual({row["item_id"] for row in rows}, {"IS_NET_PROFIT_AFTER_TAX_OF_PARENT"})

    def test_ttm_profit_and_parent_equity_match_ssi(self):
        expected = {"net_profit_ttm": 460.0, "equity_parent_latest": 1_120.0}
        self.assertEqual(self.ssi(INCOME, BALANCE, "Thép"), expected)
        self.assertEqual(self.gen6(INCOME, BALANCE, "Thép"), expected)

    def test_banks_keep_total_equity(self):
        expected = {"net_profit_ttm": 460.0, "equity_parent_latest": 1_200.0}
        self.assertEqual(self.ssi(INCOME, BALANCE, "Ngân hàng"), expected)
        self.assertEqual(self.gen6(INCOME, BALANCE, "Ngân hàng"), expected)

    def test_fewer_than_four_quarters_has_no_ttm(self):
        short = INCOME[2:5]
        self.assertIsNone(self.ssi(short, BALANCE, "Thép")["net_profit_ttm"])
        self.assertIsNone(self.gen6(short, BALANCE, "Thép")["net_profit_ttm"])

    def test_quarters_need_not_be_consecutive(self):
        gap = [INCOME[0], INCOME[2], INCOME[3], INCOME[4]]  # 2025-Q4 missing
        self.assertEqual(self.ssi(gap, BALANCE, "Thép")["net_profit_ttm"], 450.0)
        self.assertEqual(self.gen6(gap, BALANCE, "Thép")["net_profit_ttm"], 450.0)

    def test_empty_statements(self):
        empty = pd.DataFrame()
        self.assertEqual(
            valuation_inputs(empty, empty, "2026-12-22", None),
            {"net_profit_ttm": None, "equity_parent_latest": None},
        )
        self.assertEqual(
            valuation_inputs(None, None, "2026-12-22", None),
            {"net_profit_ttm": None, "equity_parent_latest": None},
        )


class ValuationMetricTests(unittest.TestCase):
    def test_market_cap_pe_pb_match_ssi(self):
        for price, shares, profit, equity in (
            (25, 1e9, 2e12, 20e12), (25, 1e9, -1e12, 20e12), (25, 1e9, 0, -5e12),
            (None, 1e9, 2e12, 20e12), (25, None, 2e12, 20e12), (25, 1e9, None, None),
        ):
            with self.subTest(price=price, shares=shares, profit=profit, equity=equity):
                ssi_result = valuation_features(
                    price, shares, {"net_profit_ttm": profit, "equity_parent_latest": equity},
                )
                gen6_result = valuation_metrics(price, shares, profit, equity)
                for key in ("listed_shares", "market_cap_bil", "pe_ttm", "pb"):
                    self.assertEqual(gen6_result[key], ssi_result[key], key)

    def test_listed_shares_from_the_release_reference(self):
        rows = [
            {"symbol": "hpg", "listed_share": 6_396_250_200}, {"ticker": "FPT", "listed_shares": "1471000000"},
            {"symbol": "BAD", "listed_share": "n/a"},
        ]
        self.assertEqual(
            {key: value for key, value in listed_shares_from_reference(rows).items() if value is not None},
            {"HPG": 6_396_250_200.0, "FPT": 1_471_000_000.0},
        )

        class Raw:
            def rows(self, endpoint):
                assert endpoint == "reference"
                return rows

        self.assertEqual(reference_listed_shares(Raw()), {"HPG": 6_396_250_200.0, "FPT": 1_471_000_000.0})


if __name__ == "__main__":
    unittest.main()
