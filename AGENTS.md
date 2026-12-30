<!-- vnstock-guide:start -->
## vnstock

This project uses the Python library `vnstock` generation 6 final (`vnstock==6.0.4`, `vnstock-oapi==0.1.5`, `vnstock_quant==1.3.0`; pinned in `.github/workflows/gen6_e2e_production.yml`, ADR-024).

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

The vnstock section above concerns Gen 6 only. SSI code (`scripts/ssi_*.py`, `scripts/ssi_quant/`) must not import `vnstock`, `vnstock-oapi` or `vnstock_quant`.

## Gen 6 benchmark và SSI standalone (effective 2026-12-04, cập nhật 2026-12-29)

### Source boundary (ADR-018, in production since 2026-12-21)

- SSI is the only collector: it reads SSI and Finhay (FHSC) directly, persists one immutable raw release per run, then calculates indicators, scores and decisions with its own code. Gen 6 formulas and outputs are a read-only specification and test benchmark, never an SSI runtime input.
- Gen 6 calculates on the raw release SSI persisted in the same cycle, with its own `vnstock_quant`/profile code, and keeps its own cache, ledger and serving. It collects natively through `vnstock` only when SSI produced no release in that cycle.
- SSI must continue collecting, calculating, publishing, and serving when Gen 6 is disabled or fails. Parity/drift checks are observational and must not gate SSI publication.
- The only exception for Gen 6-origin material is a one-time, immutable, past-only bootstrap copied into SSI-owned storage before its cutoff. Current and future SSI values cannot be copied or calculated from Gen 6.
- How one run works, step by step: [docs/vnstock6-flow.md](docs/vnstock6-flow.md).

Đây là invariant bắt buộc khi sửa pipeline hoặc dashboard:

- Gen 6 tiếp tục chạy với `vnstock_quant` và cache riêng; là benchmark một chiều về coverage, format, chỉ báo và scoring. Chủ dự án quyết định giữ Gen 6 (ADR-065).
- Không được làm giảm hoặc null dữ liệu Gen 6 để ép parity với SSI.
- SSI runtime phải chạy khi Gen 6 tắt/lỗi. SSI chỉ đọc `output/ssi/raw`, SSI-owned last-known-good/history bootstrap, config và module SSI.
- Hai bên chỉ dùng chung raw SSI/Finhay do SSI thu. Feature, signal, factor, score và decision không được truyền giữa hai engine để tính current score; ngoại lệ duy nhất là immutable past-only bootstrap trong namespace SSI nêu dưới đây.
- `scripts/migrate_ssi_history_bootstrap.py` chỉ là migration thủ công một lần trước cutoff. Scheduled workflow bị cấm gọi tool này; runtime SSI không đọc lại Gen 6 sau migration.
- `scripts/migrate_ssi_serving_history_bootstrap.py` chỉ tạo một immutable display-history snapshot trong namespace SSI. Snapshot không refresh từ Gen 6, không tham gia current score/IC và scheduled workflow bị cấm gọi tool.
- `scripts/migrate_ssi_bctc_history_bootstrap.py` chỉ copy một lần annual CFO/net profit trước cutoff vào immutable SSI namespace; không copy score/signal/decision và runtime không bao giờ đọc lại Gen 6.
- BCTC sau cutoff chỉ lấy từ FHSC do SSI collector lưu. Lượt chốt ngày và lượt tuần refresh cả năm endpoint BCTC (ADR-015); lượt trong phiên chỉ dùng SSI-owned last-known-good và không lặp slow call.
- Khi chấm điểm: non-financial quarterly usable được ưu tiên; financial hoặc thiếu quarterly chọn kỳ mới nhất giữa annual và TTM bốn quý, FHSC thắng khi cùng period, history seed chỉ là dữ liệu quá khứ.
- Chạy lại phần tính thì truyền lại `raw_release_id` của lượt đó, cho cả SSI lẫn Gen 6; không recollect khi dữ liệu đầu vào còn hợp lệ. Missing SSI giữ null/highlight vàng.
- Phép so hai bên khai báo ở một chỗ, `config/gen6_ssi_parity.json`: mọi con số hai bên cùng đưa ra, 165 mục mỗi mã (ADR-072). Số mới mà hai bên cùng đưa ra phải được thêm vào danh sách trong cùng thay đổi. Không chép danh sách này sang nơi khác.
- Không tuyên bố parity nếu còn mục nào trong danh sách đó bị lệch hoặc nếu Gen 6 bị giảm coverage. Local parity không được ghi là production parity trước khi live API/UI/Vercel cùng PASS.
- Gen 6 is the one-way anchor. SSI must derive the same indicator/display contract independently and must never runtime-read Gen 6 calculated artifacts.
- Preserve observed `order_book_*` even when a wall cannot be scored. If average trade size or another denominator is missing, keep `s_depth_wall` and scored `depth_*` null/yellow; never null the Gen 6 observation to force parity.
- Canonical contract: [docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md](docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md).
- Current task list: [docs/build/TASKS.md](docs/build/TASKS.md). Hiện trạng: [PROJECT_STATE.md](PROJECT_STATE.md).

