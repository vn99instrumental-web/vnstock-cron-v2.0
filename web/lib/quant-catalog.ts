// Thư viện chỉ báo (ADR-038): đọc foundation/quant/catalog.json do Python sinh ra
// (`python -m scripts.ssi_quant catalog --write`, CI kiểm không lệch code/spec/golden).
// File này CHỈ đọc và trình bày: không tính lại công thức nào bằng TS.
import { fetchGitHubLedgerText } from "@/lib/data-source/github-serving";

export const QUANT_CATALOG_PATH = "foundation/quant/catalog.json";
export const QUANT_CATALOG_SCHEMA = 1;
const REPOSITORY_BLOB = "https://github.com/vn99instrumental-web/vnstock-cron-v2.0/blob/main";

export type QuantStatus = "implemented" | "partial" | "planned" | "not_needed";
export type QuantParityStatus = "matched" | "known_diff" | "indirect" | "reference_only" | "not_captured" | "not_applicable";

export interface QuantParam {
  name: string;
  default?: unknown;
  required?: boolean;
}

export interface QuantEntry {
  id: string;
  group: string;
  group_label: string;
  name: string;
  title?: string;
  status: QuantStatus;
  category?: string;
  summary: string;
  spec?: string;
  inputs?: string[];
  data?: string;
  params?: QuantParam[];
  returns: string;
  unit?: string;
  reference?: string;
  confidence?: string;
  outputs?: Array<{ name: string; first: number | null }>;
  extra?: Record<string, unknown>;
  parity: { status: QuantParityStatus; answers?: string[]; note?: string };
  usage: {
    stage: string;
    gen6?: string;
    // ADR-040: file "config/ssi_features.json" = production gọi thư viện; file
    // "scripts/ssi_raw_features.py" (stage "own_code") = code riêng của SSI.
    production_fields?: Array<{ field: string; file: string; note: string; stage?: string }>;
  };
}

export interface QuantGroupCoverage {
  key: string;
  label: string;
  spec: string;
  entries: number;
  implemented: number;
  partial: number;
  planned: number;
  not_needed: number;
  matched: number;
  known_diff: number;
  indirect: number;
  not_captured: number;
  reference_only: number;
  reference_total: number;
  reference_source: string;
}

export interface QuantCatalog {
  schema_version: number;
  framework_version: string;
  generated_by: string;
  reference: {
    package: string;
    version: string;
    golden: string;
    captured_at: string | null;
    raw_release_id: string | null;
    supplements: Record<string, string>;
  };
  rule: string;
  library_importers: string[];
  labels: {
    status: Record<string, string>;
    parity: Record<string, string>;
    stage: Record<string, string>;
    confidence: Record<string, string>;
    returns: Record<string, string>;
    inputs: Record<string, string>;
  };
  groups: QuantGroupCoverage[];
  totals: Record<string, number>;
  entries: QuantEntry[];
}

/** Phần nhẹ của một mục, đủ cho danh sách + bộ lọc phía trình duyệt. */
export interface QuantListItem {
  id: string;
  group: string;
  groupLabel: string;
  name: string;
  title: string | null;
  category: string;
  summary: string;
  status: QuantStatus;
  parity: QuantParityStatus;
  gen6: boolean;
  production: boolean;
  ssi: boolean;
}

export async function getQuantCatalog(): Promise<QuantCatalog> {
  const catalog = JSON.parse(await fetchGitHubLedgerText(QUANT_CATALOG_PATH)) as QuantCatalog;
  if (!catalog || catalog.schema_version !== QUANT_CATALOG_SCHEMA || !Array.isArray(catalog.entries)) {
    throw new Error(`Quant catalog schema ${String(catalog?.schema_version)} is not ${QUANT_CATALOG_SCHEMA}`);
  }
  return catalog;
}

