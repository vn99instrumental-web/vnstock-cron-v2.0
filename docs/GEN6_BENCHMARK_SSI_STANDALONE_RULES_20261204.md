# Canonical rules - Gen 6 benchmark, SSI standalone

Updated: 2026-12-04. The only repository in scope is vn99instrumental-web/vnstock-cron-v2.0.

This document is the highest-priority project contract for the Gen 6 and SSI architecture. When an older document or generated artifact conflicts with it, this document wins.

## 1. Non-negotiable invariants

1. Gen 6 continues to run with vnstock and its own cache, calculation, history, and serving namespaces.
2. Gen 6 is the one-way benchmark for data coverage, display schema and units, indicator definitions, signals, scoring, and decisions.
3. Never remove, null, downgrade, or select a weaker Gen 6 artifact just to make SSI appear equal.
4. SSI is end-to-end standalone. Turning off or failing Gen 6 must not stop SSI collection, normalization, calculation, publication, revalidation, or dashboard access.
5. Both engines may consume the same immutable provider-raw release. Shared provider raw is not a Gen 6 dependency.
6. Current calculations stay separate. Neither engine may read the other's features, signals, factors, scores, decisions, ledger, or current serving rows.
7. Missing SSI data remains explicit and yellow-highlighted until independently supplied. It never causes Gen 6 data to be removed.
8. Calculation retries reuse the stored raw_release_id. They do not rerun slow SSI/FHSC collection when the release is valid.
9. A production parity claim requires live data, schema, format, units, signals, scores, and decisions to match without reducing Gen 6 coverage.

## 2. Historical migration is one-time only

Historical bootstrap solves a starting-history gap; it is not a runtime fallback to Gen 6.

### Provider-raw history

scripts/migrate_ssi_history_bootstrap.py may be run manually once for provider observations before its cutoff.

- Destination: output/ssi/raw/history-bootstrap.
- The manifest is immutable, historical-only, and runtime_gen6_dependency=false.
- SSI runtime reads only its copied namespace.
- Scheduled workflows, collectors, scorers, and serving adapters may not invoke the migration.
- Post-cutoff data comes from direct SSI/FHSC collection.

### Dashboard display history

scripts/migrate_ssi_serving_history_bootstrap.py copies past display rows once into output/serving/ssi/history-bootstrap.

- These rows are display history only.
- They do not participate in current SSI scoring or IC.
- The web adapter verifies manifest, hash, compressed bytes, row count, and cutoff.
- Native SSI history overrides any same-symbol/date bootstrap row.
- Production PR #99 merged this boundary at 48de06a5c482a5947bec568eb308d146008e3a02.

### Annual BCTC history seed

scripts/migrate_ssi_bctc_history_bootstrap.py creates the annual BCTC seed once.

- Snapshot: output/ssi/raw/bctc-bootstrap/bctc-20261201-db4f32f7.
- Cutoff: 2026-12-01.
- Contents: annual operating cash flow and annual net profit for 100 symbols, 200 metric rows.
- Excluded contents: score, signal, factor, decision, IC, recommendation, and serving row.
- source_scores_copied=false and runtime_gen6_dependency=false.
- The snapshot is immutable; an attempt to replace it with a different ID is rejected.
- Runtime verifies pointer, namespace, symlink boundary, manifest, hash, compressed/uncompressed size, record count, unique symbols, metric fields, periods, cutoff, observed time, units, and finite values.
- Scheduled/runtime files are forbidden from calling this migration tool.

Copy once means exactly once. Updating cash flow does not reread Gen 6. Future updates come from FHSC and are persisted in the SSI raw namespace.

## 3. Canonical runtime flow

    n8n intraday / daily / weekly
      -> unified_raw_gen6_ssi: collect and persist exactly one provider-raw release
      -> Gen 6 calculation-only: Gen 6 cache and serving
      -> SSI calculation-only: SSI features, score, history, and serving
      -> parity quality gate when both publications for the same observation exist
      -> independent Vercel revalidation

Operational rules:

- n8n owns cadence; production GitHub workflows are dispatch-only executors.
- The unified collector uses SSI first and approved FHSC fallback/endpoints, then writes one immutable release.
- Gen 6 runs first to reduce publication conflicts.
- SSI is dispatched even when Gen 6 fails.
- Parity is a quality gate, not an SSI calculation dependency.
- A retry receives the same raw_release_id.
- vnstock6_native_candidate.yml remains manual-only so a code/docs merge does not recollect.
- The two engines publish to separate serving namespaces and handle failures independently.

