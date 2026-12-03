from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


RELEASE_RE = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")
GEN6_RELEASE_RE = re.compile(r"^[0-9]{8}T[0-9]{6}Z$")
ENGINES = ("gen6", "ssi")
ENGINE_STATES = ("success", "failure")
PARITY_STATES = ("success", "failure", "skipped")


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, dict) else {}


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _timestamp(value: str | None) -> str:
    if not value:
        return datetime.now(timezone.utc).isoformat()
    datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value


def _run_url(value: str) -> str:
    if value and not value.startswith("https://github.com/"):
        raise ValueError("run_url must be a GitHub URL")
    return value


def write_engine_status(
    root: Path,
    *,
    engine: str,
    status: str,
    raw_release_id: str,
    cadence: str,
    requested_engine: str,
    run_id: str,
    run_url: str,
    updated_at: str | None = None,
    failed_step: str | None = None,
    error_summary: str | None = None,
) -> dict[str, Any]:
    if engine not in ENGINES:
        raise ValueError(f"unsupported engine: {engine}")
    if status not in ENGINE_STATES:
        raise ValueError(f"unsupported status: {status}")
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError("invalid raw_release_id")
    if cadence not in {"intraday", "daily", "weekly"}:
        raise ValueError("invalid cadence")
    if requested_engine not in {"both", "gen6", "ssi"}:
        raise ValueError("invalid requested_engine")

    path = root / "output" / "calculation-status" / f"{engine}.json"
    previous = _read_json(path)
    current_time = _timestamp(updated_at)
    if status == "success":
        last_success_at = current_time
        last_success_raw_release_id = raw_release_id
    else:
        last_success_at = previous.get("last_success_at")
        last_success_raw_release_id = previous.get("last_success_raw_release_id")

    value = {
        "schema_version": 1,
        "engine": engine,
        "status": status,
        "raw_release_id": raw_release_id,
        "cadence": cadence,
        "requested_engine": requested_engine,
        "run_id": str(run_id),
        "run_url": _run_url(run_url),
        "updated_at": current_time,
        "last_success_at": last_success_at,
        "last_success_raw_release_id": last_success_raw_release_id,
        "failed_step": failed_step if status == "failure" else None,
        "error_summary": ((error_summary or "")[:500] or None) if status == "failure" else None,
    }
    _write_json(path, value)
    return value


def write_pair_status(
    root: Path,
    *,
    raw_release_id: str,
    gen6_status: str,
    ssi_status: str,
    parity_status: str,
    run_id: str,
    run_url: str,
    updated_at: str | None = None,
) -> dict[str, Any]:
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError("invalid raw_release_id")
    if gen6_status not in ENGINE_STATES or ssi_status not in ENGINE_STATES:
        raise ValueError("invalid engine status")
    if parity_status not in PARITY_STATES:
        raise ValueError("invalid parity status")

    if gen6_status == ssi_status == "success" and parity_status == "success":
        status = "PASS"
    elif gen6_status == ssi_status == "success" and parity_status == "failure":
        status = "FAIL"
    else:
        status = "INCOMPLETE"
    value = {
        "schema_version": 1,
        "status": status,
        "raw_release_id": raw_release_id,
        "gen6_status": gen6_status,
        "ssi_status": ssi_status,
        "parity_status": parity_status,
        "run_id": str(run_id),
        "run_url": _run_url(run_url),
        "updated_at": _timestamp(updated_at),
    }
    _write_json(root / "output" / "calculation-status" / "pair.json", value)
    return value


def write_standalone_engine_status(
    root: Path,
    *,
    engine: str,
    status: str,
    input_release_id: str,
    cadence: str,
    signal_date: str,
    run_id: str,
    run_url: str,
    updated_at: str | None = None,
) -> dict[str, Any]:
    """Record one independently published engine without assuming shared raw."""
    if engine not in ENGINES or status not in ENGINE_STATES:
        raise ValueError("invalid standalone engine status")
    is_canonical_raw = bool(RELEASE_RE.fullmatch(input_release_id))
    is_native_gen6 = engine == "gen6" and bool(GEN6_RELEASE_RE.fullmatch(input_release_id))
    if not (is_canonical_raw or is_native_gen6):
        raise ValueError("invalid standalone input_release_id")
    if cadence not in {"intraday", "daily", "weekly"}:
        raise ValueError("invalid cadence")
    datetime.strptime(signal_date, "%Y-%m-%d")
    path = root / "output" / "calculation-status" / f"{engine}.json"
    previous = _read_json(path)
    current_time = _timestamp(updated_at)
    value = {
        "schema_version": 2,
        "mode": "independent",
        "engine": engine,
        "status": status,
        "input_release_id": input_release_id,
        "raw_release_id": input_release_id if is_canonical_raw else None,
        "cadence": cadence,
        "signal_date": signal_date,
        "run_id": str(run_id),
        "run_url": _run_url(run_url),
        "updated_at": current_time,
        "last_success_at": current_time if status == "success" else previous.get("last_success_at"),
        "last_success_input_release_id": (
            input_release_id if status == "success" else previous.get("last_success_input_release_id")
        ),
    }
    _write_json(path, value)
    return value


