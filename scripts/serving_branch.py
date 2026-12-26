"""Dashboard screens live on a branch that keeps only the latest version (ADR-054, ADR-056).

Screens are rebuilt from the ledger on every run, so their old versions are worth
nothing, yet on ``main`` they made up most of the repository's growth. ``serving-ssi``
and ``serving-gen6`` each hold one commit without a parent, replaced by every run.
The ledger keeps its full history on ``main``.

``publish`` moves ``main`` (the ledger commit already made by the workflow) and the
screens branch in one all-or-nothing push: a reader never finds a session in the ledger
whose screens are missing, or the other way round.

``restore`` puts the latest published screens back into the work folder, for a step that
compares both engines, for tests and for reading them by hand.
"""
from __future__ import annotations

import argparse
import gzip
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = "main"
COMMIT_RE = re.compile(r"[0-9a-f]{40}")
# A connection that moves no data for a minute is given up, so the next attempt can start.
GIVE_UP_WHEN_STALLED = ("-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=60")
README = """# Bản hiển thị mới nhất

Nhánh này do workflow production ghi, chỉ giữ đúng một bản: bản mới nhất. Mỗi lượt chạy thay cả nhánh.
Đừng sửa tay và đừng merge. Sổ cái và toàn bộ lịch sử nằm ở nhánh `main`; mọi file ở đây dựng lại được từ sổ.

Tài liệu: `docs/GITHUB_SERVING.md` và ADR-054, ADR-056 trên nhánh `main`.
"""
# Vercel reads this file from the pushed commit: publishing screens never builds the web app.
NO_DEPLOYMENT = '{"git": {"deploymentEnabled": false}}\n'
# The web's cache refuses entries over 2 MiB and stores a file as base64, a third larger. Just below that
# limit the run warns; past it the screens still work, but no longer survive a GitHub outage.
CACHEABLE_BYTES = 1_500_000


@dataclass(frozen=True)
class Screens:
    branch: str
    folder: str
    # Files the web can keep in its cache only when compressed.
    compressed: tuple[str, ...]


ENGINES = {
    "ssi": Screens("serving-ssi", "output/serving/ssi/current", ("dashboard.json", "analysis/*.json", "history/*.json")),
    "gen6": Screens("serving-gen6", "output/serving/vnstock6", ("current/history/*.json",)),
}


class GitError(RuntimeError):
    """A git command failed; the message is what git printed."""


def _git(root: Path, *args: str, stdin: bytes | None = None, index: Path | None = None) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    done = subprocess.run(["git", *args], cwd=root, env=env, input=stdin, capture_output=True, check=False)
    if done.returncode:
        raise GitError(done.stderr.decode(errors="replace").strip() or f"git {args[0]} returned {done.returncode}")
    return done.stdout.decode().strip()


def _remote_head(root: Path, branch: str) -> str:
    """Commit the branch points at on the remote; an empty string when there is no such branch."""
    listing = _git(root, *GIVE_UP_WHEN_STALLED, "ls-remote", "origin", f"refs/heads/{branch}")
    head = listing.split("\t")[0]
    if head and not COMMIT_RE.fullmatch(head):
        raise GitError(f"unexpected answer for branch {branch}: {listing[:200]}")
    return head


def build_commit(root: Path, screens: Screens, message: str) -> str:
    """Store the screens as a commit without a parent. The repository's own index is left alone."""
    folder = root / screens.folder
    if not any(folder.rglob("*.json")):
        raise SystemExit(f"No screens to publish in {screens.folder}")
    extra = {"README.md": README.encode(), "web/vercel.json": NO_DEPLOYMENT.encode()}
    for pattern in screens.compressed:
        for path in sorted(folder.glob(pattern)):
            # mtime=0: the same screens always give the same file.
            packed = gzip.compress(path.read_bytes(), mtime=0)
            if len(packed) > CACHEABLE_BYTES:
                print(f"::warning::{path.name} takes {len(packed):,} bytes compressed, too close to what the web can cache")
            extra[f"{path.relative_to(root).as_posix()}.gz"] = packed
    with tempfile.TemporaryDirectory() as scratch:
        index = Path(scratch) / "index"
        _git(root, "add", "--force", "--", screens.folder, index=index)
        for name, data in extra.items():
            blob = _git(root, "hash-object", "-w", "--stdin", stdin=data)
            _git(root, "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}", index=index)
        tree = _git(root, "write-tree", index=index)
    return _git(root, "commit-tree", tree, "-m", message)


