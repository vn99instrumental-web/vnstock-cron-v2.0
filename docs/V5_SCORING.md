# v5.0 chạy thử: công thức, bằng chứng và điều kiện lên bản chính

Cập nhật: 2027-01-02 · Quyết định: ADR-058, ADR-059, ADR-060, ADR-063, ADR-064, ADR-066, ADR-067, ADR-073, ADR-076, ADR-077, ADR-078, ADR-079, ADR-080, ADR-081 · Code: `scripts/ssi_v5_scoring.py` · Trọng số và kế hoạch mua: `config/ssi_independent.json`

## Tóm tắt

- v5.0 chấm **27 chỉ báo trong 12 nhóm**. ADR-064 thêm tám chỉ báo để đủ chủ đề: hai nhóm mới là **Thanh khoản** và **Giao dịch nội bộ**; số phiên giá sàn, tỷ lệ phiên tăng, Hurst, Supertrend và tường thanh khoản vào các nhóm sẵn có.
- Mọi chủ đề v4.17 đang chấm đều có trong v5.0, trừ dòng tiền kinh doanh, tăng trưởng doanh thu, nợ vay, thanh toán hiện hành, ROA và biên lợi nhuận. Thêm bất kỳ thứ nào trong số này thì xếp hạng kém đi.
- Trên 501 phiên (12/2024–12/2026), IC 5 phiên là **+0,130** (t 10,7). Bản 19 chỉ báo được +0,117; ba bản v4 từ −0,004 đến +0,004.
- Sau 5 phiên và sau phí, rổ BUY hơn thị trường 0,53% (t 5,5), 20% mã điểm cao nhất hơn 0,54% (t 5,9), riêng STRONG BUY hơn 1,01% (t 4,2).
- **Chín tháng gần nhất, rổ mua chưa lời thêm.** Từ 04/2026, rổ BUY của bản 27 chỉ báo hơn thị trường 0,62% sau phí, bản 19 chỉ báo hơn 0,64%. Phần tốt lên là nhận ra mã yếu: 20% mã điểm thấp nhất kém trung bình 0,63% sau 5 phiên, trước là 0,39%.
- Rơi sâu chỉ vào điểm khi VN-Index đã thấp hơn đỉnh 60 phiên từ 5%, và chiếm nhiều nhất 20% điểm.
- v5.0 có **giá mua, cắt lỗ và chốt lời riêng**; các bản v4 chép giá thị trường làm giá mua.
- Đây là số đo trên quá khứ. v5.0 chỉ được tính và đo mỗi lượt, không thay bản nào, cho tới khi có số forward và chủ dự án duyệt.

IC (Information Coefficient) là mức khớp giữa thứ hạng điểm hôm nay và thứ hạng lợi nhuận sau N phiên: dưới 0,02 gần như không dự báo, 0,05–0,10 là tốt (cùng thang với tab Chất lượng). t từ 2 trở lên là khó do may rủi. ATR là biên dao động trung bình một phiên, tính trên 14 phiên.

## Cách chấm

1. Mỗi chỉ báo cho một số điểm, bằng 0 ở mức trung tính và kịch trần ở hai đầu.
2. Điểm nhóm = tổng điểm chia tổng điểm tối đa của các chỉ báo **có dữ liệu**. Thiếu dữ liệu thì bỏ ra, không tính là 0. Riêng nhóm Dòng tiền trong phiên phải có khối ngoại, kèm mua chủ động hoặc cả hai chỉ báo của sổ lệnh; không đủ thì bỏ cả nhóm.
3. Điểm nền = 120 × trung bình có trọng số của mười một nhóm đầu.
4. Điểm cuối = (1 − w) × điểm nền + 120 × w × nhóm Rơi sâu, từ −100 đến +100. Phần w bằng 0 khi VN-Index thấp hơn đỉnh 60 phiên dưới 5%, tăng đều tới 20% khi thấp hơn từ 10%. Mức rơi đọc từ giá đóng cửa phiên trước nên giống nhau ở mọi lượt trong ngày.
5. Nhãn dùng ngưỡng chung: STRONG BUY ≥ 50, BUY ≥ 25, SELL < −10, STRONG SELL < −25.

**Vì sao nhân 120 thay vì 100.** Càng nhiều chủ đề thì điểm trung bình càng gần 0, trong khi ngưỡng BUY vẫn là 25. Không nhân thêm thì số mã từ BUY trở lên giảm từ 18,0 còn 13,3 mỗi phiên. Nhân 1,2 (`score_scale` trong cấu hình) đưa về 18,5 mã và không đổi thứ hạng.

| Nhóm (trọng số) | Chỉ báo | Điểm tối đa | 0 điểm tại | Kịch trần cộng | Kịch trần trừ |
|---|---|---:|---|---|---|
| Rủi ro thấp (14%) | Biến động riêng 60 phiên | ±4 | 1,7%/phiên | ≤ 1,1% | ≥ 2,3% |
| | Tỷ lệ phiên đứng giá, 252 phiên | ±4 | 8% | ≥ 12% | ≤ 4% |
| | **Số phiên đóng cửa giá sàn, 120 phiên** | ±1 | 1 phiên | 0 phiên được +0,5 | ≥ 3 phiên |
| | **Tỷ lệ phiên tăng giá, 252 phiên** | ±1 | 45% | ≤ 40% | ≥ 50% |
| Định giá (12%) | Lợi nhuận trên giá (E/P, 4 quý) | ±5 | 7% (P/E 14,3) | ≥ 12% (P/E ≤ 8,3) | ≤ 2% (P/E ≥ 50) hoặc lỗ |
| | P/B | ±3 | 1,8 | ≤ 0,6 | ≥ 3,0 hoặc vốn chủ âm |
| Chất lượng xu hướng (13%) | ADX 14 | ±4 | 24 | ≥ 36 | ≤ 12 |
| | Choppiness 14 | ±2 | 48 | ≤ 38 | ≥ 58 |
| | Squeeze (Bollinger nằm trong Keltner) | −2 | không nén | — | đang nén |
| | R² đường thẳng 20 phiên | ±2 | 0,45 | ≥ 0,75 | ≤ 0,15 |
| | **Hurst 126 phiên** | ±2 | 0,43 | ≥ 0,55 | ≤ 0,31 |
| | **Supertrend (10, 3)** | ±2 | — | giá trên đường | giá dưới đường |
| Tăng trưởng lợi nhuận (6%) | LNST quý gần nhất so với cùng kỳ | ±5 | 0% | ≥ +25% | ≤ −25% |
| Chất lượng doanh nghiệp (4%) | Thứ hạng trong nhóm cùng ngành | ±4 | giữa nhóm | đứng đầu | đứng cuối |
| Vị trí giá 52 tuần (8%) | Vị trí trong biên 52 tuần | ±4 | 20–35% và 65–80% | ≥ 95%: +4; 80–95% và < 20%: +2 | 35–65%: −2 |
| Cung cầu đặt lệnh (17%) | Cỡ lệnh đặt mua chia cỡ lệnh đặt bán, 10 phiên trước | ±5 | 0,78 lần | ≥ 1,05 lần | ≤ 0,58 lần |
| | Lượng đặt mua (gồm cả thỏa thuận) chia lượng khớp trên sàn, 3 phiên trước | ±3 | 1,75 lần | ≥ 2,2 lần | ≤ 1,39 lần |
| **Thanh khoản (9%)** | **Vòng quay cổ phiếu 20 phiên trước, so với mã đứng giữa** | ±3 | 1 lần | ≤ 0,25 lần | ≥ 4 lần |
| | **Khối lượng 20 phiên chia 120 phiên trước** | ±3 | 0,9 lần | ≤ 0,56 lần | ≥ 1,44 lần |
| Tự doanh (4%) | Tự doanh mua bán ròng, 5 phiên | ±3 | trong ±0,5 tỷ | > 5 tỷ, 20 phiên cũng mua ròng và mua nhiều hơn 5 phiên trước đó | ≤ −5 tỷ |
| **Giao dịch nội bộ (3%)** | **Số lần mua trừ số lần bán, 90 ngày; mỗi giao dịch một lần** | ±2 | bằng nhau hoặc không có | mua nhiều hơn từ 2 lần | bán nhiều hơn từ 2 lần |
| Dòng tiền trong phiên (10%) | Khối ngoại mua ròng chia giá trị khớp của phiên | ±3 | 0% | ≥ +15% | ≤ −15% |
| | Phần mua chủ động trong khối lượng khớp chủ động | ±2 | 50% | ≥ 70% | ≤ 30% |
| | Bid/Ask: phần chờ mua ở ba mức giá tốt nhất, **so với mức thường của mã** | ±1 | bằng mức thường | cao hơn 30 điểm % | thấp hơn 30 điểm % |
| | **Tường thanh khoản: mức giá dày nhất mỗi bên, so với mức thường của chính bên đó** | ±1 | hai bên dày lên như nhau | bên mua dày lên gấp 3,3 lần bên bán | bên bán dày lên gấp 3,3 lần bên mua |
| Rơi sâu, chờ bật lại (0–20%) | Lợi nhuận 60 phiên so với trung bình các mã | ±3 | bằng trung bình | kém 15 điểm % | hơn 15 điểm % |
| | Khoảng cách tới đỉnh 60 phiên so với trung bình các mã | ±3 | bằng trung bình | xa đỉnh hơn 12 điểm % | gần đỉnh hơn 12 điểm % |

