import { DecisionBadge } from "@/components/ui";
import { fmtNum, fmtPct, signClass } from "@/lib/format";
import {
  FILL_LABEL, outcomeText, policyLabel, viNumber,
  type PlanOutcome, type PlanOutcomes, type PlanPolicy, type PlanTrade,
} from "@/lib/plan-outcomes";

/** "2026-12-28" → "28/12". */
function dayMonth(date: string | null): string {
  const [, month, day] = date?.split("-") ?? [];
  return day ? `${day}/${month}` : "—";
}

function Pct({ value }: { value: number | null }) {
  return <span className={`tabular ${signClass(value)}`}>{value == null ? "—" : fmtPct(value)}</span>;
}

function Share({ value }: { value: number | null }) {
  return <span className="tabular">{value == null ? "—" : `${viNumber(Math.round(value))}%`}</span>;
}

/** Hệ số t và số phiên tín hiệu, chỉ khi pipeline đã tính được (từ 3 phiên). */
function TNote({ t, days }: { t: number | null; days: number }) {
  if (t == null) return days ? <span className="block text-[10px] text-[var(--color-muted)]">{days} phiên tín hiệu</span> : null;
  return <span className="block text-[10px] text-[var(--color-muted)]">t {t.toFixed(1)} · {days} phiên</span>;
}

function PolicyRow({ policy }: { policy: PlanPolicy }) {
  const { title, detail } = policyLabel(policy);
  const s = policy.summary;
  return (
    <tr className="border-b border-[var(--color-border)] align-top last:border-0">
      <th scope="row" className="sticky left-0 z-10 w-36 min-w-36 bg-[var(--color-surface)] px-2 py-2 text-left font-normal sm:w-56 sm:min-w-56">
        <span className="block text-xs font-semibold text-[var(--color-ink)]">{title}</span>
        {/* Màn hẹp: mô tả nằm dưới bảng, để cột tên không chiếm hết chiều ngang. */}
        <span className="mt-0.5 hidden text-[10px] leading-snug text-[var(--color-muted)] sm:block">{detail}</span>
      </th>
      <td className="px-2 py-2 text-right tabular">{s.closed.toLocaleString("vi-VN")}</td>
      <td className="px-2 py-2 text-right"><Pct value={s.closed_ret} /></td>
      <td className="px-2 py-2 text-right"><Pct value={s.closed_excess} /><TNote t={s.closed_excess_t} days={s.closed_days} /></td>
      <td className="px-2 py-2 text-right">{policy.levels ? <Share value={s.closed_sl_pct} /> : <span className="text-[var(--color-muted)]">—</span>}</td>
      <td className="px-2 py-2 text-right tabular">{s.closed_sessions == null ? "—" : s.closed_sessions.toFixed(1)}</td>
      <td className="border-l border-[var(--color-border)] px-2 py-2 text-right tabular">{(s.closed + s.open).toLocaleString("vi-VN")}</td>
      <td className="px-2 py-2 text-right"><Pct value={s.all_ret} /></td>
      <td className="px-2 py-2 text-right"><Pct value={s.all_excess} /><TNote t={s.all_excess_t} days={s.all_days} /></td>
    </tr>
  );
}

function BuyCell({ item }: { item: PlanOutcome | undefined }) {
  if (!item || item.buy == null) {
    return <span className="text-[var(--color-muted)]">{item?.limit != null ? `chờ ${fmtNum(item.limit)}` : "—"}</span>;
  }
  return (
    <span>
      <span className="tabular font-medium">{fmtNum(item.buy)}</span>
      <span className="block text-[10px] text-[var(--color-muted)]">
        {item.fill ? FILL_LABEL[item.fill] : ""}{item.buy_date ? ` · ${dayMonth(item.buy_date)}` : ""}
      </span>
    </span>
  );
}

function ResultCell({ item }: { item: PlanOutcome | undefined }) {
  if (!item) return <span className="text-[var(--color-muted)]">—</span>;
  const tone = item.status !== "closed" ? "text-[var(--color-muted)]" : item.exit === "sl" ? "text-[var(--color-sell)]" : "text-[var(--color-ink)]";
  return (
    <span className={tone}>
      {outcomeText(item)}
      {item.exit_date ? <span className="block text-[10px] text-[var(--color-muted)]">{dayMonth(item.exit_date)}{item.sessions != null ? ` · ${item.sessions} phiên` : ""}</span>
        : item.status === "open" && item.sessions != null ? <span className="block text-[10px] text-[var(--color-muted)]">{item.sessions} phiên, theo giá gần nhất</span> : null}
    </span>
  );
}

