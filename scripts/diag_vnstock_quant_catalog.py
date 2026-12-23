#!/usr/bin/env python3
"""Catalog what vnstock_quant offers next to what Gen 6 uses (diagnostic, read-only).

The probe reads names, signatures, docstrings, metadata objects, closure and
global containers, and the package's own source files (AST only). It computes
no indicator and no ratio, so it does not spend the account's vnstock_quant
compute quota. The only calls it makes are zero-argument functions whose
names say they describe something (list, catalog, available, registry ...),
each with a timeout.

Output: a JSON catalog and a Markdown summary. Nothing is written to the
pipeline's storage.

Usage:
    python scripts/diag_vnstock_quant_catalog.py \
        --output-json comparison/vnstock-quant-catalog.json \
        --output-md comparison/vnstock-quant-catalog.md
"""
from __future__ import annotations

import argparse
import ast
import importlib
import importlib.metadata as metadata
import inspect
import json
import os
import pkgutil
import re
import signal
import sys
import types
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DISTRIBUTIONS = ("vnstock", "vnstock-oapi", "vnstock_quant", "vnai", "pandas", "numpy")
DISCOVERY_NAME = re.compile(
    r"(^|_)(list|lists|catalog|catalogue|available|registry|registered|indicators?|ratios?|"
    r"describe|names|specs?|metadata|info|features|functions|methods|supported|schema)($|_)",
    re.IGNORECASE,
)
# Calls whose names suggest work on data are never made, even with no required argument.
COMPUTE_NAME = re.compile(r"(compute|calculate|calc|run|fetch|download|load|login|update|refresh|train|fit|predict)", re.I)
CODE_STRING = re.compile(r"^(RT|IS|BS|CF|NT|FS|KQ|LC)_[A-Z0-9_]{2,}$")
MAX_ITEMS = 600
MAX_DOC = 4000
CALL_TIMEOUT_SECONDS = 20


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + f"... [+{len(text) - limit} chars]"


def package_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in PACKAGE_DISTRIBUTIONS:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def safe_signature(obj: Any) -> str | None:
    try:
        return str(inspect.signature(obj))
    except (TypeError, ValueError):
        return None


def required_parameters(obj: Any) -> int | None:
    try:
        parameters = inspect.signature(obj).parameters.values()
    except (TypeError, ValueError):
        return None
    return sum(
        1
        for parameter in parameters
        if parameter.default is inspect.Parameter.empty
        and parameter.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    )


def doc_text(obj: Any, limit: int = MAX_DOC) -> str | None:
    try:
        doc = inspect.getdoc(obj)
    except Exception:  # noqa: BLE001 - diagnostic must not stop on odd objects
        doc = None
    return _truncate(doc, limit) if doc else None


def first_line(text: str | None) -> str:
    if not text:
        return ""
    return text.strip().splitlines()[0][:160]


def summarize_value(value: Any, depth: int = 0) -> dict[str, Any]:
    """Describe a value without computing anything: type, size, keys or items."""
    summary: dict[str, Any] = {"type": type(value).__name__}
    try:
        if isinstance(value, dict):
            keys = list(value.keys())
            summary["len"] = len(keys)
            summary["keys"] = [str(key) for key in keys[:MAX_ITEMS]]
            if depth < 1:
                nested: dict[str, Any] = {}
                for key in keys[:MAX_ITEMS]:
                    item = value[key]
                    if isinstance(item, (dict, list, tuple, set, frozenset)):
                        nested[str(key)] = summarize_value(item, depth + 1)
                    elif isinstance(item, (str, int, float, bool)) or item is None:
                        nested[str(key)] = item
                    elif callable(item):
                        nested[str(key)] = {"callable": getattr(item, "__qualname__", type(item).__name__), "signature": safe_signature(item)}
                if nested:
                    summary["values"] = nested
        elif isinstance(value, (list, tuple, set, frozenset)):
            items = list(value)
            summary["len"] = len(items)
            if all(isinstance(item, (str, int, float, bool)) or item is None for item in items):
                summary["items"] = items[:MAX_ITEMS]
            elif depth < 1:
                summary["items"] = [summarize_value(item, depth + 1) for item in items[:50]]
        elif type(value).__name__ == "DataFrame":
            summary["shape"] = list(value.shape)
            summary["columns"] = [str(column) for column in value.columns]
            summary["rows"] = json.loads(value.head(MAX_ITEMS).to_json(orient="records", force_ascii=False, default_handler=str))
        elif type(value).__name__ == "Series":
            summary["len"] = int(len(value))
            summary["items"] = json.loads(value.head(MAX_ITEMS).to_json(force_ascii=False, default_handler=str))
        elif isinstance(value, (str, int, float, bool)) or value is None:
            summary["value"] = value if not isinstance(value, str) else _truncate(value, MAX_DOC)
        else:
            summary["repr"] = _truncate(repr(value), 500)
    except Exception as exc:  # noqa: BLE001
        summary["error"] = f"{type(exc).__name__}: {exc}"
    return summary


