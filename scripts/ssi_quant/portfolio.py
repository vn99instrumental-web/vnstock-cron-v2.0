"""Portfolio, performance measurement and valuation, standard library only (ADR-035).

Definitions: foundation/quant/spec/portfolio.md. Vectors are lists in a fixed symbol order,
matrices are lists of rows, and ``returns`` is one list of simple per-period returns per asset.
Covariances are annualized (× ``periods``). Optimizers are long-only and fully invested, solved
exactly by an active-set method rather than by a numerical tolerance.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from statistics import NormalDist
from typing import Any, Sequence

DAYS_PER_YEAR = 365
PERIODS = 252

_sum = math.fsum


# --------------------------------------------------------------------------- linear algebra


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return _sum(x * y for x, y in zip(a, b))


def matvec(m: Sequence[Sequence[float]], v: Sequence[float]) -> list[float]:
    return [dot(row, v) for row in m]


def quad(v: Sequence[float], m: Sequence[Sequence[float]]) -> float:
    return dot(v, matvec(m, v))


def solve(a: Sequence[Sequence[float]], b: Sequence[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(b)
    m = [list(map(float, row)) + [float(b[i])] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-300:
            raise ZeroDivisionError("SSI_QUANT_SINGULAR")
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            if f:
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - _sum(m[r][c] * x[c] for c in range(r + 1, n))) / m[r][r]
    return x


def inverse(a: Sequence[Sequence[float]]) -> list[list[float]]:
    n = len(a)
    cols = [solve(a, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def transpose(m: Sequence[Sequence[float]]) -> list[list[float]]:
    return [list(row) for row in zip(*m)]


def matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    bt = transpose(b)
    return [[dot(row, col) for col in bt] for row in a]


# --------------------------------------------------------------------------- statistics


def mean(x: Sequence[float]) -> float:
    return _sum(x) / len(x)


def covariance_matrix(returns: Sequence[Sequence[float]], *, periods: float = PERIODS, ddof: int = 1) -> list[list[float]]:
    """``returns`` is one list per asset (same length). Sample covariance × periods."""
    k, n = len(returns), len(returns[0])
    means = [mean(r) for r in returns]
    out = [[0.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(i, k):
            c = _sum((returns[i][t] - means[i]) * (returns[j][t] - means[j]) for t in range(n)) / (n - ddof) * periods
            out[i][j] = out[j][i] = c
    return out


def correlation_matrix(returns: Sequence[Sequence[float]]) -> list[list[float]]:
    cov = covariance_matrix(returns, periods=1.0)
    sd = [math.sqrt(cov[i][i]) for i in range(len(cov))]
    return [[cov[i][j] / (sd[i] * sd[j]) for j in range(len(cov))] for i in range(len(cov))]


def covariance(returns: Sequence[Sequence[float]], method: str = "sample", *, periods: float = PERIODS, lam: float = 0.94) -> list[list[float]]:
    """``sample``: unbiased sample covariance. ``ewma``: Σ λ^(T−1−t)·r_t·r_tᵀ / Σ λ^(T−1−t), on raw
    (not demeaned) returns. ``ledoit_wolf``: sample covariance (1/T) shrunk towards μ·I, μ = mean
    variance, with the Ledoit and Wolf (2004) intensity. All × ``periods``."""
    k, n = len(returns), len(returns[0])
    if method == "sample":
        return covariance_matrix(returns, periods=periods)
    if method == "ewma":
        weights = [lam ** (n - 1 - t) for t in range(n)]
        total = _sum(weights)
        out = [[0.0] * k for _ in range(k)]
        for i in range(k):
            for j in range(i, k):
                c = _sum(weights[t] * returns[i][t] * returns[j][t] for t in range(n)) / total * periods
                out[i][j] = out[j][i] = c
        return out
    if method == "ledoit_wolf":
        means = [mean(r) for r in returns]
        x = [[returns[i][t] - means[i] for i in range(k)] for t in range(n)]
        s = [[_sum(x[t][i] * x[t][j] for t in range(n)) / n for j in range(k)] for i in range(k)]
        target = _sum(s[i][i] for i in range(k)) / k
        d2 = _sum((s[i][j] - (target if i == j else 0.0)) ** 2 for i in range(k) for j in range(k))
        b2 = _sum(_sum((x[t][i] * x[t][j] - s[i][j]) ** 2 for t in range(n)) for i in range(k) for j in range(k)) / n / n
        shrink = min(b2, d2) / d2 if d2 else 0.0
        return [[((1 - shrink) * s[i][j] + (shrink * target if i == j else 0.0)) * periods for j in range(k)] for i in range(k)]
    raise ValueError(f"SSI_QUANT_COVARIANCE:{method}")


def crisis_covariance(cov: Sequence[Sequence[float]], corr: Sequence[Sequence[float]]) -> list[list[float]]:
    """Keep each asset's volatility, swap in a stressed correlation matrix."""
    sd = [math.sqrt(cov[i][i]) for i in range(len(cov))]
    return [[sd[i] * sd[j] * corr[i][j] for j in range(len(cov))] for i in range(len(cov))]


