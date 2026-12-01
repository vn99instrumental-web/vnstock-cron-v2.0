# Project state — Gen6 và SSI tách biệt end-to-end

Cập nhật: 2026-12-01. Repository canonical duy nhất: `vn99instrumental-web/vnstock-cron-v2.0`.

## Kiến trúc đã triển khai

- Gen6 tiếp tục chạy bằng vnstock Gen6 (`vnstock`, `vnstock-oapi`, `vnstock_quant`) và lưu raw/calculation/serving trong namespace Gen6 hiện hữu.
- SSI có pipeline production riêng: `scripts/ssi_direct_collector.py` gọi trực tiếp SSI FastConnect v3 và FHSC Open API; không import vnstock hay module Gen6.
- Raw SSI lưu bất biến tại `output/ssi/raw/releases/<release_id>`. Feature, score, ledger và serving SSI vẫn nằm trong namespace SSI riêng.
- SSI sở hữu normalization, EMA/BCTC, 17 signal, profile 4.17/4.18/4.19 và decision. Profile mặc định là `ssi-v4.19-shadow-independent`.
- Hai pipeline có workflow độc lập: `.github/workflows/gen6_e2e_production.yml` và `.github/workflows/ssi_e2e_production.yml`. Lỗi một pipeline không chặn pipeline còn lại.
- n8n là scheduler duy nhất. File import canonical mới là `n8n/parallel-gen6-ssi-schedule.json`; mỗi cadence fan-out thành hai GitHub runs song song.
- Không có GitHub `schedule:` trong hai workflow production mới.

## Quy tắc nguồn dữ liệu

- Cả hai version ưu tiên SSI cho dữ liệu thị trường; FHSC/Finhay chỉ dùng cho endpoint SSI không có hoặc slow-data/BCTC đã định nghĩa.
- Gen6 và SSI có collector/cache/raw namespace riêng. Không còn yêu cầu cùng `raw_release_id` giữa hai version.
- Parity chỉ là monitoring: nếu input snapshot khác nhau thì phân loại input drift; không truyền feature/signal/score giữa hai version.
- Retry calculation SSI bắt buộc dùng `raw_release_id` SSI đã lưu; không recollect vì lỗi formula/build/publish.

## Lịch sử SSI

- Bootstrap một lần `history-20261201-9c9c6724` đã sao chép 82.986 equity rows/135 symbols và 548 VNINDEX rows, chỉ các ngày trước `2026-12-01`.
- Bootstrap nằm trong `output/ssi/raw/history-bootstrap`, immutable và được SSI sở hữu sau migration.
- Runtime SSI chỉ đọc bootstrap SSI; không đọc `output/ohlc`, `output/market/vnindex.json`, serving/history hay module Gen6.
- Script `scripts/migrate_ssi_history_bootstrap.py` là migration tool duy nhất được phép đọc raw cache Gen6; không nằm trên production path.

## Verification hiện tại

- 38 test SSI raw/direct collector/feature/scoring và parity-validator PASS trong lần kiểm tra hiện tại. Hai test module import vnstock cần GitHub runner xác nhận vì venv Windows local kết thúc bất thường không có log.
- Standalone boundary PASS với `python -m scripts.validate_ssi_standalone --no-release`; drift report PASS 100/100 mã, 0 mismatch cho 4.17/4.18/4.19 tại snapshot hiện có.
- Raw contract schema: `schemas/ssi_raw_release.schema.json`.
- Secrets chỉ lấy từ GitHub Secrets; không lưu trong n8n JSON, raw manifest, logs hoặc client bundle.

## Task status

- DONE: namespace/schema/cache riêng SSI.
- DONE: direct collector SSI/FHSC không vnstock.
- DONE: normalization, feature, BCTC, scoring, serving SSI tách khỏi Gen6.
- DONE: immutable past-only history bootstrap.
- DONE: workflow GitHub Gen6 và SSI độc lập, calculation retry không recollect.
- DONE: n8n flow file fan-out intraday/daily/weekly.
- DONE: tests và standalone/security boundary.
- PENDING LIVE: merge branch lên `main`, kích hoạt n8n flow mới và tắt unified flow cũ.
- PENDING LIVE: chạy một SSI production collection bằng GitHub Secrets, xác nhận raw release/direct endpoints và Vercel deployment.

Không đánh dấu hai task LIVE là hoàn tất cho tới khi có run/deployment URL và kết quả thực tế.
