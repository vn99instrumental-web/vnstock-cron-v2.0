import Link from "next/link";
import { Suspense } from "react";
import { Nav, MobileNav } from "@/components/nav";
import { NavigationHeartbeat } from "@/components/navigation-heartbeat";
import { VersionBadge } from "@/components/version-badge";
import { SignOutButton } from "@/components/sign-out-button";
import { ThemeToggle } from "@/components/theme-toggle";
import { VersionToggleV2 } from "@/components/version-toggle-v2";
import { ConditionalGen6Notice } from "@/components/conditional-gen6-notice";
import { ConditionalSsiNotice } from "@/components/conditional-ssi-notice";
import { CalculationStatusNotice } from "@/components/calculation-status-notice";
import { Vnstock6SourceNotice } from "@/components/vnstock6-source-notice";
import { getDashboardDataSource } from "@/lib/data-source/source";
import { getUser, isOwner } from "@/lib/supabase/server";
import { DEFAULT_DASHBOARD_PATH } from "@/lib/default-route";

export default async function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const user = await getUser();
  const owner = isOwner(user?.email);
  const dataSource = await getDashboardDataSource();

  return (
    <div className="flex min-h-screen flex-col">
      {/* Top bar */}
      <header className="sticky top-0 z-20 border-b border-[var(--color-border)] bg-[var(--color-surface)]/95 shadow-sm backdrop-blur">
        <div className="mx-auto flex max-w-[1400px] items-center gap-2 px-3 py-1.5 md:px-5">
          <Link href={DEFAULT_DASHBOARD_PATH} className="flex shrink-0 items-center gap-1.5">
            <span className="grid h-5 w-5 place-items-center rounded-md bg-[var(--color-accent)] text-[10px] font-bold text-white">V</span>
            <span className="hidden text-[13px] font-semibold sm:inline lg:hidden xl:inline">VNStock Signals</span>
          </Link>

          {/* Nav ngang từ lg (1024px); dưới lg dùng thanh tab dưới đáy. Nav giữ bề rộng nội dung (không co trước),
              chỉ cuộn ngang khi thật sự thiếu chỗ. Đo 23/12 ở 1600px: lề 40 + logo 130 + nav 476 (+89 mục Cấu hình
              của owner) + cụm phải 435 → owner cần 1.186px; trước đây nav bị cắt ở laptop 1024–1366px. */}
          <div className="hidden min-w-0 shrink overflow-x-auto lg:block">
            <Nav isOwner={owner} />
          </div>
          <div className="flex-1" />

          {/* Version badge: chỉ hiện từ 2xl (1536px) và co lại trước nav khi thiếu chỗ (shrink lớn, tự rút gọn).
              Badge SSI rộng 260px; hàng đầu trang tối đa 1.400px nên owner trên SSI vẫn thiếu ~54px ở 2xl.
              shrink-[1000]: khi thiếu chỗ, flex chia phần co theo shrink × bề rộng; với 50 nav vẫn gánh ~4% (đo 23/12:
              owner trên SSI ở 1600px mục Cấu hình bị cắt ~3px), với 1000 nav gánh <0,3%. Trang nào cũng có ô chọn scoring version riêng. */}
          <div className="hidden min-w-0 shrink-[1000] 2xl:block">
            <Suspense fallback={<span className="text-xs text-[var(--color-muted)]">…</span>}>
              <VersionBadge />
            </Suspense>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 text-xs text-[var(--color-muted)] sm:gap-2">
            <VersionToggleV2 />
            <ThemeToggle />
            {user ? (
              <>
                <span className="max-w-[92px] truncate sm:max-w-[160px] lg:max-w-[96px] 2xl:max-w-[160px]" title={user.email ?? ""}>{owner ? "👤 " : ""}{user.email}</span>
                <SignOutButton />
              </>
            ) : (
              <Link href="/login" className="text-[var(--color-accent)] hover:underline">Đăng nhập</Link>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1400px] flex-1 px-3 py-2 pb-24 md:px-5 md:py-2 lg:pb-5">
        {dataSource === "vnstock6" ? (
          <>
            <ConditionalGen6Notice><Vnstock6SourceNotice /></ConditionalGen6Notice>
            <ConditionalGen6Notice><CalculationStatusNotice engine="gen6" /></ConditionalGen6Notice>
            <ConditionalSsiNotice><CalculationStatusNotice engine="ssi" /></ConditionalSsiNotice>
          </>
        ) : null}
        {children}
      </main>
      <MobileNav isOwner={owner} />
      <NavigationHeartbeat />
    </div>
  );
}