def _push(root: Path, screens: Screens, commit: str, expected: str) -> None:
    # The lease allows replacing exactly the version seen before this run published. It must
    # stand alone: a "+" in front of the refspec, or --force, would switch the check off.
    _git(root, *GIVE_UP_WHEN_STALLED, "push", "--atomic",
         f"--force-with-lease=refs/heads/{screens.branch}:{expected}", "origin",
         f"HEAD:refs/heads/{MAIN}", f"{commit}:refs/heads/{screens.branch}")


def publish(root: Path, engine: str, message: str, *, attempts: int = 5, wait_seconds: float = 3) -> str:
    """Push HEAD to ``main`` and the engine's screens to their branch, both or neither."""
    screens = ENGINES[engine]
    expected = _remote_head(root, screens.branch)
    commit = build_commit(root, screens, message)
    for attempt in range(1, attempts + 1):
        try:
            _git(root, *GIVE_UP_WHEN_STALLED, "pull", "--rebase", "--autostash", "origin", MAIN)
            _push(root, screens, commit, expected)
            return commit
        except GitError as error:
            print(f"Attempt {attempt}/{attempts} did not publish: {error}")
        try:
            _git(root, "rebase", "--abort")
        except GitError:
            pass  # no rebase was left open
        try:
            current = _remote_head(root, screens.branch)
        except GitError:
            current = expected  # still offline: the next attempt finds out
        if current == commit:
            return commit  # the push went through, only the answer was lost
        if current != expected:
            raise SystemExit(f"{screens.branch} was changed by another run ({current[:9]}); nothing was published")
        if attempt < attempts:
            time.sleep(attempt * wait_seconds)
    raise SystemExit(f"{screens.branch} and {MAIN} were not published after {attempts} attempts")


def restore(root: Path, engine: str, *, attempts: int = 3, wait_seconds: float = 3) -> str:
    """Replace the engine's work folder with its latest published screens; return their commit.

    The folder ends up as a run leaves it: the packed copies made for the web are not
    brought back. Without a branch there is nothing to restore and the run goes on, so
    the next publish can create the branch again.
    """
    screens = ENGINES[engine]
    for attempt in range(1, attempts + 1):
        try:
            if not _remote_head(root, screens.branch):
                print(f"::warning::{screens.branch} does not exist; no {engine} screens to restore")
                return ""
            # The branch is one commit without a parent, so this brings no history along.
            _git(root, *GIVE_UP_WHEN_STALLED, "fetch", "--no-tags", "origin", f"refs/heads/{screens.branch}")
            break
        except GitError as error:
            print(f"Attempt {attempt}/{attempts} did not fetch {screens.branch}: {error}")
        if attempt == attempts:
            raise SystemExit(f"{screens.branch} was not fetched after {attempts} attempts")
        time.sleep(attempt * wait_seconds)
    commit = _git(root, "rev-parse", "FETCH_HEAD")
    shutil.rmtree(root / screens.folder, ignore_errors=True)
    _git(root, "restore", f"--source={commit}", "--worktree", "--", screens.folder, ":(exclude)*.gz")
    return commit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    publishing = commands.add_parser("publish", help="push HEAD to main together with the engine's screens")
    publishing.add_argument("engine", choices=sorted(ENGINES))
    publishing.add_argument("--message", required=True)
    publishing.add_argument("--attempts", type=int, default=5)
    restoring = commands.add_parser("restore", help="replace the work folder with the latest published screens")
    restoring.add_argument("engines", nargs="+", choices=sorted(ENGINES))
    args = parser.parse_args()
    started = time.monotonic()
    if args.command == "publish":
        done = {args.engine: publish(ROOT, args.engine, args.message, attempts=args.attempts)}
    else:
        done = {engine: restore(ROOT, engine) for engine in args.engines}
    for engine, commit in done.items():
        print(f"{ENGINES[engine].branch} is at {commit or 'no commit'} ({time.monotonic() - started:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
