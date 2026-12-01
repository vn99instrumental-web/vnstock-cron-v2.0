# n8n shared raw cadence

## Unified calculator input policy - 2026-12-01

No n8n schedule change is required. The active workflow continues to dispatch one `shared_raw_ssi_fhsc.yml` run with `engine=both` for each intraday/daily/weekly cadence. GitHub collects at most one raw release, calculates Gen 6 then SSI from that release, validates numeric parity before dual publication, and revalidates Vercel once. Calculator retry must provide an existing `raw_release_id`; it must not dispatch collection again.

Import `shared-raw-ssi-fhsc-schedule.json` into the existing n8n instance and select the existing predefined **GitHub API** credential on all three HTTP Request nodes. Do not store the credential ID or token in this JSON.

Schedule timezone: `Asia/Ho_Chi_Minh`.

- Intraday, Monday-Friday: 09:25, 10:25, 11:25, 13:25, 14:25.
- Daily, Monday-Friday: 15:05.
- Weekly, Sunday: 07:15.

Every trigger dispatches only `shared_raw_ssi_fhsc.yml` with `cadence=intraday|daily|weekly` and `engine=both`. One n8n trigger therefore creates exactly one GitHub Actions run. Inside that run GitHub collects and persists one immutable raw release, calculates and publishes Gen 6 first, then calculates and publishes SSI from the exact same `raw_release_id`. Each engine owns its publication and health state: one failure does not discard the other engine's valid output. Parity and the final gate still fail the run for alerting after independent publication. The workflow does not dispatch child workflows, and calculators never dispatch provider collection themselves.

Retry policy: **collect once, calculate many**. Manually dispatch the same workflow with the existing `raw_release_id` plus `engine=gen6`, `engine=ssi`, or `engine=both`; never rerun the shared collector merely because a formula, build or publish step failed. Single-engine dispatch without `raw_release_id` is deliberately rejected. Prefer retrying only the failed engine; Gen 6 is ordered before SSI when both are requested.

Before activation, disable the legacy n8n nodes/workflows that dispatch `vnstock6_native_production.yml`, `vnstock6_daily_maintenance.yml`, `vnstock6_fundamental_refresh.yml`, or `ssi_independent_production.yml` directly. Leaving a legacy dispatcher active would duplicate calculations and GitHub runs.

Required GitHub credential permissions for repository `vn99instrumental-web/vnstock-cron-v2.0`:

- Actions: read and write.
- Metadata: read.

Live deployment (2026-11-27): workflow `Unified SSI FHSC data cadence` (`RPjryobbCgj9dcOLM`) is published with the predefined `GitHub account` credential. The legacy Gen 6 daily, intraday and weekly workflows and their dated backups are unpublished. Do not execute all three HTTP nodes just to test credentials because that creates three real provider runs. Test one node with a stored `raw_release_id`, confirm HTTP 204, then verify the single GitHub run.

GitHub Actions is the source of execution success/failure; n8n only owns schedules and dispatch acceptance. Production daily run `45962958727` collected release `20261127T080622Z-bd6870bd` once, then completed Gen 6, SSI, separate publish and one Vercel revalidation successfully.

Latest P0-P2 production verification (2026-12-01): calculator-only [run `46554593826`](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/46554593826) reused stored release `20261130T072957Z-56679bd0`. The provider-persist step was skipped; Gen 6 calculated/published first, SSI calculated/published second, pair parity and separate health publication passed, Vercel was revalidated once, and the final alert gate passed. This verifies the recovery path without creating a second provider collection.
