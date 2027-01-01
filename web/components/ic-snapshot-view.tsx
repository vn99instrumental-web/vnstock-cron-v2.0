import { PageHeader, EmptyState } from "@/components/ui";
import { FACTOR_GROUPS, GROUPS_BY_FORMULA, signalName, type Formula } from "@/lib/interpret";
import { FactorVerMatrix, type FactorVerRow } from "@/components/factor-ver-matrix";
import { FactorICTable, type MargRow } from "@/components/factor-ic-table";
import { availableReviewVersions } from "@/lib/scoring-versions";

// Shared IC dashboard view (ADR-028). The Gen 6 page (/ic) and the SSI page
// (/ssi/ic) pass rows that each engine's Python evaluator already computed;
// nothing here calculates IC.


/** Ý nghĩa từng nhân tố (bám định nghĩa pipeline: FACTOR_GROUPS). */
const FACTOR_INFO: Record<string, { label: string; desc: string; members: string[] }> = {
  score_trade: {
    label: "Điểm tổng (score_trade)",
    desc: "Gộp tất cả các nhóm nhân tố thành một điểm cuối — chất lượng của tín hiệu MUA nói chung. IC hàng này thể hiện độ tin cậy của quyết định.",
    members: [],
  },
  ...Object.fromEntries(
    FACTOR_GROUPS.map((g) => [g.key, { label: g.label, desc: g.desc, members: g.members.map(signalName) }]),
  ),
};

/** Diễn giải độ mạnh + hướng của một ô IC (dùng cho tooltip). */
function icMeaning(ic: number | null): { strength: string; dir: string } {
  if (ic === null || !Number.isFinite(ic)) return { strength: "chưa có dữ liệu", dir: "" };
  const a = Math.abs(ic);
  const strength = a < 0.02 ? "gần như không dự báo" : a < 0.05 ? "có tín hiệu" : a < 0.1 ? "tốt" : "rất mạnh";
  const dir = ic > 0 ? "thuận (Điểm cao ⇒ lời cao)" : ic < 0 ? "nghịch (Điểm cao ⇒ lỗ)" : "trung tính";
  return { strength, dir };
}

// ── IC breakdown (chỉ số con / ngành) — ước lượng Spearman gộp, tham chiếu ──
interface BrkRow { key: string; horizon: number; ic: number | null; n: number }
type BrkGroup = { name: string; h: Map<number, { ic: number | null; n: number }> };

function groupBrk(rows: BrkRow[]): BrkGroup[] {
  const m = new Map<string, Map<number, { ic: number | null; n: number }>>();
  for (const r of rows) {
    if (!m.has(r.key)) m.set(r.key, new Map());
    m.get(r.key)!.set(r.horizon, { ic: r.ic, n: r.n });
  }
  const out: BrkGroup[] = [...m.entries()].map(([name, h]) => ({ name, h }));
  out.sort((a, b) => (b.h.get(5)?.ic ?? -99) - (a.h.get(5)?.ic ?? -99)); // mạnh nhất @5d lên đầu
  return out;
}

