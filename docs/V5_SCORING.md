# v5.0 chạy thử: công thức, bằng chứng và điều kiện lên bản chính

Cập nhật: 2026-12-25 · Quyết định: ADR-058 · Code: `scripts/ssi_v5_scoring.py` · Trọng số: `config/ssi_independent.json`

## Tóm tắt

- v5.0 là công thức mới: **10 chỉ báo trong 5 nhóm**, thay cho 17 chỉ báo trong 6 nhóm của v4.17–v4.19.
- Trên 501 phiên (12/2024–12/2026), điểm v5.0 xếp hạng cổ phiếu đúng hướng (IC 5 phiên **+0,092**, t = 7,2). Ba bản v4 gần như không xếp hạng được (−0,004 đến +0,004).
- Lợi thế nằm ở **STRONG BUY và 20% mã điểm cao nhất**. Rổ BUY thường chỉ nhỉnh hơn thị trường và chưa chắc chắn về thống kê ở mốc 5 phiên.
- Đây là số đo trên quá khứ. v5.0 chỉ được tính và đo mỗi lượt, không thay bản nào, cho tới khi có số forward và chủ dự án duyệt.

IC (Information Coefficient) là mức khớp giữa thứ hạng điểm hôm nay và thứ hạng lợi nhuận sau N phiên: dưới 0,02 gần như không dự báo, 0,05–0,10 là tốt (cùng thang với tab Chất lượng). t từ 2 trở lên là khó do may rủi.

## Cách chấm

1. Mỗi chỉ báo cho một số điểm, bằng 0 ở mức trung tính và kịch trần ở hai đầu.
2. Điểm nhóm = tổng điểm chia tổng điểm tối đa của các chỉ báo **có dữ liệu**. Thiếu dữ liệu thì bỏ ra, không tính là 0.
3. Điểm cuối = 100 × trung bình có trọng số của các nhóm, từ −100 đến +100.
4. Nhãn dùng ngưỡng chung: STRONG BUY ≥ 50, BUY ≥ 25, SELL < −10, STRONG SELL < −25.

| Nhóm (trọng số) | Chỉ báo | Điểm tối đa | 0 điểm tại | Kịch trần cộng | Kịch trần trừ |
|---|---|---:|---|---|---|
| Rủi ro thấp (25%) | Biến động riêng 60 phiên | ±4 | 1,7%/phiên | ≤ 1,1% | ≥ 2,3% |
| | Tỷ lệ phiên đứng giá, 252 phiên | ±4 | 8% | ≥ 12% | ≤ 4% |
| Định giá (25%) | Lợi nhuận trên giá (E/P, 4 quý) | ±5 | 7% (P/E 14,3) | ≥ 12% (P/E ≤ 8,3) | ≤ 2% (P/E ≥ 50) hoặc lỗ |
| | P/B | ±3 | 1,8 | ≤ 0,6 | ≥ 3,0 hoặc vốn chủ âm |
| Chất lượng xu hướng (20%) | ADX 14 | ±4 | 24 | ≥ 36 | ≤ 12 |
| | Choppiness 14 | ±2 | 48 | ≤ 38 | ≥ 58 |
| | Squeeze (Bollinger nằm trong Keltner) | −2 | không nén | — | đang nén |
| | R² đường thẳng 20 phiên | ±2 | 0,45 | ≥ 0,75 | ≤ 0,15 |
| Tăng trưởng lợi nhuận (15%) | LNST quý gần nhất so với cùng kỳ | ±5 | 0% | ≥ +25% | ≤ −25% |
| Vị trí giá 52 tuần (15%) | Vị trí trong biên 52 tuần | ±4 | 20–35% và 65–80% | ≥ 95%: +4; 80–95% và < 20%: +2 | 35–65%: −2 |

Nhóm Chất lượng xu hướng không phân biệt lên hay xuống: nó hỏi giá có đi thành xu hướng rõ, gọn hay không. Hướng nằm ở nhóm Vị trí giá.

Điểm TRADE và HOLD là một, vì trọng số tối ưu cho 5 phiên và 20 phiên gần như trùng nhau.

**Bốn phần ngoài nhóm của v4 không có trong v5.0.** Cột giữa là mức đổi của IC 5 phiên khi gỡ từng phần khỏi v4.17 / v4.18:

