// Viết số và ngày cho giao diện "Bàn giao dịch" (ADR-067): dấu phẩy thập phân và dấu trừ thật (−), để số âm và số dương
// thẳng cột. Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { Measure } from "@/lib/interpret";

const formats = new Map<string, Intl.NumberFormat>();

function write(value: number | null | undefined, digits: number, signDisplay: "negative" | "exceptZero"): string {
  if (value == null || !Number.isFinite(value)) return "—";
  const key = `${digits} ${signDisplay}`;
  let format = formats.get(key);
  if (!format) {
    format = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay });
    formats.set(key, format);
  }
  return format.format(value).replace("-", "−");
}

/** 31.8 → "31,80"; không có số thì "—". */
export function decimal(value: number | null | undefined, digits = 2): string {
  return write(value, digits, "negative");
}

/** Như `decimal`, thêm dấu cộng cho số dương. Làm tròn ra 0 thì không có dấu. */
export function signed(value: number | null | undefined, digits = 2): string {
  return write(value, digits, "exceptZero");
}

/** Số chữ số sau dấu phẩy khi chỉ cần ghi gọn: 1,54, rồi 42,4, rồi 757. */
export const fewDigits = (value: number) => (Math.abs(value) < 10 ? 2 : Math.abs(value) < 100 ? 1 : 0);

/** 18.396 → "+18,4%". */
export function percent(value: number | null | undefined, digits = 1): string {
  const text = signed(value, digits);
  return text === "—" ? text : `${text}%`;
}

/** Con số trong cặp "P/B = 1,18", kèm đơn vị. */
export function measureValue({ value, digits, unit = "", sign }: Measure): string {
  return `${typeof value === "string" ? value : (sign ? signed : decimal)(value, digits)}${unit}`;
}

/** Câu của `lib/interpret.ts` viết 7.86, -463.84 và 2026-07-23: đổi thành 7,86, −463,84 và 23/07/2026 cho cùng kiểu với cả trang. */
export function localText(text: string): string {
  return text.replace(/\b(\d{4})-(\d{2})-(\d{2})\b/g, "$3/$2/$1").replace(/(\d)\.(\d)/g, "$1,$2").replace(/(^|[\s(~])-(\d)/g, "$1−$2");
}

/** "2026-12-25" → "25/12". */
export function dayMonth(date: string): string {
  return `${date.slice(8, 10)}/${date.slice(5, 7)}`;
}

/** "2026-12-25" → "25/12/2026". Chuỗi không phải ngày thì giữ nguyên. */
export function fullDate(date: string): string {
  return date.replace(/^(\d{4})-(\d{2})-(\d{2})$/, "$3/$2/$1");
}

/** "27/11 đến 25/12/2026"; khác năm thì ghi đủ cả hai ngày, cùng một ngày thì ghi một lần. */
export function dateRange(from: string, to: string): string {
  if (from === to) return fullDate(to);
  return `${from.slice(0, 4) === to.slice(0, 4) ? dayMonth(from) : fullDate(from)} đến ${fullDate(to)}`;
}

const COUNT_WORDS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười"];

/** 4 → "bốn"; từ 11 trở lên thì viết bằng số. */
export const countWord = (count: number) => COUNT_WORDS[count] ?? decimal(count, 0);

/** "bốn bản" → "Bốn bản". */
export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** ", giá lúc 15:00": giờ chụp giá mới nhất trong các dòng của phiên; không dòng nào ghi giờ thì để trống. */
function snapshotText(rows: readonly { signal_date: string; snap_time: string | null }[], date: string): string {
  const times = rows.filter((row) => row.signal_date === date).map((row) => row.snap_time ?? "").filter((time) => /^\d{2}:\d{2}$/.test(time)).sort();
  return times.length ? `, giá lúc ${times[times.length - 1]}` : "";
}

type Snapshots = Parameters<typeof snapshotText>[0];

/** "Phiên 25/12, giá lúc 15:00". */
export const sessionText = (rows: Snapshots, date: string) => `Phiên ${dayMonth(date)}${snapshotText(rows, date)}`;

/** "Phiên 25/12/2026, giá lúc 15:00". */
export const fullSessionText = (rows: Snapshots, date: string) => `Phiên ${fullDate(date)}${snapshotText(rows, date)}`;

/** "SSI v4.19" → "v4.19", cho chỗ hẹp. */
export const versionNumber = (label: string) => label.replace(/^SSI /, "");

/** ["SSI v4.19", "SSI v4.18"] → "hai bản v4"; một bản thì là tên bản đó: "v5.0". */
export function versionGroup(labels: readonly string[]): string {
  const names = labels.map(versionNumber);
  if (names.length < 2) return names.join("");
  const [series, ...others] = new Set(names.map((name) => /^v\d+/.exec(name)?.[0] ?? name));
  return others.length ? names.join(", ") : `${countWord(names.length)} bản ${series}`;
}

/** "Rủi ro thấp (risk)" → "Rủi ro thấp". */
export const groupName = (label: string) => label.replace(/ \([a-z ]+\)$/i, "");

/** Số trong dòng dữ liệu, có thể đến dưới dạng chữ. */
export function toNumber(value: unknown): number | null {
  if (value == null || value === "") return null;
  const parsed = typeof value === "number" ? value : parseFloat(String(value));
  return Number.isFinite(parsed) ? parsed : null;
}

/** Lớp màu theo dấu: tăng xanh, giảm đỏ, đứng yên xám. */
export function signTone(value: number | null | undefined): "up" | "down" | "flat" {
  return value == null || value === 0 ? "flat" : value > 0 ? "up" : "down";
}

/** Màu của số điểm theo đúng con số hiện ra: làm tròn thành "0,00" thì để xám, không xanh không đỏ. */
export const pointTone = (points: number | null | undefined) => signTone(points == null ? null : Math.round(points * 100));

/** Bỏ dấu tiếng Việt và chữ hoa, để gõ "quan doi" cũng tìm ra "Quân đội". */
export function searchable(text: string): string {
  return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase().trim();
}
