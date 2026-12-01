# Pending tasks để SSI có full data và độc lập với Gen 6

## Current task state - shared-input parity hardening, 2026-12-01

| Priority | Task | Status | Evidence / remaining work |
|---|---|---|---|
| P0 | SSI-first / FHSC-fallback endpoint selection shared by both calculators | DONE CODE | `scripts/shared_normalization.py`; current data precedes raw cache |
| P0 | One shared raw cache policy, including per-symbol slow endpoint fallback | DONE CODE | BCTC/proprietary/insider latest verified raw; order book same-session only |
| P0 | Same OHLC history and EMA semantics | DONE CODE | SSI raw first; raw-history bridge only when <252 sessions; max 900 |
| P0 | Same BCTC aliases/PIT/TTM/growth/cash-flow normalization | DONE CODE | Shared canonical input, independent Gen 6 and SSI scoring |
| P0 | Numeric gate for 17 signals, trade/hold scores and decision | DONE CODE | Dual publication is blocked on drift |
| P1 | Preserve calculator failure isolation | DONE CODE | One successful engine may publish when the other fails |
| P1 | Remove private calculated cache from raw scoring | DONE CODE | Gen 6 raw adapter and BCTC raw path no longer seed legacy calculated values |
| P1 | Reduce repeated release verification and unused BCTC calculation | DONE CODE | In-process manifest cache; audit-only `fa.ratios` removed from raw path |
| P2 | Focused regression suite | DONE LOCAL | 76/76 PASS |
| P2 | 100-symbol stored-release parity audit | DONE LOCAL | 3 version pairs, 0 signal/score/decision mismatches |
| P2 | Push and production calculator-only proof | PENDING OPERATION | Reuse stored `raw_release_id`; do not recollect |

Valid non-code pending states remain `PENDING_PROVIDER_DATA` (null/amber until a natural cadence supplies data) and `PENDING_TIME` (future outcome horizons). They must not trigger backfill or repeated provider collection.

## P0-P2 task list - 2026-12-01

| Priority | Task | Status | Acceptance |
|---|---|---|---|
| P0 | Publish Gen 6 and SSI independently | DONE | Gen 6 publication depends only on Gen 6 success; SSI publication depends only on SSI success |
| P0 | Run Gen 6 before SSI | DONE | Workflow order is raw -> Gen 6 -> Gen 6 publish -> SSI -> SSI publish |
| P0 | Calculator-only retry for either engine | DONE | `engine=gen6|ssi` requires a stored `raw_release_id`; no collector call |
| P1 | Per-engine health and last-known-good | DONE | Separate Gen 6/SSI status plus pair/parity status are committed |
| P1 | Dashboard warning and revalidation on partial failure | DONE | Affected version is amber; last successful data remains readable |
| P1 | Preserve alerting | DONE | Final step fails when the requested engine/publish/parity fails, after valid independent outputs are preserved |
| P2 | Contract/unit/UI/security verification | DONE PRODUCTION | Run `46554593826` passed both calculators, independent publication, parity, health publication, Vercel revalidation and the final gate |
| P2 | Update architecture and operating docs | DONE | Project state, source boundary, audit and n8n runbook reflect independent publication |

Remaining non-code states are unchanged: `PENDING_PROVIDER_DATA` and `PENDING_TIME`. Neither is solved by recollecting or by reading calculated data from the other engine.

Production proof for the P0-P2 rollout: [run 46554593826](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/46554593826) reused release `20261130T072957Z-56679bd0`; the provider-persist step was skipped. Gen 6 published first, SSI published second, then the pair contract passed and the dashboard was revalidated once. Main now records Gen 6 `success`, SSI `success` and pair `PASS` for this exact run.

## Trạng thái cuối cùng - 2026-12-01

Không còn task triển khai code/runtime/n8n/deploy trong phạm vi full-data 1-5. Run production `46554593826` đã thành công từ raw release lưu sẵn `20261130T072957Z-56679bd0`, không recollect; Gen 6 và SSI cùng tính, parity PASS, publish hai namespace riêng và revalidate Vercel.

Pending hợp lệ chỉ còn:

1. `PENDING_PROVIDER_DATA`: raw SSI/FHSC có thể empty/error theo symbol/endpoint. Giữ `null`, highlight vàng, không dùng calculated artifact của engine kia và không rerun collector ngoài cadence.
2. `PENDING_TIME`: outcome D+10/horizon tương lai chờ đủ phiên giao dịch.

`PENDING_PRODUCTION_OBSERVATION` đã `RESOLVED`. Production hiện có SSI primary 4.19, 100/100 latest rows, parity 17 signal cho cả ba version pair và production commits Gen 6 `a9c8c4130`, SSI `3794d8c6f` và health `a7c157744`.

## Trạng thái sau fixes 1-6 - 2026-11-30

Không còn pending task code trong phạm vi đồng bộ chỉ báo, default 4.19, shared-raw lineage hay unified workflow. Các giới hạn còn lại:

