# FA — 114 tỷ số tài chính theo 4 mẫu báo cáo

Code: `scripts/ssi_quant/fa.py`. Mã dòng báo cáo (`BS_…`, `IS_…`, `CF_…`): `fhsc_fields.md`.
Quy ước chung (kỳ, đơn vị, lý do): `00-conventions.md` §6–§8.

## 1. Cách dùng

```python
from scripts.ssi_quant import fa
book = fa.Book.from_rows("dn", quarterly=rows_q, annual=rows_y, closes=[(date, close)], price_unit=1000.0, shares=n)
value, reason = fa.evaluate(book, "RT_PRT_ROE", "2026-Q3", frequency="quarter", profile="vn")
table = fa.ratios(book, frequency="year", profile="cfa")   # bảng dài: period, id, value, unit, reason
```

- `rows_q`, `rows_y`: dòng dài `{period, id, value}` (từ `fhsc_fields.expand`). Bảng cân đối năm =
  số cuối quý 4 (`fhsc_fields.year_end_balances`).
- `closes`: giá đóng cửa theo ngày; `price_unit = 1000` khi giá tính bằng nghìn đồng.
- `shares`: số cổ phiếu niêm yết hiện tại (SSI không có lịch sử). `book.shares_since` (tùy chọn):
  ngày đầu tiên được dùng số cổ phiếu này; trước ngày đó các tỷ số thị trường trả `MISSING_MARKET`.

## 2. Toán tử

| Toán tử | Nghĩa |
|---|---|
| `L(code)` | Số dư cuối kỳ (bảng cân đối), hoặc số phát sinh trong kỳ (KQKD, LCTT) khi nằm trong `ttm`/`single` |
| `ttm(x)` | Tần suất quý: tổng 4 quý đến kỳ đang xét; **quý 4 có số năm thì đọc số năm**. Tần suất năm: số của năm |
| `single(x)` | Số của riêng kỳ đó |
| `mean_points(x)` | Bình quân số dư cuối kỳ: quý `vn` 4 điểm (kỳ này + 3 quý trước), quý `cfa` 5 điểm; năm: đầu năm và cuối năm |
| `year_ago(x)`, `prior(x)` | Cùng biểu thức ở cùng kỳ năm trước; ở kỳ liền trước |
| `mean_years(x, n)` | Bình quân `x` ở kỳ này và `n − 1` năm trước |
| `opt(x)` | 0 khi doanh nghiệp không báo dòng đó (chỉ nuốt `MISSING_INPUT`) |
| `mag(x)` | `|x|`. **Áp lên tổng**: `mag(ttm(x)) = |Σ 4 quý|`, không phải `Σ |quý|` — một quý có thể ghi đảo dấu (hoàn nhập), lấy trị tuyệt đối từng quý sẽ sai |
| `ratio(a, b)` | `a/b`; `b = 0` → `ZERO_DENOMINATOR` |
| `clip(x, lo, hi)`, `positive(x)`, `non_negative(x)` | Chặn; 1 nếu `x > 0` / `x ≥ 0`, ngược lại 0 |
| `per_frequency(năm, quý)` | Công thức khác nhau theo tần suất |
| `by_template(dn=…, tctd=…, default=…)` | Công thức khác nhau theo mẫu báo cáo |

**Quý 4 thiếu**: số dư = số cuối năm; số phát sinh = năm − (Q1 + Q2 + Q3). Kỳ cần đến mà không có trong
dữ liệu → `INSUFFICIENT_HISTORY` (kỳ **cũ nhất** được kiểm trước).

## 3. Hồ sơ (profile)

