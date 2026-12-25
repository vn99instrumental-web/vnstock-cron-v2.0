# Gen 6 and SSI production flow

Updated: 2026-12-05. Canonical repository: vn99instrumental-web/vnstock-cron-v2.0.

## Target architecture

    n8n intraday / daily / weekly (one schedule owner)
      -> Gen 6: collect via vnstock -> calculate indicators via vnstock/vnstock_quant -> Gen 6 serving
      -> SSI: collect via SSI + Finhay/FHSC -> independent indicators/scoring -> SSI serving
      -> read-only parity/drift for the same market observation after publication
      -> independent Vercel revalidation

- The n8n export dispatches `.github/workflows/unified_raw_gen6_ssi.yml`. On `main`, merged PR #102 dispatches native Gen 6 and direct SSI as two independent jobs.
- Gen 6 production must collect through `vnstock`; SSI alone owns its direct SSI/Finhay `raw_release_id`.
- Gen 6 remains the one-way specification and test benchmark for SSI indicators, normalization, interpolation, signals and display.
- SSI runs through its own raw store, feature normalization, BCTC formula, scoring, history, and serving code.
- SSI current/post-cutoff raw comes only from SSI and Finhay/FHSC; past-only immutable SSI-owned bootstrap is the narrow exception for historical Gen 6-origin material.
- Neither engine reads the other's features, signals, factors, scores, decisions, ledger, or current serving rows.
- SSI never requires `vnstock` or a successful Gen 6 run. Parity and drift must not block SSI publication.

## Failure and retry

- Invalid raw collection stops calculators from consuming an unverified release.
- Gen 6 calculation failure does not stop SSI dispatch or publication.
- SSI calculation failure does not alter Gen 6 data.
- Parity is evaluated only when both publications represent the same observation, after independent publication.
- SSI calculation retry reuses its verified SSI-owned raw release. A native Gen 6 replay from its own stored input is still pending; a current Gen 6 rerun may collect again.
- Retry must not call providers or republish the other engine.
- Scheduling or Git writer serialization must not create a Gen 6 success dependency for SSI.

## Cadence ownership

| Cadence | Asia/Ho_Chi_Minh schedule | Raw scope |
|---|---|---|
| intraday | Weekdays 09:25, 10:25, 11:25, 13:25, 14:25 | current market/flow; slow endpoints from verified SSI cache |
| daily | Weekdays 15:05 | post-market market/flow and configured daily endpoints |
| weekly | Sunday 07:15 | full slow refresh, including annual FHSC income and cash flow |

n8n is the only scheduler. Production GitHub workflows must not define competing cron schedules.

## BCTC lifecycle

- Past provider raw lives in an immutable SSI-owned history bootstrap.
- Past annual CFO and annual net profit live in immutable BCTC snapshot bctc-20261201-db4f32f7.
- The BCTC snapshot has 100 symbols and 200 metric rows and contains no score, signal, factor, decision, or serving row.
- SSI runtime never rereads Gen 6 after bootstrap creation.
- Weekly collector requests FHSC income_statement_annual and cash_flow_annual with period=year.
- Intraday/daily reuse SSI-owned last-known-good and do not repeat slow calls.
- Non-financial usable quarterly data has priority.
- Financial or quarterly-missing symbols use the newest eligible annual data; provider wins an equal-period tie.
- SSI owns point-in-time selection, normalization, cash-flow signal, profile score, decision, and serving projection.

## Storage boundaries

- SSI-owned provider raw: output/ssi/raw/releases. Gen 6 production must use its own `vnstock` collection/cache provenance.
- SSI historical raw seeds: output/ssi/raw/history-bootstrap and output/ssi/raw/bctc-bootstrap.
- Gen 6 calculated history: output/history/vnstock6 on `main`; screens: output/serving/vnstock6 on branch `serving-gen6`, latest version only (ADR-056).
- SSI calculated history: output/history/ssi-independent on `main`; screens: output/serving/ssi/current on branch `serving-ssi`, latest version only (ADR-056).
- Past SSI display history: output/serving/ssi/history-bootstrap; display-only and excluded from current score/IC.
- Missing provider data stays null/yellow in SSI and never reduces Gen 6 benchmark coverage.

## Current live n8n deviation

Repository workflow tests verify n8n/shared-raw-ssi-fhsc-schedule.json has three triggers and each dispatches only unified_raw_gen6_ssi.yml with engine=both. PR #102 merged the two-job dispatcher; source-boundary CI and Web quality gate passed on head `02be4388`. The live n8n graph and production run remain unverified.

Live connector metadata verifies workflow RPjyobbCgj9dcOLM is active with three triggers, but availableInMCP=false. Its definition cannot currently be read or updated. The observed 2026-12-04 cadence launched separate native Gen 6 and SSI collection runs, but the live graph and independent-source production contract remain unverified.

Update the existing workflow in place when MCP definition access or an authenticated UI session is available. Dispatch the independent Gen 6 and SSI source paths from that one schedule; never activate another scheduler.

## Verification runbook

1. Run python -m scripts.validate_ssi_standalone.
2. Confirm Gen 6 collects through `vnstock` and calculates indicators through `vnstock`/`vnstock_quant`, with its own provenance.
3. Confirm SSI collects through SSI/Finhay and independently calculates indicators, with verified SSI-owned raw provenance.
4. Disable or fail Gen 6 and confirm SSI still collects, calculates, publishes, revalidates, and renders.
5. When both observations match, confirm comparison/gen6-ssi-parity.json reports signal, score, decision, and display differences without blocking SSI publication.
6. Confirm Gen 6 coverage has not decreased.
7. Confirm /today, /ssi, /ssi/today, and /api/dashboard-parity in production.
8. Confirm units, formatting, cash flow, insider, and liquidity wall match the benchmark.
9. Confirm missing SSI data, if any, remains explicit and yellow.

## Historical release boundary and current pending work

PR #100 merged standalone BCTC, PR #101 merged detailed display parity, PR #102 merged independent sources, and PR #103 added observation freshness and input-drift reporting. SSI calculation-only run #34 reused current raw release `20261204T072640Z-0e6a1790`, published SSI-only files, and revalidated Vercel. The live parity API reports `INPUT_DRIFT` because Gen 6 snap `13:35` and SSI snap `14:25` are different observations. A Gen 6-off test, n8n graph inspection, matching-observation parity, and signed-in UI verification remain pending. See the current pending-task file.

See docs/SHARED_RAW_SSI_FHSC_CONTRACT.md, docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md, and docs/SSI_STANDALONE_PENDING_TASKS_20261125.md.