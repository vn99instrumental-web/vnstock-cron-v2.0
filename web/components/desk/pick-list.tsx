"use client";

import { useState } from "react";
import type { BuySignal, RobustnessRow } from "@/components/buy-board";
import type { BuyBreakdown } from "@/lib/display-fields";
import { buyPlan } from "@/lib/interpret";
import { Icon } from "./icons";
import { LightMark } from "./light-mark";
import { decimal, percent, searchable, signed, signTone, toNumber } from "./text";

/** Một mã của danh sách Mua, kèm độ bền tín hiệu. */
export interface Pick { signal: BuySignal; row: BuyBreakdown; robustness?: RobustnessRow }

/** Dưới mức này (tỷ đồng một phiên) là thanh khoản mỏng. */
const THIN = 10;
const VERY_THIN = 3;

export const industryOf = ({ row }: Pick) => String(row.industry ?? "Khác");
export const tradedOf = ({ row }: Pick) => toNumber(row.adtv_bil);
/** "mỏng", "rất mỏng", hoặc rỗng khi đủ thanh khoản hay chưa có số. */
export function thinText(traded: number | null): string {
  return traded == null || traded >= THIN ? "" : traded < VERY_THIN ? "rất mỏng" : "mỏng";
}

/** Số phiên giữ BUY trên số phiên có tín hiệu gần đây. */
export function heldOf({ robustness }: Pick): { days: number; of: number } | null {
  const of = Number(robustness?.total_days_15d) || 0;
  return of ? { days: Number(robustness?.buy_days_15d) || 0, of } : null;
}

const billions = (value: unknown) => {
  const amount = toNumber(value);
  return amount == null ? null : amount / 1e9;
};
const short = (value: number | null) => signed(value, value != null && Math.abs(value) >= 100 ? 0 : 1);
const foreign = ({ row }: Pick) => billions(row.ff_intra_net ?? row.foreign_net_1d);

/** Cách sắp danh sách. `head` và `show`: cột thứ ba hiện đúng con số đang dùng để sắp; không có thì cột đó là điểm. */
interface Sort { key: string; name: string; value: (pick: Pick) => number | null; rising?: boolean; head?: string; show?: (pick: Pick) => string }

const SORTS: Sort[] = [
  { key: "score", name: "Điểm cao", value: ({ signal }) => toNumber(signal.score_trade) },
  {
    key: "held", name: "Bền tín hiệu", head: "Bền",
    value: ({ robustness }) => (robustness ? (Number(robustness.buy_days_15d) || 0) * 10 + (Number(robustness.buy_snaps_today) || 0) : null),
    show: (pick) => { const held = heldOf(pick); return held ? `${held.days}/${held.of}` : "—"; },
  },
  { key: "traded", name: "Thanh khoản", head: "Tỷ", value: tradedOf, show: (pick) => { const traded = tradedOf(pick); return decimal(traded, traded != null && traded >= 1000 ? 0 : 1); } },
  { key: "rise", name: "Tăng nhiều", value: ({ signal }) => signal.changePct ?? null },
  { key: "fall", name: "Giảm nhiều", value: ({ signal }) => signal.changePct ?? null, rising: true },
  { key: "foreign-buy", name: "Khối ngoại mua", head: "KN, tỷ", value: foreign, show: (pick) => short(foreign(pick)) },
  { key: "foreign-sell", name: "Khối ngoại bán", head: "KN, tỷ", value: foreign, rising: true, show: (pick) => short(foreign(pick)) },
  { key: "session", name: "Nhịp thuận", value: ({ row }) => toNumber(row.trade_session_norm) },
  { key: "proprietary", name: "Tự doanh mua", head: "TD, tỷ", value: ({ row }) => toNumber(row.proprietary_net_5d), show: ({ row }) => short(billions(row.proprietary_net_5d)) },
  { key: "insider", name: "Nội bộ mua", head: "Nội bộ", value: ({ row }) => insiderNet(row), show: ({ row }) => signed(insiderNet(row), 0) },
  { key: "rebound", name: "Rơi sâu", head: "Rơi sâu", value: ({ row }) => toNumber(row.trade_rebound_norm), show: ({ row }) => signed(toNumber(row.points_rebound), 1) },
  { key: "quality", name: "Chất lượng", head: "C.lượng", value: ({ row }) => toNumber(row.quality_peer_rank), show: ({ row }) => signed(toNumber(row.points_quality), 1) },
  { key: "pe", name: "P/E thấp", head: "P/E", value: ({ row }) => positive(row.pe_ttm), rising: true, show: ({ row }) => decimal(toNumber(row.pe_ttm), 1) },
  { key: "calm", name: "Biến động thấp", head: "B.động", value: ({ row }) => toNumber(row.idio_vol_60), rising: true, show: ({ row }) => decimal(toNumber(row.idio_vol_60), 2) },
  { key: "quiet", name: "Khối lượng co", head: "KL co", value: ({ row }) => toNumber(row.volume_ratio_20_120), rising: true, show: ({ row }) => decimal(toNumber(row.volume_ratio_20_120), 2) },
  {
    key: "profit", name: "Lợi nhuận tăng", head: "LN, %", value: ({ row }) => toNumber(row.growth_profit_yoy),
    show: ({ row }) => { const growth = toNumber(row.growth_profit_yoy); return signed(growth == null ? null : growth * 100, 0); },
  },
];

