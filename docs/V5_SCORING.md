# v5.0 chạy thử: công thức, bằng chứng và điều kiện lên bản chính

Cập nhật: 2026-12-26 · Quyết định: ADR-058, ADR-059, ADR-060, ADR-063 · Code: `scripts/ssi_v5_scoring.py` · Trọng số và kế hoạch mua: `config/ssi_independent.json`

## Tóm tắt

- v5.0 chấm **19 chỉ báo trong 10 nhóm**. ADR-060 đưa ba nhóm vào lại với công thức mới: **Rơi sâu, chờ bật lại**, **Chất lượng doanh nghiệp** và **Tự doanh**.
- Rơi sâu chỉ vào điểm khi VN-Index đã thấp hơn đỉnh 60 phiên từ 5%, và chiếm nhiều nhất 20% điểm. Lúc thị trường bình thường nó xếp hạng ngược, nên khi đó trọng số là 0.
- Trên 501 phiên (12/2024–12/2026), IC 5 phiên là **+0,117** (t 9,9). Bản 15 chỉ báo được +0,104; ba bản v4 từ −0,004 đến +0,004.
- Sau 5 phiên và sau phí, rổ BUY hơn thị trường 0,40% (t 4,1), 20% mã điểm cao nhất hơn 0,47% (t 5,4), riêng STRONG BUY hơn 0,89% (t 3,7).
- v5.0 có **giá mua, cắt lỗ và chốt lời riêng**. Trước đó cả bốn bản đều chép giá thị trường làm giá mua.
- Đây là số đo trên quá khứ. v5.0 chỉ được tính và đo mỗi lượt, không thay bản nào, cho tới khi có số forward và chủ dự án duyệt.

IC (Information Coefficient) là mức khớp giữa thứ hạng điểm hôm nay và thứ hạng lợi nhuận sau N phiên: dưới 0,02 gần như không dự báo, 0,05–0,10 là tốt (cùng thang với tab Chất lượng). t từ 2 trở lên là khó do may rủi. ATR là biên dao động trung bình một phiên, tính trên 14 phiên.

## Cách chấm

1. Mỗi chỉ báo cho một số điểm, bằng 0 ở mức trung tính và kịch trần ở hai đầu.
2. Điểm nhóm = tổng điểm chia tổng điểm tối đa của các chỉ báo **có dữ liệu**. Thiếu dữ liệu thì bỏ ra, không tính là 0. Riêng nhóm Dòng tiền trong phiên phải có khối ngoại và thêm ít nhất một chỉ báo; không đủ thì bỏ cả nhóm.
3. Điểm nền = 100 × trung bình có trọng số của chín nhóm đầu.
4. Điểm cuối = (1 − w) × điểm nền + 100 × w × nhóm Rơi sâu, từ −100 đến +100. Phần w bằng 0 khi VN-Index thấp hơn đỉnh 60 phiên dưới 5%, tăng đều tới 20% khi thấp hơn từ 10%. Mức rơi đọc từ giá đóng cửa phiên trước nên giống nhau ở mọi lượt trong ngày.
5. Nhãn dùng ngưỡng chung: STRONG BUY ≥ 50, BUY ≥ 25, SELL < −10, STRONG SELL < −25.

