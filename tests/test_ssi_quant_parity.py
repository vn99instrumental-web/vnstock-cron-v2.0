"""Parity of SSI's own quant library with the frozen reference answers (ADR-035).

Reads ``foundation/quant/golden/vnstock_quant-1.3.0`` only: no network, no
reference package. Each known difference is listed with its cause and the
exact number of differing points allowed; any other difference fails.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import unittest
from datetime import date, datetime
from pathlib import Path

from scripts.ssi_quant import backtest, candles, cdl, fa, features, micro, portfolio, prices, risk, ta

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "foundation" / "quant" / "golden" / "vnstock_quant-1.3.0"
REL_TOL = 1e-9
ABS_TOL = 1e-9
# fa_closes.json.gz is built by SSI from the raw release named in it (not by
# the capture), so its content hash is pinned here.
FA_CLOSES_SHA256 = "7e7feac2b849b2926848476c6501a101743d6a7e3e0c8929f7736818ea70b155"

# (group, symbol, item) -> differing points allowed, with the reason.
KNOWN_DIFFERENCES = {
    # Two bandwidths tie exactly in SSI's arithmetic; the reference's float
    # noise breaks the tie the other way on one bar.
    ("ta", "VNM", "bbwp/default/BBWP_13_252"): 1,
    ("ta", "BVH", "bbwp/default/BBWP_13_252"): 1,
    # MWG 2026-03-11 closed +6.790%: SSI counts it as a limit session, the
    # reference does not; it stays in the 252-session window for 198 bars.
    ("features", "MWG", "history_card/limit_hit_ratio_252"): 198,
    ("features", "MWG", "history_default_windows/limit_hit_ratio_252"): 198,
    # SSI 2026-09-21: close equals SMA20 exactly in SSI's sum; the reference's
    # running sum lands 1 ulp above, so it sees a cross below there (and the
    # next bar's signal moves with it): 2 bars in 5 tables (short_sma: 2 sides).
    ("backtest", "SSI", "eval_rule_dsl"): 12,
    # Captured but not built yet (ADR-042): the stop-loss, take-profit and
    # max-holding sweep tasks; rebalance and rotational portfolio runs.
    ("backtest", "*", "sweep"): 3,
    ("backtest", "PORTFOLIO", "run_portfolio"): 3,
}

# Feature profile cells (symbol, feature, window, column) known to differ.
PROFILE_DIFFERENCES = [
    # The +6.790% session above (value and its percentile).
    ("MWG", "limit_hit_ratio", 252.0, "value"),
    ("MWG", "limit_hit_ratio", 252.0, "percentile"),
    # Sessions 754 and 755 hold the same 21 returns, so their volatilities are
    # equal and SSI ranks them as a tie; the reference's running variance
    # separates them in the last digit.
    ("VHM", "volatility", 21.0, "percentile"),
]


# Statement lines the reference could not read from SSI's statements: its own
# codes for them differ and the capture fed no alias, so it saw zero. The FA
# parity test removes them from SSI's input to check the arithmetic; SSI's
# own results keep them (fa.md, "Known differences").
REFERENCE_UNREAD_LINES = frozenset({
    "BS_HELD_TO_MATURITY_SHORT_TERM",  # term deposits
    "BS_INVESTMENTS_IN_ASSOCIATES",  # operating EV
    "BS_DEPOSITS_AT_STATE_BANK",  # bank earning assets
    "BS_DEPOSITS_AND_LOANS_TO_OTHER_CREDIT_INSTITUTIONS",
    "BS_GOVERNMENT_AND_STATE_BANK_DEBTS",  # bank interest-bearing liabilities
    "BS_DEPOSITS_AND_BORROWINGS_FROM_OTHER_CREDIT_INSTITUTIONS",
})
# The reference read no income-tax line either, so its tax rate is always 0;
# SSI uses profit before tax − profit after tax.
FA_TAX_RATIOS = frozenset({"RT_PRT_EFFECTIVE_TAX", "RT_CF_FCFF"})
# Year frequency: the reference counts a missing opening receivable or payable
# as 0 and still reports a value; SSI reports MISSING_INPUT.
FA_OPENING_BALANCE_RATIOS = frozenset({"RT_EFF_DSO", "RT_EFF_DPO", "RT_EFF_RECEIVABLE_TURNOVER", "RT_EFF_PAYABLE_TURNOVER"})
NO_STATEMENT_DATA = {fa.MISSING_INPUT, fa.INSUFFICIENT_HISTORY}
# (points compared, tax points skipped, opening-balance points skipped)
FA_COUNTS = (222_466, 3_108, 560)


def load(name: str):
    with gzip.open(GOLDEN / f"{name}.json.gz", "rt", encoding="utf-8") as handle:
        return json.load(handle)


def same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return str(a)[:10] == str(b)[:10]
    if isinstance(a, float) and math.isnan(a):
        return isinstance(b, float) and math.isnan(b)
    return abs(a - b) <= max(ABS_TOL, REL_TOL * max(abs(a), abs(b)))


def differing(mine, expected) -> int:
    if mine is None or len(mine) != len(expected):
        return max(len(expected), 1)
    return sum(not same(a, b) for a, b in zip(mine, expected))


def expected_columns(output: dict) -> dict:
    """Golden output -> {column: values}; a tuple's later frames get ``_FWD``."""
    if output["type"] == "series":
        return {output["name"]: output["values"]}
    if output["type"] == "frame":
        out = dict(output["values"])
        if output.get("index") is not None:
            out["index"] = output["index"]
        return out
    if output["type"] == "tuple":
        out = {}
        for position, item in enumerate(output["items"]):
            for column, values in item["values"].items():
                out[column if position == 0 else f"{column}_FWD"] = values
            if position and item.get("index"):
                out["FWD_DATES"] = [str(x)[:10] for x in item["index"]]
        return out
    raise AssertionError(f"unknown output type {output['type']}")


class GoldenParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.inputs = load("inputs")
        bench = dict(zip(cls.inputs["benchmark"]["dates"], cls.inputs["benchmark"]["close"]))
        cls.benchmarks = {symbol: [bench.get(day) for day in bars["time"]] for symbol, bars in cls.inputs["bars"].items()}

    def check(self, group: str, symbol: str, item: str, mine, expected) -> None:
        allowed = KNOWN_DIFFERENCES.get((group, symbol, item), 0)
        found = differing(mine, expected)
        self.assertEqual(found, allowed, f"{group} {symbol} {item}: {found} points differ, {allowed} allowed")

    def test_golden_files_unchanged(self) -> None:
        """The frozen answers are what the capture wrote: sha256 of each file's JSON."""
        manifest = json.loads((GOLDEN / "manifest.json").read_text(encoding="utf-8"))
        expected = {item["file"]: item["sha256"] for item in manifest["files"].values()}
        expected["fa_closes.json.gz"] = FA_CLOSES_SHA256
        on_disk = sorted(path.name for path in GOLDEN.glob("*.json.gz"))
        self.assertEqual(on_disk, sorted(expected))
        for name, digest in expected.items():
            with gzip.open(GOLDEN / name, "rb") as handle:
                self.assertEqual(hashlib.sha256(handle.read()).hexdigest(), digest, name)

    def test_technical_indicators(self) -> None:
        golden = load("ta")
        checked = 0
        for symbol, per in golden.items():
            bars = self.inputs["bars"][symbol]
            for name, entry in per.items():
                for label, variant in entry["variants"].items():
                    got = ta.compute(name, bars, benchmark=self.benchmarks[symbol], dates=bars["time"], **variant["params"])
                    for column, values in expected_columns(variant["output"]).items():
                        self.check("ta", symbol, f"{name}/{label}/{column}", got.get(column), values)
                        checked += 1
        self.assertGreater(checked, 1800)  # 9 symbols x 125 parameter sets, every output column

    def test_candle_shapes(self) -> None:
        golden = load("candles")
        for symbol, per in golden.items():
            for name, function in candles.FUNCTIONS.items():
                got = function(self.inputs["bars"][symbol])
                for column, values in expected_columns(per[name]).items():
                    self.check("candles", symbol, f"{name}/{column}", got[column], values)

    def test_candlestick_patterns(self) -> None:
        """All 61 CDL patterns, every bar of the nine symbols (the raw scan)."""
        golden = load("candles")
        hits = 0
        for symbol, per in golden.items():
            expected = per["scan_raw"]
            self.assertEqual(sorted(expected["columns"]), list(cdl.CODES))
            mine = cdl.scan(self.inputs["bars"][symbol])
            for code in cdl.CODES:
                self.assertEqual(mine[code], [float(x) for x in expected["values"][code]], f"{symbol}/{code}")
                hits += sum(1 for x in mine[code] if x)
        self.assertEqual(hits, 14318)

    def test_features(self) -> None:
        golden = load("features")
        for symbol, per in golden.items():
            bars = self.inputs["bars"][symbol]
            for key in ("history_card", "history_default_windows"):
                output = per[key]
                wanted: dict = {}
                for column in output["columns"]:
                    name, window = features.parse_column(column)
                    if name not in features.UNMATCHED:
                        wanted.setdefault(name, []).append(window)
                got = features.history(bars, self.benchmarks[symbol], features=wanted)
                for column, values in got.items():
                    self.check("features", symbol, f"{key}/{column}", values, output["values"][column])

    def test_feature_profile(self) -> None:
        golden = load("features")
        differing = []
        cells = 0
        for symbol, per in golden.items():
            bars = self.inputs["bars"][symbol]
            expected = per["profile"]["values"]
            for i, row in enumerate(features.profile(bars, self.benchmarks[symbol])):
                if row["feature"] in features.UNMATCHED:
                    continue
                for column in per["profile"]["columns"]:
                    cells += 1
                    if not same(row[column], expected[column][i]):
                        differing.append((symbol, row["feature"], row["window"], column))
        # 36 features x 9 symbols, profile columns per row; hurst_rs included since it matched.
        self.assertEqual(cells, 3096)
        self.assertEqual(sorted(differing), sorted(PROFILE_DIFFERENCES))

    def test_microstructure(self) -> None:
        """Every cell of the eight micro answers on the frozen synthetic tape."""
        golden = load("micro")
        tape = golden["inputs"]["ticks"]["values"]
        ticks = [{column: tape[column][i] for column in tape} for i in range(len(tape["price"]))]
        unsigned = [{key: value for key, value in tick.items() if key != "match_type"} for tick in ticks]
        answers = golden["answers"]

        def as_text(value):
            return value.isoformat() if hasattr(value, "isoformat") else value

        def series(name, mine):
            expected = answers[name]["values"]
            self.assertEqual(differing(mine, expected), 0, name)

        def frame(name, rows, key="time"):
            expected = answers[name]
            self.assertEqual(len(rows), len(expected["index"]), name)
            self.assertEqual([micro._time(as_text(row[key])) for row in rows], [micro._time(item) for item in expected["index"]], name)
            for column in expected["columns"]:
                mine = [row[column] for row in rows]
                if column == "end_time":
                    self.assertEqual([micro._time(as_text(x)) for x in mine], [micro._time(x) for x in expected["values"][column]], name)
                elif column in ("complete", "oversize"):
                    self.assertEqual(mine, expected["values"][column], f"{name}/{column}")
                else:
                    self.assertEqual(differing(mine, expected["values"][column]), 0, f"{name}/{column}")

        series("classify_auto", micro.classify(ticks))
        series("classify_tick_rule", micro.classify(unsigned, "tick_rule"))
        five = micro.bars(ticks, "time", "5min")
        frame("bars_time_5min", five)
        by_volume = micro.bars(ticks, "volume", 50_000)
        frame("bars_volume_50000", by_volume)
        frame("bars_tick_100", micro.bars(ticks, "tick", 100))
        series("cvd_day", micro.cvd(ticks))
        series("vpin_10", micro.vpin(by_volume, 10))
        days = micro.realized([(row["time"], row["close"]) for row in five])
        for row in days:
            row["day"] = datetime.combine(row["date"], datetime.min.time())
        frame("realized_day", days, key="day")

    def test_limit_events_and_deflated_sharpe(self) -> None:
        golden = load("backtest")
        events = 0
        for symbol, bars in self.inputs["bars"].items():
            per = golden[symbol]
            for profile in backtest.PROFILES:
                expected = per["limit_events"][profile]["value"]
                mine = backtest.limit_events(bars, profile)
                events += len(expected)
                self.assertEqual([(e["bar_index"], e["date"], e["kind"]) for e in mine],
                                 [(int(e["bar_index"]), e["date"], e["kind"]) for e in expected], f"{symbol}/{profile}")
                for a, b in zip(mine, expected):
                    for key in ("limit_price", "reference_price", "volume"):
                        self.assertTrue(same(a[key], b[key]), f"{symbol}/{profile}/{a['date']}/{key}")
            close = bars["close"]
            returns = [close[i] / close[i - 1] - 1 for i in range(1, len(close))]
            for label, answer in per["deflated_sharpe_ratio"].items():
                trials, std = label.split("/")
                mine = backtest.deflated_sharpe_ratio(returns, num_trials=int(trials.split("=")[1]), trial_sharpe_std=float(std.split("=")[1]))
                self.assertTrue(same(mine, answer["value"]), f"{symbol}/{label}")
        self.assertEqual(events, 139)

    def test_portfolio_and_valuation(self) -> None:
        """All 47 portfolio and valuation answers, built from the frozen closes as captured."""
        golden = load("portfolio")
        answers = golden["answers"]
        symbols = golden["inputs"]["symbols"]
        bars = self.inputs["bars"]
        by_day = {symbol: {t[:10]: c for t, c in zip(bars[symbol]["time"], bars[symbol]["close"])} for symbol in symbols}
        days = sorted(set.intersection(*(set(d for d, c in by_day[s].items() if c is not None) for s in symbols)))
        returns = [[by_day[s][days[i]] / by_day[s][days[i - 1]] - 1 for i in range(1, len(days))][-252:] for s in symbols]
        dates = days[1:][-252:]
        self.assertEqual((dates[0], dates[-1]), (golden["inputs"]["first_date"], golden["inputs"]["last_date"]))
        k, n = len(symbols), len(dates)
        weights = [1.0 / k] * k
        bench = [2.0 / k if i % 2 == 0 else 0.0 for i in range(k)]
        bench = [x / sum(bench) for x in bench]
        cov = portfolio.covariance(returns, "sample")
        mu = [portfolio.mean(r) * 252 for r in returns]
        last = [by_day[s][days[-1]] for s in symbols]
        market = [portfolio.mean([r[t] for r in returns]) for t in range(n)]
        nav, level = [], 10_000.0
        for t in range(n):
            level *= 1 + market[t]
            nav.append((dates[t], level))
        checked = []

        def values(name, mine):
            expected = answers[name]
            expected = expected["values"] if "values" in expected else [expected["value"]]
            mine = mine if isinstance(mine, list) else [mine]
            self.assertEqual(differing(mine, expected), 0, name)
            checked.append(name)

        def matrix(name, mine, expected=None):
            expected = expected or answers[name]
            self.assertEqual(differing([x for row in mine for x in row], [expected["values"][c][i] for i in range(k) for c in symbols]), 0, name)
            checked.append(name)

        def frame(name, rows):
            expected = answers[name]
            for column in expected["columns"]:
                self.assertEqual(differing([row[column] for row in rows], expected["values"][column]), 0, f"{name}/{column}")
            checked.append(name)

        matrix("covariance_sample", cov)
        matrix("covariance_ledoit_wolf", portfolio.covariance(returns, "ledoit_wolf"))
        matrix("covariance_ewma", portfolio.covariance(returns, "ewma", lam=0.94))
        matrix("crisis_covariance", portfolio.crisis_covariance(cov, portfolio.correlation_matrix([r[-60:] for r in returns])))
        values("min_variance", portfolio.min_variance(cov))
        values("max_sharpe", portfolio.max_sharpe(mu, cov, rf=0.03))
        values("efficient_return", portfolio.efficient_return(mu, cov, portfolio.mean(mu)))
        values("efficient_risk", portfolio.efficient_risk(mu, cov, 0.25))
        frame("frontier", portfolio.frontier(mu, cov, points=10))
        values("risk_parity", portfolio.risk_parity(cov))
        frame("risk_contribution", portfolio.risk_contribution(weights, cov))
        frame("parametric_var", portfolio.parametric_var(weights, cov, level=0.95))
        values("ex_ante_tracking_error", portfolio.ex_ante_tracking_error(weights, bench, cov))
        values("concentration", list(portfolio.concentration(weights).values()))
        values("diversification_ratio_cfa", portfolio.diversification_ratio_cfa(returns))
        bl = portfolio.black_litterman(cov, [[1.0] + [0.0] * (k - 1)], [0.10], weights, delta=2.5)
        expected_bl = answers["black_litterman"]["value"]
        for key in ("prior", "posterior", "unconstrained_weights"):
            self.assertEqual(differing(bl[key], expected_bl[key]["values"]), 0, f"black_litterman/{key}")
        self.assertTrue(same(bl["omega"][0], expected_bl["omega"]["value"]))
        matrix("black_litterman", bl["posterior_cov"], expected_bl["posterior_cov"])
        frame("capital_allocation", portfolio.capital_allocation(0.04, 0.12, 0.20, [0.0, 0.5, 1.0, 1.5], borrow_rate=0.08))
        for rebalance, name in ((None, "portfolio_returns_none"), ("M", "portfolio_returns_monthly")):
            rows = portfolio.portfolio_returns(returns, weights, dates, rebalance=rebalance)
            frame(name, rows)
            self.assertEqual([row["rebalanced"] for row in rows], answers[name]["values"]["rebalanced"], name)
        contribution = portfolio.contribution([weights] * n, returns)
        self.assertEqual(differing([row[i] for i in range(k) for row in contribution], [x for s in symbols for x in answers["contribution"]["values"][s]]), 0)
        checked.append("contribution")
        values("taa_contribution", portfolio.taa_contribution(weights, bench, [r[-1] for r in returns]))
        values("scenario_replay", portfolio.scenario_replay(weights, [r[-20:] for r in returns]))
        values("stress", portfolio.stress(weights, [-0.1] * k))
        values("risk_decomposition", list(portfolio.risk_decomposition(returns[0], market).values()))
        frame("lot_round", portfolio.lot_round(weights, last, 1e9, price_unit="thousand"))
        values("liquidity_days", portfolio.liquidity_days(weights, 1e10, [x * 1000 for x in last], [1e6] * k, participation=0.2))
        for kind in ("geometric", "arithmetic", "harmonic"):
            values(f"mean_return_{kind}", portfolio.mean_return(returns[0], kind))
        values("annualize", portfolio.annualize(0.05, days=90))
        values("hpr", list(portfolio.hpr(25.0, 28.5, income=1.2).values()))
        values("irr", list(portfolio.irr([-100.0, 10.0, 10.0, 110.0], per_year=1).values()))
        values("mwr", portfolio.mwr([("2024-01-02", -1e6), ("2024-12-31", 5e4), ("2025-12-31", 6e4), ("2026-12-21", 1.25e6)]))
        values("twr", list(portfolio.twr(nav[::21]).values()))
        frame("nav_return", portfolio.nav_return(nav[::21]))
        report = portfolio.fund_report(nav)
        frame("fund_report", [report["m12"], report["since_inception"]])
        values("net_return_chain", list(portfolio.net_return_chain(0.12, expense=0.015, debt_ratio=0.2, borrow_rate=0.09, tax=0.001, inflation=0.035).values()))
        values("val_ddm_gordon", list(portfolio.ddm(0.12, terminal_g=0.05, d0=1500.0).values()))
        values("val_ddm_stages", list(portfolio.ddm(0.12, terminal_g=0.04, d0=1500.0, stages=[(0.15, 3), (0.08, 2)]).values()))
        values("val_fcff", list(portfolio.fcff(0.11, [100.0, 110.0, 121.0, 130.0, 138.0], 0.04, debt=200.0, cash=50.0, shares=10.0).values()))
        values("val_residual_income", list(portfolio.residual_income(0.12, 20000.0, [0.18, 0.17, 0.16, 0.15], 0.3, persistence=0.6).values()))
        values("val_sum_of_parts", list(portfolio.sum_of_parts([(1000.0, 0.65), (500.0, 1.0), (300.0, 0.35)], net_debt=150.0, holding_cost=20.0, discount=0.1, shares=100.0).values()))
        values("val_implied_return", portfolio.implied_return(30000.0, 0.06, d0=1500.0))
        values("val_implied_growth", portfolio.implied_growth(30000.0, 0.12, d0=1500.0))
        values("val_justified_pe_forward", portfolio.justified_pe(0.4, 0.12, 0.06, kind="forward"))
        values("val_justified_pe_trailing", portfolio.justified_pe(0.4, 0.12, 0.06, kind="trailing"))
        self.assertTrue(same(portfolio.pe_implied(12.0, 0.4, g=0.06)["r"], answers["val_pe_implied"]["value"]["r"]))
        checked.append("val_pe_implied")
        self.assertEqual(sorted(checked), sorted(answers))

    def test_backtest_engine(self) -> None:
        """12 frozen runs (3 symbols x 4 configs): every trade and equity cell, the daily
        returns and every summary/forensics value except the documented UNMATCHED ones."""
        golden = load("backtest")
        configs = {"default": {}, "fee_0_15pct": {"fee": 0.0015}, "frictionless": {"execution": "frictionless"}, "init_cash_1e9": {"init_cash": 1e9}}

        def unwrap(x):
            if isinstance(x, dict) and x.get("type") in ("tree", "scalar") and "value" in x:
                return unwrap(x["value"])
            if isinstance(x, dict) and "type" not in x:
                return {k: unwrap(v) for k, v in x.items()}
            if isinstance(x, list):
                return [unwrap(v) for v in x]
            return x

        def compare(mine, expected, path):
            if isinstance(expected, dict):
                self.assertEqual(sorted(set(mine) - {"_path"}), sorted(expected), path)
                for key in expected:
                    if key not in backtest.UNMATCHED:
                        compare(mine[key], expected[key], f"{path}/{key}")
            elif isinstance(expected, list):
                self.assertEqual(len(mine), len(expected), path)
                for i, (x, y) in enumerate(zip(mine, expected)):
                    compare(x, y, f"{path}[{i}]")
            elif isinstance(expected, bool) or isinstance(mine, bool):
                self.assertEqual(bool(mine), bool(expected), path)
            elif isinstance(expected, (int, float)) and isinstance(mine, (int, float)):
                # Leftover cash after an all-in buy is a difference of two ~1e8 numbers, so
                # float cancellation reaches ~1e-8 dong: allow 1e-6 dong absolute.
                self.assertTrue(abs(mine - expected) <= max(1e-6, REL_TOL * max(abs(mine), abs(expected))), f"{path}: {mine!r} vs {expected!r}")
            else:
                self.assertTrue(same(mine, expected), f"{path}: {mine!r} vs {expected!r}")

        for symbol in ("VNM", "HPG", "SSI"):
            signals = golden[symbol]["signals"]
            for config, kwargs in configs.items():
                expected = golden[symbol]["run"][config]
                result = backtest.run(self.inputs["bars"][symbol], signals["entries"], signals["exits"], symbol=symbol, **kwargs)
                label = f"{symbol}/{config}"
                for table in ("trades", "equity"):
                    frame = expected[table]
                    rows = result[table]
                    self.assertEqual(len(rows), len(next(iter(frame["values"].values()))), f"{label}/{table}")
                    for column in frame["columns"]:
                        compare([row[column] for row in rows], frame["values"][column], f"{label}/{table}/{column}")
                compare(result["daily_returns"], expected["daily_returns"], f"{label}/daily_returns")
                summary = unwrap(expected["summary"])
                self.assertEqual(len(result["summary"]["warnings"]), len(summary.pop("warnings")), label)
                compare({k: v for k, v in result["summary"].items() if k != "warnings"}, summary, f"{label}/summary")
            compare(backtest.analyze_trades(backtest.run(self.inputs["bars"][symbol], signals["entries"], signals["exits"], symbol=symbol)),
                    unwrap(golden[symbol]["analyze_trades"]), f"{symbol}/analyze_trades")

    def test_risk_measures(self) -> None:
        golden = load("risk")
        for symbol, per in golden.items():
            bars = self.inputs["bars"][symbol]
            closes, bench, value = bars["close"], self.benchmarks[symbol], bars["value"]
            for horizon, answers in per.items():
                if horizon == "full":
                    c, m, v = closes, bench, value[1:]
                else:
                    c, m, v = closes[-253:], bench[-253:], value[-252:]
                r, rm = risk.returns(c), risk.returns(m)
                self.assertEqual(len(r), answers["n"])
                mine = risk.summary(r, rm)
                mine.update({
                    "sharpe_ratio_rf_0.03": risk.sharpe_ratio(r, rf=0.03),
                    "var_99": risk.var(r, 0.99),
                    "cvar_99": risk.cvar(r, 0.99),
                    "amihud": risk.amihud(r, v),
                })
                for name, answer in answers.items():
                    if isinstance(answer, dict) and answer.get("type") == "scalar":
                        self.check("risk", symbol, f"{horizon}/{name}", [mine[name]], [answer["value"]])
                self.check("risk", symbol, f"{horizon}/drawdowns", risk.drawdowns(r), answers["drawdowns"]["values"])

    def test_price_adjustment(self) -> None:
        golden = load("prices")
        frame_rows = lambda frame: [dict(zip(frame["columns"], (frame["values"][c][i] for c in frame["columns"]))) for i in range(len(frame["index"]))]
        sessions, events = frame_rows(golden["inputs"]["sessions"]), frame_rows(golden["inputs"]["events"])
        cells = 0
        for key, frame in golden["answers"].items():
            kind, mode, basis = key.split("_")
            mine = getattr(prices, kind)(sessions, events, mode=mode, basis=basis)
            expected = frame_rows(frame)
            self.assertEqual(len(mine), len(expected), key)
            for i, (row, want) in enumerate(zip(mine, expected)):
                for column in frame["columns"]:
                    self.assertTrue(same(row.get(column), want[column]), f"prices {key} row {i} {column}: {row.get(column)} vs {want[column]}")
                    cells += 1
        self.assertEqual(cells, 1184)

    def test_price_rules_beyond_golden(self) -> None:
        """SSI's own rules where the golden case has no example."""
        sessions = [
            {"trading_date": "2025-01-02", "reference_price": 20000.0, "close": 20000.0},
            {"trading_date": "2025-01-03", "reference_price": 20000.0, "close": 21000.0},
            # Rights 1:1 at 10,000 and 1,000 cash on one day: (21000 - 1000 + 10000) / 2 = 15000.
            {"trading_date": "2025-01-06", "reference_price": 15000.0, "close": 15200.0},
            # Bonus 50% announced, but the exchange set 13,000: the two factors disagree.
            {"trading_date": "2025-01-08", "reference_price": 13000.0, "close": 13100.0},
        ]
        events = [
            {"event_code": "ISS", "issue_type": "rights", "exright_date": "2025-01-06", "exercise_ratio": 1.0, "value_per_share": 10000.0},
            {"event_code": "DIV", "issue_type": None, "exright_date": "2025-01-06", "exercise_ratio": None, "value_per_share": 1000.0},
            # Ex-right on a non-trading day moves to the next session.
            {"event_code": "ISS", "issue_type": "bonus_share", "exright_date": "2025-01-07", "exercise_ratio": 0.5, "value_per_share": None},
        ]
        full = prices.factors(sessions, events, mode="full", basis="event")
        self.assertEqual([row["date"] for row in full], ["2025-01-06", "2025-01-08"])
        self.assertEqual(full[0]["kinds"], "cash+rights")
        self.assertAlmostEqual(full[0]["factor"], 15000.0 / 21000.0)
        self.assertEqual(full[0]["status"], "confirmed")
        self.assertAlmostEqual(full[1]["factor"], 1 / 1.5)
        self.assertEqual(full[1]["status"], "conflict")
        self.assertAlmostEqual(prices.factors(sessions, events, mode="full", basis="exchange")[1]["factor"], 13000.0 / 15200.0)
        # Split mode adds the cash back: (21000 + 10000) / (21000 * 2).
        self.assertAlmostEqual(prices.factors(sessions, events, mode="split", basis="event")[0]["factor"], 31000.0 / 42000.0)
        adjusted = prices.adjust(sessions, events, mode="full", basis="event")
        self.assertAlmostEqual(adjusted[0]["close"], 20000.0 * (15000.0 / 21000.0) / 1.5)
        self.assertEqual(adjusted[3]["close"], 13100.0)
        # A rights issue without a subscription price falls back to the exchange.
        no_price = [dict(events[0], value_per_share=None)]
        row = prices.factors(sessions, no_price, mode="full", basis="event")[0]
        self.assertEqual(row["status"], "exchange_only")
        self.assertAlmostEqual(row["factor"], 15000.0 / 21000.0)

    def test_financial_ratios(self) -> None:
        golden, closes = load("fa"), load("fa_closes")["closes"]
        data = self.inputs["fa"]
        checked = taxed = opening = 0
        for symbol, per in golden.items():
            if symbol.startswith("_"):
                continue
            statements = data["statements"][symbol]
            series = closes[symbol]
            books = {}
            for variant in ("quarterly", "quarterly_and_annual"):
                kinds = ("balance", "income", "cash")
                rows = lambda names: [r for kind in names for r in statements.get(kind, []) if r["id"] not in REFERENCE_UNREAD_LINES]
                books[variant] = fa.Book.from_rows(
                    data["com_types"][symbol],
                    quarterly=rows(kinds),
                    annual=rows(tuple(f"{k}_annual" for k in kinds)) if variant == "quarterly_and_annual" else (),
                    closes=list(zip(series["time"], series["close"])), price_unit=1000.0, shares=data["shares"].get(symbol),
                )
            since = self._shares_since(books["quarterly_and_annual"], per)
            for key, output in per.items():
                variant, frequency, profile = key.split("/")
                book = books[variant]
                book.shares_since = since
                values = output.get("values") or {}
                for ratio_id, period, expected, reason in zip(values.get("id", []), values.get("period", []), values.get("value", []), values.get("reason", [])):
                    label = str(period)[:7] if frequency == "quarter" else str(period)[:4]
                    mine, why = fa.evaluate(book, ratio_id, label, frequency=frequency, profile=profile)
                    where = f"fa {symbol} {key} {label} {ratio_id}: {mine} ({why}) vs {expected} ({reason})"
                    if ratio_id in FA_TAX_RATIOS and expected is not None and mine is not None:
                        taxed += 1
                        continue
                    if ratio_id in FA_OPENING_BALANCE_RATIOS and frequency == "year" and expected is not None and why in NO_STATEMENT_DATA:
                        opening += 1
                        continue
                    if expected is None:
                        expected_reason = str(reason).split(":")[0]
                        self.assertIsNone(mine, where)
                        if expected_reason in NO_STATEMENT_DATA:
                            self.assertIn(why, NO_STATEMENT_DATA, where)
                        else:
                            self.assertEqual(why, expected_reason, where)
                    else:
                        self.assertTrue(same(mine, expected), where)
                    checked += 1
        # Exact counts: a change in coverage must be a deliberate edit here.
        self.assertEqual((checked, taxed, opening), FA_COUNTS)

    @staticmethod
    def _shares_since(book, per):
        """First valuation day at which the reference reported a market value.

        The reference applies the share count only from some day per symbol
        (its own rule, not derivable from these inputs); before it, market
        ratios are MISSING_MARKET. Read off its answers so that the parity
        test covers the same points.
        """
        first = None
        for key, output in per.items():
            _variant, frequency, profile = key.split("/")
            values = output.get("values") or {}
            for ratio_id, period, value in zip(values.get("id", []), values.get("period", []), values.get("value", [])):
                if ratio_id == "RT_VALUE_MARKET_CAP" and value is not None:
                    label = str(period)[:7] if frequency == "quarter" else str(period)[:4]
                    day = fa.valuation_date(book, label, frequency=frequency, profile=profile)
                    first = day if first is None or day < first else first
        return first or date.max

    def test_known_differences_still_exist(self) -> None:
        """A listed difference that disappears must be removed from the list."""
        for (group, _symbol, _item), allowed in KNOWN_DIFFERENCES.items():
            self.assertIn(group, {"ta", "features", "backtest"})
            self.assertGreater(allowed, 0)


