"use client";

import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "./icons";
import { LightMark } from "./light-mark";
import { sideOf } from "./scales";
import { decisionClass, Score, Verdict } from "./signal-cells";
import { SignalDetail } from "./signal-detail";
import { VersionSelect, type VersionOption } from "./status-bar";
import { decimal, percent, searchable, signTone, versionNumber } from "./text";
import { buyVotes, CALL_FILTERS, isThin, sortToday, TODAY_SORTS, type CallFilter, type TodayRow, type TodaySort } from "./today-rows";

const PHONE = "(max-width: 820px)";
const THIN = 10;

/** Bảng Hôm nay của công thức v5: mỗi mã một dòng, bản đang xem đứng giữa bảng, các bản khác bên phải để so. */
export function TodayDesk({ rows, names, version, views }: {
  rows: TodayRow[];
  /** Tên ngắn của các bản, cùng thứ tự với `calls`; bản đang xem đứng đầu. */
  names: string[];
  version: string;
  /** Các cách xem khác của trang này. */
  views: VersionOption[];
}) {
  const [filter, setFilter] = useState<CallFilter>("both");
  const [sort, setSort] = useState<TodaySort>("score");
  const [query, setQuery] = useState("");
  const [hideThin, setHideThin] = useState(false);
  const [least, setLeast] = useState(String(THIN));
  const [symbol, setSymbol] = useState<string | null>(null);

  const words = useDeferredValue(searchable(query));
  const limit = least.trim() !== "" && Number(least) >= 0 ? Number(least) : THIN;
  const kept = useMemo(() => sortToday(rows.filter((row) =>
    (!words || searchable(`${row.symbol} ${row.company ?? ""}`).includes(words)) && !(hideThin && isThin(row, limit))), sort),
  [rows, words, hideThin, limit, sort]);
  const counts = CALL_FILTERS.map(({ key, name, match }) => ({ key, name, rows: kept.filter((row) => match(row.calls[0]?.decision)) }));
  const shown = counts.find(({ key }) => key === filter)?.rows ?? kept;
  const marks = useMemo(() => rows.flatMap(({ calls: [call] }) => (call?.score == null ? [] : [{ score: call.score, side: sideOf(call.decision) }])), [rows]);

  const open = rows.find((row) => row.symbol === symbol);
  const drawer = useRef<HTMLElement>(null), table = useRef<HTMLTableElement>(null);
  // Trên điện thoại ngăn chi tiết nằm trên bảng: mở thì đưa người xem tới đó, đóng thì về lại đúng dòng.
  useEffect(() => {
    if (symbol && window.matchMedia(PHONE).matches) drawer.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [symbol]);
  const close = () => {
    const button = table.current?.querySelector<HTMLElement>("[aria-expanded='true']");
    setSymbol(null);
    button?.focus({ preventScroll: true });
    if (window.matchMedia(PHONE).matches) window.setTimeout(() => button?.scrollIntoView({ block: "center" }), 0);
  };

  const [own, ...others] = names;
  return (
    <>
      <div className="filters">
        <div className="seg" role="group" aria-label="Lọc theo khuyến nghị">
          {counts.map(({ key, name, rows: matched }) => (
            <button key={key} type="button" aria-pressed={key === filter} onClick={() => setFilter(key)}>{name} <span className="count">{matched.length}</span></button>
          ))}
        </div>
        <VersionSelect name="Lọc và sắp xếp theo bản nào" route="/ssi/today" version={version} versions={views} />
        <label className="sr" htmlFor="desk-sort">Xếp theo</label>
        <select id="desk-sort" className="field" value={sort} onChange={({ target }) => setSort(target.value as TodaySort)}>
          {TODAY_SORTS.map(({ key, name }) => <option key={key} value={key}>{name}</option>)}
        </select>
        <label className="sr" htmlFor="desk-find">Tìm mã</label>
        <input id="desk-find" className="field find" type="search" placeholder="Tìm mã" autoComplete="off" value={query} onChange={({ target }) => setQuery(target.value)} />
        <div className="limit">
          <label><input type="checkbox" checked={hideThin} onChange={({ target }) => setHideThin(target.checked)} />Ẩn thanh khoản dưới</label>
          <input className="field" type="number" min={0} step={0.5} aria-label="Mức thanh khoản tối thiểu, tỷ đồng một phiên" value={least} onChange={({ target }) => setLeast(target.value)} />
          tỷ/phiên
        </div>
      </div>
      <div className={`split${open ? " open" : ""}`}>
        <div>
          <table ref={table} className="sheet today">
            <thead>
              <tr>
                <th scope="col" style={{ width: "5%" }}>Mã</th>
                <th scope="col" className="co" style={{ width: "17%" }}>Công ty</th>
                <th scope="col" className="num" style={{ width: "6%" }}>Giá</th>
                <th scope="col" className="num" style={{ width: "6%" }}>1 ngày</th>
                <th scope="col" className="num extra" style={{ width: "8%" }}>Tỷ/phiên</th>
                <th scope="col" className="own" style={{ width: "9%" }}>{own}</th>
                <th scope="col" className="own num" style={{ width: "13%" }}>Điểm</th>
                <th scope="col" className="own mark">Nhịp</th>
                <th scope="col" className="own mark">TD</th>
                <th scope="col" className="num extra" style={{ width: "8%" }}>Báo mua</th>
                {others.map((name) => <th key={name} scope="col" className="num" style={{ width: "7%" }}>{versionNumber(name)}</th>)}
              </tr>
            </thead>
            <tbody>{shown.map((row) => <Row key={row.symbol} row={row} names={names} on={row === open} onToggle={() => setSymbol(row === open ? null : row.symbol)} />)}</tbody>
          </table>
          {shown.length ? null : <p className="blank">Không có mã khớp với bộ lọc.</p>}
          <p className="legend">
            Nhịp là nhịp trong phiên, TD là tự doanh: tam giác lên là bên mua mạnh hơn, xuống là bên bán, gạch là cân bằng.
            {others.length ? ` Ô vuông: bản nào báo mua, theo thứ tự ${names.map(versionNumber).join(", ")}. Cột ${others.map(versionNumber).join(", ")}: số xanh đậm là STRONG BUY, xanh là BUY, xám là NEUTRAL, đỏ là SELL, đỏ đậm là STRONG SELL.` : ""}
          </p>
        </div>
        {open ? (
          <aside ref={drawer} className="drawer" aria-label={`Chi tiết ${open.symbol}`}>
            <div className="drawer-head">
              <h2>{open.symbol}{open.company ? <span>{open.company}</span> : null}</h2>
              <button type="button" className="iconbtn" aria-label="Đóng chi tiết" onClick={close}><Icon name="close" /></button>
            </div>
            {open.detail ? (
              <SignalDetail key={open.symbol} symbol={open.symbol} decision={open.calls[0]?.decision ?? null} score={open.calls[0]?.score ?? null} marks={marks} row={open.detail} />
            ) : <p className="plan soft">{own} chưa chấm mã này ở lượt gần nhất.</p>}
          </aside>
        ) : null}
      </div>
    </>
  );
}

function Row({ row, names, on, onToggle }: { row: TodayRow; names: string[]; on: boolean; onToggle: () => void }) {
  const [own, ...others] = row.calls, votes = buyVotes(row);
  return (
    <tr className={on ? "on" : undefined} onClick={onToggle}>
      <th scope="row"><button type="button" aria-expanded={on}>{row.symbol}</button></th>
      <td className="co" title={row.company ?? undefined}>{row.company}</td>
      <td className="num price">{decimal(row.price)}</td>
      <td className={`num change ${signTone(row.changePct)}`}>{percent(row.changePct)}</td>
      <td className="num extra">{decimal(row.traded, 1)}</td>
      <td className="own call-cell"><Verdict decision={own?.decision ?? null} /></td>
      <td className="own num score"><Score value={own?.score ?? null} /></td>
      <td className="own mark"><LightMark name="session_light" value={row.detail?.session_light} /></td>
      <td className="own mark"><LightMark name="proprietary_light" value={row.detail?.proprietary_light} /></td>
      <td className="num extra">
        <span className="votes" role="img" aria-label={`${votes} trong ${names.length} bản báo mua`}>
          {row.calls.map((call, index) => <i key={names[index]} className={sideOf(call?.decision)} />)}
        </span>
      </td>
      {others.map((call, index) => (
        <td key={names[index + 1]} className="num other" data-name={versionNumber(names[index + 1])}>
          {call?.decision ? <span className={`verdict ${decisionClass(call.decision)}`} title={call.decision}>{decimal(call.score)}<span className="sr"> {call.decision}</span></span> : <span className="flat">—</span>}
        </td>
      ))}
    </tr>
  );
}
