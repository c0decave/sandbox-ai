"""Review of the last 24 hours, part 3 (docs/reviews/release-2026-11-28/review-3-agents-texts.md): several agents after
the fixes of 0.2.41 and 0.2.44 - what a member takes from its lead, what `agents list` offers against what the add
then does - and the version gates of the web interface.

A finding fixed here is a plain test; one reported is marked xfail(strict=True, reason="review24 N: ...").
"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_agents_live import al, attached, m, running, s, sandbox, team  # noqa: E402,F401  (fixtures, modules)
from docs_text import guide_files  # noqa: E402
from test_multi_agent_matrix import lead_isolated  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]


def member_of(running, monkeypatch, start_options, options=("--backend", "podman")):  # noqa: F811
    """The launcher's options of codex added to the team made of the running start "web" (Claude Code), whose run
    recorded START_OPTIONS (run.json start_options, as recorded_options writes them)."""
    running.make(options=options, record={"start_options": list(start_options)})
    attached(monkeypatch)
    team.from_session("web", out=lambda line: None)
    started = []
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    team.add_member("web", "codex", out=lambda line: None,
                    run=lambda argv, **kw: started.append(argv) or subprocess.CompletedProcess(argv, 0, "", ""))
    argv = started[-1]
    return argv[:argv.index("--")]


# --- review24 1: the lead's host variables (--env NAME) are the lead's own ------------------------------------------

def test_a_member_does_not_get_the_host_variables_given_to_its_lead(lead_isolated, running, monkeypatch):  # noqa: F811
    """--env NAME hands the lead a variable of the host's environment (an API key, a token: "values never printed";
    a session import asks about it as a secret, session_state.SECRET_OPTIONS). A member is another agent, often of
    another provider: it gets none of them unasked (team.NOT_CARRIED: the lead's logins and secrets)."""
    recorded = s.recorded_options(["claude", "--backend", "podman", "--env", "ANTHROPIC_API_KEY", "--hide", ".env"])
    argv = member_of(running, monkeypatch, recorded)
    assert "--env" not in argv and "ANTHROPIC_API_KEY" not in argv, argv
    assert "--hide" in argv, "what narrows is still carried"


# --- review24 2: a lead's --mcp-env with a value -------------------------------------------------------------------

def test_a_member_of_a_lead_with_a_servers_variable_can_start(lead_isolated, running, monkeypatch):  # noqa: F811
    """run.json keeps --mcp-env SERVER:VAR=VALUE without its value (SERVER:VAR); carried so, it is a value the
    member's start refuses ("give its value (VAR=VALUE) or the secret it comes from"): the member never started, for
    an option the human did not give it."""
    recorded = s.recorded_options(["claude", "--backend", "podman", "--mcp-env", "whatweb:ALLOW_PRIVATE_TARGETS=1",
                                   "--mcp-env", "whatweb:TOKEN@WHATWEB_TOKEN"])
    assert recorded[-4:] == ["--mcp-env", "whatweb:ALLOW_PRIVATE_TARGETS", "--mcp-env", "whatweb:TOKEN@WHATWEB_TOKEN"]
    argv = member_of(running, monkeypatch, recorded)
    values = [argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "--mcp-env"]
    for value in values:
        m.parse_start_env(value)  # (what the member's start checks: a ValueError is its refusal)
    assert "whatweb:TOKEN@WHATWEB_TOKEN" in values, "a secret's name is the same for the member: carried"


# --- review24 3: agents list offers a companion "with a restart" that the restart refuses --------------------------

@pytest.fixture
def lmstudio(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")
    llm = s.load_llm_module()
    lines = []
    assert llm.main(["add", "mac", "--kind", "lmstudio", "--url", "http://192.168.1.20:1234", "--model",
                     "qwen/qwen3-coder"], out=lines.append) == 0, lines
    return "mac"


def test_a_companion_offered_with_a_restart_is_one_the_restart_takes(lead_isolated, running, lmstudio):  # noqa: F811
    """A running OpenCode on its own model server whose image lacks Codex: the live add says "only a new start gives
    it" (code restart: agents list lists it under "only with a restart", `agents add --restart` runs the restart,
    its dry run says would: restart). But a start with --with codex in a run with --llm is refused (Codex's model is
    an option of its own command, which a call from the lead's shell lacks: as a helper instead) - the list offered
    what the add then refuses."""
    running.make(agent="opencode", options=("--backend", "podman", "--llm", lmstudio),
                 record={"agent": "opencode", "image_agents": ["opencode"], "llm": f"{lmstudio}:qwen/qwen3-coder"})
    # (what the restart would run: the start with --with codex, refused)
    a = s.parse_args(["opencode", "--backend", "podman", "--llm", lmstudio, "--with", "codex"])
    a.workspaces = [str(running.folder)]
    with pytest.raises(ValueError, match="as a helper"):
        s.check_companions(a)
    with pytest.raises(al.Refused) as refused:
        al.companion_plan("web", "codex")
    assert refused.value.code != "restart", str(refused.value)
    assert "--helper" in str(refused.value)
    dry = None
    try:
        dry = al.add_companion("web", "codex", dry_run=True, out=lambda line: None)
    except al.Refused:
        pass
    assert dry is None or dry.get("would") != "restart", dry
    listed = al.list_agents("web")
    assert "codex" not in listed["can"]["companion_restart"], listed["can"]
    assert "codex" in listed["can"]["why"]


# --- review24 4: the web's gate for sandbox-ai why names the release it shipped in -----------------------------------

def test_the_webs_gate_for_why_names_the_release_why_came_with():
    """`sandbox-ai why NAME` came with 0.2.34 (sandbox/main.py's "why" and why.py are in the commit "Release 0.2.34";
    0.2.38 brought --hosts, which the web does not call): a host of 0.2.34 or 0.2.35 answers the web's Why…, and the
    web must not tell its user to update to 0.2.36 for it."""
    webui = load("webui_review24", "webui.py")
    assert webui.WHY_SINCE == (0, 2, 34)
    gate = [entry for entry in webui.NEWER if entry[2](["why", "web"])]
    assert gate and gate[0][0] == (0, 2, 34)


def load(name, file):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- the R2 cell of the matrix: what its xfail says is no longer so ---------------------------------------------------

def test_a_member_gets_its_leads_way_past_tor_to_the_known_model_server(lead_isolated, running, monkeypatch,  # noqa: F811
                                                                         lmstudio):
    """test_multi_agent_matrix's R2 cell ("the member lacks the lead's bypass") stays xfail only because its host knows
    no server "macbook": with the server known, the member takes exactly the bypass to it, and no other."""
    recorded = s.recorded_options(["claude", "--backend", "podman", "--llm", lmstudio, "--vpn-bypass-tcp",
                                   "192.168.1.20:1234", "--vpn-bypass-tcp", "192.168.1.30:22"])
    argv = member_of(running, monkeypatch, recorded)
    bypasses = [argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "--vpn-bypass-tcp"]
    assert bypasses == ["192.168.1.20:1234"], argv


# --- review24 5: a member's own model on the lead's LM Studio is asked about first ------------------------------------

def lm_studio_team(running, monkeypatch, lmstudio):  # noqa: F811
    running.make(options=("--backend", "podman"), record={"start_options": ["--backend", "podman", "--llm",
                                                                            f"{lmstudio}:qwen/qwen3-coder"]})
    attached(monkeypatch)
    team.from_session("web", out=lambda line: None)
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])


