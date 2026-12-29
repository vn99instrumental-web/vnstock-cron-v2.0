# Ranh giới kiến trúc SSI standalone

Cập nhật: 2026-12-29 (đường đi của số theo ADR-018). Quy tắc đầy đủ: [GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md](GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md). Một lượt chạy đi qua những bước nào: [vnstock6-flow.md](vnstock6-flow.md).

## Quyết định chuẩn

SSI tự thu số trực tiếp từ SSI và Finhay (FHSC), tự tính và tự đăng. SSI tham chiếu format, định nghĩa chỉ báo, chuẩn hóa và nội suy của Gen 6 như đặc tả rồi tự triển khai; SSI không đọc feature, signal, factor, score, decision hoặc current serving của Gen 6.

Từ ADR-018 (21/12/2026), Gen 6 tính trên chính bản số gốc mà SSI vừa thu trong cùng lượt, bằng code riêng (`vnstock_quant`), sổ riêng và màn hình riêng. Nhờ vậy hai bên so được trên cùng một dữ liệu. Gen 6 chỉ tự thu qua `vnstock` khi lượt đó SSI không có bản số gốc. Phụ thuộc chỉ đi một chiều: Gen 6 đọc số gốc của SSI, SSI không đọc gì của Gen 6.

```text
n8n cadence (một schedule owner)
  -> SSI: thu SSI + Finhay -> số gốc R -> SSI tự tính -> đăng
  -> Gen 6 (sau SSI, dù SSI xong hay lỗi): đọc R -> Gen 6 tự tính -> đăng
       không có R -> tự thu qua vnstock
  -> so hai bên trên cùng R, chỉ ghi nhận, không chặn việc đăng
```

Một Gen 6 run thành công không phải điều kiện để SSI collect, calculate, publish hoặc render. Đã kiểm trên production: 6 lượt Gen 6 lỗi từ 17/12 đến 29/12/2026 thì cả 6 lượt SSI vẫn đăng điểm; [lượt SSI 48726899193](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48726899193) ngày 11/12 đạt khi tắt hẳn workflow Gen 6; job CI `ssi_without_gen6` lặp lại phép thử này ở mỗi thay đổi của pipeline.

## SSI được phép đọc

- `output/ssi/raw/releases/<release_id>` đã verify hash/QC.
- `output/ssi/raw/history-bootstrap/<bootstrap_id>` immutable, past-only cho feature calculation.
- `output/serving/ssi/history-bootstrap/<bootstrap_id>` immutable, past-only và chỉ dùng hiển thị History.
- SSI last-known-good raw releases trước đó.
- Config và formula trong `config/ssi_*.json`, `scripts/ssi_*.py`.

## SSI bị cấm đọc hoặc import ở runtime

- `vnstock`, `vnstock-oapi`, `vnstock_quant`.
- `scripts/shared_raw_collector.py`, `scripts/shared_normalization.py`, `scripts/vnstock6_*`.
- `output/finance/cache`, `output/ohlc`, `output/market/vnindex.json`.
- `output/history/vnstock6`, `output/serving/vnstock6`, `output/vnstock6`.
- Bất kỳ calculated Gen 6 feature/signal/factor/score/decision/ledger để tính current SSI score.

## Migration thủ công một lần

- `scripts/migrate_ssi_history_bootstrap.py`: copy provider-raw history trước cutoff để SSI tự tính feature.
- `scripts/migrate_ssi_serving_history_bootstrap.py`: copy frozen display-history trước cutoff vào namespace SSI; không tham gia current score hoặc IC.
- `scripts/migrate_ssi_bctc_history_bootstrap.py`: copy CFO/LNST annual trước cutoff vào SSI-owned BCTC snapshot; không copy score/signal/decision.

Sau khi khởi tạo:

- SSI chỉ đọc bản immutable thuộc namespace SSI; runtime không đọc lại Gen 6.
- Cả ba tool migration bị cấm trong SSI workflow và mọi scheduled workflow.
- Bootstrap không update theo mỗi lần Gen 6 thay đổi và serving bootstrap từ chối chuyển sang snapshot khác.
- Dữ liệu sau cutoff do SSI/FHSC direct collector và SSI calculator sở hữu.

## Source policy

- SSI direct: reference, OHLCV, intraday, foreign/session data trước.
- Finhay (FHSC) direct: BCTC, order book, proprietary, insider và endpoint SSI không có.
- BCTC refresh ở mỗi lượt daily (23:30; từ 28/12/2026 thêm 18:30, ADR-065) + weekly (ADR-015); intraday dùng SSI-owned last-known-good.
- Missing giữ null/excluded và highlight vàng; không dùng calculated Gen 6 để bù.

## Acceptance

SSI chỉ được coi là standalone theo ranh giới mới khi boundary validator PASS cho Python/workflow/SSI web adapter, raw manifest có `gen6_dependency=false` và `vnstock_dependency=false`, tắt Gen 6 không ảnh hưởng toàn bộ SSI collect/calculate/publish/revalidate/render, parity không chặn publish, production workflow không gọi migration và SSI web adapter không đọc Gen 6 namespace để tạo dữ liệu SSI hiện tại.
