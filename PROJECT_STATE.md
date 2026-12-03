# Project state — Gen 6 benchmark, SSI standalone

Cập nhật: 2026-12-04. Repository canonical: `vn99instrumental-web/vnstock-cron-v2.0`.

Đọc trước: `docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md`. Đây là contract hiện hành; các tuyên bố parity cũ đã bị hủy vì trước đây bộ chọn serving có thể làm giảm coverage Gen 6.

## Mục tiêu không đổi

- Gen 6 tiếp tục chạy với vnstock/Gen 6 cache riêng và là benchmark một chiều.
- SSI chạy end-to-end bằng SSI/FHSC direct raw, cache, feature, scoring và serving riêng.
- Shared provider-raw release được phép; calculated artifact truyền ngang giữa hai engine bị cấm.
- Tắt hoặc lỗi Gen 6 không được làm SSI ngừng chạy.
- Missing SSI giữ null/highlight vàng; không làm mất dữ liệu Gen 6 để ép parity.

## Trạng thái đã xác minh

### Gen 6 restore

Local candidate đã được khôi phục từ raw release `20261203T072638Z-8c664685` và Gen 6-owned historical BCTC fallback:

- Candidate validation PASS.
- 100 symbols x 3 profiles = 300 serving rows; 0 failed symbols.
- Coverage: cash-flow 300/300 rows, insider 222/300, liquidity wall 249/300.
- Data quality PASS; `missing_cash_flow_overlay_symbols=0`.
- Serving selector chỉ cho shared-raw batch thay native benchmark khi symbol count không thấp hơn và không signal nào giảm coverage.

GitHub restore đã merge qua PR #97 tại SHA `4b8de79d5ffb8e7fe5ecb98520f62dbb2350b795`. Vercel bỏ qua build đầu vì không có thay đổi dưới `web/`; deployment marker nằm trong thay đổi kế tiếp để buộc production build pin đúng commit có serving đã restore.

### SSI boundary

- SSI runtime dùng `output/ssi/raw`, `scripts/ssi_*` và config SSI riêng.
- Boundary validator kiểm tra cả SSI workflow và unified orchestrator.
- Migration tool lịch sử bị cấm trong runtime/scheduled workflow.
- History bootstrap là immutable past-only copy; runtime không đọc lại Gen 6.

### BCTC gap

SSI chưa đạt BCTC/scoring parity:

- Current audit có cash-flow signal 64/100.
- Bootstrap usable: balance 93, income 94, cash-flow 90.
- 10 mã thiếu cash-flow raw usable: BWE, CTS, MBB, MSB, PC1, PLX, VIC, VND, VPB, VRE.
- Ngay cả khi bỏ sector exclusion, FHSC-derived cash-flow signal còn lệch Gen 6 ở 25 mã.
- Nguyên nhân phải được phân loại theo raw source, period selection, alias/unit và formula; không được bù bằng calculated Gen 6.

## Runtime architecture

1. n8n giữ cadence intraday/daily/weekly và gọi `.github/workflows/unified_raw_gen6_ssi.yml`.
2. Unified collector lưu đúng một immutable SSI-first/FHSC provider-raw release.
3. Gen 6 calculation-only chạy trước trên release đó.
4. SSI calculation-only vẫn chạy nếu Gen 6 lỗi; parity enforcement chỉ bật khi benchmark thành công.
5. Retry scorer truyền lại `raw_release_id`, không recollect.
6. Hai serving namespace được publish/revalidate độc lập.

## BCTC lifecycle của SSI

- Historical dates trước cutoff: đọc immutable SSI history bootstrap; không đọc Gen 6.
- Weekly: SSI collector gọi FHSC direct cho balance/income/cash-flow và lưu release SSI.
- Intraday/daily: dùng latest eligible last-known-good trong SSI namespace.
- Provider failure giữ nguyên last-known-good và provenance; retry ở weekly/repair tiếp theo.
- SSI normalization và feature engine tự chọn point-in-time period, alias, sign và unit.
- Không fallback sang `output/finance/cache`, `output/vnstock6` hoặc module Gen 6.

## Pending work theo thứ tự

1. P0 — Gen 6 restore đã merge; merge deployment marker và kiểm tra Vercel giữ coverage benchmark.
2. P0 — hoàn tất audit BCTC symbol-period-item giữa Gen 6 benchmark và FHSC raw.
3. P0 — sửa SSI point-in-time selection, alias/sign/unit và retry/last-known-good theo kết quả audit.
4. P0 — chạy một weekly direct SSI collection để thay bootstrap bằng SSI-owned current BCTC; không recollect lặp lại.
5. P0 — chạy gate 17 signal/score/decision/display; chỉ tuyên bố parity khi mọi mismatch bằng 0 và Gen 6 không giảm coverage.
6. P1 — xác minh live n8n workflow giữ một scheduler, collect-once và SSI vẫn dispatch khi Gen 6 lỗi.
7. P1 — giữ `vnstock6_native_candidate.yml` manual-only; code merge không được tự collect lại nguồn.
8. P2 — monitoring coverage/provenance và cảnh báo regression.

## Verification hiện tại

- Gen 6 candidate validator PASS.
- Unit suite liên quan trước thay đổi docs/boundary: 53/53 PASS.
- Cần chạy lại tests, standalone validator, security review, GitHub checks và Vercel endpoint sau khi hoàn tất commit/deploy.
