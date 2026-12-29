# n8n schedule - one owner, two independent data paths

Updated: 2026-12-29.

## Repository export and migration target

- Existing live workflow ID: RPjyobbCgj9dcOLM.
- Repository export: n8n/shared-raw-ssi-fhsc-schedule.json. It dispatches one GitHub orchestrator; merged PR #102 makes that orchestrator launch two independent jobs.
- The export has five Schedule Trigger nodes: three cadences for the unified orchestrator, one trade-tape trigger and one data-check trigger.
- The trade-tape trigger dispatches .github/workflows/ssi_trade_tape.yml (SSI V3 tick collector; production `depth_wall` input since ADR-017) once per weekday at 09:05 ICT; the job collects until 14:50 ICT (cap 345 minutes) and commits `output/ssi/raw/trade-tape/<date>/` to `main`. While collecting it also pushes immutable snapshots `snapshots/<HHMM>.jsonl` at 09:22, 10:22, 11:22, 13:22 and 14:22 (workflow input `snapshot_slots`, default used because n8n does not send it), three minutes before each intraday run, so the SSI intraday release can embed a same-session tape observation (ADR-016). No n8n change is needed for this.
- The data-check trigger (ADR-070) dispatches .github/workflows/ssi_data_check.yml, the read-only check of ADR-068, two or three minutes after the data of each run is due (`late_minutes` in `config/ssi_data_check.json`). It sends no inputs. A run GitHub forgot ends nowhere, so nothing else finds it in time. When a run time changes, change its check time in the same edit: `tests/test_ssi_data_check.py` fails when they do not match.
- Every cadence trigger dispatches .github/workflows/unified_raw_gen6_ssi.yml with engine=both and the matching cadence. On `main`, it dispatches native Gen 6 and direct SSI/Finhay independently.
- Preserve the existing n8n GitHub credential when updating nodes.
- Inspect the existing live graph and update it in place only if it differs from the reviewed export. Never activate a second scheduled workflow.
- n8n/parallel-gen6-ssi-schedule.json is a legacy alternative and must remain inactive to avoid duplicate schedule ownership.

## Current live status

The authenticated n8n editor showed that live workflow `RPjyobbCgj9dcOLM` still dispatched the legacy `shared_raw_ssi_fhsc.yml` from all three HTTP nodes. On 2026-12-16 the three URLs were changed **in place** to `unified_raw_gen6_ssi.yml/dispatches`, preserving the existing GitHub credential, bodies, and single schedule owner. The published version is `Independent Gen6 SSI dispatch 2026-12-16`.

