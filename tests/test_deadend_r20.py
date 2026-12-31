"""Dead-end round R20 (MCP servers, second pass): what `sandbox-ai mcp` refused or left as a line to type, now offered
and done in place - a server that is not added (mcp start, mcp check, mcp login, a start's --mcp of a remote preset),
the login of a remote server right after `mcp add --url`, a URL that needs no login (or is not the server's), the
self-test's fixes, a remote server's login in locked secrets, and the client id chosen for another host's login."""
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

import fake_oauth_mcp as F
import test_mcp as tm
from test_mcp import isolated  # noqa: F401  (fixture)

m = tm.m
ROOT = Path(__file__).resolve().parents[1]
URL = "https://mcp.example.org/mcp"


@pytest.fixture
def secrets_here(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(exist_ok=True)


@pytest.fixture
def fake(tmp_path_factory):
    provider = F.FakeProvider(tmp_path_factory.mktemp("cert"), mode="dcr")
    yield provider
    provider.close()


def on_terminal(host, args, answers, env=None, timeout=120):
    """`sandbox-ai ARGS` on a terminal of HOST (live_fakes.Host): each answer typed once it waits (quiet for a
    moment); everything it said."""
    master, slave = pty.openpty()
    process = subprocess.Popen(host.command(*args), cwd=host.workspace, env={**host.env, **(env or {})},
                               stdin=slave, stdout=slave, stderr=slave, close_fds=True)
    os.close(slave)
    seen, left = b"", list(answers)
    deadline, quiet = time.monotonic() + timeout, time.monotonic()
    try:
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.3)
            if ready:
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    chunk = b""
                if not chunk:
                    break
                seen += chunk
                quiet = time.monotonic()
            elif process.poll() is not None:
                break
            elif time.monotonic() - quiet > 1.5 and left:
                os.write(master, (left.pop(0) + "\n").encode())
                quiet = time.monotonic()
        process.wait(timeout=30)
    finally:
        os.close(master)
    return process.returncode, seen.decode("utf-8", "replace")


def host(tmp_path):
    sys.path.insert(0, str(ROOT / "tests"))
    from live_fakes import Host
    return Host(tmp_path / "h")


# --- mcp add --url: its login offered right there ---------------------------------------------------------------------

def test_adding_a_remote_server_offers_its_login_on_a_terminal(tmp_path):
    """`mcp add NAME --url URL` ended with "log in to it once: sandbox-ai mcp login NAME" to type; on a terminal the
    login is asked now (Yes first) and run right there - declined, the line as before; a script gets the line."""
    h = host(tmp_path)
    status, said = on_terminal(h, ["mcp", "add", "hosted", "--url", URL], ["n"])
    assert status == 0, said
    assert "log in to hosted in your browser now (sandbox-ai mcp login hosted)? [Y/n]" in said, said
    assert "sandbox-ai mcp login hosted" in said.rsplit("[Y/n]", 1)[1], "declined: the line stays"
    plain = h.run("mcp", "add", "other", "--url", URL)
    assert plain.returncode == 0 and "[Y/n]" not in plain.stdout + plain.stderr
    assert "log in to it once (your browser opens): sandbox-ai mcp login other" in plain.stdout


def test_add_remote_asks_its_login_through_offer_and_says_the_line_only_without_it(secrets_here):
    asked, said = [], []
    m.add_remote("hosted", URL, out=said.append, offer=lambda name: asked.append(name) or 0)
    assert asked == ["hosted"] and not any("mcp login" in line for line in said)
    m.add_remote("other", URL, out=said.append, offer=lambda name: None)
    assert any("sandbox-ai mcp login other" in line for line in said)
    m.add_remote("open", URL, login=False, out=said.append, offer=lambda name: asked.append(name) or 0)
    assert asked == ["hosted"], "a server without a login is not asked about one"


# --- mcp login NAME of a server that is not added -------------------------------------------------------------------

def test_login_of_a_server_not_added_asks_its_url_adds_it_and_logs_in(secrets_here, fake, monkeypatch):
    for key, value in fake.env({}).items():
        monkeypatch.setenv(key, value)
    R = m.remote_module()
    a = SimpleNamespace(name="hosted", host=None, paste=False, scope=None, client_id=None, plan=False, import_=False)
    with pytest.raises(ValueError, match="not added here .*sandbox-ai mcp add hosted --url URL adds it"):
        R.login_main(a, m.definitions(), m.write_definition, out=[].append, opener=fake.browser,
                     read=lambda prompt: "", added=m.remote_added)
    assert "hosted" not in m.definitions(), "cancelled: nothing added"
    asked, said = [], []
    assert R.login_main(a, m.definitions(), m.write_definition, out=said.append, opener=fake.browser,
                        read=lambda prompt: asked.append(prompt) or F.MCP_URL, added=m.remote_added) == 0
    assert "its https URL" in asked[0] and m.definitions()["hosted"]["remote"]["url"] == F.MCP_URL
    assert R.oauth_module().load("hosted")["access_token"].startswith("at-")
    assert any("hosted logged in" in line for line in said)


