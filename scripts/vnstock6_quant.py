"""Vnstock Quant calculations for the generation-6 production pipeline."""
from __future__ import annotations
import hashlib
import math
import re
import unicodedata
from typing import Any
import pandas as pd
from vnstock import Fundamental
from vnstock_quant import fa, ta
try:
    from shared_normalization import (
        POLICY_VERSION as SHARED_INPUT_POLICY_VERSION,
        canonical_fundamental_features,
        is_financial_industry,
    )
except ModuleNotFoundError:
    from scripts.shared_normalization import POLICY_VERSION as SHARED_INPUT_POLICY_VERSION, canonical_fundamental_features, is_financial_industry

RATIO_IDS=("RT_PRT_ROE","RT_PRT_ROA","RT_PRT_GROSS_MARGIN","RT_PRT_NET_MARGIN","RT_LQD_CR","RT_LEV_DE")
CASH_FLOW_FORMULA_VERSION="vnstock-financial-ttm-1.0.0"

def finite(value: Any) -> float | None:
    try:
        number=float(value)
        return number if math.isfinite(number) else None
    except (TypeError,ValueError):
        return None

def _last(value: Any) -> float | None:
    if isinstance(value,(pd.Series,pd.DataFrame)) and not value.empty:
        return finite(value.iloc[-1] if isinstance(value,pd.Series) else value.iloc[-1,-1])
    return finite(value)
def _local_indicator(data: pd.DataFrame, key: str, length: int | None = None) -> float | None:
    """Deterministic technical fallback used only when vnstock_quant quota is exhausted."""
    close=pd.to_numeric(data["close"],errors="coerce")
    if key=="ema":
        period=int(length or 14)
        return _last(close.ewm(span=period,adjust=False,min_periods=period).mean())
    if key=="rsi":
        period=int(length or 14); delta=close.diff()
        gain=delta.clip(lower=0).ewm(alpha=1/period,adjust=False,min_periods=period).mean()
        loss=(-delta.clip(upper=0)).ewm(alpha=1/period,adjust=False,min_periods=period).mean()
        denominator=_last(loss)
        if denominator is None: return None
        if denominator==0: return 100.0
        numerator=_last(gain)
        return finite(100-(100/(1+(numerator or 0)/denominator)))
    if key=="atr":
        period=int(length or 14)
        high=pd.to_numeric(data["high"],errors="coerce")
        low=pd.to_numeric(data["low"],errors="coerce")
        previous=close.shift(1)
        tr=pd.concat(((high-low).abs(),(high-previous).abs(),(low-previous).abs()),axis=1).max(axis=1)
        return _last(tr.ewm(alpha=1/period,adjust=False,min_periods=period).mean())
    if key=="obv":
        volume=pd.to_numeric(data["volume"],errors="coerce").fillna(0)
        direction=pd.Series(0.0,index=close.index)
        direction.loc[close.diff()>0]=1.0
        direction.loc[close.diff()<0]=-1.0
        if len(direction): direction.iloc[0]=1.0
        return _last((direction*volume).cumsum())
    raise ValueError(f"Unknown local technical fallback: {key}")

def _quota_fallback(data: pd.DataFrame, output_key: str) -> float | None:
    if output_key.startswith("ema"):
        return _local_indicator(data,"ema",int(output_key[3:]))
    if output_key=="rsi14": return _local_indicator(data,"rsi",14)
    if output_key=="atr14": return _local_indicator(data,"atr",14)
    if output_key=="obv": return _local_indicator(data,"obv")
    return None


