import type { SsiIntradayStability, SsiStabilityRates } from "@/lib/data-source/ssi-serving";
import type { VersionOption } from "./status-bar";
import { dayMonth } from "./text";

/** Các lượt cùng khung giờ của một bản; bản chưa có lượt nào ở khung đó thì không có `rates`. */
interface Measured { label: string; rates?: SsiStabilityRates }

const share = (value: number | null) => (value == null ? "—" : `${Math.round(value * 100)}%`);

/**
 * Lượt trong phiên (ADR-044): khuyến nghị còn có thể đổi, và các lượt cùng khung giờ trước đây khớp với bản chốt cuối
 * ngày tới đâu. Bản đang xem đứng đầu `versions` và luôn hiện; các bản khác nằm trong phần gập để bảng bên dưới không
 * bị đẩy xuống. Bản chưa được đo thì không nhắc tới. Mọi con số do pipeline SSI tính; ngoài giờ giao dịch thì không
 * hiện gì.
 */
export function IntradayAlert({ stability, versions }: { stability: SsiIntradayStability | null; versions: readonly VersionOption[] }) {
  const current = stability?.current;
  if (!stability || !current?.provisional) return null;
  const { window, min_days_to_show: least } = stability, slot = current.slot ?? "";
  const measure = ({ version, label }: VersionOption): Measured[] => {
    const slots = stability.versions[version]?.slots;
    return slots ? [{ label, rates: slots[slot] }] : [];
  };
  const own = versions.slice(0, 1).flatMap(measure).at(0), others = versions.slice(1).flatMap(measure);
  const enough = (rates?: SsiStabilityRates) => rates != null && rates.days >= least;
  const line = ({ label, rates }: Measured) => rates && enough(rates)
    ? `${label}, các lượt khung ${slot} giờ trước đây: ${share(rates.buy_kept_rate)} mã BUY giữ đến cuối phiên, ${share(rates.same_decision_rate)} mã có khuyến nghị trùng bản chốt, ${share(rates.final_buy_seen_rate)} mã BUY cuối ngày đã hiện từ khung này.`
    : `${label}: mới đo được ${rates?.days ?? 0}/${least} phiên ở khung ${slot} giờ, chưa đủ để nói khớp bản chốt tới đâu.`;
  const basis = `Đo trên ${window.days} phiên gần nhất${window.from && window.to ? ` (${dayMonth(window.from)} tới ${dayMonth(window.to)})` : ""} có cả lượt trong phiên và bản chốt.`;
  return (
    <div role="note" className="alert">
      <p>
        <b>Tạm tính, lượt {current.snap_time} ngày {current.signal_date ? dayMonth(current.signal_date) : "—"}.</b>{" "}
        Phiên chưa đóng cửa nên khuyến nghị còn có thể đổi. Bản chính thức là lượt chạy sau giờ đóng cửa của phiên này.
      </p>
      {own ? <p>{line(own)}{enough(own.rates) ? ` ${basis}` : ""}</p> : null}
      {others.length ? (
        <details>
          <summary className="textlink">Các bản khác khớp bản chốt tới đâu</summary>
          {others.map((item) => <p key={item.label}>{line(item)}</p>)}
          {enough(own?.rates) ? null : <p>{basis}</p>}
        </details>
      ) : null}
    </div>
  );
}
