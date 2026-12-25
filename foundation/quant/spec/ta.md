# TA — 106 chỉ báo kỹ thuật

Quy ước ký hiệu, họ trung bình (SMA, EMA, RMA, WMA…) và độ lệch chuẩn: xem `00-conventions.md`.
`TP = (H + L + C)/3`, `hl2 = (H + L)/2`, `TR_t = max(H_t − L_t, |H_t − C_{t−1}|, |L_t − C_{t−1}|)`
(phiên đầu không có `TR` theo TA-Lib). `ΔC_t = C_t − C_{t−1}`; `U_t = max(ΔC_t, 0)`, `D_t = max(−ΔC_t, 0)`.

Cột **Nguồn**: chuẩn công khai được dùng làm định nghĩa. Cột **Mức**: định nghĩa phổ biến đến đâu
— A: TA-Lib/chuẩn phổ biến; B: chuẩn công khai, các bản khác nhau nhỏ ở khởi tạo; C: nhiều biến thể
trên thị trường. **Mọi dòng là định nghĩa SSI đã chốt**: code `scripts/ssi_quant/ta.py` theo đúng
bảng này và khớp golden (`golden/…/ta.json.gz`, xem §7); với mức B và C, chi tiết khởi tạo ghi
trong bảng là chi tiết đã được golden xác nhận.
Tham số trong ngoặc là mặc định. Golden chụp mặc định và các biến thể SSI đang dùng
(SMA/EMA 20·50·200, RSI 7·21, ATR/ADX/Bollinger/Williams %R/MFI/CCI/StDev/ROC 20, VWAP tuần·tháng).

## 1. Xu hướng (trend) — 27

