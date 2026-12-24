"""Backtest building blocks, standard library only (ADR-035).

Definitions: foundation/quant/spec/backtest.md.

- ``tick_size`` / ``price_band``: Vietnamese equity tick table and daily price band, the floor
  rounded up and the ceiling rounded down to the tick.
- ``limit_events``: sessions locked at, or closing at, the floor or ceiling. Bars may be
  adjusted prices off the tick grid, so "at the limit" means within half a tick of it.
- ``deflated_sharpe_ratio``: Bailey and López de Prado (2014).
- ``run``: one-symbol, long-only, signal-driven backtest of a cash account with Vietnamese
  rules (``vn_realistic``: next-open orders, tick rounding against the trader, 100-share lots,
  sell tax, T+2.5 settlement) or none (``frictionless``), and its report (``summary``,
  ``analyze_trades``).
"""
from __future__ import annotations

import math
from datetime import date
from statistics import NormalDist, median
from typing import Any, Sequence

from . import risk

EULER_GAMMA = 0.5772156649015329

# Exchange rules used here (public exchange regulations): daily band and tick table.
PROFILES: dict[str, dict[str, Any]] = {
    "vn_hose": {"daily_limit_pct": 0.07, "tick_table": ((10_000.0, 10.0), (50_000.0, 50.0), (math.inf, 100.0))},
    "vn_hnx": {"daily_limit_pct": 0.10, "tick_table": ((math.inf, 100.0),)},
    "vn_upcom": {"daily_limit_pct": 0.15, "tick_table": ((math.inf, 100.0),)},
}


def _profile(profile: str) -> dict[str, Any]:
    if profile not in PROFILES:
        raise KeyError(f"SSI_QUANT_BACKTEST_PROFILE:{profile}")
    return PROFILES[profile]


def tick_size(price: float, profile: str = "vn_hose") -> float:
    """Tick for a price in dong: HOSE 10 below 10,000, 50 below 50,000, else 100."""
    for upper, tick in _profile(profile)["tick_table"]:
        if price < upper:
            return tick
    raise AssertionError("unreachable")


def price_band(reference: float, profile: str = "vn_hose") -> tuple[float, float]:
    """(floor, ceiling) in dong: reference·(1 ∓ limit), floor rounded up, ceiling down."""
    pct = _profile(profile)["daily_limit_pct"]
    low, high = reference * (1 - pct), reference * (1 + pct)
    t_low, t_high = tick_size(low, profile), tick_size(high, profile)
    # round(…, 9) keeps an exact multiple (53,500.000000001) on its tick.
    return math.ceil(round(low / t_low, 9)) * t_low, math.floor(round(high / t_high, 9)) * t_high


def price_scale(closes: Sequence[float], price_unit: str = "auto") -> float:
    """Multiplier to dong. ``auto``: equity prices quoted in thousand dong (SSI, vnstock) are
    read as thousands when the median close is below 1,000. The reference names the median
    in its warning; the 1,000 cut-off is ours (no golden series sits near it)."""
    if price_unit == "thousand":
        return 1000.0
    if price_unit == "native":
        return 1.0
    if price_unit == "auto":
        finite = [float(x) for x in closes if x is not None]
        return 1000.0 if finite and median(finite) < 1000 else 1.0
    raise ValueError(f"SSI_QUANT_BACKTEST_PRICE_UNIT:{price_unit}")


def limit_events(bars: dict[str, Sequence[Any]], profile: str = "vn_hose", *, price_unit: str = "auto") -> list[dict[str, Any]]:
    """Columns ``time`` (or ``date``), ``open``, ``high``, ``low``, ``close``, ``volume``.

    The reference price is the previous close. A session is ``floor_lock`` when its high is
    within half a tick of the floor, ``ceiling_lock`` when its low is within half a tick of the
    ceiling, otherwise ``closed_at_floor`` / ``closed_at_ceiling`` by the close."""
    k = price_scale(bars["close"], price_unit)
    dates = bars.get("time") or bars.get("date")
    out = []
    for i in range(1, len(bars["close"])):
        if bars["close"][i - 1] is None or bars["close"][i] is None:
            continue
        reference = float(bars["close"][i - 1]) * k
        floor_, ceiling = price_band(reference, profile)
        half_floor, half_ceiling = tick_size(floor_, profile) / 2, tick_size(ceiling, profile) / 2
        high, low, close = (float(bars[column][i]) * k for column in ("high", "low", "close"))
        if high <= floor_ + half_floor:
            kind, limit = "floor_lock", floor_
        elif low >= ceiling - half_ceiling:
            kind, limit = "ceiling_lock", ceiling
        elif close <= floor_ + half_floor:
            kind, limit = "closed_at_floor", floor_
        elif close >= ceiling - half_ceiling:
            kind, limit = "closed_at_ceiling", ceiling
        else:
            continue
        out.append({
            "bar_index": i, "date": str(dates[i])[:10] if dates else None, "kind": kind,
            "limit_price": limit, "reference_price": reference, "volume": float(bars["volume"][i]),
        })
    return out


def deflated_sharpe_ratio(returns: Sequence[float], *, periods_per_year: float = 252.0, num_trials: int = 1, trial_sharpe_std: float = 0.0) -> float:
    """Probability that the true Sharpe ratio exceeds the best of ``num_trials`` by luck.

    Per-period Sharpe SR = mean / sample σ; skewness G1 and excess kurtosis G2 are the sample
    (bias-adjusted) estimators. SR₀ = σ_SR·[(1−γ)·Φ⁻¹(1−1/N) + γ·Φ⁻¹(1−1/(N·e))] with
    σ_SR = trial_sharpe_std/√periods_per_year (0 when N = 1);
    DSR = Φ((SR − SR₀)·√(T−1) / √(1 − G1·SR + (G2 + 2)/4·SR²))."""
    r = [float(x) for x in returns if x is not None and math.isfinite(float(x))]
    n = len(r)
    if n < 5:
        raise ValueError("SSI_QUANT_DSR_SHORT")
    mean = math.fsum(r) / n
    m2 = math.fsum((x - mean) ** 2 for x in r) / n
    m3 = math.fsum((x - mean) ** 3 for x in r) / n
    m4 = math.fsum((x - mean) ** 4 for x in r) / n
    sd = math.sqrt(m2 * n / (n - 1))
    sr = mean / sd
    g1 = math.sqrt(n * (n - 1)) / (n - 2) * m3 / m2 ** 1.5
    g2 = (n - 1) / ((n - 2) * (n - 3)) * ((n + 1) * (m4 / m2 ** 2 - 3) + 6)
    normal = NormalDist()
    sigma = trial_sharpe_std / math.sqrt(periods_per_year)
    sr0 = 0.0 if num_trials <= 1 else sigma * (
        (1 - EULER_GAMMA) * normal.inv_cdf(1 - 1 / num_trials)
        + EULER_GAMMA * normal.inv_cdf(1 - 1 / (num_trials * math.e))
    )
    return normal.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(1 - g1 * sr + (g2 + 2) / 4 * sr * sr))


# --------------------------------------------------------------------------- the backtest engine

EXECUTION = {
    # lot, sell tax, settlement, tick rounding and price limits, thousand-dong scaling
    "vn_realistic": {"lot": 100, "sell_tax": 0.001, "settlement": True, "ticks": True},
    "frictionless": {"lot": 1, "sell_tax": 0.0, "settlement": False, "ticks": False},
}
SETTLE_BARS = 3   # proceeds of a sale on bar T are cash from bar T+3; bought shares sell from T+2 close
WEEKDAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")


