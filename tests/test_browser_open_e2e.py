"""`sandbox-ai browser open` through ./sandbox-ai (the entry point; tests/live_fakes.py's fake host and Podman, the
session's supervisor a stand-in served by the real control-socket code - the fixture of test_browser_runtime_e2e.py):
the browser started with the workspace mounted read-only, a file of it handed over as the request the browser's runtime
takes, every refusal as the command line says it, --json, --dry-run, the browser of an older version, a session without a
browser, and the runtime's own gate on what the command wrote."""
import importlib.util
import json
from pathlib import Path

import pytest

from live_fakes import ROOT
from test_browser_runtime_e2e import BROWSER_IMAGE, containers, session  # noqa: F401

SPEC = importlib.util.spec_from_file_location("browser_runtime_open_e2e", ROOT / "sandbox" / "browser_runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)


def with_checks(session):
    """The run's own record of its workspaces, as a real run writes it (run.json workspace_checks: resolved folders):
    the listing branch of `browser open`, not only the fallback to the run's "workspace"."""
    path = session.run / "run.json"
    record = json.loads(path.read_text())
    record["workspace_checks"] = {"workspaces": [{"host": str(Path(session.host.workspace).resolve()),
                                                  "sandbox": "/work", "mode": "rw"}]}
    path.write_text(json.dumps(record))


def started(session):
    host = session.host
    with_checks(session)
    host.add_image(BROWSER_IMAGE, labels={"sandbox-ai.role": "browser"})
    done = host.run("browser", "start", "web", "chromium", "--json")
    assert done.returncode == 0, done.stdout + done.stderr
    return host, session.run.with_name("session-web.browser-vnc")


def test_the_browser_started_has_the_workspace_read_only_and_a_file_opens_through_the_runtimes_gate(session):
    host, folder = started(session)
    made = " ".join(containers(host)["agent-session-web-service-browser"]["args"])
    workspace = Path(host.workspace).resolve()
    assert f"src={workspace},dst=/work,ro,nodev,nosuid" in made and "dst=/work,rw" not in made
    config = json.loads((session.folder / "browser.json").read_text())
    assert config["workspaces"] == ["/work"]
    assert json.loads((session.run / "run.json").read_text())["browser"]["workspaces"] == ["/work"]
    assert json.loads((session.run / "run.json").read_text())["browser"]["workspace_mounts"] == [
        {"host": str(workspace), "sandbox": "/work"}]
    (workspace / "docs").mkdir()
    (workspace / "docs" / "r eport.html").write_text("<h1>x</h1>")
    done = host.run("browser", "open", "web", str(workspace / "docs" / "r eport.html"), "--json")
    assert done.returncode == 0, done.stdout + done.stderr
    answer = json.loads(done.stdout)
    assert answer["ok"] and answer["url"] == "file:///work/docs/r%20eport.html" and answer["path"] == "/work/docs/r eport.html"
    assert (folder / "open.url").read_text() == "file:///work/docs/r%20eport.html\n"
    # What the command wrote is what the container's runtime takes (its own gate, with the roots of its configuration).
    taken = rt.take_open_request(folder, rt.open_roots(config), )
    assert taken == "file:///work/docs/r%20eport.html" and not (folder / "open.url").exists()


def test_the_command_line_says_what_it_did_and_opens_a_web_address_too(session):
    host, folder = started(session)
    (Path(host.workspace) / "a.html").write_text("x")
    done = host.run("browser", "open", "web", "/work/a.html")
    assert done.returncode == 0 and "opening /work/a.html in its Chromium" in done.stdout, done.stderr
    assert (folder / "open.url").read_text() == "file:///work/a.html\n"
    done = host.run("browser", "open", "web", "http://127.0.0.1:8080/x?y=1")
    assert done.returncode == 0 and (folder / "open.url").read_text() == "http://127.0.0.1:8080/x?y=1\n"


@pytest.mark.parametrize("target", ["/etc/passwd", "/work/../etc/passwd", "file:///etc/passwd", "file://host/work/a.html",
                                    "javascript:alert(1)", "../../etc/passwd", "example.org"])
def test_what_is_outside_the_workspaces_is_refused_and_nothing_is_written(session, target):
    host, folder = started(session)
    done = host.run("browser", "open", "web", "--", target)
    assert done.returncode == 1 and done.stdout == "" and done.stderr.startswith("sandbox-ai browser:"), done.stderr
    assert not (folder / "open.url").exists()
    as_json = host.run("browser", "open", "web", "--json", "--", target)
    answer = json.loads(as_json.stdout)
    assert as_json.returncode == 1 and answer["ok"] is False and answer["error"] and answer["code"]


def test_a_link_in_the_workspace_that_points_out_is_refused(session, tmp_path):
    host, folder = started(session)
    (Path(host.workspace) / "out").symlink_to("/etc/hostname")
    done = host.run("browser", "open", "web", "/work/out")
    assert done.returncode == 1 and "link" in done.stderr and not (folder / "open.url").exists(), done.stderr


def test_a_dry_run_checks_and_writes_nothing(session):
    host, folder = started(session)
    (Path(host.workspace) / "a.html").write_text("x")
    done = host.run("browser", "open", "web", "/work/a.html", "--dry-run", "--json")
    answer = json.loads(done.stdout)
    assert done.returncode == 0 and answer["dry_run"] is True and answer["url"] == "file:///work/a.html"
    assert not (folder / "open.url").exists()
    assert host.run("browser", "open", "web", "/etc/passwd", "--dry-run").returncode == 1


def test_a_browser_of_an_older_version_says_how_to_get_the_mount(session):
    host, folder = started(session)
    record = json.loads((session.run / "run.json").read_text())
    for key in ("workspaces", "workspaces_why"):
        record["browser"].pop(key)  # (as an older sandbox-ai wrote it)
    (session.run / "run.json").write_text(json.dumps(record))
    (Path(host.workspace) / "a.html").write_text("x")
    done = host.run("browser", "open", "web", "/work/a.html", "--json")
    answer = json.loads(done.stdout)
    assert done.returncode == 1 and answer["code"] == "restart-browser"
    assert "sandbox-ai browser stop web" in answer["error"] and "browser start web" in answer["error"]
    assert not (folder / "open.url").exists()
    # (an address needs no workspace: an older browser takes it as before)
    assert host.run("browser", "open", "web", "https://example.org/").returncode == 0


def test_a_session_without_a_browser_names_the_command_that_starts_one(session):
    done = session.host.run("browser", "open", "web", "/work/a.html", "--json")
    answer = json.loads(done.stdout)
    assert done.returncode == 1 and answer["code"] == "no-browser" and "sandbox-ai browser start web" in answer["error"]


def test_the_command_is_in_the_help_and_completes_its_start(session):
    host = session.host
    helped = host.run("browser", "open", "--help")
    assert helped.returncode == 0 and "URL|PATH" in helped.stdout and "--dry-run" in helped.stdout
    assert "open" in host.run("browser", "--help").stdout


def test_the_file_url_form_is_looked_at_on_the_host_like_the_path_form(session):
    host, folder = started(session)
    assert json.loads((session.run / "run.json").read_text())["workspace_checks"]["workspaces"][0]["sandbox"] == "/work"
    workspace = Path(host.workspace)
    (workspace / "out").symlink_to("/etc/hostname")
    (workspace / "a.html").write_text("x")
    for target in ("/work/out", "file:///work/out", "file:///work/missing.html"):
        for extra in ((), ("--dry-run",)):
            done = host.run("browser", "open", "web", "--json", *extra, "--", target)
            answer = json.loads(done.stdout)
            assert done.returncode == 1 and answer["ok"] is False, (target, extra, done.stdout)
            assert not (folder / "open.url").exists()
    done = host.run("browser", "open", "web", "--json", "--", "file:///work/a.html#top")
    assert json.loads(done.stdout)["url"] == "file:///work/a.html#top"
    assert (folder / "open.url").read_text() == "file:///work/a.html#top\n"
