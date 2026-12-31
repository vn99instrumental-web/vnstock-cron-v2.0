// Chart theo nhóm điểm (ADR-077): chọn một nhóm của công thức v5 thì chart chỉ vẽ thứ nhóm đó đo, đặt cạnh mức giữa, là
// mức mà điểm đổi từ cộng sang trừ. File này nói vẽ gì; `lens-geometry.ts` đổi ra toạ độ.
// Số đo, điểm và mức giữa lấy từ dòng dữ liệu của pipeline. Web chỉ dựng lại các phiên trước để có hình.
// Test chạy thẳng bằng Node (`npm test`) nên import lúc chạy phải ghi cả đuôi `.ts`.
import type { Candle } from "@/lib/chart";
import type { BuyBreakdown } from "@/lib/display-fields";
import type { FactorGroupView, Measure } from "@/lib/interpret";
import type { Layers } from "./chart-geometry";
import { decimal, fewDigits, measureValue } from "./text.ts";

/** Được cộng điểm, bị trừ điểm, hay không. */
export type Side = "up" | "down" | "flat";

/** Khoảng phiên, tính bằng thứ tự nến, kể cả hai đầu. */
export interface Sessions { from: number; to: number }

/** Mức giá mà nhóm so với: nhãn ở cột phải, và một vạch ngang nếu `line`. */
export interface PriceMark { key: string; label: Measure; price: number; line?: true }

/** Dải giá tô nền; null là không có giới hạn phía đó. `label`: điểm của chỉ báo khi giá nằm trong dải, ghi ở cột phải. `own`: dải mà mã đang ở. */
export interface PriceZone { low: number | null; high: number | null; side: Side; weight?: number; label?: Measure; own?: boolean }

/** Các phiên mà chỉ báo đo. Tên ghi phía trên giá; `row` 1 là hàng dưới, cho khoảng nằm sát hay lồng trong khoảng trước. */
export interface Span extends Sessions { key: string; name: string; row?: 1 }

/** Từ giá `start` của phiên `from`: mã này đã đi tới `own`, còn đi như trung bình các mã thì tới `usual`. */
export interface Fan extends Sessions { key: string; start: number; own: number; usual: number; side: Side }

/** Một mức nằm ngang trong khung nhỏ: `own` là số của mã, `middle` là mức giữa. Không có `label` thì chỉ vẽ vạch. */
export interface PaneLevel extends Sessions { value: number; role: "own" | "middle"; side?: Side; label?: Measure }

/** Khung nhỏ dưới giá, chung trục ngày: mỗi phiên một số, vẽ thành đường hoặc cột. */
export interface Pane {
  key: string;
  /** Tên và đơn vị, ghi ở đầu khung. */
  name: string;
  kind: "line" | "columns";
  values: readonly (number | null)[];
  /** Cách viết số của phiên đang rê tới. */
  unit?: string;
  digits?: number;
  sign?: boolean;
  /** Đường: mức giữa, và phía nào của nó được cộng. */
  middle?: number;
  lowIsGood?: boolean;
  /** Trục chạy đều hai phía quanh 0: theo số đang xem, hay dừng ở đúng số này. */
  around?: number | "values";
  bands?: readonly (Sessions & { low: number; high: number; side: Side })[];
  levels: readonly PaneLevel[];
  /** Cột vẽ đậm, và cột đỏ. */
  dark?: Sessions;
  red?: ReadonlySet<number>;
}

/** Thước của chỉ báo không có chuỗi theo phiên, từ −1 (bị trừ hết) qua 0 (mức giữa) tới 1 (được cộng hết). `reading` trống là không có gì để đo. */
export interface Gauge { key: string; name: string; at: number; side: Side; reading: string; middle: string }

/** Thứ hạng của một mã trong nhóm cùng ngành, từ −1 (kém nhất) tới 1 (tốt nhất). */
export interface Peer { symbol: string; group: string; rank: number }

export type Mark = "own" | "middle" | "tick" | "sides" | "up" | "down" | "column" | "red" | "still" | "window" | "supertrend" | "fit" | "squeeze";
/** Một mục chú giải: mẫu nét và tên. Chỉ báo không có khung riêng thì kèm luôn số của mã và mức giữa. */
export interface LegendItem { mark?: Mark; name: string; value?: Measure; middle?: Measure; side?: Side }

