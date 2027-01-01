"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { BuySignal, RobustnessRow } from "@/components/buy-board";
import { computeSupertrend, type Levels } from "@/lib/chart";
import { loadChart, type ChartData } from "@/lib/chart-payload";
import { adxSeries, choppinessSeries, fitLine, squeezeSessions } from "@/lib/chart-shapes";
import type { BuyBreakdown } from "@/lib/display-fields";
import { factorGroupViews } from "@/lib/interpret";
import type { ChartScene } from "./chart-plot";
import { ChartViewScope } from "./chart-view";
import { FactorWhy, GroupDetail, whyGroups } from "./factor-why";
import { GroupChart } from "./group-chart";
import { lensOf, type Lens, type LensInput } from "./group-lens";
import { Icon } from "./icons";
import { heldOf, industryOf, PickList, thinText, tradedOf, type IndustryIC, type Pick as SymbolPick } from "./pick-list";
import { PlanCard } from "./plan-card";
import { PricePanel } from "./price-panel";
import { QuoteHead, type Fact } from "./quote-head";
import type { ScoreMark } from "./scales";
import { qualityText } from "./signal-cells";
import { decimal, toNumber } from "./text";

const PHONE = "(max-width: 820px)";

/** Lần tải chart đã xong gần nhất: chart của mã cũ giữ nguyên cùng các mức giá của nó tới khi mã mới tải xong. */
interface Loaded { request: { pick: SymbolPick; version: string }; data: ChartData | null }

/** Chart của mã vừa tải xong, và hình của từng nhóm điểm trên chart đó. */
function picturesOf({ request: { pick }, data }: Loaded, shared: Pick<LensInput, "definitions" | "peers">): { scene: ChartScene; lenses: Map<string, Lens> } {
  const { signal: { symbol, signal_date: date }, row } = pick, bars = data?.candles ?? [];
  const series = { adx: adxSeries(bars), choppiness: choppinessSeries(bars) }, record = data?.record ?? null;
  return {
    scene: {
      symbol, candles: bars, levels: levelsOf(pick), markers: data?.markers ?? [], since: data?.since ?? null,
      shapes: { supertrend: computeSupertrend(bars, 10, 3), squeeze: squeezeSessions(bars), fit: fitLine(bars) },
    },
    lenses: new Map(factorGroupViews(row).map((view) => [view.key, lensOf({ ...shared, view, row, symbol, bars, date, series, record })])),
  };
}

