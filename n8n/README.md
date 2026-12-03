# n8n schedule — collect once, calculate Gen6 và SSI độc lập

Cập nhật: 2026-12-03.

## Canonical target definition

- Existing live workflow ID: `RPjyobbCgj9dcOLM`.
- Canonical export to apply in place: `n8n/shared-raw-ssi-fhsc-schedule.json`.
- All three schedule triggers dispatch only `.github/workflows/unified_raw_gen6_ssi.yml` with `engine=both` and the matching cadence.
- Preserve the existing n8n GitHub credential when replacing nodes.
- Never activate a second scheduled workflow.
- `n8n/parallel-gen6-ssi-schedule.json` is a legacy export and must not be activated: direct fan-out would let both child workflows collect separately when no `raw_release_id` is supplied.

## Current live status

Workflow `RPjyobbCgj9dcOLM` is active with three cadence groups and timezone `Asia/Ho_Chi_Minh`, but its live definition has not been replaced by the canonical export. At 15:05 on 2026-12-03 it dispatched Gen6 native daily run `47063369453` and SSI daily collection run `47063373815` almost simultaneously. This is direct fan-out, not collect-once, and can call providers twice.

Applying the canonical export in place is therefore a P0 operational task. It cannot be completed from a session without n8n MCP/API/UI access; `availableInMCP=false` was last observed. Do not describe the current live workflow as a compatibility dispatcher and do not activate an additional workflow.

## Schedule

- Intraday Monday–Friday: 09:25, 10:25, 11:25, 13:25, 14:25.
- Daily Monday–Friday: 15:05.
- Weekly Sunday: 07:15.

GitHub production workflows are dispatch-only executors; n8n is the schedule owner.

## Production flow

```text
n8n trigger
  -> unified_raw_gen6_ssi.yml
     -> collect SSI/FHSC provider raw once
     -> verify and persist immutable raw_release_id
     -> run Gen6 calculation-only(raw_release_id)
     -> run SSI calculation-only(raw_release_id)
     -> exact parity gate when Gen6 succeeded
     -> publish separate namespaces and revalidate Vercel
```

Gen6 runs before SSI to serialize Git writers. Calculation and failure boundaries remain separate: each engine has its own workflow, storage, health and retry. SSI does not consume Gen6 calculations and can run standalone if Gen6 fails or is disabled.

## Retry rules

- Gen6 retry: dispatch `gen6_e2e_production.yml` with the existing `raw_release_id` and cadence.
- SSI retry: dispatch `ssi_e2e_production.yml` with the same existing `raw_release_id`; use `enforce_parity=true` only when a matching successful Gen6 publication exists.
- Never leave `raw_release_id` blank for a calculator retry, because blank means collect a new release.
- A stale raw release may be verified/stored but must not overwrite a newer serving date.

## Live apply checklist

When n8n MCP/UI access is available:

1. Open the existing workflow `RPjyobbCgj9dcOLM`.
2. Replace its definition with `n8n/shared-raw-ssi-fhsc-schedule.json`.
3. Rebind the existing GitHub credential to the three HTTP Request nodes.
4. Confirm timezone and all seven cron expressions.
5. Publish on the same workflow ID.
6. Confirm only one scheduled workflow is active.
7. Trigger one cadence and verify exactly one collector/unified run is created.

Do not import the export as a second active schedule.

## Production evidence

Raw `20261203T072638Z-8c664685` was reused without recollection by Gen6 run `47062545691` and SSI run `47063018606`. Both published and revalidated Vercel; the exact parity gate passed 100/100 symbols for 4.17, 4.18 and 4.19.
