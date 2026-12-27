// Đổi điểm thành độ dài và vị trí để vẽ trong giao diện "Bàn giao dịch" (ADR-067). Mọi con số lấy từ dòng dữ liệu của
// pipeline, ở đây không tính lại điểm. Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).

const round = (value: number) => Math.round(value * 100) / 100;

export interface Bar { left: number; width: number }

/** Thanh góp điểm của các nhóm trên cùng một thước: vị trí mốc 0, chỗ bắt đầu và độ dài, tính bằng % bề ngang. */
export function contributionBars(points: readonly (number | null)[]): { zero: number; bars: Bar[] } {
  // Chừa ít nhất 2 điểm mỗi bên để mốc 0 không dính vào mép.
  const taken = -Math.min(-2, ...points.map((value) => value ?? 0));
  const given = Math.max(2, ...points.map((value) => value ?? 0));
  const all = taken + given, zero = (taken / all) * 100;
  const bars = points.map((value) => {
    if (!value) return { left: round(zero), width: 0 };
    const width = Math.max(0.8, (Math.abs(value) / all) * 100);
    return { left: round(value > 0 ? zero : zero - width), width: round(width) };
  });
  return { zero: round(zero), bars };
}

/** Thanh hai phía, mốc 0 ở giữa, dài hết nửa của nó khi giá trị từ `full` trở lên; tính bằng % bề ngang. */
export function twoWayBar(value: number, full: number): Bar {
  const width = Math.min(50, (Math.abs(value) / full) * 50);
  return { left: round(value < 0 ? 50 - width : 50), width: round(width) };
}

/** Điểm này trở lên thì thanh điểm dài hết nửa của nó. */
const FULL_SCORE = 65;

export const scoreBar = (score: number | null): Bar | null => (score == null ? null : twoWayBar(score, FULL_SCORE));

/** Thước của các mức lời lỗ: mốc 0 luôn nằm trong thước, hai đầu chừa chỗ cho nhãn. */
export function reachScale(values: readonly number[]): (value: number) => number {
  const low = Math.min(0, ...values), high = Math.max(0, ...values);
  return (value) => round(4.75 + ((value - low) / (high - low || 1)) * 81.6);
}

export type Side = "buy" | "neutral" | "sell";
export interface ScoreMark { score: number; side: Side }

/** BUY, STRONG BUY → mua; SELL, STRONG SELL → bán. */
export function sideOf(decision: string | null | undefined): Side {
  return decision?.includes("BUY") ? "buy" : decision?.includes("SELL") ? "sell" : "neutral";
}

/** Vị trí (%) của mọi mã trên thước điểm của lượt này, và chỗ ghi số mã của từng phía. */
export function scoreStrip(marks: readonly ScoreMark[]): {
  at: (score: number) => number;
  sides: { side: Side; count: number; at: number }[];
} {
  if (!marks.length) return { at: () => 0, sides: [] };
  const scores = marks.map(({ score }) => score);
  const low = Math.min(...scores), high = Math.max(...scores), margin = (high - low) * 0.05 || 1;
  const at = (score: number) => round(((score - low + margin) / (high - low + 2 * margin)) * 100);
  const sides = (["sell", "neutral", "buy"] as const).flatMap((side) => {
    const own = marks.filter((mark) => mark.side === side).map(({ score }) => score);
    return own.length ? [{ side, count: own.length, at: at((Math.min(...own) + Math.max(...own)) / 2) }] : [];
  });
  return { at, sides: spread(sides, 22, 8, 92) };
}

/** Đẩy các nhãn ra cho cách nhau ít nhất `gap`, giữ thứ tự và nằm trong khoảng `low` tới `high`. */
function spread<Item extends { at: number }>(items: Item[], gap: number, low: number, high: number): Item[] {
  let edge = low - gap;
  const pushed = items.map((item) => ({ ...item, at: (edge = Math.max(item.at, edge + gap)) }));
  let limit = high + gap;
  for (const item of [...pushed].reverse()) item.at = limit = Math.min(item.at, limit - gap);
  return pushed;
}
