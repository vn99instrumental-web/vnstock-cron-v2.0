import type { IcCell } from "@/lib/ic-read";
import { twoWayBar } from "./scales";
import { decimal, percent, signed, signTone } from "./text";

/** Đã đo được bao nhiêu trên mức cần có. */
export function Progress({ done, need, short = false }: { done: number; need: number; short?: boolean }) {
  return (
    <div className="cell">
      <span className={short ? "progress short" : "progress"}><i style={{ width: `${Math.min(100, (done / need) * 100)}%` }} /></span>
      <span>{decimal(done, 0)}/{decimal(need, 0)}</span>
    </div>
  );
}

/** Thanh hai phía kèm con số. Tiền (`money`) thì xanh, đỏ và có dấu %; IC thì mực và xám. */
export function Deviation({ value, full, money = false }: { value: number | null; full: number; money?: boolean }) {
  const bar = value == null ? null : twoWayBar(value, full);
  const tone = value != null && value < 0 ? (money ? "loss" : "minus") : money ? "gain" : "plus";
  return (
    <div className="cell">
      <span className="deviation">{bar?.width ? <i className={tone} style={{ left: `${bar.left}%`, width: `${bar.width}%` }} /> : null}</span>
      {value == null ? <b className="flat">chưa có</b> : <b className={money ? signTone(value) : undefined}>{money ? percent(value, 2) : signed(value, 3)}</b>}
    </div>
  );
}

/** Ô IC tô đậm dần theo độ lớn: xanh là điểm cao đi kèm lời cao, đỏ là ngược lại. `full`: IC từ mức này thì tô đậm nhất. */
export function HeatCell({ cell, full, sample = true }: { cell: IcCell | undefined; full: number; sample?: boolean }) {
  const ic = cell?.ic;
  if (ic == null) return <td className="flat">—</td>;
  const share = Math.round(Math.min(1, Math.abs(ic) / full) * 30);
  return (
    <td style={{ background: `color-mix(in srgb, var(${ic < 0 ? "--down" : "--up"}) ${share}%, var(--face))` }}>
      <b>{signed(ic, 3)}</b>{sample && cell?.n != null ? <> <span>n={decimal(cell.n, 0)}</span></> : null}
    </td>
  );
}
