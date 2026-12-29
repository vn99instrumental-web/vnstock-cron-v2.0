"use client";

import { useRouter } from "next/navigation";
import { useEffect, useOptimistic, useRef, useState, useTransition } from "react";
import { historyHref, type HistoryQuery } from "@/lib/history-query";
import { fullDate } from "./text";

const TYPING_PAUSE_MS = 350;

/** Bộ lọc tab Lịch sử của công thức v5. Mọi lựa chọn nằm trên URL; máy chủ lọc và chia trang. */
export function HistoryFilters({ route, version, query, counts, dates }: {
  route: string;
  version: string;
  query: HistoryQuery;
  /** Số tín hiệu theo từng khuyến nghị; `decision` rỗng là tất cả. */
  counts: { decision: string; count: number }[];
  /** Các phiên có tín hiệu, mới nhất trước. */
  dates: string[];
}) {
  const router = useRouter();
  const [loading, startLoading] = useTransition();
  const [shown, setShown] = useOptimistic(query);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const [typed, setTyped] = useState(query.symbol);
  const [sent, setSent] = useState(query.symbol);
  const [known, setKnown] = useState(query.symbol);
  if (known !== query.symbol) {
    setKnown(query.symbol);
    // URL đổi vì nút Back hay một link chứ không phải vì ô này: ô chạy theo URL.
    if (query.symbol !== sent) {
      setSent(query.symbol);
      setTyped(query.symbol);
    }
  }
  const open = (change: Partial<HistoryQuery>) => {
    window.clearTimeout(timer.current);
    const next = { ...shown, symbol: typed.trim().toUpperCase(), ...change };
    setSent(next.symbol);
    startLoading(() => {
      setShown(next);
      router.replace(historyHref(route, version, next, 1), { scroll: false });
    });
  };
  const type = (text: string) => {
    setTyped(text);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => open({ symbol: text.trim().toUpperCase() }), TYPING_PAUSE_MS);
  };

  const sessions = shown.date && !dates.includes(shown.date) ? [shown.date, ...dates] : dates;
  return (
    <div className="filters" aria-busy={loading}>
      <div className="seg" role="group" aria-label="Lọc theo khuyến nghị">
        {counts.map(({ decision, count }) => (
          <button key={decision} type="button" aria-pressed={decision === shown.decision} onClick={() => open({ decision })}>
            {decision || "Tất cả"} <span className="count">{count.toLocaleString("vi-VN")}</span>
          </button>
        ))}
      </div>
      <label className="sr" htmlFor="desk-session">Phiên</label>
      <select id="desk-session" className="field" value={shown.date} onChange={({ target }) => open({ date: target.value })}>
        <option value="">Mọi phiên</option>
        {sessions.map((date) => <option key={date} value={date}>Phiên {fullDate(date)}</option>)}
      </select>
      <label className="sr" htmlFor="desk-find">Tìm mã</label>
      <input id="desk-find" className="field find" type="search" placeholder="Tìm mã" autoComplete="off" value={typed}
        onChange={({ target }) => type(target.value)} onKeyDown={({ key }) => { if (key === "Enter") open({}); }} />
    </div>
  );
}