QUESTION = ("Codex would use google/gemma-3 on mac (LM Studio), which holds qwen/qwen3-coder for claude: LM Studio "
            "unloads qwen/qwen3-coder when google/gemma-3 loads")


@pytest.mark.parametrize("answer", [True, False], ids=["yes", "no"])
def test_a_members_own_model_on_the_leads_lm_studio_is_asked_about(lead_isolated, running, monkeypatch,  # noqa: F811
                                                                   lmstudio, answer):
    """0.2.41's note: "On a server that holds one model (LM Studio) another model is asked about first; nothing is
    loaded or unloaded silently". A member with a model of its own on the lead's LM Studio (team add-member --llm
    mac:OTHER) is asked as a helper and a companion are (other_agent_llm's words), on a terminal."""
    lm_studio_team(running, monkeypatch, lmstudio)
    said, asked, started = [], [], []
    run = lambda argv, **kw: started.append(argv) or subprocess.CompletedProcess(argv, 0, "", "")  # noqa: E731
    call = lambda: team.add_member("web", "codex", own={"--llm": f"{lmstudio}:google/gemma-3"}, out=said.append,  # noqa
                                   ask=lambda text: asked.append(text) or answer, tty=lambda: True, run=run)
    if answer:
        call()
        assert started and any(QUESTION in text for text in asked), asked
        assert any("you chose it" in line for line in said), said
    else:
        with pytest.raises(ValueError, match="cancelled"):
            call()
        assert not started and any(QUESTION in text for text in asked)


