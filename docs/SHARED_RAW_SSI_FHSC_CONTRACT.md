# Canonical SSI/FHSC raw contract

Cập nhật: 2026-12-03. Tài liệu này thay thế các mô tả cũ về `output/shared-raw/ssi-fhsc` và dispatcher legacy.

## Boundary

- Raw pointer: `output/ssi/raw/current.json`.
- Immutable release: `output/ssi/raw/releases/<release_id>`.
- Raw chỉ chứa provider payload và transport metadata; `contract.calculated_fields=[]`, `gen6_dependency=false`, `vnstock_dependency=false`.
- Collector canonical: `scripts.ssi_direct_collector`.
- Gen6 consumer: `scripts/vnstock6_raw_adapter.py` + calculator Gen6.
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

## Orchestration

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
- Gen6 failure không cấm SSI standalone publish. Khi Gen6 thành công, SSI unified run bật exact parity gate.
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
- Parity fail khi cả hai thành công: chặn SSI publication của release đó và giữ report chi tiết.
- Provider missing: giữ null/vàng, không fallback calculated artifact.
