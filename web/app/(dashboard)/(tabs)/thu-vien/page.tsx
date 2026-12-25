import type { Metadata } from "next";
import { InsightStrip, PageHeader, QueryErrorState } from "@/components/ui";
import { QuantLibraryBrowser } from "@/components/quant-library-browser";
import { getQuantCatalog, type QuantCatalog } from "@/lib/quant-catalog";
import { toListItems } from "@/lib/quant-view";

export const metadata: Metadata = { title: "Thư viện chỉ báo · VNStock Signals" };
// Render mỗi lượt xem: catalog đọc ở commit mới nhất của repo (ADR-052), không đóng băng lúc build.
export const dynamic = "force-dynamic";

export default async function QuantLibraryPage() {
  let catalog: QuantCatalog | null = null;
  try {
    catalog = await getQuantCatalog();
  } catch {
    catalog = null;
  }

  if (!catalog) {
    return (
      <div className="space-y-2">
        <PageHeader title="Thư viện chỉ báo" />
        <QueryErrorState
          title="Không tải được thư viện chỉ báo"
          hint="Trang đọc foundation/quant/catalog.json trên nhánh main của repo. Thử tải lại sau ít phút; nếu vẫn lỗi, kiểm file còn trên GitHub và đúng schema."
        />
      </div>
    );
  }

  const items = toListItems(catalog);
  const totals = catalog.totals;
  const gen6 = items.filter((item) => item.gen6);
  const gen6Matched = gen6.filter((item) => item.parity === "matched").length;
  const available = (totals.implemented ?? 0) + (totals.partial ?? 0);
  const ssiCalls = items.filter((item) => item.ssi).length;
  const trialCalls = items.filter((item) => item.trial).length;

  return (
    <div className="space-y-2">
      <PageHeader
        title="Thư viện chỉ báo"
        desc={`${items.length} chỉ báo, mẫu nến và tỷ số, mỗi mục có tên gọi, định nghĩa và cách đọc. Bấm một dòng để xem công thức và nơi dùng. SSI đang gọi ${ssiCalls} hàm trong các lượt chạy${trialCalls ? ` và chạy thử thêm ${trialCalls} hàm` : ""}; hàm mới muốn vào điểm phải chạy thử song song ít nhất 30 phiên.`}
      />
      <InsightStrip
        metrics={[
          { label: "Hàm SSI tự tính", value: `${available}`, detail: `bản tham chiếu có ${totals.reference_total} hàm` },
          { label: "Khớp đáp án mẫu", value: `${totals.parity_matched ?? 0}`, tone: "positive", detail: "so từng điểm trên dữ liệu SSI thật" },
          { label: "Lệch có giải thích", value: `${totals.parity_known_diff ?? 0}`, tone: "warning", detail: "lý do ghi ở từng mục" },
          { label: "Kiểm gián tiếp", value: `${totals.parity_indirect ?? 0}`, detail: "hàm phụ trợ" },
          { label: "Chưa làm", value: `${totals.planned ?? 0}`, detail: `${totals.not_needed ?? 0} hàm không cần` },
          { label: "Gen 6 đang phụ thuộc", value: `${gen6Matched}/${gen6.length}`, tone: gen6Matched === gen6.length ? "positive" : "warning", detail: "SSI đã khớp, thay được" },
        ]}
      />
      <QuantLibraryBrowser
        items={items}
        groups={catalog.groups}
        parityLabels={catalog.labels.parity}
        statusLabels={catalog.labels.status}
      />
      <p className="px-0.5 pt-1 text-[11px] text-[var(--color-muted)]">
        “Cách đọc” là cách hiểu phổ biến trên thị trường, không phải khuyến nghị mua bán và không phải luật chấm điểm của SSI.
        Bộ tính toán {catalog.framework_version}; đáp án mẫu là kết quả của {catalog.reference.package} {catalog.reference.version} trên cùng dữ liệu, chụp {catalog.reference.captured_at ?? "—"} ở release SSI {catalog.reference.raw_release_id ?? "—"}.
        Nguồn: <code className="font-mono">foundation/quant/catalog.json</code>, sinh bằng <code className="font-mono">{catalog.generated_by}</code>.
      </p>
    </div>
  );
}
