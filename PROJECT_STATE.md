# Project state — Gen6 và SSI độc lập, dùng chung provider raw

Cập nhật: 2026-12-03. Repository canonical: `vn99instrumental-web/vnstock-cron-v2.0`.

## Project summary

- Collector lưu provider raw bất biến vào `output/ssi/raw`: ưu tiên SSI; FHSC chỉ dùng cho endpoint fallback/slow đã cấu hình.
- Gen6 và SSI đọc cùng `raw_release_id` nhưng tính technical, BCTC, 17 signal, factor, score và decision bằng hai engine độc lập. SSI không import `vnstock`, `vnstock_quant` hoặc calculated artifact của Gen6.
- Dashboard Gen6 và SSI dùng cùng format. Dữ liệu provider thiếu giữ `null` và highlight vàng; không bù bằng score/signal của engine còn lại.

## Architecture snapshot

1. Canonical n8n definition sở hữu lịch intraday/daily/weekly và gọi `.github/workflows/unified_raw_gen6_ssi.yml`.
2. Unified flow collect/persist raw một lần; Gen6 chạy calculation-only trước, SSI chạy calculation-only sau trên cùng release. Retry scorer không recollect.
3. Gen6 vẫn có native vnstock path khi không truyền `raw_release_id`; SSI vẫn chạy khi Gen6 tắt hoặc lỗi.
4. Serving Today/Buy chỉ được publish từ một canonical raw release. Parity gate kiểm toàn bộ payload dashboard, không chỉ lọc một subset để so sánh.
5. Vercel có `/api/dashboard-parity`, dùng đúng `vnstock6Serving` và `ssiServing` như hai dashboard để so cả Today và Buy của 3 profile: 100 mã, tập mã BUY, 17 signal, score, decision và 20 chỉ báo hiển thị.

## Root cause và bản sửa parity dashboard 2026-12-03

- Root cause đã xác minh: mỗi file Gen6 Today chứa 599 dòng (09:35–14:35); chỉ 100 dòng 14:25 thuộc raw `20261203T072638Z-8c664685`. UI chọn snapshot 14:35, trong khi gate cũ chỉ lọc 100 dòng 14:25 nên báo PASS dù Vercel hiển thị khác.
- Builder mới ưu tiên batch có `raw_release_id`, dùng cùng batch cho metadata, Today và Buy. Materialized Gen6 hiện có đúng 100 dòng/profile tại 14:25; BUY 4.17/4.18/4.19 lần lượt 35/67/42, bằng SSI.
- SSI feature formula `3.1.0` đồng bộ convention hiển thị với Gen6: turnover là tổng `close × volume` của bar 5 phút, OBV khởi tạo bằng volume đầu tiên, Bollinger %B clip 0–1.
- Gen6 không còn gắn ngày hiện tại cho foreign-flow cache cũ. Cache vẫn được phép tính signal 5/20 phiên nhưng không được hiển thị như dòng tiền trong phiên.
- Gate `validate_gen6_ssi_parity.py` nay fail nếu Today còn row ngoài canonical batch hoặc nếu 20 chỉ báo/đơn vị hiển thị lệch.
- SSI Buy adapter nay tính `% thay đổi` từ cùng giá/giá tham chiếu đã chuẩn hóa như Today; trước bản sửa, trường này luôn `null` trong SSI dù Gen6 có dữ liệu.
- Gen6 native raw URL trên Vercel được pin theo `VERCEL_GIT_COMMIT_SHA`; Next Data Cache của deployment cũ không còn có thể trộn Buy/Today cũ với SSI được bundle từ commit mới.

## Production evidence

- Canonical raw: `20261203T072638Z-8c664685`, cadence `intraday`, signal date `2026-12-03`.
- Gen6 calculation-only run `47062545691` và SSI calculation-only run `47063018606` trước đó đều SUCCESS, không recollect.
- Local rebuilt artifacts: 100/100 symbol cho 4.17, 4.18, 4.19; BUY lần lượt 35/67/42; 0 signal mismatch, 0 score mismatch, 0 decision mismatch, 0 display mismatch; Buy `% thay đổi` khớp từng mã.
- Production Vercel: merge SHA `1f5d8cd2c6fbd2c16f6ba8411fe7f84997daa69d`, deployment `dpl_DNdXQ2NfNuedCH7T4qEdHS7XWYVJ` READY. Lúc `2026-12-03T16:01:57.996Z`, `https://trading-snapshot-dl.vercel.app/api/dashboard-parity` trả HTTP 200/PASS: Today 100/100 cho cả 3 profile, Buy 35/67/42, mọi signal/score/decision/display mismatch bằng 0.

## Provider coverage

SSI 4.19 có 100 rows. Missing hiện tại được giữ null giống Gen6: `depth_wall` 100, `insider` 100, `cf_core` 36, `growth_core` 6, `fund_core` 2. `ff_net` và `prop_5d` có 100/100. Đây là coverage/cadence provider, không phải thiếu công thức SSI.

## Verification status

- 187/187 Python tests PASS.
- TypeScript `tsc --noEmit` PASS. Next.js production build compile/typecheck/static generation PASS và tạo route parity; ESLint local cảnh báo thiếu symlink `eslint-plugin-react-hooks` trong `node_modules` hiện hữu, không đổi dependency/lockfile.
- `python -m scripts.validate_gen6_ssi_parity --raw-release-id 20261203T072638Z-8c664685`: PASS với display parity mở rộng.
- Security review: API parity chỉ đọc, không nhận input, chỉ trả aggregate/count; không trả row, secret hay credential; không có dependency mới.
- Browser production bị policy chặn; Vercel connector đã kiểm production bằng endpoint parity chạy đúng adapter Today/Buy của hai dashboard.

## Remaining work

- P0 external: thay live n8n workflow `RPjyobbCgj9dcOLM` bằng `n8n/shared-raw-ssi-fhsc-schedule.json`. Bằng chứng 2026-12-03 15:05 cho thấy live vẫn direct fan-out hai workflow, có thể collect hai lần. Phiên hiện tại không có n8n MCP/API/CLI nên chưa áp definition live; không tạo scheduler thứ hai.
- P2 monitoring: theo dõi same-session provider cho depth/insider/BCTC; không backfill định kỳ và không đổi missing thành 0.