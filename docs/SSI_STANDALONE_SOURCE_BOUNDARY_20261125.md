# Ranh giới kiến trúc SSI standalone

Cập nhật: 2026-12-04. Quy tắc đầy đủ: `GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md`.

## Quyết định chuẩn

Gen 6 và SSI chạy song song nhưng không có calculated dependency. Gen 6 là benchmark một chiều; SSI follow format/công thức mà không đọc feature, signal, factor, score, decision hoặc serving của Gen 6.

```text
n8n cadence
  -> collect/persist một provider-raw release SSI-first/FHSC
  -> Gen 6 calculator/cache/serving riêng
  -> SSI calculator/cache/serving riêng
```

Shared provider-raw được phép. Một Gen 6 run thành công không phải điều kiện để SSI collect hoặc calculate.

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

## Hai migration thủ công một lần

- `scripts/migrate_ssi_history_bootstrap.py`: copy provider-raw history trước cutoff để SSI tự tính feature.
- `scripts/migrate_ssi_serving_history_bootstrap.py`: copy frozen display-history trước cutoff vào namespace SSI; không tham gia current score hoặc IC.

Sau khi khởi tạo:

- SSI chỉ đọc bản immutable thuộc namespace SSI; runtime không đọc lại Gen 6.
- Hai tool migration bị cấm trong SSI workflow và unified scheduled workflow.
- Bootstrap không update theo mỗi lần Gen 6 thay đổi và serving bootstrap từ chối chuyển sang snapshot khác.
- Dữ liệu sau cutoff do SSI/FHSC direct collector và SSI calculator sở hữu.

## Source policy

- SSI direct: reference, OHLCV, intraday, foreign/session data trước.
- FHSC direct: BCTC, order book, proprietary, insider và endpoint SSI không có.
- BCTC current refresh weekly; intraday/daily dùng SSI-owned last-known-good.
- Missing giữ null/excluded và highlight vàng; không dùng calculated Gen 6 để bù.

## Acceptance

SSI chỉ được coi là standalone khi boundary validator PASS cho Python/workflow/web adapter, raw manifest có `gen6_dependency=false` và `vnstock_dependency=false`, tắt Gen 6 không ảnh hưởng SSI, production workflow không gọi migration và web runtime không đọc Gen 6 namespace.
