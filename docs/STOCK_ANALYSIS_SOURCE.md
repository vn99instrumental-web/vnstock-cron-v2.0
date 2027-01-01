# Nguồn số kỹ thuật cho bài phân tích cổ phiếu: SSI

**Hiệu lực:** 30/12/2026 (ADR-075); mỗi mã một file nhỏ từ lượt 09:25 ngày 04/01/2027 (ADR-082).
**Dành cho:** trợ lý AI và người viết bài phân tích một mã cổ phiếu Việt Nam từ số của repo này. Quy ước này không đổi cách chấm điểm, lịch chạy hay dashboard.

## 1. Đoạn dán vào hướng dẫn của trợ lý

Chép nguyên đoạn dưới, dán vào phần hướng dẫn riêng (custom instructions, project instructions) của Claude, ChatGPT, Gemini hoặc bot khác. Ở đó đang có câu "dùng Gen6", "v6.4.18" hay đoạn cũ có `metadata.json` thì thay bằng đoạn này.

```text
Khi tôi hỏi về cổ phiếu Việt Nam, lấy số kỹ thuật từ bản chấm SSI của tôi:
https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/tickers/index.json

1. Mở link trên. File đó xếp hạng mọi mã tôi theo dõi, mỗi mã có sẵn link ở mục "url". Mã không có trong đó là mã tôi không theo dõi.
2. Hỏi về mã nào thì mở tiếp link của mã đó. Đọc mục "notes" trong file trước khi dùng số.
3. Nêu câu "status_text", điểm và khuyến nghị ở mục "primary", cùng 3–5 con số đáng chú ý ở mục "evidence". Chỉ nêu giá mua, cắt lỗ, chốt lời khi "primary" có mục "levels". Không tự tính lại điểm.
4. Không mở được link thì nói rõ, rồi nhắc tôi dán link đó vào khung chat. Đừng lấy số từ nguồn khác thay vào.
```

Đoạn này không phải sửa khi đổi bản chấm chính, thêm bản chấm hay thêm chỉ báo: nó chỉ có một địa chỉ và vài tên mục, còn cách đọc số nằm trong chính file. Có bài kiểm giữ cho địa chỉ và các tên mục đó luôn đúng (`tests/test_ssi_ticker_files.py`).

**Trợ lý nói không mở được link** thì dán link `index.json` vào khung chat cùng câu hỏi. Công cụ đọc web của Claude chỉ mở link có trong tin nhắn của người dùng hoặc trong trang vừa đọc, không mở link chỉ nằm ở phần hướng dẫn hệ thống hay link tự ghép ([tài liệu của Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool)). Vì vậy `index.json` ghi sẵn link đầy đủ của từng mã.

## 2. Hai loại file

Thư mục `output/serving/ssi/current/tickers/` trên nhánh `serving-ssi`, được ghi lại ở mỗi lượt chạy có chấm điểm.

| File | Cỡ | Có gì |
|---|---:|---|
| [`index.json`](https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/tickers/index.json) | 32.000 ký tự | Mọi mã đang theo dõi, xếp theo điểm của bản chính: ngành, khuyến nghị, điểm, độ tin cậy, giá, link tới file của mã |
| `<MÃ>.json`, ví dụ `VCB.json` | 16.000 ký tự | Một mã: bản chấm chính, các bản khác, điểm từng nhóm và từng chỉ báo, số đo, giá mua và cắt lỗ khi đang BUY, 10 phiên gần nhất |

Công cụ đọc web của trợ lý trả về khoảng 40.000 ký tự mỗi lần (đo 30/12/2026), nên mỗi file đọc một lần là đủ.

Các mục trong file của một mã:

| Mục | Ý nghĩa |
|---|---|
| `status`, `status_text` | Số tạm tính trong phiên, số đã chốt, hay mã chưa có số ở phiên này. `status_text` là câu nêu nguyên văn được |
| `primary` | Bản chấm chính, cũng là bản dashboard mở đầu tiên. Khuyến nghị lấy ở đây |
| `others` | Các bản tham khảo (`reference`) và bản chạy thử (`trial`) cùng lúc đó |
| `levels` trong từng bản | Giá mua, cắt lỗ, hai mức chốt lời. Chỉ có khi khuyến nghị là BUY hoặc STRONG BUY |
| `reliability` | Điểm đã xếp hạng cổ phiếu đúng tới đâu, và khuyến nghị ở giờ này hay giữ nguyên tới mức nào |
| `notes` | Đơn vị của từng loại số và các chỗ dễ hiểu sai. **Đọc trước khi trích số** |
| `evidence` | Số đo thật: giá, RSI, dòng tiền, nền tảng doanh nghiệp, kèm ngày của số |
| `recent` | 10 phiên gần nhất của bản chính và lời sau 5 phiên |

