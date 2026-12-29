import type { CSSProperties } from "react";
import { TECHNICAL_TERMS } from "@/components/ic-snapshot-view";
import type { ICCoverageSummary, ICDashboardSnapshot, ICVersionReview } from "@/lib/data-source/ic";
import { COHORT_FACTOR_LABELS, cohortGroups, cohortLabel, DIMENSION_LABELS, factorIcs, modelFit } from "@/lib/ic-read";
import { FACTOR_GROUPS, GROUPS_BY_FORMULA, signalName, type Formula } from "@/lib/interpret";
import type { SsiIcCohortReport, SsiIcCohortRow, SsiIndependentDashboard } from "@/lib/ssi-independent";
import { DeskShell } from "./desk-shell";
import { Deviation, Progress } from "./ic-cells";
import { FactorIcs, type VersionFactors } from "./ic-factors";
import { IndustryIc } from "./ic-industry";
import { PaperPortfolio } from "./ic-portfolio";
import { labelRows, reviewMilestones, reviewSets, type ReviewStage } from "./ic-review";
import { StatusBar, VersionSelect, type VersionOption } from "./status-bar";
import { capital, countWord, dateRange, dayMonth, decimal, fullDate, groupName, percent, signed, versionGroup, versionNumber } from "./text";
import { TrialTag } from "./trial-tag";

const TOTAL = "score_trade";
const LATER = "Bảng này xuất hiện sau lượt chạy SSI kế tiếp.";

