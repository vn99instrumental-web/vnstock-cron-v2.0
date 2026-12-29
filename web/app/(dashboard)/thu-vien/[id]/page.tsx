import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache } from "react";
import { DeskShell } from "@/components/desk/desk-shell";
import { deskVersion } from "@/components/desk/desk-version";
import { QueryErrorState } from "@/components/ui";
import { ParityBadge, QuantText, StatusBadge, UsageBadge } from "@/components/quant-text";
import {
  DATA_ROLE_LABELS, FA_TEMPLATE_LABELS, cliSnippet, getQuantCatalog, isEntryId, pythonSnippet, specUrl,
  type QuantCatalog, type QuantEntry,
} from "@/lib/quant-catalog";
import { englishName, formulaSteps, isProduction, shortTitle } from "@/lib/quant-view";

// Render mỗi lượt xem; catalog được Data Cache giữ 5 phút, lỗi tải không bị đóng băng thành trang tĩnh.
export const dynamic = "force-dynamic";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ version?: string | string[] }> };

// Điều chỉnh giá và backtest là công cụ, không đưa ra tín hiệu nên không cần câu lưu ý về mua bán.
const TOOL_GROUPS = new Set(["prices", "backtest"]);

// Mã hàm từ URL là dữ liệu không tin cậy: giải mã lỗi thì coi như không có hàm (404), không để trang lỗi 500.
function decodeId(raw: string): string {
  try {
    return decodeURIComponent(raw);
  } catch {
    return "";
  }
}

// Tiêu đề tab và nội dung trang dùng chung một lần đọc. null = không tải được.
const loadCatalog = cache(async (): Promise<QuantCatalog | null> => {
  try {
    return await getQuantCatalog();
  } catch {
    return null;
  }
});

function entryTitle(entry: QuantEntry): string {
  return entry.title ?? entry.name;
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const id = decodeId((await params).id);
  const catalog = isEntryId(id) ? await loadCatalog() : null;
  const entry = catalog?.entries.find((candidate) => candidate.id === id);
  const name = entry ? entryTitle(entry) : isEntryId(id) && !catalog ? id : "Không có hàm";
  return { title: `${name} · Thư viện chỉ báo` };
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card min-w-0 p-3 sm:p-4">
      <h2 className="mb-2 text-[13px] font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function SubHeading({ children }: { children: React.ReactNode }) {
  return <h3 className="mt-3 text-[12px] font-semibold text-[var(--color-muted)]">{children}</h3>;
}

