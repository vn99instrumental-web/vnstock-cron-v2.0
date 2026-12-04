# Gen 6 and SSI production flow

Updated: 2026-12-04. Canonical repository: `vn99instrumental-web/vnstock-cron-v2.0`.

## Target architecture

    n8n intraday / daily / weekly
      -> unified_raw_gen6_ssi.yml
         -> one SSI-first/FHSC-fallback provider collection
         -> immutable output/ssi/raw/releases/<raw_release_id>
         -> Gen 6 calculation-only
         -> SSI calculation-only, even if Gen 6 fails
         -> separate serving namespaces
         -> strict parity gate for the same observation
         -> independent Vercel revalidation

- Gen 6 remains the one-way anchor and keeps its vnstock/cache/history/serving paths.
- SSI owns its raw adapters, normalization, EMA/BCTC formulas, indicators, profile scoring, history, and serving projection.
- Shared provider raw is allowed; shared calculated artifacts are forbidden.
- Gen 6 runs first to reduce Git writer conflicts, not because SSI consumes its output.
- A retry reuses one stored `raw_release_id` and never recollects a valid release.

## Cadence

| Cadence | Asia/Ho_Chi_Minh | Raw scope |
|---|---|---|
| intraday | Weekdays 09:25, 10:25, 11:25, 13:25, 14:25 | current market/order book/fast flow; slow data from SSI-owned cache |
| daily | Weekdays 15:05 | post-market market/flow and configured daily endpoints |
| weekly | Sunday 07:15 | full slow refresh including FHSC annual income and cash flow |

n8n is the only schedule owner. Production GitHub workflows are dispatch-only and must not define competing cron schedules.

## BCTC lifecycle

- Historical provider raw and annual CFO/net-profit seeds were copied once into immutable SSI-owned namespaces.
- Runtime never rereads Gen 6 after bootstrap creation.
- Weekly requests FHSC `income_statement_annual` and `cash_flow_annual` with `period=year`.
- Intraday/daily reuse SSI-owned last-known-good and do not repeat slow calls.
- Non-financial usable quarterly data has priority.
- Financial or quarterly-missing symbols use the newest point-in-time annual candidate; direct provider data wins an equal-period tie.
- SSI calculates cash-flow quality, signal, score, and serving output independently.

## Display contract

Gen 6 is the display anchor. SSI must independently match:

- 17 signals, trade/hold scores, decisions, and BUY sets;
- price units and trade levels;
- technical/fundamental display metrics;
- CFO, CFO/LNST, and BCTC period;
- insider counts/as-of;
- current observed Bid/Ask;
- liquidity-wall bundle and exclusion status.

`order_book_*` preserves the current Bid/Ask. `depth_*` represents only the wall used for scoring. When average trade size is missing, current Bid/Ask may still display, but `s_depth_wall` and scored `depth_*` remain null and yellow/excluded.

## Failure and retry

- Invalid raw collection stops both calculators from consuming an unverified release.
- Gen 6 calculation failure does not stop SSI dispatch.
- SSI failure does not alter Gen 6 data.
- Parity is a publication quality gate, not an SSI calculation dependency.
- Retry only the failed calculator with the same release ID.
- A stale release may remain for audit but cannot overwrite a newer serving date.

## Storage boundaries

- provider raw: `output/ssi/raw/releases`;
- SSI historical raw/annual seed: `output/ssi/raw/history-bootstrap`, `output/ssi/raw/bctc-bootstrap`;
- Gen 6 calculated data: `output/history/vnstock6`, `output/serving/vnstock6`;
- SSI calculated data: `output/history/ssi-independent`, `output/serving/ssi`;
- SSI display-only history: `output/serving/ssi/history-bootstrap`.

## Verified production observation

- raw release: `20261204T042630Z-3df5fdba`;
- signal date/time: 2026-12-04 11:25 Asia/Ho_Chi_Minh;
- Gen 6 run `47271277425`: success;
- SSI run `47271673482`: success;
- 100 symbols/profile; BUY 40/68/43 for both engines;
- repository parity: PASS;
- Vercel deployment for `b1e2aabfe`: completed;
- live `/api/dashboard-parity`: HTTP 200 PASS.

A deeper local audit then found an explanation-only depth projection difference on 20 unscored symbols. The current branch fixes that SSI projection and expands both parity gates. Local detailed parity, 204 Python tests, lint, typecheck, and production build pass. Production publication of this detailed fix is still pending.

## Live n8n deviation

The repository export `n8n/shared-raw-ssi-fhsc-schedule.json` statically has three triggers and dispatches only `unified_raw_gen6_ssi.yml`.

Live workflow `RPjyobbCgj9dcOLM` is active with three triggers but `availableInMCP=false`. Observed 2026-12-04 executions still created separate Gen 6 native and SSI collect runs at each cadence. Therefore live collect-once behavior is not certified.

Update the existing workflow in place when definition access is available. Never activate another scheduler.

## Verification runbook

1. Run `python -m scripts.validate_ssi_standalone`.
2. Confirm one unified run stores exactly one raw release.
3. Confirm Gen 6 and SSI receive the same release ID.
4. Confirm SSI still dispatches when Gen 6 fails.
5. Confirm `comparison/gen6-ssi-parity.json` has zero signal, score, decision, and detailed display mismatch.
6. Confirm Gen 6 coverage did not decrease.
7. Confirm Vercel production deployment and `/api/dashboard-parity`.
8. Compare `/today`, `/ssi`, and `/ssi/today` in a signed-in session.
9. Confirm missing data is explicit/yellow and does not remove Gen 6 data.

See `docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md` and `docs/SSI_STANDALONE_PENDING_TASKS_20261125.md`.
