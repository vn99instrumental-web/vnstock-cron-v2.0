import { cache } from "react";

import { isCommit, processWide } from "@/lib/data-source/branch-heads";
import { fetchPackedJson, latestRef } from "@/lib/data-source/github-serving";
import { createBundleLoader, type PublishedBundle } from "@/lib/ssi-bundle-loader";
import {
  parseSsiProfileSet,
  type SsiProfileSet,
  type SsiScoringVersion,
} from "@/lib/ssi-profiles";

export type { SsiScoringVersion } from "@/lib/ssi-profiles";

const SSI_ROOT = "output/serving/ssi/current";
const SSI_DASHBOARD_PATH = `${SSI_ROOT}/dashboard.json`;
const RETRY_AFTER_MS = 15_000;
// Mọi lượt xem chờ chung một lần tải, nên một kết nối treo phải có điểm dừng. Bình thường bundle (~1 MB khi nén)
// về trong 0,1–0,5 giây.
const DOWNLOAD_TIMEOUT_MS = 8_000;
// ADR-039: danh sách profile và bản chính đọc từ bundle pipeline (primary_version, scoring_versions),
// không ghi cứng ở đây.

const SSI_REQUIRED_INDICATOR_FIELDS = [
  "rsi_14", "atr_14", "atr_pct", "macd", "macd_signal", "macd_histogram",
  "willr_14", "stoch_k", "cmf", "bb_position", "vol_ma_ratio", "adtv_bil",
  "adtv_20d_bil", "obv", "ratio_roe", "ratio_roa", "ratio_gross_margin",
  "ratio_net_margin", "ratio_current", "ratio_debt_equity",
] as const;

export type SsiDecision = "STRONG BUY" | "BUY" | "NEUTRAL" | "SELL" | "STRONG SELL";
export type SsiLatestRow = {
  pred_id: string; symbol: string; signal_date: string; snap_time: string;
  scoring_version: SsiScoringVersion; reference_profile: string;
  price: number | null; previous_close: number | null;
  score_trade: number; score_hold: number; decision: SsiDecision;
  confidence: "HIGH" | "MEDIUM" | "LOW"; regime: string; signal_coverage: number;
  signal_count: number; missing_signals: string[]; available_weight: number;
  n_supergroups_aligned: number; calculation_engine: "ssi_independent_python";
  calculation_version: string; market_observed_at?: string | null; collected_at?: string | null;
  signals: Record<string, number | null>; factors: Record<string, number | null>;
  indicator_evidence: Record<string, unknown>;
  source_provenance: { market: "SSI"; fundamental: "FHSC"; feature_layer: string; gen6_scores_consumed: false; gen6_signals_consumed: false };
};

export type SsiHistoryRow = Pick<SsiLatestRow, "pred_id" | "symbol" | "signal_date" | "snap_time" | "price" | "score_trade" | "score_hold" | "decision" | "confidence" | "signal_coverage"> & { regime?: string | null; outcome_base_close?: number | null; ret_3d: number | null; ret_5d: number | null; ret_10d: number | null };
export type SsiSummary = {
  symbols: number; history_dates: number; history_rows: number; buy: number; sell: number;
  full_17_signal_rows: number; minimum_signal_coverage: number; scored_symbols: number;
};
export type SsiIcCohortRow = {
  dimension: string; cohort: string; factor: string; horizon: number;
  first_signal_date: string; last_signal_date: string; signal_dates: number;
  ic: number | null; days: number; n: number; status: "ok" | "insufficient_days";
};
export type SsiIcCohortReport = {
  method: string; min_days: number; min_symbols_per_day: number;
  dimensions: string[]; factors: string[]; horizons: number[]; rows: SsiIcCohortRow[];
};
export type SsiVersionPayload = {
  version: SsiScoringVersion; reference_profile: string; signal_date: string;
  summary: SsiSummary; latest: SsiLatestRow[]; history: SsiHistoryRow[];
  ic: Record<"ret_3d" | "ret_5d" | "ret_10d", { n: number; pearson: number | null }>;
  expectancy?: Array<Record<string, unknown>>;
  robustness?: Array<Record<string, unknown>>;
  industry_ic?: Record<string, { ic: number | null; n: number }>;
  ic_cohorts?: SsiIcCohortReport;
  ohlc_status?: { date: string | null; synced_at: string | null; source: "SSI"; raw_release_id: string };
};
export type SsiIndependentBundle = {
  schema_version: 2;
  version: SsiScoringVersion;
  primary_version: SsiScoringVersion;
  scoring_versions: SsiScoringVersion[];
  generated_at: string;
  signal_date: string;
  source_provenance: {
    market: "SSI"; fundamental: "FHSC"; input_layer: "ssi_independent_raw"; calculation: string;
    raw_release_id: string;
    bctc_engine: "ssi"; standalone: true; gen6_dependencies: [];
  };
  versions: Record<string, SsiVersionPayload | undefined>;
};
export type SsiIndependentDashboard = SsiVersionPayload & {
  schema_version: 2;
  generated_at: string;
  primary_version: SsiScoringVersion;
  scoring_versions: SsiScoringVersion[];
  source_provenance: SsiIndependentBundle["source_provenance"];
};