| Phần của v4 | Khi gỡ ra | Vì sao v5.0 không dùng |
|---|---:|---|
| Hệ số nhân theo trạng thái thị trường | +0,0013 / +0,0004 (t ≤ 0,7) | Không có tác dụng |
| Cờ khối ngoại trong phiên (±3) | +0,0015 / +0,0012 (t 2,7 / 2,5) | Kéo điểm xuống |
| Điểm thưởng đồng thuận (±5) | −0,0022 / −0,0016 (t −2,4 / −2,0) | Có giúp v4 một chút; thêm vào v5.0 thì kỳ kiểm chứng không tăng (−0,0002) |
| Áp lực mua trên sổ khớp lệnh (±4) | chưa đo được | Dữ liệu mới có từ 22/12/2026 |

## Vì sao chọn và bỏ từng chỉ báo

Đo bằng cách tính lại mọi chỉ báo cho 100 mã trên giá SSI và BCTC công bố trễ 45 ngày, chỉ dùng số đã có tại ngày chấm. Kỳ khám phá: trước 01/04/2026. Kỳ kiểm chứng: từ 01/04/2026.

**Được đưa vào** (IC toàn kỳ, trong ngoặc là IC kỳ kiểm chứng; dấu đã đổi theo chiều chấm điểm):

| Chỉ báo | IC 5 phiên | IC 20 phiên | Trong v4 |
|---|---:|---:|---|
| Biến động riêng 60 phiên | +0,066 (+0,098) | +0,123 (+0,171) | chỉ là điểm chạy thử (ADR-030) |
| Tỷ lệ phiên đứng giá | +0,062 (+0,070) | +0,116 (+0,120) | chưa có |
| P/B | +0,045 (0,000) | +0,076 (−0,026) | lẫn trong `fund_core` |
| ADX | +0,044 (+0,048) | +0,055 (+0,064) | chỉ là hệ số nhân của `trend_st` |
| E/P | +0,043 (+0,036) | +0,078 (+0,055) | lẫn trong `fund_core` dưới dạng P/E |
| LNST so với cùng kỳ | +0,025 (+0,016) | +0,033 (−0,004) | lẫn trong `growth_core` |
| Vị trí trong biên 52 tuần | +0,025 (−0,001) | +0,053 (+0,029) | tách thành `deep_dd` và `dist_52w` |
| Choppiness | +0,023 (+0,024) | +0,025 (+0,037) | chưa có |
| Squeeze | +0,022 (+0,015) | +0,041 (+0,020) | chưa có |
| R² đường thẳng | +0,020 (+0,031) | +0,059 (+0,074) | chưa có |

Ba chỉ báo **chưa được kỳ kiểm chứng xác nhận**: P/B, LNST so với cùng kỳ và Vị trí 52 tuần. Chúng được giữ với trọng số nhỏ hơn vì kỳ khám phá ủng hộ; đây là ba chỗ cần theo dõi trước tiên.

**Bị bỏ khỏi điểm.** Trong 14 chỉ báo v4 đo được, không chỉ báo nào có t từ 2 trở lên ở mốc 5 phiên:

| Chỉ báo v4 | IC 5 phiên (t) | Lý do |
|---|---:|---|
| Williams %R, Bollinger | −0,011 / −0,015 | Không dự báo sau 5 phiên; hai chỉ báo trùng nhau 0,67 |
| Bối cảnh thị trường | — | Mọi mã cùng một số nên không xếp hạng được. Nhãn regime cũng không báo trước VN-Index: 5 phiên sau nhãn UPTREND +0,71%, DOWNTREND +0,39%, SIDEWAYS −0,17% |
| Áp lực lệnh | −0,003 | Chỉ báo trước được 1 phiên (+0,021, t 3,5), từ 3 phiên thì mất |
| Khối ngoại ròng | −0,002 | Không khác 0 ở mọi mốc từ 1 đến 20 phiên (t từ −1,6 đến +0,3); thử thêm 20 cách tính khác cũng không cách nào dương có ý nghĩa |
| Khối lượng đột biến, dòng tiền doanh nghiệp | +0,004 / −0,003 | Không khác 0 |
| Độ giãn EMA200, sức mạnh tương đối đảo chiều | +0,003 / −0,005 | Không khác 0 |
| D/E, thanh toán hiện hành (trong `fund_core`) | −0,034 (−2,5) / −0,020 (−1,7) | Dấu đang chấm ngược với số đo |
| Giao dịch nội bộ | +0,0005 (0,0) | Đo được 237 phiên, không khác 0 |

