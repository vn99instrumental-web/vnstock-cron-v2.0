import { cache } from "react";

import {
  branchOf,
  createPoller,
  isCommit,
  LEDGER_BRANCH,
  lsRefsRequest,
  parseLsRefs,
  processWide,
  SCREEN_BRANCHES,
} from "@/lib/data-source/branch-heads";

const REPOSITORY = "vn99instrumental-web/vnstock-cron-v2.0";
// ADR-053: sổ và bản hiển thị v2/v4 đã rời bản hiện tại của `main`. Chúng ngừng ghi từ 11/2026 nên đọc ở đúng commit
// lưu trữ này, commit cuối còn đủ; nó nằm trong lịch sử `main` nên không mất.
export const LEGACY_ARCHIVE_REF = "bab9295113e108a9b778c58c8a04b21883f4ddee";
const ACTIVE_TTL_SECONDS = 5 * 60;
// File ở một commit không bao giờ đổi; bản mới nằm ở commit khác, tức địa chỉ khác.
const COMMIT_TTL_SECONDS = 30 * 24 * 60 * 60;
const HEAD_CHECK_MS = 15_000;
const HEAD_REMEMBERED_SECONDS = 15 * 60;
// Mọi lượt xem chờ chung một lần hỏi, nên kết nối treo phải có điểm dừng. Bình thường GitHub trả lời trong ~0,2 giây.
const HEAD_TIMEOUT_MS = 3_000;

function baseUrl(): string {
  return (process.env.GITHUB_SERVING_BASE_URL ?? repositoryFileUrl(LEGACY_ARCHIVE_REF, "output/serving/current"))
    .replace(/\/+$/, "");
}

/** ADR-052: hỏi commit mới nhất của mọi nhánh dashboard đọc, trong một câu trả lời, nên các nhánh luôn cùng thời điểm. */
async function askHeads(caching: Pick<RequestInit, "cache" | "next">): Promise<Map<string, string>> {
  const response = await fetch(`https://github.com/${REPOSITORY}.git/git-upload-pack`, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-git-upload-pack-request",
      Accept: "application/x-git-upload-pack-result",
      "Git-Protocol": "version=2",
    },
    body: lsRefsRequest([LEDGER_BRANCH, ...SCREEN_BRANCHES.map(({ branch }) => branch)]),
    signal: AbortSignal.timeout(HEAD_TIMEOUT_MS),
    ...caching,
  });
  if (!response.ok) throw new Error(`GitHub branch lookup returned HTTP ${response.status}`);
  const heads = parseLsRefs(await response.text());
  if (!heads.has(LEDGER_BRANCH)) throw new Error(`GitHub did not list branch ${LEDGER_BRANCH}`);
  return heads;
}

// Tạo ở lượt xem đầu tiên, không tạo lúc nạp module: có component trình duyệt nạp module này gián tiếp, và đoạn
// không dùng tới chỉ được bỏ khỏi gói gửi xuống trình duyệt khi việc nạp module không chạy gì.
const loadHeads = () => processWide("branch-heads", () => createPoller({
  read: () => askHeads({ cache: "no-store" }),
  // Next giữ câu trả lời này ngoài tiến trình. Máy chủ vừa bật đúng lúc GitHub hỏng vẫn biết commit gần nhất, và
  // file ở commit đó cũng đang được giữ, nên trang hiện số của lượt gần nhất thay vì báo lỗi.
  remembered: () => askHeads({ cache: "force-cache", next: { revalidate: HEAD_REMEMBERED_SECONDS } }),
  onError: (error) => console.warn("[data] không hỏi được commit mới nhất, dùng tiếp bản đang có:", String(error)),
  checkEveryMs: HEAD_CHECK_MS,
}))();

/**
 * Commit để đọc `path`: commit mới nhất của nhánh giữ file đó. Chưa biết commit thì trả tên nhánh: vẫn đọc được
 * số, chỉ chậm hơn tối đa 5 phút vì CDN giữ bản cũ theo tên nhánh.
 */
function refIn(heads: Map<string, string> | null, path: string): string {
  const branch = branchOf(path);
  return heads?.get(branch) ?? branch;
}

/** Commit mới nhất có `path`, chung cho cả tiến trình máy chủ. */
export async function latestRef(path: string): Promise<string> {
  return refIn(await loadHeads(), path);
}

/** Như trên, nhưng cả trang dùng đúng một câu trả lời kể cả khi pipeline vừa xuất bản lúc trang đang dựng. */
const pageHeads = /* @__PURE__ */ cache(loadHeads);

function safeSegment(value: string): string {
  if (!/^[A-Za-z0-9._-]+$/.test(value)) throw new Error("Invalid GitHub serving path segment");
  return value;
}

export async function fetchGitHubServing<T>(path: string): Promise<T> {
  const cleanPath = path.split("/").map(safeSegment).join("/");
  const response = await fetch(`${baseUrl()}/${cleanPath}`, {
    cache: "force-cache",
    next: {
      revalidate: ACTIVE_TTL_SECONDS,
      tags: ["dashboard-data", "github-serving", `github-serving-${cleanPath.split("/")[0]}`],
    },
  });
  if (!response.ok) throw new Error(`GitHub serving ${cleanPath} returned HTTP ${response.status}`);
  return await response.json() as T;
}
/** File không tồn tại, khác với lỗi mạng hay GitHub tạm hỏng. */
export class GitHubFileNotFoundError extends Error {}