| Nhóm (trọng số) | Chỉ báo | Điểm tối đa | 0 điểm tại | Kịch trần cộng | Kịch trần trừ |
|---|---|---:|---|---|---|
| Rủi ro thấp (16%) | Biến động riêng 60 phiên | ±4 | 1,7%/phiên | ≤ 1,1% | ≥ 2,3% |
| | Tỷ lệ phiên đứng giá, 252 phiên | ±4 | 8% | ≥ 12% | ≤ 4% |
| Định giá (16%) | Lợi nhuận trên giá (E/P, 4 quý) | ±5 | 7% (P/E 14,3) | ≥ 12% (P/E ≤ 8,3) | ≤ 2% (P/E ≥ 50) hoặc lỗ |
| | P/B | ±3 | 1,8 | ≤ 0,6 | ≥ 3,0 hoặc vốn chủ âm |
| Chất lượng xu hướng (13%) | ADX 14 | ±4 | 24 | ≥ 36 | ≤ 12 |
| | Choppiness 14 | ±2 | 48 | ≤ 38 | ≥ 58 |
| | Squeeze (Bollinger nằm trong Keltner) | −2 | không nén | — | đang nén |
| | R² đường thẳng 20 phiên | ±2 | 0,45 | ≥ 0,75 | ≤ 0,15 |
| Tăng trưởng lợi nhuận (9%) | LNST quý gần nhất so với cùng kỳ | ±5 | 0% | ≥ +25% | ≤ −25% |
| **Chất lượng doanh nghiệp (5%)** | Thứ hạng trong nhóm cùng ngành | ±4 | giữa nhóm | đứng đầu | đứng cuối |
| Vị trí giá 52 tuần (9%) | Vị trí trong biên 52 tuần | ±4 | 20–35% và 65–80% | ≥ 95%: +4; 80–95% và < 20%: +2 | 35–65%: −2 |
| Cung cầu đặt lệnh (18%) | Cỡ lệnh đặt mua chia cỡ lệnh đặt bán, 10 phiên trước | ±5 | 0,78 lần | ≥ 1,05 lần | ≤ 0,58 lần |
| | Lượng đặt mua (gồm cả thỏa thuận) chia lượng khớp trên sàn, 3 phiên trước | ±3 | 1,75 lần | ≥ 2,2 lần | ≤ 1,39 lần |
| **Tự doanh (5%)** | Tự doanh mua bán ròng, 5 phiên | ±3 | trong ±0,5 tỷ | > 5 tỷ, 20 phiên cũng mua ròng và mua nhiều hơn 5 phiên trước đó | ≤ −5 tỷ |
| Dòng tiền trong phiên (9%) | Khối ngoại mua ròng chia giá trị khớp của phiên | ±3 | 0% | ≥ +15% | ≤ −15% |
| | Phần mua chủ động trong khối lượng khớp chủ động | ±2 | 50% | ≥ 70% | ≤ 30% |
| | Bid/Ask: phần chờ mua ở ba mức giá tốt nhất mỗi bên | ±1 | 50% | ≥ 75% | ≤ 25% |
| **Rơi sâu, chờ bật lại (0–20%)** | Lợi nhuận 60 phiên so với trung bình các mã | ±3 | bằng trung bình | kém 15 điểm % | hơn 15 điểm % |
| | Khoảng cách tới đỉnh 60 phiên so với trung bình các mã | ±3 | bằng trung bình | xa đỉnh hơn 12 điểm % | gần đỉnh hơn 12 điểm % |

Khi Rơi sâu chiếm 20%, chín nhóm kia cùng nhân với 0,8: Cung cầu đặt lệnh từ 18% còn 14,4%, Rủi ro thấp và Định giá từ 16% còn 12,8%. Mỗi dòng dữ liệu mang sẵn phần của từng nhóm trong điểm (`factor_shares`); web đọc số này, không tự tính.

**Phần trong điểm khác phần quyết định thứ hạng.** Khi chiếm đủ 20% điểm, Rơi sâu quyết định trung bình 28% chênh lệch điểm giữa các mã (34 phiên trên quá khứ, từ 19% đến 39%). Lượt chốt 25/12/2026 là 42%, cao hơn mọi phiên đã đo. Các số IC trong tài liệu này đã tính cả việc đó; E15.10 theo dõi tiếp trên số forward. Để so sánh, trên 21 phiên từ 27/11 đến 25/12/2026, nhóm Hồi về trung bình của v4.18 khai 50% nhưng quyết định 84%, nhóm Tăng trưởng của v4.19 khai 35% cũng quyết định 84%.

Nhóm Chất lượng xu hướng không phân biệt lên hay xuống: nó hỏi giá có đi thành xu hướng rõ, gọn hay không. Hướng nằm ở nhóm Vị trí giá.

**Cung cầu đặt lệnh** đọc mọi lệnh đặt của các phiên trước, kể cả lệnh chưa khớp. Nguồn chốt số này vào sáng hôm sau, nên nó giống nhau ở mọi lượt trong ngày. Lệnh mua thường nhỏ hơn lệnh bán, vì vậy mức trung tính là 0,78 lần chứ không phải 1.

**Số đặt mua gồm cả giao dịch thỏa thuận, số khớp thì không.** SSI cộng khối lượng thỏa thuận vào lượng đặt mua và đặt bán. Nguồn ghi riêng số thỏa thuận từ 02/11/2026; từ đó tới 24/12/2026 có 1.502 lượt mã–phiên có thỏa thuận và cả 1.502 đều như vậy. Vì thế mã vừa có thỏa thuận lớn cũng được cộng hết ở Lượng đặt mua, dù lệnh mua trên sàn không nhiều:

- SJS ngày 23/12/2026 đặt mua 1.366.760 cổ phiếu, trong đó 1.340.000 là thỏa thuận, khớp trên sàn 13.400. Tỷ lệ 3 phiên thành 214 lần; bỏ thỏa thuận ra còn 2,2 lần.
- Tỷ lệ từ 5 lần trở lên hầu hết là do thỏa thuận: ở 191 trong 194 lượt (05/11–24/12/2026), thỏa thuận chiếm hơn nửa phần vượt mức trung tính 1,75 lần.
- Chấm thử lượt chốt 25/12/2026 khi trừ thỏa thuận: số mã được cộng hết giảm từ 28 còn 11, 10 mã đổi nhãn.

