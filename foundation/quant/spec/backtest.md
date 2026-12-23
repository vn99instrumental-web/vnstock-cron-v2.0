# Backtest — biên độ giá, Deflated Sharpe và máy chạy tài khoản tiền mặt VN (`backtest.py`)

> Golden: `backtest.json.gz` (chụp bổ sung trên đầu vào đóng băng, `golden/README.md` §4).
> Đơn vị: giá nến SSI là nghìn đồng; mọi phép tính tiền dùng đồng.

## 0. Danh mục hàm

| Hàm | Định nghĩa |
|---|---|
| `price_scale` (`price_unit`) | hệ số quy giá nến về đồng: 1.000 hoặc 1 (§1) |
| `tick_size` (giá, `profile`) | bước giá tại một mức giá đồng theo hồ sơ sàn (§2) |
| `price_band` (tham chiếu, `profile`) | cặp (sàn, trần) đã làm tròn theo bước giá (§2) |
| `limit_events` (`profile`) | các phiên khóa hoặc đóng cửa ở trần/sàn (§2) |
| `deflated_sharpe_ratio` (`num_trials`, `trial_sharpe_std`) | xác suất Sharpe thật > 0 sau khi trừ ảnh hưởng của số lần thử (§3) |
| `run` (`entries`, `exits`, `execution`, `profile`) | chạy chiến lược một mã trên tài khoản tiền mặt VN: giao dịch, equity, tổng kết (§4) |
| `analyze_trades` (kết quả `run`) | pháp y danh sách giao dịch: HPR, MFE/MAE, theo tháng/thứ, kiểm định chuỗi (§4) |
| `PROFILES` | hồ sơ sàn `vn_hose`, `vn_hnx`, `vn_upcom`: biên độ và bước giá (§2) |
| `EXECUTION` | bộ luật khớp lệnh `vn_realistic`, `frictionless` (§4) |

## 1. Đơn vị giá — `price_scale`

`auto`: nhân 1.000 khi **trung vị** giá đóng cửa < 1.000 (bản tham chiếu nêu trung vị trong cảnh báo; ngưỡng 1.000
là của dự án, golden không có chuỗi nào gần ngưỡng). `thousand` luôn nhân 1.000, `native` giữ nguyên.

## 2. Bước giá và biên độ

| Hồ sơ | Biên độ ngày | Bước giá (đồng) |
|---|---|---|
| `vn_hose` | ±7% | 10 khi giá < 10.000; 50 khi < 50.000; 100 từ 50.000 |
| `vn_hnx` | ±10% | 100 |
| `vn_upcom` | ±15% | 100 |

Giá tham chiếu = đóng cửa phiên trước. Sàn = tham chiếu·(1 − biên độ) **làm tròn lên** bước giá; trần =
tham chiếu·(1 + biên độ) **làm tròn xuống** (bước giá tính tại chính mức sàn/trần).

**Sự kiện chạm biên — `limit_events`.** Nến điều chỉnh không nằm đúng lưới bước giá, nên "ở mức trần/sàn"
nghĩa là cách mức đó không quá **nửa bước giá**. Thứ tự xét: `floor_lock` (giá cao nhất ở sàn), `ceiling_lock`
(giá thấp nhất ở trần), `closed_at_floor`, `closed_at_ceiling` (theo giá đóng cửa). Mỗi sự kiện:
`bar_index, date, kind, limit_price, reference_price, volume`.

## 3. Deflated Sharpe Ratio (Bailey & López de Prado 2014)

Trên lợi suất từng kỳ `r` (T kỳ): `SR = mean/σ` (σ mẫu), `G1` độ lệch mẫu có hiệu chỉnh, `G2` độ nhọn dư mẫu có
hiệu chỉnh. Ngưỡng do thử nhiều lần: `SR₀ = σ_SR·[(1 − γ)·Φ⁻¹(1 − 1/N) + γ·Φ⁻¹(1 − 1/(N·e))]`,
`σ_SR = trial_sharpe_std/√periods_per_year`, `γ` hằng số Euler; `SR₀ = 0` khi `N = 1`.
`DSR = Φ((SR − SR₀)·√(T − 1) / √(1 − G1·SR + (G2 + 2)/4·SR²))`.

## 4. Máy chạy — `run(bars, entries, exits, …)`

Một mã, chỉ mua (long), dồn toàn bộ tiền; tín hiệu tính trên giá đóng cửa phiên `t`, lệnh đặt ở **giá mở cửa
phiên `t+1`**. Mặc định: vốn 100 triệu, phí 0,15% mỗi chiều.

| Luật | `vn_realistic` (mặc định) | `frictionless` |
|---|---|---|
| Giá mua | mở cửa, **làm tròn lên** bước giá | mở cửa, không quy đổi đơn vị |
| Giá bán | mở cửa, **làm tròn xuống** bước giá | mở cửa |
| Khối lượng | `⌊tiền mặt / (giá·(1 + phí)) / 100⌋ × 100` | `⌊tiền mặt / (giá·(1 + phí))⌋` |
| Thuế bán | 0,1% giá trị bán | 0 |
| Thanh toán | tiền bán về tài khoản sau 3 phiên (bán phiên T → dùng được từ T+3); cổ phiếu mua phiên T bán được từ **cuối phiên T+2** | ngay |
| Biên độ | từ chối mua phiên `ceiling_lock`, bán phiên `floor_lock` (*) | không |

