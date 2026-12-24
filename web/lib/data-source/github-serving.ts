const ACTIVE_TTL_SECONDS = 5 * 60;

function baseUrl(): string {
  return (process.env.GITHUB_SERVING_BASE_URL
    ?? "https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/main/output/serving/current")
    .replace(/\/+$/, "");
}
function repositoryRawBaseUrl(): string {
  const deploymentSha = process.env.VERCEL_GIT_COMMIT_SHA;
  const deploymentRef = deploymentSha && /^[a-f0-9]{40}$/i.test(deploymentSha)
    ? deploymentSha
    : "main";
  return (process.env.GITHUB_REPOSITORY_RAW_BASE_URL
    ?? `https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/${deploymentRef}`)
    .replace(/\/+$/, "");
}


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

export async function fetchGitHubLedgerText(path: string): Promise<string> {
  const cleanPath = path.split("/").map(safeSegment).join("/");
  const response = await fetch(`${repositoryRawBaseUrl()}/${cleanPath}`, {
    cache: "force-cache",
    next: { revalidate: ACTIVE_TTL_SECONDS, tags: ["dashboard-data", "github-ledger"] },
  });
  if (response.status === 404) throw new GitHubFileNotFoundError(`GitHub ledger ${cleanPath} does not exist`);
  if (!response.ok) throw new Error(`GitHub ledger ${cleanPath} returned HTTP ${response.status}`);
  return response.text();
}
export async function fetchGitHubLedgerBytes(path: string): Promise<Uint8Array> {
  const cleanPath = path.split("/").map(safeSegment).join("/");
  const response = await fetch(repositoryRawBaseUrl() + "/" + cleanPath, {
    cache: "force-cache",
    next: { revalidate: ACTIVE_TTL_SECONDS, tags: ["dashboard-data", "github-ledger"] },
  });
  if (!response.ok) throw new Error("GitHub ledger " + cleanPath + " returned HTTP " + response.status);
  return new Uint8Array(await response.arrayBuffer());
}

// Tri thức sinh từ code Python và được CI kiểm (vd thư viện chỉ báo): đọc ở `main` để luôn mới
// mà không cần build lại web (vercel.json chỉ build khi `web/` hoặc `output/serving` đổi).
function mainRawBaseUrl(): string {
  return (process.env.GITHUB_MAIN_RAW_BASE_URL
    ?? "https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/main")
    .replace(/\/+$/, "");
}

export async function fetchGitHubMainJson<T>(path: string): Promise<T> {
  const cleanPath = path.split("/").map(safeSegment).join("/");
  const response = await fetch(`${mainRawBaseUrl()}/${cleanPath}`, {
    cache: "force-cache",
    next: { revalidate: ACTIVE_TTL_SECONDS, tags: ["github-main", `github-main-${cleanPath}`] },
  });
  if (!response.ok) throw new Error(`GitHub main ${cleanPath} returned HTTP ${response.status}`);
  return await response.json() as T;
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
