# Project state — Gen6 và SSI độc lập, dùng chung provider raw

Cập nhật: 2026-12-03. Repository canonical: `vn99instrumental-web/vnstock-cron-v2.0`.

## Project summary

- Collector lấy provider raw đúng một lần vào namespace bất biến `output/ssi/raw`: ưu tiên SSI; FHSC chỉ dùng cho endpoint fallback/slow đã cấu hình.
- Gen6 và SSI đọc cùng `raw_release_id` nhưng tự tính technical, BCTC, 17 signal, factor, score và decision. Không engine nào đọc calculated artifact của engine còn lại.
- Gen6 vẫn có thể chạy native bằng vnstock khi không truyền `raw_release_id`. SSI không import vnstock/vnstock_quant và vẫn chạy khi Gen6 tắt hoặc lỗi.
- Dashboard dùng cùng format. Dữ liệu provider thiếu giữ `null` và highlight vàng; không bù bằng score/signal của engine khác.

## Architecture snapshot

Đây là kiến trúc canonical đã triển khai trong GitHub và export n8n. Live n8n chưa được thay definition: trigger daily 15:05 ngày 2026-12-03 vẫn fan-out trực tiếp hai workflow, vì vậy collect-once theo lịch còn là P0 vận hành.

1. Canonical n8n definition sở hữu lịch intraday/daily/weekly và gọi `.github/workflows/unified_raw_gen6_ssi.yml`.
2. Unified flow collect/persist raw một lần.
3. Gen6 calculation-only chạy trước từ raw đó và publish namespace Gen6.
4. SSI calculation-only chạy độc lập từ cùng raw; khi Gen6 thành công, parity gate kiểm đủ 17 signal, `score_trade`, `score_hold` và decision trước publish.
5. Lỗi một scorer được retry riêng bằng `raw_release_id` đã lưu; retry không recollect.
6. Gen6 ghép lịch sử kỹ thuật từ các immutable raw release tới đúng release được yêu cầu; quan sát mới nhất thắng. SSI có loader lịch sử riêng với cùng chính sách. Lịch sử cũ trước bootstrap chỉ được copy một lần vào namespace SSI.

## Production evidence — 2026-12-03

- PR #90 merged: `81a8e776908e8350bd25550f0812a4a04246f94f`.
- Canonical raw: `20261203T072638Z-8c664685`, cadence `intraday`, QC `passed`, signal date `2026-12-03`.
- Gen6 calculation-only run `47062545691`: SUCCESS; collector không chạy; publish và Vercel revalidate SUCCESS.
- SSI calculation-only run `47063018606`: SUCCESS; raw persist SKIPPED; standalone boundary, calculation, exact parity gate, publish và Vercel revalidate đều SUCCESS.
- Main data commit sau SSI publish: `757aa250cd6320a31800ce29cb6fcd77e5ed089e` (sau đó main có thể tiếp tục nhận health/data commit tự động).
- `comparison/gen6-ssi-parity.json`: PASS, 100/100 symbol cho cả 4.17, 4.18 và 4.19; 0 signal mismatch, 0 score mismatch, 0 decision mismatch.
- SSI dashboard mặc định `ssi-v4.19-shadow-independent`.

## Current provider coverage

Production SSI 4.19 có 100 rows. Phân bố số signal có dữ liệu: 60 mã đạt 15/17, 37 mã đạt 14/17, 2 mã đạt 13/17, 1 mã đạt 12/17.

Missing hiện tại: `depth_wall` 100, `insider` 100, `cf_core` 36, `growth_core` 6, `fund_core` 2. `ff_net` và `prop_5d` đã có 100/100. Các null này xuất hiện giống nhau ở Gen6 và SSI và phải hiển thị vàng; đây là coverage/cadence provider, không phải thiếu công thức SSI.

## Verification status

- 183/183 Python tests PASS.
- `python -m scripts.validate_ssi_standalone --no-release`: PASS.
- Calculation-only replay local từ raw cũ và production parity gate từ raw mới đều PASS.
- Security review: không có finding; không thêm secret/dependency/network path.
- HTTP smoke production: `/ssi`, `/ssi/today`, `/today` trả 307 tới đúng `/login?next=...`.
- Kiểm tra UI sau đăng nhập chưa chạy được trong phiên Codex này vì Chrome attachment bị network policy chặn; không ảnh hưởng bằng chứng serving/parity/revalidate.

## Remaining work

Không còn P0/P1 code hoặc data task để đạt cùng decision/scoring. Còn một P0 vận hành ngoài repository:

- P0 external: thay definition của workflow n8n live `RPjyobbCgj9dcOLM` bằng `n8n/shared-raw-ssi-fhsc-schedule.json` trên chính workflow ID đó. Bằng chứng live 2026-12-03 15:05: Gen6 run `47063369453` và SSI run `47063373815` được dispatch gần như đồng thời, tức vẫn là direct fan-out và có thể collect hai lần. Phiên Codex hiện tại không có n8n MCP/API/CLI và Chrome attachment bị network policy chặn, nên chưa thể áp dụng definition live. Không tạo workflow schedule thứ hai.
- P2 monitoring: theo dõi provider same-session cho depth/insider/BCTC. Không backfill định kỳ và không đổi missing thành 0.
- Manual UX check: đăng nhập Vercel và đối chiếu visual/amber state khi browser session cho phép.