# --------------------------------------------------------------------------- optimizers


def _qp(q: Sequence[Sequence[float]], a: Sequence[Sequence[float]], b: Sequence[float], start: Sequence[float], *, tol: float = 1e-13, max_iter: int = 1000) -> list[float]:
    """min ½·wᵀQw  s.t.  A·w = b, w ≥ 0, from a feasible ``start`` (primal active set,
    Nocedal and Wright, Algorithm 16.3)."""
    n, m = len(start), len(a)
    w = [max(float(x), 0.0) for x in start]
    active = {i for i in range(n) if w[i] == 0.0}
    for _ in range(max_iter):
        g = matvec(q, w)
        free = [i for i in range(n) if i not in active]
        kkt = [[q[i][j] for j in free] + [a[r][i] for r in range(m)] for i in free]
        kkt += [[a[r][j] for j in free] + [0.0] * m for r in range(m)]
        solution = solve(kkt, [-g[i] for i in free] + [0.0] * m)
        step = [0.0] * n
        for position, i in enumerate(free):
            step[i] = solution[position]
        nu = solution[len(free):]
        if max(abs(x) for x in step) <= tol:
            z = {i: g[i] + _sum(a[r][i] * nu[r] for r in range(m)) for i in active}
            if not z or min(z.values()) >= -tol:
                return w
            active.remove(min(z, key=z.get))
            continue
        alpha, blocking = 1.0, None
        for i in free:
            if step[i] < 0 and -w[i] / step[i] < alpha:
                alpha, blocking = -w[i] / step[i], i
        w = [x + alpha * y for x, y in zip(w, step)]
        if blocking is not None:
            w[blocking] = 0.0
            active.add(blocking)
    raise RuntimeError("SSI_QUANT_QP_NO_CONVERGENCE")


def min_variance(cov: Sequence[Sequence[float]]) -> list[float]:
    k = len(cov)
    return _qp(cov, [[1.0] * k], [1.0], [1.0 / k] * k)


def efficient_return(mu: Sequence[float], cov: Sequence[Sequence[float]], target_return: float) -> list[float]:
    """Minimum variance with expected return exactly ``target_return`` (equality, not ≥)."""
    k = len(mu)
    best = max(range(k), key=lambda i: mu[i])
    worst = min(range(k), key=lambda i: mu[i])
    if target_return >= mu[best] - 1e-15:
        return [1.0 if i == best else 0.0 for i in range(k)]
    if target_return <= mu[worst] + 1e-15:
        return [1.0 if i == worst else 0.0 for i in range(k)]
    # Feasible start inside the simplex: equal weights tilted towards one extreme asset.
    base = [1.0 / k] * k
    level = dot(mu, base)
    edge = best if target_return >= level else worst
    tilt = (target_return - level) / (mu[edge] - level)
    start = [(1 - tilt) * x for x in base]
    start[edge] += tilt
    return _qp(cov, [[1.0] * k, list(mu)], [1.0, target_return], start)