Số trong file chép nguyên từ sổ điểm, không tính lại gì. Mã đang được theo dõi mà chưa khớp lệnh trong phiên vẫn có file, ghi rõ số là của phiên trước.

## 3. Các bước cho một mã

1. **Mở `index.json`, rồi mở `url` của mã.** Không thấy mã trong `stocks` là repo không chấm mã này: nói rõ như vậy.
2. **Nêu `status_text`** để người đọc biết số của lúc nào. Ngày của số cũ hơn phiên gần nhất thì nói rõ.
3. **Lấy kết quả ở `primary`:** `score_trade`, `decision`, `confidence`, kèm `price` và `previous_close`. Lấy nguyên, không tính lại và không suy khuyến nghị từ điểm.
4. **Kiểm số có đủ không:** `signal_coverage` so với `signal_count`, tên chỉ báo thiếu ở `missing_signals`.
5. **Chọn 3–5 con số.** Xem nhóm cộng và trừ nhiều nhất trong `factor_contributions`, rồi trích số đo trong `evidence` theo bảng ở mục 4.
6. **Nêu mức giá** chỉ khi `primary` có `levels`. Mức giá trong `others` là của riêng bản đó, không ghép với điểm của bản chính.
7. **Nói đúng mức tin cậy** theo `reliability`.
8. **Tách bốn phần trong bài:** doanh nghiệp (báo cáo chính thức), định giá, tin tức và rủi ro (có ngày, có nguồn), tín hiệu SSI. Tín hiệu kỹ thuật không quyết định thay phân tích doanh nghiệp.

Không đọc được SSI thì ghi "Không đọc được số SSI hiện tại" và viết tiếp các phần còn lại. Không lấy Gen 6 hay số cũ thay vào, không tự tạo số kỹ thuật.

## 4. Nhóm điểm nào, trích số nào

Các nhóm của ba bản v4. Bản v5.0 có nhóm riêng: [V5_SCORING.md](V5_SCORING.md).

| Nhóm trong `factor_contributions` | Chỉ báo trong `signals` | Số đo nên trích trong `evidence` |
|---|---|---|
| `mean_reversion`: giá rơi quá đà | `willr_mr`, `bb_mr`, `overext_ema`, `rs_reversal`, `deep_dd` | `willr_14`, `bb_position`, `price_vs_ema200_pct`, `return_20d`, `vnindex_return_20d`, `low_52w` |
| `breakout`: xu hướng | `dist_52w`, `trend_st`; `vol_ratio_h` chỉ vào điểm nắm giữ `score_hold` | `high_52w`, `adx`, `supertrend`, `vol_ma_ratio` |
| `flow`: dòng tiền | `ff_net`, `of_phasefix`, `prop_5d`, `insider`, `depth_wall` | `foreign_net_5d`, `foreign_net_20d`, `of_vol_spike_pct`, `proprietary_net_5d`, `insider_90d_buy_count`, `insider_90d_sell_count` |
| `fundamental`: nền tảng | `fund_core`, `cf_core` | `ratio_roe`, `ratio_net_margin`, `ratio_debt_equity`, `cash_flow_quality` |
| `growth`: tăng trưởng | `growth_core` | `growth_revenue_yoy`, `growth_profit_yoy`, `growth_period` |
| `context`: thị trường chung | `mkt_context` | `vnindex_live_close`, `vnindex_return_20d` |

Đơn vị và các chỗ dễ hiểu sai nằm ở `notes` trong từng file, không chép lại ở đây. Hai điều `notes` không nhắc:

- `of_phasefix` và `vol_ratio_h` chỉ so khối lượng, không biết bên mua hay bên bán chủ động. Bán tháo mạnh cũng được cộng như mua mạnh.
- Có chia cổ tức, tách hoặc gộp cổ phiếu sau giờ chụp thì kiểm giá điều chỉnh trước khi dùng mức giá.

## 5. Khi cần nhiều hơn một file nhỏ

