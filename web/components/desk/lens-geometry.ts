// Đổi hình của một nhóm điểm (`group-lens.ts`) ra toạ độ, cùng trục ngày và trục giá với nến (ADR-077): ngang chạy từ 0 tới
// 1000, dọc tính bằng px. Test chạy thẳng bằng Node (`npm test`) nên import lúc chạy phải ghi cả đuôi `.ts`.
import type { Measure } from "@/lib/interpret";
import { niceStep, PLOT_BOTTOM, spreadTags, type ChartGeometry } from "./chart-geometry.ts";
import type { Lens, Pane, Sessions, Side } from "./group-lens";

type Scale = ChartGeometry["scale"];

/** Chỗ chừa cho nhóm: phía trên vùng giá ghi tên các khoảng phiên, phía dưới là các khung nhỏ, mỗi khung cao `pane`. */
export interface Room { above: number; below: number; pane: number }

export interface PaneTag { key: string; label: Measure; tone: "own-up" | "own-down" | "own-flat" | "mark"; y: number; at: number }

export interface PaneGeometry {
  key: string;
  top: number;
  fills: { side: Side; d: string }[];
  columns: { plain: string; dark: string; red: string; still: string };
  /** Vết cắt trên các cột cao quá khung. */
  cuts: string;
  line: string;
  own: string;
  middle: string;
  ticks: { y: number; value: number }[];
  digits: number;
  tags: PaneTag[];
}

/** Hàng ghi tên một khoảng phiên, và hàng ghi tên một khung nhỏ (px). */
const SPAN_ROW = 19;
const PANE_HEAD = 19;
/** Phiên hiếm (giá sàn, đứng giá) vẫn phải thấy được khi mỗi phiên chưa tới một px: nửa bề ngang nhỏ nhất của cột. */
const LEAST_HALF = 4;

const round = (value: number) => Math.round(value * 100) / 100;
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

export function roomOf({ spans, panes }: Lens, height: number): Room {
  const rows = Math.max(0, ...spans.map(({ row = 0 }) => row + 1));
  const pane = panes.length ? Math.round(height * (panes.length > 1 ? 0.235 : 0.38)) : 0;
  return { above: rows ? rows * SPAN_ROW - 6 : 0, below: pane * panes.length, pane };
}

/** Phần chênh giữa đường và mức giữa: mỗi đoạn nằm liền một phía là một hình khép kín, cắt đúng chỗ đường băng qua. */
function gapSides(points: readonly { x: number; y: number }[], middle: number): { above: string; below: string } {
  const sides = { above: "", below: "" };
  points.forEach(({ x, y }, index) => {
    const side = y <= middle ? "above" : "below", before = points[index - 1];
    const was = before && (before.y <= middle ? "above" : "below");
    if (side !== was) {
      const cross = before ? round(before.x + ((x - before.x) * (middle - before.y)) / (y - before.y)) : x;
      if (was) sides[was] += `L${cross} ${middle}Z`;
      sides[side] += `M${cross} ${middle}`;
    }
    sides[side] += `L${x} ${y}`;
    if (index === points.length - 1) sides[side] += `L${x} ${middle}Z`;
  });
  return sides;
}

/** Hai đầu trục của một khung nhỏ, theo các phiên đang xem và các mức để so. */
function paneSpan({ kind, around, levels }: Pane, shown: readonly number[]): { low: number; high: number } {
  const marks = levels.map(({ value }) => value);
  if (typeof around === "number") return { low: -around, high: around };
  if (around) {
    const far = Math.max(...[...shown, ...marks].map(Math.abs), 0) * 1.04 || 1;
    return { low: -far, high: far };
  }
  if (kind === "line") {
    const low = Math.min(...shown, ...marks), high = Math.max(...shown, ...marks), pad = (high - low) * 0.08 || 1;
    return { low: low - pad, high: high + pad };
  }
  // Một phiên đột biến không được ép dẹp phần cần so: trục dừng ở hai lần mức cao nhất, cột cao hơn thì cắt ngọn.
  const tallest = Math.max(...shown, 0), top = Math.max(...marks, 0);
  return { low: 0, high: (top ? Math.max(top * 1.08, Math.min(tallest, 2 * top)) : tallest) || 1 };
}

