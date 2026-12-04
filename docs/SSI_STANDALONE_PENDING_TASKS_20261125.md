# SSI standalone - current task list

Updated: 2026-12-04. Canonical repository: vn99instrumental-web/vnstock-cron-v2.0.

Local PASS is not production PASS. Do not declare completion until the merged release, GitHub publication, Vercel deployment, live parity endpoint, and both dashboard views are verified.

## Status

| Priority | Task | Status | Evidence or next gate |
|---|---|---|---|
| P0 | Restore Gen 6 as the one-way benchmark without reducing coverage | DONE PROD | 300 rows; cash-flow 300/300, insider 222/300, depth 249/300 |
| P0 | Merge and deploy Gen 6 restore | DONE PROD | PR #97 and #98; Gen 6 BUY 38/68/45 |
| P0 | Prevent merge-triggered duplicate collection | DONE PROD | Candidate collector is manual-only |
| P0 | Remove SSI runtime reads from Gen 6 namespace and calculated artifacts | DONE PROD | PR #99 plus standalone validator |
| P0 | Move past dashboard history into immutable SSI-owned storage | DONE PROD | 1,100 rows/profile; manifest, cutoff, bytes, and hash verified |
| P0 | Create one-time SSI-owned annual BCTC history seed | DONE LOCAL | bctc-20261201-db4f32f7; 100 symbols, 200 metrics, no score/signal/decision |
| P0 | Harden BCTC bootstrap validation | DONE LOCAL | Bounded gzip and manifest/path/hash/size/count/period/cutoff/finite checks |
| P0 | Add weekly FHSC annual income and cash-flow collection | DONE LOCAL | Weekly only; intraday/daily do not repeat slow calls |
| P0 | Implement SSI point-in-time annual selection and provenance | DONE LOCAL | Provider wins equal period; historical seed is past-only; SSI computes its own signal |
| P0 | Reproducible BCTC root-cause audit | DONE LOCAL | 36 seed uses; 31 financial-policy; 10 raw unavailable; 0 cash-flow core mismatches |
| P0 | Exact local parity gate on existing raw release | DONE LOCAL | 100 symbols x 3 profiles; 0 signal/score/decision/display mismatches; BUY 38/68/45 |
| P0 | Regression and standalone tests | DONE LOCAL | 53/53 focused, 115/115 broad, compile and standalone validator PASS |
| P0 | Commit, push, PR review, and merge | PENDING GITHUB | Stage only intended code, tests, docs, seed, and audit |
| P0 | Production SSI calculation-only publication | PENDING GITHUB | Reuse raw 20261203T072638Z-8c664685; do not recollect |
| P0 | Vercel production and dashboard parity verification | PENDING PROD | Require live API and UI equality; Gen 6 coverage must remain unchanged |
| P1 | Apply and verify canonical collect-once n8n definition in place | BLOCKED LIVE ACCESS | Workflow RPjyobbCgj9dcOLM is active with 3 triggers but availableInMCP=false |
| P2 | Coverage/provenance regression monitoring | PENDING PROD | Enable and observe after production parity |

## Required execution order

1. Review the exact diff and commit only the intended standalone BCTC implementation.
2. Push, create a PR, wait for checks, and merge with a head-SHA guard.
3. Dispatch SSI calculation-only against raw release 20261203T072638Z-8c664685.
4. Verify serving publication and Vercel production deployment/revalidation.
5. Verify live signal, score, decision, units, formatting, cash-flow, insider, and liquidity-wall parity.
6. Update the live n8n workflow in place when definition access is available. Never create a second active scheduler.
7. Turn on and observe regression monitoring.

## Standalone BCTC rules

- The bootstrap contains only history before cutoff and never refreshes from Gen 6.
- It stores annual CFO and annual net profit only; it contains no calculated Gen 6 score, signal, factor, decision, or serving row.
- Runtime reads the SSI-owned snapshot once and never reads Gen 6.
- After cutoff, FHSC annual endpoints refresh on weekly cadence and are persisted in SSI raw.
- Intraday/daily use SSI-owned last-known-good data.
- Non-financial usable quarterly data stays first priority.
- For financial or quarterly-missing symbols, select the newest eligible annual candidate; provider data wins a same-period tie.
- SSI performs point-in-time selection, normalization, formula, signal, and scoring itself.

## Explicit non-task

Do not run a new SSI/FHSC collector for this release. The production calculation retry must reuse the already stored raw release. Future scheduled weekly collection will populate the new annual endpoints once.