# Quy tắc chuẩn: Gen 6 benchmark, SSI standalone

Cập nhật: 2026-12-04. Repository duy nhất: `vn99instrumental-web/vnstock-cron-v2.0`.

Tài liệu này là nguồn quyết định ưu tiên cao nhất cho kiến trúc Gen 6/SSI. Nếu tài liệu cũ mâu thuẫn, áp dụng tài liệu này.

## 1. Invariant không được vi phạm

1. Gen 6 là benchmark một chiều về độ phủ dữ liệu, format hiển thị, công thức chỉ báo và scoring.
2. Không được làm mất dữ liệu Gen 6, đổi dữ liệu Gen 6 thành null, hoặc chọn batch Gen 6 kém hơn chỉ để tạo parity với SSI.
3. SSI là engine độc lập end-to-end. Tắt hoặc làm lỗi Gen 6 không được làm SSI ngừng collect, calculate, publish hoặc revalidate.
4. Hai engine có thể nhận cùng một release provider-raw SSI/FHSC. Chia sẻ raw không phải là phụ thuộc Gen 6.
5. Hai engine không được đọc feature, signal, factor, score, decision, ledger hay serving artifact của nhau để tính toán.
6. Missing ở SSI phải giữ null và highlight vàng. Không được giảm benchmark Gen 6 để khớp missing.
7. Retry calculation phải dùng lại `raw_release_id` đã lưu; không recollect nếu raw release còn hợp lệ.

## 2. Snapshot lịch sử chỉ là migration một lần

`scripts/migrate_ssi_history_bootstrap.py` chỉ được chạy thủ công một lần cho dữ liệu provider-raw có ngày trước `cutoff_date`.

Sau khi tạo bootstrap:

- Dữ liệu nằm trong `output/ssi/raw/history-bootstrap/<bootstrap_id>`.
- Manifest phải có `historical_only=true`, `immutable=true` và `runtime_gen6_dependency=false`.
- SSI chỉ đọc bản copy thuộc namespace SSI; không đọc lại Gen 6.
- Scheduled workflow, collector, scorer và serving của SSI bị cấm gọi migration tool.
- Không refresh bootstrap khi Gen 6 cập nhật. Dữ liệu sau cutoff phải do SSI/FHSC collector cập nhật.

Vì vậy, “copy một lần” không có nghĩa là mỗi lần update cash flow lại đọc Gen 6. Đó chỉ là điểm khởi tạo lịch sử đã đóng băng.

Dashboard History có snapshot riêng nhưng cùng nguyên tắc:

- `scripts/migrate_ssi_serving_history_bootstrap.py` copy một lần các row trước cutoff vào `output/serving/ssi/history-bootstrap/<bootstrap_id>`.
- Snapshot này chỉ dùng hiển thị lịch sử, không tham gia current SSI score hoặc IC.
- Web SSI runtime verify manifest/hash/bytes/row count/cutoff và chỉ đọc namespace SSI.
- Tool từ chối chuyển sang snapshot khác sau khi đã khởi tạo; scheduled workflow bị cấm gọi tool.
- Production PR #99 merge SHA `48de06a5c482a5947bec568eb308d146008e3a02`; Vercel PASS; 1.100 row/profile, max date 2026-11-30 và hash/bytes/row count đều khớp.

## 3. Luồng runtime chuẩn

```text
n8n intraday/daily/weekly
  -> unified collector: persist một provider-raw release SSI-first/FHSC fallback
  -> Gen 6 calculator: namespace/cache/serving Gen 6
  -> SSI calculator: namespace/cache/serving SSI
```

Gen 6 chạy trước để giảm xung đột publish, nhưng SSI vẫn phải được dispatch nếu Gen 6 lỗi. Parity gate là kiểm tra chất lượng, không phải dependency để SSI tính điểm.

`vnstock6_native_candidate.yml` là manual-only. Merge code/docs không được tự chạy collector; collect chỉ đến từ cadence n8n/unified hoặc thao tác manual có chủ đích.

