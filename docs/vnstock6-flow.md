# Gen6 và SSI production flow
## Production flow update - 2026-12-02

- n8n dispatches only `.github/workflows/unified_raw_gen6_ssi.yml` per cadence.
- The orchestrator collects SSI/FHSC raw once into `output/ssi/raw`, persists it, and passes one immutable `raw_release_id` to both calculators.
- Gen 6 runs first using its own vnstock_quant/profile implementation through a provider-raw adapter; SSI runs second using its independent Python normalizer/scorer.
- The two engines share source rows and cache selection, not features, signals, scores or decisions.
- If Gen 6 fails, SSI is still dispatched and may publish independently. If Gen 6 succeeds, the unified run enables the strict parity gate before SSI publication.
- Manual Gen 6 without `raw_release_id` still uses its native vnstock collector. Manual SSI remains direct SSI/FHSC and never requires vnstock.
- Direct SSI prices are normalized VND -> kVND for both consumers; dashboard formatting is shared and missing values are amber.
- Historical data before the SSI cutoff remains the one-time SSI-owned bootstrap; each recurring collector run keeps the 90-day correction window.

The older independent-fan-out description below is retained only as historical context and is superseded by this section.

Cập nhật 2026-12-01. Repository canonical: `vn99instrumental-web/vnstock-cron-v2.0`.

## Kiến trúc canonical

- Gen6: `.github/workflows/gen6_e2e_production.yml`; dùng venv vnstock Gen6, collector/cache/raw/calculation/serving của Gen6.
- SSI: `.github/workflows/ssi_e2e_production.yml`; gọi trực tiếp SSI FastConnect v3 và FHSC Open API, raw tại `output/ssi/raw`, không import/đọc vnstock hoặc Gen6 trong runtime.
- n8n là scheduler duy nhất. `n8n/parallel-gen6-ssi-schedule.json` fan-out mỗi cadence thành hai GitHub Actions run độc lập.
- Hai workflow dùng concurrency group khác nhau. Một version lỗi không chặn, rollback hoặc kích hoạt recollect cho version còn lại.
- `.github/workflows/shared_raw_ssi_fhsc.yml` và `.github/workflows/ssi_independent_production.yml` chỉ còn là compatibility dispatcher; không còn collect/calculate shared raw.

## Lịch n8n (Asia/Ho_Chi_Minh)

| Cadence | Lịch | Gen6 | SSI |
|---|---|---|---|
| intraday | Thứ 2-6: 09:25, 10:25, 11:25, 13:25, 14:25 | native vnstock intraday | direct SSI/FHSC intraday |
| daily | Thứ 2-6: 15:05 | native vnstock daily | direct SSI/FHSC daily |
| weekly | Chủ nhật: 07:15 | native fundamentals/weekly | direct slow data/BCTC weekly |

GitHub workflows không có `schedule:`. n8n dispatch với `cadence`; secret GitHub nằm trong credential n8n, không nằm trong JSON export.

## Collect, cache và retry

Mỗi workflow collect đúng một lần rồi persist raw trước khi tính. SSI calculation-only retry phải truyền một `raw_release_id` đã lưu và chỉ verify/read release đó; không gọi provider lại. Gen6 và SSI không chia sẻ runtime `raw_release_id`.

SSI có một bootstrap quá khứ bất biến tại `output/ssi/raw/history-bootstrap`. Đây là bản sao một lần của raw history Gen6 với cutoff nghiêm ngặt; sau migration, SSI sở hữu bản sao và không đọc Gen6. Dữ liệu mới chỉ do direct collector SSI tạo.

## Output và dashboard

- Gen6: `output/history/vnstock6`, `output/serving/vnstock6`.
- SSI: `output/history/ssi-independent`, `output/serving/ssi`, `web/data/ssi-independent-dashboard.json`.
- Dashboard giữ cùng format/nội dung indicator; SSI mặc định `ssi-v4.19-shadow-independent`. Giá trị thiếu giữ `null` và highlight vàng.
- `scripts/monitor_gen6_ssi_drift.py` phân biệt input drift và calculation drift; chỉ monitor, không truyền score/feature giữa hai version.

## Runbook

1. Kiểm tra `python -m scripts.validate_ssi_standalone --no-release`.
2. Dispatch workflow SSI/Gen6 riêng bằng n8n hoặc GitHub manual.
3. Với retry SSI formula/build/publish, dùng đúng `raw_release_id` đã persist.
4. Xác nhận commit raw xuất hiện trước commit calculated output.
5. Kiểm tra `/today`, `/ssi`, `/ssi/today` và drift report.

Chi tiết boundary và task: `docs/SSI_STANDALONE_SOURCE_BOUNDARY_20261125.md`, `docs/SSI_STANDALONE_PENDING_TASKS_20261125.md`.