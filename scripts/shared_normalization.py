"""Provider-neutral input normalization shared by Gen6 and SSI calculators.

Only raw SSI/FHSC rows enter this module. It never reads or emits signals,
scores, decisions or engine-specific calculated artifacts.
"""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date
from typing import Any, Iterable

POLICY_VERSION = "shared-input-policy-2.0.0"
MIN_TECHNICAL_HISTORY = 252
MAX_TECHNICAL_HISTORY = 900

ALIASES = {
    "revenue": ("IS_NET_REVENUE", "IS_REVENUE", "IS_TOTAL_OPERATING_INCOME", "IS_NET_INTEREST_INCOME", "IS_TOTAL_NET_REVENUE_FROM_INSURANCE_BUSINESS"),
    "gross_profit": ("IS_GROSS_PROFIT", "IS_GROSS_INSURANCE_OPERATING_PROFIT"),
    "net_profit": ("IS_NET_PROFIT_AFTER_TAX_OF_PARENT", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY", "IS_NET_PROFIT_AFTER_TAX", "IS_NET_PROFIT"),
    "total_assets": ("BS_TOTAL_ASSETS",),
    "current_assets": ("BS_SHORT_TERM_ASSETS", "BS_CURRENT_ASSETS"),
    "equity": ("BS_EQUITY", "BS_OWNER_S_EQUITY", "BS_OWNERS_EQUITY", "BS_TOTAL_EQUITY"),
    "liabilities": ("BS_TOTAL_LIABILITIES",),
    "current_liabilities": ("BS_SHORT_TERM_LIABILITIES", "BS_CURRENT_LIABILITIES"),
    "debt": ("BS_TOTAL_BORROWINGS", "BS_SHORT_TERM_BORROWINGS", "BS_LONG_TERM_BORROWINGS"),
    "cfo": ("CF_CASH_FLOW_FROM_OPERATING_ACTIVITIES", "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES", "CF_OPERATING"),
}


# FHSC's direct statement endpoint returns one wide record per quarter with
# Vietnamese line keys. Expand it to the line-item contract below so the
# canonical features see the same periods/items for every calculator. This is
# input normalization only: field names map to line ids, values are untouched.
FHSC_WIDE_STATEMENT_FIELDS = {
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


def finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def value(row: dict[str, Any], *names: str) -> Any:
    normalized = {str(key).lower().replace(" ", "_"): item for key, item in row.items()}
    return next((normalized[name.lower()] for name in names if name.lower() in normalized), None)


def row_date(row: dict[str, Any]) -> str:
    return str(value(row, "time", "date", "trading_date", "transaction_date") or "")[:10]


def nested_total_value(row: dict[str, Any], side: str) -> float | None:
    """Read FHSC's ``side.total.value`` payload without changing raw rows."""
    payload = value(row, side)
    if not isinstance(payload, dict):
        return None
    total = payload.get("total")
    if isinstance(total, dict):
        nested = finite(total.get("value"))
        if nested is not None:
            return nested
    return finite(payload.get("value"))


def net_value(row: dict[str, Any], prefix: str = "foreign") -> float | None:
    net = finite(value(
        row, f"{prefix}_net_value", "net_value", "net_val",
        "total_foreign_net_value", "fr_net_value_total",
    ))
    if net is None:
        net = nested_total_value(row, "net")
    if net is not None:
        return net
    buy = finite(value(
        row, f"{prefix}_buy_value", "buy_value", "buy_val",
        "total_foreign_buy_value", "fr_buy_value_total",
    ))
    sell = finite(value(
        row, f"{prefix}_sell_value", "sell_value", "sell_val",
        "total_foreign_sell_value", "fr_sell_value_total",
    ))
    buy = buy if buy is not None else nested_total_value(row, "buy")
    sell = sell if sell is not None else nested_total_value(row, "sell")
    return buy - sell if buy is not None and sell is not None else None


def select_preferred_foreign_rows(
    ssi_rows: list[dict[str, Any]], fhsc_rows: list[dict[str, Any]], signal_date: str,
) -> tuple[list[dict[str, Any]], str | None]:
    """Use current-session SSI exchange data first; FHSC is fallback only."""
    current_ssi = [row for row in ssi_rows if row_date(row) == signal_date]
    if current_ssi and any(net_value(row) is not None for row in current_ssi):
        return ssi_rows, "SSI"
    # FHSC snapshots may omit a row date. The verified immutable release time
    # is then the session evidence; dated stale rows are never accepted.
    current_fhsc = [row for row in fhsc_rows if row_date(row) in ("", signal_date)]
    if current_fhsc and any(net_value(row) is not None for row in current_fhsc):
        if any(not row_date(row) for row in fhsc_rows):
            normalized = []
            for row in fhsc_rows:
                item = dict(row)
                if not row_date(item):
                    item["time"] = signal_date
                normalized.append(item)
            return normalized, "FHSC"
        return fhsc_rows, "FHSC"
    cached_ssi = [
        row for row in ssi_rows
        if row_date(row) and row_date(row) <= signal_date and net_value(row) is not None
    ]
    if cached_ssi:
        return ssi_rows, "SSI_RAW_CACHE"
    cached_fhsc = [
        row for row in fhsc_rows
        if row_date(row) and row_date(row) <= signal_date and net_value(row) is not None
    ]
    if cached_fhsc:
        return fhsc_rows, "FHSC_RAW_CACHE"
    return [], None


def select_ohlcv_history(
    primary_rows: list[dict[str, Any]], fallback_rows: list[dict[str, Any]], signal_date: str,
    minimum_rows: int = MIN_TECHNICAL_HISTORY, max_rows: int = MAX_TECHNICAL_HISTORY,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Prefer immutable SSI raw history; use the legacy raw OHLC cache only if short."""
    primary = {
        str(row.get("date") or "")[:10]: dict(row)
        for row in primary_rows
        if row.get("date") and str(row.get("date"))[:10] <= signal_date
    }
    needs_fallback = len(primary) < minimum_rows
    fallback = {
        str(row.get("date") or "")[:10]: dict(row)
        for row in fallback_rows
        if needs_fallback and row.get("date") and str(row.get("date"))[:10] <= signal_date
    }
    merged = dict(fallback)
    merged.update(primary)
    used_fallback = bool(fallback)
    selected = [merged[key] for key in sorted(merged)][-max_rows:]
    return selected, {
        "history_policy_version": POLICY_VERSION,
        "history_source": "ssi_raw+legacy_gen6_raw_cache" if used_fallback else "ssi_raw",
        "history_fallback_used": used_fallback,
        "history_primary_rows": len(primary),
        "history_selected_rows": len(selected),
    }


def period_key(raw: Any) -> tuple[int, int] | None:
    text = str(raw or "").strip().upper()
    match = re.fullmatch(r"(\d{4})[-/]?Q([1-4])", text)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return int(match.group(1)), (int(match.group(2)) - 1) // 3 + 1
    return None


def expand_fhsc_wide_statement(rows: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    """Expand FHSC wide quarterly rows to ``report_period/item_id/item_value``.

    Rows that already carry a line id pass through unchanged. Rows without a
    valid year and quarter 1-4 are dropped (no period may be invented).
    """
    if kind not in FHSC_WIDE_STATEMENT_FIELDS:
        raise ValueError(f"FHSC_STATEMENT_KIND_INVALID:{kind}")
    expanded: list[dict[str, Any]] = []
    for row in rows:
        if value(row, "item_id", "id", "line_code") is not None:
            expanded.append(row)
            continue
        year, quarter = finite(value(row, "year")), finite(value(row, "quarter"))
        if year is None or int(year) != year or not 1990 <= year <= 2100:
            continue
        if quarter is None or int(quarter) != quarter or not 1 <= quarter <= 4:
            continue
        period = f"{int(year)}-Q{int(quarter)}"
        for item_id, fields in FHSC_WIDE_STATEMENT_FIELDS[kind]:
            number = next((found for field in fields if (found := finite(value(row, field))) is not None), None)
            if number is not None:
                expanded.append({
                    "report_period": period, "item_id": item_id,
                    "item_value": number, "basis": "FHSC_DIRECT_WIDE",
                })
    return expanded

def _statement_rows(rows: list[dict[str, Any]], signal_date: str) -> list[dict[str, Any]]:
    observed = date.fromisoformat(signal_date)
    limit = observed.year, (observed.month - 1) // 3 + 1
    return [row for row in rows if (period_key(value(row, "report_period", "period")) or (9999, 4)) <= limit]


def _line_series(rows: list[dict[str, Any]], aliases: Iterable[str]) -> list[tuple[tuple[int, int], float]]:
    wanted = set(aliases)
    by_period: dict[tuple[int, int], float] = {}
    for row in rows:
        item = str(value(row, "item_id", "id", "line_code") or "")
        period = period_key(value(row, "report_period", "period"))
        number = finite(value(row, "item_value", "value"))
        if item in wanted and period and number is not None and period not in by_period:
            by_period[period] = number
    return sorted(by_period.items())


def _latest(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    return series[-1][1] if series else None


def _ttm(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    return sum(number for _, number in series[-4:]) if len(series) >= 4 else None


def _year_average(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    if not series:
        return None
    current_period, current = series[-1]
    prior = next((number for period, number in reversed(series[:-1]) if period == (current_period[0] - 1, current_period[1])), None)
    return (current + prior) / 2 if prior is not None else current


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    return numerator / denominator if numerator is not None and denominator not in (None, 0) else None


def _growth(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    if len(series) < 5:
        return None
    current_period, current = series[-1]
    prior = next((number for period, number in reversed(series[:-1]) if period == (current_period[0] - 1, current_period[1])), None)
    return current / abs(prior) - (1 if prior > 0 else -1) if prior not in (None, 0) else None


def is_financial_industry(industry: str | None) -> bool:
    text = unicodedata.normalize("NFKD", str(industry or "")).encode("ascii", "ignore").decode().lower()
    return any(term in text for term in (
        "ngan hang", "chung khoan", "bao hiem", "dich vu tai chinh", "tai chinh ca nhan",
        "bank", "securities", "insurance", "financial services", "personal finance",
    ))


def canonical_fundamental_features(
    balance: list[dict[str, Any]], income: list[dict[str, Any]], cash: list[dict[str, Any]],
    signal_date: str, industry: str | None,
) -> dict[str, Any]:
    """Normalize FHSC statements identically before the two independent scorers."""
    balance, income, cash = (_statement_rows(rows, signal_date) for rows in (balance, income, cash))
    revenue, gross, profit = _ttm(income, "revenue"), _ttm(income, "gross_profit"), _ttm(income, "net_profit")
    latest_profit = _latest(income, "net_profit")
    assets, equity = _year_average(balance, "total_assets"), _year_average(balance, "equity")
    current_assets, current_liabilities = _latest(balance, "current_assets"), _latest(balance, "current_liabilities")
    debt = _latest(balance, "debt")
    if debt is None:
        debt = _latest(balance, "liabilities")
    cfo = _latest(cash, "cfo")
    periods = [period_key(value(row, "report_period", "period")) for row in balance + income + cash]
    periods = [period for period in periods if period]
    latest_period = f"{max(periods)[0]}-Q{max(periods)[1]}" if periods else None
    revenue_growth, profit_growth = _growth(income, "revenue"), _growth(income, "net_profit")
    growth_inputs = [number for number in (revenue_growth, profit_growth) if number is not None]
    return {
        "ratio_roe": _ratio(profit, equity), "ratio_roa": _ratio(profit, assets),
        "ratio_gross_margin": _ratio(gross, revenue), "ratio_net_margin": _ratio(profit, revenue),
        "ratio_current": _ratio(current_assets, current_liabilities), "ratio_debt_equity": _ratio(debt, equity),
        "growth_revenue_yoy": revenue_growth, "growth_profit_yoy": profit_growth,
        "growth_effective_yoy": sum(max(-.25, min(.25, number)) for number in growth_inputs) / len(growth_inputs) if growth_inputs else None,
        "growth_input_count": len(growth_inputs), "growth_period": latest_period,
        "cash_flow_operating": cfo,
        "cash_flow_quality": None if is_financial_industry(industry) else _ratio(cfo, latest_profit),
        "industry": industry, "fundamental_period": latest_period,
        "normalization_policy_version": POLICY_VERSION,
        "fundamental_pit_policy": "release_fetch_time_and_report_period_not_after_signal_quarter",
    }