- Lệnh bán đến hạn trước T+2: chờ, khớp ở **giá đóng cửa phiên T+2** làm tròn xuống, lý do
  `signal_exit_delayed_by_settlement`, đếm `t2_blocked_sells`.
- Lệnh mua mà tiền đã về tài khoản không đủ một lô (tiền bán trước đó còn chờ thanh toán): bỏ lệnh, đếm
  `insufficient_cash_entries`.
- Còn vị thế cuối kỳ: ghi giao dịch `status = open`, định giá theo giá đóng cửa cuối (*).

(*) Golden không có trường hợp nào để kiểm; đây là luật của dự án.

**Giao dịch:** `gross_pnl = (giá bán − giá mua)·KL`; `net_pnl = gross − phí mua − phí bán − thuế`;
`return_pct = net / (giá mua·KL + phí mua)`; `holding_bars`, `holding_days` (lịch); `mfe_pct`/`mae_pct` từ giá cao/
thấp nhất của **các phiên từ phiên mua tới phiên trước phiên bán, cộng giá mua và giá bán**; `entry_equity` =
tiền mặt + tiền chờ về trước khi mua.

**Equity mỗi phiên:** tiền mặt, tiền chờ về, KL, KL chưa về (phiên T..T+2), giá đóng cửa (đồng), giá trị thị trường,
`total_equity`, `intrabar_worst_equity` (định giá theo giá thấp nhất), `drawdown_pct` so với đỉnh `total_equity` tới
nay, `used_margin` = giá vốn vị thế, `margin_level_pct = equity/used_margin × 100`, `deposit_load_pct = used_margin/equity × 100`.
`daily_returns` = biến động `total_equity` (phiên đầu 0).

**Tổng kết (68 khóa):** lợi nhuận, CAGR `= (cuối/đầu)^(252/số phiên) − 1`, biến động năm, Sharpe, Sortino, Omega,
Ulcer và `quant_risk_metrics` (21 thước đo) đều lấy từ `risk.py` trên `daily_returns`; max drawdown theo
`total_equity` và theo giá thấp nhất trong phiên; thời gian chìm dài nhất; max run-up (so với đáy tới nay);
Calmar `= CAGR/|maxDD|`; recovery `= tổng lợi nhuận/|maxDD|`; buy & hold `= đóng cửa cuối/đầu − 1`;
exposure `= số phiên có vị thế / tổng phiên`; số lệnh thắng (`net > 0`)/thua; profit factor, payoff, expectancy,
lớn nhất; **SQN = √N·mean/σ của `return_pct`** (không phải tiền); chuỗi thắng/thua dài nhất; trung bình
MFE/MAE và số phiên nắm giữ; tổng phí, thuế; các bộ đếm ở trên. Các khóa ký quỹ, phái sinh, cổ tức, dừng lỗ
cố định 0/`None` (tài khoản tiền mặt, máy chạy không mô hình hóa). `warnings`: mã cảnh báo của dự án khi có quy
đổi nghìn đồng (khác văn bản bản tham chiếu; test chỉ so số lượng).

**Pháp y giao dịch — `analyze_trades(result)`:** AHPR/GHPR của `1 + net/entry_equity`; MFE/MAE trung bình theo
thắng/thua; theo tháng (`T1…T12`) và thứ (`T2…CN`) của **ngày mua**; thời gian nắm giữ (đếm, min, max, trung bình,
trung vị theo phiên và ngày) cho tất cả/thắng/thua; `lr_correlation`, `lr_std_error` của hồi quy **equity từng phiên**
theo số thứ tự phiên (sai số chia `n − 2`); tương quan lợi nhuận với MFE, MAE; `z_score` kiểm định chuỗi
(Wald–Wolfowitz) trên dãy thắng/thua, độ tin cậy `2Φ(|z|) − 1`.

## 5. Độ phủ

| Phần | Kết quả |
|---|---|
| Sự kiện biên 9 mã × 3 hồ sơ (139 sự kiện) | khớp mọi sự kiện và mọi trường (`test_limit_events_and_deflated_sharpe`) |
| DSR 9 mã × 3 bộ thử (1/0; 10/0,5; 100/1,0) | khớp |
| `run`: VNM, HPG, SSI × 4 cấu hình (mặc định, phí 0,15%, frictionless, vốn 1 tỷ) | khớp mọi ô giao dịch, equity, lợi suất ngày, mọi khóa tổng kết (`test_backtest_engine`); tiền thừa sau lệnh mua dồn hết cho phép lệch 1e-6 đồng do triệt tiêu số thực |
| `analyze_trades` | 29/30 khóa; **`avg_exit_efficiency_pct` chưa khớp** — SSI dùng (giá bán − đáy đường đi)/(đỉnh − đáy); chưa tìm ra định nghĩa của bản tham chiếu (`UNMATCHED`) |
| Monte Carlo (iid, block bootstrap) | chỉ tham khảo: phụ thuộc bộ sinh số ngẫu nhiên của bản tham chiếu, không tái lập |
| Chưa chụp | bảng phí công ty chứng khoán (dữ liệu nhà cung cấp), DSL chiến lược, quét tham số, walk-forward |

Chưa dùng trong điểm production.
