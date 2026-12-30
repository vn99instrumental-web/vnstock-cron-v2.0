/**
 * ADR-074 (E15.11): kết quả kế hoạch mua trên lượt BUY thật, do pipeline Python tính
 * (`scripts/trade_plan_outcomes.py`). Web chỉ đọc, lọc trường và đặt câu; không tự tính số nào.
 * Mức ATR, số phiên, phí đều đọc từ dữ liệu, không ghi cứng.
 */

export type PlanStatus = "pending" | "open" | "closed";
export type PlanExit = "sl" | "tp1_be" | "tp1_time" | "tp2" | "time";
export type PlanFill = "limit" | "close" | "market";

export interface PlanLevels { stop_atr: number; tp1_atr: number; tp2_atr: number }

export interface PlanSummary {
  signals: number;
  pending: number;
  open: number;
  closed: number;
  fills: Record<PlanFill, number>;
  closed_ret: number | null;
  closed_median: number | null;
  closed_win_pct: number | null;
  closed_excess: number | null;
  closed_days: number;
  closed_excess_t: number | null;
  closed_sessions: number | null;
  exits: Record<PlanExit, number>;
  closed_sl_pct: number | null;
  open_ret: number | null;
  open_excess: number | null;
  open_half_sold: number;
  all_ret: number | null;
  all_excess: number | null;
  all_days: number;
  all_excess_t: number | null;
  enough_closed: boolean;
}

export interface PlanPolicy {
  key: string;
  entry: "plan" | "now";
  levels: PlanLevels | null;
  levels_source: "trade_plan" | "v4" | null;
  levels_of: string | null;
  max_sessions: number;
  wait_atr: number | null;
  summary: PlanSummary;
}

export interface PlanOutcome {
  status: PlanStatus;
  fill: PlanFill | null;
  buy_date: string | null;
  buy: number | null;
  limit: number | null;
  stop: number | null;
  tp1: number | null;
  tp2: number | null;
  exit: PlanExit | null;
  exit_date: string | null;
  sessions: number | null;
  half_sold: boolean;
  ret: number | null;
  excess: number | null;
}

export interface PlanTrade {
  symbol: string;
  signal_date: string;
  decision: string | null;
  reason: string | null;
  close: number | null;
  outcomes: Record<string, PlanOutcome>;
}

export interface PlanOutcomes {
  version: string;
  definition: { cost_round_trip_pct: number | null; sell_from_session: number | null; min_closed: number | null; bars_to: string | null };
  counts: { signals: number; measured: number; waiting_close: number; no_atr: number; published: number };
  policies: PlanPolicy[];
  trades: PlanTrade[];
}

