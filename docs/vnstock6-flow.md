# Gen6 và SSI production flow

Cập nhật: 2026-12-03. Repository canonical: `vn99instrumental-web/vnstock-cron-v2.0`.

## Canonical architecture

```text
n8n intraday / daily / weekly
  -> unified_raw_gen6_ssi.yml
     -> SSI-first/FHSC-fallback collector (one invocation)
     -> output/ssi/raw/releases/<raw_release_id>
     -> Gen6 calculator and storage
     -> SSI calculator and storage
     -> parity gate + Vercel revalidation
```

- The canonical n8n export dispatches only `.github/workflows/unified_raw_gen6_ssi.yml` for scheduled cadences.
- The orchestrator collects and persists provider raw once, then passes one immutable `raw_release_id` to both calculators.
- Gen6 runs first through `scripts/vnstock6_raw_adapter.py` and its own vnstock_quant/profile implementation.
- SSI runs second through its own raw store, features, BCTC formulas and scorer.
- The engines share provider facts and selection/cache policy only. They never share calculated features, signals, factors, scores, decisions or ledgers.
- Gen6 may still use native vnstock collection for a manual run without `raw_release_id`. SSI never requires vnstock.

## Failure and retry behavior

- Raw collect failure prevents both calculators from consuming an unverified release.
- Gen6 failure does not make SSI depend on Gen6; SSI can run/publish standalone with parity disabled.
- When Gen6 succeeds for the same release, SSI unified publication enables exact parity validation.
- Retry one calculator with the existing `raw_release_id`; this must not call providers or republish the other engine.
- Gen6 executes before SSI to avoid Git writer conflicts, not because SSI requires Gen6 output.

## Cadence ownership

| Cadence | Schedule (Asia/Ho_Chi_Minh) | Raw scope |
|---|---|---|
| intraday | Weekdays 09:25, 10:25, 11:25, 13:25, 14:25 | current market/flow; slow endpoints read verified raw cache |
| daily | Weekdays 15:05 | post-market market/flow and configured daily slow endpoints |
| weekly | Sunday 07:15 | full configured BCTC/slow refresh |

n8n is the only scheduler. GitHub production workflows must not add competing cron schedules.

### Current live deviation

The repository architecture above is ready, but live workflow `RPjyobbCgj9dcOLM` still uses direct fan-out. The 2026-12-03 15:05 trigger created Gen6 run `47063369453` and SSI run `47063373815` almost simultaneously, so scheduled collection is not yet guaranteed to happen once. Replace that workflow in place with `n8n/shared-raw-ssi-fhsc-schedule.json`; keep the same workflow ID and never activate a second scheduler.

## Storage

- Canonical raw: `output/ssi/raw`.
- Gen6 calculated history/serving: `output/history/vnstock6`, `output/serving/vnstock6`.
- SSI calculated history/serving: `output/history/ssi-independent`, `output/serving/ssi`.
- Historical pre-cutoff raw is a one-time immutable SSI-owned bootstrap. There is no recurring Gen6 backfill.
- Missing provider data stays null and is highlighted amber.

## n8n files

- Canonical live export: `n8n/shared-raw-ssi-fhsc-schedule.json`.
- Legacy `n8n/parallel-gen6-ssi-schedule.json`: do not activate; it can duplicate provider collection.
- Existing live workflow: `RPjyobbCgj9dcOLM`. Its direct fan-out is a P0 operational deviation. Update it in place when n8n definition access is available; do not create a second active workflow.

## Verification runbook

1. Check `python -m scripts.validate_ssi_standalone --no-release`.
2. Confirm one unified run creates exactly one new raw release.
3. Confirm Gen6 child run completes before SSI child run begins.
4. Confirm both child runs record the same `raw_release_id`.
5. Confirm `comparison/gen6-ssi-parity.json` is PASS when both succeed.
6. Confirm `/today`, `/ssi`, `/ssi/today` and amber missing-data states.

Production proof on raw `20261203T072638Z-8c664685`: Gen6 run `47062545691`, SSI run `47063018606`, 100/100 symbols and zero mismatches for 4.17/4.18/4.19.

See also `docs/SHARED_RAW_SSI_FHSC_CONTRACT.md`, `docs/SSI_STANDALONE_SOURCE_BOUNDARY_20261125.md` and `docs/SSI_STANDALONE_PENDING_TASKS_20261125.md`.
