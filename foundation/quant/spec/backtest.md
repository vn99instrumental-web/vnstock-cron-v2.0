# Backtest — biên độ giá, Deflated Sharpe và máy chạy tài khoản tiền mặt VN (`backtest.py`)

> Golden: `backtest.json.gz`, `strategy.json.gz`, `strategy_runs.json.gz` (chụp bổ sung trên đầu vào đóng băng,
> `golden/README.md` §4; ADR-042).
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
| `eval_rule_dsl` (bảng luật, `features`, `allow_short`) | dịch bảng luật (DSL) thành tín hiệu mua/bán từng phiên (§5) |
| `check_rule_dsl_causality` (bảng luật, `cuts`) | kiểm bảng luật không nhìn dữ liệu tương lai: tín hiệu không đổi khi cắt bớt phiên cuối (§5) |
| `sweep` (`tasks`, `metric`, `min_trades`) | chạy nhiều bộ tham số, xếp hạng, Deflated Sharpe của bộ tốt nhất (§6) |
| `walk_forward` (`tasks`, `train_bars`, `test_bars`) | chọn bộ tốt nhất trong mẫu, chấm ngoài mẫu, cuốn chiếu (§6) |
| `run_portfolio` (`assets`, `max_open_positions`) | chạy nhiều mã trên một tài khoản tiền chung (§7) |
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
| Giá mua | mở cửa, **làm tròn lên** bước giá, không trên giá trần | mở cửa, không quy đổi đơn vị |
| Giá bán | mở cửa, **làm tròn xuống** bước giá, không dưới giá sàn (tham chiếu = đóng cửa phiên trước) | mở cửa |
| Khối lượng | `⌊tiền mặt / (giá·(1 + phí)) / 100⌋ × 100` | `⌊tiền mặt / (giá·(1 + phí))⌋` |
| Thuế bán | 0,1% giá trị bán | 0 |
| Thanh toán | tiền bán về tài khoản sau 3 phiên (bán phiên T → dùng được từ T+3); cổ phiếu mua phiên T bán được từ **cuối phiên T+2** | ngay |
| Biên độ | từ chối mua phiên `ceiling_lock`, bán phiên `floor_lock` (*) | không |

- Lệnh bán đến hạn trước T+2: chờ, khớp ở **giá đóng cửa phiên T+2** làm tròn xuống, lý do
  `signal_exit_delayed_by_settlement`. `t2_blocked_sells` đếm **mỗi lần mở/đóng cửa lệnh bán bị từ chối**: tín hiệu
  thấy ở phiên T+1 tính 3 (mở T+1, đóng T+1, mở T+2), ở phiên T+2 tính 1.
- Lệnh mua mà tiền đã về tài khoản không đủ một lô (tiền bán trước đó còn chờ thanh toán): bỏ lệnh, đếm
  `insufficient_cash_entries`. Trong lúc lệnh bán đang chờ T+2, tín hiệu mua (không kèm tín hiệu bán) cũng là một
  lần mua thiếu tiền.
- Còn vị thế cuối kỳ: ghi giao dịch `status = open`, định giá theo giá đóng cửa cuối; `net_pnl` = lãi gộp − phí mua,
  các cột phí bán, thuế, MFE/MAE, `entry_equity`, `holding_days` để trống; `open_unrealized_pnl` = Σ `net_pnl`.
- `max_drawdown_recovery_bars`: số phiên từ đáy của đợt sụt sâu nhất tới phiên đầu tiên equity về lại đỉnh trước
  đó; `None` nếu chưa về.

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

## 5. Bảng luật (DSL) — `eval_rule_dsl`, `check_rule_dsl_causality`

Bảng luật là một dict phẳng: `entry_rules`, `exit_rules` (và `short_entry_rules`, `short_exit_rules` khi
`allow_short`), mỗi luật `{left, op, right[, within_bars]}`, nối bằng `*_logic` = `all` (mặc định), `any` hoặc
`{"vote_at_least": k}`; `session_weekdays` (0 = thứ Hai) giữ lệnh mua ở các thứ đó.

