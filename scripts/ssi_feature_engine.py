"""SSI production indicators computed by ``scripts.ssi_quant`` (ADR-040, E12).

Gen 6 asks ``vnstock_quant`` for its indicators; SSI asks its own library the
same way. ``config/ssi_features.json`` lists every production field with the
library function, the parameters that pin today's definition (for example EMA
seeded at the first close) and a stage:

* ``production``: the feature builder uses the library value. During the
  dual run (``parity.mode = dual_run``) the old code in
  ``scripts/ssi_raw_features.py`` still computes the same field; when the two
  differ by more than ``relative_tolerance`` the old value is kept, so a score
  never moves, and the difference is recorded in ``quant_parity``.
* ``shadow``: computed by the library only, written under ``shadow_features``
  and measured forward; never part of the primary profile's score. A shadow
  profile (``"stage": "shadow"`` in ``config/ssi_independent.json``) may score a
  shadow field that names it in ``used_by`` (ADR-058).

Nothing here scores. Standard library only.
"""
from __future__ import annotations

import json
import math
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable

from scripts.ssi_quant import data as quant_data
from scripts.ssi_quant import registry as quant

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "config" / "ssi_features.json"
DATA_KINDS = ("bars", "index_bars", "statements")
STAGES = ("production", "shadow")
ROLES = ("score", "regime", "levels", "evidence")
SECTOR_RULES = ("bank", "insurance_or_personal_finance")
# ``features`` functions that read only the last ``window + 1`` bars of a series:
# the engine passes just those bars, so a 252-session window costs one window per
# symbol instead of one per bar. Checked against the full series in the tests.
ROLLING_FEATURES = frozenset({
    "features.floor_hit_ratio", "features.hurst_rs", "features.max_return", "features.up_ratio",
    "features.zero_return_ratio",
})
MAX_RECORDED_MISMATCHES = 25


class SpecError(ValueError):
    pass


def finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _validate(spec: dict[str, Any]) -> dict[str, Any]:
    if spec.get("schema_version") != 1:
        raise SpecError("SSI_FEATURE_SPEC_SCHEMA")
    if not str(spec.get("spec_version") or "").startswith("ssi-features-"):
        raise SpecError("SSI_FEATURE_SPEC_VERSION")
    parity = spec.get("parity") or {}
    tolerance = finite(parity.get("relative_tolerance"))
    if parity.get("mode") not in ("dual_run", "library_only") or tolerance is None or not 0 <= tolerance < 1e-3:
        raise SpecError("SSI_FEATURE_SPEC_PARITY")
    seen: set[str] = set()
    for item in spec.get("fields") or []:
        field = str(item.get("field") or "")
        if not field or field in seen:
            raise SpecError(f"SSI_FEATURE_SPEC_FIELD:{field or '?'}")
        seen.add(field)
        if item.get("data") not in DATA_KINDS or item.get("stage") not in STAGES or item.get("role") not in ROLES:
            raise SpecError(f"SSI_FEATURE_SPEC_KIND:{field}")
        if item["stage"] == "shadow" and item["role"] != "evidence":
            raise SpecError(f"SSI_FEATURE_SPEC_SHADOW_ROLE:{field}")
        entry = quant.entry(str(item.get("entry") or ""))
        if entry.status not in ("implemented", "partial"):
            raise SpecError(f"SSI_FEATURE_SPEC_ENTRY:{field}:{entry.id}")
        params = item.get("params") or {}
        # The catalogue lists every parameter of the library function,
        # including the E12 conventions (seed, flat_value, first_tr, ...).
        unknown = set(params) - {param.name for param in entry.params}
        if unknown:
            raise SpecError(f"SSI_FEATURE_SPEC_PARAMS:{field}:{sorted(unknown)}")
        if item["data"] == "statements":
            if entry.group != "fa" or params:
                raise SpecError(f"SSI_FEATURE_SPEC_STATEMENTS:{field}")
        elif not item.get("output") or (entry.group != "ta" and entry.id not in ROLLING_FEATURES):
            raise SpecError(f"SSI_FEATURE_SPEC_BARS:{field}")
        elif entry.id in ROLLING_FEATURES:
            window = params.get("window")
            if not isinstance(window, int) or window < 2 or item.get("min_bars") != window + 1:
                raise SpecError(f"SSI_FEATURE_SPEC_WINDOW:{field}")
        if not set(item.get("none_for") or ()) <= set(SECTOR_RULES):
            raise SpecError(f"SSI_FEATURE_SPEC_SECTOR:{field}")
        if item.get("min_bars") is not None and (not isinstance(item["min_bars"], int) or item["min_bars"] < 1):
            raise SpecError(f"SSI_FEATURE_SPEC_MIN_BARS:{field}")
        used_by = item.get("used_by")
        if used_by is not None and (item["stage"] != "shadow" or not isinstance(used_by, list) or not used_by
                                    or not all(isinstance(name, str) and name for name in used_by)):
            raise SpecError(f"SSI_FEATURE_SPEC_USED_BY:{field}")
    return spec


