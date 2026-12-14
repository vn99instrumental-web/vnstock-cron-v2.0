# Project state - Gen 6 benchmark, SSI standalone

Updated: 2026-12-14. Canonical repository: vn99instrumental-web/vnstock-cron-v2.0. `main` includes source separation PR #102, observation guard PR #103, index/FHSC wire fix PR #104, FHSC wide BCTC normalization PR #105, Gen 6 source credentials PR #106, annual FHSC wire fix PR #107, Vercel serving-output build rule PR #108, optional SSI V2 direct raw and nonblocking pair health PR #114, SSI-only chart/analytics PR #115, SSI analytics CI gate PR #116, scored-history chart PR #117, SSI OHLC history PR #119, historical SSI rescore PR #120, SSI adjusted-outcome PR #121, Gen 6 VNINDEX cache repair PR #124, independent legacy fan-out PR #125, Gen 6 depth date/weekly resilience PR #126, and FHSC shared cooldown PR #127.

Current 2026-12-14: Gen 6 and SSI workflows are active and their automatic 15:05 daily runs [Gen 6 #49240810988](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/49240810988) / [SSI #49240806810](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/49240806810) succeeded. Legacy fan-out [#48735393345](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48735393345) was tested with Gen 6 temporarily disabled; SSI child [#48735408738](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48735408738) still calculated, published and revalidated from SSI-owned raw, then Gen 6 was restored. The live n8n graph is still uninspected. SSI weekly [#49044602418](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/49044602418) published raw `20261213T001652Z-e661d559` and score `ba8d71cc3e4ced173d66c914ebbc6a1113f6cac1`; Vercel `dpl_3KLUZQGQK6unBpUPHMAfUwHi4tZW` is READY for that SHA. For EOD 11Dec 15:00, 100 symbols are scored and 70/100 have all 17 signals. Missing: insider 26, depth wall 6, foreign flow 1; eight balance-sheet and six active-session FHSC calls returned HTTP 429. Income/cash-flow quarterly and annual raw succeeded 100/100. PR #127 added bounded shared FHSC 429 cooldown; first post-fix SSI intraday [#49198273327](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/49198273327) collected all intraday endpoints for 100/100 symbols with zero 429. Gen 6 weekly [#49197028889](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/49197028889) refreshed 38/100 BCTC, preserved 62 after 61 source rate limits and one network error; market publication remained independent. A targeted retry of those 62 is pending. The current Vercel parity API returns `INPUT_DRIFT` (Gen 6 14:35, SSI 14:25), so zero symbols are comparable; the last matching-observation comparison before the index fix failed. Gen 6 remains active. SSI cannot replace Gen 6 until same-observation parity and full source coverage pass; valid SSI V2 trade-count credentials are still absent from GitHub Secrets.

Latest 2026-12-11 13:25 ICT: GitHub Gen 6 workflow was briefly `disabled_manually` while SSI calculation-only [#48726899193](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48726899193) reused immutable SSI raw, calculated, published, and revalidated successfully. Gen 6 was restored to `active` before the next schedule; automatic fan-out [#48728116939](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48728116939) then completed Gen 6 [#48728132284](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48728132284) and SSI [#48728135709](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48728135709). Latest SSI score `6117533473521d15b821481d0d2fb86c8c2cfc1f` has Vercel production `dpl_26pd7ou3AJDt32VtXoY7vrDDtwpE` READY. The live parity API finally compared the same 13:35 observation across 100 symbols but returned FAIL: 551/1,700 signals and 200/200 trade/hold scores differ per profile; primary v4.18 differs on 52 decisions and 3,006 display fields. A concrete Gen 6 benchmark defect was found: 55 cached VNINDEX bars dated 03Sep–18Nov use 1.x thousand points among 1xxx-point bars, corrupting index EMA and market regime. A Gen 6-only cache normalization fix is being tested; SSI remains independent and Gen 6 must stay on until full coverage and parity pass. The live n8n graph remains uninspected.

Verified EOD 2026-12-10: SSI-only daily raw `20261211T005535Z-8cf7c130` collected SSI/FHSC for 100 symbols at 2026-12-10 15:00 ICT. Direct SSI history backfill [#48685166304](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48685166304) saved immutable raw `20261211T005208Z-fb966dda`; chart MBB and SJS have 748 SSI OHLC bars. Historical SSI prediction repair [#48694422399](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48694422399) corrected 01Dec prices to 2.6–237 kVND. [PR #121](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/pull/121) corrected close-to-close outcome calculation on one SSI OHLC adjustment basis and labels adjusted historical chart markers. Source-boundary and web CI passed. SSI-only calculation-only [#48697262535](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48697262535) skipped provider raw persistence, calculated/published/revalidated successfully from the **same** raw ID at serving commit `1d64b2c3c2208aad3a9d7bd19654f7e9ec6acb9c`. Vercel production deployment `dpl_DHr9nZohVeyJzpApMGe73QVw3BaR` is READY for that exact SHA. Signed-in `/ssi/buy` shows SJS 748/748 bars and adjusted 01Dec marker; live `/api/chart` returns `price=34.03738`, `original_price=53.3`, `adjusted_to_ohlc=true`. Published SSI history has SJS 5-session return **−6.2795%** instead of false −40.15%. That EOD score has 100 symbols, 43 BUY, 18 SELL, **51/100 full 17 signals**. Remaining gates: 32 symbols missing same-session depth denominator, 26 missing insider data, matching-observation Gen 6/SSI parity, live n8n graph/Gen 6-off proof. Older snapshots below are historical evidence.

Latest observed intraday 2026-12-11 11:25 ICT: automatic SSI raw `20261211T042637Z-3780f891` published score `4556f38fe89f8cba2348d535511d33c3d89edcbc`; Vercel production `dpl_HovwgjTtr5bwzKMB8PeSG8zozbSh` is READY for that SHA. SSI scored 100 symbols, 45 BUY, 19 SELL, **0/100 full 17 signals**: all 100 lack a same-session `depth_wall` trade-size denominator at this intraday observation, and 26 also lack insider data. Source provenance remains `gen6_dependencies=[]`. SJS 01Dec adjusted-basis five-session return remains −6.2795%; the current 11Dec outcome is null before its close bar exists. Gen 6 observed 11:35 ICT versus SSI 11:25, so formula parity remains unmeasured due input drift. The 51/100 full-signal figure above belongs to the 10Dec EOD observation. No claim of Gen 6 retirement readiness follows from the EOD coverage.

Non-FHSC SSI work shipped 2026-12-10: optional direct SSI FastConnect v2 `DailyStockPrice` trade counts can be stored in SSI-owned immutable raw and used as a same-session depth denominator with separate `SSI_V2_CONSUMER_ID`/`SSI_V2_CONSUMER_SECRET` GitHub Secrets. The existing SSI V3 credentials return HTTP 400 on that V2 endpoint; without valid V2 credentials or positive same-session counts, `depth_wall` remains null. Source-boundary CI [#48565570138](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48565570138) recalculated SSI with Gen 6 artifacts removed and passed the scoring/analytics suite. Pair-health reporting is nonblocking. PR #115 adds SSI raw OHLC charts, industry, expectancy, robustness and industry IC, with insufficient history/outcomes explicit. Dispatcher [#48571915962](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48571915962) ran `engine=ssi`: Gen 6 job skipped, SSI child [#48571940744](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48571940744) reused raw, calculated/published/revalidated successfully. This proves the GitHub SSI path works without dispatching Gen 6. Live n8n graph, actual n8n Gen 6-off operation and matching-observation parity remain open.

Signed-in UI finding 2026-12-10: PR #114 fixed a false SSI calculation-health warning from the independent schema 2 status. Production Vercel `dpl_FABKwVCkU1ssBGj91hLRXi74hvLP` reached READY for calculation-only commit `4e7523435109aa7439a04642a7eb7a2f38985816`; signed-in `/ssi/today` displayed 100 symbols, `/ssi/buy` displayed 43 BUY and SSI industry IC. The first chart had only 64 current-release bars and lacked EMA200. PR #117 merged at `adf4980df547ea1d9dc9214ff1372db7bbb496a0`, and SSI-only rerun published `dd6a2afee4c89f98181fa66e5983a414d9d1322c` with MBB chart 637 bars through 2026-12-10. The artifact labels `ssi_raw+ssi_history_bootstrap` and immutable bootstrap `history-20261201-41d73d1c`. Vercel production `dpl_7CB1c47HvqkVXFHWZP1qphbWV6yJ` is READY for that exact SHA. Signed-in `/ssi/buy` shows MBB 637/637 sessions and EMA200 19.59; `/ssi/today` shows 100 symbols and timely data sources.

Current verification: SSI weekly raw `20261210T135243Z-7328938a` has five FHSC BCTC statement datasets and SSI OHLC 100/100 success, zero errors, 2026-12-10 15:00 market observation. The 100-symbol SSI serving uses 69 FHSC quarterly CFO and 31 independently calculated FHSC four-quarter TTM CFO, with zero BCTC history-bootstrap CFO. SSI scored 43 BUY and 18 SELL on its primary shadow profile; 0/100 rows have all 17 signals because same-session trade count for `depth_wall` is unavailable. Gen 6 observation is 14:34, SSI 15:00, so parity remains HTTP 409 `INPUT_DRIFT` and zero symbols can be compared. Valid SSI V2 credentials/order counts, matching-observation parity, live n8n graph and chart UI recheck remain open. See `docs/SSI_STANDALONE_PENDING_TASKS_20261125.md` for gates.

Provider gate observed 2026-12-10: read-only probe #48511654791 found SSI v2 HTTP 400 with the configured V3 credential, SSI V3 buy/sell trade fields zero for current FPT, and the prior FHSC key expired. The user replaced the Finhay API/secret key and confirmed the new account has no IP whitelist requirement. GitHub-hosted `ubuntu-latest` remains the runner. One-symbol probe [#48560490917](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48560490917) PASS: FHSC FPT annual income/cash-flow returned five rows each; active-session returned stale 2026-11-13 data, unsuitable for a 2026-12-10 denominator. Exactly one broad SSI weekly [#48561134971](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48561134971) passed, persisted immutable raw `20261210T135243Z-7328938a` at `f71f270ead033b63bec0c5d67e6036901450a6f9`, then scored/published SSI at `fd4ae2e23a8c7163f840e42cc62de77222a7853d`. Its manifest reports 100/100 success and zero errors for all five FHSC statement datasets plus SSI OHLC. Market observation is 2026-12-10 15:00 ICT; 100 symbols scored, 43 BUY, 18 SELL, 0/100 complete 17 signals. Gen 6 observation is 14:34, so parity remains `INPUT_DRIFT`. Calculation-only [run #48568876251](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48568876251) used that exact raw ID, skipped raw persistence, and published PR #115 chart/analytics output at `4e7523435109aa7439a04642a7eb7a2f38985816` without another provider call. It has 100 SSI charts, 100 industry labels, and CFO provenance FHSC 69 quarterly + 31 TTM. Vercel production is READY and signed-in today/buy/chart UI verified as above. No provider key belongs in chat or repository files.

Read docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md first. It is the canonical architecture contract.

## Historical production result (2026-12-08)

- Latest SSI score commit `179a5f11f9474bcaa2d9c95d28d96de8ff931ae8` is served by Vercel production deployment `dpl_CGkmjXuqDVTY8rp3rYhXnS8gfYg3` (READY). It uses SSI market raw `20261208T072629Z-f3434e41`, observation 2026-12-08 14:25 ICT, feature/calculation versions `3.3.3`/`2.4.3`, and still reads BCTC from immutable SSI weekly raw `20261207T025026Z-a7a4b6cf`. For the 100 primary symbols, ROE and CFO are present 100/100; 69 CFO values use FHSC quarterly provider raw, 31 use four consecutive FHSC quarters as labeled TTM, and zero use the historical BCTC bootstrap. Full 17-signal coverage remains 0/100 because `depth_wall` lacks a same-session trade-size denominator.
- Live `/api/dashboard-parity` reads SSI 2026-12-08 14:25 but returns HTTP 409 `INPUT_DRIFT` versus Gen 6 2026-12-04 13:35; `compared_symbols=0` for all three profiles. The latest SSI daily raw pointer `20261208T080644Z-2adc2e02` contains a 2026-12-07 15:00 market observation, so its successful run correctly did not replace the fresher 2026-12-08 serving result.
- Remaining release gates: two FHSC annual endpoints return HTTP 400 even with `period=annual_`; investigate their documented contract without another broad weekly recollect. Validate same-observation Gen 6/SSI parity, `depth_wall` source/denominator, signed-in UI, live n8n graph, and SSI publication with Gen 6 disabled before considering Gen 6 retirement.

## One-time BCTC collection and repair (2026-12-07)

- At the user's request, exactly one manual SSI weekly collect ran: [#47738151668](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47738151668). It persisted immutable SSI raw release `20261207T025026Z-a7a4b6cf` in commit `06c3db6fcb2e6edb36a4ed7234f4aa25191f1445`. FHSC quarterly balance sheet, income statement, and cash flow each succeeded for 100/100 symbols. The two annual endpoints still returned `PROVIDER_HTTP_400:period must be one of: annual_ quarterly` for 100/100 despite sending `annual_`; keep their direct refresh pending. The weekly market observation was 2026-12-04 15:00, older than current SSI serving, so monotonic freshness correctly skipped score publication.
- FHSC direct quarterly rows are wide `year`/`quarter` records, not SSI line-item records. [PR #105](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/pull/105) merged at `7da2bbb4742933c481ce9062697b874e2bb7eeb9` after PR/main source-boundary CI passed. SSI now normalizes those rows independently; when annual raw is unavailable, it uses four consecutive FHSC quarters as an explicitly labeled TTM CFO/profit input, preserving official annual preference and historical bootstrap only as a past-only fallback. Immutable raw is unchanged.
- Automatic SSI intraday [#47742254370](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47742254370) saved market raw `20261207T032626Z-9955a2c7`. Calculation-only [#47743778320](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47743778320) reused exactly that release; raw persistence was skipped, while calculation, SSI publication and Vercel revalidation all passed. Score commit `806c98aca9f62152556db87a7a56c0545535dabb` uses feature/calculation versions `3.3.3`/`2.4.3`, with 100/100 ROE and CFO values: 69 symbols use direct quarterly FHSC CFO, 31 use FHSC quarterly TTM, and zero use the historical BCTC bootstrap. BCTC provenance points to the immutable weekly release.
- Vercel production deployment `dpl_ENBeQ4zerTujq4si25HwVz38YX76` is READY for score commit `806c98aca`. Live parity API reads SSI observation 2026-12-07 10:30 and release `20261207T032626Z-9955a2c7`, but remains HTTP 409 `INPUT_DRIFT` against Gen 6 observation 2026-12-04 13:35; zero symbols are comparable. SSI still has 0/100 full 17-signal rows because same-session average trade size for `depth_wall` is missing. Gen 6-off operation, matching-observation parity, annual FHSC direct refresh, and signed-in UI remain release gates.

## Previous production audit and one-run repair plan (2026-12-07 morning)

- PR #104 merged at `0d88747e69de8a68cf6d4e7cda6e270af6204c9c`. Source-boundary and SSI regression CI passed on the PR and `main`. Code keeps SSI VNINDEX in index points, sends FHSC statements with `quarterly`/`annual_`, and rejects a prior-session trade-size row even if fetched or updated today. Vercel canceled the Python/docs-only build via Ignored Build Step.
- Automatic SSI intraday run [#36](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47735474759) subsequently published raw release `20261207T022626Z-e3ad8d5e` and SSI-only score commit `fb11242ab28f83d8e6dfb8df3d85f03e63c522b8`. Its feature/calculation versions are `3.3.2`/`2.4.2`; SSI prior VNINDEX close is now `1659.55` points, 100/100 symbols scored, `full_17_signal_rows=0`. Vercel production deployment `dpl_CWqkogLVkkxwze3eKz1FD6UVxCrr` is READY and live parity API reads this release. API remains `INPUT_DRIFT` (Gen 6 2026-12-04 13:35 versus SSI 2026-12-07 09:30), with zero symbols compared. Correct units in production are verified; parity and BCTC weekly refresh are not.

### Baseline before PR #104 (2026-12-04 to 2026-12-06)

- GitHub `main` / Vercel production reached SSI publication `88c0b3c39` (`READY`). SSI weekly run `47586748642` independently collected, calculated, published, and revalidated release `20261206T001625Z-aedbfaf9`; Gen 6 serving remained at its 2026-12-04 13:35 observation. This supports operational separation but is not a deliberate Gen 6-off test or inspection of the live n8n graph.
- SSI scored 100/100 symbols in all three profiles, but `full_17_signal_rows=0` in each. All 100 primary rows lack `depth_wall` because current-session SSI trade counts and FHSC active-session order counts are zero, leaving average trade size unavailable; observed Bid/Ask remains present. For comparison, Gen 6 v6.4.18 has 45/100 complete 17-signal rows and 17 missing `depth_wall` rows. Preserve SSI nulls until an independent, same-session denominator is available.
- Every one of the five FHSC financial-statement datasets in the latest weekly raw release has 100/100 errors. Stored response: `PROVIDER_HTTP_400:period must be one of: annual_ quarterly`. The direct collector currently sends `quarter`/`year`. Existing SSI-owned usable provider history and immutable past-only bootstrap kept calculation alive; this is degraded BCTC freshness, not a successful weekly refresh.
- Raw SSI VNINDEX is already in index points (`1649.74` on 2026-12-03), while SSI raw-history code divides it by `1000`. Latest SSI serving consequently uses prior close `1.64974` and `DOWNTREND`; Gen 6 uses `1649.74` and `UPTREND`. Live parity returns `INPUT_DRIFT`: Gen 6 13:35 versus SSI 15:00 on 2026-12-04, so no calculation mismatches were measured.

### Previous execution choice, superseded by the requested one-time weekly run

- Production execution choice: wait for the existing automatic schedule, not a manual retry. The repository n8n export schedules intraday at 09:25/10:25/11:25/13:25/14:25, daily at 15:05 on weekdays, and weekly at 07:15 ICT Sunday; the next expected weekly is 2026-12-13 if the inaccessible live graph matches the export. It dispatches both independent jobs, so it does **not** certify a Gen 6-off run. Inspect the weekly release for five FHSC statement datasets, 17-signal coverage, provenance, API/UI, and comparable-observation parity. Do not add a duplicate scheduler or recollect merely to retry a calculator. Same-session SSI/FHSC trade-size input is absent in the previous weekly raw release: 0/100 symbols have positive SSI session trade counts and 0/100 have positive FHSC active-session order counts; keep `depth_wall` null unless a traceable denominator is found.
- Gen 6 is a read-only benchmark to infer formulas and validate SSI outputs. SSI current/future data must come only from direct SSI/Finhay observations or SSI-owned provider-raw last-known-good. The immutable pre-cutoff bootstrap remains the only Gen 6-origin exception. Gen 6 retirement is a later release gate after SSI coverage, provenance, parity, and Gen 6-off operation are proven; do not remove it to force equality.

## Current decision and status (2026-12-05)

Gen 6 and SSI must have independent collection, calculation, cache/history, and serving paths. Gen 6 collects indicator inputs through the `vnstock` Gen 6 library and calculates indicators through `vnstock`/`vnstock_quant`. SSI collects current and post-cutoff data directly from SSI and Finhay (FHSC), then independently implements the Gen 6 indicator definitions, normalization, and interpolation where needed. Gen 6 is a read-only specification/test benchmark for SSI; SSI never consumes its calculated current data. The only Gen 6-origin exception is immutable, SSI-owned, pre-cutoff historical bootstrap.

SSI must keep collecting, calculating, publishing, revalidating, and serving when Gen 6 is disabled or fails. Parity and drift checks must be observational, not publication gates. Merged PR #102 implements separate dispatcher jobs and removes the SSI pre-publication gate. Source-boundary CI and Web quality gate passed on head `02be4388`; a live Gen 6-off run remains pending. See [pending tasks](docs/SSI_STANDALONE_PENDING_TASKS_20261125.md).

PR #100 merged the SSI BCTC implementation (`060551f86566e8032cb856469e479bc162fb66b2`). PR #101 merged the detailed display parity fix at `825f65f8`. Production SSI calculation-only run [#34](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47413098067) succeeded on current SSI raw release `20261204T072640Z-0e6a1790`: raw persistence was skipped, calculation, publication, drift monitor, and Vercel revalidation all succeeded. Publication commit `82a81e8ad` changed SSI serving and health files only; Vercel reported deployment completed. Signed-in UI and parity against a matching Gen 6 observation remain pending.

The raw pointer `20261204T080635Z-ff52d870` is newer by collection time but contains a 2026-12-03 market observation, older than the 2026-12-04 SSI serving snapshot. PR #103 now guards serving by both market date and snap time; run #34 verified a same-observation retry succeeds without recollection.

PR #102 Vercel production deployment `dpl_9G1Ks9SCb4QfvtaKwWtVFFGSyt8k` is READY for merge `1a79746b`. Its live parity API reports the independent-source contract (schema 2) and separate Gen 6 release `20261204T080733Z` and SSI raw release `20261204T072640Z-0e6a1790`; HTTP 409 remains. The stored primary rows show Gen 6 snap `13:35` and SSI snap `14:25` on 2026-12-04, so those observations are not comparable for calculation parity. The deployment verifies the code reached Vercel, not end-to-end parity.

PR #103 merged at `c434e457`; source-boundary and Web quality CI passed on the PR and main. Vercel reported deployment completed. Live `/api/dashboard-parity` now serves contract v3: all three profiles show `INPUT_DRIFT`, Gen 6 observation `2026-12-04T13:35`, SSI observation `2026-12-04T14:25`, zero compared symbols, and no fabricated signal mismatch counts. HTTP 409 is expected until both engines publish the same market observation. A calculation-only SSI retry cannot itself align those two observation times.

Diagnosed 2026-12-05: SSI's raw VNINDEX close for 2026-12-03 is `1649.74`, but `load_ssi_market_history_through` divides `index_ohlcv` prices by `1000`, which is appropriate for raw equity prices but wrong for index points. SSI serving therefore shows prior VNINDEX close `1.65`, EMA20 `4.35`, EMA50 `133.91`, and `DOWNTREND`; Gen 6 serving shows close `1649.74` and `UPTREND`. This is a confirmed SSI input-normalization defect in addition to the different observation times. Fix, regression test, SSI-only recalculation, and comparable-observation production parity are pending; current mismatch counts remain unmeasured because the API skips the comparison on input drift.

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

This is the local candidate evidence recorded before PR #100 merged. PR #101 later recorded a comparable production raw release `20261204T042630Z-3df5fdba`, 100 symbols x 3 profiles, BUY 40/68/43, and live API PASS before its expanded display fix. Those results do not certify the newly clarified separate-source target or the post-merge PR #101 deployment.

## Runtime architecture: current implementation versus target

1. n8n owns intraday, daily, and weekly cadence.
2. The n8n export dispatches `.github/workflows/unified_raw_gen6_ssi.yml`. On `main`, that workflow dispatches two independent jobs: native Gen 6 and direct SSI/Finhay. The live n8n graph is not yet accessible for confirmation.
3. Target Gen 6 production path collects via `vnstock` and calculates indicators in its own Gen 6 modules/cache.
4. Target SSI path collects via direct SSI/Finhay, independently calculates indicators and scores, and publishes its own namespace even when Gen 6 is off or failed.
5. Parity/drift compares matching published observations without gating SSI. PR #102 removed `enforce_parity`; production verification is pending.
6. SSI calculation retries from its verified raw release. Gen 6 native replay without new collection is pending; its current rerun creates a new observation.

The n8n export dispatches the merged independent-source orchestrator. Live workflow RPjyobbCgj9dcOLM is active with three triggers, but availableInMCP=false, so its live definition cannot yet be inspected or updated through the connector. Do not create a duplicate active scheduler.

## Remaining gates in order

1. Inspect the live n8n graph when available and confirm it dispatches the merged independent-source orchestrator.
2. Prove the SSI path succeeds with Gen 6 disabled or failed; verify current-source provenance and independent indicator calculations.
3. Compare SSI and Gen 6 on a genuinely matching market observation; verify detailed display parity and the signed-in `/today`, `/ssi`, and `/ssi/today` routes. The SSI calculation-only retry and publication are complete.
4. Update the existing n8n workflow in place if its graph differs from the reviewed export. Keep one schedule owner.
5. Observe a live cadence, provenance, coverage, and drift. Do not claim the clarified architecture is complete before these checks pass.
