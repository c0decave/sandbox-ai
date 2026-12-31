"""Dead-end round 9, slice 5b (mcp_*, monitor ... zcode: notify, schedule, secrets, publish logins, plugins, VPN,
MCP change/copy/pins, toolchains, rules, Tor, teams, services, why): where these commands met a next step sandbox-ai
can do, they named a command to copy. Each is offered and done right there now (asked once on a terminal; a choice
that is the human's alone with No first) - tested through the commands' own entry points, and a scan per pattern so
that a new site of it fails."""
import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Terminal:
    """A terminal for a fixes module F: its questions answered from ANSWERS (in turn), the commands it runs recorded
    (each returns STATUS)."""

    def __init__(self, monkeypatch, fixes, answers=("y",), status=0, run=None):
        self.asked, self.ran, self.answers = [], [], list(answers)
        monkeypatch.setattr(fixes, "on_terminal", lambda: True)

        def read(question=None, read=None):
            self.asked.append(question)
            return self.answers.pop(0) if self.answers else "n"
        monkeypatch.setattr(fixes, "answer", read)

        def ran(command, terminal=False, popen=None):
            self.ran.append(list(command))
            return (run(list(command)) if run else status), ""
        monkeypatch.setattr(fixes, "run_one", ran)
        resolve = fixes.resolve  # (its run_command is bound at its definition: the fake given to it)
        monkeypatch.setattr(fixes, "resolve", lambda *args, **kwargs: resolve(*args, **{"run_command": ran, **kwargs}))


# -- notify: a channel's secret, its test message ---------------------------------------------------------------------

N = load("sandbox_ai_notify_r9s5b", "notify.py")


@pytest.fixture
def notify_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    monkeypatch.setattr(N, "HOST_NAME", "box")
    return tmp_path


def notify(*argv):
    said = []
    return N.main(list(argv), out=said.append), "\n".join(said)


def test_notify_add_keeps_the_channels_secret_and_sends_its_test_right_there(notify_home, monkeypatch):
    """`notify add ... --token-secret T` said "the secret T is not kept yet: sandbox-ai secrets set T" and "try it:
    sandbox-ai notify test NAME" - both are asked and done now."""
    t = Terminal(monkeypatch, N.fixes(), answers=["y", "y"])
    status, said = notify("add", "phone", "--ntfy", "https://ntfy.example.org/a-long-random-topic-1234",
                          "--token-secret", "NTFY_TOKEN")
    assert status == 0, said
    assert t.ran == [["sandbox-ai", "secrets", "set", "NTFY_TOKEN"], ["sandbox-ai", "notify", "test", "phone"]], t.ran
    assert "secrets set" not in said and "try it" not in said, said


def test_notify_add_without_a_terminal_keeps_its_lines(notify_home):
    status, said = notify("add", "phone", "--ntfy", "https://ntfy.example.org/a-long-random-topic-1234",
                          "--token-secret", "NTFY_TOKEN")
    assert status == 0 and "sandbox-ai secrets set NTFY_TOKEN" in said and "notify test phone" in said, said


def test_notify_test_keeps_a_missing_secret_first(notify_home, monkeypatch):
    assert notify("add", "phone", "--ntfy", "https://ntfy.example.org/a-long-random-topic-1234",
                  "--token-secret", "NTFY_TOKEN")[0] == 0
    t = Terminal(monkeypatch, N.fixes(), answers=["y"])
    monkeypatch.setattr(N, "send", lambda channel, items, link=None: None)
    status, said = notify("test", "phone")
    assert t.ran == [["sandbox-ai", "secrets", "set", "NTFY_TOKEN"]] and status == 0, (t.ran, said)


# -- schedule add: the timer -------------------------------------------------------------------------------------------

S = load("sandbox_ai_schedule_r9s5b", "schedule.py")


