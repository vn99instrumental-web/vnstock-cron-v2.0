# Canonical rules - Gen 6 benchmark, SSI standalone

Updated: 2026-12-29 (ADR-072 list of compared numbers; sections 3, 5 and 7 brought up to the live state). Earlier: 2026-12-26 (ADR-065), 2026-12-22 (ADR-022 same definitions and retirement gate), 2026-12-21 (ADR-018), 2026-12-05. The only repository in scope is vn99instrumental-web/vnstock-cron-v2.0.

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
9. A production parity claim requires live data, schema, format, units, signals, scores, and decisions to match without reducing Gen 6 coverage. **(ADR-022)** Gen 6 calculates insider (90-day window, each deal once and by its result since ADR-073, confirmed-empty neutral) and depth_wall (same-session trade tape) with its own code (`vnstock6_signal_definitions.py`, no SSI import) and declares them in `signal_definitions`. When both engines declare the same definitions, parity compares production with production **and** each engine's legacy view (`legacy_signals`, `score_trade_legacy`, `score_hold_legacy`, `decision_legacy`, `confidence_legacy`, `n_supergroups_aligned_legacy`) with the other's. A row that declares different definitions is compared with SSI's legacy view, as under ADR-017/018.
10. **(ADR-022)** Gen 6 retirement gate: 10 consecutive trading sessions in which every same-release parity measurement has 0 mismatches (signals, scores, decisions, display) on the production basis and the end-of-day run was measured. Every measurement is one append-only line in `output/history/vnstock6/parity/gen6-ssi-parity.jsonl`; `comparison/gen6-retirement-gate.json` reports the count. The gate only reports. The owner made SSI the dashboard default on 2026-12-23 (ADR-037) and decided on 2026-12-26 to keep Gen 6 (ADR-065), so the count now tells whether the engines still agree and no longer leads to stopping one. **(ADR-072)** What a measurement compares is declared once, in `config/gen6_ssi_parity.json`: every number both engines publish, 165 per symbol, with the shared fields that are not results listed beside their reason. The Python measurement and the web read that file; do not copy the list. Each ledger line carries its `scope` (numbers compared, empty, skipped by a condition, not yet listed). A new number published by both engines goes into the list in the same change.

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

## 3. Runtime flow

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
- An SSI calculation retry receives the valid SSI-owned release ID, and a Gen 6 retry the same ID. A native Gen 6 rerun keeps its own provenance and cannot claim to reuse SSI raw.
- `vnstock6_native_candidate.yml` remains manual-only so a code/docs merge does not recollect.

This flow has run in production since 2026-12-21. The step-by-step description, storage paths and retry commands are in [vnstock6-flow.md](vnstock6-flow.md).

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

n8n workflow `RPjyobbCgj9dcOLM` is the only scheduler. Its repository export is `n8n/shared-raw-ssi-fhsc-schedule.json`; schedule, history and apply checklist are in [n8n/README.md](../n8n/README.md).

- It contains five schedule triggers: intraday, daily, weekly, trade tape and data check.
- The three cadence triggers dispatch .github/workflows/unified_raw_gen6_ssi.yml with engine=both, which starts the two engines as separate runs without making SSI depend on Gen 6.
- Change the live workflow in place, only with the owner's approval, preserving the existing GitHub credential, and update the export in the same change.
- Never activate a duplicate scheduler.
- n8n/parallel-gen6-ssi-schedule.json is legacy and must remain inactive.

Read live on 2026-12-29 at 23:17 ICT: active, five of five triggers activated, published version `57c1b691-01be-4162-8772-96216a5b4ad6`, clocks and request bodies equal to the export.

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

These numbers describe the earlier local candidate before PR #100 merged. PR #100, PR #101 and PR #102 later merged; PR #101 recorded a comparable production observation with raw `20261204T042630Z-3df5fdba` and live API PASS before its expanded display fix. The live evidence for the present flow is in section 7.

## 7. Acceptance gates

SSI may be called standalone and production-parity only while all are true. The gates apply to every later change; the last column is what was seen on 2026-12-29.

| Gate | Evidence on 2026-12-29 |
|---|---|
| `python -m scripts.validate_ssi_standalone` passes: no `vnstock` import, no Gen 6 namespace, no migration tool in runtime files | Passed on 50 runtime files, release `20261229T113100Z-4d5c05a7` |
| A production SSI run records direct SSI/Finhay or SSI-owned past bootstrap provenance and independently calculated values | Raw manifest: `calculated_fields` empty, `gen6_dependency` false, `vnstock_dependency` false |
| **(ADR-018)** A production Gen 6 run records its input layer and raw release, and calculates with its own `vnstock_quant`/profile code. It reads the shared SSI raw release of the cycle, or collects natively when there is none | `output/vnstock6/native-status.json`: `shared_provider_raw`, the same release |
| Disabling or failing Gen 6 leaves SSI collection, calculation, publication and dashboard access successful | [Run 48726899193](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48726899193) with the Gen 6 workflow disabled (2026-12-11); six parent runs from 17 to 29/12 in which Gen 6 failed and SSI published; CI job `ssi_without_gen6` on every change |
| Parity and drift reporting never blocks a publication | The measurement runs in the Gen 6 workflow only, with `continue-on-error` |
| Gen 6 benchmark coverage is unchanged or better | 100/100 symbols with all 17 signals at the 18:30 run (2026-12-04: insider 74, liquidity wall 83) |
| Statement provenance and point-in-time selection are valid | 21 statement and valuation numbers, reporting periods included, are part of every comparison |
| The post-publication comparison passes for the same market observation | [Run 52561622306](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/52561622306), 23:27 ICT, on release `20261229T113100Z-4d5c05a7`: PASS, 165 numbers per symbol, 100 symbols × 3 versions, 55,508 comparisons, 0 mismatches; 6 clean sessions in a row since 22/12 |
| Production `/api/dashboard-parity` passes | Checked at 23:28 ICT: PASS, 165 numbers, 100 symbols, three versions, 0 mismatches; no runtime error in 24 hours |
| v4.17, v4.18 and v4.19 use one dashboard schema, formatting and units in both engines, and both routes show the same thing where the benchmark has data. v5.0 has no Gen 6 counterpart and a look of its own (ADR-067) | The API compares the rows both dashboards load. Screens were last compared signed in on 2026-12-23 (E9.36) |
| The live n8n workflow is inspected in place and starts both engines from one schedule, without requiring a Gen 6 success for SSI | Read on 2026-12-29 at 23:17 ICT, equal to the export (section 5) |