Chữ đậm là phần thêm hoặc đổi ở ADR-064.

Khi Rơi sâu chiếm 20%, mười một nhóm kia cùng nhân với 0,8: Cung cầu đặt lệnh từ 17% còn 13,6%, Rủi ro thấp từ 14% còn 11,2%. Mỗi dòng dữ liệu mang sẵn phần của từng nhóm trong điểm (`factor_shares`) và số điểm nhóm đó góp vào (`factor_contributions`); web đọc hai số này, không tự tính.

**Phần trong điểm khác phần quyết định thứ hạng.** Khi chiếm đủ 20% điểm, Rơi sâu quyết định trung bình 36% chênh lệch điểm giữa các mã (34 phiên trên quá khứ, từ 23% đến 48%). Lượt chốt 25/12/2026 là 49%, cao hơn mọi phiên đã đo. Các số IC trong tài liệu này đã tính cả việc đó; E15.10 theo dõi tiếp trên số forward. Để so sánh, trên 21 phiên từ 27/11 đến 25/12/2026, nhóm Hồi về trung bình của v4.18 khai 50% nhưng quyết định 84%, nhóm Tăng trưởng của v4.19 khai 35% cũng quyết định 84%.

**Vì sao trần của Rơi sâu là 20%.** Đo trên công thức 27 chỉ báo, 501 phiên; cột cuối so với trần 20%:

| Trần | Quyết định trung bình khi nặng nhất | IC 5 phiên | t của phần chênh |
|---:|---:|---:|---:|
| 10% | 10% thứ hạng | +0,124 | −1,9 |
| 15% | 22% | +0,128 | −1,6 |
| **20%** | **36%** | **+0,130** | — |
| 25% | 50% | +0,132 | +1,3 |
| 30% | 62% | +0,133 | +1,3 |

Trần cao hơn 20% chỉ thêm 0,002 đến 0,003 IC, chưa chắc khác 0, mà để một nhóm quyết định từ nửa thứ hạng trở lên.

Nhóm Chất lượng xu hướng chủ yếu hỏi giá có đi thành xu hướng rõ, gọn và nối tiếp hay không, dù lên hay xuống. Chỉ Supertrend (2 trong 14 điểm của nhóm) phân biệt chiều.

**Cung cầu đặt lệnh** đọc mọi lệnh đặt của các phiên trước, kể cả lệnh chưa khớp. Nguồn chốt số này vào sáng hôm sau, nên nó giống nhau ở mọi lượt trong ngày. Lệnh mua thường nhỏ hơn lệnh bán, vì vậy mức trung tính là 0,78 lần chứ không phải 1.

**Có phiên nguồn không bao giờ trả số lệnh đặt, ở cả 100 mã:** 13 trong 613 phiên từ 07/2024 tới 12/2026, thường lẻ một phiên, một lần ba phiên liền. Nguồn thứ hai (FHSC) cho cùng con số và trống đúng những phiên đó, nên không có số thật để bù. Cách chấm khi gặp phiên trống (ADR-079):

| Trong 10 phiên trước | Cỡ lệnh | Lượng đặt mua |
|---|---|---|
| Đủ số | 10 phiên | 3 phiên gần nhất |
| Trống một trong 3 phiên gần nhất | Các phiên có số | 2 phiên còn lại |
| Trống hai hoặc cả 3 phiên gần nhất | Các phiên có số | Lùi lại cho đủ 3 phiên có số |
| Chưa tới 3 phiên có số | Bỏ trống, cả nhóm rời khỏi điểm | Bỏ trống |

Thiếu một phiên thì điểm lệch trung bình 2,4 điểm so với khi đủ số, và 8% số nhãn đổi. Luật cũ bỏ hẳn Lượng đặt mua khỏi điểm trong ba phiên liền, lệch 6,8 điểm và đổi 24% số nhãn. Web ghi rõ phiên nào thiếu, ngay cạnh con số.

**Số đặt mua gồm cả giao dịch thỏa thuận, số khớp thì không.** SSI cộng khối lượng thỏa thuận vào lượng đặt mua và đặt bán. Nguồn ghi riêng số thỏa thuận từ 02/11/2026; từ đó tới 24/12/2026 có 1.502 lượt mã–phiên có thỏa thuận và cả 1.502 đều như vậy. Vì thế mã vừa có thỏa thuận lớn cũng được cộng hết ở Lượng đặt mua, dù lệnh mua trên sàn không nhiều:

- SJS ngày 23/12/2026 đặt mua 1.366.760 cổ phiếu, trong đó 1.340.000 là thỏa thuận, khớp trên sàn 13.400. Tỷ lệ 3 phiên thành 214 lần; bỏ thỏa thuận ra còn 2,2 lần.
- Tỷ lệ từ 5 lần trở lên hầu hết là do thỏa thuận: ở 191 trong 194 lượt (05/11–24/12/2026), thỏa thuận chiếm hơn nửa phần vượt mức trung tính 1,75 lần.
- Chấm thử lượt chốt 25/12/2026 khi trừ thỏa thuận: số mã được cộng hết giảm từ 28 còn 11 và 7 mã đổi nhãn, trong đó HDB và TCB rời BUY (với công thức 19 chỉ báo là 10 mã).

Công thức vẫn giữ nguyên (ADR-063), vì trừ thỏa thuận ra thì xếp hạng kém đi: IC 5 phiên giảm 0,001 trên 501 phiên (t −1,4) và giảm 0,004 từ 04/2026 (t −2,4). Kết quả giống nhau ở công thức 19 và 27 chỉ báo. Trước 02/11/2026, phép đo này phải ước lượng số thỏa thuận từ lệnh đặt hai bên.

**Thanh khoản** cộng điểm cho mã **ít** người giao dịch, ngược với chỉ báo khối lượng của v4. Nhóm hỏi hai câu: mỗi phiên có bao nhiêu phần trăm số cổ phiếu niêm yết sang tay, so với mã đứng giữa danh sách; và khối lượng 20 phiên gần đây bằng mấy phần mức 120 phiên của chính mã. Cả hai chỉ đọc các phiên trước, nên giống nhau ở mọi lượt trong ngày.

