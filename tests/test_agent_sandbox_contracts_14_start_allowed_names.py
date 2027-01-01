"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_14_start_allowed_names."""
import argparse  # noqa: F401
import contextlib  # noqa: F401
import copy  # noqa: F401
import hashlib  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import signal  # noqa: F401
import socket  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401
import tempfile  # noqa: F401
import types  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    isolated_host, one_claude_account, rt, s, scenario,
)
from test_agent_sandbox_contracts_08_telemetry import (  # noqa: F401
    short_dir,
)


# --- a start's allowed names, each answered by itself (tests/test_start_lookup.py has the scenarios in full) --------

def test_load_name_lookup_module(scenario):
    module = s.load_name_lookup_module()
    assert module is s.load_name_lookup_module()  # loaded once
    if scenario == "happy":
        assert module.look_up(["a.example.org"], getaddrinfo=lambda n, p, type=None: [(2, 1, 6, "", ("192.0.2.1", p))]) \
            == {"a.example.org": ["192.0.2.1"]}
    elif scenario == "sad":
        assert module.code_of(socket.gaierror(socket.EAI_NONAME, "x")) == "no_name"
    else:
        assert module.look_up([]) == {}


def test_unresolved_text(scenario):
    failed = {"pypi.org": {"error": "no_answer", "text": "no answer from the resolver"}}
    if scenario == "happy":
        assert s.unresolved_text(failed, 3, "in Podman's network") == \
            "Cannot resolve allowed host pypi.org in Podman's network: no answer from the resolver"
    elif scenario == "sad":
        assert "\x1b" not in s.unresolved_text({"a\x1b[2J": {"text": "x"}}, 1, "on this host")
    else:
        many = {f"n{i}.example.org": {"text": "t"} for i in range(10)}
        assert s.unresolved_text(many, 12, "on this host").startswith("10 of 12 allowed names") and "2 more" in \
            s.unresolved_text(many, 12, "on this host")


def test_checked_answer(scenario):
    if scenario == "happy":
        assert s.checked_answer({"a.org": ["192.0.2.1", "192.0.2.1"]}, ["a.org"], "x") == {"a.org": ["192.0.2.1"]}
    elif scenario == "sad":
        for answer in ({}, {"a.org": ["accept;"]}, {"a.org": 5}, []):
            with pytest.raises(ValueError):
                s.checked_answer(answer, ["a.org"], "x")
    else:
        with pytest.raises(s.Unresolved) as failed:
            s.checked_answer({"a.org": [], "b.org": {"error": "bogus"}}, ["a.org", "b.org"], "x")
        assert failed.value.failed["a.org"]["error"] == "no_address" and failed.value.failed["b.org"]["error"] == "failed"


def test_without_traceback(scenario):
    if scenario == "happy":
        assert s.without_traceback(["Traceback (most recent call last):", '  File "<string>", line 1, in <module>',
                                    "    x()", "ValueError: boom"]) == ["ValueError: boom"]
    elif scenario == "sad":
        assert s.without_traceback([]) == []
    else:
        assert s.without_traceback(["Error: image not known", "    indented"]) == ["Error: image not known", "    indented"]


def test_required_hosts(scenario):
    if scenario == "happy":
        assert s.required_hosts(s.parse_args(["claude"])) == s.PROVIDERS["claude"]
    elif scenario == "sad":
        assert s.required_hosts(s.parse_args(["claude", "--offline"])) == []
    else:
        assert s.required_hosts(s.parse_args(["claude", "--no-provider-defaults"])) == []


def test_resolved_later(scenario):
    if scenario == "happy":
        assert s.resolved_later(s.parse_args(["claude"]))
    elif scenario == "sad":
        assert not s.resolved_later(s.parse_args(["claude", "--ask", "off"]))
    else:
        assert s.resolved_later(s.parse_args(["claude", "--ask", "off", "--egress-all-allow"]))


def test_host_resolves(scenario):
    if scenario == "happy":
        assert s.host_resolves(["a.org"], lambda names, **kw: {"a.org": ["192.0.2.1"]}) == {"a.org": ["192.0.2.1"]}
    elif scenario == "sad":
        def broken(names, **kw):
            raise RuntimeError("no")
        assert s.host_resolves(["a.org"], broken) is None
    else:
        assert s.host_resolves(["a.org"], lambda names, **kw: {"a.org": {"error": "no_name"}}) == {}


def test_no_dns_text(scenario):
    exc = s.Unresolved({}, {"a.org": {"error": "no_answer", "text": "t"}}, "in Podman's network")
    if scenario == "happy":
        assert "This host resolves them (a.org: 192.0.2.1)" in s.no_dns_text(exc, "podman", {"a.org": ["192.0.2.1"]})
    elif scenario == "sad":
        assert "could not be asked" in s.no_dns_text(exc, "podman", None)
    else:
        vpn = s.Unresolved({}, exc.failed, "through the VPN")
        assert "VPN's resolvers" in s.no_dns_text(vpn, "podman", None)


def test_required_refusal(scenario):
    failed = {"api.openai.com": {"error": "no_name" if scenario == "sad" else "no_answer", "text": "words"}}
    exc = s.Unresolved({"pypi.org": ["192.0.2.1"]} if scenario != "edge" else {}, failed, "on this host")
    text = s.required_refusal(s.parse_args(["codex"]), exc, ["api.openai.com"])
    assert text.startswith("The start is refused: 1 name it cannot work without does not resolve on this host:")
    assert "  api.openai.com: words" in text
    assert ("DNS filter" in text) == (scenario == "sad")


def test_unresolved_names(scenario):
    nl = s.load_name_lookup_module()
    said = []
    if scenario == "happy":
        a = s.parse_args(["codex", "--allow-host", "pypi.org"])
        found = s.unresolved_names(a, s.Unresolved({h: ["192.0.2.1"] for h in s.PROVIDERS["codex"]},
                                                   {"pypi.org": nl.failure("no_answer")}, "x"), say=said.append)
        assert set(found) == set(s.PROVIDERS["codex"]) and a.pending_hosts == ["pypi.org"] and len(said) == 1
    elif scenario == "sad":
        a = s.parse_args(["codex"])
        with pytest.raises(ValueError, match="cannot work without"):
            s.unresolved_names(a, s.Unresolved({}, {"api.openai.com": nl.failure("no_name")}, "x"), say=said.append)
    else:
        a = s.parse_args(["codex", "--allow-host", "gone.example.org"])
        s.unresolved_names(a, s.Unresolved({h: ["192.0.2.1"] for h in s.PROVIDERS["codex"]},
                                           {"gone.example.org": nl.failure("no_name")}, "x"), say=said.append)
        assert not getattr(a, "pending_hosts", None) and "does not exist" in said[0]


def test_load_endcause_module(scenario):
    module = s.load_endcause_module()
    assert module is s.load_endcause_module()
    if scenario == "happy":
        assert module.at_end(0)["ended_by"] == "agent-exit"
    elif scenario == "sad":
        assert module.at_end(None)["ended_by"] == "unknown"
    else:
        assert module.explain(None)["ended_by"] == "unknown"


def test_check_required_lookup(scenario):
    a = s.parse_args(["codex"])
    if scenario == "happy":
        s.check_required_lookup(a, lambda names: {n: ["192.0.2.1"] for n in names})
    elif scenario == "sad":
        def failing(names):
            raise s.Unresolved({}, {names[0]: {"error": "no_name", "text": "the name does not exist"}}, "x")
        with pytest.raises(ValueError, match="cannot work without"):
            s.check_required_lookup(a, failing)
    else:
        s.check_required_lookup(s.parse_args(["codex", "--offline"]), lambda names: 1 / 0)


def test_note_start_error(scenario, tmp_path):
    path = tmp_path / "start-error.txt"
    if scenario == "happy":
        s.note_start_error("The start is refused: x", {"SANDBOX_AI_START_ERROR": str(path)})
        assert path.read_text() == "The start is refused: x"
    elif scenario == "sad":
        s.note_start_error("x", {"SANDBOX_AI_START_ERROR": "relative.txt"})  # never a relative path
        assert not Path("relative.txt").exists()
    else:
        (tmp_path / "target").write_text("kept")
        path.symlink_to(tmp_path / "target")
        s.note_start_error("x", {"SANDBOX_AI_START_ERROR": str(path)})  # never through a link
        assert (tmp_path / "target").read_text() == "kept"


def test_say_last_words(scenario, tmp_path, monkeypatch, capsys):
    endcause = s.load_endcause_module()
    monkeypatch.setattr(endcause, "user_session_state", lambda runner=None: {"system": "running", "user": "stopping"})
    monkeypatch.setattr(s, "END_RECORD", {"run": "r1", "dir": str(tmp_path), "runtime": None})
    if scenario == "happy":
        s.say_last_words(signal.SIGHUP)
        assert "agent-sandbox: the supervisor got SIGHUP (its parent: " in capsys.readouterr().err
        assert endcause.read_record(tmp_path, endcause.LAST_WORDS, run="r1")["user"] == "stopping"
    elif scenario == "sad":
        s.say_last_words(signal.SIGINT)  # Ctrl-C is the human's own: no last words
        assert not (tmp_path / endcause.LAST_WORDS).exists()
    else:
        s.say_last_words(signal.SIGTERM)
        s.say_last_words(signal.SIGHUP)  # said once per run
        assert capsys.readouterr().err.count("the supervisor got") == 1


def test_note_run_start(scenario, tmp_path, monkeypatch):
    endcause = s.load_endcause_module()
    monkeypatch.setattr(s, "END_RECORD", {})
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    directory = s.load_sessions_module().session_dir("q1")
    a = s.parse_args(["claude"])
    a.run_id, a.start_id = "run-1", "q1" if scenario != "sad" else None
    if scenario == "happy":
        directory.mkdir(parents=True)
    with contextlib.ExitStack() as cleanup:
        s.note_run_start(a, cleanup)
        assert s.END_RECORD["run"] == "run-1" and a.start_facts["run"] == "run-1"
        facts = endcause.read_record(directory, endcause.END_FACTS, run="run-1")
        if scenario == "happy":
            assert facts["pid"] == os.getpid() and s.END_RECORD["dir"] == str(directory)
        else:  # no start's directory (a run that keeps nothing, one not made yet): nothing written, nowhere else
            assert facts is None and s.END_RECORD["dir"] is None
    assert s.END_RECORD == {}  # the run is over: a later run's signal is not this one's


def test_start_end_watch(scenario, monkeypatch):
    a = s.parse_args(["claude"])
    if scenario == "happy":
        monkeypatch.setattr(s, "local_engine", lambda a: True)
        watch = s.start_end_watch(a, types.SimpleNamespace(protected={4242}))
        try:
            assert watch.locate() == 4242
        finally:
            watch.stop()
    elif scenario == "sad":
        monkeypatch.setattr(s, "local_engine", lambda a: False)  # macOS, --podman-url: not this kernel's processes
        assert s.start_end_watch(a) is None
    else:
        monkeypatch.setattr(s, "local_engine", lambda a: True)
        assert s.start_end_watch(s.parse_args(["claude", "--offline"])) is None  # no network: no helper


def test_pod_gone(scenario, monkeypatch):
    a = s.parse_args(["claude"])
    answer = {"happy": 1, "sad": 125, "edge": 0}[scenario]
    monkeypatch.setattr(s.subprocess, "run", lambda *args, **kw: subprocess.CompletedProcess(args, answer, b"", b""))
    assert s.pod_gone(a, "sbx-q1") == ("sbx-q1" if scenario == "happy" else None)  # Podman's failure is no "gone"


# --- other agents in a run with --llm (tests/test_agents_with_llm.py has the whole behaviour) ------------------------