| Mã | Tham số | Đầu vào | Công thức | Nguồn | Mức |
|---|---|---|---|---|---|
| `sma` | length 14 | C | `SMA(C, n)` | TA-Lib SMA | A |
| `ema` | length 14 | C | `EMA(C, n)`, khởi tạo SMA | TA-Lib EMA | A |
| `wma` | length 10 | C | `WMA(C, n)` trọng số 1…n | TA-Lib WMA | A |
| `hma` | length 10 | C | `WMA(2·WMA(C, ⌊n/2⌋) − WMA(C, n), ⌊√n⌋)` | Alan Hull | A |
| `smma` | length 7 | C | `RMA(C, n)` | Wilder | A |
| `alma` | length 10, offset 0.85, sigma 6 | C | `Σ w_i·C_{t−n+1+i} / Σ w_i`, `w_i = exp(−(i − m)²/(2s²))`, `m = ⌊offset·(n−1)⌋` (làm tròn xuống), `s = n/sigma`, `i = 0…n−1` | Legoux | B |
| `vwma` | length 20 | C, V | `Σ_n(C·V) / Σ_n V` | chuẩn VWMA | B |
| `adx` | length 14 | H, L, C | `+DM_t = H_t−H_{t−1}` nếu lớn hơn `L_{t−1}−L_t` và > 0, ngược lại 0; `−DM` đối xứng. Làm trơn Wilder (tổng trượt `S_t = S_{t−1} − S_{t−1}/n + X_t`) cho `TR, +DM, −DM`; `±DI = 100·S(±DM)/S(TR)`; `DX = 100·|+DI − −DI|/(+DI + −DI)`; `ADX = RMA(DX, n)`; `ADXR = (ADX_t + ADX_{t−n+1})/2`. Ra: ADX, ADXR, +DI, −DI | Wilder, TA-Lib ADX/ADXR/PLUS_DI/MINUS_DI | A |
| `ichimoku` | tenkan 9, kijun 26, senkou 52 | H, L, C | `tenkan = (max_9 H + min_9 L)/2`; `kijun = (max_26 H + min_26 L)/2`; `spanA = (tenkan + kijun)/2`; `spanB = (max_52 H + min_52 L)/2`; hai span dời tới trước `kijun − 1` phiên; `chikou_t = C_{t+kijun−1}` (dời lùi, phiên cuối để trống). Bảng thứ hai: `kijun − 1` giá trị span chưa hiện (tính ở các phiên cuối) + 1 ô trống, gán cho `kijun` ngày làm việc kế tiếp (thứ Hai–Sáu, không trừ lễ) | Hosoda (bản TradingView) | B |
| `psar` | af0 0.02, af 0.02, max_af 0.2 | H, L, C | SAR Wilder: `SAR_{t+1} = SAR_t + AF·(EP − SAR_t)`; `EP` = đỉnh (xu hướng lên) hoặc đáy (xu hướng xuống) mới nhất; `AF` bắt đầu `af0`, cộng `af` mỗi lần có EP mới, tối đa `max_af`; SAR không vượt đáy (đỉnh) 2 phiên trước; giá cắt SAR thì đảo chiều, SAR = EP cũ, AF về `af0`. Chiều ban đầu theo DM của 2 phiên đầu | Wilder, TA-Lib SAREXT | A |
| `supertrend` | length 10, multiplier 3 | H, L, C | `ATR = RMA(TR, n)` với **`TR_0 = H_0 − L_0`**; dải `hl2 ± m·ATR`; dải dưới chỉ được nâng khi đóng cửa phiên trước nằm trên dải dưới cũ, dải trên chỉ được hạ khi đóng cửa phiên trước nằm dưới dải trên cũ; bắt đầu ở xu hướng **xuống**; đóng cửa vượt dải trên cũ → lên (dùng dải dưới), thủng dải dưới cũ → xuống (dùng dải trên). Ra: giá trị, chiều (+1/−1), dải dài, dải ngắn | TradingView `ta.supertrend` | B |
| `dm` | length 14 | H, L | `+DM_t = H_t − H_{t−1}` nếu lớn hơn `L_{t−1} − L_t` và > 0, ngược lại 0; `−DM` đối xứng; làm trơn Wilder dạng tổng `S_t = S_{t−1} − S_{t−1}/n + DM_t` | TA-Lib PLUS_DM/MINUS_DM | A |
| `linreg` | length 14 | C | Hồi quy OLS `C` theo `x = 0…n−1` trên `n` phiên; giá trị khớp tại `x = n−1`: `a + b·(n−1)` | TA-Lib LINEARREG | A |
| `aroon` | length 14 | H, L | Trên cửa sổ `n+1` phiên: `Up = 100·(n − số phiên từ đỉnh)/n`, `Down = 100·(n − số phiên từ đáy)/n`, `Osc = Up − Down` | TA-Lib AROON/AROONOSC | A |
| `dema` | length 9 | C | `2·E − E(E)`, `E = EMA(C, n)` | Mulloy, TA-Lib DEMA | A |
| `tema` | length 9 | C | `3E − 3E(E) + E(E(E))`, `E = EMA(C, n)` | Mulloy, TA-Lib TEMA | A |
| `kama` | length 10, fast 2, slow 30 | C | `ER = |C_t − C_{t−n}| / Σ_n |ΔC|`; `sc = (ER·(2/(fast+1) − 2/(slow+1)) + 2/(slow+1))²`; `K_t = K_{t−1} + sc·(C_t − K_{t−1})` | Kaufman, TA-Lib KAMA | A |
| `vidya` | length 14 | C | `α = 2/(n+1)`; `k_t = α·|Σ_n U − Σ_n D|/(Σ_n U + Σ_n D)` (0 khi mẫu = 0); `VIDYA_{n−1} = C_{n−1}`; `VIDYA_t = k_t·C_t + (1 − k_t)·VIDYA_{t−1}` từ phiên `n` | Chande (1992) | B |
| `frama` | length 16 | H, L, C | `n` = length làm tròn xuống số chẵn, `h = n/2`. Nửa đầu và nửa sau cửa sổ `n`: `N1 = (max H − min L)/h` (nửa đầu), `N2` tương tự (nửa sau), `N3 = (max H − min L)/n` cả cửa sổ; `D = (ln(N1+N2) − ln N3)/ln 2` (`D = 1` nếu có `N ≤ 0`); `α = exp(−4.6·(D − 1))` kẹp [0.01, 1]; `F_{n−1} = SMA(C, n)`; `F_t = α·C_t + (1 − α)·F_{t−1}` | Ehlers (2005) | C |
| `supersmoother` | length 10 | C | `a = exp(−√2·π/n)`, `c2 = 2a·cos(√2·π/n)`, `c3 = −a²`, `c1 = 1 − c2 − c3`; `S_0 = C_0`, `S_1 = C_1`; `S_t = c1·(C_t + C_{t−1})/2 + c2·S_{t−1} + c3·S_{t−2}` | Ehlers (2013) | C |
| `pmax` | ma 10, atr 10, multiplier 3 | H, L, C | `MA = EMA(C, ma)`, `ATR = RMA(TR, atr)`; dừng dài `MA − m·ATR` chỉ được nâng khi `MA` > dừng dài cũ; dừng ngắn `MA + m·ATR` chỉ được hạ khi `MA` < dừng ngắn cũ; bắt đầu xu hướng **lên**; `MA` cắt lên dừng ngắn cũ → lên, cắt xuống dừng dài cũ → xuống. Ra: giá trị, chiều, dừng dài, dừng ngắn | Ozbilgic PMax | C |
| `fractals` | left 2, right 2, confirm true | H, L | Fractal lên tại phiên `t−right` nếu `H` của nó lớn hơn `left` phiên trước và `right` phiên sau (fractal xuống đối xứng với `L`); `confirm` = chỉ ghi nhận ở phiên `t` (không nhìn trước) | Bill Williams | B |
| `zlema` | length 14 | C | `EMA(C_t + (C_t − C_{t−lag}), n)`, `lag = ⌊(n−1)/2⌋` | Ehlers/Mulloy | C |
| `trima` | length 14 | C | `SMA(SMA(C, ⌈(n+1)/2⌉), ⌊(n+1)/2⌋)` | TA-Lib TRIMA | A |
| `t3` | length 5, vfactor 0.7 | C | 6 EMA lồng `e1…e6`; `c1 = −v³`, `c2 = 3v² + 3v³`, `c3 = −6v² − 3v − 3v³`, `c4 = 1 + 3v + v³ + 3v²`; `T3 = c1·e6 + c2·e5 + c3·e4 + c4·e3` | Tillson, TA-Lib T3 | A |
| `vortex` | length 14 | H, L, C | `VM+ = |H_t − L_{t−1}|`, `VM− = |L_t − H_{t−1}|`; `VI± = Σ_n VM± / Σ_n TR` | Botes & Siepman | B |
| `linreg_slope` | length 14 | C | Hệ số góc `b` của hồi quy OLS `C` theo `x = 0…n−1` trên `n` phiên | TA-Lib LINEARREG_SLOPE | A |
| `linreg_r2` | length 14 | C | `r²` Pearson giữa `C` và `x = 0…n−1` trên `n` phiên | chuẩn thống kê | C |
| `envelopes` | length 14, deviation 0.1 | C | `SMA(C, n)·(1 ± deviation/100)` (deviation tính theo %) | MT5 Envelopes | B |
| `alligator` | jaw 13/8, teeth 8/5, lips 5/3 | H, L | `RMA(hl2, độ dài)` lùi `shift` phiên (giá trị tại `t` = giá trị tính ở `t − shift`, không nhìn trước) | Bill Williams (MT5) | B |

