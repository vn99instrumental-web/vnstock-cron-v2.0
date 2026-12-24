"""Golden answers from vnstock_quant on SSI data (ADR-035, step 4). CI only.

While the sponsor licence lasts (account expiry 2027-03-21), this runs
vnstock_quant 1.3.0 on fixed SSI inputs and freezes inputs and outputs under
``foundation/quant/golden/vnstock_quant-<version>/``. SSI's own library
(``scripts/ssi_quant``) is then checked against these files offline, for as
long as the repository exists, with no vnstock installed.

Inputs come only from SSI's immutable raw releases: daily OHLCV and VNINDEX
(``load_ssi_market_history_through``), FHSC statements mapped by SSI's own
``ssi_quant.fhsc_fields`` and listed shares from the SSI reference list.
Synthetic inputs (seeded) are used only where SSI holds no such data:
intraday trades (micro), corporate events (prices) and the plain-number
functions of portfolio and valuation.

The script uses vnstock_quant only through its public API, as documented by
its own catalog; it never inspects the package's code. It imports
vnstock_quant, so it stays outside the SSI runtime boundary.
"""
from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import io
import json
import math
import random
import sys
import time
import traceback
import warnings
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.ssi_quant import fhsc_fields  # noqa: E402
from scripts.ssi_raw_features import (  # noqa: E402
    industry_map_from_reference, listed_shares_from_reference, load_ssi_market_history_through,
)
from scripts.ssi_raw_store import ENDPOINTS, load_current_manifest, read_dataset  # noqa: E402

# DN large caps, a bank, a broker, an insurer, real estate and a symbol with a
# large corporate action (ADR-028). Every one has the full SSI history.
TA_SYMBOLS = ("VNM", "HPG", "FPT", "MWG", "ACB", "SSI", "BVH", "VHM", "SJS")
SIGNIFICANT = 12
OUTPUT_ROOT = ROOT / "foundation" / "quant" / "golden"


def num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return float(f"{number:.{SIGNIFICANT}g}")


