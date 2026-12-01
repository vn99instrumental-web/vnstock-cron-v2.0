# Ranh giới kiến trúc SSI standalone

## Shared normalization is allowed; calculated dependency is not - 2026-12-01

The independent boundary is now defined after provider-neutral normalization, not before it.

- Allowed shared inputs: verified raw SSI/FHSC envelopes, per-symbol raw fallback lineage, source-selection policy, raw OHLC history selection, EMA warm-up semantics, and canonical BCTC line/period/unit normalization.
- Forbidden shared outputs: technical features, ratios after calculator scoring transformation, `s_*`, factors, regime, scores, decisions, confidence, ledger rows, and serving rows.
- SSI may temporarily use `output/ohlc` and `output/market/vnindex.json` only as raw historical observations when the current SSI release is shorter than 252 sessions. It may not read `output/vnstock6/*-factors.json`, Gen 6 signals or scores.
- Both calculators independently implement the signal/factor/profile calculation after the normalized input contract. Formula parity tests may import both implementations; SSI production runtime may not.
- Numeric parity is checked before dual publication. When both engines succeed, any signal/score/decision drift blocks both new namespaces. When one engine fails, the successful engine remains independently publishable and the dashboard health state identifies the failed engine.

## Independent failure and publication contract - 2026-12-01

- Collection remains shared and immutable: one n8n cadence creates one SSI/FHSC raw release.
- Calculation and publication are isolated. Gen 6 runs and publishes first; SSI then runs and publishes from the same `raw_release_id`.
- A Gen 6 failure does not prevent SSI calculation/publication. An SSI failure does not roll back a successfully published Gen 6 result.
- Retry uses the same stored release with `engine=gen6` or `engine=ssi`; single-engine runs without `raw_release_id` are rejected.
- Parity remains an alerting/quality gate after both calculations. A parity failure fails the GitHub run and records `pair.status=FAIL`, but does not delete already validated per-engine outputs.
- Dashboard readers stay isolated by namespace and show an amber status for the affected engine while continuing to serve its last-known-good publication.

Production verification: [run 46554593826](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/46554593826) reused stored release `20261130T072957Z-56679bd0` and skipped provider persistence. Gen 6 and SSI calculated and published in order from that same raw release; pair parity passed, engine health was published separately, Vercel revalidation succeeded, and the final alert gate passed.

## Xác minh production - 2026-12-01

- Run `46554593826` dùng cùng raw release `20261130T072957Z-56679bd0` cho hai calculator và skip bước persist raw, chứng minh calculator retry không recollect.
- Hai calculator ghi ledger/serving riêng; runtime parity chỉ kiểm lineage/session/universe/contract/output equality, không truyền calculated data giữa hai engine.
- SSI metadata production: `input_layer=shared_raw`, `feature_engine=ssi`, `bctc_engine=ssi`, `standalone=true`, `gen6_dependencies=[]`.
- Publication tách theo engine: Gen 6 và SSI publish namespace riêng ngay sau validation của chính engine đó. Parity/final gate vẫn báo lỗi, health status được revalidate để dashboard cảnh báo đúng engine.
- Cache depth chỉ được dùng khi cùng signal date và bundle có đầy đủ order book, average order size dương, `depth_captured_at`; stale `active_session` bị loại.

## Bổ sung contract lineage dùng chung - 2026-11-30

Shared transport được phép resolve từng endpoint từ immutable provider raw đã verify, nhưng phải công bố `raw_input_release_ids` cho cả hai calculator. BCTC/proprietary/insider có thể dùng release raw gần nhất trước đó khi endpoint của release hiện tại hoàn toàn thiếu; order book chỉ được fallback trong cùng `market_signal_date`. Hai calculator phải nhận cùng mapping lineage này.

Không được gọi phần thiếu trên là dữ liệu Gen 6: đó vẫn là raw SSI/FHSC trong namespace trung lập. Sau bước resolve, Gen 6 và SSI tự normalize/tính toán độc lập. Runtime parity gate chỉ so contract, snapshot, universe, signal-name set và raw lineage; nó không truyền kết quả tính toán giữa hai engine.


Ngày: 2026-11-25
Trạng thái: đã triển khai; ranh giới bắt buộc cho runtime và dashboard

## Mục tiêu bất biến

Gen 6 và SSI là hai bộ tính độc lập. Hai hệ thống được phép dùng cùng dữ liệu gốc từ cùng nhà cung cấp, nhưng không được dùng kết quả tính toán của nhau.

- Nguồn thị trường chung: SSI.
- Nguồn BCTC/fundamental chung: FHSC (Finhay).
- Gen 6 sở hữu công thức, feature, score, decision và ledger Gen 6.
- SSI sở hữu công thức, feature, score, decision và ledger SSI.
- SSI phải chạy thành công khi toàn bộ artifact `output/serving/vnstock6`, `output/history/vnstock6`, cache factor Gen 6 và các module `scripts/vnstock6_*` không tồn tại.

## Được phép dùng chung