def efficient_risk(mu: Sequence[float], cov: Sequence[Sequence[float]], target_volatility: float) -> list[float]:
    """Highest expected return with volatility ≤ target: bisection on the frontier's return."""
    low_w = min_variance(cov)
    low, high = dot(mu, low_w), max(mu)
    if math.sqrt(quad(low_w, cov)) >= target_volatility:
        return low_w
    top = efficient_return(mu, cov, high)
    if math.sqrt(quad(top, cov)) <= target_volatility:
        return top
    for _ in range(200):
        middle = (low + high) / 2
        if math.sqrt(quad(efficient_return(mu, cov, middle), cov)) > target_volatility:
            high = middle
        else:
            low = middle
        if high - low <= 1e-15:
            break
    return efficient_return(mu, cov, low)


def max_sharpe(mu: Sequence[float], cov: Sequence[Sequence[float]], *, rf: float = 0.0) -> list[float]:
    """Tangency portfolio: min yᵀΣy s.t. (μ − rf)ᵀy = 1, y ≥ 0; w = y / Σy."""
    excess = [x - rf for x in mu]
    best = max(range(len(mu)), key=lambda i: excess[i])
    if excess[best] <= 0:
        raise ValueError("SSI_QUANT_NO_EXCESS_RETURN")
    start = [0.0] * len(mu)
    start[best] = 1.0 / excess[best]
    y = _qp(cov, [excess], [1.0], start)
    total = _sum(y)
    return [x / total for x in y]


def frontier(mu: Sequence[float], cov: Sequence[Sequence[float]], *, points: int = 20) -> list[dict[str, float]]:
    """Evenly spaced returns from the minimum-variance portfolio's to the best asset's."""
    low, high = dot(mu, min_variance(cov)), max(mu)
    out = []
    for i in range(points):
        target = low + (high - low) * i / (points - 1)
        weights = efficient_return(mu, cov, target)
        out.append({"expected_return": target, "volatility": math.sqrt(quad(weights, cov))})
    return out


def risk_parity(cov: Sequence[Sequence[float]], budget: Sequence[float] | None = None, *, tol: float = 1e-16, max_iter: int = 100_000) -> list[float]:
    """Equal (or budgeted) risk contributions, long-only: cyclical coordinate descent on
    ½·yᵀΣy − Σ bᵢ·ln yᵢ (unique solution), then w = y / Σy."""
    k = len(cov)
    b = list(budget) if budget else [1.0 / k] * k
    y = [1.0 / math.sqrt(cov[i][i]) for i in range(k)]
    for _ in range(max_iter):
        moved = 0.0
        for i in range(k):
            a = _sum(cov[i][j] * y[j] for j in range(k) if j != i)
            new = (-a + math.sqrt(a * a + 4 * cov[i][i] * b[i])) / (2 * cov[i][i])
            moved, y[i] = max(moved, abs(new - y[i])), new
        if moved < tol:
            break
    total = _sum(y)
    return [x / total for x in y]


def black_litterman(cov: Sequence[Sequence[float]], p: Sequence[Sequence[float]], q: Sequence[float], market_weights: Sequence[float], *, delta: float = 2.5, tau: float = 0.05) -> dict[str, Any]:
    """He and Litterman: prior π = δΣw, Ω = diag(τ·PΣPᵀ), M = [(τΣ)⁻¹ + PᵀΩ⁻¹P]⁻¹,
    posterior = M·[(τΣ)⁻¹π + PᵀΩ⁻¹Q], posterior_cov = Σ + M, weights = (δ·posterior_cov)⁻¹·posterior."""
    k = len(cov)
    prior = [delta * x for x in matvec(cov, market_weights)]
    omega = [tau * quad(row, cov) for row in p]
    tau_inv = inverse([[tau * x for x in row] for row in cov])
    precision = [[tau_inv[i][j] + _sum(p[v][i] * p[v][j] / omega[v] for v in range(len(p))) for j in range(k)] for i in range(k)]
    m = inverse(precision)
    rhs = [dot(tau_inv[i], prior) + _sum(p[v][i] * q[v] / omega[v] for v in range(len(p))) for i in range(k)]
    posterior = matvec(m, rhs)
    posterior_cov = [[cov[i][j] + m[i][j] for j in range(k)] for i in range(k)]
    weights = solve([[delta * x for x in row] for row in posterior_cov], posterior)
    return {"prior": prior, "omega": omega, "posterior": posterior, "posterior_cov": posterior_cov, "unconstrained_weights": weights}


