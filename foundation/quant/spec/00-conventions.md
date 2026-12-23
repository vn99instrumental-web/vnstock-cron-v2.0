# 00 — Quy ước chung

Mọi file spec khác dùng các quy ước dưới đây. Khi một công thức không nói gì thêm, áp dụng
quy ước ở đây.

## 1. Dữ liệu đầu vào của SSI

| Thứ | Nguồn SSI | Đơn vị, ghi chú |
|---|---|---|
| Nến ngày OHLCV | `load_ssi_market_history_through(release_dir)` | Giá **nghìn đồng**, đã điều chỉnh sự kiện; khối lượng = cổ phiếu |
| VN-Index | cùng hàm, chuỗi chỉ số | Điểm |
| Giá trị giao dịch | **không có cột riêng** | Dùng `value = close × volume × 1000` (đồng). Chỉ là xấp xỉ: thiếu giao dịch thỏa thuận và dùng giá đóng cửa thay giá khớp bình quân |
| Báo cáo tài chính | FHSC (`balance_sheet`, `income_statement`, `cash_flow`, bản năm của IS/CF) | Đồng; dấu giữ nguyên như nhà cung cấp gửi (xem `fhsc_fields.md`) |
| Số cổ phiếu niêm yết | danh mục tham chiếu SSI, cột `listed_share` | Cổ phiếu; chỉ có số **hiện tại**, không có lịch sử theo ngày |
| Ngành, mẫu báo cáo | danh mục tham chiếu SSI, cột `industry` | Ngân hàng → TCTD; chứng khoán → CTCK; bảo hiểm → DNPNT; còn lại → DN |

Lịch sử giá hiện có: 2023-12-07 → nay, tối đa 756 phiên mỗi mã (tối thiểu 252).

## 2. Ký hiệu

- `C_t, O_t, H_t, L_t, V_t`: đóng cửa, mở cửa, cao, thấp, khối lượng phiên `t`.
- `n`: độ dài cửa sổ (tham số `length`).
- `r_t = C_t / C_{t−1} − 1`: lợi suất giản đơn một phiên.
- `Σ_{n}` : tổng `n` phiên gần nhất tính cả phiên `t`.
- `max_n(X)`, `min_n(X)`: lớn nhất, nhỏ nhất của `X` trong `n` phiên gần nhất.
- `None`: chưa đủ dữ liệu (giai đoạn khởi động) hoặc không tính được (thiếu đầu vào, chia 0).
  **Không bao giờ thay `None` bằng 0.**

## 3. Các họ trung bình (dùng lại trong nhiều chỉ báo)

| Tên | Định nghĩa | Khởi tạo | Phiên đầu có giá trị |
|---|---|---|---|
| SMA(X, n) | `Σ_n X / n` | — | `n` |
| EMA(X, n) | `E_t = α·X_t + (1−α)·E_{t−1}`, `α = 2/(n+1)` | **Chuẩn TA-Lib:** `E_{n} = SMA` của `n` giá trị đầu | `n` |
| RMA(X, n) (Wilder, SMMA) | như EMA nhưng `α = 1/n` | `SMA` của `n` giá trị đầu | `n` |
| WMA(X, n) | `Σ_{i=1..n} i·X_{t−n+i} / (n(n+1)/2)` | — | `n` |
| DEMA, TEMA | `2E − E(E)`; `3E − 3E(E) + E(E(E))` với `E` = EMA cùng `n` | chuỗi EMA lồng nhau | `2n−1`, `3n−2` |
| TRIMA(X, n) | SMA của SMA, hai độ dài `⌈(n+1)/2⌉` và `⌊(n+1)/2⌋` | — | `n` |

**Khác biệt đã biết với code SSI hiện tại** (`scripts/ssi_raw_features.py`):
`_ema` và `_ema_series` khởi tạo bằng **giá trị đầu tiên** (kiểu `pandas ewm(adjust=False)`),
không phải SMA. Hai cách hội tụ dần; với 756 phiên, EMA20/50 gần như trùng, EMA200 còn lệch
nhỏ. Thư viện `ssi_quant` hỗ trợ cả hai (`seed="sma"` chuẩn, `seed="first"` để giữ nguyên số
production). Đổi cách khởi tạo trong điểm thật là **một thay đổi production** → shadow ≥ 30 phiên.

## 4. Độ lệch chuẩn, phương sai

- Mặc định **tổng thể** (chia `n`), theo TA-Lib `STDDEV`/`VAR`.
- Thước đo rủi ro trên chuỗi lợi suất (`risk.md`) dùng **mẫu** (chia `n−1`), theo empyrical.
  Mỗi mục ghi rõ dùng loại nào.

## 5. Năm hóa

