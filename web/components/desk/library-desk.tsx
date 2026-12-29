"use client";

import Link from "next/link";
import { PARITY_ICONS, QuantText } from "@/components/quant-text";
import { USE_LABELS, useQuantFilters, type UseFilter } from "@/components/use-quant-filters";
import type { QuantGroupCoverage, QuantListItem } from "@/lib/quant-catalog";
import { TabBusy } from "./shell-controls";
import { decimal } from "./text";

/** Tìm và lọc chỉ báo. Bấm một dòng để xem công thức, cách đọc và nơi dùng. */
export function LibraryDesk({ items, groups, parityLabels, statusLabels, version }: {
  items: QuantListItem[];
  groups: QuantGroupCoverage[];
  parityLabels: Record<string, string>;
  statusLabels: Record<string, string>;
  version: string;
}) {
  const {
    query, setQuery, group, setGroup, parity, setParity, use, setUse, shown, limit, next, showMore,
    parityCounts, useCounts, description, filtered, reset,
  } = useQuantFilters({ items, groups, parityLabels, version });
  const suffix = `?version=${encodeURIComponent(version)}`;
  return (
    <>
      <div className="filters">
        <label className="sr" htmlFor="desk-search">Tìm theo tên</label>
        <input id="desk-search" className="field search" type="search" placeholder="Tìm theo tên: bollinger, rsi, roe, nến búa" autoComplete="off" spellCheck={false}
          value={query} onChange={({ target }) => setQuery(target.value)} />
        <select className="field" aria-label="Nhóm" value={group} onChange={({ target }) => setGroup(target.value)}>
          <option value="">Mọi nhóm ({items.length})</option>
          {groups.map((row) => <option key={row.key} value={row.key}>{row.label} ({row.entries})</option>)}
        </select>
        <select className="field" aria-label="Mức khớp đáp án mẫu" value={parity} onChange={({ target }) => setParity(target.value)}>
          <option value="">Mọi mức khớp</option>
          {Object.entries(parityLabels).filter(([key]) => parityCounts[key]).map(([key, label]) => <option key={key} value={key}>{label} ({parityCounts[key]})</option>)}
        </select>
        <select className="field" aria-label="Nơi dùng" value={use} onChange={({ target }) => setUse(target.value as UseFilter)}>
          <option value="">Mọi nơi dùng</option>
          {(Object.keys(USE_LABELS) as Exclude<UseFilter, "">[]).map((key) => <option key={key} value={key}>{USE_LABELS[key]} ({useCounts[key]})</option>)}
        </select>
        <button type="button" className="textlink" disabled={!filtered} onClick={reset}>Xóa lọc</button>
        <span className="soft push" aria-live="polite">
          {filtered ? `${decimal(shown.length, 0)} mục khớp` : `${decimal(shown.length, 0)} mục`}{shown.length > limit ? `, đang hiện ${limit} mục đầu` : ""}
        </span>
      </div>
      {description ? <p className="legend">{description}</p> : null}
      {shown.length ? (
        <table className="sheet library">
          <thead>
            <tr>
              <th scope="col" style={{ width: "24%" }}>Chỉ báo</th><th scope="col">Nghĩa</th><th scope="col" style={{ width: "15%" }}>Nhóm</th>
              <th scope="col" style={{ width: "13%" }}>Nơi dùng</th><th scope="col" style={{ width: "13%" }}>Đối chiếu</th>
            </tr>
          </thead>
          <tbody>
            {shown.slice(0, limit).map((item) => {
              const places = usage(item, statusLabels);
              return (
                <tr key={item.id}>
                  <th scope="row">
                    <Link href={`/thu-vien/${item.id}${suffix}`} prefetch={false}>{item.title}<TabBusy /></Link>
                    <span>{item.titleEn ? `${item.titleEn}, ` : ""}<code>{item.id}</code></span>
                  </th>
                  <td className="meaning"><QuantText text={item.text} /></td>
                  <td className="soft kind">{item.groupLabel}{item.category && item.category !== item.groupLabel ? <span>{item.category}</span> : null}</td>
                  <td className="places">{places}</td>
                  <td className="soft check"><span aria-hidden="true">{PARITY_ICONS[item.parity] ?? "○"}</span> {parityLabels[item.parity] ?? item.parity}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : <p className="blank">Không có mục nào khớp. Bỏ bớt điều kiện lọc hoặc thử một tên khác.</p>}
      {shown.length > limit ? (
        <div className="pager"><button type="button" className="textlink" onClick={showMore}>Xem thêm {next} mục (còn {shown.length - limit})</button></div>
      ) : null}
    </>
  );
}

/** Mục chưa làm xong thì ghi tình trạng trước, rồi tới những nơi đang gọi. */
function usage(item: QuantListItem, statusLabels: Record<string, string>): string {
  return [
    item.status !== "implemented" ? statusLabels[item.status] ?? item.status : "",
    item.gen6 ? "Gen 6 đang gọi" : "", item.ssi ? "SSI đang gọi" : item.production ? "SSI tự tính" : "", item.trial ? "SSI chạy thử" : "",
  ].filter(Boolean).join(", ");
}
