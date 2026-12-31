"""Dead-end round R24 (toolchains, kits, plugins, skills, prompts, presets - pass 3): what refused or left a line to
type, now offered and done in place - `prompts save` on a terminal without a text (the editor opens), `prompts export`
over a file that is there (asked, or --force), `plugins AGENT trust-hooks` of a plugin not installed yet (installed
first), the kits' plugins whose hooks or code are not approved at a start (offered like the kits' hooks), and a
--toolchain start with --podman-url (the two ways offered)."""
import importlib.util
import io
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

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


P = load("prompts_r24", "prompts.py")


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    env = {**os.environ, "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "config"),
           "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "XDG_CACHE_HOME": str(tmp_path / "cache"), "SANDBOX_AI_NO_AUTO_BUILD": "1", "NO_COLOR": "1"}
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return SimpleNamespace(path=tmp_path, env=env)


def on_terminal(args, answers, env, timeout=60, cwd=None):
    """`./sandbox-ai ARGS` on a terminal: each answer typed once it waits (quiet for a moment); what it said and its
    exit status."""
    master, slave = pty.openpty()
    process = subprocess.Popen([str(ROOT / "sandbox-ai"), *args], cwd=cwd or str(ROOT), env=env, stdin=slave,
                               stdout=slave, stderr=slave, close_fds=True)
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
            elif left and time.monotonic() - quiet > 0.8:
                os.write(master, (left.pop(0) + "\n").encode())
                quiet = time.monotonic()
            elif process.poll() is not None:
                break
    finally:
        os.close(master)
    status = process.wait(timeout=30)
    return seen.decode("utf-8", "replace").replace("\r", ""), status


# --- prompts save on a terminal without a text: the editor opens (it was "the text: --text TEXT, ...") ---

def editor(tmp_path, text):
    script = tmp_path / "editor.sh"
    script.write_text(f"#!/bin/sh\nprintf '%s' {text!r} > \"$1\"\n")
    script.chmod(0o755)
    return str(script)


def test_prompts_save_on_a_terminal_opens_the_editor_for_its_text(isolated):
    env = {**isolated.env, "VISUAL": "", "EDITOR": editor(isolated.path, "Check every change twice.")}
    said, status = on_terminal(["prompts", "save", "Careful", "--kind", "instructions"], [], env)
    assert status == 0, said
    assert "kept Careful" in said and "--text TEXT" not in said
    kept = (isolated.path / "config" / "sandbox-ai" / "prompts" / "careful.md").read_text()
    assert "Check every change twice." in kept


def test_prompts_save_an_empty_editor_text_keeps_nothing(isolated):
    env = {**isolated.env, "VISUAL": "", "EDITOR": editor(isolated.path, "")}
    said, status = on_terminal(["prompts", "save", "Careful", "--kind", "task"], [], env)
    assert status == 1 and "empty" in said and "nothing was saved" in said
    assert not (isolated.path / "config" / "sandbox-ai" / "prompts" / "careful.md").exists()


# --- prompts export over a file that is there: asked on a terminal, --force without (it was "[Errno 17] File exists")


def run_prompts(*argv):
    lines = []
    status = P.main(list(argv), out=lines.append)
    return status, "\n".join(lines)


def test_prompts_export_over_a_file_asks_then_replaces_it(isolated, monkeypatch, capsys):
    target = isolated.path / "out.md"
    target.write_text("old\n")
    assert run_prompts("save", "Mine", "--kind", "task", "--text", "Do it.")[0] == 0
    asked = []
    fixes = P._fixes()
    monkeypatch.setattr(fixes, "choice_asked", lambda question, read=None, terminal=None: asked.append(question) or True)
    monkeypatch.setattr(P, "_fixes", lambda: fixes)
    status, out = run_prompts("export", "Mine", str(target))
    assert status == 0 and f"wrote {target}" in out
    assert asked and str(target) in asked[0] and "replace" in asked[0]
    assert "Do it." in target.read_text()


def test_prompts_export_over_a_file_without_a_terminal_names_force(isolated, capsys):
    target = isolated.path / "out.md"
    target.write_text("old\n")
    assert run_prompts("save", "Mine", "--kind", "task", "--text", "Do it.")[0] == 0
    status, _ = run_prompts("export", "Mine", str(target))
    err = capsys.readouterr().err
    assert status == 1 and "Errno" not in err and "--force" in err and target.read_text() == "old\n"
    status, out = run_prompts("export", "Mine", str(target), "--force")
    assert status == 0 and "Do it." in target.read_text()


def test_prompts_export_never_follows_a_symlink_even_with_force(isolated, capsys):
    real = isolated.path / "real.md"
    real.write_text("keep\n")
    link = isolated.path / "link.md"
    link.symlink_to(real)
    assert run_prompts("save", "Mine", "--kind", "task", "--text", "Do it.")[0] == 0
    status, _ = run_prompts("export", "Mine", str(link), "--force")
    assert status == 1 and real.read_text() == "keep\n"


# --- plugins AGENT trust-hooks of a plugin a kit declares but that is not installed: installed first (it was "is not
# in the plugin store; see: sandbox-ai plugins --status") ---

PL = load("plugins_r24", "plugins.py")


def test_trust_hooks_of_a_declared_plugin_not_installed_offers_the_install(isolated, monkeypatch):
    k, fixes = PL.kits(), PL.module("fixes")
    store = {"installed": {}}
    monkeypatch.setattr(k, "installed", lambda agent="claude": ({}, dict(store["installed"])))
    monkeypatch.setattr(PL, "store_declarations", lambda agent, builtin=(), check=None: (
        {}, ["guard@team"] if not builtin else [], []))
    info = {"declared": True, "hooks": ["SessionStart: x"], "errors": [], "sha256": "ab" * 32, "groups": {},
            "files": [], "notes": []}
    monkeypatch.setattr(k, "plugin_install", lambda plugin, entries, store=None: ("/store/guard", "/root/x"))
    monkeypatch.setattr(k, "read_store_plugin", lambda agent, plugin, *where: dict(info))
    monkeypatch.setattr(PL, "review", lambda info, out: [])
    monkeypatch.setattr(k, "change_trust", lambda agent, info, key, approve=True: None)
    asked, ran = [], []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or "y")

    def run_one(command, terminal=False):
        ran.append(command)
        store["installed"] = {"guard@team": [{"installPath": "/root/x"}]}
        return 0, []
    monkeypatch.setattr(fixes, "run_one", run_one)
    said = []
    assert PL.trust_hooks(["guard@team", "--yes"], said.append, agent="codex") == 0
    assert ran == [["sandbox-ai", "plugins", "codex"]] and "guard@team" in asked[0] and "install" in asked[0]
    assert any("approved for Codex" in line for line in said)