## 4. SSI BCTC collection contract

### Cadence

- Weekly refreshes balance sheet, quarterly income/cash flow, and the slow annual income_statement_annual and cash_flow_annual endpoints.
- Annual endpoints use FHSC with period=year.
- Intraday and daily do not repeat slow annual calls; they use SSI-owned last-known-good data.
- An endpoint/symbol error does not erase the previous valid observation.
- Repair retries use the SSI collector and persist new SSI raw; they do not read Gen 6 calculated artifacts.

### Raw envelope

Every response records source, endpoint, symbol, parameters, fetched_at, status, rows, row count, and content hash in the immutable release. Selection must remain traceable to the exact stored observation.

### Point-in-time and precedence

At a scoring date:

1. Reject a statement whose period or observation is after the scoring date.
2. Keep usable non-financial quarterly data as first priority.
3. For a financial symbol or missing unusable quarterly data, compare eligible annual candidates.
4. Select the newest annual period.
5. FHSC provider annual data wins an equal-period tie over historical bootstrap.
6. The BCTC seed is past-only and disappears naturally as provider annual history becomes newer.
7. Record source, period, basis, bootstrap ID/use, scoring eligibility, and fallback reason.

### Independent calculation

SSI owns alias, sign, unit, period normalization, cash-flow quality formula, signal mapping, factor aggregation, profile weights, score, decision, and serving projection. Gen 6 may be read as a specification and expected-output benchmark during tests, but its runtime modules and calculated artifacts are not imported by SSI.

## 5. n8n contract

The canonical repository export is n8n/shared-raw-ssi-fhsc-schedule.json.

- It contains three schedule triggers.
- Every trigger dispatches only .github/workflows/unified_raw_gen6_ssi.yml with engine=both.
- It must replace the existing live workflow in place and preserve the existing GitHub credential.
- Never activate a duplicate scheduler.
- n8n/parallel-gen6-ssi-schedule.json is legacy and must remain inactive.

Live workflow RPjyobbCgj9dcOLM is currently active with three triggers, but availableInMCP=false. Until its definition can be inspected/applied through MCP or an authenticated UI session, live collect-once behavior is not certified.

## 6. Verified evidence on 2026-12-04

### Production benchmark

- Raw release: 20261203T072638Z-8c664685.
- Gen 6: 100 symbols/profile, 300 rows, zero failed symbols.
- Gen 6 BUY 4.17/4.18/4.19: 38/68/45.
- Per-profile coverage: cash-flow 100/100, insider 74/100, liquidity wall 83/100.
- PR #97 restored Gen 6; PR #98 deployed and passed production Vercel/web gates.

### Local standalone SSI candidate

The candidate reused the same stored raw release and made no provider call.

- BCTC audit passes with zero cash-flow core mismatch.
- Bootstrap used: 36 symbols.
- Root causes: 31 financial-policy and 10 raw-unavailable, with 5-symbol overlap.
- Exact parity: 100 symbols x 3 profiles; zero signal, score, decision, or display mismatches.
- SSI BUY 4.17/4.18/4.19: 38/68/45.
- Focused tests: 53/53 passed.
- Broad regression: 115/115 passed.
- Python compilation and standalone validator passed.
- Security review found no supported secret, authentication, authorization, or external API exposure issue.

This evidence is local. It does not become a production parity claim until merge, calculation-only publication, production Vercel deployment/revalidation, live API parity, and UI parity all pass.

## 7. Acceptance gates

SSI may be called standalone and production-parity only when all are true:

- python -m scripts.validate_ssi_standalone passes.
- Scheduled/runtime SSI code does not invoke migration or read a Gen 6 namespace.
- SSI can collect, calculate, publish, and render while Gen 6 is disabled or failed.
- Gen 6 benchmark coverage is unchanged or better.
- BCTC provenance and point-in-time selection are valid.
- All three scoring profiles use the same dashboard schema, formatting, units, and adapters.
- Exact signal, score, decision, and display gate passes for the same market observation.
- Production /api/dashboard-parity passes.
- Both live dashboard routes are visually and semantically equal where the benchmark has data.
- Live n8n collect-once behavior is inspected and matches the canonical workflow.