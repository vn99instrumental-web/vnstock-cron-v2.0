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


def run(bars: dict[str, Sequence[Any]], entries: Sequence[bool], exits: Sequence[bool], *, init_cash: float = 100_000_000.0,
        fee: float = 0.0015, execution: str = "vn_realistic", profile: str = "vn_hose", price_unit: str = "auto",
        symbol: str | None = None) -> dict[str, Any]:
    """Long-only, all-in backtest of entry/exit signals (signal on a bar's close, order at the
    next open). Returns ``trades``, ``equity`` rows, ``daily_returns`` and ``summary``.

    vn_realistic: buy price = next open rounded UP to the tick, sell price rounded DOWN;
    quantity = cash / (price·(1+fee)) in whole lots; fee on both sides, sell tax on sales; a
    sale's cash arrives 3 bars later; shares bought on bar T cannot be sold before bar T+2,
    so an exit due earlier is filled at the T+2 close (``signal_exit_delayed_by_settlement``);
    an entry that cash on hand cannot pay for one lot is dropped (``insufficient_cash_entries``).
    A buy on a ceiling-locked session and a sale on a floor-locked one are refused (the golden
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
                    close_position(i, _round_tick(o[i], profile, False) if rules["ticks"] else o[i], "signal_exit")
            if delayed and position is not None and i == position["bar"] + SETTLE_BARS - 1:
                close_position(i, _round_tick(c[i], profile, False), "signal_exit_delayed_by_settlement")
                delayed = False
        elif i > 0 and entries[i - 1]:
            if locks.get(i) == "ceiling_lock":
                counts["limit_up_blocked_buys"] += 1
            else:
                price = _round_tick(o[i], profile, True) if rules["ticks"] else o[i]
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
        "limit_hit_ratio": risk.limit_hit_ratio(daily), "max_drawdown": risk.max_drawdown(daily),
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
        "open_unrealized_pnl": math.fsum(t["gross_pnl"] for t in open_trades),
        "min_margin_level_pct": min(levels) if levels else None,
        "quant_risk_metrics": quant, "trade_forensics": analyze_trades(result),
        # Cash equity account, no leverage, futures, dividends or stops in this engine.
        "max_margin_debt": 0.0, "max_margin_usage_pct": None, "margin_call_count": 0.0, "margin_warning_sessions": 0.0,
        "total_margin_interest": 0.0, "total_custody_margin_fee": 0.0, "total_cash_interest": 0.0, "total_dividends": 0.0,
        "total_swap": 0.0, "futures_expiries": 0.0, "futures_rolls": 0.0, "rebalance_count": 0.0, "stop_out_count": 0.0,
        "guard_events": [], "halted_on": None, "max_drawdown_recovery_bars": None,
    }