/** Số lần nội bộ mua trừ số lần bán trong khung ngày pipeline đếm. */
function insiderNet(row: BuyBreakdown): number | null {
  const bought = toNumber(row.insider_90d_buy_count), sold = toNumber(row.insider_90d_sell_count);
  return bought == null || sold == null ? null : bought - sold;
}

/** P/E chỉ xếp hạng được khi công ty có lãi. */
function positive(value: unknown): number | null {
  const number = toNumber(value);
  return number != null && number > 0 ? number : null;
}

/** Sắp theo `sort`, mã thiếu số xuống cuối; bằng nhau thì giữ thứ tự theo điểm. */
function sorted(picks: readonly Pick[], sort: Sort): Pick[] {
  return picks.map((pick) => ({ pick, value: sort.value(pick) }))
    .sort((a, b) => (a.value == null || b.value == null ? Number(a.value == null) - Number(b.value == null) : (a.value - b.value) * (sort.rising ? 1 : -1)))
    .map(({ pick }) => pick);
}

function grouped(picks: readonly Pick[], nameOf: (pick: Pick) => string): [string, Pick[]][] {
  const groups = new Map<string, Pick[]>();
  for (const pick of picks) {
    const name = nameOf(pick), group = groups.get(name);
    if (group) group.push(pick); else groups.set(name, [pick]);
  }
  return [...groups];
}

export type IndustryIC = Record<string, { ic: number | null; n: number }>;

