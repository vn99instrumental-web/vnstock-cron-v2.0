import Form from "next/form";
import Link from "next/link";
import { HISTORY_DECISIONS, historyHref, parseHistoryQuery, type HistoryQuery } from "@/lib/history-query";
import { availableReviewVersions, versionLabel } from "@/lib/scoring-versions";

const buttonCls = "inline-flex min-h-[40px] items-center rounded-md border border-[var(--color-border)] px-4 py-2 text-sm text-[var(--color-muted)] active:bg-black/5 dark:active:bg-white/5";

/** Form lọc của hai tab Lịch sử; `path` là trang nhận bộ lọc (`/history` hoặc `/ssi/history`). */
export function HistoryFilters({
  path,
  query,
  currentVersion,
  versions,
  dates = {},
}: {
  path: string;
  query: HistoryQuery;
  currentVersion: string;
  versions: string[];
  dates?: Record<string, string>;
}) {
  const inputCls = "mt-1 min-h-[40px] rounded-md border border-[var(--color-border)] bg-[var(--color-surface)] px-2.5 py-2 text-sm";
  return (
    // key + autoComplete="off": đổi bộ lọc bằng bất kỳ cách nào (Lọc, Xóa lọc, menu, Back, tải lại trang) thì các ô
    // nhập được dựng lại theo URL, nên luôn khớp danh sách bên dưới.
    <Form key={historyHref(path, currentVersion, query, 1)} action={path} autoComplete="off" className="mb-4 flex flex-wrap items-end gap-2">
      {/* min-w-0 + max-w-full: on a phone the select shrinks to the screen and
          clips the long option label instead of widening the page (as #161). */}
      <label className="min-w-0 max-w-full text-xs">Scoring version
        <select name="version" defaultValue={currentVersion} className={`${inputCls} block w-full max-w-full truncate font-mono font-semibold`}>
          {availableReviewVersions(versions).map((item) => <option key={item} value={item}>{versionLabel(item)}{dates[item] ? ` · ${dates[item]}` : ""}</option>)}
        </select>
      </label>
      <label className="text-xs">Ngày<input type="date" name="date" defaultValue={query.date} className={`${inputCls} block`} /></label>
      <label className="text-xs">Mã<input name="symbol" defaultValue={query.symbol} placeholder="VD: ACB" className={`${inputCls} block w-24 uppercase`} /></label>
      <label className="text-xs">Quyết định
        <select name="decision" defaultValue={query.decision} className={`${inputCls} block`}>
          {["", ...HISTORY_DECISIONS].map((item) => <option key={item} value={item}>{item || "Tất cả"}</option>)}
        </select>
      </label>
      <button type="submit" className="min-h-[40px] rounded-md bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white active:opacity-80">Lọc</button>
      <Link href={historyHref(path, currentVersion, parseHistoryQuery({}), 1)} className={buttonCls}>Xóa lọc</Link>
    </Form>
  );
}

/** Dòng đếm và link sang trang dưới bảng Lịch sử. */
export function HistoryPager({
  path,
  query,
  currentVersion,
  total,
  page,
  totalPages,
}: {
  path: string;
  query: HistoryQuery;
  currentVersion: string;
  total: number;
  page: number;
  totalPages: number;
}) {
  return (
    <div className="mt-4 flex items-center justify-between text-sm text-[var(--color-muted)]">
      <span>{total.toLocaleString("vi-VN")} tín hiệu · {currentVersion} · trang {page}/{totalPages}</span>
      <div className="flex gap-2">
        {page > 1 ? <Link href={historyHref(path, currentVersion, query, page - 1)} className={buttonCls}>← Trước</Link> : null}
        {page < totalPages ? <Link href={historyHref(path, currentVersion, query, page + 1)} className={buttonCls}>Sau →</Link> : null}
      </div>
    </div>
  );
}
