"""Indicators under watch (ADR-066): right values, in no score, measured, never in the way of a run."""
from __future__ import annotations

import contextlib
import io
import math
import random
import unittest
from unittest.mock import patch

from scripts import ssi_independent_pipeline as pipeline
from scripts import ssi_raw_features as features
from scripts import ssi_v5_scoring as v5
from scripts import ssi_watched_indicators as module
from scripts.ssi_quant import registry as q
from tests import test_ssi_independent_pipeline as pipeline_tests

V5, PUBLISHED = pipeline_tests.V5, pipeline_tests.PUBLISHED
WATCHED_FIELDS = [item.field for item in module.WATCHED]


def bars(seed: int, sessions: int = 90, close: float = 50.0) -> list[dict]:
    """A random walk, one bar for each of the first days from 2026-01-01."""
    rng, rows = random.Random(seed), []
    for index in range(sessions):
        opened, close = close, close * math.exp(rng.gauss(0, .02))
        rows.append({"date": f"2026-{1 + index // 28:02d}-{1 + index % 28:02d}", "open": opened, "close": close,
                     "high": max(opened, close) * 1.01, "low": min(opened, close) * .99, "volume": 1e6})
    return rows


def closes(rows: list[dict]) -> tuple[list[str], list[float]]:
    return [row["date"] for row in rows], [row["close"] for row in rows]


