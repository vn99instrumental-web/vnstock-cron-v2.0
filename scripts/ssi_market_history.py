"""One compact price-history file in place of the daily bars of every old SSI raw release.

``ssi_raw_features.load_ssi_market_history_through`` reads the daily bars of every release ever
collected, so no old release can leave ``main`` without changing the indicators. This module
folds the releases before a cutoff into one immutable file, and reads history as that file plus
the releases after it. The result must equal the full read exactly, value by value.

Nothing in production calls it: it is run by hand, beside the current reader.

    python -m scripts.ssi_market_history build --keep-sessions 20
    python -m scripts.ssi_market_history compare --keep-sessions 15 --raw-release-id <id>

``compare`` never touches the repository. It copies the releases a cleanup would keep to a
temporary folder, calculates and scores every symbol there, and compares with today's way.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Iterable
from unittest.mock import patch

from scripts import ssi_raw_features as features
from scripts.ssi_raw_store import (
    ENDPOINTS, GIT_BLOB_SAFETY_BYTES, RAW_ROOT, RELEASE_RE, content_hash, read_dataset,
    resolve_market_session, verified_manifest, verify_release,
)

FOLDER = "market-history"
NAMESPACE = "ssi-independent-market-history"
ID_RE = re.compile(r"^market-history-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")
DATA_NAME = "daily-bars.jsonl.gz"
INDEX_SYMBOL = "VNINDEX"
# v5.0 needs the order books of the 15 newest sessions (docs/DATA_RETENTION.md).
MINIMUM_KEEP_SESSIONS = 15
DEFAULT_KEEP_SESSIONS = 20

Bars = dict[str, dict[str, dict[str, Any]]]
IndexBars = dict[str, dict[str, Any]]


def release_dirs(raw_root: Path) -> list[Path]:
    """Releases in collection order; their IDs start with the collection time."""
    return [path.parent for path in sorted((raw_root / "releases").glob("*/manifest.json"))]


def add_release(equity: Bars, index: IndexBars, release_dir: Path) -> None:
    """Lay one release over the history: its bar replaces an older one of the same day."""
    verified_manifest(release_dir)
    if (release_dir / ENDPOINTS["ohlcv"][1]).exists():
        for envelope in read_dataset(release_dir, ENDPOINTS["ohlcv"][1]):
            symbol = str(envelope.get("symbol") or "").upper()
            for row in features._normalized_ohlcv(
                list(envelope.get("rows") or []), "9999-12-31", price_divisor=1000.0,
            ):
                equity.setdefault(symbol, {})[row["date"]] = row
    if (release_dir / ENDPOINTS["index_ohlcv"][1]).exists():
        for envelope in read_dataset(release_dir, ENDPOINTS["index_ohlcv"][1]):
            for row in features._normalized_ohlcv(list(envelope.get("rows") or []), "9999-12-31"):
                index[row["date"]] = row


def _sorted_rows(dated: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [dated[day] for day in sorted(dated)]


def covered_releases(raw_root: Path, keep_sessions: int) -> list[Path]:
    """The releases collected before the first release of the ``keep_sessions`` newest sessions."""
    if keep_sessions < MINIMUM_KEEP_SESSIONS:
        raise ValueError(f"SSI_MARKET_HISTORY_KEEP_BELOW_MINIMUM:{keep_sessions}<{MINIMUM_KEEP_SESSIONS}")
    releases = release_dirs(raw_root)
    session = {path: str(resolve_market_session(path, verified_manifest(path))["market_signal_date"]) for path in releases}
    kept = set(sorted(set(session.values()))[-keep_sessions:])
    first = next((position for position, path in enumerate(releases) if session[path] in kept), 0)
    return releases[:first]


def build(raw_root: Path, covered: Iterable[Path], output: Path | None = None) -> dict[str, Any]:
    """Fold ``covered`` into one file under ``output`` and point ``current.json`` at it.

    Releases already folded into the current file stay covered, even once they left ``main``."""
    output = output or raw_root / FOLDER
    covered = sorted(covered, key=lambda path: path.name)
    equity: Bars = {}
    index: IndexBars = {}
    hashes: dict[str, str] = {}
    previous = load_current(output)
    if previous:
        manifest, equity, index = previous
        hashes = dict(manifest["covered_releases"])
        older = [path.name for path in covered if path.name <= manifest["through_release_id"] and path.name not in hashes]
        if older:
            raise RuntimeError(f"SSI_MARKET_HISTORY_LATE_RELEASE:{older[0]}")
        covered = [path for path in covered if path.name not in hashes]
    if not covered:
        raise RuntimeError("SSI_MARKET_HISTORY_NOTHING_TO_FOLD")
    for path in covered:
        add_release(equity, index, path)
        hashes[path.name] = hashlib.sha256((path / "manifest.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    # The file keeps the symbol order of the full read, so both readers return the same object.
    lines = [{"kind": "equity", "symbol": symbol, "rows": _sorted_rows(dated)} for symbol, dated in equity.items()]
    lines.append({"kind": "index", "symbol": INDEX_SYMBOL, "rows": _sorted_rows(index)})
    text = "".join(json.dumps(line, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n" for line in lines)
    body = gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0)
    if len(body) > GIT_BLOB_SAFETY_BYTES:
        raise RuntimeError(f"SSI_MARKET_HISTORY_EXCEEDS_GIT_BLOB_LIMIT:{len(body)}")
    through = max(hashes)
    history_id = f"market-history-{through[:16]}-{content_hash([hashes, hashlib.sha256(body).hexdigest()])[:8]}"
    manifest = {
        "schema_version": 1, "namespace": NAMESPACE, "history_id": history_id, "immutable": True,
        "through_release_id": through, "covered_releases": dict(sorted(hashes.items())),
        "units": {"equity": "kVND", "index": "points", "volume": "shares"},
        "rule": "newest_release_wins_per_symbol_and_day",
        "dataset": {
            "path": DATA_NAME, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
            "symbols": len(equity), "equity_rows": sum(map(len, equity.values())), "index_rows": len(index),
        },
    }
    folder = output / history_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / DATA_NAME).write_bytes(body)
    _write_json(folder / "manifest.json", manifest)
    _write_json(output / "current.json", {"history_id": history_id, "path": f"{history_id}/manifest.json"})
    return manifest


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def load_current(folder: Path) -> tuple[dict[str, Any], Bars, IndexBars] | None:
    """The current file, checked against its manifest; ``None`` when there is none yet."""
    if not (folder / "current.json").exists():
        return None
    history_id = str(json.loads((folder / "current.json").read_text(encoding="utf-8")).get("history_id") or "")
    if not ID_RE.fullmatch(history_id):
        raise ValueError("SSI_MARKET_HISTORY_ID_INVALID")
    root = folder / history_id
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("schema_version"), manifest.get("namespace"), manifest.get("history_id")) != (1, NAMESPACE, history_id):
        raise ValueError("SSI_MARKET_HISTORY_CONTRACT_MISMATCH")
    if manifest.get("dataset", {}).get("path") != DATA_NAME or any(
        path.is_symlink() for path in (folder, root, root / "manifest.json", root / DATA_NAME)
    ):
        raise ValueError("SSI_MARKET_HISTORY_UNSAFE_PATH")
    body = (root / DATA_NAME).read_bytes()
    if len(body) != manifest["dataset"]["bytes"] or hashlib.sha256(body).hexdigest() != manifest["dataset"]["sha256"]:
        raise ValueError("SSI_MARKET_HISTORY_INTEGRITY_MISMATCH")
    equity: Bars = {}
    index: IndexBars = {}
    for text in gzip.decompress(body).splitlines():
        line = json.loads(text)
        dated = {row["date"]: row for row in line["rows"]}
        if line["kind"] == "index":
            index = dated
        else:
            equity[line["symbol"]] = dated
    return manifest, equity, index


def load_market_history_through(release_dir: Path) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    """Same answer as ``load_ssi_market_history_through``, from the compact file and newer releases.

    It never answers with a shortened history. When the file cannot serve the request (the release
    is not newer than the file, or an older release arrived late), every release is read as before;
    if some of those already left ``main``, it stops with an error."""
    raw_root = release_dir.parents[1]
    wanted = [path for path in release_dirs(raw_root) if path.name <= release_dir.name]
    current = load_current(raw_root / FOLDER)
    equity: Bars = {}
    index: IndexBars = {}
    if current:
        manifest, compact_equity, compact_index = current
        through, covered = manifest["through_release_id"], manifest["covered_releases"]
        late = [path.name for path in wanted if path.name <= through and path.name not in covered]
        if release_dir.name >= through and not late:
            equity, index = compact_equity, compact_index
            wanted = [path for path in wanted if path.name > through]
        else:
            present = {path.name for path in wanted}
            missing = [name for name in covered if name <= release_dir.name and name not in present]
            if missing:
                raise RuntimeError(f"SSI_MARKET_HISTORY_RELEASE_ARCHIVED:{missing[0]}:{len(missing)}")
    for path in wanted:
        add_release(equity, index, path)
    return {symbol: _sorted_rows(dated) for symbol, dated in equity.items()}, _sorted_rows(index)


def _differences(left: Any, right: Any, path: str = "") -> list[str]:
    """Paths at which two calculated values differ; numbers must be equal, not close."""
    if isinstance(left, dict) and isinstance(right, dict):
        return [item for key in sorted(set(left) | set(right), key=str) for item in (
            _differences(left[key], right[key], f"{path}.{key}") if key in left and key in right else [f"{path}.{key}"]
        )]
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)) and len(left) == len(right):
        return [item for position, pair in enumerate(zip(left, right))
                for item in _differences(*pair, f"{path}[{position}]")]
    same = left == right or (left != left and right != right)
    return [] if same and type(left) is type(right) else [path]


def _calculate(release_dir: Path) -> dict[str, Any]:
    from scripts import ssi_independent_pipeline as pipeline  # noqa: PLC0415 - only the comparison scores

    config = json.loads(pipeline.CONFIG_PATH.read_text(encoding="utf-8"))
    charts: dict[str, dict[str, Any]] = {}
    session, rows = features.build_feature_rows(release_dir, chart_history=charts)
    scores = pipeline.score_rows(
        rows, config, pipeline.check_profiles(config), pipeline.load_stored_scored_history(session["signal_date"]),
    )
    return {
        "features": {row["symbol"]: row for row in rows}, "charts": charts,
        "scores": {f"{row['scoring_version']}/{row['symbol']}": row for row in scores},
    }


def compare(raw_root: Path, raw_release_id: str, keep_sessions: int) -> dict[str, Any]:
    """Score one release today's way and from what a cleanup would leave; list every difference."""
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError("SSI_MARKET_HISTORY_RELEASE_ID_INVALID")
    release_dir = raw_root / "releases" / raw_release_id
    verify_release(release_dir)
    covered = covered_releases(raw_root, keep_sessions)
    if covered and raw_release_id <= covered[-1].name:
        raise ValueError(f"SSI_MARKET_HISTORY_RELEASE_WOULD_BE_ARCHIVED:{raw_release_id}")
    with tempfile.TemporaryDirectory(prefix="ssi-market-history-") as temp:
        cleaned = Path(temp).resolve() / "raw"
        gone = {path.name for path in covered}
        for path in release_dirs(raw_root):
            if path.name not in gone and path.name <= raw_release_id:
                shutil.copytree(path, cleaned / "releases" / path.name)
        for name in ("history-bootstrap", "bctc-bootstrap"):
            if (raw_root / name).is_dir():
                shutil.copytree(raw_root / name, cleaned / name)
        manifest = build(raw_root, covered, cleaned / FOLDER) if covered else None
        before = _calculate(release_dir)
        with patch.object(features, "load_ssi_market_history_through", load_market_history_through):
            after = _calculate(cleaned / "releases" / raw_release_id)
    differences = _differences(before, after)
    return {
        "raw_release_id": raw_release_id, "keep_sessions": keep_sessions, "archived_releases": len(covered),
        "compact_bytes": manifest["dataset"]["bytes"] if manifest else 0,
        "symbols": len(before["features"]), "scores": len(before["scores"]),
        "status": "identical" if not differences and before["scores"] else "different",
        "differences": len(differences), "examples": differences[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "compare"):
        command = commands.add_parser(name)
        command.add_argument("--keep-sessions", type=int, default=DEFAULT_KEEP_SESSIONS)
        if name == "compare":
            command.add_argument("--raw-release-id", required=True)
    args = parser.parse_args()
    if args.command == "build":
        manifest = build(RAW_ROOT, covered_releases(RAW_ROOT, args.keep_sessions))
        print(json.dumps({"history_id": manifest["history_id"], "covered": len(manifest["covered_releases"]),
                          **manifest["dataset"]}, sort_keys=True))
        return 0
    result = compare(RAW_ROOT, args.raw_release_id, args.keep_sessions)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "identical" else 1


if __name__ == "__main__":
    raise SystemExit(main())
