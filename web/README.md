# VNStock Signals Dashboard

Dashboard Next.js 16 (App Router) + TypeScript + Tailwind. Số đọc thẳng từ GitHub, nơi pipeline Python đăng lên; Supabase chỉ dùng cho đăng nhập và cài đặt của owner. Trang mở đầu là `/ssi/today`; Gen 6 giữ các đường dẫn không có `/ssi`.

## Chạy local

```bash
cp .env.local.example .env.local
npm ci
npm run dev
```

Các biến `NEXT_PUBLIC_*` (URL, anon key, email owner) đi ra trình duyệt nên không được chứa bí mật. `SUPABASE_SERVICE_ROLE_KEY` và `GITHUB_TOKEN` chỉ cho `/api/promote` ở phía máy chủ, không bao giờ dùng trong code chạy trên trình duyệt.

## Kiểm tra

```bash
npm run lint
npm run typecheck
npm test
npm run build
# lint + typecheck + build, không gồm test
npm run check
```

CI (`.github/workflows/web_ci.yml`) chạy cả bốn bước khi thay đổi chạm `web/` hoặc các file cấu hình mà web đọc.

## Dữ liệu và cache

- Số đọc thẳng từ GitHub ở commit mới nhất của nhánh giữ nó (ADR-052, ADR-055): màn hình SSI ở `serving-ssi`, màn hình Gen 6 ở `serving-gen6`, sổ cái và phần còn lại ở `main`. Máy chủ hỏi commit tối đa 15 giây một lần, nên số mới lên trang trong khoảng 15 giây sau khi pipeline xuất bản, không cần dựng lại web.
- Mọi màn hình của một trang đọc ở cùng một commit. File ở một commit không đổi nên được giữ lâu.
- `npm test` đọc màn hình thật trong `output/serving/`. Lấy về trước bằng `python3 -m scripts.serving_branch restore ssi gen6`, chạy ở thư mục gốc của repo (ADR-056).
- Supabase chỉ còn dùng cho đăng nhập và cài đặt.
- `POST /api/revalidate` (bearer token `REVALIDATE_SECRET`; phía GitHub Actions là secret `DASHBOARD_REVALIDATE_SECRET`) chỉ còn tác dụng khi web phải đọc theo tên nhánh vì không hỏi được commit.

## Deploy

Project được deploy từ nhánh `main` lên Vercel. Commit chỉ có số không làm dựng lại web (`ignoreCommand` trong `vercel.json`). `vercel.json` đặt Functions tại region Tokyo (`hnd1`) để gần Supabase hơn.

Từ 2026-11-27, tab `/ssi/history` ghép SSI-native với lịch sử Gen 6 còn thiếu theo symbol-date. Row tham chiếu luôn giữ provenance Gen 6, có nhãn vàng và không đi vào score/outcome/IC của SSI.

## Phép so Gen 6 và SSI

`/api/dashboard-parity` và trang `/vnstock6` so hai bên trên chính số mà dashboard đang hiện. Danh sách số được so nằm ở `config/gen6_ssi_parity.json`, dùng chung với bước đo trong pipeline (ADR-072). Không chép danh sách này vào code web.

## Bảng Supabase cũ

Các bảng `v4_*` dừng cập nhật từ 10/11/2026. Code đọc chúng (ví dụ `v4_signals`, `v4_dashboard_version_summary`, `v4_analysis_diagnostics_snapshot`) chỉ chạy với nguồn `supabase`, nguồn mà web không còn nhận. Hai ngoại lệ:

- Trang `/ic` của Gen 6 mượn bảng IC cũ khi không đọc được file IC trên GitHub, và ghi rõ trên trang đó là số cũ.
- `v4_scoring_configs` vẫn nhận đề xuất do nút Promote lưu; không bộ chấm điểm nào đọc bảng này.
