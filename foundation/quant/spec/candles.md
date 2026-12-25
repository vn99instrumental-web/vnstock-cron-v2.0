# Candles — hành vi giá (6) và mẫu nến (61)

Code: `scripts/ssi_quant/candles.py`. Đầu vào: nến ngày `open, high, low, close` theo thời gian.
Mỗi hàm trả `{tên: chuỗi}` cùng độ dài với nến. Tín hiệu là số thực: `1.0` tăng / có, `−1.0` giảm, `0.0` không.

## 1. Hành vi giá (wave 1, đã khớp golden)

| Hàm | Đầu ra | Định nghĩa |
|---|---|---|
| `heikin_ashi` | `HA_open, HA_high, HA_low, HA_close` | `HA_close = (O + H + L + C)/4`; `HA_open_0 = (O_0 + C_0)/2`, sau đó `(HA_open_{t−1} + HA_close_{t−1})/2`; `HA_high = max(H, HA_open, HA_close)`; `HA_low = min(L, HA_open, HA_close)` |
| `inside_bar` | `INSIDE_BAR` | 1 khi `H_t ≤ H_{t−1}` và `L_t ≥ L_{t−1}` (chạm biên vẫn tính); phiên đầu 0 |
| `outside_bar` | `OUTSIDE_BAR` | khi `H_t > H_{t−1}` và `L_t < L_{t−1}`: +1 nếu `C ≥ O`, −1 nếu `C < O`; còn lại 0 |
| `pin_bar` | `PIN_BAR` | Với `span = H − L > 0`, `body = |C − O|`, bóng trên `H − max(O, C)`, bóng dưới `min(O, C) − L`: bóng dài ≥ 60% `span` và ≥ 2 × `body`; bóng kia ≤ 20% `span`; `body ≤ span/3`. Bóng dưới dài → +1 (từ chối giá thấp), bóng trên dài → −1; `span = 0` → 0 |
| `nr4` | `NR4` | 1 khi biên độ `H − L` > 0 và **nhỏ hơn hẳn** mọi biên độ của 3 phiên trước; khởi động 0 |
| `nr7` | `NR7` | 1 khi biên độ `H − L` > 0 và **nhỏ hơn hẳn** mọi biên độ của 6 phiên trước; khởi động 0 |

Ngưỡng `pin_bar` là hằng số trong code (`PIN_NOSE_SHARE = 0.6`, `PIN_TAIL_SHARE = 0.2`, `PIN_NOSE_TO_BODY = 2`).

## 2. 61 mẫu nến (`cdl.py`, đã khớp golden)

Chuẩn: các hàm mẫu nến của **TA-Lib** (mã nguồn mở, giấy phép BSD 3 điều khoản), cũng là thứ bản tham chiếu
dùng: bảng quét `scan_raw` của golden bằng đúng đầu ra TA-Lib trên cùng nến (0 ô lệch, kiểm bằng gói
`TA-Lib` 0.8.4 cài ngoài repo). `scripts/ssi_quant/cdl.py` viết lại độc lập bằng thư viện chuẩn Python.

**Kết quả mỗi phiên:** `100` tăng / `−100` giảm; `±80` cho dạng không chặt của `ENGULFING`, `HARAMI`,
`HARAMICROSS` (một đầu thân nến bằng nhau); `±200` khi `HIKKAKE`/`HIKKAKEMOD` được xác nhận trong 3 phiên sau;
`0` khi không có mẫu và trong thời gian khởi động.

**Từ chỉ kích cỡ** (dài, ngắn, doji, gần, xa, bằng) so với trung bình của các nến **trước** nến đang xét:

| Tên | Đại lượng | Số nến trung bình | Hệ số |
|---|---|---|---|
| BodyLong | thân `|C − O|` | 10 | 1,0 |
| BodyVeryLong | thân | 10 | 3,0 |
| BodyShort | thân | 10 | 1,0 |
| BodyDoji | biên độ `H − L` | 10 | 0,1 |
| ShadowLong | thân của chính nến | 0 | 1,0 |
| ShadowVeryLong | thân của chính nến | 0 | 2,0 |
| ShadowShort | tổng hai bóng, chia 2 | 10 | 1,0 |
| ShadowVeryShort | biên độ | 10 | 0,1 |
| Near | biên độ | 5 | 0,2 |
| Far | biên độ | 5 | 0,6 |
| Equal | biên độ | 5 | 0,05 |

