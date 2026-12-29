import { MissingDataValue } from "@/components/missing-data";
import { COHORT_FACTOR_LABELS, cohortGroups, cohortLabel, DIMENSION_LABELS } from "@/lib/ic-read";
import type { SsiIcCohortReport, SsiIcCohortRow } from "@/lib/ssi-independent";

// The numbers come from the Python pipeline (scripts/ic_cohorts.py); this
// component only lays them out. Labels live in lib/ic-read.ts.

function shortDate(value: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  return match ? `${match[3]}/${match[2]}` : value;
}

function IcCell({ row, minDays }: { row: SsiIcCohortRow | undefined; minDays: number }) {
  if (!row) return <MissingDataValue />;
  if (row.ic == null) {
    return (
      <MissingDataValue
        label={`Chưa đủ ${row.days}/${minDays} ngày`}
        title={`Mới có ${row.days} ngày đã có kết quả; cần ít nhất ${minDays} ngày, mỗi ngày ≥ 5 mã.`}
      />
    );
  }
  const tone = row.ic > 0 ? "text-emerald-700 dark:text-emerald-300" : row.ic < 0 ? "text-rose-700 dark:text-rose-300" : "";
  return (
    <span className={`tabular font-semibold ${tone}`} title={`${row.days} ngày · ${row.n.toLocaleString("vi-VN")} quan sát`}>
      {row.ic.toLocaleString("vi-VN", { minimumFractionDigits: 3, maximumFractionDigits: 3 })}
      <span className="ml-1 text-[10px] font-normal text-[var(--color-muted)]">{row.days}n</span>
    </span>
  );
}

export function SsiIcCohorts({ report }: { report: SsiIcCohortReport | undefined }) {
  if (!report) {
    return (
      <section className="card mt-4 p-3 sm:p-4">
        <h2 className="text-sm font-semibold">IC theo nhóm định nghĩa</h2>
        <p className="mt-2 text-xs text-[var(--color-muted)]">
          Bảng này xuất hiện sau lượt chạy SSI kế tiếp.
        </p>
      </section>
    );
  }
  const index = new Map(report.rows.map((row) => [`${row.dimension}|${row.cohort}|${row.factor}|${row.horizon}`, row]));
  const groups = cohortGroups(report);
  return (
    <section className="card mt-4 p-3 sm:p-4">
      <h2 className="text-sm font-semibold">IC theo nhóm định nghĩa</h2>
      <p className="mt-1 text-xs leading-relaxed text-[var(--color-muted)]">
        Tương quan hạng Spearman giữa điểm lúc phát tín hiệu và lợi nhuận D+N, tính trong từng ngày rồi lấy trung bình.
        Mỗi mã mỗi ngày chỉ lấy lượt cuối. Một nhóm cần ít nhất {report.min_days} ngày đã có kết quả mới hiện số.
        Định nghĩa đổi mà không đổi version điểm, nên tách nhóm để không trộn hai cách tính.
      </p>
      <div className="table-scroll mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]">
        <table className="w-full min-w-[720px] text-xs">
          <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]">
            <tr>
              <th className="min-w-[190px] px-3 py-2 text-left">Nhóm</th>
              <th className="px-3 py-2 text-left">Chỉ báo</th>
              <th className="px-3 py-2 text-left">Phiên tín hiệu</th>
              {report.horizons.map((horizon) => (
                <th key={horizon} className="px-3 py-2 text-center">D+{horizon}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {groups.map(({ dimension, cohort, factor }) => {
              const first = index.get(`${dimension}|${cohort}|${factor}|${report.horizons[0]}`);
              return (
                <tr key={`${dimension}|${cohort}|${factor}`} className="border-t border-[var(--color-border)]">
                  <td className="px-3 py-2">
                    <span className="block text-[10px] uppercase tracking-wide text-[var(--color-muted)]">{DIMENSION_LABELS[dimension] ?? dimension}</span>
                    <span className="font-medium" title={cohort}>{cohortLabel(dimension, cohort)}</span>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2">{COHORT_FACTOR_LABELS[factor] ?? factor}</td>
                  <td
                    className="tabular whitespace-nowrap px-3 py-2 text-[var(--color-muted)]"
                    title={first ? `${first.first_signal_date} → ${first.last_signal_date}` : undefined}
                  >
                    {first ? `${shortDate(first.first_signal_date)} → ${shortDate(first.last_signal_date)} · ${first.signal_dates} phiên` : "—"}
                  </td>
                  {report.horizons.map((horizon) => (
                    <td key={horizon} className="px-3 py-2 text-center">
                      <IcCell row={index.get(`${dimension}|${cohort}|${factor}|${horizon}`)} minDays={report.min_days} />
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11px] text-[var(--color-muted)]">
        Số nhỏ cạnh IC là số ngày đã có kết quả. Xanh: điểm cao đi kèm lợi nhuận cao; đỏ: ngược lại.
      </p>
    </section>
  );
}
