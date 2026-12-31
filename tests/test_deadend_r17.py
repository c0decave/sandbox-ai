"""Dead-end round R17 (desktop app pages B, pass 2): the command-line halves of what the app's pages offer in place.

- `kits add-skill` of a skill the kit has already: --replace (asked on a terminal), never "remove it first: sandbox-ai
  kits remove-skill ..." to copy.
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kc = load("kitctl_for_r17", "sandbox/kitctl.py")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    home = tmp_path / "host"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(kc.module("net"), "USER_RUNTIME", tmp_path / "run-user", raising=False)
    return home


def run(*argv):
    lines = []
    try:
        status = kc.main(list(argv), out=lines.append)
    except SystemExit as exit_:
        status = exit_.code
    return status, "\n".join(lines)


def skill(root, text, name="demo"):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {text}\n---\n")
    return folder


def kept(agent="claude"):
    return (Path.home() / ".local/share/sandbox-ai/kits/review" / agent / "skills/demo/SKILL.md").read_text()


def test_add_skill_replace_takes_the_new_copy_in_place_of_the_old(tmp_path, capsys):
    assert run("new", "review", "--agent", "claude", "--agent", "codex")[0] == 0
    assert run("add-skill", "review", str(skill(tmp_path / "one", "old")))[0] == 0
    newer = skill(tmp_path / "two", "new")
    status, _text = run("add-skill", "review", str(newer))
    said = capsys.readouterr().err
    assert status == 1 and "--replace" in said and "remove-skill" not in said, said
    assert "old" in kept()
    status, text = run("add-skill", "review", str(newer), "--replace")
    assert status == 0 and "replaced" in text, text
    assert "new" in kept() and "new" in kept("codex")
    skills = Path.home() / ".local/share/sandbox-ai/kits/review/claude/skills"
    assert sorted(p.name for p in skills.iterdir()) == ["demo"], "nothing of the old copy or the temporary is left"


def test_add_skill_replace_keeps_the_old_one_when_the_new_is_refused(tmp_path):
    assert run("new", "review", "--agent", "claude")[0] == 0
    assert run("add-skill", "review", str(skill(tmp_path / "one", "old")))[0] == 0
    broken = tmp_path / "two" / "demo"
    broken.mkdir(parents=True)  # (no SKILL.md: refused)
    assert run("add-skill", "review", str(broken), "--replace")[0] == 1
    assert "old" in kept()


def test_add_skill_asks_on_a_terminal_before_it_replaces(tmp_path, monkeypatch):
    assert run("new", "review", "--agent", "claude")[0] == 0
    assert run("add-skill", "review", str(skill(tmp_path / "one", "old")))[0] == 0
    asked = []
    monkeypatch.setattr(kc, "replace_asked", lambda question: asked.append(question) or True)
    status, _text = run("add-skill", "review", str(skill(tmp_path / "two", "new")))
    assert status == 0 and asked and "demo" in asked[0] and "new" in kept()


# --- login claude --setup-token: no token at hand - made right here (claude setup-token in a sandbox) -------------------

login = load("sandbox_ai_login_r17", "sandbox/login.py")
TOKEN = "sk-ant-oat01-" + "Ab3_-" * 19 + "AA"


def test_the_token_is_found_in_what_claude_setup_token_printed(tmp_path, monkeypatch):
    """Was: the token "claude setup-token printed" - to be made on some other machine that has Claude Code."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    ran = []
    printed = ("\x1b[2K\x1b[1G✓ Long-lived authentication token created successfully!\n\nYour OAuth token (valid for "
               f"1 year):\n\n\x1b[2C\x1b[1m{TOKEN}\x1b[22m\x1b[1CStore\x1b[1Cthis\x1b[1Ctoken.\n")
    found = login.make_setup_token(out=lambda line: None, run=lambda cmd: ran.append(cmd) or (0, printed))
    assert found == TOKEN
    cmd = ran[0]
    assert cmd[cmd.index("--") + 1:] == ["setup-token"] and "--no-auth" in cmd and "--binary" in cmd
    assert not list((tmp_path / "data").rglob(".setup-token-*")), "its staging folder is gone"
    assert login.make_setup_token(out=lambda line: None, run=lambda cmd: (0, "sign-in aborted\n")) is None
    with pytest.raises(ValueError, match="exit status 1 before it printed a token"):
        login.make_setup_token(out=lambda line: None, run=lambda cmd: (1, "Run as an ordinary host user\n"))


