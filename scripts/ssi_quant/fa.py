"""Financial-statement ratios for SSI, standard library only (ADR-035).

Definitions: ``foundation/quant/spec/fa.md``. A ratio is an expression over
statement lines (SSI canonical codes from ``fhsc_fields``) built from a few
operators:

* ``L(code)``: a balance at the period end, or, inside ``ttm``/``single``, the
  period's own flow of an income or cash-flow line. A fourth quarter with no
  quarterly row reads the year: balance = year end, flow = year − Q1..Q3.
* ``ttm(e)``: quarter frequency = sum of the four quarters ending at the
  period (Q4 = the annual figure when there is one); year = the year's figure.
* ``single(e)``: the period's own figure.
* ``mean_points(e)``: average of period-end balances; quarters use the
  profile's number of points, years the start and end of the year.
* ``year_ago(e)``, ``prior(e)``, ``mean_years(e, n)``: the same expression at
  earlier periods.
* ``opt(e)`` = 0 when the line is not reported; ``mag(e)`` = |e|, applied to
  a total (``mag(ttm(x))`` = |four-quarter sum|, since SSI quarters can carry
  reversals with the opposite sign); ``ratio(a, b)`` fails with
  ZERO_DENOMINATOR when b = 0.

A result that cannot be computed carries a reason: MISSING_INPUT,
INSUFFICIENT_HISTORY (a needed period is not in the statements; the oldest
needed period is checked first), MISSING_MARKET or ZERO_DENOMINATOR.
"""
from __future__ import annotations

import datetime as _dt
import math
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Iterable, Mapping, Sequence

MISSING_INPUT = "MISSING_INPUT"
INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
MISSING_MARKET = "MISSING_MARKET"
ZERO_DENOMINATOR = "ZERO_DENOMINATOR"

PROFILES: dict[str, dict[str, Any]] = {
    # Market convention in Vietnam: 4-point quarterly averages; the market
    # value is read 14 days after the next period end (about when the
    # statement is public), or the latest close when that day has not come.
    "vn": {"days_in_year": 365.0, "quarter_avg_points": 4, "snapshot": "next_period_end", "snapshot_lag_days": 14, "q4_from_annual": True},
    # Textbook convention: 5-point quarterly averages, market value at the period end.
    "cfa": {"days_in_year": 365.0, "quarter_avg_points": 5, "snapshot": "period_end", "snapshot_lag_days": 0, "q4_from_annual": True},
}


class Missing(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}:{detail}")
        self.reason = reason


# --------------------------------------------------------------------------- data


def _quarter_key(label: str) -> tuple[int, int]:
    year, quarter = label.split("-Q")
    return int(year), int(quarter)


def _quarter_end(year: int, quarter: int) -> _dt.date:
    month = quarter * 3
    return _dt.date(year, month, 31 if month in (3, 12) else 30)


@dataclass
class Book:
    """One company's statements and market data.

    ``quarterly`` = ``{(year, quarter): {code: value}}`` with balances at the
    quarter end and flows for the quarter alone; ``annual`` = ``{year: {...}}``.
    ``closes`` = ``[(date, close in VND)]`` ascending; ``shares`` = shares
    outstanding (one number for the whole history).
    """

    template: str
    quarterly: dict[tuple[int, int], dict[str, float]] = field(default_factory=dict)
    annual: dict[int, dict[str, float]] = field(default_factory=dict)
    closes: list[tuple[_dt.date, float]] = field(default_factory=list)
    shares: float | None = None
    # First day the share count applies (after the last issue or bonus); a
    # market value read before it is MISSING_MARKET. None = whole history.
    shares_since: _dt.date | None = None

    @classmethod
    def from_rows(cls, template: str, *, quarterly: Iterable[Mapping[str, Any]] = (), annual: Iterable[Mapping[str, Any]] = (), closes: Sequence[tuple[Any, float]] = (), price_unit: float = 1.0, shares: float | None = None) -> "Book":
        """Rows ``{period, id, value}``: quarters as ``YYYY-Qn``, years as ``YYYY``."""
        book = cls(template=template, shares=shares)
        for row in quarterly:
            if row.get("value") is not None:
                book.quarterly.setdefault(_quarter_key(str(row["period"])), {})[row["id"]] = float(row["value"])
        for row in annual:
            if row.get("value") is not None:
                book.annual.setdefault(int(str(row["period"])[:4]), {})[row["id"]] = float(row["value"])
        book.closes = sorted((_as_date(day), float(close) * price_unit) for day, close in closes)
        return book


def _as_date(value: Any) -> _dt.date:
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    return _dt.date.fromisoformat(str(value)[:10])


@dataclass(frozen=True)
class Ctx:
    book: Book
    profile: Mapping[str, Any]
    frequency: str  # "quarter" | "year"
    index: int  # quarters: year*4 + quarter-1; years: the year
    mode: str = "point"  # "point" | "flow"

    def at(self, index: int, mode: str | None = None) -> "Ctx":
        return replace(self, index=index, mode=self.mode if mode is None else mode)

    @property
    def quarter(self) -> tuple[int, int]:
        return self.index // 4, self.index % 4 + 1

    @property
    def per_year(self) -> int:
        return 4 if self.frequency == "quarter" else 1


# --------------------------------------------------------------------------- expressions