def exact(value: Any) -> float | None:
    """Inputs keep full float precision: rounding them can flip near-ties
    (a high-minus-high equal to a low-minus-low in decimal) and change
    indicators such as DM, ADX and MFI."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def cell(value: Any) -> Any:
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, (int, float)):
        return num(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    item = getattr(value, "item", None)
    if callable(item):
        try:
            return cell(item())
        except Exception:  # noqa: BLE001
            pass
    try:
        return num(value)
    except Exception:  # noqa: BLE001
        return str(value)


def pack(value: Any, index_dates: list[str] | None = None) -> dict[str, Any]:
    """Any vnstock_quant answer as plain JSON; series aligned to the input dates."""
    import pandas as pd

    if value is None:
        return {"type": "none"}
    if isinstance(value, tuple):
        return {"type": "tuple", "items": [pack(item, index_dates) for item in value]}
    if isinstance(value, pd.Series):
        out: dict[str, Any] = {"type": "series", "name": None if value.name is None else str(value.name), "values": [cell(item) for item in value.tolist()]}
        dates = [cell(item) for item in value.index.tolist()]
        if index_dates is None or [str(item)[:10] for item in dates] != index_dates:
            out["index"] = dates
        return out
    if isinstance(value, pd.DataFrame):
        frame = value
        out = {"type": "frame", "columns": [str(column) for column in frame.columns], "values": {str(column): [cell(item) for item in frame[column].tolist()] for column in frame.columns}}
        dates = [cell(item) for item in frame.index.tolist()]
        if index_dates is None or [str(item)[:10] for item in dates] != index_dates:
            out["index"] = dates
        return out
    if isinstance(value, dict):
        nested = (pd.Series, pd.DataFrame, dict, list, tuple)
        return {"type": "dict", "value": {str(key): pack(item, index_dates) if isinstance(item, nested) or hasattr(item, "tolist") else cell(item) for key, item in value.items()}}
    if isinstance(value, (list, tuple)):
        return {"type": "list", "value": [cell(item) for item in value]}
    return {"type": "scalar", "value": cell(value)}


def attempt(function: Callable[[], Any], index_dates: list[str] | None = None) -> dict[str, Any]:
    with warnings.catch_warnings(record=True) as caught, contextlib.redirect_stdout(io.StringIO()):
        warnings.simplefilter("always")
        try:
            result = pack(function(), index_dates)
        except Exception as exc:  # noqa: BLE001
            result = {"type": "error", "error": f"{type(exc).__name__}: {exc}"[:1500], "code": getattr(exc, "code", None)}
    messages = sorted({str(item.message)[:300] for item in caught})
    if messages:
        result["warnings"] = messages
    return result


# --------------------------------------------------------------------------- inputs


def load_inputs() -> dict[str, Any]:
    release_dir, manifest = load_current_manifest()
    equity, index = load_ssi_market_history_through(release_dir)
    reference = [row for envelope in read_dataset(release_dir, ENDPOINTS["reference"][1]) for row in (envelope.get("rows") or [])]
    industries = industry_map_from_reference(reference)
    shares = listed_shares_from_reference(reference)
    statements: dict[str, dict[str, list[dict[str, Any]]]] = {}
    templates: dict[str, str | None] = {}
    statement_releases: dict[str, str] = {}
    releases = sorted((path.parent for path in release_dir.parent.glob("*/manifest.json") if path.parent.name <= release_dir.name), reverse=True)
    for endpoint, statement, annual in (
        ("balance_sheet", "balance", False), ("income_statement", "income", False), ("cash_flow", "cash", False),
        ("income_statement_annual", "income", True), ("cash_flow_annual", "cash", True),
    ):
        # Intraday releases carry no statements: read the newest release that has them.
        source = next((candidate for candidate in releases if (candidate / ENDPOINTS[endpoint][1]).exists()), None)
        if source is None:
            continue
        statement_releases[endpoint] = source.name
        for envelope in read_dataset(source, ENDPOINTS[endpoint][1]):
            symbol = str(envelope.get("symbol") or "").upper()
            if not annual and statement in ("balance", "income"):
                found = fhsc_fields.com_type_from_rows(envelope.get("rows") or [])
                if found and found != "dn" or symbol not in templates:
                    templates[symbol] = found or templates.get(symbol)
            rows = fhsc_fields.expand(envelope.get("rows") or [], statement, annual=annual)
            key = f"{statement}_annual" if annual else statement
            statements.setdefault(symbol, {}).setdefault(key, []).extend(rows)
    for symbol, kinds in statements.items():
        if "balance" in kinds:
            kinds["balance_annual"] = fhsc_fields.year_end_balances(kinds["balance"])
    symbols = sorted(symbol for symbol in statements if symbol in equity)
    return {
        "raw_release_id": manifest["release_id"], "statement_releases": statement_releases,
        "equity": equity, "index": index,
        "industries": {symbol: industries.get(symbol) for symbol in symbols},
        "com_types": {symbol: templates.get(symbol) or fhsc_fields.com_type_for_industry(industries.get(symbol)) for symbol in symbols},
        "shares": {symbol: shares.get(symbol) for symbol in symbols},
        "statements": statements, "fa_symbols": symbols,
    }



def frozen_inputs(out_dir: Path) -> dict[str, Any]:
    """The bars and index of an earlier capture, so a supplement answers on the same data.

    Only the nine TA symbols' bars are frozen; groups that need other market data (fa) refuse
    this mode."""
    with gzip.open(out_dir / "inputs.json.gz", "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    equity = {}
    for symbol, columns in payload["bars"].items():
        equity[symbol] = [
            {"date": date, **{column: columns[column][i] for column in ("open", "high", "low", "close", "volume")}}
            for i, date in enumerate(columns["time"])
        ]
    bench = payload["benchmark"]
    return {
        "raw_release_id": payload["raw_release_id"], "statement_releases": payload["statement_releases"],
        "equity": equity, "index": [{"date": date, "close": close} for date, close in zip(bench["dates"], bench["close"])],
        "fa_symbols": payload["fa"]["symbols"], "frozen": True,
    }

def bars_frame(rows: list[dict[str, Any]]):
    import pandas as pd

    frame = pd.DataFrame(rows)
    frame["time"] = pd.to_datetime(frame["date"])
    frame = frame[["time", "open", "high", "low", "close", "volume"]].astype({column: float for column in ("open", "high", "low", "close", "volume")})
    # SSI daily bars carry no traded value: value = close (thousand dong) x volume x 1000, in dong.
    frame["value"] = frame["close"] * frame["volume"] * 1000.0
    return frame.reset_index(drop=True)


def benchmark_series(index_rows: list[dict[str, Any]], dates: list[str]):
    import pandas as pd

    closes = {row["date"]: float(row["close"]) for row in index_rows}
    return pd.Series([closes.get(day) for day in dates], index=pd.to_datetime(dates), name="VNINDEX", dtype="float64")


# --------------------------------------------------------------------------- groups


# Parameters SSI uses in production (scripts/ssi_raw_features.py) and common
# alternatives, captured besides each indicator's default.
TA_VARIANTS: dict[str, list[dict[str, Any]]] = {
    "sma": [{"length": 20}, {"length": 50}, {"length": 200}],
    "ema": [{"length": 20}, {"length": 50}, {"length": 200}],
    "wma": [{"length": 20}],
    "rsi": [{"length": 7}, {"length": 21}],
    "atr": [{"length": 20}],
    "adx": [{"length": 20}],
    "bbands": [{"length": 20}],
    "willr": [{"length": 20}],
    "mfi": [{"length": 20}],
    "cci": [{"length": 20}],
    "stdev": [{"length": 20}],
    "roc": [{"length": 20}],
    "vwap": [{"anchor": "W"}, {"anchor": "M"}],
}


def capture_ta(quant: Any, frames: dict[str, Any], benches: dict[str, Any]) -> dict[str, Any]:
    catalog = quant.ta.catalog()
    out: dict[str, Any] = {}
    for symbol, frame in frames.items():
        dates = frame["time"].dt.strftime("%Y-%m-%d").tolist()
        data = frame.set_index("time")[["open", "high", "low", "close", "volume"]]
        per: dict[str, Any] = {}
        for row in catalog.to_dict(orient="records"):
            name = row["name"]
            needs_benchmark = "benchmark" in list(row.get("inputs") or [])
            outputs: dict[str, Any] = {}
            for params in [{}] + TA_VARIANTS.get(name, []):
                label = "default" if not params else "_".join(f"{key}={value}" for key, value in sorted(params.items()))
                if needs_benchmark:
                    bench = benches[symbol].copy()
                    result = attempt(lambda: quant.ta.compute(data, name, benchmark=bench, **params), dates)
                    if result["type"] == "error":
                        spec = {"name": name, "id": name, "benchmark": bench, **params}
                        batch = attempt(lambda: quant.ta.compute_many(data, [spec]), dates)
                        result = {"type": "via_compute_many", "first_error": result.get("error"), "result": batch}
                else:
                    result = attempt(lambda: quant.ta.compute(data, name, **params), dates)
                outputs[label] = {"params": {**(row.get("params") or {}), **params}, "output": result}
            per[name] = {"default_params": row.get("params"), "advanced_params": row.get("advanced_params"), "variants": outputs}
        out[symbol] = per
    return out


def capture_candles(quant: Any, frames: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for symbol, frame in frames.items():
        dates = frame["time"].dt.strftime("%Y-%m-%d").tolist()
        data = frame.set_index("time")[["open", "high", "low", "close", "volume"]]
        per = {"scan_raw": attempt(lambda: quant.ta.candles.scan(data, profile="raw", format="matrix"), dates)}
        for name in ("heikin_ashi", "inside_bar", "outside_bar", "pin_bar", "nr4", "nr7"):
            function = getattr(quant.ta.candles, name)
            per[name] = attempt(lambda function=function: function(data), dates)
        out[symbol] = per
    return out


def capture_features(quant: Any, frames: dict[str, Any], benches: dict[str, Any]) -> dict[str, Any]:
    names = quant.features.catalog()["name"].tolist()
    out: dict[str, Any] = {}
    for symbol, frame in frames.items():
        dates = frame["time"].dt.strftime("%Y-%m-%d").tolist()
        bench = benches[symbol].copy()
        out[symbol] = {
            "history_card": attempt(lambda: quant.features.history(frame, bench, limit=0.07, price_unit="thousand"), dates),
            "history_default_windows": attempt(lambda: quant.features.history(frame, bench, features=names, limit=0.07, price_unit="thousand"), dates),
            "profile": attempt(lambda: quant.features.profile(frame, bench, limit=0.07, price_unit="thousand")),
        }
    return out


def capture_risk(quant: Any, frames: dict[str, Any], benches: dict[str, Any]) -> dict[str, Any]:
    import pandas as pd

    rows = quant.risk.catalog().to_dict(orient="records")
    out: dict[str, Any] = {}
    for symbol, frame in frames.items():
        close = pd.Series(frame["close"].to_numpy(), index=pd.to_datetime(frame["time"]))
        bench = benches[symbol]
        per: dict[str, Any] = {}
        for horizon, span in (("full", None), ("last_252", 252)):
            r = quant.risk.returns(close if span is None else close.iloc[-(span + 1):])
            m = quant.risk.returns(bench if span is None else bench.iloc[-(span + 1):])
            value = pd.Series(frame["value"].to_numpy(), index=pd.to_datetime(frame["time"])).loc[r.index]
            answers: dict[str, Any] = {"returns_first_date": str(r.index[0])[:10], "returns_last_date": str(r.index[-1])[:10], "n": int(len(r))}
            for row in rows:
                name = row["name"]
                function = getattr(quant.risk, name)
                if row.get("benchmark"):
                    answers[name] = attempt(lambda function=function: function(r, m))
                else:
                    answers[name] = attempt(lambda function=function: function(r))
            answers["sharpe_ratio_rf_0.03"] = attempt(lambda: quant.risk.sharpe_ratio(r, rf=0.03))
            answers["var_99"] = attempt(lambda: quant.risk.var(r, level=0.99))
            answers["cvar_99"] = attempt(lambda: quant.risk.cvar(r, level=0.99))
            answers["amihud"] = attempt(lambda: quant.risk.amihud(r, value))
            answers["drawdowns"] = attempt(lambda: quant.risk.drawdowns(r))
            answers["summary"] = attempt(lambda: quant.risk.summary(r, m))
            per[horizon] = answers
        out[symbol] = per
    return out


# Line names the reference package reads for some of its inputs, found from the
# MISSING_INPUT reasons of the first capture (run 51274334898). Each one is fed
# from the SSI canonical line of the same meaning; "*" applies to every template.
FA_INTEROP: dict[str, dict[str, str]] = {
    "*": {
        "IS_NET_PROFIT_AFTER_TAX_OF_PARENT": "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY",
        "BS_SHORT_TERM_TRADE_RECEIVABLES": "BS_TRADE_RECEIVABLES",
        "BS_SHORT_TERM_TRADE_PAYABLES": "BS_TRADE_ACCOUNTS_PAYABLE",
    },
    "dn": {"BS_CASH_AND_CASH_EQUIVALENTS": "BS_CASH_AND_PRECIOUS_METALS"},
    "ctck": {"BS_CASH_AND_CASH_EQUIVALENTS": "BS_CASH_AND_PRECIOUS_METALS", "IS_NET_REVENUE": "IS_REVENUE"},
    "dnpnt": {"BS_CASH_AND_CASH_EQUIVALENTS": "BS_CASH_AND_PRECIOUS_METALS"},
    "tctd": {"BS_CASH": "BS_CASH_AND_PRECIOUS_METALS", "BS_LOANS": "BS_LOANS_TO_CUSTOMERS_GROSS"},
}


def with_interop(rows: list[dict[str, Any]], com_type: str) -> list[dict[str, Any]]:
    names = {**FA_INTEROP["*"], **FA_INTEROP.get(com_type, {})}
    present = {(row["period"], row["id"]) for row in rows}
    extra = [
        {"period": row["period"], "id": names[row["id"]], "value": row["value"]}
        for row in rows if row["id"] in names and (row["period"], names[row["id"]]) not in present
    ]
    return rows + extra


def capture_fa(quant: Any, inputs: dict[str, Any]) -> dict[str, Any]:
    import pandas as pd

    out: dict[str, Any] = {"_interop": FA_INTEROP}
    for symbol in inputs["fa_symbols"]:
        com_type = inputs["com_types"][symbol]
        statements = {kind: with_interop(rows, com_type) for kind, rows in inputs["statements"].get(symbol, {}).items()}
        frame = bars_frame(inputs["equity"][symbol])
        shares = inputs["shares"].get(symbol)
        prices = pd.DataFrame({"time": frame["time"], "close": frame["close"]})
        if shares:
            prices["total_shares"] = float(shares)
        variants = {
            "quarterly": [pd.DataFrame(statements.get(kind, []), columns=["period", "id", "value"]) for kind in ("balance", "income", "cash")],
            "quarterly_and_annual": [pd.DataFrame(statements.get(kind, []), columns=["period", "id", "value"]) for kind in ("balance", "income", "cash", "balance_annual", "income_annual", "cash_annual")],
        }
        per: dict[str, Any] = {}
        for variant, frames in variants.items():
            dataset = attempt(lambda frames=frames: quant.fa.Dataset.from_frames({symbol: frames}, prices={symbol: prices}, com_type=inputs["com_types"][symbol], price_unit="thousand"))
            if dataset.get("type") == "error":
                per[variant] = {"dataset_error": dataset}
                continue
            ds = quant.fa.Dataset.from_frames({symbol: frames}, prices={symbol: prices}, com_type=inputs["com_types"][symbol], price_unit="thousand")
            for period in ("quarter", "year"):
                for profile in ("vn", "cfa"):
                    per[f"{variant}/{period}/{profile}"] = attempt(lambda ds=ds, period=period, profile=profile: quant.fa.ratios(ds, ids=None, period=period, profile=profile, format="long"))
        out[symbol] = per
    return out


def capture_portfolio(quant: Any, frames: dict[str, Any]) -> dict[str, Any]:
    import pandas as pd

    pm, val = quant.portfolio, quant.valuation
    closes = pd.DataFrame({symbol: pd.Series(frame["close"].to_numpy(), index=pd.to_datetime(frame["time"])) for symbol, frame in frames.items()}).dropna()
    returns = closes.pct_change().dropna().iloc[-252:]
    symbols = list(returns.columns)
    weights = pd.Series([1.0 / len(symbols)] * len(symbols), index=symbols)
    bench_w = pd.Series([2.0 / len(symbols) if i % 2 == 0 else 0.0 for i in range(len(symbols))], index=symbols)
    bench_w = bench_w / bench_w.sum()
    cov = pm.covariance(returns, method="sample", periods=252)
    mu = returns.mean() * 252
    prices_last = closes.iloc[-1]
    nav = (1 + returns.mean(axis=1)).cumprod() * 10_000.0
    flows = pd.Series([-1_000_000.0, 50_000.0, 60_000.0, 1_250_000.0], index=pd.to_datetime(["2024-01-02", "2024-12-31", "2025-12-31", "2026-12-21"]))
    weights_bop = pd.DataFrame([weights.to_numpy()] * len(returns), index=returns.index, columns=symbols)
    calls: dict[str, Callable[[], Any]] = {
        "covariance_sample": lambda: pm.covariance(returns, method="sample", periods=252),
        "covariance_ledoit_wolf": lambda: pm.covariance(returns, method="ledoit_wolf", periods=252),
        "covariance_ewma": lambda: pm.covariance(returns, method="ewma", lam=0.94, periods=252),
        "min_variance": lambda: pm.min_variance(cov),
        "max_sharpe": lambda: pm.max_sharpe(mu, cov, rf=0.03),
        "efficient_return": lambda: pm.efficient_return(mu, cov, target_return=float(mu.mean())),
        "efficient_risk": lambda: pm.efficient_risk(mu, cov, target_volatility=0.25),
        "frontier": lambda: pm.frontier(mu, cov, points=10),
        "risk_parity": lambda: pm.risk_parity(cov),
        "risk_contribution": lambda: pm.risk_contribution(weights, cov),
        "parametric_var": lambda: pm.parametric_var(weights, cov, level=0.95, value=1e9),
        "ex_ante_tracking_error": lambda: pm.ex_ante_tracking_error(weights, bench_w, cov),
        "concentration": lambda: pm.concentration(weights),
        "diversification_ratio_cfa": lambda: pm.diversification_ratio_cfa(returns),
        "black_litterman": lambda: pm.black_litterman(cov, P=[[1.0] + [0.0] * (len(symbols) - 1)], Q=[0.10], market_weights=weights, delta=2.5),
        "capital_allocation": lambda: pm.capital_allocation(0.04, 0.12, 0.20, [0.0, 0.5, 1.0, 1.5], borrow_rate=0.08),
        "portfolio_returns_none": lambda: pm.portfolio_returns(returns, weights, rebalance=None),
        "portfolio_returns_monthly": lambda: pm.portfolio_returns(returns, weights, rebalance="M"),
        "contribution": lambda: pm.contribution(weights_bop, returns),
        "taa_contribution": lambda: pm.taa_contribution(weights, bench_w, returns.iloc[-1]),
        "scenario_replay": lambda: pm.scenario_replay(weights, returns.iloc[-20:]),
        "stress": lambda: pm.stress(weights, {symbol: -0.1 for symbol in symbols}),
        "risk_decomposition": lambda: pm.risk_decomposition(returns[symbols[0]], returns.mean(axis=1)),
        "lot_round": lambda: pm.lot_round(weights, prices_last, 1e9, price_unit="thousand"),
        "liquidity_days": lambda: pm.liquidity_days(weights, 1e10, prices_last * 1000.0, pd.Series([1e6] * len(symbols), index=symbols), participation=0.2),
        "mean_return_geometric": lambda: pm.mean_return(returns[symbols[0]], kind="geometric"),
        "mean_return_arithmetic": lambda: pm.mean_return(returns[symbols[0]], kind="arithmetic"),
        "mean_return_harmonic": lambda: pm.mean_return(returns[symbols[0]], kind="harmonic"),
        "annualize": lambda: pm.annualize(0.05, days=90),
        "hpr": lambda: pm.hpr(25.0, 28.5, income=1.2),
        "irr": lambda: pm.irr([-100.0, 10.0, 10.0, 110.0], per_year=1),
        "mwr": lambda: pm.mwr(flows),
        "twr": lambda: pm.twr(nav.iloc[::21], None),
        "nav_return": lambda: pm.nav_return(nav.iloc[::21]),
        "fund_report": lambda: pm.fund_report(nav),
        "net_return_chain": lambda: pm.net_return_chain(0.12, expense=0.015, debt_ratio=0.2, borrow_rate=0.09, tax=0.001, inflation=0.035),
        "crisis_covariance": lambda: pm.crisis_covariance(cov, returns.iloc[-60:].corr()),
        "val_ddm_gordon": lambda: val.ddm(0.12, terminal_g=0.05, d0=1500.0),
        "val_ddm_stages": lambda: val.ddm(0.12, terminal_g=0.04, d0=1500.0, stages=[(0.15, 3), (0.08, 2)]),
        "val_fcff": lambda: val.fcff(0.11, [100.0, 110.0, 121.0, 130.0, 138.0], 0.04, debt=200.0, cash=50.0, shares=10.0),
        "val_residual_income": lambda: val.residual_income(0.12, 20000.0, [0.18, 0.17, 0.16, 0.15], 0.3, persistence=0.6),
        "val_sum_of_parts": lambda: val.sum_of_parts([(1000.0, 0.65), (500.0, 1.0), (300.0, 0.35)], net_debt=150.0, holding_cost=20.0, discount=0.1, shares=100.0),
        "val_implied_return": lambda: val.implied_return(30000.0, 0.06, d0=1500.0),
        "val_implied_growth": lambda: val.implied_growth(30000.0, 0.12, d0=1500.0),
        "val_justified_pe_forward": lambda: val.justified_pe(0.4, 0.12, 0.06, kind="forward"),
        "val_justified_pe_trailing": lambda: val.justified_pe(0.4, 0.12, 0.06, kind="trailing"),
        "val_pe_implied": lambda: val.pe_implied(12.0, 0.4, g=0.06),
    }
    return {
        "inputs": {"symbols": symbols, "first_date": str(returns.index[0])[:10], "last_date": str(returns.index[-1])[:10]},
        "answers": {name: attempt(function) for name, function in calls.items()},
    }


def synthetic_ticks(seed: int = 34):
    import pandas as pd

    rng = random.Random(seed)
    rows, price = [], 25_000.0
    for day in ("2026-10-13", "2026-10-14"):
        start = pd.Timestamp(f"{day} 09:15:00", tz="Asia/Ho_Chi_Minh")
        for i in range(1500):
            price = max(1_000.0, price + rng.choice((-50.0, 0.0, 0.0, 50.0)))
            rows.append({
                "time": start + pd.Timedelta(seconds=6 * i), "price": price,
                "volume": float(rng.randint(1, 200) * 100),
                "match_type": "Buy" if rng.random() < 0.52 else "Sell",
            })
    return pd.DataFrame(rows)


def capture_micro(quant: Any) -> dict[str, Any]:
    ticks = synthetic_ticks()
    no_side = ticks.drop(columns=["match_type"])
    bars_5m = quant.micro.bars(ticks, by="time", size="5min")
    return {
        "inputs": {"ticks": pack(ticks)},
        "answers": {
            "classify_auto": attempt(lambda: quant.micro.classify(ticks)),
            "classify_tick_rule": attempt(lambda: quant.micro.classify(no_side, method="tick_rule")),
            "bars_time_5min": attempt(lambda: quant.micro.bars(ticks, by="time", size="5min")),
            "bars_volume_50000": attempt(lambda: quant.micro.bars(ticks, by="volume", size=50_000)),
            "bars_tick_100": attempt(lambda: quant.micro.bars(ticks, by="tick", size=100)),
            "cvd_day": attempt(lambda: quant.micro.cvd(ticks, anchor="D")),
            "vpin_10": attempt(lambda: quant.micro.vpin(quant.micro.bars(ticks, by="volume", size=50_000), window=10)),
            "realized_day": attempt(lambda: quant.micro.realized(bars_5m["close"] if "close" in bars_5m else bars_5m, anchor="D")),
        },
    }


def capture_prices(quant: Any) -> dict[str, Any]:
    import pandas as pd

    tz = "Asia/Ho_Chi_Minh"
    days = pd.bdate_range("2025-06-02", periods=30).tz_localize(tz)
    close = [50_000.0 + 300.0 * ((i * 7) % 11 - 5) for i in range(30)]
    # Ex-right on day 10 (cash 2,000 dong) and day 20 (bonus shares 20%).
    for i in range(10, 30):
        close[i] -= 2_000.0
    for i in range(20, 30):
        close[i] = round(close[i] / 1.2, -1)
    reference = [close[0]] + close[:-1]
    reference[10] = close[9] - 2_000.0
    reference[20] = round(close[19] / 1.2, -1)
    sessions = pd.DataFrame({
        "trading_date": days, "reference_price": reference,
        "ceiling_price": [round(value * 1.07, -2) for value in reference], "floor_price": [round(value * 0.93, -2) for value in reference],
        "open": close, "high": [value * 1.01 for value in close], "low": [value * 0.99 for value in close], "close": close,
        "matched_volume": [1e6 + 1e4 * i for i in range(30)],
    })
    events = pd.DataFrame({
        "event_code": ["DIV", "ISS"], "issue_type": [None, "bonus_share"],
        "event_title_vi": ["Cổ tức tiền 2.000đ", "Cổ phiếu thưởng 20%"],
        "exright_date": [days[10], days[20]], "exercise_ratio": [0.2, 0.2], "value_per_share": [2000.0, None],
    })
    return {
        "inputs": {"sessions": pack(sessions), "events": pack(events)},
        "answers": {
            f"{name}_{mode}_{basis}": attempt(lambda function=getattr(quant.prices, name), mode=mode, basis=basis: function(sessions, events, mode=mode, basis=basis))
            for name in ("adjust", "factors") for mode in ("full", "split") for basis in ("event", "exchange")
        },
    }


# --------------------------------------------------------------------------- output



BACKTEST_SYMBOLS = ("VNM", "HPG", "SSI")
LIMIT_PROFILES = ("vn_hose", "vn_hnx", "vn_upcom")
# Execution settings captured per symbol; an unknown keyword is recorded as an error answer.
BACKTEST_CONFIGS: dict[str, dict[str, Any]] = {
    "default": {},
    "fee_0_15pct": {"fee": 0.0015},
    "frictionless": {"execution": "frictionless", "profile": "frictionless"},
    "init_cash_1e9": {"init_cash": 1_000_000_000.0},
}
DSR_TRIALS = ((1, 0.0), (10, 0.5), (100, 1.0))


def tree(value: Any) -> Any:
    """Nested dict/list answers as plain JSON with numbers at the golden precision."""
    if isinstance(value, dict):
        return {str(key): tree(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [tree(item) for item in value]
    if hasattr(value, "to_dict") and hasattr(value, "columns"):
        return pack(value)
    return cell(value)


def cross_signals(close: list[float], fast: int = 20, slow: int = 50) -> dict[str, list[bool]]:
    """SSI's own fixed signals (stdlib): enter when SMA(fast) crosses above SMA(slow), exit below."""
    def sma(n: int) -> list[float | None]:
        return [None if i + 1 < n else sum(close[i + 1 - n:i + 1]) / n for i in range(len(close))]
    f, sl = sma(fast), sma(slow)
    entries, exits = [False] * len(close), [False] * len(close)
    for i in range(1, len(close)):
        if None in (f[i], sl[i], f[i - 1], sl[i - 1]):
            continue
        entries[i] = f[i - 1] <= sl[i - 1] and f[i] > sl[i]
        exits[i] = f[i - 1] >= sl[i - 1] and f[i] < sl[i]
    return {"entries": entries, "exits": exits}