def test_trust_hooks_of_a_built_in_kits_plugin_installs_that_kit(isolated, monkeypatch):
    k, fixes = PL.kits(), PL.module("fixes")
    monkeypatch.setattr(k, "installed", lambda agent="claude": ({}, {}))
    monkeypatch.setattr(k, "kit_names", lambda root, agent=None: ["egm", "other"])
    monkeypatch.setattr(PL, "store_declarations", lambda agent, builtin=(), check=None: (
        {}, ["egm@sandbox-ai"] if list(builtin) == ["egm"] else [], []))
    ran = []
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: ran.append(command) or (1, []))
    with pytest.raises(ValueError, match="not in the plugin store"):  # (its install failed: the refusal stands)
        PL.trust_hooks(["egm@sandbox-ai", "--yes"], lambda line: None, agent="claude")
    assert ran == [["sandbox-ai", "plugins", "--kit", "egm", "claude"]]


def test_trust_hooks_of_a_plugin_no_kit_declares_names_the_kit_add(isolated, monkeypatch):
    k, fixes = PL.kits(), PL.module("fixes")
    monkeypatch.setattr(k, "installed", lambda agent="claude": ({}, {}))
    monkeypatch.setattr(k, "kit_names", lambda root, agent=None: [])
    monkeypatch.setattr(PL, "store_declarations", lambda agent, builtin=(), check=None: ({}, [], []))
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: pytest.fail("nothing to install"))
    with pytest.raises(ValueError, match="no kit declares it"):
        PL.trust_hooks(["lone@team", "--yes"], lambda line: None, agent="codex")


# --- a start whose kits' plugin waits for an approval: offered in its plan (the app's and the web's), as the kits'
# hooks are (it was only a note with `sandbox-ai plugins opencode2 trust-hooks PLUGIN` to type) ---

import test_plugins_codex_opencode2 as pco  # noqa: E402
from live_fakes import Host  # noqa: E402


@pytest.fixture
def fake_host(tmp_path):
    found = Host(str(tmp_path / "host"))
    found.add_image("localhost/codex-sandbox:latest", "localhost/opencode2-sandbox:latest")
    return found


