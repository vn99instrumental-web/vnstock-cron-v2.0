# n8n schedule - one owner, two independent data paths

Updated: 2026-12-05.

## Repository export and migration target

- Existing live workflow ID: RPjyobbCgj9dcOLM.
- Repository export: n8n/shared-raw-ssi-fhsc-schedule.json. It dispatches one GitHub orchestrator; merged PR #102 makes that orchestrator launch two independent jobs.
- The export has three Schedule Trigger nodes.
- Every trigger dispatches .github/workflows/unified_raw_gen6_ssi.yml with engine=both and the matching cadence. On `main`, it dispatches native Gen 6 and direct SSI/Finhay independently.
- Preserve the existing n8n GitHub credential when updating nodes.
- Inspect the existing live graph and update it in place only if it differs from the reviewed export. Never activate a second scheduled workflow.
- n8n/parallel-gen6-ssi-schedule.json is a legacy alternative and must remain inactive to avoid duplicate schedule ownership.

## Current live status

Connector discovery on 2026-12-04 verified that workflow RPjyobbCgj9dcOLM is active and has three triggers. It also reported availableInMCP=false.

The connector therefore cannot return or update the live workflow definition. The observed 2026-12-04 cadence created separate Gen 6 native and SSI collection runs (for example Gen 6 `47266422160` and SSI `47266425441`). This does not verify the live graph against the export.

Until definition access is enabled or an authenticated n8n UI session is available:

- keep the existing workflow active;
- do not create a duplicate workflow;
- do not claim live independent-source certification;
- use the repository export as the desired contract.

## Schedule

| Cadence | Asia/Ho_Chi_Minh schedule | Raw scope |
|---|---|---|
| intraday | Monday-Friday 09:25, 10:25, 11:25, 13:25, 14:25 | current market and flow; slow data from SSI-owned last-known-good |
| daily | Monday-Friday 15:05 | post-market market and flow plus configured daily endpoints |
| weekly | Sunday 07:15 | full slow refresh, including FHSC annual income and cash-flow |

n8n is the only schedule owner. GitHub production workflows are dispatch-only executors and must not add competing cron schedules.

## Production `main` flow after PR #102

    n8n trigger
      -> unified_raw_gen6_ssi.yml
         -> Gen 6 job: collect/calculate through vnstock, publish Gen 6 namespace
         -> SSI job: collect SSI/Finhay raw, calculate independently, publish SSI namespace
         -> each job revalidates Vercel independently
         -> parity/drift report is non-blocking

Neither dispatcher job has a dependency on the other, and each stages its own calculation status and serving files. A Gen 6-off end-to-end live check is pending.

## Slow BCTC policy

- Weekly collection includes income_statement_annual and cash_flow_annual from FHSC with period=year.
- Intraday and daily do not repeat these slow calls.
- They reuse verified SSI-owned last-known-good data.
- Historical annual CFO/net-profit bootstrap is immutable and never refreshed from Gen 6.
- A calculation retry must not recollect BCTC.

## Retry rules

- Gen 6 native rerun currently collects again; a same-input native replay mechanism is pending if calculation-only retry is required.
- SSI calculation-only retry: dispatch ssi_e2e_production.yml with its existing SSI-owned raw_release_id and cadence.
- No parity setting may block SSI publication.
- Never leave SSI raw_release_id blank for an SSI calculation-only retry; blank permits a new collection.
- A stale raw release may be stored for audit but must not overwrite a newer serving market observation, including a later session on the same date. The SSI freshness guard compares `market_signal_date` and `market_snap_time` with the current SSI serving rows.

## Live apply checklist

When workflow definition access becomes available:

1. Open RPjyobbCgj9dcOLM.
2. Export its current definition and preserve credentials/settings.
3. If its graph differs from the reviewed export, update it to dispatch the unified workflow on `main`, which now launches the independent provider paths.
4. Rebind the existing GitHub credential to the three request nodes.
5. Confirm timezone and all schedule expressions.
6. Publish using the same workflow ID.
7. Confirm that only one scheduled workflow is active.
8. Trigger one cadence and verify Gen 6 collects through `vnstock` and SSI collects through SSI/Finhay, each with its own provenance.
9. Verify neither engine reads the other's calculated artifacts or current raw release.
10. Disable/fail Gen 6 and verify SSI still collects, calculates, publishes, revalidates, and renders.

Do not import the canonical file as a second active workflow.

## Evidence boundary

PR #100 merged standalone BCTC, PR #101 merged detailed display parity, and PR #103 added the market date/time serving guard. SSI raw release `20261204T042630Z-3df5fdba` was used for an earlier comparison and must not overwrite newer serving. SSI calculation-only run #34 on currently served release `20261204T072640Z-0e6a1790` passed without recollection, published SSI-only files, and revalidated Vercel. Use an SSI-owned release at least as current as serving for future retries.

Earlier parity artifacts or runs are not proof of the clarified independent-source target. That target requires code/workflow migration, a Gen 6-off SSI run, source provenance, Vercel revalidation, and live API/dashboard checks.