const HORIZONS = [3, 5, 10];
const FACTOR_ORDER = ["score_trade", ...FACTOR_GROUPS.map((group) => group.key)];
/** `only`: thuật ngữ của riêng một công thức; bỏ trống là dùng cho mọi bản. */
export const TECHNICAL_TERMS: { term: string; meaning: string; formula: string; reading: string; only?: Formula }[] = [
  { term: "Spearman (ρ)", meaning: "Đo mức độ hai biến tăng hoặc giảm cùng thứ tự, không yêu cầu quan hệ tuyến tính.", formula: "ρ = 1 − 6Σd² / [n(n²−1)] (khi không có hạng trùng)", reading: "+1: cùng chiều hoàn toàn; 0: không có quan hệ hạng; −1: ngược chiều hoàn toàn." },
  { term: "IC (Information Coefficient)", meaning: "Spearman giữa điểm tín hiệu hôm nay và lợi nhuận tương lai; đo khả năng xếp hạng cổ phiếu.", formula: "IC = Spearman(score, future return)", reading: "|IC| < 0,02: yếu; 0,02–0,05: có tín hiệu; 0,05–0,10: tốt; > 0,10: mạnh. IC âm là dự báo ngược." },
  { only: "v4", term: "Williams %R", meaning: "Cho biết giá đóng cửa đang nằm gần đỉnh hay đáy của biên giá N phiên.", formula: "%R = −100 × (HighN − Close) / (HighN − LowN)", reading: "Từ −100 đến 0. Dưới −80: quá bán; trên −20: quá mua. Không nên dùng riêng lẻ làm lệnh mua/bán." },
  { only: "v4", term: "Bollinger Bands / %B", meaning: "Đo vị trí giá so với dải biến động quanh trung bình động.", formula: "%B = (Price − Lower Band) / (Upper Band − Lower Band)", reading: "%B < 0: dưới dải dưới; 0–1: trong dải; > 1: trên dải trên. Cần kết hợp xu hướng và khối lượng." },
  { only: "v4", term: "EMA", meaning: "Trung bình động đặt trọng số lớn hơn cho giá gần hiện tại.", formula: "EMAₜ = αPriceₜ + (1−α)EMAₜ₋₁; α = 2/(N+1)", reading: "Giá trên EMA thường thiên tăng; dưới EMA thường thiên giảm. Khoảng cách quá xa có thể báo trạng thái quá căng." },
  { only: "v4", term: "Relative Strength (RS)", meaning: "So sánh hiệu suất của một mã với chỉ số tham chiếu trong cùng giai đoạn.", formula: "RS = (1 + return mã) / (1 + return chỉ số)", reading: "> 1: mã mạnh hơn thị trường; < 1: yếu hơn. RS tăng đều đáng tin hơn một điểm tăng đơn lẻ." },
  { only: "v4", term: "Breakout", meaning: "Giá vượt vùng cản hoặc đỉnh trước, thường dùng để nhận biết xu hướng mới.", formula: "Price > resistance; xác nhận thường kèm Volume / Volume MA > 1", reading: "Tốt hơn khi đóng cửa trên cản và khối lượng tăng. Vượt cản rồi quay xuống nhanh có thể là breakout giả." },
  { only: "v4", term: "Khối lượng so với 4 phiên trước", meaning: "Phiên này khớp nhiều hay ít hơn mức bình quân 4 phiên trước. Trong phiên mới có một phần khối lượng, nên số được quy ra cả ngày theo giờ chụp.", formula: "(KL tới giờ chụp / Phần KL thường có tới giờ đó) / KL bình quân 4 phiên trước − 1", reading: "Trên +20% được cộng điểm, dưới −20% bị trừ; vượt ±50% thì cộng hoặc trừ gấp đôi. Không cho biết bên mua hay bên bán mạnh hơn." },
  { only: "v5", term: "Biến động riêng", meaning: "Mức dao động mỗi phiên của riêng mã, sau khi trừ phần đi theo VN-Index.", formula: "Độ lệch chuẩn của (return mã − β × return VN-Index), 60 phiên", reading: "Thấp là giá đi êm, được cộng điểm. Cao là giá hay giật theo tin riêng, bị trừ." },
  { only: "v5", term: "Tỷ lệ phiên đứng giá", meaning: "Phần số phiên đóng cửa đúng bằng giá hôm trước.", formula: "Số phiên không đổi giá / 252 phiên", reading: "Cao được cộng điểm, thấp bị trừ. Mã ít giao dịch cũng hay đứng giá, nên đọc cùng thanh khoản." },
  { only: "v5", term: "Số phiên đóng cửa giá sàn", meaning: "Trong 120 phiên gần nhất có bao nhiêu phiên mã đóng cửa ở giá sàn, tính cả sát sàn.", formula: "Số phiên giảm hết biên độ / 120 phiên", reading: "Không có phiên nào được cộng điểm, có nhiều phiên bị trừ." },
  { only: "v5", term: "Tỷ lệ phiên tăng giá", meaning: "Phần số phiên đóng cửa cao hơn hôm trước trong một năm.", formula: "Số phiên tăng giá / 252 phiên", reading: "Thấp được cộng, cao bị trừ: trên dữ liệu đã đo, mã tăng nhiều phiên trong năm qua về sau lại kém hơn một chút. Tín hiệu yếu nên chỉ có ít điểm." },
  { only: "v5", term: "E/P (lợi nhuận trên giá)", meaning: "Lợi nhuận bốn quý gần nhất bằng bao nhiêu phần trăm giá cổ phiếu; là số nghịch đảo của P/E.", formula: "E/P = EPS bốn quý / Price = 1 / (P/E)", reading: "Cao là rẻ so với lợi nhuận. Công ty đang lỗ bị trừ hết phần này." },
  { only: "v5", term: "P/B", meaning: "Giá cổ phiếu gấp mấy lần vốn chủ trên mỗi cổ phiếu.", formula: "P/B = Price / Book value per share", reading: "Thấp là rẻ so với vốn chủ. Vốn chủ âm bị trừ hết phần này." },
  { only: "v5", term: "ADX", meaning: "Đo xu hướng rõ tới đâu, không cho biết đang lên hay xuống.", formula: "Trung bình Wilder 14 phiên của |DI⁺ − DI⁻| / (DI⁺ + DI⁻) × 100", reading: "Từ 0 đến 100. Cao là xu hướng rõ, thấp là giá đi ngang." },
  { only: "v5", term: "Choppiness", meaning: "Đo giá đi một mạch hay giằng co trong 14 phiên.", formula: "100 × log₁₀(ΣTrue range / (HighN − LowN)) / log₁₀(N)", reading: "Từ 0 đến 100. Thấp là đi một mạch, cao là giằng co." },
  { only: "v5", term: "Squeeze", meaning: "Giá bị dồn trong biên hẹp bất thường.", formula: "Bollinger (20, 2) nằm gọn trong Keltner (20, 1,5)", reading: "Đang nén bị trừ điểm, không nén thì 0. Nén không cho biết giá sẽ bung ra chiều nào." },
  { only: "v5", term: "R² đường thẳng 20 phiên", meaning: "20 giá đóng cửa gần nhất bám sát một đường thẳng tới đâu.", formula: "R² của hồi quy giá đóng cửa theo số phiên", reading: "Từ 0 đến 1. Gần 1 là đi gọn theo một hướng, gần 0 là đi lộn xộn." },
  { only: "v5", term: "Hurst 126 phiên", meaning: "Giá có thói quen đi tiếp theo chiều cũ hay quay đầu.", formula: "Hệ số R/S (hiệu chỉnh Anis–Lloyd) của lợi nhuận 126 phiên", reading: "Cao là hay đi tiếp, được cộng. Thấp là hay đảo chiều, bị trừ. Không cho biết đang lên hay xuống." },
  { only: "v5", term: "Supertrend", meaning: "Đường chạy theo giá, cách giá một khoảng theo biên dao động. Giá cắt qua đường là xu hướng đổi chiều.", formula: "(High + Low) / 2 ± 3 × ATR 10 phiên", reading: "Giá trên đường là xu hướng lên, được cộng. Giá dưới đường là xu hướng xuống, bị trừ." },
  { only: "v5", term: "Chất lượng doanh nghiệp", meaning: "Công ty đứng thứ mấy so với các công ty cùng ngành, theo tỷ số hợp với ngành đó.", formula: "Ngân hàng: NIM. Chứng khoán, bảo hiểm, tài chính: ROE. Ngành khác: số ngày thu tiền và chu kỳ tiền mặt", reading: "Xếp hạng trong nhóm cùng ngành: tốt hơn phần lớn được cộng, kém hơn phần lớn bị trừ." },
  { only: "v5", term: "NIM (biên lãi thuần)", meaning: "Ngân hàng kiếm được bao nhiêu tiền lãi trên số tài sản sinh lãi.", formula: "Thu nhập lãi thuần 4 quý / Tài sản sinh lãi bình quân", reading: "3,5% nghĩa là mỗi 100 đồng tài sản sinh lãi đem về 3,5 đồng một năm. Cao hơn là tốt hơn." },
  { only: "v5", term: "Số ngày thu tiền (DSO)", meaning: "Bán hàng xong thì trung bình bao nhiêu ngày mới thu được tiền.", formula: "365 × Phải thu khách hàng bình quân / Doanh thu thuần 4 quý", reading: "Thấp là thu tiền nhanh. Chỉ so trong cùng ngành, vì mỗi ngành bán chịu khác nhau." },
  { only: "v5", term: "Chu kỳ tiền mặt", meaning: "Số ngày tiền nằm trong hàng tồn kho và phải thu trước khi quay về.", formula: "Số ngày thu tiền + Số ngày tồn kho − Số ngày trả nhà cung cấp", reading: "Ngắn là đỡ phải bỏ vốn. Số âm nghĩa là thu tiền khách trước khi trả nhà cung cấp." },
  { only: "v5", term: "Vị trí trong biên 52 tuần", meaning: "Giá đang ở đâu giữa đáy và đỉnh của một năm.", formula: "(Price − Low52) / (High52 − Low52)", reading: "0% là đáy, 100% là đỉnh. Gần đỉnh hoặc sát đáy được cộng, khoảng giữa bị trừ." },
  { only: "v5", term: "Cỡ lệnh đặt mua / đặt bán", meaning: "Một lệnh đặt mua trung bình to bằng mấy lần một lệnh đặt bán. Tính mọi lệnh đặt, kể cả lệnh chưa khớp và giao dịch thỏa thuận.", formula: "(Cổ phiếu đặt mua / Số lệnh mua) / (Cổ phiếu đặt bán / Số lệnh bán), 10 phiên trước", reading: "Lệnh mua thường nhỏ hơn lệnh bán. Cao hơn mức thường thấy được cộng điểm, thấp hơn bị trừ. Phiên nào nguồn không đếm lệnh thì bỏ qua." },
  { only: "v5", term: "Lượng đặt mua / lượng khớp", meaning: "Số cổ phiếu được đặt mua, gồm cả giao dịch thỏa thuận, gấp mấy lần số khớp trên sàn.", formula: "Σ cổ phiếu đặt mua (gồm thỏa thuận) / Σ cổ phiếu khớp trên sàn, 3 phiên trước", reading: "Cao hơn mức thường thấy được cộng điểm, thấp hơn bị trừ. Từ 5 lần trở lên hầu hết là do mã vừa có thỏa thuận lớn, không phải do lệnh mua trên sàn dày. Phiên nào nguồn không đếm lệnh thì bỏ qua." },
  { only: "v5", term: "Vòng quay cổ phiếu", meaning: "Mỗi phiên có bao nhiêu phần trăm số cổ phiếu niêm yết sang tay, so với mã đứng giữa danh sách.", formula: "Khối lượng bình quân 20 phiên trước / Số cổ phiếu niêm yết, chia cho trung vị của các mã", reading: "Thấp được cộng, cao bị trừ: trên dữ liệu đã đo, mã ít người giao dịch về sau tốt hơn mã đang sôi động. Điểm cao không có nghĩa là dễ mua bán; hãy xem giá trị giao dịch trước khi đặt lệnh." },
  { only: "v5", term: "Khối lượng co lại", meaning: "Khối lượng gần đây so với mức thường ngày của chính mã.", formula: "Khối lượng bình quân 20 phiên trước / Khối lượng bình quân 120 phiên trước", reading: "Thấp hơn hẳn mức thường được cộng. Gần bằng hoặc cao hơn bị trừ." },
  { only: "v5", term: "Tự doanh 5 phiên", meaning: "Các công ty chứng khoán mua bán ra sao cho chính tài khoản của họ.", formula: "Σ (Tự doanh mua − Tự doanh bán), 5 phiên gần nhất có số", reading: "Mua ròng được cộng, bán ròng bị trừ, quá ít thì 0. Nguồn công bố vào sáng hôm sau; số đã cũ quá vài phiên thì bỏ khỏi điểm." },
  { only: "v5", term: "Giao dịch nội bộ 90 ngày", meaning: "Lãnh đạo doanh nghiệp và những người phải công bố giao dịch đang mua hay bán cổ phiếu của công ty.", formula: "Số lần mua − Số lần bán trong 90 ngày. Mỗi giao dịch tính một lần, kể cả khi mới đăng ký", reading: "Mua nhiều lần hơn được cộng, bán nhiều lần hơn bị trừ. Đếm số lần, không tính số cổ phiếu mỗi lần." },
  { only: "v5", term: "Khối ngoại trong phiên", meaning: "Giá trị mua trừ bán của khối ngoại, so với giá trị khớp của phiên tới giờ chụp.", formula: "(Mua ngoại − Bán ngoại) / Giá trị khớp", reading: "Dương là đang mua ròng. Không tính được khi giao dịch thỏa thuận lớn hơn giá trị khớp." },
  { only: "v5", term: "Mua chủ động", meaning: "Phần khối lượng khớp do bên mua chấp nhận giá đang chào bán.", formula: "KL mua chủ động / (KL mua chủ động + KL bán chủ động)", reading: "Trên 50% là bên mua vội hơn, dưới 50% là bên bán vội hơn." },
  { only: "v5", term: "Bid/Ask ba mức giá", meaning: "Phần chờ mua trong tổng lượng chờ ở ba mức giá tốt nhất mỗi bên, so với mức thường của chính mã.", formula: "KL chờ mua / (KL chờ mua + KL chờ bán) − Trung vị của số này ở 10 phiên trước", reading: "Cao hơn mức thường được cộng, thấp hơn bị trừ. Có mã lúc nào cũng dày một bên, nên không so với 50%. Lệnh chờ đổi nhanh và có thể bị rút, nên đọc cùng khối ngoại và mua chủ động." },
  { only: "v5", term: "Tường thanh khoản so với mức thường", meaning: "Mức giá có nhiều cổ phiếu chờ nhất ở mỗi bên dày hơn thường ngày bao nhiêu lần.", formula: "ln[(Mức dày nhất bên mua / mức thường) / (Mức dày nhất bên bán / mức thường)], mức thường là trung vị 10 phiên trước", reading: "Dương là bên mua dày bất thường hơn, được cộng. Âm là bên bán dày bất thường hơn, bị trừ. Tác dụng nhỏ và hết nhanh, nên chỉ có ít điểm." },
  { only: "v5", term: "Rơi sâu, chờ bật lại", meaning: "Mã đã giảm sâu hơn trung bình các mã tới đâu trong 60 phiên.", formula: "Trung bình các mã − Lợi nhuận 60 phiên của mã; Trung bình các mã − Khoảng cách tới đỉnh 60 phiên của mã", reading: "Dương là giảm sâu hơn trung bình, được cộng. Chỉ vào điểm khi VN-Index đã rơi đủ sâu từ đỉnh 60 phiên; lúc thị trường bình thường nó không giúp xếp hạng tốt hơn." },
  { term: "t-stat", meaning: "Đo hệ số ước lượng lớn bao nhiêu so với sai số của chính nó.", formula: "t = coefficient / standard error", reading: "Quy ước |t| ≥ 2: có ý nghĩa thống kê tương đối; |t| nhỏ: chưa đủ bằng chứng. Không đồng nghĩa chắc chắn có lãi." },
  { term: "R²", meaning: "Tỷ lệ biến động của lợi nhuận được mô hình giải thích trên mẫu đã dùng.", formula: "R² = 1 − SSE/SST", reading: "Từ 0 đến 1; cao hơn là khớp mẫu tốt hơn, nhưng quá cao trên mẫu nhỏ có thể là overfit." },
  { term: "Horizon", meaning: "Số phiên từ ngày phát tín hiệu đến ngày đo lợi nhuận.", formula: "ReturnNh = Price(t+N) / Price(t) − 1", reading: "3d phản ánh ngắn hạn; 5d/10d phản ánh độ bền dài hơn. Khung 1d được ẩn khỏi so sánh chất lượng vì nhiễu cao." },
  { term: "n (cỡ mẫu)", meaning: "Số quan sát hợp lệ dùng để tính chỉ số.", formula: "n = số cặp (score, future return) hợp lệ", reading: "n càng lớn thường càng ổn định. Với bảng ngành, n < 30 nên xem là tham khảo thận trọng." },
];

