# Audit độc lập bộ chỉ báo Gen 6 và SSI

## Numeric production-data parity hardening - 2026-12-01

The previous parity gate checked release/session/universe/name/lineage only. It now also compares every nullable numeric value for the 17-signal contract, `score_trade`, `score_hold` and decision for each mapped profile pair.

Read-only audit evidence from stored daily release `20261130T080621Z-88708547`:

| Pair | Symbols | Signal value mismatches | Score mismatches | Decision mismatches |
|---|---:|---:|---:|---:|
| v6.4.17 / ssi-v4.17-independent | 100 | 0 | 0 | 0 |
| v6.4.18 / ssi-v4.18-independent | 100 | 0 | 0 | 0 |
| v6.4.19-shadow / ssi-v4.19-shadow-independent | 100 | 0 | 0 | 0 |

The audit reused stored raw data and made no provider call. Shared normalization covers source selection, history, EMA and BCTC semantics; each calculator still owns its signal/factor/score implementation and output namespace. Focused verification is 76/76 tests PASS.

## P0-P2 workflow isolation update - 2026-12-01

The signal/formula boundary is unchanged: both engines consume the same verified provider raw and independently calculate the same 17-signal contract. The execution boundary is stronger:

1. Gen 6 calculation and namespace publication complete before SSI starts.
2. SSI calculation and namespace publication do not depend on Gen 6 outcome.
3. Per-engine retries reuse the exact raw release and never invoke collection.
4. Per-engine health preserves last-known-good metadata; parity is recorded separately.
5. A final failure gate keeps GitHub/n8n alerting accurate without discarding a valid engine publication.

Therefore operational isolation now matches calculation isolation: failure or retry of one scorer does not require recalculating or republishing the other scorer, and neither scorer may consume the other's calculated artifacts.


## Chốt production - 2026-12-01

- Calculator-only run `46554593826` đã `SUCCESS` từ raw release `20261130T072957Z-56679bd0`; bước persist provider raw được skip nên không recollect. Gen 6 calculate/publish hoàn tất trước SSI calculate/publish.
- Gen 6 và SSI cùng market session `2026-11-30 14:25` ICT, cùng universe 100 mã và contract 17 signal.
- Parity gate `PASS`, `failure_count=0`: cả ba cặp 4.17/4.18/4.19 đều khớp 100/100 symbol.
- SSI production mặc định `ssi-v4.19-shadow-independent`; metadata xác nhận `feature_engine=ssi`, `bctc_engine=ssi`, `standalone=true`, `gen6_dependencies=[]`.
- Các commit production `a9c8c4130` (Gen 6), `3794d8c6f` (SSI) và `a7c157744` (health) đã publish riêng; health trên `main` ghi Gen 6 `success`, SSI `success`, pair `PASS`, và Vercel revalidation thành công.
- Full suite hiện tại: 143/143 Python tests PASS; security review không có finding.

Phần provider còn thiếu vẫn giữ `null` và highlight vàng. Đây là provider coverage gap, không phải thiếu công thức hoặc dependency Gen 6.

## Kết luận triển khai fixes 1-6 - 2026-11-30

| # | Hạng mục | Trạng thái | Bằng chứng trong repo |
|---|---|---|---|
| 1 | SSI mặc định 4.19 | DONE | Config, web adapter và artifact đều chọn `ssi-v4.19-shadow-independent` |
| 2 | Đồng bộ ngữ nghĩa 17 signal | DONE | Golden parity test so sánh đủ 17 signal, factor, score và decision cho 4.17/4.18/4.19 |
| 3 | Dùng chính xác cùng provider raw | DONE | Hai engine nhận cùng `raw_release_id` và công bố `raw_input_release_ids` theo endpoint |
| 4 | Chặn lệch snapshot/universe/contract | DONE | `validate_gen6_ssi_parity.py` kiểm release, session, symbol set, 17 tên signal, contract và lineage trước publish |
| 5 | Không bù bằng calculated data khác nguồn | DONE | Cache Gen 6 lệch lineage được tính lại từ stored raw, không gọi provider; lỗi raw giữ `null`/màu vàng; order book không fallback khác phiên |
| 6 | Enforce trong unified workflow | DONE | n8n luôn dùng `engine=both`; retry được chọn `gen6|ssi|both` với raw release có sẵn; mỗi engine publish độc lập và parity/final gate vẫn cảnh báo FAIL |

Gen 6 và SSI chỉ giống nhau ở raw provider input và signal contract. Technical, BCTC normalization, ratio/feature, signal, profile scoring, ledger và serving vẫn được tính/lưu độc lập. Việc tham khảo công thức Gen 6 để triển khai công thức tương ứng trong SSI không tạo runtime dependency.

Cadence intraday lấy market session từ 5-minute raw bars của chính release; daily close cũ chỉ là history input. Release `20261130T022608Z-cf686a42` đã được kiểm chứng resolve thành 30/11 09:30 với 100/100 mã.