| | `vn` (mặc định) | `cfa` |
|---|---|---|
| Ngày/năm | 365 | 365 |
| Bình quân quý | 4 điểm | 5 điểm |
| Ngày định giá | cuối kỳ **kế tiếp** + 14 ngày (lúc báo cáo đã công bố). Kỳ năm `Y` → 14/04/`Y+1` | cuối kỳ |
| ROE ngân hàng | xem §5 | `ttm(NP)/mean_points(PARENT_EQUITY)` cho mọi mẫu |
| ROA | xem §5 | `ttm(NPAT)/mean_points(TA)` |
| Số ngày tồn kho, vòng quay tồn kho | tồn kho **gộp** (trước dự phòng) | tồn kho **thuần** |
| Thanh toán nhanh | năm: `(tiền + phải thu ngắn hạn)/nợ ngắn hạn`; quý: `(TS ngắn hạn − tồn kho)/nợ ngắn hạn` | `(tiền + ĐTTC ngắn hạn + phải thu ngắn hạn)/nợ ngắn hạn` |
| Tiền mặt | `tiền/nợ ngắn hạn` | `(tiền + ĐTTC ngắn hạn)/nợ ngắn hạn` |

**Giá trị thị trường** (`MARKET_CAP = giá đóng cửa × số cổ phiếu`):
1. Ngày định giá theo hồ sơ. Giá = phiên cuối cùng **vào hoặc trước** ngày đó.
2. Ngày định giá chưa tới (sau phiên cuối có dữ liệu): **chỉ kỳ mới nhất** dùng giá phiên cuối;
   kỳ khác → `MISSING_MARKET`.
3. Trước `shares_since` → `MISSING_MARKET` (số cổ phiếu hiện tại không đại diện cho quá khứ xa).
4. `SHARES` chỉ có khi `MARKET_CAP` có (cùng điều kiện).

## 4. Khối dựng

| Tên | Định nghĩa |
|---|---|
| `NP` | `IS_NET_PROFIT_AFTER_TAX_OF_PARENT` (LNST cổ đông công ty mẹ) |
| `NPAT`, `PBT` | `IS_NET_PROFIT_AFTER_TAX`, `IS_PROFIT_BEFORE_TAX` |
| `REVENUE` | Ngân hàng: `IS_TOTAL_OPERATING_INCOME`; còn lại: `IS_NET_REVENUE` |
| `CFO`, `DA` | `CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES`, `CF_DEPRECIATION_AND_AMORTISATION` |
| `TA`, `TL`, `EQUITY`, `STA`, `STL` | Tổng tài sản, nợ phải trả, vốn chủ (gồm CĐKKS), TS ngắn hạn, nợ ngắn hạn |
| `CASH` | Ngân hàng: `BS_CASH` (tiền mặt, vàng bạc, đá quý); còn lại: tiền và tương đương tiền |
| `STI` | Đầu tư tài chính ngắn hạn |
| `DEBT` | `opt(vay ngắn hạn) + opt(vay dài hạn)` |
| `MINORITY`, `PARENT_EQUITY` | `opt(lợi ích CĐKKS)`; `EQUITY − MINORITY` |
| `TRADE_RECEIVABLES`, `TRADE_PAYABLES` | Phải thu / phải trả **ngắn hạn** của khách hàng / người bán. FHSC chỉ có tổng phải thu dài hạn (gồm cả cho vay, ký quỹ), không tách được phần thương mại |
| `COGS`, `SELLING`, `ADMIN` | `mag(ttm(giá vốn))`, `mag(ttm(opt(CP bán hàng)))`, `mag(ttm(opt(CP QLDN)))` |
| `EBIT` | `ttm(lợi nhuận gộp) − SELLING − ADMIN` (lợi nhuận thuần từ hoạt động cốt lõi, không gồm tài chính, liên kết, khác) |
| `EBITDA` | `EBIT + ttm(opt(DA))` |
| `TAX_RATE` | `clip(ttm(PBT − NPAT)/ttm(PBT), 0, 1)` — thuế = LNTT − LNST, tránh dấu khác nhau giữa các mẫu trên dòng thuế |
| `INTEREST_PAID`, `CAPEX` | `mag(ttm(opt(lãi vay đã trả)))`, `mag(ttm(opt(tiền chi mua TSCĐ)))` |
| `DISPOSALS`, `NET_FIXED_INVESTMENT` | `ttm(opt(tiền thu thanh lý TSCĐ))`; `CAPEX − DISPOSALS` |
| `TERM_DEPOSITS` | `min(opt(đầu tư nắm giữ đến đáo hạn ngắn hạn), max(0, opt(STI) − opt(chứng khoán kinh doanh)))` — mã 123 có thể là số gộp trước dự phòng (Thông tư 99/2025), giới hạn giữ đúng số trên bảng |
| `EV` | `MARKET_CAP + DEBT − CASH + MINORITY` |
| `EV_OPERATING` | `MARKET_CAP + DEBT + MINORITY − CASH − TERM_DEPOSITS − opt(đầu tư liên doanh, liên kết)` |
| `NOA` | `(TA − CASH − opt(STI)) − (TL − DEBT)` (tài sản hoạt động thuần) |
| `DAILY_CASH_EXPENDITURES` | `(COGS + SELLING + ADMIN − ttm(opt(DA)))/365` |
| `LOANS_GROSS` | `BS_LOANS` (cho vay khách hàng, dư nợ gộp) |
| `EARNING_ASSETS` | `opt(tiền gửi NHNN) + opt(tiền gửi và cho vay TCTD khác) + opt(chứng khoán đầu tư) + LOANS_GROSS` |
| `INTEREST_BEARING` | `opt(nợ Chính phủ và NHNN) + opt(tiền gửi và vay TCTD khác) + tiền gửi khách hàng + opt(giấy tờ có giá)` |
| `NPL` | `NT_BS_NPL` (thuyết minh, **không có nguồn FHSC** → `MISSING_INPUT`) |
| `SALES` | `ttm(IS_NET_REVENUE)`; `DEP_RATE = ttm(DA)/(ttm(DA) + TSCĐ)` |

