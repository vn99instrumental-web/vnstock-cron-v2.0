# Canonical rules - Gen 6 anchor, SSI standalone

Updated: 2026-12-04. The only repository in scope is `vn99instrumental-web/vnstock-cron-v2.0`.

This file is the highest-priority project contract for the parallel Gen 6 and SSI implementations. If an older note, generated artifact, or chat summary conflicts with this file, this file wins.

## 1. One-way benchmark rule

1. Gen 6 continues to run with vnstock, its own cache, calculation, history, and serving namespaces.
2. Gen 6 is the one-way anchor for coverage, endpoint interpretation, display schema, units, indicator definitions, signals, scoring profiles, and decisions.
3. SSI may study Gen 6 source and expected outputs as a specification, then implement the same contract in SSI-owned code.
4. SSI runtime may not import or read Gen 6 features, signals, factors, scores, decisions, ledger, or current serving rows.
5. Never remove, null, downgrade, or select weaker Gen 6 data to force equality.
6. If SSI is missing a benchmark field, SSI remains explicit/null/yellow until its independent implementation supplies it.
7. A parity claim is valid only for the same immutable market observation and raw lineage.

The intended relationship is:

    Gen 6 anchor/specification
             |
             v
    SSI independent implementation

There is no runtime data arrow from Gen 6 calculated artifacts into SSI current calculation.

## 2. Shared raw does not violate independence

Both engines may consume one immutable provider-raw release because the release contains provider observations, not Gen 6 calculations.

Canonical data precedence:

1. SSI direct market data where available.
2. FHSC for approved fallback/endpoints, including fundamentals and order book.
3. SSI-owned last-known-good cache for slow or non-intraday data.
4. Immutable SSI-owned historical bootstrap only for periods before its cutoff.

Both engines must record the same `raw_release_id` and endpoint lineage when a parity comparison is required.

## 3. Collect once, calculate separately

    n8n intraday / daily / weekly
      -> unified_raw_gen6_ssi.yml
         -> collect and persist one immutable provider-raw release
         -> Gen 6 calculation-only
         -> SSI calculation-only, even if Gen 6 failed
         -> separate serving namespaces
         -> parity quality gate
         -> independent Vercel revalidation

Operational rules:

- n8n owns cadence. Production GitHub workflows are dispatch-only executors.
- Gen 6 runs first to serialize Git writers, not because SSI consumes Gen 6 output.
- SSI must still dispatch when Gen 6 calculation fails.
- Each calculator can fail, retry, and publish independently.
- Every retry passes the same `raw_release_id`; blank release IDs are forbidden for calculation retries.
- A valid release is never recollected merely because a calculation or publication failed.

## 4. Historical bootstrap is one-time only

Historical copy solves a starting-history gap. It is not a runtime fallback.

### Provider-raw history

- Manual tool: `scripts/migrate_ssi_history_bootstrap.py`.
- Destination: `output/ssi/raw/history-bootstrap`.
- Past-only, immutable, SSI-owned, `runtime_gen6_dependency=false`.
- Scheduled/runtime code may not invoke the migration.

### Display history

- Manual tool: `scripts/migrate_ssi_serving_history_bootstrap.py`.
- Destination: `output/serving/ssi/history-bootstrap`.
- Display-only and excluded from current scoring and SSI IC.
- Runtime verifies path, manifest, hash, bytes, row count, and cutoff.
- Native SSI history overrides duplicate symbol/date bootstrap rows.

### Annual BCTC seed

- Manual tool: `scripts/migrate_ssi_bctc_history_bootstrap.py`.
- Snapshot: `output/ssi/raw/bctc-bootstrap/bctc-20261201-db4f32f7`.
- Cutoff: 2026-12-01.
- Contents: annual operating cash flow and annual net profit for 100 symbols.
- Forbidden contents: score, signal, factor, decision, recommendation, IC, or serving row.
- The seed is never refreshed from Gen 6.

Copy once means exactly once. Future BCTC updates come from direct FHSC raw stored by SSI.

## 5. SSI BCTC contract

Cadence:

- weekly: refresh balance sheet, quarterly statements, `income_statement_annual`, and `cash_flow_annual`;
- annual endpoints use FHSC with `period=year`;
- intraday/daily: no repeated slow annual calls; reuse SSI-owned last-known-good data;
- an endpoint error does not erase the previous valid observation.

Point-in-time precedence:

