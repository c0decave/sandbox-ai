"""A session of that name on the other host is asked about before anything is sent (live, 2026-12-25: a copy to a
host that had one ended, after the state was exported and sent, with "choose another name (--as NAME) or replace it
(--replace ...)" - the same command to type again)."""
import json

import pytest

from test_session_state import isolated, m, make_session, st  # noqa: F401
from test_session_state_transfer import StreamHost


class NamedHost(StreamHost):
    """A host that has the sessions THERE {name: state}."""

    def __init__(self, there, **kwargs):
        kwargs.setdefault("probe", (0, "usage: sandbox-ai session import [--progress {none,text,json}] "
                                       "[--expect-bytes N] [--expect-workspace-bytes N] [--place]", ""))
        super().__init__(**kwargs)
        self.there, self.stopped = dict(there), []

    def run(self, host, args, timeout=120, input=None):
        if args[:2] == ["session", "status"]:
            name = args[2]
            if name not in self.there:
                return 1, "", f"sandbox-ai session: No session named {name}\n"
            return 0, json.dumps({"name": name, "state": self.there[name]}), ""
        if args[:1] == ["stop"]:
            self.stopped.append(args[1])
            self.there[args[1]] = "stopped"
            return 0, "", ""
        return super().run(host, args, timeout)


def imports(host):
    return [call for call in host.calls if call[:3] == ["session", "import", "-"] and "--place" not in call]


def test_without_a_terminal_it_ends_before_anything_is_sent_and_names_both_ways(tmp_path, st):
    make_session(tmp_path)
    host, lines = NamedHost({"work": "stopped"}), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 1
    text = "\n".join(lines)
    assert "ct1 has a session work already" in text and "--as NAME" in text and "--replace" in text
    assert imports(host) == [], "not even the check was sent"


def test_on_a_terminal_it_is_asked_once_and_r_replaces_it(tmp_path, st):
    make_session(tmp_path)
    host, asked = NamedHost({"work": "stopped"}), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lambda line: None,
                       place_ask=lambda question: asked.append(question) or "r") == 0
    assert len(asked) == 1 and "work" in asked[0] and "eplace" in asked[0]
    assert all("--replace" in call for call in imports(host)) and host.stopped == []


def test_a_name_typed_at_the_question_is_its_name_there(tmp_path, st):
    make_session(tmp_path)
    host, answers = NamedHost({"work": "stopped", "taken": "running"}), ["taken", "not a name!", "work-2"]
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lambda line: None,
                       place_ask=lambda question: answers.pop(0)) == 0
    assert answers == [], "a name that is taken there, or is none, is asked again"
    for call in imports(host):
        assert call[call.index("--as") + 1] == "work-2" and "--replace" not in call
    assert host.calls[-1] == ["session", "resume", "work-2"]


def test_cancel_at_the_question_sends_nothing(tmp_path, st):
    make_session(tmp_path)
    for answer in ("c", "", None):
        host, lines = NamedHost({"work": "stopped"}), []
        assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append,
                           place_ask=lambda question: answer) == 1
        assert imports(host) == [] and "nothing was copied" in " ".join(lines)


def test_one_that_runs_there_is_stopped_there_when_it_is_replaced(tmp_path, st):
    make_session(tmp_path)
    host, lines = NamedHost({"work": "running"}), []
    assert st.transfer(m, "work", "ct1", replace=True, run=host.run, run_stream=host.run_stream,
                       out=lines.append) == 0
    assert host.stopped == ["work"] and any("stopped on ct1" in line for line in lines)
    host, asked = NamedHost({"work": "running"}), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lambda line: None,
                       place_ask=lambda question: asked.append(question) or "r") == 0
    assert host.stopped == ["work"] and "it runs" in asked[0]


def test_a_host_that_has_none_of_that_name_or_does_not_say_is_not_asked_about(tmp_path, st):
    make_session(tmp_path)
    for host in (NamedHost({}), StreamHost(), NamedHost({"work": "stopped"}, probe=(0, "usage: an older one", ""))):
        assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lambda line: None,
                           place_ask=lambda question: pytest.fail("nothing to ask")) == 0


def test_a_relayed_session_is_asked_about_too(tmp_path, st, monkeypatch):
    from test_session_state_transfer import _relay_rig
    make_session(tmp_path)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    exported = []

    def named(host, words, timeout=120, **kw):
        if list(words)[:2] == ["session", "status"]:
            return (0, json.dumps({"name": words[2], "state": "stopped"}), "") if words[2] == "work" else (
                1, "", "sandbox-ai session: No session named x")
        return run(host, words, timeout, **kw)

    def exporting(host, words):
        exported.append(words[:2])
        return argv(host, words)
    said = []
    assert st.relay(m, "far", "work", "near", argv=exporting, run=named, out=said.append) == 1
    assert exported == [] and "near has a session work already" in " ".join(said)
    assert st.relay(m, "far", "work", "near", argv=exporting, run=named, out=said.append,
                    place_ask=lambda question: "mine") == 0
    assert "mine" in json.loads((tmp_path / "import-words").read_text())
