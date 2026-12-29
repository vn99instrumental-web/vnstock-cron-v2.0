/**
 * Hai đèn cạnh khuyến nghị: "Nhịp trong phiên" (ADR-059) và "Tự doanh" (ADR-060). Pipeline ghi sẵn thuận, trung tính hay
 * ngược ở từng dòng; web chỉ đổi thành chữ và màu, không tự tính và không hỏi tên bản. Dòng không mang trường nào thì
 * không có đèn đó.
 */
const LIGHTS = {
  session_light: {
    name: "Nhịp trong phiên",
    meaning: "gộp khối ngoại, lệnh mua bán chủ động, bid/ask và tường thanh khoản tới giờ chụp. Thuận là bên mua đang mạnh hơn rõ, ngược là bên bán đang mạnh hơn rõ.",
    favourable: "Nhịp thuận", neutral: "Nhịp trung tính", adverse: "Nhịp ngược", missing: "Nhịp: thiếu dữ liệu",
  },
  proprietary_light: {
    name: "Tự doanh",
    meaning: "là công ty chứng khoán mua bán cho chính mình, cộng 5 phiên gần nhất có số. Nguồn công bố vào sáng hôm sau, nên đèn này trễ ít nhất một phiên.",
    favourable: "Tự doanh mua", neutral: "Tự doanh cân bằng", adverse: "Tự doanh bán", missing: "Tự doanh: thiếu dữ liệu",
  },
} as const;
const COLOR = { favourable: "var(--color-buy)", neutral: "var(--color-muted)", adverse: "var(--color-sell)", missing: "var(--color-muted)" };

export type LightName = keyof typeof LIGHTS;
export type LightState = keyof typeof COLOR;
type LightRow = Partial<Record<LightName, unknown>>;
const NAMES = Object.keys(LIGHTS) as LightName[];

/** Đèn của một dòng: trạng thái, chữ hiện ra và lời giải thích. Dòng không mang trường này thì không có đèn. */
export function lightOf(name: LightName, value: unknown): { state: LightState; text: string; name: string; meaning: string } | null {
  if (value === undefined) return null;
  const light = LIGHTS[name];
  const state = value === "favourable" || value === "neutral" || value === "adverse" ? value : "missing";
  return { state, text: light[state], name: light.name, meaning: light.meaning };
}

export function RowLight({ name, value }: { name: LightName; value: unknown }) {
  const light = lightOf(name, value);
  if (!light) return null;
  const color = COLOR[light.state];
  return (
    <span
      className="inline-flex items-center gap-1 whitespace-nowrap rounded border px-1.5 py-0.5 text-[10px] font-medium"
      style={{ color, borderColor: color }}
      title={`${light.name} ${light.meaning}`}
    >
      <span aria-hidden style={{ width: 6, height: 6, borderRadius: 9, background: color }} />
      {light.text}
    </span>
  );
}

export function RowLights({ row }: { row: LightRow }) {
  return <>{NAMES.map((name) => <RowLight key={name} name={name} value={row[name]} />)}</>;
}

/** Chú giải đọc được trên màn hình cảm ứng, nơi không có tooltip. Chỉ nói về đèn mà các dòng đang xem thật sự mang. */
export function RowLightsNote({ rows, className = "" }: { rows: readonly LightRow[]; className?: string }) {
  const shown = NAMES.filter((name) => rows.some((row) => row[name] !== undefined));
  if (!shown.length) return null;
  return (
    <p className={`text-[11px] leading-relaxed text-[var(--color-muted)] ${className}`}>
      {shown.map((name) => (
        <span key={name}><strong className="text-[var(--color-ink)]">{LIGHTS[name].name}</strong> {LIGHTS[name].meaning} </span>
      ))}
      {shown.length > 1 ? "Hai đèn dùng" : "Dùng"} để chọn lúc đặt lệnh, không thay khuyến nghị.
    </p>
  );
}
