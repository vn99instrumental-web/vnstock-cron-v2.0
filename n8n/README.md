# n8n schedule — Gen6 + SSI độc lập
## Canonical collect-once schedule - 2026-12-02

This section supersedes the legacy fan-out instructions below.

- Export to apply on live workflow `RPjyobbCgj9dcOLM`: `n8n/shared-raw-ssi-fhsc-schedule.json`.
- Each of the three trigger nodes dispatches `.github/workflows/unified_raw_gen6_ssi.yml` with `engine=both`.
- For an emergency/manual production run without n8n, create a uniquely named `unified-run-*` branch. This path is intentionally fixed to `daily + both`; n8n remains the normal cadence owner.
- The GitHub orchestrator collects SSI/FHSC raw once, persists the release, waits for Gen 6, then runs SSI with the same `raw_release_id`.
- Do not activate a second scheduled n8n workflow. Update the existing workflow in place, preserve its GitHub credential, then publish once.
- Manual calculator retry supplies an existing `raw_release_id`; it must not call the collector again.

Canonical direct fan-out definition: `n8n/parallel-gen6-ssi-schedule.json`.

## Lịch live

Workflow hiện tại:

- ID: `RPjyobbCgj9dcOLM`
- Name: `Unified SSI FHSC data cadence`
- State: active
- Trigger count: 3
- Timezone: `Asia/Ho_Chi_Minh`
- `availableInMCP=false`

Lịch:

- Intraday thứ Hai–Sáu: 09:25, 10:25, 11:25, 13:25, 14:25.
- Daily thứ Hai–Sáu: 15:05.
- Weekly Chủ nhật: 07:15.

## Luồng production hiện tại

```text
n8n trigger
  -> legacy compatibility dispatcher (GitHub, không collect)
     -> gen6_e2e_production.yml (vnstock collector + Gen6 calculator/storage)
     -> ssi_e2e_production.yml (SSI/FHSC direct collector + SSI calculator/storage)
```

Hai workflow đích có concurrency, raw namespace, calculated storage, health và failure boundary riêng. Compatibility hop không chia sẻ calculated output và không làm scorer phụ thuộc nhau; nó chỉ thêm một dispatcher run.

SSI workflow:

1. Collect một release mới khi `raw_release_id` trống.
2. Verify và persist immutable raw trước calculation.
3. Monotonic gate chặn candidate cũ hơn current serving date.
4. Tính 4.19, 4.18, 4.17 từ cùng raw release.
5. Ghi health/publish/revalidate độc lập.

Run `46923007982` chứng minh calculation-only dùng raw `20261202T073115Z-b51a5a2e`: persist skipped, không provider call, calculate/publish/revalidate PASS.

## Retry

- SSI calculation retry: dispatch `ssi_e2e_production.yml` với existing `raw_release_id`.
- Để trống `raw_release_id` chỉ khi cần collect release mới.
- Gen6 retry dùng workflow Gen6 riêng.
- Nếu candidate raw cũ hơn serving, workflow kết thúc success sau khi lưu raw và skip calculate/publish.

## P2: direct fan-out

Khi workflow live được bật “Available in MCP” hoặc có quyền UI/API sửa definition:

1. Thay definition bằng `n8n/parallel-gen6-ssi-schedule.json`.
2. Gắn GitHub credential hiện hữu cho sáu HTTP Request nodes.
3. Publish trên cùng workflow ID nếu có thể.
4. Xác nhận chỉ một workflow schedule active.
5. Dispatch thử từng cadence và kiểm tra hai workflow đích.

Không import/publish thêm một workflow active khi `RPjyobbCgj9dcOLM` còn active, vì sẽ duplicate provider calls.
