"use client";

import { useState } from "react";
import type { FactorCorr, FactorCorrSplit } from "@/components/analysis-board";
import type { FactorPair } from "@/components/corr-heatmap";
import { GROUP_ORDER, varName } from "@/lib/interpret";
import {
  matrixFactors, nearDuplicates, rankedFactors, splitBuckets, strongestLink, type CorrMetric, type SplitDimension,
} from "@/lib/signal-results";
import { twoWayBar } from "./scales";
import { marketText, qualityText } from "./signal-cells";
import { decimal, signed } from "./text";

const GROUP_NAME: Record<string, string> = {
  signal: "Tín hiệu chi tiết", factor_trade: "Nhóm yếu tố, lệnh trade", factor_hold: "Nhóm yếu tố, nắm giữ",
  rank: "Xếp hạng tương đối", flow: "Dòng tiền, khối ngoại", other: "Khác",
};

const METRICS: { key: CorrMetric; name: string; title: string; more: string; less: string }[] = [
  { key: "corr_win", name: "Chạm TP", title: "Chỉ báo nào dẫn tới chạm TP hay SL", more: "càng hay chạm TP", less: "càng hay hụt TP hoặc chạm SL" },
  { key: "corr_ret5", name: "Lãi 5 phiên", title: "Chỉ báo nào đi kèm lãi 5 phiên", more: "càng hay lãi tốt", less: "càng lãi kém" },
];

const SPLITS: { key: SplitDimension; name: string; text: (bucket: string) => string }[] = [
  { key: "confidence", name: "Theo chất lượng tín hiệu", text: (bucket) => `Chất lượng ${qualityText(bucket) ?? bucket}` },
  { key: "regime", name: "Theo thị trường", text: (bucket) => `Thị trường ${marketText(bucket) ?? bucket}` },
];

const SHORT_LIST = 12;
/** Dưới cỡ mẫu này thì nhắc đọc dè dặt. */
const SMALL_SAMPLE = 40;

/** Chỉ báo nào đi kèm kết quả tốt, xếp theo độ mạnh; lọc được theo nhóm biến, chất lượng tín hiệu và trạng thái thị trường. */
export function FactorLinks({ corr, split, group, onGroup }: {
  corr: readonly FactorCorr[];
  split: readonly FactorCorrSplit[];
  /** Nhóm biến đang chọn; ma trận bên cạnh cũng theo nhóm này. */
  group: string;
  onGroup: (next: string) => void;
}) {
  const [metric, setMetric] = useState<CorrMetric>("corr_win");
  const [slice, setSlice] = useState("");
  const [all, setAll] = useState(false);
  const view = METRICS.find(({ key }) => key === metric) ?? METRICS[0];
  if (!corr.length) {
    return (
      <>
        <h2>{view.title}</h2>
        <p className="soft">Chưa đủ tín hiệu có kết quả để tính.</p>
      </>
    );
  }
  const [dimension, bucket] = slice.split("|");
  const source = slice ? split.filter((row) => row.dim === dimension && row.bucket === bucket) : corr;
  const sizes = source.map((row) => row.n), least = Math.min(...sizes), most = Math.max(...sizes);
  const factors = rankedFactors(source, metric, group), strongest = strongestLink(source, metric);
  const groups = GROUP_ORDER.filter((key) => corr.some((row) => row.grp === key));
  const splits = SPLITS.map((item) => ({ ...item, buckets: splitBuckets(split, item.key) })).filter(({ buckets }) => buckets.length);
  return (
    <>
      <div className="head">
        <h2>{view.title}</h2>
        <div className="head-tools">
          <label className="sr" htmlFor="desk-factor-group">Nhóm biến</label>
          <select id="desk-factor-group" className="field" value={group} onChange={({ target }) => onGroup(target.value)}>
            <option value="all">Mọi nhóm</option>
            {groups.map((key) => <option key={key} value={key}>{GROUP_NAME[key] ?? key}</option>)}
          </select>
          {splits.length ? (
            <>
              <label className="sr" htmlFor="desk-factor-slice">Chỉ xem một phần tín hiệu</label>
              <select id="desk-factor-slice" className="field" value={slice} onChange={({ target }) => setSlice(target.value)}>
                <option value="">Mọi tín hiệu</option>
                {splits.map(({ key, name, text, buckets }) => (
                  <optgroup key={key} label={name}>
                    {buckets.map((item) => <option key={item.bucket} value={`${key}|${item.bucket}`}>{text(item.bucket)} ({decimal(item.n, 0)})</option>)}
                  </optgroup>
                ))}
              </select>
            </>
          ) : null}
          <div className="seg" role="group" aria-label="So với">
            {METRICS.map(({ key, name }) => <button key={key} type="button" aria-pressed={key === metric} onClick={() => setMetric(key)}>{name}</button>)}
          </div>
        </div>
      </div>
      <p className="soft">
        {source.length} chỉ báo, đo trên {least === most ? "" : `${decimal(least, 0)} đến `}{decimal(most, 0)} tín hiệu đã có kết quả. Thanh đậm
        sang phải: chỉ báo càng cao {view.more}. Thanh nhạt sang trái: càng cao {view.less}.
        {slice ? " Nhiều chỉ báo đổi dấu giữa các phần tín hiệu." : ""}{slice && most < SMALL_SAMPLE ? " Mẫu nhỏ, đọc dè dặt." : ""}
      </p>
      <ul className="factors">
        {(all ? factors : factors.slice(0, SHORT_LIST)).map(({ factor, n, value }) => {
          const bar = twoWayBar(value, strongest);
          return (
            <li className="factor" key={factor} title={`${factor}, n=${decimal(n, 0)}`}>
              <span className="name">{varName(factor)}</span>
              <span className="give" aria-hidden="true">
                <span className="zero" style={{ left: "50%" }} />
                <span className={value < 0 ? "minus" : "plus"} style={{ left: `${bar.left}%`, width: `${bar.width}%` }} />
              </span>
              <b className="num">{signed(value)}</b>
            </li>
          );
        })}
      </ul>
      {factors.length ? null : <p className="soft">Không có biến nào trong nhóm này.</p>}
      {factors.length > SHORT_LIST ? (
        <button type="button" className="textlink" aria-expanded={all} onClick={() => setAll(!all)}>{all ? `Chỉ xem ${SHORT_LIST} biến mạnh nhất` : `Xem tất cả ${factors.length} biến`}</button>
      ) : null}
    </>
  );
}