function Row({ label, children }: { label: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-2 py-1 text-[12.5px] sm:grid-cols-[9rem_minmax(0,1fr)]">
      <dt className="min-w-0 text-[var(--color-muted)] [overflow-wrap:anywhere]">{label}</dt>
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

function usageNote(fields: NonNullable<QuantEntry["usage"]["production_fields"]>): string {
  const called = fields.find((field) => field.stage !== "own_code" && field.stage !== "shadow");
  if (called) return `SSI gọi hàm này với tham số trên, khai báo ở ${called.file}.`;
  const trial = fields.find((field) => field.stage === "shadow");
  if (trial) return `SSI gọi hàm này trong mỗi lượt để đo, khai báo ở ${trial.file}. Số chưa vào điểm bản chính.`;
  return `Trường do code riêng tính (${fields[0].file}), chưa gọi thư viện này.`;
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
    facts.push(["Cần dữ liệu trước", `${String(extra.lookback ?? "—")} phiên đầu chuỗi chưa nhận diện được, luôn trả về 0`]);
  }
  if (entry.group === "features" && Array.isArray(extra.windows)) {
    facts.push(["Thường tính trên", (extra.windows as number[]).join(", ") + " phiên"]);
    facts.push(["Trong hồ sơ cổ phiếu", extra.in_card ? "Có" : "Không (đặc tính bổ sung)"]);
  }
  if (entry.group === "fa" && Array.isArray(extra.templates)) {
    facts.push(["Áp dụng cho", (extra.templates as string[]).map((key) => FA_TEMPLATE_LABELS[key] ?? key).join(", ")]);
    const profiles = (extra.profiles as string[] | undefined) ?? [];
    if (profiles.length) {
      facts.push(["Cách tính khác", profiles.map((key) => <code key={key} className="mr-1.5 font-mono text-[12px]">{`profile = "${key}"`}</code>)]);
    }
  }
  if (entry.status === "partial" && extra.value !== undefined) {
    facts.push(["Giá trị", <CodeBlock key="value" code={compactJson(extra.value)} />]);
  }
  if (!facts.length) return null;
  return <>{facts.map(([label, value]) => <Row key={label} label={label}>{value}</Row>)}</>;
}

export default async function QuantEntryPage({ params, searchParams }: Props) {
  const { id: raw } = await params;
  const id = decodeId(raw);
  if (!isEntryId(id)) notFound();

  const [catalog, version] = await Promise.all([loadCatalog(), deskVersion((await searchParams).version)]);
  const entry = catalog?.entries.find((candidate) => candidate.id === id);
  if (catalog && !entry) notFound();
  const page = catalog && entry ? <Entry catalog={catalog} entry={entry} version={version} /> : (
    <QueryErrorState
      title="Không tải được thư viện chỉ báo"
      hint="Trang đọc foundation/quant/catalog.json trên nhánh main của repo. Thử tải lại sau ít phút."
    />
  );
  // ADR-067: mở từ một bản chấm theo công thức v5 thì trang nằm trong khung của bản đó.
  return version ? <DeskShell tab="/thu-vien" version={version}><div className="entry">{page}</div></DeskShell> : page;
}

/** `version`: bản đang xem khi trang nằm trong khung của công thức v5; các link giữ nó trên URL. */
function Entry({ catalog, entry, version }: { catalog: QuantCatalog; entry: QuantEntry; version: string | null }) {
  const kept = version ? { version } : undefined;
  const labels = catalog.labels;
  const title = entryTitle(entry);
  const english = englishName(entry);
  const symbols = Object.entries(entry.symbols ?? {});
  const candles = entry.group === "cdl" ? catalog.groups.find((group) => group.key === "cdl")?.description : undefined;
  const spec = specUrl(entry.spec);
  const python = pythonSnippet(entry);
  const cli = cliSnippet(entry);
  const siblings = catalog.entries
    .filter((candidate) => candidate.group === entry.group && candidate.category === entry.category && candidate.id !== entry.id)
    .slice(0, 16);
  // Tên gọi tắt trùng nhau (hai mục "DuPont – …") thì ghi đủ tên.
  const shortNames = [entry, ...siblings].map((candidate) => shortTitle(entryTitle(candidate)));
  const chipName = (candidate: QuantEntry) => {
    const short = shortTitle(entryTitle(candidate));
    return shortNames.filter((name) => name === short).length > 1 ? entryTitle(candidate) : short;
  };
  const available = entry.status === "implemented" || entry.status === "partial";
  // Bảng cấu hình (vd backtest.EXECUTION) không nhận gì từ người gọi.
  const hasInputs = Boolean(entry.data || entry.inputs?.length || entry.params?.length);
  // Mẫu nến chỉ có một cột trùng mã hàm, ý nghĩa của số trả về đã nằm ở phần nhận diện.
  const outputs = entry.group === "cdl" ? [] : entry.outputs ?? [];
  const labelledOutputs = outputs.some((output) => output.label);

  return (
    <div className="space-y-3 pb-2">
      <nav aria-label="Đường dẫn" className="flex flex-wrap items-center gap-1 text-[12px] text-[var(--color-muted)]">
        <Link href={{ pathname: "/thu-vien", query: kept }} className="hover:text-[var(--color-accent)]">← Thư viện chỉ báo</Link>
        <span aria-hidden>/</span>
        <Link href={{ pathname: "/thu-vien", query: { ...kept, group: entry.group } }} className="hover:text-[var(--color-accent)]">{entry.group_label}</Link>
        {entry.category ? <><span aria-hidden>/</span><span>{entry.category}</span></> : null}
      </nav>

      <header className="space-y-1.5">
        <h1 className="text-lg font-bold leading-tight tracking-tight sm:text-xl">{title}</h1>
        <p className="text-[13px] text-[var(--color-muted)]">
          {english ? `${english} · ` : null}
          <code className="break-all font-mono text-[12px]">{entry.id}</code>
        </p>
        <div className="flex flex-wrap items-center gap-1.5">
          <StatusBadge status={entry.status} label={labels.status[entry.status] ?? entry.status} />
          <ParityBadge status={entry.parity.status} label={labels.parity[entry.parity.status] ?? entry.parity.status} />
          {entry.usage.gen6 ? <UsageBadge kind="gen6" /> : null}
          {entry.usage.stage === "production" ? (
            <UsageBadge kind="ssi" />
          ) : isProduction(entry) ? (
            <UsageBadge kind="production" />
          ) : entry.usage.stage === "shadow" ? (
            <UsageBadge kind="trial" />
          ) : null}
        </div>
      </header>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0 space-y-3">
          <Section title="Định nghĩa">
            <p className="max-w-[70ch] text-[15px] leading-relaxed"><QuantText text={entry.plain ?? entry.summary} /></p>
            {entry.reading ? (
              <>
                <SubHeading>Cách đọc</SubHeading>
                <p className="mt-0.5 max-w-[70ch] text-[14px] leading-relaxed"><QuantText text={entry.reading} /></p>
                {TOOL_GROUPS.has(entry.group) ? null : (
                  <p className="mt-2 text-[11.5px] text-[var(--color-muted)]">
                    Đây là cách hiểu phổ biến trên thị trường, không phải khuyến nghị mua bán và không phải luật chấm điểm của SSI.
                  </p>
                )}
              </>
            ) : null}
          </Section>

          <Section title={candles ? "Cách nhận diện" : "Công thức"}>
            {candles ? (
              <p className="max-w-[70ch] text-[13px] leading-relaxed"><QuantText text={candles} /></p>
            ) : (
              <ul className="space-y-1.5 text-[13px] leading-relaxed">
                {formulaSteps(entry.summary).map((step, index) => <li key={index}><QuantText text={step} /></li>)}
              </ul>
            )}
            {symbols.length ? (
              <>
                <SubHeading>Ký hiệu trong công thức</SubHeading>
                <dl className="mt-1 divide-y divide-[var(--color-border)]">
                  {symbols.map(([symbol, meaning]) => (
                    <Row key={symbol} label={<code className="font-mono text-[12px] text-[var(--color-ink)]">{symbol}</code>}>
                      <QuantText text={meaning} />
                    </Row>
                  ))}
                </dl>
              </>
            ) : null}
            <SubHeading>Thông tin thêm</SubHeading>
            <dl className="mt-1 divide-y divide-[var(--color-border)]">
              {entry.reference && entry.reference !== "—" ? <Row label="Nguồn công thức"><QuantText text={entry.reference} /></Row> : null}
              {entry.confidence ? <Row label="So với nơi khác">{labels.confidence[entry.confidence] ?? entry.confidence}</Row> : null}
              {entry.unit ? <Row label="Đơn vị">{labels.units?.[entry.unit] ?? entry.unit}</Row> : null}
              <Row label="Kết quả">{labels.returns[entry.returns] ?? entry.returns}</Row>
              <ExtraFacts entry={entry} />
            </dl>
            {spec ? (
              <a href={spec} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex min-h-[32px] items-center text-[12.5px] font-medium text-[var(--color-accent)] hover:underline">
                Mở tài liệu gốc trên GitHub ↗
              </a>
            ) : null}
          </Section>

          {available && hasInputs ? (
            <Section title="Tham số và dữ liệu">
              <dl className="divide-y divide-[var(--color-border)]">
                <Row label="Dữ liệu SSI">{entry.data ? (DATA_ROLE_LABELS[entry.data] ?? entry.data) : "Người gọi tự truyền vào (không lấy sẵn từ dữ liệu SSI)"}</Row>
                {entry.inputs?.length ? (
                  <Row label="Đầu vào">
                    <ul className="space-y-0.5">
                      {entry.inputs.map((input) => {
                        const meaning = entry.input_labels?.[input] ?? labels.inputs[input];
                        return (
                          <li key={input}>
                            <code className="font-mono text-[12px]">{input}</code>
                            {meaning ? <span className="text-[var(--color-muted)]">: <QuantText text={meaning} /></span> : null}
                          </li>
                        );
                      })}
                    </ul>
                  </Row>
                ) : null}
                <Row label="Tham số">
                  {entry.params?.length ? (
                    <ul className="space-y-0.5">
                      {entry.params.map((param) => (
                        <li key={param.name}>
                          <code className="font-mono text-[12px]">
                            {param.name} = {param.required ? "bắt buộc" : formatDefault(param.default)}
                          </code>
                          {param.label ? <span className="text-[var(--color-muted)]">: <QuantText text={param.label} /></span> : null}
                        </li>
                      ))}
                    </ul>
                  ) : "Không có"}
                </Row>
              </dl>
              {outputs.length ? (
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full text-[12px]">
                    <thead className="text-left text-[11px] text-[var(--color-muted)]">
                      <tr className="border-b border-[var(--color-border)]">
                        <th className="py-1 pr-3 font-medium">Cột kết quả (tham số mặc định)</th>
                        {labelledOutputs ? <th className="py-1 pr-3 font-medium">Ý nghĩa</th> : null}
                        <th className="py-1 text-right font-medium">Có số từ phiên thứ*</th>
                      </tr>
                    </thead>
                    <tbody className="tabular">
                      {outputs.map((output) => (
                        <tr key={output.name} className="border-b border-[var(--color-border)] align-top last:border-0">
                          <td className="py-1 pr-3 font-mono [overflow-wrap:anywhere]">{output.name}</td>
                          {labelledOutputs ? <td className="py-1 pr-3"><QuantText text={output.label ?? ""} /></td> : null}
                          <td className="py-1 text-right">{output.first === null ? "—" : output.first + 1}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="mt-1 text-[11px] text-[var(--color-muted)]">* Đo trên chuỗi mẫu 400 phiên cố định; với chỉ báo đổi chiều (PSAR, Supertrend) con số phụ thuộc dữ liệu.</p>
                </div>
              ) : null}
            </Section>
          ) : null}

          {python ? (
            <Section title="Cách gọi trong code">
              <CodeBlock code={python} />
              {cli ? <div className="mt-2"><CodeBlock code={cli} /></div> : null}
              <p className="mt-2 text-[11.5px] text-[var(--color-muted)]">
                Chạy trong repo (Python 3.11+, chỉ thư viện chuẩn). Kết quả ghi kèm release SSI để tái lập. {catalog.rule}
              </p>
            </Section>
          ) : null}
        </div>

        <div className="min-w-0 space-y-3">
          <Section title="Nơi dùng">
            <dl className="divide-y divide-[var(--color-border)]">
              <Row label="Giai đoạn">{labels.stage[entry.usage.stage] ?? entry.usage.stage}</Row>
              {entry.usage.gen6 ? <Row label="Gen 6">{entry.usage.gen6}</Row> : null}
              {entry.usage.production_fields?.length ? (
                <Row label={isProduction(entry) ? "SSI dùng ở" : "SSI chạy thử"}>
                  <ul className="space-y-0.5">
                    {entry.usage.production_fields.map((field) => (
                      <li key={field.field}>
                        <code className="font-mono text-[12px]">{field.field}</code>
                        <span className="text-[var(--color-muted)]">: {field.note}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-1 text-[11px] text-[var(--color-muted)]">
                    {usageNote(entry.usage.production_fields)}
                  </p>
                </Row>
              ) : null}
            </dl>
          </Section>

          <Section title="Đối chiếu đáp án mẫu">
            <div className="flex flex-wrap items-center gap-2">
              <ParityBadge status={entry.parity.status} label={labels.parity[entry.parity.status] ?? entry.parity.status} />
            </div>
            {entry.parity.note ? <p className="mt-2 text-[12.5px] leading-relaxed"><QuantText text={entry.parity.note} /></p> : null}
            {entry.parity.answers?.length ? (
              <p className="mt-2 text-[12px] text-[var(--color-muted)]">
                Tên trong đáp án mẫu: {entry.parity.answers.map((answer) => <code key={answer} className="mr-1 font-mono">{answer}</code>)}
              </p>
            ) : null}
            <p className="mt-2 text-[11.5px] text-[var(--color-muted)]">
              Đáp án mẫu là kết quả của {catalog.reference.package} {catalog.reference.version} trên cùng dữ liệu SSI, chụp {catalog.reference.captured_at ?? "—"} ở release {catalog.reference.raw_release_id ?? "—"}.
            </p>
          </Section>

          {siblings.length ? (
            <Section title={`Cùng nhóm: ${entry.category || entry.group_label}`}>
              <div className="flex flex-wrap gap-1.5">
                {siblings.map((sibling) => (
                  <Link
                    key={sibling.id}
                    href={{ pathname: `/thu-vien/${sibling.id}`, query: kept }}
                    prefetch={false}
                    title={sibling.id}
                    className="inline-flex min-h-[28px] items-center rounded-md border border-[var(--color-border)] px-2 py-0.5 text-[12px] leading-snug hover:border-[var(--color-accent)] hover:text-[var(--color-accent)]"
                  >
                    {chipName(sibling)}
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
