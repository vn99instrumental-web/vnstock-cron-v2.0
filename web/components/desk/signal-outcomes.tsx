import type { SignalResult } from "@/components/analysis-board";
import { fiveDayReturns, scoreBuckets, tallyOutcomes, type OutcomeTarget } from "@/lib/signal-results";
import { reachScale } from "./scales";
import { decimal, percent, signTone } from "./text";

/** Mốc chốt lời và cắt lỗ chuẩn mà pipeline dùng để đo, kèm nhãn "+3% / −3%". */
export interface OutcomeOption { key: OutcomeTarget; label: string }

/** Ô chọn mốc chốt lời, cắt lỗ. */
export function OutcomeSwitch({ options, value, onChange }: { options: readonly OutcomeOption[]; value: OutcomeTarget; onChange: (next: OutcomeTarget) => void }) {
  return (
    <div className="seg" role="group" aria-label="Mốc chốt lời và cắt lỗ">
      {options.map(({ key, label }) => <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>{label}</button>)}
    </div>
  );
}

/** Lời lỗ sau 5 phiên trên một trục: từ mức lỗ sâu nhất tới mức lời cao nhất trung bình, có trung bình và median. */
export function Reach({ returns, span }: { returns: ReturnType<typeof fiveDayReturns>; span: number }) {
  const { n, mean, median, winRate, mfe, mae } = returns;
  if (mean == null || median == null) return <p className="soft">Chưa tín hiệu nào đủ 5 phiên.</p>;
  const lead = <p className="soft">Lời 5 phiên của {decimal(n, 0)} tín hiệu. Có lời: <b>{decimal(winRate, 1)}%</b></p>;
  if (mfe == null || mae == null) {
    return (
      <>
        {lead}
        <dl className="stats spaced">
          {[["Trung bình", mean], ["Median", median]].map(([name, value]) => (
            <div key={name}><dt>{name}</dt><dd className={signTone(Number(value))}>{percent(Number(value), 2)}</dd></div>
          ))}
        </dl>
        <p className="soft">Mức lời cao nhất (MFE) và lỗ sâu nhất (MAE) có sau khoảng {span} phiên.</p>
      </>
    );
  }
  const at = reachScale([mae, mean, median, mfe]);
  // Hai nhãn ở giữa quay lưng vào nhau để không đè lên nhau dù trung bình và median sát nhau.
  const [left, right] = mean <= median ? [{ name: "Trung bình", value: mean }, { name: "Median", value: median }] : [{ name: "Median", value: median }, { name: "Trung bình", value: mean }];
  const mark = (name: string, value: number, place: string) => (
    <div className={place} style={{ left: `${at(value)}%` }}><b className={signTone(value)}>{percent(value, 2)}</b><span>{name}</span></div>
  );
  return (
    <>
      {lead}
      <div className="reach">
        <i className="bar" style={{ left: `${at(mae)}%`, width: `${at(mfe) - at(mae)}%` }} />
        <span className="origin" style={{ left: `${at(0)}%` }}>0%</span>
        {mark("MAE trung bình", mae, "far")}
        {mark(left.name, left.value, "mid before")}
        {mark(right.name, right.value, "mid")}
        {mark("MFE trung bình", mfe, "far")}
      </div>
      <p className="soft">MFE là mức lời cao nhất, MAE là mức lỗ sâu nhất trong lúc theo dõi, tính trung bình mọi tín hiệu.</p>
    </>
  );
}

const PARTS = [
  { key: "tp", name: "Chạm TP" }, { key: "open", name: "Chưa chạm" }, { key: "sl", name: "Chạm SL" }, { key: "pending", name: "Đang chờ" },
] as const;

/** Chạm chốt lời hay cắt lỗ trước: mỗi hàng một loại khuyến nghị, chia theo phần trăm tín hiệu. */
export function OutcomeShares({ rows, target }: { rows: readonly SignalResult[]; target: OutcomeTarget }) {
  const groups = [
    { name: "Mọi tín hiệu mua", rows, ready: "đủ kết quả" },
    ...["BUY", "STRONG BUY"].map((decision) => ({ name: decision, rows: rows.filter((row) => row.decision === decision), ready: "đủ" })),
  ].filter((group) => group.rows.length);
  return (
    <>
      <ul className="keys">{PARTS.map(({ key, name }) => <li key={key}><i className={key} />{name}</li>)}</ul>
      {groups.map((group) => {
        const count = tallyOutcomes(group.rows, target), all = count.n + count.pending;
        const parts = PARTS.map((part) => ({ ...part, count: count[part.key], share: Math.round((100 * count[part.key]) / all) })).filter((part) => part.count);
        return (
          <div className="outcome" key={group.name}>
            <div><b>{group.name}</b>{decimal(count.n, 0)} {group.ready}{count.pending ? `, ${decimal(count.pending, 0)} chờ` : ""}</div>
            <div className="stack" role="img" aria-label={parts.map((part) => `${part.name} ${part.share}%`).join(", ")}>
              {parts.map((part) => <span key={part.key} className={part.key} style={{ flexGrow: part.count }} title={`${part.name}: ${decimal(part.count, 0)} tín hiệu (${part.share}%)`}>{part.share > 5 ? `${part.share}%` : part.share}</span>)}
            </div>
          </div>
        );
      })}
    </>
  );
}

const BUCKET_NAMES = ["Điểm thấp", "Nhóm 2", "Nhóm 3", "Nhóm 4", "Điểm cao"];
/** Bậc cao bao nhiêu điểm ảnh cho mỗi 1% lời lỗ, và tổng chiều cao tối đa của phần lời với phần lỗ. */
const PX_PER_PERCENT = 40, TALLEST = 96;

/** Lời 5 phiên trung bình của 5 nhóm điểm, cùng một mốc 0. */
export function ScoreSteps({ rows }: { rows: readonly SignalResult[] }) {
  const buckets = scoreBuckets(rows);
  const gain = Math.max(0, ...buckets.map((bucket) => bucket.avgRet ?? 0)), loss = Math.max(0, ...buckets.map((bucket) => -(bucket.avgRet ?? 0)));
  const px = Math.min(PX_PER_PERCENT, TALLEST / Math.max(0.01, gain + loss));
  return (
    <div className="buckets">
      {buckets.map(({ rank, n, avgRet, winRate }) => {
        const value = avgRet ?? 0;
        return (
          <div key={rank}>
            <span className="name">{BUCKET_NAMES[rank - 1]}</span>
            {gain ? <span className="rise" style={{ height: gain * px }}><i style={{ height: Math.max(0, value) * px }} /></span> : null}
            <span className="fall"><i style={{ height: Math.max(0, -value) * px }} /></span>
            <b className={signTone(value)}>{percent(avgRet, 2)}</b>
            <span>thắng {decimal(winRate, 0)}%</span>
            <span>n={decimal(n, 0)}</span>
          </div>
        );
      })}
    </div>
  );
}
