// Gộp các dòng kết quả pipeline đã tính (ADR-033) cho tab Phân tích: đếm, lấy trung bình, chia nhóm, xếp thứ tự.
// Bảng của v4, Gen 6 (`components/analysis-board.tsx`) và giao diện của công thức v5 (`components/desk/analysis-desk.tsx`)
// dùng chung file này, nên cùng một số liệu thì hai nơi ra cùng con số.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { FactorCorr, FactorCorrSplit, SignalResult } from "@/components/analysis-board";
import type { FactorPair } from "@/components/corr-heatmap";

/** Mốc chốt lời và cắt lỗ chuẩn: +3% / −3% hoặc +6% / −4%. */
export type OutcomeTarget = "std3_outcome" | "std_outcome";
/** Chỉ báo được so với việc chạm TP, hay với lời sau 5 phiên. */
export type CorrMetric = "corr_win" | "corr_ret5";
export type SplitDimension = "confidence" | "regime";

function num(value: unknown): number | null {
  if (value == null || value === "") return null;
  const parsed = typeof value === "number" ? value : parseFloat(String(value));
  return Number.isFinite(parsed) ? parsed : null;
}

const average = (values: readonly number[]) => (values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null);
const winShare = (values: readonly number[]) => (values.length ? (values.filter((value) => value > 0).length / values.length) * 100 : null);
const numbers = (values: readonly unknown[]) => values.map(num).filter((value): value is number => value != null);

/** Một dòng cho mỗi mã mỗi phiên. Các lượt chụp trong cùng phiên có chung kết quả, nên giữ lượt muộn nhất. */
export function dailySignals<Row extends Pick<SignalResult, "symbol" | "signal_date" | "snap_time">>(results: readonly Row[]): Row[] {
  const latest = new Map<string, Row>();
  for (const row of results) {
    const key = `${row.symbol}|${row.signal_date}`, kept = latest.get(key);
    if (!kept || String(row.snap_time) > String(kept.snap_time)) latest.set(key, row);
  }
  return [...latest.values()];
}

/** Có bao nhiêu tín hiệu, trên bao nhiêu mã, bao nhiêu đã đủ phiên để biết chạm TP hay SL. */
export function signalCoverage(rows: readonly SignalResult[]) {
  const dates = rows.map((row) => row.signal_date).sort();
  const mature = rows.filter((row) => row.std_outcome != null).length;
  return {
    n: rows.length, mature, pending: rows.length - mature, symbols: new Set(rows.map((row) => row.symbol)).size,
    from: dates[0] as string | undefined, to: dates[dates.length - 1] as string | undefined,
  };
}

/** Lời lỗ sau 5 phiên của mọi tín hiệu đã đủ 5 phiên, và mức lời cao nhất (MFE), lỗ sâu nhất (MAE) trung bình. */
export function fiveDayReturns(rows: readonly SignalResult[]) {
  const values = numbers(rows.map((row) => row.ret_5d)).sort((a, b) => a - b);
  const last = values.length - 1;
  return {
    n: values.length,
    mean: average(values),
    median: values.length ? (values[Math.floor(last / 2)] + values[Math.ceil(last / 2)]) / 2 : null,
    winRate: winShare(values),
    mfe: average(numbers(rows.map((row) => row.mfe_pct))),
    mae: average(numbers(rows.map((row) => row.mae_pct))),
  };
}

/** Chia tín hiệu thành 5 nhóm bằng nhau theo điểm, từ thấp (1) tới cao (5), rồi xem mỗi nhóm lời bao nhiêu sau 5 phiên. */
export function scoreBuckets(rows: readonly SignalResult[]) {
  const source = rows
    .map((row) => ({ score: num(row.score_trade), ret: num(row.ret_5d) }))
    .filter((row): row is { score: number; ret: number } => row.score != null && row.ret != null)
    .sort((a, b) => a.score - b.score);
  return [1, 2, 3, 4, 5].map((rank) => {
    const values = source.slice(Math.floor(((rank - 1) * source.length) / 5), Math.floor((rank * source.length) / 5)).map((row) => row.ret);
    return { rank, n: values.length, avgRet: average(values), winRate: winShare(values) };
  }).filter((bucket) => bucket.n);
}

/** Đếm kết quả theo một mốc: chạm TP trước, chạm SL trước, chưa chạm mức nào, chưa đủ phiên. */
export function tallyOutcomes(rows: readonly SignalResult[], target: OutcomeTarget) {
  let tp = 0, sl = 0, open = 0, pending = 0;
  for (const row of rows) {
    const outcome = row[target];
    if (outcome == null) pending++;
    else if (outcome === "tp") tp++;
    else if (outcome === "sl") sl++;
    else open++;
  }
  return { tp, sl, open, pending, n: tp + sl + open };
}

/** Các nhóm của một cách tách, kèm cỡ mẫu: chất lượng đi từ cao xuống thấp, trạng thái thị trường đi từ nhiều tới ít. */
export function splitBuckets(split: readonly FactorCorrSplit[], dimension: SplitDimension): { bucket: string; n: number }[] {
  const sizes = new Map<string, number>();
  for (const row of split) if (row.dim === dimension) sizes.set(row.bucket, Math.max(sizes.get(row.bucket) ?? 0, row.n));
  const order = ["HIGH", "MEDIUM", "LOW"];
  return [...sizes].map(([bucket, n]) => ({ bucket, n }))
    .sort((a, b) => (dimension === "confidence" ? order.indexOf(a.bucket) - order.indexOf(b.bucket) : b.n - a.n));
}

/** Chỉ báo xếp theo độ mạnh của hệ số, không kể dấu; `group` là "all" hoặc một nhóm biến. */
export function rankedFactors(source: readonly (FactorCorr | FactorCorrSplit)[], metric: CorrMetric, group: string) {
  return source
    .map((row) => ({ factor: row.factor, grp: row.grp, n: row.n, value: num(row[metric]) }))
    .filter((row): row is typeof row & { value: number } => row.value != null && (group === "all" || row.grp === group))
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
}

/** Hệ số mạnh nhất của cả danh sách, làm mốc cho thanh dài nhất; ít nhất 0,2 để hệ số yếu không bị phóng to. */
export function strongestLink(source: readonly (FactorCorr | FactorCorrSplit)[], metric: CorrMetric): number {
  return Math.max(0.2, ...source.map((row) => Math.abs(num(row[metric]) ?? 0)));
}

/** Biến đưa vào ma trận: 10 biến đi kèm lời 5 phiên mạnh nhất, hoặc tối đa 12 biến của nhóm đang chọn. */
export function matrixFactors(corr: readonly FactorCorr[], group: string): string[] {
  if (group !== "all") return corr.filter((row) => row.grp === group).map((row) => row.factor).slice(0, 12);
  return corr
    .map((row) => ({ factor: row.factor, strength: Math.abs(num(row.corr_ret5) ?? 0) }))
    .sort((a, b) => b.strength - a.strength)
    .slice(0, 10)
    .map((row) => row.factor);
}

/** Những cặp biến gần như trùng nhau (hệ số từ 0,9), mạnh nhất trước, tối đa 6 cặp. */
export function nearDuplicates(pairs: readonly FactorPair[]) {
  return pairs
    .map((pair) => ({ ...pair, value: num(pair.corr) }))
    .filter((pair): pair is typeof pair & { value: number } => pair.value != null && Math.abs(pair.value) >= 0.9)
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
    .slice(0, 6);
}
