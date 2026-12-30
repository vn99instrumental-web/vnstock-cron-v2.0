"use client";

import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import type { FactorCorr, FactorCorrSplit } from "@/components/analysis-board";
import type { FactorPair } from "@/components/corr-heatmap";
import type { WatchedSignal } from "@/lib/display-fields";
import { fiveDayReturns, signalCoverage, type OutcomeTarget } from "@/lib/signal-results";
import { FactorLinks, FactorOverlap } from "./factor-links";
import { OutcomeShares, OutcomeSwitch, Reach, ScoreSteps, type OutcomeOption } from "./signal-outcomes";
import { StatusBar, VersionSelect, type VersionOption } from "./status-bar";
import { SymbolSignals } from "./symbol-signals";
import { dateRange, dayMonth, decimal, fullDate, percent, signTone } from "./text";
import { TrialTag } from "./trial-tag";
import { WatchedSignals } from "./watched-signals";

const ROUTE = "/ssi/phan-tich";
const VIEWS = [{ key: "all", name: "Góc tổng thể" }, { key: "symbol", name: "Từng mã" }] as const;

export interface AnalysisDeskProps {
  version: string;
  versions: VersionOption[];
  stage?: string;
  /** Tín hiệu mua của bản đang xem, một dòng cho mỗi mã mỗi phiên. */
  rows: WatchedSignal[];
  corr: FactorCorr[];
  pairs: FactorPair[];
  split: FactorCorrSplit[];
  companies: Record<string, string>;
  /** Mỗi phiên còn tín hiệu đang chờ: đã qua bao nhiêu phiên. */
  passed: Record<string, number>;
  /** Đủ bao nhiêu phiên thì biết chạm chốt lời hay cắt lỗ. */
  span: number;
  targets: OutcomeOption[];
  planSessions?: number;
  /** Tên các phần dữ liệu chưa có ở lượt này. */
  missing: string[];
  /** Bản có nhiều kết quả nhất, để xem trong lúc bản này chưa có gì. */
  reference: (VersionOption & { count: number }) | null;
  /** ADR-074: khối "Kế hoạch mua chạy trên lượt BUY thật", dựng sẵn ở server; chưa có số thì để trống. */
  plan?: ReactNode;
}

/** Tab Phân tích của công thức v5: tín hiệu mua đi tới đâu, và chỉ báo nào đi kèm kết quả tốt. */
export function AnalysisDesk(props: AnalysisDeskProps) {
  const { version, versions, stage, rows, companies, passed, span, targets, missing } = props;
  const [view, setView] = useState<(typeof VIEWS)[number]["key"]>("all");
  const [target, setTarget] = useState<OutcomeTarget>(targets[0].key);
  const [symbol, setSymbol] = useState("");
  const coverage = useMemo(() => signalCoverage(rows), [rows]);
  const returns = useMemo(() => fiveDayReturns(rows), [rows]);
  const label = versions.find((option) => option.version === version)?.label ?? version;
  const { from, to, n, mature, pending } = coverage;
  const period = from && to ? (from === to ? `Phiên ${fullDate(to)}` : dateRange(from, to)) : "";
  const figures = [
    { name: "Tín hiệu mua", text: decimal(n, 0) }, { name: "Mã", text: decimal(coverage.symbols, 0) },
    { name: "Đủ kết quả", text: decimal(mature, 0) }, { name: "Đang chờ", text: decimal(pending, 0) },
    ...(returns.n ? [
      { name: "Có lời sau 5 phiên", text: `${decimal(returns.winRate, 1)}%`, hint: `Trên ${decimal(returns.n, 0)} tín hiệu đã đủ 5 phiên` },
      { name: "Lời 5 phiên trung bình", text: percent(returns.mean, 2), tone: signTone(returns.mean) },
      { name: "Lời 5 phiên median", text: percent(returns.median, 2), tone: signTone(returns.median) },
    ] : []),
    ...(returns.mfe == null ? [] : [{ name: "MFE trung bình", text: percent(returns.mfe, 2), tone: "up" }]),
    ...(returns.mae == null ? [] : [{ name: "MAE trung bình", text: percent(returns.mae, 2), tone: "down" }]),
  ];
  return (
    <>
      <StatusBar title={`Phân tích tín hiệu mua, ${label}`}
        lead={<><VersionSelect name="Bản chấm điểm" route={ROUTE} version={version} versions={versions} /><TrialTag stage={stage} /></>}
        facts={n ? `${period}: ${decimal(n, 0)} tín hiệu mua trên ${decimal(coverage.symbols, 0)} mã, ${decimal(mature, 0)} đủ kết quả${mature && pending ? `, ${decimal(pending, 0)} đang chờ` : ""}` : "Chưa có tín hiệu mua"}
        action={n ? (
          <div className="seg" role="group" aria-label="Cách xem">
            {VIEWS.map(({ key, name }) => <button key={key} type="button" aria-pressed={key === view} onClick={() => setView(key)}>{name}</button>)}
          </div>
        ) : null}>
        <dl className="stats">{figures.map(({ name, text, hint, tone }: { name: string; text: string; hint?: string; tone?: string }) => <div key={name} title={hint}><dt>{name}</dt><dd className={tone}>{text}</dd></div>)}</dl>
        <p>
          {missing.length ? `Chưa có dữ liệu: ${missing.join(", ")}. ` : ""}
          Chạm chốt lời hay cắt lỗ đi theo đường giá nến thật: chạm mức nào trước thì tính mức đó, theo ngày. Phần chỉ báo là để khám phá, không phải
          IC chính thức và không chứng minh chỉ báo gây ra kết quả; IC chính thức ở tab Chất lượng (IC). Số liệu lấy từ SSI/FHSC và bộ tính riêng, tách khỏi Gen 6.
        </p>
      </StatusBar>
      {!n ? <p className="blank">{label} chưa có tín hiệu BUY hay STRONG BUY nào.</p>
        : view === "symbol" ? (
          <SymbolSignals rows={rows} companies={companies} symbol={symbol} onSymbol={setSymbol} targets={targets} target={target} onTarget={setTarget}
            span={span} planSessions={props.planSessions} />
        ) : returns.n || mature ? <Results {...props} target={target} onTarget={setTarget} returns={returns} />
          : <Waiting rows={rows} companies={companies} passed={passed} span={span} reference={props.reference} plan={props.plan} />}
    </>
  );
}