def attempt_tree(function: Callable[[], Any]) -> dict[str, Any]:
    """Like attempt, for answers made of nested dicts and lists (pack keeps one level only)."""
    holder: dict[str, Any] = {}

    def run() -> Any:
        holder["value"] = function()
        return None

    outcome = attempt(run)
    if outcome.get("type") == "error":
        return outcome
    answer = {"type": "tree", "value": tree(holder["value"])}
    if outcome.get("warnings"):
        answer["warnings"] = outcome["warnings"]
    return answer


def as_list(value: Any) -> list[Any]:
    if callable(value):
        value = value()
    if value is None:
        return []
    if hasattr(value, "tolist"):
        return list(value.tolist())
    return list(value)


def backtest_answer(function: Callable[[], Any], dates: list[str]) -> tuple[dict[str, Any], Any]:
    holder: dict[str, Any] = {}

    def run() -> Any:
        holder["result"] = function()
        return None

    outcome = attempt(run)
    if outcome.get("type") == "error":
        return outcome, None
    res = holder["result"]
    answer: dict[str, Any] = {"type": "backtest"}
    for name, read in (
        ("summary", lambda: tree(res.summary())),
        ("trades", lambda: pack(res.trades_df(include_open=True))),
        ("equity", lambda: pack(res.equity_df(), dates)),
        ("daily_returns", lambda: [cell(item) for item in as_list(getattr(res, "daily_returns", None))]),
    ):
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                answer[name] = read()
        except Exception as exc:  # noqa: BLE001
            answer[name] = {"type": "error", "error": f"{type(exc).__name__}: {exc}"[:1500], "code": getattr(exc, "code", None)}
    if outcome.get("warnings"):
        answer["warnings"] = outcome["warnings"]
    return answer, res


