# Canonical rules - Gen 6 benchmark, SSI standalone

Updated: 2026-12-22 (ADR-022 same definitions and retirement gate). Earlier: 2026-12-21 (ADR-018), 2026-12-05. The only repository in scope is vn99instrumental-web/vnstock-cron-v2.0.

This document is the highest-priority project contract for the Gen 6 and SSI architecture. When an older document or generated artifact conflicts with it, this document wins.

## 1. Non-negotiable invariants

1. **(ADR-018)** Gen 6 calculates every indicator, signal, score, and decision through its own `vnstock_quant`/profile code and keeps its own cache, calculation, history, and serving namespaces. Its input for each cycle is the SSI-owned raw release of that same cycle (shared SSI + Finhay observation, read through `vnstock6_raw_adapter`). Only when SSI produced no raw release does Gen 6 collect natively through `vnstock`, labelled native.
2. Gen 6 is the one-way benchmark for data coverage, display schema and units, indicator definitions, signals, scoring, and decisions.
3. Never remove, null, or downgrade a Gen 6 value to make SSI appear equal. **(ADR-018)** The Gen 6 dashboard serves the newest batch sharing SSI's observation, then the newest native batch only if the day has no shared batch; recency beats indicator coverage, and gaps stay visible as nulls.
4. SSI is end-to-end standalone. Turning off or failing Gen 6 must not stop SSI collection, normalization, calculation, publication, revalidation, or dashboard access. A parity or drift check must not gate SSI publication.
5. SSI collects current and post-cutoff provider data directly from SSI and Finhay (FHSC). It may use verified SSI-owned last-known-good provider raw. **(ADR-018)** SSI is the only collector; Gen 6 may read that persisted raw release but never SSI's features, signals, scores, decisions, or serving rows, and SSI never reads anything of Gen 6. The two engines run as separate workflow runs.
6. Current calculations stay separate. SSI uses Gen 6 indicator definitions, normalization, interpolation rules where applicable, and expected outputs only as a specification and offline test benchmark. SSI implements the formulas itself and must not import or read Gen 6 runtime modules, features, signals, factors, scores, decisions, ledger, or current serving rows.
7. Missing SSI data remains explicit and yellow-highlighted until independently supplied. It never causes Gen 6 data to be removed.
8. SSI calculation retries reuse the stored SSI `raw_release_id`. **(ADR-018)** A Gen 6 retry on the same `raw_release_id` is a true calculation-only replay. A native Gen 6 rerun collects again and is labelled as a new observation.
9. A production parity claim requires live data, schema, format, units, signals, scores, and decisions to match without reducing Gen 6 coverage. **(ADR-022)** Gen 6 calculates insider (90-day window, confirmed-empty neutral) and depth_wall (same-session trade tape) with its own code (`vnstock6_signal_definitions.py`, no SSI import) and declares them in `signal_definitions`. When both engines declare the same definitions, parity compares production with production **and** each engine's legacy view (`legacy_signals`, `score_trade_legacy`, `score_hold_legacy`, `decision_legacy`, `confidence_legacy`, `n_supergroups_aligned_legacy`) with the other's. A row that declares different definitions is compared with SSI's legacy view, as under ADR-017/018.
10. **(ADR-022)** Gen 6 retirement gate: 10 consecutive trading sessions in which every same-release parity measurement has 0 mismatches (signals, scores, decisions, display) on the production basis and the end-of-day run was measured. Every measurement is one append-only line in `output/history/vnstock6/parity/gen6-ssi-parity.jsonl`; `comparison/gen6-retirement-gate.json` reports the count. The gate only reports: switching the dashboard default to SSI and stopping Gen 6 remain owner decisions. **(ADR-072)** What a measurement compares is declared once, in `config/gen6_ssi_parity.json`: every number both engines publish, 165 per symbol, with the shared fields that are not results listed beside their reason. The Python measurement and the web read that file; do not copy the list. Each ledger line carries its `scope` (numbers compared, empty, skipped by a condition, not yet listed). A new number published by both engines goes into the list in the same change.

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

## 3. Target runtime flow and current gap

    n8n intraday / daily / weekly (one schedule owner)
      -> unified_raw_gen6_ssi.yml
         -> job ssi: SSI run = direct SSI + Finhay collection -> persisted raw release R
                     -> SSI indicators/score -> SSI serving (artifact ssi-raw-release = R)
         -> job gen6 (after ssi, always): separate Gen 6 run on raw R
                     -> Gen 6 vnstock_quant indicators/score -> Gen 6 serving
                     (no R this cycle -> native vnstock collection, labelled native)
      -> read-only same-release parity (production vs production + legacy vs legacy, ADR-022), never a publication gate
      -> append to the parity ledger; refresh the retirement-gate count
      -> independent dashboard revalidation

Operational rules:

- n8n owns cadence; production GitHub workflows are dispatch-only executors. There must be no duplicate active scheduler.
- Gen 6 and SSI have separate provider credentials, raw/cache provenance, calculators, and serving namespaces. One may be disabled or fail without suppressing the other.
- SSI direct collection uses SSI first and approved Finhay/FHSC fallback or slow endpoints, then persists an immutable SSI-owned release.
- Parity is an observational quality check after independent publication, never an SSI collection, calculation, or publication prerequisite.
- An SSI calculation retry receives the valid SSI-owned release ID. A Gen 6 native rerun must keep its own provenance and cannot claim to reuse SSI raw.
- `vnstock6_native_candidate.yml` remains manual-only so a code/docs merge does not recollect.

On `main`, `unified_raw_gen6_ssi.yml` dispatches native Gen 6 and direct SSI as separate jobs without a pre-publication parity gate. PR #102 merged at `1a79746b`; source-boundary CI and Web quality gate passed on its head `02be4388`. Do not claim the target is production-verified until live runs prove it.

