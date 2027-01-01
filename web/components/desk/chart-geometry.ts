// Đổi nến và các mức giá thành toạ độ cho chart của giao diện "Bàn giao dịch" (ADR-067). Ngang chạy từ 0 tới 1000 (hình
// co giãn theo bề rộng khung), dọc tính bằng px. Chỉ để vẽ: mọi số vào điểm do pipeline Python tính.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { BuyMarker } from "@/components/price-chart";
import type { Candle, Levels } from "@/lib/chart";
import type { Measure } from "@/lib/interpret";
import type { PriceMark, PriceZone } from "./group-lens";

export type Layer = "range52" | "fit20" | "plan" | "entry" | "squeeze" | "stLine" | "pct";
export type Layers = Readonly<Record<Layer, boolean>>;

/** Ô "Chọn tất cả": đánh dấu thì bật mọi lớp vẽ, bỏ dấu thì tắt hết. */
export const everyLayer = (on: boolean): Layers => ({ range52: on, fit20: on, plan: on, entry: on, squeeze: on, stLine: on, pct: on });

/** Khung xem: bao nhiêu phiên, và mép phải lùi bao nhiêu phiên so với phiên mới nhất. */
export interface ChartView { count: number; back: number }
export interface ChartRange { start: number; end: number; count: number }

type Bar = Pick<Candle, "date" | "open" | "high" | "low" | "close">;

/** Hình tính sẵn cho cả chuỗi nến, để kéo và phóng không phải tính lại. */
export interface ChartShapes {
  supertrend: readonly { value: number | null; dir: "up" | "down" | null }[];
  squeeze: readonly boolean[];
  fit: { from: number; first: number; last: number } | null;
}

export interface PriceTag {
  key: string;
  name: string;
  price: number;
  /** So với giá mua, tính bằng phần trăm. */
  change: number | null;
  tone: "target" | "stop" | "entry" | "above" | "below" | "last-up" | "last-down" | "mark" | "own-up" | "own-down" | "own-flat";
  /** Mốc của nhóm điểm: tên có thể kèm số ("P/E 14,3"). */
  label?: Measure;
  /** Nhãn của cả một dải giá, nên không ghi giá. */
  zone?: true;
  /** Mốc nằm ngoài khung giá: nhãn đứng ở mép trên hay mép dưới. */
  beyond?: "up" | "down";
  /** Mốc có vạch ngang chạy hết chart. */
  line?: true;
  /** Đúng mức giá trên trục dọc. */
  y: number;
  /** Chỗ đặt nhãn, sau khi các nhãn sát nhau được giãn ra. */
  at: number;
}

const WIDTH = 1000;
/** Lề trên, lề dưới (chỗ ghi ngày) của vùng vẽ. */
export const PLOT_TOP = 14;
export const PLOT_BOTTOM = 24;
const LEAST_SESSIONS = 5;
const TAG_GAP = 25;
const TAG_HALF = 11;
/** Tên đường 52 tuần: tâm chữ cách đường và nửa chiều cao chữ (px); bề dài chữ trên máy tính và điện thoại, chia chart làm 20 phần. */
const NAME_AWAY = 10;
const NAME_HALF = 7;
const NAME_DESKTOP = 4;
const NAME_PHONE = 9;

const round = (value: number) => Math.round(value * 100) / 100;
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

// ── Khung xem ──

export function visibleRange(view: ChartView, total: number): ChartRange {
  const count = clamp(Math.round(view.count), Math.min(LEAST_SESSIONS, total), total);
  const end = total - clamp(Math.round(view.back), 0, total - count);
  return { start: end - count, end, count };
}

/** Phóng to (`factor` dưới 1) hay thu nhỏ, giữ yên phiên nằm ở phần `at` của bề ngang; 1 là mép phải. */
export function zoomed(view: ChartView, total: number, factor: number, at = 1): ChartView {
  const { start, count } = visibleRange(view, total);
  const next = clamp(Math.round(count * factor), Math.min(LEAST_SESSIONS, total), total);
  const from = clamp(Math.round(start + at * (count - next)), 0, total - next);
  return { count: next, back: total - next - from };
}

/** Lùi về quá khứ `sessions` phiên; số âm là tiến về phiên mới nhất. */
export function moved(view: ChartView, total: number, sessions: number): ChartView {
  const { end, count } = visibleRange(view, total);
  return { count, back: clamp(total - end + sessions, 0, total - count) };
}

// ── Hình ──