def test_schedule_add_turns_the_timer_on_right_there(tmp_path, monkeypatch):
    """"the timer is not on yet: sandbox-ai schedule enable" - asked and enabled now."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("SANDBOX_AI_SCHEDULE_NOW", raising=False)
    monkeypatch.setattr(S, "timer_state", lambda *a, **k: {"installed": False, "active": None, "last_tick": None})
    t = Terminal(monkeypatch, S.fixes())
    said = []
    assert S.main(["add", "nightly", "--every", "1d", "--prompt", "x", "--workdir", str(tmp_path), "--", "claude"],
                  out=said.append) == 0, said
    assert t.ran == [["sandbox-ai", "schedule", "enable"]] and not any("schedule enable" in s for s in said), said


# -- secrets: give --env that needs a restart, a rename the keyring half refused ---------------------------------------

SS = load("sandbox_ai_secret_store_r9s5b", "secret_store.py")


def test_secrets_give_env_that_needs_a_restart_offers_it(monkeypatch, capsys):
    """"restart with it: sandbox-ai resume X --restart --secret-env V=S" was said, not asked (env_given)."""
    class Refused(ValueError):
        restart = ["resume", "codex-1", "--restart", "--secret-env", "V=S"]

    class Live:
        @staticmethod
        def give(*args, **kwargs):
            raise Refused("codex-1 was started by a sandbox-ai that cannot take a variable while it runs")

    class Net:
        @staticmethod
        def secret_env_module():
            return Live
    monkeypatch.setattr(SS, "net_module", lambda: Net)
    t = Terminal(monkeypatch, SS.fixes_module(), answers=["y"])
    args = type("A", (), {"command": "give", "run": "codex-1", "name": "S", "variable": "V", "keep": False})()
    assert SS.env_given(args, print) == 0
    assert t.ran == [["sandbox-ai", "resume", "codex-1", "--restart", "--secret-env", "V=S"]], t.ran
    assert "restart with it" not in capsys.readouterr().err


def test_secrets_rename_deletes_the_old_name_the_keyring_kept(tmp_path, monkeypatch):
    kept = {"OLD_KEY": "value-1"}

    class Stuck(SS.FileStore):
        name = "keyring"

        def get(self, name, ask=True):
            return kept.get(name)

        def set(self, name, value, plain=False):
            kept[name] = value

        def delete(self, name):
            return False
    t = Terminal(monkeypatch, SS.fixes_module(), answers=["y"])
    lines = []
    SS.rename(Stuck(tmp_path / "unused"), "OLD_KEY", "NEW_KEY", lines.append)
    assert t.ran == [["sandbox-ai", "secrets", "delete", "OLD_KEY"]], t.ran
    assert not any("could not be removed" in line for line in lines), lines


# -- publish-logins give: only a restart gives it ----------------------------------------------------------------------

PL = load("sandbox_ai_publish_logins_r9s5b", "publish_logins.py")


def test_publish_logins_give_offers_the_restart_with_the_login(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    fixes = PL.launcher().FIXES
    (tmp_path / "net.py").write_text("def running():\n    return []\n\n\ndef choose(found, run, command=None):\n"
                                     "    return {'run': run}\n\n\ndef who(record, run):\n    return run\n\n\n"
                                     "def label(run, record):\n    return run\n")
    monkeypatch.setattr(PL, "HERE", tmp_path)
    t = Terminal(monkeypatch, fixes, answers=["y"])
    kind = next(iter(PL.KINDS))
    assert PL.give_refusal("work", kind) == 0
    assert t.ran == [["sandbox-ai", "resume", "work", "--restart", "--publish", kind]], t.ran


# -- plugins: what the kits list and the store lacks; hooks to approve --------------------------------------------------

PG = load("sandbox_ai_plugins_r9s5b", "plugins.py")


class Kits:
    BUILTIN_KITS = Path("/nonexistent")
    PLUGINS_FILE = "plugins.json"

    @staticmethod
    def installed():
        return {"market": {}}, {}

    @staticmethod
    def plugin_store(agent):
        return "/store"

    @staticmethod
    def all_plugin_files(agent):
        return [("kit default", Path(f"/kits/{agent}.json"))]

    @staticmethod
    def declarations(agent, files, with_disabled=False):
        return {"market": {}}, ["tool@market"], []

    @staticmethod
    def read_declaration(label, path):
        return {"plugins": ["tool@market"]}

    @staticmethod
    def builtin_kits(agent):
        return []


def test_plugins_status_installs_what_the_kits_list_right_there(monkeypatch):
    """`plugins --status` said "-> sandbox-ai plugins claude" (and codex, opencode2) - each is offered now."""
    monkeypatch.setattr(PG, "kits", lambda: Kits)
    t = Terminal(monkeypatch, PG.module("fixes"), answers=["y", "n", "n"])
    lines = []
    assert PG.status(lines.append) == 0
    assert t.ran == [["sandbox-ai", "plugins", "claude"]], t.ran
    assert len(t.asked) == 3 and "Codex" in t.asked[1] and "OpenCode 2" in t.asked[2], t.asked


def test_plugins_sync_offers_to_look_at_and_approve_a_plugins_hooks(monkeypatch):
    """`plugins codex` said "not approved: sandbox-ai plugins codex trust-hooks P" - trust-hooks (it shows what would
    run and asks itself) is offered now."""
    monkeypatch.setattr(PG, "kits", lambda: type("K", (Kits,), {
        "installed": staticmethod(lambda: ({"market": {}}, {"tool@market": {}})),
        "ensure_default_home": staticmethod(lambda one: False),
        "stage_store_plugins": staticmethod(lambda agent, plugins, installed: [
            {"plugin": "tool@market", "errors": [], "trusted": False, "declared": True, "hooks": ["h"], "mcp": [],
             "apps": [], "skills": [], "agents": [], "commands": []}]),
    }))
    monkeypatch.setattr(PG, "store_declarations", lambda agent, builtin=(), check=None: (
        {"market": {}}, ["tool@market"], []))
    monkeypatch.setattr(PG, "plugin_findings_lines", lambda plugin, entries=None: [])
    monkeypatch.setattr(PG, "plugin_sources", lambda plugin, marketplace: [])
    PG.module("agent_sandbox")
    monkeypatch.setattr(PG.module("agent_sandbox"), "kit_check", lambda: None)
    t = Terminal(monkeypatch, PG.module("fixes"), answers=["y"])
    lines = []
    assert PG.sync(agent="codex", out=lines.append) == 0, lines
    assert t.ran == [["sandbox-ai", "plugins", "codex", "trust-hooks", "tool@market"]], (t.ran, lines)


# -- vpn: a profile's secret that is not kept, the check after a change ------------------------------------------------

AS = load("agent_sandbox_r9s5b", "agent_sandbox.py")
V = AS.load_vpn_module()
FP = "A" * 40
CERT = "c" * 70


@pytest.fixture
def vpn_home(tmp_path, monkeypatch):
    for name, sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data")):
        (tmp_path / sub).mkdir()
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    fixes = V.fixes_module()
    monkeypatch.setattr(V, "fixes_module", lambda: fixes)
    return fixes


def test_vpn_add_tor_keeps_its_bridge_secret_right_there(vpn_home, monkeypatch):
    """`vpn add NAME --tor --bridge-secret S` with no S: "no secret S; keep the bridge lines with: sandbox-ai secrets
    set S" - asked, kept, and the profile added (vpn's main: fixes.recognised, audit r2 C11 - a guard of it)."""
    def keep(command):
        V.secret_store().FileStore().set("MY_BRIDGES", f"obfs4 192.0.2.10:443 {FP} cert={CERT} iat-mode=0\n",
                                         plain=True)
        return 0
    t = Terminal(monkeypatch, vpn_home, answers=["y", "n"], run=keep)
    assert V.main(["add", "anon", "--tor", "--bridge-secret", "MY_BRIDGES"]) == 0
    assert t.ran[0] == ["sandbox-ai", "secrets", "set", "MY_BRIDGES"], t.ran
    assert V.load_profile("anon")["tor"]["bridges"] == 1