function validLatestRows(rows: unknown, version: SsiScoringVersion): rows is SsiLatestRow[] {
  if (!Array.isArray(rows) || rows.length < 80) return false;
  const symbols = new Set<string>();
  for (const candidate of rows) {
    if (!candidate || typeof candidate !== "object") return false;
    const row = candidate as Partial<SsiLatestRow>;
    if (!/^[A-Z0-9]{2,12}$/.test(row.symbol ?? "") || symbols.has(row.symbol ?? "")) return false;
    if (row.scoring_version !== version || !Number.isFinite(row.score_trade) || !Number.isFinite(row.score_hold)) return false;
    if ((row.signal_coverage ?? -1) < 0 || (row.signal_coverage ?? 18) > 17 || row.signal_count !== 17) return false;
    if (row.source_provenance?.gen6_scores_consumed !== false || row.source_provenance?.gen6_signals_consumed !== false) return false;
    if (!row.indicator_evidence || typeof row.indicator_evidence !== "object") return false;
    if (SSI_REQUIRED_INDICATOR_FIELDS.some((key) => !(key in row.indicator_evidence!))) return false;
    symbols.add(row.symbol!);
  }
  return true;
}

function validBundle(data: unknown): data is SsiIndependentBundle {
  if (!data || typeof data !== "object") return false;
  const value = data as Partial<SsiIndependentBundle>;
  if (value.schema_version !== 2) return false;
  // Pipeline khai báo profile; web chỉ kiểm hình dạng tên, không trùng, bản chính nằm trong danh sách.
  const profiles = parseSsiProfileSet(value.primary_version, value.scoring_versions);
  if (!profiles || value.version !== profiles.primary) return false;
  if (value.source_provenance?.market !== "SSI" || value.source_provenance?.fundamental !== "FHSC") return false;
  if (value.source_provenance?.bctc_engine !== "ssi" || value.source_provenance?.standalone !== true) return false;
  if (!value.versions || typeof value.versions !== "object") return false;
  return profiles.versions.every((version) => {
    const payload = value.versions?.[version];
    return payload?.version === version
      && /^\d{4}-\d{2}-\d{2}$/.test(payload.signal_date)
      && validLatestRows(payload.latest, version);
  });
}

/**
 * Bundle ở commit `ref`, kèm lịch sử từng bản chấm điểm lấy từ file riêng ở cùng commit. Lịch sử dài thêm mỗi
 * phiên; để chung thì bundle sẽ vượt cỡ mà cache của Next nhận.
 */
async function downloadBundle(ref: string): Promise<SsiIndependentBundle | null> {
  const bundle = await fetchPackedJson(SSI_DASHBOARD_PATH, ref, DOWNLOAD_TIMEOUT_MS);
  if (!validBundle(bundle)) return null;
  await Promise.all(bundle.scoring_versions.map(async (version) => {
    const file = await fetchPackedJson(`${SSI_ROOT}/history/${version}.json`, ref, DOWNLOAD_TIMEOUT_MS) as { version?: unknown; rows?: unknown } | null;
    if (file?.version !== version || !Array.isArray(file.rows)) throw new Error(`SSI history of ${version} is unreadable`);
    bundle.versions[version]!.history = file.rows;
  }));
  return bundle;
}

const loadSnapshot = () => processWide("ssi-bundle", () => createBundleLoader<SsiIndependentBundle>({
  latestRef: () => latestRef(SSI_DASHBOARD_PATH),
  isImmutable: isCommit,
  downloadAt: downloadBundle,
  onError: (error, ref) => console.warn(`[data] không lên được bundle SSI ở ${ref}, dùng tiếp bản đang có:`, String(error)),
  retryAfterMs: RETRY_AFTER_MS,
}))();

export type SsiSnapshot = PublishedBundle<SsiIndependentBundle>;

/**
 * Bundle SSI mới nhất kèm commit của nó, dùng chung giữa các lượt xem: chỉ đọc, không sửa tại chỗ.
 * `cache` giữ cả trang trên cùng một bản, kể cả khi pipeline vừa xuất bản lúc trang đang dựng.
 */
export const getSsiSnapshot = cache(loadSnapshot);

export async function getSsiIndependentBundle(): Promise<SsiIndependentBundle | null> {
  return (await getSsiSnapshot())?.bundle ?? null;
}

export interface SsiProfiles extends SsiProfileSet {
  /** Bản Gen 6 tương ứng của từng profile SSI, do pipeline ghi (`reference_profile`). */
  referenceProfiles: Record<string, string>;
}

/** Profile SSI hiện có, theo đúng thứ tự và bản chính pipeline khai báo. */
export async function getSsiProfiles(): Promise<SsiProfiles | null> {
  const bundle = await getSsiIndependentBundle();
  if (!bundle) return null;
  const profiles = parseSsiProfileSet(bundle.primary_version, bundle.scoring_versions);
  if (!profiles) return null;
  const referenceProfiles: Record<string, string> = {};
  for (const version of profiles.versions) {
    const reference = bundle.versions[version]?.reference_profile;
    if (typeof reference === "string") referenceProfiles[version] = reference;
  }
  return { ...profiles, referenceProfiles };
}

/** Không truyền version thì lấy bản chính pipeline khai báo. */
export async function getSsiIndependentDashboard(
  version?: string,
): Promise<SsiIndependentDashboard | null> {
  const bundle = await getSsiIndependentBundle();
  if (!bundle) return null;
  const selected = version ?? bundle.primary_version;
  if (!bundle.scoring_versions.includes(selected as SsiScoringVersion)) return null;
  const payload = bundle.versions[selected];
  if (!payload) return null;
  return {
    ...payload,
    schema_version: bundle.schema_version,
    generated_at: bundle.generated_at,
    primary_version: bundle.primary_version,
    scoring_versions: bundle.scoring_versions,
    source_provenance: bundle.source_provenance,
  };
}