## 2. Động lượng (momentum) — 33

| Mã | Tham số | Đầu vào | Công thức | Nguồn | Mức |
|---|---|---|---|---|---|
| `rsi` | length 14 | C | `RS = RMA(U, n)/RMA(D, n)`; `RSI = 100 − 100/(1 + RS)`; `RMA(D) = 0` → 100 | Wilder, TA-Lib RSI | A |
| `stoch` | k 14, smooth_k 3, d 3 | H, L, C | `%K_raw = 100·(C − min_k L)/(max_k H − min_k L)`; `%K = SMA(%K_raw, smooth_k)`; `%D = SMA(%K, d)` | Lane, TA-Lib STOCH | A |
| `stochrsi` | length 14, rsi_length 14, k 3, d 3 | C | `R = RSI(C, rsi_length)`; `raw = 100·(R − min_length R)/(max_length R − min_length R)`; `K = SMA(raw, k)`; `D = SMA(K, d)` | TradingView Stoch RSI | A |
| `mom` | length 10 | C | `C_t − C_{t−n}` | TA-Lib MOM | A |
| `roc` | length 9 | C | `100·(C_t/C_{t−n} − 1)` | TA-Lib ROC | A |
| `rocr` | length 10 | C | `C_t/C_{t−n}` | TA-Lib ROCR | A |
| `ao` | fast 5, slow 34 | H, L | `SMA(hl2, fast) − SMA(hl2, slow)` | Bill Williams | B |
| `ac` | fast 5, slow 34, signal 5 | H, L | `AO − SMA(AO, signal)` | Bill Williams (MT5) | B |
| `cci` | length 14, c 0.015 | H, L, C | `(TP − SMA(TP, n)) / (c·MD)`, `MD = Σ_n |TP − SMA(TP, n)|/n` | Lambert, TA-Lib CCI | A |
| `willr` | length 14 | H, L, C | `−100·(max_n H − C)/(max_n H − min_n L)` | TA-Lib WILLR | A |
| `tsi` | slow 25, fast 13, signal 13 | C | `TSI = 100·EMA(EMA(ΔC, slow), fast)/EMA(EMA(|ΔC|, slow), fast)`; `signal = EMA(TSI, signal)` | Blau | B |
| `cmo` | length 9 | C | `100·(Σ_n U − Σ_n D)/(Σ_n U + Σ_n D)` (không làm trơn) | Chande | A |
| `uo` | fast 7, medium 14, slow 28 | H, L, C | `BP = C − min(L, C_{t−1})`, `TR' = max(H, C_{t−1}) − min(L, C_{t−1})`; `A_k = Σ_k BP/Σ_k TR'`; `UO = 100·(4A_fast + 2A_medium + A_slow)/7` | Williams, TA-Lib ULTOSC | A |
| `fisher` | length 9, signal 1 | H, L | `pos = (hl2 − min_n hl2)/max(max_n hl2 − min_n hl2, 0.001) − 0.5`; `x_t = 0.66·pos + 0.67·x_{t−1}` (bắt đầu 0), nếu `x > 0.99` → 0.999, nếu `x < −0.99` → −0.999; `F_t = 0.5·(ln((1+x)/(1−x)) + F_{t−1})`; `signal = F` lùi `signal` phiên | Ehlers | C |
| `cg` | length 10 | C | `−Σ_{i=0}^{n−1}(i+1)·C_{t−i} / Σ_{i=0}^{n−1} C_{t−i}` | Ehlers | C |
| `kst` | roc 10/15/20/30 | C | `R_j = SMA(ROC(C, roc_j), s_j)` với `s = 10, 10, 10, 15`; `KST = R1 + 2R2 + 3R3 + 4R4`; `signal = SMA(KST, 9)` | Pring | B |
| `macd` | fast 12, slow 26, signal 9 | C | `MACD = EMA(C, fast) − EMA(C, slow)`; `signal = EMA(MACD, signal)`; `hist = MACD − signal`. TA-Lib bắt đầu cả hai EMA cùng phiên `slow` | Appel, TA-Lib MACD | A |
| `trix` | length 18 | C | `E3 = EMA(EMA(EMA(C, n), n), n)`; `TRIX = 100·(E3_t/E3_{t−1} − 1)` | TA-Lib TRIX | A |
| `ppo` | fast 12, slow 26, signal 9 | C | `PPO = 100·(EMA_fast − EMA_slow)/EMA_slow`; `signal = EMA(PPO, signal)`; `hist` | TA-Lib PPO | A |
| `apo` | fast 12, slow 26 | C | `EMA_fast − EMA_slow` | TA-Lib APO | A |
| `bop` | — | O, H, L, C | `(C − O)/(H − L)` | TA-Lib BOP | A |
| `ibs` | — | H, L, C | `(C − L)/(H − L)`; `H = L` → 0.5 | Internal Bar Strength | C |
| `connors_rsi` | rsi 3, streak 2, rank 100 | C | `(RSI(C, 3) + RSI(streak, 2) + PR)/3`; `streak` = số phiên tăng (dương) hoặc giảm (âm) liên tiếp; `PR` = % trong `rank` phiên trước có `r` nhỏ hơn `r_t` | Connors Research | B |
| `rsmk` | length 90, smooth 3 | C, chỉ số | `RS_t = ln(C_t/B_t)`; `RSMK = EMA(100·(RS_t − RS_{t−length}), smooth)` (EMA khởi tạo SMA) | Katsanos (2020) | C |
| `rrg` | length 10, norm_length 10 | C, chỉ số | `RS = 100·C/B`; `z(X) = (X − SMA(X, m))/σ_pop(X, m)` với `m = norm_length`; `ratio = 100 + 10·z(EMA(RS, length))`; `momentum = 100 + 10·z(EMA(100·(ratio_t/ratio_{t−1} − 1), length))`; góc phần tư: 1 dẫn dắt (ratio ≥ 100, mom ≥ 100), 2 suy yếu (ratio ≥ 100, mom < 100), 3 tụt hậu, 4 cải thiện, 0 chưa xác định | de Kempenaer RRG | C |
| `rs_line` | length 21 | C, chỉ số | `RS = 100·C/B`; `Mansfield = 100·(RS/SMA(RS, length) − 1)` | O'Neil RS Line, Mansfield RS | C |
| `gator` | như alligator | H, L | `trên = |jaw − teeth|`, `dưới = −|teeth − lips|` | Bill Williams (MT5) | B |
| `demarker` | length 14 | H, L | `DeMax = max(H_t − H_{t−1}, 0)`, `DeMin = max(L_{t−1} − L_t, 0)`; `DeM = SMA(DeMax)/(SMA(DeMax) + SMA(DeMin))` | DeMark (MT5) | B |
| `rvi` | length 10 | O, H, L, C | `num = ((C−O) + 2(C−O)_{t−1} + 2(C−O)_{t−2} + (C−O)_{t−3})/6`, `den` tương tự với `(H−L)`; `RVI = SMA(num, n)/SMA(den, n)`; `signal = (RVI + 2RVI_{t−1} + 2RVI_{t−2} + RVI_{t−3})/6` | Ehlers (MT5) | B |
| `bulls_power` | length 13 | H, C | `H − EMA(C, n)` | Elder (MT5) | B |
| `bears_power` | length 13 | L, C | `L − EMA(C, n)` | Elder (MT5) | B |
| `mfi` → xem mục Khối lượng | | | | | |
| `stochrsi` đã ở trên; `cmo` dùng trong `vidya` | | | | | |

