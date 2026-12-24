// Bộ lọc dùng chung của hai tab Lịch sử (SSI và Gen 6): đọc từ URL, lọc và chia trang trên máy chủ.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).

export const HISTORY_PAGE_SIZE = 50;
export const HISTORY_DECISIONS = ["STRONG BUY", "BUY", "NEUTRAL", "SELL", "STRONG SELL"] as const;

type Param = string | string[] | undefined;
export type HistorySearchParams = { date?: Param; symbol?: Param; decision?: Param; page?: Param };

/** Chuỗi rỗng nghĩa là không lọc theo mục đó. */
export interface HistoryQuery {
  date: string;
  symbol: string;
  decision: string;
  page: number;
}

/** URL có thể lặp tham số (`?symbol=ACB&symbol=FPT`): lấy giá trị đầu. */
function single(value: Param): string {
  return ((Array.isArray(value) ? value[0] : value) ?? "").trim();
}

/** Ngày hoặc khuyến nghị sai dạng thì bỏ qua, để danh sách khớp với những gì form đang hiện. */
export function parseHistoryQuery(params: HistorySearchParams): HistoryQuery {
  const date = single(params.date);
  const decision = single(params.decision);
  const page = Number(single(params.page));
  return {
    date: /^\d{4}-\d{2}-\d{2}$/.test(date) ? date : "",
    symbol: single(params.symbol).toUpperCase(),
    decision: (HISTORY_DECISIONS as readonly string[]).includes(decision) ? decision : "",
    page: Number.isSafeInteger(page) && page > 0 ? page : 1,
  };
}

/** Lọc rồi cắt trang. Trang vượt quá số trang hiện có thì trả trang cuối. */
export function historyPage<Row extends { signal_date: string; symbol: string; decision: string | null }>(
  rows: readonly Row[],
  query: HistoryQuery,
): { rows: Row[]; total: number; page: number; totalPages: number } {
  const matched = rows.filter((row) =>
    (!query.date || row.signal_date === query.date)
    && (!query.symbol || row.symbol === query.symbol)
    && (!query.decision || row.decision === query.decision));
  const totalPages = Math.max(1, Math.ceil(matched.length / HISTORY_PAGE_SIZE));
  const page = Math.min(query.page, totalPages);
  const from = (page - 1) * HISTORY_PAGE_SIZE;
  return { rows: matched.slice(from, from + HISTORY_PAGE_SIZE), total: matched.length, page, totalPages };
}

/** Link sang trang khác, giữ nguyên bản chấm điểm và bộ lọc. */
export function historyHref(path: string, version: string, query: HistoryQuery, page: number): string {
  const params = new URLSearchParams({ version });
  if (query.date) params.set("date", query.date);
  if (query.symbol) params.set("symbol", query.symbol);
  if (query.decision) params.set("decision", query.decision);
  if (page > 1) params.set("page", String(page));
  return `${path}?${params.toString()}`;
}
