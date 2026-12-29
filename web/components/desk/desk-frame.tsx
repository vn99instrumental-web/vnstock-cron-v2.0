"use client";

import "./desk.css";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { SignOutButton } from "@/components/sign-out-button";
import { DEFAULT_DASHBOARD_PATH } from "@/lib/default-route";
import { DESK_COOKIE } from "./desk-cookie";
import { Icon, type IconName } from "./icons";
import { TabBusy, ThemeButton } from "./shell-controls";

interface Tab { path: string; name: string; short?: string; icon: IconName; shared?: boolean; owner?: boolean }

const TABS = [
  { path: "/buy", name: "Mua", icon: "buy" },
  { path: "/phan-tich", name: "Phân tích", icon: "analysis" },
  { path: "/today", name: "Hôm nay", icon: "today" },
  { path: "/history", name: "Lịch sử", icon: "history" },
  { path: "/ic", name: "Chất lượng (IC)", short: "IC", icon: "ic" },
  { path: "/thu-vien", name: "Thư viện chỉ báo", short: "Thư viện", icon: "library", shared: true },
  { path: "/config", name: "Cấu hình", icon: "config", owner: true },
] as const satisfies Tab[];

export type DeskTab = (typeof TABS)[number]["path"];

/** Những gì khung cần biết ngoài tab đang mở. */
export interface Frame { version: string; email: string | null; owner: boolean }

/** Khung v5 mở gần nhất trong lần dùng này, để khung chờ của lần chuyển trang kế tiếp vẽ đúng đầu trang đó. */
let shown: Frame | null = null;

/**
 * Đầu trang và thanh tab của giao diện "Bàn giao dịch" (ADR-067). Khung nằm trong trang, không nằm trong layout:
 * `desk.css` ẩn đầu trang dùng chung khi trang có `data-desk`, nên trang v4 và Gen 6 không đổi. Mọi tab mang theo
 * `?version=` để chuyển tab không rơi về bản mặc định.
 */
export function DeskFrame({ tab, version, email, owner, children }: Frame & { tab: DeskTab; children: ReactNode }) {
  useEffect(() => {
    shown = { version, email, owner };
    document.cookie = `${DESK_COOKIE}=${encodeURIComponent(version)}; path=/; max-age=31536000; samesite=lax`;
  }, [version, email, owner]);

  const query = `?version=${encodeURIComponent(version)}`;
  const tabs = TABS.filter((item: Tab) => !item.owner || owner).map((item: Tab) => ({
    ...item, href: item.owner ? item.path : `${item.shared ? "" : "/ssi"}${item.path}${query}`,
  }));
  const link = ({ path, href, shared }: (typeof tabs)[number]) => ({
    href, prefetch: shared ? undefined : true, "aria-current": path === tab ? "page" as const : undefined,
  });
  // Trang dùng chung (Thư viện) không có bản riêng của Gen 6: mở tab Hôm nay của Gen 6.
  const gen6 = tab === "/thu-vien" ? "/today" : tab;

  return (
    <div className="desk" data-desk>
      <header className="topbar">
        <Link className="brand" href={DEFAULT_DASHBOARD_PATH}>VNStock<span> Signals</span></Link>
        <nav className="tabs wide-only" aria-label="Các tab">
          {tabs.map((item) => <Link key={item.path} {...link(item)}>{item.name}<TabBusy /></Link>)}
        </nav>
        <div className="tools">
          <nav className="seg" aria-label="Bộ tính">
            <span aria-current="true">SSI</span>
            <Link href={gen6}>Gen 6</Link>
          </nav>
          <ThemeButton />
          {email ? (
            <>
              <button type="button" className="iconbtn" aria-label="Tài khoản" popoverTarget="desk-account"><Icon name="account" /></button>
              <div id="desk-account" popover="auto" className="account">
                <b>{email}</b>
                <SignOutButton />
              </div>
            </>
          ) : <Link href="/login" className="textlink">Đăng nhập</Link>}
        </div>
      </header>
      {children}
      <nav className="tabbar phone" aria-label="Các tab">
        {tabs.map((item) => <Link key={item.path} {...link(item)}><Icon name={item.icon} />{item.short ?? item.name}<TabBusy /></Link>)}
      </nav>
    </div>
  );
}

/**
 * Khung chờ của các tab. Trang sắp mở là bản v5 vừa xem thì giữ nguyên đầu trang của v5; còn lại hiện khung chờ dùng
 * chung (`children`). Mở thẳng địa chỉ thì chưa có `shown`, nên máy chủ đưa sẵn bản v5 xem lần trước (`last`).
 */
export function DeskLoading({ last, children }: { last: Frame | null; children: ReactNode }) {
  const [frame] = useState(() => shown ?? last);
  const version = useSearchParams().get("version");
  const path = usePathname().replace(/^\/ssi(?=\/)/, "");
  const tab = TABS.find((item) => item.path === path)?.path;
  if (!frame || !tab || frame.version !== version) return children;
  return (
    <DeskFrame {...frame} tab={tab}>
      <div className="status" />
      <div className="bones" role="status" aria-label="Đang tải"><i /><i /><i /><i /><i /><i /></div>
    </DeskFrame>
  );
}
