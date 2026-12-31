"""Dead-end round R25 of the 0.2.90 gate (pass 3): network, approvals, secrets, logins. What still ended in a line to
type or a "not possible" here: a secret's name that is none in the Git and publish logins, the identities and
login --from-secret (no nearest name asked), an API key given where the Claude setup token was asked for, a
wildcard or TCP target of the start's options that `net revoke` could not take back (no restart offered), a browser
question allowed on a host without a program to open it, and a host's start named HOST:NAME in net, secrets give,
git-logins give, login give, approvals and mode. Through the real entry points (./sandbox-ai, net.main, the
module's own functions on a pseudo-terminal)."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_net import fake_resolver, net as tnet, no_login_runtime, sandbox  # noqa: E402,F401 - the fixtures

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    env = {"XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CACHE_HOME": str(tmp_path / "cache"),
           "SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_SECRETS_PLAIN": "1", "SANDBOX_AI_NO_UPDATE_CHECK": "1", "NO_COLOR": "1"}
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("SANDBOX_AI_FIX", raising=False)
    (tmp_path / "ws").mkdir()
    return {**os.environ, **env}, tmp_path / "ws"


def sandbox_ai(env, cwd, *args, data=None):
    return subprocess.run([str(ROOT / "sandbox-ai"), *args], cwd=cwd, env=env, input=data,
                          stdin=None if data is not None else subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=120)


def on_a_terminal(env, cwd, args, respond, timeout=60):
    """`sandbox-ai ARGS` on a pseudo-terminal; RESPOND(what it said so far) -> a line to type now, or None."""
    import pty
    import select
    import time
    controller, terminal = pty.openpty()
    process = subprocess.Popen([str(ROOT / "sandbox-ai"), *args], cwd=cwd, env=env, stdin=terminal, stdout=terminal,
                               stderr=terminal, close_fds=True)
    os.close(terminal)
    said, deadline = b"", time.monotonic() + timeout
    while time.monotonic() < deadline:
        if select.select([controller], [], [], 0.2)[0]:
            try:
                more = os.read(controller, 65536)
            except OSError:
                break
            if not more:
                break
            said += more
            line = respond(said.decode(errors="replace"))
            if line is not None:
                os.write(controller, line.encode() + b"\n")
        elif process.poll() is not None:
            break
    if process.poll() is None:
        process.kill()
    process.wait()
    os.close(controller)
    return process.returncode, said.decode(errors="replace").replace("\r\n", "\n")


def once(text, answer):
    """A RESPOND that types ANSWER once TEXT was said (each time it is said anew)."""
    seen = [0]

    def respond(said):
        count = said.count(text)
        if count > seen[0]:
            seen[0] = count
            return answer
        return None
    return respond


# --- a secret's name that is none: the nearest one asked in the Git and publish logins, identities, --from-secret ---

@pytest.mark.parametrize("args, shown", [
    (["git-logins", "add", "https://git.example.org", "--secret", "my-token"], "git-logins"),
    (["publish-logins", "add", "pypi", "--secret", "my-token"], "publish-logins"),
])
def test_a_login_with_a_secret_name_that_is_none_names_the_nearest_and_asks_for_it(isolated, args, shown):
    """Was: "--secret is a secret's name (letters, digits, _)" - neither why nor the name to take; `secrets set`
    asked for the nearest name already (0.2.91), the logins that name a secret did not."""
    env, ws = isolated
    done = sandbox_ai(env, ws, *args)
    assert done.returncode == 1, done.stderr
    assert "environment variable" in done.stderr and "use my_token instead" in done.stderr, done.stderr
    status, said = on_a_terminal(env, ws, args, lambda said: (
        "y" if said.endswith("instead? [Y/n] ") else "n" if said.rstrip().endswith("[Y/n]") else None))
    assert "Use my_token instead? [Y/n]" in said and status == 0, said
    listed = sandbox_ai(env, ws, shown, "list", "--json")
    assert [entry["secret"] for entry in json.loads(listed.stdout)] == ["my_token"]


def test_a_login_edit_and_an_identity_take_the_nearest_name_too(isolated):
    env, ws = isolated
    assert sandbox_ai(env, ws, "git-logins", "add", "https://git.example.org", "--secret", "TOKEN").returncode == 0
    status, said = on_a_terminal(env, ws, ["git-logins", "edit", "https://git.example.org", "--secret", "x.y"],
                                 lambda said: "y" if said.endswith("instead? [Y/n] ") else (
                                     "n" if said.rstrip().endswith("[Y/n]") else None))
    assert status == 0 and "with the secret x_y" in said, said
    assert sandbox_ai(env, ws, "identities", "add", "work", "--name", "A", "--email", "a@example.org").returncode == 0
    done = sandbox_ai(env, ws, "identities", "login", "work", "https://git.example.org", "--secret", "x.y")
    assert done.returncode == 1 and "use x_y instead" in done.stderr, done.stderr
    status, said = on_a_terminal(env, ws, ["identities", "login", "work", "https://git.example.org", "--secret",
                                           "x.y"], once("instead? [Y/n]", "y"))
    assert status == 0, said
    assert "x_y" in sandbox_ai(env, ws, "identities", "show", "work").stdout


def test_setup_token_from_a_secret_name_that_is_none_asks_for_the_nearest(isolated):
    env, ws = isolated
    assert sandbox_ai(env, ws, "secrets", "set", "my_token", data="sk-ant-oat01-" + "a" * 40 + "\n").returncode == 0
    done = sandbox_ai(env, ws, "login", "claude", "--setup-token", "--from-secret", "my-token")
    assert done.returncode == 1 and "use my_token instead" in done.stderr, done.stderr
    status, said = on_a_terminal(env, ws, ["login", "claude", "--setup-token", "--from-secret", "my-token"],
                                 once("instead? [Y/n]", "y"))
    assert status == 0 and "Kept the Claude setup token" in said, said


# --- an API key where the setup token was asked for: kept as a secret after one question ------------------------------

API_KEY = "sk-ant-api03-" + "b" * 40


def test_an_api_key_given_as_the_setup_token_is_kept_as_a_secret_after_one_question(isolated):
    """Was: "this is an API key ...: give it as one (sandbox-ai secrets set ANTHROPIC_KEY, then --api-key ...)" -
    the key typed (hidden) once, then to be pasted again into another command."""
    env, ws = isolated
    done = sandbox_ai(env, ws, "login", "claude", "--setup-token", data=API_KEY + "\n")
    assert done.returncode == 1 and "secrets set ANTHROPIC_KEY" in done.stderr, done.stderr
    responses = iter([API_KEY, ""])

    def respond(said):
        if said.rstrip().endswith("make one now):") and respond.step == 0 or \
                said.endswith("instead? [Y/n] ") and respond.step == 1:
            respond.step += 1
            return next(responses)
        return None
    respond.step = 0
    status, said = on_a_terminal(env, ws, ["login", "claude", "--setup-token"], respond)
    assert "keep it as the secret ANTHROPIC_KEY instead? [Y/n]" in said and status == 0, said
    assert "--api-key api.anthropic.com=ANTHROPIC_API_KEY=ANTHROPIC_KEY" in said and API_KEY not in said, said
    assert sandbox_ai(env, ws, "secrets", "relay", "ANTHROPIC_KEY").stdout == API_KEY + "\n"
    status_json = json.loads(sandbox_ai(env, ws, "login", "--status", "--json").stdout)
    assert not status_json.get("claude_setup_token"), "the key was not kept as a setup token"
    # a name taken: the next free one, never the kept one replaced
    responses = iter([API_KEY.replace("b", "c"), "y"])
    respond.step = 0
    status, said = on_a_terminal(env, ws, ["login", "claude", "--setup-token"], respond)
    assert "the secret ANTHROPIC_KEY_2 instead" in said and status == 0, said
    assert sandbox_ai(env, ws, "secrets", "relay", "ANTHROPIC_KEY").stdout == API_KEY + "\n"
    # declined: nothing kept
    responses = iter([API_KEY.replace("b", "d"), "n"])
    respond.step = 0
    status, said = on_a_terminal(env, ws, ["login", "claude", "--setup-token"], respond)
    assert status == 1 and "nothing was kept" in said, said
    assert "ANTHROPIC_KEY_3" not in sandbox_ai(env, ws, "secrets", "list").stdout


def test_an_api_key_in_the_secret_named_says_how_a_start_uses_that_secret(isolated):
    env, ws = isolated
    assert sandbox_ai(env, ws, "secrets", "set", "CONSOLE_KEY", data=API_KEY + "\n").returncode == 0
    done = sandbox_ai(env, ws, "login", "claude", "--setup-token", "--from-secret", "CONSOLE_KEY")
    assert done.returncode == 1, done.stderr
    assert "--api-key api.anthropic.com=ANTHROPIC_API_KEY=CONSOLE_KEY" in done.stderr, done.stderr
    assert "secrets set ANTHROPIC_KEY" not in done.stderr


# --- net revoke of a wildcard or a TCP target the start's options gave: the restart without it ------------------------

def started_with(sandbox, **more):
    record = json.loads((sandbox["run"] / "run.json").read_text())
    (sandbox["run"] / "run.json").write_text(json.dumps({**record, **more}))


def test_revoke_of_a_wildcard_the_start_gave_offers_the_restart_without_it(sandbox):
    """Was: "*.start.example was given at the start: it stays until the run ends" - and no way on."""
    started_with(sandbox, start="web", allow_wildcards=["*.start.example"],
                 reach=[{"kind": "wildcard", "what": "*.start.example", "source": "option"}],
                 start_options=["--allow-domain", "start.example"])
    lines = []
    assert tnet.main(["revoke", "--allow-host", "*.start.example", "--json"], out=lines.append,
                     resolver=fake_resolver) == 1
    refusal = json.loads(lines[-1])
    assert "given at the start" in refusal["error"] and "a restart without it" in refusal["error"], refusal
    assert refusal["code"] == "restart"
    assert refusal["restart"] == ["resume", "web", "--restart", "--drop-option", "--allow-domain=start.example"]
    # from its project file: the refusal alone (the file is where it goes)
    started_with(sandbox, reach=[{"kind": "wildcard", "what": "*.start.example", "source": "project"}])
    lines.clear()
    assert tnet.main(["revoke", "--allow-host", "*.start.example", "--json"], out=lines.append,
                     resolver=fake_resolver) == 1
    assert json.loads(lines[-1])["restart"] is None and json.loads(lines[-1])["code"] == "refused", lines


def test_revoke_of_a_tcp_target_the_start_gave_offers_the_restart_without_it(sandbox):
    started_with(sandbox, start="web", reach=[{"kind": "tcp", "what": "93.184.216.34:8443", "source": "option"}],
                 start_options=["--allow-tcp=93.184.216.34:8443"])
    lines = []
    assert tnet.main(["revoke", "--allow-tcp", "93.184.216.34:8443", "--json"], out=lines.append,
                     resolver=fake_resolver) == 1
    refusal = json.loads(lines[-1])
    assert "opened by its start" in refusal["error"] and refusal["code"] == "restart", refusal
    assert refusal["restart"] == ["resume", "web", "--restart", "--drop-option", "--allow-tcp=93.184.216.34:8443"]


def test_started_refusal(sandbox):
    """The contract of started_refusal: the restart only where the start's own options gave every value."""
    record = {"start": "web", "reach": [{"kind": "tcp", "what": "192.0.2.1:22", "source": "option"},
                                        {"kind": "tcp", "what": "192.0.2.2:22", "source": "again"}],
              "start_options": ["--allow-tcp", "192.0.2.1:22", "--allow-tcp", "192.0.2.2:22"]}
    happy = tnet.started_refusal("x", record, "tcp", ["192.0.2.1:22"])
    assert happy.restart == ["resume", "web", "--restart", "--drop-option", "--allow-tcp=192.0.2.1:22"]
    assert not hasattr(tnet.started_refusal("x", record, "tcp", ["192.0.2.1:22", "192.0.2.2:22"]), "restart")
    assert str(tnet.started_refusal("x", {}, "wildcard", ["*.a.example"])) == "x"


