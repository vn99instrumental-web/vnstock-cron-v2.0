"use client";

import { memo, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import type { BuyMarker } from "@/components/price-chart";
import type { Candle, Levels } from "@/lib/chart";
import {
  chartGeometry, moved, visibleRange, zoomed,
  type ChartGeometry, type ChartShapes, type ChartView, type Layers, type PriceTag,
} from "./chart-geometry";
import type { Lens } from "./group-lens";
import { lensGeometry, roomOf, type ColumnRole, type LensGeometry, type PaneTag } from "./lens-geometry";
import { dayMonth, decimal, fewDigits, measureValue, percent, signTone } from "./text";

/** Mọi thứ cần để vẽ chart của một mã. */
export interface ChartScene {
  symbol: string;
  candles: Candle[];
  levels: Levels;
  markers: BuyMarker[];
  /** Phiên đầu của chuỗi BUY đang chạy. */
  since: string | null;
  shapes: ChartShapes;
}

/** Giá của phiên đang rê tới; không rê thì là phiên cuối của khung xem. */
export function Readout({ candles, view, hover }: { candles: Candle[]; view: ChartView; hover: number | null }) {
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

type ViewChange = ChartView | ((current: ChartView) => ChartView);

/** Khung xem của từng hình (kế hoạch mua, hay một nhóm điểm) và phiên đang rê tới. Mở mã khác thì về lại phiên mới nhất. */
export function useChartView(symbol: string, picture: string, opening: ChartView) {
  const [views, setViews] = useState<Readonly<Record<string, ChartView>>>({});
  const [hover, setHover] = useState<number | null>(null);
  const [shown, setShown] = useState({ symbol, picture });
  if (shown.symbol !== symbol || shown.picture !== picture) {
    if (shown.symbol !== symbol) setViews((current) => Object.fromEntries(Object.entries(current).map(([key, view]) => [key, { ...view, back: 0 }])));
    setShown({ symbol, picture });
    setHover(null);
  }
  const show = (next: ViewChange) => {
    setViews((current) => ({ ...current, [picture]: typeof next === "function" ? next(current[picture] ?? opening) : next }));
    setHover(null);
  };
  return { view: views[picture] ?? opening, show, hover, setHover };
}

/** Ngón tay hay chuột đang giữ trên chart, và khung xem lúc bắt đầu giữ. */
interface Gesture { points: Map<number, { x: number; y: number }>; view: ChartView; x: number; spread: number; dragged: boolean }

/** Trục giá, nến và cột nhãn. Có `lens` thì chỉ vẽ thứ nhóm điểm đó đo, thay cho các lớp vẽ của kế hoạch mua. */
export function Plot({ scene, layers, lens, height, label, view, hover, loading, onView, onHover }: {
  scene: ChartScene;
  layers: Layers;
  lens?: Lens;
  height: number;
  label: string;
  view: ChartView;
  hover: number | null;
  /** Đang tải mã khác: chart cũ mờ đi thay vì nháy trắng. */
  loading: boolean;
  onView: (next: ViewChange) => void;
  onHover: (index: number | null) => void;
}) {
  const { candles, levels, markers, shapes } = scene, total = candles.length;
  const canvas = useRef<HTMLDivElement>(null);
  const gesture = useRef<Gesture | null>(null);
  const range = visibleRange(view, total);
  const { geometry, drawing } = useMemo(() => {
    const room = lens && roomOf(lens, height);
    const chart = chartGeometry({
      bars: candles, levels, markers: lens ? [] : markers, shapes, range: visibleRange(view, total), layers: lens?.layers ?? layers, height,
      marks: lens?.marks, zones: lens?.zones, above: room?.above, below: room?.below,
    });
    return { geometry: chart, drawing: lens && room ? lensGeometry(lens, chart.scale, room, height) : null };
  }, [candles, levels, markers, shapes, view, total, layers, lens, height]);

  // Ctrl + lăn chuột (hay chụm trên bàn di) để phóng quanh con trỏ. Trình duyệt chỉ cho chặn cuộn ở listener gắn tay.
  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      const box = element.getBoundingClientRect(), at = (event.clientX - box.left) / box.width;
      onView((current) => zoomed(current, total, event.deltaY < 0 ? 0.82 : 1.22, Math.max(0, Math.min(1, at))));
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [total, onView]);

  const sessionAt = (event: ReactPointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const index = Math.floor(((event.clientX - box.left) / box.width) * range.count);
    return range.start + Math.max(0, Math.min(range.count - 1, index));
  };
  // Một ngón (hay chuột) kéo để lùi về trước, hai ngón chụm để phóng. Kéo dọc vẫn cuộn trang: trình duyệt giữ cử chỉ đó.
  const grip = (points: Gesture["points"], dragged: boolean): Gesture => {
    const [a, b = a] = [...points.values()];
    return { points, view, x: (a.x + b.x) / 2, spread: Math.hypot(a.x - b.x, a.y - b.y), dragged };
  };
  const onDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    if (event.pointerType === "mouse") event.currentTarget.setPointerCapture(event.pointerId);
    const points = gesture.current?.points ?? new Map();
    points.set(event.pointerId, { x: event.clientX, y: event.clientY });
    gesture.current = grip(points, points.size > 1);
  };
  const onMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const held = gesture.current;
    if (!held?.points.has(event.pointerId)) {
      if (event.pointerType !== "touch") onHover(sessionAt(event));
      return;
    }
    held.points.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const box = event.currentTarget.getBoundingClientRect(), now = grip(held.points, true);
    if (held.points.size > 1) {
      if (held.spread > 0 && now.spread > 0) onView(zoomed(held.view, total, held.spread / now.spread, (held.x - box.left) / box.width));
      return;
    }
    const pixels = now.x - held.x;
    if (!held.dragged && Math.abs(pixels) < 6) return;
    held.dragged = true;
    onView(moved(held.view, total, Math.round((pixels / box.width) * range.count)));
  };
  const onUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    const held = gesture.current;
    if (!held?.points.delete(event.pointerId)) return;
    // Chạm một cái trên điện thoại: đọc giá của phiên vừa chạm, thay cho rê chuột.
    if (event.type === "pointerup" && !held.dragged && event.pointerType === "touch") onHover(sessionAt(event));
    gesture.current = held.points.size ? grip(held.points, true) : null;
  };

  const reading = hover != null && hover >= range.start && hover < range.end ? hover : null;
  return (
    <div className={`plot${loading ? " stale" : ""}`} style={{ height }}>
      <div className="axis" aria-hidden="true">
        {geometry.ticks.map(({ y, price }) => <span key={price} className="tick" style={{ top: y }}>{decimal(price, geometry.digits)}</span>)}
        {drawing?.panes.map(({ key, ticks }) => ticks.map(({ y, value, digits }) => (
          <span key={`${key}${y}`} className="tick" style={{ top: y }}>{decimal(value, digits)}</span>
        )))}
      </div>
      <div ref={canvas} className="canvas" role="img" aria-label={label}
        onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}
        onPointerLeave={(event) => { if (event.pointerType !== "touch") onHover(null); }}>
        <Drawing geometry={geometry} drawing={drawing} height={height} />
        {lens && drawing ? <PaneNames lens={lens} drawing={drawing} index={reading} /> : null}
        {reading == null ? null : <Crosshair geometry={geometry} range={range} index={reading} date={candles[reading].date} />}
      </div>
      <Tags geometry={geometry} drawing={drawing} height={height} />
    </div>
  );
}

