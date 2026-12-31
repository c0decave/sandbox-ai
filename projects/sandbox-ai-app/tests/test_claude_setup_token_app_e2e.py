"""The Claude setup token from the app, end to end (the user, 2026-12-29: "build it so that in the app the token can be
given too, and Claude then really starts with it"): kept on the Credentials page, chosen on the Board for a new start,
given with Login… to a session that runs (taken at its next request) and to one that is stopped (taken when it is
resumed) - and each time what Claude Code sends to api.anthropic.com carries that token.

The app's own code runs - the token dialog, Login…'s dialog and questions (answered here), the Board's start options -
and its backend runs the real sandbox-ai as a subprocess. What stands in for a live container is the core test's
(tests/test_credentials_verify_b.py: a user's host with Podman faked, the run's supervisor the real control server in
a thread, the run's connection proxy the real ProxyServer with the proxy.json the launcher wrote). Claude Code itself is
the fake below, doing what the real one does with its login (sandbox/claude_token.py: checked against Claude Code
2.1.358 and its documentation) - so what reaches the server is what the sandbox's Claude Code would send, after the
run's proxy. No step ends in a command to type: every one is a button, a dialog or a question of the app."""
import json
import os
from pathlib import Path
import sys
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, restart_question, session_login_switch as S, widgets  # noqa: E402

REPO = Path(os.environ.get("SANDBOX_AI_HOME") or Path(__file__).resolve().parents[3])
needs_checkout = pytest.mark.skipif(not (REPO / "tests" / "test_credentials_verify_b.py").is_file()
                                    or not sys.platform.startswith("linux"),
                                    reason="needs the sandbox-ai checkout with its tests (SANDBOX_AI_HOME) on Linux")
if (REPO / "tests" / "test_credentials_verify_b.py").is_file():
    sys.path.append(str(REPO / "tests"))
    import test_credentials_verify_b as core  # noqa: E402
    from test_credentials_verify_b import pki  # noqa: E402,F401 - a fixture

pytestmark = needs_checkout
TOKEN = "fake-setup-token-SECRET-" + "0a1b2c3d" * 3  # (no real token: the shape is all that counts)
OLD = "fake-old-oauth-SECRET-0123456789"  # the session's own login file (its earlier /login)
API = "api.anthropic.com"


def fake_claude(run, proxy, pki):
    """One request of Claude Code in RUN's sandbox, as the real one makes it: CLAUDE_CODE_OAUTH_TOKEN of its managed
    settings (/etc/claude-code/managed-settings.json: they win over its environment, and are read again while it runs),
    else of its environment; an empty one is none - then its login file (~/.claude/.credentials.json). Sent as
    `Authorization: Bearer` to api.anthropic.com/v1/messages through the sandbox's connection - the run's proxy. What
    the server got: its Authorization header."""
    managed = run.mounts.get("/etc/claude-code", run.session / "claude-code") / "managed-settings.json"
    settings = json.loads(managed.read_text()).get("env", {}) if managed.exists() else {}
    token = settings.get("CLAUDE_CODE_OAUTH_TOKEN")
    if token is None:
        token = run.config.get("env", {}).get("CLAUDE_CODE_OAUTH_TOKEN")
    if not token:
        login = run.mounts["/root"] / ".claude" / ".credentials.json"
        token = json.loads(login.read_text())["claudeAiOauth"]["accessToken"] if login.exists() else ""
    request = (f"POST /v1/messages?beta=true HTTP/1.1\r\nHost: {API}\r\nAuthorization: Bearer {token}\r\n"
               f"anthropic-beta: claude-code-20250219,oauth-2025-04-20\r\nContent-Length: 2\r\nConnection: close\r\n"
               f"\r\n{{}}").encode()
    return core.wire(proxy, pki, API, request, values=(TOKEN,)).get("authorization")


@pytest.fixture
def world(tmp_path, monkeypatch, qapp, pki):
    """A user's host whose sandbox-ai the app's backend runs (its environment is the app's), every question of the
    app answered yes (kept: (policy key, text)), the Token and Login… dialogs answered by the test, a fake
    api.anthropic.com behind the runs' proxies."""
    here = core.user_host(tmp_path / "here")
    here.started = []
    for key, value in here.env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.chdir(here.workspace)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    asked = []

    def ask(parent, action, title, text, accept, **kw):
        asked.append((action, text))
        return True
    for module in (S, restart_question):
        monkeypatch.setattr(module, "ask_first", ask)

    def accept(dialog_class, fill):
        def run_dialog(dialog):
            fill(dialog)
            return QtWidgets.QDialog.DialogCode.Accepted
        monkeypatch.setattr(dialog_class, "exec", run_dialog)
    accept(S.TokenDialog, lambda dialog: dialog.value.setText(TOKEN))
    accept(S.LoginSwitchDialog, lambda dialog: dialog.choice.setCurrentIndex(dialog.choice.findData("token")))
    api, trust = core.upstream_for(tmp_path, API, core.EchoHeaders)
    page = QtWidgets.QWidget()
    page.sai = backend.SandboxAI()
    yield {"here": here, "page": page, "sai": page.sai, "asked": asked, "tmp": tmp_path, "api": api,
           "pki": {**pki, "upstream": trust}}
    widgets.ThreadCall.wait_all(60)
    api.shutdown()
    for run in here.started:
        run.abandon()
    page.deleteLater()


