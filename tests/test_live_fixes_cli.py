"""Live actions on a running sandbox keep their structure for programs (audit G1, direct-fix round 0.2.87): `mcp attach
--json`, `kits|plugins attach --json`, `workspace add --json`, `devices add --json` and `toolchain attach --json`
(test_toolchain_attach_build.py) print a refusal as ONE JSON line on standard output - {"ok": false, "refused",
"code" (fixes, paused, restart, refused), "restart" (the words after sandbox-ai of the start that gives it), "resume"
(the start to resume first), "fixes" (the plan's items)} - instead of "What fixes it (copy these lines)". The app reads
it (live_fixes.py): it asks once, does it on the session's host, and does the action again. Driven through each
command's own main as `sandbox-ai ...` runs it; only what reaches the running sandbox is stood in for."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def one_line(text):
    """The one JSON line of TEXT (standard output)."""
    lines = [line for line in text.splitlines() if line.startswith("{")]
    assert len(lines) == 1, text
    return json.loads(lines[0])


@pytest.fixture(autouse=True)
def private_home(tmp_path, monkeypatch):
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))


class Starts:
    """starts.find's stand-in: START in STATE."""

    def __init__(self, state, kind="agent", real=None):
        self.state, self.kind, self.real = state, kind, real

    def module(self, name):
        return self.real.module(name)

    def find(self, start):
        return {"name": start, "state": self.state, "kind": self.kind, "directory": "/x", "run": "r1", "id": start}

    def find_awake(self, start, *_args, **_kwargs):  # (nobody to ask here: the start as it is)
        return self.find(start)


def test_mcp_attach_live_json_of_a_paused_start_names_the_resume(monkeypatch, capsys):
    mcp = load("livefix_mcp", "mcp.py")
    real = mcp.starts_module()
    monkeypatch.setattr(mcp, "starts_module", lambda: Starts("paused", real=real))
    assert mcp.cli(["attach", "demo", "s1", "--live", "--json"]) == 1
    data = one_line(capsys.readouterr().out)
    assert data["ok"] is False and data["code"] == "paused" and data["resume"] == "s1"
    assert "is paused: resume it first" in data["refused"]


def test_mcp_attach_live_json_of_an_unknown_server_carries_what_adds_it(monkeypatch, capsys):
    """Unknown on that host: what adds it (the launcher's mcp_fixes, from its catalog) as the plan's items, asked
    by nobody (no terminal question with --json, even on a terminal)."""
    mcp = load("livefix_mcp2", "mcp.py")

    def unknown(name, start, helper=None, out=print, extra=(), ssh_key=None):
        error = ValueError(f"Unknown MCP server: {name}; defined: demo")
        error.fixes = [mcp.launcher().FIXES.fix("mcp", name, f"the MCP server {name} is not added on this host",
                                                "add it from its signed catalog", [["sandbox-ai", "mcp", "add", name]])]
        raise error
    monkeypatch.setattr(mcp, "attach_live", unknown)
    monkeypatch.setattr(mcp.launcher(), "offer_fixes", lambda *a, **k: pytest.fail("asked"))
    assert mcp.cli(["attach", "binwalk", "s1", "--live", "--json"]) == 1
    data = one_line(capsys.readouterr().out)
    assert data["code"] == "fixes" and data["refused"] == "Unknown MCP server: binwalk; defined: demo"
    assert data["fixes"][0]["commands"] == [["sandbox-ai", "mcp", "add", "binwalk"]]


def test_mcp_attach_live_json_where_only_a_restart_gives_it(monkeypatch, capsys):
    mcp = load("livefix_mcp3", "mcp.py")

    def too_old(start):
        raise mcp.NotLive(f"{start} was started by a version of sandbox-ai that cannot take an MCP server while it "
                          "runs", "too-old", "running")
    monkeypatch.setattr(mcp, "live_target", too_old)
    assert mcp.cli(["attach", "demo", "s1", "--live", "--json"]) == 1
    data = one_line(capsys.readouterr().out)
    assert data["code"] == "restart" and data["restart"] == ["resume", "s1", "--restart", "--mcp", "demo"]


def test_kits_attach_json_paused_and_restart(monkeypatch, capsys):
    kits_live = load("livefix_kits", "kits_live.py")
    monkeypatch.setattr(kits_live.mcp(), "starts_module", lambda: Starts("paused"))
    assert kits_live.run_cli(lambda out: kits_live.target("s1"), True) == 1
    data = one_line(capsys.readouterr().out)
    assert data["code"] == "paused" and data["resume"] == "s1"
    # (a plugin's hooks not approved: their review as a fix in a terminal - the app opens it, then attaches again)
    error = kits_live.refused("p@m brings 1 hook(s) not approved", fixes=[kits_live.launcher().FIXES.fix(
        "plugin-hooks", "p@m", "the hooks of p@m are not approved", "review", [["sandbox-ai", "plugins", "claude",
                                                                               "trust-hooks", "p@m"]], terminal=True)])

    def hooks(out):
        raise error
    monkeypatch.setattr(kits_live.launcher(), "offer_fixes", lambda *a, **k: pytest.fail("asked"))
    assert kits_live.run_cli(hooks, True) == 1
    data = one_line(capsys.readouterr().out)
    assert data["code"] == "fixes" and data["fixes"][0]["terminal"] is True