## 5. Bảng tỷ số

Mẫu: `A` = cả 4 (DN, TCTD, CTCK, DNPNT). Đơn vị: `ratio` (tỷ lệ, 0.15 = 15%), `times` (lần), `days`, `VND`,
`VND/share`, `shares`.

### 5.1 Định giá

| Mã | Mẫu | Đơn vị | Công thức |
|---|---|---|---|
| `RT_VALUE_PE` | A | times | `MARKET_CAP / ttm(NP)` |
| `RT_VALUE_PB` | A | times | `MARKET_CAP / PARENT_EQUITY` |
| `RT_VALUE_PS` | DN, TCTD, CTCK | times | `MARKET_CAP / ttm(REVENUE)` |
| `RT_VALUE_P_CF` | DN, DNPNT | times | `MARKET_CAP / ttm(CFO)` |
| `RT_VALUE_EV_EBITDA` | DN, CTCK | times | `EV / EBITDA` |
| `RT_VALUE_MARKET_CAP` | A | VND | `MARKET_CAP = giá đóng cửa · SHARES` |
| `RT_VALUE_OUTSTANDING_SHARES` | A | shares | `SHARES` |
| `RT_VALUE_EPS` | A | VND/share | `ttm(NP) / SHARES` |
| `RT_VALUE_BVPS` | A | VND/share | `PARENT_EQUITY / SHARES` |
| `RT_VALUE_EBIT` | DN, CTCK | VND | `EBIT = ttm(lợi nhuận gộp) − SELLING − ADMIN` |
| `RT_VALUE_EBITDA` | DN, CTCK | VND | `EBITDA = EBIT + ttm(opt(DA))` |
| `RT_VALUE_EQUITY` | A | VND | `EQUITY` |
| `RT_VALUE_EV` | DN, CTCK | VND | `EV = MARKET_CAP + DEBT − CASH + MINORITY` |
| `RT_VALUE_EV_EBIT` | DN, CTCK | times | `EV / EBIT` |
| `RT_VALUE_EV_SALES` | DN, CTCK | times | `EV / ttm(REVENUE)` |
| `RT_VALUE_EARNINGS_YIELD` | A | ratio | `ttm(NP) / MARKET_CAP` |
| `RT_VALUE_SPS` | DN, TCTD, CTCK | VND/share | `ttm(REVENUE) / SHARES` |
| `RT_VALUE_CFPS` | DN, DNPNT | VND/share | `ttm(CFO) / SHARES` |
| `RT_VALUE_PAYOUT` | A | ratio | `mag(ttm(opt(cổ tức đã trả))) / ttm(NP)` |
| `RT_VALUE_PE_5Y` | A | times | `MARKET_CAP / mean_years(ttm(NP), 5)` |
| `RT_VALUE_TERM_DEPOSITS` | DN | VND | `TERM_DEPOSITS = min(opt(đầu tư nắm giữ đến đáo hạn ngắn hạn), max(0, opt(STI) − opt(chứng khoán kinh doanh)))` |
| `RT_VALUE_NET_CASH` | DN | VND | `CASH + TERM_DEPOSITS − DEBT` |
| `RT_VALUE_EV_OPERATING` | DN | VND | `EV_OPERATING = MARKET_CAP + DEBT + MINORITY − CASH − TERM_DEPOSITS − opt(đầu tư liên doanh, liên kết)` |
| `RT_VALUE_EV_OPERATING_EBITDA` | DN | times | `EV_OPERATING / EBITDA` |

