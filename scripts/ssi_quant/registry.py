"""One catalogue and one call shape for every ssi_quant function (ADR-038).

    from scripts.ssi_quant import registry as q

    q.catalog(group="ta")                     # entries as plain dicts
    q.describe("ta.rsi")                      # one entry: formula, params, parity, usage
    q.compute("ta.rsi", bars, length=21)      # same call shape for every group
    q.compute("ta.rsi", q.ssi_data("HPG"))    # SSI raw data, newest release
    q.compute_many(bars, ["ta.rsi", ("ta.macd", {"fast": 8})])

Every entry is built from four sources that already exist and are checked:

* the code (``scripts/ssi_quant/*.py``): the callable, its parameters and
  defaults (``inspect.signature``), its output columns and first defined bar
  on a fixed sample series;
* the spec (``foundation/quant/spec/*.md``): the formula or definition in the
  project's own words, its section, unit, public standard;
* the golden answers (``foundation/quant/golden``): whether the function has
  a frozen reference answer and whether SSI matches it;
* the glossary (``foundation/quant/spec/glossary.md``, ADR-057): the common
  name, a plain-language definition and the meaning of parameters, columns and
  symbols. Only ``describe`` reads it, never ``compute``.

``foundation/quant/catalog.json`` is generated from this module
(``python -m scripts.ssi_quant catalog --write``) and never edited by hand;
``tests/test_ssi_quant_catalog.py`` fails when it drifts from the code, the
spec or the golden files.

Using a result in a production score still needs IC, a shadow of at least
30 sessions and the owner's approval (ADR-035): ``compute`` is for research.
"""
from __future__ import annotations

import difflib
import gzip
import inspect
import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from scripts.ssi_quant import (
    FRAMEWORK_VERSION, REFERENCE_PACKAGE, REFERENCE_VERSION,
    backtest, candles, cdl, fa, features, glossary, micro, portfolio, prices, risk, ta,
)

ROOT = Path(__file__).resolve().parents[2]
SPEC_DIR = ROOT / "foundation" / "quant" / "spec"
GOLDEN_DIR = ROOT / "foundation" / "quant" / "golden" / f"{REFERENCE_PACKAGE}-{REFERENCE_VERSION}"
CATALOG_PATH = ROOT / "foundation" / "quant" / "catalog.json"
GEN6_SOURCE = ROOT / "scripts" / "vnstock6_quant.py"
PRODUCTION_FEATURES = ROOT / "scripts" / "ssi_raw_features.py"
# ADR-040 (E12): the production fields SSI computes with this library.
FEATURE_SPEC = ROOT / "config" / "ssi_features.json"
SCHEMA_VERSION = 1


class QuantError(Exception):
    """A typed error: ``code`` for programs, ``message`` and ``action`` for people."""

    def __init__(self, code: str, message: str, action: str = "") -> None:
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.action = code, message, action

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "action": self.action}


UNKNOWN = "SSI_QUANT_UNKNOWN"
PARAM = "SSI_QUANT_PARAM"
INPUT = "SSI_QUANT_INPUT"
NOT_IMPLEMENTED = "SSI_QUANT_NOT_IMPLEMENTED"


# --------------------------------------------------------------------------- vocabulary

GROUPS: tuple[tuple[str, str, str], ...] = (
    # key, label, spec file
    ("ta", "Chỉ báo kỹ thuật", "ta.md"),
    ("cdl", "Mẫu nến", "candles.md"),
    ("candles", "Hành vi giá", "candles.md"),
    ("features", "Đặc tính cổ phiếu", "features.md"),
    ("risk", "Rủi ro và hiệu suất", "risk.md"),
    ("fa", "Tỷ số tài chính", "fa.md"),
    ("prices", "Điều chỉnh giá", "prices.md"),
    ("micro", "Vi cấu trúc khớp lệnh", "micro.md"),
    ("portfolio", "Danh mục và định giá", "portfolio.md"),
    ("backtest", "Backtest", "backtest.md"),
)
GROUP_LABEL = {key: label for key, label, _ in GROUPS}
GROUP_SPEC = {key: spec for key, _, spec in GROUPS}

# Functions the reference package offers per group. From the frozen manifest's
# ``build_info`` where it counts them; the rest are counted from the golden
# answers (61 CDL scan columns, 6 price behaviours) or the reference's public
# price module (adjust, factors, a vnstock loader).
REFERENCE_TOTALS: dict[str, tuple[int, str]] = {
    "ta": (106, "manifest build_info.ta_methods"),
    "cdl": (61, "golden candles scan_raw"),
    "candles": (6, "golden candles"),
    "features": (36, "manifest build_info.features"),
    "risk": (33, "manifest build_info.risk_measures"),
    "fa": (114, "manifest build_info.fa_ratios"),
    "prices": (3, "public price module: adjust, factors, from_vnstock"),
    "micro": (5, "manifest build_info.micro_functions"),
    "portfolio": (41, "manifest build_info.portfolio_functions"),
    "backtest": (17, "manifest build_info.backtest_tools"),
}

