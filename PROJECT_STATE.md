# Project state - Gen 6 benchmark, SSI standalone

Updated: 2026-12-05. Canonical repository: vn99instrumental-web/vnstock-cron-v2.0. Local `main`: `dc3a010`.

Read docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md first. It is the canonical architecture contract.

## Current decision and status (2026-12-05)

Gen 6 and SSI must have independent collection, calculation, cache/history, and serving paths. Gen 6 collects indicator inputs through the `vnstock` Gen 6 library and calculates indicators through `vnstock`/`vnstock_quant`. SSI collects current and post-cutoff data directly from SSI and Finhay (FHSC), then independently implements the Gen 6 indicator definitions, normalization, and interpolation where needed. Gen 6 is a read-only specification/test benchmark for SSI; SSI never consumes its calculated current data. The only Gen 6-origin exception is immutable, SSI-owned, pre-cutoff historical bootstrap.

SSI must keep collecting, calculating, publishing, revalidating, and serving when Gen 6 is disabled or fails. Parity and drift checks must be observational, not publication gates. Branch `codex/gen6-ssi-independent-sources` implements separate dispatcher jobs and removes the SSI pre-publication gate; this has not passed CI or a live run yet. `main` still has the shared-raw path. See [pending tasks](docs/SSI_STANDALONE_PENDING_TASKS_20261125.md).

PR #100 merged the SSI BCTC implementation (`060551f86566e8032cb856469e479bc162fb66b2`). PR #101, detailed display parity, remains open at head `82330f58`. Its branch records local validation but has not been merged/deployed. The latest verified READY Vercel production deployment in this review is `dpl_GkgCfaPFpBAwyGdDQjoNkmooYQeX` for data commit `c67d1da`.

## Non-negotiable invariants

- Gen 6 remains the one-way benchmark and keeps its vnstock, cache, calculation, and serving paths.
- SSI is end-to-end standalone. Turning off or failing Gen 6 must not stop SSI collection, calculation, publication, or dashboard access.
- Both engines must use separate production collection paths under the clarified target. They must not consume each other's feature, signal, score, decision, or current serving artifacts.
- Never remove or null Gen 6 data to force parity. Missing SSI data remains explicit and yellow-highlighted until independently supplied.
- SSI calculation retry reuses its stored raw_release_id. Gen 6 native replay from its own stored input is pending; an ordinary Gen 6 rerun may collect a new observation and cannot be labeled calculation-only.
- Historical bootstrap is copied once into an SSI-owned immutable namespace. Runtime never rereads Gen 6.

## Historical production benchmark under the shared-raw path

Gen 6 production was restored from raw release 20261203T072638Z-8c664685.

- PR #97: merge 4b8de79d5ffb8e7fe5ecb98520f62dbb2350b795.
- PR #98: merge 87e1a3978ec5f1c9943c706595bfeb04de6301bc; production Vercel and web quality gate passed.
- 100 symbols per profile, 300 serving rows, zero failed symbols.
- BUY counts for 4.17, 4.18, and 4.19: 38, 68, and 45.
- Per-profile coverage: cash-flow 100/100, insider 74/100, liquidity wall 83/100.
- Candidate collection on merge is manual-only, so code/docs merge does not duplicate provider collection.

SSI dashboard history isolation shipped in PR #99 at merge 48de06a5c482a5947bec568eb308d146008e3a02. The SSI web adapter reads only the immutable SSI-owned history snapshot and verifies its manifest, hash, byte count, row count, and cutoff.

## SSI historical namespaces

The namespaces have separate purposes:

1. output/ssi/raw/history-bootstrap/history-20261201-41d73d1c stores past provider raw used by SSI features.
2. output/serving/ssi/history-bootstrap/serving-history-20261201-12e7f200 stores past display rows only. It never participates in current scoring or IC.
3. output/ssi/raw/bctc-bootstrap/bctc-20261201-db4f32f7 stores annual CFO and net-profit history before cutoff 2026-12-01. It contains 100 symbols and 200 metric rows, no scores, signals, or decisions.

