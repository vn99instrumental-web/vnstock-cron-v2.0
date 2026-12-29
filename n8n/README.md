# n8n schedule - one owner, two independent engines

Updated: 2026-12-29.

## Repository export

- Existing live workflow ID: RPjyobbCgj9dcOLM.
- Repository export: n8n/shared-raw-ssi-fhsc-schedule.json. It dispatches one GitHub orchestrator, which starts the SSI run and then a separate Gen 6 run (ADR-018).
- The export has five Schedule Trigger nodes: three cadences for the unified orchestrator, one trade-tape trigger and one data-check trigger.
- The trade-tape trigger dispatches .github/workflows/ssi_trade_tape.yml (SSI V3 tick collector; production `depth_wall` input since ADR-017) once per weekday at 09:05 ICT; the job collects until 14:50 ICT (cap 345 minutes) and commits `output/ssi/raw/trade-tape/<date>/` to `main`. While collecting it also pushes immutable snapshots `snapshots/<HHMM>.jsonl` at 09:22, 10:22, 11:22, 13:22 and 14:22 (workflow input `snapshot_slots`, default used because n8n does not send it), three minutes before each intraday run, so the SSI intraday release can embed a same-session tape observation (ADR-016). No n8n change is needed for this.
- The data-check trigger (ADR-070) dispatches .github/workflows/ssi_data_check.yml, the read-only check of ADR-068, two or three minutes after the data of each run is due (`late_minutes` in `config/ssi_data_check.json`). It sends no inputs. A run GitHub forgot ends nowhere, so nothing else finds it in time. When a run time changes, change its check time in the same edit: `tests/test_ssi_data_check.py` fails when they do not match.
- Every cadence trigger dispatches .github/workflows/unified_raw_gen6_ssi.yml with engine=both and the matching cadence. SSI collects from SSI/Finhay; Gen 6 then calculates on the raw release SSI stored, and collects natively through vnstock only when there is none.
- Preserve the existing n8n GitHub credential when updating nodes.
- Inspect the existing live graph and update it in place only if it differs from the reviewed export. Never activate a second scheduled workflow.
- n8n/parallel-gen6-ssi-schedule.json is a legacy alternative and must remain inactive to avoid duplicate schedule ownership.

## Current live status

Read on 2026-12-29 at 23:17 ICT: workflow active, five of five triggers activated, ten nodes, published version `57c1b691-01be-4162-8772-96216a5b4ad6`. All clocks and request bodies equal `n8n/shared-raw-ssi-fhsc-schedule.json`.

The GitHub key in the credential `GitHub account` expires at 00:00 on 2027-06-02 ICT (header `github-authentication-token-expiration` of a dispatch on 2026-12-29). From then on every dispatch is refused, so no run starts and no check is asked for: put a new key in the credential before that date (E14.13).

### Versions of the live workflow

| Date | Published version | What changed | Commit with this export |
|---|---|---|---|
| 2026-12-29 | `57c1b691-01be-4162-8772-96216a5b4ad6` | data-check trigger and its request node (ADR-070). The four other triggers and their nodes are unchanged | `88b7095bf` |
| 2026-12-26 | `c77ed511-482c-4875-a03e-b43cfb7cbb24` | the daily trigger got a second time, 18:30 (ADR-065) | `274934fba` |
| before 2026-12-26 | `f6386ec1-46c1-47a9-a254-6752837b9e57` | daily at 23:30 only, trade-tape trigger at 09:05 (since 2026-12-21) | `f00ee44c7` |
| 2026-12-16 | `EOD finalized bars 23:30 ICT 2026-12-16` | daily moved from 15:05 to 23:30: at 15:05 on 15/12 the provider still returned the bars of the session before | |
| 2026-12-16 | `Independent Gen6 SSI dispatch 2026-12-16` | the three request URLs moved in place from `shared_raw_ssi_fhsc.yml` to `unified_raw_gen6_ssi.yml`, same credential and bodies | |

**To undo a change, use the export in Git, not n8n's own history.** n8n keeps no older version of this workflow: on 2026-12-29 its history listed only the current one, and asking for `c77ed511…` answered "not found … may have been pruned". So:

1. Read the older export: `git show 274934fba:n8n/shared-raw-ssi-fhsc-schedule.json`.
2. In the live workflow, set the triggers and request nodes back to what that file shows. To stop only the data check, disable the node `Data check ICT`: no scoring run depends on it.
3. Keep the credential `GitHub account` on every request node, publish, and check that every remaining trigger is active.
4. Commit the export that is live again, and add a row to the table above.

## Schedule

| Cadence | Asia/Ho_Chi_Minh schedule | Raw scope |
|---|---|---|
| intraday | Monday-Friday 09:25, 10:25, 11:25, 13:25, 14:25 | current market and flow; slow data from SSI-owned last-known-good |
| daily | Monday-Friday 18:30 and 23:30 | finalized daily market and flow, proprietary/insider (all FHSC pages), BCTC. The 18:30 run (since 2026-12-26, ADR-065) gives the scores of the day about five hours earlier; the 23:30 run replaces it and is the official row of the session |
| weekly | Sunday 07:15 | full slow refresh, including FHSC annual income and cash-flow |
| trade tape | Monday-Friday 09:05, one job until 14:50; snapshots pushed at :22 | SSI V3 `trade.<symbol>` ticks for the 100-symbol universe; aggregates per symbol; embedded into SSI raw releases; production SSI `depth_wall` when the tape is complete (ADR-016/017) |
| data check | Monday-Friday 09:52, 10:52, 11:52, 13:52, 14:52 and 19:18; Tuesday-Saturday 00:18; Sunday 08:07 | none: it reads what the last run stored and tells the owner what is missing (ADR-068/070) |

n8n is the only schedule owner. GitHub production workflows are dispatch-only executors and must not add competing cron schedules. The only crons in `.github/workflows` belong to the read-only data check (10:05 and 19:25 ICT, Monday-Friday): the last net, for when n8n or its key is down.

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
         -> same-release comparison of 165 numbers per symbol (ADR-072), non-blocking

SSI has no dependency on Gen 6. Gen 6 waits for SSI only to read the same observation; it runs whatever SSI's outcome. Both runs stage their own calculation status and serving files. The n8n graph needs no change.

## Slow BCTC policy

- The daily and weekly runs refresh the five FHSC statement endpoints, `period=quarterly` or `period=annual` (ADR-015).
- Intraday never calls them; it reuses verified SSI-owned last-known-good data.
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
8. Watch the first run of the changed trigger: SSI stores a raw release, Gen 6 reports `shared_provider_raw` with the same ID, and the data check ends with nothing missing.
9. Record the new version in the table above and update the export in the same change.

Do not import the canonical file as a second active workflow.

## Evidence that SSI does not need Gen 6

- Six parent runs failed between 2026-12-17 and 2026-12-29: 18/12 23:30, 20/12 07:15, 21/12 09:25 and 10:25, 22/12 21:30 and 24/12 07:28. In all six the Gen 6 job failed, and the SSI job finished and published its scores.
- [SSI run 48726899193](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48726899193) passed on 2026-12-11 with the Gen 6 workflow disabled.
- CI job `ssi_without_gen6` repeats the test on every change of the pipeline.
