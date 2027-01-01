# GitHub serving cho dashboard

## Nhánh màn hình (ADR-054, ADR-055, ADR-056)

| Nhánh | Nội dung | Ai ghi |
|---|---|---|
| `serving-ssi` | `output/serving/ssi/current/` bản mới nhất, kèm bản nén của `dashboard.json`, các file Lịch sử và Phân tích; `tickers/` là file nhỏ từng mã cho trợ lý AI, web không đọc (ADR-082) | `ssi_e2e_production.yml` |
| `serving-gen6` | `output/serving/vnstock6/` bản mới nhất, kèm bản nén của các file Lịch sử | `gen6_e2e_production.yml` |

- Mỗi nhánh chỉ có một commit. Lượt chạy sau thay cả nhánh, cùng một lần đẩy với sổ cái trên `main`.
- Dashboard đọc màn hình ở hai nhánh này (ADR-055); sổ cái và các file còn lại ở `main`.
- `main` không nhận màn hình nữa (ADR-056), trừ `output/serving/ssi/current/today/ssi-v4.17-independent.json` cho hai luồng Zalo trên n8n.
- Lấy màn hình về thư mục repo đang mở: `python3 -m scripts.serving_branch restore ssi gen6`. Các file này nằm trong `.gitignore` nên không bị commit nhầm. Chạy `npm test` của web cần bước này trước.
- Xem một file không cần lấy về: `https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/metadata.json`. Link theo tên nhánh có thể chậm tới 5 phút so với lượt mới nhất.
- Đẩy hỏng thì cả sổ lẫn màn hình đều giữ nguyên bản trước và lượt chạy báo đỏ. Số gốc đã lưu từ trước, nên chạy lại đúng bản thu đó là đủ.
- Lỡ xóa nhánh thì không mất dữ liệu: lượt chạy kế tiếp tạo lại từ sổ cái.

## Đường cũ v2/v4

> **Đường cũ, không còn chạy.** Tài liệu này mô tả màn hình v2/v4 đọc từ `output/serving/current`, lần dựng cuối 10/11/2026. Dashboard hiện đọc `output/serving/ssi/current` và `output/serving/vnstock6/current` (ADR-052). Thư mục cũ đã rời bản hiện tại của `main`, còn ở commit `bab9295113e108a9b778c58c8a04b21883f4ddee` ([DATA_RETENTION.md](DATA_RETENTION.md), ADR-053).

Kiến trúc này giữ Supabase cho Auth và nguồn dữ liệu vận hành. GitHub chỉ chứa snapshot JSON đọc nhanh; mọi lỗi hoặc release thiếu file đều tự fallback về Supabase. Các workflow run/scoring hiện tại không bị thay đổi.

## Luồng vận hành

1. Chạy workflow thủ công **Build dashboard serving snapshots** sau khi muốn cập nhật bản GitHub.
2. Script đọc Supabase ở chế độ read-only, ghi vào staging, kiểm tra JSON/kích thước/hash rồi mới đổi `current` và giữ một bản `previous`.
3. Workflow chỉ commit `output/serving`; nếu có cấu hình revalidate thì Vercel bỏ cache cũ.
4. Owner dùng công tắc `Supabase / GitHub` trên dashboard để đối chiếu. Cookie chỉ áp dụng cho trình duyệt đó; mặc định vẫn là `DASHBOARD_DATA_SOURCE`.

## Secrets và biến môi trường

- GitHub Actions: `NEXT_PUBLIC_SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`.
- Tùy chọn revalidate: `DASHBOARD_REVALIDATE_URL` (URL `/api/revalidate`) và `DASHBOARD_REVALIDATE_SECRET`.
- Vercel: `DASHBOARD_DATA_SOURCE=supabase`, `GITHUB_SERVING_BASE_URL` trỏ tới thư mục raw `output/serving/current` và `DASHBOARD_REVALIDATE_SECRET`.

Service-role key chỉ nằm trong GitHub Actions/Vercel server environment, không dùng tiền tố `NEXT_PUBLIC_` và không được ghi vào snapshot.

## Kiểm tra trước khi chuyển mặc định

- Mở lần lượt Today, Buy, Phân tích, Lịch sử và IC ở cả hai nguồn.
- Đối chiếu version, ngày run, số dòng và một số mã mẫu.
- Kiểm tra `manifest.json`, đặc biệt `bytes` và `sha256`.
- Giữ Supabase làm mặc định ít nhất vài chu kỳ; GitHub có thể được chọn thủ công ngay từ đầu.

## Khôi phục

Đổi công tắc về Supabase là khôi phục tức thời. Nếu release GitHub lỗi, ứng dụng cũng fallback tự động. Bản `output/serving/previous` được giữ để điều tra/khôi phục dữ liệu mà không cần đụng vào các run.
