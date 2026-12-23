"""Read-only spec probe of vnstock_quant for the SSI quant foundation (ADR-035).

Collects what the package itself publishes about each function, so SSI can
re-implement the calculations without vnstock:

* licence metadata and licence files of vnstock_quant, vnstock, vnstock-oapi;
* the sponsor entitlement (tier, allowance, release lifetime) before and
  after the describing calls, and before and after one tiny computation, to
  measure what a computation costs against the allowance;
* ``fa.describe`` for every ratio, ``fa.profiles``, ``ta.schema``,
  ``features.card`` and the full catalog tables;
* full docstrings and signatures of every public function, class and method;
* the official CLI's JSON answers for ``catalog <group> [name]``,
  ``tools [name]`` and ``example <topic>`` (never ``--run`` and never
  ``call``);
* text files of the installed vnstock packages that name financial
  statement line codes, with the provider-key to line-code pairs found in
  them, so the FHSC field map can be checked against the vendor's own map.

It never runs a computation other than the single quota measurement, never
logs in and never writes outside ``--output``. CI only: it imports
vnstock_quant, so it is outside the SSI runtime boundary.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib
import importlib.metadata as metadata
import inspect
import io
import json
import math
import pkgutil
import re
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

PACKAGE = "vnstock_quant"
DISTRIBUTIONS = ("vnstock_quant", "vnstock-quant", "vnstock", "vnstock-oapi", "vnstock_oapi")
CLI_MODULE = re.compile(r"(^|\.)(__main__|cli|_cli|main|console|commands?|tui)($|\.)")
SKIP_MODULE = re.compile(r"\.chart($|\.)")
LICENCE_FILE = re.compile(r"(licen[cs]e|copying|notice|eula|terms)", re.I)
LINE_CODE = re.compile(r"\b(?:BS|IS|CF|NT)_[A-Z0-9_]{3,}\b")
PAIR_KEY_CODE = re.compile(r"""['"]([a-z0-9_]{4,})['"]\s*[:=,]\s*['"]((?:BS|IS|CF|NT)_[A-Z0-9_]{3,})['"]""")
PAIR_CODE_KEY = re.compile(r"""['"]((?:BS|IS|CF|NT)_[A-Z0-9_]{3,})['"]\s*[:=,]\s*['"]([a-z0-9_]{4,})['"]""")
TEXT_SUFFIXES = {".py", ".pyi", ".json", ".yaml", ".yml", ".toml", ".csv", ".tsv", ".txt", ".md"}
CATALOG_GROUPS = ("ta", "fa", "risk", "features", "micro", "portfolio", "backtest")
EXAMPLE_TOPICS = ("ta", "risk", "features", "portfolio", "valuation", "backtest", "micro", "prices", "json", "data", "fa")
TIME_LIMIT = 30


def jsonable(value: Any, depth: int = 0) -> Any:
    """Plain JSON for DataFrames, Series, numpy scalars and containers."""
    if depth > 12:
        return repr(value)[:2000]
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    to_dict = getattr(value, "to_dict", None)
    columns = getattr(value, "columns", None)
    if callable(to_dict) and columns is not None:
        records = []
        for row in value.to_dict(orient="records"):
            records.append({str(key): jsonable(item, depth + 1) for key, item in row.items()})
        return {"columns": [str(column) for column in columns], "rows": records}
    if callable(to_dict) and hasattr(value, "index"):
        return {str(key): jsonable(item, depth + 1) for key, item in value.to_dict().items()}
    item = getattr(value, "item", None)
    if callable(item) and getattr(value, "shape", None) == ():
        try:
            return jsonable(item(), depth + 1)
        except Exception:  # noqa: BLE001
            return repr(value)[:2000]
    if isinstance(value, dict):
        return {str(key): jsonable(item, depth + 1) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [jsonable(item, depth + 1) for item in value]
    if isinstance(value, float) or type(value).__name__.startswith("float"):
        try:
            number = float(value)
            return number if math.isfinite(number) else None
        except Exception:  # noqa: BLE001
            pass
    return repr(value)[:2000]


@contextlib.contextmanager
def time_limit(seconds: int):
    def handler(signum, frame):  # noqa: ARG001
        raise TimeoutError(f"timed out after {seconds}s")

    previous = signal.signal(signal.SIGALRM, handler)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


@contextlib.contextmanager
def quiet_argv():
    saved = sys.argv
    sys.argv = [saved[0] if saved else "probe"]
    try:
        yield
    finally:
        sys.argv = saved


def guarded(function: Callable[[], Any]) -> dict[str, Any]:
    started = time.monotonic()
    try:
        with quiet_argv(), time_limit(TIME_LIMIT), contextlib.redirect_stdout(io.StringIO()):
            value = function()
        return {"ok": True, "value": jsonable(value), "seconds": round(time.monotonic() - started, 3)}
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:2000], "seconds": round(time.monotonic() - started, 3)}