def capture_backtest(quant: Any, frames: dict[str, Any]) -> dict[str, Any]:
    bt = quant.backtest
    out: dict[str, Any] = {"configs": BACKTEST_CONFIGS, "signal_rule": "SMA20 crosses SMA50 (close); entries/exits given per bar"}
    for symbol, frame in frames.items():
        dates = frame["time"].dt.strftime("%Y-%m-%d").tolist()
        data = frame.set_index("time")[["open", "high", "low", "close", "volume"]]
        close = [float(item) for item in frame["close"].tolist()]
        returns = [close[i] / close[i - 1] - 1 for i in range(1, len(close))]
        per: dict[str, Any] = {
            "limit_events": {profile: attempt_tree(lambda profile=profile: bt.detect_limit_events(data, profile=profile)) for profile in LIMIT_PROFILES},
            "deflated_sharpe_ratio": {
                f"trials={trials}/std={std}": attempt(lambda trials=trials, std=std: bt.deflated_sharpe_ratio(returns, periods_per_year=252.0, num_trials=trials, trial_sharpe_std=std))
                for trials, std in DSR_TRIALS
            },
        }
        if symbol in BACKTEST_SYMBOLS:
            signals = cross_signals(close)
            per["signals"] = signals
            runs: dict[str, Any] = {}
            results: dict[str, Any] = {}
            for label, config in BACKTEST_CONFIGS.items():
                runs[label], results[label] = backtest_answer(
                    lambda config=config: bt.run(data, entries=signals["entries"], exits=signals["exits"], symbol=symbol, **config), dates)
            per["run"] = runs
            base = results.get("default")
            if base is not None:
                per["analyze_trades"] = attempt_tree(lambda: bt.analyze_trades(base))
                daily = [float(item) for item in as_list(getattr(base, "daily_returns", None))]
                per["monte_carlo"] = {
                    method: attempt_tree(lambda method=method, extra=extra: bt.monte_carlo(daily, num_paths=1000, seed=42, method=method, **extra))
                    for method, extra in (("iid_returns", {}), ("block_bootstrap", {"block_size": 5}))
                }
        out[symbol] = per
    return out

