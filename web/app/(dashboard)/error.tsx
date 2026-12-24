"use client";

import { useRouter } from "next/navigation";
import { useEffect, useTransition } from "react";

// Error boundary cho các trang dashboard: thay màn hình trắng "Application error"
// bằng thông báo đọc được + nút thử lại. Lỗi phía client: error.message là lỗi thật. Lỗi phía máy chủ:
// React giấu nội dung và chỉ gửi digest, dùng để tìm đúng dòng trong log Vercel.
export default function DashboardError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const router = useRouter();
  const [retrying, startRetry] = useTransition();
  // reset() chỉ vẽ lại bản trình duyệt đang giữ. Khi máy chủ không đọc được dữ liệu, bản đó vẫn là
  // bản lỗi, nên phải xin máy chủ dựng lại trang trong cùng một lượt.
  const retry = () => startRetry(() => {
    router.refresh();
    reset();
  });

  useEffect(() => {
    // Log ra console để có stack đầy đủ khi cần soi.
    console.error("[dashboard error]", error);
  }, [error]);

  return (
    <div className="mx-auto max-w-lg px-4 py-16 text-center">
      <div className="text-3xl">⚠️</div>
      <h1 className="mt-3 text-lg font-semibold">Có lỗi khi hiển thị trang</h1>
      <p className="mt-1 text-sm text-[var(--color-muted)]">
        Thử tải lại. Nếu vẫn lỗi, chụp màn hình phần chi tiết bên dưới gửi lại giúp nhé.
      </p>

      <div className="mt-4 flex justify-center gap-2">
        <button
          onClick={retry}
          disabled={retrying}
          className="min-h-[40px] rounded-md bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white active:opacity-80 disabled:opacity-60"
        >
          {retrying ? "Đang tải lại…" : "↻ Thử lại"}
        </button>
        <button
          // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- tải lại cả trang là chủ ý: xóa sạch trạng thái lỗi trong trình duyệt
          onClick={() => { if (typeof window !== "undefined") window.location.href = "/buy"; }}
          className="min-h-[40px] rounded-md border border-[var(--color-border)] px-4 py-2 text-sm font-medium active:bg-black/5 dark:active:bg-white/5"
        >
          Về trang Mua
        </button>
      </div>

      <details className="mt-5 text-left">
        <summary className="cursor-pointer select-none text-xs text-[var(--color-muted)]">Chi tiết lỗi (để gửi lại)</summary>
        <pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap break-words rounded-md border border-[var(--color-border)] bg-black/[0.03] p-2 text-left text-[11px] dark:bg-white/[0.05]">
{error?.digest
  ? `Máy chủ không dựng được trang này. Mã tra cứu: ${error.digest}`
  : String(error?.message || "(không có message)")}
        </pre>
      </details>
    </div>
  );
}
