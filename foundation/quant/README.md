# SSI quant foundation — bộ tham chiếu công thức của SSI

> Mục tiêu: SSI tự tính được mọi chỉ báo, đặc tính, rủi ro và tỷ số tài chính mà
> hệ thống cần, **không phụ thuộc vnstock**. Khi gói tài trợ vnstock (Silver) hết
> hạn hoặc Gen 6 bị bỏ, SSI vẫn chạy và vẫn kiểm được số của mình.
> Quyết định gốc: ADR-035, đợt 2: ADR-036 (`docs/build/DECISIONS.md`).

## 1. Ba lớp, tách bạch

| Lớp | Ở đâu | Là gì | Phụ thuộc vnstock? |
|---|---|---|---|
| Spec (định nghĩa) | `foundation/quant/spec/*.md` | Công thức, tham số mặc định, đơn vị, quy ước, nguồn chuẩn công khai | Không. Viết bằng lời của dự án |
| Tên gọi và định nghĩa | `foundation/quant/spec/glossary.md` | Tên thường gọi, định nghĩa bằng lời và cách đọc của từng hàm; nghĩa của tham số, đầu vào, cột kết quả, ký hiệu (ADR-057) | Không |
| Golden (đáp án mẫu) | `foundation/quant/golden/vnstock_quant-<version>/` | Đầu vào cố định từ dữ liệu SSI + đáp án vnstock_quant tính trên đúng đầu vào đó | Chỉ lúc chụp (CI, trước 21/03/2027). Sau đó chỉ là file JSON |
| Thư viện | `scripts/ssi_quant/` | Code Python chỉ dùng thư viện chuẩn, chạy trong SSI runtime | Không (bị `validate_ssi_standalone.py` chặn) |
| Danh mục tri thức | `foundation/quant/catalog.json` | Mỗi hàm một mục: tên gọi, định nghĩa, công thức, tham số mặc định, đầu vào, đầu ra, mức khớp golden, nơi dùng. Sinh từ các lớp trên, không sửa tay (ADR-038) | Không |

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
    candles.md              ← 6 hành vi giá + 61 mẫu nến (chuẩn TA-Lib)
    features.md             ← 36 đặc tính cổ phiếu
    risk.md                 ← 33 thước đo rủi ro/hiệu suất
    fa.md                   ← 114 tỷ số tài chính theo 4 mẫu báo cáo
    prices.md               ← điều chỉnh giá theo sự kiện quyền
    micro.md                ← vi cấu trúc từ băng khớp lệnh
    portfolio.md            ← tối ưu danh mục, đo lường lợi nhuận, định giá
    backtest.md             ← bước giá, trần/sàn, Deflated Sharpe, máy chạy tài khoản tiền mặt VN
    fhsc_fields.md          ← map trường FHSC → mã chuẩn của SSI (sinh từ code)
    glossary.md             ← tên gọi, định nghĩa dễ hiểu, cách đọc của 434 hàm
  golden/
    README.md               ← định dạng, toàn vẹn, cách chụp lại
    vnstock_quant-1.3.0/    ← đáp án mẫu đóng băng
  catalog.json              ← danh mục 434 hàm, sinh bằng `python -m scripts.ssi_quant catalog --write`
scripts/ssi_quant/          ← thư viện: ta, candles, cdl, features, risk, fa, prices, micro, portfolio, backtest, fhsc_fields
  registry.py               ← danh mục + gọi theo mã: catalog / describe / compute / compute_many
  glossary.py               ← đọc spec/glossary.md; chỉ dùng khi tra cứu, không dùng khi tính
  data.py                   ← ssi_data(): nến, VN-Index, BCTC, số cổ phiếu từ release SSI (ghi release_id)
  __main__.py               ← CLI: list / describe / compute / catalog
