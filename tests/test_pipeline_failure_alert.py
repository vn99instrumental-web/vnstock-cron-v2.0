import io
import json
import unittest
import urllib.error
import re
from pathlib import Path

from scripts import pipeline_failure_alert as alert
from scripts import ssi_independent_pipeline as pipeline

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "pipeline_failure_alert.yml"
REPO = "owner/repo"


def run(conclusion="failure", branch="main", name="Gen6 daily 20261222T163220Z-9e7a4d1d",
        path=".github/workflows/gen6_e2e_production.yml", run_id=1):
    return {"id": run_id, "name": name, "path": path, "conclusion": conclusion, "head_branch": branch,
            "event": "workflow_dispatch", "head_sha": "abcdef1234567", "html_url": f"https://x/runs/{run_id}",
            "run_started_at": "2026-12-22T16:33:00Z", "updated_at": "2026-12-22T17:05:00Z"}


def ssi_run(conclusion="success", cadence="daily", run_id=5):
    return run(conclusion, name=f"SSI {cadence} collect", path=f".github/workflows/{alert.TRIAL_WORKFLOW}", run_id=run_id)


def parent_run(conclusion="success", cadence="daily", engine="both", run_id=8):
    return run(conclusion, name=f"Independent {cadence} {engine}", path=f".github/workflows/{alert.PARENT_WORKFLOW}", run_id=run_id)


def trial_note(error=None):
    """The annotation GitHub returns for the line the pipeline really prints when it leaves the trial out."""
    line = pipeline.trial_failure_annotation(["ssi-v9.9-shadow-independent"], error or RuntimeError("boom"))
    title, message = re.fullmatch(r"::error title=(.+?)::(.+)", line).groups()
    return {"annotation_level": "failure", "title": title, "message": message, "path": ".github"}


class FakeGitHub:
    def __init__(self, issues=None, label_exists=True, notes=(), scoring="success", started=()):
        self.issues = list(issues or [])
        self.calls = []
        self.label_exists = label_exists
        self.notes, self.scoring, self.started = list(notes), scoring, list(started)

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET" and "/jobs?" in path:
            return {"jobs": [{"id": 11, "steps": [{"name": "Set up job", "conclusion": "success"},
                                                  {"name": alert.SCORING_STEP, "conclusion": self.scoring}]}]}
        if method == "GET" and f"/workflows/{alert.TRIAL_WORKFLOW}/runs?" in path:
            return {"workflow_runs": self.started}
        if method == "GET" and "/annotations?" in path:
            return [{"annotation_level": "warning", "title": "", "message": "Node.js 20 is deprecated."}, *self.notes]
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
            next(issue for issue in self.issues if path.endswith(f"/{issue['number']}"))["state"] = body["state"]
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