def test_e2e_an_unapproved_opencode2_plugin_is_in_the_starts_fix_plan(fake_host):
    pco.install_store(fake_host.home)
    pco.make_kit(fake_host.home)
    done = fake_host.run("opencode2", "--kit", "sp", "--fix-plan", timeout=300)
    plan = json.loads(done.stdout)
    fixes = {item["id"]: item for item in plan["fixes"]}
    item = fixes.get(f"plugin-hooks:opencode2:{pco.PLUGIN}")
    assert item, (done.returncode, done.stdout[-1500:], done.stderr[-1500:])
    assert item["commands"] == [["sandbox-ai", "plugins", "opencode2", "trust-hooks", pco.PLUGIN]]
    assert item["verdict"] == "offered" and item["terminal"] and item["needed"] is False
    approved = fake_host.run("plugins", "opencode2", "trust-hooks", pco.PLUGIN, "--yes", timeout=120)
    assert approved.returncode == 0, approved.stderr[-1500:]
    again = json.loads(fake_host.run("opencode2", "--kit", "sp", "--fix-plan", timeout=300).stdout)
    assert f"plugin-hooks:opencode2:{pco.PLUGIN}" not in {item["id"] for item in again["fixes"]}


# --- the web page's "Install the kits' plugins" installs every agent's (it was `plugins claude` only: a kit's Codex or
# OpenCode 2 plugin stayed out), and its Add plugin form takes Codex and OpenCode 2 as the app and the CLI do ---

import shutil  # noqa: E402

import test_web as tw  # noqa: E402

WEB_DRIVER = tw.FAKE_DOM + r"""
(async () => {
  const result = {}, terminals = [], calls = [];
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "kits"; state.host = "ct1";', context);
  context.__terminals = terminals;
  vm.runInContext('openTerminal = (params, title, done) => { __terminals.push(params); };', context);
  answer = (method, path, body) => {
    calls.push([method, path, body]);
    if (method === "GET" && path.includes("/kits")) return { kits: [{ name: "mine", kind: "user", agents: {} }] };
    if (method === "GET") return [];
    return { output: "ok" };
  };
  await vm.runInContext("pages.kits(__main)", context); await settle();
  const byId = (id) => main.all().find(n => n.id === id);
  result.agents = byId("kit-plugin-agent").children.map(o => o.value);
  for (const b of main.all().filter(n => n.tagName === "button" && n.textContent === "Install the kits' plugins")) {
    b.fire("click"); await settle();
  }
  result.terminals = terminals;
  byId("kit-plugin").value = "superpowers@sandbox-ai"; byId("kit-plugin-source").value = "";
  byId("kit-plugin-agent").value = "codex"; byId("kit-target").value = "mine";
  button(main, "Add plugin").fire("click"); await settle();
  const yes = button(main, "Yes, add it");
  if (yes) { yes.fire("click"); await settle(); }
  result.posts = calls.filter(c => c[0] === "POST").map(c => [c[1], JSON.parse(c[2])]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_kits_page_installs_every_agents_plugins_and_adds_a_codex_one(tmp_path):
    result = tw.run_driver(tmp_path, WEB_DRIVER, "kits-r24")
    assert {"codex", "opencode2", "claude", "opencode"} <= set(result["agents"]), result["agents"]
    assert result["terminals"] and all(t == {"kind": "plugins", "host": "ct1", "agent": "all"}
                                       for t in result["terminals"]), result["terminals"]
    path, sent = result["posts"][-1]
    assert path.endswith("/kits/mine/add-plugin") and sent["agent"] == "codex" and sent["plugin"] == \
        "superpowers@sandbox-ai", result["posts"]


def test_the_web_plugins_terminal_takes_all():
    """The service's terminal kind "plugins" runs `sandbox-ai plugins all` for agent all."""
    assert tw.w.tool_command("plugins", {"agent": "all"}) == ["plugins", "all"]


# --- --toolchain with --podman-url: the two ways offered, one question (it was only refused) ---

from test_agent_sandbox_contracts import s as launcher  # noqa: E402


def test_a_toolchain_start_on_another_podman_service_offers_its_two_ways():
    options = ["--toolchain", "go", "--podman-url", "unix:///run/x.sock"]
    a = launcher.parse_args(["claude", *options])
    a.typed_tokens = ["claude", *options]
    with pytest.raises(launcher.FIXES.Missing, match="another Podman service") as refused:
        launcher.plan_toolchains(a)
    fixes = {item["id"]: item for item in refused.value.fixes}
    assert set(fixes) == {"option:without---podman-url", "option:without---toolchain"}
    assert {item["choice"] for item in fixes.values()} == {"toolchain-podman-url"}
    assert all(item["verdict"] == "offered" for item in fixes.values())
    assert fixes["option:without---podman-url"]["options"]["remove"] == ["--podman-url"]
