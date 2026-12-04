# Project state — Gen 6 benchmark, SSI standalone

Cập nhật: 2026-12-04. Repository canonical: `vn99instrumental-web/vnstock-cron-v2.0`.

Đọc trước: `docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md`. Đây là contract hiện hành; mọi tuyên bố parity cũ bị hủy nếu làm giảm coverage Gen 6 hoặc để SSI đọc calculated artifact của Gen 6 ở runtime.

## Invariant

- Gen 6 tiếp tục chạy với vnstock/cache/serving riêng và là benchmark một chiều.
- SSI chạy end-to-end bằng SSI/FHSC direct raw, normalization, scoring và serving riêng.
- Hai engine có thể dùng cùng immutable provider-raw release; không được truyền feature, signal, factor, score hoặc decision vào current calculation. Past-only display-history snapshot là ngoại lệ hiển thị và không tham gia score/IC.
- Tắt/lỗi Gen 6 không được làm SSI ngừng collect, calculate, publish hoặc xem dashboard.
- Missing SSI giữ null/highlight vàng; không làm mất dữ liệu Gen 6 để ép parity.
- Retry calculation dùng lại `raw_release_id`, không recollect.

## Trạng thái đã xác minh

### Gen 6 benchmark production

Gen 6 được khôi phục từ raw release `20261203T072638Z-8c664685` và Gen 6-owned historical BCTC fallback.

- PR #97 merge SHA `4b8de79d5ffb8e7fe5ecb98520f62dbb2350b795`: restore calculation/serving.
- PR #98 merge SHA `87e1a3978ec5f1c9943c706595bfeb04de6301bc`: deploy marker và khóa candidate workflow manual-only.
- Vercel production status: SUCCESS tại merge #98; Web quality gate PASS.
- 100 symbols/profile, 300 serving rows, 0 failed symbols.
- BUY 4.17/4.18/4.19 = 38/68/45.
- Coverage/profile: cash-flow 100/100, insider 74/100, liquidity wall 83/100.
- Ba profile dùng cùng raw release ID nêu trên.
- Merge main không còn tự kích hoạt `vnstock6_native_candidate.yml`; không có duplicate collector run.

### SSI raw/history boundary

Hai snapshot lịch sử có mục đích khác nhau và đều bất biến:

1. `output/ssi/raw/history-bootstrap/history-20261201-41d73d1c`: provider-raw OHLCV/BCTC/flow trước cutoff, dùng cho SSI feature calculation.
2. `output/serving/ssi/history-bootstrap/serving-history-20261201-12e7f200`: 1.100 display-history row/profile trước cutoff, copy một lần để dashboard không đọc Gen 6 runtime. Snapshot này không tham gia current score hoặc IC.

Runtime-isolation đã merge qua PR #99 tại SHA `48de06a5c482a5947bec568eb308d146008e3a02`; Vercel production SUCCESS:

- Adapter History SSI chỉ đọc namespace SSI, verify manifest/hash/bytes/row count/cutoff rồi mới giải nén.
- Native SSI history luôn override cùng symbol/date.
- Validator bao phủ cả web SSI adapter và cấm `output/serving/vnstock6`.
- Hai migration tool bị cấm trong scheduled workflow; serving bootstrap từ chối refresh sang snapshot khác sau khi khởi tạo.

### SSI parity vẫn FAIL

Production `/api/dashboard-parity` tại Gen 6 restore xác minh:

- 100 mã/profile và cùng raw release, nhưng signal mismatch = 193 cell/profile.
- Decision mismatch 4.17/4.18/4.19 = 19/14/8.
- Gen 6 BUY = 38/68/45; SSI BUY = 35/67/42.
- Vì vậy SSI chưa được gọi là same data/scoring.

BCTC audit hiện có:

- Cash-flow signal SSI khả dụng 64/100.
- Raw bootstrap usable: balance 93, income 94, cash-flow 90.
- 10 mã thiếu cash-flow raw usable: BWE, CTS, MBB, MSB, PC1, PLX, VIC, VND, VPB, VRE.
- Bỏ sector exclusion vẫn còn 25 mã lệch cash-flow signal với Gen 6.
- Nguyên nhân cần phân loại theo raw source, point-in-time period, alias/sign/unit và formula; không được bù bằng calculated Gen 6.

## Runtime architecture

1. n8n giữ cadence intraday/daily/weekly và gọi `.github/workflows/unified_raw_gen6_ssi.yml`.
2. Unified collector lưu đúng một immutable SSI-first/FHSC provider-raw release.
3. Gen 6 calculation-only chạy trước trên release đó.
4. SSI calculation-only vẫn dispatch nếu Gen 6 lỗi; parity gate không phải dependency tính điểm.
5. Retry scorer truyền lại `raw_release_id`, không recollect.
6. Hai serving namespace publish/revalidate độc lập.

## BCTC lifecycle SSI

- Trước cutoff: dùng immutable SSI raw history bootstrap, không đọc lại Gen 6.
- Weekly: SSI collector gọi FHSC direct balance/income/cash-flow và lưu SSI raw release.
- Intraday/daily: dùng latest eligible last-known-good trong SSI namespace.
- Provider failure giữ dữ liệu tốt và provenance; chỉ retry failed symbol/endpoint.
- SSI tự chọn point-in-time period, chuẩn hóa alias/sign/unit và tính signal/score.
- Không fallback sang `output/finance/cache`, `output/vnstock6` hoặc module Gen 6.

## Pending theo thứ tự

1. P0 — hoàn tất audit BCTC symbol-period-item giữa Gen 6 benchmark và FHSC raw.
2. P0 — sửa SSI point-in-time selection, alias/sign/unit/formula và retry/last-known-good.
3. P0 — chạy đúng một weekly direct SSI collection để cập nhật current BCTC; không recollect cho từng calculator.
4. P0 — calculate lại hai engine từ cùng raw release và chạy gate 17 signal/score/decision/display.
5. P1 — xác minh live n8n collect-once, Gen 6 trước SSI và SSI vẫn dispatch khi Gen 6 lỗi.
6. P2 — monitoring coverage/provenance và cảnh báo regression.

## Verification hiện tại

- Focused Python tests: 13/13 PASS.
- SSI standalone validator: PASS, 9 runtime files.
- Web lint: PASS.
- Web TypeScript check: PASS.
- Next production build: PASS.
- Security review: snapshot pin theo deployment commit, verify hash/size/row count, giới hạn gzip output; không thêm secret/quyền.
- Production snapshot verify: 1.100 row/profile, max date 2026-11-30, bytes/hash/row count PASS, `runtime_gen6_dependency=false`.
- Vercel production deployment PR #99: PASS; parity API vẫn FAIL đúng gap SSI, Gen 6 không regression.
- Chưa chạy collector trong thay đổi serving-history này.
