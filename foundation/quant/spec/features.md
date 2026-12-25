# Features — 36 đặc tính cổ phiếu theo ngày

Code: `scripts/ssi_quant/features.py`. Quy ước: `00-conventions.md`.

## 1. Đầu vào, đầu ra

- `bars`: nến ngày `open, high, low, close, volume` và `value` (giá trị giao dịch, **đồng**). Giá có thể
  là nghìn đồng: mọi đặc tính dùng tỷ số giá nên đơn vị tự triệt tiêu; riêng `value` phải là đồng.
- `benchmark`: giá đóng cửa VN-Index cùng ngày với `bars` (cần cho nhóm thị trường).
- `features.history(bars, benchmark)` → `{cột: chuỗi}`; tên cột `<đặc tính>_<cửa sổ>`, riêng
  `momentum_12_1` giữ tên. Phiên khởi động là `None`.
- `features.profile(bars, benchmark)` → mỗi đặc tính của bộ thẻ mặc định (`CARD`) một dòng: giá trị mới nhất,
  nhóm, đơn vị, **percentile** so với lịch sử của chính mã, số điểm lịch sử, lý do khi thiếu.

Ký hiệu: `r_t = C_t/C_{t−1} − 1`; `ℓ_t = ln(C_t/C_{t−1})`; `m_t` = lợi suất chỉ số; `w` = cửa sổ;
"trên cửa sổ" = `w` giá trị gần nhất, gồm phiên `t`. Phương sai, độ lệch chuẩn: **mẫu** (`n − 1`) trừ khi ghi khác.
Năm hóa: × 252 (tỷ suất) hoặc × √252 (biến động). Mọi phép cộng số thực dùng tổng làm tròn chính xác
(`math.fsum`) để cùng một tập số cho cùng kết quả trên mọi bản Python.

## 2. Bộ thẻ mặc định

| Đặc tính | Cửa sổ | Nhóm | Đơn vị | Định nghĩa |
|---|---|---|---|---|
| `return` | 5, 21, 63, 126, 252 | returns | ratio | `C_t/C_{t−w} − 1` |
| `momentum_12_1` | 252 | returns | ratio | `C_{t−21}/C_{t−252} − 1` (bỏ tháng gần nhất) |
| `up_ratio` | 252 | returns | ratio | tỷ lệ phiên `r > 0` trên cửa sổ |
| `skew` | 252 | returns | times | độ lệch mẫu có hiệu chỉnh cỡ mẫu: `g·√(n(n−1))/(n−2)`, `g = m3/m2^1.5` (mô-men trung tâm chia `n`) |
| `kurtosis` | 252 | returns | times | độ nhọn **thừa** có hiệu chỉnh: `((n+1)(g−3) + 6)(n−1)/((n−2)(n−3))`, `g = m4/m2²` |
| `max_return` | 21 | returns | ratio | `max r` trên cửa sổ |
| `volatility` | 21, 63, 252 | volatility | ratio | `σ(r)·√252` |
| `parkinson` | 21 | volatility | ratio | `√(mean(ln(H/L)²)/(4 ln 2) · 252)` |
| `yang_zhang` | 21 | volatility | ratio | `√((σ²_đêm + k·σ²_phiên + (1−k)·mean(RS))·252)`, `σ²_đêm` = phương sai `ln(O_t/C_{t−1})`, `σ²_phiên` = phương sai `ln(C/O)`, `RS = ln(H/C)ln(H/O) + ln(L/C)ln(L/O)`, `k = 0.34/(1.34 + (w+1)/(w−1))` |
| `price_to_high` | 252 | trend | ratio | `C_t / max C` trên cửa sổ |
| `price_to_low` | 252 | trend | ratio | `C_t / min C` trên cửa sổ |
| `days_since_high` | 252 | trend | sessions | số phiên từ lần **gần nhất** đạt đỉnh của cửa sổ |
| `trend_slope` | 63 | trend | ratio | hệ số góc OLS của `ln C` theo `0…w−1`, × 252 |
| `trend_r2` | 63 | trend | ratio | `r²` của hồi quy OLS `ln C` theo `0…w−1` |
| `autocorrelation` | 252 | trend | ratio | tương quan Pearson giữa `r_t` và `r_{t−1}` (`w − 1` cặp trong cửa sổ `w` lợi suất) |
| `variance_ratio` | 252 | trend | times | Lo–MacKinlay `VR(5)` trên `ℓ`: tổng chồng lấn 5 phiên, `Σ(S − 5μ)²/m / σ²(ℓ)`, `m = q(n−q+1)(1 − q/n)` |
| `hurst_rs` | 126, 252 | trend | ratio | số mũ Hurst R/S hiệu chỉnh Anis–Lloyd–Peters trên `ℓ` (§4) |
| `avg_traded_value` | 21, 63 | liquidity | vnd | trung bình `value` |
| `amihud` | 252 | liquidity | per_bn_vnd | trung bình `|r_t|/value_t · 1e9` (biến động giá trên mỗi tỷ đồng giao dịch) |
| `zero_return_ratio` | 252 | liquidity | ratio | tỷ lệ phiên `r = 0` |
| `zero_volume_ratio` | 252 | liquidity | ratio | tỷ lệ phiên khối lượng 0 |
| `limit_hit_ratio` | 252 | liquidity | ratio | tỷ lệ phiên `|r| ≥ 0.07 − 0.0022` (chạm trần/sàn, biên độ HOSE 7%) |
| `floor_hit_ratio` | 252 | liquidity | ratio | tỷ lệ phiên `r ≤ −(0.07 − 0.0022)` |
| `beta` | 252 | market | times | `cov(r, m)/var(m)` |
| `down_beta` | 252 | market | times | `cov(r, m)/var(m)` chỉ trên các phiên `m < 0`; cần ≥ 3 phiên |
| `up_beta` | 252 | market | times | `cov(r, m)/var(m)` chỉ trên các phiên `m > 0`; cần ≥ 3 phiên |
| `correlation` | 252 | market | ratio | Pearson `r`, `m` |
| `idiosyncratic_volatility` | 252 | market | ratio | độ lệch chuẩn phần dư của `r = α + βm` (chia `n − 2`), × √252 |
| `relative_return` | 63, 252 | market | ratio | `(C_t/C_{t−w} − 1) − (B_t/B_{t−w} − 1)` |
| `up_capture` | 252 | market | times | trên `k` phiên chỉ số tăng: lợi suất năm hóa kép của mã / của chỉ số, mỗi bên tính `Π(1+x)^(252/k) − 1` |
| `down_capture` | 252 | market | times | trên `k` phiên chỉ số giảm: lợi suất năm hóa kép của mã / của chỉ số, mỗi bên tính `Π(1+x)^(252/k) − 1` |
| `max_drawdown` | 252 | drawdown | ratio | sụt giảm sâu nhất của chuỗi tài sản `W = Π(1 + r)` tính từ 1 ở đầu cửa sổ: `min(W/max(1, W đã qua) − 1)` |
| `ulcer_index` | 252 | drawdown | ratio | `√(Σ dd²/w)`, `dd = W/max(1, W đã qua) − 1` của chuỗi tài sản `W = Π(1 + r)` tính từ 1 ở đầu cửa sổ |
| `shock_asymmetry` | 252 | volatility | ratio | `(#{r < μ − 2σ} − #{r > μ + 2σ})/w` |

