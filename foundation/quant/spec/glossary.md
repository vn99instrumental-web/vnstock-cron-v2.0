# Tên gọi và định nghĩa dễ hiểu

File này là nơi duy nhất chứa **tên gọi** và **lời giải nghĩa bằng tiếng Việt thường** của mọi mục trong thư viện
`ssi_quant`. `scripts/ssi_quant/registry.py` đọc các bảng dưới đây để sinh `catalog.json`; trang `/thu-vien` hiển thị đúng
những dòng này. Công thức không nằm ở đây mà ở các file spec khác cùng thư mục.

## 1. Quy ước viết

- **Tên**: tên quen gọi. Chỉ báo có tên viết tắt nổi tiếng thì viết tắt đứng trước (`RSI – …`). Không trùng tên trong cùng
  một nhóm. Hai nhóm `features` và `risk` có nhiều thước đo trùng tên nên ghi thêm "(từng phiên)" hoặc "(cả giai đoạn)".
- **Tên quốc tế**: tên tiếng Anh để tra sách và tài liệu công khai.
- **Là gì**: hàm đo cái gì, bằng lời, không công thức. Số phiên nêu trong câu là giá trị mặc định.
- **Cách đọc**: số cao, thấp, dương, âm nghĩa là gì. Đây là **cách đọc phổ biến trên thị trường**, không phải khuyến nghị và
  không phải luật chấm điểm của SSI. Hàm nào đang vào điểm SSI thì xem mục "Nơi dùng" trên trang chi tiết.
- Con số nêu trong câu (tần suất mẫu nến, 9 mã mẫu…) đo trên bộ golden `vnstock_quant-1.3.0`: 9 mã × 756 phiên.
- Viết lời của dự án, không chép tài liệu của nhà cung cấp.
- Thêm hàm mới vào thư viện thì thêm một dòng ở đây; `tests/test_ssi_quant_catalog.py` đỏ nếu thiếu tên, thiếu định nghĩa,
  hoặc còn dòng của hàm đã bỏ.

## 2. Nhóm

| Nhóm | Lời giải thích |
|---|---|
| `ta` | Các phép tính quen thuộc từ giá và khối lượng: RSI, MACD, dải Bollinger, các đường trung bình. Số phiên nêu trong lời giải nghĩa là mặc định, đổi được khi gọi hàm. |
| `cdl` | 61 hình dạng nến có tên. Thân nến là khoảng giữa giá mở cửa và đóng cửa; bóng nến là phần giá đi xa hơn thân. Kết quả 100 là nghiêng về tăng, −100 là nghiêng về giảm, 0 là không có mẫu. Hàm chỉ nhận hình dạng, không xét trước đó giá đang tăng hay giảm. |
| `candles` | Nến Heikin Ashi và năm kiểu phiên dễ nhận: nến nằm trong, nến trùm, nến từ chối giá, phiên hẹp nhất 4 hoặc 7 phiên. |
| `features` | Tính cách của một cổ phiếu, mỗi phiên một con số, nhìn lại một khoảng phiên: dao động nhiều hay ít, dễ mua bán không, đi theo VN-Index tới đâu. |
| `risk` | Chấm cả một giai đoạn của cổ phiếu, danh mục hoặc chiến lược bằng một con số: lời bao nhiêu, rủi ro ra sao, so với thị trường thế nào. |
| `fa` | Tỷ số tính từ báo cáo tài chính: giá đắt hay rẻ, lời nhiều hay ít, nợ có an toàn không, lợi nhuận có thành tiền không. |
| `prices` | Chỉnh giá quá khứ khi có cổ tức, cổ phiếu thưởng hoặc quyền mua, để biểu đồ không bị gãy. |
| `micro` | Đọc từng lệnh khớp trong ngày để biết bên mua hay bên bán chủ động hơn. |
| `portfolio` | Đo lợi nhuận, chia tỷ trọng, kiểm rủi ro của danh mục và ước tính giá trị hợp lý của cổ phiếu. |
| `backtest` | Chạy thử chiến lược trên dữ liệu quá khứ theo luật giao dịch ở Việt Nam. |

## 3. Chỉ báo kỹ thuật (`ta`, 106)

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `ta.ac` | AC – Gia tốc của đà giá | Accelerator Oscillator | Chỉ báo AO trừ trung bình 5 phiên của chính nó, cho biết đà giá đang nhanh lên hay chậm lại. | Trên 0: đà tăng nhanh dần. Dưới 0: đà hãm lại. Thường đổi chiều sớm hơn AO. |
| `ta.ad` | A/D – Đường tích lũy/phân phối | Accumulation/Distribution Line | Cộng dồn khối lượng theo chỗ giá đóng cửa: đóng gần đỉnh phiên thì cộng, đóng gần đáy phiên thì trừ. | Nhìn hướng đi, không nhìn con số. Giá đi ngang mà đường này lên: gợi ý có lực gom. Giá lên mà đường này xuống: gợi ý bị xả. |
| `ta.adosc` | Chaikin Oscillator – Dao động tích lũy/phân phối | Chaikin A/D Oscillator | Đường tích lũy/phân phối (A/D): trung bình nhanh 3 phiên trừ trung bình chậm 10 phiên. | Vượt lên trên 0: lực gom đang mạnh lên. Rơi xuống dưới 0: lực xả đang mạnh lên. |
| `ta.adr` | ADR – Biên độ trung bình phiên | Average Daily Range | Khoảng cách trung bình giữa giá cao nhất và thấp nhất trong phiên, tính trên 14 phiên, có cả dạng tiền và dạng %. | ADR% bằng 3 nghĩa là mỗi phiên giá thường dao động khoảng 3%. Số càng lớn, cổ phiếu càng lắc mạnh. |
| `ta.adx` | ADX – Chỉ số sức mạnh xu hướng | Average Directional Index | Chấm xu hướng mạnh hay yếu trên thang 0–100, không phân biệt tăng hay giảm. Kèm hai đường +DI (lực tăng) và −DI (lực giảm). | Trên 25: có xu hướng rõ. Dưới 20: giá đi ngang. Muốn biết hướng thì xem +DI hay −DI đang nằm trên. |
| `ta.alligator` | Alligator – Cá sấu Bill Williams | Williams Alligator | Ba đường trung bình 13, 8 và 5 phiên (gọi là hàm, răng, môi), mỗi đường vẽ trễ lại vài phiên. | Ba đường quấn vào nhau: chưa có xu hướng. Tách xa, môi trên cùng và hàm dưới cùng: xu hướng tăng; thứ tự ngược lại: xu hướng giảm. |
| `ta.alma` | ALMA – Trung bình động Arnaud Legoux | Arnaud Legoux Moving Average | Đường trung bình dồn trọng số vào vùng gần phiên mới nhất theo hình chuông, vừa mượt vừa ít trễ. | Giá nằm trên đường và đường dốc lên: xu hướng tăng. Giá nằm dưới và đường dốc xuống: xu hướng giảm. |
| `ta.ao` | AO – Dao động Awesome | Awesome Oscillator | So đà ngắn hạn với đà dài hơn: trung bình 5 phiên trừ trung bình 34 phiên của giá giữa phiên. | Trên 0: ngắn hạn mạnh hơn dài hạn. Cắt từ âm lên dương thường được xem là tín hiệu tăng, chiều ngược lại là tín hiệu giảm. |
| `ta.apo` | APO – Chênh lệch hai đường trung bình | Absolute Price Oscillator | Trung bình EMA 12 phiên trừ EMA 26 phiên, tính bằng tiền. Giống MACD nhưng không có đường tín hiệu. | Dương: giá ngắn hạn cao hơn mặt bằng dài hơn. Vì tính bằng tiền nên không so được giữa các mã; muốn so thì dùng PPO. |
| `ta.aroon` | Aroon – Đỉnh/đáy mới cách đây bao lâu | Aroon Up / Down / Oscillator | Đỉnh và đáy của 14 phiên vừa xuất hiện hay đã lâu, quy về thang 0–100. | Aroon Up gần 100: vừa lập đỉnh. Aroon Down gần 100: vừa lập đáy. Up nằm trên Down: xu hướng tăng. |
| `ta.atr` | ATR – Biên độ dao động thực trung bình | Average True Range | Mỗi phiên giá thường đi một quãng bao nhiêu tiền, trung bình 14 phiên, tính cả khoảng trống giá so với hôm trước. | Càng lớn thì giá càng biến động. Hay dùng để đặt khoảng cách cắt lỗ, ví dụ 2 lần ATR. Không cho biết hướng tăng hay giảm. |
| `ta.bbands` | Dải Bollinger | Bollinger Bands | Đường trung bình giá ở giữa, kèm biên trên và biên dưới cách đường giữa 2 lần độ lệch chuẩn. Dải nở ra khi giá biến động mạnh, co lại khi giá lặng. | Chạm biên trên: giá cao so với mặt bằng gần đây. Chạm biên dưới: giá thấp. Dải co hẹp lâu thường đi trước một đợt biến động mạnh. |
| `ta.bbwp` | BBWP – Độ rộng Bollinger so với quá khứ | Bollinger Band Width Percentile | Dải Bollinger hôm nay rộng hay hẹp so với 252 phiên trước, xếp hạng trên thang 0–100. | Gần 0: giá lặng hiếm thấy, dễ sắp có đợt biến động mạnh. Gần 100: đang biến động mạnh nhất trong năm. |
| `ta.bears_power` | Bears Power – Sức mạnh bên bán | Bears Power (Elder-Ray) | Giá thấp nhất phiên trừ trung bình EMA 13 phiên: bên bán kéo giá xuống dưới mặt bằng được bao xa. | Càng âm: bên bán càng mạnh. Dương: đến đáy phiên cũng còn nằm trên trung bình, bên mua áp đảo. |
| `ta.bop` | BOP – Cân bằng mua bán trong phiên | Balance of Power | So thân nến với cả biên độ phiên để biết bên nào thắng phiên, thang −1 đến +1. | Gần +1: bên mua kiểm soát cả phiên. Gần −1: bên bán kiểm soát. Quanh 0: giằng co. |
| `ta.bulls_power` | Bulls Power – Sức mạnh bên mua | Bulls Power (Elder-Ray) | Giá cao nhất phiên trừ trung bình EMA 13 phiên: bên mua đẩy giá lên trên mặt bằng được bao xa. | Càng dương: bên mua càng mạnh. Âm: đến đỉnh phiên cũng còn nằm dưới trung bình, bên bán áp đảo. |
| `ta.bw_mfi` | BW MFI – Độ dễ đi của giá (Bill Williams) | Market Facilitation Index | Một đơn vị khối lượng làm giá đi được bao xa: biên độ phiên chia khối lượng. | Tăng cùng với khối lượng: giá chạy có tiền đi kèm. Tăng trong khi khối lượng giảm: giá chạy mà ít người theo. Đây không phải MFI – chỉ số dòng tiền. |
| `ta.cci` | CCI – Chỉ số kênh hàng hóa | Commodity Channel Index | Giá đang lệch khỏi trung bình 14 phiên bao xa so với mức lệch thường ngày. | Trên +100: giá mạnh khác thường. Dưới −100: giá yếu khác thường. Giữa hai mốc: bình thường. |
| `ta.cg` | CG – Trọng tâm của giá | Center of Gravity (Ehlers) | Tìm điểm cân bằng của giá trong 10 phiên, giống trọng tâm của một chiếc bập bênh; phản ứng gần như không trễ. | Đi lên: các phiên mới có giá cao hơn các phiên cũ. Dùng để tìm chỗ quay đầu ngắn hạn, không có mốc cao thấp cố định. |
| `ta.chandelier_exit` | Chandelier Exit – Mức thoát theo ATR | Chandelier Exit | Mức cắt lỗ bám theo giá: đỉnh 22 phiên trừ 3 lần ATR cho người đang giữ mua, đáy 22 phiên cộng 3 lần ATR cho người bán khống. | Giá đóng cửa xuống dưới mức thoát của bên mua: xu hướng tăng coi như gãy. |
| `ta.choppiness` | Choppiness – Mức độ giằng co | Choppiness Index | Giá đang chạy có hướng hay chỉ giằng co, đo trên thang 0–100. | Trên 61,8: giằng co, đi ngang. Dưới 38,2: đang chạy theo xu hướng. Không cho biết hướng tăng hay giảm. |
| `ta.cmf` | CMF – Dòng tiền Chaikin | Chaikin Money Flow | Khối lượng 20 phiên nghiêng về bên mua hay bên bán, xét theo chỗ giá đóng cửa trong biên độ phiên. Thang −1 đến +1. | Trên 0: nghiêng về mua. Dưới 0: nghiêng về bán. Càng xa 0 thì càng rõ; quanh 0 thì chưa nói lên điều gì. |
| `ta.cmo` | CMO – Dao động động lượng Chande | Chande Momentum Oscillator | So tổng mức tăng với tổng mức giảm của 9 phiên, thang −100 đến +100. | Trên +50: tăng rất mạnh (quá mua). Dưới −50: giảm rất mạnh (quá bán). Quanh 0: không có đà rõ. |
| `ta.connors_rsi` | ConnorsRSI – RSI ba trong một | Connors RSI (CRSI) | Trung bình của ba thứ: RSI 3 phiên, độ dài chuỗi phiên tăng hoặc giảm liên tiếp, và phiên hôm nay mạnh cỡ nào so với 100 phiên trước. | Thang 0–100, đổi rất nhanh. Trên 90: quá mua ngắn hạn. Dưới 10: quá bán ngắn hạn. |
| `ta.decreasing` | Giá thấp hơn n phiên trước | Decreasing | Ra 1 nếu giá đóng cửa thấp hơn giá n phiên trước (mặc định là phiên liền trước), ngược lại ra 0. | Dùng làm điều kiện lọc, ví dụ đếm số phiên giảm liên tiếp. |
| `ta.dema` | DEMA – Trung bình mũ kép | Double Exponential Moving Average | Đường trung bình EMA đã bù bớt độ trễ, bám giá nhanh hơn EMA cùng số phiên. | Giá trên đường: xu hướng tăng; dưới đường: xu hướng giảm. Nhanh hơn nên cũng dễ báo nhầm khi giá đi ngang. |
| `ta.demarker` | DeMarker – Lực nâng đỉnh và hạ đáy | DeMarker Indicator (DeM) | So mức nâng đỉnh với mức hạ đáy của 14 phiên để biết bên mua hay bên bán đang lấn, thang 0–1. | Trên 0,7: quá mua. Dưới 0,3: quá bán. |
| `ta.dist_ma_atr` | Khoảng cách tới EMA, đo bằng ATR | Distance from Moving Average in ATRs | Giá đang cách trung bình EMA 20 phiên bao nhiêu lần biên độ dao động thường ngày (ATR). | +2: giá cao hơn trung bình một quãng bằng 2 lần ATR. Càng xa 0, giá càng căng và càng dễ bị kéo về. |
| `ta.dm` | DM – Lực nâng đỉnh và hạ đáy | Directional Movement (+DM / −DM) | Hai đường đo lực nâng đỉnh (+DM) và lực hạ đáy (−DM) sau khi làm mượt 14 phiên. Là nguyên liệu để tính ADX. | +DM lớn hơn −DM: bên mua thắng thế. Tính bằng tiền nên không so được giữa các mã; muốn so thì xem +DI và −DI của ADX. |
| `ta.donchian` | Kênh Donchian | Donchian Channels | Biên trên là giá cao nhất, biên dưới là giá thấp nhất của 20 phiên, đường giữa là trung bình hai biên. | Giá chạm biên trên: vừa lập đỉnh 20 phiên. Chạm biên dưới: vừa lập đáy 20 phiên. Cách giao dịch theo phá đỉnh dựa vào kênh này. |
| `ta.efi` | EFI – Chỉ số lực Elder | Elder Force Index | Mức thay đổi giá nhân khối lượng, làm mượt 13 phiên: giá chạy xa kèm khối lượng lớn mới tính là có lực. | Dương: lực mua chiếm ưu thế. Âm: lực bán chiếm ưu thế. So với chính mã đó theo thời gian, không so giữa các mã. |
| `ta.ema` | EMA – Trung bình động lũy thừa | Exponential Moving Average | Trung bình giá trong đó phiên càng mới càng được tính nặng, nên bám giá nhanh hơn trung bình đơn giản (SMA). | Giá trên EMA: xu hướng tăng; dưới EMA: xu hướng giảm. EMA ngắn cắt lên EMA dài thường được xem là tín hiệu tăng, cắt xuống là tín hiệu giảm. |
| `ta.envelopes` | Đường bao trung bình động | Moving Average Envelopes | Đường trung bình giá kèm hai biên cách đều một tỷ lệ % cố định ở trên và dưới. | Giá ra ngoài biên trên: cao so với trung bình; ra ngoài biên dưới: thấp. Khác dải Bollinger ở chỗ độ rộng không đổi theo biến động. |
| `ta.eom` | EOM – Giá đi dễ hay khó | Ease of Movement | Giá đi được bao xa trên mỗi đơn vị khối lượng, trung bình 14 phiên. | Dương lớn: giá lên mà không cần nhiều khối lượng. Âm lớn: giá rơi dễ dàng. Quanh 0: nhiều khối lượng mà giá ít nhúc nhích. |
| `ta.fisher` | Fisher Transform – Biến đổi Fisher | Ehlers Fisher Transform | Kéo giãn vị trí của giá trong biên độ 9 phiên để chỗ đảo chiều hiện ra thành đỉnh nhọn, dễ thấy hơn. | Lên cao hoặc xuống thấp bất thường rồi cắt đường tín hiệu: dấu hiệu đảo chiều ngắn hạn. Không có mốc cố định. |
| `ta.fractals` | Fractal – Đỉnh và đáy cục bộ | Williams Fractals | Đánh dấu phiên có đỉnh cao hơn (hoặc đáy thấp hơn) 2 phiên trước và 2 phiên sau nó. Phải chờ đủ 2 phiên sau mới xác nhận. | Giá của đỉnh gần nhất hay được xem là mốc cản, giá của đáy gần nhất là mốc đỡ. |
| `ta.frama` | FRAMA – Trung bình động thích nghi fractal | Fractal Adaptive Moving Average | Đường trung bình tự chỉnh tốc độ: giá đi thẳng một hướng thì bám nhanh, giá giằng co thì gần như đứng yên. | Giá trên đường: xu hướng tăng; dưới đường: xu hướng giảm. Đường nằm ngang: chưa có hướng. |
| `ta.gator` | Gator – Độ mở của cá sấu Alligator | Gator Oscillator | Khoảng cách giữa ba đường của chỉ báo Alligator, vẽ thành hai cột ở trên và dưới mốc 0. | Hai cột dài ra: xu hướng mạnh lên. Hai cột ngắn lại: xu hướng yếu đi hoặc giá đi ngang. |
| `ta.highest` | Giá đóng cửa cao nhất n phiên | Highest Close over Period | Mức đóng cửa cao nhất của 14 phiên gần nhất, kể cả hôm nay. | Bằng đúng giá hôm nay: vừa lập đỉnh mới. |
| `ta.hl2` | HL2 – Giá giữa phiên | Median Price | Trung bình của giá cao nhất và thấp nhất trong phiên. | Đại diện cho mức giá của cả phiên. Là đầu vào của AO, Alligator và Supertrend. |
| `ta.hlc3` | HLC3 – Giá điển hình | Typical Price | Trung bình của giá cao nhất, thấp nhất và đóng cửa trong phiên. | Một con số đại diện cho cả phiên. Là đầu vào của CCI, MFI và VWAP. |
| `ta.hma` | HMA – Trung bình động Hull | Hull Moving Average | Đường trung bình ghép ba lớp để vừa mượt vừa rất ít trễ so với giá. | Nhìn lúc đường đổi từ dốc xuống sang dốc lên (và ngược lại). Phản ứng nhanh nên hợp với ngắn hạn. |
| `ta.ibs` | IBS – Vị trí đóng cửa trong phiên | Internal Bar Strength | Giá đóng cửa nằm ở đâu trong biên độ phiên: 0 là đúng đáy, 1 là đúng đỉnh. | Trên 0,8: đóng cửa sát đỉnh, bên mua thắng phiên. Dưới 0,2: đóng cửa sát đáy, bên bán thắng phiên. |
| `ta.ichimoku` | Ichimoku – Mây Ichimoku | Ichimoku Kinko Hyo (Ichimoku Cloud) | Bộ năm đường dựng từ đỉnh và đáy của 9, 26 và 52 phiên, trong đó hai đường tạo thành "đám mây" vẽ trước cho tương lai. | Giá trên mây: xu hướng tăng. Dưới mây: xu hướng giảm. Trong mây: chưa rõ. Mây càng dày, vùng cản hoặc vùng đỡ càng mạnh. |
| `ta.increasing` | Giá cao hơn n phiên trước | Increasing | Ra 1 nếu giá đóng cửa cao hơn giá n phiên trước (mặc định là phiên liền trước), ngược lại ra 0. | Dùng làm điều kiện lọc, ví dụ đếm số phiên tăng liên tiếp. |
| `ta.kama` | KAMA – Trung bình động thích nghi Kaufman | Kaufman's Adaptive Moving Average | Đường trung bình tự chỉnh tốc độ: giá đi một mạch thì bám sát, giá lắc qua lắc lại thì gần như đứng yên. | Giá trên đường: xu hướng tăng; dưới đường: xu hướng giảm. Đường nằm ngang: giá đang nhiễu, nên bỏ qua các lần cắt nhỏ. |
| `ta.kc` | Kênh Keltner | Keltner Channels | Trung bình EMA 20 phiên ở giữa, hai biên cách ra 2 lần biên độ dao động trung bình. | Giá vượt hẳn biên trên: tăng mạnh. Thủng biên dưới: giảm mạnh. Hay đặt cạnh dải Bollinger để tìm lúc giá bị nén (Squeeze). |
| `ta.kst` | KST – Đà giá tổng hợp nhiều kỳ hạn | Know Sure Thing (Pring) | Gộp mức tăng giá của bốn kỳ hạn 10, 15, 20 và 30 phiên thành một đường, kỳ dài được tính nặng hơn. | Trên 0: xu hướng tăng. Cắt lên đường tín hiệu: đà khỏe lên; cắt xuống: đà yếu đi. |
| `ta.linreg` | Hồi quy tuyến tính – Giá theo xu hướng | Linear Regression | Kẻ đường thẳng khớp nhất qua giá 14 phiên rồi lấy điểm cuối của đường đó, tức "giá đúng xu hướng" của hôm nay. | Giá thật cao hơn số này nhiều: đang chạy nhanh hơn xu hướng. Thấp hơn nhiều: đang chậm hơn xu hướng. |
| `ta.linreg_r2` | R² hồi quy – Độ thẳng của xu hướng | Linear Regression R-Squared | Giá 14 phiên đi thẳng theo một đường tới mức nào, thang 0–1. | Gần 1: giá đi rất đều theo một hướng. Gần 0: không có hướng. Hướng lên hay xuống xem ở độ dốc hồi quy. |
| `ta.linreg_slope` | Độ dốc hồi quy | Linear Regression Slope | Theo đường thẳng khớp nhất qua 14 phiên, bình quân mỗi phiên giá tăng hay giảm bao nhiêu tiền. | Dương: đang lên. Âm: đang xuống. Số càng lớn càng dốc. Tính bằng tiền nên không so trực tiếp giữa các mã. |
| `ta.lowest` | Giá đóng cửa thấp nhất n phiên | Lowest Close over Period | Mức đóng cửa thấp nhất của 14 phiên gần nhất, kể cả hôm nay. | Bằng đúng giá hôm nay: vừa lập đáy mới. |
| `ta.macd` | MACD – Hội tụ/phân kỳ trung bình động | Moving Average Convergence Divergence | Khoảng cách giữa trung bình EMA 12 phiên và 26 phiên, kèm đường tín hiệu 9 phiên và cột chênh lệch (histogram). | Trên 0: ngắn hạn mạnh hơn dài hạn. MACD cắt lên đường tín hiệu: đà tăng khỏe lên; cắt xuống: đà yếu đi. |
| `ta.mad` | MAD – Độ lệch tuyệt đối trung bình | Mean Absolute Deviation | Trung bình mỗi phiên giá cách mức trung bình 30 phiên bao xa, không kể cao hơn hay thấp hơn. | Càng lớn, giá càng phân tán. Ít bị một phiên bất thường kéo lệch hơn độ lệch chuẩn. |
| `ta.massi` | Mass Index – Chỉ số khối | Mass Index | Theo dõi biên độ phiên nở ra rồi co lại trong 25 phiên để đoán lúc dễ đảo chiều, không nói đảo về hướng nào. | Vượt 27 rồi tụt xuống dưới 26,5 được gọi là "chỗ phình": xu hướng hiện tại dễ đảo chiều. |
| `ta.mfi` | MFI – Chỉ số dòng tiền | Money Flow Index | Giống RSI nhưng tính cả khối lượng: so giá trị giao dịch của phiên tăng với phiên giảm trong 14 phiên, thang 0–100. | Trên 80: quá mua. Dưới 20: quá bán. Giá lập đỉnh mới mà MFI không lên theo: dòng tiền không ủng hộ. |
| `ta.midpoint` | Điểm giữa của giá đóng cửa | Midpoint over Period | Trung bình của giá đóng cửa cao nhất và thấp nhất trong 14 phiên. | Giá trên mức này: đang ở nửa trên của vùng dao động; dưới mức này: ở nửa dưới. |
| `ta.midprice` | Điểm giữa của đỉnh và đáy | Midpoint Price over Period | Trung bình của đỉnh cao nhất và đáy thấp nhất trong 14 phiên. | Giống đường giữa của kênh Donchian: giá nằm trên là ở nửa trên của vùng dao động. |
| `ta.mom` | Momentum – Đà giá tính bằng tiền | Momentum | Giá hôm nay trừ giá 10 phiên trước. | Dương: cao hơn 10 phiên trước. Số lớn dần: đà nhanh lên. Muốn so giữa các mã thì dùng ROC (tính theo %). |
| `ta.natr` | NATR – ATR tính theo % giá | Normalized Average True Range | Biên độ dao động thực trung bình (ATR) chia cho giá, ra % để so được giữa các mã. | Bằng 3: mỗi phiên giá thường dao động khoảng 3%. Càng cao, rủi ro ngắn hạn càng lớn. |
| `ta.nvi` | NVI – Chỉ số khối lượng âm | Negative Volume Index | Chỉ ghi nhận biến động giá ở những phiên khối lượng giảm, với giả định tiền lớn hay hành động lúc thị trường vắng. | Đường đi lên: giá tăng trong các phiên vắng. Cách đọc quen thuộc là so với trung bình 255 phiên của chính nó. |
| `ta.obv` | OBV – Khối lượng cân bằng | On-Balance Volume | Cộng dồn khối lượng: phiên giá tăng thì cộng cả khối lượng, phiên giá giảm thì trừ. | Nhìn hướng đi, không nhìn con số. Giá đi ngang mà OBV lên: gợi ý có lực gom. Giá lên mà OBV xuống: thiếu khối lượng ủng hộ. |
| `ta.ohlc4` | OHLC4 – Giá trung bình phiên | Average Price | Trung bình của giá mở cửa, cao nhất, thấp nhất và đóng cửa. | Một con số đại diện cho cả phiên, ít nhiễu hơn giá đóng cửa. |
| `ta.percent_rank` | Percent Rank – Thứ hạng của giá | Percent Rank | Giá hôm nay cao hơn bao nhiêu % số phiên trong 20 phiên trước. | 100: cao hơn tất cả. 50: ở giữa. 0: không cao hơn phiên nào. |
| `ta.pivots` | Pivot – Điểm xoay và các mốc hỗ trợ, kháng cự | Pivot Points (Traditional) | Từ giá cao, thấp, đóng cửa của phiên trước, tính sẵn cho hôm nay một mốc giữa (P), bốn mốc cản (R1–R4) và bốn mốc đỡ (S1–S4). | Giá trên P: phiên nghiêng về tăng; dưới P: nghiêng về giảm. R là chỗ giá hay chững khi lên, S là chỗ giá hay được đỡ khi xuống. |
| `ta.pmax` | PMAX – Đường dừng theo trung bình giá | Profit Maximizer | Đường dừng bám theo xu hướng giống Supertrend, nhưng so với trung bình giá thay vì giá đóng cửa nên ít bị nhiễu. | Chiều 1: xu hướng tăng. Chiều −1: xu hướng giảm. Đổi chiều khi trung bình giá cắt qua đường dừng. |
| `ta.pocket_pivot` | Pocket Pivot – Phiên tăng bật khối lượng | Pocket Pivot | Ra 1 khi phiên tăng giá có khối lượng lớn hơn mọi phiên giảm trong 10 phiên trước, còn lại ra 0. | Số 1 gợi ý có lực mua lớn vào sớm, trước khi giá phá đỉnh. |
| `ta.ppo` | PPO – MACD tính theo % | Percentage Price Oscillator | Khoảng cách giữa trung bình EMA 12 phiên và 26 phiên, tính theo % nên so được giữa mã giá cao và mã giá thấp. | Dương: trung bình ngắn hạn cao hơn dài hạn bấy nhiêu %. Cắt lên đường tín hiệu: đà khỏe lên; cắt xuống: đà yếu đi. |
| `ta.psar` | Parabolic SAR – Điểm dừng và đảo chiều | Parabolic Stop and Reverse | Chuỗi chấm bám theo giá, càng lúc càng siết sát hơn; giá chạm chấm thì coi như đảo chiều. | Chấm nằm dưới giá: xu hướng tăng. Chấm nằm trên giá: xu hướng giảm. Kém tin cậy khi giá đi ngang. |
| `ta.pvo` | PVO – MACD của khối lượng | Percentage Volume Oscillator | So trung bình khối lượng 12 phiên với 26 phiên, tính theo %. | Dương: khối lượng gần đây cao hơn mặt bằng. Dùng để xem một đợt tăng hoặc giảm giá có khối lượng đi cùng không. |
| `ta.pvt` | PVT – Xu hướng giá kèm khối lượng | Price Volume Trend | Giống OBV nhưng cộng khối lượng theo % giá thay đổi: phiên tăng nhẹ cộng ít, phiên tăng mạnh cộng nhiều. | Nhìn hướng đi, không nhìn con số. PVT đi ngược giá: dòng tiền không ủng hộ. |
| `ta.roc` | ROC – Tốc độ thay đổi giá | Rate of Change | Giá hôm nay cao hay thấp hơn 9 phiên trước bao nhiêu %. | +5: tăng 5% sau 9 phiên. Trên 0: đang tăng. Dưới 0: đang giảm. |
| `ta.rocr` | ROCR – Tỷ số thay đổi giá | Rate of Change Ratio | Giá hôm nay chia giá 10 phiên trước. | Bằng 1: không đổi. 1,05: cao hơn 5%. 0,95: thấp hơn 5%. |
| `ta.rrg` | RRG – Bản đồ xoay vòng so với thị trường | Relative Rotation Graph | Xếp cổ phiếu vào một trong bốn góc theo hai câu hỏi: khỏe hay yếu hơn thị trường, và sức khỏe đó đang lên hay xuống. | Góc 1 dẫn dắt, 2 suy yếu, 3 tụt hậu, 4 cải thiện; cổ phiếu thường xoay theo thứ tự 4, 1, 2, 3. Mốc 100 là mức bình thường. |
| `ta.rs_line` | Đường RS – Sức mạnh so với VN-Index | Relative Strength Line (Mansfield RS) | Giá cổ phiếu chia cho chỉ số thị trường. Dạng Mansfield so tỷ lệ này với trung bình 21 phiên của chính nó. | Đường đi lên: cổ phiếu khỏe hơn thị trường, kể cả khi giá đang giảm. Mansfield trên 0: khỏe hơn mức thường thấy. Đây không phải RSI. |
| `ta.rsi` | RSI – Chỉ số sức mạnh tương đối | Relative Strength Index | So lực tăng với lực giảm của giá trong 14 phiên, thang 0–100. | Trên 70: quá mua, giá đã tăng nhanh. Dưới 30: quá bán, giá đã giảm nhanh. 50: hai bên cân bằng. |
| `ta.rsmk` | RSMK – Đà mạnh hơn thị trường | Relative Strength (Markos Katsanos) | Qua 90 phiên, cổ phiếu chạy hơn hay kém VN-Index bao nhiêu, làm mượt 3 phiên. | +10: hơn thị trường khoảng 10%. Dưới 0: kém thị trường. Cắt qua 0 là lúc đổi vai. |
| `ta.rvi` | RVI – Chỉ số sinh lực | Relative Vigor Index | So thân nến với biên độ phiên, trung bình 10 phiên; dựa trên ý rằng khi giá lên, phiên thường đóng cửa cao hơn mở cửa. | Dương: các phiên chủ yếu đóng cửa cao hơn mở cửa. Cắt lên đường tín hiệu: đà khỏe lên; cắt xuống: đà yếu đi. |
| `ta.rvol` | RVOL – Khối lượng tương đối | Relative Volume | Khối lượng hôm nay gấp bao nhiêu lần trung bình 20 phiên (kể cả hôm nay). | Bằng 1: như thường ngày. 2: gấp đôi, có chuyện đáng chú ý. Dưới 0,5: giao dịch vắng. |
| `ta.sma` | SMA – Trung bình động đơn giản | Simple Moving Average | Trung bình cộng giá đóng cửa của n phiên gần nhất, mặc định 14 phiên. | Giá trên đường: mặt bằng giá đang lên; dưới đường: đang xuống. Lấy càng nhiều phiên thì đường càng mượt nhưng càng trễ. |
| `ta.smma` | SMMA – Trung bình động làm mượt | Smoothed Moving Average (Wilder) | Đường trung bình nhớ lâu: phiên cũ mờ dần chứ không rơi hẳn ra, nên mượt hơn EMA cùng số phiên. | Dùng để xem xu hướng chính, ít nhiễu. Đây cũng là cách làm mượt bên trong RSI, ATR và ADX. |
| `ta.squeeze` | Squeeze – Giá bị nén | TTM Squeeze | Tìm lúc dải Bollinger co lại nằm gọn trong kênh Keltner, tức giá lặng khác thường, kèm một cột đo đà giá. | ON bằng 1: đang nén. OFF bằng 1: không nén, là trạng thái thường ngày. Lúc chuyển từ ON sang OFF là lúc giá bung ra; cột đà giá dương hay âm gợi ý hướng bung. |
| `ta.squeeze_pro` | Squeeze Pro – Ba mức nén | TTM Squeeze Pro | Giống Squeeze nhưng so với ba kênh Keltner rộng, vừa và hẹp để biết giá bị nén nhẹ, vừa hay rất chặt. | ON_NARROW bằng 1: nén chặt nhất, ít gặp và đáng chú ý nhất. OFF bằng 1: không nén. Cột đà giá đọc như Squeeze. |
| `ta.stdev` | Độ lệch chuẩn của giá | Standard Deviation | Giá 14 phiên dao động quanh mức trung bình bao xa, tính bằng tiền. | Càng lớn, giá càng phân tán. Đây là phần tạo ra độ rộng của dải Bollinger. |
| `ta.stoch` | Stochastic – Dao động ngẫu nhiên | Stochastic Oscillator | Giá đóng cửa đang ở đâu giữa đáy và đỉnh của 14 phiên, thang 0–100, có đường nhanh %K và đường chậm %D. | Trên 80: sát đỉnh (quá mua). Dưới 20: sát đáy (quá bán). %K cắt %D hay được xem là dấu hiệu đổi hướng ngắn hạn. |
| `ta.stochrsi` | StochRSI – Stochastic của RSI | Stochastic RSI | RSI hôm nay đang ở đâu giữa mức thấp nhất và cao nhất của chính nó trong 14 phiên, thang 0–100. | Trên 80: RSI sát đỉnh gần đây. Dưới 20: RSI sát đáy gần đây. Nhạy hơn RSI nhiều nên cũng nhiễu hơn. |
| `ta.supersmoother` | SuperSmoother – Bộ lọc siêu mượt | Ehlers SuperSmoother Filter | Lọc bỏ các dao động ngắn hơn khoảng 10 phiên và giữ lại phần xu hướng, với độ trễ nhỏ. | Đường quay lên hoặc quay xuống cho biết xu hướng ngắn hạn đổi chiều. |
| `ta.supertrend` | Supertrend – Đường bám xu hướng | Supertrend | Đường cách giá khoảng 3 lần biên độ dao động trung bình: nằm dưới giá khi tăng, nhảy lên trên giá khi giảm. | Chiều 1 (đường dưới giá): xu hướng tăng. Chiều −1 (đường trên giá): xu hướng giảm. Đổi chiều khi giá đóng cửa vượt qua đường. |
| `ta.t3` | T3 – Trung bình động Tillson | Tillson T3 Moving Average | Làm mượt giá qua sáu lớp EMA rồi bù trễ, nên rất mượt mà vẫn bám giá. | Giá trên đường và đường dốc lên: xu hướng tăng. Giá dưới đường và đường dốc xuống: xu hướng giảm. |
| `ta.tema` | TEMA – Trung bình mũ ba lớp | Triple Exponential Moving Average | Đường trung bình EMA bù trễ hai lần, bám giá sát hơn cả DEMA. | Giá trên đường: xu hướng tăng; dưới đường: xu hướng giảm. Rất nhạy nên dễ báo nhầm khi giá đi ngang. |
| `ta.trima` | TRIMA – Trung bình động tam giác | Triangular Moving Average | Đường trung bình tính nặng nhất ở các phiên giữa cửa sổ, mượt hơn SMA cùng số phiên. | Dùng để xem xu hướng chính. Phiên mới nhất được tính rất nhẹ nên chậm nhận ra lúc giá đổi hướng đột ngột. |
| `ta.trix` | TRIX – Đà giá sau ba lần làm mượt | Triple Exponential Average (TRIX) | Làm mượt giá ba lần rồi xem đường đó đổi bao nhiêu % so với phiên trước, nhờ vậy bỏ qua các dao động nhỏ. | Trên 0: xu hướng tăng. Dưới 0: xu hướng giảm. Cắt qua 0 là dấu hiệu đổi xu hướng. |
| `ta.true_range` | TR – Biên độ thực của phiên | True Range | Quãng giá rộng nhất của phiên, tính cả khoảng trống so với giá đóng cửa hôm trước. | Là số của đúng một phiên. Lấy trung bình nhiều phiên thì ra ATR. |
| `ta.tsi` | TSI – Chỉ số sức mạnh thực | True Strength Index | Mức tăng giảm của giá sau hai lần làm mượt, so với tổng quãng đường giá đã đi. Thang −100 đến +100. | Trên 0: bên mua thắng thế. Cắt lên đường tín hiệu: đà khỏe lên; cắt xuống: đà yếu đi. |
| `ta.ui` | Ulcer Index – Mức đau khi nắm giữ, theo phiên | Ulcer Index | Giá thường nằm dưới đỉnh 14 phiên bao nhiêu %; rơi càng sâu và càng lâu thì số càng lớn. | Gần 0: giá luôn sát đỉnh. Càng cao, người nắm giữ càng khó chịu. |
| `ta.uo` | UO – Dao động ba kỳ hạn | Ultimate Oscillator | Gộp lực mua của ba kỳ hạn 7, 14 và 28 phiên thành một số trên thang 0–100, để bớt tín hiệu giả của từng kỳ hạn riêng lẻ. | Trên 70: quá mua. Dưới 30: quá bán. |
| `ta.variance` | Phương sai của giá | Variance | Bình phương độ lệch chuẩn của giá trong 30 phiên. | Càng lớn, giá càng phân tán. Chủ yếu làm đầu vào cho phép tính khác; muốn đọc trực tiếp thì xem độ lệch chuẩn. |
| `ta.vidya` | VIDYA – Trung bình động theo đà giá | Variable Index Dynamic Average (Chande) | Đường trung bình tự chỉnh tốc độ theo đà: đà mạnh thì bám nhanh, không có đà thì gần như đứng yên. | Giá trên đường: xu hướng tăng; dưới đường: xu hướng giảm. Đường nằm ngang: chưa có đà. |
| `ta.vortex` | Vortex – Chỉ báo xoáy | Vortex Indicator | Hai đường đo lực đi lên (VI+) và lực đi xuống (VI−) trong 14 phiên, so với biên độ dao động. | VI+ nằm trên VI−: xu hướng tăng; ngược lại: xu hướng giảm. Hai đường cắt nhau là lúc dễ đổi xu hướng. |
| `ta.vp` | Volume Profile – Khối lượng theo vùng giá | Volume Profile | Chia khoảng giá thành 10 ô rồi cộng khối lượng đã khớp ở từng ô, để thấy vùng giá nào giao dịch nhiều nhất. | Ô khối lượng lớn hay trở thành vùng đỡ hoặc vùng cản. Ô mỏng: giá thường đi qua nhanh. |
| `ta.vwap` | VWAP – Giá bình quân theo khối lượng | Volume-Weighted Average Price | Giá bình quân mà thị trường đã trả từ đầu kỳ (ngày, tuần hoặc tháng), phiên nào khối lượng lớn thì tính nặng hơn. | Giá trên VWAP: tính bình quân, người mua trong kỳ đang lãi; dưới VWAP: đang lỗ. Với nến ngày, chọn kỳ tuần hoặc tháng mới có ý nghĩa. |
| `ta.vwma` | VWMA – Trung bình giá theo khối lượng | Volume-Weighted Moving Average | Trung bình giá 20 phiên, phiên nào khối lượng lớn thì tính nặng hơn. | Nằm trên SMA cùng số phiên: khối lượng dồn vào các phiên giá cao. Nằm dưới: dồn vào các phiên giá thấp. |
| `ta.willr` | Williams %R – Khoảng cách tới đỉnh | Williams Percent Range | Giá đóng cửa cách đỉnh 14 phiên bao xa, thang −100 đến 0. Là Stochastic nhìn từ phía đỉnh. | Trên −20: sát đỉnh (quá mua). Dưới −80: sát đáy (quá bán). |
| `ta.wma` | WMA – Trung bình động có trọng số | Weighted Moving Average | Trung bình giá 10 phiên, phiên mới nhất nặng nhất rồi giảm đều về phiên cũ. | Giá trên đường: xu hướng tăng; dưới đường: xu hướng giảm. Bám giá nhanh hơn SMA. |
| `ta.zlema` | ZLEMA – EMA bù trễ | Zero-Lag Exponential Moving Average | Đường EMA được cộng thêm phần giá vừa chạy để bù độ trễ, nên bám giá rất sát. | Giá trên đường: xu hướng tăng; dưới đường: xu hướng giảm. Có thể vọt quá đà khi giá quay đầu gấp. |
| `ta.zscore` | Z-score – Giá lệch mấy lần độ lệch chuẩn | Z-Score | Giá đang cao hay thấp hơn trung bình 20 phiên bao nhiêu lần độ lệch chuẩn. | Bằng 0: đúng bằng trung bình. +2: cao khác thường. −2: thấp khác thường. |