STATUS_LABELS = {
    "implemented": "Đã có trong SSI",
    "partial": "Có một phần",
    "planned": "Chưa làm",
    "not_needed": "Không cần cho SSI",
}
PARITY_LABELS = {
    "matched": "Khớp đáp án mẫu",
    "known_diff": "Lệch có giải thích",
    "indirect": "Kiểm gián tiếp",
    "reference_only": "Đáp án mẫu chỉ để tham khảo",
    "not_captured": "Chưa có đáp án mẫu",
    "not_applicable": "Không áp dụng",
}
STAGE_LABELS = {
    "research": "Nghiên cứu (SSI chưa gọi hàm này)",
    "shadow": "Đang chạy thử song song (tính và đo, chưa vào điểm bản chính)",
    "production": "SSI đang gọi trong các lượt chạy",
}
CONFIDENCE_LABELS = {
    "A": "Theo TA-Lib hoặc chuẩn phổ biến",
    "B": "Chuẩn công khai, nơi khác có thể lệch nhẹ ở các phiên đầu",
    "C": "Trên thị trường có nhiều phiên bản, số có thể khác nơi khác",
}
RETURN_LABELS = {
    "series": "mỗi phiên một số",
    "scalar": "một con số",
    "vector": "một dãy số",
    "matrix": "bảng số nhiều hàng, nhiều cột",
    "table": "bảng nhiều dòng, mỗi dòng một kỳ, một phiên hoặc một mã",
    "dict": "nhiều con số, mỗi số có tên",
    "constant": "bảng cấu hình",
}
UNIT_LABELS = {
    "ratio": "tỷ lệ (0,15 là 15%)", "times": "lần hoặc điểm", "days": "ngày", "sessions": "phiên", "shares": "cổ phiếu",
    "VND": "đồng", "vnd": "đồng", "VND/share": "đồng mỗi cổ phiếu", "per_bn_vnd": "tính trên mỗi tỷ đồng giao dịch",
}
FEATURE_GROUP_LABELS = {
    "returns": "Lợi suất", "volatility": "Biến động", "trend": "Xu hướng", "liquidity": "Thanh khoản",
    "market": "So với thị trường", "drawdown": "Sụt giảm",
}

# Known, explained differences from the golden answers. The FA ones are read
# from fa.md §6; tests/test_ssi_quant_catalog.py checks these against the
# differences tests/test_ssi_quant_parity.py allows, both ways.
KNOWN_DIFFERENCES: dict[str, str] = {
    "ta.bbwp": "1 điểm ở VNM và 1 ở BVH: hai độ rộng dải bằng nhau tuyệt đối trong phép tính SSI, "
               "sai số số thực của bản tham chiếu tách hòa theo hướng khác.",
    "features.limit_hit_ratio": "MWG 11/03/2026 đóng cửa +6,790%: SSI tính là phiên chạm trần, bản tham chiếu không; "
                                "lệch 198 phiên còn nằm trong cửa sổ 252 và 2 ô của profile.",
    "features.volatility": "VHM: phiên 754 và 755 có cùng 21 lợi suất nên biến động bằng nhau; SSI xếp hòa, "
                           "bản tham chiếu tách ở chữ số cuối (1 ô percentile của profile).",
    "backtest.analyze_trades": "29/30 khóa khớp; avg_exit_efficiency_pct chưa tìm ra định nghĩa của bản tham chiếu "
                               "(backtest.UNMATCHED).",
    "backtest.eval_rule_dsl": "52/57 bảng khớp; 5 bảng của SSI lệch 2 phiên 21–22/09/2026: giá đóng cửa bằng đúng SMA20 "
                              "trong phép tính SSI, tổng trượt của bản tham chiếu ra lớn hơn 1 ulp nên thấy cắt xuống.",
    "backtest.sweep": "Mọi dòng và DSR của 12 lượt quét khớp; 3 task dừng lỗ, chốt lời, giữ tối đa N phiên chưa làm "
                      "(run chưa có các luật đó, đáp án đã chụp).",
    "backtest.run_portfolio": "6/9 tình huống khớp mọi ô; rebalance theo tháng, mỗi 21 phiên có ngưỡng và rotational "
                              "top 2 chưa làm (đáp án đã chụp).",
}
INDIRECT: dict[str, str] = {
    "risk.returns": "Mọi đáp án risk được so trên lợi suất do hàm này tạo.",
    "micro.tick_rule": "Lõi của classify(method=\"tick_rule\"), đáp án classify_tick_rule khớp.",
    "prices.classify": "Đọc điều khoản cho factors/adjust (đã khớp); quyền mua và GDKHQ ngày nghỉ có test riêng.",
    "portfolio.correlation_matrix": "Tạo đầu vào cho crisis_covariance (đã khớp).",
    "backtest.tick_size": "Dùng bên trong limit_events và run (đã khớp).",
    "backtest.price_band": "Dùng bên trong limit_events và run (đã khớp).",
    "backtest.price_scale": "Quy đơn vị giá cho limit_events và run (đã khớp).",
}
PARTIAL: dict[str, str] = {
    "backtest.PROFILES": "Chỉ ba hồ sơ sàn Việt Nam (vn_hose, vn_hnx, vn_upcom); bản tham chiếu liệt kê thêm thị trường khác.",
    "backtest.EXECUTION": "Hai bộ luật khớp lệnh vn_realistic và frictionless.",
}

# Reference functions SSI does not have, in the project's words.
PLANNED: tuple[tuple[str, str, str], ...] = (
    ("backtest.monte_carlo", "Mô phỏng Monte Carlo (iid, block bootstrap) trên lợi suất của lượt chạy.", "reference_only"),
)
PLANNED_NOTE = {
    "backtest.monte_carlo": "Golden phụ thuộc bộ sinh số ngẫu nhiên của bản tham chiếu, không tái lập được; chỉ để tham khảo.",
}
NOT_NEEDED: tuple[tuple[str, str], ...] = (
    ("prices.from_vnstock", "Nạp dữ liệu từ vnstock. SSI đọc kho dữ liệu của mình bằng registry.ssi_data."),
    ("backtest.list_brokers", "Bảng phí công ty chứng khoán của nhà cung cấp. SSI đặt phí bằng tham số fee của run."),
    ("backtest.catalog", "Danh mục hàm của bản tham chiếu. SSI dùng registry.catalog."),
    ("backtest.list_indicators", "Danh sách chỉ báo của bản tham chiếu. SSI dùng registry.catalog(group=\"ta\")."),
    ("backtest.run_fixture_demo", "Ví dụ chạy mẫu của nhà cung cấp."),
    ("backtest.portfolio_analytics", "Trùng với nhóm portfolio của SSI."),
)

