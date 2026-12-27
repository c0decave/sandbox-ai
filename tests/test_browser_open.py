"""Open a file of the session's workspace in the session's own browser (sandbox-ai browser open START URL|PATH,
browser.py's workspace mounts and browser_live.open_file): the workspaces are mounted READ-ONLY into the browser's
container at the paths the agent sees (/work, /workspaces/NAME), its configuration and run.json name them, a file is
handed over as a file:/// URL below them only (the gate: tests/test_browser_open_gate.py), and what cannot be done says
how: a browser started by an older sandbox-ai has no workspace mounted (stop and start it), a session without a
browser says `sandbox-ai browser start`, a path outside the workspaces is refused, --hide hides files from the agent so
the browser gets no workspace at all. Podman is replaced by recorded answers (the fixture of
tests/test_browser_runtime.py); the e2e tests run the real command line."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()
from test_browser_runtime import ALL_LIMITS, B, L, NS, Podman, bl, live, run_json, start_arguments  # noqa: E402,F401


def mounts_of(a, session, l=NS):
    return [(str(src), dst, mode) for src, dst, mode in B.mounts(a, session, l)]


# -- the mounts: the workspaces, read-only, where the agent sees them --

def make_args(tmp_path, *options, workspaces=None):
    a = L.parse_args(["claude", "--backend", "podman", "--browser", *options] +
                     [x for w in (workspaces or []) for x in ("--workspace", str(w))])
    a.run_id, a.control_dir = "claude-1234abcd", tmp_path / "run"
    a.vpn_profile = None
    a.services = []
    B.check(a, NS)
    a.browser_container["record"]["id"] = "e" * 64
    return a


def test_the_workspaces_are_mounted_read_only_at_the_agents_paths(tmp_path):
    main, other = tmp_path / "proj", tmp_path / "notes"
    main.mkdir(), other.mkdir()
    a = make_args(tmp_path, workspaces=[main, other])
    session = tmp_path / "session"
    session.mkdir()
    found = {dst: (src, mode) for src, dst, mode in mounts_of(a, session)}
    assert found["/work"] == (str(main.resolve()), "ro")
    assert found["/workspaces/notes"] == (str(other.resolve()), "ro")
    assert B.workspace_mounts(a, NS) == [(str(main.resolve()), "/work"), (str(other.resolve()), "/workspaces/notes")]
    argv, _ = B.create_command(a, "pod", a.browser_container, session, NS, set())
    joined = " ".join(argv)
    assert f"type=bind,src={main.resolve()},dst=/work,ro,nodev,nosuid" in joined
    assert "dst=/work,rw" not in joined


def test_a_named_workspace_is_where_the_agent_has_it(tmp_path):
    main, other = tmp_path / "proj", tmp_path / "notes"
    main.mkdir(), other.mkdir()
    a = make_args(tmp_path, workspaces=[main, other])
    a.workspace_name = [f"docs={other}"]
    assert B.workspace_mounts(a, NS)[1] == (str(other.resolve()), "/workspaces/docs")


def test_hide_means_no_workspace_in_the_browser(tmp_path):
    """--hide puts an empty file over what the agent must not read; the browser would see the real one, so it gets
    no workspace at all (and says why)."""
    main = tmp_path / "proj"
    main.mkdir()
    a = make_args(tmp_path, workspaces=[main])
    a.hide = [".env"]
    assert B.workspace_mounts(a, NS) == []
    assert "--hide" in B.workspaces_why(a, NS)
    assert all(dst != "/work" for _, dst, _ in mounts_of(a, tmp_path))
    assert B.config(a)["workspaces"] == [] and B.record(a, "pod")["workspaces"] == []
    assert "--hide" in B.record(a, "pod")["workspaces_why"]


@pytest.mark.parametrize("name", ["with,comma", "with\nbreak"])
def test_a_folder_a_podman_mount_cannot_carry_is_left_out(tmp_path, name):
    main, odd = tmp_path / "proj", tmp_path / name
    main.mkdir(), odd.mkdir()
    a = make_args(tmp_path, workspaces=[main, odd])
    assert B.workspace_mounts(a, NS) == [(str(main.resolve()), "/work")]
    B.mounts(a, tmp_path, NS)  # (no ValueError: the browser must still start)


def test_a_workspace_that_is_not_a_folder_here_is_left_out(tmp_path):
    main = tmp_path / "proj"
    main.mkdir()
    a = make_args(tmp_path, workspaces=[main])
    a.workspaces = [str(main), "sshfs://user@elsewhere/data", str(tmp_path / "gone")]
    assert B.workspace_mounts(a, NS) == [(str(main.resolve()), "/work")]


def test_the_workspaces_of_the_run_win_over_the_starts_options(tmp_path):
    """A browser added while the session runs: the run's own record (run.json workspace_checks: resolved, as the
    start mounted them) says what is where."""
    main, moved = tmp_path / "proj", tmp_path / "other"
    main.mkdir(), moved.mkdir()
    a = make_args(tmp_path, workspaces=[main])
    a.browser_workspaces = [(str(moved), "/work")]
    assert B.workspace_mounts(a, NS) == [(str(moved.resolve()), "/work")]


def test_the_runtime_is_told_the_roots_and_run_json_names_them(tmp_path):
    main = tmp_path / "proj"
    main.mkdir()
    a = make_args(tmp_path, workspaces=[main])
    assert B.config(a)["workspaces"] == ["/work"]
    record = B.record(a, "pod")
    assert record["workspaces"] == ["/work"] and record["workspaces_why"] is None


# -- sandbox-ai browser open START URL|PATH --

def vnc_folder():
    return L.runs_dir() / "session-web.browser-vnc"


def with_browser(live, kind="chromium", control="human", workspaces=("/work",), why=None, old=False, extra=None,
                 checks=True, mounts=None, legacy=False, **record):
    """A running session "web" with a browser in its run.json (browser.record's shape; OLD: as an older sandbox-ai
    wrote it - no workspaces; LEGACY: as the first build of the feature wrote it - the sandbox paths, no host folders)
    whose workspace is live.folder at /work. MOUNTS: [{"host", "sandbox"}] the browser has (default: /work)."""
    if mounts is None:
        mounts = [{"host": str(live.folder.resolve()), "sandbox": "/work"}] if "/work" in workspaces else []
    browser = {"kind": kind, "control": control, "profile": "fresh", "vnc": str(vnc_folder() / "vnc.sock"),
               "container": "agent-session-web-service-browser", "tor": False,
               **({} if old else {"workspaces": list(workspaces), "workspaces_why": why,
                                  **({} if legacy else {"workspace_mounts": mounts})}), **(extra or {})}
    found = {"browser": browser, "components_live": ["browser", "service"],
             **({"workspace_checks": {"workspaces": [{"host": str(live.folder), "sandbox": "/work", "mode": "rw"}]}}
                if checks else {})}
    run = live.make(record={**found, **record})
    vnc_folder().mkdir(exist_ok=True)
    return run


def opened():
    path = vnc_folder() / B.OPEN_REQUEST
    return path.read_text().strip() if path.exists() else None


def put(live, name, text="<p>x</p>"):
    path = live.folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_a_host_path_of_the_workspace_opens_as_the_agents_path(live):
    with_browser(live)
    put(live, "docs/report.html")
    said = []
    result = bl.open_target("web", str(live.folder / "docs" / "report.html"), out=said.append)
    assert result["ok"] and result["url"] == "file:///work/docs/report.html" and result["path"] == "/work/docs/report.html"
    assert opened() == "file:///work/docs/report.html"
    assert oct((vnc_folder() / B.OPEN_REQUEST).stat().st_mode & 0o777) == "0o600"
    assert "/work/docs/report.html" in said[0] and "Chromium" in said[0]
    assert result["kind"] == "chromium" and result["start"] == "web" and not result["notes"]


def test_the_agents_own_path_opens_too(live):
    with_browser(live)
    put(live, "a b/ü.html")
    result = bl.open_target("web", "/work/a b/ü.html")
    assert result["url"] == "file:///work/a%20b/%C3%BC.html"
    assert opened() == "file:///work/a%20b/%C3%BC.html"


def test_a_relative_path_is_of_the_current_folder(live, monkeypatch):
    with_browser(live)
    put(live, "r.html")
    monkeypatch.chdir(live.folder)
    assert bl.open_target("web", "r.html")["url"] == "file:///work/r.html"
    assert bl.open_target("web", "./r.html")["url"] == "file:///work/r.html"


def test_a_folder_opens_too(live):
    with_browser(live)
    (live.folder / "sub").mkdir()
    assert bl.open_target("web", str(live.folder / "sub"))["url"] == "file:///work/sub"


def test_a_web_address_still_opens(live):
    with_browser(live, old=True)  # (it needs no workspace: an older browser takes it as before)
    result = bl.open_target("web", "http://127.0.0.1:8080/index.html?a=1#x")
    assert result["url"] == "http://127.0.0.1:8080/index.html?a=1#x" and result["path"] is None
    assert opened() == "http://127.0.0.1:8080/index.html?a=1#x"


@pytest.mark.parametrize("text", ["javascript:alert(1)", "data:text/html,x", "ftp://x/y", "https://", "http://a b/",
                                  "https://x/\x00", "https://x/\n--new-window", "", "https:/x", "-https://x"])
def test_only_http_and_https_addresses_and_paths_are_taken(live, text):
    with_browser(live)
    with pytest.raises(bl.Refused):
        bl.open_target("web", text)
    assert opened() is None


def test_a_name_without_a_scheme_is_no_address(live):
    with_browser(live)
    with pytest.raises(bl.Refused, match="not inside a workspace.*http://"):
        bl.open_target("web", "example.org/index.html")
    assert opened() is None


def test_a_relative_name_is_this_machines_even_where_the_folder_is_below_work(tmp_path):
    """A relative name is a path of this machine, relative to CWD: never read as the agent's /work path, also where
    CWD lies below /work (a checkout there: it was "no such file: example.org/index.html", 0.2.89 green run)."""
    (tmp_path / "w").mkdir()
    with pytest.raises(ValueError, match="not inside a workspace.*http://"):
        B.open_file_url("example.org/index.html", [(str(tmp_path / "w"), "/work")], cwd="/work/project")
    (tmp_path / "w" / "a.html").write_text("a")
    assert B.open_file_url("/work/a.html", [(str(tmp_path / "w"), "/work")], cwd="/work/project")[1] == "/work/a.html"


@pytest.mark.parametrize("path", ["/etc/passwd", "/tmp", "/", "/work/../etc/passwd", "/workspaces/other/a.html",
                                  "/work2/a.html"])
def test_a_path_outside_the_workspaces_is_refused(live, path):
    with_browser(live)
    with pytest.raises(bl.Refused, match="not inside a workspace|no such file"):
        bl.open_target("web", path)
    assert opened() is None


def test_a_dot_dot_out_of_the_workspace_is_refused_on_the_host_too(live, tmp_path):
    with_browser(live)
    (tmp_path / "secret.txt").write_text("s")
    with pytest.raises(bl.Refused):
        bl.open_target("web", str(live.folder / ".." / ".." / "secret.txt"))
    assert opened() is None


def test_a_link_out_of_the_workspace_is_refused(live, tmp_path):
    with_browser(live)
    (tmp_path / "secret.txt").write_text("s")
    (live.folder / "out").symlink_to(tmp_path / "secret.txt")
    (live.folder / "outdir").symlink_to(tmp_path)
    (live.folder / "inside").symlink_to(put(live, "real.html"))
    for path in (live.folder / "out", live.folder / "outdir" / "secret.txt", "/work/out", "/work/outdir/secret.txt"):
        with pytest.raises(bl.Refused, match="link"):
            bl.open_target("web", str(path))
        assert opened() is None
    assert bl.open_target("web", str(live.folder / "inside"))["url"] == "file:///work/real.html"
    assert bl.open_target("web", "/work/inside")["url"] == "file:///work/inside"


@pytest.mark.parametrize("name", ["a\nb.html", "a\x1b[2J.html", "a\x00b"])
def test_control_characters_in_a_path_are_refused(live, name):
    with_browser(live)
    with pytest.raises(bl.Refused, match="control character"):
        bl.open_target("web", f"/work/{name}")
    assert opened() is None


def test_a_file_that_is_not_there_is_said(live):
    with_browser(live)
    with pytest.raises(bl.Refused, match="no such file"):
        bl.open_target("web", str(live.folder / "missing.html"))


def test_a_file_url_is_taken_below_the_workspaces_only(live):
    with_browser(live)
    put(live, "a.html")
    assert bl.open_target("web", "file:///work/a.html#top")["url"] == "file:///work/a.html#top"
    for url in ("file:///etc/passwd", "file:///work/../etc/passwd", "file://host/work/a.html"):
        with pytest.raises(bl.Refused):
            bl.open_target("web", url)


def test_a_browser_of_an_older_sandbox_ai_has_no_workspace_and_says_so(live):
    with_browser(live, old=True)
    put(live, "a.html")
    with pytest.raises(bl.Refused, match=r"older sandbox-ai.*sandbox-ai browser stop web.*browser start web") as caught:
        bl.open_target("web", str(live.folder / "a.html"))
    assert caught.value.code == "restart-browser" and opened() is None


def test_a_stale_mount_at_the_same_sandbox_path_opens_nothing(live, tmp_path):
    """The browser mounted /workspaces/B from one host folder; the run's /workspaces/B is another folder now (removed,
    added again): a file of the new one is NOT what the browser has there - the same path would show another file."""
    old, new = tmp_path / "oldB", tmp_path / "newB"
    for folder, text in ((old, "OLD"), (new, "NEW")):
        folder.mkdir()
        (folder / "x.html").write_text(text)
    run = with_browser(live, workspaces=("/work", "/workspaces/B"), mounts=[
        {"host": str(live.folder.resolve()), "sandbox": "/work"}, {"host": str(old), "sandbox": "/workspaces/B"}])
    record = json.loads((run / "run.json").read_text())
    record["workspace_checks"]["workspaces"].append({"host": str(new), "sandbox": "/workspaces/B", "mode": "rw"})
    (run / "run.json").write_text(json.dumps(record))
    for text in (str(new / "x.html"), "/workspaces/B/x.html", "file:///workspaces/B/x.html"):
        with pytest.raises(bl.Refused, match=r"browser stop web.*browser start web") as caught:
            bl.open_target("web", text)
        assert caught.value.code == "restart-browser"
    assert opened() is None


def test_the_same_host_folder_at_the_same_path_opens(live, tmp_path):
    folder = tmp_path / "B"
    folder.mkdir()
    (folder / "x.html").write_text("x")
    run = with_browser(live, workspaces=("/work", "/workspaces/B"), mounts=[
        {"host": str(live.folder.resolve()), "sandbox": "/work"}, {"host": str(folder), "sandbox": "/workspaces/B"}])
    record = json.loads((run / "run.json").read_text())
    record["workspace_checks"]["workspaces"].append({"host": str(folder), "sandbox": "/workspaces/B", "mode": "rw"})
    (run / "run.json").write_text(json.dumps(record))
    assert bl.open_target("web", str(folder / "x.html"))["url"] == "file:///workspaces/B/x.html"


def test_a_record_with_sandbox_paths_only_says_to_restart_the_browser(live):
    """A browser of the feature's first build recorded where the workspaces are in the sandbox, not which host folders:
    nothing says that the mount is the run's folder - restart-browser, a web address still opens."""
    with_browser(live, legacy=True)
    put(live, "a.html")
    with pytest.raises(bl.Refused, match=r"browser stop web.*browser start web") as caught:
        bl.open_target("web", str(live.folder / "a.html"))
    assert caught.value.code == "restart-browser" and opened() is None
    assert bl.open_target("web", "http://127.0.0.1:1/")["ok"]