/** Địa chỉ một file của repo ở `ref` (commit hoặc tên nhánh). */
export function repositoryFileUrl(ref: string, path: string): string {
  return `https://raw.githubusercontent.com/${REPOSITORY}/${ref}/${path.split("/").map(safeSegment).join("/")}`;
}

async function fetchRepositoryFile(path: string, ref?: string, timeoutMs?: number): Promise<Response> {
  const commit = ref ?? refIn(await pageHeads(), path);
  const response = await fetch(repositoryFileUrl(commit, path), {
    cache: "force-cache",
    next: isCommit(commit)
      ? { revalidate: COMMIT_TTL_SECONDS }
      : { revalidate: ACTIVE_TTL_SECONDS, tags: ["dashboard-data", "github-ledger"] },
    ...(timeoutMs ? { signal: AbortSignal.timeout(timeoutMs) } : {}),
  });
  if (response.status === 404) throw new GitHubFileNotFoundError(`GitHub ledger ${path} does not exist`);
  if (!response.ok) throw new Error(`GitHub ledger ${path} returned HTTP ${response.status}`);
  return response;
}

/** Đọc file của repo ở commit mới nhất, hoặc ở đúng `ref` khi trang phải khớp một bản đã chọn. */
export async function fetchGitHubLedgerText(path: string, ref?: string): Promise<string> {
  return (await fetchRepositoryFile(path, ref)).text();
}

export async function fetchGitHubLedgerBytes(path: string, ref?: string): Promise<Uint8Array> {
  return new Uint8Array(await (await fetchRepositoryFile(path, ref)).arrayBuffer());
}

/**
 * Đọc file JSON lớn qua bản nén mà pipeline ghi cạnh nó (`<path>.gz`): cache của Next từ chối mục trên 2 MB, nên
 * bản không nén phải tải lại từ GitHub ở mỗi lượt xem.
 */
export async function fetchPackedJson(path: string, ref?: string, timeoutMs?: number): Promise<unknown> {
  const { body } = await fetchRepositoryFile(`${path}.gz`, ref, timeoutMs);
  if (!body) throw new Error(`GitHub ledger ${path}.gz is empty`);
  return new Response(body.pipeThrough(new DecompressionStream("gzip"))).json();
}

export function parseJsonLines(text: string): Array<Record<string, unknown>> {
  return text.split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line) as Record<string, unknown>);
}


export interface GitHubMetadata {
  schema_version: 1 | 2;
  release_id: string;
  generated_at: string;
  runs: Record<string, {
    run_id: string;
    started_at: string;
    scoring_version: string;
    gate_version: string | null;
    universe_size: number | null;
    n_buy: number | null;
    health: unknown;
  }>;
  coverage?: Record<string, { min: string; max: string }>;
}

export interface GitHubTodaySnapshot {
  version: string;
  signal_date: string;
  run: GitHubMetadata["runs"][string];
  signals: Array<Record<string, unknown>>;
  status: {
    ohlc: Record<string, unknown> | null;
    outcome: Record<string, unknown> | null;
    ic: Record<string, unknown> | null;
  };
}

export interface GitHubBuySnapshot {
  version: string;
  latestBuy: Record<string, unknown> | null;
  newestRun: Record<string, unknown> | null;
  signals: Array<Record<string, unknown>>;
  runRow: Record<string, unknown> | null;
  expectancy: Array<Record<string, unknown>>;
  robustness: Array<Record<string, unknown>>;
  industryIC: Record<string, { ic: number | null; n: number }>;
}

export interface GitHubAnalysisSnapshot {
  version: string;
  results: Array<Record<string, unknown>>;
  corr: Array<Record<string, unknown>>;
  pairs: Array<Record<string, unknown>>;
  split: Array<Record<string, unknown>>;
  /** Cách pipeline đo kết quả: đủ bao nhiêu phiên, hai mốc chốt lời và cắt lỗ chuẩn (ADR-033). */
  definition?: Record<string, unknown>;
  /** ADR-074: chỉ file Phân tích của SSI có; web đọc qua `parsePlanOutcomes`. */
  plan_outcomes?: unknown;
}

export interface GitHubHistorySnapshot {
  version: string;
  rows: Array<Record<string, unknown>>;
  count: number;
  source_counts?: Record<string, number>;
}

export interface GitHubChartSnapshot {
  ohlc: Array<Record<string, unknown>>;
  signals: Array<Record<string, unknown>>;
  /** ADR-078: chỉ file chart của SSI có; web đọc qua `chartRecord`. */
  series?: unknown;
}

export const githubServing = {
  metadata: () => fetchGitHubServing<GitHubMetadata>("metadata.json"),
  today: (version: string) => fetchGitHubServing<GitHubTodaySnapshot>(`today/${safeSegment(version)}.json`),
  buy: (version: string) => fetchGitHubServing<GitHubBuySnapshot>(`buy/${safeSegment(version)}.json`),
  analysis: (version: string) => fetchGitHubServing<GitHubAnalysisSnapshot>(`analysis/${safeSegment(version)}.json`),
  history: (version: string) => fetchGitHubServing<GitHubHistorySnapshot>(`history/${safeSegment(version)}.json`),
  chart: (version: string, symbol: string) => fetchGitHubServing<GitHubChartSnapshot>(
    `charts/${safeSegment(version)}/${safeSegment(symbol.toUpperCase())}.json`,
  ),
};