def test_without_a_terminal_a_members_other_model_waits_for_yes(lead_isolated, running, monkeypatch,  # noqa: F811
                                                                 lmstudio):
    lm_studio_team(running, monkeypatch, lmstudio)
    started, said = [], []
    run = lambda argv, **kw: started.append(argv) or subprocess.CompletedProcess(argv, 0, "", "")  # noqa: E731
    with pytest.raises(ValueError) as refused:
        team.add_member("web", "codex", own={"--llm": f"{lmstudio}:google/gemma-3"}, out=said.append,
                        tty=lambda: False, run=run)
    assert QUESTION in str(refused.value) and "--yes" in str(refused.value) and not started
    team.add_member("web", "codex", own={"--llm": f"{lmstudio}:google/gemma-3"}, out=said.append, tty=lambda: False,
                    run=run, yes=True)
    assert started and any(QUESTION in line and "(--yes)" in line for line in said), said
    # The CLI: --yes is an option of add-member.
    assert "--yes" in subprocess.run([str(ROOT / "sandbox-ai"), "team", "add-member", "--help"], capture_output=True,
                                     text=True, timeout=120).stdout


def test_a_members_dry_run_says_the_question_and_asks_nothing(lead_isolated, running, monkeypatch,  # noqa: F811
                                                              lmstudio):
    lm_studio_team(running, monkeypatch, lmstudio)
    said, asked = [], []
    result = team.add_member("web", "codex", own={"--llm": f"{lmstudio}:google/gemma-3"}, out=said.append,
                             ask=lambda text: asked.append(text) or True, tty=lambda: True, dry_run=True,
                             run=lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "", ""))
    assert asked == [] and result["dry_run"]
    assert any(QUESTION in line and "--yes" in line for line in said), said
    assert result["asks"] == [{"text": result["asks"][0]["text"], "yes": "--yes"}] and QUESTION in result["asks"][0]["text"]


# --- review24 6: what a member "takes from its lead" is what it gets -------------------------------------------------

def test_what_a_member_is_said_to_take_from_its_lead_is_what_it_gets(lead_isolated, running, monkeypatch,  # noqa: F811
                                                                     lmstudio):
    """A member with its own --llm (team add-member --llm) is not on the lead's server: "takes from its lead web:
    ... --llm mac:qwen/qwen3-coder" said the opposite of its start (its own --llm in the team's place)."""
    running.make(options=("--backend", "podman"), record={"start_options": ["--backend", "podman", "--hide", ".env",
                                                                            "--llm", f"{lmstudio}:qwen/qwen3-coder"]})
    attached(monkeypatch)
    team.from_session("web", out=lambda line: None)
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    said, started = [], []
    result = team.add_member("web", "codex", own={"--llm": f"{lmstudio}:google/gemma-3"}, out=said.append, yes=True,
                             run=lambda argv, **kw: started.append(argv) or subprocess.CompletedProcess(argv, 0, "", ""))
    argv = started[-1][:started[-1].index("--")]
    assert [argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "--llm"] == [f"{lmstudio}:google/gemma-3"]
    assert "qwen/qwen3-coder" not in result["inherited_text"] and "--llm" not in result["inherited"], result
    assert "--hide .env" in result["inherited_text"], "what it takes is still said"
    assert result["where"] == f"local: {lmstudio}:google/gemma-3"