const across = (tags: readonly PriceTag[], tone: PriceTag["tone"]) =>
  tags.filter((tag) => tag.tone === tone && !tag.zone).map(({ y }) => `M0 ${y}H1000`).join("");

const Drawing = memo(function Drawing({ geometry, drawing, height }: { geometry: ChartGeometry; drawing: LensGeometry | null; height: number }) {
  const { candles, supertrend, squeeze, fit, ticks, range52, tags, days, signals, scale } = geometry;
  const now = drawing ? undefined : tags.find(({ key }) => key === "price");
  return (
    <>
      {drawing ? <Panes drawing={drawing} height={height} /> : null}
      <svg width="100%" height={height} viewBox={`0 0 1000 ${height}`} preserveAspectRatio="none" aria-hidden="true"
        style={{ clipPath: `inset(${scale.top - 1}px 0 ${height - scale.bottom - 1}px)` }}>
        {drawing?.zones.map(({ d, side, weight }) => <path key={d} d={d} className={`tint ${side}`} style={weight === undefined ? undefined : { fillOpacity: 0.06 + 0.2 * weight }} />)}
        <path className="line" d={ticks.map(({ y }) => `M0 ${y}H1000`).join("")} stroke="var(--rule)" />
        <path d={squeeze} fill="var(--squeeze)" />
        <path className="line" d={range52.map(({ y }) => `M0 ${y}H1000`).join("")} stroke="var(--range)" strokeWidth={1.2} strokeDasharray="6 4" />
        <path className="line" d={across(tags, "above")} stroke="var(--up)" strokeWidth={1.2} strokeDasharray="2 3" />
        <path className="line" d={across(tags, "below")} stroke="var(--down)" strokeWidth={1.2} strokeDasharray="2 3" />
        <path className="line" d={across(tags, "target")} stroke="var(--up)" strokeWidth={1.3} />
        <path className="line" d={across(tags, "stop")} stroke="var(--down)" strokeWidth={1.3} />
        {now ? <path className="line" d={`M0 ${now.y}H1000`} stroke="var(--ink-2)" strokeWidth={1.2} strokeDasharray="3 3" /> : null}
        {drawing?.fans.map(({ key, d, side }) => <path key={key} d={d} className={`tint ${side}`} />)}
        <path className="line" d={candles.up.wicks} stroke="var(--up)" />
        <path className="line" d={candles.down.wicks} stroke="var(--down)" />
        <path d={candles.up.bodies} fill="var(--up)" />
        <path d={candles.down.bodies} fill="var(--down)" />
        <path className="line" d={supertrend.up} stroke="var(--st-up)" strokeWidth={1.8} />
        <path className="line" d={supertrend.down} stroke="var(--st-down)" strokeWidth={1.8} />
        <path className="line" d={fit} stroke="var(--fit)" strokeWidth={2.4} strokeLinecap="round" />
        <path className="line" d={across(tags, "entry")} stroke="var(--entry)" strokeWidth={1.8} />
        {drawing ? (
          <path className="line middle" d={tags.map(({ line, beyond, y }) => (line && !beyond ? `M0 ${y}H1000` : "")).join("") + drawing.fans.map(({ usual }) => usual).join("")} />
        ) : null}
      </svg>
      {range52.map(({ name, price, y, nameX, nameY }) => (
        // Dời sang phải tới đâu cũng chừa đủ chỗ cho chữ: máy hẹp thì không tràn sang cột nhãn giá.
        <span key={name} className={`tick range-name${nameY === y ? " on-line" : ""}`} style={{ left: `min(${nameX}%, 100% - 106px)`, top: nameY }}>
          {name} {decimal(price)}
        </span>
      ))}
      {signals.map(({ marker, x, y }) => <span key={marker.date} className={`signal${marker.strong ? " strong" : ""}`} style={{ left: `${x}%`, top: y }} />)}
      {days.map(({ x, text }, index) => <span key={x} className={`tick day${index % 2 ? " odd" : ""}`} style={{ left: `${x}%` }}>{text}</span>)}
    </>
  );
});

