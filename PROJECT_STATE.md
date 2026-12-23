# Project state - SSI standalone, Gen 6 benchmark

Updated 2026-12-23 late evening ICT after ADR-036 (E10 wave 2: backtest, portfolio, microstructure and the 61 candlestick patterns match the frozen answers; EMA/ATR of the SSI scorer kept). Before that, ADR-035 (E10): SSI's own calculation foundation — spec in `foundation/quant/spec/`, `vnstock_quant` 1.3.0 answers frozen on SSI data in `foundation/quant/golden/`, and the stdlib library `scripts/ssi_quant/` checked against them offline in CI. Production scores unchanged. Earlier: the dashboard tab check and its follow-up (E9.34): ADR-033 restores the Analysis tab (TP/SL, MFE/MAE, indicator correlations) and the Buy insights for both engines, computed in Python per engine. Earlier the same day: ADR-031 (failure alerts on production workflows, trade tape in two legs, 13 unused workflows archived) and ADR-032 (paper portfolio: decision baskets vs the universe after fees and tax, on `/ssi/ic`). Production scores unchanged.

## Project summary

Scores 100 VN stocks five times per trading day on three profiles (v4.17, v4.18 primary, v4.19 shadow) and serves them on a Next.js dashboard. Owner priority: **SSI** (direct SSI + Finhay/FHSC collection, in-house indicator calculation) is the production engine. **Gen 6** (vnstock 6 Silver + `vnstock_quant`) is a benchmark for comparison and back-solving, to be retired once a parity gate passes.

## Current stack

- Python pipeline on GitHub Actions (Python 3.11). Gen 6 env: `vnstock==6.0.4`, `vnstock-oapi==0.1.5`, `vnstock_quant==1.3.0` (ADR-024, 22/12; measured identical to the 6.0.0/0.1.1/1.0.0 stack before the switch). Upgrade check: `vnstock6_upgrade_probe.yml`.
- n8n workflow `RPjyobbCgj9dcOLM` owns the schedule (export: `n8n/shared-raw-ssi-fhsc-schedule.json`).
- Web: Next.js App Router in `web/`, Vercel project `trading-web` (production alias `trading-snapshot-dl.vercel.app`). `web/vercel.json` builds only when a commit changes `web/` or `output/serving`.
- Supabase mirror (`scripts/sync_supabase.py`); GitHub JSONL ledgers are the source of truth.

## Architecture snapshot

- **Schedule (ICT, trading days):** tape 09:05 (`ssi_trade_tape.yml`, SSI V3 stream until 14:50, snapshots pushed to main before each intraday run); intraday 09:25/10:25/11:25/13:25/14:25; daily 23:30 (BCTC with a deadline, ADR-021); weekly Sunday 07:15.
- **Same observation (ADR-018):** `unified_raw_gen6_ssi.yml` runs SSI first, which collects once and persists an immutable raw release R; then a separate Gen 6 run calculates on R with its own code. Native vnstock collection only when no R exists.
- **Production signal definitions:** SSI `ssi-signal-defs-6` (calculation 2.11.0 from ADR-030, which adds only shadow fields), Gen 6 on shared raw `gen6-signal-defs-5` (calculation 1.4.0; legacy view `gen6-legacy-signal-defs-4`) from the first run after the ADR-029 merge. Both declare the same named definitions (insider 90 days and tape depth_wall from ADR-022, the restored v4 parts from ADR-025, hybrid `fund_core` from ADR-026, all-sector `growth_core` from ADR-029); parity compares production with production when the names match.
- **Regime (ADR-019):** live VNINDEX (5-minute intraday) versus previous close, `live_index_op2`; EMA fallback is labelled.
- **Parity:** `scripts/validate_gen6_ssi_parity.py` (pipeline) and `/api/dashboard-parity` (web) compare production with production and legacy with legacy when both engines declare the same definitions. Parity never gates publication.
- **Retirement gate (ADR-022):** `scripts/gen6_retirement_gate.py` appends each measurement to `output/history/vnstock6/parity/gen6-ssi-parity.jsonl` and writes `comparison/gen6-retirement-gate.json`. It needs 10 consecutive clean sessions (0 mismatches, production basis, daily run measured). Report only.
- **Dashboard default source:** `vnstock6` (`web/lib/data-source/source.ts`). Switching to SSI is an owner decision after the gate.