def test_a_browser_without_a_workspace_says_why(live):
    with_browser(live, workspaces=(), why=B.HIDE_WHY)
    put(live, "a.html")
    with pytest.raises(bl.Refused, match="--hide") as caught:
        bl.open_target("web", str(live.folder / "a.html"))
    assert caught.value.code == "no-workspace"


def test_a_workspace_added_while_the_session_runs_is_not_mounted(live, tmp_path):
    """workspace add mounts into the agent's namespaces only: the browser has no such folder - said, not a blank page."""
    added = tmp_path / "added"
    added.mkdir()
    (added / "x.html").write_text("x")
    with_browser(live)
    (L.runs_dir() / "session-web" / "workspaces.json").write_text(json.dumps({"version": 1, "workspaces": [
        {"host": str(added), "sandbox": "/workspaces/added", "mode": "rw", "state": "attached", "kind": "dir"}]}))
    with pytest.raises(bl.Refused, match="added while the session runs"):
        bl.open_target("web", str(added / "x.html"))
    with pytest.raises(bl.Refused, match="added while the session runs"):
        bl.open_target("web", "/workspaces/added/x.html")
    assert opened() is None


def test_a_session_without_a_browser_names_the_command_that_starts_one(live):
    live.make(record={"components_live": ["browser"]})
    put(live, "a.html")
    with pytest.raises(bl.Refused, match=r"has no browser now: sandbox-ai browser start web") as caught:
        bl.open_target("web", str(live.folder / "a.html"))
    assert caught.value.code == "no-browser"
    with pytest.raises(bl.Refused, match="has no browser now"):
        bl.open_target("web", "http://127.0.0.1:1/")