Công thức vẫn giữ nguyên (ADR-063), vì trừ thỏa thuận ra thì xếp hạng kém đi: IC 5 phiên giảm 0,001 trên 501 phiên (t −1,5) và giảm 0,004 từ 04/2026 (t −2,4). Trước 02/11/2026, phép đo này phải ước lượng số thỏa thuận từ lệnh đặt hai bên.

**Dòng tiền trong phiên** đổi theo từng lượt. Lượt chốt ngày dùng khối ngoại và khớp lệnh của cả phiên, cộng bid/ask của lượt trong phiên gần nhất. Khi giao dịch thỏa thuận làm khối ngoại ròng lớn hơn cả giá trị khớp thì tỷ lệ không còn nghĩa, nhóm bị bỏ (ví dụ VIC ngày 25/12: bán ròng 464 tỷ, phiên khớp 262 tỷ).

Ở lượt 09:25, khớp chủ động có khi chưa tới nửa khối lượng, vì lệnh khớp lúc mở cửa (ATO) không có bên chủ động. Pipeline vẫn dùng chỉ báo mua chủ động: trên 75 lượt 09:xx, dùng hay bỏ nó ở các mã này cho IC như nhau (chênh dưới 0,007).

**Chất lượng doanh nghiệp** so công ty với các công ty cùng ngành, bằng tỷ số hợp với ngành đó. 100 mã chia thành 9 nhóm ngành (ngân hàng 18 mã, bất động sản 17, tài chính khác 14, thực phẩm 12, năng lượng và tiện ích 11, xây dựng 9, nguyên vật liệu 7, vận tải 5, còn lại 7):

- Ngân hàng: biên lãi thuần (NIM), cao là tốt.
- Chứng khoán, bảo hiểm, tài chính cá nhân: ROE, cao là tốt.
- Các ngành khác: trung bình thứ hạng của số ngày thu tiền khách hàng và chu kỳ tiền mặt, ngắn là tốt. Thiếu cả hai thì dùng ROE.
- Nhóm phải có ít nhất 4 công ty có số thì mới xếp hạng.

**Tự doanh** dùng đúng bậc thang của v4. Nguồn công bố vào sáng hôm sau, có khi chậm thêm một ngày. Số cũ quá 3 phiên thì bỏ khỏi điểm.

Điểm TRADE và HOLD là một, vì trọng số tối ưu cho 5 phiên và 20 phiên gần như trùng nhau.

### Hai đèn cạnh nhãn

| Đèn | Đọc nhóm | Thuận | Ngược |
|---|---|---|---|
| Nhịp trong phiên | Dòng tiền trong phiên | từ +0,30 | từ −0,30 trở xuống |
| Tự doanh | Tự doanh | mua ròng trên 0,5 tỷ | bán ròng từ 0,5 tỷ |

Còn lại là Trung tính. Nhãn BUY trả lời "có nên mua mã này không", đèn cho biết từng bên đang mua hay bán.

Trên 80 phiên, trong các mã đang BUY của bản 15 chỉ báo, mã có đèn Nhịp trong phiên Thuận hơn mã có đèn Ngược 0,36% sau 1 phiên (t 3,8) và 0,27% sau 5 phiên (t 1,2). Mức này thấp hơn phí một vòng 0,40%, nên đèn dùng để chọn lúc đặt lệnh, không đủ để tự mở lệnh. Đèn Tự doanh mới có 89 phiên số liệu, chưa đủ để kết luận.

### Phần ngoài nhóm của v4

**Hai phần không có trong v5.0.** Cột giữa là mức đổi của IC 5 phiên khi gỡ từng phần khỏi v4.17 / v4.18:

| Phần của v4 | Khi gỡ ra | Vì sao v5.0 không dùng |
|---|---:|---|
| Hệ số nhân theo trạng thái thị trường | +0,0013 / +0,0004 (t ≤ 0,7) | Không có tác dụng |
| Điểm thưởng đồng thuận (±5) | −0,0022 / −0,0016 (t −2,4 / −2,0) | Có giúp v4 một chút; thêm vào v5.0 thì kỳ kiểm chứng không tăng (−0,0002) |

**Hai phần được thay bằng nhóm Dòng tiền trong phiên:** cờ khối ngoại (±3) và áp lực mua trên sổ khớp lệnh (±4). Ở lượt chốt, cờ khối ngoại kéo điểm v4 xuống: gỡ ra thì IC tăng 0,0015 / 0,0012 (t 2,7 / 2,5). v5.0 giữ khối ngoại ở 4,5% điểm.

## Ba nhóm vào lại ở ADR-060

