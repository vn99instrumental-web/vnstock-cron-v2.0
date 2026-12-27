// Đọc cách pipeline đo kết quả của một tín hiệu mua (ADR-033): theo dõi bao nhiêu phiên, hai mốc chốt lời và cắt lỗ chuẩn.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { OutcomeOption } from "./signal-outcomes";

type Definition = Readonly<Record<string, unknown>> | undefined;

/** Pipeline theo dõi mỗi tín hiệu bao nhiêu phiên; file cũ không ghi thì là 10. */
export function trackingSpan(definition: Definition): number {
  const span = Number(definition?.mature_bars);
  return Number.isInteger(span) && span > 0 ? span : 10;
}

const STANDARD = [
  { key: "std3_outcome", field: "std3", gain: 3, loss: 3 },
  { key: "std_outcome", field: "std", gain: 6, loss: 4 },
] as const;

/** Hai mốc chuẩn, nhãn lấy từ số pipeline ghi: "+3% / −3%". */
export function outcomeOptions(definition: Definition): OutcomeOption[] {
  return STANDARD.map(({ key, field, gain, loss }) => {
    const own = definition?.[field] as { tp_pct?: unknown; sl_pct?: unknown } | undefined;
    const percent = (value: unknown, usual: number) => String(Number(value) > 0 ? Number(value) : usual).replace(".", ",");
    return { key, label: `+${percent(own?.tp_pct, gain)}% / −${percent(own?.sl_pct, loss)}%` };
  });
}

/** Sàn HOSE đóng cửa: lượt chụp từ giờ này trở đi thì phiên đã xong. */
const CLOSED_AT = "14:45";

/**
 * Mỗi phiên phát tín hiệu đã qua bao nhiêu phiên, tối đa `span`. Phiên là các ngày bản này có chấm điểm; phiên mới nhất
 * chỉ được tính khi đã đóng cửa.
 */
export function sessionsPassed(
  dates: readonly string[],
  history: readonly { signal_date: string }[],
  latest: readonly { signal_date: string; snap_time: string | null }[],
  span: number,
): Record<string, number> {
  const sessions = [...new Set(history.map((row) => row.signal_date))].sort(), newest = sessions[sessions.length - 1];
  const closed = latest.some((row) => row.signal_date === newest && String(row.snap_time ?? "") >= CLOSED_AT);
  const done = closed ? sessions : sessions.slice(0, -1);
  return Object.fromEntries(dates.map((date) => [date, Math.min(span, done.filter((session) => session > date).length)]));
}
