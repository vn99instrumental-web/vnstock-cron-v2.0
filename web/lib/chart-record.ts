// Số từng phiên, từng quý mà pipeline ghi cạnh nến trong file chart của SSI (ADR-078), để chart của v5.0 vẽ diễn biến phía
// sau một con số đã chấm. Chỉ để vẽ. Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).

/** Số của một phiên; số nào nguồn chưa trả thì null. */
export interface SessionRecord {
  date: string;
  /** Cỡ lệnh đặt mua so với đặt bán, và lượng đặt mua so với lượng khớp (lần). */
  orderSize: number | null;
  buyDemand: number | null;
  /** Phần của 1: khối ngoại mua ròng trên giá trị khớp, và mua chủ động trên khối lượng khớp. */
  foreignShare: number | null;
  activeBuy: number | null;
  /** Tự doanh mua ròng, tỷ đồng. */
  proprietary: number | null;
}

/** Mọi danh sách xếp từ cũ tới mới. */
export interface ChartRecord {
  /** Mọi phiên của thị trường từ phiên đầu tiên có số, nên "10 phiên trước" ở đây đúng là 10 phiên mà điểm đã tính. */
  sessions: SessionRecord[];
  /** Số giao dịch nội bộ mua và bán của từng ngày trong khoảng được đếm. */
  deals: { date: string; buy: number; sell: number }[];
  /** Lợi nhuận sau thuế của từng quý ("2026-Q3"), tỷ đồng. */
  quarters: { quarter: string; profit: number }[];
}

type Row = Readonly<Record<string, unknown>>;

const isRow = (value: unknown): value is Row => typeof value === "object" && value !== null;
const num = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) ? value : null);

/** Đọc khóa `series` của file chart; file của lượt cũ hay của Gen 6 chưa có thì null. Dòng thiếu ngày hay hỏng số thì bỏ. */
export function chartRecord(series: unknown): ChartRecord | null {
  if (!isRow(series)) return null;
  const rows = (name: string, key: string) => {
    const list = series[name];
    return Array.isArray(list) ? list.flatMap((row) => (isRow(row) && typeof row[key] === "string" ? [{ at: row[key], row }] : [])) : [];
  };
  return {
    sessions: rows("sessions", "date").map(({ at, row }) => ({
      date: at, orderSize: num(row.order_size_ratio), buyDemand: num(row.buy_demand_ratio),
      foreignShare: num(row.foreign_net_share), activeBuy: num(row.active_buy_share), proprietary: num(row.proprietary_net_bil),
    })),
    deals: rows("insider_deals", "date").map(({ at, row }) => ({ date: at, buy: num(row.buy) ?? 0, sell: num(row.sell) ?? 0 })),
    quarters: rows("profit_quarters", "quarter").flatMap(({ at, row }) => {
      const profit = num(row.net_profit_bil);
      return profit == null ? [] : [{ quarter: at, profit }];
    }),
  };
}