## 3. Biến động (volatility) — 17

| Mã | Tham số | Đầu vào | Công thức | Nguồn | Mức |
|---|---|---|---|---|---|
| `true_range` | — | H, L, C | `TR = max(H_t − L_t, |H_t − C_{t−1}|, |L_t − C_{t−1}|)` | TA-Lib TRANGE | A |
| `atr` | length 14 | H, L, C | `RMA(TR, n)`; giá trị đầu = trung bình `TR` của `n` phiên đầu có `TR` | Wilder, TA-Lib ATR | A |
| `natr` | length 14 | H, L, C | `100·ATR/C` | TA-Lib NATR | A |
| `stdev` | length 14 | C | `σ_pop(C, n)` | TA-Lib STDDEV | A |
| `bbands` | length 14, std 2 | C | `mid = SMA(C, n)`; `upper/lower = mid ± k·σ_pop(C, n)`; `bandwidth = (upper − lower)/mid`; `%B = (C − lower)/(upper − lower)` | Bollinger, TA-Lib BBANDS | A |
| `kc` | length 20, scalar 2 | H, L, C | `mid = EMA(C, n)`; `upper/lower = mid ± scalar·EMA(TR, n)` với `TR_0 = H_0 − L_0` | Keltner (bản TradingView) | B |
| `donchian` | upper 20, lower 20 | H, L | `upper = max H`, `lower = min L`, `mid = (upper + lower)/2` | Donchian | A |
| `massi` | fast 9, slow 25 | H, L | `E1 = EMA(H − L, fast)`; `Mass = Σ_slow (E1/EMA(E1, fast))` | Dorsey | B |
| `ui` | length 14 | C | `R_t = 100·(C_t − max_n C)/max_n C`; `UI = √SMA(R², n)` | Peter Martin | C |
| `squeeze` | bb 20/2, kc 20/1.5 | H, L, C | Bollinger `SMA(C, n) ± 2σ_pop`; Keltner **đơn giản** `SMA(C, n) ± kc·SMA(TR, n)`; `ON` = Bollinger nằm hẳn trong Keltner (cả hai biên, ngặt), `OFF` = Bollinger trùm hẳn ra ngoài, `NO` = còn lại; động lượng = giá trị hồi quy tại điểm cuối của `C − (¼(max_n H + min_n L) + ½SMA(C, n))` trên `n` phiên | Carter TTM / LazyBear | C |
| `squeeze_pro` | bb 20/2, kc 20 | H, L, C | Bollinger `SMA(C, n) ± 2σ_pop`; ba Keltner **đơn giản** `SMA(C, n) ± s·SMA(TR, n)` với `s` = 2.0 / 1.5 / 1.0 (rộng, vừa, hẹp); `ON_WIDE/NORMAL/NARROW` = Bollinger nằm hẳn trong Keltner của mức đó; `OFF` = Bollinger trùm hẳn Keltner rộng, `NO` = còn lại; động lượng = giá trị hồi quy tại điểm cuối của `C − (¼(max_n H + min_n L) + ½SMA(C, n))` trên `n` phiên | Carter / LazyBear | C |
| `choppiness` | length 14 | H, L, C | `100·log10(Σ_n TR / (max_n H − min_n L)) / log10(n)` với `TR_0 = H_0 − L_0` | Dreiss | B |
| `dist_ma_atr` | ma 20, atr 14 | H, L, C | `(C − EMA(C, ma))/ATR(atr)` (ATR chuẩn TA-Lib) | — | C |
| `chandelier_exit` | length 22, multiplier 3 | H, L, C | `long = max_n H − m·ATR(n)`; `short = min_n L + m·ATR(n)` | LeBeau | B |
| `adr` | length 14 | H, L, C | `ADR = SMA(H − L, n)`; `ADR% = SMA(100·(H − L)/L, n)` | Minervini | C |
| `bbwp` | length 13, lookback 252 | C | `BBW_t = 2·2·σ_pop(C, n)/SMA(C, n)` (độ rộng Bollinger chia đường giữa); `BBWP_t = 100·#{BBW` của **`lookback` phiên trước `t`** (không gồm `t`) `≤ BBW_t}/lookback`. Hai độ rộng chênh nhau ≤ `1e−12` tương đối tính là **bằng** (cùng một kết quả trên mọi bản Python) | Bollinger Band Width Percentile | C |