## 4. Mẫu nến (`cdl`, 61)

Tên tiếng Việt của mẫu nến nằm ở `candles.md` §2.1. "Rất hay gặp" = hơn 10% số phiên, "Hiếm gặp" = tối đa 5 lần,
đếm trên 6.804 phiên mẫu (9 mã × 756 phiên) của bộ golden; test kiểm lại hai cụm từ này bằng số đếm.

| Mã | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|
| `cdl.CDL_2CROWS` | Two Crows | Một nến tăng dài, một nến giảm nhảy lên cao hơn hẳn, rồi một nến giảm nữa đóng cửa lọt vào thân nến đầu. | Gợi ý đảo chiều giảm: hai phiên liền mở cao mà không giữ được giá. Hiếm gặp. |
| `cdl.CDL_3BLACKCROWS` | Three Black Crows | Sau một nến tăng là ba nến giảm liên tiếp, phiên sau đóng cửa thấp hơn phiên trước và đều đóng gần đáy phiên. | Gợi ý bên bán đã giành quyền kiểm soát, giá còn dễ giảm. |
| `cdl.CDL_3INSIDE` | Three Inside Up/Down | Một nến dài, một nến nhỏ nằm gọn trong thân nến đó, rồi nến thứ ba đi ngược hướng nến đầu và đóng cửa vượt hẳn giá mở cửa của nó. | Là mẫu Harami đã được nến thứ ba xác nhận. 100: gợi ý đảo chiều lên. −100: gợi ý đảo chiều xuống. |
| `cdl.CDL_3LINESTRIKE` | Three-Line Strike | Ba nến cùng màu đi một hướng, rồi một nến ngược màu nuốt trọn cả ba. | Dấu theo hướng ba nến đầu, vì cách đọc truyền thống coi cú nuốt chỉ là nhịp lùi trước khi đi tiếp. Hiếm gặp. |
| `cdl.CDL_3OUTSIDE` | Three Outside Up/Down | Mẫu nhấn chìm, thêm nến thứ ba đóng cửa đi tiếp đúng hướng vừa nhấn chìm. | Là mẫu nhấn chìm đã được xác nhận. 100: gợi ý đảo chiều lên. −100: gợi ý đảo chiều xuống. |
| `cdl.CDL_3STARSINSOUTH` | Three Stars in the South | Ba nến giảm nhỏ dần, nến đầu có bóng dưới dài, nến sau không xuống thấp hơn nến trước. | Lực bán cạn dần, gợi ý tạo đáy sau một đợt giảm. Hiếm gặp. |
| `cdl.CDL_3WHITESOLDIERS` | Three White Soldiers | Ba nến tăng liên tiếp, phiên sau đóng cửa cao hơn phiên trước và đều đóng gần đỉnh phiên. | Gợi ý bên mua đã giành quyền kiểm soát, nhất là sau một đợt giảm hoặc đi ngang. Hiếm gặp. |
| `cdl.CDL_ABANDONEDBABY` | Abandoned Baby | Một nến dài, một doji đứng tách hẳn ra (có khoảng trống ở cả hai bên), rồi một nến ngược màu đi sâu trở lại thân nến đầu. | Được xem là tín hiệu đảo chiều mạnh, theo hướng nến thứ ba. Hiếm gặp. |
| `cdl.CDL_ADVANCEBLOCK` | Advance Block | Ba nến tăng liên tiếp nhưng yếu dần: thân ngắn lại hoặc bóng trên dài ra. | Giá vẫn lên mà lực mua hụt hơi, gợi ý đà tăng sắp bị chặn. |
| `cdl.CDL_BELTHOLD` | Belt Hold | Nến thân dài mở cửa ngay ở đáy phiên rồi đi lên, hoặc mở cửa ngay ở đỉnh phiên rồi đi xuống. | Một bên giữ thế trận từ đầu phiên. 100: bên mua. −100: bên bán. Rất hay gặp nên đừng dùng một mình. |
| `cdl.CDL_BREAKAWAY` | Breakaway | Nến dài, một khoảng trống cùng hướng, giá đi tiếp thêm hai phiên, rồi nến thứ năm ngược màu đóng cửa lọt vào khoảng trống. | Đợt chạy đã kiệt sức, gợi ý đảo chiều theo hướng nến thứ năm. Hiếm gặp. |
| `cdl.CDL_CLOSINGMARUBOZU` | Closing Marubozu | Nến thân dài đóng cửa gần như đúng đỉnh phiên (nến tăng) hoặc đúng đáy phiên (nến giảm). | Đến phút cuối một bên vẫn áp đảo. 100: bên mua. −100: bên bán. Rất hay gặp nên đừng dùng một mình. |
| `cdl.CDL_CONCEALBABYSWALL` | Concealing Baby Swallow | Bốn nến giảm liên tiếp, nến thứ tư trùm trọn nến thứ ba kể cả bóng. | Bán dồn dập lần cuối, gợi ý sắp tạo đáy. Hiếm gặp. |
| `cdl.CDL_COUNTERATTACK` | Counterattack | Hai nến dài ngược màu nhưng đóng cửa ở gần như cùng một giá. | Bên kia lấy lại trọn phần vừa mất. Dấu theo nến sau: 100 là bên mua phản công, −100 là bên bán phản công. |
| `cdl.CDL_DARKCLOUDCOVER` | Dark Cloud Cover | Sau một nến tăng dài, nến giảm mở cửa cao hơn đỉnh hôm trước rồi đóng cửa sâu quá nửa thân nến tăng. | Bên bán lật ngược thế trận trong phiên, gợi ý đảo chiều giảm. Đối lập với mẫu xuyên thấu. |
| `cdl.CDL_DOJI` | Doji | Giá đóng cửa gần như bằng giá mở cửa, thân nến chỉ còn một vạch. | Hai bên giằng co, chưa ai thắng. Không báo tăng hay giảm; đáng chú ý hơn khi xuất hiện sau một đợt chạy dài. Rất hay gặp. |
| `cdl.CDL_DOJISTAR` | Doji Star | Một nến dài, rồi một doji tách ra bằng khoảng trống theo đúng hướng nến đó. | Đà đang chạy bỗng khựng lại. Dấu ngược với nến dài: 100 gợi ý đảo chiều lên, −100 gợi ý đảo chiều xuống. |
| `cdl.CDL_DRAGONFLYDOJI` | Dragonfly Doji | Doji có bóng dưới và không có bóng trên: giá rơi trong phiên rồi kéo về đúng chỗ mở cửa. | Có lực đỡ ở dưới. Xuất hiện sau một đợt giảm thì hay được xem là dấu hiệu tạo đáy. |
| `cdl.CDL_ENGULFING` | Engulfing Pattern | Hai nến ngược màu, thân nến sau trùm trọn thân nến trước. | Dấu theo nến sau: số dương gợi ý đảo chiều lên, số âm gợi ý đảo chiều xuống; 80 là dạng kém chặt (một đầu thân bằng nhau). Rất hay gặp. |
| `cdl.CDL_EVENINGDOJISTAR` | Evening Doji Star | Nến tăng dài, một doji nhảy lên cao, rồi nến giảm đi sâu trở lại thân nến đầu. | Là sao hôm có nến giữa là doji, nên sự do dự ở đỉnh rõ hơn. Gợi ý đảo chiều giảm. |
| `cdl.CDL_EVENINGSTAR` | Evening Star | Nến tăng dài, một nến nhỏ nhảy lên cao, rồi nến giảm đi sâu trở lại thân nến đầu. | Đà tăng khựng lại rồi bị bán ngược, gợi ý tạo đỉnh. Đối lập với sao mai. |
| `cdl.CDL_GAPSIDESIDEWHITE` | Up/Down-Gap Side-by-Side White Lines | Sau một khoảng trống, hai nến tăng cỡ bằng nhau đứng cạnh nhau với giá mở cửa gần bằng nhau. | Khoảng trống không bị lấp nên giá dễ đi tiếp hướng đó: 100 khi khoảng trống lên, −100 khi khoảng trống xuống. |
| `cdl.CDL_GRAVESTONEDOJI` | Gravestone Doji | Doji có bóng trên và không có bóng dưới: giá kéo lên trong phiên rồi rơi về đúng chỗ mở cửa. | Có lực bán ở trên. Xuất hiện sau một đợt tăng thì hay được xem là dấu hiệu tạo đỉnh. |
| `cdl.CDL_HAMMER` | Hammer | Thân nhỏ, bóng dưới dài, gần như không có bóng trên, nằm quanh đáy phiên trước. | Bị bán mạnh rồi cuối phiên kéo lên lại. Sau một đợt giảm, đây là dấu hiệu tạo đáy quen thuộc. |
| `cdl.CDL_HANGINGMAN` | Hanging Man | Hình giống nến búa nhưng nằm quanh đỉnh phiên trước: thân nhỏ, bóng dưới dài, gần như không có bóng trên. | Ở vùng cao mà bị bán mạnh trong phiên: cảnh báo đà tăng yếu đi. |
| `cdl.CDL_HARAMI` | Harami Pattern | Sau một nến dài, nến tiếp theo nhỏ và nằm gọn trong thân nến đó. | Đà đang chạy hụt hơi. Dấu ngược với nến dài: số dương gợi ý đảo chiều lên, số âm gợi ý đảo chiều xuống; 80 là dạng kém chặt. |
| `cdl.CDL_HARAMICROSS` | Harami Cross | Giống Harami nhưng nến nhỏ là một doji. | Sự do dự rõ hơn Harami thường. Dấu đọc như Harami. |
| `cdl.CDL_HIGHWAVE` | High-Wave Candle | Thân ngắn, hai bóng rất dài: giá chạy xa cả hai phía trong phiên mà cuối cùng gần như đứng yên. | Thị trường mất phương hướng. Dấu chỉ cho biết màu nến, không phải dự báo. Rất hay gặp. |
| `cdl.CDL_HIKKAKE` | Hikkake Pattern | Một nến nằm gọn trong nến trước, rồi giá phá ra một phía nhưng là phá giả. | Dấu ngược với hướng phá giả: phá xuống giả ra số dương, phá lên giả ra số âm. ±200 là đã được xác nhận trong 3 phiên sau. |
| `cdl.CDL_HIKKAKEMOD` | Modified Hikkake Pattern | Bản chặt hơn của Hikkake: hai nến nằm trong lồng nhau, nến giữa đóng cửa sát đáy hoặc sát đỉnh, rồi mới tới cú phá giả. | Đọc như Hikkake, xuất hiện ít hơn nhiều. |
| `cdl.CDL_HOMINGPIGEON` | Homing Pigeon | Nến giảm dài, rồi một nến giảm nhỏ nằm gọn trong thân nến đó. | Vẫn giảm nhưng lực bán đã yếu, gợi ý có thể tạo đáy. |
| `cdl.CDL_IDENTICAL3CROWS` | Identical Three Crows | Ba nến giảm, nến sau mở cửa quanh giá đóng cửa của nến trước. | Bên bán không cho giá hồi lấy một nhịp, gợi ý giảm tiếp. Hiếm gặp. |
| `cdl.CDL_INNECK` | In-Neck Pattern | Nến giảm dài, rồi nến tăng mở dưới đáy hôm trước và chỉ kéo lên được ngang giá đóng cửa hôm trước. | Lực hồi quá yếu, gợi ý giảm tiếp. |
| `cdl.CDL_INVERTEDHAMMER` | Inverted Hammer | Thân nhỏ, bóng trên dài, gần như không có bóng dưới, xuất hiện sau một khoảng trống xuống. | Bên mua đã thử kéo lên. Sau một đợt giảm, gợi ý có thể tạo đáy; nên chờ phiên sau xác nhận. |
| `cdl.CDL_KICKING` | Kicking | Hai nến ngược màu, thân đều dài và gần như không có bóng, cách nhau một khoảng trống. | Tâm lý thị trường lật hẳn qua một đêm. Dấu theo nến sau. Hiếm gặp. |
| `cdl.CDL_KICKINGBYLENGTH` | Kicking by Length | Giống mẫu cú đá, nhưng hướng lấy theo nến có thân dài hơn. | 100 nếu nến dài hơn là nến tăng, −100 nếu là nến giảm. Hiếm gặp. |
| `cdl.CDL_LADDERBOTTOM` | Ladder Bottom | Ba nến giảm xuống dần, nến giảm thứ tư ló ra bóng trên, rồi nến tăng vượt đỉnh nến thứ tư. | Giá bước xuống từng bậc rồi bật lên, gợi ý tạo đáy. |
| `cdl.CDL_LONGLEGGEDDOJI` | Long-Legged Doji | Doji có ít nhất một bóng dài: trong phiên giá chạy xa rồi quay về đúng chỗ mở cửa. | Giằng co mạnh, chưa ai thắng. Không báo tăng hay giảm. Rất hay gặp. |
| `cdl.CDL_LONGLINE` | Long Line Candle | Thân dài hơn mức thường thấy, hai bóng đều ngắn. | Một bên thắng rõ trong phiên. 100: bên mua. −100: bên bán. Rất hay gặp nên đừng dùng một mình. |
| `cdl.CDL_MARUBOZU` | Marubozu | Thân dài, gần như không có bóng ở cả hai đầu. | Một bên áp đảo từ đầu đến cuối phiên. 100: bên mua. −100: bên bán. |
| `cdl.CDL_MATCHINGLOW` | Matching Low | Hai nến giảm liên tiếp đóng cửa ở gần như cùng một giá. | Giá không đóng cửa thấp hơn được nữa, gợi ý có vùng đỡ. |
| `cdl.CDL_MATHOLD` | Mat Hold | Nến tăng dài, ba nến nhỏ lùi nhẹ mà không làm mất quá nửa thân nến đầu, rồi nến tăng vượt mọi đỉnh trước đó. | Nghỉ rồi chạy tiếp: gợi ý xu hướng tăng còn nguyên. Hiếm gặp. |
| `cdl.CDL_MORNINGDOJISTAR` | Morning Doji Star | Nến giảm dài, một doji nhảy xuống thấp, rồi nến tăng đi sâu trở lại thân nến đầu. | Là sao mai có nến giữa là doji, nên sự do dự ở đáy rõ hơn. Gợi ý đảo chiều tăng. |
| `cdl.CDL_MORNINGSTAR` | Morning Star | Nến giảm dài, một nến nhỏ nhảy xuống thấp, rồi nến tăng đi sâu trở lại thân nến đầu. | Đà giảm khựng lại rồi được mua ngược, gợi ý tạo đáy. Đối lập với sao hôm. |
| `cdl.CDL_ONNECK` | On-Neck Pattern | Nến giảm dài, rồi nến tăng mở dưới đáy hôm trước và chỉ kéo lên được ngang đáy hôm trước. | Lực hồi còn yếu hơn mẫu chạm cổ, gợi ý giảm tiếp. |
| `cdl.CDL_PIERCING` | Piercing Line | Sau một nến giảm dài, nến tăng dài mở cửa thấp hơn đáy hôm trước rồi đóng cửa vượt quá nửa thân nến giảm. | Bên mua lật ngược thế trận trong phiên, gợi ý đảo chiều tăng. Đối lập với mây đen che phủ. |
| `cdl.CDL_RICKSHAWMAN` | Rickshaw Man | Doji có hai bóng đều dài, thân nằm gần giữa nến. | Hai bên ngang ngửa, thị trường chưa biết đi đâu. Không báo tăng hay giảm. |
| `cdl.CDL_RISEFALL3METHODS` | Rising/Falling Three Methods | Một nến dài, ba nến nhỏ ngược màu đi lùi trong phạm vi nến đó, rồi một nến dài cùng màu nến đầu bứt đi tiếp. | Nghỉ lấy sức rồi đi tiếp hướng cũ. Dấu theo nến đầu. Hiếm gặp. |
| `cdl.CDL_SEPARATINGLINES` | Separating Lines | Hai nến ngược màu có cùng giá mở cửa, nến sau thân dài. | Nhịp đi ngược bị xóa ngay đầu phiên sau, gợi ý đi tiếp theo hướng nến sau. |
| `cdl.CDL_SHOOTINGSTAR` | Shooting Star | Thân nhỏ, bóng trên dài, gần như không có bóng dưới, xuất hiện sau một khoảng trống lên. | Kéo lên cao rồi bị bán ngược xuống. Sau một đợt tăng, đây là dấu hiệu tạo đỉnh quen thuộc. |
| `cdl.CDL_SHORTLINE` | Short Line Candle | Thân ngắn, hai bóng cũng ngắn: cả phiên giá gần như không đi đâu. | Thị trường nghỉ. Dấu chỉ cho biết màu nến, không phải dự báo. Rất hay gặp. |
| `cdl.CDL_SPINNINGTOP` | Spinning Top | Thân ngắn, hai bóng đều dài hơn thân. | Hai bên giằng co. Dấu chỉ cho biết màu nến, không phải dự báo. Rất hay gặp. |
| `cdl.CDL_STALLEDPATTERN` | Stalled Pattern | Hai nến tăng dài, rồi một nến tăng nhỏ nằm sát giá đóng cửa của nến thứ hai. | Đà tăng đang cạn, gợi ý sắp chững hoặc quay xuống. |
| `cdl.CDL_STICKSANDWICH` | Stick Sandwich | Nến giảm, nến tăng, nến giảm; hai nến giảm đóng cửa ở cùng một giá, kẹp nến tăng ở giữa. | Giá hai lần dừng ở cùng một mức, gợi ý có vùng đỡ. Hiếm gặp. |
| `cdl.CDL_TAKURI` | Takuri Line | Doji không có bóng trên, bóng dưới dài hơn 2 lần thân. Gần như trùng với doji chuồn chuồn. | Bị bán sâu rồi kéo về hết. Sau một đợt giảm hay được xem là dấu hiệu tạo đáy. |
| `cdl.CDL_TASUKIGAP` | Tasuki Gap | Hai nến cùng màu cách nhau một khoảng trống, rồi nến thứ ba ngược màu chỉ lấp được một phần khoảng trống đó. | Khoảng trống chưa bị lấp hết nên gợi ý đi tiếp hướng cũ. Dấu theo hướng khoảng trống. |
| `cdl.CDL_THRUSTING` | Thrusting Pattern | Nến giảm dài, rồi nến tăng mở dưới đáy hôm trước và kéo vào được trong thân nến giảm nhưng chưa tới một nửa. | Hồi khá hơn hai mẫu chạm cổ và trên cổ nhưng vẫn chưa đủ, nên còn nghiêng về giảm tiếp. |
| `cdl.CDL_TRISTAR` | Tristar Pattern | Ba doji liên tiếp, doji ở giữa tách hẳn lên trên hoặc xuống dưới. | Ba phiên liền không ai thắng, gợi ý đảo chiều: 100 khi doji giữa nằm dưới, −100 khi nằm trên. Hiếm gặp. |
| `cdl.CDL_UNIQUE3RIVER` | Unique Three River | Nến giảm dài, một nến giảm nhỏ hơn thọc xuống đáy mới rồi kéo về, rồi một nến tăng nhỏ. | Đáy mới không giữ được lâu, gợi ý tạo đáy. |
| `cdl.CDL_UPSIDEGAP2CROWS` | Upside Gap Two Crows | Nến tăng dài, một nến giảm nhỏ nhảy lên cao, rồi một nến giảm lớn hơn trùm nến nhỏ nhưng chưa lấp khoảng trống. | Hai phiên liền mở cao mà không giữ được, gợi ý đà tăng sắp gãy. Hiếm gặp. |
| `cdl.CDL_XSIDEGAP3METHODS` | Upside/Downside Gap Three Methods | Hai nến cùng màu cách nhau một khoảng trống, rồi nến thứ ba ngược màu lấp khoảng trống đó. | Được xem là nhịp nghỉ trong xu hướng, giá dễ đi tiếp theo hướng hai nến đầu. |

