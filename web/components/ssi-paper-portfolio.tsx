import { MissingDataValue } from "@/components/missing-data";
import type { ICPaperPortfolioReport, ICPaperPortfolioRow } from "@/lib/data-source/ic";
import { versionLabel } from "@/lib/scoring-versions";

// ADR-032: every number here comes from the SSI Python pipeline (ic.json
// "paper_portfolio"); this component only lays them out and computes nothing.

const BASKET_LABEL: Record<string, string> = {
  buy: "Rổ BUY",
  top_quintile: "20% điểm cao nhất",
};

function pct(value: number | null, digits = 2): string {
  if (value == null) return "—";
  const text = value.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return `${value > 0 ? "+" : ""}${text}%`;
}

function plain(value: number | null, digits = 2): string {
  return value == null ? "—" : value.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function tone(value: number | null): string {
  if (value == null || value === 0) return "";
  return value > 0 ? "text-emerald-700 dark:text-emerald-300" : "text-rose-700 dark:text-rose-300";
}

function shortDate(value: string | null): string {
  const match = value ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(value) : null;
  return match ? `${match[3]}/${match[2]}` : value ?? "—";
}

function Sample({ row }: { row: ICPaperPortfolioRow }) {
  const label = `${row.independent_windows}/${row.min_independent_windows}`;
  if (row.status === "ok") return <span className="tabular">{label} · đủ</span>;
  return (
    <MissingDataValue
      label={`Chưa đủ ${label}`}
      title={`${row.days} ngày có kết quả D+${row.horizon} ≈ ${row.independent_windows} khoảng ${row.horizon} phiên không chồng nhau; cần ít nhất ${row.min_independent_windows} khoảng mới đáng tin.`}
    />
  );
}

export function SsiPaperPortfolio({ report }: { report: ICPaperPortfolioReport | undefined }) {
  if (!report) {
    return (
      <section className="card mt-4 p-3 sm:p-4">
        <h2 className="text-sm font-semibold">Sổ danh mục giấy: làm theo khuyến nghị có thắng thị trường sau phí?</h2>
        <p className="mt-2 text-xs text-[var(--color-muted)]">Bảng này xuất hiện sau lượt chạy SSI kế tiếp.</p>
      </section>
    );
  }
  const versions = [...new Set(report.rows.map((row) => row.version))];
  const costs = report.costs;
  const first = report.rows.map((row) => row.first_signal_date).filter((value): value is string => !!value).sort()[0] ?? null;
  return (
    <section className="card mt-4 p-3 sm:p-4">
      <h2 className="text-sm font-semibold">Sổ danh mục giấy: làm theo khuyến nghị có thắng thị trường sau phí? (ADR-032)</h2>
      <p className="mt-1 text-xs leading-relaxed text-[var(--color-muted)]">
        Mỗi phiên mua đều tiền vào các mã trong rổ, giữ đúng D+N phiên rồi bán, so với mua đều tất cả mã được chấm điểm hôm đó.
        Phí mỗi lần mua rồi bán: {plain(costs.broker_fee_per_side_pct)}% phí môi giới mỗi chiều + {plain(costs.sell_tax_pct, 1)}% thuế bán
        = <b>{plain(costs.round_trip_pct)}%</b>, chỉ tính trên phần mã phải đổi so với rổ cũ.
        <b> Lời ròng</b> = lời của rổ − lời trung bình toàn bộ mã − phí. Dương là thắng thị trường sau phí.
      </p>
      <div className="table-scroll mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]">
        <table className="w-full min-w-[700px] text-xs">
          <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]">
            <tr>
              <th className="px-3 py-2 text-left">Rổ</th>
              <th className="px-3 py-2 text-center">Giữ</th>
              <th className="px-3 py-2 text-center">Lời ròng</th>
              <th className="px-3 py-2 text-center" title="Lời của rổ trừ lời trung bình toàn bộ mã, chưa trừ phí">Lời gộp</th>
              <th className="px-3 py-2 text-center" title="Phí trung bình mỗi phiên, theo phần mã phải đổi">Phí</th>
              <th className="px-3 py-2 text-center" title="Độ tin cậy đã trừ phần các phiên chồng lên nhau (Newey–West). |t| ≥ 2 mới đáng chú ý, ≥ 3 khi thử nhiều cách cùng lúc">t</th>
              <th className="px-3 py-2 text-center" title="Tỷ lệ phiên có lời ròng dương">Phiên thắng</th>
              <th className="px-3 py-2 text-center" title="Số mã trung bình trong rổ mỗi phiên">Số mã</th>
              <th className="px-3 py-2 text-center" title="Số khoảng N phiên không chồng nhau / mức tối thiểu">Mẫu</th>
            </tr>
          </thead>
          <tbody>
            {versions.flatMap((version) => [
              <tr key={version} className="border-t border-[var(--color-border)] bg-black/[0.02] dark:bg-white/[0.02]">
                <th colSpan={9} scope="colgroup" className="px-3 py-1.5 text-left font-semibold">{versionLabel(version)}</th>
              </tr>,
              ...report.rows.filter((row) => row.version === version).map((row) => (
              <tr key={`${version}|${row.basket}|${row.horizon}`} className={`border-t border-[var(--color-border)] ${row.status === "ok" ? "" : "opacity-80"}`}>
                <td className="whitespace-nowrap px-3 py-2">{BASKET_LABEL[row.basket] ?? row.basket}</td>
                <td className="px-3 py-2 text-center tabular">D+{row.horizon}</td>
                {row.days === 0 ? (
                  <td colSpan={7} className="px-3 py-2 text-center"><MissingDataValue label="Chưa có phiên đủ kết quả" /></td>
                ) : (
                  <>
                    <td className={`px-3 py-2 text-center tabular font-semibold ${tone(row.net_excess_pct)}`}>{pct(row.net_excess_pct)}</td>
                    <td className={`px-3 py-2 text-center tabular ${tone(row.gross_excess_pct)}`}>{pct(row.gross_excess_pct)}</td>
                    <td className="px-3 py-2 text-center tabular">{pct(row.cost_pct == null ? null : -row.cost_pct)}</td>
                    <td className="px-3 py-2 text-center tabular">{plain(row.net_t_newey_west, 1)}</td>
                    <td className="px-3 py-2 text-center tabular">{row.hit_rate_net == null ? "—" : `${Math.round(row.hit_rate_net * 100)}%`}</td>
                    <td className="px-3 py-2 text-center tabular">{plain(row.avg_basket_size, 0)}</td>
                    <td className="whitespace-nowrap px-3 py-2 text-center text-[11px]"><Sample row={row} /></td>
                  </>
                )}
              </tr>
              )),
            ])}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-[var(--color-muted)]">
        “Chưa đủ” nghĩa là số liệu chỉ để theo dõi, chưa đủ để kết luận: cần ít nhất {report.min_independent_windows} khoảng D+N không chồng nhau
        (D+5 cần khoảng {report.min_independent_windows * 5} phiên). Những phiên đầu tiên tính phí mua toàn bộ rổ, nên phí lúc đầu cao hơn về sau.
        “20% điểm cao nhất” chỉ để so sánh cách chọn theo thứ hạng điểm, không phải khuyến nghị.
        {first ? <> Dữ liệu từ {shortDate(first)}.</> : null}
      </p>
    </section>
  );
}