## 4. Khối lượng (volume) — 17

| Mã | Tham số | Đầu vào | Công thức | Nguồn | Mức |
|---|---|---|---|---|---|
| `obv` | — | C, V | `OBV_t = OBV_{t−1} + sign(ΔC_t)·V_t`; `OBV_0 = V_0` | TA-Lib OBV | A |
| `ad` | — | H, L, C, V | `MFM = ((C − L) − (H − C))/(H − L)` (0 khi `H = L`); `AD = Σ MFM·V` (cộng dồn) | Chaikin, TA-Lib AD | A |
| `adosc` | fast 3, slow 10 | H, L, C, V | `EMA(AD, fast) − EMA(AD, slow)` | TA-Lib ADOSC | A |
| `cmf` | length 20 | H, L, C, V | `Σ_n(MFM·V)/Σ_n V` | Chaikin | B |
| `mfi` | length 14 | H, L, C, V | `MF = TP·V`; dương khi `TP_t > TP_{t−1}`, âm khi nhỏ hơn; `MFI = 100 − 100/(1 + Σ_n MF⁺/Σ_n MF⁻)` | TA-Lib MFI | A |
| `vwap` | anchor D | H, L, C, V | `Σ(TP·V)/Σ V` cộng dồn từ đầu mỗi kỳ neo (ngày D, tuần W, tháng M). Trên nến ngày với neo D, kết quả = `TP` | Anchored VWAP | B |
| `vp` | width 10 | C, V | Chia `[min C, max C]` thành `width` ô đều nhau; ô gồm biên dưới, ô trên cùng gồm cả `max C`. Mỗi phiên cộng `V` vào ô chứa `C`, tách theo chiều so với đóng cửa phiên trước: tăng / giảm / đứng (phiên đầu = đứng). Ra bảng: chỉ số ô, biên dưới, `C` bình quân trong ô, biên trên, KL tăng, giảm, đứng, tổng | Volume profile | C |
| `pvo` | fast 12, slow 26, signal 9 | V | `100·(EMA(V, fast) − EMA(V, slow))/EMA(V, slow)`; `signal`, `hist` | TA-Lib PPO trên V | A |
| `efi` | length 13 | C, V | `EMA(ΔC·V, n)` | Elder | B |
| `eom` | length 14, divisor 1e8 | H, L, V | `EMV_t = (hl2_t − hl2_{t−1})·(H_t − L_t)/(V_t/divisor)`; `EOM = SMA(EMV, n)` | Arms | B |
| `nvi` | length 1 | C, V | `NVI_0 = 1000`; nếu `V_t < V_{t−1}`: `NVI_t = NVI_{t−1}·C_t/C_{t−length}`, ngược lại giữ nguyên | Fosback | C |
| `pvt` | — | C, V | `PVT_0 = 0`; `PVT_t = PVT_{t−1} + V_t·r_t` | Price-Volume Trend | C |
| `rvol` | length 20 | V | `V/SMA(V, n)` | Relative volume | C |
| `pocket_pivot` | lookback 10 | C, V | Từ phiên `lookback + 1`: 1 nếu `C_t > C_{t−1}` và `V_t >` khối lượng lớn nhất của các phiên giảm (`C_j < C_{j−1}`) trong `lookback` phiên trước (0 nếu không có phiên giảm), ngược lại 0 | Morales & Kacher | C |
| `bw_mfi` | — | H, L, V | `(H − L)/V` | Bill Williams MFI | B |
| `vwma` → mục Xu hướng | | | | | |

