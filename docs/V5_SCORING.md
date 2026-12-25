# v5.0 chạy thử: công thức, bằng chứng và điều kiện lên bản chính

Cập nhật: 2026-12-25 · Quyết định: ADR-058, ADR-059 · Code: `scripts/ssi_v5_scoring.py` · Trọng số: `config/ssi_independent.json`

## Tóm tắt

- v5.0 là công thức mới: **15 chỉ báo trong 7 nhóm**, thay cho 17 chỉ báo trong 6 nhóm của v4.17–v4.19. Bản đầu tiên ngày 25/12/2026 có 10 chỉ báo trong 5 nhóm; cùng ngày, ADR-059 thêm hai nhóm **Cung cầu đặt lệnh** và **Dòng tiền trong phiên** thẳng vào v5.0.
- Trên 501 phiên (12/2024–12/2026), điểm v5.0 xếp hạng cổ phiếu đúng hướng (IC 5 phiên **+0,104**, t = 7,9). Ba bản v4 gần như không xếp hạng được (−0,004 đến +0,004).
- Sau 5 phiên và sau phí, rổ BUY hơn thị trường 0,31% (t 3,1), 20% mã điểm cao nhất hơn 0,38% (t 4,3), riêng STRONG BUY hơn 0,73% (t 3,7).
- Dòng tiền trong phiên mới đo được 80 phiên. Nó giúp các lượt **trong phiên**; ở lượt chốt nó gần như không báo trước được gì, nên chỉ giữ 10% trọng số.
- Đây là số đo trên quá khứ. v5.0 chỉ được tính và đo mỗi lượt, không thay bản nào, cho tới khi có số forward và chủ dự án duyệt.

IC (Information Coefficient) là mức khớp giữa thứ hạng điểm hôm nay và thứ hạng lợi nhuận sau N phiên: dưới 0,02 gần như không dự báo, 0,05–0,10 là tốt (cùng thang với tab Chất lượng). t từ 2 trở lên là khó do may rủi.

## Cách chấm

1. Mỗi chỉ báo cho một số điểm, bằng 0 ở mức trung tính và kịch trần ở hai đầu.
2. Điểm nhóm = tổng điểm chia tổng điểm tối đa của các chỉ báo **có dữ liệu**. Thiếu dữ liệu thì bỏ ra, không tính là 0. Riêng nhóm Dòng tiền trong phiên phải có khối ngoại và thêm ít nhất một chỉ báo; không đủ thì bỏ cả nhóm.
3. Điểm cuối = 100 × trung bình có trọng số của các nhóm, từ −100 đến +100.
4. Nhãn dùng ngưỡng chung: STRONG BUY ≥ 50, BUY ≥ 25, SELL < −10, STRONG SELL < −25.

| Nhóm (trọng số) | Chỉ báo | Điểm tối đa | 0 điểm tại | Kịch trần cộng | Kịch trần trừ |
|---|---|---:|---|---|---|
| Rủi ro thấp (17,5%) | Biến động riêng 60 phiên | ±4 | 1,7%/phiên | ≤ 1,1% | ≥ 2,3% |
| | Tỷ lệ phiên đứng giá, 252 phiên | ±4 | 8% | ≥ 12% | ≤ 4% |
| Định giá (17,5%) | Lợi nhuận trên giá (E/P, 4 quý) | ±5 | 7% (P/E 14,3) | ≥ 12% (P/E ≤ 8,3) | ≤ 2% (P/E ≥ 50) hoặc lỗ |
| | P/B | ±3 | 1,8 | ≤ 0,6 | ≥ 3,0 hoặc vốn chủ âm |
| Chất lượng xu hướng (14%) | ADX 14 | ±4 | 24 | ≥ 36 | ≤ 12 |
| | Choppiness 14 | ±2 | 48 | ≤ 38 | ≥ 58 |
| | Squeeze (Bollinger nằm trong Keltner) | −2 | không nén | — | đang nén |
| | R² đường thẳng 20 phiên | ±2 | 0,45 | ≥ 0,75 | ≤ 0,15 |
| Tăng trưởng lợi nhuận (10,5%) | LNST quý gần nhất so với cùng kỳ | ±5 | 0% | ≥ +25% | ≤ −25% |
| Vị trí giá 52 tuần (10,5%) | Vị trí trong biên 52 tuần | ±4 | 20–35% và 65–80% | ≥ 95%: +4; 80–95% và < 20%: +2 | 35–65%: −2 |
| **Cung cầu đặt lệnh (20%)** | Cỡ lệnh đặt mua chia cỡ lệnh đặt bán, 10 phiên trước | ±5 | 0,78 lần | ≥ 1,05 lần | ≤ 0,58 lần |
| | Lượng đặt mua chia lượng khớp, 3 phiên trước | ±3 | 1,75 lần | ≥ 2,2 lần | ≤ 1,39 lần |
| **Dòng tiền trong phiên (10%)** | Khối ngoại mua ròng chia giá trị khớp của phiên | ±3 | 0% | ≥ +15% | ≤ −15% |
| | Phần mua chủ động trong khối lượng khớp chủ động | ±2 | 50% | ≥ 70% | ≤ 30% |
| | Bid/Ask: phần chờ mua ở ba mức giá tốt nhất mỗi bên | ±1 | 50% | ≥ 75% | ≤ 25% |

