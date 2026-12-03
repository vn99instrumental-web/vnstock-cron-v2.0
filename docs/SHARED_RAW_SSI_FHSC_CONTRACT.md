> **SUPERSEDED (2026-12-01):** tài liệu này chỉ mô tả kiến trúc lịch sử. SSI production không còn đọc shared raw/Gen6/vnstock. Xem docs/SSI_STANDALONE_SOURCE_BOUNDARY_20261125.md và docs/SSI_STANDALONE_PENDING_TASKS_20261125.md. Workflow legacy hiện chỉ fan-out sang hai workflow độc lập.
## Canonical production contract - 2026-12-02

This section supersedes the older `output/shared-raw/ssi-fhsc` and legacy-dispatcher descriptions below.

- Canonical immutable provider raw is `output/ssi/raw/releases/<release_id>` with pointer `output/ssi/raw/current.json`.
- `scripts.ssi_direct_collector` is the only collector in the unified run. It calls SSI first and FHSC only for configured fallback/slow endpoints, then persists provider rows before any calculation.
- `.github/workflows/unified_raw_gen6_ssi.yml` is the n8n entry point. It collects once, dispatches Gen 6 first, waits, then dispatches SSI with the same `raw_release_id`.
- Gen 6 and SSI calculate independently. Gen 6 reads raw through `vnstock6_raw_adapter`; SSI reads raw through its own raw store/features. Neither consumes the other's calculated artifact.
- Gen 6 may still run its native vnstock collector when manually dispatched without `raw_release_id`. SSI never imports or requires vnstock.
- Calculation retry reuses an existing release and never recollects. SSI stays runnable if Gen 6 is disabled or fails.
- Direct SSI OHLC is VND at rest and normalized to kVND independently by both consumers. Intraday aggregation is chronological. BCTC, money values and turnover retain their declared units.
- The recurring market window stays 90 days. Earlier history is owned by the immutable SSI bootstrap copied once from Gen 6; no recurring backfill is allowed.
- When both engines succeed, SSI publication is gated by exact parity of 17 signals, trade/hold scores and decisions for the current release. Missing provider data remains null and amber.
- Canonical n8n export: `n8n/shared-raw-ssi-fhsc-schedule.json`; workflow target: `unified_raw_gen6_ssi.yml`.

# Shared raw SSI/FHSC contract

## Shared selection, normalization and cache policy - 2026-12-01

This section supersedes older text that allowed the two calculators to choose different private caches.

1. Source order is deterministic and shared: current-session SSI first, current FHSC second, then the latest usable verified raw cache. A stale SSI snapshot never wins over a current FHSC snapshot.
2. The raw resolver fills missing symbols, not only a completely missing dataset. BCTC/proprietary/insider may use the latest usable older raw envelope. Order book may use older raw only when `market_signal_date` is identical.
3. OHLC/EMA input is SSI raw. When the current immutable release contains fewer than 252 sessions, both calculators may read the existing `output/ohlc/<symbol>.json` and `output/market/vnindex.json` raw-history cache. Current release rows override cached dates; at most 900 sessions are retained. No calculated Gen 6 field is shared.
4. BCTC line aliases, point-in-time quarter filtering, TTM/average balance semantics and financial-sector cash-flow exclusion are normalized once in `scripts/shared_normalization.py`. Gen 6 and SSI then calculate their own 17 signals, factors, scores and decisions from the same canonical inputs.
5. Raw runs must not read Gen 6 calculated market-factor or legacy finance overlays as fallback. Cache identity includes the shared normalization policy version and raw lineage.
6. The shared resolver caches immutable-manifest verification in-process, so retry/calculation does not repeatedly hash the same release for every endpoint.
7. Publication requires numeric parity when both engines succeed: all 17 signal values, `score_trade`, `score_hold` and decision must match. A one-engine success may still publish if the other engine failed; a two-engine parity failure blocks both new calculated publications.

Ngày hiệu lực: 2026-11-27
Schema: `shared-raw-release-v1`

## Bổ sung contract phiên thị trường và incremental consumer - 2026-11-30

- `collected_at`/`created_at` là thời điểm collector chạy; không được dùng làm ngày tín hiệu.
- `market_signal_date` là phiên giao dịch hợp lệ mới nhất có cả VNINDEX và equity OHLC coverage; `market_observed_at` và `market_snap_time` là thời điểm quan sát của phiên đó. `signal_date` được giữ tương thích và phải bằng `market_signal_date`.
- Release cũ chưa có ba field market-session được consumer suy ra từ raw OHLC bất biến; không sửa manifest/raw đã publish.
- Mỗi consumer chỉ tính release được truyền vào. Gen 6 và SSI lưu calculated history riêng; retry/formula rebuild tái sử dụng raw release, không gọi collector và không quét tính lại mọi release lịch sử.
- Unified GitHub workflow nhận `workflow_dispatch` từ n8n. Nhánh giới hạn `unified-run-*` là đường chạy khẩn cấp/manual, luôn dùng `daily + both`; các nhánh khác không kích hoạt. n8n live vẫn là scheduler chính: intraday 09:25/10:25/11:25/13:25/14:25 ngày làm việc, daily 15:05 ngày làm việc, weekly 07:15 Chủ nhật (ICT).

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