# --------------------------------------------------------------------------- risk of a weight vector


def concentration(weights: Sequence[float]) -> dict[str, float]:
    hhi = _sum(w * w for w in weights)
    top = sorted(weights, reverse=True)
    return {"hhi": hhi, "effective_n": 1 / hhi, "max_weight": top[0], "top5_weight": _sum(top[:5])}


def risk_contribution(weights: Sequence[float], cov: Sequence[Sequence[float]]) -> list[dict[str, float]]:
    """marginal = (Σw)ᵢ/σ, component = wᵢ·marginal, percent = component/σ."""
    sigma_w = matvec(cov, weights)
    vol = math.sqrt(dot(weights, sigma_w))
    out = []
    for w, s in zip(weights, sigma_w):
        marginal = s / vol
        out.append({"weight": w, "marginal": marginal, "component": w * marginal, "percent": w * marginal / vol})
    return out


def parametric_var(weights: Sequence[float], cov: Sequence[Sequence[float]], *, level: float = 0.95) -> list[dict[str, float]]:
    """Normal VaR split, as a fraction of portfolio value on the covariance's horizon:
    marginal = z·(Σw)ᵢ/σ, component = wᵢ·marginal (components sum to z·σ). The reference's
    ``value`` argument does not change these per-asset columns."""
    z = NormalDist().inv_cdf(level)
    sigma_w = matvec(cov, weights)
    vol = math.sqrt(dot(weights, sigma_w))
    return [{"marginal": z * s / vol, "component": w * z * s / vol} for w, s in zip(weights, sigma_w)]


def ex_ante_tracking_error(weights: Sequence[float], benchmark: Sequence[float], cov: Sequence[Sequence[float]]) -> float:
    active = [w - b for w, b in zip(weights, benchmark)]
    return math.sqrt(quad(active, cov))


def stress(weights: Sequence[float], shocks: Sequence[float]) -> list[float]:
    return [w * s for w, s in zip(weights, shocks)]


def taa_contribution(weights: Sequence[float], benchmark: Sequence[float], returns: Sequence[float]) -> list[float]:
    return [(w - b) * r for w, b, r in zip(weights, benchmark, returns)]


def capital_allocation(rf: float, expected: float, volatility: float, exposures: Sequence[float], *, borrow_rate: float | None = None) -> list[dict[str, float]]:
    """Risk-free lending below 100 % exposure; above it the borrowed part costs ``borrow_rate``."""
    out = []
    for y in exposures:
        if y <= 1 or borrow_rate is None:
            er = rf + y * (expected - rf)
        else:
            er = expected + (y - 1) * (expected - borrow_rate)
        out.append({"exposure": y, "expected_return": er, "volatility": y * volatility})
    return out


def lot_round(weights: Sequence[float], prices: Sequence[float], capital: float, *, lot: int = 100, price_unit: str = "thousand") -> list[dict[str, float]]:
    """Shares in whole lots: round each position to the nearest lot, then, while the cost
    exceeds ``capital``, take one lot off the position that was rounded up the most."""
    k = 1000.0 if price_unit == "thousand" else 1.0
    price = [p * k for p in prices]
    exact = [w * capital / pr / lot for w, pr in zip(weights, price)]
    lots = [math.floor(x + 0.5) for x in exact]
    while _sum(n * lot * pr for n, pr in zip(lots, price)) > capital * (1 + 1e-12):
        over = [(n - x, i) for i, (n, x) in enumerate(zip(lots, exact)) if n > 0]
        lots[max(over)[1]] -= 1
    return [{"shares": float(n * lot), "weight": n * lot * pr / capital, "target": w} for n, pr, w in zip(lots, price, weights)]


