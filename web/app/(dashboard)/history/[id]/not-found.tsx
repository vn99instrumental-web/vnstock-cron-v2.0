import { NotFoundMessage } from "@/components/not-found-message";

export default function SignalNotFound() {
  return (
    <NotFoundMessage title="Không tìm thấy tín hiệu này" href="/history" linkLabel="Về Lịch sử">
      Link có thể thiếu phần ngày hoặc bị sao chép thiếu ký tự. Bạn tìm lại theo mã cổ phiếu ở tab Lịch sử.
    </NotFoundMessage>
  );
}