# Production fields SSI still computes with its own code
# (scripts/ssi_raw_features.py), not with this library. Since ADR-040 every
# other production indicator is listed in config/ssi_features.json instead.
PRODUCTION_FIELDS: dict[str, tuple[tuple[str, str], ...]] = {
    "features.idiosyncratic_volatility": (("idio_vol_60", "shadow ADR-030, code riêng, chưa đo khớp; production dùng cửa sổ 60"),),
    "features.beta": (("beta_60", "shadow ADR-030, code riêng, chưa đo khớp; production dùng cửa sổ 60"),),
}
FEATURE_ROLE_LABELS = {
    "score": "vào tín hiệu chấm điểm", "regime": "vào xu hướng thị trường dự phòng",
    "levels": "vào mức dừng lỗ, chốt lời", "evidence": "chỉ hiển thị, không vào điểm",
}

PORTFOLIO_HELPERS = frozenset({"dot", "matvec", "quad", "solve", "inverse", "transpose", "matmul", "mean", "covariance_matrix"})
TA_PLUMBING = frozenset({"benchmark", "dates"})
TA_NEEDS_BENCHMARK = frozenset({"rrg", "rs_line", "rsmk"})


# --------------------------------------------------------------------------- entries


@dataclass(frozen=True)
class Param:
    name: str
    default: Any = None
    required: bool = False

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name}
        if self.required:
            out["required"] = True
        else:
            out["default"] = _jsonable(self.default)
        return out


@dataclass(frozen=True)
class Entry:
    id: str
    group: str
    name: str
    status: str
    summary: str
    category: str = ""
    title: str | None = None
    spec: str | None = None
    inputs: tuple[str, ...] = ()
    data: str | None = None
    params: tuple[Param, ...] = ()
    returns: str = "series"
    unit: str | None = None
    reference: str | None = None
    confidence: str | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)
    call: Callable[..., Any] | None = field(default=None, compare=False, repr=False)


