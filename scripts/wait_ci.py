#!/usr/bin/env python3
"""Wait until a workflow's run for a commit is green; exit 1 when it is red, missing or too slow.

  scripts/wait_ci.py --repo OWNER/REPO --workflow ci.yml --sha SHA [--require-job PREFIX ...]

release.yml's job `ci-green` runs it before the job `pypi`: a version on PyPI is final, so it goes up only once
ci.yml of the tagged commit is green - every job, the app's tests ("app (part N)") among them, each of those run and
passed, not skipped. A public repository's runs need no right beyond the workflow's own token (GH_TOKEN, optional).
Standard library only.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

GREEN = ("success",)


def fail(message):
    print(f"wait_ci: {message}", file=sys.stderr)
    sys.exit(1)


def get(api, path, token):
    request = urllib.request.Request(f"{api}{path}", headers={
        "Accept": "application/vnd.github+json", "User-Agent": "sandbox-ai-release",
        **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return {"_error": f"HTTP {exc.code}"}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {"_error": str(getattr(exc, "reason", exc))}


def latest_run(api, repo, workflow, sha, token):
    """(run or None, error or None): the newest push run of WORKFLOW for SHA."""
    query = urllib.parse.urlencode({"head_sha": sha, "event": "push", "per_page": 20})
    document = get(api, f"/repos/{repo}/actions/workflows/{urllib.parse.quote(workflow)}/runs?{query}", token)
    if "_error" in document:
        return None, document["_error"]
    runs = [run for run in document.get("workflow_runs") or [] if isinstance(run, dict)
            and run.get("head_sha") == sha and run.get("event", "push") == "push"]
    return (max(runs, key=lambda run: run.get("id") or 0) if runs else None), None


def jobs_of(api, repo, run, token):
    jobs, page = [], 1
    while True:
        document = get(api, f"/repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100&page={page}", token)
        if "_error" in document:
            fail(f"the jobs of run {run.get('run_number')}: {document['_error']}")
        batch = [job for job in document.get("jobs") or [] if isinstance(job, dict)]
        if not batch:
            return jobs
        jobs += batch
        page += 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", required=True, help="OWNER/REPO")
    parser.add_argument("--workflow", required=True, help="the workflow's file name, e.g. ci.yml")
    parser.add_argument("--sha", required=True, help="the commit")
    parser.add_argument("--require-job", action="append", metavar="PREFIX",
                        help="jobs whose names start so must have run and passed (default: \"app (part \")")
    parser.add_argument("--api", default="https://api.github.com")
    parser.add_argument("--poll-seconds", type=float, default=60)
    parser.add_argument("--appear-minutes", type=float, default=30, help="give up when no run is there by then")
    parser.add_argument("--timeout-minutes", type=float, default=300)
    a = parser.parse_args(argv)
    api = a.api.rstrip("/")
    split = urllib.parse.urlsplit(api)
    if split.scheme != "https" and split.hostname not in ("127.0.0.1", "localhost", "::1"):
        fail(f"--api must be https: {api}")
    required = a.require_job or ["app (part "]
    token = os.environ.get("GH_TOKEN") or None
    start = time.monotonic()
    last = None
    while True:
        run, error = latest_run(api, a.repo, a.workflow, a.sha, token)
        waited = time.monotonic() - start
        state = error or (f"{a.workflow} #{run.get('run_number')} {run.get('status')}" if run else
                          f"{a.workflow}: no run yet")
        if state != last:
            print(f"wait_ci: {state}", flush=True)
            last = state
        if run is not None and run.get("status") == "completed":
            break
        if run is None and waited > a.appear_minutes * 60:
            fail(f"no run of {a.workflow} for {a.sha[:10]} after {a.appear_minutes:g} min: PyPI not published "
                 "(was main pushed with the tag's commit?)")
        if waited > a.timeout_minutes * 60:
            fail(f"{a.workflow} for {a.sha[:10]} did not finish in {a.timeout_minutes:g} min: PyPI not published "
                 "(re-run this job once it is green)")
        time.sleep(a.poll_seconds)
    jobs = jobs_of(api, a.repo, run, token)
    red = [job for job in jobs if job.get("conclusion") not in GREEN + ("skipped", "neutral")]
    if run.get("conclusion") not in GREEN or red:
        names = ", ".join(f"{job.get('name')} ({job.get('conclusion')})" for job in red) or run.get("conclusion")
        fail(f"{a.workflow} #{run.get('run_number')} is red: {names} - PyPI not published ({run.get('html_url')})")
    for prefix in required:
        matching = [job for job in jobs if str(job.get("name", "")).startswith(prefix)]
        if not matching or any(job.get("conclusion") not in GREEN for job in matching):
            fail(f"{a.workflow} #{run.get('run_number')}: the jobs \"{prefix}...\" did not run and pass "
                 f"({', '.join(str(job.get('conclusion')) for job in matching) or 'none'}) - PyPI not published")
    print(f"wait_ci: {a.workflow} #{run.get('run_number')} green ({len(jobs)} jobs)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