/** Tab Chất lượng (IC) của công thức v5. Mọi số do pipeline Python tính (`ic.json`, `dashboard.json`), trang chỉ sắp lại. */
export function IcPage({ dashboard, versions, formula, snapshot, missing }: {
  dashboard: SsiIndependentDashboard;
  versions: VersionOption[];
  formula: Formula;
  snapshot: ICDashboardSnapshot | null;
  /** Tên các phần dữ liệu chưa có ở lượt này. */
  missing: string[];
}) {
  const { version, summary, signal_date } = dashboard;
  // Bản đang xem luôn đứng đầu, các bản khác giữ thứ tự của ô chọn.
  const order = [...versions].sort((a, b) => Number(b.version === version) - Number(a.version === version));
  const labelOf = (id: string) => versions.find((option) => option.version === id)?.label ?? id;
  const label = labelOf(version), review = snapshot?.version_review, portfolio = snapshot?.paper_portfolio;
  const count = dashboard.latest[0].signal_count, sessions = summary.history_dates;
  const industry = snapshot?.industry ?? [];
  const industryVersions = order.filter((option) => industry.some((row) => row.version === option.version));
  const factors = versionFactors(order, snapshot);
  /** Bản mở sẵn trong một bảng: bản đang xem, chưa có số thì bản mặc định. */
  const startOf = (options: VersionOption[]) => [version, dashboard.primary_version, options[0]?.version].find((id) => options.some((option) => option.version === id)) ?? "";
  const waitingFor = (start: string) => (start === version ? "" : ` Bản ${versionNumber(label)} chưa có số nên đang xem ${labelOf(start)}.`);
  const unread = [...missing, ...order.filter((option) => snapshot?.industry_errors[option.version]).map((option) => `IC theo ngành của ${option.label}`)];
  const figures = [
    { name: "Phiên nguồn", text: decimal(sessions, 0) }, { name: "Dự báo", text: decimal(summary.history_rows, 0) },
    { name: `Mã đủ ${count}/${count} chỉ báo`, text: decimal(summary.full_17_signal_rows, 0) },
    { name: "Mã ít chỉ báo nhất", text: `${summary.minimum_signal_coverage}/${count}` },
    ...([3, 5, 10] as const).map((horizon) => {
      const { pearson, n } = dashboard.ic[`ret_${horizon}d`];
      return { name: `Pearson ${horizon} phiên, n=${decimal(n, 0)}`, text: pearson == null ? "chưa có" : signed(pearson, 3) };
    }),
  ];
  return (
    <DeskShell tab="/ic" version={version}>
      <StatusBar title={`Chất lượng (IC), ${label}`}
        lead={<><VersionSelect name="Bản chấm điểm" route="/ssi/ic" version={version} versions={versions} /><TrialTag stage={dashboard.stage} /></>}
        facts={`${versionNumber(label)} ${sessions < 30 ? "mới có" : "có"} ${decimal(sessions, 0)} phiên nguồn, ${decimal(summary.history_rows, 0)} dự báo, ${decimal(summary.full_17_signal_rows, 0)} mã đủ ${count}/${count} chỉ báo`}
        note={`Bản mặc định là ${labelOf(dashboard.primary_version)}. Không bản nào được đổi tự động.`}>
        <dl className="stats">{figures.map(({ name, text }) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
        <p>
          {unread.length ? `Chưa có dữ liệu: ${unread.join(", ")}. ` : ""}Số mã đếm ở phiên {dayMonth(signal_date)}. Pearson là tương quan tuyến tính giữa điểm và lời, để tham khảo cạnh IC.
          {dashboard.stage === "shadow" ? ` Điểm và khuyến nghị của ${versionNumber(label)} được tính và đo mỗi lượt để so với các bản đang dùng, chưa dùng để ra quyết định.` : ""}
          {" "}Số liệu lấy từ SSI/FHSC và bộ tính riêng, tách khỏi Gen 6.
        </p>
      </StatusBar>
      <div className="report">
        {review ? <><Standings review={review} order={order} /><Timeline review={review} version={version} labelOf={labelOf} /></> : null}
        <div className="pair">
          <section>
            {portfolio?.rows.length ? (
              <PaperPortfolio rows={portfolio.rows} versions={order} costs={portfolio.costs} least={portfolio.min_independent_windows}
                since={portfolio.rows.map((row) => row.first_signal_date ?? "").filter(Boolean).sort()[0] ?? null} horizon={review?.horizon ?? 5} />
            ) : <><h2>Làm theo khuyến nghị có thắng thị trường sau phí?</h2><p className="soft">{LATER}</p></>}
          </section>
          <section>
            {industryVersions.length ? (
              <IndustryIc rows={industry} versions={industryVersions} start={startOf(industryVersions)} waiting={waitingFor(startOf(industryVersions))}
                groups={[{ key: TOTAL, label: "Điểm tổng" }, ...FACTOR_GROUPS.map((group) => ({ key: group.key, label: groupName(group.label) }))]} />
            ) : <><h2>Điểm tổng đoán đúng ở ngành nào</h2><p className="soft">Chưa bản nào có IC theo ngành.</p></>}
          </section>
        </div>
        {factors.length ? <section><FactorIcs versions={factors} start={startOf(factors)} waiting={waitingFor(startOf(factors))} /></section> : null}
        {snapshot?.coverage?.length ? <Coverage rows={snapshot.coverage} order={order} /> : null}
      </div>
      <Cohorts report={dashboard.ic_cohorts} />
      <Guide formula={formula} />
    </DeskShell>
  );
}

/** Bảng nhóm điểm của từng bản đã có số, thêm một mục so điểm tổng giữa các bản. */
function versionFactors(order: VersionOption[], snapshot: ICDashboardSnapshot | null): VersionFactors[] {
  if (!snapshot) return [];
  const { metrics, marginal } = snapshot;
  const groups = [{ key: TOTAL, label: "Điểm tổng", members: [] }, ...FACTOR_GROUPS];
  const measured = order.flatMap((option) => {
    const factors = factorIcs(metrics, marginal, option.version, groups);
    if (!factors.length) return [];
    const times = metrics.filter((row) => row.config_version === option.version).map((row) => row.computed_at ?? "").filter(Boolean).sort();
    return [{
      ...option, updated: times.length ? clock(times[times.length - 1]) : null, fit: modelFit(marginal, option.version),
      factors: factors.map((factor) => ({
        ...factor, label: groupName(groups.find((group) => group.key === factor.key)?.label ?? factor.key),
        signals: factor.signals.map((signal) => ({ ...signal, label: signalName(signal.key) })),
      })),
    }];
  });
  if (measured.length < 2) return measured;
  return [...measured, {
    version: "all", label: "So điểm tổng các bản", updated: null, fit: null,
    factors: measured.flatMap((option) => option.factors.filter((factor) => factor.key === TOTAL).map((factor) => ({ ...factor, key: option.version, label: option.label }))),
  }];
}

/** "2026-12-26T13:41:49Z" → "20:41 26/12/2026", giờ Việt Nam. */
function clock(time: string): string {
  const vietnam = new Date(Date.parse(time) + 7 * 3_600_000).toISOString();
  return `${vietnam.slice(11, 16)} ${fullDate(vietnam.slice(0, 10))}`;
}

function Standings({ review, order }: { review: ICVersionReview; order: VersionOption[] }) {
  const { horizon, thresholds, standings } = review, trials = new Set((review.trials ?? []).map((entry) => entry.version));
  const entries = order.flatMap((option) => {
    const entry = [...review.versions, ...(review.trials ?? [])].find((item) => item.version === option.version);
    if (!entry) return [];
    const { buy, top_quintile: top } = entry.baskets;
    return [{ ...entry, label: option.label, buy, top, buyNet: buy.days ? buy.net_excess_pct : null, topNet: top.days ? top.net_excess_pct : null }];
  });
  const icFull = Math.max(0.05, ...entries.map((entry) => Math.abs(entry.ic ?? 0)));
  const netFull = Math.max(0.8, ...entries.flatMap((entry) => [Math.abs(entry.buyNet ?? 0), Math.abs(entry.topNet ?? 0)]));
  const name = (version: string) => versionNumber(order.find((option) => option.version === version)?.label ?? version);
  const better = order.filter((option) => standings.rank_better_than_buy_versions.includes(option.version)).map((option) => versionNumber(option.label));
  return (
    <section>
      <h2>{capital(countWord(entries.length))} bản đang đo tới đâu</h2>
      <p className="soft">
        {standings.conclusive ? "Đủ mẫu: các con số dưới đây dùng được để quyết định." : "Số liệu tạm, chưa đủ để kết luận."}
        {" "}IC D+{horizon}: điểm cao có đi kèm lời cao sau {horizon} phiên không.
      </p>
      <div className="scroll-x">
        <table className="measure cards">
          <thead>
            <tr>
              <th scope="col" style={{ width: "13%" }}>Bản</th><th scope="col" style={{ width: "17%" }}>Phiên đã đo IC</th>
              <th scope="col" style={{ width: "14%" }} title="Tương quan thứ hạng giữa điểm và lời, tính từng ngày rồi lấy trung bình">IC D+{horizon}</th>
              <th scope="col" style={{ width: "15%" }} title="Lời sau phí so với mua đều toàn bộ mã">Lời ròng rổ BUY</th>
              <th scope="col" style={{ width: "15%" }} title="Mua 20% mã điểm cao nhất mỗi phiên, cùng cách đo">Lời ròng 20% điểm cao</th>
              <th scope="col" style={{ width: "7%" }} className="num" title="Rổ 20% điểm cao trừ rổ BUY. Dương: chọn theo thứ hạng đang tốt hơn">Chênh</th>
              <th scope="col" style={{ width: "8%" }} className="num" title="Số mã trung bình mỗi phiên của hai rổ">Mã BUY / 20%</th>
              <th scope="col" style={{ width: "11%" }} title={`Số khoảng ${horizon} phiên không chồng nhau của rổ BUY`}>Khoảng độc lập</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.version}>
                <th scope="row">{entry.label} {entry.is_primary ? <span>mặc định</span> : trials.has(entry.version) ? <span>chạy thử</span> : null}</th>
                <td data-name="Phiên đã đo IC"><Progress done={entry.ic_days} need={thresholds.ic_days} /></td>
                <td data-name={`IC D+${horizon}`}><Deviation value={entry.ic} full={icFull} /></td>
                <td data-name="Lời ròng rổ BUY"><Deviation value={entry.buyNet} full={netFull} money /></td>
                <td data-name="Lời ròng 20% điểm cao"><Deviation value={entry.topNet} full={netFull} money /></td>
                <td data-name="Chênh" className={entry.rank_minus_buy_net_excess_pct == null ? "num none" : "num"}>{percent(entry.rank_minus_buy_net_excess_pct, 2)}</td>
                <td data-name="Mã BUY / 20%" className={entry.buy.days || entry.top.days ? "num" : "num none"}>{decimal(entry.buy.avg_basket_size, 0)} / {decimal(entry.top.avg_basket_size, 0)}</td>
                <td data-name="Khoảng độc lập"><Progress done={entry.buy.independent_windows} need={thresholds.independent_windows} short /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {standings.highest_ic_version || better.length ? (
        <p className="soft note">
          {standings.highest_ic_version ? `IC D+${horizon} cao nhất hiện tại là ${name(standings.highest_ic_version)}. ` : ""}
          {better.length ? `Mua 20% điểm cao đang lời ròng hơn mua cả rổ BUY ở ${better.join(", ")}.` : ""}
        </p>
      ) : null}
    </section>
  );
}

const STAGES: Record<ReviewStage, string> = {
  waiting: "đang chờ đủ mẫu", ic_review_due: "đến hạn rà soát IC", statistical_review_due: "đủ mẫu để kết luận",
};
/** Bề ngang của trục (px) ở khung 1240 px và ở khung hẹp nhất còn vẽ trục nằm ngang (821 px); xem `.milestones`. */
const RAIL = { wide: 1104, tight: 685 };
/** Bề ngang một nhãn mốc, % của trục: ngày đậm rộng chừng 70 px, tên chừng 5,8 px mỗi chữ, chừa 10 px. */
const labelWidth = (name: string, rail: number) => ((Math.max(70, name.length * 5.8) + 10) / rail) * 100;

function Timeline({ review, version, labelOf }: { review: ICVersionReview; version: string; labelOf: (version: string) => string }) {
  const { horizon, thresholds, as_of } = review, sets = reviewSets(review);
  const nameOf = (versions: string[]) => versionGroup(versions.map(labelOf));
  const { ahead, reached } = reviewMilestones(sets, as_of, version, nameOf);
  const rows = (rail: number) => labelRows(ahead.map((mark) => mark.at), ahead.map((mark) => labelWidth(mark.name, rail)));
  const wide = rows(RAIL.wide), tight = rows(RAIL.tight);
  const stage = new Set(sets.map((set) => set.stage)).size === 1 ? STAGES[sets[0].stage] : sets.map((set) => `${nameOf(set.versions)} ${STAGES[set.stage]}`).join(", ");
  const trials = (review.trials ?? []).map((trial) => trial.version);
  return (
    <section>
      <div className="head"><h2>Khi nào kết luận được</h2><span className="soft">{capital(stage)}</span></div>
      {ahead.length ? (
        <ol className="milestones" style={{ "--rows": Math.max(...wide), "--tight-rows": Math.max(...tight) } as CSSProperties}>
          {ahead.map(({ date, name, kind, at }, index) => (
            <li key={name} className={kind} style={{ "--at": `${at}%`, "--row": wide[index], "--tight-row": tight[index] } as CSSProperties}>
              <i /><b>{fullDate(date)}</b><span>{name}</span>
            </li>
          ))}
        </ol>
      ) : null}
      <p className="soft note">
        {reached.length ? `Đã tới ${reached.join(", ")}. ` : ""}
        Mốc 1: mọi bản có ít nhất {thresholds.ic_days} phiên đo IC D+{horizon}. Mốc 2: rổ BUY và rổ 20% điểm cao nhất có ít nhất {thresholds.independent_windows} khoảng
        D+{horizon} không chồng nhau. Đến mốc thì chủ dự án quyết định.{" "}
        {trials.length ? `${trials.length > 1 ? capital(nameOf(trials)) : `Bản ${nameOf(trials)}`} đang chạy thử nên có mốc riêng, không dời mốc của các bản kia. ` : ""}
        {ahead.length ? `Ngày ước tính theo ngày làm việc từ ${fullDate(as_of)}, chưa trừ ngày nghỉ lễ.` : ""}
      </p>
    </section>
  );
}

function Coverage({ rows, order }: { rows: ICCoverageSummary[]; order: VersionOption[] }) {
  const range = (from: string | null, to: string | null) => (from && to ? dateRange(from, to) : <span className="flat">chưa có</span>);
  return (
    <section>
      <h2>Mỗi bản đang đo trên khoảng dữ liệu nào</h2>
      <p className="soft">Không đọc IC của hai bản như tương đương nếu khoảng thời gian hoặc số kết quả khác nhau.</p>
      <table className="measure cards thirds">
        <thead>
          <tr>
            <th scope="col" style={{ width: "20%" }}>Bản</th><th scope="col" style={{ width: "22%" }}>Khoảng tín hiệu</th>
            <th scope="col" style={{ width: "10%" }} className="num">Số ngày</th><th scope="col" style={{ width: "14%" }} className="num">Dòng tín hiệu</th>
            <th scope="col" style={{ width: "22%" }} className="after">Khoảng kết quả</th><th scope="col" style={{ width: "12%" }} className="num">Kết quả</th>
          </tr>
        </thead>
        <tbody>
          {order.flatMap((option) => rows.filter((row) => row.scoring_version === option.version).map((row) => (
            <tr key={option.version}>
              <th scope="row">{option.label}</th>
              <td data-name="Khoảng tín hiệu">{range(row.signal_date_min, row.signal_date_max)}</td>
              <td data-name="Số ngày" className="num">{decimal(row.signal_days, 0)}</td><td data-name="Dòng tín hiệu" className="num">{decimal(row.signal_rows, 0)}</td>
              <td data-name="Khoảng kết quả" className="after">{range(row.outcome_date_min, row.outcome_date_max)}</td>
              <td data-name="Kết quả" className="num">{decimal(row.outcome_rows, 0)}</td>
            </tr>
          )))}
        </tbody>
      </table>
    </section>
  );
}

/** Cách tính một chỉ báo có thể đổi mà điểm vẫn cùng bản, nên IC còn được tách theo từng cách tính. */
function Cohorts({ report }: { report: SsiIcCohortReport | undefined }) {
  const rows = new Map(report?.rows.map((row) => [`${row.dimension}|${row.cohort}|${row.factor}|${row.horizon}`, row]));
  const text = (row: SsiIcCohortRow | undefined) => (row?.ic == null ? <span className="flat">chưa đủ, {row?.days ?? 0}/{report?.min_days} ngày</span> : <><b>{signed(row.ic, 3)}</b> <span className="soft">{row.days} ngày</span></>);
  return (
    <details className="guide">
      <summary>IC theo từng cách tính</summary>
      <div>
        {report ? (
          <>
            <p>
              Cách tính một chỉ báo có thể đổi mà điểm vẫn cùng bản, nên tách ra để không trộn hai cách tính. IC tính trong từng ngày rồi lấy trung bình, mỗi mã
              mỗi ngày chỉ lấy lượt cuối. Cần ít nhất {report.min_days} ngày đã có kết quả mới hiện số.
            </p>
            <div className="scroll-x">
              <table className="plain stack">
                <thead><tr><th scope="col">Tách theo</th><th scope="col">Cách tính</th><th scope="col">Điểm được đo</th><th scope="col">Phiên tín hiệu</th>{report.horizons.map((horizon) => <th key={horizon} scope="col">{horizon} phiên</th>)}</tr></thead>
                <tbody>
                  {cohortGroups(report).map(({ dimension, cohort, factor }) => {
                    const key = `${dimension}|${cohort}|${factor}`, first = rows.get(`${key}|${report.horizons[0]}`);
                    return (
                      <tr key={key}>
                        <th scope="row">{DIMENSION_LABELS[dimension] ?? dimension}</th><td>{cohortLabel(dimension, cohort)}</td>
                        <td data-name="Điểm được đo">{factor === TOTAL ? "Điểm tổng" : COHORT_FACTOR_LABELS[factor] ?? factor}</td>
                        <td data-name="Phiên tín hiệu">{first ? `${dateRange(first.first_signal_date, first.last_signal_date)}, ${first.signal_dates} phiên` : "—"}</td>
                        {report.horizons.map((horizon) => <td key={horizon} data-name={`Sau ${horizon} phiên`}>{text(rows.get(`${key}|${horizon}`))}</td>)}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : <p>{LATER}</p>}
      </div>
    </details>
  );
}

const READING: [string, string][] = [
  ["IC", "Tương quan thứ hạng (Spearman) giữa điểm lúc phát tín hiệu và lời thực tế sau N phiên."],
  ["Độ lớn", "Dưới 0,02 gần như không dự báo được; từ 0,02 tới 0,05 có tín hiệu; từ 0,05 tới 0,10 tốt; trên 0,10 rất mạnh và phải xem lại cỡ mẫu."],
  ["Dấu và màu", "Dương, màu xanh: điểm cao đi kèm lời cao. Âm, màu đỏ: ngược lại. Màu càng đậm thì IC càng lớn."],
  ["3, 5, 10 phiên", "Lời được đo sau 3, 5 hoặc 10 phiên, để biết điểm đoán đúng ngắn hay dài. Khung 1 phiên không dùng vì dễ nhiễu."],
  ["Cỡ mẫu n", "n nhỏ thì IC dễ nhiễu. Nên tin số có n lớn và cùng dấu ở nhiều khung."],
  ["Bản chấm điểm", "Mỗi bản được đo riêng trên dữ liệu đến sau. Đổi bản thì phải chờ kết quả mới rồi mới kết luận."],
  ["Nguồn số", "Chương trình Python tính trên kết quả thật sau ngày phát tín hiệu, không phải backtest."],
];

function Guide({ formula }: { formula: Formula }) {
  const groups = GROUPS_BY_FORMULA[formula];
  return (
    <>
      <details className="guide">
        <summary>Cách đọc IC và {groups.length} nhóm điểm</summary>
        <div>
          <table className="plain"><tbody>{READING.map(([name, text]) => <tr key={name}><th scope="row">{name}</th><td>{text}</td></tr>)}</tbody></table>
          <div className="scroll-x">
            <table className="plain stack">
              <thead><tr><th scope="col">Nhóm</th><th scope="col">Ý nghĩa</th><th scope="col">Chỉ báo</th></tr></thead>
              <tbody>
                <tr><th scope="row">Điểm tổng</th><td>Gộp mọi nhóm thành một điểm, dùng để ra khuyến nghị.</td><td className="none">—</td></tr>
                {groups.map((group) => <tr key={group.key}><th scope="row">{groupName(group.label)}</th><td>{group.desc}</td><td data-name="Chỉ báo">{group.members.map(signalName).join(", ")}</td></tr>)}
              </tbody>
            </table>
          </div>
        </div>
      </details>
      <details className="guide">
        <summary>Thuật ngữ và công thức</summary>
        <div>
          <div className="scroll-x">
            <table className="plain stack">
              <thead><tr><th scope="col">Thuật ngữ</th><th scope="col">Nghĩa</th><th scope="col">Công thức</th><th scope="col">Cách đọc</th></tr></thead>
              <tbody>{TECHNICAL_TERMS.filter((item) => !item.only || item.only === formula).map((item) => <tr key={item.term}><th scope="row">{item.term}</th><td>{item.meaning}</td><td data-name="Công thức">{item.formula}</td><td data-name="Cách đọc">{item.reading}</td></tr>)}</tbody>
            </table>
          </div>
        </div>
      </details>
    </>
  );
}