@pytest.mark.parametrize("change, words", [({"state": "paused"}, "is paused"), ({"record": {"kind": "mcp"}}, "MCP|no agent")])
def test_a_session_that_cannot_have_one_is_refused_as_the_other_commands_do(live, change, words):
    live.make(**change)
    with pytest.raises(bl.Refused, match=words):
        bl.open_target("web", "http://127.0.0.1:1/")


def test_firefox_and_tor_browser_say_what_happens(live):
    with_browser(live, kind="firefox")
    put(live, "a.html")
    notes = bl.open_target("web", "/work/a.html")["notes"]
    assert any("started again" in note for note in notes)
    with_browser(live, kind="torbrowser", tor=True, extra={"tor": True})
    notes = bl.open_target("web", "/work/a.html")["notes"]
    assert any("Tor" in note and "network" in note for note in notes), notes


def test_a_dry_run_writes_nothing(live):
    with_browser(live)
    put(live, "a.html")
    result = bl.open_target("web", "/work/a.html", dry_run=True)
    assert result["dry_run"] is True and result["url"] == "file:///work/a.html" and "would open" in result["message"]
    assert opened() is None
    with pytest.raises(bl.Refused):  # (every check runs)
        bl.open_target("web", "/etc/passwd", dry_run=True)


def test_without_its_display_folder_it_says_so(live):
    run = with_browser(live)
    vnc_folder().rmdir()
    put(live, "a.html")
    with pytest.raises(bl.Refused, match="display folder"):
        bl.open_target("web", "/work/a.html")


