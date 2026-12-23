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

from scripts.ssi_quant import backtest, candles, fa, features, micro, prices, risk, ta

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
        """Every cell of the nine micro answers on the frozen synthetic tape."""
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
            self.assertIn(group, {"ta", "features"})
            self.assertGreater(allowed, 0)


if __name__ == "__main__":
    unittest.main()
