// Hình vẽ trên biểu đồ giá cho công thức v5: đường thẳng 20 phiên và vùng giá bị nén (ADR-058), đường ADX và Choppiness
// của từng phiên (ADR-077). Chỉ để vẽ. Số vào điểm (`linreg_r2_20`, `squeeze_on`, `adx`, `choppiness_14`) luôn đọc từ
// pipeline Python; các hàm này dùng cùng định nghĩa với scripts/ssi_quant để hình khớp với số. Không import lúc chạy để
// test chạy thẳng bằng Node (`npm test`).
import type { Candle } from "@/lib/chart";

type Bar = Pick<Candle, "high" | "low" | "close">;

/** Biên độ thật của một phiên, tính cả khoảng nhảy giá so với giá đóng cửa hôm trước. */
function trueRange({ high, low }: Bar, previous: number): number {
  return Math.max(high - low, Math.abs(high - previous), Math.abs(low - previous));
}

/** Đường thẳng khớp nhất với `period` giá đóng cửa cuối; trả vị trí nến đầu và giá trị ở hai đầu đường. */
export function fitLine(bars: readonly Bar[], period = 20): { from: number; first: number; last: number } | null {
  const from = bars.length - period;
  if (period < 2 || from < 0) return null;
  const midX = (period - 1) / 2;
  let midY = 0;
  for (let i = from; i < bars.length; i++) midY += bars[i].close / period;
  let cross = 0, spread = 0;
  for (let i = 0; i < period; i++) {
    cross += (i - midX) * (bars[from + i].close - midY);
    spread += (i - midX) ** 2;
  }
  const slope = cross / spread;
  return { from, first: midY - slope * midX, last: midY + slope * midX };
}

/**
 * Phiên nào giá bị nén: dải Bollinger (20 phiên, 2 độ lệch chuẩn) nằm gọn trong kênh Keltner (trung bình 20 phiên,
 * 1,5 lần biên độ thật trung bình).
 */
export function squeezeSessions(bars: readonly Bar[], period = 20, bandWidth = 2, channelWidth = 1.5): boolean[] {
  return bars.map((_, end) => {
    if (end < period) return false; // biên độ thật của phiên đầu cần giá đóng cửa hôm trước
    let mean = 0, range = 0;
    for (let i = end - period + 1; i <= end; i++) {
      mean += bars[i].close / period;
      range += trueRange(bars[i], bars[i - 1].close) / period;
    }
    let variance = 0;
    for (let i = end - period + 1; i <= end; i++) variance += (bars[i].close - mean) ** 2 / period;
    // Hai dải cùng tâm, nên nằm gọn bên trong nghĩa là hẹp hơn.
    return bandWidth * Math.sqrt(variance) < channelWidth * range;
  });
}

/** Trung bình Wilder kể từ vị trí `from`, khởi đầu bằng trung bình cộng của `period` số đầu; null khi chưa đủ. */
function wilder(values: readonly number[], period: number, from = 0): (number | null)[] {
  let mean = 0;
  return values.map((value, index) => {
    const seen = index - from;
    if (seen < 0) return null;
    mean += seen < period ? value / period : (value - mean) / period;
    return seen < period - 1 ? null : mean;
  });
}

/** ADX của từng phiên: phần chênh giữa sức tăng và sức giảm, làm mượt hai lần. Biên độ giá triệt tiêu trong tỷ lệ nên không cần tính. */
export function adxSeries(bars: readonly Bar[], period = 14): (number | null)[] {
  const moves = bars.map((bar, i) => (i ? { up: bar.high - bars[i - 1].high, down: bars[i - 1].low - bar.low } : { up: 0, down: 0 }));
  const rise = wilder(moves.map(({ up, down }) => (up > down && up > 0 ? up : 0)), period);
  const fall = wilder(moves.map(({ up, down }) => (down > up && down > 0 ? down : 0)), period);
  const gap = rise.map((up, i) => {
    const down = fall[i] ?? 0, all = (up ?? 0) + down;
    return all ? (100 * Math.abs((up ?? 0) - down)) / all : 0;
  });
  return wilder(gap, period, period - 1);
}

/** Choppiness của từng phiên: tổng quãng đường giá đi trong `period` phiên so với biên của cả quãng đó. */
export function choppinessSeries(bars: readonly Bar[], period = 14): (number | null)[] {
  const ranges = bars.map((bar, i) => trueRange(bar, i ? bars[i - 1].close : bar.close));
  return bars.map((_, end) => {
    if (end < period - 1) return null;
    const window = bars.slice(end - period + 1, end + 1);
    const span = Math.max(...window.map(({ high }) => high)) - Math.min(...window.map(({ low }) => low));
    const travelled = ranges.slice(end - period + 1, end + 1).reduce((sum, range) => sum + range, 0);
    return span > 0 && travelled > 0 ? (100 * Math.log10(travelled / span)) / Math.log10(period) : null;
  });
}
