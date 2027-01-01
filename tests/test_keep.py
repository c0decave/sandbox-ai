"""sandbox-ai keep and the question at a stop: what a running start got during its run that its project file lacks,
each item ticked or not (and why), saved into its .sandbox-ai.json - against a real control socket (test_net's
supervisor thread); the stop itself is never run here (the fixture's run is this test process)."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

from test_net import fake_resolver, net, no_login_runtime, sandbox  # noqa: F401  (fixtures and the net module)

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"keep_test_{name}", ROOT / f"sandbox/{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def keep(monkeypatch):
    """keep.py with test_net's net (its liveness patched by no_login_runtime) also under its starts module."""
    module = load("keep")
    module._modules["net"] = net
    starts = module.module("starts")
    starts._modules["net"] = net
    monkeypatch.setattr(module, "setting", lambda: "ask")
    return module


@pytest.fixture
def run(sandbox, tmp_path, monkeypatch):
    """The fixture's run with a trusted, empty project file in its workspace (tmp_path/app); its record."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    app = tmp_path / "app"
    app.mkdir(exist_ok=True)
    (app / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "codex", "options": []}))
    net.launcher().trust_config(app / ".sandbox-ai.json")
    record = {**json.loads((sandbox["run"] / "run.json").read_text()), "directory": str(sandbox["run"])}
    return {"sandbox": sandbox, "app": app, "record": record, "dir": sandbox["run"]}


def rewrite(run, **fields):
    path = run["dir"] / "run.json"
    data = {**json.loads(path.read_text()), **fields}
    path.write_text(json.dumps(data))
    run["record"].update(fields)


def answered(run, ident, question, decision="allow", scope="run", reason="answered"):
    """An answered question of the run, as the supervisor leaves it: ID.json and its ID.done."""
    directory = run["dir"] / "approvals"
    directory.mkdir(exist_ok=True)
    (directory / f"{ident}.json").write_text(json.dumps({"id": ident, **question}))
    (directory / f"{ident}.done").write_text(json.dumps({"decision": decision, "scope": scope, "reason": reason}))


def by_id(data):
    return {item["id"]: item for item in data["items"]}


def project(run):
    return json.loads((run["app"] / ".sandbox-ai.json").read_text())


def given_everything(run):
    """A run that got one item of every kind during its run."""
    record = run["record"]
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "pypi.org", "--allow-tcp", "192.0.2.7:8443",
                     "--allow", "198.51.100.0/24", "--nameserver", "192.0.2.53"], out=lambda line: None,
                    resolver=fake_resolver) == 0
    # names and addresses opened by questions answered once, for the run, always, and by --ask allow
    names = {"once.example": ["192.0.2.71"], "run.example": ["192.0.2.72"], "always.example": ["192.0.2.73"],
             "auto.example": ["192.0.2.74"], "nobody.example": ["192.0.2.75"]}
    net.update_hosts(record, names)
    run["sandbox"]["network"].change({"op": "allow", "https": [a for v in names.values() for a in v]})
    answered(run, "1-1-1", {"kind": "dns", "name": "once.example"}, scope="once")
    answered(run, "1-1-2", {"kind": "dns", "name": "run.example"}, scope="run")
    answered(run, "1-1-3", {"kind": "dns", "name": "auto.example"}, scope="run",
             reason=net.approvals_module().AUTO_REASON)
    answered(run, "1-1-4", {"kind": "dns", "name": "denied.example"}, decision="deny")
    net.approvals_module().remember(str(run["app"]), host="always.example", details={"question": "1-1-5"})
    (run["dir"] / "wildcards.json").write_text(json.dumps(["*.added.example"]))
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    lib, ro, single = run["app"].parent / "lib", run["app"].parent / "ro", run["app"].parent / "notes.txt"
    lib.mkdir(exist_ok=True)
    (run["dir"] / "workspaces.json").write_text(json.dumps({"version": 1, "workspaces": [
        {"host": str(lib), "sandbox": "/workspaces/lib", "mode": "rw", "state": "attached"},
        {"host": str(ro), "sandbox": "/workspaces/ro", "mode": "ro", "state": "attached"},
        {"host": str(single), "sandbox": "/workspaces/notes.txt", "mode": "rw", "kind": "file",
         "state": "attached"}]}))
    rewrite(run, mcp_servers=["github", "fetch", "helper-qwen-1a2b3c4d"],
            mcp_added=[{"name": "fetch", "helper": None}, {"name": "helper-qwen-1a2b3c4d", "helper": "qwen"},
                       {"name": "gone", "helper": None}],
            companions_live=["opencode"], mode={"name": "medium", "started": "low"})
    (run["dir"] / "kits-live.json").write_text(json.dumps({"entries": [
        {"kind": "skills", "name": "review", "from": "kit egm", "kit": "egm"},
        {"kind": "skills", "name": "loose", "from": "/home/me/skills/loose", "kit": None}],
        "plugins": [{"plugin": "lint@market", "kept": None}]}))
    (run["dir"] / "toolchains.json").write_text(json.dumps({"version": 1, "toolchains": [
        {"name": "go", "version": "1.23.4", "source": "added", "state": "attached", "manifest": {}},
        {"name": "rust", "version": "1.80.0", "source": "start", "state": "attached", "manifest": {}}]}))
    (run["dir"] / "limits-live.json").write_text(json.dumps({"memory": "4g", "pids": "2048"}))
    session = Path(record["session_dir"])
    (session / net.launcher().RUNTIME_GIT_TOKENS).write_text(json.dumps({"logins": [
        {"url": "https://git.example", "user": "x", "token": "fixture-secret"}]}))


def test_the_list_has_every_kind_ticked_as_given_and_says_what_is_never_saved(keep, run):
    given_everything(run)
    data = keep.listing("codex-1234abcd")
    items = by_id(data)
    ticked = {i for i, item in items.items() if item["ticked"]}
    unticked = {i for i, item in items.items() if item["offered"] and not item["ticked"]}
    never = {i: item["why"] for i, item in items.items() if not item["offered"]}
    assert ticked == {"host:pypi.org", "host:run.example", "host:always.example", "address:192.0.2.7:8443",
                      "network:198.51.100.0/24", "dns:192.0.2.53", "wildcard:*.added.example", "device:/dev/ttyUSB0",
                      "workspace:" + str(run["app"].parent / "lib"), "mcp:fetch", "helper:qwen",
                      "companion:opencode", "kit:egm", "toolchain:go", "limit:memory 4g", "limit:pids 2048",
                      "mode:medium"}
    # what an approval allowed once, what --ask allow allowed, what nobody recorded: listed, not ticked
    assert unticked == {"host:once.example", "host:auto.example", "host:nobody.example"}
    assert items["host:once.example"]["scope"] == "once" and items["host:run.example"]["scope"] == "run"
    assert items["host:auto.example"]["source"] == "auto-approval"
    assert items["host:nobody.example"]["source"] == "unrecorded"
    assert items["host:pypi.org"]["source"] == "net allow" and items["host:always.example"]["scope"] == "always"
    assert "denied.example" not in json.dumps(data)
    # never offered, each with why: a read-only folder, a file, a folder not a kit, a plugin
    assert set(never) == {"mount:" + str(run["app"].parent / "ro"), "mount:" + str(run["app"].parent / "notes.txt"),
                          "kit:loose", "plugin:lint@market"}
    assert all(never.values())
    # review 0.2.61: the hint named `sandbox-ai kits plugins`, a command that does not exist
    assert "kits plugins" not in never["plugin:lint@market"] and "kits add-plugin" in never["plugin:lint@market"]
    assert items["helper:qwen"]["option"] == ["--helper", "qwen"] and items["mcp:fetch"]["option"] == ["--mcp", "fetch"]
    assert "mcp:github" not in items and "mcp:gone" not in items  # the start's own; one detached again
    assert "toolchain:rust" not in items  # the start's own
    # Git logins never: not an item, only a note; the token nowhere
    assert "fixture-secret" not in json.dumps(data) and any("Git logins" in note for note in data["notes"])
    assert data["can_save"] and data["project"] == str(net.launcher().config_key(run["app"] / ".sandbox-ai.json"))
    assert data["setting"] == "ask" and not data["new_file"]


def test_a_laxer_mode_is_never_offered_a_stricter_one_is_ticked(keep, run):
    rewrite(run, mode={"name": "low", "started": "medium"})
    item = by_id(keep.listing("codex-1234abcd"))["mode:low"]
    assert not item["offered"] and not item["ticked"] and "laxer" in item["why"]
    rewrite(run, mode={"name": "high", "started": "medium", "refuses": ["--allow-host"]})
    item = by_id(keep.listing("codex-1234abcd"))["mode:high"]
    assert item["offered"] and item["ticked"]
    result = keep.save("codex-1234abcd")
    assert project(run)["mode"] == "high" and result["saved"] == ["mode:high"]
    assert "mode:high" not in by_id(keep.listing("codex-1234abcd"))  # the file has it now


def test_saving_writes_the_ticked_items_trusts_the_file_and_lists_them_no_more(keep, run):
    given_everything(run)
    result = keep.save("codex-1234abcd")
    document = project(run)
    options = document["options"]
    for pair in (["--allow-host", "pypi.org"], ["--allow-host", "run.example"], ["--mcp", "fetch"],
                 ["--helper", "qwen"], ["--with", "opencode"], ["--kit", "egm"], ["--toolchain", "go"],
                 ["--memory", "4g"], ["--pids", "2048"], ["--device", "/dev/ttyUSB0"], ["--nameserver", "192.0.2.53"]):
        assert keep.has_pair(options, pair), pair
    assert "once.example" not in options and "auto.example" not in options and "nobody.example" not in options
    assert document["workspaces"] == [str(run["app"].parent / "lib")]
    assert document["mode"] == "medium"
    assert "fixture-secret" not in json.dumps(document)
    l = net.launcher()
    assert l.trusted_configs()[str(l.config_key(run["app"] / ".sandbox-ai.json"))]
    assert set(result["saved"]) >= {"host:pypi.org", "mcp:fetch"} and result["added"]
    left = keep.listing("codex-1234abcd")
    assert {i["id"] for i in keep.offered(left)} == {"host:once.example", "host:auto.example", "host:nobody.example"}
    # ticked by hand: --only saves exactly those, an unticked one too; never-offered ones never
    result = keep.save("codex-1234abcd", only=["host:once.example", "kit:loose", "host:none.example"])
    assert result["saved"] == ["host:once.example"]
    assert any("never saved" in note and "kit:loose" in note for note in result["notes"])
    assert any("not listed" in note for note in result["notes"])
    assert keep.has_pair(project(run)["options"], ["--allow-host", "once.example"])


def test_a_limit_saved_again_replaces_its_value(keep, run):
    (run["dir"] / "limits-live.json").write_text(json.dumps({"memory": "4g"}))
    keep.save("codex-1234abcd")
    (run["dir"] / "limits-live.json").write_text(json.dumps({"memory": "6g"}))
    keep.save("codex-1234abcd")
    options = project(run)["options"]
    assert options.count("--memory") == 1 and keep.has_pair(options, ["--memory", "6g"])


def test_the_administrators_policy_keeps_everything_out_and_says_why(keep, run, monkeypatch):
    given_everything(run)
    monkeypatch.setattr(net.approvals_module(), "policy_scope", lambda: "run")
    data = keep.listing("codex-1234abcd")
    assert not data["can_save"] and "administrator's policy approves at most for run" in data["why"]
    with pytest.raises(ValueError, match="nothing saved"):
        keep.save("codex-1234abcd")
    lines = []
    assert keep.at_stop("codex-1234abcd", decision=True, out=lines.append) is None
    assert any("nothing can be saved" in line for line in lines)
    assert project(run)["options"] == []


def test_an_option_the_policy_forbids_is_never_offered(keep, run, monkeypatch):
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    monkeypatch.setattr(net.launcher(), "load_policy", lambda *a: {"forbid": ["--device"]})
    item = by_id(keep.listing("codex-1234abcd"))["device:/dev/ttyUSB0"]
    assert not item["offered"] and "forbidden by the administrator's policy" in item["why"]


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_a_strict_run_lists_what_its_mode_refuses_at_a_start_as_never_saved(keep, run, mode):
    """In high or paranoid a project file cannot open more than the mode: such an item would stop the next start."""
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "pypi.org"], out=lambda line: None,
                    resolver=fake_resolver) == 0
    rewrite(run, mode={"name": mode, "started": mode, "refuses": ["--allow-host", "--allow-tcp"]})
    (run["dir"] / "kits-live.json").write_text(json.dumps({"entries": [
        {"kind": "skills", "name": "review", "from": "kit egm", "kit": "egm"}], "plugins": []}))
    items = by_id(keep.listing("codex-1234abcd"))
    assert not items["host:pypi.org"]["offered"] and f"security mode {mode} refuses it" in items["host:pypi.org"]["why"]
    assert items["kit:egm"]["offered"]  # what the mode does not refuse stays offered
    keep.save("codex-1234abcd")
    assert "pypi.org" not in project(run)["options"]


def test_a_project_without_a_file_gets_one_only_when_something_is_saved(keep, run):
    net.launcher().forget_config(run["app"] / ".sandbox-ai.json")
    (run["app"] / ".sandbox-ai.json").unlink()
    data = keep.listing("codex-1234abcd")
    assert data["can_save"] and data["new_file"] and keep.offered(data) == []
    assert keep.at_stop("codex-1234abcd", decision=True) is None
    assert not (run["app"] / ".sandbox-ai.json").exists()  # nothing to save: no file
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    lines = []
    keep.at_stop("codex-1234abcd", decision=True, out=lines.append)
    assert project(run) == {"version": 1, "agent": "codex", "options": ["--device", "/dev/ttyUSB0"]}
    assert "a new project file" in lines[-1] and "take it back" in lines[-1]


def test_a_run_without_a_workspace_cannot_save_and_says_why(keep, run):
    rewrite(run, workspace=None)
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    data = keep.listing("codex-1234abcd")
    assert not data["can_save"] and "names no workspace" in data["why"] and data["project"] is None


def test_an_untrusted_project_file_is_never_written(keep, run):
    (run["app"] / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "codex",
                                                             "options": ["--egress-all-allow"]}))
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    data = keep.listing("codex-1234abcd")
    assert not data["can_save"] and "not what you trusted" in data["why"]
    with pytest.raises(ValueError):
        keep.save("codex-1234abcd")


def test_at_stop_asks_on_a_terminal_and_does_what_the_answer_says(keep, run):
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    asked, lines = [], []
    assert keep.at_stop("codex-1234abcd", out=lines.append, read=lambda q: asked.append(q) or "n", tty=True) is None
    assert "Save the ticked ones into" in asked[0] and "[Y/n/choose]" in asked[0]
    assert any(line.lstrip().startswith("[x]") and "device /dev/ttyUSB0" in line for line in lines)
    assert project(run)["options"] == []
    result = keep.at_stop("codex-1234abcd", out=lines.append, read=lambda q: "", tty=True)  # Enter: yes
    assert result["saved"] == ["device:/dev/ttyUSB0"] and "saved into" in lines[-1]


def test_at_stop_choose_asks_each_item_with_its_tick_as_the_default(keep, run):
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "pypi.org"], out=lambda line: None,
                    resolver=fake_resolver) == 0
    net.update_hosts(run["record"], {"once.example": ["192.0.2.71"]})
    answered(run, "1-1-1", {"kind": "dns", "name": "once.example"}, scope="once")
    answers = iter(["choose", "y", ""])  # once.example (sorted first): y; pypi.org: Enter (ticked: yes)
    questions = []
    keep.at_stop("codex-1234abcd", out=lambda line: None, read=lambda q: questions.append(q) or next(answers),
                 tty=True)
    assert "[y/N]" in next(q for q in questions if "once.example" in q)  # not ticked: No by default
    options = project(run)["options"]
    assert keep.has_pair(options, ["--allow-host", "pypi.org"]) and keep.has_pair(options, ["--allow-host",
                                                                                           "once.example"])


def test_at_stop_without_a_terminal_saves_nothing_and_says_how(keep, run):
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    lines = []
    assert keep.at_stop("codex-1234abcd", out=lines.append, tty=False) is None
    assert project(run)["options"] == [] and "no terminal to ask" in lines[0] and "--keep" in lines[0]


def test_the_setting_save_saves_the_ticked_ones_unasked_and_off_does_nothing(keep, run, monkeypatch):
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    net.update_hosts(run["record"], {"once.example": ["192.0.2.71"]})
    answered(run, "1-1-1", {"kind": "dns", "name": "once.example"}, scope="once")
    monkeypatch.setattr(keep, "setting", lambda: "off")
    assert keep.at_stop("codex-1234abcd", read=lambda q: pytest.fail("asked"), tty=True) is None
    assert project(run)["options"] == []
    monkeypatch.setattr(keep, "setting", lambda: "save")
    lines = []
    result = keep.at_stop("codex-1234abcd", out=lines.append, read=lambda q: pytest.fail("asked"), tty=False)
    assert result["saved"] == ["device:/dev/ttyUSB0"]  # never the "once" approval
    assert "once.example" not in project(run)["options"] and "saved into" in lines[-1] and "take it back" in lines[-1]


def test_at_stop_decision_wins_over_the_setting(keep, run, monkeypatch):
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    monkeypatch.setattr(keep, "setting", lambda: "save")
    assert keep.at_stop("codex-1234abcd", decision=False) is None and project(run)["options"] == []
    monkeypatch.setattr(keep, "setting", lambda: "off")
    assert keep.at_stop("codex-1234abcd", decision=True, out=lambda line: None)["saved"] == ["device:/dev/ttyUSB0"]


def test_nothing_to_keep_asks_nothing(keep, run):
    assert keep.at_stop("codex-1234abcd", read=lambda q: pytest.fail("asked"), tty=True) is None
    assert keep.at_stop("no-such-start", decision=None, tty=True, read=lambda q: pytest.fail("asked")) is None


def test_the_command_lists_as_json_and_saves_with_yes(keep, run, capsys):
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    lines = []
    assert keep.main(["codex-1234abcd", "--json"], out=lines.append) == 0
    data = json.loads("\n".join(lines))
    assert [item["id"] for item in data["items"]] == ["device:/dev/ttyUSB0"]
    assert set(data["items"][0]) == {"id", "kind", "value", "source", "scope", "option", "ticked", "offered", "why",
                                     "session"}
    lines.clear()
    assert keep.main(["codex-1234abcd"], out=lines.append) == 0
    assert "--yes" in lines[-1] and project(run)["options"] == []  # only listed
    lines.clear()
    assert keep.main(["codex-1234abcd", "--yes", "--json"], out=lines.append) == 0
    assert json.loads("\n".join(lines))["saved"] == ["device:/dev/ttyUSB0"]
    assert keep.main(["codex-1234abcd", "--only", "x"], out=lines.append) == 1
    assert "go with --yes" in capsys.readouterr().err
    assert keep.main(["no-such-start"], out=lines.append) == 1


def test_also_kept_in_the_session_is_said(keep, run, monkeypatch):
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    monkeypatch.setattr(keep, "session_options", lambda entry: ["--device", "/dev/ttyUSB0"])
    data = keep.listing("codex-1234abcd")
    assert data["items"][0]["session"] is True
    lines = []
    keep.show(data, lines.append)
    assert "also kept in the session" in lines[2] and lines[1].split() == ["SAVE", "ID", "WHAT"]


def test_approval_scopes_take_the_widest_answer_and_a_human_over_ask_allow(run):
    answered(run, "1-1-1", {"kind": "dns", "name": "a.example"}, scope="once")
    answered(run, "1-1-2", {"kind": "dns", "name": "a.example"}, scope="run",
             reason=net.approvals_module().AUTO_REASON)
    answered(run, "1-1-3", {"kind": "dns", "name": "a.example"}, scope="run")
    answered(run, "1-1-4", {"kind": "connect", "destination": "192.0.2.9:443"}, scope="once")
    answered(run, "1-1-5", {"kind": "connect", "destination": "192.0.2.10:443"}, decision="deny")
    scopes = net.approval_scopes(run["record"])
    assert scopes == {("host", "a.example"): ("run", False), ("tcp", "192.0.2.9:443"): ("once", False)}


def test_a_question_closed_by_a_release_made_meanwhile_is_no_approval_of_the_run(run):
    """The broker closes a waiting question that a release covers ("released meanwhile", .done "released"): the
    release itself is what the run was given, the question's close no answer to keep (review 2026-12-20, F2: its reason
    was recorded as the start's own release, and only that skipped it)."""
    directory = run["dir"] / "approvals"
    directory.mkdir(exist_ok=True)
    (directory / "1-1-1.json").write_text(json.dumps({"id": "1-1-1", "kind": "connect",
                                                      "destination": "192.0.2.9:443"}))
    (directory / "1-1-1.done").write_text(json.dumps({"decision": "allow", "scope": "run", "released": True,
                                                      "reason": "released meanwhile: its address"}))
    answered(run, "1-1-2", {"kind": "connect", "destination": "192.0.2.10:443"}, scope="run")
    assert net.approval_scopes(run["record"]) == {("tcp", "192.0.2.10:443"): ("run", False)}