The first automatic 11:25 ICT trigger created dispatcher [#49718052037](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/49718052037) at 04:25:01 UTC. It opened independent Gen 6 [#49718070689](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/49718070689) and SSI [#49718073696](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/49718073696) children; both completed SUCCESS. Gen 6 collected 100/100 through vnstock and published its own serving release `20261216T043620Z`. SSI collected direct SSI/FHSC raw `20261216T042702Z-675df61d`, calculated 100/100 independently, published score commit `52ab1375b5eac685dfc93d2d3121c7bf22852144`, and revalidated Vercel. Its exact-SHA production deployment `dpl_F1dCuwopdJKG9EwXa16hRBYKpXTC` is READY. The live parity API correctly reports `INPUT_DRIFT`: Gen 6's latest market bar is 10:35 versus SSI's 11:25, with FPT prices 48.2 and 48.3. This is live independence proof, not parity.

The 15:05 ICT daily dispatch on 15Dec found prior-day daily bars: Gen 6 deferred and SSI stored raw but skipped older serving. The active daily trigger was therefore moved to 23:30 ICT and published as `EOD finalized bars 23:30 ICT 2026-12-16`; reloading the editor confirmed the cron expression. Tonight's first actual EOD run remains to be verified. If the provider is still late at 23:30, preserve the newer serving and investigate a later source-ready time. No duplicate trigger was added.

On 2026-12-26 the daily trigger got a second time, 18:30 ICT, on the owner's approval (ADR-065). Published version `c77ed511-482c-4875-a03e-b43cfb7cbb24`; version `f6386ec1-46c1-47a9-a254-6752837b9e57` is the one before, with 23:30 only. Nothing else in the graph changed.

On 2026-12-29 the data-check trigger and its request node were added on the owner's approval (ADR-070). Published version `57c1b691-01be-4162-8772-96216a5b4ad6`; version `c77ed511-482c-4875-a03e-b43cfb7cbb24` is the one before, without them. The four other triggers and their nodes are unchanged.

The GitHub key in the credential `GitHub account` expires at 00:00 on 2027-06-02 ICT (header `github-authentication-token-expiration` of a dispatch on 2026-12-29). From then on every dispatch is refused, so no run starts and no check is asked for: put a new key in the credential before that date (E14.13).

## Schedule

| Cadence | Asia/Ho_Chi_Minh schedule | Raw scope |
|---|---|---|
| intraday | Monday-Friday 09:25, 10:25, 11:25, 13:25, 14:25 | current market and flow; slow data from SSI-owned last-known-good |
| daily | Monday-Friday 18:30 and 23:30 | finalized daily market and flow, proprietary/insider (all FHSC pages), BCTC. The 18:30 run (since 2026-12-26, ADR-065) gives the scores of the day about five hours earlier; the 23:30 run replaces it and is the official row of the session |
| weekly | Sunday 07:15 | full slow refresh, including FHSC annual income and cash-flow |
| trade tape | Monday-Friday 09:05, one job until 14:50; snapshots pushed at :22 | SSI V3 `trade.<symbol>` ticks for the 100-symbol universe; aggregates per symbol; embedded into SSI raw releases; production SSI `depth_wall` when the tape is complete (ADR-016/017) |
| data check | Monday-Friday 09:52, 10:52, 11:52, 13:52, 14:52 and 19:18; Tuesday-Saturday 00:18; Sunday 08:07 | none: it reads what the last run stored and tells the owner what is missing (ADR-068/070) |

n8n is the only schedule owner. GitHub production workflows are dispatch-only executors and must not add competing cron schedules. The one cron in `.github/workflows` belongs to the read-only data check: the last net, for when n8n or its key is down.

## Production `main` flow (ADR-018, 2026-12-21)

    n8n trigger (unchanged: cadence + engine=both)
      -> unified_raw_gen6_ssi.yml
         -> job ssi: SSI run collects SSI/Finhay raw R, persists it, calculates
                     independently, publishes the SSI namespace, uploads artifact
                     ssi-raw-release = R (non-blocking for SSI)
         -> job gen6 (needs ssi, if: always()): separate Gen 6 run with raw_release_id=R,
                     Gen 6's own vnstock_quant calculation, publishes the Gen 6 namespace;
                     no R this cycle -> native vnstock collection
         -> each run revalidates Vercel independently
         -> same-release parity (Gen 6 vs SSI legacy view) is non-blocking

SSI has no dependency on Gen 6. Gen 6 waits for SSI only to read the same observation; it runs whatever SSI's outcome. Both runs stage their own calculation status and serving files. The n8n graph needs no change.

## Slow BCTC policy

- Weekly collection includes income_statement_annual and cash_flow_annual from FHSC with period=year.
- Since 2026-12-21 (ADR-015) daily also refreshes the five FHSC statement endpoints once per trading day; intraday never calls them.
- They reuse verified SSI-owned last-known-good data.
- Historical annual CFO/net-profit bootstrap is immutable and never refreshed from Gen 6.
- A calculation retry must not recollect BCTC.

## Retry rules

- Gen 6 calculation-only retry: dispatch gen6_e2e_production.yml with the SSI raw_release_id of that cycle (or unified_raw_gen6_ssi.yml with engine=gen6 and raw_release_id). A blank raw_release_id collects natively through vnstock and is a new observation.
- Gen 6 dry run on a branch: dispatch gen6_e2e_production.yml on the branch with publish=false; evidence is uploaded as artifact gen6-dry-run-evidence and nothing is committed.
- SSI calculation-only retry: dispatch ssi_e2e_production.yml with its existing SSI-owned raw_release_id and cadence.
- No parity setting may block SSI publication.
- Never leave SSI raw_release_id blank for an SSI calculation-only retry; blank permits a new collection.
- A stale raw release may be stored for audit but must not overwrite a newer serving market observation, including a later session on the same date. The SSI freshness guard compares `market_signal_date` and `market_snap_time` with the current SSI serving rows.

## Live apply checklist

For subsequent changes to the existing workflow:

1. Open RPjyobbCgj9dcOLM.
2. Export its current definition and preserve credentials/settings.
3. Compare its graph with the reviewed export and preserve dispatch to the unified workflow on `main`.
4. Rebind the existing GitHub credential to the five request nodes.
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