def _wilder_adx_supertrend(data: pd.DataFrame, length: int = 14, st_length: int = 10, multiplier: float = 3.0) -> tuple[float | None,float | None]:
    high=pd.to_numeric(data["high"],errors="coerce"); low=pd.to_numeric(data["low"],errors="coerce"); close=pd.to_numeric(data["close"],errors="coerce")
    previous=close.shift(1); tr=pd.concat(((high-low).abs(),(high-previous).abs(),(low-previous).abs()),axis=1).max(axis=1)
    up=high.diff(); down=-low.diff(); plus_dm=up.where((up>down)&(up>0),0.0); minus_dm=down.where((down>up)&(down>0),0.0)
    atr=tr.ewm(alpha=1/length,adjust=False,min_periods=length).mean(); plus_di=100*plus_dm.ewm(alpha=1/length,adjust=False,min_periods=length).mean()/atr; minus_di=100*minus_dm.ewm(alpha=1/length,adjust=False,min_periods=length).mean()/atr
    dx=100*(plus_di-minus_di).abs()/(plus_di+minus_di).replace(0,float("nan")); adx=finite(dx.ewm(alpha=1/length,adjust=False,min_periods=length).mean().iloc[-1])
    st_atr=tr.ewm(alpha=1/st_length,adjust=False,min_periods=st_length).mean(); middle=(high+low)/2; upper=(middle+multiplier*st_atr).copy(); lower=(middle-multiplier*st_atr).copy(); trend=pd.Series(index=data.index,dtype=float)
    for i in range(1,len(data)):
        if pd.notna(upper.iloc[i-1]) and close.iloc[i-1]<=upper.iloc[i-1]: upper.iloc[i]=min(upper.iloc[i],upper.iloc[i-1])
        if pd.notna(lower.iloc[i-1]) and close.iloc[i-1]>=lower.iloc[i-1]: lower.iloc[i]=max(lower.iloc[i],lower.iloc[i-1])
        prior=trend.iloc[i-1]
        if pd.isna(prior): trend.iloc[i]=lower.iloc[i] if close.iloc[i]>=middle.iloc[i] else upper.iloc[i]
        elif prior==upper.iloc[i-1]: trend.iloc[i]=lower.iloc[i] if close.iloc[i]>upper.iloc[i] else upper.iloc[i]
        else: trend.iloc[i]=upper.iloc[i] if close.iloc[i]<lower.iloc[i] else lower.iloc[i]
    return adx,finite(trend.iloc[-1])
def technical_indicators(frame: pd.DataFrame) -> dict[str,Any]:
    data=frame[["open","high","low","close","volume"]].copy()
    output={"engine":"vnstock_quant.ta","version":"1.0.0","errors":{},"fallback_indicators":[]}
    specs={"ema20":("ema",{"length":20}),"ema50":("ema",{"length":50}),"ema200":("ema",{"length":200}),"rsi14":("rsi",{"length":14}),"atr14":("atr",{"length":14}),"obv":("obv",{})}
    for key,(name,params) in specs.items():
        try: output[key]=_last(ta.compute(data,name,**params))
        except Exception as exc:
            code=getattr(exc,"code",None)
            if code=="QUANT_TRIAL_EXHAUSTED":
                output[key]=_quota_fallback(data,key)
                output["fallback_indicators"].append(key)
                output["errors"][key]={"type":type(exc).__name__,"code":code,"fallback":"local_reference"}
            else:
                output[key]=None
                output["errors"][key]={"type":type(exc).__name__,"code":code,"action":getattr(exc,"action",None)}
    if output["fallback_indicators"]:
        output.update({"engine":"vnstock_quant.ta+local_reference","version":"1.1.0"})
    output["adx14"],output["supertrend"]=_wilder_adx_supertrend(data)
    output["derived_engine"]="local_wilder_reference"
    return output

def _clip(value: float) -> float:
    return max(-1.0,min(1.0,value))

def _is_financial_industry(industry: str | None) -> bool:
    sector=unicodedata.normalize("NFKD",str(industry or "")).encode("ascii","ignore").decode().lower()
    return any(term in sector for term in ("ngan hang","chung khoan","bao hiem","dich vu tai chinh","tai chinh ca nhan","bank","securities","insurance","financial services","personal finance"))