def test_record_server_keeps_what_was_attached_live_apart_from_the_starts_own(run):
    mcp = load("mcp")
    rewrite(run, mcp_servers=["github"])
    mcp.record_server(run["record"], "fetch")
    mcp.record_server(run["record"], "helper-qwen-1", helper="qwen")
    mcp.record_server(run["record"], "github")  # the start's own, again: not "added"
    data = json.loads((run["dir"] / "run.json").read_text())
    assert data["mcp_added"] == [{"name": "fetch", "helper": None}, {"name": "helper-qwen-1", "helper": "qwen"}]
    mcp.record_server(run["record"], "fetch", add=False)
    data = json.loads((run["dir"] / "run.json").read_text())
    assert data["mcp_added"] == [{"name": "helper-qwen-1", "helper": "qwen"}] and "fetch" not in data["mcp_servers"]


def test_limits_set_during_the_run_are_recorded(run):
    devices = load("devices")
    record = run["record"]
    devices.note_limits(record, memory="4g")
    devices.note_limits(record, pids="512")
    assert devices.limits_live(record) == {"memory": "4g", "pids": "512"}
    (run["dir"] / "limits-live.json").write_text(json.dumps({"memory": "4g --egress-all-allow"}))
    assert devices.limits_live(record) == {}  # never a value that is no limit