## 5. Thống kê (statistics) — 14

| Mã | Tham số | Đầu vào | Công thức | Nguồn | Mức |
|---|---|---|---|---|---|
| `hl2` | — | H, L | `(H + L)/2` | TA-Lib MEDPRICE | A |
| `hlc3` | — | H, L, C | `TP = (H + L + C)/3` | TA-Lib TYPPRICE | A |
| `ohlc4` | — | O, H, L, C | `(O + H + L + C)/4` | TA-Lib AVGPRICE | A |
| `midprice` | length 14 | H, L | `(max_n H + min_n L)/2` | TA-Lib MIDPRICE | A |
| `midpoint` | length 14 | C | `(max_n C + min_n C)/2` | TA-Lib MIDPOINT | A |
| `highest` | length 14 | C | `max_n C` | TA-Lib MAX | A |
| `lowest` | length 14 | C | `min_n C` | TA-Lib MIN | A |
| `variance` | length 30 | C | `σ²_pop(C, n)` | TA-Lib VAR | A |
| `mad` | length 30 | C | `Σ_n |C − SMA(C, n)|/n` | Mean absolute deviation | B |
| `zscore` | length 20 | C | `(C − SMA(C, n))/σ_pop(C, n)` | z-score | B |
| `percent_rank` | length 20 | C | `100·#{i = 1…n : C_{t−i} < C_t}/n` (so sánh nhỏ hơn ngặt) | percentile ngặt | A |
| `increasing` | length 1 | C | 1 nếu `C_t > C_{t−n}`, ngược lại 0 (kể cả `n` phiên đầu) | — | C |
| `decreasing` | length 1 | C | 1 nếu `C_t < C_{t−n}`, ngược lại 0 (kể cả `n` phiên đầu) | — | C |
| `pivots` | method traditional, anchor D | H, L, C | Từ H, L, C của **phiên trước**: `P = (H + L + C)/3`; `R1 = 2P − L`, `S1 = 2P − H`; `R2 = P + (H − L)`, `S2 = P − (H − L)`; `R3 = 2P + (H − 2L)`, `S3 = 2P − (2H − L)`; `R4 = 3P + (H − 3L)`, `S4 = 3P − (3H − L)`. Phiên đầu trống | Pivot Points Standard (TradingView) | C |

