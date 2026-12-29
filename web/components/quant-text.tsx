// Hiển thị chữ từ spec: đoạn trong dấu `…` là công thức/mã, in mono. Không dùng HTML thô.
import type { QuantParityStatus, QuantStatus } from "@/lib/quant-catalog";

export function QuantText({ text, className = "" }: { text: string; className?: string }) {
  const parts = text.split("`");
  return (
    <span className={className}>
      {parts.map((part, index) =>
        index % 2 === 1 ? (
          <code key={index} className="rounded bg-black/[0.05] px-1 py-px font-mono text-[0.92em] dark:bg-white/[0.07]">
            {part}
          </code>
        ) : (
          <span key={index}>{part}</span>
        ),
      )}
    </span>
  );
}

const PARITY_STYLES: Record<QuantParityStatus, string> = {
  matched: "border-[var(--color-buy)]/30 bg-[var(--color-buy)]/10 text-[var(--color-buy)]",
  known_diff: "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
  indirect: "border-[var(--color-accent)]/30 bg-[var(--color-accent)]/10 text-[var(--color-accent)]",
  reference_only: "border-[var(--color-border)] bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.04]",
  not_captured: "border-[var(--color-border)] bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.04]",
  not_applicable: "border-dashed border-[var(--color-border)] text-[var(--color-muted)]",
};

export const PARITY_ICONS: Record<QuantParityStatus, string> = {
  matched: "✓",
  known_diff: "≈",
  indirect: "↳",
  reference_only: "○",
  not_captured: "○",
  not_applicable: "–",
};

export function ParityBadge({ status, label }: { status: QuantParityStatus; label: string }) {
  return (
    <span className={`badge inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-0.5 text-[11px] font-semibold leading-none ${PARITY_STYLES[status] ?? PARITY_STYLES.not_captured}`}>
      <span aria-hidden>{PARITY_ICONS[status] ?? "○"}</span>
      {label}
    </span>
  );
}

export function StatusBadge({ status, label }: { status: QuantStatus; label: string }) {
  const tone = status === "implemented"
    ? "bg-[var(--color-ink)] text-[var(--color-surface)]"
    : status === "partial"
      ? "bg-[var(--color-accent)]/15 text-[var(--color-accent)]"
      : "border border-dashed border-[var(--color-border)] text-[var(--color-muted)]";
  return (
    <span className={`badge inline-flex shrink-0 items-center whitespace-nowrap rounded-md px-1.5 py-0.5 text-[11px] font-semibold leading-none ${tone}`}>
      {label}
    </span>
  );
}

export function UsageBadge({ kind }: { kind: "gen6" | "ssi" | "production" | "trial" }) {
  if (kind === "trial") {
    // ADR-058: khai báo stage shadow trong config/ssi_features.json.
    return (
      <span className="badge inline-flex shrink-0 items-center whitespace-nowrap rounded-md border border-dashed border-emerald-600/60 px-1.5 py-0.5 text-[11px] font-semibold leading-none text-emerald-700 dark:text-emerald-300">
        SSI chạy thử
      </span>
    );
  }
  if (kind === "ssi") {
    // ADR-040: production SSI gọi hàm này qua config/ssi_features.json.
    return (
      <span className="badge inline-flex shrink-0 items-center whitespace-nowrap rounded-md border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 text-[11px] font-semibold leading-none text-emerald-700 dark:text-emerald-300">
        SSI đang gọi
      </span>
    );
  }
  return kind === "gen6" ? (
    <span className="badge inline-flex shrink-0 items-center whitespace-nowrap rounded-md border border-violet-500/30 bg-violet-500/10 px-1.5 py-0.5 text-[11px] font-semibold leading-none text-violet-700 dark:text-violet-300">
      Gen 6 đang gọi
    </span>
  ) : (
    <span className="badge inline-flex shrink-0 items-center whitespace-nowrap rounded-md border border-[var(--color-border)] px-1.5 py-0.5 text-[11px] font-semibold leading-none text-[var(--color-ink)]">
      SSI tự tính
    </span>
  );
}