def test_login_of_a_preset_not_added_adds_it_after_one_question(secrets_here, fake, monkeypatch):
    for key, value in fake.env({}).items():
        monkeypatch.setenv(key, value)
    R = m.remote_module()
    monkeypatch.setitem(R.REMOTE_PRESETS, "fakeone", {"url": F.MCP_URL, "transport": "http", "login": "oauth",
                                                       "description": "a preset of the fake provider"})
    a = SimpleNamespace(name="fakeone", host=None, paste=False, scope=None, client_id=None, plan=False, import_=False)
    with pytest.raises(ValueError, match=r"sandbox-ai mcp add fakeone adds it"):
        R.login_main(a, m.definitions(), m.write_definition, out=[].append, opener=fake.browser,
                     read=lambda prompt: "n", added=m.remote_added)
    asked = []
    assert R.login_main(a, m.definitions(), m.write_definition, out=[].append, opener=fake.browser,
                        read=lambda prompt: asked.append(prompt) or "y", added=m.remote_added) == 0
    assert "add the remote server fakeone" in asked[0] and m.definitions()["fakeone"]["remote"]["preset"] == "fakeone"


def test_login_on_a_host_that_lacks_the_server_adds_it_there_first(secrets_here, fake, monkeypatch):
    for key, value in fake.env({}).items():
        monkeypatch.setenv(key, value)
    calls, there = [], {}

    class Hosts:
        @staticmethod
        def run(name, args, input=None, timeout=120):
            calls.append(list(args))
            if args[-1] == "--plan":
                if "hosted" not in there:
                    return 1, "", ("sandbox-ai mcp: MCP server hosted is no remote server - it is not added here "
                                   "(sandbox-ai mcp add hosted --url URL adds it)")
                return 0, json.dumps({"url": there["hosted"], "options": {}}), ""
            if args[:2] == ["mcp", "add"]:
                there["hosted"] = args[args.index("--url") + 1]
                return 0, "sandbox-ai mcp: hosted added\nsandbox-ai mcp: log in to it once: sandbox-ai mcp login hosted", ""
            return 0, "kept", ""
    a = SimpleNamespace(name="hosted", host="nas", paste=False, scope="read", client_id=None, plan=False,
                        import_=False)
    said = []
    assert m.remote_module().login_main(a, {}, None, out=said.append, opener=fake.browser, hosts=Hosts,
                                        read=lambda prompt: F.MCP_URL, added=m.remote_added) == 0
    assert calls[1] == ["mcp", "add", "hosted", "--url", F.MCP_URL]
    # (the scope chosen here is kept there for its next login, as a login there keeps it)
    assert calls[-1] == ["mcp", "login", "hosted", "--import", "--scope", "read"]
    assert not any("mcp login hosted" in line for line in said), "the login follows right here: no line to type"