# --- a browser question allowed on a host without a browser: allowed, said where to open it -------------------------

def test_a_browser_question_on_a_host_without_a_browser_is_allowed_and_the_page_named(tmp_path, monkeypatch):
    """Was: "no program to open a browser (xdg-open)" - the answer refused, the agent's question left open (a server
    over SSH has no browser; only --no-open, typed again, went on)."""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_approvals as TA
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(TA.ap, "PIN_WAIT", 0.05)
    session = tmp_path / "session"
    session.mkdir()
    (session / "hosts").write_text("127.0.0.1 localhost\n")
    directory = tmp_path / "runs" / "claude-1"
    (directory / "approvals").mkdir(parents=True)
    run = {"claude-1": {"run": "claude-1", "directory": str(directory), "session_dir": str(session),
                        "workspace": str(tmp_path / "app"), "pid": os.getpid()}}
    TA.ask(run, "1-1-1", kind="browser", url="https://login.example/device")

    def no_browser(url):
        raise ValueError("no program to open a browser (xdg-open)")
    said = []
    reply = TA.ap.answer("1-1-1", "allow", runs=run, opener=no_browser, out=said.append)
    assert reply["decision"] == "allow"
    assert any("not opened here (no program to open a browser" in line and "https://login.example/device" in line
               for line in said), said


