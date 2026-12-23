"use client";

import { usePathname } from "next/navigation";

export interface EngineVersion {
  scoring: string;
  gate: string | null;
}

// Chọn engine theo đường dẫn giống VersionToggleV2: /ssi/... là SSI độc lập, còn lại là Thế hệ 6.
// Giá trị do server đọc từ output pipeline; component này chỉ chọn và hiển thị.
export function EngineVersionBadge({ gen6, ssi }: { gen6: EngineVersion | null; ssi: EngineVersion | null }) {
  const pathname = usePathname();
  const isSsi = pathname === "/ssi" || pathname.startsWith("/ssi/");
  const active = isSsi ? ssi : gen6;
  const engine = isSsi ? "SSI độc lập" : "Thế hệ 6";

  return (
    <span
      className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-[var(--color-border)] bg-[var(--color-surface)] px-2.5 py-0.5 text-[11px] text-[var(--color-muted)]"
      title={`Bản chấm điểm chính do pipeline ${engine} khai báo${active ? `: ${active.scoring}` : ""}`}
    >
      <span className="min-w-0 truncate font-mono text-[var(--color-ink)]">scoring {active?.scoring ?? "—"}</span>
      {active?.gate ? (
        <>
          <span aria-hidden>·</span>
          <span className="shrink-0 font-mono text-[var(--color-ink)]">gate {active.gate}</span>
        </>
      ) : null}
    </span>
  );
}