/** Bảng từng lượt: cột chính là kế hoạch của bản này, các cột sau là lời sau phí của cách khác. */
export function PlanTradeTable({ trades, policies }: { trades: PlanTrade[]; policies: PlanPolicy[] }) {
  const [main, ...others] = policies;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px] text-[11px]">
        <thead>
          <tr className="border-b border-[var(--color-border)] text-left text-[var(--color-muted)]">
            <th className="px-2 py-1.5 font-medium">Ngày</th>
            <th className="px-2 py-1.5 font-medium">Mã</th>
            <th className="px-2 py-1.5 font-medium">QĐ</th>
            <th className="px-2 py-1.5 font-medium">Mua</th>
            <th className="px-2 py-1.5 font-medium">Cắt lỗ / TP1 / TP2</th>
            <th className="px-2 py-1.5 font-medium">Kết quả</th>
            <th className="px-2 py-1.5 text-right font-medium">Lời sau phí</th>
            <th className="px-2 py-1.5 text-right font-medium">Hơn thị trường</th>
            {others.map((policy) => (
              <th key={policy.key} className="px-2 py-1.5 text-right font-medium" title={policyLabel(policy).detail}>{policyLabel(policy).title}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {trades.map((trade) => {
            const item = trade.outcomes[main.key];
            return (
              <tr key={`${trade.symbol}|${trade.signal_date}`} className="border-b border-[var(--color-border)] align-top last:border-0">
                <td className="px-2 py-1.5 tabular">{dayMonth(trade.signal_date)}</td>
                <td className="px-2 py-1.5 font-semibold">{trade.symbol}</td>
                <td className="px-2 py-1.5"><DecisionBadge decision={trade.decision} /></td>
                <td className="px-2 py-1.5"><BuyCell item={item} /></td>
                <td className="px-2 py-1.5 tabular text-[var(--color-muted)]">
                  {item?.stop != null ? `${fmtNum(item.stop)} / ${fmtNum(item.tp1)} / ${fmtNum(item.tp2)}` : "—"}
                </td>
                <td className="px-2 py-1.5"><ResultCell item={item} /></td>
                <td className="px-2 py-1.5 text-right"><Pct value={item?.ret ?? null} /></td>
                <td className="px-2 py-1.5 text-right"><Pct value={item?.excess ?? null} /></td>
                {others.map((policy) => {
                  const other = trade.outcomes[policy.key];
                  return (
                    <td key={policy.key} className="px-2 py-1.5 text-right" title={outcomeText(other)}>
                      <Pct value={other?.ret ?? null} />
                      <span className="block text-[10px] text-[var(--color-muted)]">{other?.status === "closed" ? outcomeText(other) : other?.status === "open" ? "đang giữ" : ""}</span>
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** ADR-074: kế hoạch mua của bản đang xem chạy trên lượt BUY thật, so với mua ngay, mức cũ và giữ nguyên. */
export function PlanOutcomesCard({ data }: { data: PlanOutcomes }) {
  const [main] = data.policies;
  const s = main.summary;
  const minimum = data.definition.min_closed;
  const sessions = main.max_sessions;
  const cost = data.definition.cost_round_trip_pct;
  const sellFrom = data.definition.sell_from_session;
  const small = !s.enough_closed;
  return (
    <section className="card p-3" aria-labelledby="plan-outcomes-title">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 id="plan-outcomes-title" className="text-sm font-semibold">Kế hoạch mua chạy trên lượt BUY thật</h3>
        <span className="text-[10px] text-[var(--color-muted)]">
          Nến tới {dayMonth(data.definition.bars_to)}
          {cost != null ? ` · đã trừ ${viNumber(cost)}% phí và thuế mua bán` : ""}
          {sellFrom != null ? ` · bán từ phiên thứ ${sellFrom} sau khi mua` : ""}
          {` · tối đa ${viNumber(sessions)} phiên`}
        </span>
      </div>

      <p className={`mb-2 rounded-md px-3 py-2 text-[11px] ${small ? "border-l-2 border-amber-500 bg-amber-500/10" : "bg-black/[0.03] dark:bg-white/[0.04]"}`}>
        {small ? <b className="text-amber-700 dark:text-amber-400">Mẫu còn nhỏ, số dưới đây là tạm tính. </b> : null}
        Kế hoạch của bản này có <b>{s.signals.toLocaleString("vi-VN")}</b> lượt BUY ở lượt chốt:{" "}
        <b>{s.closed.toLocaleString("vi-VN")}</b> lượt đã đóng, <b>{s.open.toLocaleString("vi-VN")}</b> lượt đang giữ (tính theo giá đóng cửa gần nhất)
        {s.pending ? <>, <b>{s.pending.toLocaleString("vi-VN")}</b> lệnh chờ chưa tới phiên</> : null}.
        {small && minimum != null ? ` Cần từ ${minimum.toLocaleString("vi-VN")} lượt đã đóng mới nên đọc kết luận.` : ""}
        {data.counts.waiting_close ? ` ${data.counts.waiting_close.toLocaleString("vi-VN")} lượt của phiên chưa đóng cửa chưa được tính.` : ""}
        {data.counts.no_atr ? ` ${data.counts.no_atr.toLocaleString("vi-VN")} lượt thiếu ATR nên không đặt được mức giá.` : ""}
      </p>

      {main.entry === "plan" ? (
        <p className="mb-2 text-[11px] text-[var(--color-muted)]">
          Cách mua theo kế hoạch: <b className="text-[var(--color-ink)]">{s.fills.limit}</b> lượt khớp lệnh chờ,{" "}
          <b className="text-[var(--color-ink)]">{s.fills.close}</b> lượt không khớp nên mua giá đóng cửa phiên đó,{" "}
          <b className="text-[var(--color-ink)]">{s.fills.market}</b> lượt mua ngay giá đóng cửa phiên tín hiệu.
        </p>
      ) : null}

      <div className="overflow-x-auto">
        <table className="w-full min-w-[820px] text-[11px]">
          <thead>
            <tr className="text-[var(--color-muted)]">
              <th rowSpan={2} className="sticky left-0 z-10 bg-[var(--color-surface)] px-2 py-1 text-left align-bottom font-medium">Cách mua và bán</th>
              <th colSpan={5} className="px-2 py-1 text-center font-medium">Lượt đã đóng</th>
              <th colSpan={3} className="border-l border-[var(--color-border)] px-2 py-1 text-center font-medium">Tính cả lượt đang giữ</th>
            </tr>
            <tr className="border-b border-[var(--color-border)] text-right text-[var(--color-muted)]">
              <th className="px-2 py-1 font-medium">Lượt</th>
              <th className="px-2 py-1 font-medium">Lời TB sau phí</th>
              <th className="px-2 py-1 font-medium">Hơn thị trường</th>
              <th className="px-2 py-1 font-medium">Bị cắt lỗ</th>
              <th className="px-2 py-1 font-medium">Giữ TB (phiên)</th>
              <th className="border-l border-[var(--color-border)] px-2 py-1 font-medium">Lượt</th>
              <th className="px-2 py-1 font-medium">Lời TB sau phí</th>
              <th className="px-2 py-1 font-medium">Hơn thị trường</th>
            </tr>
          </thead>
          <tbody>
            {data.policies.map((policy) => <PolicyRow key={policy.key} policy={policy} />)}
          </tbody>
        </table>
      </div>

      <ul className="mt-2 flex flex-col gap-1 text-[10px] text-[var(--color-muted)] sm:hidden">
        {data.policies.map((policy) => {
          const { title, detail } = policyLabel(policy);
          return <li key={policy.key}><b className="text-[var(--color-ink)]">{title}:</b> {detail}</li>;
        })}
      </ul>

      <div className="mt-2 flex flex-col gap-1 border-t border-[var(--color-border)] pt-2 text-[10px] text-[var(--color-muted)]">
        <p>• Mỗi dòng là cùng các lượt BUY đó, chỉ khác cách mua và bán. “Hơn thị trường” = lời sau phí trừ đi mức tăng trung bình của cả rổ mã, tính từ giá đóng cửa phiên tín hiệu tới ngày bán.</p>
        <p>• Lượt đóng sớm thường là lượt chạm cắt lỗ hoặc chốt lời nhanh. Khi dữ liệu còn ngắn hơn {viNumber(sessions)} phiên, cột “Tính cả lượt đang giữ” công bằng hơn cột “Lượt đã đóng”.</p>
        <p>• Cắt lỗ khớp ở giá mở cửa nếu mở cửa đã thấp hơn mức cắt; phiên vừa chạm cắt lỗ vừa chạm chốt lời thì tính cắt lỗ. Bán xong nửa đầu thì từ phiên sau mức cắt lỗ của nửa còn lại là giá mua.</p>
        <p>• Số do pipeline Python tính trên nến SSI; web chỉ hiển thị. Đây là kết quả theo dõi, không phải backtest.</p>
      </div>

      {data.trades.length ? (
        <details className="mt-2">
          <summary className="cursor-pointer select-none text-[11px] font-medium text-[var(--color-accent)] hover:underline">
            Xem từng lượt ({data.trades.length.toLocaleString("vi-VN")} lượt mới nhất)
          </summary>
          <div className="mt-2">
            <PlanTradeTable trades={data.trades} policies={data.policies} />
          </div>
        </details>
      ) : null}
    </section>
  );
}