**Vì sao lúc đầu bị bỏ.** Lần chọn đầu tiên lấy trung bình của mọi phiên, nên không thấy Rơi sâu có hai mặt trái ngược nhau. Số dưới đây đo riêng từng nhóm; số phiên trong ngoặc là số phiên đã có kết quả 5 phiên:

| Nhóm | Phiên được tính | IC 5 phiên | IC 20 phiên |
|---|---|---:|---:|
| Rơi sâu | VN-Index thấp hơn đỉnh từ 8% (83 phiên) | **+0,158** (t 3,5) | **+0,239** (t 4,3) |
| Rơi sâu | VN-Index thấp hơn đỉnh dưới 5% (323 phiên) | −0,059 (t −2,2) | −0,035 (t −1,1) |
| Rơi sâu | mọi phiên (501 phiên) | −0,014 (t −0,6) | +0,005 (t 0,1) |
| Chất lượng doanh nghiệp | mọi phiên | +0,014 (t 1,2) | +0,031 (t 1,1) |
| Tự doanh | 89 phiên có số ghi thật | +0,047 (t 1,6) | −0,010 (t −0,4) |

**Thêm từng nhóm vào điểm thì được gì.** So công thức đủ mười nhóm với chính nó khi thiếu một nhóm:

| Nhóm thêm vào | IC 5 phiên | IC 10 phiên | IC 20 phiên |
|---|---:|---:|---:|
| Rơi sâu, mọi phiên | +0,013 (t 2,2) | +0,016 (t 1,9) | +0,015 (t 1,6) |
| Rơi sâu, riêng 183 phiên nó có trọng số | +0,036 (t 2,5) | +0,046 (t 2,4) | +0,046 (t 2,4) |
| Chất lượng doanh nghiệp | 0,000 (t −0,2) | 0,000 (t 0,0) | 0,000 (t 0,0) |
| Tự doanh, 89 phiên có số | +0,004 (t 0,9) | +0,002 (t 0,3) | −0,003 (t −0,9) |

**Vì sao Chất lượng và Tự doanh chỉ 5%.** Ở mức này chúng có mặt trong điểm mà không làm xếp hạng xấu đi. Đưa Rơi sâu và Chất lượng vào với trọng số cố định của v4.17 (22% và 18%) thì IC 5 phiên mất khoảng một phần tư (từ 0,106 còn 0,080 trên mẫu của phép đo đó).

**Vì sao đổi công thức của Rơi sâu.** Nhóm Hồi về trung bình của v4.17 cũng đúng khi thị trường rơi từ 8% (IC 5 phiên +0,109, t 3,0) và sai lúc bình thường (−0,031). Hai thước đo 60 phiên tốt hơn cả năm chỉ báo của nhóm đó.

**Vì sao đổi công thức của Chất lượng.** ROE so trên mọi ngành cho IC âm (−0,009 sau 5 phiên, −0,012 sau 20 phiên). So trong cùng ngành, theo tỷ số của từng ngành, thì dương.

**Rơi sâu chỉ có ích khi thị trường bật lại thật.** Trong các phiên nhóm này có trọng số: nếu VN-Index lên trong 5 phiên sau đó, IC tăng thêm 0,061 (t 3,1; 113 phiên); nếu xuống thì −0,009 (t −0,7; 65 phiên). Từng đợt rơi:

| Đợt | Sâu nhất | Phiên có trọng số | IC 5 phiên tăng thêm |
|---|---:|---:|---:|
| 04/04–12/05/2025 | −18,1% | 22 | +0,027 |
| 21/10–26/11/2025 | −10,5% | 23 | +0,012 |
| 15/12–19/12/2025 | −6,8% | 4 | +0,015 |
| 29/01–12/02/2026 | −7,8% | 8 | 0,000 |
| 09/03–16/04/2026 | −16,4% | 29 | **+0,110** |
| 03/06–22/06/2026 | −7,1% | 12 | −0,005 |
| 13/07–24/08/2026 | −13,5% | 31 | **+0,070** |
| 02/10–24/12/2026 (đang diễn ra) | −12,1% | 54 | +0,002 |

Khoảng 85% lợi ích đến từ hai đợt (in đậm). Đợt hiện tại nhóm này gần như chưa giúp gì: trong các phiên của đợt, VN-Index giảm thêm trung bình 0,6% sau mỗi 5 phiên. Tính từ 02/10, IC 5 phiên của cả công thức là 0,121, bản 15 chỉ báo là 0,127; riêng từ 18/11, khi mức rơi vượt 8%, là 0,131 so với 0,113.

Mỗi dòng trong sổ lưu cả điểm khi chưa tính Rơi sâu (`score_trade_base`), để so hai cách trên số forward.

## Kế hoạch mua

