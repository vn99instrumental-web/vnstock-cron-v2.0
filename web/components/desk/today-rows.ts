// Lọc và sắp bảng Hôm nay của giao diện "Bàn giao dịch" (ADR-067). Không import lúc chạy để test chạy thẳng bằng Node.
import type { DetailBreakdown } from "@/lib/display-fields";

export interface TodayCall { score: number | null; decision: string | null }

/** Một mã ở lượt mới nhất. */
export interface TodayRow {
  symbol: string;
  company: string | null;
  price: number | null;
  changePct: number | null;
  /** Giá trị giao dịch của phiên, tỷ đồng. */
  traded: number | null;
  /** Điểm và khuyến nghị của từng bản, bản đang xem đứng đầu; null: bản đó không chấm mã này. */
  calls: (TodayCall | null)[];
  /** Dòng của bản đang xem. */
  detail: DetailBreakdown | null;
}

const isBuy = (decision: string | null | undefined) => decision === "BUY" || decision === "STRONG BUY";

/** Lọc theo khuyến nghị của bản đang xem. */
export const CALL_FILTERS = [
  { key: "both", name: "BUY và STRONG BUY", match: isBuy },
  { key: "strong", name: "STRONG BUY", match: (decision: string | null | undefined) => decision === "STRONG BUY" },
  { key: "buy", name: "BUY", match: (decision: string | null | undefined) => decision === "BUY" },
  { key: "all", name: "Tất cả", match: () => true },
] as const;
export type CallFilter = (typeof CALL_FILTERS)[number]["key"];

export const buyVotes = (row: TodayRow) => row.calls.filter((call) => isBuy(call?.decision)).length;

/** Các cách sắp; bằng nhau thì theo điểm của bản đang xem, rồi theo tên mã. */
export const TODAY_SORTS = [
  { key: "score", name: "Score cao nhất", value: (row: TodayRow) => row.calls[0]?.score ?? null, rising: false },
  { key: "votes", name: "Nhiều bản báo mua nhất", value: buyVotes, rising: false },
  { key: "price-high", name: "Giá cổ phiếu cao nhất", value: (row: TodayRow) => row.price, rising: false },
  { key: "price-low", name: "Giá cổ phiếu thấp nhất", value: (row: TodayRow) => row.price, rising: true },
  { key: "fall", name: "Giá giảm nhiều nhất 1D", value: (row: TodayRow) => row.changePct, rising: true },
] as const;
export type TodaySort = (typeof TODAY_SORTS)[number]["key"];

/** Số nào thiếu thì xuống cuối. */
function compare(a: number | null, b: number | null, rising: boolean): number {
  if (a == null || b == null) return Number(a == null) - Number(b == null);
  return rising ? a - b : b - a;
}

export function sortToday(rows: readonly TodayRow[], key: TodaySort): TodayRow[] {
  const { value, rising } = TODAY_SORTS.find((sort) => sort.key === key) ?? TODAY_SORTS[0];
  return [...rows].sort((a, b) => compare(value(a), value(b), rising)
    || compare(a.calls[0]?.score ?? null, b.calls[0]?.score ?? null, false)
    || a.symbol.localeCompare(b.symbol));
}

/** Mã chưa có số thanh khoản thì không bị coi là mỏng. */
export const isThin = (row: TodayRow, least: number) => row.traded != null && row.traded < least;