## 5. Hành vi giá (`candles`, 6)

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `candles.heikin_ashi` | Nến Heikin Ashi | Heikin-Ashi Candles | Nến được tính lại từ giá trung bình của phiên này và phiên trước, nên liền mạch và ít nhiễu hơn nến thường. | Chuỗi nến tăng không có bóng dưới: xu hướng tăng khỏe. Chuỗi nến giảm không có bóng trên: xu hướng giảm mạnh. Giá trên nến này không phải giá khớp thật. |
| `candles.inside_bar` | Inside Bar – Nến nằm trong | Inside Bar | Cả phiên hôm nay nằm gọn trong khoảng giá cao–thấp của phiên trước. | 1: có, 0: không. Thị trường co lại chờ bứt phá; hướng phá ra khỏi nến trước mới đáng chú ý. |
| `candles.nr4` | NR4 – Phiên hẹp nhất trong 4 phiên | Narrow Range 4 | Biên độ cao–thấp của phiên hôm nay hẹp hơn cả 3 phiên trước. | 1: có, 0: không. Giá đang bị nén, hay được xem là đi trước một phiên chạy mạnh; không cho biết chạy hướng nào. |
| `candles.nr7` | NR7 – Phiên hẹp nhất trong 7 phiên | Narrow Range 7 | Biên độ cao–thấp của phiên hôm nay hẹp hơn cả 6 phiên trước. | 1: có, 0: không. Nén chặt hơn NR4, đọc giống NR4. |
| `candles.outside_bar` | Outside Bar – Nến trùm | Outside Bar | Phiên hôm nay có đỉnh cao hơn và đáy thấp hơn phiên trước. | 1: đóng cửa không thấp hơn mở cửa, nghiêng về mua. −1: đóng cửa thấp hơn mở cửa, nghiêng về bán. 0: không có. |
| `candles.pin_bar` | Pin Bar – Nến từ chối giá | Pin Bar | Nến có một bóng rất dài và thân nhỏ: giá thử đi xa về một phía rồi bị đẩy ngược lại. | 1: bóng dưới dài, giá thấp bị từ chối, nghiêng về tăng. −1: bóng trên dài, giá cao bị từ chối, nghiêng về giảm. 0: không có. |

## 6. Đặc tính cổ phiếu (`features`, 36)

Tính lại ở từng phiên trên cửa sổ các phiên gần nhất, nên cho thấy cổ phiếu đang thay đổi ra sao. Số dạng tỷ lệ:
0,15 = 15%. 5 phiên là một tuần, 21 là một tháng, 63 là một quý, 126 là nửa năm, 252 là một năm.

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `features.amihud` | Amihud – Độ kém thanh khoản (từng phiên) | Amihud Illiquidity | Giá bị đẩy đi bao nhiêu cho mỗi tỷ đồng giao dịch, trung bình 252 phiên. | Càng lớn: ít tiền cũng làm giá chạy mạnh, tức kém thanh khoản. 0,01: mỗi tỷ đồng đi kèm mức thay đổi giá 1%. |
| `features.autocorrelation` | Tự tương quan – Quán tính của giá | Autocorrelation (lag 1) | Hôm qua tăng thì hôm nay có hay tăng tiếp không, đo trên 252 phiên, thang −1 đến +1. | Dương: giá có quán tính, hay đi tiếp. Âm: hay bật ngược. Gần 0: hôm qua không nói gì về hôm nay. |
| `features.avg_traded_value` | Giá trị giao dịch bình quân | Average Traded Value | Mỗi phiên có bình quân bao nhiêu đồng được giao dịch, tính trên 21 phiên. | Càng lớn càng dễ mua bán mà không làm lệch giá. Là thước đo thanh khoản cơ bản nhất. |
| `features.beta` | Beta – Độ nhạy với VN-Index (từng phiên) | Rolling Beta | VN-Index đi 1% thì cổ phiếu thường đi bao nhiêu %, tính trên 252 phiên. | Bằng 1: lên xuống mạnh bằng thị trường. 1,5: mạnh gấp rưỡi. Dưới 1: trầm hơn thị trường. |
| `features.correlation` | Tương quan với VN-Index | Rolling Correlation | Cổ phiếu và VN-Index đi cùng nhịp tới mức nào trong 252 phiên, thang −1 đến +1. | Gần 1: gần như luôn đi cùng chiều. Gần 0: đi theo chuyện riêng. Khác beta ở chỗ không nói đi mạnh hay nhẹ. |
| `features.days_since_high` | Số phiên từ đỉnh một năm | Days Since High | Đỉnh giá của 252 phiên đã cách đây bao nhiêu phiên. | Bằng 0: hôm nay vừa lập đỉnh. Số lớn: đã lâu chưa vượt được đỉnh cũ. |
| `features.down_beta` | Beta khi thị trường giảm (từng phiên) | Downside Beta | Giống beta nhưng chỉ tính những phiên VN-Index giảm, trong 252 phiên. | Lớn hơn beta thường: thị trường xấu thì cổ phiếu rơi nặng hơn bình thường. |
| `features.down_capture` | Mức chịu đòn khi thị trường giảm | Downside Capture Ratio | Trong các phiên VN-Index giảm, cổ phiếu mất bằng bao nhiêu lần chỉ số, tính trên 252 phiên. | Bằng 1: mất đúng bằng thị trường. Dưới 1: mất ít hơn. Trên 1: mất nhiều hơn. |
| `features.floor_hit_ratio` | Tỷ lệ phiên giảm sàn | Floor-Hit Ratio | Bao nhiêu phần số phiên trong 252 phiên đóng cửa giảm kịch sàn hoặc sát sàn (từ 6,78%, biên độ HOSE 7%). | 0,02 nghĩa là cứ 100 phiên có 2 phiên giảm sàn. Càng cao, rủi ro muốn bán mà không bán được càng lớn. |
| `features.garman_klass` | Biến động Garman–Klass | Garman–Klass Volatility | Độ dao động một năm, ước tính từ cả bốn giá mở, cao, thấp, đóng của 21 phiên thay vì chỉ giá đóng cửa. | 0,30 nghĩa là dao động khoảng 30% một năm. Cần ít phiên hơn mà vẫn ổn định, nhưng bỏ qua khoảng trống giá qua đêm. |
| `features.hurst_rs` | Hurst – Giá quen đi tiếp hay quen quay đầu | Hurst Exponent (R/S) | Đo xem giá có thói quen đi tiếp hướng cũ hay quay ngược lại, tính trên 126 phiên. | Trên 0,5: hay đi tiếp theo xu hướng. Dưới 0,5: hay quay về mức trung bình. Quanh 0,5: đi ngẫu nhiên. |
| `features.idiosyncratic_volatility` | Biến động riêng của cổ phiếu | Idiosyncratic Volatility | Phần dao động không do VN-Index gây ra, tính trên 252 phiên và quy về một năm. | 0,25 nghĩa là khoảng 25% một năm. Càng lớn, giá càng chạy theo chuyện riêng của doanh nghiệp. |
| `features.kurtosis` | Độ nhọn – Hay có phiên cực đoan không (từng phiên) | Excess Kurtosis | Những phiên tăng hoặc giảm quá mạnh có nhiều hơn mức bình thường không, tính trên 252 phiên. | Bằng 0: như phân phối chuẩn (hình chuông). Càng dương: càng hay có phiên biến động bất ngờ. |
| `features.limit_hit_ratio` | Tỷ lệ phiên chạm trần hoặc sàn (từng phiên) | Limit-Hit Ratio | Bao nhiêu phần số phiên trong 252 phiên đóng cửa tăng trần hoặc giảm sàn (từ 6,78%, biên độ HOSE 7%). | 0,03 nghĩa là cứ 100 phiên có 3 phiên như vậy. Càng cao, giá càng dễ bị kẹt, muốn mua hoặc bán đều khó. |
| `features.max_drawdown` | Mức sụt giảm lớn nhất (từng phiên) | Rolling Maximum Drawdown | Trong 252 phiên, mua đúng đỉnh rồi giữ đến đáy sau đó thì mất bao nhiêu. | Số âm: −0,35 là từng rơi 35% từ đỉnh. Càng gần 0 càng êm. |
| `features.max_return` | Phiên tăng mạnh nhất | Maximum Daily Return (MAX) | Mức tăng của phiên tốt nhất trong 21 phiên. | 0,069 nghĩa là vừa có phiên tăng 6,9%, gần kịch trần. Số nhỏ: tháng qua không có phiên bùng nổ nào. |
| `features.momentum_12_1` | Đà giá 12 tháng, bỏ tháng gần nhất | 12-1 Momentum | Giá tăng bao nhiêu từ một năm trước đến một tháng trước. Bỏ tháng gần nhất vì biến động ngắn hạn hay đảo chiều. | Dương cao: cổ phiếu có đà dài hạn. Là thước đo quen thuộc khi xếp hạng cổ phiếu theo đà giá. |
| `features.parkinson` | Biến động Parkinson | Parkinson Volatility | Độ dao động một năm, ước tính từ khoảng cách giá cao–thấp của 21 phiên. | 0,30 nghĩa là dao động khoảng 30% một năm. Bắt được dao động trong phiên mà giá đóng cửa không cho thấy. |
| `features.price_to_high` | Giá so với đỉnh một năm | Price to 52-Week High | Giá hôm nay bằng bao nhiêu phần giá đóng cửa cao nhất 252 phiên. | Bằng 1: đang ở đỉnh. 0,8: thấp hơn đỉnh 20%. |
| `features.price_to_low` | Giá so với đáy một năm | Price to 52-Week Low | Giá hôm nay gấp bao nhiêu lần giá đóng cửa thấp nhất 252 phiên. | Bằng 1: đang ở đáy. 1,5: đã lên 50% từ đáy. |
| `features.relative_return` | Mức hơn kém VN-Index | Relative Return | Cổ phiếu tăng hơn hay kém VN-Index bao nhiêu sau 63 phiên, khoảng một quý. | 0,05 nghĩa là hơn VN-Index 5 điểm %. Âm: kém VN-Index. |
| `features.return` | Lợi suất theo kỳ | Period Return | Giá thay đổi bao nhiêu % so với 5, 21, 63, 126 hoặc 252 phiên trước. | 0,05 nghĩa là tăng 5%. Âm: giảm. Kỳ mặc định là 5 phiên, tức một tuần. |
| `features.rogers_satchell` | Biến động Rogers–Satchell | Rogers–Satchell Volatility | Độ dao động một năm, ước tính từ bốn giá của 21 phiên theo cách không bị lệch khi giá đang có xu hướng. | 0,30 nghĩa là dao động khoảng 30% một năm. Hợp với cổ phiếu đang tăng hoặc giảm đều; bỏ qua khoảng trống giá qua đêm. |
| `features.shock_asymmetry` | Độ lệch giữa cú sốc giảm và cú sốc tăng | Shock Asymmetry | Trong 252 phiên, số phiên giảm sốc nhiều hơn hay ít hơn số phiên tăng sốc. Sốc là lệch quá 2 lần độ lệch chuẩn. | Dương: hay bị giảm sốc hơn. Âm: hay có phiên tăng sốc hơn. 0: ngang nhau. |
| `features.skew` | Độ lệch – Nghiêng về cú tăng hay cú giảm (từng phiên) | Skewness | Các phiên biến động lớn trong 252 phiên nghiêng về phía tăng hay phía giảm. | Dương: thỉnh thoảng có cú tăng lớn. Âm: thỉnh thoảng có cú giảm sâu. 0: cân đối. |
| `features.trend_r2` | Độ đều của xu hướng | Trend R-Squared | Giá 63 phiên đi đều theo một đường hay đi giật cục, thang 0–1. | Gần 1: đi rất đều. Gần 0: không có xu hướng. Hướng lên hay xuống xem ở độ dốc xu hướng. |
| `features.trend_slope` | Độ dốc xu hướng | Trend Slope (annualized) | Nếu giữ đúng nhịp của 63 phiên vừa qua thì một năm giá đi được bao nhiêu. | 0,20 nghĩa là nhịp này tương đương tăng khoảng 20% một năm. Âm: đang xuống. Đây là nhịp hiện tại, không phải dự báo. |
| `features.ulcer_index` | Ulcer Index – Mức đau khi nắm giữ, một năm (từng phiên) | Ulcer Index | Giá thường nằm dưới đỉnh cũ bao sâu trong 252 phiên; rơi càng sâu và càng lâu thì số càng lớn. | 0,10 nghĩa là giá thường nằm dưới đỉnh khoảng 10%. Gần 0: giá luôn sát đỉnh. |
| `features.up_beta` | Beta khi thị trường tăng (từng phiên) | Upside Beta | Giống beta nhưng chỉ tính những phiên VN-Index tăng, trong 252 phiên. | Lớn hơn beta khi thị trường giảm: lúc lên hưởng nhiều hơn lúc xuống phải chịu. |
| `features.up_capture` | Mức hưởng theo khi thị trường tăng | Upside Capture Ratio | Trong các phiên VN-Index tăng, cổ phiếu được bằng bao nhiêu lần chỉ số, tính trên 252 phiên. | Trên 1: tăng nhiều hơn thị trường. Dưới 1: tăng ít hơn. Nên đặt cạnh mức chịu đòn khi thị trường giảm. |
| `features.up_ratio` | Tỷ lệ phiên tăng | Percent of Up Days | Bao nhiêu phần số phiên trong 252 phiên giá đóng cửa tăng. | 0,45 nghĩa là cứ 100 phiên có 45 phiên tăng. Không nói tăng nhiều hay ít. |
| `features.variance_ratio` | Tỷ số phương sai – Giá có đi ngẫu nhiên không | Variance Ratio (Lo–MacKinlay) | So dao động của 5 phiên gộp lại với 5 lần dao động của một phiên, tính trên 252 phiên. | Bằng 1: giá đi ngẫu nhiên. Trên 1: có quán tính, hay đi tiếp. Dưới 1: hay quay đầu. |
| `features.volatility` | Độ biến động (từng phiên) | Historical Volatility (annualized) | Giá dao động mạnh cỡ nào, tính từ 21 phiên rồi quy về một năm. | 0,30 nghĩa là dao động khoảng 30% một năm. Càng cao, giá càng khó đoán. |
| `features.yang_zhang` | Biến động Yang–Zhang | Yang–Zhang Volatility | Độ dao động một năm, ước tính từ cả khoảng trống giá qua đêm lẫn dao động trong phiên của 21 phiên. | 0,30 nghĩa là dao động khoảng 30% một năm. Là cách tính đủ nhất trong nhóm dùng bốn giá của phiên. |
| `features.zero_return_ratio` | Tỷ lệ phiên đứng giá (từng phiên) | Zero-Return Ratio | Bao nhiêu phần số phiên trong 252 phiên giá đóng cửa không đổi. | Càng cao, cổ phiếu càng ít người giao dịch hoặc bước giá quá lớn so với giá. |
| `features.zero_volume_ratio` | Tỷ lệ phiên không có giao dịch | Zero-Volume Ratio | Bao nhiêu phần số phiên trong 252 phiên không khớp được lệnh nào. | Lớn hơn 0 đã là dấu hiệu kém thanh khoản: có phiên muốn bán cũng không bán được. |

## 7. Rủi ro và hiệu suất (`risk`, 39)