class TrialTests(unittest.TestCase):
    """ADR-061: a run that left the trial out is green, so its issue is separate from the run's own."""

    TITLE = "[Bản chạy thử lỗi] ssi_e2e_production.yml (daily)"

    def test_a_green_run_without_the_trial_opens_its_own_issue(self):
        github = FakeGitHub(notes=[trial_note(ValueError("bad `value` for @someone"))])
        self.assertEqual(alert.handle(ssi_run(), REPO, github, "@owner")["action"], "none")
        result = alert.handle_trial(ssi_run(), REPO, github, "@owner")
        self.assertEqual((result["kind"], result["action"], result["issue"]), ("failure", "open", 7))
        created = [body for method, path, body in github.calls if (method, path) == ("POST", f"/repos/{REPO}/issues")]
        self.assertEqual([(body["title"], body["labels"]) for body in created], [(self.TITLE, [alert.LABEL])])
        text = created[0]["body"]
        self.assertTrue(text.startswith("@owner "))
        self.assertIn("https://x/runs/5", text)
        # The reason is quoted: log text can neither call a person nor break out of the block.
        self.assertIn("```text\nssi-v9.9-shadow-independent lỗi", text)
        self.assertIn("ValueError: bad 'value' for @someone\n```", text)
        self.assertEqual(text.count("`" * 3), 2)

    def test_the_same_failure_adds_to_the_open_issue(self):
        github = FakeGitHub([{"number": 4, "title": self.TITLE, "state": "open"}], notes=[trial_note()])
        result = alert.handle_trial(ssi_run(run_id=6), REPO, github, "@owner")
        self.assertEqual((result["action"], result["issue"]), ("comment", 4))
        self.assertEqual(github.writes(), [("POST", f"/repos/{REPO}/issues/4/comments")])

    def test_only_a_run_of_the_same_kind_that_scored_closes_it(self):
        main = {"number": 3, "title": "[Pipeline lỗi] ssi_e2e_production.yml (daily)", "state": "open"}
        github = FakeGitHub([main, {"number": 4, "title": self.TITLE, "state": "open"}])
        self.assertEqual(alert.handle_trial(ssi_run(cadence="intraday"), REPO, github)["action"], "none")
        github.scoring = "skipped"  # the freshness gate kept the closed session: nothing was scored
        self.assertEqual(alert.handle_trial(ssi_run(), REPO, github)["kind"], "ignore")
        self.assertEqual(github.writes(), [])
        github.scoring = "success"
        result = alert.handle_trial(ssi_run(), REPO, github)
        self.assertEqual((result["kind"], result["action"], result["issue"]), ("recovery", "close", 4))
        self.assertEqual([issue["state"] for issue in github.issues], ["open", "closed"])

    def test_failed_runs_and_other_workflows_are_not_looked_into(self):
        github = FakeGitHub(notes=[trial_note()])
        for other in (ssi_run("failure"), ssi_run("cancelled"), run("success"),
                      {**ssi_run(), "head_branch": "claude/test"}):
            self.assertEqual(alert.handle_trial(other, REPO, github)["kind"], "ignore")
        self.assertEqual(github.calls, [])

    def test_the_run_n8n_asks_for_is_read_through_its_parent(self):
        """ADR-071: the SSI run it starts cannot wake this script. Gen 6 failing afterwards changes nothing."""
        started = [{**ssi_run(cadence=cadence, run_id=number), "created_at": f"2026-12-22T16:{minute}:12Z"}
                   for cadence, number, minute in (("intraday", 10, "50"), ("daily", 9, "33"), ("daily", 6, "32"))]
        for conclusion in ("success", "failure"):
            github = FakeGitHub(notes=[trial_note()], started=started)
            result = alert.handle_trial(parent_run(conclusion), REPO, github, "@owner")
            self.assertEqual((result["run_id"], result["kind"], result["action"]), (9, "failure", "open"))
            [body] = [body for method, path, body in github.calls if (method, path) == ("POST", f"/repos/{REPO}/issues")]
            self.assertEqual(body["title"], self.TITLE)  # the same issue as for a run started by hand
            self.assertIn("https://x/runs/9", body["body"])
            asked = next(path for _, path, _ in github.calls if "/workflows/" in path)
            self.assertIn("?branch=main&actor=github-actions%5Bbot%5D&created=2026-12-22T16:33:00Z..2026-12-22T17:05:00Z&", asked)

    def test_a_parent_without_an_ssi_run_says_nothing_about_the_trial(self):
        github = FakeGitHub(notes=[trial_note()], started=[{**ssi_run(cadence="intraday"), "created_at": "2026-12-22T16:33:12Z"}])
        self.assertEqual(alert.handle_trial(parent_run(engine="gen6"), REPO, github)["kind"], "ignore")
        self.assertEqual(github.writes(), [])
        github = FakeGitHub()
        self.assertEqual(alert.handle_trial({**parent_run(), "head_branch": "claude/test"}, REPO, github)["kind"], "ignore")
        self.assertEqual(github.calls, [])

    def test_dry_run_reads_but_never_writes(self):
        github = FakeGitHub(notes=[trial_note()])
        self.assertEqual(alert.handle_trial(ssi_run(), REPO, github, dry_run=True)["action"], "open")
        self.assertEqual(github.writes(), [])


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
                 "ssi_trade_tape.yml", "ssi_data_check.yml", "pages.yml")
        for name in files:
            self.assertIn(self.declared_name(ROOT / ".github" / "workflows" / name), names, name)
        self.assertEqual(len(names), len(files))

    def test_whoever_waits_for_a_run_started_by_a_workflow_also_waits_for_its_parent(self):
        """GitHub: a run started with GITHUB_TOKEN wakes no workflow when it ends (ADR-071)."""
        folder = WORKFLOW.parent
        parent = (folder / alert.PARENT_WORKFLOW).read_text(encoding="utf-8")
        children = {self.declared_name(folder / name) for name in re.findall(r"gh workflow run (\w+\.yml)", parent)}
        self.assertIn(self.declared_name(folder / alert.TRIAL_WORKFLOW), children)
        self.assertIn("GH_TOKEN: ${{ github.token }}", parent)
        waiting = 0
        for path in folder.glob("*.yml"):
            text = path.read_text(encoding="utf-8")
            if "  workflow_run:\n" in text:
                heard = set(re.findall(r"^      - (.+)$", text.split("  workflow_run:\n", 1)[1].split("    types:", 1)[0], re.M))
                if heard & children:
                    waiting += 1
                    self.assertIn(self.declared_name(folder / alert.PARENT_WORKFLOW), heard, path.name)
        self.assertEqual(waiting, 2)

    def test_least_privilege_and_no_secret_echo(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        permissions = text.split("\npermissions:\n", 1)[1].split("\n\n", 1)[0]
        granted = [line.strip() for line in permissions.splitlines() if not line.strip().startswith("#")]
        self.assertEqual(granted, ["issues: write", "actions: read", "checks: read"])
        self.assertEqual(text.count("permissions:"), 1)
        self.assertIn("head_branch == 'main'", text)
        self.assertNotIn("echo", text.lower())
        self.assertIn("sparse-checkout: scripts/pipeline_failure_alert.py", text)

    def test_the_trial_alert_reads_what_the_pipeline_and_its_workflow_say(self):
        self.assertEqual(trial_note()["title"], alert.TRIAL_ANNOTATION)
        text = (ROOT / ".github" / "workflows" / alert.TRIAL_WORKFLOW).read_text(encoding="utf-8")
        self.assertIn("python -m scripts.ssi_independent_pipeline build",
                      text.split(f"- name: {alert.SCORING_STEP}\n", 1)[1].split("- name:", 1)[0])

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
            self.assertEqual([json.loads(line)["action"] for line in out.getvalue().splitlines()], ["none", "none"])


if __name__ == "__main__":
    unittest.main()
