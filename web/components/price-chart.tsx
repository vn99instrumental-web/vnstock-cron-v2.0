"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { Candle, Levels } from "@/lib/chart";
import { computeBB, computeEMA, computeSupertrend } from "@/lib/chart";
import { fitLine, squeezeSessions } from "@/lib/chart-shapes";
import type { Formula } from "@/lib/interpret";

// Chart nến custom SVG (interactive). Hover → crosshair + tooltip. Ctrl+lăn = zoom
// quanh con trỏ, kéo = pan (kiểu TradingView).
// Overlay: Entry + đường ±3/±6% (màu xanh/đỏ theo hướng), cộng lớp của công thức đang xem (CHART_PRESETS):
// v4 có EMA, Supertrend, Bollinger; v5 có đỉnh/đáy 52 tuần, đường thẳng 20 phiên, vùng nén giá, Supertrend.
// Mức cắt lỗ, chốt lời chỉ vẽ ở v5, vì chỉ kế hoạch mua của v5 đã đo hai mức đó (ADR-060); v4 dùng ±3/6%.
// ◆ hồng = điểm tín hiệu BUY.

const W = 820;
const H = 208;
const M = { top: 12, right: 66, bottom: 30, left: 46 };
const MIN_VIS = 5;

const UP = "#16a34a";
const DOWN = "#dc2626";
const ACCENT = "#2563eb";
const EMA20C = "#0891b2"; // cyan
const EMA50C = "#ea580c";
const EMA200C = "#7c3aed";
const STU = "#059669"; // Supertrend xanh (uptrend)
const STD = "#e11d48"; // Supertrend đỏ (downtrend)
const BUYC = "#9333ea"; // tím — marker tín hiệu BUY (phân biệt với nến đỏ/xanh)
const BBC = "#64748b";
const RANGEC = "#64748b"; // đỉnh/đáy 52 tuần
const FITC = "#0891b2"; // đường thẳng 20 phiên
const SQUEEZEC = "#f59e0b"; // vùng nén giá
// màu đường % (đậm dần theo mức)
const PCT_COLOR: Record<number, string> = { 6: "#15803d", 3: "#4ade80", [-3]: "#f87171", [-6]: "#dc2626" };