Dòng BUY và STRONG BUY của v5.0 mang giá mua, lý do, cắt lỗ và hai mức chốt lời. Các bản v4 giữ cách cũ: giá mua là giá thị trường, cắt lỗ 1,5 ATR, chốt lời 2 và 3 ATR.

**Giá mua.** Quy tắc đọc từ trên xuống, gặp dòng đầu tiên đúng thì dừng:

| Tình huống | Giá mua | Số đo |
|---|---|---|
| Tối hôm trước mã vừa lên BUY và có lệnh chờ | Giữ nguyên lệnh đó suốt phiên | — |
| VN-Index thấp hơn đỉnh 60 phiên từ 8% | Giá hiện tại | Chờ giá thấp hơn không lợi: −0,06% (t −0,5) |
| Hôm trước đã là BUY | Giá hiện tại | Chờ không lợi: +0,01% đến +0,03% (t ≤ 0,7) |
| Lên BUY ngay trong phiên | Giá hiện tại | Chờ không lợi: −0,10% (t −0,5) |
| Lên thẳng STRONG BUY | Giá hiện tại | Chờ tới 3 phiên thì thiệt: −0,26% (t −2,4) |
| **Lên BUY lần đầu ở lượt chốt** | **Đặt chờ thấp hơn 0,5 ATR trong phiên kế tiếp** | **Lợi hơn mua ngay 0,15% (t 3,0); 857 lượt, khớp 43%** |

Lệnh chờ không khớp thì mua ở giá đóng cửa của phiên đó, kể cả khi mã không còn nhãn BUY: 152 lượt như vậy vẫn hơn thị trường 0,70% sau 5 phiên (t 1,5) và 2,89% sau 20 phiên (t 3,0). Thiếu phiên trước chấm cùng công thức, thiếu ATR hoặc VN-Index thì dùng giá hiện tại.

Phần lợi từ giá mua nhỏ. Tính cả những mã không khớp rồi phải mua giá sau, cả chính sách chỉ hơn mua ngay 0,09% sau 5 phiên (t 0,9), tức là chưa chắc khác 0.

**Cắt lỗ và chốt lời.** Cắt lỗ thấp hơn giá mua 3 ATR; bán một nửa ở +5 ATR, nửa còn lại ở +8 ATR; giữ nhiều nhất 20 phiên. Bán xong nửa đầu thì dời mức cắt lỗ của phần còn lại lên giá mua. Mức giá làm tròn theo bước giá của sàn. Đo trên 8.823 lượt BUY, đã trừ 0,40% phí, chỉ được bán từ phiên thứ hai sau khi mua (T+2):

| Cắt lỗ; chốt lời (ATR) | Hơn thị trường | t | Lượt lời | Lượt bị cắt lỗ | 5% lượt xấu nhất | Giữ trung bình |
|---|---:|---:|---:|---:|---:|---:|
| 1,5; 2 và 3 (cách cũ) | +0,31% | 2,0 | 51% | 57% | −6,5% | 8 phiên |
| 3; 4 và 6 | +1,05% | 3,9 | 54% | 29% | −10,1% | 16 phiên |
| **3; 5 và 8 (đang dùng)** | **+1,18%** | 4,2 | 53% | 28% | −10,2% | 17 phiên |
| Không cắt, không chốt, giữ 20 phiên | +1,74% | 4,4 | 56% | — | −11,6% | 20 phiên |

Mức cũ quá sát: 57% số lượt bị cắt lỗ trước khi kịp tăng. **Mức mới rộng gấp đôi** (3 ATR là khoảng 7,4% giá ở mã trung bình), nên muốn chịu lỗ cùng số tiền như trước thì mua một nửa khối lượng.

Các khoảng cách nằm ở khối `trade_plan` của profile trong `config/ssi_independent.json`. Đổi khối này là đổi được cách đặt, không phải sửa code.

**Vì sao giá mua của v5.0 lúc này vẫn trùng v4.19.** Mức rơi dùng cho ngày 25/12 là 11,4%, nên cả 25 mã BUY trở lên đều rơi vào dòng "từ 8%". Giá mua sẽ khác khi thị trường hồi lên trên mức đó và có mã vừa lên BUY ở lượt chốt; còn cắt lỗ và chốt lời thì đã khác ngay. Ví dụ MSB ngày 25/12, giá 15,85: v4.19 cắt lỗ 15,42, chốt 16,42 và 16,70; v5.0 cắt lỗ 15,00, chốt 17,25 và 18,10.

Giới hạn cần biết: tab Phân tích đếm lời lỗ trong 16 ngày lịch (khoảng 10 phiên) và không kiểm lệnh chờ có khớp hay không. Kế hoạch của v5.0 kéo dài tới 20 phiên, nên "chưa chạm" ở tab đó chưa phải kết quả cuối.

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