Nhóm Chất lượng xu hướng không phân biệt lên hay xuống: nó hỏi giá có đi thành xu hướng rõ, gọn hay không. Hướng nằm ở nhóm Vị trí giá.

**Cung cầu đặt lệnh** đọc mọi lệnh đặt của các phiên trước, kể cả lệnh chưa khớp. Nguồn chốt số này vào sáng hôm sau, nên nó giống nhau ở mọi lượt trong ngày. Lệnh mua thường nhỏ hơn lệnh bán, vì vậy mức trung tính là 0,78 lần chứ không phải 1.

**Dòng tiền trong phiên** đổi theo từng lượt. Lượt chốt ngày dùng khối ngoại và khớp lệnh của cả phiên, cộng bid/ask của lượt trong phiên gần nhất. Khi giao dịch thỏa thuận làm khối ngoại ròng lớn hơn cả giá trị khớp thì tỷ lệ không còn nghĩa, nhóm bị bỏ (ví dụ VIC ngày 25/12: bán ròng 464 tỷ, phiên khớp 262 tỷ).

Ở lượt 09:25, khớp chủ động có khi chưa tới nửa khối lượng, vì lệnh khớp lúc mở cửa (ATO) không có bên chủ động. Pipeline vẫn dùng chỉ báo mua chủ động: trên 75 lượt 09:xx, dùng hay bỏ nó ở các mã này cho IC như nhau (chênh dưới 0,007).

Điểm TRADE và HOLD là một, vì trọng số tối ưu cho 5 phiên và 20 phiên gần như trùng nhau.

### Đèn "Nhịp trong phiên"

Đèn là giá trị của nhóm Dòng tiền trong phiên, đọc riêng: **Thuận** từ +0,30, **Ngược** từ −0,30 trở xuống, còn lại là **Trung tính**. Nhãn BUY trả lời "có nên mua mã này không", đèn trả lời "lúc này bên mua đang mạnh hay yếu".

Trên 80 phiên, trong các mã đang BUY, mã có đèn Thuận hơn mã có đèn Ngược 0,36% sau 1 phiên (t 3,8) và 0,27% sau 5 phiên (t 1,2). Mức này thấp hơn phí một vòng 0,40%, nên đèn dùng để chọn lúc đặt lệnh, không đủ để tự mở lệnh.

### Phần ngoài nhóm của v4

**Hai phần không có trong v5.0.** Cột giữa là mức đổi của IC 5 phiên khi gỡ từng phần khỏi v4.17 / v4.18:

| Phần của v4 | Khi gỡ ra | Vì sao v5.0 không dùng |
|---|---:|---|
| Hệ số nhân theo trạng thái thị trường | +0,0013 / +0,0004 (t ≤ 0,7) | Không có tác dụng |
| Điểm thưởng đồng thuận (±5) | −0,0022 / −0,0016 (t −2,4 / −2,0) | Có giúp v4 một chút; thêm vào v5.0 thì kỳ kiểm chứng không tăng (−0,0002) |

**Hai phần được thay bằng nhóm Dòng tiền trong phiên:** cờ khối ngoại (±3) và áp lực mua trên sổ khớp lệnh (±4). Ở lượt chốt, cờ khối ngoại kéo điểm v4 xuống: gỡ ra thì IC tăng 0,0015 / 0,0012 (t 2,7 / 2,5). v5.0 giữ khối ngoại ở 5% điểm.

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
| Cỡ lệnh đặt mua / đặt bán | +0,063 (+0,068) | +0,075 (+0,037) | chưa có |
| Lượng đặt mua / lượng khớp | +0,034 (+0,037) | +0,063 (+0,063) | chưa có |