_NAME = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)(?=[`(])")
_SECTION_REF = re.compile(r"\(§(\d+)\)")


def _slug(heading: str) -> str:
    """The anchor GitHub gives a markdown heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def _clean_heading(heading: str) -> str:
    text = re.sub(r"^\d+(\.\d+)*\.?\s+", "", heading.strip())
    return re.sub(r"\s+—\s+.*$", "", text).strip()


@dataclass(frozen=True)
class SpecRow:
    file: str
    heading: str
    cells: Mapping[str, str]

    @property
    def anchor(self) -> str:
        return f"foundation/quant/spec/{self.file}#{_slug(self.heading)}"


@lru_cache(maxsize=None)
def spec_rows(file: str) -> dict[str, SpecRow]:
    """Every name in the first column of every table of a spec file → its row."""
    lines = (SPEC_DIR / file).read_text(encoding="utf-8").splitlines()
    sections: dict[str, str] = {}
    out: dict[str, SpecRow] = {}
    heading, header = "", None
    for i, line in enumerate(lines):
        if line.startswith("#"):
            heading, header = line.lstrip("#").strip(), None
            number = re.match(r"^(\d+)\.", heading)
            if number and line.startswith("## "):
                sections[number.group(1)] = heading
            continue
        if not line.startswith("|"):
            header = None
            continue
        cells = glossary.cells(line)
        if header is None:
            if i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
                header = cells
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        row_heading = heading
        if heading.startswith("0."):
            ref = _SECTION_REF.search(cells[-1])
            if ref and ref.group(1) in sections:
                row_heading = sections[ref.group(1)]
        row = SpecRow(file, row_heading, dict(zip(header, cells)))
        for name in _NAME.findall(cells[0]):
            # First row wins, unless it is only a pointer with empty cells ("→ xem mục …").
            if name not in out or not _summary(out[name]):
                out[name] = row
    return out


def _plain(text: str) -> str:
    """Markdown emphasis removed; inline code (backticks) kept for the reader to render."""
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text).strip()


def _summary(row: SpecRow | None) -> str:
    if row is None:
        return ""
    for key in ("Công thức", "Định nghĩa", "Bài toán", "Nghĩa"):
        if key in row.cells:
            return _plain(_SECTION_REF.sub("", row.cells[key]))
    return _plain(list(row.cells.values())[-1])


def _jsonable(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return repr(value)


def _signature_params(function: Callable[..., Any], skip: Iterable[str] = ()) -> tuple[tuple[Param, ...], tuple[str, ...]]:
    """(optional params, required argument names) of a function, minus ``skip``."""
    params, required = [], []
    for p in inspect.signature(function).parameters.values():
        if p.name in skip or p.kind in (p.VAR_KEYWORD, p.VAR_POSITIONAL):
            continue
        if p.default is p.empty:
            required.append(p.name)
        else:
            params.append(Param(p.name, p.default))
    return tuple(params), tuple(required)


def _returns_kind(function: Callable[..., Any]) -> str:
    text = str(inspect.signature(function).return_annotation).replace("'", "")
    if text.startswith("float") or text == "int":
        return "scalar"
    if text.startswith("tuple"):
        return "vector"
    if text.startswith("list[list"):
        return "matrix"
    if text.startswith("list[dict"):
        return "table"
    if text.startswith("list"):
        return "vector"
    if text.startswith("dict"):
        return "dict"
    return "dict"


def _input_letters(text: str) -> tuple[str, ...]:
    letters = {"O": "open", "H": "high", "L": "low", "C": "close", "V": "volume", "chỉ số": "benchmark"}
    return tuple(letters.get(part.strip(), part.strip()) for part in text.split(",") if part.strip())


def _row(group: str, name: str) -> SpecRow | None:
    return spec_rows(GROUP_SPEC[group]).get(name)


def _ta_entries() -> list[Entry]:
    out = []
    for name in sorted(ta.INDICATORS):
        function = ta.INDICATORS[name]
        row = _row("ta", name)
        params, _ = _signature_params(function, skip=TA_PLUMBING)
        needs_benchmark = name in TA_NEEDS_BENCHMARK
        inputs = _input_letters(row.cells.get("Đầu vào", "")) if row else ()
        out.append(Entry(
            id=f"ta.{name}", group="ta", name=name, status="implemented", summary=_summary(row),
            category=_clean_heading(row.heading) if row else "", spec=row.anchor if row else None,
            inputs=inputs, data="bars+benchmark" if needs_benchmark else "bars", params=params, returns="series",
            reference=(row.cells.get("Nguồn") or None) if row else None, confidence=(row.cells.get("Mức") or None) if row else None,
            call=_ta_call(name),
        ))
    return out


def _ta_call(name: str) -> Callable[..., Any]:
    def call(bars: Any, benchmark: Sequence[float | None] | None = None, **params: Any) -> dict[str, list[float | None]]:
        dates = bars.get("time") if isinstance(bars, dict) else None
        return ta.compute(name, bars, benchmark=benchmark, dates=dates, **params)
    return call


def _cdl_entries() -> list[Entry]:
    out = []
    for code in cdl.CODES:
        row = _row("cdl", code)
        pattern_candles = int(row.cells["Số nến"]) if row and row.cells.get("Số nến", "").isdigit() else None
        out.append(Entry(
            id=f"cdl.{code}", group="cdl", name=code, status="implemented",
            summary=f"Mẫu {pattern_candles} nến, hướng {row.cells.get('Hướng', '')}." if row else "",
            title=row.cells.get("Tên") if row else None,
            category=f"Mẫu {pattern_candles} nến" if pattern_candles else "", spec=row.anchor if row else None,
            inputs=("open", "high", "low", "close"), data="bars", returns="series", reference="TA-Lib " + code.replace("_", ""),
            confidence="A",
            extra={"candles": pattern_candles, "direction": row.cells.get("Hướng") if row else None,
                   "lookback": cdl.lookback(code), "outputs": [code]},
            call=_cdl_call(code),
        ))
    return out


def _cdl_call(code: str) -> Callable[..., Any]:
    def call(bars: Any) -> dict[str, list[float]]:
        return {code: cdl.pattern(code, bars)}
    return call


def _candle_entries() -> list[Entry]:
    out = []
    for name, function in candles.FUNCTIONS.items():
        row = _row("candles", name)
        out.append(Entry(
            id=f"candles.{name}", group="candles", name=name, status="implemented", summary=_summary(row),
            category="Hành vi giá", spec=row.anchor if row else None, inputs=("open", "high", "low", "close"),
            data="bars", returns="series", call=function,
            extra={"outputs_text": row.cells.get("Đầu ra") if row else None},
        ))
    return out


def _feature_entries() -> list[Entry]:
    out = []
    windows = {**{name: tuple(w) for name, w in features.CARD.items()}, **{name: (w,) for name, w in features.EXTRA.items()}}
    for name in sorted(windows):
        row = _row("features", name)
        group_key, unit = features.META.get(name, (row.cells.get("Nhóm") if row else "", row.cells.get("Đơn vị") if row else None))
        market = group_key == "market"
        params = [Param("window", windows[name][0])]
        if name in ("limit_hit_ratio", "floor_hit_ratio"):
            params.append(Param("limit", 0.07))
        out.append(Entry(
            id=f"features.{name}", group="features", name=name, status="implemented", summary=_summary(row),
            category=FEATURE_GROUP_LABELS.get(group_key, group_key), spec=row.anchor if row else None,
            inputs=("open", "high", "low", "close", "volume", "value") + (("benchmark",) if market else ()),
            data="bars+benchmark" if market else "bars", params=tuple(params), returns="series", unit=unit,
            extra={"windows": list(windows[name]), "in_card": name in features.CARD}, call=_feature_call(name),
        ))
    return out


def _feature_call(name: str) -> Callable[..., Any]:
    default = (features.CARD.get(name) or (features.EXTRA.get(name),))[0]

    def call(bars: Any, benchmark: Sequence[float | None] | None = None, *, window: int = default, limit: float = 0.07) -> dict[str, list[float | None]]:
        key = name if name == "momentum_12_1" else f"{name}_{window}"
        return {key: features.feature(name, window, bars, benchmark, limit=limit)}
    return call


def _module_functions(module: Any, names: Iterable[str]) -> list[tuple[str, Callable[..., Any]]]:
    return [(name, getattr(module, name)) for name in names]


def _public(module: Any) -> list[str]:
    return [name for name, value in vars(module).items()
            if inspect.isfunction(value) and not name.startswith("_") and value.__module__ == module.__name__]


RISK_PAIRED = frozenset({"beta", "down_beta", "up_beta", "alpha", "alpha_compounded", "r_squared", "tracking_error",
                         "information_ratio", "treynor_ratio", "m2", "m2_alpha", "dimson_beta"})


def _function_entries(group: str, module: Any, names: Iterable[str], data: Callable[[str], str | None]) -> list[Entry]:
    out = []
    for name, function in _module_functions(module, names):
        row = _row(group, name)
        params, required = _signature_params(function)
        category = _clean_heading(row.heading) if row else ""
        out.append(Entry(
            id=f"{group}.{name}", group=group, name=name, status="implemented", summary=_summary(row),
            category=category, spec=row.anchor if row else None, inputs=required, data=data(name), params=params,
            returns=_returns_kind(function), unit=(row.cells.get("Đơn vị") or None) if row else None, call=function,
        ))
    return out


def _risk_data(name: str) -> str | None:
    if name == "returns":
        return "close"
    if name == "amihud":
        return "returns+value"
    if name == "summary" or name in RISK_PAIRED:
        return "returns+benchmark"
    return "returns"


def _fa_entries() -> list[Entry]:
    out = []
    for ratio_id in sorted(fa.RATIOS):
        ratio = fa.RATIOS[ratio_id]
        row = _row("fa", ratio_id)
        out.append(Entry(
            id=f"fa.{ratio_id}", group="fa", name=ratio_id, status="implemented", summary=_summary(row),
            category=_clean_heading(row.heading) if row else "", spec=row.anchor if row else None, inputs=("book",),
            data="book", params=(Param("frequency", "quarter"), Param("profile", "vn")), returns="table", unit=ratio.unit,
            extra={"templates": list(ratio.templates), "profiles": sorted(ratio.profiles)}, call=_fa_call(ratio_id),
        ))
    return out


def _fa_call(ratio_id: str) -> Callable[..., Any]:
    def call(book: fa.Book, *, frequency: str = "quarter", profile: str = "vn") -> list[dict[str, Any]]:
        return fa.ratios(book, frequency=frequency, profile=profile, ids=[ratio_id])
    return call


def _constant_entries() -> list[Entry]:
    out = []
    for name, value in (("PROFILES", backtest.PROFILES), ("EXECUTION", backtest.EXECUTION)):
        row = _row("backtest", name)
        out.append(Entry(
            id=f"backtest.{name}", group="backtest", name=name, status="partial", summary=_summary(row),
            category=_clean_heading(row.heading) if row else "", spec=row.anchor if row else None, returns="constant",
            extra={"value": _jsonable(value)}, call=(lambda v=value: v),
        ))
    return out


def _absent_entries() -> list[Entry]:
    out = []
    for entry_id, summary, _ in PLANNED:
        group, name = entry_id.split(".", 1)
        out.append(Entry(id=entry_id, group=group, name=name, status="planned", summary=summary, category="Chưa làm",
                         returns="dict"))
    for entry_id, summary in NOT_NEEDED:
        group, name = entry_id.split(".", 1)
        out.append(Entry(id=entry_id, group=group, name=name, status="not_needed", summary=summary,
                         category="Không cần cho SSI", returns="dict"))
    return out


@lru_cache(maxsize=1)
def _entries() -> dict[str, Entry]:
    portfolio_names = [name for name in _public(portfolio) if name not in PORTFOLIO_HELPERS]
    built = [
        *_ta_entries(), *_cdl_entries(), *_candle_entries(), *_feature_entries(),
        *_function_entries("risk", risk, _public(risk), _risk_data),
        *_fa_entries(),
        *_function_entries("prices", prices, ["classify", "factors", "adjust"], lambda name: None),
        *_function_entries("micro", micro, ["classify", "tick_rule", "bars", "cvd", "vpin", "realized"], lambda name: None),
        *_function_entries("portfolio", portfolio, portfolio_names, lambda name: None),
        *_function_entries("backtest", backtest,
                           ["price_scale", "tick_size", "price_band", "limit_events", "deflated_sharpe_ratio", "run", "analyze_trades",
                            "eval_rule_dsl", "check_rule_dsl_causality", "sweep", "walk_forward", "run_portfolio"],
                           lambda name: {"limit_events": "bars", "run": "bars", "deflated_sharpe_ratio": "returns",
                                         "eval_rule_dsl": "bars", "check_rule_dsl_causality": "bars", "sweep": "bars",
                                         "walk_forward": "bars"}.get(name)),
        *_constant_entries(),
        *_absent_entries(),
    ]
    order = {key: i for i, (key, _, _) in enumerate(GROUPS)}
    rank = {status: i for i, status in enumerate(STATUS_LABELS)}
    entries: dict[str, Entry] = {}
    for entry in sorted(built, key=lambda e: (order[e.group], rank[e.status], e.name.lower())):
        if entry.id in entries:
            raise RuntimeError(f"duplicate registry id {entry.id}")
        entries[entry.id] = entry
    return entries


def ids(group: str | None = None) -> list[str]:
    return [entry_id for entry_id, entry in _entries().items() if group is None or entry.group == group]


def entry(entry_id: str) -> Entry:
    found = _entries().get(entry_id)
    if found is None:
        known = list(_entries())
        close = [candidate for candidate in known if candidate.split(".", 1)[-1].lower() == str(entry_id).split(".")[-1].lower()]
        close = close or difflib.get_close_matches(str(entry_id), known, n=3, cutoff=0.75)
        hint = f" Có phải {', '.join(close)}?" if close else ""
        raise QuantError(UNKNOWN, f"không có hàm {entry_id!r} trong ssi_quant.{hint}",
                         "Xem danh mục: python -m scripts.ssi_quant list")
    return found


# --------------------------------------------------------------------------- golden parity


@lru_cache(maxsize=None)
def _golden(name: str) -> Any:
    with gzip.open(GOLDEN_DIR / f"{name}.json.gz", "rt", encoding="utf-8") as handle:
        return json.load(handle)


def _first_symbol(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    return next(value for key, value in payload.items() if not key.startswith("_") and isinstance(value, dict))


@lru_cache(maxsize=None)
def golden_answers(group: str) -> frozenset[str]:
    """Names of the frozen answers of one group (golden keys, not SSI names)."""
    if group == "ta":
        return frozenset(_first_symbol(_golden("ta")))
    if group == "cdl":
        return frozenset(_first_symbol(_golden("candles"))["scan_raw"]["columns"])
    if group == "candles":
        return frozenset(key for key in _first_symbol(_golden("candles")) if key != "scan_raw")
    if group == "features":
        first = _first_symbol(_golden("features"))
        return frozenset(column for key in ("history_card", "history_default_windows") for column in first[key]["columns"])
    if group == "risk":
        return frozenset(_first_symbol(_golden("risk"))["full"])
    if group == "fa":
        ratio_ids: set[str] = set()
        for symbol, per in _golden("fa").items():
            if symbol.startswith("_"):
                continue
            for output in per.values():
                ratio_ids.update((output.get("values") or {}).get("id") or [])
        return frozenset(ratio_ids)
    if group in ("prices", "micro"):
        return frozenset(_golden(group)["answers"])
    if group == "portfolio":
        funds = _golden("strategy")["fund_investor"]["answers"]
        return frozenset(_golden(group)["answers"]) | {f"fund_investor_{case}" for case in funds}
    if group == "backtest":
        payload = _golden("backtest")
        keys = {key for value in payload.values() if isinstance(value, dict) for key in value
                if key not in ("default", "fee_0_15pct", "frictionless", "init_cash_1e9")}
        return frozenset(keys | strategy_answers())
    return frozenset()


# strategy.json.gz / strategy_runs.json.gz answer kind -> the SSI function it checks (ADR-042)
STRATEGY_KINDS = {"eval_rule_dsl": "eval_rule_dsl", "causality": "check_rule_dsl_causality", "run_rule_dsl": "run",
                  "run_profiles": "run", "sweep": "sweep", "walk_forward": "walk_forward"}


@lru_cache(maxsize=1)
def strategy_answers() -> frozenset[str]:
    """Answer names of the strategy golden: <function>_<case> (symbols folded together)."""
    payload = _golden("strategy")
    out = {f"run_portfolio_{case}" for case in payload["run_portfolio"]["cases"]}
    for per in payload["symbols"].values():
        for kind, cases in per.items():
            out.update(f"{STRATEGY_KINDS[kind]}_{case}" for case in cases)
    for per in _golden("strategy_runs").values():
        out.update(f"sweep_task_{task}" for task in per)
    return frozenset(out)


def _answers_for(entry: Entry) -> list[str]:
    name = entry.name
    keys = golden_answers(entry.group)
    if entry.group in ("ta", "cdl"):
        return [name] if name in keys else []
    found = sorted(key for key in keys if key == name or key.startswith(f"{name}_")
                   or key == f"val_{name}" or key.startswith(f"val_{name}_"))
    if entry.group == "backtest" and name == "run":
        found = [key for key in found if not key.startswith("run_portfolio_")]
    if entry.group == "risk":
        found = [key for key in found if key == name or key in (f"{name}_99", f"{name}_rf_0.03")]
    return found


@lru_cache(maxsize=1)
def fa_known_differences() -> dict[str, str]:
    """FA ratios fa.md §6 lists as known differences, with their cause."""
    text = (SPEC_DIR / "fa.md").read_text(encoding="utf-8")
    section = text.split("## 6.", 1)[1].split("\n## ", 1)[0]
    out: dict[str, str] = {}
    last_group = ""
    for line in section.splitlines():
        if not line.startswith("| ") or line.startswith("| Nhóm") or set(line) <= set("|-: "):
            continue
        cells = glossary.cells(line)
        last_group = cells[0] or last_group
        shorts = re.findall(r"`([A-Z_]+)`", cells[1])
        counts = [part.strip() for part in cells[2].split(",")]
        for i, short in enumerate(shorts):
            matches = [ratio_id for ratio_id in fa.RATIOS if ratio_id.endswith("_" + short)]
            if len(matches) != 1:
                raise RuntimeError(f"fa.md §6: {short} matches {matches}")
            matched = counts[i] if len(counts) == len(shorts) else cells[2]
            cause, choice = _plain(cells[3]).rstrip("."), _plain(cells[4]).rstrip(".")
            out[matches[0]] = f"{last_group}: {cause}. Điểm khớp/tổng: {matched}. SSI chọn: {choice}."
    return out


def parity(entry_id: str) -> dict[str, Any]:
    """Golden status of one entry: status, answers compared, note."""
    item = entry(entry_id)
    if item.status == "not_needed":
        return {"status": "not_applicable"}
    if item.status == "planned":
        status = next(kind for planned_id, _, kind in PLANNED if planned_id == entry_id)
        answers = _answers_for(item) if status == "reference_only" else []
        return {"status": status, "answers": answers, **({"note": PLANNED_NOTE[entry_id]} if entry_id in PLANNED_NOTE else {})}
    if item.status == "partial":
        return {"status": "not_captured", "note": PARTIAL[entry_id]}
    answers = _answers_for(item)
    known = {**KNOWN_DIFFERENCES, **{f"fa.{k}": v for k, v in fa_known_differences().items()}}
    if answers and entry_id in known:
        return {"status": "known_diff", "answers": answers, "note": known[entry_id]}
    if answers:
        return {"status": "matched", "answers": answers}
    if entry_id in INDIRECT:
        return {"status": "indirect", "note": INDIRECT[entry_id]}
    return {"status": "not_captured"}


# --------------------------------------------------------------------------- usage


@lru_cache(maxsize=1)
def gen6_calls() -> dict[str, frozenset[str]]:
    """What Gen 6 asks the reference package for (scripts/vnstock6_quant.py)."""
    if not GEN6_SOURCE.exists():
        return {"ta": frozenset(), "fa": frozenset()}
    text = GEN6_SOURCE.read_text(encoding="utf-8")
    return {
        "ta": frozenset(name for name in re.findall(r'\(\s*"([a-z_0-9]+)"\s*,\s*\{', text) if name in ta.INDICATORS),
        "fa": frozenset(ratio_id for ratio_id in re.findall(r'"(RT_[A-Z_]+)"', text) if ratio_id in fa.RATIOS),
    }


@lru_cache(maxsize=1)
def library_importers() -> tuple[str, ...]:
    """Python files outside the library and tests that import ssi_quant (production would show here)."""
    found = []
    for path in sorted((ROOT / "scripts").rglob("*.py")) + sorted((ROOT / "steps").rglob("*.py")) + sorted((ROOT / "utils").rglob("*.py")):
        relative = path.relative_to(ROOT).as_posix()
        if relative.startswith("scripts/ssi_quant/"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^\s*(from|import)\s+scripts\.ssi_quant\b|^\s*from\s+scripts\s+import\s+.*\bssi_quant\b", text, re.M):
            found.append(relative)
    return tuple(found)


@lru_cache(maxsize=1)
def feature_spec_fields() -> tuple[dict[str, Any], ...]:
    """Fields of config/ssi_features.json (ADR-040); empty when the file is absent."""
    if not FEATURE_SPEC.exists():
        return ()
    return tuple(json.loads(FEATURE_SPEC.read_text(encoding="utf-8")).get("fields") or ())


def _param_text(params: Mapping[str, Any]) -> str:
    return ", ".join(f"{key}={json.dumps(value, ensure_ascii=False)}" for key, value in params.items()) or "mặc định"


def _field_role(field: Mapping[str, Any]) -> str:
    if field.get("used_by"):
        return f"chỉ vào điểm của bản chạy thử {', '.join(field['used_by'])}"
    if field.get("stage") == "shadow":
        return "chỉ đo forward, không vào điểm"
    return str(FEATURE_ROLE_LABELS.get(field.get("role"), field.get("role")))


def usage(entry_id: str) -> dict[str, Any]:
    item = entry(entry_id)
    calls = gen6_calls()
    spec_fields = [field for field in feature_spec_fields() if field.get("entry") == entry_id]
    stages = {field.get("stage") for field in spec_fields}
    out: dict[str, Any] = {"stage": "production" if "production" in stages else "shadow" if "shadow" in stages else "research"}
    if item.name in calls.get(item.group, ()):
        out["gen6"] = "Gen 6 đang gọi hàm này từ vnstock_quant (scripts/vnstock6_quant.py)."
    listed = [
        {"field": field["field"], "file": FEATURE_SPEC.relative_to(ROOT).as_posix(), "stage": field.get("stage"),
         "note": f"{_field_role(field)}; tham số {_param_text(field.get('params') or {})}"}
        for field in spec_fields
    ]
    listed += [{"field": name, "file": PRODUCTION_FEATURES.relative_to(ROOT).as_posix(), "stage": "own_code", "note": note}
               for name, note in PRODUCTION_FIELDS.get(entry_id, ())]
    if listed:
        out["production_fields"] = listed
    return out


# --------------------------------------------------------------------------- sample outputs


@lru_cache(maxsize=1)
def sample_bars() -> dict[str, list[Any]]:
    """A fixed 400-bar series (no market data) to read output names and first defined bars."""
    n = 400
    close = [50 + 10 * math.sin(i / 17) + i * 0.03 + 2 * math.sin(i * 1.7) for i in range(n)]
    opens = [close[i - 1] if i else close[0] - 0.3 for i in range(n)]
    return {
        "time": [f"{2024 + i // 336}-{1 + i // 28 % 12:02d}-{1 + i % 28:02d}" for i in range(n)],
        "open": opens, "close": close,
        "high": [max(opens[i], close[i]) + 0.4 + 0.3 * abs(math.sin(i * 0.9)) for i in range(n)],
        "low": [min(opens[i], close[i]) - 0.4 - 0.3 * abs(math.cos(i * 1.3)) for i in range(n)],
        "volume": [1e6 * (1.5 + math.sin(i / 5)) for i in range(n)],
        "value": [1e6 * (1.5 + math.sin(i / 5)) * close[i] * 1000 for i in range(n)],
    }


def sample_benchmark() -> list[float]:
    return [1200 + 80 * math.sin(i / 23) + i * 0.4 for i in range(len(sample_bars()["close"]))]


def _first_defined(series: Sequence[Any]) -> int | None:
    return next((i for i, value in enumerate(series)
                 if value is not None and not (isinstance(value, float) and math.isnan(value))), None)


@lru_cache(maxsize=None)
def outputs(entry_id: str) -> list[dict[str, Any]]:
    """Output columns with default parameters and the first bar each has a value (sample series)."""
    item = entry(entry_id)
    if item.group not in ("ta", "cdl", "candles", "features"):
        return []
    benchmark = sample_benchmark() if item.data == "bars+benchmark" else None
    result = item.call(sample_bars(), benchmark) if benchmark is not None else item.call(sample_bars())
    return [{"name": name, "first": _first_defined(series)} for name, series in result.items()]


# --------------------------------------------------------------------------- public API


def _labelled(row: dict[str, Any], text: str | None) -> dict[str, Any]:
    return {**row, "label": text} if text else row


def describe(entry_id: str) -> dict[str, Any]:
    """Everything the catalogue knows about one function."""
    item = entry(entry_id)
    words = glossary.load()
    term = words.terms.get(entry_id)
    input_labels = {name: glossary.label(words.inputs, entry_id, name) for name in item.inputs}
    out: dict[str, Any] = {
        "id": item.id, "group": item.group, "group_label": GROUP_LABEL[item.group], "name": item.name,
        "title": item.title or (term.title if term else None), "title_en": term.title_en if term else None,
        "plain": term.plain if term else None, "reading": term.reading if term else None,
        "status": item.status, "category": item.category, "summary": item.summary,
        "symbols": glossary.symbols(entry_id, item.summary),
        "spec": item.spec, "inputs": list(item.inputs),
        "input_labels": {name: text for name, text in input_labels.items() if text}, "data": item.data,
        "params": [_labelled(param.to_dict(), glossary.label(words.params, entry_id, param.name)) for param in item.params],
        "returns": item.returns, "unit": item.unit, "reference": item.reference, "confidence": item.confidence,
    }
    if item.status in ("implemented", "partial") and item.group in ("ta", "cdl", "candles", "features"):
        out["outputs"] = [_labelled(column, glossary.output_label(entry_id, column["name"])) for column in outputs(entry_id)]
    if item.extra:
        out["extra"] = _jsonable(dict(item.extra))
    out["parity"] = parity(entry_id)
    out["usage"] = usage(entry_id)
    return {key: value for key, value in out.items() if value not in (None, [], {}, "")}


def catalog(group: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
    if group is not None and group not in GROUP_LABEL:
        raise QuantError(UNKNOWN, f"không có nhóm {group!r}", f"Nhóm hợp lệ: {', '.join(GROUP_LABEL)}")
    return [describe(entry_id) for entry_id, item in _entries().items()
            if (group is None or item.group == group) and (status is None or item.status == status)]


def _check_params(item: Entry, params: Mapping[str, Any]) -> None:
    allowed = {param.name for param in item.params}
    if item.group == "ta":
        allowed |= {"benchmark"}
    if item.group == "features" and item.data == "bars+benchmark":
        allowed |= {"benchmark"}
    unknown = sorted(set(params) - allowed)
    if unknown:
        raise QuantError(PARAM, f"{item.id} không có tham số {', '.join(unknown)}",
                         f"Tham số hợp lệ: {', '.join(sorted(allowed)) or '(không có)'}")


def compute(entry_id: str, *args: Any, **params: Any) -> Any:
    """Run one function by id. ``args[0]`` may be an ``SSIData`` from ``ssi_data``."""
    item = entry(entry_id)
    if item.call is None or item.status not in ("implemented", "partial"):
        raise QuantError(NOT_IMPLEMENTED, f"{entry_id} chưa có trong SSI ({STATUS_LABELS[item.status]})", item.summary)
    _check_params(item, params)
    from scripts.ssi_quant.data import SSIData  # noqa: PLC0415 - keeps import light
    if args and isinstance(args[0], SSIData):
        args = (*args[0].arguments(item.data, entry_id), *args[1:])
    try:
        return item.call(*args, **params)
    except QuantError:
        raise
    except (TypeError, ValueError, KeyError, IndexError, ZeroDivisionError) as exc:
        raise QuantError(INPUT, f"{entry_id}: {type(exc).__name__}: {exc}",
                         f"Xem đầu vào và tham số: python -m scripts.ssi_quant describe {entry_id}") from exc


def compute_many(data: Any, specs: Sequence[str | tuple[str, Mapping[str, Any]]]) -> dict[str, Any]:
    """Several functions on the same data: ``{label: result}``; label = id, plus params when given."""
    out: dict[str, Any] = {}
    for spec in specs:
        entry_id, params = (spec, {}) if isinstance(spec, str) else (spec[0], dict(spec[1]))
        label = entry_id if not params else f"{entry_id}({', '.join(f'{k}={v}' for k, v in sorted(params.items()))})"
        out[label] = compute(entry_id, data, **params)
    return out


def ssi_data(symbol: str, *, release: str | None = None, as_of: str | None = None, raw_root: Path | None = None) -> Any:
    """Bars, VN-Index and statements of one symbol from SSI's own raw releases (see ``data.py``)."""
    from scripts.ssi_quant.data import load  # noqa: PLC0415
    return load(symbol, release=release, as_of=as_of, raw_root=raw_root)


# --------------------------------------------------------------------------- catalogue file


def coverage() -> list[dict[str, Any]]:
    rows = []
    entries = catalog()
    for key, label, spec in GROUPS:
        mine = [item for item in entries if item["group"] == key]
        count = lambda field, value: sum(1 for item in mine if item.get(field) == value)  # noqa: E731
        parity_count = lambda value: sum(1 for item in mine if item["parity"]["status"] == value)  # noqa: E731
        total, source = REFERENCE_TOTALS[key]
        rows.append({
            "key": key, "label": label, "description": glossary.load().groups.get(key), "spec": f"foundation/quant/spec/{spec}",
            "entries": len(mine), "implemented": count("status", "implemented"), "partial": count("status", "partial"),
            "planned": count("status", "planned"), "not_needed": count("status", "not_needed"),
            "matched": parity_count("matched"), "known_diff": parity_count("known_diff"),
            "indirect": parity_count("indirect"), "not_captured": parity_count("not_captured"),
            "reference_only": parity_count("reference_only"),
            "reference_total": total, "reference_source": source,
        })
    return rows


def build_catalog() -> dict[str, Any]:
    manifest = json.loads((GOLDEN_DIR / "manifest.json").read_text(encoding="utf-8"))
    entries = catalog()
    return {
        "schema_version": SCHEMA_VERSION,
        "framework_version": FRAMEWORK_VERSION,
        "generated_by": "python -m scripts.ssi_quant catalog --write",
        "reference": {
            "package": REFERENCE_PACKAGE, "version": REFERENCE_VERSION,
            "golden": GOLDEN_DIR.relative_to(ROOT).as_posix(),
            "captured_at": manifest.get("captured_at"), "raw_release_id": manifest.get("raw_release_id"),
            "supplements": {key: value.get("captured_at") for key, value in (manifest.get("supplements") or {}).items()},
        },
        "rule": "Production SSI gọi thư viện qua config/ssi_features.json (ADR-040). Chỉ báo mới thêm một dòng stage shadow: tính và đo IC, chưa vào điểm; vào điểm bản chính cần ≥ 30 phiên và chủ dự án duyệt.",
        "library_importers": list(library_importers()),
        "labels": {
            "status": STATUS_LABELS, "parity": PARITY_LABELS, "stage": STAGE_LABELS, "confidence": CONFIDENCE_LABELS,
            "returns": RETURN_LABELS, "units": UNIT_LABELS,
            "inputs": {name: text for name, text in glossary.load().inputs.items() if ":" not in name},
        },
        "groups": coverage(),
        "totals": {
            "entries": len(entries),
            "reference_total": sum(total for total, _ in REFERENCE_TOTALS.values()),
            **{status: sum(1 for item in entries if item["status"] == status) for status in STATUS_LABELS},
            **{f"parity_{status}": sum(1 for item in entries if item["parity"]["status"] == status) for status in PARITY_LABELS},
        },
        "entries": entries,
    }


def catalog_text() -> str:
    return json.dumps(build_catalog(), ensure_ascii=False, indent=1) + "\n"
