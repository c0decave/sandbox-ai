"""A tunnel to an LLM server a host cannot reach, in the app (sandbox-ai llm tunnel; user 2026-12-10): the LLM servers
page says per host "not reachable, tunnel possible" and lists the tunnels open (each can be closed); the start's
preparation asks - on its own, No the default, never as a part of Fix all - before any tunnel is made; a yes opens it
for that start only and the start gets --llm-via PORT; a no, or no answer, opens nothing. Offscreen, against fakes (no
SSH, no network)."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, llm_share_view as LSV, prerequisites, widgets  # noqa: E402
from sandbox_ai_app import board as B  # noqa: E402
from sandbox_ai_app.session_start import StartTab, TunnelEnd  # noqa: E402
from test_remote_chooser import host, rows, select  # noqa: E402,F401
from test_remote_paths import board, sai  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

POSSIBLE = {"name": "lms", "host": "lab", "state": "possible", "server": "192.0.2.7:1234", "reason": "x"}
HOST_STATE = {"host": "ct1", "copied": True, "in_sync": True, "key": "none", "key_allowed": False, "keys_sent": [],
              "keys_missing": [], "reachable": False, "http": None, "reach_error": "timed out", "error": None,
              "offline": False, "pending": None, "tunnel": "possible"}


# --- the LLM servers page ---------------------------------------------------------------------------------------

def test_a_host_that_does_not_reach_the_server_says_whether_a_tunnel_is_possible():
    text = LSV.host_text(HOST_STATE)
    assert "NOT reachable from there: timed out" in text and "tunnel possible" in text
    for state, word in (("forbidden", "policy forbids"), ("unsupported", "https"), ("unreachable", "either")):
        assert word in LSV.host_text({**HOST_STATE, "tunnel": state})
    assert "tunnel" not in LSV.host_text({**HOST_STATE, "tunnel": None})
    assert "tunnel" not in LSV.host_text({**HOST_STATE, "reachable": True, "tunnel": "possible"})  # (reached: none)


def test_the_column_counts_the_hosts_a_tunnel_would_serve():
    entry = {"name": "lms", "shared": {"key_to": [], "hosts": [HOST_STATE, {**HOST_STATE, "host": "ct2",
                                                                            "reachable": True, "tunnel": None}]}}
    assert LSV.share_cell(entry) == "yes: 1 of 2 hosts ready, tunnel possible for 1"
    assert LSV.share_color(entry) == "warn"
    entry["shared"]["hosts"][0]["tunnel"] = "unreachable"
    assert LSV.share_cell(entry) == "yes: 1 of 2 hosts ready"


def test_the_open_tunnels_are_listed_and_each_can_be_closed(qapp):
    tunnels = [{"id": "lms-ct1-41001", "name": "lms", "host": "ct1", "port": 41001, "server": "192.0.2.7:1234",
                "run": "claude-a1", "state": "up", "reconnects": 2}, {"nonsense": True}, "x"]
    rows = LSV.tunnel_rows(tunnels)
    assert rows == [("lms-ct1-41001", "lms on ct1: 127.0.0.1:41001 there to 192.0.2.7:1234, run claude-a1, up, made "
                                      "again: 2")]
    closed = []
    dialog = LSV.TunnelsDialog(None, tunnels, closed.append)
    button = dialog.buttons["lms-ct1-41001"]
    button.click()
    assert closed == ["lms-ct1-41001"] and not button.isEnabled()
    empty = LSV.TunnelsDialog(None, [], closed.append)
    assert empty.buttons == {}


@pytest.mark.parametrize("language, states", [("de", ("startet", "aktiv", "wird neu hergestellt", "fehlgeschlagen",
                                                      "geschlossen")),
                                              ("pl", ("uruchamianie", "działa", "łączy ponownie", "niepowodzenie",
                                                      "zamknięty")),
                                              ("fi", ("käynnistyy", "toimii", "yhdistää uudelleen", "epäonnistui",
                                                      "suljettu"))])
def test_the_state_of_a_tunnel_is_said_in_the_apps_language(language, states):
    """The state words are sandbox-ai's (starting, up, reconnecting, failed, closed): the list said them in English in every
    language."""
    from sandbox_ai_app import i18n
    i18n.set_language(language)
    try:
        for word, said in zip(("starting", "up", "reconnecting", "failed", "closed"), states):
            [(_, text)] = LSV.tunnel_rows([{"id": "t", "name": "lms", "host": "ct1", "port": 1, "server": "s", "state": word}])
            assert text.endswith(", " + said), (language, text)
    finally:
        i18n.set_language("en")


# --- the backend ------------------------------------------------------------------------------------------------

def test_the_backend_asks_this_machines_sandbox_ai_and_refuses_names_that_could_be_options(sai, monkeypatch):
    seen = []
    monkeypatch.setattr(sai, "call", lambda *args, **kw: seen.append(args) or (0, '{"state": "possible", '
                                                                               '"server": "192.0.2.7:1234"}', ""))
    assert sai.llm_tunnel_offer("lab", "lms")["state"] == "possible"
    assert seen == [("llm", "tunnel", "lms", "lab", "--check", "--json")]
    for host_, name in (("lab", "--yes"), ("-oProxyCommand=x", "lms"), ("lab", "a b")):
        with pytest.raises(ValueError):
            sai.llm_tunnel_offer(host_, name)
    monkeypatch.setattr(sai, "call", lambda *args, **kw: (1, "", "sandbox-ai llm: no host lab"))
    with pytest.raises(ValueError, match="no host lab"):
        sai.llm_tunnel_offer("lab", "lms")


def test_open_llm_tunnel_holds_the_command_until_it_says_it_is_open_and_closes_it(sai, monkeypatch, tmp_path):
    script = tmp_path / "fake.py"
    script.write_text("import json, signal, sys, time\n"
                      "signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))\n"
                      "print(json.dumps({'ok': True, 'id': 'lms-lab-41001', 'port': 41001}), flush=True)\n"
                      "time.sleep(60)\n")
    ran = []
    monkeypatch.setattr(sai, "command", lambda *args: ran.append(args) or [backend.sys.executable, str(script)])
    tunnel = sai.open_llm_tunnel("lms", "lab", "claude-a1")
    try:
        assert ran == [("llm", "tunnel", "lms", "lab", "--yes", "--run", "claude-a1", "--json")]
        assert tunnel.port == 41001 and tunnel.ident == "lms-lab-41001" and tunnel.process.poll() is None
        assert tunnel.process in sai._processes  # (ended with the app: stop_commands)
    finally:
        tunnel.close()
    assert tunnel.process is None and not sai._processes
    tunnel.close()  # (twice: harmless)
    with pytest.raises(ValueError):
        sai.open_llm_tunnel("lms", "lab", "--bad")


def test_open_llm_tunnel_says_why_it_was_not_made(sai, monkeypatch, tmp_path):
    script = tmp_path / "fail.py"
    script.write_text("import sys\nprint('sandbox-ai llm: lab does not reach lms through the tunnel either', "
                      "file=sys.stderr)\nsys.exit(1)\n")
    monkeypatch.setattr(sai, "command", lambda *args: [backend.sys.executable, str(script)])
    with pytest.raises(ValueError, match="does not reach lms through the tunnel"):
        sai.open_llm_tunnel("lms", "lab", "run1")
    assert not sai._processes


# --- the start's preparation: the question ----------------------------------------------------------------------

def remote_board(board, options):
    shown = B.from_argv(board.sai, "claude", options, [])
    board.set_board(shown, None)
    return board


def test_the_question_is_asked_on_its_own_with_no_as_the_default(board, monkeypatch):
    asked = []

    def choose(parent, title, text, choices, cancel=None, **kw):
        asked.append((title, text, choices, cancel))
        return "do" if parent.answer else None
    monkeypatch.setattr(widgets, "choose", choose)
    board.answer = True
    board.__dict__["llm_tunnel_offers"] = {("lab", "lms"): POSSIBLE}
    assert board.ask_tunnel("lab", "lms") is True
    [(title, text, choices, cancel)] = asked
    assert title == "Tunnel to the LLM server lms" and choices == [("do", "Open the tunnel")] and cancel == "No tunnel"
    assert "lab cannot reach the LLM server lms (192.0.2.7:1234), but this machine can" in text
    assert "127.0.0.1 on lab only" in text and "--allow-host-port" in text and "ends with the start" in text
    board.answer = False
    assert board.ask_tunnel("lab", "lms") is False


def test_the_offers_are_read_per_server(board, sai, monkeypatch):
    monkeypatch.setattr(sai, "llm_tunnel_offer", lambda host_, name: dict(POSSIBLE, name=name, host=host_) if name == "lms"
                        else {"state": "direct"})
    assert board.read_tunnel_offers("lab", ["lms", "other"]) == {"lms": "possible", "other": "direct"}
    assert board.__dict__["llm_tunnel_offers"][("lab", "lms")]["server"] == "192.0.2.7:1234"


def test_the_start_names_its_server_and_a_local_start_has_no_tunnel_need():
    assert prerequisites.llm_of_start(["--llm", "lms:qwen,llama", "--name", "x"]) == "lms"
    assert prerequisites.llm_of_start(["-lm=gpu"]) == "gpu" and prerequisites.llm_of_start(["--mcp", "a"]) is None
    assert prerequisites.need_word(prerequisites.LLM_TUNNEL, "lms", "claude") == "tunnel to the LLM server lms"


def checked(board, monkeypatch, sai, answer):
    """Start pressed on a board of lab with --llm lms: lab cannot reach it, this machine can; the question answered with
    ANSWER (None: the question must not be asked). Returns (what ran after it, the questions asked)."""
    asked = []

    def choose(parent, title, text, choices, cancel=None, **kw):
        asked.append(title)
        return "do" if answer else None
    monkeypatch.setattr(widgets, "choose", choose)
    monkeypatch.setattr(prerequisites, "background", lambda work, owner=None, done=None, **kw: done(*_run(work)))
    monkeypatch.setattr(sai, "llm_tunnel_offer", lambda host_, name: dict(POSSIBLE, state=answer_state[0]))
    monkeypatch.setattr(sai, "host_image_variants", lambda *a, **k: [], raising=False)
    monkeypatch.setattr(board, "fix_questions_mode", lambda: None)
    went = []
    return went, asked


def _run(work):
    try:
        return work(), None
    except Exception as exc:  # noqa: BLE001
        return None, exc


answer_state = ["possible"]


@pytest.mark.parametrize("answer", [True, False])
def test_a_remote_start_with_an_unreachable_shared_server_asks_before_it_goes_on(board, sai, monkeypatch, answer):
    answer_state[0] = "possible"
    remote_board(board, ["--llm", "lms:qwen"])
    went, asked = checked(board, monkeypatch, sai, answer)
    assert board.host() == "lab"
    assert board.check_prerequisites(then=lambda: went.append("go"), why="start") is True
    assert asked == ["Tunnel to the LLM server lms"]
    assert went == ["go"] and board.llm_tunnel_answers == {("lab", "lms"): answer}


def test_nothing_is_asked_where_the_host_reaches_the_server_itself(board, sai, monkeypatch):
    answer_state[0] = "direct"
    remote_board(board, ["--llm", "lms:qwen"])
    went, asked = checked(board, monkeypatch, sai, True)
    board.check_prerequisites(then=lambda: went.append("go"), why="start")
    assert asked == [] and board.llm_tunnel_answers == {} and went == ["go"]


def test_a_new_start_asks_again(board, sai, monkeypatch):
    answer_state[0] = "possible"
    remote_board(board, ["--llm", "lms:qwen"])
    went, asked = checked(board, monkeypatch, sai, True)
    board.check_prerequisites(then=lambda: went.append("go"), why="start")
    board.prerequisites_done = None
    board.check_prerequisites(then=lambda: went.append("go"), why="start")
    assert asked == ["Tunnel to the LLM server lms"] * 2  # (a yes is for the start it was given for)


# --- the start: the tunnel is made only after a yes -------------------------------------------------------------

class FakeTunnel:
    port, ident = 41001, "lms-lab-41001"

    def __init__(self):
        self.closed = 0

    def close(self):
        self.closed += 1


def start_on_lab(board, sai, monkeypatch, wait, answer, tunnel=None, session=None):
    remote_board(board, ["--llm", "lms:qwen"])
    made, launched, terminals = [], [], []
    monkeypatch.setattr(sai, "open_llm_tunnel", lambda name, host_, run: made.append((name, host_, run)) or
                        (tunnel or FakeTunnel()))
    monkeypatch.setattr(sai, "host_launch_argv", lambda host_, agent, options, args, session_=None: launched.append(
        list(options)) or ["ssh", "lab", "sandbox-ai", agent, *options])
    monkeypatch.setattr(board, "read_host_options", lambda *a, **k: None)
    board.host_known[("lab", "claude")] = None
    board.terminal = lambda argv, title, **kw: terminals.append((argv, kw)) or True
    if answer is not None:
        board.llm_tunnel_answers[("lab", "lms")] = answer
    assert board.run_start(["--llm", "lms:qwen"], True, session) is True
    if answer:  # (the tunnel is made in the background: never on the GUI thread; the start goes on with it)
        assert wait(lambda: terminals, 20), "the start did not go on after the tunnel"
    return made, launched, terminals


def test_a_yes_makes_the_tunnel_and_the_start_gets_its_port(board, sai, monkeypatch, wait):
    made, launched, terminals = start_on_lab(board, sai, monkeypatch, wait, True)
    [(name, host_, run)] = made
    assert (name, host_) == ("lms", "lab") and run.startswith("claude-")  # (the start is named: the tunnel ends with it)
    assert launched == [["--llm", "lms:qwen", "--name", run, "--llm-via", "41001"]]
    assert ("lab", "lms") not in board.llm_tunnel_answers  # (a yes is for this start only)
    ended = terminals[0][1]["ended"]
    assert isinstance(ended, TunnelEnd)


@pytest.mark.parametrize("answer", [False, None])
def test_a_no_or_no_answer_makes_no_tunnel(board, sai, monkeypatch, wait, answer):
    made, launched, terminals = start_on_lab(board, sai, monkeypatch, wait, answer)
    assert made == [] and launched == [["--llm", "lms:qwen"]] and "--llm-via" not in " ".join(launched[0])
    assert terminals[0][1].get("ended") is None or not isinstance(terminals[0][1]["ended"], TunnelEnd)


def test_the_tunnel_ends_with_the_start_but_not_with_a_session_that_goes_on_without_its_terminal():
    seen = []
    tunnel = FakeTunnel()
    watch = StartTab(lambda status, view: seen.append(status))
    ended = TunnelEnd(tunnel, False, watch)
    ended.view = "tab"
    assert watch.view == "tab" and ended.view == "tab"
    ended(0)
    assert tunnel.closed == 1 and seen == [0]
    session = TunnelEnd(tunnel2 := FakeTunnel(), True, StartTab(lambda status, view: seen.append(status)))
    session(0)   # (detached: the session runs on; its tunnel ends with its run)
    assert tunnel2.closed == 0
    session(1)   # (its start failed)
    assert tunnel2.closed == 1
    bare = TunnelEnd(tunnel3 := FakeTunnel(), False)
    bare.view = "x"
    assert bare(0) is None and tunnel3.closed == 1


def test_a_tunnel_that_cannot_be_made_stops_the_start_and_says_why(board, sai, monkeypatch, wait):
    remote_board(board, ["--llm", "lms:qwen"])
    warned = []
    monkeypatch.setattr(sai, "open_llm_tunnel", lambda *a: (_ for _ in ()).throw(ValueError("ssh: no route")))
    monkeypatch.setattr(sai, "host_launch_argv", lambda *a, **k: pytest.fail("the start went on without its tunnel"))
    monkeypatch.setattr(board, "read_host_options", lambda *a, **k: None)
    monkeypatch.setattr("sandbox_ai_app.board_view.warn", lambda parent, title, text: warned.append((title, text)))
    board.host_known[("lab", "claude")] = None
    board.llm_tunnel_answers[("lab", "lms")] = True
    assert board.run_start(["--llm", "lms:qwen"], True, None) is True  # (going on in the background)
    assert wait(lambda: warned, 20)
    assert warned == [("Not started", "The tunnel to the LLM server lms could not be made: ssh: no route")]


def test_a_tunnel_made_for_a_start_that_then_does_not_start_is_closed(board, sai, monkeypatch, wait):
    """Weekly review R3-B (B6): the host's options were read while the tunnel was being made, and the start was then
    refused there (an option it does not know, Close): the tunnel made for it was left open - the ssh connection and
    its forward on the host held until the launcher's watch gave the run up (30 minutes). A start that does not go
    on closes the tunnel made for it."""
    from sandbox_ai_app import board_view
    remote_board(board, ["--llm", "lms:qwen"])
    tunnel, asked = FakeTunnel(), []

    def opened(name, host_, run):
        board.host_known[("lab", "claude")] = {"--llm": 1}  # (the read of lab's options landed meanwhile)
        return tunnel
    monkeypatch.setattr(sai, "open_llm_tunnel", opened)
    monkeypatch.setattr(backend, "unknown_options", lambda own, options, known: ["--llm-via"] if known else [])
    monkeypatch.setattr(sai, "host_launch_argv", lambda *a, **k: pytest.fail("started with an unknown option"))
    monkeypatch.setattr(board, "read_host_options", lambda *a, **k: None)
    monkeypatch.setattr(board_view, "confirm", lambda parent, title, text, *a, **k: asked.append(title) or False)
    board.host_known[("lab", "claude")] = None
    board.llm_tunnel_answers[("lab", "lms")] = True
    assert board.run_start(["--llm", "lms:qwen"], True, None) is True  # (going on in the background)
    assert wait(lambda: asked, 20)
    assert asked == ["Not started"]
    assert tunnel.closed == 1, "the tunnel of a start that did not start was left open"


def test_an_update_asked_for_after_the_tunnel_starts_with_a_new_tunnel_not_the_closed_ones_port(board, sai, monkeypatch,
                                                                                                wait):
    """Weekly review R3-B (B6): Update sandbox-ai on lab chosen there - the tunnel made is closed, the start after the
    update goes without its port and is asked for a tunnel of its own (the yes kept)."""
    from sandbox_ai_app import board_view
    remote_board(board, ["--llm", "lms:qwen"])
    tunnel, updated = FakeTunnel(), []

    def opened(name, host_, run):
        board.host_known[("lab", "claude")] = {"--llm": 1}
        return tunnel
    monkeypatch.setattr(sai, "open_llm_tunnel", opened)
    monkeypatch.setattr(backend, "unknown_options", lambda own, options, known: ["--llm-via"] if known else [])
    monkeypatch.setattr(board, "read_host_options", lambda *a, **k: None)
    monkeypatch.setattr(board_view, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(board, "update_host_then_start", lambda host_, agent, options, *a: updated.append(list(options)))
    board.host_known[("lab", "claude")] = None
    board.llm_tunnel_answers[("lab", "lms")] = True
    assert board.run_start(["--llm", "lms:qwen"], True, None) is True
    assert wait(lambda: updated, 20)
    [options] = updated
    assert "--llm-via" not in options and options[:2] == ["--llm", "lms:qwen"]
    assert tunnel.closed == 1 and board.llm_tunnel_answers[("lab", "lms")] is True
    assert board_view.without_llm_via(["--llm-via=5", "-x", "--llm-via", "7", "y"]) == ["-x", "y"]
