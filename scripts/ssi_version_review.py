"""When to review the dashboard's default SSI profile and the rank rule (ADR-045).

The forward evidence for choosing between profiles (``ic.json``) and between the
BUY label and a rank rule (the paper portfolio's ``top_quintile`` basket, the 20%
highest ``score_trade`` of each day) is still small. This module turns it into a
dated checkpoint instead of an opinion:

* stage ``waiting``: some profile has fewer than ``MIN_IC_DAYS`` matured days of
  Spearman IC at the review horizon (the project's shadow rule: 30 sessions);
* stage ``ic_review_due``: every profile has them, the paper portfolio does not yet
  have ``min_independent_windows`` non-overlapping windows; a first review is due;
* stage ``statistical_review_due``: both are met for the BUY and the rank baskets.

A profile still in its trial (``stage: shadow`` in ``config/ssi_independent.json``,
ADR-058) has its own checkpoint under ``trials``: same measures, same thresholds,
its own stage and dates. It never delays the checkpoint of the published profiles.

It reports the current standings without ranking them as a decision: the owner
decides, nothing is switched automatically. Dates are estimates in weekdays, not
counting holidays. Standard library only.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Iterable

REVIEW_HORIZON = 5
MIN_IC_DAYS = 30
FACTOR = "score_trade"


def add_weekdays(day: str, count: int) -> str:
    current = date.fromisoformat(day)
    remaining = max(0, int(count))
    while remaining:
        current += timedelta(days=1)
        if current.weekday() < 5:
            remaining -= 1
    return current.isoformat()


def _paper(rows: Iterable[dict[str, Any]], version: str, basket: str, horizon: int) -> dict[str, Any] | None:
    for row in rows:
        if row.get("version") == version and row.get("basket") == basket and row.get("horizon") == horizon:
            return row
    return None


def build_review(
    ic_snapshot: dict[str, Any], paper_portfolio: dict[str, Any], *, versions: Iterable[str], primary_version: str,
    as_of: str, generated_at: str, horizon: int = REVIEW_HORIZON, min_ic_days: int = MIN_IC_DAYS,
    trials: Iterable[str] = (),
) -> dict[str, Any]:
    review = _checkpoint(
        ic_snapshot, paper_portfolio, versions=versions, primary_version=primary_version, as_of=as_of,
        generated_at=generated_at, horizon=horizon, min_ic_days=min_ic_days,
    )
    review["trials"] = [
        {"version": version, "stage": own["stage"], "estimated_dates": own["estimated_dates"], **own["versions"][0]}
        for version in trials
        for own in [_checkpoint(
            ic_snapshot, paper_portfolio, versions=[version], primary_version=primary_version, as_of=as_of,
            generated_at=generated_at, horizon=horizon, min_ic_days=min_ic_days,
        )]
    ]
    return review


def _checkpoint(
    ic_snapshot: dict[str, Any], paper_portfolio: dict[str, Any], *, versions: Iterable[str], primary_version: str,
    as_of: str, generated_at: str, horizon: int, min_ic_days: int,
) -> dict[str, Any]:
    names = list(versions)
    need_windows = int(paper_portfolio.get("min_independent_windows") or 20)
    metrics = {
        str(item.get("config_version")): item for item in ic_snapshot.get("metrics") or []
        if item.get("factor") == FACTOR and item.get("horizon") == horizon
    }
    paper_rows = list(paper_portfolio.get("rows") or [])
    entries = []
    for version in names:
        metric = metrics.get(version) or {}
        ic_days = int(metric.get("days") or 0)
        baskets = {}
        for basket in ("buy", "top_quintile"):
            row = _paper(paper_rows, version, basket, horizon) or {}
            windows = int(row.get("independent_windows") or 0)
            days = int(row.get("days") or 0)
            baskets[basket] = {
                "net_excess_pct": row.get("net_excess_pct"), "net_t_newey_west": row.get("net_t_newey_west"),
                "hit_rate_net": row.get("hit_rate_net"), "avg_basket_size": row.get("avg_basket_size"),
                "days": days, "independent_windows": windows,
                "remaining_windows": max(0, need_windows - windows),
                "remaining_days": max(0, need_windows * horizon - days),
                "status": row.get("status") or "missing",
            }
        buy, top = baskets["buy"]["net_excess_pct"], baskets["top_quintile"]["net_excess_pct"]
        entries.append({
            "version": version, "is_primary": version == primary_version,
            "ic": metric.get("ic"), "ic_days": ic_days, "remaining_ic_days": max(0, min_ic_days - ic_days),
            "baskets": baskets,
            "rank_minus_buy_net_excess_pct": round(top - buy, 4) if top is not None and buy is not None else None,
        })
    ic_ready = bool(entries) and all(entry["remaining_ic_days"] == 0 for entry in entries)
    windows_ready = bool(entries) and all(
        entry["baskets"][basket]["remaining_windows"] == 0 for entry in entries for basket in ("buy", "top_quintile")
    )
    stage = "statistical_review_due" if ic_ready and windows_ready else "ic_review_due" if ic_ready else "waiting"
    ic_wait = max((entry["remaining_ic_days"] for entry in entries), default=0)
    window_wait = max((entry["baskets"][basket]["remaining_days"] for entry in entries for basket in ("buy", "top_quintile")), default=0)
    with_ic = [entry for entry in entries if entry["ic"] is not None]
    with_rank = [entry for entry in entries if entry["rank_minus_buy_net_excess_pct"] is not None]
    return {
        "schema_version": 1, "adr": "ADR-045", "generated_at": generated_at, "as_of": as_of,
        "horizon": horizon, "factor": FACTOR,
        "thresholds": {"ic_days": min_ic_days, "independent_windows": need_windows},
        "stage": stage, "primary_version": primary_version,
        "estimated_dates": {
            "ic_review": as_of if ic_wait == 0 else add_weekdays(as_of, ic_wait),
            "statistical_review": as_of if window_wait == 0 else add_weekdays(as_of, window_wait),
            "basis": "weekdays after the latest signal date, holidays not counted",
        },
        "standings": {
            "highest_ic_version": max(with_ic, key=lambda entry: entry["ic"])["version"] if with_ic else None,
            "rank_better_than_buy_versions": sorted(
                entry["version"] for entry in with_rank if entry["rank_minus_buy_net_excess_pct"] > 0
            ),
            "conclusive": stage == "statistical_review_due",
        },
        "versions": entries,
        "decision_owner": "owner", "automatic_action": None, "production_effect": False,
    }
