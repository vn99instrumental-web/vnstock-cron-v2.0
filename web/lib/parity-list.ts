// ADR-072: những số được so giữa Gen 6 và SSI chỉ khai báo một lần, ở config/gen6_ssi_parity.json, dùng chung với bước
// đo Python (scripts/validate_gen6_ssi_parity.py). Web đọc danh sách đó, không chép lại.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { SsiGen6View } from "@/lib/data-source/gen6-equivalent";

type Values = Readonly<Record<string, unknown>>;

export interface ParityGroup {
  id: string;
  label: string;
  /** Nhóm gồm những gì, viết cho người đọc. */
  includes: string;
  fields: string[];
}

export interface ParityList {
  groups: ParityGroup[];
  signals: string[];
  /** Mọi số ngoài tín hiệu và điểm. `when` là điều kiện để được so, giải thích ngay trong file danh sách. */
  numbers: Array<{ when: string | null; fields: string[] }>;
  notCompared: Array<{ reason: string; fields: string[] }>;
  tolerance: number;
  toleranceByField: Record<string, number>;
}

/** Bước đo Python ghi lại lần đo gần nhất đã so được những gì. */
export interface ParityScope {
  market_signal_date: string | null;
  cadence: string | null;
  failure_count: number;
  fields: number;
  pairs: number;
  by_group: Record<string, number>;
  empty_fields: string[];
  unlisted_fields: string[];
  unpaired_ssi_profiles: string[];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function record(value: unknown): Record<string, unknown> {
  return isRecord(value) ? value : {};
}

function isNames(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string" && item !== "");
}

function names(value: unknown): string[] {
  return isNames(value) ? value : [];
}

function counts(value: unknown): Record<string, number> {
  return Object.fromEntries(Object.entries(record(value)).filter((item): item is [string, number] => typeof item[1] === "number"));
}

export function parseParityList(value: unknown): ParityList {
  const invalid = () => new Error("Danh sách số được so giữa Gen 6 và SSI không đúng định dạng");
  if (!isRecord(value) || value.schema_version !== 1 || typeof value.tolerance !== "number"
    || !Array.isArray(value.groups) || !Array.isArray(value.not_compared)) throw invalid();
  const numbers: ParityList["numbers"] = [];
  const groups = value.groups.map((group: unknown): ParityGroup => {
    if (!isRecord(group) || typeof group.id !== "string" || typeof group.label !== "string"
      || typeof group.includes !== "string" || !Array.isArray(group.sets)) throw invalid();
    const sets = group.sets.map((set: unknown) => {
      if (!isRecord(set) || !isNames(set.fields) || !(set.when === undefined || typeof set.when === "string")) throw invalid();
      return { when: set.when ?? null, fields: set.fields };
    });
    if (group.id !== "signals" && group.id !== "scores") numbers.push(...sets);
    return { id: group.id, label: group.label, includes: group.includes, fields: sets.flatMap((set) => set.fields) };
  });
  const signals = groups.find((group) => group.id === "signals")?.fields;
  if (!signals?.length || !numbers.length) throw invalid();
  return {
    groups,
    signals,
    numbers,
    notCompared: value.not_compared.map((item: unknown) => {
      if (!isRecord(item) || typeof item.reason !== "string" || !isNames(item.fields)) throw invalid();
      return { reason: item.reason, fields: item.fields };
    }),
    tolerance: value.tolerance,
    toleranceByField: counts(value.tolerance_by_field),
  };
}

/** null khi lần đo gần nhất chưa ghi phạm vi (trước ADR-072). */
export function parseParityScope(value: unknown): ParityScope | null {
  if (!isRecord(value) || typeof value.fields !== "number" || typeof value.pairs !== "number") return null;
  return {
    market_signal_date: typeof value.market_signal_date === "string" ? value.market_signal_date : null,
    cadence: typeof value.cadence === "string" ? value.cadence : null,
    failure_count: typeof value.failure_count === "number" ? value.failure_count : 0,
    fields: value.fields,
    pairs: value.pairs,
    by_group: counts(value.by_group),
    empty_fields: names(value.empty_fields),
    unlisted_fields: names(value.unlisted_fields),
    unpaired_ssi_profiles: names(value.unpaired_ssi_profiles),
  };
}

export function sameValue(left: unknown, right: unknown, tolerance = 1e-6): boolean {
  if (left == null || right == null) return left == null && right == null;
  if (typeof left === "number" && typeof right === "number") {
    return Number.isFinite(left) && Number.isFinite(right) && Math.abs(left - right) <= tolerance;
  }
  return left === right;
}

export interface RowComparison {
  signals: string[];
  scores: string[];
  decision: boolean;
  /** Tên các số khác bị lệch. */
  numbers: string[];
  /** Mọi mục đã so ở dòng này. */
  compared: string[];
}

/**
 * So một mã giữa hai bộ tính theo danh sách. `view` là số SSI theo định nghĩa mà Gen 6 khai báo.
 * Bình thường mục chỉ một bên có là lệch. `carriedByBoth`: chỉ so mục cả hai dòng cùng mang, dùng cho bảng Mua, vì
 * dòng của bảng đó gọn hơn dòng bảng Hôm nay (nơi mọi mục đã được so).
 */
export function compareRows(
  list: ParityList, gen6Row: Values, ssiRow: Values, view: SsiGen6View, { carriedByBoth = false } = {},
): RowComparison {
  const gen6 = { ...gen6Row, ...record(gen6Row.breakdown) };
  const ssi = { ...ssiRow, ...record(ssiRow.breakdown) };
  const [gen6Definitions, ssiDefinitions] = [record(gen6.signal_definitions), record(ssi.signal_definitions)];
  const applies = (when: string | null) => {
    if (when === null) return true;
    if (when === "buy") return gen6Row.decision === "BUY" || gen6Row.decision === "STRONG BUY";
    if (when === "same_definitions") return view.basis === "production";
    return gen6Definitions[when] != null && gen6Definitions[when] === ssiDefinitions[when];
  };
  const numbers = list.numbers.filter((set) => applies(set.when)).flatMap((set) => set.fields)
    .filter((name) => !carriedByBoth || (name in gen6 && name in ssi));
  return {
    signals: list.signals.filter((name) => !sameValue(gen6[`s_${name}`], view.signal(name))),
    scores: (["score_trade", "score_hold"] as const).filter((name) => !sameValue(gen6[name], view[name])),
    decision: gen6Row.decision !== view.decision,
    numbers: [
      ...(["confidence", "n_aligned"] as const).filter((name) => !sameValue(gen6Row[name], view[name])),
      ...numbers.filter((name) => !sameValue(gen6[name], ssi[name], list.toleranceByField[name] ?? list.tolerance)),
    ],
    compared: [...list.signals, "score_trade", "score_hold", "decision", "confidence", "n_aligned", ...numbers],
  };
}
