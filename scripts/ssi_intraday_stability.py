"""How far an intraday SSI recommendation is from the session's official one (ADR-044).

The predictions ledger keeps one row per symbol and session: each later run of the
same session replaces the earlier one, so an intraday recommendation is lost once
the daily run lands. This module keeps a compact append-only snapshot of every
published run (``output/history/ssi-independent/intraday/<date>.jsonl``) and
compares each intraday run with the official end-of-day row of the same session.

It measures, per scoring profile and per intraday slot (hour of the run):

* ``same_decision_rate``: the intraday decision equals the official one;
* ``buy_kept_rate``: of the intraday BUY/STRONG BUY, the share still BUY/STRONG BUY
  at the official close;
* ``final_buy_seen_rate``: of the official BUY/STRONG BUY, the share already shown
  as BUY/STRONG BUY at that slot;
* ``phase_same_rate``: ``of_phasefix`` points equal the official ones;

for production and, where the row carries it, the ADR-044 volume-curve shadow. A
trial may change its definitions under the same name (ADR-059), so its runs count
only against an official row of the same definitions.
Read-only: nothing here feeds a score or a decision. Standard library only.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

BUY = frozenset({"BUY", "STRONG BUY"})
FINAL_SNAP = "15:00"
RECENT_DAYS = 20
MIN_DAYS_TO_SHOW = 5
COLUMNS = ("symbol", "decision", "score", "phase", "decision_shadow", "score_shadow", "phase_shadow")


def snapshot_lines(rows: Iterable[dict[str, Any]], *, source: str = "live") -> list[dict[str, Any]]:
    """One compact line per (raw release, profile): run header plus one array per symbol."""
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        release = row.get("raw_release_id")
        if not release:
            continue
        key = (str(release), str(row.get("scoring_version")))
        line = grouped.setdefault(key, {
            "raw_release_id": release, "signal_date": row.get("signal_date"), "snap_time": row.get("snap_time"),
            "cadence": row.get("collection_cadence"), "version": row.get("scoring_version"), "source": source,
            "definitions": row.get("signal_definition_version"),
            "columns": list(COLUMNS), "rows": [],
        })
        line["rows"].append([
            row.get("symbol"), row.get("decision"), row.get("score_trade"), (row.get("signals") or {}).get("of_phasefix"),
            row.get("decision_curve_shadow"), row.get("score_trade_curve_shadow"), row.get("of_phasefix_curve_shadow"),
        ])
    for line in grouped.values():
        line["rows"].sort(key=lambda values: str(values[0]))
    return [grouped[key] for key in sorted(grouped)]


def recorded_releases(path: Path) -> set[tuple[str, str]]:
    if not path.exists():
        return set()
    known = set()
    for text in path.read_text(encoding="utf-8").splitlines():
        if text.strip():
            line = json.loads(text)
            known.add((str(line.get("raw_release_id")), str(line.get("version"))))
    return known


def append_snapshot(directory: Path, rows: Iterable[dict[str, Any]], *, source: str = "live") -> int:
    """Append once per (raw release, profile); never rewrite earlier lines. Returns rows written."""
    written = 0
    by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in snapshot_lines(rows, source=source):
        by_date[str(line["signal_date"])].append(line)
    for day, lines in sorted(by_date.items()):
        path = directory / f"{day}.jsonl"
        known = recorded_releases(path)
        fresh = [line for line in lines if (str(line["raw_release_id"]), str(line["version"])) not in known]
        if not fresh:
            continue
        directory.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            for line in fresh:
                handle.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n")
                written += len(line["rows"])
    return written


def read_snapshots(directory: Path) -> list[dict[str, Any]]:
    """Expand the compact lines back to one record per (run, profile, symbol)."""
    records: list[dict[str, Any]] = []
    if not directory.exists():
        return records
    for path in sorted(directory.glob("*.jsonl")):
        for text in path.read_text(encoding="utf-8").splitlines():
            if not text.strip():
                continue
            line = json.loads(text)
            header = {key: line.get(key) for key in ("raw_release_id", "signal_date", "snap_time", "cadence", "version", "source", "definitions")}
            columns = line.get("columns") or list(COLUMNS)
            for values in line.get("rows") or []:
                records.append({**header, **dict(zip(columns, values))})
    return records


def _slot(snap: Any) -> str | None:
    text = str(snap or "")
    return text[:2] if len(text) >= 5 and text < FINAL_SNAP else None


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _rates(counter: Counter, days: set[str]) -> dict[str, Any]:
    return {
        "days": len(days), "pairs": counter["pairs"],
        "same_decision_rate": _rate(counter["same"], counter["pairs"]),
        "intraday_buy": counter["buy"], "buy_kept_rate": _rate(counter["buy_kept"], counter["buy"]),
        "final_buy": counter["final_buy"], "final_buy_seen_rate": _rate(counter["final_buy_seen"], counter["final_buy"]),
        "phase_same_rate": _rate(counter["phase_same"], counter["phase_pairs"]),
        "shadow": {
            "pairs": counter["s_pairs"],
            "same_decision_rate": _rate(counter["s_same"], counter["s_pairs"]),
            "production_same_decision_rate": _rate(counter["s_prod_same"], counter["s_pairs"]),
            "intraday_buy": counter["s_buy"], "buy_kept_rate": _rate(counter["s_buy_kept"], counter["s_buy"]),
            "production_buy_kept_rate": _rate(counter["s_prod_buy_kept"], counter["s_prod_buy"]),
            "phase_same_rate": _rate(counter["s_phase_same"], counter["s_phase_pairs"]),
            "production_phase_same_rate": _rate(counter["s_prod_phase_same"], counter["s_phase_pairs"]),
        } if counter["s_pairs"] else None,
    }


def current_run(rows: Iterable[dict[str, Any]], primary_version: str) -> dict[str, Any] | None:
    """The run this build published, as the dashboard should label it."""
    primary = [row for row in rows if row.get("scoring_version") == primary_version]
    if not primary:
        return None
    first = primary[0]
    snap, cadence = first.get("snap_time"), first.get("collection_cadence")
    provisional = cadence == "intraday" and _slot(snap) is not None
    return {
        "raw_release_id": first.get("raw_release_id"), "signal_date": first.get("signal_date"),
        "snap_time": snap, "cadence": cadence, "provisional": provisional,
        "slot": _slot(snap) if provisional else None,
    }


def stability_summary(
    directory: Path, scored: Iterable[dict[str, Any]], *, versions: Iterable[str], primary_version: str,
    shadow: dict[str, Any] | None, generated_at: str, recent_days: int = RECENT_DAYS,
    current_rows: Iterable[dict[str, Any]] = (), trials: Iterable[str] = (),
) -> dict[str, Any]:
    trials = set(trials)
    finals = {
        (str(row.get("signal_date")), str(row.get("scoring_version")), str(row.get("symbol"))): row
        for row in scored if row.get("snap_time") == FINAL_SNAP
    }
    pairs = []
    for record in read_snapshots(directory):
        if record.get("cadence") != "intraday" or _slot(record.get("snap_time")) is None:
            continue
        final = finals.get((str(record.get("signal_date")), str(record.get("version")), str(record.get("symbol"))))
        if final is None:
            continue
        if record["version"] in trials and record["definitions"] != final.get("signal_definition_version"):
            continue
        pairs.append((record, final))
    window = sorted({str(record["signal_date"]) for record, _ in pairs})[-recent_days:]
    in_window = set(window)
    counters: dict[tuple[str, str], Counter] = defaultdict(Counter)
    day_sets: dict[tuple[str, str], set[str]] = defaultdict(set)
    sources: Counter = Counter()
    for record, final in pairs:
        day = str(record["signal_date"])
        if day not in in_window:
            continue
        sources[str(record.get("source") or "live")] += 1
        final_decision = final.get("decision")
        final_phase = (final.get("signals") or {}).get("of_phasefix")
        for slot in (_slot(record["snap_time"]), "all"):
            key = (str(record["version"]), str(slot))
            counter = counters[key]
            day_sets[key].add(day)
            intraday_buy = record.get("decision") in BUY
            final_buy = final_decision in BUY
            counter["pairs"] += 1
            counter["same"] += record.get("decision") == final_decision
            counter["buy"] += intraday_buy
            counter["buy_kept"] += intraday_buy and final_buy
            counter["final_buy"] += final_buy
            counter["final_buy_seen"] += final_buy and intraday_buy
            if record.get("phase") is not None and final_phase is not None:
                counter["phase_pairs"] += 1
                counter["phase_same"] += record["phase"] == final_phase
            if record.get("decision_shadow") is not None:
                shadow_buy = record["decision_shadow"] in BUY
                counter["s_pairs"] += 1
                counter["s_same"] += record["decision_shadow"] == final_decision
                counter["s_prod_same"] += record.get("decision") == final_decision
                counter["s_buy"] += shadow_buy
                counter["s_buy_kept"] += shadow_buy and final_buy
                counter["s_prod_buy"] += intraday_buy
                counter["s_prod_buy_kept"] += intraday_buy and final_buy
                if record.get("phase_shadow") is not None and final_phase is not None:
                    counter["s_phase_pairs"] += 1
                    counter["s_phase_same"] += record["phase_shadow"] == final_phase
                    counter["s_prod_phase_same"] += record.get("phase") == final_phase
    payload_versions: dict[str, Any] = {}
    for version in versions:
        slots = {
            slot: _rates(counters[(version, slot)], day_sets[(version, slot)])
            for slot in sorted({slot for (name, slot) in counters if name == version and slot != "all"})
        }
        payload_versions[version] = {
            "slots": slots,
            "all": _rates(counters[(version, "all")], day_sets[(version, "all")]),
        }
    return {
        "schema_version": 1, "adr": "ADR-044", "generated_at": generated_at,
        "primary_version": primary_version,
        "definition": (
            "each published intraday run of a session vs the official end-of-day (15:00) row of that session; "
            "slot = hour of the run (ICT)"
        ),
        "window": {"recent_days": recent_days, "days": len(window),
                   "from": window[0] if window else None, "to": window[-1] if window else None},
        "min_days_to_show": MIN_DAYS_TO_SHOW,
        "current": current_run(current_rows, primary_version),
        "pair_sources": dict(sorted(sources.items())),
        "curve_shadow": None if shadow is None else {
            "curve_version": shadow.get("curve_version"), "fit_to": shadow.get("fit_to"),
            "production_effect": False,
        },
        "versions": payload_versions,
        "production_effect": False,
    }