def test_vpn_set_offers_the_check(vpn_home, monkeypatch, capsys):
    assert V.main(["add", "anon", "--tor"]) == 0
    t = Terminal(monkeypatch, vpn_home, answers=["y"])
    assert V.main(["set", "anon", "--exit-country", "de"]) == 0
    assert t.ran == [["sandbox-ai", "vpn", "check", "anon"]], t.ran


# -- mcp change: a server the start does not reach, attached first ------------------------------------------------------

M = load("sandbox_mcp_r9s5b", "mcp.py")
MC = M.change_module()


def test_mcp_change_attaches_a_server_first_and_changes_it_then(monkeypatch):
    """"attach it first (sandbox-ai mcp attach NAME START --live), then change it" - both done after one yes."""
    calls = []

    def change(name, start, limits=None, mounts=(), keep=False, out=print, ask=False):
        calls.append(ask)
        if len(calls) == 1:
            refused = MC.Refused("web does not reach the MCP server demo now: attach it first", "not-attached")
            refused.attach = ["mcp", "attach", "demo", "web", "--live"]
            raise refused
        return {"ok": True}
    monkeypatch.setattr(MC, "change", change)
    t = Terminal(monkeypatch, MC.module("fixes"), answers=["y"])
    assert MC.main(["demo", "web", "--limits", "memory=1g"]) == 0
    assert t.ran == [["sandbox-ai", "mcp", "attach", "demo", "web", "--live"]] and calls == [True, True], (t.ran, calls)