def _day(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def _round_tick(price: float, profile: str, up: bool) -> float:
    tick = tick_size(price, profile)
    steps = round(price / tick, 9)
    return (math.ceil(steps) if up else math.floor(steps)) * tick


OPEN_TRADE_EMPTY = ("entry_equity", "entry_fee", "entry_tax", "exit_fee", "exit_tax", "funding_cost", "gross_pnl",
                    "holding_days", "mae_pct", "mfe_pct")


def _fill(price: float, reference: float | None, profile: str, up: bool) -> float:
    """Order price rounded against the trader, then kept inside the session's band: a sale
    never below the floor, a buy never above the ceiling (reference = previous close)."""
    rounded = _round_tick(price, profile, up)
    if reference is None:
        return rounded
    floor, ceiling = price_band(reference, profile)
    return min(rounded, ceiling) if up else max(rounded, floor)


def run(bars: dict[str, Sequence[Any]], entries: Sequence[bool], exits: Sequence[bool], *, init_cash: float = 100_000_000.0,
        fee: float = 0.0015, execution: str = "vn_realistic", profile: str = "vn_hose", price_unit: str = "auto",
        symbol: str | None = None) -> dict[str, Any]:
    """Long-only, all-in backtest of entry/exit signals (signal on a bar's close, order at the
    next open). Returns ``trades``, ``equity`` rows, ``daily_returns`` and ``summary``.

    vn_realistic: buy price = next open rounded UP to the tick, sell price rounded DOWN, then
    kept inside the session's floor–ceiling band (reference = previous close);
    quantity = cash / (price·(1+fee)) in whole lots; fee on both sides, sell tax on sales; a
    sale's cash arrives 3 bars later; shares bought on bar T cannot be sold before bar T+2,
    so an exit due earlier is filled at the T+2 close (``signal_exit_delayed_by_settlement``);
    an entry that cash on hand cannot pay for one lot is dropped (``insufficient_cash_entries``).
    The counters follow the reference (ADR-042): ``t2_blocked_sells`` counts every open and
    close at which a due sale is refused (3 for an exit seen the bar after the buy, 1 the bar
    after that); while a sale is pending, an entry signal without an exit signal is an
    unfunded entry. A buy on a ceiling-locked session and a sale on a floor-locked one are refused (the golden
    runs have none of either, so this part is not pinned by them)."""
    rules = EXECUTION[execution]
    if not rules["ticks"]:
        profile = "frictionless"
    n = len(bars["close"])
    k = price_scale(bars["close"], price_unit) if rules["ticks"] else 1.0
    o, h, l, c = ([float(x) * k for x in bars[column]] for column in ("open", "high", "low", "close"))
    dates = [str(x)[:10] for x in (bars.get("time") or bars.get("date"))]
    locks = {e["bar_index"]: e["kind"] for e in limit_events(bars, profile, price_unit=price_unit)} if rules["ticks"] else {}
    cash, receivable = float(init_cash), []
    position: dict[str, Any] | None = None
    delayed = False
    trades: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    counts = {"t2_blocked_sells": 0, "insufficient_cash_entries": 0, "limit_up_blocked_buys": 0, "limit_down_blocked_sells": 0}
    commission = tax = 0.0
    peak = -math.inf

    def close_position(i: int, price: float, reason: str) -> None:
        nonlocal cash, commission, tax, position
        qty = position["qty"]
        gross = price * qty
        exit_fee, exit_tax = gross * fee, gross * rules["sell_tax"]
        proceeds = gross - exit_fee - exit_tax
        if rules["settlement"]:
            receivable.append([i + SETTLE_BARS, proceeds])
        else:
            cash += proceeds
        commission += exit_fee
        tax += exit_tax
        trades.append(_trade(position, i, price, exit_fee, exit_tax, reason, h, l, dates, symbol))
        position = None

    for i in range(n):
        for item in [x for x in receivable if x[0] <= i]:
            cash += item[1]
            receivable.remove(item)
        if position is not None:
            sellable_at_open = not rules["settlement"] or i >= position["bar"] + SETTLE_BARS
            if i > 0 and exits[i - 1] and not delayed:
                if not sellable_at_open:
                    delayed = True
                    counts["t2_blocked_sells"] += 1
                elif locks.get(i) == "floor_lock":
                    counts["limit_down_blocked_sells"] += 1
                else:
                    close_position(i, _fill(o[i], c[i - 1], profile, False) if rules["ticks"] else o[i], "signal_exit")
            elif delayed:
                # The pending sale is tried again at this open and refused again; an entry
                # signal (without an exit signal) meanwhile finds no free cash.
                counts["t2_blocked_sells"] += 1
                if entries[i - 1] and not exits[i - 1]:
                    price = _fill(o[i], c[i - 1], profile, True)
                    if math.floor(cash / (price * (1 + fee)) / rules["lot"]) <= 0:
                        counts["insufficient_cash_entries"] += 1
            if delayed and position is not None:
                if i == position["bar"] + SETTLE_BARS - 1:
                    close_position(i, _fill(c[i], c[i - 1] if i else None, profile, False), "signal_exit_delayed_by_settlement")
                    delayed = False
                else:   # refused at this close too
                    counts["t2_blocked_sells"] += 1
        elif i > 0 and entries[i - 1]:
            if locks.get(i) == "ceiling_lock":
                counts["limit_up_blocked_buys"] += 1
            else:
                price = _fill(o[i], c[i - 1], profile, True) if rules["ticks"] else o[i]
                qty = math.floor(cash / (price * (1 + fee)) / rules["lot"]) * rules["lot"]
                if qty <= 0:
                    counts["insufficient_cash_entries"] += 1
                else:
                    entry_equity = cash + sum(x[1] for x in receivable)
                    entry_fee = price * qty * fee
                    cash -= price * qty + entry_fee
                    commission += entry_fee
                    position = {"bar": i, "price": price, "qty": qty, "fee": entry_fee, "equity": entry_equity}
        owed = sum(x[1] for x in receivable)
        qty = position["qty"] if position else 0
        market = qty * c[i]
        total = cash + owed + market
        peak = max(peak, total)
        used = position["price"] * qty if position else 0.0
        rows.append({
            "bar_index": i, "date": dates[i], "cash_available": cash, "cash_receivable": owed, "position_qty": float(qty),
            "unsettled_qty": float(qty) if position and rules["settlement"] and i < position["bar"] + SETTLE_BARS else 0.0,
            "close_price": c[i], "market_value": market, "total_equity": total, "intrabar_worst_equity": cash + owed + qty * l[i],
            "drawdown_pct": (total / peak - 1) * 100, "used_margin": used,
            "margin_level_pct": total / used * 100 if used else None, "deposit_load_pct": used / total * 100 if used else 0.0,
        })
    if position is not None:   # marked to the last close, not sold
        open_trade = _trade(position, n - 1, c[-1], 0.0, 0.0, "open", h, l, dates, symbol)
        open_trade["status"] = "open"
        # As the reference reports it: price, size, holding bars and the P&L after the entry
        # fee; the cost and excursion columns stay empty until the trade is closed.
        open_trade.update({key: None for key in OPEN_TRADE_EMPTY})
        trades.append(open_trade)
    equity = [row["total_equity"] for row in rows]
    daily = [0.0] + [equity[i] / equity[i - 1] - 1 for i in range(1, n)]
    result = {"trades": trades, "equity": rows, "daily_returns": daily}
    result["summary"] = _summary(result, bars, init_cash, commission, tax, counts, execution, profile, symbol)
    if k != 1.0:
        result["summary"]["warnings"] = ["SSI_QUANT_PRICE_UNIT_THOUSAND: prices read as thousand dong and multiplied by 1,000 for ticks and limits; pass price_unit='native' for prices already in dong"]
    else:
        result["summary"]["warnings"] = []
    return result


def _trade(position: dict[str, Any], i: int, price: float, exit_fee: float, exit_tax: float, reason: str,
           h: Sequence[float], l: Sequence[float], dates: Sequence[str], symbol: str | None) -> dict[str, Any]:
    e, p, qty = position["bar"], position["price"], position["qty"]
    # Excursions: the highs and lows from entry to the bar before the exit, plus entry and exit prices.
    path_high = max([p, price, *h[e:i]])
    path_low = min([p, price, *l[e:i]])
    gross = (price - p) * qty
    net = gross - position["fee"] - exit_fee - exit_tax
    return {
        "symbol": symbol, "side": "long", "entry_bar": e, "entry_date": dates[e], "entry_price": p,
        "exit_bar": i, "exit_date": dates[i], "exit_price": price, "quantity": float(qty), "gross_pnl": gross,
        "entry_fee": position["fee"], "exit_fee": exit_fee, "exit_tax": exit_tax, "funding_cost": 0.0, "net_pnl": net,
        "return_pct": net / (p * qty + position["fee"]) * 100, "holding_bars": float(i - e),
        "holding_days": float((_day(dates[i]) - _day(dates[e])).days), "exit_reason": reason, "tag": None,
        "mfe_pct": (path_high / p - 1) * 100, "mae_pct": (path_low / p - 1) * 100, "entry_tax": 0.0,
        "entry_equity": position["equity"], "status": "closed",
        "_path": (path_high, path_low),
    }


def _mean(x: Sequence[float]) -> float | None:
    return math.fsum(x) / len(x) if x else None


def _pearson(a: Sequence[float], b: Sequence[float]) -> float | None:
    if len(a) < 2:
        return None
    ma, mb = _mean(a), _mean(b)
    sab = math.fsum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = math.fsum((x - ma) ** 2 for x in a)
    sbb = math.fsum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(saa * sbb) if saa and sbb else None


def _holding(trades: Sequence[dict[str, Any]]) -> dict[str, float | None]:
    bars = [t["holding_bars"] for t in trades]
    days = [t["holding_days"] for t in trades]
    if not trades:
        return {"count": 0.0}
    return {"count": float(len(trades)), "max_bars": max(bars), "max_days": max(days), "mean_bars": _mean(bars),
            "mean_days": _mean(days), "median_bars": float(median(bars)), "median_days": float(median(days)),
            "min_bars": min(bars), "min_days": min(days)}


def _buckets(trades: Sequence[dict[str, Any]], key, label) -> list[dict[str, Any]]:
    groups: dict[int, list[float]] = {}
    for t in trades:
        groups.setdefault(key(_day(t["entry_date"])), []).append(t["net_pnl"])
    out = []
    for bucket in sorted(groups):
        pnl = groups[bucket]
        wins = sum(1 for x in pnl if x > 0)
        out.append({"avg_pnl": _mean(pnl), "bucket": float(bucket), "label": label(bucket), "losses": float(len(pnl) - wins),
                    "net_pnl": math.fsum(pnl), "trades": float(len(pnl)), "win_rate_pct": wins / len(pnl) * 100, "wins": float(wins)})
    return out


UNMATCHED = frozenset({"avg_exit_efficiency_pct"})


def analyze_trades(result: dict[str, Any]) -> dict[str, Any]:
    """Trade forensics of a ``run`` result, over closed trades. Buckets are by entry day
    (``by_hour`` is empty for daily bars); ``lr_*`` regress the per-bar equity curve on the bar
    number; ``z_score`` is the Wald-Wolfowitz runs test on the win/loss sequence.
    ``avg_exit_efficiency_pct`` is our definition — (exit − path low) / (path high − path low) —
    and does not match the reference's (see the spec)."""
    trades = result["trades"]
    closed = [t for t in trades if t["status"] == "closed"]
    wins = [t for t in closed if t["net_pnl"] > 0]
    losses = [t for t in closed if t["net_pnl"] <= 0]
    hpr = [1 + t["net_pnl"] / t["entry_equity"] for t in closed]
    efficiency = []
    for t in closed:
        high, low = t["_path"]
        if high > low:
            efficiency.append((t["exit_price"] - low) / (high - low) * 100)
    pnl = [t["net_pnl"] for t in closed]
    curve = [row["total_equity"] for row in result["equity"]]
    index = [float(i) for i in range(len(curve))]
    lr_corr = _pearson(index, curve)
    lr_se = None
    if len(curve) > 2:
        mi, mc = _mean(index), _mean(curve)
        slope = math.fsum((x - mi) * (y - mc) for x, y in zip(index, curve)) / math.fsum((x - mi) ** 2 for x in index)
        resid = [y - (mc + slope * (x - mi)) for x, y in zip(index, curve)]
        lr_se = math.sqrt(math.fsum(r * r for r in resid) / (len(curve) - 2))
    z = confidence = None
    n = len(pnl)
    if n > 1:
        w = len(wins)
        runs = 1 + sum(1 for a, b in zip(pnl, pnl[1:]) if (a > 0) != (b > 0))
        expected = 2.0 * w * (n - w) / n + 1
        variance = 2.0 * w * (n - w) * (2.0 * w * (n - w) - n) / (n * n * (n - 1))
        if variance > 0:
            z = (runs - expected) / math.sqrt(variance)
            confidence = (2 * NormalDist().cdf(abs(z)) - 1) * 100
    return {
        "ahpr": _mean(hpr), "avg_exit_efficiency_pct": _mean(efficiency),
        "avg_mae_losing_pct": _mean([t["mae_pct"] for t in losses]), "avg_mae_winning_pct": _mean([t["mae_pct"] for t in wins]),
        "avg_mfe_losing_pct": _mean([t["mfe_pct"] for t in losses]), "avg_mfe_winning_pct": _mean([t["mfe_pct"] for t in wins]),
        "by_hour": [],
        "by_month": _buckets(closed, lambda d: d.month, lambda m: f"T{m}"),
        "by_weekday": _buckets(closed, lambda d: d.weekday(), lambda d: WEEKDAYS[d]),
        "ghpr": math.prod(hpr) ** (1 / len(hpr)) if hpr and math.prod(hpr) > 0 else None,
        "holding_time": {"all": _holding(closed), "losing": _holding(losses), "winning": _holding(wins)},
        "lr_correlation": lr_corr, "lr_std_error": lr_se,
        "profit_mae_corr": _pearson(pnl, [t["mae_pct"] for t in closed]),
        "profit_mfe_corr": _pearson(pnl, [t["mfe_pct"] for t in closed]),
        "z_score": z, "z_score_confidence_pct": confidence,
    }


def _streak(flags: Sequence[bool], value: bool) -> int:
    best = current = 0
    for flag in flags:
        current = current + 1 if flag == value else 0
        best = max(best, current)
    return best


def _summary(result, bars, init_cash, commission, tax, counts, execution, profile, symbol) -> dict[str, Any]:
    trades, rows, daily = result["trades"], result["equity"], result["daily_returns"]
    closed = [t for t in trades if t["status"] == "closed"]
    pnl = [t["net_pnl"] for t in closed]
    wins = [x for x in pnl if x > 0]
    losses = [x for x in pnl if x <= 0]
    equity = [row["total_equity"] for row in rows]
    n = len(rows)
    final = equity[-1]
    peak, trough, drawdown, duration, run_length, runup = -math.inf, math.inf, 0.0, 0, 0, 0.0
    intrabar = 0.0
    for row, value in zip(rows, equity):
        peak = max(peak, value)
        trough = min(trough, value)
        drawdown = min(drawdown, value / peak - 1)
        intrabar = min(intrabar, row["intrabar_worst_equity"] / peak - 1)
        run_length = run_length + 1 if value < peak else 0
        duration = max(duration, run_length)
        runup = max(runup, value / trough - 1)
    close = [float(x) for x in bars["close"]]
    total_return = final / init_cash - 1
    cagr = (final / init_cash) ** (risk.PERIODS / n) - 1
    gross_profit, gross_loss = math.fsum(wins), -math.fsum(losses)
    levels = [row["margin_level_pct"] for row in rows if row["margin_level_pct"] is not None]
    r_pct = [t["return_pct"] for t in closed]
    sd_r = math.sqrt(math.fsum((x - _mean(r_pct)) ** 2 for x in r_pct) / (len(r_pct) - 1)) if len(r_pct) > 1 else None
    open_trades = [t for t in trades if t["status"] == "open"]
    quant = {
        "annual_return": risk.annual_return(daily), "annual_volatility": risk.annual_volatility(daily),
        "calmar_ratio": risk.calmar_ratio(daily), "cumulative_return": risk.cumulative_return(daily),
        "cvar_historical": risk.cvar_historical(daily), "cvar_normal": risk.cvar_normal(daily),
        "downside_deviation": risk.downside_deviation(daily), "kurtosis": risk.kurtosis(daily),
        "limit_hit_ratio": risk.limit_hit_ratio(daily, PROFILES[profile]["daily_limit_pct"] if profile in PROFILES else risk.LIMIT), "max_drawdown": risk.max_drawdown(daily),
        "omega_ratio": risk.omega_ratio(daily), "sharpe_ratio": risk.sharpe_ratio(daily), "skew": risk.skew(daily),
        "sortino_ratio": risk.sortino_ratio(daily), "stability": risk.stability(daily), "tail_ratio": risk.tail_ratio(daily),
        "ulcer_index": risk.ulcer_index(daily), "var_cornish_fisher": risk.var_cornish_fisher(daily),
        "var_historical": risk.var_historical(daily), "var_normal": risk.var_normal(daily),
        "zero_return_ratio": risk.zero_return_ratio(daily),
    }
    return {
        "symbol": symbol, "execution_preset": execution, "profile_id": profile, "init_cash": float(init_cash),
        "final_equity": final, "net_profit": final - init_cash, "total_return_pct": total_return * 100,
        "cagr_pct": cagr * 100, "annual_volatility_pct": quant["annual_volatility"] * 100,
        "sharpe_ratio": quant["sharpe_ratio"], "sortino_ratio": quant["sortino_ratio"], "omega_ratio": quant["omega_ratio"],
        "ulcer_index": quant["ulcer_index"],
        "calmar_ratio": cagr / abs(drawdown) if drawdown else None,
        "max_drawdown_pct": drawdown * 100, "intrabar_max_drawdown_pct": intrabar * 100,
        "max_drawdown_duration_bars": float(duration), "max_runup_pct": runup * 100,
        "recovery_factor": total_return / abs(drawdown) if drawdown else None,
        "buy_hold_return_pct": (close[-1] / close[0] - 1) * 100,
        "exposure_pct": sum(1 for row in rows if row["position_qty"]) / n * 100,
        "total_trades": float(len(closed)), "winning_trades": float(len(wins)), "losing_trades": float(len(losses)),
        "win_rate_pct": len(wins) / len(closed) * 100 if closed else None,
        "gross_profit": gross_profit, "gross_loss": gross_loss,
        "profit_factor": gross_profit / gross_loss if gross_loss else None,
        "payoff_ratio": (_mean(wins) / abs(_mean(losses))) if wins and losses else None,
        "expectancy": _mean(pnl), "largest_win": max(wins) if wins else None, "largest_loss": min(losses) if losses else None,
        "sqn": math.sqrt(len(r_pct)) * _mean(r_pct) / sd_r if sd_r else None,   # on trade returns (%), not money
        "max_consecutive_wins": float(_streak([x > 0 for x in pnl], True)),
        "max_consecutive_losses": float(_streak([x > 0 for x in pnl], False)),
        "avg_holding_bars": _mean([t["holding_bars"] for t in closed]),
        "avg_bars_winning": _mean([t["holding_bars"] for t in closed if t["net_pnl"] > 0]),
        "avg_bars_losing": _mean([t["holding_bars"] for t in closed if t["net_pnl"] <= 0]),
        "avg_mfe_pct": _mean([t["mfe_pct"] for t in closed]), "avg_mae_pct": _mean([t["mae_pct"] for t in closed]),
        "total_commission": commission, "total_tax": tax, **{key: float(value) for key, value in counts.items()},
        "open_positions": float(len(open_trades)),
        "open_unrealized_pnl": math.fsum(t["net_pnl"] for t in open_trades),   # after the entry fee
        "min_margin_level_pct": min(levels) if levels else None,
        "quant_risk_metrics": quant, "trade_forensics": analyze_trades(result),
        # Cash equity account, no leverage, futures, dividends or stops in this engine.
        "max_margin_debt": 0.0, "max_margin_usage_pct": None, "margin_call_count": 0.0, "margin_warning_sessions": 0.0,
        "total_margin_interest": 0.0, "total_custody_margin_fee": 0.0, "total_cash_interest": 0.0, "total_dividends": 0.0,
        "total_swap": 0.0, "futures_expiries": 0.0, "futures_rolls": 0.0, "rebalance_count": 0.0, "stop_out_count": 0.0,
        "guard_events": [], "halted_on": None, "max_drawdown_recovery_bars": _recovery_bars(result["equity"]),
    }



def _recovery_bars(rows: Sequence[dict[str, Any]]) -> float | None:
    """Bars from the deepest drawdown's trough to the first bar whose equity is back at the
    peak before it; None when it never gets back (or there is no drawdown)."""
    equity = [row["total_equity"] for row in rows]
    peak_value, peak_at, worst, trough, trough_peak = -math.inf, 0, 0.0, None, 0
    for i, value in enumerate(equity):
        if value > peak_value:
            peak_value, peak_at = value, i
        depth = value / peak_value - 1
        if depth < worst:
            worst, trough, trough_peak = depth, i, peak_at
    if trough is None:
        return None
    back = next((i for i in range(trough, len(equity)) if equity[i] >= equity[trough_peak]), None)
    return None if back is None else float(back - trough)

# --------------------------------------------------------------------------- rule tables (ADR-042)

RULE_OPS = ("gt", "gte", "lt", "lte", "eq", "cross_above", "cross_below")
RULE_KEYS = frozenset({"entry_rules", "entry_logic", "exit_rules", "exit_logic", "short_entry_rules", "short_entry_logic",
                       "short_exit_rules", "short_exit_logic", "session_weekdays", "session_hours"})
PRICE_COLUMNS = ("open", "high", "low", "close", "volume")
CAUSALITY_CUTS = (0.5, 0.62, 0.75, 0.87, 0.95)


def _rule_columns(bars: dict[str, Sequence[Any]], features: dict[str, Sequence[Any]] | None) -> dict[str, list[float | None]]:
    """Operand columns: every numeric column of ``bars`` (lower-cased) plus ``features``."""
    out: dict[str, list[float | None]] = {}
    n = len(bars["close"])
    for key, values in bars.items():
        if key in ("time", "date") or not isinstance(values, (list, tuple)) or len(values) != n:
            continue
        try:
            out[str(key).lower()] = [None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v) for v in values]
        except (TypeError, ValueError):
            continue
    for key, values in (features or {}).items():
        if len(values) != n:
            raise ValueError(f"SSI_QUANT_RULE_FEATURE_LENGTH:{key}")
        out[str(key).lower()] = [None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v) for v in values]
    return out


