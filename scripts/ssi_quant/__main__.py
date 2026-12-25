"""Command line for the ssi_quant catalogue (ADR-038).

    python -m scripts.ssi_quant list [--group ta] [--status implemented] [--search rsi]
    python -m scripts.ssi_quant describe ta.rsi
    python -m scripts.ssi_quant compute ta.rsi --symbol HPG [--param length=21] [--last 5]
    python -m scripts.ssi_quant catalog --write | --check
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Sequence

from scripts.ssi_quant import registry as q


def _value(text: str) -> Any:
    """``--param`` value: JSON when it parses (numbers, true, lists), else the text."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _params(items: Sequence[str]) -> dict[str, Any]:
    out = {}
    for item in items:
        if "=" not in item:
            raise q.QuantError(q.PARAM, f"--param {item!r} phải có dạng tên=giá_trị")
        key, value = item.split("=", 1)
        out[key.strip()] = _value(value.strip())
    return out


def _tail(result: Any, last: int) -> Any:
    if isinstance(result, dict) and all(isinstance(value, list) for value in result.values()):
        return {key: value[-last:] for key, value in result.items()}
    if isinstance(result, list) and len(result) > last:
        return result[-last:]
    return result


def cmd_list(args: argparse.Namespace) -> int:
    needle = (args.search or "").lower()
    for item in q.catalog(group=args.group, status=args.status):
        text = " ".join(str(item.get(key, "")) for key in ("id", "title", "title_en", "plain", "category", "summary")).lower()
        if needle and needle not in text:
            continue
        summary = item.get("title") or item.get("summary", "")
        print(f"{item['id']:<38} {item['status']:<12} {item['parity']['status']:<14} {summary[:90]}")
    return 0


def cmd_describe(args: argparse.Namespace) -> int:
    print(json.dumps(q.describe(args.id), ensure_ascii=False, indent=1))
    return 0


def cmd_compute(args: argparse.Namespace) -> int:
    data = q.ssi_data(args.symbol, release=args.release, as_of=args.as_of)
    result = q.compute(args.id, data, **_params(args.param or []))
    print(json.dumps({
        "id": args.id, "symbol": data.symbol, "release_id": data.release_id, "last_date": data.last_date,
        "params": _params(args.param or []), "result": q._jsonable(_tail(result, args.last)),
    }, ensure_ascii=False, indent=1))
    return 0


def cmd_catalog(args: argparse.Namespace) -> int:
    text = q.catalog_text()
    if args.write:
        q.CATALOG_PATH.write_text(text, encoding="utf-8")
        print(f"wrote {q.CATALOG_PATH.relative_to(q.ROOT)} ({len(text.encode('utf-8'))} bytes)")
        return 0
    current = q.CATALOG_PATH.read_text(encoding="utf-8") if q.CATALOG_PATH.exists() else ""
    if current != text:
        print("foundation/quant/catalog.json is stale: run python -m scripts.ssi_quant catalog --write", file=sys.stderr)
        return 1
    print("catalog up to date")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.ssi_quant", description="SSI quant catalogue")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list", help="list functions")
    p.add_argument("--group", choices=list(q.GROUP_LABEL))
    p.add_argument("--status", choices=list(q.STATUS_LABELS))
    p.add_argument("--search")
    p.set_defaults(run=cmd_list)
    p = sub.add_parser("describe", help="everything known about one function")
    p.add_argument("id")
    p.set_defaults(run=cmd_describe)
    p = sub.add_parser("compute", help="run one function on SSI data of one symbol")
    p.add_argument("id")
    p.add_argument("--symbol", required=True)
    p.add_argument("--release")
    p.add_argument("--as-of", dest="as_of")
    p.add_argument("--param", action="append", metavar="NAME=VALUE")
    p.add_argument("--last", type=int, default=5)
    p.set_defaults(run=cmd_compute)
    p = sub.add_parser("catalog", help="write or check foundation/quant/catalog.json")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    p.set_defaults(run=cmd_catalog)
    args = parser.parse_args(argv)
    try:
        return int(args.run(args))
    except q.QuantError as exc:
        print(json.dumps(exc.to_dict(), ensure_ascii=False), file=sys.stderr)
        return 2
    except BrokenPipeError:  # output piped into head/less that closed early
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
