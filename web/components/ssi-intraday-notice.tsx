import type { SsiIntradayStability, SsiStabilityRates } from "@/lib/data-source/ssi-serving";
import { versionLabel } from "@/lib/scoring-versions";

// ADR-044: every number here is computed by the SSI Python pipeline
// (output/serving/ssi/current/intraday-stability.json); this component only lays them out.

function share(value: number | null): string {
  return value == null ? "—" : `${Math.round(value * 100)}%`;
}

function shortDate(value: string | null): string {
  const match = value ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(value) : null;
  return match ? `${match[3]}/${match[2]}` : value ?? "—";
}

function Rates({ rates, minDays }: { rates: SsiStabilityRates | undefined; minDays: number }) {
  if (!rates || rates.days < minDays) {
    return (
      <td colSpan={3} className="px-3 py-1.5 text-center text-[var(--color-muted)]">
        Chưa đủ {rates?.days ?? 0}/{minDays} phiên đo
      </td>
    );
  }
  return (
    <>
      <td className="px-3 py-1.5 text-center tabular font-semibold">{share(rates.buy_kept_rate)}</td>
      <td className="px-3 py-1.5 text-center tabular">{share(rates.same_decision_rate)}</td>
      <td className="px-3 py-1.5 text-center tabular">{share(rates.final_buy_seen_rate)}</td>
    </>
  );
}

/** Shown only while the latest SSI run is an intraday run of the session. */
export function SsiIntradayNotice({ stability, versions }: { stability: SsiIntradayStability | null; versions: readonly string[] }) {
  const current = stability?.current;
  if (!stability || !current?.provisional) return null;
  const slot = current.slot ?? "";
  const shown = versions.filter((version) => stability.versions[version]);
  const backfilled = stability.pair_sources.git_history_backfill ?? 0;
  return (
    <section
      aria-label="Khuyến nghị tạm tính trong phiên"
      className="mb-3 rounded-lg border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-xs leading-relaxed text-amber-950 dark:text-amber-100"
    >
      <p>
        <strong className="mr-1 inline-block rounded bg-amber-500/25 px-1.5 py-0.5 text-[11px] uppercase tracking-wide">Tạm tính</strong>
        <strong>Lượt {current.snap_time} ngày {shortDate(current.signal_date)}.</strong>{" "}
        Phiên chưa đóng cửa nên khuyến nghị còn có thể đổi. Bản chính thức là lượt chạy sau giờ đóng cửa của phiên này.
      </p>
      {shown.length ? (
        <>
        <p id="ssi-intraday-stability-caption" className="mt-2 font-semibold">
          Các lượt khung {slot}h trước đây khớp với bản chốt cuối ngày đến đâu
        </p>
        <div className="table-scroll mt-1 overflow-x-auto rounded border border-amber-500/30 bg-[var(--color-surface)]">
          <table aria-describedby="ssi-intraday-stability-caption" className="w-full min-w-[520px] text-[11px] text-[var(--color-ink)]">
            <thead className="text-[var(--color-muted)]">
              <tr>
                <th scope="col" className="px-3 py-1.5 text-left">Bản</th>
                <th scope="col" className="px-3 py-1.5 text-center" title="Trong các mã đang hiện BUY ở khung giờ này, bao nhiêu phần trăm vẫn BUY khi chốt phiên">BUY giữ đến cuối</th>
                <th scope="col" className="px-3 py-1.5 text-center" title="Tỷ lệ mã có khuyến nghị giống hệt bản chốt cuối ngày">Trùng bản chốt</th>
                <th scope="col" className="px-3 py-1.5 text-center" title="Trong các mã BUY lúc chốt phiên, bao nhiêu phần trăm đã hiện BUY ở khung giờ này">BUY cuối ngày đã hiện</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((version) => (
                <tr key={version} className="border-t border-amber-500/20">
                  <th scope="row" className="whitespace-nowrap px-3 py-1.5 text-left font-medium">{versionLabel(version)}</th>
                  <Rates rates={stability.versions[version]?.slots[slot]} minDays={stability.min_days_to_show} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </>
      ) : null}
      <p className="mt-1.5 text-[11px] text-[var(--color-muted)]">
        Đo trên {stability.window.days} phiên gần nhất có cả lượt trong phiên và bản chốt
        {stability.window.from ? <> ({shortDate(stability.window.from)}–{shortDate(stability.window.to)})</> : null}.
        {backfilled ? <> Một phần các phiên được nạp lại từ lịch sử đã công bố.</> : null} Số do pipeline SSI tính (ADR-044).
      </p>
    </section>
  );
}
