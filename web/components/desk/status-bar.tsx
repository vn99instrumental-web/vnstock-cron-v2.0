"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition, type ReactNode } from "react";

export interface VersionOption { version: string; label: string }

/** Ô chọn bản chấm điểm: chọn bản khác thì mở lại trang này với bản đó. Lựa chọn có `version` rỗng mở trang không kèm bản. */
export function VersionSelect({ name, route, version, versions, keep = {} }: {
  name: string;
  route: string;
  version: string;
  versions: readonly VersionOption[];
  /** Tham số khác đang có trên URL, giữ lại khi đổi bản. */
  keep?: Readonly<Record<string, string>>;
}) {
  const router = useRouter();
  const [loading, startLoading] = useTransition();
  const open = (next: string) => {
    const query = Object.entries({ version: next, ...keep }).filter(([, value]) => value);
    startLoading(() => router.push(query.length ? `${route}?${new URLSearchParams(query)}` : route));
  };
  return (
    <>
      <label className="sr" htmlFor="desk-version">{name}</label>
      <select id="desk-version" className="field version" value={version} aria-busy={loading} onChange={({ target }) => open(target.value)}>
        {versions.map((option) => <option key={option.version} value={option.version}>{option.label}</option>)}
      </select>
    </>
  );
}

/** Dòng tình trạng dưới đầu trang: đang xem gì, phiên nào, và ngăn "Thống kê và ghi chú". */
export function StatusBar({ title, lead, facts, note, action, children }: {
  /** Tiêu đề trang, dành cho trình đọc màn hình. */
  title: string;
  lead: ReactNode;
  facts: ReactNode;
  /** Câu ngắn bên phải, chỉ ở màn hình rộng. */
  note?: ReactNode;
  /** Nút bên phải, luôn hiện; ở điện thoại thì xuống dòng riêng. */
  action?: ReactNode;
  /** Nội dung ngăn "Thống kê và ghi chú". */
  children?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <div className="status">
        <h1 className="sr">{title}</h1>
        {lead}
        <span className="soft">{facts}</span>
        {children ? <button type="button" className="textlink" aria-expanded={open} onClick={() => setOpen(!open)}>Thống kê và ghi chú</button> : null}
        {note ? <span className="wide-only push">{note}</span> : null}
        {action ? <div className="action">{action}</div> : null}
      </div>
      {children && open ? <div className="notes">{children}</div> : null}
    </>
  );
}

const STALE_AFTER_MINUTES = 30;

function ago(minutes: number): string {
  return minutes < 60 ? `${minutes} phút` : minutes < 1440 ? `${Math.floor(minutes / 60)} giờ` : `${Math.floor(minutes / 1440)} ngày`;
}

/** Báo khi đang trong giờ giao dịch mà số liệu đã cũ. Tuổi tính theo đồng hồ của người xem nên chỉ có sau khi trang mở. */
export function StaleAlert({ updatedAt }: { updatedAt: string }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const first = window.setTimeout(tick, 0), timer = window.setInterval(tick, 60_000);
    return () => { window.clearTimeout(first); window.clearInterval(timer); };
  }, []);
  if (now == null) return null;
  const minutes = Math.round((now - new Date(updatedAt).getTime()) / 60_000);
  const vietnam = new Date(now + 7 * 3_600_000), hour = vietnam.getUTCHours() + vietnam.getUTCMinutes() / 60;
  const open = vietnam.getUTCDay() >= 1 && vietnam.getUTCDay() <= 5 && hour >= 9 && hour <= 15;
  if (!open || !(minutes > STALE_AFTER_MINUTES)) return null;
  return <p role="status" className="alert">Số liệu có thể đã trễ: cập nhật {ago(minutes)} trước, phiên đang mở.</p>;
}
