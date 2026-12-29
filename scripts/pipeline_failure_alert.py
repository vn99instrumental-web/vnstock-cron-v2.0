"""Open, update or close one GitHub issue per failing production workflow.

n8n only dispatches the pipeline (each dispatch returns in about a second), so
an n8n success says nothing about the GitHub Actions run it started. This
script runs on ``workflow_run: completed`` of the production workflows and
turns the run's conclusion into a GitHub issue, which notifies the repository
owner (watch notifications plus an @mention):

* failure, timed_out or startup_failure on ``main``: open an issue titled
  ``[Pipeline lỗi] <workflow file>`` labelled ``pipeline-failure``, or add a
  comment to the one already open for that workflow (one open issue per
  workflow, never a stream of duplicates);
* success on ``main``: comment and close the open issue of that workflow;
* success of an SSI run that had to leave the trial profile out (ADR-061): the
  published profiles are fine and the run stays green, so this has an issue of
  its own, ``[Bản chạy thử lỗi] <workflow file>``, closed by the next run of
  that kind that scores without that failure;
* anything else (cancelled, skipped, other branches): do nothing.

The SSI and Gen 6 runs that n8n asks for are started by a parent run with ``GITHUB_TOKEN``,
and GitHub lets such runs wake no workflow when they end (ADR-071). Their failures fail the
parent, which does wake this script; the trial of the SSI run is read through the parent too.

It uses only the run's ``GITHUB_TOKEN`` (``issues: write``, and read access to
runs and their annotations) and prints no token or provider data.
``--dry-run`` reads the open issues and prints the action it would take
without writing.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any, Callable

LABEL = "pipeline-failure"
LABEL_COLOR = "d73a4a"
TITLE_PREFIX = "[Pipeline lỗi] "
FAILURE_CONCLUSIONS = ("failure", "timed_out", "startup_failure")
RECOVERY_CONCLUSIONS = ("success",)
WATCHED_BRANCH = "main"
API_ROOT = "https://api.github.com"
# ADR-061: the pipeline publishes the other profiles when a trial fails and says so in an
# annotation with this title; the step tells a run that scored from one that only collected.
# Both names are held to the pipeline and its workflow by tests/test_pipeline_failure_alert.py.
TRIAL_WORKFLOW = "ssi_e2e_production.yml"
TRIAL_ANNOTATION = "Bản chạy thử bị bỏ khỏi lượt này"
TRIAL_TITLE_PREFIX = "[Bản chạy thử lỗi] "
SCORING_STEP = "Calculate and validate SSI independently"
PARENT_WORKFLOW = "unified_raw_gen6_ssi.yml"

Request = Callable[[str, str, dict[str, Any] | None], Any]


def http_request(token: str, api_root: str = API_ROOT) -> Request:
    def request(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(api_root + path, data=data, method=method, headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "pipeline-failure-alert",
            **({"Authorization": f"Bearer {token}"} if token else {}),
            **({"Content-Type": "application/json"} if data is not None else {}),
        })
        with urllib.request.urlopen(req, timeout=30) as response:
            payload = response.read()
        return json.loads(payload) if payload else None

    return request


CADENCES = ("intraday", "daily", "weekly")


def cadence_of(run: dict[str, Any]) -> str | None:
    tokens = str(run.get("name") or "").lower().split()
    return next((token for token in tokens if token in CADENCES), None)


def workflow_key(run: dict[str, Any]) -> str:
    """Stable key: the workflow file plus its cadence when the run-name has one.

    The run ``name`` is the run-name, which changes per run (``SSI trade tape
    until 14:50 ...``, ``Gen6 daily 20261222T...``), so the file name is the
    stable part. Intraday and daily runs of one workflow fail for different
    reasons, so a daily failure is not closed by the next intraday success.
    """
    path = str(run.get("path") or "").strip()
    key = path.rsplit("/", 1)[-1] if path else str(run.get("name") or "").strip()
    cadence = cadence_of(run)
    return f"{key} ({cadence})" if key and cadence else key


def title_for(key: str) -> str:
    return TITLE_PREFIX + key


def classify(run: dict[str, Any], watched_branch: str = WATCHED_BRANCH) -> str:
    """``failure``, ``recovery`` or ``ignore`` for one completed run."""
    if run.get("head_branch") != watched_branch:
        return "ignore"
    conclusion = run.get("conclusion")
    if conclusion in FAILURE_CONCLUSIONS:
        return "failure"
    if conclusion in RECOVERY_CONCLUSIONS:
        return "recovery"
    return "ignore"


def run_lines(run: dict[str, Any]) -> list[str]:
    return [
        f"- Workflow: `{run.get('path') or '?'}` · run: `{run.get('name')}`",
        f"- Kết quả: **{run.get('conclusion')}**",
        f"- Run: {run.get('html_url')}",
        f"- Nhánh: `{run.get('head_branch')}` · sự kiện: `{run.get('event')}` · commit: `{str(run.get('head_sha') or '')[:9]}`",
        f"- Bắt đầu (UTC): {run.get('run_started_at') or run.get('created_at')} · cập nhật: {run.get('updated_at')}",
    ]


def failure_body(run: dict[str, Any], mention: str) -> str:
    lines = [
        f"{mention} Một workflow production vừa lỗi trên `{run.get('head_branch')}`.".strip(),
        "",
        *run_lines(run),
        "",
        "Việc cần làm: mở link run, xem bước đỏ đầu tiên, chạy lại nếu là lỗi mạng/nguồn tạm thời.",
        "Issue này tự đóng khi workflow này chạy thành công lần kế tiếp trên `main`.",
        "Lỗi lặp lại của cùng workflow sẽ được ghi thêm thành comment, không mở issue mới.",
    ]
    return "\n".join(lines)


def repeat_body(run: dict[str, Any], mention: str) -> str:
    return "\n".join([f"{mention} Lỗi lặp lại.".strip(), "", *run_lines(run)])


def recovery_body(run: dict[str, Any]) -> str:
    return "\n".join(["Đã chạy thành công trở lại, issue tự đóng.", "", *run_lines(run)])


def quoted(text: str) -> str:
    """Log text as a code block: nothing in it can mention a person or format the issue."""
    return "```text\n" + text.replace("`", "'").strip() + "\n```"


def trial_failure_body(run: dict[str, Any], reason: str, mention: str) -> str:
    lines = [
        f"{mention} Bản chạy thử bị lỗi nên không có số ở lượt này. Các bản còn lại vẫn được chấm và công bố bình thường.".strip(),
        "",
        quoted(reason),
        "",
        *run_lines(run),
        "",
        "Không cần chạy lại cho các bản còn lại. Trên dashboard, bản chạy thử vắng mặt cho tới lượt chấm lại được nó.",
        "Việc cần làm: sửa lỗi ghi ở trên. Muốn tạm tắt bản chạy thử thì làm theo hướng dẫn trong `PROJECT_STATE.md`.",
        "Issue này tự đóng khi một lượt cùng loại chấm điểm xong mà bản chạy thử không còn lỗi.",
        "Lỗi lặp lại sẽ được ghi thêm thành comment, không mở issue mới.",
    ]
    return "\n".join(lines)


def trial_repeat_body(run: dict[str, Any], reason: str, mention: str) -> str:
    return "\n".join([f"{mention} Bản chạy thử lại lỗi.".strip(), "", quoted(reason), "", *run_lines(run)])


def trial_recovery_body(run: dict[str, Any]) -> str:
    return "\n".join(["Lượt này bản chạy thử không còn lỗi, issue tự đóng.", "", *run_lines(run)])


def find_open_issue(request: Request, repo: str, title: str) -> dict[str, Any] | None:
    page = 1
    while True:
        issues = request("GET", f"/repos/{repo}/issues?state=open&labels={LABEL}&per_page=100&page={page}", None) or []
        for issue in issues:
            if issue.get("title") == title and "pull_request" not in issue:
                return issue
        if len(issues) < 100:
            return None
        page += 1


def ensure_label(request: Request, repo: str) -> None:
    try:
        request("POST", f"/repos/{repo}/labels", {
            "name": LABEL, "color": LABEL_COLOR,
            "description": "Workflow production lỗi (tự mở/đóng bởi pipeline_failure_alert)",
        })
    except urllib.error.HTTPError as exc:
        if exc.code != 422:  # 422: the label already exists
            raise


def update_issue(kind: str, title: str, *, opening: str, repeat: str, closing: str,
                 repo: str, request: Request, dry_run: bool) -> tuple[str, int | None]:
    """Open the issue called ``title``, add to it or close it; returns the action and the issue number."""
    issue = find_open_issue(request, repo, title)
    if kind == "failure" and not issue:
        if dry_run:
            return "open", None
        ensure_label(request, repo)
        created = request("POST", f"/repos/{repo}/issues", {"title": title, "body": opening, "labels": [LABEL]})
        return "open", (created or {}).get("number")
    if not issue:
        return "none", None
    path = f"/repos/{repo}/issues/{issue['number']}"
    if not dry_run:
        request("POST", f"{path}/comments", {"body": repeat if kind == "failure" else closing})
        if kind != "failure":
            request("PATCH", path, {"state": "closed", "state_reason": "completed"})
    return "comment" if kind == "failure" else "close", issue["number"]


def handle(run: dict[str, Any], repo: str, request: Request, mention: str = "", dry_run: bool = False) -> dict[str, Any]:
    kind = classify(run)
    key = workflow_key(run)
    result: dict[str, Any] = {"kind": kind, "workflow": key, "run_id": run.get("id"),
                              "conclusion": run.get("conclusion"), "action": "none", "issue": None}
    if kind != "ignore" and key:
        result["action"], result["issue"] = update_issue(
            kind, title_for(key), opening=failure_body(run, mention), repeat=repeat_body(run, mention),
            closing=recovery_body(run), repo=repo, request=request, dry_run=dry_run,
        )
    return result


def ssi_run_of(parent: dict[str, Any], repo: str, request: Request) -> dict[str, Any] | None:
    """The SSI run this parent started, ``None`` when it started only Gen 6."""
    runs = request("GET", f"/repos/{repo}/actions/workflows/{TRIAL_WORKFLOW}/runs?branch={WATCHED_BRANCH}"
                   f"&actor=github-actions%5Bbot%5D&created={parent['run_started_at']}..{parent['updated_at']}&per_page=100", None)["workflow_runs"]
    # Parents of one cadence run one at a time, so the newest run of that cadence is this parent's.
    return max((run for run in runs if cadence_of(run) == cadence_of(parent)), key=lambda run: run["created_at"], default=None)


def trial_outcome(run: dict[str, Any], repo: str, request: Request) -> tuple[str, str]:
    """``failure`` with its reason, ``recovery`` or ``ignore`` for the trial profile of one run.

    Only a successful run says something about the trial alone: a failed one has its own issue.
    """
    if classify(run) != "recovery" or not str(run.get("path") or "").endswith(f"/{TRIAL_WORKFLOW}"):
        return "ignore", ""
    scored = False
    jobs = (request("GET", f"/repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100", None) or {}).get("jobs") or []
    for job in jobs:
        for note in request("GET", f"/repos/{repo}/check-runs/{job['id']}/annotations?per_page=100", None) or []:
            if note.get("title") == TRIAL_ANNOTATION:
                return "failure", str(note.get("message") or "")
        scored = scored or any(step.get("name") == SCORING_STEP and step.get("conclusion") == "success"
                               for step in job.get("steps") or [])
    return ("recovery" if scored else "ignore"), ""


def handle_trial(run: dict[str, Any], repo: str, request: Request, mention: str = "", dry_run: bool = False) -> dict[str, Any]:
    if run.get("head_branch") == WATCHED_BRANCH and str(run.get("path") or "").endswith(f"/{PARENT_WORKFLOW}"):
        run = ssi_run_of(run, repo, request) or run
    kind, reason = trial_outcome(run, repo, request)
    result: dict[str, Any] = {"about": "trial", "kind": kind, "run_id": run.get("id"), "action": "none", "issue": None}
    if kind != "ignore":
        result["action"], result["issue"] = update_issue(
            kind, TRIAL_TITLE_PREFIX + workflow_key(run), opening=trial_failure_body(run, reason, mention),
            repeat=trial_repeat_body(run, reason, mention), closing=trial_recovery_body(run),
            repo=repo, request=request, dry_run=dry_run,
        )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--event", default=os.getenv("GITHUB_EVENT_PATH"), help="workflow_run event JSON")
    parser.add_argument("--repo", default=os.getenv("GITHUB_REPOSITORY"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if not args.event or not args.repo:
        parser.error("--event and --repo are required")
    with open(args.event, encoding="utf-8") as event_file:
        event = json.load(event_file)
    run = event.get("workflow_run") or {}
    mention = os.getenv("ALERT_MENTION", "").strip()
    request = http_request(os.getenv("GITHUB_TOKEN", ""))
    # The run's own issue first: a problem reading the trial's annotation must not hold it back.
    for step in (handle, handle_trial):
        result = {**step(run, args.repo, request, mention, args.dry_run), "dry_run": args.dry_run}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