def write_independent_pair_status(
    root: Path,
    *,
    run_id: str,
    run_url: str,
    updated_at: str | None = None,
) -> dict[str, Any]:
    """Summarize published serving health; score parity remains non-blocking."""
    gen6_status = _read_json(root / "output" / "calculation-status" / "gen6.json")
    ssi_status = _read_json(root / "output" / "calculation-status" / "ssi.json")
    gen6_meta = _read_json(root / "output" / "serving" / "vnstock6" / "current" / "metadata.json")
    ssi_meta = _read_json(root / "output" / "serving" / "ssi" / "current" / "metadata.json")
    drift = _read_json(root / "comparison" / "gen6-ssi-drift.json")
    gen6_dates = [
        str(value.get("max") or "") for value in (gen6_meta.get("coverage") or {}).values()
        if isinstance(value, dict) and value.get("max")
    ]
    gen6_signal_date = max(gen6_dates) if gen6_dates else None
    ssi_signal_date = str(ssi_meta.get("signal_date") or "") or None
    gen6_available = bool(gen6_meta.get("release_id") and gen6_signal_date)
    ssi_available = bool(ssi_meta.get("primary_version") and ssi_signal_date)
    value = {
        "schema_version": 2,
        "mode": "independent",
        "status": "PASS" if gen6_available and ssi_available else "DEGRADED",
        "blocking": False,
        "engines": {
            "gen6": {
                "published": gen6_available,
                "signal_date": gen6_signal_date,
                "input_release_id": gen6_meta.get("release_id"),
                "last_run_status": gen6_status.get("status"),
            },
            "ssi": {
                "published": ssi_available,
                "signal_date": ssi_signal_date,
                "input_release_id": (ssi_meta.get("source_provenance") or {}).get("raw_release_id"),
                "last_run_status": ssi_status.get("status"),
            },
        },
        "comparison_status": drift.get("status") or "UNAVAILABLE",
        "comparison_blocking": False,
        "run_id": str(run_id),
        "run_url": _run_url(run_url),
        "updated_at": _timestamp(updated_at),
    }
    _write_json(root / "output" / "calculation-status" / "pair.json", value)
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Write safe calculation health metadata")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    subparsers = parser.add_subparsers(dest="command", required=True)

    engine_parser = subparsers.add_parser("engine")
    engine_parser.add_argument("--engine", choices=ENGINES, required=True)
    engine_parser.add_argument("--status", choices=ENGINE_STATES, required=True)
    engine_parser.add_argument("--raw-release-id", required=True)
    engine_parser.add_argument("--cadence", choices=("intraday", "daily", "weekly"), required=True)
    engine_parser.add_argument("--requested-engine", choices=("both", "gen6", "ssi"), required=True)
    engine_parser.add_argument("--run-id", required=True)
    engine_parser.add_argument("--run-url", required=True)
    engine_parser.add_argument("--updated-at")
    engine_parser.add_argument("--failed-step")
    engine_parser.add_argument("--error-summary")

    pair_parser = subparsers.add_parser("pair")
    pair_parser.add_argument("--raw-release-id", required=True)
    pair_parser.add_argument("--gen6-status", choices=ENGINE_STATES, required=True)
    pair_parser.add_argument("--ssi-status", choices=ENGINE_STATES, required=True)
    pair_parser.add_argument("--parity-status", choices=PARITY_STATES, required=True)
    pair_parser.add_argument("--run-id", required=True)
    pair_parser.add_argument("--run-url", required=True)
    pair_parser.add_argument("--updated-at")

    standalone_parser = subparsers.add_parser("standalone")
    standalone_parser.add_argument("--engine", choices=ENGINES, required=True)
    standalone_parser.add_argument("--status", choices=ENGINE_STATES, required=True)
    standalone_parser.add_argument("--input-release-id", required=True)
    standalone_parser.add_argument("--cadence", choices=("intraday", "daily", "weekly"), required=True)
    standalone_parser.add_argument("--signal-date", required=True)
    standalone_parser.add_argument("--run-id", required=True)
    standalone_parser.add_argument("--run-url", required=True)
    standalone_parser.add_argument("--updated-at")

    independent_pair_parser = subparsers.add_parser("independent-pair")
    independent_pair_parser.add_argument("--run-id", required=True)
    independent_pair_parser.add_argument("--run-url", required=True)
    independent_pair_parser.add_argument("--updated-at")

    args = parser.parse_args()
    if args.command == "engine":
        value = write_engine_status(
            args.root,
            engine=args.engine,
            status=args.status,
            raw_release_id=args.raw_release_id,
            cadence=args.cadence,
            requested_engine=args.requested_engine,
            run_id=args.run_id,
            run_url=args.run_url,
            updated_at=args.updated_at,
            failed_step=args.failed_step,
            error_summary=args.error_summary,
        )
    elif args.command == "pair":
        value = write_pair_status(
            args.root,
            raw_release_id=args.raw_release_id,
            gen6_status=args.gen6_status,
            ssi_status=args.ssi_status,
            parity_status=args.parity_status,
            run_id=args.run_id,
            run_url=args.run_url,
            updated_at=args.updated_at,
        )
    elif args.command == "standalone":
        value = write_standalone_engine_status(
            args.root,
            engine=args.engine,
            status=args.status,
            input_release_id=args.input_release_id,
            cadence=args.cadence,
            signal_date=args.signal_date,
            run_id=args.run_id,
            run_url=args.run_url,
            updated_at=args.updated_at,
        )
    else:
        value = write_independent_pair_status(
            args.root,
            run_id=args.run_id,
            run_url=args.run_url,
            updated_at=args.updated_at,
        )
    print(json.dumps(value, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