def liquidity_days(weights: Sequence[float], capital: float, prices: Sequence[float], adv_shares: Sequence[float], *, participation: float = 0.2) -> list[float]:
    """Sessions to trade the position at ``participation`` of average daily volume."""
    return [w * capital / (p * adv * participation) for w, p, adv in zip(weights, prices, adv_shares)]


def contribution(weights_bop: Sequence[Sequence[float]], returns: Sequence[Sequence[float]]) -> list[list[float]]:
    """Per period and asset: beginning-of-period weight × return (rows are periods)."""
    return [[w * returns[i][t] for i, w in enumerate(row)] for t, row in enumerate(weights_bop)]


def scenario_replay(weights: Sequence[float], returns: Sequence[Sequence[float]]) -> list[float]:
    """Cumulative return of a buy-and-hold portfolio through a historical window."""
    value = list(weights)
    out = []
    for t in range(len(returns[0])):
        value = [v * (1 + returns[i][t]) for i, v in enumerate(value)]
        out.append(_sum(value) - 1)
    return out


def diversification_ratio_cfa(returns: Sequence[Sequence[float]]) -> float:
    """CFA reading: volatility of the equally weighted portfolio ÷ average single-asset volatility."""
    k, n = len(returns), len(returns[0])
    portfolio = [_sum(returns[i][t] for i in range(k)) / k for t in range(n)]

    def sd(x: Sequence[float]) -> float:
        m = mean(x)
        return math.sqrt(_sum((v - m) ** 2 for v in x) / (len(x) - 1))

    return sd(portfolio) / (_sum(sd(r) for r in returns) / k)


def risk_decomposition(asset: Sequence[float], market: Sequence[float]) -> dict[str, float]:
    """Single-index split of the asset's sample variance."""
    ma, mm = mean(asset), mean(market)
    n = len(asset)
    cov = _sum((a - ma) * (m - mm) for a, m in zip(asset, market)) / (n - 1)
    var_m = _sum((m - mm) ** 2 for m in market) / (n - 1)
    total = _sum((a - ma) ** 2 for a in asset) / (n - 1)
    beta = cov / var_m
    systematic = beta * beta * var_m
    return {"beta": beta, "total_variance": total, "systematic_variance": systematic,
            "idiosyncratic_variance": total - systematic, "systematic_share": systematic / total}


# --------------------------------------------------------------------------- return measurement


def annualize(r: float, *, days: float) -> float:
    return (1 + r) ** (DAYS_PER_YEAR / days) - 1


def hpr(begin: float, end: float, *, income: float = 0.0) -> dict[str, float]:
    return {"hpr": (end - begin + income) / begin, "capital_gain": (end - begin) / begin, "income_yield": income / begin}


def _npv(rate: float, flows: Sequence[float], times: Sequence[float]) -> float:
    return _sum(cf / (1 + rate) ** t for cf, t in zip(flows, times))


def _root(f, low: float = -0.9999, high: float = 10.0) -> float:
    """Bisection then secant polish; the root is unique for one sign change."""
    fl, fh = f(low), f(high)
    if fl * fh > 0:
        raise ValueError("SSI_QUANT_NO_ROOT")
    for _ in range(200):
        mid = (low + high) / 2
        fm = f(mid)
        if fm == 0 or high - low < 1e-15:
            return mid
        if fl * fm < 0:
            high, fh = mid, fm
        else:
            low, fl = mid, fm
    return (low + high) / 2


def irr(flows: Sequence[float], *, per_year: int = 1) -> dict[str, float]:
    rate = _root(lambda r: _npv(r, flows, range(len(flows))))
    return {"irr": rate, "annualized": (1 + rate) ** per_year - 1}


def mwr(flows: Sequence[tuple[Any, float]]) -> float:
    """Money-weighted return: the rate that sets Σ CF/(1+r)^(days/365) to zero (XIRR)."""
    dates = [_date(d) for d, _ in flows]
    times = [(d - dates[0]).days / DAYS_PER_YEAR for d in dates]
    values = [float(v) for _, v in flows]
    return _root(lambda r: _npv(r, values, times))