def _latest_statement_period(frame: pd.DataFrame) -> str | None:
    """Read actual reported quarter from normalized FHSC statement rows.

    Unknown source periods stay null: never substitute today's run date.
    """
    if frame is None or frame.empty or "period" not in frame.columns:
        return None
    quarters: list[tuple[int, int]] = []
    for raw in frame["period"].dropna().unique():
        value = str(raw).strip().upper()
        match = re.fullmatch(r"(\d{4})[-/]?Q([1-4])", value)
        if match:
            year, quarter = int(match.group(1)), int(match.group(2))
        else:
            end_date = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
            if not end_date:
                continue
            year, month, day = map(int, end_date.groups())
            if not (1 <= month <= 12 and 1 <= day <= 31):
                continue
            quarter = (month - 1) // 3 + 1
        quarters.append((year, quarter))
    if not quarters:
        return None
    year, quarter = max(quarters)
    return f"{year}-Q{quarter}"


def _statement_signature(frames: list[pd.DataFrame]) -> str:
    """Hash only period/line/value statement content, independent of row order."""
    digest=hashlib.sha256()
    for name,frame in zip(("balance_sheet","income_statement","cash_flow"),frames):
        columns=[column for column in ("period","id","line_code","value") if column in frame]
        if not columns:
            columns=sorted(str(column) for column in frame.columns)
        stable=frame[columns].copy()
        for column in columns:
            stable[column]=stable[column].astype(str)
        stable=stable.sort_values(columns).reset_index(drop=True)
        digest.update(name.encode("utf-8"))
        digest.update(stable.to_json(orient="records",force_ascii=False).encode("utf-8"))
    return digest.hexdigest()


def _growth(frames: list[pd.DataFrame], codes: tuple[str,...]) -> float | None:
    chunks=[]
    for frame in frames:
        column="id" if "id" in frame else "line_code" if "line_code" in frame else None
        if column and "period" in frame and "value" in frame:
            chunks.append(frame[frame[column].astype(str).isin(codes)][["period","value"]])
    if not chunks: return None
    values=pd.concat(chunks).drop_duplicates("period",keep="last").sort_values("period")
    values["value"]=pd.to_numeric(values["value"],errors="coerce")
    values=values.dropna()
    if len(values)<5: return None
    current,prior=finite(values.iloc[-1]["value"]),finite(values.iloc[-5]["value"])
    if current is None or prior in (None,0): return None
    return current/abs(prior)-(1 if prior>0 else -1)


def _quarter_index(raw: Any) -> int | None:
    value = str(raw or "").strip().upper()
    match = re.fullmatch(r"(\d{4})[-/]?Q([1-4])", value)
    if match:
        return int(match.group(1)) * 4 + int(match.group(2)) - 1
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
    if match:
        year, month, day = map(int, match.groups())
        if 1 <= month <= 12 and 1 <= day <= 31:
            return year * 4 + (month - 1) // 3
    return None


def _quarterly_ttm(frame: pd.DataFrame, codes: tuple[str, ...]) -> tuple[float, int] | None:
    """Sum four consecutive quarterly values from vnstock's own FHSC frames."""
    if frame is None or frame.empty or "period" not in frame or "value" not in frame:
        return None
    column = "id" if "id" in frame else "line_code" if "line_code" in frame else None
    if column is None:
        return None
    priority = {code: rank for rank, code in enumerate(codes)}
    values: dict[int, tuple[int, float]] = {}
    for _, row in frame.iterrows():
        code = str(row[column])
        period, number = _quarter_index(row["period"]), finite(row["value"])
        if code not in priority or period is None or number is None:
            continue
        previous = values.get(period)
        if previous is None or priority[code] < previous[0]:
            values[period] = priority[code], number
    recent = sorted(values)[-4:]
    if len(recent) != 4 or recent != list(range(recent[0], recent[0] + 4)):
        return None
    return sum(values[period][1] for period in recent), recent[-1]