@pytest.fixture
def llm_endpoints(tmp_path, monkeypatch):
    """An LLM store with lm (LM Studio, this host's loopback) and plain (OpenAI-compatible, no Messages API)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    llm = s.load_llm_module()
    llm.save_store({"version": 1, "endpoints": {
        "lm": {"kind": "lmstudio", "url": "http://127.0.0.1:1234", "model": "m1"},
        # (translate never: no API translation either, so Claude Code cannot use it)
        "plain": {"kind": "openai-compatible", "url": "http://127.0.0.1:8000", "model": "m1", "translate": "never"}}})
    work = tmp_path / "w"
    work.mkdir()
    return lambda *argv: s.parse_args([*argv, "--workspace", str(work)])


def test_llm_for(scenario):
    if scenario == "happy":
        assert s.llm_for(s.parse_args(["claude", "--llm-for", "codex=m2", "--llm-for", "qwen=provider"])) == \
            {"codex": "m2", "qwen": "provider"}
    elif scenario == "sad":
        with pytest.raises(ValueError, match="AGENT=MODEL"):
            s.llm_for(s.parse_args(["claude", "--llm-for", "codex"]))
    else:
        with pytest.raises(ValueError, match="given twice"):
            s.llm_for(s.parse_args(["claude", "--llm-for", "codex=a", "--llm-for", "codex=b"]))


def test_check_llm_for(scenario, llm_endpoints):
    if scenario == "happy":
        assert s.check_llm_for(llm_endpoints("claude", "--llm", "lm", "--helper", "codex", "--llm-for",
                                             "codex=m2")) == {"codex": "m2"}
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no --llm"):
            s.check_llm_for(llm_endpoints("claude", "--helper", "codex", "--llm-for", "codex=m2"))
    else:
        assert s.check_llm_for(llm_endpoints("claude")) == {}


def test_ask_other_agent(scenario, monkeypatch):
    if scenario == "happy":
        monkeypatch.setattr(s, "OTHER_AGENT_QUESTION", lambda text, choices: "p")
        assert s.ask_other_agent("t", {"p": "x", "c": "y"}) == "p"
    elif scenario == "sad":
        monkeypatch.setattr(s, "OTHER_AGENT_QUESTION", None)
        monkeypatch.setattr(s.sys.stdin, "isatty", lambda: False, raising=False)
        assert s.ask_other_agent("t", {"p": "x"}) is None
    else:
        monkeypatch.setattr(s, "OTHER_AGENT_QUESTION", lambda text, choices: None)
        assert s.ask_other_agent("t", {}) is None


def test_provider_hosts_of(scenario):
    if scenario == "happy":
        assert s.provider_hosts_of("codex").startswith("api.openai.com")
    elif scenario == "sad":
        assert s.provider_hosts_of("goose") == "the provider of its --api-key"
    else:
        assert s.provider_hosts_of("nobody") == "the provider of its --api-key"


def test_other_agent_where(scenario, llm_endpoints):
    a = llm_endpoints("claude", "--llm", "lm", "--helper", "codex")
    if scenario == "happy":
        assert s.other_agent_where(a, "claude") == "local: lm:m1"
    elif scenario == "sad":
        assert s.other_agent_where(llm_endpoints("claude"), "claude").startswith("its provider: api.anthropic.com")
    else:
        a.other_agents_llm = {"codex": {"on": "provider"}}
        assert s.other_agent_where(a, "codex").startswith("its provider: api.openai.com")


def test_other_agent_llm(scenario, llm_endpoints, monkeypatch):
    monkeypatch.setattr(s, "OTHER_AGENT_QUESTION", lambda text, choices: None)
    if scenario == "happy":
        assert s.other_agent_llm(llm_endpoints("opencode", "--llm", "lm", "--helper", "codex"), "codex", "helper") \
            == {"on": "server", "llm": "lm:m1", "model": "m1"}
    elif scenario == "sad":
        with pytest.raises(ValueError, match="cannot be added to this run"):
            s.other_agent_llm(llm_endpoints("opencode", "--llm", "plain", "--helper", "claude"), "claude", "helper")
    else:
        with pytest.raises(ValueError, match="lives in the lead's own sandbox"):
            s.other_agent_llm(llm_endpoints("opencode", "--llm", "lm", "--with", "claude", "--llm-for",
                                            "claude=provider"), "claude", "companion")


def test_other_llm_options(scenario, llm_endpoints):
    if scenario == "happy":
        assert s.other_llm_options(llm_endpoints("claude", "--llm", "lm")) == ["--no-provider-defaults"]
    elif scenario == "sad":
        a = llm_endpoints("claude", "--llm", "lm")
        a.vpn_bypass_tcp = ["192.168.1.9:22"]
        assert "--vpn-bypass-tcp" not in s.other_llm_options(a), "only the way to the server"
    else:
        a = llm_endpoints("claude", "--llm", "lm", "--llm-param", "temperature=0.2")
        a.vpn_bypass_host_ports = True
        assert s.other_llm_options(a)[-1] == "--vpn-bypass-host-ports" and "temperature=0.2" in s.other_llm_options(a)


def test_helper_agent_options(scenario, llm_endpoints):
    a = llm_endpoints("opencode", "--llm", "lm")
    if scenario == "happy":
        assert s.helper_agent_options(a, "codex", "lm:m1", "helper-codex-1") == ["--profile", "sandbox-ai-llm"]
    elif scenario == "sad":
        assert s.helper_agent_options(a, "opencode", "lm:m1", "helper-opencode-1") == []
    else:
        assert s.helper_agent_options(a, "codex", "nobody:m1", "helper-codex-1") == ["--profile", "sandbox-ai-llm"]


def test_agents_models(scenario, llm_endpoints):
    if scenario == "happy":
        a = llm_endpoints("claude", "--llm", "lm", "--helper", "codex")
        a.other_agents_llm = {"codex": {"on": "server", "llm": "lm:m2", "model": "m2"}}
        assert [item["where"] for item in s.agents_models(a)] == ["local: lm:m1", "local: lm:m2"]
    elif scenario == "sad":
        a = llm_endpoints("claude")
        a.mcp_socket_dir = "/x"
        assert s.agents_models(a) == []
    else:
        assert s.agents_models(llm_endpoints("claude"))[0]["llm"] is None


def test_agents_live_where(scenario, llm_endpoints):
    if scenario == "happy":
        assert s.agents_live_where(llm_endpoints("claude", "--llm", "lm"), "claude") == "local: lm:m1"
    elif scenario == "sad":
        assert s.agents_live_where(llm_endpoints("claude", "--llm", "nobody"), "claude") is None
    else:
        assert s.agents_live_where(llm_endpoints("claude"), "codex").startswith("its provider")


def test_budget_text(scenario):
    if scenario == "happy":
        assert s.budget_text(5.0) == "5"
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.budget_text("x")
    else:
        assert s.budget_text(2.5) == "2.5"


def test_companion_llm_view(scenario, llm_endpoints):
    a = llm_endpoints("opencode", "--llm", "lm", "--with", "claude")
    if scenario == "happy":
        a.other_agents_llm = {"claude": {"on": "server", "llm": "lm:m2", "model": "m2"}}
        assert s.companion_llm_view(a, "claude").llm == "lm:m2"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="no agent --with"):
            s.companion_llm_view(a, "qwen")
    else:
        assert s.companion_llm_view(a, "claude").llm == "lm"


def test_companion_llm_environment(scenario, llm_endpoints):
    if scenario == "happy":
        a = llm_endpoints("opencode", "--llm", "lm", "--with", "claude")
        a.other_agents_llm = {"claude": {"on": "server", "llm": "lm:m1", "model": "m1"}}
        assert "ANTHROPIC_BASE_URL" in s.companion_llm_environment(a)
    elif scenario == "sad":
        a = llm_endpoints("qwen", "--llm", "lm", "--with", "goose")
        a.other_agents_llm = {"goose": {"on": "server", "llm": "lm:m2", "model": "m2"}}
        found = None
        try:
            found = s.companion_llm_environment(a)
        except ValueError as exc:
            assert "another value each" in str(exc)
        assert found is None or isinstance(found, dict)
    else:
        assert s.companion_llm_environment(llm_endpoints("opencode", "--llm", "lm")) == {}


def test_provider_agents(scenario, llm_endpoints):
    if scenario == "happy":
        assert s.provider_agents(llm_endpoints("claude", "--with", "codex")) == ["claude", "codex"]
    elif scenario == "sad":
        assert s.provider_agents(llm_endpoints("claude", "--llm", "lm", "--with", "codex")) == ["claude"]
    else:
        assert s.provider_agents(llm_endpoints("claude")) == ["claude"]


def test_member_document(scenario, tmp_path):
    document = {"version": 1, "agent": "opencode", "options": ["--dns", "--model", "x", "--qwen-enable", "web"],
                "agent_args": ["--continue"]}
    if scenario == "happy":
        found = s.member_document("/p", dict(document), s.parse_args(["codex", "--team-member", "t"]))
        assert found["options"] == ["--dns"] and found["agent"] == "codex" and found["agent_args"] == []
    elif scenario == "sad":
        found = s.member_document("/p", dict(document), s.parse_args(["qwen", "--team-member", "t"]))
        assert found["options"] == ["--dns", "--qwen-enable", "web"], "the member's own agent's features stay"
    else:
        found = s.member_document("/p", {"version": 1, "agent": "opencode"}, s.parse_args(["codex"]))
        assert found["options"] == [] and found["agent_args"] == []


def test_live_companion_arguments(scenario, llm_endpoints):
    if scenario == "happy":
        a = llm_endpoints("opencode", "--llm", "lm", "--with", "codex")
        a.other_agents_llm = {"codex": {"on": "server", "llm": "lm:m1", "model": "m1"}}
        assert s.live_companion_arguments(a, "codex") == ["--profile", "sandbox-ai-llm"]
    elif scenario == "sad":
        assert s.live_companion_arguments(llm_endpoints("opencode", "--with", "codex"), "codex") == []
    else:
        a = llm_endpoints("opencode", "--llm", "lm", "--with", "claude")
        assert s.live_companion_arguments(a, "claude") == []


# -- the browser's display: its X socket's abstract name held by its runtime (review 2026-11-28, revtb 1) -----------

def test_abstract_x_name(scenario):
    if scenario == "happy":
        assert rt.abstract_x_name(":42") == "\0/tmp/.X11-unix/X42"
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.abstract_x_name("host:0")
    else:
        with pytest.raises(ValueError):
            rt.abstract_x_name(":")


def test_hold_display_name(scenario):
    number = f":{700 + os.getpid() % 200}"
    guards, other = {}, {}
    try:
        if scenario == "happy":
            guard = rt.hold_display_name(number, guards)
            assert guards[number] is guard and rt.hold_display_name(number, guards) is guard, "held once"
        elif scenario == "sad":  # another holds it
            rt.hold_display_name(number, other)
            with pytest.raises(rt.DisplayTaken, match="holds the name of this display's X socket"):
                rt.hold_display_name(number, guards)
        else:  # a guard closed is bound again
            rt.hold_display_name(number, guards).close()
            assert rt.hold_display_name(number, guards).fileno() >= 0
    finally:
        for guard in [*guards.values(), *other.values()]:
            guard.close()


def test_prove_display(scenario, monkeypatch):
    number = f":{500 + os.getpid() % 200}"
    folder = Path(tempfile.mkdtemp(prefix="sai-x-", dir="/tmp"))
    monkeypatch.setattr(rt, "x_socket", lambda name: folder / f"X{name[1:]}")
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(folder / f"X{number[1:]}"))
    server.listen(2)
    guards = {}
    try:
        if scenario == "happy":
            rt.hold_display_name(number, guards)
            assert rt.prove_display(number, guards) is True
        elif scenario == "sad":  # not held: someone else's (or nobody's) name
            with pytest.raises(rt.DisplayTaken):
                rt.prove_display(number, guards)
        else:  # held, but Xvfb does not answer on its file socket
            server.close()
            rt.hold_display_name(number, guards)
            with pytest.raises(RuntimeError, match="Xvfb does not answer"):
                rt.prove_display(number, guards, timeout=0.2)
    finally:
        for guard in guards.values():
            guard.close()
        server.close()
        shutil.rmtree(folder, ignore_errors=True)


def test_tor_browser_record(scenario):
    if scenario == "happy":
        record = rt.tor_browser_record(9150)
        assert record["event"] == "tor-browser" and record["socks"] == "127.0.0.1:9150" and not record["inspected"]
    elif scenario == "sad":
        assert rt.tor_browser_record(None)["socks"] is None
    else:
        assert rt.tor_browser_record(9150)["note"].startswith("Tor Browser, not inspected")


# --- the day's new launcher functions (0.2.53): MCP servers of the harness, project files, mounts, option origins,
# the agents --with in terminals of their own, the values of a preset ----------------------------------------------------

def browser_args(**given):
    """A start whose harness drives Firefox (sandbox-browser, browser_mcp.py), as browser_session_files has it."""
    keys = dict(mcp=["radare2"], browser="firefox", browser_control="agent", browser_container={"name": "browser"})
    return argparse.Namespace(**{**keys, **given})


def test_stdio_mcp_names(scenario):
    """The --mcp servers (each once, in order), then sandbox-browser where the agent drives Firefox or Tor Browser."""
    if scenario == "happy":
        a = s.parse_args(["claude", "--mcp", "exec", "--mcp", "fetch", "--mcp", "exec"])
        assert s.stdio_mcp_names(a) == ["exec", "fetch"]
    elif scenario == "sad":  # no server, no browser: nothing for the harness to start
        assert s.stdio_mcp_names(s.parse_args(["claude"])) == []
        assert s.stdio_mcp_names(browser_args(mcp=None, browser="chromium")) == []
        assert s.stdio_mcp_names(browser_args(mcp=["exec"], browser_control="human")) == ["exec"]
    else:  # the browser's own comes last, once - also when it is named already
        assert s.stdio_mcp_names(browser_args()) == ["radare2", s.BROWSER_MCP]
        assert s.stdio_mcp_names(browser_args(mcp=None)) == [s.BROWSER_MCP]
        assert s.stdio_mcp_names(browser_args(mcp=[s.BROWSER_MCP, "x"])) == [s.BROWSER_MCP, "x"]


def test_mcp_tool_timeouts_of(scenario, monkeypatch):
    """Seconds one call of each named server may take: helpers' and teams' long wait, else the definition's
    tool_timeout (10..3600 seconds, an integer), else the default."""
    def defined(**servers):
        return argparse.Namespace(project_document=None, helper_definitions=servers)
    if scenario == "happy":
        a = defined(exec={"tool_timeout": 630}, plain={"image": "x"})
        names = ["exec", "plain", "helper-claude-12345678", "team-app"]
        assert s.mcp_tool_timeouts_of(a, names) == {"exec": 630, "plain": s.DEFAULT_MCP_TOOL_TIMEOUT,
                                                    "helper-claude-12345678": s.LONG_TOOL_TIMEOUT,
                                                    "team-app": s.LONG_TOOL_TIMEOUT}
    elif scenario == "sad":  # a value that is no wait counts as none; definitions that cannot be read the same
        for bad in (9, 3601, True, "630", 60.5, None, [630]):
            assert s.mcp_tool_timeouts_of(defined(exec={"tool_timeout": bad}), ["exec"]) == \
                {"exec": s.DEFAULT_MCP_TOOL_TIMEOUT}, bad
        assert s.mcp_tool_timeouts_of(defined(exec="not a definition"), ["exec"]) == {"exec": s.DEFAULT_MCP_TOOL_TIMEOUT}

        def unreadable(document=None):
            raise OSError("unreadable mcp.json")
        monkeypatch.setattr(s, "load_mcp_module", lambda: SimpleNamespace(definitions=unreadable))
        assert s.mcp_tool_timeouts_of(defined(), ["exec", "helper-x"]) == {"exec": s.DEFAULT_MCP_TOOL_TIMEOUT,
                                                                          "helper-x": s.LONG_TOOL_TIMEOUT}
    else:  # nothing named; the bounds themselves; the names' own order
        assert s.mcp_tool_timeouts_of(defined(), []) == {}
        a = defined(low={"tool_timeout": 10}, high={"tool_timeout": 3600}, mid={"tool_timeout": 100})
        found = s.mcp_tool_timeouts_of(a, ["high", "mid", "low"])
        assert found == {"high": 3600, "mid": 100, "low": 10} and list(found) == ["high", "mid", "low"]
        assert s.mcp_tool_timeouts_of(argparse.Namespace(), ["helper-x"]) == {"helper-x": s.LONG_TOOL_TIMEOUT}


def test_this_machine(scenario, monkeypatch):
    if scenario == "happy":
        monkeypatch.setattr(socket, "gethostname", lambda: "workstation")
        assert s.this_machine() == "this machine (workstation)"
    elif scenario == "sad":  # a host that cannot tell its name is "this machine" alone
        def refuse():
            raise OSError("no name")
        monkeypatch.setattr(socket, "gethostname", refuse)
        assert s.this_machine() == "this machine"
    else:  # control characters and blanks of the name are dropped, a long one cut at 64, an empty one is no name
        monkeypatch.setattr(socket, "gethostname", lambda: "a b\x1b[31m\nc" + "x" * 100)
        said = s.this_machine()
        assert said == "this machine (ab[31mc" + "x" * 57 + ")" and len(said) == len("this machine ()") + 64
        monkeypatch.setattr(socket, "gethostname", lambda: " \t\n")
        assert s.this_machine() == "this machine"


def project_file(folder, servers):
    file = folder / s.CONFIG_NAME
    file.write_text(json.dumps({"mcp_servers": servers}))
    return file


def test_unread_project_servers(scenario, tmp_path, monkeypatch):
    """(the project file, the missing names it defines) of a start that reads no project file; else (None, [])."""
    work = tmp_path / "work"
    work.mkdir()
    file = project_file(work, {"search": {"image": "x"}, "fetch": {"image": "y"}})
    a = argparse.Namespace(project_document=None, workspaces=[str(work)])
    if scenario == "happy":
        assert s.unread_project_servers(a, ["search", "nobody", "fetch"]) == (file, ["search", "fetch"])
    elif scenario == "sad":
        assert s.unread_project_servers(a, ["nobody"]) == (None, [])
        a.project_document = {"options": []}  # the start reads a project file: nothing is "unread"
        assert s.unread_project_servers(a, ["search"]) == (None, [])
        a.project_document = None
        for damaged in ("{not json", "[1, 2]", json.dumps({"mcp_servers": ["search"]}), json.dumps({"x": 1})):
            file.write_text(damaged)
            assert s.unread_project_servers(a, ["search"]) == (None, []), damaged
    else:  # no workspace, none given as a folder, a folder without the file; a first workspace of None is "."
        assert s.unread_project_servers(argparse.Namespace(), ["search"]) == (None, [])
        assert s.unread_project_servers(argparse.Namespace(workspaces=[]), ["search"]) == (None, [])
        empty = tmp_path / "empty"
        empty.mkdir()
        assert s.unread_project_servers(argparse.Namespace(workspaces=[str(empty)]), ["search"]) == (None, [])
        monkeypatch.chdir(work)
        path, named = s.unread_project_servers(argparse.Namespace(workspaces=[None]), ["fetch"])
        assert named == ["fetch"] and path == Path(".") / s.CONFIG_NAME
        assert s.unread_project_servers(a, []) == (None, [])


def test_project_fix(scenario, tmp_path, monkeypatch):
    """The choice of starting without --no-config for servers only the unread project file defines: its commands
    say whether the file must be trusted first."""
    work = tmp_path / "work"
    work.mkdir()
    file = project_file(work, {"search": {"image": "x"}, "fetch": {"image": "y"}})
    a = argparse.Namespace(project_document=None, workspaces=[str(work)], no_config=True)
    key = s.config_key(file)
    if scenario == "happy":  # a file you trusted: the start without --no-config is the whole fix
        monkeypatch.setattr(s, "trusted_configs",
                            lambda note=None: {str(key): hashlib.sha256(file.read_bytes()).hexdigest()})
        fix, named = s.project_fix(a, ["search", "nobody"])
        assert named == ["search"] and fix["id"] == f"project:{key}" and fix["choice"] == f"project:{key}"
        assert fix["verdict"] == "offered" and fix["commands"] == [] and not fix["terminal"]
        assert fix["options"] == {"add": [], "remove": [], "flags": ["--no-config"]}
        assert fix["missing"] == f"the MCP server search is defined by the project file {key}, which this start " \
                                 "does not read (--no-config)"
        assert "you trusted" in fix["title"]
    elif scenario == "sad":
        assert s.project_fix(argparse.Namespace(**{**vars(a), "no_config": False}), ["search"]) == (None, [])
        assert s.project_fix(a, ["nobody"]) == (None, [])
        a.project_document = {"options": []}
        assert s.project_fix(a, ["search"]) == (None, [])
        a.project_document = None

        def unreadable(path, limit=None):
            raise OSError("gone")
        monkeypatch.setattr(s, "read_config_bytes", unreadable)
        assert s.project_fix(a, ["search"]) == (None, [])
    else:  # not trusted (or changed since): trust it first, in its own command, on a terminal only; two servers
        monkeypatch.setattr(s, "trusted_configs", lambda note=None: {str(key): "0" * 64})
        fix, named = s.project_fix(a, ["fetch", "search"])
        assert named == ["fetch", "search"]
        assert fix["commands"] == [["sandbox-ai", "wizard", "trust", str(key)]] and fix["terminal"]
        assert fix["options"]["flags"] == ["--no-config"] and fix["security"] and fix["duration"] == "seconds"
        assert fix["missing"].startswith("the MCP servers fetch, search are defined by the project file")
        assert "are defined" in fix["missing"] and "trust it" in fix["title"]


def test_managed_source(scenario, tmp_path):
    """One of sandbox-ai's own folders in your HOME (~/sandbox-ai, up to four plain names deep, no link out of it)."""
    home = Path(os.environ["HOME"])
    base = home / "sandbox-ai"
    if scenario == "happy":
        assert s.managed_source("~/sandbox-ai/apks") == str(base / "apks")
        assert s.managed_source(str(base / "android" / "out")) == str(base / "android" / "out")
        assert s.managed_source(base / "a" / "b" / "c" / "d.1_x") == str(base / "a" / "b" / "c" / "d.1_x")
    elif scenario == "sad":  # the folder itself, other paths, odd names, too deep, a way out through ..
        for source in ("~/sandbox-ai", "~/sandbox-ai/", "~/other/apks", "/etc/passwd", "~/sandbox-aix/apks",
                       "~/sandbox-ai/.hidden", "~/sandbox-ai/-dash", "~/sandbox-ai/a b", "~/sandbox-ai/a/b/c/d/e",
                       "~/sandbox-ai/../x", "~/sandbox-ai/x/../../y", "~/sandbox-ai/" + "a" * 65, "~/sandbox-ai/a:b"):
            assert s.managed_source(source) is None, source
    else:  # not there yet is fine; a link put there to make a folder elsewhere is not; a link inside it is
        base.mkdir()
        (base / "inside").mkdir()
        (base / "linked").symlink_to(base / "inside")
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        (base / "escape").symlink_to(elsewhere)
        assert s.managed_source("~/sandbox-ai/not-yet/sub") == str(base / "not-yet" / "sub")
        assert s.managed_source("~/sandbox-ai/linked/more") == str(base / "linked" / "more")
        assert s.managed_source("~/sandbox-ai/escape") is None
        assert s.managed_source("~/sandbox-ai/escape/made") is None