# -- mcp tools: the list seen last differs from the pin ----------------------------------------------------------------

MP = load("sandbox_mcp_pins_r9s5b", "mcp_pins.py")


def test_mcp_tools_offers_the_repin_of_a_list_that_differs(tmp_path, monkeypatch):
    """"(pin it: sandbox-ai mcp tools NAME --repin)" - asked (No first) and pinned right there."""
    pinned = {"server": "files", "pinned": "2026-12-01", "how": "first list", "tools": {"a": {"digest": "0" * 64,
                                                                                          "definition": "A"}}}
    monkeypatch.setattr(MP, "load", lambda project, name, kind=None: pinned if kind is None else None)
    monkeypatch.setattr(MP, "load_seen", lambda project, name, kind=None: {"seen": "2026-12-02", "tools": {}})
    monkeypatch.setattr(MP, "changes", lambda before, after: [{"tool": "a", "change": "changed"}])
    repinned = []
    monkeypatch.setattr(MP, "repin", lambda project, name, force=False: repinned.append(name))
    t = Terminal(monkeypatch, MP.fixes_module(), answers=["y"])
    said = []
    assert MP.main(["files", "--project", str(tmp_path)], out=said.append) == 0, said
    assert repinned == ["files"] and "[y/N]" in t.asked[0] and "pinned for" in said[-1], (t.asked, said)


# -- mcp copy: the secrets the target keeps none of --------------------------------------------------------------------

CP = M.copy_module()


def test_mcp_copy_brings_the_secrets_the_target_lacks_and_copies_again(monkeypatch, capsys):
    """"host1 has no secret OWN_TOKEN (...); resolve: sandbox-ai secrets set OWN_TOKEN there" ended the copy; now the
    source's is sent there (or typed and kept there) after one question, and the copy runs again."""
    results = [{"from": "local", "to": "host1", "dry_run": False, "attached": [], "written": False, "servers": [
        {"server": "own", "problems": [{"kind": "secret", "text": "host1 has no secret OWN_TOKEN (for TOKEN)",
                                        "fix": "sandbox-ai secrets set OWN_TOKEN there"}], "notes": [],
         "warnings": [], "replace": False}]},
               {"from": "local", "to": "host1", "dry_run": False, "attached": [], "written": True, "servers": [
                   {"server": "own", "problems": [], "notes": [], "warnings": [], "replace": False}]}]
    monkeypatch.setattr(CP, "copy", lambda a, out=print: results.pop(0))
    monkeypatch.setattr(CP, "copy_text", lambda result: "copied" if not result["servers"][0]["problems"] else "no")
    monkeypatch.setattr(CP, "secret_names", lambda: {"OWN_TOKEN"})
    hosts = CP.hosts_module()
    t = Terminal(monkeypatch, hosts.FIXES(), answers=["y", "y"])
    a = type("A", (), {"json": False, "dry_run": False, "source": hosts.LOCAL, "target": "host1"})()
    said = []
    assert CP.copy_main(a, out=said.append) == 0, (said, t.ran, capsys.readouterr().err)
    assert t.ran == [["sandbox-ai", "secrets", "send", "OWN_TOKEN", "host1", "--yes"]], t.ran
    assert said == ["no", "copied"]