def licences() -> dict[str, Any]:
    found: dict[str, Any] = {}
    for name in DISTRIBUTIONS:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        key = dist.metadata.get("Name", name)
        if key in found:
            continue
        meta = dist.metadata
        entry: dict[str, Any] = {
            "version": dist.version,
            "license": meta.get("License"),
            "license_expression": meta.get("License-Expression"),
            "license_files": meta.get_all("License-File") or [],
            "classifiers": [item for item in (meta.get_all("Classifier") or []) if "icen" in item],
            "home_page": meta.get("Home-page"),
            "project_urls": meta.get_all("Project-URL") or [],
            "summary": meta.get("Summary"),
            "files": {},
        }
        for file in dist.files or []:
            if LICENCE_FILE.search(Path(str(file)).name):
                try:
                    entry["files"][str(file)] = Path(file.locate()).read_text(encoding="utf-8", errors="replace")[:40000]
                except OSError as exc:
                    entry["files"][str(file)] = f"unreadable: {exc}"
        found[key] = entry
    return found


def import_quietly(name: str) -> Any:
    with quiet_argv(), contextlib.redirect_stdout(io.StringIO()):
        return importlib.import_module(name)


def walk_modules(root: Any) -> tuple[dict[str, Any], dict[str, str]]:
    modules, errors = {root.__name__: root}, {}
    for info in pkgutil.walk_packages(getattr(root, "__path__", []), prefix=root.__name__ + "."):
        if CLI_MODULE.search(info.name) or SKIP_MODULE.search(info.name):
            errors[info.name] = "skipped"
            continue
        try:
            modules[info.name] = import_quietly(info.name)
        except BaseException as exc:  # noqa: BLE001
            if isinstance(exc, KeyboardInterrupt):
                raise
            errors[info.name] = f"{type(exc).__name__}: {exc}"[:500]
    return modules, errors


def signature_text(obj: Any) -> str | None:
    try:
        return str(inspect.signature(obj))
    except (TypeError, ValueError):
        return None


def docstrings(modules: dict[str, Any]) -> dict[str, Any]:
    """Every public callable, class and method with its full docstring."""
    out: dict[str, Any] = {}
    for module_name, module in sorted(modules.items()):
        entries = {}
        for name, obj in sorted(vars(module).items()):
            if name.startswith("_") or not (inspect.isfunction(obj) or inspect.isclass(obj) or inspect.isbuiltin(obj) or callable(obj)):
                continue
            owner = getattr(obj, "__module__", "") or ""
            if not owner.startswith(PACKAGE) and module_name != PACKAGE:
                continue
            entry: dict[str, Any] = {
                "kind": "class" if inspect.isclass(obj) else "callable",
                "defined_in": owner,
                "signature": signature_text(obj),
                "doc": inspect.getdoc(obj),
            }
            if inspect.isclass(obj):
                methods = {}
                for method_name, method in sorted(vars(obj).items()):
                    if method_name.startswith("_") and method_name != "__init__":
                        continue
                    target = getattr(method, "__func__", method)
                    if callable(target) or isinstance(method, property):
                        methods[method_name] = {
                            "signature": signature_text(target) if callable(target) else None,
                            "doc": inspect.getdoc(target if callable(target) else method),
                        }
                entry["methods"] = methods
            entries[name] = entry
        if entries:
            out[module_name] = entries
    return out


