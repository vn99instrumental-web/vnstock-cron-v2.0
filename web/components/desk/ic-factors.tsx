"use client";

import { Fragment, useState } from "react";
import type { FactorIc, signalVerdict } from "@/lib/ic-read";
import { HeatCell } from "./ic-cells";
import type { VersionOption } from "./status-bar";
import { decimal, signed } from "./text";

/** IC của một bản: điểm tổng, từng nhóm và chỉ báo trong nhóm. */
export interface VersionFactors extends VersionOption {
  updated: string | null;
  /** Phần biến động của lời 5 phiên mà cả bộ chỉ báo giải thích được, từ 0 đến 1. */
  fit: number | null;
  factors: (Omit<FactorIc, "signals"> & { label: string; signals: (FactorIc["signals"][number] & { label: string })[] })[];
}

const FULL = 0.2;
const VERDICTS: Record<ReturnType<typeof signalVerdict>, string> = {
  "GIỮ/tăng": "Nên giữ hoặc tăng", "GIẢM/đảo": "Nên giảm hoặc đảo", "trùng lặp": "Trùng với chỉ báo khác", "yếu": "Yếu", "": "",
};

/** Nhóm điểm nào, chỉ báo nào đang đoán đúng. Bấm vào nhóm để xem từng chỉ báo. */
export function FactorIcs({ versions, start, waiting }: { versions: VersionFactors[]; start: string; waiting: string }) {
  const [version, setVersion] = useState(start);
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const shown = versions.find((option) => option.version === version) ?? versions[0];
  const horizons = [...new Set(shown.factors.flatMap((factor) => [...Object.keys(factor.cells), ...factor.signals.flatMap((signal) => Object.keys(signal.cells))]))].map(Number).sort((a, b) => a - b);
  const toggle = (key: string) => setOpen((now) => { const next = new Set(now); if (!next.delete(key)) next.add(key); return next; });
  const groups = shown.factors.filter((factor) => factor.signals.length);
  const all = groups.length > 0 && groups.every((factor) => open.has(factor.key));
  return (
    <>
      <div className="head">
        <h2>Nhóm điểm và chỉ báo nào đang đoán đúng</h2>
        <div className="head-tools">
          <select className="field" aria-label="Bản chấm điểm của bảng nhóm điểm" value={shown.version} onChange={({ target }) => setVersion(target.value)}>
            {versions.map((option) => <option key={option.version} value={option.version}>{option.label}</option>)}
          </select>
          {groups.length ? <button type="button" className="textlink" onClick={() => setOpen(all ? new Set() : new Set(groups.map((factor) => factor.key)))}>{all ? "Thu gọn" : "Mở mọi nhóm"}</button> : null}
        </div>
      </div>
      <p className="soft">
        IC sau 3, 5 và 10 phiên, n là số mẫu.{shown.updated ? ` Cập nhật ${shown.updated}.` : ""}
        {shown.fit == null ? "" : ` Cả bộ chỉ báo giải thích ${decimal(shown.fit * 100, 1)}% biến động của lời 5 phiên (R²).`}{version === start ? waiting : ""}
      </p>
      <table className="measure heat factors-ic">
        <thead>
          <tr>
            <th scope="col" style={{ width: "28%" }}>{groups.length ? "Nhóm, chỉ báo" : "Bản"}</th>
            {horizons.map((horizon) => <th key={horizon} scope="col" style={{ width: "13%" }}>{horizon} phiên</th>)}
            {groups.length ? <><th scope="col">Phần riêng sau {horizons.join(", ")} phiên</th><th scope="col">Kết luận ở 5 phiên</th></> : null}
          </tr>
        </thead>
        <tbody>
          {shown.factors.map((factor) => (
            <Fragment key={factor.key}>
              <tr>
                <th scope="row">
                  {factor.signals.length ? (
                    <button type="button" aria-expanded={open.has(factor.key)} onClick={() => toggle(factor.key)}>{factor.label}<span>{factor.signals.length} chỉ báo</span></button>
                  ) : factor.label}
                </th>
                {horizons.map((horizon) => <HeatCell key={horizon} cell={factor.cells[horizon]} full={FULL} />)}
                {groups.length ? <td colSpan={2} className="names">{open.has(factor.key) ? null : factor.signals.map((signal) => signal.label).join(", ") || "Gộp mọi nhóm, dùng để ra khuyến nghị"}</td> : null}
              </tr>
              {open.has(factor.key) ? factor.signals.map((signal) => (
                <tr key={signal.key} className="member">
                  <th scope="row">{signal.label}</th>
                  {horizons.map((horizon) => <HeatCell key={horizon} cell={signal.cells[horizon]} full={FULL} sample={false} />)}
                  <td className="own" data-name="Phần riêng">
                    {horizons.map((horizon) => {
                      const own = signal.own[horizon], text = signed(own?.coef, 2);
                      return <Fragment key={horizon}><span title={own?.tstat == null ? undefined : `${horizon} phiên: t = ${decimal(own.tstat, 2)}`}>{own?.sure ? <b>{text}</b> : text}</span> </Fragment>;
                    })}
                  </td>
                  <td className="read" data-name="Kết luận">{VERDICTS[signal.verdict]}</td>
                </tr>
              )) : null}
            </Fragment>
          ))}
        </tbody>
      </table>
      {open.size && groups.length ? (
        <p className="soft note">“Phần riêng” là đóng góp của một chỉ báo khi đã tính cùng mọi chỉ báo khác, in đậm là đáng tin (|t| từ 2 trở lên).</p>
      ) : null}
      <p className="soft note">
        Nhóm có IC dương ổn định qua nhiều khung thì đáng tăng tỷ trọng, IC âm dai dẳng thì đáng giảm. Đây là số để cân nhắc, không tự đổi điểm.
      </p>
    </>
  );
}
