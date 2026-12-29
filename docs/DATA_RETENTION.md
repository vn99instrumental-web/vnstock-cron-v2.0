# Chính sách lưu trữ dữ liệu dashboard

Cập nhật: 2026-12-29.

## Mục tiêu

Giữ đủ sổ điểm và số gốc để dựng lại mọi màn hình và soát lại mọi phép tính, trong khi bản hiện tại của repo đủ nhẹ để mỗi lượt chạy tải nhanh. Dữ liệu chấm điểm nằm trong Git; Supabase chỉ còn giữ tài khoản đăng nhập, cài đặt của owner và các đề xuất cấu hình do nút Promote lưu.

## Dữ liệu trong Git: phần đang dùng và phần lưu trữ (ADR-053, ADR-056)

Không có dữ liệu nào bị xóa khỏi Git. Từ 25/12/2026 bản hiện tại của `main` chỉ mang phần đang dùng:

| Ở đâu | Gồm những gì |
|---|---|
| Bản hiện tại của `main`, đủ mọi ngày | Sổ SSI (`output/history/ssi-independent`), sổ Gen 6 (`output/history/vnstock6`), số gốc SSI từ phiên 01/12 (`output/ssi/raw`), giá `output/ohlc` |
| Nhánh `serving-ssi` và `serving-gen6`, chỉ bản mới nhất | Màn hình của dashboard. Bản cũ không giữ vì dựng lại được từ sổ và số gốc ở dòng trên ([GITHUB_SERVING.md](GITHUB_SERVING.md)) |
| Lịch sử của `main` tới ADR-056 (25/12/2026) | Màn hình của mọi lượt chạy trước đó |
| Commit lưu trữ `bab9295113e108a9b778c58c8a04b21883f4ddee`, nằm trong lịch sử `main` | Sổ v2/v4 (`v2f_predictions*`, `v2f_outcomes*`, `predictions*`), màn hình v2/v4 (`output/serving/current`), kho `output/shared-raw`: 972 file, 798 MiB, lần ghi cuối từ 06/06 đến 01/12/2026 |

Lấy lại một thư mục cũ, ví dụ sổ v4, vào bản làm việc trên máy (thay tên thư mục ở cuối dòng thứ hai nếu cần thư mục khác):

```bash
git fetch --depth=1 origin bab9295113e108a9b778c58c8a04b21883f4ddee
git restore --source=bab9295113e108a9b778c58c8a04b21883f4ddee --worktree -- output/history/v2f_predictions_v4
```

- Số gốc của ba phiên SSI đầu tiên cũng ở commit lưu trữ. Sổ SSI của 26, 27 và 30/11 trỏ tới bốn bản thu trong
  `output/shared-raw/ssi-fhsc/releases`: `20261127T080622Z-bd6870bd`, `20261130T022608Z-cf686a42`,
  `20261130T072957Z-56679bd0` và `20261129T001625Z-5435e39f` (báo cáo tài chính cho 30/11). Tổng 54 MiB; không chương
  trình nào đọc tới.
- Các thư mục này nằm trong `.gitignore`, nên lấy về để phân tích thì không bị commit lại do nhầm.
- Script phân tích v2/v4 (`scripts/diag_*.py`, `eval_forward_ic.py`, `analyze_marginal_ic.py`, `sync_supabase.py`, `export_*_to_supabase.py`, `backtest/`) cần lấy lại sổ trước khi chạy.
- Commit lưu trữ mất nếu có người viết lại lịch sử `main`. Không làm việc đó.

**Sổ lệnh thô của SSI phải giữ ít nhất 15 phiên gần nhất** trong `output/ssi/raw/releases` (ADR-064). v5.0 so Bid/Ask và tường thanh khoản với mức thường của chính mã, tính từ sổ lệnh của 10 phiên trước; dưới 4 phiên thì hai chỉ báo này bỏ trống. Hiện không chương trình nào xóa thư mục này. Nếu sau này dọn số gốc cũ, chừa lại phần đó.

## Nguyên tắc an toàn

- Không xóa ledger lịch sử trong Git; đây vẫn là nguồn khôi phục lossless. Gỡ khỏi bản hiện tại thì được, miễn là không viết lại lịch sử và ghi rõ commit còn đủ (ADR-053).
- Không đụng tới bảng của ứng dụng khác trong Supabase project dùng chung.

## Độ mới của dashboard

- Web hỏi commit mới nhất tối đa 15 giây một lần rồi đọc thẳng file ở commit đó (ADR-052, ADR-055). Số mới lên trang trong khoảng 15 giây sau khi pipeline đăng, không cần dựng lại web.
- `/api/revalidate` cần cùng một giá trị secret ở Vercel (`REVALIDATE_SECRET`) và GitHub Actions (`DASHBOARD_REVALIDATE_SECRET`). Nó chỉ còn tác dụng khi web không hỏi được commit và phải đọc theo tên nhánh.

