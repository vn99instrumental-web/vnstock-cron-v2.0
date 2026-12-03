# SSI standalone — task list và trạng thái production

Cập nhật: 2026-12-03.

Mục tiêu code/data đã đạt: Gen6 tiếp tục chạy với vnstock; SSI chạy độc lập khi Gen6 tắt/lỗi; unified workflow thu raw một lần và hai calculator dùng cùng `raw_release_id` nhưng lưu/tính riêng. Definition live n8n vẫn cần được thay in-place để scheduled cadence thực sự đi qua unified workflow.

## P0–P2 status

| Priority | Task | Status | Evidence |
|---|---|---|---|
| P0 | Canonical raw SSI-first/FHSC fallback, persist trước calculate | DONE LIVE | `output/ssi/raw`; raw `20261203T072638Z-8c664685`, QC PASS |
| P0 | Gen6 và SSI calculate độc lập từ cùng raw | DONE LIVE | Gen6 run `47062545691`; SSI run `47063018606` |
| P0 | Retry scorer không recollect | DONE LIVE | SSI raw persist SKIPPED; cả hai run nhận explicit `raw_release_id` |
| P0 | Đồng bộ nested FHSC/SSI aliases, zero debt, session order | DONE | PR #90; regression tests |
| P0 | Đồng bộ EMA/history từ canonical real raw | DONE | Gen6 accumulated immutable raw; SSI loader riêng; latest observation wins |
| P0 | Exact 17-signal/score/decision + dashboard display parity | DONE LOCAL / PROD PENDING | Canonical Today 100/100 và BUY 35/67/42 cho 4.17/4.18/4.19; 0 signal/score/decision/display mismatch; chờ Vercel endpoint PASS |
| P1 | SSI standalone khi Gen6 off | DONE | boundary validator PASS; SSI không import/read calculated Gen6 |
| P1 | Dashboard format/default 4.19/amber missing state | DONE | SSI primary `ssi-v4.19-shadow-independent`; null được giữ nguyên |
| P1 | Vercel revalidate sau từng scorer | DONE LIVE | Hai workflow step revalidate SUCCESS |
| P0 | Gen6 Today/Buy chỉ serve canonical raw batch | DONE LOCAL / PROD PENDING | Loại 499 snapshot legacy khỏi mỗi profile; Today 100 rows, BUY 35/67/42; SSI Buy `% thay đổi` khớp Gen6; API kiểm cả Today + Buy |
| P1 | Unit/architecture/security gates | DONE | 187/187 PASS; standalone PASS; security review no finding |
| P0 | Live n8n scheduled collect-once | PENDING EXTERNAL | Daily 15:05 ngày 2026-12-03 dispatch song song Gen6 `47063369453` và SSI `47063373815`; live vẫn direct fan-out |
| P1 | Canonical n8n export intraday/daily/weekly | DONE IN REPO | `n8n/shared-raw-ssi-fhsc-schedule.json` chỉ dispatch `unified_raw_gen6_ssi.yml` |
| P2 | Authenticated visual comparison | MANUAL | Production routes/auth/revalidate PASS; Codex Chrome attachment bị network policy chặn |
| P2 | Provider coverage monitoring | ONGOING | Missing giữ null/vàng; không backfill định kỳ |

## Current data coverage

- 100 rows cho mỗi profile và mỗi engine.
- `ff_net` và `prop_5d`: đủ 100/100.
- Missing giống nhau ở cả hai engine: `depth_wall` 100, `insider` 100, `cf_core` 36, `growth_core` 6, `fund_core` 2.
- Coverage distribution SSI 4.19: 60 mã 15/17, 37 mã 14/17, 2 mã 13/17, 1 mã 12/17.
- Đây là provider/cadence gap, không phải thiếu indicator formula. Dashboard phải highlight vàng.

## Operating rules

- n8n là scheduler duy nhất; GitHub workflow không có cron cạnh tranh.
- Mỗi cadence chỉ collect một lần; Gen6 chạy trước rồi SSI nhưng failure boundary tách riêng.
- Calculation-only retry luôn truyền raw release đã có.
- Không dùng calculated signal/score của Gen6 để bù SSI; không dùng calculated SSI để bù Gen6.
- Chỉ historical bootstrap one-time được phép copy dữ liệu quá khứ vào SSI-owned namespace.
- Order book/active session không fallback khác market session.
- Không activate workflow n8n thứ hai.

Không còn pending code/data local để đạt same data contract, decision, scoring và nội dung hiển thị. Còn hai điều kiện vận hành: (1) production Vercel deployment READY và `/api/dashboard-parity` PASS; (2) áp canonical export lên workflow live `RPjyobbCgj9dcOLM` bằng n8n MCP/API/UI có credential, giữ nguyên workflow ID và chỉ một scheduler active.
