# Quy trình hoàn tất task: GitHub → Vercel

Cập nhật: 2026-12-29. Repository `vn99instrumental-web/vnstock-cron-v2.0`; production web là Vercel project `trading-web` thuộc team `hoang-nguyen2`, liên kết GitHub repo này. Production branch là `main`, root app `web`. Git integration của Vercel tự tạo deployment khi commit phù hợp được đẩy lên `main`; không cần một workflow Actions thứ hai gọi `vercel deploy`.

## Checklist cho mỗi task thay đổi repository

1. Hoàn tất thay đổi và chạy CI/test liên quan. Với thay đổi web: lint, typecheck, test (`npm test`), build. Với thay đổi ranh giới Gen 6/SSI: source-boundary tests và kiểm tra provenance. Chỉ ghi PASS khi có bằng chứng.
2. Commit và push branch lên GitHub. Merge PR khi các check liên quan PASS; hoặc push trực tiếp lên `main` nếu task được xử lý theo luồng đó. Lấy SHA thực tế của `origin/main` sau thao tác, không dùng SHA local chưa push.
3. Nếu task thay đổi runtime web, cấu hình deploy hoặc dữ liệu dashboard được đóng gói vào web build, tìm Vercel production deployment của đúng SHA. Chờ `READY`; kiểm tra route/API và UI liên quan trên `https://trading-snapshot-dl.vercel.app`. Nếu `ERROR`, `CANCELED`, hoặc không có deployment phù hợp, task chưa hoàn tất.
4. Nếu task chỉ thay đổi tài liệu, Vercel có thể hủy build bằng Ignored Build Step. Xác nhận commit đã lên `origin/main`, và deployment `READY` gần nhất vẫn là bản đang phục vụ. Ghi rõ là tài liệu đã push nhưng không có build production mới.
5. Với task data pipeline: commit chỉ có số không tạo bản web mới (ADR-052), Vercel hiện `CANCELED` là đúng. Bằng chứng cần có là sổ đã lên `origin/main`, màn hình đã lên `serving-ssi` hoặc `serving-gen6`, và `/api/dashboard-parity` trên production báo release mới trong khoảng 15 giây.
6. Cập nhật `PROJECT_STATE.md` và backlog liên quan nếu trạng thái task thay đổi. Báo cáo cuối gồm commit/PR, CI, deployment ID/trạng thái, kiểm tra live và phần còn pending.

## Trạng thái lúc thiết lập (05/12/2026, giữ làm biên bản)

- `origin/main`: `42993a4141b9091844e6a32dffddc8cf75fd3dd9` (tài liệu). Vercel tạo deployment `dpl_GX9Ld2Lg9Nvi6TLmXmTUGQtsFYJB` nhưng `CANCELED` do Ignored Build Step.
- Production deployment `READY` gần nhất: `dpl_Dkx9MjZTvknnmDxepTHVn1imsH7T` cho commit data `82a81e8ad5f4cee838ec38c63ccff58d03343dc6`.
- Deployment code `READY` cho PR #103: `dpl_B5kPMZdeK3Mb5W4qx3GYzxUAJueV`, merge SHA `c434e457e8ffdb03585979a922e726012896aa21`.
- Lúc đó `/api/dashboard-parity` báo `INPUT_DRIFT` vì Gen 6 và SSI thu số ở hai giờ khác nhau. Từ ADR-018 (21/12/2026) hai bên tính trên cùng một bản số gốc, nên trạng thái đúng sau một lượt đủ hai bên là `PASS`. Lần kiểm 23:28 ICT ngày 29/12/2026: `PASS`, 165 mục mỗi mã, 100 mã, ba bản chấm, 0 chỗ lệch.

## Khi nào Vercel dựng lại web

Từ ADR-052, web đọc số ở commit mới nhất nên chỉ dựng lại khi code web đổi. `ignoreCommand` trong `web/vercel.json` thoát `1` (dựng) khi commit chạm `web/` hoặc `output/industry_map.json`, và thoát `0` (bỏ qua) với commit chỉ có số, tài liệu, script hay số gốc. Màn hình nằm ở nhánh `serving-ssi` và `serving-gen6` (ADR-056); hai nhánh này mang sẵn cài đặt để Vercel không dựng web khi có số mới.

`github.autoJobCancelation: false` để commit số đến ngay sau một PR web không hủy lượt dựng của PR đó. Sau khi gộp PR web, vẫn phải thấy deployment `READY` của đúng SHA.

## Cách kiểm tra nhanh

```powershell
git fetch origin main
git status --short --branch
git rev-parse origin/main
git log -1 --oneline origin/main
```

Trong Vercel, lọc project `trading-web`, target `production`, kiểm tra `meta.githubCommitSha`, `state`, và deployment ID. Dùng đúng SHA để phân biệt commit tài liệu bị ignore với release web mới. Với API protected hoặc yêu cầu đăng nhập, dùng phiên có quyền; không diễn giải lỗi xác thực thành lỗi build.