def run_cli(args: list[str]) -> dict[str, Any]:
    executable = Path(sys.executable).with_name("vnstock-quant")
    command = [str(executable), *args] if executable.exists() else [sys.executable, "-m", PACKAGE, *args]
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {"args": args, "ok": False, "error": "timeout"}
    text = done.stdout.strip()
    try:
        parsed: Any = json.loads(text)
    except ValueError:
        parsed = None
    return {
        "args": args, "ok": done.returncode == 0, "returncode": done.returncode,
        "json": parsed, "text": None if parsed is not None else text[:20000],
        "stderr": done.stderr.strip()[-2000:] or None,
    }


def cli_answers(names_by_group: dict[str, list[str]], tool_names: list[str]) -> dict[str, Any]:
    jobs: list[list[str]] = [["catalog", group, "--json"] for group in CATALOG_GROUPS]
    jobs += [["catalog", group, name, "--json"] for group, names in names_by_group.items() for name in names]
    jobs += [["tools", "--json"]] + [["tools", name, "--json"] for name in tool_names]
    jobs += [["example", topic, "--json"] for topic in EXAMPLE_TOPICS]
    jobs += [["docs", "--json"], ["status"]]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(run_cli, jobs))
    return {" ".join(result["args"]): result for result in results}


def package_dirs() -> dict[str, Path]:
    dirs: dict[str, Path] = {}
    for name in DISTRIBUTIONS:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        for file in dist.files or []:
            parts = Path(str(file)).parts
            if len(parts) > 1 and not parts[0].endswith((".dist-info", ".data")) and parts[0] != "..":
                root = Path(file.locate()).parents[len(parts) - 2]
                dirs.setdefault(parts[0], root)
    return dirs


def field_map_files() -> dict[str, Any]:
    """Vendor text files that name statement line codes, with the pairs found."""
    hits: dict[str, Any] = {}
    for top, root in package_dirs().items():
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            codes = set(LINE_CODE.findall(text))
            if len(codes) < 5:
                continue
            pairs = sorted({(key, code) for key, code in PAIR_KEY_CODE.findall(text)} | {(key, code) for code, key in PAIR_CODE_KEY.findall(text)})
            hits[f"{top}/{path.relative_to(root).as_posix()}"] = {
                "bytes": path.stat().st_size,
                "distinct_line_codes": len(codes),
                "line_codes": sorted(codes),
                "key_code_pairs": [list(pair) for pair in pairs],
                "mentions_fhsc": "fhsc" in text.lower() or "finhay" in text.lower(),
            }
    return hits


def quota_probe(quant: Any) -> dict[str, Any]:
    """One tiny computation between two entitlement reads: what one call costs."""
    import pandas as pd

    bars = pd.DataFrame({
        "time": pd.date_range("2026-01-05", periods=30, freq="B"),
        "open": [10.0 + i * 0.1 for i in range(30)], "high": [10.5 + i * 0.1 for i in range(30)],
        "low": [9.5 + i * 0.1 for i in range(30)], "close": [10.2 + i * 0.1 for i in range(30)],
        "volume": [1000.0 + 10 * i for i in range(30)],
    })
    before = guarded(lambda: quant.entitlement())
    computed = guarded(lambda: quant.ta.compute(bars, "sma", length=5).tail(3))
    after = guarded(lambda: quant.entitlement())
    return {"before": before, "computed": computed, "after": after}