# --------------------------------------------------------------------------- strategy (ADR-042)
# Answers for the functions SSI had only planned (rule tables, sweep, walk-forward,
# shared-cash portfolio, fund investor) and the other exchange profiles, captured
# on the frozen bars so they sit beside the earlier answers. Inputs are SSI bars and
# SSI's own stdlib signals; budget about 450 uses of the daily 1,000.

STRATEGY_SYMBOLS = ("VNM", "HPG", "SSI")
PORTFOLIO_SYMBOLS = ("VNM", "HPG", "SSI", "FPT", "MWG")


def _ind(name: str, **params: Any) -> dict[str, Any]:
    return {"ind": name, "params": params}


SMA20 = _ind("sma", length=20)
RSI14 = _ind("rsi", length=14)
RULE_TABLES: dict[str, dict[str, Any]] = {
    "sma_cross": {"entry_rules": [{"left": "close", "op": "cross_above", "right": SMA20}],
                  "exit_rules": [{"left": "close", "op": "cross_below", "right": SMA20}]},
    "rsi_band": {"entry_rules": [{"left": RSI14, "op": "lt", "right": 30}],
                 "exit_rules": [{"left": RSI14, "op": "gt", "right": 70}]},
    "all_any": {"entry_logic": "all",
                "entry_rules": [{"left": _ind("ema", length=20), "op": "gt", "right": _ind("ema", length=50)},
                                {"left": RSI14, "op": "gt", "right": 50}],
                "exit_logic": "any",
                "exit_rules": [{"left": "close", "op": "lt", "right": {**_ind("ema", length=20), "scale": 0.97}},
                               {"left": RSI14, "op": "gt", "right": 75}]},
    "vote_volume": {"entry_logic": {"vote_at_least": 2},
                    "entry_rules": [{"left": "close", "op": "gt", "right": SMA20},
                                    {"left": RSI14, "op": "gt", "right": 55},
                                    {"left": "volume", "op": "gt", "right": {**_ind("sma", length=20), "input": "volume", "scale": 1.5}}],
                    "exit_rules": [{"left": "close", "op": "cross_below", "right": SMA20}]},
    "within_bars": {"entry_rules": [{"left": "close", "op": "cross_above", "right": SMA20, "within_bars": 3},
                                    {"left": RSI14, "op": "gt", "right": 50}],
                    "exit_rules": [{"left": "close", "op": "cross_below", "right": _ind("sma", length=50)}]},
    "shift_scale_offset": {"entry_rules": [{"left": "close", "op": "gt", "right": {"col": "high", "shift": 1}}],
                           "exit_rules": [{"left": "close", "op": "lt", "right": {"col": "low", "shift": 1, "scale": 1.0, "offset": -0.1}}]},
    "nested_input": {"entry_rules": [{"left": {**_ind("ema", length=9), "input": RSI14}, "op": "cross_above", "right": 50}],
                     "exit_rules": [{"left": {**_ind("ema", length=9), "input": RSI14}, "op": "cross_below", "right": 50}]},
    "pattern_engulfing": {"entry_rules": [{"left": {"pattern": "cdl_engulfing"}, "op": "gt", "right": 0}],
                          "exit_rules": [{"left": {"pattern": "cdl_engulfing"}, "op": "lt", "right": 0}]},
    "gte_lte": {"entry_rules": [{"left": RSI14, "op": "gte", "right": 60}, {"left": "close", "op": "gt", "right": {"col": "close", "shift": 1}}],
                "exit_rules": [{"left": RSI14, "op": "lte", "right": 40}]},
    "eq_unchanged": {"entry_rules": [{"left": "close", "op": "eq", "right": {"col": "close", "shift": 1}}],
                     "exit_rules": [{"left": "close", "op": "lt", "right": {"col": "close", "shift": 1}}]},
    "macd_hist": {"entry_rules": [{"left": {**_ind("macd", fast=12, slow=26, signal=9), "output": "MACDh"}, "op": "cross_above", "right": 0}],
                  "exit_rules": [{"left": {**_ind("macd", fast=12, slow=26, signal=9), "output": "MACDh"}, "op": "cross_below", "right": 0}]},
    "bbands_short_names": {"entry_rules": [{"left": "close", "op": "lt", "right": {**_ind("bbands", length=20, std=2.0), "output": "BBL"}}],
                           "exit_rules": [{"left": "close", "op": "gt", "right": {**_ind("bbands", length=20, std=2.0), "output": "BBM"}}]},
    "bbands_long_names": {"entry_rules": [{"left": "close", "op": "lt", "right": {**_ind("bbands", length=20, std=2.0), "output": "BBL_20_2.0"}}],
                          "exit_rules": [{"left": "close", "op": "gt", "right": {**_ind("bbands", length=20, std=2.0), "output": "BBM_20_2.0"}}]},
    "value_column": {"entry_rules": [{"left": "value", "op": "gt", "right": {**_ind("sma", length=20), "input": "value", "scale": 2.0}}],
                     "exit_rules": [{"left": RSI14, "op": "gt", "right": 70}]},
    "atr_obv_mfi": {"entry_rules": [
                        {"left": _ind("obv"), "op": "cross_above", "right": {**_ind("sma", length=20), "input": _ind("obv")}},
                        {"left": _ind("mfi", length=14), "op": "lt", "right": 80}],
                    "exit_rules": [{"left": "close", "op": "lt", "right": {"col": "close", "shift": 1, "offset": 0.0, "scale": 0.95}},
                                   {"left": _ind("atr", length=14), "op": "gt", "right": {**_ind("atr", length=14), "shift": 5, "scale": 1.5}}],
                    "exit_logic": "any"},
    "profile_vn": {"entry_rules": [{"left": "close", "op": "cross_above", "right": {**SMA20, "profile": "vn"}}],
                   "exit_rules": [{"left": "close", "op": "cross_below", "right": {**SMA20, "profile": "vn"}}]},
    "weekdays_mon_wed": {"entry_rules": [{"left": "close", "op": "cross_above", "right": SMA20}],
                         "exit_rules": [{"left": "close", "op": "cross_below", "right": SMA20}],
                         "session_weekdays": [0, 1, 2]},
    "feature_mom20": {"entry_rules": [{"left": "mom20", "op": "cross_above", "right": 0}],
                      "exit_rules": [{"left": "mom20", "op": "cross_below", "right": 0}]},
    "short_sma": {"entry_rules": [{"left": "close", "op": "cross_above", "right": SMA20}],
                  "exit_rules": [{"left": "close", "op": "cross_below", "right": SMA20}],
                  "short_entry_rules": [{"left": "close", "op": "cross_below", "right": SMA20}],
                  "short_exit_rules": [{"left": "close", "op": "cross_above", "right": SMA20}]},
}
CAUSALITY_TABLES = ("sma_cross", "rsi_band", "within_bars", "nested_input", "macd_hist")
SWEEP_GRID = ((10, 30), (10, 50), (20, 50), (20, 100))


