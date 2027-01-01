"""SSI-owned feature materializer from immutable SSI/FHSC raw releases."""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from statistics import median
from typing import Any, Iterable, Iterator


from scripts import ssi_feature_engine as feature_engine
from scripts import ssi_watched_indicators as watched_indicators
from scripts.ssi_raw_store import (
    ENDPOINTS, RAW_ROOT, RELEASE_RE, load_bctc_history_seed, load_current_manifest,
    load_history_bootstrap, read_dataset, read_earlier_order_books, read_endpoint_with_fallback,
    resolve_market_session, verified_manifest, verify_release,
)
from scripts.ssi_normalization import (
    POLICY_VERSION, _bank as _normalized_is_bank, _financial as _normalized_is_financial,
    _insurance_or_personal_finance as _normalized_is_insurance_or_personal_finance, canonical_fundamental_features,
    net_value as canonical_net_value,
    select_ohlcv_history, select_preferred_foreign_rows,
)


# 3.8.0 (ADR-040, E12): indicators come from scripts/ssi_quant through
# config/ssi_features.json; the code below still computes them (dual run).
# 3.9.0 (ADR-059): placed orders of the sessions before this one and the buying
# pressure inside it, for the v5 scorer. No earlier field changes.
# 3.10.0 (ADR-060): the 60-session fall of a symbol and of the VN-Index, the age of the
# proprietary data, the exchange and three library-only statement ratios, for the v5
# scorer. No earlier field changes.
# 3.11.0 (ADR-064): usual volume and share turnover, the order book against the stock's own
# habit, the distance to the Supertrend line and the net count of insider deals, for the
# v5 scorer. No earlier field changes.
# 3.12.0 (ADR-066): four indicators under watch in ``shadow_features``; no profile scores
# them. No earlier field changes.
# 3.13.0 (ADR-073): the 90-day insider counts take every deal once, by its result, and
# leave out a deal that was registered but never traded.
# 3.14.0 (ADR-079): the two numbers on placed orders pass over the sessions the provider
# never counted and name them. With every session counted they do not change.
FORMULA_VERSION = "ssi-raw-features-3.14.0"
ROOT = Path(__file__).resolve().parents[1]


