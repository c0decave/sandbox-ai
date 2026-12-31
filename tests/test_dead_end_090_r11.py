"""Dead-end round R11 of the 0.2.90 gate (starting agents, second pass): a start refused for something that is not there
or does not go with its other options - a device that is unplugged, a --kit-dir without the agent's folder, a built-in
kit that is not for this agent, a preset name that is not there, an option the agent has no switch for - offers the
ways on as fixes of its plan (fixes.py: chosen on a terminal, by --fix-only ID, by the app's and the web's question),
never only a line to retype. Through the real entry point (./sandbox-ai with live_fakes' Podman)."""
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


def plan(host, *args, agent="claude"):
    """The fix plan of `sandbox-ai AGENT ARGS --fix-plan`: {id: fix}, and what it said."""
    done = host.run(agent, *args, "--fix-plan")
    assert done.returncode == 0, done.stderr[-1500:]
    return {item["id"]: item for item in json.loads(done.stdout)["fixes"]}, done.stderr


# --- a device that is not there --------------------------------------------------------------------------------------

@pytest.mark.parametrize("device", ["/dev/sandbox-ai-r11-gone", "usb:1d6b:0bad"])
def test_a_device_that_is_not_there_offers_the_start_without_it(host, device):
    """--device NODE whose node is gone (unplugged), or usb:VENDOR:PRODUCT not plugged in: was a bare refusal (also of
    --fix-plan: no plan at all, the app and the web had nothing to offer) - now the start without it, a way of the plan."""
    fixes, _ = plan(host, "--device", device)
    without = fixes["option:without---device"]
    assert without["verdict"] == "offered" and without["options"]["remove"] == ["--device"], without
    assert device in without["missing"]
    done = host.run("claude", "--device", device, "--fix-only", "option:without---device")
    assert device not in going_on(done), done.stderr[-2000:]
    assert host.stopped_at() is not None, done.stderr[-2000:]  # (as far as its pod)


def test_a_device_of_two_names_which_one_and_stays_yours(host):
    """Two --device, one of them gone: the start without --device would drop both - so it is said (manual), not done."""
    fixes, _ = plan(host, "--device", "/dev/sandbox-ai-r11-gone", "--device", "/dev/zero")
    assert fixes["option:without---device"]["verdict"] == "manual"


# --- --kit-dir, --kit --------------------------------------------------------------------------------------------------

def test_a_kit_dir_without_the_agents_folder_offers_it_made_or_the_start_without_it(host, tmp_path):
    kits = tmp_path / "mykits"
    (kits / "codex").mkdir(parents=True)  # (a folder of kits for another agent)
    fixes, _ = plan(host, "--kit-dir", str(kits))
    made = fixes[f"folder:{kits / 'claude'}"]
    assert made["verdict"] == "offered" and made["commands"] == [["sandbox-ai", "folder", "create", "--",
                                                                  str(kits / "claude")]]
    without = fixes["option:without---kit-dir"]
    assert without["verdict"] == "offered" and made["choice"] == without["choice"] and made["choice"]
    done = host.run("claude", "--kit-dir", str(kits), "--fix-only", f"folder:{kits / 'claude'}")
    assert (kits / "claude").is_dir(), done.stderr[-2000:]
    assert host.stopped_at() is not None, done.stderr[-2000:]


def test_a_built_in_kit_of_other_agents_offers_the_start_without_it(host):
    """--kit NAME of sandbox-ai's own kits that is not for this agent: was a bare refusal naming the agents it is for."""
    builtin = Path(__file__).resolve().parents[1] / "sandbox" / "builtin" / "kits"
    name = next((kit.name for kit in sorted(builtin.iterdir()) if kit.is_dir() and not (kit / "pi").is_dir()
                 and any((kit / agent).is_dir() for agent in ("claude", "codex"))), None)
    if name is None:
        pytest.skip("every built-in kit is for pi too")
    fixes, _ = plan(host, "--kit", name, agent="pi")
    without = fixes["option:without---kit"]
    assert without["verdict"] == "offered" and name in without["missing"], without


# --- a preset that is not there ----------------------------------------------------------------------------------------

def test_a_preset_that_is_not_there_names_the_ones_that_are(host):
    """--preset with a typo: was "no preset 'x'; see: sandbox-ai presets list" (a command to run elsewhere) - now the
    names that come close are said in the refusal itself."""
    done = host.run("claude", "--preset", "pentest-lba", "--dry-run")
    assert done.returncode != 0
    assert "see: sandbox-ai presets list" not in done.stderr, done.stderr
    assert "pentest-lab" in done.stderr, done.stderr