export interface Lens {
  /** Khóa của nhóm. */
  key: string;
  /** Khung xem lúc mở nhóm. */
  sessions: number;
  layers: Layers;
  marks: readonly PriceMark[];
  zones: readonly PriceZone[];
  spans: readonly Span[];
  fans: readonly Fan[];
  panes: readonly Pane[];
  gauges: readonly Gauge[];
  ranks: readonly (Peer & { own: boolean })[];
  legend: readonly LegendItem[];
  /** Cách đọc hình. */
  hint: string;
}

export interface LensInput {
  view: FactorGroupView;
  row: BuyBreakdown;
  symbol: string;
  bars: readonly Candle[];
  /** Phiên của tín hiệu. */
  date: string;
  /** Định nghĩa từng chỉ báo mà pipeline gửi kèm dòng dữ liệu. */
  definitions: Readonly<Record<string, string>>;
  peers: readonly Peer[];
  /** ADX và Choppiness của từng phiên, theo `lib/chart-shapes.ts`. */
  series: { adx: readonly (number | null)[]; choppiness: readonly (number | null)[] };
}

/** Mức giữa ghi trong định nghĩa của pipeline: "…_zero_at_1_7_scale_0_6…" là 1,7. */
export function middleOf(definition: string | undefined): number | null {
  const found = /zero_at_(\d+)(?:_(\d+))?_(?:session|scale|plus)/.exec(definition ?? "");
  return found ? Number(`${found[1]}.${found[2] ?? 0}`) : null;
}

/**
 * Bậc điểm theo vị trí giá trong biên 52 tuần: từ mức nào thì được mấy phần điểm. Định nghĩa pipeline gửi không ghi các số
 * này, nên chỉ dùng khi dòng dữ liệu đúng là chấm theo định nghĩa dưới đây; test đối chiếu với `_position_52w` bên Python.
 */
export const POSITION_STEPS = {
  definition: "position_52w_steps_ends_good_middle_bad",
  steps: [[0.95, 1], [0.8, 0.5], [0.65, 0], [0.35, -0.5], [0.2, 0], [0, 0.5]],
} as const;

const NO_LAYERS: Layers = { range52: false, fit20: false, plan: false, entry: false, squeeze: false, stLine: false, pct: false };
const EMPTY: Omit<Lens, "key" | "hint"> = {
  sessions: 252, layers: NO_LAYERS, marks: [], zones: [], spans: [], fans: [], panes: [], gauges: [], ranks: [], legend: [],
};
const SIDES: LegendItem = { mark: "sides", name: "Được cộng, bị trừ" };
/** Chú giải của nhóm đo bằng thước. */
const GAUGE_KEY: LegendItem[] = [{ mark: "tick", name: "Mức giữa, 0 điểm" }, SIDES];
/** Mức của mã đang xem trong khung nhỏ. */
const OWN = "Mã này";

const num = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) ? value : null);
/** `count` phiên tính ngược từ phiên `to`. */
const back = (count: number, to: number): Sessions => ({ from: Math.max(0, to - count + 1), to });

/** Vị trí của phiên cuối cùng không sau `date`; −1 khi không có. */
function indexAt(bars: readonly Candle[], date: unknown): number {
  let at = typeof date === "string" ? bars.length - 1 : -1;
  while (at >= 0 && bars[at].date > (date as string)) at--;
  return at;
}

/** Dấu của điểm một chỉ báo, theo đúng con số màn hình hiện ra (làm tròn hai chữ số). */
function sideOf({ members }: FactorGroupView, key: string): Side {
  const points = Math.round((members.find((member) => member.key === key)?.score ?? 0) * 100);
  return points > 0 ? "up" : points < 0 ? "down" : "flat";
}

// ── Thước ──

/** Số có tên đứng trước: "Mua ròng 3,96 tỷ". */
const named = (measure: Measure) => `${measure.name} ${measureValue(measure)}`;
const EVEN = () => "mua bằng bán";
const zeroAt = (unit = "", digits = 2) => (zero: number | null) => (zero ? `${decimal(zero, digits)}${unit}` : "");

