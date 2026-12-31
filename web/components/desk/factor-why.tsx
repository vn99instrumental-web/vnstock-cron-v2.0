import type { ReactNode } from "react";
import { flushSync } from "react-dom";
import { factorGroupViews, shareText, type FactorGroupView, type GroupMemberView } from "@/lib/interpret";
import type { BuyBreakdown } from "@/lib/display-fields";
import { ToneShape } from "./light-mark";
import { contributionBars, scoreStrip, type Bar, type ScoreMark } from "./scales";
import { decimal, groupName, localText, measureValue, pointTone, signed, toNumber } from "./text";

/** Một nhóm yếu tố và số điểm nó góp vào điểm của mã. */
export interface WhyGroup {
  view: FactorGroupView;
  /** Tên tiếng Việt, bỏ phần tiếng Anh trong ngoặc. */
  name: string;
  /** null: pipeline không tính nhóm này vào điểm ở lượt này. */
  points: number | null;
  bar: Bar;
}

/** Các nhóm của một dòng, góp nhiều điểm nhất đứng trước. Số điểm lấy thẳng từ dòng dữ liệu, web không tính lại. */
export function whyGroups(row: BuyBreakdown): { zero: number; groups: WhyGroup[] } {
  const views = factorGroupViews(row).map((view) => ({
    view, name: groupName(view.label), points: toNumber(row[`points_${view.key}` as keyof BuyBreakdown]),
  }));
  views.sort((a, b) => (b.points ?? -Infinity) - (a.points ?? -Infinity) || 0);
  const { zero, bars } = contributionBars(views.map(({ points }) => points));
  return { zero, groups: views.map((view, index) => ({ ...view, bar: bars[index] })) };
}

const SIDE = {
  buy: { name: "mua", color: "var(--up)", width: 1.6 },
  neutral: { name: "trung tính", color: "var(--minus)", width: 1.2 },
  sell: { name: "bán", color: "var(--down)", width: 1.6 },
} as const;

/** Mã đang xem đứng đâu giữa mọi mã của lượt này, theo điểm. */
function ScoreStrip({ symbol, score, marks }: { symbol: string; score: number; marks: readonly ScoreMark[] }) {
  const { at, sides } = scoreStrip(marks);
  return (
    <div className="score-strip" role="img" aria-label={`Vị trí của ${symbol} trong ${marks.length} mã, theo điểm`}>
      <svg width="100%" height={14} viewBox="0 0 100 1" preserveAspectRatio="none" aria-hidden="true">
        {(["neutral", "sell", "buy"] as const).map((side) => (
          <path key={side} className="line" stroke={SIDE[side].color} strokeWidth={SIDE[side].width} opacity={side === "neutral" ? 0.6 : 1}
            d={marks.filter((mark) => mark.side === side).map((mark) => `M${at(mark.score)} 0V1`).join("")} />
        ))}
      </svg>
      <span className="me" style={{ left: `${at(score)}%` }} />
      {sides.map(({ side, count, at: left }) => <span key={side} className="tick" style={{ left: `${left}%` }}>{count} {SIDE[side].name}</span>)}
    </div>
  );
}

/** Chọn một nhóm. Trả về id của phần cần thấy sau khi chọn; bỏ trống là bảng riêng của nhóm (`GroupDetail`). */
type SelectGroup = (key: string) => string | void;

/** Cuộn vừa đủ để thấy trọn một phần của trang; phần nào cao hơn khung nhìn thì cho thấy từ đầu của nó. */
function reveal(part: HTMLElement) {
  const { scrollMarginTop, scrollMarginBottom } = getComputedStyle(part);
  const tall = part.offsetHeight + parseFloat(scrollMarginTop) + parseFloat(scrollMarginBottom) > window.innerHeight;
  part.scrollIntoView({ behavior: "smooth", block: tall ? "start" : "nearest" });
}

/** Mở nhóm vừa bấm rồi cuộn tới phần giải thích: ở chỗ riêng của nó trên màn hình rộng, còn không thì ngay dưới nhóm. */
function openGroup(key: string, button: HTMLElement, onSelect: SelectGroup) {
  const shown = document.getElementById(flushSync(() => onSelect(key)) ?? `group-${key}`);
  const part = shown?.offsetParent ? shown : button.parentElement;
  if (part) reveal(part);
}

