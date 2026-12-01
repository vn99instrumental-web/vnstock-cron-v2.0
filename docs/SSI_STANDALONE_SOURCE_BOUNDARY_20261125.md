# Ranh giới kiến trúc SSI standalone

Cập nhật 2026-12-01. SSI độc lập end-to-end; Gen6 tiếp tục chạy song song bằng vnstock.

## Production boundary

```text
n8n cadence
  ├─> Gen6 workflow -> vnstock collector/cache -> Gen6 calculate -> Gen6 serving
  └─> SSI workflow  -> SSI/FHSC direct raw     -> SSI calculate  -> SSI serving
```

Hai nhánh có concurrency, raw release, cache, calculation status và failure domain riêng. Git chỉ được rebase/retry khi publish để xử lý concurrent writer; không có dữ liệu tính toán truyền ngang.

## SSI được phép đọc

- `output/ssi/raw/releases/<release_id>` đã verify hash/QC.
- `output/ssi/raw/history-bootstrap/<bootstrap_id>` immutable, past-only.
- Config và formula SSI trong `config/ssi_*.json`, `scripts/ssi_*.py`.

## SSI bị cấm đọc/import

- `vnstock`, `vnstock-oapi`, `vnstock_quant`.
- `scripts/shared_raw_collector.py`, `scripts/shared_normalization.py`.
- `scripts/vnstock6_*`, `output/ohlc`, `output/market/vnindex.json`.
- `output/history/vnstock6`, `output/serving/vnstock6`, Gen6 factor/signal/score/decision.

Ngoại lệ duy nhất là migration tool `scripts/migrate_ssi_history_bootstrap.py`, chạy một lần để sao chép raw history trước cutoff vào namespace SSI. Tool này không được gọi bởi SSI production workflow.

## Source policy

- Market/reference/OHLC/foreign/session: SSI direct API trước.
- BCTC/order book/proprietary/insider và endpoint SSI không cung cấp: FHSC direct.
- Cache fallback chỉ tìm trong các immutable SSI raw releases.
- Missing data giữ null/excluded theo scoring policy và hiển thị vàng; không lấy calculated Gen6 làm fallback.

## Standalone acceptance

SSI chỉ được coi là standalone khi:

1. Boundary validator không tìm thấy import/path cấm.
2. Direct collector tạo manifest `ssi-independent-raw` với hai dependency flags bằng false.
3. Feature/scoring build từ exact SSI release và bootstrap SSI.
4. Tắt Gen6 workflow không ảnh hưởng SSI collect/calculate/publish/revalidate.
5. Lỗi SSI không rollback Gen6 và ngược lại.

Code/test acceptance đã PASS. Live acceptance chờ first direct SSI run sau merge.