def _operand(spec: Any, cols: dict[str, list[float | None]], n: int) -> list[float | None]:
    """A rule operand as a series: number, column name, or {col|ind|pattern, params, output,
    input, shift, scale, offset}. ``input`` replaces the series an indicator reads (its close
    slot, or the slots named in a mapping); ``shift`` k reads k bars back; then ×scale + offset."""
    from . import cdl, ta

    if isinstance(spec, bool):
        raise ValueError("SSI_QUANT_RULE_OPERAND")
    if isinstance(spec, (int, float)):
        return [float(spec)] * n
    if isinstance(spec, str):
        name = spec.lower()
        if name not in cols:
            raise KeyError(f"SSI_QUANT_RULE_COLUMN:{spec}")
        return list(cols[name])
    if not isinstance(spec, dict):
        raise ValueError("SSI_QUANT_RULE_OPERAND")
    if "col" in spec:
        series = _operand(str(spec["col"]), cols, n)
    elif "ind" in spec:
        data = {key: cols[key] for key in PRICE_COLUMNS if key in cols}
        source = spec.get("input", spec.get("source"))
        start = 0
        if source is not None:
            slots = source if isinstance(source, dict) and not ({"col", "ind", "pattern"} & set(source)) else {"close": source}
            for slot, value in slots.items():
                series = _operand(value, cols, n)
                # A derived input (RSI, …) starts with a warm-up gap: the indicator runs on
                # the series from its first value on, as if that were the first bar.
                start = max(start, next((i for i, v in enumerate(series) if v is not None), n))
                data = {**data, slot: series}
        data = {key: [math.nan if v is None else v for v in values[start:]] for key, values in data.items()}
        out = ta.compute(str(spec["ind"]), data, **(spec.get("params") or {})) if start < n else {}
        out = {key: [None] * start + list(values) for key, values in out.items()} or {"": [None] * n}
        wanted = spec.get("output")
        if wanted is None or "" in out:
            key = next(iter(out))
        else:
            key = wanted if wanted in out else next((k for k in out if k.startswith(f"{wanted}_")), None)
            if key is None:
                raise KeyError(f"SSI_QUANT_RULE_OUTPUT:{spec['ind']}:{wanted}")
        series = [None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v) for v in out[key]]
    elif "pattern" in spec:
        bars = {key: cols[key] for key in PRICE_COLUMNS if key in cols}
        code = str(spec["pattern"]).upper()
        code = code if code.startswith("CDL_") else f"CDL_{code}"
        if code not in cdl.PATTERNS and code not in cdl.CANDLES:
            raise KeyError(f"SSI_QUANT_RULE_PATTERN:{spec['pattern']}")
        series = [float(v) for v in cdl.pattern(code, bars)]
    else:
        raise ValueError("SSI_QUANT_RULE_OPERAND")
    k = int(spec.get("shift", 0) or 0)
    if k < 0:
        raise ValueError("SSI_QUANT_RULE_SHIFT")
    if k:
        series = [None] * min(k, n) + series[:max(n - k, 0)]
    scale, offset = float(spec.get("scale", 1.0)), float(spec.get("offset", 0.0))
    if scale != 1.0 or offset != 0.0:
        series = [None if v is None else v * scale + offset for v in series]
    return series