# ---------------------------------------------------------------- strategy golden (ADR-042)

# The capture's own SMA(10)/SMA(50) helper saw a cross on HPG bar 722
# (2026-11-04, the two averages equal to the last digit here): that one signal
# is set as the capture had it, so the engine, not the tie, is compared.
CAPTURE_TIES = {("HPG", 10, 50): (722, 723)}
SSI_SMA_TIE_BARS = {690, 691}


def unwrap(x):
    if isinstance(x, dict) and x.get("type") in ("tree", "scalar") and "value" in x:
        return unwrap(x["value"])
    if isinstance(x, dict) and "type" not in x:
        return {k: unwrap(v) for k, v in x.items()}
    if isinstance(x, list):
        return [unwrap(v) for v in x]
    return x


def tree_diff(mine, expected, path: str = "", out: list | None = None) -> list:
    """Paths where ``mine`` differs from a golden tree; a frame compares to a list of rows."""
    out = [] if out is None else out
    if isinstance(expected, dict) and expected.get("type") == "frame":
        rows = mine or []
        if len(rows) != len(expected["index"]):
            out.append((path, "rows", len(rows), len(expected["index"])))
            return out
        for column in expected["columns"]:
            for i, value in enumerate(expected["values"][column]):
                if not same(rows[i].get(column), value):
                    out.append((f"{path}/{column}[{i}]", rows[i].get(column), value))
        return out
    if isinstance(expected, dict):
        if not isinstance(mine, dict):
            out.append((path, "type", type(mine).__name__))
            return out
        if set(mine) - {"_path"} != set(expected):
            out.append((path, "keys", sorted(set(mine) ^ set(expected))))
        for key in expected:
            if key not in backtest.UNMATCHED and key != "warnings":
                tree_diff(mine.get(key), expected[key], f"{path}/{key}", out)
        return out
    if isinstance(expected, list):
        if not isinstance(mine, list) or len(mine) != len(expected):
            out.append((path, "len", len(mine) if isinstance(mine, list) else mine, len(expected)))
            return out
        for i, (a, b) in enumerate(zip(mine, expected)):
            tree_diff(a, b, f"{path}[{i}]", out)
        return out
    if isinstance(expected, bool) or isinstance(mine, bool):
        if bool(mine) != bool(expected):
            out.append((path, mine, expected))
    elif isinstance(expected, (int, float)) and isinstance(mine, (int, float)):
        # Leftover cash after an all-in buy: allow 1e-6 dong (see test_backtest_engine).
        if not abs(mine - expected) <= max(1e-6, REL_TOL * max(abs(mine), abs(expected))):
            out.append((path, mine, expected))
    elif not same(mine, expected):
        out.append((path, mine, expected))
    return out