def build(skip_cli: bool) -> dict[str, Any]:
    report: dict[str, Any] = {"schema_version": 1, "package": PACKAGE, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    report["licences"] = licences()
    quant = import_quietly(PACKAGE)
    for name in ("ta", "fa", "risk", "features", "micro", "portfolio", "backtest", "valuation", "prices"):
        try:
            import_quietly(f"{PACKAGE}.{name}")
        except BaseException as exc:  # noqa: BLE001
            if isinstance(exc, KeyboardInterrupt):
                raise
    report["build_info"] = guarded(lambda: quant.build_info())
    report["entitlement_start"] = guarded(lambda: quant.entitlement())

    catalogs = {group: guarded(lambda group=group: getattr(quant, group).catalog()) for group in CATALOG_GROUPS}
    catalogs["ta.candles"] = guarded(lambda: quant.ta.candles.catalog())
    report["catalogs"] = catalogs
    fa_rows = (catalogs["fa"].get("value") or {}).get("rows") or []
    ratio_ids = [row["id"] for row in fa_rows if row.get("id")]
    report["fa_describe"] = {ratio_id: guarded(lambda ratio_id=ratio_id: quant.fa.describe(ratio_id)) for ratio_id in ratio_ids}
    report["fa_profiles"] = guarded(lambda: quant.fa.profiles())
    report["ta_schema"] = guarded(lambda: quant.ta.schema())
    report["features_card"] = guarded(lambda: quant.features.card())
    listings = {}
    for name in dir(getattr(quant, "backtest", None)):
        if name.startswith("list_") and callable(getattr(quant.backtest, name)):
            listings[name] = guarded(getattr(quant.backtest, name))
    report["backtest_listings"] = listings
    report["entitlement_after_describe"] = guarded(lambda: quant.entitlement())

    modules, errors = walk_modules(quant)
    report["module_errors"] = errors
    report["docstrings"] = docstrings(modules)

    if not skip_cli:
        names_by_group: dict[str, list[str]] = {}
        for group in CATALOG_GROUPS:
            rows = (catalogs[group].get("value") or {}).get("rows") or []
            key = "id" if group == "fa" else "name"
            names_by_group[group] = [str(row[key]) for row in rows if row.get(key)]
        tool_names = names_by_group.get("backtest", []) + names_by_group.get("portfolio", [])
        report["cli"] = cli_answers(names_by_group, tool_names)
    report["entitlement_after_cli"] = guarded(lambda: quant.entitlement())
    report["quota_probe"] = quota_probe(quant)
    report["field_map_files"] = field_map_files()
    return report


def summary(report: dict[str, Any]) -> dict[str, Any]:
    describe = report.get("fa_describe", {})
    cli = report.get("cli", {})
    maps = report.get("field_map_files", {})
    return {
        "licences": {name: {"version": entry.get("version"), "license": entry.get("license"), "license_expression": entry.get("license_expression"), "files": sorted(entry.get("files", {}))} for name, entry in report.get("licences", {}).items()},
        "entitlement_start": report.get("entitlement_start"),
        "entitlement_after_describe": report.get("entitlement_after_describe"),
        "entitlement_after_cli": report.get("entitlement_after_cli"),
        "quota_probe": report.get("quota_probe"),
        "fa_describe_ok": sum(1 for value in describe.values() if value.get("ok")),
        "fa_describe_total": len(describe),
        "docstring_modules": len(report.get("docstrings", {})),
        "docstring_entries": sum(len(entries) for entries in report.get("docstrings", {}).values()),
        "cli_ok": sum(1 for value in cli.values() if value.get("ok")),
        "cli_total": len(cli),
        "field_map_files": {path: {"codes": value["distinct_line_codes"], "pairs": len(value["key_code_pairs"]), "fhsc": value["mentions_fhsc"]} for path, value in maps.items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--skip-cli", action="store_true")
    args = parser.parse_args()
    try:
        report = build(args.skip_cli)
    except ImportError as exc:
        print(json.dumps({"error": f"IMPORT_FAILED: {exc}"}))
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=1), encoding="utf-8")
    print(json.dumps(summary(report), ensure_ascii=False, sort_keys=True, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
