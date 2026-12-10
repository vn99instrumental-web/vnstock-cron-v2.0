# Gen 6 / SSI: việc còn pending

Cập nhật: 2026-12-10. Repo: `vn99instrumental-web/vnstock-cron-v2.0`, `main` đã merge PR #101–#108. Quy tắc đích: [GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md](GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md).

## Bằng chứng mới và thứ tự xử lý 10/12

- Gen 6 workflow thiếu source credentials đã được sửa trong PR #106; run [#48104338119](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48104338119) collect qua vnstock, tính và publish thành công. SSI đã publish nhiều cadence trong lúc Gen 6 thất bại trước đó, chứng minh đường GitHub độc lập khi Gen 6 lỗi. Live n8n graph vẫn chưa đọc được.
- SSI weekly [#48106291377](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48106291377) lưu raw `20261208T162937Z-d06650ae`: quarterly income/cash và annual income/cash đều 100/100 thành công. PR #107 sửa FHSC wire `period=annual` sau probe một mã. SSI serving 10/12 vẫn dùng bootstrap cho 31 mã tài chính vì annual chính thức 2025 cũ hơn bootstrap 2026-Q3; cần chọn FHSC TTM 2026-Q3 khi mới hơn annual.
- SSI V3 `securitiesSummary` có `totalBuy/totalSell` là **khối lượng cổ phiếu**, `totalTradeBuy/totalTradeSell` là **giá trị VND**, không phải số lệnh/khối lượng cho mẫu số `depth_wall`. Probe 08/12 trả các trường này bằng 0; FHSC active-session FPT có ngày 13/11. Không lấy dữ liệu Gen 6 hay dùng sai đơn vị để lấp tín hiệu; tiếp tục tìm SSI current-session order count hợp lệ.
- PR #108 đã sửa Vercel Ignored Build Step để deploy khi `output/serving` đổi. Production Gen 6/SSI đều có build READY; API parity 10/12 vẫn HTTP 409 vì observation Gen 6 14:34 khác SSI 14:25. Đây là input drift, không phải kết quả so công thức. UI sau đăng nhập chưa xác minh.
- PR [#109](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/pull/109) đã merge tại `54686b5f`, source-boundary CI PASS. Calculation-only [#48509060266](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/48509060266) dùng lại raw `20261210T072642Z-e6ee9179`, bước persist raw **skipped**, publish score `357e670c7` và revalidate PASS. Trong 100 mã serving: 69 CFO từ FHSC quý, 31 từ FHSC bốn quý TTM, **0 từ bootstrap**. Vercel production `dpl_8CvYf6ZcYTomoNYPVHNboND4Wpek` READY đúng commit score; live API vẫn HTTP 409 `INPUT_DRIFT` (Gen 6 14:34, SSI 14:25, 0 mã so được).
- Thứ tự tiếp theo: điều tra nguồn trade count cùng phiên và observation alignment, rồi so 17 signals/score/decision/display. Kiểm toán Gen 6 fallback FHSC active-session: probe trực tiếp FPT ngày 08/12 chỉ trả quan sát 13/11, trong khi cache Gen 6 đang gắn trade-size FHSC với ngày 08/12; phải xác minh vnstock trả đúng kỳ trước khi sửa benchmark. Khi chưa có mẫu số hợp lệ, giữ SSI `depth_wall` null/vàng; không giảm Gen 6 để ép parity.

## Trạng thái production hiện tại

- Theo yêu cầu mới của người dùng, đã chạy **một** SSI weekly collect [#47738151668](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47738151668), lưu raw bất biến `20261207T025026Z-a7a4b6cf` tại commit `06c3db6fc`. FHSC balance sheet, income statement quý và cash flow quý đều thành công **100/100** mã. Hai endpoint annual vẫn **0/100**, lỗi `PROVIDER_HTTP_400:period must be one of: annual_ quarterly` dù request đã gửi `annual_`. Weekly raw có market observation 04/12 15:00 nên guard bỏ qua score publish cũ hơn.
- PR [#105](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/pull/105) merge tại `7da2bbb4`, CI PR/main PASS: SSI tự chuẩn hóa bản ghi FHSC dạng cột rộng `year`/`quarter`; khi annual endpoint lỗi, chỉ dùng TTM từ **bốn quý liên tiếp** và ghi provenance riêng. Raw FHSC bất biến, Gen 6 không tham gia tính.
- Intraday tự động [#47742254370](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47742254370) lưu market raw mới `20261207T032626Z-9955a2c7`. Calculation-only [#47743778320](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47743778320) dùng đúng raw ID đó: bước persist raw **skipped**, tính/publish/revalidate PASS. Commit score `806c98aca`; Vercel `dpl_ENBeQ4zerTujq4si25HwVz38YX76` READY.
- Bản production mới nhất ngày 08/12 là score commit `179a5f11f`, Vercel `dpl_CGkmjXuqDVTY8rp3rYhXnS8gfYg3` READY, SSI observation 08/12 14:25. 100/100 mã có ROE/CFO; CFO **69 quarterly FHSC + 31 FHSC quarterly TTM + 0 bootstrap**. BCTC vẫn tham chiếu weekly raw SSI đã lưu. Raw daily mới nhất `20261208T080644Z-2adc2e02` quan sát thị trường 07/12 15:00 nên không ghi đè serving 08/12. Live parity API vẫn HTTP 409 `INPUT_DRIFT` với Gen 6 04/12 13:35, `compared_symbols=0`; 0/100 mã đủ 17 tín hiệu do `depth_wall` thiếu mẫu số cùng phiên.

## Kế hoạch giảm số lần chạy production và kết quả 07/12

1. **Một PR code**: sửa VNINDEX raw về đúng đơn vị điểm; đổi tham số FHSC statement thành `quarterly`/`annual_`; regression test với raw SSI thực tế. Điều tra trade size chỉ từ raw SSI/FHSC cùng phiên, không lấp `depth_wall` khi không có mẫu số. Giữ Gen 6 nguyên trạng.
2. **Một vòng CI trước production**: source-boundary validator, unit tests về collector, chuẩn hóa, 17 signals và build web nếu web đổi. Chỉ sửa theo lỗi CI trước khi collect lại; không dùng provider để thử code.
3. Người dùng sau đó yêu cầu chạy ngay một lần: weekly collect #47738151668 đã lưu raw; calculation-only #47743778320 dùng lại raw intraday mới sau khi PR #105 merge. Không recollect BCTC để thử công thức. Export n8n vẫn định intraday 09:25/10:25/11:25/13:25/14:25, daily 15:05 ngày thường và weekly Chủ nhật 07:15 ICT; không tạo scheduler trùng.
4. Dùng output Gen 6 native của cùng observation làm **benchmark đọc-only** để so 100 mã, 17 signals, score, decision, display và coverage trên live API/UI. Nếu hai engine vẫn ghi observation khác nhau, báo `INPUT_DRIFT`, không tuyên bố parity. Weekly export dispatch hai job độc lập, **không** thay thế bài thử SSI khi Gen 6 tắt; bài thử đó vẫn pending riêng.
5. Xác minh n8n live graph và một cadence thật; chỉ sửa workflow active tại chỗ nếu khác export. Gen 6 chỉ được cân nhắc tắt lâu dài sau khi SSI đạt đủ nguồn, formula parity, UI, provenance và bài thử Gen 6-off.

SSI hiện chấm 100/100 mã nhưng 0/100 mã đủ 17 tín hiệu; `depth_wall` thiếu toàn bộ do mẫu số trade size cùng phiên không có. BCTC quý đã đủ 100/100 ở ba endpoint, nhưng annual direct vẫn lỗi 100/100 ở hai endpoint. API production so Gen 6 04/12 13:35 với SSI 08/12 14:25 và bỏ qua so công thức. Đây là các gate P0 độc lập, không được gộp thành một tuyên bố parity.

PR #104 đã merge tại `0d88747e69de8a68cf6d4e7cda6e270af6204c9c`: sửa VNINDEX, FHSC period và chặn trade size sai phiên; CI trên PR/main PASS. Vercel bỏ qua build Python/docs; publication SSI tiếp theo đã tạo deployment dữ liệu riêng.

Run SSI intraday tự động [#36](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/47735474759) sau merge PR #104 đã publish release `20261207T022626Z-e3ad8d5e`, feature `3.3.2`, prior VNINDEX close `1659.55` điểm (đơn vị đã đúng). Đây là mốc lịch sử trước weekly collect và PR #105; trạng thái hiện tại ở phần đầu tài liệu.

## Ranh giới bắt buộc

- Gen 6 tự collect dữ liệu đầu vào qua thư viện `vnstock` Gen 6 và tính chỉ báo qua đường `vnstock`/`vnstock_quant`; giữ cache, lịch sử và serving riêng.
- SSI tự collect dữ liệu hiện tại từ SSI và Finhay (FHSC). SSI tham chiếu định nghĩa chỉ báo, cách chuẩn hóa và nội suy (khi cần) của Gen 6 như đặc tả, rồi tự triển khai phép tính. Không import module runtime hoặc đọc feature, signal, factor, score, decision, ledger hay current serving của Gen 6.
- Ngoại lệ duy nhất cho dữ liệu có gốc Gen 6 là bootstrap **quá khứ trước cutoff**, copy thủ công một lần vào namespace SSI bất biến. Bootstrap không được refresh và không dùng score/signal/decision Gen 6 để tính SSI hiện tại.
- Tắt hoặc lỗi Gen 6 không được ngăn SSI collect, calculate, publish, revalidate hoặc render. Parity/drift chỉ báo cáo sau khi hai đầu ra độc lập có cùng observation; không khóa đường SSI.

## Trạng thái đã xác minh

- PR #99 tách runtime SSI khỏi calculated namespace Gen 6; PR #100 đã merge phần BCTC độc lập và bootstrap SSI. Cặp production trên raw `20261204T042630Z-3df5fdba` đã báo parity 100 mã x 3 profile, BUY 40/68/43 và live API PASS theo bằng chứng ghi ở branch PR #101.
- PR #101 đã **merge** tại `825f65f8`. SSI calculation-only run #34 trên raw đang serve `20261204T072640Z-0e6a1790` SUCCESS; không recollect, đã publish commit `82a81e8ad` và Vercel revalidate SUCCESS. Vercel báo deployment của commit dữ liệu hoàn tất. Kiểm tra UI có đăng nhập và parity cùng observation còn pending.
- PR #102 tách nguồn đã merge; source-boundary CI và Web quality gate trên head `02be4388` đều PASS. Local ESLint, TypeScript và Next.js build cũng PASS. Máy local chưa có Python để chạy test Python.
- Vercel deployment production `dpl_3G7PUZoGZqkve2FUZY5sehJJVsVL` ở trạng thái READY cho merge PR #101 (`825f65f8`). Chưa xác minh API/UI live sau deploy.
- API production `/api/dashboard-parity` hiện trả HTTP 409 vì serving ngày 2026-12-04 có Gen 6 snap `13:35` và SSI snap `14:25`; chưa thể kết luận về lệch công thức từ cặp này. SSI serving vẫn dùng raw `20261204T072640Z-0e6a1790`. Raw pointer mới hơn `20261204T080635Z-ff52d870` lại chứa observation 2026-12-03; không được dùng nó ghi đè serving hiện tại.
- Vercel production deployment của PR #102 `dpl_9G1Ks9SCb4QfvtaKwWtVFFGSyt8k` đã READY. API schema 2 báo riêng Gen 6 release `20261204T080733Z` và SSI raw `20261204T072640Z-0e6a1790`, nhưng vẫn HTTP 409 FAIL vì dữ liệu hiện tại chưa parity.
- PR #103 đã merge; CI Python và Web quality gate trên PR/main đều PASS, Vercel báo deployment hoàn tất. Guard SSI so ngày **và giờ** thị trường; run #34 xác minh retry cùng phiên. API parity v3 live báo `INPUT_DRIFT` cho cả 3 profile, `compared_symbols=0` và không đếm sai signal mismatch khi hai observation khác nhau.
- Chẩn đoán 2026-12-05: raw SSI `index_ohlcv` của release `20261204T072640Z-0e6a1790` có VNINDEX close `1649.74` cho 2026-12-03, nhưng `load_ssi_market_history_through` đang chia cả raw VNINDEX cho `1000` như giá cổ phiếu. SSI serving ghi prior VNINDEX close `1.65`, EMA20 `4.35`, EMA50 `133.91`, market regime `DOWNTREND`; Gen 6 serving ghi close `1649.74` và regime `UPTREND`. Đây là lỗi chuẩn hóa đầu vào SSI đã xác định, ngoài lệch observation 13:35/14:25. Chưa thể quy toàn bộ chênh BUY cho riêng lỗi này khi chưa tính lại và so cùng observation.
- n8n workflow `RPjyobbCgj9dcOLM` active, 3 triggers, `availableInMCP=false`; chưa đọc được graph live. Không tạo scheduler thứ hai.

## Task pending theo thứ tự ưu tiên

| Ưu tiên | Task | Trạng thái / tiêu chí hoàn tất |
|---|---|---|
| P0 | Sửa thang giá VNINDEX trong SSI raw features | **PROD UNIT VERIFIED, PARITY PENDING**. PR #104 bỏ phép chia `1000` chỉ cho `index_ohlcv`, giữ chuẩn hóa giá cổ phiếu và thêm regression test; run #36/Vercel đã ghi prior VNINDEX `1659.55` điểm. Cần cùng observation với Gen 6 để so EMA/regime/tín hiệu. |
| P0 | FHSC BCTC quý và annual | **PROD VERIFIED**. Weekly raw `20261208T162937Z-d06650ae` có quarterly và annual income/cash flow thành công 100/100 với `period=annual`; serving mới dùng 69 quý + 31 TTM FHSC, 0 bootstrap. Tiếp tục theo dõi độ mới của annual chính thức. |
| P0 | Khôi phục `depth_wall` từ dữ liệu SSI/FHSC hợp lệ | **GUARD MERGED, PENDING SOURCE/FORMULA**. PR #104 ngăn dùng trade size của phiên trước chỉ vì HTTP fetch/update mới. Current SSI/FHSC trả trade/order count bằng 0 sau phiên, nên mẫu số thiếu cho 100 mã dù Bid/Ask có. Tìm dữ liệu cùng phiên trong SSI-owned raw, kiểm chứng đơn vị và as-of, tính độc lập; nếu không có, giữ null/vàng và đo coverage. |
| P0 | Chứng nhận SSI sẵn sàng thay Gen 6 | **PENDING GATE**. 100 mã có score chưa đủ: cần coverage các 17 tín hiệu, nguồn BCTC/market tươi, parity khi cùng observation, Gen 6-off SSI publish, và API/UI live ổn định. Chỉ sau đó mới lên kế hoạch tắt Gen 6; không xóa Gen 6 để ép parity. |
| P0 | Tách nguồn Gen 6 khỏi raw SSI/Finhay trong luồng production | **MERGED/VERCEL READY, PENDING LIVE PROOF**. PR #102 cho dispatcher gọi Gen 6 native `vnstock` và SSI trực tiếp thành hai job không có `needs`; CI đã PASS. Cần xác minh graph n8n và provenance của một cadence live. |
| P0 | Bỏ parity gate khỏi đường publish SSI | **MERGED, PENDING LIVE PROOF**. PR #102 bỏ `enforce_parity`; drift vẫn non-blocking. Cần live Gen 6-off run. |
| P0 | Kiểm thử tắt/lỗi Gen 6 trên toàn luồng | **PENDING TEST/PROD**. Một cadence vẫn phải collect SSI/Finhay, tính, publish, revalidate và mở dashboard SSI; có log/metadata chứng minh không đọc Gen 6. |
| P0 | Kiểm chứng provenance và công thức SSI độc lập | **PENDING GATE**. Validator/test phải chứng minh dữ liệu hiện tại chỉ từ SSI/Finhay hoặc SSI-owned last-known-good; interpolation/normalization/17 signals tự tính, chỉ dùng Gen 6 làm expected output trong test; bootstrap chỉ past-only. |
| P0 | Xác minh production sau merge PR #101 về parity hiển thị chi tiết | **CALCULATION-ONLY/PUBLISH/REVALIDATE DONE; PARITY/UI PENDING**. Run #34 trên release đang serve SUCCESS và raw persistence bị skip. Cần cặp Gen 6/SSI cùng observation để xác minh display parity và kiểm tra UI có đăng nhập. |
| P0 | Xác minh parity API và UI sau các thay đổi | **PENDING PROD**. Live `/api/dashboard-parity` phải PASS cho cùng observation, gồm chỉ báo, BCTC, insider, Bid/Ask, liquidity wall, score và decision; kiểm tra trực quan có phiên đăng nhập cho `/today`, `/ssi`, `/ssi/today`. Không dùng parity làm điều kiện SSI chạy. |
| P1 | Sửa workflow n8n đang active **tại chỗ** | **BLOCKED LIVE ACCESS**. Khi đọc được graph, thay luồng shared-raw bằng hai đường nguồn độc lập dưới một schedule owner, giữ credential, không tạo workflow active trùng. |
| P1 | Quan sát một cadence live sau sửa n8n | **PENDING N8N**. Xác nhận Gen 6 dùng vnstock, SSI dùng SSI/Finhay, đầu ra tách riêng và SSI vẫn hoàn tất khi Gen 6 bị tắt/lỗi. |
| P1 | Thiết kế replay native Gen 6 từ input riêng | **PENDING CODE**. Native Gen 6 rerun hiện có thể collect lại; nếu cần retry chỉ phần tính toán, phải lưu/verify input Gen 6 và không dùng raw SSI. |
| P2 | Theo dõi coverage, provenance và drift | **PARTIAL PROD**. Duy trì cảnh báo thiếu dữ liệu SSI theo `null`/vàng; không hạ coverage Gen 6 để ép parity. |

## Quy tắc triển khai

Mỗi lần sửa code hoặc workflow phải chạy validator boundary, test tính toán và kiểm tra provenance; sau merge mới xác minh GitHub publication, Vercel và live API/UI. Retry calculator dùng input/release hợp lệ của chính engine đó, không gọi lại collector cho cùng dữ liệu. Tài liệu và bằng chứng của kiến trúc shared-raw cũ chỉ là trạng thái lịch sử, không phải chứng nhận cho ranh giới nguồn mới.