Tính một con số cho cả giai đoạn đưa vào, dùng được cho một cổ phiếu, một danh mục hoặc một chiến lược. Số dạng tỷ lệ:
0,15 = 15%.

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `risk.alpha` | Alpha – Phần lời vượt thị trường | Jensen's Alpha | Lợi nhuận một năm còn lại sau khi trừ phần chỉ do thị trường lên xuống mang lại. | 0,05 nghĩa là hơn khoảng 5% một năm so với mức rủi ro thị trường đã chịu. Âm: kém hơn. |
| `risk.alpha_compounded` | Alpha tính theo lãi kép | Compounded Alpha | Giống alpha nhưng quy về một năm theo lãi kép thay vì cộng dồn. | Đọc như alpha. Hai cách chỉ lệch nhau rõ khi con số lớn. |
| `risk.amihud` | Amihud – Độ kém thanh khoản (cả giai đoạn) | Amihud Illiquidity | Giá bị đẩy đi bao nhiêu cho mỗi tỷ đồng giao dịch, trung bình cả giai đoạn. | Càng lớn càng kém thanh khoản: ít tiền cũng làm giá chạy mạnh. |
| `risk.annual_return` | Lợi nhuận quy năm | Annualized Return (CAGR) | Mỗi năm lãi kép bao nhiêu thì ra đúng kết quả của cả giai đoạn. | 0,12 nghĩa là lãi 12% một năm. Giai đoạn ngắn hơn một năm thì con số này dễ phóng đại. |
| `risk.annual_volatility` | Độ biến động quy năm (cả giai đoạn) | Annualized Volatility | Lợi suất từng phiên dao động mạnh cỡ nào, quy về một năm. | 0,30 nghĩa là dao động khoảng 30% một năm. Càng cao càng khó đoán. |
| `risk.beta` | Beta – Độ nhạy với thị trường (cả giai đoạn) | Beta | Thị trường đi 1% thì khoản đầu tư thường đi bao nhiêu %. | Bằng 1: lên xuống mạnh bằng thị trường. 1,5: mạnh gấp rưỡi. Dưới 1: trầm hơn. Âm: hay đi ngược. |
| `risk.calmar_ratio` | Calmar – Lời trên mỗi phần sụt giảm | Calmar Ratio | Lợi nhuận quy năm chia cho mức sụt giảm lớn nhất. | Bằng 1: lời một năm vừa bằng lần rơi sâu nhất. Càng cao càng tốt. |
| `risk.cumulative_return` | Lợi nhuận cả giai đoạn | Cumulative Return | Từ đầu đến cuối giai đoạn lãi hay lỗ tổng cộng bao nhiêu %. | 0,25 nghĩa là lãi 25%: 100 đồng thành 125 đồng. |
| `risk.cvar` | CVaR – Mức lỗ bình quân của những phiên tệ nhất | Conditional Value at Risk (Expected Shortfall) | Trung bình mức lỗ của 5% số phiên xấu nhất. Đây là tên gọi ngắn của cách tính theo số liệu lịch sử. | 0,04 nghĩa là trong nhóm 5% phiên xấu nhất, bình quân mỗi phiên lỗ 4%. Luôn lớn hơn hoặc bằng VaR. |
| `risk.cvar_historical` | CVaR theo số liệu lịch sử | Historical CVaR | Trung bình mức lỗ của 5% số phiên xấu nhất đã xảy ra. | 0,04 nghĩa là bình quân lỗ 4% trong những phiên đó. Chỉ biết điều đã xảy ra, không biết cú sốc chưa từng có. |
| `risk.cvar_normal` | CVaR theo phân phối chuẩn | Parametric (Normal) CVaR | Mức lỗ bình quân của nhóm phiên xấu nhất, nếu giả định lợi suất theo phân phối chuẩn (hình chuông). | Thấp hơn CVaR lịch sử ở cả 9 mã mẫu, vì cổ phiếu hay có phiên tệ hơn giả định hình chuông. |
| `risk.dimson_beta` | Beta Dimson – Beta cho cổ phiếu ít giao dịch | Dimson Beta | Beta có tính thêm phiên liền trước và liền sau của thị trường, vì cổ phiếu ít giao dịch thường phản ứng chậm. | Cao hơn beta thường nhiều: cổ phiếu chạy theo thị trường nhưng trễ nhịp. |
| `risk.down_beta` | Beta khi thị trường giảm (cả giai đoạn) | Downside Beta | Giống beta nhưng chỉ tính những phiên thị trường giảm. | Lớn hơn beta thường: thị trường xấu thì rơi nặng hơn bình thường. |
| `risk.downside_deviation` | Độ biến động chiều giảm | Downside Deviation | Giống độ biến động nhưng chỉ tính các phiên lỗ, quy về một năm. | Càng thấp càng tốt. Dùng khi không coi phiên tăng mạnh là rủi ro. |
| `risk.drawdowns` | Chuỗi sụt giảm từ đỉnh | Drawdown Series | Ở từng phiên, tài sản đang thấp hơn đỉnh cũ bao nhiêu %. | Bằng 0: đang ở đỉnh. −0,15: thấp hơn đỉnh 15%. |
| `risk.information_ratio` | Information Ratio – Thắng thị trường có đều không | Information Ratio | Phần lời hơn thị trường chia cho độ thất thường của chính phần hơn đó. | Trên 0,5 thường được coi là tốt. Âm: thua thị trường. |
| `risk.kurtosis` | Độ nhọn – Hay có phiên cực đoan không (cả giai đoạn) | Excess Kurtosis | Những phiên tăng hoặc giảm quá mạnh có nhiều hơn mức bình thường không. | Bằng 0: như phân phối chuẩn (hình chuông). Càng dương: càng hay có phiên biến động bất ngờ. |
| `risk.limit_hit_ratio` | Tỷ lệ phiên chạm trần hoặc sàn (cả giai đoạn) | Limit-Hit Ratio | Bao nhiêu phần số phiên đóng cửa tăng hoặc giảm từ 6,5% trở lên (biên độ HOSE 7%). | 0,03 nghĩa là cứ 100 phiên có 3 phiên như vậy. Càng cao, giá càng dễ bị kẹt, muốn mua hoặc bán đều khó. |
| `risk.m2` | M² – Lợi nhuận khi đưa về cùng rủi ro với thị trường | Modigliani M² | Nếu chỉnh danh mục cho dao động mạnh bằng thị trường thì mỗi năm lời bao nhiêu. | Cao hơn lợi nhuận thị trường: đáng với rủi ro đã chịu. Dễ hiểu hơn Sharpe vì ra thẳng số %. |
| `risk.m2_alpha` | M² Alpha – Phần hơn thị trường ở cùng rủi ro | M² Alpha | M² trừ lợi nhuận của thị trường. | Dương: ở cùng mức rủi ro vẫn lời hơn thị trường. Âm: kém hơn. |
| `risk.max_drawdown` | Mức sụt giảm lớn nhất (cả giai đoạn) | Maximum Drawdown | Mua đúng đỉnh rồi giữ đến đáy sâu nhất sau đó thì mất bao nhiêu. | Số âm: −0,35 là từng rơi 35% từ đỉnh. Càng gần 0 càng êm. |
| `risk.omega_ratio` | Omega – Tổng được trên tổng mất | Omega Ratio | Cộng hết phần lời của các phiên lãi rồi chia cho tổng phần lỗ của các phiên lỗ. | Trên 1: được nhiều hơn mất. 1,2: được 1,2 đồng cho mỗi đồng mất. |
| `risk.r_squared` | R² – Phần dao động do thị trường | R-Squared | Bao nhiêu phần dao động được thị trường giải thích, thang 0–1. | 0,6 nghĩa là 60% dao động đi theo thị trường, 40% là chuyện riêng. R² thấp thì beta kém tin cậy. |
| `risk.returns` | Lợi suất từng phiên | Daily Returns | Đổi chuỗi giá thành mức tăng giảm % từng phiên. Là bước chuẩn bị cho mọi thước đo rủi ro khác. | 0,01 nghĩa là tăng 1% trong phiên. Phiên đầu không có số vì chưa có phiên trước để so. |
| `risk.sharpe_ratio` | Sharpe – Lời trên mỗi phần rủi ro | Sharpe Ratio | Lợi nhuận vượt lãi suất an toàn, chia cho độ biến động, quy về một năm. | Trên 1 thường được coi là tốt, trên 2 là rất tốt. Âm: thua lãi suất an toàn đã đặt (mặc định 0%). |
| `risk.skew` | Độ lệch – Nghiêng về cú tăng hay cú giảm (cả giai đoạn) | Skewness | Các phiên biến động lớn nghiêng về phía tăng hay phía giảm. | Dương: thỉnh thoảng có cú tăng lớn. Âm: thỉnh thoảng có cú giảm sâu. 0: cân đối. |
| `risk.sortino_ratio` | Sortino – Lời trên mỗi phần rủi ro giảm | Sortino Ratio | Giống Sharpe nhưng chỉ coi phần dao động xuống là rủi ro. | Càng cao càng tốt. Thường lớn hơn Sharpe, nên chỉ so Sortino với Sortino. |
| `risk.stability` | Độ đều của tài sản | Stability of Returns | Tài sản đi đều theo một đường thẳng hay lên xuống giật cục, thang 0–1. | Gần 1: đi rất đều (đều lên hoặc đều xuống). Gần 0: thất thường. |
| `risk.summary` | Bảng tổng hợp rủi ro | Risk Summary | Tính một lượt 33 thước đo của nhóm này, hoặc 21 thước đo nếu không đưa chỉ số thị trường vào. | Dùng để xem toàn cảnh một cổ phiếu hoặc danh mục trước khi đi vào từng con số. |
| `risk.tail_ratio` | Tail Ratio – Cú tăng lớn so với cú giảm lớn | Tail Ratio | So mốc mở đầu nhóm 5% phiên tốt nhất với mốc mở đầu nhóm 5% phiên xấu nhất. | Trên 1: cú tăng lớn mạnh hơn cú giảm lớn. Dưới 1: ngược lại. |
| `risk.tracking_error` | Tracking Error – Mức lệch khỏi chỉ số | Tracking Error | Lợi nhuận từng phiên lệch khỏi chỉ số nhiều hay ít, quy về một năm. | Gần 0: bám sát chỉ số, giống quỹ ETF. Càng lớn: đi khác thị trường càng nhiều. |
| `risk.treynor_ratio` | Treynor – Lời trên mỗi phần rủi ro thị trường | Treynor Ratio | Lợi nhuận một năm chia cho beta. | Càng cao càng tốt, dùng để so các danh mục đã phân tán. Không có ý nghĩa khi beta gần 0 hoặc âm. |
| `risk.ulcer_index` | Ulcer Index – Mức đau khi nắm giữ (cả giai đoạn) | Ulcer Index | Tài sản thường nằm dưới đỉnh cũ bao sâu; rơi càng sâu và càng lâu thì số càng lớn. | 0,10 nghĩa là thường nằm dưới đỉnh khoảng 10%. Gần 0: luôn sát đỉnh. |
| `risk.up_beta` | Beta khi thị trường tăng (cả giai đoạn) | Upside Beta | Giống beta nhưng chỉ tính những phiên thị trường tăng. | Lớn hơn beta khi thị trường giảm: lúc lên hưởng nhiều hơn lúc xuống phải chịu. |
| `risk.var` | VaR – Mức lỗ một phiên hiếm khi vượt | Value at Risk | Mức lỗ mà 95% số phiên không vượt quá. Đây là tên gọi ngắn của cách tính theo số liệu lịch sử. | 0,03 nghĩa là cứ 100 phiên thì khoảng 5 phiên lỗ hơn 3%. Không nói 5 phiên đó lỗ tới đâu; muốn biết thì xem CVaR. |
| `risk.var_cornish_fisher` | VaR chỉnh theo độ lệch và độ nhọn | Cornish–Fisher (Modified) VaR | VaR theo phân phối chuẩn, chỉnh thêm cho cổ phiếu hay có cú sốc hoặc nghiêng về một phía. | Sát VaR lịch sử hơn cách tính hình chuông ở 7 trên 9 mã mẫu (mốc 99%). |
| `risk.var_historical` | VaR theo số liệu lịch sử | Historical VaR | Xếp các phiên đã qua từ xấu đến tốt rồi lấy mức lỗ ở mốc 5% xấu nhất. | 0,03 nghĩa là cứ 100 phiên thì khoảng 5 phiên lỗ hơn 3%. Chỉ biết điều đã xảy ra. |
| `risk.var_normal` | VaR theo phân phối chuẩn | Parametric (Normal) VaR | Mức lỗ ở mốc 5% xấu nhất, nếu giả định lợi suất theo phân phối chuẩn (hình chuông). | Ở 9 mã mẫu: cao hơn VaR lịch sử ở mốc 95% nhưng thấp hơn ở mốc 99%, nên dễ xem nhẹ các phiên tệ nhất. |
| `risk.zero_return_ratio` | Tỷ lệ phiên đứng giá (cả giai đoạn) | Zero-Return Ratio | Bao nhiêu phần số phiên giá đóng cửa không đổi. | Càng cao, cổ phiếu càng ít người giao dịch hoặc bước giá quá lớn so với giá. |

## 8. Tỷ số tài chính (`fa`, 114)

