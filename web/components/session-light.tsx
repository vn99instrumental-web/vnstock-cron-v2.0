/**
 * ADR-059: đèn "Nhịp trong phiên" do pipeline ghi ở từng dòng (`session_light`). Web chỉ đổi thành chữ và màu, không
 * tự tính và không hỏi tên bản: dòng không mang trường này thì không có đèn.
 */
const LIGHTS: Record<string, { text: string; color: string }> = {
  favourable: { text: "Nhịp thuận", color: "var(--color-buy)" },
  neutral: { text: "Nhịp trung tính", color: "var(--color-muted)" },
  adverse: { text: "Nhịp ngược", color: "var(--color-sell)" },
};
const NO_DATA = { text: "Nhịp: thiếu dữ liệu", color: "var(--color-muted)" };

const MEANING = "gộp khối ngoại, lệnh mua bán chủ động và bid/ask tới giờ chụp. Thuận là bên mua đang mạnh hơn rõ, ngược là bên bán đang mạnh hơn rõ.";

export function SessionLight({ value }: { value: unknown }) {
  if (value === undefined) return null;
  const light = LIGHTS[String(value)] ?? NO_DATA;
  return (
    <span
      className="inline-flex items-center gap-1 whitespace-nowrap rounded border px-1.5 py-0.5 text-[10px] font-medium"
      style={{ color: light.color, borderColor: light.color }}
      title={`Nhịp trong phiên ${MEANING}`}
    >
      <span aria-hidden style={{ width: 6, height: 6, borderRadius: 9, background: light.color }} />
      {light.text}
    </span>
  );
}

/** Chú giải đọc được trên màn hình cảm ứng, nơi không có tooltip. */
export function SessionLightNote({ className = "" }: { className?: string }) {
  return (
    <p className={`text-[11px] leading-relaxed text-[var(--color-muted)] ${className}`}>
      <strong className="text-[var(--color-ink)]">Nhịp trong phiên</strong> {MEANING} Dùng để chọn lúc đặt lệnh, không thay khuyến nghị.
    </p>
  );
}