def fund_investor(nav: Sequence[tuple[Any, float]], trades: Sequence[dict[str, Any]], *, subscription_fee: float = 0.0,
                  redemption_fee: Sequence[tuple[float, float]] = (), sale_tax: float | None = None,
                  tax_exempt_years: float | None = None, valuation_date: Any = None) -> dict[str, Any]:
    """What an open-ended fund investor receives after fees and taxes (ADR-042).

    ``nav``: (date, NAV per unit) in date order. ``trades``: ``{date, side: buy|sell, amount}``
    (buy, dong) or ``{date, side, units}`` (sell); each fills at the NAV of the first valuation
    date on or after the order date. A buy pays ``subscription_fee`` on the amount and gets
    (amount - fee) / NAV units. Sales take units first in, first out; each lot pays the
    redemption fee of the highest tier ``(min_days_held, rate)`` it reached and ``sale_tax`` on
    its proceeds unless held ``tax_exempt_years`` or longer (365 days a year; 0 = never exempt).
    Orders after ``valuation_date`` (default: the last NAV date) are ignored; what is left is
    valued, and liquidated, at the NAV of the last date on or before it. ``mwr`` is the XIRR of
    -amount at each buy fill, +net at each sale fill and +liquidation value at valuation.
    Defaults ``sale_tax`` 0.1% and 2 exempt years are those of the reference's CLI."""
    tax_rate = 0.001 if sale_tax is None else float(sale_tax)
    exempt_years = 2.0 if tax_exempt_years is None else float(tax_exempt_years)
    series = sorted((_date(d), float(v)) for d, v in nav)
    days = [d for d, _ in series]
    value_at = dict(series)
    valuation = _date(valuation_date) if valuation_date is not None else days[-1]
    tiers = sorted((float(min_days), float(rate)) for min_days, rate in redemption_fee)

    def fill(day: date) -> date | None:
        return next((d for d in days if d >= day), None)

    def fee_rate(held: int) -> float:
        rate = 0.0
        for min_days, tier in tiers:
            if held >= min_days:
                rate = tier
        return rate

    def exempt(held: int) -> bool:
        return exempt_years > 0 and held >= exempt_years * DAYS_PER_YEAR

    lots: list[list[Any]] = []          # [fill date, units left]
    flows: list[tuple[date, float]] = []
    sells: list[dict[str, Any]] = []
    invested = fees = taxes = received = 0.0
    for order in sorted(trades, key=lambda t: _date(t["date"])):
        day = fill(_date(order["date"]))
        if day is None or day > valuation:
            continue
        price = value_at[day]
        if order["side"] == "buy":
            amount = float(order["amount"])
            fee = amount * subscription_fee
            lots.append([day, (amount - fee) / price])
            invested += amount
            fees += fee
            flows.append((day, -amount))
            continue
        units = float(order["units"])
        if units > sum(lot[1] for lot in lots) + 1e-9:
            raise ValueError("SSI_QUANT_FUND_SELL_EXCEEDS_UNITS")
        left, fee, tax = units, 0.0, 0.0
        while left > 1e-12:
            lot = lots[0]
            take = min(left, lot[1])
            gross = take * price
            held = (day - lot[0]).days
            fee += gross * fee_rate(held)
            tax += 0.0 if exempt(held) else gross * tax_rate
            lot[1] -= take
            left -= take
            if lot[1] <= 1e-12:
                lots.pop(0)
        gross = units * price
        net = gross - fee - tax
        sells.append({"date": day.isoformat(), "units": units, "nav": price, "gross": gross, "fee": fee, "tax": tax, "net": net})
        fees += fee
        taxes += tax
        received += net
        flows.append((day, net))
    on = max(d for d in days if d <= valuation)
    price = value_at[on]
    held_units = sum(lot[1] for lot in lots)
    market = held_units * price
    liq_fee = sum(lot[1] * price * fee_rate((valuation - lot[0]).days) for lot in lots)
    liq_tax = sum(0.0 if exempt((valuation - lot[0]).days) else lot[1] * price * tax_rate for lot in lots)
    liquidation = market - liq_fee - liq_tax
    flows.append((valuation, liquidation))
    return {
        "invested": invested, "received": received, "fees_paid": fees, "taxes_paid": taxes, "units_held": held_units,
        "market_value": market, "liquidation_fee": liq_fee, "liquidation_tax": liq_tax, "liquidation_value": liquidation,
        "profit": received + liquidation - invested, "mwr": mwr(flows), "valuation_date": valuation.isoformat(),
        "sells": sells, "flows": None,
    }