def wait_for(qapp, condition, seconds=120):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.05)
    return condition()


def proxied(world, run, name, proxy_run=None):
    """RUN's connection proxy toward the fake api.anthropic.com: a connection to the address the start pinned the name
    to (its /etc/hosts) reaches the test's server."""
    return core.RunProxy(world["tmp"] / name, world["pki"], run, core.pinned(run, API),
                         world["api"].server_address[1], proxy_run=proxy_run)


def supervised(world, run, monkeypatch):
    proxy_run = world["tmp"] / f"proxy-{run.run}"
    proxy_run.mkdir(mode=0o700)
    (proxy_run / "allow.json").write_text(json.dumps(json.loads((run.proxy_dir / "proxy.json").read_text())["allow"]))
    run.supervise(proxy_run, monkeypatch)
    return proxy_run


def with_old_login(run):
    """The session's own login file, as its earlier /login left it (the token Claude Code took before)."""
    folder = run.mounts["/root"] / ".claude"
    folder.mkdir(exist_ok=True)
    (folder / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {
        "accessToken": OLD, "refreshToken": "fake-refresh-SECRET", "expiresAt": 4102444800000}}))


def resumed(host, name):
    """`sandbox-ai resume NAME` - the app's Resume (resume_argv) - while its sandbox "runs": the core test's Started,
    with the session's own saved options only (--no-tmux and --no-checkpoint are among them already)."""
    popen = host.popen

    def as_resume(*args, **kwargs):
        return popen(*[word for word in args if word not in ("--no-tmux", "--no-checkpoint")], **kwargs)
    host.popen = as_resume
    try:
        return core.start(host, name, agent="resume")
    finally:
        host.popen = popen


def keep_in_the_app(world, qapp):
    """Credentials › Claude setup token…: the token typed into the app's dialog, kept by sandbox-ai there."""
    kept = []
    S.keep_token(world["page"], world["sai"], "local", then=kept.append)
    assert wait_for(qapp, lambda: kept), widgets.SHOWN
    store = world["here"].home / ".local/share/sandbox-ai/auth/claude-setup-token/token.json"
    assert json.loads(store.read_text())["token"] == TOKEN
    return kept[0]


def login_in_the_app(world, qapp, run, state="running"):
    """Login… on the session's row (or its terminal tab): the setup token chosen, shown, asked, given."""
    name = run.record["name"]
    instance = backend.Instance("session", f"session:{name}", name, run=run.run, session=name, state=state,
                                agent="claude", host="local")
    entry = S.entry(world["page"], instance)
    assert entry[0] == "Login…" and entry[1] is True, entry
    before = len(world["asked"])
    entry[3]()
    assert wait_for(qapp, lambda: any(action == "login-give" for action, _ in world["asked"][before:])), (
        widgets.SHOWN, world["asked"])
    widgets.ThreadCall.wait_all(120)
    qapp.processEvents()
    return name


def test_a_new_start_chosen_on_the_board_sends_the_setup_token_kept_in_the_app(world, qapp):
    fingerprint = keep_in_the_app(world, qapp)
    board = B.from_project(world["sai"], {"version": 1, "agent": "claude"}, str(world["here"].workspace))
    home = board.first("home") or board.add("home")
    B.set_login_choice(home.props, "token")  # (Login from › Claude setup token: what the Board's choice sets)
    assert B.login_choice(home.props) == "token"
    argv = B.launcher_argv(world["sai"], board)
    assert "--auth-setup-token" in argv, argv
    run = core.start(world["here"], *argv)
    proxy = proxied(world, run, "to-api")
    try:
        assert fake_claude(run, proxy, world["pki"]) == f"Bearer {TOKEN}", "Claude Code logged in with the token"
    finally:
        proxy.close()
    assert core.files_with([run.session, run.mounts["/root"]], [TOKEN]) == {}, "the token never enters the sandbox"
    assert fingerprint in json.dumps(json.loads(world["here"].run("login", "--status", "--sessions", "--json").stdout))
    assert run.end()[0] == 0


