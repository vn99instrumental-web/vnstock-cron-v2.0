import type { ParityList, ParityScope } from "@/lib/parity-list";
import { ssiShortLabels } from "@/lib/ssi-profiles";

const CADENCES: Record<string, string> = {
  intraday: "lượt trong phiên",
  daily: "lượt cuối ngày",
  weekly: "lượt cuối tuần",
};

function integer(value: number) {
  return new Intl.NumberFormat("vi-VN").format(value);
}

function shortDate(value: string) {
  return value.split("-").reverse().join("/");
}

/**
 * ADR-072: nói rõ mỗi lần đo so những gì giữa Gen 6 và SSI. Tên nhóm, số mục và lý do không so đều lấy từ danh sách
 * chung của pipeline; số của lần đo gần nhất lấy từ sổ.
 */
export function ParityScopePanel({ list, scope }: { list: ParityList; scope: ParityScope | null }) {
  const total = list.groups.reduce((sum, group) => sum + group.fields.length, 0);
  const excluded = list.notCompared.reduce((sum, item) => sum + item.fields.length, 0);
  const unpaired = scope ? Object.values(ssiShortLabels(scope.unpaired_ssi_profiles)) : [];
  return (
    <section className="card p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[var(--color-muted)]">Phạm vi so · ADR-072</p>
          <h2 className="mt-1 text-sm font-bold">Mỗi lần đo so những gì</h2>
        </div>
        <span className="rounded-full border border-[var(--color-border)] px-2.5 py-1 text-[11px] font-semibold tabular">{integer(total)} mục mỗi mã</span>
      </div>
      <p className="mt-2 text-xs leading-relaxed text-[var(--color-muted)]">
        Không chỉ {integer(list.signals.length)} tín hiệu đi vào điểm: mọi con số mà cả hai bộ tính cùng đưa ra đều được so ở từng mã.
        Lệch ở mục nào cũng tính là lệch, kể cả khi điểm không đổi.
      </p>
      <div className="mt-3 overflow-hidden rounded-lg border border-[var(--color-border)]">
        <table className="w-full text-xs">
          <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]">
            <tr>
              <th className="px-3 py-2 text-left">Nhóm</th>
              <th className="whitespace-nowrap px-3 py-2 text-right">Số mục</th>
            </tr>
          </thead>
          <tbody>
            {list.groups.map((group) => {
              const measured = scope?.by_group[group.id];
              return (
                <tr key={group.id} className="border-t border-[var(--color-border)] align-top">
                  <td className="px-3 py-2">
                    <span className="font-semibold">{group.label}</span>
                    <span className="mt-0.5 block leading-relaxed text-[var(--color-muted)]">{group.includes}</span>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-right tabular">
                    {measured !== undefined && measured < group.fields.length ? `${integer(measured)}/` : ""}{integer(group.fields.length)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <ul className="mt-3 list-disc space-y-1 pl-4 text-xs leading-relaxed text-[var(--color-muted)]">
        {scope ? (
          <li>
            Lần đo gần nhất{scope.market_signal_date ? ` (phiên ${shortDate(scope.market_signal_date)}${scope.cadence ? `, ${CADENCES[scope.cadence] ?? scope.cadence}` : ""})` : ""}:
            {" "}so {integer(scope.fields)} mục qua {integer(scope.pairs)} phép so, {scope.failure_count ? `${integer(scope.failure_count)} lỗi hoặc lệch` : "0 lệch"}.
            {scope.empty_fields.length ? ` ${integer(scope.empty_fields.length)} mục cả hai bên đều để trống ở lượt đó.` : ""}
          </li>
        ) : (
          <li>Danh sách này áp dụng từ lượt đo kế tiếp. Các phiên trước được đo bằng danh sách hẹp hơn.</li>
        )}
        {scope?.unlisted_fields.length ? (
          <li className="font-semibold text-amber-600 dark:text-amber-400">
            Cả hai bên cùng đưa ra {integer(scope.unlisted_fields.length)} số mới chưa nằm trong danh sách so: {scope.unlisted_fields.join(", ")}.
          </li>
        ) : null}
        {unpaired.length ? <li>{unpaired.join(", ")} không được so, vì Gen 6 không có bản này.</li> : null}
        <li>0 lệch nghĩa là hai bộ tính ra cùng con số từ cùng dữ liệu. Điều đó không cho biết bộ nào dự báo tốt hơn.</li>
      </ul>
      <details className="group mt-3 text-xs">
        <summary className="touch-target flex cursor-pointer list-none items-center gap-2 font-semibold [&::-webkit-details-marker]:hidden">
          <span aria-hidden="true" className="text-[10px] text-[var(--color-muted)] transition-transform group-open:rotate-90">▶</span>
          Tên từng mục được so và {integer(excluded)} mục không so
        </summary>
        <dl className="mt-2 space-y-3 leading-relaxed">
          {[
            ...list.groups.map((group) => ({ title: group.label, fields: group.fields })),
            ...list.notCompared.map((item) => ({ title: `Không so: ${item.reason}`, fields: item.fields })),
          ].map((item) => (
            <div key={item.title}>
              <dt className="font-semibold">{item.title}</dt>
              <dd className="mt-0.5 break-words font-mono text-[11px] text-[var(--color-muted)]">{item.fields.join(", ")}</dd>
            </div>
          ))}
        </dl>
      </details>
    </section>
  );
}
