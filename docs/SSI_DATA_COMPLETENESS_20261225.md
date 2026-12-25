# Soát độ đủ dữ liệu SSI (25/12/2026)

Owner, 25/12: "tôi chỉ cần ssi đủ dữ liệu". Biên bản này đếm mọi sổ, số gốc và màn hình SSI theo phiên và theo mã,
trên `main` ở `76d254505`, bản thu mới nhất `20261224T163206Z-d980304f` (chốt 24/12).

## Kết quả

| Hạng mục | Đang có | Thiếu |
|---|---|---|
| Sổ điểm (`predictions/`) | 28/29 phiên từ 13/11 đến 24/12, 6.800 dòng, mỗi phiên đủ 100 mã, 0 dòng thiếu điểm hoặc khuyến nghị | 25/11 |
| Kết quả sau 3, 5, 10 phiên | 5.900/5.900, 5.300/5.300, 3.800/3.800 dòng đến hạn có kết quả; tính lại từ giá đóng cửa: 0/15.000 số lệch | — |
| Màn hình Lịch sử | 6.800/6.800 dòng của sổ, 0 số lệch; mỗi bản hiện 29/29 phiên, chỗ chưa có dòng SSI dùng dòng tham chiếu có nhãn | — |
| Bản thu số gốc (`output/ssi/raw/releases`) | 115/115 đúng mã kiểm; 62 bản thu của 9 phiên từ 14/12 không có mã nào lỗi | 26, 27, 30/11 (xem dưới) |
| Giá ngày | VNINDEX và 100 mã, 758 phiên từ 07/12/2023, 73.764 nến | 57 ngày ở 6 mã |
| Trong phiên | 16/16 phiên từ 03/12 đủ 5 lượt; sổ lệnh và nến 5 phút đủ 100 mã ở 51/51 lượt từ 11/12 | sổ lệnh cả 5 lượt ngày 10/12 |
| Băng lệnh | 22, 23, 24/12: 100/100 mã, 100% khối lượng | sáng 21/12 (ngày đầu chạy) |
| Khối ngoại | 33/33 phiên gần nhất, 100 mã | — |
| Tự doanh (FHSC) | 41/52 phiên từ 13/10; 10/10 phiên từ 11/12 | 11 phiên ở mọi mã; 10/12 |
| Báo cáo tài chính | 100 mã; 97 mã đã có quý 3/2026 | quý 3 của HT1, NT2, PC1 |
| Tín hiệu phiên 24/12 | 98/100 mã đủ 17/17 | KDC, SJS mỗi mã 1 tín hiệu |

## Từng chỗ thiếu: nguyên nhân, tác động, cách xử lý

- **25/11.** Bộ SSI ra đời đúng ngày này, bản thu riêng đầu tiên là 27/11. Không dựng lại, vì số gốc trong phiên không
  còn và quy tắc dự án cấm chấm lại lịch sử rồi coi là production. Màn hình dùng dòng tham chiếu có nhãn. 24/11 là ngày
  nghỉ lễ, không mã nào có nến.
- **13/11 đến 23/11** chỉ có v4.18, tính từ nguồn dùng chung trước khi SSI có kho riêng, nên không có bản thu để đối
  chiếu. v4.17 và v4.19 bắt đầu từ 27/11.
- **30/11, 03, 07, 09, 15/12** lấy bản 14:25 làm bản chốt. Với bốn ngày tháng 12, lượt cuối ngày của chính hôm đó chạy
  lúc 15:06 theo lịch cũ, khi SSI chưa có nến trong ngày, nên nhận phiên trước (10/10 lượt từ 02/12 đến 15/12 đều vậy);
  lượt hôm sau không ghi lại sổ của phiên cũ. 30/11 nằm ở kho cũ, chưa dò riêng. Kết quả vẫn đo từ giá đóng cửa thật. Từ
  16/12, 7/7 phiên có bản 15:00.
- **Số gốc của 26, 27, 30/11** nằm trong kho `output/shared-raw` cũ, tức trong lịch sử Git, không ở bản hiện tại. Cách
  lấy lại: [DATA_RETENTION.md](DATA_RETENTION.md).
- **57 ngày giá.** 52 ngày là lúc cổ phiếu chuyển từ UPCoM sang HOSE nên không giao dịch: BSR 8, GEE 18, MCH 5, NAB 6,
  TAL 8, VTP 7 (đối chiếu với ngày giao dịch cuối và đầu mà báo chí đăng). 5 ngày còn lại (GEE 17/04 và 28/11/2024; TAL
  10/09, 25/10 và 28/10/2024) chưa đối chiếu được; quanh các ngày đó có phiên hai mã chỉ khớp vài trăm cổ phiếu.
- **Tự doanh.** FHSC không trả số của 14, 15, 22, 26, 28/10; 13, 18, 20, 25, 26/11 và 03/12 cho bất kỳ mã nào, trong mọi
  lần trả lời đang lưu có phủ ngày đó (31 bản thu SSI và 6 bản thu cũ). 10/12 từng có số ở 70 mã trong một lần trả lời ngày 11/12, các
  lần sau không còn. Gen 6 cũng lấy tự doanh từ FHSC nên không có nguồn thứ hai.
  - Tác động đo được: 20 dòng gần nhất đang trải 25 đến 27 phiên thật. Tính lại với đúng 20 phiên cho 21, 22, 23 và
    24/12: 0/400 tín hiệu và 0/400 khuyến nghị thay đổi.
  - Cửa sổ 20 dòng sẽ liền mạch khoảng 08/01/2027 nếu FHSC không bỏ thêm phiên nào.
  - Chưa hỏi lại FHSC từng ngày một, nên chưa biết có lấy lại được không.
  - Số của một phiên thường ra vào sáng hôm sau. Trong 10 lượt thu sau 23:00 từ 08/12 đến 25/12, 9 lượt chưa có mã nào cho
    phiên trong ngày; riêng 24/12 có 52 mã. Vì vậy điểm chốt ngày dùng tự doanh trễ một phiên, owner đã chấp nhận (E9.15).
- **HT1, NT2, PC1.** FHSC chưa có quý 3/2026; lượt cuối ngày hỏi lại mỗi tối. Ba mã đang dùng bốn quý tới quý 2.
- **KDC, SJS (24/12).** KDC đóng cửa đúng 50,0 suốt 25 phiên nên dải Bollinger rộng bằng 0. SJS có quá ít lệnh khớp để
  tính tường lệnh. Cả hai là đặc điểm của cổ phiếu, không phải mất số.

## Đã bù

Sổ ảnh chụp trong phiên (`intraday/2026-12-24.jsonl`) thiếu ba lượt 09:35, 10:35, 11:25 vì tính năng này lên production
giữa trưa 24/12. Nạp lại từ màn hình đã đăng lúc đó bằng `scripts/ssi_intraday_snapshot_backfill.py`: thêm 9 dòng (894
bản ghi, 0 số lệch so với màn hình), các dòng cũ giữ nguyên. Sổ này chỉ dùng để đo độ ổn định trong phiên, không vào điểm.
