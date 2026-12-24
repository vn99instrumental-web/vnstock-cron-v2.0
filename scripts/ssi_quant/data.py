"""SSI data for ``registry.compute``: one symbol from SSI's own raw releases (ADR-038).

    from scripts.ssi_quant import registry as q
    hpg = q.ssi_data("HPG")                      # newest published release
    hpg = q.ssi_data("HPG", release="20261223T113107Z-60358c94", as_of="2026-12-19")
    q.compute("ta.rsi", hpg)
    q.compute("fa.RT_PRT_ROE", hpg, frequency="year")

The loader reads the same SSI-owned files the golden capture read
(``scripts/capture_vnstock_quant_golden.py::load_inputs``), with the same
units: bar prices in thousand dong, traded value in dong
(``close × volume × 1000``, SSI daily bars carry no value column), statements
from the newest release that has them. Every result keeps ``release_id`` so it
can be reproduced. Accumulating bars verifies every release up to the one
asked for (about 40 seconds over 100 releases), once per process.

Standard library only; the raw-store modules are imported when first needed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from scripts.ssi_quant import fa, fhsc_fields, risk

PRICE_UNIT = 1000.0  # SSI daily bar prices are thousand dong
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SYMBOL = re.compile(r"^[A-Z0-9]{3,10}$")
STATEMENT_ENDPOINTS = (
    ("balance_sheet", "balance", False), ("income_statement", "income", False), ("cash_flow", "cash", False),
    ("income_statement_annual", "income", True), ("cash_flow_annual", "cash", True),
)


def _error(code: str, message: str, action: str = "") -> Exception:
    from scripts.ssi_quant.registry import QuantError  # noqa: PLC0415
    return QuantError(code, message, action)


@dataclass
class SSIData:
    """One symbol's inputs. ``bars`` = ``{time, open, high, low, close, volume, value}`` lists."""

    symbol: str
    release_id: str
    bars: dict[str, list[Any]]
    benchmark: list[float | None]
    as_of: str | None = None
    release_dir: Path | None = None
    template: str | None = None
    shares: float | None = None
    statement_releases: dict[str, str] = field(default_factory=dict)
    _book: fa.Book | None = field(default=None, repr=False)

    @property
    def last_date(self) -> str | None:
        return self.bars["time"][-1] if self.bars.get("time") else None

    def returns(self) -> list[float]:
        return risk.returns(self.bars["close"])

    def paired_returns(self) -> tuple[list[float], list[float]]:
        """Stock and VN-Index returns on the sessions both have (index gaps dropped)."""
        close, bench = self.bars["close"], self.benchmark
        r, m = [], []
        for i in range(1, len(close)):
            if bench[i] and bench[i - 1] and close[i - 1]:
                r.append(close[i] / close[i - 1] - 1)
                m.append(bench[i] / bench[i - 1] - 1)
        return r, m

    @property
    def book(self) -> fa.Book:
        if self._book is None:
            if self.release_dir is None:
                raise _error("SSI_QUANT_INPUT", f"{self.symbol}: không có báo cáo tài chính trong dữ liệu này")
            self._book = _book(self)
        return self._book

    def arguments(self, role: str | None, entry_id: str) -> tuple[Any, ...]:
        """The leading arguments an entry needs, by its ``data`` role."""
        if role == "bars":
            return (self.bars,)
        if role == "bars+benchmark":
            return (self.bars, self.benchmark)
        if role == "close":
            return (self.bars["close"],)
        if role == "returns":
            return (self.returns(),)
        if role == "returns+benchmark":
            return self.paired_returns()
        if role == "returns+value":
            return (self.returns(), self.bars["value"][1:])
        if role == "book":
            return (self.book,)
        raise _error("SSI_QUANT_INPUT", f"{entry_id} cần đầu vào riêng (danh mục, băng lệnh, dòng tiền…), "
                     "không lấy từ ssi_data được", f"Gọi trực tiếp với đầu vào: python -m scripts.ssi_quant describe {entry_id}")


