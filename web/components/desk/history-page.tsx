import Link from "next/link";
import type { SignalRow } from "@/components/signals-table";
import { getCompanyName } from "@/lib/company-names";
import { historyHref, historySessions, type HistoryQuery } from "@/lib/history-query";
import { DeskShell } from "./desk-shell";
import { HistoryFilters } from "./history-filters";
import { TabBusy } from "./shell-controls";
import { marketText, qualityText, Score, Verdict } from "./signal-cells";
import { StatusBar, VersionSelect, type VersionOption } from "./status-bar";
import { decimal, fullSessionText, percent, signTone, toNumber } from "./text";
import { TrialTag } from "./trial-tag";

const ROUTE = "/ssi/history";
const PAGE_SIZE = 100;
const HORIZONS = [3, 5] as const;

/** Tab Lịch sử của công thức v5. Dữ liệu do `ssi-aligned-dashboard.tsx` đọc, cùng một đường với các bản khác. */
export function HistoryPage({ version, versions, stage, rows, query }: {
  version: string;
  versions: VersionOption[];
  stage?: string;
  /** Mọi tín hiệu của bản này, phiên mới trước. */
  rows: SignalRow[];
  query: HistoryQuery;
}) {
  const label = versions.find((option) => option.version === version)?.label ?? version;
  const { counts, sessions, total, page, totalPages } = historySessions(rows, query, PAGE_SIZE);
  const dates = [...new Set(rows.map((row) => row.signal_date))];
  const done = (days: 3 | 5 | 10) => rows.filter((row) => row.outcome?.[`ret_${days}d`] != null).length;
  const figures = [
    { name: "Tín hiệu", count: rows.length },
    { name: "Phiên", count: dates.length },
    ...([3, 5, 10] as const).map((days) => ({ name: `Đã có kết quả ${days} phiên`, count: done(days) })),
  ];
  const { date, symbol, decision } = query;
  return (
    <DeskShell tab="/history" version={version}>
      <StatusBar title={`Lịch sử tín hiệu, ${label}`} facts={<>{decimal(rows.length, 0)} tín hiệu<span className="wide-only">. Kết quả 3 phiên và 5 phiên hiện ra khi đủ phiên</span></>}
        lead={<><VersionSelect name="Bản chấm điểm" route={ROUTE} version={version} versions={versions} keep={{ date, symbol, decision }} /><TrialTag stage={stage} /></>}>
        <dl className="stats">{figures.map(({ name, count }) => <div key={name}><dt>{name}</dt><dd>{decimal(count, 0)}</dd></div>)}</dl>
        <p>
          Kết quả là phần trăm giá thay đổi từ giá đóng cửa của phiên báo tới 3 hoặc 5 phiên sau. Mức lãi cao nhất và lỗ sâu nhất
          trong lúc giữ nằm ở tab Phân tích, cho tín hiệu mua. Số liệu lấy từ SSI/FHSC và bộ tính riêng, tách khỏi Gen 6.
        </p>
      </StatusBar>
      <HistoryFilters route={ROUTE} version={version} query={query} counts={counts} dates={dates} />
      {sessions.length ? (
        <table className="sheet log">
          <thead>
            <tr>
              <th scope="col" style={{ width: "6%" }}>Mã</th>
              <th scope="col" className="co" style={{ width: "24%" }}>Công ty</th>
              <th scope="col" style={{ width: "12%" }}>Khuyến nghị</th>
              <th scope="col" className="num" style={{ width: "15%" }}>Điểm</th>
              <th scope="col" className="extra market" style={{ width: "11%" }}>Thị trường</th>
              <th scope="col" className="extra" style={{ width: "10%" }}>Chất lượng</th>
              <th scope="col" className="num" style={{ width: "8%" }}>Giá</th>
              {HORIZONS.map((days) => <th key={days} scope="col" className="num" style={{ width: "7%" }}>{days} phiên</th>)}
            </tr>
          </thead>
          {sessions.map((session) => (
            <tbody key={session.date}>
              <tr className="day">
                <th scope="rowgroup" colSpan={7 + HORIZONS.length}>{fullSessionText(session.rows, session.date)} <span className="count">{decimal(session.total, 0)} tín hiệu</span></th>
              </tr>
              {session.rows.map((row) => <Row key={row.id} row={row} />)}
            </tbody>
          ))}
        </table>
      ) : <p className="blank">Không có tín hiệu khớp. Bỏ bớt điều kiện, hoặc kiểm tra lại mã và phiên.</p>}
      {totalPages > 1 ? (
        <nav className="pager" aria-label="Trang">
          <span>Trang {page}/{totalPages}, {decimal(total, 0)} tín hiệu</span>
          {page > 1 ? <Link className="textlink" href={historyHref(ROUTE, version, query, page - 1)}>Trang trước</Link> : null}
          {page < totalPages ? <Link className="textlink" href={historyHref(ROUTE, version, query, page + 1)}>Trang sau</Link> : null}
        </nav>
      ) : null}
    </DeskShell>
  );
}

function Row({ row }: { row: SignalRow }) {
  const company = getCompanyName(row.symbol), id = String(row.breakdown?.pred_id ?? row.id);
  return (
    <tr>
      {/* Mỗi dòng mở một trang đọc sổ tín hiệu của phiên đó: chỉ tải khi bấm. */}
      <th scope="row"><Link prefetch={false} href={`${ROUTE}/${encodeURIComponent(id)}?date=${encodeURIComponent(row.signal_date)}`}>{row.symbol}<TabBusy /></Link></th>
      <td className="co" title={company ?? undefined}>{company}</td>
      <td className="call-cell"><Verdict decision={row.decision} /></td>
      <td className="num score"><Score value={toNumber(row.score_trade)} /></td>
      <td className="extra market soft">{marketText(row.regime) ?? "—"}</td>
      <td className="extra soft">{qualityText(row.breakdown?.confidence) ?? "—"}</td>
      <td className="num price">{decimal(toNumber(row.breakdown?.price))}</td>
      {HORIZONS.map((days) => {
        const change = toNumber(row.outcome?.[`ret_${days}d`]);
        return change == null
          ? <td key={days} className="num extra flat">chờ</td>
          : <td key={days} className={`num result ${signTone(change)}`} data-name={`${days} phiên`}>{percent(change)}</td>;
      })}
    </tr>
  );
}
