"use client";

import { useState } from "react";
import type { ICPaperPortfolioReport, ICPaperPortfolioRow } from "@/lib/data-source/ic";
import { Deviation } from "./ic-cells";
import type { VersionOption } from "./status-bar";
import { dayMonth, decimal, percent } from "./text";

const BASKETS: Record<string, string> = { buy: "Rổ BUY", top_quintile: "20% điểm cao nhất" };

export type PortfolioRow = Pick<ICPaperPortfolioRow, "version" | "basket" | "horizon" | "days" | "independent_windows" | "min_independent_windows"
  | "status" | "avg_basket_size" | "gross_excess_pct" | "cost_pct" | "net_excess_pct" | "net_t_newey_west" | "hit_rate_net">;

/** Các con số của một rổ; rổ chưa có phiên nào đủ kết quả thì để trống cả. */
function figures(row: PortfolioRow): { name: string; text: string }[] {
  const { gross_excess_pct: gross, cost_pct: cost, net_t_newey_west: t, hit_rate_net: won, avg_basket_size: size } = row;
  const known = [
    { name: "Lời gộp", text: percent(gross, 2) }, { name: "Phí", text: percent(cost == null ? null : -cost, 2) }, { name: "t", text: decimal(t, 1) },
    { name: "Phiên thắng", text: won == null ? "—" : `${decimal(won * 100, 0)}%` }, { name: "Mã", text: decimal(size, 0) },
  ];
  return row.days ? known : known.map(({ name }) => ({ name, text: "—" }));
}

/** Sổ danh mục giấy (ADR-032): mua đều theo khuyến nghị thì có thắng thị trường sau phí không. */
export function PaperPortfolio({ rows, versions, costs, least, since, horizon: main }: {
  rows: PortfolioRow[];
  /** Các bản theo thứ tự muốn hiện. */
  versions: VersionOption[];
  costs: ICPaperPortfolioReport["costs"];
  /** Cần bao nhiêu khoảng không chồng nhau mới kết luận được. */
  least: number;
  /** Phiên đầu tiên có trong sổ. */
  since: string | null;
  horizon: number;
}) {
  const horizons = [...new Set(rows.map((row) => row.horizon))].sort((a, b) => a - b);
  const [horizon, setHorizon] = useState(horizons.includes(main) ? main : horizons[0]);
  const full = Math.max(0.5, ...rows.map((row) => Math.abs(row.net_excess_pct ?? 0)));
  const shown = versions.flatMap(({ version, label }) => rows.filter((row) => row.version === version && row.horizon === horizon).map((row, index) => ({ row, label: index ? "" : label })));
  return (
    <>
      <div className="head">
        <h2>Làm theo khuyến nghị có thắng thị trường sau phí?</h2>
        <div className="seg" role="group" aria-label="Giữ bao nhiêu phiên">
          {horizons.map((value) => <button key={value} type="button" aria-pressed={value === horizon} onClick={() => setHorizon(value)}>{value} phiên</button>)}
        </div>
      </div>
      <p className="soft">Mỗi phiên mua đều các mã trong rổ, giữ {horizon} phiên rồi bán. Lời ròng = lời của rổ trừ lời trung bình toàn bộ mã, trừ phí {decimal(costs.round_trip_pct, 2)}%.</p>
      <table className="measure cards portfolio">
        <thead>
          <tr>
            <th scope="col" style={{ width: "26%" }}>Rổ</th><th scope="col" style={{ width: "25%" }}>Lời ròng</th>
            <th scope="col" className="num" title="Lời của rổ trừ lời trung bình toàn bộ mã, chưa trừ phí">Lời gộp</th>
            <th scope="col" className="num" title="Phí trung bình mỗi phiên, theo phần mã phải đổi">Phí</th>
            <th scope="col" className="num" title="Độ tin cậy đã trừ phần các phiên chồng lên nhau (Newey–West)">t</th>
            <th scope="col" className="num" title="Tỷ lệ phiên có lời ròng dương">Phiên thắng</th>
            <th scope="col" className="num" title="Số mã trung bình trong rổ mỗi phiên">Mã</th>
            <th scope="col" className="num" title="Số khoảng không chồng nhau trên mức tối thiểu">Mẫu</th>
          </tr>
        </thead>
        <tbody>
          {shown.map(({ row, label }) => (
            <tr key={`${row.version} ${row.basket}`} className={label ? "first" : undefined}>
              <th scope="row">{label} <span>{BASKETS[row.basket] ?? row.basket}</span></th>
              <td className="wide"><Deviation value={row.days ? row.net_excess_pct : null} full={full} money /></td>
              {figures(row).map(({ name, text }) => <td key={name} className={text === "—" ? "num none" : "num"} data-name={name}>{text}</td>)}
              <td className="num" data-name="Mẫu" title={`${decimal(row.days, 0)} phiên có kết quả, bằng ${row.independent_windows} khoảng ${horizon} phiên không chồng nhau`}>
                {row.independent_windows}/{row.min_independent_windows}{row.status === "ok" ? " đủ" : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <details className="more inset">
        <summary>Cách tính phí và đọc bảng</summary>
        <p className="soft">
          Phí mỗi lần mua rồi bán: {decimal(costs.broker_fee_per_side_pct, 2)}% môi giới mỗi chiều cộng {decimal(costs.sell_tax_pct, 1)}% thuế bán, chỉ tính trên phần
          mã phải đổi so với rổ cũ. Những phiên đầu tính phí mua toàn bộ rổ nên phí lúc đầu cao hơn về sau. Cột t đo độ tin cậy, đã trừ phần các phiên
          chồng lên nhau: từ 2 trở lên, dương hay âm, mới đáng chú ý, và từ 3 khi thử nhiều cách cùng lúc. Cột Mẫu cần ít nhất {least} khoảng không chồng
          nhau; giữ 5 phiên thì cần khoảng {least * 5} phiên. “{BASKETS.top_quintile}” chỉ để so cách chọn theo thứ hạng điểm, không phải khuyến nghị.
          {since ? ` Dữ liệu từ ${dayMonth(since)}.` : ""}
        </p>
      </details>
    </>
  );
}