"Một năm" là 4 quý gần nhất, trừ khi ghi khác. Số dạng tỷ lệ: 0,15 = 15%. Các tỷ số chỉ nên so giữa doanh nghiệp cùng
ngành, hoặc so một doanh nghiệp với chính nó qua các kỳ.

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `fa.RT_ASSETS_CURRENT_DEPOSITS` | Tiền gửi không kỳ hạn | Current (Demand) Deposits | Số tiền khách gửi ngân hàng mà rút lúc nào cũng được, lãi gần như bằng 0. | Nguồn vốn rẻ nhất của ngân hàng. Nguồn dữ liệu của SSI hiện chưa có dòng này nên luôn để trống. |
| `fa.RT_ASSETS_DEPOSITS_CUSTOMERS` | Tiền gửi khách hàng | Customer Deposits | Tổng số tiền khách hàng đang gửi ở ngân hàng. | Nguồn vốn chính để cho vay. Tăng đều là dấu hiệu huy động tốt. |
| `fa.RT_ASSETS_DEPOSITS_SPECIAL` | Tiền gửi vốn chuyên dùng | Special-Purpose Deposits | Số tiền khách gửi ngân hàng dành riêng cho một mục đích đã định. | Được cộng vào khi tính CASA. Nguồn dữ liệu của SSI hiện chưa có dòng này nên luôn để trống. |
| `fa.RT_ASSETS_MARGIN_DEPOSITS` | Tiền gửi ký quỹ | Margin Deposits | Số tiền khách đặt cọc ở ngân hàng, ví dụ để mở thư tín dụng hoặc bảo lãnh. | Được cộng vào khi tính CASA. Nguồn dữ liệu của SSI hiện chưa có dòng này nên luôn để trống. |
| `fa.RT_BANK_ACCRUED_INTEREST_TO_LOANS` | Lãi dự thu trên dư nợ | Accrued Interest to Loans | Phần lãi và phí ngân hàng đã ghi vào sổ nhưng chưa thu được tiền, so với tổng cho vay. | Tăng nhanh: có thể lợi nhuận chưa thành tiền hoặc khách trả chậm. |
| `fa.RT_BANK_CAR` | CAR – Tỷ lệ an toàn vốn | Capital Adequacy Ratio | Vốn tự có của ngân hàng so với tài sản đã tính theo mức rủi ro. | Quy định ở Việt Nam yêu cầu tối thiểu 8%. Nguồn dữ liệu của SSI hiện chưa có dòng này nên luôn để trống. |
| `fa.RT_BANK_CASA` | CASA – Tỷ lệ tiền gửi không kỳ hạn | Current Account Savings Account Ratio | Phần tiền gửi không kỳ hạn (cùng ký quỹ và vốn chuyên dùng) trong tổng tiền gửi khách hàng. | Càng cao, vốn đầu vào càng rẻ. Nguồn dữ liệu của SSI hiện chưa có dòng này nên luôn để trống. |
| `fa.RT_BANK_CIR` | CIR – Chi phí trên thu nhập | Cost-to-Income Ratio | Để có 100 đồng thu nhập, ngân hàng tốn bao nhiêu đồng chi phí hoạt động, tính riêng trong kỳ. | Số mang dấu âm: −0,35 là tốn 35 đồng. Càng gần 0, bộ máy càng gọn. |
| `fa.RT_BANK_COF` | COF – Chi phí vốn | Cost of Funds | Ngân hàng trả lãi bình quân bao nhiêu % một năm cho số tiền huy động được. | Số mang dấu âm: −0,04 là trả 4%. Càng gần 0, vốn càng rẻ. |
| `fa.RT_BANK_DEPOSIT_GROWTH` | Tăng trưởng tiền gửi | Deposit Growth | Tiền gửi khách hàng tăng hay giảm bao nhiêu % so với kỳ liền trước. | 0,04 nghĩa là tăng 4%. Chậm hơn tăng trưởng cho vay trong thời gian dài: ngân hàng dễ phải huy động đắt hơn. |
| `fa.RT_BANK_EQUITY_TO_LOANS` | Vốn chủ trên dư nợ | Equity to Loans | Vốn chủ sở hữu của ngân hàng so với tổng cho vay. | Càng cao, tấm đệm chịu lỗ khi có nợ xấu càng dày. |
| `fa.RT_BANK_LDR` | LDR – Cho vay trên tiền gửi | Loan-to-Deposit Ratio | Ngân hàng cho vay bao nhiêu so với số tiền gửi của khách hàng. | Bằng 1: huy động bao nhiêu cho vay hết bấy nhiêu. Trên 1: phải dựa thêm nguồn vốn khác. Cách tính này đơn giản hơn LDR theo quy định. |
| `fa.RT_BANK_LLR_TO_LOANS` | Dự phòng trên dư nợ | Loan-Loss Reserves to Loans | Số tiền dự phòng rủi ro đã để dành so với tổng cho vay. | 0,02 nghĩa là đã để dành 2% dư nợ cho khả năng mất vốn. |
| `fa.RT_BANK_LOAN_GROWTH` | Tăng trưởng cho vay | Loan Growth | Dư nợ cho vay tăng hay giảm bao nhiêu % so với kỳ liền trước. | 0,04 nghĩa là tăng 4%. Tăng quá nhanh có thể kéo theo nợ xấu về sau. |
| `fa.RT_BANK_NIM` | NIM – Biên lãi thuần | Net Interest Margin | Thu nhập lãi sau khi trừ lãi phải trả, so với tài sản sinh lãi bình quân. | 0,035 nghĩa là mỗi 100 đồng tài sản sinh lãi đem về 3,5 đồng một năm. Càng cao, cho vay càng có lời. |
| `fa.RT_BANK_NOII` | Thu nhập ngoài lãi so với thu nhập lãi | Non-Interest Income to Net Interest Income | Thu từ phí, ngoại hối, chứng khoán và các khoản khác bằng bao nhiêu phần thu nhập lãi thuần, tính riêng trong kỳ. | Càng cao, ngân hàng càng bớt phụ thuộc vào cho vay. |
| `fa.RT_BANK_NPL` | NPL – Tỷ lệ nợ xấu | Non-Performing Loan Ratio | Phần nợ quá hạn nặng hoặc khó đòi trong tổng cho vay. | Càng thấp càng tốt, 3% là mốc hay được nhắc tới. Nguồn dữ liệu của SSI hiện chưa có dòng này nên luôn để trống. |
| `fa.RT_BANK_NPL_COVERAGE` | Tỷ lệ bao phủ nợ xấu | NPL Coverage Ratio | Dự phòng đã trích che được bao nhiêu phần nợ xấu. | Số mang dấu âm: −1,2 là dự phòng bằng 120% nợ xấu. Nguồn dữ liệu của SSI hiện chưa có nợ xấu nên luôn để trống. |
| `fa.RT_BANK_PROVISION_TO_LOANS` | Chi phí tín dụng | Credit Cost (Provision Expense to Loans) | Một năm ngân hàng trích thêm bao nhiêu % dư nợ để phòng mất vốn. | Số mang dấu âm: −0,015 là 1,5% dư nợ. Càng xa 0, nợ xấu càng ăn vào lợi nhuận. |
| `fa.RT_BANK_PROVISION_TO_PPOP` | Dự phòng trên lợi nhuận trước dự phòng | Provision to Pre-Provision Profit | Bao nhiêu phần lợi nhuận phải để ra cho trích lập dự phòng. | 0,3 nghĩa là cứ 100 đồng làm ra thì 30 đồng để dự phòng. Càng cao, lợi nhuận càng bị bào mòn. |
| `fa.RT_BANK_YIEA` | Lãi suất đầu ra bình quân | Yield on Earning Assets | Mỗi 100 đồng tài sản sinh lãi (cho vay, gửi ngân hàng khác, chứng khoán đầu tư) thu về bao nhiêu đồng lãi một năm. | 0,07 nghĩa là thu về 7 đồng, tức 7% một năm. Khoảng cách với chi phí vốn (COF) là phần lời từ chênh lệch lãi suất. |
| `fa.RT_CF_CAPEX_TO_DA` | Đầu tư tài sản so với khấu hao | Capex to Depreciation | Tiền mua sắm tài sản cố định gấp bao nhiêu lần phần hao mòn trong một năm. | Trên 1: đang mở rộng. Quanh 1: chỉ bù phần hao mòn. Dưới 1: đầu tư ít hơn hao mòn. |
| `fa.RT_CF_CROA` | CROA – Tiền làm ra trên tài sản | Cash Return on Assets | Dòng tiền từ kinh doanh một năm so với tổng tài sản bình quân. | Giống ROA nhưng tính bằng tiền thật thu về. Thấp hơn ROA nhiều: lợi nhuận chưa thành tiền. |
| `fa.RT_CF_CROE` | CROE – Tiền làm ra trên vốn chủ | Cash Return on Equity | Dòng tiền từ kinh doanh một năm so với vốn chủ bình quân. | Giống ROE nhưng tính bằng tiền thật thu về. Thấp hơn ROE nhiều: lợi nhuận chưa thành tiền. |
| `fa.RT_CF_DEBT_COVERAGE` | Dòng tiền trên nợ vay | Cash Flow to Debt | Dòng tiền kinh doanh một năm bằng bao nhiêu phần tổng nợ vay. | 0,25 nghĩa là cần khoảng 4 năm dòng tiền để trả hết nợ vay. Càng cao càng an toàn. |
| `fa.RT_CF_DEBT_PAYMENT` | Dòng tiền so với nợ gốc đã trả | Cash Flow to Debt Repayment | Dòng tiền kinh doanh gấp bao nhiêu lần số nợ gốc đã trả trong năm. | Trên 1: tự trả được nợ gốc bằng tiền kinh doanh. Dưới 1: phải vay mới hoặc dùng tiền để dành. |
| `fa.RT_CF_DIVIDEND_PAYMENT` | Dòng tiền so với cổ tức đã trả | Cash Flow to Dividends | Dòng tiền kinh doanh gấp bao nhiêu lần cổ tức tiền mặt đã trả trong năm. | Trên 1: cổ tức có tiền thật chống lưng. Dưới 1: chia nhiều hơn số tiền làm ra. |
| `fa.RT_CF_FCF` | FCF – Dòng tiền tự do | Free Cash Flow | Tiền còn lại từ kinh doanh sau khi mua sắm tài sản cố định, đã cộng tiền thanh lý tài sản. | Dương: có tiền dư để trả nợ, chia cổ tức. Âm: đang đầu tư lớn hoặc kinh doanh chưa ra tiền. |
| `fa.RT_CF_FCF_YIELD` | Lợi suất dòng tiền tự do | FCF Yield | Dòng tiền tự do một năm so với vốn hóa thị trường. | 0,08 nghĩa là mua cả công ty ở giá hiện tại thì mỗi năm thu về 8% bằng tiền. Càng cao, giá càng rẻ. |
| `fa.RT_CF_FCFE` | FCFE – Dòng tiền tự do của cổ đông | Free Cash Flow to Equity | Tiền còn lại cho cổ đông sau khi đầu tư, đã cộng tiền vay thêm và trừ nợ gốc đã trả. | Là số tiền có thể chia cho cổ đông mà không phải xoay thêm nguồn khác. |
| `fa.RT_CF_FCFF` | FCFF – Dòng tiền tự do của doanh nghiệp | Free Cash Flow to Firm | Tiền làm ra cho cả chủ nợ lẫn cổ đông sau khi đầu tư, chưa trừ lãi vay. | Dùng để định giá cả doanh nghiệp bằng cách quy dòng tiền tương lai về hiện tại. |
| `fa.RT_CF_INCOME_QUALITY` | Chất lượng lợi nhuận (tiền trên lãi) | Quality of Income (CFO / Net Income) | Mỗi đồng lãi sau thuế đi kèm bao nhiêu đồng tiền thật thu về từ kinh doanh. | Quanh 1 hoặc cao hơn: lãi có tiền đi kèm. Thấp kéo dài: lời trên sổ mà tiền chưa về. |
| `fa.RT_CF_INTEREST_COVERAGE` | Khả năng trả lãi vay bằng tiền | Cash Interest Coverage | Tiền từ kinh doanh, trước lãi vay và thuế, gấp bao nhiêu lần lãi vay đã trả. | Càng cao càng an toàn. Dưới 1: tiền làm ra không đủ trả lãi. |
| `fa.RT_CF_REINVESTMENT` | Khả năng tự lo vốn đầu tư | Capex Coverage (CFO / Capex) | Dòng tiền kinh doanh gấp bao nhiêu lần tiền mua tài sản cố định. | Trên 1: tự lo được vốn đầu tư. Dưới 1: phải vay hoặc huy động thêm. |
| `fa.RT_CF_TO_OPERATING_INCOME` | Dòng tiền trên lợi nhuận hoạt động | Cash Flow to Operating Income | Mỗi đồng lợi nhuận hoạt động cốt lõi (EBIT) đi kèm bao nhiêu đồng tiền thật. | Quanh 1 hoặc cao hơn là tốt. Thấp: tiền đang nằm ở hàng tồn kho hoặc khoản khách còn nợ. |
| `fa.RT_CF_TO_REVENUE` | Dòng tiền trên doanh thu | Operating Cash Flow Margin | Cứ 100 đồng doanh thu thì đem về bao nhiêu đồng tiền thật từ kinh doanh. | 0,12 nghĩa là 12 đồng, tức 12%. Càng cao và càng đều càng tốt. |
| `fa.RT_DUPONT_ASSET_TURNOVER` | DuPont – Vòng quay tài sản | DuPont Asset Turnover | Mỗi đồng tài sản tạo ra bao nhiêu đồng doanh thu một năm. Là một mảnh ghép của ROE. | 1,5 nghĩa là mỗi đồng tài sản tạo ra 1,5 đồng doanh thu. Tăng lên thì ROE tăng theo. |
| `fa.RT_DUPONT_EBIT_MARGIN` | DuPont – Biên lợi nhuận hoạt động | DuPont EBIT Margin | Trong 100 đồng doanh thu, hoạt động cốt lõi còn lại bao nhiêu đồng lời. Là một mảnh ghép của ROE. | 0,15 nghĩa là còn 15 đồng, tức 15%. Cho biết ROE có đến từ việc kinh doanh tốt hay không. |
| `fa.RT_DUPONT_INTEREST_BURDEN` | DuPont – Phần còn lại sau lãi vay | DuPont Interest Burden | Lợi nhuận trước thuế bằng bao nhiêu phần lợi nhuận hoạt động cốt lõi (EBIT). | Dưới 1: lãi vay ăn bớt lợi nhuận. Trên 1: có thêm thu nhập tài chính hoặc khoản ngoài hoạt động chính. |
| `fa.RT_DUPONT_LEVERAGE` | DuPont – Đòn bẩy tài chính | DuPont Equity Multiplier | Tổng tài sản gấp bao nhiêu lần vốn của cổ đông công ty mẹ. Là một mảnh ghép của ROE. | Càng cao, ROE càng được nợ đẩy lên và rủi ro càng lớn. |
| `fa.RT_DUPONT_NET_MARGIN` | DuPont – Biên lợi nhuận ròng | DuPont Net Profit Margin | Trong 100 đồng doanh thu, cổ đông công ty mẹ được bao nhiêu đồng lãi. Là một mảnh ghép của ROE. | 0,10 nghĩa là được 10 đồng, tức 10%. Tăng lên thì ROE tăng theo. |
| `fa.RT_DUPONT_PARENT_SHARE` | DuPont – Phần lãi của cổ đông công ty mẹ | DuPont Parent Share of Profit | Bao nhiêu phần lãi sau thuế thuộc về cổ đông công ty mẹ; phần còn lại là của cổ đông khác ở công ty con. | Bằng 1: hưởng trọn. Càng thấp, càng nhiều lãi nằm ở công ty con mà công ty mẹ không sở hữu hết. |
| `fa.RT_DUPONT_TAX_BURDEN` | DuPont – Phần còn lại sau thuế | DuPont Tax Burden | Lãi sau thuế bằng bao nhiêu phần lãi trước thuế. | 0,8 nghĩa là thuế lấy 20%. Gần 1: đang được ưu đãi thuế. |
| `fa.RT_EFF_ATR` | Vòng quay tổng tài sản | Asset Turnover | Mỗi đồng tài sản tạo ra bao nhiêu đồng doanh thu một năm. | Càng cao, tài sản càng được khai thác tốt. |
| `fa.RT_EFF_CASH_CYCLE` | Chu kỳ tiền mặt | Cash Conversion Cycle | Từ lúc trả tiền mua hàng đến lúc thu được tiền bán hàng mất bao nhiêu ngày. | Càng ngắn càng đỡ cần vốn. Âm: thu tiền khách trước khi phải trả nhà cung cấp. |
| `fa.RT_EFF_CIP_TO_FIXED_ASSETS` | Xây dựng dở dang trên tài sản cố định | Construction in Progress to Fixed Assets | Phần công trình đang làm dở so với tài sản cố định. | Cao: sắp có nhà máy hoặc dự án mới đi vào hoạt động, kèm rủi ro chậm tiến độ. |
| `fa.RT_EFF_DIO` | DIO – Số ngày tồn kho | Days Inventory Outstanding | Hàng nằm trong kho bình quân bao nhiêu ngày trước khi bán được. | Tăng lên: hàng bán chậm lại hoặc đang tích trữ. |
| `fa.RT_EFF_DPO` | DPO – Số ngày trả tiền nhà cung cấp | Days Payable Outstanding | Bình quân bao nhiêu ngày sau khi mua hàng, doanh nghiệp mới trả tiền nhà cung cấp. | Dài: tận dụng được vốn của nhà cung cấp. Quá dài có thể là dấu hiệu thiếu tiền. |
| `fa.RT_EFF_DSO` | DSO – Số ngày thu tiền khách hàng | Days Sales Outstanding | Bán hàng xong, bình quân bao nhiêu ngày thì thu được tiền. | Tăng lên: khách trả chậm hơn, hoặc phải cho mua chịu dễ hơn để bán được hàng. |
| `fa.RT_EFF_EQUITY_TURNOVER` | Vòng quay vốn chủ | Equity Turnover | Mỗi đồng vốn chủ tạo ra bao nhiêu đồng doanh thu một năm. | Cao có thể do bán hàng tốt, cũng có thể do vốn mỏng và vay nhiều. |
| `fa.RT_EFF_FATR` | Vòng quay tài sản cố định | Fixed Asset Turnover | Mỗi đồng nhà xưởng, máy móc tạo ra bao nhiêu đồng doanh thu một năm. | Tăng: tài sản được dùng hết công suất hơn. Giảm ngay sau đợt đầu tư lớn là bình thường. |
| `fa.RT_EFF_INVENTORY_TURNOVER` | Vòng quay hàng tồn kho | Inventory Turnover | Một năm kho hàng được bán hết rồi nhập lại bao nhiêu lần. | Càng cao, hàng bán càng nhanh. |
| `fa.RT_EFF_PAYABLE_TURNOVER` | Vòng quay phải trả người bán | Payables Turnover | Một năm doanh nghiệp trả hết nợ nhà cung cấp bao nhiêu lần. | Thấp: được trả chậm lâu hơn. Cao: trả tiền nhanh. |
| `fa.RT_EFF_RECEIVABLE_TURNOVER` | Vòng quay phải thu khách hàng | Receivables Turnover | Một năm doanh nghiệp thu hết tiền bán chịu bao nhiêu lần. | Càng cao, thu tiền càng nhanh. |
| `fa.RT_GROWTH_SUSTAINABLE` | Tốc độ tăng trưởng bền vững | Sustainable Growth Rate | Nếu chỉ dùng lợi nhuận giữ lại thì vốn chủ có thể tăng nhanh cỡ nào mỗi năm. | 0,12 nghĩa là tăng được 12% một năm mà không cần phát hành thêm cổ phiếu hay vay nặng hơn. |
| `fa.RT_LEV_DA` | Nợ phải trả trên tổng tài sản | Debt Ratio (Liabilities / Assets) | Bao nhiêu phần tài sản đến từ tiền đang nợ, gồm cả nợ vay lẫn nợ nhà cung cấp và nợ khác. | 0,6 nghĩa là 60% tài sản đến từ tiền nợ. Ngân hàng luôn rất cao, không so với doanh nghiệp thường. |
| `fa.RT_LEV_DE` | D/E – Nợ phải trả trên vốn chủ | Debt to Equity (Liabilities / Equity) | Tổng nợ phải trả gấp bao nhiêu lần vốn chủ sở hữu. | Bằng 1: nợ bằng vốn. Càng cao, rủi ro càng lớn. |
| `fa.RT_LEV_DEBT_ASSETS` | Nợ vay trên tổng tài sản | Borrowings to Assets | Bao nhiêu phần tài sản đến từ tiền đi vay, cả ngắn hạn và dài hạn. | 0,3 nghĩa là 30% tài sản đến từ tiền vay. Càng cao, gánh lãi vay càng nặng. |
| `fa.RT_LEV_EQUITY_TO_ASSETS` | Vốn chủ trên tổng tài sản | Equity Ratio | Bao nhiêu phần tài sản là tiền của chủ sở hữu. | 0,4 nghĩa là 40% tài sản là tiền của chủ. Càng cao càng ít phụ thuộc vào nợ. |
| `fa.RT_LEV_EQUITY_TO_LIABILITIES` | Vốn chủ trên nợ phải trả | Equity to Liabilities | Vốn chủ gấp bao nhiêu lần nợ phải trả. Là D/E lật ngược. | Trên 1: vốn nhiều hơn nợ. Càng cao càng an toàn. |
| `fa.RT_LEV_FINANCIAL_LEVERAGE` | Đòn bẩy tài chính | Financial Leverage (Assets / Equity) | Tổng tài sản gấp bao nhiêu lần vốn chủ. | Bằng 2: mỗi đồng vốn đi kèm 1 đồng nợ. Càng cao, lời lỗ càng bị khuếch đại. |
| `fa.RT_LEV_INTEREST_COVERAGE` | Khả năng trả lãi vay | Interest Coverage | Lợi nhuận hoạt động cốt lõi (EBIT) gấp bao nhiêu lần chi phí lãi vay. | Càng cao càng an toàn. Dưới 1: lời từ kinh doanh không đủ trả lãi. |
| `fa.RT_LEV_LOAN_EQUITY` | Nợ vay trên vốn chủ | Borrowings to Equity | Tiền đi vay, cả ngắn hạn và dài hạn, gấp bao nhiêu lần vốn chủ. | Chỉ tính khoản phải trả lãi, nên sát gánh nặng nợ hơn D/E. |
| `fa.RT_LEV_LT_DEBT_EQUITY` | Vay dài hạn trên vốn chủ | Long-Term Debt to Equity | Phần tiền vay trả sau hơn một năm gấp bao nhiêu lần vốn chủ. | Cao: hay gặp ở ngành cần vốn lớn như điện, hạ tầng, bất động sản. |
| `fa.RT_LEV_NET_DEBT` | Nợ vay ròng | Net Debt | Tiền đi vay trừ tiền mặt và đầu tư tài chính ngắn hạn. | Âm: tiền đang có nhiều hơn nợ vay. |
| `fa.RT_LEV_NET_DEBT_EBITDA` | Nợ vay ròng trên EBITDA | Net Debt to EBITDA | Dồn hết EBITDA để trả nợ thì mất bao nhiêu năm. | Càng thấp càng an toàn, dưới 3 thường được coi là ổn. Âm: thường do tiền nhiều hơn nợ vay. |
| `fa.RT_LEV_SHORT_DEBT_TO_CASH` | Vay ngắn hạn trên tiền | Short-Term Debt to Cash | Nợ vay phải trả trong một năm gấp bao nhiêu lần tiền và tiền gửi có kỳ hạn. | Dưới 1: đủ tiền trả ngay. Trên 1: phải trông vào dòng tiền mới hoặc vay lại. |
| `fa.RT_LQD_CASH_RATIO` | Hệ số thanh toán bằng tiền | Cash Ratio | Riêng số tiền đang có trả được bao nhiêu phần nợ ngắn hạn. | 0,3 nghĩa là trả ngay được 30%. Là thước đo khắt khe nhất trong ba hệ số thanh toán. |
| `fa.RT_LQD_CR` | Hệ số thanh toán hiện hành | Current Ratio | Tài sản ngắn hạn gấp bao nhiêu lần nợ ngắn hạn. | Trên 1: đủ tài sản ngắn hạn để trả nợ đến hạn trong năm. Dưới 1: dễ căng tiền. |
| `fa.RT_LQD_DEFENSIVE_INTERVAL` | Số ngày cầm cự | Defensive Interval Ratio | Nếu ngừng bán hàng, tiền và tài sản dễ đổi ra tiền đủ chi tiêu bao nhiêu ngày. | 90 nghĩa là cầm cự được khoảng 3 tháng. Càng dài càng an toàn. |
| `fa.RT_LQD_QR` | Hệ số thanh toán nhanh | Quick Ratio | Khả năng trả nợ ngắn hạn mà không phải trông vào hàng tồn kho. | Trên 1: trả được nợ ngắn hạn kể cả khi hàng tồn không bán được. |
| `fa.RT_PRT_EBIT_MARGIN` | Biên lợi nhuận hoạt động | EBIT Margin | 100 đồng doanh thu còn lại bao nhiêu đồng sau giá vốn, chi phí bán hàng và quản lý. | 0,15 nghĩa là còn 15 đồng, tức 15%. Càng cao, mảng kinh doanh chính càng có lời. |
| `fa.RT_PRT_EBITDA_MARGIN` | Biên EBITDA | EBITDA Margin | Giống biên lợi nhuận hoạt động nhưng cộng lại khấu hao, nên gần với tiền làm ra hơn. | Hợp để so các doanh nghiệp có mức khấu hao khác nhau. |
| `fa.RT_PRT_EFFECTIVE_TAX` | Thuế suất thực tế | Effective Tax Rate | Thuế thu nhập doanh nghiệp bằng bao nhiêu phần lãi trước thuế. | Mức phổ thông ở Việt Nam là 20%. Thấp hơn nhiều: đang được ưu đãi hoặc có thu nhập miễn thuế. |
| `fa.RT_PRT_GROSS_MARGIN` | Biên lợi nhuận gộp | Gross Margin | 100 đồng doanh thu còn lại bao nhiêu đồng sau khi trừ giá vốn hàng bán. | 0,25 nghĩa là còn 25 đồng, tức 25%. Cao và ổn định: có lợi thế về giá bán hoặc chi phí. |
| `fa.RT_PRT_NET_MARGIN` | Biên lợi nhuận ròng | Net Profit Margin | 100 đồng doanh thu cuối cùng còn lại bao nhiêu đồng lãi sau mọi chi phí và thuế. | 0,08 nghĩa là còn 8 đồng, tức 8%. Nên xem kèm tỷ trọng lợi nhuận khác để loại khoản bất thường. |
| `fa.RT_PRT_PRE_TAX_MARGIN` | Biên lợi nhuận trước thuế | Pre-Tax Margin | 100 đồng doanh thu còn lại bao nhiêu đồng lãi trước khi nộp thuế. | 0,10 nghĩa là còn 10 đồng, tức 10%. Tiện so các doanh nghiệp có mức ưu đãi thuế khác nhau. |
| `fa.RT_PRT_ROA` | ROA – Lợi nhuận trên tổng tài sản | Return on Assets | 100 đồng tài sản làm ra bao nhiêu đồng lãi một năm. | 0,08 nghĩa là lãi 8 đồng, tức 8%. Ngân hàng luôn thấp hơn nhiều vì tài sản rất lớn. |
| `fa.RT_PRT_ROCE` | ROCE – Lợi nhuận trên vốn dài hạn | Return on Capital Employed | Lợi nhuận hoạt động (EBIT) so với vốn dài hạn đang dùng, tức tổng tài sản trừ nợ ngắn hạn. | Cao hơn lãi suất đi vay: đồng vốn đang được dùng có lời. |
| `fa.RT_PRT_ROE` | ROE – Lợi nhuận trên vốn chủ | Return on Equity | 100 đồng vốn của cổ đông làm ra bao nhiêu đồng lãi một năm. | 0,20 nghĩa là lãi 20 đồng, tức 20%. Trên 15% thường được coi là tốt, nhưng cần xem kèm nợ vì vay nhiều cũng đẩy ROE lên. |
| `fa.RT_QUALITY_ACCRUALS_BS` | Lãi chưa thành tiền (theo bảng cân đối) | Balance-Sheet Accruals Ratio | Tài sản hoạt động thuần tăng bao nhiêu trong một năm; phần tăng đó là lãi đã ghi sổ mà chưa thành tiền. | Gần 0 hoặc âm: lãi có tiền thật đi kèm. Càng cao, càng cần xem lại chất lượng lợi nhuận. |
| `fa.RT_QUALITY_ACCRUALS_CF` | Lãi chưa thành tiền (theo dòng tiền) | Cash-Flow Accruals Ratio | Phần lãi không có dòng tiền kinh doanh và đầu tư đi kèm, so với tài sản hoạt động thuần. | Gần 0 hoặc âm: lãi có tiền thật đi kèm. Càng cao, càng cần xem lại chất lượng lợi nhuận. |
| `fa.RT_QUALITY_ASSOCIATE_SHARE` | Tỷ trọng lãi từ liên doanh, liên kết | Share of Profit from Associates | Lãi từ công ty liên doanh, liên kết bằng bao nhiêu phần lãi trước thuế. | Cao: lời phụ thuộc vào công ty mà doanh nghiệp không trực tiếp điều hành, và thường chưa phải tiền mặt. |
| `fa.RT_QUALITY_FINANCIAL_INCOME_SHARE` | Tỷ trọng thu nhập tài chính | Financial Income Share | Doanh thu tài chính (lãi tiền gửi, cổ tức, lãi bán khoản đầu tư…) bằng bao nhiêu phần lãi trước thuế. | Cao: lời không hẳn đến từ hoạt động chính. |
| `fa.RT_QUALITY_OTHER_PROFIT_SHARE` | Tỷ trọng lợi nhuận khác | Other Profit Share | Khoản lời lỗ bất thường (thanh lý tài sản, được bồi thường…) bằng bao nhiêu phần lãi trước thuế. | Cao: lợi nhuận kỳ này khó lặp lại. |
| `fa.RT_SCORE_ALTMAN_Z2` | Altman Z'' – Điểm nguy cơ mất khả năng trả nợ | Altman Z''-Score | Gộp bốn tỷ số tài chính thành một điểm đo nguy cơ phá sản. | Trên 2,6: an toàn. Dưới 1,1: nguy hiểm. Ở giữa: vùng xám. |
| `fa.RT_SCORE_BENEISH_M` | Beneish M – Dấu hiệu làm đẹp sổ sách | Beneish M-Score | Gộp tám thay đổi so với năm trước thành một điểm, để tìm doanh nghiệp có khả năng đã chỉnh lợi nhuận. | Trên −1,78: đáng nghi hơn. Chỉ là lời nhắc đọc kỹ báo cáo, không phải bằng chứng. |
| `fa.RT_SCORE_PIOTROSKI_F` | Piotroski F – Điểm sức khỏe tài chính | Piotroski F-Score | Chấm 9 câu hỏi đạt hay không đạt về lời lãi, nợ và hiệu quả, mỗi câu 1 điểm. | 8–9 điểm: khỏe và đang tốt lên. 0–2 điểm: yếu. |
| `fa.RT_SEC_FVTPL_TO_EQUITY` | Danh mục tự doanh trên vốn chủ | FVTPL Assets to Equity | Chứng khoán mà công ty chứng khoán tự nắm giữ để mua bán (nhóm FVTPL), so với vốn chủ. | Cao: lợi nhuận lên xuống mạnh theo thị trường. |
| `fa.RT_SEC_LOANS_TO_EQUITY` | Cho vay ký quỹ trên vốn chủ | Margin Loans to Equity | Tiền công ty chứng khoán cho khách vay ký quỹ và ứng trước, so với vốn chủ. | Quy định ở Việt Nam giới hạn cho vay ký quỹ ở 2 lần vốn chủ. Gần 2: gần hết chỗ cho vay thêm. |
| `fa.RT_VALUE_BVPS` | BVPS – Giá trị sổ sách mỗi cổ phiếu | Book Value per Share | Chia đều vốn của cổ đông công ty mẹ cho mỗi cổ phiếu thì được bao nhiêu đồng. | Đặt cạnh giá thị trường để ra P/B. |
| `fa.RT_VALUE_CFPS` | CFPS – Dòng tiền mỗi cổ phiếu | Cash Flow per Share | Dòng tiền kinh doanh một năm chia cho số cổ phiếu. | Thấp hơn EPS nhiều: lãi chưa thành tiền. |
| `fa.RT_VALUE_EARNINGS_YIELD` | E/P – Lợi suất lợi nhuận | Earnings Yield | Lãi một năm so với vốn hóa thị trường. Là P/E lật ngược. | 0,10 nghĩa là mỗi năm công ty lãi bằng 10% giá mua, tương đương P/E 10. Tiện so với lãi suất tiết kiệm. |
| `fa.RT_VALUE_EBIT` | EBIT – Lợi nhuận hoạt động cốt lõi | Earnings Before Interest and Taxes | Lợi nhuận gộp trừ chi phí bán hàng và quản lý, chưa tính lãi vay, thuế, thu nhập tài chính và khoản khác. | Cho biết riêng mảng kinh doanh chính lời bao nhiêu đồng một năm. |
| `fa.RT_VALUE_EBITDA` | EBITDA – Lợi nhuận trước lãi vay, thuế và khấu hao | Earnings Before Interest, Taxes, Depreciation and Amortization | EBIT cộng lại khấu hao, nên gần với số tiền mảng kinh doanh chính làm ra. | Hay dùng để so các công ty có mức khấu hao khác nhau. Không thay được dòng tiền thật. |
| `fa.RT_VALUE_EPS` | EPS – Lợi nhuận mỗi cổ phiếu | Earnings per Share | Lãi một năm của cổ đông công ty mẹ chia cho số cổ phiếu hiện tại. | Tăng đều qua các kỳ là dấu hiệu tốt. Chưa trừ quỹ khen thưởng và dùng số cổ phiếu hiện tại, nên có thể khác EPS trên báo cáo tài chính. |
| `fa.RT_VALUE_EQUITY` | Vốn chủ sở hữu | Shareholders' Equity | Tài sản trừ hết nợ phải trả, gồm cả phần của cổ đông thiểu số ở công ty con. | Phần thật sự thuộc về chủ sở hữu theo sổ sách, tính bằng đồng. |
| `fa.RT_VALUE_EV` | EV – Giá trị doanh nghiệp | Enterprise Value | Giá để mua trọn công ty: vốn hóa cộng nợ vay và phần cổ đông thiểu số, trừ tiền mặt. | Công bằng hơn vốn hóa khi so công ty vay nhiều với công ty vay ít. |
| `fa.RT_VALUE_EV_EBIT` | EV/EBIT – Giá cả doanh nghiệp trên lợi nhuận hoạt động | EV to EBIT | Mua trọn công ty thì trả bằng bao nhiêu năm lợi nhuận hoạt động. | Càng thấp càng rẻ. Âm: thường do hoạt động chính đang lỗ. |
| `fa.RT_VALUE_EV_EBITDA` | EV/EBITDA – Giá cả doanh nghiệp trên EBITDA | EV to EBITDA | Mua trọn công ty thì trả bằng bao nhiêu năm EBITDA. | Càng thấp càng rẻ. Ít bị nợ vay và khấu hao làm méo hơn P/E. |
| `fa.RT_VALUE_EV_OPERATING` | EV hoạt động – Giá của riêng mảng kinh doanh chính | Operating Enterprise Value | EV sau khi trừ thêm tiền gửi có kỳ hạn và khoản góp vốn vào công ty liên doanh, liên kết. | Dùng cho công ty có nhiều tiền gửi hoặc nhiều công ty liên kết. |
| `fa.RT_VALUE_EV_OPERATING_EBITDA` | EV hoạt động/EBITDA | Operating EV to EBITDA | Mua riêng mảng kinh doanh chính thì trả bằng bao nhiêu năm EBITDA. | Càng thấp càng rẻ. Sát hơn EV/EBITDA khi công ty giữ nhiều tiền gửi. |
| `fa.RT_VALUE_EV_SALES` | EV/Doanh thu | EV to Sales | Mua trọn công ty thì trả bao nhiêu đồng cho mỗi đồng doanh thu một năm. | Hữu ích khi công ty chưa có lãi. Biên lợi nhuận càng mỏng thì con số hợp lý càng phải thấp. |
| `fa.RT_VALUE_MARKET_CAP` | Vốn hóa thị trường | Market Capitalization | Giá cổ phiếu nhân số cổ phiếu: thị trường đang định giá phần vốn của công ty bao nhiêu tiền. | Cho biết công ty lớn hay nhỏ, và là đầu vào của P/E, P/B, P/S. |
| `fa.RT_VALUE_NET_CASH` | Tiền ròng | Net Cash | Tiền mặt và tiền gửi có kỳ hạn, trừ nợ vay. | Dương: tiền nhiều hơn nợ vay. Âm: nợ vay nhiều hơn tiền. |
| `fa.RT_VALUE_OUTSTANDING_SHARES` | Số cổ phiếu niêm yết | Shares Outstanding | Số cổ phiếu dùng để tính vốn hóa và các số chia theo cổ phiếu như EPS, BVPS. | SSI chỉ có số hiện tại, không có lịch sử, nên các kỳ quá xa để trống. |
| `fa.RT_VALUE_P_CF` | P/CF – Giá trên dòng tiền | Price to Cash Flow | Vốn hóa gấp bao nhiêu lần dòng tiền kinh doanh một năm. | Càng thấp càng rẻ. Khó làm đẹp hơn P/E. Âm: dòng tiền kinh doanh đang âm. |
| `fa.RT_VALUE_PAYOUT` | Tỷ lệ trả cổ tức tiền mặt | Dividend Payout Ratio | Bao nhiêu phần lãi được chia cho cổ đông bằng tiền. | 0,4 nghĩa là chia 40%, giữ lại 60%. Trên 1: chia nhiều hơn số lãi làm ra. |
| `fa.RT_VALUE_PB` | P/B – Giá trên giá trị sổ sách | Price to Book | Giá thị trường gấp bao nhiêu lần vốn ghi trên sổ sách. | Dưới 1: rẻ hơn sổ sách. Hay dùng cho ngân hàng. P/B cao chỉ hợp lý khi ROE cũng cao. |
| `fa.RT_VALUE_PE` | P/E – Giá trên lợi nhuận | Price to Earnings | Số tiền phải trả cho mỗi đồng lãi một năm, tính theo 4 quý gần nhất. | 10 nghĩa là trả 10 đồng cho 1 đồng lãi một năm. Thấp là rẻ, nhưng có thể vì thị trường lo lãi sẽ giảm. Âm: đang lỗ. |
| `fa.RT_VALUE_PE_5Y` | P/E theo lãi bình quân 5 năm | Price to 5-Year Average Earnings | Giống P/E nhưng chia cho lãi bình quân 5 năm, để bớt ảnh hưởng của một năm quá tốt hoặc quá xấu. | Hợp với ngành có chu kỳ lên xuống như thép, hóa chất, vận tải. |
| `fa.RT_VALUE_PS` | P/S – Giá trên doanh thu | Price to Sales | Số tiền phải trả cho mỗi đồng doanh thu một năm. | Hữu ích khi công ty đang lỗ nên không dùng được P/E. |
| `fa.RT_VALUE_SPS` | SPS – Doanh thu mỗi cổ phiếu | Sales per Share | Doanh thu một năm chia cho số cổ phiếu. | Tăng đều: công ty lớn lên mà cổ đông không bị pha loãng. |
| `fa.RT_VALUE_TERM_DEPOSITS` | Tiền gửi có kỳ hạn | Term Deposits | Phần tiền doanh nghiệp gửi ngân hàng có kỳ hạn, nằm trong đầu tư tài chính ngắn hạn. | Gần như tiền mặt nên được cộng vào khi tính tiền ròng. |