def test_make_keeps_the_token_it_found(monkeypatch):
    taken = []

    class Token:
        @staticmethod
        def central():
            return None

        @staticmethod
        def keep(value):
            taken.append(value)
            return {"fingerprint": "0123abcd"}
    monkeypatch.setattr(login, "claude_token", lambda: Token)
    monkeypatch.setattr(login, "make_setup_token", lambda out=print: TOKEN)
    args = type("A", (), {"logout": False, "from_secret": None, "make": True})
    lines = []
    assert login.setup_token(args, out=lines.append) == 0
    assert taken == [TOKEN] and "Kept the Claude setup token" in lines[-1]
    # Enter alone at the question on a terminal: made too
    monkeypatch.setattr(login.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(login, "read_token", lambda prompt="": "\n")
    args.make = False
    assert login.setup_token(args, out=lines.append) == 0 and taken == [TOKEN, TOKEN]


def test_make_without_a_token_seen_asks_for_it_on_a_terminal_and_refuses_without_one(monkeypatch):
    monkeypatch.setattr(login.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(login, "read_token", lambda prompt="": "pasted-token-0123456789")
    assert login.made_token(out=lambda line: None, make=lambda out: None) == "pasted-token-0123456789"
    monkeypatch.setattr(login.sys.stdin, "isatty", lambda: False, raising=False)
    with pytest.raises(ValueError, match="no setup token was seen"):
        login.made_token(out=lambda line: None, make=lambda out: None)


def test_make_goes_with_setup_token_only_and_to_a_host(monkeypatch):
    with pytest.raises(SystemExit):
        login.cli(["claude", "--make"])
    with pytest.raises(SystemExit):
        login.cli(["claude", "--setup-token", "--make", "--from-secret", "X"])
    sent = []
    monkeypatch.setattr(login, "remote_login", lambda host, agent, logout=False, options=(), login_args=None:
                        sent.append((host, agent, list(options))) or 0)
    assert login.cli(["claude", "--setup-token", "--make", "--host", "nas"]) == 0
    assert sent == [("nas", "claude", ["--setup-token", "--make"])]


def test_watched_output_runs_wide_on_a_pseudo_terminal(tmp_path):
    """The real relay (device_signin.run on a pseudo-terminal): what the command printed comes back, and it ran at
    least MAKE_COLUMNS wide (the token is never wrapped)."""
    import os
    import pty
    import sys
    import time
    result = tmp_path / "result"
    script = "import os, sys; print(os.get_terminal_size(1).columns); print(sys.argv[1])"
    pid, fd = pty.fork()
    if pid == 0:  # the child: its standard input and output are the pseudo-terminal
        try:
            status, text = login.watched_output([sys.executable, "-c", script, TOKEN])
            result.write_text(f"{status}\n{text}")
        finally:
            os._exit(0)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            if not os.read(fd, 65536):
                break
        except OSError:
            break
    os.waitpid(pid, 0)
    status, text = result.read_text().split("\n", 1)
    columns = int(text.split()[0])
    assert status == "0"
    assert columns >= login.MAKE_COLUMNS and login.SETUP_TOKEN.findall(text) == [TOKEN], text


# --- the web: the same two offers ---------------------------------------------------------------------------------

import shutil  # noqa: E402

web = load("webui_for_r17", "sandbox/webui.py")
try:
    from test_web import FAKE_DOM, run_driver  # noqa: E402 - the web page's node driver
except Exception:  # noqa: BLE001 - (no web test helpers: the node test is skipped)
    FAKE_DOM = run_driver = None
NODE = pytest.mark.skipif(not shutil.which("node") or FAKE_DOM is None, reason="needs node")


def test_the_web_terminal_makes_the_setup_token_and_refuses_it_for_others():
    assert web.tool_command("login", {"agent": "claude", "make_setup_token": "1"}) == [
        "login", "claude", "--setup-token", "--make"]
    assert web.tool_command("login", {"agent": "claude"}) == ["login", "claude"]
    for query in ({"agent": "codex", "make_setup_token": "1"}, {"agent": "claude", "make_setup_token": "x"}):
        with pytest.raises(web.Refused):
            web.tool_command("login", query)


SKILL_DRIVER = (FAKE_DOM or "") + r"""
(async () => {
  const result = { sent: [] };
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }]; var terminalsOpened = []; openTerminal = (params, title) => { terminalsOpened.push(params); };', context);
  let refused = true;
  answer = (method, path, body) => {
    if (method === "GET" && path.endsWith("/kits")) return { kits: [{ name: "mine", kind: "user", agents: {} }], kits_dir: "/k" };
    if (method === "GET") return {};
    const sent = JSON.parse(body || "{}");
    if (path.includes("/add-skill")) {
      result.sent.push(sent);
      if (!sent.replace) return { __status: 400, __error: "kit mine already has the skill demo for claude; give --replace to put this copy in its place" };
      return { output: "kit mine: skill demo replaced for claude" };
    }
    return {};
  };
  await vm.runInContext('pages.kits', context)(main);
  await settle();
  main.all().find(n => n.id === "kit-skill-path").value = "/home/alice/skills/demo";
  main.all().find(n => n.id === "kit-target").value = "mine";
  main.all().find(n => n.id === "kit-skill-as").value = "";
  button(main, "Add skill from the folder").fire("click");
  await settle();
  const yes = button(main, "Yes, add it");
  if (yes) { yes.fire("click"); await settle(); }
  result.asked = main.all().filter(n => n.tagName === "button").map(n => n.textContent).filter(t => /replace/i.test(t));
  const replace = button(main, "Yes, replace it");
  if (replace) { replace.fire("click"); await settle(); }
  result.text = main.textContent;
  // the setup token: made in a terminal of the page
  vm.runInContext('state.host = "ct1"', context);
  answer = (method, path) => (method === "GET" ? {} : { output: "" });
  const logins = vm.runInContext('el("main", {})', context);
  try { await vm.runInContext('pages.logins', context)(logins); } catch (e) { result.loginsError = String(e); }
  await settle();
  const make = button(logins, "Make one now…");
  if (make) make.fire("click");
  result.terminals = vm.runInContext('terminalsOpened', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_web_add_skill_asks_to_replace_and_the_setup_token_is_made_in_a_terminal(tmp_path):
    result = run_driver(tmp_path, SKILL_DRIVER, "skill-r17")
    assert result["asked"] == ["Yes, replace it"], result
    assert [bool(sent.get("replace")) for sent in result["sent"]] == [False, True], result
    assert {"kind": "login", "host": "ct1", "agent": "claude", "make_setup_token": "1"} in result["terminals"], result


# --- git-logins edit --url onto a server that has a login: replaced after one question ----------------------------

def test_git_login_moved_onto_a_server_with_a_login_replaces_it_after_the_question(tmp_path, monkeypatch, capsys):
    """Was: "a login for URL is there already: remove one of the two first (sandbox-ai git-logins remove URL)"."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    g = load("sandbox_ai_git_logins_r17", "sandbox/git_logins.py")

    def run(*argv):
        lines = []
        return g.main(list(argv), out=lines.append), "\n".join(lines)
    assert run("add", "https://git.example.org", "--secret", "OLD", "--user", "a")[0] == 0
    assert run("add", "https://nas.example.org", "--secret", "NEW", "--user", "b")[0] == 0
    asked = []
    monkeypatch.setattr(g.launcher().FIXES, "choice_asked", lambda question, *a, **k: asked.append(question) or False)
    status, _text = run("edit", "https://nas.example.org", "--url", "https://git.example.org")
    assert status == 1 and asked and "--replace" in capsys.readouterr().err
    monkeypatch.setattr(g.launcher().FIXES, "choice_asked", lambda question, *a, **k: True)
    status, text = run("edit", "https://nas.example.org", "--url", "https://git.example.org")
    assert status == 0 and "replaced" in text, text
    logins = json.loads(run("list", "--json")[1])
    assert [(e["url"], e["secret"]) for e in logins] == [("https://git.example.org", "NEW")]
    assert run("add", "https://nas.example.org", "--secret", "THIRD")[0] == 0
    monkeypatch.setattr(g.launcher().FIXES, "choice_asked", lambda question, *a, **k: False)
    assert run("edit", "https://nas.example.org", "--url", "https://git.example.org", "--replace")[0] == 0
    assert [e["secret"] for e in json.loads(run("list", "--json")[1])] == ["THIRD"]


GIT_DRIVER = (FAKE_DOM or "") + r"""
(async () => {
  const result = { sent: [] };
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }]; openTerminal = () => {};', context);
  answer = (method, path, body) => {
    if (method === "GET" && /\/git-logins$/.test(path)) return [{ url: "https://nas.example.org", user: "b", secret: "NEW" }, { url: "https://git.example.org", user: "a", secret: "OLD" }];
    if (method === "GET") return {};
    if (path.endsWith("/git-logins/edit")) {
      const sent = JSON.parse(body || "{}");
      result.sent.push(sent);
      if (!sent.replace) return { __status: 400, __error: "a login for https://git.example.org is there already: give --replace to put this one in its place" };
      return { output: "replaced" };
    }
    return {};
  };
  await vm.runInContext('pages.logins', context)(main);
  await settle();
  const edit = main.all().filter(n => n.tagName === "button" && n.textContent === "Edit…")[0];
  edit.fire("click");
  await settle();
  main.all().find(n => n.id === "row-edit-0").value = "https://git.example.org";
  button(main, "Save…").fire("click");
  await settle();
  button(main, "Yes, change it").fire("click");
  await settle();
  result.asked = main.all().filter(n => n.tagName === "button").map(n => n.textContent).filter(t => /replace/i.test(t));
  const replace = button(main, "Yes, replace it");
  if (replace) { replace.fire("click"); await settle(); }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_web_git_login_moved_onto_a_server_with_a_login_asks_and_replaces(tmp_path):
    result = run_driver(tmp_path, GIT_DRIVER, "git-r17")
    assert result["asked"] == ["Yes, replace it"], result
    assert [bool(sent.get("replace")) for sent in result["sent"]] == [False, True], result


def test_the_web_routes_pass_replace_through_to_the_command_line(tmp_path, monkeypatch):
    """Through the real Service and Api (test_web_matrix: only the process is faked)."""
    import test_web_matrix as matrix
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
        (tmp_path / name.lower()).mkdir()

    def post(path, body):
        server = matrix.Web()
        status, _, data = server.request("POST", f"/api/hosts/ct1{path}", body, server.headers("full"))
        return status, server.processes.args()
    status, ran = post("/git-logins/edit", {"url": "https://nas.example.org", "new_url": "https://git.example.org",
                                            "replace": True, "confirm": True})
    assert status == 200 and ran[-1][1] == ["git-logins", "edit", "--url=https://git.example.org", "--replace", "--",
                                            "https://nas.example.org"], ran
    status, ran = post("/kits/mine/add-skill", {"path": "/home/alice/skills/demo", "replace": True, "confirm": True})
    assert status == 200 and "--replace" in ran[-1][1], ran