class E:
    """An expression evaluated on a context."""

    def __init__(self, function: Callable[[Ctx], float], text: str = "") -> None:
        self.function = function
        self.text = text

    def __call__(self, ctx: Ctx) -> float:
        return self.function(ctx)

    def _bin(self, other: Any, op: Callable[[float, float], float], symbol: str, swap: bool = False) -> "E":
        other = lift(other)
        a, b = (other, self) if swap else (self, other)
        return E(lambda ctx: op(a(ctx), b(ctx)), f"({a.text} {symbol} {b.text})")

    def __add__(self, o): return self._bin(o, lambda x, y: x + y, "+")
    def __radd__(self, o): return self._bin(o, lambda x, y: x + y, "+", True)
    def __sub__(self, o): return self._bin(o, lambda x, y: x - y, "-")
    def __rsub__(self, o): return self._bin(o, lambda x, y: x - y, "-", True)
    def __mul__(self, o): return self._bin(o, lambda x, y: x * y, "*")
    def __rmul__(self, o): return self._bin(o, lambda x, y: x * y, "*", True)
    def __truediv__(self, o): return ratio(self, o)
    def __neg__(self): return E(lambda ctx: -self(ctx), f"-{self.text}")


def lift(value: Any) -> E:
    if isinstance(value, E):
        return value
    number = float(value)
    return E(lambda ctx: number, repr(number))


def _flow_value(ctx: Ctx, code: str) -> float:
    book = ctx.book
    if ctx.frequency == "year":
        store = book.annual.get(ctx.index)
        if store is None:
            raise Missing(INSUFFICIENT_HISTORY, f"{code}@{ctx.index}")
        if code not in store:
            raise Missing(MISSING_INPUT, code)
        return store[code]
    year, quarter = ctx.quarter
    store = book.quarterly.get((year, quarter))
    if store is not None and code in store:
        return store[code]
    if quarter == 4 and ctx.profile.get("q4_from_annual") and code in book.annual.get(year, {}):
        parts = [book.quarterly.get((year, q), {}).get(code) for q in (1, 2, 3)]
        if all(p is not None for p in parts):
            return book.annual[year][code] - sum(parts)
    if store is None:
        raise Missing(INSUFFICIENT_HISTORY, f"{code}@{year}Q{quarter}")
    raise Missing(MISSING_INPUT, code)


def _balance_value(ctx: Ctx, code: str) -> float:
    book = ctx.book
    if ctx.frequency == "year":
        store = book.annual.get(ctx.index)
        if store is not None and code in store:
            return store[code]
        q4 = book.quarterly.get((ctx.index, 4))
        if q4 is not None and code in q4:
            return q4[code]
        if store is None and q4 is None:
            raise Missing(INSUFFICIENT_HISTORY, f"{code}@{ctx.index}")
        raise Missing(MISSING_INPUT, code)
    store = book.quarterly.get(ctx.quarter)
    if store is None and ctx.quarter[1] == 4:
        # A fourth quarter ends the year: the year-end balance stands in.
        store = book.annual.get(ctx.quarter[0])
    if store is None:
        raise Missing(INSUFFICIENT_HISTORY, f"{code}@{ctx.quarter}")
    if code not in store:
        raise Missing(MISSING_INPUT, code)
    return store[code]


def L(code: str) -> E:
    """A statement line: balance at the period end, or the period's flow inside ttm/single."""
    def function(ctx: Ctx) -> float:
        return _flow_value(ctx, code) if ctx.mode == "flow" else _balance_value(ctx, code)
    return E(function, code)


def ttm(e: Any) -> E:
    e = lift(e)

    def function(ctx: Ctx) -> float:
        if ctx.frequency == "year":
            return e(ctx.at(ctx.index, "flow"))
        year, quarter = ctx.quarter
        if quarter == 4 and year in ctx.book.annual:
            # Four quarters ending in Q4 are the year: read the annual figure.
            return e(replace(ctx, frequency="year", index=year, mode="flow"))
        # Oldest first, so that a short history reports INSUFFICIENT_HISTORY.
        return sum(e(ctx.at(ctx.index - k, "flow")) for k in (3, 2, 1, 0))
    return E(function, f"ttm({e.text})")


def single(e: Any) -> E:
    """The period's own figure (a missing fourth quarter = year − first three)."""
    e = lift(e)
    return E(lambda ctx: e(ctx.at(ctx.index, "flow")), f"single({e.text})")


def mean_points(e: Any) -> E:
    e = lift(e)

    def function(ctx: Ctx) -> float:
        points = int(ctx.profile["quarter_avg_points"]) if ctx.frequency == "quarter" else 2
        values = [e(ctx.at(ctx.index - k, "point")) for k in reversed(range(points))]
        return sum(values) / len(values)
    return E(function, f"mean_points({e.text})")


def year_ago(e: Any) -> E:
    e = lift(e)
    return E(lambda ctx: e(ctx.at(ctx.index - ctx.per_year)), f"year_ago({e.text})")


def prior(e: Any) -> E:
    e = lift(e)
    return E(lambda ctx: e(ctx.at(ctx.index - 1)), f"prior({e.text})")


def mean_years(e: Any, years: int) -> E:
    e = lift(e)

    def function(ctx: Ctx) -> float:
        values = [e(ctx.at(ctx.index - k * ctx.per_year)) for k in range(years)]
        return sum(values) / len(values)
    return E(function, f"mean_years({e.text}, {years})")


def opt(e: Any) -> E:
    e = lift(e)

    def function(ctx: Ctx) -> float:
        try:
            return e(ctx)
        except Missing as error:
            if error.reason == MISSING_INPUT:
                return 0.0
            raise
    return E(function, f"opt({e.text})")