**Chưa đủ dữ liệu để kết luận**, chỉ theo dõi: tự doanh 5 phiên (25 phiên) và tường thanh khoản (9–11 phiên). v4.17–4.19 vẫn ghi hai chỉ báo này vào sổ mỗi ngày.

## Kết quả so với v4 trên cùng dữ liệu

| | v5.0 | v4.17 | v4.18 | v4.19 |
|---|---:|---:|---:|---:|
| IC 5 phiên, 501 phiên (t) | **+0,092** (7,2) | −0,002 | −0,004 | +0,004 |
| IC 5 phiên, kỳ kiểm chứng | **+0,085** (4,7) | −0,024 | −0,026 | −0,010 |
| IC 20 phiên, 501 phiên (t) | **+0,156** (7,6) | +0,011 | +0,004 | +0,008 |
| Rổ BUY, lời ròng so với thị trường sau 5 phiên | +0,13% (t 1,5) | −0,33% | −0,44% | −0,05% |
| 20% điểm cao nhất, sau 5 phiên | **+0,36%** (t 3,8) | −0,28% | −0,40% | −0,23% |
| Riêng STRONG BUY, sau 5 phiên | **+0,56%** (t 3,3) | −0,52% (t −2,4) | −0,62% (t −3,1) | −0,37% (t −4,2) |
| Rổ BUY phải thay mỗi 5 phiên | 27% | 66% | 58% | 24% |

Lời ròng đã trừ 0,40% phí và thuế một vòng, theo đúng luật của sổ danh mục giấy (`config/paper_portfolio.json`).

- STRONG BUY (5,5% số lượt chấm, trung bình 6 mã): ròng +0,56% sau 5 phiên (t 3,3) và +2,72% sau 20 phiên (t 3,2). 58 phiên không có mã nào.
- IC dương ở cả 9 quý và ở 74,5% số phiên. Bỏ ngân hàng, bỏ chứng khoán, bỏ bất động sản, bỏ nhóm Vingroup hoặc chỉ so trong từng ngành thì IC toàn kỳ vẫn từ +0,075 trở lên. Riêng kỳ kiểm chứng thấp hơn: +0,055 khi so trong ngành, +0,052 khi bỏ ngân hàng.
- Đổi trọng số ngẫu nhiên 150 lần: 90% cho IC từ +0,060 đến +0,093. Kết quả không nằm ở việc chọn khéo trọng số.
- Nhóm Rủi ro thấp quan trọng nhất: bỏ nó ra thì IC kỳ kiểm chứng còn +0,044.

**v5.0 nghiêng mạnh về ngân hàng.** Ngân hàng là 18 trong 100 mã nhưng chiếm 49% rổ 20% điểm cao nhất và 62% số lượt STRONG BUY. Tách phần lời của rổ 20% ra:

| Cách so | Lời ròng sau 5 phiên | Riêng kỳ kiểm chứng |
|---|---:|---:|
| So với toàn thị trường (số chính thức) | +0,36% (t 3,8) | +0,46% (t 3,5) |
| Từng mã so với đúng ngành của nó | +0,17% (t 2,8) | +0,20% (t 2,2) |
| Bỏ hẳn ngân hàng, so với các mã còn lại | +0,50% (t 4,4) | +0,39% (t 2,5) |

Tính trước phí, khoảng 40% phần lời đến từ việc nghiêng ngành (0,45% còn 0,26%), phần còn lại là chọn đúng mã. Khi dùng điểm này để mua thật nên đặt trần tỷ trọng cho mỗi ngành.

## Đọc các con số này thế nào cho đúng