# --- remote parity: a host's start named HOST:NAME in net, secrets give, git-logins give, approvals, mode, login give --

HOST_NAME_COMMANDS = [
    (["net", "show", "box:web"], "no start named web"),
    (["net", "cut", "box:web", "all"], "no start named web"),
    (["net", "allow", "box:web", "--allow-host", "example.org"], "no start named web"),
    (["secrets", "give", "box:web", "TOKEN", "--api-key", "example.org"], "no start named web"),
    (["secrets", "list", "--run", "box:web"], "no start named web"),
    (["git-logins", "give", "box:web", "https://git.example.org", "--secret", "TOKEN"], "no start named web"),
    (["git-logins", "list", "--run=box:web"], "no start named web"),
    (["approvals", "blocked", "box:web"], "web"),
    (["mode", "box:web", "high"], "no start named web"),
    (["login", "give", "box:web"], "nothing named web runs or is kept"),
]


def test_host_name_of_a_start_runs_the_area_commands_on_that_host(tmp_path):
    """Was: "no start named box:web; nothing runs (see sandbox-ai list)" (login give: "not a start's name") - the
    HOST:NAME that bridge, session, limits and usage take; now the command runs on the host with NAME."""
    sys.path.insert(0, str(ROOT / "tests"))
    from test_kits_host import SSH, machine
    laptop, laptop_bin, env = machine(tmp_path / "laptop")
    remote, _, remote_env = machine(tmp_path / "box")
    registry = tmp_path / "registry"
    registry.mkdir()
    (registry / "box.json").write_text(json.dumps(remote_env))
    (laptop_bin / "ssh").write_text(SSH.replace("PYTHON", sys.executable, 1))
    (laptop_bin / "ssh").chmod(0o755)
    env["FAKE_HOSTS"] = str(registry)
    (laptop / ".config/sandbox-ai").mkdir(parents=True)
    (laptop / ".config/sandbox-ai/hosts.json").write_text(json.dumps(
        {"version": 1, "hosts": {"box": {"ssh": "me@box.example", "port": 22}}}))

    def sai(*args):
        done = subprocess.run([str(ROOT / "sandbox-ai"), *args], env=env, capture_output=True, text=True, timeout=120,
                              stdin=subprocess.DEVNULL)
        return done.returncode, done.stdout + done.stderr

    for argv, there in HOST_NAME_COMMANDS:
        status, said = sai(*argv)
        assert status != 0 and there in said and "box:web" not in said, (argv, said)
    # a name that is no host of yours stays this machine's (and its refusal); a TCP target is never a start
    status, said = sai("net", "show", "nas:web")
    assert status == 1 and "no start named nas:web" in said, said
    status, said = sai("net", "allow", "--allow-tcp", "box:22")
    assert status == 1 and "box" in said and "no sandbox is running" in said, said


