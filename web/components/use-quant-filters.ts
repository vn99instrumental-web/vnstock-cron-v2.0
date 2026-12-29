"use client";

import { useSearchParams } from "next/navigation";
import { useDeferredValue, useEffect, useMemo, useState } from "react";
import type { QuantGroupCoverage, QuantListItem } from "@/lib/quant-catalog";
import { searchItems, searchText } from "@/lib/quant-view";

export type UseFilter = "" | "gen6" | "production" | "trial" | "missing";

// Vẽ trước 60 dòng (HTML nhẹ trên mobile); bấm "Xem thêm" để hiện tiếp.
const PAGE_SIZE = 60;

// Nhãn ngắn để vừa ô chọn từ 390 px trở lên (đo cả số đếm kèm theo: ≤ 121 px ở cỡ chữ 13 px).
export const USE_LABELS: Record<Exclude<UseFilter, "">, string> = {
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

/** Tìm và lọc trong Thư viện chỉ báo, bộ lọc nằm trên URL. Hai giao diện của trang dùng chung. */
export function useQuantFilters({ items, groups, parityLabels, version = "" }: {
  items: QuantListItem[];
  groups: QuantGroupCoverage[];
  parityLabels: Record<string, string>;
  /** Bản SSI đang xem, giữ lại trên URL để tải lại trang vẫn đúng giao diện. */
  version?: string;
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
    if (version) params.set("version", version);
    if (query) params.set("q", query);
    if (group) params.set("group", group);
    if (parity) params.set("parity", parity);
    if (use) params.set("use", use);
    const search = params.toString();
    window.history.replaceState(null, "", search ? `?${search}` : window.location.pathname);
  }, [version, query, group, parity, use]);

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

  return {
    query, setQuery, group, setGroup, parity, setParity, use, setUse,
    /** Các mục khớp bộ lọc; trang vẽ `limit` mục đầu. */
    shown, limit,
    /** Bấm "Xem thêm" thì hiện thêm bao nhiêu mục. */
    next: Math.min(PAGE_SIZE, shown.length - limit),
    showMore: () => setLimit((current) => current + PAGE_SIZE),
    parityCounts, useCounts,
    description: groups.find((row) => row.key === group)?.description,
    filtered: Boolean(query || group || parity || use),
    reset: () => { setQuery(""); setGroup(""); setParity(""); setUse(""); },
  };
}
