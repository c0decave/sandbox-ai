"""Dead-end round 29 (pass 3, area 10: images, services, bridges, LLM servers, limits, devices, displays, storage,
team) and the reds of work/0.2.90 it found first. Each through the command's own entry point where it can be."""
import importlib.util
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -- ARTEX's data to a host: older is its version's to say, never the words alone (weekly review B2) -----------------

AC = load("sandbox_ai_artex_carry_r29", "artex_carry.py")
REFUSED = (2, "", "sandbox-ai artex: error: argument action: invalid choice: 'receive' (choose from 'list')")


def carrier(older, answers):
    """A session module stand-in: one session with ARTEX data, a host whose sandbox-ai is OLDER (or as new), whose
    `artex data receive` answers ANSWERS in turn; what was offered is in .offered."""
    offered = []

    def update_there(s, host, message, command, fix=False, hooks=None):
        offered.append(host)
        return True
    parts = SimpleNamespace(update_there=update_there)
    s = SimpleNamespace(
        artex_volumes_of=lambda key: [{"volume": "sandbox-ai-svc-work_artex-0"}],
        launcher=lambda: SimpleNamespace(printable=str), display=lambda key, data: "work", load=lambda key: {},
        hosts=lambda: SimpleNamespace(too_old_there=lambda host, status, out, err: older and status == 2),
        session_state=lambda: SimpleNamespace(module=lambda name: parts), offered=offered)
    return s, lambda host, args, write, timeout=None, idle=None: answers.pop(0)


def test_artex_data_to_a_host_as_new_that_refuses_in_those_words_is_no_older_one():
    s, run_stream = carrier(False, [REFUSED])
    said = []
    assert AC.to_host(s, "work", "ct1", "work", run_stream, said.append, "copy") is False
    assert s.offered == [] and "is older" not in said[0] and "invalid choice" in said[0], said


def test_artex_data_to_an_older_host_offers_its_update_and_sends_it_again():
    s, run_stream = carrier(True, [REFUSED, (0, "", "")])
    said = []
    assert AC.to_host(s, "work", "ct1", "work", run_stream, said.append, "copy") is True
    assert s.offered == ["ct1"] and "went along" in said[0], said


def test_artex_data_to_an_older_host_whose_update_is_declined_says_it_is_older():
    s, run_stream = carrier(True, [REFUSED])
    s.session_state = lambda: SimpleNamespace(module=lambda name: SimpleNamespace(
        update_there=lambda *a, **k: (_ for _ in ()).throw(ValueError("declined"))))
    said = []
    assert AC.to_host(s, "work", "ct1", "work", run_stream, said.append, "copy") is False
    assert "is older and does not take it" in said[0], said


# -- images: the Packages of an image not built offer its build on the web (it said "is not built (IMAGE)") ----------

IM = load("sandbox_ai_images_r29", "images.py")
WEB = load("sandbox_ai_webui_r29", "webui.py")


def not_there(command, **kwargs):
    return SimpleNamespace(returncode=125, stdout="", stderr="Error: no such image")


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_the_packages_of_an_image_not_built_say_what_the_web_offers_as_build_it(agent, capsys):
    assert IM.main(["packages", agent, "--json"], out=lambda line: None, run=not_there) == 1
    said = capsys.readouterr().err
    assert WEB.failure_code(["images", "packages", agent, "--json"], 1, said, "ct1") == ("image-missing",
                                                                                     {"target": agent}), said


def test_a_build_on_a_base_image_not_built_says_what_the_web_offers_as_build_it():
    with pytest.raises(ValueError) as refused:
        IM.build_layers("claude", run=not_there, out=lambda line: None)
    assert WEB.failure_code(["images", "extend", "claude"], 1, str(refused.value), "ct1") == (
        "image-missing", {"target": "claude"}), refused.value
    assert refused.value.makes["command"] == ["sandbox-ai", "build", "claude"]


# -- service add NAME browser while its browser runs: no command that fails ----------------------------------------

SL = load("sandbox_ai_service_live_r29", "service_live.py")


def test_a_service_named_browser_beside_the_sandboxs_browser_names_no_command_that_fails(monkeypatch):
    real = SL.live()
    entry, record = {"name": "web", "id": "web", "kind": "session"}, {"browser": {"kind": "chromium"}, "services": []}
    monkeypatch.setattr(SL, "live", lambda: SimpleNamespace(
        target=lambda *a, **k: (entry, record, {"options": []}), Refused=real.Refused, printable=str,
        launcher=lambda: None))
    with pytest.raises(ValueError) as refused:
        SL.add("web", "browser")
    assert "service remove" not in str(refused.value) and "another name" in str(refused.value)
    assert not getattr(refused.value, "replace", None)


# -- team start of a team that runs, its lead without a terminal here: stopped and continued after one question ------

