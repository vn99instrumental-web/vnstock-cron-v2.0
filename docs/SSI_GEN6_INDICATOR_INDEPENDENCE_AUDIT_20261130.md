# Audit độc lập bộ chỉ báo Gen6 và SSI

Cập nhật: 2026-12-03. Kết luận lịch sử: PASS cho **hai calculator trên cùng raw release**, không chứng nhận kiến trúc nguồn độc lập được làm rõ ngày 2026-12-05. PR #102 đã tách production Gen 6 dùng vnstock và SSI dùng SSI/Finhay; cần chứng minh lại provenance, Gen 6-off và parity trên cùng market observation. Xem [quy tắc hiện hành](GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md) và [task pending](SSI_STANDALONE_PENDING_TASKS_20261125.md).

## Independence boundary

| Layer | Gen6 | SSI | Shared? |
|---|---|---|---|
| Provider raw | canonical SSI/FHSC release or native vnstock path | canonical SSI/FHSC release | Shared only in unified raw mode |
| Raw history | Gen6 raw adapter accumulates verified releases | SSI raw-history loader | Same policy, separate implementation |
| Technical | Gen6/vnstock_quant calculator | `ssi_raw_features.py` | No |
| BCTC | Gen6 factor calculator | SSI normalization/formulas | No |
| 17 signals | `vnstock6_v4_scoring.py` | `ssi_independent_pipeline.py` | Same contract only |
| Profile scoring | Gen6 profile registry | SSI-owned config/registry | Same specification, no runtime call |
| Ledger/serving | `output/.../vnstock6` | `output/.../ssi` | No |

SSI runtime has no import of `scripts/vnstock6_*` or `vnstock_quant`, and does not read Gen6 serving/history/factor outputs for calculation. Turning off Gen6 does not prevent standalone SSI calculation. The display-only historical adapter remains excluded from SSI calculation/IC/today/buy.

## Production mismatch root causes and fixes

| Observed mismatch | Root cause | Fix |
|---|---|---|
| `ff_net` | FHSC emitted nested `net/buy/sell.total.value`; Gen6 read flat aliases only | Add nested/provider alias normalization |
| `prop_5d` | Gen6 sliced provider order before chronological sort | Sort sessions before 5d/20d calculation |
| `depth_wall` and display fields | FHSC book used `bids[]/asks[]`; SSI session used direct aliases | Normalize both nested book and direct SSI trade/count aliases independently |
| TCH `fund_core` | SSI used truthy fallback, replacing real debt `0` by liabilities | Fallback only when debt is `None` |
| VIB/VPB `overext_ema` | Gen6 used shorter legacy cache while SSI used newer canonical raw | Gen6 accumulates verified canonical raw history; newest observation wins |

## Verification

- 183/183 Python tests PASS.
- SSI standalone boundary PASS.
- Local calculation-only replay raw `20261203T022626Z-b4d6219a`: parity PASS, no provider call.
- Production raw `20261203T072638Z-8c664685`:
  - v6.4.17 / SSI 4.17: 100 symbols, 0 mismatches.
  - v6.4.18 / SSI 4.18: 100 symbols, 0 mismatches.
  - v6.4.19-shadow / SSI 4.19: 100 symbols, 0 mismatches.
- Gen6 run `47062545691` and SSI run `47063018606` SUCCESS; both Vercel revalidate steps SUCCESS.
- Security review: no finding.

## Coverage interpretation

Numeric parity means both calculators produce the same value or the same null from the same provider facts. It does not fabricate unavailable provider facts.

Current missing counts are identical for both engines: `depth_wall` 100, `insider` 100, `cf_core` 36, `growth_core` 6, `fund_core` 2. `ff_net` and `prop_5d` are available 100/100. Dashboard must highlight missing values amber.

## Final conclusion

Gen6 and SSI are end-to-end independent calculators with a shared immutable provider-data contract. They now produce the same signal values, scoring and decisions for all three versions on production data. No runtime dependency from SSI to vnstock or Gen6 calculated artifacts remains.