const EXITS: readonly PlanExit[] = ["sl", "tp1_be", "tp1_time", "tp2", "time"];
const FILLS: readonly PlanFill[] = ["limit", "close", "market"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function count(value: unknown): number {
  return num(value) ?? 0;
}

function text(value: unknown): string | null {
  return typeof value === "string" && value ? value : null;
}

function oneOf<T extends string>(value: unknown, allowed: readonly T[]): T | null {
  return typeof value === "string" && (allowed as readonly string[]).includes(value) ? (value as T) : null;
}

function tally<T extends string>(value: unknown, keys: readonly T[]): Record<T, number> {
  const source = isRecord(value) ? value : {};
  return Object.fromEntries(keys.map((key) => [key, count(source[key])])) as Record<T, number>;
}

function levels(value: unknown): PlanLevels | null {
  if (!isRecord(value)) return null;
  const stop = num(value.stop_atr), tp1 = num(value.tp1_atr), tp2 = num(value.tp2_atr);
  return stop != null && tp1 != null && tp2 != null ? { stop_atr: stop, tp1_atr: tp1, tp2_atr: tp2 } : null;
}

function summary(value: unknown): PlanSummary {
  const s = isRecord(value) ? value : {};
  return {
    signals: count(s.signals), pending: count(s.pending), open: count(s.open), closed: count(s.closed),
    fills: tally(s.fills, FILLS),
    closed_ret: num(s.closed_ret), closed_median: num(s.closed_median), closed_win_pct: num(s.closed_win_pct),
    closed_excess: num(s.closed_excess), closed_days: count(s.closed_days), closed_excess_t: num(s.closed_excess_t),
    closed_sessions: num(s.closed_sessions), exits: tally(s.exits, EXITS), closed_sl_pct: num(s.closed_sl_pct),
    open_ret: num(s.open_ret), open_excess: num(s.open_excess), open_half_sold: count(s.open_half_sold),
    all_ret: num(s.all_ret), all_excess: num(s.all_excess), all_days: count(s.all_days), all_excess_t: num(s.all_excess_t),
    enough_closed: s.enough_closed === true,
  };
}

function outcome(value: unknown): PlanOutcome | null {
  if (!isRecord(value)) return null;
  const status = oneOf(value.status, ["pending", "open", "closed"] as const);
  if (!status) return null;
  return {
    status, fill: oneOf(value.fill, FILLS), buy_date: text(value.buy_date), buy: num(value.buy), limit: num(value.limit),
    stop: num(value.stop), tp1: num(value.tp1), tp2: num(value.tp2), exit: oneOf(value.exit, EXITS),
    exit_date: text(value.exit_date), sessions: num(value.sessions), half_sold: value.half_sold === true,
    ret: num(value.ret), excess: num(value.excess),
  };
}

/** Khối `plan_outcomes` của file Phân tích, chỉ giữ trường màn hình đọc; null khi thiếu hoặc sai bản. */
export function parsePlanOutcomes(value: unknown, version: string): PlanOutcomes | null {
  if (!isRecord(value) || value.version !== version || !Array.isArray(value.policies) || !Array.isArray(value.trades)) return null;
  const policies: PlanPolicy[] = [];
  for (const item of value.policies) {
    if (!isRecord(item)) continue;
    const key = text(item.key), entry = oneOf(item.entry, ["plan", "now"] as const), sessions = num(item.max_sessions);
    if (!key || !entry || sessions == null) continue;
    policies.push({
      key, entry, levels: levels(item.levels), levels_source: oneOf(item.levels_source, ["trade_plan", "v4"] as const),
      levels_of: text(item.levels_of), max_sessions: sessions, wait_atr: num(item.wait_atr), summary: summary(item.summary),
    });
  }
  if (!policies.length) return null;
  const keys = new Set(policies.map((policy) => policy.key));
  const trades: PlanTrade[] = [];
  for (const item of value.trades) {
    if (!isRecord(item) || !isRecord(item.outcomes)) continue;
    const symbol = text(item.symbol), date = text(item.signal_date);
    if (!symbol || !date) continue;
    const outcomes: Record<string, PlanOutcome> = {};
    for (const [key, raw] of Object.entries(item.outcomes)) {
      const parsed = keys.has(key) ? outcome(raw) : null;
      if (parsed) outcomes[key] = parsed;
    }
    trades.push({ symbol, signal_date: date, decision: text(item.decision), reason: text(item.reason), close: num(item.close), outcomes });
  }
  const definition = isRecord(value.definition) ? value.definition : {};
  const counts = isRecord(value.counts) ? value.counts : {};
  return {
    version,
    definition: {
      cost_round_trip_pct: num(definition.cost_round_trip_pct), sell_from_session: num(definition.sell_from_session),
      min_closed: num(definition.min_closed), bars_to: text(definition.bars_to),
    },
    counts: {
      signals: count(counts.signals), measured: count(counts.measured), waiting_close: count(counts.waiting_close),
      no_atr: count(counts.no_atr), published: count(counts.published),
    },
    policies,
    trades,
  };
}

/** 1.5 → "1,5"; số nguyên giữ nguyên. */
export function viNumber(value: number): string {
  return value.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
}

/** `ssi-v5.0-shadow-independent` → `v5.0`. */
export function shortProfile(name: string | null): string | null {
  return name ? (/v\d+(?:\.\d+)*/.exec(name)?.[0] ?? name) : null;
}

/** Tên và mô tả của một cách mua/bán, ghép từ chính các con số của dữ liệu. */
export function policyLabel(policy: PlanPolicy): { title: string; detail: string } {
  const lv = policy.levels;
  const levelText = lv
    ? `cắt lỗ −${viNumber(lv.stop_atr)} ATR, bán nửa ở +${viNumber(lv.tp1_atr)} ATR, nửa còn lại ở +${viNumber(lv.tp2_atr)} ATR`
    : "không cắt lỗ, không chốt lời";
  const source = policy.levels_source === "v4" ? " (mức cũ của v4)"
    : policy.levels_of ? ` (mức của ${shortProfile(policy.levels_of)})` : "";
  if (policy.key === "plan") {
    const buy = policy.entry === "plan" && policy.wait_atr != null
      ? `Vừa lên BUY ở lượt chốt thì đặt chờ thấp hơn ${viNumber(policy.wait_atr)} ATR cho phiên sau, không khớp thì mua giá đóng cửa phiên đó; các trường hợp khác mua giá đóng cửa`
      : "Mua giá đóng cửa phiên tín hiệu";
    return { title: "Kế hoạch của bản này", detail: `${buy}; ${levelText}${source}.` };
  }
  if (!lv) return { title: `Mua ngay, giữ ${viNumber(policy.max_sessions)} phiên`, detail: `Mua giá đóng cửa phiên tín hiệu, ${levelText}.` };
  return {
    title: `Mua ngay, ${viNumber(lv.stop_atr)} / ${viNumber(lv.tp1_atr)} / ${viNumber(lv.tp2_atr)} ATR${source}`,
    detail: `Mua giá đóng cửa phiên tín hiệu; ${levelText}${source}.`,
  };
}

export const EXIT_LABEL: Record<PlanExit, string> = {
  sl: "Cắt lỗ",
  tp1_be: "Bán nửa ở TP1, nửa còn lại về giá mua",
  tp1_time: "Bán nửa ở TP1, nửa còn lại hết hạn",
  tp2: "Chốt đủ TP1 và TP2",
  time: "Hết số phiên giữ",
};

export const FILL_LABEL: Record<PlanFill, string> = {
  limit: "khớp lệnh chờ",
  close: "không khớp, mua giá đóng cửa",
  market: "mua giá đóng cửa",
};

/** Một câu ngắn cho trạng thái một lượt. */
export function outcomeText(item: PlanOutcome | undefined): string {
  if (!item) return "—";
  if (item.status === "pending") return "Lệnh chờ chưa tới phiên";
  if (item.status === "open") return item.half_sold ? "Đang giữ nửa" : "Đang giữ";
  return item.exit ? EXIT_LABEL[item.exit] : "Đã đóng";
}
