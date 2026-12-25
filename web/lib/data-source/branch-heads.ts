// ADR-052: web đọc số ở commit mới nhất của nhánh giữ số đó, không đọc ở commit đã dựng web.
// Commit là bất biến, nên mọi file của một trang đọc cùng một commit thì không bao giờ trộn hai lượt chạy.
// Không import gì để test chạy thẳng bằng Node (`npm test`).

/** Sổ cái, số gốc, cấu hình và các file trạng thái nhỏ. */
export const LEDGER_BRANCH = "main";
/**
 * ADR-054, ADR-055: màn hình của mỗi bộ tính nằm ở nhánh riêng, chỉ giữ bản mới nhất.
 * Khớp với `ENGINES` trong scripts/serving_branch.py (test kiểm).
 */
export const SCREEN_BRANCHES = [
  { folder: "output/serving/ssi/current/", branch: "serving-ssi" },
  { folder: "output/serving/vnstock6/", branch: "serving-gen6" },
] as const;

/** Nhánh giữ `path`. */
export function branchOf(path: string): string {
  return SCREEN_BRANCHES.find(({ folder }) => path.startsWith(folder))?.branch ?? LEDGER_BRANCH;
}

const COMMIT = /^[0-9a-f]{40}$/;

/** true khi `ref` là mã commit (nội dung không đổi được), false khi là tên nhánh. */
export function isCommit(ref: string): boolean {
  return COMMIT.test(ref);
}

function pktLine(text: string): string {
  return (text.length + 4).toString(16).padStart(4, "0") + text;
}

/**
 * Thân yêu cầu của `git ls-remote` (giao thức Git v2), chỉ hỏi các nhánh cần: trả lời khoảng 150 byte.
 * Không dùng `raw.githubusercontent.com/<tên nhánh>` để hỏi, vì CDN giữ bản cũ tới 5 phút.
 */
export function lsRefsRequest(branches: readonly string[]): string {
  return [
    pktLine("command=ls-refs\n"),
    pktLine("object-format=sha1"),
    "0001",
    ...branches.map((branch) => pktLine(`ref-prefix refs/heads/${branch}\n`)),
    "0000",
  ].join("");
}

/** Đọc câu trả lời của `ls-refs`: tên nhánh → commit mới nhất. */
export function parseLsRefs(text: string): Map<string, string> {
  const heads = new Map<string, string>();
  for (const [, commit, branch] of text.matchAll(/([0-9a-f]{40}) refs\/heads\/([^\s\0]+)/g)) heads.set(branch, commit);
  return heads;
}

export interface PollerSource<T> {
  /** Đọc giá trị mới; ném lỗi thì giữ giá trị đang có. */
  read: () => Promise<T>;
  /**
   * Giá trị nhớ ngoài tiến trình, chỉ dùng khi máy chủ vừa bật mà `read` lỗi. Vẫn được gọi ở mọi lần đọc, để
   * bản nhớ theo kịp bản mới.
   */
  remembered?: () => Promise<T>;
  /** Ghi lại một lần đọc lỗi, để nhật ký máy chủ cho biết nguồn từ chối bao nhiêu lần. */
  onError?: (error: unknown) => void;
  checkEveryMs: number;
  now?: () => number;
}

/**
 * Giữ một giá trị trong bộ nhớ máy chủ và đọc lại tối đa một lần mỗi `checkEveryMs`. Các lượt xem đến
 * cùng lúc chờ chung một lần đọc. Trả null khi chưa đọc được lần nào và cũng không có bản nhớ.
 */
export function createPoller<T>({ read, remembered, onError, checkEveryMs, now = Date.now }: PollerSource<T>): () => Promise<T | null> {
  let current: T | null = null;
  let nextCheckAt = 0;
  let reading: Promise<void> | null = null;

  async function refresh(): Promise<void> {
    const kept = remembered?.().catch(() => null);
    try {
      current = await read();
    } catch (error) {
      onError?.(error);
      current ??= await kept ?? null;
    }
    nextCheckAt = now() + checkEveryMs;
  }

  return async function load(): Promise<T | null> {
    if (!reading && now() >= nextCheckAt) reading = refresh().finally(() => { reading = null; });
    if (reading) await reading;
    return current;
  };
}

/**
 * Một bản duy nhất cho cả tiến trình máy chủ. Next đóng gói trang và API thành hai nhóm riêng, mỗi nhóm có
 * bản sao riêng của từng module; không dùng chung thì mở biểu đồ lần đầu phải tải lại bundle mà trang đã có.
 */
export function processWide<T>(name: string, create: () => T): T {
  const shared = globalThis as unknown as Record<symbol, T | undefined>;
  return shared[Symbol.for(`vnstock-web.${name}`)] ??= create();
}
