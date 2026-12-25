# Micro — vi cấu trúc từ băng khớp lệnh (`micro.py`)

> Đầu vào: danh sách lệnh khớp `{time, price, volume, match_type}`; `time` ISO-8601 có múi giờ,
> `match_type` là bên chủ động do nguồn báo (`Buy`/`Sell`), có thể thiếu. Đơn vị giá giữ nguyên như nguồn.
> Golden: băng giả lập 2 ngày × 1.500 lệnh (seed 34), 6 giây một lệnh từ 09:15.

## 0. Danh mục hàm

| Hàm | Định nghĩa |
|---|---|
| `classify` (`method`) | dấu bên chủ động từng lệnh: `+1` mua chủ động, `−1` bán chủ động, `0` chưa xác định (§1) |
| `tick_rule` (giá) | quy tắc tick trên một chuỗi giá, phần lõi của `classify(method="tick_rule")` (§1) |
| `bars` (`by`, `size`) | gom lệnh thành nến theo thời gian, số lệnh hoặc khối lượng (§2) |
| `cvd` (`anchor`) | cộng dồn `KL mua chủ động − KL bán chủ động`, về 0 đầu mỗi ngày (§3) |
| `vpin` (`window`) | `Σ|KL mua − KL bán| / Σ KL` trên `window` nến khối lượng gần nhất (§3) |
| `realized` (`anchor`) | theo từng ngày: `rv = Σ r²`, `bv = (π/2)·Σ|r_t|·|r_{t−1}|`, `jump = max(rv − bv, 0)`, `jump_share = jump/rv`, `rvol = √rv`, `rvol_annual = rvol·√252`; `r` là lợi suất logarit giữa các nến trong ngày (§3) |

## 1. Bên chủ động — `classify(ticks, method)`

- `auto`: nếu **mọi** lệnh có `match_type` hợp lệ thì dùng nó (`Buy` = +1, `Sell` = −1); thiếu dù một lệnh thì chuyển
  sang quy tắc tick.
- `tick_rule`: dấu của lần đổi giá khác 0 gần nhất; giữ dấu cũ khi giá đứng yên; 0 cho tới lần đổi giá đầu tiên.

Lưu ý nghiệp vụ: băng khớp lệnh không tách lệnh ATO/ATC; lệnh khớp trong phiên định kỳ vẫn mang nhãn bên chủ
động của nguồn dù phiên định kỳ không có bên chủ động. Với cổ phiếu HOSE, cân nhắc bỏ lệnh lúc 09:15 và 14:45
trước khi tính.

## 2. Nến tổng hợp — `bars(ticks, by, size)`

Mỗi nến: `open, high, low, close, volume, value = Σ giá·KL, vwap = value/volume, trades` (số lệnh),
`buy_volume, sell_volume` (theo dấu bên chủ động), `end_time` (giờ lệnh cuối), khóa = giờ bắt đầu.

| `by` | Cách cắt | Cột thêm |
|---|---|---|
| `time` (`"5min"`…) | theo mốc phút tròn tính từ nửa đêm (09:15, 09:20, …) | — |
| `tick` (`100`) | mỗi `size` lệnh; nến cuối có thể thiếu | `complete`, `oversize = False` |
| `volume` (`50000`) | mỗi `size` cổ phiếu; **một lệnh vượt ngưỡng được tách** sang nến sau (phần tách vẫn đếm là một lệnh của nến mới) | `complete` (nến cuối thiếu là `False`), `oversize = False` |

## 3. Chỉ số

| Hàm | Định nghĩa |
|---|---|
| `cvd(ticks, anchor="D")` | tổng cộng dồn `dấu × KL`, quay về 0 đầu mỗi ngày (theo ngày của giờ lệnh) |
| `vpin(volume_bars, window)` | `Σ|buy − sell| / Σ volume` trên `window` nến gần nhất; `None` khi chưa đủ |
| `realized(closes, anchor="D")` | theo ngày, lợi suất log giữa các giá đóng cửa trong ngày (không nối qua đêm): `rv = Σ r²`; `bv = (π/2)·Σ|r_t||r_{t−1}|` (**không** nhân `n/(n−1)`); `jump = max(rv − bv, 0)`; `jump_share = jump/rv`; `rvol = √rv`; `rvol_annual = rvol·√252`; `n` = số lợi suất |

## 4. Độ phủ

8/8 đáp án khớp mọi ô (`test_microstructure`): `classify` (2 cách), nến `time 5min`, `volume 50000`, `tick 100`,
`cvd`, `vpin 10`, `realized` trên nến 5 phút.
