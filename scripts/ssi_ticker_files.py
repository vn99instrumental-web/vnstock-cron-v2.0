"""One small file per symbol, for whoever asks about one stock: mostly an AI assistant (ADR-082).

``today/`` is cut by profile: 100 symbols, 1.6 MB a file. The reading tool of an assistant returns about
40,000 characters at a time, and the GitHub contents API nothing at all above 1 MB. Here the same rows are
cut by symbol, so one read answers one question. ``index.json`` ranks the symbols and links to their files.

Three rules keep these files from needing care:

* The text the owner gives to an assistant (``docs/STOCK_ANALYSIS_SOURCE.md``) holds one address and the
  names of a few entries. How to read the numbers travels inside the files, under ``notes``, so a change of
  the numbers never asks the owner to paste a new text. The entries that text names must keep their names;
  a test compares the two.
* The one address is the index. An assistant may be barred from opening a link it put together by itself
  (Claude opens only links it was given or has read), so every other address is written out in a file.
* Profiles, their roles and the measured numbers come from the rows and the config. Another main profile, a
  new profile or a new indicator appears here without a change.

The files are copies for reading: nothing in this repository reads them back, and every run rebuilds them.
"""
from __future__ import annotations

import json
import shutil
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Iterable

# Where the production run publishes the folder (``serving_branch``).
ADDRESS = ("https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0"
           "/serving-ssi/output/serving/ssi/current/tickers")
INDEX = "index.json"
BUY_DECISIONS = frozenset({"BUY", "STRONG BUY"})
LEVELS = ("entry", "stop", "tp1", "tp2")
RECENT_SESSIONS = 10
LINE = 400  # characters; some reading tools cut lines at 2,000

FRESHNESS = (
    "status_text cho biết số của phiên nào, đã chốt hay còn tạm tính: luôn nêu câu này khi trích số. File được ghi lại "
    "nhiều lần mỗi ngày giao dịch, nên nếu signal_date cũ hơn phiên gần nhất thì công cụ có thể đang trả bản lưu cũ; "
    "khi đó nói rõ ngày của số."
)
PRICE_UNIT = "nghìn đồng một cổ phiếu: 45.25 là 45.250 đồng"
RELIABILITY = (
    "reliability đo bản chấm chính trên cả danh sách mã, ở các phiên đã qua. ic là mức khớp giữa thứ hạng điểm và thứ "
    "hạng lời sau horizon phiên, dưới 0.02 là gần như không dự báo được. buy_basket là rổ các mã BUY lời hơn hay kém "
    "trung bình cả danh sách sau phí, đo trên days phiên; status insufficient là ngần ấy phiên chưa đủ để kết luận. Gặp một "
    "trong hai trường hợp đó thì nói rõ: điểm đang mô tả trạng thái kỹ thuật, chưa chứng minh được là dự báo được giá."
)
NOTES = (
    FRESHNESS,
    "primary là bản chấm chính, cũng là bản dashboard mở đầu tiên. others là các bản tham khảo (reference) và bản "
    "đang chạy thử (trial), chấm cùng lúc trên cùng số liệu. Chữ shadow trong tên bản là tên cũ, không có nghĩa là bản "
    "thử. Điểm của hai bản không trừ cho nhau được.",
    "decision là khuyến nghị của bản chấm; lấy nguyên, không tự suy từ điểm. score_trade từ -100 tới 100, càng cao càng "
    "tốt. factor_contributions là số điểm mỗi nhóm cộng vào hoặc trừ đi; signals là điểm của từng chỉ báo.",
    "levels chỉ có khi decision là BUY hoặc STRONG BUY: entry là giá mua, stop là giá cắt lỗ, tp1 và tp2 là hai mức "
    "chốt lời. Nêu levels của primary; levels trong others là của riêng bản đó, chỉ nêu khi được hỏi đúng bản đó. Nếu có "
    "trade_plan: action now là mua ngay, wait là đặt lệnh chờ ở giá entry; giữ nhiều nhất max_sessions phiên.",
    "confidence cho biết điểm có đủ số liệu và các nhóm có cùng chiều không. Đây không phải xác suất giá tăng.",
    RELIABILITY + " same_decision_rate là tỷ lệ khuyến nghị ở giờ này còn giữ nguyên tới lúc chốt phiên: 0.82 là 82%.",
    f"Giá và các chỉ báo theo giá tính bằng {PRICE_UNIT}. Riêng eps_ttm và book_value_per_share tính bằng đồng.",
    "Tên có _pct, return_20d, return_60d hoặc drawdown, và idio_vol_60, là phần trăm. Tên có ratio, share, margin hoặc "
    "_yoy là số thập phân: 0.17 là 17%. Riêng ratio_debt_equity, ratio_current, vol_ma_ratio, "
    "cash_flow_quality, pe_ttm và pb là số lần. Tên có shares hoặc volume là số cổ phiếu.",
    "Mức tăng thật nằm ở growth_revenue_yoy và growth_profit_yoy. growth_effective_yoy đã chặn trong khoảng cộng trừ 25% "
    "để chấm điểm, không trích như mức tăng của doanh nghiệp. Mức tăng hàng nghìn phần trăm nghĩa là quý cùng kỳ năm trước "
    "rất nhỏ so với quý này: nêu như vậy, đừng chỉ nêu con số.",
    "Tên có _bil, foreign_trend_20d và foreign_accel_5v20 là tỷ đồng. Các số tiền khác, như foreign_net_5d, "
    "proprietary_net_5d và revenue_ttm, là đồng.",
    "position_52w: 0 là đáy, 1 là đỉnh 52 tuần. bb_position: 0 là dải dưới, 1 là dải trên của Bollinger.",
    "market_regime và các số vnindex là của cả thị trường, mã nào cũng giống nhau. Trong phiên, vol_ma_ratio và "
    "adtv_bil mới tính phần đã khớp.",
    "null là thiếu số, không phải 0. Tên có đuôi _as_of và fundamental_period cho biết số đó của ngày nào, quý nào.",
    "evidence là số đo chung cho mọi bản; từng bản trong others chỉ ghi số đo riêng của nó.",
    "recent là các phiên gần nhất theo bản chính, mới nhất đứng đầu. ret_5d là phần trăm lời sau 5 phiên, null khi "
    "chưa đủ 5 phiên. Mọi mã khác nằm ở index_url.",
)
INDEX_NOTES = (
    FRESHNESS,
    "stocks xếp theo score_trade của bản chấm chính, cao nhất đứng đầu. Số chi tiết của một mã, kèm giá mua và cắt lỗ "
    "nếu có, nằm ở file tại url của mã đó. Mã không có trong stocks là mã không được theo dõi: trả lời đúng như vậy, "
    "không còn file nào khác để mở. Đếm thấy ít hơn stock_count là mới đọc được một phần file.",
    "Mã có thêm status no_trade là mã chưa có số ở phiên này, thường là vì chưa khớp lệnh nào. Điểm, khuyến nghị và giá "
    "ghi cho mã đó là của phiên signal_date, không phải của phiên này, nên mã đó xếp cuối dù điểm cao và không được đếm "
    "trong decisions.",
    "decision là khuyến nghị của bản chấm. score_trade từ -100 tới 100, càng cao càng tốt. confidence cho biết điểm có "
    f"đủ số liệu không, không phải xác suất giá tăng. price và previous_close tính bằng {PRICE_UNIT}.",
    RELIABILITY,
)


