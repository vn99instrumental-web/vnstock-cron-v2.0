import { NotFoundMessage } from "@/components/not-found-message";
import { DEFAULT_DASHBOARD_PATH } from "@/lib/default-route";

// Địa chỉ không có trong app. Trang chi tiết có thông báo riêng cạnh page.tsx của nó.
export default function NotFound() {
  return (
    <NotFoundMessage title="Không có trang này" href={DEFAULT_DASHBOARD_PATH} linkLabel="Về trang Hôm nay">
      Địa chỉ bị gõ sai, hoặc trang đã được chuyển đi chỗ khác.
    </NotFoundMessage>
  );
}