## 4. Hợp đồng BCTC cho SSI standalone

### Thu thập

- Nguồn runtime của SSI: FHSC direct cho balance sheet, income statement và cash flow.
- Cadence refresh đầy đủ: weekly. Intraday/daily dùng last-known-good thuộc namespace SSI.
- Mỗi response phải lưu raw envelope, source, endpoint, symbol, parameters, fetched_at, status, row_count và hash.
- Lỗi từng mã không được xóa dữ liệu tốt trước đó. Mã lỗi được retry ở lần weekly tiếp theo hoặc repair run dùng cùng collector SSI.
- Không dùng `output/finance/cache`, `output/vnstock6`, `output/history/vnstock6` hay module `scripts/vnstock6_*` làm fallback SSI.

### Chuẩn hóa và tính toán

- Chọn kỳ báo cáo theo ngày tín hiệu; không dùng báo cáo công bố sau ngày chấm điểm.
- Chuẩn hóa alias, dấu, đơn vị và kỳ quý/năm trong SSI normalization/feature engine.
- Công thức signal/factor/score phải benchmark theo Gen 6 nhưng được triển khai và test trong module SSI.
- Provenance của từng chỉ báo phải chỉ ra current SSI release, SSI last-known-good hoặc immutable SSI history bootstrap.

### Điều kiện cutover parity BCTC

Không được tuyên bố “same data & scoring” chỉ vì cùng field name. Trước khi parity BCTC được bật bắt buộc:

1. Đủ raw FHSC hợp lệ theo ngưỡng coverage cho cả ba báo cáo.
2. So khớp symbol-period-item sau alias và unit normalization.
3. So khớp cash-flow/fundamental/growth signal với benchmark Gen 6.
4. Mọi mismatch phải phân loại thành source difference, period selection, alias/unit hoặc formula.
5. Chỉ publish parity khi gate 17 signal, score, decision và display đều pass; Gen 6 không bị giảm coverage.

## 5. Audit xác minh ngày 2026-12-04

Gen 6 đã được khôi phục và deploy production từ raw release `20261203T072638Z-8c664685` kết hợp fallback BCTC lịch sử do Gen 6 sở hữu:

- 100 mã cho mỗi profile 4.17, 4.18 và 4.19.
- `s_cf_core`: 100/100 mã.
- `s_insider`: 74/100 mã.
- `s_depth_wall`: 83/100 mã.
- Candidate validation: PASS, 300 serving rows, 0 failed symbol.
- GitHub PR #97 restore code; PR #98 deploy tại merge SHA `87e1a3978ec5f1c9943c706595bfeb04de6301bc`; Vercel production và Web quality gate PASS.

SSI hiện chưa đạt parity BCTC:

- Cash-flow signal khả dụng 64/100 trong raw audit hiện tại.
- History bootstrap có balance 93, income 94 và cash-flow 90 envelope usable.
- 10 mã không có cash-flow raw usable trong bootstrap: BWE, CTS, MBB, MSB, PC1, PLX, VIC, VND, VPB, VRE.
- Khi bỏ sector exclusion và tính trực tiếp từ FHSC hiện tại, vẫn có 25 mã lệch cash-flow signal so với Gen 6. Đây là khác biệt raw/kỳ/chuẩn hóa cần xử lý, không được che bằng cách hạ Gen 6.

## 6. Acceptance gates

SSI chỉ được gọi là standalone và parity khi đồng thời đạt:

- `python -m scripts.validate_ssi_standalone` PASS.
- Python/workflow/web runtime không gọi migration tool hoặc đọc namespace Gen 6.
- Tắt Gen 6 vẫn collect/calculate/publish SSI thành công từ SSI/FHSC raw.
- Gen 6 benchmark coverage không giảm.
- BCTC provenance và point-in-time selection hợp lệ.
- Today/Buy của ba scoring profile có cùng schema, format, đơn vị và adapter.
- Gate so sánh 17 signal, score, decision, display PASS trên cùng market observation.
