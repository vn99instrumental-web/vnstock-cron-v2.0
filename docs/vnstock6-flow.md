# Gen 6 and SSI production flow

Updated: 2026-12-04. Canonical repository: vn99instrumental-web/vnstock-cron-v2.0.

## Architecture

    n8n intraday / daily / weekly
      -> unified_raw_gen6_ssi.yml
         -> one SSI-first/FHSC provider collection
         -> output/ssi/raw/releases/<raw_release_id>
         -> Gen 6 calculation-only and Gen 6 serving
         -> SSI calculation-only and SSI serving
         -> parity gate for the same market observation
         -> independent Vercel revalidation

- The canonical n8n export dispatches only .github/workflows/unified_raw_gen6_ssi.yml.
- The orchestrator persists provider raw once and passes one immutable raw_release_id to both calculators.
- Gen 6 runs first through its vnstock adapter/profile implementation and remains the one-way benchmark.
- SSI runs through its own raw store, feature normalization, BCTC formula, scoring, history, and serving code.
- Shared provider raw does not mean shared calculations.
- Neither engine reads the other's features, signals, factors, scores, decisions, ledger, or current serving rows.
- Gen 6 may still use native vnstock collection for an explicitly manual run without raw_release_id. SSI never requires vnstock or a successful Gen 6 run.

## Failure and retry

- Invalid raw collection stops calculators from consuming an unverified release.
- Gen 6 calculation failure does not stop SSI dispatch or publication.
- SSI calculation failure does not alter Gen 6 data.
- Parity is evaluated only when both publications represent the same observation.
- Retry one calculator with the existing raw_release_id.
- Retry must not call providers or republish the other engine.
- Gen 6 runs first to avoid Git writer conflicts, not because SSI consumes Gen 6 output.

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

- Shared provider raw: output/ssi/raw/releases.
- SSI historical raw seeds: output/ssi/raw/history-bootstrap and output/ssi/raw/bctc-bootstrap.
- Gen 6 calculated history/serving: output/history/vnstock6 and output/serving/vnstock6.
- SSI calculated history/serving: output/history/ssi-independent and output/serving/ssi.
- Past SSI display history: output/serving/ssi/history-bootstrap; display-only and excluded from current score/IC.
- Missing provider data stays null/yellow in SSI and never reduces Gen 6 benchmark coverage.

## Current live n8n deviation

Repository workflow tests verify that n8n/shared-raw-ssi-fhsc-schedule.json has three triggers and each dispatches only unified_raw_gen6_ssi.yml with engine=both.

Live connector metadata verifies workflow RPjyobbCgj9dcOLM is active with three triggers, but availableInMCP=false. Its definition cannot currently be read or updated. A 2026-12-03 execution created Gen 6 and SSI runs almost simultaneously, so live collect-once behavior remains unverified.

Update the existing workflow in place when MCP definition access or an authenticated UI session is available. Never activate another scheduler.

## Verification runbook

1. Run python -m scripts.validate_ssi_standalone.
2. Confirm one unified run creates exactly one immutable raw release.
3. Confirm Gen 6 runs before SSI while SSI still dispatches if Gen 6 fails.
4. Confirm both child calculations record the same raw_release_id.
5. Confirm comparison/gen6-ssi-parity.json reports zero signal, score, decision, and display mismatch.
6. Confirm Gen 6 coverage has not decreased.
7. Confirm /today, /ssi, /ssi/today, and /api/dashboard-parity in production.
8. Confirm units, formatting, cash flow, insider, and liquidity wall match the benchmark.
9. Confirm missing SSI data, if any, remains explicit and yellow.

## Current release boundary

For the standalone BCTC release, reuse raw 20261203T072638Z-8c664685. Do not run another collector. Local calculation-only validation passed 100 symbols x 3 profiles with zero mismatches and BUY 38/68/45, but this is not production proof until merge, publication, Vercel deployment, API parity, and UI parity pass.

See docs/SHARED_RAW_SSI_FHSC_CONTRACT.md, docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md, and docs/SSI_STANDALONE_PENDING_TASKS_20261125.md.