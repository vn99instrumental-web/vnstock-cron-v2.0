"use client";

import { memo, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import type { BuyMarker } from "@/components/price-chart";
import { computeSupertrend, type Candle, type Levels } from "@/lib/chart";
import { fitLine, squeezeSessions } from "@/lib/chart-shapes";
import {
  chartGeometry, moved, PLOT_BOTTOM, PLOT_TOP, visibleRange, zoomed,
  type ChartGeometry, type ChartShapes, type ChartView, type Layer, type Layers, type PriceTag,
} from "./chart-geometry";
import { Icon } from "./icons";
import { dayMonth, decimal, percent, signTone } from "./text";

const HEIGHT = 380;
// 252 phiên là 52 tuần, đúng khoảng mà chỉ báo vị trí giá đang nhìn.
const SESSIONS = [20, 40, 60, 120, 252] as const;
const ALL_SESSIONS = Number.MAX_SAFE_INTEGER;
const OPENING: ChartView = { count: 252, back: 0 };

// ±3/6% để người dùng tự bật: bật cùng lúc với mức cắt lỗ, chốt lời thì bên phải quá nhiều nhãn.
const SIMPLE: Layers = { range52: true, fit20: true, plan: true, entry: true, squeeze: false, stLine: false, pct: false };
const ADVANCED: Layers = { ...SIMPLE, squeeze: true, stLine: true };
const PRESETS = [{ name: "Đơn giản", layers: SIMPLE }, { name: "Nâng cao", layers: ADVANCED }] as const;

/** Mỗi lớp vẽ kèm mẫu nét của nó: vừa là chú giải, vừa là nút bật tắt. */
const LEGEND: { layer: Layer; name: string; path: string; color: string; width: number; dash?: string; hint?: string }[] = [
  { layer: "range52", name: "Đỉnh/đáy 52 tuần", path: "M0 5H18", color: "var(--range)", width: 1.6, dash: "5 3" },
  { layer: "fit20", name: "Đường thẳng 20 phiên", path: "M1 8 17 2", color: "var(--fit)", width: 2.4 },
  { layer: "plan", name: "Cắt lỗ, chốt lời", path: "M0 2.5H18M0 7.5H18", color: "var(--up)", width: 1.6 },
  { layer: "entry", name: "Entry", path: "M0 5H18", color: "var(--entry)", width: 2 },
  { layer: "squeeze", name: "Vùng nén giá", path: "M1 5H17", color: "#de920c", width: 8, hint: "Dải Bollinger nằm gọn trong kênh Keltner: giá bị dồn trong biên hẹp" },
  { layer: "stLine", name: "Supertrend", path: "M0 7H8V3H18", color: "var(--st-down)", width: 1.8, hint: "Xanh: giá nằm trên đường, xu hướng tăng. Đỏ: giá nằm dưới, xu hướng giảm" },
  { layer: "pct", name: "±3/6%", path: "M0 5H18", color: "var(--up)", width: 1.4, dash: "2 2" },
];

/** Ngón tay hay chuột đang giữ trên chart, và khung xem lúc bắt đầu giữ. */
interface Gesture { points: Map<number, { x: number; y: number }>; view: ChartView; x: number; spread: number; dragged: boolean }

interface PanelProps {
  symbol: string;
  candles: Candle[];
  levels: Levels;
  markers: BuyMarker[];
  /** Đang tải mã khác: chart cũ mờ đi thay vì nháy trắng. */
  loading: boolean;
}

export function PricePanel(props: PanelProps) {
  if (props.candles.length) return <Panel {...props} />;
  return <p className="chart chart-wait" aria-busy={props.loading}>{props.loading ? "Đang tải giá…" : "Chưa có dữ liệu OHLC độc lập để vẽ biểu đồ."}</p>;
}

function Panel({ symbol, candles, levels, markers, loading }: PanelProps) {
  const [view, setView] = useState(OPENING);
  const [layers, setLayers] = useState(SIMPLE);
  const [hover, setHover] = useState<number | null>(null);
  const canvas = useRef<HTMLDivElement>(null);
  const gesture = useRef<Gesture | null>(null);

  // Mở mã khác: giữ số phiên đang xem, về lại phiên mới nhất.
  const [shownFor, setShownFor] = useState(symbol);
  if (shownFor !== symbol) {
    setShownFor(symbol);
    setView((current) => ({ ...current, back: 0 }));
    setHover(null);
  }

  const total = candles.length;
  const shapes = useMemo<ChartShapes>(() => ({
    supertrend: computeSupertrend(candles, 10, 3), squeeze: squeezeSessions(candles), fit: fitLine(candles),
  }), [candles]);
  const range = visibleRange(view, total);
  const geometry = useMemo(
    () => chartGeometry({ bars: candles, levels, markers, shapes, range: visibleRange(view, total), layers, height: HEIGHT }),
    [candles, levels, markers, shapes, view, total, layers],
  );

  const show = (next: ChartView | ((current: ChartView) => ChartView)) => { setView(next); setHover(null); };

  // Ctrl + lăn chuột (hay chụm trên bàn di) để phóng quanh con trỏ. Trình duyệt chỉ cho chặn cuộn ở listener gắn tay.
  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      const box = element.getBoundingClientRect(), at = (event.clientX - box.left) / box.width;
      setView((current) => zoomed(current, total, event.deltaY < 0 ? 0.82 : 1.22, Math.max(0, Math.min(1, at))));
      setHover(null);
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [total]);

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
      if (event.pointerType !== "touch") setHover(sessionAt(event));
      return;
    }
    held.points.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const box = event.currentTarget.getBoundingClientRect(), now = grip(held.points, true);
    if (held.points.size > 1) {
      if (held.spread > 0 && now.spread > 0) show(zoomed(held.view, total, held.spread / now.spread, (held.x - box.left) / box.width));
      return;
    }
    const pixels = now.x - held.x;
    if (!held.dragged && Math.abs(pixels) < 6) return;
    held.dragged = true;
    show(moved(held.view, total, Math.round((pixels / box.width) * range.count)));
  };
  const onUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    const held = gesture.current;
    if (!held?.points.delete(event.pointerId)) return;
    // Chạm một cái trên điện thoại: đọc giá của phiên vừa chạm, thay cho rê chuột.
    if (event.type === "pointerup" && !held.dragged && event.pointerType === "touch") setHover(sessionAt(event));
    gesture.current = held.points.size ? grip(held.points, true) : null;
  };

  const reading = hover != null && hover >= range.start && hover < range.end ? hover : null;
  const { entry, stop, tp1, tp2 } = levels;
  return (
    <div className="chart" aria-busy={loading}>
      <div className="chart-tools">
        <div className="seg" role="group" aria-label="Số phiên đang xem">
          {SESSIONS.map((count) => (
            <button key={count} type="button" aria-pressed={range.count < total && range.count === count && range.end === total}
              onClick={() => show({ count, back: 0 })}>{count}</button>
          ))}
          <button type="button" aria-pressed={range.count === total} onClick={() => show({ count: ALL_SESSIONS, back: 0 })}>Tất cả</button>
        </div>
        <div className="zoom">
          <button type="button" className="iconbtn" aria-label="Thu nhỏ, xem nhiều phiên hơn" onClick={() => show((current) => zoomed(current, total, 1.3))}><Icon name="minus" /></button>
          <span>{range.count} phiên</span>
          <button type="button" className="iconbtn" aria-label="Phóng to, xem ít phiên hơn" onClick={() => show((current) => zoomed(current, total, 0.75))}><Icon name="plus" /></button>
        </div>
        <Readout candles={candles} index={reading ?? range.end - 1} />
      </div>

      <div className={`plot${loading ? " stale" : ""}`} style={{ height: HEIGHT }}>
        <div className="axis" aria-hidden="true">
          {geometry.ticks.map(({ y, price }) => <span key={price} className="tick" style={{ top: y }}>{decimal(price, geometry.digits)}</span>)}
        </div>
        <div ref={canvas} className="canvas" role="img"
          aria-label={`Chart nến ${symbol}: giá mua ${decimal(entry)}, cắt lỗ ${decimal(stop)}, chốt ${decimal(tp1)} và ${decimal(tp2)}`}
          onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}
          onPointerLeave={(event) => { if (event.pointerType !== "touch") setHover(null); }}>
          <Drawing geometry={geometry} />
          {reading == null ? null : <Crosshair geometry={geometry} range={range} index={reading} date={candles[reading].date} />}
        </div>
        <Tags geometry={geometry} />
      </div>

      <div className="layers" role="group" aria-label="Lớp vẽ trên chart">
        <div className="seg" role="group" aria-label="Bộ lớp vẽ">
          {PRESETS.map((preset) => (
            <button key={preset.name} type="button" onClick={() => setLayers(preset.layers)}
              aria-pressed={LEGEND.every(({ layer }) => layers[layer] === preset.layers[layer])}>{preset.name}</button>
          ))}
        </div>
        {LEGEND.map(({ layer, name, path, color, width, dash, hint }) => (
          <button key={layer} type="button" className="layer" title={hint} aria-pressed={layers[layer]}
            onClick={() => setLayers((current) => ({ ...current, [layer]: !current[layer] }))}>
            <svg width={18} height={10} viewBox="0 0 18 10" aria-hidden="true"><path d={path} stroke={color} strokeWidth={width} strokeDasharray={dash} fill="none" /></svg>
            {name}
          </button>
        ))}
        <span className="layer">
          <svg width={10} height={10} viewBox="0 0 10 10" aria-hidden="true"><path d="M5 0 10 5 5 10 0 5Z" fill="var(--signal)" /></svg>
          Ngày báo BUY
        </span>
      </div>
      <PriceFacts candles={candles} levels={levels} shapes={shapes} />
    </div>
  );
}