Cùng nhánh, thư mục `output/serving/ssi/current/`. Link tải thẳng: `https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/<file>`

| File | Cỡ | Nội dung |
|---|---:|---|
| `metadata.json` | 3 KB | Tên bản chính (`primary_version`), phiên của số, giờ tính xong, mã bản thu, số file từng mã đã ghi (`ticker_files`) |
| `today/<bản>.json` | 1,6 MB | Lượt mới nhất của mọi mã, kèm nguồn của từng số |
| `buy/<bản>.json` | 0,8 MB | Như trên, chỉ gồm mã BUY và STRONG BUY |
| `history/<bản>.json` | 1 MB | Giá, điểm, khuyến nghị của từng phiên và lời sau 3, 5, 10 phiên |
| `charts/<MÃ>.json` | 90 KB | Nến ngày của một mã. `series` là số từng phiên của lệnh đặt, khối ngoại, tự doanh, mua chủ động, các ngày có giao dịch nội bộ và lợi nhuận 5 quý; chỉ để xem, không phải điểm (ADR-078) |
| `ic.json` | 290 KB | Điểm đang xếp hạng cổ phiếu đúng tới đâu, và rổ mua giả lập sau phí |
| `intraday-stability.json` | 14 KB | Bao nhiêu khuyến nghị trong phiên còn giữ nguyên tới lúc chốt |

Sổ gốc từng phiên: `output/history/ssi-independent/predictions/YYYY-MM-DD.jsonl` trên nhánh `main`.

**Ba chỗ hay vấp với các file này:**

1. File trên 1 MB đọc qua GitHub API thì nội dung rỗng, chỉ có tên và cỡ. Dùng link tải thẳng.
2. Công cụ đọc web chỉ trả về một đoạn mỗi lần. Chưa đọc hết thì đừng kết luận "không có", và không lấy số từ đoạn tóm tắt tự động của công cụ.
3. Link tải thẳng có thể chậm tới 5 phút so với lượt vừa xong, và công cụ đọc web có thể trả bản lưu cũ hơn nữa. Luôn xem ngày giờ ghi trong file.

Đang mở repo thì lấy cả bộ về: `python3 -m scripts.serving_branch restore ssi`.

Không dùng các file nằm ngay trong `output/` trên `main` (`v2f_*.json`, `signals*.json`, `ranking*.json`, `trade_levels*.json`): đây là số cũ, mới nhất cũng chỉ tới 10/11/2026.

## 6. Khi được hỏi SSI và Gen 6 có khớp không

Gen 6 (nhánh `serving-gen6`) chạy song song để chủ dự án đối chiếu trên dashboard. Chỉ đọc khi được hỏi câu này.

- Mở <https://trading-snapshot-dl.vercel.app/api/dashboard-parity> (không cần đăng nhập), hoặc dòng cuối của `output/history/vnstock6/parity/gen6-ssi-parity.jsonl` trên `main`. `PASS` là 165 con số mỗi mã đều khớp ở cùng một lượt (ADR-072).
- Bản Gen 6 tương ứng ghi ở `reference_profile` của từng dòng trong `today/`, ví dụ `ssi-v4.19-shadow-independent` và `v6.4.19-shadow`. v5.0 không có bản đối ứng.
- Chỉ so hai dòng có cùng `raw_release_id`. Khác lượt là khác giờ số, không phải lệch.
- Gen 6 tính xong sau SSI khoảng 3 phút trong phiên và 13 phút ở lượt chốt.

## 7. Mẫu trình bày

| Mục | Nội dung bắt buộc |
|---|---|
| Tổng thể | TÍCH CỰC / THEO DÕI / THẬN TRỌNG, kèm hành động: MUA / CÂN NHẮC MUA / NẮM GIỮ / THEO DÕI / TRÁNH / GIẢM TỶ TRỌNG |
| Ngắn hạn, trung hạn | Phân tích riêng theo thời gian |
| Doanh nghiệp, định giá | Số mới nhất, có ngày và nguồn |
| **SSI, kỹ thuật tham khảo** | `status_text`, tên bản chấm, `score_trade`, `decision`, `confidence`, 3–5 số đo, phần còn thiếu |
| Tin tức, rủi ro | Sự kiện có ngày, tác động, điều kiện làm luận điểm hết đúng |

Kết luận phải có điều kiện. Doanh nghiệp và tín hiệu SSI ngược chiều thì nói thẳng là mâu thuẫn.