def run_diff(result: dict, expected: dict) -> list:
    """A run result against a golden run: every trade and equity cell, daily returns, summary."""
    out = tree_diff(result["summary"], unwrap(expected["summary"]), "/summary")
    out += tree_diff(result["daily_returns"], expected["daily_returns"], "/daily_returns")
    for table in ("trades", "equity"):
        frame = expected[table]
        rows = result[table]
        if len(rows) != len(frame["index"]):
            out.append((table, "rows", len(rows), len(frame["index"])))
            continue
        for column in frame["columns"]:
            out += tree_diff([row.get(column) for row in rows], frame["values"][column], f"/{table}/{column}")
    return out


def sma_cross(close: list, fast: int, slow: int, symbol: str | None = None) -> tuple[list, list]:
    """The capture's own stdlib cross signals (scripts/capture_vnstock_quant_golden.py)."""
    def sma(n: int) -> list:
        return [None if i + 1 < n else sum(close[i + 1 - n:i + 1]) / n for i in range(len(close))]
    f, sl = sma(fast), sma(slow)
    entries, exits = [False] * len(close), [False] * len(close)
    for i in range(1, len(close)):
        if None in (f[i], sl[i], f[i - 1], sl[i - 1]):
            continue
        entries[i] = f[i - 1] <= sl[i - 1] and f[i] > sl[i]
        exits[i] = f[i - 1] >= sl[i - 1] and f[i] < sl[i]
    tie = CAPTURE_TIES.get((symbol, fast, slow))
    if tie:
        entries[tie[0]], entries[tie[1]] = True, False
    return entries, exits