def test_the_agent_driven_browser_says_you_do_not_see_it(live):
    with_browser(live, control="agent", extra={"vnc": None})
    put(live, "a.html")
    assert "do not see" in bl.open_target("web", "/work/a.html")["message"]


def test_a_second_open_replaces_one_the_runtime_has_not_taken(live):
    with_browser(live)
    put(live, "a.html"), put(live, "b.html")
    bl.open_target("web", "/work/a.html")
    bl.open_target("web", "/work/b.html")
    assert opened() == "file:///work/b.html"


# -- a browser started now gets the run's workspaces --

def test_a_browser_started_while_the_session_runs_mounts_its_workspaces_read_only(live, tmp_path):
    """browser start: the run's workspaces (the start's and those added since) at the agent's paths, read-only; run.json
    and the runtime's configuration name them (the roots of the gate)."""
    added = tmp_path / "added"
    added.mkdir()
    run = live.make(record={"workspace_checks": {"workspaces": [{"host": str(live.folder), "sandbox": "/work",
                                                                  "mode": "rw"}]}})
    (run / "workspaces.json").write_text(json.dumps({"version": 1, "workspaces": [
        {"host": str(added), "sandbox": "/workspaces/added", "mode": "rw", "state": "attached", "kind": "dir",
         "since": 1}]}))
    live.start()
    created = " ".join(live.podman.created()[0])
    assert f"type=bind,src={live.folder.resolve()},dst=/work,ro,nodev,nosuid" in created
    assert f"type=bind,src={added.resolve()},dst=/workspaces/added,ro,nodev,nosuid" in created
    browser = run_json(live)["browser"]
    assert browser["workspaces"] == ["/work", "/workspaces/added"] and browser["workspaces_why"] is None
    assert browser["workspace_mounts"] == [{"host": str(live.folder.resolve()), "sandbox": "/work"},
                                           {"host": str(added.resolve()), "sandbox": "/workspaces/added"}]
    assert json.loads((live.session / B.CONFIG_FILE).read_text())["workspaces"] == ["/work", "/workspaces/added"]


