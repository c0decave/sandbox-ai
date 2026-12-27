"""PyPI goes up only after everything else is green (class review R5-1): release.yml's job `pypi` needs the job
`release` (release_check.py --ci) and the job `ci-green`, which waits for ci.yml of the tagged commit - every job of
it, the app's tests among them - to be green (scripts/wait_ci.py). A version on PyPI is final: a red ci.yml must not
leave it burnt. scripts/wait_ci.py runs here against a local fake of GitHub's API."""
import http.server
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / ".github" / "workflows" / "release.yml"
SCRIPT = ROOT / "scripts" / "wait_ci.py"
SHA = "a" * 40


def job_block(text, job):
    start = text.index(f"\n  {job}:\n")
    following = re.search(r"\n  [A-Za-z][\w-]*:\n", text[start + 1:])
    return text[start:start + 1 + following.start()] if following else text[start:]


def needs(block):
    match = re.search(r"^    needs: \[([^\]]*)\]", block, re.M) or re.search(r"^    needs: (\S+)", block, re.M)
    return {name.strip() for name in match[1].split(",")} if match else set()


def test_pypi_needs_the_release_check_and_a_green_ci_yml():
    text = RELEASE.read_text()
    pypi = job_block(text, "pypi")
    assert {"release", "ci-green", "build", "e2e-pyz", "e2e-appimage", "e2e-macos"} <= needs(pypi), needs(pypi)
    gate = job_block(text, "ci-green")
    assert "scripts/wait_ci.py" in gate and "--workflow ci.yml" in gate and "${{ github.sha }}" in gate
    # read rights only: contents and actions (wait_ci.py reads ci.yml's runs; the user agreed 2026-12-21), no write
    rights = dict(re.findall(r"^      (\w[\w-]*): (\w+)", gate[gate.index("permissions:"):], re.M)[:2])
    assert rights == {"contents": "read", "actions": "read"}, rights
    assert "write" not in gate and "secrets." not in gate
    # the triggers stay as they were: a pushed tag (and a manual run that publishes nothing)
    head = text[:text.index("\njobs:")]
    assert re.search(r"^on:\n  push:\n    tags: \[\"v\*\"\]\n  workflow_dispatch:", head, re.M)


def fake_github(runs, jobs):
    seen = []

    class Api(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            url = urllib.parse.urlsplit(self.path)
            seen.append((url.path, self.headers.get("Authorization")))
            query = dict(urllib.parse.parse_qsl(url.query))
            if url.path == "/repos/o/r/actions/workflows/ci.yml/runs":
                document = {"workflow_runs": [run for run in runs() if run["head_sha"] == query.get("head_sha")]}
            elif re.fullmatch(r"/repos/o/r/actions/runs/\d+/jobs", url.path):
                document = {"jobs": jobs if query.get("page", "1") == "1" else []}
            else:
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(document).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = http.server.HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, seen


def wait(httpd, *extra):
    return subprocess.run([sys.executable, str(SCRIPT), "--api", f"http://127.0.0.1:{httpd.server_port}",
                           "--repo", "o/r", "--workflow", "ci.yml", "--sha", SHA, "--poll-seconds", "0.1",
                           "--appear-minutes", "0.01", "--timeout-minutes", "0.05", *extra],
                          capture_output=True, text=True, timeout=60, env={"PATH": "/usr/bin:/bin"})


def run(status="completed", conclusion="success"):
    return {"id": 7, "run_number": 70, "head_sha": SHA, "event": "push", "status": status, "conclusion": conclusion,
            "html_url": "https://github.com/o/r/actions/runs/7"}


APP_GREEN = [{"name": f"app (part {n})", "conclusion": "success"} for n in range(8)] + \
    [{"name": "killswitch", "conclusion": "success"}]


def test_a_green_ci_run_with_the_app_tests_passes():
    httpd, seen = fake_github(lambda: [run()], APP_GREEN)
    try:
        done = wait(httpd)
    finally:
        httpd.shutdown()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "ci.yml #70" in done.stdout + done.stderr


def test_a_red_ci_run_stops_pypi_and_names_the_job():
    jobs = APP_GREEN[:-1] + [{"name": "killswitch", "conclusion": "failure"}]
    httpd, _ = fake_github(lambda: [run(conclusion="failure")], jobs)
    try:
        done = wait(httpd)
    finally:
        httpd.shutdown()
    text = done.stdout + done.stderr
    assert done.returncode == 1, text
    assert "killswitch" in text and "failure" in text


def test_a_green_run_without_the_app_tests_is_not_enough():
    jobs = [{"name": f"app (part {n})", "conclusion": "skipped"} for n in range(8)]
    httpd, _ = fake_github(lambda: [run()], jobs)
    try:
        done = wait(httpd)
    finally:
        httpd.shutdown()
    assert done.returncode == 1, done.stdout + done.stderr
    assert "app" in done.stdout + done.stderr


def test_no_ci_run_for_the_commit_ends_after_the_appear_time():
    httpd, _ = fake_github(lambda: [], [])
    try:
        done = wait(httpd)
    finally:
        httpd.shutdown()
    text = done.stdout + done.stderr
    assert done.returncode == 1, text
    assert "no run of ci.yml" in text and SHA[:10] in text


def test_a_running_ci_is_waited_for():
    calls = []

    def runs():
        calls.append(1)
        return [run() if len(calls) > 2 else run(status="in_progress", conclusion=None)]

    httpd, _ = fake_github(runs, APP_GREEN)
    try:
        done = wait(httpd, "--timeout-minutes", "1")
    finally:
        httpd.shutdown()
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(calls) >= 3
