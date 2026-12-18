"""A start that failed says WHY at once (0.2.83): the one line that is the cause, short, first - not 60 lines of notes
with the cause somewhere in the middle. The firewall that nft refuses is such a cause: the supervisor in the sandbox
says what nft said (not a modprobe hint for every failure), the sandbox's launcher takes it over (start-error.txt),
and sessions.failed_start says it first, alone."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from parts_source import module_source  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("sandbox_start_reason_launcher", ROOT / "sandbox/agent_sandbox.py")
rt = s.RUNTIME

PLAIN = "table inet agent_sandbox {\n chain output { type filter hook output priority 0; policy drop; }\n}\n"
NAT = PLAIN + "table ip proxy { chain out { type nat hook output priority -100; redirect to :8080 }}\n"
TOO_LONG = "netlink: Error: Could not process rule: Message too long\n"


class RefusingNft:
    """subprocess.run for `nft -f FILE`: refuses with STDERR."""

    def __init__(self, stderr):
        self.stderr, self.calls = stderr, []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        raise subprocess.CalledProcessError(1, command, stderr=self.stderr)


def bootstrap(monkeypatch, tmp_path, text, stderr):
    firewall = tmp_path / "firewall.nft"
    firewall.write_text(text)
    control = tmp_path / "control"
    control.mkdir(exist_ok=True)
    for name, value in (("SESSION_CONFIG", tmp_path / "absent.json"), ("LOG_DIR", tmp_path / "absent-log"),
                        ("GUI_CONFIG", tmp_path / "absent-gui.json"), ("AUDIO_CONFIG", tmp_path / "absent-audio.json"),
                        ("CONTROL_DIR", control), ("FIREWALL_FILE", firewall)):
        monkeypatch.setattr(rt, name, value)
    monkeypatch.setattr(rt.os, "getpid", lambda: 1)
    libc = type("Libc", (), {"prctl": staticmethod(lambda *args: 0)})
    monkeypatch.setattr(rt.ctypes, "CDLL", lambda *a, **kw: libc)
    fake = RefusingNft(stderr)
    monkeypatch.setattr(rt.subprocess, "run", fake)
    return fake, control


def test_a_firewall_nft_refuses_says_what_nft_said_and_no_modprobe_hint(tmp_path, monkeypatch, capsys):
    fake, control = bootstrap(monkeypatch, tmp_path, NAT, TOO_LONG)
    with pytest.raises(RuntimeError) as caught:
        rt.inner_bootstrap()
    want = ("the firewall could not be set up: nft refused its rules "
            "(netlink: Error: Could not process rule: Message too long)")
    assert str(caught.value).startswith(want + "; call 1 of 1: the table, ")
    want = str(caught.value)
    assert "modprobe" not in str(caught.value) and "modprobe" not in capsys.readouterr().err
    assert (control / "start-error.txt").read_text() == want  # for the launcher outside (it says it first)
    assert fake.calls[0][1].get("stderr") == subprocess.PIPE  # nft's words are taken, not lost in the log


class RefusingCall:
    """subprocess.run for `nft -f -`: takes the calls before the one numbered FAIL, refuses that one with STDERR."""

    def __init__(self, fail, stderr):
        self.fail, self.stderr, self.calls = fail, stderr, []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs.get("input")))
        if command[:3] == ["nft", "-f", "-"] and len([c for c, _ in self.calls if c[:3] == ["nft", "-f", "-"]]) == self.fail + 1:
            raise subprocess.CalledProcessError(1, command, stderr=self.stderr)
        return subprocess.CompletedProcess(command, 0, "", "")


def test_a_call_of_a_long_firewall_that_nft_refuses_is_named_with_what_it_holds_and_its_size(tmp_path, monkeypatch):
    """0.2.84 (user: a start that said only nft's bare "Message too long"): which call of the firewall nft refused -
    the table, or the addresses of which sets - and its size, so that the message itself says where it grew; for
    "Message too long" what the container's socket takes too (net.core.wmem_max), the diagnostic to send."""
    addresses = [f"2001:db8:{i:x}::1" for i in range(1, 3000)]
    text = s.firewall_rules([], addresses, tcp=[("192.0.2.1", 22)])
    calls = rt.firewall_calls(text)
    assert len(calls) > 5
    _, control = bootstrap(monkeypatch, tmp_path, text, TOO_LONG)
    fake = RefusingCall(3, TOO_LONG)
    monkeypatch.setattr(rt.subprocess, "run", fake)
    monkeypatch.setattr(rt, "WMEM_MAX_FILE", tmp_path / "wmem_max", raising=False)
    (tmp_path / "wmem_max").write_text("212992\n")
    with pytest.raises(RuntimeError) as caught:
        rt.inner_bootstrap()
    said = str(caught.value)
    assert said.startswith("the firewall could not be set up: nft refused its rules (netlink: Error: Could not process "
                           "rule: Message too long)")
    assert f"call 4 of {len(calls)}: the addresses of start_https6 (256 elements), {len(calls[3].encode())} bytes" in said
    assert "net.core.wmem_max 212992" in said
    assert (control / "start-error.txt").read_text() == said  # (the launcher outside says the same)
    assert len(said) < 400  # (short: one sentence)
    # the table's own call: named as the table, with the elements that came with it
    _, control = bootstrap(monkeypatch, tmp_path, text, TOO_LONG)
    monkeypatch.setattr(rt.subprocess, "run", RefusingCall(0, TOO_LONG))
    with pytest.raises(RuntimeError) as caught:
        rt.inner_bootstrap()
    assert f"call 1 of {len(calls)}: the table and 256 elements, {len(calls[0].encode())} bytes" in str(caught.value)
    # another error of nft: the call is named, nothing about the socket
    _, control = bootstrap(monkeypatch, tmp_path, text, TOO_LONG)
    monkeypatch.setattr(rt.subprocess, "run", RefusingCall(2, "Error: Could not process rule: Invalid argument\n"))
    with pytest.raises(RuntimeError) as caught:
        rt.inner_bootstrap()
    assert "call 3 of" in str(caught.value) and "wmem_max" not in str(caught.value)


def test_nft_words_with_the_rules_file_position_lose_the_position_and_keep_the_error(tmp_path, monkeypatch):
    bootstrap(monkeypatch, tmp_path, PLAIN, "/sandbox/session/firewall.nft:12:3-44: Error: Could not process rule: "
              "Invalid argument\n  add rule inet agent_sandbox x\n  ^^^^\n")
    with pytest.raises(RuntimeError, match=r"\(Error: Could not process rule: Invalid argument\); call 1 of 1: the table, "
                                           r"\d+ bytes$"):
        rt.inner_bootstrap()


MISSING = ["Error: Could not process rule: No such file or directory", "Error: Could not process rule: Operation not supported"]


def quoted(words, rule):
    """nft's words for a rule it refused: the error with its position, the rule, a line of carets."""
    return f"/dev/stdin:7:3-40: {words}\n{rule}\n{'^' * len(rule)}\n"


@pytest.mark.parametrize("words", MISSING)
def test_the_modprobe_hint_only_when_nft_names_the_nat_part(tmp_path, monkeypatch, words):
    for rule in ("chain proxy { type nat hook output priority -100; policy accept;",
                 "add rule ip proxy proxy tcp dport 443 redirect to :8080"):
        bootstrap(monkeypatch, tmp_path, NAT, quoted(words, rule))
        with pytest.raises(RuntimeError) as caught:
            rt.inner_bootstrap()
        assert "sudo modprobe -a nft_chain_nat nft_redir" in str(caught.value) and "--no-proxy" in str(caught.value)
        assert words in str(caught.value)
    # a firewall without a nat chain never names one in nft's words
    bootstrap(monkeypatch, tmp_path, PLAIN, quoted(words, "add rule inet agent_sandbox out ip daddr @run_nets4 accept"))
    with pytest.raises(RuntimeError) as caught:
        rt.inner_bootstrap()
    assert "modprobe" not in str(caught.value)


@pytest.mark.parametrize("words", MISSING)
def test_a_kernel_without_set_support_is_told_apart_from_one_without_nat(tmp_path, monkeypatch, words):
    """The same words, about a set (review of 0.2.83: the rules now use sets and conntrack keys): no modprobe of the NAT
    modules, which would not help - the sentence says what the kernel lacks."""
    for rule in ("add element inet agent_sandbox start_https4 { 192.0.2.1 }",
                 "add rule inet agent_sandbox proxied ct original ip daddr . meta l4proto . ct original proto-dst @gate_tcp4 accept",
                 "set start_nets4 { type ipv4_addr; flags interval; }"):
        bootstrap(monkeypatch, tmp_path, NAT, quoted(words, rule))
        with pytest.raises(RuntimeError) as caught:
            rt.inner_bootstrap()
        text = str(caught.value)
        assert "modprobe" not in text and "--no-proxy" not in text, text
        assert "lacks what the allow-lists use" in text and words in text, text
    # nft says no rule at all: neither is said
    bootstrap(monkeypatch, tmp_path, NAT, f"netlink: {words}\n")
    with pytest.raises(RuntimeError) as caught:
        rt.inner_bootstrap()
    assert "modprobe" not in str(caught.value) and "lacks" not in str(caught.value)


def test_an_nft_that_says_nothing_is_still_a_short_sentence(tmp_path, monkeypatch):
    bootstrap(monkeypatch, tmp_path, PLAIN, None)
    with pytest.raises(RuntimeError) as caught:
        rt.inner_bootstrap()
    assert str(caught.value) == ("the firewall could not be set up: nft refused its rules (status 1); call 1 of 1: the "
                                 f"table, {len(PLAIN)} bytes")


# --- the launcher outside takes it over ---------------------------------------------------------------------------

def test_the_launcher_writes_the_sandbox_start_error_as_its_own_when_the_sandbox_failed(tmp_path):
    control, target = tmp_path / "control", tmp_path / "start-error.txt"
    control.mkdir()
    (control / "start-error.txt").write_text("the firewall could not be set up: nft refused its rules (x)\x1b[31m")
    env = {"SANDBOX_AI_START_ERROR": str(target)}
    s.relay_start_error(control, 0, env)  # a run that ended well: nothing
    assert not target.exists()
    s.relay_start_error(control, 1, env)
    assert target.read_text().startswith("the firewall could not be set up: nft refused its rules (x)")
    assert "\x1b" not in target.read_text()  # (nothing the sandbox wrote moves a terminal)


def test_the_launcher_ignores_what_it_cannot_trust(tmp_path):
    control, target = tmp_path / "control", tmp_path / "start-error.txt"
    control.mkdir()
    env = {"SANDBOX_AI_START_ERROR": str(target)}
    s.relay_start_error(control, 1, env)  # none
    s.relay_start_error(None, 1, env)
    (tmp_path / "other").write_text("x")
    (control / "start-error.txt").symlink_to(tmp_path / "other")  # a link: never read
    s.relay_start_error(control, 1, env)
    assert not target.exists()


# --- sessions.failed_start: the cause first, alone; the warnings below; the notes stay in the log ------------------

sessions = load("sandbox_start_reason_sessions", ROOT / "sandbox/sessions.py")

LIVE = """agent-sandbox: starting the sandbox: its firewall, connection proxy and the agent
agent-sandbox: warning: workspace exists already; using it: /w/one
agent-sandbox: warning: workspace exists already; using it: /w/two
agent-sandbox: privacy: /w/one: 3 files would be shared (6 more lines)
agent-sandbox: git-logins: https://github.com left out: no login
agent-sandbox: note: --decide asks for new hosts
agent-sandbox: warning: no checkpoint of the workspaces at this start (not a Git repository)
sandbox-ai: warning: the secret FOO is kept in a plain file
agent-sandbox: warning: no checkpoint of the workspaces at this start (not a Git repository)
netlink: Error: Could not process rule: Message too long
sandbox-ai mcp: MCP server team-x stopped
"""
CAUSE = ("the firewall could not be set up: nft refused its rules "
         "(netlink: Error: Could not process rule: Message too long)")


def session_dir(tmp_path, log, cause=None):
    directory = tmp_path / "s1"
    directory.mkdir()
    (directory / "supervisor.log").write_text(log)
    if cause:
        (directory / sessions.START_ERROR).write_text(cause)
    return directory


def test_a_failed_start_with_a_known_cause_says_the_cause_first_and_alone(tmp_path):
    directory = session_dir(tmp_path, LIVE, CAUSE)
    text = sessions.failed_start(directory, 1)
    lines = text.splitlines()
    assert lines[0] == f"Session failed to start: {CAUSE}"
    assert lines[1:] == ["warning: no checkpoint of the workspaces at this start (not a Git repository)",
                         "warning: the secret FOO is kept in a plain file",
                         f"Log: {directory / 'supervisor.log'}"]
    for noise in ("privacy:", "git-logins:", "note:", "workspace exists", "Its start also said",
                  "Podman said", "MCP server", "starting the sandbox"):
        assert noise not in text


def test_no_escape_or_bidi_character_of_the_log_reaches_the_message_of_a_failed_start(tmp_path):
    # A warning may quote a name the agent or a project chose (a file, an MCP server, a remote): the message is
    # printed on a terminal as it is, so none of its parts (cause, warnings, log tail) may carry a raw control or
    # direction character (the review of 0.2.83: failure_warnings ran over the raw lines).
    evil = "x\x1b]0;pwned\x07 \x1b[2Jevil \u202e txt \u2066 \x08\x7f"
    log = (f"agent-sandbox: warning: {evil}\nsandbox-ai: warning: {evil} (2)\n"
           f"podman: Error: {evil}\n")
    for name, cause in (("c", CAUSE), ("n", None)):
        (tmp_path / name).mkdir()
        text = sessions.failed_start(session_dir(tmp_path / name, log, cause), 1)
        assert "warning: " in text
        bad = [c for c in text if c != "\n" and not c.isprintable()]
        assert not bad, (cause, bad, text)
    # two warnings that differ only in a hidden character stay two lines, each shown escaped
    (tmp_path / "two").mkdir()
    log = "agent-sandbox: warning: a\x1bb\nagent-sandbox: warning: a\x07b\n"
    text = sessions.failed_start(session_dir(tmp_path / "two", log, CAUSE), 1)
    assert "warning: a\\x1bb" in text and "warning: a\\x07b" in text



def test_a_credential_in_the_log_never_reaches_the_message_of_a_failed_start(tmp_path):
    """Review of the last 72 hours (0.2.83): the live lines of a start are scrubbed (progress.shown), the failure
    message built from the same log was not - a registry or proxy URL with its password was said in clear."""
    secret = "hunter2secret"
    url = "https://bob" + ":" + secret + "@registry.example/v2/x"  # (built: the privacy check reads source)
    log = (f"agent-sandbox: warning: the registry {url} answered slowly\n"
           f"Error: initializing source docker://{url}: pinging container registry: 401\n")
    for name, cause, said in (("cause", f"the image could not be pulled from {url}", None),
                              ("tail", None, None),
                              ("said", None, {f"agent-sandbox: warning: the registry {url} answered slowly"})):
        (tmp_path / name).mkdir()
        directory = session_dir(tmp_path / name, log, cause)
        text = sessions.failed_start(directory, 125, said=said)
        assert secret not in text and "bob:***@registry.example" in text, (name, text)
        assert (said is None) == ("answered slowly" in text), (name, text)  # (a line said already stays left out)
    (tmp_path / "why").mkdir()
    assert secret not in (sessions.start_error(session_dir(tmp_path / "why", log, f"pull of {url} failed")) or "")

def test_the_warnings_are_deduplicated_at_most_five_and_the_rest_is_counted(tmp_path):
    many = "".join(f"agent-sandbox: warning: thing {n} is odd\n" for n in range(9)) * 2
    text = sessions.failed_start(session_dir(tmp_path, many, CAUSE), 1)
    warnings = [line for line in text.splitlines() if line.startswith("warning: ")]
    assert warnings == [f"warning: thing {n} is odd" for n in range(5)]
    assert "+4 more warnings in the log" in text.splitlines()


def test_podmans_own_words_follow_the_cause_but_never_what_the_cause_says_again(tmp_path):
    log = "Error: something broke the pod\nnetlink: Error: Could not process rule: Message too long\n"
    text = sessions.failed_start(session_dir(tmp_path, log, CAUSE), 125)
    assert "Podman said:\nError: something broke the pod\n" in text and text.count("Message too long") == 1


def test_a_start_with_no_known_cause_keeps_a_short_tail_of_what_looks_like_the_error(tmp_path):
    text = sessions.failed_start(session_dir(tmp_path, LIVE), 1)
    lines = text.splitlines()
    assert lines[0] == "Session failed to start (status 1): netlink: Error: Could not process rule: Message too long"
    for noise in ("privacy:", "git-logins:", "note:", "workspace exists", "starting the sandbox"):
        assert noise not in text
    assert len(lines) <= 9
    assert lines[-1] == f"Log: {tmp_path / 's1' / 'supervisor.log'}"


def test_the_failure_is_one_structure_an_error_warnings_and_the_log(tmp_path):
    text = sessions.failed_start(session_dir(tmp_path, LIVE, CAUSE), 1)
    parts = sessions.split_failure(text)
    assert parts == {"error": f"Session failed to start: {CAUSE}", "more": "",
                     "warnings": ["no checkpoint of the workspaces at this start (not a Git repository)",
                                  "the secret FOO is kept in a plain file"],
                     "skipped": 0, "log": str(tmp_path / "s1" / "supervisor.log")}
    assert sessions.split_failure("just words") is None


# --- the terminal: the reason red and bold, the warnings below it yellow -------------------------------------------

textout = load("sandbox_start_reason_textout", ROOT / "sandbox/textout.py")
BLOCK = ("sandbox-ai resume: Session failed to start: " + CAUSE + "\nwarning: no checkpoint of the workspaces\n"
         "+2 more warnings in the log\nLog: /s/supervisor.log")


def test_on_a_terminal_the_reason_is_red_bold_the_warnings_yellow_the_log_muted():
    said = textout.message(BLOCK, colour=True, error=True).split("\n")
    assert said[0] == "\033[1msandbox-ai resume:\033[0m \033[1;31mSession failed to start: " + CAUSE + "\033[0m"
    assert said[1] == "\033[33mwarning: no checkpoint of the workspaces\033[0m"
    assert said[2] == "\033[33m+2 more warnings in the log\033[0m"
    assert said[3] == "\033[90mLog: /s/supervisor.log\033[0m"


def test_without_a_terminal_or_with_no_colour_the_text_is_as_it_is(monkeypatch):
    assert textout.message(BLOCK, colour=False, error=True) == BLOCK
    monkeypatch.setenv("NO_COLOR", "1")
    assert textout.message(BLOCK, error=True) == BLOCK  # (standard error of a test is no terminal either)
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert textout.message(BLOCK, error=True) == BLOCK  # NO_COLOR wins


# --- sandbox-ai why: a start that failed says the cause, not "the agent ended by itself" ---------------------------

endcause = load("sandbox_start_reason_endcause", ROOT / "sandbox/endcause.py")


def test_the_recorded_cause_of_a_failed_start_comes_before_the_agents_exit():
    found = endcause.explain({"ended_by": "agent-exit", "evidence": "the agent exited with status 1", "status": 1},
                             tmux={"status": 1, "seconds": 2}, start_error=f"{CAUSE}\nmore\n")
    assert found == {"ended_by": "start-failed", "evidence": CAUSE}
    assert endcause.WORDS["start-failed"] == "the start failed" and "start-failed" in endcause.OWN
    assert endcause.help_for(found, "x1") == f"fix the cause above, then: sandbox-ai resume x1"
    # the failed start is the newest word; a stop alone is no failure; without a recorded cause nothing changes
    assert endcause.explain(None, stop="you", start_error=CAUSE)["ended_by"] == "start-failed"
    assert endcause.explain(None, stop="you")["ended_by"] == "stop"
    assert endcause.explain({"ended_by": "agent-exit", "evidence": "e"}, start_error=None)["ended_by"] == "agent-exit"


def test_a_message_after_the_start_is_no_failed_start_and_one_before_it_is(tmp_path):
    """review of 0.2.83: any exception out of the launcher wrote start-error.txt, also hours into a run, and `why` said
    "the start failed" for a session the human stopped. The terminal being ready ends the start: the supervisor writes
    none after it, a file that is there is taken back, and sessions.start_error says none."""
    directory = tmp_path / "s"
    directory.mkdir()
    env = {s.START_ERROR: str(directory / sessions.START_ERROR)}
    assert s.START_DONE == sessions.START_DONE
    s.note_start_error("the firewall could not be set up: x", env)  # before the terminal: the start's failure
    assert sessions.start_error(directory) == "the firewall could not be set up: x"
    sessions.start_done(directory)  # the terminal is ready
    assert not (directory / sessions.START_ERROR).exists() and sessions.start_error(directory) is None
    s.note_start_error("OSError: [Errno 28] No space left on device", env)  # hours later
    assert not (directory / sessions.START_ERROR).exists() and sessions.start_error(directory) is None
    # (even a file that got there some other way, an older supervisor's, is not the start's)
    (directory / sessions.START_ERROR).write_text("late")
    assert sessions.start_error(directory) is None
    found = endcause.explain({"ended_by": "stop", "evidence": "stopped"}, stop="you", start_error=sessions.start_error(directory))
    assert found["ended_by"] == "stop"


def test_a_start_removes_what_an_earlier_one_left(tmp_path):
    source = module_source("sessions")
    launch = source[source.index("def launch("):]
    for name in ("START_ERROR", "START_DONE"):  # (both gone before the supervisor starts)
        assert f"(directory / {name}).unlink(missing_ok=True)" in launch[:launch.index("subprocess.Popen")]
    assert launch.index("start_done(directory)") > launch.index("wait_ready(directory")


why = load("sandbox_start_reason_why", ROOT / "sandbox/why.py")


def test_the_last_lines_of_the_log_are_the_errors_of_it_not_its_notes():
    shown, warnings = why.last_lines(LIVE.splitlines())
    assert shown == ["netlink: Error: Could not process rule: Message too long"]
    assert warnings == ["warning: no checkpoint of the workspaces at this start (not a Git repository)",
                        "warning: the secret FOO is kept in a plain file"]
    assert why.last_lines(["agent-sandbox: privacy: x", "agent-sandbox: note: y"]) == ([], [])


# --- less noise: the workspaces that exist ---------------------------------------------------------------------------

def test_workspaces_that_exist_are_said_once_and_not_at_a_resume(tmp_path, capsys):
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir()
    two.mkdir()
    assert s.prepare_workspace(one, warn=None, say=False) is True
    assert capsys.readouterr().err == ""  # (the caller says it)
    assert s.prepare_workspace(tmp_path / "new", warn=None, say=False) is None
    s.say_workspaces_exist([one], {})
    assert capsys.readouterr().err == f"agent-sandbox: warning: workspace exists already; using it: {one}\n"
    s.say_workspaces_exist([one, two], {})
    assert capsys.readouterr().err == "agent-sandbox: warning: 2 workspaces exist already; using them\n"
    s.say_workspaces_exist([one, two], {s.RESUMED_START: "1"})  # a resume: they exist, as expected
    s.say_workspaces_exist([], {})
    assert capsys.readouterr().err == ""
    assert s.prepare_workspace(one) is True and "workspace exists already" in capsys.readouterr().err  # (as before)


def test_a_session_that_restarts_tells_its_supervisor_so():
    source = module_source("sessions")
    assert '"SANDBOX_AI_RESUMED_START": "1"} if event != "start"' in source
    assert s.RESUMED_START == "SANDBOX_AI_RESUMED_START"


def test_a_warning_said_whole_as_the_start_went_on_is_not_said_again_below_the_cause(tmp_path):
    """CI of 0.2.83 (test_mcp_variables: the LD_PRELOAD warning twice on the terminal): with SAID the start's
    "agent-sandbox:" lines were relayed as it went on (wait_ready), the warnings among them too - the message of the
    failure names only the warnings not said whole there (a line cut short at RELAYED is said in full below)."""
    long = "agent-sandbox: warning: " + "y" * sessions.RELAYED
    log = ("agent-sandbox: warning: --mcp-env s:LD_PRELOAD changes what code runs\n"
           f"sandbox-ai: warning: the secret FOO is kept in a plain file\n{long}\n")
    short = {"agent-sandbox: warning: --mcp-env s:LD_PRELOAD changes what code runs"}  # (what wait_ready said)
    text = sessions.failed_start(session_dir(tmp_path, log, CAUSE), 1, said=short)
    assert "LD_PRELOAD" not in text, text
    assert "warning: the secret FOO is kept in a plain file" in text.splitlines()
    assert any(line.startswith("warning: yyy") for line in text.splitlines())
    # not said as it went on (the app's message, a start without a terminal): every warning, as before
    (tmp_path / "unsaid").mkdir()
    text = sessions.failed_start(session_dir(tmp_path / "unsaid", log, CAUSE), 1)
    assert "warning: --mcp-env s:LD_PRELOAD changes what code runs" in text.splitlines()


def started(tmp_path, log, fails_after_first_look=False):
    """wait_ready of a start whose LOG is written, its supervisor ended with status 1: (what was said as it went on,
    the message of the failure). FAILS_AFTER_FIRST_LOOK: its start-error.txt appears (and the supervisor ends) only
    after the first look at the log, as it does in a real start; else it is there from the first look."""
    directory = session_dir(tmp_path, log, None if fails_after_first_look else CAUSE)
    process = type("Supervisor", (), {"poll": lambda self: None if fails_after_first_look else 1,
                                      "returncode": 1})()

    def sleep(seconds):
        (directory / sessions.START_ERROR).write_text(CAUSE)
        process.poll = lambda: 1

    told = []
    with pytest.raises(RuntimeError) as caught:
        sessions.wait_ready(directory, process, follow=0, out=told.append, bar=False, sleep=sleep)
    return told, str(caught.value)


def test_a_warning_written_just_before_the_failure_is_said_once_not_lost(tmp_path):
    """Review of 0.2.83 (fix 1): start-error.txt exists as the last look is made, so relay() says no "agent-sandbox:"
    line - and failed_start(said=True) left every short one out as if it had been said: the warning was said nowhere.
    Every warning appears exactly once: said as it went on, or in the message of the failure."""
    log = "agent-sandbox: warning: --mcp-env s:LD_PRELOAD changes what code runs\n"
    told, message = started(tmp_path, log)
    assert ("\n".join(told) + "\n" + message).count("LD_PRELOAD") == 1, (told, message)
    assert "LD_PRELOAD" in message  # (nothing was said: the message has it)
    # said as it went on (the failure came after the first look): not again below the cause
    (tmp_path / "live").mkdir()
    told, message = started(tmp_path / "live", log, fails_after_first_look=True)
    assert sum("LD_PRELOAD" in line for line in told) == 1 and "LD_PRELOAD" not in message, (told, message)


def test_the_lines_relay_could_not_say_whole_stay_in_the_message_of_the_failure(tmp_path):
    """The 64 KiB read limit of one look, a last line without its newline, and a line cut by progress.shown after
    its escapes were made: none of them was said whole as it went on, so the message names its warning - and each
    warning appears once in all."""
    filler = "".join(f"agent-sandbox: preparing {n}\n" for n in range(3000))  # ~70 KiB: more than one look reads
    log = (filler + "agent-sandbox: warning: late warning of the big log\n"
           + "agent-sandbox: warning: escaped " + "\x1b[1m" * (sessions.RELAYED // 2) + " cut\n"
           + "agent-sandbox: warning: unterminated last line")
    told, message = started(tmp_path, log, fails_after_first_look=True)
    for text in ("late warning of the big log", "escaped", "unterminated last line"):
        said = sum(text in line for line in told) + sum(text in line for line in message.splitlines())
        assert said == 1, (text, said, message)
    assert any("unterminated last line" in line for line in message.splitlines()), message
