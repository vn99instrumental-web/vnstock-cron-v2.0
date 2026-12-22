import { createCachedPublicClient } from "@/lib/supabase/cached-public";
import { IcSnapshotView, type ICCoverageRow, type ICIndustryResult, type ICRow } from "@/components/ic-snapshot-view";
import type { MargRow } from "@/components/factor-ic-table";
import { DEFAULT_SCORING_VERSION, REVIEW_VERSIONS } from "@/lib/scoring-versions";
import { getICDashboardSnapshot, type ICDashboardSnapshot } from "@/lib/data-source/ic";
import { getDashboardDataSource } from "@/lib/data-source/source";

export const dynamic = "force-dynamic";

export default async function ICPage() {
  const source = await getDashboardDataSource();
  let snapshot: ICDashboardSnapshot | null = null;
  let notice: string | null = null;
  if (source === "github" || source === "vnstock6") {
    try {
      snapshot = await getICDashboardSnapshot(source);
    } catch {
      // ADR-028: Gen 6 IC comes from its own serving file; if it cannot be read,
      // fall back to the frozen Supabase tables and say so.
      notice = "Không tải được IC Gen 6 từ serving; đang hiển thị bảng IC cũ trên Supabase (dừng cập nhật từ 10/11/2026).";
    }
  }
  let rows: ICRow[] = [];
  let coverageRows: ICCoverageRow[] = [];
  if (snapshot) {
    rows = snapshot.metrics.map((row) => ({ ...row, sample_kind: "forward" as const }));
    coverageRows = snapshot.coverage ?? [];
  } else {
    const supabase = createCachedPublicClient("ic-metadata", DEFAULT_SCORING_VERSION);
    const [icResponse, backfillResponse, coverageResponse] = await Promise.all([
      supabase.from("v4_ic_metrics").select("config_version, factor, horizon, ic, n, computed_at").order("config_version", { ascending: false }).order("factor", { ascending: true }).order("horizon", { ascending: true }),
      supabase.from("v4_ic_backfill_metrics").select("config_version, factor, horizon, ic, n, computed_at, sample_kind").order("config_version", { ascending: false }).order("factor", { ascending: true }).order("horizon", { ascending: true }),
      supabase.from("v4_dashboard_version_summary").select("scoring_version, signal_date_min, signal_date_max, signal_days, signal_rows, outcome_date_min, outcome_date_max, outcome_rows, latest_update").order("scoring_version", { ascending: false }),
    ]);
    const forwardRows = ((icResponse.data ?? []) as ICRow[]).map((row) => ({ ...row, sample_kind: "forward" as const }));
    const historicalRows = (backfillResponse.data ?? []) as ICRow[];
    rows = REVIEW_VERSIONS.flatMap((version) => {
      const forward = forwardRows.filter((row) => row.config_version === version);
      return forward.length ? forward : historicalRows.filter((row) => row.config_version === version);
    });
    coverageRows = (coverageResponse.data ?? []) as ICCoverageRow[];
  }
  const officialVersions: string[] = REVIEW_VERSIONS.filter((version) => rows.some((row) => row.config_version === version));
  // The primary version is read from the pipeline output, never hardcoded here.
  const preferred: string = snapshot?.primary_version ?? DEFAULT_SCORING_VERSION;
  const curVer = officialVersions.includes(preferred) ? preferred : (officialVersions[0] ?? preferred);
  let marginalRows: (MargRow & { version: string })[] = [];
  let industryResults: ICIndustryResult[] = [];
  if (snapshot) {
    const current = snapshot;
    marginalRows = current.marginal as (MargRow & { version: string })[];
    industryResults = officialVersions.map((version) => ({ version, data: current.industry.filter((row) => row.version === version), error: current.industry_errors[version] ?? null }));
  } else {
    const currentClient = createCachedPublicClient("ic", curVer);
    const [industryBatchRes, perVersionRows] = await Promise.all([
      currentClient.from("v4_ic_industry_batch").select("batch_id, data_asof, computed_at").eq("status", "ready").order("computed_at", { ascending: false }).limit(1).maybeSingle(),
      Promise.all(officialVersions.map(async (version) => {
        const client = createCachedPublicClient("ic", version);
        const marginalRes = await client.from("v4_marginal_ic").select("version, indicator, factor, horizon, coef, tstat, univar_ic, n").eq("version", version);
        return { marginalRows: marginalRes.data ?? [] };
      })),
    ]);
    marginalRows = perVersionRows.flatMap((result) => result.marginalRows) as (MargRow & { version: string })[];
    industryResults = industryBatchRes.data ? await Promise.all(officialVersions.map(async (version) => {
      const client = createCachedPublicClient("ic", version);
      const result = await client.from("v4_ic_industry_metrics").select("version, factor, industry, horizon, ic, n").eq("batch_id", industryBatchRes.data!.batch_id).eq("version", version).order("factor", { ascending: true }).order("industry", { ascending: true }).order("horizon", { ascending: true });
      return { version, data: result.data ?? [], error: result.error?.message ?? null };
    })) : officialVersions.map((version) => ({ version, data: [], error: industryBatchRes.error?.message ?? null }));
  }
  return (
    <IcSnapshotView
      rows={rows}
      marginalRows={marginalRows}
      industryResults={industryResults}
      coverageRows={coverageRows}
      officialVersions={officialVersions}
      curVer={curVer}
      notice={notice}
      emptyHint={snapshot
        ? "Evaluator Python của Gen 6 chưa ghi IC. IC cần ít nhất 3 ngày có outcome đã chín."
        : "Chạy scripts/export_ic_to_supabase.py (evaluator Python, E6) sau khi có outcomes. Bảng v4_ic_metrics hiện rỗng."}
    />
  );
}
