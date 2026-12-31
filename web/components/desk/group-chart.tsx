"use client";

import type { ReactNode } from "react";
import { Plot, Readout, useChartView, type ChartScene } from "./chart-plot";
import type { Lens, LegendItem, Mark } from "./group-lens";
import { measureValue } from "./text";

/** Chiều cao của phần nằm dưới chart (px): mỗi thước một hàng, bảng xếp hạng cùng ngành thì cố định. */
const GAUGE_ROW = 38;
const RANKS = 150;
const boardHeight = ({ gauges, ranks }: Lens) => (ranks.length ? RANKS : gauges.length ? gauges.length * GAUGE_ROW + 12 : 0);
/** Dưới mức này thì nến, hay hai khung có cột mọc về hai phía, bẹp tới mức không đọc được. */
const LEAST_PLOT = 190;
const LEAST_WITH_SIDES = 350;

/** Chiều cao chart để cùng phần nằm dưới nó cao chừng `full`; chật quá thì chart giữ mức tối thiểu và cả hình cao thêm. */
export const plotHeight = (lens: Lens, full: number) =>
  Math.max(full - boardHeight(lens), lens.panes.length > 1 && lens.panes[0].kind === "sides" ? LEAST_WITH_SIDES : LEAST_PLOT);

/** Các chỉ báo không có số từng phiên: mỗi chỉ báo một thước, hoặc cả nhóm cùng ngành xếp hàng theo thứ hạng. */
export function LensBoard({ lens: { gauges, ranks, panes } }: { lens: Lens }) {
  if (ranks.length) {
    const place = ranks.length - ranks.findIndex(({ own }) => own), crowded = ranks.length > 12;
    return (
      <div className={`ranks${crowded ? " crowded" : ""}`} style={{ height: RANKS }} role="img" aria-label={`Đứng thứ ${place} trong ${ranks.length} mã cùng ngành`}>
        {ranks.map(({ symbol, rank, own }) => (
          <span key={symbol} className={own ? "own" : undefined}>
            <i className={rank < 0 ? "minus" : "plus"} style={{ height: `${Math.max(2, Math.abs(rank) * 50)}%`, [rank < 0 ? "top" : "bottom"]: "50%" }} />
            <b>{symbol}</b>
          </span>
        ))}
      </div>
    );
  }
  return (
    <div className={`gauges${panes.length > 1 ? " abreast" : ""}`}>
      {gauges.map(({ key, name, at, side, reading, middle }) => (
        <div key={key} style={{ height: GAUGE_ROW }}>
          <span>{name}</span>
          <span className="flat">{middle ? <><span className="word">mức giữa </span>{middle}</> : null}</span>
          <b className={side}>{reading || "không có"}</b>
          <i className="scale"><i className={side} style={{ width: `${Math.abs(at) * 50}%`, [at < 0 ? "right" : "left"]: "50%" }} /></i>
        </div>
      ))}
    </div>
  );
}

const SWATCH: Record<Mark, ReactNode> = {
  own: <path d="M0 5H18" stroke="var(--ink)" strokeWidth={2} />,
  middle: <path d="M0 5H18" stroke="var(--ink-2)" strokeWidth={1.4} strokeDasharray="4 3" />,
  tick: <path d="M9 0V10" stroke="var(--ink)" strokeWidth={1.4} />,
  sides: <><path d="M0 0H8V10H0Z" className="tint up" /><path d="M10 0H18V10H10Z" className="tint down" /></>,
  up: <path d="M1 0H17V10H1Z" className="tint up" />,
  down: <path d="M1 0H17V10H1Z" className="tint down" />,
  column: <path d="M4 10V3M9 10V0M14 10V5" stroke="var(--minus)" strokeWidth={3} />,
  red: <path d="M9 0V10" stroke="var(--down)" strokeWidth={3.5} />,
  still: <path d="M4 5H14" stroke="var(--ink)" strokeWidth={3} />,
  scored: <><path d="M1 4H7V10H1Z" className="column up past" /><path d="M10 0H16V10H10Z" className="column up" /></>,
  window: <path d="M1 0H17V10H1Z" className="window" />,
  supertrend: <path d="M0 7H8V3H18" stroke="var(--st-down)" strokeWidth={1.8} />,
  fit: <path d="M1 8 17 2" stroke="var(--fit)" strokeWidth={2.4} />,
  squeeze: <path d="M1 0H17V10H1Z" fill="var(--squeeze)" />,
};

/** Chú giải của hình đang vẽ; chỉ báo nào không có khung riêng thì ghi luôn số của mã và mức giữa. */
export function LensLegend({ items }: { items: readonly LegendItem[] }) {
  return items.map(({ mark, name, value, middle, side }) => (
    <span key={name} className="layer">
      {mark ? <svg width={18} height={10} viewBox="0 0 18 10" fill="none" aria-hidden="true">{SWATCH[mark]}</svg> : null}
      {name}
      {value ? <b className={side}>{measureValue(value)}</b> : null}
      {middle ? <span className="flat">mức giữa {measureValue(middle)}</span> : null}
    </span>
  ));
}

const HEIGHT = 300;

/** Chart nhỏ của một nhóm, nằm ngay trong phần giải thích của nhóm đó. */
export function GroupChart({ scene, lens, name, loading }: { scene: ChartScene; lens: Lens; name: string; loading: boolean }) {
  const { view, show, hover, setHover } = useChartView(scene.symbol, lens.key, { count: lens.sessions, back: 0 });
  return (
    <div className="group-chart">
      <Readout candles={scene.candles} view={view} hover={hover} />
      <Plot scene={scene} layers={lens.layers} lens={lens} height={plotHeight(lens, HEIGHT)} label={`Chart ${scene.symbol} theo nhóm ${name}`}
        view={view} hover={hover} loading={loading} onView={show} onHover={setHover} />
      <LensBoard lens={lens} />
      <div className="layers wrap"><LensLegend items={lens.legend} /></div>
      <p>{lens.hint}</p>
    </div>
  );
}
