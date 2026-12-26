import type { FactorBreakdown } from "@/lib/display-fields";
import { fmtNum } from "@/lib/format";
import { buyPlan, type PlanLevel } from "@/lib/interpret";

const TONE: Record<PlanLevel["tone"], string> = {
  entry: "var(--color-accent)", stop: "var(--color-sell)", target: "var(--color-buy)",
};

function signed(change: number): string {
  return `${change > 0 ? "+" : ""}${change.toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
}

/** Mua ở giá nào, vì sao, cắt lỗ và chốt lời ở đâu (ADR-060). Dòng không mang kế hoạch thì không hiện gì. */
export function BuyPlan({ row, className = "" }: { row: FactorBreakdown; className?: string }) {
  const plan = buyPlan(row);
  if (!plan) return null;
  const color = plan.wait ? "var(--color-accent)" : "var(--color-buy)";
  return (
    <section aria-label="Kế hoạch mua" className={`rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] p-2 text-[11px] leading-relaxed ${className}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-xs font-semibold">Kế hoạch mua</h3>
        <span className="rounded border px-1.5 py-0.5 text-[10px] font-semibold leading-tight" style={{ color, borderColor: color }}>
          {plan.wait ? "Đặt lệnh chờ" : "Mua ở giá hiện tại"}
        </span>
      </div>
      <dl className="mt-1.5 grid grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-4">
        {plan.levels.map((level) => (
          <div key={level.label} className="min-w-0 border-l-2 pl-2" style={{ borderColor: TONE[level.tone] }} title={level.hint}>
            <dt className="text-[10px] leading-tight text-[var(--color-muted)]">{level.label}</dt>
            <dd className="tabular text-sm font-semibold leading-tight">
              {fmtNum(level.price)}
              {level.change == null ? null : <span className="ml-1.5 text-[10px] font-medium text-[var(--color-muted)]">{signed(level.change)}</span>}
            </dd>
          </div>
        ))}
      </dl>
      {plan.reason ? <p className="mt-1.5">{plan.reason}</p> : null}
      <p className="text-[var(--color-muted)]">{plan.holding} {plan.sizing}</p>
    </section>
  );
}

/** Nhãn nhỏ ở danh sách: chỉ mã nào nên đặt lệnh chờ mới có, để khỏi phải mở từng mã. */
export function WaitingOrder({ row }: { row: FactorBreakdown }) {
  const plan = buyPlan(row);
  if (!plan?.wait) return null;
  return (
    <span
      className="tabular inline-flex items-center whitespace-nowrap rounded border border-[var(--color-accent)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--color-accent)]"
      title={plan.reason}
    >
      đặt mua {fmtNum(plan.levels[0].price)}
    </span>
  );
}
