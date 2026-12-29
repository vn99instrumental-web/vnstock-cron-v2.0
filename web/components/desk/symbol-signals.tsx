"use client";

import Link from "next/link";
import { useState } from "react";
import type { SignalResult } from "@/components/analysis-board";
import type { OutcomeTarget } from "@/lib/signal-results";
import { TabBusy } from "./shell-controls";
import { qualityText, Verdict } from "./signal-cells";
import { OutcomeSwitch, type OutcomeOption } from "./signal-outcomes";
import { dayMonth, decimal, fullDate, percent, searchable, signed, signTone, toNumber } from "./text";
import { signalHref } from "./watched-signals";

const OUTCOMES: Record<string, { name: string; tone: "up" | "down" | "flat" }> = {
  tp: { name: "chạm TP", tone: "up" }, tp1: { name: "chạm TP1", tone: "up" }, tp2: { name: "chạm TP2", tone: "up" },
  sl: { name: "chạm SL", tone: "down" }, open: { name: "chưa chạm", tone: "flat" },
};
const outcomeOf = (outcome: string | null) => (outcome == null ? { name: "đang chờ", tone: "flat" as const } : OUTCOMES[outcome] ?? OUTCOMES.open);
/** Lớp màu của cột: chạm TP xanh, chạm SL đỏ, chưa chạm xám, đang chờ để trống. */
const fillOf = (outcome: string | null) => (outcome == null ? "pending" : outcome.startsWith("tp") ? "tp" : outcome === "sl" ? "sl" : "open");

