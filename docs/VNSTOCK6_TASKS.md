# VNStock 6 production task list

Cập nhật: 2026-12-03.

## Completed production contract

- [x] Gen6 và SSI dùng cùng canonical SSI/FHSC provider raw khi unified flow truyền `raw_release_id`.
- [x] Gen6 vẫn giữ native vnstock path khi chạy riêng không có raw release.
- [x] Hai engine tự tính và tự lưu 17 signal, factor, score, decision; không cross-read calculated artifact.
- [x] Nested FHSC foreign/proprietary/order-book và direct SSI aliases được normalize đúng.
- [x] Proprietary sessions được sort trước 5d/20d; debt = 0 không bị thay bằng liabilities.
- [x] Gen6 technical history ưu tiên accumulated canonical real raw giống SSI history policy.
- [x] SSI mặc định profile 4.19 và hỗ trợ 4.17/4.18/4.19 như Gen6.
- [x] Exact parity gate kiểm numeric nullable values của 17 signal, trade/hold score và decision.
- [x] Gen6 calculation-only chạy trước SSI để tránh writer conflict; retry từng engine không recollect.
- [x] Vercel revalidate riêng sau publish từng engine.

## Production proof

- PR #90 merged SHA `81a8e776908e8350bd25550f0812a4a04246f94f`.
- Raw `20261203T072638Z-8c664685`, signal date `2026-12-03`, QC PASS.
- Gen6 run `47062545691` SUCCESS.
- SSI run `47063018606` SUCCESS; raw persistence skipped; parity and revalidate SUCCESS.
- 4.17, 4.18, 4.19: 100/100 symbols, 0 signal/score/decision mismatch.
- 183/183 Python tests PASS; SSI standalone boundary PASS.

## Remaining operations

- [ ] P0 external: replace live n8n workflow `RPjyobbCgj9dcOLM` in place with `n8n/shared-raw-ssi-fhsc-schedule.json`. Live evidence at 2026-12-03 15:05 shows direct fan-out to Gen6 run `47063369453` and SSI run `47063373815`, not collect-once. Do not create a duplicate scheduler.
- [ ] P2 manual: inspect authenticated Gen6/SSI tabs visually when a signed-in browser can be attached.
- [ ] Monitor provider coverage; keep missing values null/amber. Current missing: depth 100, insider 100, cash-flow core 36, growth 6, fundamental 2.

There is no remaining P0/P1 code/data task for same data contract, scoring or decision. The remaining P0 is an operational live-n8n definition change outside the repository.
