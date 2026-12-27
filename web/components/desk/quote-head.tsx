import type { ReactNode } from "react";
import type { FactorBreakdown } from "@/lib/display-fields";
import { LightMark } from "./light-mark";
import { Call } from "./signal-cells";
import { decimal, percent, signTone } from "./text";

/** Một mục ở dòng số dưới tên mã; `hint` hiện khi rê chuột. */
export interface Fact { text: string; hint?: string }

/** Đầu một mã: tên, khuyến nghị, hai đèn, giá, và một dòng số cần nhìn trước khi đặt lệnh. */
export function QuoteHead({ symbol, company, decision, row, price, changePct, facts, children }: {
  symbol: string;
  company?: string | null;
  decision: string | null;
  /** Dòng dữ liệu mang hai đèn. */
  row: FactorBreakdown;
  price: number | null;
  /** Thay đổi so với phiên trước, tính bằng %. */
  changePct: number | null | undefined;
  facts: Fact[];
  /** Nút đứng trước tên mã. */
  children?: ReactNode;
}) {
  return (
    <div className="quote-head">
      <div className="quote-row">
        {children}
        <h2>{symbol}</h2>
        {company && company !== symbol ? <span className="company" title={company}>{company}</span> : null}
        <Call decision={decision} />
        <div className="lights">
          <LightMark name="session_light" value={row.session_light} label />
          <LightMark name="proprietary_light" value={row.proprietary_light} label />
        </div>
        <div className="last">
          <b>{decimal(price)}</b>
          <span className={signTone(changePct)}>{percent(changePct, 2)}</span>
        </div>
      </div>
      <ul className="facts">{facts.map(({ text, hint }) => <li key={text} title={hint}>{text}</li>)}</ul>
    </div>
  );
}
