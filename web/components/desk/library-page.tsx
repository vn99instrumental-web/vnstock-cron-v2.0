import type { QuantCatalog, QuantGroupCoverage } from "@/lib/quant-catalog";
import { libraryFigures, toListItems } from "@/lib/quant-view";
import { DeskShell } from "./desk-shell";
import { LibraryDesk } from "./library-desk";
import { StatusBar } from "./status-bar";
import { decimal } from "./text";

const TITLE = "Thư viện chỉ báo";

/** Tab Thư viện trong khung của công thức v5. Nội dung như trang chung, vì thư viện không đổi theo bản chấm điểm. */
export function LibraryPage({ version, catalog }: { version: string; catalog: QuantCatalog | null }) {
  if (!catalog) {
    return (
      <DeskShell tab="/thu-vien" version={version}>
        <StatusBar title={TITLE} lead={null} facts="Không tải được thư viện chỉ báo" />
        <p className="blank">Trang đọc danh sách chỉ báo (foundation/quant/catalog.json) trên GitHub. Thử tải lại sau ít phút.</p>
      </DeskShell>
    );
  }
  const items = toListItems(catalog), { totals, reference } = catalog;
  const { available, ssiCalls, trialCalls, gen6, gen6Matched } = libraryFigures(catalog, items);
  const figures = [
    { name: "Hàm SSI tự tính", text: decimal(available, 0), hint: `Bản tham chiếu có ${totals.reference_total} hàm` },
    { name: "Khớp đáp án mẫu", text: decimal(totals.parity_matched ?? 0, 0), hint: "So từng điểm trên dữ liệu SSI thật" },
    { name: "Lệch có giải thích", text: decimal(totals.parity_known_diff ?? 0, 0), hint: "Lý do ghi ở từng mục" },
    { name: "Kiểm gián tiếp", text: decimal(totals.parity_indirect ?? 0, 0), hint: "Hàm phụ trợ" },
    { name: "Chưa làm", text: decimal(totals.planned ?? 0, 0), hint: `${totals.not_needed ?? 0} hàm không cần` },
    { name: "Gen 6 đang phụ thuộc, SSI thay được", text: `${gen6Matched}/${gen6}`, hint: "SSI đã khớp, thay được" },
  ];
  return (
    <DeskShell tab="/thu-vien" version={version}>
      <StatusBar title={TITLE} lead={null} note="Hàm mới muốn vào điểm phải chạy thử song song ít nhất 30 phiên."
        facts={`${decimal(items.length, 0)} chỉ báo, mẫu nến và tỷ số. SSI đang gọi ${ssiCalls} hàm mỗi lượt${trialCalls ? `, chạy thử thêm ${trialCalls} hàm` : ""}`}>
        <dl className="stats">{figures.map(({ name, text, hint }) => <div key={name} title={hint}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
        <Coverage groups={catalog.groups} />
        <p>
          “Cách đọc” ở từng mục là cách hiểu phổ biến trên thị trường, không phải khuyến nghị mua bán và không phải luật chấm điểm của SSI. Thư viện dùng
          chung cho mọi bản chấm điểm. Bộ tính toán {catalog.framework_version}, bản tham chiếu có {decimal(totals.reference_total, 0)} hàm. Đáp án mẫu là
          kết quả của {reference.package} {reference.version} trên cùng dữ liệu, chụp {reference.captured_at ?? "—"} ở release
          SSI {reference.raw_release_id ?? "—"}. Nguồn: foundation/quant/catalog.json, sinh bằng {catalog.generated_by}.
        </p>
      </StatusBar>
      <LibraryDesk items={items} groups={catalog.groups} parityLabels={catalog.labels.parity} statusLabels={catalog.labels.status} version={version} />
    </DeskShell>
  );
}

function Coverage({ groups }: { groups: QuantGroupCoverage[] }) {
  const cell = (count: number) => <td className={count ? "num" : "num flat"}>{count || "—"}</td>;
  return (
    <div className="scroll-x">
      <table className="plain coverage">
        <thead>
          <tr>
            <th scope="col">Nhóm</th><th scope="col" className="num">Hàm SSI</th><th scope="col" className="num">Khớp đáp án mẫu</th>
            <th scope="col" className="num">Lệch có giải thích</th><th scope="col" className="num">Kiểm gián tiếp</th>
            <th scope="col" className="num">Chưa có đáp án mẫu</th><th scope="col" className="num">Chưa làm</th><th scope="col" className="num">Bản tham chiếu</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((row) => (
            <tr key={row.key}>
              <th scope="row">{row.label}</th>{cell(row.implemented + row.partial)}{cell(row.matched)}{cell(row.known_diff)}{cell(row.indirect)}
              {cell(row.not_captured + row.reference_only)}{cell(row.planned)}<td className="num" title={row.reference_source}>{row.reference_total}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