/** Danh sách mã BUY bên trái: tìm, sắp, lọc, và chọn mã để xem. `picks` đã xếp theo điểm giảm dần. */
export function PickList({ picks, industryIC, selected, onSelect, onHide }: {
  picks: readonly Pick[];
  industryIC: IndustryIC;
  selected: string;
  onSelect: (symbol: string) => void;
  onHide: () => void;
}) {
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState(SORTS[0].key);
  const [open, setOpen] = useState(false);
  const [industry, setIndustry] = useState("");
  const [byIndustry, setByIndustry] = useState(false);
  const [hideThin, setHideThin] = useState(false);

  const sort = SORTS.find(({ key }) => key === sortKey) ?? SORTS[0];
  const words = searchable(query);
  const shown = sorted(picks, sort).filter((pick) =>
    (!words || searchable(`${pick.signal.symbol} ${pick.signal.companyName ?? ""}`).includes(words))
    && (!industry || industryOf(pick) === industry)
    && (!hideThin || !thinText(tradedOf(pick))));
  const industries = grouped(picks, industryOf).sort((a, b) => b[1].length - a[1].length);
  const byDecision = !byIndustry && sort === SORTS[0];
  const groups = byIndustry
    ? grouped(shown, industryOf).sort((a, b) => b[1].length - a[1].length)
    : grouped(shown, ({ signal }) => (byDecision ? signal.decision ?? "BUY" : "BUY và STRONG BUY"));
  const best = Math.max(1, ...picks.map(({ signal }) => signal.score_trade ?? 0));
  const filtering = !!industry || hideThin || byIndustry;

  return (
    <section className="picks" aria-label="Danh sách mã mua">
      <div onKeyDown={({ key }) => { if (key === "Escape") setOpen(false); }}
        onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}>
        <div className="picks-tools">
          <label className="sr" htmlFor="desk-find">Tìm mã</label>
          <input id="desk-find" className="field" type="search" placeholder="Tìm mã" autoComplete="off" value={query} onChange={({ target }) => setQuery(target.value)} />
          <label className="sr" htmlFor="desk-sort">Xếp theo</label>
          <select id="desk-sort" className="field" value={sortKey} onChange={({ target }) => setSortKey(target.value)}>
            {SORTS.map(({ key, name }) => <option key={key} value={key}>{name}</option>)}
          </select>
          <button type="button" className={`iconbtn${filtering ? " on" : ""}`} aria-label={filtering ? "Lọc danh sách, đang lọc" : "Lọc danh sách"} aria-expanded={open} onClick={() => setOpen(!open)}><Icon name="filter" /></button>
          <button type="button" className="iconbtn wide-only" aria-label="Ẩn danh sách để chart rộng hơn" title="Ẩn danh sách" onClick={onHide}><Icon name="hide" /></button>
        </div>
        {open ? (
          <div className="options" tabIndex={-1}>
            <label className="field-label">Ngành
              <select className="field" value={industry} onChange={({ target }) => setIndustry(target.value)}>
                <option value="">Tất cả ngành ({picks.length})</option>
                {industries.map(([name, members]) => <option key={name} value={name}>{name} ({members.length})</option>)}
              </select>
            </label>
            <label><input type="checkbox" checked={byIndustry} onChange={({ target }) => setByIndustry(target.checked)} />Nhóm theo ngành (kèm IC ngành)</label>
            <label><input type="checkbox" checked={hideThin} onChange={({ target }) => setHideThin(target.checked)} />Ẩn mã thanh khoản dưới {THIN} tỷ/phiên</label>
          </div>
        ) : null}
      </div>

      <div className="picks-head" aria-hidden="true">
        <span>Mã</span><span /><span className="num">{sort.head ?? "Điểm"}</span><span className="num">Giá</span><span className="num">1 ngày</span><span>Nhịp</span><span>TD</span>
      </div>
      {groups.map(([name, members]) => (
        <div key={name}>
          <h2 className="picks-group">{name} <span>{members.length} mã</span>{byIndustry ? <IndustryQuality row={industryIC[name]} /> : null}</h2>
          {members.map((pick) => (
            <PickRow key={pick.signal.symbol} pick={pick} best={best} on={pick.signal.symbol === selected} onSelect={onSelect}
              figure={sort.show ? sort.show(pick) : decimal(pick.signal.score_trade)} strongNote={!byDecision} />
          ))}
        </div>
      ))}
      {shown.length ? null : <p className="picks-none">Không có mã khớp với phần đang tìm hoặc đang lọc.</p>}
      <p className="picks-key">Nhịp là nhịp trong phiên, TD là tự doanh. Tam giác lên: bên mua mạnh hơn. Xuống: bên bán. Gạch: cân bằng.</p>
    </section>
  );
}

function PickRow({ pick, best, figure, on, strongNote, onSelect }: {
  pick: Pick; best: number; figure: string; on: boolean; strongNote: boolean; onSelect: (symbol: string) => void;
}) {
  const { signal, row } = pick, { symbol, companyName, changePct } = signal;
  const plan = buyPlan(row), traded = tradedOf(pick), thin = thinText(traded);
  const notes = [strongNote && signal.decision === "STRONG BUY" ? "STRONG BUY" : "", thin && `thanh khoản ${thin}, ${decimal(traded, 1)} tỷ`].filter(Boolean).join(", ");
  return (
    <button type="button" className="pick" aria-pressed={on} title={companyName ?? undefined} onClick={() => onSelect(symbol)}>
      <b>{symbol}</b>
      <span className="score-bar"><span style={{ width: `${Math.max(0, ((signal.score_trade ?? 0) / best) * 100)}%` }} /></span>
      <span className="num">{figure}</span>
      <span className="num">{decimal(toNumber(row.price))}</span>
      <span className={`num ${signTone(changePct)}`}>{percent(changePct)}</span>
      <LightMark name="session_light" value={row.session_light} />
      <LightMark name="proprietary_light" value={row.proprietary_light} />
      {plan?.wait || notes ? (
        <span className="pick-note">{plan?.wait ? <span className="order" title={plan.reason}>đặt mua {decimal(plan.levels[0].price)}</span> : null}{plan?.wait && notes ? ", " : ""}{notes}</span>
      ) : null}
    </button>
  );
}

/** IC giữa điểm và lợi nhuận 5 phiên của riêng ngành này. */
function IndustryQuality({ row }: { row?: { ic: number | null; n: number } }) {
  if (row?.ic == null) return null;
  const meaning = row.ic > 0.05 ? "điểm đáng tin ở ngành này" : row.ic < -0.05 ? "điểm đang ngược ở ngành này" : "trung tính";
  return <span className="push" title={`IC giữa điểm và lợi nhuận 5 phiên của ngành là ${signed(row.ic, 3)} (Spearman gộp, n=${row.n}): ${meaning}`}>IC {signed(row.ic)}</span>;
}
