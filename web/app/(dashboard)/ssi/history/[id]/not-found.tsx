import { NotFoundMessage } from "@/components/not-found-message";

// Sổ SSI giữ một bản cho mỗi phiên: lượt trong phiên sau ghi đè lượt trước, mã tín hiệu đổi theo giờ chạy.
export default function SsiSignalNotFound() {
  return (
    <NotFoundMessage title="Không tìm thấy tín hiệu này" href="/ssi/history" linkLabel="Về Lịch sử">
      Trong phiên, mỗi lượt chạy mới thay toàn bộ tín hiệu của lượt trước, nên link lưu từ lượt cũ không mở được nữa.
      Link thiếu phần ngày cũng vậy. Bạn có thể tìm lại tín hiệu theo mã và ngày ở tab Lịch sử.
    </NotFoundMessage>
  );
}
