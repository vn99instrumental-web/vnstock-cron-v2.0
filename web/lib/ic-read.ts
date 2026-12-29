// Sắp số IC do pipeline Python đã tính thành bảng để hiện; ở đây không tính IC nào.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { ICIndustryRow, ICMarginalRow, ICMetricRow } from "@/lib/data-source/ic";
import type { SsiIcCohortReport } from "@/lib/ssi-independent";

export interface IcCell { ic: number | null; n: number | null }
/** Theo số phiên giữ: 3, 5, 10. */
export type IcCells = Record<number, IcCell | undefined>;

/** Kết luận về một chỉ báo, từ phần đóng góp riêng (hồi quy cùng các chỉ báo khác) và IC của riêng nó. */
export function signalVerdict(coef: number | null, t: number | null, uic: number | null): "GIỮ/tăng" | "GIẢM/đảo" | "trùng lặp" | "yếu" | "" {
  if (coef === null || t === null) return "";
  const sig = Math.abs(t) >= 2;
  if (sig && coef > 0) return "GIỮ/tăng";
  if (sig && coef < 0) return "GIẢM/đảo";
  if (uic !== null && Math.abs(uic) >= 0.08 && Math.abs(coef) < 0.06) return "trùng lặp";
  return "yếu";
}

export interface SignalIc {
  key: string;
  cells: IcCells;
  /** Phần đóng góp riêng theo số phiên giữ; `sure`: |t| từ 2 trở lên. */
  own: Record<number, { coef: number | null; tstat: number | null; sure: boolean } | undefined>;
  verdict: ReturnType<typeof signalVerdict>;
}
export interface FactorIc { key: string; cells: IcCells; signals: SignalIc[] }

/** Khung dùng để kết luận và sắp thứ tự. */
const MAIN_HORIZON = 5;

/** IC của điểm tổng, từng nhóm và từng chỉ báo trong nhóm của một bản; nhóm chưa có số nào thì bỏ. */
export function factorIcs(
  metrics: readonly Pick<ICMetricRow, "config_version" | "factor" | "horizon" | "ic" | "n">[],
  marginal: readonly ICMarginalRow[],
  version: string,
  groups: readonly { key: string; members: readonly string[] }[],
): FactorIc[] {
  const cells = (factor: string): IcCells => Object.fromEntries(metrics
    .filter((row) => row.config_version === version && row.factor === factor).map(({ horizon, ic, n }) => [horizon, { ic, n }]));
  // Hai công thức có chỉ báo trùng tên ở hai nhóm khác nhau, nên ghép theo cả nhóm mà pipeline ghi ở từng dòng.
  const signals = new Map<string, ICMarginalRow[]>();
  for (const row of marginal) {
    const key = `${row.factor} ${row.indicator}`;
    if (row.version === version) signals.set(key, [...(signals.get(key) ?? []), row]);
  }
  return groups.map(({ key, members }) => ({
    key,
    cells: cells(key),
    signals: members.flatMap((member) => {
      const rows = signals.get(`${key} ${member}`);
      if (!rows) return [];
      const main = rows.find((row) => row.horizon === MAIN_HORIZON);
      return [{
        key: member,
        cells: Object.fromEntries(rows.map(({ horizon, univar_ic, n }) => [horizon, { ic: univar_ic, n }])),
        own: Object.fromEntries(rows.map(({ horizon, coef, tstat }) => [horizon, { coef, tstat, sure: tstat != null && Math.abs(tstat) >= 2 }])),
        verdict: signalVerdict(main?.coef ?? null, main?.tstat ?? null, main?.univar_ic ?? null),
      }];
    }),
  })).filter((group) => Object.keys(group.cells).length || group.signals.length);
}

/** Phần biến động của lời 5 phiên mà cả bộ chỉ báo giải thích được (R²). */
export const modelFit = (marginal: readonly ICMarginalRow[], version: string): number | null =>
  marginal.find((row) => row.version === version && row.indicator === "_model_r2" && row.horizon === MAIN_HORIZON)?.coef ?? null;

/** IC theo ngành của một nhóm điểm, ngành đoán đúng nhất đứng đầu. Ngành dưới `least` mẫu ở khung 5 phiên thì bỏ. */
export function industryIcs(rows: readonly ICIndustryRow[], version: string, factor: string, least = 30): { industry: string; cells: IcCells }[] {
  const industries = new Map<string, IcCells>();
  for (const row of rows) {
    if (row.version !== version || row.factor !== factor) continue;
    industries.set(row.industry, { ...industries.get(row.industry), [row.horizon]: { ic: row.ic, n: row.n } });
  }
  return [...industries].map(([industry, cells]) => ({ industry, cells }))
    .filter(({ cells }) => (cells[MAIN_HORIZON]?.n ?? 0) >= least)
    .sort((a, b) => (b.cells[MAIN_HORIZON]?.ic ?? -99) - (a.cells[MAIN_HORIZON]?.ic ?? -99));
}

// ── IC theo nhóm định nghĩa (scripts/ic_cohorts.py). Giá trị pipeline thêm sau này hiện bằng tên gốc ──

export const DIMENSION_LABELS: Record<string, string> = {
  all: "Tất cả",
  signal_definition_version: "Định nghĩa tín hiệu",
  regime_method: "Cách tính regime",
  depth_tape_quality: "Băng giao dịch",
};

export const COHORT_FACTOR_LABELS: Record<string, string> = {
  score_trade: "Điểm trade",
  insider: "Insider",
  depth_wall: "Tường thanh khoản",
};

const COHORT_LABELS: Record<string, Record<string, string>> = {
  all: { all: "Mọi dự báo" },
  signal_definition_version: { undeclared: "Chưa khai báo (định nghĩa cũ)" },
  regime_method: {
    undeclared: "Chưa khai báo (định nghĩa cũ)",
    live_index_op2: "VNINDEX trong phiên so với đóng cửa hôm trước",
    prior_close_only: "Chỉ dùng giá đóng cửa hôm trước",
  },
  depth_tape_quality: {
    undeclared: "Không chấm từ băng",
    complete: "Băng đủ phiên",
    partial: "Băng thiếu một phần (đã đếm phần thiếu)",
  },
};

export const cohortLabel = (dimension: string, cohort: string) => COHORT_LABELS[dimension]?.[cohort] ?? cohort;

/** Mỗi cách chia trả lời cho chỉ báo nào: luôn có điểm tổng, thêm chỉ báo mà định nghĩa của nó đang được chia. */
const FACTORS_BY_DIMENSION: Record<string, string[]> = {
  all: ["score_trade"],
  signal_definition_version: ["score_trade", "insider", "depth_wall"],
  regime_method: ["score_trade"],
  depth_tape_quality: ["depth_wall"],
};

export function cohortGroups(report: Pick<SsiIcCohortReport, "dimensions" | "factors" | "rows">): { dimension: string; cohort: string; factor: string }[] {
  return report.dimensions.flatMap((dimension) => {
    const cohorts = [...new Set(report.rows.filter((row) => row.dimension === dimension).map((row) => row.cohort))];
    return cohorts.flatMap((cohort) => (FACTORS_BY_DIMENSION[dimension] ?? ["score_trade"])
      .filter((factor) => report.factors.includes(factor))
      .map((factor) => ({ dimension, cohort, factor })));
  });
}
