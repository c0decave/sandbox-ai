"""Review 2026-12-16 (harness x model source): the user defines the source of every agent in the app (the Model choice
beside the agent, an LLM server part, the API key lines of the agent part, a preset, "Login from"). Each such choice
must end up as the launcher's own options (--llm NAME[:MODEL], --api-key HOST=NAME, --secret-env, --env, --model) for
EVERY agent, and the app must not offer a choice an agent cannot use without saying so (an agent without a login of its
own takes no login from a session or copied from the host; the launcher refuses --model with --llm)."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, wizard_llm as WL  # noqa: E402
from sandbox_ai_app import presets as PR  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

AGENTS = B.AGENTS


@pytest.fixture
def sai(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "home").mkdir()
    (tmp_path / "work").mkdir()
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    return backend.SandboxAI()


def parsed(sai, agent, argv):
    """The launcher's own reading of ARGV for AGENT (its parser: a refusal is a SystemExit)."""
    return sai.launcher.parse_args([agent, "--no-config", *argv])


def texts(sai, board, level=None):
    return [p.text for p in B.problems(sai, board) if level in (None, p.level)]


def test_the_apps_agents_are_the_launchers_and_the_servers_agents(sai):
    launcher, llm = sai.launcher, sai.module("llm")
    assert set(launcher.AUTH_TARGETS) == set(AGENTS) == set(llm.AGENTS) == set(sai.agents)
    assert tuple(sai.no_login_agents()) == tuple(launcher.NO_LOGIN_AGENTS)
    assert not set(sai.login_agents()) & set(sai.no_login_agents())


@pytest.mark.parametrize("agent", AGENTS)
def test_an_llm_server_chosen_in_the_app_is_the_launchers_llm_option_without_a_model(sai, agent, tmp_path):
    board = B.from_argv(sai, agent, ["--workspace", str(tmp_path / "work"), "--model", "some-model"])
    assert board.first("agent").props["model"] == "some-model"
    WL.apply(board, WL.choice_of("gw:m1", only=True))
    argv = B.to_argv(sai, board)
    assert argv[argv.index("--llm") + 1] == "gw:m1" and "--model" not in argv, argv
    assert "--no-provider-defaults" in argv
    a = parsed(sai, agent, argv)
    assert a.llm == "gw:m1" and a.no_provider_defaults
    sai.launcher.check_model_effort(a)  # (the launcher refuses --model with --llm: it does not here)
    again = B.from_argv(sai, agent, argv)  # and back: the board of that command line holds the server again
    assert again.first("llm").props["--llm"] == "gw:m1" and WL.from_board(again)["model"] == "m1"


@pytest.mark.parametrize("agent", AGENTS)
def test_an_api_key_and_a_model_of_the_agent_part_are_the_launchers_options(sai, agent, tmp_path):
    argv = ["--workspace", str(tmp_path / "work"), "--api-key", "api.example.com=EXAMPLE_API_KEY", "--model", "m-1",
            "--secret-env", "OTHER_KEY", "--env", "OTHER_NAME"]
    board = B.from_argv(sai, agent, argv)
    again = B.to_argv(sai, board)
    for token in ("--api-key", "api.example.com=EXAMPLE_API_KEY", "--model", "m-1", "--secret-env", "OTHER_KEY",
                  "--env", "OTHER_NAME"):
        assert token in again, (token, again)
    a = parsed(sai, agent, again)
    assert a.api_key == ["api.example.com=EXAMPLE_API_KEY"] and a.model == "m-1"


@pytest.mark.parametrize("agent", AGENTS)
def test_a_model_and_an_llm_server_together_are_an_error_before_the_start(sai, agent, tmp_path):
    """The launcher refuses --model with --llm; a board of a command line, a project file or a typed model after the
    server was chosen says so itself (not only the dry run)."""
    board = B.from_argv(sai, agent, ["--workspace", str(tmp_path / "work"), "--llm", "gw:m1", "--model", "m-2"])
    found = texts(sai, board, "error")
    assert any("--model" in text and "--llm" in text for text in found), found
    clean = B.from_argv(sai, agent, ["--workspace", str(tmp_path / "work"), "--llm", "gw:m1"])
    assert not any("--model" in text for text in texts(sai, clean))