# --- review24 7: Polish "run" is przebieg (docs/design/i18n-glossary.md) in the texts of agents on the run's server ---

RUN_TEXTS = ("On the run's LLM server",
             "{agent} would use its own provider: what it reads of this workspace and what you tell it goes to that "
             "provider, although this run uses the local LLM server {server}.",
             "{agent} works in a sandbox of its own on the same /work, on the run's LLM server {server} with {model}: "
             "no login, no provider's host.")


def test_the_polish_run_is_przebieg_in_the_texts_of_another_agent_on_the_runs_server():
    """The glossary: run = przebieg, start = uruchomienie. The new texts of 0.2.41 said "tego uruchomienia" (this
    start's) for the run's LLM server - in the dialog whose other lines say przebieg ("dla niego przebieg może
    sięgać")."""
    sys.path.insert(0, str(ROOT / "projects" / "sandbox-ai-app"))
    from sandbox_ai_app.lang import pl
    table = {key: value for name in dir(pl) if isinstance(getattr(pl, name), dict)
             for key, value in getattr(pl, name).items()}
    web = (ROOT / "sandbox" / "web" / "lang" / "pl.js").read_text(encoding="utf-8")
    for key in RUN_TEXTS:
        texts = [table[key]] + [json.loads(line.strip()[len(json.dumps(key)) + 1:].strip().rstrip(","))
                                for line in web.splitlines() if line.strip().startswith(json.dumps(key) + ":")]
        for text in texts:
            assert "przebieg" in text and "uruchomieni" not in text, (key, text)


# --- review24 8: German texts of these releases that do not read as German ------------------------------------------

CLUMSY_GERMAN = {
    # (the English key: what the German said)
    "A cause outside them, not each one's own: {names}. Why… says more.": "nicht die eigene jeder",
    "Not started, although its preparation ended well.": "gut endete",
    "a read in the background": "ein Lesen",
    "it stopped before its terminal opened, and nothing said why (a fault of the app: the log window has each step).":
        "und nichts sagte, warum",
}


def test_the_german_of_these_releases_reads_as_german():
    sys.path.insert(0, str(ROOT / "projects" / "sandbox-ai-app"))
    from sandbox_ai_app import i18n
    for key, clumsy in CLUMSY_GERMAN.items():
        german = i18n.TEXTS[key]["de"]
        assert clumsy not in german, (key, german)
        for field in re_fields(key):
            assert field in german, (key, german)


def re_fields(text):
    import re
    return re.findall(r"\{[a-z_]+\}", text)


# --- review24 9: the lead's way past Tor to this machine's ports comes with those ports -------------------------------