class StrategyParity(unittest.TestCase):
    """strategy.json.gz and strategy_runs.json.gz: rule tables, sweeps, walk-forward,
    portfolio runs and fund investors (ADR-042)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.bars = load("inputs")["bars"]
        cls.golden = load("strategy")
        cls.runs = load("strategy_runs")
        cls.tables = cls.golden["rule_tables"]

    def tasks(self, symbol: str) -> list[dict]:
        close = self.bars[symbol]["close"]
        out = []
        for fast, slow in self.golden["sweep_grid"]:
            entries, exits = sma_cross(close, fast, slow, symbol)
            out.append({"param_id": f"sma_{fast}_{slow}", "params": {"fast": float(fast), "slow": float(slow)},
                        "entries": entries, "exits": exits})
        return out

    def test_fund_investor(self) -> None:
        funds = self.golden["fund_investor"]
        nav = list(zip(funds["nav"]["dates"], funds["nav"]["values"]))
        cases = {
            "defaults": (funds["trades"], {}),
            "fees_and_tax": (funds["trades"], {"subscription_fee": 0.003, "redemption_fee": [(0, 0.02), (180, 0.01), (730, 0.0)],
                                               "sale_tax": 0.001, "tax_exempt_years": 2}),
            "no_exemption_mid_valuation": (funds["trades"], {"subscription_fee": 0.002, "redemption_fee": [(0, 0.01)], "sale_tax": 0.001,
                                                             "tax_exempt_years": 0, "valuation_date": nav[600][0]}),
            "long_hold_exempt": (funds["long_hold_trades"], {"sale_tax": 0.001, "tax_exempt_years": 2}),
        }
        self.assertEqual(sorted(cases), sorted(funds["answers"]))
        for case, (trades, kwargs) in cases.items():
            expected = funds["answers"][case]
            expected = expected["value"] if expected.get("type") == "tree" else expected
            mine = portfolio.fund_investor(nav, trades, **kwargs)
            self.assertEqual(tree_diff(mine, {k: unwrap(v) if not (isinstance(v, dict) and v.get("type") == "frame") else v
                                              for k, v in expected.items()}), [], case)

    def test_rule_tables_and_causality(self) -> None:
        tie_points = 0
        for symbol in ("VNM", "HPG", "SSI"):
            bars = self.bars[symbol]
            close = bars["close"]
            mom20 = [None if i < 20 else close[i] / close[i - 20] - 1 for i in range(len(close))]
            per = self.golden["symbols"][symbol]
            self.assertEqual(sorted(per["eval_rule_dsl"]), sorted(self.tables))
            for name, table in self.tables.items():
                kwargs = {"features": {"mom20": mom20}} if name == "feature_mom20" else {"allow_short": True} if name == "short_sma" else {}
                found = tree_diff(backtest.eval_rule_dsl(table, bars, **kwargs), unwrap(per["eval_rule_dsl"][name]))
                if symbol == "SSI":
                    tie = [d for d in found if int(d[0].split("[")[1].rstrip("]")) in SSI_SMA_TIE_BARS]
                    tie_points += len(tie)
                    found = [d for d in found if d not in tie]
                self.assertEqual(found, [], f"{symbol}/{name}")
            for name, answer in per["causality"].items():
                table, cuts = (self.tables["sma_cross"], [300, 500, 700]) if name.endswith("_cuts_300_500_700") else (self.tables[name], None)
                self.assertEqual(tree_diff(backtest.check_rule_dsl_causality(table, bars, cuts=cuts), unwrap(answer)), [], f"{symbol}/{name}")
        self.assertEqual(tie_points, KNOWN_DIFFERENCES[("backtest", "SSI", "eval_rule_dsl")])

    def test_runs(self) -> None:
        """Rule-driven runs (on the reference's own signals), HNX/UPCoM profiles and the
        single run of every sweep task."""
        signals = load("backtest")
        for symbol in ("VNM", "HPG", "SSI"):
            bars = self.bars[symbol]
            per = self.golden["symbols"][symbol]
            for name, answer in per["run_rule_dsl"].items():
                ref = unwrap(per["eval_rule_dsl"][name])
                self.assertEqual(run_diff(backtest.run(bars, ref["entries"], ref["exits"], symbol=symbol), unwrap(answer)), [], f"{symbol}/{name}")
            fixed = signals[symbol]["signals"]
            for profile, answer in per["run_profiles"].items():
                result = backtest.run(bars, fixed["entries"], fixed["exits"], symbol=symbol, profile=profile)
                self.assertEqual(run_diff(result, unwrap(answer)), [], f"{symbol}/{profile}")
            tasks = {task["param_id"]: task for task in self.tasks(symbol)}
            for param_id, answer in self.runs[symbol].items():
                if param_id in tasks:
                    result = backtest.run(bars, tasks[param_id]["entries"], tasks[param_id]["exits"], symbol=symbol)
                    self.assertEqual(run_diff(result, unwrap(answer)), [], f"{symbol}/{param_id}")

    def test_sweep_and_walk_forward(self) -> None:
        unbuilt = 0
        for symbol in ("VNM", "HPG", "SSI"):
            bars = self.bars[symbol]
            per = self.golden["symbols"][symbol]
            tasks = self.tasks(symbol)
            ref_cross = unwrap(per["eval_rule_dsl"]["sma_cross"])
            dsl = [{"param_id": "dsl_sma_cross", "params": {"length": 20.0},
                    # SSI: the reference's own signals, past the SMA tie of eval_rule_dsl.
                    **({"entries": ref_cross["entries"], "exits": ref_cross["exits"]} if symbol == "SSI" else {"rule_dsl": self.tables["sma_cross"]})},
                   {"param_id": "dsl_rsi_band", "params": {"length": 14.0}, "rule_dsl": self.tables["rsi_band"]}]
            cases = {"signals": (tasks, {}), "signals_min_trades_5": (tasks, {"min_trades": 5}),
                     "signals_metric_total_return_pct": (tasks, {"metric": "total_return_pct"}), "signals_and_dsl": (tasks + dsl, {})}
            for case, (task_list, kwargs) in cases.items():
                self.assertEqual(tree_diff(backtest.sweep(bars, task_list, symbol=symbol, **kwargs), unwrap(per["sweep"][case])), [], f"{symbol}/{case}")
            stops = [{**tasks[2], "param_id": "sma_20_50_sl7", "stop_loss_pct": 0.07}]
            with self.assertRaises(ValueError):
                backtest.sweep(bars, stops, symbol=symbol)
            unbuilt += 1
            for case, answer in per["walk_forward"].items():
                kwargs, task_list = ({"train_bars": 126, "test_bars": 42}, tasks[:3]) if case == "train_126_test_42" else ({}, tasks)
                self.assertEqual(tree_diff(backtest.walk_forward(bars, task_list, symbol=symbol, **kwargs), unwrap(answer)), [], f"{symbol}/{case}")
        self.assertEqual(unbuilt, KNOWN_DIFFERENCES[("backtest", "*", "sweep")])

    def test_run_portfolio(self) -> None:
        golden = self.golden["run_portfolio"]
        three, five = golden["symbols"]["three"], golden["symbols"]["five"]

        def asset(symbol: str, *, weight: float | None = None, score: bool = False, dsl: bool = False) -> dict:
            bars = self.bars[symbol]
            close = bars["close"]
            if dsl:   # the reference's own signals (SMA tie, see eval_rule_dsl)
                ref = unwrap(self.golden["symbols"][symbol]["eval_rule_dsl"]["sma_cross"])
                entries, exits = ref["entries"], ref["exits"]
            else:
                entries, exits = sma_cross(close, 20, 50)
            item = {"symbol": symbol, "bars": bars, "entries": entries, "exits": exits}
            if weight is not None:
                item["weight"] = weight
            if score:
                item["position_score"] = [None if i < 20 else close[i] / close[i - 20] - 1 for i in range(len(close))]
            return item

        built = {
            "equal_signals": ([asset(s) for s in three], {}),
            "weights_30": ([asset(s, weight=0.3) for s in three], {}),
            "max_open_2": ([asset(s, score=True) for s in five], {"max_open_positions": 2}),
            "five_equal": ([asset(s) for s in five], {}),
            "rule_dsl_assets": ([asset(s, dsl=True) for s in three], {}),
            "frictionless": ([asset(s) for s in three], {"execution": "frictionless"}),
        }
        for case, (assets, kwargs) in built.items():
            self.assertEqual(run_diff(backtest.run_portfolio(assets, **kwargs), unwrap(golden["cases"][case])), [], case)
        pending = {"rebalance_month": {"rebalance": {"period": "month"}},
                   "rebalance_every_21_threshold": {"rebalance": {"every_bars": 21, "threshold": 0.05}},
                   "rotational_top2": {"rotational": {"top_n": 2, "every_bars": 21}}}
        self.assertEqual(sorted(built) + sorted(pending), sorted(built) + sorted(set(golden["cases"]) - set(built)))
        for case, kwargs in pending.items():
            with self.assertRaises(ValueError):
                backtest.run_portfolio([asset(s, weight=0.3) for s in three], **kwargs)
        self.assertEqual(len(pending), KNOWN_DIFFERENCES[("backtest", "PORTFOLIO", "run_portfolio")])


if __name__ == "__main__":
    unittest.main()