1. **Kỳ vọng thực tế thấp hơn.** Công thức được chọn sau khi đã nhìn cả hai kỳ. Khi lặp lại đúng quy trình chọn mà mỗi quý chỉ dùng số của quá khứ, IC 5 phiên là **+0,042 đến +0,057**. Hãy kỳ vọng khoảng +0,04 đến +0,06, không phải +0,09.
2. **Bài học của v4.19.** Trọng số v4.19 được chọn trên 21 phiên với IC +0,222 trong mẫu; đo trên 501 phiên chỉ còn +0,004.
3. **Thiên lệch sống sót.** Danh sách 100 mã là danh sách hiện nay; mã đã rớt khỏi danh sách không có trong mẫu.
4. **Lời tương đối, không phải lời tuyệt đối.** Trong kỳ kiểm chứng thị trường giảm 0,54% mỗi 5 phiên; rổ BUY v5.0 vẫn giảm 0,24%, nhóm 20% cao nhất đi ngang.
5. **v4 đo lại không trọn vẹn.** Tự doanh, giao dịch nội bộ và tường thanh khoản không có số lịch sử. Điểm dựng lại khớp sổ dự báo ở mức tương quan 0,92 (v4.17), 0,98 (v4.18) và 0,98 (v4.19).

## Chạy thử diễn ra thế nào

- Mỗi lượt, pipeline chấm v5.0 trên cùng dữ liệu với ba bản kia và ghi vào sổ dự báo với tên `ssi-v5.0-shadow-independent`.
- Web có thêm một cột, một bản trong ô chọn và nhãn "chạy thử". Danh sách, thứ tự và số đếm của tab Hôm nay mặc định vẫn chỉ theo các bản đang dùng.
- Muốn xem riêng mã v5.0 chọn: tab **Hôm nay**, ô "Theo … bản đang dùng", chọn "Theo SSI v5.0". Hoặc tab **Mua**, chọn bản SSI v5.0.
- Khi chọn v5.0, mọi tab chỉ hiện 10 chỉ báo và 5 nhóm của nó. Biểu đồ vẽ đỉnh và đáy 52 tuần, đường thẳng 20 phiên và vùng nén giá; không vẽ EMA, Supertrend hay Bollinger vì v5.0 không chấm chúng.
- Bốn chỉ báo mới (đứng giá, choppiness, squeeze, R²) khai báo `stage: shadow` trong `config/ssi_features.json` và chỉ v5.0 được chấm bằng chúng. Ba chỉ báo nữa (chạm sàn, Hurst, tỷ lệ phiên tăng) chỉ đo.
- v5.0 lỗi thì lượt chạy vẫn công bố ba bản kia và in cảnh báo.

## Điều kiện lên bản chính

Chủ dự án quyết định; hệ thống không tự đổi. Số đọc ở tab Chất lượng (IC). Đề xuất hai mốc:

| Mốc | Dùng để | Điều kiện |
|---|---|---|
| **30 phiên** có kết quả 5 phiên (ước tính 05/02/2027) | Dừng sớm | Dừng hoặc xem lại nếu IC 5 phiên âm **và** nhóm 20% điểm cao nhất lỗ sau phí |
| **100 phiên** (ước tính 14/05/2027) | Lên bản chính | Đủ cả ba: IC 5 phiên ≥ +0,02; IC cao hơn v4.19 trên cùng phiên; nhóm 20% điểm cao nhất lời sau phí |

Hai ngày trên là ước tính của hệ thống và chưa trừ nghỉ Tết, nên thực tế sẽ muộn hơn.

**Vì sao không lên bản chính ngay ở mốc 30 phiên.** Lấy 501 phiên đã đo, trượt từng cửa sổ và xem công thức nào qua được cả ba điều kiện:

| Công thức | 30 phiên | 60 phiên | 100 phiên |
|---|---:|---:|---:|
| Tốt ở mức kỳ vọng (IC thật +0,05) | 61% | 70% | **84%** |
| Vô dụng (IC thật bằng 0) | 27% | 16% | **6%** |
| v4.17 (đo được là không xếp hạng được) | 15% | 19% | 18% |
| v4.18 (đo được là không xếp hạng được) | 24% | 14% | 2% |

Ở mốc 30 phiên, một công thức vô dụng vẫn đỗ khoảng một phần tư số lần. Tỷ lệ ở mốc 100 phiên là ước lượng thô, vì 501 phiên chỉ chứa 5 cửa sổ 100 phiên không chồng nhau.

Lên bản chính là một thay đổi riêng, có ADR riêng: đổi `version`, bỏ `stage: shadow` của profile và đưa bốn chỉ báo mới thành trường production. Code chặn việc đặt một bản còn nhãn chạy thử làm bản chính.
