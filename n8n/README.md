# n8n schedule - one owner, two independent data paths

Updated: 2026-12-05.

## Repository export and migration target

- Existing live workflow ID: RPjyobbCgj9dcOLM.
- Repository export: n8n/shared-raw-ssi-fhsc-schedule.json. It dispatches one GitHub orchestrator; `main` still shares SSI/Finhay raw, while branch `codex/gen6-ssi-independent-sources` gives that orchestrator two independent jobs.
- The export has three Schedule Trigger nodes.
- Every trigger dispatches .github/workflows/unified_raw_gen6_ssi.yml with engine=both and the matching cadence. The local branch makes this workflow dispatch native Gen 6 and direct SSI/Finhay independently.
- Preserve the existing n8n GitHub credential when updating nodes.
- Inspect the existing live graph and update it in place only if it differs from the reviewed export. Never activate a second scheduled workflow.
- n8n/parallel-gen6-ssi-schedule.json is a legacy alternative and must remain inactive to avoid duplicate schedule ownership.

## Current live status

Connector discovery on 2026-12-04 verified that workflow RPjyobbCgj9dcOLM is active and has three triggers. It also reported availableInMCP=false.

The connector therefore cannot return or update the live workflow definition. The last observable execution pattern on 2026-12-03 created Gen 6 run 47063369453 and SSI run 47063373815 almost simultaneously. That pattern does not certify collect-once behavior.

Until definition access is enabled or an authenticated n8n UI session is available:

- keep the existing workflow active;
- do not create a duplicate workflow;
- do not claim live collect-once certification;
- use the repository export as the desired contract.

## Schedule

| Cadence | Asia/Ho_Chi_Minh schedule | Raw scope |
|---|---|---|
| intraday | Monday-Friday 09:25, 10:25, 11:25, 13:25, 14:25 | current market and flow; slow data from SSI-owned last-known-good |
| daily | Monday-Friday 15:05 | post-market market and flow plus configured daily endpoints |
| weekly | Sunday 07:15 | full slow refresh, including FHSC annual income and cash-flow |

n8n is the only schedule owner. GitHub production workflows are dispatch-only executors and must not add competing cron schedules.

## Production `main` flow being replaced

    n8n trigger
      -> unified_raw_gen6_ssi.yml
         -> collect SSI/FHSC provider raw exactly once
         -> validate and persist immutable raw_release_id
         -> Gen 6 calculation-only on raw_release_id
         -> SSI calculation-only on raw_release_id even if Gen 6 fails
         -> exact parity gate when a matching Gen 6 publication exists
         -> publish separate serving namespaces
         -> revalidate Vercel independently

On `main`, Gen 6 runs first to serialize Git writers. SSI does not consume Gen 6 calculations, but `enforce_parity=true` can block its publication, and Gen 6 consumes SSI/Finhay raw. The local branch removes both dependencies by using two independent dispatcher jobs. A Gen 6-off end-to-end live check is pending.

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
- A stale raw release may be stored for audit but must not overwrite a newer serving date.

## Live apply checklist

When workflow definition access becomes available:

1. Open RPjyobbCgj9dcOLM.
2. Export its current definition and preserve credentials/settings.
3. Replace its graph with a reviewed export that dispatches the two independent provider paths; do not reapply the existing shared-raw export as the final target.
4. Rebind the existing GitHub credential to the three request nodes.
5. Confirm timezone and all schedule expressions.
6. Publish using the same workflow ID.
7. Confirm that only one scheduled workflow is active.
8. Trigger one cadence and verify Gen 6 collects through `vnstock` and SSI collects through SSI/Finhay, each with its own provenance.
9. Verify neither engine reads the other's calculated artifacts or current raw release.
10. Disable/fail Gen 6 and verify SSI still collects, calculates, publishes, revalidates, and renders.

Do not import the canonical file as a second active workflow.

## Evidence boundary

PR #100 has merged the standalone BCTC implementation. PR #101 for detailed display parity remains open; its branch records SSI raw release `20261204T042630Z-3df5fdba` as the calculation-only retry input. Do not recollect that release to retry calculation.

Earlier parity artifacts or runs are not proof of the clarified independent-source target. That target requires code/workflow migration, a Gen 6-off SSI run, source provenance, Vercel revalidation, and live API/dashboard checks.