tests/test_ssi_quant_parity.py   ← so với golden
tests/test_ssi_quant_catalog.py  ← catalog không lệch code/spec/golden, đủ tên và định nghĩa; production chỉ import thư viện qua scripts/ssi_feature_engine.py
config/ssi_features.json        ← trường production gọi thư viện: mã, tham số quy ước, giai đoạn, vai trò (ADR-040)
scripts/ssi_feature_engine.py   ← cầu nối production → thư viện, chạy kép với code cũ, ghi quant_parity
web/app/(dashboard)/thu-vien/    ← tab "Thư viện chỉ báo" (chỉ đọc catalog.json, không tính lại bằng TS)
```

## 5. Cách dùng

- Tra cứu: tab **Thư viện chỉ báo** trên dashboard (`/thu-vien`, tìm theo tên không cần gõ dấu, lọc theo nhóm, mức
  khớp, nơi dùng), hoặc `python -m scripts.ssi_quant list --search bollinger` và `describe ta.bbands`. Công thức gốc:
  `spec/<nhóm>.md`; tên gọi và định nghĩa: `spec/glossary.md`.
- Tính trên dữ liệu SSI, mặc định release mới nhất (ghi `release_id` để tái lập):

  ```
  python -m scripts.ssi_quant compute ta.rsi --symbol HPG --param length=21 --last 5
  ```

  ```python
  from scripts.ssi_quant import registry as q
  data = q.ssi_data("HPG", as_of="2026-12-19")    # nến, VN-Index cùng ngày, BCTC cắt theo as_of
  q.compute("ta.rsi", data, length=21)
  q.compute("fa.RT_PRT_ROE", data, frequency="quarter")
  q.compute_many(data, [("ta.ema", {"length": 50}), "risk.sharpe_ratio", "features.beta"])
  # → {"ta.ema(length=50)": …, "risk.sharpe_ratio": …, "features.beta": …}
  ```

  Mã hoặc tham số sai trả `QuantError` có mã (`SSI_QUANT_UNKNOWN`, `SSI_QUANT_PARAM`, `SSI_QUANT_INPUT`,
  `SSI_QUANT_NOT_IMPLEMENTED`) và gợi ý mã gần đúng.
- Thêm hoặc đổi hàm: sửa code + bảng spec + một dòng trong `spec/glossary.md` (+ golden nếu có), rồi
  `python -m scripts.ssi_quant catalog --write`; CI báo lỗi nếu `catalog.json` cũ hơn code, hoặc hàm chưa có tên và
  định nghĩa.
- Sửa cách gọi tên hoặc lời giải nghĩa: chỉ sửa `spec/glossary.md` rồi chạy lại lệnh trên. Trang web tự đọc bản mới.
- Kiểm code SSI: `python -m unittest tests.test_ssi_quant_parity tests.test_ssi_quant_catalog` (20 + 24 test, không
  cần mạng, ~30 giây).
- Thư viện nằm trong danh sách runtime của SSI (`scripts/validate_ssi_standalone.py`): chỉ thư viện chuẩn Python,
  cấm import vnstock.
- Chụp lại golden (chỉ khi còn hạn tài trợ): `golden/README.md` §3.

## 6. Trạng thái (2026-12-23, sau ADR-038)

| Nhóm | Golden | Thư viện SSI | Khớp | Khác biệt đã biết |
|---|---|---|---|---|
| TA | 106 chỉ báo, 125 biến thể × 9 mã | `ta.py` | 124/125 biến thể mọi điểm | `bbwp`: 1 điểm ở VNM, 1 ở BVH (xếp hạng hòa) |
| Hành vi giá | 6 × 9 mã | `candles.py` | 6/6 | — |
| Mẫu nến `CDL_*` | 61 × 9 mã | `cdl.py` | mọi ô (14.318 tín hiệu); 0 lệch với TA-Lib trên 300 chuỗi giả lập | — |
| Features | 45 cột + profile × 9 mã | `features.py` | 44/45 cột (kể cả `hurst_rs`); profile 3.093/3.096 ô | MWG phiên +6,790%; VHM hòa thật |
| Risk | 33 thước đo + phụ × 9 mã × 2 khung | `risk.py` | mọi điểm | — |
| FA | 114 tỷ số × 100 mã × 8 biến thể (226.134 điểm) | `fa.py` | 100/114 tỷ số mọi điểm với đầu vào đầy đủ; phần số học 222.466 điểm | dòng bản tham chiếu không đọc được (tiền gửi có kỳ hạn, liên kết, tiền gửi NHNN/liên ngân hàng), thuế, số dư đầu năm (`fa.md` §6) |
| Điều chỉnh giá | 8 đáp án | `prices.py` | 1.184/1.184 ô | — |
| Vi cấu trúc | 8 đáp án (5 hàm) | `micro.py` | 8/8 | — |
| Danh mục, định giá | 47 đáp án (41 hàm) | `portfolio.py` | 47/47 | — |
| Backtest | 51 đáp án | `backtest.py` | trần/sàn 139/139 sự kiện; DSR 27/27; máy chạy 12/12 lượt mọi ô; pháp y 29/30 | `avg_exit_efficiency_pct` chưa khớp; Monte Carlo chỉ tham khảo |

**Production SSI gọi thư viện từ 24/12 (ADR-040), số không đổi.** 25 trường khai báo trong `config/ssi_features.json`
(16 chỉ báo kỹ thuật, 3 EMA VN-Index, 6 tỷ số FA) được tính bằng thư viện với tham số quy ước của production
(`seed="first"`, `first_tr`, `flat_value`, `min_periods`, `method="rma"`; mặc định thư viện vẫn là chuẩn golden). Mỗi lượt
chạy kép với code cũ; lệch > 1e−9 thì dùng số cũ và báo đỏ. Bỏ code cũ sau 10 phiên sạch (E12.2). Chỉ báo mới: thêm một
dòng `stage: shadow` (tính, đo IC, chưa vào điểm); vào điểm cần ≥ 30 phiên và chủ dự án duyệt (ADR-035, CLAUDE.md quy
tắc 4).
