import { CONFIDENCE_LABEL } from "@/lib/interpret";
import { scoreBar } from "./scales";
import { decimal } from "./text";

/** "STRONG BUY" → "strong-buy": tên lớp màu của khuyến nghị. */
export const decisionClass = (decision: string) => decision.toLowerCase().replace(" ", "-");

/** Nhãn khuyến nghị nền đặc, dùng ở đầu một mã. */
export function Call({ decision }: { decision: string | null }) {
  return decision ? <span className={`call ${decisionClass(decision)}`}>{decision}</span> : null;
}

/** Khuyến nghị trong bảng: chỉ màu chữ, STRONG thì in đậm. */
export function Verdict({ decision }: { decision: string | null }) {
  return decision ? <span className={`verdict ${decisionClass(decision)}`}>{decision}</span> : <span className="flat">—</span>;
}

const MARKET: Record<string, string> = {
  UPTREND: "đi lên", RECOVERY: "hồi phục", SIDEWAYS: "đi ngang", DOWNTREND: "đi xuống", DEEP_DOWN: "giảm sâu", UNKNOWN: "chưa rõ",
};

/** Trạng thái thị trường pipeline ghi ở dòng (`regime`). */
export const marketText = (regime: unknown) => MARKET[String(regime ?? "").toUpperCase()];

/** Mức tin cậy của tín hiệu, do pipeline chấm (`confidence`). */
export const qualityText = (confidence: unknown) => CONFIDENCE_LABEL[String(confidence ?? "").toUpperCase()]?.text.toLowerCase();

/** Điểm kèm thanh hai phía: dương sang phải, âm sang trái. */
export function Score({ value }: { value: number | null }) {
  const bar = scoreBar(value);
  return (
    <>
      <span className="two-way" aria-hidden="true">
        {bar ? <i className={bar.left < 50 ? "minus" : "plus"} style={{ left: `${bar.left}%`, width: `${bar.width}%` }} /> : null}
      </span>
      <b>{decimal(value)}</b>
    </>
  );
}
