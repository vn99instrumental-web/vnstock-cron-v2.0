import { formulaOfGroups } from "@/lib/interpret";
import { getSsiIndependentDashboard } from "@/lib/ssi-independent";

/**
 * Bản đang xem, nếu đó là một bản SSI chấm theo công thức v5; ngược lại là null. Các trang dùng chung (Thư viện) nhờ vậy
 * biết khi nào mở trong khung của v5. Dữ liệu SSI không đọc được thì trang vẫn mở như thường, theo giao diện chung.
 */
export async function deskVersion(requested: string | string[] | undefined): Promise<string | null> {
  if (typeof requested !== "string" || !requested) return null;
  try {
    const dashboard = await getSsiIndependentDashboard(requested);
    return dashboard && formulaOfGroups(Object.keys(dashboard.latest[0].factors)) === "v5" ? requested : null;
  } catch {
    return null;
  }
}