/** Mọi tín hiệu mua của một mã theo thời gian, và bảng kết quả của từng tín hiệu. */
export function SymbolSignals({ rows, companies, symbol, onSymbol, targets, target, onTarget, span, planSessions }: {
  /** Một dòng cho mỗi mã mỗi phiên. */
  rows: readonly SignalResult[];
  companies: Readonly<Record<string, string>>;
  symbol: string;
  onSymbol: (next: string) => void;
  targets: readonly OutcomeOption[];
  target: OutcomeTarget;
  onTarget: (next: OutcomeTarget) => void;
  /** Pipeline theo dõi mỗi tín hiệu khoảng bao nhiêu phiên. */
  span: number;
  /** Kế hoạch mua của bản này giữ tối đa bao nhiêu phiên. */
  planSessions?: number;
}) {
  const [typed, setTyped] = useState("");
  const symbols = [...new Set(rows.map((row) => row.symbol))].sort();
  const find = (text: string) => {
    const wanted = searchable(text);
    const starts = symbols.filter((item) => searchable(item).startsWith(wanted));
    return [...starts, ...symbols.filter((item) => !starts.includes(item) && searchable(`${item} ${companies[item] ?? ""}`).includes(wanted))];
  };
  const found = find(typed);
  const type = (text: string) => {
    setTyped(text);
    // Xoá ô tìm thì giữ nguyên mã đang xem.
    const [first] = text.trim() ? find(text) : [];
    if (first) onSymbol(first);
  };
  const shown = symbols.includes(symbol) ? symbol : symbols[0];
  const own = rows.filter((row) => row.symbol === shown).sort((a, b) => a.signal_date.localeCompare(b.signal_date));
  const options = found.includes(shown) ? found : [shown, ...found];
  return (
    <div className="report">
      <section>
        <div className="head">
          <h2>{shown}{companies[shown] === shown ? null : <span className="soft"> {companies[shown]}</span>}</h2>
          <div className="head-tools">
            <label className="sr" htmlFor="desk-symbol-find">Tìm mã</label>
            <input id="desk-symbol-find" className="field find" type="search" placeholder="Tìm mã" autoComplete="off" value={typed} onChange={({ target: input }) => type(input.value)} />
            <label className="sr" htmlFor="desk-symbol">Mã</label>
            <select id="desk-symbol" className="field" value={shown} onChange={({ target: select }) => onSymbol(select.value)}>
              {options.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
            <OutcomeSwitch options={targets} value={target} onChange={onTarget} />
          </div>
        </div>
        {typed && !found.length ? <p role="status">Không tìm thấy mã “{typed.trim()}”.</p> : null}
        <p className="soft">
          {decimal(own.length, 0)} phiên có tín hiệu mua. Chiều cao cột là lời sau 5 phiên, màu là chạm chốt lời hay cắt lỗ trước.
          {own.some((row) => row.decision === "STRONG BUY") ? " Ngày in đậm là STRONG BUY." : ""}
        </p>
        <ul className="keys">
          <li><i className="tp" />Chạm TP</li><li><i className="open" />Chưa chạm</li><li><i className="sl" />Chạm SL</li><li><i className="pending" />Đang chờ</li>
        </ul>
        <Timeline rows={own} target={target} name={shown} />
      </section>
      <section>
        <table className="sheet track cards">
          <thead>
            <tr>
              <th scope="col" style={{ width: "9%" }}>Phiên</th>
              <th scope="col" style={{ width: "12%" }}>Khuyến nghị</th>
              <th scope="col" style={{ width: "10%" }}>Chất lượng</th>
              <th scope="col" className="num" style={{ width: "8%" }}>Giá</th>
              {targets.map(({ key, label }) => <th key={key} scope="col" style={{ width: "13%" }}>Mốc {label}</th>)}
              <th scope="col" style={{ width: "13%" }}>Theo kế hoạch mua</th>
              <th scope="col" className="num" style={{ width: "7%" }}>5 phiên</th>
              <th scope="col" className="num" style={{ width: "7%" }}>3 phiên</th>
              <th scope="col" className="num" style={{ width: "8%" }}>MFE / MAE</th>
            </tr>
          </thead>
          <tbody>
            {[...own].reverse().map((row) => <Row key={row.pred_id} row={row} targets={targets} />)}
          </tbody>
        </table>
        <p className="soft note">
          Kết quả là giá chạm mốc chốt lời hay mốc cắt lỗ trước, đi theo nến thật trong khoảng {span} phiên sau tín hiệu. “Theo kế hoạch mua” dùng
          giá chốt lời và cắt lỗ của chính bản này lúc phát tín hiệu. MFE và MAE là mức lời cao nhất và lỗ sâu nhất trong lúc theo dõi.
          {planSessions && planSessions > span ? ` Kế hoạch mua của bản này giữ tới ${planSessions} phiên, dài hơn khoảng theo dõi trên, nên “chưa chạm” ở cột Theo kế hoạch mua chưa phải kết quả cuối.` : ""}
        </p>
      </section>
    </div>
  );
}

function Row({ row, targets }: { row: SignalResult; targets: readonly OutcomeOption[] }) {
  const own = row.own_outcome == null ? null : outcomeOf(row.own_outcome);
  const change = (value: unknown, name: string) => {
    const parsed = toNumber(value);
    return <td className={`num ${signTone(parsed)}`} data-name={name}>{parsed == null ? "chờ" : percent(parsed)}</td>;
  };
  const high = toNumber(row.mfe_pct), low = toNumber(row.mae_pct);
  return (
    <tr>
      <th scope="row"><Link prefetch={false} href={signalHref(row)}>{fullDate(row.signal_date)}<TabBusy /></Link></th>
      <td data-name="Khuyến nghị"><Verdict decision={row.decision} /></td>
      <td className="soft" data-name="Chất lượng">{qualityText(row.confidence) ?? "—"}</td>
      <td className="num" data-name="Giá">{decimal(toNumber(row.t0_close))}</td>
      {targets.map(({ key, label }) => {
        const outcome = outcomeOf(row[key]), days = key === "std_outcome" && (row[key] === "tp" || row[key] === "sl") ? toNumber(row.std_days) : null;
        return <td key={key} data-name={`Mốc ${label}`}><span className={outcome.tone}>{outcome.name}</span>{days == null ? null : <span className="soft"> sau {days} ngày</span>}</td>;
      })}
      <td data-name="Theo kế hoạch mua">{own ? <span className={own.tone}>{own.name}</span> : <span className="flat">—</span>}</td>
      {change(row.ret_5d, "5 phiên")}
      {change(row.ret_3d, "3 phiên")}
      <td className="num" data-name="MFE / MAE">{high == null && low == null ? <span className="flat">—</span> : <><span className="up">{signed(high, 1)}</span> / <span className="down">{signed(low, 1)}</span></>}</td>
    </tr>
  );
}

/** Nửa chiều cao dành cho cột, và chỗ cho con số ở đầu cột. */
const HALF = 66, LABEL = 18;
/** Bề ngang hẹp nhất của một phiên; nhiều phiên hơn thì khung cuộn ngang. */
const LANE = 36;

/** Khung cuộn mở ra ở phiên mới nhất. Hàm đứng ngoài component để React chỉ gọi một lần khi khung xuất hiện. */
const showNewest = (frame: HTMLDivElement | null) => {
  if (frame) frame.scrollLeft = frame.scrollWidth;
};

function Timeline({ rows, target, name }: { rows: readonly SignalResult[]; target: OutcomeTarget; name: string }) {
  const returns = rows.map((row) => toNumber(row.ret_5d));
  const limit = Math.max(4, ...returns.map((value) => Math.ceil(Math.abs(value ?? 0))));
  const marks = [limit, limit / 2, 0, -limit / 2, -limit];
  const middle = HALF + LABEL, at = (value: number) => middle - (value / limit) * HALF;
  return (
    <div className="timeline">
      <div className="ruler" aria-hidden="true">
        {marks.map((value) => <span key={value} style={{ top: at(value) }}>{signed(value, Number.isInteger(value) ? 0 : 1)}%</span>)}
      </div>
      <div key={name} ref={showNewest} className="scroll-x" role="img" tabIndex={0} aria-label={`Lời 5 phiên của từng tín hiệu ${name}; số liệu nằm ở bảng bên dưới`}>
        <div className="lanes" style={{ minWidth: rows.length * LANE, gridTemplateColumns: `repeat(${rows.length}, minmax(${LANE}px, 60px))` }}>
          {marks.map((value) => <i key={value} className={value ? undefined : "zero"} style={{ top: at(value) }} />)}
          {rows.map((row, index) => {
            const value = returns[index], outcome = outcomeOf(row[target]), strong = row.decision === "STRONG BUY";
            const height = value == null ? 0 : Math.max(1, (Math.abs(value) / limit) * HALF), falls = value != null && value < 0;
            return (
              <div key={row.pred_id} title={`Phiên ${fullDate(row.signal_date)}, ${row.decision}, ${outcome.name}. Lời 5 phiên ${percent(value)}, MFE ${percent(toNumber(row.mfe_pct))}, MAE ${percent(toNumber(row.mae_pct))}`}>
                <span className="lane" style={{ height: 2 * middle }}>
                  {value == null ? null : <i className={fillOf(row[target])} style={{ top: falls ? middle : middle - height, height }} />}
                  <b className={signTone(value)} style={{ top: falls ? middle + height : middle - height - LABEL }}>{value == null ? "chờ" : signed(value, 1)}</b>
                </span>
                {strong ? <b>{dayMonth(row.signal_date)}</b> : <span>{dayMonth(row.signal_date)}</span>}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