def mag(e: Any) -> E:
    e = lift(e)
    return E(lambda ctx: abs(e(ctx)), f"|{e.text}|")


def ratio(a: Any, b: Any) -> E:
    a, b = lift(a), lift(b)

    def function(ctx: Ctx) -> float:
        numerator = a(ctx)
        denominator = b(ctx)
        if denominator == 0:
            raise Missing(ZERO_DENOMINATOR, b.text)
        return numerator / denominator
    return E(function, f"({a.text} / {b.text})")


def positive(e: Any) -> E:
    e = lift(e)
    return E(lambda ctx: 1.0 if e(ctx) > 0 else 0.0, f"[{e.text} > 0]")


def non_negative(e: Any) -> E:
    e = lift(e)
    return E(lambda ctx: 1.0 if e(ctx) >= 0 else 0.0, f"[{e.text} >= 0]")


def clip(e: Any, low: float, high: float) -> E:
    e = lift(e)
    return E(lambda ctx: min(max(e(ctx), low), high), f"clip({e.text})")


def per_frequency(year: Any, quarter: Any) -> E:
    year, quarter = lift(year), lift(quarter)
    return E(lambda ctx: year(ctx) if ctx.frequency == "year" else quarter(ctx), f"freq({year.text} | {quarter.text})")


def _days_in_year(ctx: Ctx) -> float:
    return float(ctx.profile["days_in_year"])


DAYS = E(_days_in_year, "days_in_year")


def _period_end(ctx: Ctx) -> _dt.date:
    if ctx.frequency == "year":
        return _dt.date(ctx.index, 12, 31)
    return _quarter_end(*ctx.quarter)