def fundamental_factors_from_frames(
    symbol: str, frames: list[pd.DataFrame], industry: str | None = None,
    known_signature: str | None = None,
    signal_date: str | None = None,
) -> dict[str, Any]:
    """Calculate Gen6 fundamentals from provider-raw FHSC frames.

    Provider-neutral normalization is shared, but Gen6 independently transforms
    the canonical values into its own factors, signals, and scores; no
    SSI-calculated field is consumed.
    """
    statements = {}
    normalization_policy_version = SHARED_INPUT_POLICY_VERSION
    names = ("balance_sheet", "income_statement", "cash_flow")
    try:
        if len(frames) != 3:
            raise ValueError("GEN6_RAW_FUNDAMENTAL_REQUIRES_THREE_STATEMENTS")
        normalized: list[pd.DataFrame] = []
        for name, frame in zip(names, frames):
            value = frame.copy() if isinstance(frame, pd.DataFrame) else pd.DataFrame(frame)
            normalized.append(value)
            statements[name] = {
                "status": "success" if not value.empty else "empty",
                "rows": len(value), "schema_changes": [], "identity_issue_count": 0,
            }
        frames = normalized
        statement_periods = {
            name: _latest_statement_period(frame)
            for name, frame in zip(("balance-sheet", "income-statement", "cash-flow"), frames)
        }
        period_metadata = {
            "latest_statement_periods": statement_periods,
            "latest_income_period": statement_periods["income-statement"],
            "cash_flow_period": statement_periods["cash-flow"],
        }
        statement_signature = _statement_signature(frames)
        if known_signature and statement_signature == known_signature:
            return {
                "unchanged": True, "statement_signature": statement_signature,
                "statements": statements, **period_metadata,
                "engine": "gen6_fundamental+shared_input_normalization", "version": "2.0.0",
                "normalization_policy_version": normalization_policy_version,
            }
        reported = [item for item in statement_periods.values() if item]
        if signal_date is None:
            latest = max(reported) if reported else None
            if latest:
                year, quarter = latest.split("-Q")
                signal_date = f"{year}-{int(quarter) * 3:02d}-28"
            else:
                signal_date = "9999-12-31"

        raw_rows = [frame.to_dict(orient="records") for frame in frames]
        canonical = canonical_fundamental_features(
            raw_rows[0], raw_rows[1], raw_rows[2], signal_date, industry,
        )
        ratios = {
            "RT_PRT_ROE": canonical.get("ratio_roe"),
            "RT_PRT_ROA": canonical.get("ratio_roa"),
            "RT_PRT_GROSS_MARGIN": canonical.get("ratio_gross_margin"),
            "RT_PRT_NET_MARGIN": canonical.get("ratio_net_margin"),
            "RT_LQD_CR": canonical.get("ratio_current"),
            "RT_LEV_DE": canonical.get("ratio_debt_equity"),
        }
        ratios = {key: number for key, value in ratios.items() if (number := finite(value)) is not None}

        # Raw production does not recompute an unused vnstock_quant ratio table.
        # Canonical provider rows are sufficient for both independent scorers;
        # skipping this audit-only calculation keeps calculator retries fast.
        quant_ratios: dict[str, float] = {}
        parts = []
        for key, center, scale, invert in (
            ("RT_PRT_ROE", .08, .15, False), ("RT_PRT_ROA", .03, .08, False),
            ("RT_PRT_GROSS_MARGIN", .15, .25, False), ("RT_PRT_NET_MARGIN", .05, .15, False),
            ("RT_LQD_CR", 1., 1., False), ("RT_LEV_DE", 1.5, 1.5, True),
        ):
            if key in ratios:
                parts.append(_clip((center - ratios[key] if invert else ratios[key] - center) / scale))
        growth_revenue_yoy = finite(canonical.get("growth_revenue_yoy"))
        growth_profit_yoy = finite(canonical.get("growth_profit_yoy"))
        growth_values = [value for value in (growth_revenue_yoy, growth_profit_yoy) if value is not None]
        cfo = finite(canonical.get("cash_flow_operating"))
        cf_quality = finite(canonical.get("cash_flow_quality"))
        financial = is_financial_industry(industry)
        cf_parts = []
        if not financial and cfo is not None:
            cf_parts.append(5 if cfo > 0 else -10)
        if not financial and cf_quality is not None:
            cf_parts.append(5 if cf_quality > 1 else -5 if cf_quality < .5 else 0)
        cf_score = max(-10, min(10, sum(cf_parts))) if cf_parts else None
        return {
            "fundamental": sum(parts) / len(parts) if parts else None,
            "growth": sum(_clip(value / .25) for value in growth_values) / len(growth_values) if growth_values else None,
            "growth_revenue_yoy": growth_revenue_yoy, "growth_profit_yoy": growth_profit_yoy,
            "cash_flow": None if cf_score is None else cf_score / 10,
            "cash_flow_score": cf_score, "cash_flow_operating": cfo,
            "cash_flow_quality": cf_quality, "industry": industry,
            "fundamental_reason": None if parts else "shared_normalization_no_usable_ratios",
            "growth_reason": None if growth_values else "insufficient_quarterly_growth_history",
            "cash_flow_reason": None if cf_score is not None else (
                "sector_cash_flow_excluded" if financial else
                "shared_normalization_no_usable_cash_flow"
            ),
            "ratios": ratios, "quant_ratios_audit": quant_ratios,
            "statements": statements, "statement_signature": statement_signature,
            "fundamental_period": canonical.get("fundamental_period"), **period_metadata,
            "engine": "gen6_fundamental+shared_input_normalization", "version": "2.0.0",
            "normalization_policy_version": normalization_policy_version,
        }
    except Exception as exc:
        reason = getattr(exc, "code", None) or type(exc).__name__
        return {
            "fundamental": None, "growth": None, "cash_flow": None,
            "fundamental_reason": reason, "growth_reason": reason, "cash_flow_reason": reason,
            "ratios": {}, "statements": statements,
            "engine": "gen6_fundamental+shared_input_normalization", "version": "2.0.0",
            "normalization_policy_version": normalization_policy_version,
            "error": {"type": type(exc).__name__, "code": getattr(exc, "code", None), "action": getattr(exc, "action", None)},
        }

