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
  size = HISTORY_PAGE_SIZE,
): { rows: Row[]; total: number; page: number; totalPages: number } {
  const matched = rows.filter((row) =>
    (!query.date || row.signal_date === query.date)
    && (!query.symbol || row.symbol === query.symbol)
    && (!query.decision || row.decision === query.decision));
  const totalPages = Math.max(1, Math.ceil(matched.length / size));
  const page = Math.min(query.page, totalPages);
  const from = (page - 1) * size;
  return { rows: matched.slice(from, from + size), total: matched.length, page, totalPages };
}

export interface HistorySession<Row> {
  date: string;
  /** Số dòng khớp bộ lọc của cả phiên, kể cả dòng nằm ở trang khác. */
  total: number;
  /** Các dòng của phiên nằm trong trang này. */
  rows: Row[];
}

/**
 * Lịch sử của giao diện "Bàn giao dịch" (ADR-067): gõ phần đầu của mã là ra, đếm sẵn cho từng khuyến nghị, và gom các
 * dòng của trang theo phiên. Dòng đưa vào đã xếp phiên mới trước.
 */
export function historySessions<Row extends { signal_date: string; symbol: string; decision: string | null }>(
  rows: readonly Row[],
  query: HistoryQuery,
  size: number,
): { counts: { decision: string; count: number }[]; sessions: HistorySession<Row>[]; total: number; page: number; totalPages: number } {
  const found = rows.filter((row) => (!query.date || row.signal_date === query.date) && row.symbol.startsWith(query.symbol));
  const having = (decision: string) => found.filter((row) => !decision || row.decision === decision);
  const matched = having(query.decision);
  const { rows: shown, ...pages } = historyPage(matched, { ...query, date: "", symbol: "", decision: "" }, size);
  const dates = [...new Set(shown.map((row) => row.signal_date))];
  return {
    counts: ["", ...HISTORY_DECISIONS].map((decision) => ({ decision, count: having(decision).length })),
    sessions: dates.map((date) => ({
      date,
      total: matched.filter((row) => row.signal_date === date).length,
      rows: shown.filter((row) => row.signal_date === date),
    })),
    ...pages,
  };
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
