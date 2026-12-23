import { redirect } from "next/navigation";
import { DEFAULT_DASHBOARD_PATH } from "@/lib/default-route";

export default function Home() {
  // ADR-037: mặc định SSI độc lập; Gen 6 vẫn ở /today để đối chiếu.
  redirect(DEFAULT_DASHBOARD_PATH);
}
