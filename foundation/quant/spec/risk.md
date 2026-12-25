# Risk — 33 thước đo rủi ro và hiệu suất

Code: `scripts/ssi_quant/risk.py`. Quy ước: `00-conventions.md`.

## 1. Đầu vào

- `r`: lợi suất giản đơn theo phiên, cũ trước (`risk.returns(closes)`); `m`: lợi suất chỉ số cùng ngày.
- `periods = 252` phiên/năm. Độ lệch chuẩn, phương sai, hiệp phương sai: **mẫu** (`n − 1`).
- Tổn thất (VaR, CVaR) báo **số dương**. `risk.summary(r, m)` trả 33 thước đo theo thứ tự cố định
  (`SUMMARY_ORDER`); bỏ `m` thì chỉ có 21 thước đo một chuỗi.
- Chuỗi tài sản: `W_k = Π_{j≤k}(1 + r_j)`, xuất phát từ 1 **trước** lợi suất đầu tiên.

| Mã | Định nghĩa |
|---|---|
| `returns` (giá đóng cửa) | `C_t/C_{t−1} − 1`, bỏ phiên đầu (chuỗi ngắn hơn giá 1 phần tử) |
| `summary` (`r`, `m` tùy chọn) | bảng 33 thước đo theo `SUMMARY_ORDER`; thiếu `m` thì 21 thước đo một chuỗi |
| `var` (mức 0.95) | bí danh của `var_historical`: `−Q(r, 1 − mức)` |
| `cvar` (mức 0.95) | bí danh của `cvar_historical`: `−mean(r ≤ Q(r, 1 − mức))` |

## 2. Một chuỗi

| Mã | Định nghĩa |
|---|---|
| `cumulative_return` | `Π(1 + r) − 1` |
| `annual_return` | `(1 + cumulative_return)^(252/n) − 1` |
| `annual_volatility` | `σ(r)·√252` |
| `sharpe_ratio` (rf) | `mean(e)/σ(e)·√252`, `e = r − r_f`, `r_f = (1 + rf)^(1/252) − 1` (lãi suất năm quy về phiên theo lãi kép) |
| `downside_deviation` | `√(Σ min(r, 0)²/(n − 1))·√252` |
| `sortino_ratio` | `mean(r)·252 / downside_deviation` |
| `drawdowns` (chuỗi) | `W_k / max(1, W đã qua) − 1` |
| `max_drawdown` | `min(0, min drawdowns)` (số âm) |
| `calmar_ratio` | `annual_return / |max_drawdown|` |
| `ulcer_index` | `√mean(drawdown²)` |
| `skew` | `g·√(n(n−1))/(n−2)`, `g = m3/m2^1.5` (mô-men trung tâm chia `n`; có hiệu chỉnh cỡ mẫu, như `features.md`) |
| `kurtosis` | phần **thừa**: `((n+1)(g−3) + 6)(n−1)/((n−2)(n−3))`, `g = m4/m2²` (có hiệu chỉnh cỡ mẫu, như `features.md`) |
| `var_historical` (mức 0.95) | `−Q(r, 1 − mức)`; `Q` = phân vị nội suy tuyến tính giữa thống kê thứ tự (vị trí `q·(n−1)`) |
| `var_normal` | `−(mean + z·σ)`, `z = Φ⁻¹(1 − mức)` |
| `var_cornish_fisher` | `−(mean + z_cf·σ)`, `z_cf = z + (z² − 1)s/6 + (z³ − 3z)k/24 − (2z³ − 5z)s²/36`, `z = Φ⁻¹(1 − mức)` (`s` skew, `k` kurtosis thừa) |
| `cvar_historical` | `−mean(r ≤ Q(r, 1 − mức))` |
| `cvar_normal` | `−(mean − σ·φ(z)/(1 − mức))`, `z = Φ⁻¹(1 − mức)` |
| `zero_return_ratio` | tỷ lệ `r = 0` |
| `limit_hit_ratio` | tỷ lệ `|r| ≥ 0.07 − 0.005` |
| `omega_ratio` (ngưỡng 0) | `Σ(r − τ)⁺ / Σ(τ − r)⁺` |
| `tail_ratio` | `|Q(r, 0.95)| / |Q(r, 0.05)|` |
| `stability` | `r²` hồi quy của `Σ ln(1 + r)` (lũy kế) theo thời gian |
| `amihud` (kèm `value`) | trung bình `|r_t|/value_t · 1e9` trên phiên có giá trị giao dịch |


## 3. So với chỉ số

| Mã | Định nghĩa |
|---|---|
| `beta` | `cov(r, m)/var(m)` |
| `down_beta` | `cov(r, m)/var(m)` chỉ trên các phiên `m < 0`; cần ≥ 3 phiên |
| `up_beta` | `cov(r, m)/var(m)` chỉ trên các phiên `m > 0`; cần ≥ 3 phiên |
| `dimson_beta` (lags 1) | tổng hệ số góc của **một** hồi quy `r_t = a + Σ_{k=−1..1} b_k·m_{t+k}` (bình phương tối thiểu, giải hệ chuẩn bằng Gauss–Jordan) — điều chỉnh cho cổ phiếu giao dịch không liên tục |
| `alpha` | `mean(r − β·m)·252` (Jensen, năm hóa cộng) |
| `alpha_compounded` | `(1 + mean(r − β·m))^252 − 1` |
| `r_squared` | `cov(r, m)²/(var(r)·var(m))` |
| `tracking_error` | `σ(r − m)·√252` |
| `information_ratio` | `mean(r − m)/σ(r − m)·√252` |
| `treynor_ratio` | `mean(r)·252/β` |
| `m2` | `sharpe(r)·annual_volatility(m)` (Modigliani: Sharpe quy về biến động thị trường) |
| `m2_alpha` | `m2 − mean(m)·252` |

## 4. Độ phủ

Golden: 9 mã × 2 khung (`full` = toàn bộ 755 lợi suất, `last_252`) × (33 thước đo + Sharpe rf 3% + VaR 99%
+ CVaR 99% + Amihud + chuỗi drawdown). **Khớp mọi điểm** (`test_risk_measures`).

Các chi tiết được golden chốt: `downside_deviation` chia `n − 1` (không phải `n`); lãi suất phi rủi ro quy về
phiên theo lãi kép; ngưỡng chạm trần 0.065; drawdown xuất phát từ tài sản 1.