def _condition(rule: dict[str, Any], cols: dict[str, list[float | None]], n: int) -> list[bool]:
    op = rule.get("op")
    if op not in RULE_OPS:
        raise ValueError(f"SSI_QUANT_RULE_OP:{op}")
    a, b = _operand(rule["left"], cols, n), _operand(rule["right"], cols, n)
    out = [False] * n
    for i in range(n):
        x, y = a[i], b[i]
        if x is None or y is None:
            continue
        if op in ("cross_above", "cross_below"):
            if i == 0 or a[i - 1] is None or b[i - 1] is None:
                continue
            px, py = a[i - 1], b[i - 1]
            out[i] = (px <= py and x > y) if op == "cross_above" else (px >= py and x < y)
        else:
            out[i] = {"gt": x > y, "gte": x >= y, "lt": x < y, "lte": x <= y, "eq": x == y}[op]
    window = rule.get("within_bars")
    if window is not None:
        w = int(window)
        if w < 1:
            raise ValueError("SSI_QUANT_RULE_WITHIN_BARS")
        out = [any(out[max(0, i - w + 1):i + 1]) for i in range(n)]
    return out


def _combine(conditions: list[list[bool]], logic: Any, n: int) -> list[bool]:
    if not conditions:
        return [False] * n
    if logic in (None, "all"):
        need = len(conditions)
    elif logic == "any":
        need = 1
    elif isinstance(logic, dict) and "vote_at_least" in logic:
        need = int(logic["vote_at_least"])
    else:
        raise ValueError(f"SSI_QUANT_RULE_LOGIC:{logic}")
    return [sum(c[i] for c in conditions) >= need for i in range(n)]