/** Tên ngắn và mức giữa trên từng thước. `read` viết số của mã khi thước cần nhiều hơn số đầu tiên của chỉ báo. */
const GAUGES: Record<string, { name: string; read?: (measures: readonly Measure[]) => string; middle: (zero: number | null, row: BuyBreakdown) => string }> = {
  s_earnings_yield: { name: "P/E", middle: (zero) => zeroAt("", 1)(zero && 1 / zero) },
  s_pb_value: { name: "P/B", middle: zeroAt("", 1) },
  s_order_size: { name: "Cỡ lệnh mua so với bán", middle: zeroAt(" lần") },
  s_buy_demand: { name: "Đặt mua so với khớp", middle: zeroAt(" lần") },
  s_prop_5d: { name: "Tự doanh", read: ([net]) => named(net).replace(" 5 phiên", ""), middle: EVEN },
  s_insider_net: { name: "Số lần mua và bán", read: ([buys, sells]) => `${named(buys)}, ${named(sells).toLowerCase()}`, middle: EVEN },
  s_foreign_session: { name: "Khối ngoại", read: ([net]) => named(net), middle: EVEN },
  s_active_buy: { name: "Mua chủ động", middle: (zero) => zeroAt("%", 0)(zero && zero * 100) },
  s_book_balance: { name: "Bid/Ask ba mức giá", middle: (_, row) => { const usual = num(row.book_bid_share_usual); return zeroAt("%", 1)(usual && usual * 100); } },
  // Hai số cùng đơn vị, đứng đúng thứ tự trong tên thước: "5,48 và 0,90 lần".
  s_wall_balance: { name: "Tường mua và bán", read: ([bid, ask]) => `${measureValue({ ...bid, unit: "" })} và ${measureValue(ask)}`, middle: EVEN },
};

function gaugesOf({ view, row, definitions }: LensInput): Gauge[] {
  return view.members.flatMap(({ key, score, span, measures = [] }) => {
    const gauge = GAUGES[key];
    if (!gauge || !span) return [];
    const { name, read = ([first]) => measureValue(first), middle } = gauge;
    return [{
      key, name, at: Math.max(-1, Math.min(1, score / span)), side: sideOf(view, key),
      reading: measures.length ? read(measures) : "", middle: middle(middleOf(definitions[key.slice(2)]), row),
    }];
  });
}

// ── Từng nhóm ──

type Build = (input: LensInput & { now: number }) => Partial<Lens> & Pick<Lens, "hint">;