def test_kits_attach_json_keeps_the_workspace_changes_answer(capsys):
    kits_live = load("livefix_kits2", "kits_live.py")

    def changed(out):
        error = ValueError("files its agent reads at a start changed")
        error.answer = {"code": "workspace-changes", "changes": [{"path": "CLAUDE.md", "change": "changed"}]}
        raise error
    assert kits_live.run_cli(changed, True) == 1
    data = one_line(capsys.readouterr().out)
    assert data["code"] == "workspace-changes" and data["changes"][0]["path"] == "CLAUDE.md"


def test_workspace_add_json_names_the_restart_that_gives_it(monkeypatch, capsys, tmp_path):
    workspaces = load("livefix_workspaces", "workspaces.py")
    record = {"run": "r1", "start": "s1"}
    monkeypatch.setattr(workspaces.module("net"), "running", lambda: {"r1": record})
    monkeypatch.setattr(workspaces.module("net"), "choose", lambda runs, run, command=None: record)
    monkeypatch.setattr(workspaces, "session_of", lambda record: "s1")

    def old(record, value, read_only, out=print, name=None):
        raise ValueError("r1 was started by sandbox-ai 0.1.75 or older, which made no place for workspaces added "
                         "later: restart it with the workspace (sandbox-ai resume NAME --restart --workspace DIR)")
    monkeypatch.setattr(workspaces, "add", old)
    said = []
    assert workspaces.main(["add", "r1", str(tmp_path), "--json"], out=said.append) == 1
    data = one_line("\n".join(said))
    assert data["code"] == "restart" and data["restart"] == ["resume", "s1", "--restart", "--workspace",
                                                             str(tmp_path.resolve())]
    said.clear()
    assert workspaces.main(["add", "r1", str(tmp_path)], out=said.append) == 1 and said == []  # (no --json: text)


def test_devices_add_json_gives_the_udev_rule_as_a_fix(monkeypatch, capsys):
    devices = load("livefix_devices", "devices.py")
    launcher = devices.module("agent_sandbox")
    record = {"run": "r1"}
    monkeypatch.setattr(devices.module("net"), "running", lambda: {"r1": record})
    monkeypatch.setattr(devices.module("net"), "choose", lambda runs, run, command=None: record)
    rule = launcher.FIXES.fix("device", "/dev/ttyUSB0", "your user cannot open /dev/ttyUSB0 directly",
                              "give your user the device with a udev rule, then replug it",
                              [["sudo", "udevadm", "trigger"]], needed=False, manual="it needs root")

    def add(record, value, out=print, launcher=None, fixes=None, **kw):
        fixes.append(rule)
        out("added")
    monkeypatch.setattr(devices, "add", add)
    said = []
    assert devices.main(["add", "r1", "/dev/ttyUSB0", "--json"], out=said.append) == 0
    data = one_line("\n".join(said))
    assert data["ok"] is True and data["fixes"][0]["verdict"] == "manual"
    assert data["fixes"][0]["commands"] == [["sudo", "udevadm", "trigger"]]
    assert "added" in capsys.readouterr().err

    def refused(record, value, out=print, launcher=None, fixes=None, **kw):
        raise ValueError("/dev/ttyUSB0: a rule denies it")
    monkeypatch.setattr(devices, "add", refused)
    said.clear()
    assert devices.main(["add", "r1", "/dev/ttyUSB0", "--json"], out=said.append) == 1
    assert one_line("\n".join(said))["code"] == "refused"


def test_devices_add_on_a_terminal_offers_the_udev_rule_and_runs_it(monkeypatch, capsys):
    """Dead-end round R03 (0.2.90): `devices add` on a terminal said the udev rule as lines to copy ("they need
    root"); now it is asked once and its sudo lines run right there (fixes.with_root), as a start does."""
    devices = load("livefix_devices_tty", "devices.py")
    launcher = devices.module("agent_sandbox")
    record = {"run": "r1"}
    monkeypatch.setattr(devices.module("net"), "running", lambda: {"r1": record})
    monkeypatch.setattr(devices.module("net"), "choose", lambda runs, run, command=None: record)
    rule = launcher.FIXES.fix("device", "/dev/ttyUSB0", "your user cannot open /dev/ttyUSB0 directly",
                              "give your user the device with a udev rule, then replug it",
                              [["sudo", "udevadm", "trigger"]], needed=False, manual=launcher.FIXES.ROOT_WHY)
    given = []

    def add(record, value, out=print, launcher=None, fixes=None, **kw):
        given.append(fixes)
        if fixes is not None:
            fixes.append(rule)
        out("added")
    monkeypatch.setattr(devices, "add", add)
    fixes = launcher.FIXES
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    ran = []
    monkeypatch.setattr(fixes, "run", lambda chosen, **kw: ran.extend(item["commands"] for item in chosen)
                        or [item["id"] for item in chosen])
    said = []
    assert devices.main(["add", "r1", "/dev/ttyUSB0"], out=said.append) == 0
    assert ran == [[["sudo", "udevadm", "trigger"]]] and "added" in said
    # declined: the device stays added, the rule is said once
    ran.clear()
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "n")
    assert devices.main(["add", "r1", "/dev/ttyUSB0"], out=said.append) == 0 and ran == []
    assert "udevadm trigger" in capsys.readouterr().err
    # no terminal: as before (the note with the lines, said by add)
    monkeypatch.setattr(fixes, "on_terminal", lambda: False)
    given.clear()
    assert devices.main(["add", "r1", "/dev/ttyUSB0"], out=said.append) == 0 and given == [None]