def _status(signal_date: str, run: dict[str, Any]) -> tuple[str, str]:
    """Whose session the numbers are and whether they can still change, in a sentence ready to quote."""
    day = f"{date.fromisoformat(signal_date):%d/%m/%Y}"
    if signal_date != run["signal_date"]:
        return "no_trade", (f"Phiên {date.fromisoformat(run['signal_date']):%d/%m/%Y} chưa có số của mã này, thường là vì "
                            f"chưa khớp lệnh nào. Mọi số trong file là của phiên {day}.")
    if run["provisional"]:
        return "intraday", f"Số tạm tính lúc {run['snap_time'][:5]} ngày {day}, còn có thể đổi tới khi chốt phiên."
    return "final", f"Số đã chốt của phiên {day}."


def _view(row: dict[str, Any], role: str) -> dict[str, Any]:
    """What one profile says. The ledger has the levels on every row, a SELL too; here only where there is a BUY."""
    view = {"version": row["scoring_version"], "role": role, **{key: row.get(key) for key in (
        "decision", "score_trade", "score_hold", "confidence", "signal_coverage", "signal_count", "missing_signals",
        "factor_contributions", "signals",
    )}}
    if row.get("decision") in BUY_DECISIONS:
        view["levels"] = {name: (row.get("indicator_evidence") or {}).get(name) for name in LEVELS}
        if row.get("trade_plan"):
            view["trade_plan"] = row["trade_plan"]
    return view


def _evidence(row: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in (row.get("indicator_evidence") or {}).items() if name not in LEVELS}


