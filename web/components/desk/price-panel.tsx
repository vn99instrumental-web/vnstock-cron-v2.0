"use client";

import { useState } from "react";
import { sinceFacts } from "@/lib/buy-streak";
import { everyLayer, visibleRange, zoomed, type ChartView, type Layer, type Layers } from "./chart-geometry";
import { Plot, Readout, useChartView, type ChartScene } from "./chart-plot";
import { LensBoard, LensLegend } from "./group-chart";
import type { Lens } from "./group-lens";
import { Icon } from "./icons";
import { plotHeight } from "./lens-geometry";
import { decimal, signTone } from "./text";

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

/** Chart giá của tab Mua: kế hoạch mua với các lớp vẽ tự chọn, hoặc hình của một nhóm điểm khi có `lens`. */
export function PricePanel({ scene, lens, groups, onGroup, loading }: {
  scene: ChartScene;
  lens?: Lens;
  /** Các nhóm điểm chọn được, theo thứ tự góp điểm. */
  groups: readonly { key: string; name: string }[];
  /** Đổi chart sang một nhóm; bỏ trống là về kế hoạch mua. */
  onGroup: (key?: string) => void;
  loading: boolean;
}) {
  const [layers, setLayers] = useState(SIMPLE);
  const { symbol, candles, levels, since, shapes } = scene, total = candles.length;
  const { view, show, hover, setHover } = useChartView(symbol, lens?.key ?? "plan", lens ? { count: lens.sessions, back: 0 } : OPENING);
  if (!total) return <p className="chart chart-wait" aria-busy={loading}>{loading ? "Đang tải giá…" : "Chưa có dữ liệu OHLC độc lập để vẽ biểu đồ."}</p>;

  const range = visibleRange(view, total), { entry, stop, tp1, tp2 } = levels;
  const name = lens && groups.find(({ key }) => key === lens.key)?.name;
  return (
    <div id="price-chart" className="chart" aria-busy={loading}>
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
        <Readout candles={candles} view={view} hover={hover} />
      </div>

      <Plot scene={scene} layers={layers} lens={lens} height={lens ? plotHeight(lens, HEIGHT) : HEIGHT} view={view} hover={hover} loading={loading} onView={show} onHover={setHover}
        label={name ? `Chart nến ${symbol} theo nhóm ${name}` : `Chart nến ${symbol}: giá mua ${decimal(entry)}, cắt lỗ ${decimal(stop)}, chốt ${decimal(tp1)} và ${decimal(tp2)}`} />
      {lens ? <LensBoard lens={lens} /> : null}

      <div className={`layers${lens ? " wrap" : ""}`} role="group" aria-label="Lớp vẽ trên chart">
        <div className="seg" role="group" aria-label="Bộ lớp vẽ">
          {PRESETS.map((preset) => (
            <button key={preset.name} type="button" onClick={() => { setLayers(preset.layers); onGroup(); }}
              aria-pressed={!lens && LEGEND.every(({ layer }) => layers[layer] === preset.layers[layer])}>{preset.name}</button>
          ))}
        </div>
        {lens ? null : (
          <label className="layer">
            <input type="checkbox" checked={LEGEND.every(({ layer }) => layers[layer])} onChange={({ target }) => setLayers(everyLayer(target.checked))} />
            Chọn tất cả
          </label>
        )}
        <select className="field" aria-label="Vẽ chart theo" value={lens?.key ?? ""} onChange={({ target }) => onGroup(target.value || undefined)}>
          <option value="">Theo kế hoạch mua</option>
          <optgroup label="Theo nhóm điểm">{groups.map((group) => <option key={group.key} value={group.key}>{group.name}</option>)}</optgroup>
        </select>
        {lens ? <LensLegend items={lens.legend} /> : (
          <>
            {LEGEND.map(({ layer, name: title, path, color, width, dash, hint }) => (
              <button key={layer} type="button" className="layer" title={hint} aria-pressed={layers[layer]}
                onClick={() => setLayers((current) => ({ ...current, [layer]: !current[layer] }))}>
                <svg width={18} height={10} viewBox="0 0 18 10" aria-hidden="true"><path d={path} stroke={color} strokeWidth={width} strokeDasharray={dash} fill="none" /></svg>
                {title}
              </button>
            ))}
            <span className="layer">
              <svg width={10} height={10} viewBox="0 0 10 10" aria-hidden="true"><path d="M5 0 10 5 5 10 0 5Z" fill="var(--signal)" /></svg>
              Ngày báo BUY
            </span>
          </>
        )}
      </div>
      {lens ? <p className="where"><b>{name}.</b> {lens.hint}</p> : <PriceFacts candles={candles} levels={levels} since={since} shapes={shapes} />}
    </div>
  );
}

/** Giá mới nhất so với các mốc, không theo khung đang xem. */
function PriceFacts({ candles, levels, since, shapes: { fit, supertrend } }: Pick<ChartScene, "candles" | "levels" | "since" | "shapes">) {
  const price = candles[candles.length - 1].close, trend = supertrend[candles.length - 1]?.dir;
  const facts: { name: string; text: string; tone?: string; hint?: string; wide?: boolean }[] = [];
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
  facts.push(...sinceFacts(candles, since).map((fact) => ({ ...fact, wide: true })));
  return (
    <dl className="where" aria-label="Vị trí giá">
      {facts.map(({ name, text, tone, hint, wide }) => <div key={name + tone} title={hint} className={wide ? "wide" : undefined}><dt>{name}</dt><dd className={tone}>{text}</dd></div>)}
    </dl>
  );
}