**Ba chỉ báo trong phiên** đo riêng trên số chụp trong phiên đã lưu từ 07/08 đến 24/12/2026 (tối đa 80 phiên, toàn bộ nằm trong kỳ kiểm chứng). Lợi nhuận tính từ giá lúc chụp; trong ngoặc là t:

| Chỉ báo | Lượt trong phiên: tới giá đóng cửa | 1 phiên | 5 phiên | 20 phiên | Lượt chốt: 1 phiên | 5 phiên |
|---|---:|---:|---:|---:|---:|---:|
| Khối ngoại | +0,077 (6,1) | +0,049 (4,7) | +0,022 (1,8) | +0,025 (2,1) | +0,002 (0,1) | −0,008 (−0,5) |
| Mua chủ động | +0,044 (4,7) | +0,037 (2,5) | +0,058 (3,1) | +0,052 (3,0) | −0,001 (0,0) | +0,048 (1,9) |
| Bid/Ask ba mức giá | +0,025 (4,5) | +0,019 (2,4) | −0,014 (−1,0) | −0,049 (−2,8) | +0,024 (1,9) | −0,005 (−0,3) |
| Cả nhóm, tỷ lệ 3-2-1 | +0,086 (7,3) | +0,054 (5,2) | +0,031 (2,1) | +0,028 (2,4) | +0,006 (0,4) | +0,004 (0,2) |

Đọc bảng này: thông tin trong phiên có giá trị khi quyết định **trong phiên**, và hết nhanh. Bid/Ask chỉ đúng tới phiên sau, về dài thì ngược dấu, nên chỉ nhận 1 trong 6 điểm của nhóm.

Ba chỉ báo **chưa được kỳ kiểm chứng xác nhận**: P/B, LNST so với cùng kỳ và Vị trí 52 tuần. Chúng được giữ với trọng số nhỏ hơn vì kỳ khám phá ủng hộ; đây là ba chỗ cần theo dõi trước tiên.

**Bị bỏ khỏi điểm.** Trong 14 chỉ báo v4 đo được, không chỉ báo nào có t từ 2 trở lên ở mốc 5 phiên:

| Chỉ báo v4 | IC 5 phiên (t) | Lý do |
|---|---:|---|
| Williams %R, Bollinger | −0,011 / −0,015 | Không dự báo sau 5 phiên; hai chỉ báo trùng nhau 0,67 |
| Bối cảnh thị trường | — | Mọi mã cùng một số nên không xếp hạng được. Nhãn regime cũng không báo trước VN-Index: 5 phiên sau nhãn UPTREND +0,71%, DOWNTREND +0,39%, SIDEWAYS −0,17% |
| Áp lực lệnh | −0,003 | Chỉ báo trước được 1 phiên (+0,021, t 3,5), từ 3 phiên thì mất |
| Khối ngoại ròng | −0,002 | Đo ở lượt chốt: không khác 0 ở mọi mốc từ 1 đến 20 phiên (t từ −1,6 đến +0,3); thử thêm 20 cách tính khác cũng vậy. Trong phiên thì có tác dụng, nên từ ADR-059 vào lại trong nhóm Dòng tiền trong phiên |
| Khối lượng đột biến, dòng tiền doanh nghiệp | +0,004 / −0,003 | Không khác 0 |
| Độ giãn EMA200, sức mạnh tương đối đảo chiều | +0,003 / −0,005 | Không khác 0 |
| D/E, thanh toán hiện hành (trong `fund_core`) | −0,034 (−2,5) / −0,020 (−1,7) | Dấu đang chấm ngược với số đo |
| Giao dịch nội bộ | +0,0005 (0,0) | Đo được 237 phiên, không khác 0 |

**Chưa đủ dữ liệu để kết luận**, chỉ theo dõi: tự doanh 5 phiên (25 phiên) và tường thanh khoản (9–11 phiên). v4.17–4.19 vẫn ghi hai chỉ báo này vào sổ mỗi ngày.

## Kết quả so với v4 trên cùng dữ liệu