## Completed capabilities (verified)

- E10 (ADR-035): SSI computes TA (106 indicators; 124/125 variants match every point), price behaviours, features, risk (every point), 114 financial ratios (100/114 match every point on full inputs) and corporate-action price adjustment (1,184/1,184 cells) with the standard library only, no vnstock. `tests/test_ssi_quant_parity.py` checks them against the frozen answers on Python 3.11 and 3.13, counts each remaining difference exactly, and checks the golden files' sha256. The three `vnstock_quant` workflows run only by hand; the capture skips `main`.
- E10 wave 2 (ADR-036): `hurst_rs` (every point), microstructure (9/9), portfolio and valuation (47/47), the 61 TA-Lib candlestick patterns (every cell, 14,318 signals) and the backtest group: limit events 139/139, deflated Sharpe 27/27, and a Vietnamese cash-account backtest engine that matches all 12 frozen runs cell for cell (forensics 29/30; `avg_exit_efficiency_pct` is SSI's own). Portfolio and backtest answers were captured on the frozen inputs (`inputs_source = frozen`). 15 parity tests; 35 runtime files.
- SSI end-to-end standalone, no Gen 6 dependency; SSI-only path proven with Gen 6 disabled (11/12).
- Trade tape: first full session 22/12, snapshot 0922: 98/100 complete, first tick 09:15 for 96, zero gaps. SSI 09:25 scored depth_wall from tape for 72/99 (26 thin, 1 no tick yet).
- Same-release parity 22/12 09:25 (`20261222T022709Z-b4043240`), legacy basis: 0 signal, score, decision and display mismatches on all three profiles; live API PASS, `input_comparable` true; regime identical on 99/99.
- ADR-022 dry run on GitHub (`publish=false`, daily 21/12, run 50945960649): 0 signal, score and decision mismatches on both bases × 3 profiles.
- ADR-022 in production 22/12 10:25 (`20261222T032657Z-c2cd6a8a`): Gen 6 `gen6-signal-defs-2` 99/99; 17/17 coverage Gen 6 96 = SSI 96; production and legacy parity 0; live API PASS on the production basis; BUY lists equal (27/63/40).
- ADR-024 first production run 22/12 13:25 (`20261222T062658Z-24475f18`, Gen 6 on vnstock 6.0.4 / vnstock-oapi 0.1.5 / vnstock_quant 1.3.0): parity 0 on 100 symbols × 3 profiles × both bases; live API PASS, BUY lists equal (30/63/42); 17/17 coverage SSI 97 = Gen 6 97.
- Zalo group photo (n8n `gy5bMCRrABkdbjEc`) on the SSI V4.17 feed: first send 22/12 14:07 ICT for the 13:25 slot (30 BUY, Zalo `ok: true`).
- Zalo one-symbol lookup bot (n8n `CGhTm7NrZfXcIAPB`) on the SSI V4.17 feed since 22/12 14:31 ICT (test execution 5454: HPG reply matches the feed row; reads through the n8n GitHub credential).
- Live dashboard follows each slot automatically: at 14:47 ICT the SSI 14:25 deployment was live while Gen 6 was still building (`INPUT_DRIFT`, expected); at 14:49 ICT deployment `dpl_3Hd9sNAayNYBu3JdY96Ln9Ts3Ua1` (commit `5215c4883`) put both engines on the 14:25 slot (release `20261222T072720Z-2535f89b`), parity PASS with 0 mismatches, BUY 31/60/43.
- First automatic Zalo group send 22/12 14:45 ICT (execution 5455): fresh on the first check, slot 14:25, 31 BUY, Zalo `ok: true`.
- Zalo incident 23/12 morning: the 22/12 slot fix was saved as a draft only, so the live version `361ba1da` still matched `snap_time` to the slot label and the 09:45 run (5462) did not send (09:25 slot, `snap_time` 09:35). Version `3bb3ec7e` (slot by raw observation time) was published at about 09:48 ICT; 10:45, 11:45, 13:45 and 14:45 sent the right slot. A manual run (5465) delayed by an n8n restart resent the 10:25 photo at 11:09. Over 31 slots 15–23/12 the V4.17 feed published 14.5–17.9 minutes after xx:25, at least 2.1 minutes before the xx:45 Zalo run.
- ADR-025 on release 14:25 (`20261222T072720Z-2535f89b`), rebuilt with the branch code:
  - SSI changes 10/17/11 decisions (v4.17/v4.18/v4.19); the score-sum identity holds on 300/300 rows;
  - new display fields cover 100/100 (foreign room 98/100: SSI returns it blank for GVR and HT1);
  - Gen 6 dry run on the same release passes its check step (ADR-025 tests on real vnstock) and its candidate validation;
  - same-code parity (run 51026723492, SSI rebuilt in the job once): PASS, 0 signal, score, decision and display mismatches on 100 symbols × 3 profiles × both bases.
- Zalo lookup bot (`CGhTm7NrZfXcIAPB`) shows the extras lines, the guard and the valuation block (pinned test execution 5457; published version `a5ae9eda`). The bot still works on the old feed.
- ADR-026 on the same release (`20261222T072720Z-2535f89b`):
  - the same feature rows scored with the ADR-025 code and the ADR-026 code: 7/5/7 decisions change (v4.17/v4.18/v4.19); `fund_core` rises for 72 symbols and falls for 28; P/E and P/B cover 100/100;
  - Gen 6 dry run 51032502452: 85 checks on real vnstock OK (incl. `test_fund_core_valuation`), candidate `PASS_DEGRADED`, same-code parity PASS with 0 signal, score, decision and display mismatches (valuation inputs included) on 100 symbols × 3 profiles × both bases;
  - dashboard and Zalo bot (published `ab52001d`, pinned test 5458) say P/E and P/B count only when the row's `signal_definitions.fund_core` names the bands.
- ADR-028 (no scoring change): `scripts/forward_ic_snapshot.py` (stdlib) computes the official forward IC (daily-last row per symbol, Spearman per day with ≥5 symbols, mean over ≥3 matured days) by factor, signal, industry and the marginal regression, matching the official evaluator exactly on the same input. SSI writes it into `output/serving/ssi/current/ic.json` from SSI rows only; Gen 6 into `output/serving/vnstock6/current/ic.json` from its own ledger. `/ic` no longer reads the Supabase `v4_ic_metrics` mirror (frozen since 10/11); `/ssi/ic` shows the same tables. Gen 6 `evaluate()` now divides by the signal-day close of the same bar series (it used the unadjusted snapshot price, which gave false returns for 7 symbols with corporate actions, 86 of 2,600 v6.4.18 rows). Dry run to 22/12: `score_trade` 5-session IC v4.18 SSI +0.059 (20 days), Gen 6 +0.058 (21 days).
- ADR-029 on the daily release `20261222T114711Z-6086b1c3`:
  - SSI rescored with the new code against the published rows: 24 financial symbols change score, 3/5/6 decisions change (v4.17/v4.18/v4.19-shadow); the 8 other financial symbols keep their score;
  - Gen 6 dry run 51063334678 (`publish=false`, SSI rebuilt by the same code in a temporary step, removed before the PR): 95 checks OK, candidate `PASS_DEGRADED` as in production, `single_input_growth_symbols` 32 → 0, production-basis parity 0 signal, score, decision and display mismatches on 100 symbols × 3 profiles (display now includes both YoY inputs).
- Web QA on a local production build with the repo data (Playwright, 1280 and 390 px): 12 pages × 2 widths return 200 with no JS errors. Fixed: every history row linked to a 404 (the drill-down only searched the old v2f ledgers); `/history` scrolled 69 px sideways at 390 px; the drill-down scrolled 13–40 px. `/config` anonymous → `/login`; Promote 403 for a non-owner and for another origin.
- Fundamental IC gap (audit §15.2): Gen 6 +0.089 vs SSI +0.053 (5 sessions, 2,500 common symbol-days) with identical returns; the whole gap comes from the factor values of 16–27/11 (rank correlation 0.75–0.84 then); from 21/12 the two factors are identical. No change.
- First production daily with ADR-029, run right after the merge (22/12 22:05–22:42 ICT, release `20261222T143200Z-062ea9c3`): SSI `ssi-signal-defs-6` / Gen 6 `gen6-signal-defs-5`; 32/32 financial symbols carry revenue YoY in both engines; exactly the 24 financial score changes and 3/5/6 decision changes measured in ADR-029; pipeline parity 0 on 3 profiles; live `/api/dashboard-parity` PASS on the production basis (BUY 41/62/50); gate session 22/12 clean with 6 measurements. Found and fixed on the way: Gen 6 kept the earlier 15:00 daily batch when a session had two (PR #173), and the parity API compared different releases sharing the 15:00 label (PR #174). Details: audit §15.4.
- ADR-027 (no scoring change): the remaining old v4 differences (Williams %R, Bollinger, EMA200 stretch, RS 20d, 52-week distance and drawdown bands, growth bands, supergroup confluence, `of_phasefix` in HOLD) were measured with `scripts/diag_v4_band_ic.py` on two samples, the old v4.18 ledger (17/09–10/11/2026; old functions reproduce 16,800/16,800 stored scores) and the SSI ledger (13/11–22/12/2026):
  - the old bands beat the current ones on no signal in either sample; confluence goes one way in each sample (old ledger −0.060 vs +0.018, SSI +0.081 vs +0.043);
  - restoring them would change 10/29/3 decisions on the 22/12 14:25 run (v4.18 BUY + STRONG BUY 59 → 47), so the current definitions stay;
  - IC changes sign between the samples: mean-reversion group about −0.09 then +0.05, v4.18 `score_trade` −0.076 then +0.059; no weight change, the 29/12 cohort IC check keeps measuring.

## In progress

- ADR-033 Analysis tab (E9.33): `scripts/signal_outcome_analysis.py` writes `analysis/{version}.json` for SSI (on the raw release's own bars) and Gen 6 (on `output/ohlc`). Daily-last BUY rows, v4 definitions (+6%/−4% and +3%/−3% within 16 calendar days, same-bar hit counts as SL, MFE/MAE over 10 bars). Gen 6 Buy tab gains expectancy and industry IC, and its robustness now survives intraday runs. SSI History shows regime. Live since the 13:25 run on 23/12: both engines publish the file, Gen 6 robustness survived the intraday run (40/57/21 rows).
- E9.34: the Buy tab freshness banner is computed in the browser only (no more React #418 hydration error); the "Trạng thái flow" page (`/vnstock6`) shows the Gen 6 retirement gate from `comparison/gen6-retirement-gate.json`, and the 09/11 vnstock probe and the two pre-standalone SSI v4.18 panels sit in a dated archive section.
- E9.35 (ADR-034): Vercel's Hobby cap of 100 deployments a day was reached at 14:43 ICT on 23/12 (main 49, `claude/**` branches 51 in the previous 24 hours; ignored-build cancellations count). `web/vercel.json` now turns off automatic deployments for `claude/**`; main deploys as before and PR builds are checked by the Web quality gate. Owner decision 23/12: stay on Hobby (no Pro upgrade); production waits for the cap to lift, then `2bb194f48` (or a newer main commit touching `web/` or `output/serving`) is deployed. The cap lifted between 08:16Z and 08:52Z; `2bb194f48` was deployed to production at 10:44Z (READY 10:47Z), parity PASS on all three profiles at the 14:25 observation.
- E9.36: a logged-in check of all 12 production tabs at 1280 and 390 px on 23/12 found every view returning 200, with no horizontal overflow, no console errors and no failed `/api` calls. Four display mismatches were fixed. (1) The header badge read Supabase `v4_runs`, which stopped on 10/11/2026, so every tab showed `v4.18 · gate 7`; it now reads the active engine's pipeline output. (2) The Gen 6 banner showed a hardcoded `6.0.0`; the serving script now records the installed `vnstock`, `vnstock-oapi` and `vnstock_quant` versions and the web passes them through. (3) The Gen 6 Phân tích tab had no page title. (4) The SSI Buy tab now shows the observation time next to the date. Open point for the owner: the IC tab marks the pipeline's `primary_version` as current, which is `v6.4.18` for Gen 6 but `ssi-v4.19-shadow-independent` for SSI.
- ADR-032 paper portfolio (E9.31): SSI `ic.json` carries `paper_portfolio`. It compares the BUY basket and the top score quintile with the equal-weight universe, net of a 0.40% round trip (`config/paper_portfolio.json`), with Newey–West t. Every row is "insufficient" until 20 independent windows (D+5 ≈ 100 sessions). First numbers, D+5 net: v4.17 −0.54%, v4.18 −0.14%, v4.19-shadow −0.61%. No default, threshold or weight change from it before E9.32.
- ADR-031 (E9.27–E9.29): `pipeline_failure_alert.yml` opens one `pipeline-failure` issue per failing production workflow and cadence and closes it on the next success. The trade tape runs as a morning leg (to 11:35, resumable checkpoint) and an afternoon leg (resumes, writes the session final). The first live two-leg session is the next trading day after the merge.
- ADR-030 shadow (E9.24): SSI records `idio_vol_60` (VNINDEX-residual volatility over the 60 sessions before the signal date) and `score_trade_lowvol` (±4 points, bands 1.5%/2.0%) with `production_effect: false`. `/ssi/ic` compares both scores on the same rows. Promotion test after ≥ 30 D+5 days (E9.25, early 02/2027): IC5 gain ≥ 0.005, better on ≥ 55% of days, `idio_vol_60` IC5 negative, v4.17 and v4.18.
- Retirement gate count: 1/10. Session 22/12 is clean: 7 measurements, the last being the n8n 23:30 daily (release `20261222T163220Z-9e7a4d1d`), all with 0 mismatches.

## Known issues / technical risks

- Illiquid symbols stay `tape_thin` (< 30 active trades): at 13:25 BWE 22, KDC 12, SJS 1 active trades by 13:21, so `depth_wall` is missing for these 3 in both engines (17/17 coverage 97/100). SJS was absent from the 09:25 serving and present from 13:25.
- Proprietary flow lags 1 session (accepted by the owner): the 22/12 daily carries `proprietary_as_of` 21/12 on 100/100 symbols. The earlier "2 sessions" note miscounted (21/12 Monday received 18/12 Friday, also 1 session). E9.15 closed.
- `snap_time` is not always the slot label (10:25 slot → 10:30, 13:25 → 13:30, 11:25 → 11:25). Consumers identify a slot by the observation time in `raw_release_id`.
- HT1/NT2/PC1 Q3 BCTC not yet published by FHSC (HT1's newest quarterly FHSC row is Q2/2026); the daily re-checks every evening.
- Gen 6 sell-word list includes accented "bán", SSI's does not; no effect on current FHSC labels, parity would flag a change.
- ADR-023: the daily reuses only an order book observed by 14:45 (normally the 14:25 run's closing-auction book). If no in-session book exists, the wall is left unscored rather than read from a post-close book.
- Legacy Supabase mirror: `sync_data_daily.yml` (`v4_*` tables, archived in `.github/workflows-archive/` since ADR-031) last ran 10/11/2026. No page shows it: the `v4_*` code paths in `/buy`, `/history`, `/history/[id]` and the chart API run only for source `supabase`, which `parseDashboardDataSource` no longer accepts, so every page reads GitHub serving (Gen 6 by default, SSI under `/ssi`).
- Supabase advisor: leaked-password protection is off. It needs the Pro plan and the organization is on Free (E9.30, owner decision). The other advisor findings belong to other apps in the shared project.
- Repository growth: SSI raw releases add about 250 MB a week with no retention, and the largest file (`output/history/v2f_predictions_v4/2026-10.jsonl`) is 99.4 MiB against GitHub's 100 MiB limit. Owner decision pending (review 23/12).
- n8n `gy5bMCRrABkdbjEc` keeps GitHub tokens, the Zalo bot token and the Browserless token in node parameters (legacy nodes included), and `CGhTm7NrZfXcIAPB` keeps the Zalo bot token in its send URL. Owner decision 22/12: no rotation (E9.14 closed); accepted risk.
- FHSC statement fetches through vnstock occasionally fail with `VNSTOCK_SOURCE_NETWORK` on the first try (seen on both the old and new vnstock stacks, 22/12); the BCTC refresh keeps the previous values and `gen6_failed_bctc_retry.yml` retries.

## Important decisions and constraints

- Read CLAUDE.md golden rules. Official numbers come from Python only; no hardcoded weights, gates or versions in `web/`.
- Owner decisions 21–22/12: ADR-017 (no shadow for insider v2 / tape depth), ADR-018 (same observation, separate runs), ADR-020 (partial tape), ADR-021 (BCTC deadline in the daily cycle), ADR-022 (Gen 6 same definitions + 10-session gate), ADR-023 (daily order book observed before the 14:45 close), ADR-024 (vnstock upgrade without waiting for the gate, measured identical first), ADR-025 (old v4 parts restored without shadow), ADR-026 (hybrid: P/E and P/B bands join the six-ratio `fund_core` mean, no shadow; labels `ssi-signal-defs-5` / `gen6-signal-defs-4`, calculation 2.9.0 / 1.3.0), ADR-027 (keep the current band shapes and confluence; the old v4 ones give no forward-IC gain).
- Owner standing instruction 22/12: finish work end-to-end: merge own PRs once CI is green, deploy Vercel, verify live, then list pending tasks.
- Never rewrite published predictions; a same-release Gen 6 rerun replaces rows by prediction id, so do not rerun a release only to pick up a code change.

## Next recommended work

- E10 is complete (E10.5–E10.7 closed 23/12, ADR-036). Re-capture by hand before **21/03/2027** only if SSI starts using a variant or symbol the golden lacks. Using any wave-2 output in scores needs IC, a ≥ 30-session shadow and owner approval.
0. ~~First two-leg tape session~~ Done 23/12: morning leg committed at 11:35 with `final: false`, afternoon leg resumed and closed at 14:50 with `final: true` (100/100 symbols complete, 197,237 ticks, no gaps); 13:22/14:22 snapshots published. The first real failure (`pages.yml`, 13:45, transient GitHub artifact error) opened one alert issue (#180) that closed itself on the 14:45 success.
1. Follow the ADR-030 shadow table on `/ssi/ic`; at ≥ 30 D+5 days apply the promotion test (E9.25). Next cycle after that: the mean-reversion weight review (E9.26; forward IC5 +0.007, 2-year −0.011).
2. Watch each session's ledger line until 10/10 (scheduled checks: 22/12 07:56Z Zalo 14:45 send, 08:05Z tape, 18:30Z daily incl. first BCTC refresh on vnstock 6.0.4; 29/12 cohort IC; 06/01 gate + newer vnstock probe).
3. Owner action: decide whether to delete the Supabase fallback code paths and stop the stale `v4_*` mirror (since ADR-028 no page needs it while the serving IC files load).
4. After the gate: owner decides the dashboard default (SSI) and n8n `engine=ssi` (E9.10).

## Verification status

- Local (ADR-030 branch): pytest 415 passed, only the 8 known stub failures; source-boundary list 204 tests OK (13 new in `tests.test_low_vol_shadow`); web `tsc`, eslint and `next build` clean; visual check of the `/ssi/ic` shadow table and the drill-down line at 1280 px and 390 px (0 page overflow). Rescoring release `20261222T143200Z-062ea9c3` with the new code: 300/300 rows keep score, decision, signals and factors.
- PR #163 (ADR-024) CI: source-boundary `verify`, `ssi_without_gen6`, Gen 6 `tests`, Vercel preview: all PASS; merged `238b6f8a7`.
- PR #156 CI: source-boundary `verify` ×2, `ssi_without_gen6`, Gen 6 `tests` (incl. `test_vnstock6_signal_definitions`, `test_validate_vnstock6_candidate`), Vercel preview: all PASS.
- Local (ADR-029 branch): pytest 399 passed, only the 8 known stub-environment failures (pass in CI on real vnstock); source-boundary list 188 tests OK; `validate_ssi_standalone` passed; web `tsc`, eslint and `next build` clean.
- Vercel production `dpl_3Rwptvr7meFhonQuKswpSHnLPpnv` READY for merge `0caf5c801`; `/api/dashboard-parity` PASS at 09:59 ICT on 09:25 data.

## Recent substantial changes

- 23/12 ADR-036: E10 wave 2. E10.5 found the backtest group uncaptured and nested portfolio values lost by the encoder; both re-captured on the frozen inputs (10:47 UTC, 0 errors). New stdlib modules `micro`, `portfolio`, `cdl`, `backtest`; `hurst_rs` matched. E10.7 measured: library EMA/ATR change `overext_ema` by ≤ 0.0117 points and no VN-Index regime state in 120 sessions, so the scorer stays as is.
- 23/12 ADR-035: SSI calculation foundation (E10.1–E10.4). Golden captured 07:33 UTC on release `20261223T062701Z-42d04f5e`, 0 capture errors. Remaining differences have causes: the reference does not read some SSI lines (term deposits, associates, SBV/interbank) and reports zero tax; `bbwp` ties (2 points); MWG +6.79% session counted as a limit hit by SSI only (198 points); `hurst_rs` not matched yet.
- 23/12 ADR-033, from the 10-tab dashboard check: Today, History, IC and Buy were in sync on both engines (11:25, same release, parity 0 mismatches); the Analysis tab was empty on both. Gen 6 outcomes lacked `t0_close`/MFE/MAE, Gen 6 intraday runs wiped daily diagnostics because they read the uncommitted `output/serving/current`, and SSI built the tab in TS with null outcomes. Both engines now publish a Python-computed analysis file.
- 23/12 ADR-031 and ADR-032, from the data-backed repo review: production-failure alert issues; trade tape in two legs; 13 workflows with no run in 30 days archived; paper portfolio on `/ssi/ic`. Supabase leaked-password protection is blocked by the Free plan (E9.30).
- 22/12 n8n 23:30 daily (release `20261222T163220Z-9e7a4d1d`) is the first production run with ADR-030. The SSI scoring step uses the latest main, which already included PR #176. `idio_vol_60` is present on 300/300 rows; production scores are unchanged (0/300 versus `143200Z`); pipeline and live parity PASS; Vercel READY for both publishes. Audit §15.5 and §16.6.
- 22/12 ADR-030: indicator review (audit §16). Unused feed indicators (RSI, Stochastic, MACD, CMF, EMA gaps, OBV) duplicate the mean-reversion group or carry no signal; liquidity was strong forward but absent over 2 years. Low idiosyncratic volatility is the only candidate with 2-year IC5 −0.067 (t −3.54), low overlap with current scores and a forward gain when added (v4.18 IC5 0.049 → 0.062). It runs as an SSI shadow; Gen 6 and parity unchanged.
- 22/12 ADR-025: SSI and Gen 6 restore four parts of the old v4 scorer:
  - the foreign trend/acceleration term in `ff_net`;
  - five-band `vol_ratio_h` in HOLD breakout;
  - intraday foreign flag ±3 and tape buy pressure ±4 (v4.17/v4.18 only);
  - the extras guard.

  Labels are `ssi-signal-defs-4` and `gen6-signal-defs-3`, with Gen 6 calculation label 1.2.0. The SSI feed and dashboard add market cap, P/E, P/B, EPS, foreign room and absolute BCTC figures, for display only.
- 22/12 ADR-024: Gen 6 on vnstock 6.0.4 / vnstock-oapi 0.1.5 / vnstock_quant 1.3.0. Old and new stacks measured identical on 128×8 indicators, 97×6 stored-statement ratios and 14×12 live FHSC fields; dry run parity with SSI 0. New probe `vnstock6_upgrade_probe.yml`.
- 22/12 n8n `gy5bMCRrABkdbjEc` (Zalo group photo) re-activated on the SSI V4.17 feed (`output/serving/ssi/current/today/ssi-v4.17-independent.json`): 09:45/10:45/11:45/13:45/14:45 ICT weekdays, waits up to 3×5 min for the slot to publish, never resends an old slot. The legacy v2f dispatch is no longer called.
- 22/12 PR #161: scoring-version selector shrinks on phones (6 pages no longer scroll sideways at 390px).
- 22/12 E9.9: SSI forward IC split by definition version, regime method and tape quality (`scripts/ic_cohorts.py`, official Spearman daily-mean, daily-last); table on `/ssi/ic`.
- 22/12 ADR-023: shared raw reader takes the daily order book only from books observed by 14:45 (affects days with an evening re-run, e.g. 21/12).
- 22/12 PR #156 (ADR-022): Gen 6 production insider/depth definitions, legacy view, parity by basis, retirement ledger/gate, tape-bundle data-quality check, insider/tape dashboard labels.
- 22/12 PR #155 (ADR-021): BCTC deadline in the daily cycle.
- 21/12 PR #154: reused order book labelled as cache (fixed 300 display mismatches); BCTC signatures kept after full refresh.
- 21/12 PR #152 (ADR-020): partial trade tape for depth_wall, explicit exclusion reasons.
- 21/12 PR #150/#151 (ADR-019): live regime, Silver `vnstock_quant` every run, SSI units aligned to Gen 6.
