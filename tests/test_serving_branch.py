"""ADR-054, ADR-056: the screens branch holds one version, published together with the ledger or not at all."""
import contextlib
import gzip
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import serving_branch as sb

BRANCH = sb.ENGINES["ssi"].branch
FOLDER = sb.ENGINES["ssi"].folder
LEDGER = "output/history/ssi-independent/predictions/2026-12-24.jsonl"


def git(where: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=where, capture_output=True, text=True, check=False)
    if done.returncode:
        raise AssertionError(f"git {' '.join(args)}: {done.stderr}")
    return done.stdout.strip()


class ServingBranchTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.origin = self.scratch / "origin.git"
        git(self.scratch, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.run_dir = self.clone("run")
        self.write(self.run_dir, "README.md", "repo\n")
        # Screens are ignored on main (ADR-056); publishing them must not depend on that.
        self.write(self.run_dir, ".gitignore", f"/{FOLDER}/\n")
        git(self.run_dir, "add", "-A")
        git(self.run_dir, "commit", "-qm", "start")
        git(self.run_dir, "push", "-q", "origin", "HEAD:refs/heads/main")

    def clone(self, name: str) -> Path:
        where = self.scratch / name
        git(self.scratch, "clone", "-q", str(self.origin), str(where))
        git(where, "config", "user.name", "test")
        git(where, "config", "user.email", "test@example.invalid")
        git(where, "checkout", "-q", "-B", "main")
        return where

    @staticmethod
    def write(where: Path, name: str, text: str) -> None:
        path = where / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def calculate(self, value: int, where: Path | None = None) -> None:
        """What one production run leaves behind: new screens and a committed ledger."""
        where = where or self.run_dir
        self.write(where, f"{FOLDER}/dashboard.json", json.dumps({"value": value, "pad": "x" * 500}))
        self.write(where, f"{FOLDER}/charts/FPT.json", json.dumps({"value": value}))
        self.write(where, f"{FOLDER}/analysis/v1.json", json.dumps({"results": [value]}))
        self.write(where, f"{FOLDER}/history/v1.json", json.dumps({"rows": [value]}))
        self.write(where, LEDGER, json.dumps({"value": value}) + "\n")
        git(where, "add", "--", LEDGER)
        git(where, "commit", "-qm", f"ledger {value}")

    def publish(self, message: str = "screens", where: Path | None = None, **options) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as log:
            try:
                return sb.publish(where or self.run_dir, "ssi", message, wait_seconds=0, **options)
            finally:
                self.log = log.getvalue()

    def restore(self, where: Path, **options) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as log:
            try:
                return sb.restore(where, "ssi", wait_seconds=0, **options)
            finally:
                self.log = log.getvalue()

    @staticmethod
    def files(where: Path) -> dict[str, str]:
        folder = where / FOLDER
        return {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8")
                for path in folder.rglob("*") if path.is_file()}

    def head(self, branch: str) -> str:
        return git(self.origin, "for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}")

    def test_publishes_ledger_and_screens_together(self):
        self.calculate(1)
        commit = self.publish("SSI screens from r1")
        self.assertEqual(self.head(BRANCH), commit)
        self.assertEqual(self.head("main"), git(self.run_dir, "rev-parse", "HEAD"))
        self.assertEqual(git(self.origin, "log", "-1", "--format=%s", BRANCH), "SSI screens from r1")
        self.assertEqual(set(git(self.origin, "ls-tree", "-r", "--name-only", BRANCH).split("\n")), {
            "README.md", "web/vercel.json", f"{FOLDER}/dashboard.json", f"{FOLDER}/dashboard.json.gz",
            f"{FOLDER}/charts/FPT.json", f"{FOLDER}/analysis/v1.json", f"{FOLDER}/analysis/v1.json.gz",
            f"{FOLDER}/history/v1.json", f"{FOLDER}/history/v1.json.gz",
        })
        settings = json.loads(git(self.origin, "show", f"{BRANCH}:web/vercel.json"))
        self.assertEqual(settings, {"git": {"deploymentEnabled": False}})
        for name in ("dashboard.json", "analysis/v1.json", "history/v1.json"):
            packed = subprocess.run(["git", "show", f"{BRANCH}:{FOLDER}/{name}.gz"], cwd=self.origin,
                                    capture_output=True, check=True).stdout
            self.assertEqual(gzip.decompress(packed), (self.run_dir / FOLDER / name).read_bytes())
        self.assertNotIn("::warning::", self.log)
        # The workflow's own index and files are untouched.
        self.assertEqual(git(self.run_dir, "status", "--porcelain"), "")

    def test_warns_before_a_screen_outgrows_the_web_cache(self):
        self.calculate(1)
        with mock.patch.object(sb, "CACHEABLE_BYTES", 40):
            commit = self.publish()
        self.assertEqual(self.log.count("::warning::"), 1)
        self.assertIn("::warning::dashboard.json takes", self.log)
        self.assertEqual(self.head(BRANCH), commit)

    def test_keeps_only_the_latest_version(self):
        self.calculate(1)
        self.publish()
        (self.run_dir / FOLDER / "charts/FPT.json").rename(self.run_dir / FOLDER / "charts/VCB.json")
        self.calculate(2)
        (self.run_dir / FOLDER / "charts/FPT.json").unlink()
        self.publish()
        self.assertEqual(git(self.origin, "rev-list", "--count", BRANCH), "1")
        names = git(self.origin, "ls-tree", "-r", "--name-only", BRANCH)
        self.assertIn("charts/VCB.json", names)
        self.assertNotIn("charts/FPT.json", names)
        self.assertEqual(json.loads(git(self.origin, "show", f"{BRANCH}:{FOLDER}/dashboard.json"))["value"], 2)
        self.assertEqual(git(self.origin, "rev-list", "--count", "main"), "3")

    def test_screens_are_published_when_the_ledger_did_not_change(self):
        # A calculation-only retry writes the same ledger again and new screens.
        self.calculate(1)
        self.publish()
        before = self.head("main")
        self.write(self.run_dir, f"{FOLDER}/dashboard.json", json.dumps({"value": "again"}))
        self.publish()
        self.assertEqual(self.head("main"), before)
        self.assertEqual(json.loads(git(self.origin, "show", f"{BRANCH}:{FOLDER}/dashboard.json"))["value"], "again")

    def test_follows_main_when_someone_else_pushed(self):
        self.calculate(1)
        other = self.clone("other")
        self.write(other, "docs/photo.txt", "new photo\n")
        git(other, "add", "-A")
        git(other, "commit", "-qm", "photo")
        git(other, "push", "-q", "origin", "main")
        commit = self.publish()
        self.assertEqual(self.head(BRANCH), commit)
        files = git(self.origin, "ls-tree", "-r", "--name-only", "main").split("\n")
        self.assertIn("docs/photo.txt", files)
        self.assertIn(LEDGER, files)

    def test_refuses_when_another_run_replaced_the_screens(self):
        self.calculate(1)
        self.publish()
        ledger, build = self.head("main"), sb.build_commit
        other = self.clone("other")

        def overtaken(*args):
            commit = build(*args)
            git(other, "checkout", "-q", "--orphan", "elsewhere")
            git(other, "commit", "-qm", "another run")
            git(other, "push", "-qf", "origin", f"HEAD:refs/heads/{BRANCH}")
            return commit

        self.calculate(2)
        with mock.patch.object(sb, "build_commit", overtaken), self.assertRaisesRegex(SystemExit, "another run"):
            self.publish()
        self.assertEqual(self.head("main"), ledger)
        self.assertEqual(git(self.origin, "log", "-1", "--format=%s", BRANCH), "another run")

    def test_nothing_moves_when_the_remote_refuses_the_ledger(self):
        self.calculate(1)
        self.publish()
        before = self.head("main"), self.head(BRANCH)
        hook = self.origin / "hooks" / "update"
        hook.write_text('#!/bin/sh\ntest "$1" != refs/heads/main\n', encoding="utf-8")
        hook.chmod(0o755)
        self.calculate(2)
        with self.assertRaisesRegex(SystemExit, "after 2 attempts"):
            self.publish(attempts=2)
        self.assertEqual((self.head("main"), self.head(BRANCH)), before)
        # The workflow can still publish main the plain way afterwards.
        hook.unlink()
        git(self.run_dir, "push", "-q", "origin", "HEAD:refs/heads/main")

    def test_a_lost_answer_is_not_a_failure(self):
        self.calculate(1)
        push, pushes = sb._push, []

        def cut_off(*args):
            pushes.append(1)
            push(*args)
            raise sb.GitError("the remote end hung up unexpectedly")

        with mock.patch.object(sb, "_push", cut_off):
            commit = self.publish()
        self.assertEqual(self.head(BRANCH), commit)
        self.assertEqual(len(pushes), 1)

    def test_retries_after_a_network_error(self):
        self.calculate(1)
        push, pushes = sb._push, []

        def fails_once(*args):
            pushes.append(1)
            if len(pushes) == 1:
                raise sb.GitError("could not resolve host")
            push(*args)

        with mock.patch.object(sb, "_push", fails_once):
            commit = self.publish()
        self.assertEqual(self.head(BRANCH), commit)
        self.assertIn("could not resolve host", self.log)

    def test_stops_when_there_is_nothing_to_show(self):
        with self.assertRaisesRegex(SystemExit, "No screens"):
            self.publish()
        self.assertEqual(self.head(BRANCH), "")

    def test_restore_brings_back_exactly_what_the_run_left(self):
        self.calculate(1)
        self.publish()
        self.calculate(2)
        latest = self.publish()
        # Like a workflow's checkout: one commit deep, with a screen left over from before.
        reader = self.scratch / "reader"
        git(self.scratch, "clone", "-q", "--depth=1", self.origin.as_uri(), str(reader))
        self.write(reader, f"{FOLDER}/charts/GONE.json", "{}")
        self.assertEqual(self.restore(reader), latest)
        self.assertEqual(self.files(reader), self.files(self.run_dir))
        self.assertEqual(git(reader, "status", "--porcelain"), "")
        self.assertEqual(git(reader, "rev-list", "--count", "HEAD"), "1")

    def test_restored_screens_can_be_published_again_unchanged(self):
        self.calculate(1)
        self.publish("same")
        before = git(self.origin, "rev-parse", f"{BRANCH}^{{tree}}")
        other = self.clone("other")
        self.restore(other)
        self.publish("same", where=other)
        self.assertEqual(git(self.origin, "rev-parse", f"{BRANCH}^{{tree}}"), before)

    def test_restore_lets_the_run_go_on_when_there_is_no_branch(self):
        self.calculate(1)
        before = self.files(self.run_dir)
        self.assertEqual(self.restore(self.run_dir), "")
        self.assertIn(f"::warning::{BRANCH} does not exist", self.log)
        self.assertEqual(self.files(self.run_dir), before)

    def test_restore_fails_when_the_remote_is_out_of_reach(self):
        self.calculate(1)
        self.publish()
        before = self.files(self.run_dir)
        git(self.run_dir, "remote", "set-url", "origin", str(self.scratch / "nowhere.git"))
        with self.assertRaisesRegex(SystemExit, "was not fetched after 2 attempts"):
            self.restore(self.run_dir, attempts=2)
        self.assertEqual(self.files(self.run_dir), before)


if __name__ == "__main__":
    unittest.main()