## 9. Điều chỉnh giá (`prices`, 4)

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `prices.adjust` | Điều chỉnh giá quá khứ | Price Adjustment | Chỉnh lại giá các phiên cũ khi có cổ tức, cổ phiếu thưởng hoặc quyền mua, để biểu đồ không bị gãy vào ngày giao dịch không hưởng quyền. | Nhờ vậy, mức tăng giảm giữa hai ngày bất kỳ đúng bằng lời lỗ thật của người nắm giữ. Giá cũ sau chỉnh không phải giá đã khớp ngày đó. |
| `prices.classify` | Đọc một sự kiện quyền | Corporate Action Reader | Đọc một thông báo quyền thành bốn phần: cổ tức tiền, cổ phiếu thưởng hoặc cổ tức cổ phiếu, quyền mua và giá mua. | Trả về trống khi sự kiện không làm thay đổi giá, ví dụ họp đại hội cổ đông. |
| `prices.factors` | Hệ số điều chỉnh giá | Adjustment Factors | Mỗi ngày giao dịch không hưởng quyền có một hệ số để nhân vào giá của các phiên trước đó. | 0,9 nghĩa là giá trước ngày đó được nhân với 0,9 để nối liền với giá mới. |
| `prices.from_vnstock` | Nạp giá từ vnstock | vnstock Loader | Cách nạp dữ liệu của bản tham chiếu vnstock_quant. | SSI không dùng vì đọc kho dữ liệu của mình. Ghi ở đây để đối chiếu đủ danh mục. |

## 10. Vi cấu trúc khớp lệnh (`micro`, 6)

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `micro.bars` | Gom lệnh khớp thành nến | Trade Bars (time / tick / volume) | Gom từng lệnh khớp thành nến theo thời gian, theo số lệnh hoặc theo khối lượng. | Mỗi nến kèm khối lượng mua và bán chủ động. Với nến theo khối lượng, nến ra càng nhanh thì giao dịch càng dồn dập. |
| `micro.classify` | Bên nào chủ động khớp lệnh | Trade Sign Classification | Gắn dấu cho từng lệnh khớp: người mua hay người bán là bên chủ động. | 1: mua chủ động. −1: bán chủ động. 0: chưa xác định được. |
| `micro.cvd` | CVD – Mua trừ bán chủ động cộng dồn | Cumulative Volume Delta | Khối lượng mua chủ động trừ khối lượng bán chủ động, cộng dồn từ đầu mỗi ngày. | Đi lên: bên mua chủ động hơn. Giá lên mà CVD đi xuống: đà tăng thiếu lực mua chủ động. |
| `micro.realized` | Biến động trong ngày | Realized Volatility and Jumps | Giá dao động mạnh cỡ nào trong từng ngày, đo từ các nến ngắn, và bao nhiêu phần trong đó là do cú nhảy giá đột ngột. | jump_share cao: dao động trong ngày chủ yếu do vài cú nhảy. rvol_annual là mức dao động đã quy về một năm. |
| `micro.tick_rule` | Quy tắc tick – Đoán bên chủ động từ giá | Tick Rule | Giá khớp cao hơn lệnh trước thì coi là mua chủ động, thấp hơn là bán chủ động, bằng thì giữ dấu cũ. | Dùng khi dữ liệu không ghi sẵn bên chủ động. 1: mua, −1: bán, 0: chưa biết. |
| `micro.vpin` | VPIN – Mức lệch của dòng lệnh | Volume-Synchronized Probability of Informed Trading | Trong 50 nến khối lượng gần nhất, mua và bán chủ động chênh nhau bao nhiêu phần tổng khối lượng, thang 0–1. | Gần 0: hai bên cân bằng. Càng cao: lệnh dồn về một phía, dễ có biến động mạnh. |

## 11. Danh mục và định giá (`portfolio`, 42)

Các hàm tối ưu danh mục chỉ mua (không bán khống) và tổng tỷ trọng bằng 1.

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `portfolio.annualize` | Quy lợi nhuận về một năm | Annualized Return | Đổi lợi nhuận của một giai đoạn bất kỳ thành mức lãi kép tương đương một năm (365 ngày). | Lời 5% sau 180 ngày tương đương khoảng 10,4% một năm. |
| `portfolio.black_litterman` | Black–Litterman – Ghép thị trường với nhận định riêng | Black–Litterman Model | Lấy mức lời mà thị trường đang ngầm kỳ vọng, chỉnh theo nhận định của nhà đầu tư, rồi ra tỷ trọng danh mục. | Nhận định càng khác thị trường, tỷ trọng càng lệch khỏi danh mục thị trường. Đỡ dồn hết vào vài mã hơn cách tối ưu thường. |
| `portfolio.capital_allocation` | Chia vốn giữa tiền an toàn và danh mục | Capital Allocation Line | Với mỗi tỷ lệ vốn bỏ vào danh mục rủi ro, lợi nhuận kỳ vọng và độ dao động là bao nhiêu. | Dưới 1: còn giữ bớt tiền an toàn. Trên 1: vay thêm để đầu tư, phần vượt phải trừ lãi vay. |
| `portfolio.concentration` | Mức tập trung của danh mục | Concentration (HHI) | Tiền dồn vào ít hay nhiều mã: chỉ số HHI, số mã tương đương, tỷ trọng mã lớn nhất và của 5 mã lớn nhất. | HHI gần 1: dồn hết vào một mã. Số mã tương đương bằng 5: phân tán như khi chia đều cho 5 mã. |
| `portfolio.contribution` | Phần đóng góp lợi nhuận của từng mã | Return Contribution | Mỗi mã góp bao nhiêu vào lợi nhuận danh mục trong từng kỳ, bằng tỷ trọng đầu kỳ nhân lợi suất. | Cộng các mã lại ra đúng lợi nhuận danh mục của kỳ đó. |
| `portfolio.correlation_matrix` | Bảng tương quan giữa các mã | Correlation Matrix | Từng cặp mã đi cùng nhịp tới mức nào, thang −1 đến +1. | Gần 1: hai mã lên xuống cùng nhau nên giữ cả hai không giảm được bao nhiêu rủi ro. Thấp hoặc âm: bù trừ cho nhau. |
| `portfolio.covariance` | Ma trận hiệp phương sai | Covariance Matrix | Bảng cho biết từng mã dao động bao nhiêu và các mã dao động cùng nhau ra sao, quy về một năm. | Là nguyên liệu của mọi phép tính rủi ro và tối ưu danh mục. Muốn đọc trực tiếp thì xem bảng tương quan. |
| `portfolio.crisis_covariance` | Hiệp phương sai khi khủng hoảng | Stressed Covariance | Giữ mức dao động của từng mã nhưng thay mức đi cùng nhịp bằng số của giai đoạn khủng hoảng, khi các mã thường rơi cùng nhau. | Dùng để xem danh mục còn phân tán thật hay không khi thị trường hoảng loạn. |
| `portfolio.ddm` | Định giá theo cổ tức | Dividend Discount Model | Giá trị cổ phiếu bằng tổng cổ tức tương lai quy về hiện tại: tăng theo từng giai đoạn rồi tăng đều mãi mãi. | Cao hơn giá thị trường: cổ phiếu có thể đang rẻ, nếu giả định cổ tức đúng. Rất nhạy với tốc độ tăng dài hạn. |
| `portfolio.diversification_ratio_cfa` | Tỷ số phân tán | Diversification Ratio (CFA) | Chia đều tiền cho các mã thì danh mục dao động bằng bao nhiêu phần mức dao động trung bình của từng mã. | Bằng 1: phân tán không giảm được rủi ro. 0,6: giảm được 40% dao động. |
| `portfolio.efficient_return` | Danh mục ít rủi ro nhất cho mức lời đã chọn | Efficient Return (Mean–Variance) | Tìm tỷ trọng có dao động thấp nhất mà lợi nhuận kỳ vọng đúng bằng mục tiêu. | Kết quả là tỷ trọng từng mã. Mục tiêu càng cao, danh mục càng phải dồn vào ít mã. |
| `portfolio.efficient_risk` | Danh mục lời nhất trong mức rủi ro đã chọn | Efficient Risk (Mean–Variance) | Tìm tỷ trọng có lợi nhuận kỳ vọng cao nhất mà độ dao động không vượt mức cho phép. | Kết quả là tỷ trọng từng mã. Rất nhạy với lợi nhuận kỳ vọng đưa vào. |
| `portfolio.ex_ante_tracking_error` | Mức lệch dự kiến so với danh mục chuẩn | Ex-Ante Tracking Error | Ước tính trước danh mục sẽ lệch khỏi danh mục chuẩn bao nhiêu trong một năm, dựa vào chênh lệch tỷ trọng. | Gần 0: gần như sao chép danh mục chuẩn. Càng lớn: càng đi khác. |
| `portfolio.fcff` | Định giá theo dòng tiền doanh nghiệp | FCFF Valuation (Discounted Cash Flow) | Quy dòng tiền tương lai của doanh nghiệp về hiện tại, trừ nợ, cộng tiền mặt rồi chia cho số cổ phiếu. | Cao hơn giá thị trường: cổ phiếu có thể đang rẻ, nếu dự báo dòng tiền đúng. Rất nhạy với tỷ suất chiết khấu và tốc độ tăng dài hạn. |
| `portfolio.frontier` | Đường biên hiệu quả | Efficient Frontier | Ở mỗi mức lợi nhuận kỳ vọng, độ dao động thấp nhất có thể đạt là bao nhiêu. | Danh mục nằm dưới đường này là chưa tốt nhất: cùng mức rủi ro vẫn có cách lời hơn. |
| `portfolio.fund_investor` | Kết quả của người mua chứng chỉ quỹ | Fund Investor Return | Lời lỗ thật của một người mua bán chứng chỉ quỹ, đã trừ phí mua, phí bán theo thời gian giữ và thuế. | mwr là mức lãi một năm tính trên đúng số tiền và ngày đã bỏ vào. |
| `portfolio.fund_report` | Báo cáo hiệu quả quỹ | Fund Performance Report | Lợi nhuận của quỹ trong 12 tháng gần nhất và từ khi bắt đầu, kèm mức bình quân mỗi năm. | Dùng để so các quỹ trên cùng một khung thời gian. |
| `portfolio.hpr` | Lợi nhuận kỳ nắm giữ | Holding Period Return | Mua đầu kỳ, giữ đến cuối kỳ, cộng cổ tức thì lời bao nhiêu %, tách riêng phần tăng giá và phần cổ tức. | 0,15 nghĩa là lời 15% cho cả kỳ, chưa quy về một năm. |
| `portfolio.implied_growth` | Mức tăng trưởng mà giá đang ngầm kỳ vọng | Implied Growth (Gordon) | Với giá hiện tại và mức lời đòi hỏi, cổ tức phải tăng đều bao nhiêu mỗi năm thì giá đó mới hợp lý. | Cao hơn khả năng tăng thật của công ty: giá đang đắt. |
| `portfolio.implied_return` | Mức lời mà giá đang ngầm hứa | Implied Return (Gordon) | Mua ở giá hiện tại, cổ tức tăng đều mỗi năm một mức cho trước, thì mỗi năm lời bao nhiêu. | Cao hơn mức lời mình đòi hỏi: giá hấp dẫn, nếu giả định tăng cổ tức đúng. |
| `portfolio.irr` | IRR – Suất sinh lời nội bộ | Internal Rate of Return | Mức lãi mỗi kỳ làm cho tiền thu về vừa đúng bằng tiền bỏ ra, sau khi tính cả thời gian. | Cao hơn chi phí vốn: đáng làm. Dùng khi các kỳ cách đều nhau; ngày bất kỳ thì dùng MWR. |
| `portfolio.justified_pe` | P/E hợp lý theo lý thuyết | Justified P/E | P/E đáng có của cổ phiếu, suy từ tỷ lệ chia cổ tức, mức lời đòi hỏi và tốc độ tăng trưởng. | P/E thị trường thấp hơn số này: cổ phiếu có thể đang rẻ so với giả định. |
| `portfolio.liquidity_days` | Số ngày để bán hết | Days to Liquidate | Bán hết từng mã mà chỉ chiếm 20% khối lượng bình quân mỗi ngày thì mất bao nhiêu ngày. | Dưới 1: xong trong ngày. Số lớn: khó thoát nhanh khi cần. |
| `portfolio.lot_round` | Làm tròn theo lô 100 | Lot Rounding | Đổi tỷ trọng mong muốn thành số cổ phiếu chẵn lô 100 mà không vượt số vốn. | Vốn càng nhỏ, tỷ trọng thật càng lệch so với mong muốn. |
| `portfolio.max_sharpe` | Danh mục Sharpe cao nhất | Maximum Sharpe (Tangency) Portfolio | Tìm tỷ trọng cho lợi nhuận kỳ vọng cao nhất trên mỗi phần rủi ro. | Rất nhạy với lợi nhuận kỳ vọng đưa vào: đoán lệch một chút, tỷ trọng có thể đổi nhiều. |
| `portfolio.mean_return` | Lợi nhuận bình quân | Mean Return (arithmetic / geometric / harmonic) | Trung bình lợi nhuận các kỳ theo một trong ba cách: cộng, nhân hoặc điều hòa. | Trung bình nhân cho đúng mức tăng thật của tài sản. Trung bình cộng luôn bằng hoặc cao hơn. |
| `portfolio.min_variance` | Danh mục ít dao động nhất | Minimum Variance Portfolio | Tìm tỷ trọng làm danh mục dao động ít nhất, không cần dự đoán lợi nhuận. | Nghiêng về các mã trầm và ít đi cùng nhịp với nhau. |
| `portfolio.mwr` | MWR – Lợi nhuận theo tiền nạp rút | Money-Weighted Return (XIRR) | Mức lãi một năm tính trên đúng số tiền và ngày nhà đầu tư nạp vào, rút ra. | Tính cả việc chọn lúc nạp rút tốt hay dở. Khác TWR, vốn chỉ đo tài quản lý danh mục. |
| `portfolio.nav_return` | Lợi nhuận từng kỳ của quỹ | NAV Return | Mỗi kỳ quỹ tăng bao nhiêu, tách phần tăng giá trị tài sản (NAV) và phần cổ tức. | Tổng bằng phần giá cộng phần cổ tức. |
| `portfolio.net_return_chain` | Lợi nhuận còn lại sau từng lớp trừ | Gross-to-Net Return Chain | Từ lợi nhuận gộp, lần lượt trừ phí, tính ảnh hưởng của vay nợ, trừ thuế rồi trừ lạm phát. | Dòng cuối (real) là phần sức mua thật sự tăng thêm. |
| `portfolio.parametric_var` | VaR chia theo từng mã | Component VaR (Parametric) | Mức lỗ hiếm khi vượt của cả danh mục, chia cho từng mã theo phần rủi ro mã đó gây ra. | Cột component cộng lại ra VaR của danh mục. Mã có phần rủi ro lớn hơn tỷ trọng vốn là mã đang dồn rủi ro. |
| `portfolio.pe_implied` | Mức lời đòi hỏi suy từ P/E | Required Return Implied by P/E | Với P/E dự phóng hiện tại, nhà đầu tư đang ngầm đòi hỏi mức lời bao nhiêu một năm. | Cao: giá đang thấp, hoặc thị trường coi cổ phiếu này là rủi ro. |
| `portfolio.portfolio_returns` | Lợi nhuận danh mục theo thời gian | Portfolio Returns (Buy-and-Hold / Rebalanced) | Cho một bộ tỷ trọng chạy qua lịch sử: để tự trôi theo giá, hoặc đưa về tỷ trọng gốc mỗi tháng, có trừ phí giao dịch. | Cột vòng quay cho biết mỗi lần cân lại phải mua bán bao nhiêu phần danh mục. |
| `portfolio.residual_income` | Định giá theo lợi nhuận vượt mức đòi hỏi | Residual Income Model | Giá trị cổ phiếu bằng giá trị sổ sách cộng phần lãi tương lai vượt mức cổ đông đòi hỏi. | Hợp với ngân hàng và công ty chưa chia cổ tức. ROE bằng đúng mức đòi hỏi thì cổ phiếu chỉ đáng giá sổ sách. |
| `portfolio.risk_contribution` | Phần rủi ro của từng mã | Risk Contribution | Mỗi mã gây ra bao nhiêu phần dao động của cả danh mục. | Cột percent cộng lại bằng 1. Mã chiếm 10% vốn mà gây 30% rủi ro là mã đang chi phối danh mục. |
| `portfolio.risk_decomposition` | Tách rủi ro chung và rủi ro riêng | Systematic vs Idiosyncratic Risk | Chia dao động của một cổ phiếu thành phần do thị trường và phần của riêng nó. | systematic_share bằng 0,6: 60% rủi ro đến từ thị trường, mua thêm mã khác cũng không mất đi. |
| `portfolio.risk_parity` | Danh mục chia đều rủi ro | Risk Parity | Tìm tỷ trọng để mỗi mã gây ra phần rủi ro bằng nhau, thay vì chia đều tiền. | Mã dao động mạnh được ít tiền hơn, mã trầm được nhiều tiền hơn. Không cần dự đoán lợi nhuận. |
| `portfolio.scenario_replay` | Chạy lại một giai đoạn lịch sử | Historical Scenario Replay | Giữ danh mục hiện tại đi qua một đoạn thị trường đã xảy ra, ví dụ một đợt sập, thì lời lỗ ra sao. | Điểm thấp nhất của chuỗi là mức lỗ nặng nhất trong kịch bản đó. |
| `portfolio.stress` | Thử cú sốc giá | Stress Test | Nếu mỗi mã tăng hoặc giảm đúng mức giả định thì từng mã làm danh mục lời lỗ bao nhiêu. | Cộng các mã lại ra tổng ảnh hưởng lên danh mục trong kịch bản đó. |
| `portfolio.sum_of_parts` | Định giá từng phần | Sum-of-the-Parts Valuation | Định giá riêng từng mảng hoặc công ty con theo tỷ lệ sở hữu rồi cộng lại, trừ nợ ròng, chi phí và chiết khấu của công ty mẹ. | Hợp với tập đoàn nhiều ngành. Cao hơn vốn hóa: thị trường đang định giá thấp hơn tổng các phần. |
| `portfolio.taa_contribution` | Đóng góp của việc lệch tỷ trọng | Tactical Allocation Contribution | Giữ nhiều hơn hoặc ít hơn danh mục chuẩn ở từng mã đã đem lại hay làm mất bao nhiêu. | Dương: lệch đúng hướng, tức giữ nhiều mã tăng hoặc giữ ít mã giảm. |
| `portfolio.twr` | TWR – Lợi nhuận theo thời gian | Time-Weighted Return | Quỹ hoặc danh mục tăng bao nhiêu từ đầu đến cuối, không bị ảnh hưởng bởi việc nạp rút tiền. | Dùng để so tài quản lý. Chỉ quy về một năm khi giai đoạn dài từ 365 ngày. |

## 12. Backtest (`backtest`, 20)

Backtest là cho chiến lược mua bán chạy lại trên dữ liệu quá khứ. Kết quả chỉ là giả thuyết, không phải cam kết.

| Mã | Tên | Tên quốc tế | Là gì | Cách đọc |
|---|---|---|---|---|
| `backtest.EXECUTION` | Bộ luật khớp lệnh khi chạy thử | Execution Profiles | Hai kiểu giả định khớp lệnh: sát thực tế Việt Nam (vn_realistic) hoặc không vướng gì (frictionless). | vn_realistic tính lô 100, bước giá, trần sàn, thuế bán và T+2. frictionless chỉ để so sánh. |
| `backtest.PROFILES` | Luật của từng sàn | Exchange Profiles | Biên độ và bước giá của HOSE, HNX và UPCoM. | HOSE ±7%, HNX ±10%, UPCoM ±15%. |
| `backtest.analyze_trades` | Mổ xẻ các lệnh đã giao dịch | Trade Analysis (MFE / MAE) | Thống kê từng lệnh của một lượt chạy thử: lời lỗ, lúc lời nhất, lúc lỗ nhất, theo tháng, theo thứ và chuỗi thắng thua. | Lúc lời nhất (MFE) cao hơn nhiều so với lúc bán: đang thoát lệnh quá muộn. |
| `backtest.catalog` | Danh mục hàm của bản tham chiếu | Reference Catalog | Danh sách hàm của vnstock_quant. | SSI không dùng vì đã có danh mục riêng, chính là trang này. |
| `backtest.check_rule_dsl_causality` | Kiểm tra luật không nhìn trước tương lai | Look-Ahead Check | Cắt bớt các phiên cuối rồi chạy lại: tín hiệu cũ phải giữ nguyên, nếu đổi là luật đã dùng dữ liệu chưa xảy ra. | Không đạt thì kết quả chạy thử không đáng tin. |
| `backtest.deflated_sharpe_ratio` | Sharpe đã trừ phần ăn may | Deflated Sharpe Ratio | Xác suất chiến lược thật sự có lời, sau khi trừ phần may mắn do đã thử nhiều bộ tham số. | Gần 1: khó là ăn may, 0,95 là mốc hay dùng. Thấp: kết quả đẹp có thể chỉ vì đã thử đủ nhiều lần. |
| `backtest.eval_rule_dsl` | Dịch bảng luật thành tín hiệu | Rule Evaluator | Đọc bảng điều kiện mua bán viết sẵn rồi chỉ ra phiên nào có tín hiệu mua, phiên nào có tín hiệu bán. | Là bước đầu của chạy thử: tín hiệu ra từ đây được đưa vào hàm chạy. |
| `backtest.limit_events` | Các phiên kịch trần, kịch sàn | Limit-Up / Limit-Down Events | Liệt kê các phiên đóng cửa ở trần hoặc sàn, và các phiên bị khóa cứng ở đó cả ngày. | Ngày khóa trần khó mua, ngày khóa sàn khó bán, nên khi chạy thử phải tính đến. |
| `backtest.list_brokers` | Bảng phí công ty chứng khoán | Broker Fee Table | Bảng phí giao dịch do bản tham chiếu soạn sẵn. | SSI không dùng, tự đặt mức phí khi chạy thử. |
| `backtest.list_indicators` | Danh sách chỉ báo của bản tham chiếu | Reference Indicator List | Danh sách chỉ báo của vnstock_quant dùng cho chạy thử. | SSI không dùng vì đã có danh mục riêng. |
| `backtest.monte_carlo` | Mô phỏng Monte Carlo | Monte Carlo Simulation | Xáo trộn lợi suất của một lượt chạy rất nhiều lần để xem kết quả có thể tốt xấu trong khoảng nào. | SSI chưa làm hàm này. |
| `backtest.portfolio_analytics` | Phân tích danh mục của bản tham chiếu | Reference Portfolio Analytics | Bảng phân tích danh mục có sẵn trong vnstock_quant. | SSI không dùng vì trùng với nhóm Danh mục và định giá. |
| `backtest.price_band` | Giá trần và giá sàn | Daily Price Limits | Từ giá tham chiếu tính ra giá sàn và giá trần, đã làm tròn theo bước giá của sàn. | HOSE ±7%, HNX ±10%, UPCoM ±15% so với giá tham chiếu. |
| `backtest.price_scale` | Đơn vị của bảng giá | Price Unit Scale | Nhận ra bảng giá đang tính bằng đồng hay nghìn đồng để đổi hết về đồng. | 1.000 nghĩa là giá đang ở nghìn đồng. 1: giá đã là đồng. |
| `backtest.run` | Chạy thử chiến lược một mã | Single-Asset Backtest | Cho chiến lược mua bán một mã trong quá khứ theo luật thật ở Việt Nam: lô 100, trần sàn, phí, thuế và T+2. | Xem lợi nhuận, mức sụt giảm lớn nhất và số lệnh. Ít lệnh quá thì kết quả chưa nói lên điều gì. |
| `backtest.run_fixture_demo` | Ví dụ chạy mẫu | Demo Run | Ví dụ dựng sẵn của bản tham chiếu. | SSI không dùng. |
| `backtest.run_portfolio` | Chạy thử chiến lược nhiều mã | Portfolio Backtest | Giống chạy thử một mã, nhưng nhiều mã dùng chung một tài khoản tiền. | Cho thấy cả việc thiếu tiền khi nhiều mã cùng có tín hiệu. |
| `backtest.sweep` | Thử nhiều bộ tham số | Parameter Sweep | Chạy thử hàng loạt bộ tham số rồi xếp hạng, kèm Sharpe đã trừ phần ăn may cho bộ tốt nhất. | Bộ đứng đầu chưa chắc tốt thật: xem Sharpe đã trừ phần ăn may trước khi tin. |
| `backtest.tick_size` | Bước giá | Tick Size | Mức nhảy giá nhỏ nhất được phép đặt lệnh ở một mức giá. | HOSE: 10 đồng khi giá dưới 10.000, 50 đồng khi dưới 50.000, 100 đồng từ 50.000. HNX và UPCoM: 100 đồng. |
| `backtest.walk_forward` | Kiểm tra cuốn chiếu | Walk-Forward Test | Chọn bộ tham số tốt nhất trên 252 phiên, chấm trên 63 phiên kế tiếp chưa dùng để chọn, rồi lặp lại đến hết dữ liệu. | Kết quả trên phiên chưa dùng vẫn tốt: chiến lược bền. Kém hẳn: đã khớp quá mức với quá khứ. |

## 13. Tham số

Khóa là `tên`, `nhóm:tên` hoặc `mã:tên`; khóa cụ thể hơn được dùng trước.

