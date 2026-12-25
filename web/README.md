# VNStock Signals Dashboard

Dashboard Next.js App Router + TypeScript + Tailwind, đọc dữ liệu public từ Supabase và dùng Supabase Auth cho khu vực owner.

## Chạy local

```bash
cp .env.local.example .env.local
npm ci
npm run dev
```

Các biến public chỉ gồm URL, anon key và owner email. Không đưa Supabase service-role key vào ứng dụng web.

## Kiểm tra

```bash
npm run lint
npm run typecheck
npm run build
# hoặc chạy cả ba
npm run check
```

## Dữ liệu và cache

- Số đọc thẳng từ GitHub ở commit mới nhất của nhánh giữ nó (ADR-052, ADR-055): màn hình SSI ở `serving-ssi`, màn hình Gen 6 ở `serving-gen6`, sổ cái và phần còn lại ở `main`. Máy chủ hỏi commit tối đa 15 giây một lần, nên số mới lên trang trong khoảng 15 giây sau khi pipeline xuất bản, không cần dựng lại web.
- Mọi màn hình của một trang đọc ở cùng một commit. File ở một commit không đổi nên được giữ lâu.
- `npm test` đọc màn hình thật trong `output/serving/`. Lấy về trước bằng `python3 -m scripts.serving_branch restore ssi gen6`, chạy ở thư mục gốc của repo (ADR-056).
- Supabase chỉ còn dùng cho đăng nhập và cài đặt.
- `POST /api/revalidate` (bearer token `REVALIDATE_SECRET`; phía GitHub Actions là secret `DASHBOARD_REVALIDATE_SECRET`) chỉ còn tác dụng khi web phải đọc theo tên nhánh vì không hỏi được commit.

## Deploy

Project được deploy từ nhánh `main` lên Vercel. Commit chỉ có số không làm dựng lại web (`ignoreCommand` trong `vercel.json`). `vercel.json` đặt Functions tại region Tokyo (`hnd1`) để gần Supabase hơn.

Từ 2026-11-27, tab `/ssi/history` ghép SSI-native với lịch sử Gen 6 còn thiếu theo symbol-date. Row tham chiếu luôn giữ provenance Gen 6, có nhãn vàng và không đi vào score/outcome/IC của SSI.

## Lớp dữ liệu phục vụ

- `v4_analysis_diagnostics_snapshot` thay các phép tương quan nặng trên request bằng snapshot nhỏ được tạo sau daily sync.
- `v4_dashboard_version_summary` cung cấp coverage ngày/số dòng theo version để tránh so sánh sai cửa sổ.
- Tab Phân tích có chế độ `Cùng cửa sổ`; tab IC hiển thị toàn bộ version và phạm vi dữ liệu, không dùng hộp chọn version.
