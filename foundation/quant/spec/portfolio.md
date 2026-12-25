# Portfolio — danh mục, đo lường hiệu suất, định giá (`portfolio.py`)

> Golden: `portfolio.json.gz`, 47 đáp án trên 9 mã (VNM, HPG, FPT, MWG, ACB, SSI, BVH, VHM, SJS), 252 lợi suất đơn
> gần nhất có đủ 9 mã (2025-12-16 → 2026-12-22), chụp bổ sung trên đầu vào đóng băng.
> Quy ước: vector theo đúng thứ tự mã, ma trận là danh sách dòng, `returns` là một danh sách lợi suất cho mỗi mã.
> Hiệp phương sai **theo năm** (× 252).

## 1. Hiệp phương sai — `covariance(returns, method)`

| Hàm | Định nghĩa |
|---|---|
| `covariance` (`method`) | ma trận hiệp phương sai theo năm của lợi suất các mã, ba cách ước lượng ở bảng dưới |
| `correlation_matrix` | tương quan Pearson từng cặp mã (phụ trợ, đầu vào của `crisis_covariance`) |
| `crisis_covariance` (`cov`, `corr`) | giữ biến động từng mã của `cov`, thay ma trận tương quan bằng `corr` |

| `method` | Định nghĩa |
|---|---|
| `sample` | hiệp phương sai mẫu (chia `T − 1`) |
| `ewma` (λ = 0,94) | `Σ λ^(T−1−t)·r_t·r_tᵀ / Σ λ^(T−1−t)` trên lợi suất **thô** (không trừ trung bình) |
| `ledoit_wolf` | hiệp phương sai (chia `T`, đã trừ trung bình) co về `μ·I`, `μ` = phương sai trung bình; cường độ co Ledoit–Wolf (2004) |

Golden của `crisis_covariance` dùng tương quan 60 phiên cuối.

## 2. Tối ưu danh mục (chỉ mua, tổng tỷ trọng = 1)

Giải **chính xác** bằng phương pháp tập ràng buộc hoạt động (primal active set) cho bài toán bậc hai
`min ½wᵀΣw` với ràng buộc đẳng thức và `w ≥ 0`, không dùng sai số dừng của bộ giải số.

| Hàm | Bài toán |
|---|---|
| `min_variance` | phương sai nhỏ nhất |
| `efficient_return(μ, Σ, mục tiêu)` | phương sai nhỏ nhất với lợi nhuận kỳ vọng **đúng bằng** mục tiêu (đẳng thức; golden đặt mục tiêu dưới lợi nhuận của danh mục phương sai nhỏ nhất) |
| `efficient_risk(μ, Σ, σ mục tiêu)` | lợi nhuận lớn nhất với biến động ≤ mục tiêu: chia đôi theo lợi nhuận trên biên hiệu quả |
| `max_sharpe(μ, Σ, rf)` | danh mục tiếp tuyến: `min yᵀΣy` với `(μ − rf)ᵀy = 1`, `y ≥ 0`, rồi `w = y/Σy` |
| `frontier(μ, Σ, points)` | các mức lợi nhuận cách đều từ danh mục phương sai nhỏ nhất tới mã có lợi nhuận cao nhất |
| `risk_parity(Σ)` | đóng góp rủi ro bằng nhau: hạ tọa độ tuần tự trên `½yᵀΣy − Σ bᵢ ln yᵢ` (nghiệm duy nhất), `w = y/Σy` |
| `black_litterman` | He–Litterman, τ = 0,05: `π = δΣw`, `Ω = diag(τ·PΣPᵀ)`, `M = [(τΣ)⁻¹ + PᵀΩ⁻¹P]⁻¹`, hậu nghiệm `M[(τΣ)⁻¹π + PᵀΩ⁻¹Q]`, hiệp phương sai hậu nghiệm `Σ + M`, tỷ trọng không ràng buộc `(δΣ_hậu)⁻¹μ_hậu` |

## 3. Rủi ro của một bộ tỷ trọng