### 5.2 Sinh lời

| Mã | Mẫu | Đơn vị | Công thức (`vn`; `cfa` xem §3) |
|---|---|---|---|
| `RT_PRT_ROE` | A | ratio | Ngân hàng: năm `ttm(NPAT)/mean_points(EQUITY)`, quý `ttm(NP)/mean_points(EQUITY)`; còn lại `ttm(NP)/mean_points(PARENT_EQUITY)` |
| `RT_PRT_ROA` | A | ratio | Ngân hàng: năm `ttm(NPAT)/mean_points(TA)`, quý `ttm(NP)/mean_points(TA)`; còn lại `ttm(NP)/mean_points(TA)` |
| `RT_PRT_GROSS_MARGIN` | DN, CTCK | ratio | `ttm(lợi nhuận gộp) / ttm(REVENUE)` |
| `RT_PRT_EBIT_MARGIN` | DN, CTCK | ratio | `EBIT / ttm(REVENUE)` |
| `RT_PRT_PRE_TAX_MARGIN` | DN, CTCK | ratio | `ttm(PBT) / ttm(REVENUE)` |
| `RT_PRT_NET_MARGIN` | DN, CTCK | ratio | `ttm(NPAT) / ttm(REVENUE)` |
| `RT_PRT_EBITDA_MARGIN` | DN, CTCK | ratio | `EBITDA / ttm(REVENUE)` |
| `RT_PRT_ROCE` | DN | ratio | `EBIT / mean_points(TA − STL)` |
| `RT_PRT_EFFECTIVE_TAX` | DN, TCTD, DNPNT | ratio | `TAX_RATE = clip(ttm(PBT − NPAT)/ttm(PBT), 0, 1)` |

### 5.3 Hiệu quả hoạt động

| Mã | Mẫu | Đơn vị | Công thức |
|---|---|---|---|
| `RT_EFF_ATR` | DN, CTCK | times | `ttm(REVENUE) / mean_points(TA)` |
| `RT_EFF_FATR` | DN | times | `ttm(doanh thu thuần) / mean_points(TSCĐ)` |
| `RT_EFF_DSO` | DN | days | `365 · mean_points(TRADE_RECEIVABLES) / ttm(doanh thu thuần)` |
| `RT_EFF_DIO` | DN | days | `365 · mean_points(tồn kho gộp) / COGS` |
| `RT_EFF_DPO` | DN | days | `365 · mean_points(TRADE_PAYABLES) / COGS` |
| `RT_EFF_CASH_CYCLE` | DN | days | `DSO + DIO − DPO` |
| `RT_EFF_RECEIVABLE_TURNOVER` | DN | times | `ttm(doanh thu thuần) / mean_points(TRADE_RECEIVABLES)` |
| `RT_EFF_INVENTORY_TURNOVER` | DN | times | `COGS / mean_points(tồn kho gộp)` |
| `RT_EFF_PAYABLE_TURNOVER` | DN | times | `COGS / mean_points(TRADE_PAYABLES)` |
| `RT_EFF_EQUITY_TURNOVER` | DN | times | `ttm(doanh thu thuần) / mean_points(EQUITY)` |
| `RT_EFF_CIP_TO_FIXED_ASSETS` | DN | ratio | `opt(XDCB dở dang) / TSCĐ` |

