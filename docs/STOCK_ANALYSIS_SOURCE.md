# Nguồn số kỹ thuật cho bài phân tích cổ phiếu: SSI

**Hiệu lực:** 30/12/2026 (ADR-075). Thay quy ước Gen 6 ngày 17/11/2026.
**Dành cho:** trợ lý AI và người viết bài phân tích một mã cổ phiếu Việt Nam từ số của repo này. Quy ước này không đổi cách chấm điểm, lịch chạy hay dashboard.

## 1. Đọc bản nào

| Bản | Vai trò trong bài phân tích |
|---|---|
| **SSI**, nhánh `serving-ssi` | Nguồn duy nhất cho điểm, khuyến nghị, chỉ báo và mức giá |
| Gen 6, nhánh `serving-gen6` | Chạy song song để chủ dự án đối chiếu trên dashboard. Chỉ đọc khi được hỏi hai bản có khớp nhau không (mục 7) |
| File nằm ngay trong `output/` trên `main`: `v2f_*.json`, `signals*.json`, `ranking*.json`, `trade_levels*.json` | Không dùng. Đây là số cũ, mới nhất cũng chỉ tới 10/11/2026 |

- Không tự tính lại điểm. Không ghép điểm của bản chấm này với mức giá của bản khác.
- Không đọc được SSI thì ghi "Không đọc được số SSI hiện tại" và viết tiếp phần doanh nghiệp, định giá, tin tức. Không lấy Gen 6 hay số cũ thay vào, không tự tạo số kỹ thuật.

## 2. Bản chấm nào là chính

SSI chấm mỗi mã bằng nhiều bản. Bản chính là bản dashboard mở đầu tiên, tên nằm ở `primary_version` trong `metadata.json`. **Đọc lại tên này ở mỗi lần phân tích, không nhớ sẵn.**

Kiểm ngày 30/12/2026:

| Bản | Dùng thế nào |
|---|---|
| `ssi-v4.19-shadow-independent` | Bản chính. Chữ `shadow` là tên cũ còn giữ, không có nghĩa là bản thử |
| `ssi-v4.18-independent`, `ssi-v4.17-independent` | Tham khảo thêm, nêu rõ tên bản |
| `ssi-v5.0-shadow-independent` | Đang chạy thử từ 25/12/2026. Chỉ nêu khi được hỏi, kèm chữ "bản thử". Cách đọc: [V5_SCORING.md](V5_SCORING.md) |

Bản đang chạy thử luôn có tên trong `version_review.trials` của `ic.json`.

## 3. File cần đọc

Thư mục `output/serving/ssi/current/` trên nhánh `serving-ssi`, chỉ giữ lượt mới nhất.
Link tải thẳng: `https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/<file>`

| File | Cỡ | Nội dung |
|---|---:|---|
| `metadata.json` | 3 KB | Tên bản chính, phiên của số, giờ tính xong, mã bản thu |
| `today/<bản>.json` | 1,6 MB | Lượt mới nhất, mỗi mã một dòng, xếp A–Z: điểm, khuyến nghị, điểm từng chỉ báo, số đo |
| `buy/<bản>.json` | 0,8 MB | Như trên, chỉ gồm mã BUY và STRONG BUY |
| `history/<bản>.json` | 1 MB | Giá, điểm, khuyến nghị của từng phiên và lời sau 3, 5, 10 phiên |
| `charts/<MÃ>.json` | 90 KB | Nến ngày của một mã. `series` là số từng phiên của lệnh đặt, khối ngoại, tự doanh, mua chủ động, các ngày có giao dịch nội bộ và lợi nhuận 5 quý; chỉ để xem, không phải điểm (ADR-078) |
| `ic.json` | 290 KB | Điểm đang xếp hạng cổ phiếu đúng tới đâu, và rổ mua giả lập sau phí |
| `intraday-stability.json` | 14 KB | Bao nhiêu khuyến nghị trong phiên còn giữ nguyên tới lúc chốt |

Sổ gốc từng phiên: `output/history/ssi-independent/predictions/YYYY-MM-DD.jsonl` trên nhánh `main`.