ALIASES = {
    "revenue": ("IS_NET_REVENUE", "IS_REVENUE", "IS_TOTAL_OPERATING_INCOME", "IS_NET_INTEREST_INCOME", "IS_TOTAL_NET_REVENUE_FROM_INSURANCE_BUSINESS"),
    "gross_profit": ("IS_GROSS_PROFIT", "IS_GROSS_INSURANCE_OPERATING_PROFIT"),
    "net_profit": ("IS_NET_PROFIT_AFTER_TAX_OF_PARENT", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY", "IS_NET_PROFIT_AFTER_TAX", "IS_NET_PROFIT"),
    "net_profit_total": ("IS_NET_PROFIT_AFTER_TAX", "IS_NET_PROFIT", "IS_NET_PROFIT_AFTER_TAX_OF_PARENT", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY"),
    "total_assets": ("BS_TOTAL_ASSETS",),
    "current_assets": ("BS_SHORT_TERM_ASSETS", "BS_CURRENT_ASSETS"),
    "equity": ("BS_EQUITY", "BS_OWNER_S_EQUITY", "BS_OWNERS_EQUITY", "BS_TOTAL_EQUITY"),
    "liabilities": ("BS_TOTAL_LIABILITIES",),
    "current_liabilities": ("BS_SHORT_TERM_LIABILITIES", "BS_CURRENT_LIABILITIES"),
    "debt": ("BS_TOTAL_BORROWINGS", "BS_SHORT_TERM_BORROWINGS", "BS_LONG_TERM_BORROWINGS"),
    "cfo": ("CF_CASH_FLOW_FROM_OPERATING_ACTIVITIES", "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES", "CF_OPERATING"),
}

# FHSC's direct financial-statement endpoint returns one wide record per
# quarter. The older SSI-owned bootstrap uses one item per record. Normalize
# both shapes here; immutable provider rows remain untouched in raw storage.
FHSC_STATEMENT_FIELDS = {
    "balance": (
        ("BS_TOTAL_ASSETS", ("tongcongtaisan", "tongtaisan")),
        ("BS_EQUITY", ("vonchusohuu", "vonchusohuu_tong")),
        ("BS_MINORITY_INTEREST", ("loiichcodongkhongkiemsoat", "loiichcuacodongthieuso_bs")),
        ("BS_TOTAL_LIABILITIES", ("nophaitra", "tongnophaitra")),
        ("BS_SHORT_TERM_ASSETS", ("taisannganhan",)),
        ("BS_SHORT_TERM_LIABILITIES", ("nonganhan",)),
    ),
    "income": (
        ("IS_NET_REVENUE", (
            "doanhthuthuanvebanhangvacungcapdichvu", "tongthunhaphoatdong",
            "doanhthuhoatdong", "doanhthuthuan",
        )),
        ("IS_GROSS_PROFIT", ("loinhuangopvebanhangvacungcapdichvu", "lngop")),
        ("IS_NET_PROFIT_AFTER_TAX_OF_PARENT", (
            "loinhuansauthuecuacongtyme", "codongcuacongtyme",
            "lnsauthuecuachusohuu", "lnstcuacongtyme",
        )),
        ("IS_NET_PROFIT_AFTER_TAX", (
            "loinhuansauthuethunhapdoanhnghiep", "loinhuansauthue",
            "lnsauthue", "lnstthunhapdn",
        )),
    ),
    "cash": (
        ("CF_CASH_FLOW_FROM_OPERATING_ACTIVITIES", (
            "luuchuyentienthuantuhoatdongkinhdoanh",
            "luuchuyentienthuantucachoatdongsxkd",
            "luuchuyenthuantuhoatdongkd", "luuchuyentienthuantuhdkd",
        )),
    ),
}


def normalize_fhsc_statement(rows: list[dict[str, Any]], kind: str, *, annual: bool = False) -> list[dict[str, Any]]:
    """Map observed FHSC wide fields to SSI's independent line-item contract."""
    if kind not in FHSC_STATEMENT_FIELDS:
        raise ValueError(f"SSI_FHSC_STATEMENT_KIND_INVALID:{kind}")
    normalized = []
    for row in rows:
        if _value(row, "item_id", "line_code") is not None:
            normalized.append(row)
            continue
        year = finite(_value(row, "year"))
        quarter = finite(_value(row, "quarter"))
        if year is None or int(year) != year or not 1990 <= year <= 2100:
            continue
        if annual and quarter in (None, 0):
            quarter = 4
        if quarter is None or int(quarter) != quarter or not 1 <= quarter <= 4:
            continue
        period = f"{int(year)}-Q{int(quarter)}"
        for item_id, fields in FHSC_STATEMENT_FIELDS[kind]:
            value = next((number for field in fields if (number := finite(_value(row, field))) is not None), None)
            if value is not None:
                normalized.append({
                    "report_period": period, "item_id": item_id,
                    "item_value": value, "item_unit": "VND", "basis": "FHSC_DIRECT_WIDE",
                })
    return normalized


def finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _value(row: dict[str, Any], *names: str) -> Any:
    normalized = {str(key).lower().replace(" ", "_"): value for key, value in row.items()}
    for name in names:
        if name.lower() in normalized:
            return normalized[name.lower()]
    return None


def _date_text(row: dict[str, Any]) -> str:
    execution = _value(row, "execution")
    if isinstance(execution, dict) and execution.get("date") not in (None, ""):
        return str(execution["date"])[:10]
    value = _value(row, "time", "date", "trading_date", "transaction_date", "report_period", "period")
    return str(value or "")[:10]


def _updated_date(row: dict[str, Any]) -> str:
    """Return the provider observation date for current-endpoint snapshots."""
    value = _value(row, "updated_at", "captured_at", "fetched_at")
    return str(value or "")[:10]


def _period_key(value: Any) -> tuple[int, int] | None:
    text = str(value or "").strip().upper()
    match = re.fullmatch(r"(\d{4})", text)
    if match:
        return int(match.group(1)), 4
    match = re.fullmatch(r"(\d{4})[-/]?Q([1-4])", text)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return int(match.group(1)), (int(match.group(2)) - 1) // 3 + 1
    return None


def _signal_quarter(signal_date: str) -> tuple[int, int]:
    value = date.fromisoformat(signal_date)
    return value.year, (value.month - 1) // 3 + 1


def _statement_rows(rows: list[dict[str, Any]], signal_date: str) -> list[dict[str, Any]]:
    limit = _signal_quarter(signal_date)
    result = []
    for row in rows:
        period = _period_key(_value(row, "report_period", "period"))
        if period and period <= limit:
            result.append(row)
    return result


def _line_series(rows: list[dict[str, Any]], aliases: Iterable[str]) -> list[tuple[tuple[int, int], float]]:
    priority = {item: rank for rank, item in enumerate(aliases)}
    by_period: dict[tuple[int, int], tuple[int, float]] = {}
    for row in rows:
        item = str(_value(row, "item_id", "id", "line_code") or "")
        period = _period_key(_value(row, "report_period", "period"))
        value = finite(_value(row, "item_value", "value"))
        if item in priority and period and value is not None:
            previous = by_period.get(period)
            if previous is None or priority[item] < previous[0]:
                by_period[period] = priority[item], value
    return sorted((period, value) for period, (_, value) in by_period.items())


def _latest(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    return series[-1][1] if series else None


def _ttm(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    return sum(value for _, value in series[-4:]) if len(series) >= 4 else None


def _year_average(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    if not series:
        return None
    current_period, current = series[-1]
    prior = next((value for period, value in reversed(series[:-1]) if period == (current_period[0] - 1, current_period[1])), None)
    return (current + prior) / 2 if prior is not None else current


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    return numerator / denominator if numerator is not None and denominator not in (None, 0) else None


def _growth(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    if len(series) < 5:
        return None
    current_period, current = series[-1]
    prior = next((value for period, value in reversed(series[:-1]) if period == (current_period[0] - 1, current_period[1])), None)
    return current / abs(prior) - (1 if prior > 0 else -1) if prior not in (None, 0) else None


def _is_financial(industry: str | None) -> bool:
    """One financial-sector classifier for features and scoring (ADR-016).

    Delegates to the normalization layer, which already treats consumer and
    personal finance (e.g. EVF) as financial for ratios; the cash-flow
    eligibility here used a shorter list and disagreed for that industry.
    """
    return _normalized_is_financial(industry)


def mean_yearly_profit(income_rows: list[dict[str, Any]], signal_date: str, years: int = 5) -> float | None:
    """Mean parent-company profit of the last ``years`` financial years in the weekly FHSC annual
    reports, in dong (ADR-066); None when one of those years is missing."""
    income = _statement_rows(normalize_fhsc_statement(income_rows, "income", annual=True), signal_date)
    profits = {year: value for (year, _), value in _line_series(income, ALIASES["net_profit"])}
    wanted = range(max(profits) - years + 1, max(profits) + 1) if profits else ()
    return sum(profits[year] for year in wanted) / years if wanted and set(wanted) <= set(profits) else None


def annual_cashflow_seed(
    income_rows: list[dict[str, Any]], cash_rows: list[dict[str, Any]], signal_date: str,
) -> dict[str, Any] | None:
    """Build an SSI-owned annual CFO/profit input from the weekly FHSC raw endpoint."""
    income = _statement_rows(normalize_fhsc_statement(income_rows, "income", annual=True), signal_date)
    cash = _statement_rows(normalize_fhsc_statement(cash_rows, "cash", annual=True), signal_date)
    profits = dict(_line_series(income, ALIASES["net_profit_total"]))
    operating = dict(_line_series(cash, ALIASES["cfo"]))
    common = sorted(set(profits) & set(operating))
    if not common:
        return None
    period = common[-1]
    return {
        "period": f"{period[0]}-Q{period[1]}",
        "cash_flow_operating": operating[period],
        "net_profit_annual": profits[period],
        "source": "FHSC_ANNUAL",
    }


def quarterly_ttm_cashflow_seed(
    income_rows: list[dict[str, Any]], cash_rows: list[dict[str, Any]], signal_date: str,
) -> dict[str, Any] | None:
    """Use four consecutive FHSC quarters only when the annual endpoint fails."""
    income = _statement_rows(normalize_fhsc_statement(income_rows, "income"), signal_date)
    cash = _statement_rows(normalize_fhsc_statement(cash_rows, "cash"), signal_date)
    profits = dict(_line_series(income, ALIASES["net_profit_total"]))
    operating = dict(_line_series(cash, ALIASES["cfo"]))
    common = sorted(set(profits) & set(operating))
    if len(common) < 4:
        return None
    recent = common[-4:]
    ordinals = [year * 4 + quarter for year, quarter in recent]
    if ordinals != list(range(ordinals[0], ordinals[0] + 4)):
        return None
    latest = recent[-1]
    return {
        "period": f"{latest[0]}-Q{latest[1]}",
        "cash_flow_operating": sum(operating[period] for period in recent),
        "net_profit_annual": sum(profits[period] for period in recent),
        "source": "FHSC_QUARTERLY_TTM",
    }


def newest_provider_cashflow_seed(
    annual: dict[str, Any] | None, ttm: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Prefer the newest FHSC period; official annual wins an equal-period tie."""
    candidates = [seed for seed in (ttm, annual) if seed and _period_key(seed.get("period"))]
    return max(candidates, key=lambda seed: (
        _period_key(seed["period"]), seed.get("source") == "FHSC_ANNUAL",
    )) if candidates else None


STATEMENT_SECTOR_RULES = {
    "bank": _normalized_is_bank,
    "insurance_or_personal_finance": _normalized_is_insurance_or_personal_finance,
}


def fundamental_features(
    balance: list[dict[str, Any]], income: list[dict[str, Any]], cash: list[dict[str, Any]],
    signal_date: str, industry: str | None,
    historical_cashflow_seed: dict[str, Any] | None = None,
    historical_cashflow_seed_id: str | None = None,
    provider_annual_cashflow_seed: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw_balance, raw_income, raw_cash = balance, income, cash
    balance = normalize_fhsc_statement(balance, "balance")
    income = normalize_fhsc_statement(income, "income")
    cash = normalize_fhsc_statement(cash, "cash")
    result = canonical_fundamental_features(balance, income, cash, signal_date, industry)
    # ADR-040 dual run on the six ratios; the sector rules (no gross margin
    # for insurers, no net margin for banks and insurers) stay production's.
    library, library_errors, library_period = feature_engine.statement_values(
        raw_balance, raw_income, raw_cash, signal_date, industry, sector_rules=STATEMENT_SECTOR_RULES,
    )
    chosen, parity = feature_engine.reconcile(library, result, library_errors)
    result.update(chosen)
    result["quant_parity_statements"] = {**parity, "library_period": library_period}
    # Library-only ratios, for ``shadow_features`` beside those of the price bars.
    result["shadow_statements"], _, _ = feature_engine.statement_values(
        raw_balance, raw_income, raw_cash, signal_date, industry, stage="shadow", sector_rules=STATEMENT_SECTOR_RULES,
    )
    direct_operating = finite(result.get("cash_flow_operating"))
    financial = _is_financial(industry)
    result.update({
        "cash_flow_source": "FHSC" if direct_operating is not None else None,
        "cash_flow_period": result.get("fundamental_period") if direct_operating is not None else None,
        "cash_flow_basis": "quarterly_provider_raw" if direct_operating is not None else None,
        "cash_flow_bootstrap_used": False,
        "cash_flow_bootstrap_id": None,
        "cash_flow_scoring_eligible": bool(not financial and direct_operating is not None),
        "cash_flow_fallback_reason": None,
    })
    candidates: list[tuple[tuple[int, int], int, str, dict[str, Any], float, float]] = []
    for priority, kind, seed in (
        (0, "bootstrap", historical_cashflow_seed or {}),
        (1, "provider", provider_annual_cashflow_seed or {}),
    ):
        period = _period_key(seed.get("period"))
        operating = finite(seed.get("cash_flow_operating"))
        profit = finite(seed.get("net_profit_annual"))
        if period and period <= _signal_quarter(signal_date) and operating is not None and profit not in (None, 0):
            candidates.append((period, priority, kind, seed, operating, profit))
    if (financial or direct_operating is None) and candidates:
        _, _, kind, seed, operating, profit = max(candidates, key=lambda item: (item[0], item[1]))
        provider = kind == "provider"
        ttm = provider and seed.get("source") == "FHSC_QUARTERLY_TTM"
        result.update({
            "cash_flow_operating": operating,
            # The immutable bootstrap mirrors the historical benchmark cache,
            # whose displayed CFO/LNST contract is rounded to two decimals.
            # Provider-owned annual data keeps its native precision.
            "cash_flow_quality": operating / profit if provider else round(operating / profit, 2),
            "cash_flow_source": ("FHSC_QUARTERLY_TTM" if ttm else "FHSC_ANNUAL") if provider else "SSI_BCTC_HISTORY_BOOTSTRAP",
            "cash_flow_period": str(seed.get("period") or ""),
            "cash_flow_basis": ("quarterly_ttm_provider_raw" if ttm else "annual_provider_raw") if provider else "annual_last_known_good",
            "cash_flow_bootstrap_used": not provider,
            "cash_flow_bootstrap_id": None if provider else (
                historical_cashflow_seed_id or seed.get("bootstrap_id")
            ),
            "cash_flow_scoring_eligible": True,
            "cash_flow_fallback_reason": (
                "financial_sector_quarterly_ttm_policy"
                if ttm and financial else
                "financial_sector_annual_provider_policy"
                if provider and financial else
                "quarterly_cash_flow_unavailable_quarterly_ttm"
                if ttm else
                "quarterly_cash_flow_unavailable_annual_provider"
                if provider else
                "financial_sector_benchmark_policy"
                if financial else
                "fhsc_direct_cash_flow_unavailable"
            ),
        })
    normalized_industry = result.pop("industry", industry)
    result["fundamental_metrics"] = {"industry": normalized_industry}
    result["fundamental_formula_version"] = FORMULA_VERSION
    result["ssi_input_policy_version"] = POLICY_VERSION
    return result



def _ema(values: list[float], span: int) -> float | None:
    if len(values) < span:
        return None
    alpha, result = 2 / (span + 1), values[0]
    for value in values[1:]:
        result = alpha * value + (1 - alpha) * result
    return result


def _rma(values: list[float], length: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) < length:
        return result
    prior = sum(values[:length]) / length
    result[length - 1] = prior
    for index in range(length, len(values)):
        prior = (prior * (length - 1) + values[index]) / length
        result[index] = prior
    return result


def _adx_supertrend(rows: list[dict[str, Any]], length: int = 14, st_length: int = 10, multiplier: float = 3) -> tuple[float | None, float | None]:
    if len(rows) < max(length * 2, st_length + 2):
        return None, None
    highs = [float(row["high"]) for row in rows]
    lows = [float(row["low"]) for row in rows]
    closes = [float(row["close"]) for row in rows]
    tr, plus_dm, minus_dm = [], [], []
    for index in range(len(rows)):
        previous = closes[index - 1] if index else closes[index]
        tr.append(max(abs(highs[index] - lows[index]), abs(highs[index] - previous), abs(lows[index] - previous)))
        up = highs[index] - highs[index - 1] if index else 0
        down = lows[index - 1] - lows[index] if index else 0
        plus_dm.append(up if up > down and up > 0 else 0)
        minus_dm.append(down if down > up and down > 0 else 0)
    atr, plus_avg, minus_avg = _rma(tr, length), _rma(plus_dm, length), _rma(minus_dm, length)
    dx: list[float] = []
    for index in range(length - 1, len(rows)):
        if not atr[index]:
            dx.append(0)
            continue
        plus, minus = 100 * float(plus_avg[index] or 0) / float(atr[index]), 100 * float(minus_avg[index] or 0) / float(atr[index])
        dx.append(100 * abs(plus - minus) / (plus + minus) if plus + minus else 0)
    adx_values = _rma(dx, length)
    adx = next((value for value in reversed(adx_values) if value is not None), None)
    st_atr = _rma(tr, st_length)
    upper: list[float | None] = [None] * len(rows)
    lower: list[float | None] = [None] * len(rows)
    trend: list[float | None] = [None] * len(rows)
    for index in range(len(rows)):
        if st_atr[index] is None:
            continue
        middle = (highs[index] + lows[index]) / 2
        upper[index] = middle + multiplier * float(st_atr[index])
        lower[index] = middle - multiplier * float(st_atr[index])
        if index and upper[index - 1] is not None and closes[index - 1] <= float(upper[index - 1]):
            upper[index] = min(float(upper[index]), float(upper[index - 1]))
        if index and lower[index - 1] is not None and closes[index - 1] >= float(lower[index - 1]):
            lower[index] = max(float(lower[index]), float(lower[index - 1]))
        prior = trend[index - 1] if index else None
        if prior is None:
            trend[index] = lower[index] if closes[index] >= middle else upper[index]
        elif prior == upper[index - 1]:
            trend[index] = lower[index] if closes[index] > float(upper[index]) else upper[index]
        else:
            trend[index] = upper[index] if closes[index] < float(lower[index]) else lower[index]
    return finite(adx), finite(trend[-1])


def _row_time_text(row: dict[str, Any]) -> str:
    """Return a stable chronological key for daily or intraday provider rows."""
    value = _value(row, "time", "datetime", "timestamp", "date", "trading_date")
    return str(value or "").replace("/", "-")


def _normalized_ohlcv(
    rows: list[dict[str, Any]], signal_date: str, *, price_divisor: float = 1.0,
) -> list[dict[str, Any]]:
    if not math.isfinite(price_divisor) or price_divisor <= 0:
        raise ValueError("SSI_OHLCV_PRICE_DIVISOR_INVALID")
    normalized: dict[str, dict[str, Any]] = {}
    # SSI returns intraday bars newest-first. Always collapse oldest to newest
    # so the session open and latest close retain their market meaning.
    for row in sorted(rows, key=_row_time_text):
        values = {key: finite(_value(row, key)) for key in ("open", "high", "low", "close", "volume")}
        day = _date_text(row)
        if not day or day > signal_date or any(values[key] is None for key in values):
            continue
        for key in ("open", "high", "low", "close"):
            values[key] = float(values[key]) / price_divisor
        current = normalized.get(day)
        if current is None:
            normalized[day] = {"date": day, **values}
            continue
        current["high"] = max(float(current["high"]), float(values["high"]))
        current["low"] = min(float(current["low"]), float(values["low"]))
        current["close"] = values["close"]
        current["volume"] = float(current["volume"]) + float(values["volume"])
    return [normalized[key] for key in sorted(normalized)]


def merge_ohlcv_rows(
    daily_rows: list[dict[str, Any]], intraday_rows: list[dict[str, Any]], signal_date: str,
    *, intraday_price_divisor: float = 1.0,
) -> list[dict[str, Any]]:
    """Collapse raw bars to daily sessions; live bars replace any same-day daily row."""
    merged = {row["date"]: row for row in _normalized_ohlcv(daily_rows, signal_date)}
    merged.update({
        row["date"]: row
        for row in _normalized_ohlcv(
            intraday_rows, signal_date, price_divisor=intraday_price_divisor,
        )
    })
    return [merged[key] for key in sorted(merged)]


def _intraday_turnover_bil(rows: list[dict[str, Any]], signal_date: str) -> float | None:
    """Sum bar close x volume from SSI raw, returning billions of VND."""
    values = []
    for row in rows:
        if _date_text(row) != signal_date:
            continue
        close = finite(_value(row, "close"))
        volume = finite(_value(row, "volume"))
        if close is not None and volume is not None:
            values.append(close * volume)
    return sum(values) / 1_000_000_000 if values else None


def _exact_session_turnover_bil(rows: list[dict[str, Any]], signal_date: str) -> float | None:
    """Official matched session value from SSI session stats, in billions of VND.

    Same fields and precedence as Gen 6 ``session_turnover_value``: matched
    value only (put-through deals excluded), dated to the signal session.
    """
    current = [row for row in rows if _date_text(row).replace("/", "-") == signal_date]
    if not current:
        return None
    value = finite(_value(current[-1], "total_value", "total_match_value", "matched_value"))
    return value / 1_000_000_000 if value is not None else None


def foreign_intraday_ratio(ff_intra_net: Any, session_turnover_bil: Any) -> float | None:
    """Gen 6 definition: net foreign value over session turnover.

    The net includes put-through deals while turnover is matched value only,
    so |ratio| > 1 is not a meaningful share of turnover and is withheld.
    """
    net = finite(ff_intra_net)
    turnover = finite(session_turnover_bil)
    if net is None or turnover is None or turnover <= 0:
        return None
    ratio = net / (turnover * 1_000_000_000)
    return ratio if abs(ratio) <= 1 else None


def _ema_series(values: list[float], span: int) -> list[float]:
    if not values:
        return []
    alpha = 2 / (span + 1)
    result = [values[0]]
    for value in values[1:]:
        result.append(alpha * value + (1 - alpha) * result[-1])
    return result


def _rsi(values: list[float], length: int = 14) -> float | None:
    if len(values) <= length:
        return None
    changes = [current - previous for previous, current in zip(values, values[1:])]
    gains = [max(change, 0) for change in changes]
    losses = [max(-change, 0) for change in changes]
    average_gain, average_loss = _rma(gains, length)[-1], _rma(losses, length)[-1]
    if average_gain is None or average_loss is None:
        return None
    if average_loss == 0:
        return 100.0
    relative_strength = float(average_gain) / float(average_loss)
    return 100 - 100 / (1 + relative_strength)


def _atr(high: list[float], low: list[float], close: list[float], length: int = 14) -> float | None:
    if len(close) < length:
        return None
    true_range = [high[0] - low[0]]
    for index in range(1, len(close)):
        true_range.append(max(
            high[index] - low[index],
            abs(high[index] - close[index - 1]),
            abs(low[index] - close[index - 1]),
        ))
    return finite(_rma(true_range, length)[-1])


def _obv(close: list[float], volume: list[float]) -> float | None:
    if not close:
        return None
    result = float(volume[0]) if volume else 0.0
    for index in range(1, len(close)):
        if close[index] > close[index - 1]:
            result += volume[index]
        elif close[index] < close[index - 1]:
            result -= volume[index]
    return result


# ADR-060: how far a series is below its highest close of the last 60 sessions.
FALL_SESSIONS = 60
FALL_MIN_SESSIONS = 20


def fall_from_high(close: list[float]) -> tuple[float | None, float | None]:
    """Highest close of the last 60 sessions, the newest included, and the newest close below
    it in percent (0 at the high). None with fewer than 20 sessions."""
    if len(close) < FALL_MIN_SESSIONS:
        return None, None
    high = max(close[-FALL_SESSIONS:])
    return high, (close[-1] / high - 1) * 100 if high > 0 else None


def technical_features(rows: list[dict[str, Any]], index_return20: float | None, signal_date: str) -> dict[str, Any]:
    data = _normalized_ohlcv(rows, signal_date)
    if not data:
        return {}
    close = [float(row["close"]) for row in data]
    high = [float(row["high"]) for row in data]
    low = [float(row["low"]) for row in data]
    volume = [float(row["volume"]) for row in data]
    price = close[-1]
    ret20 = (price / close[-21] - 1) * 100 if len(close) >= 21 and close[-21] else None
    ema20, ema50, ema200 = _ema(close, 20), _ema(close, 50), _ema(close, 200)
    rsi14, atr14, obv = _rsi(close), _atr(high, low, close), _obv(close, volume)
    high14, low14 = (max(high[-14:]), min(low[-14:])) if len(data) >= 14 else (None, None)
    stoch = (price - low14) / (high14 - low14) * 100 if high14 is not None and high14 != low14 else None
    mid = sum(close[-20:]) / 20 if len(close) >= 20 else None
    std = math.sqrt(sum((value - mid) ** 2 for value in close[-20:]) / 20) if mid is not None else None
    lower, upper = (mid - 2 * std, mid + 2 * std) if mid is not None and std is not None else (None, None)
    high52, low52 = max(high[-252:]), min(low[-252:])
    vol_mean = sum(volume[-20:]) / min(20, len(volume))
    previous_volume = sum(volume[-5:-1]) / 4 if len(volume) >= 5 else None
    adx, supertrend = _adx_supertrend(data)
    ema12_series, ema26_series = _ema_series(close, 12), _ema_series(close, 26)
    macd_series = [fast - slow for fast, slow in zip(ema12_series, ema26_series)]
    macd_signal_series = _ema_series(macd_series, 9)
    macd = macd_series[-1] if macd_series else None
    macd_signal = macd_signal_series[-1] if macd_signal_series else None
    money_flow = []
    for current_high, current_low, current_close, current_volume in zip(high, low, close, volume):
        spread = current_high - current_low
        multiplier = ((current_close - current_low) - (current_high - current_close)) / spread if spread else 0
        money_flow.append(multiplier * current_volume)
    cmf_denominator = sum(volume[-20:])
    cmf = sum(money_flow[-20:]) / cmf_denominator if cmf_denominator else None
    session_turnover = price * volume[-1] / 1_000_000
    average_turnover = sum(c * v for c, v in zip(close[-20:], volume[-20:])) / min(20, len(close)) / 1_000_000
    # ADR-040 dual run: the library value where it agrees with the code above,
    # else the code above; every field after this point reads the chosen value.
    legacy = {
        "ema20": ema20, "ema50": ema50, "ema200": ema200, "rsi_14": rsi14, "atr_14": atr14, "obv": obv,
        "macd": macd, "macd_signal": macd_signal, "willr_14": stoch - 100 if stoch is not None else None,
        "stoch_k": stoch, "bb_mid": mid, "bb_lower": lower, "bb_upper": upper, "cmf": cmf,
        "adx": adx, "supertrend": supertrend,
    }
    library, library_errors = feature_engine.bar_values("bars", data)
    chosen, parity = feature_engine.reconcile(library, legacy, library_errors)
    shadow, _ = feature_engine.bar_values("bars", data, stage="shadow")
    value = {**legacy, **chosen}
    ema20, ema50, ema200 = value["ema20"], value["ema50"], value["ema200"]
    rsi14, atr14, obv = value["rsi_14"], value["atr_14"], value["obv"]
    macd, macd_signal, cmf = value["macd"], value["macd_signal"], value["cmf"]
    mid, lower, upper = value["bb_mid"], value["bb_lower"], value["bb_upper"]
    adx, supertrend = value["adx"], value["supertrend"]
    bb_raw = (price - lower) / (upper - lower) if lower is not None and upper is not None and upper != lower else None
    bb = max(0.0, min(1.0, bb_raw)) if bb_raw is not None else None
    return {
        "price": price, "entry": price,
        "previous_close": close[-2] if len(close) >= 2 else None,
        "ema20": ema20, "ema50": ema50, "ema200": ema200,
        "rsi_14": rsi14, "atr_14": atr14,
        "atr_pct": atr14 / price * 100 if atr14 is not None and price else None,
        "obv": obv, "macd": macd, "macd_signal": macd_signal,
        "macd_histogram": macd - macd_signal if macd is not None and macd_signal is not None else None,
        "return_20d": ret20,
        "return_60d": (price / close[-FALL_SESSIONS - 1] - 1) * 100 if len(close) > FALL_SESSIONS and close[-FALL_SESSIONS - 1] else None,
        "drawdown_60d_pct": fall_from_high(close)[1],
        "willr_14": value["willr_14"],
        "stoch_k": value["stoch_k"], "cmf": cmf,
        "bb_mid": mid, "bb_lower": lower, "bb_upper": upper, "bb_position": bb,
        "price_vs_ema200_pct": (price / ema200 - 1) * 100 if ema200 else None,
        "relative_return_20d": ret20 - index_return20 if ret20 is not None and index_return20 is not None else None,
        "high_52w": high52, "low_52w": low52,
        "position_52w": (price - low52) / (high52 - low52) if high52 != low52 else None,
        "adx": adx, "supertrend": supertrend,
        "vol_ma_ratio": volume[-1] / vol_mean if vol_mean else None,
        "of_vol_spike_pct": volume[-1] / previous_volume * 100 - 100 if previous_volume else None,
        "adtv_bil": session_turnover, "session_turnover_bil": session_turnover,
        "adtv_20d_bil": average_turnover, "session_volume": volume[-1],
        "stop": price - 1.5 * atr14 if atr14 is not None else None,
        "tp1": price + 2 * atr14 if atr14 is not None else None,
        "tp2": price + 3 * atr14 if atr14 is not None else None,
        "ohlcv_as_of": data[-1]["date"], "technical_formula_version": FORMULA_VERSION,
        "quant_parity": parity, "shadow_features": shadow,
    }

def _net_value(row: dict[str, Any], prefix: str = "foreign") -> float | None:
    return canonical_net_value(row, prefix)


def _sum_net(rows: list[dict[str, Any]], count: int, *, prefix: str = "foreign") -> float | None:
    values = [
        value for row in sorted(rows, key=_date_text)[-count:]
        if (value := _net_value(row, prefix)) is not None
    ]
    return sum(values) if values else None


def _nested_total_value(row: dict[str, Any], side: str) -> float | None:
    payload = _value(row, side)
    if not isinstance(payload, dict):
        return None
    total = payload.get("total")
    if isinstance(total, dict):
        nested = finite(total.get("value"))
        if nested is not None:
            return nested
    return finite(payload.get("value"))


FOREIGN_MOMENTUM_ROWS = 20
FOREIGN_MOMENTUM_MIN_ROWS = 5


def foreign_momentum(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Inputs of the old v4 ``ff_score`` momentum term (ADR-025).

    The old snapshot (``steps/v2f_step_snapshot.py``) took the daily foreign
    net series, fitted a least-squares slope over it (``ff_trend``) and took
    the 5-session average minus the whole-window average (``ff_acceleration``),
    both in VND billion rounded to 2 decimals. The window here is the same
    20 sessions as ``foreign_net_20d``. Fewer than 5 sessions: no momentum.
    """
    values = [
        value for row in sorted(rows, key=_date_text)[-FOREIGN_MOMENTUM_ROWS:]
        if (value := _net_value(row)) is not None
    ]
    count = len(values)
    if count < FOREIGN_MOMENTUM_MIN_ROWS:
        return {"foreign_trend_20d": None, "foreign_accel_5v20": None, "foreign_momentum_rows": count}
    mean_x = (count - 1) / 2
    mean_y = sum(values) / count
    sxx = sum((index - mean_x) ** 2 for index in range(count))
    sxy = sum((index - mean_x) * (value - mean_y) for index, value in enumerate(values))
    slope = sxy / sxx
    accel = round((sum(values[-5:]) / 5 - mean_y) / 1_000_000_000, 2) if mean_y != 0 else 0.0
    return {
        "foreign_trend_20d": round(slope / 1_000_000_000, 2),
        "foreign_accel_5v20": accel,
        "foreign_momentum_rows": count,
    }


def foreign_room_features(session: list[dict[str, Any]], signal_date: str | None) -> dict[str, Any]:
    """Foreign ownership room (display only).

    SSI session statistics are end-of-day rows, so an intraday release has no
    row for the running session: the latest session up to ``signal_date``
    that carries both room figures is shown, with its date.
    """
    for row in sorted(session, key=_date_text, reverse=True):
        if signal_date and _date_text(row) > signal_date:
            continue
        remaining = finite(_value(row, "remain_foreign_room"))
        total = finite(_value(row, "total_foreign_room"))
        if remaining is not None and total is not None and total > 0 and 0 <= remaining <= total:
            return {
                "foreign_room_remaining_shares": remaining, "foreign_room_total_shares": total,
                "foreign_room_remaining_pct": remaining / total * 100, "foreign_room_as_of": _date_text(row),
            }
    return dict.fromkeys((
        "foreign_room_remaining_shares", "foreign_room_total_shares",
        "foreign_room_remaining_pct", "foreign_room_as_of",
    ))


def valuation_features(
    price_kvnd: Any, listed_shares: Any, fundamentals: dict[str, Any],
) -> dict[str, Any]:
    """Market cap, EPS, P/E and P/B from SSI price, listed shares and FHSC TTM.

    Display only (ADR-025). P/E uses parent-company profit over the last four
    quarters and keeps its sign, so a loss shows as a negative P/E. P/B uses
    the latest parent-company equity.
    """
    price = finite(price_kvnd)
    shares = finite(listed_shares)
    profit = finite(fundamentals.get("net_profit_ttm"))
    equity = finite(fundamentals.get("equity_parent_latest"))
    result: dict[str, Any] = {
        "listed_shares": shares if shares and shares > 0 else None,
        "market_cap_bil": None, "eps_ttm": None, "pe_ttm": None, "pb": None, "book_value_per_share": None,
    }
    if not shares or shares <= 0:
        return result
    if profit is not None:
        result["eps_ttm"] = profit / shares
    if equity is not None:
        result["book_value_per_share"] = equity / shares
    if price is None or price <= 0:
        return result
    market_cap = price * 1000 * shares
    result["market_cap_bil"] = market_cap / 1_000_000_000
    result["pe_ttm"] = market_cap / profit if profit not in (None, 0) else None
    result["pb"] = market_cap / equity if equity not in (None, 0) else None
    return result


def _sum_field(rows: list[dict[str, Any]], count: int, *names: str) -> float | None:
    side = "buy" if any("buy" in name for name in names) else "sell" if any("sell" in name for name in names) else None
    values = []
    for row in sorted(rows, key=_date_text)[-count:]:
        number = finite(_value(row, *names))
        if number is None and side:
            number = _nested_total_value(row, side)
        if number is not None:
            values.append(number)
    return sum(values) if values else None


def _book_value(book: dict[str, Any], side: str, level: int, field: str) -> float | None:
    """One price or volume of an order book, from its flat or its nested shape."""
    flat = finite(_value(book, f"{side}_{field}_{level}", f"{side}_{'vol' if field == 'volume' else field}_{level}"))
    if flat is not None:
        return flat
    levels = _value(book, "bids" if side == "bid" else "asks")
    nested = levels[level - 1] if isinstance(levels, list) and len(levels) >= level else None
    return finite(nested.get(field)) if isinstance(nested, dict) else None


def flow_features(
    foreign: list[dict[str, Any]], proprietary: list[dict[str, Any]],
    insider: list[dict[str, Any]], order_book: list[dict[str, Any]],
    session: list[dict[str, Any]], active_session: list[dict[str, Any]] | None = None,
    signal_date: str | None = None, current_price: float | None = None,
    trade_counts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    buy = sell = unclassified = 0
    for row in insider:
        kind = str(_value(row, "transaction_type", "deal_type", "type", "side") or "").lower()
        if any(word in kind for word in ("mua", "buy", "purchase", "acqui")):
            buy += 1
        elif any(word in kind for word in ("ban", "sell", "dispos")):
            sell += 1
        else:
            unclassified += 1

    current_foreign = [row for row in foreign if not signal_date or _date_text(row) == signal_date]
    ff_intra_net = _net_value(current_foreign[-1]) if current_foreign else None
    current_session = [row for row in session if not signal_date or _date_text(row) == signal_date]
    session_turnover = finite(_value(current_session[-1], "total_value", "total_trading_value", "total_match_value", "total_deal_value")) if current_session else None
    ff_intra_ratio = ff_intra_net / session_turnover if ff_intra_net is not None and session_turnover else None

    average = None
    trade_size_source = None
    current_trade_counts = [row for row in (trade_counts or []) if not signal_date or _date_text(row) == signal_date]
    if current_trade_counts:
        row = current_trade_counts[-1]
        buy_volume = finite(_value(row, "total_buy_trade_volume")) or 0
        sell_volume = finite(_value(row, "total_sell_trade_volume")) or 0
        buy_count = finite(_value(row, "total_buy_trade")) or 0
        sell_count = finite(_value(row, "total_sell_trade")) or 0
        count = buy_count + sell_count
        if count > 0 and buy_volume + sell_volume > 0:
            average = (buy_volume + sell_volume) / count
            trade_size_source = "SSI_V2_DAILY_STOCK_PRICE"
    if current_session:
        row = current_session[-1]
        # V3 securitiesSummary totalBuy/totalSell count placed orders and
        # totalTradeBuy/totalTradeSell are their shares (ADR-059), not trades.
        # Only explicitly counted SSI observations can supply this denominator.
        volume_value = (finite(_value(row, "total_buy_trade_volume")) or 0) + (finite(_value(row, "total_sell_trade_volume")) or 0)
        count = (finite(_value(row, "total_buy_trade")) or 0) + (finite(_value(row, "total_sell_trade")) or 0)
        if average is None and count > 0 and volume_value > 0:
            average = volume_value / count
            trade_size_source = "SSI_SESSION_STATS"
    # A current fetch can still return the prior session's trade counts.
    # Match the provider's dated observation, not the HTTP fetch timestamp.
    current_active = [
        row for row in (active_session or [])
        if not signal_date
        or _date_text(row) == signal_date
        or (not _date_text(row) and _updated_date(row) == signal_date)
    ]
    if average is None and current_active:
        row = current_active[-1]
        buy_payload = _value(row, "buy") if isinstance(_value(row, "buy"), dict) else {}
        sell_payload = _value(row, "sell") if isinstance(_value(row, "sell"), dict) else {}
        buy_volume = finite(_value(row, "active_buy_volume"))
        sell_volume = finite(_value(row, "active_sell_volume"))
        buy_count = finite(_value(row, "buy_order_count"))
        sell_count = finite(_value(row, "sell_order_count"))
        volume_value = (buy_volume if buy_volume is not None else finite(buy_payload.get("volume")) or 0) + (sell_volume if sell_volume is not None else finite(sell_payload.get("volume")) or 0)
        count = (buy_count if buy_count is not None else finite(buy_payload.get("order_count")) or 0) + (sell_count if sell_count is not None else finite(sell_payload.get("order_count")) or 0)
        average = volume_value / count if count else None
        trade_size_source = "FHSC_ACTIVE_SESSION" if average else None

    bid_volume = ask_volume = 0.0
    bid_price = ask_price = None
    observed_bid_volume = observed_ask_volume = None
    observed_bid_price = observed_ask_price = None
    price = finite(current_price)
    if order_book:
        row = order_book[-1]
        observed_bid_volume = _book_value(row, "bid", 1, "volume")
        observed_ask_volume = _book_value(row, "ask", 1, "volume")
        observed_bid_price = _book_value(row, "bid", 1, "price")
        observed_ask_price = _book_value(row, "ask", 1, "price")
        if observed_bid_price and price and observed_bid_price > price * 10:
            observed_bid_price /= 1000
        if observed_ask_price and price and observed_ask_price > price * 10:
            observed_ask_price /= 1000
        if price:
            for level in (1, 2, 3):
                level_bid_price = _book_value(row, "bid", level, "price")
                level_ask_price = _book_value(row, "ask", level, "price")
                level_bid_volume = _book_value(row, "bid", level, "volume")
                level_ask_volume = _book_value(row, "ask", level, "volume")
                if level_bid_price and level_bid_price > price * 10:
                    level_bid_price /= 1000
                if level_ask_price and level_ask_price > price * 10:
                    level_ask_price /= 1000
                if level_bid_price and level_bid_volume and price * .98 <= level_bid_price <= price * 1.02 and level_bid_volume > bid_volume:
                    bid_volume, bid_price = level_bid_volume, level_bid_price
                if level_ask_price and level_ask_volume and price * .98 <= level_ask_price <= price * 1.02 and level_ask_volume > ask_volume:
                    ask_volume, ask_price = level_ask_volume, level_ask_price
    bid_multiple = bid_volume / average if bid_volume and average else None
    ask_multiple = ask_volume / average if ask_volume and average else None
    def depth_band(value: float) -> int:
        return 3 if value / average >= 250 else 2 if value / average >= 100 else 1 if value / average >= 40 else 0
    depth_score = float(max(-3, min(3, depth_band(bid_volume) - depth_band(ask_volume)))) if order_book and price and average else None

    proprietary_nets = [
        value for row in sorted(proprietary, key=_date_text)[-20:]
        if (value := _net_value(row, "proprietary")) is not None
    ]
    depth_ready = depth_score is not None
    has_observed_book = any(value is not None for value in (
        observed_bid_price, observed_bid_volume, observed_ask_price, observed_ask_volume,
    ))
    depth_status = (
        "live_scored" if depth_ready else
        "missing_trade_size" if has_observed_book and average is None else
        "missing_order_book"
    )
    insider_as_of = _date_text(sorted(insider, key=_date_text)[-1]) if insider else None
    return {
        **foreign_momentum(foreign), **foreign_room_features(session, signal_date),
        "foreign_net_5d": _sum_net(foreign, 5), "foreign_net_20d": _sum_net(foreign, 20),
        "foreign_buy_5d": _sum_field(foreign, 5, "foreign_buy_value", "buy_val", "buy_value", "total_foreign_buy_value", "fr_buy_value_total"),
        "foreign_sell_5d": _sum_field(foreign, 5, "foreign_sell_value", "sell_val", "sell_value", "total_foreign_sell_value", "fr_sell_value_total"),
        "foreign_as_of": _date_text(current_foreign[-1]) if current_foreign else None,
        "ff_intra_net": ff_intra_net, "ff_intra_ratio": ff_intra_ratio,
        "proprietary_net_5d": sum(proprietary_nets[-5:]) if proprietary_nets else None,
        "proprietary_net_20d": sum(proprietary_nets) if proprietary_nets else None,
        "proprietary_net_prev_5d": sum(proprietary_nets[-10:-5]) if len(proprietary_nets) >= 10 else None,
        "proprietary_usable_rows": len(proprietary_nets),
        "proprietary_as_of": _date_text(sorted(proprietary, key=_date_text)[-1]) if proprietary else None,
        "insider_buy_count": buy if insider else None, "insider_sell_count": sell if insider else None,
        "insider_unclassified_count": unclassified if insider else None,
        "insider_as_of": insider_as_of or None,
        "depth_wall_score": depth_score,
        # Keep the observed book below even when the scoring bundle is
        # incomplete. The depth_* fields represent only the wall actually
        # used for scoring, matching the Gen 6 display contract.
        "depth_bid_price": bid_price if depth_ready else None,
        "depth_bid_volume": (bid_volume or None) if depth_ready else None,
        "depth_ask_price": ask_price if depth_ready else None,
        "depth_ask_volume": (ask_volume or None) if depth_ready else None,
        "depth_bid_ask_ratio": (bid_volume / ask_volume if ask_volume else None) if depth_ready else None,
        "depth_average_trade_size": average,
        "depth_bid_multiple": bid_multiple, "depth_ask_multiple": ask_multiple,
        "order_book_bid_price": observed_bid_price, "order_book_bid_volume": observed_bid_volume,
        "order_book_ask_price": observed_ask_price, "order_book_ask_volume": observed_ask_volume,
        "depth_trade_size_source": trade_size_source,
        "depth_status": depth_status,
        "order_book_observed_source": "FHSC" if order_book else None,
        "order_flow_source": "SSI_OHLCV_PHASE_VOLUME",
        "flow_formula_version": FORMULA_VERSION,
    }

ORDER_BOOK_CACHE_SOURCE = "FHSC_RAW_SESSION_CACHE"


def order_book_source_label(envelope: dict[str, Any] | None, observed_source: str | None) -> str | None:
    """Name an order book reused from an earlier release of the same session.

    A daily release has no order-book file; the reader then takes the book
    from the latest release of the same session whose book was observed
    before the 14:45 close (ADR-023, ``resolved_from_release_id``).
    That book is a cache, not a fresh read, and Gen 6 labels it so. Same label
    here keeps the source auditable and the two lanes' display equal.
    """
    if not observed_source:
        return None
    return ORDER_BOOK_CACHE_SOURCE if (envelope or {}).get("resolved_from_release_id") else observed_source


# ── ADR-016/017 tape depth and windowed insider (production since ADR-017) ──
TAPE_MIN_ACTIVE_TRADES = 30
# ADR-020: a tape that missed part of the session (late join, reconnect gap)
# is still used when the missing shares are exactly accounted for and the
# captured ticks cover at least this share of the session volume. The average
# trade size then comes from the captured trades only; the missing part is
# dropped, never imputed.
TAPE_MIN_PARTIAL_COVERAGE = 0.5
INSIDER_WINDOW_DAYS = 90
TAPE_DEPTH_FIELDS = (
    "depth_tape_wall_score", "depth_tape_status", "depth_tape_average_trade_size",
    "depth_tape_bid_price", "depth_tape_bid_volume", "depth_tape_ask_price", "depth_tape_ask_volume",
    "depth_tape_bid_multiple", "depth_tape_ask_multiple", "depth_tape_active_trades",
    "depth_tape_volume_coverage", "depth_tape_observed_at", "depth_tape_snapshot_kind",
    "depth_tape_snapshot_label", "depth_tape_snapshot_sha256", "depth_tape_min_active_trades",
    "depth_tape_quality", "depth_tape_pre_join_volume", "depth_tape_missed_volume",
    "depth_tape_first_tick_at", "depth_tape_min_coverage",
)
# ADR-025: active buy/sell trade counts of the same-session tape, the input of
# the old v4 order-flow buy-pressure flag. ``of_tape_usable`` holds only when
# the tape row is complete or its gap is exactly accounted (the depth rule).
ORDER_FLOW_TAPE_FIELDS = (
    "of_tape_buy_trades", "of_tape_sell_trades", "of_tape_unclassified_trades",
    "of_tape_total_trades", "of_tape_usable",
)
INSIDER_WINDOW_FIELDS = (
    "insider_90d_buy_count", "insider_90d_sell_count", "insider_90d_net_shares",
    "insider_90d_status", "insider_window_days", "insider_source_release_id",
)


def tape_row_complete(row: dict[str, Any]) -> bool:
    """Recompute completeness from the embedded counters; never trust a flag alone."""
    reference = finite(row.get("reference_cumulative_volume"))
    captured = sum(finite(row.get(key)) or 0 for key in (
        "total_buy_trade_volume", "total_sell_trade_volume", "unclassified_trade_volume"))
    return bool(
        row.get("complete") is True and reference is not None and reference > 0
        and captured == reference and finite(row.get("captured_volume")) == reference
        and all(finite(row.get(key)) == 0 for key in (
            "pre_join_volume", "missed_volume", "no_cumulative_ticks", "inconsistent"))
    )


def tape_row_accounted(row: dict[str, Any]) -> bool:
    """Every share is either captured or a known, counted gap (ADR-020).

    Captured ticks + volume before the join + volume lost in reconnect gaps
    must add up to the provider's cumulative session volume, with no tick of
    unknown size or contradictory cumulative. Then the captured ticks are a
    clean sample of the session, only shorter than the full session.
    """
    reference = finite(row.get("reference_cumulative_volume"))
    captured = finite(row.get("captured_volume"))
    traded = sum(finite(row.get(key)) or 0 for key in (
        "total_buy_trade_volume", "total_sell_trade_volume", "unclassified_trade_volume"))
    pre_join = finite(row.get("pre_join_volume")) or 0
    missed = finite(row.get("missed_volume")) or 0
    return bool(
        reference is not None and reference > 0 and captured is not None and captured > 0
        and captured == traded and captured + pre_join + missed == reference
        # A row whose counters show no gap must also carry the collector's flag.
        and (pre_join + missed > 0 or row.get("complete") is True)
        and all(finite(row.get(key)) == 0 for key in ("no_cumulative_ticks", "inconsistent"))
    )


def tape_depth_features(
    envelope: dict[str, Any] | None, order_book: list[dict[str, Any]], signal_date: str,
    current_price: float | None, *, min_active_trades: int = TAPE_MIN_ACTIVE_TRADES,
    min_coverage: float = TAPE_MIN_PARTIAL_COVERAGE,
) -> dict[str, Any]:
    """depth_wall with the same-session SSI trade tape as denominator (ADR-017/020).

    The wall formula is ``flow_features`` itself; only the denominator source
    changes. A complete tape scores as ``tape_scored``. A tape that missed part
    of the session scores as ``tape_partial_scored`` when the missing shares
    are exactly accounted for and the captured part covers ``min_coverage`` of
    the session volume; the average trade size then uses the captured trades
    only. Both need enough active trades for a stable average.
    """
    result: dict[str, Any] = dict.fromkeys(TAPE_DEPTH_FIELDS + ORDER_FLOW_TAPE_FIELDS)
    result["of_tape_usable"] = False
    result["depth_tape_min_active_trades"] = min_active_trades
    result["depth_tape_min_coverage"] = min_coverage
    envelope = envelope or {}
    selection = envelope.get("tape_selection") or {}
    result.update({
        "depth_tape_snapshot_kind": selection.get("kind"),
        "depth_tape_snapshot_label": selection.get("label"),
        "depth_tape_snapshot_sha256": selection.get("sha256"),
    })
    rows = list(envelope.get("rows") or []) if envelope.get("status") == "success" else []
    row = next((item for item in reversed(rows) if _date_text(item) == signal_date), None)
    if row is None:
        result["depth_tape_status"] = "tape_other_session" if rows else "tape_missing"
        return result
    buy_trades = int(finite(row.get("total_buy_trade")) or 0)
    sell_trades = int(finite(row.get("total_sell_trade")) or 0)
    unclassified_trades = int(finite(row.get("unclassified_trade")) or 0)
    active = buy_trades + sell_trades
    result.update({
        "of_tape_buy_trades": buy_trades, "of_tape_sell_trades": sell_trades,
        "of_tape_unclassified_trades": unclassified_trades,
        "of_tape_total_trades": active + unclassified_trades,
    })
    reference = finite(row.get("reference_cumulative_volume"))
    captured = finite(row.get("captured_volume"))
    coverage = captured / reference if captured is not None and reference else None
    result.update({
        "depth_tape_active_trades": active,
        "depth_tape_volume_coverage": coverage,
        "depth_tape_observed_at": row.get("observed_at"),
        "depth_tape_pre_join_volume": finite(row.get("pre_join_volume")),
        "depth_tape_missed_volume": finite(row.get("missed_volume")),
        "depth_tape_first_tick_at": row.get("first_tick_at"),
    })
    if tape_row_complete(row):
        result["depth_tape_quality"] = "complete"
    elif tape_row_accounted(row) and coverage is not None and coverage >= min_coverage:
        result["depth_tape_quality"] = "partial"
    else:
        result["depth_tape_status"] = "tape_incomplete"
        return result
    result["of_tape_usable"] = True
    if active < min_active_trades:
        result["depth_tape_status"] = "tape_thin"
        return result
    depth = flow_features([], [], [], order_book, [], None, signal_date, current_price, trade_counts=[row])
    result["depth_tape_average_trade_size"] = depth["depth_average_trade_size"]
    if depth["depth_wall_score"] is None:
        result["depth_tape_status"] = "missing_order_book"
        return result
    result.update({
        "depth_tape_wall_score": depth["depth_wall_score"],
        "depth_tape_status": "tape_scored" if result["depth_tape_quality"] == "complete" else "tape_partial_scored",
        "depth_tape_bid_price": depth["depth_bid_price"], "depth_tape_bid_volume": depth["depth_bid_volume"],
        "depth_tape_ask_price": depth["depth_ask_price"], "depth_tape_ask_volume": depth["depth_ask_volume"],
        "depth_tape_bid_multiple": depth["depth_bid_multiple"], "depth_tape_ask_multiple": depth["depth_ask_multiple"],
    })
    return result


# ── ADR-059: placed orders before this session, buying pressure inside it ──
# SSI's session statistics count every order placed, filled or not: ``total_buy`` /
# ``total_sell`` orders for ``total_trade_buy`` / ``total_trade_sell`` shares. The
# provider fills a session in only the next morning (0 until then), so the sessions
# before ``signal_date`` are used and every run of a day sees the same numbers.
# ADR-079: some sessions it never fills in, 13 of the 613 from 07/2024 to 12/2026 and once three in
# a row; FHSC publishes the same counts with the same holes. Such a session is passed over. Three
# counted sessions of the ten still come closer to the full number than a score without this group;
# two do not.
ORDER_SIZE_SESSIONS = 10
BUY_DEMAND_SESSIONS = 3
BUY_DEMAND_MIN_SESSIONS = 2
PLACED_ORDER_MIN_SESSIONS = 3
PLACED_ORDER_FIELDS = (
    "order_size_ratio_10", "buy_demand_ratio_3", "buy_demand_from", "placed_orders_as_of", "placed_orders_blank",
)
BOOK_LEVELS = (1, 2, 3)
# ADR-064: what is usual for a stock is the median over its last 10 sessions with an order
# book, of the median inside each of them; fewer than 4 sessions say nothing.
USUAL_BOOK_SESSIONS = 10
USUAL_BOOK_MIN_SESSIONS = 4
# Both sides of the "how many times the usual" question get 1% of the usual daily volume added,
# so that one small order next to a nearly empty book is not a wall.
WALL_BASE_SHARE = .01
SESSION_PRESSURE_FIELDS = (
    "active_buy_share", "book_bid_share_3", "book_bid_share_usual", "book_bid_share_gap",
    "bid_wall_vs_usual", "ask_wall_vs_usual", "wall_balance", "usual_book_sessions",
)


def _placed_orders(row: dict[str, Any]) -> tuple[float, float] | None:
    """Of one session: shares per placed buy order over shares per placed sell order, and the shares
    placed to buy. None until the provider has counted the orders."""
    placed = [finite(row.get(key)) for key in ("total_buy", "total_sell", "total_trade_buy", "total_trade_sell")]
    if any(value is None or value <= 0 for value in placed):
        return None
    buy_orders, sell_orders, buy_shares, sell_shares = placed
    return (buy_shares / buy_orders) / (sell_shares / sell_orders), buy_shares


def placed_order_features(
    session: list[dict[str, Any]], session_dates: Iterable[str], signal_date: str,
) -> dict[str, Any]:
    """Who placed the larger orders, and how much was asked for, before ``signal_date``.

    ``order_size_ratio_10``: shares per placed buy order over shares per placed sell order, geometric
    mean of the last 10 market sessions. Above 1 the larger orders are on the buy side.
    ``buy_demand_ratio_3``: shares placed to buy over shares traded in the last 3 market sessions.

    ``session_dates`` is the market's calendar, so a session the provider has not counted is known to
    be missing: ``placed_orders_blank`` names it and the other sessions carry the number. When fewer
    than two of the last three are counted, the demand is that of the last three counted ones.
    ``buy_demand_from`` is where its sessions start. Both numbers need three counted sessions.
    """
    result: dict[str, Any] = dict.fromkeys(PLACED_ORDER_FIELDS)
    by_date = {_date_text(row).replace("/", "-"): row for row in session}
    days = sorted({day for day in session_dates if day < signal_date})[-ORDER_SIZE_SESSIONS:]
    counted = {day: placed for day in days if (placed := _placed_orders(by_date.get(day) or {})) is not None}
    if not counted:
        return result
    result["placed_orders_as_of"] = max(counted)
    result["placed_orders_blank"] = "+".join(day for day in days if day not in counted) or None
    if len(counted) < PLACED_ORDER_MIN_SESSIONS:
        return result
    size_logs = [math.log(size_ratio) for size_ratio, _ in counted.values()]
    result["order_size_ratio_10"] = round(math.exp(sum(size_logs) / len(size_logs)), 6)
    matched = {day: value for day in counted if (value := finite(by_date[day].get("total_match"))) is not None}
    asked = days[-BUY_DEMAND_SESSIONS:]
    used = [day for day in asked if day in matched]
    if len(used) < BUY_DEMAND_MIN_SESSIONS:
        asked = used = list(matched)[-BUY_DEMAND_SESSIONS:]
    traded = sum(matched[day] for day in used)
    if len(used) >= BUY_DEMAND_MIN_SESSIONS and traded > 0:
        result["buy_demand_ratio_3"] = round(sum(counted[day][1] for day in used) / traded, 6)
        result["buy_demand_from"] = asked[0]
    return result


def _book_shape(book: dict[str, Any]) -> tuple[float, float, float] | None:
    """Buyers' share of all shares waiting at the three best prices, and the largest price level
    of each side in shares. An empty side is 0 (ceiling or floor price); an empty book is None."""
    bids, asks = ([_book_value(book, side, level, "volume") or 0 for level in BOOK_LEVELS] for side in ("bid", "ask"))
    waiting = sum(bids) + sum(asks)
    return (sum(bids) / waiting, max(bids), max(asks)) if waiting > 0 else None


def usual_order_books(sessions: Iterable[list[dict[str, dict[str, Any]]]]) -> dict[str, dict[str, float]]:
    """The habit of every symbol's order book, from ``read_earlier_order_books``."""
    by_symbol: dict[str, list[list[float]]] = {}
    for books in sessions:
        shapes: dict[str, list[tuple[float, float, float]]] = {}
        for book in books:
            for symbol, row in book.items():
                shape = _book_shape(row)
                if shape is not None:
                    shapes.setdefault(symbol, []).append(shape)
        for symbol, seen in shapes.items():
            by_symbol.setdefault(symbol, []).append([median(values) for values in zip(*seen)])
    return {
        symbol: {**dict(zip(("bid_share", "bid_wall", "ask_wall"), (median(values) for values in zip(*days)))), "sessions": len(days)}
        for symbol, days in by_symbol.items() if len(days) >= USUAL_BOOK_MIN_SESSIONS
    }


def session_pressure_features(
    tape: dict[str, Any] | None, tape_usable: bool, order_book: list[dict[str, Any]], signal_date: str,
    usual_book: dict[str, float] | None = None, usual_volume: float | None = None,
) -> dict[str, Any]:
    """Buyers' share of the trades so far and of the orders waiting now (ADR-059, ADR-064).

    ``active_buy_share``: shares bought at the seller's price over all actively traded
    shares of the session's tape; only when the tape passes the ADR-020 check.
    ``book_bid_share_3``: shares waiting to buy over all shares waiting at the three best
    prices of each side; ``book_bid_share_gap``: that share less the usual one of the stock.
    ``bid_wall_vs_usual`` / ``ask_wall_vs_usual``: the largest waiting price level of a side, in
    times the usual one; ``wall_balance``: the logarithm of the first over the second, above 0
    when the unusual wall stands on the buy side.
    """
    result: dict[str, Any] = dict.fromkeys(SESSION_PRESSURE_FIELDS)
    if tape_usable:
        rows = (tape or {}).get("rows") or []
        row = next((item for item in reversed(rows) if _date_text(item) == signal_date), {})
        bought, sold = (finite(row.get(key)) or 0 for key in ("total_buy_trade_volume", "total_sell_trade_volume"))
        if bought + sold > 0:
            result["active_buy_share"] = round(bought / (bought + sold), 6)
    shape = _book_shape(order_book[-1]) if order_book else None
    if shape is None:
        return result
    share, bid_wall, ask_wall = shape
    result["book_bid_share_3"] = round(share, 6)
    if usual_book:
        result.update({
            "book_bid_share_usual": round(usual_book["bid_share"], 6), "usual_book_sessions": usual_book["sessions"],
            "book_bid_share_gap": round(share - usual_book["bid_share"], 6),
        })
        if usual_volume:
            base = WALL_BASE_SHARE * usual_volume
            bid_times, ask_times = ((now + base) / (usual_book[side] + base) for side, now in (("bid_wall", bid_wall), ("ask_wall", ask_wall)))
            result.update({
                "bid_wall_vs_usual": round(bid_times, 6), "ask_wall_vs_usual": round(ask_times, 6),
                "wall_balance": round(math.log(bid_times / ask_times), 6) + 0.0,
            })
    return result


# ── ADR-064: how much is usually traded, before this session ──
# The volume of the running session is not complete, so only the market sessions before
# ``signal_date`` count and every run of a day sees the same numbers.
PRIOR_VOLUME_WINDOWS = {"volume_20d_prior": (20, 16), "volume_120d_prior": (120, 60)}  # sessions, least with data
PRIOR_VOLUME_FIELDS = (*PRIOR_VOLUME_WINDOWS, "share_turnover_20", "volume_ratio_20_120")


def prior_volume_features(
    rows: list[dict[str, Any]], session_dates: Iterable[str], listed_shares: float | None, signal_date: str,
) -> dict[str, Any]:
    """``share_turnover_20``: percent of the listed shares traded per session, mean of 20 sessions.
    ``volume_ratio_20_120``: the mean volume of 20 sessions over that of 120; below 1 trading is
    drying up. ``rows`` are normalized daily bars, ``session_dates`` the market's calendar."""
    result: dict[str, Any] = dict.fromkeys(PRIOR_VOLUME_FIELDS)
    by_date = {str(row.get("date") or "")[:10]: finite(row.get("volume")) for row in rows}
    days = sorted({day for day in session_dates if day < signal_date})
    for name, (sessions, minimum) in PRIOR_VOLUME_WINDOWS.items():
        volumes = [volume for day in days[-sessions:] if (volume := by_date.get(day)) is not None]
        if len(volumes) >= minimum:
            result[name] = round(sum(volumes) / len(volumes), 2)
    usual, long_run = (result[name] for name in PRIOR_VOLUME_WINDOWS)
    if usual is not None and listed_shares:
        result["share_turnover_20"] = round(usual / listed_shares * 100, 6)
    if usual is not None and long_run:
        result["volume_ratio_20_120"] = round(usual / long_run, 6)
    return result


def _gap_pct(price: Any, level: Any) -> float | None:
    """How far ``price`` stands above ``level``, in percent."""
    price, level = finite(price), finite(level)
    return None if price is None or not level else round((price / level - 1) * 100, 6)


def proprietary_age(proprietary: list[dict[str, Any]], session_dates: Iterable[str], signal_date: str) -> int | None:
    """Market sessions between the newest proprietary trades and ``signal_date`` (0: the same
    session). FHSC usually publishes a session the next morning, so 1 is normal (ADR-060)."""
    days = [_date_text(row).replace("/", "-") for row in proprietary if _net_value(row, "proprietary") is not None]
    newest = max((day for day in days if day <= signal_date), default=None)
    if newest is None:
        return None
    return sum(newest < day < signal_date for day in set(session_dates)) + (newest < signal_date)


def _insider_event_date(row: dict[str, Any]) -> str:
    """Execution date; a registration not yet executed dates from its start."""
    executed = _date_text(row)
    if executed:
        return executed
    registration = _value(row, "registration")
    return str((registration or {}).get("start_date") or "")[:10] if isinstance(registration, dict) else ""


def _insider_deals(
    rows: list[dict[str, Any]], last_day: int,
) -> list[tuple[int, dict[str, Any] | None, dict[str, Any]]]:
    """(day, result, notice) of every deal known on ``last_day``, each deal once (ADR-073).

    FHSC publishes a deal when it is registered and again when its result is reported, and
    repeats some results. A person has one deal per registration period, so name and period
    tell which notices belong together. The result stands for the deal: it says what was done.
    A result without a period is recognised by its day, side and shares. A notice without a
    name cannot be matched and stays a deal of its own. ``result`` is None for a registration
    that has no result yet.
    """
    notices = []
    for row in rows:
        try:
            day = date.fromisoformat(_insider_event_date(row)).toordinal()
        except ValueError:
            continue
        execution = _value(row, "execution")
        result = execution if isinstance(execution, dict) and execution.get("date") else None
        if day <= last_day:
            notices.append((day, result, row))
    # Results before registrations, the newest first: the first notice of a deal is kept.
    notices.sort(key=lambda notice: (notice[1] is not None, notice[0]), reverse=True)
    deals, seen = [], set()
    for day, result, row in notices:
        marks: set[tuple[Any, ...]] = set()
        if name := " ".join(unicodedata.normalize("NFC", str(_value(row, "filer_name") or "")).casefold().split()):
            registration = _value(row, "registration")
            if isinstance(registration, dict) and registration.get("start_date"):
                marks.add((name, *(str(registration.get(key) or "")[:10] for key in ("start_date", "end_date"))))
            if result is not None:
                marks.add((name, day, str(_value(row, "side")), finite(result.get("shares"))))
        if not marks & seen:
            deals.append((day, result, row))
        seen |= marks
    return deals


def _window_deals(rows: list[dict[str, Any]], last_day: int, window_days: int) -> Iterator[tuple[int, int, float]]:
    """(day, 1 for a buy or -1 for a sell, shares) of every deal the window counts, each once (ADR-073).

    A deal whose period ended without a share traded is neither a buy nor a sell.
    """
    for day, deal, row in _insider_deals(rows, last_day):
        shares = finite(deal.get("shares")) if deal is not None else None
        if day < last_day - window_days or (deal is not None and not shares):
            continue
        kind = str(_value(row, "transaction_type", "deal_type", "type", "side") or "").lower()
        if any(word in kind for word in ("mua", "buy", "purchase", "acqui")):
            yield day, 1, shares or 0
        elif any(word in kind for word in ("ban", "sell", "dispos")):
            yield day, -1, shares or 0


def insider_window_features(
    envelope: dict[str, Any] | None, signal_date: str, *, window_days: int = INSIDER_WINDOW_DAYS,
    release_id: str | None = None,
) -> dict[str, Any]:
    """Insider deals over a fixed window, with a confirmed-empty answer (ADR-017).

    ``verified_empty``: FHSC paging confirmed no disclosure in its window, a
    known neutral (0), not missing data. ``no_deals_in_window``: disclosures
    exist but no deal inside the window, also neutral. Only an error or an
    unknown answer stays missing.
    """
    envelope = envelope or {}
    result: dict[str, Any] = dict.fromkeys(INSIDER_WINDOW_FIELDS)
    result["insider_window_days"] = window_days
    result["insider_source_release_id"] = envelope.get("resolved_from_release_id") or (release_id if envelope else None)
    pagination = envelope.get("provider_pagination") if isinstance(envelope.get("provider_pagination"), dict) else {}
    rows = list(envelope.get("rows") or []) if envelope.get("status") == "success" else []
    if not rows:
        if envelope.get("status") == "empty" and pagination.get("verified_empty") is True:
            result.update({"insider_90d_buy_count": 0, "insider_90d_sell_count": 0,
                           "insider_90d_net_shares": 0.0, "insider_90d_status": "verified_empty"})
        else:
            result["insider_90d_status"] = "missing"
        return result
    try:
        end = date.fromisoformat(signal_date)
    except ValueError:
        result["insider_90d_status"] = "missing"
        return result
    buy = sell = 0
    net_shares = 0.0
    for _, side, shares in _window_deals(rows, end.toordinal(), window_days):
        buy, sell, net_shares = buy + (side > 0), sell + (side < 0), net_shares + side * shares
    result.update({
        "insider_90d_buy_count": buy, "insider_90d_sell_count": sell, "insider_90d_net_shares": net_shares,
        "insider_90d_status": "window_scored" if buy + sell else "no_deals_in_window",
    })
    return result


# ── ADR-078: what every session, deal and quarter adds to a number of v5.0, for the chart ──
# Five groups of v5.0 have one number for a whole period. These lists show its course, from the
# same rows and with the same arithmetic as the number itself. No score reads them.
def chart_series(
    row: dict[str, Any], *, session_dates: Iterable[str], session: list[dict[str, Any]],
    foreign: list[dict[str, Any]], proprietary: list[dict[str, Any]], insider: dict[str, Any] | None,
    income: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """The lists of one symbol, oldest first; ``row`` is its feature row. A number that is not known is left out.

    ``sessions``: every session of the market calendar since the first number, so that "the ten
    sessions before" are the same ten here and in the score. ``order_size_ratio`` and
    ``buy_demand_ratio`` (``placed_order_features``) of one session, foreign net over the turnover of
    the session, net trades of the proprietary desks in VND billion; the pipeline adds
    ``active_buy_share`` from the ledger. ``insider_deals``: how many of the counted deals are buys
    and sells, by day. ``profit_quarters``: the profit after tax that ``growth_profit_yoy`` compares,
    in VND billion.
    """
    signal_date = row["signal_date"]
    stats, foreign_by_day, desks = (
        {_date_text(item).replace("/", "-"): item for item in rows} for rows in (session, foreign, proprietary)
    )
    known = {*stats, *foreign_by_day, *desks, signal_date} - {""}
    sessions = []
    for day in sorted(day for day in {*known, *session_dates} if min(known) <= day <= signal_date):
        stat = stats.get(day, {})
        # The orders of this session are not in the score, whether the provider has counted them or not.
        placed = _placed_orders(stat) if day < signal_date else None
        matched, net = finite(stat.get("total_match")), _net_value(desks.get(day, {}), "proprietary")
        values = {
            "order_size_ratio": placed[0] if placed else None,
            "buy_demand_ratio": placed[1] / matched if placed and matched else None,
            "foreign_net_share": row["ff_intra_ratio"] if day == signal_date else foreign_intraday_ratio(
                _net_value(foreign_by_day.get(day, {})), _exact_session_turnover_bil([stat], day)),
            "proprietary_net_bil": None if net is None else net / 1_000_000_000,
        }
        sessions.append({"date": day, **{name: round(value, 4) for name, value in values.items() if value is not None}})
    deals: dict[int, dict[str, int]] = {}
    notices = list((insider or {}).get("rows") or []) if (insider or {}).get("status") == "success" else []
    for day, side, _ in _window_deals(notices, date.fromisoformat(signal_date).toordinal(), INSIDER_WINDOW_DAYS):
        deals.setdefault(day, {"buy": 0, "sell": 0})["buy" if side > 0 else "sell"] += 1
    statements = _statement_rows(normalize_fhsc_statement(income, "income"), signal_date)
    return {
        "sessions": sessions,
        "insider_deals": [{"date": date.fromordinal(day).isoformat(), **deals[day]} for day in sorted(deals)],
        "profit_quarters": [
            {"quarter": f"{year}-Q{quarter}", "net_profit_bil": round(profit / 1_000_000_000, 4)}
            for (year, quarter), profit in _line_series(statements, ALIASES["net_profit_total"])[-5:]
        ],
    }


def add_chart_series(
    chart_history: dict[str, dict[str, Any]], rows: list[dict[str, Any]], inputs: dict[str, dict[str, Any]],
) -> None:
    """Put the lists beside the bars of every symbol. They never stop a run that publishes scores: a
    symbol whose lists fail gets none, and the run log says so in one line."""
    failed: dict[str, Exception] = {}
    for row in rows:
        try:
            chart_history[row["symbol"]]["series"] = chart_series(row, **inputs[row["symbol"]])
        except Exception as error:  # noqa: BLE001 - only a picture is lost
            failed[row["symbol"]] = error
    if failed:
        symbol, error = next(iter(failed.items()))
        detail = " ".join(f"{symbol}: {type(error).__name__}: {error}".split())[:300]
        print(f"::warning title=Chart thiếu số từng phiên ở lượt này::{len(failed)} mã, điểm và nhãn không bị ảnh hưởng. {detail}")


def _by_symbol(release_dir: Path, endpoint: str) -> dict[str, dict[str, Any]]:
    path = ENDPOINTS[endpoint][1]
    if not (release_dir / path).exists():
        return {}
    return {str(value.get("symbol") or "").upper(): value for value in read_dataset(release_dir, path)}


def _by_symbol_with_fallback(release_dir: Path, endpoint: str) -> dict[str, dict[str, Any]]:
    """Resolve only within the immutable SSI raw lineage."""
    values, _ = read_endpoint_with_fallback(release_dir, endpoint)
    return {str(value.get("symbol") or "").upper(): value for value in values}

def _rows(mapping: dict[str, dict[str, Any]], symbol: str) -> list[dict[str, Any]]:
    envelope = mapping.get(symbol) or {}
    return list(envelope.get("rows") or []) if envelope.get("status") == "success" else []


def listed_shares_from_reference(rows: list[dict[str, Any]]) -> dict[str, float | None]:
    return {
        str(_value(row, "symbol", "ticker", "code") or "").upper(): finite(_value(row, "listed_share", "listed_shares"))
        for row in rows
    }


def industry_map_from_reference(rows: list[dict[str, Any]]) -> dict[str, str | None]:
    return {
        str(_value(row, "symbol", "ticker", "code") or "").upper():
        str(_value(row, "industry", "industry_name", "icb_name", "icb_name3", "icb_name2") or "") or None
        for row in rows
    }


def exchange_map_from_reference(rows: list[dict[str, Any]]) -> dict[str, str | None]:
    return {
        str(_value(row, "symbol", "ticker", "code") or "").upper(): str(_value(row, "board", "exchange") or "").upper() or None
        for row in rows
    }


def prior_index_context(rows: list[dict[str, Any]], signal_date: str) -> tuple[dict[str, Any], float | None]:
    data = [row for row in _normalized_ohlcv(rows, signal_date) if row["date"] < signal_date]
    closes = [float(row["close"]) for row in data]
    return20 = (closes[-1] / closes[-21] - 1) * 100 if len(closes) >= 21 and closes[-21] else None
    legacy = {"vnindex_ema20": _ema(closes, 20), "vnindex_ema50": _ema(closes, 50), "vnindex_ema200": _ema(closes, 200)}
    library, library_errors = feature_engine.bar_values("index_bars", data)
    chosen, parity = feature_engine.reconcile(library, legacy, library_errors)
    value = {**legacy, **chosen}
    high60, drawdown60 = fall_from_high(closes)
    return {
        "vnindex_close": closes[-1] if closes else None,
        "vnindex_ema20": value["vnindex_ema20"], "vnindex_ema50": value["vnindex_ema50"],
        "vnindex_ema200": value["vnindex_ema200"], "vnindex_return_20d": return20,
        "vnindex_as_of": data[-1]["date"] if data else None,
        "vnindex_high_60d": high60, "vnindex_drawdown_60d_pct": drawdown60,
        "vnindex_quant_parity": parity,
    }, return20


# ADR-030 (shadow, no production effect): the stock's own daily volatility
# after removing the VNINDEX move, over the last 60 completed sessions.
IDIO_VOL_WINDOW = 60
IDIO_VOL_MIN_PAIRS = 40
# A one-session move above 50% is a unit or corporate-action artifact (the
# widest VN price limit is 15%), not volatility: such a pair is left out.
IDIO_VOL_MAX_ABS_RETURN = .5
IDIO_VOL_FIELDS = ("idio_vol_60", "beta_60", "idio_vol_pairs", "idio_vol_as_of")


def idiosyncratic_volatility(
    rows: list[dict[str, Any]], index_rows: list[dict[str, Any]], signal_date: str,
    *, window: int = IDIO_VOL_WINDOW, min_pairs: int = IDIO_VOL_MIN_PAIRS,
) -> dict[str, Any]:
    """Residual volatility of daily stock returns against VNINDEX returns.

    ``rows`` and ``index_rows`` are normalized daily bars. Only sessions
    completed before ``signal_date`` count, so every intraday run and the
    daily run of one session see the same value. Over the last ``window``
    returns on dates both series have, the stock return is regressed on the
    index return (OLS); ``idio_vol_60`` is the population standard deviation
    of the residuals in percent per session and ``beta_60`` the slope. With
    fewer than ``min_pairs`` returns both are None.
    """
    def closes(series: list[dict[str, Any]]) -> dict[str, float]:
        result: dict[str, float] = {}
        for row in series:
            day, close = str(row.get("date") or "")[:10], finite(row.get("close"))
            if day and day < signal_date and close is not None and close > 0:
                result[day] = close
        return result
    stock, index = closes(rows), closes(index_rows)
    dates = sorted(day for day in stock if day in index)[-(window + 1):]
    pairs: list[tuple[float, float]] = []
    for previous, current in zip(dates, dates[1:]):
        stock_return = stock[current] / stock[previous] - 1
        if abs(stock_return) <= IDIO_VOL_MAX_ABS_RETURN:
            pairs.append((stock_return, index[current] / index[previous] - 1))
    result: dict[str, Any] = {
        "idio_vol_60": None, "beta_60": None, "idio_vol_pairs": len(pairs),
        "idio_vol_as_of": dates[-1] if dates else None,
    }
    if len(pairs) < min_pairs:
        return result
    stock_mean = sum(pair[0] for pair in pairs) / len(pairs)
    index_mean = sum(pair[1] for pair in pairs) / len(pairs)
    index_var = sum((pair[1] - index_mean) ** 2 for pair in pairs)
    beta = sum((pair[1] - index_mean) * (pair[0] - stock_mean) for pair in pairs) / index_var if index_var else 0.0
    residual_var = sum(
        (pair[0] - stock_mean - beta * (pair[1] - index_mean)) ** 2 for pair in pairs
    ) / len(pairs)
    result["idio_vol_60"] = round(math.sqrt(residual_var) * 100, 6)
    result["beta_60"] = round(beta, 6)
    return result

LIVE_REGIME_METHOD = "live_index_op2"
LIVE_REGIME_FALLBACK_METHOD = "prior_close_ema_fallback"
LIVE_REGIME_SIDEWAYS_C20 = 2.0
LIVE_INDEX_FIELDS = (
    "vnindex_live_close", "vnindex_live_as_of", "vnindex_live_source", "vnindex_prev_close",
    "vnindex_chg_pct_today", "vnindex_chg_pct_yesterday", "vnindex_return_20d_live",
    "market_regime_live", "market_regime_method", "market_regime_reason",
)


def classify_live_index_regime(
    yesterday_pct: float | None, today_pct: float | None, return_20d: float | None,
) -> tuple[str, str]:
    """ADR-019: the v4.16-v4.18 live index regime (``classify_regime_op2``).

    today = VNINDEX now vs yesterday's close; yesterday = yesterday's close vs
    the close before it. Both in the same direction gives UPTREND/DOWNTREND.
    A reversal follows today only when it is larger than yesterday's move,
    otherwise SIDEWAYS. A flat 20-session index (|return| <= 2%) is SIDEWAYS
    first. The index alone never yields RECOVERY or DEEP_DOWN.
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


def _index_level_scale(level: float, reference: float) -> float | None:
    """Return the factor mapping a provider index level onto index points.

    SSI's daily index series is in points; a 5m bar reported in another unit
    is rescaled only when exactly one candidate lands within 15% of yesterday.
    """
    if not level or not reference:
        return None
    fits = [scale for scale in (1.0, 0.001, 1000.0) if 0.85 <= level * scale / reference <= 1.15]
    return fits[0] if len(fits) == 1 else None


def live_index_context(
    index_history: list[dict[str, Any]], intraday_rows: list[dict[str, Any]], signal_date: str,
) -> dict[str, Any]:
    """Today's VNINDEX vs yesterday's close and the live regime (ADR-019).

    Today's level is the daily bar dated ``signal_date`` when the provider has
    one (post-close releases), else the latest 5m bar of that session. Without
    either, every field stays null and scoring keeps the prior-close regime.
    """
    result: dict[str, Any] = dict.fromkeys(LIVE_INDEX_FIELDS)
    prior = [row for row in index_history if row["date"] < signal_date]
    closes = [float(row["close"]) for row in prior]
    if len(closes) < 21 or not closes[-1] or not closes[-2] or not closes[-20]:
        result["market_regime_reason"] = "insufficient_prior_vnindex_history"
        return result
    level = source = None
    same_day = [row for row in index_history if row["date"] == signal_date]
    if same_day:
        level, source = float(same_day[-1]["close"]), "daily_bar"
    else:
        bars = _normalized_ohlcv(intraday_rows, signal_date)
        if bars and bars[-1]["date"] == signal_date:
            level, source = float(bars[-1]["close"]), "intraday_5m"
    scale = _index_level_scale(level, closes[-1]) if level else None
    if scale is None:
        result["market_regime_reason"] = "vnindex_live_unavailable" if not level else "vnindex_live_unit_unresolved"
        return result
    level *= scale
    # Rounded to 2 decimals as the v4.18 snapshot step did before classifying.
    today_pct = round((level / closes[-1] - 1) * 100, 2)
    yesterday_pct = (closes[-1] - closes[-2]) / closes[-2] * 100
    return_20d = round((level / closes[-20] - 1) * 100, 2)
    regime, reason = classify_live_index_regime(yesterday_pct, today_pct, return_20d)
    result.update({
        "vnindex_live_close": level, "vnindex_live_as_of": signal_date, "vnindex_live_source": source,
        "vnindex_prev_close": closes[-1], "vnindex_chg_pct_today": today_pct,
        "vnindex_chg_pct_yesterday": yesterday_pct, "vnindex_return_20d_live": return_20d,
        "market_regime_live": regime, "market_regime_method": LIVE_REGIME_METHOD,
        "market_regime_reason": reason,
    })
    return result


def load_ssi_market_history_through(release_dir: Path) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Accumulate only SSI-owned releases through the requested immutable release.

    Releases are ordered by timestamp-based IDs, so a newer observation wins
    when the same symbol/date is present more than once.
    """
    equity: dict[str, dict[str, dict[str, Any]]] = {}
    index: dict[str, dict[str, Any]] = {}
    for manifest_path in sorted(release_dir.parent.glob("*/manifest.json")):
        candidate = manifest_path.parent
        if candidate.name > release_dir.name:
            continue
        verified_manifest(candidate)
        equity_path = candidate / ENDPOINTS["ohlcv"][1]
        if equity_path.exists():
            for envelope in read_dataset(candidate, ENDPOINTS["ohlcv"][1]):
                symbol = str(envelope.get("symbol") or "").upper()
                for row in _normalized_ohlcv(
                    list(envelope.get("rows") or []), "9999-12-31", price_divisor=1000.0,
                ):
                    equity.setdefault(symbol, {})[row["date"]] = row
        index_path = candidate / ENDPOINTS["index_ohlcv"][1]
        if index_path.exists():
            for envelope in read_dataset(candidate, ENDPOINTS["index_ohlcv"][1]):
                for row in _normalized_ohlcv(
                    # SSI index OHLCV is already expressed in index points;
                    # equity OHLCV above is expressed in VND and needs /1000.
                    list(envelope.get("rows") or []), "9999-12-31",
                ):
                    index[row["date"]] = row
    return (
        {symbol: [dated[day] for day in sorted(dated)] for symbol, dated in equity.items()},
        [index[day] for day in sorted(index)],
    )


def build_feature_rows(
    release_dir: Path, *, chart_history: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = verify_release(release_dir)
    market_session = resolve_market_session(release_dir, manifest)
    signal_date = str(market_session["market_signal_date"])
    maps: dict[str, dict[str, dict[str, Any]]] = {}
    raw_input_release_ids: dict[str, str] = {"reference": manifest["release_id"], "index_ohlcv": manifest["release_id"]}
    for endpoint in ENDPOINTS:
        if endpoint in {"reference", "index_ohlcv"}:
            continue
        values, source_release_id = read_endpoint_with_fallback(release_dir, endpoint)
        maps[endpoint] = {str(value.get("symbol") or "").upper(): value for value in values}
        if source_release_id and values:
            raw_input_release_ids[endpoint] = source_release_id
    reference_values = read_dataset(release_dir, ENDPOINTS["reference"][1])
    reference_rows = list(reference_values[0].get("rows") or []) if reference_values else []
    industry_map = industry_map_from_reference(reference_rows)
    listed_shares = listed_shares_from_reference(reference_rows)
    exchanges = exchange_map_from_reference(reference_rows)
    accumulated_ohlcv, accumulated_index = load_ssi_market_history_through(release_dir)
    usual_books = usual_order_books(read_earlier_order_books(release_dir, USUAL_BOOK_SESSIONS))
    bootstrap_by_symbol, bootstrap_index, bootstrap_manifest = load_history_bootstrap(release_dir.parents[1])
    bctc_seed_by_symbol, bctc_seed_manifest = load_bctc_history_seed(release_dir.parents[1])
    primary_index = _normalized_ohlcv(accumulated_index, signal_date)
    fallback_index = _normalized_ohlcv(bootstrap_index, signal_date) if len(primary_index) < 252 else []
    index_history, index_history_metadata = select_ohlcv_history(
        primary_index, fallback_index, signal_date,
    )
    market_context, index_return20 = prior_index_context(index_history, signal_date)
    market_context.update(live_index_context(
        index_history, _rows(maps.get("index_ohlcv_intraday", {}), "VNINDEX"), signal_date,
    ))
    rows = []
    bars: dict[str, list[dict[str, Any]]] = {}
    series_inputs: dict[str, dict[str, Any]] = {}
    market_days = [item["date"] for item in index_history]
    for symbol in manifest["universe"]:
        intraday_rows = _rows(maps.get("ohlcv_intraday", {}), symbol)
        primary_ohlcv = merge_ohlcv_rows(
            accumulated_ohlcv.get(symbol, []), intraday_rows, signal_date,
            intraday_price_divisor=1000.0,
        )
        fallback_ohlcv = _normalized_ohlcv(bootstrap_by_symbol.get(symbol, []), signal_date) if len(primary_ohlcv) < 252 else []
        ohlcv, history_metadata = select_ohlcv_history(
            primary_ohlcv, fallback_ohlcv, signal_date,
        )
        technical = technical_features(ohlcv, index_return20, signal_date)
        if not technical or technical.get("ohlcv_as_of") != signal_date:
            continue
        bars[symbol] = ohlcv
        technical.update(idiosyncratic_volatility(ohlcv, index_history, signal_date))
        technical.update(prior_volume_features(
            ohlcv, (row["date"] for row in index_history), listed_shares.get(symbol), signal_date,
        ))
        technical["supertrend_gap_pct"] = _gap_pct(technical.get("price"), technical.get("supertrend"))
        if chart_history is not None:
            chart_history[symbol] = {
                "ohlc": ohlcv,
                "provenance": {
                    **history_metadata,
                    "history_bootstrap_id": bootstrap_manifest.get("bootstrap_id") if history_metadata["history_fallback_used"] and bootstrap_manifest else None,
                },
            }
        exact_turnover = _exact_session_turnover_bil(_rows(maps["session_stats"], symbol), signal_date)
        intraday_turnover = _intraday_turnover_bil(intraday_rows, signal_date)
        if exact_turnover is not None:
            # Gen 6 order: official SSI session value first, 5m estimate second.
            technical.update({
                "adtv_bil": exact_turnover,
                "session_turnover_bil": exact_turnover,
                "liquidity_source": "SSI_SESSION_STATS",
                "turnover_quality": "exact",
                "turnover_as_of": signal_date,
            })
        elif intraday_turnover is not None:
            technical.update({
                "adtv_bil": intraday_turnover,
                "session_turnover_bil": intraday_turnover,
                "liquidity_source": "SSI_OHLCV_ESTIMATE",
                "turnover_quality": "estimated",
                "turnover_as_of": signal_date,
            })
        income_quarterly = _rows(maps["income_statement"], symbol)
        cash_quarterly = _rows(maps["cash_flow"], symbol)
        provider_annual_seed = annual_cashflow_seed(
            _rows(maps.get("income_statement_annual", {}), symbol),
            _rows(maps.get("cash_flow_annual", {}), symbol),
            signal_date,
        )
        provider_cashflow_seed = newest_provider_cashflow_seed(
            provider_annual_seed,
            quarterly_ttm_cashflow_seed(income_quarterly, cash_quarterly, signal_date),
        )
        fundamentals = fundamental_features(
            _rows(maps["balance_sheet"], symbol), income_quarterly,
            cash_quarterly, signal_date, industry_map.get(symbol),
            bctc_seed_by_symbol.get(symbol),
            bctc_seed_manifest.get("bootstrap_id") if bctc_seed_manifest else None,
            provider_cashflow_seed,
        )
        foreign_rows, foreign_source = select_preferred_foreign_rows(
            _rows(maps["foreign_flow"], symbol),
            _rows(maps.get("foreign_flow_fhsc", {}), symbol), signal_date,
        )
        flow = flow_features(
            foreign_rows, _rows(maps.get("proprietary_flow", {}), symbol),
            _rows(maps.get("insider_deal", {}), symbol), _rows(maps.get("order_book", {}), symbol),
            _rows(maps["session_stats"], symbol), _rows(maps["active_session"], symbol),
            signal_date, technical.get("price"),
            trade_counts=_rows(maps.get("session_trade_counts", {}), symbol),
        )
        flow["foreign_selected_source"] = foreign_source
        series_inputs[symbol] = {
            "session_dates": market_days, "session": _rows(maps["session_stats"], symbol), "foreign": foreign_rows,
            "proprietary": _rows(maps.get("proprietary_flow", {}), symbol),
            "insider": maps.get("insider_deal", {}).get(symbol), "income": income_quarterly,
        }
        flow["order_book_observed_source"] = order_book_source_label(
            maps.get("order_book", {}).get(symbol), flow.get("order_book_observed_source"),
        )
        flow.update(tape_depth_features(
            maps.get("trade_tape", {}).get(symbol), _rows(maps.get("order_book", {}), symbol),
            signal_date, technical.get("price"),
        ))
        flow.update(placed_order_features(
            _rows(maps["session_stats"], symbol), (row["date"] for row in index_history), signal_date,
        ))
        flow["proprietary_age_sessions"] = proprietary_age(
            _rows(maps.get("proprietary_flow", {}), symbol), (row["date"] for row in index_history), signal_date,
        )
        flow.update(session_pressure_features(
            maps.get("trade_tape", {}).get(symbol), flow["of_tape_usable"],
            _rows(maps.get("order_book", {}), symbol), signal_date,
            usual_books.get(str(symbol).upper()), technical["volume_20d_prior"],
        ))
        flow.update(insider_window_features(
            maps.get("insider_deal", {}).get(symbol), signal_date, release_id=manifest["release_id"],
        ))
        bought, sold = flow["insider_90d_buy_count"], flow["insider_90d_sell_count"]
        flow["insider_90d_net_count"] = None if bought is None or sold is None else bought - sold
        flow["ff_intra_ratio"] = foreign_intraday_ratio(
            flow.get("ff_intra_net"), technical.get("session_turnover_bil"),
        )
        valuation = valuation_features(technical.get("price"), listed_shares.get(symbol), fundamentals)
        technical["shadow_features"] = {**technical["shadow_features"], **fundamentals.pop("shadow_statements", {})}
        statement_parity = fundamentals.pop("quant_parity_statements", None)
        technical["quant_parity"] = feature_engine.merge_parity(technical.get("quant_parity"), statement_parity)
        if statement_parity:
            technical["quant_parity"]["library_period"] = statement_parity.get("library_period")
        rows.append({
            "symbol": symbol, "exchange": exchanges.get(symbol), "signal_date": signal_date,
            "snap_time": market_session["market_snap_time"],
            "snapshot_at": market_session["market_observed_at"],
            "market_observed_at": market_session["market_observed_at"],
            "collected_at": manifest["created_at"],
            "collection_cadence": manifest["cadence"],
            "market_source": "SSI", "fundamental_source": "FHSC",
            "price_unit": "kVND", "turnover_unit": "VND_billion",
            "raw_release_id": manifest["release_id"], "input_layer": "ssi_independent_raw",
            "raw_input_release_ids": dict(raw_input_release_ids),
            "ssi_input_policy_version": POLICY_VERSION,
            "history_bootstrap_id": bootstrap_manifest.get("bootstrap_id") if bootstrap_manifest else None,
            "bctc_history_bootstrap_id": bctc_seed_manifest.get("bootstrap_id") if bctc_seed_manifest else None,
            **history_metadata,
            "index_history_source": index_history_metadata["history_source"],
            "feature_engine": "ssi", "feature_version": FORMULA_VERSION,
            **market_context, **technical, **fundamentals, **flow, **valuation,
        })
    watched_indicators.add_values(rows, bars, index_history, lambda symbol: mean_yearly_profit(
        _rows(maps.get("income_statement_annual", {}), symbol), signal_date,
    ))
    if chart_history is not None:
        add_chart_series(chart_history, rows, series_inputs)
    resolved_manifest = {
        **manifest,
        "signal_date": signal_date,
        **market_session,
    }
    return resolved_manifest, rows

def load_all_feature_rows(raw_root: Path = RAW_ROOT) -> list[dict[str, Any]]:
    releases = raw_root / "releases"
    rows: list[dict[str, Any]] = []
    for manifest_path in sorted(releases.glob("*/manifest.json")):
        _, current = build_feature_rows(manifest_path.parent)
        rows.extend(current)
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        key = (row["signal_date"], row["symbol"])
        row_order = (str(row.get("collected_at") or row["snapshot_at"]), str(row.get("raw_release_id") or ""))
        current = latest.get(key)
        current_order = (
            str(current.get("collected_at") or current["snapshot_at"]),
            str(current.get("raw_release_id") or ""),
        ) if current else ("", "")
        if current is None or row_order >= current_order:
            latest[key] = row
    return [latest[key] for key in sorted(latest)]


def load_release_ohlc(release_dir: Path, *, verified: bool = False) -> dict[str, list[dict[str, Any]]]:
    """Read OHLC history; callers may reuse verification from the same process."""
    if not verified:
        verify_release(release_dir)
    result: dict[str, list[dict[str, Any]]] = {}
    for envelope in read_dataset(release_dir, ENDPOINTS["ohlcv"][1]):
        symbol = str(envelope.get("symbol") or "")
        result[symbol] = _normalized_ohlcv(
            list(envelope.get("rows") or []), "9999-12-31", price_divisor=1000.0,
        )
    return result


def load_ssi_ohlc(raw_root: Path = RAW_ROOT) -> dict[str, list[dict[str, Any]]]:
    combined: dict[str, dict[str, dict[str, Any]]] = {}
    for manifest_path in sorted((raw_root / "releases").glob("*/manifest.json")):
        for symbol, rows in load_release_ohlc(manifest_path.parent).items():
            for row in rows:
                combined.setdefault(symbol, {})[row["date"]] = row
    return {symbol: [values[key] for key in sorted(values)] for symbol, values in combined.items()}


def current_feature_rows(raw_root: Path = RAW_ROOT) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    release_dir, _ = load_current_manifest(raw_root)
    return build_feature_rows(release_dir)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-release-id")
    args = parser.parse_args()
    if args.raw_release_id:
        release_dir = RAW_ROOT / "releases" / args.raw_release_id
        if not RELEASE_RE.fullmatch(args.raw_release_id) or not (release_dir / "manifest.json").is_file():
            raise RuntimeError(f"SSI_RAW_RELEASE_NOT_FOUND:{args.raw_release_id}")
        manifest, rows = build_feature_rows(release_dir)
    else:
        manifest, rows = current_feature_rows()
    print(json.dumps({"release_id": manifest["release_id"], "signal_date": manifest["signal_date"], "symbols": len(rows), "feature_version": FORMULA_VERSION}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
