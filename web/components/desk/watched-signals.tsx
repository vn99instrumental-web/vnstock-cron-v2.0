import Link from "next/link";
import type { WatchedSignal } from "@/lib/display-fields";
import { TabBusy } from "./shell-controls";
import { Verdict } from "./signal-cells";
import { decimal, fullDate, percent, toNumber } from "./text";

/** Trang chi tiết của một tín hiệu trong sổ. */
export const signalHref = (row: { pred_id: string; signal_date: string }) =>
  `/ssi/history/${encodeURIComponent(row.pred_id)}?date=${encodeURIComponent(row.signal_date)}`;

/** Ba mức giá đi kèm giá mua, xếp từ thấp lên cao như trên trục giá. */
const TARGETS = [
  { key: "own_tp1", name: "Chốt nửa đầu", short: "Chốt 1" },
  { key: "own_tp2", name: "Chốt nửa còn lại", short: "Chốt 2" },
] as const;

/** Tín hiệu mua chưa có kết quả, kèm kế hoạch mua lúc phát tín hiệu. Mỗi phiên một nhóm, phiên mới trước, điểm cao trước. */
export function WatchedSignals({ rows, companies, passed, span }: {
  rows: readonly WatchedSignal[];
  companies: Readonly<Record<string, string>>;
  /** Số phiên đã qua kể từ phiên phát tín hiệu. */
  passed: (date: string) => number;
  /** Đủ bao nhiêu phiên thì có kết quả. */
  span: number;
}) {
  const dates = [...new Set(rows.map((row) => row.signal_date))].sort().reverse();
  const score = (row: WatchedSignal) => toNumber(row.score_trade) ?? -Infinity;
  return (
    <table className="sheet watched">
      <thead>
        <tr>
          <th scope="col" style={{ width: "6%" }}>Mã</th>
          <th scope="col" className="co" style={{ width: "24%" }}>Công ty</th>
          <th scope="col" style={{ width: "13%" }}>Khuyến nghị</th>
          <th scope="col" className="num" style={{ width: "8%" }}>Điểm</th>
          <th scope="col" className="num" style={{ width: "11%" }}>Cắt lỗ</th>
          <th scope="col" className="num" style={{ width: "10%" }}>Giá mua</th>
          {TARGETS.map(({ key, name }) => <th key={key} scope="col" className="num" style={{ width: "11%" }}>{name}</th>)}
          <th scope="col" className="num done" style={{ width: "6%" }}>Đã qua</th>
        </tr>
      </thead>
      {dates.map((date) => {
        const own = rows.filter((row) => row.signal_date === date).sort((a, b) => score(b) - score(a) || a.symbol.localeCompare(b.symbol));
        return (
          <tbody key={date}>
            {dates.length > 1 ? (
              <tr className="day">
                <th scope="rowgroup" colSpan={9}>Phiên {fullDate(date)} <span className="count">{own.length} tín hiệu, đã qua {passed(date)} trong {span} phiên</span></th>
              </tr>
            ) : null}
            {own.map((row) => <Row key={row.pred_id} row={row} company={companies[row.symbol]} passed={passed(date)} span={span} />)}
          </tbody>
        );
      })}
    </table>
  );
}

function Row({ row, company, passed, span }: { row: WatchedSignal; company?: string; passed: number; span: number }) {
  const entry = toNumber(row.own_entry);
  const level = (value: unknown, tone: "up" | "down") => {
    const price = toNumber(value);
    return <>{decimal(price)} {price != null && entry ? <span className={tone}>{percent((price / entry - 1) * 100)}</span> : null}</>;
  };
  return (
    <tr>
      <th scope="row"><Link prefetch={false} href={signalHref(row)}>{row.symbol}<TabBusy /></Link></th>
      <td className="co" title={company}>{company}</td>
      <td className="call-cell"><Verdict decision={row.decision} /></td>
      <td className="num points"><b>{decimal(toNumber(row.score_trade))}</b></td>
      <td className="num stop" data-name="Cắt lỗ">{level(row.own_stop, "down")}</td>
      <td className="num entry" data-name="Giá mua"><b>{decimal(entry)}</b></td>
      {TARGETS.map(({ key, short }) => <td key={key} className={`num ${key}`} data-name={short}>{level(row[key], "up")}</td>)}
      <td className="num done flat">{passed}/{span}</td>
    </tr>
  );
}
