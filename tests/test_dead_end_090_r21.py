"""Dead-end round R21 of the 0.2.90 gate (starting agents, third pass): a start refused for options that do not go
together - two logins, a login option of another agent, a static address without its network, a Podman option with
Bubblewrap, an --llm-* option without --llm, --nested-containers with another machine's Podman - offers the ways on
as fixes of its plan (fixes.py: chosen on a terminal, by --fix-only ID, by the app's and the web's question), never
only the refusal to retype. Through the real entry point (./sandbox-ai with live_fakes' Podman)."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402

CLAUDE = "localhost/claude-sandbox:latest"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def host(tmp_path):
    made = F.Host(tmp_path / "h")
    made.add_image(CLAUDE)
    return made


def plan(host, *args, agent="claude"):
    """The fix plan of `sandbox-ai AGENT ARGS --fix-plan`: {id: fix}."""
    done = host.run(agent, *args, "--fix-plan")
    assert done.returncode == 0, done.stderr[-1500:]
    return {item["id"]: item for item in json.loads(done.stdout)["fixes"]}


def going_on(done):
    return next(line for line in done.stderr.splitlines() if "going on as: " in line).split("going on as: ")[1]


def one_question(fixes, *ids):
    """The fixes IDS, each offered, all answers of one question."""
    chosen = [fixes[ident] for ident in ids]
    assert all(item["verdict"] == "offered" for item in chosen), chosen
    assert len({item["choice"] for item in chosen}) == 1 and chosen[0]["choice"], chosen
    return chosen


# --- the login of the start -------------------------------------------------------------------------------------------

def test_two_logins_offer_the_start_with_either_one(host):
    """Was "Choose one of --copy-auth, --auth-file, ... or --no-auth" and nothing else."""
    fixes = plan(host, "--copy-auth", "--no-auth")
    copy, none = one_question(fixes, "option:without---copy-auth", "option:without---no-auth")
    assert copy["options"]["flags"] == ["--copy-auth"] and none["options"]["flags"] == ["--no-auth"]
    (host.home / ".claude").mkdir(exist_ok=True)  # (a login to copy: --fix-only takes the one way named alone)
    (host.home / ".claude/.credentials.json").write_text("{}")
    done = host.run("claude", "--copy-auth", "--no-auth", "--fix-only", "option:without---copy-auth")
    words = going_on(done).split()
    assert "--copy-auth" not in words and "--no-auth" in words, done.stderr[-2000:]
    assert host.stopped_at() is not None, done.stderr[-2000:]  # (as far as its pod)


def test_a_login_option_of_another_agent_offers_the_start_without_it(host, tmp_path):
    """--import-codex-auth (OpenCode's), --local-config (OpenCode's), --auth-from-session for an agent sandbox-ai takes
    no session login of, --copy-auth for one without a login: each "only for ..." with the start without it."""
    auth = tmp_path / "auth.json"
    auth.write_text("{}")
    fixes = plan(host, "--import-codex-auth", str(auth))
    assert fixes["option:without---import-codex-auth"]["verdict"] == "offered"
    fixes = plan(host, "--local-config", str(auth))
    assert fixes["option:without---local-config"]["verdict"] == "offered"
    fixes = plan(host, "--auth-from-session", "lab", agent="vibe")
    assert fixes["option:without---auth-from-session"]["verdict"] == "offered"
    fixes = plan(host, "--copy-auth", agent="zcode")
    assert fixes["option:without---copy-auth"]["verdict"] == "offered"


def test_no_login_beside_a_copied_login_file_offers_either(host, tmp_path):
    source = tmp_path / "credentials.json"
    source.write_text("{}")
    fixes = plan(host, "--no-auth", "--copy", f"{source}:.claude/.credentials.json")
    one_question(fixes, "option:without---no-auth", "option:without---copy")


# --- the network: a static address, Podman's options with Bubblewrap --------------------------------------------------

def test_a_static_address_without_its_network_offers_the_start_without_it(host):
    """Was "Static IP requires --network": the network is yours to name (manual), the start without --ip offered."""
    fixes = plan(host, "--ip", "10.89.0.5")
    assert fixes["option:without---ip"]["verdict"] == "offered"
    named = fixes["option:with-network"]
    assert named["verdict"] == "manual" and "--network" in named["why"], named


def test_podman_options_with_bubblewrap_offer_podman(host):
    """Was "--network/--ip/--ip6/--podman-url apply only to Podman" (and "use the Podman backend" for --subnet6)."""
    fixes = plan(host, "--backend", "bwrap", "--network", "lab")
    podman = fixes["option:backend-podman"]
    assert podman["verdict"] == "offered" and podman["options"]["add"] == ["--backend", "podman"]
    assert fixes["option:without---network"]["verdict"] == "offered"
    fixes = plan(host, "--backend", "bwrap", "--subnet6", "fd20::/64")
    assert fixes["option:backend-podman"]["verdict"] == "offered"


def test_a_subnet_beside_a_network_offers_either(host):
    fixes = plan(host, "--subnet", "10.20.0.0/24", "--network", "lab")
    one_question(fixes, "option:without---subnet", "option:without---network")


# --- --llm-* without --llm ---------------------------------------------------------------------------------------------

def test_an_llm_option_without_llm_offers_its_servers_and_the_start_without_it(host):
    """Was "--llm-param sets a parameter of --llm's model; add --llm NAME[:MODEL]": each server added here is a way on
    (the start with --llm NAME), the start without the option the other."""
    added = subprocess.run([str(ROOT / "sandbox-ai"), "llm", "add", "lab", "--kind", "ollama", "--url",
                            "http://127.0.0.1:11434"], env=host.env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=120)
    assert added.returncode == 0, added.stderr
    fixes = plan(host, "--llm-param", "temperature=0.5")
    server, without = one_question(fixes, "option:llm-lab", "option:without---llm-param")
    assert server["options"]["add"] == ["--llm", "lab"]
    fixes = plan(host, "--llm-for", "codex=provider")
    assert fixes["option:without---llm-for"]["verdict"] == "offered" and "option:llm-lab" in fixes


def test_an_llm_option_without_any_server_offers_the_start_without_it(host):
    fixes = plan(host, "--use-case", "coding")
    assert fixes["option:without---use-case"]["verdict"] == "offered"
    assert not [ident for ident in fixes if ident.startswith("option:llm-")]


# --- --nested-containers with another machine's Podman -----------------------------------------------------------------

def test_nested_containers_with_a_remote_podman_offers_the_start_without_it(host):
    fixes = plan(host, "--nested-containers", "--podman-url", "ssh://u@host/run/user/1000/podman/podman.sock")
    assert fixes["option:without---nested-containers"]["verdict"] == "offered"


# --- the Claude setup token (--auth-setup-token) beside what is in its way ---------------------------------------------

def test_the_setup_token_beside_what_is_in_its_way_offers_either(host):
    """Each was "... drop one" (or "drop --no-proxy", "drop --no-inspect api.anthropic.com") to retype."""
    fixes = plan(host, "--auth-setup-token", "--no-proxy")
    one_question(fixes, "option:without---no-proxy", "option:without---auth-setup-token")
    fixes = plan(host, "--auth-setup-token", "--no-inspect", "api.anthropic.com")
    inspect, _ = one_question(fixes, "option:without---no-inspect", "option:without---auth-setup-token")
    assert inspect["options"]["remove"] == ["--no-inspect"]
    fixes = plan(host, "--auth-setup-token", "--secret-env", "ANTHROPIC_API_KEY")
    one_question(fixes, "option:without---secret-env", "option:without---auth-setup-token")
    fixes = plan(host, "--auth-setup-token", agent="codex")
    assert fixes["option:without---auth-setup-token"]["verdict"] == "offered"


# --- your defaults name what is not there (instructions, pentest_profile) ----------------------------------------------

def defaults_set(host, key, value):
    done = subprocess.run([str(ROOT / "sandbox-ai"), "defaults", "set", key, value], env=host.env, capture_output=True,
                          text=True, stdin=subprocess.DEVNULL, timeout=120)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("key", ["instructions", "pentest_profile"])
def test_a_default_that_names_nothing_is_taken_out_by_the_start(host, key):
    """Was "... your default KEY names it (sandbox-ai defaults unset KEY ...)" to type: now the fix of the plan, done
    by --fix-only (and asked on a terminal), and the start goes on without it."""
    defaults_set(host, key, "nonexistent")
    fixes = plan(host)
    item = fixes[f"defaults:{key}"]
    assert item["verdict"] == "offered" and item["commands"] == [["sandbox-ai", "defaults", "unset", key]], item
    done = host.run("claude", "--fix-only", f"defaults:{key}")
    assert host.stopped_at() is not None, done.stderr[-2000:]  # (as far as its pod)
    kept = json.loads((host.home / ".config/sandbox-ai/defaults.json").read_text())
    assert key not in kept


def test_instructions_that_name_nothing_offer_the_start_without_them(host):
    fixes = plan(host, "--instructions", "nonexistent")
    assert fixes["option:without---instructions"]["verdict"] == "offered"
