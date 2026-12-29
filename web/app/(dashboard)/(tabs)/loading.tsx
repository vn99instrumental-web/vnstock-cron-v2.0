import { cookies } from "next/headers";
import { DESK_COOKIE } from "@/components/desk/desk-cookie";
import { DeskLoading } from "@/components/desk/desk-frame";
import { getUser, isOwner } from "@/lib/supabase/server";

// Skeleton hiển thị ngay khi chuyển trang (server component đang tải) → đỡ "khựng".
// Trang sắp mở là bản v5 xem gần nhất thì DeskLoading giữ đầu trang của v5 (ADR-067), còn lại hiện khung dưới đây.
export default async function DashboardLoading() {
  const version = (await cookies()).get(DESK_COOKIE)?.value;
  const user = version ? await getUser() : null;
  const last = version ? { version, email: user?.email ?? null, owner: isOwner(user?.email) } : null;
  return (
    <DeskLoading last={last}>
      <div className="animate-pulse space-y-3 py-2">
        <div className="h-6 w-40 rounded bg-black/10 dark:bg-white/10" />
        <div className="flex gap-2">
          <div className="h-16 flex-1 rounded-lg bg-black/5 dark:bg-white/5" />
          <div className="h-16 flex-1 rounded-lg bg-black/5 dark:bg-white/5" />
          <div className="h-16 flex-1 rounded-lg bg-black/5 dark:bg-white/5" />
        </div>
        <div className="h-40 rounded-lg bg-black/5 dark:bg-white/5" />
        <div className="h-64 rounded-lg bg-black/5 dark:bg-white/5" />
      </div>
    </DeskLoading>
  );
}
