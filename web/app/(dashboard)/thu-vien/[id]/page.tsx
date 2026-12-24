import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { QueryErrorState } from "@/components/ui";
import { ParityBadge, QuantText, StatusBadge, UsageBadge } from "@/components/quant-text";
import {
  DATA_ROLE_LABELS, FA_TEMPLATE_LABELS, cliSnippet, getQuantCatalog, isEntryId, pythonSnippet, specUrl,
  type QuantCatalog, type QuantEntry,
} from "@/lib/quant-catalog";

// Render mỗi lượt xem; catalog được Data Cache giữ 5 phút, lỗi tải không bị đóng băng thành trang tĩnh.
export const dynamic = "force-dynamic";

type Props = { params: Promise<{ id: string }> };

// Mã hàm từ URL là dữ liệu không tin cậy: giải mã lỗi thì coi như không có hàm (404), không để trang lỗi 500.
function decodeId(raw: string): string {
  try {
    return decodeURIComponent(raw);
  } catch {
    return "";
  }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const clean = decodeId(id);
  return { title: `${isEntryId(clean) ? clean : "Không có hàm"} · Thư viện chỉ báo` };
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card min-w-0 p-3 sm:p-4">
      <h2 className="mb-2 text-[13px] font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-2 py-1 text-[12.5px] sm:grid-cols-[9rem_minmax(0,1fr)]">
      <dt className="text-[var(--color-muted)]">{label}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </div>
  );
}

function CodeBlock({ code }: { code: string }) {
  return (
    <pre className="overflow-x-auto rounded-lg border border-[var(--color-border)] bg-[var(--color-bg)] px-3 py-2 font-mono text-[12px] leading-relaxed">
      <code>{code}</code>
    </pre>
  );
}

// Bảng cấu hình: mỗi khóa cấp 1 một dòng (gọn hơn JSON thụt lề từng phần tử).
function compactJson(value: unknown): string {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    const lines = Object.entries(value as Record<string, unknown>).map(([key, item]) => `  ${JSON.stringify(key)}: ${JSON.stringify(item)}`);
    return `{\n${lines.join(",\n")}\n}`;
  }
  return JSON.stringify(value);
}

function formatDefault(value: unknown): string {
  if (value === null || value === undefined) return "không có";
  if (typeof value === "string") return `"${value}"`;
  return JSON.stringify(value);
}

function ExtraFacts({ entry }: { entry: QuantEntry }) {
  const extra = entry.extra ?? {};
  const facts: Array<[string, React.ReactNode]> = [];
  if (entry.group === "cdl") {
    facts.push(["Số nến của mẫu", String(extra.candles ?? "—")]);
    facts.push(["Hướng tín hiệu", String(extra.direction ?? "—")]);
    facts.push(["Khởi động", `${String(extra.lookback ?? "—")} phiên đầu luôn 0`]);
  }
  if (entry.group === "features" && Array.isArray(extra.windows)) {
    facts.push(["Cửa sổ chuẩn", (extra.windows as number[]).join(", ") + " phiên"]);
    facts.push(["Trong bộ thẻ", extra.in_card ? "Có (vào profile)" : "Không (đặc tính bổ sung)"]);
  }
  if (entry.group === "fa" && Array.isArray(extra.templates)) {
    facts.push(["Mẫu báo cáo", (extra.templates as string[]).map((key) => FA_TEMPLATE_LABELS[key] ?? key).join(", ")]);
    const profiles = (extra.profiles as string[] | undefined) ?? [];
    if (profiles.length) facts.push(["Công thức riêng theo hồ sơ", profiles.join(", ")]);
  }
  if (entry.status === "partial" && extra.value !== undefined) {
    facts.push(["Giá trị", <CodeBlock key="value" code={compactJson(extra.value)} />]);
  }
  if (!facts.length) return null;
  return <>{facts.map(([label, value]) => <Row key={label} label={label}>{value}</Row>)}</>;
}

