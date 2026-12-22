import { MissingDataValue } from "@/components/missing-data";
import type { SsiIcCohortReport, SsiIcCohortRow } from "@/lib/ssi-independent";

// The numbers come from the Python pipeline (scripts/ic_cohorts.py); this
// component only lays them out. Cohort values that the pipeline adds later
// (a new definition version, a new regime method) show under their raw name.
const DIMENSION_LABELS: Record<string, string> = {
  all: "Tất cả",
  signal_definition_version: "Định nghĩa tín hiệu",
  regime_method: "Cách tính regime",
  depth_tape_quality: "Băng giao dịch",
};

const FACTOR_LABELS: Record<string, string> = {
  score_trade: "Điểm trade",
  insider: "Insider",
  depth_wall: "Tường thanh khoản",
};

const COHORT_LABELS: Record<string, Record<string, string>> = {
  all: { all: "Mọi dự báo" },
  signal_definition_version: { undeclared: "Chưa khai báo (định nghĩa cũ)" },
  regime_method: {
    undeclared: "Chưa khai báo (định nghĩa cũ)",
    live_index_op2: "VNINDEX trong phiên so với đóng cửa hôm trước",
    prior_close_only: "Chỉ dùng giá đóng cửa hôm trước",
  },
  depth_tape_quality: {
    undeclared: "Không chấm từ băng",
    complete: "Băng đủ phiên",
    partial: "Băng thiếu một phần (đã đếm phần thiếu)",
  },
};

// Which indicator each cohort answers for: the composite score for every
// cohort, plus the signal whose definition the cohort is about.
const FACTORS_BY_DIMENSION: Record<string, string[]> = {
  all: ["score_trade"],
  signal_definition_version: ["score_trade", "insider", "depth_wall"],
  regime_method: ["score_trade"],
  depth_tape_quality: ["depth_wall"],
};

function shortDate(value: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  return match ? `${match[3]}/${match[2]}` : value;
}

function cohortLabel(dimension: string, cohort: string): string {
  return COHORT_LABELS[dimension]?.[cohort] ?? cohort;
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
  const groups = report.dimensions.flatMap((dimension) => {
    const cohorts = [...new Set(report.rows.filter((row) => row.dimension === dimension).map((row) => row.cohort))];
    return cohorts.flatMap((cohort) => (FACTORS_BY_DIMENSION[dimension] ?? ["score_trade"])
      .filter((factor) => report.factors.includes(factor))
      .map((factor) => ({ dimension, cohort, factor })));
  });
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
                  <td className="whitespace-nowrap px-3 py-2">{FACTOR_LABELS[factor] ?? factor}</td>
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