| Thành phần | Định nghĩa |
|---|---|
| toán hạng | số; tên cột (`close`, `volume`… hoặc cột trong `features`); hay `{col | ind | pattern, params, output, input, shift, scale, offset}` |
| `ind` | chỉ báo SSI `ta.compute(ind, **params)`; `output` chọn cột (tên đủ hoặc tiền tố, như `MACDh`, `BBU`); mặc định cột đầu |
| `input` | thay chuỗi chỉ báo đọc (ô `close`, hoặc dict theo ô); chuỗi suy ra có khoảng khởi động thì chỉ báo chạy từ giá trị đầu tiên như phiên đầu |
| `pattern` | mẫu nến SSI `cdl.pattern("CDL_…")`: +100/−100/0 |
| `shift` k | đọc k phiên trước; sau đó `× scale + offset` |
| `gt gte lt lte eq` | so từng phiên; thiếu một vế → sai |
| `cross_above` | phiên trước trái ≤ phải và phiên này trái > phải (`cross_below` ngược lại) |
| `within_bars` w | điều kiện đúng ở bất kỳ phiên nào trong w phiên gần nhất |
| `check_rule_dsl_causality` | đánh giá lại trên `bars[:cut]` ở các điểm cắt 50, 62, 75, 87, 95% số phiên (làm tròn xuống); đạt khi không phiên nào đổi tín hiệu |

`session_hours` cần dữ liệu trong phiên, SSI báo lỗi.

## 6. Quét tham số và walk-forward — `sweep`, `walk_forward`

Mỗi `task` là `{param_id, params, entries/exits | rule_dsl}`; mỗi task chạy bằng `run`.

| Hàm | Định nghĩa |
|---|---|
| dòng của `sweep` | 11 khóa tổng kết của `run` + `sharpe_defined`; Sharpe không xác định ghi 0 và xếp cuối; có lệnh thắng mà không có lệnh lỗ thì `profit_factor` = 99,99 |
| xếp hạng | `metric` giảm dần; dòng dưới `min_trades` lệnh đóng xuống cuối |
| `deflated_sharpe_ratio` | DSR (§3) của lợi suất ngày bộ tốt nhất, N = số task, `trial_sharpe_std` = độ lệch chuẩn mẫu (n − 1) của Sharpe năm các dòng |
| cửa sổ walk-forward | trượt `test_bars` mỗi bước; trong mẫu `train_bars`, ngoài mẫu `test_bars`; tín hiệu cắt theo cửa sổ, không tính lại |
| chọn bộ | Sharpe trong mẫu lớn nhất; cửa sổ không có Sharpe xếp cuối, ghi 0 |
| ngoài mẫu | lợi suất và Sharpe coi vị thế còn mở được bán ở giá đóng cửa cuối, trừ phí và thuế bán |
| `stitched_oos_return_pct` | `Π(1 + oos_i) − 1` |
| `walk_forward_efficiency` | `(TB oos / test_bars) / (TB is / train_bars)` |
| `overfit_warning` | WFE < 0,5 hoặc không xác định (ngưỡng 0,5 là của SSI: golden chỉ có WFE âm và 0,21) |
| `untested_bars` | số phiên cuối không vào cửa sổ ngoài mẫu nào |

Dừng lỗ / chốt lời / giữ tối đa N phiên (`stop_loss_pct`, `take_profit_pct`, `max_holding_bars`) chưa có trong `run`:
task mang các khóa đó báo lỗi `SSI_QUANT_BACKTEST_STOPS_UNSUPPORTED` (đáp án đã chụp để làm sau).

## 7. Danh mục nhiều mã — `run_portfolio`

Mỗi tài sản `{symbol, bars, entries/exits | rule_dsl[, weight][, position_score]}`; luật khớp lệnh như `run`.

