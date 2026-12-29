"use client";

import { useMemo, useState } from "react";
import type { DetailBreakdown } from "@/lib/display-fields";
import { FactorWhy, GroupDetail, whyGroups } from "./factor-why";
import { PlanCard } from "./plan-card";
import { QuoteHead, type Fact } from "./quote-head";
import type { ScoreMark } from "./scales";
import { Figures } from "./signal-detail";
import { percent, signTone, toNumber } from "./text";

/** Một tín hiệu trong sổ lịch sử: kết quả sau đó, điểm của từng chỉ báo, kế hoạch mua lúc báo. */
export function RecordDesk({ symbol, company, decision, score, changePct, facts, results, marks, row }: {
  symbol: string;
  company: string | null;
  decision: string | null;
  score: number | null;
  changePct: number | null;
  facts: Fact[];
  /** Giá thay đổi bao nhiêu % sau mỗi số phiên; null là chưa đủ phiên. */
  results: { days: number; change: number | null }[];
  /** Điểm của mọi mã cùng phiên, để vẽ thước điểm. */
  marks: ScoreMark[];
  row: DetailBreakdown;
}) {
  const { zero, groups } = useMemo(() => whyGroups(row), [row]);
  const [group, setGroup] = useState<string>();
  const choose = (key: string) => {
    setGroup(key === group ? undefined : key);
    document.getElementById(`group-${key}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };
  return (
    <div className="board wide record">
      <section className="mid" aria-label="Tín hiệu và kết quả">
        <QuoteHead symbol={symbol} company={company} decision={decision} row={row} price={toNumber(row.price)} changePct={changePct} facts={facts} />
        <dl className="stats">
          {results.map(({ days, change }) => (
            <div key={days}><dt>Sau {days} phiên</dt><dd className={signTone(change)}>{change == null ? "chờ" : percent(change)}</dd></div>
          ))}
        </dl>
        <div className="group-tables">{groups.map((item) => <GroupDetail key={item.view.key} id={`group-${item.view.key}`} group={item} on={item.view.key === group} />)}</div>
      </section>
      <div className="side">
        <PlanCard row={row} />
        <FactorWhy symbol={symbol} score={score} marks={marks} zero={zero} groups={groups} selected={group} onSelect={choose} />
        <Figures row={row} />
      </div>
    </div>
  );
}
