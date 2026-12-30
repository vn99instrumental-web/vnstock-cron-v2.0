// ADR-074 (E15.11): kế hoạch mua chạy trên lượt BUY thật, theo kiểu "Bàn giao dịch" (ADR-067). Mọi con số do pipeline Python
// tính (`scripts/trade_plan_outcomes.py`); ở đây chỉ đặt câu và hiển thị. Chạy ở server: 400 lượt đi xuống dạng HTML, không
// thành dữ liệu JS của trang.
import {
  FILL_LABEL, outcomeText, policyLabel,
  type PlanOutcome, type PlanOutcomes, type PlanPolicy, type PlanTrade,
} from "@/lib/plan-outcomes";
import { dayMonth, decimal, fullDate, percent } from "./text";

const tone = (value: number | null) => (value == null || value === 0 ? undefined : value > 0 ? "up" : "down");

/** "−0,51%" kèm t và số phiên tín hiệu khi pipeline tính được (từ 3 phiên). */
function Excess({ value, t, days }: { value: number | null; t: number | null; days: number }) {
  return (
    <>
      <span className={tone(value)}>{percent(value, 2)}</span>
      {value == null ? null : <span className="soft plan-t">{t == null ? `${decimal(days, 0)} phiên tín hiệu` : `t ${decimal(t, 1)} · ${decimal(days, 0)} phiên`}</span>}
    </>
  );
}

function PolicyRow({ policy }: { policy: PlanPolicy }) {
  const s = policy.summary;
  const { title } = policyLabel(policy);
  const none = s.closed ? "num" : "num none";
  return (
    <tr>
      <th scope="row">{title}</th>
      <td data-name="Đã đóng" className="num">{decimal(s.closed, 0)}</td>
      <td data-name="Lời TB sau phí" className={none}><span className={tone(s.closed_ret)}>{percent(s.closed_ret, 2)}</span></td>
      <td data-name="Hơn thị trường" className={none}><Excess value={s.closed_excess} t={s.closed_excess_t} days={s.closed_days} /></td>
      <td data-name="Bị cắt lỗ" className={policy.levels ? none : "num none"}>{policy.levels && s.closed_sl_pct != null ? `${decimal(s.closed_sl_pct, 0)}%` : "—"}</td>
      <td data-name="Giữ TB (phiên)" className={none}>{decimal(s.closed_sessions, 1)}</td>
      <td data-name="Cả lượt đang giữ" className="num after">{decimal(s.closed + s.open, 0)}</td>
      <td data-name="Lời TB sau phí, cả lượt đang giữ" className="num"><span className={tone(s.all_ret)}>{percent(s.all_ret, 2)}</span></td>
      <td data-name="Hơn thị trường, cả lượt đang giữ" className="num"><Excess value={s.all_excess} t={s.all_excess_t} days={s.all_days} /></td>
    </tr>
  );
}

/** "29,75 · 26/12, khớp lệnh chờ". */
function buyText(item: PlanOutcome): string {
  if (item.status === "pending") return item.limit == null ? "Chờ phiên sau" : `Chờ ${decimal(item.limit)}`;
  return `${decimal(item.buy)}${item.buy_date ? ` · ${dayMonth(item.buy_date)}` : ""}${item.fill ? `, ${FILL_LABEL[item.fill]}` : ""}`;
}

function resultText(item: PlanOutcome | undefined): string {
  if (!item) return "—";
  const text = outcomeText(item);
  if (item.status === "closed") return `${text}${item.exit_date ? ` ${dayMonth(item.exit_date)}` : ""}${item.sessions != null ? ` · ${decimal(item.sessions, 0)} phiên` : ""}`;
  if (item.status === "open") return `${text} ${item.sessions != null ? `${decimal(item.sessions, 0)} phiên` : ""}`.trim();
  return text;
}

function TradeRow({ trade, main, others }: { trade: PlanTrade; main: PlanPolicy; others: PlanPolicy[] }) {
  const own = trade.outcomes[main.key];
  return (
    <tr>
      <td>{dayMonth(trade.signal_date)}</td>
      <th scope="row">{trade.symbol}</th>
      <td className="num">{own ? buyText(own) : "—"}</td>
      <td className="num">{own?.stop == null ? "—" : `${decimal(own.stop)} / ${decimal(own.tp1)} / ${decimal(own.tp2)}`}</td>
      <td>{resultText(own)}</td>
      <td className="num"><span className={tone(own?.ret ?? null)}>{percent(own?.ret, 2)}</span></td>
      <td className="num"><span className={tone(own?.excess ?? null)}>{percent(own?.excess, 2)}</span></td>
      {others.map((policy) => {
        const item = trade.outcomes[policy.key];
        return <td key={policy.key} className="num" title={resultText(item)}><span className={tone(item?.ret ?? null)}>{percent(item?.ret, 2)}</span></td>;
      })}
    </tr>
  );
}