def test_login_gives_a_running_session_the_token_at_its_next_request_and_a_stopped_one_at_its_resume(
        world, qapp, monkeypatch):
    keep_in_the_app(world, qapp)
    # A session that runs with its own (old) login: it sends that one until Login… gives it the token.
    run = core.start(world["here"], "--no-auth")
    with_old_login(run)
    proxy_run = supervised(world, run, monkeypatch)
    proxy = proxied(world, run, "to-api-running", proxy_run)
    try:
        assert fake_claude(run, proxy, world["pki"]) == f"Bearer {OLD}", "a token kept alone changes no session"
        login_in_the_app(world, qapp, run)
        assert fake_claude(run, proxy, world["pki"]) == f"Bearer {TOKEN}", "taken at its next request, no restart"
    finally:
        proxy.close()
    question = next(text for action, text in world["asked"] if action == "login-give")
    assert "the central setup token" in question and TOKEN not in question
    assert run.end()[0] == 0

    # A session that is stopped: Login… saves it for its next start; resumed (the app's Resume: sandbox-ai resume
    # NAME), its Claude Code sends the token from its first request.
    stopped = core.start(world["here"], "--no-auth")
    with_old_login(stopped)
    assert stopped.end()[0] == 0
    name = login_in_the_app(world, qapp, stopped, state="stopped")
    assert world["sai"].resume_argv("local", name)[-2:] == ["resume", name]
    again = resumed(world["here"], name)
    proxy = proxied(world, again, "to-api-resumed")
    try:
        assert fake_claude(again, proxy, world["pki"]) == f"Bearer {TOKEN}", "the resumed session starts with it"
    finally:
        proxy.close()
    assert core.files_with([again.session, again.mounts["/root"]], [TOKEN]) == {}
    ended = again.end()
    # (resume says a sandbox that ends this soon ended "at once": the fake Podman's ends when the test says so)
    assert ended[0] == 0 or "ended at once" in ended[2], ended
    assert TOKEN not in core.argv_text(world["here"]), "never on a command line"


def test_on_another_host_the_token_is_kept_and_given_there_and_its_session_sends_it(world, qapp, monkeypatch):
    """The same for a host of `sandbox-ai hosts` (the app's commands over ssh, as it builds them): the token kept in
    that host's store from the app, given to its running session with Login…, sent by its Claude Code."""
    here, tmp = world["here"], world["tmp"]
    far = core.user_host(tmp / "far", name="far")
    far.started = here.started
    (far.bin / "sandbox-ai").symlink_to(REPO / "sandbox-ai")
    (tmp / "far-env.json").write_text(json.dumps(far.env))
    (here.bin / "ssh").write_text(core.SSH.replace("PYTHON", sys.executable, 1))
    (here.bin / "ssh").chmod(0o755)
    monkeypatch.setenv("CVB_REMOTE_ENV", str(tmp / "far-env.json"))
    added = here.run("hosts", "add", "lab", "dev@lab.example.org", "--port", "2222",
                     env={"CVB_REMOTE_ENV": str(tmp / "far-env.json")})
    assert added.returncode == 0, added.stderr
    kept = []
    S.keep_token(world["page"], world["sai"], "lab", then=kept.append)
    assert wait_for(qapp, lambda: kept), widgets.SHOWN
    assert json.loads((far.home / ".local/share/sandbox-ai/auth/claude-setup-token/token.json").read_text())[
        "token"] == TOKEN, "kept on that host"
    assert not (here.home / ".local/share/sandbox-ai/auth/claude-setup-token").exists(), "not on this machine"
    run = core.start(far, "--no-auth")
    with_old_login(run)
    proxy_run = supervised(world, run, monkeypatch)
    proxy = proxied(world, run, "to-api-far", proxy_run)
    try:
        assert fake_claude(run, proxy, world["pki"]) == f"Bearer {OLD}"
        name = run.record["name"]
        instance = backend.Instance("session", f"session:{name}", name, run=run.run, session=name, state="running",
                                    agent="claude", host="lab")
        S.entry(world["page"], instance)[3]()
        assert wait_for(qapp, lambda: any(action == "login-give" for action, _ in world["asked"])), widgets.SHOWN
        widgets.ThreadCall.wait_all(120)
        qapp.processEvents()
        assert next(text for action, text in world["asked"] if action == "login-give").startswith("On lab")
        assert fake_claude(run, proxy, world["pki"]) == f"Bearer {TOKEN}", "its Claude Code sends the token now"
    finally:
        proxy.close()
    assert run.end()[0] == 0
    assert TOKEN not in core.argv_text(here) and TOKEN not in core.argv_text(far)