## 6. Ghi chú triển khai

- **Đầu vào chuẩn**: bảng nến ngày theo thứ tự thời gian, đúng 5 cột O, H, L, C, V; chỉ số
  tham chiếu (VN-Index) căn theo ngày của mã. Phiên thiếu giá chỉ số → `None` ở chỉ báo cần chỉ số.
- **Khởi động**: số phiên đầu không có giá trị theo từng chỉ báo (ví dụ `sma n` có `n−1` phiên
  `None`). Golden giữ nguyên các `None` này; test so cả vị trí `None`.
- **Đầu ra nhiều cột** (`adx`, `bbands`, `macd`…): tên cột theo golden; thư viện SSI trả dict
  tên cột → chuỗi. Gọi: `ta.compute(name, bars, **params)`; `ta.columns(bars)` chuẩn hóa đầu vào.
- **`TR` phiên đầu**: TA-Lib bỏ trống (`atr`, `adx`, `natr`, `chandelier_exit`, `vortex`, `dist_ma_atr`);
  `supertrend`, `kc`, `choppiness` dùng `TR_0 = H_0 − L_0`. Tham số `first=True` của `ta.true_range`.
- **Khác biệt production cần biết**: code SSI đang chấm điểm (`scripts/ssi_raw_features.py`) có
  ATR/ADX khởi tạo `TR_0 = H_0 − L_0` và EMA khởi tạo bằng giá đầu (`00-conventions.md` §3), khác
  chuẩn TA-Lib ở trên. Thư viện hỗ trợ cả hai (`ema(..., seed="first")`). Đổi điểm production sang
  chuẩn = một thay đổi scorer → shadow ≥ 30 phiên.

## 7. Độ phủ

Golden: 106/106 chỉ báo, 125 biến thể (mặc định + biến thể SSI dùng) × 9 mã (VNM, HPG, FPT, MWG,
ACB, SSI, BVH, VHM, SJS) × 756 phiên. So khớp: `tests/test_ssi_quant_parity.py`
(`test_technical_indicators`), sai số tương đối `1e−9`, so cả vị trí `None`.

| Kết quả | Số biến thể | Ghi chú |
|---|---|---|
| Khớp mọi điểm, mọi mã | 124 | — |
| Lệch 1 điểm ở 2 mã | 1 (`bbwp` mặc định) | VNM phiên 411, BVH phiên 605: hai độ rộng Bollinger bằng nhau đến ~1e−16; bản tham chiếu xếp hạng theo chênh lệch dấu phẩy động, SSI coi là bằng (quy tắc dung sai ở trên). Ghi trong `KNOWN_DIFFERENCES` của test; test báo lỗi nếu chênh lệch này biến mất hoặc thêm điểm |