Các chỉ báo **chưa được kỳ kiểm chứng xác nhận**: P/B, LNST so với cùng kỳ, Vị trí 52 tuần và Chất lượng doanh nghiệp. Bỏ hẳn nhóm Định giá thì IC 5 phiên của kỳ kiểm chứng còn tăng từ +0,121 lên +0,135; bỏ nhóm Tăng trưởng lợi nhuận thì IC toàn kỳ tăng nhẹ từ +0,117 lên +0,119. Kỳ khám phá ủng hộ hai nhóm này nên chúng được giữ; đây là các chỗ cần đo lại trước tiên.

**Bị bỏ khỏi điểm.** Trong 14 chỉ báo v4 đo được, không chỉ báo nào có t từ 2 trở lên ở mốc 5 phiên:

| Chỉ báo v4 | IC 5 phiên (t) | Lý do |
|---|---:|---|
| Williams %R, Bollinger | −0,011 / −0,015 | Không dự báo sau 5 phiên; hai chỉ báo trùng nhau 0,67. Nhóm Rơi sâu dùng hai thước đo 60 phiên thay cho chúng |
| Bối cảnh thị trường | — | Mọi mã cùng một số nên không xếp hạng được. Nhãn regime cũng không báo trước VN-Index: 5 phiên sau nhãn UPTREND +0,71%, DOWNTREND +0,39%, SIDEWAYS −0,17% |
| Áp lực lệnh | −0,003 | Chỉ báo trước được 1 phiên (+0,021, t 3,5), từ 3 phiên thì mất |
| Khối ngoại ròng | −0,002 | Đo ở lượt chốt: không khác 0 ở mọi mốc từ 1 đến 20 phiên (t từ −1,6 đến +0,3); thử thêm 20 cách tính khác cũng vậy. Trong phiên thì có tác dụng, nên từ ADR-059 vào lại trong nhóm Dòng tiền trong phiên |
| Khối lượng đột biến, dòng tiền doanh nghiệp | +0,004 / −0,003 | Không khác 0 |
| Độ giãn EMA200, sức mạnh tương đối đảo chiều | +0,003 / −0,005 | Không khác 0 |
| D/E, thanh toán hiện hành (trong `fund_core`) | −0,034 (−2,5) / −0,020 (−1,7) | v4 cộng điểm cho nợ thấp và thanh khoản cao; trên mẫu này, mã được cộng lại kém hơn |
| Giao dịch nội bộ | +0,0005 (0,0) | Đo được 237 phiên, không khác 0 |

**Chưa đủ dữ liệu để kết luận**, chỉ theo dõi: tường thanh khoản (9–11 phiên). v4.17–4.19 vẫn ghi chỉ báo này vào sổ mỗi ngày.

## Kết quả so với v4 trên cùng dữ liệu

| | v5.0 (19 chỉ báo) | v5.0 bản 25/12 (15 chỉ báo) | v4.17 | v4.18 | v4.19 |
|---|---:|---:|---:|---:|---:|
| IC 5 phiên, 501 phiên (t) | **+0,117** (9,9) | +0,104 (7,9) | −0,002 | −0,004 | +0,004 |
| IC 5 phiên, kỳ kiểm chứng | **+0,121** (7,2) | +0,100 (4,7) | −0,024 | −0,026 | −0,010 |
| IC 20 phiên, 486 phiên (t) | **+0,187** (9,8) | +0,172 (7,7) | +0,011 | +0,004 | +0,008 |
| Rổ BUY, lời ròng so với thị trường sau 5 phiên | **+0,40%** (t 4,1) | +0,31% (t 3,1) | −0,33% | −0,44% | −0,05% |
| 20% điểm cao nhất, sau 5 phiên | **+0,47%** (t 5,4) | +0,38% (t 4,3) | −0,28% | −0,40% | −0,23% |
| Riêng STRONG BUY, sau 5 phiên | **+0,89%** (t 3,7) | +0,73% (t 3,7) | −0,52% (t −2,4) | −0,62% (t −3,1) | −0,37% (t −4,2) |
| Rổ BUY phải thay mỗi 5 phiên | 41% | 37% | 66% | 58% | 24% |

Lời ròng đã trừ 0,40% phí và thuế một vòng, theo đúng luật của sổ danh mục giấy (`config/paper_portfolio.json`). Bảng này đo lượt chốt. Nhóm Dòng tiền trong phiên chưa đủ hai năm số liệu nên không có trong hai cột v5.0; Tự doanh chỉ có ở 89 phiên. Trọng số được chia lại cho các nhóm còn lại, đúng cách scorer xử lý khi thiếu dữ liệu.

**Riêng 83 phiên VN-Index thấp hơn đỉnh từ 8%**, chỗ v5.0 bản 25/12 yếu nhất:

| Sau phí, so với thị trường | 15 chỉ báo | 19 chỉ báo |
|---|---:|---:|
| Rổ BUY sau 5 phiên | +0,15% (t 1,0) | **+0,53%** (t 4,1) |
| Rổ BUY sau 20 phiên | +0,06% (t 0,2) | **+1,75%** (t 2,1) |
| 20% điểm cao nhất sau 5 phiên | +0,23% (t 1,4) | **+0,76%** (t 6,4) |

**Ở các lượt trong phiên** (80 phiên 07/08–24/12/2026, t của phần chênh):

| | 15 chỉ báo | 19 chỉ báo | t |
|---|---:|---:|---:|
| IC tới giá đóng cửa cùng phiên | **+0,096** | +0,073 | −2,7 |
| IC 1 phiên | +0,081 | +0,074 | −0,6 |
| IC 3 phiên | +0,092 | +0,097 | 0,4 |
| IC 5 phiên | +0,107 | +0,120 | 0,8 |
| Mua mã BUY trở lên, hơn trung bình sau 5 phiên, chưa trừ phí | +0,62% | +0,73% | 1,4 |

- **Giá phải trả trong phiên.** Phần dự báo tới cuối ngày yếu đi, toàn bộ nằm ở các phiên Rơi sâu có trọng số (+0,085 còn +0,048): mã đã rơi sâu thường còn yếu tới hết phiên (IC riêng của nhóm −0,095, t −5,6). Cổ phiếu mua hôm nay phải từ T+2 mới bán được, và từ 3 phiên trở đi công thức mới không kém. Mua mã BUY ngay lúc lượt chạy cũng không đắt hơn chờ giá đóng cửa: trong các phiên rơi từ 8%, giá đóng cửa cao hơn giá lúc chạy 0,13% (t 0,9).
- **Giá phải trả ở lượt chốt.** Trên hai năm, riêng phần khối ngoại làm IC 5 phiên của lượt chốt giảm 0,003 (t −3,6). Đổi lại, một công thức dùng cho mọi lượt nên điểm trong phiên và điểm chốt so được với nhau.
- **Vì sao Dòng tiền trong phiên chỉ 9%.** Từ 20% trở lên, xếp hạng 20 phiên bắt đầu xấu đi; ở 30% thì lượt chốt giảm 0,016 (t −2,4).
- STRONG BUY hiếm: 2,7% số lượt chấm (bản 15 chỉ báo: 4,1%); 135 trong 501 phiên không có mã nào. Lời ròng +3,52% sau 20 phiên (t 3,6).
- Nhãn đổi như trước: 13,5% số mã đổi nhãn giữa hai phiên liền nhau.
- IC dương ở cả 9 quý và ở 80% số phiên. Bỏ ngân hàng, bỏ chứng khoán hoặc chỉ so trong từng ngành thì IC toàn kỳ vẫn từ +0,097 trở lên. Riêng kỳ kiểm chứng: +0,085 khi so trong ngành, +0,092 khi bỏ ngân hàng.
- Đổi trọng số ngẫu nhiên 150 lần: 90% cho IC từ +0,064 đến +0,113. Kết quả không nằm ở việc chọn khéo trọng số.
- Nhóm Rủi ro thấp quan trọng nhất: bỏ nó ra thì IC kỳ kiểm chứng còn +0,091. Bỏ Cung cầu đặt lệnh còn +0,103, bỏ Rơi sâu còn +0,105.

**v5.0 nghiêng mạnh về ngân hàng.** Ngân hàng là 18 trong 100 mã nhưng chiếm 43% rổ 20% điểm cao nhất và 73% số lượt STRONG BUY. Tách phần lời của rổ 20% ra:

| Cách so | Lời ròng sau 5 phiên | Riêng kỳ kiểm chứng |
|---|---:|---:|
| So với toàn thị trường (số chính thức) | +0,47% (t 5,4) | +0,68% (t 6,9) |
| Từng mã so với đúng ngành của nó | +0,27% (t 4,5) | +0,34% (t 4,2) |
| Bỏ hẳn ngân hàng, so với các mã còn lại | +0,57% (t 5,5) | +0,58% (t 4,6) |

Tính trước phí, khoảng một phần ba phần lời đến từ việc nghiêng ngành (0,59% còn 0,39%), phần còn lại là chọn đúng mã. Khi dùng điểm này để mua thật nên đặt trần tỷ trọng cho mỗi ngành.

## Đọc các con số này thế nào cho đúng

