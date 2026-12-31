import type { BuySignal, RobustnessRow } from "@/components/buy-board";
import { lightOf } from "@/components/row-lights";
import type { SsiIntradayStability } from "@/lib/data-source/ssi-serving";
import type { BuyBreakdown } from "@/lib/display-fields";
import { factorGroupViews, marketFallNote, shareText, signalGuide } from "@/lib/interpret";
import type { SsiIndependentDashboard, SsiLatestRow } from "@/lib/ssi-independent";
import { BuyDesk } from "./buy-desk";
import { DeskShell } from "./desk-shell";
import type { Peer } from "./group-lens";
import { IntradayAlert } from "./intraday-alert";
import { TrialTag } from "./trial-tag";
import type { IndustryIC } from "./pick-list";
import { sideOf } from "./scales";
import { StaleAlert, StatusBar, VersionSelect, type VersionOption } from "./status-bar";
import { sessionText } from "./text";

/** Tab Mua của công thức v5. Dữ liệu do `ssi-aligned-dashboard.tsx` đọc, cùng một đường với các bản khác. */
export function BuyPage({ dashboard, versions, signals, robustness, industryIC, missing, stability }: {
  dashboard: SsiIndependentDashboard;
  versions: VersionOption[];
  signals: BuySignal[];
  robustness: RobustnessRow[];
  industryIC: IndustryIC;
  /** Tên các phần dữ liệu chưa có ở lượt này. */
  missing: string[];
  stability: SsiIntradayStability | null;
}) {
  const { version, latest } = dashboard, label = versions.find((option) => option.version === version)?.label ?? version;
  const first = signals[0]?.breakdown;
  const market = first ? marketFallNote(first) : undefined;
  return (
    <DeskShell tab="/buy" version={version}>
      <StatusBar title={`Mua, ${label}`} facts={sessionText(latest, dashboard.signal_date)} note={market}
        lead={<><VersionSelect name="Bản chấm điểm" route="/ssi/buy" version={version} versions={versions} /><TrialTag stage={dashboard.stage} /></>}>
        <Stats signals={signals} robustness={robustness} industryIC={industryIC} />
        <p>
          {missing.length ? `Chưa có dữ liệu: ${missing.join(", ")}. ` : ""}{market ? `${market} ` : ""}
          {dashboard.stage === "shadow" ? "Tiến độ đo của bản chạy thử nằm ở tab Chất lượng (IC). " : ""}
          Số liệu lấy từ SSI/FHSC và bộ tính riêng, tách khỏi Gen 6.
        </p>
      </StatusBar>
      <IntradayAlert stability={stability} versions={versions.filter((option) => option.version === version)} />
      <StaleAlert updatedAt={dashboard.generated_at} />
      {signals.length ? (
        <>
          <BuyDesk signals={signals} robustness={robustness} industryIC={industryIC} version={version}
            marks={latest.map((row) => ({ score: row.score_trade, side: sideOf(row.decision) }))}
            definitions={latest[0]?.signal_definitions ?? {}} peers={latest.flatMap(peerOf)} />
          {first ? <Guide row={first} /> : null}
        </>
      ) : <p className="blank">Lượt gần nhất của {label} chưa có mã BUY hay STRONG BUY.</p>}
    </DeskShell>
  );
}

/** Thứ hạng của một mã trong nhóm cùng ngành, theo pipeline. */
function peerOf({ symbol, indicator_evidence: { quality_peer_group: group, quality_peer_rank: rank } }: SsiLatestRow): Peer[] {
  return typeof group === "string" && typeof rank === "number" ? [{ symbol, group, rank }] : [];
}

function Stats({ signals, robustness, industryIC }: { signals: BuySignal[]; robustness: RobustnessRow[]; industryIC: IndustryIC }) {
  const days = new Map(robustness.map((row) => [row.symbol, { buy: Number(row.buy_days_15d) || 0, all: Number(row.total_days_15d) || 0 }]));
  const held = signals.map(({ symbol }) => days.get(symbol) ?? { buy: 0, all: 0 });
  const industry = signals.map(({ breakdown }) => industryIC[String(breakdown?.industry)]);
  const figures = [
    { name: "Mã BUY hiện tại", count: signals.length },
    { name: "STRONG BUY", count: signals.filter(({ decision }) => decision === "STRONG BUY").length },
    { name: "Bền từ 80%, tối thiểu 5 phiên", count: held.filter(({ buy, all }) => all >= 5 && buy / all >= 0.8).length },
    { name: "Ở ngành có IC thuận", count: industry.filter((row) => row?.ic != null && row.n >= 30 && row.ic > 0.05).length, hint: "IC 5 phiên của ngành trên 0,05 và có từ 30 mẫu" },
    { name: "Thanh khoản dưới 10 tỷ/phiên", count: signals.filter(({ breakdown }) => (Number(breakdown?.adtv_bil) || Infinity) < 10).length },
    { name: "Mẫu độ bền dưới 5 phiên", count: held.filter(({ all }) => all < 5).length },
  ];
  return <dl className="stats">{figures.map(({ name, count, hint }) => <div key={name} title={hint}><dt>{name}</dt><dd>{count}</dd></div>)}</dl>;
}

/** Cách đọc tín hiệu: đúng các chỉ báo được chấm ở lượt này, theo thứ tự nhóm. */
function Guide({ row }: { row: BuyBreakdown }) {
  const groups = factorGroupViews(row);
  const signals = groups.map((group) => {
    const scored = new Set([...group.members, ...group.missing].map(({ key }) => key));
    return { group, signals: signalGuide(group.key).filter(({ key }) => scored.has(key)) };
  });
  const lights = (["session_light", "proprietary_light"] as const).flatMap((name) => lightOf(name, row[name]) ?? []);
  return (
    <details className="guide">
      <summary>Cách đọc {groups.length} nhóm, {signals.reduce((sum, item) => sum + item.signals.length, 0)} chỉ báo</summary>
      <div>
        <p>Điểm chỉ tính từ các chỉ báo dưới đây. EMA, RSI và MACD không vào điểm của bản này.</p>
        {lights.length ? (
          <p>
            {lights.map(({ name, meaning }) => <span key={name}><strong>{name}</strong> {meaning} </span>)}
            {lights.length > 1 ? "Hai đèn dùng" : "Đèn này dùng"} để chọn lúc đặt lệnh, không thay khuyến nghị.
          </p>
        ) : null}
        <div className="scroll-x">
          <table className="plain">
            <thead><tr><th scope="col">Nhóm</th><th scope="col">Chỉ báo</th><th scope="col">Được cộng khi</th><th scope="col">Bị trừ khi</th></tr></thead>
            <tbody>
              {signals.flatMap((item) => item.signals.map((signal, index) => (
                <tr key={signal.key}>
                  {index ? null : <th scope="rowgroup" rowSpan={item.signals.length}>{item.group.label}{item.group.share === undefined ? null : <span className="soft"> {shareText(item.group.share)} điểm</span>}</th>}
                  <td><strong>{signal.name}</strong></td>
                  <td>{signal.buy}</td>
                  <td>{signal.sell}</td>
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      </div>
    </details>
  );
}