**Ba chỗ hay vấp khi tải:**

1. **File trên 1 MB đọc qua GitHub API thì nội dung rỗng**, chỉ có tên và cỡ. `today/` và `history/` của bản chính đều nằm trong số này. Dùng link tải thẳng ở trên. Chỉ có API này thì `buy/<bản>.json` thường vẫn mở được: mã đang BUY có đủ số ở đó, mã khác thì nói là không đọc được.
2. **Công cụ đọc web của trợ lý AI thường chỉ trả về một đoạn mỗi lần.** Đo ngày 30/12/2026: khoảng 40.000 trên 1,59 triệu ký tự, tức 2–3 mã đầu bảng chữ cái. File xếp A–Z, mỗi mã khoảng 16.000 ký tự, nên đọc tiếp ở vị trí sau cho tới khi thấy đúng mã. Chưa đọc tới thì đừng kết luận "không có mã này", và không lấy số từ đoạn tóm tắt tự động của công cụ.
3. **Link tải thẳng có thể chậm tới 5 phút** so với lượt vừa xong.

Có máy lệnh thì lấy đúng một mã:

```bash
B=https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current
V=$(curl -s "$B/metadata.json" | jq -r .primary_version)
curl -s "$B/today/$V.json" | jq '.signals[] | select(.symbol == "VCB")'
```

Đang mở repo thì lấy cả bộ về: `python3 -m scripts.serving_branch restore ssi`.

## 4. Các bước cho một mã

1. **Mở `metadata.json`.** Ghi lại `primary_version`, `signal_date` và `source_provenance.raw_release_id`.
2. **Tìm mã trong `today/<bản chính>.json`.** Không có dòng nào thì có hai khả năng:
   - Mã chưa khớp lệnh nào trong phiên. Hay gặp ở lượt đầu ngày, ví dụ SJS lúc 09:35 ngày 30/12/2026. Lấy dòng mới nhất của mã trong `history/<bản chính>.json` và ghi rõ là số của phiên trước.
   - Mã không nằm trong danh sách 100 mã đang theo dõi (không có cả trong `history`). Nói rõ repo không chấm mã này.

   Không thấy mã trong `buy/` không có nghĩa là SELL hay NEUTRAL: file đó chỉ chứa mã đang BUY.
3. **Xem giờ của số.** `snap_time` là giờ thị trường lúc chụp. `collection_cadence` là `intraday` thì đây là số tạm tính: ghi "số lúc 09:35, còn có thể đổi tới khi chốt phiên". `daily` là số đã chốt phiên: lượt 18:30 ra trước, lượt 23:30 tính lại lần cuối. Tỷ lệ giữ nguyên tới lúc chốt nằm ở `versions.<bản>.slots.<giờ>.same_decision_rate` trong `intraday-stability.json`.
4. **Lấy kết quả:** `score_trade` (càng cao càng tốt), `decision`, `confidence`, `price`, `previous_close`. Khuyến nghị lấy nguyên từ `decision`, không tự suy từ điểm.
5. **Kiểm số có đủ không:** `signal_coverage` so với `signal_count`, tên chỉ báo thiếu ở `missing_signals`. Số nào cũ hơn phiên thì nêu ngày của nó: `foreign_as_of`, `proprietary_as_of`, `insider_as_of`, `fundamental_period`.
6. **Chọn 3–5 chỉ báo.** Xem nhóm cộng và trừ nhiều nhất trong `factor_contributions`, rồi trích số đo thật trong `indicator_evidence` theo bảng ở mục 5.
7. **Mức giá.** `entry`, `stop`, `tp1`, `tp2` trong `indicator_evidence` có ở **mọi** dòng, kể cả dòng SELL. Chỉ nêu khi `decision` là BUY hoặc STRONG BUY, lấy cùng dòng với điểm.
8. **Tách bốn phần trong bài:** doanh nghiệp (báo cáo chính thức), định giá, tin tức và rủi ro (có ngày, có nguồn), tín hiệu SSI. Tín hiệu kỹ thuật không quyết định thay phân tích doanh nghiệp.

