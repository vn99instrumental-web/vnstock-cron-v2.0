"""V4-family scoring profiles calculated from auditable Gen6 inputs.

The profiles deliberately keep a ``v6.`` prefix: available technical and
fundamental signals follow the v4.17/v4.18/v4.19 factor architecture, while
unavailable inputs are explicitly excluded and are never fabricated as zero.
"""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

import pandas as pd


SIGNAL_CONTRACT_VERSION = "gen6-ssi-signal-v1"

PROFILES: dict[str, dict[str, Any]] = {
    "v6.4.17": {
        "weights": {"mean_reversion": .27, "breakout": .1307, "flow": .2724,
                    "fundamental": .2179, "growth": .109, "context": 0.0},
        "extras": True,
    },
    "v6.4.18": {
        "weights": {"mean_reversion": .50, "breakout": .05, "flow": .15,
                    "fundamental": .20, "growth": .10, "context": 0.0},
        "extras": True,
    },
    "v6.4.19-shadow": {
        "weights": {"mean_reversion": .05, "breakout": .15, "flow": .20,
                    "fundamental": .25, "growth": .35, "context": 0.0},
        "extras": False,
    },
}

HOLD_WEIGHTS = {"mean_reversion": .15, "breakout": .28, "flow": .12,
                "fundamental": .25, "growth": .15, "context": .05}
REGIMES = ("UPTREND", "SIDEWAYS", "RECOVERY", "DOWNTREND", "DEEP_DOWN", "UNKNOWN")
GATES = {
    "mean_reversion": (1, 1, 1, 1, 1, 1),
    "breakout": (.5, .7, .5, 1, 1, .5),
    "flow": (1, 1, 1, 1, 1, 1),
    "fundamental": (1, 1, .8, .8, .6, 1),
    "growth": (1, 1, .8, .8, .6, 1),
    "context": (1, 1, 1, 1, 1, 1),
}


def finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _clip(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _position(value: float | None, low: float | None, high: float | None) -> float | None:
    if value is None or low is None or high is None or high == low:
        return None
    return _clip((value - low) / (high - low), 0.0, 1.0)


def indicator_snapshot(frame: pd.DataFrame, quant: dict[str, Any], index_return20: float | None) -> dict[str, Any]:
    data = frame.copy().sort_values("date")
    for column in ("open", "high", "low", "close", "volume"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    latest = data.iloc[-1]
    price = finite(latest["close"])
    close, high, low, volume = data["close"], data["high"], data["low"], data["volume"]
    # EMA is part of the shared input-normalization contract. Both independent
    # scorers calculate it from the exact same normalized close history rather
    # than accepting provider/library-specific warm-up semantics.
    ema20 = finite(close.ewm(span=20, adjust=False).mean().iloc[-1]) if len(close) >= 20 else None
    ema50 = finite(close.ewm(span=50, adjust=False).mean().iloc[-1]) if len(close) >= 50 else None
    ema200 = finite(close.ewm(span=200, adjust=False).mean().iloc[-1]) if len(close) >= 200 else None
    atr14, obv = finite(quant.get("atr14")), finite(quant.get("obv"))
    ret20 = finite((price / close.iloc[-21] - 1) * 100) if price and len(data) >= 21 else None
    vol_mean20 = finite(volume.tail(20).mean())
    vol_ratio = finite(volume.iloc[-1] / vol_mean20) if vol_mean20 else None
    high14, low14 = finite(high.tail(14).max()), finite(low.tail(14).min())
    high52, low52 = finite(high.tail(252).max()), finite(low.tail(252).min())
    stoch = None if price is None else (_position(price, low14, high14) * 100 if _position(price, low14, high14) is not None else None)
    willr = None if stoch is None else stoch - 100
    mid = finite(close.tail(20).mean())
    std = finite(close.tail(20).std(ddof=0))
    bb_low = None if mid is None or std is None else mid - 2 * std
    bb_high = None if mid is None or std is None else mid + 2 * std
    bb_position = _position(price, bb_low, bb_high)
    money_range = (high - low).replace(0, pd.NA)
    money_flow_multiplier = ((close - low) - (high - close)) / money_range
    cmf_den = finite(volume.tail(20).sum())
    cmf = finite((money_flow_multiplier * volume).tail(20).sum() / cmf_den) if cmf_den else None
    pos52 = _position(price, low52, high52)
    price_vs_ema200 = finite((price / ema200 - 1) * 100) if price and ema200 else None
    relative20 = None if ret20 is None or index_return20 is None else ret20 - index_return20
    # Prices are kVND and volumes are shares. Keep the production v2 contract:
    # adtv_bil is the current/last session turnover; expose the 20D mean separately.
    session_turnover_bil = finite(price * volume.iloc[-1] / 1_000_000) if price is not None else None
    adtv_20d_bil = finite((close.tail(20) * volume.tail(20)).mean() / 1_000_000)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_series = ema12 - ema26
    macd_signal_series = macd_series.ewm(span=9, adjust=False).mean()
    macd = finite(macd_series.iloc[-1])
    macd_signal = finite(macd_signal_series.iloc[-1])
    previous_volume = finite(volume.iloc[-5:-1].mean()) if len(volume) >= 5 else None
    of_vol_spike = finite(volume.iloc[-1] / previous_volume * 100 - 100) if previous_volume else None
    entry = price
    stop = finite(price - 1.5 * atr14) if price and atr14 else None
    tp1 = finite(price + 2 * atr14) if price and atr14 else None
    tp2 = finite(price + 3 * atr14) if price and atr14 else None
    return {
        "ema20": ema20, "ema50": ema50, "ema200": ema200, "adx": finite(quant.get("adx14")), "supertrend": finite(quant.get("supertrend")),
        "rsi_14": finite(quant.get("rsi14")), "atr_14": atr14,
        "atr_pct": finite(atr14 / price * 100) if atr14 and price else None, "obv": obv,
        "macd": macd, "macd_signal": macd_signal,
        "macd_histogram": finite(macd - macd_signal) if macd is not None and macd_signal is not None else None,
        "return_20d": ret20, "vnindex_return_20d": index_return20, "relative_return_20d": relative20,
        "vol_ma_ratio": vol_ratio, "adtv_bil": session_turnover_bil,
        "session_turnover_bil": session_turnover_bil, "adtv_20d_bil": adtv_20d_bil,
        "session_volume": finite(volume.iloc[-1]), "high_52w": high52, "low_52w": low52,
        "position_52w": pos52, "price_vs_ema200_pct": price_vs_ema200,
        "willr_14": willr, "stoch_k": stoch, "bb_mid": mid, "bb_lower": bb_low,
        "bb_upper": bb_high, "bb_position": bb_position, "cmf": cmf,
        "of_vol_spike_pct": of_vol_spike,
        "entry": entry, "stop": stop, "tp1": tp1, "tp2": tp2,
    }


def classify_regime(index_rows: list[dict[str, Any]], signal_date: str) -> dict[str, Any]:
    eligible = [row for row in index_rows if str(row.get("date", "")) < signal_date]
    if len(eligible) < 50:
        return {"regime": "UNKNOWN", "as_of": eligible[-1]["date"] if eligible else None,
                "return_20d": None, "reason": "insufficient_prior_vnindex_history"}
    frame = pd.DataFrame(eligible).sort_values("date")
    close = pd.to_numeric(frame["close"], errors="coerce")
    current = finite(close.iloc[-1])
    ema20 = finite(close.ewm(span=20, adjust=False).mean().iloc[-1])
    ema50 = finite(close.ewm(span=50, adjust=False).mean().iloc[-1])
    ema200 = finite(close.ewm(span=200, adjust=False).mean().iloc[-1]) if len(close) >= 200 else None
    ret20 = finite((current / close.iloc[-21] - 1) * 100) if current else None
    if current is None or ema20 is None or ema50 is None:
        regime = "UNKNOWN"
    elif ret20 is not None and ret20 <= -10 and ema200 is not None and current < ema200:
        regime = "DEEP_DOWN"
    elif current < ema20 < ema50:
        regime = "DOWNTREND"
    elif current > ema20 > ema50:
        regime = "UPTREND"
    elif current > ema20 and ema20 <= ema50:
        regime = "RECOVERY"
    else:
        regime = "SIDEWAYS"
    return {"regime": regime, "as_of": str(frame.iloc[-1]["date"]), "return_20d": ret20,
            "close": current, "ema20": ema20, "ema50": ema50, "ema200": ema200,
            "reason": "prior_close_only"}


LIVE_REGIME_METHOD = "live_index_op2"
LIVE_REGIME_SIDEWAYS_C20 = 2.0


def classify_live_index_regime(
    yesterday_pct: float | None, today_pct: float | None, return_20d: float | None,
) -> tuple[str, str]:
    """ADR-019, Gen6's own copy of the v4.16-v4.18 live index regime.

    today = VNINDEX now vs yesterday's close; yesterday = yesterday's close vs
    the close before it. Same direction: UPTREND/DOWNTREND. A reversal follows
    today only when it is larger than yesterday's move, else SIDEWAYS. A flat
    20-session index (|return| <= 2%) is SIDEWAYS first.
    """
    y = yesterday_pct if yesterday_pct is not None else 0.0
    t = today_pct if today_pct is not None else 0.0
    c20 = return_20d if return_20d is not None else 0.0
    if abs(c20) <= LIVE_REGIME_SIDEWAYS_C20:
        return "SIDEWAYS", "flat_20d"
    up = y >= 0.0 and t >= 0.0
    down = y <= 0.0 and t <= 0.0
    if up and down:
        return "SIDEWAYS", "flat_two_sessions"
    if up:
        return "UPTREND", "both_sessions_up"
    if down:
        return "DOWNTREND", "both_sessions_down"
    if abs(t) > abs(y):
        return ("UPTREND" if t > 0 else "DOWNTREND"), "reversal_beyond_yesterday"
    return "SIDEWAYS", "reversal_within_yesterday"


def live_index_regime(
    index_rows: list[dict[str, Any]], signal_date: str,
    live_level: float | None = None, live_source: str | None = None,
) -> dict[str, Any]:
    """Today's VNINDEX vs yesterday's close (ADR-019).

    ``live_level`` is the latest in-session 5m close; a daily bar dated
    ``signal_date`` (post-close) takes precedence. A level is rescaled onto
    index points only when exactly one of 1, 1/1000, 1000 lands within 15% of
    yesterday's close. Without a level the regime is None and the caller
    keeps the prior-close classifier.
    """
    prior = sorted((row for row in index_rows if str(row.get("date", "")) < signal_date), key=lambda row: str(row["date"]))
    closes = [finite(row.get("close")) for row in prior]
    if len(closes) < 21 or not closes[-1] or not closes[-2] or not closes[-20]:
        return {"regime": None, "reason": "insufficient_prior_vnindex_history"}
    same_day = [row for row in index_rows if str(row.get("date", "")) == signal_date]
    level, source = live_level, live_source
    if same_day and finite(same_day[-1].get("close")):
        level, source = finite(same_day[-1].get("close")), "daily_bar"
    if not level:
        return {"regime": None, "reason": "vnindex_live_unavailable"}
    fits = [scale for scale in (1.0, 0.001, 1000.0) if 0.85 <= level * scale / closes[-1] <= 1.15]
    if len(fits) != 1:
        return {"regime": None, "reason": "vnindex_live_unit_unresolved"}
    level *= fits[0]
    today_pct = round((level / closes[-1] - 1) * 100, 2)
    yesterday_pct = (closes[-1] - closes[-2]) / closes[-2] * 100
    return_20d = round((level / closes[-20] - 1) * 100, 2)
    regime, reason = classify_live_index_regime(yesterday_pct, today_pct, return_20d)
    return {
        "regime": regime, "reason": reason, "method": LIVE_REGIME_METHOD,
        "vnindex_live_close": level, "vnindex_live_as_of": signal_date, "vnindex_live_source": source,
        "vnindex_prev_close": closes[-1], "vnindex_chg_pct_today": today_pct,
        "vnindex_chg_pct_yesterday": yesterday_pct, "vnindex_return_20d_live": return_20d,
    }


def depth_wall_metrics(market: dict[str,Any], price: float | None) -> dict[str, float | None]:
    """Return current top-of-book plus the exact inputs used by the depth score."""
    result={
        "score": None, "depth_bid_price": None, "depth_bid_volume": None,
        "depth_ask_price": None, "depth_ask_volume": None,
        "depth_bid_ask_ratio": None, "depth_average_trade_size": None,
        "depth_bid_multiple": None, "depth_ask_multiple": None,
        "order_book_bid_price": None, "order_book_bid_volume": None,
        "order_book_ask_price": None, "order_book_ask_volume": None,
    }
    raw=market.get("raw") or {}
    rows=raw.get("order_book") or []
    observed_rows=raw.get("observed_order_book") or rows
    def normalized_row(book_rows):
        if not book_rows:
            return {}
        normalized = {
            str(key).lower().replace(" ","_"):value
            for key,value in book_rows[-1].items()
        }
        bids = normalized.get("bids") if isinstance(normalized.get("bids"), list) else []
        asks = normalized.get("asks") if isinstance(normalized.get("asks"), list) else []
        for side, levels in (("bid", bids), ("ask", asks)):
            for level, payload in enumerate(levels[:3], start=1):
                if not isinstance(payload, dict):
                    continue
                normalized.setdefault(f"{side}_price_{level}", payload.get("price"))
                normalized.setdefault(f"{side}_volume_{level}", payload.get("volume"))
        return normalized
    observed=normalized_row(observed_rows)
    def normalized_price(value):
        number=finite(value)
        if number and price and number>price*10:
            number/=1000
        return number
    result.update({
        "order_book_bid_price": normalized_price(observed.get("bid_price_1")),
        "order_book_bid_volume": finite(observed.get("bid_volume_1")),
        "order_book_ask_price": normalized_price(observed.get("ask_price_1")),
        "order_book_ask_volume": finite(observed.get("ask_volume_1")),
    })
    if not rows or not price: return result
    normalized=normalized_row(rows)
    avg=finite(raw.get("average_trade_size"))
    if not avg or avg <= 0: return result
    bid=ask=0.0; bid_price=ask_price=None
    for i in (1,2,3):
        bp=finite(normalized.get(f"bid_price_{i}")); bv=finite(normalized.get(f"bid_volume_{i}")); ap=finite(normalized.get(f"ask_price_{i}")); av=finite(normalized.get(f"ask_volume_{i}"))
        if bp and bp>price*10: bp/=1000
        if ap and ap>price*10: ap/=1000
        if bp and bv and price*.98<=bp<=price*1.02 and bv>bid: bid,bid_price=bv,bp
        if ap and av and price*.98<=ap<=price*1.02 and av>ask: ask,ask_price=av,ap
    def band(value): return 3 if value/avg>=250 else 2 if value/avg>=100 else 1 if value/avg>=40 else 0
    result.update({
        "score": float(max(-3,min(3,band(bid)-band(ask)))),
        "depth_bid_price": bid_price, "depth_bid_volume": bid or None,
        "depth_ask_price": ask_price, "depth_ask_volume": ask or None,
        "depth_bid_ask_ratio": finite(bid/ask) if ask else None,
        "depth_average_trade_size": avg,
        "depth_bid_multiple": finite(bid/avg) if bid else None,
        "depth_ask_multiple": finite(ask/avg) if ask else None,
    })
    return result


def _depth_wall(market: dict[str,Any], price: float | None) -> float | None:
    return depth_wall_metrics(market,price)["score"]




_FRACTION_ANCHORS = (
    (570, .08), (595, .18), (655, .38), (690, .46), (780, .46),
    (805, .66), (835, .74), (870, .92), (895, 1.0),
)


def expected_fraction(snap_time: str | None) -> float | None:
    try:
        hours, minutes = str(snap_time).split(":")
        minute = int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None
    if minute < 570:
        return None
    if minute >= 895:
        return 1.0
    for (minute1, fraction1), (minute2, fraction2) in zip(_FRACTION_ANCHORS, _FRACTION_ANCHORS[1:]):
        if minute1 <= minute <= minute2:
            return fraction1 + (fraction2 - fraction1) * (minute - minute1) / (minute2 - minute1)
    return None


def order_flow_phase_score(vol_spike: float | None, snap_time: str | None) -> float | None:
    fraction = expected_fraction(snap_time)
    if vol_spike is None or fraction is None or fraction <= 0:
        return 0.0
    adjusted = ((1 + vol_spike / 100) / fraction - 1) * 100
    return 4.0 if adjusted > 50 else 2.0 if adjusted > 20 else -4.0 if adjusted < -50 else -2.0 if adjusted < -20 else 0.0


# ADR-026 (owner choice 2026-12-22, hybrid): fund_core adds the old v4 P/E and
# P/B bands (steps/v2f_step_scoring.py) to the mean of its six ratio parts.
# On a provider-raw release Gen6 reads parent-company profit and equity from
# the release's FHSC statements itself and values them at its own price.
FUND_RATIO_PARTS = (
    ("RT_PRT_ROE", .08, .15, False), ("RT_PRT_ROA", .03, .08, False),
    ("RT_PRT_GROSS_MARGIN", .15, .25, False), ("RT_PRT_NET_MARGIN", .05, .15, False),
    ("RT_LQD_CR", 1.0, 1.0, False), ("RT_LEV_DE", 1.5, 1.5, True),
)
PARENT_PROFIT_LINES = (
    "IS_NET_PROFIT_AFTER_TAX_OF_PARENT", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY",
    "IS_NET_PROFIT_AFTER_TAX", "IS_NET_PROFIT",
)
EQUITY_LINES = ("BS_EQUITY", "BS_OWNER_S_EQUITY", "BS_OWNERS_EQUITY", "BS_TOTAL_EQUITY")
MINORITY_LINES = ("BS_MINORITY_INTEREST",)


def _statement_quarter(raw: Any) -> tuple[int, int] | None:
    text = str(raw or "").strip().upper()
    match = re.fullmatch(r"(\d{4})[-/]?Q([1-4])", text)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    return (int(match.group(1)), (int(match.group(2)) - 1) // 3 + 1) if match else None


def _lines_by_quarter(
    frame: pd.DataFrame | None, lines: tuple[str, ...], signal_date: str,
) -> list[tuple[tuple[int, int], float]]:
    """One value per reported quarter up to the signal quarter, first listed line wins."""
    if frame is None or frame.empty:
        return []
    columns = {str(column).lower(): column for column in frame.columns}
    id_column = next((columns[key] for key in ("id", "item_id", "line_code") if key in columns), None)
    period_column = next((columns[key] for key in ("period", "report_period") if key in columns), None)
    value_column = next((columns[key] for key in ("value", "item_value") if key in columns), None)
    if id_column is None or period_column is None or value_column is None:
        return []
    limit = int(signal_date[:4]), (int(signal_date[5:7]) - 1) // 3 + 1
    rank = {line: index for index, line in enumerate(lines)}
    chosen: dict[tuple[int, int], tuple[int, float]] = {}
    for line, period, raw_value in zip(frame[id_column], frame[period_column], frame[value_column]):
        line, quarter, number = str(line), _statement_quarter(period), finite(raw_value)
        if line not in rank or quarter is None or quarter > limit or number is None:
            continue
        previous = chosen.get(quarter)
        if previous is None or rank[line] < previous[0]:
            chosen[quarter] = (rank[line], number)
    return sorted((quarter, number) for quarter, (_, number) in chosen.items())


def _is_bank(industry: str | None) -> bool:
    text = unicodedata.normalize("NFKD", str(industry or "")).encode("ascii", "ignore").decode().lower()
    return "ngan hang" in text or "bank" in text


def valuation_inputs(
    balance: pd.DataFrame | None, income: pd.DataFrame | None, signal_date: str, industry: str | None,
) -> dict[str, float | None]:
    """Parent-company profit over the last four reported quarters and latest parent equity.

    Banks report no minority interest line, so their latest equity is used as is.
    """
    profits = _lines_by_quarter(income, PARENT_PROFIT_LINES, signal_date)
    profit = sum(number for _, number in profits[-4:]) if len(profits) >= 4 else None
    equities = _lines_by_quarter(balance, EQUITY_LINES, signal_date)
    equity = None
    if equities:
        period, equity = equities[-1]
        if not _is_bank(industry):
            minority = dict(_lines_by_quarter(balance, MINORITY_LINES, signal_date))
            equity = equity - minority.get(period, 0)
    return {"net_profit_ttm": profit, "equity_parent_latest": equity}


# ADR-029: the old v4 growth also counted revenue for financial firms (total
# operating income for banks and brokers, insurance revenue). vnstock's long
# statements carry no comparable line for them, so on a provider-raw release
# Gen6 reads the revenue line from the release's FHSC income statement itself.
REVENUE_LINES = ("IS_NET_REVENUE", "IS_OPERATING_INCOME", "IS_TOTAL_OPERATING_INCOME", "IS_NET_INTEREST_INCOME")


def statement_revenue_growth(income: pd.DataFrame | None, signal_date: str) -> float | None:
    """Latest reported quarter against the same quarter a year earlier (five quarters needed)."""
    quarters = _lines_by_quarter(income, REVENUE_LINES, signal_date)
    if len(quarters) < 5:
        return None
    (year, quarter), current = quarters[-1]
    prior = dict(quarters).get((year - 1, quarter))
    if prior in (None, 0):
        return None
    return current / abs(prior) - (1 if prior > 0 else -1)


def growth_value(revenue_yoy: Any, profit_yoy: Any) -> float | None:
    """Mean of the clipped YoY parts on -1..1 (x5 gives s_growth_core)."""
    present = [number for number in (finite(revenue_yoy), finite(profit_yoy)) if number is not None]
    return sum(_clip(number / .25) for number in present) / len(present) if present else None


def valuation_metrics(
    price_kvnd: Any, listed_shares: Any, net_profit_ttm: Any, equity_parent_latest: Any,
) -> dict[str, float | None]:
    """Market cap, P/E (sign kept, a loss is negative) and P/B at the scoring price."""
    price, shares = finite(price_kvnd), finite(listed_shares)
    profit, equity = finite(net_profit_ttm), finite(equity_parent_latest)
    result: dict[str, float | None] = {
        "listed_shares": shares if shares and shares > 0 else None,
        "market_cap_bil": None, "pe_ttm": None, "pb": None,
    }
    if not shares or shares <= 0 or price is None or price <= 0:
        return result
    market_cap = price * 1000 * shares
    result["market_cap_bil"] = market_cap / 1_000_000_000
    result["pe_ttm"] = market_cap / profit if profit not in (None, 0) else None
    result["pb"] = market_cap / equity if equity not in (None, 0) else None
    return result


def pe_band_part(pe: float | None) -> float | None:
    """Old v4 P/E points (+10/+7/+3/-5, loss -5) on the -1..1 scale of a ratio part."""
    if pe is None or pe == 0:
        return None
    if pe < 0:
        return -.5
    return 1.0 if pe < 10 else .7 if pe < 15 else .3 if pe <= 25 else -.5


def pb_band_part(pb: float | None) -> float | None:
    """Old v4 P/B points (+5/+3/0/-3, negative equity -5) on the -1..1 scale."""
    if pb is None or pb == 0:
        return None
    if pb < 0:
        return -1.0
    return 1.0 if pb < 1 else .6 if pb <= 2 else 0.0 if pb <= 3 else -.6


def fund_core_signal(fundamental: dict[str, Any]) -> float | None:
    """Six ratio parts plus the P/E and P/B bands, each on -1..1, times 8.

    A caller without a ratio table keeps the stored six-ratio mean.
    """
    if "ratios" not in fundamental:
        stored = finite(fundamental.get("fundamental"))
        return None if stored is None else round(stored * 8, 4)
    ratios = fundamental.get("ratios") or {}
    parts: list[float] = []
    for key, center, scale, invert in FUND_RATIO_PARTS:
        value = finite(ratios.get(key))
        if value is not None:
            parts.append(_clip((center - value if invert else value - center) / scale))
    for part in (pe_band_part(finite(fundamental.get("pe_ttm"))), pb_band_part(finite(fundamental.get("pb")))):
        if part is not None:
            parts.append(part)
    return round(sum(parts) / len(parts) * 8, 4) if parts else None


def signal_values(ind: dict[str, Any], fundamental: dict[str, Any], regime: str, market: dict[str, Any] | None = None, snap_time: str | None = None) -> dict[str, float | None]:
    market = market or {}
    willr, bb, overext, relative = ind.get("willr_14"), ind.get("bb_position"), ind.get("price_vs_ema200_pct"), ind.get("relative_return_20d")
    pos52, vol_ratio = ind.get("position_52w"), ind.get("vol_ma_ratio")
    values: dict[str, float | None] = {
        "s_willr_mr": None if willr is None else (6 if willr <= -80 else -6 if willr >= -20 else 0),
        "s_bb_mr": None if bb is None else (5 if bb <= .2 else -5 if bb >= .8 else 0),
        "s_overext_ema": None if overext is None else round(_clip(-overext / 10) * 3, 4),
        "s_rs_reversal": None if relative is None else round(_clip(-relative / 10) * 4, 4),
        "s_deep_dd": None if pos52 is None else (4 if pos52 < .2 else 0),
        "s_dist_52w": None if pos52 is None else (4 if pos52 >= .8 else 2 if pos52 >= .65 else 0),
        "s_trend_st": None if ind.get("supertrend") is None or ind.get("adx") is None or ind.get("entry") is None else ((4 if ind["adx"] >= 25 else 1 if ind["adx"] < 18 else 2) * (1 if ind["entry"] > ind["supertrend"] else -1)),
        # ADR-025: the old v4 sc_vol_ratio bands.
        "s_vol_ratio_h": None if vol_ratio is None else (
            3 if vol_ratio > 2.0 else 1 if vol_ratio > 1.5 else -3 if vol_ratio < .5 else -1 if vol_ratio < .7 else 0
        ),
        "s_ff_net": finite(market.get("s_ff_net")),
        "s_of_phasefix": order_flow_phase_score(finite(ind.get("of_vol_spike_pct")), snap_time),
        "s_prop_5d": finite(market.get("s_prop_5d")),
        "s_insider": (
            None if market.get("insider_deal_status") == "unclassified_response"
            else finite(market.get("s_insider"))
        ),
        "s_depth_wall": _depth_wall(market, finite(ind.get("entry"))),
        "s_fund_core": fund_core_signal(fundamental),
        "s_cf_core": None if fundamental.get("cash_flow_score") is None else int(round(_clip(float(fundamental["cash_flow_score"]), -10, 10) / 10 * 3)),
        "s_growth_core": None if fundamental.get("growth") is None else round(float(fundamental["growth"]) * 5, 4),
        "s_mkt_context": {"UPTREND": 2, "RECOVERY": 1, "SIDEWAYS": 0, "DOWNTREND": -1, "DEEP_DOWN": -2}.get(regime),
    }
    return values


def factor_values(signals: dict[str, float | None], include_extras: bool = True, horizon: str = "trade") -> dict[str, float | None]:
    def normalized(keys, cap):
        vals=[signals.get(key) for key in keys]
        if any(value is None for value in vals): return None
        return _clip(sum(float(value) for value in vals)/cap)
    def available_normalized(spans):
        present={key:signals.get(key) for key in spans if signals.get(key) is not None}
        if not present: return None
        return _clip(sum(float(value) for value in present.values())/sum(spans[key] for key in present))
    flow_spans={"s_ff_net":6,"s_of_phasefix":4,"s_prop_5d":3,"s_insider":2}
    if include_extras and horizon=="trade": flow_spans["s_depth_wall"]=3
    # ADR-025: in the old registry vol_ratio_h (span 3) scores in HOLD breakout only.
    breakout_keys = ("s_dist_52w", "s_trend_st") if include_extras else ("s_dist_52w",)
    if horizon == "hold":
        breakout_keys += ("s_vol_ratio_h",)
    breakout_cap = {"s_dist_52w": 4, "s_trend_st": 4, "s_vol_ratio_h": 3}
    breakout = normalized(breakout_keys, sum(breakout_cap[key] for key in breakout_keys))
    return {"mean_reversion":normalized(("s_willr_mr","s_bb_mr","s_overext_ema","s_rs_reversal","s_deep_dd"),22),"breakout":breakout,"flow":available_normalized(flow_spans),"fundamental":available_normalized({"s_fund_core":8,"s_cf_core":3}) if include_extras else normalized(("s_fund_core",),8),"growth":normalized(("s_growth_core",),5),"context":normalized(("s_mkt_context",),2)}

# ADR-025: the old v4 TRADE extras (steps/v2f_step_scoring_v4.py v4.3-v4.18,
# utils/ff_intraday.py, utils/of_buy_pressure.py) on Gen 6 inputs.
_CONTINUOUS_SESSIONS = ((555, 690), (780, 870))  # 09:15-11:30, 13:00-14:30


def session_fraction(snap_time: str | None) -> float | None:
    try:
        hours, minutes = str(snap_time).split(":")[:2]
        minute = int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None
    total = sum(end - start for start, end in _CONTINUOUS_SESSIONS)
    elapsed = sum(max(0, min(minute, end) - start) for start, end in _CONTINUOUS_SESSIONS)
    return round(elapsed / total, 4)


def ff_intra_flag_points(net: float | None, ratio: float | None, snap_time: str | None) -> int:
    """+3/-3 when foreign investors net bought/sold at least 10 bn VND and 8%
    of the session turnover, once 35% of the session has elapsed."""
    fraction = session_fraction(snap_time)
    if net is None or ratio is None or fraction is None or fraction < .35:
        return 0
    if abs(net) < 10e9 or abs(ratio) < .08 or (net > 0) != (ratio > 0):
        return 0
    return 3 if net > 0 else -3


def buy_pressure_points(tape: dict[str, Any] | None, vol_ratio: float | None) -> tuple[int, float | None]:
    """+4/-4 from the buy share of same-session active trades (count based)."""
    tape = tape or {}
    if tape.get("of_tape_usable") is not True:
        return 0, None
    buys, sells = finite(tape.get("of_tape_buy_trades")), finite(tape.get("of_tape_sell_trades"))
    if buys is None or sells is None or buys + sells <= 0:
        return 0, None
    share = buys / (buys + sells)
    total = finite(tape.get("of_tape_total_trades"))
    if total is None or total < 50 or vol_ratio is None or vol_ratio < 1.0:
        return 0, share
    return (4 if share >= .55 else -4 if share <= .45 else 0), share


def trade_extra_points(
    ff_intra_net: float | None, ff_intra_ratio: float | None, snap_time: str | None,
    tape: dict[str, Any] | None, vol_ratio: float | None,
) -> dict[str, Any]:
    pressure, share = buy_pressure_points(tape, vol_ratio)
    return {
        "ff_intra_flag_pts": ff_intra_flag_points(ff_intra_net, ff_intra_ratio, snap_time),
        "of_bp_pts": pressure, "of_buy_ratio": share, "session_fraction": session_fraction(snap_time),
    }


def _decision(score: float) -> str:
    if score >= 50: return "STRONG BUY"
    if score >= 25: return "BUY"
    if score >= -10: return "NEUTRAL"
    if score >= -25: return "SELL"
    return "STRONG SELL"


def score_profile(
    version: str, factors: dict[str, float | None], regime: str,
    hold_factors: dict[str, float | None] | None = None, extras: dict[str, Any] | None = None,
) -> dict[str, Any]:
    profile = PROFILES[version]
    hold_factors = hold_factors or factors
    gate_index = REGIMES.index(regime if regime in REGIMES else "UNKNOWN")
    gates = {name: GATES[name][gate_index] for name in factors}

    def calculate(values: dict[str, float | None], weights: dict[str, float], extras: bool) -> tuple[float, dict[str, float], float, int, int]:
        included = {name: value for name, value in values.items() if value is not None and weights[name] > 0 and gates[name] > 0}
        available = sum(weights[name] * gates[name] for name in included)
        if available <= 0:
            raise ValueError(f"No available scoring factors for {version}")
        contributions = {name: 100 * weights[name] * gates[name] * float(value) / available for name, value in included.items()}
        raw = sum(contributions.values())
        aligned = sum(1 for value in included.values() if abs(float(value)) >= .3 and (raw == 0 or math.copysign(1, float(value)) == math.copysign(1, raw)))
        bonus = (5 if raw > 0 else -5) if extras and aligned >= 3 else 0
        return raw, contributions, available, aligned, bonus

    raw, contributions, available, aligned, bonus = calculate(factors, profile["weights"], profile["extras"])
    hold_raw, hold_contributions, hold_available, _, _ = calculate(hold_factors, HOLD_WEIGHTS, False)
    hold = round(_clip(hold_raw, -100, 100), 2)
    # ADR-025: TRADE extras and the old guard — extras (confluence included)
    # may upgrade a decision the core score earned, never create a BUY.
    extras = extras or {}
    points = int(extras.get("ff_intra_flag_pts") or 0) + int(extras.get("of_bp_pts") or 0) if profile["extras"] else 0
    core = round(_clip(raw, -100, 100), 2)
    trade = round(_clip(raw + bonus + points, -100, 100), 2)
    decision = _decision(trade)
    guard = None
    if profile["extras"]:
        if decision == "STRONG BUY" and core < 50:
            decision, guard = "BUY", "SB→BUY"
        if decision == "BUY" and core < 25:
            decision, guard = "NEUTRAL", "BUY→NEUTRAL"
    status = {
        name: {"included": value is not None, "value": value, "configured_weight": profile["weights"][name],
               "gate": gates[name], "reason": None if value is not None else "source_unavailable"}
        for name, value in factors.items()
    }
    return {
        "score_trade": trade, "total_score": trade, "score_hold": hold, "decision": decision,
        "score_trade_core": core, "trade_extras_points": points, "extras_guard": guard,
        "confidence": "HIGH" if available >= .7 and aligned >= 3 else "MEDIUM" if available >= .5 else "LOW",
        "regime": regime, "gates": gates, "factor_status": status,
        "included_factors": [name for name, value in factors.items() if value is not None],
        "excluded_factors": [name for name, value in factors.items() if value is None],
        "available_weight": round(available, 6), "configured_weight": round(sum(profile["weights"].values()), 6),
        "hold_available_weight": round(hold_available, 6), "missing_data_policy": "exclude_and_renormalize",
        "n_supergroups_aligned": aligned, "confluence_bonus": bonus,
        **{f"trade_{name}_norm": value for name, value in factors.items()},
        **{f"hold_{name}_norm": value for name, value in hold_factors.items()},
        "factor_contributions": contributions, "hold_factor_contributions": hold_contributions,
    }
