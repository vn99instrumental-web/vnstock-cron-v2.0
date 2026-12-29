import { dataStatusSummary, type DataStatusItem } from "@/components/data-status-panel";
import type { TodayPriceStat, TodaySignal } from "@/components/today-board";
import { getCompanyName } from "@/lib/company-names";
import type { SsiIntradayStability } from "@/lib/data-source/ssi-serving";
import { detailBreakdown } from "@/lib/display-fields";
import { hmVN } from "@/lib/format";
import { marketFallNote } from "@/lib/interpret";
import { ssiShortLabels } from "@/lib/ssi-profiles";
import { DeskShell } from "./desk-shell";
import { Icon } from "./icons";
import { IntradayAlert } from "./intraday-alert";
import { StaleAlert, StatusBar } from "./status-bar";
import { fullDate, sessionText, toNumber, versionNumber } from "./text";
import { TodayDesk } from "./today-desk";
import type { TodayRow } from "./today-rows";

/** Tab Hôm nay khi xem một bản của công thức v5. Dữ liệu do `today-page-view.tsx` đọc, cùng một đường với trang chung. */
export function TodayPage({ version, versions, trials, signals, prices, sources, missing, stability, updatedAt }: {
  version: string;
  /** Mọi bản, theo thứ tự pipeline khai báo. */
  versions: readonly string[];
  trials: readonly string[];
  signals: readonly TodaySignal[];
  prices: Readonly<Record<string, TodayPriceStat>>;
  sources: DataStatusItem[];
  /** Tên các phần dữ liệu chưa có ở lượt này. */
  missing: readonly string[];
  stability: SsiIntradayStability | null;
  updatedAt: string;
}) {
  const labels = ssiShortLabels(versions);
  const columns = [version, ...versions.filter((item) => item !== version)];
  const own = signals.filter((signal) => signal.scoring_version === version);
  const rows = todayRows(columns, signals, prices);
  const market = marketFallNote(own[0].breakdown ?? {});
  const inUse = versions.filter((item) => !trials.includes(item));
  const views = [
    ...columns.map((item) => ({ version: item, label: `Theo ${labels[item]}${trials.includes(item) ? " (chạy thử)" : ""}` })),
    { version: "", label: `Theo ${inUse.length} bản đang dùng` },
  ];
  const count = `${rows.length} mã`, status = dataStatusSummary(sources);
  return (
    <DeskShell tab="/today" version={version}>
      <StatusBar title={`Hôm nay, ${count} trên ${versions.length} bản chấm điểm`} lead={<b>{count}, {versions.length} bản chấm điểm</b>}
        facts={<>{sessionText(own, own[0].signal_date)}, cập nhật {hmVN(updatedAt)}<span className="source">{status.tone === "ok" ? <Icon name="check" /> : null}{status.text}</span></>}
        note={market ? `${versionNumber(labels[version])}: ${market}` : undefined}>
        <Stats rows={rows} names={columns.map((item) => labels[item])} compared={inUse.map((item) => columns.indexOf(item))} />
        <Sources items={sources} labels={labels} />
        <p>
          {missing.length ? `Chưa có dữ liệu: ${missing.join(", ")}. ` : ""}{market ? `${labels[version]}: ${market} ` : ""}
          Số liệu lấy từ SSI/FHSC và bộ tính riêng, tách khỏi Gen 6.
        </p>
      </StatusBar>
      <IntradayAlert stability={stability} versions={columns.map((item) => ({ version: item, label: labels[item] }))} />
      <StaleAlert updatedAt={updatedAt} />
      <TodayDesk rows={rows} names={columns.map((item) => labels[item])} version={version} views={views} />
    </DeskShell>
  );
}

function todayRows(columns: readonly string[], signals: readonly TodaySignal[], prices: Readonly<Record<string, TodayPriceStat>>): TodayRow[] {
  const bySymbol = new Map<string, Map<string, TodaySignal>>();
  for (const signal of signals) {
    const byVersion = bySymbol.get(signal.symbol) ?? new Map<string, TodaySignal>();
    const known = byVersion.get(signal.scoring_version);
    if (!known || (signal.snap_time ?? "") >= (known.snap_time ?? "")) byVersion.set(signal.scoring_version, signal);
    bySymbol.set(signal.symbol, byVersion);
  }
  return [...bySymbol].map(([symbol, byVersion]) => {
    const lines = columns.map((item) => byVersion.get(item)), own = lines[0]?.breakdown;
    return {
      symbol,
      company: getCompanyName(symbol),
      price: prices[symbol]?.price ?? null,
      changePct: prices[symbol]?.changePct ?? null,
      traded: lines.map((line) => toNumber(line?.breakdown?.adtv_bil)).find((value) => value != null) ?? null,
      calls: lines.map((line) => (line ? { score: toNumber(line.score_trade), decision: line.decision } : null)),
      detail: own ? detailBreakdown(own) : null,
    };
  });
}

function Stats({ rows, names, compared }: {
  rows: readonly TodayRow[]; names: readonly string[];
  /** Vị trí các bản đang dùng, không tính bản chạy thử. */
  compared: readonly number[];
}) {
  const buying = (index: number) => rows.filter((row) => row.calls[index]?.decision?.includes("BUY")).length;
  const agreed = rows.filter((row) => row.calls.every((call) => call?.decision?.includes("BUY"))).length;
  const same = rows.filter((row) => new Set(compared.map((index) => row.calls[index]?.decision ?? "")).size === 1 && row.calls[compared[0]]).length;
  const figures = [
    ...names.map((name, index) => ({ name: `${name} báo mua`, count: buying(index) })),
    { name: `Cả ${names.length} bản cùng báo mua`, count: agreed },
    { name: `${compared.length} bản đang dùng cùng khuyến nghị`, count: same },
  ];
  return <dl className="stats">{figures.map(({ name, count }) => <div key={name}><dt>{name}</dt><dd>{count}</dd></div>)}</dl>;
}

const TONE = { ok: "đúng hạn", warn: "cần theo dõi", stale: "đang trễ", unknown: "chưa xác định" } as const;

/** Từng nguồn cập nhật lúc nào. */
function Sources({ items, labels }: { items: readonly DataStatusItem[]; labels: Readonly<Record<string, string>> }) {
  return (
    <ul className="sources">
      {items.map(({ version, label, value, detail, tone }) => (
        <li key={label} title={detail}>{version ? `Lượt chấm ${labels[version]}` : label}: {fullDate(value)}, {TONE[tone]}</li>
      ))}
    </ul>
  );
}
