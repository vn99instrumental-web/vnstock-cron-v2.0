# Project state - Gen 6 benchmark, SSI standalone

Updated: 2026-12-04. Canonical repository: vn99instrumental-web/vnstock-cron-v2.0.

Read docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md first. It is the canonical architecture contract.

## Non-negotiable invariants

- Gen 6 remains the one-way benchmark and keeps its vnstock, cache, calculation, and serving paths.
- SSI is end-to-end standalone. Turning off or failing Gen 6 must not stop SSI collection, calculation, publication, or dashboard access.
- Both engines may consume the same immutable provider-raw release. They must not consume each other's feature, signal, score, decision, or current serving artifacts.
- Never remove or null Gen 6 data to force parity. Missing SSI data remains explicit and yellow-highlighted until independently supplied.
- Calculation retry reuses the stored raw_release_id and never recollects an otherwise valid release.
- Historical bootstrap is copied once into an SSI-owned immutable namespace. Runtime never rereads Gen 6.

## Verified production benchmark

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

## BCTC calculation implementation

The local release candidate now implements the standalone BCTC path:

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

## Local verification - not production evidence

A calculation-only candidate was built from the existing raw release 20261203T072638Z-8c664685. No collector or provider request was run.

- BUY counts: 38, 68, and 45.
- Exact gate: 100 symbols x 3 profiles, zero signal, score, decision, and display mismatches.
- Focused tests: 53/53 passed.
- Broad regression: 115/115 passed.
- Python compilation passed.
- SSI standalone validator passed for nine runtime files.
- Security review found no supported auth, secret, or API exposure issue; bootstrap parsing is bounded and validates path, manifest, hash, bytes, records, periods, cutoff, and finite values.

This is local candidate evidence only. Production parity remains pending until the change is merged, SSI is recalculated from the same stored raw release, Vercel is deployed/revalidated, and the live parity endpoint plus both dashboards pass.

## Runtime architecture

1. n8n owns intraday, daily, and weekly cadence.
2. n8n dispatches .github/workflows/unified_raw_gen6_ssi.yml once.
3. The unified collector persists one immutable SSI-first/FHSC-fallback provider-raw release.
4. Gen 6 calculation-only runs first on that release.
5. SSI calculation-only is dispatched even if Gen 6 fails; parity is a quality gate, not a calculation dependency.
6. Each engine publishes its own serving namespace and can fail/retry independently.
7. A scorer retry passes the same raw_release_id and does not recollect.

The canonical n8n export statically passes the schedule contract. Live workflow RPjyobbCgj9dcOLM is active with three triggers, but availableInMCP=false, so its live definition cannot yet be inspected or replaced through the connector. Do not create a duplicate active scheduler.

## Remaining gates in order

1. Commit, push, review, and merge the standalone BCTC change.
2. Dispatch SSI calculation-only against raw release 20261203T072638Z-8c664685; do not rerun collection.
3. Verify GitHub publication and Vercel production deployment/revalidation.
4. Verify live /api/dashboard-parity and Gen 6/SSI UI data, format, units, signals, scores, and decisions.
5. Apply/verify the canonical n8n workflow in place when its definition becomes available in MCP or an authenticated UI session is available.
6. Enable and observe coverage/provenance regression monitoring after production parity.