1. `PENDING_PROVIDER_DATA`: một số raw FHSC/SSI rỗng hoặc lỗi nên `ff_net`, `prop_5d`, `insider`, `depth_wall`, `fund_core`, `cf_core`, `growth_core` có thể `null`; dashboard phải tô vàng và không được điền bằng calculated artifact của engine kia.
2. `PENDING_TIME`: D+10 và outcome tương lai chỉ xuất hiện sau đủ phiên giao dịch.
3. `PENDING_PRODUCTION_OBSERVATION`: `RESOLVED` bởi unified run `46554593826` và Vercel revalidation thành công.

Artifact local đã rebuild một lần từ raw release có sẵn `20261129T001625Z-5435e39f`: 100/100 mã, primary 4.19, 38 mã đủ 17/17, minimum 14/17. Không recollect để xử lý các pending trên.
Verification local mới nhất: 137/137 Python tests PASS; workflow YAML/n8n JSON/TypeScript/Next.js production build PASS; security review không có finding.


## Multi-version scoring update - 2026-11-30

- DONE: SSI có đủ ba profile độc lập tương ứng Gen 6: ssi-v4.17-independent, ssi-v4.18-independent, ssi-v4.19-shadow-independent.
- DONE: cùng một feature set SSI từ một raw_release_id được fan-out sang ba scorer; không recollect và không chạy lại collector theo version.
- DONE: Today so sánh ba version; Buy/Phân tích/Lịch sử/IC có selector và serving riêng theo version.
- DONE: runtime guard cấm vnstock6, vnstock_quant và calculated path Gen 6 trong calculator SSI.
- BY_DESIGN: không backfill native SSI cho 4.17/4.19. Các ngày thiếu dùng Gen 6 profile tương ứng ở presentation-only history, giữ nhãn/provenance và không vào SSI IC.
- Pending vẫn chỉ là PENDING_TIME cho outcome tương lai; không có task code/runtime/n8n mới phát sinh.
- VERIFIED: standalone validator PASS, 127/127 Python tests PASS, TypeScript PASS và Next.js production build PASS; cả ba profile có 100 rows từ cùng raw release 20261129T001625Z-5435e39f.
## Trạng thái hoàn tất mới nhất - 2026-11-30

- Full-data tasks 1-5 vẫn `DONE`; không còn task code, collector, calculator hoặc n8n activation chưa triển khai.
- SSI đã khớp contract 17 signal của Gen 6 nhưng tự tính từ raw SSI/FHSC. Snapshot hiện tại: 100/100 symbols, 38 rows đủ 17/17, minimum 14/17; dữ liệu provider còn thiếu giữ `null` và được dashboard tô vàng.
- Weekly chạy cuối tuần đã dùng đúng market session `2026-11-27`, không còn snapshot/history `2026-11-29` giả. `collected_at` chỉ là thời điểm thu thập, không phải ngày tín hiệu.
- Mỗi calculation run chỉ tính raw release được truyền vào và tái sử dụng calculated history của chính engine. Không quét/tính lại toàn bộ raw history; retry không được recollect.
- n8n là scheduler canonical; GitHub Actions không có cron cho unified workflow. Lịch: intraday 09:25/10:25/11:25/13:25/14:25 ngày làm việc, daily 15:05 ngày làm việc, weekly Chủ nhật 07:15 (Asia/Bangkok/ICT).
- Pending duy nhất là `PENDING_TIME`: D+10 và các outcomes tương lai chỉ xuất hiện sau đủ số phiên giao dịch. Không được rerun collector để giải quyết pending này.

Ngày cập nhật: 2026-11-29

## Weekly recovery update - 2026-11-29

- Stored raw release `20261127T082355Z-435d22f0` is complete and verified; never recollect it just to retry calculation.
- Code fix is complete for the Gen 6 typed quota fallback and SSI exact-release selection. Full Python suite: 117/117 PASS.
- Newer weekly run `46205468985` already succeeded from release `20261129T001625Z-5435e39f`, with Gen 6 quality PASS and SSI 100/100. Do not replay the older release because that can regress the SSI serving date.
- `DONE_DEPLOY`: PR #57 was merged into `main` as `700b5b976a319cac6fe6d2526d263eef061fb575`; future same-date retries are protected. Observe a later cadence/retry rather than publishing the old release.
- `PENDING_TIME`: D+10 still requires future trading sessions and is not a collector/calculator defect.
- This section supersedes the older pending summary below until the production retry succeeds.


## Quy tắc kiến trúc

Gen 6 và SSI là hai calculator độc lập. Cả hai dùng cùng immutable provider raw từ SSI/FHSC và cùng `raw_release_id`, nhưng không dùng chung ratio, feature, signal, score, decision hoặc BCTC đã tính:

- Gen 6: `scripts/vnstock6_raw_adapter.py` -> `vnstock_quant.fa` -> scoring/profile Gen 6.
- SSI: `scripts/ssi_raw_features.py` -> BCTC/market formulas SSI -> scoring SSI.

Quy tắc vận hành bắt buộc là **collect once, calculate many**:

- Mỗi cadence chỉ publish một immutable `raw_release_id`.
- Gen 6 và SSI phải nhận cùng ID này.
- Retry calculator, sửa formula hoặc build lại dashboard phải tái sử dụng release đã có; không được gọi lại SSI/FHSC chỉ để tính lại.
- Chỉ collector theo cadence mới được tạo release mới. Consumer không có quyền tự dispatch collector.

## Task full data 1-5

| # | Task | Trạng thái | Bằng chứng/điều kiện hoàn tất |
|---|---|---|---|
| 1 | Publish contract/workflow trung lập lên `main` | DONE | Commit `3b0b105f3`; collector có cadence `intraday/daily/weekly`, hash, QC và release bất biến |
| 2 | Chuyển Gen 6 sang cùng raw release nhưng giữ calculator riêng | DONE | Adapter raw, `fundamental_factors_from_frames`, provenance `raw_release_id`; unit test chứng minh gọi `vnstock_quant.fa`, không gọi SSI calculator |
| 3 | Chạy release live đầy đủ và đo coverage | DONE | Collector run `45938422349` publish release `20261127T041229Z-d12e27b5`; manifest, hash và raw QC PASS |
| 4 | Build/publish SSI và Gen 6 từ cùng release, chạy gates và revalidate Vercel | DONE | Gen 6 run `45949217456`; SSI calculator-only run `45952046277`; cả hai success, serving metadata cùng release ID, Vercel revalidate đã chạy |
| 5 | Chuyển lịch n8n intraday/daily/weekly | DONE LIVE | Workflow `Unified SSI FHSC data cadence` (`RPjryobbCgj9dcOLM`) đã publish với GitHub API credential; legacy daily/intraday/weekly và backup đều unpublished. Daily run `45962958727` collect một release `20261127T080622Z-bd6870bd`, sau đó Gen 6/SSI tính tuần tự, publish riêng và revalidate thành công. |

## Coverage live của release chung

| Dataset/feature | Coverage | Ý nghĩa phần thiếu |
|---|---:|---|
| OHLCV SSI | 100/100 | Đủ |
| Foreign SSI | 100/100 | Đủ |
| Foreign FHSC | 100/100 | Đủ |
| Session stats SSI | 0/100 | Provider trả empty; giữ null |
| Active session FHSC | 99/100 | VCB lỗi mạng trong lần collect |
| Balance sheet FHSC | 99/100 | VNM lỗi mạng |
| Income statement FHSC | 96/100 | PNJ, POW, PVD, VIC lỗi mạng |
| Cash flow FHSC | 90/100 | 10 mã lỗi mạng; không lấy BCTC Gen 6 để bù |
| Proprietary flow FHSC | 99/100 | VIB lỗi mạng |
| Insider FHSC | 74/100 | 26 mã trả empty |
| Order book FHSC | 100/100 | Đủ |

SSI sau khi tính độc lập: 100/100 mã có score; `of_phasefix` 100, `ff_net` 99, `prop_5d` 99, `growth_core` 96, `cf_core` 90, `depth_wall` 84 và `insider` 64. Có 46 mã đủ cả 17 signal; mọi mã đạt tối thiểu 14 signal.

## Coverage không thể bịa

Dữ liệu provider trả empty/error phải giữ null và được dashboard highlight vàng. “Full data” nghĩa là đã thu đủ các endpoint được phép theo cadence và công khai coverage thật; không được điền 0 hoặc lấy artifact calculator còn lại làm input tính toán.

Riêng lịch sử trước khi SSI có snapshot không cần backfill: `/ssi/history` hiển thị row Gen 6 cùng symbol-date với nhãn vàng `Gen 6 lịch sử` và provenance Gen 6. Đây là fallback hiển thị, không phải SSI data và không tham gia score, outcome hoặc IC của SSI.

D+10/outcome mới vẫn phụ thuộc số phiên tương lai thực tế. Đây là `PENDING_TIME`, không phải lỗi collector hoặc dependency Gen 6.

## Pending còn lại

The preventive code merge is complete. Production data is current from run `46205468985`; no manual collector or old-release retry is needed.

Không còn task code/runtime hay n8n activation nào trong nhóm full-data 1-5. Việc còn lại không được giải quyết bằng cách rerun collector:

1. `PENDING_TIME`: tích lũy outcome D+10 theo phiên giao dịch thực tế và các snapshot lịch sử mới.

## Kiểm thử

- Baseline full suite: 104/104 PASS trước compatibility wrapper.
- Full suite 114/114 PASS; contract mới gồm 5 n8n/unified-run, 7 collector/cadence và 3 dashboard history fallback. Calculator-only run `45959083307` PASS từ raw release có sẵn, không recollect. Live daily run `45962958727` PASS: collect một release, Gen 6/SSI dùng cùng ID, publish hai namespace và revalidate một lần.
- `validate_ssi_standalone` package mode: PASS.
- Security review: không commit token/secret; `raw_release_id` được regex validate; n8n JSON không chứa credential value.
