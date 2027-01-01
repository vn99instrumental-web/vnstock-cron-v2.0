// Đổi hình của một nhóm điểm (`group-lens.ts`) ra toạ độ, cùng trục ngày và trục giá với nến (ADR-077): ngang chạy từ 0 tới
// 1000, dọc tính bằng px. Test chạy thẳng bằng Node (`npm test`) nên import lúc chạy phải ghi cả đuôi `.ts`.
import type { Measure } from "@/lib/interpret";
import { niceStep, PLOT_BOTTOM, spreadTags, type ChartGeometry } from "./chart-geometry.ts";
import type { Lens, Pane, Sessions, Side, Span } from "./group-lens";

type Scale = ChartGeometry["scale"];

/** Chỗ chừa cho nhóm: phía trên vùng giá ghi tên các khoảng phiên, phía dưới là các khung nhỏ, mỗi khung cao `pane`. */
export interface Room { above: number; below: number; pane: number }

export interface PaneTag { key: string; label: Measure; tone: "own-up" | "own-down" | "own-flat" | "mark"; y: number; at: number }

/** Màu của cột; "past" là phiên hay quý không vào điểm, vẽ nhạt. */
export type ColumnRole = "plain" | "dark" | "red" | "still" | "up" | "down" | "dark past" | "still past" | "up past" | "down past";

export interface PaneGeometry {
  key: string;
  top: number;
  fills: { side: Side; d: string }[];
  columns: Record<ColumnRole, string>;
  /** Vết cắt trên các cột cao quá khung. */
  cuts: string;
  line: string;
  own: string;
  middle: string;
  ticks: { y: number; value: number; digits: number }[];
  tags: PaneTag[];
}

/** Phần nằm dưới chart (px): mỗi thước một hàng, bảng xếp hạng cùng ngành thì cố định. */
export const GAUGE_ROW = 38;
export const RANKS_HEIGHT = 150;
/** Dưới mức này thì nến bẹp tới mức không đọc được; mỗi khung có cột mọc về hai phía cần thêm một khoảng nữa. */
const LEAST_PLOT = 190;
const SIDES_ROOM = 80;

/** Hàng ghi tên một khoảng phiên, và hàng ghi tên một khung nhỏ (px). */
const SPAN_ROW = 19;
const PANE_HEAD = 19;
/** Phiên hiếm (giá sàn, đứng giá) vẫn phải thấy được khi mỗi phiên chưa tới một px: nửa bề ngang nhỏ nhất của cột. */
const LEAST_HALF = 4;
/** Cột mọc từ mức giữa thấp tới đâu cũng thấy được nó ở phía nào (px). */
const LEAST_TALL = 1.5;
/** Khe giữa hai cột phủ nhiều phiên đứng sát nhau. */
const BLOCK_GAP = 3;
/** Hai số trên trục cách nhau ít nhất chừng này thì chữ không chồng nhau (px). */
const LEAST_TICK = 13;

const round = (value: number) => Math.round(value * 100) / 100;
/** Số chữ số lẻ cần để viết đủ một số tròn: 0,25 là hai, 5 là không. */
const decimals = (value: number) => String(Number(value.toPrecision(2))).split(".")[1]?.length ?? 0;
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

/** Chiều cao chart để cùng phần nằm dưới nó cao chừng `full`; chật quá thì chart giữ mức tối thiểu và cả hình cao thêm. */
export function plotHeight({ gauges, ranks, panes }: Lens, full: number): number {
  const board = ranks.length ? RANKS_HEIGHT : gauges.length ? gauges.length * GAUGE_ROW + 12 : 0;
  return Math.max(full - board, LEAST_PLOT + SIDES_ROOM * panes.filter(({ kind }) => kind === "sides").length);
}

