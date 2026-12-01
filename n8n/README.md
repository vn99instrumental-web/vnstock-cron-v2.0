# n8n parallel Gen6 + SSI schedule

Canonical import: `parallel-gen6-ssi-schedule.json`.

n8n là scheduler duy nhất. Mỗi trigger fan-out hai HTTP dispatch độc lập đến đúng repo `vn99instrumental-web/vnstock-cron-v2.0`:

- `gen6_e2e_production.yml`: Gen6 giữ vnstock collector/calculator.
- `ssi_e2e_production.yml`: SSI direct collector/calculator, không vnstock/Gen6.

Lịch `Asia/Ho_Chi_Minh`:

- Intraday thứ Hai–Sáu: 09:25, 10:25, 11:25, 13:25, 14:25.
- Daily thứ Hai–Sáu: 15:05.
- Weekly Chủ nhật: 07:15.

Sau import, chọn predefined GitHub API credential hiện hữu cho sáu HTTP Request nodes. JSON không chứa token/credential ID.

Trước khi activate flow mới, unpublish `Unified SSI FHSC data cadence`/`shared-raw-ssi-fhsc-schedule` để tránh duplicate provider calls. Không kích hoạt cả hai kiến trúc cùng lúc.

Retry SSI calculation: dispatch `ssi_e2e_production.yml` với existing `raw_release_id`. Để trống chỉ khi thực sự muốn collect một release mới. Gen6 retry dùng workflow Gen6 riêng.

Trạng thái code: ready. Trạng thái live activation: chỉ DONE sau khi có workflow ID và một dispatch thành công cho mỗi nhánh.