export interface ICRow {
  config_version: string;
  factor: string;
  horizon: number;
  ic: number | null;
  n: number | null;
  computed_at: string | null;
  sample_kind?: "forward" | "retrospective_backfill";
}

function formatUpdatedAt(value: string | null | undefined): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh" }).format(date);
}

/** Màu diverging: dương xanh lá, âm đỏ, đậm theo |IC| (chuẩn hoá ±0.2). */
function icCell(ic: number | null): { bg: string; fg: string } {
  if (ic === null || !Number.isFinite(ic)) return { bg: "transparent", fg: "var(--color-muted)" };
  const a = Math.min(1, Math.abs(ic) / 0.2) * 0.8;
  const bg = ic >= 0 ? `rgba(22,163,74,${a})` : `rgba(220,38,38,${a})`;
  return { bg, fg: a > 0.45 ? "#fff" : "var(--color-ink)" };
}

/** Bảng heatmap breakdown: hàng = chỉ số/ngành (đã sort theo IC 5d), cột = horizon. */
function BreakdownTable({
  groups, colLabel, nameOf, minN = 30, showSample = false,
}: {
  groups: BrkGroup[];
  colLabel: string;
  nameOf: (k: string) => string;
  minN?: number;
  showSample?: boolean;
}) {
  const rows = groups.filter((g) => (g.h.get(5)?.n ?? 0) >= minN);
  if (!rows.length) return <p className="text-xs text-[var(--color-muted)]">Chưa đủ dữ liệu.</p>;
  return (
    <div className="table-scroll overflow-x-auto rounded-lg border border-[var(--color-border)]">
      <table className="w-full text-sm">
        <thead className="bg-black/[0.03] text-xs text-[var(--color-muted)] dark:bg-white/[0.03]">
          <tr>
            <th className="px-3 py-2 text-left">{colLabel}</th>
            {HORIZONS.map((h) => <th key={h} className="px-3 py-2 text-center">{h}d</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((g) => (
            <tr key={g.name} className="border-t border-[var(--color-border)]">
              <td className="px-3 py-2 font-medium" title={g.name !== nameOf(g.name) ? g.name : undefined}>{nameOf(g.name)}</td>
              {HORIZONS.map((h) => {
                const c = g.h.get(h);
                const ic = c?.ic ?? null;
                const { bg, fg } = icCell(ic);
                const m = icMeaning(ic);
                const title = c
                  ? `${nameOf(g.name)} · sau ${h} phiên\n` +
                    (ic === null ? "Chưa đủ dữ liệu" : `IC ${(ic >= 0 ? "+" : "") + ic.toFixed(3)} — ${m.strength}, ${m.dir}`) +
                    `\nn = ${c.n} quan sát (gộp mọi version)`
                  : "—";
                return (
                  <td key={h} className="tabular min-w-[76px] cursor-help px-3 py-2 text-center" style={{ backgroundColor: bg, color: fg }} title={title}>
                    <div>{ic === null ? "—" : (ic >= 0 ? "+" : "") + ic.toFixed(3)}</div>
                    {showSample && c ? <div className="mt-0.5 text-[10px] opacity-70">n={c.n}</div> : null}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export interface ICCoverageRow {
  scoring_version: string;
  signal_date_min: string | null;
  signal_date_max: string | null;
  signal_days: number;
  signal_rows: number;
  outcome_date_min: string | null;
  outcome_date_max: string | null;
  outcome_rows: number;
  latest_update: string | null;
}

export interface ICIndustryResult {
  version: string;
  data: unknown[];
  error: string | null;
}

export function IcSnapshotView({
  rows,
  marginalRows,
  industryResults,
  coverageRows,
  officialVersions,
  curVer,
  showHeader = true,
  formula = "v4",
  notice,
  emptyHint = "Evaluator Python chưa ghi IC cho nguồn này. IC cần ít nhất 3 ngày có outcome đã chín.",
}: {
  rows: ICRow[];
  marginalRows: (MargRow & { version: string })[];
  industryResults: ICIndustryResult[];
  coverageRows: ICCoverageRow[];
  officialVersions: string[];
  curVer: string;
  showHeader?: boolean;
  /** Công thức của bản đang xem: quyết định nhóm, thuật ngữ và chú giải được hiện. */
  formula?: Formula;
  notice?: string | null;
  emptyHint?: string;
}) {
  const curHasIC = rows.some((row) => row.config_version === curVer);
  const groups = GROUPS_BY_FORMULA[formula];
  const factorVerRows = rows.map((row) => ({
    version: row.config_version, factor: row.factor, horizon: row.horizon, ic: row.ic, n: row.n, sampleKind: row.sample_kind,
  })) as FactorVerRow[];
  const toBrk = (arr: Record<string, unknown>[], keyField: string): BrkRow[] =>
    arr.map((row) => ({
      key: String(row[keyField]),
      horizon: Number(row.horizon),
      ic: row.ic == null ? null : Number(row.ic),
      n: Number(row.n),
    }));
  const indGroups = groupBrk(toBrk(
    marginalRows
      .filter((row) => row.version === curVer)
      .map((row) => ({ indicator: row.indicator, horizon: row.horizon, ic: row.univar_ic, n: row.n })),
    "indicator",
  ));

  const indByName = new Map(indGroups.map((group) => [group.name, group]));
  const indByFactor = FACTOR_GROUPS.map((factorGroup) => ({
    key: factorGroup.key,
    label: factorGroup.label,
    members: factorGroup.members.map((member) => indByName.get(member)).filter((group): group is BrkGroup => !!group),
  })).filter((factor) => factor.members.length);

  const industryByVersion = industryResults.map((result) => ({
    version: result.version,
    error: result.error,
    factors: FACTOR_ORDER.map((factor) => ({
      factor,
      groups: groupBrk(toBrk(
        (result.data as Record<string, unknown>[]).filter((row) => row.factor === factor),
        "industry",
      )),
    })).filter((item) => item.groups.length),
  }));
  if (!rows.length) {
    return (
      <>
        {showHeader ? <PageHeader title="Chất lượng nhân tố (IC)" desc="Forward rank-IC theo factor × horizon." /> : null}
        <EmptyState
          title="Chưa có dữ liệu IC"
          hint={emptyHint}
        />
      </>
    );
  }

  // Chỉ hiện version có IC official; version chỉ có marginal không tạo bảng rỗng.
  const verList = officialVersions;

  const updatedAtByVersion = new Map(verList.map((version) => {
    const latest = rows.filter((row) => row.config_version === version && row.computed_at).map((row) => row.computed_at as string).sort((a, b) => new Date(b).getTime() - new Date(a).getTime())[0];
    return [version, formatUpdatedAt(latest)] as const;
  }));

  const sampleByVersion = verList.map((version) => {
    const byHorizon = new Map<number, number>();
    for (const r of rows) if (r.config_version === version && r.n != null) byHorizon.set(r.horizon, Math.max(byHorizon.get(r.horizon) ?? 0, Number(r.n)));
    return { version, byHorizon };
  });


  return (
    <>
      {showHeader ? (
        <PageHeader
          title="Chất lượng nhân tố (IC)"
          desc="Forward rank-IC (Spearman theo ngày → trung bình). Tính bằng Python — nguồn chân lý. Xanh = dự báo thuận, đỏ = nghịch."
        />
      ) : null}
      {notice ? <p className="mb-3 rounded-md border border-dashed border-[var(--color-border)] px-3 py-2 text-xs text-[var(--color-muted)]">{notice}</p> : null}

      <details className="card group mb-4 overflow-hidden">
        <summary className="touch-target flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 [&::-webkit-details-marker]:hidden">
          <span aria-hidden="true" className="text-[10px] text-[var(--color-muted)] transition-transform group-open:rotate-90">▶</span>
          <span className="text-sm font-semibold">So sánh factor × scoring version</span>
          <span className="ml-auto hidden text-[10px] text-[var(--color-muted)] sm:inline">n≥30 · màu đậm hơn = |IC| lớn hơn</span>
        </summary>
        <div className="border-t border-[var(--color-border)] p-3">
          <FactorVerMatrix rows={factorVerRows} curVer={curVer} minN={30} formula={formula} />
        </div>
      </details>
      {coverageRows.length ? (
        <details className="card group mb-4 overflow-hidden">
          <summary className="touch-target flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 [&::-webkit-details-marker]:hidden">
            <span aria-hidden="true" className="text-[10px] text-[var(--color-muted)] transition-transform group-open:rotate-90">▶</span>
            <span className="text-xs font-semibold sm:text-sm">Phạm vi dữ liệu dùng khi đối chiếu version</span>
            <span className="ml-auto hidden text-[10px] text-[var(--color-muted)] md:inline">So sánh khoảng tín hiệu và outcome</span>
          </summary>
          <div className="overflow-x-auto border-t border-[var(--color-border)]">
            <p className="px-3 py-2 text-[10px] text-[var(--color-muted)]">Không đọc IC của hai version như tương đương nếu khoảng thời gian hoặc số outcome khác nhau.</p>
            <table className="w-full min-w-[680px] text-[11px]">
              <thead className="text-[var(--color-muted)]"><tr><th className="px-3 py-2 text-left">Version</th><th className="px-3 py-2 text-left">Khoảng tín hiệu</th><th className="px-3 py-2 text-right">Ngày</th><th className="px-3 py-2 text-right">Dòng tín hiệu</th><th className="px-3 py-2 text-left">Khoảng outcome</th><th className="px-3 py-2 text-right">Outcome</th></tr></thead>
              <tbody>{availableReviewVersions(coverageRows.map((row) => row.scoring_version)).map((version) => coverageRows.find((row) => row.scoring_version === version)).filter((row): row is NonNullable<typeof row> => !!row).map((row) => <tr key={row.scoring_version} className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-mono font-semibold">{row.scoring_version}</td><td className="px-3 py-2 tabular">{row.signal_date_min ?? "—"} → {row.signal_date_max ?? "—"}</td><td className="px-3 py-2 text-right tabular">{row.signal_days.toLocaleString("vi-VN")}</td><td className="px-3 py-2 text-right tabular">{Number(row.signal_rows).toLocaleString("vi-VN")}</td><td className="px-3 py-2 tabular">{row.outcome_date_min ?? "—"} → {row.outcome_date_max ?? "—"}</td><td className="px-3 py-2 text-right tabular">{Number(row.outcome_rows).toLocaleString("vi-VN")}</td></tr>)}</tbody>
            </table>
          </div>
        </details>
      ) : null}
      {curVer ? (
        <div className="card mb-4 flex flex-wrap items-center gap-x-2 gap-y-1 p-2.5 text-[13px]">
          <span className="rounded-md bg-[var(--color-accent)] px-2 py-0.5 text-[11px] font-semibold text-white">HIỆN TẠI</span>
          <span className="font-mono font-semibold">scoring {curVer}</span>
          {rows.some((row) => row.config_version === curVer && row.sample_kind === "retrospective_backfill") ? (
            <span className="text-[var(--color-muted)]">— IC hiện tại là <b className="text-[var(--color-ink)]">backfill lịch sử</b> từ outcome v4.18; chưa phải kết quả forward độc lập.</span>
          ) : curHasIC ? (
            <span className="text-[var(--color-muted)]">— IC bên dưới (đánh dấu &ldquo;hiện tại&rdquo;).</span>
          ) : (
            <span className="text-[var(--color-muted)]">
              — <b className="text-[var(--color-ink)]">chưa đủ dữ liệu forward để tính IC</b>. Mỗi lần đổi version là reset
              forward-validation → cần tích luỹ outcomes vài phiên rồi evaluator (Python) mới ghi IC. Bảng dưới là các
              version cũ đã đủ mẫu, dùng để tham chiếu.
            </span>
          )}
        </div>
      ) : null}
      {verList.map((version) => (
        <FactorICTable
          // Đổi bản đang xem thì bảng của bản đó mở, các bảng còn lại đóng.
          key={`${version}|${version === curVer}`}
          version={version}
          curVer={curVer}
          official={rows.filter((row) => row.config_version === version)}
          marginal={marginalRows.filter((row) => row.version === version)}
          updatedAt={updatedAtByVersion.get(version)}
          dataScope={rows.find((row) => row.config_version === version)?.sample_kind}
        />
      ))}
      <section className="card mb-6 p-3 sm:p-4">
        <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold">IC theo ngành và nhóm scoring</h2>
            <p className="mt-1 text-[12px] text-[var(--color-muted)]">
              Mỗi scoring version được tách theo điểm tổng và các category của bản đó. Mở version, sau đó mở category cần xem.
            </p>
          </div>
          <span className="rounded-md border border-[var(--color-border)] px-2 py-1 text-[11px] text-[var(--color-muted)]">
            IC Spearman · n = cỡ mẫu
          </span>
        </div>

        {officialVersions.length ? (
          <div className="space-y-2">
            {industryByVersion.map((versionData) => (
              <details
                key={versionData.version}
                className="rounded-lg border border-[var(--color-border)] bg-[var(--color-surface)] p-2.5"
                open={versionData.version === curVer}
              >
                <summary className="flex cursor-pointer select-none items-center justify-between gap-2 font-mono text-[13px] font-semibold">
                  <span>scoring {versionData.version}{versionData.version === curVer ? " (hiện tại)" : ""}</span>
                  <span className="font-sans text-[11px] font-normal text-[var(--color-muted)]">{versionData.factors.length} category</span>
                </summary>
                <div className="mt-2 space-y-2">
                  {versionData.error ? (
                    <div className="rounded-md border border-dashed border-[var(--color-border)] px-3 py-4 text-center text-xs text-[var(--color-muted)]">
                      Không tải được dữ liệu của scoring {versionData.version}. Vui lòng tải lại trang.
                    </div>
                  ) : versionData.factors.map((factorData) => {
                    const info = FACTOR_INFO[factorData.factor];
                    return (
                      <details
                        key={factorData.factor}
                        className="rounded-md border border-[var(--color-border)] bg-black/[0.015] p-2 dark:bg-white/[0.02]"
                        open={factorData.factor === "score_trade"}
                      >
                        <summary className="flex cursor-pointer select-none items-center justify-between gap-2 text-[12px] font-semibold">
                          <span>{info?.label ?? factorData.factor}</span>
                          <span className="font-normal text-[var(--color-muted)]">{factorData.groups.length} ngành</span>
                        </summary>
                        <div className="mt-2">
                          <BreakdownTable groups={factorData.groups} colLabel="Ngành" nameOf={(key) => key} minN={30} showSample />
                        </div>
                      </details>
                    );
                  })}
                  <p className="text-[11px] text-[var(--color-muted)]">
                    Đây là IC pooled để so tương đối giữa ngành/category. Thận trọng với ô có n &lt; 30; IC official theo ngày vẫn nằm ở bảng scoring phía trên.
                  </p>
                </div>
              </details>
            ))}
          </div>
        ) : (
          <div className="rounded-lg border border-dashed border-[var(--color-border)] px-3 py-6 text-center text-xs text-[var(--color-muted)]">
            Chưa có IC theo ngành cho các scoring version có IC official.
          </div>
        )}
      </section>
      <details className="card mb-4 p-3">
        <summary className="cursor-pointer select-none text-sm font-semibold">Cách đọc bảng IC</summary>
        <div className="mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]">
          <table className="w-full min-w-[640px] text-xs">
            <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]"><tr><th className="px-3 py-2 text-left">Khái niệm</th><th className="px-3 py-2 text-left">Cách hiểu</th></tr></thead>
            <tbody>
              <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">IC</td><td className="px-3 py-2 text-[var(--color-muted)]">Tương quan hạng Spearman giữa điểm nhân tố khi phát tín hiệu và lợi nhuận thực tế sau N phiên.</td></tr>
              <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Độ mạnh |IC|</td><td className="px-3 py-2 text-[var(--color-muted)]">Dưới 0,02: gần như không dự báo; 0,02–0,05: có tín hiệu; 0,05–0,10: tốt; trên 0,10: rất mạnh và cần kiểm tra cỡ mẫu.</td></tr>
              <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Dấu và màu</td><td className="px-3 py-2 text-[var(--color-muted)]"><span className="font-semibold text-[var(--color-buy)]">Dương, màu xanh</span>: dự báo thuận. <span className="font-semibold text-[var(--color-sell)]">Âm, màu đỏ</span>: dự báo nghịch. Màu đậm hơn nghĩa là |IC| lớn hơn.</td></tr>
              <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">3d / 5d / 10d</td><td className="px-3 py-2 text-[var(--color-muted)]">Lợi nhuận được đo sau 3, 5 hoặc 10 phiên để phân biệt khả năng dự báo ngắn và dài hạn. Khung 1 phiên không dùng trong phần so sánh chất lượng vì dễ nhiễu.</td></tr>
              <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Cỡ mẫu n</td><td className="px-3 py-2 text-[var(--color-muted)]">n nhỏ làm IC dễ nhiễu. Ưu tiên kết quả có n lớn và ổn định qua nhiều khung phiên.</td></tr>
              <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Scoring version</td><td className="px-3 py-2 text-[var(--color-muted)]">Mỗi version được forward-validation riêng. Khi đổi version, cần tích lũy outcomes mới trước khi kết luận.</td></tr>
              <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Nguồn số liệu</td><td className="px-3 py-2 text-[var(--color-muted)]">IC chính thức do evaluator Python tính trên dữ liệu tương lai thực, không phải backtest.</td></tr>
            </tbody>
          </table>
        </div>
      </details>

      <details className="card mb-4 p-3">
        <summary className="cursor-pointer select-none text-sm font-semibold">Ý nghĩa từng nhân tố</summary>
        <div className="mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]">
          <table className="w-full min-w-[760px] text-xs">
            <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]"><tr><th className="px-3 py-2 text-left">Mã nhân tố</th><th className="px-3 py-2 text-left">Tên</th><th className="px-3 py-2 text-left">Diễn giải</th><th className="px-3 py-2 text-left">Chỉ báo thành viên</th></tr></thead>
            <tbody>{["score_trade", ...groups.map((group) => group.key)].map((key) => { const info = FACTOR_INFO[key]; return (
              <tr key={key} className="border-t border-[var(--color-border)] align-top"><td className="px-3 py-2 font-mono font-semibold">{key}</td><td className="px-3 py-2 font-medium">{info.label}</td><td className="px-3 py-2 text-[var(--color-muted)]">{info.desc}</td><td className="px-3 py-2 text-[var(--color-muted)]">{info.members.length ? info.members.join(" · ") : "—"}</td></tr>
            ); })}</tbody>
          </table>
        </div>
      </details>

      <details className="card mb-4 p-3">
        <summary className="cursor-pointer select-none text-sm font-semibold">So sánh nhân tố qua tất cả version</summary>
        <div className="mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]"><table className="w-full min-w-[640px] text-xs"><thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]"><tr><th className="px-3 py-2 text-left">Nội dung</th><th className="px-3 py-2 text-left">Cách sử dụng</th></tr></thead><tbody>
          <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Mục đích</td><td className="px-3 py-2 text-[var(--color-muted)]">Tìm nhân tố dương ổn định qua nhiều version để cân nhắc tăng trọng số; nhân tố âm dai dẳng để cân nhắc giảm hoặc đảo trọng số.</td></tr>
          <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Phạm vi</td><td className="px-3 py-2 text-[var(--color-muted)]">Ước lượng pooled trên các version có đủ mẫu; dùng để tham chiếu. Số chính thức nằm ở bảng scoring phía trên.</td></tr>
        </tbody></table></div>
      </details>

      <details className="card mb-4 p-3">
        <summary className="cursor-pointer select-none text-sm font-semibold">IC theo chỉ số con</summary>
        <div className="mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]"><table className="w-full min-w-[640px] text-xs"><thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]"><tr><th className="px-3 py-2 text-left">Nội dung</th><th className="px-3 py-2 text-left">Cách đọc</th></tr></thead><tbody>
          <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Nhóm dữ liệu</td><td className="px-3 py-2 text-[var(--color-muted)]">Các chỉ báo thành viên được gom theo nhóm nhân tố như {groups.slice(0, 3).map((group) => group.key).join(", ")} và các nhóm còn lại.</td></tr>
          <tr className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-medium">Ý nghĩa</td><td className="px-3 py-2 text-[var(--color-muted)]">Xanh là chỉ báo dự báo thuận, đỏ là dự báo nghịch. Đây là ước lượng Spearman pooled toàn kỳ để tham chiếu; rê chuột lên ô để xem n.</td></tr>
        </tbody></table></div>
        <div className="mt-3 flex flex-col gap-3">{indByFactor.length ? null : <p className="text-xs text-[var(--color-muted)]">Chưa đủ dữ liệu.</p>}{indByFactor.map((factor) => (
          <div key={factor.key}><div className="mb-1 text-[13px] font-semibold">{factor.label} <span className="font-mono text-[11px] font-normal text-[var(--color-muted)]">{factor.key}</span></div><BreakdownTable groups={factor.members} colLabel="Chỉ báo" nameOf={(key) => signalName(key)} minN={100} /></div>
        ))}</div>
      </details>

      <details className="card mb-6 p-3">
        <summary className="cursor-pointer select-none text-sm font-semibold">Số lượng mẫu theo scoring version</summary>
        <div className="mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]"><table className="w-full text-xs"><thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]"><tr><th className="px-3 py-2 text-left">Version</th>{HORIZONS.map((h) => <th key={h} className="px-3 py-2 text-right">{h} phiên</th>)}</tr></thead><tbody>{sampleByVersion.map(({ version, byHorizon }) => <tr key={version} className="border-t border-[var(--color-border)]"><td className="px-3 py-2 font-mono">{version}{version === curVer ? " (hiện tại)" : ""}</td>{HORIZONS.map((h) => <td key={h} className="tabular px-3 py-2 text-right">{byHorizon.get(h)?.toLocaleString() ?? "—"}</td>)}</tr>)}</tbody></table></div>
      </details>
      <details className="card mb-6 p-3">
        <summary className="cursor-pointer select-none text-sm font-semibold">Thuật ngữ chuyên môn và cách đọc</summary>
        <div className="mt-3 overflow-x-auto rounded-lg border border-[var(--color-border)]">
          <table className="w-full min-w-[980px] text-xs">
            <thead className="bg-black/[0.03] text-[var(--color-muted)] dark:bg-white/[0.03]">
              <tr>
                <th className="px-3 py-2 text-left">Thuật ngữ</th>
                <th className="px-3 py-2 text-left">Định nghĩa dễ hiểu</th>
                <th className="px-3 py-2 text-left">Công thức cơ bản</th>
                <th className="px-3 py-2 text-left">Cách đọc / tốt / xấu</th>
              </tr>
            </thead>
            <tbody>
              {TECHNICAL_TERMS.filter((item) => !item.only || item.only === formula).map((item) => (
                <tr key={item.term} className="border-t border-[var(--color-border)] align-top">
                  <td className="px-3 py-2 font-semibold">{item.term}</td>
                  <td className="px-3 py-2 text-[var(--color-muted)]">{item.meaning}</td>
                  <td className="px-3 py-2 font-mono text-[11px]">{item.formula}</td>
                  <td className="px-3 py-2 text-[var(--color-muted)]">{item.reading}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
