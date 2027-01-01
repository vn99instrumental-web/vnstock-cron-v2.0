"""Is the data behind the SSI scores complete? Checked after every SSI run (ADR-068).

Read only: it writes nothing to the repository, holds no run back and touches no score. What
is missing goes into one GitHub issue, which calls the owner once per new gap and closes
itself when nothing is missing any more.

The questions follow the data:

* run: did the last scheduled run bring new data? A run that n8n or GitHub never started
  fails nowhere, so no other alarm sees it (29/12/2026, 13:25);
* source: does every source hold every symbol in every recent session?
* ledger: has every profile one scored row per symbol, its signals and its due results?
* screens: do the screens show the newest ledger?
* tickers: did the run write the files an assistant reads, one per symbol (ADR-082)?

The run times come from the repository's copy of the n8n schedule and the profiles from the
scoring config; neither is written down a second time. ``config/ssi_data_check.json`` has the
thresholds and one rule per source:

* ``ready_after_hours``: a session's numbers are out this long after its midnight;
* ``counted``: fields of the same rows that the provider fills in later and sends as 0 until
  then. Some sessions it never fills in; the scores pass over those (ADR-079), so they stay a
  note until there are ``symbol_absent_sessions`` of them;
* ``newest_only``: the provider gives its newest session, no history;
* ``today_only``: it gives nothing at all on a day without a session;
* ``max_delay_minutes``: a live source may be this old, counted in trading minutes;
* ``quarterly``: statements, compared by the quarter most symbols have reached.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time as clock
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from scripts.pipeline_failure_alert import (
    FAILURE_CONCLUSIONS, LABEL, Request, ensure_label, find_open_issue, http_request,
)
from scripts.serving_branch import ENGINES
from scripts.ssi_raw_store import ENDPOINTS, ICT, RELEASE_RE, read_dataset, row_date, row_timestamp
from scripts.ssi_serving_freshness import assess

ROOT = Path(__file__).resolve().parents[1]
RULES = "config/ssi_data_check.json"
PROFILES = "config/ssi_independent.json"
SCHEDULE = "n8n/shared-raw-ssi-fhsc-schedule.json"
POINTER = "output/ssi/raw/current.json"
RELEASES = "output/ssi/raw/releases"
LEDGER = "output/history/ssi-independent/predictions"
SSI_RUN, DISPATCHER = "ssi_e2e_production.yml", "unified_raw_gen6_ssi.yml"
RELEASE_FIELD = "Existing SSI-owned raw release"  # how the form of a manual run calls it

TITLE = "[Dữ liệu SSI] Đang thiếu số"
# Hidden in the issue: the gaps the owner has already been told about, as {key: what}.
REPORTED = re.compile(r"<!-- ssi-data-check (\{.*\}) -->")
RESULT = re.compile(r"ret_(\d+)d")
REFUSED = re.compile(r"PROVIDER_HTTP_40[13]\b")  # the key of the provider: asking again does not help
MARKET_HOURS = ((time(9, 15), time(11, 30)), (time(13, 0), time(14, 45)))
EARLY = timedelta(minutes=2)  # clocks of n8n and GitHub may differ
SETUP = timedelta(minutes=10)  # at most this long between asking for a run and its collection

Runs = list[tuple[str, time, frozenset[int]]]
GitHub = tuple[Request, str]  # how to ask, and which repository


@dataclass(frozen=True)
class Gap:
    kind: str  # run, access, source, ledger, screens or tickers: decides the advice
    key: str  # stays the same from one check to the next
    what: str
    detail: str


@dataclass
class Findings:
    gaps: list[Gap] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    table: list[tuple[str, ...]] = field(default_factory=list)
    beyond: set[str] = field(default_factory=set)  # keys of the holes older than the sessions checked
    unsettled: bool = False  # an SSI run is going on: its own check will tell

    def gap(self, kind: str, key: str, what: str, detail: str, recent: bool = True) -> None:
        if recent:
            self.gaps.append(Gap(kind, f"{kind}:{key}", what, detail))
        else:
            self.beyond.add(f"{kind}:{key}")


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _moment(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(ICT)


def _collected(release: str) -> datetime:
    """A release is named after the start of its collection."""
    return datetime.strptime(release[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(ICT)


def _count(symbols: Iterable[str], total: int) -> str:
    names = sorted(symbols)
    return f"{len(names)}/{total} mã" + (f" ({', '.join(names)})" if len(names) <= 8 else "")


def _code(text: Any) -> str:
    """Text from outside, shown as code: it can neither call a person nor break the page."""
    return "`" + re.sub(r"[`|\s]+", " ", str(text)).strip()[:120] + "`"


# --- run: did the last scheduled run bring new data? ---------------------------------------

def _weekdays(text: str) -> frozenset[int]:
    days: set[int] = set()
    for part in ("0-6" if text == "*" else text).split(","):
        first, _, last = part.partition("-")
        days.update(day % 7 for day in range(int(first), int(last or first) + 1))
    return frozenset(days)


def scheduled_runs(schedule: dict[str, Any]) -> Runs:
    """Cadence, ICT time and weekdays (Sunday is 0) of every data run that n8n starts."""
    nodes = {node["name"]: node["parameters"] for node in schedule["nodes"]}
    runs = []
    for trigger, links in schedule["connections"].items():
        for target in links["main"][0]:
            cadence = json.loads(nodes[target["node"]]["body"])["inputs"].get("cadence")
            for item in nodes[trigger]["rule"]["interval"] if cadence else ():
                minute, hour, _, _, weekdays = item["expression"].split()
                runs.append((cadence, time(int(hour), int(minute)), _weekdays(weekdays)))
    return runs


def last_due(runs: Runs, late: dict[str, int], now: datetime) -> tuple[datetime, str]:
    """The newest scheduled run whose data should be here by now."""
    for back in range(8):
        day = now.date() - timedelta(days=back)
        due = [(start, cadence) for cadence, at, weekdays in runs
               if day.isoweekday() % 7 in weekdays
               and (start := datetime.combine(day, at, ICT)) + timedelta(minutes=late[cadence]) <= now]
        if due:
            return max(due)
    raise ValueError("SSI_DATA_CHECK_NO_SCHEDULE")


def run_since(github: GitHub, start: datetime) -> tuple[str, datetime | None]:
    """What became of the SSI run asked for after ``start``: queued or running and since when,
    failed, done or absent."""
    request, repo = github
    for workflow in (SSI_RUN, DISPATCHER):  # the dispatcher counts only while it has not started the SSI run
        answer = request("GET", f"/repos/{repo}/actions/workflows/{workflow}/runs?branch=main&per_page=30", None)
        runs = [run for run in answer["workflow_runs"] if _moment(run["created_at"]) >= start]
        for run in runs:
            if run["status"] != "completed":
                return "running" if run["status"] == "in_progress" else "queued", _moment(run["created_at"])
        if runs:
            return "failed" if any(run["conclusion"] in FAILURE_CONCLUSIONS for run in runs) else "done", None
    return "absent", None


def _going_on(state: str, since: datetime | None, late: int, now: datetime) -> bool:
    """Not finished, but not for so long that it needs somebody: twice the usual time, or once if it never began."""
    return since is not None and now - since < timedelta(minutes=late * (1 if state == "queued" else 2))


def check_run(root: Path, rules: dict[str, Any], newest: str, now: datetime, github: GitHub, found: Findings) -> None:
    start, cadence = last_due(scheduled_runs(_json(root / SCHEDULE)), rules["late_minutes"], now)
    if _collected(newest) >= start - EARLY:
        return
    state, since = run_since(github, start - EARLY)
    name = f"Lượt {start:%H:%M} ngày {start:%d/%m}"
    if _going_on(state, since, rules["late_minutes"][cadence], now):
        found.unsettled = True
        found.notes.append(f"{name} đang chạy, chậm hơn thường lệ.")
    elif state == "failed":
        found.notes.append(f"{name} chạy lỗi. Lỗi này có báo động riêng.")
    else:
        why = {"queued": "GitHub nhận lệnh lúc {} nhưng chưa bắt đầu chạy", "running": "đã bắt đầu lúc {} mà chưa xong",
               "done": "lượt chạy đã kết thúc mà không mang về số mới", "absent": "GitHub không nhận được lệnh chạy nào"}[state]
        found.gap("run", f"{start:%Y-%m-%dT%H:%M}", f"{name} chưa có số",
                  f"{why.format(f'{since:%H:%M}' if since else '')}. Số đang dùng thu lúc {_collected(newest):%H:%M %d/%m}")


# --- source: every symbol, every session --------------------------------------------------

def sources_in_use(files: Iterable[str], newest: str) -> dict[str, str]:
    """Per source, the newest release holding it: what a calculation on ``newest`` reads.

    ``files`` are paths below the releases folder. In-session runs collect no statements,
    proprietary flow or insider deals: those come from the last end-of-day run.
    """
    sources = {path: source for source, (_, path) in ENDPOINTS.items()}
    used: dict[str, str] = {}
    for file in files:
        release, _, path = file.partition("/")
        source = sources.get(path)
        if source and RELEASE_RE.fullmatch(release) and used.get(source, "") < release <= newest:
            used[source] = release
    return used


def published_by(sessions: list[date], rule: dict[str, Any], moment: datetime) -> list[date]:
    """The sessions whose numbers the provider had published by ``moment``."""
    return [session for session in sessions
            if datetime.combine(session, time(), ICT) + timedelta(hours=rule["ready_after_hours"]) <= moment]


def market_minutes(start: datetime, end: datetime) -> float:
    """Minutes the market was open between two moments of one day."""
    total = 0.0
    for opening, closing in MARKET_HOURS:
        since = max(start, datetime.combine(start.date(), opening, ICT))
        until = min(end, datetime.combine(start.date(), closing, ICT))
        total += max(0.0, (until - since).total_seconds() / 60)
    return total


def _newest_moment(answers: list[dict[str, Any]]) -> datetime | None:
    """The newest time in a live source: a price bar, a book's update or a tape's last look."""
    return max((moment for answer in answers for row in answer["rows"] for key in ("time", "updated_at", "observed_at")
                if (moment := row_timestamp({"time": row.get(key)}))), default=None)


def _symbols_by_day(answers: list[dict[str, Any]]) -> dict[date, set[str]]:
    days: dict[date, set[str]] = defaultdict(set)
    for answer in answers:
        for row in answer["rows"]:
            if day := row_date(row) or row_date({"date": row.get("updated_at")}):
                days[day].add(str(answer["symbol"]))
    return days


def _check_sessions(source: str, rule: dict[str, Any], rules: dict[str, Any], due: list[date], symbols: set[str],
                    days: dict[date, set[str]], few: int, found: Findings) -> str:
    """Every due session for every symbol; returns the verdict for the table."""
    # A source that only gives its newest session is complete when that one is new enough.
    newest_only = rule.get("newest_only", False)
    window = due[-1:] if newest_only else due[-rules["window_sessions"]:]
    skipped, lacking = 0, Counter()
    for session in due:
        absent = symbols - set().union(*(held for day, held in days.items() if day == session or newest_only and day > session))
        if len(absent) > few:
            skipped += session in window
            found.gap("source", f"{source}:{session}", f"{rule['name']} thiếu phiên {session:%d/%m}",
                      f"{_count(absent, len(symbols))} không có số của phiên này", recent=session in window)
        elif session in window:
            lacking.update(absent)
    for symbol, count in sorted(lacking.items()):
        text = f"thiếu {count}/{len(window)} phiên gần nhất"
        if count >= rules["symbol_absent_sessions"]:
            found.gap("source", f"{source}:{symbol}", f"{rule['name']} của {symbol} thiếu số", text)
        else:
            found.notes.append(f"{rule['name']} của {symbol} {text}.")
    return f"thiếu {skipped}/{len(window)} phiên" if skipped else f"đủ {len(window)} phiên"


def _check_counts(rule: dict[str, Any], rules: dict[str, Any], due: list[date], symbols: set[str],
                  answers: list[dict[str, Any]], few: int, found: Findings) -> str:
    """Sessions that came without their counts; returns what the table says about them."""
    counted: dict[date | None, set[str]] = defaultdict(set)
    for answer in answers:
        for row in answer["rows"]:
            if all((row.get(field) or 0) > 0 for field in rule["counted"]["fields"]):
                counted[row_date(row)].add(str(answer["symbol"]))
    window = due[-rules["window_sessions"]:]
    blank = {session: absent for session in window if len(absent := symbols - counted[session]) > few}
    if not blank:
        return ""
    if len(blank) >= rules["symbol_absent_sessions"]:
        found.gap("source", "uncounted", f"{rule['name']} trống {len(blank)}/{len(window)} phiên gần nhất",
                  f"nguồn không đếm lệnh các phiên {', '.join(f'{session:%d/%m}' for session in blank)}; điểm tính bằng các phiên còn lại nên kém chính xác hơn")
    else:
        for session, absent in blank.items():
            found.notes.append(f"{rule['name']}: nguồn không đếm lệnh phiên {session:%d/%m} ở {_count(absent, len(symbols))}. Điểm tính bằng các phiên còn lại.")
    return f", {len(blank)} phiên chưa đếm lệnh"


def _latest_quarter(answers: list[dict[str, Any]]) -> tuple[str, tuple[str, ...]]:
    """The quarter most symbols have reached, and the symbols that have not."""
    reached = {str(answer["symbol"]): max(((row["year"], row["quarter"]) for row in answer["rows"]), default=(0, 0)) for answer in answers}
    year, quarter = Counter(reached.values()).most_common(1)[0][0]
    return f"quý {quarter}/{year}", tuple(sorted(symbol for symbol, period in reached.items() if period < (year, quarter)))


def _check_tape_volume(answers: list[dict[str, Any]], day: str, rules: dict[str, Any], found: Findings) -> None:
    rows = [row for answer in answers for row in answer["rows"]]
    traded = sum(row.get("reference_cumulative_volume") or 0 for row in rows)
    missed = sum((row.get("missed_volume") or 0) + (row.get("pre_join_volume") or 0) for row in rows)
    if traded and missed / traded * 100 > rules["tape_missed_volume_pct"]:
        found.gap("source", f"tape-volume:{day}", "Băng lệnh thiếu khối lượng", f"hụt {missed / traded:.1%} khối lượng khớp của phiên")


def check_sources(root: Path, rules: dict[str, Any], newest: str, found: Findings) -> list[date]:
    """Returns the sessions that had closed when the newest release was collected."""
    folder = root / RELEASES
    used = sources_in_use((path.relative_to(folder).as_posix() for path in folder.glob("*/*/*")), newest)
    manifests = {release: _json(folder / release / "manifest.json") for release in {newest, *used.values()}}
    answers = {source: read_dataset(folder / release, ENDPOINTS[source][1]) for source, release in used.items()}
    dated = {source: _symbols_by_day(answers[source]) for source in used if "ready_after_hours" in rules["sources"][source]}
    # The calendar comes from the numbers: a day is a session once two sources have it for most
    # symbols. So a source cannot hide its own hole, and a holiday is never asked for.
    holders = Counter(day for source, days in dated.items() for day, held in days.items() if len(held) * 2 > len(answers[source]))
    sessions = sorted(day for day, count in holders.items() if count > 1)
    collected, live = _collected(newest), manifests[newest]["cadence"] == "intraday"
    if live and collected.date() not in sessions:
        found.notes.append(f"Ngày {collected:%d/%m} không có phiên: không nguồn nào có số của ngày này.")

    # What the newest run does not collect should come from the last session it does not cover itself.
    fresh_since = max(session for session in sessions if session < collected.date() or not live)
    old: dict[str, list[str]] = defaultdict(list)
    late_statements: dict[tuple[str, tuple[str, ...]], list[str]] = defaultdict(list)
    for source in (source for source in ENDPOINTS if source in used):
        rule, release, total = rules["sources"][source], used[source], len(answers[source])
        taken = _collected(release)
        if rule.get("today_only") and taken.date() not in sessions:
            continue
        if taken.date() < fresh_since:
            old[release].append(rule["name"])
        few = rules["few_symbols"][manifests[release]["cadence"]] if total > 1 else 0
        # A provider that confirms it has nothing (a symbol without insider deals) left no gap.
        failed = {str(answer["symbol"]): answer for answer in answers[source] if answer["status"] != "success"
                  and (answer.get("provider_pagination") or {}).get("verified_empty") is not True}
        reached, verdict = "—", "—"
        if len(failed) > few:
            reason = Counter((answer.get("error") or {}).get("code") or "trả lời rỗng" for answer in failed.values()).most_common(1)[0][0]
            found.gap("access" if REFUSED.match(reason) else "source", source, f"{rule['name']} không lấy được số",
                      f"{_count(failed, total) + ', ' if total > 1 else ''}nguồn báo {_code(reason)}")
            verdict = "thiếu"
        else:
            if failed:
                found.notes.append(f"{rule['name']}: {_count(failed, total)} không lấy được số.")
            if source in dated:
                symbols = {str(answer["symbol"]) for answer in answers[source]} - failed.keys()
                verdict = _check_sessions(source, rule, rules, published_by(sessions, rule, taken), symbols, dated[source], few, found)
                if "counted" in rule:
                    verdict += _check_counts(rule, rules, published_by(sessions, rule["counted"], taken), symbols, answers[source], few, found)
                held_by_most = [day for day, held in dated[source].items() if len(held) * 2 > total]
                reached = f"{max(held_by_most):%d/%m}" if held_by_most else reached
            elif rule.get("quarterly"):
                reached, behind = _latest_quarter(answers[source])
                if behind:
                    late_statements[reached, behind].append(rule["name"])
            moment = _newest_moment(answers[source]) if "max_delay_minutes" in rule else None
            delay = market_minutes(moment, taken) if moment and moment.date() == taken.date() else 0
            if moment and delay > rule["max_delay_minutes"]:
                found.gap("source", f"{source}:stalled:{taken:%Y-%m-%d}", f"{rule['name']} bị đứng",
                          f"số mới nhất lúc {moment:%H:%M}, chậm {delay:.0f} phút giao dịch so với giờ thu {taken:%H:%M}")
        found.table.append((rule["name"], f"{taken:%H:%M %d/%m}", f"{total - len(failed)}/{total}", reached, verdict))
    for release, names in old.items():
        found.gap("source", f"old:{release}", f"{len(names)} nguồn chưa được thu lại",
                  f"{', '.join(names)} vẫn dùng số thu lúc {_collected(release):%H:%M %d/%m}")
    for (quarter, symbols), names in late_statements.items():
        found.notes.append(f"{', '.join(names)}: {_count(symbols, len(manifests[newest]['universe']))} chưa có báo cáo {quarter}.")
    if "trade_tape" in used:
        _check_tape_volume(answers["trade_tape"], manifests[used["trade_tape"]]["market_signal_date"], rules, found)
    return published_by(sessions, rules["sources"]["ohlcv"], collected)


# --- ledger: every profile, symbol, signal and due result -----------------------------------

def _check_newest_rows(rows: dict[str, list[dict[str, Any]]], config: dict[str, Any], universe: set[str],
                       rules: dict[str, Any], day: date, found: Findings) -> None:
    cadence = next(iter(rows.values()))[0]["collection_cadence"]
    few = rules["few_symbols"][cadence]
    unsignalled: dict[str, set[str]] = defaultdict(set)
    tolerable: dict[str, list[str]] = defaultdict(list)
    for version in config["scoring_versions"]:
        written = Counter(row["symbol"] for row in rows[version])
        if not written and config["profiles"][version].get("stage") == "shadow":
            found.notes.append(f"Bản chạy thử {version} không có ở phiên {day:%d/%m}. Lỗi của bản này có báo động riêng.")
            continue
        problems = []
        for text, symbols, tolerated in (
            ("không có dòng", universe - written.keys(), few),
            ("không có điểm hoặc khuyến nghị", {row["symbol"] for row in rows[version] if row.get("score_trade") is None or not row.get("decision")}, few),
            ("bị ghi hai lần", {symbol for symbol, count in written.items() if count > 1}, 0),
        ):
            if len(symbols) > tolerated:
                problems.append(f"{_count(symbols, len(universe))} {text}")
            elif symbols:
                tolerable[f"{_count(symbols, len(universe))} {text}"].append(version)
        if problems:
            found.gap("ledger", f"{version}:{day}", f"Sổ điểm {version} thiếu số ở phiên {day:%d/%m}", "; ".join(problems))
        found.table.append((f"Sổ điểm {version}", f"{_moment(rows[version][0]['collected_at']):%H:%M %d/%m}" if written else "—",
                            f"{len(written)}/{len(universe)}", f"{day:%d/%m}", "thiếu" if problems else "đủ"))
        for row in rows[version]:
            for signal in row.get("missing_signals") or ():
                unsignalled[signal].add(row["symbol"])
    for text, versions in tolerable.items():
        found.notes.append(f"Sổ điểm phiên {day:%d/%m}: {text} ở {', '.join(versions)}.")
    for signal, symbols in sorted(unsignalled.items()):
        if len(symbols) > rules["signal_missing_symbols"][cadence]:
            found.gap("source", f"signal:{signal}", f"Tín hiệu {_code(signal)} bị bỏ khỏi điểm", f"{_count(symbols, len(universe))} không đủ số để tính")


def check_ledger(root: Path, rules: dict[str, Any], newest: str, closed: list[date], now: datetime,
                 github: GitHub, found: Findings) -> str:
    """Returns the raw release behind the newest session of the ledger."""
    decision, manifest = assess(root, newest), _json(root / RELEASES / newest / "manifest.json")
    release = decision["current_raw_release_ids"][-1]
    if decision["publish"] and decision["reason"] != "same_release_retry":
        state, since = run_since(github, _collected(newest) - SETUP)
        if _going_on(state, since, rules["late_minutes"][manifest["cadence"]], now):
            found.unsettled = True
            found.notes.append(f"Số gốc thu lúc {_collected(newest):%H:%M %d/%m} đang được chấm điểm.")
        elif state == "failed":
            found.notes.append(f"Lượt thu lúc {_collected(newest):%H:%M %d/%m} chạy lỗi nên chưa có điểm. Lỗi này có báo động riêng.")
        else:
            found.gap("ledger", f"behind:{newest}", "Sổ điểm chưa có lượt mới nhất",
                      f"số gốc thu lúc {_collected(newest):%H:%M %d/%m} đã lưu mà chưa được chấm điểm")
        return release  # nothing else can be asked of a ledger that is behind its data

    config, universe, kept = _json(root / PROFILES), set(manifest["universe"]), rules["ledger_sessions"]
    few, recent = rules["few_symbols"]["daily"], closed[-rules["window_sessions"]:]
    in_use = [version for version in config["scoring_versions"] if config["profiles"][version].get("stage") != "shadow"]
    days = {date.fromisoformat(path.stem): path for path in sorted((root / LEDGER).glob("*.jsonl"))[-kept:]}
    for session in closed[1 - kept:]:  # one of the files can be the session that is still open
        if session not in days:
            found.gap("ledger", f"{session}", f"Sổ điểm không có phiên {session:%d/%m}", "không bản nào có dòng của phiên này", recent=session in recent)
    unmeasured: dict[int, list[str]] = defaultdict(list)
    for day, path in days.items():
        rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
        with path.open(encoding="utf-8") as lines:
            for row in map(json.loads, lines):
                rows[row["scoring_version"]].append(row)
        if day == max(days):
            _check_newest_rows(rows, config, universe, rules, day, found)
        if day not in closed:
            continue
        everything = [row for version in rows.values() for row in version]
        scored = {row["symbol"] for row in everything}
        for version in in_use if day < max(days) else ():
            absent = scored - {row["symbol"] for row in rows[version]}
            if len(absent) > few:
                found.gap("ledger", f"{version}:{day}", f"Sổ điểm {version} thiếu số ở phiên {day:%d/%m}",
                          f"{_count(absent, len(scored))} không có dòng", recent=day in recent)
        if day < _collected(newest).date() and everything[0].get("collection_cadence") == "intraday":
            found.gap("ledger", f"close:{day}", f"Phiên {day:%d/%m} không có bản chốt cuối ngày",
                      f"sổ giữ bản trong phiên lúc {everything[0]['snap_time']}", recent=day == closed[-1])  # nothing can fill it later
        for name in filter(RESULT.fullmatch, everything[0]):
            horizon = int(RESULT.fullmatch(name)[1])
            pending = {row["symbol"] for row in everything if row.get(name) is None}
            if closed.index(day) + horizon < len(closed) and len(pending) > few:
                unmeasured[horizon].append(f"phiên {day:%d/%m}: {_count(pending, len(scored))}")
    for horizon, sessions in sorted(unmeasured.items()):
        found.gap("ledger", f"result:{horizon}", f"Kết quả sau {horizon} phiên chưa ghi đủ", "; ".join(sessions[-3:]))
    return release


# --- screens: do they show the newest ledger? ------------------------------------------------

def check_screens(github: GitHub, release: str, found: Findings) -> None:
    request, repo = github
    screens = ENGINES["ssi"]
    answer = request("GET", f"/repos/{repo}/contents/{screens.folder}/metadata.json?ref={screens.branch}", None)
    metadata = json.loads(base64.b64decode(answer["content"]))
    shown = metadata["source_provenance"]["raw_release_id"]
    if shown < release:  # newer: a run published them, with its ledger, after this copy of the data
        found.gap("screens", "behind", "Màn hình chưa theo kịp sổ điểm",
                  f"màn hình dùng số thu lúc {_collected(shown):%H:%M %d/%m}, sổ dùng số thu lúc {_collected(release):%H:%M %d/%m}")
    if metadata.get("ticker_files") == 0:  # the run counts its own files; screens from before ADR-082 have no count
        found.gap("tickers", "none", "Chưa có file từng mã cho trợ lý AI", f"lượt dùng số thu lúc {_collected(shown):%H:%M %d/%m} không ghi được")


def run_checks(root: Path, rules: dict[str, Any], newest: str, now: datetime, github: GitHub) -> Findings:
    found = Findings()
    check_run(root, rules, newest, now, github, found)
    closed = check_sources(root, rules, newest, found)
    check_screens(github, check_ledger(root, rules, newest, closed, now, github, found), found)
    return found


# --- report ----------------------------------------------------------------------------------

def advice(kind: str, repo: str, newest: str, cadence: str, last_run: time) -> str:
    form = f"mở [trang chạy tay](https://github.com/{repo}/actions/workflows/{DISPATCHER}), bấm **Run workflow**"
    again = f"{form}, chọn `{cadence}`, điền `{newest}` vào ô **{RELEASE_FIELD}**, chọn `ssi`"
    return {
        "run": f"Lượt chưa có số: cần ngay thì {form}, chọn `intraday` (trong phiên) hoặc `daily` (bản chốt). "
               "Không làm gì thì lượt kế tiếp vẫn tự chạy theo lịch.",
        "access": "Nguồn từ chối khóa truy cập: chờ lượt sau cũng không hết. Lấy khóa mới ở trang của nguồn rồi thay vào "
                  f"[phần khóa của repo](https://github.com/{repo}/settings/secrets/actions): FHSC là `FINHAY_API_KEY`, "
                  "SSI là `SSI_API_KEY` và `SSI_API_SECRET`.",
        "source": "Nguồn thiếu số: chưa cần chạy lại, vì lượt sau tự hỏi lại nguồn. Trong lúc chờ, tín hiệu nào không đủ số thì được bỏ khỏi điểm. "
                  f"Qua lượt {last_run:%H:%M} mà vẫn thiếu thì mới cần xử lý. Nếu chỉ một mã thiếu, xem mã đó có mới niêm yết hoặc bị ngừng giao dịch không.",
        "ledger": f"Sổ điểm, phiên mới nhất: số gốc đã lưu nên tính lại được mà không cần thu lại. Để tính lại, {again}. Phiên đã qua thì "
                  "không chấm bù, vì sổ chính thức chỉ nhận điểm của phiên mới nhất; nếu trước đó sổ từng đủ thì số cũ vẫn còn trong lịch sử Git.",
        "screens": f"Màn hình: số trên web chậm hơn sổ điểm. Tính lại từ bản thu đã lưu thì màn hình được ghi lại: {again}.",
        "tickers": "File từng mã: điểm, sổ và dashboard vẫn đủ, chỉ trợ lý AI tạm thời không đọc được số. Chạy lại thường không hết vì đây là lỗi "
                   f"trong code; nguyên nhân nằm ở dòng cảnh báo của [lượt SSI gần nhất](https://github.com/{repo}/actions/workflows/{SSI_RUN}).",
    }[kind]


def table_lines(found: Findings) -> list[str]:
    head = ("Nguồn", "Thu lúc", "Mã lấy được", "Phiên mới nhất", "Các phiên gần đây")
    return [f"| {' | '.join(row)} |" for row in (head, ("---",) * len(head), *found.table)]


def gap_lines(gaps: Iterable[Gap]) -> list[str]:
    return [f"- **{gap.what}**: {gap.detail}." for gap in gaps]


def issue_body(found: Findings, tips: list[str], checked: str, mention: str) -> str:
    known = json.dumps({gap.key: gap.what for gap in found.gaps}, ensure_ascii=False).replace("-->", "")
    return "\n".join([
        f"{mention} Dữ liệu SSI đang thiếu ở {len(found.gaps)} chỗ. Bước soát này chỉ báo, không chặn việc đăng điểm.".strip(),
        "", *gap_lines(found.gaps), "", "**Việc cần làm**", *(f"- {tip}" for tip in tips),
        "", f"{checked} Issue này tự cập nhật sau mỗi lượt SSI và tự đóng khi hết chỗ thiếu.",
        "", "<details><summary>Toàn bộ kết quả soát</summary>", "", *table_lines(found), "", *(f"- {note}" for note in found.notes), "", "</details>",
        "", f"<!-- ssi-data-check {known} -->",
    ])


def closing_text(found: Findings, reported: dict[str, str], checked: str) -> str:
    """A session its provider never published leaves the window unfilled: say so, do not call it back."""
    unfilled = [f"- {what}" for key, what in reported.items() if key in found.beyond]
    return "\n".join([f"Không còn chỗ thiếu nào trong khung soát, issue tự đóng. {checked}", *(
        ["", "Các chỗ sau vẫn không có số, nhưng phiên đã quá cũ nên không soát nữa:", *unfilled] if unfilled else [])])


def update_issue(found: Findings, github: GitHub, tips: list[str], checked: str, *,
                 mention: str = "", dry_run: bool = False) -> tuple[str, int | None]:
    """Open, refresh or close the one issue; the owner is called only for a gap not reported yet."""
    request, repo = github
    issue = find_open_issue(request, repo, TITLE)
    if not issue:
        if not found.gaps or dry_run:
            return "open" if found.gaps else "none", None
        ensure_label(request, repo)
        body = issue_body(found, tips, checked, mention)
        return "open", request("POST", f"/repos/{repo}/issues", {"title": TITLE, "body": body, "labels": [LABEL]})["number"]
    match = REPORTED.search(issue.get("body") or "")
    reported = json.loads(match[1]) if match else {}
    added = [gap for gap in found.gaps if gap.key not in reported]
    action = "close" if not found.gaps else "add" if added else "refresh"
    if not dry_run:
        path = f"/repos/{repo}/issues/{issue['number']}"
        if action == "close":
            request("POST", f"{path}/comments", {"body": closing_text(found, reported, checked)})
            request("PATCH", path, {"state": "closed", "state_reason": "completed"})
        else:
            request("PATCH", path, {"body": issue_body(found, tips, checked, mention)})
        if action == "add":
            request("POST", f"{path}/comments", {"body": "\n".join([f"{mention} Thiếu thêm:".strip(), "", *gap_lines(added)])})
    return action, issue["number"]


def patient(request: Request, attempts: int = 3, wait_seconds: float = 5) -> Request:
    """Ask again when GitHub stumbles. Writes are sent once, so nothing is posted twice."""
    def ask(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        for attempt in range(1, attempts + 1):
            try:
                return request(method, path, body)
            except OSError as error:  # HTTPError (with its code), URLError and timeouts
                if method != "GET" or attempt == attempts or getattr(error, "code", 500) < 500:
                    raise
                clock.sleep(attempt * wait_seconds)
    return ask


def files_to_read(listing: Iterable[str], newest: str, ledger_sessions: int) -> list[str]:
    """The few files one check reads, out of all files of the raw store and the ledger."""
    paths = [path.strip() for path in listing]
    used = sources_in_use((path.removeprefix(f"{RELEASES}/") for path in paths), newest)
    return [*(f"{RELEASES}/{release}/manifest.json" for release in sorted({newest, *used.values()})),
            *(f"{RELEASES}/{release}/{ENDPOINTS[source][1]}" for source, release in used.items()),
            *sorted(path for path in paths if path.startswith(f"{LEDGER}/"))[-ledger_sessions:]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("files", "check"), help="files: which files a check reads, out of the paths on standard input")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--repo", default=os.getenv("GITHUB_REPOSITORY"))
    parser.add_argument("--now", type=_moment, default=datetime.now(ICT), help="check as if it were this moment (ISO 8601)")
    parser.add_argument("--dry-run", action="store_true", help="print the findings, leave the issue alone")
    args = parser.parse_args(argv)
    rules, newest = _json(args.root / RULES), _json(args.root / POINTER)["release_id"]
    if args.command == "files":
        print("\n".join(files_to_read(sys.stdin, newest, rules["ledger_sessions"])))
        return 0

    if not args.repo:
        parser.error("--repo is required")
    github = patient(http_request(os.getenv("GITHUB_TOKEN", ""))), args.repo
    found = run_checks(args.root, rules, newest, args.now, github)
    moment, run_url = f"{args.now:%H:%M %d/%m}", os.getenv("RUN_URL", "")
    checked = f"Soát lúc {f'[{moment}]({run_url})' if run_url else moment}, bản thu `{newest}`."
    if found.unsettled:
        action, number, verdict = "wait", None, "Đang có lượt SSI chạy, lượt đó xong sẽ soát lại"
    else:
        last_run = max(at for cadence, at, _ in scheduled_runs(_json(args.root / SCHEDULE)) if cadence == "daily")
        cadence = _json(args.root / RELEASES / newest / "manifest.json")["cadence"]
        tips = [advice(kind, args.repo, newest, cadence, last_run) for kind in dict.fromkeys(gap.kind for gap in found.gaps)]
        tips.append(f"Phiên thiếu đã quá {rules['window_sessions']} phiên thì không soát nữa.")
        action, number = update_issue(found, github, tips, checked, mention=os.getenv("ALERT_MENTION", "").strip(), dry_run=args.dry_run)
        verdict = f"Thiếu ở {len(found.gaps)} chỗ" if found.gaps else "Dữ liệu SSI đủ"
    report = "\n".join([f"## {verdict}", "", *gap_lines(found.gaps), "", checked, "", *table_lines(found), "", *(f"- {note}" for note in found.notes), ""])
    print(report)
    print(json.dumps({"action": action, "issue": number, "dry_run": args.dry_run, "gaps": [gap.key for gap in found.gaps]}, ensure_ascii=False))
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as page:
            page.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
