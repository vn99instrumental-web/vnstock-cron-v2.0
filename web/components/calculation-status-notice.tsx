import Link from "next/link";
import { getCalculationHealth, type CalculationEngine } from "@/lib/calculation-status";

const ENGINE_LABEL: Record<CalculationEngine, string> = {
  gen6: "Gen 6",
  ssi: "SSI",
};

export async function CalculationStatusNotice({ engine }: { engine: CalculationEngine }) {
  try {
    const health = await getCalculationHealth(engine);
    const healthUnavailable = health.engine == null;
    const engineFailed = health.engine?.status === "failure";
    const pairFailed = health.pair?.status === "FAIL";
    if (!healthUnavailable && !engineFailed && !pairFailed) return null;

    const runUrl = engineFailed ? health.engine?.run_url : health.pair?.run_url;
    const lastGood = health.engine?.last_success_input_release_id ?? health.engine?.last_success_raw_release_id;
    const message = healthUnavailable
      ? `Chưa đọc được trạng thái tính toán ${ENGINE_LABEL[engine]}. Dashboard đang giữ dữ liệu đã publish gần nhất.`
      : engineFailed
        ? `${ENGINE_LABEL[engine]} gặp lỗi ở lần tính gần nhất. Dashboard tiếp tục hiển thị dữ liệu đã publish thành công gần nhất.`
        : "Lần đối chiếu Gen 6 / SSI gần nhất không đạt parity. Dữ liệu đã publish của từng bộ tính vẫn độc lập.";

    return (
      <div role="status" aria-live="polite" className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/45 bg-amber-500/10 px-3 py-2 text-xs">
        <div>
          <span className="font-semibold text-amber-700 dark:text-amber-300">Cảnh báo dữ liệu · {ENGINE_LABEL[engine]}</span>
          <span className="ml-2 text-[var(--color-muted)]">{message}</span>
          {lastGood ? <span className="ml-2 text-[var(--color-muted)]">Last-known-good: {lastGood}</span> : null}
        </div>
        {runUrl ? (
          <Link href={runUrl} className="font-semibold text-[var(--color-accent)] hover:underline" target="_blank" rel="noreferrer">
            Xem GitHub run
          </Link>
        ) : null}
      </div>
    );
  } catch {
    return null;
  }
}
