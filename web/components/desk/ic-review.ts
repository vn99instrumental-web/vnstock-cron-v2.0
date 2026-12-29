// Các mốc rà soát bản chấm điểm (ADR-045, ADR-058) trên một trục thời gian. Ngày do pipeline Python ước tính, ở đây chỉ
// đổi ngày thành chỗ đứng. Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { ICVersionReview } from "@/lib/data-source/ic";

export type ReviewStage = ICVersionReview["stage"];
/** Các bản đi chung một bộ mốc: các bản đang dùng đi chung, mỗi bản chạy thử có bộ riêng. */
export interface ReviewSet { versions: string[]; stage: ReviewStage; dates: { ic_review: string; statistical_review: string } }

export interface Milestone {
  date: string;
  /** "Mốc 1, v5.0". */
  name: string;
  kind: "now" | "own" | "other";
  /** Chỗ đứng trên trục, % từ phiên mới nhất tới mốc cuối. */
  at: number;
}

export function reviewSets(review: Pick<ICVersionReview, "stage" | "estimated_dates" | "versions" | "trials">): ReviewSet[] {
  return [
    { versions: review.versions.map((entry) => entry.version), stage: review.stage, dates: review.estimated_dates },
    ...(review.trials ?? []).map((trial) => ({ versions: [trial.version], stage: trial.stage, dates: trial.estimated_dates })),
  ].filter((set) => set.versions.length);
}

const days = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / 86_400_000;

/**
 * Các mốc còn ở phía trước, đứng sau phiên mới nhất, và các mốc đã tới ("mốc 1 của v5.0"). Mốc đã tới thì pipeline ghi
 * ngày của phiên mới nhất. `nameOf` nhận các bản của một bộ mốc và trả tên để ghi trên nhãn.
 */
export function reviewMilestones(sets: readonly ReviewSet[], latest: string, viewed: string, nameOf: (versions: string[]) => string): {
  ahead: Milestone[];
  reached: string[];
} {
  const marks = sets.flatMap(({ versions, dates }) => [dates.ic_review, dates.statistical_review].map((date, index) => ({ date, step: index + 1, versions })));
  const ahead = marks.filter(({ date }) => days(latest, date) > 0).sort((a, b) => days(b.date, a.date));
  const reached = marks.filter((mark) => !ahead.includes(mark)).map(({ step, versions }) => `mốc ${step} của ${nameOf(versions)}`);
  const waiting = ahead.map(({ date, step, versions }) => ({
    date, name: `Mốc ${step}, ${nameOf(versions)}`, kind: versions.includes(viewed) ? "own" as const : "other" as const,
  }));
  if (!waiting.length) return { ahead: [], reached };
  const span = days(latest, waiting[waiting.length - 1].date);
  return {
    ahead: [{ date: latest, name: "Phiên mới nhất", kind: "now" as const }, ...waiting]
      .map((mark) => ({ ...mark, at: Math.round((days(latest, mark.date) / span) * 1000) / 10 })),
    reached,
  };
}

/**
 * Hàng ghi nhãn của từng mốc, 0 là sát trục. Nhãn viết từ mốc sang phải nên mốc nào có mốc khác nằm gọn trong bề ngang
 * nhãn của nó thì xuống hàng dưới; đường nối đi sát bên trái nên không cắt chữ của mốc sau. `at` và `widths` cùng tính
 * bằng % của trục.
 */
export function labelRows(at: readonly number[], widths: readonly number[]): number[] {
  const rows: number[] = [];
  for (let index = at.length - 1; index >= 0; index -= 1) {
    rows[index] = 1 + Math.max(-1, ...rows.filter((_, other) => other > index && at[other] - at[index] < widths[index]));
  }
  return rows;
}
