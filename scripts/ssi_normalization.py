"""SSI-owned provider normalization; contains no Gen6 or vnstock imports."""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date
from typing import Any, Iterable

POLICY_VERSION = "ssi-input-policy-1.2.0"
MIN_TECHNICAL_HISTORY = 252
MAX_TECHNICAL_HISTORY = 900

ALIASES = {
    "revenue": ("IS_NET_REVENUE", "IS_REVENUE", "IS_TOTAL_OPERATING_INCOME", "IS_NET_INTEREST_INCOME", "IS_TOTAL_NET_REVENUE_FROM_INSURANCE_BUSINESS"),
    "gross_profit": ("IS_GROSS_PROFIT", "IS_GROSS_INSURANCE_OPERATING_PROFIT"),
    "net_profit": ("IS_NET_PROFIT_AFTER_TAX_OF_PARENT", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY", "IS_NET_PROFIT_AFTER_TAX", "IS_NET_PROFIT"),
    "net_profit_total": ("IS_NET_PROFIT_AFTER_TAX", "IS_NET_PROFIT", "IS_NET_PROFIT_AFTER_TAX_OF_PARENT", "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY"),
    "total_assets": ("BS_TOTAL_ASSETS",), "current_assets": ("BS_SHORT_TERM_ASSETS", "BS_CURRENT_ASSETS"),
    "equity": ("BS_EQUITY", "BS_OWNER_S_EQUITY", "BS_OWNERS_EQUITY", "BS_TOTAL_EQUITY"),
    "minority_interest": ("BS_MINORITY_INTEREST",),
    "liabilities": ("BS_TOTAL_LIABILITIES",), "current_liabilities": ("BS_SHORT_TERM_LIABILITIES", "BS_CURRENT_LIABILITIES"),
    "debt": ("BS_TOTAL_BORROWINGS", "BS_SHORT_TERM_BORROWINGS", "BS_LONG_TERM_BORROWINGS"),
    "cfo": ("CF_CASH_FLOW_FROM_OPERATING_ACTIVITIES", "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES", "CF_OPERATING"),
}


def finite(raw: Any) -> float | None:
    try:
        value = float(raw)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def value(row: dict[str, Any], *names: str) -> Any:
    normalized = {str(key).lower().replace(" ", "_"): item for key, item in row.items()}
    return next((normalized[name.lower()] for name in names if name.lower() in normalized), None)


def row_date(row: dict[str, Any]) -> str:
    return str(value(row, "time", "date", "trading_date", "transaction_date") or "")[:10]


def _nested_total_value(row: dict[str, Any], side: str) -> float | None:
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
    net = finite(value(row, f"{prefix}_net_value", "net_value", "net_val", "total_foreign_net_value", "fr_net_value_total"))
    if net is None:
        net = _nested_total_value(row, "net")
    if net is not None:
        return net
    buy = finite(value(row, f"{prefix}_buy_value", "buy_value", "buy_val", "total_foreign_buy_value", "fr_buy_value_total"))
    sell = finite(value(row, f"{prefix}_sell_value", "sell_value", "sell_val", "total_foreign_sell_value", "fr_sell_value_total"))
    buy = buy if buy is not None else _nested_total_value(row, "buy")
    sell = sell if sell is not None else _nested_total_value(row, "sell")
    return buy - sell if buy is not None and sell is not None else None

def select_preferred_foreign_rows(ssi_rows: list[dict[str, Any]], fhsc_rows: list[dict[str, Any]], signal_date: str) -> tuple[list[dict[str, Any]], str | None]:
    current_ssi = [row for row in ssi_rows if row_date(row) == signal_date]
    if current_ssi and any(net_value(row) is not None for row in current_ssi):
        return ssi_rows, "SSI"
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
    cached_ssi = [row for row in ssi_rows if row_date(row) and row_date(row) <= signal_date and net_value(row) is not None]
    if cached_ssi:
        return ssi_rows, "SSI_RAW_CACHE"
    cached_fhsc = [row for row in fhsc_rows if row_date(row) and row_date(row) <= signal_date and net_value(row) is not None]
    return (fhsc_rows, "FHSC_RAW_CACHE") if cached_fhsc else ([], None)


def select_ohlcv_history(primary_rows: list[dict[str, Any]], bootstrap_rows: list[dict[str, Any]], signal_date: str, minimum_rows: int = MIN_TECHNICAL_HISTORY, max_rows: int = MAX_TECHNICAL_HISTORY) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    primary = {str(row.get("date") or "")[:10]: dict(row) for row in primary_rows if row.get("date") and str(row["date"])[:10] <= signal_date}
    bootstrap = {
        str(row.get("date") or "")[:10]: dict(row) for row in bootstrap_rows
        if len(primary) < minimum_rows and row.get("date") and str(row["date"])[:10] <= signal_date
    }
    merged = dict(bootstrap)
    merged.update(primary)
    selected = [merged[key] for key in sorted(merged)][-max_rows:]
    return selected, {
        "history_policy_version": POLICY_VERSION,
        "history_source": "ssi_raw+ssi_history_bootstrap" if bootstrap else "ssi_raw",
        "history_fallback_used": bool(bootstrap),
        "history_primary_rows": len(primary), "history_selected_rows": len(selected),
    }


def period_key(raw: Any) -> tuple[int, int] | None:
    text = str(raw or "").strip().upper()
    match = re.fullmatch(r"(\d{4})[-/]?Q([1-4])", text)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    return (int(match.group(1)), (int(match.group(2)) - 1) // 3 + 1) if match else None


def _statement_rows(rows: list[dict[str, Any]], signal_date: str) -> list[dict[str, Any]]:
    observed = date.fromisoformat(signal_date)
    limit = observed.year, (observed.month - 1) // 3 + 1
    return [row for row in rows if (period_key(value(row, "report_period", "period")) or (9999, 4)) <= limit]


def _line_series(rows: list[dict[str, Any]], aliases: Iterable[str]) -> list[tuple[tuple[int, int], float]]:
    priority = {item: index for index, item in enumerate(aliases)}
    by_period: dict[tuple[int, int], tuple[int, float]] = {}
    for row in rows:
        item = str(value(row, "item_id", "id", "line_code") or "")
        period, number = period_key(value(row, "report_period", "period")), finite(value(row, "item_value", "value"))
        if item in priority and period and number is not None:
            previous = by_period.get(period)
            if previous is None or priority[item] < previous[0]:
                by_period[period] = (priority[item], number)
    return sorted((period, number) for period, (_, number) in by_period.items())


def _latest(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    return series[-1][1] if series else None


def _ttm(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    return sum(number for _, number in series[-4:]) if len(series) >= 4 else None


def _quarter_average(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    if not series:
        return None
    # vnstock_quant's VN quarterly profile averages four quarter-end balances.
    # Sparse direct statements retain their latest observation until refresh.
    recent = series[-4:]
    return sum(number for _, number in recent) / len(recent)


def _parent_equity_average(rows: list[dict[str, Any]]) -> float | None:
    equity = _line_series(rows, ALIASES["equity"])[-4:]
    if not equity:
        return None
    minority = dict(_line_series(rows, ALIASES["minority_interest"]))
    return sum(number - minority.get(period, 0) for period, number in equity) / len(equity)


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    return numerator / denominator if numerator is not None and denominator not in (None, 0) else None


def _growth(rows: list[dict[str, Any]], name: str) -> float | None:
    series = _line_series(rows, ALIASES[name])
    if len(series) < 5:
        return None
    current_period, current = series[-1]
    prior = next((number for period, number in reversed(series[:-1]) if period == (current_period[0] - 1, current_period[1])), None)
    return current / abs(prior) - (1 if prior > 0 else -1) if prior not in (None, 0) else None


def _financial(industry: str | None) -> bool:
    text = unicodedata.normalize("NFKD", str(industry or "")).encode("ascii", "ignore").decode().lower()
    return any(term in text for term in ("ngan hang", "chung khoan", "bao hiem", "dich vu tai chinh", "tai chinh ca nhan", "bank", "securities", "insurance", "financial services", "personal finance"))


def _bank(industry: str | None) -> bool:
    text = unicodedata.normalize("NFKD", str(industry or "")).encode("ascii", "ignore").decode().lower()
    return "ngan hang" in text or "bank" in text


def _insurance_or_personal_finance(industry: str | None) -> bool:
    text = unicodedata.normalize("NFKD", str(industry or "")).encode("ascii", "ignore").decode().lower()
    return any(term in text for term in ("bao hiem", "insurance", "tai chinh ca nhan", "personal finance"))


def canonical_fundamental_features(balance: list[dict[str, Any]], income: list[dict[str, Any]], cash: list[dict[str, Any]], signal_date: str, industry: str | None) -> dict[str, Any]:
    balance, income, cash = (_statement_rows(rows, signal_date) for rows in (balance, income, cash))
    revenue, gross, profit = _ttm(income, "revenue"), _ttm(income, "gross_profit"), _ttm(income, "net_profit")
    total_profit = _ttm(income, "net_profit_total")
    latest_profit = _latest(income, "net_profit_total")
    assets = _quarter_average(balance, "total_assets")
    equity = _quarter_average(balance, "equity") if _bank(industry) else _parent_equity_average(balance)
    debt = _latest(balance, "debt")
    if debt is None:
        debt = _latest(balance, "liabilities")
    cfo = _latest(cash, "cfo")
    periods = [period_key(value(row, "report_period", "period")) for row in balance + income + cash]
    periods = [period for period in periods if period]
    latest_period = f"{max(periods)[0]}-Q{max(periods)[1]}" if periods else None
    revenue_growth, profit_growth = _growth(income, "revenue"), _growth(income, "net_profit_total")
    # Gen6's vnstock long-form financial statements do not expose a comparable
    # IS_NET_REVENUE/IS_OPERATING_INCOME growth series for financial sectors.
    # Keep FHSC raw revenue intact; exclude this derived growth input from SSI scoring.
    if _financial(industry):
        revenue_growth = None
    growth_inputs = [number for number in (revenue_growth, profit_growth) if number is not None]
    # ADR-025 (display only): absolute statement figures behind the ratios,
    # and the latest parent-company equity used for P/B. Banks report no
    # minority interest line, so their latest equity is used as is.
    equity_series = _line_series(balance, ALIASES["equity"])
    equity_latest = equity_series[-1][1] if equity_series else None
    if equity_series and not _bank(industry):
        minority = dict(_line_series(balance, ALIASES["minority_interest"]))
        equity_parent_latest = equity_series[-1][1] - minority.get(equity_series[-1][0], 0)
    else:
        equity_parent_latest = equity_latest
    return {
        "revenue_ttm": revenue, "net_profit_ttm": profit, "net_profit_total_ttm": total_profit,
        "total_assets_latest": _latest(balance, "total_assets"), "equity_latest": equity_latest,
        "equity_parent_latest": equity_parent_latest,
        "ratio_roe": _ratio(profit, equity), "ratio_roa": _ratio(profit, assets),
        "ratio_gross_margin": None if _insurance_or_personal_finance(industry) else _ratio(gross, revenue),
        "ratio_net_margin": None if _bank(industry) or _insurance_or_personal_finance(industry) else _ratio(total_profit, revenue),
        "ratio_current": _ratio(_latest(balance, "current_assets"), _latest(balance, "current_liabilities")),
        "ratio_debt_equity": _ratio(debt, _latest(balance, "equity")), "growth_revenue_yoy": revenue_growth,
        "growth_profit_yoy": profit_growth,
        "growth_effective_yoy": sum(max(-.25, min(.25, number)) for number in growth_inputs) / len(growth_inputs) if growth_inputs else None,
        "growth_input_count": len(growth_inputs), "growth_period": latest_period,
        "cash_flow_operating": cfo, "cash_flow_quality": None if _financial(industry) else _ratio(cfo, latest_profit),
        "industry": industry, "fundamental_period": latest_period, "normalization_policy_version": POLICY_VERSION,
        "fundamental_pit_policy": "release_fetch_time_and_report_period_not_after_signal_quarter",
    }
