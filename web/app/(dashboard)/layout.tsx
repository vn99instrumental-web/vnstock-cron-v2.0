import Link from "next/link";
import { Suspense } from "react";
import { Nav, MobileNav } from "@/components/nav";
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
          <Link href="/today" className="flex shrink-0 items-center gap-1.5">
            <span className="grid h-5 w-5 place-items-center rounded-md bg-[var(--color-accent)] text-[10px] font-bold text-white">V</span>
            <span className="hidden text-[13px] font-semibold sm:inline">VNStock Signals</span>
          </Link>

          {/* Nav ngang chỉ hiện desktop; mobile dùng bottom tab bar */}
          <div className="hidden min-w-0 flex-1 overflow-x-auto md:block">
            <Nav isOwner={owner} />
          </div>
          <div className="flex-1 md:hidden" />

          {/* Version badge: chỉ hiện từ lg (1024px). Ở 640–1023px badge cộng nav làm đầu trang tràn ngang
              (đo 23/12: 138px Gen 6, 222px SSI ở 640px). Trang nào cũng có ô chọn scoring version riêng. */}
          <div className="hidden shrink-0 lg:block">
            <Suspense fallback={<span className="text-xs text-[var(--color-muted)]">…</span>}>
              <VersionBadge />
            </Suspense>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 text-xs text-[var(--color-muted)] sm:gap-2">
            <VersionToggleV2 />
            <ThemeToggle />
            {user ? (
              <>
                <span className="max-w-[92px] truncate sm:max-w-[160px]" title={user.email ?? ""}>{owner ? "👤 " : ""}{user.email}</span>
                <SignOutButton />
              </>
            ) : (
              <Link href="/login" className="text-[var(--color-accent)] hover:underline">Đăng nhập</Link>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1400px] flex-1 px-3 py-2 pb-24 md:px-5 md:py-2 md:pb-5">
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
    </div>
  );
}