function Readout({ candles, index }: { candles: Candle[]; index: number }) {
  const bar = candles[index], before = index ? candles[index - 1].close : bar.open;
  const change = (bar.close / before - 1) * 100;
  return (
    <p className="readout">
      {dayMonth(bar.date)}<span className="year">/{bar.date.slice(2, 4)}</span> <i>Mở</i> {decimal(bar.open)} <i>Cao</i> {decimal(bar.high)} <i>Thấp</i> {decimal(bar.low)} <i>Đóng</i>{" "}
      <b>{decimal(bar.close)}</b> <span className={signTone(change)}>{percent(change)}</span>
    </p>
  );
}

const across = (tags: readonly PriceTag[], tone: PriceTag["tone"]) =>
  tags.filter((tag) => tag.tone === tone).map(({ y }) => `M0 ${y}H1000`).join("");

const Drawing = memo(function Drawing({ geometry }: { geometry: ChartGeometry }) {
  const { candles, supertrend, squeeze, fit, ticks, range52, tags, days, signals } = geometry;
  const now = tags.find(({ key }) => key === "price");
  return (
    <>
      <svg width="100%" height={HEIGHT} viewBox={`0 0 1000 ${HEIGHT}`} preserveAspectRatio="none" aria-hidden="true"
        style={{ clipPath: `inset(${PLOT_TOP - 1}px 0 ${PLOT_BOTTOM - 1}px)` }}>
        <path className="line" d={ticks.map(({ y }) => `M0 ${y}H1000`).join("")} stroke="var(--rule)" />
        <path d={squeeze} fill="var(--squeeze)" />
        <path className="line" d={range52.map(({ y }) => `M0 ${y}H1000`).join("")} stroke="var(--range)" strokeWidth={1.2} strokeDasharray="6 4" />
        <path className="line" d={across(tags, "above")} stroke="var(--up)" strokeWidth={1.2} strokeDasharray="2 3" />
        <path className="line" d={across(tags, "below")} stroke="var(--down)" strokeWidth={1.2} strokeDasharray="2 3" />
        <path className="line" d={across(tags, "target")} stroke="var(--up)" strokeWidth={1.3} />
        <path className="line" d={across(tags, "stop")} stroke="var(--down)" strokeWidth={1.3} />
        {now ? <path className="line" d={`M0 ${now.y}H1000`} stroke="var(--ink-2)" strokeWidth={1.2} strokeDasharray="3 3" /> : null}
        <path className="line" d={candles.up.wicks} stroke="var(--up)" />
        <path className="line" d={candles.down.wicks} stroke="var(--down)" />
        <path d={candles.up.bodies} fill="var(--up)" />
        <path d={candles.down.bodies} fill="var(--down)" />
        <path className="line" d={supertrend.up} stroke="var(--st-up)" strokeWidth={1.8} />
        <path className="line" d={supertrend.down} stroke="var(--st-down)" strokeWidth={1.8} />
        <path className="line" d={fit} stroke="var(--fit)" strokeWidth={2.4} strokeLinecap="round" />
        <path className="line" d={across(tags, "entry")} stroke="var(--entry)" strokeWidth={1.8} />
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

const TAG_COLOR: Record<PriceTag["tone"], string> = {
  target: "var(--up)", above: "var(--up)", "last-up": "var(--up)", stop: "var(--down)", below: "var(--down)", "last-down": "var(--down)", entry: "var(--entry)",
};

/** Cột nhãn bên phải: hai chặng lời và khoảng lỗ trên một thang dọc, rồi tên, giá và phần trăm của từng mức. */
const Tags = memo(function Tags({ geometry: { tags, ladder } }: { geometry: ChartGeometry }) {
  return (
    <div className="tags">
      <svg width={24} height={HEIGHT} viewBox={`0 0 24 ${HEIGHT}`} aria-hidden="true">
        {ladder ? (
          <>
            <rect y={ladder.second} width={6} height={ladder.first - ladder.second} fill="var(--up)" opacity={0.45} />
            <rect y={ladder.first} width={6} height={ladder.entry - ladder.first} fill="var(--up)" />
            <rect y={ladder.entry} width={6} height={ladder.stop - ladder.entry} fill="var(--down)" />
          </>
        ) : null}
        {tags.map(({ key, tone, y, at }) => <path key={key} d={`M6 ${y}H10L18 ${at}H22`} fill="none" stroke={TAG_COLOR[tone]} strokeWidth={1.2} />)}
      </svg>
      {tags.map(({ key, name, price, change, tone, at }) => (
        <div key={key} className={tone} style={{ top: at - 11 }}><span>{name}</span><b>{decimal(price)}</b><i>{change == null ? "" : percent(change)}</i></div>
      ))}
    </div>
  );
});

/** Giá mới nhất so với các mốc, không theo khung đang xem. */
function PriceFacts({ candles, levels, shapes: { fit, supertrend } }: { candles: Candle[]; levels: Levels; shapes: ChartShapes }) {
  const price = candles[candles.length - 1].close, trend = supertrend[candles.length - 1]?.dir;
  const facts: { name: string; text: string; tone?: string; hint?: string }[] = [];
  if (levels.high52w) facts.push({ name: "Dưới đỉnh 52 tuần", text: `${decimal((1 - price / levels.high52w) * 100, 1)}%`, hint: `Đỉnh 52 tuần ${decimal(levels.high52w)}` });
  if (levels.low52w) facts.push({ name: "Trên đáy 52 tuần", text: `${decimal((price / levels.low52w - 1) * 100, 1)}%`, hint: `Đáy 52 tuần ${decimal(levels.low52w)}` });
  if (fit) {
    const drift = (fit.last / fit.first - 1) * 100;
    // Làm tròn ra 0,0% thì là đi ngang: mã đứng giá cả 20 phiên không "dốc lên".
    const flat = Math.abs(drift) < 0.05;
    facts.push({
      name: "20 phiên", text: flat ? "đi ngang" : `${drift > 0 ? "dốc lên" : "dốc xuống"} ${decimal(Math.abs(drift), 1)}%`,
      tone: flat ? undefined : signTone(drift),
      hint: `Đường thẳng khớp 20 giá đóng cửa gần nhất đi từ ${decimal(fit.first)} tới ${decimal(fit.last)}. Chỉ báo này chỉ chấm độ gọn; chiều lên hay xuống do Supertrend chấm.`,
    });
  }
  if (trend) facts.push({ name: "Supertrend", text: trend === "up" ? "tăng" : "giảm", tone: trend === "up" ? "up" : "down", hint: "Tăng: giá nằm trên đường Supertrend. Giảm: giá nằm dưới" });
  const { up, down } = reached(candles, levels);
  if (up) facts.push({ name: "Từ ngày báo", text: `đã đạt +${up}%`, tone: "up", hint: "Giá cao nhất từ phiên báo BUY, so với giá mua" });
  if (down) facts.push({ name: "Từ ngày báo", text: `đã thủng −${down}%`, tone: "down", hint: "Giá thấp nhất từ phiên báo BUY, so với giá mua" });
  return (
    <dl className="where" aria-label="Vị trí giá">
      {facts.map(({ name, text, tone, hint }) => <div key={name + tone} title={hint}><dt>{name}</dt><dd className={tone}>{text}</dd></div>)}
    </dl>
  );
}

/** Từ phiên báo BUY, giá đã đi quá mức 3% hay 6% nào quanh giá mua. */
function reached(candles: Candle[], { entry, signalDate }: Levels): { up: 0 | 3 | 6; down: 0 | 3 | 6 } {
  const since = candles.filter(({ date }) => date >= signalDate);
  if (!entry || !since.length) return { up: 0, down: 0 };
  const high = Math.max(...since.map((bar) => bar.high)), low = Math.min(...since.map((bar) => bar.low));
  return {
    up: high >= entry * 1.06 ? 6 : high >= entry * 1.03 ? 3 : 0,
    down: low <= entry * 0.94 ? 6 : low <= entry * 0.97 ? 3 : 0,
  };
}