| Hàm | Định nghĩa |
|---|---|
| `risk_contribution` | biên `(Σw)ᵢ/σ`, thành phần `wᵢ·biên`, tỷ lệ `thành phần/σ` |
| `parametric_var` | phần chia VaR chuẩn theo tỷ lệ giá trị danh mục, cùng kỳ với Σ: biên `z·(Σw)ᵢ/σ`, thành phần `wᵢ·biên` (tham số `value` của bản tham chiếu không đổi hai cột này) |
| `ex_ante_tracking_error` | `√((w − b)ᵀΣ(w − b))` |
| `concentration` | HHI, `1/HHI`, tỷ trọng lớn nhất, tổng 5 tỷ trọng lớn nhất |
| `diversification_ratio_cfa` | biến động danh mục tỷ trọng đều ÷ biến động trung bình từng mã (cách đọc CFA) |
| `stress` | từng mã `wᵢ·cú sốcᵢ`; cả danh mục `Σ wᵢ·cú sốcᵢ` |
| `taa_contribution` | từng mã `(wᵢ − bᵢ)·rᵢ` |
| `scenario_replay` | lợi nhuận tích lũy của danh mục mua-và-giữ qua một đoạn lịch sử |
| `contribution` | tỷ trọng đầu kỳ × lợi suất, từng kỳ từng mã |
| `risk_decomposition` | mô hình một chỉ số: β, phương sai tổng, hệ thống `β²σ²_m`, riêng, tỷ phần hệ thống |
| `capital_allocation` | cho vay phi rủi ro khi tỷ lệ ≤ 100%; phần vay thêm chịu lãi `borrow_rate` |
| `lot_round` | làm tròn từng mã tới lô 100 gần nhất; nếu vượt vốn, bớt một lô ở mã bị làm tròn lên nhiều nhất, lặp lại (khớp golden; quy tắc hòa là cách đọc của dự án) |
| `liquidity_days` | `w·vốn / (giá·KL bình quân·tỷ lệ tham gia)` |

## 4. Đo lường lợi nhuận

| Hàm | Định nghĩa |
|---|---|
| `annualize(r, days)` | `(1 + r)^(365/days) − 1` |
| `hpr` | `(cuối − đầu + cổ tức)/đầu`, tách lãi vốn và tỷ suất cổ tức |
| `irr` | nghiệm NPV = 0 theo kỳ (chia đôi), kèm quy năm |
| `mwr` | XIRR: nghiệm `Σ CF/(1 + r)^(ngày/365) = 0` |
| `twr` | NAV cuối/đầu − 1; quy năm chỉ khi ≥ 365 ngày |
| `fund_investor` | nhà đầu tư quỹ mua/bán chứng chỉ ở NAV phiên đầu tiên từ ngày lệnh: phí mua trừ vào tiền; bán FIFO, mỗi lô chịu bậc phí theo thời gian giữ và thuế bán trừ khi giữ ≥ `tax_exempt_years`·365 ngày; phần còn lại thanh lý ở NAV ngày định giá; `mwr` = XIRR của dòng tiền (ADR-042) |
| `nav_return` | lợi nhuận tổng = giá + cổ tức từng kỳ |
| `fund_report` | 12 tháng gần nhất (mốc = cùng ngày năm trước, NAV phiên gần nhất trước đó) và từ đầu; lợi nhuận bình quân năm quy năm theo ngày lịch khi > 365 ngày |
| `net_return_chain` | gộp → trừ phí → đòn bẩy `(net − d·lãi vay)/(1 − d)` → sau thuế → thực `(1 + r)/(1 + lạm phát) − 1` |
| `mean_return` | trung bình cộng, nhân, điều hòa |
| `portfolio_returns` | mua-và-giữ trôi tỷ trọng; `rebalance="M"` đưa về tỷ trọng mục tiêu ở phiên đầu mỗi tháng; vòng quay một chiều `½Σ|mục tiêu − trôi|`; chi phí = vòng quay × `cost` (golden dùng cost 0 nên phần chi phí chưa được kiểm) |

## 5. Định giá

| Hàm | Định nghĩa |
|---|---|
| `ddm` | cổ tức tăng theo từng giai đoạn rồi tăng đều `g` mãi mãi; giá trị cuối kỳ Gordon chiết khấu về |
| `fcff` | PV dòng tiền + giá trị cuối kỳ `CF_T(1 + g)/(r − g)`; vốn chủ = EV − nợ + tiền; trên mỗi cổ phiếu |
| `residual_income` | `RIₜ = (ROEₜ − r)·BVₜ₋₁`, `BVₜ = BVₜ₋₁(1 + ROEₜ(1 − payout))`; sau năm cuối RI giảm theo `ω`: cuối kỳ `RI_T·ω/(1 + r − ω)` |
| `sum_of_parts` | `Σ giá trị·tỷ lệ sở hữu − nợ ròng − chi phí holding`, trừ chiết khấu holding |
| `implied_return` | Gordon đảo: `D₀(1 + g)/P + g` |
| `implied_growth` | Gordon đảo: `(rP − D₀)/(P + D₀)` |
| `justified_pe` | forward `payout/(r − g)`; trailing nhân thêm `(1 + g)` |
| `pe_implied` | lợi nhuận yêu cầu ngầm định từ P/E forward: `payout/PE + g` |

## 6. Độ phủ

47/47 đáp án khớp (`test_portfolio_and_valuation`, sai lệch tối ưu ~1e-13 vì giải chính xác). `fund_investor`: 4/4 tình huống khớp (`strategy.json.gz`, `test_ssi_quant_strategy_parity`). Chưa dùng trong điểm
production.