def test_mount_fix(scenario):
    """A --mount source that is not there: a folder is made (sandbox-ai folder create); a name that reads like a
    file's is shown, not made."""
    home = Path(os.environ["HOME"])
    if scenario == "happy":
        fix = s.mount_fix("~/data:/mnt/data:ro", "~/data", "/mnt/data")
        path = str(home / "data")
        assert fix["id"] == f"folder:{path}" and fix["verdict"] == "offered" and fix["duration"] == "seconds"
        assert fix["commands"] == [["sandbox-ai", "folder", "create", "--", path]]
        assert fix["missing"] == f"the folder {path} of --mount ~/data:/mnt/data:ro is not there"
    elif scenario == "sad":  # a file's name on either side, or a dot file: yours to say, so only shown
        for value, source, dest in (("~/data.json:/mnt/d:ro", "~/data.json", "/mnt/d"),
                                    ("~/.npmrc:/mnt/n:ro", "~/.npmrc", "/mnt/n"),
                                    ("~/data:/mnt/d.json:ro", "~/data", "/mnt/d.json")):
            fix = s.mount_fix(value, source, dest)
            assert fix["verdict"] == "manual" and "yours to say" in fix["why"], value
            assert fix["commands"] == [["mkdir", "-p", str(home / source[2:])]]
            assert fix["missing"].endswith(f"of --mount {value} is not there") and "the folder" not in fix["missing"]
    else:  # control characters of the value are escaped in what is said; a Path source is taken as well
        fix = s.mount_fix("~/x\x1b[0m:/mnt/x:ro", Path("~/x\x1b[0m"), "/mnt/x")
        assert "\x1b" not in fix["missing"] and "\\x1b" in fix["missing"]
        assert s.mount_fix("v", "relative", "/mnt/x")["name"] == os.path.abspath("relative")