@lru_cache(maxsize=4)
def load_spec(path: str | None = None) -> dict[str, Any]:
    spec_path = Path(path) if path else SPEC_PATH
    return _validate(json.loads(spec_path.read_text(encoding="utf-8")))


def fields(data_kind: str, stage: str | None = None, spec: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    spec = spec or load_spec()
    return [item for item in spec["fields"] if item["data"] == data_kind and (stage is None or item["stage"] == stage)]


def load_spec_shadow_fields() -> list[str]:
    return [item["field"] for item in load_spec()["fields"] if item["stage"] == "shadow"]


def shadow_fields_of(profile: str, spec: dict[str, Any] | None = None) -> set[str]:
    """Shadow fields a shadow profile is allowed to score (``used_by``)."""
    return {item["field"] for item in (spec or load_spec())["fields"]
            if item["stage"] == "shadow" and profile in (item.get("used_by") or ())}


def _bars(rows: list[dict[str, Any]]) -> dict[str, list[Any]]:
    bars: dict[str, list[Any]] = {"time": [str(row.get("date")) for row in rows]}
    for column in ("open", "high", "low", "close", "volume"):
        bars[column] = [float(row[column]) for row in rows]
    return bars


def _last(series: Iterable[Any] | None) -> float | None:
    values = list(series or [])
    return finite(values[-1]) if values else None


def bar_values(data_kind: str, rows: list[dict[str, Any]], *, stage: str = "production",
               spec: dict[str, Any] | None = None) -> tuple[dict[str, float | None], dict[str, str]]:
    """Last value of every ``data_kind`` field (``bars`` or ``index_bars``) at ``stage``."""
    values: dict[str, float | None] = {}
    errors: dict[str, str] = {}
    chosen = fields(data_kind, stage, spec)
    if not chosen:
        return values, errors
    bars = _bars(rows)
    outputs: dict[str, dict[str, Any]] = {}
    for item in chosen:
        field = item["field"]
        if item.get("min_bars") and len(rows) < item["min_bars"]:
            values[field] = None
            continue
        key = json.dumps([item["entry"], item.get("params") or {}], sort_keys=True)
        try:
            if key not in outputs:
                series = bars
                if item["entry"] in ROLLING_FEATURES:
                    keep = item["params"]["window"] + 1
                    series = {name: column[-keep:] for name, column in bars.items()}
                outputs[key] = quant.compute(item["entry"], series, **(item.get("params") or {}))
            if item["output"] not in outputs[key]:
                raise KeyError(f"output {item['output']} not in {sorted(outputs[key])}")
            values[field] = _last(outputs[key][item["output"]])
        except Exception as exc:  # noqa: BLE001 - the library never breaks a production run
            values[field] = None
            errors[field] = f"{type(exc).__name__}: {exc}"[:200]
    return values, errors


def _signal_quarter(signal_date: str) -> tuple[int, int]:
    observed = date.fromisoformat(signal_date)
    return observed.year, (observed.month - 1) // 3 + 1


def statement_values(balance: list[dict[str, Any]], income: list[dict[str, Any]], cash: list[dict[str, Any]],
                     signal_date: str, industry: str | None, *, stage: str = "production",
                     spec: dict[str, Any] | None = None,
                     sector_rules: dict[str, Callable[[str | None], bool]] | None = None,
                     ) -> tuple[dict[str, float | None], dict[str, str], str | None]:
    """Ratios at the newest report quarter not after the signal quarter; ``(values, errors, period)``."""
    values: dict[str, float | None] = {}
    errors: dict[str, str] = {}
    chosen = fields("statements", stage, spec)
    if not chosen:
        return values, errors, None
    try:
        book = quant_data.book_from_statements(
            balance, income, cash, industry=industry, through_quarter=_signal_quarter(signal_date),
        )
    except Exception as exc:  # noqa: BLE001
        message = f"{type(exc).__name__}: {exc}"[:200]
        return {item["field"]: None for item in chosen}, {item["field"]: message for item in chosen}, None
    period = None
    rules = sector_rules or {}
    for item in chosen:
        field = item["field"]
        if any(rules[name](industry) for name in item.get("none_for") or () if name in rules):
            values[field] = None
            continue
        try:
            value, period, _ = quant_data.latest_ratio(book, quant.entry(item["entry"]).name)
            values[field] = finite(value)
        except Exception as exc:  # noqa: BLE001
            values[field] = None
            errors[field] = f"{type(exc).__name__}: {exc}"[:200]
    return values, errors, period


def _same(legacy: float | None, library: float | None, tolerance: float) -> bool:
    if legacy is None or library is None:
        return legacy is None and library is None
    return abs(legacy - library) <= tolerance * max(1.0, abs(legacy), abs(library))


def reconcile(library: dict[str, float | None], legacy: dict[str, Any], errors: dict[str, str] | None = None,
              *, spec: dict[str, Any] | None = None) -> tuple[dict[str, float | None], dict[str, Any]]:
    """Values the feature row uses, and the parity record of this comparison.

    ``dual_run``: the library value where it agrees with the old code, else
    the old value. ``library_only`` (after the old code is retired): the
    library value.
    """
    spec = spec or load_spec()
    parity_spec = spec["parity"]
    tolerance = float(parity_spec["relative_tolerance"])
    dual = parity_spec["mode"] == "dual_run"
    chosen: dict[str, float | None] = {}
    mismatches = []
    for field, library_value in library.items():
        if not dual:
            chosen[field] = library_value
            continue
        legacy_value = finite(legacy.get(field))
        if _same(legacy_value, library_value, tolerance):
            chosen[field] = library_value
        else:
            chosen[field] = legacy_value
            mismatches.append({"field": field, "legacy": legacy_value, "library": library_value})
    record = {
        "spec_version": spec["spec_version"], "mode": parity_spec["mode"], "engine": spec["engine"],
        "checked": len(library) if dual else 0, "mismatched": len(mismatches),
        "mismatches": mismatches[:MAX_RECORDED_MISMATCHES], "errors": dict(errors or {}),
    }
    return chosen, record


def merge_parity(*records: dict[str, Any] | None) -> dict[str, Any] | None:
    present = [record for record in records if record]
    if not present:
        return None
    return {
        "spec_version": present[0]["spec_version"], "mode": present[0]["mode"], "engine": present[0]["engine"],
        "checked": sum(record["checked"] for record in present),
        "mismatched": sum(record["mismatched"] for record in present),
        "mismatches": [item for record in present for item in record["mismatches"]][:MAX_RECORDED_MISMATCHES],
        "errors": {field: message for record in present for field, message in record["errors"].items()},
    }


def summarize(rows: Iterable[dict[str, Any]], index_record: dict[str, Any] | None = None) -> dict[str, Any]:
    """Release-level dual-run result for metadata and the standalone validator."""
    spec = load_spec()
    rows = list(rows)
    by_field: dict[str, int] = {}
    examples = []
    checked = mismatched = errored = 0
    for row in rows:
        record = row.get("quant_parity") or {}
        checked += int(record.get("checked") or 0)
        mismatched += int(record.get("mismatched") or 0)
        errored += len(record.get("errors") or {})
        for item in record.get("mismatches") or []:
            by_field[item["field"]] = by_field.get(item["field"], 0) + 1
            if len(examples) < MAX_RECORDED_MISMATCHES:
                examples.append({"symbol": row.get("symbol"), **item})
    index = index_record or {}
    checked += int(index.get("checked") or 0)
    mismatched += int(index.get("mismatched") or 0)
    for item in index.get("mismatches") or []:
        by_field[item["field"]] = by_field.get(item["field"], 0) + 1
        examples.append({"symbol": "VNINDEX", **item})
    return {
        "adr": spec.get("adr"), "spec_version": spec["spec_version"], "mode": spec["parity"]["mode"],
        "engine": spec["engine"], "relative_tolerance": spec["parity"]["relative_tolerance"],
        "production_fields": sum(item["stage"] == "production" for item in spec["fields"]),
        "shadow_fields": [item["field"] for item in spec["fields"] if item["stage"] == "shadow"],
        "rows": len(rows), "checked": checked, "mismatched": mismatched, "library_errors": errored,
        "status": "clean" if checked and not mismatched and not errored else "mismatch" if checked else "not_run",
        "mismatched_by_field": dict(sorted(by_field.items())), "examples": examples[:MAX_RECORDED_MISMATCHES],
    }
