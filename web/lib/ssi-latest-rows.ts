// Cổng kiểm dòng điểm mới nhất của một bản SSI trước khi web nhận bundle. Sai ở bất kỳ dòng nào thì web giữ
// bundle đang có. Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { SsiLatestRow, SsiScoringVersion } from "@/lib/ssi-independent";

const REQUIRED_INDICATOR_FIELDS = [
  "rsi_14", "atr_14", "atr_pct", "macd", "macd_signal", "macd_histogram",
  "willr_14", "stoch_k", "cmf", "bb_position", "vol_ma_ratio", "adtv_bil",
  "adtv_20d_bil", "obv", "ratio_roe", "ratio_roa", "ratio_gross_margin",
  "ratio_net_margin", "ratio_current", "ratio_debt_equity",
] as const;

/**
 * Số chỉ báo của mỗi bản do pipeline khai báo ở từng dòng (`signal_count`: 17 với công thức v4, 15 với v5).
 * Web không ghi cứng con số đó, chỉ đòi mọi dòng của một bản khai cùng một số và độ phủ không vượt quá nó.
 */
function validSignalCounts(row: Partial<SsiLatestRow>, count: number | undefined): boolean {
  const { signal_count: declared, signal_coverage: coverage } = row;
  return Number.isInteger(declared) && declared! > 0 && declared === count
    && Number.isInteger(coverage) && coverage! >= 0 && coverage! <= declared!;
}

export function validLatestRows(rows: unknown, version: SsiScoringVersion): rows is SsiLatestRow[] {
  if (!Array.isArray(rows) || rows.length < 80) return false;
  const symbols = new Set<string>();
  const signalCount = (rows[0] as Partial<SsiLatestRow> | null)?.signal_count;
  for (const candidate of rows) {
    if (!candidate || typeof candidate !== "object") return false;
    const row = candidate as Partial<SsiLatestRow>;
    if (!/^[A-Z0-9]{2,12}$/.test(row.symbol ?? "") || symbols.has(row.symbol ?? "")) return false;
    if (row.scoring_version !== version || !Number.isFinite(row.score_trade) || !Number.isFinite(row.score_hold)) return false;
    if (!validSignalCounts(row, signalCount)) return false;
    if (row.source_provenance?.gen6_scores_consumed !== false || row.source_provenance?.gen6_signals_consumed !== false) return false;
    if (!row.indicator_evidence || typeof row.indicator_evidence !== "object") return false;
    if (REQUIRED_INDICATOR_FIELDS.some((key) => !(key in row.indicator_evidence!))) return false;
    symbols.add(row.symbol!);
  }
  return true;
}
