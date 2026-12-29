"use client";

import { useState } from "react";
import type { ICIndustryRow } from "@/lib/data-source/ic";
import { industryIcs } from "@/lib/ic-read";
import { HeatCell } from "./ic-cells";
import type { VersionOption } from "./status-bar";

/** IC từ mức này trở lên thì ô tô đậm nhất. Số theo ngành ít mẫu nên dao động rộng hơn số chung. */
const FULL = 0.45;

/** Điểm tổng, hoặc một nhóm điểm, đoán đúng ở ngành nào. */
export function IndustryIc({ rows, versions, groups, start, waiting }: {
  rows: ICIndustryRow[];
  /** Các bản đã có số, bản nên xem trước đứng đầu. */
  versions: VersionOption[];
  /** Tên các nhóm điểm của mọi bản, điểm tổng đứng đầu. */
  groups: { key: string; label: string }[];
  start: string;
  /** Nói thêm khi bản đang xem chưa có số. */
  waiting: string;
}) {
  const [version, setVersion] = useState(start);
  const [factor, setFactor] = useState(groups[0].key);
  const available = groups.filter(({ key }) => rows.some((row) => row.version === version && row.factor === key));
  const group = available.find(({ key }) => key === factor) ?? available[0];
  const industries = industryIcs(rows, version, group.key);
  const horizons = [...new Set(rows.map((row) => row.horizon))].sort((a, b) => a - b);
  return (
    <>
      <div className="head">
        <h2>{group.key === groups[0].key ? "Điểm tổng" : `Nhóm ${group.label}`} đoán đúng ở ngành nào</h2>
        <div className="head-tools">
          <select className="field" aria-label="Bản chấm điểm của bảng ngành" value={version} onChange={({ target }) => setVersion(target.value)}>
            {versions.map((option) => <option key={option.version} value={option.version}>{option.label}</option>)}
          </select>
          <select className="field" aria-label="Nhóm điểm của bảng ngành" value={group.key} onChange={({ target }) => setFactor(target.value)}>
            {available.map(({ key, label }) => <option key={key} value={key}>{label}</option>)}
          </select>
        </div>
      </div>
      <p className="soft">IC theo ngành, n là số mẫu; dưới 30 mẫu thì chỉ nên tham khảo.{version === start ? waiting : ""}</p>
      {industries.length ? (
        <table className="measure heat">
          <thead><tr><th scope="col" style={{ width: "46%" }}>Ngành</th>{horizons.map((horizon) => <th key={horizon} scope="col" style={{ width: "18%" }}>{horizon} phiên</th>)}</tr></thead>
          <tbody>
            {industries.map(({ industry, cells }) => (
              <tr key={industry}><th scope="row">{industry}</th>{horizons.map((horizon) => <HeatCell key={horizon} cell={cells[horizon]} full={FULL} />)}</tr>
            ))}
          </tbody>
        </table>
      ) : <p className="soft">Chưa ngành nào đủ 30 mẫu ở khung 5 phiên.</p>}
    </>
  );
}
