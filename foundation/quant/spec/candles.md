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
| `nr4`, `nr7` | `NR4`, `NR7` | 1 khi biên độ `H − L` > 0 và **nhỏ hơn hẳn** mọi biên độ của 3 (6) phiên trước; khởi động 0 |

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

## 3. Độ phủ

| Phần | Kết quả |
|---|---|
| 6 hành vi giá × 9 mã × 756 phiên | Khớp mọi điểm (`test_candles`) |
| 61 mẫu `CDL_*` × 9 mã × 756 phiên | Khớp mọi ô, 14.318 tín hiệu khác 0 (`test_candlestick_patterns`). Kiểm thêm với TA-Lib trên 300 chuỗi giả lập × 400 nến và các bộ dựng riêng cho mẫu hiếm (`3STARSINSOUTH`, `MATHOLD`, `RISEFALL3METHODS`, `CONCEALBABYSWALL`): 0 lệch |