def test_a_workspace_of_the_runs_record_that_is_gone_is_left_out(live):
    run = live.make(record={"workspace_checks": {"workspaces": [
        {"host": str(live.folder), "sandbox": "/work", "mode": "rw"},
        {"host": str(live.folder / "gone"), "sandbox": "/workspaces/gone", "mode": "rw"}]}})
    live.start()
    assert run_json(live)["browser"]["workspaces"] == ["/work"]


def test_hide_in_the_sessions_options_gives_the_browser_no_workspace(live):
    run = live.make(options=("--backend", "podman", "--hide", ".env"))
    live.start()
    created = " ".join(live.podman.created()[0])
    assert "dst=/work" not in created
    browser = run_json(live)["browser"]
    assert browser["workspaces"] == [] and "--hide" in browser["workspaces_why"]


def test_hide_in_the_run_gives_a_browser_started_later_no_workspace(live):
    """run.json's hide list is what the run hides from the agent: a browser added while it runs is judged by it too,
    whatever the start's options say now."""
    live.make(record={"hide": [".env"]})
    live.start()
    created = " ".join(live.podman.created()[0])
    assert "dst=/work" not in created
    browser = run_json(live)["browser"]
    assert browser["workspaces"] == [] and browser["workspace_mounts"] == [] and "--hide" in browser["workspaces_why"]