/** Chưa tín hiệu nào có kết quả: đã qua bao nhiêu phiên, đang theo dõi những mã nào. */
function Waiting({ rows, companies, passed, span, reference, plan }: Pick<AnalysisDeskProps, "rows" | "companies" | "passed" | "span" | "reference" | "plan">) {
  const dates = [...new Set(rows.map((row) => row.signal_date))].sort(), [first] = dates, done = passed[first] ?? 0;
  return (
    <div className="report">
      {plan}
      <section>
        <h2 className="lead">{decimal(rows.length, 0)} tín hiệu mua {dates.length > 1 ? "" : "đầu tiên "}đang chờ đủ phiên</h2>
        <p className="soft">
          Chưa có kết quả nên chưa có tỷ lệ thắng. Sau 5 phiên sẽ biết lời hay lỗ 5 phiên. Sau khoảng {span} phiên sẽ biết chạm chốt lời hay cắt lỗ trước.
        </p>
        <div className="wait" role="img" aria-label={`Đã qua ${done} trong ${span} phiên kể từ phiên ${fullDate(first)}`} style={{ gridTemplateColumns: `repeat(${span}, minmax(0, 1fr))` }}>
          <span className="from">{dayMonth(first)}<br />phát tín hiệu</span>
          {Array.from({ length: span }, (_, index) => index + 1).map((day) => {
            const text = day === span ? "chạm TP hay SL" : day === 5 ? "lời, lỗ 5 phiên" : null;
            return <i key={day} className={`${day <= done ? "past" : ""}${text ? " mark" : ""}`}>{text ? <span>Phiên {day}<br />{text}</span> : null}</i>;
          })}
        </div>
      </section>
      <section>
        <h2>Tín hiệu đang theo dõi</h2>
        <WatchedSignals rows={rows} companies={companies} passed={(date) => passed[date] ?? 0} span={span} />
      </section>
      <div className="callout">
        <p>Sẽ hiện khi có kết quả 5 phiên: tỷ lệ chạm mục tiêu, điểm cao có lời hơn không, chỉ báo nào dẫn tới chạm TP hay SL.</p>
        {reference ? <Link className="textlink" href={`${ROUTE}?version=${encodeURIComponent(reference.version)}`}>Xem {reference.label}, bản đã có {decimal(reference.count, 0)} kết quả 5 phiên</Link> : null}
      </div>
    </div>
  );
}

function Results({ rows, corr, pairs, split, companies, passed, span, targets, target, onTarget, returns, plan }: AnalysisDeskProps & {
  target: OutcomeTarget;
  onTarget: (next: OutcomeTarget) => void;
  returns: ReturnType<typeof fiveDayReturns>;
}) {
  const [group, setGroup] = useState("all");
  const waiting = rows.filter((row) => row.std_outcome == null);
  return (
    <>
      <div className="report">
        {plan}
        <div className="pair even">
          <section>
            <h2>Một tín hiệu mua thường đi tới đâu</h2>
            <Reach returns={returns} span={span} />
          </section>
          <section>
            <div className="head"><h2>Chạm chốt lời hay cắt lỗ trước</h2><div className="head-tools"><OutcomeSwitch options={targets} value={target} onChange={onTarget} /></div></div>
            <p className="soft">Đi theo nến thật, khoảng {span} phiên. Cùng ngày chạm cả hai thì tính cắt lỗ trước.</p>
            <OutcomeShares rows={rows} target={target} />
          </section>
        </div>
        <div className="pair">
          <section><FactorLinks corr={corr} split={split} group={group} onGroup={setGroup} /></section>
          <div className="stacked">
            {returns.n ? (
              <section>
                <h2>Điểm cao có lời hơn không</h2>
                <p className="soft">Lời 5 phiên theo 5 nhóm điểm. Càng sang phải lời càng cao, hoặc lỗ càng ít, thì điểm phân loại càng tốt.</p>
                <ScoreSteps rows={rows} />
              </section>
            ) : null}
            {pairs.length ? <section><FactorOverlap corr={corr} pairs={pairs} group={group} /></section> : null}
          </div>
        </div>
      </div>
      {waiting.length ? <WaitingList rows={waiting} companies={companies} passed={passed} span={span} /> : null}
    </>
  );
}

/** Danh sách có thể dài hàng trăm dòng, nên chỉ dựng khi người xem mở. */
function WaitingList({ rows, companies, passed, span }: Pick<AnalysisDeskProps, "rows" | "companies" | "passed" | "span">) {
  const [open, setOpen] = useState(false);
  return (
    <details className="guide" onToggle={({ currentTarget }) => setOpen(currentTarget.open)}>
      <summary>{decimal(rows.length, 0)} tín hiệu đang chờ kết quả</summary>
      {open ? <WatchedSignals rows={rows} companies={companies} passed={(date) => passed[date] ?? 0} span={span} /> : null}
    </details>
  );
}
