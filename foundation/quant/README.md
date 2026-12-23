# SSI quant foundation — bộ tham chiếu công thức của SSI

> Mục tiêu: SSI tự tính được mọi chỉ báo, đặc tính, rủi ro và tỷ số tài chính mà
> hệ thống cần, **không phụ thuộc vnstock**. Khi gói tài trợ vnstock (Silver) hết
> hạn hoặc Gen 6 bị bỏ, SSI vẫn chạy và vẫn kiểm được số của mình.
> Quyết định gốc: ADR-035 (`docs/build/DECISIONS.md`).

## 1. Ba lớp, tách bạch

| Lớp | Ở đâu | Là gì | Phụ thuộc vnstock? |
|---|---|---|---|
| Spec (định nghĩa) | `foundation/quant/spec/*.md` | Công thức, tham số mặc định, đơn vị, quy ước, nguồn chuẩn công khai | Không. Viết bằng lời của dự án |
| Golden (đáp án mẫu) | `foundation/quant/golden/vnstock_quant-<version>/` | Đầu vào cố định từ dữ liệu SSI + đáp án vnstock_quant tính trên đúng đầu vào đó | Chỉ lúc chụp (CI, trước 21/03/2027). Sau đó chỉ là file JSON |
| Thư viện | `scripts/ssi_quant/` | Code Python chỉ dùng thư viện chuẩn, chạy trong SSI runtime | Không (bị `validate_ssi_standalone.py` chặn) |

Vòng kiểm: **spec → code `ssi_quant` → test so với golden → mới được dùng trong điểm**.
Golden là "đề thi có đáp án" để SSI tự chấm bài của mình mãi về sau.

## 2. Nguyên tắc (rút từ giấy phép, ADR-035)

Giấy phép vnstock_quant ("Custom (Personal Use)") cấm sao chép, sửa, phân phối lại phần
mềm và cấm dịch ngược, giải mã, tháo rời. Vì vậy:

1. **Không dịch ngược**: không đọc, không giải mã lõi biên dịch (`.so`) hay mã nguồn của gói.
2. **Không chép**: không đưa code, file cấu hình hay văn bản tài liệu nguyên văn của nhà cung
   cấp vào repo. Spec viết bằng lời của dự án, dùng ký hiệu toán chuẩn, dẫn nguồn công khai
   (TA-Lib, bài báo gốc, giáo trình CFA, chuẩn mực kế toán Việt Nam).
3. **Chỉ dùng API công khai, đúng cách thông thường** để tạo đáp án mẫu trên dữ liệu của dự án.
   Đáp án là đầu ra tính toán trên dữ liệu SSI, dùng cho nghiên cứu nội bộ (điều 7: không phải
   khuyến nghị đầu tư).
4. **Map trường FHSC do SSI tự viết** theo ý nghĩa từng dòng báo cáo, kiểm bằng dữ liệu thật;
   không chép bảng map của vnstock-oapi.
5. Ghi chú: đây là cách đọc giấy phép của dự án, **không phải tư vấn pháp lý**. Repo đang public;
   đáp án mẫu được lưu cùng cách đầu ra Gen 6 đã được lưu từ trước.

## 3. Hạn chót

| Mốc | Ngày | Hệ quả |
|---|---|---|
| Hết hạn tài khoản tài trợ (verify) | **2027-03-21** | Sau mốc này có thể không chụp thêm được golden |
| Hết hạn bản phát hành gói | 2027-12-19 | — |
| Hạn offline | 2028-01-02 | — |

Mọi golden cần thiết phải được chụp và commit **trước 21/03/2027**.

## 4. Cấu trúc

```
foundation/quant/
  README.md                 ← file này
  spec/
    00-conventions.md       ← quy ước chung: đơn vị, None, làm trơn, kỳ báo cáo, TTM, bình quân, lý do
    ta.md                   ← 106 chỉ báo kỹ thuật
    candles.md              ← 6 hành vi giá + 61 mẫu nến (wave 2)
    features.md             ← 36 đặc tính cổ phiếu
    risk.md                 ← 33 thước đo rủi ro/hiệu suất
    fa.md                   ← 114 tỷ số tài chính theo 4 mẫu báo cáo
    prices.md               ← điều chỉnh giá theo sự kiện quyền
    fhsc_fields.md          ← map trường FHSC → mã chuẩn của SSI (sinh từ code)
  golden/
    README.md               ← định dạng, toàn vẹn, cách chụp lại
    vnstock_quant-1.3.0/    ← đáp án mẫu đóng băng
scripts/ssi_quant/          ← thư viện: ta, candles, features, risk, fa, prices, fhsc_fields
tests/test_ssi_quant_parity.py
```

## 5. Cách dùng

- Tra công thức: mở `spec/<nhóm>.md`, tìm theo mã (ví dụ `rsi`, `RT_PRT_ROE`).
- Kiểm code SSI: `python -m unittest tests.test_ssi_quant_parity` (so với golden, không cần mạng, ~20 giây).
- Thư viện nằm trong danh sách runtime của SSI (`scripts/validate_ssi_standalone.py`): chỉ thư viện chuẩn Python,
  cấm import vnstock.
- Chụp lại golden (chỉ khi còn hạn tài trợ): `golden/README.md` §3.

## 6. Trạng thái (2026-12-23)

| Nhóm | Golden | Thư viện SSI | Khớp | Khác biệt đã biết |
|---|---|---|---|---|
| TA | 106 chỉ báo, 125 biến thể × 9 mã | `ta.py` | 124/125 biến thể mọi điểm | `bbwp`: 1 điểm ở VNM, 1 ở BVH (xếp hạng hòa) |
| Hành vi giá | 6 × 9 mã | `candles.py` | 6/6 | — |
| Mẫu nến `CDL_*` | 61 × 9 mã | — | wave 2 | — |
| Features | 45 cột + profile × 9 mã | `features.py` | 42/43 cột (trừ `hurst_rs`); profile 2.949/2.952 ô | MWG phiên +6,790%; VHM hòa thật; `hurst_rs` chưa khớp |
| Risk | 33 thước đo + phụ × 9 mã × 2 khung | `risk.py` | mọi điểm | — |
| FA | 114 tỷ số × 100 mã × 8 biến thể (226.134 điểm) | `fa.py` | 100/114 tỷ số mọi điểm với đầu vào đầy đủ; phần số học 222.466 điểm | dòng bản tham chiếu không đọc được (tiền gửi có kỳ hạn, liên kết, tiền gửi NHNN/liên ngân hàng), thuế, số dư đầu năm (`fa.md` §6) |
| Điều chỉnh giá | 8 đáp án | `prices.py` | 1.184/1.184 ô | — |
| Danh mục, vi cấu trúc | 41 hàm, 5 hàm | — | wave 2 | — |

**Chưa thay đổi điểm production.** Thư viện là nền tham chiếu; dùng vào điểm cần đo IC và shadow ≥ 30 phiên
(ADR-035, epic **E10** trong `docs/build/TASKS.md`).
