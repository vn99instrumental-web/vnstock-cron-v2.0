import io
import json
import unittest
import urllib.error
import re
from pathlib import Path

from scripts import pipeline_failure_alert as alert

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "pipeline_failure_alert.yml"
REPO = "owner/repo"


def run(conclusion="failure", branch="main", name="Gen6 daily 20261222T163220Z-9e7a4d1d",
        path=".github/workflows/gen6_e2e_production.yml", run_id=1):
    return {"id": run_id, "name": name, "path": path, "conclusion": conclusion, "head_branch": branch,
            "event": "workflow_dispatch", "head_sha": "abcdef1234567", "html_url": f"https://x/runs/{run_id}",
            "run_started_at": "2026-12-22T16:33:00Z", "updated_at": "2026-12-22T17:05:00Z"}


class FakeGitHub:
    def __init__(self, issues=None, label_exists=True):
        self.issues = list(issues or [])
        self.calls = []
        self.label_exists = label_exists

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return [issue for issue in self.issues if issue["state"] == "open"]
        if method == "POST" and path.endswith("/labels"):
            if self.label_exists:
                raise urllib.error.HTTPError(path, 422, "exists", {}, io.BytesIO(b"{}"))
            self.label_exists = True
            return {}
        if method == "POST" and path.endswith("/issues"):
            issue = {"number": 7, "title": body["title"], "state": "open"}
            self.issues.append(issue)
            return issue
        if method == "PATCH":
            self.issues[0]["state"] = body["state"]
        return {}

    def writes(self):
        return [(method, path) for method, path, _ in self.calls if method != "GET"]


class ClassifyTests(unittest.TestCase):
    def test_only_main_failures_and_successes_count(self):
        self.assertEqual(alert.classify(run("failure")), "failure")
        self.assertEqual(alert.classify(run("timed_out")), "failure")
        self.assertEqual(alert.classify(run("startup_failure")), "failure")
        self.assertEqual(alert.classify(run("success")), "recovery")
        self.assertEqual(alert.classify(run("cancelled")), "ignore")
        self.assertEqual(alert.classify(run("skipped")), "ignore")
        self.assertEqual(alert.classify(run("failure", branch="claude/test")), "ignore")

    def test_key_is_file_plus_cadence_not_the_run_name(self):
        self.assertEqual(alert.workflow_key(run()), "gen6_e2e_production.yml (daily)")
        self.assertEqual(alert.workflow_key(run(name="Gen6 intraday native")), "gen6_e2e_production.yml (intraday)")
        tape = run(name="SSI trade tape until 14:50 persist=true", path=".github/workflows/ssi_trade_tape.yml")
        self.assertEqual(alert.workflow_key(tape), "ssi_trade_tape.yml")


class HandleTests(unittest.TestCase):
    def test_first_failure_opens_one_issue_with_mention(self):
        github = FakeGitHub(label_exists=False)
        result = alert.handle(run(), REPO, github, mention="@owner")
        self.assertEqual((result["action"], result["issue"]), ("open", 7))
        created = [body for method, path, body in github.calls if path == f"/repos/{REPO}/issues"][0]
        self.assertEqual(created["title"], "[Pipeline lỗi] gen6_e2e_production.yml (daily)")
        self.assertEqual(created["labels"], [alert.LABEL])
        self.assertTrue(created["body"].startswith("@owner "))
        self.assertIn("https://x/runs/1", created["body"])

    def test_repeat_failure_comments_instead_of_duplicating(self):
        github = FakeGitHub([{"number": 3, "title": "[Pipeline lỗi] gen6_e2e_production.yml (daily)", "state": "open"}])
        result = alert.handle(run(run_id=2), REPO, github, mention="@owner")
        self.assertEqual((result["action"], result["issue"]), ("comment", 3))
        self.assertEqual(github.writes(), [("POST", f"/repos/{REPO}/issues/3/comments")])

    def test_success_closes_only_its_own_issue(self):
        github = FakeGitHub([{"number": 3, "title": "[Pipeline lỗi] gen6_e2e_production.yml (daily)", "state": "open"}])
        other = alert.handle(run("success", name="Gen6 intraday native"), REPO, github)
        self.assertEqual(other["action"], "none")
        result = alert.handle(run("success"), REPO, github)
        self.assertEqual((result["action"], result["issue"]), ("close", 3))
        self.assertEqual(github.issues[0]["state"], "closed")

    def test_success_without_issue_and_ignored_runs_write_nothing(self):
        github = FakeGitHub()
        self.assertEqual(alert.handle(run("success"), REPO, github)["action"], "none")
        self.assertEqual(alert.handle(run("cancelled"), REPO, github)["action"], "none")
        self.assertEqual(alert.handle(run("failure", branch="feature"), REPO, github)["action"], "none")
        self.assertEqual(github.writes(), [])

    def test_dry_run_reads_but_never_writes(self):
        github = FakeGitHub()
        result = alert.handle(run(), REPO, github, dry_run=True)
        self.assertEqual(result["action"], "open")
        self.assertEqual(github.writes(), [])

    def test_pull_requests_are_not_mistaken_for_issues(self):
        github = FakeGitHub([{"number": 9, "title": "[Pipeline lỗi] gen6_e2e_production.yml (daily)",
                              "state": "open", "pull_request": {}}])
        self.assertEqual(alert.handle(run(), REPO, github)["action"], "open")


class WorkflowContractTests(unittest.TestCase):
    @staticmethod
    def declared_name(path):
        return re.search(r"^name: (.+)$", path.read_text(encoding="utf-8"), re.M).group(1).strip()

    def test_watched_names_match_production_workflows(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        block = text.split("    workflows:\n", 1)[1].split("    types:", 1)[0]
        names = {line.strip()[2:].strip() for line in block.splitlines() if line.strip().startswith("- ")}
        self.assertIn("    types: [completed]", text)
        files = ("unified_raw_gen6_ssi.yml", "ssi_e2e_production.yml", "gen6_e2e_production.yml",
                 "ssi_trade_tape.yml", "pages.yml")
        for name in files:
            self.assertIn(self.declared_name(ROOT / ".github" / "workflows" / name), names, name)
        self.assertEqual(len(names), len(files))

    def test_least_privilege_and_no_secret_echo(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        permissions = text.split("\npermissions:\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual(permissions.strip(), "issues: write")
        self.assertEqual(text.count("permissions:"), 1)
        self.assertIn("head_branch == 'main'", text)
        self.assertNotIn("echo", text.lower())
        self.assertIn("sparse-checkout: scripts/pipeline_failure_alert.py", text)

    def test_main_reads_event_file(self):
        import os
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            event = Path(tmp) / "event.json"
            event.write_text(json.dumps({"workflow_run": run("cancelled")}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "", "ALERT_MENTION": ""}), \
                    mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(alert.main(["--event", str(event), "--repo", REPO]), 0)
            self.assertEqual(json.loads(out.getvalue())["action"], "none")


if __name__ == "__main__":
    unittest.main()