def test_mcp_copy_does_not_ask_while_something_else_blocks_it(monkeypatch):
    result = {"from": "local", "to": "host1", "dry_run": False, "attached": [], "written": False, "servers": [
        {"server": "own", "problems": [{"kind": "secret", "text": "host1 has no secret T (for T)", "fix": ""},
                                       {"kind": "path", "text": "/data", "fix": "--path"}], "notes": []}]}
    monkeypatch.setattr(CP, "copy", lambda a, out=print: result)
    monkeypatch.setattr(CP, "copy_text", lambda result: "no")
    t = Terminal(monkeypatch, CP.hosts_module().FIXES())
    a = type("A", (), {"json": False, "dry_run": False, "source": "local", "target": "host1"})()
    assert CP.copy_main(a, out=lambda line: None) == 1 and t.asked == [] and t.ran == []


# -- toolchain attach: another version attached --------------------------------------------------------------------------

TC = load("sandbox_toolchains_r9s5b", "toolchains.py")


def test_toolchain_attach_detaches_the_other_version_and_attaches_when_asked(monkeypatch):
    """"jdk 21 is attached to claude-1, not jdk@17 ... - detach it first (sandbox-ai toolchain detach claude-1 jdk)"
    was the end on a terminal (the app had its fix); asked now (No first), detached and attached."""
    record = {"run": "claude-1"}
    net = type("Net", (), {"running": staticmethod(lambda: {"claude-1": record}),
                           "choose": staticmethod(lambda runs, run, command=None: record)})
    real = TC.module
    monkeypatch.setattr(TC, "module", lambda name: net if name == "net" else real(name))
    tries, detached = [], []

    def attach_offered(record, value, **kwargs):
        tries.append(value)
        if len(tries) == 1:
            error = ValueError("jdk 21.0.9 is attached to claude-1, not jdk@17 - detach it first")
            error.detach = {"name": "jdk", "force": False, "question": "detach jdk 21.0.9 from claude-1 and attach "
                                                                      "jdk@17 instead"}
            raise error
    monkeypatch.setattr(TC, "attach_offered", attach_offered)
    monkeypatch.setattr(TC, "detach", lambda record, value, force=False, out=print: detached.append((value, force)))
    t = Terminal(monkeypatch, TC.module("fixes"), answers=["y"])
    assert TC.main(["attach", "claude-1", "jdk@17"]) == 0
    assert detached == [("jdk", False)] and tries == ["jdk@17", "jdk@17"] and "[y/N]" in t.asked[0]


# -- rules check: a project file that is not trusted ---------------------------------------------------------------------

RC = load("sandbox_rules_cmd_r9s5b", "rules_cmd.py")


def test_rules_check_offers_the_trust_of_its_project_file(monkeypatch, tmp_path):
    """"ok project (...): ... - the project file is not trusted (sandbox-ai wizard trust)" - shown and trusted now."""
    fixes = RC.launcher().FIXES
    t = Terminal(monkeypatch, fixes)
    said = []
    results = [{"name": "project", "path": str(tmp_path / ".sandbox-ai.json"), "ok": True, "summary": "2 rules",
                "trusted": False}]
    assert RC.show_check(results, said.append, False) == 0
    assert t.ran == [["sandbox-ai", "wizard", "trust", str(tmp_path / ".sandbox-ai.json")]] and "trusted now" in said[-1]


