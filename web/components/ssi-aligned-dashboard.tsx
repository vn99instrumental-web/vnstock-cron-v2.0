import { AnalysisBoard, type FactorCorr, type FactorCorrSplit, type FactorPair, type SignalResult } from "@/components/analysis-board";
import { BuyBoard, type BuySignal, type ExpectancyRow, type RobustnessRow } from "@/components/buy-board";
import { AnalysisPage } from "@/components/desk/analysis-page";
import { BuyPage } from "@/components/desk/buy-page";
import { HistoryPage } from "@/components/desk/history-page";
import { IcPage } from "@/components/desk/ic-page";
import { HistoryFilters, HistoryPager } from "@/components/history-filters";
import { MissingDataNotice, MissingDataValue } from "@/components/missing-data";
import { ScoringVersionSelect } from "@/components/scoring-version-select";
import { SignalsTable, type SignalRow } from "@/components/signals-table";
import { SsiIcCohorts } from "@/components/ssi-ic-cohorts";
import { SsiPaperPortfolio } from "@/components/ssi-paper-portfolio";
import { SsiIntradayNotice } from "@/components/ssi-intraday-notice";
import { SsiTrialNotice } from "@/components/ssi-trial-notice";
import { SsiVersionReview } from "@/components/ssi-version-review";
import { SsiShadowIc } from "@/components/ssi-shadow-ic";
import { IcSnapshotView } from "@/components/ic-snapshot-view";
import type { MargRow } from "@/components/factor-ic-table";
import { EmptyState, InsightStrip, PageHeader } from "@/components/ui";
import { getCompanyName } from "@/lib/company-names";
import { formulaOfGroups } from "@/lib/interpret";
import { analysisResult, buyBreakdown } from "@/lib/display-fields";
import { parsePlanOutcomes } from "@/lib/plan-outcomes";
import { ssiServing } from "@/lib/data-source/ssi-serving";
import { historyPage, parseHistoryQuery, type HistorySearchParams } from "@/lib/history-query";
import { getSsiIndependentDashboard } from "@/lib/ssi-independent";
import { availableReviewVersions } from "@/lib/scoring-versions";
import { ssiShortLabels } from "@/lib/ssi-profiles";

export type SsiAlignedTab = "buy" | "analysis" | "history" | "ic";

const ROUTES: Record<SsiAlignedTab, string> = {
  buy: "/ssi/buy",
  analysis: "/ssi/phan-tich",
  history: "/ssi/history",
  ic: "/ssi/ic",
};

function VersionAction({
  tab,
  currentVersion,
  versions,
  dates,
}: {
  tab: SsiAlignedTab;
  currentVersion: string;
  versions: string[];
  dates: Record<string, string>;
}) {
  return (
    <ScoringVersionSelect
      currentVersion={currentVersion}
      versions={versions}
      dates={dates}
      route={ROUTES[tab]}
      compact
    />
  );
}

function SourceNotice() {
  return (
    <div className="mb-3 rounded-lg border border-blue-500/40 bg-blue-500/5 px-3 py-2 text-xs leading-relaxed">
      <strong>SSI độc lập.</strong>{" "}
      Dùng dữ liệu SSI/FHSC và bộ tính riêng; giao diện dùng chung component với Gen 6 để đối chiếu trực tiếp.
    </div>
  );
}

