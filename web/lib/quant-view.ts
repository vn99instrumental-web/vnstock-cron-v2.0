// Phần trình bày của Thư viện chỉ báo: tên gọi, tìm kiếm, tách công thức. Hàm thuần, chạy được cả ở
// trình duyệt lẫn trong `npm test`; không tải dữ liệu và không tính lại chỉ báo nào.
import type { QuantCatalog, QuantEntry, QuantListItem } from "./quant-catalog";

/** Bỏ dấu tiếng Việt + chữ thường, để tìm "dong luong" ra "động lượng". */
export function foldText(value: string): string {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();
}

/** Tên quốc tế để hiện cạnh tên thường gọi; bỏ qua khi tên thường gọi đã chứa sẵn ("Supertrend – …"). */
export function englishName(entry: Pick<QuantEntry, "title" | "title_en">): string | null {
  const { title = "", title_en: english } = entry;
  return english && !foldText(title).includes(foldText(english)) ? english : null;
}

/** Phần gọi tắt của tên: "RSI – Chỉ số sức mạnh tương đối" → "RSI". */
export function shortTitle(title: string): string {
  return title.split(" – ")[0];
}

export interface QuantSearchText {
  exact: string[];
  names: string;
  all: string;
}

export function searchText(item: QuantListItem): QuantSearchText {
  const names = foldText([item.id, item.id.replace(/[._]/g, " "), item.title, item.titleEn ?? ""].join(" "));
  return {
    exact: [item.id, item.name, shortTitle(item.title), item.titleEn ?? item.title].map(foldText),
    names,
    all: `${names} ${foldText([item.text, item.category, item.groupLabel].join(" "))}`,
  };
}

/**
 * Mức khớp với ô tìm, số nhỏ đứng trước; null = không khớp (phải có đủ mọi từ).
 * 0: đúng tên hoặc mã · 1: các từ mở đầu một từ trong tên · 2: nằm trong tên · 3: chỉ có trong định nghĩa hoặc nhóm.
 */
function searchRank(text: QuantSearchText, words: string[]): number | null {
  if (!words.every((word) => text.all.includes(word))) return null;
  if (text.exact.includes(words.join(" "))) return 0;
  if (words.every((word) => ` ${text.names}`.includes(` ${word}`))) return 1;
  return words.every((word) => text.names.includes(word)) ? 2 : 3;
}

/** Mục khớp ô tìm (không cần gõ dấu), mục trúng tên đứng trước; cùng mức hoặc ô trống thì giữ thứ tự thư viện. */
export function searchItems(items: QuantListItem[], texts: QuantSearchText[], query: string): QuantListItem[] {
  const words = foldText(query).split(/\s+/).filter(Boolean);
  if (!words.length) return items;
  const matches = items.flatMap((item, index) => {
    const rank = searchRank(texts[index], words);
    return rank === null ? [] : [{ item, rank }];
  });
  return matches.sort((a, b) => a.rank - b.rank).map((match) => match.item);
}

/** Công thức nhiều bước → mỗi bước một dòng: tách ở dấu ";" nằm ngoài `…`. */
export function formulaSteps(summary: string): string[] {
  const steps = [""];
  summary.split("`").forEach((part, index) => {
    if (index % 2 === 1) {
      steps[steps.length - 1] += `\`${part}\``;
      return;
    }
    const pieces = part.split(/;\s+/);
    steps[steps.length - 1] += pieces[0];
    steps.push(...pieces.slice(1));
  });
  return steps.map((step) => step.trim()).filter(Boolean);
}

export function toListItems(catalog: QuantCatalog): QuantListItem[] {
  return catalog.entries.map((entry) => ({
    id: entry.id,
    group: entry.group,
    groupLabel: entry.group_label,
    name: entry.name,
    title: entry.title ?? entry.name,
    titleEn: englishName(entry),
    text: entry.plain ?? entry.summary,
    category: entry.category ?? "",
    status: entry.status,
    parity: entry.parity.status,
    gen6: Boolean(entry.usage.gen6),
    production: isProduction(entry),
    ssi: entry.usage.stage === "production",
    trial: entry.usage.stage === "shadow",
  }));
}

/** Vài con số tóm tắt thư viện: bao nhiêu hàm có thể tính, đang gọi, chạy thử, và Gen 6 thay được bao nhiêu. */
export function libraryFigures(catalog: Pick<QuantCatalog, "totals">, items: readonly QuantListItem[]) {
  const gen6 = items.filter((item) => item.gen6);
  return {
    available: (catalog.totals.implemented ?? 0) + (catalog.totals.partial ?? 0),
    ssiCalls: items.filter((item) => item.ssi).length,
    trialCalls: items.filter((item) => item.trial).length,
    gen6: gen6.length,
    gen6Matched: gen6.filter((item) => item.parity === "matched").length,
  };
}

/** Có trường bản chính đang dùng; trường chỉ chạy thử thì không tính. */
export function isProduction(entry: Pick<QuantEntry, "usage">): boolean {
  return Boolean(entry.usage.production_fields?.some((field) => field.stage !== "shadow"));
}
