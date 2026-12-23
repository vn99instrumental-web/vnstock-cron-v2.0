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
* anything else (cancelled, skipped, other branches): do nothing.

It uses only the run's ``GITHUB_TOKEN`` (``issues: write``) and prints no
token or provider data. ``--dry-run`` reads the open issues and prints the
action it would take without writing.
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


def workflow_key(run: dict[str, Any]) -> str:
    """Stable key: the workflow file plus its cadence when the run-name has one.

    The run ``name`` is the run-name, which changes per run (``SSI trade tape
    until 14:50 ...``, ``Gen6 daily 20261222T...``), so the file name is the
    stable part. Intraday and daily runs of one workflow fail for different
    reasons, so a daily failure is not closed by the next intraday success.
    """
    path = str(run.get("path") or "").strip()
    key = path.rsplit("/", 1)[-1] if path else str(run.get("name") or "").strip()
    tokens = str(run.get("name") or "").lower().split()
    cadence = next((token for token in tokens if token in CADENCES), None)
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


def handle(run: dict[str, Any], repo: str, request: Request, mention: str = "", dry_run: bool = False) -> dict[str, Any]:
    kind = classify(run)
    key = workflow_key(run)
    result: dict[str, Any] = {"kind": kind, "workflow": key, "run_id": run.get("id"),
                              "conclusion": run.get("conclusion"), "action": "none", "issue": None}
    if kind == "ignore" or not key:
        return result
    title = title_for(key)
    issue = find_open_issue(request, repo, title)
    if kind == "failure":
        if issue:
            result.update(action="comment", issue=issue.get("number"))
            if not dry_run:
                request("POST", f"/repos/{repo}/issues/{issue['number']}/comments", {"body": repeat_body(run, mention)})
        else:
            result["action"] = "open"
            if not dry_run:
                ensure_label(request, repo)
                created = request("POST", f"/repos/{repo}/issues", {
                    "title": title, "body": failure_body(run, mention), "labels": [LABEL],
                })
                result["issue"] = (created or {}).get("number")
        return result
    if issue:  # recovery
        result.update(action="close", issue=issue.get("number"))
        if not dry_run:
            request("POST", f"/repos/{repo}/issues/{issue['number']}/comments", {"body": recovery_body(run)})
            request("PATCH", f"/repos/{repo}/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})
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
    result = handle(run, args.repo, http_request(os.getenv("GITHUB_TOKEN", "")), mention, args.dry_run)
    result["dry_run"] = args.dry_run
    print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