Artifact production hiện tại dùng stored release `20261130T072957Z-56679bd0`, signal date `2026-11-30`, primary 4.19, 100 mã và 37 mã đủ 17/17. Phần thiếu còn lại là provider raw gap, không phải thiếu implementation.
Verification hiện tại: 143/143 Python tests, workflow YAML, n8n JSON, TypeScript và Next.js production build đều PASS; security review không có finding.


Ngày: 2026-11-30
Trạng thái: PASS cho runtime calculation; Gen 6 chỉ còn là tham chiếu đặc tả và fallback lịch sử ở lớp hiển thị.

Verification: standalone boundary PASS; 127/127 Python tests PASS; TypeScript PASS; Next.js 15 production build PASS; ba profile đều có 100 rows từ raw release `20261129T001625Z-5435e39f`; `gen6_dependencies=[]` và `standalone=true`.

## Kết luận

SSI và Gen 6 dùng chung immutable provider raw SSI/FHSC, nhưng không dùng chung bất kỳ output đã tính nào. SSI tự dựng technical indicators, BCTC ratios, growth, cash-flow quality, regime, 17 signals, factor, score và decision. SSI không import scripts/vnstock6_*, không gọi vnstock_quant, và không đọc output/serving/vnstock6 hoặc output/history/vnstock6 trong calculator.

Việc SSI áp dụng cùng profile 4.17/4.18/4.19 với Gen 6 là sao chép đặc tả weight/extras sang registry riêng của SSI, không phải gọi scorer Gen 6 lúc runtime.

## So sánh ranh giới

| Lớp | Gen 6 | SSI | Dùng chung? |
|---|---|---|---|
| Raw market/fundamental | immutable SSI/FHSC release | cùng raw_release_id | Có, chỉ raw |
| Technical features | engine Gen 6 / quant fallback riêng | scripts/ssi_raw_features.py | Không |
| BCTC ratios/growth/cash flow | adapter + vnstock_quant.fa | công thức SSI từ raw FHSC | Không |
| Regime và 17 signals | scripts/vnstock6_v4_scoring.py | scripts/ssi_independent_pipeline.py | Không; chỉ cùng contract |
| Profile scoring | registry Gen 6 | config/ssi_independent.json | Không; SSI giữ bản đặc tả riêng |
| Ledger/serving | output/.../vnstock6 | output/.../ssi | Không |
| Lịch sử thiếu | native Gen 6 | Gen 6 fallback có nhãn | Chỉ presentation, không vào score/IC |

## Contract chỉ báo

Hai engine cùng có 17 signal để dashboard đối chiếu đúng format:

- Mean reversion: willr_mr, bb_mr, overext_ema, rs_reversal, deep_dd.
- Breakout/trend: dist_52w, trend_st.
- Flow: vol_ratio_h, ff_net, of_phasefix, prop_5d, insider, depth_wall.
- Fundamental/growth/context: fund_core, cf_core, growth_core, mkt_context.

Tên và span giống nhau; công thức SSI nằm trong module SSI và dùng feature SSI. Dữ liệu thiếu giữ null, bị loại và renormalize, không điền 0 và không lấy signal Gen 6 bù.

## Scoring versions SSI

| SSI version | Profile tham chiếu | Trade weights MR/BO/Flow/Fund/Growth | Extras |
|---|---|---|---|
| ssi-v4.17-independent | v6.4.17 | 27 / 13.07 / 27.24 / 21.79 / 10.9 | Có |
| ssi-v4.18-independent | v6.4.18 | 50 / 5 / 15 / 20 / 10 | Có |
| ssi-v4.19-shadow-independent | v6.4.19-shadow | 5 / 15 / 20 / 25 / 35 | Không |

4.19-shadow không dùng trend extra trong breakout, depth extra trong flow, cash-flow extra trong fundamental, hoặc confluence bonus. Cả ba version dùng chung một feature set đã tính từ một raw release; không recollect và không dựng feature ba lần.

## Artifact trước mốc production 2026-12-01

Cả ba version được tạo từ release 20261129T001625Z-5435e39f, signal date 2026-11-27, mỗi version 100 symbols. Coverage thấp nhất là 14/17 và 38 symbols đủ 17/17.

Đây là snapshot lịch sử. Artifact hiện hành đã được thay bằng release `20261130T072957Z-56679bd0` nêu ở phần chốt production.

Không backfill calculator cho hai version mới:

- ssi-v4.18-independent: 9 ngày native SSI.
- ssi-v4.17-independent và ssi-v4.19-shadow-independent: bắt đầu với ngày hiện tại.
- /ssi/history lấp ngày thiếu bằng v6.4.17, v6.4.18 hoặc v6.4.19-shadow tương ứng, giữ provenance Gen 6 và không đưa vào SSI outcome/IC.

## Guard và kiểm thử

- scripts/validate_ssi_standalone.py cấm token runtime vnstock6, vnstock_quant và các path calculated Gen 6.
- Unit test kiểm tra profile SSI khớp đặc tả Gen 6, nhưng import Gen 6 chỉ nằm trong test/audit.
- Unit test chứng minh thay score/signal Gen 6 giả không làm đổi output SSI.
- Mỗi prediction công bố input_layer=shared_raw, bctc_engine=ssi, standalone=true, gen6_dependencies=[].