/** Những biến gần như đo cùng một thứ, và ma trận tương quan giữa các biến. */
export function FactorOverlap({ corr, pairs, group }: { corr: readonly FactorCorr[]; pairs: readonly FactorPair[]; group: string }) {
  const twins = nearDuplicates(pairs), factors = matrixFactors(corr, group);
  return (
    <>
      <h2>Biến nào trùng nhau</h2>
      <p className="soft">{twins.length
        ? `${twins.length} cặp gần như trùng nhau, nên gộp hoặc bỏ bớt một khi chỉnh trọng số.`
        : "Không có cặp nào gần như trùng nhau (hệ số từ 0,9 trở lên)."}</p>
      {twins.length ? (
        <table className="measure twins">
          <thead><tr><th scope="col" style={{ width: "44%" }}>Biến</th><th scope="col" style={{ width: "42%" }}>Trùng với</th><th scope="col" className="num">Hệ số</th></tr></thead>
          <tbody>
            {twins.map(({ fa, fb, value }) => <tr key={`${fa}|${fb}`}><td>{varName(fa)}</td><td>{varName(fb)}</td><td className="num">{signed(value)}</td></tr>)}
          </tbody>
        </table>
      ) : null}
      {factors.length > 1 ? (
        <details className="more inset">
          <summary>Ma trận tương quan, {group === "all" ? `${factors.length} biến mạnh nhất` : (GROUP_NAME[group] ?? group).toLowerCase()}</summary>
          <Matrix pairs={pairs} factors={factors} />
        </details>
      ) : null}
    </>
  );
}

/** Ma trận biến với biến. `pairs` chỉ có nửa trên nên soi gương; cột đánh số theo hàng cùng tên. */
function Matrix({ pairs, factors }: { pairs: readonly FactorPair[]; factors: readonly string[] }) {
  const known = new Map(pairs.map((pair) => [`${pair.fa}|${pair.fb}`, Number(pair.corr)]));
  const link = (a: string, b: string) => known.get(`${a}|${b}`) ?? known.get(`${b}|${a}`);
  return (
    <>
      <div className="scroll-x">
        <table className="matrix">
          <thead><tr><td />{factors.map((factor, index) => <th key={factor} scope="col" title={varName(factor)}>{index + 1}</th>)}</tr></thead>
          <tbody>
            {factors.map((row, index) => (
              <tr key={row}>
                <th scope="row" title={row}><span>{index + 1}</span> {varName(row)}</th>
                {factors.map((column) => {
                  const value = row === column ? undefined : link(row, column);
                  return (
                    <td key={column} className={value == null ? "none" : undefined}
                      style={value == null ? undefined : { "--link": `${Math.round(Math.abs(value) * 34)}%` } as React.CSSProperties}
                      title={row === column ? undefined : `${varName(row)} và ${varName(column)}: ${signed(value)}`}>
                      {value != null && Math.abs(value) >= 0.5 ? signed(value * 100, 0) : ""}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="soft">
        Số trong ô là hệ số nhân 100, hiện khi từ 50 trở lên. Ô càng đậm thì hai biến càng đi cùng nhau; dấu trừ là đi ngược nhau.
        Hai biến gần trùng nhau thì cân nhắc bỏ bớt một.
      </p>
    </>
  );
}
