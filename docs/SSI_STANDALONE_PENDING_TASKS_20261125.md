# SSI standalone — task list và trạng thái production
## Update 2026-12-02 - parity remediation

| Task | Status | Evidence / remaining proof |
|---|---|---|
| One provider-raw collection for both engines | DONE IN CODE | `unified_raw_gen6_ssi.yml`; one collector invocation; same `raw_release_id` passed sequentially |
| SSI standalone when Gen 6 is off | DONE | SSI workflow/parity input defaults to false; no vnstock/Gen 6 runtime import |
| Canonical VND/kVND contract | DONE IN CODE | independent normalization in `ssi_raw_features.py` and `vnstock6_raw_adapter.py` |
| Correct newest-first SSI intraday aggregation | DONE IN CODE | chronological collapse test covers open/latest close |
| Restore SSI foreign/session summary endpoint | DONE IN CODE | slash-date contract; live provider proof pending |
| Liquidity-wall display and missing state | DONE IN CODE | real `depth_status` preserved; null stays amber |
| Strict same-release score/decision parity | DONE IN CODE | SSI publish gate uses `validate_gen6_ssi_parity.py`; current-session production proof pending |
| n8n live workflow update | PENDING LIVE APPLY | import updated export or retarget three live dispatch nodes |
| GitHub/Vercel production proof | PENDING | merge, current-session unified run, parity PASS, Vercel visual/data comparison |

No recurring historical backfill is pending. The 90-day collector window plus the one-time SSI-owned bootstrap is the approved policy.

Cập nhật: 2026-12-02.

Mục tiêu: Gen6 vẫn chạy với vnstock; SSI chạy đầy đủ khi Gen6 bị tắt/lỗi. Hai version chỉ đồng bộ provider preference, signal/scoring contract và dashboard format; collector, cache, raw namespace, calculator và serving tách biệt.

| # | Task | Trạng thái | Evidence |
|---:|---|---|---|
| 1 | Raw namespace/schema/cache SSI riêng | DONE | `config/ssi_raw.json`, `scripts/ssi_raw_store.py`, `output/ssi/raw` |
| 2 | Direct collector SSI/FHSC, không vnstock | DONE LIVE | PR #79–#81; run `46833139581` collect 100/100 OHLC |
| 3 | Copy lịch sử quá khứ một lần | DONE | Bootstrap `history-20261201-41d73d1c`, cutoff strict trước 01/12 |
| 4 | Copy slow-data lịch sử vào SSI-owned namespace | DONE | PR #84; BCTC/proprietary/insider provider raw, không runtime source path cũ |
| 5 | Normalization EMA/BCTC/PIT SSI riêng | DONE | `scripts/ssi_normalization.py`, `scripts/ssi_raw_features.py` |
| 6 | Chuẩn hóa nested FHSC payload | DONE | foreign net/buy/sell, active-session buy/sell, order-book bids/asks; PR #84 |
| 7 | Scoring/serving SSI độc lập | DONE LIVE | 4.17/4.18/4.19; default 4.19; 100 symbols |
| 8 | Workflow Gen6 và SSI độc lập | DONE LIVE | workflow/concurrency/storage/health riêng; pair health schema 2 |
| 9 | Collect một lần, calculation retry không recollect | DONE LIVE | Run `46923007982`: raw persist skipped, calculate/publish success |
| 10 | Monotonic serving, raw cũ không ghi đè dữ liệu mới | DONE LIVE | PR #83; stale raw vẫn lưu nhưng calculate/publish được gate |
| 11 | n8n intraday/daily/weekly | DONE FUNCTIONAL | `RPjyobbCgj9dcOLM` active, ba trigger, compatibility dispatcher fan-out |
| 12 | Standalone/security/unit tests | DONE | 59 tests PASS; boundary PASS; security review no finding |
| 13 | Gen6 live proof | DONE | Run `46838096324`, signal date 02/12, success |
| 14 | SSI direct scoring/publish/Vercel revalidate proof | DONE | Run `46923007982`, signal date 02/12, success |
| 15 | Bỏ compatibility hop trong n8n | P2 EXTERNAL | `availableInMCP=false`; không ảnh hưởng isolation, chỉ thêm dispatcher run |
| 16 | Full 17/17 live depth coverage | P2 PROVIDER | `depth_wall` thiếu 100/100 vì session trade-size không cùng phiên; giữ null/vàng |

## Coverage sau task 1–14

- Minimum signal coverage: 13/17 (trước bootstrap là 10/17).
- 45/100 mã đạt 16/17; không mã nào đạt 17/17 vì `depth_wall` fail-closed.
- Missing theo provider: `cf_core` 36, insider 28, growth 6, proprietary 3, foreign 2, fundamental 2.
- Công thức/contract đủ 17 signal đã có; các missing trên là raw coverage, không phải task implementation còn thiếu.

## Quy tắc vận hành bắt buộc

- Collect đúng một lần cho mỗi pipeline run; ba scoring profile đọc cùng raw release SSI.
- Calculation-only retry phải truyền existing `raw_release_id`.
- Không backfill runtime từ Gen6. Bootstrap là snapshot one-time thuộc SSI namespace.
- Gen6 failure không chặn SSI; SSI failure không chặn Gen6.
- Không dùng order-book/active-session khác phiên cho depth.
- Không activate workflow n8n thứ hai khi workflow hiện tại còn active.
- Missing data giữ `null` và highlight vàng trên dashboard.