@lru_cache(maxsize=4)
def _history(release_dir: str) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    from scripts.ssi_raw_features import load_ssi_market_history_through  # noqa: PLC0415
    return load_ssi_market_history_through(Path(release_dir))


def _release(release: str | None, raw_root: Path | None) -> tuple[Path, dict[str, Any]]:
    from scripts.ssi_raw_store import RAW_ROOT, RELEASE_RE, load_current_manifest, verify_release  # noqa: PLC0415
    root = Path(raw_root) if raw_root is not None else RAW_ROOT
    if release is None:
        try:
            return load_current_manifest(root)
        except FileNotFoundError as exc:
            raise _error("SSI_QUANT_INPUT", f"không tìm thấy kho raw SSI ở {root}", "Chạy trong repo có output/ssi/raw") from exc
    if not RELEASE_RE.fullmatch(release):
        raise _error("SSI_QUANT_PARAM", f"release {release!r} không đúng dạng YYYYMMDDTHHMMSSZ-xxxxxxxx")
    release_dir = root / "releases" / release
    if not (release_dir / "manifest.json").exists():
        raise _error("SSI_QUANT_INPUT", f"không có release {release} trong {root / 'releases'}")
    return release_dir, verify_release(release_dir)


def load(symbol: str, *, release: str | None = None, as_of: str | None = None, raw_root: Path | None = None) -> SSIData:
    """Bars, aligned VN-Index closes and (lazily) statements of one symbol."""
    from scripts.ssi_raw_features import industry_map_from_reference, listed_shares_from_reference  # noqa: PLC0415
    from scripts.ssi_raw_store import ENDPOINTS, read_dataset  # noqa: PLC0415
    code = str(symbol or "").strip().upper()
    if not _SYMBOL.fullmatch(code):
        raise _error("SSI_QUANT_PARAM", f"mã {symbol!r} không hợp lệ")
    if as_of is not None and not _DATE.fullmatch(str(as_of)):
        raise _error("SSI_QUANT_PARAM", f"as_of {as_of!r} phải là YYYY-MM-DD")
    release_dir, manifest = _release(release, raw_root)
    equity, index = _history(str(release_dir))
    rows = [row for row in equity.get(code, []) if as_of is None or row["date"] <= as_of]
    if not rows:
        raise _error("SSI_QUANT_INPUT", f"{code}: không có nến ngày trong release {manifest['release_id']}"
                     + (f" tới {as_of}" if as_of else ""))
    index_close = {row["date"]: row["close"] for row in index}
    bars: dict[str, list[Any]] = {"time": [row["date"] for row in rows]}
    for column in ("open", "high", "low", "close", "volume"):
        bars[column] = [float(row[column]) for row in rows]
    bars["value"] = [close * volume * PRICE_UNIT for close, volume in zip(bars["close"], bars["volume"])]
    reference = [item for envelope in read_dataset(release_dir, ENDPOINTS["reference"][1]) for item in (envelope.get("rows") or [])]
    template = fhsc_fields.com_type_for_industry(industry_map_from_reference(reference).get(code))
    return SSIData(
        symbol=code, release_id=str(manifest["release_id"]), bars=bars,
        benchmark=[index_close.get(day) for day in bars["time"]], as_of=as_of, release_dir=release_dir,
        template=template, shares=listed_shares_from_reference(reference).get(code),
    )


