# Audit chỉ báo SSI & Gen 6 — 21/12/2026

> Phạm vi: 17 tín hiệu × 100 mã × 3 version (v4.17, v4.18, v4.19-shadow) của cả hai engine.
> Nguồn số liệu: serving `main` lúc 11:25 ICT (SSI raw `20261221T042639Z-b2a480a1`, Gen 6 release `20261221T043615Z`), raw FHSC/SSI đã lưu, log run Gen 6 [#50727925069](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/50727925069) và probe FHSC [#50731544617](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/50731544617).

## 1. Kết luận

- **Không mã nào đủ 17/17 tín hiệu ở cả hai engine.** SSI có 74 mã đạt 16/17 và 26 mã đạt 15/17. Gen 6 có 73 mã 16/17 và 27 mã 15/17.
- **Ba lỗ hổng chung của hai engine:**
  - `depth_wall` trống 100/100.
  - `insider` trống 26/100.
  - BCTC Q3/2026 chưa có cho 3 mã.
- **Hai lỗi chỉ có ở SSI:** insider bị cắt ở 20 dòng (24 mã), và insider cũ hơn 12 tháng được "hồi sinh" qua fallback (3 mã).
- **Ba lỗi chỉ có ở Gen 6:** BCTC cũ 7 ngày, slow-flow cũ 4 ngày, và lỗi nguồn không retry.
- Sau khi so 100 mã, **SSI và Gen 6 cùng quyết định ở 88/100 mã** (v4.18). Các lệch lớn có nguyên nhân rõ, xem mục 4.

## 2. Danh sách chỉ báo thiếu / lỗi

| # | Chỉ báo | Engine | Mức độ (số mã) | Nguyên nhân gốc (đã kiểm bằng data) | Cách khắc phục | Trạng thái |
|---|---|---|---|---|---|---|
| 1 | `depth_wall` | SSI + Gen 6 | 100/100 trống, `missing_trade_size` | Mẫu số "cỡ lệnh trung bình" phải **cùng phiên**. FHSC `active-session` luôn trả phiên **T-1**: 12/12 release gần nhất đều lệch ngày, ví dụ release 21/12 trả số của 18/12, `updated_at` 19/12 08:58. SSI V3 `securitiesSummary` không có số lệnh khớp. SSI V2 cần consumer ID mà dự án chưa có. | Trade tape SSI V3 (shadow) lấy được cỡ lệnh cùng phiên. Smoke 10 phút cho 100% tick có bên mua/bán, cỡ lệnh trung vị 932 cp. Từ hôm nay n8n chạy tape tự động 09:05→14:50. Đợt 2 (ADR-016): tape đóng băng snapshot bất biến lúc :22 trước mỗi lượt intraday :25; collector SSI nhúng snapshot vào raw release; features tính `depth_tape_*` bằng đúng công thức wall cũ, chỉ khi tape **đủ 100% khối lượng** (không vào muộn, không hụt, không lệch) và ≥30 lệnh chủ động. Điểm production chưa đổi; có điểm đối chứng `score_trade_shadow_depth`. | **Shadow** từ 22/12; production sau ≥30 phiên |
| 2a | `insider` | SSI | 24/100 bị cắt đúng 20 dòng | FHSC phân trang cố định 20 dòng/trang và trả `data.pagination.total_pages`. Collector chỉ đọc trang 1. Ví dụ: DXG có 2 trang, MBB có 8 trang. Gen 6 (vnstock) đọc đủ trang nên DXG ra 40 dòng ở Gen 6, 20 dòng ở SSI → SSI chấm +2, Gen 6 chấm −1. | Collector đọc mọi trang (trần 30 trang), loại trùng theo `disclosure_id`, ghi `provider_pagination` vào envelope raw. | **Đã sửa** (PR này) |
| 2b | `insider` | SSI | 3 mã chấm bằng giao dịch đã quá 12 tháng: STB, VPI, VPL | FHSC chỉ giữ khoảng 12 tháng. Khi giao dịch cũ (ví dụ STB 09/12/2025) rời cửa sổ, FHSC trả rỗng. Fallback raw lại lấy release 08/12 và chấm STB −1 bằng dữ liệu 1 năm tuổi. | Rỗng **có xác nhận phân trang** (`total_pages=0`) được coi là kết quả hợp lệ và chặn fallback về release cũ hơn. | **Đã sửa** (PR này) |
| 2c | `insider` | SSI + Gen 6 | 26/100 trống (cùng tập mã) | 25 mã FHSC trả rỗng ở cả 22/22 release từ 02/12 tới 20/12. Probe BID cho `total_pages=0`, tức FHSC xác nhận không có giao dịch. VHM có 4 dòng nhưng toàn `TRANSFER_OUT` (chuyển nhượng, không phải mua/bán) nên không phân loại được. | Đợt 2 (ADR-016): biến thể shadow `insider` v2 coi rỗng có xác nhận (`verified_empty`) và "có giao dịch nhưng ngoài cửa sổ" là **0 điểm**; lỗi/không rõ vẫn là thiếu. Điểm đối chứng `score_trade_shadow_insider`. | **Shadow** từ 22/12 |
| 2d | `insider` | Gen 6 | 25/100 `source_error` (dùng cache cũ) | Lượt refresh daily 17/12 gọi insider **1 lần, không retry**. Proprietary thì có retry 3 lần. | Thêm retry 3 lần có backoff, giống proprietary. | **Đã sửa** (PR này) |
| 3 | BCTC Q3/2026 (`fund_core`, `growth_core`, `cf_core`) | SSI + Gen 6 | 3 mã còn ở Q2: HT1, NT2, PC1 | Raw FHSC 20/12 của 3 mã chỉ có tới 2026-Q2. Đây là khoảng trống từ phía FHSC, không phải lỗi tính. Thêm nữa, BCTC chỉ được gọi ở **weekly**, nên báo cáo FHSC đăng trễ phải chờ tới Chủ nhật kế tiếp. | BCTC SSI gọi **1 lần/ngày** trong lượt daily 23:30, cùng weekly. Báo cáo mới vào hệ thống chậm nhất sau một ngày. | **Đã sửa** cadence; dữ liệu chờ FHSC |
| 4 | BCTC Gen 6 | Gen 6 | 100/100 dùng cache 14/12 | Weekly 20/12 và daily 18/12 fail vì vnstock tụt tier free. Bước fundamentals log `cache_reused`, nguồn run 49330869526 (14/12). | Chạy Gen 6 weekly **1 lần** tối 21/12, sau daily 23:30. Không chạy giữa phiên, vì cadence weekly ghi snapshot "daily" bằng nến chưa chốt. | Đã hẹn 23:40 ICT |
| 5 | `prop_5d` | Gen 6 | 100/100 `stale_proprietary` (cache 17/12) | Cùng nguyên nhân với mục 4. 18/100 mã lệch \|Δ\|>1 so với SSI, vốn dùng dữ liệu 18/12. | Tự hết sau lượt daily 23:30 tối nay (tier silver đã bật lại). | Chờ run tối nay |
| 6 | `ff_net` | Gen 6 | 1/100 (HDG) | Một lần gọi foreign-flow lỗi, không retry. Không có lỗi tương tự ở SSI. | Retry 1 lần khi gặp exception (không retry khi dữ liệu cũ/rỗng). | **Đã sửa** (PR này) |
| 7 | `cf_core` EVF | SSI | 1/100 | Hai hàm phân loại ngành lệch nhau. `ssi_normalization` coi "Tài chính cá nhân" là tài chính, nên CFO/LNST = None. `ssi_raw_features` không coi là tài chính, nên chấm CFO quý đơn lẻ, ra +2. Nếu thống nhất thì EVF dùng TTM: CFO 4 quý = −34 tỷ, ra **−3**. | Đợt 2 (ADR-016): hai hàm dùng chung một bộ phân loại (`ssi_normalization._financial`). Đo trên release 11:25: chỉ EVF đổi; cf_core +2 → −3; điểm v4.18 20,31 → 12,57; quyết định giữ NEUTRAL ở cả 3 profile. | **Đã sửa** (sửa lỗi nhất quán, không qua shadow; lý do ở ADR-016) |

Các ô trống **đúng thiết kế**, không phải lỗi:

- **Ngân hàng (19–20 mã):** không có `ratio_gross_margin` và `ratio_current`.
- **Ngân hàng + chứng khoán + bảo hiểm (32 mã):** không có `growth_revenue_yoy`. Pipeline cố ý bỏ input này, để khớp benchmark.
- **`vnindex_as_of` = 18/12:** chế độ `regime_method=prior_close_only` dùng giá đóng cửa phiên trước.
- **`proprietary_as_of` = 18/12:** FHSC công bố tự doanh sau phiên.

## 3. Thay đổi trong đợt này (chỉ tầng dữ liệu; công thức chấm điểm không đổi)

| File | Thay đổi | Test |
|---|---|---|
| `scripts/ssi_direct_collector.py` | Insider đọc mọi trang FHSC; envelope có `provider_pagination`; BCTC (5 endpoint) chạy ở daily + weekly, intraday không gọi | `FhscInsiderPagingTests` (4), `test_runtime_ohlcv_window_is_incremental` |
| `scripts/ssi_raw_store.py` | `_verified_empty`: rỗng có xác nhận không bị thay bằng release cũ, và chặn đường fallback | `test_confirmed_empty_insider_does_not_resurrect_older_deals` |
| `scripts/vnstock6_market_factors.py` | Gen 6 insider retry 3 lần; foreign-flow retry 1 lần khi exception | `test_daily_refresh_retries_transient_insider_error` |
| `scripts/probe_fhsc_pagination.py` + job `fhsc_pagination` trong `ssi_provider_contract_probe.yml` | Probe cấu trúc phân trang; chỉ in số dòng, số trang, khoảng ngày | — |
| `.github/workflows/source_boundary_ci.yml` | Thêm `tests.test_ssi_raw_store` vào CI | — |

**Tác động dự kiến** từ lượt daily 23:30 tối 21/12, lượt đầu tiên có code mới:

- Số giao dịch insider của khoảng 24 mã tăng lên bằng số dòng thật của FHSC. Điểm `insider` có thể đổi ở một phần trong số này, theo hướng khớp Gen 6.
- STB/VPI/VPL chuyển từ có điểm (dữ liệu 2025) sang trống.
- Mỗi daily gọi thêm khoảng 500 request BCTC và một số trang insider.

## 4. Đối chiếu SSI ↔ Gen 6 (v4.18, 21/12)

| Tín hiệu | So được | Bằng nhau | Lệch >1 | Giải thích |
|---|---|---|---|---|
| willr/bb/deep_dd/trend/dist_52w/mkt_context | 100 | 94–100 | 0–6 | Hai engine chụp ở hai thời điểm khác nhau: SSI 11:25, Gen 6 10:55 |
| of_phasefix / vol_ratio_h | 100 | 75 / 92 | 25 / 8 | Như trên (khối lượng trong phiên) |
| prop_5d | 100 | 67 | 18 | Cache tự doanh Gen 6 cũ (mục 5) |
| insider | 74 | 69 | 1 | DXG/TCH: SSI bị cắt 20 dòng (mục 2a) |
| cf_core | 100 | 92 | 7 | 7 mã tài chính. Gen 6 `legacy_finance_cache` thực chất là CFO/LNST **năm 2025**: SSI −10.426/4.107 = −2,54, khớp số Gen 6. Gen 6 lại gắn nhãn 2026-Q3. SSI dùng TTM Q4/25–Q3/26, mới hơn, nên SSI đúng theo chính sách "kỳ mới nhất thắng" |
| depth_wall | 0 | — | — | Mục 1 |

## 5. Việc chờ quyết định (cần duyệt; không tự làm)

1. **Insider "không có giao dịch" = 0 điểm thay vì thiếu.**
   - Lợi: 25 mã đạt 16/17 tín hiệu.
   - Hại: đổi trọng số; cần shadow ≥30 phiên.
2. **Cửa sổ thời gian cho insider (ví dụ 90 ngày).**
   - Hiện tại đếm mọi giao dịch FHSC còn giữ, tức khoảng 12 tháng. Ví dụ ACB còn chấm giao dịch 06/2026.
   - Lợi: tín hiệu "nóng" hơn.
   - Hại: đổi công thức; cần shadow.
3. **EVF thống nhất phân loại tài chính** (mục 7). → Đã sửa ở đợt 2 (mục 7 dưới).
4. **`depth_wall` từ trade tape.** → Đã thành shadow ở đợt 2; nối vào điểm production sau ≥30 phiên có `tape_scored`.

Mục 1–2 → đã thành shadow `insider` v2 ở đợt 2 (mục 7). Mỗi biến thể có điểm đối chứng riêng để đo IC tách bạch.

## 6. Lịch chạy liên quan

| Lượt | Thời điểm | Mục đích |
|---|---|---|
| Trade tape | 21/12 11:5x→14:50 (thủ công, run 50731090674), sau đó n8n 09:05 mỗi ngày giao dịch | Dữ liệu cỡ lệnh cùng phiên |
| SSI + Gen 6 daily (n8n) | 21/12 23:30 | Lượt đầu có insider đủ trang + BCTC daily; Gen 6 refresh slow-flow |
| Gen 6 weekly (1 lần) | 21/12 ~23:40, xếp hàng sau daily | Refresh BCTC Gen 6 cũ từ 14/12 |
| Kiểm tra | 22/12 sáng | Đo lại mục 2a–2d, 3–6 bằng data mới |

## 7. Đợt 2 — xử lý 4 việc chờ quyết định (ADR-016, 21/12 chiều)

Owner duyệt 21/12: "xử lý theo đề xuất tối ưu nhất; depth_wall phải có dữ liệu và tính toán đầy đủ".

### 7.1 Kết quả theo từng việc

| Việc | Cách xử lý | Ảnh hưởng production | Bằng chứng (release `20261221T042639Z-b2a480a1`, 100 mã) |
|---|---|---|---|
| `depth_wall` từ trade tape | Dữ liệu: tape SSI V3 → snapshot bất biến `snapshots/<HHMM>.jsonl` (sha256) lúc 09:22/10:22/11:22/13:22/14:22 → nhúng vào raw release (`market/trade-tape.jsonl`). Tính: dùng lại nguyên hàm `flow_features`, chỉ thay mẫu số. Cổng chất lượng: tape đủ 100% khối lượng tới lúc snapshot và ≥30 lệnh chủ động | **Không.** Chỉ ghi `depth_tape_*` và `score_trade_shadow_depth` | Hôm nay `tape_missing` 100/100: chưa có snapshot nào được publish. Lượt đầu có dữ liệu là intraday 22/12 09:25 |
| Insider: rỗng có xác nhận = 0 | Biến thể shadow `insider` v2 | **Không.** `score_trade_shadow_insider` | Xem dòng dưới (gộp với cửa sổ 90 ngày) |
| Insider: cửa sổ 90 ngày | Đếm giao dịch có ngày thực hiện, hoặc ngày bắt đầu đăng ký nếu chưa thực hiện, trong 90 ngày tới ngày tín hiệu | **Không** | `window_scored` 43, `no_deals_in_window` 32, `missing` 25. Signal đổi ở 54/100 mã. Quyết định đối chứng khác production: v4.17 5 mã, v4.18 3 mã (ANV, MSN, SJS), v4.19 4 mã |
| EVF phân loại tài chính | Một bộ phân loại dùng chung | **Có, 1 mã** | EVF cf_core +2 → −3 (CFO quý Q3 +1.842,7 tỷ → CFO TTM −34 tỷ, CFO/LNST −0,03). Điểm v4.17 9,24 → 0,76; v4.18 20,31 → 12,57; v4.19 không đổi 9,25. Quyết định NEUTRAL giữ nguyên ở cả 3 profile. 99 mã còn lại không đổi |

25 mã insider `missing` trùng tập mã ở mục 2c. Chúng chưa có envelope rỗng có xác nhận vì code phân trang mới chạy từ daily 23:30 tối nay. Sau lượt đó, số `verified_empty` sẽ đo lại.

### 7.2 Vì sao depth_wall "đầy đủ" phải có cổng 100%

- Mẫu số là cỡ lệnh trung bình = khối lượng chủ động ÷ số lệnh chủ động **trong cùng phiên**.
- Nếu collector vào muộn hoặc mất kết nối, phần lệnh bị hụt không thể khôi phục: SSI không phát lại tick, và REST không có số lệnh trong phiên. Khi đó số lệnh bị đếm thiếu, mẫu số sai và wall sai.
- Vì vậy mỗi mã chỉ được chấm khi `captured_volume == reference_cumulative_volume` và `pre_join = missed = inconsistent = no_cumulative = 0`. Hàm `tape_row_complete` kiểm lại từ bộ đếm, không tin cờ `complete`.
- Mã chưa đủ lệnh (<30 lệnh chủ động) ghi `tape_thin`, không chấm.

### 7.3 Trạng thái `depth_tape_status`

`tape_scored` · `tape_incomplete` · `tape_thin` · `tape_other_session` · `tape_missing` · `missing_order_book`

### 7.4 File thay đổi

| File | Thay đổi | Test |
|---|---|---|
| `scripts/ssi_trade_tape.py` | `write_snapshot` (bất biến, sha256), `select_tape` (không thấy tương lai; ưu tiên bản final), lệnh `snapshot` | `SnapshotTests` (3) |
| `scripts/ssi_trade_tape_run.sh` (mới) + `.github/workflows/ssi_trade_tape.yml` | Collector chạy nền; publish snapshot qua git worktree riêng, retry rebase; lỗi publish không dừng collector. Input mới `snapshot_slots` | Chạy thử trên remote giả lập: publish thành công dù remote có commit chen ngang; bước persist cuối rebase sạch |
| `scripts/ssi_raw_store.py`, `scripts/ssi_direct_collector.py` | Endpoint `trade_tape` (SSI); `trade_tape_envelopes` nhúng snapshot vào mọi release không phải history | `test_collector_embeds_selected_tape_per_symbol` |
| `scripts/ssi_raw_features.py` (3.3.8) | `tape_depth_features`, `insider_window_features`, `_is_financial` dùng chung | `TapeDepthTests` (3), `InsiderWindowTests` (2), `FinancialClassifierTests` |
| `scripts/ssi_independent_pipeline.py` (calc 2.4.4) | `shadow_signals`, `score_trade_shadow_{depth,insider}`, `decision_shadow_*`, `_shadow_*_delta`, `shadow_contract`; 22 trường evidence mới | `ShadowScoringTests` (3): production giữ nguyên từng trường |
| CI | `tests.test_ssi_shadow_depth_insider` vào `source_boundary_ci` và `ssi_e2e_production`; `bash -n` script tape | 123/123 test; rescore check 20261202 OK; `validate_ssi_standalone` OK |

### 7.5 Lịch đo

| Mốc | Đo gì |
|---|---|
| 21/12 ~14:52 | Run tape 50731090674 persist. Do vào muộn (11:53), mọi mã có giao dịch sẽ `tape_incomplete`. Mục đích chỉ là đo tỷ lệ hụt sau khi đã vào |
| 22/12 09:22 | Snapshot đầu tiên; intraday 09:25 là release đầu có `trade-tape.jsonl` |
| 22/12 tối | Đếm `tape_scored`/`tape_incomplete`; nếu hụt do reconnect nhiều thì xử lý độ ổn định stream trước khi tính 30 phiên |
| Sau ≥30 phiên `tape_scored` | So IC của `score_trade_shadow_depth` và `score_trade_shadow_insider` với production; mỗi chu kỳ promote đúng 1 biến thể |

## 8. Đợt 3 — đưa thẳng vào production theo ADR-017 (21/12, chiều)

Owner quyết định không chạy shadow. `insider` v2 và `depth_wall` từ trade tape thành signal production của SSI. Định nghĩa cũ (giống Gen 6) giữ làm điểm đối chứng `score_trade_legacy*` để owner so SSI với Gen 6.

### 8.1 Chất lượng trade tape 21/12 (run 50731090674, 11:53→14:50)

| Chỉ số | Giá trị |
|---|---|
| Tick | 159.141 |
| Reconnect | 0 |
| Tick hụt (gap) / lệch / trùng | 0 / 0 / 0 |
| Độ phủ khối lượng sau khi vào | 100% ở 100/100 mã |
| Mã `complete` | 0/100, chỉ vì vào muộn (`pre_join > 0`) |
| What-if nếu vào đúng giờ (dùng sổ lệnh 14:25) | 99 `tape_scored`, 1 `tape_thin`. Wall: 0 điểm ×53, +1 ×26, +2 ×9, −1 ×9, −2 ×1, −3 ×1 |

### 8.2 Tác động production (release `20261221T072708Z-4aa48cfd`, 14:25)

| Profile | Đổi quyết định | Chi tiết |
|---|---|---|
| v4.17 | 8 | DGW, MWG, SSB, VCI, VNM, VPL BUY→NEUTRAL; POW STRONG BUY→BUY; VSC NEUTRAL→BUY |
| v4.18 | 5 | ANV NEUTRAL→SELL; BWE, HCM BUY→NEUTRAL; MSN, VCI STRONG BUY→BUY |
| v4.19 | 5 | LPB BUY→NEUTRAL; REE STRONG BUY→BUY; SSB BUY→NEUTRAL; VIX NEUTRAL→SELL; VPI SELL→NEUTRAL |

Mọi thay đổi trên đến từ insider: release 14:25 chưa có tape nên depth_wall vẫn trống.

### 8.3 Cách đối chiếu Gen 6 ↔ SSI sau khi hoàn thiện

- Cùng định nghĩa: `score_trade_legacy` / `decision_legacy` của SSI so với `score_trade` / `decision` của Gen 6.
- Hiệu ứng của định nghĩa mới: `_legacy_delta` (tổng), `_legacy_insider_delta`, `_legacy_depth_delta` của SSI.
- Trạng thái dữ liệu: `indicator_evidence.insider_90d_status`, `depth_tape_status`.

### 8.4 Gen 6 weekly 21/12 (run 50758222686, dispatch sớm 15:14 ICT)

- **Kết quả:** SUCCESS, publish `a53828e`. Bước BCTC mất 104 phút (lần 14/12: 57 phút).
- **BCTC:** `fundamental_refresh.status = success`, 100/100 mã cập nhật, 97 mã có số thay đổi. Không còn dùng cache 14/12.
- **Khối ngoại:** `s_ff_net` 300/300. HDG = −2, nguồn `SSI_SESSION_STATS`, dữ liệu ngày 21/12 (trước đây trống).
- **Insider:** 74/100 mã có điểm. 25 mã `empty_response_unverified` và 1 mã `unclassified_response` vẫn trống; Gen 6 giữ định nghĩa cũ.
- **Proprietary:** 100/100 mã dừng ở 18/12 (`stale_proprietary_symbols = 100`). Không mã nào có `source_error`.

## 9. Cùng observation cho Gen 6 và SSI (ADR-018, 21/12 tối)

- **Vấn đề đo được:** dashboard Gen 6 kẹt ở batch 10:55 vì bộ chọn ưu tiên độ phủ hơn thời điểm. Ledger có 4 batch: 10:55 (`s_ff_net` 99/100), 11:35 (71), 13:35 (91), 14:36 (90). Gen 6 thu lúc xx:35, SSI lúc xx:25, nên parity luôn `INPUT_DRIFT`.
- **Cơ chế mới:**
  - SSI thu 1 lần. Gen 6 chạy run riêng trên đúng release raw đó và tính bằng code `vnstock_quant` của mình.
  - Dashboard Gen 6 lấy batch shared mới nhất.
  - Parity đặt Gen 6 cạnh bản legacy của SSI: signal, điểm trade/hold, quyết định, confidence, n_aligned.
- **Đọc kết quả so sánh:**
  - `comparison/gen6-ssi-shared-<cadence>.json`: kết quả mỗi run Gen 6, có `signal_mismatch_by_name`.
  - `/api/dashboard-parity`: trường `ssi_comparison_basis = ssi_legacy_definitions`, `signal_mismatch_by_name`.
- **Đích bỏ Gen 6:** ≥10 phiên liên tiếp cùng release (có intraday, daily và ≥1 weekly), 0 lệch trên cả ba profile. Mọi lệch còn lại phải được giải thích bằng ADR.

- **Lỗi phát hiện qua dry-run (21/12 tối) và đã sửa:**
  - Dry-run Gen 6 trên raw `20261221T072708Z-4aa48cfd` bị chặn ở `validate_vnstock6_candidate`: `fundamental_scored=0`, `growth_scored=0`, 200 dòng không an toàn.
  - **Nguyên nhân:** endpoint BCTC của FHSC trả dạng "wide": mỗi quý 1 dòng, cột tên tiếng Việt (`doanhthuthuanvebanhangvacungcapdichvu`…). Bộ đọc raw của Gen 6 chỉ hiểu dạng "long" (`period/id/value`), nên không thấy kỳ nào và không ra tỷ số nào.
  - **Cách sửa:** thêm bước tách wide → long (`expand_fhsc_wide_statement`) vào `shared_normalization.py`. Đây chỉ là chuẩn hoá input: đổi tên cột sang mã dòng, không đổi giá trị. Gen 6 vẫn tự tính factor, signal và điểm. `POLICY_VERSION` giữ nguyên để không làm mất hiệu lực cache BCTC native, vì thay đổi chỉ bổ sung.
  - **Kiểm chứng local trên release 14:25:** 100/100 mã có fundamental, growth, cash_flow và kỳ `2026-Q3`. Dòng long tạo ra khớp 0 lệch với `normalize_fhsc_statement` của SSI trên 100 mã × 3 báo cáo. Có test bảo vệ hai bảng ánh xạ phải luôn giống nhau.
- **Hai lỗi khác phát hiện qua dry-run, đã sửa:**
  - Bước đo parity gọi script theo đường dẫn file nên lỗi import (`No module named 'scripts'`). Giờ chạy dạng module và in tóm tắt (chỉ số đếm, không có dữ liệu nhà cung cấp) ra log.
  - Trùng `pred_id`: batch native lúc 15:00 và batch shared daily lúc 15:00 cùng ngày cho ra cùng `pred_id`, nên ledger sẽ ghi đè dòng này bằng dòng kia. Dòng shared giờ có `pred_id` chứa raw release id. Các dòng cũ trong ledger không đổi.
- **Bằng chứng dry-run (không ghi gì vào main):**

  | Run | Cadence / raw | Kết quả |
  |---|---|---|
  | 50780314189 | intraday / `20261221T072708Z-4aa48cfd` (14:25) | Thành công. Fundamental 300/300, growth 300/300. Parity so trên 100/100 mã × 3 profile, cơ sở `ssi_legacy_definitions` |
  | 50782331366 | daily / `20261218T163206Z-c0cf85fb` (15:00) | Thành công. 300 dự báo mới, serving 100 mã |

  Ghi chú: dry-run daily trên release **intraday** sẽ fail (run 50780991132). Release intraday chỉ có nến ngày đến 18/12, còn phần 21/12 nằm trong `ohlcv_intraday`. Luồng thật không gặp lỗi này, vì bộ điều phối luôn ghép SSI daily với Gen 6 daily, và release daily của SSI có nến của chính phiên (17/12 và 18/12 đều 100/100 mã).
- **Kết quả parity đầu tiên cùng observation (14:25, 21/12):**
  - 14/17 signal khớp tuyệt đối trên cả 100 mã: mọi signal kỹ thuật, khối ngoại, tự doanh, order flow, insider, depth_wall và bối cảnh thị trường.
  - Toàn bộ lệch nằm ở 3 signal BCTC, cả ba profile giống nhau:

    | Signal | Số mã lệch |
    |---|---|
    | `fund_core` | 100 |
    | `growth_core` | 40 |
    | `cf_core` | 13 |

  - Số lệch còn lại: decision 8–9 mã mỗi profile, score 197–198 giá trị, display 627–650 trường.
  - **Việc tiếp theo** để tiến tới bỏ Gen 6: đối chiếu công thức BCTC (tỷ số, ngành tài chính, kỳ TTM) giữa hai bản. Ví dụ ACB: `cf_core` Gen 6 = 3, SSI = 0, vì SSI loại dòng tiền với ngân hàng.
- **Nguyên nhân gốc của lệch BCTC và cách sửa (ADR-018 phụ lục A):**
  - **SSI đã khớp `vnstock_quant` trên 100 mã:** 8 tỷ số và chỉ số tăng trưởng 100/100, dòng tiền 99/100 (EVF lệch do phân ngành).
  - **Lệch đến từ adapter raw của Gen 6.** Adapter dùng bộ chuẩn hoá cũ thay vì `vnstock_quant`. Gói `vnstock_quant` bản Cộng đồng chỉ cho 30 phép tính/ngày, nên không thể tính lại mỗi chu kỳ.
  - **Sửa:** chu kỳ raw dùng lại kết quả `vnstock_quant` của chính Gen 6 khi kỳ BCTC trùng; khác kỳ thì để null. Mô phỏng: `fund_core` 100/100, `growth_core` 100/100, `cf_core` 99/100.
  - **Sửa kèm:** lệnh raw không còn ghi đè cache native; refresh BCTC native hằng tuần chạy cả trong chu kỳ shared-raw; Gen 6 xếp "Tài chính cá nhân" vào nhóm tài chính.

## 10. Đợt 4 — việc owner giao tối 21/12 (ADR-019)

| # | Yêu cầu owner | Bằng chứng kiểm trên data thật | Xử lý |
|---|---|---|---|
| A | "vnstock bản silver, có thể gọi `vnstock_quant` mỗi lần" | Probe run 50802783891 chạy bước quant **không có `VNSTOCK_API_KEY`**, nên rơi về bản Cộng đồng (30/ngày). Bước verify cùng job báo `tier: silver`, hết hạn 21/03/2027. Refresh native đã đăng nhập (run 50758222686) tính 100/100 mã, 0 lỗi. | Đính chính kết luận "quota 30/ngày" của ADR-018 phụ lục A. Gen 6 vẫn **không** tính `fa.ratios` trên frame raw (ROE/ROA trống 30/30 vì raw thiếu dòng), mà gọi `vnstock_quant` trên BCTC FHSC native mỗi ngày (mục B). |
| B | "BCTC update mỗi ngày sau 15h" | SSI: run daily 23:30 đã thu BCTC quý + năm cho 100 mã (`_specs`, cadence daily/weekly). Gen 6: refresh native chỉ chạy weekly. | Gen 6 chạy `fundamentals --check-updates` ở run daily 23:30: dò chữ ký báo cáo, chỉ tính lại mã có báo cáo mới. Weekly vẫn tính lại toàn bộ. Lượt daily đầu sẽ tính lại 100 mã, vì cache chưa có chữ ký probe. |
| C | "chuẩn hoá đơn vị của SSI giống Gen 6" | Serving 21/12 v4.18, 100 mã: **71/71** cặp trường số cùng tên có cùng đơn vị (trung vị tỷ lệ ≈ 1). Giá/entry/stop/TP/ATR/EMA/BB tính bằng nghìn đồng (ACB 19,25 ở cả hai). Dòng tiền khối ngoại/tự doanh/CFO tính bằng VND. Thanh khoản tính bằng tỷ. VNINDEX tính bằng điểm. Chart SSI cũng bằng nghìn đồng. 6 cặp còn lại là hai khái niệm khác nhau trùng tên (điểm factor SSI so với hệ số gate Gen 6). | **Không có lệch đơn vị.** Raw SSI giữ VND đúng như nhà cung cấp trả (bất biến), và cả hai bên chia 1.000 khi tính. Chênh lệch giá trị còn lại do khác **thời điểm** (SSI 14:25 so với Gen 6 native 15:00), ví dụ khối lượng phiên ACB 4,98 tr so với 6,10 tr. OBV khác vì mốc cộng dồn, không phải đơn vị. |
| D1 | Insider thiếu 25 mã: SSI hay FHSC hay Gen 6 có data? | 22/22 release raw từ trước tới nay: FHSC trả `status=empty`, 0 dòng, không lỗi cho cả 25 mã (BCM, BID, BMP, BSI, BSR, CII, CTG, CTR, CTS, DPM, EIB, FTS, GEX, GVR, HSG, HT1, NT2, SAB, TPB, VCG, VCK, VGC, VND, VPX, VRE). Gen 6 lấy insider cũng từ FHSC: `empty_response_unverified`. SSI REST không có endpoint insider. | **Nguyên nhân:** nguồn FHSC không trả công bố nội bộ cho 25 mã này. Lý do "không có giao dịch thật" hay "FHSC không phủ mã" là **giả thuyết chưa kiểm chứng**, vì chưa có nguồn thứ ba. Release có insider gần nhất (weekly 20/12 00:16 UTC) thu **trước** khi phân trang/`verified_empty` (PR #145) merge lúc 05:43 UTC 21/12. Lượt daily 23:30 tối nay là lượt đầu: nếu FHSC báo `total_pages = 0` thì insider = 0 (trung tính) thay vì thiếu. |
| D2 | Tự doanh trễ 1 phiên | `proprietary_as_of` = 18/12 cho 100 mã trong release 21/12 | **Chấp nhận** (owner). FHSC công bố tự doanh sau phiên; run daily 23:30 lấy phiên hôm đó. |
| D3 | VNINDEX theo concept cũ | Mọi release intraday thiếu bar VNINDEX của phiên đang mở (ADR-019) | Regime live `t` so với `y` theo `classify_regime_op2`, cả hai bên tự tính, có bằng chứng ghi kèm từng dòng. Release 18/12 daily: 1643,33 (−0,32%), hôm trước −0,54% → DOWNTREND (`both_sessions_down`). |
| D4 | KOS, PNJ giá sàn, thiếu 1 chiều | Release 14:27: KOS 2,67 / PNJ 13,30 (−6,97% so với tham chiếu, sàn HOSE −7%). Sổ lệnh `bids: []`, PNJ dư bán 5,57 tr cp tại giá sàn. | **Đúng như dự kiến, không lỗi.** Khi có cỡ lệnh trung bình, cả SSI và Gen 6 chấm `depth_wall = −3` (tường bán) cho sổ một chiều (có test). Hôm nay null là do thiếu cỡ lệnh/tape (`missing_trade_size`, `tape_missing`), không phải do giá sàn. |

- **File thay đổi:**
  - `scripts/ssi_raw_store.py`, `scripts/ssi_direct_collector.py`: endpoint `index_ohlcv_intraday`.
  - `scripts/ssi_raw_features.py`, `scripts/ssi_independent_pipeline.py`: regime live, bằng chứng, calc 2.6.0.
  - `scripts/vnstock6_v4_scoring.py`, `scripts/vnstock6_native_pipeline.py`: bản sao regime live của Gen 6.
  - `.github/workflows/gen6_e2e_production.yml`: BCTC daily.
  - `tests/test_live_index_regime.py`: so hai bản với hàm cũ trên 405 tổ hợp, cùng các ca 5 phút, bar ngày, đơn vị, fallback, sổ lệnh giá sàn, spec collector.
- **Kiểm chứng trước merge (không ghi main):**
  - Probe chỉ đọc (run 50815908524): SSI trả VNINDEX 5 phút ngày 21/12, 48 bar từ 09:15 tới 14:45, đơn vị điểm.
  - Gen 6 daily dry-run trên `20261218T163206Z-c0cf85fb` (run 50815922548) thành công: BCTC 100 mã cùng kỳ, candidate `PASS_DEGRADED` vì tự doanh T-1 và thiếu depth như trước. Parity so 0 mã vì serving SSI trên main đã sang release 21/12.
  - Regime Gen 6 tính trên cache VNINDEX của chính Gen 6 khớp SSI tuyệt đối ở 16/12, 17/12 và 18/12 (t, y, c20 và nhãn DOWNTREND).
- **Cần đo sau merge:**
  1. Lượt intraday đầu (09:25 22/12): `vnindex_live_source = intraday_5m` cho mọi dòng.
  2. Lượt daily 23:30: insider 25 mã đã thành `verified_empty` chưa; Gen 6 check-updates có `updated + unchanged = 100` không.
  3. Parity: `mkt_context` khớp 100/100 giữa SSI legacy và Gen 6 trên cùng release.

### 10.1 Lượt chạy live đầu tiên sau ADR-019 (21/12, release `20261221T144319Z-6ce946b9`)

- **Regime:** SSI calc 2.6.0 và Gen 6 cùng `live_index_op2` 100/100, DOWNTREND, khớp 100/100. VNINDEX 1618,66 (bar ngày 21/12), hôm qua 1643,33, t −1,50%, y −0,32%, c20 −4,15%. Raw `vnindex-ohlcv-intraday` có 48 bar.
- **Parity (run 50827655469, cùng release):** so 100 mã × 3 profile. Quyết định lệch 0. Tín hiệu lệch chỉ EVF `cf_core`. Hiển thị lệch 103 mỗi profile, phân rã:

| Trường | Số dòng lệch | Nguyên nhân (đã kiểm trên raw) | Xử lý |
|---|---|---|---|
| `adtv_bil` | 100 | Gen 6: GTGD khớp lệnh chính thức `total_match_value` (ACB 118,637605 tỷ). SSI: tổng close × volume 46 nến 5 phút (118,542615 tỷ). | SSI dùng số chính thức như Gen 6 (ADR-019 phụ lục A). Đo lại: 100/100. |
| `ff_intra_ratio` | 1 (VJC) | Ròng NN −524,8 tỷ gồm thoả thuận 533 tỷ; GTGD khớp 165,9 tỷ. Gen 6 bỏ khi \|tỷ lệ\| > 1, SSI ghi −3,16. | SSI theo định nghĩa Gen 6. Đo lại: 100/100. |
| `cash_flow_operating`, `cash_flow_quality` (EVF) | 2 | Cache BCTC Gen 6 lúc 08:46 UTC, trước khi Gen 6 xếp "Tài chính cá nhân" vào tài chính. Gen 6: CFO quý 1.842,7 tỷ. SSI: CFO TTM −34 tỷ. | Không sửa code: `--check-updates` daily 23:30 bắt buộc tính lại EVF. Đo ở lượt đó. |

- **Lỗi đơn vị phát hiện thêm (Gen 6 raw):** VNINDEX ghi theo nghìn điểm (1,64333) và cache `output/market/vnindex.json` bị ghi đè 755/755 dòng. Regime không sai (chỉ dùng tỷ lệ). Đã sửa adapter (index giữ điểm) và luật tự sửa cache. Có test cho cả hai.
- **Cần đo sau merge:** lượt raw kế tiếp phải ghi `vnindex_close` ≈ 1.6xx và cache 0 dòng < 5. Parity hiển thị kỳ vọng ≤ 2 dòng/profile (EVF) trước 23:30, 0 sau 23:30.

#### 10.1.1 Đo lại ở lượt daily 23:30 (release `20261221T163159Z-29439aa2`)

Unified run 50846591913: SSI 50846645387 thành công, Gen 6 50853627172 thành công (17:05→19:05Z). SSI tính lại theo ADR-020 trên cùng release: run 50867985519.

| Hạng mục | Kết quả đo | Đánh giá |
|---|---|---|
| Regime | Gen 6 `live_index_op2` 100/100, DOWNTREND 100/100, `vnindex_close` 1643,33 (điểm, đóng cửa hôm trước). SSI: 1618,66 / 1643,33, both_sessions_down. | Đạt |
| Cache VNINDEX | `output/market/vnindex.json` 755 dòng, 0 dòng < 5, dòng 21/12 close 1618,66 | Đạt — lỗi nghìn điểm đã hết |
| EVF | Gen 6 `cash_flow_source` FHSC_QUARTERLY_TTM, CFO −34,044 tỷ, kỳ 2026-Q3, `s_cf_core` −3 = SSI | Đạt — lệch EVF đã hết |
| BCTC Gen 6 | 100 updated / 0 failed; 100/100 `same_period` với raw SSI | Đạt, nhưng chậm (xem dưới) |
| Parity tín hiệu / điểm / quyết định | 0 / 0 / 0 trên cả 3 profile (validator cục bộ, không giới hạn 100) | Đạt |
| Parity hiển thị | 100 dòng/profile, **cả 300 dòng chỉ là một trường** `order_book_observed_source`: Gen 6 `FHSC_RAW_SESSION_CACHE`, SSI `FHSC` | Chưa đạt — nhãn nguồn, không phải giá trị |
| `/api/dashboard-parity` (deploy `1c02d94`) | `input_comparable` true cả 3 profile, cùng release, cùng observation 15:00; chỉ fail `display` | Khớp validator |
| Raw SSI daily | Insider có `provider_pagination` 100/100 (DXG 40 dòng/2 trang, MBB 141/8, BID verified_empty); 5 file BCTC 100/100; trade tape 100 envelope `session_final` 14:50 | Đạt |
| BCTC quý 3/2026 | 97/100 có Q3; **HT1, NT2, PC1 vẫn Q2** ở raw SSI | Nguồn chưa trả — không phải lỗi pipeline |
| SSI insider | window_scored 43 · no_deals_in_window 29 · verified_empty 28 · thiếu 0 | Đạt (trước: thiếu 25) |
| SSI độ phủ | 17/17: 85 mã · 16/17: 14 (thiếu depth_wall) · 15/17: KDC (thiếu thêm bb_mr) | Theo ADR-020 |

**Hai phát hiện cần quyết định (chưa sửa code):**

1. **Nhãn nguồn sổ lệnh lệch.** Release daily không có file `order-book`; cả hai lane đều lấy sổ lệnh từ release trước (sau ATC). Gen 6 ghi đúng là `FHSC_RAW_SESSION_CACHE`; SSI ghi `FHSC` (`scripts/ssi_raw_features.py`, dòng ghi `order_book_observed_source`) nên che mất việc dùng lại. Hướng sửa đúng là SSI ghi nhãn cache khi envelope có `resolved_from_release_id` — gộp với ADR riêng về sổ lệnh sau ATC.
2. **Gen 6 daily làm mới BCTC mất ~1 giờ 55 phút.** Cache sau weekly full (a53828e28) có 0/100 `latest_statement_signature`, vì chế độ full không ghi chữ ký probe. Lượt `--check-updates` đầu tiên sau weekly vì thế coi cả 100 mã là đã đổi. Sau lượt này cache có 100/100 chữ ký, nên daily 22/12 kỳ vọng nhanh; nhưng mỗi Chủ nhật weekly sẽ xoá lại. Hướng sửa: chế độ full cũng ghi chữ ký probe.

**Đã sửa cả hai (owner duyệt 22/12):**

- **Nhãn sổ lệnh:** SSI ghi `FHSC_RAW_SESSION_CACHE` khi sổ lệnh lấy từ release trước cùng phiên (`order_book_source_label`, feature 3.5.1). Dashboard hiện "Bid/Ask cache cùng phiên" cho cả nhãn này lẫn `FHSC_SESSION_CACHE` cũ của Gen 6. Đo lại trên release daily `20261221T163159Z-29439aa2`: parity **PASS, 0 lệch** cả 3 profile (hiển thị 300 → 0); tín hiệu, điểm, quyết định đổi 0 mã.
- **Chữ ký BCTC:** mọi lượt làm mới có tải đủ BCTC (weekly, stale-only) đều probe 3 báo cáo trước khi tải, rồi lưu chữ ký. Probe lỗi thì vẫn tải BCTC, chỉ thiếu chữ ký mã đó. Lượt retry mã lỗi giữ nguyên, không probe. Thêm 300 request nhỏ (limit=1) mỗi Chủ nhật — bằng số request daily vốn đã chạy. `fundamental-status.json` của bước raw nay giữ `native_refresh` (cách phát hiện, số mã cập nhật/không đổi, số chữ ký) của cùng run, để kiểm được lượt daily.

### 10.2 Tường thanh khoản bị loại 100/100 mã ngày 21/12 (ADR-020)

- **Hiện tượng:** dashboard ghi "thiếu cỡ lệnh trung bình; đã loại khỏi điểm" cho mọi mã (ví dụ SJS: B 1.800 @31,80 / A 1.000 @32,75).
- **Nguyên nhân (đã kiểm trên raw):**
  1. Băng giao dịch bắt đầu ghi lúc 13:00 vì tính năng ra đời giữa phiên: bộ thu merge 11:48, chạy tay 11:52, đưa vào release lúc 14:37, production lúc 15:55. Kết quả là 100/100 mã thiếu phiên sáng (38,3% khối lượng), nên không mã nào "đủ phiên".
  2. Mẫu số theo định nghĩa cũ không có số liệu cùng ngày: số lệnh trong SSI session stats của ngày T bằng 0; FHSC active-session trễ tới 18/12.
  3. Dashboard đọc trạng thái của định nghĩa cũ, nên ghi sai lý do.
  - Run intraday không lỗi phần SSI (7/7). Hai lượt tổng lỗi lúc 09:25 và 10:25 là do job Gen 6, mà Gen 6 không dùng băng giao dịch.
- **n8n:** đã kiểm, trigger "Trade tape ICT weekdays" lúc 09:05 thứ 2–6 đang active, giờ ICT, dispatch `ssi_trade_tape.yml` dừng 14:50, 345 phút, persist. Hôm nay runner khởi động 9 giây sau dispatch. Không cần sửa.
- **Xử lý (ADR-020):** dùng băng giao dịch thiếu một phần khi phần thiếu được đếm chính xác và phần ghi được phủ ≥ 50% khối lượng phiên. Cỡ lệnh trung bình chỉ lấy từ phần ghi được. Dashboard nêu đúng lý do khi bị loại. Mô phỏng trên release 21/12: 85/100 mã được chấm; quyết định đổi 2 mã (v4.18) và 3 mã (v4.17).
- **Đo sau merge:** lượt 22/12 phải có tick đầu ≤ 09:15 và phần lớn mã là `tape_scored` (đủ phiên). Nếu nhiều mã là `tape_partial_scored`, đọc `depth_tape_missed_volume` để tìm các lần đứt kết nối.

#### 10.2.1 Đo phiên đầu có tape chạy trọn phiên (22/12, lượt 09:25)

**Tape** (n8n dispatch 09:05:01, runner chạy từ 09:05:11, run 50950552725; snapshot `0922`, chụp 09:21:25):

| Chỉ số | Kết quả |
|---|---|
| Mã đủ phiên (`symbols_complete`) | **98/100**. SIP và SJS chưa có lệnh khớp nào tới lúc chụp |
| Lệnh khớp đầu tiên | 96 mã lúc 09:15 (ATO), 1 mã 09:18, 1 mã 09:20 |
| `pre_join_volume` > 0 / `missed_volume` > 0 / `gap_events` | 0 / 0 / 0. Không có lần đứt kết nối nào |
| Trùng / sai thứ tự / không khớp | 0 / 0 / 0. Có 5 mã có lệnh không phân loại được mua/bán |
| Số lệnh chủ động mỗi mã | trung vị 63; 28 mã < 30 (gồm SIP, SJS) vì mới có khoảng 6 phút khớp lệnh |

**Release 09:25** (`20261222T022709Z-b4043240`, job SSI 09:25:27–09:40:20, Gen 6 09:40:57–09:44:11):
- `market/trade-tape.jsonl`: 100/100 envelope, nhãn `0922`. `market/vnindex-ohlcv-intraday.jsonl`: success.
- Serving SSI: 99 mã. SJS chưa có nến phiên nên không vào bản tính, cả Gen 6 cũng vậy.
- Phiên bản: features `ssi-raw-features-3.5.1`, calc 2.7.0, `ssi-signal-defs-3`.

| Trạng thái tape (SSI, cả 3 profile) | Số mã |
|---|---|
| `tape_scored` (đủ phiên) | **72** |
| `tape_partial_scored` | 0 |
| `tape_thin` (< 30 lệnh chủ động; ít nhất 1, nhiều nhất 28) | 26 |
| `tape_incomplete` (SIP: 0 tick tới 09:21; nến 09:20 khớp 100 cp) | 1 |
| `signals.depth_wall` có giá trị / đủ 17/17 tín hiệu | 72 / 72 |

**Regime:** `live_index_op2`, nguồn `intraday_5m`. Gen 6 và SSI giống nhau trên 99/99 mã ở mọi trường (`market_regime` SIDEWAYS, `vnindex_close` 1.618,66 điểm, `vnindex_live_close` 1.622,08, thay đổi trong ngày +0,21%, EMA20/50/200).

**Parity cùng release** (Gen 6 trên main vẫn dùng định nghĩa cũ, nên so với view legacy của SSI):

| Cách đo | v4.17 | v4.18 | v4.19 |
|---|---|---|---|
| Pipeline: lệch tín hiệu / điểm / khuyến nghị / hiển thị | 0/0/0/0 | 0/0/0/0 | 0/0/0/0 |
| `/api/dashboard-parity` production (`input_comparable` true, quan sát 09:35 cả hai) | PASS, 0 | PASS, 0 | PASS, 0 |

- 300 lệch nhãn sổ lệnh của ngày 21/12 đã hết, vì SSI 3.5.1 (PR #154) ghi nhãn cache đúng như Gen 6.
- Vercel production `dpl_CggTtZpzwM2mLnCvLJxHmAQtDJeQ` READY tại commit `769ea1fbc`.

**Bản chạy thật vẫn còn lệch theo định nghĩa:** insider 79 mã, depth_wall 72 mã, khuyến nghị khác 12 / 5 / 8 mã. ADR-022 (PR #156) xoá phần lệch này.

**Nhãn dashboard "Tường thanh khoản"** (chạy code `interpret.ts` với dữ liệu SSI):
- 72 mã được chấm ghi "Cỡ lệnh TB … cp (băng giao dịch đủ phiên)".
- 26 mã `tape_thin` ghi "băng giao dịch có N lệnh khớp chủ động, cần ≥ 30".
- SIP từng ghi "chỉ ghi — khối lượng phiên". Đã sửa thành "chưa ghi lệnh khớp nào của mã tới lúc chụp 09:21" (PR #156).
- Không còn câu "thiếu cỡ lệnh trung bình" chung chung.

## 11. Đợt 5 — Gen 6 cùng định nghĩa với SSI, và cổng bỏ Gen 6 (ADR-022, 22/12)

Owner chọn "a và b" sau báo cáo độ đầy đủ và mức đồng bộ ngày 22/12.

### 11.1 Trước khi sửa (release daily `20261221T163159Z-29439aa2`)

| Cách so | Tín hiệu | Khuyến nghị | Điểm |
|---|---|---|---|
| Cùng định nghĩa (Gen 6 so với legacy của SSI) | 17/17 khớp 100% | 100/100 | khớp 100% |
| Bản chạy thật | 15/17 (insider 20/100, depth_wall 15/100) | 93 / 94 / 97 (v4.17 / v4.18 / v4.19) | lệch trung vị 1,06, tối đa 8,19 |

- Đủ 17/17 tín hiệu: SSI 85 mã, Gen 6 0 mã (Gen 6 thiếu insider ở 29 mã, depth_wall ở 100 mã).

### 11.2 Đã làm

- **B: Gen 6 tự tính.**
  - `scripts/vnstock6_signal_definitions.py` là code riêng, không import SSI.
  - Insider: cửa sổ 90 ngày; xác nhận rỗng hoặc không có giao dịch trong cửa sổ = 0.
  - depth_wall: lấy từ tape theo ADR-020.
  - Gen 6 giữ định nghĩa cũ làm view legacy, đủ bộ trường như SSI.
- **Parity:** khi hai engine khai báo cùng `signal_definitions`, so bản chạy thật với bản chạy thật và so legacy với legacy, kèm bằng chứng `insider_90d_*` và `depth_tape_*`. Áp dụng cho cả validator Python lẫn `/api/dashboard-parity`.
- **A: Cổng bỏ Gen 6.**
  - Mỗi lần đo ghi một dòng append-only vào `output/history/vnstock6/parity/gen6-ssi-parity.jsonl`.
  - `comparison/gen6-retirement-gate.json` đếm số phiên liên tiếp 0 lệch; cần 10.
  - Cổng chỉ báo cáo, không tự chuyển dashboard hay tắt Gen 6.

### 11.3 Kiểm chứng cục bộ trên dữ liệu thật

| Kiểm | Kết quả |
|---|---|
| Gen 6 tính lại 300 dòng daily 21/12 so với SSI production | 17/17 tín hiệu, điểm trade và hold, khuyến nghị, độ tin cậy, số nhóm cùng chiều: **100%** |
| 16 trường bằng chứng `insider_90d_*` / `depth_tape_*` | **100%** |
| View legacy tính lại so với số Gen 6 đã công bố | **100%** (không đổi gì ở phần cũ) |
| Release intraday `20261221T144319Z-6ce946b9` (tín hiệu và bằng chứng) | 3.000/3.000 khớp |
| Parity đầu-cuối (dashboard Gen 6 dựng lại, SSI 3.5.1) | lệch tín hiệu / điểm / khuyến nghị = 0 trên 2 cách so × 3 profile. Còn 6 lệch hiển thị: giá vào/cắt lỗ/chốt lời của VSC và SAB, hai mã mới thành BUY. Đây là giới hạn của cách dựng lại; pipeline thật tự tính các mức giá này |
| Gen 6 sau sửa | đủ 17/17: **85 mã** (trước 0). Insider: window_scored 43, no_deals 29, verified_empty 28. Tape: partial_scored 85, incomplete 15 |
| Khuyến nghị Gen 6 đổi | v4.17: 7 mã (DSE, SBT, VSC, KDH, VCI, MWG, VGC) · v4.18: 6 (SBT, SAB, BWE, VSC, PLX, VCI) · v4.19: 3 (VIX, LPB, REE). Đúng các mã đang lệch với SSI |
| Unit test | 14 test định nghĩa (có so chéo với hàm SSI trên cùng đầu vào), 8 test cổng, 5 test parity mới, 2 test pipeline, 1 test adapter |
| Chạy thử trên GitHub lần 1 (#50944764867) | dừng ở cổng chất lượng dashboard: 510 lỗi (85 mã × 3 profile × 2) do cổng chưa nhận bằng chứng tape. Đã sửa; trên 300 dòng 21/12 còn 0 lỗi |
| Chạy thử trên GitHub lần 2 (#50945960649), `vnstock_quant` thật | tín hiệu / điểm / khuyến nghị lệch **0** trên 2 cách so × 3 profile; drift PASS. Lệch hiển thị 100 mỗi profile = nhãn nguồn sổ lệnh (SSI đang công bố bản trước PR #154). 6 lệch VSC/SAB của bản dựng lại cục bộ không xuất hiện |

### 11.4 Sổ đếm hiện tại

- Đã ghi ngược 2 lần đo ngày 21/12 (intraday 14:45, daily). Cả hai đều lệch (intraday: 3 tín hiệu, 4 điểm, 309 hiển thị; daily: 300 hiển thị do nhãn sổ lệnh, đã sửa ở PR #154) và đều so theo cách cũ.
- **Chuỗi: 0/10.** Phiên đầu tiên có thể được tính là phiên đầu tiên sau khi bản này lên production và lượt daily được đo.

### 11.5 Lượt production đầu tiên theo ADR-022 (22/12 10:25, release `20261222T032657Z-c2cd6a8a`)

Merge PR #156 lúc 09:57 ICT; Vercel `dpl_3Rwptvr7meFhonQuKswpSHnLPpnv` READY. Dispatcher 50962872872: SSI 10:25:09–10:39:53, Gen 6 10:40:00–10:43:35 (run 50965115870), tape snapshot `1022`.

| Chỉ số (mỗi profile v4.17 / v4.18 / v4.19) | Kết quả |
|---|---|
| Gen 6 `signal_definition_version` | `gen6-signal-defs-2` trên 99/99 mã |
| Đủ 17/17 tín hiệu, Gen 6 / SSI | **96 / 96** (lượt 09:25: 0 / 72) |
| Tape | `tape_scored` 96, `tape_thin` 3 |
| Insider 90 ngày | có giao dịch trong cửa sổ 41, không có trong cửa sổ 30, nguồn xác nhận rỗng 28 |
| Parity pipeline: bản chạy thật / legacy | tín hiệu, điểm, khuyến nghị lệch 0 / 0; hiển thị 0; PASS |
| `/api/dashboard-parity` production (`dpl_EtuvViZkwNNMTraKVgouDvH8gq3x`) | PASS, so theo `production`, `input_comparable` true, BUY Gen 6 = SSI: 27 / 63 / 40 |
| Sổ đếm | dòng đo đầu tiên theo bản chạy thật. Phiên 22/12: `no_daily` (chờ lượt 23:30), 0 lệch; chuỗi 0/10 |
| Nhãn dashboard Gen 6 | 96 mã ghi "Cỡ lệnh TB … cp"; 3 mã bị loại ghi lý do tape; insider ghi theo cửa sổ 90 ngày |

- Lúc 10:44 ICT, API trả `INPUT_DRIFT` trong khoảng 2 phút: bản deploy có SSI 10:30 đã READY, còn bản có Gen 6 10:30 đang build. Khi deploy Gen 6 READY, API PASS. Đây là khoảng trễ giữa hai lần deploy, không phải lệch tính toán.

### 11.6 IC forward tách theo nhóm định nghĩa (E9.9)

Định nghĩa insider, tường thanh khoản và regime đã đổi (ADR-017/019/022) mà không đổi `SCORING_VERSION`. Vì vậy nếu gộp IC theo version thì sẽ trộn hai cách tính.

- **Cách tính:** `scripts/ic_cohorts.py` dùng đúng methodology chính thức (`_spearman`, `daily_last` của `eval_forward_ic`):
  - mỗi mã mỗi ngày chỉ lấy lượt cuối, rồi mới tách nhóm, nên không mã-ngày nào bị đếm hai lần;
  - tính Spearman trong từng ngày (≥ 5 mã), rồi lấy trung bình;
  - nhóm cần ≥ 3 ngày đã có kết quả mới hiện số.

  Test khẳng định nhóm "tất cả" ra đúng số của `export_ic_to_supabase.compute_ic_rows`.
- **Nhóm và chỉ báo:**
  - định nghĩa tín hiệu: điểm trade, insider, tường thanh khoản;
  - cách tính regime: điểm trade;
  - chất lượng băng giao dịch: tường thanh khoản.
- **Số liệu hiện có** (SSI v4.18, ledger tới 22/12):

  | Nhóm | Phiên | IC điểm trade D+3 / D+5 / D+10 |
  |---|---|---|
  | Tất cả | 13/11–22/12, 26 phiên | 0,036 / 0,059 / 0,131 (22 / 20 / 15 ngày) |
  | Định nghĩa cũ (chưa khai báo) | 13/11–18/12, 24 phiên | giống dòng trên (toàn bộ ngày đã có kết quả đều thuộc nhóm này) |
  | `ssi-signal-defs-3` | 21–22/12, 2 phiên | chưa đủ 0/3 ngày |

  - Với định nghĩa cũ, IC của insider là −0,040 / −0,040 / −0,047 và của tường thanh khoản là −0,002 / −0,002 / −0,059.
  - Nhóm định nghĩa mới có số D+3 sớm nhất khi ba phiên 21, 22, 23/12 đều đủ 3 phiên sau đó, tức khoảng 29/12.
- **Hiển thị:** trang `/ssi/ic` có thêm bảng "IC theo nhóm định nghĩa". Thẻ Pearson gộp cũ giữ nguyên. Kiểm hiển thị ở 1280px và 390px: bảng cuộn ngang trong khung. Ở 390px trang từng bị tràn ngang, do ô chọn version có sẵn ở đầu trang chứ không do bảng mới. Lỗi này đã sửa ở PR #161: trước khi sửa, 6 trang dùng ô chọn rộng 505–593px; sau khi sửa còn 390px, còn desktop giữ nguyên.

### 11.7 Nâng vnstock cho Gen 6 (ADR-024, 22/12 trưa)

- Bản cũ 6.0.0 / 0.1.1 / 1.0.0 và bản mới 6.0.4 / 0.1.5 / 1.3.0 được đo trên cùng dữ liệu. Hai bản chạy cùng `pandas` 3.1.2 và `numpy` 2.4.6.
- **Chỉ báo kỹ thuật:** 128 mã × 8 chỉ báo lệch 0. Không mã nào phải dùng phép tính dự phòng.
- **Tỷ số BCTC trên dữ liệu đã lưu** (release `20261222T042653Z-d278f2c9`): 97 mã × 6 tỷ số lệch 0. Chữ ký BCTC đổi 0/97.
- **BCTC tải trực tiếp từ FHSC:** 14 mã × 12 trường lệch 0 sau một lần thử lại.
  - Lỗi `VNSTOCK_SOURCE_NETWORK` ở lần thử đầu xảy ra ở cả hai bản.
  - Chữ ký ACB đổi vì bản 6.0.0 dùng taxonomy rút gọn khi không tới được vnstocks.com. Bản 6.0.4 không gặp lỗi này.
- **Gen 6 chạy thử, không publish,** bằng bản mới trên release 11:25: parity với SSI lệch 0 trên 99 mã × 3 profile, cả hai cách so. Unit test: 61/61 qua.


### 11.8 Lượt production đầu tiên với vnstock mới, và Zalo chuyển sang feed SSI (22/12 13:25)

- **Gen 6 lượt 13:25** (run 50992422324, release `20261222T062658Z-24475f18`):
  - Lần đầu dùng cache key mới, cài 6.0.4 / 0.1.5 / 1.3.0 hết 36 giây. 52 unit test qua.
  - Ứng viên `PASS_DEGRADED`, cảnh báo giống các lượt trước.
  - Parity với SSI lệch 0 trên 100 mã × 3 profile × 2 cách so.
  - Sổ cổng có thêm dòng 13:30: ngày 22/12 đã có 3 lượt intraday, đều lệch 0.
- **API live `/api/dashboard-parity` (14:09):** PASS, cách so production. Danh sách BUY hai engine giống nhau: 30 / 63 / 42.
- **Độ phủ 17/17:** SSI 97 = Gen 6 97. Ba mã thiếu `depth_wall` vì băng giao dịch quá thưa (dưới 30 lệnh):

  | Mã | Số lệnh tới 13:21 | Lệnh đầu tiên |
  |---|---|---|
  | BWE | 22 | 09:15 |
  | KDC | 12 | 09:18 |
  | SJS | 1 | 13:15 |

- **`snap_time` không luôn trùng nhãn slot:** slot 10:25 ghi 10:30, slot 13:25 ghi 13:30, slot 11:25 ghi 11:25. Flow Zalo vì vậy nhận diện slot theo giờ thu trong `raw_release_id`. Lượt tự động 13:45 dùng code cũ (so `snap_time` khớp tuyệt đối) nên dừng sau 4 lần kiểm mà không gửi gì. Sau khi sửa, lượt chạy tay 14:07 gửi được slot 13:25: 30 BUY, Zalo trả `ok: true`.
- **Tự doanh trễ 2 phiên:**
  - Lượt daily 21/12 (`20261221T163159Z-29439aa2`, lấy lúc 23:31) hỏi FHSC khoảng 06/11–21/12; dòng mới nhất FHSC trả về là 18/12.
  - Ngày 22/12, cả 100 mã có `proprietary_as_of` = 18/12.
  - Owner đã chấp nhận trễ 1 phiên, không phải 2. Cần kiểm lại ở lượt daily 22/12.

### 11.9 Tape cả phiên và 5 lượt intraday ngày 22/12

**Tape** (run 50950552725, chạy 09:05–14:50, hết 345 phút, dưới trần 355 phút):

- 100/100 mã đủ dữ liệu, 0 mã có khoảng trống, 0 mã tham gia muộn.
- 1 kết nối, 0 lần nối lại, 261.453 lệnh khớp.
- 0 lệnh trùng, 0 lệnh sai thứ tự, 0 khối lượng bị sót.
- Đủ 5 snapshot:

  | Snapshot | Giờ chụp | Mã có dữ liệu đủ |
  |---|---|---|
  | 0922 | 09:21 | 98 |
  | 1022 | 10:21 | 99 |
  | 1122 | 11:21 | 99 |
  | 1322 | 13:21 | 100 |
  | 1422 | 14:21 | 100 |

**Từng lượt intraday.** SSI lấy từ file serving ở commit publish của lượt đó; Gen 6 lấy từ `output/history/vnstock6/predictions/2026-12-22.jsonl`. Cột 17/17 là số mã có đủ 17 tín hiệu.

| Lượt (snap) | Snapshot tape | SSI có `depth_wall` | Mã chưa chấm được tường lệnh (số lệnh) | 17/17 SSI | 17/17 Gen 6 | Định nghĩa Gen 6 | Lệch (production + legacy) |
|---|---|---|---|---|---|---|---|
| 09:25 (09:35) | 0922 | 72/99 | 26 thưa + 1 chưa đủ; SJS chưa có lệnh | 72 | — | chưa có (trước ADR-022) | Chưa vào sổ; so trên cách cũ: 0 |
| 10:25 (10:30) | 1022 | 96/99 | BAF 29, BWE 4, KDC 1; SJS vắng | 96 | 96 | `gen6-signal-defs-2` | 0 / 0 / 0 / 0 |
| 11:25 (11:25) | 1122 | 97/99 | BWE 13, KDC 1; SJS vắng | 97 | 97 | `gen6-signal-defs-2` | 0 / 0 / 0 / 0 |
| 13:25 (13:30) | 1322 | 97/100 | BWE 22, KDC 12, SJS 1 | 97 | 97 | `gen6-signal-defs-2` | 0 / 0 / 0 / 0 |
| 14:25 (14:25) | 1422 | 98/100 | KDC 13, SJS 8 | 98 | 98 | `gen6-signal-defs-2` | 0 / 0 / 0 / 0 |

- Sổ `gen6-ssi-parity.jsonl` có dòng cho cả 4 lượt từ 10:25, mỗi dòng ghi cả hai cách so (production và legacy_definitions), lệch 0 ở cả 4 loại: tín hiệu, điểm, quyết định, hiển thị.
- Cổng bỏ Gen 6 vẫn 0/10: phiên 22/12 có 4 lần đo nhưng ở trạng thái `no_daily`, chỉ được tính sau lượt daily 23:30.
- Không có lỗi cần sửa. Mã thiếu `depth_wall` đều do băng giao dịch thưa (dưới 30 lệnh), đúng quy tắc ADR-017/020.

### 11.10 Lịch kiểm 29/12: IC theo nhóm, bậc v4 cũ, cổng bỏ Gen 6, sổ lệnh daily

Dữ liệu: `main` `a0d507a3a`, màn hình `serving-ssi` `d45e153` (IC dựng lúc 28/12 17:05 UTC, release `20261228T163126Z-eca6950c`). Chỉ đọc và báo cáo; không đổi điểm, trọng số hay định nghĩa.

**(1) IC theo nhóm định nghĩa tín hiệu (E9.9).**

- Sổ cái chỉ còn ba nhóm: `ssi-signal-defs-3` (21/12), `ssi-signal-defs-6` (22/12 trở đi) và "chưa khai báo" (đến 18/12). Không có dòng nào mang `ssi-signal-defs-4` hay `-5`:
  - defs-4 (PR #168, 17:02) và defs-5 (PR #169, 17:40) chỉ chạy vài giờ chiều tối 22/12;
  - lượt ghi 19:20 ICT của sổ 22/12 mang defs-5, lượt 22:05 ICT đã ghi đè bằng defs-6 (PR #172, 21:15). Sổ giữ lượt cuối của ngày nên phiên 22/12 thuộc defs-6.
- IC D+3 (như nhau ở v4.17, v4.18 và v4.19 Shadow, vì cùng dữ liệu đầu vào):

  | Nhóm | Phiên tín hiệu | Ngày có kết quả D+3 | n | IC D+3 |
  |---|---|---|---|---|
  | `ssi-signal-defs-3` | 21/12 | 1 | 100 | chưa đủ (cần 3) |
  | `ssi-signal-defs-6` | 22–28/12, 5 phiên | 2 | 200 (tường thanh khoản 199) | chưa đủ |
  | `ssi-v5-signal-defs-4` (v5.0 chạy thử) | 25–28/12, 2 phiên | 0 | 0 | chưa đủ |

- Định nghĩa cũ ("chưa khai báo"), IC D+3: insider −0,029 ở v4.18 (20 ngày, n = 1.400) và −0,064 ở v4.17, v4.19 (14 ngày, n = 1.023); tường thanh khoản −0,006 ở v4.18 (10 ngày, n = 819) và −0,023 ở v4.17, v4.19 (6 ngày, n = 491).
- Chưa so được định nghĩa mới với định nghĩa cũ. Số gần nhất là nhóm regime "VNINDEX trong phiên" (21–23/12, 3 ngày, n = 300, gộp defs-3 và defs-6): insider +0,054, tường thanh khoản −0,105. Ba ngày quá ít để kết luận.
- defs-6 có IC D+3 từ lượt chốt 29/12 (18:30; số chính thức là lượt 23:30, ADR-065), khi phiên 24/12 đủ 3 phiên sau đó; có D+5 từ lượt chốt 31/12.
- Trang `/ssi/ic` trên production (đăng nhập QA tạm, bản deploy `274934fba`): mã 200, 0 lỗi trang. Số khớp file IC: tất cả 0,001 (19 ngày), insider cũ −0,064, regime VNINDEX trong phiên 0,032 (3 ngày). Dòng defs-3 vẫn ghi "Chưa đủ 1/3 ngày", dòng defs-6 ghi "Chưa đủ 2/3 ngày", đúng ngưỡng tối thiểu 3 ngày; đây không phải lỗi hiển thị.

**(1b) Bậc v4 cũ so với bậc hiện tại (ADR-027, `python scripts/diag_v4_band_ic.py`).**

- Phần sổ cái v4.18 cũ ra 0 dòng, vì dữ liệu v2/v4 đã rời bản hiện tại (ADR-053). Sổ đó cố định từ 17/09 đến 10/11, nên số đo ngày 22/12 trong ADR-027 vẫn đúng.
- Sổ SSI `ssi-v4.18-independent`: 3.000 mã-ngày, 30 phiên, 13/11–28/12. Lợi suất 5 phiên sau:

  | | 22/12 (ADR-027) | 29/12 | Sai số chuẩn 29/12 |
  |---|---|---|---|
  | Nhóm Hồi quy giá, bậc hiện tại | +0,049 (13 ngày) | −0,025 (18 ngày) | 0,049 |
  | `score_trade` v4.18 | +0,059 (20 ngày) | +0,011 (25 ngày) | 0,040 |

- IC giảm do bốn ngày tín hiệu mới có kết quả D+5 (16, 17, 18 và 21/12):
  - Nhóm Hồi quy giá: −0,26 / −0,25 / −0,15 / −0,33 (bậc cũ cũng âm như vậy: −0,16 / −0,22 / −0,16 / −0,36);
  - `score_trade`: −0,19 / −0,16 / −0,16 / −0,24;
  - các ngày đến 15/12, tính lại trên dữ liệu hiện tại, vẫn dương: nhóm Hồi quy giá +0,038 (14 ngày), `score_trade` +0,049 (21 ngày).

  Bậc cũ và bậc hiện tại cùng giảm, nên đây là đặc điểm của giai đoạn chứ không phải của cách chia bậc.
- Bậc cũ có thắng tín hiệu nào không (D+5, cũ / hiện tại):
  - Ngang: `willr_mr` +0,008 / +0,004, `bb_mr` +0,002 / −0,000, `overext_ema` −0,094 / −0,086, nhóm Hồi quy giá −0,030 / −0,025, `growth_core` +0,003 / +0,003.
  - Bậc hiện tại hơn: `deep_dd` −0,064 / −0,017, `dist_52w` +0,091 / +0,098. `dist_52w` là tín hiệu duy nhất khác 0 rõ ràng (sai số chuẩn 0,024).
  - Bậc cũ nhỉnh hơn: `rs_reversal` +0,040 / −0,026 (cùng chiều ở 3, 5 và 10 phiên; sai số chuẩn 0,030 / 0,047), điểm đồng thuận +0,065 / +0,046 (sai số chuẩn 0,024 / 0,021).
  - Hai chênh này dưới 1,5 sai số chuẩn, và trên sổ cái cũ thì ngược chiều (ADR-027). Vẫn chưa có tín hiệu nào mà bậc cũ thắng rõ.

**(2) Cổng bỏ Gen 6** (`comparison/gen6-retirement-gate.json`, dựng 28/12 17:19 UTC):

- `consecutive_clean_sessions` = 5/10, chuỗi bắt đầu 22/12, còn 5 phiên, chưa đạt. `last_breaking_session` = 21/12 (lệch tín hiệu 3, điểm 4, hiển thị 609).
- Từng phiên:

  | Phiên | Trạng thái | Lần đo (daily + intraday) |
  |---|---|---|
  | 22/12 | sạch | 7 (3 + 4) |
  | 23/12 | sạch | 7 (2 + 5) |
  | 24/12 | sạch | 8 (3 + 5) |
  | 25/12 | sạch | 7 (2 + 5) |
  | 28/12 | sạch | 7 (2 + 5) |

- Sổ `gen6-ssi-parity.jsonl` có 36 lần đo từ 22/12, cả 36 đều `PASS`, 0 lỗi, 0 lệch ở tín hiệu, điểm, quyết định và hiển thị. Cộng 2 lần đo của 21/12 thì khớp `measurement_count` 38.
- Không có phiên lệch nên không cần sửa.
- Nếu năm phiên tới đều sạch (29, 30, 31/12, rồi 04 và 05/01, với giả định sàn nghỉ 01/01, chưa kiểm lịch nghỉ trong repo), cổng đạt sớm nhất sau lượt chốt 05/01/2027. Theo ADR-065, cổng chỉ để biết hai bên còn khớp; đạt cổng không tự tắt Gen 6, và n8n giữ `engine=both`.

**(3) Sổ lệnh của lượt daily (ADR-023).** Chạy lại bộ đọc dùng chung `read_endpoint_with_fallback` trên 13 release daily từ 22/12:

- 13/13 release, mỗi release 100/100 mã dùng sổ có `resolution_policy` = `same_session_open_book`;
- nguồn luôn là release 14:25 cùng phiên: `20261222T072720Z`, `20261223T072706Z` (gồm cả lượt chạy lại 07:30 ngày 24/12), `20261224T072707Z`, `20261225T072554Z`, `20261228T072556Z`;
- giờ sổ 14:30–14:39, 0 sổ sau 14:45 hay khác ngày phiên;
- release weekly 27/12 không thuộc phạm vi ADR-023.

## 12. Kiểm kê chỉ báo (lượt 22/12 14:25, release `20261222T072720Z-2535f89b`)

Mục này áp dụng cho cả hai engine: Gen 6 dùng cùng 17 tín hiệu, cùng công thức, và lượt này lệch 0 so với SSI.

### 12.1 Đang có và đang vào điểm

| Nhóm điểm | Tín hiệu (điểm tối đa) | Chỉ báo gốc | Số mã có dữ liệu |
|---|---|---|---|
| Hồi quy giá | `willr_mr` (6), `bb_mr` (5), `overext_ema` (3), `rs_reversal` (4), `deep_dd` (4) | Williams %R 14; vị trí trong dải Bollinger; % giá so với EMA200; lợi suất 20 phiên so với VNINDEX; vị trí trong biên 52 tuần | 100/100 |
| Sức bật | `dist_52w` (4), `trend_st` (4); `vol_ratio_h` (3, chỉ điểm HOLD, từ ADR-025) | vị trí trong biên 52 tuần; ADX + Supertrend; khối lượng phiên so với TB20 | 100/100 |
| Dòng tiền | `ff_net` (6), `of_phasefix` (4), `prop_5d` (3), `insider` (2), `depth_wall` (3, chỉ điểm TRADE) | khối ngoại 5/20 phiên, cộng xu hướng và gia tốc 20 phiên (ADR-025); khối lượng quy ra cả phiên so với bình quân 4 phiên trước; tự doanh 5/20 phiên; giao dịch nội bộ 90 ngày; tường lệnh tính từ băng giao dịch SSI | 100/100; riêng `depth_wall` 98/100 |
| Cơ bản | `fund_core` (8), `cf_core` (3) | ROE, ROA, biên lợi nhuận gộp, biên lợi nhuận ròng, hệ số thanh toán hiện hành, D/E; dòng tiền kinh doanh và CFO/LNST | 100/100 |
| Tăng trưởng | `growth_core` (5) | tăng trưởng doanh thu và LNST so cùng kỳ | 100/100 |
| Thị trường | `mkt_context` (2) | VNINDEX hôm nay so với đóng cửa hôm qua | 100/100. Trọng số TRADE = 0 ở cả 3 profile; chỉ vào HOLD 5% và vào cổng theo trạng thái thị trường |

- v4.19-shadow bỏ `trend_st`, `cf_core`, `depth_wall` và không có điểm cộng đồng thuận.
- Điểm cộng TRADE (chỉ v4.17/v4.18, từ ADR-025): cờ khối ngoại gom/xả trong phiên (±3), áp lực mua theo số lệnh khớp (±4), kèm chốt chặn: điểm cộng không được tạo ra BUY/STRONG BUY khi điểm lõi chưa đủ ngưỡng.
- ATR 14 không vào điểm, chỉ dùng để đặt cắt lỗ (−1,5 ATR) và chốt lời (+2 ATR, +3 ATR).

### 12.2 Đã có nhưng chưa dùng để chấm điểm

| Loại | Chỉ báo | Hiện dùng ở đâu |
|---|---|---|
| ~~Tín hiệu đã tính nhưng không thuộc nhóm điểm nào~~ | `vol_ratio_h` | **Đã xử lý (ADR-025):** bản cũ dùng 5 bậc và chỉ cho vào nhóm Sức bật của điểm HOLD; nay làm đúng như vậy ở cả hai engine. Phân bố lượt 14:25 theo 5 bậc: 0 ở 61 mã, +1 ở 7, +3 ở 2, −1 ở 17, −3 ở 13 |
| Kỹ thuật đã tính, chỉ để hiển thị | RSI 14, MACD (đường chính, đường tín hiệu, histogram), Stochastic %K, OBV, CMF, EMA20, EMA50 | Dashboard, bot Zalo |
| Thanh khoản | Giá trị giao dịch bình quân (ADTV) phiên và 20 phiên, giá trị khớp trong phiên | Chỉ hiển thị; SSI không dùng làm cổng thanh khoản |
| Dòng tiền trong phiên | Khối ngoại mua/bán ròng trong phiên (`ff_intra_net`, `ff_intra_ratio`); số lệnh mua chủ động và bán chủ động từ băng giao dịch | **Đã vào điểm (ADR-025)** ở v4.17/v4.18 dưới dạng cờ ±3 và ±4, như bản cũ |
| Định giá và quy mô | Vốn hóa, P/E, P/B, EPS, giá trị sổ sách/cổ phiếu, room ngoại còn lại, doanh thu và LNST 4 quý, tổng tài sản, vốn chủ | **Đã có trong feed SSI (ADR-025):** dashboard (mục "Định giá & BCTC") và bot Zalo (`BCTC <mã>`). P/E, P/B vào `fund_core` từ ADR-026 (phương án lai), cả SSI và Gen 6; các số còn lại chỉ hiển thị |

### 12.3 Chưa có vì chưa tính (dữ liệu đã đủ, chỉ thiếu code)

**Đã làm hết trong ADR-025 (22/12).** Bảng dưới giữ lại để đối chiếu.

| Chỉ báo | Trạng thái | Độ phủ lượt 14:25 |
|---|---|---|
| Vốn hóa | Đã có: giá × `listed_share` | 100/100 |
| P/E, EPS 4 quý gần nhất | Đã có: LNST công ty mẹ 4 quý / số cổ phiếu niêm yết. *Sửa lại:* bản trước của mục này ghi 87/100 là sai. Bộ tên trường (`ALIASES`) đã nhận cả mẫu BCTC chứng khoán và bảo hiểm, nên đủ 100/100 | 100/100 |
| P/B | Đã có: vốn chủ công ty mẹ quý gần nhất | 100/100 |
| % room ngoại còn lại | Đã có, lấy phiên gần nhất có số liệu (session-stats chỉ có số cuối ngày) | 98/100: GVR, HT1 bị SSI trả trống |
| Tỷ lệ mua chủ động / bán chủ động | Đã có: `of_buy_ratio` tính theo số lệnh, đồng thời vào điểm dưới dạng cờ ±4 | 100/100 có số lệnh |

### 12.4 Chưa có vì không lấy được dữ liệu

| Chỉ báo | Mức độ | Nguyên nhân | Đang xử lý |
|---|---|---|---|
| Tường lệnh theo cách cũ (sổ lệnh FHSC chia cỡ lệnh trung bình) | 100/100 trống (`missing_trade_size`) | FHSC active-session luôn trả phiên trước; SSI V3 summary không có số lệnh; SSI V2 cần consumer ID mà dự án chưa có | Đã thay bằng băng giao dịch SSI (ADR-017/020), production từ 21/12 |
| `depth_wall` theo băng giao dịch | 2/100: KDC 13 lệnh, SJS 8 lệnh | Mã giao dịch thưa, dưới 30 lệnh chủ động. Thị trường không có đủ dữ liệu, không phải lỗi thu | Đúng quy tắc; nhóm Dòng tiền tính trên các tín hiệu còn lại |
| Tự doanh cập nhật | 100/100 có số liệu nhưng chỉ tới 18/12, tức trễ 2 phiên | FHSC công bố trễ | E9.15, kiểm ở lượt daily 22/12 |
| BCTC quý 3/2026 | 3/100 (HT1, NT2, PC1) còn ở quý 2 | FHSC chưa có quý 3 cho 3 mã này | BCTC đã gọi mỗi ngày; tự cập nhật khi FHSC có |

**Không áp dụng theo thiết kế (không phải thiếu dữ liệu):**

- Biên lợi nhuận gộp và biên lợi nhuận ròng trống ở 20 mã: 18 ngân hàng, 1 bảo hiểm nhân thọ, 1 tài chính cá nhân.
- Hệ số thanh toán hiện hành trống ở 19 mã.
- Tăng trưởng doanh thu trống ở 32 mã: 18 ngân hàng, 12 chứng khoán, 2 khác.
- Các nhóm điểm này lấy trung bình trên các chỉ số có mặt, nên các mã trên không bị trừ điểm.
- Giao dịch nội bộ: 30 mã không có giao dịch trong 90 ngày và 28 mã FHSC xác nhận rỗng. Cả hai đều được chấm 0 điểm, không phải thiếu dữ liệu.

## 13. Đối chiếu với scorer cũ v4.3, v4.17, v4.18, v4.19 (ADR-025, 22/12)

Nguồn đối chiếu:
- `steps/v2f_step_scoring_v4.py`: v4.3 tại `99c3ed4`, v4.17 tại `695371f`, v4.18 tại HEAD;
- `config/scoring/v4.19-shadow.json`;
- `utils/v2f_registry.py`, `utils/ff_intraday.py`, `utils/of_buy_pressure.py`.

### 13.1 Đã đưa vào điểm, cả SSI và Gen 6

| Phần của bản cũ | Có ở bản | Trước ADR-025 | Sau ADR-025 |
|---|---|---|---|
| Khối ngoại tăng/giảm tốc 20 phiên (±5 trong `ff_net`) | v4.3 đến v4.19 | Thiếu | Có. `ff_net` đổi ở 83/100 mã |
| `vol_ratio_h` 5 bậc, trong Sức bật của HOLD | v4.3 đến v4.19 | Có tính, 3 bậc, không vào điểm | Có |
| Cờ khối ngoại gom/xả trong phiên ±3 | v4.3, v4.17, v4.18 | Thiếu | Có; khác 0 ở 19 mã |
| Áp lực mua theo số lệnh khớp ±4 | v4.3, v4.17, v4.18 | Thiếu | Có; khác 0 ở 30 mã |
| Chốt chặn điểm cộng (SB→BUY, BUY→NEUTRAL) | v4.7 trở đi | Thiếu | Có; kích hoạt 5 mã (v4.17), 8 mã (v4.18) |
| Bậc P/E, P/B trong `fund_core` (ADR-026, phương án lai) | v4.3 đến v4.19 | Chỉ hiển thị | Có, thêm vào trung bình 6 tỷ số; lượt 14:25 đổi 7/5/7 khuyến nghị (đo riêng, sau ADR-025) |

Tác động trên lượt 14:25, release `20261222T072720Z-2535f89b`:

| | v4.17 | v4.18 | v4.19 |
|---|---|---|---|
| Khuyến nghị đổi | 10 | 17 | 11 |
| Mã MUA, cũ → mới | 31 → 29 | 60 → 57 | 43 → 41 |

### 13.2 Bản cũ có, hiện tại khác: giữ hiện tại (ADR-027)

IC 5 phiên, bậc cũ / hiện tại, trên hai giai đoạn: sổ cái v4.18 cũ 17/09–10/11/2026 (26 ngày) và sổ cái SSI 13/11–22/12/2026 (13 ngày).

| Phần | Bản cũ | Hiện tại | Quyết định; IC sổ cái cũ; IC sổ cái SSI |
|---|---|---|---|
| `fund_core` | Bậc P/E, P/B, ROE, D/E | Trung bình 6 tỷ số (ROE, ROA, biên gộp, biên ròng, thanh toán hiện hành, D/E) cộng bậc P/E, P/B | ADR-026 (phương án lai): bậc P/E, P/B đã vào điểm; bậc ROE, D/E cũ không dùng lại |
| `willr_mr` | 7 bậc ±6 / ±4 / ±2 / 0 | 3 bậc ±6 / 0 | Giữ; −0,158 / −0,152; +0,027 / +0,026 |
| `bb_mr` | 5 bậc ±5 / ±3 / 0 | 3 bậc ±5 / 0 | Giữ; −0,076 / −0,070; +0,021 / +0,019 |
| `overext_ema` | 7 bậc ±3 / ±2 / ±1 / 0 | Liên tục, chặn ±3 | Giữ; −0,006 / −0,004; +0,028 / +0,028 |
| `rs_reversal` | Bậc theo tỷ số lợi suất 20 phiên mã / VNINDEX | Liên tục theo hiệu số | Giữ; −0,093 / −0,064; +0,062 / +0,059 |
| `deep_dd` | 0–4 theo độ sát đáy 52 tuần, có neo cơ bản | Nhị phân 4 / 0 | Giữ; −0,009 / −0,027; +0,024 / +0,060 |
| `dist_52w` | Theo % cách đỉnh 52 tuần | Theo vị trí trong biên 52 tuần | Giữ; +0,000 / −0,023; +0,049 / +0,067 |
| `growth_core` | Bậc theo % tăng trưởng doanh thu và LNST | Hàm liên tục | Giữ; không đo được; +0,011 / +0,017. Doanh thu YoY của 32 mã tài chính đã được đưa lại ở ADR-029 (mục 15.1) |
| Đồng thuận | Đếm siêu nhóm cùng chiều (≥ 2) | Đếm nhân tố (≥ 3) | Giữ; −0,060 / +0,018; +0,081 / +0,043 (hơn kém ngược chiều) |
| `of_phasefix` | Chỉ TRADE | TRADE và HOLD | Giữ; IC ở HOLD 20 phiên +0,032 (sai số chuẩn 0,038, 19 ngày). Bản trước của dòng này ghi ngược |
| Định giá VNINDEX (P/E, P/B theo phân vị 5 năm) trong `context` | Có | Không | SSI/FHSC không cung cấp; chỉ ảnh hưởng HOLD 5% |

- Hàm cũ chạy lại ra đúng điểm production đã lưu ở 16.800/16.800 dòng. Chạy lại toàn bộ: `python scripts/diag_v4_band_ic.py`.
- Bậc cũ không thắng ở tín hiệu nào trên cả hai giai đoạn. Khôi phục các dòng trên (trừ `fund_core`, `growth_core`, `context`) sẽ đổi 10 / 29 / 3 khuyến nghị (v4.17 / v4.18 / v4.19) ở lượt 22/12 14:25; v4.18 MUA + MUA MẠNH 59 → 47.

### 13.3 Bản cũ cũng không chấm

RSI, MACD, Stochastic, OBV, CMF, MFI, EMA cắt nhau, ADTV, room ngoại, vốn hóa, EPS: giữ để hiển thị.

## 14. IC forward theo engine và lỗi lợi suất Gen 6 (ADR-028, 22/12)

**Trước khi sửa (đọc từ dữ liệu thật):**

| Trang / file | Trạng thái |
|---|---|
| `/ic` (Gen 6, mặc định) | Đọc Supabase `v4_ic_metrics`: 6 version cũ, tính lần cuối 10/11/2026, không có v6.4.x |
| `output/serving/vnstock6/current/ic.json` | 0 dòng (chép IC v4 cũ rồi lọc theo version v6) |
| `/ssi/ic` | Pearson gộp điểm tổng và IC theo nhóm định nghĩa; thiếu IC theo nhân tố, chỉ báo, ngành, IC biên |

**Lỗi lợi suất Gen 6:** gốc lợi suất là giá snapshot (chưa điều chỉnh), còn giá sau là chuỗi nến đã điều chỉnh lại sau sự kiện quyền.

| Mã | Giá snapshot lệch giá đóng cửa cùng ngày trên chuỗi nến |
|---|---|
| SJS | +56,6% |
| VPX | +45,0% |
| BID | +18,0% |
| SIP | +10,0% |
| MSB | +8,0% |
| VHC | +6,5% |
| VNM | +3,7% |

- 86 / 2.600 dòng cuối ngày v6.4.18 lệch quá 3%.
- 4.301 giá trị lợi suất khác nhau giữa hai lần đánh giá cùng một dự báo; 1.955 lệch quá 1 điểm %.
- SSI không bị lỗi này: gốc là giá đóng cửa ngày tín hiệu trong cùng release.

**Sau khi sửa** (chạy thử tới 22/12; mỗi ô là IC, trong ngoặc là số ngày có kết quả):

| Nhân tố | SSI v4.18: 3 / 5 / 10 phiên | Gen 6 v6.4.18: 3 / 5 / 10 phiên |
|---|---|---|
| Điểm tổng | +0,036 (22) / +0,059 (20) / +0,131 (15) | +0,040 (23) / +0,058 (21) / +0,157 (16) |
| Hồi quy giá | +0,009 / +0,012 / +0,098 | +0,007 / +0,017 / +0,099 |
| Cơ bản | +0,028 / +0,044 / +0,041 | +0,060 / +0,092 / +0,123 |
| Tăng trưởng | +0,060 / +0,083 / +0,097 | +0,050 / +0,065 / +0,124 |

- Hai engine gần như bằng nhau ở điểm tổng 5 phiên.
- Gen 6 cao hơn rõ ở nhân tố cơ bản. Đã kiểm ở mục 15.2: chênh đến từ giá trị nhân tố của 16–27/11, không phải từ mẫu hay lợi suất.
- Sai số chuẩn khoảng 0,03–0,04, nên các chênh dưới 0,05 chưa đủ để kết luận.

## 15. Hướng tối ưu cho các việc còn mở (22/12 tối)

Phương án chọn (theo đề xuất của Claude, owner giao "đề xuất hướng tối ưu nhất cho toàn bộ và triển khai"):

| Nhóm | Việc | Cách xử lý |
|---|---|---|
| A. Đóng có bằng chứng | E9.15 tự doanh | Trễ 1 phiên, owner đã chấp nhận: đóng |
| | HT1, NT2, PC1 thiếu BCTC Q3/2026 | Do nguồn: raw FHSC của HT1 mới tới Q2/2026. Lượt daily tự kiểm lại mỗi tối |
| B. Sửa điểm | Doanh thu YoY nhóm tài chính; mốc −10/−25 của SSI | ADR-029 (mục 15.1) |
| C. Backlog cũ | E5 (scorer cũ đọc `active.json`), E1.9/E6.5 (sync Supabase) | Không còn áp dụng: pipeline cũ không chạy (mục 15.3) |
| | E2.6, E3.5, E3.6, E4.8, E6.4, E7.6 | QA local; sửa 3 lỗi tìm thấy (mục 15.3) |
| D. Phân tích | IC Cơ bản của Gen 6 cao hơn SSI | Mục 15.2 |

### 15.1 Doanh thu YoY nhóm tài chính và mốc −10/−25 (ADR-029)

- **Trước:** SSI bỏ doanh thu YoY của 32 mã tài chính (ngân hàng 18, chứng khoán 12, bảo hiểm nhân thọ 1, tài chính cá nhân 1), nên điểm Tăng trưởng của các mã này chỉ dựa vào LNST. Gen 6 cũng vậy, vì đường vnstock không có dòng này.
- **Sau:**
  - Hai engine dùng tổng thu nhập hoạt động (ngân hàng, chứng khoán) hoặc doanh thu bảo hiểm làm doanh thu, như bản v4 cũ.
  - Gen 6 tự đọc dòng này từ BCTC FHSC của chính release.
  - Mã thiếu một đầu vào tăng trưởng: 32 → 0.
- **Tác động trên release daily 22/12:**
  - 24 mã tài chính đổi điểm;
  - số khuyến nghị đổi: 3 (v4.17), 5 (v4.18), 6 (v4.19-shadow);
  - danh sách mã ở ADR-029.
- **Mốc:** đúng −10 nay là NEUTRAL, đúng −25 là SELL, ở cả SSI, Gen 6 và v4 cũ. Lịch sử SSI chưa có dòng nào rơi đúng hai mốc này.
- **Gen 6 chạy thử cùng release** (run 51063334678): parity 0 lệch ở cả 3 version.

### 15.2 Vì sao IC nhân tố Cơ bản của Gen 6 cao hơn SSI

Đo trên v4.18, mỗi mã lấy dòng cuối ngày, IC 5 phiên (Spearman theo ngày, rồi lấy trung bình). Dữ liệu tới lượt daily sớm 22/12.

| Cách đo | SSI | Gen 6 |
|---|---|---|
| A. Mẫu và lợi suất của từng engine | +0,049 (21 ngày) | +0,093 (21 ngày) |
| B. Chỉ 2.500 cặp mã–ngày có ở cả hai | +0,053 (20) | +0,089 (20) |
| C. Như B, cùng lợi suất của SSI | +0,053 | +0,089 |
| D. Như B, cùng lợi suất của Gen 6 | +0,053 | +0,089 |

- **Không phải do mẫu hay lợi suất:**
  - lợi suất hai bên trùng nhau: 2.000 cặp, trung vị chênh 0, không cặp nào chênh quá 0,5 điểm %;
  - đổi mẫu hay đổi lợi suất không làm đổi kết quả.
- **Chênh nằm ở giá trị nhân tố.** Tương quan hạng giữa nhân tố Cơ bản của hai engine trong cùng ngày:

  | Giai đoạn | Tương quan hạng | Tỷ lệ giá trị trùng |
  |---|---|---|
  | 13/11 | 0,991 | 0% |
  | 16–27/11 | 0,75–0,84 | 0% |
  | 30/11–03/12 | 0,73–0,90 | 58–85% |
  | 04/12 | 1,000 | 100% |
  | 08–11/12 | 0,79–0,87 | 7–8% |
  | 14–18/12 | 0,92 | 90–92% |
  | 21/12 | 0,997 | 99% |
  | 22/12 | 1,000 | 100% |

- **Toàn bộ khoảng chênh đến từ 8 ngày 16–27/11:**
  - IC trung bình của Gen 6 là +0,155, của SSI là +0,057;
  - phần chênh của 8 ngày này, chia cho 20 ngày, là +0,039, lớn hơn cả khoảng chênh tổng +0,036;
  - các ngày còn lại nghiêng nhẹ về SSI.
- **Kết luận:**
  - Chênh IC là chuyện của giai đoạn trước, khi hai engine tính Cơ bản khác nhau.
  - Từ 21/12 hai bên trùng (parity 0), nên chênh này không lặp lại với dữ liệu mới.
  - 8 ngày có cửa sổ 5 phiên chồng lên nhau, chỉ tương đương khoảng 2 quan sát độc lập. Chưa đủ để nói cách tính của Gen 6 lúc đó tốt hơn. Không đổi gì.
- **Chưa truy được trường nào lệch ở 16–27/11:** dòng sổ cái của cả hai engine giai đoạn này không lưu các tỷ số đầu vào. Giả thuyết chưa kiểm chứng: Gen 6 lúc đó dùng bộ tỷ số của vnstock_quant, còn SSI tự tính từ FHSC.

### 15.3 Backlog cũ và web

- **Pipeline cũ đã dừng:**
  - `cron_daily`, `v2f_cron_intraday` và `cron_weekly` chỉ còn chạy tay. Lần chạy cuối là 11/11/2026, lỗi.
  - Supabase `v4_signals` có 54.660 dòng, tới 10/11; `v4_outcomes` tới 27/10; `v4_ic_metrics` có 144 dòng, tới 10/11.
  - `v4_scoring_configs` có 0 dòng, tức Promote chưa từng được dùng.
  - Các bảng này giữ làm lưu trữ, không xóa.
  - E5, E1.9, E6.5 chuyển sang SUPERSEDED.
- **Trang `/config`:** chữ trên trang nay nói đúng: Promote chỉ lưu đề xuất; điểm SSI và Gen 6 không đọc trang này.
- **QA local** (bản build production, dữ liệu repo thật, Playwright 1280 px và 390 px): 12 trang × 2 khổ đều trả 200, không lỗi JS. Ba lỗi tìm thấy, đã sửa:

  | Lỗi | Nguyên nhân | Sửa |
  |---|---|---|
  | Bấm một dòng ở `/history` hay `/ssi/history` ra trang 404 | Trang chi tiết chỉ tìm trong sổ v2f cũ, dựa vào ngày đọc từ mã dự báo; mã `v6_…` và `ssi_…` không chứa ngày | Link mang theo ngày tín hiệu; trang đọc sổ của đúng engine. Kết quả forward lấy theo tháng đánh giá với Gen 6, lấy từ chính dòng với SSI. Dòng SSI mở ở `/ssi/history/[id]` |
  | `/history` tràn ngang 69 px ở 390 px | Ô chọn version của bộ lọc giữ độ rộng nhãn dài nhất | Cho ô co lại, như PR #161 đã làm cho ô chọn chung |
  | Trang chi tiết tràn ngang 13–40 px ở 390 px | Tên trường dài và số dài nằm chung một cột | 1 cột trên điện thoại; số dài hiển thị tối đa 4 chữ số thập phân |

- **Biểu đồ ở `/buy`:** `/api/chart` trả 401 cho khách chưa đăng nhập. Đây là thiết kế: production bật bắt buộc đăng nhập.
- **Promote:** chặn người không phải owner (403) và request từ trang khác (403).

### 15.4 Lượt daily chạy ngay sau ADR-029 (22/12 21:30–22:45 ICT)

Owner: "lượt nào chạy đêm nay thì chạy luôn và kiểm tra, không cần đợi". Lượt daily được chạy ngay trên main `fa8f437f1`, không chờ lượt n8n 23:30. SSI chạy xong lúc 22:05 ICT, release `20261222T143200Z-062ea9c3`.

**Lỗi tìm thấy và đã sửa:**

| Lỗi | Nguyên nhân | Sửa |
|---|---|---|
| Gen 6 (run 51090800250) tính đủ 100/100 mã, nhưng dừng ở bước kiểm candidate, chưa publish | Mọi lượt daily đều mang mốc 15:00. Khi một phiên có hai lượt daily, bộ chọn lô của Gen 6 giữ lô ghi trước trong sổ, tức lượt sớm (release `114711Z`, calculation 1.3.0) | PR #173: khi trùng thời điểm quan sát, release thu sau thắng. Danh sách độ bền BUY cũng lấy theo release sau, và mỗi mốc giờ chỉ đếm một lần |
| `/api/dashboard-parity` báo FAIL (203 lệch tín hiệu, 180 lệch điểm) trong lúc chờ Gen 6 | API chỉ so nhãn "ngày + 15:00", nên đem SSI release mới so với Gen 6 release cũ | PR #174: hai bên khác release thì báo `INPUT_DRIFT`. Đã thấy trên production lúc 22:43 ICT |

Gen 6 chạy lại trên cùng release (run 51095988846), thành công lúc 22:42 ICT.

**Kết quả** (3 version × 100 mã):

| Kiểm | Kết quả |
|---|---|
| Nhãn | SSI `ssi-signal-defs-6` / 2.10.0; Gen 6 `gen6-signal-defs-5` / 1.4.0; cả hai khai `growth_core = revenue_profit_yoy_mean_all_sectors_v4` |
| Doanh thu YoY nhóm tài chính | 32/32 mã ở cả hai engine. Mã chỉ có một đầu vào tăng trưởng: 0 |
| So với lượt sớm | Đúng 24 mã tài chính đổi điểm, 0 mã khác đổi điểm. Khuyến nghị đổi 3/5/6, khớp từng mã và từng điểm với số đo ở ADR-029 (ví dụ VCB v4.18: 45,39 → 55,43) |
| Parity của pipeline | PASS: 0 lệch tín hiệu, điểm, khuyến nghị và hiển thị |
| Parity live (22:45 ICT) | PASS trên định nghĩa production. BUY khớp 41 / 62 / 50 |
| Cổng bỏ Gen 6 | Phiên 22/12 sạch với 6 lần đo; chuỗi liên tiếp 1/10 |
| BCTC Gen 6 | 100 không đổi, 0 lỗi, 8,8 phút, không chạm hạn chót; lưu đủ 100 chữ ký kỳ báo cáo |
| Sổ lệnh daily (ADR-023) | 100/100 lấy từ release lượt 14:25 (`20261222T072720Z`), `same_session_open_book` |
| Feed SSI | `ssi-raw-features-3.6.0`; `session_fraction` = 1. Độ phủ trường hiển thị 100/100, riêng room ngoại 98/100. Đẳng thức cộng điểm: 0 dòng sai |
| IC (ADR-028) | `ic.json` của cả hai engine đủ bảng. IC 5 phiên của `score_trade`: SSI v4.18 +0,049 (21 ngày; chạy thử ra +0,059 với 20 ngày, thêm 1 ngày đổi −0,010). Gen 6 v6.4.18 +0,058 (21 ngày) |
| Lợi suất Gen 6 (ADR-028) | BID 11/11 có `ret_3d` −2,47%, đúng cách tính đóng cửa–đóng cửa (trước khi sửa là −17,32%). 12.082 dòng v6.4.18 lệch quá 1 điểm %: 0 |
| HT1 / NT2 / PC1 | Vẫn BCTC quý 2/2026 (nguồn chưa có quý 3) |
| Zalo | Flow nhóm gửi tự động thành công lúc 14:45 ICT (lượt 5455). Hai lượt lỗi 5448 và 5451 xảy ra trước khi flow được sửa lúc 14:07 ICT. Bot tra cứu không có lượt chạy lỗi sau 10:35Z |

Lượt n8n 23:30 vẫn chạy theo lịch. Đó là lượt daily thứ ba của phiên; nhờ PR #173, Gen 6 sẽ phục vụ release mới nhất.


### 15.5 Lượt daily n8n 23:30 ngày 22/12 (lượt daily thứ ba của phiên)

Unified run 51110101024 (n8n, 23:30 ICT). SSI child 51110148814, Gen 6 run 51118196001. Release `20261222T163220Z-9e7a4d1d`. Publish: raw `23693401b`, SSI `a3221c4da`, Gen 6 `24bc23ab4`.

| Kiểm | Kết quả |
|---|---|
| Code đã chạy | Bước chấm SSI lấy code main mới nhất. PR #176 (ADR-030) merge lúc 23:32 ICT, trước khi lượt này chấm điểm, nên lượt này chạy luôn code ADR-030: calculation 2.11.0, `ssi-signal-defs-6`, `ssi-raw-features-3.7.0`. Gen 6 calculation 1.4.0 |
| Điểm thật | So với lượt `143200Z`: 0/300 dòng đổi điểm trade, 0 đổi khuyến nghị |
| Parity pipeline | `comparison/gen6-ssi-shared-daily.json` PASS. 3 profile × 100 mã: 0 lệch tín hiệu, điểm, khuyến nghị, số hiển thị |
| Parity live (00:21 ICT) | `/api/dashboard-parity` PASS trên định nghĩa production, cùng release ở cả hai bên. BUY khớp 41 / 62 / 50 |
| Cổng bỏ Gen 6 | Phiên 22/12 sạch với 7 lần đo; chuỗi liên tiếp 1/10 |
| Gen 6 | Candidate `PASS_DEGRADED` như các lượt trước. Feed today của 3 version mang release `163220Z`. BCTC: `same_period` 100, `period_mismatch` 0 |
| HT1 / NT2 / PC1 | Vẫn BCTC quý 2/2026 |
| Vercel | Production READY cho cả `a3221c4da` (SSI) và `24bc23ab4` (Gen 6) |

Lượt daily em dispatch thêm sau khi merge (run 51110879295) đã hủy khi còn chờ trong hàng. Lý do: lượt n8n đã chạy đúng code ADR-030, chạy thêm chỉ lặp lại việc thu và chấm.

## 16. Rà soát chỉ báo chưa vào điểm và chỉ báo tính được (ADR-030, 22/12 tối)

Yêu cầu của owner: "review các chỉ báo đã có nhưng chưa dùng, chưa có nhưng có thể tính và đề xuất đưa vào scoring phù hợp".

**Cách đo.** IC (mức độ điểm cao đi kèm lợi suất cao) là tương quan hạng Spearman tính trong từng ngày rồi lấy trung bình.

| Nguồn | Phạm vi | Cách tính |
|---|---|---|
| Forward | Sổ SSI v4.18 từ 13/11 đến 22/12 | Mỗi mã mỗi ngày lấy dòng cuối; lợi suất từ chính sổ SSI. Các trường bằng chứng có 14 ngày đã có kết quả D+5 |
| Backtest 2 năm | Giá ngày SSI, 23/12/2024–22/12/2026, 496 phiên, 100 mã hiện tại | Chỉ là giả thuyết (nguyên tắc 5). Thống kê t tính trên các ngày không chồng lợi suất (cách 5 phiên) |

"Tương quan với điểm" là tương quan hạng trung bình với `score_trade` (forward) hoặc với cụm Hồi phục đang có điểm (backtest). Số âm lớn nghĩa là trùng thông tin với điểm hiện tại.

### 16.1 Đã có trong feed SSI nhưng chưa vào điểm

| Chỉ báo | IC5 forward | IC5 2 năm (t) | Tương quan với điểm | Kết luận |
|---|---|---|---|---|
| RSI 14 | −0,047 | +0,013 (0,49) | −0,67 / −0,93 | Trùng Williams %R và dải Bollinger. Không thêm |
| Stochastic %K | −0,008 | Như Williams %R | −0,65 | Williams %R = %K − 100: cùng một số. Không thêm |
| MACD histogram / giá | −0,001 | +0,025 (1,38) | −0,36 / −0,60 | Yếu, không đạt t ≥ 2. Không thêm |
| CMF 20 | −0,006 | −0,001 (0,06) | −0,49 / −0,53 | Không có tín hiệu. Không thêm |
| Giá / EMA20, giá / EMA50 | −0,022 / −0,037 | +0,016 / +0,010 | −0,69 / −0,93 | Trùng nhóm Hồi phục. Không thêm |
| OBV (độ dốc 20 phiên) | — | +0,006 (0,59) | −0,68 | Không có tín hiệu. Không thêm |
| ATR % | −0,051 (t −1,9) | −0,047 (−2,07) | +0,18 / −0,08 | Đúng chiều nhưng yếu hơn biến động riêng (16.2). Dùng biến động riêng thay cho ATR |
| GTGD TB20 (log) | −0,123 (t −4,9; 2/14 ngày dương) | −0,009 (−0,56) | +0,09 / −0,14 | Mạnh ở forward nhưng 2 năm không có, nên là hiện tượng của tháng 11–12/2026 (mã nhỏ chạy). Không thêm, theo dõi |
| GTGD phiên / TB20 | +0,001 | — | −0,08 | Không có tín hiệu |
| Vốn hóa (log) | Chưa đủ: trường có từ 22/12 | +0,016 (0,86) | −0,15 | Không thêm |
| Vòng quay (GTGD TB20 / vốn hóa) | Chưa đủ | −0,040 (−1,77) | +0,04 | Cùng hướng biến động thấp, yếu hơn |
| Room ngoại còn lại | Chưa đủ | Không có lịch sử | — | Theo dõi khi sổ có ≥ 30 ngày |
| E/P, B/P, doanh thu / vốn hóa | Chưa đủ | Không có lịch sử BCTC đủ dài (FHSC trả 5 quý) | — | P/E, P/B đã vào `fund_core` (ADR-026). Chưa kiểm được thêm |

### 16.2 Chưa có nhưng tính được từ dữ liệu đã thu

Backtest 2 năm, D+5. Nửa năm 2024H2 chỉ có 7 phiên nên không tính.

| Chỉ báo | IC5 (t) | 2025H1 | 2025H2 | 2026H1 | 2026H2 | Tương quan cụm Hồi phục |
|---|---|---|---|---|---|---|
| **Biến động riêng 60 phiên** (sau khi trừ VNINDEX) | **−0,067 (−3,54)** | +0,003 | −0,073 | −0,104 | −0,084 | −0,04 |
| Biến động tổng 60 phiên | −0,057 (−2,70) | +0,043 | −0,074 | −0,100 | −0,081 | — |
| Biến động 20 phiên | −0,045 (−2,22) | +0,038 | −0,051 | −0,086 | −0,072 | −0,16 |
| Lợi suất ngày cao nhất 20 phiên | −0,041 (−2,12) | +0,037 | −0,050 | −0,075 | −0,068 | −0,33 |
| Beta 60 phiên | −0,004 (−0,47) | +0,072 | −0,038 | +0,003 | −0,035 | +0,03 |
| Kém thanh khoản (Amihud 20) | −0,008 (−0,46) | −0,015 | −0,028 | +0,008 | +0,006 | +0,10 |
| Động lượng 60 / 120 phiên | −0,004 / −0,007 | | | | | −0,59 / −0,49 |
| Động lượng 12 tháng bỏ tháng gần nhất | −0,014 (−0,98) | −0,057 | +0,009 | −0,065 | +0,053 | −0,15 |
| Đảo chiều 5 phiên | +0,018 (0,75) | | | | | −0,64 |
| Thanh khoản 5 / 20 phiên | +0,015 (1,31) | | | | | −0,35 |
| *Tham chiếu: cụm Hồi phục đang có điểm* | *−0,011 (−0,39)* | −0,028 | +0,006 | +0,030 | −0,050 | — |

Biến động riêng 60 phiên là ứng viên duy nhất qua cả ba lớp kiểm:

1. **Mạnh và ổn định.** t −3,54 là số lớn nhất trong khoảng 25 chỉ báo đã thử, nên vẫn đạt khi tính rủi ro chọn trúng do may. D+10 còn mạnh hơn: −0,093 (t −3,70). Đúng chiều ở 3/4 nửa năm, riêng 2025H1 bằng 0.
2. **Thêm thông tin mới.** Gần như không trùng nhóm Hồi phục (−0,04).
3. **Có ích khi cộng vào điểm hiện tại.** Điểm cộng ±4, mốc 1,5% và 2,0%. Bảng dưới là IC5 của điểm trade trước → sau khi cộng:

   | Sổ | v4.17 | v4.18 | v4.19-shadow |
   |---|---|---|---|
   | SSI forward | 0,031 → 0,033 | 0,049 → 0,062 | −0,007 → −0,005 |
   | v4 cũ (7–11/2026, 34–39 ngày) | −0,036 → −0,021 | −0,113 → −0,091 | −0,005 → +0,009 |

   Ở v4.18, IC3 tăng từ 0,031 lên 0,042 và IC10 từ 0,125 lên 0,139.

Hai điểm cần dè chừng:
- Trong cùng ngành, hiệu ứng chỉ còn khoảng một nửa (IC5 −0,028, t −1,71).
- Chênh lệch lợi suất 5 phiên giữa nhóm ít biến động nhất và nhóm biến động mạnh nhất là +0,33% (t 1,61; 64% kỳ dương).

### 16.3 Chưa có và chưa tính được

Vẫn như §12.4 và §13.3: tường lệnh kiểu cũ, VNINDEX P/E–P/B theo phân vị. Các chỉ báo BCTC nhiều kỳ (biên lợi nhuận đổi theo quý, độ ổn định lợi nhuận) cần chuỗi dài hơn 5 quý mà FHSC trả về. Hiện là giả thuyết chưa kiểm chứng.

### 16.4 Phương án và lựa chọn

| Phương án | Lợi | Hại |
|---|---|---|
| A. Đưa thẳng biến động riêng vào điểm thật, cả hai engine | Có lợi ngay nếu hiệu ứng tiếp tục | Bằng chứng chủ yếu là backtest. Trùng chu kỳ với ADR-029 vừa đổi điểm. Phải sửa Gen 6 cùng lúc, hoặc parity lệch và cổng bỏ Gen 6 về 0 |
| **B. Chạy thử song song ở SSI, có điều kiện đưa vào (chọn)** | Không đổi điểm và khuyến nghị đang dùng. Dashboard đo IC điểm thật và điểm thử trên cùng mẫu. Không đụng Gen 6 hay cổng | Phải chờ khoảng 30 phiên (đến đầu tháng 2/2027) |
| C. Chỉ hiển thị | Đơn giản nhất | Không đo được giá trị khi cộng vào điểm |

Chọn B, ghi ở ADR-030:
- Code: `idiosyncratic_volatility` trong `scripts/ssi_raw_features.py`; `low_vol_points` và điểm thử trong `scripts/ssi_independent_pipeline.py`; `shadow_comparison` trong `scripts/forward_ic_snapshot.py`.
- Test: `tests/test_low_vol_shadow.py`, 13 test.
- Chạy lại release `20261222T143200Z-062ea9c3` bằng code mới:
  - 300/300 dòng giữ nguyên điểm, khuyến nghị, tín hiệu, nhân tố;
  - trường bằng chứng chỉ lệch ở mức số lẻ máy tính (≤ 1e-13) và nhãn phiên bản feature;
  - `idio_vol_60` trùng tuyệt đối với cách tính của backtest (lệch tối đa 0).
- Phân bố lượt 22/12: 48 mã +4, 32 mã 0, 20 mã −4. Khuyến nghị thử khác khuyến nghị thật ở 8 / 10 / 11 mã (v4.17 / v4.18 / v4.19).

### 16.5 Phát hiện kèm theo (chưa sửa)

Cụm Hồi phục (Williams %R, Bollinger, EMA200, sức mạnh tương đối 20 phiên, đáy 52 tuần) nặng nhất trong điểm trade, với trọng số 0,50 ở v4.18 và 0,27 ở v4.17. Nhưng cụm này gần như không dự báo được:
- IC5 forward của nhân tố Hồi phục +0,007 (21 ngày);
- cụm chỉ báo gốc qua 2 năm −0,011 (t −0,39).

Điểm trade v4.18 vẫn có IC dương nhờ Cơ bản (+0,049, t 2,9) và Tăng trưởng (+0,070). Việc xét lại trọng số Hồi phục là một thay đổi riêng (E9.26). Làm sau khi ADR-030 có kết luận, theo nguyên tắc mỗi chu kỳ một thay đổi.

### 16.6 Lượt production đầu tiên có điểm thử (n8n 23:30, release `20261222T163220Z-9e7a4d1d`)

| Kiểm | Kết quả |
|---|---|
| Trường mới | `idio_vol_60` có ở 300/300 dòng; 60 cặp lợi suất; tính đến 21/12 |
| Hợp đồng | `shadow_contract.production_effect` = false ở 300/300 dòng. `score_trade_lowvol` = `score_trade` + `low_vol_points` ở 300/300 dòng |
| Phân bậc | 48 mã +4, 32 mã 0, 20 mã −4, đúng như lần chạy thử |
| Khuyến nghị thử khác khuyến nghị thật | v4.17: 8 mã, v4.18: 10 mã, v4.19-shadow: 11 mã |
| Điểm thật | Không đổi (0/300 so với lượt `143200Z`); parity với Gen 6 bằng 0 |
| `ic.json` | Có mục `shadow`: 9 dòng (3 version × D+3/5/10), bắt đầu từ 22/12, 0 ngày có kết quả. Ngày đầu có kết quả D+3 là sau phiên 25/12 |
| Dashboard | Bản build có bảng chạy thử đã READY. Trang chỉ xem được sau khi đăng nhập: owner bật `require_login` từ 21/10, nên lần kiểm từ ngoài chỉ thấy trang đăng nhập. Hiển thị đã kiểm trên bản build local (§16.4) |