Điểm cao ở nhóm này **không có nghĩa là dễ mua bán**. Trong 15 mã điểm cao nhất, giá trị giao dịch bình quân có trung vị 30 tỷ một phiên (bản 19 chỉ báo: 33 tỷ) và 12% số lượt dưới 5 tỷ (trước là 10%). Tab Hôm nay có bộ lọc thanh khoản tối thiểu, mặc định 10 tỷ.

Khi mua theo rổ 20 mã điểm cao nhất thì nên áp hai luật: chỉ lấy mã giao dịch từ 10 tỷ một phiên, và tối đa 5 mã mỗi ngành. Hai luật này để dễ bán và khỏi dồn vào một ngành, **không làm lời hơn**. Bảng dưới là phần lời hơn trung bình 100 mã, chưa trừ phí, đo trên hai năm; trong ngoặc là riêng từ 04/2026:

| Cách lập rổ | Mã dưới 10 tỷ | Ngân hàng | Sau 5 phiên | Sau 20 phiên |
|---|---:|---:|---:|---:|
| Không lọc | 9% | 43% | +0,66% (+0,76%) | +2,27% (+2,21%) |
| Từ 10 tỷ một phiên | 0% | 46% | +0,62% (+0,74%) | +2,23% (+2,32%) |
| Tối đa 5 mã mỗi ngành | 11% | 24% | +0,70% (+0,73%) | +2,32% (+1,90%) |
| Cả hai luật | 0% | 25% | +0,66% (+0,65%) | +2,26% (+1,97%) |

Trên cả hai năm, phần chênh với rổ không lọc đều không khác 0 (t từ −1,3 đến +0,7). Từ 04/2026, trần ngành làm lời sau 20 phiên kém 0,31% (t −1,8), chưa chắc khác 0.

**Giao dịch nội bộ** đếm số lần mua trừ số lần bán trong 90 ngày, không tính số cổ phiếu. Người giao dịch là lãnh đạo doanh nghiệp và những người khác phải công bố; khoảng một nửa số công bố không ghi chức vụ. Từ ADR-073, mỗi giao dịch chỉ đếm một lần: nguồn công bố lúc đăng ký rồi công bố lại lúc có kết quả, và kết quả thay cho bản đăng ký. Đăng ký rồi không giao dịch thì không đếm. Giao dịch mới đăng ký, chưa có kết quả, vẫn được đếm: 20 trong 225 giao dịch của 90 ngày tới 29/12/2026 là loại này.

**Bid/Ask và tường thanh khoản so với mức thường của chính mã.** Có mã lúc nào cũng dày một bên: phần chờ mua thường thấy đi từ 48% (10% mã thấp nhất) tới 69% (10% mã cao nhất). Nếu so với 50% thì những mã đó luôn được cộng hoặc luôn bị trừ. Vì vậy từ ADR-064, hai chỉ báo này so với trung vị 10 phiên trước của mã, cần ít nhất 4 phiên. Tường thanh khoản là mức giá có nhiều cổ phiếu chờ nhất ở mỗi bên. Cả số hiện tại và mức thường đều cộng thêm 1% khối lượng bình quân ngày, để một lệnh nhỏ trên sổ gần trống không bị coi là tường.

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

Trên 80 phiên, trong các mã đang BUY, mã có đèn Nhịp trong phiên Thuận hơn mã có đèn Ngược 0,33% sau 1 phiên (t 2,1); sau 5 phiên thì không còn khác (0,02%). Mức này thấp hơn phí một vòng 0,40%, nên đèn dùng để chọn lúc đặt lệnh, không đủ để tự mở lệnh. Đèn Tự doanh mới có 89 phiên số liệu, chưa đủ để kết luận.

### Phần ngoài nhóm của v4

**Hai phần không có trong v5.0.** Cột giữa là mức đổi của IC 5 phiên khi gỡ từng phần khỏi v4.17 / v4.18:

| Phần của v4 | Khi gỡ ra | Vì sao v5.0 không dùng |
|---|---:|---|
| Hệ số nhân theo trạng thái thị trường | +0,0013 / +0,0004 (t ≤ 0,7) | Không có tác dụng |
| Điểm thưởng đồng thuận (±5) | −0,0022 / −0,0016 (t −2,4 / −2,0) | Có giúp v4 một chút; thêm vào v5.0 thì kỳ kiểm chứng không tăng (−0,0002) |

**Hai phần được thay bằng nhóm Dòng tiền trong phiên:** cờ khối ngoại (±3) và áp lực mua trên sổ khớp lệnh (±4). Ở lượt chốt, cờ khối ngoại kéo điểm v4 xuống: gỡ ra thì IC tăng 0,0015 / 0,0012 (t 2,7 / 2,5). v5.0 giữ khối ngoại ở 4,3% điểm.

## Tám chỉ báo thêm ở ADR-064

Hai cột IC đo riêng từng chỉ báo, trong ngoặc là kỳ kiểm chứng (từ 04/2026). Cột cuối là mức đổi IC của cả công thức khi gỡ chỉ báo đó ra; số âm nghĩa là chỉ báo có ích.

| Chỉ báo | Phần trong điểm | IC 5 phiên | IC 20 phiên | Gỡ ra thì IC 5 / 20 phiên đổi |
|---|---:|---:|---:|---:|
| Số phiên giá sàn | 1,4% | +0,049 (+0,059) | +0,075 (+0,096) | −0,0003 / +0,0006 |
| Tỷ lệ phiên tăng giá | 1,4% | +0,031 (+0,025) | +0,071 (+0,058) | +0,0002 / −0,0002 |
| Hurst | 1,9% | +0,015 (+0,012) | +0,023 (+0,040) | −0,0012 / −0,0029 |
| Supertrend | 1,9% | +0,021 (+0,017) | +0,013 (−0,018) | −0,0021 / −0,0004 |
| Vòng quay cổ phiếu | 4,5% | +0,039 (+0,070) | +0,093 (+0,166) | −0,0033 / −0,0051 |
| Khối lượng co lại | 4,5% | +0,019 (+0,035) | +0,059 (+0,095) | −0,0036 / −0,0060 |
| Giao dịch nội bộ (202 phiên) | 3,0% | −0,004 (−0,002) | −0,023 (−0,013) | −0,0009 / −0,0013 |
| Tường thanh khoản | 1,4% | xem bảng trong phiên ở dưới | | |

- **Thanh khoản đóng góp nhiều nhất.** Gỡ cả nhóm thì IC giảm 0,006 sau 5 phiên (t −1,4), 0,011 sau 10 phiên (t −2,0) và 0,019 sau 20 phiên (t −2,6).
- **Giao dịch nội bộ có mặt để đủ chủ đề.** Đứng một mình nó không dự báo được. Đưa vào ở mức 3% thì xếp hạng của 207 phiên có số khá hơn chút ít: +0,002 sau 5 và 10 phiên (t 1,5), +0,003 sau 20 phiên (t 2,7).
- **Số của Giao dịch nội bộ ở bảng trên đo theo cách đếm trước ADR-073,** khi một giao dịch bị đếm cả lúc đăng ký lẫn lúc có kết quả. Đo lại riêng chỉ báo này trên 185 phiên từ 30/03/2026: IC 5 phiên từ +0,001 lên +0,010, IC 20 phiên từ −0,004 lên +0,011 (t của phần chênh là 2,2 và 1,9). Đứng một mình nó vẫn không dự báo được (t 0,7 và 0,4). Chưa đo lại IC của cả v5.0.
- **Số phiên giá sàn và Tỷ lệ phiên tăng** đúng chiều khi đo riêng, nhưng thông tin của chúng đã nằm phần lớn trong Biến động riêng và Tỷ lệ phiên đứng giá. Mỗi chỉ báo chỉ nhận 1 điểm.
- **Chỗ cho nhóm mới** lấy từ mọi nhóm cũ, nhiều nhất là Định giá (16% còn 12%) và Tăng trưởng lợi nhuận (9% còn 6%), hai nhóm chưa được kỳ kiểm chứng xác nhận.