class ValueTests(unittest.TestCase):
    INDEX = bars(1, close=1500.0)

    def test_the_four_readings_equal_the_library(self):
        for seed in range(2, 8):
            rows = bars(seed)
            data = {name: [row[name] for row in rows] for name in ("open", "high", "low", "close", "volume")}
            last = lambda entry, output, **params: q.compute(entry, data, **params)[output][-1]  # noqa: B023, E731
            macd, price = last("ta.macd", "MACD_12_26_9", seed="first"), rows[-1]["close"]
            low, high = (last("ta.donchian", f"{name}_55_55", lower_length=55, upper_length=55) for name in ("DCL", "DCU"))
            expected = {
                "momentum_rs_63": last("ta.rs_line", "RS_MANSFIELD_63", length=63, benchmark=closes(self.INDEX)[1]) / 100,
                "momentum_ma50_gap": price / last("ta.sma", "SMA_50", length=50) - 1,
                "momentum_channel_55": (price - low) / (high - low), "momentum_macd": macd / price,
            }
            parts = module.momentum_parts(rows, *closes(self.INDEX), macd)
            self.assertEqual(tuple(parts), module.MOMENTUM_PARTS)
            for name, value in expected.items():
                self.assertAlmostEqual(parts[name], value, places=12, msg=name)

    def test_inside_a_session_the_last_known_index_level_gives_the_same_ranking(self):
        def ranking(index):
            strength = {seed: module.momentum_parts(bars(seed), *closes(index), 0.1)["momentum_rs_63"] for seed in range(2, 12)}
            return sorted(strength, key=strength.get)
        self.assertEqual(ranking(self.INDEX), ranking(self.INDEX[:-1]))

    def test_too_little_data_gives_no_reading(self):
        nothing, index = dict.fromkeys(module.MOMENTUM_PARTS), closes(self.INDEX)
        rows = bars(2)
        self.assertEqual(module.momentum_parts(rows[-62:], *index, .1), nothing)
        self.assertNotIn(None, module.momentum_parts(rows[-63:], *index, .1).values())
        self.assertEqual(module.momentum_parts([], *index, .1), nothing)
        self.assertEqual(module.momentum_parts([*rows[:-1], {**rows[-1], "close": 0.0}], *index, .1), nothing)
        self.assertEqual(module.momentum_parts(rows, *closes(self.INDEX[-10:]), .1), nothing)
        flat = [{**row, "open": 20.0, "high": 20.0, "low": 20.0, "close": 20.0} for row in rows]
        self.assertIsNone(module.momentum_parts(flat, *index, None)["momentum_channel_55"])
        self.assertIsNone(module.momentum_parts(rows, *index, None)["momentum_macd"])

    def rows(self) -> list[dict]:
        """Five banks, four steel makers and one company alone in its group; yields 1..5, 1..4 and 9 percent."""
        def row(symbol, industry, revenue):
            return {"symbol": symbol, "macd": .1, "market_cap_bil": 100.0, "revenue_ttm": revenue * 1e9,
                    "fundamental_metrics": {"industry": industry}, "shadow_features": {"up_ratio_252": .5}}
        return [*(row(f"B{n}", "Ngân hàng", n) for n in range(1, 6)),
                *(row(f"S{n}", "Thép và sản phẩm thép", n) for n in range(1, 5)), row("X", "Bất động sản", 9)]

    def test_values_of_a_run(self):
        rows = self.rows()
        strength = {row["symbol"]: number for number, row in enumerate(rows, 1)}
        # Three parts rank the symbols alike, the fourth the other way round; one symbol lacks a part.
        parts = lambda own, *_: dict(zip(module.MOMENTUM_PARTS, (own, own, None if own == 10 else own, -own)))  # noqa: E731
        with patch.object(module, "momentum_parts", parts):
            values = module.run_values(rows, strength, self.INDEX, lambda symbol: None if symbol == "X" else 5e9)
        self.assertTrue(all(tuple(own) == module.FIELDS for own in values.values()))
        self.assertEqual([values[f"B{n}"]["sales_yield"] for n in (1, 5)], [.01, .05])
        # Ranked among its own kind: the same yield is middling for a bank and high for a steel maker.
        self.assertEqual([values[f"B{n}"]["sales_yield_peer_rank"] for n in range(1, 6)], [-.8, -.4, 0.0, .4, .8])
        self.assertEqual([values[f"S{n}"]["sales_yield_peer_rank"] for n in range(1, 5)], [-.75, -.25, .25, .75])
        self.assertEqual((values["X"]["sales_yield"], values["X"]["sales_yield_peer_rank"]), (.09, None))
        self.assertEqual((values["B1"]["earnings_yield_5y"], values["X"]["earnings_yield_5y"]), (.05, None))
        momentum = [values[row["symbol"]]["momentum_short"] for row in rows]
        self.assertIsNone(momentum[-1])
        self.assertEqual(momentum[:-1], [round((2 * place + 1) / 9 - 1, 6) for place in range(9)])

    def test_symbols_level_on_average_share_their_rank(self):
        # B1 and B2 have the same four places in another order, the others fill the places that are left.
        rows, level = self.rows(), {"B1": (0, 1, 2, 3), "B2": (3, 2, 1, 0)}
        ranks = [[(2 * place + 1) / 10 - 1 for place in own] for own in level.values()]
        self.assertNotEqual(*(own[0] + own[1] + own[2] + own[3] for own in ranks))     # as Python 3.11 adds them
        others = [row["symbol"] for row in rows if row["symbol"] not in level]
        free = [[place for place in range(10) if place not in taken] for taken in zip(*level.values())]
        places = {**level, **{symbol: tuple(part[number] for part in free) for number, symbol in enumerate(others)}}
        with patch.object(module, "momentum_parts", lambda own, *_: dict(zip(module.MOMENTUM_PARTS, own))):
            values = module.run_values(rows, places, self.INDEX, lambda _: 5e9)
        # One symbol is below them, with the places 1, 0, 0, 1; they share the second and the third place.
        self.assertEqual({symbol: values[symbol]["momentum_short"] for symbol in level}, {"B1": -.6, "B2": -.6})
        self.assertEqual([values[symbol]["momentum_short"] for symbol in others], [-.9, -.3, -.1, .1, .3, .5, .7, .9])

    def test_no_market_value_or_statement_gives_no_yield(self):
        rows = self.rows()
        rows[0]["market_cap_bil"], rows[1]["market_cap_bil"], rows[2]["revenue_ttm"] = None, 0.0, None
        values = module.run_values(rows, {}, [], lambda _: -2e9)
        self.assertEqual([values[f"B{n}"]["sales_yield"] for n in (1, 2, 3)], [None] * 3)
        # Two banks left with a yield: too few to be ranked. A loss is a negative yield, not a gap.
        self.assertEqual([values[f"B{n}"]["sales_yield_peer_rank"] for n in range(1, 6)], [None] * 5)
        self.assertEqual([values[f"B{n}"]["earnings_yield_5y"] for n in (1, 2, 3)], [None, None, -.02])
        self.assertEqual({own["momentum_short"] for own in values.values()}, {None})

    def test_mean_yearly_profit_needs_the_last_five_financial_years(self):
        def report(year, profit, field="loinhuansauthuecuacongtyme"):
            return {"year": year, "quarter": 0, field: profit}
        years = [report(year, year - 2020) for year in range(2019, 2026)]
        self.assertEqual(features.mean_yearly_profit(years, "2026-12-25"), 3.0)                 # 2021 to 2025
        self.assertEqual(features.mean_yearly_profit([*years, report(2026, 106)], "2026-12-25"), 24.0)
        self.assertEqual(features.mean_yearly_profit([*years, report(2027, 106)], "2026-12-25"), 3.0)
        self.assertEqual(features.mean_yearly_profit([*years[:-1], report(2025, -20)], "2026-12-25"), -2.0)
        self.assertIsNone(features.mean_yearly_profit([row for row in years if row["year"] != 2023], "2026-12-25"))
        self.assertIsNone(features.mean_yearly_profit(years[-4:], "2026-12-25"))
        self.assertIsNone(features.mean_yearly_profit([], "2026-12-25"))
        # The share of the parent company's owners comes before the total.
        both = [{**row, "loinhuansauthue": 1000} for row in years]
        self.assertEqual(features.mean_yearly_profit(both, "2026-12-25"), 3.0)

    def test_an_error_leaves_the_values_empty_and_one_line_in_the_log(self):
        rows, log = self.rows(), io.StringIO()
        def broken(_):
            raise ValueError("a statement\nof two lines")
        with contextlib.redirect_stdout(log):
            module.add_values(rows, {}, self.INDEX, broken)
        for row in rows:
            self.assertEqual(row["shadow_features"], {"up_ratio_252": .5, **dict.fromkeys(module.FIELDS)})
        self.assertTrue(log.getvalue().startswith("::warning title="))
        self.assertEqual(log.getvalue().count("\n"), 1)
        self.assertIn("ValueError: a statement of two lines", log.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as quiet:
            module.add_values(rows, {}, self.INDEX, lambda _: 5e9)
        self.assertEqual((quiet.getvalue(), rows[0]["shadow_features"]["earnings_yield_5y"]), ("", .05))


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.config = pipeline_tests.config_with_trial()
        self.profile = self.config["profiles"][V5]

    def scored(self, version=V5, **changes):
        return pipeline.score_row(pipeline_tests.SsiV5Tests.sample(None, **changes), self.config, version)

    def test_no_profile_scores_a_watched_indicator(self):
        self.assertFalse({*module.FIELDS, *WATCHED_FIELDS} & {*v5.SHADOW_INPUTS, *v5.OWN_INPUTS, *(s.field for s in v5.SIGNALS)})
        extreme = dict.fromkeys([*module.FIELDS, "max_return_21"], 1.0)
        for version in (*PUBLISHED, V5):
            before, after = self.scored(version), self.scored(version, shadow_features=extreme)
            self.assertEqual({key for key in after["shadow_features"] if key not in before["shadow_features"]}, set(extreme))
            del before["shadow_features"], after["shadow_features"]
            self.assertEqual(before, after)

    def test_the_score_with_an_indicator_by_hand(self):
        places = {item.field: item for item in module.WATCHED}
        # VN-Index 3%, 7.5% and 10% below its high: ``rebound`` has 0, 10% and 20% of the score.
        for drawdown, rebound, share in ((-3.0, 0.0, .05), (-7.5, .1, .025), (-10.0, .2, 0.0)):
            row = self.scored(vnindex_drawdown_60d_pct=drawdown)
            self.assertEqual(v5.rebound_weight(row["indicator_evidence"], self.profile["market_fall"]), rebound)
            plain = module._score(row["factors"], rebound, self.profile)
            self.assertAlmostEqual(plain, row["score_trade"], delta=.02)
            with_it = lambda field, rank: module.score_with(places[field], rank, row, plain, rebound, self.profile)  # noqa: B023, E731
            # A group of its own: 5% of the points in a calm market, less as the market falls.
            self.assertAlmostEqual(with_it("momentum_short", .8), (1 - share) * plain + 120 * share * .8, delta=.011)
            # Two more points in a group of eight: (3.0 + 1.5 + 2 * 1.5 * 0.4) / 10 for value, which has 12%.
            change = 120 * .12 * (1 - rebound) * ((4.5 + 1.2) / 10 - 4.5 / 8)
            self.assertAlmostEqual(with_it("sales_yield_peer_rank", .4) - plain, change, delta=.02)
            self.assertEqual(with_it("sales_yield_peer_rank", .7), with_it("earnings_yield_5y", 1.0))   # full from two thirds

    def ledger(self, days, symbols=8, **changes):
        """v5 rows whose later return grows with the number of the symbol; every indicator points at it."""
        rows = []
        for day, drawdown in days.items():
            for number in range(symbols):
                rank = (2 * number + 1) / symbols - 1
                row = self.scored(symbol=f"S{number}", signal_date=day, ohlcv_as_of=day, vnindex_drawdown_60d_pct=drawdown,
                                  shadow_features={"momentum_short": rank, "sales_yield_peer_rank": rank,
                                                   "earnings_yield_5y": .01 * number, "max_return_21": -.01 * number})
                rows.append({**row, "ret_5d": float(number), "ret_10d": -float(number), **changes})
        return rows

    DAYS = {"2027-01-04": -2.0, "2027-01-05": -3.0, "2027-01-06": -4.0, "2027-01-07": -7.0, "2027-01-08": -8.0,
            "2027-01-11": -11.0, "2027-01-12": -12.0}

    def test_the_forward_record(self):
        report = module.measure(self.ledger(self.DAYS), V5, self.profile)
        self.assertEqual((report["production_effect"], report["review"]), (False, module.REVIEW))
        self.assertEqual([item["field"] for item in report["indicators"]], WATCHED_FIELDS)
        for item in report["indicators"]:
            self.assertEqual((item["first_signal_date"], item["sessions"]), ("2027-01-04", 7))
            by_horizon = {row["horizon"]: row for row in item["horizons"]}
            self.assertEqual((by_horizon[3]["ic"], by_horizon[3]["days"]), (None, 0))           # no return yet
            five, ten = by_horizon[5], by_horizon[10]
            self.assertEqual((five["ic"], five["calm_ic"], five["fallen_ic"]), (1.0, 1.0, 1.0))
            self.assertEqual((ten["ic"], ten["calm_ic"], ten["fallen_ic"]), (-1.0, -1.0, -1.0))
            self.assertEqual((five["days"], five["calm_days"], five["fallen_days"]), (7, 3, 4))
            # Every symbol has the same v5 score here, so there is nothing to compare, and no session counts yet.
            self.assertEqual((five["score_ic"], five["score_ic_with"], five["score_days"]), (None, None, 0))
            self.assertEqual(item["counted_days"], 0)

    def test_the_v5_score_with_and_without_the_indicator(self):
        rows = self.ledger(self.DAYS)
        for row in rows:                      # a v5 score that ranks the symbols the wrong way round, by a little
            row["factors"] = {**row["factors"], "orders": -.001 * int(row["symbol"][1:])}
        for item in module.measure(rows, V5, self.profile)["indicators"]:
            five = next(row for row in item["horizons"] if row["horizon"] == 5)
            # At 11% and 12% below the high the momentum group would have no weight: nothing to compare. An
            # indicator that counts in a calm market only is judged on the calm sessions.
            self.assertEqual((five["score_days"], item["counted_days"]), (5, 3) if item["field"] == "momentum_short" else (7, 7))
            self.assertEqual((five["score_ic"], five["score_ic_with"], five["score_ic_change"]), (-1.0, 1.0, 2.0))

    def test_only_the_last_v5_row_of_a_session_counts(self):
        rows = self.ledger(self.DAYS)
        noise = [{**row, "ret_5d": -row["ret_5d"], "snap_time": "10:25"} for row in rows]
        noise += [{**row, "ret_5d": -row["ret_5d"], "scoring_version": PUBLISHED[0]} for row in rows]
        # A session without the indicators, as those before ADR-066.
        noise += [{**row, "signal_date": "2026-12-25", "shadow_features": {}} for row in rows[:8]]
        self.assertEqual(module.measure([*noise, *rows, *noise], V5, self.profile), module.measure(rows, V5, self.profile))

    def test_rows_of_other_definitions_say_nothing_about_todays_score(self):
        rows = self.ledger(self.DAYS, shadow_forward_eligible=False)
        for number, row in enumerate(rows):
            row["factors"] = {**row["factors"], "orders": .01 * (number % 5)}
        for item in module.measure(rows, V5, self.profile)["indicators"]:
            five = next(row for row in item["horizons"] if row["horizon"] == 5)
            self.assertEqual((five["ic"], five["days"], five["score_days"], item["counted_days"]), (1.0, 7, 0, 0))

    def test_an_error_gives_no_report_and_one_line_in_the_log(self):
        rows, log = self.ledger(self.DAYS), io.StringIO()
        self.assertEqual(module.report(rows, V5, self.profile), module.measure(rows, V5, self.profile))
        with contextlib.redirect_stdout(log):
            self.assertIsNone(module.report([{**rows[0], "indicator_evidence": None}], V5, self.profile))
        self.assertTrue(log.getvalue().startswith("::warning title="))
        self.assertEqual(log.getvalue().count("\n"), 1)


if __name__ == "__main__":
    unittest.main()