Ngoài thẻ (`EXTRA`, không vào `profile`):

| Đặc tính | Cửa sổ | Nhóm | Đơn vị | Định nghĩa |
|---|---|---|---|---|
| `garman_klass` | 21 | volatility | ratio | `√(max(mean(½ln(H/L)² − (2ln2 − 1)ln(C/O)²), 0)·252)` |
| `rogers_satchell` | 21 | volatility | ratio | `√(max(mean(RS), 0)·252)`, `RS = ln(H/C)ln(H/O) + ln(L/C)ln(L/O)` |

**Percentile (profile)**: `(số giá trị lịch sử < hiện tại + ½·số bằng) / số điểm lịch sử`, so sánh bằng tuyệt đối.
Hai giá trị bằng nhau thật (cùng tập dữ liệu) được tính là hòa.

## 3. Ngưỡng chạm trần

Biên độ 7% không khớp tuyệt đối vì giá trần/sàn được làm tròn theo bước giá. Hai ngưỡng đã chốt bằng golden:

| Nơi dùng | Ngưỡng | Lý do |
|---|---|---|
| `features.limit_hit_ratio`, `floor_hit_ratio` | `|r| ≥ 0.0678` | 36/37 phiên sát biên khớp; lệch duy nhất MWG 11/03/2026 (+6,790%): SSI tính là chạm trần, bản tham chiếu không |
| `risk.limit_hit_ratio` | `|r| ≥ 0.065` | 0 lệch |

## 4. `hurst_rs` — R/S hiệu chỉnh (đã khớp golden)

Trên cửa sổ `w` lợi suất log `ℓ`:

1. Cỡ khối `n = 8, 16, 32, …` (≤ `w`). Với mỗi cỡ: `m = ⌊w/n⌋` khối **xếp sát cuối cửa sổ** (bỏ các lợi suất
   cũ nhất còn thừa, `w − m·n` phiên đầu).
2. Mỗi khối: trừ trung bình của chính khối, cộng dồn, `R = max − min` của chuỗi cộng dồn; `S` = độ lệch chuẩn
   tổng thể (chia `n`) của khối; bỏ khối có `S = 0`. Lấy trung bình `R/S` của các khối cùng cỡ.
3. Kỳ vọng Anis–Lloyd với hệ số Peters: `E[R/S]_n = (n − ½)/n · (nπ/2)^(−½) · Σ_{i=1}^{n−1} √((n − i)/i)`
   (dạng xấp xỉ n lớn của tỷ số Gamma, dùng cho mọi `n`).
4. `H = 0.5 + hệ số góc OLS của [ln(R/S)_n − ln E[R/S]_n] theo ln n`. Cần ≥ 2 cỡ khối, nếu không là `None`.

Khớp mọi điểm ở cả cửa sổ 126 và 252 và trong profile (sai lệch lớn nhất 4,8e-13). Vẫn chưa dùng trong điểm
production (mọi thay đổi điểm cần đo IC và shadow ≥ 30 phiên).

## 5. Độ phủ

Golden: 9 mã × 756 phiên × 2 bảng (`history_card`, `history_default_windows`) + `profile`.

| Phần | Kết quả |
|---|---|
| Lịch sử: 45 cột khác nhau (thẻ 43 + mặc định 36, chung 34) | 44/45 cột khớp mọi điểm (kể cả 2 cột `hurst_rs`); `limit_hit_ratio_252` lệch ở MWG 198 phiên (phiên +6,790% nằm trong cửa sổ 252), các mã khác khớp |
| Profile, 3.096 ô (kể cả `hurst_rs`) | Khớp trừ 3 ô: MWG `limit_hit_ratio` (giá trị và percentile), VHM `volatility_21` percentile (phiên 754 và 755 có cùng 21 lợi suất → SSI tính hòa; bản tham chiếu tính phương sai trượt nên tách được ở chữ số cuối) |

Test: `test_features`, `test_feature_profile`.