def test_mount_there(scenario, tmp_path):
    """True when the source of a --mount is there, False when only that is missing; any other refusal is raised."""
    folder = tmp_path / "there"
    folder.mkdir()
    if scenario == "happy":
        assert s.mount_there(f"{folder}:/mnt/x:ro") is True
    elif scenario == "sad":
        assert s.mount_there(f"{tmp_path / 'absent'}:/mnt/x:ro") is False
    else:  # a refusal that is none of the missing source stays one
        with pytest.raises(ValueError, match="give SRC:DEST"):
            s.mount_there("no-colons")
        with pytest.raises(ValueError, match="Mount destinations must be under"):
            s.mount_there(f"{folder}:/etc:ro")
        with pytest.raises(ValueError, match="ro or rw|ro|rw"):
            s.mount_there(f"{folder}:/mnt/x:xx")


def test_option_origin(scenario):
    """Where the start got an option, in words, for a refusal that names it."""
    if scenario == "happy":
        a = argparse.Namespace(typed_tokens=["claude", "--probe", "--state-dir=/s"], project_document=None)
        assert s.option_origin(a, "--probe") == "the start's own options"
        assert s.option_origin(a, "--state-dir") == "the start's own options"
        short = argparse.Namespace(typed_tokens=["claude", "-p"])  # a short form counts as its long one
        assert s.option_origin(short, "--probe") == "the start's own options"
    elif scenario == "sad":  # nothing is known of where it came from: the start's own options
        assert s.option_origin(argparse.Namespace(), "--probe") == "the start's own options"
        a = argparse.Namespace(typed_tokens=["claude"], start_tokens=["claude"], mode=None)
        assert s.option_origin(a, "--probe") == "the start's own options"
        after = argparse.Namespace(typed_tokens=["claude", "--", "--probe"])  # the agent's own arguments, not ours
        assert s.option_origin(after, "--probe") == "the start's own options"
    else:  # the project file, a preset, the security mode
        project = argparse.Namespace(typed_tokens=["claude"], project_config="/p/.sandbox-ai.json",
                                     project_document={"options": ["--state-dir", "/s", "--probe"]})
        assert s.option_origin(project, "--probe") == "the project file /p/.sandbox-ai.json"
        project.project_config = None
        assert s.option_origin(project, "--state-dir") == "the project file"
        preset = argparse.Namespace(typed_tokens=["claude", "--preset", "web"], project_document=None,
                                    start_tokens=["claude", "--preset", "web", "--probe"])
        assert s.option_origin(preset, "--probe") == "the preset web"
        mode = argparse.Namespace(typed_tokens=["claude"], start_tokens=["claude"], mode="paranoid")
        assert s.option_origin(mode, "--no-proxy") == "the security mode paranoid"
        assert s.option_origin(argparse.Namespace(typed_tokens=["claude"], mode="a\x1bb"), "--x") == \
            "the security mode a\\x1bb"


def test_given_from(scenario):
    if scenario == "happy":
        a = argparse.Namespace(typed_tokens=["claude", "--probe", "--state-dir", "/s"])
        assert s.given_from(a, "--probe", "--state-dir") == \
            "--probe (from the start's own options), --state-dir (from the start's own options)"
    elif scenario == "sad":
        assert s.given_from(argparse.Namespace()) == ""
    else:  # each option its own origin
        a = argparse.Namespace(typed_tokens=["claude", "--probe"], project_config="/p/.sandbox-ai.json",
                               project_document={"options": ["--state-dir", "/s"]})
        assert s.given_from(a, "--probe", "--state-dir") == \
            "--probe (from the start's own options), --state-dir (from the project file /p/.sandbox-ai.json)"
        assert s.given_from(a, "--state-dir") == "--state-dir (from the project file /p/.sandbox-ai.json)"


def tabs_args(*argv, **given):
    """A start in a session (tmux's sockets in a folder of its own), where the agents --with get terminals."""
    a = s.parse_args(list(argv))
    a.tmux_socket_dir = Path("/tmp/sai-contract-tabs")
    for name, value in given.items():
        setattr(a, name, value)
    return a


def test_companion_tabs_on(scenario):
    """tmux runs, the sandbox runs its agent (no --binary, probe, MCP socket or helper) and no --no-companion-tabs."""
    if scenario == "happy":
        assert s.companion_tabs_on(tabs_args("claude", "--with", "qwen")) is True
        assert s.companion_tabs_on(s.parse_args(["claude", "--with", "qwen", "--tmux"])) is True  # this terminal's
    elif scenario == "sad":
        assert s.companion_tabs_on(tabs_args("claude", "--with", "qwen", "--no-companion-tabs")) is False
        assert s.companion_tabs_on(s.parse_args(["claude", "--with", "qwen", "--no-tmux"])) is False
        assert s.companion_tabs_on(tabs_args("claude", "--with", "qwen", "--probe")) is False
        assert s.companion_tabs_on(tabs_args("claude", "--with", "qwen", "--binary", "/bin/true")) is False
    else:  # an MCP socket folder (the start serves MCP) and a helper of another start have none; a helper runs its agent
        assert s.companion_tabs_on(tabs_args("claude", "--with", "qwen", mcp_socket_dir=Path("/tmp/m"))) is False
        assert s.companion_tabs_on(tabs_args("claude", "--with", "qwen", helper_of="lead")) is False
        assert s.companion_tabs_on(tabs_args("claude", "--with", "qwen", tmux_socket_dir=None)) is False
        assert s.companion_tabs_on(argparse.Namespace(probe=False, binary=None, tmux=True)) is True


def test_companion_tab_agents(scenario):
    if scenario == "happy":  # in their order, each once, never the lead itself
        a = tabs_args("claude", "--with", "qwen,codex,qwen,claude")
        assert s.companion_tab_agents(a) == ["qwen", "codex"]
    elif scenario == "sad":
        assert s.companion_tab_agents(tabs_args("claude", "--with", "qwen", "--no-companion-tabs")) == []
        assert s.companion_tab_agents(s.parse_args(["claude", "--with", "qwen", "--no-tmux"])) == []
    else:
        assert s.companion_tab_agents(tabs_args("claude")) == []


def test_companion_tab_view(scenario, monkeypatch):
    """The start as the companion's own interactive start sees it: its own program, never the lead's --binary."""
    if scenario == "happy":
        a = tabs_args("claude", "--with", "qwen", "--model", "opus", "--mcp", "exec")
        view = s.companion_tab_view(a, "qwen")
        assert view.agent == "qwen" and view.companion_of == "claude" and view.binary is None
        assert view.model is None and view.mcp == ["exec"] and view.companions == []
        assert a.agent == "claude" and a.binary is None, "the start itself is left as it was"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="is no agent --with of this start"):
            s.companion_tab_view(tabs_args("claude", "--with", "qwen"), "codex")
    else:  # the lead's --binary is not the companion's; in a run with --llm the view is the one on its model
        a = tabs_args("claude", "--with", "qwen", binary="/opt/claude")
        assert s.companion_tab_view(a, "qwen").binary is None and a.binary == "/opt/claude"
        seen = []

        def llm_view(start, agent):
            seen.append(agent)
            return SimpleNamespace(binary="/opt/x", agent=agent)
        monkeypatch.setattr(s, "companion_llm_view", llm_view)
        b = tabs_args("claude", "--with", "qwen")
        b.llm = "macbook"
        view = s.companion_tab_view(b, "qwen")
        assert seen == ["qwen"] and view.binary is None and view.agent == "qwen"


def test_companion_tab_command(scenario):
    """The companion's interactive program as its own start would run it; Codex without a login signs in first."""
    a = tabs_args("claude", "--with", "qwen,codex", "--mcp", "exec")
    if scenario == "happy":
        command = s.companion_tab_command(a, "qwen")
        assert command[0] == "qwen" and all(isinstance(word, str) for word in command)
        assert command == s.agent_command(s.companion_tab_view(a, "qwen"), "qwen")
        assert s.companion_tab_command(a, "qwen", "/host/bin/qwen")[0] == "/host/bin/qwen"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="is no agent --with"):
            s.companion_tab_command(a, "opencode")
    else:  # Codex has no login in this sandbox: the device sign-in first, then its own command in the same shell line
        command = s.companion_tab_command(a, "codex", "/host/bin/codex")
        assert command[:2] == ["/bin/sh", "-c"] and command[-len(command[3:]):] == command[3:]
        script, rest = command[2], command[3:]
        assert "device sign-in starts now" in script and script.rstrip().endswith('exec "$0" "$@"')
        assert rest[0] == "/host/bin/codex" and any(word.startswith("mcp_servers.exec.") for word in rest)


def test_companion_tabs(scenario):
    """[[agent, command]] for the guard, a command each; the host's programs where Bubblewrap resolved them."""
    if scenario == "happy":
        a = tabs_args("claude", "--with", "qwen,opencode")
        found = s.companion_tabs(a)
        assert [agent for agent, _ in found] == ["qwen", "opencode"]
        assert found == [[agent, s.companion_tab_command(a, agent)] for agent in ("qwen", "opencode")]
    elif scenario == "sad":
        assert s.companion_tabs(tabs_args("claude", "--with", "qwen", "--no-companion-tabs")) == []
        assert s.companion_tabs(tabs_args("claude")) == []
    else:  # BINARIES names some: those get their path, the others their name on PATH
        a = tabs_args("claude", "--with", "qwen,opencode")
        found = dict(s.companion_tabs(a, {"qwen": "/host/bin/qwen", "claude": "/host/bin/claude"}))
        assert found["qwen"][0] == "/host/bin/qwen" and found["opencode"][0] == "opencode"
        assert s.companion_tabs(a, {}) == s.companion_tabs(a, None) == s.companion_tabs(a)


def test_companion_tabs_note(scenario):
    if scenario == "happy":
        a = tabs_args("claude", "--with", "qwen,codex", start_name="web")
        assert s.companion_tabs_note(a) == (
            "the agents --with each have a terminal of their own: sandbox-ai attach web --agent qwen; "
            "sandbox-ai attach web --agent codex (the app: a tab of its own; --no-companion-tabs: none)")
    elif scenario == "sad":  # no terminals of their own, nothing to say
        assert s.companion_tabs_note(tabs_args("claude")) is None
        assert s.companion_tabs_note(tabs_args("claude", "--with", "qwen", "--no-companion-tabs")) is None
    else:  # a start in this terminal: windows of its tmux session; a session without a name says NAME
        a = s.parse_args(["claude", "--with", "qwen,codex", "--tmux"])
        assert s.companion_tabs_note(a) == ("the agents --with each have a window of their own in this tmux session "
                                            "(Ctrl-b n: qwen, codex)")
        assert "sandbox-ai attach NAME --agent qwen" in s.companion_tabs_note(tabs_args("claude", "--with", "qwen"))
        assert "attach a_b --agent" in s.companion_tabs_note(tabs_args("claude", "--with", "qwen", start_name="a_b")), \
            "a name is said as it is when it is printable"
        assert "\x1b" not in s.companion_tabs_note(tabs_args("claude", "--with", "qwen", start_name="a\x1bb"))


def needing(*unset, preset="web"):
    return s.load_presets_module().NeedsValues(f"the preset {preset} needs values", preset, unset)


