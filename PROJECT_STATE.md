# Project state — Gen6 và SSI tách biệt end-to-end
> Current handoff note: repository tests now total 64 focused PASS plus SSI standalone boundary PASS. The live n8n workflow ID is still the existing `RPjyobbCgj9dcOLM`; retarget/import and one current-session production run remain required before marking the new orchestration LIVE.
## Update 2026-12-02 - canonical raw, independent calculators

- n8n export now dispatches `.github/workflows/unified_raw_gen6_ssi.yml` for intraday/daily/weekly. The orchestrator collects direct SSI/FHSC provider raw exactly once, persists it, then runs Gen 6 before SSI with the same `raw_release_id`.
- Canonical provider raw remains in the SSI-owned immutable namespace `output/ssi/raw`. This is provider payload only: no Gen 6 feature, signal, score or decision is stored there.
- Gen 6 remains an independent vnstock/vnstock_quant calculator. It can still run natively without `raw_release_id`; when the unified flow supplies one, `scripts/vnstock6_raw_adapter.py` reads the canonical raw and performs Gen 6 calculation without a second provider collection.
- SSI remains standalone end to end: direct collector, raw/bootstrap, normalization, feature/scoring code and serving do not import vnstock or consume Gen 6 calculated artifacts. Running SSI alone keeps working when Gen 6 is disabled.
- SSI publication can be gated on exact current-release parity only in the `engine=both` flow. Standalone SSI retry/run keeps this gate disabled. A Gen 6 failure does not prevent SSI calculation from running.
- Price contract is now kVND in both calculators and dashboards. Direct SSI OHLCV is converted once from VND; turnover remains VND billion. Intraday bars are sorted chronologically before daily collapse so the latest bar supplies close.
- SSI `securitiesSummary` now uses slash-formatted dates; this addresses provider error `400213` for foreign flow/session stats and restores the same-session trade-size input required by liquidity-wall scoring.
- Existing 90-day incremental collection is retained for speed. Older SSI history continues to come from the immutable one-time bootstrap; no recurring backfill is introduced.
- Dashboard adapter uses the same Gen 6 components/format, normalizes legacy VND display values defensively, preserves the real depth missing reason, and keeps missing metrics amber.

### Verification completed locally

- 25 collector/raw-feature tests passed.
- 17 orchestration/raw-adapter/parity tests passed under the required Gen 6 venv.
- Offline calculation replay from raw `20261202T080625Z-a48473f9` produced 100/100 Gen 6 rows and 100/100 SSI rows without provider collection.
- Exact serving parity was not evaluated on that replay because its market date was 2026-12-01 while current serving was already 2026-12-02; the monotonic gate correctly prevented using the stale release as current serving.

### Pending production evidence

- Import/activate the updated n8n export or point the existing live nodes to `unified_raw_gen6_ssi.yml`.
- Run one new current-session unified workflow, require the current-release parity report to pass, then verify both Vercel views.
- Confirm live `securitiesSummary` coverage; if SSI still rejects the endpoint, keep depth/flow null and amber with the provider error recorded.

Cập nhật: 2026-12-02. Repository canonical duy nhất: `vn99instrumental-web/vnstock-cron-v2.0`.

## Project summary

- Gen6 tiếp tục chạy collector/calculator bằng vnstock Gen6 và ghi namespace Gen6.
- SSI có collector SSI/FHSC direct, raw history/cache, normalization, EMA/BCTC, 17-signal scoring, health và serving riêng; tắt hoặc lỗi Gen6 không chặn SSI.
- SSI hỗ trợ `4.17`, `4.18`, `4.19`; dashboard mặc định `ssi-v4.19-shadow-independent`.
- Hai engine dùng cùng ưu tiên nguồn (SSI trước, FHSC fallback) và cùng signal contract để so sánh, nhưng không truyền feature, signal, score, decision hoặc calculated artifact cho nhau.

## Architecture snapshot

- Workflow production: `.github/workflows/gen6_e2e_production.yml` và `.github/workflows/ssi_e2e_production.yml`.
- Mỗi workflow có concurrency, failure boundary, raw/calculation storage và health riêng.
- SSI collect đúng một lần rồi persist raw trước khi calculate cả ba profile. Retry truyền `raw_release_id` để không recollect.
- SSI raw namespace: `output/ssi/raw`; serving: `output/serving/ssi`; health: `output/calculation-status/ssi.json`.
- Valid raw cũ vẫn được lưu, nhưng monotonic gate chặn calculate/publish nếu `candidate signal_date < current serving signal_date`.
- n8n là scheduler; các workflow production không có GitHub schedule.