### 5.4 Thanh khoản và đòn bẩy

| Mã | Mẫu | Đơn vị | Công thức |
|---|---|---|---|
| `RT_LQD_CR` | DN, CTCK, DNPNT | times | `STA / STL` |
| `RT_LQD_QR` | DN | times | `vn` năm: `(tiền + phải thu ngắn hạn)/nợ ngắn hạn`; `vn` quý: `(TS ngắn hạn − tồn kho)/nợ ngắn hạn`; `cfa`: `(tiền + ĐTTC ngắn hạn + phải thu ngắn hạn)/nợ ngắn hạn` |
| `RT_LQD_CASH_RATIO` | DN | times | `vn`: `tiền/nợ ngắn hạn`; `cfa`: `(tiền + ĐTTC ngắn hạn)/nợ ngắn hạn` |
| `RT_LQD_DEFENSIVE_INTERVAL` | DN | days | `(CASH + opt(STI) + opt(phải thu ngắn hạn)) / DAILY_CASH_EXPENDITURES` |
| `RT_LEV_DE` | A | times | `TL / EQUITY` |
| `RT_LEV_LOAN_EQUITY` | DN, CTCK, DNPNT | times | `DEBT / EQUITY` |
| `RT_LEV_DA` | A | ratio | `TL / TA` |
| `RT_LEV_FINANCIAL_LEVERAGE` | A | times | `TA / EQUITY` |
| `RT_LEV_EQUITY_TO_LIABILITIES` | A | times | `EQUITY / TL` |
| `RT_LEV_EQUITY_TO_ASSETS` | A | ratio | `EQUITY / TA` |
| `RT_LEV_LT_DEBT_EQUITY` | DN, CTCK, DNPNT | times | `opt(vay dài hạn) / EQUITY` |
| `RT_LEV_DEBT_ASSETS` | DN, CTCK, DNPNT | ratio | `DEBT / TA` |
| `RT_LEV_NET_DEBT` | DN | VND | `DEBT − CASH − opt(STI)` |
| `RT_LEV_NET_DEBT_EBITDA` | DN | times | `NET_DEBT / EBITDA` |
| `RT_LEV_INTEREST_COVERAGE` | DN | times | `EBIT / mag(ttm(chi phí lãi vay))` |
| `RT_LEV_SHORT_DEBT_TO_CASH` | DN | times | `opt(vay ngắn hạn) / (CASH + TERM_DEPOSITS)` |

### 5.5 Dòng tiền

| Mã | Mẫu | Đơn vị | Công thức |
|---|---|---|---|
| `RT_CF_FCF` | DN | VND | `ttm(CFO) − CAPEX + DISPOSALS` |
| `RT_CF_FCF_YIELD` | DN | ratio | `FCF / MARKET_CAP` |
| `RT_CF_INCOME_QUALITY` | DN, DNPNT | times | `ttm(CFO) / ttm(NPAT)` |
| `RT_CF_CAPEX_TO_DA` | DN | times | `CAPEX / ttm(DA)` |
| `RT_CF_TO_REVENUE` | DN | ratio | `ttm(CFO) / ttm(REVENUE)` |
| `RT_CF_CROA` | DN, DNPNT | ratio | `ttm(CFO) / mean_points(TA)` |
| `RT_CF_CROE` | DN, DNPNT | ratio | `ttm(CFO) / mean_points(EQUITY)` |
| `RT_CF_TO_OPERATING_INCOME` | DN | times | `ttm(CFO) / EBIT` |
| `RT_CF_DEBT_COVERAGE` | DN, DNPNT | times | `ttm(CFO) / DEBT` |
| `RT_CF_INTEREST_COVERAGE` | DN | times | `(ttm(CFO) + INTEREST_PAID + mag(ttm(opt(thuế TNDN đã nộp)))) / INTEREST_PAID` |
| `RT_CF_REINVESTMENT` | DN | times | `ttm(CFO) / mag(ttm(tiền chi mua TSCĐ))` |
| `RT_CF_DEBT_PAYMENT` | DN | times | `ttm(CFO) / mag(ttm(tiền trả nợ gốc vay))` |
| `RT_CF_DIVIDEND_PAYMENT` | DN, DNPNT | times | `ttm(CFO) / mag(ttm(cổ tức đã trả))` |
| `RT_CF_FCFF` | DN | VND | `ttm(CFO) + INTEREST_PAID · (1 − TAX_RATE) − NET_FIXED_INVESTMENT` |
| `RT_CF_FCFE` | DN | VND | `ttm(CFO) − NET_FIXED_INVESTMENT + ttm(opt(tiền vay nhận được)) − mag(ttm(opt(tiền trả nợ gốc vay)))` |

