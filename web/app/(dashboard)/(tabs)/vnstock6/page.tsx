import { InsightStrip, PageHeader, QueryErrorState } from "@/components/ui";
import { getVnstock6Comparison, type Vnstock6Comparison } from "@/lib/vnstock6-comparison";
import { getVnstock6DashboardManifest } from "@/lib/data-source/vnstock6-serving";
import { getGen6RetirementGate, getParityList, type Gen6RetirementGate, type GateSession } from "@/lib/gen6-retirement-gate";
import { ParityScopePanel } from "@/components/parity-scope";
import { getSsiV418OfflineEvidence } from "@/lib/ssi-v418-offline";
import { SsiOfflineComparison } from "@/components/ssi-offline-comparison";
import { getSsiV418Shadow } from "@/lib/ssi-v418-shadow";
import { SsiV418ShadowPanel } from "@/components/ssi-v418-shadow-panel";

export const dynamic = "force-dynamic";

function integer(value: number) {
  return new Intl.NumberFormat("vi-VN").format(value);
}

function timestamp(value: string) {
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function shortDate(value: string) {
  const [year, month, day] = value.split("-");
  return year && month && day ? `${day}/${month}/${year}` : value;
}

async function settle<T>(promise: Promise<T>): Promise<{ value: T | null; error: unknown }> {
  try {
    return { value: await promise, error: null };
  } catch (error) {
    return { value: null, error };
  }
}

const SESSION_STATUS: Record<string, { label: string; className: string }> = {
  clean: { label: "Sạch · 0 lệch", className: "text-[var(--color-buy)]" },
  mismatch: { label: "Có lệch", className: "text-[var(--color-sell)]" },
  no_daily: { label: "Chưa có lượt cuối ngày", className: "text-amber-600 dark:text-amber-400" },
};

function SessionRow({ row, inProgress }: { row: GateSession; inProgress: boolean }) {
  const status = SESSION_STATUS[row.status] ?? { label: row.status, className: "" };
  const total = row.mismatches.signal + row.mismatches.score + row.mismatches.decision + row.mismatches.display;
  return (
    <tr className="border-t border-[var(--color-border)]">
      <td className="px-3 py-2 tabular">{shortDate(row.market_signal_date)}{inProgress ? " (đang diễn ra)" : ""}</td>
      <td className={`px-3 py-2 font-semibold ${status.className}`}>{status.label}</td>
      <td className="hidden px-3 py-2 text-right tabular sm:table-cell">{integer(row.measurements)}</td>
      <td className="hidden px-3 py-2 text-[var(--color-muted)] sm:table-cell">{row.cadences.join(", ") || "—"}</td>
      <td className="hidden px-3 py-2 text-right tabular sm:table-cell">{row.compared_fields == null ? "—" : integer(row.compared_fields)}</td>
      <td className="px-3 py-2 text-right tabular">
        {total === 0 ? "0" : `tín hiệu ${row.mismatches.signal} · điểm ${row.mismatches.score} · quyết định ${row.mismatches.decision} · số khác ${row.mismatches.display}`}
      </td>
    </tr>
  );
}

function RetirementGatePanel({ gate }: { gate: Gen6RetirementGate }) {
  const sessions = [...gate.sessions].sort((a, b) => b.market_signal_date.localeCompare(a.market_signal_date));
  return (
    <section className="card p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--color-muted)]">Cổng bỏ Gen 6 · ADR-022</p>
          <h2 className="mt-1 text-sm font-bold">Số phiên liên tiếp SSI và Gen 6 khớp nhau</h2>
        </div>
        <span className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold ${gate.ready ? "border-[var(--color-buy)]/50 text-[var(--color-buy)]" : "border-amber-500/40 bg-amber-500/5"}`}>
          {gate.ready ? "Đủ điều kiện · chờ owner quyết" : "Chưa đủ"}
        </span>
      </div>
      <InsightStrip
        className="mt-3 sm:grid-cols-4"
        metrics={[
          { label: "Phiên sạch liên tiếp", value: `${integer(gate.consecutive_clean_sessions)}/${integer(gate.required_clean_sessions)}`, tone: gate.ready ? "positive" : "default" },
          { label: "Còn thiếu", value: `${integer(gate.remaining_sessions)} phiên`, tone: gate.remaining_sessions ? "warning" : "positive" },
          { label: "Bắt đầu chuỗi", value: gate.streak_started ? shortDate(gate.streak_started) : "—" },
          { label: "Số lần đo", value: integer(gate.measurement_count) },
        ]}
      />
      <div className="overflow-x-auto rounded-lg border border-[var(--color-border)]">
        <table className="w-full text-xs">
          <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]">
            <tr>
              <th className="px-3 py-2 text-left">Phiên</th>
              <th className="px-3 py-2 text-left">Kết quả</th>
              <th className="hidden px-3 py-2 text-right sm:table-cell">Lần đo</th>
              <th className="hidden px-3 py-2 text-left sm:table-cell">Lượt</th>
              <th className="hidden whitespace-nowrap px-3 py-2 text-right sm:table-cell">Số mục so</th>
              <th className="px-3 py-2 text-right">Số lệch</th>
            </tr>
          </thead>
          <tbody>
            {sessions.map((row) => (
              <SessionRow key={row.market_signal_date} row={row} inProgress={row.market_signal_date === gate.session_in_progress} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs leading-relaxed text-[var(--color-muted)]">
        Một phiên được tính khi mọi lần đo trong phiên, gồm cả lượt cuối ngày, có 0 lệch trên định nghĩa production. Cổng chỉ báo cáo; việc bỏ Gen 6 do owner quyết.
        {sessions.some((row) => row.compared_fields == null) ? (
          <span className="hidden sm:inline"> Cột Số mục so ghi “—” ở phiên có lần đo trước khi sổ ghi số này.</span>
        ) : null}
        {" "}Cập nhật {timestamp(gate.generated_at)}.
      </p>
    </section>
  );
}

function ArchivedProbe({ data }: { data: Vnstock6Comparison }) {
  const { current, preview, comparison } = data;
  return (
    <section className="card p-4 sm:p-5">
      <h3 className="text-sm font-bold">Probe danh sách mã · {timestamp(data.generated_at)}</h3>
      <p className="mt-1 text-xs leading-relaxed text-[var(--color-muted)]">
        So danh sách mã giữa {current.package} {current.package_version} ({current.source}) và bản xem trước {preview.package} {preview.package_version} ({preview.source}).
        Workflow tạo probe này đã được lưu trữ (ADR-031); Gen 6 hiện chạy bản vnstock mới hơn, nên số dưới đây chỉ để tra cứu lịch sử.
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs sm:grid-cols-4">
        <div><dt className="text-[var(--color-muted)]">Mã trùng nhau</dt><dd className="tabular font-semibold">{integer(comparison.overlap_symbols)}</dd></div>
        <div><dt className="text-[var(--color-muted)]">Độ phủ giao</dt><dd className="tabular font-semibold">{comparison.jaccard_percent.toLocaleString("vi-VN")}%</dd></div>
        <div><dt className="text-[var(--color-muted)]">Chỉ có ở bản cũ</dt><dd className="tabular font-semibold">{integer(comparison.only_current_count)}</dd></div>
        <div><dt className="text-[var(--color-muted)]">Chỉ có ở bản xem trước</dt><dd className="tabular font-semibold">{integer(comparison.only_preview_count)}</dd></div>
      </dl>
      <a className="mt-3 inline-block text-xs font-semibold text-[var(--color-accent)] hover:underline" href={data.run.url} target="_blank" rel="noreferrer">GitHub run của probe ↗</a>
    </section>
  );
}

export default async function Vnstock6Page() {
  const [dashboard, gate, list, probe] = await Promise.all([
    settle(getVnstock6DashboardManifest()),
    settle(getGen6RetirementGate()),
    settle(getParityList()),
    settle(getVnstock6Comparison()),
  ]);
  const ssiShadow = getSsiV418Shadow();
  const ssiOffline = getSsiV418OfflineEvidence();
  const manifest = dashboard.value;

  return (
    <div className="space-y-3">
      <PageHeader
        title="Đối chiếu thế hệ 6"
        desc={manifest
          ? `Read-only · dữ liệu Gen 6 ${manifest.mode} cập nhật ${timestamp(manifest.generated_at)}`
          : "Read-only · trạng thái flow Gen 6 và cổng bỏ Gen 6"}
        actions={manifest?.flow.run_url ? (
          <a className="rounded-md border border-[var(--color-border)] px-2.5 py-1 text-[11px] font-semibold hover:bg-black/5 dark:hover:bg-white/5" href={manifest.flow.run_url} target="_blank" rel="noreferrer">
            Xem GitHub run ↗
          </a>
        ) : undefined}
      />

      {manifest ? (
        <section className="card p-4 sm:p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--color-muted)]">Dashboard serving</p>
              <h2 className="mt-1 text-sm font-bold">Flow Thế hệ 6</h2>
            </div>
            <span className="rounded-full border border-amber-500/40 bg-amber-500/5 px-2.5 py-1 text-[11px] font-semibold">
              {manifest.mode === "bridge" ? "Bridge có kiểm soát" : "Native độc lập"}
            </span>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
            {manifest.flow.stages.map((stage) => (
              <div key={stage.name} className="rounded-lg border border-[var(--color-border)] px-3 py-2">
                <p className="font-mono text-[11px] font-semibold">{stage.name}</p>
                <p className="mt-1 text-[11px] text-[var(--color-muted)]">
                  {stage.status} · {stage.mode}
                </p>
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs leading-relaxed text-[var(--color-muted)]">
            {manifest.mode === "native"
              ? `Tất cả tab Gen 6 đọc release Gen 6 native độc lập, gồm ${integer(manifest.symbols.length)} mã SSI.`
              : `Tất cả tab Gen 6 đọc cùng contract bridge: signals/scoring từ GitHub production và lọc theo ${integer(manifest.symbols.length)} mã SSI.`}
          </p>
        </section>
      ) : (
        <QueryErrorState hint="Không đọc được trạng thái flow Gen 6 từ GitHub. Hãy kiểm tra workflow Gen 6 gần nhất." />
      )}

      {gate.value ? <RetirementGatePanel gate={gate.value} /> : (
        <div className="card border border-amber-500/40 p-3 text-xs">Chưa đọc được tổng kết cổng bỏ Gen 6 (`comparison/gen6-retirement-gate.json`); không hiển thị số thay thế.</div>
      )}

      {list.value ? <ParityScopePanel list={list.value} scope={gate.value?.scope ?? null} /> : (
        <div className="card border border-amber-500/40 p-3 text-xs">Chưa đọc được danh sách số được so giữa Gen 6 và SSI (`config/gen6_ssi_parity.json`).</div>
      )}

      <details className="card group overflow-hidden">
        <summary className="touch-target flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-sm font-semibold [&::-webkit-details-marker]:hidden">
          <span aria-hidden="true" className="text-[10px] text-[var(--color-muted)] transition-transform group-open:rotate-90">▶</span>
          <span>Tư liệu lưu trữ trước khi SSI chạy độc lập</span>
          <span className="ml-auto text-[11px] font-normal text-[var(--color-muted)]">mở / đóng</span>
        </summary>
        <div className="space-y-3 border-t border-[var(--color-border)] p-3">
          <p className="text-xs leading-relaxed text-[var(--color-muted)]">
            Các bảng dưới đây là ảnh chụp cố định từ giai đoạn đánh giá nguồn SSI/Finhay và bản vnstock xem trước. Chúng không cập nhật và không phản ánh pipeline hiện tại;
            trạng thái hiện tại nằm ở phần Flow Thế hệ 6 và Cổng bỏ Gen 6 phía trên.
          </p>
          {probe.value ? <ArchivedProbe data={probe.value} /> : null}
          {ssiShadow ? <SsiV418ShadowPanel data={ssiShadow} /> : null}
          {ssiOffline ? <SsiOfflineComparison data={ssiOffline} /> : null}
        </div>
      </details>
    </div>
  );
}