1. **Kỳ vọng thực tế thấp hơn.** Công thức được chọn sau khi đã nhìn cả hai kỳ. Với mười chỉ báo đầu, lặp lại đúng quy trình chọn mà mỗi quý chỉ dùng số của quá khứ thì IC 5 phiên là **+0,042 đến +0,057**. Chín chỉ báo thêm sau cũng được chọn khi đã nhìn kỳ kiểm chứng, nên phần tăng từ +0,092 lên +0,117 chưa chắc giữ được. Hãy kỳ vọng khoảng +0,04 đến +0,06, không phải +0,12.
2. **Rơi sâu mới được thử qua 8 đợt.** Mốc 5% và 10% cũng chọn sau khi đã nhìn cả 8 đợt đó. Nếu thị trường rơi tiếp mà không bật lại, nhóm này không giúp.
3. **Bài học của v4.19.** Trọng số v4.19 được chọn trên 21 phiên với IC +0,222 trong mẫu; đo trên 501 phiên chỉ còn +0,004.
4. **Thiên lệch sống sót.** Danh sách 100 mã là danh sách hiện nay; mã đã rớt khỏi danh sách không có trong mẫu.
5. **Lời tương đối, không phải lời tuyệt đối.** Trong kỳ kiểm chứng thị trường giảm trung bình 0,54% mỗi 5 phiên, nên hơn thị trường không có nghĩa là có lãi.
6. **Dòng tiền trong phiên và Tự doanh mới có 80 và 89 phiên**, đều nằm trong một giai đoạn thị trường. Đây là phần cần theo dõi trước tiên khi có số forward.
7. **v4 đo lại không trọn vẹn.** Tự doanh, giao dịch nội bộ và tường thanh khoản không có số lịch sử. Điểm dựng lại khớp sổ dự báo ở mức tương quan 0,92 (v4.17), 0,98 (v4.18) và 0,98 (v4.19).

## Chạy thử diễn ra thế nào

- Mỗi lượt, pipeline chấm v5.0 trên cùng dữ liệu với ba bản kia và ghi vào sổ dự báo với tên `ssi-v5.0-shadow-independent`.
- Web có thêm một cột, một bản trong ô chọn và nhãn "chạy thử". Danh sách, thứ tự và số đếm của tab Hôm nay mặc định vẫn chỉ theo các bản đang dùng.
- Muốn xem riêng mã v5.0 chọn: tab **Hôm nay**, ô "Theo … bản đang dùng", chọn "Theo SSI v5.0". Hoặc tab **Mua**, chọn bản SSI v5.0.
- Khi chọn v5.0, mọi tab chỉ hiện 19 chỉ báo và 10 nhóm của nó, kèm phần của từng nhóm trong điểm. Hai đèn nằm cạnh nhãn ở tab Hôm nay, tab Mua và trang chi tiết; tab Mua sắp xếp được theo số đứng sau hai đèn. Kế hoạch mua hiện ở phần mở rộng của tab Hôm nay, ở tab Mua (cả trên biểu đồ) và trang chi tiết.
- Biểu đồ vẽ đỉnh và đáy 52 tuần, đường thẳng 20 phiên và vùng nén giá; không vẽ EMA, Supertrend hay Bollinger vì v5.0 không chấm chúng.
- Chỉ dòng chấm theo công thức hiện tại (`ssi-v5-signal-defs-3`) mới được tính vào số forward. Dòng cũ hơn giữ nguyên trong sổ, mở ra vẫn hiện đúng 5 hoặc 7 nhóm của lúc đó.
- Bảy số đầu vào lấy từ thư viện (đứng giá, choppiness, squeeze, R², NIM, số ngày thu tiền, chu kỳ tiền mặt) khai báo `stage: shadow` trong `config/ssi_features.json` và chỉ v5.0 được chấm bằng chúng. Ba số nữa (chạm sàn, Hurst, tỷ lệ phiên tăng) chỉ đo.
- v5.0 lỗi thì lượt chạy vẫn công bố ba bản kia, và GitHub mở một issue nhắc chủ dự án kèm lý do (ADR-061).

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
| Tốt ở mức kỳ vọng (IC thật +0,05) | 62% | 61% | **78%** |
| Vô dụng (IC thật bằng 0) | 28% | 24% | **16%** |
| v4.17 (đo được là không xếp hạng được) | 15% | 19% | 18% |
| v4.18 (đo được là không xếp hạng được) | 24% | 14% | 2% |

Ở mốc 30 phiên, một công thức vô dụng vẫn đỗ hơn một phần tư số lần. Tỷ lệ ở mốc 100 phiên là ước lượng thô, vì 501 phiên chỉ chứa 5 cửa sổ 100 phiên không chồng nhau.

Lên bản chính là một thay đổi riêng, có ADR riêng: đổi `version`, bỏ `stage: shadow` của profile và đưa bảy số lấy từ thư viện thành trường production. Code chặn việc đặt một bản còn nhãn chạy thử làm bản chính.