- Payload raw/immutable của SSI và FHSC.
- Metadata nguồn: endpoint, symbol, source timestamp, received timestamp, unit, fiscal period, publication/effective time khi có, raw hash và quality state.
- Lớp transport/collector có thể tái sử dụng để tránh gọi API trùng lặp, với điều kiện output nằm trong namespace trung lập và không chứa feature/ratio/score đã tính.
- Lịch giao dịch, universe và schema raw đã được kiểm chứng nếu không phụ thuộc công thức của một calculator.
- Ngoại lệ presentation-only: `/ssi/history` được phép đọc Gen 6 serving history để hiển thị symbol-date lịch sử mà SSI chưa từng tạo. Row phải giữ nguyên `calculation_engine=gen6`, version Gen 6 và nhãn vàng `Gen 6 lịch sử`; không được đổi nhãn thành SSI hoặc đi vào SSI score/outcome/IC/today/buy/analysis.

## Không được phép dùng chung

- `output/serving/vnstock6/**` hoặc `output/history/vnstock6/**` làm input cho SSI.
- `output/vnstock6/fundamental-factors.json`, `market-factors.json` hoặc cache nào chứa kết quả do Gen 6 tính.
- Các field `s_*`, factor, regime, score, decision, confidence hoặc feature kỹ thuật/BCTC đã materialize bởi Gen 6.
- Module tính toán `scripts/vnstock6_*`, `vnstock_quant.fa` của Gen 6 hoặc workflow Gen 6 như điều kiện bắt buộc để chạy SSI.
- Gắn nhãn dữ liệu “raw/shared source” cho một row đã chứa ratio, growth, cash-flow quality hoặc signal được tính sẵn.

## Ranh giới BCTC

SSI đọc trực tiếp raw BCTC FHSC và có bộ chuẩn hóa/tính toán riêng. Bộ SSI phải tự thực hiện tối thiểu:

1. Chuẩn hóa balance sheet, income statement và cash-flow theo symbol, kỳ, loại báo cáo, revision và đơn vị.
2. Chọn kỳ hiện hành/kỳ so sánh theo quy tắc point-in-time; không dùng thời điểm fetch thay cho thời điểm công bố.
3. Tính ROE, ROA, gross margin, net margin, current ratio và debt/equity theo công thức SSI.
4. Tính tăng trưởng doanh thu/lợi nhuận YoY và các trường hợp mẫu số âm/0 theo quy tắc SSI.
5. Tính CFO, cash-flow quality và ngoại lệ ngành tài chính theo quy tắc SSI.
6. Ghi `bctc_engine=ssi`, phiên bản công thức, input hash và lý do null/error vào artifact.

Gen 6 có thể tính các metric tương tự từ cùng raw payload, nhưng kết quả Gen 6 chỉ dùng để đối chiếu chẩn đoán, không làm input hoặc fallback của SSI.

## Trạng thái triển khai hiện tại

- `scripts/ssi_independent_pipeline.py` và `scripts/ssi_raw_features.py` build 17 signal, BCTC/market feature, score và decision trực tiếp từ shared raw; không import scorer, factor cache hoặc serving input Gen 6.
- Shared raw nằm trong namespace trung lập `output/shared-raw/ssi-fhsc/releases/<raw_release_id>` và được hash/verify trước khi cả hai calculator dùng.
- `.github/workflows/shared_raw_ssi_fhsc.yml` thực hiện collector, Gen 6 và SSI trong một GitHub run, nhưng ghi calculation/ledger/serving vào namespace riêng. Lỗi một calculator được ghi nhận độc lập và gate cuối báo đúng consumer thất bại.
- Dashboard `/ssi/history` có display-only Gen 6 fallback cho symbol-date SSI chưa có, thay cho backfill. SSI today/buy/analysis/outcome/IC vẫn chỉ đọc output SSI.
- Test contract kiểm tra SSI scoring không phụ thuộc Gen 6, fallback chỉ nằm ở history và provenance Gen 6 không bị đổi nhãn.
- SSI registry hiện có ba profile độc lập 4.17/4.18/4.19-shadow. Việc đối chiếu weight/extras với Gen 6 chỉ diễn ra trong test/audit; runtime SSI chỉ đọc config và module SSI.
- Standalone validator cấm cả vnstock6 lẫn vnstock_quant trong runtime SSI.

## Tiêu chí hoàn thành

SSI chỉ được đánh dấu `standalone=true` khi đồng thời thỏa các điều kiện:

- Không có import, path input hoặc workflow dependency tới `vnstock6`/Gen 6 calculator.
- Xóa/đổi tên tạm thời toàn bộ artifact Gen 6 vẫn build được SSI từ raw SSI/FHSC.
- BCTC SSI được tính từ fixture raw độc lập, có golden tests cho công thức và trường hợp ngành.
- Metadata công bố `input_layer=shared_raw`, `bctc_engine=ssi`, `gen6_dependencies=[]`.
- Backfill/forward ledger chạy lại từ raw và quality gate đạt yêu cầu đã chốt.
- Calculator SSI chạy độc lập từ shared raw và không cần artifact/runtime Gen 6. Unified production workflow publish từng engine độc lập; lỗi một engine không chặn output hợp lệ của engine kia. Health/parity status và cảnh báo màu vàng công khai trạng thái lệch thay vì che giấu hoặc rollback dữ liệu tốt.

Backlog và thứ tự triển khai: [SSI_STANDALONE_PENDING_TASKS_20261125.md](SSI_STANDALONE_PENDING_TASKS_20261125.md).