| | v5.0 | v5.0 lúc đầu (10 chỉ báo) | v4.17 | v4.18 | v4.19 |
|---|---:|---:|---:|---:|---:|
| IC 5 phiên, 501 phiên (t) | **+0,104** (7,9) | +0,092 (7,2) | −0,002 | −0,004 | +0,004 |
| IC 5 phiên, kỳ kiểm chứng | **+0,100** (4,7) | +0,085 (4,7) | −0,024 | −0,026 | −0,010 |
| IC 20 phiên, 501 phiên (t) | **+0,172** (7,7) | +0,156 (7,6) | +0,011 | +0,004 | +0,008 |
| Rổ BUY, lời ròng so với thị trường sau 5 phiên | **+0,31%** (t 3,1) | +0,13% (t 1,5) | −0,33% | −0,44% | −0,05% |
| 20% điểm cao nhất, sau 5 phiên | **+0,38%** (t 4,3) | +0,36% (t 3,8) | −0,28% | −0,40% | −0,23% |
| Riêng STRONG BUY, sau 5 phiên | **+0,73%** (t 3,7) | +0,56% (t 3,3) | −0,52% (t −2,4) | −0,62% (t −3,1) | −0,37% (t −4,2) |
| Rổ BUY phải thay mỗi 5 phiên | 37% | 27% | 66% | 58% | 24% |

Lời ròng đã trừ 0,40% phí và thuế một vòng, theo đúng luật của sổ danh mục giấy (`config/paper_portfolio.json`). Bảng này đo lượt chốt. Nhóm Dòng tiền trong phiên chưa đủ hai năm số liệu nên không có trong cột v5.0; trọng số được chia lại cho sáu nhóm kia, đúng cách scorer xử lý khi thiếu dữ liệu.

**Phần dòng tiền trong phiên, đo trên 80 phiên 07/08–24/12/2026** (công thức 10 chỉ báo so với công thức 15 chỉ báo; t của phần chênh):

| | 10 chỉ báo | 15 chỉ báo | t |
|---|---:|---:|---:|
| Lượt trong phiên, IC tới giá đóng cửa | +0,054 | **+0,096** | 7,4 |
| Lượt trong phiên, IC 1 phiên | +0,050 | **+0,081** | 4,5 |
| Lượt trong phiên, IC 5 phiên | +0,081 | **+0,107** | 2,8 |
| Mua mã BUY trở lên ở lượt trong phiên, hơn trung bình sau 5 phiên, chưa trừ phí | +0,25% | **+0,62%** | 3,5 |
| Lượt chốt, IC 5 phiên | +0,066 | +0,082 | 1,5 |

- **Giá phải trả ở lượt chốt.** Trên hai năm, riêng phần khối ngoại làm IC 5 phiên của lượt chốt giảm 0,003 (t −3,6). Đổi lại, một công thức dùng cho mọi lượt nên điểm trong phiên và điểm chốt so được với nhau.
- **Vì sao 10% mà không cao hơn.** Từ 20% trở lên, xếp hạng 20 phiên bắt đầu xấu đi; ở 30% thì lượt chốt giảm 0,016 (t −2,4).
- STRONG BUY hiếm hơn: 4,1% số lượt chấm thay vì 5,5%, trung bình 5 mã, 86 phiên không có mã nào. Lời ròng +0,73% sau 5 phiên và +3,00% sau 20 phiên (t 3,3).
- Nhãn đổi nhiều hơn: 13,5% số mã đổi nhãn giữa hai phiên liền nhau, trước là 9,9%. Trong một phiên, riêng phần dòng tiền làm đổi nhãn 8% số mã giữa hai lượt.
- IC dương ở cả 9 quý và ở 76% số phiên. Bỏ ngân hàng, bỏ chứng khoán hoặc chỉ so trong từng ngành thì IC toàn kỳ vẫn từ +0,087 trở lên. Riêng kỳ kiểm chứng thấp hơn: +0,066 khi so trong ngành, +0,071 khi bỏ ngân hàng.
- Đổi trọng số ngẫu nhiên 150 lần: 90% cho IC từ +0,057 đến +0,103. Kết quả không nằm ở việc chọn khéo trọng số.
- Nhóm Rủi ro thấp quan trọng nhất: bỏ nó ra thì IC kỳ kiểm chứng còn +0,072. Bỏ nhóm Cung cầu đặt lệnh thì còn +0,085.

**v5.0 nghiêng mạnh về ngân hàng.** Ngân hàng là 18 trong 100 mã nhưng chiếm 45% rổ 20% điểm cao nhất và 65% số lượt STRONG BUY. Tách phần lời của rổ 20% ra:

| Cách so | Lời ròng sau 5 phiên | Riêng kỳ kiểm chứng |
|---|---:|---:|
| So với toàn thị trường (số chính thức) | +0,38% (t 4,3) | +0,53% (t 4,9) |
| Từng mã so với đúng ngành của nó | +0,21% (t 3,4) | +0,25% (t 3,0) |
| Bỏ hẳn ngân hàng, so với các mã còn lại | +0,52% (t 4,8) | +0,49% (t 3,6) |

Tính trước phí, khoảng một phần ba phần lời đến từ việc nghiêng ngành (0,50% còn 0,33%), phần còn lại là chọn đúng mã. Khi dùng điểm này để mua thật nên đặt trần tỷ trọng cho mỗi ngành.

## Đọc các con số này thế nào cho đúng

1. **Kỳ vọng thực tế thấp hơn.** Công thức được chọn sau khi đã nhìn cả hai kỳ. Với mười chỉ báo đầu, lặp lại đúng quy trình chọn mà mỗi quý chỉ dùng số của quá khứ thì IC 5 phiên là **+0,042 đến +0,057**. Hai chỉ báo đặt lệnh cũng được chọn sau khi đã nhìn kỳ kiểm chứng, nên phần tăng thêm 0,012 chưa chắc giữ được. Hãy kỳ vọng khoảng +0,04 đến +0,06, không phải +0,10.
2. **Bài học của v4.19.** Trọng số v4.19 được chọn trên 21 phiên với IC +0,222 trong mẫu; đo trên 501 phiên chỉ còn +0,004.
3. **Thiên lệch sống sót.** Danh sách 100 mã là danh sách hiện nay; mã đã rớt khỏi danh sách không có trong mẫu.
4. **Lời tương đối, không phải lời tuyệt đối.** Trong kỳ kiểm chứng thị trường giảm 0,54% mỗi 5 phiên; rổ BUY v5.0 đi ngang, nhóm 20% cao nhất chỉ tăng 0,10%.
5. **Dòng tiền trong phiên mới có 80 phiên**, đều nằm trong một giai đoạn thị trường. Đây là phần cần theo dõi trước tiên khi có số forward.
6. **v4 đo lại không trọn vẹn.** Tự doanh, giao dịch nội bộ và tường thanh khoản không có số lịch sử. Điểm dựng lại khớp sổ dự báo ở mức tương quan 0,92 (v4.17), 0,98 (v4.18) và 0,98 (v4.19).

## Chạy thử diễn ra thế nào

- Mỗi lượt, pipeline chấm v5.0 trên cùng dữ liệu với ba bản kia và ghi vào sổ dự báo với tên `ssi-v5.0-shadow-independent`.
- Web có thêm một cột, một bản trong ô chọn và nhãn "chạy thử". Danh sách, thứ tự và số đếm của tab Hôm nay mặc định vẫn chỉ theo các bản đang dùng.
- Muốn xem riêng mã v5.0 chọn: tab **Hôm nay**, ô "Theo … bản đang dùng", chọn "Theo SSI v5.0". Hoặc tab **Mua**, chọn bản SSI v5.0.
- Khi chọn v5.0, mọi tab chỉ hiện 15 chỉ báo và 7 nhóm của nó. Đèn "Nhịp trong phiên" nằm cạnh nhãn BUY ở tab Hôm nay, tab Mua và trang chi tiết; tab Mua sắp xếp được theo đèn này. Biểu đồ vẽ đỉnh và đáy 52 tuần, đường thẳng 20 phiên và vùng nén giá; không vẽ EMA, Supertrend hay Bollinger vì v5.0 không chấm chúng.
- Chỉ dòng chấm theo 15 chỉ báo mới được tính vào số forward. Dòng nào còn chấm theo 10 chỉ báo thì giữ nguyên trong sổ, mở ra vẫn hiện đúng 5 nhóm của lúc đó.
- Bốn chỉ báo lấy từ thư viện (đứng giá, choppiness, squeeze, R²) khai báo `stage: shadow` trong `config/ssi_features.json` và chỉ v5.0 được chấm bằng chúng. Ba chỉ báo nữa (chạm sàn, Hurst, tỷ lệ phiên tăng) chỉ đo.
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

Lên bản chính là một thay đổi riêng, có ADR riêng: đổi `version`, bỏ `stage: shadow` của profile và đưa bốn chỉ báo lấy từ thư viện thành trường production. Code chặn việc đặt một bản còn nhãn chạy thử làm bản chính.