## Data and cache policy

- Market/realtime: SSI direct là nguồn ưu tiên.
- Endpoint SSI không có và slow-data/BCTC theo cadence: FHSC direct.
- Runtime cache chỉ dùng raw trong namespace của engine đó; không đọc calculated output của engine còn lại.
- Lịch sử trước `2026-12-01` được copy một lần vào SSI-owned immutable bootstrap `history-20261201-41d73d1c`.
- Bootstrap gồm OHLC/VNINDEX và snapshot slow-data SSI/FHSC lịch sử: BCTC, proprietary flow, insider. Runtime không mở source path cũ; `runtime_gen6_dependency=false`.
- BCTC tiếp tục lọc PIT theo report period không vượt signal quarter. Order book/depth không fallback khác phiên.
- Missing data giữ `null`, dashboard highlight vàng; không đổi missing thành 0 hoặc lấy signal/score Gen6 bù.

## Production evidence

- PR #83: monotonic serving gate, merged SHA `89dcf38cd70ab3b0120df16b2cad1defb3dde850`.
- PR #84: SSI-owned slow-data bootstrap và chuẩn hóa nested FHSC payload, merged SHA `87667910ab84dd6033260f4c754bd13604e4dbe2`.
- SSI calculation-only run `46923007982` PASS từ raw `20261202T073115Z-b51a5a2e`; persist raw skipped, không provider call; calculate 84 giây, publish và Vercel revalidate PASS.
- SSI serving: signal date `2026-12-02`, 100 symbols, primary 4.19, minimum coverage 13/17.
- Gen6 health: run `46838096324`, signal date `2026-12-02`, success.
- Pair health schema 2: `PASS`; `INPUT_DRIFT` là non-blocking vì hai collector/raw release độc lập.

## Current data coverage

Read-only audit trên raw đang serving sau bootstrap:

- 45 mã đạt 16/17; phân bố: 3 mã 13/17, 16 mã 14/17, 36 mã 15/17, 45 mã 16/17.
- Gap toàn bộ 100 mã: `depth_wall`, do SSI session-stats lỗi và FHSC active-session mới nhất là 01/12 trong khi signal date là 02/12. Fail-closed đúng chính sách same-session.
- Gap theo coverage provider: `cf_core` 36 mã, insider 28, growth 6, proprietary 3, foreign 2, fundamental 2.
- Đây là provider/session coverage gap, không phải thiếu công thức SSI hay runtime dependency Gen6.

## Operations

- Intraday thứ Hai–Sáu: 09:25, 10:25, 11:25, 13:25, 14:25 (Asia/Ho_Chi_Minh).
- Daily thứ Hai–Sáu: 15:05.
- Weekly Chủ nhật: 07:15; SSI weekly thu BCTC/slow-data mới.
- n8n workflow live `RPjyobbCgj9dcOLM` active với ba trigger và dispatch compatibility workflow; dispatcher fan-out sang hai workflow độc lập.
- Không activate workflow schedule thứ hai vì sẽ duplicate provider calls.

## Verification status

- 59/59 focused tests PASS.
- SSI standalone boundary PASS.
- Security review: không có finding; secrets không nằm trong repo/bootstrap/log/client.
- Bootstrap kiểm size/SHA-256, path traversal, symlink, cutoff và immutable contract.
- Vercel production smoke: `/ssi`, `/ssi/today`, `/today` trả HTTP 200 và redirect đúng tới `/login?next=...`; title `VNStock Signals`.

## Known issues / next work

- P2 external: đổi n8n live từ compatibility hop sang direct fan-out khi workflow `availableInMCP=true` hoặc có quyền UI/API sửa definition. Hiện tại không ảnh hưởng isolation, chỉ thêm một dispatcher run.
- P2 monitoring: theo dõi SSI session-stats/FHSC active-session cùng phiên để `depth_wall` hết vàng; không dùng cache khác phiên để ép đủ 17/17.
