"use client";

import { useMemo, useState } from "react";
import type { DetailBreakdown } from "@/lib/display-fields";
import { buyPlan } from "@/lib/interpret";
import { FactorWhy, whyGroups } from "./factor-why";
import { PlanCard } from "./plan-card";
import type { ScoreMark } from "./scales";
import { dayMonth, decimal, signed, toNumber } from "./text";

/** Chi tiết một mã của công thức v5: kế hoạch mua, phần góp điểm của từng nhóm, và số liệu giá với doanh nghiệp. */
export function SignalDetail({ symbol, decision, score, marks, row }: {
  symbol: string;
  decision: string | null;
  score: number | null;
  /** Điểm của mọi mã cùng lượt, để vẽ thước điểm. */
  marks: readonly ScoreMark[];
  row: DetailBreakdown;
}) {
  const { zero, groups } = useMemo(() => whyGroups(row), [row]);
  const [group, setGroup] = useState<string>();
  return (
    <>
      {buyPlan(row) ? <PlanCard row={row} /> : <p className="plan soft">Khuyến nghị {decision ?? "chưa có"}, không có kế hoạch mua.</p>}
      <FactorWhy symbol={symbol} score={score} marks={marks} zero={zero} groups={groups} selected={group}
        onSelect={(key) => setGroup(key === group ? undefined : key)} inline />
      <Figures row={row} />
    </>
  );
}

const billions = (value: unknown, digits = 0) => {
  const amount = toNumber(value);
  return amount == null ? "—" : `${decimal(amount / 1e9, digits)} tỷ`;
};

/** Giá, thanh khoản và số doanh nghiệp đi cùng dòng. P/E và P/B vào điểm nhóm Định giá, phần còn lại để tham khảo. */
export function Figures({ row }: { row: DetailBreakdown }) {
  const number = (key: keyof DetailBreakdown) => toNumber(row[key]);
  const unit = (value: number | null, digits: number, suffix: string) => (value == null ? "—" : `${decimal(value, digits)}${suffix}`);
  const foreign = number("ff_intra_net"), room = typeof row.foreign_room_as_of === "string" ? row.foreign_room_as_of : null;
  const figures = [
    ["Giao dịch trong phiên", unit(number("adtv_bil"), 1, " tỷ")],
    ["Trung bình 20 phiên", unit(number("adtv_20d_bil"), 1, " tỷ")],
    ["Khối ngoại mua ròng trong phiên", foreign == null ? "—" : `${signed(foreign / 1e9, 1)} tỷ`],
    [`Room ngoại còn${room ? ` (${dayMonth(room)})` : ""}`, unit(number("foreign_room_remaining_pct"), 1, "%")],
    ["Đỉnh 52 tuần", decimal(number("high_52w"))],
    ["Đáy 52 tuần", decimal(number("low_52w"))],
    ["ATR 14 phiên", `${decimal(number("atr_14"))} (${unit(number("atr_pct"), 1, "%")})`],
    ["Vốn hóa", unit(number("market_cap_bil"), 0, " tỷ")],
    ["P/E 4 quý", decimal(number("pe_ttm"))],
    ["P/B", decimal(number("pb"))],
    ["EPS 4 quý", unit(number("eps_ttm"), 0, " đ")],
    ["Doanh thu 4 quý", billions(row.revenue_ttm)],
    ["Lãi công ty mẹ 4 quý", billions(row.net_profit_ttm)],
    ["Tổng tài sản", billions(row.total_assets_latest)],
    ["Vốn chủ công ty mẹ", billions(row.equity_parent_latest)],
  ];
  return (
    <details className="more">
      <summary>Số liệu giá và doanh nghiệp</summary>
      <dl className="figures">{figures.map(([name, value]) => <div key={name}><dt>{name}</dt><dd className="num">{value}</dd></div>)}</dl>
      <p className="soft">P/E và P/B vào điểm nhóm Định giá. Các số còn lại để tham khảo.</p>
    </details>
  );
}