The BCTC bootstrap is immutable, historical-only, owned by SSI, and marked runtime_gen6_dependency=false. Scheduled/runtime code is forbidden from invoking its migration tool.

## SSI BCTC calculation shipped in PR #100

The PR #100 implementation provides the standalone BCTC path:

- Weekly collection adds FHSC income_statement_annual and cash_flow_annual endpoints with period=year.
- Intraday/daily do not repeat these slow calls and reuse SSI-owned last-known-good data.
- Non-financial usable quarterly data remains first priority.
- Financial or quarterly-missing symbols use the newest eligible annual candidate at or before the scoring date.
- Provider annual data wins an equal-period tie; the immutable bootstrap is only the past-only seed.
- SSI computes cash-flow quality itself and records source, period, basis, bootstrap ID/use, eligibility, and fallback reason.
- No Gen 6 score, signal, decision, or serving row is copied into current SSI calculation.

Reproducible audit comparison/ssi-bctc-audit.json passes:

- bootstrap used: 36 symbols;
- financial-policy cause: 31;
- raw-unavailable cause: 10;
- overlap: 5;
- exclusive causes: 31 financial and 5 raw unavailable;
- cash-flow core mismatches: 0;
- source_scores_copied=false;
- runtime Gen 6/vnstock dependency=false.

## Historical local verification for PR #100

A calculation-only candidate was built from the existing raw release 20261203T072638Z-8c664685. No collector or provider request was run.

- BUY counts: 38, 68, and 45.
- Exact gate: 100 symbols x 3 profiles, zero signal, score, decision, and display mismatches.
- Focused tests: 53/53 passed.
- Broad regression: 115/115 passed.
- Python compilation passed.
- SSI standalone validator passed for nine runtime files.
- Security review found no supported auth, secret, or API exposure issue; bootstrap parsing is bounded and validates path, manifest, hash, bytes, records, periods, cutoff, and finite values.

This is the local candidate evidence recorded before PR #100 merged. The PR #101 branch later recorded a comparable production raw release `20261204T042630Z-3df5fdba`, 100 symbols x 3 profiles, BUY 40/68/43, and live API PASS. Those results do not certify the newly clarified separate-source target or the still-open PR #101.

## Runtime architecture: current implementation versus target

1. n8n owns intraday, daily, and weekly cadence.
2. The n8n export dispatches `.github/workflows/unified_raw_gen6_ssi.yml`. On `main`, that workflow persists one SSI-first/Finhay-fallback raw release and passes its ID to both calculators. On the local branch, it dispatches two independent jobs: native Gen 6 and direct SSI/Finhay.
3. Target Gen 6 production path collects via `vnstock` and calculates indicators in its own Gen 6 modules/cache.
4. Target SSI path collects via direct SSI/Finhay, independently calculates indicators and scores, and publishes its own namespace even when Gen 6 is off or failed.
5. Parity/drift compares matching published observations without gating SSI. The local branch removes `enforce_parity`; production verification is pending.
6. SSI calculation retries from its verified raw release. Gen 6 native replay without new collection is pending; its current rerun creates a new observation.

The current shared-raw n8n export statically passes its old schedule contract, not the new independent-source target. Live workflow RPjyobbCgj9dcOLM is active with three triggers, but availableInMCP=false, so its live definition cannot yet be inspected or replaced through the connector. Do not create a duplicate active scheduler.

## Remaining gates in order

1. Implement separate Gen 6 `vnstock` collection in the production cadence; stop feeding its calculator the SSI/Finhay raw release.
2. Make parity/drift non-blocking for SSI publication and prove the SSI path succeeds with Gen 6 disabled or failed.
3. Review and merge PR #101; run SSI calculation-only on the stored release stated in that PR, then verify GitHub publication, Vercel, live API and signed-in UI.
4. Update the existing n8n workflow in place when its graph is accessible. Keep one schedule owner and dispatch the independent engine paths.
5. Observe a live cadence, provenance, coverage, and drift. Do not claim the clarified architecture is complete before these checks pass.