**Chủ đề của v4.17 và chỗ tương ứng trong v5.0:**

| Chỉ báo của v4.17 | Trong v5.0 |
|---|---|
| Williams %R, Bollinger, độ giãn EMA200, sức mạnh tương đối đảo chiều | Nhóm Rơi sâu, bằng hai thước đo 60 phiên |
| Sát đáy 52 tuần, gần đỉnh 52 tuần | Vị trí giá 52 tuần |
| Xu hướng Supertrend nhân ADX | ADX và Supertrend |
| Khối lượng tăng vọt (được cộng) | Khối lượng co lại, chiều ngược lại |
| Khối ngoại ròng | Khối ngoại trong phiên |
| Áp lực lệnh (tính từ khối lượng, không phân biệt mua hay bán) | Mua chủ động |
| Tự doanh 5 phiên | Tự doanh, giữ nguyên bậc thang |
| Giao dịch nội bộ | Giao dịch nội bộ 90 ngày |
| Tường thanh khoản | Tường thanh khoản, so với mức thường của mã |
| Cơ bản: ROE, ROA, biên gộp, biên ròng, thanh toán hiện hành, D/E, P/E, P/B | P/E và P/B ở Định giá; ROE của nhóm tài chính ở Chất lượng doanh nghiệp, thêm NIM, số ngày thu tiền, chu kỳ tiền mặt. Phần còn lại không dùng |
| Tăng trưởng: doanh thu, LNST | LNST. Doanh thu không dùng |
| Dòng tiền kinh doanh | Không dùng |
| Bối cảnh thị trường | Không chấm riêng vì mọi mã cùng một số; mức rơi của VN-Index quyết định tỷ trọng nhóm Rơi sâu |

**Để ngoài vì làm xếp hạng kém đi.** Mỗi dòng là mức đổi IC khi thêm chỉ báo đó với 5% điểm vào công thức 27 chỉ báo:

| Thêm vào | IC 5 phiên | IC 20 phiên |
|---|---:|---:|
| Dòng tiền kinh doanh: trên giá / trên lợi nhuận | −0,0026 (t −2,2) / −0,0035 (t −3,4) | −0,0050 (t −3,1) / −0,0062 (t −5,5) |
| Dòng tiền tự do trên giá | −0,0027 (t −2,4) | −0,0054 (t −2,9) |
| Nợ vay thấp: mọi ngành / trong ngành | −0,0030 (t −2,0) / −0,0036 (t −2,7) | −0,0058 (t −2,2) / −0,0075 (t −3,3) |
| Thanh toán hiện hành: mọi ngành / trong ngành | −0,0031 (t −2,3) / −0,0019 (t −1,6) | −0,0056 (t −2,7) / −0,0042 (t −1,8) |
| Khối ngoại ròng 5 / 20 / 60 phiên | −0,0030 / −0,0021 / −0,0025 (t −2,5 / −1,1 / −1,4) | −0,0056 / −0,0053 / −0,0065 (t −2,5 / −1,6 / −2,0) |
| ROE / ROA, trong ngành | −0,0043 (t −2,5) / −0,0043 (t −2,6) | −0,0066 (t −1,9) / −0,0069 (t −2,4) |
| Biên gộp / biên ròng, trong ngành | −0,0026 (t −2,6) / −0,0041 (t −3,5) | −0,0047 (t −2,9) / −0,0063 (t −4,4) |
| Tăng trưởng doanh thu | −0,0023 (t −1,7) | −0,0027 (t −1,0) |
| Tăng trưởng EBIT | −0,0033 (t −2,6) | −0,0062 (t −2,6) |
| Khối lượng hôm nay tăng vọt | −0,0017 (t −1,2) | −0,0039 (t −2,7) |
| RSI, Williams %R, Bollinger thấp | −0,0008 đến −0,0014 (t ≥ −0,5) | +0,0018 đến +0,0029 (t ≤ 0,9) |

ROE vẫn được dùng để xếp hạng riêng chứng khoán, bảo hiểm và tài chính cá nhân, là phần có IC dương khi đo riêng. Dòng cuối bảng không khác 0 rõ ràng; nhóm Rơi sâu đã giữ chủ đề này bằng thước đo tốt hơn.

Tường thanh khoản theo công thức của v4 cũng để ngoài: đưa nó vào nhóm Dòng tiền trong phiên thì IC giảm 0,003 (t −3,4), nên v5.0 dùng cách đo khác.

## Ba nhóm vào lại ở ADR-060

Mọi số trong mục này đo trên công thức 19 chỉ báo của ADR-060.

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

**Vì sao Chất lượng và Tự doanh chỉ 5%** (nay là 4%). Ở mức này chúng có mặt trong điểm mà không làm xếp hạng xấu đi. Đưa Rơi sâu và Chất lượng vào với trọng số cố định của v4.17 (22% và 18%) thì IC 5 phiên mất khoảng một phần tư (từ 0,106 còn 0,080 trên mẫu của phép đo đó).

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

Đo lại trên công thức 27 chỉ báo, tám đợt lần lượt thêm +0,030, +0,012, +0,017, +0,007, **+0,114**, −0,003, **+0,085** và +0,002.

Khoảng 85% lợi ích đến từ hai đợt (in đậm), ở cả hai công thức. Đợt hiện tại nhóm này gần như chưa giúp gì: trong các phiên của đợt, VN-Index giảm thêm trung bình 0,6% sau mỗi 5 phiên. Tính từ 02/10, IC 5 phiên của cả công thức là 0,121, bản 15 chỉ báo là 0,127; riêng từ 18/11, khi mức rơi vượt 8%, là 0,131 so với 0,113.

Mỗi dòng trong sổ lưu cả điểm khi chưa tính Rơi sâu (`score_trade_base`), để so hai cách trên số forward.

## Kế hoạch mua

Dòng BUY và STRONG BUY của v5.0 mang giá mua, lý do, cắt lỗ và hai mức chốt lời. Các bản v4 giữ cách cũ: giá mua là giá thị trường, cắt lỗ 1,5 ATR, chốt lời 2 và 3 ATR.

**Giá mua.** Quy tắc đọc từ trên xuống, gặp dòng đầu tiên đúng thì dừng. Cột cuối là lời thêm khi đặt chờ thấp hơn 0,5 ATR thay vì mua ngay, đo trên danh sách BUY của công thức 27 chỉ báo:

| Tình huống | Giá mua | Nếu đặt chờ thì |
|---|---|---|
| Tối hôm trước mã vừa lên BUY và có lệnh chờ | Giữ nguyên lệnh đó suốt phiên | — |
| VN-Index thấp hơn đỉnh 60 phiên từ 8% | Giá hiện tại | −0,15% sau 5 phiên (t −1,0), −0,20% sau 20 phiên (t −2,1) |
| Hôm trước đã là BUY | Giá hiện tại | +0,03% đến +0,13%, tùy đã BUY mấy phiên (t 0,5 đến 2,0) |
| Lên BUY ngay trong phiên | Giá hiện tại | −0,42% (t −3,0); 245 lượt trong 47 phiên |
| Lên thẳng STRONG BUY | Giá hiện tại | −0,21% nếu chờ tới 3 phiên (t −2,1) |
| **Lên BUY lần đầu ở lượt chốt** | **Đặt chờ thấp hơn 0,5 ATR trong phiên kế tiếp** | **+0,03% (t 0,5); 929 lượt, khớp 43%** |

**Đặt chờ gần như không còn lời thêm.** Với danh sách BUY của bản 19 chỉ báo, con số này là +0,15% (t 3,0); với danh sách mới chỉ còn +0,03%. Luật được giữ vì đo trên sáu danh sách BUY khác nhau (ba đời v5.0, ba bản v4) đều không âm, từ +0,03% đến +0,15%. Hãy coi đây là cách đặt lệnh, không phải nguồn lời. Mã đã BUY từ hôm trước cũng vậy: 5.456 lượt chưa tăng nhanh thì chờ hay không đều như nhau (0,00%), nên không thêm luật cho chúng.