def test_placed_start():
    """The contract of main.placed_start: the start at its place only (first word, after the subcommand, --run)."""
    main = load("sandbox_ai_main_r25", "sandbox/main.py")
    named = r"[a-z0-9][a-z0-9_-]{0,31}:[A-Za-z0-9][A-Za-z0-9._-]{0,127}"
    assert main.placed_start(("show",), ["show", "box:web"], named) == (1, "box:web", "")
    assert main.placed_start(None, ["box:web", "high"], named) == (0, "box:web", "")
    assert main.placed_start(("list",), ["list", "--run=box:web"], named) == (1, "box:web", "--run=")
    assert main.placed_start(("list",), ["list", "--run", "box:web"], named) == (2, "box:web", "")
    assert main.placed_start(("allow",), ["allow", "--allow-tcp", "box:22"], named) is None
    assert main.placed_start(("give",), ["set", "box:web"], named) is None
    assert main.placed_start(("show",), [], named) is None


# --- the web page: an API key typed as the setup token - Keep it as the secret NAME, the name free there ------------

from test_web import logged_in  # noqa: E402,F401 - the fixture


@pytest.mark.parametrize("host_name", ["local", "ct1"])
def test_the_service_names_the_free_secret_for_an_api_key_typed_as_the_setup_token(logged_in, host_name):
    logged_in.runner.answers[("secrets", "list")] = (0, "NAME           STORE\nANTHROPIC_KEY  file\n", "")
    status, out = logged_in("POST", f"/api/hosts/{host_name}/claude-setup-token", {"token": API_KEY})
    assert status == 400 and out["code"] == "api-key-not-setup-token", out
    assert out["params"]["name"] == "ANTHROPIC_KEY_2" and out["params"]["host"] == host_name, out
    assert not [args for _, args in logged_in.runner.calls if args[:1] == ["login"]], "nothing was kept as a token"
    assert API_KEY not in json.dumps(out)


def test_the_page_offers_to_keep_the_api_key_as_that_secret_in_both_token_fields():
    app = (ROOT / "sandbox" / "web" / "app.js").read_text()
    offer = app[app.index("function apiKeyOffer("):app.index("function loginMade(")]
    assert '"/secrets/" + encodeURIComponent(name)' in offer and "secret: value.value.trim()" in offer
    assert app.count("apiKeyOffer(err, value)") == 1 and app.count("apiKeyOffer(e, tokenValue)") == 1
    for language in ("fi", "pl"):
        table = (ROOT / "sandbox" / "web" / "lang" / f"{language}.js").read_text()
        assert '"Keep it as the secret {name}":' in table, language
    assert '"Keep it as the secret {name}": { "de":' in (ROOT / "sandbox" / "web" / "i18n.js").read_text()