/** Cột nằm dưới, rồi trên phần tô của khung nhỏ. */
const UNDER: readonly ColumnRole[] = ["plain", "dark past", "dark", "up past", "down past", "up", "down"];
const OVER: readonly ColumnRole[] = ["still past", "still", "red"];

/** Phiên được đo và các khung nhỏ của nhóm, nằm dưới lớp nến. */
function Panes({ drawing: { spans, panes }, height }: { drawing: LensGeometry; height: number }) {
  return (
    <>
      <svg width="100%" height={height} viewBox={`0 0 1000 ${height}`} preserveAspectRatio="none" aria-hidden="true">
        {spans.map(({ key, d, bracket }) => <g key={key}><path d={d} className="window" /><path d={bracket} className="line bracket" /></g>)}
        {panes.map(({ key, top, fills, columns, cuts, line, own, middle, ticks }) => (
          <g key={key}>
            <path className="line" d={`M0 ${top}H1000${ticks.map(({ y }) => `M0 ${y}H1000`).join("")}`} stroke="var(--rule)" />
            {UNDER.map((role) => <path key={role} d={columns[role]} className={`column ${role}`} />)}
            {fills.map(({ side, d }) => <path key={d} d={d} className={`tint ${side}`} />)}
            {OVER.map((role) => <path key={role} d={columns[role]} className={`column ${role}`} />)}
            <path className="line" d={cuts} stroke="var(--face)" strokeWidth={2.5} />
            <path className="line middle" d={middle} />
            <path className="line own" d={line + own} />
          </g>
        ))}
      </svg>
      {spans.map(({ key, name, y, at, before }) => <span key={key} className="tick span-name" style={{ [before ? "left" : "right"]: `${at}%`, top: y }}>{name}</span>)}
    </>
  );
}