# -- tor status: the Tor container of an older start ---------------------------------------------------------------------

TL = load("sandbox_tor_live_r9s5b", "tor_live.py")


def test_tor_status_of_an_old_container_offers_the_restart(monkeypatch):
    def status(start, circuits=False, run=None):
        raise TL.Refused("the Tor container of this start is from an older sandbox-ai: it cannot be asked yet",
                         "old-container")
    monkeypatch.setattr(TL, "status", status)
    t = Terminal(monkeypatch, TL.module("fixes"), answers=["y"])
    assert TL.main(["status", "anon-1"]) == 0
    assert t.ran == [["sandbox-ai", "resume", "anon-1", "--restart"]], t.ran


# -- team: a session a removed member left, a lead of an older sandbox-ai ------------------------------------------------

TM = load("sandbox_team_r9s5b", "team.py")


def test_team_add_member_deletes_the_session_a_removed_member_left_and_adds_it(monkeypatch):
    """"web-codex is in use already (a member removed before keeps its session): remove it first with sandbox-ai
    delete web-codex --yes" - asked (No first), deleted, and the member added."""
    calls = []

    def add_member(name, agent, *args, **kwargs):
        calls.append(agent)
        if len(calls) == 1:
            raise TM.remedied(TM.Taken("web-codex is in use already", {}), "delete web-codex and add codex",
                              ["delete", "web-codex", "--yes"])
        return {"ok": True, "started": True}
    monkeypatch.setattr(TM, "add_member", add_member)
    t = Terminal(monkeypatch, TM.cached_module("sandbox_ai_fixes_for_team", "fixes.py"), answers=["y"])
    assert TM.main(["add-member", "web", "codex"]) == 0
    assert t.ran == [["sandbox-ai", "delete", "web-codex", "--yes"]] and calls == ["codex", "codex"]
    assert "[y/N]" in t.asked[0]


def test_team_add_member_says_it_without_a_terminal(monkeypatch, capsys):
    def add_member(name, agent, *args, **kwargs):
        raise TM.remedied(TM.Taken("web-codex is in use already: remove it first with sandbox-ai delete web-codex "
                                   "--yes", {}), "delete web-codex", ["delete", "web-codex", "--yes"])
    monkeypatch.setattr(TM, "add_member", add_member)
    assert TM.main(["add-member", "web", "codex"]) == 1
    assert "sandbox-ai delete web-codex --yes" in capsys.readouterr().err


def test_team_from_session_of_an_older_lead_offers_its_restart(monkeypatch):
    def from_session(start, name=None, out=print, run=None):
        old = TM.TooOld("work was started by an older sandbox-ai, which cannot lead a team while it runs")
        old.restart = ["resume", "work", "--restart"]
        raise old
    monkeypatch.setattr(TM, "from_session", from_session)
    t = Terminal(monkeypatch, TM.cached_module("sandbox_ai_fixes_for_team", "fixes.py"), answers=["y"])
    assert TM.main(["from-session", "work"]) == 0
    assert t.ran == [["sandbox-ai", "resume", "work", "--restart"]]


# -- service add: a service of that name runs already ----------------------------------------------------------------------

SL = load("sandbox_service_live_r9s5b", "service_live.py")


def test_service_add_of_a_name_that_runs_replaces_it_when_asked(monkeypatch):
    """"web runs a service named redis already: sandbox-ai service remove web redis first" - asked (No first),
    removed, and added anew."""
    calls = []

    def add(start, spec, keep=False, out=print):
        calls.append(spec)
        if len(calls) == 1:
            taken = ValueError("web runs a service named redis already: sandbox-ai service remove web redis first")
            taken.replace = ["service", "remove", "web", "redis"]
            raise taken
        return {"ok": True}
    monkeypatch.setattr(SL, "add", add)
    t = Terminal(monkeypatch, SL.launcher().FIXES, answers=["y"])
    assert SL.main(["add", "web", "redis"]) == 0
    assert t.ran == [["sandbox-ai", "service", "remove", "web", "redis"]] and calls == ["redis", "redis"]


