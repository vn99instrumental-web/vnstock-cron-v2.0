import { createCachedPublicClient } from "@/lib/supabase/cached-public";
import { DEFAULT_SCORING_VERSION, REVIEW_VERSIONS } from "@/lib/scoring-versions";
import type { DashboardDataSource } from "@/lib/data-source/source";
import { fetchGitHubLedgerText, fetchGitHubServing } from "@/lib/data-source/github-serving";
import { getVnstock6DashboardManifest } from "@/lib/data-source/vnstock6-serving";

export interface ICMetricRow {
  config_version: string;
  factor: string;
  horizon: number;
  ic: number | null;
  n: number | null;
  computed_at: string | null;
  /** Matured signal days behind the daily mean (ADR-028 snapshots). */
  days?: number;
}

export interface ICIndicatorRow {
  indicator: string;
  horizon: number;
  ic: number | null;
  n: number;
  version?: string;
  factor?: string;
  days?: number;
}

export interface ICFactorVersionRow {
  version: string;
  factor: string;
  horizon: number;
  ic: number | null;
  n: number;
}

export interface ICMarginalRow {
  version: string;
  indicator: string;
  factor: string | null;
  horizon: number;
  coef: number | null;
  tstat: number | null;
  univar_ic: number | null;
  n: number | null;
}

export interface ICIndustryRow {
  version: string;
  factor: string;
  industry: string;
  horizon: number;
  ic: number | null;
  n: number;
}

export interface ICDashboardSnapshot {
  schema_version: 1;
  release_id: string | null;
  generated_at: string | null;
  source: DashboardDataSource;
  metrics: ICMetricRow[];
  indicators: ICIndicatorRow[];
  factor_versions: ICFactorVersionRow[];
  marginal: ICMarginalRow[];
  industry: ICIndustryRow[];
  industry_errors: Record<string, string | null>;
  fallback_reason?: string;
  /** ADR-028: the engine's primary scoring version, read from pipeline output. */
  primary_version?: string;
  scoring_versions?: string[];
  coverage?: ICCoverageSummary[];
  method?: string;
  /** ADR-030: production score vs a shadow score on the same rows (SSI only). */
  shadow?: ICShadowReport;
  /** ADR-032: decision baskets vs the universe, net of cost (SSI only, from Python). */
  paper_portfolio?: ICPaperPortfolioReport;
  /** ADR-045: dated checkpoint for the default profile and the rank rule (SSI only, from Python). */
  version_review?: ICVersionReview;
}

export interface ICVersionReviewBasket {
  net_excess_pct: number | null;
  net_t_newey_west: number | null;
  hit_rate_net: number | null;
  avg_basket_size: number | null;
  days: number;
  independent_windows: number;
  remaining_windows: number;
  remaining_days: number;
  status: string;
}

export interface ICVersionReviewEntry {
  version: string;
  is_primary: boolean;
  ic: number | null;
  ic_days: number;
  remaining_ic_days: number;
  baskets: { buy: ICVersionReviewBasket; top_quintile: ICVersionReviewBasket };
  rank_minus_buy_net_excess_pct: number | null;
}

export interface ICVersionReview {
  schema_version: 1;
  adr: string;
  generated_at: string;
  as_of: string;
  horizon: number;
  factor: string;
  thresholds: { ic_days: number; independent_windows: number };
  stage: "waiting" | "ic_review_due" | "statistical_review_due";
  primary_version: string;
  estimated_dates: { ic_review: string; statistical_review: string; basis: string };
  standings: { highest_ic_version: string | null; rank_better_than_buy_versions: string[]; conclusive: boolean };
  versions: ICVersionReviewEntry[];
  /** ADR-058: bản chạy thử có mốc riêng, không nằm trong `versions` và không dời ngày rà soát của các bản kia. */
  trials?: Array<ICVersionReviewEntry & Pick<ICVersionReview, "stage" | "estimated_dates">>;
  production_effect: false;
}

export interface ICPaperPortfolioRow {
  version: string;
  basket: string;
  horizon: number;
  days: number;
  days_empty: number;
  cold_start_days: number;
  independent_windows: number;
  min_independent_windows: number;
  status: "ok" | "insufficient";
  first_signal_date: string | null;
  last_signal_date: string | null;
  avg_basket_size: number | null;
  avg_turnover: number | null;
  basket_return_pct: number | null;
  universe_return_pct: number | null;
  gross_excess_pct: number | null;
  cost_pct: number | null;
  net_excess_pct: number | null;
  net_t_newey_west: number | null;
  hit_rate_net: number | null;
}

export interface ICPaperPortfolioReport {
  schema_version: 1;
  method: string;
  generated_at: string;
  primary_version: string;
  benchmark: string;
  costs: {
    broker_fee_per_side_pct: number;
    sell_tax_pct: number;
    round_trip_pct: number;
    notes?: string;
    sources?: string[];
  };
  min_symbols_per_day: number;
  min_independent_windows: number;
  rows: ICPaperPortfolioRow[];
}

export interface ICShadowRow {
  version: string;
  horizon: number;
  baseline_ic: number | null;
  candidate_ic: number | null;
  delta: number | null;
  days: number;
  days_better: number;
  n: number;
  first_signal_date: string | null;
  inputs: Record<string, number | null>;
}

