import { MissingDataValue } from "@/components/missing-data";
import { TrialBadge } from "@/components/ssi-trial-notice";
import type { ICVersionReview, ICVersionReviewBasket, ICVersionReviewEntry } from "@/lib/data-source/ic";
import { versionLabel } from "@/lib/scoring-versions";

// ADR-045: the checkpoint, its dates and every number come from the SSI Python
// pipeline (ic.json "version_review"); this component only lays them out.

const STAGE: Record<ICVersionReview["stage"], { label: string; tone: string }> = {
  waiting: { label: "Đang chờ đủ mẫu", tone: "border-amber-500/50 bg-amber-500/10 text-amber-900 dark:text-amber-200" },
  ic_review_due: { label: "Đến hạn rà soát IC", tone: "border-blue-500/50 bg-blue-500/10 text-blue-900 dark:text-blue-200" },
  statistical_review_due: { label: "Đủ mẫu để kết luận", tone: "border-emerald-500/50 bg-emerald-500/10 text-emerald-900 dark:text-emerald-200" },
};

function pct(value: number | null): string {
  if (value == null) return "—";
  const text = value.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${value > 0 ? "+" : ""}${text}%`;
}

function ic(value: number | null): string {
  return value == null ? "—" : value.toLocaleString("vi-VN", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
}

function tone(value: number | null): string {
  if (value == null || value === 0) return "";
  return value > 0 ? "text-emerald-700 dark:text-emerald-300" : "text-rose-700 dark:text-rose-300";
}

function date(value: string | null): string {
  const match = value ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(value) : null;
  return match ? `${match[3]}/${match[2]}/${match[1]}` : value ?? "—";
}

function Net({ basket }: { basket: ICVersionReviewBasket }) {
  if (!basket.days) return <MissingDataValue label="Chưa có" />;
  return <span className={`tabular ${tone(basket.net_excess_pct)}`}>{pct(basket.net_excess_pct)}</span>;
}

function VersionRow({ entry, needDays, needWindows, trial = false }: {
  entry: ICVersionReviewEntry; needDays: number; needWindows: number; trial?: boolean;
}) {
  return (
    <tr className="border-t border-[var(--color-border)]">
      <th scope="row" className="whitespace-nowrap px-3 py-2 text-left font-medium">
        {versionLabel(entry.version)}
        {entry.is_primary ? <span className="ml-1.5 rounded bg-blue-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-blue-800 dark:text-blue-200">mặc định</span> : null}
        {trial ? <TrialBadge /> : null}
      </th>
      <td className={`px-3 py-2 text-center tabular ${tone(entry.ic)}`}>{ic(entry.ic)}</td>
      <td className="px-3 py-2 text-center tabular">{entry.ic_days}/{needDays}</td>
      <td className="px-3 py-2 text-center"><Net basket={entry.baskets.buy} /></td>
      <td className="px-3 py-2 text-center"><Net basket={entry.baskets.top_quintile} /></td>
      <td className={`px-3 py-2 text-center tabular font-semibold ${tone(entry.rank_minus_buy_net_excess_pct)}`}>{pct(entry.rank_minus_buy_net_excess_pct)}</td>
      <td className="px-3 py-2 text-center tabular">
        {entry.baskets.buy.avg_basket_size == null ? "—" : Math.round(entry.baskets.buy.avg_basket_size)}
        {" / "}
        {entry.baskets.top_quintile.avg_basket_size == null ? "—" : Math.round(entry.baskets.top_quintile.avg_basket_size)}
      </td>
      <td className="px-3 py-2 text-center tabular">
        {entry.baskets.buy.independent_windows}/{needWindows}
      </td>
    </tr>
  );
}

export function SsiVersionReview({ review }: { review: ICVersionReview | undefined }) {
  if (!review) return null;
  const stage = STAGE[review.stage] ?? STAGE.waiting;
  const { ic_days: needDays, independent_windows: needWindows } = review.thresholds;
  const trials = review.trials ?? [];
  return (
    <section className="card mt-4 p-3 sm:p-4" aria-labelledby="ssi-version-review-title">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="ssi-version-review-title" className="text-sm font-semibold">Khi nào chọn lại bản mặc định? (ADR-045)</h2>
        <span className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${stage.tone}`}>{stage.label}</span>
      </div>
      <p className="mt-1 text-xs leading-relaxed text-[var(--color-muted)]">
        Bản mặc định hiện tại: <b>{versionLabel(review.primary_version)}</b>. Không bản nào được đổi tự động; chủ dự án quyết định khi đến mốc.
      </p>
      <ol className="mt-2 grid gap-2 text-xs sm:grid-cols-2">
        <li className="rounded-lg border border-[var(--color-border)] px-3 py-2">
          <p className="font-semibold">Mốc 1 · rà soát IC</p>
          <p className="mt-0.5 text-[var(--color-muted)]">
            Khi mọi bản có ít nhất {needDays} phiên đo IC D+{review.horizon}. Ước tính: <b className="text-[var(--color-ink)]">{date(review.estimated_dates.ic_review)}</b>.
          </p>
        </li>
        <li className="rounded-lg border border-[var(--color-border)] px-3 py-2">
          <p className="font-semibold">Mốc 2 · kết luận thống kê</p>
          <p className="mt-0.5 text-[var(--color-muted)]">
            Khi rổ BUY và rổ 20% điểm cao nhất có ít nhất {needWindows} khoảng D+{review.horizon} không chồng nhau.
            Ước tính: <b className="text-[var(--color-ink)]">{date(review.estimated_dates.statistical_review)}</b>.
          </p>
        </li>
      </ol>
      <div className="table-scroll mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]">
        <table className="w-full min-w-[720px] text-xs">
          <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]">
            <tr>
              <th scope="col" className="px-3 py-2 text-left">Bản</th>
              <th scope="col" className="px-3 py-2 text-center" title={`IC Spearman trung bình theo ngày của điểm giao dịch, kỳ D+${review.horizon}`}>IC D+{review.horizon}</th>
              <th scope="col" className="px-3 py-2 text-center">Phiên IC</th>
              <th scope="col" className="px-3 py-2 text-center" title="Lời ròng sau phí so với mua đều toàn bộ mã">Lời ròng rổ BUY</th>
              <th scope="col" className="px-3 py-2 text-center" title="Cách chọn theo thứ hạng: 20% mã điểm cao nhất mỗi phiên, cùng cách đo">Lời ròng 20% cao nhất</th>
              <th scope="col" className="px-3 py-2 text-center" title="Rổ 20% điểm cao nhất trừ rổ BUY. Dương: chọn theo thứ hạng đang tốt hơn">Chênh lệch</th>
              <th scope="col" className="px-3 py-2 text-center">Số mã BUY / 20%</th>
              <th scope="col" className="px-3 py-2 text-center">Khoảng độc lập</th>
            </tr>
          </thead>
          <tbody>
            {review.versions.map((entry) => <VersionRow key={entry.version} entry={entry} needDays={needDays} needWindows={needWindows} />)}
            {trials.map((entry) => <VersionRow key={entry.version} entry={entry} needDays={needDays} needWindows={needWindows} trial />)}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11px] leading-relaxed text-[var(--color-muted)]">
        {review.standings.conclusive ? "Đủ mẫu: các con số dưới đây dùng được để quyết định." : "Số liệu tạm, chưa đủ để kết luận."}
        {review.standings.highest_ic_version ? <> IC D+{review.horizon} cao nhất hiện tại: <b>{versionLabel(review.standings.highest_ic_version)}</b>.</> : null}
        {review.standings.rank_better_than_buy_versions.length ? (
          <> Chọn theo thứ hạng đang lời ròng hơn rổ BUY ở: {review.standings.rank_better_than_buy_versions.map(versionLabel).join(", ")}.</>
        ) : null}
        {" "}Ngày ước tính tính theo ngày làm việc từ {date(review.as_of)}, chưa trừ ngày nghỉ lễ.
      </p>
      {trials.map((entry) => (
        <p key={entry.version} className="mt-1 text-[11px] leading-relaxed text-[var(--color-muted)]">
          <b>{versionLabel(entry.version)}</b> đang chạy thử nên có mốc riêng, không dời mốc của các bản kia: rà soát IC{" "}
          <b className="text-[var(--color-ink)]">{date(entry.estimated_dates.ic_review)}</b>, kết luận thống kê{" "}
          <b className="text-[var(--color-ink)]">{date(entry.estimated_dates.statistical_review)}</b> (ước tính).
        </p>
      ))}
    </section>
  );
}