# -- the file:/// form takes the same host-side look as the path --

def test_a_file_url_of_a_link_out_of_the_workspace_is_refused_like_its_path(live, tmp_path):
    with_browser(live)
    (tmp_path / "secret.txt").write_text("s")
    (live.folder / "out").symlink_to(tmp_path / "secret.txt")
    (live.folder / "outdir").symlink_to(tmp_path)
    for text in ("file:///work/out", "file:///work/outdir/secret.txt", "file:///work/out#x"):
        for dry in (True, False):
            with pytest.raises(bl.Refused, match="link"):
                bl.open_target("web", text, dry_run=dry)
    assert opened() is None


def test_a_file_url_of_a_file_that_is_not_there_is_refused_like_its_path(live):
    with_browser(live)
    for dry in (True, False):
        with pytest.raises(bl.Refused, match="no such file"):
            bl.open_target("web", "file:///work/missing.html", dry_run=dry)
    assert opened() is None


def test_a_file_url_keeps_its_query_and_fragment_and_a_link_inside_is_followed(live):
    with_browser(live)
    (live.folder / "inside").symlink_to(put(live, "real.html"))
    result = bl.open_target("web", "file:///work/inside?a=1#top")
    assert result["url"] == "file:///work/inside?a=1#top" and result["path"] == "/work/inside"
    assert opened() == "file:///work/inside?a=1#top"
    put(live, "a b.html")
    assert bl.open_target("web", "file:///work/a%20b.html")["url"] == "file:///work/a%20b.html"


# -- workspace remove reaches the browser that has the folder mounted --

