// Trả lời của /api/chart → nến và các ngày báo BUY. Bảng Mua dùng chung (v4, Gen 6) và tab Mua của v5 cùng đọc qua đây
// nên hai nơi luôn vẽ cùng một chuỗi giá.
import type { BuyMarker } from "@/components/price-chart";
import { buySince } from "@/lib/buy-streak";
import { buildCandles, type Candle, type PricePoint } from "@/lib/chart";
import { chartRecord, type ChartRecord } from "@/lib/chart-record";

type Row = Record<string, unknown>;
interface Payload { signals?: Row[]; ohlc?: Row[]; series?: unknown }

export interface ChartData {
  candles: Candle[];
  markers: BuyMarker[];
  /** Phiên đầu của chuỗi BUY đang chạy; null khi phiên mới nhất không BUY. */
  since: string | null;
  /** Số từng phiên, từng quý để vẽ; null khi file chart chưa có. */
  record: ChartRecord | null;
}

function num(v: unknown): number | null {
  if (v == null || v === "") return null;
  const n = typeof v === "number" ? v : parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
}

function chartData(payload: Payload): ChartData {
  const signals = payload.signals ?? [], ohlc = payload.ohlc ?? [];
  const points: PricePoint[] = signals
    .map((r) => ({ signal_date: String(r.signal_date), snap_time: String(r.snap_time), price: num(r.price) ?? NaN }))
    .filter((p) => Number.isFinite(p.price));
  const snapCandles = buildCandles(points);
  const snapMap = new Map(snapCandles.map((c) => [c.date, c.snaps]));

  let candles = snapCandles; // không có OHLC: nến dựng từ giá snap
  if (ohlc.length) {
    // Nến thật từ OHLC, đính kèm snaps cùng ngày (cho strip intraday).
    candles = ohlc.flatMap((r) => {
      const open = num(r.open), high = num(r.high), low = num(r.low), close = num(r.close);
      if (open == null || high == null || low == null || close == null) return [];
      const date = String(r.date);
      return [{ date, open, high, low, close, volume: num(r.volume) ?? undefined, snaps: snapMap.get(date) ?? [] }];
    });
    // Ngày SAU nến OHLC mới nhất (hôm nay chưa đóng cửa / chưa sync) → thêm nến dựng từ giá intraday để vẫn thấy giá
    // hôm nay. Hôm sau OHLC thật sẽ thay.
    const newest = candles.at(-1)?.date ?? "";
    const extra = snapCandles.filter((c) => c.date > newest);
    if (extra.length) candles = [...candles, ...extra].sort((a, b) => a.date.localeCompare(b.date));
  }
  const markers = signals
    .filter((r) => r.decision === "BUY" || r.decision === "STRONG BUY")
    .map((r) => ({
      date: String(r.signal_date), price: num(r.price) ?? NaN, strong: r.decision === "STRONG BUY",
      adjusted: r.adjusted_to_ohlc === true, historical: r.display_source === "ssi_history_bootstrap",
    }))
    .filter((m) => Number.isFinite(m.price));
  return { candles, markers, since: buySince(signals), record: chartRecord(payload.series) };
}

/** Tải chart của một mã; lỗi mạng hay chưa có dữ liệu thì báo lỗi cho nơi gọi. */
export async function loadChart(symbol: string, version: string, source: "default" | "ssi"): Promise<ChartData> {
  const sourceParam = source === "ssi" ? "&source=ssi" : "";
  const response = await fetch(`/api/chart?version=${encodeURIComponent(version)}&symbol=${encodeURIComponent(symbol)}${sourceParam}`);
  if (!response.ok) throw new Error("Chart data unavailable");
  return chartData(await response.json() as Payload);
}