@pytest.mark.parametrize("agent", AGENTS)
def test_a_login_the_agent_cannot_take_is_said_on_the_board(sai, agent, tmp_path):
    """"Login from: a session" and a copied login are choices of the HOME part for every agent; the launcher refuses
    them for an agent that has no login of its own (OMP ...): the board says it first, in the launcher's words."""
    session = B.from_argv(sai, agent, ["--workspace", str(tmp_path / "work"), "--auth-from-session", "web"])
    said = [t for t in texts(sai, session, "error") if "takes from a session" in t]
    assert bool(said) == (agent not in sai.login_agents()), (agent, said)
    copied = B.from_argv(sai, agent, ["--workspace", str(tmp_path / "work"), "--copy-auth"])
    said = [t for t in texts(sai, copied, "error") if "no login of its own" in t]
    assert bool(said) == (agent in sai.no_login_agents()), (agent, said)
    assert not said or "--api-key" in said[0] and "--llm" in said[0], said  # (and the way out)


@pytest.mark.parametrize("agent", AGENTS)
def test_the_model_choice_greys_out_exactly_what_the_launchers_list_says_an_agent_cannot_use(sai, agent):
    llm = sai.module("llm")
    for kind in ("ollama", "openai", "lmstudio"):
        endpoint = {key: None for key in ("api_key_secret", "headers", "ca", "vpn", "model", "anthropic",
                                          "insecure_http", "checked")}
        endpoint.update(name="gw", kind=kind, url="http://gw.example.test:11434", models=["m1"])
        view = llm.public_view(endpoint)
        hint = WL.agent_hint(view, agent, sai)
        assert (hint == "") == (agent in view["agents"]), (kind, view["agents"], hint)


def sources(values):
    return [key for key in ("--llm", "--api-key", "--secret-env") if values.get(key)] + \
        [f"--env {name}" for name in values.get("--env", []) if str(name).endswith("_KEY")]


def test_every_builtin_preset_of_an_agent_without_a_login_brings_its_model_source(sai):
    """A preset for OMP, Goose, OpenHands ... is a start with nothing to log in to: it names the server or the key (the
    --llm placeholder the app fills from the Model choice, or --api-key), as sandbox-ai's own presets do; OpenCode 2's
    free OpenCode Zen models need none."""
    own = set(sai.no_login_agents()) - {"opencode2"}
    catalogue = PR.catalogue(sai, "local")
    seen, missing = 0, []
    for preset in catalogue.presets:
        if preset.source not in ("sandbox-ai", "app", "built-in"):
            continue
        for agent in {preset.agent, *preset.agents} & own:
            seen += 1
            board = PR.build(sai, preset, None, agent=agent)
            _agent, values, _args = B.values(board, sai)
            if not sources(values):
                missing.append(f"{preset.name or preset.id} for {agent}")
    assert seen >= 10, seen
    assert not missing, "\n".join(missing)


from test_session_logins_app import inspect_home, page  # noqa: E402,F401 - the Board page with a fake host's sessions


def test_the_login_from_choice_of_an_agent_without_a_login_says_so_and_offers_no_session(page, qapp):
    """OMP has no login sandbox-ai takes in: "Login from" keeps its automatic choice (nothing to copy), a session is
    not offered, and a line says where its model comes from instead."""
    from PySide6.QtWidgets import QLabel
    agent = page.board.first("agent") or page.board.add("agent")
    page.board.node(agent.id).props["agent"] = "omp"
    inspect_home(page, qapp)
    combo = page.login_combo
    assert not combo.model().item(combo.findData("session")).isEnabled()
    assert "has no login sandbox-ai takes from a session" in combo.model().item(combo.findData("session")).toolTip()
    labels = [label.text() for label in page.inspector_holder.findChildren(QLabel)]
    assert any("omp has no login of its own" in text and "--api-key" in text for text in labels), labels
    # an agent with a login keeps all its choices
    page.board.node(agent.id).props["agent"] = "claude"
    inspect_home(page, qapp)
    assert page.login_combo.model().item(page.login_combo.findData("session")).isEnabled()
    labels = [label.text() for label in page.inspector_holder.findChildren(QLabel)]
    assert not any("has no login of its own" in text for text in labels), labels
