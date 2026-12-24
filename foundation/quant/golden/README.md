# Golden — đáp án mẫu đóng băng

Đáp án do `vnstock_quant` (bản tham chiếu) tính trên **đúng dữ liệu SSI**, chụp bằng API công khai của gói
(ADR-035). Mục đích duy nhất: cho thư viện `scripts/ssi_quant/` tự kiểm số của mình, kể cả sau khi tài khoản
tài trợ hết hạn. Đây là **dữ liệu kiểm thử**, không phải nguồn số chính thức và không phải khuyến nghị đầu tư.

## 1. Thư mục `vnstock_quant-1.3.0/`

| File | Nội dung | Do ai tạo |
|---|---|---|
| `manifest.json` | Phiên bản gói, thời điểm chụp (`captured_at` 2026-12-23T07:33:24Z), release SSI đầu vào (`raw_release_id` `20261223T062701Z-42d04f5e`), số đáp án/lỗi từng nhóm, sha256 từng file, số chữ số có nghĩa (12) | Workflow chụp |
| `inputs.json.gz` | Đầu vào chính xác: nến 9 mã × 756 phiên (giá nghìn đồng, `value` đồng), VN-Index, báo cáo tài chính 100 mã (mẫu, ngành, số cổ phiếu, dòng dài `{period, id, value}`) | Workflow chụp |
| `ta.json.gz` | 106 chỉ báo, 125 biến thể × 9 mã | Workflow chụp |
| `candles.json.gz` | 6 hành vi giá + quét 61 mẫu `CDL_*` × 9 mã | Workflow chụp |
| `features.json.gz` | `history_card`, `history_default_windows`, `profile` × 9 mã | Workflow chụp |
| `risk.json.gz` | 33 thước đo + phụ × 9 mã × {`full`, `last_252`} | Workflow chụp |
| `fa.json.gz` | 114 tỷ số × 100 mã × 8 biến thể (đầu vào quý / quý + năm × tần suất quý / năm × hồ sơ `vn` / `cfa`) | Workflow chụp |
| `prices.json.gz` | Hệ số và giá điều chỉnh trên chuỗi giả lập 30 phiên (8 đáp án + 2 khung đầu vào) | Workflow chụp |
| `portfolio.json.gz` | 47 đáp án: 41 hàm danh mục + định giá trên 9 mã (chụp bổ sung trên đầu vào đóng băng, §4) | Workflow chụp |
| `micro.json.gz` | 8 đáp án vi cấu trúc (kèm đầu vào) trên băng lệnh giả lập 2 ngày × 1.500 lệnh (seed 34) | Workflow chụp |
| `backtest.json.gz` | 51 đáp án: sự kiện trần/sàn 9 mã × 3 sàn, Deflated Sharpe 9 mã × 3 bộ thử, và cho VNM/HPG/SSI: tín hiệu cắt SMA 20/50, 4 cấu hình `run`, `analyze_trades`, Monte Carlo (chỉ tham khảo) (chụp bổ sung, §4) | Workflow chụp |
| `fa_closes.json.gz` | Giá đóng cửa 100 mã FA (nghìn đồng) mà lần chụp FA đã dùng, dựng lại từ release ghi trong manifest | **SSI** (`load_ssi_market_history_through`), đã đối chiếu bằng nhau với 9 mã trong `inputs` |

Định dạng: JSON nén gzip (mtime 0, khóa sắp xếp), số thực 12 chữ số có nghĩa. Khung bảng:
`{"type": "frame", "columns": [...], "index": [...], "values": {cột: [...]}}`; số đơn: `{"type": "scalar", "value": x}`;
cây lồng nhau (dict/list của bản tham chiếu): `{"type": "tree", "value": ...}`; kết quả backtest:
`{"type": "backtest", "summary", "trades", "equity", "daily_returns"}`; lỗi: `{"type": "error", ...}` (0 lỗi ở mọi nhóm).

## 2. Toàn vẹn

