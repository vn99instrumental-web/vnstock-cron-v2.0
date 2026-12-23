import stored from "@/data/ssi-independent-dashboard.json";

const SSI_DASHBOARD_PATH = "web/data/ssi-independent-dashboard.json";
const ACTIVE_TTL_SECONDS = 5 * 60;
export const SSI_SCORING_VERSIONS = [
  "ssi-v4.19-shadow-independent",
  "ssi-v4.18-independent",
  "ssi-v4.17-independent",
] as const;
export type SsiScoringVersion = (typeof SSI_SCORING_VERSIONS)[number];
export const SSI_PRIMARY_SCORING_VERSION: SsiScoringVersion = "ssi-v4.19-shadow-independent";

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
  versions: Record<SsiScoringVersion, SsiVersionPayload>;
};
export type SsiIndependentDashboard = SsiVersionPayload & {
  schema_version: 2;
  generated_at: string;
  primary_version: SsiScoringVersion;
  scoring_versions: SsiScoringVersion[];
  source_provenance: SsiIndependentBundle["source_provenance"];
};

function isSsiScoringVersion(value: unknown): value is SsiScoringVersion {
  return typeof value === "string" && SSI_SCORING_VERSIONS.includes(value as SsiScoringVersion);
}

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
  if (value.schema_version !== 2 || !isSsiScoringVersion(value.primary_version)) return false;
  if (value.version !== value.primary_version || !Array.isArray(value.scoring_versions)) return false;
  if (value.scoring_versions.length !== SSI_SCORING_VERSIONS.length) return false;
  if (value.scoring_versions.some((version) => !isSsiScoringVersion(version))) return false;
  if (new Set(value.scoring_versions).size !== SSI_SCORING_VERSIONS.length) return false;
  if (value.source_provenance?.market !== "SSI" || value.source_provenance?.fundamental !== "FHSC") return false;
  if (value.source_provenance?.bctc_engine !== "ssi" || value.source_provenance?.standalone !== true) return false;
  if (!value.versions || typeof value.versions !== "object") return false;
  return SSI_SCORING_VERSIONS.every((version) => {
    const payload = value.versions?.[version];
    return payload?.version === version
      && /^\d{4}-\d{2}-\d{2}$/.test(payload.signal_date)
      && Array.isArray(payload.history)
      && validLatestRows(payload.latest, version);
  });
}

function repositoryRawBaseUrl(): string {
  return (process.env.GITHUB_REPOSITORY_RAW_BASE_URL
    ?? "https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/main")
    .replace(/\/+$/, "");
}

export async function getSsiIndependentBundle(): Promise<SsiIndependentBundle | null> {
  try {
    const response = await fetch(repositoryRawBaseUrl() + "/" + SSI_DASHBOARD_PATH, {
      cache: "force-cache",
      next: {
        revalidate: ACTIVE_TTL_SECONDS,
        tags: ["dashboard-data", "github-serving", "github-serving-ssi"],
      },
    });
    if (response.ok) {
      const remote: unknown = await response.json();
      if (validBundle(remote)) return remote;
    }
  } catch {
    // The committed snapshot keeps the dashboard available during GitHub/raw outages.
  }
  return validBundle(stored as unknown) ? stored as unknown as SsiIndependentBundle : null;
}

export async function getSsiIndependentDashboard(
  version: string = SSI_PRIMARY_SCORING_VERSION,
): Promise<SsiIndependentDashboard | null> {
  const bundle = await getSsiIndependentBundle();
  if (!bundle || !isSsiScoringVersion(version)) return null;
  const payload = bundle.versions[version];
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
