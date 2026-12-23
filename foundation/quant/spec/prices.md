# Prices — điều chỉnh giá theo sự kiện quyền

Code: `scripts/ssi_quant/prices.py`. Trạng thái hiện tại: pipeline SSI đang dùng giá nhà cung cấp đã điều
chỉnh (`attach_outcomes` trong `scripts/ssi_independent_pipeline.py` chỉ chống trộn hai cơ sở điều chỉnh).
Module này cho SSI **tự** điều chỉnh từ phiên thô và lịch sự kiện khi cần.

## 0. Danh mục hàm

| Hàm | Định nghĩa |
|---|---|
| `classify` (sự kiện) | đọc một sự kiện quyền thành điều khoản `cash`, `stock`, `rights`, `rights_price`; sự kiện không ảnh hưởng giá → `None` (§1) |
| `factors` (`mode`, `basis`) | một dòng mỗi ngày GDKHQ: hệ số sự kiện, hệ số sở, hệ số dùng, `status` (§2) |
| `adjust` (`mode`, `basis`) | phiên đã điều chỉnh: mọi cột giá nhân tích hệ số của các ngày GDKHQ sau phiên đó (§3) |

## 1. Đầu vào

- `sessions`: mỗi phiên `trading_date, reference_price, ceiling_price, floor_price, open, high, low, close,
  matched_volume` (giá đồng).
- `events`: `event_code, issue_type, exright_date, exercise_ratio, value_per_share`.

| Sự kiện | Nhận diện | Điều khoản |
|---|---|---|
| Cổ tức tiền | `event_code = DIV` và có `value_per_share` | `cash` = đồng/cổ phiếu |
| Cổ phiếu thưởng, cổ tức cổ phiếu | `issue_type ∈ {bonus_share, stock_dividend, share_dividend}` | `stock` = tỷ lệ (0.2 = 20%) |
| Phát hành quyền mua | `issue_type ∈ {rights, rights_issue}` | `rights` = tỷ lệ, `rights_price` = giá mua |

Sự kiện khác (họp, …) bỏ qua. Nhiều sự kiện cùng ngày GDKHQ được cộng điều khoản.

## 2. Hệ số

`P` = giá đóng cửa phiên **cuối cùng trước** ngày GDKHQ. Ngày GDKHQ rơi vào ngày không giao dịch → dùng phiên kế tiếp
(`date`; `ex_date` giữ ngày gốc).

- **Hệ số sự kiện**: `(P − cash + rights·rights_price) / (P·(1 + stock + rights))`. Quyền mua thiếu giá → không tính được.
- **Hệ số sở giao dịch**: `giá tham chiếu ngày GDKHQ / P`.
- `status`: `confirmed` khi hai hệ số lệch ≤ 0,5% (giá tham chiếu được làm tròn theo bước giá 10–100 đồng);
  `conflict` khi lệch hơn; `exchange_only` / `event_only` khi chỉ có một; `unknown` khi không có cái nào.
- `basis = "event"`: dùng hệ số sự kiện, thiếu thì dùng hệ số sở. `basis = "exchange"`: ngược lại.
- `mode = "full"`: mọi sự kiện. `mode = "split"`: bỏ phần cổ tức tiền, chỉ phản ánh thay đổi số cổ phiếu:
  hệ số + `cash/(P·(1 + stock + rights))`. Cổ tức tiền đơn thuần → 1.

## 3. Điều chỉnh

Mọi cột giá (tham chiếu, trần, sàn, mở, cao, thấp, đóng) của phiên **trước** ngày GDKHQ nhân với tích hệ số của
mọi ngày GDKHQ sau phiên đó. Khối lượng giữ nguyên như khớp lệnh.

```python
from scripts.ssi_quant import prices
table = prices.factors(sessions, events, mode="full", basis="event")   # một dòng mỗi ngày GDKHQ
adjusted = prices.adjust(sessions, events, mode="split", basis="exchange")
```

## 4. Độ phủ

| Phần | Kết quả |
|---|---|
| Golden: chuỗi giả lập 30 phiên, cổ tức tiền 2.000đ + thưởng 20%, 2 mode × 2 basis × {hệ số, giá điều chỉnh} | 1.184/1.184 ô khớp (`test_price_adjustment`) |
| Quyền mua, hai hệ số lệch nhau, GDKHQ ngày nghỉ, quyền mua thiếu giá | Quy tắc riêng của SSI, test riêng (`test_price_rules_beyond_golden`); golden không có ví dụ |
