# n8n schedule - collect once, calculate Gen 6 and SSI independently

Updated: 2026-12-04.

## Canonical definition

- Existing live workflow ID: RPjyobbCgj9dcOLM.
- Canonical export: n8n/shared-raw-ssi-fhsc-schedule.json.
- The export has three Schedule Trigger nodes.
- Every trigger dispatches only .github/workflows/unified_raw_gen6_ssi.yml with engine=both and the matching cadence.
- Preserve the existing n8n GitHub credential when updating nodes.
- Replace the existing workflow in place. Never activate a second scheduled workflow.
- n8n/parallel-gen6-ssi-schedule.json is legacy and must remain inactive because direct fan-out can make both engines collect separately.

## Current live status

Connector discovery on 2026-12-04 verified that workflow `RPjyobbCgj9dcOLM` is active and has three triggers. It also reported `availableInMCP=false`.

The connector therefore cannot return or update the live workflow definition. The observed 2026-12-04 cadence still created separate Gen 6 native and SSI collection runs (for example Gen 6 `47266422160` and SSI `47266425441`). That pattern does not certify collect-once behavior.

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

## Production flow

    n8n trigger
      -> unified_raw_gen6_ssi.yml
         -> collect SSI/FHSC provider raw exactly once
         -> validate and persist immutable raw_release_id
         -> Gen 6 calculation-only on raw_release_id
         -> SSI calculation-only on raw_release_id even if Gen 6 fails
         -> exact parity gate when a matching Gen 6 publication exists
         -> publish separate serving namespaces
         -> revalidate Vercel independently

Gen 6 runs first to serialize Git writers. SSI does not consume Gen 6 calculations and remains runnable when Gen 6 is disabled or failed.

## Slow BCTC policy

- Weekly collection includes income_statement_annual and cash_flow_annual from FHSC with period=year.
- Intraday and daily do not repeat these slow calls.
- They reuse verified SSI-owned last-known-good data.
- Historical annual CFO/net-profit bootstrap is immutable and never refreshed from Gen 6.
- A calculation retry must not recollect BCTC.

## Retry rules

- Gen 6 retry: dispatch gen6_e2e_production.yml with the existing raw_release_id and cadence.
- SSI retry: dispatch ssi_e2e_production.yml with the same raw_release_id.
- Set enforce_parity=true only when a matching successful Gen 6 publication exists.
- Never leave raw_release_id blank for a calculation retry; blank permits a new collection.
- A stale raw release may be stored for audit but must not overwrite a newer serving date.

## Live apply checklist

When workflow definition access becomes available:

1. Open RPjyobbCgj9dcOLM.
2. Export its current definition and preserve credentials/settings.
3. Replace its graph with n8n/shared-raw-ssi-fhsc-schedule.json.
4. Rebind the existing GitHub credential to the three request nodes.
5. Confirm timezone and all schedule expressions.
6. Publish using the same workflow ID.
7. Confirm that only one scheduled workflow is active.
8. Trigger one cadence and verify exactly one unified collector run.
9. Verify Gen 6 and SSI child runs receive the same raw_release_id.
10. Verify SSI still dispatches if Gen 6 calculation fails.

Do not import the canonical file as a second active workflow.

## Evidence boundary

Raw release `20261204T042630Z-3df5fdba` has already been collected. Gen 6 calculation-only run `47271277425` and SSI calculation-only run `47271673482` both succeeded on that exact release. The production artifact passed for 100 symbols x 3 profiles with matching BUY counts 40/68/43, and Vercel commit `b1e2aabfe` completed deployment.

The current branch fixes one deeper explanation-only liquidity-wall projection difference and expands the parity gate to cover CFO/period, insider details, observed Bid/Ask, scored wall values, and exclusion status. Its local calculation reused the stored release and did not call the collector. Production proof for this detailed fix still requires merge, SSI calculation-only publication on the same release, Vercel deployment/revalidation, live expanded parity API, and a signed-in dashboard comparison.

Do not recollect this release for those verification steps.