Trung bình = hệ số × (tổng `p` nến ngay trước) / `p`; `p = 0` nghĩa là dùng chính nến đó. Tổng chạy cộng dồn
(thêm nến mới, bớt nến cũ nhất) như bản chuẩn để giữ đúng hành vi khi so bằng. Màu nến: trắng khi `C ≥ O`.
"Khoảng trống thân" giữa hai nến: đáy thân nến sau cao hơn đỉnh thân nến trước (hoặc ngược lại);
"khoảng trống nến": đáy nến sau cao hơn đỉnh nến trước. Thời gian khởi động mỗi mẫu = số nến trung bình dài
nhất nó dùng + số nến của mẫu − 1 (riêng `3OUTSIDE` 3, `ENGULFING` 2, `HIKKAKE` 5, `HIKKAKEMOD` 10).
Độ xuyên mặc định: `ABANDONEDBABY`, `EVENINGSTAR`, `EVENINGDOJISTAR`, `MORNINGSTAR`, `MORNINGDOJISTAR` 0,3;
`DARKCLOUDCOVER`, `MATHOLD` 0,5. Luật từng mẫu nằm trong docstring/thân hàm của `cdl.py` (mỗi mẫu một hàm).

### 2.1 Danh mục 61 mẫu

Hướng: `tăng` chỉ ra `+`, `giảm` chỉ ra `−`, `hai chiều` ra cả hai dấu (theo màu/hướng mẫu), `nhận diện` chỉ báo
có mẫu (`+100`), không mang hướng. Số nến = số nến tạo thành mẫu, chưa tính nến bối cảnh đứng trước (ví dụ
`HAMMER` còn so với đáy phiên trước) và thời gian khởi động. Test `tests/test_ssi_quant_catalog.py` đối chiếu cột Hướng
với mọi tín hiệu golden, và Số nến không vượt số nến code thực đọc (`cdl.CANDLES`).

