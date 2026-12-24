import { PageHeader, EmptyState, QueryErrorState } from "@/components/ui";
import { SignalsTable, type SignalRow } from "@/components/signals-table";
import { HistoryFilters, HistoryPager } from "@/components/history-filters";
import { getLatestVersionRuns, resolveReviewVersion } from "@/lib/dashboard-data";
import { createClient } from "@/lib/supabase/server";
import { getCompanyName } from "@/lib/company-names";
import { HISTORY_PAGE_SIZE, historyPage, parseHistoryQuery, type HistorySearchParams } from "@/lib/history-query";
import { servingForSource } from "@/lib/data-source/vnstock6-serving";
import { getDashboardDataSource } from "@/lib/data-source/source";

export const dynamic = "force-dynamic";

export default async function HistoryPage({ searchParams }: { searchParams: Promise<HistorySearchParams & { version?: string }> }) {
  const sp = await searchParams;
  const requestedSource = await getDashboardDataSource();
  const metadata = await getLatestVersionRuns("history-metadata", requestedSource);
  const currentVersion = resolveReviewVersion(sp.version, metadata.byVersion);
  const versionDates = Object.fromEntries(Object.entries(metadata.versionDates).filter(([, value]) => !!value)) as Record<string, string>;
  const query = parseHistoryQuery(sp);
  let page = query.page;

  const supabase = await createClient();
  let baseRows: SignalRow[] = [];
  let total = 0;
  let error: unknown = null;
  if (metadata.source !== "supabase") {
    try {
      const snapshot = await servingForSource(metadata.source).history(currentVersion);
      ({ rows: baseRows, total, page } = historyPage(snapshot.rows as unknown as SignalRow[], query));
    } catch (githubError) { error = githubError; }
  }
  if (metadata.source === "supabase") {
    const from = (page - 1) * HISTORY_PAGE_SIZE;
    let request = supabase.from("v4_signals")
      .select("id, symbol, decision, score_trade, regime, signal_date, snap_time, scoring_version, breakdown", { count: "exact" })
      .eq("scoring_version", currentVersion).order("signal_date", { ascending: false })
      .order("snap_time", { ascending: false }).range(from, from + HISTORY_PAGE_SIZE - 1);
    if (query.date) request = request.eq("signal_date", query.date);
    if (query.symbol) request = request.eq("symbol", query.symbol);
    if (query.decision) request = request.eq("decision", query.decision);
    const response = await request;
    baseRows = (response.data ?? []) as SignalRow[];
    total = response.count ?? 0;
    error = response.error;
  }
  const predIds = baseRows.map((row) => String((row.breakdown ?? {}).pred_id ?? "")).filter(Boolean);
  const outcomesResponse = metadata.source !== "supabase"
    ? { data: [], error: null }
    : predIds.length
    ? await supabase.from("v4_outcomes").select("pred_id, ret_3d, ret_5d, ret_10d, mfe_pct, mae_pct")
        .eq("scoring_version", currentVersion).eq("lens", "trade").in("pred_id", predIds)
    : { data: [], error: null };
  const outcomeMap = new Map((outcomesResponse.data ?? []).map((outcome) => [String(outcome.pred_id), outcome]));
  const rows = baseRows.map((row) => ({
    ...row,
    companyName: getCompanyName(row.symbol),
    outcome: (row as SignalRow & { outcome?: unknown }).outcome
      ?? outcomeMap.get(String((row.breakdown ?? {}).pred_id ?? ""))
      ?? null,
  }));
  const totalPages = Math.max(1, Math.ceil(total / HISTORY_PAGE_SIZE));

  return (
    <>
      <PageHeader title="Lịch sử" desc="Tra cứu tín hiệu theo scoring version / ngày / mã / decision." />
      <HistoryFilters path="/history" query={query} currentVersion={currentVersion} versions={Object.keys(versionDates)} dates={versionDates} />
      {metadata.error || error || outcomesResponse.error ? <QueryErrorState hint="Không thể tải lịch sử tín hiệu từ Supabase. Bộ lọc hiện tại chưa được áp dụng." /> : rows.length ? (
        <>
          <SignalsTable rows={rows} showDate />
          <HistoryPager path="/history" query={query} currentVersion={currentVersion} total={total} page={page} totalPages={totalPages} />
        </>
      ) : <EmptyState title="Không có tín hiệu khớp" hint={`Không có dữ liệu ${currentVersion} phù hợp với bộ lọc hiện tại.`} />}
    </>
  );
}