def is_registry_like(value: Any) -> bool:
    """A container with at least five string keys or items (indicator or ratio names)."""
    try:
        if isinstance(value, dict):
            return sum(isinstance(key, str) for key in value) >= 5
        if isinstance(value, (list, tuple, set, frozenset)):
            return sum(isinstance(item, str) for item in value) >= 5
    except Exception:  # noqa: BLE001
        return False
    return False


def describe_member(name: str, obj: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {"name": name, "kind": type(obj).__name__}
    if inspect.isclass(obj):
        entry["kind"] = "class"
        entry["signature"] = safe_signature(obj)
        entry["doc"] = doc_text(obj)
        methods = []
        for method_name, method in inspect.getmembers(obj):
            if method_name.startswith("_") and method_name != "__init__":
                continue
            if callable(method):
                methods.append({"name": method_name, "signature": safe_signature(method), "doc": doc_text(method, 600)})
            elif is_registry_like(method):
                methods.append({"name": method_name, "container": summarize_value(method)})
        entry["members"] = methods
    elif callable(obj):
        entry["kind"] = "callable"
        entry["signature"] = safe_signature(obj)
        entry["doc"] = doc_text(obj)
        entry["module"] = getattr(obj, "__module__", None)
    else:
        entry["value"] = summarize_value(obj)
    return entry


def hidden_containers(obj: Any, owner: str) -> list[dict[str, Any]]:
    """Registry-like containers reachable from a function's closure, globals and defaults."""
    found: list[dict[str, Any]] = []
    target = getattr(obj, "__wrapped__", obj)
    for label, source in (("closure", getattr(target, "__closure__", None)),):
        for index, cell in enumerate(source or ()):
            try:
                value = cell.cell_contents
            except ValueError:
                continue
            if is_registry_like(value):
                found.append({"owner": owner, "where": f"{label}[{index}]", "container": summarize_value(value)})
    defaults = getattr(target, "__defaults__", None) or ()
    for index, value in enumerate(defaults):
        if is_registry_like(value):
            found.append({"owner": owner, "where": f"defaults[{index}]", "container": summarize_value(value)})
    module_globals = getattr(target, "__globals__", None) or {}
    for global_name, value in list(module_globals.items()):
        if global_name.startswith("__") or isinstance(value, types.ModuleType):
            continue
        if is_registry_like(value):
            found.append({"owner": owner, "where": f"globals.{global_name}", "container": summarize_value(value)})
    return found


@contextmanager
def time_limit(seconds: int) -> Iterator[None]:
    if not hasattr(signal, "SIGALRM"):
        yield
        return

    def _raise(_signum: int, _frame: Any) -> None:
        raise TimeoutError(f"call exceeded {seconds}s")

    previous = signal.signal(signal.SIGALRM, _raise)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def discovery_call(name: str, obj: Any) -> dict[str, Any] | None:
    """Call a zero-argument describing function; never a compute-like one."""
    short = name.rsplit(".", 1)[-1]
    if short.startswith("_") or not DISCOVERY_NAME.search(short) or COMPUTE_NAME.search(short):
        return None
    if inspect.isclass(obj) or required_parameters(obj) != 0:
        return None
    try:
        with time_limit(CALL_TIMEOUT_SECONDS), quiet_argv():
            result = obj()
    except BaseException as exc:  # noqa: BLE001
        if isinstance(exc, KeyboardInterrupt):
            raise
        return {"name": name, "error": f"{type(exc).__name__}: {_truncate(str(exc), 300)}"}
    return {"name": name, "result": summarize_value(result)}


CLI_MODULE = re.compile(r"(^|\.)(__main__|cli|_cli|main|console|commands?)($|\.)")


@contextmanager
def quiet_argv() -> Iterator[None]:
    """Some modules parse sys.argv when imported (CLI entry points); give them none."""
    previous = sys.argv
    sys.argv = [previous[0] if previous else "catalog-probe"]
    try:
        yield
    finally:
        sys.argv = previous


def walk_modules(package: types.ModuleType) -> tuple[list[types.ModuleType], list[dict[str, str]]]:
    modules = [package]
    errors: list[dict[str, str]] = []
    paths = getattr(package, "__path__", None)
    if not paths:
        return modules, errors
    for info in pkgutil.walk_packages(paths, package.__name__ + ".", onerror=lambda name: errors.append({"module": name, "error": "walk error"})):
        relative = info.name[len(package.__name__) + 1:]
        if CLI_MODULE.search(relative):
            errors.append({"module": info.name, "error": "skipped: command-line module"})
            continue
        try:
            with quiet_argv():
                modules.append(importlib.import_module(info.name))
        except BaseException as exc:  # noqa: BLE001 - SystemExit from an import must not end the probe
            if isinstance(exc, KeyboardInterrupt):
                raise
            errors.append({"module": info.name, "error": f"{type(exc).__name__}: {_truncate(str(exc), 300)}"})
    return modules, errors


def inspect_modules(modules: list[types.ModuleType], root: str, call_discovery: bool) -> dict[str, Any]:
    api: dict[str, Any] = {}
    containers: list[dict[str, Any]] = []
    calls: list[dict[str, Any]] = []
    seen_functions: set[int] = set()
    for module in modules:
        module_entry: dict[str, Any] = {"file": getattr(module, "__file__", None), "all": None, "members": []}
        exported = getattr(module, "__all__", None)
        if isinstance(exported, (list, tuple)):
            module_entry["all"] = [str(name) for name in exported]
        try:
            members = inspect.getmembers(module)
        except Exception as exc:  # noqa: BLE001
            module_entry["error"] = f"{type(exc).__name__}: {exc}"
            members = []
        for name, obj in members:
            if name.startswith("_") and name not in ("__version__",):
                continue
            if isinstance(obj, types.ModuleType):
                if obj.__name__.startswith(root):
                    module_entry["members"].append({"name": name, "kind": "module", "target": obj.__name__})
                continue
            owner_module = getattr(obj, "__module__", "") or ""
            defined_here = owner_module.startswith(root) or not callable(obj)
            if not defined_here and not is_registry_like(obj):
                continue
            entry = describe_member(name, obj)
            module_entry["members"].append(entry)
            qualified = f"{module.__name__}.{name}"
            if is_registry_like(obj):
                containers.append({"owner": qualified, "where": "attribute", "container": summarize_value(obj)})
            if callable(obj) and not inspect.isclass(obj) and id(obj) not in seen_functions:
                seen_functions.add(id(obj))
                containers.extend(hidden_containers(obj, qualified))
                if call_discovery:
                    result = discovery_call(qualified, obj)
                    if result:
                        calls.append(result)
        api[module.__name__] = module_entry
    return {"api": api, "containers": dedupe_containers(containers), "discovery_calls": calls}


def dedupe_containers(containers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in containers:
        container = entry["container"]
        signature = json.dumps(container.get("keys") or container.get("items"), sort_keys=True, default=str)
        if signature in seen:
            continue
        seen.add(signature)
        unique.append(entry)
    return unique


def _string_items(node: ast.AST) -> list[str] | None:
    if isinstance(node, ast.Dict):
        keys = [key.value for key in node.keys if isinstance(key, ast.Constant) and isinstance(key.value, str)]
        return keys if len(keys) >= 3 else None
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        items = [item.value for item in node.elts if isinstance(item, ast.Constant) and isinstance(item.value, str)]
        return items if len(items) >= 3 else None
    return None


def scan_source_text(text: str, filename: str) -> dict[str, Any]:
    """AST view of one source file: functions, decorator registrations, string containers, codes."""
    result: dict[str, Any] = {"file": filename, "functions": [], "registrations": [], "containers": [], "codes": []}
    if "pyarmor" in text.lower() or "__pyarmor__" in text:
        result["obfuscated"] = True
    try:
        tree = ast.parse(text, filename=filename)
    except SyntaxError as exc:
        result["parse_error"] = str(exc)
        return result
    codes: set[str] = set()
    decorator_ids = {
        id(decorator)
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        for decorator in node.decorator_list
    }
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                result["functions"].append({"name": node.name, "args": [arg.arg for arg in node.args.args + node.args.kwonlyargs]})
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call):
                    strings = [arg.value for arg in decorator.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)]
                    strings += [kw.value.value for kw in decorator.keywords if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str)]
                    if strings:
                        result["registrations"].append({"decorator": ast.unparse(decorator.func), "function": node.name, "strings": strings})
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = node.value
            if value is None:
                continue
            items = _string_items(value)
            if items:
                names = [ast.unparse(target) for target in targets]
                result["containers"].append({"name": ", ".join(names), "line": node.lineno, "len": len(items), "items": items[:MAX_ITEMS]})
        elif isinstance(node, ast.Call) and id(node) not in decorator_ids:
            func_name = ast.unparse(node.func)
            if re.search(r"register|add_indicator|add_ratio|define", func_name, re.I):
                strings = [arg.value for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)]
                if strings:
                    result["registrations"].append({"call": func_name, "line": node.lineno, "strings": strings[:20]})
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and CODE_STRING.match(node.value):
            codes.add(node.value)
    result["codes"] = sorted(codes)
    return result