| Mã | Tên | Số nến | Hướng |
|---|---|---|---|
| `CDL_2CROWS` | Hai con quạ | 3 | giảm |
| `CDL_3BLACKCROWS` | Ba con quạ đen | 3 | giảm |
| `CDL_3INSIDE` | Ba nến bên trong | 3 | hai chiều |
| `CDL_3LINESTRIKE` | Ba nến bị đánh ngược | 4 | hai chiều |
| `CDL_3OUTSIDE` | Ba nến bên ngoài | 3 | hai chiều |
| `CDL_3STARSINSOUTH` | Ba sao phương nam | 3 | tăng |
| `CDL_3WHITESOLDIERS` | Ba chàng lính trắng | 3 | tăng |
| `CDL_ABANDONEDBABY` | Em bé bị bỏ rơi | 3 | hai chiều |
| `CDL_ADVANCEBLOCK` | Đà tăng bị chặn | 3 | giảm |
| `CDL_BELTHOLD` | Nến giữ đai (belt hold) | 1 | hai chiều |
| `CDL_BREAKAWAY` | Phá vỡ (breakaway) | 5 | hai chiều |
| `CDL_CLOSINGMARUBOZU` | Marubozu đóng cửa | 1 | hai chiều |
| `CDL_CONCEALBABYSWALL` | Chim én con ẩn mình | 4 | tăng |
| `CDL_COUNTERATTACK` | Nến phản công | 2 | hai chiều |
| `CDL_DARKCLOUDCOVER` | Mây đen che phủ | 2 | giảm |
| `CDL_DOJI` | Doji | 1 | nhận diện |
| `CDL_DOJISTAR` | Sao doji | 2 | hai chiều |
| `CDL_DRAGONFLYDOJI` | Doji chuồn chuồn | 1 | nhận diện |
| `CDL_ENGULFING` | Nến nhấn chìm | 2 | hai chiều |
| `CDL_EVENINGDOJISTAR` | Sao doji hôm | 3 | giảm |
| `CDL_EVENINGSTAR` | Sao hôm | 3 | giảm |
| `CDL_GAPSIDESIDEWHITE` | Hai nến trắng song song sau khoảng trống | 3 | hai chiều |
| `CDL_GRAVESTONEDOJI` | Doji bia mộ | 1 | nhận diện |
| `CDL_HAMMER` | Nến búa | 1 | tăng |
| `CDL_HANGINGMAN` | Người treo cổ | 1 | giảm |
| `CDL_HARAMI` | Harami (mẹ bồng con) | 2 | hai chiều |
| `CDL_HARAMICROSS` | Harami chữ thập | 2 | hai chiều |
| `CDL_HIGHWAVE` | Nến sóng cao | 1 | hai chiều |
| `CDL_HIKKAKE` | Hikkake (bẫy phá vỡ giả) | 3 | hai chiều |
| `CDL_HIKKAKEMOD` | Hikkake cải biên | 4 | hai chiều |
| `CDL_HOMINGPIGEON` | Bồ câu về tổ | 2 | tăng |
| `CDL_IDENTICAL3CROWS` | Ba con quạ giống nhau | 3 | giảm |
| `CDL_INNECK` | Chạm cổ (in-neck) | 2 | giảm |
| `CDL_INVERTEDHAMMER` | Nến búa ngược | 1 | tăng |
| `CDL_KICKING` | Nến cú đá | 2 | hai chiều |
| `CDL_KICKINGBYLENGTH` | Nến cú đá, hướng theo nến dài hơn | 2 | hai chiều |
| `CDL_LADDERBOTTOM` | Đáy bậc thang | 5 | tăng |
| `CDL_LONGLEGGEDDOJI` | Doji chân dài | 1 | nhận diện |
| `CDL_LONGLINE` | Nến dài | 1 | hai chiều |
| `CDL_MARUBOZU` | Marubozu (không bóng) | 1 | hai chiều |
| `CDL_MATCHINGLOW` | Đáy trùng nhau | 2 | tăng |
| `CDL_MATHOLD` | Giữ đà (mat hold) | 5 | tăng |
| `CDL_MORNINGDOJISTAR` | Sao doji mai | 3 | tăng |
| `CDL_MORNINGSTAR` | Sao mai | 3 | tăng |
| `CDL_ONNECK` | Trên cổ (on-neck) | 2 | giảm |
| `CDL_PIERCING` | Nến xuyên thấu | 2 | tăng |
| `CDL_RICKSHAWMAN` | Người kéo xe | 1 | nhận diện |
| `CDL_RISEFALL3METHODS` | Ba phương pháp tăng/giảm | 5 | hai chiều |
| `CDL_SEPARATINGLINES` | Đường tách biệt | 2 | hai chiều |
| `CDL_SHOOTINGSTAR` | Sao băng | 1 | giảm |
| `CDL_SHORTLINE` | Nến ngắn | 1 | hai chiều |
| `CDL_SPINNINGTOP` | Nến con xoay | 1 | hai chiều |
| `CDL_STALLEDPATTERN` | Đà tăng chững lại | 3 | giảm |
| `CDL_STICKSANDWICH` | Nến bánh kẹp | 3 | tăng |
| `CDL_TAKURI` | Takuri (doji chuồn chuồn bóng dưới rất dài) | 1 | nhận diện |
| `CDL_TASUKIGAP` | Khoảng trống Tasuki | 3 | hai chiều |
| `CDL_THRUSTING` | Đâm lên (thrusting) | 2 | giảm |
| `CDL_TRISTAR` | Ba sao doji | 3 | hai chiều |
| `CDL_UNIQUE3RIVER` | Ba dòng sông đặc biệt | 3 | tăng |
| `CDL_UPSIDEGAP2CROWS` | Hai con quạ trên khoảng trống tăng | 3 | giảm |
| `CDL_XSIDEGAP3METHODS` | Ba phương pháp sau khoảng trống | 3 | hai chiều |

## 3. Độ phủ

| Phần | Kết quả |
|---|---|
| 6 hành vi giá × 9 mã × 756 phiên | Khớp mọi điểm (`test_candles`) |
| 61 mẫu `CDL_*` × 9 mã × 756 phiên | Khớp mọi ô, 14.318 tín hiệu khác 0 (`test_candlestick_patterns`). Kiểm thêm với TA-Lib trên 300 chuỗi giả lập × 400 nến và các bộ dựng riêng cho mẫu hiếm (`3STARSINSOUTH`, `MATHOLD`, `RISEFALL3METHODS`, `CONCEALBABYSWALL`): 0 lệch |
