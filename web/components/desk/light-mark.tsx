import { lightOf, type LightName, type LightState } from "@/components/row-lights";

/** Hình đi cùng màu: tam giác lên là bên mua mạnh hơn, xuống là bên bán, gạch là cân bằng, ba chấm là thiếu dữ liệu. */
const SHAPE: Record<LightState, { path: string; tone: string }> = {
  favourable: { path: "M5 1.2 9.4 8.8H.6Z", tone: "up" },
  adverse: { path: "M5 8.8.6 1.2h8.8Z", tone: "down" },
  neutral: { path: "M1 4h8v2H1Z", tone: "flat" },
  missing: { path: "M0 4h2v2H0ZM4 4h2v2H4ZM8 4h2v2H8Z", tone: "flat" },
};

/** Đèn "Nhịp trong phiên" hay "Tự doanh" của một dòng; `label` hiện thêm chữ, không thì chữ dành cho trình đọc màn hình. */
export function LightMark({ name, value, label = false }: { name: LightName; value: unknown; label?: boolean }) {
  const light = lightOf(name, value);
  if (!light) return label ? null : <span />;
  const { path, tone } = SHAPE[light.state];
  const shape = (
    <svg width={10} height={10} viewBox="0 0 10 10" className={tone}
      {...(label ? { "aria-hidden": true } : { role: "img", "aria-label": light.text })}>
      <path d={path} fill="currentColor" />
    </svg>
  );
  return label ? <span className={tone} title={`${light.name} ${light.meaning}`}>{shape}{light.text}</span> : shape;
}
