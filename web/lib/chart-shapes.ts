// Hình vẽ trên biểu đồ giá cho công thức v5 (ADR-058): đường thẳng 20 phiên và vùng giá bị nén.
// Chỉ để vẽ. Số vào điểm (`linreg_r2_20`, `squeeze_on`) luôn đọc từ pipeline Python; hai hàm này dùng cùng định nghĩa
// với scripts/ssi_quant để hình khớp với số. Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { Candle } from "@/lib/chart";

type Bar = Pick<Candle, "high" | "low" | "close">;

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
      const { high, low, close } = bars[i], previous = bars[i - 1].close;
      mean += close / period;
      range += Math.max(high - low, Math.abs(high - previous), Math.abs(low - previous)) / period;
    }
    let variance = 0;
    for (let i = end - period + 1; i <= end; i++) variance += (bars[i].close - mean) ** 2 / period;
    // Hai dải cùng tâm, nên nằm gọn bên trong nghĩa là hẹp hơn.
    return bandWidth * Math.sqrt(variance) < channelWidth * range;
  });
}