function HistoryBootstrapNotice({ count }: { count: number }) {
  if (!count) return null;
  return (
    <div className="mb-3 rounded-lg border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
      <strong>Snapshot lịch sử SSI bất biến.</strong>{" "}
      {count.toLocaleString("vi-VN")} dòng trước cutoff đã được copy một lần vào namespace SSI. Runtime không đọc lại Gen 6; các dòng này chỉ dùng để hiển thị, không tham gia score hoặc IC của SSI.
    </div>
  );
}
// Giờ quan sát thị trường của lượt mới nhất (snap_time do pipeline SSI ghi), cùng cách hiển thị với tab Mua Gen 6.
function observationLabel(rows: Array<{ signal_date: string; snap_time: string }>, signalDate: string): string {
  const times = rows
    .filter((row) => row.signal_date === signalDate && /^\d{2}:\d{2}$/.test(row.snap_time))
    .map((row) => row.snap_time)
    .sort();
  const latest = times.at(-1);
  return latest ? `${latest} ${signalDate}` : signalDate;
}
export async function SsiAlignedDashboard({
  tab,
  requestedVersion,
  historyParams = {},
}: {
  tab: SsiAlignedTab;
  requestedVersion?: string;
  /** Tham số lọc trên URL; chỉ tab Lịch sử dùng. */
  historyParams?: HistorySearchParams;
}) {
  const [metadata, profiles] = await Promise.all([ssiServing.metadata(), ssiServing.profiles()]);
  const versions = Object.keys(metadata.runs);
  // ADR-039: bản mặc định là bản chính pipeline SSI khai báo, không ghi cứng trong web.
  const currentVersion = requestedVersion && versions.includes(requestedVersion)
    ? requestedVersion
    : versions.includes(profiles.primary)
      ? profiles.primary
      : versions[0];
  const versionDates = Object.fromEntries(
    versions.map((version) => [version, metadata.coverage?.[version]?.max ?? ""]),
  );
  const dashboard = await getSsiIndependentDashboard(currentVersion);
  if (!dashboard) throw new Error("SSI dashboard source/schema validation failed");
  // ADR-058: bản chạy thử do pipeline đánh dấu, không suy từ tên bản.
  const trials = dashboard.stage === "shadow" ? [currentVersion] : [];
  // ADR-067: bản chấm theo công thức v5 có giao diện riêng (`components/desk`). Biết công thức nào là nhờ các nhóm trong
  // dòng dữ liệu, không nhờ tên bản. Các bản khác giữ nguyên giao diện dùng chung với Gen 6.
  const formula = formulaOfGroups(Object.keys(dashboard.latest[0].factors));
  const labels = ssiShortLabels(versions);
  const versionOptions = availableReviewVersions(versions).map((version) => ({ version, label: labels[version] }));

  if (tab === "buy") {
    const [data, stability] = await Promise.all([ssiServing.buy(currentVersion), ssiServing.intradayStability()]);
    const signals = (data.signals as unknown as BuySignal[]).map((row) => ({
      ...row,
      breakdown: row.breakdown && buyBreakdown(row.breakdown),
      companyName: getCompanyName(row.symbol),
    }));
    const chartAvailable = signals.length > 0
      && (await ssiServing.chart(currentVersion, signals[0].symbol)).ohlc.length > 0;
    const missing = [
      ...(!chartAvailable ? ["Biểu đồ OHLC SSI"] : []),
      ...(data.expectancy.length === 0 ? ["Expectancy 5 phiên"] : []),
      ...(data.robustness.length === 0 ? ["Robustness 15 phiên"] : []),
      ...(!Object.values(data.industryIC).some((row) => row.ic != null) ? ["IC theo ngành"] : []),
    ];
    const robustness = data.robustness as unknown as RobustnessRow[];
    if (formula === "v5") {
      return (
        <BuyPage dashboard={dashboard} versions={versionOptions} signals={signals} robustness={robustness}
          industryIC={data.industryIC} missing={missing} stability={stability} />
      );
    }
    return (
      <>
        <PageHeader title="Mua" desc={`${signals.length} tín hiệu BUY/STRONG BUY · ${observationLabel(dashboard.latest, dashboard.signal_date)}`} actions={<VersionAction tab={tab} currentVersion={currentVersion} versions={versions} dates={versionDates} />} />
        <MissingDataNotice items={missing} />
        <SourceNotice />
        <SsiTrialNotice versions={trials} />
        <SsiIntradayNotice stability={stability} versions={[currentVersion]} />
        <BuyBoard
          signals={signals}
          expectancy={data.expectancy as unknown as ExpectancyRow[]}
          robustness={robustness}
          runId={String(data.latestBuy?.run_id ?? "")}
          runStartedAt={String(data.runRow?.started_at ?? dashboard.generated_at)}
          newestRunId={String(data.newestRun?.run_id ?? "")}
          industryIC={data.industryIC}
          currentVersion={currentVersion}
          dataSource="ssi"
        />
      </>
    );
  }

  if (tab === "analysis") {
    const data = await ssiServing.analysis(currentVersion);
    const missing = [
      ...(data.corr.length === 0 ? ["Tương quan factor"] : []),
      ...(data.pairs.length === 0 ? ["Ma trận cặp biến"] : []),
      ...(!data.results.some((row) => row.mfe_pct != null) ? ["MFE/MAE"] : []),
      ...(!data.results.some((row) => row.std_outcome != null) ? ["Kết quả TP/SL chuẩn"] : []),
    ];
    const planSessions = Number(dashboard.latest.find((row) => row.trade_plan)?.trade_plan?.max_sessions) || undefined;
    if (formula === "v5") return <AnalysisPage dashboard={dashboard} versions={versionOptions} data={data} missing={missing} planSessions={planSessions} />;
    return (
      <>
        <PageHeader title="Phân tích" desc={`SSI độc lập · ${dashboard.summary.history_rows} dự báo`} actions={<VersionAction tab={tab} currentVersion={currentVersion} versions={versions} dates={versionDates} />} />
        <MissingDataNotice items={missing} />
        <SourceNotice />
        <SsiTrialNotice versions={trials} />
        <AnalysisBoard
          results={data.results.map(analysisResult) as unknown as SignalResult[]}
          corr={data.corr as unknown as FactorCorr[]}
          pairs={data.pairs as unknown as FactorPair[]}
          split={data.split as unknown as FactorCorrSplit[]}
          planSessions={planSessions}
          planOutcomes={parsePlanOutcomes(data.plan_outcomes, currentVersion)}
        />
      </>
    );
  }

  if (tab === "history") {
    const data = await ssiServing.history(currentVersion);
    const nativeCount = data.source_counts?.ssi_native ?? data.count;
    const bootstrapCount = data.source_counts?.ssi_history_bootstrap ?? 0;
    const query = parseHistoryQuery(historyParams), signals = data.rows as unknown as SignalRow[];
    if (formula === "v5") return <HistoryPage version={currentVersion} versions={versionOptions} stage={dashboard.stage} rows={signals} query={query} />;
    const { rows, total, page, totalPages } = historyPage(signals, query);
    return (
      <>
        <PageHeader title="Lịch sử" desc={`${data.count.toLocaleString("vi-VN")} tín hiệu · ${nativeCount.toLocaleString("vi-VN")} SSI · ${bootstrapCount.toLocaleString("vi-VN")} SSI bootstrap`} />
        <MissingDataNotice items={[
          ...(!data.rows.some((row) => row.regime) ? ["Regime lịch sử SSI"] : []),
          "MFE/MAE theo từng dòng lịch sử (xem tab Phân tích cho tín hiệu BUY)",
        ]} />
        <HistoryBootstrapNotice count={bootstrapCount} />
        <SourceNotice />
        <SsiTrialNotice versions={trials} />
        <HistoryFilters path={ROUTES.history} query={query} currentVersion={currentVersion} versions={versions} dates={versionDates} />
        {rows.length ? (
          <>
            <SignalsTable rows={rows.map((row) => ({ ...row, companyName: getCompanyName(row.symbol) }))} showDate />
            <HistoryPager path={ROUTES.history} query={query} currentVersion={currentVersion} total={total} page={page} totalPages={totalPages} />
          </>
        ) : <EmptyState title="Không có tín hiệu khớp" hint="Bỏ bớt điều kiện, hoặc kiểm tra lại mã và ngày giao dịch." />}
      </>
    );
  }

  const horizons = [3, 5, 10] as const;
  // 17 chỉ báo ở công thức v4, 27 ở v5: đọc từ dòng dữ liệu, không ghi cứng.
  const signalCount = dashboard.latest[0].signal_count;
  // ADR-028: official daily-mean Spearman IC by factor, signal and industry from
  // the SSI pipeline's own ic.json; the web only displays it.
  const icSnapshot = await ssiServing.ic();
  const icRows = (icSnapshot?.metrics ?? []).map((row) => ({ ...row, sample_kind: "forward" as const }));
  const icVersions: string[] = availableReviewVersions(versions).filter((version) => icRows.some((row) => row.config_version === version));
  const icMarginal = (icSnapshot?.marginal ?? []) as (MargRow & { version: string })[];
  const icIndustry = icSnapshot?.industry ?? [];
  const icMissing = [
    ...(icRows.length === 0 ? ["Spearman IC theo factor"] : []),
    ...(!icMarginal.some((row) => row.univar_ic != null) ? ["IC theo chỉ báo"] : []),
    ...(icIndustry.length === 0 ? ["IC theo ngành"] : []),
    ...(!icMarginal.some((row) => row.coef != null && row.indicator !== "_model_r2") ? ["Marginal IC"] : []),
  ];
  if (formula === "v5") return <IcPage dashboard={dashboard} versions={versionOptions} formula={formula} snapshot={icSnapshot} missing={icMissing} />;
  return (
    <>
      <PageHeader title="Chất lượng (IC)" desc="SSI độc lập · outcome forward theo horizon" actions={<VersionAction tab={tab} currentVersion={currentVersion} versions={versions} dates={versionDates} />} />
      <MissingDataNotice items={icMissing} />
      <SourceNotice />
      <SsiTrialNotice versions={trials} />
      <InsightStrip
        className="sm:grid-cols-4"
        metrics={[
          { label: "Phiên nguồn", value: dashboard.summary.history_dates },
          { label: "Dự báo", value: dashboard.summary.history_rows },
          { label: `Đủ ${signalCount}/${signalCount}`, value: dashboard.summary.full_17_signal_rows },
          { label: "Coverage thấp nhất", value: `${dashboard.summary.minimum_signal_coverage}/${signalCount}`, tone: dashboard.summary.minimum_signal_coverage === signalCount ? "positive" : "warning" },
        ]}
      />
      <section className="grid gap-3 sm:grid-cols-3">
        {horizons.map((horizon) => {
          const metric = dashboard.ic[`ret_${horizon}d`];
          return (
            <div key={horizon} className="card p-4">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-[var(--color-muted)]">D+{horizon}</p>
              <div className="mt-2 text-2xl font-semibold tabular">
                {metric.pearson == null ? <MissingDataValue /> : metric.pearson.toLocaleString("vi-VN", { maximumFractionDigits: 4 })}
              </div>
              <p className="mt-1 text-xs text-[var(--color-muted)]">Pearson hiện có · n={metric.n.toLocaleString("vi-VN")}</p>
            </div>
          );
        })}
      </section>
      <SsiIcCohorts report={dashboard.ic_cohorts} />
      <SsiVersionReview review={icSnapshot?.version_review} />
      <SsiPaperPortfolio report={icSnapshot?.paper_portfolio} />
      {/* ADR-030 thử tính biến động thấp vào điểm v4; công thức v5 đã có sẵn chỉ báo đó. */}
      {formula === "v4" ? <SsiShadowIc report={icSnapshot?.shadow} /> : null}
      {icRows.length ? (
        <section className="mt-4">
          <IcSnapshotView
            rows={icRows}
            marginalRows={icMarginal}
            industryResults={icVersions.map((version) => ({ version, data: icIndustry.filter((row) => row.version === version), error: icSnapshot?.industry_errors[version] ?? null }))}
            coverageRows={icSnapshot?.coverage ?? []}
            officialVersions={icVersions}
            curVer={currentVersion}
            formula={formula}
            showHeader={false}
          />
        </section>
      ) : null}
    </>
  );
}
