"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { ParityBadge, QuantText, StatusBadge, UsageBadge } from "@/components/quant-text";
import type { QuantGroupCoverage, QuantListItem } from "@/lib/quant-catalog";
import { searchItems, searchText } from "@/lib/quant-view";

type UseFilter = "" | "gen6" | "production" | "trial" | "missing";

// Vẽ trước 60 dòng (HTML nhẹ trên mobile); bấm "Xem thêm" để hiện tiếp.
const PAGE_SIZE = 60;

// Nhãn ngắn để vừa ô chọn từ 390 px trở lên (đo cả số đếm kèm theo: ≤ 121 px ở cỡ chữ 13 px).
const USE_LABELS: Record<Exclude<UseFilter, "">, string> = {
  gen6: "Gen 6 đang gọi",
  production: "SSI đang dùng",
  trial: "SSI chạy thử",
  missing: "Chưa có ở SSI",
};

function matchesUse(item: QuantListItem, use: UseFilter): boolean {
  if (use === "gen6") return item.gen6;
  if (use === "production") return item.production;
  if (use === "trial") return item.trial;
  if (use === "missing") return item.status === "planned" || item.status === "not_needed";
  return true;
}

function isUseFilter(value: string): value is Exclude<UseFilter, ""> {
  return Object.prototype.hasOwnProperty.call(USE_LABELS, value);
}

