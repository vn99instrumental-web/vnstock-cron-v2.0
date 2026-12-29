import type { FactorBreakdown } from "@/lib/display-fields";
import { buyPlan, type PlanLevel } from "@/lib/interpret";
import { decimal, percent } from "./text";

/**
 * Kế hoạch mua của một dòng (ADR-060), xếp như trên trục giá: hai mức chốt ở trên, giá mua ở giữa, cắt lỗ ở dưới.
 * Dòng không mang kế hoạch thì không hiện gì.
 */
export function PlanCard({ row }: { row: FactorBreakdown }) {
  const plan = buyPlan(row);
  if (!plan) return null;
  const [entry, stop, first, second] = plan.levels;
  return (
    <section className="plan" aria-label="Kế hoạch mua">
      <div className="plan-title">
        <h2>Kế hoạch mua</h2>
        <span>{plan.wait ? "Đặt lệnh chờ" : "Mua ở giá hiện tại"}</span>
      </div>
      <dl className="steps">
        <Step level={second} />
        <Step level={first} />
        <Step level={entry} />
        <Step level={stop} />
      </dl>
      {plan.reason ? <p>{plan.reason}</p> : null}
      <p className="soft">{plan.holding} {plan.sizing}</p>
    </section>
  );
}

function Step({ level }: { level: PlanLevel }) {
  return (
    <div className={level.tone === "entry" ? "entry" : undefined} title={level.hint}>
      <dt>{level.label}</dt>
      <dd>
        <b>{decimal(level.price)}</b>
        {level.tone === "entry" ? null : <span className={level.tone === "stop" ? "down" : "up"}>{percent(level.change)}</span>}
      </dd>
    </div>
  );
}
