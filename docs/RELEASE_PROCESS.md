# Quy trình hoàn tất task: GitHub → Vercel

Cập nhật: 2026-12-08. Repository `vn99instrumental-web/vnstock-cron-v2.0`; production web là Vercel project `trading-web` thuộc team `hoang-nguyen2`, liên kết GitHub repo này. Production branch là `main`, root app `web`. Git integration của Vercel tự tạo deployment khi commit phù hợp được đẩy lên `main`; không cần một workflow Actions thứ hai gọi `vercel deploy`.

## Checklist cho mỗi task thay đổi repository

1. Hoàn tất thay đổi và chạy CI/test liên quan. Với thay đổi web: lint, typecheck, build. Với thay đổi ranh giới Gen 6/SSI: source-boundary tests và kiểm tra provenance. Chỉ ghi PASS khi có bằng chứng.
2. Commit và push branch lên GitHub. Merge PR khi các check liên quan PASS; hoặc push trực tiếp lên `main` nếu task được xử lý theo luồng đó. Lấy SHA thực tế của `origin/main` sau thao tác, không dùng SHA local chưa push.
3. Nếu task thay đổi runtime web, cấu hình deploy hoặc dữ liệu dashboard được đóng gói vào web build, tìm Vercel production deployment của đúng SHA. Chờ `READY`; kiểm tra route/API và UI liên quan trên `https://trading-snapshot-dl.vercel.app`. Nếu `ERROR`, `CANCELED`, hoặc không có deployment phù hợp, task chưa hoàn tất.
4. Nếu task chỉ thay đổi tài liệu, Vercel có thể hủy build bằng Ignored Build Step. Xác nhận commit đã lên `origin/main`, và deployment `READY` gần nhất vẫn là bản đang phục vụ. Ghi rõ là tài liệu đã push nhưng không có build production mới.
5. Với task data pipeline, phân biệt GitHub Actions publication commit, Vercel build và cache revalidation. Mọi commit thay `output/serving` cần production deployment `READY` của đúng SHA; revalidation thành công không thay thế bằng chứng deploy.
6. Cập nhật `PROJECT_STATE.md` và backlog liên quan nếu trạng thái task thay đổi. Báo cáo cuối gồm commit/PR, CI, deployment ID/trạng thái, kiểm tra live và phần còn pending.

## Trạng thái xác minh lúc thiết lập

- `origin/main`: `42993a4141b9091844e6a32dffddc8cf75fd3dd9` (tài liệu). Vercel tạo deployment `dpl_GX9Ld2Lg9Nvi6TLmXmTUGQtsFYJB` nhưng `CANCELED` do Ignored Build Step.
- Production deployment `READY` gần nhất: `dpl_Dkx9MjZTvknnmDxepTHVn1imsH7T` cho commit data `82a81e8ad5f4cee838ec38c63ccff58d03343dc6`.
- Deployment code `READY` cho PR #103: `dpl_B5kPMZdeK3Mb5W4qx3GYzxUAJueV`, merge SHA `c434e457e8ffdb03585979a922e726012896aa21`.
- Live `/api/dashboard-parity` hiện báo `INPUT_DRIFT` vì Gen 6 và SSI dùng observation khác giờ. Đó là gate parity còn pending, không phải lỗi deploy.

## Ignored Build Step cho output serving

Vercel chạy ignore command từ root app `web`. Lệnh cũ `git diff HEAD^ HEAD --quiet -- .` chỉ thấy thay đổi trong `web`, nên Gen 6 data commit `29bd2de2191604227242d6fa1dea271e7e74033f` đã bị `CANCELED` dù GitHub publish và revalidate thành công. `web/vercel.json` quy định lệnh kiểm tra từ Git root cho cả `web` và `output/serving`:

```sh
git -C "$(git rev-parse --show-toplevel)" diff HEAD^ HEAD --quiet -- web output/serving
```

Exit `1` khi hai đường này thay đổi để build tiếp; exit `0` cho commit chỉ sửa docs, script hoặc raw không phục vụ dashboard. Lệnh đã được kiểm trên Gen 6 data commit (exit `1`) và PR #107 code-only merge (exit `0`). Sau thay đổi cấu hình, vẫn phải đối chiếu một deployment data thật `READY` trước khi coi cơ chế đã xác minh production.

## Cách kiểm tra nhanh

```powershell
git fetch origin main
git status --short --branch
git rev-parse origin/main
git log -1 --oneline origin/main
```

Trong Vercel, lọc project `trading-web`, target `production`, kiểm tra `meta.githubCommitSha`, `state`, và deployment ID. Dùng đúng SHA để phân biệt commit tài liệu bị ignore với release web mới. Với API protected hoặc yêu cầu đăng nhập, dùng phiên có quyền; không diễn giải lỗi xác thực thành lỗi build.
