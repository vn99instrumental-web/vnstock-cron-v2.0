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
- `output/ssi/raw/history-bootstrap/<bootstrap_id>` immutable, past-only.
- SSI last-known-good raw releases trước đó.
- Config và formula trong `config/ssi_*.json`, `scripts/ssi_*.py`.

## SSI bị cấm đọc hoặc import

- `vnstock`, `vnstock-oapi`, `vnstock_quant`.
- `scripts/shared_raw_collector.py`, `scripts/shared_normalization.py`, `scripts/vnstock6_*`.
- `output/finance/cache`, `output/ohlc`, `output/market/vnindex.json`.
- `output/history/vnstock6`, `output/serving/vnstock6`, `output/vnstock6`.
- Bất kỳ calculated Gen 6 feature/signal/factor/score/decision/ledger.

## Ngoại lệ migration một lần

`scripts/migrate_ssi_history_bootstrap.py` chỉ được chạy thủ công cho raw history trước cutoff. Sau khi copy:

- SSI đọc bản immutable trong namespace SSI.
- Runtime không đọc lại nguồn Gen 6.
- Tool migration bị cấm trong SSI workflow và unified scheduled workflow.
- Không update bootstrap theo mỗi lần Gen 6 thay đổi.
- Dữ liệu sau cutoff do SSI/FHSC direct collector sở hữu.

## Source policy

- SSI direct: reference, OHLCV, intraday, foreign/session data trước.
- FHSC direct: BCTC, order book, proprietary, insider và endpoint SSI không có.
- BCTC current refresh weekly; intraday/daily dùng SSI-owned last-known-good.
- Missing giữ null/excluded và highlight vàng; không dùng calculated Gen 6 để bù.

## Acceptance

SSI chỉ được coi là standalone khi boundary validator PASS, raw manifest có `gen6_dependency=false` và `vnstock_dependency=false`, tắt Gen 6 không ảnh hưởng SSI, và production workflow không gọi migration/Gen 6 namespace.