function paneGeometry(pane: Pane, top: number, tall: number, { start, end, x, edge }: Scale): PaneGeometry {
  const head = top + PANE_HEAD, foot = top + tall - 5, half = x(start) * 0.68;
  const shown = pane.values.slice(start, end), numbers = shown.filter((value) => value != null);
  const { low, high } = paneSpan(pane, numbers);
  const y = (value: number) => round(foot - ((clamp(value, low, high) - low) / (high - low)) * (foot - head));
  const across = ({ from, to }: Sessions): [number, number] | null => {
    const left = Math.max(from, start), right = Math.min(to + 1, end);
    return left < right ? [edge(left), edge(right)] : null;
  };

  const fills: PaneGeometry["fills"] = (pane.bands ?? []).flatMap((band) => {
    const at = across(band);
    return at ? [{ side: band.side, d: `M${at[0]} ${y(band.high)}H${at[1]}V${y(band.low)}H${at[0]}Z` }] : [];
  });
  const columns = { plain: "", dark: "", red: "", still: "" };
  let cuts = "", line = "";
  if (pane.kind === "columns") {
    shown.forEach((value, index) => {
      if (value == null) return;
      const at = start + index, { dark } = pane;
      const role = pane.red?.has(at) ? "red" : value === 0 && pane.around ? "still" : dark && at >= dark.from && at <= dark.to ? "dark" : "plain";
      const wide = role === "red" || role === "still" ? Math.max(half, LEAST_HALF) : half;
      const [from, to] = role === "still" ? [y(0) - 2, y(0) + 2] : value > 0 ? [y(value), y(0)] : [y(0), y(value)];
      columns[role] += `M${round(x(at) - wide)} ${from}H${round(x(at) + wide)}V${to}H${round(x(at) - wide)}Z`;
      if (value > high) cuts += `M${edge(at)} ${head + 5}H${edge(at + 1)}`;
    });
  } else {
    const points = shown.flatMap((value, index) => (value == null ? [] : [{ x: x(start + index), y: y(value) }]));
    line = points.map((point, index) => `${index ? "L" : "M"}${point.x} ${point.y}`).join("");
    if (pane.middle != null) {
      const { above, below } = gapSides(points, y(pane.middle));
      fills.push({ side: pane.lowIsGood ? "down" : "up", d: above }, { side: pane.lowIsGood ? "up" : "down", d: below });
    }
  }

  const rules = { own: "", middle: "" };
  const tags = pane.levels.flatMap((level, index): PaneTag[] => {
    const at = across(level), spot = y(level.value);
    if (at) rules[level.role] += `M${at[0]} ${spot}H${at[1]}`;
    return level.label ? [{ key: `${pane.key}${index}`, label: level.label, tone: level.role === "own" ? `own-${level.side ?? "flat"}` : "mark", y: spot, at: spot }] : [];
  });
  spreadTags(tags, tags[0], top, top + tall);

  const ruled = (step: number) => {
    const ticks: PaneGeometry["ticks"] = [];
    for (let k = Math.ceil(low / step); k * step <= high; k++) ticks.push({ y: y(k * step), value: k * step });
    return { step, ticks };
  };
  // Khung thấp nên trục chia thưa; chỉ còn một vạch thì không đọc được thang đo, nên chia nhỏ thêm một nấc.
  const [loose, close] = [1, 2].map((parts) => ruled(niceStep((high - low) / (pane.around ? 4 : 2.5) / parts)));
  const { step, ticks } = loose.ticks.length > 1 ? loose : close;
  return {
    key: pane.key, top, fills, columns, cuts, line, ...rules, ticks, tags,
    digits: String(Number(step.toPrecision(2))).split(".")[1]?.length ?? 0,
  };
}

export function lensGeometry(lens: Lens, scale: Scale, { below, pane }: Room, height: number) {
  const { start, end, low, high, x, edge, y } = scale;

  const zones = lens.zones.flatMap((zone) => {
    const top = Math.min(zone.high ?? high, high), bottom = Math.max(zone.low ?? low, low);
    if (top <= bottom) return [];
    return [{ side: zone.side, weight: zone.weight, d: `M0 ${y(top)}H1000V${y(bottom)}H0Z` }];
  });

  // Nền chạy suốt từ dưới tên xuống hết các khung nhỏ, để nối phiên được đo với số của nó.
  const floor = height - PLOT_BOTTOM;
  const spans = lens.spans.flatMap(({ key, name, row = 0, ...span }) => {
    const from = Math.max(span.from, start), to = Math.min(span.to + 1, end);
    if (from >= to) return [];
    const left = edge(from), right = edge(to), top = 4 + row * SPAN_ROW, rule = top + 15;
    const before = (left + right) / 2 < 500;
    return [{
      key, name, y: top + 6, before, at: round((before ? left : 1000 - right) / 10),
      d: `M${left} ${rule}H${right}V${floor}H${left}Z`, bracket: `M${left} ${rule + 5}V${rule}H${right}V${rule + 5}`,
    }];
  });

  const fans = lens.fans.map(({ key, from, to, start: first, own, usual, side }) => {
    const path = `M${x(from)} ${y(first)}L${x(to)} ${y(usual)}`;
    return { key, side, usual: path, d: `${path}V${y(own)}Z` };
  });

  return { zones, spans, fans, panes: lens.panes.map((item, index) => paneGeometry(item, floor - below + index * pane, pane, scale)) };
}

export type LensGeometry = ReturnType<typeof lensGeometry>;