## 5. Hiểu số cho đúng

Các nhóm của ba bản v4 (v5.0 có nhóm riêng, xem [V5_SCORING.md](V5_SCORING.md)):

| Nhóm trong `factor_contributions` | Chỉ báo trong `signals` | Số đo để trích trong `indicator_evidence` |
|---|---|---|
| `mean_reversion`: giá rơi quá đà | `willr_mr`, `bb_mr`, `overext_ema`, `rs_reversal`, `deep_dd` | `willr_14`, `bb_position`, `price_vs_ema200_pct`, `return_20d`, `vnindex_return_20d`, `low_52w` |
| `breakout`: xu hướng | `dist_52w`, `trend_st`; `vol_ratio_h` chỉ vào điểm nắm giữ `score_hold` | `high_52w`, `adx`, `supertrend`, `vol_ma_ratio` |
| `flow`: dòng tiền | `ff_net`, `of_phasefix`, `prop_5d`, `insider`, `depth_wall` | `foreign_net_5d`, `foreign_net_20d`, `of_vol_spike_pct`, `proprietary_net_5d`, `insider_90d_buy_count`, `insider_90d_sell_count` |
| `fundamental`: nền tảng | `fund_core`, `cf_core` | `ratio_roe`, `ratio_net_margin`, `ratio_debt_equity`, `cash_flow_quality` |
| `growth`: tăng trưởng | `growth_core` | `growth_revenue_yoy`, `growth_profit_yoy`, `growth_period` |
| `context`: thị trường chung | `mkt_context` | `vnindex_live_close`, `vnindex_return_20d` |

**Đơn vị:**

| Trường | Đơn vị | Ví dụ |
|---|---|---|
| `price`, `entry`, `stop`, `tp1`, `tp2`, `ema20`, `atr_14`, `high_52w` | Nghìn đồng một cổ phiếu | 44,25 là 44.250 đ |
| `eps_ttm`, `book_value_per_share` | Đồng một cổ phiếu | 4.986 |
| `foreign_net_*`, `proprietary_net_*`, `cash_flow_operating` | Đồng | 110.185.276.950 là 110 tỷ |
| `adtv_bil`, `adtv_20d_bil`, `market_cap_bil` | Tỷ đồng | 214 |
| `ratio_roe`, `ratio_net_margin`, `growth_*_yoy` | Số thập phân | 0,17 là 17% |
| Tên có `_pct`, `return_20d` | Đã là phần trăm | −20,67 là −20,67% |
| `position_52w` | 0 là đáy, 1 là đỉnh 52 tuần | 0,05 là sát đáy |
| `bb_position` | 0 là dải dưới, 1 là dải trên của Bollinger | 0,21 là gần dải dưới |

**Dễ hiểu sai:**

- `confidence` = HIGH là ít nhất 70% trọng số có số liệu và ít nhất nửa số nhóm cùng chiều. Đây không phải xác suất tăng giá.
- `regime` và `market_regime` là trạng thái chung của thị trường, giống nhau ở mọi mã.
- `of_phasefix` và `vol_ratio_h` chỉ so khối lượng, không biết bên mua hay bên bán chủ động. Bán tháo mạnh cũng được cộng như mua mạnh.
- Trong phiên, `vol_ma_ratio` và `adtv_bil` mới tính phần đã khớp, đừng so với cả ngày.
- `null` là thiếu số, không phải 0.
- Không trừ điểm của hai bản chấm cho nhau để nói mã tốt lên hay xấu đi.
- Có chia cổ tức, tách hoặc gộp cổ phiếu sau giờ chụp thì kiểm giá điều chỉnh trước khi dùng mức giá.

## 6. Nói thật về độ tin cậy của điểm

Mở `ic.json` và đọc hai chỗ, lọc theo tên bản chính:

- `metrics`, dòng `factor` = `score_trade`, `horizon` = 5: `ic` là mức khớp giữa thứ hạng điểm và thứ hạng lời sau 5 phiên, `days` là số phiên đã đo. Dưới 0,02 gần như không dự báo.
- `paper_portfolio.rows`, dòng `basket` = `buy`: `net_excess_pct` là rổ BUY hơn hay kém trung bình danh sách sau phí. `status` = `insufficient` là chưa đủ mẫu.