### 5.6 DuPont và tăng trưởng

| Mã | Mẫu | Đơn vị | Công thức |
|---|---|---|---|
| `RT_DUPONT_NET_MARGIN` | DN, CTCK | ratio | `ttm(NP) / ttm(REVENUE)` |
| `RT_DUPONT_ASSET_TURNOVER` | DN, CTCK | times | `ttm(REVENUE) / mean_points(TA)` |
| `RT_DUPONT_LEVERAGE` | DN, CTCK | times | `mean_points(TA) / mean_points(PARENT_EQUITY)` |
| `RT_DUPONT_TAX_BURDEN` | DN, CTCK | ratio | `ttm(NPAT) / ttm(PBT)` |
| `RT_DUPONT_PARENT_SHARE` | DN, CTCK | ratio | `ttm(NP) / ttm(NPAT)` |
| `RT_DUPONT_INTEREST_BURDEN` | DN, CTCK | ratio | `ttm(PBT) / EBIT` |
| `RT_DUPONT_EBIT_MARGIN` | DN, CTCK | ratio | `EBIT / ttm(REVENUE)` |
| `RT_GROWTH_SUSTAINABLE` | A | ratio | `(1 − PAYOUT) · ROE` |

### 5.7 Chất lượng lợi nhuận và điểm số

| Mã | Mẫu | Đơn vị | Công thức |
|---|---|---|---|
| `RT_QUALITY_ACCRUALS_BS` | DN | ratio | `(NOA − year_ago(NOA)) / ((NOA + year_ago(NOA))/2)` |
| `RT_QUALITY_ACCRUALS_CF` | DN | ratio | `(ttm(NPAT) − ttm(CFO) − (ttm(LCTT đầu tư) − ttm(opt(chi cho vay)) − ttm(opt(thu hồi cho vay)))) / ((NOA + year_ago(NOA))/2)` |
| `RT_QUALITY_OTHER_PROFIT_SHARE` | DN | ratio | `ttm(opt(lợi nhuận khác)) / mag(ttm(PBT))` |
| `RT_QUALITY_FINANCIAL_INCOME_SHARE` | DN | ratio | `ttm(opt(doanh thu tài chính)) / mag(ttm(PBT))` |
| `RT_QUALITY_ASSOCIATE_SHARE` | DN | ratio | `ttm(opt(lãi/lỗ liên doanh, liên kết)) / mag(ttm(PBT))` |
| `RT_SCORE_ALTMAN_Z2` | DN | times | `6.56·(STA − STL)/TA + 3.26·opt(LNST chưa phân phối)/TA + 6.72·EBIT/TA + 1.05·EQUITY/TL` (Z'' cho thị trường mới nổi) |
| `RT_SCORE_PIOTROSKI_F` | DN | times | Tổng 9 điểm 0/1: ROA > 0; CFO > 0; ROA tăng so cùng kỳ; CFO > NPAT; tỷ lệ vay dài hạn/TA bình quân không tăng; CR tăng; không phát hành cổ phiếu (`−ttm(opt(tiền thu phát hành)) ≥ 0`); biên gộp tăng; vòng quay tài sản tăng |
| `RT_SCORE_BENEISH_M` | DN | times | `−4.84 + 0.920·DSRI + 0.528·GMI + 0.404·AQI + 0.892·SGI + 0.115·DEPI − 0.172·SGAI + 4.679·TATA − 0.327·LVGI`; các chỉ số so cùng kỳ năm trước: DSRI phải thu/doanh thu, GMI biên gộp (trước/sau), AQI `1 − (STA + TSCĐ)/TA`, SGI doanh thu, DEPI `DEP_RATE` (trước/sau), SGAI `(SELLING + ADMIN)/doanh thu`, TATA `(NPAT − CFO)/TA`, LVGI `(STL + vay dài hạn)/TA` |