def test_a_team_that_runs_without_a_terminal_of_its_lead_is_stopped_and_continued_when_asked(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    team = load("sandbox_ai_team_r29", "team.py")
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    data = team.prepare("app", ["claude", "codex"], tmp_path, [], lambda line: None, taken=[])
    (team.teams_dir() / "app" / "board").mkdir(parents=True)
    team.write_record("app", data)
    states, calls, asked = {"claude": "running", "codex": "running"}, [], []

    def member(session):
        agent = session.rsplit("-", 1)[1]
        return {"name": session, "id": session, "agent": agent, "state": states[agent], "attachable": False,
                "seen": f"a session of {agent}", "login": True}
    monkeypatch.setattr(team, "member_seen", member)
    monkeypatch.setattr(team, "member_states", lambda data: dict(states))
    real = team.load_module
    terminal = SimpleNamespace(on_terminal=lambda: True,
                               answer=lambda question, read=None: asked.append(question) or "s")
    monkeypatch.setattr(team, "load_module", lambda name, file: terminal if file == "fixes.py" else real(name, file))
    monkeypatch.setattr(team, "keep_module", lambda: SimpleNamespace(at_team_stop=lambda *a, **k: None))
    monkeypatch.setattr(team, "talk_offered", lambda lead: None)

    def run(argv, **kwargs):
        calls.append(argv[3:])
        if argv[3:4] == ["stop"]:
            states[argv[4].rsplit("-", 1)[1]] = "stopped"
        return subprocess.CompletedProcess(argv, 0, "", "")
    assert team.start("app", ["claude", "codex"], tmp_path, [], lambda line: None, run, tty=lambda: True) == 0
    assert "[s] stop team app" in asked[0] and "[d] delete" not in asked[0], asked
    assert [c for c in calls if c[:1] in (["stop"], ["resume"])] == [
        ["stop", "app-codex", "--no-keep"], ["stop", "app-claude", "--no-keep"], ["stop", "team-app"],
        ["resume", "app-claude"], ["resume", "app-codex"]], calls


# -- --llm SERVER (behind its VPN profile) with another --vpn: the ways on, not "drop --vpn X" to retype --------------

def test_an_llm_servers_vpn_beside_another_vpn_offers_the_start_without_one_of_them(tmp_path, monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.chdir(tmp_path)
    launcher = load("sandbox_ai_launcher_r29", "agent_sandbox.py")
    llm = launcher.load_llm_module()
    assert llm.main(["add", "office", "--kind", "vllm", "--url", "https://llm.corp.example", "--vpn", "corp",
                     "--model", "m"], out=lambda line: None) == 0
    argv = ["claude", "--llm", "office", "--vpn", "home", "--workspace", str(tmp_path)]
    a = launcher.parse_args(argv)
    a.typed_tokens = argv  # (as launch_once records what was typed, before validate)
    with pytest.raises(launcher.FIXES.Missing) as refused:
        launcher.validate(a)
    ways = {item["id"]: item for item in refused.value.fixes}
    assert "drop --vpn home" in str(refused.value) and len(ways) == 2, ways
    assert all(item["verdict"] == "offered" and item["options"] for item in ways.values()), ways
    assert {tuple(item["options"]["remove"]) for item in ways.values()} == {("--vpn",), ("--llm",)}, ways


# -- --service NAME:image=REGISTRY-REFERENCE: pulled once after a question, then the start (it said the command) ------

SV = load("sandbox_ai_services_r29", "services.py")


def test_a_services_image_given_as_a_registry_reference_is_offered_its_pull_and_then_used():
    service = SV.parse_spec("db:image=postgres:16,port=5432")
    with pytest.raises(SV.fixes_module().Missing) as refused:
        SV.service_record("db:image=postgres:16,port=5432", service, {})
    (item,) = refused.value.fixes
    assert item["verdict"] == "offered" and item["commands"] == [["sandbox-ai", "images", "pull", "postgres:16",
                                                                  "--as", "postgres"]], item
    assert "UNCHECKED" in item["security"]
    pulled = {"kind": "pulled", "ref": "docker.io/library/postgres:16", "image": "docker.io/library/postgres@sha256:"
              + "a" * 64}
    assert SV.service_record("db:image=postgres:16", SV.parse_spec("db:image=postgres:16"),
                             {"postgres": pulled}) is pulled, "the same image, however its reference was written"
    other = {"kind": "pulled", "ref": "docker.io/library/postgres:15", "image": "x"}
    service = SV.parse_spec("db:image=postgres:16")
    with pytest.raises(SV.fixes_module().Missing) as refused:
        SV.service_record("db:image=postgres:16", service, {"postgres": other})
    assert refused.value.fixes[0]["commands"][0][-1] == "postgres-2", "never another image of that name"
    with pytest.raises(ValueError, match=r"image='Bad Name' is not the name of one of your images"):
        SV.parse_spec("web:image=Bad Name")


# -- --service with --podman-url or --backend bwrap: the start without one of them, not words to retype --------------

@pytest.mark.parametrize("other", [["--podman-url", "unix:///run/other.sock"], ["--backend", "bwrap"]])
def test_a_service_beside_an_engine_that_cannot_run_it_offers_the_start_without_one_of_them(other, tmp_path,
                                                                                            monkeypatch):
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name))
    launcher = load("sandbox_ai_launcher_services_r29", "agent_sandbox.py")
    argv = ["claude", "--service", "redis", *other, "--workspace", str(tmp_path)]
    a = launcher.parse_args(argv)
    a.typed_tokens = argv
    with pytest.raises(launcher.FIXES.Missing) as refused:
        launcher.check_services(a)
    removed = {tuple(item["options"]["remove"]) for item in refused.value.fixes if item["verdict"] == "offered"}
    assert removed == {("--service",), (other[0],)}, refused.value.fixes