def build_files(
    rows: Iterable[dict[str, Any]], *, symbols: Iterable[str], versions: Iterable[str], primary_version: str,
    trials: Iterable[str], review: dict[str, Any], stability: dict[str, Any], generated_at: str,
) -> dict[str, dict[str, Any]]:
    """File name -> content, for every symbol in ``symbols`` the main profile has ever scored, and the index.

    ``rows`` are the ledger rows with their later returns, ``review`` and ``stability`` the blocks the
    dashboard shows (ADR-045, ADR-044). Nothing is calculated here."""
    run, others, trials = stability["current"], [name for name in versions if name != primary_version], set(trials)
    rows_of: dict[str, dict[str, dict[str, dict[str, Any]]]] = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        rows_of[row["symbol"]][row["signal_date"]][row["scoring_version"]] = row
    measured = next(entry for entry in review["versions"] if entry["version"] == primary_version)
    reliability = {
        "horizon": review["horizon"], "ic": measured["ic"], "ic_days": measured["ic_days"],
        "buy_basket": {key: measured["baskets"]["buy"][key] for key in ("net_excess_pct", "days", "status")},
    }
    kept = stability["versions"][primary_version]["slots"].get(run["slot"]) or {"days": 0}
    kept = {"same_decision_rate": kept["same_decision_rate"]} if kept["days"] >= stability["min_days_to_show"] else {}
    made = {"generated_at": generated_at, "schema_version": 1}

    files: dict[str, dict[str, Any]] = {}
    stocks = []
    for symbol in sorted(set(symbols)):
        sessions = [of_day for _, of_day in sorted(rows_of[symbol].items(), reverse=True) if primary_version in of_day]
        if not sessions:
            continue  # never scored: there is no number to show
        newest = sessions[0]
        row, evidence = newest[primary_version], _evidence(newest[primary_version])
        status, text = _status(row["signal_date"], run)
        about = {"symbol": symbol, "industry": evidence.get("industry")}
        price = {"price": row.get("price"), "previous_close": row.get("previous_close")}
        files[f"{symbol}.json"] = {
            **about, "status": status, "status_text": text, "signal_date": row["signal_date"], "snap_time": row.get("snap_time"),
            **price, "market_regime": row.get("market_regime"),
            "primary": _view(row, "primary"),
            "reliability": {**reliability, **(kept if status == "intraday" else {})},
            "notes": NOTES,
            "evidence": evidence,
            "others": [
                {**_view(newest[name], "trial" if name in trials else "reference"), "evidence": {
                    key: value for key, value in _evidence(newest[name]).items()
                    if key not in evidence or evidence[key] != value}}
                for name in others if name in newest
            ],
            "recent": [
                {key: of_day[primary_version].get(key) for key in ("signal_date", "price", "score_trade", "decision", "ret_5d")}
                for of_day in sessions[:RECENT_SESSIONS]
            ],
            "index_url": f"{ADDRESS}/{INDEX}", "raw_release_id": row.get("raw_release_id"), **made,
        }
        late = {"status": status, "signal_date": row["signal_date"]} if status == "no_trade" else {}
        stocks.append({**about, **{key: row.get(key) for key in ("decision", "score_trade", "confidence")}, **price, **late,
                       "url": f"{ADDRESS}/{symbol}.json"})
    stocks.sort(key=lambda stock: ("status" in stock, -(stock["score_trade"] or 0), stock["symbol"]))
    status, text = _status(run["signal_date"], run)
    files[INDEX] = {
        "status": status, "status_text": text, "signal_date": run["signal_date"], "snap_time": run["snap_time"],
        "primary_version": primary_version, "reliability": reliability, "notes": INDEX_NOTES,
        "stock_count": len(stocks), "decisions": Counter(stock["decision"] for stock in stocks if "status" not in stock),
        "stocks": stocks, "raw_release_id": run["raw_release_id"], **made,
    }
    return files


def _layout(value: Any, line: str = "\n") -> str:
    """JSON for reading: a block stays on one line while it fits, and gets a line per item when it does not."""
    flat = json.dumps(value, ensure_ascii=False)
    if len(flat) <= LINE or not isinstance(value, (dict, list, tuple)):
        return flat
    inner = line + " "
    if isinstance(value, dict):
        items = [f"{json.dumps(key, ensure_ascii=False)}: {_layout(item, inner)}" for key, item in value.items()]
        return "{" + inner + f",{inner}".join(items) + line + "}"
    return "[" + inner + f",{inner}".join(_layout(item, inner) for item in value) + line + "]"


def safe_write(folder: Path, *args: Any, **kwargs: Any) -> int:
    """Replace ``folder`` with the files of this run and return how many symbols they cover.

    All or none: a file that is there belongs to the newest run. A failure leaves no file, one warning in the
    log and a 0, which the run puts in ``metadata.json`` for the data check (ADR-068) to report. It never stops
    the run: scores, labels, prices and the dashboard do not depend on these files."""
    try:
        texts = {name: _layout(content) + "\n" for name, content in build_files(*args, **kwargs).items()}
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        for name, text in texts.items():
            (folder / name).write_text(text, encoding="utf-8")
        return len(texts) - 1
    except Exception as error:  # noqa: BLE001 - whatever breaks here, the scores must still be published
        shutil.rmtree(folder, ignore_errors=True)
        detail = " ".join(f"{type(error).__name__}: {error}".split())[:300]
        print(f"::warning title=Chưa ghi được file từng mã ở lượt này::{detail}. Điểm, sổ và dashboard không bị ảnh hưởng.")
        return 0