def _next_period_end(ctx: Ctx) -> _dt.date:
    """End of the quarter after the period (a year ends with its fourth quarter)."""
    if ctx.frequency == "year":
        return _quarter_end(ctx.index + 1, 1)
    year, quarter = ctx.quarter
    return _quarter_end(year + quarter // 4, quarter % 4 + 1)


def _is_latest(ctx: Ctx) -> bool:
    book = ctx.book
    if ctx.frequency == "year":
        return ctx.index >= max(list(book.annual) + [y for y, q in book.quarterly if q == 4], default=ctx.index)
    return ctx.quarter >= max(book.quarterly, default=ctx.quarter)


def _close_on_or_before(book: Book, day: _dt.date) -> float | None:
    found = None
    for date, close in book.closes:
        if date > day:
            break
        found = close
    return found


def _snapshot(ctx: Ctx) -> _dt.date:
    profile = ctx.profile
    if profile["snapshot"] == "period_end":
        return _period_end(ctx)
    return _next_period_end(ctx) + _dt.timedelta(days=int(profile["snapshot_lag_days"]))


def _market_cap(ctx: Ctx) -> float:
    book = ctx.book
    if not book.shares or not book.closes:
        raise Missing(MISSING_MARKET, "no market data")
    day = _snapshot(ctx)
    last_day = book.closes[-1][0]
    if day > last_day:
        # The snapshot has not come yet: the latest period reads the latest close.
        if not _is_latest(ctx):
            raise Missing(MISSING_MARKET, f"snapshot {day} after the last close")
        day = last_day
    if book.shares_since is not None and day < book.shares_since:
        raise Missing(MISSING_MARKET, f"share count applies from {book.shares_since}")
    close = _close_on_or_before(book, day)
    if close is None:
        raise Missing(MISSING_MARKET, f"no close before {day}")
    return close * book.shares


MARKET_CAP = E(_market_cap, "market_cap")


def _shares(ctx: Ctx) -> float:
    """Shares at the valuation date: available exactly when the market value is."""
    _market_cap(ctx)
    return float(ctx.book.shares)


SHARES = E(_shares, "shares")


# --------------------------------------------------------------------------- building blocks


def by_template(**variants: Any) -> E:
    """Choose an expression by statement template (key ``default`` for the rest)."""
    lifted = {k: lift(v) for k, v in variants.items()}

    def function(ctx: Ctx) -> float:
        e = lifted.get(ctx.book.template) or lifted.get("default")
        if e is None:
            raise Missing(MISSING_INPUT, f"template {ctx.book.template}")
        return e(ctx)
    return E(function, "by_template")


NP = L("IS_NET_PROFIT_AFTER_TAX_OF_PARENT")
NPAT = L("IS_NET_PROFIT_AFTER_TAX")
PBT = L("IS_PROFIT_BEFORE_TAX")
REVENUE = by_template(tctd=L("IS_TOTAL_OPERATING_INCOME"), default=L("IS_NET_REVENUE"))
CFO = L("CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES")
DA = L("CF_DEPRECIATION_AND_AMORTISATION")
TA = L("BS_TOTAL_ASSETS")
TL = L("BS_TOTAL_LIABILITIES")
EQUITY = L("BS_EQUITY")
STA = L("BS_SHORT_TERM_ASSETS")
STL = L("BS_SHORT_TERM_LIABILITIES")
CASH = by_template(tctd=L("BS_CASH"), default=L("BS_CASH_AND_CASH_EQUIVALENTS"))
STI = L("BS_SHORT_TERM_INVESTMENTS")
DEBT = opt(L("BS_SHORT_TERM_BORROWINGS")) + opt(L("BS_LONG_TERM_BORROWINGS"))
MINORITY = opt(L("BS_MINORITY_INTEREST"))
PARENT_EQUITY = EQUITY - MINORITY
TRADE_RECEIVABLES = L("BS_SHORT_TERM_TRADE_RECEIVABLES")
TRADE_PAYABLES = L("BS_SHORT_TERM_TRADE_PAYABLES")
COGS = mag(ttm(L("IS_COST_OF_GOODS_SOLD")))
SELLING = mag(ttm(opt(L("IS_SELLING_EXPENSES"))))
ADMIN = mag(ttm(opt(L("IS_GENERAL_AND_ADMINISTRATIVE_EXPENSES"))))
EBIT = ttm(L("IS_GROSS_PROFIT")) - SELLING - ADMIN
EBITDA = EBIT + ttm(opt(DA))
# Income tax expense = profit before tax − profit after tax: free of the sign
# conventions that differ between templates on the tax lines themselves.
TAX_RATE = clip(ratio(ttm(PBT - NPAT), ttm(PBT)), 0.0, 1.0)
INTEREST_PAID = mag(ttm(opt(L("CF_INTEREST_PAID"))))
CAPEX = mag(ttm(opt(L("CF_PAYMENTS_FOR_FIXED_ASSETS"))))
DISPOSALS = ttm(opt(L("CF_PROCEEDS_FROM_DISPOSAL_OF_FIXED_ASSETS")))
NET_FIXED_INVESTMENT = CAPEX - DISPOSALS
TERM_DEPOSITS = E(lambda ctx: min(opt(L("BS_HELD_TO_MATURITY_SHORT_TERM"))(ctx), max(0.0, opt(STI)(ctx) - opt(L("BS_TRADING_SECURITIES"))(ctx))), "term_deposits")
EV = MARKET_CAP + DEBT - CASH + MINORITY
EV_OPERATING = MARKET_CAP + DEBT + MINORITY - CASH - TERM_DEPOSITS - opt(L("BS_INVESTMENTS_IN_ASSOCIATES"))
NOA = (TA - CASH - opt(STI)) - (TL - DEBT)
DAILY_CASH_EXPENDITURES = (COGS + SELLING + ADMIN - ttm(opt(DA))) / DAYS
LOANS_GROSS = L("BS_LOANS")
EARNING_ASSETS = opt(L("BS_DEPOSITS_AT_STATE_BANK")) + opt(L("BS_DEPOSITS_AND_LOANS_TO_OTHER_CREDIT_INSTITUTIONS")) + opt(L("BS_INVESTMENT_SECURITIES")) + LOANS_GROSS
INTEREST_BEARING = opt(L("BS_GOVERNMENT_AND_STATE_BANK_DEBTS")) + opt(L("BS_DEPOSITS_AND_BORROWINGS_FROM_OTHER_CREDIT_INSTITUTIONS")) + L("BS_CUSTOMER_DEPOSITS") + opt(L("BS_VALUABLE_PAPERS_ISSUED"))
NPL = L("NT_BS_NPL")  # bank notes: no Open API source, so MISSING_INPUT
SALES = ttm(L("IS_NET_REVENUE"))
DEP_RATE = ratio(ttm(DA), ttm(DA) + L("BS_FIXED_ASSETS"))


# --------------------------------------------------------------------------- ratios


@dataclass(frozen=True)
class Ratio:
    id: str
    unit: str
    templates: tuple[str, ...]
    expression: E
    profiles: Mapping[str, E] = field(default_factory=dict)


RATIOS: dict[str, Ratio] = {}
ALL = ("dn", "tctd", "ctck", "dnpnt")


def define(id: str, unit: str, templates: Sequence[str], expression: Any, **profiles: Any) -> E:
    RATIOS[id] = Ratio(id, unit, tuple(templates), lift(expression), {k: lift(v) for k, v in profiles.items()})
    return E(lambda ctx: _evaluate(RATIOS[id], ctx), id)


def _evaluate(r: Ratio, ctx: Ctx) -> float:
    e = r.profiles.get(ctx.profile.get("name", ""), r.expression)
    return e(ctx)


DN, TCTD, CTCK, DNPNT = ("dn",), ("tctd",), ("ctck",), ("dnpnt",)

# valuation
PE = define("RT_VALUE_PE", "times", ALL, ratio(MARKET_CAP, ttm(NP)))
define("RT_VALUE_PB", "times", ALL, ratio(MARKET_CAP, PARENT_EQUITY))
define("RT_VALUE_PS", "times", ("dn", "tctd", "ctck"), ratio(MARKET_CAP, ttm(REVENUE)))
define("RT_VALUE_P_CF", "times", ("dn", "dnpnt"), ratio(MARKET_CAP, ttm(CFO)))
define("RT_VALUE_EV_EBITDA", "times", ("dn", "ctck"), ratio(EV, EBITDA))
define("RT_VALUE_MARKET_CAP", "VND", ALL, MARKET_CAP)
define("RT_VALUE_OUTSTANDING_SHARES", "shares", ALL, SHARES)
define("RT_VALUE_EPS", "VND/share", ALL, ratio(ttm(NP), SHARES))
define("RT_VALUE_BVPS", "VND/share", ALL, ratio(PARENT_EQUITY, SHARES))
define("RT_VALUE_EBIT", "VND", ("dn", "ctck"), EBIT)
define("RT_VALUE_EBITDA", "VND", ("dn", "ctck"), EBITDA)
define("RT_VALUE_EQUITY", "VND", ALL, EQUITY)
define("RT_VALUE_EV", "VND", ("dn", "ctck"), EV)
define("RT_VALUE_EV_EBIT", "times", ("dn", "ctck"), ratio(EV, EBIT))
define("RT_VALUE_EV_SALES", "times", ("dn", "ctck"), ratio(EV, ttm(REVENUE)))
define("RT_VALUE_EARNINGS_YIELD", "ratio", ALL, ratio(ttm(NP), MARKET_CAP))
define("RT_VALUE_SPS", "VND/share", ("dn", "tctd", "ctck"), ratio(ttm(REVENUE), SHARES))
define("RT_VALUE_CFPS", "VND/share", ("dn", "dnpnt"), ratio(ttm(CFO), SHARES))
PAYOUT = define("RT_VALUE_PAYOUT", "ratio", ALL, ratio(mag(ttm(opt(L("CF_DIVIDENDS_PAID")))), ttm(NP)))
# profitability
ROE = define(
    "RT_PRT_ROE", "ratio", ALL,
    by_template(tctd=per_frequency(ratio(ttm(NPAT), mean_points(EQUITY)), ratio(ttm(NP), mean_points(EQUITY))), default=ratio(ttm(NP), mean_points(PARENT_EQUITY))),
    cfa=ratio(ttm(NP), mean_points(PARENT_EQUITY)),
)
ROA = define(
    "RT_PRT_ROA", "ratio", ALL,
    by_template(tctd=per_frequency(ratio(ttm(NPAT), mean_points(TA)), ratio(ttm(NP), mean_points(TA))), default=ratio(ttm(NP), mean_points(TA))),
    cfa=ratio(ttm(NPAT), mean_points(TA)),
)
GROSS_MARGIN = define("RT_PRT_GROSS_MARGIN", "ratio", ("dn", "ctck"), ratio(ttm(L("IS_GROSS_PROFIT")), ttm(REVENUE)))
define("RT_PRT_EBIT_MARGIN", "ratio", ("dn", "ctck"), ratio(EBIT, ttm(REVENUE)))
define("RT_PRT_PRE_TAX_MARGIN", "ratio", ("dn", "ctck"), ratio(ttm(PBT), ttm(REVENUE)))
define("RT_PRT_NET_MARGIN", "ratio", ("dn", "ctck"), ratio(ttm(NPAT), ttm(REVENUE)))
define("RT_PRT_EBITDA_MARGIN", "ratio", ("dn", "ctck"), ratio(EBITDA, ttm(REVENUE)))
define("RT_PRT_ROCE", "ratio", DN, ratio(EBIT, mean_points(TA - STL)))
define("RT_PRT_EFFECTIVE_TAX", "ratio", ("dn", "tctd", "dnpnt"), TAX_RATE)
# efficiency
ATR = define("RT_EFF_ATR", "times", ("dn", "ctck"), ratio(ttm(REVENUE), mean_points(TA)))
define("RT_EFF_FATR", "times", DN, ratio(ttm(L("IS_NET_REVENUE")), mean_points(L("BS_FIXED_ASSETS"))))
DSO = define("RT_EFF_DSO", "days", DN, ratio(DAYS * mean_points(TRADE_RECEIVABLES), ttm(L("IS_NET_REVENUE"))))
DIO = define("RT_EFF_DIO", "days", DN, ratio(DAYS * mean_points(L("BS_INVENTORIES_GROSS")), COGS), cfa=ratio(DAYS * mean_points(L("BS_INVENTORIES")), COGS))
DPO = define("RT_EFF_DPO", "days", DN, ratio(DAYS * mean_points(TRADE_PAYABLES), COGS))
define("RT_EFF_CASH_CYCLE", "days", DN, DSO + DIO - DPO)
define("RT_EFF_RECEIVABLE_TURNOVER", "times", DN, ratio(ttm(L("IS_NET_REVENUE")), mean_points(TRADE_RECEIVABLES)))
define("RT_EFF_INVENTORY_TURNOVER", "times", DN, ratio(COGS, mean_points(L("BS_INVENTORIES_GROSS"))), cfa=ratio(COGS, mean_points(L("BS_INVENTORIES"))))
define("RT_EFF_PAYABLE_TURNOVER", "times", DN, ratio(COGS, mean_points(TRADE_PAYABLES)))
define("RT_EFF_EQUITY_TURNOVER", "times", DN, ratio(ttm(L("IS_NET_REVENUE")), mean_points(EQUITY)))
# liquidity
CR = define("RT_LQD_CR", "times", ("dn", "ctck", "dnpnt"), ratio(STA, STL))
define(
    "RT_LQD_QR", "times", DN,
    per_frequency(ratio(CASH + opt(L("BS_SHORT_TERM_RECEIVABLES")), STL), ratio(STA - opt(L("BS_INVENTORIES")), STL)),
    cfa=ratio(CASH + opt(STI) + opt(L("BS_SHORT_TERM_RECEIVABLES")), STL),
)
define("RT_LQD_CASH_RATIO", "times", DN, ratio(CASH, STL), cfa=ratio(CASH + opt(STI), STL))
# leverage
define("RT_LEV_DE", "times", ALL, ratio(TL, EQUITY))
define("RT_LEV_LOAN_EQUITY", "times", ("dn", "ctck", "dnpnt"), ratio(DEBT, EQUITY))
define("RT_LEV_DA", "ratio", ALL, ratio(TL, TA))
define("RT_LEV_FINANCIAL_LEVERAGE", "times", ALL, ratio(TA, EQUITY))
define("RT_LEV_EQUITY_TO_LIABILITIES", "times", ALL, ratio(EQUITY, TL))
define("RT_LEV_EQUITY_TO_ASSETS", "ratio", ALL, ratio(EQUITY, TA))
define("RT_LEV_LT_DEBT_EQUITY", "times", ("dn", "ctck", "dnpnt"), ratio(opt(L("BS_LONG_TERM_BORROWINGS")), EQUITY))
define("RT_LEV_DEBT_ASSETS", "ratio", ("dn", "ctck", "dnpnt"), ratio(DEBT, TA))
NET_DEBT = define("RT_LEV_NET_DEBT", "VND", DN, DEBT - CASH - opt(STI))
define("RT_LEV_NET_DEBT_EBITDA", "times", DN, ratio(NET_DEBT, EBITDA))
define("RT_LEV_INTEREST_COVERAGE", "times", DN, ratio(EBIT, mag(ttm(L("IS_INTEREST_EXPENSES")))))
# cash flow
FCF = define("RT_CF_FCF", "VND", DN, ttm(CFO) - CAPEX + DISPOSALS)
define("RT_CF_FCF_YIELD", "ratio", DN, ratio(FCF, MARKET_CAP))
define("RT_CF_INCOME_QUALITY", "times", ("dn", "dnpnt"), ratio(ttm(CFO), ttm(NPAT)))
define("RT_CF_CAPEX_TO_DA", "times", DN, ratio(CAPEX, ttm(DA)))
# banks
define("RT_BANK_NIM", "ratio", TCTD, ratio(ttm(L("IS_NET_INTEREST_INCOME")), mean_points(EARNING_ASSETS)))
define("RT_BANK_YIEA", "ratio", TCTD, ratio(ttm(L("IS_INTEREST_INCOME_AND_SIMILAR_INCOME")), mean_points(EARNING_ASSETS)))
define("RT_BANK_COF", "ratio", TCTD, ratio(-mag(ttm(L("IS_INTEREST_AND_SIMILAR_EXPENSES"))), mean_points(INTEREST_BEARING)))
define("RT_BANK_NOII", "ratio", TCTD, ratio(single(L("IS_TOTAL_OPERATING_INCOME") - L("IS_NET_INTEREST_INCOME") - opt(L("IS_INCOME_FROM_CAPITAL_CONTRIBUTION_AND_LONG_TERM_INVESTMENTS"))), single(L("IS_NET_INTEREST_INCOME"))))
define("RT_BANK_CIR", "ratio", TCTD, ratio(-single(mag(L("IS_OPERATING_EXPENSES"))), single(L("IS_TOTAL_OPERATING_INCOME"))))
define("RT_BANK_LOAN_GROWTH", "ratio", TCTD, ratio(LOANS_GROSS, prior(LOANS_GROSS)) - 1)
define("RT_BANK_DEPOSIT_GROWTH", "ratio", TCTD, ratio(L("BS_CUSTOMER_DEPOSITS"), prior(L("BS_CUSTOMER_DEPOSITS"))) - 1)
define("RT_BANK_LDR", "ratio", TCTD, ratio(LOANS_GROSS, L("BS_CUSTOMER_DEPOSITS")))
define("RT_BANK_NPL", "ratio", TCTD, ratio(NPL, LOANS_GROSS))
define("RT_BANK_NPL_COVERAGE", "ratio", TCTD, ratio(-mag(L("BS_PROVISION_LOANS_TO_CUSTOMERS")), NPL))
define("RT_BANK_LLR_TO_LOANS", "ratio", TCTD, ratio(mag(L("BS_PROVISION_LOANS_TO_CUSTOMERS")), LOANS_GROSS))
define("RT_BANK_PROVISION_TO_LOANS", "ratio", TCTD, ratio(-mag(ttm(L("IS_PROVISION_FOR_CREDIT_LOSSES"))), mean_points(LOANS_GROSS)))
define("RT_BANK_EQUITY_TO_LOANS", "ratio", TCTD, ratio(EQUITY, LOANS_GROSS))
define("RT_BANK_CASA", "ratio", TCTD, ratio(L("NT_BS_CURRENT_DEPOSITS") + opt(L("NT_BS_MARGIN_DEPOSITS")) + opt(L("NT_BS_DEPOSITS_FOR_SPECIAL_PURPOSES")), L("BS_CUSTOMER_DEPOSITS")))
define("RT_BANK_CAR", "ratio", TCTD, L("NT_GENERAL_CAR"))
define("RT_ASSETS_CURRENT_DEPOSITS", "VND", TCTD, L("NT_BS_CURRENT_DEPOSITS"))
define("RT_ASSETS_DEPOSITS_SPECIAL", "VND", TCTD, L("NT_BS_DEPOSITS_FOR_SPECIAL_PURPOSES"))
define("RT_ASSETS_DEPOSITS_CUSTOMERS", "VND", TCTD, L("BS_CUSTOMER_DEPOSITS"))
define("RT_ASSETS_MARGIN_DEPOSITS", "VND", TCTD, L("NT_BS_MARGIN_DEPOSITS"))
# cash-flow ratios
define("RT_CF_TO_REVENUE", "ratio", DN, ratio(ttm(CFO), ttm(REVENUE)))
define("RT_CF_CROA", "ratio", ("dn", "dnpnt"), ratio(ttm(CFO), mean_points(TA)))
define("RT_CF_CROE", "ratio", ("dn", "dnpnt"), ratio(ttm(CFO), mean_points(EQUITY)))
define("RT_CF_TO_OPERATING_INCOME", "times", DN, ratio(ttm(CFO), EBIT))
define("RT_CF_DEBT_COVERAGE", "times", ("dn", "dnpnt"), ratio(ttm(CFO), DEBT))
define("RT_CF_INTEREST_COVERAGE", "times", DN, ratio(ttm(CFO) + INTEREST_PAID + mag(ttm(opt(L("CF_CORPORATE_INCOME_TAX_PAID")))), INTEREST_PAID))
define("RT_CF_REINVESTMENT", "times", DN, ratio(ttm(CFO), mag(ttm(L("CF_PAYMENTS_FOR_FIXED_ASSETS")))))
define("RT_CF_DEBT_PAYMENT", "times", DN, ratio(ttm(CFO), mag(ttm(L("CF_REPAYMENT_OF_BORROWINGS")))))
define("RT_CF_DIVIDEND_PAYMENT", "times", ("dn", "dnpnt"), ratio(ttm(CFO), mag(ttm(L("CF_DIVIDENDS_PAID")))))
define("RT_CF_FCFF", "VND", DN, ttm(CFO) + INTEREST_PAID * (1 - TAX_RATE) - NET_FIXED_INVESTMENT)
define("RT_CF_FCFE", "VND", DN, ttm(CFO) - NET_FIXED_INVESTMENT + ttm(opt(L("CF_PROCEEDS_FROM_BORROWINGS"))) - mag(ttm(opt(L("CF_REPAYMENT_OF_BORROWINGS")))))
define("RT_LQD_DEFENSIVE_INTERVAL", "days", DN, ratio(CASH + opt(STI) + opt(L("BS_SHORT_TERM_RECEIVABLES")), DAILY_CASH_EXPENDITURES))
# DuPont
define("RT_DUPONT_NET_MARGIN", "ratio", ("dn", "ctck"), ratio(ttm(NP), ttm(REVENUE)))
define("RT_DUPONT_ASSET_TURNOVER", "times", ("dn", "ctck"), ratio(ttm(REVENUE), mean_points(TA)))
define("RT_DUPONT_LEVERAGE", "times", ("dn", "ctck"), ratio(mean_points(TA), mean_points(PARENT_EQUITY)))
define("RT_DUPONT_TAX_BURDEN", "ratio", ("dn", "ctck"), ratio(ttm(NPAT), ttm(PBT)))
define("RT_DUPONT_PARENT_SHARE", "ratio", ("dn", "ctck"), ratio(ttm(NP), ttm(NPAT)))
define("RT_DUPONT_INTEREST_BURDEN", "ratio", ("dn", "ctck"), ratio(ttm(PBT), EBIT))
define("RT_DUPONT_EBIT_MARGIN", "ratio", ("dn", "ctck"), ratio(EBIT, ttm(REVENUE)))
define("RT_GROWTH_SUSTAINABLE", "ratio", ALL, (1 - PAYOUT) * ROE)
# quality and scores
define("RT_QUALITY_ACCRUALS_BS", "ratio", DN, ratio(NOA - year_ago(NOA), (NOA + year_ago(NOA)) / 2))
define(
    "RT_QUALITY_ACCRUALS_CF", "ratio", DN,
    ratio(ttm(NPAT) - ttm(CFO) - (ttm(L("CF_NET_CASH_FLOWS_FROM_INVESTING_ACTIVITIES")) - ttm(opt(L("CF_LOANS_TO_OTHER_ENTITIES"))) - ttm(opt(L("CF_COLLECTION_OF_LOANS")))), (NOA + year_ago(NOA)) / 2),
)
define(
    "RT_SCORE_ALTMAN_Z2", "times", DN,
    6.56 * ratio(STA - STL, TA) + 3.26 * ratio(opt(L("BS_RETAINED_EARNINGS")), TA) + 6.72 * ratio(EBIT, TA) + 1.05 * ratio(EQUITY, TL),
)
_LT_LEVERAGE = ratio(opt(L("BS_LONG_TERM_BORROWINGS")), mean_points(TA))
define(
    "RT_SCORE_PIOTROSKI_F", "times", DN,
    positive(ROA) + positive(ttm(CFO)) + positive(ROA - year_ago(ROA)) + positive(ttm(CFO) - ttm(NPAT))
    + non_negative(year_ago(_LT_LEVERAGE) - _LT_LEVERAGE) + positive(CR - year_ago(CR))
    + non_negative(-ttm(opt(L("CF_PROCEEDS_FROM_ISSUANCE_OF_SHARES")))) + positive(GROSS_MARGIN - year_ago(GROSS_MARGIN))
    + positive(ATR - year_ago(ATR)),
)
_DSRI = ratio(ratio(TRADE_RECEIVABLES, SALES), year_ago(ratio(TRADE_RECEIVABLES, SALES)))
_GMI = ratio(year_ago(ratio(ttm(L("IS_GROSS_PROFIT")), SALES)), ratio(ttm(L("IS_GROSS_PROFIT")), SALES))
_HARD = 1 - ratio(STA + L("BS_FIXED_ASSETS"), TA)
_AQI = ratio(_HARD, year_ago(_HARD))
_SGI = ratio(SALES, year_ago(SALES))
_DEPI = ratio(year_ago(DEP_RATE), DEP_RATE)
_SGA = ratio(SELLING + ADMIN, SALES)
_SGAI = ratio(_SGA, year_ago(_SGA))
_TATA = ratio(ttm(NPAT) - ttm(CFO), TA)
_LEV = ratio(STL + opt(L("BS_LONG_TERM_BORROWINGS")), TA)
_LVGI = ratio(_LEV, year_ago(_LEV))
define("RT_SCORE_BENEISH_M", "times", DN, -4.84 + 0.920 * _DSRI + 0.528 * _GMI + 0.404 * _AQI + 0.892 * _SGI + 0.115 * _DEPI - 0.172 * _SGAI + 4.679 * _TATA - 0.327 * _LVGI)
define("RT_VALUE_TERM_DEPOSITS", "VND", DN, TERM_DEPOSITS)
define("RT_VALUE_NET_CASH", "VND", DN, CASH + TERM_DEPOSITS - DEBT)
define("RT_VALUE_EV_OPERATING", "VND", DN, EV_OPERATING)
define("RT_VALUE_EV_OPERATING_EBITDA", "times", DN, ratio(EV_OPERATING, EBITDA))
define("RT_VALUE_PE_5Y", "times", ALL, ratio(MARKET_CAP, mean_years(ttm(NP), 5)))
define("RT_QUALITY_OTHER_PROFIT_SHARE", "ratio", DN, ratio(ttm(opt(L("IS_OTHER_PROFIT"))), mag(ttm(PBT))))
define("RT_QUALITY_FINANCIAL_INCOME_SHARE", "ratio", DN, ratio(ttm(opt(L("IS_FINANCIAL_INCOME"))), mag(ttm(PBT))))
define("RT_QUALITY_ASSOCIATE_SHARE", "ratio", DN, ratio(ttm(opt(L("IS_SHARE_OF_ASSOCIATES_AND_JOINT_VENTURES_RESULT"))), mag(ttm(PBT))))
define("RT_LEV_SHORT_DEBT_TO_CASH", "times", DN, ratio(opt(L("BS_SHORT_TERM_BORROWINGS")), CASH + TERM_DEPOSITS))
define("RT_EFF_CIP_TO_FIXED_ASSETS", "ratio", DN, ratio(opt(L("BS_CAPITAL_CONSTRUCTION_IN_PROGRESS")), L("BS_FIXED_ASSETS")))
define("RT_SEC_LOANS_TO_EQUITY", "times", CTCK, ratio(L("BS_LOANS"), EQUITY))
define("RT_SEC_FVTPL_TO_EQUITY", "times", CTCK, ratio(L("BS_FVTPL_FINANCIAL_ASSETS"), EQUITY))
define("RT_BANK_ACCRUED_INTEREST_TO_LOANS", "ratio", TCTD, ratio(L("BS_INTEREST_AND_FEE_RECEIVABLES"), LOANS_GROSS))
define("RT_BANK_PROVISION_TO_PPOP", "ratio", TCTD, ratio(mag(ttm(L("IS_PROVISION_FOR_CREDIT_LOSSES"))), ttm(L("IS_OPERATING_PROFIT_BEFORE_PROVISION_FOR_CREDIT_LOSSES"))))


# --------------------------------------------------------------------------- API


def periods(book: Book, frequency: str) -> list[str]:
    if frequency == "year":
        years = sorted(set(book.annual) | {y for y, q in book.quarterly if q == 4})
        return [str(y) for y in years]
    return [f"{y}-Q{q}" for y, q in sorted(book.quarterly)]


def _context(book: Book, period: str, frequency: str, profile: str) -> Ctx:
    settings = {**PROFILES[profile], "name": profile}
    if frequency == "year":
        index = int(period[:4])
    else:
        year, quarter = _quarter_key(period)
        index = year * 4 + quarter - 1
    return Ctx(book=book, profile=settings, frequency=frequency, index=index)


def valuation_date(book: Book, period: str, *, frequency: str = "quarter", profile: str = "vn") -> _dt.date:
    """The day whose close values the period (before falling back to the latest close)."""
    ctx = _context(book, period, frequency, profile)
    day = _snapshot(ctx)
    if book.closes and day > book.closes[-1][0] and _is_latest(ctx):
        day = book.closes[-1][0]
    return day


def evaluate(book: Book, ratio_id: str, period: str, *, frequency: str = "quarter", profile: str = "vn") -> tuple[float | None, str | None]:
    """One ratio at one period: ``(value, None)`` or ``(None, reason)``."""
    ctx = _context(book, period, frequency, profile)
    try:
        value = _evaluate(RATIOS[ratio_id], ctx)
    except Missing as error:
        return None, error.reason
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return None, ZERO_DENOMINATOR
    return value, None


def ratios(book: Book, *, frequency: str = "quarter", profile: str = "vn", ids: Sequence[str] | None = None) -> list[dict[str, Any]]:
    """Long table ``period, id, value, unit, reason`` for every ratio of the template."""
    chosen = [RATIOS[i] for i in ids] if ids else [r for r in RATIOS.values() if book.template in r.templates]
    rows = []
    for period in periods(book, frequency):
        for r in chosen:
            value, reason = evaluate(book, r.id, period, frequency=frequency, profile=profile)
            rows.append({"period": period, "id": r.id, "value": value, "unit": r.unit, "reason": reason})
    return rows
