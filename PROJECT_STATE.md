# Project state - Gen 6 anchor, SSI standalone

Updated: 2026-12-04. Canonical repository: `vn99instrumental-web/vnstock-cron-v2.0`.

Read `docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md` first. It is the canonical architecture and parity contract.

## Non-negotiable architecture

- Gen 6 is the one-way anchor for coverage, indicator definitions, display schema, units, signals, scores, and decisions.
- Gen 6 keeps running with vnstock and its own cache/history/serving namespaces. Never remove or null Gen 6 data to make SSI look equal.
- SSI must collect, normalize, calculate, publish, and render with Gen 6 disabled or failed.
- Both engines may consume the same immutable SSI-first/FHSC-fallback provider-raw release.
- Calculated namespaces are separate. SSI runtime may not read Gen 6 features, signals, factors, scores, decisions, ledger, or current serving rows.
- A calculator retry reuses the stored `raw_release_id`; it must not recollect a valid release.
- Historical bootstrap is copied once into an SSI-owned immutable namespace. Runtime never rereads Gen 6.

## Verified production state

The standalone BCTC implementation shipped in PR #100, merge `060551f86566e8032cb856469e479bc162fb66b2`.

The current comparable production observation is:

- raw release: `20261204T042630Z-3df5fdba`;
- market observation: 2026-12-04 11:25 Asia/Ho_Chi_Minh;
- Gen 6 calculation-only run: `47271277425`, success;
- SSI calculation-only run: `47271673482`, success;
- Gen 6 and SSI coverage: 100 symbols for each of 4.17, 4.18, and 4.19;
- BUY counts 4.17/4.18/4.19: 40/68/43 for both engines;
- repository parity artifact: PASS with zero signal, score, decision, and configured display mismatch;
- Vercel deployment for data commit `b1e2aabfe6104602a1c80d5fcf2dd22556882e1f`: completed;
- live `/api/dashboard-parity`: HTTP 200 and PASS on the same raw release.

The protected dashboard routes redirect unauthenticated sessions to `/login`. The current Codex browser session is not authenticated, so a visual signed-in inspection is not claimed as executed.

## SSI-owned historical namespaces

1. `output/ssi/raw/history-bootstrap/history-20261201-41d73d1c`: past provider raw.
2. `output/serving/ssi/history-bootstrap/serving-history-20261201-12e7f200`: display-only past rows; excluded from current scoring and SSI IC.
3. `output/ssi/raw/bctc-bootstrap/bctc-20261201-db4f32f7`: annual CFO and annual net profit before cutoff 2026-12-01.

The BCTC snapshot has 100 symbols and 200 metric rows, contains no Gen 6 score/signal/decision, and declares `runtime_gen6_dependency=false`.

Post-cutoff BCTC updates come from direct FHSC raw stored by SSI. Weekly refreshes annual endpoints; intraday/daily reuse SSI-owned last-known-good data.

## Detailed display-parity fix in this branch

A deeper audit found one contract gap not covered by the previous gate:

- 20 symbols had no same-session average trade size, so both engines correctly excluded `s_depth_wall` and produced identical scores/decisions.
- Gen 6 kept only the observed Bid/Ask and reported `missing_trade_size`.
- SSI also exposed candidate `depth_*` wall fields, which could make the explanation text differ even though the signal was excluded.

The fix does not change Gen 6 and does not delete SSI raw data. SSI now:

- preserves observed `order_book_*` Bid/Ask;
- exposes `depth_*` only when the complete wall bundle was actually scored;
- uses the same benchmark status values `live_scored`, `missing_trade_size`, or `missing_order_book`;
- normalizes empty insider dates to null;
- reproduces the historical bootstrap CFO/LNST two-decimal display contract independently;
- identifies the implementation as feature version `ssi-raw-features-3.3.1` and calculation version `2.4.1`.

The Python and live Vercel parity gates now include cash-flow detail, insider counts/as-of, current Bid/Ask, scored wall fields, and depth status.

## Verification for the current branch

All checks below were actually executed:

- standalone boundary validator: PASS for 9 runtime files;
- calculation-only rebuild from `20261204T042630Z-3df5fdba`: 100 symbols, no provider call;
- strict local parity: PASS for 100 symbols x 3 profiles;
- focused regression: 47/47 PASS;
- full Python regression: 204/204 PASS;
- ESLint: PASS;
- TypeScript typecheck: PASS;
- Next.js production build: PASS.

Generated candidate serving files are verification artifacts only and are not part of the code/docs commit.

## Runtime target

1. n8n owns intraday, daily, and weekly cadence.
2. n8n dispatches `.github/workflows/unified_raw_gen6_ssi.yml` once.
3. The unified workflow stores one immutable provider-raw release.
4. Gen 6 calculation-only runs first.
5. SSI calculation-only still dispatches if Gen 6 fails.
6. Each engine publishes its own serving namespace and retries independently.
7. Parity is a publication quality gate, not an SSI runtime dependency.

## Pending work in order

1. Merge and deploy the detailed display-parity fix in this branch.
2. Run SSI calculation-only on `20261204T042630Z-3df5fdba`; do not recollect.
3. Verify the expanded live `/api/dashboard-parity` gate and Vercel deployment.
4. Perform a signed-in visual check of `/today`, `/ssi`, and `/ssi/today` when an authenticated browser session is available.
5. Update live n8n workflow `RPjyobbCgj9dcOLM` in place after its definition is available in MCP or an authenticated n8n UI session is available.
6. Observe one real intraday/daily/weekly unified run and confirm exactly one collection followed by both independent calculators.

Live n8n remains the only architecture blocker: the workflow is active with three triggers but `availableInMCP=false`, and observed live executions still fan out into separate Gen 6 native and SSI collect runs. Never create a duplicate active scheduler.
