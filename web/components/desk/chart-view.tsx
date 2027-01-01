"use client";

import { createContext, use, useMemo, useState, type ReactNode } from "react";
import type { Candle } from "@/lib/chart";
import { visibleRange, zoomed, type ChartView } from "./chart-geometry";
import { Icon } from "./icons";
import { dayMonth, decimal, percent, signTone } from "./text";

// 252 phiên là 52 tuần, đúng khoảng mà chỉ báo vị trí giá đang nhìn.
const SESSIONS = [20, 40, 60, 120, 252] as const;
const ALL_SESSIONS = Number.MAX_SAFE_INTEGER;
const OPENING: ChartView = { count: 252, back: 0 };

export type ViewChange = ChartView | ((current: ChartView) => ChartView);

const SharedView = createContext<{ view: ChartView; setView: (next: ViewChange) => void }>({ view: OPENING, setView: () => {} });

/**
 * Thời đoạn đang xem (ADR-081): một cho cả tab, chung cho kế hoạch mua và mọi nhóm điểm, ở chart lớn lẫn chart nhỏ. Chỉ nút
 * chọn, phóng và kéo mới đổi được nó, đổi nhóm thì không. Mở mã khác thì giữ số phiên và về lại phiên mới nhất.
 */
export function ChartViewScope({ symbol, children }: { symbol?: string; children: ReactNode }) {
  const [view, setView] = useState(OPENING);
  const [shown, setShown] = useState(symbol);
  if (shown !== symbol) {
    setShown(symbol);
    setView((current) => ({ ...current, back: 0 }));
  }
  const shared = useMemo(() => ({ view, setView }), [view]);
  return <SharedView value={shared}>{children}</SharedView>;
}

/** Thời đoạn chung, và phiên đang rê tới trên riêng một chart. Sang mã khác hay hình khác thì thôi đọc phiên đó. */
export function useChartView(symbol: string, picture: string) {
  const { view, setView } = use(SharedView);
  const [hover, setHover] = useState<number | null>(null);
  const [shown, setShown] = useState({ symbol, picture });
  if (shown.symbol !== symbol || shown.picture !== picture) {
    setShown({ symbol, picture });
    setHover(null);
  }
  const show = (next: ViewChange) => {
    setView(next);
    setHover(null);
  };
  return { view, show, hover, setHover };
}

/** Hàng trên chart: chọn thời đoạn, phóng to hay thu nhỏ, và giá của phiên đang rê tới. */
export function ChartTools({ candles, view, hover, onView }: {
  candles: Candle[];
  view: ChartView;
  hover: number | null;
  onView: (next: ViewChange) => void;
}) {
  const total = candles.length, range = visibleRange(view, total);
  return (
    <div className="chart-tools">
      <div className="seg" role="group" aria-label="Số phiên đang xem">
        {SESSIONS.map((count) => (
          <button key={count} type="button" aria-pressed={range.count < total && range.count === count && range.end === total}
            onClick={() => onView({ count, back: 0 })}>{count}</button>
        ))}
        <button type="button" aria-pressed={range.count === total} onClick={() => onView({ count: ALL_SESSIONS, back: 0 })}>Tất cả</button>
      </div>
      <div className="zoom">
        <button type="button" className="iconbtn" aria-label="Thu nhỏ, xem nhiều phiên hơn" onClick={() => onView((current) => zoomed(current, total, 1.3))}><Icon name="minus" /></button>
        <span>{range.count} phiên</span>
        <button type="button" className="iconbtn" aria-label="Phóng to, xem ít phiên hơn" onClick={() => onView((current) => zoomed(current, total, 0.75))}><Icon name="plus" /></button>
      </div>
      <Readout candles={candles} view={view} hover={hover} />
    </div>
  );
}

/** Giá của phiên đang rê tới; không rê thì là phiên cuối của khung xem. */
function Readout({ candles, view, hover }: { candles: Candle[]; view: ChartView; hover: number | null }) {
  const { start, end } = visibleRange(view, candles.length), index = hover != null && hover >= start && hover < end ? hover : end - 1;
  const bar = candles[index], before = index ? candles[index - 1].close : bar.open;
  const change = (bar.close / before - 1) * 100;
  return (
    <p className="readout">
      {dayMonth(bar.date)}<span className="year">/{bar.date.slice(2, 4)}</span> <i>Mở</i> {decimal(bar.open)} <i>Cao</i> {decimal(bar.high)} <i>Thấp</i> {decimal(bar.low)} <i>Đóng</i>{" "}
      <b>{decimal(bar.close)}</b> <span className={signTone(change)}>{percent(change)}</span>
    </p>
  );
}
