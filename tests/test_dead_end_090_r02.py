"""Dead-end round R02 of the 0.2.90 gate (starting agents): a start refused for a combination of its own options - an
option that widens the security mode, one that needs the other backend, one that needs the connection proxy, a
Wayland display that is not there - or for a workspace it cannot make, offers the ways on as fixes of its plan
(fixes.py: chosen on a terminal, by --fix-only ID, by the app's and the web's question), never only "leave it out, or
choose ..." to retype. Through the real entry point (./sandbox-ai with live_fakes' Podman)."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

CLAUDE = "localhost/claude-sandbox:latest"


@pytest.fixture
def host(tmp_path):
    made = F.Host(tmp_path / "h")
    made.add_image(CLAUDE)
    return made


def going_on(done):
    """The command line a start went on as, after a way was chosen ("going on as: ...")."""
    return next(line for line in done.stderr.splitlines() if "going on as: " in line).split("going on as: ")[1]


def plan(host, *args, env=None):
    """The fix plan of `sandbox-ai claude ARGS --fix-plan`: {id: fix}, and what it said."""
    done = host.run("claude", *args, "--fix-plan", env=env)
    assert done.returncode == 0, done.stderr[-1500:]
    return {item["id"]: item for item in json.loads(done.stdout)["fixes"]}, done.stderr


# --- an option that widens the security mode -------------------------------------------------------------------------

def test_an_option_that_widens_the_mode_offers_the_laxer_mode_and_the_start_without_it(host):
    """--mode paranoid --gui: was "leave it out, or choose a laxer mode: --mode high" to retype - now two ways of one
    question: the start in the mode high, or without --gui; neither done by --fix (a choice is the human's)."""
    fixes, _ = plan(host, "--mode", "paranoid", "--gui")
    mode, without = fixes["option:mode-high"], fixes["option:without---gui"]
    assert mode["verdict"] == "offered" and mode["options"] == {"add": ["--mode", "high"], "remove": ["--mode"]}
    assert mode["choice"] == without["choice"] and mode["choice"]
    assert "paranoid" in mode["security"] and "high" in mode["security"]
    assert without["verdict"] == "offered" and without["options"]["flags"] == ["--gui"]
    assert "--gui widens the security mode paranoid" in mode["missing"]


def test_the_chosen_way_is_taken_and_the_start_goes_on(host):
    done = host.run("claude", "--mode", "paranoid", "--gui", "--fix-only", "option:mode-high")
    assert going_on(done).endswith(" --mode high") and "paranoid" not in going_on(done), done.stderr[-2000:]
    assert host.stopped_at() is not None, done.stderr[-2000:]  # (as far as its pod)
    done = host.run("claude", "--mode", "high", "--device", "/dev/null", "--fix-only", "option:without---device")
    assert "/dev/null" not in going_on(done) and "--mode high" in going_on(done), done.stderr[-2000:]


def test_without_a_terminal_the_refusal_names_both_ways(host):
    done = host.run("claude", "--mode", "paranoid", "--gui")
    assert done.returncode != 0 and host.stopped_at() is None
    assert "Start it one of these ways instead:" in done.stderr, done.stderr
    assert "sandbox-ai claude --gui --mode high" in done.stderr and "sandbox-ai claude --mode paranoid\n" in done.stderr


def test_an_option_of_the_project_file_is_left_out_there(host):
    """--gui from the project file: the start without it is the file's change (manual, naming the file); the mode's
    way is offered as before."""
    (host.workspace / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "claude",
                                                                 "options": ["--gui"]}))
    assert host.run("wizard", "trust", str(host.workspace / ".sandbox-ai.json"), "--yes").returncode == 0
    fixes, _ = plan(host, "--mode", "paranoid")
    assert fixes["option:mode-high"]["verdict"] == "offered"
    left = fixes["option:without---gui"]
    assert left["verdict"] == "manual" and ".sandbox-ai.json" in left["why"], left


# --- an option of the other backend --------------------------------------------------------------------------------

def test_an_option_of_podman_with_bubblewrap_offers_podman_or_the_start_without_it(host):
    for option in (["--allow-host-port", "3000"], ["--tmp-size", "1g"], ["--nested-containers"]):
        fixes, _ = plan(host, "--backend", "bwrap", *option)
        podman, without = fixes["option:backend-podman"], fixes[f"option:without-{option[0]}"]
        assert podman["options"] == {"add": ["--backend", "podman"], "remove": ["--backend"]}, option
        assert podman["choice"] == without["choice"], option
        assert without["options"].get("remove" if len(option) == 2 else "flags") == [option[0]], option


def test_runtime_of_bubblewrap_with_podman_offers_bubblewrap_or_the_start_without_it(host):
    fixes, _ = plan(host, "--runtime", "python")
    assert fixes["option:backend-bwrap"]["options"] == {"add": ["--backend", "bwrap"], "remove": ["--backend"]}
    assert fixes["option:without---runtime"]["options"]["remove"] == ["--runtime"]


# --- an option that needs the connection proxy ---------------------------------------------------------------------

@pytest.mark.parametrize("option", [["--budget", "5"], ["--allow-http", "api.github.com GET /x"],
                                    ["--api-key", "api.anthropic.com=k"]])