Lệnh chờ không khớp thì mua ở giá đóng cửa của phiên đó, kể cả khi mã không còn nhãn BUY: 169 lượt như vậy vẫn hơn thị trường 0,22% sau 5 phiên (t 0,6) và 1,82% sau 20 phiên (t 2,1). Nếu huỷ lệnh thay vì mua thì cả chính sách kém mua ngay 0,25% sau 20 phiên (t −1,9). Thiếu phiên trước chấm cùng công thức, thiếu ATR hoặc VN-Index thì dùng giá hiện tại.

**Cắt lỗ và chốt lời.** Cắt lỗ thấp hơn giá mua 3 ATR; bán một nửa ở +5 ATR, nửa còn lại ở +8 ATR; giữ nhiều nhất 20 phiên. Bán xong nửa đầu thì dời mức cắt lỗ của phần còn lại lên giá mua. Mức giá làm tròn theo bước giá của sàn. Đo trên 9.030 lượt BUY, đã trừ 0,40% phí, chỉ được bán từ phiên thứ hai sau khi mua (T+2):

| Cắt lỗ; chốt lời (ATR) | Hơn thị trường | t | Lượt lời | Lượt bị cắt lỗ | 5% lượt xấu nhất | Giữ trung bình |
|---|---:|---:|---:|---:|---:|---:|
| 1,5; 2 và 3 (cách cũ) | +0,34% | 2,8 | 50% | 57% | −6,4% | 8 phiên |
| 3; 4 và 6 | +1,20% | 5,1 | 53% | 30% | −9,7% | 16 phiên |
| **3; 5 và 8 (đang dùng)** | **+1,41%** | 5,3 | 52% | 29% | −9,7% | 16 phiên |
| Không cắt, không chốt, giữ 20 phiên | +2,28% | 4,8 | 55% | — | −11,3% | 20 phiên |

Riêng 1.478 lượt STRONG BUY, cách đang dùng hơn thị trường 2,19% (t 3,3). Riêng 1.141 lượt vừa lên BUY thì chỉ 0,41% (t 1,4), chưa chắc khác 0.

Mức cũ quá sát: 57% số lượt bị cắt lỗ trước khi kịp tăng. **Mức mới rộng gấp đôi** (3 ATR là khoảng 7,4% giá ở mã trung bình), nên muốn chịu lỗ cùng số tiền như trước thì mua một nửa khối lượng.

Các khoảng cách nằm ở khối `trade_plan` của profile trong `config/ssi_independent.json`. Đổi khối này là đổi được cách đặt, không phải sửa code.

**Vì sao giá mua của v5.0 lúc này vẫn trùng v4.19.** Mức rơi dùng cho ngày 25/12 là 11,4%, nên cả 20 mã BUY trở lên đều rơi vào dòng "từ 8%". Giá mua sẽ khác khi thị trường hồi lên trên mức đó và có mã vừa lên BUY ở lượt chốt; còn cắt lỗ và chốt lời thì đã khác ngay. Ví dụ BID ngày 25/12, giá 23,00, cả hai bản đều chấm BUY: v4.19 cắt lỗ 22,09, chốt 24,21 và 24,81; v5.0 cắt lỗ 21,20, chốt 26,00 và 27,85.

Theo dõi trên lượt thật (ADR-074): mỗi lượt SSI đi lại mọi lượt BUY theo đúng kế hoạch này. Bộ đo kiểm lệnh chờ có khớp không, bán từ T+2, trừ 0,4% phí, rồi so với mua ngay ở mức cũ 1,5 / 2 / 3 ATR và với giữ 20 phiên. Kết quả nằm ở đầu tab Phân tích, bảng "Kế hoạch mua chạy trên lượt BUY thật". Lượt chưa bán xong tính theo giá đóng cửa gần nhất; dưới 100 lượt đã đóng thì bảng ghi là số tạm. Phần "chạm chốt lời hay cắt lỗ" bên dưới bảng đó vẫn chỉ đếm khoảng 10 phiên.

## Vì sao chọn và bỏ từng chỉ báo

Đo bằng cách tính lại mọi chỉ báo cho 100 mã trên giá SSI và BCTC công bố trễ 45 ngày, chỉ dùng số đã có tại ngày chấm. Kỳ khám phá: trước 01/04/2026. Kỳ kiểm chứng: từ 01/04/2026.

**Mười hai chỉ báo có từ trước ADR-064** (IC toàn kỳ, trong ngoặc là IC kỳ kiểm chứng; dấu đã đổi theo chiều chấm điểm). Tám chỉ báo thêm sau có bảng riêng ở trên:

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

**Các chỉ báo trong phiên** đo riêng trên số chụp trong phiên đã lưu từ 24/06 đến 24/12/2026 (113 phiên, 525 lượt; khối ngoại có 80 phiên, mua chủ động 95, sổ lệnh 107), toàn bộ nằm trong kỳ kiểm chứng. Lợi nhuận tính từ giá lúc chụp; trong ngoặc là t:

| Chỉ báo | Lượt trong phiên: tới giá đóng cửa | 1 phiên | 5 phiên | 20 phiên | Lượt chốt: 1 phiên | 5 phiên |
|---|---:|---:|---:|---:|---:|---:|
| Khối ngoại | +0,077 (6,1) | +0,049 (4,7) | +0,022 (1,8) | +0,025 (2,1) | +0,002 (0,1) | −0,008 (−0,5) |
| Mua chủ động | +0,048 (5,1) | +0,047 (3,6) | +0,075 (4,1) | +0,057 (4,3) | +0,006 (0,4) | +0,066 (2,6) |
| Bid/Ask so với 50% (cách cũ) | +0,025 (4,9) | +0,013 (1,4) | −0,017 (−1,0) | −0,043 (−2,5) | +0,013 (0,9) | −0,018 (−0,8) |
| **Bid/Ask so với mức thường của mã** | **+0,053** (12,4) | **+0,039** (6,1) | +0,017 (2,5) | 0,000 (0,0) | +0,022 (1,8) | +0,007 (0,6) |
| **Tường thanh khoản so với mức thường** | **+0,036** (7,1) | **+0,034** (5,4) | +0,014 (1,7) | −0,001 (−0,1) | +0,029 (2,6) | +0,010 (0,8) |
| Cả nhóm trước đây, tỷ lệ 3-2-1 | +0,086 (7,3) | +0,055 (5,2) | +0,031 (2,1) | +0,028 (2,4) | +0,007 (0,4) | +0,004 (0,2) |
| **Cả nhóm hiện nay, tỷ lệ 3-2-1-1** | **+0,096** (8,6) | **+0,065** (6,8) | **+0,042** (2,9) | **+0,037** (2,8) | +0,012 (0,7) | +0,014 (0,7) |

Đọc bảng này: thông tin trong phiên có giá trị khi quyết định **trong phiên**, và hết nhanh. So với mức thường của chính mã thì Bid/Ask dự báo tốt gấp đôi cách cũ và không còn ngược dấu về dài. Nhưng phần lớn giá trị của sổ lệnh nằm ngay sau lúc chụp: nếu tới lượt sau mới mua thì IC 1 phiên của Bid/Ask chỉ còn +0,011 (t 1,8) và của tường thanh khoản +0,014 (t 2,1), trong khi cả nhóm còn +0,042 (t 4,2). Vì vậy mỗi chỉ báo sổ lệnh chỉ nhận 1 trong 7 điểm của nhóm.