def browser_with_added(live, tmp_path):
    """A running session whose browser (started now) has /workspaces/added mounted read-only; returns (run, folder)."""
    added = tmp_path / "added"
    added.mkdir()
    (added / "secret.html").write_text("s")
    run = live.make(record={"workspace_checks": {"workspaces": [{"host": str(live.folder), "sandbox": "/work",
                                                                  "mode": "rw"}]}})
    registry = run / "workspaces.json"
    registry.write_text(json.dumps({"version": 1, "workspaces": [
        {"host": str(added), "sandbox": "/workspaces/added", "mode": "rw", "state": "attached", "kind": "dir",
         "since": 1}]}))
    live.start()
    assert "dst=/workspaces/added,ro" in " ".join(live.podman.created()[0])
    return registry, added


def removed(registry):
    data = json.loads(registry.read_text())
    for entry in data["workspaces"]:
        entry["state"] = "removed"
    registry.write_text(json.dumps(data))


def restart(live, path, said):
    record = bl.mcp().net_module().running()["session-web"]
    live.ports.discard(9222)
    return bl.restart_without(record, path, out=said.append, run=live.podman, popen=live.popen,
                              sleep=lambda s: live.ports.add(9222))


def test_a_removed_workspace_is_gone_from_the_browser_that_had_it(live, tmp_path):
    """A mount cannot be taken from a running container: the browser is made again without it - as browser stop and
    browser start with the same settings would - and the one line says its tabs are closed."""
    registry, added = browser_with_added(live, tmp_path)
    removed(registry)
    said = []
    assert restart(live, "/workspaces/added", said) is True
    assert len([c for c in live.podman.calls if c[:1] == ["rm"]]) == 1
    created = [" ".join(c) for c in live.podman.created()]
    assert len(created) == 2 and "dst=/workspaces/added" not in created[1] and "dst=/work,ro" in created[1]
    browser = run_json(live)["browser"]
    assert browser["workspaces"] == ["/work"] and browser["kind"] == "chromium" and browser["control"] == "human"
    assert len(said) == 1 and "restarted" in said[0] and "tabs" in said[0] and "/workspaces/added" in said[0]
    # and it opens nothing of the removed folder any more
    with pytest.raises(bl.Refused):
        bl.open_target("web", str(added / "secret.html"))


def test_the_browser_is_restarted_with_the_settings_it_had(live, tmp_path):
    registry, _ = browser_with_added(live, tmp_path)
    bl.stop("web", out=lambda text: None, run=live.podman)
    live.start("firefox", "both", "session")
    registry_data = json.loads(registry.read_text())
    assert registry_data["workspaces"]
    removed(registry)
    assert restart(live, "/workspaces/added", []) is True
    browser = run_json(live)["browser"]
    assert (browser["kind"], browser["control"], browser["profile"]) == ("firefox", "both", "session")
    assert "dst=/workspaces/added" not in " ".join(live.podman.created()[-1])


def test_a_browser_that_does_not_have_the_folder_is_left_alone(live, tmp_path):
    browser_with_added(live, tmp_path)
    before = list(live.podman.calls)
    said = []
    assert restart(live, "/workspaces/other", said) is False
    assert live.podman.calls == before and said == []
    live.make(record={"components_live": ["browser"]})  # (no browser at all)
    assert restart(live, "/workspaces/added", said) is False and said == []


def test_a_browser_that_cannot_be_started_again_is_stopped_and_it_is_said(live, tmp_path):
    registry, _ = browser_with_added(live, tmp_path)
    removed(registry)
    path = L.runs_dir() / "session-web" / "run.json"
    record = json.loads(path.read_text())
    record["components_live"] = ["service"]  # (a run that cannot take a browser while it runs: start refuses)
    path.write_text(json.dumps(record))
    said = []
    assert restart(live, "/workspaces/added", said) is True
    assert run_json(live).get("browser") is None and any(c[:1] == ["rm"] for c in live.podman.calls)
    assert len(said) == 1 and "stopped" in said[0] and "not started again" in said[0] and "browser start web" in said[0]


def test_a_remove_that_failed_leaves_the_browser_alone(live, tmp_path):
    """The workspace is still in the run's registry (attached): nothing was taken away, nothing is restarted."""
    browser_with_added(live, tmp_path)
    before = list(live.podman.calls)
    said = []
    assert restart(live, "/workspaces/added", said) is False  # (still listed: a restart would mount it again)
    assert live.podman.calls == before and said == []