### 5.8 Ngân hàng (TCTD)

| Mã | Đơn vị | Công thức |
|---|---|---|
| `RT_BANK_NIM` | ratio | `ttm(thu nhập lãi thuần) / mean_points(EARNING_ASSETS)` |
| `RT_BANK_YIEA` | ratio | `ttm(thu nhập lãi và tương tự) / mean_points(EARNING_ASSETS)` |
| `RT_BANK_COF` | ratio | `−mag(ttm(chi phí lãi và tương tự)) / mean_points(INTEREST_BEARING)` (mang dấu âm: là chi phí) |
| `RT_BANK_NOII` | ratio | `single(tổng TN hoạt động − TN lãi thuần − opt(TN góp vốn, đầu tư dài hạn)) / single(TN lãi thuần)` |
| `RT_BANK_CIR` | ratio | `−single(mag(chi phí hoạt động)) / single(tổng TN hoạt động)` (mang dấu âm) |
| `RT_BANK_LOAN_GROWTH` | ratio | `LOANS_GROSS / prior(LOANS_GROSS) − 1` |
| `RT_BANK_DEPOSIT_GROWTH` | ratio | `tiền gửi KH / prior(tiền gửi KH) − 1` |
| `RT_BANK_LDR` | ratio | `LOANS_GROSS / tiền gửi KH` |
| `RT_BANK_NPL` | ratio | `NPL / LOANS_GROSS` |
| `RT_BANK_NPL_COVERAGE` | ratio | `−mag(dự phòng cho vay KH) / NPL` |
| `RT_BANK_LLR_TO_LOANS` | ratio | `mag(dự phòng cho vay KH) / LOANS_GROSS` |
| `RT_BANK_PROVISION_TO_LOANS` | ratio | `−mag(ttm(chi phí dự phòng rủi ro tín dụng)) / mean_points(LOANS_GROSS)` |
| `RT_BANK_PROVISION_TO_PPOP` | ratio | `mag(ttm(chi phí dự phòng)) / ttm(LN thuần HĐKD trước dự phòng)` |
| `RT_BANK_EQUITY_TO_LOANS` | ratio | `EQUITY / LOANS_GROSS` |
| `RT_BANK_ACCRUED_INTEREST_TO_LOANS` | ratio | `lãi và phí phải thu / LOANS_GROSS` |
| `RT_BANK_CASA` | ratio | `(NT tiền gửi không kỳ hạn + opt(NT ký quỹ) + opt(NT vốn chuyên dùng)) / tiền gửi KH` |
| `RT_BANK_CAR` | ratio | `NT_GENERAL_CAR` |
| `RT_ASSETS_CURRENT_DEPOSITS` | VND | `NT tiền gửi không kỳ hạn` (dòng thuyết minh) |
| `RT_ASSETS_DEPOSITS_SPECIAL` | VND | `NT vốn chuyên dùng` (dòng thuyết minh) |
| `RT_ASSETS_MARGIN_DEPOSITS` | VND | `NT ký quỹ` (dòng thuyết minh) |
| `RT_ASSETS_DEPOSITS_CUSTOMERS` | VND | tiền gửi khách hàng |

Các mục dùng `NT_…` (nợ xấu, CAR, CASA và thành phần) **không có nguồn** trong FHSC Open API → luôn
`MISSING_INPUT`. Cần nguồn thuyết minh riêng nếu muốn dùng.

### 5.9 Công ty chứng khoán (CTCK)

| Mã | Đơn vị | Công thức |
|---|---|---|
| `RT_SEC_LOANS_TO_EQUITY` | times | `BS_LOANS (cho vay ký quỹ, ứng trước) / EQUITY` |
| `RT_SEC_FVTPL_TO_EQUITY` | times | `tài sản tài chính FVTPL / EQUITY` |