const BUILD: Record<string, Build> = {
  risk({ view, row, bars, now, definitions }) {
    const changes = bars.map((bar, i) => (i ? (bar.close / bars[i - 1].close - 1) * 100 : null));
    // Biến động riêng chỉ tính các phiên đã xong trước phiên này; ba tỷ lệ còn lại tính cả phiên này.
    const window = back(60, now - 1), own = num(row.idio_vol_60), middle = middleOf(definitions.low_vol), side = sideOf(view, "s_low_vol");
    // Tỷ lệ đổi ra số phiên, để đếm được trên hình; mức giữa cũng vậy.
    const tally = (mark: Mark, name: string, signal: string, ratio: unknown, sessions: number, zero: number | null): LegendItem[] => {
      const share = num(ratio), count = (value: number): Measure => ({ name: "", value: Math.round(value), digits: 0 });
      return share == null ? [] : [{ mark, name, value: count(share * sessions), middle: zero == null ? undefined : count(zero), side: sideOf(view, signal) }];
    };
    const ofYear = (key: string) => { const zero = middleOf(definitions[key]); return zero && zero * 252; };
    // Pipeline chỉ cho biết có mấy phiên đóng cửa giá sàn trong 120 phiên: đó là các phiên giảm sâu nhất.
    const floors = Math.round((num(row.floor_hit_ratio_120) ?? 0) * 120);
    const deepest = changes.map((change, index) => ({ change: change ?? 0, index })).slice(back(120, now).from, now + 1)
      .sort((a, b) => a.change - b.change).slice(0, floors);
    return {
      panes: [{
        key: "change", name: "Giá đổi mỗi phiên, %", kind: "columns", values: changes, unit: "%", sign: true, around: "values",
        bands: own == null ? [] : [{ ...window, low: -own, high: own, side }],
        levels: [
          ...(own == null ? [] : [{ ...window, value: own, role: "own" as const, side, label: { name: OWN, value: own, unit: "%" } }]),
          ...(middle == null ? [] : [
            { ...window, value: middle, role: "middle" as const, label: { name: "Mức giữa", value: middle, digits: 1, unit: "%" } },
            { ...window, value: -middle, role: "middle" as const },
          ]),
        ],
        red: new Set(deepest.map(({ index }) => index)),
      }],
      legend: [
        ...tally("column", "Phiên tăng", "s_up_days", row.up_ratio_252, 252, ofYear("up_days")),
        ...tally("still", "Phiên đứng giá", "s_zero_return", row.zero_return_ratio_252, 252, ofYear("zero_return")),
        ...tally("red", "Phiên giá sàn", "s_floor_hits", row.floor_hit_ratio_120, 120, middleOf(definitions.floor_hits)),
      ],
      hint: "Dải tô là biến động riêng của mã trong 60 phiên, đã trừ phần chạy theo VN-Index. Dải nằm gọn trong hai vạch đứt là êm hơn mức giữa, được cộng.",
    };
  },

  value(input) {
    const { row, definitions } = input, price = num(row.price), marks: PriceMark[] = [];
    const add = (key: string, name: string, ratio: number | null, middle: number | null) => {
      if (price == null || ratio == null || ratio <= 0 || !middle) return;
      marks.push({ key, label: { name, value: middle, digits: 1 }, price: (price * middle) / ratio, line: true });
    };
    const zero = middleOf(definitions.earnings_yield);
    add("pe", "P/E", num(row.pe_ttm), zero && 1 / zero);
    add("pb", "P/B", num(row.pb), middleOf(definitions.pb_value));
    const levels = marks.map((mark) => mark.price), by = marks.length > 1 ? "cả P/E và P/B" : marks[0]?.label.name;
    return {
      marks, gauges: gaugesOf(input),
      zones: levels.length ? [{ low: null, high: Math.min(...levels), side: "up" }, { low: Math.max(...levels), high: null, side: "down" }] : [],
      legend: levels.length ? [{ mark: "middle", name: "Mức giữa, 0 điểm" }, { mark: "up", name: `Rẻ theo ${by}` }, { mark: "down", name: `Đắt theo ${by}` }] : GAUGE_KEY,
      hint: levels.length
        ? "Vạch đứt là giá mà tại đó P/E hay P/B vừa bằng mức giữa, tính theo lợi nhuận bốn quý và vốn chủ hiện tại. Nhãn có mũi tên là mức nằm ngoài khung giá đang xem."
        : "Công ty đang lỗ và vốn chủ âm nên không có mức giá nào để so.",
    };
  },

  trend({ view, row, definitions, series }) {
    const supertrend = num(row.supertrend), gap = num(row.supertrend_gap_pct), fit = num(row.linreg_r2_20), squeeze = num(row.squeeze_on), hurst = num(row.hurst_rs_126);
    const middle = (key: string): Measure | undefined => { const zero = middleOf(definitions[key]); return zero == null ? undefined : { name: "", value: zero }; };
    const pane = (key: string, name: string, signal: string, values: Pane["values"], now: number | null, zero: number | null, lowIsGood: boolean): Pane => ({
      key, name, kind: "line", values, digits: 1, middle: zero ?? undefined, lowIsGood,
      levels: [
        ...(now == null ? [] : [{ ...back(1, values.length - 1), value: now, role: "own" as const, side: sideOf(view, signal), label: { name: OWN, value: now, digits: 1 } }]),
        ...(zero == null ? [] : [{ from: 0, to: values.length - 1, value: zero, role: "middle" as const, label: { name: "Mức giữa", value: zero, digits: Number.isInteger(zero) ? 0 : 1 } }]),
      ],
    });
    return {
      sessions: 126,
      layers: { ...NO_LAYERS, stLine: true, fit20: true, squeeze: true },
      marks: supertrend == null ? [] : [{ key: "supertrend", label: { name: "Supertrend", value: "" }, price: supertrend }],
      panes: [
        pane("adx", "ADX", "s_adx_level", series.adx, num(row.adx), middleOf(definitions.adx_level), false),
        pane("choppiness", "Choppiness", "s_choppiness", series.choppiness, num(row.choppiness_14), middleOf(definitions.choppiness), true),
      ],
      legend: [
        ...(gap == null ? [] : [{ mark: "supertrend" as const, name: "Giá so với Supertrend", value: { name: "", value: gap, digits: 1, unit: "%", sign: true }, side: sideOf(view, "s_supertrend_side") }]),
        ...(fit == null ? [] : [{ mark: "fit" as const, name: "Đường thẳng 20 phiên, R²", value: { name: "", value: fit }, middle: middle("linreg_fit"), side: sideOf(view, "s_linreg_fit") }]),
        ...(squeeze == null ? [] : [{ mark: "squeeze" as const, name: "Vùng nén giá", value: { name: "", value: squeeze >= 0.5 ? "đang nén" : "không nén" }, side: sideOf(view, "s_squeeze") }]),
        ...(hurst == null ? [] : [{ name: "Hurst", value: { name: "", value: hurst }, middle: middle("hurst"), side: sideOf(view, "s_hurst") }]),
      ],
      hint: "Hai khung dưới tô xanh khi chỉ báo nằm ở phía được cộng, đỏ khi ở phía bị trừ: ADX càng cao càng tốt, Choppiness càng thấp càng tốt.",
    };
  },

  earnings({ view, row, bars, now }) {
    const growth = num(row.growth_profit_yoy), [, year, quarter] = /^(\d{4})-Q([1-4])$/.exec(String(row.growth_period)) ?? [];
    const sessions = (from: number): Sessions | null => {
      const month = Number(quarter) * 3, first = bars.findIndex((bar) => bar.date >= `${from}-${String(month - 2).padStart(2, "0")}-01`);
      const last = indexAt(bars, `${from}-${String(month).padStart(2, "0")}-31`);
      return first < 0 || last < first ? null : { from: first, to: last };
    };
    const before = year ? sessions(Number(year) - 1) : null, latest = year ? sessions(Number(year)) : null;
    const spans = [before, latest].flatMap((span, index) => (span ? [{ ...span, key: `q${index}`, name: `Quý ${quarter}/${Number(year) - 1 + index}` }] : []));
    const change = growth == null ? null : growth * 100, side = sideOf(view, "s_profit_growth");
    return {
      sessions: before ? now - before.from + 8 : 252, spans,
      panes: change == null || !latest ? [] : [{
        key: "profit", name: "Lợi nhuận so với cùng kỳ, %", kind: "columns", values: [], around: 100,
        bands: [{ ...latest, low: Math.min(0, change), high: Math.max(0, change), side }],
        levels: [
          { ...latest, value: change, role: "own", side, label: { name: "", value: change, digits: 1, unit: "%", sign: true } },
          { from: 0, to: bars.length - 1, value: 0, role: "middle", label: { name: "Cùng kỳ", value: "" } },
        ],
      }],
      legend: [{ mark: "window", name: "Hai quý được so" }, { mark: "middle", name: "Bằng cùng kỳ, 0 điểm" }, SIDES],
      hint: "Cột ở khung dưới là lợi nhuận quý gần nhất cao hay thấp hơn cùng kỳ bao nhiêu phần trăm. Trục dừng ở 100%.",
    };
  },

  quality({ view, symbol, peers }) {
    const own = peers.find((peer) => peer.symbol === symbol), side = sideOf(view, "s_quality_rank");
    if (!own) return { hint: "Lượt này chưa xếp hạng được mã này với các mã cùng ngành." };
    return {
      sessions: 120,
      ranks: peers.filter(({ group }) => group === own.group).map((peer) => ({ ...peer, own: peer === own }))
        .sort((a, b) => a.rank - b.rank || (a.symbol < b.symbol ? -1 : 1)),
      // Số cuối là thứ hạng, đã vẽ thành cột; các số trước là thứ được đem ra xếp hạng.
      legend: [...(view.members[0]?.measures ?? []).slice(0, -1).map((value) => ({ name: value.name, value, side })), { mark: "middle", name: "Mức giữa, 0 điểm" }, SIDES],
      hint: "Mỗi cột là một mã cùng ngành, kém nhất ở bên trái, tốt nhất ở bên phải. Cột đậm là mã đang xem.",
    };
  },

  position({ view, row, definitions }) {
    const high = num(row.high_52w), low = num(row.low_52w), at = num(row.position_52w), span = view.members[0]?.span ?? 0;
    const known = definitions.pos_52w === POSITION_STEPS.definition && high != null && low != null && high > low;
    const { steps } = POSITION_STEPS, now = at == null ? -1 : steps.findIndex(([from]) => at >= from);
    return {
      layers: { ...NO_LAYERS, range52: true },
      zones: known ? steps.map(([from, part], index) => ({
        low: low + from * (high - low), high: low + (index ? steps[index - 1][0] : 1) * (high - low), own: index === now,
        side: part > 0 ? "up" : part < 0 ? "down" : "flat", weight: Math.abs(part),
        label: { name: "", value: part * span, digits: Number.isInteger(part * span) ? 0 : 1, sign: true, unit: " điểm" },
      })) : [],
      legend: [SIDES],
      hint: "Khoảng từ đáy lên đỉnh 52 tuần chia thành sáu vùng, mỗi vùng được số điểm ghi bên phải. Số điểm tô nền là của vùng mà giá đang ở.",
    };
  },

  orders(input) {
    const to = indexAt(input.bars, input.row.placed_orders_as_of), gauges = gaugesOf(input);
    // SSI có hôm trả số lệnh đặt trễ, khi đó một chỉ báo không có số: không có thước thì cũng không tô các phiên của nó.
    const measured = [{ key: "s_order_size", count: 10, name: "10 phiên đo cỡ lệnh" }, { key: "s_buy_demand", count: 3, name: "3 phiên đo lượng đặt mua" }]
      .filter(({ key }) => gauges.some((gauge) => gauge.key === key));
    return {
      sessions: 40, gauges,
      spans: to < 0 ? [] : measured.map(({ key, count, name }, index) => ({ ...back(count, to), key, name, row: index ? 1 : undefined })),
      legend: [{ mark: "window", name: "Các phiên được đo" }, ...GAUGE_KEY],
      hint: "Thước tính trên các phiên tô xám. Thanh chạy sang phải thì được cộng, sang trái thì bị trừ.",
    };
  },

  liquidity({ view, row, bars, now, definitions }) {
    const recent = num(row.volume_20d_prior), long = num(row.volume_120d_prior), times = num(row.share_turnover_vs_median);
    const dry = middleOf(definitions.volume_dry), even = middleOf(definitions.share_turnover);
    // Chỉ tính các phiên trước: khối lượng của phiên đang chạy chưa đủ.
    const short = back(20, now - 1), [by, unit] = Math.max(recent ?? 0, long ?? 0) >= 1e6 ? [1e6, "triệu"] : [1e3, "nghìn"], side = sideOf(view, "s_volume_dry");
    const own = recent == null ? null : recent / by, usual = long == null || dry == null ? null : (long * dry) / by;
    const others = own == null || !times || even == null ? null : (own / times) * even;
    const level = (value: number | null, role: PaneLevel["role"], name: string, sessions: Sessions): PaneLevel[] =>
      (value == null ? [] : [{ ...sessions, value, role, side: role === "own" ? side : undefined, label: { name, value, digits: fewDigits(value) } }]);
    return {
      sessions: 126,
      panes: [{
        key: "volume", name: `Khối lượng, ${unit} cổ phiếu`, kind: "columns", digits: by === 1e6 ? 2 : 0, values: bars.map(({ volume }) => (volume == null ? null : volume / by)),
        dark: short,
        bands: own == null || usual == null ? [] : [{ ...short, low: Math.min(own, usual), high: Math.max(own, usual), side }],
        levels: [...level(own, "own", "20 phiên", short), ...level(usual, "middle", "120 phiên", back(120, now - 1)), ...level(others, "middle", "Mã khác", short)],
      }],
      legend: [{ mark: "own", name: "Bình quân 20 phiên trước" }, { mark: "middle", name: "Hai mức giữa, 0 điểm" }, SIDES],
      hint: `Bình quân 20 phiên nằm dưới vạch đứt là ít người giao dịch, được cộng. Vạch 120 phiên là ${dry == null ? "" : `${Math.round(dry * 100)}% `}mức bình quân 120 phiên của chính mã. Vạch Mã khác là khối lượng nếu mã này sang tay đều như mã đứng giữa của lượt.`,
    };
  },

  proprietary(input) {
    const to = indexAt(input.bars, input.row.proprietary_as_of);
    return {
      sessions: 40, gauges: gaugesOf(input),
      spans: to < 0 ? [] : [{ ...back(5, to), key: "five", name: "5 phiên được đo" }],
      legend: [{ mark: "window", name: "Các phiên được đo" }, ...GAUGE_KEY],
      hint: "Thước tính trên các phiên tô xám. Số của tự doanh thường về vào sáng hôm sau, nên khoảng này hay dừng ở phiên trước.",
    };
  },

  insider(input) {
    const { row, bars, date, now } = input, days = num(row.insider_window_days) ?? 90;
    const since = new Date(Date.parse(date) - days * 86_400_000).toISOString().slice(0, 10);
    const from = bars.findIndex((bar) => bar.date >= since);
    return {
      sessions: 90, gauges: gaugesOf(input),
      spans: from < 0 || from > now ? [] : [{ from, to: now, key: "days", name: `${days} ngày được đếm` }],
      legend: [{ mark: "window", name: "Khoảng được đếm" }, ...GAUGE_KEY],
      hint: "Mỗi giao dịch tính một lần, theo kết quả đã báo. Mua nhiều lần hơn bán thì được cộng.",
    };
  },

  session(input) {
    return {
      sessions: 20, gauges: gaugesOf(input),
      spans: [{ from: input.now, to: input.now, key: "now", name: "Phiên này" }],
      legend: [{ mark: "window", name: "Phiên được đo" }, ...GAUGE_KEY],
      hint: "Mỗi thước so bên mua với bên bán của riêng phiên này, tới giờ chụp số. Thanh chạy sang phải là bên mua mạnh hơn mức giữa.",
    };
  },

  rebound({ view, row, bars, now }) {
    const own = bars[now].close, fans: Fan[] = [];
    const add = (key: string, from: number, average: unknown, side: Side) => {
      const fall = num(average);
      if (fall != null && bars[from]) fans.push({ key, from, to: now, start: bars[from].close, own, usual: bars[from].close * (1 + fall / 100), side });
    };
    add("start", now - 60, row.average_return_60d, sideOf(view, "s_fall_60d"));
    const window = back(60, now), closes = bars.slice(window.from, now + 1).map(({ close }) => close);
    add("high", window.from + closes.indexOf(Math.max(...closes)), row.average_drawdown_60d_pct, sideOf(view, "s_below_high_60d"));
    const names: Record<string, { mark: string; anchor: string; row?: 1 }> = {
      start: { mark: "60 phiên", anchor: "60 phiên trước" }, high: { mark: "Từ đỉnh", anchor: "Đỉnh 60 phiên", row: 1 },
    };
    return {
      sessions: 80, fans,
      spans: fans.map(({ key, from }) => ({ key, from, to: from, name: names[key].anchor, row: names[key].row })),
      marks: fans.map(({ key, usual }) => ({ key, label: { name: names[key].mark, value: "" }, price: usual })),
      legend: [{ mark: "middle", name: "Nếu đi như trung bình các mã, 0 điểm" }, { mark: "up", name: "Giảm sâu hơn, được cộng" }, { mark: "down", name: "Giảm ít hơn, bị trừ" }],
      hint: "So từ hai mốc: giá 60 phiên trước, và giá đóng cửa cao nhất trong 60 phiên. Đường đứt là giá của mã này nếu từ mốc đó đi như trung bình các mã.",
    };
  },
};

/** Hình của một nhóm trên chart. Nhóm chưa có cách vẽ riêng, hay lượt này chưa có số nào, thì chỉ còn nến. */
export function lensOf(input: LensInput): Lens {
  const { key, desc, members } = input.view, now = indexAt(input.bars, input.date);
  if (!members.length) return { ...EMPTY, key, hint: "Lượt này nhóm chưa có số nào để vẽ." };
  return { ...EMPTY, key, hint: desc, ...(now < 0 ? {} : BUILD[key]?.({ ...input, now })) };
}
