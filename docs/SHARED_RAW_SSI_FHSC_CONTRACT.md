# Shared raw SSI/FHSC contract

Ngày hiệu lực: 2026-11-27
Schema: `shared-raw-release-v1`

## Bổ sung contract phiên thị trường và incremental consumer - 2026-11-30

- `collected_at`/`created_at` là thời điểm collector chạy; không được dùng làm ngày tín hiệu.
- `market_signal_date` là phiên giao dịch hợp lệ mới nhất có cả VNINDEX và equity OHLC coverage; `market_observed_at` và `market_snap_time` là thời điểm quan sát của phiên đó. `signal_date` được giữ tương thích và phải bằng `market_signal_date`.
- Release cũ chưa có ba field market-session được consumer suy ra từ raw OHLC bất biến; không sửa manifest/raw đã publish.
- Mỗi consumer chỉ tính release được truyền vào. Gen 6 và SSI lưu calculated history riêng; retry/formula rebuild tái sử dụng raw release, không gọi collector và không quét tính lại mọi release lịch sử.
- Unified GitHub workflow chỉ nhận `workflow_dispatch`. n8n live là scheduler: intraday 09:25/10:25/11:25/13:25/14:25 ngày làm việc, daily 15:05 ngày làm việc, weekly 07:15 Chủ nhật (ICT).

## Mục đích

Đây là lớp dùng chung duy nhất giữa Gen 6 và SSI. Collector chỉ lưu payload nguyên bản từ SSI/FHSC cùng metadata vận chuyển; không tính ratio, indicator, feature, signal, score hay decision. Hai calculator đọc cùng một `release_id` nhưng tự chuẩn hóa và tính toán độc lập:

- Gen 6 dùng `vnstock_quant.fa` và các profile Gen 6.
- SSI dùng normalizer, BCTC calculator và scoring riêng của SSI; không import `vnstock_quant.fa` hay artifact Gen 6.

## Namespace và tính bất biến

- Pointer: `output/shared-raw/ssi-fhsc/current.json`.
- Release: `output/shared-raw/ssi-fhsc/releases/<release_id>/`.
- `release_id`: `YYYYMMDDTHHMMSSZ-<8 hex>`.
- Release đã tồn tại không được ghi đè. Pointer chỉ publish sau khi coverage, manifest và toàn bộ SHA-256 pass.
- Schema: `schemas/shared_raw_release.schema.json`.
- Mỗi consumer bắt buộc nhận đúng `raw_release_id`; không được tự suy ra release mới nhất trong lúc chạy production.
- Retry calculator phải tái sử dụng đúng release đó. Chỉ cadence collector mới được gọi provider và tạo release mới; lỗi tính toán, build hoặc publish không được phép kích hoạt recollect.

## Cadence và dataset

Mỗi dòng JSONL là một envelope gồm `source`, `endpoint`, `symbol`, `parameters`, `fetched_at`, `status`, `row_count`, `raw_sha256`, `rows` và lỗi đã loại message nhạy cảm. `rows` giữ nguyên các cột provider trả về. Ba dataset BCTC được lưu dưới dạng deterministic gzip (`*.jsonl.gz`) để giữ nguyên toàn bộ provider rows mà vẫn nằm dưới giới hạn blob của GitHub; hash trong manifest áp dụng trên bytes đã nén và verifier giải nén trước khi kiểm tra envelope.

| Cadence | SSI | FHSC | Không gọi |
|---|---|---|---|
| `intraday` | reference, VNINDEX/equity daily OHLCV, 5m OHLCV, foreign flow, session stats | foreign fallback, active-session fallback, order book | BCTC, proprietary, insider |
| `daily` | reference, VNINDEX/equity daily OHLCV, foreign flow, session stats | foreign/active-session fallback, proprietary, insider | intraday 5m, 3 BCTC statements, order book mới |
| `weekly` | reference, VNINDEX/equity daily OHLCV, foreign flow, session stats | foreign/active-session fallback, 3 BCTC statements, proprietary, insider, order book | intraday 5m |

SSI có thể dùng dataset chậm từ raw release gần nhất trước đó khi cadence hiện tại cố ý không thu endpoint đó. Gen 6 dùng cache đã tính của chính Gen 6 cho cùng mục đích. Không consumer nào được fallback sang artifact đã tính của calculator còn lại.

## Quality gate

- Ít nhất 80 mã có daily OHLCV thành công, hoặc toàn bộ universe nếu nhỏ hơn 80.
- VNINDEX OHLCV phải thành công.
- Mọi dataset và payload envelope phải khớp SHA-256.
- `cadence` phải là `intraday`, `daily` hoặc `weekly`.
- `contract.calculated_fields=[]` và `gen6_dependency=false`.
- Empty/error giữ nguyên null và provenance; không đổi thành 0.

## CLI và orchestration

```bash
~/.venv_6x/bin/python scripts/shared_raw_collector.py collect --cadence intraday
~/.venv_6x/bin/python scripts/shared_raw_collector.py collect --cadence daily
~/.venv_6x/bin/python scripts/shared_raw_collector.py collect --cadence weekly
~/.venv_6x/bin/python scripts/shared_raw_collector.py verify
```

n8n chỉ dispatch `.github/workflows/shared_raw_ssi_fhsc.yml` với `engine=both`. Mỗi trigger tạo đúng một GitHub Actions run. Run này publish raw trước, sau đó chạy tuần tự Gen 6 và SSI từ cùng `raw_release_id`, ghi vào hai namespace riêng và revalidate dashboard một lần. Không dispatch workflow con.

Daily chỉ cập nhật market/flow sau đóng cửa; không tải lại BCTC. Weekly mới tải ba báo cáo FHSC và order book làm safety refresh. Calculator-only retry truyền `raw_release_id` đã có và chọn `engine=gen6|ssi|both`, nên không gọi provider lần nữa. File import n8n canonical: `n8n/shared-raw-ssi-fhsc-schedule.json`.
