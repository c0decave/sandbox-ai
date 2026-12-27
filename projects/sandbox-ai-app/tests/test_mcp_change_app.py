"""The Board's MCP part while its project runs (offscreen): "Apply this board's limits to RUN now" runs `sandbox-ai mcp
change NAME RUN --limits ... --json` (asked first), a refusal that names a restart asks the one restart question
(restart_question), and the backend's words."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, i18n, restart_question as RQ, secret_copy, team_build, widgets  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
DIGEST = "sha256:" + "a" * 64
RUN = "session-web"


@pytest.fixture
def homes(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    path = tmp_path / "config" / "sandbox-ai" / "mcp.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"pw": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "none", "memory": "1g"}}))
    return tmp_path


@pytest.fixture
def board_page(qapp, homes, monkeypatch):
    (homes / "cwd").mkdir()
    monkeypatch.chdir(homes / "cwd")
    from sandbox_ai_app.board_view import BoardPage
    view = BoardPage(backend.SandboxAI(), lambda *a, **kw: None, lambda: {"board_grid": 20})
    yield view
    view.deleteLater()


def wait_until(qapp, condition, timeout=10.0):
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return bool(condition())


def apply_button(page):
    return next((b for b in page.inspector_holder.findChildren(QtWidgets.QPushButton)
                 if b.text() == f"Apply this board's limits to {RUN} now"), None)


def test_the_backend_says_mcp_change_as_the_command_takes_it(homes, monkeypatch):
    sai = backend.SandboxAI()
    ran = []
    monkeypatch.setattr(sai, "agents_json", lambda host, args, timeout=600: ran.append((host, args)) or {"ok": True})
    sai.mcp_change("local", RUN, "pw", {"memory": "2g", "cpus": "", "pids": "256"}, ["/data=/srv/x:ro"], keep=True)
    assert ran == [("local", ["mcp", "change", "--limits", "memory=2g,pids=256", "--mount", "/data=/srv/x:ro",
                              "--keep", "--json", "--", "pw", RUN])]
    for bad in (dict(server="a b", limits="memory=1g"), dict(server="pw", limits="memory=1g;rm"),
                dict(server="pw", limits=None), dict(server="pw", limits=None, mounts=["/a\n/b"])):
        with pytest.raises(ValueError):
            sai.mcp_change("local", RUN, bad.pop("server"), bad.pop("limits"), bad.pop("mounts", ()))


def test_apply_now_on_the_mcp_part_changes_the_running_starts_instance(board_page, homes, qapp, monkeypatch):
    sai = board_page.sai
    monkeypatch.setattr(sai, "run_for", lambda path: RUN)
    monkeypatch.setattr(sai, "runs", lambda: {})
    called = []
    monkeypatch.setattr(sai, "mcp_change", lambda host, run, name, limits, mounts=(), keep=False: called.append(
        (host, run, name, limits)) or {"ok": True, "message": "web reaches the MCP server pw in the instance pw.1 now"})
    board_page.add_node("workspace", path=str(homes / "cwd"))
    node = board_page.add_node("mcp", name="pw") or board_page.board.of_kind("mcp")[0]
    board_page.set_prop(node.id, "limits", {"memory": "2g"})
    board_page.inspect_timer.stop()
    board_page.inspected = node.id
    board_page.inspect(board_page.board.node(node.id))
    assert wait_until(qapp, lambda: apply_button(board_page) is not None), "offered while its project runs"
    apply_button(board_page).click()
    assert wait_until(qapp, lambda: called), "sandbox-ai mcp change ran"
    assert called == [("local", RUN, "pw", {"memory": "2g"})]
    assert wait_until(qapp, lambda: any("pw.1" in (text or "") for _, text, _ in widgets.SHOWN))
    asked = [text for _, text, _ in widgets.SHOWN if "Restart session-web's instance of pw" in (text or "")]
    assert asked and "a call it has open ends with an error" in asked[0], "asked first, with what it does"


def test_a_refusal_naming_a_restart_asks_the_one_restart_question(board_page, homes, qapp, monkeypatch):
    ran = []
    monkeypatch.setattr(board_page, "terminal", lambda argv, title, **kw: ran.append((argv, title)))
    # (a restart asks about the secrets its saved options name first, read in the background: test_secret_copy_app)
    monkeypatch.setattr(secret_copy, "gate", lambda *args, **kwargs: False)
    # (and whether the host has the team image of its agents: team_build, read at once here - it names none)
    monkeypatch.setattr(team_build, "background", lambda function, *args, done, **kw: done(function(*args), None))
    words = ["resume", RUN, "--restart", "--mcp-limits", "pw:memory=2g"]
    error = backend.AgentsRefused("started by an older sandbox-ai", "restart", {"restart": words})
    board_page.live_mcp_done("local", RUN, None, error)
    question = [text for _, text, _ in widgets.SHOWN if "needs a restart" in (text or "")][0]
    assert question.startswith(f"{RUN} needs a restart for --mcp-limits pw:memory=2g: restart it now with")
    assert "Its state is kept; the agent continues." in question and "older sandbox-ai" in question
    assert ran and ran[0][0][-5:] == words
    # Words that are no restart of that session are never run.
    assert RQ.checked_words(RUN, ["stop", RUN]) is None and RQ.checked_words(RUN, ["resume", "../x", "--restart"]) \
        is None and RQ.checked_words(RUN, ["resume", RUN, "--restart", "--x\nrm"]) is None


def test_the_new_texts_are_in_every_language():
    from sandbox_ai_app.lang import fi, pl
    for text in ("Apply this board's limits to {run} now", "Set a limit on the part first.", "Apply now",
                 "Restart {run}'s instance of {name} with {limits} now? The agent keeps running; a call it has open "
                 "ends with an error that says so. Other starts keep theirs.",
                 "Only {run}'s instance of the server restarts with them (sandbox-ai mcp change): the agent keeps "
                 "running, a call it has open ends with an error that says so",
                 "{name} needs a restart for {what}: restart it now with {what}? Its state is kept; the agent "
                 "continues.", "its options as they are now"):
        assert i18n.TEXTS[text]["de"] and i18n.TEXTS[text]["de"] != text, text
        assert pl.TEXTS.get(text) and fi.TEXTS.get(text), text