def test_preset_value_fixes(scenario):
    """One fix of the human's own per value nobody gave: the start's command line with --preset-value NAME=VALUE."""
    host = ("host", {"label": "Host", "hint": "an address", "kind": "host"})
    if scenario == "happy":
        (fix,) = s.preset_value_fixes(needing(host), ["claude", "--preset", "web", "--fix", "--", "task"])
        assert fix["id"] == "value:host" and fix["kind"] == "value" and fix["verdict"] == "manual"
        assert fix["missing"] == "the preset web needs Host" and fix["title"] == "give it: --preset-value host=VALUE"
        assert fix["commands"] == [["sandbox-ai", "claude", "--preset", "web", "--preset-value", "host=VALUE",
                                    "--", "task"]]
        assert fix["why"] == "only you can say it (an address); a start on a terminal asks for it"
    elif scenario == "sad":
        assert s.preset_value_fixes(needing(), ["claude", "--preset", "web"]) == []
    else:  # no label or hint: the name; hint-less why; several values: one fix each, one command; escapes; the fix
        # options leave
        port = ("port", {"kind": "port"})
        found = s.preset_value_fixes(needing(port, ("x", {"label": "A\x1b[0m"})), ["claude", "-fx", "-fo", "mcp:x",
                                                                                    "--preset", "web"])
        assert [item["id"] for item in found] == ["value:port", "value:x"]
        assert found[0]["missing"] == "the preset web needs port" and found[0]["why"] == \
            "only you can say it; a start on a terminal asks for it"
        assert "\x1b" not in found[1]["missing"]
        # (one command gives them all, with the first: one per value was refused again for the others - review
        # 2026-12-02 r2-8)
        assert found[0]["commands"] == [["sandbox-ai", "claude", "--preset", "web", "--preset-value", "port=VALUE",
                                         "--preset-value", "x=VALUE"]]
        assert found[1]["commands"] == [] and s.FIXES.block(found) == [
            "sandbox-ai claude --preset web --preset-value port=VALUE --preset-value x=VALUE"]


def test_plan_beside_values(scenario, monkeypatch):
    """What the start lacks besides the values, looked at with a stand-in for each: ([fixes], mode) or ([], None)."""
    seen = []
    plan = {"fixes": [{"id": "image:x"}], "mode": "normal"}

    def fake_launch(argv):
        seen.append(argv)
        print(json.dumps(plan))
        return 0
    monkeypatch.setattr(s, "launch", fake_launch)
    unset = needing(("host", {"kind": "host"}), ("port", {"kind": "port"}), ("note", {}))
    if scenario == "happy":
        argv = ["claude", "--preset", "web", "--fix", "--dry-run", "--", "task"]
        assert s.plan_beside_values(unset, argv) == ([{"id": "image:x"}], "normal")
        assert seen == [["claude", "--preset", "web", "--preset-value", "host=192.0.2.1", "--preset-value",
                         "port=8080", "--preset-value", "note=VALUE", "--fix-plan", "--", "task"]]
    elif scenario == "sad":  # a value no stand-in can be made for; a start that is refused; one that fails to answer
        assert s.plan_beside_values(needing(("pw", {"kind": "secret"})), ["claude"]) == ([], None) and seen == []
        plan_status = {"code": 1}
        monkeypatch.setattr(s, "launch", lambda argv: (print(json.dumps(plan)), plan_status["code"])[1])
        assert s.plan_beside_values(unset, ["claude"]) == ([], None)

        def exits(argv):
            raise SystemExit(2)
        monkeypatch.setattr(s, "launch", exits)
        assert s.plan_beside_values(unset, ["claude"]) == ([], None)
        monkeypatch.setattr(s, "launch", lambda argv: (print("no json"), 0)[1])
        assert s.plan_beside_values(unset, ["claude"]) == ([], None)
    else:  # no mode in the plan; nothing of the probe reaches this terminal's output
        plan.pop("mode")
        assert s.plan_beside_values(needing(("host", {})), ["claude", "-fx"]) == ([{"id": "image:x"}], None)
        assert seen[0] == ["claude", "-fx", "--preset-value", "host=VALUE", "--fix-plan"] or \
            seen[0] == ["claude", "--preset-value", "host=VALUE", "--fix-plan"]


def test_preset_values_asked(scenario, monkeypatch, capsys):
    """The values of a preset asked on a terminal, one question each, put into the command line; --fix-plan and
    --dry-run say the plan; without a terminal (or with an empty answer) the refusal ends with the commands."""
    monkeypatch.setattr(s, "plan_beside_values", lambda exc, argv: ([], None))
    host = ("host", {"label": "Host", "hint": "an address", "kind": "host"})
    unset = needing(host, ("port", {"kind": "port"}))
    answers = iter(["10.0.0.7", " 8080 "])
    if scenario == "happy":
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)
        monkeypatch.setattr("builtins.input", lambda: next(answers))
        argv, status = s.preset_values_asked(unset, ["claude", "--preset", "web", "--", "task"])
        assert status is None
        assert argv == ["claude", "--preset", "web", "--preset-value", "host=10.0.0.7", "--preset-value",
                        "port=8080", "--", "task"]
        asked = capsys.readouterr().err
        assert "the preset web needs Host (an address)" in asked and "agent-sandbox: host: " in asked
        assert "the preset web needs port" in asked
    elif scenario == "sad":
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: False)
        with pytest.raises(ValueError) as exc:
            s.preset_values_asked(unset, ["claude", "--preset", "web"])
        text = str(exc.value)
        assert "the preset web needs values" in text and "sandbox-ai claude --preset web --preset-value host=VALUE" in text
        # on a terminal an empty answer, or the end of the input, is a refusal too - no value is guessed
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)
        monkeypatch.setattr("builtins.input", lambda: "  ")
        with pytest.raises(ValueError, match="needs values"):
            s.preset_values_asked(unset, ["claude", "--preset", "web"])

        def eof():
            raise EOFError
        monkeypatch.setattr("builtins.input", eof)
        with pytest.raises(ValueError, match="--preset-value host=VALUE"):
            s.preset_values_asked(unset, ["claude", "--preset", "web"])
    else:  # a plan or a dry run prints JSON and asks nothing - also on a terminal; an option after "--" is the agent's
        monkeypatch.setattr(s.FIXES, "on_terminal", lambda: True)
        monkeypatch.setattr("builtins.input", lambda: pytest.fail("asked on a plan"))
        argv = ["claude", "--preset", "web", "--fix-plan"]
        assert s.preset_values_asked(unset, argv) == (argv, 0)
        plan = json.loads(capsys.readouterr().out)
        assert [item["id"] for item in plan["fixes"]] == ["value:host", "value:port"] and plan["mode"] == s.MODES.DEFAULT
        with pytest.raises(ValueError, match="needs values") as exc:
            s.preset_values_asked(unset, ["claude", "--preset", "web", "--dry-run"])
        assert exc.value is not None
        said = json.loads(capsys.readouterr().out)
        assert said["refused"] == "the preset web needs values" and len(said["fixes"]) == 2
        # "--fix-plan" after the "--" belongs to the agent: this is a start that asks
        monkeypatch.setattr("builtins.input", lambda: next(answers))
        argv, status = s.preset_values_asked(needing(host), ["claude", "--", "--fix-plan"])
        assert argv == ["claude", "--preset-value", "host=10.0.0.7", "--", "--fix-plan"] and status is None


def test_mcp_error_text(scenario):
    """What a failed tool call says, for its MCP log record: an error's "CODE: MESSAGE", else the text of a result."""
    if scenario == "happy":
        assert rt.mcp_error_text({"error": {"code": -32000, "message": "Failed to open file"}}) == \
            "-32000: Failed to open file"
        answer = {"result": {"isError": True, "content": [{"type": "text", "text": "no such\nfile  here"},
                                                         {"type": "image"}, {"type": "text", "text": "again"}]}}
        assert rt.mcp_error_text(answer) == "no such file here again"
    elif scenario == "sad":  # nothing that says why
        for message in (None, "text", [], {}, {"result": {}}, {"result": {"content": "x"}}, {"result": {"content": []}},
                        {"error": {}}, {"error": "x"}, {"result": {"content": [1, {}]}},
                        {"error": {"message": "  \n "}}):
            assert rt.mcp_error_text(message) is None, message
    else:  # a boolean is no code; the text is bounded, escaped and redacted
        assert rt.mcp_error_text({"error": {"code": True, "message": "boom"}}) == "boom"
        assert rt.mcp_error_text({"error": {"code": 5}}) == "error 5", "a code alone is still said, without a dangling colon"
        assert rt.mcp_error_text({"error": {"message": "a\x1b[31m b"}}) == "a%1B[31m b"
        long = rt.mcp_error_text({"error": {"code": 1, "message": "x" * 5000}})
        assert long == "1: " + "x" * (rt.MCP_WHY_TEXT - 3)
        secret = "ghp_" + "Z" * 36
        said = rt.mcp_error_text({"error": {"message": f"clone failed with {secret}"}})
        assert secret in said  # (a record: as it was with redact_activity off, the default)
        rt.set_activity_redaction(True)
        try:
            said = rt.mcp_error_text({"error": {"message": f"clone failed with {secret}"}})
            assert secret not in said and said.startswith("clone failed with")  # on: masked
        finally:
            rt.set_activity_redaction(False)
        many = {"result": {"content": [{"text": f"l{n}"} for n in range(30)]}}
        assert rt.mcp_error_text(many).split() == [f"l{n}" for n in range(20)], "at most twenty parts"


def test_companion_lines(scenario):
    """[(agent, shell line)]: the command, then what it said and a shell in its terminal; damaged entries are left out."""
    if scenario == "happy":
        (found,) = rt.companion_lines([["qwen", ["qwen", "--flag", "a b"]]])
        assert found[0] == "qwen"
        assert found[1] == ("qwen --flag 'a b'; printf '\\nagent-sandbox: qwen exited (status %s); type qwen to start "
                            "it again, exit closes this terminal\\n' \"$?\"; exec bash")
    elif scenario == "sad":
        damaged = [["bad name", ["x"]], ["Upper", ["x"]], ["1st", ["x"]], ["qwen", []], ["pi", "pi"], ["x"], "xy",
                   ["claude", ["claude", 1]], [["a"], ["x"]], None, 5, {"qwen": ["qwen"]}, ["a", ["x"], "extra"],
                   ["a" * 33, ["x"]]]
        assert rt.companion_lines(damaged) == []
    else:  # nothing; tuples; the longest name; one good entry among damaged ones keeps its place
        assert rt.companion_lines(None) == rt.companion_lines([]) == rt.companion_lines(()) == []
        assert [name for name, _ in rt.companion_lines((("codex", ("codex",)), ("pi", ["pi"])))] == ["pi"]
        assert [name for name, _ in rt.companion_lines([["a" * 32, ["x"]], ["bad", []], ["goose", ["goose"]]])] == \
            ["a" * 32, "goose"]


def test_checker_ended(scenario):
    """The refusal once the privacy check's process has ended (with how it ended and the way back), None while it
    runs; never "Broken pipe"."""
    class Process:
        def __init__(self, codes):
            self.codes, self.waited = list(codes), []

        def poll(self):
            return self.codes.pop(0) if len(self.codes) > 1 else self.codes[0]

        def wait(self, seconds):
            self.waited.append(seconds)
            if self.codes[0] is None:
                raise subprocess.TimeoutExpired("privacy.py", seconds)
            return self.codes[0]
    if scenario == "happy":
        for code, how in ((-9, "SIGKILL"), (-15, "SIGTERM"), (3, "exit 3")):
            text = rt.checker_ended(Process([code]))
            assert f"has ended ({how};" in text and "sandbox-ai resume RUN --restart" in text
    elif scenario == "sad":  # still running: nothing to say, and no waiting unless asked
        running = Process([None])
        assert rt.checker_ended(running) is None and running.waited == []
        assert rt.checker_ended(running, wait=1) is None and running.waited == [1]
    else:  # it ends while the proxy waits for it; a signal Python has no name for; exit 0 is an end too
        ending = Process([None, -9])
        assert "SIGKILL" in rt.checker_ended(ending, wait=2)
        assert "(signal 250;" in rt.checker_ended(Process([-250]))
        assert "(exit 0;" in rt.checker_ended(Process([0]))


def test_decide_settings(scenario):
    if scenario == "happy":
        given = {"pushes": "allow", "young-packages": "deny"}
        found = rt.decide_settings(given)
        assert found == given and found is not given
    elif scenario == "sad":
        for bad in ({"pushes": "maybe"}, {"all": "allow"}, ["pushes"], None, {"pushes": None}, {"pushes": "Allow"}):
            with pytest.raises(ValueError, match="decide takes"):
                rt.decide_settings(bad)
    else:  # none is a decision too; every category and value
        assert rt.decide_settings({}) == {}
        for category in rt.DECIDE_CATEGORIES[:3]:
            for value in rt.DECIDE_VALUES:
                assert rt.decide_settings({category: value}) == {category: value}