- Phiên/năm: **252** cho chuỗi ngày (trừ khi tham số `periods` nói khác).
- Biến động năm = `σ_ngày · √252`; lợi suất năm (CAGR) = `(1 + R_tổng)^(252/N) − 1`.
- Kỳ báo cáo tài chính: **365 ngày/năm** (`days_in_year`, hồ sơ `vn`).

## 6. Kỳ báo cáo tài chính

Đã chốt bằng golden FA (226.134 điểm, `fa.md`):

- Mã kỳ quý: `YYYY-Qq` (ví dụ `2026-Q3`); kỳ năm: `YYYY`.
- **Phát sinh (KQKD, LCTT)**: TTM = tổng 4 quý đến kỳ đang xét; **quý 4 có số năm thì đọc số năm**; quý 4 thiếu
  thì suy = năm − (Q1 + Q2 + Q3). Tần suất năm = số của năm.
- **Số dư (bảng cân đối)**: cuối kỳ; quý 4 thiếu thì lấy số cuối năm; năm = số cuối quý 4.
- **Bình quân số dư**: hồ sơ `vn` 4 điểm cuối quý, `cfa` 5 điểm; tần suất năm: đầu năm và cuối năm.
- **Trị tuyệt đối áp lên tổng**: `|Σ 4 quý|`, vì một quý có thể ghi đảo dấu (hoàn nhập).
- **Ngày định giá** (giá cho tỷ số thị trường): `vn` = cuối kỳ kế tiếp + 14 ngày (kỳ năm `Y` → 14/04/`Y+1`); `cfa` =
  cuối kỳ. Giá = phiên cuối cùng vào/trước ngày đó; ngày đó chưa tới thì **chỉ kỳ mới nhất** dùng phiên cuối.
  SSI production áp hạn công bố riêng của mình (ADR-019/021); hồ sơ này chỉ phục vụ tỷ số.
- `year_ago(X)`: cùng chỉ tiêu, cùng kỳ năm trước. `prior(X)`: kỳ liền trước.

## 7. Mẫu báo cáo

| Mã | Loại doanh nghiệp | Khác biệt chính |
|---|---|---|
| DN | Doanh nghiệp sản xuất, thương mại, dịch vụ | Có giá vốn, hàng tồn kho, phải thu/phải trả thương mại |
| TCTD | Ngân hàng, tổ chức tín dụng | Thu nhập lãi thuần, cho vay, tiền gửi, dự phòng rủi ro tín dụng |
| CTCK | Công ty chứng khoán | Tài sản FVTPL/AFS, cho vay ký quỹ, doanh thu hoạt động |
| DNPNT | Bảo hiểm (phi nhân thọ và nhân thọ) | Phí bảo hiểm, bồi thường, dự phòng nghiệp vụ |

Mỗi tỷ số khai báo các mẫu nó áp dụng (`fa.md` §5); với mẫu khác, tỷ số không được tính.

## 8. Lý do khi không có số

Thư viện trả `(None, lý do)`. Bộ mã đã chốt theo golden FA:

| Mã | Nghĩa |
|---|---|
| `MISSING_INPUT` | Thiếu dòng báo cáo bắt buộc |
| `INSUFFICIENT_HISTORY` | Kỳ cần đến (TTM, bình quân, cùng kỳ) không có trong dữ liệu |
| `MISSING_MARKET` | Thiếu giá hoặc số cổ phiếu ở ngày định giá |
| `ZERO_DENOMINATOR` | Mẫu số bằng 0 hoặc kết quả không hữu hạn |

Tỷ số không áp dụng cho một mẫu báo cáo thì **không xuất hiện** trong bảng kết quả của mẫu đó (không có mã riêng).
Đặc tính chưa đủ phiên khởi động: `INSUFFICIENT_HISTORY` (`features.profile`).

## 9. Làm tròn khi so với golden

Golden được lưu 12 chữ số có nghĩa. Test chấp nhận sai số tương đối `1e-9` (hoặc tuyệt đối
`1e-9` khi giá trị gần 0), trừ khi file spec ghi dung sai khác cho từng mục.

## 10. Kết quả không phụ thuộc phiên bản Python

Python 3.12 đổi `sum()` sang cộng bù sai số; 3.11 (bản CI) cộng tuần tự. Hai giá trị bằng nhau trên giấy có thể
lệch ở chữ số cuối tùy phiên bản, làm lật các phép so sánh bằng (xếp hạng, percentile). Quy tắc của thư viện:

- So sánh để xếp hạng trên giá trị **tính ra** (độ rộng Bollinger của `bbwp`) dùng dung sai tương đối `1e−12`.
- `features` cộng bằng `math.fsum` (làm tròn chính xác, không phụ thuộc thứ tự) để cùng một tập số luôn ra cùng kết quả.
- CI chạy test trên 3.11; kiểm thêm trên bản Python mới trước khi đổi code xếp hạng.