1. Reject statements after the scoring date.
2. Prefer usable non-financial quarterly data.
3. For financial or quarterly-missing symbols, choose the newest eligible annual candidate.
4. Direct provider annual data wins an equal-period tie over the historical seed.
5. Record source, period, basis, seed ID/use, eligibility, and fallback reason.

SSI owns aliases, signs, units, periods, ratios, EMA/BCTC normalization, cash-flow quality, signal mapping, factor aggregation, profile weights, scores, decisions, and serving projection.

## 6. Display and evidence parity

Parity is not limited to the final score.

The mandatory contract includes:

- all 17 signal values;
- trade and hold scores;
- decisions and BUY sets;
- prices, units, entry/stop/target, and technical/fundamental display metrics;
- CFO, CFO/LNST, and BCTC period;
- insider buy/sell/unclassified counts and as-of date;
- current observed Bid/Ask;
- scored liquidity-wall prices, volumes, ratios, multiples, denominator, and status.

Observed order book and scored wall are different concepts:

- `order_book_*` is the current observed Bid/Ask and may be displayed even when scoring is impossible.
- `depth_*` is the wall bundle actually used for scoring.
- When average trade size or another atomic input is missing, `s_depth_wall` and scored `depth_*` fields stay null.
- The status must explain the missing input, for example `missing_trade_size`; the UI highlights the excluded indicator.
- Raw order-book rows remain in SSI raw storage. Projection rules must not destroy provider evidence.

The Python publication gate and Vercel `/api/dashboard-parity` must compare these detail fields. Different provenance labels are allowed where independence requires them; displayed values and scoring semantics must match the Gen 6 anchor.

## 7. Storage boundaries

- shared provider raw: `output/ssi/raw/releases`;
- SSI raw history: `output/ssi/raw/history-bootstrap`;
- SSI annual seed: `output/ssi/raw/bctc-bootstrap`;
- Gen 6 calculated history/serving: `output/history/vnstock6`, `output/serving/vnstock6`;
- SSI calculated history/serving: `output/history/ssi-independent`, `output/serving/ssi`;
- SSI past display rows: `output/serving/ssi/history-bootstrap`.

Current SSI calculation must not cross into a Gen 6 calculated namespace.

## 8. n8n contract

Canonical export: `n8n/shared-raw-ssi-fhsc-schedule.json`.

- It contains exactly three schedule triggers.
- Every trigger dispatches only `.github/workflows/unified_raw_gen6_ssi.yml` with `engine=both`.
- Update live workflow `RPjyobbCgj9dcOLM` in place and preserve its GitHub credential.
- Never create a second active scheduler.
- `n8n/parallel-gen6-ssi-schedule.json` is legacy and must remain inactive.

The live workflow is active but `availableInMCP=false`. Observed executions still dispatch separate Gen 6 native and SSI collect runs, so live collect-once behavior is not certified.

## 9. Verified evidence

Production foundation:

- PR #100 merge: `060551f86566e8032cb856469e479bc162fb66b2`;
- raw release: `20261204T042630Z-3df5fdba`;
- Gen 6 calculation-only run `47271277425`: success;
- SSI calculation-only run `47271673482`: success;
- 100 symbols/profile and BUY 40/68/43 for both engines;
- Vercel deployment for `b1e2aabfe`: completed;
- live parity API: HTTP 200 PASS under the deployed contract.

Current detailed-parity candidate:

- feature version `ssi-raw-features-3.3.1`;
- calculation version `2.4.1`;
- standalone boundary: PASS;
- detailed local parity: PASS on the same raw release;
- 47 focused and 204 full Python tests: PASS;
- ESLint, TypeScript typecheck, and Next.js production build: PASS.

## 10. Acceptance gates

SSI may be called standalone and production-parity only when all are true:

- SSI runs with Gen 6 disabled or failed.
- Runtime and scheduled SSI code do not invoke migrations or read Gen 6 calculated namespaces.
- Gen 6 coverage is unchanged or better.
- BCTC point-in-time selection and provenance are valid.
- All three SSI profiles use the same schema, units, and formatting as their Gen 6 anchors.
- Exact signal, score, decision, BUY-set, and detailed display parity pass for the same raw observation.
- Production `/api/dashboard-parity` passes after deployment.
- A signed-in visual check confirms the protected dashboard routes when an authenticated session is available.
- Live n8n collect-once behavior is inspected and matches the canonical workflow.

Do not declare the n8n portion complete while `RPjyobbCgj9dcOLM` remains unavailable to the connector or still fans out into separate collectors.
