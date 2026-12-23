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

## 2. 61 mẫu nến TA-Lib (wave 2, chưa tính lại)

Golden lưu bảng quét thô (`scan_raw`) 61 mẫu `CDL_*` cho 9 mã × 756 phiên: `CDL_2CROWS` … `CDL_XSIDEGAP3METHODS`
(đủ danh sách trong `golden/vnstock_quant-1.3.0/candles.json.gz`). Định nghĩa chuẩn công khai: hàm `CDL*` của
TA-Lib (thân nến dài/ngắn, bóng, khoảng trống so với trung bình 10 phiên trước theo các tham số
`CandleSettings` mặc định của TA-Lib). Thư viện SSI **chưa** tính các mẫu này; đáp án đã đóng băng nên làm được
sau 21/03/2027. Chưa dùng trong điểm.

## 3. Độ phủ

| Phần | Kết quả |
|---|---|
| 6 hành vi giá × 9 mã × 756 phiên | Khớp mọi điểm (`test_candles`) |
| 61 mẫu `CDL_*` | Golden có; SSI chưa tính (wave 2) |
