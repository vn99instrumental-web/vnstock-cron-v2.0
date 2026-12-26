import type { SsiIntradayStability } from "@/lib/data-source/ssi-serving";
import type { VersionOption } from "./status-bar";
import { dayMonth } from "./text";

const share = (value: number | null) => (value == null ? "—" : `${Math.round(value * 100)}%`);

/**
 * Lượt trong phiên (ADR-044): khuyến nghị còn có thể đổi, và các lượt cùng khung giờ trước đây khớp với bản chốt cuối
 * ngày tới đâu. Mọi con số do pipeline SSI tính; ngoài giờ giao dịch thì không hiện gì.
 */
export function IntradayAlert({ stability, versions }: { stability: SsiIntradayStability | null; versions: readonly VersionOption[] }) {
  const current = stability?.current;
  if (!stability || !current?.provisional) return null;
  const { window, min_days_to_show: least } = stability, slot = current.slot ?? "";
  const measured = versions.flatMap(({ version, label }) => {
    const slots = stability.versions[version]?.slots;
    return slots ? [{ label, rates: slots[slot] }] : [];
  });
  return (
    <div role="note" className="alert">
      <p>
        <b>Tạm tính, lượt {current.snap_time} ngày {current.signal_date ? dayMonth(current.signal_date) : "—"}.</b>{" "}
        Phiên chưa đóng cửa nên khuyến nghị còn có thể đổi. Bản chính thức là lượt chạy sau giờ đóng cửa của phiên này.
      </p>
      {measured.map(({ label, rates }) => (
        <p key={label}>
          {!rates || rates.days < least
            ? `${label}: mới đo được ${rates?.days ?? 0}/${least} phiên ở khung ${slot} giờ, chưa đủ để nói khớp bản chốt tới đâu.`
            : `${label}, các lượt khung ${slot} giờ trước đây: ${share(rates.buy_kept_rate)} mã BUY giữ đến cuối phiên, ${share(rates.same_decision_rate)} mã có khuyến nghị trùng bản chốt, ${share(rates.final_buy_seen_rate)} mã BUY cuối ngày đã hiện từ khung này.`}
        </p>
      ))}
      {measured.length ? <p>Đo trên {window.days} phiên gần nhất{window.from && window.to ? ` (${dayMonth(window.from)} tới ${dayMonth(window.to)})` : ""} có cả lượt trong phiên và bản chốt.</p> : null}
    </div>
  );
}
