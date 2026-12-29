import Link from "next/link";
import { getCompanyName } from "@/lib/company-names";
import { ssiServing } from "@/lib/data-source/ssi-serving";
import { detailBreakdown } from "@/lib/display-fields";
import { ssiShortLabels } from "@/lib/ssi-profiles";
import { DeskShell } from "./desk-shell";
import { RecordDesk } from "./record-desk";
import { sideOf } from "./scales";
import { TabBusy } from "./shell-controls";
import { marketText, qualityText } from "./signal-cells";
import { StatusBar } from "./status-bar";
import { decimal, fullSessionText, toNumber } from "./text";
import { TrialTag } from "./trial-tag";

/** Trang chi tiết một tín hiệu đã ghi sổ của công thức v5. `row` là dòng trong sổ, đã làm phẳng. */
export async function RecordPage({ row }: { row: Readonly<Record<string, unknown>> }) {
  const symbol = String(row.symbol), date = String(row.signal_date), version = String(row.scoring_version);
  const label = ssiShortLabels([version])[version], decision = typeof row.decision === "string" ? row.decision : null;
  // Hai phần phụ của trang: không đọc được thì vẫn hiện tín hiệu.
  const [trial, peers] = await Promise.all([
    ssiServing.profiles().then(({ trials }) => trials.some((trial) => trial === version), () => false),
    ssiServing.history(version).then(({ rows }) => rows.filter((item) => item.signal_date === date), () => []),
  ]);
  const marks = peers.flatMap((item) => {
    const score = toNumber(item.score_trade);
    return score == null ? [] : [{ score, side: sideOf(String(item.decision)) }];
  });
  const price = toNumber(row.price), before = toNumber(row.previous_close);
  const market = marketText(row.regime), quality = qualityText(row.confidence);
  const facts = [
    ...(row.industry ? [{ text: String(row.industry) }] : []),
    { text: `Thanh khoản ${decimal(toNumber(row.adtv_bil), 1)} tỷ/phiên`, hint: "Giá trị giao dịch của phiên báo" },
    ...(market ? [{ text: `Thị trường ${market}` }] : []),
    ...(quality ? [{ text: `Chất lượng ${quality}`, hint: "Mức tin cậy của tín hiệu, do pipeline chấm" }] : []),
    { text: `Đủ ${String(row.signal_coverage)}/${String(row.signal_count)} chỉ báo` },
  ];
  const session = fullSessionText([{ signal_date: date, snap_time: String(row.snap_time ?? "") }], date);
  return (
    <DeskShell tab="/history" version={version}>
      <StatusBar title={`${symbol}, ${label}, ${session}`} facts={session}
        lead={<><Link className="textlink" href={`/ssi/history?version=${encodeURIComponent(version)}`}>Lịch sử {label}<TabBusy /></Link><TrialTag stage={trial ? "shadow" : undefined} /></>} />
      <RecordDesk symbol={symbol} company={getCompanyName(symbol)} decision={decision} score={toNumber(row.score_trade)}
        changePct={price != null && before ? (price / before - 1) * 100 : null} facts={facts}
        results={[3, 5, 10].map((days) => ({ days, change: toNumber(row[`ret_${days}d`]) }))} marks={marks} row={detailBreakdown(row)} />
    </DeskShell>
  );
}