def eval_rule_dsl(dsl: dict[str, Any], bars: dict[str, Sequence[Any]], *, features: dict[str, Sequence[Any]] | None = None,
                  allow_short: bool = False) -> dict[str, list[Any]]:
    """Evaluate a flat rule table (the reference's DSL) into per-bar signals.

    Each side (entry, exit, short entry, short exit) is a list of ``{left, op, right[,
    within_bars]}`` rules joined by its ``*_logic`` (``all`` by default, ``any`` or
    ``{"vote_at_least": k}``). ``cross_above``: left ≤ right on the previous bar and left > right
    now (``cross_below`` mirrored); a missing value makes the rule false on that bar.
    ``session_weekdays`` (0 = Monday) keeps entries on those days only. Short sides need
    ``allow_short``. Indicators are SSI's own (``ta.compute``), candle patterns ``cdl``."""
    unknown = set(dsl) - RULE_KEYS
    if unknown:
        raise ValueError(f"SSI_QUANT_RULE_KEYS:{sorted(unknown)}")
    if not dsl.get("entry_rules"):
        raise ValueError("SSI_QUANT_RULE_ENTRY_REQUIRED")
    if dsl.get("session_hours") is not None:
        raise ValueError("SSI_QUANT_RULE_SESSION_HOURS_NEEDS_INTRADAY")
    cols = _rule_columns(bars, features)
    n = len(bars["close"])

    def side(name: str) -> list[bool]:
        return _combine([_condition(rule, cols, n) for rule in dsl.get(f"{name}_rules") or []], dsl.get(f"{name}_logic"), n)

    entries, exits = side("entry"), side("exit")
    short_entries = side("short_entry") if allow_short else [False] * n
    short_exits = side("short_exit") if allow_short else [False] * n
    days = dsl.get("session_weekdays")
    if days is not None:
        allowed = {int(d) for d in days}
        weekday = [_day(x).weekday() for x in (bars.get("time") or bars.get("date"))]
        entries = [e and weekday[i] in allowed for i, e in enumerate(entries)]
        short_entries = [e and weekday[i] in allowed for i, e in enumerate(short_entries)]
    return {"entries": entries, "exits": exits, "short_entries": short_entries, "short_exits": short_exits,
            "tags": [None] * n, "entry_limit": [], "entry_stop": [], "exit_stop": [], "exit_tags": [],
            "position_score": [], "short_entry_limit": [], "short_entry_stop": [], "target_weights": []}


