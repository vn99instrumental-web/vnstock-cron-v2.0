export type DataStatusTone = "ok" | "warn" | "stale" | "unknown";

export interface DataStatusItem {
  /** Bản chấm điểm mà lượt chạy này thuộc về; bỏ trống khi là nguồn dùng chung. */
  version?: string;
  label: string;
  value: string;
  detail: string;
  tone: DataStatusTone;
}

const TONE: Record<DataStatusTone, { dot: string; text: string; container: string }> = {
  ok: { dot: "bg-[var(--color-buy)]", text: "Đúng hạn", container: "" },
  warn: { dot: "bg-amber-500", text: "Cần theo dõi", container: "border-amber-500/50 bg-amber-500/10" },
  stale: { dot: "bg-[var(--color-sell)]", text: "Đang trễ", container: "" },
  unknown: { dot: "bg-amber-500", text: "Chưa xác định", container: "border-amber-500/50 bg-amber-500/10" },
};

/** Câu tóm tắt cho mọi nguồn: nguồn chậm nhất quyết định. */
export function dataStatusSummary(items: readonly DataStatusItem[]): { tone: "ok" | "warn" | "stale"; text: string } {
  if (items.some((item) => item.tone === "stale")) return { tone: "stale", text: "Có nguồn dữ liệu đang trễ" };
  if (items.some((item) => item.tone !== "ok")) return { tone: "warn", text: "Có nguồn dữ liệu cần kiểm tra" };
  return { tone: "ok", text: "Các nguồn dữ liệu đúng hạn" };
}

/** Operational freshness lives below the unchanged page header. */
export function DataStatusPanel({ items }: { items: DataStatusItem[] }) {
  const summary = dataStatusSummary(items);
  return (
    <details className="card mb-4 p-3">
      <summary className="flex min-h-8 cursor-pointer list-none items-center gap-2 text-sm font-semibold">
        <span aria-hidden className={`h-2.5 w-2.5 rounded-full ${TONE[summary.tone].dot}`} />
        Trạng thái dữ liệu
        <span className="text-xs font-normal text-[var(--color-muted)]">· {summary.text}</span>
        <span className="ml-auto text-xs font-normal text-[var(--color-muted)]">Chi tiết</span>
      </summary>
      <div className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {items.map((item) => {
          const tone = TONE[item.tone];
          return (
            <div key={item.label} className={`rounded-lg border border-[var(--color-border)] p-3 ${tone.container}`}>
              <div className="flex items-center gap-2 text-xs text-[var(--color-muted)]">
                <span aria-hidden className={`h-2 w-2 rounded-full ${tone.dot}`} />{item.label}
              </div>
              <div className="mt-1 text-sm font-semibold tabular">{item.value}</div>
              <div className="mt-1 text-[11px] text-[var(--color-muted)]">{item.detail} · {tone.text}</div>
            </div>
          );
        })}
      </div>
    </details>
  );
}