def _book(data: SSIData) -> fa.Book:
    from scripts.ssi_raw_store import ENDPOINTS, read_dataset  # noqa: PLC0415
    assert data.release_dir is not None
    releases = sorted((path.parent for path in data.release_dir.parent.glob("*/manifest.json")
                       if path.parent.name <= data.release_dir.name), reverse=True)
    kinds: dict[str, list[dict[str, Any]]] = {}
    found_template, seen = None, False
    for endpoint, statement, annual in STATEMENT_ENDPOINTS:
        # Intraday releases carry no statements: read the newest release that has them.
        source = next((candidate for candidate in releases if (candidate / ENDPOINTS[endpoint][1]).exists()), None)
        if source is None:
            continue
        data.statement_releases[endpoint] = source.name
        for envelope in read_dataset(source, ENDPOINTS[endpoint][1]):
            if str(envelope.get("symbol") or "").upper() != data.symbol:
                continue
            if not annual and statement in ("balance", "income"):
                # Same rule as the golden capture: a non-"dn" template seen in the
                # statements wins, else the first one seen, else the industry's.
                found = fhsc_fields.com_type_from_rows(envelope.get("rows") or [])
                if found and found != "dn" or not seen:
                    found_template, seen = found or found_template, True
            key = f"{statement}_annual" if annual else statement
            kinds.setdefault(key, []).extend(fhsc_fields.expand(envelope.get("rows") or [], statement, annual=annual))
    if "balance" in kinds:
        kinds["balance_annual"] = fhsc_fields.year_end_balances(kinds["balance"])
    if data.as_of:
        # Keep periods that ended by as_of. Publication lag is not modelled.
        kinds = {key: [row for row in rows if _period_end(str(row["period"])) <= data.as_of] for key, rows in kinds.items()}
    data.template = found_template or data.template or "dn"
    statements = ("balance", "income", "cash")
    return fa.Book.from_rows(
        data.template,
        quarterly=[row for kind in statements for row in kinds.get(kind, [])],
        annual=[row for kind in statements for row in kinds.get(f"{kind}_annual", [])],
        closes=list(zip(data.bars["time"], data.bars["close"])), price_unit=PRICE_UNIT, shares=data.shares,
    )


def book_from_statements(
    balance: list[dict[str, Any]], income: list[dict[str, Any]], cash: list[dict[str, Any]],
    *, industry: str | None = None, through_quarter: tuple[int, int] | None = None,
) -> fa.Book:
    """A quarterly ``fa.Book`` from one symbol's wide FHSC statement records
    (the rows SSI production reads, ADR-040). ``through_quarter`` drops later
    report periods, the same point-in-time rule as production
    (``ssi_normalization._statement_rows``: report period not after the signal
    quarter). The template follows ``_book``: a non-"dn" marker in the balance
    sheet or income statement wins, else the first one found, else the
    industry's, else "dn"."""
    found: str | None = None
    for rows in (balance, income):
        # One-item bootstrap records carry no provider template marker.
        marker = fhsc_fields.com_type_from_rows([row for row in rows if not fhsc_fields.is_item_row(row)])
        if marker and marker != "dn":
            found = marker
            break
        found = found or marker
    template = found or fhsc_fields.com_type_for_industry(industry) or "dn"
    quarterly = [
        row
        for rows, statement in ((balance, "balance"), (income, "income"), (cash, "cash"))
        for row in fhsc_fields.expand(rows, statement)
    ]
    if through_quarter is not None:
        quarterly = [row for row in quarterly if fa._quarter_key(str(row["period"])) <= through_quarter]
    return fa.Book.from_rows(template, quarterly=quarterly)


def latest_ratio(book: fa.Book, ratio_id: str) -> tuple[float | None, str | None, str | None]:
    """``(value, period, reason)`` of one ratio at the book's newest quarter."""
    quarters = fa.periods(book, "quarter")
    if not quarters:
        return None, None, "no_quarterly_statements"
    value, reason = fa.evaluate(book, ratio_id, quarters[-1])
    return value, quarters[-1], reason


def _period_end(period: str) -> str:
    """``YYYY-Qn`` → last day of the quarter, ``YYYY`` → 31 December (ISO text)."""
    match = re.fullmatch(r"(\d{4})-Q([1-4])", period)
    if match:
        year, quarter = match.group(1), int(match.group(2))
        return f"{year}-{quarter * 3:02d}-{31 if quarter in (1, 4) else 30}"
    return f"{period[:4]}-12-31"
