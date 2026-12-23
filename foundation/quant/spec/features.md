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
| `trend_r2` | 63 | trend | ratio | `r²` của hồi quy trên |
| `autocorrelation` | 252 | trend | ratio | tương quan Pearson giữa `r_t` và `r_{t−1}` (`w − 1` cặp trong cửa sổ `w` lợi suất) |
| `variance_ratio` | 252 | trend | times | Lo–MacKinlay `VR(5)` trên `ℓ`: tổng chồng lấn 5 phiên, `Σ(S − 5μ)²/m / σ²(ℓ)`, `m = q(n−q+1)(1 − q/n)` |
| `hurst_rs` | 126, 252 | trend | ratio | **định nghĩa SSI, chưa khớp bản tham chiếu** (§4) |
| `avg_traded_value` | 21, 63 | liquidity | vnd | trung bình `value` |
| `amihud` | 252 | liquidity | per_bn_vnd | trung bình `|r_t|/value_t · 1e9` (biến động giá trên mỗi tỷ đồng giao dịch) |
| `zero_return_ratio` | 252 | liquidity | ratio | tỷ lệ phiên `r = 0` |
| `zero_volume_ratio` | 252 | liquidity | ratio | tỷ lệ phiên khối lượng 0 |
| `limit_hit_ratio` | 252 | liquidity | ratio | tỷ lệ phiên `|r| ≥ 0.07 − 0.0022` (chạm trần/sàn, biên độ HOSE 7%) |
| `floor_hit_ratio` | 252 | liquidity | ratio | tỷ lệ phiên `r ≤ −(0.07 − 0.0022)` |
| `beta` | 252 | market | times | `cov(r, m)/var(m)` |
| `down_beta`, `up_beta` | 252 | market | times | beta chỉ trên các phiên `m < 0` (hoặc `m > 0`); cần ≥ 3 phiên |
| `correlation` | 252 | market | ratio | Pearson `r`, `m` |
| `idiosyncratic_volatility` | 252 | market | ratio | độ lệch chuẩn phần dư của `r = α + βm` (chia `n − 2`), × √252 |
| `relative_return` | 63, 252 | market | ratio | `(C_t/C_{t−w} − 1) − (B_t/B_{t−w} − 1)` |
| `up_capture`, `down_capture` | 252 | market | times | trên các phiên chỉ số tăng (giảm): lợi suất năm hóa kép của mã / của chỉ số, `Π(1+x)^(252/k) − 1` |
| `max_drawdown` | 252 | drawdown | ratio | sụt giảm sâu nhất của chuỗi tài sản `W = Π(1 + r)` tính từ 1 ở đầu cửa sổ: `min(W/max(1, W đã qua) − 1)` |
| `ulcer_index` | 252 | drawdown | ratio | `√(Σ dd²/w)` với `dd` theo chuỗi tài sản như trên |
| `shock_asymmetry` | 252 | volatility | ratio | `(#{r < μ − 2σ} − #{r > μ + 2σ})/w` |

Ngoài thẻ: `garman_klass` (21) `√(max(mean(½ln(H/L)² − (2ln2 − 1)ln(C/O)²), 0)·252)`;
`rogers_satchell` (21) `√(max(mean(RS), 0)·252)`.

**Percentile (profile)**: `(số giá trị lịch sử < hiện tại + ½·số bằng) / số điểm lịch sử`, so sánh bằng tuyệt đối.
Hai giá trị bằng nhau thật (cùng tập dữ liệu) được tính là hòa.

## 3. Ngưỡng chạm trần

Biên độ 7% không khớp tuyệt đối vì giá trần/sàn được làm tròn theo bước giá. Hai ngưỡng đã chốt bằng golden:

| Nơi dùng | Ngưỡng | Lý do |
|---|---|---|
| `features.limit_hit_ratio`, `floor_hit_ratio` | `|r| ≥ 0.0678` | 36/37 phiên sát biên khớp; lệch duy nhất MWG 11/03/2026 (+6,790%): SSI tính là chạm trần, bản tham chiếu không |
| `risk.limit_hit_ratio` | `|r| ≥ 0.065` | 0 lệch |

## 4. `hurst_rs` — định nghĩa SSI, chưa khớp

Anis–Lloyd có hiệu chỉnh Peters: chia cửa sổ `ℓ` thành các khối 8, 16, 32, … phiên tính từ **đầu** cửa sổ;
mỗi khối `R/S = (max − min của tổng lệch tích lũy)/σ_tổng thể`; lấy trung bình R/S theo cỡ khối;
`H = 0.5 + hệ số góc của ln(R/S) − ln E[R/S]` theo `ln(cỡ khối)`.
Bản tham chiếu cho kết quả khác (11.340 điểm ở cửa sổ 126, 4.536 ở 252); chưa tìm ra cách chia khối của nó.
Không dùng `hurst_rs` trong điểm cho tới khi có quyết định riêng; test bỏ qua đặc tính này (`UNMATCHED`).

## 5. Độ phủ

Golden: 9 mã × 756 phiên × 2 bảng (`history_card`, `history_default_windows`) + `profile`.

| Phần | Kết quả |
|---|---|
| Lịch sử: 45 cột khác nhau (thẻ 43 + mặc định 36, chung 34); bỏ 2 cột `hurst_rs` còn 43 | 42 cột khớp mọi điểm; `limit_hit_ratio_252` lệch ở MWG 198 phiên (phiên +6,790% nằm trong cửa sổ 252), các mã khác khớp |
| Profile, 2.952 ô | Khớp trừ 3 ô: MWG `limit_hit_ratio` (giá trị và percentile), VHM `volatility_21` percentile (phiên 754 và 755 có cùng 21 lợi suất → SSI tính hòa; bản tham chiếu tính phương sai trượt nên tách được ở chữ số cuối) |

Test: `test_features`, `test_feature_profile`.