def check_rule_dsl_causality(dsl: dict[str, Any], bars: dict[str, Sequence[Any]], *, features: dict[str, Sequence[Any]] | None = None,
                             allow_short: bool = False, cuts: Sequence[int] | None = None) -> dict[str, Any]:
    """Re-evaluate the table on each prefix ``bars[:cut]``; it passes when no signal of a kept
    bar changes. Default cuts: 50, 62, 75, 87 and 95% of the bars (rounded down)."""
    n = len(bars["close"])
    points = [int(c) for c in cuts] if cuts is not None else [int(n * f) for f in CAUSALITY_CUTS]
    full = eval_rule_dsl(dsl, bars, features=features, allow_short=allow_short)
    keys = ("entries", "exits", "short_entries", "short_exits")
    mismatch: set[int] = set()
    for cut in points:
        if cut <= 0 or cut > n:
            continue
        part = eval_rule_dsl(dsl, {k: (v[:cut] if isinstance(v, (list, tuple)) and len(v) == n else v) for k, v in bars.items()},
                             features={k: v[:cut] for k, v in (features or {}).items()}, allow_short=allow_short)
        for key in keys:
            mismatch.update(i for i in range(cut) if part[key][i] != full[key][i])
    passed = not mismatch
    if passed:
        message = (f"Kiểm tra nhân quả ĐẠT: tín hiệu không đổi khi cắt bỏ dữ liệu tương lai "
                   f"({len(points)} điểm cắt, {n} phiên).")
    else:
        message = (f"Kiểm tra nhân quả KHÔNG ĐẠT: {len(mismatch)} phiên đổi tín hiệu khi cắt bỏ dữ liệu tương lai "
                   f"({len(points)} điểm cắt, {n} phiên).")
    return {"passed": passed, "mismatch_bars": sorted(mismatch), "cuts": points, "message": message}


# --------------------------------------------------------------------------- sweep and walk-forward (ADR-042)

SWEEP_METRICS = ("sharpe_ratio", "sortino_ratio", "calmar_ratio", "cagr_pct", "total_return_pct", "profit_factor",
                 "recovery_factor", "win_rate_pct", "final_equity")
PROFIT_FACTOR_CAP = 99.99
SWEEP_ROW = ("cagr_pct", "calmar_ratio", "final_equity", "max_drawdown_pct", "profit_factor", "recovery_factor",
             "sharpe_ratio", "sortino_ratio", "total_return_pct", "total_trades", "win_rate_pct")
TASK_STOPS = ("stop_loss_pct", "take_profit_pct", "trailing_stop_pct", "max_holding_bars")


def _task_signals(task: dict[str, Any], bars: dict[str, Sequence[Any]]) -> tuple[list[bool], list[bool]]:
    if any(task.get(key) is not None for key in TASK_STOPS):
        raise ValueError("SSI_QUANT_BACKTEST_STOPS_UNSUPPORTED: run has no stops yet; give entries/exits only")
    if task.get("rule_dsl") is not None:
        signals = eval_rule_dsl(task["rule_dsl"], bars)
        return signals["entries"], signals["exits"]
    if task.get("entries") is None or task.get("exits") is None:
        raise ValueError(f"SSI_QUANT_BACKTEST_TASK_SIGNALS:{task.get('param_id')}")
    return [bool(x) for x in task["entries"]], [bool(x) for x in task["exits"]]


def _slice(bars: dict[str, Sequence[Any]], start: int, stop: int) -> dict[str, Sequence[Any]]:
    n = len(bars["close"])
    return {key: (values[start:stop] if isinstance(values, (list, tuple)) and len(values) == n else values) for key, values in bars.items()}