def test_keep_at_stop_is_a_default_the_launcher_checks(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    l = net.launcher()
    assert "keep_at_stop" in l.DEFAULTS_KEYS and l.KEEP_AT_STOP == ("ask", "save", "off")
    assert load("keep").SETTINGS == l.KEEP_AT_STOP
    assert l.keep_at_stop_default() == "ask"
    path = Path(tmp_path / "config" / "sandbox-ai")
    path.mkdir(parents=True)
    (path / "defaults.json").write_text(json.dumps({"version": 1, "keep_at_stop": "save"}))
    assert l.keep_at_stop_default() == "save"
    (path / "defaults.json").write_text(json.dumps({"version": 1, "keep_at_stop": "always"}))
    assert l.keep_at_stop_default() == "ask"
    defaults = load("defaults_cmd")
    assert defaults.main(["set", "keep_at_stop", "never"]) != 0
    assert defaults.main(["set", "keep_at_stop", "off"]) == 0
    assert json.loads((path / "defaults.json").read_text())["keep_at_stop"] == "off"


def test_sandbox_ai_stop_asks_first_and_keep_or_no_keep_decide(monkeypatch):
    """`sandbox-ai stop NAME`: the question (or the setting) before the stop; --keep and --no-keep decide unasked."""
    starts = load("starts")
    calls = []
    fake = type("Keep", (), {"at_stop": staticmethod(lambda name, decision=None, out=None, **k:
                                                        calls.append(("keep", name, decision)))})
    monkeypatch.setattr(starts, "keep_module", lambda: fake)
    monkeypatch.setattr(starts, "act", lambda command, name, out, **k: calls.append((command, name)) or 0)
    for words, decision in ((["stop", "web"], None), (["stop", "web", "--keep"], True),
                            (["stop", "web", "--no-keep"], False)):
        calls.clear()
        assert starts.main(words, out=lambda line: None) == 0
        assert calls == [("keep", "web", decision), ("stop", "web")]  # asked before it ends
    with pytest.raises(SystemExit):  # one of them
        starts.main(["stop", "web", "--keep", "--no-keep"], out=lambda line: None)


def test_stop_all_asks_for_each_start_before_it_ends(monkeypatch):
    starts = load("starts")
    calls = []
    fake = type("Keep", (), {"at_stop": staticmethod(lambda name, decision=None, out=None, **k:
                                                        calls.append(("keep", name, decision)))})
    monkeypatch.setattr(starts, "keep_module", lambda: fake)
    monkeypatch.setattr(starts, "entries", lambda *a, **k: [{"name": "a", "kind": "run", "state": "running"},
                                                             {"name": "b", "kind": "session", "state": "orphaned"}])
    monkeypatch.setattr(starts, "act", lambda command, name, out, **k: calls.append((command, name)) or 0)
    assert starts.stop_all(lambda line: None, yes=True, inside=False, keep=True) == 0
    # (an orphaned run's supervisor is gone: nothing to ask about it; each asked before the stops, which run side by
    # side)
    assert calls[0] == ("keep", "a", True) and sorted(calls[1:]) == [("stop", "a"), ("stop", "b")]


def test_net_stop_and_session_stop_ask_too(monkeypatch, tmp_path):
    calls = []
    fake = type("Keep", (), {"at_stop": staticmethod(lambda name, decision=None, out=None, **k:
                                                        calls.append(("keep", name)))})
    sessions = load("sessions")
    monkeypatch.setattr(sessions, "keep_module", lambda: fake)
    monkeypatch.setattr(sessions, "resolve", lambda name: "web")
    monkeypatch.setattr(sessions, "stop", lambda key: calls.append(("stop", key)) or 0)
    assert sessions.cli(["stop", "web"]) == 0
    assert calls == [("keep", "web"), ("stop", "web")]
    calls.clear()
    monkeypatch.setattr(net, "keep_module", lambda: fake)
    monkeypatch.setattr(net, "running", lambda: {"codex-1": {"run": "codex-1", "directory": str(tmp_path)}})
    monkeypatch.setattr(net, "choose", lambda runs, run, command=None: runs["codex-1"])
    monkeypatch.setattr(net, "stop", lambda record, wait, out: calls.append(("stop", record["run"])) or 0)
    monkeypatch.setenv("SANDBOX_AI_NO_DEPRECATION", "1")
    assert net.main(["stop", "codex-1"], out=lambda line: None) == 0
    assert calls == [("keep", "codex-1"), ("stop", "codex-1")]


def test_the_launchers_end_asks_once_and_only_where_no_stop_asked(keep, run):
    """An agent that ended by itself in a terminal start: the question at the launcher's end, from what the run
    directory keeps (its supervisor is gone); a `sandbox-ai stop` that asked already: not again."""
    assert net.main(["allow", "codex-1234abcd", "--allow-host", "pypi.org", "--allow-tcp", "192.0.2.7:8443"],
                    out=lambda line: None, resolver=fake_resolver) == 0
    answered(run, "1-1-9", {"kind": "connect", "destination": "192.0.2.9:443"}, scope="run")
    real = net.ask
    net.ask = lambda directory, request, **k: (_ for _ in ()).throw(ValueError("the sandbox has ended"))
    try:
        data = keep.listing("codex-1234abcd")
        items = by_id(data)
        assert items["host:pypi.org"]["ticked"] and items["address:192.0.2.7:8443"]["ticked"]
        # what an approval opened: listed from its question, not ticked (only the supervisor knew if it was revoked)
        assert items["address:192.0.2.9:443"]["offered"] and not items["address:192.0.2.9:443"]["ticked"]
        assert any("not read" in note for note in data["notes"])
        asked = []
        assert keep.at_end(run["dir"], out=lambda line: None, read=lambda q: asked.append(q) or "n", tty=False) is None
        assert asked == []  # not on a terminal: nothing
        keep.at_end(run["dir"], out=lambda line: None, read=lambda q: asked.append(q) or "y", tty=True)
        assert len(asked) == 1 and keep.has_pair(project(run)["options"], ["--allow-host", "pypi.org"])
        assert keep.at_end(run["dir"], read=lambda q: pytest.fail("asked twice"), tty=True) is None
    finally:
        net.ask = real


def test_end_to_end_through_the_command(run, tmp_path):
    """`./sandbox-ai keep RUN --json`, then `--yes --only ID`, as the app and the web interface run it (another
    process, the real dispatcher) against the fixture's supervisor."""
    import subprocess
    import sys
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    (run["dir"] / "limits-live.json").write_text(json.dumps({"pids": "512"}))
    env = {**os.environ, "SANDBOX_AI_PYTHON": sys.executable}
    listed = subprocess.run([str(ROOT / "sandbox-ai"), "keep", "codex-1234abcd", "--json"], capture_output=True,
                            text=True, env=env, timeout=120)
    assert listed.returncode == 0, listed.stderr
    data = json.loads(listed.stdout)
    assert {item["id"] for item in data["items"]} == {"device:/dev/ttyUSB0", "limit:pids 512"}
    saved = subprocess.run([str(ROOT / "sandbox-ai"), "keep", "codex-1234abcd", "--yes", "--json",
                            "--only=limit:pids 512"], capture_output=True, text=True, env=env, timeout=120)
    assert saved.returncode == 0, saved.stderr
    assert json.loads(saved.stdout)["saved"] == ["limit:pids 512"]
    assert project(run)["options"] == ["--pids", "512"]


# -- a team: one question for every member, the file named once, an item two members got listed once --

def fake_team(keep, monkeypatch, listings):
    """keep with a team of the members LISTINGS {agent: listing} (the lead first), each start "running"."""
    team = type("Team", (), {"load": staticmethod(lambda name: {"name": name, "lead": "claude",
                                                                "members": list(listings)}),
                             "session_of": staticmethod(lambda data, agent: f"{data['name']}-{agent}")})
    keep._modules["team"] = team
    monkeypatch.setattr(keep, "target", lambda session: ({"name": session}, {"directory": "/nonexistent",
                                                                             "member": session.split("-")[-1]}))
    monkeypatch.setattr(keep, "build", lambda entry, record: json.loads(json.dumps(listings[record["member"]])))
    saved = []
    monkeypatch.setattr(keep, "save", lambda name, only=None, every=False, out=print, data=None, record=None:
                        saved.append((name, only)) or {"start": name, "project": data["project"], "saved": ["x"],
                                                       "added": ["--x"], "new_file": False, "notes": []})
    return saved


def member_list(name, ids, ticked=True, can_save=True):
    return {"start": name, "project": "/srv/app/.sandbox-ai.json", "can_save": can_save,
            "why": None if can_save else "/srv/app/.sandbox-ai.json is for claude, this run is codex: nothing was kept",
            "setting": "ask", "notes": [], "new_file": False,
            "items": [{"id": i, "kind": i.split(":")[0], "value": i.split(":", 1)[1], "source": "net allow",
                       "scope": None, "option": ["--allow-host", i.split(":", 1)[1]], "ticked": ticked,
                       "offered": True, "why": None, "session": False} for i in ids]}


def test_a_teams_members_one_list_each_an_item_two_got_listed_once(keep, monkeypatch):
    fake_team(keep, monkeypatch, {"codex": member_list("web-codex", ["host:pypi.org", "host:b.example"]),
                                  "claude": member_list("web-claude", ["host:pypi.org", "mcp:fetch"])})
    found = keep.team_lists("web")
    assert [data["member"] for data, _ in found] == ["claude", "codex"]  # the lead first
    assert [i["id"] for i in found[0][0]["items"]] == ["host:pypi.org", "mcp:fetch"]
    assert [i["id"] for i in found[1][0]["items"]] == ["host:b.example"]  # pypi.org: under the lead only


def test_a_member_that_cannot_save_does_not_take_an_item_from_one_that_can(keep, monkeypatch):
    fake_team(keep, monkeypatch, {"claude": member_list("web-claude", ["host:pypi.org"], can_save=False),
                                  "codex": member_list("web-codex", ["host:pypi.org"])})
    found = keep.team_lists("web")
    assert [i["id"] for i in found[1][0]["items"]] == ["host:pypi.org"]


def test_a_team_stop_asks_once_naming_the_file_once(keep, monkeypatch):
    saved = fake_team(keep, monkeypatch, {"claude": member_list("web-claude", ["host:pypi.org"]),
                                          "codex": member_list("web-codex", ["host:b.example"])})
    asked, lines = [], []
    results = keep.at_team_stop("web", out=lines.append, read=lambda q: asked.append(q) or "y", tty=True)
    assert len(asked) == 1 and asked[0].count("/srv/app/.sandbox-ai.json") == 1
    assert saved == [("web-claude", None), ("web-codex", None)] and len(results) == 2
    saved.clear()
    assert keep.at_team_stop("web", read=lambda q: "n", tty=True, out=lambda line: None) == [] and saved == []
    lines.clear()
    assert keep.at_team_stop("web", out=lines.append, tty=False) == [] and saved == []
    assert "no terminal to ask: sandbox-ai team stop web --keep" in lines[0]
    assert keep.at_team_stop("web", decision=False, read=lambda q: pytest.fail("asked")) is None
    monkeypatch.setattr(keep, "setting", lambda: "save")
    keep.at_team_stop("web", out=lambda line: None, read=lambda q: pytest.fail("asked"), tty=True)
    assert saved == [("web-claude", None), ("web-codex", None)]


def test_a_team_member_that_cannot_save_says_why_and_the_others_are_asked(keep, monkeypatch):
    saved = fake_team(keep, monkeypatch, {"claude": member_list("web-claude", ["host:pypi.org"]),
                                          "codex": member_list("web-codex", ["host:b.example"], can_save=False)})
    lines = []
    keep.at_team_stop("web", out=lines.append, read=lambda q: "y", tty=True)
    assert saved == [("web-claude", None)] and any("is for claude" in line for line in lines)


def test_keep_team_lists_as_json(keep, monkeypatch):
    fake_team(keep, monkeypatch, {"claude": member_list("web-claude", ["host:pypi.org"])})
    lines = []
    assert keep.main(["web", "--team", "--json"], out=lines.append) == 0
    data = json.loads("\n".join(lines))
    assert data["team"] == "web" and data["members"][0]["member"] == "claude" and data["setting"] == "ask"
    assert keep.main(["web", "--team", "--yes"], out=lines.append) == 1


def test_team_stop_and_remove_member_ask_first_then_stop_members_with_no_keep(monkeypatch, tmp_path):
    team = load("team")
    asked = []
    fake = type("Keep", (), {
        "at_team_stop": staticmethod(lambda name, decision=None, out=None: asked.append(("team", name, decision))),
        "at_stop": staticmethod(lambda name, decision=None, out=None: asked.append(("member", name, decision)))})
    monkeypatch.setattr(team, "keep_module", lambda: fake)
    import subprocess
    ran = []
    run = lambda argv, **kw: ran.append(argv[3:]) or subprocess.CompletedProcess(argv, 0, "", "")  # noqa: E731
    data = {"name": "web", "lead": "claude", "members": ["claude", "codex"], "workspace": "/w"}
    assert team.stop("web", lambda line: None, run, {"claude": "running", "codex": "running"}, data, keep=True) == 0
    assert asked == [("team", "web", True)]
    assert ran[:2] == [["stop", "web-codex", "--no-keep"], ["stop", "web-claude", "--no-keep"]]
    asked.clear()
    team.stop("web", lambda line: None, run, {"claude": "stopped", "codex": "gone"}, data)
    assert asked == []  # nothing runs: nothing to ask
    parsed = []
    monkeypatch.setattr(team, "stop", lambda name, out, keep=None: parsed.append(keep) or 0)
    for words, decision in ((["stop", "web"], None), (["stop", "web", "--keep"], True),
                            (["stop", "web", "--no-keep"], False)):
        assert team.main(words, out=lambda line: None) == 0
    assert parsed == [None, True, False]


# -- a restart of a PAUSED session (2026-12-02): its supervisor cannot be asked, its approvals are read from the run ---

def test_a_paused_run_keeps_what_approvals_released_for_the_run(keep, run, tmp_path, monkeypatch):
    """The restart of a paused session cannot ask the supervisor (frozen with the sandbox; thawing it would let a
    sandbox a canary or the human paused run again). What the questions of the run were answered "allow" with is in
    the run's approvals/*.done, written by the supervisor - read from there: an approval "for the run" is ticked and
    carried over (before, only net allow items were: the approvals were lost at the restart). A run that ENDED keeps
    the careful reading (not ticked: only its supervisor knew whether it was taken back)."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert net.main(["allow", "codex-1234abcd", "--allow-tcp", "192.0.2.7:8443"], out=lambda line: None,
                    resolver=fake_resolver) == 0
    answered(run, "1-1-9", {"kind": "connect", "destination": "192.0.2.9:443"}, scope="run")
    answered(run, "1-1-8", {"kind": "connect", "destination": "192.0.2.8:443"}, scope="once")
    answered(run, "1-1-7", {"kind": "connect", "destination": "192.0.2.6:443"}, scope="run",
             reason=net.approvals_module().AUTO_REASON)
    (run["dir"] / "paused").touch()
    directory = keep.module("starts").module("sessions").session_dir("web")
    directory.mkdir(parents=True)
    entry = {"name": "web", "id": "web", "directory": str(directory), "run": run["record"]["run"], "state": "paused"}
    data = keep.build(entry, run["record"])
    items = by_id(data)
    assert items["address:192.0.2.9:443"]["ticked"] and items["address:192.0.2.9:443"]["scope"] == "run"
    assert not items["address:192.0.2.8:443"]["ticked"], "once: only that connection"
    assert not items["address:192.0.2.6:443"]["ticked"], "--ask allow: nobody released it"
    assert not any("approvals opened is not ticked" in note for note in data["notes"]), data["notes"]
    assert any("paused" in note for note in data["notes"]), "what only the supervisor knows is said not read"
    kept = {item["id"] for item in keep.carried_over(entry, run["record"], data)}
    assert kept == {"address:192.0.2.7:8443", "address:192.0.2.9:443"}
    # The same run ended (no marker, its supervisor gone): the careful reading stays.
    (run["dir"] / "paused").unlink()
    monkeypatch.setattr(net, "ask", lambda directory, request, **k: (_ for _ in ()).throw(ValueError("ended")))
    ended = by_id(keep.build(entry, run["record"]))
    assert ended["address:192.0.2.9:443"]["offered"] and not ended["address:192.0.2.9:443"]["ticked"]


def test_a_custom_dns_server_given_for_the_run_is_carried_over_as_real_dns_is(keep, run, tmp_path, monkeypatch):
    """--nameserver IP (net allow --nameserver, a resolver of your own for the run) is a network release as --dns is
    (the same kind "dns", the same `net allow`): it was dropped at the restart silently (not in RELEASED_OPTIONS). Kept
    now, its value checked as an IP address (the sandbox's /etc/resolv.conf gets it at the next start)."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert net.main(["allow", "codex-1234abcd", "--nameserver", "192.0.2.53"], out=lambda line: None,
                    resolver=fake_resolver) == 0
    directory = keep.module("starts").module("sessions").session_dir("web")
    directory.mkdir(parents=True)
    entry = {"name": "web", "id": "web", "directory": str(directory), "run": run["record"]["run"],
             "state": "running"}
    data = keep.build(entry, run["record"])
    assert by_id(data)["dns:192.0.2.53"]["option"] == ["--nameserver", "192.0.2.53"]
    assert [item["id"] for item in keep.carried_over(entry, run["record"], data)] == ["dns:192.0.2.53"]
    assert keep.remember_for_resume(entry, run["record"], data)
    assert [item["option"] for item in keep.read_released("web")] == [["--nameserver", "192.0.2.53"]]
    shown = []
    tokens = keep.again_at_resume("web", {"name": "web", "agent": "codex", "workspace": str(run["app"]),
                                          "options": []}, "web", choice=True, out=shown.append)
    assert tokens == ["--nameserver", "192.0.2.53"], shown
    assert net.launcher().parse_args(["codex", "--workspace", str(run["app"]), *tokens]).nameserver == ["192.0.2.53"]
    one = {"kind": "dns", "value": "2001:db8::53", "option": ["--nameserver", "2001:db8::53"], "source": "net allow"}
    assert keep.released_item(one)["id"] == "dns:2001:db8::53"
    # What is no IP address (or has a scope ID) is never handed to a start, however it got here.
    for value in ("999.1.1.1", "dns.example", "fe80::1%eth0", "192.0.2.53/24", "1.2.3.4,5.6.7.8"):
        assert keep.released_item({**one, "value": value, "option": ["--nameserver", value]}) is None, value
    assert keep.released_item({**one, "option": ["--nameserver", "2001:db8::54"]}) is None, "its value is its option's"
    # A value that starts with "-" would be read as an option where it is handed on (review 2026-12-02 r1-6).
    host = {"kind": "host", "value": "-x", "option": ["--allow-host", "-x"], "source": "net allow"}
    assert keep.released_item(host) is None
    assert keep.released_item({**host, "value": "api.example.org", "option": ["--allow-host", "api.example.org"]})