def test_the_import_on_the_host_keeps_the_client_id_chosen_where_the_login_ran(tmp_path):
    h = host(tmp_path)
    env = {"SANDBOX_AI_SECRETS": "file", "SANDBOX_AI_SECRETS_PLAIN": "1"}
    assert h.run("mcp", "add", "hosted", "--url", URL, env=env).returncode == 0
    O = m.remote_module().oauth_module()
    record = {"v": O.RECORD_VERSION, "server": "hosted", "url": URL, "access_token": "at-" + "a" * 30,
              "refresh_token": "rt-" + "r" * 30, "expires_at": 9e9, "client_id": "mine",
              "token_endpoint": "https://auth.example.org/token"}
    done = subprocess.run(h.command("mcp", "login", "hosted", "--import", "--client-id", "mine", "--scope", "a b"),
                          cwd=h.workspace, env={**h.env, **env}, input=json.dumps(record), capture_output=True,
                          text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    kept = json.loads((h.home / ".config/sandbox-ai/mcp.json").read_text())["hosted"]["remote"]
    assert kept["client_id"] == "mine" and kept["scope"] == "a b"


# --- a URL that needs no login, or is not the server's ----------------------------------------------------------------

def test_a_server_that_answers_without_a_login_is_kept_as_one_that_needs_none(secrets_here, monkeypatch):
    """The start said "needs your login: sandbox-ai mcp login NAME", the login "answers without a login: nothing to
    log in to" - and nothing could say otherwise but removing and adding it again."""
    R = m.remote_module()
    O = R.oauth_module()
    m.add_remote("hosted", URL, out=[].append)
    monkeypatch.setattr(O, "discover", lambda url, fetch=None: {"needs_login": False, "status": 200})
    a = SimpleNamespace(name="hosted", host=None, paste=False, scope=None, client_id=None, plan=False, import_=False)
    with pytest.raises(ValueError, match=r"answers without a login \(HTTP 200\)"):
        R.login_main(a, m.definitions(), m.write_definition, out=[].append, read=lambda prompt: "n")
    assert R.needs_login(m.definitions()["hosted"])
    said = []
    assert R.login_main(a, m.definitions(), m.write_definition, out=said.append, read=lambda prompt: "") == 0
    assert not R.needs_login(m.definitions()["hosted"]) and "needs no login now" in said[-1]
    assert R.start_problem("hosted", m.definitions()["hosted"]) is None
    # nobody to ask: the refusal as it was
    m.add_remote("other", URL, out=[].append)
    b = SimpleNamespace(**{**vars(a), "name": "other"})
    with pytest.raises(ValueError, match="nothing to log in to"):
        R.login_main(b, m.definitions(), m.write_definition, out=[].append)


def test_a_url_that_is_not_found_is_asked_again_and_kept(secrets_here, monkeypatch):
    R = m.remote_module()
    O = R.oauth_module()
    m.add_remote("hosted", URL, out=[].append)
    seen = []

    def discover(url, fetch=None):
        seen.append(url)
        return {"needs_login": False, "status": 404 if url == URL else 200}
    monkeypatch.setattr(O, "discover", discover)
    answers = iter(["https://mcp.example.org/v1/mcp", "y"])
    a = SimpleNamespace(name="hosted", host=None, paste=False, scope=None, client_id=None, plan=False, import_=False)
    asked = []
    assert R.login_main(a, m.definitions(), m.write_definition, out=[].append,
                        read=lambda prompt: asked.append(prompt) or next(answers)) == 0
    assert "HTTP 404" in asked[0] and seen == [URL, "https://mcp.example.org/v1/mcp"]
    definition = m.definitions()["hosted"]
    assert definition["remote"]["url"] == definition["endpoint"] == "https://mcp.example.org/v1/mcp"
    assert definition["remote"]["login"] == "none"
    with pytest.raises(ValueError):  # (a URL that is no public https one is refused, as mcp add refuses it)
        R.no_login_asked("hosted", URL, SimpleNamespace(status=404), read=lambda prompt: "http://10.0.0.1/mcp")


# --- a server that is not added: mcp start, mcp check, a start's --mcp -----------------------------------------------

def offers(monkeypatch, then):
    """The launcher's offer_fixes replaced: each offer's fix ids recorded, THEN(ids) does what a yes does."""
    offered = []

    def offer(error, **kwargs):
        ids = [item["id"] for item in error.fixes]
        offered.append(ids)
        then(ids)
        return ids
    monkeypatch.setattr(m.launcher(), "offer_fixes", offer)
    monkeypatch.setattr(m.launcher(), "load_mcp_module", lambda: m)
    return offered


def test_mcp_start_of_a_preset_not_added_offers_its_add_then_its_login(secrets_here, monkeypatch):
    def then(ids):
        if ids == ["mcp:elevenlabs"]:
            m.add_remote("elevenlabs", out=[].append)
        else:
            raise ValueError("declined")
    offered = offers(monkeypatch, then)
    with pytest.raises(ValueError, match="declined"):
        m.cli(["start", "elevenlabs"])
    assert offered == [["mcp:elevenlabs"], ["login:mcp-elevenlabs"]]


def test_mcp_start_json_of_a_server_not_added_carries_what_adds_it(secrets_here, monkeypatch, capsys):
    monkeypatch.setattr(m.launcher(), "load_mcp_module", lambda: m)
    assert m.cli(["start", "elevenlabs", "--json"]) == 1
    refusal = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert refusal["code"] == "fixes" and "Unknown MCP server: elevenlabs" in refusal["error"]
    assert [item["commands"] for item in refusal["fixes"]] == [[["sandbox-ai", "mcp", "add", "elevenlabs"]]]


def test_mcp_check_of_a_server_not_added_offers_its_add_then_checks_it(secrets_here, monkeypatch, capsys):
    offered = offers(monkeypatch, lambda ids: m.add_remote("elevenlabs", out=[].append))
    assert m.cli(["check", "elevenlabs"]) == 1  # (added; then it lacks its login: said, with its fix)
    assert offered[0] == ["mcp:elevenlabs"]
    assert "elevenlabs: FAILED - MCP server elevenlabs needs your login" in capsys.readouterr().out


def test_a_starts_mcp_of_a_remote_preset_is_added_as_its_preset(monkeypatch):
    """`--mcp elevenlabs` (not added) said "define it yourself, or start without it: no catalog lists it"."""
    L = m.launcher()
    a = L.parse_args(["codex", "--mcp", "elevenlabs", "--mcp", "nowhere"])
    a.mode = "medium"

    def catalogs():
        raise ValueError("offline")
    (fix,) = L.mcp_fixes(a, m, ["elevenlabs", "nowhere"], catalogs=catalogs)
    assert fix["id"] == "mcp:elevenlabs" and fix["verdict"] == "offered"
    assert fix["commands"] == [["sandbox-ai", "mcp", "add", "elevenlabs"]] and "then log in" in fix["title"]
    found = L.mcp_fixes(a, m, ["elevenlabs", "nowhere"], catalogs=lambda: ([], []))
    assert [item["id"] for item in found] == ["mcp:elevenlabs", "mcp:nowhere"]
    assert found[1]["verdict"] == "manual"
    a.podman_url = "unix:///run/podman.sock"  # (a remote Podman: a remote server needs none)
    assert [item["id"] for item in L.mcp_fixes(a, m, ["elevenlabs"], catalogs=catalogs)] == ["mcp:elevenlabs"]


def test_mcp_start_of_a_server_not_added_on_a_terminal_names_what_adds_it(tmp_path):
    h = host(tmp_path)
    status, said = on_terminal(h, ["mcp", "start", "elevenlabs"], ["n"])
    assert status != 0
    assert "add the remote server elevenlabs (https://api.elevenlabs.io/v1/mcp" in said, said
    assert "Do it now and go on?" in said


# --- the self-test's fixes, a locked login ----------------------------------------------------------------------------

def test_mcp_selftest_offers_what_the_failed_ones_lack_and_tests_them_again(secrets_here, monkeypatch, capsys):
    login = m.launcher().FIXES.plan_json([m.remote_module().login_fix("hosted", m.launcher().FIXES)], "medium",
                                         "all")["fixes"][0]
    runs = []

    def selftest(names, timeout, out=print, backend="podman"):
        runs.append(list(names))
        ok = len(runs) > 1
        return [{"name": "hosted", "ok": ok, "seconds": 0.1, "tools": 2 if ok else None,
                 "reason": None if ok else "needs your login", "fix": None if ok else "sandbox-ai mcp login hosted",
                 "fixes": [] if ok else [login]}]
    monkeypatch.setattr(m, "selftest_servers", selftest)
    offered = offers(monkeypatch, lambda ids: None)
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: True)
    assert m.cli(["selftest", "hosted"]) == 0
    assert offered == [["login:mcp-hosted"]] and runs == [["hosted"], ["hosted"]]
    assert "1 of 1 ok" in capsys.readouterr().out
    # --json: nothing asked (the app and the web offer the fixes themselves)
    runs.clear()
    assert m.cli(["selftest", "hosted", "--json"]) == 1 and runs == [["hosted"]] and len(offered) == 1


def test_a_remote_servers_login_in_locked_secrets_offers_the_unlock(secrets_here, monkeypatch, tmp_path):
    m.add_remote("hosted", URL, out=[].append)
    R = m.remote_module()
    monkeypatch.setattr(R, "login_status", lambda name, definition: {"logged_in": None, "needed": True,
                                                                      "locked": True})
    a = SimpleNamespace(mcp=["hosted"], backend="podman", podman_url=None, vpn=None, mcp_limits=[], mcp_mount=[],
                        mcp_env=[], workspace=str(tmp_path), project_document=None, rules=[], mode="medium",
                        start_key=None, run_id=None)
    fixes = []
    problems = m.start_problems(a, ["hosted"], m.definitions(), fixes=fixes)[0]
    assert any("secrets are locked" in problem for problem in problems), problems
    assert [item["id"] for item in fixes] == ["secrets:unlock"]
    assert fixes[0]["commands"] == [["sandbox-ai", "secrets", "unlock"]] and fixes[0]["terminal"] is True