def _row(task: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    summary = result["summary"]
    row = {"param_id": task.get("param_id"), "params": task.get("params") or {}, **{key: summary.get(key) for key in SWEEP_ROW}}
    row["sharpe_defined"] = row["sharpe_ratio"] is not None
    if row["sharpe_ratio"] is None:
        row["sharpe_ratio"] = 0.0
    if row["profit_factor"] is None and summary.get("winning_trades"):
        row["profit_factor"] = PROFIT_FACTOR_CAP   # wins and no loss: the reference's cap
    return row


def _stdev(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = math.fsum(values) / len(values)
    return math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (len(values) - 1))


def sweep(bars: dict[str, Sequence[Any]], tasks: Sequence[dict[str, Any]], *, metric: str = "sharpe_ratio",
          min_trades: int = 0, symbol: str | None = None, **config: Any) -> dict[str, Any]:
    """Run each task (``{param_id, params, entries/exits | rule_dsl}``) with ``run`` and rank.

    Rows come best ``metric`` first (an undefined Sharpe ranks last and shows 0 with
    ``sharpe_defined`` false); rows with fewer than ``min_trades`` closed trades last. A row
    with winning trades and no loss shows ``profit_factor`` 99.99.
    ``deflated_sharpe_ratio`` is that of the best row's daily returns with N = number of tasks
    and the trials' Sharpe spread = sample standard deviation of the rows' annual Sharpe."""
    if metric not in SWEEP_METRICS:
        raise ValueError(f"SSI_QUANT_SWEEP_METRIC:{metric}; one of {', '.join(SWEEP_METRICS)}")
    if not tasks:
        raise ValueError("SSI_QUANT_SWEEP_NO_TASKS")
    results = []
    for task in tasks:
        entries, exits = _task_signals(task, bars)
        result = run(bars, entries, exits, symbol=symbol, **config)
        results.append((_row(task, result), result))

    def key(item: tuple[dict[str, Any], dict[str, Any]]) -> tuple[int, float]:
        row = item[0]
        value = row.get(metric)
        if metric == "sharpe_ratio" and not row["sharpe_defined"]:
            value = None
        return (0 if (row["total_trades"] or 0) >= min_trades else 1, -(value if value is not None else -math.inf))

    ranked = sorted(results, key=key)
    best_row, best = ranked[0]
    sharpes = [row["sharpe_ratio"] for row, _ in results]
    return {
        "metric": metric, "num_trials": float(len(tasks)), "rows": [row for row, _ in ranked],
        "best_param_id": best_row["param_id"], "best_params": best_row["params"], "best_metric_value": best_row.get(metric),
        "best_sharpe": best_row["sharpe_ratio"],
        "deflated_sharpe_ratio": deflated_sharpe_ratio(best["daily_returns"], num_trials=len(tasks), trial_sharpe_std=_stdev(sharpes)),
    }


def _liquidated(result: dict[str, Any], fee: float, execution: str) -> tuple[float, float]:
    """Return (%) and annual Sharpe as if the open position were sold at the last close,
    paying the fee and the sell tax."""
    rows = result["equity"]
    equity = [row["total_equity"] for row in rows]
    last = rows[-1]
    equity[-1] -= last["position_qty"] * last["close_price"] * (fee + EXECUTION[execution]["sell_tax"])
    daily = [0.0] + [equity[i] / equity[i - 1] - 1 for i in range(1, len(equity))]
    sharpe = risk.sharpe_ratio(daily)
    return (equity[-1] / result["summary"]["init_cash"] - 1) * 100, (sharpe if sharpe is not None else 0.0)


def walk_forward(bars: dict[str, Sequence[Any]], tasks: Sequence[dict[str, Any]], *, train_bars: int = 252, test_bars: int = 63,
                 symbol: str | None = None, **config: Any) -> dict[str, Any]:
    """Rolling walk-forward: windows step by ``test_bars``; in each, every task runs on the
    ``train_bars`` window and the best by Sharpe (``run`` summary; a window without a defined
    Sharpe ranks last, reported as 0) runs on the next ``test_bars``.
    Signals are cut to the window, not recomputed. Out-of-sample return and Sharpe treat a
    position still open at the window end as sold at its last close (fee and sell tax); an
    undefined Sharpe counts as 0. ``stitched_oos_return_pct`` compounds the folds;
    ``walk_forward_efficiency`` = (mean OOS return / test_bars) / (mean IS return / train_bars);
    ``overfit_warning`` when it is below 0.5 or undefined (threshold not pinned by the golden)."""
    n = len(bars["close"])
    if train_bars < 2 or test_bars < 2 or train_bars + test_bars > n:
        raise ValueError("SSI_QUANT_WALK_FORWARD_WINDOWS")
    signals = [(task, *_task_signals(task, bars)) for task in tasks]
    dates = [str(x)[:10] for x in (bars.get("time") or bars.get("date"))]
    fee = float(config.get("fee", 0.0015))
    execution = str(config.get("execution", "vn_realistic"))
    folds = []
    start = 0
    while start + train_bars + test_bars <= n:
        a, b, z = start, start + train_bars, start + train_bars + test_bars
        best = None
        for task, entries, exits in signals:
            summary = run(_slice(bars, a, b), entries[a:b], exits[a:b], symbol=symbol, **config)["summary"]
            sharpe = summary["sharpe_ratio"] if summary["sharpe_ratio"] is not None else -math.inf
            if best is None or sharpe > best[1]:
                best = (task, sharpe, summary["total_return_pct"], entries, exits)
        task, is_sharpe, is_return, entries, exits = best
        is_sharpe = is_sharpe if math.isfinite(is_sharpe) else 0.0
        oos_return, oos_sharpe = _liquidated(run(_slice(bars, b, z), entries[b:z], exits[b:z], symbol=symbol, **config), fee, execution)
        folds.append({
            "fold_index": float(len(folds)), "best_param_id": task.get("param_id"),
            "train_start_date": dates[a], "train_end_date": dates[b - 1], "test_start_date": dates[b], "test_end_date": dates[z - 1],
            "in_sample_return_pct": is_return, "in_sample_sharpe": is_sharpe,
            "out_of_sample_return_pct": oos_return, "out_of_sample_sharpe": oos_sharpe,
        })
        start += test_bars
    if not folds:
        raise ValueError("SSI_QUANT_WALK_FORWARD_WINDOWS")
    mean_is = math.fsum(f["in_sample_return_pct"] for f in folds) / len(folds)
    mean_oos = math.fsum(f["out_of_sample_return_pct"] for f in folds) / len(folds)
    wfe = (mean_oos / test_bars) / (mean_is / train_bars) if mean_is else None
    stitched = (math.prod(1 + f["out_of_sample_return_pct"] / 100 for f in folds) - 1) * 100
    return {"folds": folds, "stitched_oos_return_pct": stitched, "walk_forward_efficiency": wfe,
            "overfit_warning": wfe is None or wfe < 0.5, "untested_bars": float(n - (train_bars + len(folds) * test_bars))}


# --------------------------------------------------------------------------- portfolio (ADR-042)


def _asset_state(asset: dict[str, Any], weight: float, union_at: dict[str, int], rules: dict[str, Any], profile: str,
                 price_unit: str) -> dict[str, Any]:
    bars = asset.get("bars", asset.get("data"))
    if bars is None:
        raise ValueError("SSI_QUANT_PORTFOLIO_ASSET_BARS")
    if asset.get("rule_dsl") is not None:
        signals = eval_rule_dsl(asset["rule_dsl"], bars)
        entries, exits = signals["entries"], signals["exits"]
    elif asset.get("entries") is not None and asset.get("exits") is not None:
        entries, exits = [bool(x) for x in asset["entries"]], [bool(x) for x in asset["exits"]]
    else:
        raise ValueError(f"SSI_QUANT_PORTFOLIO_ASSET_SIGNALS:{asset.get('symbol')}")
    k = price_scale(bars["close"], price_unit) if rules["ticks"] else 1.0
    o, h, l, c = ([float(x) * k for x in bars[column]] for column in ("open", "high", "low", "close"))
    dates = [str(x)[:10] for x in (bars.get("time") or bars.get("date"))]
    locks = {e["bar_index"]: e["kind"] for e in limit_events(bars, profile, price_unit=price_unit)} if rules["ticks"] else {}
    return {"symbol": asset.get("symbol"), "entries": entries, "exits": exits, "o": o, "h": h, "l": l, "c": c, "dates": dates,
            "locks": locks, "own": {union_at[d]: j for j, d in enumerate(dates)}, "weight": weight,
            "score": asset.get("position_score"), "position": None, "pending": [], "last": None}


def run_portfolio(assets: Sequence[dict[str, Any]], *, init_cash: float = 100_000_000.0, fee: float = 0.0015,
                  execution: str = "vn_realistic", profile: str = "vn_hose", price_unit: str = "auto", symbol: str = "PORTFOLIO",
                  max_open_positions: int | None = None, rebalance: dict[str, Any] | None = None,
                  rotational: dict[str, Any] | None = None) -> dict[str, Any]:
    """Several symbols on one shared cash account, each driven by its own signals.

    Each asset is ``{symbol, bars (or data), entries/exits | rule_dsl[, weight][, position_score]}``.
    The run uses the union of the assets' dates; a symbol fills only on its own sessions and is
    marked at its last close in between. Order rules are those of ``run`` (next open, ticks,
    band, lots, fee, sell tax, T+2.5), with:

    - size: ``weight`` × equity at the previous close (weights are absolute shares; default
      1/N, or 1/``max_open_positions``); when the entries of one open want more than the
      free cash, every target is scaled by cash / wanted;
    - ``max_open_positions``: entries ranked by ``position_score`` on the signal bar (highest
      first, missing last) fill the free slots;
    - a sale refused by T+2 waits for the T+2 close, and the symbol may open a new position
      meanwhile when an entry signal comes without an exit signal;
    - exits are processed by symbol name; ``trades`` list closed trades by exit date, then
      symbol, then the open ones.

    ``rebalance`` and ``rotational`` (signal-free target weights) are captured in the golden
    answers but not built yet: they raise ``SSI_QUANT_PORTFOLIO_REBALANCE_PENDING``."""
    if rebalance is not None or rotational is not None:
        raise ValueError("SSI_QUANT_PORTFOLIO_REBALANCE_PENDING: rebalance/rotational are not built yet (ADR-042)")
    if not assets:
        raise ValueError("SSI_QUANT_PORTFOLIO_NO_ASSETS")
    rules = EXECUTION[execution]
    if not rules["ticks"]:
        profile = "frictionless"
    given = [a.get("weight") is not None for a in assets]
    if any(given) and not all(given):
        raise ValueError("SSI_QUANT_PORTFOLIO_WEIGHTS: give weight on every asset or on none")
    if all(given) and math.fsum(float(a["weight"]) for a in assets) > 1 + 1e-9:
        raise ValueError("SSI_QUANT_PORTFOLIO_WEIGHTS: weights sum above 1")
    union = sorted({str(d)[:10] for a in assets for d in (a.get("bars", a.get("data")) or {}).get("time")
                    or (a.get("bars", a.get("data")) or {}).get("date") or []})
    union_at = {d: u for u, d in enumerate(union)}
    n = len(union)
    default = 1.0 / (max_open_positions or len(assets))
    states = [_asset_state(a, float(a["weight"]) if all(given) else default, union_at, rules, profile, price_unit) for a in assets]
    by_name = sorted(states, key=lambda s: str(s["symbol"]))
    cash, receivable = float(init_cash), []
    trades: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    counts = {"t2_blocked_sells": 0, "insufficient_cash_entries": 0, "limit_up_blocked_buys": 0, "limit_down_blocked_sells": 0}
    costs = {"commission": 0.0, "tax": 0.0}
    peak, previous = -math.inf, float(init_cash)

    def close(state: dict[str, Any], position: dict[str, Any], u: int, j: int, price: float, reason: str) -> None:
        nonlocal cash
        gross = price * position["qty"]
        exit_fee, exit_tax = gross * fee, gross * rules["sell_tax"]
        if rules["settlement"]:
            receivable.append([u + SETTLE_BARS, gross - exit_fee - exit_tax])
        else:
            cash += gross - exit_fee - exit_tax
        costs["commission"] += exit_fee
        costs["tax"] += exit_tax
        trades.append(_trade(position, j, price, exit_fee, exit_tax, reason, state["h"], state["l"], state["dates"], state["symbol"]))

    for u in range(n):
        for item in [x for x in receivable if x[0] <= u]:
            cash += item[1]
            receivable.remove(item)
        for s in by_name:   # exits at the open
            j = s["own"].get(u)
            if j is None:
                continue
            counts["t2_blocked_sells"] += len(s["pending"])
            position = s["position"]
            if position is None or j == 0 or not s["exits"][j - 1]:
                continue
            if rules["settlement"] and j < position["bar"] + SETTLE_BARS:
                counts["t2_blocked_sells"] += 1
                s["pending"].append(position)
                s["position"] = None
            elif s["locks"].get(j) == "floor_lock":
                counts["limit_down_blocked_sells"] += 1
            else:
                close(s, position, u, j, _fill(s["o"][j], s["c"][j - 1], profile, False) if rules["ticks"] else s["o"][j], "signal_exit")
                s["position"] = None
        candidates = []
        for s in states:   # entries at the open
            j = s["own"].get(u)
            if j is None or j == 0 or s["position"] is not None or not s["entries"][j - 1]:
                continue
            if s["pending"] and s["exits"][j - 1]:
                continue
            candidates.append((s, j))
        if max_open_positions is not None:
            def rank(item: tuple[dict[str, Any], int]) -> tuple[int, float]:
                score = item[0]["score"]
                value = score[item[1] - 1] if score is not None else None
                return (0, -float(value)) if value is not None and value == value else (1, 0.0)
            candidates.sort(key=rank)
            held = sum(1 for s in states if s["position"] is not None)
            candidates = candidates[:max(0, max_open_positions - held)]
        live = []
        for s, j in candidates:
            if s["locks"].get(j) == "ceiling_lock":
                counts["limit_up_blocked_buys"] += 1
            else:
                live.append((s, j))
        wanted = math.fsum(s["weight"] * previous for s, _ in live)
        scale = min(1.0, cash / wanted) if wanted > 0 else 0.0
        for s, j in live:
            price = _fill(s["o"][j], s["c"][j - 1], profile, True) if rules["ticks"] else s["o"][j]
            qty = math.floor(min(s["weight"] * previous * scale, cash) / (price * (1 + fee)) / rules["lot"]) * rules["lot"]
            if qty <= 0:
                counts["insufficient_cash_entries"] += 1
                continue
            entry_fee = price * qty * fee
            cash -= price * qty + entry_fee
            costs["commission"] += entry_fee
            s["position"] = {"bar": j, "price": price, "qty": qty, "fee": entry_fee, "equity": previous}
        for s in by_name:   # sales held by T+2 fill at the T+2 close
            j = s["own"].get(u)
            if j is None:
                continue
            for position in list(s["pending"]):
                if j == position["bar"] + SETTLE_BARS - 1:
                    close(s, position, u, j, _fill(s["c"][j], s["c"][j - 1] if j else None, profile, False), "signal_exit_delayed_by_settlement")
                    s["pending"].remove(position)
                else:
                    counts["t2_blocked_sells"] += 1
        owed = math.fsum(x[1] for x in receivable)
        market = worst = used = qty_all = unsettled = 0.0
        for s in states:
            j = s["own"].get(u)
            if j is not None:
                s["last"] = j
            for position in ([s["position"]] if s["position"] else []) + s["pending"]:
                last, qty = s["last"], position["qty"]
                market += qty * s["c"][last]
                worst += qty * (s["l"][j] if j is not None else s["c"][last])
                used += position["price"] * qty
                qty_all += qty
                if rules["settlement"] and last < position["bar"] + SETTLE_BARS:
                    unsettled += qty
        total = cash + owed + market
        peak = max(peak, total)
        rows.append({
            "bar_index": u, "date": union[u], "cash_available": cash, "cash_receivable": owed, "position_qty": qty_all,
            "unsettled_qty": unsettled, "close_price": 0.0, "market_value": market, "total_equity": total,
            "intrabar_worst_equity": cash + owed + worst, "drawdown_pct": (total / peak - 1) * 100, "used_margin": used,
            "margin_level_pct": total / used * 100 if used else None, "deposit_load_pct": used / total * 100 if used else 0.0,
        })
        previous = total
    closed = sorted(trades, key=lambda t: (t["exit_date"], str(t["symbol"])))
    still_open = []
    for s in states:
        for position in ([s["position"]] if s["position"] else []) + s["pending"]:
            trade = _trade(position, s["last"], s["c"][s["last"]], 0.0, 0.0, "open", s["h"], s["l"], s["dates"], s["symbol"])
            trade["status"] = "open"
            trade.update({key: None for key in OPEN_TRADE_EMPTY})
            still_open.append(trade)
    equity = [row["total_equity"] for row in rows]
    result = {"trades": closed + still_open, "equity": rows,
              "daily_returns": [0.0] + [equity[i] / equity[i - 1] - 1 for i in range(1, n)]}
    result["summary"] = _summary(result, {"close": [1.0]}, init_cash, costs["commission"], costs["tax"], counts, execution, profile, symbol)
    result["summary"]["buy_hold_return_pct"] = None
    result["summary"]["warnings"] = []
    return result
