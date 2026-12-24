import { cache } from "react";

import { createPoller, isCommit, lsRefsRequest, parseLsRefs, processWide } from "@/lib/data-source/branch-heads";

const REPOSITORY = "vn99instrumental-web/vnstock-cron-v2.0";
// ADR-052: nhánh pipeline ghi số. Web đọc file ở commit mới nhất của nhánh này, không ở commit đã dựng web.
const DATA_BRANCH = "main";
// ADR-053: sổ và bản hiển thị v2/v4 đã rời bản hiện tại của `main`. Chúng ngừng ghi từ 11/2026 nên đọc ở đúng commit
// lưu trữ này, commit cuối còn đủ; nó nằm trong lịch sử `main` nên không mất.
export const LEGACY_ARCHIVE_REF = "bab9295113e108a9b778c58c8a04b21883f4ddee";
const ACTIVE_TTL_SECONDS = 5 * 60;
// File ở một commit không bao giờ đổi; bản mới nằm ở commit khác, tức địa chỉ khác.
const COMMIT_TTL_SECONDS = 30 * 24 * 60 * 60;
const HEAD_CHECK_MS = 15_000;
// Mọi lượt xem chờ chung một lần hỏi, nên kết nối treo phải có điểm dừng. Bình thường GitHub trả lời trong ~0,2 giây.
const HEAD_TIMEOUT_MS = 3_000;

function baseUrl(): string {
  return (process.env.GITHUB_SERVING_BASE_URL ?? repositoryFileUrl(LEGACY_ARCHIVE_REF, "output/serving/current"))
    .replace(/\/+$/, "");
}

// Tạo ở lượt xem đầu tiên, không tạo lúc nạp module: có component trình duyệt nạp module này gián tiếp, và đoạn
// không dùng tới chỉ được bỏ khỏi gói gửi xuống trình duyệt khi việc nạp module không chạy gì.
const loadHeads = () => processWide("branch-heads", () => createPoller({
  read: async () => {
    const response = await fetch(`https://github.com/${REPOSITORY}.git/git-upload-pack`, {
      method: "POST",
      headers: {
        "Content-Type": "application/x-git-upload-pack-request",
        Accept: "application/x-git-upload-pack-result",
        "Git-Protocol": "version=2",
      },
      body: lsRefsRequest([DATA_BRANCH]),
      cache: "no-store",
      signal: AbortSignal.timeout(HEAD_TIMEOUT_MS),
    });
    if (!response.ok) throw new Error(`GitHub branch lookup returned HTTP ${response.status}`);
    const heads = parseLsRefs(await response.text());
    if (!heads.has(DATA_BRANCH)) throw new Error(`GitHub did not list branch ${DATA_BRANCH}`);
    return heads;
  },
  onError: (error) => console.warn("[data] không hỏi được commit mới nhất, dùng tiếp bản đang có:", String(error)),
  checkEveryMs: HEAD_CHECK_MS,
}))();

/**
 * Commit mới nhất của nhánh dữ liệu, chung cho cả tiến trình máy chủ. Chưa hỏi được GitHub lần nào thì trả
 * tên nhánh: vẫn đọc được số, chỉ chậm hơn tối đa 5 phút vì CDN giữ bản cũ theo tên nhánh.
 */
export async function latestPublishedRef(): Promise<string> {
  return (await loadHeads())?.get(DATA_BRANCH) ?? DATA_BRANCH;
}

/** Như trên, nhưng cả trang dùng đúng một commit kể cả khi pipeline vừa xuất bản lúc trang đang dựng. */
export const publishedRef = /* @__PURE__ */ cache(latestPublishedRef);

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

async function fetchRepositoryFile(path: string, ref?: string): Promise<Response> {
  const commit = ref ?? await publishedRef();
  const response = await fetch(repositoryFileUrl(commit, path), {
    cache: "force-cache",
    next: isCommit(commit)
      ? { revalidate: COMMIT_TTL_SECONDS }
      : { revalidate: ACTIVE_TTL_SECONDS, tags: ["dashboard-data", "github-ledger"] },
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