export function FactorWhy({ symbol, score, marks, zero, groups, selected, onSelect, inline = false, note, chart }: {
  symbol: string;
  score: number | null;
  /** Điểm của mọi mã ở lượt này. */
  marks: readonly ScoreMark[];
  zero: number;
  groups: readonly WhyGroup[];
  selected?: string;
  onSelect: SelectGroup;
  /** Phần giải thích luôn mở ngay dưới nhóm; bình thường chỉ khi màn hình không đủ chỗ cho bảng riêng. */
  inline?: boolean;
  /** Dòng chỉ dẫn dưới thước điểm. */
  note?: string;
  /** Chart của nhóm đang chọn, đứng đầu phần giải thích ngay dưới nhóm. */
  chart?: ReactNode;
}) {
  return (
    <section className="why" aria-label="Vì sao được điểm này">
      <h2>Vì sao {decimal(score)} điểm</h2>
      {score == null || !marks.length ? null : <ScoreStrip symbol={symbol} score={score} marks={marks} />}
      {note ? <p>{note}</p> : null}
      <div className="group" aria-hidden="true"><span>{groups.length} nhóm</span><span className="share-head">Tỷ trọng</span><span className="num">Góp điểm</span></div>
      {groups.map(({ view, name, points, bar }) => (
        <div key={view.key} className="group-item">
          <button type="button" className="group" aria-pressed={view.key === selected} onClick={({ currentTarget }) => openGroup(view.key, currentTarget, onSelect)}>
            <span>{name}</span>
            <span className="num share">{view.share === undefined || points == null ? "—" : shareText(view.share)}</span>
            <span className="give">
              <span className="zero" style={{ left: `${zero}%` }} />
              <span className={points != null && points < 0 ? "minus" : "plus"} style={{ left: `${bar.left}%`, width: `${bar.width}%` }} />
            </span>
            <span className={`num points ${pointTone(points)}`}>{points == null ? "thiếu" : signed(points)}</span>
          </button>
          {view.key === selected ? <InlineDetail view={view} always={inline} chart={chart} /> : null}
        </div>
      ))}
    </section>
  );
}

function MemberScore({ member: { score, span } }: { member: GroupMemberView }) {
  return <><b className={pointTone(score)}>{signed(score)}</b> <span className="flat">/ ±{decimal(span, 0)}</span></>;
}

/** Số đo được của một chỉ báo, "P/B = 1,18", rồi câu đọc số đó. */
function MemberReading({ member: { score, measures, measureNote, raw, text } }: { member: GroupMemberView }) {
  const tone = pointTone(score);
  return (
    <>
      <p className="measures">
        {measures?.map((measure) => (
          <span key={measure.name}>{measure.name} = <b>{measureValue(measure)}</b>{measure.tail ? ` ${measure.tail}` : null}</span>
        )) ?? (raw ? localText(raw) : null)}
        {measureNote ? <span className="flat">{measureNote}</span> : null}
      </p>
      <p className={`reading ${tone}`}><ToneShape tone={tone} />{tone === "flat" ? "trung tính" : text}</p>
    </>
  );
}

/** Chi tiết của nhóm đang chọn, ngay dưới nhóm đó. */
function InlineDetail({ view, always, chart }: { view: FactorGroupView; always: boolean; chart?: ReactNode }) {
  return (
    <div className={`group-inline${always ? " always" : ""}`}>
      <GroupText view={view} />
      {chart}
      {view.members.map((member) => (
        <div key={member.key} className="group-signal" data-tone={pointTone(member.score)}>
          <b>{member.name}</b>
          <span className="num"><MemberScore member={member} /></span>
          <div><MemberReading member={member} /></div>
        </div>
      ))}
      {view.missing.map((member) => (
        <div key={member.key} className="group-signal"><b>{member.name}</b><span className="num">thiếu</span><div className="soft">{localText(member.reason)}</div></div>
      ))}
    </div>
  );
}

/** Lời giải thích của nhóm, câu riêng về lượt này, và lời báo khi nhóm không được tính. */
function GroupText({ view }: { view: FactorGroupView }) {
  return (
    <p>
      {view.desc}
      {view.note ? ` ${view.note}` : null}
      {view.excluded ? " Nhóm này không tính vào điểm ở lượt này." : null}
    </p>
  );
}

/** Bảng chỉ báo của một nhóm trên màn hình rộng; màn hình hẹp mở phần giải thích ngay dưới nhóm. */
export function GroupDetail({ group, id, on = false }: {
  group: WhyGroup;
  id: string;
  /** Tô nền khi nhóm đang được chọn giữa nhiều nhóm. */
  on?: boolean;
}) {
  const { view, name, points } = group;
  return (
    <div id={id} className={`group-detail wide-only${on ? " on" : ""}`}>
      <div>
        <h3>{name}</h3>
        {points == null ? <span>không tính vào điểm</span> : (
          <span>góp <b className={pointTone(points)}>{signed(points)}</b> điểm{view.share === undefined ? null : `, tỷ trọng ${shareText(view.share)}`}</span>
        )}
      </div>
      <GroupText view={view} />
      <table className="plain">
        <thead><tr><th scope="col" style={{ width: "29%" }}>Chỉ báo</th><th scope="col">Đo được</th><th scope="col" className="end" style={{ width: "16%" }}>Điểm / tối đa</th></tr></thead>
        <tbody>
          {view.members.map((member) => (
            <tr key={member.key} className="group-signal" data-tone={pointTone(member.score)}>
              <th scope="row">{member.name}</th>
              <td><MemberReading member={member} /></td>
              <td className="end"><MemberScore member={member} /></td>
            </tr>
          ))}
          {view.missing.map((member) => (
            <tr key={member.key} className="group-signal"><th scope="row">{member.name}</th><td className="soft">{localText(member.reason)}</td><td className="end">thiếu</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
