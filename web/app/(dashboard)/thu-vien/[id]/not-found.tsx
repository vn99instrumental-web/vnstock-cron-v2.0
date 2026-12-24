import { NotFoundMessage } from "@/components/not-found-message";

export default function QuantEntryNotFound() {
  return (
    <NotFoundMessage title="Không có hàm này trong thư viện" href="/thu-vien" linkLabel="Về thư viện chỉ báo">
      Mã hàm có dạng <code className="font-mono">nhóm.tên</code>, ví dụ <code className="font-mono">ta.rsi</code> hoặc{" "}
      <code className="font-mono">fa.RT_PRT_ROE</code>.
    </NotFoundMessage>
  );
}