Các chỉ báo **chưa được kỳ kiểm chứng xác nhận**: P/B, LNST so với cùng kỳ, Vị trí 52 tuần và Giao dịch nội bộ. Bỏ hẳn nhóm Định giá thì IC 5 phiên của kỳ kiểm chứng còn tăng từ +0,143 lên +0,150, trong khi IC toàn kỳ giảm từ +0,130 còn +0,126. Bỏ nhóm Tăng trưởng lợi nhuận hoặc nhóm Chất lượng doanh nghiệp thì IC toàn kỳ gần như không đổi (+0,129 và +0,130). Ba nhóm này được giữ để đủ chủ đề, với trọng số thấp hơn trước; đây là các chỗ cần đo lại trước tiên. Hạ thêm một nửa hai nhóm Định giá và Tăng trưởng lợi nhuận thì IC toàn kỳ gần như không đổi (+0,002, t 0,7), riêng từ 04/2026 tăng 0,008 (t 2,0); chưa làm vì phần tăng chỉ thấy ở một kỳ.

**Bị bỏ khỏi điểm.** Trong 14 chỉ báo v4 đo được, không chỉ báo nào có t từ 2 trở lên ở mốc 5 phiên:

| Chỉ báo v4 | IC 5 phiên (t) | Lý do |
|---|---:|---|
| Williams %R, Bollinger | −0,011 / −0,015 | Không dự báo sau 5 phiên; hai chỉ báo trùng nhau 0,67. Nhóm Rơi sâu dùng hai thước đo 60 phiên thay cho chúng |
| Bối cảnh thị trường | — | Mọi mã cùng một số nên không xếp hạng được. Nhãn regime cũng không báo trước VN-Index: 5 phiên sau nhãn UPTREND +0,71%, DOWNTREND +0,39%, SIDEWAYS −0,17% |
| Khối lượng so với 4 phiên trước (`of_phasefix`, trước 29/12/2026 web gọi là "áp lực lệnh") | −0,003 | So khối lượng hôm nay, quy ra cả phiên, với bình quân 4 phiên trước; không phân biệt mua hay bán: lượt chốt 25/12/2026 có 29 mã được v4.17 cộng điểm, trong đó 13 mã giảm giá và 19 mã có số lệnh mua chủ động ít hơn số lệnh bán chủ động. Chỉ báo trước được 1 phiên (+0,021, t 3,5), từ 3 phiên thì mất |
| Khối ngoại ròng | −0,002 | Đo ở lượt chốt: không khác 0 ở mọi mốc từ 1 đến 20 phiên (t từ −1,6 đến +0,3); thử thêm 20 cách tính khác cũng vậy. Trong phiên thì có tác dụng, nên từ ADR-059 vào lại trong nhóm Dòng tiền trong phiên |
| Khối lượng đột biến, dòng tiền doanh nghiệp | +0,004 / −0,003 | Không khác 0. Từ ADR-064, v5.0 chấm khối lượng theo chiều ngược lại (Khối lượng co lại) |
| Độ giãn EMA200, sức mạnh tương đối đảo chiều | +0,003 / −0,005 | Không khác 0 |
| D/E, thanh toán hiện hành (trong `fund_core`) | −0,034 (−2,5) / −0,020 (−1,7) | v4 cộng điểm cho nợ thấp và thanh khoản cao; trên mẫu này, mã được cộng lại kém hơn |
| Giao dịch nội bộ (công thức v4) | +0,0005 (0,0) | Đo được 237 phiên, không khác 0. Từ ADR-064 có mặt lại ở mức 3% để đủ chủ đề |

## Bốn chỉ báo đang theo dõi, chưa vào điểm

Từ ADR-066, mỗi lượt pipeline tính thêm bốn chỉ báo quen dùng mà v5.0 chưa có, ghi vào sổ và đo với lợi nhuận về sau. Không bản nào chấm điểm bằng chúng.

| Chỉ báo | Cách tính | Tốt khi | Nếu vào điểm thì đứng ở đâu |
|---|---|---|---|
| Đà giá ngắn | Xếp hạng 100 mã theo từng số trong bốn số rồi lấy trung bình: sức mạnh so với VN-Index 63 phiên, giá so với trung bình 50 phiên, vị trí trong kênh giá 55 phiên (Donchian), MACD chia cho giá | Cao | Nhóm riêng 5% khi thị trường yên; giảm dần khi VN-Index thấp hơn đỉnh 60 phiên từ 5%, về 0 từ 10% |
| P/S thấp so trong ngành | Doanh thu 4 quý chia vốn hóa, xếp hạng trong nhóm ngành như nhóm Chất lượng doanh nghiệp | Cao (P/S thấp) | Định giá, 2 điểm |
| P/E theo lãi bình quân 5 năm | Lãi ròng bình quân của 5 năm tài chính gần nhất chia vốn hóa; thiếu một năm thì bỏ trống | Cao (P/E thấp) | Định giá, 2 điểm |
| MAX | Mức tăng của phiên mạnh nhất trong 21 phiên | Thấp | Rủi ro thấp, 2 điểm |

- **Đọc kết quả:** `ic.json` trên nhánh `serving-ssi`, mục `watched_indicators`. `counted_days` là số phiên đã đếm được cho điều kiện dưới đây. Web chưa có bảng cho phần này.
- **Điều kiện để trình chủ dự án:** đủ 30 phiên có kết quả 5 phiên; ở cả mốc 5 và 10 phiên, IC đứng một mình lớn hơn 0 và IC của v5.0 không kém đi khi thêm vào. Đà giá ngắn chỉ đếm phiên thị trường yên.
- **Giới hạn:** ở mốc 30 phiên, một chỉ báo ngẫu nhiên vẫn đạt điều kiện này 24–35% số lần, nên mốc đó chỉ loại được chỉ báo hỏng rõ. Khoảng 60 phiên thì P/S và MAX mới tách rõ khỏi ngẫu nhiên; đà giá ngắn thì không tách được. Số đo đầy đủ ở ADR-066.
- Đổi công thức v5.0 giữa chừng thì phần này cũng đếm lại từ đầu, vì phải so với đúng công thức đang chạy.

## Kết quả so với v4 trên cùng dữ liệu

| | v5.0 (27 chỉ báo) | v5.0 bản 26/12 (19 chỉ báo) | v4.17 | v4.18 | v4.19 |
|---|---:|---:|---:|---:|---:|
| IC 5 phiên, 501 phiên (t) | **+0,130** (10,7) | +0,117 (9,9) | −0,002 | −0,004 | +0,004 |
| IC 5 phiên, kỳ kiểm chứng | **+0,143** (8,0) | +0,121 (7,2) | −0,024 | −0,026 | −0,010 |
| IC 20 phiên, 486 phiên (t) | **+0,213** (10,7) | +0,187 (9,8) | +0,011 | +0,004 | +0,008 |
| Rổ BUY, lời ròng so với thị trường sau 5 phiên | **+0,53%** (t 5,5) | +0,40% (t 4,1) | −0,33% | −0,44% | −0,05% |
| 20% điểm cao nhất, sau 5 phiên | **+0,54%** (t 5,9) | +0,47% (t 5,4) | −0,28% | −0,40% | −0,23% |
| Riêng STRONG BUY, sau 5 phiên | **+1,01%** (t 4,2) | +0,89% (t 3,7) | −0,52% (t −2,4) | −0,62% (t −3,1) | −0,37% (t −4,2) |
| Rổ BUY phải thay mỗi 5 phiên | 40% | 41% | 66% | 58% | 24% |

Phần hơn của bản 27 so với bản 19 chỉ báo: IC tăng 0,013 sau 5 phiên (t 2,8), 0,018 sau 10 phiên (t 2,9), 0,027 sau 20 phiên (t 2,8), và tốt hơn ở 7 trong 9 quý.

Lời ròng đã trừ 0,40% phí và thuế một vòng, theo đúng luật của sổ danh mục giấy (`config/paper_portfolio.json`). Bảng này đo lượt chốt. Nhóm Dòng tiền trong phiên chưa đủ hai năm số liệu nên không có trong hai cột v5.0; Tự doanh chỉ có ở 89 phiên, Giao dịch nội bộ ở 207 phiên. Trọng số được chia lại cho các nhóm còn lại, đúng cách scorer xử lý khi thiếu dữ liệu.