## Hoàn tất task: GitHub và Vercel

- Với task thay đổi repository, sau khi kiểm tra cần thiết PASS, commit và push lên GitHub. Nếu làm trên branch, tạo/merge PR sau khi các CI liên quan PASS; xác nhận commit cuối cùng có trên `origin/main`. Không coi working tree local hoặc branch chưa merge là đã phát hành.
- Project Vercel `trading-web` liên kết GitHub repo này và tự deploy production từ `main` khi commit chạm `web/` hoặc `output/industry_map.json`. Sau khi merge/push task có thay đổi ứng dụng, đối chiếu deployment production với đúng commit SHA trên `main`, chờ trạng thái `READY`, rồi kiểm tra endpoint/UI chịu ảnh hưởng. Commit chỉ có số mới không dựng lại web (ADR-052): kiểm bằng `/api/dashboard-parity`, release mới hiện trong khoảng 15 giây. Không kết luận deploy thành công chỉ dựa trên GitHub push hoặc workflow revalidate.
- Vercel có Ignored Build Step: commit chỉ sửa tài liệu hoặc chỉ có số có thể có deployment `CANCELED` với trạng thái GitHub `Canceled by Ignored Build Step`. Trường hợp đó ghi rõ commit đã push và production đang phục vụ deployment `READY` gần nhất; không gọi nó là bản build mới. Nếu commit đổi runtime mà bị ignore/cancel, điều tra và sửa trước khi đóng task.
- Ghi SHA GitHub, link PR (nếu có), Vercel deployment ID/trạng thái và kết quả kiểm tra production trong báo cáo cuối. Nếu CI, deploy hoặc kiểm tra live chưa đạt, giữ task ở trạng thái pending và nêu lý do cụ thể.
- Chi tiết và cách kiểm tra: [docs/RELEASE_PROCESS.md](docs/RELEASE_PROCESS.md).

## Stock-research technical source: SSI (effective 2026-12-30, ADR-075)

For an end-user request to **analyze a Vietnamese stock ticker**, take scores, decisions, indicators and price levels from the **SSI** screens of this repository. Gen 6 keeps running in parallel so that the owner can compare the engines on the dashboard; it is not a source for the analysis. Neither are the old signal files directly under `output/` (`v2f_*.json`, `signals*.json`, `trade_levels*.json`): their data stops on 2026-11-10 or earlier.

- On **every** analysis read `output/serving/ssi/current/metadata.json` on branch `serving-ssi` first (screens are not on `main`, ADR-056) and take the main profile from `primary_version`. Never hardcode a profile name. Raw link: `https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/metadata.json`. In a checkout: `python3 -m scripts.serving_branch restore ssi`.
- Find the ticker in `today/<primary_version>.json`. This file is over 1 MB, and the GitHub contents API returns such files **empty**: use the raw link or a checkout. No row means the ticker has not traded in this session yet (take its newest row in `history/<primary_version>.json` and say so) or is not one of the 100 tracked tickers. `buy/` holds BUY decisions only; an absent row there does not mean NEUTRAL or SELL.
- Quote score, decision, confidence, snapshot time and 3–5 key indicators **without recomputing** the score or mixing profiles. `collection_cadence: intraday` is provisional: say so. Every row carries `entry`, `stop`, `tp1`, `tp2`, SELL rows too; quote them only for BUY or STRONG BUY.
- If SSI cannot be read, state it. Do not substitute Gen 6 or old files, and do not invent technical numbers. Read Gen 6 only when the user asks whether the engines agree.
- Keep technical/timing separate from financial statements, valuation and dated news. Never treat a BUY as an independent investment recommendation: `ic.json` shows how well the score has ranked stocks so far.
- Field names, units, steps and a ready-made instruction text for other assistants: [docs/STOCK_ANALYSIS_SOURCE.md](docs/STOCK_ANALYSIS_SOURCE.md). **This section governs research/reporting, not pipeline scoring or runtime changes.**