/** Tên từng khung nhỏ; đang rê tới phiên nào thì kèm số của phiên đó. */
function PaneNames({ lens, drawing, index }: { lens: Lens; drawing: LensGeometry; index: number | null }) {
  return drawing.panes.map(({ key, top }, order) => {
    const { name, values, texts, ...format } = lens.panes[order], value = index == null ? null : values[index];
    const reading = value == null || index == null ? null : texts ? texts[index] : measureValue({ name, value, unit: format.unit, digits: format.digits, sign: format.sign });
    return <span key={key} className="tick range-name" style={{ left: 0, top: top + 10 }}>{name}{reading ? <b> {reading}</b> : null}</span>;
  });
}

/** Vạch dọc ở phiên đang rê tới; phiên có báo BUY thì ghi thêm nhãn và giá lúc báo. */
function Crosshair({ geometry, range, index, date }: { geometry: ChartGeometry; range: { start: number; count: number }; index: number; date: string }) {
  const x = ((index - range.start + 0.5) / range.count) * 100;
  const signals = geometry.signals.filter(({ marker }) => marker.date === date);
  return (
    <>
      <span className="cross" style={{ left: `${x}%` }} />
      {signals.length ? (
        <span className={`signal-name${x > 50 ? " before" : ""}`} style={{ left: `${x}%` }}>
          {signals.map(({ marker }) => (
            <span key={marker.price}>
              {marker.strong ? "STRONG BUY" : "BUY"} {decimal(marker.price)}
              {marker.adjusted ? ", giá điều chỉnh" : ""}{marker.historical ? ", lịch sử Gen 6 (chỉ để xem)" : ""}
            </span>
          ))}
        </span>
      ) : null}
    </>
  );
}

const TAG_COLOR: Record<PriceTag["tone"] | PaneTag["tone"], string> = {
  target: "var(--up)", above: "var(--up)", "last-up": "var(--up)", "own-up": "var(--up)",
  stop: "var(--down)", below: "var(--down)", "last-down": "var(--down)", "own-down": "var(--down)",
  entry: "var(--entry)", mark: "var(--ink-2)", "own-flat": "var(--ink-2)",
};

/** Nhãn của một mốc thuộc nhóm điểm. Giá suy ra từ mức giữa nên chỉ ghi gọn; dải giá thì chỉ ghi số điểm. */
function markText({ name, label, price, zone, beyond }: PriceTag): { name: string; value: string } {
  if (!label) return { name, value: decimal(price) };
  const arrow = beyond && (beyond === "up" ? "↑" : "↓"), number = label.value === "" ? "" : measureValue(label);
  return { name: [arrow, name, number].filter(Boolean).join(" "), value: zone ? "" : decimal(price, fewDigits(price)) };
}

/** Cột nhãn bên phải: hai chặng lời và khoảng lỗ trên một thang dọc, rồi tên, giá và phần trăm của từng mức. */
const Tags = memo(function Tags({ geometry: { tags, ladder }, drawing, height }: { geometry: ChartGeometry; drawing: LensGeometry | null; height: number }) {
  const shown = [
    ...tags.map((tag) => ({ ...tag, ...markText(tag), change: drawing ? null : tag.change == null ? "" : percent(tag.change) })),
    ...(drawing?.panes.flatMap((pane) => pane.tags.map((tag) => ({ ...tag, name: tag.label.name, value: measureValue(tag.label), change: null }))) ?? []),
  ];
  return (
    <div className={`tags${drawing ? " of-group" : ""}`}>
      <svg width={24} height={height} viewBox={`0 0 24 ${height}`} aria-hidden="true">
        {ladder ? (
          <>
            <rect y={ladder.second} width={6} height={ladder.first - ladder.second} fill="var(--up)" opacity={0.45} />
            <rect y={ladder.first} width={6} height={ladder.entry - ladder.first} fill="var(--up)" />
            <rect y={ladder.entry} width={6} height={ladder.stop - ladder.entry} fill="var(--down)" />
          </>
        ) : null}
        {shown.map(({ key, tone, y, at }) => (
          <path key={key} d={drawing ? `M0 ${y}H3L10 ${at}H14` : `M6 ${y}H10L18 ${at}H22`} fill="none" stroke={drawing && tone.startsWith("last") ? "var(--ink)" : TAG_COLOR[tone]} strokeWidth={1.2} />
        ))}
      </svg>
      {shown.map(({ key, name, value, change, tone, at }) => (
        <div key={key} className={tone} style={{ top: at - 11 }}><span>{name}</span>{value ? <b>{value}</b> : null}{change == null ? null : <i>{change}</i>}</div>
      ))}
    </div>
  );
});