def test_decide_host(scenario):
    if scenario == "happy":
        assert rt.decide_host("github.com") == "github.com" and rt.decide_host("127.0.0.1") == "127.0.0.1"
    elif scenario == "sad":
        for bad in ("", "GitHub.com", "https://github.com", "github.com:443", "a/b", ".a.com", "a.com.", "a..com",
                    "-a.com", "a b.com", "0.0.1", "[::1]", "2001:DB8::1", "2001:db8:0::1", "x" * 64 + ".com", None, 5):
            with pytest.raises(ValueError, match="DNS name in lower case"):
                rt.decide_host(bad)
    else:  # a single label, a long name, a name with digits and hyphens; a number as the last label is no name
        assert rt.decide_host("localhost") == "localhost" and rt.decide_host("a-1.b2-c.example") == "a-1.b2-c.example"
        assert rt.decide_host("my_app") == "my_app" and rt.decide_host("2001:db8::1") == "2001:db8::1"  # (a compose name, IPv6)
        assert rt.decide_host(".".join(["a" * 60] * 4)) == ".".join(["a" * 60] * 4)
        with pytest.raises(ValueError):
            rt.decide_host("example.123")


def test_decide_split(scenario):
    if scenario == "happy":
        assert rt.decide_split("pushes@github.com") == ("pushes", "github.com")
        assert rt.decide_split("young-packages") == ("young-packages", None)
    elif scenario == "sad":
        for bad in ("pushes@", "pushes@Bad", "young-packages@github.com", "new-packages@x.com", "other", "@x.com", "",
                    None, ["pushes"]):
            with pytest.raises(ValueError):
                rt.decide_split(bad)
    else:  # only the first @ splits: the rest is a host that is none
        with pytest.raises(ValueError):
            rt.decide_split("pushes@a@b.com")
        assert rt.decide_split("pushes") == ("pushes", None)


def test_decide_known(scenario):
    if scenario == "happy":
        assert rt.decide_known("pushes") and rt.decide_known("pushes@github.com") and rt.decide_known("new-packages")
    elif scenario == "sad":
        assert not any(rt.decide_known(bad) for bad in ("pushes@", "pushes@GITHUB.com", "all", "", None, 3))
    else:
        assert all(rt.decide_known(category) for category in rt.DECIDE_CATEGORIES)
        assert not rt.decide_known("young-packages@github.com")


def test_decide_covers(scenario):
    if scenario == "happy":
        assert rt.decide_covers("github.com", "github.com") and rt.decide_covers("github.com", "api.github.com")
    elif scenario == "sad":
        assert not rt.decide_covers("github.com", "evilgithub.com")
        assert not rt.decide_covers("github.com", "github.com.evil.test") and not rt.decide_covers("github.com", "com")
        assert not rt.decide_covers("github.com", "") and not rt.decide_covers("github.com", None)
    else:  # an address covers itself only; case and a dot at the end do not matter for the host asked about
        assert rt.decide_covers("10.0.0.1", "10.0.0.1") and not rt.decide_covers("10.0.0.1", "x.10.0.0.1")
        assert rt.decide_covers("github.com", "API.GitHub.com.")


def test_decide_scope(scenario):
    if scenario == "happy":
        decided = {"pushes": "deny", "pushes@github.com": "allow"}
        assert rt.decide_scope(decided, "pushes", "api.github.com") == ("pushes@github.com", "allow")
        assert rt.decide_scope(decided, "pushes", "gitlab.com") == ("pushes", "deny")
    elif scenario == "sad":  # nothing decided: ask; a kind that takes no host ignores it
        assert rt.decide_scope({}, "pushes", "github.com") == ("pushes", "ask")
        assert rt.decide_scope({"pushes@github.com": "allow"}, "young-packages", "github.com") == (
            "young-packages", "ask")
    else:  # the longest name that covers the host wins; no host: the plain one
        decided = {"pushes@github.com": "allow", "pushes@gist.github.com": "deny", "pushes": "ask"}
        assert rt.decide_scope(decided, "pushes", "gist.github.com") == ("pushes@gist.github.com", "deny")
        assert rt.decide_scope(decided, "pushes", None) == ("pushes", "ask")
        # a Host header for another site: no host's allow, its deny and the plain setting
        assert rt.decide_scope(decided, "pushes", "gist.github.com", claimed=True) == ("pushes@gist.github.com", "deny")
        assert rt.decide_scope(decided, "pushes", "api.github.com", claimed=True) == ("pushes", "ask")


def test_question_host(scenario):
    if scenario == "happy":
        assert rt.question_host({"url": "https://GitHub.com/o/r.git"}) == "github.com"
        assert rt.question_host({"privacy": {"host": "api.github.com"}, "url": "https://x.test/"}) == "api.github.com"
    elif scenario == "sad":  # no host named, or a URL that is none
        assert rt.question_host({}) == "" and rt.question_host({"url": "https://[bad/"}) == ""
        assert rt.question_host({"push": "x", "privacy": 5}) == ""
    else:  # the push's repository before the question's own URL
        assert rt.question_host({"push": {"repository": "https://a.test/r.git"}, "url": "https://b.test/"}) == "a.test"


def test_decide_text(scenario):
    if scenario == "happy":
        assert rt.decide_text("pushes", "deny") == "--decide pushes=deny"
    elif scenario == "sad":  # it names what it is given, it judges nothing
        assert rt.decide_text("x", "y") == "--decide x=y"
    else:
        assert rt.decide_text("young-packages", "allow").split("=") == ["--decide young-packages", "allow"]


def test_decide_answer(scenario):
    if scenario == "happy":
        assert rt.decide_answer([("pushes", "allow")]) == {
            "decision": "allow", "scope": "run", "decide": "pushes",
            "reason": "allowed without a question: --decide pushes=allow"}
    elif scenario == "sad":
        assert rt.decide_answer([("pushes", "deny")])["reason"] == "refused without a question: --decide pushes=deny"
        with pytest.raises(IndexError):
            rt.decide_answer([])
    else:  # two kinds decided at once: both named, the first is the record's
        found = rt.decide_answer([("young-packages", "allow"), ("new-packages", "allow")])
        assert found["decide"] == "young-packages"
        assert found["reason"].endswith("--decide young-packages=allow, --decide new-packages=allow")


def test_read_decisions(scenario, tmp_path):
    if scenario == "happy":
        rt.write_decisions(tmp_path, {"pushes": "deny"})
        assert rt.read_decisions(tmp_path) == {"pushes": "deny"}
    elif scenario == "sad":  # no file, a damaged one, one that is no decision: the start's own hold (None)
        assert rt.read_decisions(tmp_path) is None
        (tmp_path / rt.DECIDE_FILE).write_text("{oops")
        assert rt.read_decisions(tmp_path) is None
        (tmp_path / rt.DECIDE_FILE).write_text(json.dumps({"decide": {"pushes": "sure"}}))
        assert rt.read_decisions(tmp_path) is None
        assert rt.read_decisions(tmp_path / "gone") is None
    else:  # an empty decision is a valid one (everything asked again); a file that is not an object
        rt.write_decisions(tmp_path, {})
        assert rt.read_decisions(tmp_path) == {}
        (tmp_path / rt.DECIDE_FILE).write_text("[]")
        assert rt.read_decisions(tmp_path) is None


def test_record_values(scenario, monkeypatch):
    if scenario == "happy":  # redaction on: every value masked
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
        assert rt.record_values("key s3cr3t and s3cr3t", ["s3cr3t"]) == "key [redacted] and [redacted]"
    elif scenario == "sad":  # redaction off (the default): nothing masked (the user, 2026-12-12)
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)
        assert rt.record_values("key s3cr3t", ["s3cr3t"]) == "key s3cr3t"
    else:  # no values: the text as it is, with it on too
        monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
        assert rt.record_values("plain", []) == "plain"


def test_record_values_always(scenario, monkeypatch):
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", False)  # (whatever the setting says)
    if scenario == "happy":
        assert rt.record_values_always("key s3cr3t", ["s3cr3t"]) == "key [redacted]"
    elif scenario == "sad":  # no values: as it is
        assert rt.record_values_always("key s3cr3t", []) == "key s3cr3t"
    else:  # a value twice: both
        assert rt.record_values_always("a s3cr3t b s3cr3t", ["s3cr3t"]) == "a [redacted] b [redacted]"


def test_packed_encoding(scenario):
    if scenario == "happy":  # gzip (and x-gzip as gzip) and deflate are read
        assert rt.packed_encoding([("Content-Encoding", "gzip")]) == ("gzip", False)
        assert rt.packed_encoding([("Content-Encoding", "X-Gzip")]) == ("gzip", False)
        assert rt.packed_encoding([("Content-Encoding", "deflate")]) == ("deflate", False)
    elif scenario == "sad":  # what the proxy cannot undo: said as such
        assert rt.packed_encoding([("Content-Encoding", "br")]) == ("", True)
        assert rt.packed_encoding([("Content-Encoding", "gzip, br")]) == ("", True)
    else:  # none, identity, no headers: a plain body
        assert rt.packed_encoding([]) == ("", False) and rt.packed_encoding(None) == ("", False)
        assert rt.packed_encoding([("Content-Encoding", " identity ")]) == ("", False)


def test_read_state(scenario, tmp_path):
    if scenario == "happy":  # the decisions and the profile of one write, from one read
        rt.write_decisions(tmp_path, {"pushes": "allow"})
        assert rt.read_state(tmp_path) == ({"pushes": "allow"}, None)
    elif scenario == "sad":  # no file, or not JSON: nothing
        assert rt.read_state(tmp_path) == (None, None)
        (tmp_path / rt.DECIDE_FILE).write_text("{not json")
        assert rt.read_state(tmp_path) == (None, None)
    else:  # decisions that are none: the profile is not taken alone either
        (tmp_path / rt.DECIDE_FILE).write_text(json.dumps({"decide": {"pushes": "sure"}}))
        assert rt.read_state(tmp_path) == (None, None)


def test_write_decisions(scenario, tmp_path):
    if scenario == "happy":
        assert rt.write_decisions(tmp_path, {"pushes": "allow"}) == {"pushes": "allow"}
        assert json.loads((tmp_path / rt.DECIDE_FILE).read_text())["decide"] == {"pushes": "allow"}
        assert (tmp_path / rt.DECIDE_FILE).stat().st_mode & 0o777 == 0o644  # (the proxy runs as another user)
    elif scenario == "sad":  # nothing is written for what is no decision
        with pytest.raises(ValueError):
            rt.write_decisions(tmp_path, {"pushes": "sure"})
        assert not (tmp_path / rt.DECIDE_FILE).exists()
    else:  # a second write replaces the first whole
        rt.write_decisions(tmp_path, {"pushes": "allow", "young-packages": "deny"})
        rt.write_decisions(tmp_path, {"new-packages": "allow"})
        assert rt.read_decisions(tmp_path) == {"new-packages": "allow"}
        # (review A, 0.2.77: a state larger than the proxy reads is refused, never written to be read as none)
        many = {f"sqli@h{index:05d}.example.org": "allow" for index in range(6000)}
        with pytest.raises(ValueError, match="more than the"):
            rt.write_decisions(tmp_path, many)
        assert rt.read_decisions(tmp_path) == {"new-packages": "allow"}


def decide_start(*options, **attributes):
    """A parsed start with its --decide settings resolved the way a start does (no rulesets, no defaults file)."""
    a = s.parse_args(["claude", *options])
    a.rulesets = []
    a.decide_settings, a.decide_origins = s.decide_given(a, {})
    for key, value in attributes.items():
        setattr(a, key, value)
    return a


def test_decide_option(scenario):
    if scenario == "happy":
        assert s.decide_option("young-packages=allow") == "young-packages=allow"
    elif scenario == "sad":
        for bad in ("pushes", "pushes=", "=allow", "pushes=maybe", "all=allow", ""):
            with pytest.raises(argparse.ArgumentTypeError, match="--decide takes CATEGORY=VALUE"):
                s.decide_option(bad)
    else:  # written in capitals or with spaces: taken as written, in its normal form
        assert s.decide_option(" Pushes = DENY ") == "pushes=deny"
        assert s.decide_option("new-packages=ask") == "new-packages=ask"