## Supabase: đường cũ, dừng từ 10/11/2026

> Từ đây trở xuống là biên bản của bản sao v4 trên Supabase, giữ để tra cứu. Lần ghi cuối là 10/11/2026; workflow ghi (`sync_data_daily.yml`) đã vào `.github/workflows-archive/`. Không trang nào còn cần các bảng `v4_*`, trừ hai chỗ: `v4_scoring_configs` nhận đề xuất của nút Promote, và trang `/ic` của Gen 6 mượn bảng IC cũ khi không đọc được file IC trên GitHub. Giữ nguyên các bảng này; muốn xóa phải có owner duyệt.

### Phạm vi dữ liệu nóng

- Scoring version được giữ trên dashboard: `v4.19-shadow`, `v4.18`, `v4.17`, `v4.8`, `v4.1`, `v2.3`.
- Đồng bộ hằng ngày chỉ nên ghi các version trên; version thử nghiệm khác không được tiếp tục nhân bản vào Supabase.
- OHLC phục vụ tab Phân tích được làm mới theo cửa sổ 45 ngày và giữ tối đa 900 ngày để đủ EMA200/biểu đồ.
- Ledger trong Git vẫn là nguồn dữ liệu gốc để có thể khôi phục hoặc backfill.

### Snapshot dung lượng

Ngày 2026-10-14, database dùng khoảng 350 MB (~70% mốc 500 MB). Ba bảng dashboard lớn nhất:

- `v4_signals`: 239 MB
- `v4_outcomes`: 29 MB
- `v4_ohlc`: 28 MB

Chưa cần tách project ngay. Bắt đầu chuẩn bị phương án tách khi vượt 80%; không tự động xóa lịch sử.

#### Dọn dữ liệu production 2026-10-14

- Chỉ giữ 7 version review trong `v4_signals`, `v4_outcomes`, `v4_runs`, `v4_ic_metrics` và `v4_marginal_ic`.
- Xóa 13.160 signal, 5.400 outcome và 64 dòng marginal IC thuộc version không còn phục vụ UI.
- IC ngành chỉ giữ batch `ready` mới nhất; 8 batch cũ (13.376 metric) đã được xóa theo cascade.
- OHLC chỉ giữ 900 ngày: giảm từ 162.448 xuống 81.083 dòng. Khoảng trống sau DELETE được PostgreSQL tái sử dụng; kích thước file vật lý không nhất thiết giảm ngay.

#### Tối ưu serving payload

- Đo thực tế ngày 2026-10-14: `v4_signals` có 93.790 dòng, tổng 243 MB; riêng JSONB `breakdown` có 152 MB dữ liệu logic, trung bình 1.620 byte/dòng. Vì mỗi giá trị nhỏ hơn ngưỡng TOAST mặc định, PostgreSQL giữ phần lớn inline và không nén.
- Ledger prediction JSONL hiện có khoảng 145 MB trước khi tính index/metadata; vì vậy đổi trực tiếp sang CSV không tự đưa toàn bộ dữ liệu xuống dưới 50 MB.
- Từ migration `0029`, sync chỉ ghi projection phục vụ UI và giữ toàn bộ biến số numeric cần cho Phân tích/IC. Thử trên 80.630 dòng thuộc 6 version review giảm payload JSON tuần tự từ 131,2 MB xuống 90,6 MB (31%).
- Bản ghi lossless vẫn nằm trong Git JSONL. Việc archive/xóa các version cũ trong production vẫn cần một đợt maintenance có backup và xác nhận riêng.

### Quy trình kiểm tra hằng tháng

1. Kiểm tra dung lượng database và các bảng lớn nhất trong Supabase.
2. Kiểm tra ngày mới nhất của `v4_runs`, `daily_ohlc`, `v4_outcomes`, `v4_ic_metrics` và IC theo ngành.
3. Đối chiếu số bản ghi theo scoring version; điều tra nếu version đang review không có dữ liệu mới.
4. Chỉ archive/xóa dữ liệu sau khi đã xuất bản sao, kiểm tra số dòng và có phê duyệt rõ ràng.

### Nguyên tắc xóa của đường cũ

- Mỗi lần xuất OHLC chỉ xóa nến cũ hơn 900 ngày; mỗi lần xuất IC ngành chỉ giữ snapshot `ready` mới nhất. Mọi lệnh xóa đều có filter bắt buộc.
- Nếu database tiến gần giới hạn gói Free, ưu tiên tách dashboard sang Supabase project riêng trước khi xóa lịch sử có giá trị.