| Tham số | Nghĩa |
|---|---|
| `length` | số phiên dùng để tính |
| `ta.mom:length`, `ta.roc:length`, `ta.rocr:length`, `ta.increasing:length`, `ta.decreasing:length`, `ta.nvi:length` | so với mấy phiên trước |
| `ta.stochrsi:length` | số phiên tìm RSI cao nhất và thấp nhất |
| `window` | số phiên nhìn lại |
| `micro.vpin:window` | số nến khối lượng gần nhất |
| `fast` | số phiên của đường nhanh |
| `medium` | số phiên của kỳ giữa |
| `slow` | số phiên của đường chậm |
| `ta.uo:fast` | số phiên của kỳ ngắn |
| `ta.uo:slow` | số phiên của kỳ dài |
| `ta.kama:fast` | số phiên khi giá đi thẳng, đường bám sát nhất |
| `ta.kama:slow` | số phiên khi giá nhiễu, đường đi chậm nhất |
| `ta.massi:fast` | số phiên làm mượt biên độ |
| `ta.massi:slow` | số phiên cộng dồn |
| `ta.tsi:slow` | số phiên làm mượt lần đầu |
| `ta.tsi:fast` | số phiên làm mượt lần hai |
| `signal` | số phiên của đường tín hiệu |
| `ta.ac:signal` | số phiên của đường trung bình AO |
| `ta.fisher:signal` | đường tín hiệu trễ lại mấy phiên |
| `smooth` | số phiên làm mượt kết quả |
| `ta.stoch:k` | số phiên tìm giá cao nhất và thấp nhất |
| `smooth_k`, `ta.stochrsi:k` | số phiên làm mượt đường %K |
| `ta.stoch:d`, `ta.stochrsi:d` | số phiên làm mượt đường %D |
| `std` | biên cách đường giữa mấy lần độ lệch chuẩn |
| `bb_length` | số phiên của dải Bollinger |
| `bb_std` | biên Bollinger cách đường giữa mấy lần độ lệch chuẩn |
| `kc_length` | số phiên của kênh Keltner |
| `kc_scalar` | biên Keltner cách đường giữa mấy lần biên độ trung bình |
| `kc_scalar_wide` | độ rộng kênh Keltner rộng (nén nhẹ) |
| `kc_scalar_normal` | độ rộng kênh Keltner vừa (nén vừa) |
| `kc_scalar_narrow` | độ rộng kênh Keltner hẹp (nén chặt) |
| `scalar` | biên cách đường giữa mấy lần biên độ trung bình |
| `multiplier` | mức dừng cách giá mấy lần ATR |
| `atr_length` | số phiên tính ATR |
| `ma_length` | số phiên của đường trung bình |
| `deviation` | biên cách đường giữa bao nhiêu % |
| `lookback` | nhìn lại bao nhiêu phiên trước |
| `af0` | hệ số tăng tốc lúc bắt đầu |
| `af` | hệ số cộng thêm mỗi lần có đỉnh hoặc đáy mới |
| `max_af` | hệ số tăng tốc tối đa |
| `ta.vwap:anchor` | tính lại từ đầu mỗi ngày (D), tuần (W), tháng (M), quý (Q) hoặc năm (Y) |
| `ta.pivots:anchor` | chỉ là chữ ghi trong tên cột; luôn tính từ phiên liền trước |
| `micro:anchor` | tính lại từ đầu mỗi ngày (D), hiện chỉ có cách này |
| `ta.adx:method` | cách làm mượt: talib hoặc rma, hai cách lệch nhau nhẹ |
| `ta.pivots:method` | công thức điểm xoay, hiện chỉ có cách truyền thống |
| `micro:method` | auto: dùng dấu có sẵn trong dữ liệu, thiếu thì đoán từ giá; tick_rule: luôn đoán từ giá |
| `portfolio.covariance:method` | cách ước lượng: sample (thống kê mẫu), ewma (phiên gần nặng ký hơn), ledoit_wolf (kéo bớt số cực đoan) |
| `seed` | cách lấy giá trị đầu tiên: sma (trung bình các phiên đầu) hoặc first (giá phiên đầu) |
| `flat_value` | giá trị trả về khi giá đứng yên suốt kỳ |
| `first_tr` | có tính cả biên độ của phiên đầu tiên hay không |
| `min_periods` | số phiên tối thiểu để ra kết quả (trống là phải đủ kỳ) |
| `confirm` | chỉ ghi nhận khi đã đủ phiên xác nhận |
| `left` | số phiên bên trái phải thấp hơn đỉnh (hoặc cao hơn đáy) |
| `right` | số phiên bên phải phải thấp hơn đỉnh (hoặc cao hơn đáy) |
| `jaw` | số phiên của đường hàm |
| `teeth` | số phiên của đường răng |
| `lips` | số phiên của đường môi |
| `jaw_shift` | đường hàm vẽ trễ mấy phiên |
| `teeth_shift` | đường răng vẽ trễ mấy phiên |
| `lips_shift` | đường môi vẽ trễ mấy phiên |
| `tenkan` | số phiên của đường chuyển đổi (Tenkan) |
| `kijun` | số phiên của đường chuẩn (Kijun) |
| `senkou` | số phiên của biên mây chậm (Senkou B) |
| `rsi_length` | số phiên tính RSI |
| `streak_length` | số phiên tính RSI của chuỗi tăng giảm liên tiếp |
| `rank_length` | so mức tăng hôm nay với bao nhiêu phiên trước |
| `roc1` | kỳ hạn 1 (ngắn nhất): so với mấy phiên trước |
| `roc2` | kỳ hạn 2: so với mấy phiên trước |
| `roc3` | kỳ hạn 3: so với mấy phiên trước |
| `roc4` | kỳ hạn 4 (dài nhất): so với mấy phiên trước |
| `sma1` | số phiên làm mượt kỳ hạn 1 |
| `sma2` | số phiên làm mượt kỳ hạn 2 |
| `sma3` | số phiên làm mượt kỳ hạn 3 |
| `sma4` | số phiên làm mượt kỳ hạn 4 |
| `norm_length` | số phiên dùng để đưa kết quả về quanh mốc 100 |
| `sigma` | độ nhọn của hình chuông trọng số |
| `offset` | đỉnh hình chuông nằm ở đâu (1 là phiên mới nhất) |
| `vfactor` | độ nhạy: 0 là mượt nhất, 1 là bám giá nhất |
| `divisor` | số chia khối lượng để kết quả dễ đọc |
| `initial` | giá trị bắt đầu của chỉ số |
| `c` | hằng số chia, chọn để phần lớn kết quả nằm trong ±100 |
| `width` | chia khoảng giá thành bao nhiêu ô |
| `lower_length` | số phiên tìm giá thấp nhất |
| `upper_length` | số phiên tìm giá cao nhất |
| `limit` | biên độ giá một ngày của sàn (0,07 là 7% của HOSE) |
| `level` | mức tin cậy (0,95 là xét nhóm 5% phiên xấu nhất) |
| `periods`, `periods_per_year` | số phiên trong một năm |
| `rf` | lãi suất an toàn một năm |
| `threshold` | mốc phân biệt phiên lời và phiên lỗ |
| `lags` | tính thêm mấy phiên trước và sau của thị trường |
| `risk.summary:m` | lợi suất của chỉ số so sánh (trống thì bỏ các thước đo so với thị trường) |
| `frequency` | theo quý (quarter) hoặc theo năm (year) |
| `fa:profile` | cách tính: vn (quen dùng ở Việt Nam) hoặc cfa (chuẩn CFA) |
| `backtest:profile` | sàn: vn_hose, vn_hnx hoặc vn_upcom |
| `mode` | full: chỉnh cho mọi sự kiện; split: bỏ qua cổ tức tiền |
| `basis` | ưu tiên hệ số tính từ điều khoản quyền (event) hay từ giá tham chiếu của sở (exchange) |
| `by` | gom theo thời gian (time), số lệnh (tick) hoặc khối lượng (volume) |
| `size` | cỡ mỗi nến: 5min là 5 phút; gom theo lệnh thì là số lệnh, theo khối lượng thì là số cổ phiếu |
| `budget` | phần rủi ro giao cho từng mã (trống là chia đều) |
| `tol` | sai số chấp nhận được để dừng tính |
| `max_iter` | số vòng tính tối đa |
| `delta` | mức ngại rủi ro của thị trường |
| `tau` | độ tin vào mức lời thị trường đang ngầm kỳ vọng (càng nhỏ càng tin) |
| `lam` | hệ số quên của cách ewma (0,94: phiên càng xa càng nhẹ ký) |
| `points` | số điểm trên đường biên |
| `portfolio.capital_allocation:borrow_rate` | lãi suất đi vay (trống là bằng lãi suất an toàn) |
| `borrow_rate` | lãi suất đi vay |
| `cost` | phí trên mỗi phần mua bán khi cân lại danh mục |
| `portfolio.portfolio_returns:rebalance` | M: đưa về tỷ trọng gốc đầu mỗi tháng; trống: để tự trôi theo giá |
| `backtest.run_portfolio:rebalance` | cân lại danh mục định kỳ (SSI chưa làm) |
| `rotational` | luật xoay vòng sang mã mạnh nhất (SSI chưa làm) |
| `debt` | nợ vay của doanh nghiệp |
| `cash` | tiền mặt của doanh nghiệp |
| `shares` | số cổ phiếu |
| `net_debt` | nợ ròng của công ty mẹ |
| `holding_cost` | chi phí của công ty mẹ |
| `discount` | chiết khấu công ty mẹ (0,2 là trừ 20%) |
| `expense` | tỷ lệ phí |
| `debt_ratio` | phần vốn đi vay |
| `tax` | thuế suất |
| `inflation` | lạm phát |
| `portfolio.hpr:income` | cổ tức nhận trong kỳ |
| `portfolio.nav_return:income` | cổ tức của từng kỳ |
| `stages` | các giai đoạn trước khi cổ tức tăng đều: (tốc độ tăng, số năm) |
| `persistence` | sau năm cuối, mỗi năm còn giữ được bao nhiêu phần lãi vượt mức (0 đến 1) |
| `portfolio.justified_pe:kind` | forward: theo lợi nhuận năm tới; trailing: theo lợi nhuận năm qua |
| `portfolio.mean_return:kind` | arithmetic: trung bình cộng; geometric: trung bình nhân; harmonic: trung bình điều hòa |
| `per_year` | một năm có bao nhiêu kỳ |
| `participation` | được chiếm bao nhiêu phần khối lượng mỗi ngày |
| `lot` | số cổ phiếu một lô |
| `price_unit` | đơn vị giá: thousand (nghìn đồng), native (đồng), auto (tự nhận) |
| `subscription_fee` | phí mua |
| `redemption_fee` | các bậc phí bán: (giữ từ bao nhiêu ngày, tỷ lệ phí) |
| `sale_tax` | thuế khi bán (trống là 0,1%) |
| `tax_exempt_years` | giữ từ bao nhiêu năm thì được miễn thuế (trống là 2 năm) |
| `valuation_date` | ngày tính giá trị cuối (trống là ngày NAV mới nhất) |
| `init_cash` | vốn ban đầu (đồng) |
| `fee` | phí giao dịch mỗi lần mua hoặc bán |
| `execution` | bộ luật khớp lệnh: vn_realistic hoặc frictionless |
| `symbol` | tên mã ghi vào kết quả |
| `max_open_positions` | giữ tối đa mấy mã cùng lúc (trống là không giới hạn) |
| `allow_short` | có dịch cả tín hiệu bán khống hay không |
| `features` | bảng số liệu thêm mà luật cần dùng |
| `cuts` | các chỗ cắt dữ liệu để thử (trống là 50, 62, 75, 87 và 95% số phiên) |
| `metric` | thước đo dùng để xếp hạng |
| `min_trades` | ít lệnh hơn số này thì xếp cuối bảng |
| `num_trials` | đã thử bao nhiêu bộ tham số |
| `trial_sharpe_std` | Sharpe giữa các lần thử chênh nhau bao nhiêu |
| `train_bars` | số phiên dùng để chọn |
| `test_bars` | số phiên kế tiếp dùng để chấm |

## 14. Đầu vào

Khóa như mục 13.

| Đầu vào | Nghĩa |
|---|---|
| `open` | giá mở cửa |
| `high` | giá cao nhất phiên |
| `low` | giá thấp nhất phiên |
| `close` | giá đóng cửa |
| `volume` | khối lượng |
| `value` | giá trị giao dịch (đồng) |
| `benchmark` | VN-Index cùng ngày |
| `dates` | ngày giao dịch |
| `book` | báo cáo tài chính, giá và số cổ phiếu |
| `ticks` | từng lệnh khớp trong ngày |
| `closes` | chuỗi giá đóng cửa |
| `bars` | bảng nến ngày |
| `prices` | giá từng mã |
| `micro.tick_rule:prices` | giá của từng lệnh khớp |
| `volume_bars` | nến gom theo khối lượng, lấy từ `micro.bars` |
| `sessions` | bảng giá từng phiên |
| `events` | danh sách sự kiện quyền |
| `event` | một sự kiện quyền |
| `risk:r` | lợi suất từng phiên |
| `risk:m` | lợi suất từng phiên của chỉ số so sánh |
| `portfolio.annualize:r` | lợi nhuận của cả giai đoạn |
| `portfolio.mean_return:r` | lợi nhuận từng kỳ |
| `portfolio:r` | mức lời đòi hỏi một năm |
| `days` | số ngày của giai đoạn |
| `returns` | lợi suất từng kỳ của từng mã |
| `backtest:returns` | lợi suất từng phiên của chiến lược |
| `portfolio.taa_contribution:returns` | lợi suất của từng mã trong kỳ |
| `weights` | tỷ trọng từng mã |
| `weights_bop` | tỷ trọng từng mã ở đầu mỗi kỳ |
| `market_weights` | tỷ trọng từng mã trong thị trường |
| `portfolio:benchmark` | tỷ trọng từng mã trong danh mục chuẩn |
| `cov` | ma trận hiệp phương sai, lấy từ `portfolio.covariance` |
| `corr` | bảng tương quan của giai đoạn khủng hoảng |
| `mu` | lợi nhuận kỳ vọng từng mã |
| `p` | mỗi dòng là một nhận định, viết theo từng mã |
| `q` | mức lời mà mỗi nhận định đưa ra |
| `portfolio.capital_allocation:rf` | lãi suất an toàn |
| `expected` | lợi nhuận kỳ vọng của danh mục rủi ro |
| `volatility` | độ dao động của danh mục rủi ro |
| `exposures` | các tỷ lệ vốn muốn xem (1 là 100%) |
| `target_return` | mức lời muốn đạt |
| `target_volatility` | mức dao động tối đa chấp nhận |
| `shocks` | mức tăng giảm giả định của từng mã |
| `capital` | số vốn (đồng) |
| `adv_shares` | khối lượng giao dịch bình quân mỗi ngày của từng mã |
| `terminal_g` | tốc độ tăng đều mãi mãi về sau |
| `d0` | cổ tức vừa trả |
| `g` | tốc độ tăng đều mỗi năm |
| `cash_flows` | dòng tiền dự phóng từng năm |
| `price` | giá cổ phiếu |
| `backtest:price` | giá, tính bằng đồng |
| `payout` | tỷ lệ chia cổ tức |
| `pe` | P/E theo lợi nhuận năm tới |
| `bv0` | giá trị sổ sách mỗi cổ phiếu hiện tại |
| `roe` | ROE dự phóng từng năm |
| `parts` | từng phần: (giá trị, tỷ lệ sở hữu) |
| `nav` | giá trị một chứng chỉ quỹ theo ngày |
| `portfolio.fund_investor:trades` | các lần mua và bán chứng chỉ quỹ |
| `flows` | dòng tiền từng kỳ: bỏ ra là âm, thu về là dương |
| `portfolio.mwr:flows` | dòng tiền kèm ngày: bỏ ra là âm, thu về là dương |
| `begin` | giá trị đầu kỳ |
| `end` | giá trị cuối kỳ |
| `gross` | lợi nhuận gộp |
| `asset` | lợi suất từng phiên của cổ phiếu |
| `market` | lợi suất từng phiên của thị trường |
| `entries` | phiên nào có tín hiệu mua |
| `exits` | phiên nào có tín hiệu bán |
| `dsl` | bảng điều kiện mua bán |
| `tasks` | danh sách các bộ tham số muốn thử |
| `assets` | danh sách mã, mỗi mã có nến và tín hiệu riêng |
| `result` | kết quả của `backtest.run` |
| `reference` | giá tham chiếu (đồng) |

## 15. Cột kết quả

Khóa là `mã:tên cột` không kèm phần tham số ở đuôi (`BBL` khớp `BBL_14_2.0`); `*` thay cho một đoạn bất kỳ. Chỉ các hàm trả
nhiều cột mới cần dòng ở đây.

| Cột | Nghĩa |
|---|---|
| `ta.adr:ADR` | biên độ trung bình, tính bằng tiền |
| `ta.adr:ADRP` | biên độ trung bình, tính theo % |
| `ta.adx:ADX` | sức mạnh xu hướng, 0–100 |
| `ta.adx:ADXR` | trung bình của ADX hôm nay và ADX của khoảng một kỳ trước |
| `ta.adx:DMP` | +DI: lực tăng |
| `ta.adx:DMN` | −DI: lực giảm |
| `ta.alligator:ALLIGATOR_JAW` | đường hàm, chậm nhất |
| `ta.alligator:ALLIGATOR_TEETH` | đường răng, ở giữa |
| `ta.alligator:ALLIGATOR_LIPS` | đường môi, nhanh nhất |
| `ta.aroon:AROOND` | Aroon Down: gần 100 là vừa lập đáy |
| `ta.aroon:AROONU` | Aroon Up: gần 100 là vừa lập đỉnh |
| `ta.aroon:AROONOSC` | Aroon Up trừ Aroon Down |
| `ta.bbands:BBL` | biên dưới |
| `ta.bbands:BBM` | đường giữa |
| `ta.bbands:BBU` | biên trên |
| `ta.bbands:BBB` | độ rộng dải so với đường giữa |
| `ta.bbands:BBP` | vị trí của giá trong dải: 0 là biên dưới, 1 là biên trên |
| `ta.chandelier_exit:CHANDELIERl` | mức dừng cho người đang giữ mua |
| `ta.chandelier_exit:CHANDELIERs` | mức dừng cho người bán khống |
| `ta.dm:DMP` | lực tăng |
| `ta.dm:DMN` | lực giảm |
| `ta.donchian:DCL` | biên dưới: giá thấp nhất |
| `ta.donchian:DCM` | đường giữa |
| `ta.donchian:DCU` | biên trên: giá cao nhất |
| `ta.envelopes:ENVU` | đường bao trên |
| `ta.envelopes:ENVM` | đường giữa |
| `ta.envelopes:ENVL` | đường bao dưới |
| `ta.fisher:FISHERT` | đường Fisher |
| `ta.fisher:FISHERTs` | đường tín hiệu |
| `ta.fractals:FRACTAL_HIGH` | 1 nếu vừa xác nhận một đỉnh |
| `ta.fractals:FRACTAL_LOW` | 1 nếu vừa xác nhận một đáy |
| `ta.fractals:FRACTAL_HIGH_LEVEL` | giá của đỉnh đó |
| `ta.fractals:FRACTAL_LOW_LEVEL` | giá của đáy đó |
| `ta.gator:GATOR_UPPER` | khoảng cách giữa đường hàm và đường răng |
| `ta.gator:GATOR_LOWER` | khoảng cách giữa đường răng và đường môi, ghi số âm |
| `ta.ichimoku:ITS` | đường chuyển đổi (Tenkan) |
| `ta.ichimoku:IKS` | đường chuẩn (Kijun) |
| `ta.ichimoku:ISA` | biên mây nhanh (Senkou A) |
| `ta.ichimoku:ISB` | biên mây chậm (Senkou B) |
| `ta.ichimoku:ICS` | đường trễ (Chikou): giá đóng cửa vẽ lùi về quá khứ |
| `ta.ichimoku:ISA_*_FWD` | biên mây nhanh của các phiên sắp tới |
| `ta.ichimoku:ISB_*_FWD` | biên mây chậm của các phiên sắp tới |
| `ta.ichimoku:FWD_DATES` | ngày của phần mây sắp tới |
| `ta.kc:KCLe` | biên dưới |
| `ta.kc:KCBe` | đường giữa |
| `ta.kc:KCUe` | biên trên |
| `ta.kst:KST` | đường KST |
| `ta.kst:KSTs` | đường tín hiệu |
| `ta.macd:MACD` | đường MACD |
| `ta.macd:MACDh` | cột chênh lệch giữa MACD và đường tín hiệu |
| `ta.macd:MACDs` | đường tín hiệu |
| `ta.pivots:PIVOTS_*_P` | điểm xoay chính |
| `ta.pivots:PIVOTS_*_S1` | mức đỡ 1, gần nhất |
| `ta.pivots:PIVOTS_*_S2` | mức đỡ 2 |
| `ta.pivots:PIVOTS_*_S3` | mức đỡ 3 |
| `ta.pivots:PIVOTS_*_S4` | mức đỡ 4, xa nhất |
| `ta.pivots:PIVOTS_*_R1` | mức cản 1, gần nhất |
| `ta.pivots:PIVOTS_*_R2` | mức cản 2 |
| `ta.pivots:PIVOTS_*_R3` | mức cản 3 |
| `ta.pivots:PIVOTS_*_R4` | mức cản 4, xa nhất |
| `ta.pmax:PMAX` | đường PMax đang dùng |
| `ta.pmax:PMAXd` | chiều xu hướng: 1 là tăng, −1 là giảm |
| `ta.pmax:PMAXl` | mức dừng khi xu hướng tăng |
| `ta.pmax:PMAXs` | mức dừng khi xu hướng giảm |
| `ta.ppo:PPO` | đường PPO |
| `ta.ppo:PPOh` | cột chênh lệch giữa PPO và đường tín hiệu |
| `ta.ppo:PPOs` | đường tín hiệu |
| `ta.psar:PSARl` | chấm nằm dưới giá, khi xu hướng tăng |
| `ta.psar:PSARs` | chấm nằm trên giá, khi xu hướng giảm |
| `ta.psar:PSARaf` | hệ số tăng tốc đang dùng |
| `ta.psar:PSARr` | 1 ở phiên đổi chiều |
| `ta.pvo:PVO` | đường PVO |
| `ta.pvo:PVOh` | cột chênh lệch giữa PVO và đường tín hiệu |
| `ta.pvo:PVOs` | đường tín hiệu |
| `ta.rrg:RRG_RATIO` | sức mạnh so với VN-Index: trên 100 là mạnh hơn |
| `ta.rrg:RRG_MOM` | đà của sức mạnh đó: trên 100 là đang mạnh lên |
| `ta.rrg:RRG_QUAD` | góc: 1 dẫn dắt, 2 suy yếu, 3 tụt hậu, 4 cải thiện, 0 chưa rõ |
| `ta.rs_line:RS_LINE` | giá cổ phiếu chia cho VN-Index |
| `ta.rs_line:RS_MANSFIELD` | đường đó cao hay thấp hơn trung bình của chính nó bao nhiêu % |
| `ta.rvi:RVI` | đường RVI |
| `ta.rvi:RVIs` | đường tín hiệu |
| `ta.squeeze:SQZ` | cột đà giá |
| `ta.squeeze:SQZ_ON` | 1 khi đang nén |
| `ta.squeeze:SQZ_OFF` | 1 khi không nén |
| `ta.squeeze:SQZ_NO` | 1 khi nằm giữa hai trạng thái trên |
| `ta.squeeze_pro:SQZPRO` | cột đà giá |
| `ta.squeeze_pro:SQZPRO_ON_WIDE` | 1 khi nén nhẹ |
| `ta.squeeze_pro:SQZPRO_ON_NORMAL` | 1 khi nén vừa |
| `ta.squeeze_pro:SQZPRO_ON_NARROW` | 1 khi nén chặt |
| `ta.squeeze_pro:SQZPRO_OFF` | 1 khi không nén |
| `ta.squeeze_pro:SQZPRO_NO` | 1 khi nằm giữa hai trạng thái trên |
| `ta.stoch:STOCHk` | đường %K |
| `ta.stoch:STOCHd` | đường %D, chậm hơn %K |
| `ta.stoch:STOCHh` | %K trừ %D |
| `ta.stochrsi:STOCHRSIk` | đường %K |
| `ta.stochrsi:STOCHRSId` | đường %D, chậm hơn %K |
| `ta.supertrend:SUPERT` | đường Supertrend đang dùng |
| `ta.supertrend:SUPERTd` | chiều xu hướng: 1 là tăng, −1 là giảm |
| `ta.supertrend:SUPERTl` | đường đỡ khi xu hướng tăng |
| `ta.supertrend:SUPERTs` | đường cản khi xu hướng giảm |
| `ta.tsi:TSI` | đường TSI |
| `ta.tsi:TSIs` | đường tín hiệu |
| `ta.vortex:VIP` | VI+: lực tăng |
| `ta.vortex:VIM` | VI−: lực giảm |
| `ta.vp:index` | số thứ tự ô giá, từ thấp lên cao |
| `ta.vp:low_close` | giá thấp nhất của ô |
| `ta.vp:mean_close` | giá đóng cửa bình quân trong ô |
| `ta.vp:high_close` | giá cao nhất của ô |
| `ta.vp:pos_volume` | khối lượng các phiên tăng |
| `ta.vp:neg_volume` | khối lượng các phiên giảm |
| `ta.vp:neut_volume` | khối lượng các phiên đứng giá |
| `ta.vp:total_volume` | tổng khối lượng của ô |
| `candles.heikin_ashi:HA_open` | giá mở cửa của nến Heikin Ashi |
| `candles.heikin_ashi:HA_high` | giá cao nhất của nến Heikin Ashi |
| `candles.heikin_ashi:HA_low` | giá thấp nhất của nến Heikin Ashi |
| `candles.heikin_ashi:HA_close` | giá đóng cửa của nến Heikin Ashi |

## 16. Ký hiệu trong công thức

