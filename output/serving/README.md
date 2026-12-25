# Màn hình không còn nằm trên `main`

Từ ADR-056, file màn hình của dashboard nằm ở hai nhánh riêng. Đường dẫn file giữ nguyên, chỉ đổi tên nhánh.

| Màn hình | Nhánh | Mở một file, ví dụ |
|---|---|---|
| SSI, `output/serving/ssi/current/` | [`serving-ssi`](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/tree/serving-ssi/output/serving/ssi/current) | `https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/ic.json` |
| Gen 6, `output/serving/vnstock6/current/` | [`serving-gen6`](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/tree/serving-gen6/output/serving/vnstock6/current) | `https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-gen6/output/serving/vnstock6/current/metadata.json` |

Lấy đủ cả hai bộ vào thư mục repo đang mở:

```bash
python3 -m scripts.serving_branch restore ssi gen6
```

Các file này nằm trong `.gitignore`, nên lấy về rồi không bị commit nhầm.

Còn lại trên `main`:

- `ssi/current/today/ssi-v4.17-independent.json`: hai luồng Zalo trên n8n đọc file này, mỗi lượt vẫn cập nhật.
- `ssi/history-bootstrap/`: lịch sử SSI trước khi có sổ riêng, không đổi.

Màn hình dựng lại được từ sổ cái (`output/history/`) và số gốc (`output/ssi/raw/`), hai nơi này vẫn ở `main` và giữ đủ mọi ngày. Màn hình cũ hơn ADR-056 xem trong lịch sử của `main`.
