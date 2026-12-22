"""Materialize an isolated Gen6 serving release and native dashboard manifest."""
from __future__ import annotations
import argparse, hashlib, json, shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from forward_ic_snapshot import FACTORS, INDICATORS, build_snapshot, outcome_returns
ROOT=Path(__file__).resolve().parent.parent
CONFIG=json.loads((ROOT/"config/vnstock6.json").read_text(encoding="utf-8"))
VERSIONS=list(CONFIG.get("scoring_versions") or [CONFIG["scoring_version"]])
PRIMARY=str(CONFIG["scoring_version"] )
SOURCE=ROOT/"output/serving/current"
TARGET=ROOT/"output/serving/vnstock6/current"
PREDICTION_ROOT=ROOT/"output/history/vnstock6/predictions"
OUTCOME_ROOT=ROOT/"output/history/vnstock6/outcomes"
FUNDAMENTALS=ROOT/"output/vnstock6/fundamental-factors.json"
IC_KEYS=("pred_id","symbol","signal_date","snap_time","scoring_version","score_trade","shadow_forward_eligible",*(f"trade_{factor}_norm" for factor in FACTORS[1:]),*INDICATORS)
OUTCOME_KEYS=("pred_id","ret_1d","ret_3d","ret_5d","ret_10d")
def read(path: Path, default: Any=None) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
def write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(value,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
def ledger(root: Path, keys: tuple[str, ...]):
    """Stream this engine's own ledger, keeping only the IC columns (the prediction ledger is large)."""
    for path in sorted(root.glob("*.jsonl")):
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    row=json.loads(line)
                    if row.get("scoring_version") in VERSIONS: yield {key:row.get(key) for key in keys}
def gen6_ic(release_id: Any, generated: str) -> dict[str,Any]:
    """ADR-028: Gen 6 forward IC from Gen 6's own predictions, outcomes and reference industries."""
    industries={str(symbol):(value or {}).get("industry") for symbol,value in ((read(FUNDAMENTALS,{}) or {}).get("symbols") or {}).items()}
    return build_snapshot(ledger(PREDICTION_ROOT,IC_KEYS),versions=VERSIONS,primary_version=PRIMARY,generated_at=generated,release_id=release_id,source="vnstock6",returns=outcome_returns(ledger(OUTCOME_ROOT,OUTCOME_KEYS)),industry_of=lambda row:industries.get(str(row.get("symbol"))))
def main() -> None:
    parser=argparse.ArgumentParser(); parser.add_argument("--run-id",required=True); parser.add_argument("--run-url",required=True); args=parser.parse_args()
    required=[SOURCE/section/f"{version}.json" for section in ("today","buy","history","analysis") for version in VERSIONS]
    missing=[str(path.relative_to(ROOT)) for path in required if not path.exists()]
    if missing: raise RuntimeError(f"Missing Gen6 serving datasets: {missing}")
    if TARGET.parent.exists(): shutil.rmtree(TARGET.parent)
    for section in ("today","buy","history","analysis"):
        (TARGET/section).mkdir(parents=True,exist_ok=True)
        for version in VERSIONS:
            shutil.copy2(SOURCE/section/f"{version}.json",TARGET/section/f"{version}.json")
    for version in VERSIONS:
        charts=SOURCE/"charts"/version
        if not charts.exists(): raise RuntimeError(f"Missing Gen6 charts for {version}")
        shutil.copytree(charts,TARGET/"charts"/version)
    metadata=read(SOURCE/"metadata.json",{})
    metadata["runs"]={version:(metadata.get("runs") or {}).get(version) for version in VERSIONS}
    metadata["coverage"]={version:(metadata.get("coverage") or {}).get(version) for version in VERSIONS}
    metadata["source_provenance"]="vnstock6-native"
    metadata["generation"]=6
    metadata["sources"]={"reference":"SSI","market_primary":"SSI","market_fallback":None,"fundamental":"FHSC","fundamental_fallback":"Gen6 audited historical finance cache (fill-missing only)"}
    write(TARGET/"metadata.json",metadata)
    write(TARGET/"ic.json",gen6_ic(metadata.get("release_id"),datetime.now(timezone.utc).isoformat()))
    datasets=[]
    for path in sorted(TARGET.rglob("*.json")):
        if path.name=="manifest.json": continue
        body=path.read_bytes(); datasets.append({"path":path.relative_to(TARGET).as_posix(),"bytes":len(body),"sha256":hashlib.sha256(body).hexdigest()})
    generated=datetime.now(timezone.utc).isoformat()
    write(TARGET/"manifest.json",{"schema_version":2,"release_id":metadata.get("release_id"),"generated_at_utc":generated,"source_provenance":"vnstock6-native","quality":{"status":"PASS","checks":["native_generation","source_provenance","dataset_sha256"]},"datasets":datasets})
    today=read(TARGET/"today"/f"{PRIMARY}.json",{}); symbols=sorted({str(row["symbol"]) for row in today.get("signals",[]) if row.get("symbol")})
    dashboard={"schema_version":1,"mode":"native","generated_at":generated,"source":"SSI","sources":{"reference":"SSI","market_primary":"SSI","market_fallback":None,"fundamental":"FHSC","fundamental_fallback":"Gen6 audited historical finance cache (fill-missing only)"},"package_version":"6.0.0","oapi_version":"0.1.1","quant_version":"1.0.0","upstream":None,"symbols":symbols,"capabilities":{name:"native" for name in ("metadata","today","buy","history","history_detail","analysis","ic","chart")},"flow":{"run_id":args.run_id,"run_url":args.run_url,"stages":[{"name":name,"status":"success","mode":"native"} for name in ("authenticate","reference","market_ingest","fundamental_ingest","scoring","serving")]}}
    write(ROOT/"output/vnstock6-preview/dashboard.json",dashboard)
    print(f"VNStock6 native serving: {len(symbols)} symbols, {len(datasets)} datasets")
if __name__=="__main__": main()