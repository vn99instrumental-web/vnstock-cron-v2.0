# SSI and Gen 6 production flow

Updated: 2026-12-29, checked against the workflows on `main`, the live n8n graph and the runs of that day. Canonical repository: vn99instrumental-web/vnstock-cron-v2.0.

What the engines may and may not share is ruled by [GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md](GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md). This file describes how one run works.

## One run, end to end

    n8n RPjyobbCgj9dcOLM (the only scheduler)
      -> unified_raw_gen6_ssi.yml, engine=both
         1. job ssi  -> ssi_e2e_production.yml
              collect once from SSI + Finhay (FHSC) -> immutable raw release R on main
              -> SSI features, indicators (scripts/ssi_quant), four profiles
              -> ledger on main + screens on serving-ssi, in one push
         2. job gen6 (after ssi, whatever its outcome) -> gen6_e2e_production.yml
              calculate on the same R with vnstock_quant, three profiles
              (no R this cycle -> native vnstock collection, labelled native)
              -> compare with SSI, append one line to the parity ledger
              -> ledger on main + screens on serving-gen6, in one push
         3. when the parent ends -> ssi_data_check.yml and pipeline_failure_alert.yml
      -> the dashboard reads the newest commit of each branch within about 15 seconds

- **SSI never waits for Gen 6.** Gen 6 waits for SSI only to read the same observation (ADR-018). All six parent runs that failed between 2026-12-17 and 2026-12-29 failed in Gen 6; SSI finished and published in each of them.
- **Each engine calculates with its own code.** Gen 6 reads the raw release of SSI and nothing else of SSI. The SSI calculation reads nothing of Gen 6.
- **The comparison only reports** (ADR-022, ADR-072). It covers every number both engines publish, 165 per symbol, from the list in `config/gen6_ssi_parity.json`, and holds back no publication.

## Schedule (Asia/Ho_Chi_Minh)

| What | When | What it does |
|---|---|---|
| Trade tape | Mon-Fri 09:05, until 14:50 | `ssi_trade_tape.yml` records the SSI V3 ticks and pushes a snapshot three minutes before each intraday run |
| Intraday | Mon-Fri 09:25, 10:25, 11:25, 13:25, 14:25 | current market and flow; slow data from the last verified SSI release |
| Daily | Mon-Fri 18:30 and 23:30 | closing bars, foreign and proprietary flow, insider deals, financial statements. The 23:30 run replaces the 18:30 numbers and is the official row of the session (ADR-065) |
| Weekly | Sunday 07:15 | full slow refresh. It does not rewrite a closed session (ADR-043) |
| Data check | 2-3 minutes after the data of each run is due | read-only count of symbols and sessions; what is missing goes into one GitHub issue (ADR-068, ADR-070) |

n8n owns the schedule; the exact times are in `n8n/shared-raw-ssi-fhsc-schedule.json` and explained in [n8n/README.md](../n8n/README.md). Production workflows define no cron of their own. The one cron in `.github/workflows` belongs to the data check, as the last net for when n8n is down.

## Where things are stored

| Data | Place |
|---|---|
| SSI provider raw, immutable | `output/ssi/raw/releases` on `main` |
| Trade tape | `output/ssi/raw/trade-tape` on `main` |
| Past-only seeds, copied once from Gen 6, never refreshed | `output/ssi/raw/history-bootstrap`, `output/ssi/raw/bctc-bootstrap`, `output/serving/ssi/history-bootstrap` (display only) on `main` |
| SSI ledger | `output/history/ssi-independent` on `main` |
| Gen 6 ledger, including the parity ledger | `output/history/vnstock6` on `main` |
| Screens, newest version only (ADR-056) | `output/serving/ssi/current` on branch `serving-ssi`, `output/serving/vnstock6` on branch `serving-gen6` |
| One small file per ticker, for AI assistants (ADR-082) | `output/serving/ssi/current/tickers` on branch `serving-ssi`; written last, never read by the web or by a later step |
| Retirement-gate count (ADR-022, information only since ADR-065) | `comparison/gen6-retirement-gate.json` on `main` |

## Financial statements

- The daily and weekly runs refresh the five FHSC statement endpoints (ADR-015); intraday runs reuse the last verified SSI data and make no slow call. A deadline keeps the daily refresh from running into market hours (ADR-021).
- Gen 6 calculates its ratios with `vnstock_quant` in its own native refresh, daily since ADR-019. On a shared raw release it reuses them only when the reporting period matches; otherwise they stay null with the reason.
- Usable quarterly data comes first for non-financial companies. Financial companies, and symbols without usable quarterly data, use the newest eligible annual or trailing-twelve-month data; the provider wins a tie. Full contract: rules document, section 4.
- Missing SSI data stays null and yellow. It never removes a Gen 6 value.

## Failure and retry

- Invalid raw stops both calculators from using that release. Raw is saved on `main` before any calculation, so a failed calculation loses no data.
- A Gen 6 failure changes nothing in SSI, and an SSI calculation failure changes nothing in Gen 6. When a parent run fails, `pipeline_failure_alert.yml` opens one issue for the owner; a missing v5.0 trial gets its own issue (ADR-061, ADR-071).
- **SSI again, without collecting:** dispatch `ssi_e2e_production.yml` with the cadence and the existing `raw_release_id`.
- **Gen 6 again on the same numbers, comparison included:** dispatch `gen6_e2e_production.yml` with the cadence and the `raw_release_id` of that cycle. Without the ID it collects natively, which is a new observation.
- Neither retry collects market data again or republishes the other engine. A daily or weekly Gen 6 retry still asks FHSC for new statements first.

## Checks

| Question | Where to look |
|---|---|
| Is SSI free of Gen 6 and vnstock code? | `python -m scripts.validate_ssi_standalone`; CI job `ssi_without_gen6` |
| Is every number behind the scores there? | issue and run summary of `ssi_data_check.yml` |
| Do both engines give the same numbers? | `/vnstock6` on the dashboard, `/api/dashboard-parity`, newest line of `output/history/vnstock6/parity/gen6-ssi-parity.jsonl` |
| Which input did Gen 6 use? | `input_layer` and `raw_release_id` in `output/vnstock6/native-status.json` |
| What is still open? | [docs/build/TASKS.md](build/TASKS.md) |

## History

The flow before ADR-018 (Gen 6 and SSI collecting separately, or a shared raw store outside SSI) is described in [SHARED_RAW_SSI_FHSC_CONTRACT.md](SHARED_RAW_SSI_FHSC_CONTRACT.md) and [SSI_STANDALONE_PENDING_TASKS_20261125.md](SSI_STANDALONE_PENDING_TASKS_20261125.md). Both are records, not instructions.