Cột "Dùng cho" là khóa nhóm, hoặc danh sách mã hàm cách nhau bằng dấu phẩy; dòng ghi mã hàm được dùng trước dòng ghi nhóm.
Ký hiệu một chữ cái chỉ được nhận khi nằm trong dấu `` ` `` của công thức.

| Ký hiệu | Dùng cho | Nghĩa |
|---|---|---|
| `C` | `ta`, `candles`, `features`, `risk` | giá đóng cửa |
| `O` | `ta`, `candles`, `features` | giá mở cửa |
| `H` | `ta`, `candles`, `features` | giá cao nhất phiên |
| `L` | `ta`, `candles`, `features` | giá thấp nhất phiên |
| `V` | `ta` | khối lượng |
| `B` | `ta.rrg`, `ta.rs_line`, `ta.rsmk`, `features` | VN-Index |
| `t` | `ta`, `candles`, `features`, `risk` | phiên đang tính; `t−1` là phiên liền trước |
| `n` | `ta` | số phiên dùng để tính |
| `n` | `features`, `risk` | số phiên có lợi suất |
| `w` | `features` | số phiên nhìn lại |
| `hl2` | `ta` | giá giữa phiên: `(H + L)/2` |
| `TP` | `ta` | giá điển hình: `(H + L + C)/3` |
| `TR` | `ta` | biên độ thực: biên độ phiên, tính cả khoảng nhảy từ giá đóng cửa hôm trước |
| `TR_0` | `ta` | biên độ của phiên đầu tiên |
| `ATR` | `ta` | biên độ thực bình quân |
| `SMA` | `ta` | trung bình cộng |
| `EMA` | `ta` | trung bình mũ: mỗi phiên lấy `2/(n+1)` số mới, giữ phần còn lại của số cũ |
| `RMA` | `ta` | trung bình kiểu Wilder: mỗi phiên lấy `1/n` số mới, giữ phần còn lại của số cũ |
| `WMA` | `ta` | trung bình có trọng số tăng dần, phiên mới nhất nặng nhất |
| `ROC` | `ta.kst` | % thay đổi giá so với một số phiên trước |
| `RSI` | `ta.connors_rsi`, `ta.stochrsi` | chỉ số sức mạnh tương đối, xem `ta.rsi` |
| `MFM` | `ta.ad`, `ta.cmf` | vị trí giá đóng cửa trong phiên: −1 là sát đáy, +1 là sát đỉnh |
| `AD` | `ta.adosc` | đường tích lũy/phân phối, xem `ta.ad` |
| `AO` | `ta.ac` | dao động AO, xem `ta.ao` |
| `ΔC` | `ta` | thay đổi giá đóng cửa so với phiên liền trước |
| `U` | `ta.rsi`, `ta.cmo`, `ta.vidya` | mức tăng của phiên (0 nếu phiên giảm) |
| `D` | `ta.rsi`, `ta.cmo`, `ta.vidya` | mức giảm của phiên (0 nếu phiên tăng) |
| `D` | `ta.frama` | độ gồ ghề của đường giá: 1 là thẳng, 2 là rất nhiễu |
| `Σ_n` | `ta` | cộng `n` phiên gần nhất |
| `Σ_slow` | `ta.massi` | cộng `slow` phiên gần nhất |
| `Σ_k` | `ta.uo` | cộng `k` phiên gần nhất, `k` lần lượt là kỳ ngắn, giữa, dài |
| `Σ` | `ta.ad`, `ta.alma`, `ta.cg`, `ta.vwap`, `risk`, `features`, `micro` | tổng |
| `max_n` | `ta` | số lớn nhất trong `n` phiên gần nhất |
| `min_n` | `ta` | số nhỏ nhất trong `n` phiên gần nhất |
| `max_9`, `max_26`, `max_52` | `ta.ichimoku` | số lớn nhất trong 9, 26, 52 phiên gần nhất |
| `min_9`, `min_26`, `min_52` | `ta.ichimoku` | số nhỏ nhất trong 9, 26, 52 phiên gần nhất |
| `σ_pop` | `ta` | độ lệch chuẩn: giá thường lệch bao nhiêu so với trung bình |
| `σ²_pop` | `ta.variance` | bình phương của độ lệch chuẩn |
| `k` | `ta.bbands` | số lần độ lệch chuẩn (tham số `std`) |
| `m` | `ta.chandelier_exit`, `ta.pmax`, `ta.supertrend` | số lần ATR (tham số `multiplier`) |
| `kc` | `ta.squeeze` | số lần biên độ trung bình (tham số `kc_scalar`) |
| `MD` | `ta.cci` | độ lệch bình quân so với trung bình |
| `c` | `ta.cci` | hằng số chia, mặc định 0,015 |
| `E` | `ta.dema`, `ta.tema` | trung bình mũ của giá; `E(E)` là lấy trung bình mũ thêm một lần nữa |
| `ER` | `ta.kama` | giá đi thẳng tới đâu: 1 là một chiều, 0 là chỉ dao động tại chỗ |
| `α` | `ta.frama`, `ta.vidya` | phần của phiên mới nhất trong kết quả |
| `v` | `ta.t3` | độ nhạy (tham số `vfactor`) |
| `z` | `ta.rrg` | số lần độ lệch chuẩn so với trung bình |
| `r` | `ta.connors_rsi`, `ta.pvt` | lợi suất một phiên |
| `DM` | `ta.adx`, `ta.dm` | phần giá đi xa hơn phiên trước: +DM về phía trên, −DM về phía dưới |
| `EP` | `ta.psar` | đỉnh hoặc đáy xa nhất của xu hướng đang chạy |
| `BP` | `ta.uo` | lực mua: giá đóng cửa cao hơn đáy bao nhiêu |
| `sign` | `ta.obv` | dấu: +1 khi giá tăng, −1 khi giá giảm, 0 khi đứng |
| `AF` | `ta.psar` | hệ số tăng tốc: đường SAR đuổi theo giá nhanh cỡ nào |
| `a` | `ta.linreg` | điểm xuất phát của đường thẳng |
| `b` | `ta.linreg`, `ta.linreg_slope` | độ dốc: mỗi phiên đường thẳng lên hoặc xuống bao nhiêu |
| `x` | `ta.linreg`, `ta.linreg_r2`, `ta.linreg_slope` | số thứ tự của phiên trong kỳ, đếm từ 0 |
| `max_k` | `ta.stoch` | số lớn nhất trong `k` phiên gần nhất |
| `min_k` | `ta.stoch` | số nhỏ nhất trong `k` phiên gần nhất |
| `max_length` | `ta.stochrsi` | số lớn nhất trong `length` phiên gần nhất |
| `min_length` | `ta.stochrsi` | số nhỏ nhất trong `length` phiên gần nhất |
| `roc_j` | `ta.kst` | kỳ hạn thứ `j` (tham số `roc1` tới `roc4`) |
| `s_j` | `ta.kst` | số phiên làm mượt kỳ hạn thứ `j` (tham số `sma1` tới `sma4`) |
| `hist` | `ta.macd`, `ta.ppo`, `ta.pvo` | cột chênh lệch giữa đường chính và đường tín hiệu |
| `mid` | `ta.bbands`, `ta.donchian`, `ta.kc` | đường giữa |
| `upper` | `ta.bbands`, `ta.donchian`, `ta.kc` | biên trên |
| `lower` | `ta.bbands`, `ta.donchian`, `ta.kc` | biên dưới |
| `shift` | `ta.alligator` | số phiên vẽ trễ của từng đường |
| `jaw` | `ta.gator` | đường hàm của Alligator, 13 phiên |
| `teeth` | `ta.gator` | đường răng của Alligator, 8 phiên |
| `lips` | `ta.gator` | đường môi của Alligator, 5 phiên |
| `OLS` | `ta`, `features` | cách kẻ đường thẳng khớp nhất với các điểm |
| `r²` | `ta.linreg_r2`, `features.trend_r2`, `risk.stability` | độ khớp với đường thẳng: 0 là không khớp, 1 là khớp hoàn toàn |
| `#{…}` | `ta`, `features` | đếm số phiên thỏa điều kiện trong ngoặc |
| `⌊…⌋` | `ta` | làm tròn xuống |
| `⌈…⌉` | `ta` | làm tròn lên |
| `r` | `features`, `risk` | lợi suất một phiên: `C_t/C_{t−1} − 1` |
| `r` | `micro.realized` | lợi suất logarit giữa hai nến liền nhau trong ngày |
| `t` | `micro.realized` | nến đang tính; `t−1` là nến liền trước |
| `ℓ` | `features` | lợi suất dạng logarit: `ln(C_t/C_{t−1})` |
| `m` | `features`, `risk` | lợi suất một phiên của VN-Index |
| `m` | `features.variance_ratio` | hệ số hiệu chỉnh cỡ mẫu |
| `mean` | `features`, `risk` | trung bình cộng |
| `σ` | `features`, `risk` | độ lệch chuẩn: lợi suất thường lệch bao nhiêu so với trung bình |
| `μ` | `features` | lợi suất trung bình |
| `cov` | `features`, `risk` | hiệp phương sai: hai chuỗi cùng lên cùng xuống tới đâu |
| `var` | `features.beta`, `features.up_beta`, `features.down_beta`, `risk.beta`, `risk.up_beta`, `risk.down_beta`, `risk.r_squared` | phương sai: bình phương của độ lệch chuẩn |
| `Π` | `features`, `risk` | nhân dồn |
| `x` | `features.up_capture`, `features.down_capture` | lợi suất một phiên, lần lượt của mã và của chỉ số |
| `W` | `features`, `risk` | chuỗi tài sản: 1 đồng ban đầu nay thành bao nhiêu |
| `dd` | `features.ulcer_index` | đang thấp hơn đỉnh đã qua bao nhiêu |
| `RS` | `features.yang_zhang`, `features.rogers_satchell` | phần dao động trong phiên |
| `α` | `features.idiosyncratic_volatility` | phần lợi suất không do VN-Index |
| `β` | `features.idiosyncratic_volatility`, `risk` | beta: cổ phiếu đi mấy phần khi VN-Index đi một phần |
| `value` | `features.avg_traded_value`, `features.amihud`, `risk.amihud` | giá trị giao dịch của phiên (đồng) |
| `1e9` | `features.amihud`, `risk.amihud` | một tỷ, để kết quả tính trên mỗi tỷ đồng |
| `m2` | `features.skew`, `features.kurtosis`, `risk.skew`, `risk.kurtosis` | trung bình của độ lệch bình phương |
| `m3` | `features.skew`, `risk.skew` | trung bình của độ lệch lũy thừa ba |
| `m4` | `features.kurtosis`, `risk.kurtosis` | trung bình của độ lệch lũy thừa bốn |
| `m2` | `risk.m2_alpha` | thước đo M², xem `risk.m2` |
| `VR` | `features.variance_ratio` | tỷ số phương sai |
| `S` | `features.variance_ratio` | lợi suất của mỗi đoạn 5 phiên |
| `q` | `features.variance_ratio` | độ dài đoạn: 5 phiên |
| `Q` | `risk` | phân vị: `Q(r, 0.05)` là mốc mà 5% số phiên tệ hơn |
| `mức` | `risk` | mức tin cậy, mặc định 0,95 |
| `z` | `risk` | mốc của hình chuông ứng với mức tin cậy |
| `Φ⁻¹` | `risk` | hàm đổi xác suất ra mốc trên hình chuông |
| `φ` | `risk` | chiều cao của hình chuông tại một mốc |
| `e` | `risk.sharpe_ratio` | lợi suất vượt lãi suất an toàn |
| `r_f` | `risk.sharpe_ratio` | lãi suất an toàn quy về một phiên |
| `τ` | `risk.omega_ratio` | ngưỡng (tham số `threshold`) |
| `(…)⁺` | `risk.omega_ratio` | chỉ lấy phần dương, âm thì tính 0 |
| `b_k` | `risk.dimson_beta` | hệ số ứng với phiên lệch `k` ngày của thị trường |
| `annual_return` | `risk.calmar_ratio` | lợi nhuận quy năm, xem `risk.annual_return` |
| `cumulative_return` | `risk.annual_return` | lợi nhuận cả giai đoạn, xem `risk.cumulative_return` |
| `annual_volatility` | `risk.m2` | độ biến động quy năm, xem `risk.annual_volatility` |
| `sharpe` | `risk.m2` | tỷ số Sharpe, xem `risk.sharpe_ratio` |
| `downside_deviation` | `risk.sortino_ratio` | độ biến động của riêng các phiên lỗ, xem `risk.downside_deviation` |
| `max_drawdown` | `risk.calmar_ratio` | mức sụt giảm lớn nhất, xem `risk.max_drawdown` |
| `drawdowns` | `risk.max_drawdown` | từng phiên đang thấp hơn đỉnh đã qua bao nhiêu, xem `risk.drawdowns` |
| `drawdown` | `risk.ulcer_index` | phiên đó đang thấp hơn đỉnh đã qua bao nhiêu |
| `ttm` | `fa` | tổng 4 quý gần nhất; tính theo năm thì là số của năm |
| `single` | `fa` | số của riêng quý hoặc năm đó |
| `mean_points` | `fa` | bình quân số dư: tính theo quý lấy 4 quý gần nhất, tính theo năm lấy đầu năm và cuối năm |
| `year_ago` | `fa` | cùng kỳ năm trước |
| `prior` | `fa` | kỳ liền trước |
| `mean_years` | `fa` | bình quân nhiều năm |
| `opt` | `fa` | tính là 0 nếu doanh nghiệp không có dòng đó |
| `mag` | `fa` | bỏ dấu âm |
| `NP` | `fa` | lợi nhuận sau thuế của cổ đông công ty mẹ |
| `NPAT` | `fa` | lợi nhuận sau thuế |
| `PBT` | `fa` | lợi nhuận trước thuế |
| `REVENUE` | `fa` | doanh thu thuần; ngân hàng là tổng thu nhập hoạt động |
| `EBIT` | `fa` | lợi nhuận cốt lõi trước lãi vay và thuế: lợi nhuận gộp trừ chi phí bán hàng và quản lý |
| `EBITDA` | `fa` | EBIT cộng lại khấu hao |
| `DA` | `fa` | khấu hao |
| `CFO` | `fa` | dòng tiền từ hoạt động kinh doanh |
| `COGS` | `fa` | giá vốn hàng bán |
| `SELLING` | `fa` | chi phí bán hàng |
| `ADMIN` | `fa` | chi phí quản lý |
| `TA` | `fa` | tổng tài sản |
| `TL` | `fa` | nợ phải trả |
| `EQUITY` | `fa` | vốn chủ sở hữu |
| `PARENT_EQUITY` | `fa` | vốn của cổ đông công ty mẹ |
| `MINORITY` | `fa` | phần vốn của cổ đông không kiểm soát |
| `clip` | `fa` | giữ kết quả trong khoảng từ 0 đến 1 |
| `STA` | `fa` | tài sản ngắn hạn |
| `STL` | `fa` | nợ ngắn hạn |
| `CASH` | `fa` | tiền và tương đương tiền |
| `STI` | `fa` | đầu tư tài chính ngắn hạn |
| `TERM_DEPOSITS` | `fa` | tiền gửi có kỳ hạn, giữ tới đáo hạn |
| `DEBT` | `fa` | vay ngắn hạn cộng vay dài hạn |
| `NET_DEBT` | `fa` | nợ vay trừ tiền và đầu tư ngắn hạn |
| `TRADE_RECEIVABLES` | `fa` | phải thu ngắn hạn của khách hàng |
| `TRADE_PAYABLES` | `fa` | phải trả ngắn hạn cho người bán |
| `MARKET_CAP` | `fa` | vốn hóa: giá nhân số cổ phiếu |
| `SHARES` | `fa` | số cổ phiếu |
| `EV` | `fa` | giá trị doanh nghiệp: vốn hóa cộng nợ vay, trừ tiền, cộng phần cổ đông không kiểm soát |
| `EV_OPERATING` | `fa` | EV trừ thêm tiền gửi có kỳ hạn và vốn góp vào công ty liên kết |
| `TAX_RATE` | `fa` | thuế suất thực tế: phần thuế trong lợi nhuận trước thuế |
| `INTEREST_PAID` | `fa` | lãi vay đã trả bằng tiền |
| `CAPEX` | `fa` | tiền mua sắm tài sản cố định |
| `DISPOSALS` | `fa` | tiền thu từ thanh lý tài sản cố định |
| `NET_FIXED_INVESTMENT` | `fa` | tiền mua sắm trừ tiền thanh lý tài sản cố định |
| `FCF` | `fa` | dòng tiền tự do, xem `fa.RT_CF_FCF` |
| `NOA` | `fa` | tài sản hoạt động thuần: tài sản kinh doanh trừ nợ không phải nợ vay |
| `DAILY_CASH_EXPENDITURES` | `fa` | chi phí bằng tiền mỗi ngày |
| `PAYOUT` | `fa` | tỷ lệ chia cổ tức bằng tiền |
| `ROE` | `fa` | lợi nhuận trên vốn chủ, xem `fa.RT_PRT_ROE` |
| `DSO` | `fa.RT_EFF_CASH_CYCLE` | số ngày thu tiền |
| `DIO` | `fa.RT_EFF_CASH_CYCLE` | số ngày tồn kho |
| `DPO` | `fa.RT_EFF_CASH_CYCLE` | số ngày trả tiền người bán |
| `DEP_RATE` | `fa.RT_SCORE_BENEISH_M` | tỷ lệ khấu hao trên tài sản cố định |
| `LOANS_GROSS` | `fa` | dư nợ cho vay khách hàng |
| `EARNING_ASSETS` | `fa` | tài sản sinh lãi: cho vay, chứng khoán đầu tư, tiền gửi ở nơi khác |
| `INTEREST_BEARING` | `fa` | nợ chịu lãi: tiền gửi khách hàng, vay ngân hàng khác, giấy tờ có giá |
| `NPL` | `fa` | nợ xấu (nhóm 3–5) |
| `BS_LOANS` | `fa.RT_SEC_LOANS_TO_EQUITY` | khoản cho vay trên bảng cân đối |
| `FVTPL` | `fa` | chứng khoán ghi theo giá thị trường, lãi lỗ vào thẳng kết quả |
| `TSCĐ` | `fa` | tài sản cố định |
| `XDCB` | `fa` | xây dựng cơ bản |
| `ĐTTC` | `fa` | đầu tư tài chính |
| `TNDN` | `fa` | thu nhập doanh nghiệp |
| `LNST` | `fa` | lợi nhuận sau thuế |
| `LCTT` | `fa` | lưu chuyển tiền tệ |
| `HĐKD` | `fa` | hoạt động kinh doanh |
| `TN` | `fa` | thu nhập |
| `LN` | `fa` | lợi nhuận |
| `KH` | `fa` | khách hàng |
| `TS` | `fa` | tài sản |
| `NT` | `fa` | thuyết minh báo cáo tài chính |
| `NT_GENERAL_CAR` | `fa.RT_BANK_CAR` | tỷ lệ an toàn vốn ghi trong thuyết minh |
| `CR` | `fa.RT_SCORE_PIOTROSKI_F` | tỷ số thanh toán hiện hành |
| `ROA` | `fa.RT_SCORE_PIOTROSKI_F` | lợi nhuận trên tổng tài sản |
| `vn` | `fa.RT_LQD_QR`, `fa.RT_LQD_CASH_RATIO` | cách tính quen dùng ở Việt Nam |
| `cfa` | `fa.RT_LQD_QR`, `fa.RT_LQD_CASH_RATIO` | cách tính theo chuẩn CFA |
| `KL` | `micro`, `portfolio` | khối lượng |
| `rv` | `micro.realized` | tổng dao động trong ngày |
| `bv` | `micro.realized` | phần dao động đều, không tính các cú nhảy giá |
| `π` | `micro.realized` | số pi, 3,1416 |
| `None` | `prices` | để trống, không có số |
| `GDKHQ` | `prices` | giao dịch không hưởng quyền |
| `cash` | `prices.classify` | cổ tức tiền, đồng mỗi cổ phiếu |
| `stock` | `prices.classify` | tỷ lệ cổ phiếu thưởng (0,2 là 20%) |
| `rights` | `prices.classify` | tỷ lệ quyền mua |
| `rights_price` | `prices.classify` | giá mua theo quyền |
| `status` | `prices.factors` | hai cách tính hệ số có khớp nhau không: confirmed là khớp, conflict là lệch, exchange_only hoặc event_only là chỉ có một |
| `vn_hose` | `backtest.PROFILES` | sàn HOSE |
| `vn_hnx` | `backtest.PROFILES` | sàn HNX |
| `vn_upcom` | `backtest.PROFILES` | sàn UPCoM |
| `vn_realistic` | `backtest.EXECUTION` | theo luật thật ở Việt Nam: lô 100, bước giá, trần sàn, thuế bán, T+2 |
| `frictionless` | `backtest.EXECUTION` | không vướng luật nào, chỉ để so sánh |
| `w` | `portfolio.ex_ante_tracking_error`, `portfolio.liquidity_days`, `portfolio.max_sharpe`, `portfolio.risk_parity`, `portfolio.black_litterman`, `portfolio.parametric_var`, `portfolio.risk_contribution`, `portfolio.stress`, `portfolio.taa_contribution` | tỷ trọng từng mã |
| `b` | `portfolio.ex_ante_tracking_error`, `portfolio.taa_contribution` | tỷ trọng trong danh mục chuẩn |
| `b` | `portfolio.risk_parity` | phần rủi ro giao cho từng mã |
| `y` | `portfolio.max_sharpe`, `portfolio.risk_parity` | tỷ trọng trước khi chia lại cho tổng bằng 1 |
| `Σ` | `portfolio.ex_ante_tracking_error`, `portfolio.max_sharpe`, `portfolio.risk_parity`, `portfolio.black_litterman`, `portfolio.parametric_var`, `portfolio.risk_contribution` | ma trận hiệp phương sai: các mã dao động cùng nhau tới đâu |
| `Σ` | `portfolio.stress`, `portfolio.sum_of_parts`, `portfolio.mwr`, `portfolio.portfolio_returns` | tổng |
| `ᵀ` | `portfolio.ex_ante_tracking_error`, `portfolio.max_sharpe`, `portfolio.risk_parity`, `portfolio.black_litterman` | chuyển cột thành dòng (phép nhân ma trận) |
| `⁻¹` | `portfolio.black_litterman` | nghịch đảo ma trận |
| `σ` | `portfolio.parametric_var`, `portfolio.risk_contribution`, `portfolio.risk_decomposition` | độ dao động |
| `z` | `portfolio.parametric_var` | mốc của hình chuông ứng với mức tin cậy |
| `μ` | `portfolio.max_sharpe`, `portfolio.black_litterman` | lợi nhuận kỳ vọng từng mã |
| `rf` | `portfolio.max_sharpe` | lãi suất an toàn |
| `β` | `portfolio.risk_decomposition` | cổ phiếu đi mấy phần khi thị trường đi một phần |
| `π` | `portfolio.black_litterman` | mức lời thị trường đang ngầm kỳ vọng |
| `δ` | `portfolio.black_litterman` | mức ngại rủi ro của thị trường |
| `τ` | `portfolio.black_litterman` | độ tin vào mức lời thị trường ngầm kỳ vọng |
| `P` | `portfolio.black_litterman` | nhận định nói về mã nào |
| `Q` | `portfolio.black_litterman` | mức lời mà nhận định đưa ra |
| `Ω` | `portfolio.black_litterman` | độ không chắc của nhận định |
| `r` | `portfolio.ddm`, `portfolio.fcff`, `portfolio.justified_pe`, `portfolio.residual_income`, `portfolio.implied_growth` | mức lời đòi hỏi một năm |
| `r` | `portfolio.annualize`, `portfolio.net_return_chain` | lợi nhuận |
| `r` | `portfolio.mwr` | mức lời một năm cần tìm |
| `r` | `portfolio.taa_contribution` | lợi suất của từng mã |
| `g` | `portfolio.ddm`, `portfolio.fcff`, `portfolio.implied_return`, `portfolio.justified_pe`, `portfolio.pe_implied` | tốc độ tăng đều mỗi năm |
| `D₀` | `portfolio.implied_return`, `portfolio.implied_growth` | cổ tức vừa trả |
| `P` | `portfolio.implied_return`, `portfolio.implied_growth` | giá cổ phiếu |
| `PE` | `portfolio.pe_implied` | P/E theo lợi nhuận năm tới |
| `payout` | `portfolio.justified_pe`, `portfolio.pe_implied`, `portfolio.residual_income` | tỷ lệ chia cổ tức |
| `Gordon` | `portfolio.ddm`, `portfolio.implied_return`, `portfolio.implied_growth` | mô hình coi cổ tức tăng đều mãi mãi |
| `CF_T` | `portfolio.fcff` | dòng tiền của năm dự phóng cuối cùng |
| `PV` | `portfolio.fcff` | giá trị quy về hôm nay |
| `EV` | `portfolio.fcff` | giá trị cả doanh nghiệp, gồm phần của chủ nợ |
| `BV` | `portfolio.residual_income` | giá trị sổ sách mỗi cổ phiếu |
| `RI` | `portfolio.residual_income` | phần lãi vượt mức đòi hỏi |
| `ROE` | `portfolio.residual_income` | lợi nhuận trên vốn chủ |
| `ω` | `portfolio.residual_income` | phần lãi vượt mức còn giữ được mỗi năm (tham số `persistence`) |
| `CF` | `portfolio.mwr` | dòng tiền: bỏ ra là âm, thu về là dương |
| `XIRR` | `portfolio.mwr`, `portfolio.fund_investor` | mức lời một năm, tính theo đúng ngày của từng dòng tiền |
| `NAV` | `portfolio` | giá trị tài sản ròng |
| `NPV` | `portfolio.irr` | tổng dòng tiền quy về hôm nay |
| `FIFO` | `portfolio.fund_investor` | mua trước thì bán trước |
| `HHI` | `portfolio.concentration` | tổng bình phương tỷ trọng: càng gần 1 càng dồn vào ít mã |
| `net` | `portfolio.net_return_chain` | lợi nhuận sau phí |
| `d` | `portfolio.net_return_chain` | phần vốn đi vay |
