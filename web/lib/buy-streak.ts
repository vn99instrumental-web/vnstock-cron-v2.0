// Ngày báo BUY của một mã và giá đã đi tới đâu từ đó: dòng "Từ ngày báo" dưới chart của tab Mua, chung cho hai giao diện.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { Candle } from "@/lib/chart";

/**
 * Ngày báo: phiên đầu của chuỗi BUY đang chạy, đếm lùi từ phiên mới nhất và dừng ở phiên không BUY. Phiên mới nhất không BUY
 * thì trả null. Không dùng `signal_date` của dòng ở tab Mua: mỗi lượt chấm lại mọi mã nên ngày đó luôn là phiên mới nhất.
 *
 * Nhãn của một phiên là nhãn ở lượt cuối. Gen 6 có phiên ghi nhiều lượt chốt cùng mang giờ 15:00; trong file chart, lượt mới
 * nhất đứng trước các lượt cùng giờ, nên cùng giờ thì giữ dòng gặp trước. SSI chỉ có một dòng mỗi phiên.
 */
export function buySince(signals: readonly { signal_date?: unknown; snap_time?: unknown; decision?: unknown }[]): string | null {
  const last = new Map<string, { time: string; buy: boolean }>();
  for (const { signal_date, snap_time, decision } of signals) {
    const session = String(signal_date), time = String(snap_time ?? ""), kept = last.get(session);
    if (!kept || time > kept.time) last.set(session, { time, buy: decision === "BUY" || decision === "STRONG BUY" });
  }
  const sessions = [...last].sort(([a], [b]) => b.localeCompare(a));
  const broken = sessions.findIndex(([, { buy }]) => !buy);
  return sessions[(broken < 0 ? sessions.length : broken) - 1]?.[0] ?? null;
}

const price = (value: number) => value.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export interface SinceFact { name: string; text: string; tone: "up" | "down"; hint: string }

/**
 * Mức 3% hay 6% giá đã chạm ở mỗi chiều, so với giá đóng cửa phiên báo (cùng mốc với kết quả ở tab Lịch sử). Chỉ tính từ
 * phiên kế tiếp: giá của chính phiên báo phần lớn có trước lúc báo. Mã vừa báo thì chưa có câu nào.
 */
export function sinceFacts(candles: readonly Pick<Candle, "date" | "high" | "low" | "close">[], since: string | null): SinceFact[] {
  const start = candles.findIndex(({ date }) => date === since), after = candles.slice(start + 1);
  if (since == null || start < 0 || !after.length) return [];
  const base = candles[start].close, high = Math.max(...after.map((bar) => bar.high)), low = Math.min(...after.map((bar) => bar.low));
  // Bù sai số của số thập phân, để giá chạm đúng mức cũng được tính.
  const level = (change: number) => [6, 3].find((step) => change * 100 >= step - 1e-9);
  const up = level(high / base - 1), down = level(1 - low / base);
  const name = `Từ ngày báo ${since.slice(8, 10)}/${since.slice(5, 7)}`;
  const hint = (side: string, value: number) =>
    `Giá ${side} nhất từ phiên kế tiếp là ${price(value)}, so với giá đóng cửa ${price(base)} của phiên báo. Mã giữ BUY từ phiên đó tới nay`;
  return [
    ...(up ? [{ name, text: `đã đạt +${up}%`, tone: "up" as const, hint: hint("cao", high) }] : []),
    ...(down ? [{ name, text: `đã thủng −${down}%`, tone: "down" as const, hint: hint("thấp", low) }] : []),
  ];
}