## 4. SSI BCTC collection contract

### Cadence

- Weekly refreshes balance sheet, quarterly income/cash flow, and the slow annual income_statement_annual and cash_flow_annual endpoints.
- FHSC direct statement requests use `period=quarterly` for quarterly endpoints and `period=annual` for annual endpoints. Raw envelopes retain those exact wire parameters. The live one-symbol probe on 2026-12-08 accepted `annual` and rejected `annual_` despite its misleading 400 message.
- Since 2026-12-21 (ADR-015) the daily cadence (23:30 ICT; since 2026-12-26 also 18:30, ADR-065) also refreshes all five statement endpoints, so a late FHSC filing is picked up within one day. Intraday never requests statements; it uses SSI-owned last-known-good data.
- FHSC insider history is paged (20 rows per page); the collector reads every page and records `provider_pagination`. A provider-confirmed empty answer (`total_pages=0`) is an observation and is never replaced by an older release.
- An endpoint/symbol error does not erase the previous valid observation.
- Source repair may collect and persist new SSI raw. Calculation-only retries reuse an existing verified SSI `raw_release_id`; they do not recollect or read Gen 6 calculated artifacts.

### Raw envelope

Every response records source, endpoint, symbol, parameters, fetched_at, status, rows, row count, and content hash in the immutable release. Selection must remain traceable to the exact stored observation. FHSC quarterly statement rows arrive as wide `year`/`quarter` records; SSI normalizes their observed fields to its line-item contract during calculation without rewriting immutable provider raw.

### Point-in-time and precedence

At a scoring date:

1. Reject a statement whose period or observation is after the scoring date.
2. Keep usable non-financial quarterly data as first priority.
3. For a financial symbol or missing usable quarterly CFO, compare eligible FHSC official annual CFO/profit with a separately labeled TTM pair from four consecutive FHSC quarters in SSI-owned raw. Select the newer reporting period; official annual wins an equal-period tie.
4. Compare the selected FHSC pair with the immutable historical seed by period. The newer period wins; FHSC wins an equal-period tie. Never label quarterly TTM as an official annual statement.
5. The BCTC seed is past-only and disappears naturally as usable provider data becomes newer.
6. Record source, period, basis, bootstrap ID/use, scoring eligibility, and fallback reason.

The one-time weekly release `20261207T025026Z-a7a4b6cf` verified quarterly balance/income/cash flow at 100/100 symbols, while both direct annual endpoints returned HTTP 400 at 100/100 with `period=annual_`. The read-only FHSC probe on 2026-12-08 found the working wire value `annual`; weekly release `20261208T162937Z-d06650ae` then verified both annual endpoints at 100/100 symbols. Historical bootstrap stays eligible only when its reporting period is newer than both the provider annual and provider TTM inputs.

### Independent calculation

SSI owns alias, sign, unit, period normalization, interpolation when needed, technical indicators, cash-flow quality formula, signal mapping, factor aggregation, profile weights, score, decision, and serving projection. Gen 6 may be read as a specification and expected-output benchmark during tests, but its runtime modules and calculated artifacts are not imported by SSI.

## 5. n8n contract

The repository export is n8n/shared-raw-ssi-fhsc-schedule.json. It dispatches the unified workflow; whether that workflow uses shared raw or independent jobs depends on the deployed GitHub commit. Its live graph still requires inspection.

- It contains three schedule triggers.
- Every trigger dispatches .github/workflows/unified_raw_gen6_ssi.yml with engine=both. On `main`, that workflow dispatches the two independent engine paths without making SSI depend on Gen 6.
- Inspect the existing live workflow in place; revise its graph only if it differs from the repository export, preserving the existing GitHub credential.
- Never activate a duplicate scheduler.
- n8n/parallel-gen6-ssi-schedule.json is legacy and must remain inactive.

Live workflow RPjyobbCgj9dcOLM is currently active with three triggers, but availableInMCP=false. Until its definition can be inspected and revised through MCP or an authenticated UI session, the independent-source target cannot be certified live.

## 6. Historical evidence recorded on 2026-12-04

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

These numbers describe the earlier local candidate before PR #100 merged. PR #100, PR #101 and PR #102 later merged; PR #101 recorded a comparable production observation with raw `20261204T042630Z-3df5fdba` and live API PASS before its expanded display fix. None of that proves the clarified independent-source target; its live acceptance gates remain pending.

## 7. Acceptance gates

SSI may be called standalone and production-parity only when all are true:

- python -m scripts.validate_ssi_standalone passes.
- A production Gen 6 run records `vnstock` collection and `vnstock`/`vnstock_quant` calculation provenance and does not consume the SSI/Finhay raw release.
- A production SSI run records direct SSI/Finhay or SSI-owned past bootstrap provenance and independently calculated indicator/formula values.
- Disabling or failing Gen 6 leaves SSI collection, calculation, publication, revalidation, and dashboard access successful; parity/drift reporting remains non-blocking.
- Scheduled/runtime SSI code does not invoke migration or read a Gen 6 namespace.
- SSI can collect, calculate, publish, and render while Gen 6 is disabled or failed.
- Gen 6 benchmark coverage is unchanged or better.
- BCTC provenance and point-in-time selection are valid.
- All three scoring profiles use the same dashboard schema, formatting, units, and adapters.
- The post-publication exact signal, score, decision, and display report passes for the same market observation.
- Production /api/dashboard-parity passes.
- Both live dashboard routes are visually and semantically equal where the benchmark has data.
- The live n8n workflow is inspected in place and dispatches both independent engine paths from one schedule without requiring a Gen 6 success for SSI.