/** Tab Phân tích của v5.0: kế hoạch mua và các cách mua bán khác, chạy trên cùng lượt BUY, cùng nến. */
export function PlanOutcomesReport({ data }: { data: PlanOutcomes }) {
  const [main, ...others] = data.policies;
  const s = main.summary;
  const { cost_round_trip_pct: cost, sell_from_session: sellFrom, min_closed: minimum, bars_to: barsTo } = data.definition;
  const sessions = main.max_sessions;
  return (
    <section className="plan-outcomes">
      <h2>Kế hoạch mua chạy trên lượt BUY thật</h2>
      <p className="soft">
        {barsTo ? `Nến tới ${fullDate(barsTo)}. ` : ""}
        Mỗi lượt BUY ở lượt chốt được mua và bán đúng theo từng cách bên dưới
        {cost != null ? `, đã trừ ${decimal(cost, 1)}% phí và thuế` : ""}
        {sellFrom != null ? `, bán sớm nhất từ phiên thứ ${decimal(sellFrom, 0)} sau khi mua` : ""}, giữ tối đa {decimal(sessions, 0)} phiên.
      </p>
      <p className={s.enough_closed ? "soft" : "plan-small"}>
        {s.enough_closed ? null : <b>Mẫu còn nhỏ, số dưới đây là tạm tính. </b>}
        Kế hoạch của bản này có <b>{decimal(s.signals, 0)}</b> lượt BUY: <b>{decimal(s.closed, 0)}</b> lượt đã đóng,{" "}
        <b>{decimal(s.open, 0)}</b> lượt đang giữ, tính theo giá đóng cửa gần nhất
        {s.pending ? <>, <b>{decimal(s.pending, 0)}</b> lệnh chờ chưa tới phiên</> : null}.
        {!s.enough_closed && minimum != null ? ` Cần từ ${decimal(minimum, 0)} lượt đã đóng mới nên đọc kết luận.` : ""}
        {data.counts.waiting_close ? ` ${decimal(data.counts.waiting_close, 0)} lượt của phiên chưa đóng cửa chưa được tính.` : ""}
        {data.counts.no_atr ? ` ${decimal(data.counts.no_atr, 0)} lượt thiếu ATR nên không đặt được mức giá.` : ""}
      </p>
      {main.entry === "plan" ? (
        <p className="soft">
          Cách mua theo kế hoạch: <b>{decimal(s.fills.limit, 0)}</b> lượt khớp lệnh chờ, <b>{decimal(s.fills.close, 0)}</b> lượt không khớp nên mua
          giá đóng cửa phiên đó, <b>{decimal(s.fills.market, 0)}</b> lượt mua ngay giá đóng cửa phiên tín hiệu.
        </p>
      ) : null}
      <div className="scroll-x">
        <table className="measure cards plan-table">
          <thead>
            <tr>
              <th scope="col" rowSpan={2}>Cách mua và bán</th>
              <th scope="colgroup" colSpan={5} className="plan-span">Lượt đã đóng</th>
              <th scope="colgroup" colSpan={3} className="plan-span after">Tính cả lượt đang giữ</th>
            </tr>
            <tr>
              <th scope="col" className="num">Lượt</th>
              <th scope="col" className="num">Lời TB sau phí</th>
              <th scope="col" className="num" title="Lời sau phí trừ mức tăng trung bình của cả rổ mã, cùng khoảng thời gian">Hơn thị trường</th>
              <th scope="col" className="num">Bị cắt lỗ</th>
              <th scope="col" className="num">Giữ TB (phiên)</th>
              <th scope="col" className="num after">Lượt</th>
              <th scope="col" className="num">Lời TB sau phí</th>
              <th scope="col" className="num">Hơn thị trường</th>
            </tr>
          </thead>
          <tbody>{data.policies.map((policy) => <PolicyRow key={policy.key} policy={policy} />)}</tbody>
        </table>
      </div>
      <div className="soft note plan-notes">
        {data.policies.map((policy) => {
          const { title, detail } = policyLabel(policy);
          return <p key={policy.key}><b>{title}:</b> {detail}</p>;
        })}
        <p>Mọi cách chạy trên cùng các lượt BUY, chỉ khác cách mua và bán. &ldquo;Hơn thị trường&rdquo; là lời sau phí trừ đi mức tăng trung bình của cả rổ mã, tính từ giá đóng cửa phiên tín hiệu tới ngày bán.</p>
        <p>Lượt đóng sớm thường là lượt chạm cắt lỗ hoặc chốt lời nhanh. Khi dữ liệu còn ngắn hơn {decimal(sessions, 0)} phiên, nhóm cột &ldquo;Tính cả lượt đang giữ&rdquo; công bằng hơn.</p>
        <p>Cắt lỗ khớp ở giá mở cửa nếu mở cửa đã thấp hơn mức cắt. Một phiên chạm cả cắt lỗ và chốt lời thì tính cắt lỗ. Bán xong nửa đầu thì từ phiên sau, cắt lỗ của nửa còn lại là giá mua.</p>
        <p>Số do pipeline Python tính trên nến SSI. Đây là kết quả theo dõi trên tín hiệu đã phát, không phải backtest.</p>
      </div>
      {data.trades.length ? (
        <details className="more inset">
          <summary>Xem từng lượt ({decimal(data.trades.length, 0)} lượt mới nhất)</summary>
          <div className="scroll-x">
            <table className="measure plan-trades">
              <thead>
                <tr>
                  <th scope="col">Phiên</th><th scope="col">Mã</th><th scope="col" className="num">Mua</th>
                  <th scope="col" className="num">Cắt lỗ / Chốt 1 / Chốt 2</th><th scope="col">Kết quả</th>
                  <th scope="col" className="num">Lời sau phí</th><th scope="col" className="num">Hơn thị trường</th>
                  {others.map((policy) => <th key={policy.key} scope="col" className="num" title={policyLabel(policy).detail}>{policyLabel(policy).title}</th>)}
                </tr>
              </thead>
              <tbody>
                {data.trades.map((trade) => <TradeRow key={`${trade.signal_date}-${trade.symbol}`} trade={trade} main={main} others={others} />)}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}
    </section>
  );
}