@pytest.mark.parametrize("lead, wanted, note", [
    pytest.param(["--vpn", "tor1", "--allow-host-port", "3000", "--vpn-bypass-host-ports"],
                 ["--allow-host-port", "--vpn-bypass-host-ports"], True, id="tor-ports-and-bypass"),
    pytest.param(["--allow-host-port", "3000"], ["--allow-host-port"], False, id="ports-without-bypass"),
])
def test_a_member_gets_its_leads_hosts_ports_with_the_leads_way_past_tor_to_them(lead_isolated, running,  # noqa
                                                                                 monkeypatch, tmp_path, lead, wanted,
                                                                                 note):
    """The decision (review24 9): a member that gets its lead's --allow-host-port gets the lead's
    --vpn-bypass-host-ports with it - equal to its lead, never more: only where the lead's start has both - and its
    notes say so in one line. A lead with the ports and no bypass gives what it has, nothing added. The member's dry
    run starts clean in both cases (it was refused: "Drop them, or accept that with --vpn-bypass-host-ports")."""
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    assert s.load_vpn_module().main(["add", "tor1", "--tor"], out=lambda line: None) == 0
    running.make(options=("--backend", "podman"), record={
        **({"vpn_profile": "tor1"} if "--vpn" in lead else {}), "start_options": ["--backend", "podman", *lead]})
    said = []
    argv = member_of_recorded(running, monkeypatch, said)
    for option in ("--allow-host-port", "--vpn-bypass-host-ports"):
        assert (option in argv) == (option in wanted), (option, argv)
    line = [text for text in said if "way past Tor to this machine's ports" in text]
    assert (line == [f"sandbox-ai team: web-codex takes its lead's way past Tor to this machine's ports: 3000"]) \
        if note else not line, said
    # Its start's own checks (the launcher's dry run with the member's network options): clean.
    options = [word for word in team.without_options(argv[4:], {"--session", "--workspace", "--mcp", "--team-member"})
               if word != "--workspaces-as-given"]
    (tmp_path / "w").mkdir()
    done = subprocess.run([str(ROOT / "sandbox-ai"), "codex", "--no-config", "-w", str(tmp_path / "w"), *options,
                           "--dry-run"], capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stderr[-1500:]


def member_of_recorded(running, monkeypatch, said=None):  # noqa: F811
    attached(monkeypatch)
    team.from_session("web", out=lambda line: None)
    started = []
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    team.add_member("web", "codex", out=(said.append if said is not None else lambda line: None),
                    holder=lambda profile: None,
                    run=lambda argv, **kw: started.append(argv) or subprocess.CompletedProcess(argv, 0, "", ""))
    return started[-1][:started[-1].index("--")]


# --- review24 10: --llm-for AGENT=provider without a terminal --------------------------------------------------------

def test_the_help_of_llm_for_says_what_a_script_gets(lmstudio, tmp_path, monkeypatch):
    """Without a terminal an explicit --llm-for AGENT=provider is the human's choice, said and taken (other_agent_llm:
    "(--llm-for: your choice)") - no --yes needed; --help said "asked first (--yes for scripts)"."""
    monkeypatch.setattr(s, "OTHER_AGENT_QUESTION", lambda text, choices: None)  # (no terminal)
    said = []
    monkeypatch.setattr(s, "warner", lambda: said.append)
    a = s.parse_args(["opencode", "--llm", lmstudio, "--helper", "codex", "--llm-for", "codex=provider"])
    assert s.other_agent_llm(a, "codex", "helper") == {"on": "provider"} and "your choice" in said[-1]
    helped = next(action.help for action in s.build_parser()._actions if "--llm-for" in action.option_strings)
    assert "--yes for scripts" not in helped and "without one" in helped, helped


# --- review24 11: a dry run never asks -------------------------------------------------------------------------------

@pytest.fixture
def openai_server(monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")
    assert s.load_llm_module().main(["add", "oa", "--kind", "openai-compatible", "--url", "https://llm.example.com/v1",
                                     "--model", "qwen3-coder", "--translate", "never"], out=lambda line: None) == 0  # (Claude Code cannot use it)
    return "oa"


def test_a_helpers_dry_run_says_its_question_and_asks_nothing(lead_isolated, running, monkeypatch,  # noqa: F811
                                                              openai_server):
    """agents add --helper --dry-run asked the own-provider question on a terminal. The decision: a dry run never
    asks - it says the question's text and the option that answers it, and ends as the run without an answer would
    (refused here: Claude Code cannot use oa), so a dry run and its add agree."""
    running.make(agent="opencode", options=("--backend", "podman", "--llm", openai_server),
                 record={"agent": "opencode", "llm": f"{openai_server}:qwen3-coder"})
    asked = []
    monkeypatch.setattr(s, "OTHER_AGENT_QUESTION", lambda text, choices: asked.append(text) or "p")  # (a terminal)
    with pytest.raises(al.Refused) as refused:
        al.add_helper("web", "claude", dry_run=True, out=lambda line: None)
    text = str(refused.value)
    assert asked == [], asked
    assert "would use its own provider" in text and "a dry run asks nothing" in text, text
    assert "sandbox-ai agents add web claude --helper --provider" in text, text
    # The add itself (its start's arguments, not a dry run) still asks on a terminal, as before: "p", its own provider.
    a = s.parse_args(["opencode", "--llm", openai_server, "--helper", "claude"])
    assert s.other_agent_llm(a, "claude", "helper") == {"on": "provider"}
    assert asked and "would use its own provider" in asked[-1]


def test_a_start_and_a_helper_on_lm_studio_dry_run_asks_nothing(lead_isolated, running, monkeypatch,  # noqa: F811
                                                                lmstudio, tmp_path):
    asked = []
    monkeypatch.setattr(s, "OTHER_AGENT_QUESTION", lambda text, choices: asked.append(text) or "y")
    a = s.parse_args(["opencode", "--llm", lmstudio, "--helper", "codex", "--llm-for", "codex=google/gemma-3",
                      "--dry-run"])
    with pytest.raises(ValueError) as refused:
        s.other_agent_llm(a, "codex", "helper")
    assert asked == [] and "unloads" in str(refused.value) and "--yes" in str(refused.value)
    assert "a dry run asks nothing" in str(refused.value)
    a.dry_run = False  # (the start itself asks on a terminal)
    assert s.other_agent_llm(a, "codex", "helper")["model"] == "google/gemma-3" and asked


# --- review24 12: what Enter answers, in the Help, the tips and the READMEs ------------------------------------------

def test_the_help_says_enter_answers_with_the_main_button_not_the_first():
    """0.2.43 keeps one order of the answers - Allow once, Allow for this run, Allow always - and highlights the main
    one where it stands; Enter answers with that main one (pages.shortcut: Allow for this run on a connection or a
    lookup), which is the second button there. The Help (four languages), the Approvals tips and both READMEs said
    "Enter answers with the first button" - Allow once, as the buttons stand now."""
    places = [ROOT / "README.md", ROOT / "README_DE.md", *guide_files("en"), *guide_files("de"), *sorted((ROOT / "projects" / "sandbox-ai-app" /
                                                                  "sandbox_ai_app").glob("help_*.py")),
              *sorted((ROOT / "projects" / "sandbox-ai-app" / "sandbox_ai_app" / "lang").glob("*_help.py")),
              *sorted((ROOT / "projects" / "sandbox-ai-app" / "sandbox_ai_app" / "lang").glob("*_tips.py")),
              ROOT / "sandbox" / "web" / "help.json"]
    stale = ("answers with the first button", "antwortet mit der ersten", "odpowiada pierwszym przyciskiem",
             "vastaa ensimmäisellä painikkeella")
    found = [(path.name, words) for path in places for words in stale
             if words in " ".join(path.read_text(encoding="utf-8").split())]
    assert found == [], found


# --- review24 13: "every agent's line says where its model runs" - a companion added while it runs too --------------

@pytest.mark.parametrize("llm", [True, False], ids=["on-the-runs-server", "its-provider"])
def test_agents_list_says_where_a_live_companions_model_runs(lead_isolated, running, sandbox, lmstudio,  # noqa: F811
                                                              llm):
    """0.2.41: "Every agent's line says where its model runs" (a run mixed with a provider is never taken for a local
    one). The lead, a companion of the start and a helper have it (run.json agents_models, mcp_added); a companion
    added while the run goes on (agents add) had none."""
    running.make(agent="opencode", options=("--backend", "podman", *(["--llm", lmstudio] if llm else [])),
                 record={"agent": "opencode", "companions_live": ["codex"],
                         **({"llm": f"{lmstudio}:qwen/qwen3-coder"} if llm else {})})
    sandbox.sessions.add("agent-codex")
    rows = {(row["agent"], row["kind"]): row for row in al.list_agents("web")["agents"]}
    where = rows[("codex", "companion")].get("where")
    if llm:
        assert where == f"local: {lmstudio}:qwen/qwen3-coder", rows
    else:
        assert where and where.startswith("its provider: ") and "api.openai.com" in where, rows