**Riêng chín tháng gần nhất (từ 04/2026), hai bản v5.0 lời ngang nhau ở phía mua:**

| Sau phí, so với thị trường | 19 chỉ báo | 27 chỉ báo |
|---|---:|---:|
| Rổ BUY sau 5 phiên / 20 phiên | +0,64% / +2,10% | +0,62% / +2,06% |
| 20% điểm cao nhất sau 5 phiên / 20 phiên | +0,67% / +1,87% | +0,64% / +2,00% |
| Riêng STRONG BUY sau 5 phiên / 20 phiên | +1,25% / +4,29% | +1,45% / +3,61% |

Phần tốt lên nằm ở **nửa dưới** danh sách. 20% mã điểm thấp nhất kém trung bình 0,63% sau 5 phiên (bản 19 chỉ báo: 0,39%; t của phần chênh −2,8) và 2,23% sau 20 phiên (trước là 1,25%; t −4,7). Nói cách khác, gần đây công thức mới tránh mã yếu tốt hơn, còn chọn mã để mua thì ngang bản trước.

**Riêng 83 phiên VN-Index thấp hơn đỉnh từ 8%:**

| Sau phí, so với thị trường | 19 chỉ báo | 27 chỉ báo |
|---|---:|---:|
| Rổ BUY sau 5 phiên | +0,53% (t 4,1) | +0,57% (t 4,2) |
| Rổ BUY sau 20 phiên | +1,75% (t 2,1) | +1,97% (t 1,9) |
| 20% điểm cao nhất sau 5 phiên | +0,76% (t 6,4) | +0,67% (t 5,3) |

**Ở các lượt trong phiên** (113 phiên 24/06–24/12/2026, t của phần chênh):

| | 19 chỉ báo | 27 chỉ báo | t |
|---|---:|---:|---:|
| IC tới giá đóng cửa cùng phiên | +0,073 | **+0,091** | 4,8 |
| IC 1 phiên | +0,075 | **+0,089** | 3,6 |
| IC 3 phiên | +0,097 | **+0,110** | 2,3 |
| IC 5 phiên | +0,120 | **+0,136** | 2,5 |
| IC 20 phiên | +0,160 | **+0,201** | 4,5 |
| Mua mã BUY trở lên, hơn trung bình sau 5 phiên, chưa trừ phí | +0,73% | +0,75% | — |

- **Giá phải trả: nhãn đổi nhiều hơn.** Giữa hai lượt liền nhau trong ngày, 8,7% số mã đổi nhãn (trước là 6,4%), và 91% mã BUY còn BUY ở lượt sau (trước là 94%). Giữa hai phiên liền nhau là 14,8% (trước là 13,5%).
- **Vì sao Dòng tiền trong phiên 10%.** Tăng tiếp lên 12% thì IC trong phiên còn nhích thêm, nhưng cứ 100 mã BUY thì 11 mã mất nhãn ngay lượt sau.
- **Rơi sâu kéo phần dự báo tới cuối ngày xuống** ở các phiên nó có trọng số, vì mã đã rơi sâu thường còn yếu tới hết phiên (IC riêng của nhóm −0,095, t −5,6). Đo ở ADR-060, từ 3 phiên trở đi thì không còn thiệt.
- **Nhãn Tin cậy CAO hiếm hơn.** Nhãn này cần 6 trong 11 nhóm cùng chiều (6 trong 12 khi Rơi sâu có trọng số). Lượt chốt 25/12 có 15 trong 20 mã BUY trở lên đạt; bản 19 chỉ báo là 23 trong 25. Trên hai năm, mã BUY có nhãn CAO hơn trung bình 0,83% sau 5 phiên khi chưa trừ phí, các mã BUY khác 0,53% (t của phần chênh 1,2).
- **STRONG BUY hiếm:** 2,9% số lượt chấm; 146 trong 501 phiên không có mã nào. Lời ròng +3,20% sau 20 phiên (t 3,5).
- **Đều theo thời gian và theo ngành.** IC dương ở cả 9 quý và ở 80% số phiên. Bỏ ngân hàng, bỏ chứng khoán hoặc chỉ so trong từng ngành thì IC vẫn từ +0,109 trở lên, riêng kỳ kiểm chứng từ +0,108.
- **Trọng số có chọn khéo không?** Đặt trọng số nhóm ngẫu nhiên 150 lần thì 90% cho IC từ +0,067 đến +0,116, giữa là +0,092. Vậy phần lớn kết quả đến từ bộ chỉ báo. Phần từ +0,092 lên +0,130 đến từ việc chọn trọng số trên chính dữ liệu này, nên là phần dễ mất nhất.
- **Nhóm nào đáng giá nhất.** Bỏ Rủi ro thấp hoặc Rơi sâu thì IC 5 phiên còn +0,116, bỏ Cung cầu đặt lệnh còn +0,117. Sau 20 phiên, bỏ Rủi ro thấp còn +0,183, bỏ Thanh khoản còn +0,194 (đủ nhóm là +0,213).

**v5.0 nghiêng mạnh về ngân hàng.** Ngân hàng là 18 trong 100 mã nhưng chiếm 43% rổ 20% điểm cao nhất và 67% số lượt STRONG BUY. Tách phần lời của rổ 20% ra:

| Cách so | Lời ròng sau 5 phiên | Riêng kỳ kiểm chứng |
|---|---:|---:|
| So với toàn thị trường (số chính thức) | +0,54% (t 5,9) | +0,64% (t 5,8) |
| Từng mã so với đúng ngành của nó | +0,33% (t 5,3) | +0,36% (t 4,0) |
| Bỏ hẳn ngân hàng, so với các mã còn lại | +0,67% (t 6,5) | +0,55% (t 3,9) |

Tính trước phí, khoảng một phần ba phần lời đến từ việc nghiêng ngành (0,66% còn 0,45%), phần còn lại là chọn đúng mã. Khi dùng điểm này để mua thật nên đặt trần tỷ trọng cho mỗi ngành.

## Đọc các con số này thế nào cho đúng

1. **Kỳ vọng thực tế thấp hơn.** Công thức được chọn sau khi đã nhìn cả hai kỳ. Với mười chỉ báo đầu, lặp lại đúng quy trình chọn mà mỗi quý chỉ dùng số của quá khứ thì IC 5 phiên là **+0,042 đến +0,057**. Các chỉ báo thêm sau cũng được chọn khi đã nhìn kỳ kiểm chứng; riêng lần ADR-064 đã thử khoảng 200 cách tính. Vì vậy phần tăng từ +0,092 (mười chỉ báo đầu) lên +0,130 chưa chắc giữ được. Hãy kỳ vọng khoảng +0,04 đến +0,06, không phải +0,13.
2. **Rơi sâu mới được thử qua 8 đợt.** Mốc 5% và 10% cũng chọn sau khi đã nhìn cả 8 đợt đó. Nếu thị trường rơi tiếp mà không bật lại, nhóm này không giúp.
3. **Bài học của v4.19.** Trọng số v4.19 được chọn trên 21 phiên với IC +0,222 trong mẫu; đo trên 501 phiên chỉ còn +0,004.
4. **Thiên lệch sống sót.** Danh sách 100 mã là danh sách hiện nay; mã đã rớt khỏi danh sách không có trong mẫu.
5. **Lời tương đối, không phải lời tuyệt đối.** Trong kỳ kiểm chứng thị trường giảm trung bình 0,54% mỗi 5 phiên, nên hơn thị trường không có nghĩa là có lãi.
6. **Vài phần còn ít số liệu:** khối ngoại trong phiên 80 phiên, Tự doanh 89, mua chủ động 95, sổ lệnh 107, Giao dịch nội bộ 207. Bốn phần đầu đều nằm trong một giai đoạn thị trường. Đây là phần cần theo dõi trước tiên khi có số forward.
7. **v4 đo lại không trọn vẹn.** Tự doanh, giao dịch nội bộ và tường thanh khoản của v4 không có đủ số lịch sử. Điểm dựng lại khớp sổ dự báo ở mức tương quan 0,92 (v4.17), 0,98 (v4.18) và 0,98 (v4.19).

