import { versionLabel } from "@/lib/scoring-versions";

/** ADR-058: bản nào đang chạy thử do pipeline SSI khai báo (`stage: "shadow"`), web không ghi cứng tên bản. */
export function SsiTrialNotice({ versions }: { versions: readonly string[] }) {
  if (!versions.length) return null;
  return (
    <p
      role="note"
      className="mb-3 rounded-lg border border-violet-500/40 bg-violet-500/10 px-3 py-2 text-xs leading-relaxed text-violet-950 dark:text-violet-100"
    >
      <strong className="mr-1 inline-block rounded bg-violet-500/20 px-1.5 py-0.5 text-[11px] uppercase tracking-wide">Chạy thử</strong>
      <strong>{versions.map(versionLabel).join(", ")}.</strong>{" "}
      Điểm và khuyến nghị của bản này được tính và đo mỗi lượt để so với các bản đang dùng, chưa dùng để ra quyết định.
      Tiến độ đo nằm ở tab Chất lượng (IC).
    </p>
  );
}

/** Nhãn nhỏ cạnh tên bản trong bảng nhiều bản. */
export function TrialBadge() {
  return (
    <span
      className="ml-1.5 rounded bg-violet-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-violet-800 dark:text-violet-200"
      title="Bản chạy thử: tính và đo mỗi lượt, chưa dùng để ra quyết định"
    >
      chạy thử
    </span>
  );
}
