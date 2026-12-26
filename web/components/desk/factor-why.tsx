import { factorGroupViews, shareText, type FactorGroupView } from "@/lib/interpret";
import type { BuyBreakdown } from "@/lib/display-fields";
import { contributionBars, scoreStrip, type Bar, type ScoreMark } from "./scales";
import { localText, decimal, signed, toNumber } from "./text";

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
    view, name: view.label.replace(/ \([a-z ]+\)$/i, ""), points: toNumber(row[`points_${view.key}` as keyof BuyBreakdown]),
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

export function FactorWhy({ symbol, score, marks, zero, groups, selected, onSelect, inline = false }: {
  symbol: string;
  score: number | null;
  /** Điểm của mọi mã ở lượt này. */
  marks: readonly ScoreMark[];
  zero: number;
  groups: readonly WhyGroup[];
  selected?: string;
  onSelect: (key: string) => void;
  /** Phần giải thích của nhóm đang chọn luôn mở ngay dưới nhóm; bình thường chỉ điện thoại mới vậy. */
  inline?: boolean;
}) {
  return (
    <section className="why" aria-label="Vì sao được điểm này">
      <h2>Vì sao {decimal(score)} điểm</h2>
      {score == null || !marks.length ? null : <ScoreStrip symbol={symbol} score={score} marks={marks} />}
      <div className="group" aria-hidden="true"><span>{groups.length} nhóm</span><span className="share-head">Tỷ trọng</span><span className="num">Góp điểm</span></div>
      {groups.map(({ view, name, points, bar }) => (
        <div key={view.key}>
          <button type="button" className="group" aria-pressed={view.key === selected} onClick={() => onSelect(view.key)}>
            <span>{name}</span>
            <span className="num share">{view.share === undefined || points == null ? "—" : shareText(view.share)}</span>
            <span className="give">
              <span className="zero" style={{ left: `${zero}%` }} />
              <span className={points != null && points < 0 ? "minus" : "plus"} style={{ left: `${bar.left}%`, width: `${bar.width}%` }} />
            </span>
            <span className="num points">{points == null ? "thiếu" : signed(points)}</span>
          </button>
          {view.key === selected ? <InlineDetail view={view} always={inline} /> : null}
        </div>
      ))}
    </section>
  );
}

const memberText = (member: FactorGroupView["members"][number]) =>
  [member.raw && localText(member.raw), member.text].filter(Boolean).join(", ");

/** Chi tiết của nhóm đang chọn, ngay dưới nhóm đó. */
function InlineDetail({ view, always }: { view: FactorGroupView; always: boolean }) {
  return (
    <div className={`group-inline${always ? " always" : ""}`}>
      <GroupText view={view} />
      {view.members.map((member) => (
        <div key={member.key}>
          <b>{member.name}</b>
          <span className="num"><b>{signed(member.score)}</b> / ±{decimal(member.span, 0)}</span>
          <span className="soft">{memberText(member)}</span>
        </div>
      ))}
      {view.missing.map((member) => (
        <div key={member.key}><b>{member.name}</b><span className="num">thiếu</span><span className="soft">{localText(member.reason)}</span></div>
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

/** Bảng chỉ báo của một nhóm, chỉ ở màn hình rộng; điện thoại mở phần giải thích ngay dưới nhóm. */
export function GroupDetail({ group, id, on = false }: {
  group: WhyGroup;
  id?: string;
  /** Tô nền khi nhóm đang được chọn giữa nhiều nhóm. */
  on?: boolean;
}) {
  const { view, name, points } = group;
  return (
    <div id={id} className={`group-detail wide-only${on ? " on" : ""}`}>
      <div>
        <h3>{name}</h3>
        {points == null ? <span>không tính vào điểm</span> : (
          <span>góp <b>{signed(points)}</b> điểm{view.share === undefined ? null : `, tỷ trọng ${shareText(view.share)}`}</span>
        )}
      </div>
      <GroupText view={view} />
      <table className="plain">
        <thead><tr><th scope="col" style={{ width: "31%" }}>Chỉ báo</th><th scope="col">Đo được</th><th scope="col" className="end" style={{ width: "17%" }}>Điểm / tối đa</th></tr></thead>
        <tbody>
          {view.members.map((member) => (
            <tr key={member.key}>
              <th scope="row">{member.name}</th>
              <td>{member.raw ? <>{localText(member.raw)}<span className="soft">{member.text ? `, ${member.text}` : null}</span></> : member.text}</td>
              <td className="end"><b>{signed(member.score)}</b> <span className="flat">/ ±{decimal(member.span, 0)}</span></td>
            </tr>
          ))}
          {view.missing.map((member) => (
            <tr key={member.key}><th scope="row">{member.name}</th><td className="soft">{localText(member.reason)}</td><td className="end">thiếu</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