## Chạy thử diễn ra thế nào

- Mỗi lượt, pipeline chấm v5.0 trên cùng dữ liệu với ba bản kia và ghi vào sổ dự báo với tên `ssi-v5.0-shadow-independent`.
- Web có thêm một cột, một bản trong ô chọn và nhãn "chạy thử". Danh sách, thứ tự và số đếm của tab Hôm nay mặc định vẫn chỉ theo các bản đang dùng.
- Muốn xem riêng mã v5.0 chọn: tab **Hôm nay**, ô "Theo … bản đang dùng", chọn "Theo SSI v5.0". Hoặc tab **Mua**, chọn bản SSI v5.0.
- Khi chọn v5.0, web mở giao diện riêng "Bàn giao dịch" (ADR-067), chỉ hiện 27 chỉ báo và 12 nhóm của nó, kèm phần của từng nhóm trong điểm và số điểm nhóm đó góp vào. Tab Mua đặt danh sách mã, biểu đồ, kế hoạch mua và 12 nhóm trên một màn. Hai đèn nằm cạnh nhãn ở tab Hôm nay, tab Mua và trang chi tiết; tab Mua sắp xếp được theo số đứng sau hai đèn. Kế hoạch mua hiện ở phần mở rộng của tab Hôm nay, ở tab Mua (cả trên biểu đồ) và trang chi tiết. Chọn bản khác thì quay về giao diện cũ.
- Bấm vào một nhóm ở phần "Vì sao … điểm" thì hiện từng chỉ báo của nhóm với con số đo được ("P/B = 1,18"), câu đọc số đó, số điểm và mức tối đa. Nền xanh là được cộng điểm, đỏ là bị trừ, xám là không cộng không trừ; luôn có dấu và hình ▲▼– đi kèm (ADR-076).
- Ở tab Mua, bấm vào một nhóm thì biểu đồ chỉ còn nến, giá và thứ nhóm đó đo, đặt cạnh **mức giữa** (nét đứt), là mức mà điểm đổi từ cộng sang trừ. Xanh là phía được cộng, đỏ là phía bị trừ. Bấm lại nhóm đó hoặc bấm "Đơn giản" thì về kế hoạch mua. Trên điện thoại, biểu đồ của nhóm mở ngay dưới nhóm (ADR-077). Thời đoạn đang xem (20, 40, 60… phiên) giữ nguyên khi đổi nhóm; mốc nào nằm ngoài thời đoạn đó thì tên đứng ở mép biểu đồ (ADR-081).
- Năm nhóm có thêm cột từng phiên hoặc từng quý ở dưới giá: đặt lệnh, dòng tiền trong phiên, tự doanh, nội bộ, lợi nhuận. Cột đậm là phần đã vào điểm, cột nhạt là để so, vạch liền là con số đã chấm. Phiên trống là nguồn chưa có số; với nhóm đặt lệnh, điểm khi đó tính bằng các phiên còn lại (ADR-078, ADR-079).
- Khi đang ở kế hoạch mua, biểu đồ vẽ đỉnh và đáy 52 tuần, đường thẳng 20 phiên và vùng nén giá. Đường Supertrend bật sẵn ở chế độ Nâng cao. Ô "Chọn tất cả" bật hoặc tắt cả bảy lớp vẽ. Không vẽ EMA hay Bollinger vì v5.0 không chấm chúng.
- Chỉ dòng chấm theo công thức hiện tại (`ssi-v5-signal-defs-6`, từ phiên 04/01/2027) mới được tính vào số forward. Dòng cũ hơn giữ nguyên trong sổ, mở ra vẫn hiện đúng 5, 7 hoặc 10 nhóm của lúc đó.
- Mười số đầu vào lấy từ thư viện (đứng giá, giá sàn, tỷ lệ phiên tăng, Hurst, choppiness, squeeze, R², NIM, số ngày thu tiền, chu kỳ tiền mặt) khai báo `stage: shadow` trong `config/ssi_features.json` và chỉ v5.0 được chấm bằng chúng.
- Bid/Ask và tường thanh khoản cần sổ lệnh thô của 10 phiên trước, nên phải giữ ít nhất 15 phiên sổ lệnh thô (`docs/DATA_RETENTION.md`). Mã có chưa đủ 4 phiên thì hai chỉ báo này bỏ trống.
- v5.0 lỗi thì lượt chạy vẫn công bố ba bản kia, và GitHub mở một issue nhắc chủ dự án kèm lý do (ADR-061).

## Điều kiện lên bản chính

Chủ dự án quyết định; hệ thống không tự đổi. Số đọc ở tab Chất lượng (IC). Từ 01/01/2027, v5.0 được giữ lại và chỉ cải tiến thêm, nên không còn mốc dừng (ADR-080). Hai mốc:

| Mốc | Dùng để | Điều kiện |
|---|---|---|
| **30 phiên** có kết quả 5 phiên (khoảng 26/02/2027) | Đợt cải tiến đầu tiên | Trình chủ dự án từng thay đổi kèm số. Nếu IC 5 phiên âm **và** nhóm 20% điểm cao nhất lỗ sau phí thì sửa công thức là việc làm trước tiên |
| **100 phiên** (khoảng 09/06/2027) | Lên bản chính | Đủ cả ba: IC 5 phiên ≥ +0,02; IC cao hơn v4.19 trên cùng phiên; nhóm 20% điểm cao nhất lời sau phí |

Hai ngày trên tính từ khi v5.0 đếm lại ngày 04/01/2027 (ADR-079), gồm 5 phiên chờ kết quả đầu tiên và ngày nghỉ, với giả định sàn nghỉ Tết 04–10/02 (HOSE chưa công bố lịch). Ngày ước tính hiện trên web sớm hơn vì chưa tính các ngày này.

**Giữa hai đợt thì làm gì.** Hiển thị, dữ liệu và báo động sửa lúc nào cũng được, không phải đếm lại. Lỗi làm sai điểm thì sửa ngay, chấp nhận đếm lại. Thêm, bớt chỉ báo hay đổi trọng số thì gom lại, đổi một lần ở mỗi đợt; đợt nào đổi công thức thì mốc 100 phiên đếm lại từ đợt đó. Danh sách ứng viên và số đo ở ADR-080.

**Vì sao không lên bản chính ngay ở mốc 30 phiên.** Lấy 501 phiên đã đo, trượt từng cửa sổ và xem công thức nào qua được cả ba điều kiện:

| Công thức | 30 phiên | 60 phiên | 100 phiên |
|---|---:|---:|---:|
| Tốt ở mức kỳ vọng (IC thật +0,05) | 59% | 62% | **81%** |
| Vô dụng (IC thật bằng 0) | 27% | 27% | **15%** |
| v4.17 (đo được là không xếp hạng được) | 15% | 19% | 18% |
| v4.18 (đo được là không xếp hạng được) | 24% | 14% | 2% |

Ở mốc 30 phiên, một công thức vô dụng vẫn đỗ hơn một phần tư số lần. Tỷ lệ ở mốc 100 phiên là ước lượng thô, vì 501 phiên chỉ chứa 5 cửa sổ 100 phiên không chồng nhau.

Lên bản chính là một thay đổi riêng, có ADR riêng: đổi `version`, bỏ `stage: shadow` của profile và đưa mười số lấy từ thư viện thành trường production. Code chặn việc đặt một bản còn nhãn chạy thử làm bản chính.