# --- an option the agent has no switch for ----------------------------------------------------------------------------

def test_show_thinking_for_an_agent_without_it_offers_the_start_without_it(host):
    fixes, _ = plan(host, "--show-thinking", "on", agent="qwen")
    without = fixes["option:without---show-thinking"]
    assert without["verdict"] == "offered" and without["options"]["remove"] == ["--show-thinking"], without


def test_effort_for_an_agent_that_sets_it_per_model_offers_the_start_without_it(host):
    fixes, _ = plan(host, "--effort", "high", agent="opencode")
    assert fixes["option:without---effort"]["verdict"] == "offered"


def test_identity_with_git_identity_offers_one_of_them(host):
    assert host.run("identities", "add", "--name", "A B", "--email", "a@example.org", "--", "work").returncode == 0
    fixes, _ = plan(host, "--identity", "work", "--git-identity")
    one, other = fixes["option:without---git-identity"], fixes["option:without---identity"]
    assert one["verdict"] == other["verdict"] == "offered" and one["choice"] == other["choice"]
    assert one["options"]["flags"] == ["--git-identity"] and other["options"]["remove"] == ["--identity"]


def test_session_with_name_offers_the_start_without_name(host):
    fixes, _ = plan(host, "--session", "s1", "--name", "other")
    assert fixes["option:without---name"]["verdict"] == "offered"


