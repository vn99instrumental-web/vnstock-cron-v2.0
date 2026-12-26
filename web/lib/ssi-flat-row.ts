// Dòng điểm SSI để điểm, nhóm, tỷ trọng và kế hoạch mua trong các khối lồng nhau, còn bảng và phần diễn giải đọc dòng
// phẳng. Lớp serving và trang chi tiết cùng làm phẳng bằng hàm này nên không thể lệch tên trường.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).

type Values = Readonly<Record<string, unknown>>;

export interface NestedSsiRow {
  signals?: Values | null;
  factors?: Values | null;
  /** ADR-060: phần của từng nhóm trong điểm lượt này. Nhóm không được tính thì không có mặt. */
  factor_shares?: Values | null;
  /** Số điểm mỗi nhóm góp vào điểm trade; cộng lại là điểm của dòng. */
  factor_contributions?: Values | null;
  /** ADR-060: cách mua của dòng BUY; null ở dòng không phải BUY. */
  trade_plan?: Values | null;
}

function renamed(values: Values | null | undefined, name: (key: string) => string): Record<string, unknown> {
  return Object.fromEntries(Object.entries(values ?? {}).map(([key, value]) => [name(key), value]));
}

/** `s_<chỉ báo>`, `trade_<nhóm>_norm`, `share_<nhóm>` (0 khi nhóm chưa được tính), `points_<nhóm>` và `plan_<mục>`. */
export function flatSsiFields(row: NestedSsiRow): Record<string, unknown> {
  const { factors, factor_shares: shares } = row;
  return {
    ...renamed(row.signals, (key) => `s_${key}`),
    ...renamed(factors, (key) => `trade_${key}_norm`),
    ...(shares ? Object.fromEntries(Object.keys(factors ?? {}).map((key) => [`share_${key}`, shares[key] ?? 0])) : {}),
    ...renamed(row.factor_contributions, (key) => `points_${key}`),
    ...renamed(row.trade_plan, (key) => `plan_${key}`),
  };
}