def fundamental_factors(
    symbol: str, source: str, industry: str | None = None,
    known_signature: str | None = None,
) -> dict[str,Any]:
    frames=[]; statements={}
    try:
        equity=Fundamental(source).equity(symbol)
        for name in ("balance_sheet","income_statement","cash_flow"):
            frame=getattr(equity,name)(period="quarter",format="long",compat="v5")
            frames.append(frame)
            statements[name]={"status":"success","rows":len(frame),"schema_changes":list(frame.attrs.get("schema_changes",[])),"identity_issue_count":len(frame.attrs.get("identities",[]))}
        statement_periods = {
            name: _latest_statement_period(frame)
            for name, frame in zip(
                ("balance-sheet", "income-statement", "cash-flow"), frames
            )
        }
        period_metadata = {
            "latest_statement_periods": statement_periods,
            "latest_income_period": statement_periods["income-statement"],
            "cash_flow_period": statement_periods["cash-flow"],
        }
        statement_signature=_statement_signature(frames)
        if known_signature and statement_signature==known_signature:
            return {"unchanged":True,"statement_signature":statement_signature,"statements":statements,**period_metadata,"engine":"vnstock_quant.fa","version":"1.1.0"}
        table=fa.ratios(fa.Dataset.from_frames({symbol:frames}),ids=list(RATIO_IDS),period="quarter",format="long")
        ratios={}
        if table is not None and not table.empty:
            table=table.sort_values("period")
            for ratio_id in RATIO_IDS:
                rows=table[table["id"]==ratio_id].copy()
                rows["value"]=pd.to_numeric(rows["value"],errors="coerce")
                rows=rows.dropna(subset=["value"])
                if not rows.empty: ratios[ratio_id]=float(rows.iloc[-1]["value"])
        parts=[]
        for key,center,scale,invert in (("RT_PRT_ROE",.08,.15,False),("RT_PRT_ROA",.03,.08,False),("RT_PRT_GROSS_MARGIN",.15,.25,False),("RT_PRT_NET_MARGIN",.05,.15,False),("RT_LQD_CR",1.,1.,False),("RT_LEV_DE",1.5,1.5,True)):
            if key in ratios: parts.append(_clip((center-ratios[key] if invert else ratios[key]-center)/scale))
        growth_revenue_yoy=_growth(frames,("IS_NET_REVENUE","IS_OPERATING_INCOME"))
        growth_profit_yoy=_growth(frames,("IS_NET_PROFIT_AFTER_TAX_OF_PARENT","IS_NET_PROFIT_AFTER_TAX"))
        growth_values=[value for value in (growth_revenue_yoy,growth_profit_yoy) if value is not None]
        cash=frames[2] if len(frames)>2 else pd.DataFrame(); income=frames[1] if len(frames)>1 else pd.DataFrame()
        def latest_line(frame,codes):
            column="id" if "id" in frame else "line_code" if "line_code" in frame else None
            if not column or "value" not in frame: return None
            rows=frame[frame[column].astype(str).isin(codes)].copy()
            if "period" in rows: rows=rows.sort_values("period")
            values=pd.to_numeric(rows.get("value"),errors="coerce").dropna(); return finite(values.iloc[-1]) if not values.empty else None
        cfo=latest_line(cash,("CF_CASH_FLOW_FROM_OPERATING_ACTIVITIES","CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES","CF_OPERATING")); net_profit=latest_line(income,("IS_NET_PROFIT_AFTER_TAX_OF_PARENT","IS_NET_PROFIT_AFTER_TAX")); cf_quality=finite(cfo/net_profit) if cfo is not None and net_profit not in (None,0) else None
        financial=_is_financial_industry(industry)
        cash_flow_source="FHSC"
        if financial:
            cash_ttm=_quarterly_ttm(cash,("CF_CASH_FLOW_FROM_OPERATING_ACTIVITIES","CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES","CF_OPERATING"))
            profit_ttm=_quarterly_ttm(income,("IS_NET_PROFIT_AFTER_TAX","IS_NET_PROFIT_AFTER_TAX_OF_PARENT"))
            if cash_ttm and profit_ttm and cash_ttm[1]==profit_ttm[1] and profit_ttm[0]!=0:
                cfo=cash_ttm[0]
                cf_quality=finite(cfo/profit_ttm[0])
                cash_flow_source="FHSC_QUARTERLY_TTM"
        cf_parts=[]
        cash_flow_eligible=bool(industry) and (not financial or cash_flow_source=="FHSC_QUARTERLY_TTM")
        if cash_flow_eligible and cfo is not None: cf_parts.append(5 if cfo>0 else -10)
        if cash_flow_eligible and cf_quality is not None: cf_parts.append(5 if cf_quality>1 else -5 if cf_quality<.5 else 0)
        cf_score=max(-10,min(10,sum(cf_parts))) if cf_parts else None
        return {"fundamental":sum(parts)/len(parts) if parts else None,"growth":sum(_clip(v/.25) for v in growth_values)/len(growth_values) if growth_values else None,"growth_revenue_yoy":growth_revenue_yoy,"growth_profit_yoy":growth_profit_yoy,"cash_flow":None if cf_score is None else cf_score/10,"cash_flow_score":cf_score,"cash_flow_operating":cfo,"cash_flow_quality":cf_quality,"cash_flow_source":cash_flow_source,"cash_flow_formula_version":CASH_FLOW_FORMULA_VERSION,"industry":industry,"fundamental_reason":None if parts else "vnstock_quant_no_usable_ratios","growth_reason":None if growth_values else "insufficient_quarterly_growth_history","cash_flow_reason":None if cf_score is not None else "sector_cash_flow_ttm_unavailable" if financial else "industry_unavailable" if not industry else "vnstock_quant_no_usable_cash_flow","ratios":ratios,"statements":statements,"statement_signature":statement_signature,**period_metadata,"engine":"vnstock_quant.fa","version":"1.2.0"}
    except Exception as exc:
        reason=getattr(exc,"code",None) or type(exc).__name__
        return {"fundamental":None,"growth":None,"cash_flow":None,"fundamental_reason":reason,"growth_reason":reason,"cash_flow_reason":reason,"ratios":{},"statements":statements,"engine":"vnstock_quant.fa","version":"1.1.0","error":{"type":type(exc).__name__,"code":getattr(exc,"code",None),"action":getattr(exc,"action",None)}}
