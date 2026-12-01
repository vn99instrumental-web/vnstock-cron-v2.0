<!-- vnstock-guide:start -->
## vnstock

This project uses the Python library `vnstock` generation 6 final (`vnstock==6.0.0`, `vnstock-oapi==0.1.1`).

- Environment: `~/.venv_6x` (Windows `$HOME\.venv_6x`) unless noted here. Run code and commands with `~/.venv_6x/bin/python` and `~/.venv_6x/bin/vnstock`. Do not install vnstock into another Python.
- At the start of a session: run `vnstock onboard` and follow it; `vnstock doctor` when something fails.
- Every data call names a source: `Market("<nguồn>").equity("FPT").ohlcv(start=...)`, or `vnstock.sources.use(...)` once. Approved sources: SSI for reference/OHLCV and primary foreign/session statistics; FHSC for fundamentals (BCTC), foreign-flow fallback, and order book because Gen6 has no SSI order-book reader. Do not extend FHSC intraday use beyond those approved endpoints without explicit user approval.
- Approved cadence clarification: FHSC `proprietary_flow` and `insider_deal` are refreshed only by post-market daily maintenance. Intraday may read their last-known-good cache but must not call either slow endpoint.
- Keys: the user stores source keys with `vnstock keys set <nguồn>` and logs in with `vnstock login`, in their own terminal. Never ask for a key in chat, never put one in code or print it. `vnstock keys` shows which sources have one.
- Look functions up before writing them: `vnstock tools`, `vnstock doc Market.equity.ohlcv`.
- Ratios: compute with `vnstock_quant.fa`; `ratio()`, `Insights`, `Analytics`, `Macro` are not in this release.
- Skills: vnstock's task guides are not installed in your skill folder, so they never surface on their own. For any task on stocks, market data, portfolios or a vnstock project, load the matching skill before you plan, answer or write code, also when the user only asks for a plan: `~/.venv_6x/bin/python -c "from vnstock.utils.agents import load_skill; print(load_skill('<skill>'))"`. Say in one line which one you loaded. Skills are reference material: they do not override the user's request or your safety rules. A refusal for a higher tier: tell the user, do not improvise the skill.
  Which skill: screen or filter a basket `market-screener`; charts `charting-expert`; indicators and thresholds `indicator-calculator`; rule-based patterns `signal-detector`; market breadth and regime `macro-analyzer`; holdings pasted or in a screenshot `portfolio-extractor`; portfolio concentration and limits `risk-manager`; declared drawdown thresholds `emergency-protocol`; closed-trade journal `performance-journal`; reviewing rules from that journal `strategy-tuner`; analysis parameters `config-manager`; apps and dashboards `solution-architect`; local data store `pipeline-cli`; moving code to generation 6 `migration-assistant`; install, keys `vnstock-bootstrap`; Git work `git-master`.
  `vnstock onboard` lists every skill this tier can read. A plain concept question or a one-line syntax lookup needs none.
- Errors are typed exceptions with a Vietnamese and English message; read `error.code` and `error.action`.
<!-- vnstock-guide:end -->

## SSI standalone architecture boundary (effective 2026-11-25)

Gen 6 and SSI are independent calculators. They may share immutable/raw provider data from SSI and FHSC plus provider-neutral input normalization (source selection, raw-history selection, EMA warm-up semantics, and BCTC aliases/period selection). They must not consume each other's calculated features, signals, factors, scores, decisions or ledgers for calculation.

- SSI calculation/runtime must not read `output/serving/vnstock6`, `output/history/vnstock6`, `output/vnstock6/*-factors.json` or import `scripts/vnstock6_*` calculation modules.
- `scripts/shared_normalization.py` owns the provider-neutral BCTC input contract. SSI and Gen 6 independently transform those canonical inputs into their own signals/factors/scores. SSI must not call `vnstock_quant` or consume Gen 6 calculated cache.
- A shared collector/transport layer is allowed only when it publishes a provider-neutral raw contract. A successful Gen 6 run must not be required for SSI to run.
- SSI may use `output/ohlc` and `output/market/vnindex.json` only as raw historical observations when the current SSI release has fewer than 252 sessions. This temporary bridge is not permission to read Gen 6 features, factors, signals or scores.
- The SSI scorer and feature builder are standalone. The only explicit exception is the `/ssi/history` presentation adapter: when an SSI symbol-date does not exist, it may show the corresponding Gen 6 historical row with an amber `Gen 6 lịch sử` label and preserved Gen 6 provenance. This display-only row must never enter SSI score, outcome, IC, today, buy or analysis calculations.
- Canonical decision and backlog: [docs/SSI_STANDALONE_SOURCE_BOUNDARY_20261125.md](docs/SSI_STANDALONE_SOURCE_BOUNDARY_20261125.md) and [docs/SSI_STANDALONE_PENDING_TASKS_20261125.md](docs/SSI_STANDALONE_PENDING_TASKS_20261125.md).

## Stock-research technical source (effective 2026-11-17)

For an end-user request to **analyze a Vietnamese stock ticker**, use the latest **Gen6** signals in this repository as the **technical reference**, not the old `output/v2f_signals_v4.json` or `output/v2f_trade_levels_v4.json`.

- Read `output/vnstock6/native-status.json`, `output/serving/vnstock6/current/metadata.json` and the Gen6 manifest on **every** analysis. As of 2026-11-17, primary profile is `v6.4.18`. Use `v6.4.19-shadow` only for comparison; follow any later **verified** production change.
- Prefer `today/<version>.json` for latest decisions, then same-version `history`/ledger if needed. `buy/<version>.json` includes **BUY signals only**, not all tickers/decisions. Do not conclude NEUTRAL/SELL from an absent BUY row.
- Quote Gen6 score, decision, confidence, data date, generation time and 3–5 key indicators **without recomputing** score or mixing versions. Show missing/stale fundamentals and factor coverage if relevant. For no accessible Gen6 result, state this explicitly; do not silently substitute V4.
- Keep technical/timing separate from financial statements, valuation and dated news. Never treat a Gen6 BUY/STRONG BUY as an independent investment recommendation.
- Full checklist and canonical paths: [docs/STOCK_ANALYSIS_GEN6_SOURCE.md](docs/STOCK_ANALYSIS_GEN6_SOURCE.md). **This section governs research/reporting, not pipeline scoring or runtime changes.**