/** Tab Mua của công thức v5: danh sách mã, chart giá với điểm mua, kế hoạch mua và phần góp điểm của từng nhóm. */
export function BuyDesk({ signals, robustness, industryIC, version, marks, definitions, peers }: {
  signals: BuySignal[];
  robustness: RobustnessRow[];
  industryIC: IndustryIC;
  version: string;
  /** Điểm của mọi mã ở lượt này, để vẽ thước điểm. */
  marks: ScoreMark[];
  /** Định nghĩa từng chỉ báo và thứ hạng cùng ngành của mọi mã, để vẽ chart theo nhóm điểm. */
  definitions: LensInput["definitions"];
  peers: LensInput["peers"];
}) {
  const picks = useMemo<SymbolPick[]>(() => {
    const held = new Map(robustness.map((row) => [row.symbol, row]));
    return [...signals].sort((a, b) => (b.score_trade ?? -Infinity) - (a.score_trade ?? -Infinity))
      .map((signal) => ({ signal, row: signal.breakdown ?? {}, robustness: held.get(signal.symbol) }));
  }, [signals, robustness]);
  const [symbol, setSymbol] = useState(picks[0].signal.symbol);
  const pick = picks.find(({ signal }) => signal.symbol === symbol) ?? picks[0];

  const [loaded, setLoaded] = useState<Loaded | null>(null);
  useEffect(() => {
    let alive = true;
    const done = (data: ChartData | null) => { if (alive) setLoaded({ request: { pick, version }, data }); };
    loadChart(pick.signal.symbol, version, "ssi").then(done, () => done(null));
    return () => { alive = false; };
  }, [pick, version]);
  const loading = loaded?.request.pick !== pick || loaded.request.version !== version;
  const pictures = useMemo(() => loaded && picturesOf(loaded, { definitions, peers }), [loaded, definitions, peers]);

  const [showList, setShowList] = useState(true);
  const { zero, groups } = useMemo(() => whyGroups(pick.row), [pick]);
  const [groupKey, setGroupKey] = useState<string>();
  const group = groups.find(({ view }) => view.key === groupKey) ?? groups[0], lens = pictures?.lenses.get(group?.view.key);
  // Nhóm đang vẽ trên chart lớn; bỏ trống là chart của kế hoạch mua.
  const [focus, setFocus] = useState<string>();
  const focusOn = (key?: string) => {
    setFocus(key);
    if (key) setGroupKey(key);
  };
  // Màn hình rộng: bấm một nhóm thì chart lớn vẽ nhóm đó, bấm lại lần nữa thì về kế hoạch mua. Màn hình hẹp đã có chart nhỏ
  // ngay dưới nhóm, nên chart lớn chỉ đổi theo khi nó đang vẽ một nhóm.
  const pickGroup = (key: string) => {
    const wide = document.getElementById(`group-${group?.view.key}`)?.offsetParent != null;
    focusOn(wide ? (focus === key ? undefined : key) : focus && key);
    setGroupKey(key);
    return wide ? "price-chart" : undefined;
  };

  const strip = useRef<HTMLDivElement>(null);
  const choose = (next: string) => {
    setSymbol(next);
    if (!window.matchMedia(PHONE).matches) return;
    // Trên điện thoại danh sách nằm cuối trang: chọn xong thì về đầu trang và cho thấy mã đó ở dãy trên cùng.
    window.scrollTo({ top: 0, behavior: "smooth" });
    const button = strip.current?.children[picks.findIndex(({ signal }) => signal.symbol === next)] as HTMLElement | undefined;
    if (button) strip.current?.scrollTo({ left: button.offsetLeft - (strip.current.clientWidth - button.offsetWidth) / 2, behavior: "smooth" });
  };

  return (
    <ChartViewScope symbol={pictures?.scene.symbol}>
      <div ref={strip} className="symbols phone" role="group" aria-label="Chọn mã">
        {picks.map(({ signal }) => (
          <button key={signal.symbol} type="button" aria-pressed={signal.symbol === pick.signal.symbol} onClick={() => choose(signal.symbol)}>
            <b>{signal.symbol}</b> <span>{decimal(signal.score_trade, 1)}</span>
          </button>
        ))}
      </div>
      <div className={`board${showList ? "" : " wide"}`}>
        <PickList picks={picks} industryIC={industryIC} selected={pick.signal.symbol} onSelect={choose} onHide={() => setShowList(false)} />
        <section className="mid" aria-label="Chart giá và điểm mua">
          <QuoteHead symbol={pick.signal.symbol} company={pick.signal.companyName} decision={pick.signal.decision} row={pick.row}
            price={toNumber(pick.row.price)} changePct={pick.signal.changePct} facts={factsOf(pick)}>
            {showList ? null : <button type="button" className="iconbtn wide-only" aria-label="Hiện danh sách mã" title="Hiện danh sách" onClick={() => setShowList(true)}><Icon name="show" /></button>}
          </QuoteHead>
          {pictures ? (
            <PricePanel scene={pictures.scene} lens={focus ? pictures.lenses.get(focus) : undefined} loading={loading}
              groups={groups.map(({ view, name }) => ({ key: view.key, name }))} onGroup={focusOn} />
          ) : <p className="chart chart-wait">Đang tải giá…</p>}
          {group ? <GroupDetail id={`group-${group.view.key}`} group={group} /> : null}
        </section>
        <div className="side">
          <PlanCard row={pick.row} />
          <FactorWhy symbol={pick.signal.symbol} score={pick.signal.score_trade} marks={marks} zero={zero} groups={groups}
            selected={group?.view.key} onSelect={pickGroup} note="Bấm vào một nhóm để xem nhóm đó trên chart."
            chart={pictures?.scene.candles.length && lens ? <GroupChart scene={pictures.scene} lens={lens} name={group.name} loading={loading} /> : null} />
        </div>
      </div>
    </ChartViewScope>
  );
}

function levelsOf({ signal, row }: SymbolPick): Levels {
  const price = (key: keyof BuyBreakdown) => toNumber(row[key]);
  return {
    entry: price("entry"), stop: price("stop"), tp1: price("tp1"), tp2: price("tp2"), signalDate: signal.signal_date,
    high52w: price("high_52w"), low52w: price("low_52w"),
  };
}

/** Dòng số dưới tên mã: ngành, định giá, thanh khoản, chất lượng và độ bền của tín hiệu. */
function factsOf(pick: SymbolPick): Fact[] {
  const { row } = pick, traded = tradedOf(pick), thin = thinText(traded), held = heldOf(pick);
  const quality = qualityText(row.confidence);
  return [
    { text: industryOf(pick) },
    { text: `P/E ${decimal(toNumber(row.pe_ttm))}` },
    { text: `P/B ${decimal(toNumber(row.pb))}` },
    {
      text: `Thanh khoản ${decimal(traded, 1)} tỷ/phiên${thin ? `, ${thin}` : ""}`,
      hint: `Giá trị giao dịch phiên gần nhất. Trung bình 20 phiên: ${decimal(toNumber(row.adtv_20d_bil))} tỷ`,
    },
    ...(quality ? [{ text: `Chất lượng ${quality}`, hint: "Mức tin cậy của tín hiệu, do pipeline chấm" }] : []),
    ...(held ? [{
      text: `Bền ${held.days}/${held.of}${held.of < 5 ? ", mẫu ngắn" : held.of >= 10 ? ", đủ mẫu" : ""}`,
      hint: "Số phiên giữ BUY trên số phiên có tín hiệu gần đây",
    }] : []),
  ];
}