export function roomOf({ spans, panes }: Lens, height: number): Room {
  const rows = Math.max(0, ...spans.map(({ row = 0 }) => row + 1));
  // Cột mọc về hai phía thì mỗi phía chỉ còn nửa khung, nên khung phải cao hơn.
  const pane = panes.length ? Math.round(height * (panes.length === 1 ? 0.38 : panes[0].kind === "sides" ? 0.275 : 0.235)) : 0;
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

/** Hai đầu trục của một khung nhỏ, theo các phiên đang xem (`scored` là các phiên được chấm) và các mức để so. */
function paneSpan({ kind, around, blocks, levels, middle = 0, full, least = 0, log }: Pane, shown: readonly number[], scored: readonly number[]): { low: number; high: number } {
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
  // Một phiên đột biến không được ép dẹp phần cần so. Cột cao hơn trục thì cắt ngọn.
  if (kind === "sides") {
    // Hai phía cùng một tỷ lệ, nhưng phía nào ít số thì ngắn hơn, để cột ở phía kia được cao.
    const away = (value: number) => (log ? Math.log(value / middle) : value - middle), far = shown.map(away).filter((value) => value && Number.isFinite(value));
    const usual = far.map(Math.abs).sort((a, b) => a - b)[Math.floor((far.length - 1) * 0.8)] ?? 0;
    // Trục luôn chứa chỗ được đủ điểm, và dừng ở ba lần khoảng cách ấy (không biết chỗ đó thì hai lần phiên được chấm xa nhất).
    // Chỉ vài phiên cá biệt bị cắt ngọn: số lớn là chuyện thường của mã này thì trục cao theo.
    const unit = full == null ? 2 * Math.max(0, ...scored.map(away).map(Math.abs)) : 3 * away(full), most = Math.max(unit, 1.3 * usual);
    const reach = (side: 1 | -1) => Math.min(Math.max(0, ...[...far, ...marks.map(away)].map((value) => value * side)), most || Infinity);
    const both = Math.max(least, full == null ? 0.2 * Math.max(reach(1), reach(-1)) : away(full));
    const [up, down] = ([1, -1] as const).map((side) => Math.max(reach(side), both) * 1.04 || 1);
    return log ? { low: middle / Math.exp(down), high: middle * Math.exp(up) } : { low: middle - down, high: middle + up };
  }
  // Mọc từ 0: trục dừng ở hai lần mức cao nhất. Chỉ có vài cột lớn thì ở bốn lần, vì cột nào cũng đáng đọc.
  const limit = (blocks ? 4 : 2) * Math.max(...marks.map(Math.abs), 0) || Infinity;
  const low = Math.min(Math.max(Math.min(...shown, 0), -limit), Math.min(...marks, 0) * 1.08);
  return { low, high: Math.max(Math.min(Math.max(...shown, 0), limit), Math.max(...marks, 0) * 1.08) || (low ? 0 : 1) };
}

function paneGeometry(pane: Pane, top: number, tall: number, { start, end, x, edge }: Scale): PaneGeometry {
  const head = top + PANE_HEAD, foot = top + tall - 5, half = x(start) * 0.68, { dark, middle = 0 } = pane;
  const shown = pane.values.slice(start, end), under = (pane.below ?? []).slice(start, end).map((value) => (value == null ? null : middle - value));
  const inDark = (index: number) => dark != null && index >= dark.from && index <= dark.to;
  const { low, high } = paneSpan(pane, [...shown, ...under].filter((value) => value != null), pane.values.filter((value, index): value is number => value != null && inDark(index)));
  const part = (value: number) => (pane.log ? Math.log(value / low) / Math.log(high / low) : (value - low) / (high - low));
  const y = (value: number) => round(foot - part(clamp(value, low, high)) * (foot - head));
  const across = ({ from, to }: Sessions): [number, number] | null => {
    const left = Math.max(from, start), right = Math.min(to + 1, end);
    return left < right ? [edge(left), edge(right)] : null;
  };

  const fills: PaneGeometry["fills"] = (pane.bands ?? []).flatMap((band) => {
    const at = across(band);
    return at ? [{ side: band.side, d: `M${at[0]} ${y(band.high)}H${at[1]}V${y(band.low)}H${at[0]}Z` }] : [];
  });
  const columns: PaneGeometry["columns"] = { plain: "", dark: "", red: "", still: "", up: "", down: "", "dark past": "", "still past": "", "up past": "", "down past": "" };
  let cuts = "", line = "";
  const cut = (value: number, left: number, right: number) => {
    if (value > high) cuts += `M${left} ${head + 5}H${right}`;
    if (value < low) cuts += `M${left} ${foot - 5}H${right}`;
  };
  if (pane.kind === "line") {
    const points = shown.flatMap((value, index) => (value == null ? [] : [{ x: x(start + index), y: y(value) }]));
    line = points.map((point, index) => `${index ? "L" : "M"}${point.x} ${point.y}`).join("");
    if (pane.middle != null) {
      const sides = gapSides(points, y(pane.middle));
      fills.push({ side: pane.lowIsGood ? "down" : "up", d: sides.above }, { side: pane.lowIsGood ? "up" : "down", d: sides.below });
    }
  } else if (pane.blocks) {
    for (const block of pane.blocks) {
      const at = across(block);
      if (!at) continue;
      const left = at[0] + BLOCK_GAP, right = Math.max(left, at[1] - BLOCK_GAP);
      columns[block.role] += `M${left} ${y(Math.max(block.value, 0))}H${right}V${y(Math.min(block.value, 0))}H${left}Z`;
      cut(block.value, ...at);
    }
  } else if (pane.kind === "sides") {
    const base = y(middle), wide = pane.below ? Math.max(x(start), LEAST_HALF) : half;
    const column = (value: number | null, index: number) => {
      // Phía kia có số mà phía này bằng 0 thì chỉ là không có gì để vẽ.
      if (value == null || (pane.below && value === middle)) return;
      const side = value > middle ? "up" : value < middle ? "down" : "still";
      const [from, to] = side === "still" ? [base - 2, base + 2] : side === "up" ? [Math.min(y(value), base - LEAST_TALL), base] : [base, Math.max(y(value), base + LEAST_TALL)];
      columns[inDark(index) ? side : `${side} past` as const] += `M${round(x(index) - wide)} ${from}H${round(x(index) + wide)}V${to}H${round(x(index) - wide)}Z`;
      cut(value, edge(index), edge(index + 1));
    };
    for (const side of [shown, under]) side.forEach((value, index) => column(value, start + index));
  } else {
    shown.forEach((value, index) => {
      if (value == null) return;
      const at = start + index;
      const role = pane.red?.has(at) ? "red" : value === 0 && pane.around ? "still" : inDark(at) ? "dark" : "plain";
      const wide = role === "red" || role === "still" ? Math.max(half, LEAST_HALF) : half;
      const [from, to] = role === "still" ? [y(0) - 2, y(0) + 2] : value > 0 ? [y(value), y(0)] : [y(0), y(value)];
      columns[role] += `M${round(x(at) - wide)} ${from}H${round(x(at) + wide)}V${to}H${round(x(at) - wide)}Z`;
      if (value > high) cut(value, edge(at), edge(at + 1));
    });
  }

  const rules = { own: "", middle: "" };
  const tags = pane.levels.flatMap((level, index): PaneTag[] => {
    const at = across(level), spot = y(level.value);
    if (at) rules[level.role] += `M${at[0]} ${spot}H${at[1]}`;
    return level.label ? [{ key: `${pane.key}${index}`, label: level.label, tone: level.role === "own" ? `own-${level.side ?? "flat"}` : "mark", y: spot, at: spot }] : [];
  });
  // Chừa hai px với nhãn của khung nằm trên.
  spreadTags(tags, tags[0], top + 2, top + tall);

  const ruled = (step: number) => {
    const ticks: PaneGeometry["ticks"] = [];
    const add = (value: number, digits: number) => {
      // Trục theo tỷ lệ thì các số lớn dồn vào nhau, còn khung thấp mà chia nhỏ thì số nào cũng sát nhau: bỏ bớt số nào quá sát số trước.
      if (ticks.length && ticks[ticks.length - 1].y - y(value) < LEAST_TICK) return;
      // Hai phía đều là số đếm thì phía dưới không mang dấu trừ.
      ticks.push({ y: y(value), value: pane.below ? Math.abs(value) : value, digits });
    };
    if (pane.log && high > 6 * low) {
      // Trục theo tỷ lệ mà dài thì chia theo số gấp đôi: 0,5 rồi 1, 2, 4.
      for (let k = Math.ceil(Math.log2(low)); 2 ** k <= high; k++) add(2 ** k, decimals(2 ** k));
    } else {
      for (let k = Math.ceil(low / step); k * step <= high; k++) add(k * step, decimals(step));
    }
    return ticks;
  };
  // Khung thấp nên trục chia thưa; chỉ còn một vạch thì không đọc được thang đo, nên chia nhỏ thêm một nấc. Số đếm thì bước là số nguyên.
  const parts = pane.around || (pane.kind === "sides" && !pane.log) ? 4 : 2.5;
  const [loose, close] = [1, 2].map((times) => niceStep((high - low) / parts / times)).map((step) => ruled(pane.below ? Math.ceil(step) : step));
  return { key: pane.key, top, fills, columns, cuts, line, ...rules, ticks: loose.length > 1 ? loose : close, tags };
}

export function lensGeometry(lens: Lens, scale: Scale, { below, pane }: Room, height: number) {
  const { start, end, low, high, x, edge, y } = scale;

  const zones = lens.zones.flatMap((zone) => {
    const top = Math.min(zone.high ?? high, high), bottom = Math.max(zone.low ?? low, low);
    if (top <= bottom) return [];
    return [{ side: zone.side, weight: zone.weight, d: `M0 ${y(top)}H1000V${y(bottom)}H0Z` }];
  });

  // Nền chạy suốt từ dưới tên xuống hết các khung nhỏ, để nối phiên được đo với số của nó. Thời đoạn đang xem cắt mất phía
  // nào của khoảng thì ngoặc để hở phía đó, và tên có mũi tên chỉ về phần còn lại.
  const floor = height - PLOT_BOTTOM;
  const pointed = (name: string, { from, to }: Sessions) => `${from < start ? "← " : ""}${name}${to >= end ? " →" : ""}`;
  const seen = lens.spans.filter(({ from, to }) => to >= start && from < end);
  const spans = seen.map((span) => {
    const { key, name, row = 0 } = span, left = edge(Math.max(span.from, start)), right = edge(Math.min(span.to + 1, end));
    const top = 4 + row * SPAN_ROW, rule = top + 15, before = (left + right) / 2 < 500;
    return {
      key, name: { text: pointed(name, span), y: top + 6, before, at: round((before ? left : 1000 - right) / 10) },
      d: `M${left} ${rule}H${right}V${floor}H${left}Z`,
      bracket: `M${left} ${span.from < start ? rule : `${rule + 5}V${rule}`}H${right}${span.to >= end ? "" : `V${rule + 5}`}`,
    };
  });

  // Khoảng nằm hẳn ngoài thời đoạn đang xem thì tên đứng ở mép phía đó, để biết đường trên hình từ đâu tới. Hàng đang có tên
  // của khoảng khác thì thôi, cho chữ không đè nhau.
  const aside = [0, 1].flatMap((row) => {
    const own = lens.spans.filter((span) => (span.row ?? 0) === row);
    if (own.some((span) => seen.includes(span))) return [];
    return [own.filter(({ to }) => to < start), own.filter(({ from }) => from >= end)].flatMap((group: Span[], side) => (group.length ? [{
      key: `${row}${side ? "after" : "before"}`, y: 10 + row * SPAN_ROW, before: !side, at: 0,
      text: pointed(group.map(({ name, away = name }, index) => (index ? away.charAt(0).toLowerCase() + away.slice(1) : away)).join(", "), group[0]),
    }] : []));
  });

  const fans = lens.fans.map(({ key, from, to, start: first, own, usual, side }) => {
    const path = `M${x(from)} ${y(first)}L${x(to)} ${y(usual)}`;
    return { key, side, usual: path, d: `${path}V${y(own)}Z` };
  });

  return { zones, spans, aside, fans, panes: lens.panes.map((item, index) => paneGeometry(item, floor - below + index * pane, pane, scale)) };
}

export type LensGeometry = ReturnType<typeof lensGeometry>;
