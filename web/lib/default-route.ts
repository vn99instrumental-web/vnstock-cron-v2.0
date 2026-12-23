// ADR-037 (owner 23/12/2026): dashboard mặc định là SSI độc lập. Gen 6 vẫn chạy và giữ các đường dẫn cũ
// (/today, /buy, …) để đối chiếu; nút chuyển engine ở đầu trang mở được cả hai.
// Profile mặc định bên trong SSI (4.19-shadow) do trang SSI chọn, file này chỉ chọn trang vào.
export const DEFAULT_DASHBOARD_PATH = "/ssi/today";

// Ký tự điều khiển, khoảng trắng và dấu "\" bị chặn: trình duyệt bỏ tab/xuống dòng trong URL
// ("/\t/x.com" thành "//x.com") và coi "\" như "/".
const UNSAFE_PATH_CHARACTERS = /[\u0000-\u001f\u007f\s\\]/;

/**
 * Đường dẫn quay về sau đăng nhập. Chỉ nhận đường dẫn nội bộ bắt đầu bằng một dấu "/".
 * Chặn URL tuyệt đối, "//host" (cùng giao thức) và "@host" ghép sau origin, để link đăng nhập
 * không thể đưa người dùng sang trang khác (open redirect).
 */
export function safeNextPath(value: string | null | undefined): string {
  if (!value || value.length > 512) return DEFAULT_DASHBOARD_PATH;
  if (!value.startsWith("/") || value.startsWith("//")) return DEFAULT_DASHBOARD_PATH;
  if (UNSAFE_PATH_CHARACTERS.test(value)) return DEFAULT_DASHBOARD_PATH;
  return value;
}