export default async function QuantEntryPage({ params }: Props) {
  const { id: raw } = await params;
  const id = decodeId(raw);
  if (!isEntryId(id)) notFound();

  let catalog: QuantCatalog | null = null;
  try {
    catalog = await getQuantCatalog();
  } catch {
    catalog = null;
  }
  if (!catalog) {
    return (
      <QueryErrorState
        title="Không tải được thư viện chỉ báo"
        hint="Trang đọc foundation/quant/catalog.json trên nhánh main của repo. Thử tải lại sau ít phút."
      />
    );
  }
  const entry = catalog.entries.find((candidate) => candidate.id === id);
  if (!entry) notFound();

  const labels = catalog.labels;
  const spec = specUrl(entry.spec);
  const python = pythonSnippet(entry);
  const cli = cliSnippet(entry);
  const siblings = catalog.entries
    .filter((candidate) => candidate.group === entry.group && candidate.category === entry.category && candidate.id !== entry.id)
    .slice(0, 16);
  const available = entry.status === "implemented" || entry.status === "partial";

  return (
    <div className="space-y-3 pb-2">
      <nav aria-label="Đường dẫn" className="flex flex-wrap items-center gap-1 text-[12px] text-[var(--color-muted)]">
        <Link href="/thu-vien" className="hover:text-[var(--color-accent)]">← Thư viện chỉ báo</Link>
        <span aria-hidden>/</span>
        <Link href={`/thu-vien?group=${entry.group}`} className="hover:text-[var(--color-accent)]">{entry.group_label}</Link>
        {entry.category ? <><span aria-hidden>/</span><span>{entry.category}</span></> : null}
      </nav>

      <header className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="break-all font-mono text-lg font-bold tracking-tight sm:text-xl">{entry.id}</h1>
          <StatusBadge status={entry.status} label={labels.status[entry.status] ?? entry.status} />
          <ParityBadge status={entry.parity.status} label={labels.parity[entry.parity.status] ?? entry.parity.status} />
          {entry.usage.gen6 ? <UsageBadge kind="gen6" /> : null}
          {entry.usage.stage === "production" ? (
            <UsageBadge kind="ssi" />
          ) : entry.usage.production_fields?.length ? (
            <UsageBadge kind="production" />
          ) : null}
        </div>
        {entry.title ? <p className="text-[15px] font-semibold">{entry.title}</p> : null}
      </header>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0 space-y-3">
          <Section title="Định nghĩa">
            <p className="text-[13.5px] leading-relaxed"><QuantText text={entry.summary} /></p>
            <dl className="mt-2 divide-y divide-[var(--color-border)] border-t border-[var(--color-border)]">
              {entry.reference ? <Row label="Chuẩn công khai">{entry.reference}</Row> : null}
              {entry.confidence ? (
                <Row label="Mức phổ biến">{entry.confidence} — {labels.confidence[entry.confidence] ?? ""}</Row>
              ) : null}
              {entry.unit ? <Row label="Đơn vị">{entry.unit}</Row> : null}
              <Row label="Kết quả">{labels.returns[entry.returns] ?? entry.returns}</Row>
              <ExtraFacts entry={entry} />
            </dl>
            {spec ? (
              <a href={spec} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex min-h-[32px] items-center text-[12.5px] font-medium text-[var(--color-accent)] hover:underline">
                Mở spec gốc trên GitHub ↗
              </a>
            ) : null}
          </Section>

          {python ? (
            <Section title="Cách gọi">
              <CodeBlock code={python} />
              {cli ? <div className="mt-2"><CodeBlock code={cli} /></div> : null}
              <p className="mt-2 text-[11.5px] text-[var(--color-muted)]">
                Chạy trong repo (Python 3.11+, chỉ thư viện chuẩn). Kết quả ghi kèm release SSI để tái lập. {catalog.rule}
              </p>
            </Section>
          ) : null}

          {available ? (
            <Section title="Tham số và dữ liệu">
              <dl className="divide-y divide-[var(--color-border)]">
                <Row label="Dữ liệu SSI">{entry.data ? (DATA_ROLE_LABELS[entry.data] ?? entry.data) : "Truyền trực tiếp (không lấy từ ssi_data)"}</Row>
                {entry.inputs?.length ? (
                  <Row label="Đầu vào">
                    {entry.inputs.map((input) => labels.inputs[input] ? `${input} (${labels.inputs[input]})` : input).join(", ")}
                  </Row>
                ) : null}
                <Row label="Tham số">
                  {entry.params?.length ? (
                    <ul className="space-y-0.5">
                      {entry.params.map((param) => (
                        <li key={param.name} className="font-mono text-[12px]">
                          {param.name}
                          <span className="text-[var(--color-muted)]"> = {param.required ? "bắt buộc" : formatDefault(param.default)}</span>
                        </li>
                      ))}
                    </ul>
                  ) : "Không có"}
                </Row>
              </dl>
              {entry.outputs?.length ? (
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full text-[12px]">
                    <thead className="text-left text-[11px] text-[var(--color-muted)]">
                      <tr className="border-b border-[var(--color-border)]">
                        <th className="py-1 pr-3 font-medium">Cột đầu ra (tham số mặc định)</th>
                        <th className="py-1 text-right font-medium">Phiên đầu có giá trị*</th>
                      </tr>
                    </thead>
                    <tbody className="tabular">
                      {entry.outputs.map((output) => (
                        <tr key={output.name} className="border-b border-[var(--color-border)] last:border-0">
                          <td className="py-1 pr-3 font-mono">{output.name}</td>
                          <td className="py-1 text-right">{output.first ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="mt-1 text-[11px] text-[var(--color-muted)]">* Đếm từ 0, đo trên chuỗi mẫu 400 phiên cố định; với chỉ báo đổi chiều (PSAR, Supertrend) con số phụ thuộc dữ liệu.</p>
                </div>
              ) : null}
            </Section>
          ) : null}
        </div>

        <div className="min-w-0 space-y-3">
          <Section title="Đối chiếu golden">
            <div className="flex flex-wrap items-center gap-2">
              <ParityBadge status={entry.parity.status} label={labels.parity[entry.parity.status] ?? entry.parity.status} />
            </div>
            {entry.parity.note ? <p className="mt-2 text-[12.5px] leading-relaxed"><QuantText text={entry.parity.note} /></p> : null}
            {entry.parity.answers?.length ? (
              <p className="mt-2 text-[12px] text-[var(--color-muted)]">
                Đáp án mẫu: {entry.parity.answers.map((answer) => <code key={answer} className="mr-1 font-mono">{answer}</code>)}
              </p>
            ) : null}
            <p className="mt-2 text-[11.5px] text-[var(--color-muted)]">
              Golden: {catalog.reference.package} {catalog.reference.version}, chụp {catalog.reference.captured_at ?? "—"} trên release SSI {catalog.reference.raw_release_id ?? "—"}.
            </p>
          </Section>

          <Section title="Nơi dùng">
            <dl className="divide-y divide-[var(--color-border)]">
              <Row label="Giai đoạn">{labels.stage[entry.usage.stage] ?? entry.usage.stage}</Row>
              {entry.usage.gen6 ? <Row label="Gen 6">{entry.usage.gen6}</Row> : null}
              {entry.usage.production_fields?.length ? (
                <Row label="Production SSI">
                  <ul className="space-y-0.5">
                    {entry.usage.production_fields.map((field) => (
                      <li key={field.field}>
                        <code className="font-mono text-[12px]">{field.field}</code>
                        <span className="text-[var(--color-muted)]"> — {field.note}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-1 text-[11px] text-[var(--color-muted)]">
                    {entry.usage.production_fields.some((field) => field.stage !== "own_code")
                      ? `Production gọi hàm này với tham số trên, khai báo ở ${entry.usage.production_fields.find((field) => field.stage !== "own_code")?.file} (ADR-040).`
                      : `Trường do code riêng tính (${entry.usage.production_fields[0].file}), chưa gọi thư viện này.`}
                  </p>
                </Row>
              ) : null}
            </dl>
          </Section>

          {siblings.length ? (
            <Section title={`Cùng nhóm: ${entry.category || entry.group_label}`}>
              <div className="flex flex-wrap gap-1.5">
                {siblings.map((sibling) => (
                  <Link
                    key={sibling.id}
                    href={`/thu-vien/${sibling.id}`}
                    prefetch={false}
                    className="inline-flex min-h-[28px] items-center rounded-md border border-[var(--color-border)] px-2 font-mono text-[11.5px] hover:border-[var(--color-accent)] hover:text-[var(--color-accent)]"
                  >
                    {sibling.name}
                  </Link>
                ))}
              </div>
            </Section>
          ) : null}
        </div>
      </div>
    </div>
  );
}
