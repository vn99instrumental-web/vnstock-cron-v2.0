# SSI standalone — task list hiện hành

Cập nhật: 2026-12-04. Không dùng các tuyên bố “parity DONE” trước ngày này; audit mới xác minh BCTC/scoring vẫn còn gap.

## Trạng thái

| Priority | Task | Status | Evidence/next gate |
|---|---|---|---|
| P0 | Khôi phục Gen 6 làm benchmark, không hạ coverage để ép parity | DONE PROD | 300 rows; cash-flow 300/300, insider 222/300, depth 249/300 |
| P0 | Publish/merge Gen 6 restore | DONE GITHUB | PR #97, merge SHA `4b8de79d`; candidate PASS |
| P0 | Force Vercel build và verify production | DONE PROD | PR #98 merge `87e1a3978`; Vercel + Web quality gate PASS; BUY 38/68/45 |
| P1 | Không auto-collect candidate khi merge code | DONE PROD | `vnstock6_native_candidate.yml` manual-only; merge #98 chỉ chạy web gate/Vercel |
| P0 | Khóa SSI Python/workflow khỏi migration và namespace/cache Gen 6 | DONE CODE | Validator kiểm tra SSI workflow + unified workflow; test migration rejection |
| P0 | Tách dashboard History SSI khỏi runtime Gen 6 | IN PROGRESS | Snapshot `serving-history-20261201-12e7f200`; 13/13 tests + Next build PASS; cần merge/Vercel |
| P0 | Cập nhật invariant/docs | DONE CODE | Canonical rules, source boundary, AGENTS và project state |
| P0 | Audit BCTC Gen 6 vs FHSC theo symbol-period-item | IN PROGRESS | Cash-flow SSI 64/100; 10 raw gaps; 25 signal mismatches sau bỏ exclusion |
| P0 | Sửa SSI period/alias/sign/unit/formula từ audit | PENDING | Không được đoán hoặc copy calculated Gen 6 |
| P0 | Weekly direct SSI BCTC refresh, retry failed và last-known-good | PENDING LIVE | Chỉ chạy một collection; không recollect cho mỗi calculator |
| P0 | Gate 17 signal/score/decision/display không giảm Gen 6 | PENDING | Chỉ PASS khi mismatch = 0 và benchmark coverage không giảm |
| P1 | Verify n8n collect-once, Gen 6 trước SSI, failure độc lập | PENDING LIVE | SSI vẫn phải dispatch nếu Gen 6 lỗi |
| P2 | Coverage/provenance regression monitoring | PENDING | Cảnh báo theo endpoint/symbol/period/source |

## Thứ tự triển khai bắt buộc

1. Restore và deploy Gen 6 benchmark.
2. Khóa invariant/boundary và tách dashboard History sang immutable SSI snapshot.
3. Audit raw BCTC và công thức.
4. Sửa SSI độc lập.
5. Chạy đúng một weekly direct collection để cập nhật BCTC.
6. Calculate hai engine riêng từ release đã lưu.
7. Verify dashboard/Vercel; không tuyên bố completion/parity khi còn mismatch.

## BCTC standalone target

- Bootstrap chỉ chứa lịch sử trước cutoff và không bao giờ tự refresh từ Gen 6.
- Dashboard-history bootstrap chỉ dùng hiển thị quá khứ; runtime đọc namespace SSI và không tham gia current score/IC.
- Sau cutoff, balance/income/cash-flow chỉ đến từ FHSC direct raw do SSI collector lưu.
- Intraday/daily dùng SSI-owned last-known-good; weekly refresh current statements.
- Lỗi provider không xóa cache tốt; retry riêng failed symbol/endpoint.
- SSI tự chuẩn hóa point-in-time period, alias, sign, unit và tự tính signal/score.