/** Bước chia trục giá: số tròn nhỏ nhất đủ thưa. */
export function niceStep(raw: number): number {
  const unit = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 2.5, 5, 10].map((times) => times * unit).find((step) => step >= raw) ?? 10 * unit;
}

/** Biên giá của trục dọc: theo nến đang xem, nới thêm cho các mức của kế hoạch mua hay của nhóm điểm. */
function priceSpan(bars: readonly Bar[], levels: readonly (number | null | undefined)[]): { low: number; high: number } {
  let low = Math.min(...bars.map((bar) => bar.low)), high = Math.max(...bars.map((bar) => bar.high));
  // Cắt lỗ, chốt lời hay nằm ngoài biên giá đang xem: nới trục cho thấy vạch, miễn nến còn chiếm ít nhất nửa chiều cao.
  const candles = high - low;
  for (const level of levels) {
    if (level == null) continue;
    const lower = Math.min(low, level), upper = Math.max(high, level);
    if (upper - lower <= 2 * candles) { low = lower; high = upper; }
  }
  if (high <= low) high = low + 1;
  const pad = (high - low) * 0.06;
  return { low: low - pad, high: high + pad };
}

/** Nhãn ngày: đầu tháng khi xem dài, ngày/tháng khi xem ngắn. */
function dayLabels(bars: readonly Bar[], { start, end, count }: ChartRange, x: (index: number) => number): { x: number; text: string }[] {
  const labels: { x: number; text: string }[] = [];
  if (count <= 90) {
    const step = Math.max(1, Math.ceil(count / 8));
    for (let i = end - 1; i >= start && x(i) >= 20; i -= step) {
      const [, month, day] = bars[i].date.split("-");
      labels.push({ x: round(Math.min(x(i), 978) / 10), text: `${day}/${month}` });
    }
    return labels;
  }
  let last = -Infinity;
  for (let i = start + 1; i < end; i++) {
    const [year, month] = bars[i].date.split("-");
    if (bars[i - 1].date.startsWith(`${year}-${month}`)) continue;
    const at = x(i), number = Number(month);
    // Xem rất dài thì chỉ ghi đầu mỗi quý.
    if ((count > 400 && number % 3 !== 1) || at - last < 54 || at < 14 || at > 985) continue;
    labels.push({ x: round(at / 10), text: number === 1 || !labels.length ? `T${number}/${year.slice(2)}` : `T${number}` });
    last = at;
  }
  return labels;
}

/** Giãn các nhãn sát nhau: nhãn `fixed` đứng yên, nhãn khác lùi dần ra hai phía, rồi cả cột dời vào giữa `top` và `bottom`. */
export function spreadTags<Tag extends { y: number; at: number }>(tags: readonly Tag[], fixed: Tag | undefined, top: number, bottom: number): void {
  if (!fixed) return;
  for (const side of [-1, 1]) {
    let edge = fixed.at;
    const others = tags.filter((tag) => tag !== fixed && (side < 0 ? tag.y < fixed.y : tag.y >= fixed.y));
    for (const tag of others.sort((a, b) => side * (a.y - b.y))) {
      tag.at = edge = side < 0 ? Math.min(tag.y, edge - TAG_GAP) : Math.max(tag.y, edge + TAG_GAP);
    }
  }
  const spots = tags.map((tag) => tag.at);
  const above = top + TAG_HALF - Math.min(...spots), below = Math.max(...spots) - (bottom - TAG_HALF);
  const shift = above > 0 ? above : below > 0 ? -below : 0;
  for (const tag of tags) tag.at = round(tag.at + shift);
}