export interface ICShadowReport {
  adr: string;
  definition: string;
  baseline: string;
  candidate: string;
  low_max_pct: number;
  high_min_pct: number;
  points: number;
  min_days: number;
  promotion: {
    min_days: number;
    horizon: number;
    versions: string[];
    min_delta: number;
    min_days_better_share: number;
    input_ic_below: number;
  };
  rows: ICShadowRow[];
}

export interface ICCoverageSummary {
  scoring_version: string;
  signal_date_min: string | null;
  signal_date_max: string | null;
  signal_days: number;
  signal_rows: number;
  outcome_date_min: string | null;
  outcome_date_max: string | null;
  outcome_rows: number;
  latest_update: string | null;
}


async function loadSupabaseIC(): Promise<ICDashboardSnapshot> {
  const supabase = createCachedPublicClient("ic-metadata", DEFAULT_SCORING_VERSION);
  const { data } = await supabase
    .from("v4_ic_metrics")
    .select("config_version, factor, horizon, ic, n, computed_at")
    .order("config_version", { ascending: false })
    .order("factor", { ascending: true })
    .order("horizon", { ascending: true });

  const metrics = (data ?? []) as ICMetricRow[];
  const versions = REVIEW_VERSIONS.filter((version) =>
    metrics.some((row) => row.config_version === version),
  );
  const currentClient = createCachedPublicClient("ic", DEFAULT_SCORING_VERSION);
  const [indicatorResult, batchResult, perVersion] = await Promise.all([
    currentClient.from("v4_ic_by_indicator").select("indicator, horizon, ic, n"),
    currentClient
      .from("v4_ic_industry_batch")
      .select("batch_id, data_asof, computed_at")
      .eq("status", "ready")
      .order("computed_at", { ascending: false })
      .limit(1)
      .maybeSingle(),
    Promise.all(versions.map(async (version) => {
      const client = createCachedPublicClient("ic", version);
      const [factorResult, marginalResult] = await Promise.all([
        client
          .from("v4_ic_by_factor_ver")
          .select("version, factor, horizon, ic, n")
          .eq("version", version),
        client
          .from("v4_marginal_ic")
          .select("version, indicator, factor, horizon, coef, tstat, univar_ic, n")
          .eq("version", version),
      ]);
      return {
        factorVersions: (factorResult.data ?? []) as ICFactorVersionRow[],
        marginal: (marginalResult.data ?? []) as ICMarginalRow[],
      };
    })),
  ]);

  const industryErrors: Record<string, string | null> = {};
  const industryResults = batchResult.data
    ? await Promise.all(versions.map(async (version) => {
        const client = createCachedPublicClient("ic", version);
        const result = await client
          .from("v4_ic_industry_metrics")
          .select("version, factor, industry, horizon, ic, n")
          .eq("batch_id", batchResult.data!.batch_id)
          .eq("version", version)
          .order("factor", { ascending: true })
          .order("industry", { ascending: true })
          .order("horizon", { ascending: true });
        industryErrors[version] = result.error?.message ?? null;
        return (result.data ?? []) as ICIndustryRow[];
      }))
    : versions.map((version) => {
        industryErrors[version] = batchResult.error?.message ?? null;
        return [] as ICIndustryRow[];
      });

  return {
    schema_version: 1,
    release_id: null,
    generated_at: null,
    source: "supabase",
    metrics,
    indicators: (indicatorResult.data ?? []) as ICIndicatorRow[],
    factor_versions: perVersion.flatMap((result) => result.factorVersions),
    marginal: perVersion.flatMap((result) => result.marginal),
    industry: industryResults.flat(),
    industry_errors: industryErrors,
  };
}

function isGitHubSnapshot(value: unknown): value is ICDashboardSnapshot {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<ICDashboardSnapshot>;
  return candidate.schema_version === 1
    && Array.isArray(candidate.metrics)
    && Array.isArray(candidate.indicators)
    && Array.isArray(candidate.factor_versions)
    && Array.isArray(candidate.marginal)
    && Array.isArray(candidate.industry)
    && !!candidate.industry_errors
    && typeof candidate.industry_errors === "object";
}

async function loadServingIC(source: Exclude<DashboardDataSource, "supabase">): Promise<ICDashboardSnapshot> {
  if (source === "vnstock6") {
    const manifest = await getVnstock6DashboardManifest();
    if (manifest.mode === "native" && manifest.capabilities.ic === "native") {
      const text = await fetchGitHubLedgerText("output/serving/vnstock6/current/ic.json");
      const nativeSnapshot: unknown = JSON.parse(text);
      if (!isGitHubSnapshot(nativeSnapshot)) throw new Error("VNStock 6 IC snapshot has an unsupported schema");
      return { ...nativeSnapshot, source };
    }
    if (manifest.mode !== "bridge" || manifest.capabilities.ic !== "bridge") throw new Error("VNStock 6 IC serving is not available");
  }
  const snapshot: unknown = await fetchGitHubServing("ic.json");
  if (!isGitHubSnapshot(snapshot)) throw new Error("GitHub IC snapshot has an unsupported schema");
  return { ...snapshot, source };
}/** Load exactly the selected source so GitHub and Supabase remain comparable. */
export async function getICDashboardSnapshot(
  source: DashboardDataSource = "github",
): Promise<ICDashboardSnapshot> {
  return source === "supabase" ? loadSupabaseIC() : loadServingIC(source);
}