def scan_package_files(package_dir: Path) -> dict[str, Any]:
    suffixes: Counter[str] = Counter()
    files: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    for path in sorted(package_dir.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        suffix = path.suffix or "(none)"
        suffixes[suffix] += 1
        relative = str(path.relative_to(package_dir))
        files.append({"path": relative, "bytes": path.stat().st_size})
        if suffix == ".py":
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                sources.append({"file": relative, "read_error": str(exc)})
                continue
            sources.append(scan_source_text(text, relative))
    return {"directory": str(package_dir), "suffix_counts": dict(suffixes), "files": files, "sources": sources}


def gen6_usage(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """What the repository calls from vnstock_quant, read from its own source."""
    usage: dict[str, Any] = {"ta_compute_specs": {}, "ratio_ids": [], "attribute_calls": {}}
    quant_file = repo_root / "scripts" / "vnstock6_quant.py"
    if quant_file.exists():
        tree = ast.parse(quant_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "RATIO_IDS" for target in node.targets):
                usage["ratio_ids"] = [item.value for item in getattr(node.value, "elts", []) if isinstance(item, ast.Constant)]
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "specs" for target in node.targets) and isinstance(node.value, ast.Dict):
                for key, value in zip(node.value.keys, node.value.values):
                    if isinstance(key, ast.Constant) and isinstance(value, ast.Tuple) and value.elts and isinstance(value.elts[0], ast.Constant):
                        usage["ta_compute_specs"][key.value] = {"name": value.elts[0].value, "params": ast.unparse(value.elts[1]) if len(value.elts) > 1 else "{}"}
    pattern = re.compile(r"\b(ta|fa)\.([A-Za-z_][A-Za-z0-9_]*)")
    for path in sorted((repo_root / "scripts").glob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if "vnstock_quant" not in text:
            continue
        calls = sorted({f"{module}.{name}" for module, name in pattern.findall(text)})
        if calls:
            usage["attribute_calls"][path.name] = calls
    return usage


def compare_usage(catalog: dict[str, Any], usage: dict[str, Any]) -> dict[str, Any]:
    """Match used names against every registry-like container that holds at least one of them."""
    used_ta = {spec["name"].lower() for spec in usage.get("ta_compute_specs", {}).values()}
    used_ratios = {code.upper() for code in usage.get("ratio_ids", [])}
    candidates: list[tuple[str, list[str]]] = []
    for entry in catalog.get("runtime", {}).get("containers", []):
        container = entry["container"]
        names = [str(name) for name in (container.get("keys") or container.get("items") or []) if isinstance(name, (str, int))]
        candidates.append((f"{entry['owner']}:{entry['where']}", names))
    for call in catalog.get("runtime", {}).get("discovery_calls", []):
        result = call.get("result") or {}
        names = [str(name) for name in (result.get("keys") or result.get("items") or []) if isinstance(name, (str, int))]
        for row in result.get("rows") or []:
            for field in ("name", "id", "code", "indicator", "ratio_id"):
                if isinstance(row, dict) and isinstance(row.get(field), str):
                    names.append(row[field])
        candidates.append((f"call:{call['name']}", names))
    for source in catalog.get("sources", {}).get("sources", []):
        for container in source.get("containers", []):
            candidates.append((f"source:{source['file']}:{container['name']}", [str(item) for item in container.get("items", [])]))
        registered = [string for registration in source.get("registrations", []) for string in registration.get("strings", [])]
        if registered:
            candidates.append((f"source:{source['file']}:registrations", registered))
    ta_matches = []
    ratio_matches = []
    for label, names in candidates:
        lowered = {name.lower() for name in names}
        if used_ta & lowered:
            ta_matches.append({"container": label, "len": len(lowered), "used": sorted(used_ta & lowered), "unused": sorted(lowered - used_ta)})
        uppered = {name.upper() for name in names}
        if used_ratios & uppered:
            ratio_matches.append({"container": label, "len": len(uppered), "used": sorted(used_ratios & uppered), "unused": sorted(uppered - used_ratios)})
    all_codes = sorted({code for source in catalog.get("sources", {}).get("sources", []) for code in source.get("codes", [])})
    return {
        "used_ta": sorted(used_ta),
        "used_ratio_ids": sorted(used_ratios),
        "ta_registry_candidates": sorted(ta_matches, key=lambda row: -row["len"]),
        "ratio_registry_candidates": sorted(ratio_matches, key=lambda row: -row["len"]),
        "ratio_like_codes_in_source": all_codes,
        "ratio_like_codes_unused": [code for code in all_codes if code.startswith("RT_") and code not in used_ratios],
    }


def build_catalog(package_name: str, call_discovery: bool) -> dict[str, Any]:
    catalog: dict[str, Any] = {"schema_version": 1, "package": package_name, "versions": package_versions(), "python": sys.version.split()[0]}
    try:
        with quiet_argv():
            package = importlib.import_module(package_name)
    except BaseException as exc:  # noqa: BLE001
        if isinstance(exc, KeyboardInterrupt):
            raise
        catalog["import_error"] = f"{type(exc).__name__}: {exc}"
        return catalog
    modules, errors = walk_modules(package)
    catalog["module_import_errors"] = errors
    catalog["runtime"] = inspect_modules(modules, package_name, call_discovery)
    package_file = getattr(package, "__file__", None)
    if package_file:
        catalog["sources"] = scan_package_files(Path(package_file).resolve().parent)
    catalog["gen6_usage"] = gen6_usage()
    catalog["comparison"] = compare_usage(catalog, catalog["gen6_usage"])
    return catalog


def _md_escape(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_markdown(catalog: dict[str, Any]) -> str:
    lines = [f"# {catalog['package']} catalog", ""]
    lines.append("Versions: " + ", ".join(f"{name} {version}" for name, version in catalog.get("versions", {}).items()))
    lines.append("")
    if catalog.get("import_error"):
        lines += [f"Import error: `{catalog['import_error']}`", ""]
        return "\n".join(lines)
    sources = catalog.get("sources", {})
    obfuscated = sum(bool(source.get("obfuscated")) for source in sources.get("sources", []))
    lines.append(f"Package files by suffix: {sources.get('suffix_counts')}; .py files that look obfuscated: {obfuscated}")
    if catalog.get("module_import_errors"):
        lines.append(f"Module import errors: {len(catalog['module_import_errors'])}")
    lines += ["", "## Public API", "", "| Module | Name | Kind | Signature | Doc |", "|---|---|---|---|---|"]
    for module_name, module in catalog["runtime"]["api"].items():
        for member in module["members"]:
            if member.get("kind") == "module":
                continue
            lines.append(f"| {module_name} | {member['name']} | {member['kind']} | `{_md_escape(member.get('signature') or '')}` | {_md_escape(first_line(member.get('doc')))} |")
            for method in member.get("members", []) or []:
                lines.append(f"| {module_name} | {member['name']}.{method['name']} | method | `{_md_escape(method.get('signature') or '')}` | {_md_escape(first_line(method.get('doc')))} |")
    lines += ["", "## Describing calls", ""]
    for call in catalog["runtime"]["discovery_calls"]:
        result = call.get("result") or {}
        size = result.get("len") or (result.get("shape") or [None])[0]
        lines.append(f"- `{call['name']}()` → {call.get('error') or result.get('type')} (size {size})")
    lines += ["", "## Registry-like containers", ""]
    for entry in catalog["runtime"]["containers"]:
        container = entry["container"]
        names = container.get("keys") or container.get("items") or []
        lines.append(f"- `{entry['owner']}` {entry['where']} ({container.get('len')}): {', '.join(map(str, names[:200]))}")
    for source in sources.get("sources", []):
        for container in source.get("containers", []):
            lines.append(f"- source `{source['file']}:{container['line']}` {container['name']} ({container['len']}): {', '.join(container['items'][:200])}")
        grouped: dict[str, list[str]] = {}
        for registration in source.get("registrations", []):
            grouped.setdefault(registration.get("decorator") or registration.get("call") or "?", []).extend(registration["strings"])
        for label, strings in grouped.items():
            lines.append(f"- source `{source['file']}` registrations via {label} ({len(strings)}): {', '.join(strings)}")
    comparison = catalog.get("comparison", {})
    lines += ["", "## Used by this repository vs available", ""]
    lines.append(f"- `ta.compute` names used: {', '.join(comparison.get('used_ta', []))}")
    lines.append(f"- ratio ids used: {', '.join(comparison.get('used_ratio_ids', []))}")
    for row in comparison.get("ta_registry_candidates", [])[:5]:
        lines.append(f"- TA container `{row['container']}` ({row['len']}): unused {len(row['unused'])}: {', '.join(row['unused'])}")
    for row in comparison.get("ratio_registry_candidates", [])[:5]:
        lines.append(f"- Ratio container `{row['container']}` ({row['len']}): unused {len(row['unused'])}: {', '.join(row['unused'])}")
    codes = comparison.get("ratio_like_codes_unused", [])
    lines.append(f"- RT_ codes in source not used here ({len(codes)}): {', '.join(codes)}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--package", default="vnstock_quant")
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--output-md", type=Path, required=True)
    parser.add_argument("--no-discovery-calls", action="store_true", help="Only read attributes; call nothing")
    args = parser.parse_args(argv)
    os.environ.setdefault("PAGER", "cat")
    catalog = build_catalog(args.package, call_discovery=not args.no_discovery_calls)
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(catalog, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    markdown = render_markdown(catalog)
    args.output_md.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 1 if catalog.get("import_error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