export function chartGeometry({ bars, levels, markers, shapes, range, layers, height, marks = [], zones = [], keep52 = false, above = 0, below = 0 }: {
  bars: readonly Bar[];
  levels: Levels;
  markers: readonly BuyMarker[];
  shapes: ChartShapes;
  range: ChartRange;
  layers: Layers;
  height: number;
  /** Chart theo nhóm điểm: các mức giá và dải giá để so, và chỗ chừa trên và dưới vùng giá (px). */
  marks?: readonly PriceMark[];
  zones?: readonly PriceZone[];
  /** Nhóm so với đỉnh và đáy 52 tuần: nới trục cho thấy hai đường này, đường nào vẫn nằm ngoài thì tên đứng ở mép phía đó. */
  keep52?: boolean;
  above?: number;
  below?: number;
}) {
  const { start, end, count } = range;
  const top = PLOT_TOP + above, bottom = height - PLOT_BOTTOM - below, tall = bottom - top;
  const { low, high } = priceSpan(bars.slice(start, end), [
    ...(layers.plan ? [levels.stop, levels.tp1, levels.tp2] : []), ...(keep52 ? [levels.low52w, levels.high52w] : []), ...marks.map(({ price }) => price),
  ]);
  const slot = WIDTH / count;
  const x = (index: number) => round((index - start + 0.5) * slot);
  /** Mép trái của một phiên. */
  const edge = (index: number) => round((index - start) * slot);
  const y = (price: number) => round(bottom - ((price - low) / (high - low)) * tall);
  const inside = (price: number | null | undefined): price is number => price != null && price >= low && price <= high;

  const candles = { up: { wicks: "", bodies: "" }, down: { wicks: "", bodies: "" } };
  const half = slot * 0.32;
  for (let i = start; i < end; i++) {
    const bar = bars[i], side = bar.close >= bar.open ? candles.up : candles.down;
    const head = y(Math.max(bar.open, bar.close)), foot = Math.max(round(head + 1), y(Math.min(bar.open, bar.close)));
    side.wicks += `M${x(i)} ${y(bar.high)}V${y(bar.low)}`;
    side.bodies += `M${round(x(i) - half)} ${head}H${round(x(i) + half)}V${foot}H${round(x(i) - half)}Z`;
  }

  const supertrend = { up: "", down: "" };
  for (let i = start + 1; layers.stLine && i < end; i++) {
    const before = shapes.supertrend[i - 1], now = shapes.supertrend[i];
    // Bỏ đoạn ngay lúc đổi chiều: hai đầu nằm hai bên giá.
    if (before?.value == null || now?.value == null || now.dir == null || before.dir !== now.dir) continue;
    supertrend[now.dir] += `M${x(i - 1)} ${y(before.value)}L${x(i)} ${y(now.value)}`;
  }

  // Các phiên nén liền nhau thành một dải.
  let squeeze = "";
  for (let i = start, from = -1; layers.squeeze && i <= end; i++) {
    const on = i < end && shapes.squeeze[i];
    if (on && from < 0) from = i;
    if (!on && from >= 0) {
      squeeze += `M${edge(from)} ${top}H${edge(i)}V${bottom}H${edge(from)}Z`;
      from = -1;
    }
  }

  let fit = "";
  if (layers.fit20 && shapes.fit && shapes.fit.from < end) {
    const { from, first, last } = shapes.fit, left = Math.max(from, start);
    const on = (index: number) => first + ((last - first) * (index - from)) / (bars.length - 1 - from);
    fit = `M${x(left)} ${y(on(left))}L${x(end - 1)} ${y(on(end - 1))}`;
  }

  const step = niceStep((high - low) / Math.max(3, Math.round(tall / 62)));
  const digits = String(Number(step.toPrecision(2))).split(".")[1]?.length ?? 0;
  const ticks: { y: number; price: number }[] = [];
  for (let k = Math.ceil(low / step); k * step <= high; k++) ticks.push({ y: y(k * step), price: k * step });

  const { entry } = levels, latest = bars[end - 1];
  const tags: PriceTag[] = [];
  const tag = (key: string, name: string, price: number | null, tone: PriceTag["tone"], withChange = false) => {
    if (!inside(price)) return;
    tags.push({ key, name, price, tone, change: withChange && entry ? (price / entry - 1) * 100 : null, y: y(price), at: y(price) });
  };
  if (layers.plan) {
    tag("tp2", "Chốt 2", levels.tp2, "target", true);
    tag("tp1", "Chốt 1", levels.tp1, "target", true);
    tag("stop", "Cắt lỗ", levels.stop, "stop", true);
  }
  if (layers.entry) tag("entry", "Entry", entry, "entry");
  if (layers.pct && entry != null) {
    for (const away of [6, 3, -3, -6]) {
      tag(`pct${away}`, `${away > 0 ? "+" : "−"}${Math.abs(away)}%`, entry * (1 + away / 100), away > 0 ? "above" : "below");
    }
  }
  // Giá đang đúng bằng mức mua thì một nhãn là đủ.
  if (!layers.entry || entry == null || Math.abs(latest.close - entry) > 1e-9) {
    tag("price", "Giá", latest.close, latest.close >= latest.open ? "last-up" : "last-down");
  }
  for (const { key, label, price, line } of marks) {
    const beyond = price > high ? "up" : price < low ? "down" : undefined, at = beyond ? (beyond === "up" ? top : bottom) : y(price);
    tags.push({ key, name: label.name, label, price, line, tone: "mark", beyond, change: null, y: at, at });
  }
  for (const { label, side, own, low: from, high: to } of zones) {
    const head = Math.min(to ?? high, high), foot = Math.max(from ?? low, low), at = round((y(head) + y(foot)) / 2);
    if (!label || y(foot) - y(head) < 6) continue;
    const tone = own ? `own-${side}` as const : side === "up" ? "above" : side === "down" ? "below" : "mark";
    tags.push({ key: `zone${head}`, name: label.name, label, price: (head + foot) / 2, zone: true, tone, change: null, y: at, at });
  }
  // Có khung nhỏ bên dưới thì nhãn giá dừng ở đáy vùng giá, để không chồng lên nhãn của khung đó.
  spreadTags(tags, tags.find(({ key }) => key === "entry") ?? tags.find(({ key }) => key === "price"), 0, below ? bottom : height);

  // Thang bên phải trục: hai chặng lời và khoảng lỗ, chỉ vẽ khi thấy đủ cả bốn mức.
  const { stop, tp1, tp2 } = levels;
  const ladder = layers.plan && inside(stop) && inside(tp2) && inside(tp1) && inside(entry)
    ? { second: y(tp2), first: y(tp1), entry: y(entry), stop: y(stop) }
    : null;

  // Tên đường 52 tuần nằm phía ngoài đường, sát mép trái. Vạch giá chạy qua chữ thì sang phía trong, kẹt cả hai thì ghi ngay trên
  // đường; vướng nến thì dời sang phải. Luôn lấy chỗ đè lên ít nến nhất, bằng nhau thì theo thứ tự vừa kể.
  const nameSpot = (line: number, away: number): { nameX: number; nameY: number } => {
    let nameX = 0, nameY = line, least = Infinity;
    for (const at of [line + away, line - away, line]) {
      const over = (head: number, foot: number) => head <= at + NAME_HALF && foot >= at - NAME_HALF;
      if (at !== line && tags.some((tag) => over(tag.y, tag.y))) continue;
      const hits = bars.slice(start, end).map((bar) => Number(over(y(bar.high), y(bar.low))));
      const covered = (from: number, parts: number) => hits
        .slice(Math.floor((from * count) / 20), Math.ceil(((from + parts) * count) / 20)).reduce((sum, hit) => sum + hit, 0);
      for (let from = 0; from <= 20 - NAME_PHONE; from++) {
        const cost = 2 * covered(from, NAME_DESKTOP) + covered(from, NAME_PHONE);
        if (cost < least) { least = cost; nameX = from * 5; nameY = round(at); }
      }
    }
    return { nameX, nameY };
  };
  const range52 = (layers.range52 ? [["Đỉnh 52 tuần", levels.high52w, -NAME_AWAY], ["Đáy 52 tuần", levels.low52w, NAME_AWAY]] as const : [])
    .flatMap(([name, price, away]) => {
      if (price == null || !(keep52 || inside(price))) return [];
      const beyond: PriceTag["beyond"] = price > high ? "up" : price < low ? "down" : undefined;
      const line = beyond === "up" ? top : beyond === "down" ? bottom : y(price);
      // Kéo về hồi giá còn cao hơn hẳn hay thấp hơn hẳn thì cả hai đường nằm cùng một phía: đường gần khung giá hơn ghi ở hàng trong.
      const row = NAME_AWAY + (beyond === (away < 0 ? "up" : "down") ? 0 : 2 * NAME_HALF + 1);
      return [{ name, price, beyond, y: line, ...(beyond ? nameSpot(beyond === "up" ? line + row : line - row, 0) : nameSpot(line, away)) }];
    });

  const dayOf = new Map(bars.slice(start, end).map((bar, index) => [bar.date, start + index]));
  const signals = markers.flatMap((marker) => {
    const index = dayOf.get(marker.date);
    return index === undefined || !inside(marker.price) ? [] : [{ marker, x: round(x(index) / 10), y: y(marker.price) }];
  });

  return {
    candles, supertrend, squeeze, fit, ticks, digits, days: dayLabels(bars, range, x), tags, ladder, range52, signals,
    scale: { start, end, top, bottom, low, high, x, edge, y },
  };
}

export type ChartGeometry = ReturnType<typeof chartGeometry>;