def test_decide_given(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--decide", "pushes=allow", "-dk", "young-packages=deny"])
        assert s.decide_given(a, {}) == ({"pushes": "allow", "young-packages": "deny"},
                                         {"pushes": "--decide", "young-packages": "--decide"})
    elif scenario == "sad":  # nothing chosen; a damaged "decide" of the defaults is not read here (the check refuses it)
        a = s.parse_args(["claude"])
        assert s.decide_given(a, None) == ({}, {}) == s.decide_given(a, {"decide": ["pushes"]})
        assert s.decide_given(a, {"decide": {"pushes": "sure", "other": "allow"}}) == ({}, {})
    else:  # the options come after your defaults, and the later of one category wins
        a = s.parse_args(["claude", "--decide", "pushes=ask", "--decide", "pushes=deny"])
        found, origins = s.decide_given(a, {"decide": {"pushes": "allow", "new-packages": "deny"}})
        assert found == {"pushes": "deny", "new-packages": "deny"}
        assert origins == {"pushes": "--decide", "new-packages": "your defaults (decide)"}


def test_decide_notes(scenario):
    if scenario == "happy":
        a = decide_start("--decide", "pushes=allow", "--mode", "high")
        a.mode_packages = None
        notes = s.decide_notes(a)
        assert any(level == "warning" and "in the security mode high" in text for level, text in notes)
        assert any("only removes the question" in text for _, text in notes)
        assert a.decide_effective == {"pushes": "allow"}
    elif scenario == "sad":  # the policy approves once only: an allow is not applied; no proxy: nothing to decide
        a = decide_start("--decide", "pushes=allow", "--decide", "young-packages=deny", policy_approval_scope="once")
        notes = s.decide_notes(a)
        assert a.decide_effective == {"pushes": "ask", "young-packages": "deny"}
        assert any(level == "warning" and "not applied: the administrator's policy" in text for level, text in notes)
        b = decide_start("--decide", "pushes=allow", "--no-proxy")
        assert [text for _, text in s.decide_notes(b)][0].startswith("--decide pushes=allow do nothing here")
    else:  # nothing chosen, or only ask: nothing said, nothing effective beyond it
        a = decide_start()
        assert s.decide_notes(a) == [] and a.decide_effective == {}
        b = decide_start("--decide", "pushes=ask")
        assert s.decide_notes(b) == [] and b.decide_effective == {"pushes": "ask"}


def test_decide_config(scenario):
    if scenario == "happy":
        assert s.decide_config(decide_start("--decide", "pushes=deny", "--decide", "young-packages=allow")) == {
            "pushes": "deny", "young-packages": "allow"}
    elif scenario == "sad":  # ask is the guards' own: not given to the proxy
        assert s.decide_config(decide_start("--decide", "pushes=ask")) == {}
        assert s.decide_config(decide_start()) == {}
    else:  # what the policy held back is not given either (the notes are made when it is first asked)
        a = decide_start("--decide", "pushes=allow", policy_approval_scope="once")
        assert s.decide_config(a) == {} and a.decide_effective == {"pushes": "ask"}


def test_decide_plan(scenario):
    if scenario == "happy":
        plan = s.decide_plan(decide_start("--decide", "pushes=allow", "--mode", "paranoid"))
        assert plan["settings"] == plan["effective"] == {"pushes": "allow"}
        assert plan["origins"] == {"pushes": "--decide"} and len(plan["warnings"]) == 1
        assert "paranoid" in plan["warnings"][0]
    elif scenario == "sad":
        assert s.decide_plan(decide_start()) is None
    else:  # only asks: the guards' own behaviour, nothing to show
        assert s.decide_plan(decide_start("--decide", "pushes=ask", "--decide", "young-packages=ask")) is None

def test_lazy_regex(scenario):
    """runtime.LazyRegex: a pattern compiled at its first use, used as a compiled one is."""
    lazy_class = s.RUNTIME.LazyRegex
    if scenario == "happy":
        lazy = lazy_class(r"token=(\w+)", re.I)
        assert "_real" not in lazy.__dict__  # nothing compiled yet
        assert lazy.sub(r"token=[redacted]", "a TOKEN=abc b") == "a token=[redacted] b"
        assert lazy.flags & re.I and lazy.pattern == r"token=(\w+)" and "_real" in lazy.__dict__
    elif scenario == "sad":
        lazy = lazy_class("(unclosed")  # no error before the first use
        with pytest.raises(re.error):
            lazy.search("x")
        with pytest.raises(AttributeError):
            lazy_class("a").no_such_attribute
    else:
        lazy = lazy_class(rb"\x1b\[[0-9;]*m")  # bytes, as the terminal filters use them
        assert lazy.sub(b"", b"\x1b[1;31mred\x1b[0m") == b"red" and lazy.search(b"plain") is None
        assert copy.deepcopy(lazy_class("a+")).fullmatch("aaa")


def test_once_per_run(scenario, monkeypatch):
    """once_per_run: the same instance of a helper module for the whole run of the launcher as the program, a new one
    at every load for anything else (a test, another program)."""
    if scenario == "happy":
        monkeypatch.setattr(s, "RUN_MODULES", {})
        made = []
        first = s.once_per_run("thing", lambda: made.append(1) or object())
        assert s.once_per_run("thing", lambda: made.append(2) or object()) is first and made == [1]
        assert s.once_per_run("other", object) is not first
        assert s.load_kits_module() is s.load_kits_module() and s.load_starts_module() is s.load_starts_module()
        assert s.load_vpn_module() is s.load_vpn_module() and s.load_canary_module() is s.load_canary_module()
    elif scenario == "sad":
        monkeypatch.setattr(s, "RUN_MODULES", {})

        def broken():
            raise ValueError("no module")
        with pytest.raises(ValueError):
            s.once_per_run("broken", broken)
        assert s.once_per_run("broken", lambda: "now it loads") == "now it loads"  # (a failed load is not kept)
    else:
        assert s.RUN_MODULES is None  # (not run as __main__)
        assert s.once_per_run("x", object) is not s.once_per_run("x", object)
        assert s.load_kits_module() is not s.load_kits_module()
        monkeypatch.setattr(s, "RUN_MODULES", {})
        one = s.once_per_run("x", object)
        monkeypatch.setattr(s, "HERE", Path("/elsewhere"))  # another folder of modules: another instance
        assert s.once_per_run("x", object) is not one


def test_logger_kept(scenario):
    """A run's log thread kept running until stop: an exception said once per kind, then it starts again."""
    import io
    import threading as threading_
    stop = threading_.Event()
    calls = []

    def logger(value):
        calls.append(value)
        if scenario == "happy" and len(calls) == 1:
            raise BlockingIOError(11, "Resource temporarily unavailable")
        if scenario == "edge" and len(calls) < 4:
            raise OSError(28, "No space left on device")
        stop.set()  # (as a log thread ends: its stop is set)
    err = io.StringIO()
    old = sys.stderr
    sys.stderr = err
    try:
        if scenario == "sad":  # stopped already: one look, which ends
            stop.set()
            s.RUNTIME.logger_kept(lambda value: calls.append(value), ("x",), stop, pause=0)
            assert calls == ["x"] and err.getvalue() == ""
            return
        s.RUNTIME.logger_kept(logger, ("x",), stop, pause=0)
    finally:
        sys.stderr = old
    said = err.getvalue().splitlines()
    if scenario == "happy":
        assert len(calls) == 2 and said == ["agent-sandbox: the logger log stopped (BlockingIOError: [Errno 11] "
                                            "Resource temporarily unavailable); it starts again in 0 s"]
    else:  # the same kind three times: said once
        assert len(calls) == 4 and len(said) == 1 and "OSError" in said[0]



def deep_socket_dir(prefix):
    """A folder whose path is longer than a Unix socket path may be (107 bytes), and a socket made in it through an
    open descriptor of it."""
    root = short_dir(prefix)
    directory = root
    while len(str(directory)) < 130:
        directory = directory / ("d" * 40)
    directory.mkdir(parents=True)
    return root, directory


def bind_in(directory, name, kind=socket.SOCK_STREAM):
    folder = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        listener = socket.socket(socket.AF_UNIX, kind)
        listener.bind(f"/proc/self/fd/{folder}/{name}")
    finally:
        os.close(folder)
    return listener


@pytest.mark.skipif(not os.path.isdir("/proc/self/fd"), reason="needs /proc")
def test_live_socket_at_a_path_beyond_the_unix_limit_review_2026_12_02_r4_8():
    """review 2026-12-02 r4-8: connect() raised OSError for a path over 107 bytes and `except OSError: return True` made
    every such socket - a stale one too - a live one. Connected through the folder's descriptor now; where that cannot be
    done the state is 'unknown' (live_socket stays True: you decide), said with a softer warning."""
    root, directory = deep_socket_dir("r48-")
    try:
        assert len(str(directory / "s")) > 107
        listener = bind_in(directory, "s")
        listener.listen(1)
        assert s.socket_state(directory / "s") == "live" and s.live_socket(directory / "s")
        listener.close()
        assert s.socket_state(directory / "s") == "stale" and not s.live_socket(directory / "s")
        assert s.socket_state(directory / "gone") == "stale" and not s.live_socket(directory / "gone")
        assert s.sockets_below(directory) == (None, True)
        (directory / "s").unlink()
        listener = bind_in(directory, "s")
        listener.listen(1)
        try:
            assert s.sockets_below(directory) == (directory / "s", True)
        finally:
            listener.close()
        # a name too long for the descriptor's path cannot be tried: unknown, found (softer words)
        long_name = "n" * 100
        bind_in(directory, "t").close()
        os.rename(directory / "t", directory / long_name)  # (made short, renamed: a socket file whatever its name)
        assert s.socket_state(directory / long_name) == "unknown" and s.live_socket(directory / long_name)
        said = []
        text = s.check_sockets_below(directory, "--mount", said.append)
        assert text and said == [text] and "could not be tried" in text and "may" in text
    finally:
        shutil.rmtree(root, ignore_errors=True)


# --- performance round 1 of 0.2.65: what a start does before the sandbox runs ----------------------------------------

def test_image_checks_apply(scenario, tmp_path, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", raising=False)
    monkeypatch.delenv(s.IMAGE_CHECK_OFF, raising=False)
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])
    if scenario == "happy":
        assert s.image_checks_apply(a) is True
    elif scenario == "sad":
        monkeypatch.setenv(s.IMAGE_CHECK_OFF, "1")
        assert s.image_checks_apply(a) is False
        monkeypatch.delenv(s.IMAGE_CHECK_OFF)
        monkeypatch.setattr(s.shutil, "which", lambda name: None)  # no Podman here
        assert s.image_checks_apply(a) is False
    else:
        a.mcp_socket_dir = tmp_path  # an MCP server's own sandbox asks nothing
        assert s.image_checks_apply(a) is False
        a.mcp_socket_dir = None
        a.backend = "bwrap"
        assert s.image_checks_apply(a) is False


def test_image_exists_run(scenario, tmp_path, monkeypatch):
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])
    seen = []

    def run(command, **kwargs):
        seen.append(command)
        if scenario == "sad":
            raise OSError("no podman")
        return subprocess.CompletedProcess(command, 1 if scenario == "edge" else 0, "", "")
    monkeypatch.setattr(s.subprocess, "run", run)
    answer = s.image_exists_run(a, "localhost/x:1", "is it there")
    assert seen == [["podman", "image", "exists", "localhost/x:1"]]
    if scenario == "happy":
        assert answer["result"].returncode == 0 and "error" not in answer
    elif scenario == "sad":
        assert isinstance(answer["error"], OSError) and "result" not in answer
    else:
        assert answer["result"].returncode == 1  # not there: an answer, not an error


def prefetch_host(tmp_path, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_MCP_NO_IMAGE_CHECK", raising=False)
    monkeypatch.delenv(s.IMAGE_CHECK_OFF, raising=False)
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
    asked = []
    monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: asked.append(command) or
                        subprocess.CompletedProcess(command, 0, "", ""))
    return s.parse_args(["claude", "--workspace", str(tmp_path)]), asked


def test_prefetch_image_check(scenario, tmp_path, monkeypatch):
    a, asked = prefetch_host(tmp_path, monkeypatch)
    if scenario == "happy":
        key = s.prefetch_image_check(a)
        assert key == ("podman", "image", "exists", a.image)
        assert s.take_prefetched_image_check(a, a.image)["result"].returncode == 0 and len(asked) == 1
    elif scenario == "sad":
        monkeypatch.setenv(s.IMAGE_CHECK_OFF, "1")
        assert s.prefetch_image_check(a) is None and asked == []  # where nothing is asked, nothing is asked ahead
    else:
        s.prefetch_image_check(a)
        again = s.prefetch_image_check(a)  # the same start again (validate after launch_once): asked once
        assert again and list(s._IMAGE_PREFETCH) == [again]
        assert s.take_prefetched_image_check(a, a.image) is not None and len(asked) == 1
        other = s.parse_args(["claude", "--workspace", str(tmp_path)])  # another start: the earlier answer is dropped
        s.prefetch_image_check(a)
        assert s.prefetch_image_check(other) == again and list(s._IMAGE_PREFETCH) == [again]
        assert s.take_prefetched_image_check(a, a.image) is not None  # (the other start's answer: same command)
        assert s.take_prefetched_image_check(other, other.image) is None