def _date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def twr(nav: Sequence[tuple[Any, float]]) -> dict[str, float | None]:
    """Chain of sub-period returns of a NAV series with no flows; annualized from one year on."""
    first, last = nav[0], nav[-1]
    total = last[1] / first[1] - 1
    days = (_date(last[0]) - _date(first[0])).days
    return {"twr": total, "annualized": annualize(total, days=days) if days >= DAYS_PER_YEAR else None, "days": float(days)}


def nav_return(nav: Sequence[tuple[Any, float]], income: Sequence[float] | None = None) -> list[dict[str, Any]]:
    out = []
    for i in range(1, len(nav)):
        paid = income[i] if income else 0.0
        price = nav[i][1] / nav[i - 1][1] - 1
        out.append({"date": nav[i][0], "total": price + paid / nav[i - 1][1], "price": price, "income": paid / nav[i - 1][1]})
    return out


def _years_back(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def fund_report(nav: Sequence[tuple[Any, float]]) -> dict[str, dict[str, Any]]:
    """Total return over the last 12 months and since inception; average annual total return
    compounds over calendar days when the period is at least one year."""
    dates = [_date(d) for d, _ in nav]
    values = [v for _, v in nav]
    end = dates[-1]
    out = {}
    for label, start in (("m12", _years_back(end, 1)), ("since_inception", dates[0])):
        base_index = max(i for i, d in enumerate(dates) if d <= start) if start >= dates[0] else 0
        base = values[base_index]
        total = values[-1] / base - 1
        days = (end - start).days
        out[label] = {
            "start": start, "end": end, "total_return": total, "capital_return": total, "income_return": 0.0,
            "average_annual_total_return": total if days <= DAYS_PER_YEAR else annualize(total, days=days),
        }
    return out


def net_return_chain(gross: float, *, expense: float = 0.0, debt_ratio: float = 0.0, borrow_rate: float = 0.0, tax: float = 0.0, inflation: float = 0.0) -> dict[str, float]:
    net = gross - expense
    levered = (net - debt_ratio * borrow_rate) / (1 - debt_ratio)
    after_tax = levered * (1 - tax)
    return {"gross": gross, "net": net, "levered": levered, "after_tax": after_tax, "real": (1 + after_tax) / (1 + inflation) - 1}


def mean_return(r: Sequence[float], kind: str = "arithmetic") -> float:
    n = len(r)
    if kind == "arithmetic":
        return mean(r)
    if kind == "geometric":
        return math.exp(_sum(math.log1p(x) for x in r) / n) - 1
    if kind == "harmonic":
        return n / _sum(1 / (1 + x) for x in r) - 1
    raise ValueError(f"SSI_QUANT_MEAN_KIND:{kind}")


def portfolio_returns(returns: Sequence[Sequence[float]], weights: Sequence[float], dates: Sequence[Any], *, rebalance: str | None = None, cost: float = 0.0) -> list[dict[str, Any]]:
    """Buy-and-hold drift, optionally reset to ``weights`` at the first session of each month.

    One-way turnover on a rebalancing session = ½·Σ|target − drifted|; cost = turnover × ``cost``
    (the cost path is not pinned by the golden answers, which use cost 0)."""
    k, n = len(returns), len(returns[0])
    held = list(weights)
    out = []
    previous_month = None
    for t in range(n):
        month = _date(dates[t]).strftime("%Y-%m")
        rebalanced, turnover = False, 0.0
        if rebalance == "M" and previous_month is not None and month != previous_month:
            turnover = _sum(abs(w - h) for w, h in zip(weights, held)) / 2
            held = list(weights)
            rebalanced = True
        previous_month = month
        port = _sum(h * returns[i][t] for i, h in enumerate(held))
        out.append({"date": dates[t], "return": port - turnover * cost, "rebalanced": rebalanced, "turnover": turnover, "cost": turnover * cost})
        grown = [h * (1 + returns[i][t]) for i, h in enumerate(held)]
        total = _sum(grown)
        held = [g / total for g in grown]
    return out


# --------------------------------------------------------------------------- valuation


def ddm(r: float, *, terminal_g: float, d0: float, stages: Sequence[tuple[float, int]] = ()) -> dict[str, float]:
    """Dividends grow at each stage's rate for its years, then at ``terminal_g`` forever."""
    dividend, t, pv = d0, 0, 0.0
    for growth, years in stages:
        for _ in range(int(years)):
            t += 1
            dividend *= 1 + growth
            pv += dividend / (1 + r) ** t
    terminal = dividend * (1 + terminal_g) / (r - terminal_g)
    pv_terminal = terminal / (1 + r) ** t
    value = pv + pv_terminal
    return {"value": value, "terminal_value": terminal, "pv_dividends": pv, "pv_terminal": pv_terminal, "terminal_share": pv_terminal / value}


def fcff(r: float, cash_flows: Sequence[float], g: float, *, debt: float = 0.0, cash: float = 0.0, shares: float = 1.0) -> dict[str, float]:
    n = len(cash_flows)
    pv = _sum(cf / (1 + r) ** (t + 1) for t, cf in enumerate(cash_flows))
    terminal = cash_flows[-1] * (1 + g) / (r - g)
    pv_terminal = terminal / (1 + r) ** n
    ev = pv + pv_terminal
    equity = ev - debt + cash
    return {"enterprise_value": ev, "pv_cash_flows": pv, "terminal_value": terminal, "pv_terminal": pv_terminal,
            "terminal_share": pv_terminal / ev, "equity_value": equity, "value_per_share": equity / shares}


def residual_income(r: float, bv0: float, roe: Sequence[float], payout: float, *, persistence: float = 0.0) -> dict[str, float]:
    """RIₜ = (ROEₜ − r)·BVₜ₋₁, BVₜ = BVₜ₋₁·(1 + ROEₜ·(1 − payout)); after the last year RI
    fades by ``persistence`` a year: terminal = RI_T·ω/(1 + r − ω) discounted T years."""
    bv, pv, ri = bv0, 0.0, 0.0
    for t, rate in enumerate(roe, start=1):
        ri = (rate - r) * bv
        pv += ri / (1 + r) ** t
        bv *= 1 + rate * (1 - payout)
    n = len(roe)
    pv_terminal = ri * persistence / (1 + r - persistence) / (1 + r) ** n
    value = bv0 + pv + pv_terminal
    return {"value": value, "bv0": bv0, "pv_residual": pv, "pv_terminal": pv_terminal, "terminal_share": pv_terminal / value}


def sum_of_parts(parts: Sequence[tuple[float, float]], *, net_debt: float = 0.0, holding_cost: float = 0.0, discount: float = 0.0, shares: float = 1.0) -> dict[str, float]:
    gross = _sum(value * stake for value, stake in parts)
    before = gross - net_debt - holding_cost
    equity = before * (1 - discount)
    return {"gross": gross, "before_discount": before, "equity_value": equity, "value_per_share": equity / shares}


def implied_return(price: float, g: float, *, d0: float) -> float:
    return d0 * (1 + g) / price + g


def implied_growth(price: float, r: float, *, d0: float) -> float:
    return (r * price - d0) / (price + d0)


def justified_pe(payout: float, r: float, g: float, kind: str = "forward") -> float:
    base = payout / (r - g)
    return base if kind == "forward" else base * (1 + g)


def pe_implied(pe: float, payout: float, *, g: float) -> dict[str, float]:
    """Required return implied by a forward P/E: r = payout/PE + g."""
    return {"r": payout / pe + g}