## 6. Khác biệt đã biết với bản tham chiếu (golden)

Kiểm trên 100 mã (đủ 4 mẫu) × 8 biến thể {đầu vào chỉ quý, quý + năm} × {tần suất quý, năm} × {`vn`, `cfa`}:
**226.134 điểm**.

| Nhóm | Tỷ số | Điểm lệch (khớp/tổng) | Nguyên nhân | SSI chọn |
|---|---|---|---|---|
| Dòng bản tham chiếu không đọc được | `TERM_DEPOSITS`, `NET_CASH`, `SHORT_DEBT_TO_CASH` | 580/2034, 580/2034, 602/2034 | Mã 123 (nắm giữ đến đáo hạn ngắn hạn) có trong FHSC nhưng bản tham chiếu nhận 0 | Đọc dòng thật |
| | `EV_OPERATING`, `EV_OPERATING_EBITDA` | 1442/2034, 1596/2034 | Đầu tư liên doanh, liên kết: bản tham chiếu nhận 0 (EV hoạt động = EV) | Đọc dòng thật |
| | `BANK_NIM`, `BANK_YIEA`, `BANK_COF` | 456/570 mỗi tỷ số | Công thức công bố của bản tham chiếu **gồm** tiền gửi NHNN, liên ngân hàng, nợ NHNN; kết quả của nó chỉ = chứng khoán đầu tư + dư nợ (tài sản sinh lãi) và tiền gửi KH + giấy tờ có giá (nợ chịu lãi) | Đủ các khoản theo đúng định nghĩa |
| Thuế | `EFFECTIVE_TAX`, `FCFF` | 926/2634, 760/2034 | Bản tham chiếu không đọc được dòng thuế: thuế suất luôn 0 | Thuế = LNTT − LNST |
| Số dư đầu năm thiếu | `DSO`, `DPO`, `RECEIVABLE_TURNOVER`, `PAYABLE_TURNOVER` (tần suất năm) | 1894/2034 mỗi tỷ số | Bản tham chiếu cộng các phần phải thu/phải trả như khoản tùy chọn, nên số đầu năm thiếu thành 0 và bình quân bị chia đôi | `MISSING_INPUT` (không bịa số 0) |

Test (`tests/test_ssi_quant_parity.py::test_financial_ratios`) kiểm **phần số học**: bỏ các dòng ở hàng 1–3
khỏi đầu vào SSI (`REFERENCE_UNREAD_LINES`) rồi so mọi điểm, bỏ qua hai nhóm thuế và số dư đầu năm.
Số điểm được đóng cứng: **222.466 điểm khớp**, 3.108 điểm thuế, 560 điểm số dư đầu năm. Đổi định nghĩa
làm thay đổi các số này → phải sửa test có chủ đích.

**`shares_since`**: bản tham chiếu chỉ dùng số cổ phiếu từ một ngày riêng cho từng mã (nhất quán giữa hai
hồ sơ). Đã thử và loại các giả thuyết: vốn điều lệ, bước nhảy giá 3–15%, khoảng trống dữ liệu, mức giá.
Đây là quy tắc nội bộ của bản tham chiếu, không suy ra được từ đầu vào. Test đọc ngày này từ đáp án
(ngày định giá sớm nhất có vốn hóa); SSI production có thể đặt `shares_since` theo lịch sử phát hành
cổ phiếu khi có nguồn.

## 7. Lý do

| Mã | Khi nào |
|---|---|
| `MISSING_INPUT` | Dòng bắt buộc không có trong kỳ |
| `INSUFFICIENT_HISTORY` | Kỳ cần đến (TTM, bình quân, cùng kỳ) không có trong dữ liệu |
| `MISSING_MARKET` | Không có giá/số cổ phiếu ở ngày định giá (§3) |
| `ZERO_DENOMINATOR` | Mẫu số bằng 0, hoặc kết quả không hữu hạn |

Bản tham chiếu đôi khi trả `MISSING_INPUT` ở chỗ SSI trả `INSUFFICIENT_HISTORY` và ngược lại (thứ tự kiểm
khác nhau); test coi hai mã này là một nhóm "thiếu số liệu báo cáo".