`tests/test_ssi_quant_parity.py::test_golden_files_unchanged` kiểm sha256 phần JSON của từng file bằng manifest
(và hằng số ghim cho `fa_closes`), và không có file thừa/thiếu. **Không sửa tay file golden.** Chụp lại với cùng
phiên bản gói sẽ ghi đè thư mục `vnstock_quant-<version>`; khi đó manifest đổi theo, còn test so khớp báo mọi đáp
án thay đổi. Phiên bản gói mới tạo thư mục mới (đổi `GOLDEN` trong test khi chuyển sang).

## 3. Chụp lại (chỉ khi tài khoản tài trợ còn hạn, trước 21/03/2027)

Workflow chụp **chỉ chạy khi bấm tay**, không tự chạy theo push, để bộ đáp án không bị ghi đè ngoài ý muốn.

1. Tạo nhánh làm việc từ `main`; sửa `scripts/capture_vnstock_quant_golden.py` (nhóm, mã, biến thể) nếu cần; push nhánh.
2. GitHub → Actions → **vnstock_quant golden capture** → Run workflow → chọn nhánh vừa push (không chọn `main`:
   job tự bỏ qua trên `main`). Hai ô nhập:
   - `groups`: các nhóm cần chụp, cách nhau dấu phẩy (mặc định tất cả:
     `inputs,ta,candles,features,risk,fa,portfolio,micro,prices,backtest`);
   - `inputs_source`: `live` (mặc định: lấy release SSI mới nhất, viết lại `inputs` và manifest) hoặc `frozen`
     (chụp bổ sung trên `inputs.json.gz` đang có, §4).
3. Workflow cài gói bằng secret của repo (`VNSTOCK_API_KEY`, `VNSTOCK_DEVICE_ID`), kiểm hạng tài khoản, chụp trên raw
   release SSI mới nhất và tự commit vào `foundation/quant/golden/vnstock_quant-<version>/` trên nhánh đó.
4. Pull nhánh. Nếu đầu vào FA đổi: dựng lại `fa_closes.json.gz` từ release ghi trong manifest mới và cập nhật
   `FA_CLOSES_SHA256` trong test.
5. Chạy `python -m unittest tests.test_ssi_quant_parity`; cập nhật `KNOWN_DIFFERENCES` / số đếm nếu đầu vào đổi,
   ghi lý do vào spec; mở PR.

Sau mốc hết hạn, golden hiện có vẫn dùng được vô thời hạn: test chạy offline, không cần gói.

## 4. Chụp bổ sung trên đầu vào đóng băng

Khi chỉ cần thêm hoặc chụp lại một nhóm mà **không đổi đầu vào** (để các nhóm cũ vẫn khớp), chạy workflow với
`inputs_source = frozen` và `groups` chỉ gồm nhóm đó (ví dụ `portfolio,backtest`). Script đọc nến 9 mã và
VN-Index từ `inputs.json.gz`, không gọi nguồn dữ liệu; từ chối nhóm `inputs` và `fa` (cần dữ liệu sống). Manifest
giữ nguyên danh tính lần chụp gốc (`captured_at`, `raw_release_id`), chỉ cập nhật `files`/`counts` của nhóm được
chụp và thêm `supplements.<nhóm> = {captured_at, reference_version, entitlement_tier, inputs: "frozen inputs.json.gz"}`.

Đã dùng: `portfolio` và `backtest`, 2026-12-23T10:47:51Z (bản 1.3.0, hạng silver). Lần đầu chụp `backtest` mất
giá trị của các phần tử lồng nhau (danh sách sự kiện, bảng con); đã sửa hàm đóng gói (`tree`) và chụp lại cả hai
nhóm, mọi giá trị có mặt.

Đã dùng (ADR-042): `strategy` 2026-12-24T01:50:57Z (46 đáp án: 19 bảng luật DSL, kiểm nhân quả, quét tham số,
walk-forward, 9 lượt danh mục nhiều mã, 4 nhà đầu tư quỹ) và `strategy_runs` 2026-12-24T01:53:57Z (21 lượt chạy đơn
của các task quét, đủ bảng giao dịch). 0 lỗi, hạng silver, dùng khoảng 100 lượt trong hạn mức 1.000/ngày.