# --- a login that failed after the yes ----------------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["again", "declined", "always"])
def test_a_login_that_failed_is_offered_again_and_never_stops_the_start(case, monkeypatch, capsys):
    """An expired login, "log in now?" answered yes, and the login failed: was "Login failed; try again with: sandbox-ai
    login X" and the start refused - now asked again right here, and declined (or failed three times) the start goes on:
    the agent asks for its login itself (it was never a reason to stop)."""
    from test_agent_sandbox_contracts import s
    a = s.parse_args(["claude"])
    tries, asked = [], []
    statuses = {"again": [1, 0], "declined": [1], "always": [1, 1, 1]}[case]
    monkeypatch.setattr(s, "login_problem", lambda a: ("host", "expired"))
    monkeypatch.setattr(s, "interactive_args", lambda agent, args: True)
    monkeypatch.setattr(s.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(s.sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda text: "y")
    monkeypatch.setattr(s, "load_login_module", lambda: type("L", (), {
        "login": staticmethod(lambda agent, options: tries.append(agent) or statuses[len(tries) - 1])}))
    monkeypatch.setattr(s.FIXES, "step_asked", lambda what, command, **k: asked.append(what) or case != "declined")
    s.check_login(a)  # (never a refusal)
    assert tries == ["claude"] * len(statuses)
    assert len(asked) == {"again": 1, "declined": 1, "always": 2}[case]
    said = capsys.readouterr().err
    assert ("asks for its login itself" in said) == (case != "again"), said


# --- Tor Browser without a Tor profile ----------------------------------------------------------------------------------

def test_tor_browser_without_a_tor_profile_offers_one_made_and_used(host):
    """--browser torbrowser without --vpn of a Tor profile: was "needs a Tor profile as --vpn (sandbox-ai vpn add NAME
    --tor, then --vpn NAME)" - two commands to type and the start again. Now: a Tor profile made and the start with it,
    or the start without the browser; one of them chosen (never by --fix)."""
    fixes, _ = plan(host, "--browser", "torbrowser")
    made, without = fixes["vpn:tor"], fixes["option:without---browser"]
    assert made["verdict"] == "offered" and made["commands"] == [["sandbox-ai", "vpn", "add", "tor", "--tor"]]
    assert made["options"]["add"] == ["--vpn", "tor"] and made["choice"] == without["choice"] and made["choice"]
    assert without["verdict"] == "offered"


def test_tor_browser_takes_a_tor_profile_that_is_there(host):
    assert host.run("vpn", "add", "onion", "--tor").returncode == 0
    fixes, _ = plan(host, "--browser", "torbrowser")
    use = fixes["option:vpn-onion"]
    assert use["verdict"] == "offered" and use["options"] == {"add": ["--vpn", "onion"], "remove": ["--vpn"]}
    assert "vpn:tor" not in fixes


def test_the_tor_profile_made_is_the_starts_vpn_then(host):
    host.add_image("localhost/sandbox-ai-torbrowser:latest")
    done = host.run("claude", "--browser", "torbrowser", "--fix-only", "vpn:tor")
    assert going_on(done).endswith("--vpn tor"), done.stderr[-2000:]
    assert host.run("vpn", "show", "tor").returncode == 0


def test_tor_browser_with_cairn_offers_the_start_without_the_browser(host):
    host.add_image("localhost/sandbox-ai-torbrowser:latest")
    assert host.run("vpn", "add", "onion", "--tor").returncode == 0
    fixes, _ = plan(host, "--browser", "torbrowser", "--vpn", "onion", "--cairn")
    assert fixes["option:without---browser"]["verdict"] == "offered", fixes


def test_tor_browser_on_a_mac_offers_chromium_or_none():
    """macOS (on_machine): no Tor start there opens its SocksPort - the start with Chromium, or without a browser."""
    from test_agent_sandbox_contracts import s
    import importlib.util
    spec = importlib.util.spec_from_file_location("browser_r11", Path(s.__file__).with_name("browser.py"))
    browser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(browser)
    a = s.parse_args(["claude", "--browser", "torbrowser", "--vpn", "onion"])
    a.typed_tokens = ["claude", "--browser", "torbrowser", "--vpn", "onion"]
    a.vpn_profile = {"type": "tor"}
    l = s.launcher_namespace()
    l.on_machine = lambda a: True
    with pytest.raises(ValueError, match="macOS") as caught:
        browser.check_tor_browser(a, l, "human")
    ways = {item["id"]: item for item in caught.value.fixes}
    assert ways["option:browser-chromium"]["options"] == {"add": ["--browser", "chromium"], "remove": ["--browser"]}
    assert ways["option:without---browser"]["verdict"] == "offered"


@pytest.mark.parametrize("option", ["--with", "--helper"])
def test_another_agent_in_an_offline_run_offers_the_start_online_or_without_it(host, option):
    """--with/--helper AGENT with --offline: was "Start without --offline" to retype - now the ways of the plan."""
    fixes, _ = plan(host, option, "codex", "--offline")
    assert fixes["option:without---offline"]["verdict"] == "offered"
    assert fixes[f"option:without-{option}"]["verdict"] == "offered"
    assert fixes["option:without---offline"]["choice"] == fixes[f"option:without-{option}"]["choice"]


def test_a_tmp_size_above_the_memory_limit_offers_more_memory_or_the_default(host):
    """--tmp-size above half the memory limit: was "raise --memory as well (twice the size)" to retype."""
    fixes, _ = plan(host, "--tmp-size", "6g", "--memory", "8g")
    more = fixes["option:memory-12g"]
    assert more["verdict"] == "offered" and more["options"] == {"add": ["--memory", "12g"], "remove": ["--memory"]}
    assert fixes["option:without---tmp-size"]["verdict"] == "offered"
    done = host.run("claude", "--tmp-size", "6g", "--memory", "8g", "--fix-only", "option:memory-12g")
    assert going_on(done).endswith(" --memory 12g") and "8g" not in going_on(done), done.stderr[-2000:]


def test_an_own_image_that_is_not_here_offers_the_agents_own_image(host):
    """--image localhost/mine:1 that Podman does not have: was "an image of your own: build it as you made it" and
    nothing else - now the start with the agent's own image is the other answer of that question."""
    fixes, _ = plan(host, "--image", "localhost/mine:1")
    own, without = fixes["image:localhost/mine:1"], fixes["option:without---image"]
    assert own["verdict"] == "manual" and without["verdict"] == "offered" and own["choice"] == without["choice"]
    done = host.run("claude", "--image", "localhost/mine:1", "--fix-only", "option:without---image")
    assert "localhost/mine" not in going_on(done), done.stderr[-2000:]


def test_tor_browser_with_a_tor_profile_is_not_refused_by_the_look_ahead(host):
    """A start refused for something else (its image) looks ahead at Tor Browser too: with --vpn of a Tor profile it
    lacks nothing there (the look-ahead read no profile and offered a Tor profile it had; seen live on the Mac)."""
    assert host.run("vpn", "add", "onion", "--tor").returncode == 0
    fixes, _ = plan(host, "--browser", "torbrowser", "--vpn", "onion")
    assert not [ident for ident in fixes if ident in ("option:vpn-onion", "option:without---browser", "vpn:tor")], \
        fixes

