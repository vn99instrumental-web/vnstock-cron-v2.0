import type { FactorCorr, FactorCorrSplit } from "@/components/analysis-board";
import type { FactorPair } from "@/components/corr-heatmap";
import { getCompanyName } from "@/lib/company-names";
import type { GitHubAnalysisSnapshot } from "@/lib/data-source/github-serving";
import { watchedSignal } from "@/lib/display-fields";
import { dailySignals } from "@/lib/signal-results";
import { getSsiIndependentDashboard, type SsiIndependentDashboard } from "@/lib/ssi-independent";
import { AnalysisDesk } from "./analysis-desk";
import { DeskShell } from "./desk-shell";
import { sideOf } from "./scales";
import { outcomeOptions, sessionsPassed, trackingSpan } from "./signal-definition";
import type { VersionOption } from "./status-bar";

/** Tab Phân tích của công thức v5. Dữ liệu do `ssi-aligned-dashboard.tsx` đọc, cùng một đường với các bản khác. */
export async function AnalysisPage({ dashboard, versions, data, missing, planSessions }: {
  dashboard: SsiIndependentDashboard;
  versions: VersionOption[];
  data: GitHubAnalysisSnapshot;
  /** Tên các phần dữ liệu chưa có ở lượt này. */
  missing: string[];
  planSessions?: number;
}) {
  const { version } = dashboard;
  const rows = dailySignals(data.results.map(watchedSignal));
  const span = trackingSpan(data.definition);
  const waiting = [...new Set(rows.filter((row) => row.std_outcome == null).map((row) => row.signal_date))];
  const measured = rows.some((row) => row.std_outcome != null || row.ret_5d != null);
  return (
    <DeskShell tab="/phan-tich" version={version}>
      <AnalysisDesk key={version} version={version} versions={versions} stage={dashboard.stage} rows={rows}
        corr={data.corr as unknown as FactorCorr[]} pairs={data.pairs as unknown as FactorPair[]} split={data.split as unknown as FactorCorrSplit[]}
        companies={Object.fromEntries(rows.flatMap(({ symbol }) => { const name = getCompanyName(symbol); return name ? [[symbol, name]] : []; }))}
        passed={sessionsPassed(waiting, dashboard.history, dashboard.latest, span)}
        span={span} targets={outcomeOptions(data.definition)} planSessions={planSessions} missing={missing}
        reference={measured ? null : await mostMeasured(versions.filter((option) => option.version !== version))} />
    </DeskShell>
  );
}

/** Bản có nhiều tín hiệu mua đã biết lời lỗ 5 phiên nhất. */
async function mostMeasured(versions: VersionOption[]) {
  const counts = await Promise.all(versions.map(async (option) => {
    const history = (await getSsiIndependentDashboard(option.version))?.history ?? [];
    return { ...option, count: history.filter((row) => sideOf(row.decision) === "buy" && row.ret_5d != null).length };
  }));
  const [best] = counts.sort((a, b) => b.count - a.count);
  return best?.count ? best : null;
}
