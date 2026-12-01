# SSI standalone — task list và thứ tự triển khai

Cập nhật 2026-12-01. Tài liệu này thay thế kiến trúc shared-raw cũ.

## Mục tiêu

Gen6 vẫn chạy bằng vnstock. SSI phải chạy đầy đủ khi Gen6 bị tắt, bị lỗi hoặc toàn bộ module/artifact Gen6 không tồn tại. Hai version chỉ giống nhau về provider preference, signal contract, scoring profiles và dashboard format; không dùng collector, cache, raw namespace hay calculated output của nhau.

## Task đã triển khai

| Thứ tự | Task | Trạng thái | Evidence |
|---:|---|---|---|
| 1 | Raw namespace/schema/cache SSI riêng | DONE | `config/ssi_raw.json`, `scripts/ssi_raw_store.py`, `schemas/ssi_raw_release.schema.json` |
| 2 | Direct collector SSI/FHSC | DONE | `scripts/ssi_direct_collector.py`; không import vnstock/Gen6 |
| 3 | Copy lịch sử quá khứ một lần | DONE | bootstrap `history-20261201-9c9c6724`, cutoff strict `< 2026-12-01` |
| 4 | Normalization/EMA/BCTC SSI riêng | DONE | `scripts/ssi_normalization.py`, `scripts/ssi_raw_features.py` |
| 5 | Scoring/serving SSI độc lập | DONE | `scripts/ssi_independent_pipeline.py`, 4.19 mặc định + 4.18/4.17 |
| 6 | Workflow Gen6 và SSI độc lập | DONE CODE | `gen6_e2e_production.yml`, `ssi_e2e_production.yml` |
| 7 | n8n fan-out song song | DONE CODE | `n8n/parallel-gen6-ssi-schedule.json` |
| 8 | Standalone/security/integration tests | DONE SSI | 38 test SSI/parity-validator PASS; boundary validator PASS; Gen6 modules chờ GitHub runner xác nhận |
| 9 | Merge/push/deploy | PENDING LIVE | thực hiện sau review diff |
| 10 | Activate n8n mới, disable unified cũ | PENDING LIVE | cần evidence workflow ID/trạng thái active |
| 11 | First direct SSI run + Vercel smoke | PENDING LIVE | cần GitHub run URL, release ID và HTTP/UI evidence |

## Thứ tự production

1. Merge code đã review vào `main`.
2. Đợi Vercel Git deployment READY và smoke `/today`, `/ssi`, `/ssi/today`.
3. Import/publish `parallel-gen6-ssi-schedule.json`, gắn GitHub credential hiện hữu.
4. Disable `Unified SSI FHSC data cadence` để tránh duplicate runs.
5. Dispatch SSI `daily` một lần. Xác nhận direct raw manifest có `gen6_dependency=false`, `vnstock_dependency=false`.
6. Dispatch Gen6 cùng cadence độc lập. Xác nhận lỗi/stop một version không ảnh hưởng version kia.
7. Chỉ sau các bước trên mới đánh dấu LIVE DONE.

## Quy tắc vận hành

- Collect once per pipeline run, calculate many from its stored release.
- Calculation-only retry SSI phải truyền `raw_release_id`; không gọi provider lại.
- Gen6 failure không được chặn SSI; SSI failure không được chặn Gen6.
- History bootstrap không được cập nhật từ Gen6 trong runtime. Dữ liệu mới sau cutoff chỉ do SSI direct collector tạo.
- Missing SSI data được giữ null và dashboard highlight vàng; không bí mật thay bằng calculated output Gen6.