def test_an_option_of_the_proxy_with_no_proxy_offers_the_proxy_or_the_start_without_it(host, option):
    fixes, _ = plan(host, "--no-proxy", *option)
    proxy, without = fixes["option:without---no-proxy"], fixes[f"option:without-{option[0]}"]
    assert proxy["options"]["flags"] == ["--no-proxy"] and without["options"]["remove"] == [option[0]]
    assert proxy["choice"] == without["choice"]


# --- a display that is not there ------------------------------------------------------------------------------------

def test_wayland_without_a_wayland_session_offers_the_virtual_display(host):
    fixes, _ = plan(host, "--gui-wayland", env={"WAYLAND_DISPLAY": ""})
    gui = fixes["option:gui-virtual"]
    assert gui["verdict"] == "offered" and gui["options"]["add"] == ["--gui"]
    assert gui["options"]["flags"] == ["--gui-wayland"]
    done = host.run("claude", "--gui-wayland", "--fix-only", "option:gui-virtual", env={"WAYLAND_DISPLAY": ""})
    assert going_on(done).endswith(" --gui") and "--gui-wayland" not in going_on(done), done.stderr[-2000:]
    assert host.stopped_at() is not None, done.stderr[-2000:]


# --- a workspace that cannot be made -------------------------------------------------------------------------------

def test_a_workspace_only_root_can_make_is_offered_with_sudo(tmp_path, monkeypatch):
    """A folder below one that is not writable for you: made with sudo, yours (install -d -o YOU) - asked on a
    terminal (with_root), run in a terminal by the app and the web - not only "or create it first". Never where the
    file system is read-only (a Mac's sealed system volume): root could not make it either."""
    from test_agent_sandbox_contracts import s
    target = tmp_path / "root-owned" / "project"
    (tmp_path / "root-owned").mkdir()
    real = s.os.access
    monkeypatch.setattr(s.os, "access", lambda path, mode, **k: False if str(path).endswith("root-owned") else
                        real(path, mode, **k))
    with pytest.raises(ValueError, match="is not writable for you") as refused:
        s.check_workspace_creatable(target)
    made = refused.value.fixes[0]
    assert made["id"] == f"folder:{target}" and made["verdict"] == "manual"
    assert made["commands"][0][:3] == ["sudo", "install", "-d"] and made["commands"][0][-1] == str(target)
    assert "-o" in made["commands"][0] and "-g" in made["commands"][0]
    terminal = s.FIXES.with_root(refused.value.fixes, True)
    assert terminal[0]["verdict"] == "offered", "on a terminal: asked, then run there (sudo asks itself)"
    stat = s.os.statvfs(tmp_path)
    monkeypatch.setattr(s.os, "statvfs", lambda path: type("V", (), {"f_flag": stat.f_flag | s.os.ST_RDONLY})())
    with pytest.raises(ValueError) as refused:
        s.check_workspace_creatable(target)
    assert not getattr(refused.value, "fixes", None)


# --- a variable of the host that is not set; options that do not go together ------------------------------------

def test_a_host_variable_that_is_not_set_is_offered_as_a_secret_or_left_out(host):
    """--env TOKEN where this host's environment has none (the app, started from the desktop, lacks a shell's rc
    variables): it was "Host variable is not set" alone - now its value as a secret of yours (--secret-env, asked once
    next) or the start without it."""
    fixes, _ = plan(host, "--env", "R02_NOT_SET_TOKEN")
    secret = fixes["option:secret-env-R02_NOT_SET_TOKEN"]
    assert secret["verdict"] == "offered" and secret["options"] == {"add": ["--secret-env", "R02_NOT_SET_TOKEN"],
                                                                    "remove": ["--env"]}
    assert fixes["option:without---env"]["options"]["remove"] == ["--env"]
    done = host.run("claude", "--env", "R02_NOT_SET_TOKEN", "--fix-only", "option:secret-env-R02_NOT_SET_TOKEN")
    assert "--secret-env R02_NOT_SET_TOKEN" in going_on(done), done.stderr[-2000:]
    assert "sandbox-ai secrets set R02_NOT_SET_TOKEN" in done.stderr, "the secret is asked next (no terminal: named)"
    # a second --env: which one goes is yours to say
    fixes, _ = plan(host, "--env", "R02_NOT_SET_TOKEN", "--env", "PATH_R02_ALSO_NOT")
    assert fixes["option:secret-env-R02_NOT_SET_TOKEN"]["verdict"] == "manual"


def test_offline_beside_what_opens_network_offers_either(host):
    fixes, _ = plan(host, "--offline", "--allow-pypi", "-A", "example.org")
    assert fixes["option:without---offline"]["options"]["flags"] == ["--offline"]
    network = fixes["option:without---allow-host+--allow-pypi"]
    assert network["options"]["remove"] == ["--allow-host"] and network["options"]["flags"] == ["--allow-pypi"]


def test_a_probe_as_a_session_offers_either(host):
    fixes, _ = plan(host, "--probe", "--session", "s1")
    assert fixes["option:without---probe"]["options"]["flags"] == ["--probe"]
    assert fixes["option:without---session"]["options"]["remove"] == ["--session"]
