import { MissingDataValue } from "@/components/missing-data";
import type { ICShadowReport, ICShadowRow } from "@/lib/data-source/ic";
import { versionLabel } from "@/lib/scoring-versions";

// ADR-030: every number here comes from the SSI Python pipeline (ic.json
// "shadow"); this component only lays them out and never computes an IC.

function fmt(value: number | null, digits = 3): string {
  return value == null ? "—" : value.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function signed(value: number | null, digits = 3): string {
  return value == null ? "—" : `${value > 0 ? "+" : ""}${fmt(value, digits)}`;
}

function tone(value: number | null): string {
  if (value == null || value === 0) return "";
  return value > 0 ? "text-emerald-700 dark:text-emerald-300" : "text-rose-700 dark:text-rose-300";
}

function shortDate(value: string | null): string {
  const match = value ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(value) : null;
  return match ? `${match[3]}/${match[2]}/${match[1]}` : value ?? "—";
}

function Waiting({ row, minDays }: { row: ICShadowRow; minDays: number }) {
  return (
    <MissingDataValue
      label={`Chưa đủ ${row.days}/${minDays} ngày`}
      title={`Mới có ${row.days} ngày đã có kết quả; cần ít nhất ${minDays} ngày, mỗi ngày ≥ 5 mã.`}
    />
  );
}

export function SsiShadowIc({ report }: { report: ICShadowReport | undefined }) {
  if (!report) {
    return (
      <section className="card mt-4 p-3 sm:p-4">
        <h2 className="text-sm font-semibold">Chạy thử: điểm có tính biến động thấp</h2>
        <p className="mt-2 text-xs text-[var(--color-muted)]">Bảng này xuất hiện sau lượt chạy SSI kế tiếp.</p>
      </section>
    );
  }
  const versions = [...new Set(report.rows.map((row) => row.version))];
  const first = report.rows.map((row) => row.first_signal_date).filter((value): value is string => !!value).sort()[0] ?? null;
  const rule = report.promotion;
  const progress = rule.versions.map((version) => report.rows.find((row) => row.version === version && row.horizon === rule.horizon));
  const progressDays = Math.min(...progress.map((row) => row?.days ?? 0));
  const input = Object.keys(report.rows[0]?.inputs ?? {})[0] ?? null;
  const pct = (value: number) => value.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
  return (
    <section className="card mt-4 p-3 sm:p-4">
      <h2 className="text-sm font-semibold">Chạy thử: điểm có tính biến động thấp ({report.adr})</h2>
      <p className="mt-1 text-xs leading-relaxed text-[var(--color-muted)]">
        Biến động riêng là mức dao động mỗi phiên của riêng mã sau khi trừ phần đi theo VNINDEX, tính trên 60 phiên trước hôm nay.
        Mã dao động ≤ {pct(report.low_max_pct)}%/phiên được +{report.points} điểm, &gt; {pct(report.high_min_pct)}% bị −{report.points}, ở giữa 0.
        Điểm thật và khuyến nghị <b>chưa đổi</b>; bảng chỉ so IC của điểm thật và điểm thử trên cùng mã, cùng ngày.
        {first ? <> Bắt đầu ghi từ {shortDate(first)}.</> : null}
      </p>
      <div className="table-scroll mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]">
        <table className="w-full min-w-[720px] text-xs">
          <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]">
            <tr>
              <th className="px-3 py-2 text-left">Version</th>
              <th className="px-3 py-2 text-center">Horizon</th>
              <th className="px-3 py-2 text-center">IC điểm thật</th>
              <th className="px-3 py-2 text-center">IC điểm thử</th>
              <th className="px-3 py-2 text-center">Chênh lệch</th>
              <th className="px-3 py-2 text-center">Ngày thử tốt hơn</th>
              {input ? <th className="px-3 py-2 text-center" title="Âm nghĩa là mã ít biến động tăng tốt hơn">IC biến động riêng</th> : null}
            </tr>
          </thead>
          <tbody>
            {versions.flatMap((version) => report.rows.filter((row) => row.version === version).map((row, index) => (
              <tr key={`${version}|${row.horizon}`} className="border-t border-[var(--color-border)]">
                <td className="whitespace-nowrap px-3 py-2 font-medium">{index === 0 ? versionLabel(version) : ""}</td>
                <td className="px-3 py-2 text-center tabular">D+{row.horizon}</td>
                {row.delta == null ? (
                  <td colSpan={input ? 5 : 4} className="px-3 py-2 text-center"><Waiting row={row} minDays={report.min_days} /></td>
                ) : (
                  <>
                    <td className={`px-3 py-2 text-center tabular ${tone(row.baseline_ic)}`}>{fmt(row.baseline_ic)}</td>
                    <td className={`px-3 py-2 text-center tabular font-semibold ${tone(row.candidate_ic)}`}>{fmt(row.candidate_ic)}</td>
                    <td className={`px-3 py-2 text-center tabular font-semibold ${tone(row.delta)}`}>{signed(row.delta)}</td>
                    <td className="px-3 py-2 text-center tabular">{row.days_better}/{row.days}</td>
                    {input ? <td className={`px-3 py-2 text-center tabular ${tone(row.inputs[input] == null ? null : -row.inputs[input]!)}`}>{signed(row.inputs[input] ?? null)}</td> : null}
                  </>
                )}
              </tr>
            )))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-[var(--color-muted)]">
        Chỉ đưa vào điểm thật khi đủ cả bốn điều kiện: ít nhất {rule.min_days} ngày có kết quả D+{rule.horizon} ở{" "}
        {rule.versions.map(versionLabel).join(" và ")} (hiện có {progressDays}/{rule.min_days});
        IC điểm thử cao hơn điểm thật ít nhất {fmt(rule.min_delta)}; điểm thử tốt hơn ở ít nhất {Math.round(rule.min_days_better_share * 100)}% số ngày;
        IC của biến động riêng âm (mã ít biến động thật sự tăng tốt hơn).
      </p>
    </section>
  );
}