/** Bảng độ phủ theo nhóm; bấm tên nhóm để lọc danh sách. */
function CoverageTable({ groups, group, onPick }: { groups: QuantGroupCoverage[]; group: string; onPick: (key: string) => void }) {
  return (
    <div className="table-scroll overflow-x-auto border-t border-[var(--color-border)]">
      <table className="w-full min-w-[720px] text-[12px]">
        <thead className="text-left text-[11px] text-[var(--color-muted)]">
          <tr className="border-b border-[var(--color-border)]">
            <th className="px-3 py-1.5 font-medium">Nhóm</th>
            <th className="px-2 py-1.5 text-right font-medium">Hàm SSI</th>
            <th className="px-2 py-1.5 text-right font-medium">Khớp đáp án mẫu</th>
            <th className="px-2 py-1.5 text-right font-medium">Lệch có giải thích</th>
            <th className="px-2 py-1.5 text-right font-medium">Kiểm gián tiếp</th>
            <th className="px-2 py-1.5 text-right font-medium">Chưa có đáp án mẫu</th>
            <th className="px-2 py-1.5 text-right font-medium">Chưa làm</th>
            <th className="px-3 py-1.5 text-right font-medium">Bản tham chiếu</th>
          </tr>
        </thead>
        <tbody className="tabular">
          {groups.map((row) => {
            const active = group === row.key;
            return (
              <tr key={row.key} className={`border-b border-[var(--color-border)] last:border-0 ${active ? "bg-[var(--color-accent)]/[0.07]" : ""}`}>
                <td className="px-3 py-1">
                  <button
                    type="button"
                    onClick={() => onPick(active ? "" : row.key)}
                    aria-pressed={active}
                    className={`min-h-[28px] text-left font-medium hover:text-[var(--color-accent)] touch-target ${active ? "text-[var(--color-accent)]" : ""}`}
                  >
                    {row.label}
                  </button>
                </td>
                <td className="px-2 py-1 text-right">{row.implemented + row.partial}</td>
                <td className={`px-2 py-1 text-right ${row.matched ? "text-[var(--color-buy)]" : "text-[var(--color-muted)]"}`}>{row.matched || "—"}</td>
                <td className={`px-2 py-1 text-right ${row.known_diff ? "text-amber-700 dark:text-amber-300" : "text-[var(--color-muted)]"}`}>{row.known_diff || "—"}</td>
                <td className={`px-2 py-1 text-right ${row.indirect ? "" : "text-[var(--color-muted)]"}`}>{row.indirect || "—"}</td>
                <td className="px-2 py-1 text-right text-[var(--color-muted)]">{row.not_captured + row.reference_only || "—"}</td>
                <td className="px-2 py-1 text-right text-[var(--color-muted)]">{row.planned || "—"}</td>
                <td className="px-3 py-1 text-right text-[var(--color-muted)]" title={row.reference_source}>{row.reference_total}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function QuantLibraryBrowser({
  items,
  groups,
  parityLabels,
  statusLabels,
}: {
  items: QuantListItem[];
  groups: QuantGroupCoverage[];
  parityLabels: Record<string, string>;
  statusLabels: Record<string, string>;
}) {
  // Bộ lọc khởi tạo từ URL (kể cả khi bấm Back từ trang chi tiết); giá trị lạ bị bỏ qua.
  const searchParams = useSearchParams();
  const urlGroup = searchParams.get("group") ?? "";
  const urlParity = searchParams.get("parity") ?? "";
  const urlUse = searchParams.get("use") ?? "";
  const [query, setQuery] = useState(() => (searchParams.get("q") ?? "").slice(0, 80));
  const [group, setGroup] = useState(() => (groups.some((row) => row.key === urlGroup) ? urlGroup : ""));
  const [parity, setParity] = useState(() => (Object.prototype.hasOwnProperty.call(parityLabels, urlParity) ? urlParity : ""));
  const [use, setUse] = useState<UseFilter>(() => (isUseFilter(urlUse) ? urlUse : ""));
  const deferredQuery = useDeferredValue(query);
  const [limit, setLimit] = useState(PAGE_SIZE);
  // Đổi bộ lọc thì quay về trang đầu.
  const filterKey = JSON.stringify([deferredQuery, group, parity, use]);
  const [limitFor, setLimitFor] = useState(filterKey);
  if (limitFor !== filterKey) {
    setLimitFor(filterKey);
    setLimit(PAGE_SIZE);
  }

  const texts = useMemo(() => items.map(searchText), [items]);
  const found = useMemo(() => searchItems(items, texts, deferredQuery), [items, texts, deferredQuery]);
  const shown = useMemo(
    () => found.filter((item) =>
      (!group || item.group === group)
      && (!parity || item.parity === parity)
      && matchesUse(item, use)),
    [found, group, parity, use],
  );

  // Giữ bộ lọc trên URL để gửi link được; không tạo lịch sử điều hướng mới.
  useEffect(() => {
    const params = new URLSearchParams();
    if (query) params.set("q", query);
    if (group) params.set("group", group);
    if (parity) params.set("parity", parity);
    if (use) params.set("use", use);
    const search = params.toString();
    window.history.replaceState(null, "", search ? `?${search}` : window.location.pathname);
  }, [query, group, parity, use]);

  const parityCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const item of items) counts[item.parity] = (counts[item.parity] ?? 0) + 1;
    return counts;
  }, [items]);
  const useCounts = useMemo(() => ({
    gen6: items.filter((item) => item.gen6).length,
    production: items.filter((item) => item.production).length,
    trial: items.filter((item) => item.trial).length,
    missing: items.filter((item) => matchesUse(item, "missing")).length,
  }), [items]);

  const description = groups.find((row) => row.key === group)?.description;
  const filtered = Boolean(query || group || parity || use);
  const reset = () => { setQuery(""); setGroup(""); setParity(""); setUse(""); };
  const selectClass = "min-h-[36px] w-full min-w-0 rounded-md border border-[var(--color-border)] bg-[var(--color-surface)] px-2 text-[13px] text-[var(--color-ink)] touch-target";

  return (
    <div className="space-y-3">
      {/* Bảng độ phủ thu gọn sẵn: người xem vào đây để tìm chỉ báo, nên ô tìm và danh sách phải nằm ở màn hình đầu. */}
      <details className="card overflow-hidden">
        <summary className="cursor-pointer select-none px-3 py-2.5 text-[13px] font-semibold touch-target">
          Độ phủ theo nhóm <span className="font-normal text-[var(--color-muted)]">· {groups.length} nhóm, bấm một nhóm để lọc</span>
        </summary>
        <CoverageTable groups={groups} group={group} onPick={setGroup} />
      </details>

      {/* Xếp dòng thay vì bóp cột để tên nhóm/mức khớp (lấy từ catalog, có thể dài thêm) không bị cắt:
          < 640 px: tìm · Nhóm · Mức khớp mỗi ô một dòng, Nơi dùng chung dòng với Xóa lọc;
          640–1023 px: tìm một dòng, các ô chọn 2 cột; ≥ 1024 px: tìm một dòng, 3 ô chọn + Xóa lọc một dòng. */}
      <div className="card grid grid-cols-[minmax(0,1fr)_auto] gap-2 p-2.5 sm:grid-cols-2 lg:grid-cols-[repeat(3,minmax(0,1fr))_auto]">
        <label className="col-span-2 min-w-0 lg:col-span-4">
          <span className="sr-only">Tìm theo tên</span>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Tìm theo tên: bollinger, rsi, roe, nến búa"
            className={`${selectClass} px-2.5`}
            autoComplete="off"
            spellCheck={false}
          />
        </label>
        <label className="col-span-2 min-w-0 sm:col-span-1">
          <span className="sr-only">Nhóm</span>
          <select value={group} onChange={(event) => setGroup(event.target.value)} className={selectClass}>
            <option value="">Mọi nhóm ({items.length})</option>
            {groups.map((row) => <option key={row.key} value={row.key}>{row.label} ({row.entries})</option>)}
          </select>
        </label>
        <label className="col-span-2 min-w-0 sm:col-span-1">
          <span className="sr-only">Mức khớp đáp án mẫu</span>
          <select value={parity} onChange={(event) => setParity(event.target.value)} className={selectClass}>
            <option value="">Mọi mức khớp</option>
            {Object.entries(parityLabels).filter(([key]) => parityCounts[key]).map(([key, label]) => (
              <option key={key} value={key}>{label} ({parityCounts[key]})</option>
            ))}
          </select>
        </label>
        <label className="min-w-0">
          <span className="sr-only">Nơi dùng</span>
          <select value={use} onChange={(event) => setUse(event.target.value as UseFilter)} className={selectClass}>
            <option value="">Mọi nơi dùng</option>
            {(Object.keys(USE_LABELS) as Array<Exclude<UseFilter, "">>).map((key) => (
              <option key={key} value={key}>{USE_LABELS[key]} ({useCounts[key]})</option>
            ))}
          </select>
        </label>
        <button
          type="button"
          onClick={reset}
          disabled={!filtered}
          className="min-h-[36px] rounded-md border border-[var(--color-border)] px-3 text-[13px] font-medium text-[var(--color-muted)] enabled:hover:text-[var(--color-ink)] disabled:opacity-40 touch-target"
        >
          Xóa lọc
        </button>
      </div>

      {description ? <p className="max-w-[75ch] px-0.5 text-[13px] leading-relaxed">{description}</p> : null}

      <p className="px-0.5 text-[12px] text-[var(--color-muted)]" aria-live="polite">
        <span className="tabular font-semibold text-[var(--color-ink)]">{shown.length}</span>/{items.length} mục khớp bộ lọc
        {shown.length > limit ? <> · đang hiện {limit} đầu tiên</> : null}
      </p>

      {shown.length === 0 ? (
        <div className="rounded-lg border border-dashed border-[var(--color-border)] bg-[var(--color-surface)] px-6 py-10 text-center">
          <p className="text-sm font-medium">Không có mục nào khớp bộ lọc</p>
          <button type="button" onClick={reset} className="mt-2 text-[13px] font-medium text-[var(--color-accent)] hover:underline">
            Xóa lọc
          </button>
        </div>
      ) : (
        <ul className="card divide-y divide-[var(--color-border)] overflow-hidden">
          {shown.slice(0, limit).map((item) => (
            <li key={item.id}>
              <Link
                href={`/thu-vien/${item.id}`}
                prefetch={false}
                className="grid gap-x-4 gap-y-1 px-3 py-2.5 hover:bg-black/[0.03] dark:hover:bg-white/[0.04] lg:grid-cols-[minmax(0,19rem)_minmax(0,1fr)_auto]"
              >
                <div className="min-w-0">
                  <span className="block text-[13.5px] font-semibold leading-snug text-[var(--color-ink)]">{item.title}</span>
                  <span className="mt-0.5 block text-[11.5px] leading-snug text-[var(--color-muted)]">
                    {item.titleEn ? `${item.titleEn} · ` : null}
                    <span className="break-all font-mono text-[11px]">{item.id}</span>
                  </span>
                </div>
                <div className="min-w-0 text-[13px] leading-snug">
                  <span className="line-clamp-3 lg:line-clamp-2"><QuantText text={item.text} /></span>
                  <span className="mt-0.5 block text-[11px] text-[var(--color-muted)]">
                    {item.groupLabel}{item.category && item.category !== item.groupLabel ? ` · ${item.category}` : ""}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-1 lg:justify-end lg:self-center">
                  {item.status !== "implemented" ? <StatusBadge status={item.status} label={statusLabels[item.status] ?? item.status} /> : null}
                  {item.gen6 ? <UsageBadge kind="gen6" /> : null}
                  {item.ssi ? <UsageBadge kind="ssi" /> : item.production ? <UsageBadge kind="production" /> : null}
                  {item.trial ? <UsageBadge kind="trial" /> : null}
                  <ParityBadge status={item.parity} label={parityLabels[item.parity] ?? item.parity} />
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {shown.length > limit ? (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setLimit((current) => current + PAGE_SIZE)}
            className="min-h-[40px] rounded-md border border-[var(--color-border)] bg-[var(--color-surface)] px-4 text-[13px] font-medium hover:border-[var(--color-accent)] hover:text-[var(--color-accent)] touch-target"
          >
            Xem thêm {Math.min(PAGE_SIZE, shown.length - limit)} mục (còn {shown.length - limit})
          </button>
        </div>
      ) : null}
    </div>
  );
}
