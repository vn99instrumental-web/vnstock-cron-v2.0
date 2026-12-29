# Legacy shared-raw contract: historical implementation

Cập nhật: 2026-12-29. Tài liệu này lưu hợp đồng shared-raw trước PR #102 (05/12/2026); không mô tả đường production hiện tại. Từ ADR-018 (21/12/2026) Gen 6 lại đọc bản số gốc của SSI, nhưng khác bản dưới đây ở ba điểm: SSI chạy trước, hai bên là hai lượt chạy riêng, và phép so không chặn SSI đăng điểm. Đường đang chạy: [vnstock6-flow.md](vnstock6-flow.md). Quy tắc hiện hành: [GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md](GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md).

Từ 24/12/2026 kho `output/shared-raw` rời bản hiện tại của `main`; 183 file còn nguyên ở commit `bab9295113e108a9b778c58c8a04b21883f4ddee` (ADR-053, cách lấy lại ở [DATA_RETENTION.md](DATA_RETENTION.md)).

## Boundary

- Raw pointer: `output/ssi/raw/current.json`.
- Immutable release: `output/ssi/raw/releases/<release_id>`.
- Raw chỉ chứa provider payload và transport metadata; `contract.calculated_fields=[]`, `gen6_dependency=false`, `vnstock_dependency=false`.
- Collector canonical: `scripts.ssi_direct_collector`.
- Gen6 consumer: `scripts/vnstock6_raw_adapter.py` + calculator Gen6. PR #102 bỏ adapter này khỏi production để Gen 6 tự thu qua `vnstock`; ADR-018 dùng lại nó từ 21/12/2026.
- SSI consumer: `scripts/ssi_raw_store.py`, `scripts/ssi_raw_features.py` + calculator SSI.
- Hai calculator không đọc feature/signal/factor/score/decision/ledger của nhau.

## Source and cache policy

1. Current-session SSI là nguồn ưu tiên cho reference, OHLCV, foreign/session data.
2. FHSC chỉ dùng cho fallback/slow endpoint đã cấu hình: BCTC, foreign fallback, proprietary, insider, active-session và order book.
3. Dữ liệu real/current thắng cache. Slow data có thể resolve từ immutable raw release cũ gần nhất khi cadence hiện tại không collect endpoint đó.
4. Order book/active session chỉ dùng cùng market session; khác phiên phải trả null.
5. Raw-history technical được tích lũy qua các verified immutable release tới đúng release được yêu cầu; cùng ngày thì quan sát mới nhất thắng.
6. Lịch sử trước cutoff bootstrap được copy một lần vào SSI-owned immutable bootstrap. Không có recurring backfill từ Gen6.
7. Price provider SSI lưu VND; mỗi calculator tự normalize sang kVND đúng một lần. Turnover giữ VND billion theo contract hiển thị.
8. Missing giữ `null`; không đổi thành 0.

## Orchestration lúc đó (đã thay)

```text
n8n intraday/daily/weekly
  -> unified_raw_gen6_ssi.yml
     -> collect + verify + persist raw once
     -> Gen6 calculation-only(raw_release_id)
     -> SSI calculation-only(raw_release_id)
     -> exact parity gate when both succeeded
     -> publish two namespaces + Vercel revalidate
```

- Canonical n8n export: `n8n/shared-raw-ssi-fhsc-schedule.json`.
- Gen6 chạy trước để tránh writer conflict; SSI vẫn có failure boundary và retry riêng.
- Gen6 failure không cấm SSI standalone calculate, nhưng khi Gen6 thành công, unified run có thể bật exact parity gate trước SSI publish. Điều này chưa đáp ứng yêu cầu SSI luôn publish độc lập; chuyển gate sang báo cáo sau publish.
- Retry calculator không gọi provider và không tạo raw release mới.
- Không bật thêm GitHub schedule hoặc n8n workflow thứ hai.

## Cadence

| Cadence | Market/realtime | Slow data |
|---|---|---|
| intraday | SSI OHLCV/intraday/foreign/session; FHSC current fallback/order book | đọc last-known verified raw; không gọi BCTC/proprietary/insider chậm |
| daily | market/foreign/session; proprietary/insider theo cấu hình post-market | không tải lại toàn bộ BCTC |
| weekly | market + full configured FHSC slow endpoints | BCTC/proprietary/insider refresh |

## Quality and parity gates

- Release ID, manifest, dataset path, envelope hash và SHA-256 phải pass.
- Universe market coverage tối thiểu theo config; VNINDEX phải hợp lệ.
- Parity so sánh nullable values của đủ 17 signal, `score_trade`, `score_hold`, decision, universe, signal date, raw lineage và profile mapping.
- Production proof raw `20261203T072638Z-8c664685`: 100/100 symbols, ba profile, 0 mismatch.

## Failure handling

- Raw collect fail: không calculate từ release chưa verified.
- Một calculator fail: giữ last-known-good của engine đó; engine còn lại có thể retry/publish độc lập.
- Parity fail hiện tại khi cả hai thành công: có thể chặn SSI publication. Trạng thái đích: vẫn publish SSI, giữ report/cảnh báo mismatch để điều tra; không thay đổi Gen 6 hoặc ép dữ liệu SSI.
- Provider missing: giữ null/vàng, không fallback calculated artifact.