def test_take_prefetched_image_check(scenario, tmp_path, monkeypatch):
    a, asked = prefetch_host(tmp_path, monkeypatch)
    if scenario == "happy":
        s.prefetch_image_check(a)
        assert s.take_prefetched_image_check(a, a.image) is not None
    elif scenario == "sad":
        assert s.take_prefetched_image_check(a, "localhost/never-asked:1") is None  # nothing begun for it
    else:
        s.prefetch_image_check(a)
        assert s.take_prefetched_image_check(a, a.image) is not None
        assert s.take_prefetched_image_check(a, a.image) is None  # used once: a later question asks Podman again
        assert s.take_prefetched_image_check(a, "localhost/other:1") is None


def test_shared_parser(scenario, tmp_path, capsys):
    first = s.shared_parser("claude")
    if scenario == "happy":
        assert s.shared_parser("codex") is first and first.usage == "sandbox-ai codex [OPTIONS] [-- AGENT ARGS]"
        assert s.option_actions() is s.option_actions()
    elif scenario == "sad":
        with pytest.raises(SystemExit):
            first.parse_args(["claude", "--no-such-option"])
        assert "usage: sandbox-ai claude [OPTIONS]" in capsys.readouterr().err
    else:
        assert s.shared_parser("not-an-agent").usage == "sandbox-ai AGENT [OPTIONS] [-- AGENT ARGS]"
        assert s.shared_parser().usage == "sandbox-ai AGENT [OPTIONS] [-- AGENT ARGS]"


def test_explicit_destinations(scenario):
    if scenario == "happy":
        assert s.explicit_destinations(["claude", "--mode", "high", "--allow-host", "a.example.org"]) == {
            "agent", "mode", "allow_host"}
    elif scenario == "sad":
        with pytest.raises(SystemExit):
            s.explicit_destinations(["claude", "--no-such-option"])
    else:
        assert s.explicit_destinations(["claude"]) == {"agent"}
        assert s.explicit_destinations(["claude", "--", "--mode", "high"]) == {"agent"}  # after "--": the agent's
        assert s.explicit_destinations(["claude"]) == {"agent"}  # (the parser used again reads as a new one)


def test_asks_for_help(scenario):
    if scenario == "happy":
        assert s.asks_for_help(["claude", "--help"]) and s.asks_for_help(["claude", "-h"])
    elif scenario == "sad":
        assert not s.asks_for_help(["claude", "--workspace", "x"]) and not s.asks_for_help([])
    else:
        assert s.asks_for_help(["claude", "-vh"])  # joined one-letter options
        assert not s.asks_for_help(["claude", "--helper", "codex", "--home"])


def test_poll_delays(scenario):
    rt_ = s.RUNTIME
    if scenario == "happy":  # first wait short, doubling, held at the cap
        delays = rt_.poll_delays(0.01, 0.1)
        assert [round(next(delays), 3) for _ in range(6)] == [0.01, 0.02, 0.04, 0.08, 0.1, 0.1]
    elif scenario == "sad":  # a first wait above the cap never exceeds it; a factor of 1 stays level
        assert next(rt_.poll_delays(5, 0.25)) == 0.25
        level = rt_.poll_delays(0.1, 1, factor=1)
        assert [next(level) for _ in range(3)] == [0.1, 0.1, 0.1]
    else:  # endless: far past the cap it still answers, never growing
        delays = rt_.poll_delays(0.001, 0.25)
        assert {next(delays) for _ in range(2000)} <= {0.001, 0.002, 0.004, 0.008, 0.016, 0.032, 0.064, 0.128, 0.25}


def test_pool_alive(scenario):
    """An idle kept TLS connection counts as usable only while it is open and quiet."""
    runtime = s.load_runtime()
    left, right = socket.socketpair()
    try:
        if scenario == "happy":
            assert runtime.pool_alive(left) is True and left.getblocking()
        elif scenario == "sad":
            right.sendall(b"x")  # the server spoke unasked
            assert runtime.pool_alive(left) is False
        else:
            right.close()  # closed by the server
            assert runtime.pool_alive(left) is False
            left.close()
            assert runtime.pool_alive(left) is False  # (already closed here: no error)
    finally:
        left.close()
        right.close()


def netlink_reply(kind, payload=b"", flags=2):
    import struct
    return struct.pack("=IHHII", 16 + len(payload), kind, flags, 1, 0) + payload + b"\0" * (-len(payload) % 4)


def netlink_elements(count):
    """A NEWSETELEM message the way the kernel dumps COUNT elements: nfgenmsg, table, set, the nested list."""
    import struct
    one = struct.pack("=HH", 8, 0x8001) + struct.pack("=HH", 4, 1)
    table = struct.pack("=HH", 4 + 14, 1) + b"agent_sandbox\0\0\0\0"[:14] + b"\0\0"
    return netlink_reply(12 | (10 << 8), struct.pack("=BBH", 1, 0, 0) + table
                         + struct.pack("=HH", 4 + len(one) * count, 0x8003) + one * count)


class FakeNetlink:
    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def send(self, data):
        self.sent.append(data)

    def recv(self, size):
        return self.answers.pop(0)


def test_netlink_elem_count(scenario):
    """The elements of an nftables set counted over netlink (no nft process): the dump's pieces added, 0 for a set the
    kernel does not know, an error for any other answer."""
    import struct
    done = netlink_reply(3, struct.pack("=i", 0))
    if scenario == "happy":
        sock = FakeNetlink(netlink_elements(2) + netlink_elements(3) + done)
        assert s.RUNTIME.netlink_elem_count(sock, 1, "agent_sandbox", "denied4") == 5
        assert sock.sent and b"agent_sandbox" in sock.sent[0] and b"denied4" in sock.sent[0]
        assert struct.unpack_from("=HH", sock.sent[0], 4)[0] == (10 << 8) | 13
    elif scenario == "sad":
        for code, expected in ((2, 0), (1, OSError)):
            sock = FakeNetlink(netlink_reply(2, struct.pack("=i", -code)))
            if expected == 0:
                assert s.RUNTIME.netlink_elem_count(sock, 1, "agent_sandbox", "denied4") == 0
            else:
                with pytest.raises(OSError):
                    s.RUNTIME.netlink_elem_count(sock, 1, "agent_sandbox", "denied4")
    else:  # an empty set, and a message cut off
        assert s.RUNTIME.netlink_elem_count(FakeNetlink(done), 1, "agent_sandbox", "denied6") == 0
        with pytest.raises(OSError):
            s.RUNTIME.netlink_elem_count(FakeNetlink(netlink_elements(1)[:20]), 1, "agent_sandbox", "denied6")


def test_lookup_image(scenario, tmp_path, monkeypatch):
    """The image a dry run looks names up in: the start's, else the lead agent's own, else None (nothing built)."""
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])
    a.image = "localhost/team-sandbox:latest"
    there = {"happy": {"localhost/team-sandbox:latest"}, "edge": {"localhost/claude-sandbox:latest"}, "sad": set()}
    asked = []

    def exists(_a, image, _why):
        asked.append(image)
        return {"result": subprocess.CompletedProcess([], 0 if image in there[scenario] else 1, "", "")}
    monkeypatch.setattr(s, "image_exists_run", exists)
    found = s.lookup_image(a)
    if scenario == "happy":
        assert found == "localhost/team-sandbox:latest" and asked == ["localhost/team-sandbox:latest"]
    elif scenario == "sad":
        assert found is None and asked == ["localhost/team-sandbox:latest", "localhost/claude-sandbox:latest"]
    else:
        assert found == "localhost/claude-sandbox:latest"
        monkeypatch.setattr(s, "image_exists_run", lambda *_: {"error": OSError("no podman")})
        assert s.lookup_image(a) == a.image  # Podman cannot say: the start's image, Podman says what is wrong


def test_config_command(scenario, tmp_path):
    """The command a window names in the session's config (an agent's line too long for one tmux command): the
    agent's, or a companion's by its name; none (no such entry, a damaged config) is a ValueError, never a guess."""
    config = tmp_path / "config.json"
    if scenario == "happy":
        config.write_text(json.dumps({"command": ["codex", "-c", "x=1"],
                                      "companion_tabs": [["qwen", ["qwen", "--yolo"]], ["pi", ["pi"]]]}))
        assert rt.config_command(config, "agent") == ["codex", "-c", "x=1"]
        assert rt.config_command(config, "companion:pi") == ["pi"]
    elif scenario == "sad":
        for document in ({"command": []}, {"command": "codex"}, {"command": ["codex", 1]}, [], "x",
                         {"companion_tabs": [["qwen", ["qwen"]]]}):
            config.write_text(json.dumps(document))
            with pytest.raises(ValueError):
                rt.config_command(config, "agent")
        config.write_text("{not json")
        with pytest.raises(ValueError):
            rt.config_command(config, "agent")
        with pytest.raises(OSError):
            rt.config_command(tmp_path / "missing.json", "agent")
    else:  # a companion not there, a damaged entry, a key of neither form
        config.write_text(json.dumps({"command": ["claude"], "companion_tabs": [["qwen", "qwen"], "x", ["goose"]]}))
        for key in ("companion:qwen", "companion:goose", "companion:", "other", "companion"):
            with pytest.raises(ValueError):
                rt.config_command(config, key)


def test_confined_from_config(scenario):
    """The window's short command: the confinement's entry with the session's config and the key - never the
    command line itself."""
    if scenario == "happy":
        assert rt.confined_from_config("agent") == [*rt.SUPERVISOR_PYTHON, "/sandbox/runtime.py", rt.AGENT_CONFINE,
                                                    "--from-config", str(rt.SESSION_CONFIG), "agent"]
    elif scenario == "sad":  # what agent_window_confine makes of a config without the command: a word, no start
        said = io.StringIO()
        assert rt.agent_window_confine(["--from-config", "/nonexistent/config.json", "agent"], environ={},
                                       execute=lambda *a: pytest.fail("started"), out=said) == 2
        assert "the agent's command was not found" in said.getvalue()
    else:
        assert rt.confined_from_config("companion:qwen")[-1] == "companion:qwen"


def test_start_vnc(scenario, monkeypatch):
    """x11vnc alone on the display (the browser's runtime when x11vnc ended and Xvfb runs on): the display's name proven
    first, started once it listens, refused when it listens on the network (sad); from start_gui (edge: proven) neither
    is done twice."""
    started, stopped, proven, waited = [], [], [], []
    process = SimpleNamespace(pid=4242, poll=lambda: None)
    monkeypatch.setattr(rt.subprocess, "Popen", lambda cmd, **kwargs: started.append(cmd) or process)
    monkeypatch.setattr(rt, "prove_display", lambda display: proven.append(display) or True)
    monkeypatch.setattr(rt, "wait_for_unix_listener", lambda path, p, errors, name: waited.append((str(path), name)))
    monkeypatch.setattr(rt, "inet_listeners", lambda pid: ["tcp [::]:5900"] if scenario == "sad" else [])
    monkeypatch.setattr(rt, "stop_process", stopped.append)
    cfg = {"display": ":42", "screen": "1280x800x24", "vnc": True, "selection": True,
           **({"private": True, "resizable": True} if scenario != "edge" else {})}
    if scenario == "sad":
        with pytest.raises(RuntimeError, match="listens on the network"):
            rt.start_vnc(cfg)
        assert stopped == [process]
        return
    assert rt.start_vnc(cfg, proven=scenario == "edge") is process
    assert started[0][-2:] == ["-xrandr", "-noshm"] if scenario == "happy" else started[0][-1] == "-quiet"
    assert "x11vnc" in started[0] and "-unixsock" in started[0]
    assert proven == ([":42"] if scenario == "happy" else []) and len(waited) == 1 and stopped == []