def momentum(close: list[float], n: int = 20) -> list[float | None]:
    """SSI's own stdlib feature: close / close n bars earlier - 1."""
    return [None if i < n else close[i] / close[i - n] - 1 for i in range(len(close))]


def signal_tasks(close: list[float]) -> list[dict[str, Any]]:
    tasks = []
    for fast, slow in SWEEP_GRID:
        signals = cross_signals(close, fast, slow)
        tasks.append({"param_id": f"sma_{fast}_{slow}", "params": {"fast": fast, "slow": slow}, **signals})
    return tasks


def trade_rows(frame: Any) -> list[dict[str, Any]]:
    """Fund orders as JSON: dates as YYYY-MM-DD, columns a row does not use left out."""
    rows = []
    for row in frame.to_dict("records"):
        rows.append({key: (value.strftime("%Y-%m-%d") if hasattr(value, "strftime") else cell(value))
                     for key, value in row.items() if not (isinstance(value, float) and math.isnan(value))})
    return rows


def capture_strategy(quant: Any, frames: dict[str, Any]) -> dict[str, Any]:
    import pandas as pd

    bt, pm = quant.backtest, quant.portfolio
    out: dict[str, Any] = {
        "rule_tables": RULE_TABLES, "sweep_grid": [list(pair) for pair in SWEEP_GRID],
        "signal_rule": "SMA(fast) crosses SMA(slow) on close (SSI stdlib); position_score/mom20 = close/close[-20] - 1",
        "listings": {name: attempt_tree(lambda name=name: getattr(bt, name)()) for name in ("list_profiles", "list_presets", "list_indicators")},
    }
    data: dict[str, Any] = {}
    for symbol in sorted(set(STRATEGY_SYMBOLS) | set(PORTFOLIO_SYMBOLS)):
        if symbol in frames:
            data[symbol] = frames[symbol].set_index("time")[["open", "high", "low", "close", "volume", "value"]]
    per_symbol: dict[str, Any] = {}
    for symbol in STRATEGY_SYMBOLS:
        if symbol not in data:
            continue
        frame = data[symbol]
        dates = frame.index.strftime("%Y-%m-%d").tolist()
        close = [float(item) for item in frame["close"].tolist()]
        mom = momentum(close)
        features = {"mom20": [float("nan") if item is None else item for item in mom]}
        ohlcv = frame[["open", "high", "low", "close", "volume"]]
        per: dict[str, Any] = {"eval_rule_dsl": {}, "causality": {}, "run_rule_dsl": {}, "run_profiles": {}}
        for name, table in RULE_TABLES.items():
            kwargs: dict[str, Any] = {}
            if name == "feature_mom20":
                kwargs["features"] = features
            if name == "short_sma":
                kwargs["allow_short"] = True
            per["eval_rule_dsl"][name] = attempt_tree(lambda table=table, kwargs=kwargs: bt.eval_rule_dsl(table, frame, **kwargs))
        for name in CAUSALITY_TABLES:
            per["causality"][name] = attempt_tree(lambda name=name: bt.check_rule_dsl_causality(RULE_TABLES[name], frame))
        per["causality"]["sma_cross_cuts_300_500_700"] = attempt_tree(
            lambda: bt.check_rule_dsl_causality(RULE_TABLES["sma_cross"], frame, cuts=[300, 500, 700]))
        for name in ("sma_cross", "all_any"):
            per["run_rule_dsl"][name], _ = backtest_answer(
                lambda name=name: bt.run(ohlcv, rule_dsl=RULE_TABLES[name], symbol=symbol), dates)
        signals = cross_signals(close)
        for profile in ("vn_hnx", "vn_upcom"):
            per["run_profiles"][profile], _ = backtest_answer(
                lambda profile=profile: bt.run(ohlcv, entries=signals["entries"], exits=signals["exits"], symbol=symbol, profile=profile), dates)

        tasks = signal_tasks(close)
        dsl_tasks = [{"param_id": "dsl_sma_cross", "params": {"length": 20}, "rule_dsl": RULE_TABLES["sma_cross"]},
                     {"param_id": "dsl_rsi_band", "params": {"length": 14}, "rule_dsl": RULE_TABLES["rsi_band"]}]
        base = tasks[2]
        stop_tasks = [{**base, "param_id": "sma_20_50_sl7", "stop_loss_pct": 0.07},
                      {**base, "param_id": "sma_20_50_tp15", "take_profit_pct": 0.15},
                      {**base, "param_id": "sma_20_50_hold20", "max_holding_bars": 20}]
        per["sweep"] = {
            "signals": attempt_tree(lambda: bt.sweep(ohlcv, tasks, symbol=symbol)),
            "signals_min_trades_5": attempt_tree(lambda: bt.sweep(ohlcv, tasks, symbol=symbol, min_trades=5)),
            "signals_metric_total_return_pct": attempt_tree(lambda: bt.sweep(ohlcv, tasks, symbol=symbol, metric="total_return_pct")),
            "signals_and_dsl": attempt_tree(lambda: bt.sweep(ohlcv, tasks + dsl_tasks, symbol=symbol)),
            "stops": attempt_tree(lambda: bt.sweep(ohlcv, stop_tasks, symbol=symbol)),
        }
        per["walk_forward"] = {"train_252_test_63": attempt_tree(lambda: bt.walk_forward(ohlcv, tasks, symbol=symbol))}
        if symbol == STRATEGY_SYMBOLS[0]:
            per["walk_forward"]["train_126_test_42"] = attempt_tree(
                lambda: bt.walk_forward(ohlcv, tasks[:3], symbol=symbol, train_bars=126, test_bars=42))
        per_symbol[symbol] = per
    out["symbols"] = per_symbol

    def asset(symbol: str, *, signals: bool = True, weight: float | None = None, score: bool = False, dsl: str | None = None) -> dict[str, Any]:
        frame = data[symbol][["open", "high", "low", "close", "volume"]]
        close = [float(item) for item in frame["close"].tolist()]
        item: dict[str, Any] = {"symbol": symbol, "data": frame}
        if dsl:
            item["rule_dsl"] = RULE_TABLES[dsl]
        elif signals:
            item.update(cross_signals(close))
        if weight is not None:
            item["weight"] = weight
        if score:
            item["position_score"] = [float("nan") if value is None else value for value in momentum(close)]
        return item

    three = [symbol for symbol in STRATEGY_SYMBOLS if symbol in data]
    five = [symbol for symbol in PORTFOLIO_SYMBOLS if symbol in data]
    union = sorted({day for symbol in five for day in data[symbol].index.strftime("%Y-%m-%d")})
    cases: dict[str, Callable[[], Any]] = {
        "equal_signals": lambda: bt.run_portfolio([asset(symbol) for symbol in three]),
        "weights_30": lambda: bt.run_portfolio([asset(symbol, weight=0.3) for symbol in three]),
        "rebalance_month": lambda: bt.run_portfolio([asset(symbol, signals=False, weight=1 / 3) for symbol in three], rebalance={"period": "month"}),
        "rebalance_every_21_threshold": lambda: bt.run_portfolio([asset(symbol, signals=False, weight=0.3) for symbol in three], rebalance={"every_bars": 21, "threshold": 0.05}),
        "rotational_top2": lambda: bt.run_portfolio([asset(symbol, signals=False, score=True) for symbol in five], rotational={"top_n": 2, "every_bars": 21}),
        "max_open_2": lambda: bt.run_portfolio([asset(symbol, score=True) for symbol in five], max_open_positions=2),
        "five_equal": lambda: bt.run_portfolio([asset(symbol) for symbol in five]),
        "rule_dsl_assets": lambda: bt.run_portfolio([asset(symbol, dsl="sma_cross") for symbol in three]),
        "frictionless": lambda: bt.run_portfolio([asset(symbol) for symbol in three], execution="frictionless", profile="frictionless"),
    }
    out["run_portfolio"] = {"symbols": {"three": three, "five": five}, "dates": union,
                            "cases": {name: backtest_answer(function, union)[0] for name, function in cases.items()}}

    closes = pd.DataFrame({symbol: data[symbol]["close"] for symbol in five}).dropna()
    nav = (1 + closes.pct_change().fillna(0.0).mean(axis=1)).cumprod() * 10_000.0
    days = list(nav.index)

    def saturday_after(i: int):
        day = days[i]
        return day + pd.Timedelta(days=(5 - day.weekday()) % 7 or 7)

    trades = pd.DataFrame([
        {"date": days[5], "side": "buy", "amount": 100_000_000.0},
        {"date": saturday_after(120), "side": "buy", "amount": 50_000_000.0},
        {"date": days[400], "side": "sell", "units": 6_000.0},
        {"date": days[700], "side": "sell", "units": 2_000.0},
    ])
    long_hold = pd.DataFrame([{"date": days[0], "side": "buy", "amount": 100_000_000.0},
                              {"date": days[-1], "side": "sell", "units": 5_000.0}])
    out["fund_investor"] = {
        "nav": {"dates": [day.strftime("%Y-%m-%d") for day in days], "values": [cell(value) for value in nav.tolist()]},
        "trades": trade_rows(trades),
        "long_hold_trades": trade_rows(long_hold),
        "answers": {
            "defaults": attempt_tree(lambda: pm.fund_investor(nav, trades)),
            "fees_and_tax": attempt_tree(lambda: pm.fund_investor(nav, trades, subscription_fee=0.003, redemption_fee=[(0, 0.02), (180, 0.01), (730, 0.0)], sale_tax=0.001, tax_exempt_years=2)),
            "no_exemption_mid_valuation": attempt_tree(lambda: pm.fund_investor(nav, trades, subscription_fee=0.002, redemption_fee=[(0, 0.01)], sale_tax=0.001, tax_exempt_years=0, valuation_date=days[600])),
            "long_hold_exempt": attempt_tree(lambda: pm.fund_investor(nav, long_hold, sale_tax=0.001, tax_exempt_years=2)),
        },
    }
    return out