Kiểm ngày 30/12/2026: IC 5 phiên của bản chính là −0,006 trên 18 phiên, rổ BUY sau 5 phiên kém trung bình danh sách 0,52% sau phí, chưa đủ mẫu. Vì vậy điểm đang **mô tả** trạng thái kỹ thuật của mã, chưa chứng minh được là **dự báo** được giá. Bài phân tích phải viết đúng mức đó.

## 7. Khi được hỏi SSI và Gen 6 có khớp không

- Mở <https://trading-snapshot-dl.vercel.app/api/dashboard-parity> (không cần đăng nhập), hoặc dòng cuối của `output/history/vnstock6/parity/gen6-ssi-parity.jsonl` trên `main`. `PASS` là 165 con số mỗi mã đều khớp ở cùng một lượt (ADR-072).
- Bản Gen 6 tương ứng ghi ở `reference_profile` của từng dòng SSI, ví dụ `ssi-v4.19-shadow-independent` và `v6.4.19-shadow`. v5.0 không có bản đối ứng.
- Chỉ so hai dòng có cùng `raw_release_id`. Khác lượt là khác giờ số, không phải lệch.
- Gen 6 tính xong sau SSI khoảng 3 phút trong phiên và 13 phút ở lượt chốt.

## 8. Mẫu trình bày

| Mục | Nội dung bắt buộc |
|---|---|
| Tổng thể | TÍCH CỰC / THEO DÕI / THẬN TRỌNG, kèm hành động: MUA / CÂN NHẮC MUA / NẮM GIỮ / THEO DÕI / TRÁNH / GIẢM TỶ TRỌNG |
| Ngắn hạn, trung hạn | Phân tích riêng theo thời gian |
| Doanh nghiệp, định giá | Số mới nhất, có ngày và nguồn |
| **SSI, kỹ thuật tham khảo** | Tên bản chấm, ngày và giờ chụp, số chốt hay tạm tính, `score_trade`, `decision`, `confidence`, 3–5 chỉ báo, phần còn thiếu |
| Tin tức, rủi ro | Sự kiện có ngày, tác động, điều kiện làm luận điểm hết đúng |

Kết luận phải có điều kiện. Doanh nghiệp và tín hiệu SSI ngược chiều thì nói thẳng là mâu thuẫn.

## 9. Đoạn dán vào hướng dẫn của trợ lý

Dành cho phần "hướng dẫn riêng" của ChatGPT, Claude, Gemini hoặc bot khác. Nếu ở đó đang có câu "dùng Gen6" hay "v6.4.18" thì thay bằng đoạn này:

```text
Khi tôi hỏi về một mã cổ phiếu Việt Nam, lấy số kỹ thuật từ bản SSI của repo GitHub vn99instrumental-web/vnstock-cron-v2.0:
1. Mở https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/metadata.json, lấy primary_version và signal_date.
2. Mở file today/<primary_version>.json trong cùng thư mục, tìm dòng có symbol là mã tôi hỏi. File dài và xếp A–Z: công cụ chỉ trả về một đoạn thì đọc tiếp đoạn sau cho tới khi thấy mã, không lấy số từ phần tóm tắt. Nêu tên bản chấm, giờ chụp, điểm, khuyến nghị, độ tin cậy và 3–5 chỉ báo đáng chú ý. Không tự tính lại điểm.
3. collection_cadence là intraday thì ghi rõ "số trong phiên, còn có thể đổi".
4. Chỉ nêu giá mua, cắt lỗ, chốt lời khi khuyến nghị là BUY hoặc STRONG BUY.
5. Không dùng Gen 6 hay các file V4 cũ thay cho SSI. Không đọc được thì nói là không đọc được.
Quy trình đầy đủ: https://github.com/vn99instrumental-web/vnstock-cron-v2.0/blob/main/docs/STOCK_ANALYSIS_SOURCE.md
```