export function toListItems(catalog: QuantCatalog): QuantListItem[] {
  return catalog.entries.map((entry) => ({
    id: entry.id,
    group: entry.group,
    groupLabel: entry.group_label,
    name: entry.name,
    title: entry.title ?? null,
    category: entry.category ?? "",
    summary: entry.summary,
    status: entry.status,
    parity: entry.parity.status,
    gen6: Boolean(entry.usage.gen6),
    production: Boolean(entry.usage.production_fields?.length),
    ssi: entry.usage.stage === "production",
  }));
}

const ENTRY_ID = /^[a-z]+\.[A-Za-z0-9_]+$/;

export function isEntryId(value: string): boolean {
  return ENTRY_ID.test(value);
}

/** Link GitHub tới mục spec; chỉ nhận đường dẫn trong foundation/quant/spec. */
export function specUrl(spec: string | undefined): string | null {
  if (!spec) return null;
  const [file, anchor = ""] = spec.split("#", 2);
  if (!/^foundation\/quant\/spec\/[a-z0-9_-]+\.md$/.test(file)) return null;
  return `${REPOSITORY_BLOB}/${file}${anchor ? `#${encodeURIComponent(anchor)}` : ""}`;
}

function pythonLiteral(value: unknown): string {
  if (value === null || value === undefined) return "None";
  if (value === true) return "True";
  if (value === false) return "False";
  if (typeof value === "string") return JSON.stringify(value);
  return JSON.stringify(value);
}

/** Đoạn code gọi hàm qua registry (chuỗi hiển thị, không chạy). */
export function pythonSnippet(entry: QuantEntry): string | null {
  if (entry.status !== "implemented" && entry.status !== "partial") return null;
  const params = (entry.params ?? []).filter((param) => !param.required)
    .map((param) => `${param.name}=${pythonLiteral(param.default)}`);
  const lines = ["from scripts.ssi_quant import registry as q"];
  let args: string[];
  if (entry.data) {
    lines.push(`data = q.ssi_data("HPG")  # nến, VN-Index, BCTC từ release SSI mới nhất`);
    args = ["data", ...extraArguments(entry)];
  } else {
    args = entry.inputs ?? [];
  }
  lines.push(`q.compute(${[JSON.stringify(entry.id), ...args, ...params].join(", ")})`);
  return lines.join("\n");
}

function extraArguments(entry: QuantEntry): string[] {
  // Các đối số bắt buộc ssi_data không cấp (vd tín hiệu mua/bán của backtest.run).
  if (entry.id === "backtest.run") return ["entries", "exits"];
  return [];
}

export function cliSnippet(entry: QuantEntry): string | null {
  if (!entry.data || (entry.status !== "implemented" && entry.status !== "partial")) return null;
  if (entry.id === "backtest.run") return null;
  const first = (entry.params ?? []).find((param) => !param.required);
  const param = first ? ` --param ${first.name}=${JSON.stringify(first.default)}` : "";
  return `python -m scripts.ssi_quant compute ${entry.id} --symbol HPG${param}`;
}

export const FA_TEMPLATE_LABELS: Record<string, string> = {
  dn: "Doanh nghiệp",
  tctd: "Ngân hàng (TCTD)",
  ctck: "Công ty chứng khoán",
  dnpnt: "Bảo hiểm (DNPNT)",
};

export const DATA_ROLE_LABELS: Record<string, string> = {
  bars: "Nến ngày của mã",
  "bars+benchmark": "Nến ngày + VN-Index cùng ngày",
  close: "Giá đóng cửa",
  returns: "Lợi suất ngày",
  "returns+benchmark": "Lợi suất mã + lợi suất VN-Index cùng phiên",
  "returns+value": "Lợi suất + giá trị giao dịch",
  book: "Báo cáo tài chính + giá + số cổ phiếu",
};

/** Bỏ dấu tiếng Việt + chữ thường, để tìm "dong luong" ra "động lượng". */
export function foldText(value: string): string {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();
}