def capture_strategy_runs(quant: Any, frames: dict[str, Any]) -> dict[str, Any]:
    """Full single runs (trades, equity, summary) of every sweep task, so a sweep row
    that differs can be traced to the trade that differs. About 21 uses."""
    bt = quant.backtest
    out: dict[str, Any] = {}
    for symbol in STRATEGY_SYMBOLS:
        if symbol not in frames:
            continue
        frame = frames[symbol].set_index("time")[["open", "high", "low", "close", "volume"]]
        dates = frame.index.strftime("%Y-%m-%d").tolist()
        close = [float(item) for item in frame["close"].tolist()]
        tasks = signal_tasks(close)
        base = tasks[2]
        stops = {"sma_20_50_sl7": {"stop_loss_pct": 0.07}, "sma_20_50_tp15": {"take_profit_pct": 0.15},
                 "sma_20_50_hold20": {"max_holding_bars": 20}}
        per: dict[str, Any] = {}
        for task in tasks:
            per[task["param_id"]], _ = backtest_answer(
                lambda task=task: bt.run(frame, entries=task["entries"], exits=task["exits"], symbol=symbol), dates)
        for name, extra in stops.items():
            per[name], _ = backtest_answer(
                lambda extra=extra: bt.run(frame, entries=base["entries"], exits=base["exits"], symbol=symbol, **extra), dates)
        out[symbol] = per
    return out