# -- why: a sandbox that runs on without its supervisor -------------------------------------------------------------------

WY = load("sandbox_why_r9s5b", "why.py")


def test_why_of_an_orphaned_sandbox_offers_its_stop(monkeypatch):
    entry = {"name": "work", "state": "orphaned"}
    starts = type("S", (), {"launcher_printable": staticmethod(str), "entries": staticmethod(lambda kept=True: [entry]),
                            "find": staticmethod(lambda name, found=None: entry)})
    monkeypatch.setattr(WY, "starts", lambda: starts)
    monkeypatch.setattr(WY, "answer", lambda entry: {"name": "work", "ended_by": None, "evidence": "its sandbox runs "
                                                     "on without its supervisor: x; save your work in it, then: "
                                                     "sandbox-ai stop work"})
    t = Terminal(monkeypatch, WY.module("fixes"), answers=["y"])
    assert WY.main(["work"], out=lambda line: None) == 0
    assert t.ran == [["sandbox-ai", "stop", "work"]] and "[y/N]" in t.asked[0]


# -- scans: a new site of a pattern fixed here fails ---------------------------------------------------------------------

def functions_with(file, pattern):
    """{function name: its source} of FILE's functions with a string literal (or an f-string's text) matching
    PATTERN (a docstring is no site)."""
    source = (ROOT / "sandbox" / file).read_text()
    tree = ast.parse(source)
    found = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        docstring = node.body[0].value if node.body and isinstance(node.body[0], ast.Expr) else None
        for inner in ast.walk(node):
            text = inner.value if isinstance(inner, ast.Constant) and isinstance(inner.value, str) else \
                "".join(v.value for v in inner.values if isinstance(v, ast.Constant)) \
                if isinstance(inner, ast.JoinedStr) else None
            if text and inner is not docstring and re.search(pattern, text):
                found[node.name] = ast.get_source_segment(source, node)
                break
    return found


# (file, what a line to copy looks like, the calls that do it there instead, functions that only say it: why)
SCANS = [
    ("notify.py", r"is not kept yet: sandbox-ai secrets set", ("secret_offered",), {}),
    ("notify.py", r"try it: sandbox-ai notify test", ("next_offered",), {}),
    ("notify.py", r"is not kept: sandbox-ai secrets set", ("secret_offered",),
     {"request_of": "the send's refusal; `notify test` keeps the secret first (run_command)",
      "value": "(request_of's)"}),
    ("schedule.py", r"the timer is not on yet: sandbox-ai schedule enable", ("next_offered",), {}),
    ("secret_store.py", r"restart with it: sandbox-ai", ("restart_offered",), {}),
    ("secret_store.py", r"remove it with sandbox-ai secrets delete", ("next_offered",), {}),
    ("publish_logins.py", r"Restart it with the login: sandbox-ai resume", ("restart_offered",), {}),
    ("publish_logins.py", r"is not kept yet: sandbox-ai secrets set", ("secret_offered",), {}),
    # (plugins --status a table since the CLI tables of 0.2.91: "install them: sandbox-ai plugins ..." below it)
    ("plugins.py", r"^install them: ", ("todo.append",),
     {"done": "listed_status's own end (the table, then its hints): listed_status puts each in todo"}),
    ("plugins.py", r"trust-hooks", ("next_offered", "def trust_hooks"),
     {"store_plugin_report": "the lines; sync offers trust-hooks right after them", "cli": "the dispatch"}),
    ("plugins.py", r"^sandbox-ai plugins claude --marketplaces-only$", ("next_offered",),
     {"render_marketplaces": "the listing; marketplaces_cli offers the fetch after it"}),
    ("vpn_03_mcp_servers_command.py", r"check it(?: with)?: sandbox-ai vpn check", ("next_offered",), {}),
    ("mcp_change.py", r"attach it first \(sandbox-ai", (".attach =",), {}),
    ("mcp_change.py", r"or at its stop \(sandbox-ai keep", ("step_asked",), {}),
    ("mcp_pins.py", r"\(pin it: sandbox-ai mcp tools", ("choice_asked",), {}),
    ("mcp_copy.py", r"secrets set  there|secrets set \S* ?there", ("secrets_brought",),
     {"plan_import": "the plan's problem; copy_main brings the secret there (secrets_brought)"}),
    ("toolchains.py", r"detach it first \(sandbox-ai toolchain detach", (".detach =",),
     {"unusable": "an attached toolchain of an older sandbox-ai that sets a refused variable (left: rare, r9 report)"}),
    ("toolchains.py", r"sandbox-ai toolchain detach .* --force$", (".detach =",), {}),
    ("rules_cmd.py", r"is not trusted \(sandbox-ai wizard trust\)", ("trust_offered",), {}),
    ("toolchains.py", r"A newer sandbox-ai may: sandbox-ai update", (".update = True",), {}),
    ("toolchains.py", r"a newer sandbox-ai brings the keys \(sandbox-ai update\)", ("newer_offered",),
     {"signature_problem": "the words; `toolchain catalog` offers the update after them (main: newer_offered)"}),
    ("tor_live.py", r"restart the start \(sandbox-ai resume START --restart\)", ("restart_offered",),
     {"ask": "the refusal (code old-container); main offers the restart"}),
    ("team.py", r"remove it first with sandbox-ai delete", ("remedied(",), {}),
    ("team.py", r"which cannot lead a team while it runs", (".restart =",), {}),
    ("service_live.py", r"runs a service named .*already: sandbox-ai service remove", (".replace =",), {}),
    ("why.py", r"save your work in it, then: sandbox-ai stop", ("choice_asked",),
     {"answer": "the evidence; main offers the stop after it"}),
]


