# Quy t?c chu?n: Gen 6 benchmark, SSI standalone

C?p nh?t: 2026-12-04. Repository duy nh?t: `vn99instrumental-web/vnstock-cron-v2.0`.

T?i li?u n?y l? ngu?n quy?t ??nh ?u ti?n cao nh?t cho ki?n tr?c Gen 6/SSI. N?u t?i li?u c? m?u thu?n, ?p d?ng t?i li?u n?y.

## 1. Invariant kh?ng ???c vi ph?m

1. Gen 6 l? benchmark m?t chi?u v? ?? ph? d? li?u, format hi?n th?, c?ng th?c ch? b?o v? scoring.
2. Kh?ng ???c l?m m?t d? li?u Gen 6, ??i d? li?u Gen 6 th?nh null, ho?c ch?n batch Gen 6 k?m h?n ch? ?? t?o parity v?i SSI.
3. SSI l? engine ??c l?p end-to-end. T?t ho?c l?m l?i Gen 6 kh?ng ???c l?m SSI ng?ng collect, calculate, publish ho?c revalidate.
4. Hai engine c? th? nh?n c?ng m?t release provider-raw SSI/FHSC. Chia s? raw kh?ng ph?i l? ph? thu?c Gen 6.
5. Hai engine kh?ng ???c ??c feature, signal, factor, score, decision, ledger hay serving artifact c?a nhau ?? t?nh to?n.
6. Missing ? SSI ph?i gi? null v? highlight v?ng. Kh?ng ???c gi?m benchmark Gen 6 ?? kh?p missing.
7. Retry calculation ph?i d?ng l?i `raw_release_id` ?? l?u; kh?ng recollect n?u raw release c?n h?p l?.

## 2. Snapshot l?ch s? ch? l? migration m?t l?n

`scripts/migrate_ssi_history_bootstrap.py` ch? ???c ch?y th? c?ng m?t l?n cho d? li?u provider-raw c? ng?y tr??c `cutoff_date`.

Sau khi t?o bootstrap:

- D? li?u n?m trong `output/ssi/raw/history-bootstrap/<bootstrap_id>`.
- Manifest ph?i c? `historical_only=true`, `immutable=true` v? `runtime_gen6_dependency=false`.
- SSI ch? ??c b?n copy thu?c namespace SSI; kh?ng ??c l?i Gen 6.
- Scheduled workflow, collector, scorer v? serving c?a SSI b? c?m g?i migration tool.
- Kh?ng refresh bootstrap khi Gen 6 c?p nh?t. D? li?u sau cutoff ph?i do SSI/FHSC collector c?p nh?t.

V? v?y, ?copy m?t l?n? kh?ng c? ngh?a l? m?i l?n update cash flow l?i ??c Gen 6. ?? ch? l? ?i?m kh?i t?o l?ch s? ?? ??ng b?ng.

## 3. Lu?ng runtime chu?n

```text
n8n intraday/daily/weekly
  -> unified collector: persist m?t provider-raw release SSI-first/FHSC fallback
  -> Gen 6 calculator: namespace/cache/serving Gen 6
  -> SSI calculator: namespace/cache/serving SSI
```

Gen 6 ch?y tr??c ?? gi?m xung ??t publish, nh?ng SSI v?n ph?i ???c dispatch n?u Gen 6 l?i. Parity gate l? ki?m tra ch?t l??ng, kh?ng ph?i dependency ?? SSI t?nh ?i?m.

## 4. H?p ??ng BCTC cho SSI standalone

### Thu th?p

- Ngu?n runtime c?a SSI: FHSC direct cho balance sheet, income statement v? cash flow.
- Cadence refresh ??y ??: weekly. Intraday/daily d?ng last-known-good thu?c namespace SSI.
- M?i response ph?i l?u raw envelope, source, endpoint, symbol, parameters, fetched_at, status, row_count v? hash.
- L?i t?ng m? kh?ng ???c x?a d? li?u t?t tr??c ??. M? l?i ???c retry ? l?n weekly ti?p theo ho?c repair run d?ng c?ng collector SSI.
- Kh?ng d?ng `output/finance/cache`, `output/vnstock6`, `output/history/vnstock6` hay module `scripts/vnstock6_*` l?m fallback SSI.

### Chu?n h?a v? t?nh to?n

- Ch?n k? b?o c?o theo ng?y t?n hi?u; kh?ng d?ng b?o c?o c?ng b? sau ng?y ch?m ?i?m.
- Chu?n h?a alias, d?u, ??n v? v? k? qu?/n?m trong SSI normalization/feature engine.
- C?ng th?c signal/factor/score ph?i benchmark theo Gen 6 nh?ng ???c tri?n khai v? test trong module SSI.
- Provenance c?a t?ng ch? b?o ph?i ch? ra current SSI release, SSI last-known-good ho?c immutable SSI history bootstrap.

### ?i?u ki?n cutover parity BCTC

Kh?ng ???c tuy?n b? ?same data & scoring? ch? v? c?ng field name. Tr??c khi parity BCTC ???c b?t b?t bu?c:

1. ?? raw FHSC h?p l? theo ng??ng coverage cho c? ba b?o c?o.
2. So kh?p symbol-period-item sau alias v? unit normalization.
3. So kh?p cash-flow/fundamental/growth signal v?i benchmark Gen 6.
4. M?i mismatch ph?i ph?n lo?i th?nh source difference, period selection, alias/unit ho?c formula.
5. Ch? publish parity khi gate 17 signal, score, decision v? display ??u pass; Gen 6 kh?ng b? gi?m coverage.

## 5. Audit x?c minh ng?y 2026-12-04

Gen 6 ?? ???c kh?i ph?c c?c b? t? raw release `20261203T072638Z-8c664685` k?t h?p fallback BCTC l?ch s? do Gen 6 s? h?u:

- 100 m? cho m?i profile 4.17, 4.18 v? 4.19.
- `s_cf_core`: 100/100 m?.
- `s_insider`: 74/100 m?.
- `s_depth_wall`: 83/100 m?.
- Candidate validation: PASS, 300 serving rows, 0 failed symbol.

SSI hi?n ch?a ??t parity BCTC:

- Cash-flow signal kh? d?ng 64/100 trong raw audit hi?n t?i.
- History bootstrap c? balance 93, income 94 v? cash-flow 90 envelope usable.
- 10 m? kh?ng c? cash-flow raw usable trong bootstrap: BWE, CTS, MBB, MSB, PC1, PLX, VIC, VND, VPB, VRE.
- Khi b? sector exclusion v? t?nh tr?c ti?p t? FHSC hi?n t?i, v?n c? 25 m? l?ch cash-flow signal so v?i Gen 6. ??y l? kh?c bi?t raw/k?/chu?n h?a c?n x? l?, kh?ng ???c che b?ng c?ch h? Gen 6.

## 6. Acceptance gates

SSI ch? ???c g?i l? standalone v? parity khi ??ng th?i ??t:

- `python -m scripts.validate_ssi_standalone` PASS.
- Workflow runtime kh?ng g?i migration tool ho?c namespace Gen 6.
- T?t Gen 6 v?n collect/calculate/publish SSI th?nh c?ng t? SSI/FHSC raw.
- Gen 6 benchmark coverage kh?ng gi?m.
- BCTC provenance v? point-in-time selection h?p l?.
- Today/Buy c?a ba scoring profile c? c?ng schema, format, ??n v? v? adapter.
- Gate so s?nh 17 signal, score, decision, display PASS tr?n c?ng market observation.