### Snapshot phục vụ dashboard

- `v4_analysis_diagnostics_snapshot`: ghi đè toàn bộ sau daily sync; không tích lũy lịch sử.
- `v4_dashboard_version_summary`: ghi đè theo version; không tích lũy lịch sử.
- `v4_ic_daily_snapshot`: một dòng cho mỗi ngày × version × factor × horizon, giữ tối đa 400 ngày.
- Snapshot không thay ledger hoặc các bảng nguồn. Nếu refresh lỗi, dashboard vẫn có dữ liệu nguồn/cached trước đó nhưng phần chẩn đoán có thể cũ.
- Chỉ service role được gọi `refresh_v4_dashboard_snapshots()`; anon/authenticated chỉ có quyền đọc các bảng snapshot.

### Retention intraday theo scoring version

- v4.18 và v4.17: giữ toàn bộ snapshot intraday để đối chiếu trạng thái trong ngày.
- v4.19-shadow, v4.8, v4.1, v2.3: mỗi ngày giữ run cuối cùng và thêm run cuối cùng có BUY/STRONG BUY. Cách này giữ đủ breakdown cho tab Mua kể cả khi run đóng cửa không còn tín hiệu BUY, đồng thời không nhân dung lượng intraday cho candidate thử nghiệm.
- Outcomes và runs của các version daily-retention chỉ giữ khi còn liên kết với signal được giữ. Ledger Git vẫn là bản lossless để backfill.
- IC tổng, IC theo ngành và marginal IC được tính từ ledger/daily-last trước khi retention chạy; Vercel đọc các bảng precompute thay vì tính lại từ toàn bộ intraday.
- Hàm prune_v4_legacy_intraday() chỉ cấp quyền thực thi cho service_role; workflow refresh dashboard snapshot và xóa cache trước, sau đó mới chạy retention ở bước maintenance cuối.
- DELETE tạo khoảng trống để PostgreSQL tái sử dụng. Không tự chạy VACUUM FULL vì thao tác đó khóa bảng; autovacuum xử lý reclaim thông thường.

#### Kết quả áp dụng production 2026-10-15

- Bốn version cũ giảm từ 66.330 xuống 11.380 signal; xóa 54.950 snapshot intraday lặp.
- Outcomes liên quan giảm từ 52.618 xuống 8.730; runs giảm từ 655 xuống 97.
- Sau DELETE, kích thước vật lý vẫn khoảng 350 MB vì PostgreSQL giữ page để tái sử dụng. Mục tiêu tức thời là chặn tăng trưởng; autovacuum sẽ thu hồi tuple chết, không chạy VACUUM FULL tự động.

#### Cleanup production 2026-10-15

- Đã xóa 139 dòng v4_runs orphan của v4.17/v4.18; sau cleanup orphan run = 0.
- Không xóa thêm signal, outcome, OHLC hay IC vì toàn bộ phần còn lại có consumer hoặc nằm trong retention đã phê duyệt.
- VACUUM ANALYZE đã chạy cho v4_signals, v4_outcomes và v4_runs; dead tuple = 0. Kích thước vật lý database vẫn khoảng 350 MB và các page trống sẽ được tái sử dụng.
- VACUUM FULL chưa chạy vì cần khóa độc quyền bảng production; chỉ thực hiện trong maintenance window có phê duyệt riêng.

#### Ổn định maintenance và snapshot 2026-10-16

- Retention RPC có `statement_timeout=60s` ở cấp function thay vì kế thừa 8 giây của PostgREST; script có timeout kết nối/đọc riêng và log thời gian từng RPC.
- Anti-join dọn outcome dùng bảng tạm có khóa chính theo `(scoring_version, pred_id)` và bỏ ba phép đếm toàn bảng trước DELETE. Lần chạy production xác minh hoàn tất trong khoảng 13,1 giây.
- Cả weekly, daily và manual sync đều refresh snapshot + revalidate cache trước khi chạy retention. Vì vậy lỗi maintenance không còn chặn dữ liệu dashboard mới.
- `refresh_v4_dashboard_snapshots()` có timeout 60 giây và chỉ refresh phần bắt buộc hằng ngày: factor, split, IC history và version summary. Ma trận factor-pair là thống kê khám phá rất nặng; daily refresh giữ snapshot pair thành công gần nhất thay vì làm fail toàn bộ luồng.
- Lần refresh production sau sửa hoàn tất trong khoảng 5,9 giây: 243 factor rows, 464 split rows, 272 IC-history rows, 7 version summaries; 5.150 pair rows cũ được giữ nguyên.