| Thành phần | Định nghĩa |
|---|---|
| ngày | hợp các ngày của mọi mã; mỗi mã chỉ khớp ở phiên của nó, giữa chừng định giá ở giá đóng cửa gần nhất |
| khối lượng mua | `weight` × tài sản ở giá đóng cửa phiên trước (mặc định 1/N, hoặc 1/`max_open_positions`); khi các lệnh mua cùng phiên cần nhiều hơn tiền mặt, mọi mục tiêu nhân `tiền mặt / tổng cần`; làm tròn xuống lô 100 |
| `max_open_positions` | lệnh mua xếp theo `position_score` ở phiên tín hiệu (cao trước, thiếu xếp cuối) lấp các chỗ trống |
| T+2 | lệnh bán bị chặn chờ giá đóng cửa T+2; trong lúc chờ, mã được mở vị thế mới nếu có tín hiệu mua mà không có tín hiệu bán |
| thứ tự | lệnh bán xử lý theo tên mã; `trades` = lệnh đóng theo ngày bán rồi tên mã, sau đó lệnh còn mở |
| dòng equity | tổng các mã: `position_qty`, `market_value`, `used_margin`; `close_price` = 0 |

`rebalance` và `rotational` (tỷ trọng mục tiêu không cần tín hiệu, lô FIFO) đã chụp đáp án nhưng chưa làm: báo lỗi
`SSI_QUANT_PORTFOLIO_REBALANCE_PENDING`.

## 8. Độ phủ

| Phần | Kết quả |
|---|---|
| Sự kiện biên 9 mã × 3 hồ sơ (139 sự kiện) | khớp mọi sự kiện và mọi trường (`test_limit_events_and_deflated_sharpe`) |
| DSR 9 mã × 3 bộ thử (1/0; 10/0,5; 100/1,0) | khớp |
| `run`: VNM, HPG, SSI × 4 cấu hình (mặc định, phí 0,15%, frictionless, vốn 1 tỷ) | khớp mọi ô giao dịch, equity, lợi suất ngày, mọi khóa tổng kết (`test_backtest_engine`); tiền thừa sau lệnh mua dồn hết cho phép lệch 1e-6 đồng do triệt tiêu số thực |
| `analyze_trades` | 29/30 khóa; **`avg_exit_efficiency_pct` chưa khớp** — SSI dùng (giá bán − đáy đường đi)/(đỉnh − đáy); chưa tìm ra định nghĩa của bản tham chiếu (`UNMATCHED`) |
| Monte Carlo (iid, block bootstrap) | chỉ tham khảo: phụ thuộc bộ sinh số ngẫu nhiên của bản tham chiếu, không tái lập |
| `run` theo hồ sơ HNX, UPCoM (3 mã × 2) | khớp; `limit_hit_ratio` dùng biên độ của hồ sơ (`strategy.json.gz`) |
| `run` theo luật DSL, 21 lượt chạy của các task quét (`strategy_runs.json.gz`) | khớp mọi ô; bộ đếm T+2 tính mỗi lần mở/đóng cửa bị từ chối; giá khớp kẹp trong biên độ; lệnh còn mở báo P&L sau phí mua |
| `eval_rule_dsl` 19 bảng × 3 mã | 52/57 khớp; 5 bảng của SSI lệch 2 phiên 21–22/09/2026: giá đóng cửa bằng đúng SMA20, bản tham chiếu (tổng trượt) ra lớn hơn 1 ulp nên thấy cắt xuống (**known diff**) |
| `check_rule_dsl_causality` 6 × 3 mã | khớp (cả thông điệp) |
| `sweep` 4 cấu hình × 3 mã (tín hiệu, `min_trades`, `total_return_pct`, tín hiệu + DSL) | khớp mọi dòng và DSR; task SMA 10/50 của HPG dùng tín hiệu chụp (điểm hòa SMA phiên 04/11/2026 do script chụp) |
| `walk_forward` 252/63 × 3 mã, 126/42 VNM | khớp mọi fold |
| `run_portfolio` 6/9 tình huống (đều nhau, 30%, 5 mã, `max_open_positions` 2, DSL, frictionless) | khớp mọi ô giao dịch, equity, lợi suất ngày, tổng kết; tình huống DSL dùng tín hiệu của bản tham chiếu vì điểm hòa SMA ở trên |
| Chưa làm (đã chụp) | `rebalance` tháng, mỗi 21 phiên có ngưỡng, `rotational` top 2; dừng lỗ/chốt lời/giữ N phiên |
| Chưa chụp | bảng phí công ty chứng khoán (dữ liệu nhà cung cấp) |

Chưa dùng trong điểm production.