def write_gz(path: Path, payload: Any) -> dict[str, Any]:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    # mtime=0 keeps the file byte-identical for identical content.
    with path.open("wb") as handle, gzip.GzipFile(fileobj=handle, mode="wb", compresslevel=9, mtime=0) as gz:
        gz.write(raw)
    return {"file": path.name, "bytes": path.stat().st_size, "json_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def count_errors(node: Any) -> tuple[int, int]:
    ok = errors = 0
    if isinstance(node, dict):
        if node.get("type") == "error":
            return 0, 1
        if node.get("type") in ("series", "frame", "scalar", "tuple", "list", "dict", "none"):
            return 1, 0
        for value in node.values():
            a, b = count_errors(value)
            ok, errors = ok + a, errors + b
    return ok, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--groups", default="inputs,ta,candles,features,risk,fa,portfolio,micro,prices")
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    parser.add_argument(
        "--inputs-source", choices=("live", "frozen"), default="live",
        help="live: newest SSI raw release; frozen: the bars of this version's inputs.json.gz (supplement)",
    )
    args = parser.parse_args()
    groups = [item.strip() for item in args.groups.split(",") if item.strip()]
    if args.inputs_source == "frozen" and ({"inputs", "fa"} & set(groups)):
        parser.error("--inputs-source frozen cannot rewrite inputs or capture fa (fa needs every symbol's closes)")

    with contextlib.redirect_stdout(io.StringIO()):
        import vnstock_quant as quant
        import vnstock_quant.backtest  # noqa: F401
        import vnstock_quant.fa  # noqa: F401
        import vnstock_quant.features  # noqa: F401
        import vnstock_quant.micro  # noqa: F401
        import vnstock_quant.portfolio  # noqa: F401
        import vnstock_quant.prices  # noqa: F401
        import vnstock_quant.risk  # noqa: F401
        import vnstock_quant.ta  # noqa: F401
        import vnstock_quant.valuation  # noqa: F401
    version = quant.build_info().get("version")
    out_dir = args.output_root / f"vnstock_quant-{version}"
    started = time.time()
    if args.inputs_source == "frozen":
        if not (out_dir / "inputs.json.gz").exists() or not (out_dir / "manifest.json").exists():
            raise SystemExit(f"no frozen capture under {out_dir}")
        inputs = frozen_inputs(out_dir)
    else:
        inputs = load_inputs()
    symbols = [symbol for symbol in TA_SYMBOLS if symbol in inputs["equity"]]
    frames = {symbol: bars_frame(inputs["equity"][symbol]) for symbol in symbols}
    benches = {symbol: benchmark_series(inputs["index"], frames[symbol]["time"].dt.strftime("%Y-%m-%d").tolist()) for symbol in symbols}

    files: dict[str, Any] = {}
    counts: dict[str, Any] = {}
    if "inputs" in groups:
        payload = {
            "raw_release_id": inputs["raw_release_id"], "statement_releases": inputs["statement_releases"],
            "price_unit": "thousand_dong", "value_definition": "close * volume * 1000 (dong)",
            "bars": {symbol: {column: [exact(item) for item in frames[symbol][column].tolist()] if column != "time" else frames[symbol]["time"].dt.strftime("%Y-%m-%d").tolist() for column in frames[symbol].columns} for symbol in symbols},
            "benchmark": {"symbol": "VNINDEX", "dates": [row["date"] for row in inputs["index"]], "close": [exact(row["close"]) for row in inputs["index"]]},
            "fa": {"symbols": inputs["fa_symbols"], "industries": inputs["industries"], "com_types": inputs["com_types"], "shares": inputs["shares"], "statements": {symbol: inputs["statements"].get(symbol, {}) for symbol in inputs["fa_symbols"]}},
        }
        files["inputs"] = write_gz(out_dir / "inputs.json.gz", payload)
    runners: dict[str, Callable[[], Any]] = {
        "ta": lambda: capture_ta(quant, frames, benches),
        "candles": lambda: capture_candles(quant, frames),
        "features": lambda: capture_features(quant, frames, benches),
        "risk": lambda: capture_risk(quant, frames, benches),
        "fa": lambda: capture_fa(quant, inputs),
        "portfolio": lambda: capture_portfolio(quant, frames),
        "micro": lambda: capture_micro(quant),
        "prices": lambda: capture_prices(quant),
        "backtest": lambda: capture_backtest(quant, frames),
        "strategy": lambda: capture_strategy(quant, frames),
        "strategy_runs": lambda: capture_strategy_runs(quant, frames),
    }
    for group, runner in runners.items():
        if group not in groups:
            continue
        group_started = time.time()
        try:
            payload = runner()
        except Exception:  # noqa: BLE001
            payload = {"group_error": traceback.format_exc()[-3000:]}
        files[group] = write_gz(out_dir / f"{group}.json.gz", payload)
        ok, errors = count_errors(payload)
        counts[group] = {"answers": ok, "errors": errors, "seconds": round(time.time() - group_started, 1)}
        print(json.dumps({"group": group, **counts[group], **files[group]}), flush=True)

    manifest = {
        "schema_version": 1,
        "reference_package": "vnstock_quant", "reference_version": version,
        "build_info": quant.build_info(), "entitlement_tier": (quant.entitlement() or {}).get("tier"),
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "raw_release_id": inputs["raw_release_id"], "ta_symbols": symbols, "fa_symbols": inputs["fa_symbols"],
        "significant_digits": SIGNIFICANT, "files": files, "counts": counts,
        "seconds": round(time.time() - started, 1),
    }
    previous = out_dir / "manifest.json"
    if args.inputs_source == "frozen":
        # A supplement keeps the frozen capture's identity and records itself beside it.
        old = json.loads(previous.read_text(encoding="utf-8"))
        old["files"] = {**old.get("files", {}), **files}
        old["counts"] = {**old.get("counts", {}), **counts}
        supplements = old.setdefault("supplements", {})
        for group in files:
            supplements[group] = {
                "captured_at": manifest["captured_at"], "reference_version": version,
                "entitlement_tier": manifest["entitlement_tier"], "inputs": "frozen inputs.json.gz",
            }
        manifest = old
    elif previous.exists() and set(groups) != set(runners) | {"inputs"}:
        old = json.loads(previous.read_text(encoding="utf-8"))
        manifest["files"] = {**old.get("files", {}), **files}
        manifest["counts"] = {**old.get("counts", {}), **counts}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(previous), "counts": manifest["counts"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