@pytest.mark.parametrize("file, pattern, calls, described", SCANS)
def test_scan_every_line_to_copy_of_a_fixed_pattern_is_done_where_it_is_said(file, pattern, calls, described):
    found = functions_with(file, pattern)
    assert found, f"{file}: the pattern {pattern!r} is gone - update the scan"
    for name, source in found.items():
        if name in described:
            continue
        assert any(call in source for call in calls), f"{file}: {name}() names {pattern!r} to copy, does none of {calls}"


@pytest.mark.parametrize("file, function, call", [
    ("plugins.py", "sync", "trust-hooks"), ("plugins.py", "marketplaces_cli", "--marketplaces-only"),
    ("mcp_copy.py", "copy_main", "secrets_brought"), ("why.py", "main", "choice_asked"),
    ("tor_live.py", "main", "restart_offered"), ("team.py", "offered", "choice_asked"),
    ("toolchains.py", "main", "choice_asked"), ("toolchains.py", "main", "newer_offered"),
    ("mcp_change.py", "main", "exc.attach")])
def test_scan_what_a_described_line_names_is_offered_by_its_caller(file, function, call):
    source = (ROOT / "sandbox" / file).read_text()
    tree = ast.parse(source)
    bodies = [ast.get_source_segment(source, node) for node in ast.walk(tree)
              if isinstance(node, ast.FunctionDef) and node.name == function]
    assert any(call in body for body in bodies), f"{file}: {function}() does not offer it ({call})"


def test_toolchain_add_an_entry_only_a_newer_sandbox_ai_reads_offers_the_update(monkeypatch):
    """"pyside6 is in the catalog, but this sandbox-ai cannot use its entry (...). A newer sandbox-ai may: sandbox-ai
    update" - the update asked and run here, then the add again in the updated one."""
    def add(name, *args, **kwargs):
        return TC.find_entry([], name, problems=[f"catalog: entry 3: {name}: a field this version lacks: left out"])
    monkeypatch.setattr(TC, "add", add)
    t = Terminal(monkeypatch, TC.module("fixes"), answers=["y"])
    assert TC.main(["add", "pyside6"]) == 0
    assert t.ran == [["sandbox-ai", "update"], ["sandbox-ai", "toolchain", "add", "pyside6"]], t.ran
