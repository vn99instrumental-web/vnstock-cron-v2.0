import { notFound } from "next/navigation";
import SignalDetailPage from "@/app/(dashboard)/history/[id]/page";

export const dynamic = "force-dynamic";

// SSI drill-down under /ssi so the header, navigation and engine switch show
// SSI. It renders the shared detail page, which reads SSI's own ledger.
export default async function SsiSignalDetailPage(props: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ date?: string }>;
}) {
  const { id } = await props.params;
  if (!id.startsWith("ssi_")) notFound();
  return SignalDetailPage(props);
}