function fmt(n: number): string {
  return n.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function clamp(v: number, lo: number, hi: number) { return Math.max(lo, Math.min(hi, v)); }

export interface BuyMarker { date: string; price: number; strong: boolean; adjusted?: boolean; historical?: boolean }

export type ChartLayer = "ema20" | "ema50" | "ema200" | "stLine" | "stBg" | "bb" | "zones" | "range52" | "fit20" | "squeeze" | "plan" | "pct" | "entry";
export type ChartLayerSelection = Partial<Record<ChartLayer, boolean>>;

export interface ChartPreset {
  simple: ChartLayerSelection;
  advanced: ChartLayerSelection;
  options: { k: ChartLayer; lb: string }[];
  /** Nút chọn nhanh số phiên, và số phiên mở sẵn (bỏ trống là tất cả). */
  sessions: number[];
  opening?: number;
}

/** Mỗi công thức chỉ vẽ thứ nó dùng để chấm, cộng Entry và các mức quanh Entry. */
export const CHART_PRESETS: Record<Formula, ChartPreset> = {
  v4: {
    simple: { ema20: false, ema50: true, ema200: true, stLine: false, stBg: false, bb: false, pct: true, entry: true, zones: false },
    advanced: { ema20: true, ema50: true, ema200: true, stLine: true, stBg: true, bb: true, pct: true, entry: true, zones: false },
    options: [
      { k: "ema20", lb: "EMA20" }, { k: "ema50", lb: "EMA50" }, { k: "ema200", lb: "EMA200" },
      { k: "stLine", lb: "Supertrend" }, { k: "stBg", lb: "Nền Supertrend" },
      { k: "bb", lb: "Bollinger" }, { k: "pct", lb: "±3/6%" }, { k: "entry", lb: "Entry" },
      { k: "zones", lb: "Vùng lệch Bollinger" },
    ],
    sessions: [10, 20, 30, 40, 50, 60, 200],
  },
  v5: {
    // ±3/6% để người dùng tự bật: bật cùng lúc với mức cắt lỗ, chốt lời thì nhãn bên phải chồng lên nhau.
    simple: { range52: true, fit20: true, squeeze: false, stLine: false, plan: true, pct: false, entry: true },
    advanced: { range52: true, fit20: true, squeeze: true, stLine: true, plan: true, pct: false, entry: true },
    options: [
      { k: "range52", lb: "Đỉnh/đáy 52 tuần" }, { k: "fit20", lb: "Đường thẳng 20 phiên" }, { k: "squeeze", lb: "Vùng nén giá" },
      { k: "stLine", lb: "Supertrend" },
      { k: "plan", lb: "Cắt lỗ, chốt lời" }, { k: "pct", lb: "±3/6%" }, { k: "entry", lb: "Entry" },
    ],
    // 252 phiên là 52 tuần, đúng khoảng mà chỉ báo vị trí giá đang nhìn.
    sessions: [20, 40, 60, 120, 252],
    opening: 252,
  },
};

function SupertrendChip({ dir }: { dir: "up" | "down" | null | undefined }) {
  if (!dir) return null;
  const color = dir === "up" ? STU : STD;
  return (
    <span className="rounded border px-1.5 py-0.5 font-medium" style={{ borderColor: color, color }}
      title="Supertrend: xanh = xu hướng tăng (giá trên đường), đỏ = giảm">
      Supertrend {dir === "up" ? "▲ tăng" : "▼ giảm"}
    </span>
  );
}

export function PriceChart({
  candles,
  levels,
  buyMarkers = [],
  layers,
  formula = "v4",
}: {
  candles: Candle[];
  levels: Levels;
  buyMarkers?: BuyMarker[];
  layers?: ChartLayerSelection;
  /** Công thức chấm mã đang xem: quyết định lớp vẽ, chú giải và các ô "Vị trí giá". */
  formula?: Formula;
}) {
  const n = candles.length;
  const preset = CHART_PRESETS[formula];
  const wrapRef = useRef<HTMLDivElement>(null);
  const openingCount = Math.min(preset.opening ?? n, n);
  const openingView = { start: n - openingCount, count: openingCount };
  const [view, setView] = useState(openingView);
  // Layer selection is controlled by the Buy tab toolbar above the chart.
  const show = layers ?? preset.simple;
  const [hover, setHover] = useState<number | null>(null);
  const [pos, setPos] = useState<{ x: number; y: number; w: number; h: number } | null>(null); // vị trí con trỏ (px trong svg)
  const drag = useRef<{ active: boolean } | null>(null);

  // Số nến đổi (chọn mã khác) hoặc đổi công thức thì về khung mở sẵn.
  const viewKey = `${formula}|${n}`;
  const [viewFor, setViewFor] = useState(viewKey);
  if (viewFor !== viewKey) {
    setViewFor(viewKey);
    setView(openingView);
  }

  const plotW = W - M.left - M.right;
  const plotH = H - M.top - M.bottom;
  const start = clamp(view.start, 0, Math.max(0, n - Math.min(view.count, n)));
  const count = clamp(view.count, MIN_VIS, n);
  const end = Math.min(n, start + count);
  const slot = plotW / Math.max(1, end - start);

  // Khung xem mới nhất cho listener chạm bên dưới, vì chúng chỉ gắn lại khi số nến đổi.
  const latest = useRef({ view, slot });
  useLayoutEffect(() => { latest.current = { view, slot }; }, [view, slot]);

  // EMA/BB/Supertrend chỉ phụ thuộc chuỗi nến → memo để pan/zoom không tính lại mỗi khung.
  const ema20 = useMemo(() => computeEMA(candles, 20), [candles]);
  const ema50 = useMemo(() => computeEMA(candles, 50), [candles]);
  const ema200 = useMemo(() => computeEMA(candles, 200), [candles]);
  const bb = useMemo(() => computeBB(candles, 20, 2), [candles]);
  const supertrend = useMemo(() => computeSupertrend(candles, 10, 3), [candles]);
  const fit = useMemo(() => fitLine(candles), [candles]);
  const squeeze = useMemo(() => squeezeSessions(candles), [candles]);

  // Zoom helpers (dùng cho nút chạm).
  const showAll = () => setView({ start: 0, count: n });
  const showRecent = (k: number) => setView({ start: Math.max(0, n - k), count: Math.min(k, n) });
  const zoomBy = (factor: number) => setView((prev) => {
    const count = Math.round(clamp(prev.count * factor, MIN_VIS, n));
    // neo ở cạnh phải (giữ ngày mới nhất trong khung)
    const right = prev.start + prev.count;
    const s = clamp(right - count, 0, Math.max(0, n - count));
    return { start: s, count };
  });

  // Ctrl+lăn (desktop) + pinch/kéo cảm ứng (mobile) — non-passive để preventDefault.
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const fracOf = (clientX: number) => {
      const r = el.getBoundingClientRect();
      const vx = ((clientX - r.left) / r.width) * W;
      return clamp((vx - M.left) / plotW, 0, 1);
    };
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      const frac = fracOf(e.clientX);
      setView((prev) => {
        const anchor = prev.start + frac * prev.count;
        const factor = e.deltaY < 0 ? 0.82 : 1.22;
        const count = Math.round(clamp(prev.count * factor, MIN_VIS, n));
        let s = Math.round(anchor - frac * count);
        s = clamp(s, 0, Math.max(0, n - count));
        return { start: s, count };
      });
    };
    // Touch: 1 ngón = kéo ngang (pan), 2 ngón = pinch zoom.
    let pinch: { d0: number; count0: number; frac: number } | null = null;
    let pan: { x: number; y: number; start0: number; engaged: boolean } | null = null;
    const dist = (t: TouchList) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
    const onTStart = (e: TouchEvent) => {
      if (e.touches.length === 2) {
        pan = null;
        pinch = { d0: dist(e.touches) || 1, count0: latest.current.view.count, frac: fracOf((e.touches[0].clientX + e.touches[1].clientX) / 2) };
        e.preventDefault();
      } else if (e.touches.length === 1) {
        pinch = null;
        pan = { x: e.touches[0].clientX, y: e.touches[0].clientY, start0: latest.current.view.start, engaged: false };
      }
    };
    const onTMove = (e: TouchEvent) => {
      if (pinch && e.touches.length === 2) {
        e.preventDefault();
        const ratio = dist(e.touches) / pinch.d0;
        const count = Math.round(clamp(pinch.count0 / ratio, MIN_VIS, n));
        const frac = pinch.frac; // chụp giá trị: updater không deref biến pinch (có thể null)
        setView((prev) => {
          const anchor = prev.start + frac * prev.count;
          let s = Math.round(anchor - frac * count);
          s = clamp(s, 0, Math.max(0, n - count));
          return { start: s, count };
        });
      } else if (pan && e.touches.length === 1) {
        const dx = e.touches[0].clientX - pan.x;
        const dy = e.touches[0].clientY - pan.y;
        // Chỉ chiếm cử chỉ khi kéo NGANG rõ rệt → cuộn dọc trang vẫn mượt.
        if (!pan.engaged) {
          if (Math.abs(dy) > Math.abs(dx) + 4) { pan = null; return; }
          if (Math.abs(dx) < 8) return;
          pan.engaged = true;
        }
        e.preventDefault();
        const r = el.getBoundingClientRect();
        const dCandles = Math.round((dx / r.width) * W / latest.current.slot);
        const start0 = pan.start0; // chụp giá trị: updater không deref biến pan (có thể null)
        setView((prev) => {
          const cnt = clamp(prev.count, MIN_VIS, n);
          return { start: clamp(start0 - dCandles, 0, Math.max(0, n - cnt)), count: cnt };
        });
      }
    };
    const onTEnd = (e: TouchEvent) => { if (e.touches.length === 0) { pan = null; pinch = null; } };
    el.addEventListener("wheel", onWheel, { passive: false });
    el.addEventListener("touchstart", onTStart, { passive: false });
    el.addEventListener("touchmove", onTMove, { passive: false });
    el.addEventListener("touchend", onTEnd);
    return () => {
      el.removeEventListener("wheel", onWheel);
      el.removeEventListener("touchstart", onTStart);
      el.removeEventListener("touchmove", onTMove);
      el.removeEventListener("touchend", onTEnd);
    };
  }, [n, plotW]);

  if (!n) return <p className="p-6 text-xs text-[var(--color-muted)]">Chưa đủ dữ liệu giá để vẽ.</p>;

  const vis = candles.slice(start, end);
  const m = vis.length;
  if (!m) return <p className="p-6 text-xs text-[var(--color-muted)]">Chưa đủ dữ liệu giá để vẽ.</p>;

  const ys = vis.flatMap((c) => [c.high, c.low]).filter((v) => Number.isFinite(v));
  let yMin = ys.length ? Math.min(...ys) : 0;
  let yMax = ys.length ? Math.max(...ys) : 1;
  // Mức cắt lỗ, chốt lời hay nằm ngoài biên giá đang xem: nới trục cho thấy vạch, miễn nến còn chiếm ít nhất nửa chiều cao.
  const candleSpan = yMax - yMin;
  for (const level of show.plan ? [levels.stop, levels.tp1, levels.tp2] : []) {
    if (level == null) continue;
    const lo = Math.min(yMin, level), hi = Math.max(yMax, level);
    if (hi - lo <= 2 * candleSpan) { yMin = lo; yMax = hi; }
  }
  if (yMax <= yMin) yMax = yMin + 1; // tránh chia 0 khi mọi giá bằng nhau
  const pad = (yMax - yMin) * 0.06 || yMax * 0.02 || 1;
  yMin -= pad; yMax += pad;
  const y = (v: number) => M.top + plotH - ((v - yMin) / (yMax - yMin)) * plotH;
  const inY = (v: number | null | undefined): v is number => v != null && v >= yMin && v <= yMax;

  const cw = Math.max(1.5, Math.min(14, slot * 0.62));
  const cx = (localI: number) => M.left + slot * (localI + 0.5);

  const lastBuy = buyMarkers.length ? buyMarkers[buyMarkers.length - 1].price : null;
  const base = levels.entry ?? lastBuy;
  const pctPairs = base != null ? [6, 3, -3, -6].map((p) => ({ p, v: base * (1 + p / 100) })) : [];

  // Sau ngày tín hiệu: đã đạt +3/+6% (high) hay thủng -3/-6% (low)?
  const reach = { up3: false, up6: false, dn3: false, dn6: false };
  if (base != null) {
    for (const c of candles) {
      if (c.date < levels.signalDate) continue;
      if (c.high >= base * 1.06) reach.up6 = true;
      if (c.high >= base * 1.03) reach.up3 = true;
      if (c.low <= base * 0.94) reach.dn6 = true;
      if (c.low <= base * 0.97) reach.dn3 = true;
    }
  }

  const line = (vals: (number | null)[], col: string, sw = 1.2, dash?: string) => {
    const pts: string[] = [];
    for (let g = start; g < end; g++) { const v = vals[g]; if (v != null) pts.push(`${cx(g - start)},${y(v)}`); }
    return pts.length ? <polyline points={pts.join(" ")} fill="none" stroke={col} strokeWidth={sw} strokeDasharray={dash} opacity={0.9} /> : null;
  };
  const emaHas = {
    e20: ema20.slice(start, end).some((v) => v != null),
    e50: ema50.slice(start, end).some((v) => v != null),
    e200: ema200.slice(start, end).some((v) => v != null),
  };

  // Supertrend: vẽ thành các đoạn đổi màu theo dir (xanh=up, đỏ=down).
  const stSegs: { d: string; up: boolean }[] = [];
  for (let g = start + 1; g < end; g++) {
    const a = supertrend[g - 1], b2 = supertrend[g];
    if (a?.value == null || b2?.value == null || a.dir == null || b2.dir == null) continue;
    if (a.dir !== b2.dir) continue; // bỏ đoạn ngay lúc lật (tránh nối chéo)
    stSegs.push({ d: `M ${cx(g - 1 - start)},${y(a.value)} L ${cx(g - start)},${y(b2.value)}`, up: b2.dir === "up" });
  }
  const stHas = supertrend.slice(start, end).some((s) => s.value != null);

  // Nền vùng Supertrend: gộp các nến cùng hướng thành 1 dải (xanh nhạt=tăng, đỏ nhạt=giảm).
  const stBands: { x: number; w: number; up: boolean }[] = [];
  {
    let runStart = -1;
    let runDir: "up" | "down" | null = null;
    const flush = (endG: number) => {
      if (runDir && runStart >= 0) {
        const x0 = cx(runStart - start) - slot / 2;
        const x1 = cx(endG - start) + slot / 2;
        stBands.push({ x: x0, w: x1 - x0, up: runDir === "up" });
      }
    };
    for (let g = start; g < end; g++) {
      const d = supertrend[g]?.dir ?? null;
      if (d !== runDir) { flush(g - 1); runDir = d; runStart = d ? g : -1; }
    }
    flush(end - 1);
  }

  // Vùng nén giá: gộp các phiên liền nhau thành một dải.
  const squeezeBands: { x: number; w: number }[] = [];
  for (let g = start, from = -1; g <= end; g++) {
    const on = g < end && squeeze[g];
    if (on && from < 0) from = g;
    if (!on && from >= 0) {
      squeezeBands.push({ x: cx(from - start) - slot / 2, w: (g - from) * slot });
      from = -1;
    }
  }
  const fitPoints: (number | null)[] = fit
    ? candles.map((_, g) => (g < fit.from ? null : fit.first + ((fit.last - fit.first) * (g - fit.from)) / (n - 1 - fit.from)))
    : [];
  const planLines = [
    { label: "Cắt lỗ", value: levels.stop, color: DOWN },
    { label: "Chốt 1", value: levels.tp1, color: UP },
    { label: "Chốt 2", value: levels.tp2, color: UP },
  ];
  // Vạch nằm đúng giá, nhãn bên phải thì tránh ô giá hiện tại và tránh nhau.
  const tagY = y(vis[m - 1].close);
  const labelY = new Map<string, number>();
  for (const side of show.plan ? [-1, 1] : []) {
    const near = [...planLines, { label: "Entry", value: show.entry ? levels.entry : null }]
      .flatMap(({ label, value }) => (inY(value) && side * (y(value) - tagY) > 0 ? [{ label, at: y(value) }] : []))
      .sort((a, b) => side * (a.at - b.at));
    let edge = tagY + side * 2;
    for (const { label, at } of near) {
      edge = side * Math.max(side * at, side * edge + 11);
      labelY.set(label, edge);
    }
  }
  const range52 = [
    { label: "Đỉnh 52 tuần", value: levels.high52w, dy: -3 },
    { label: "Đáy 52 tuần", value: levels.low52w, dy: 9 },
  ];

  // Bollinger fill band (upper→lower) trong vùng xem.
  const bbUpper: (number | null)[] = bb.map((b) => b.upper);
  const bbLower: (number | null)[] = bb.map((b) => b.lower);
  const bbMid: (number | null)[] = bb.map((b) => b.mid);
  let bbBand: string | null = null;
  {
    const up: string[] = [], lo: string[] = [];
    for (let g = start; g < end; g++) {
      if (bbUpper[g] != null && bbLower[g] != null) {
        up.push(`${cx(g - start)},${y(bbUpper[g] as number)}`);
        lo.push(`${cx(g - start)},${y(bbLower[g] as number)}`);
      }
    }
    if (up.length > 1) bbBand = up.join(" ") + " " + lo.reverse().join(" ");
  }

  const yTicks = Array.from({ length: 5 }, (_, k) => yMin + ((yMax - yMin) * k) / 4);
  const sigGlobal = candles.findIndex((c) => c.date >= levels.signalDate);
  const sigLocal = sigGlobal >= start && sigGlobal < end ? sigGlobal - start : -1;
  const step = Math.max(1, Math.ceil(m / 10));
  const xLabels = new Set<number>();
  for (let i = 0; i < m; i += step) xLabels.add(i);
  xLabels.add(m - 1);
  if (sigLocal >= 0) xLabels.add(sigLocal);

  // Nhãn trục X: khung xem trải dài (zoom out nhìn tổng thể) → thêm NĂM (MM/YY);
  // khung ngắn giữ MM-DD cho gọn.
  const spanDays = m > 1 ? (new Date(vis[m - 1].date).getTime() - new Date(vis[0].date).getTime()) / 864e5 : 0;
  const longView = spanDays > 180;
  const xLabelText = (d: string) => (longView ? `${d.slice(5, 7)}/${d.slice(2, 4)}` : d.slice(5));

  function localFromEvent(e: React.PointerEvent<SVGSVGElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const vx = ((e.clientX - rect.left) / rect.width) * W;
    return clamp(Math.round((vx - M.left) / slot - 0.5), 0, m - 1);
  }
  // Chỉ chuột/bút dùng hover+kéo qua pointer; cảm ứng do listener touch xử lý riêng.
  function onMove(e: React.PointerEvent<SVGSVGElement>) {
    if (e.pointerType === "touch") return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (drag.current?.active) {
      const dCandles = Math.round((e.movementX / rect.width) * W / slot);
      if (dCandles !== 0) setView((prev) => {
        const cnt = clamp(prev.count, MIN_VIS, n);
        return { start: clamp(prev.start - dCandles, 0, Math.max(0, n - cnt)), count: cnt };
      });
      return;
    }
    setHover(start + localFromEvent(e));
    setPos({ x: e.clientX - rect.left, y: e.clientY - rect.top, w: rect.width, h: rect.height });
  }

  const hc = hover != null && hover >= start && hover < end ? candles[hover] : null;
  const hoverLocal = hc ? hover! - start : -1;
  const hoverBuys = hc ? buyMarkers.filter((mk) => mk.date === hc.date) : [];

  return (
    <div ref={wrapRef} className="relative w-full overflow-hidden">
      <svg
        viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Chart giá" className="h-[240px] w-full sm:h-auto"
        style={{ cursor: "crosshair", touchAction: "pan-y" }}
        onPointerMove={onMove}
        onPointerLeave={() => { setHover(null); setPos(null); drag.current = null; }}
        onPointerDown={(e) => { onMove(e); if (e.pointerType !== "touch") drag.current = { active: true }; }}
        onPointerUp={() => { drag.current = null; }}
      >
        {yTicks.map((t, k) => (
          <g key={k}>
            <line x1={M.left} x2={M.left + plotW} y1={y(t)} y2={y(t)} stroke="var(--color-border)" strokeWidth={0.5} />
            <text x={M.left - 5} y={y(t) + 3} fontSize={9} textAnchor="end" fill="var(--color-muted)" className="tabular">{fmt(t)}</text>
          </g>
        ))}

        {/* Zone khuyến nghị mua/bán (heuristic mean-reversion, theo Bollinger nến cuối) */}
        {show.zones ? (() => {
          const z = bb[end - 1];
          if (!z || z.mid == null || z.upper == null || z.lower == null) return null;
          const sigma = (z.upper - z.mid) / 2;
          const hiV = z.mid + sigma, loV = z.mid - sigma;
          const yTop = M.top, yBot = M.top + plotH;
          const yHi = clamp(y(hiV), yTop, yBot);
          const yLo = clamp(y(loV), yTop, yBot);
          const lbl = (yy: number, text: string, col: string, xx = M.left + 4) =>
            <text x={xx} y={yy} fontSize={8} fill={col} opacity={0.85}>{text}</text>;
          return (
            <g>
              <rect x={M.left} y={yTop} width={plotW} height={Math.max(0, yHi - yTop)} fill="#dc2626" opacity={0.07} />
              <rect x={M.left} y={yHi} width={plotW} height={Math.max(0, yLo - yHi)} fill="#f59e0b" opacity={0.07} />
              <rect x={M.left} y={yLo} width={plotW} height={Math.max(0, yBot - yLo)} fill="#16a34a" opacity={0.08} />
              {yHi - yTop > 10 ? lbl(yTop + 9, "Đắt · tránh đuổi", "#dc2626", M.left + 70) : null}
              {yLo - yHi > 10 ? lbl((yHi + yLo) / 2 + 3, "Trung tính", "#b45309") : null}
              {yBot - yLo > 10 ? lbl(yBot - 4, "Nên mua · chiết khấu", "#16a34a") : null}
            </g>
          );
        })() : null}

        {/* Nền vùng Supertrend (xanh/đỏ rất nhạt) */}
        {show.stBg ? stBands.map((band, k) => (
          <rect key={`stb${k}`} x={band.x} y={M.top} width={band.w} height={plotH}
            fill={band.up ? STU : STD} opacity={0.06} />
        )) : null}

        {/* Vùng nén giá (công thức v5) */}
        {show.squeeze ? squeezeBands.map((band) => (
          <rect key={`sq${band.x}`} x={band.x} y={M.top} width={band.w} height={plotH} fill={SQUEEZEC} opacity={0.12} />
        )) : null}

        {/* Đỉnh, đáy 52 tuần (công thức v5) */}
        {show.range52 ? range52.map(({ label, value }) => (inY(value) ? (
          <line key={label} x1={M.left} x2={M.left + plotW} y1={y(value)} y2={y(value)} stroke={RANGEC} strokeWidth={1} strokeDasharray="6 3" />
        ) : null)) : null}

        {/* Bollinger band (nền mờ) */}
        {show.bb ? (
          <>
            {bbBand ? <polygon points={bbBand} fill={BBC} opacity={0.08} /> : null}
            {line(bbUpper, BBC, 0.8, "3 2")}
            {line(bbLower, BBC, 0.8, "3 2")}
            {line(bbMid, BBC, 0.8, "1 2")}
          </>
        ) : null}

        {/* đường ±3/±6% quanh entry — màu xanh/đỏ rõ */}
        {show.pct ? pctPairs.filter(({ v }) => inY(v)).map(({ p, v }) => (
          <g key={p}>
            <line x1={M.left} x2={M.left + plotW} y1={y(v)} y2={y(v)} stroke={PCT_COLOR[p]} strokeWidth={1} strokeDasharray="5 3" opacity={0.9} />
            <text x={M.left + plotW + 4} y={y(v) + 3} fontSize={9} fill={PCT_COLOR[p]} className="tabular">{p > 0 ? "+" : ""}{p}% {fmt(v)}</text>
          </g>
        )) : null}

        {/* mức cắt lỗ, chốt lời của kế hoạch mua (công thức v5) */}
        {show.plan ? planLines.map(({ label, value, color }) => (inY(value) ? (
          <g key={label}>
            <line x1={M.left} x2={M.left + plotW} y1={y(value)} y2={y(value)} stroke={color} strokeWidth={1} opacity={0.9} />
            <text x={M.left + plotW + 4} y={(labelY.get(label) ?? y(value)) + 3} fontSize={9} fill={color} className="tabular">{label} {fmt(value)}</text>
          </g>
        ) : null)) : null}

        {/* nến */}
        {vis.map((c, i) => {
          const up = c.close >= c.open;
          const col = up ? UP : DOWN;
          const bodyTop = y(Math.max(c.open, c.close));
          const bodyBot = y(Math.min(c.open, c.close));
          return (
            <g key={c.date}>
              <line x1={cx(i)} x2={cx(i)} y1={y(c.high)} y2={y(c.low)} stroke={col} strokeWidth={1} />
              <rect x={cx(i) - cw / 2} y={bodyTop} width={cw} height={Math.max(1, bodyBot - bodyTop)} fill={col} />
            </g>
          );
        })}

        {/* Supertrend — đoạn xanh (tăng) / đỏ (giảm) */}
        {show.stLine ? stSegs.map((s, k) => (
          <path key={`st${k}`} d={s.d} fill="none" stroke={s.up ? STU : STD} strokeWidth={1.6} opacity={0.9} />
        )) : null}

        {show.ema20 ? line(ema20, EMA20C) : null}
        {show.ema50 ? line(ema50, EMA50C) : null}
        {show.ema200 ? line(ema200, EMA200C) : null}
        {show.fit20 ? line(fitPoints, FITC, 2) : null}
        {show.range52 ? range52.map(({ label, value, dy }) => (inY(value) ? (
          <text key={label} x={M.left + 70} y={y(value) + dy} fontSize={9} fill="var(--color-ink)" stroke="var(--color-surface)" strokeWidth={2.5}
            paintOrder="stroke" className="tabular">{label} {fmt(value)}</text>
        ) : null)) : null}

        {sigLocal >= 0 ? (
          <line x1={cx(sigLocal)} x2={cx(sigLocal)} y1={M.top} y2={M.top + plotH} stroke={ACCENT} strokeWidth={0.5} strokeDasharray="2 2" opacity={0.5} />
        ) : null}

        {/* Entry (giữ lại làm mốc gốc) */}
        {show.entry && inY(levels.entry) ? (
          <g>
            <line x1={M.left} x2={M.left + plotW} y1={y(levels.entry)} y2={y(levels.entry)} stroke={ACCENT} strokeWidth={1} opacity={0.9} />
            <text x={M.left + plotW + 4} y={(labelY.get("Entry") ?? y(levels.entry)) + 3} fontSize={9} fill={ACCENT} className="tabular">Entry {fmt(levels.entry)}</text>
          </g>
        ) : null}

        {buyMarkers.map((mk, k) => {
          const g = candles.findIndex((c) => c.date === mk.date);
          const li = g - start;
          if (li < 0 || li >= m || !inY(mk.price)) return null;
          const px = cx(li), py = y(mk.price), r = mk.strong ? 5 : 4;
          return (
            <path key={k} d={`M ${px} ${py - r} L ${px + r} ${py} L ${px} ${py + r} L ${px - r} ${py} Z`}
              fill={BUYC} stroke="#fff" strokeWidth={1}>
              <title>{mk.date} · {mk.strong ? "STRONG BUY" : "BUY"} @ {fmt(mk.price)}{mk.adjusted ? " (giá điều chỉnh)" : ""}{mk.historical ? " · lịch sử Gen 6 (chỉ hiển thị)" : ""}</title>
            </path>
          );
        })}

        {/* đường + nhãn GIÁ HIỆN TẠI (nến cuối vùng xem) — kiểu TradingView */}
        {(() => {
          const last = vis[m - 1];
          if (!last) return null;
          const yy = y(last.close);
          const c = last.close >= last.open ? UP : DOWN;
          return (
            <g>
              <line x1={M.left} x2={M.left + plotW} y1={yy} y2={yy} stroke={c} strokeWidth={0.6} strokeDasharray="2 3" opacity={0.55} />
              <rect x={M.left + plotW} y={yy - 7} width={M.right} height={14} rx={2} fill={c} />
              <text x={M.left + plotW + M.right / 2} y={yy + 3} fontSize={9} textAnchor="middle" fill="#fff" className="tabular">{fmt(last.close)}</text>
            </g>
          );
        })()}

        {hoverLocal >= 0 ? (
          <line x1={cx(hoverLocal)} x2={cx(hoverLocal)} y1={M.top} y2={M.top + plotH} stroke="var(--color-ink)" strokeWidth={0.5} opacity={0.35} />
        ) : null}

        {[...xLabels].sort((a, b) => a - b).map((i) => (
          <text key={i} x={cx(i)} y={H - 6} fontSize={8} textAnchor="middle" fill="var(--color-muted)">{vis[i] ? xLabelText(vis[i].date) : ""}</text>
        ))}
      </svg>

      {hc && pos ? (() => {
        // Popup ngay tại con trỏ; tự lật khi chạm mép phải/dưới.
        const TW = 128;
        const TH = hoverBuys.length ? 74 + hoverBuys.length * 14 : 74;
        let left = pos.x + 14;
        if (left + TW > pos.w) left = pos.x - TW - 14;
        left = clamp(left, 2, Math.max(2, pos.w - TW - 2));
        let top = pos.y + 14;
        if (top + TH > pos.h) top = pos.y - TH - 14;
        top = clamp(top, 2, Math.max(2, pos.h - TH - 2));
        return (
          <div className="pointer-events-none absolute z-10 rounded border border-[var(--color-border)] bg-[var(--color-surface)]/97 px-2 py-1 text-[10px] tabular shadow-md" style={{ left, top }}>
            <div className="font-semibold">{hc.date}</div>
            <div className="mt-0.5 grid grid-cols-2 gap-x-2">
              <span className="text-[var(--color-muted)]">O</span><span className="text-right">{fmt(hc.open)}</span>
              <span className="text-[var(--color-muted)]">H</span><span className="text-right">{fmt(hc.high)}</span>
              <span className="text-[var(--color-muted)]">L</span><span className="text-right">{fmt(hc.low)}</span>
              <span className="text-[var(--color-muted)]">C</span>
              <span className="text-right" style={{ color: hc.close >= hc.open ? UP : DOWN }}>{fmt(hc.close)}</span>
            </div>
            {hoverBuys.length ? (
              <div className="mt-1 border-t border-[var(--color-border)] pt-1">
                {hoverBuys.map((mk, k) => (
                  <div key={k} className="flex items-center gap-1" style={{ color: BUYC }}>
                    <span aria-hidden>◆</span>
                    <span>{mk.strong ? "STRONG BUY" : "BUY"}{mk.adjusted ? " · giá điều chỉnh" : ""}{mk.historical ? " · lịch sử Gen 6" : ""}</span>
                    <span className="ml-auto">{fmt(mk.price)}</span>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        );
      })() : null}

      {/* Zoom −/+ (chạm được) — góc trên trái */}
      <div className="absolute left-1.5 top-1.5 flex gap-1">
        <button onClick={() => zoomBy(1.3)} aria-label="Thu nhỏ"
          className="touch-target h-7 w-7 rounded-md border border-[var(--color-border)] bg-[var(--color-surface)]/95 text-sm font-semibold text-[var(--color-muted)] active:bg-black/10 dark:active:bg-white/10">−</button>
        <button onClick={() => zoomBy(0.75)} aria-label="Phóng to"
          className="touch-target h-7 w-7 rounded-md border border-[var(--color-border)] bg-[var(--color-surface)]/95 text-sm font-semibold text-[var(--color-muted)] active:bg-black/10 dark:active:bg-white/10">+</button>
      </div>

      {/* Vị trí giá so với các mốc của công thức — nhận diện nhanh */}
      {formula === "v5" ? (() => {
        // Theo giá mới nhất và đỉnh/đáy 52 tuần pipeline ghi, không theo khung đang xem.
        const price = candles[n - 1].close;
        const pct = (value: number) => `${value.toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
        const drift = fit ? (fit.last / fit.first - 1) * 100 : null;
        // Làm tròn ra 0,0% thì là đi ngang: mã đứng giá cả 20 phiên không "dốc lên".
        const flat = drift != null && Math.abs(drift) < 0.05;
        const driftColor = flat ? null : drift != null && drift > 0 ? STU : STD;
        const chip = "rounded border border-[var(--color-border)] px-1.5 py-0.5 tabular";
        return (
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px]">
            <span className="text-[var(--color-muted)]">Vị trí giá:</span>
            {levels.high52w ? <span className={chip} title={`Đỉnh 52 tuần ${fmt(levels.high52w)}`}>dưới đỉnh 52 tuần {pct((1 - price / levels.high52w) * 100)}</span> : null}
            {levels.low52w ? <span className={chip} title={`Đáy 52 tuần ${fmt(levels.low52w)}`}>trên đáy 52 tuần {pct((price / levels.low52w - 1) * 100)}</span> : null}
            {fit && drift != null ? (
              <span className={driftColor ? "rounded border px-1.5 py-0.5 font-medium tabular" : chip}
                style={driftColor ? { borderColor: driftColor, color: driftColor } : undefined}
                title={`Đường thẳng khớp 20 giá đóng cửa gần nhất đi từ ${fmt(fit.first)} tới ${fmt(fit.last)}. Chỉ báo này chỉ chấm độ gọn; chiều lên hay xuống do Supertrend chấm.`}>
                20 phiên {flat ? "đi ngang" : `${drift > 0 ? "▲ dốc lên" : "▼ dốc xuống"} ${pct(Math.abs(drift))}`}
              </span>
            ) : null}
            <SupertrendChip dir={supertrend[n - 1]?.dir} />
          </div>
        );
      })() : (() => {
        const lastGlobal = end - 1;
        const lastClose = vis[m - 1]?.close;
        if (lastClose == null) return null;
        const chip = (label: string, val: number | null | undefined) => {
          if (val == null) return (
            <span key={label} className="rounded border border-[var(--color-border)] px-1.5 py-0.5 text-[var(--color-muted)]">{label} —</span>
          );
          const above = lastClose >= val;
          const pct = val !== 0 ? ((lastClose - val) / val) * 100 : 0;
          const col = above ? "var(--color-buy)" : "var(--color-sell)";
          return (
            <span key={label} className="rounded border px-1.5 py-0.5 tabular" style={{ borderColor: col, color: col }}
              title={`Giá ${fmt(lastClose)} ${above ? "TRÊN" : "DƯỚI"} ${label} (${fmt(val)})`}>
              {label} {above ? "↑" : "↓"} {pct >= 0 ? "+" : ""}{pct.toFixed(1)}%
            </span>
          );
        };
        const st = supertrend[lastGlobal];
        return (
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[10px]">
            <span className="text-[var(--color-muted)]">Vị trí giá:</span>
            {chip("EMA20", ema20[lastGlobal])}
            {chip("EMA50", ema50[lastGlobal])}
            {chip("EMA200", ema200[lastGlobal])}
            <SupertrendChip dir={st?.dir} />
          </div>
        );
      })()}

      {/* Thanh chọn khoảng xem — nút to, dễ chạm trên điện thoại */}
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
        <span className="text-[10px] text-[var(--color-muted)]">Xem (phiên):</span>
        {[
          ...preset.sessions.map((k) => ({ lb: String(k), k })),
          { lb: "Tất cả", k: n },
        ].map((o) => {
          const active = o.k >= n ? count >= n : count === Math.min(o.k, n) && start === Math.max(0, n - o.k);
          return (
            <button key={o.lb} onClick={() => (o.k >= n ? showAll() : showRecent(o.k))}
              className={`touch-target min-h-[28px] rounded-md border px-2.5 py-0.5 text-[11px] font-medium ${active ? "border-[var(--color-accent)] bg-[var(--color-accent)]/10 text-[var(--color-accent)]" : "border-[var(--color-border)] text-[var(--color-muted)] active:bg-black/5 dark:active:bg-white/5"}`}>
              {o.lb}
            </button>
          );
        })}
        <span className="ml-auto text-[10px] tabular text-[var(--color-muted)]">{count}/{n} phiên</span>
      </div>

      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 px-1 text-[10px] text-[var(--color-muted)]">
        {formula === "v5" ? (
          <>
            <span><span style={{ color: RANGEC }}>┅</span> Đỉnh/đáy 52 tuần</span>
            {fit ? <span><span style={{ color: FITC }}>—</span> Đường thẳng 20 phiên</span> : null}
            <span title="Dải Bollinger nằm gọn trong kênh Keltner: giá bị dồn trong biên hẹp"><span style={{ color: SQUEEZEC }}>▮</span> Vùng nén giá</span>
            {show.stLine && stHas ? <span><span style={{ color: STU }}>—</span>/<span style={{ color: STD }}>—</span> Supertrend</span> : null}
            {show.plan ? <span><span style={{ color: DOWN }}>—</span> Cắt lỗ · <span style={{ color: UP }}>—</span> Chốt lời</span> : null}
          </>
        ) : (
          <>
            {emaHas.e20 ? <span><span style={{ color: EMA20C }}>—</span> EMA20</span> : null}
            {emaHas.e50 ? <span><span style={{ color: EMA50C }}>—</span> EMA50</span> : null}
            {emaHas.e200 ? <span><span style={{ color: EMA200C }}>—</span> EMA200</span>
              : <span className="italic">EMA200 cần ≥200 phiên (hiện {n})</span>}
            {stHas ? <span><span style={{ color: STU }}>—</span>/<span style={{ color: STD }}>—</span> Supertrend</span> : null}
            <span><span style={{ color: BBC }}>▭</span> Bollinger(20,2)</span>
          </>
        )}
        <span><span style={{ color: ACCENT }}>—</span> Entry</span>
        {show.pct ? <span><span style={{ color: PCT_COLOR[3] }}>┈</span> +3/+6% · <span style={{ color: PCT_COLOR[-3] }}>┈</span> −3/−6%</span> : null}
        <span><span style={{ color: BUYC }}>◆</span> BUY</span>
        {reach.up3 ? <span className="text-[var(--color-buy)]">✓ đạt +3%{reach.up6 ? "/+6%" : ""}</span> : null}
        {reach.dn3 ? <span className="text-[var(--color-sell)]">▼ thủng −3%{reach.dn6 ? "/−6%" : ""}</span> : null}
      </div>
    </div>
  );
}

// Strip intraday: giá theo từng snap trong ngày ra tín hiệu.
export function IntradayStrip({ candle }: { candle: Candle | undefined }) {
  if (!candle || candle.snaps.length < 2) {
    return null;
  }
  const w = 820, h = 80, m = { l: 46, r: 66, t: 6, b: 16 };
  const pw = w - m.l - m.r, ph = h - m.t - m.b;
  const prices = candle.snaps.map((s) => s.price);
  let lo = Math.min(...prices), hi = Math.max(...prices);
  const pad = (hi - lo) * 0.15 || hi * 0.01 || 0.5;
  lo -= pad; hi += pad;
  const nn = candle.snaps.length;
  const x = (i: number) => m.l + (nn === 1 ? pw / 2 : (pw * i) / (nn - 1));
  const y = (v: number) => m.t + ph - ((v - lo) / (hi - lo)) * ph;
  const up = prices[nn - 1] >= prices[0];
  const col = up ? UP : DOWN;
  const pts = candle.snaps.map((s, i) => `${x(i)},${y(s.price)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" role="img" aria-label="Giá intraday">
      <polyline points={pts} fill="none" stroke={col} strokeWidth={1.5} />
      {candle.snaps.map((s, i) => (
        <g key={i}>
          <circle cx={x(i)} cy={y(s.price)} r={2} fill={col} />
          <text x={x(i)} y={h - 4} fontSize={8} textAnchor="middle" fill="var(--color-muted)">{s.t}</text>
        </g>
      ))}
      <text x={m.l - 5} y={y(hi) + 7} fontSize={8} textAnchor="end" fill="var(--color-muted)" className="tabular">{fmt(hi)}</text>
      <text x={m.l - 5} y={y(lo) + 2} fontSize={8} textAnchor="end" fill="var(--color-muted)" className="tabular">{fmt(lo)}</text>
    </svg>
  );
}
