"""LIVE-1 (user, 2026-12-25): the Approvals page showed two identical rows for one MCP server of one session - the same
kind, the same minute. Each connection of a server has its own gate (mcp_session_egress.Gate), and each gate filed its
own question for the same destination: two questions, two answers wanted for one thing.

A destination another connection of the same server already asks about is not asked again: the second connection
joins the first one's question (one row), and the one answer opens it for both."""
import json

from test_mcp_session_egress import PUBLIC, sm


class Pair:
    """Two connections (gates) of one server of one session, each with its own Questions, over one approvals folder."""

    def __init__(self, tmp_path, server="ffuf"):
        self.directory = tmp_path / "run"
        (self.directory / "approvals").mkdir(parents=True)
        self.clock = [1000.0]
        self.pins = [[], []]
        self.gates = []
        for index in range(2):
            policy = sm.Policy(lambda: {"names": [], "wildcards": [], "nets": []}, kept=lambda: {})
            questions = sm.Questions(self.directory, {"server": server, "instance": server, "session": "demo",
                                                      "run": "run-1"}, timeout=60, clock=lambda: self.clock[0])
            self.gates.append(sm.Gate(policy, questions, lambda addresses, port, index=index: self.pins[index].extend(
                (a, port) for a in addresses) or True, lambda name: [], None, lambda decisions: None,
                lambda text: None, lambda: self.clock[0], server))

    def files(self, suffix):
        return sorted(path.name for path in (self.directory / "approvals").glob(f"*{suffix}"))

    def answer(self, ident, decision, scope):
        (self.directory / "approvals" / f"{ident}.answer").write_text(json.dumps({"decision": decision, "scope": scope}))


def test_the_second_connection_joins_the_question_of_the_first(tmp_path):
    pair = Pair(tmp_path)
    first = pair.gates[0].refused(PUBLIC, "tcp", 8443)
    second = pair.gates[1].refused(PUBLIC, "tcp", 8443)
    assert first is not None and second == first, (first, second)
    assert len(pair.files(".json")) == 1, pair.files(".json")
    other = pair.gates[1].refused(PUBLIC, "tcp", 9000)  # (another destination: its own question)
    assert other not in (None, first) and len(pair.files(".json")) == 2


def test_one_answer_opens_it_for_both(tmp_path):
    pair = Pair(tmp_path)
    ident = pair.gates[0].refused(PUBLIC, "tcp", 8443)
    pair.gates[1].refused(PUBLIC, "tcp", 8443)
    pair.answer(ident, "allow", "once")
    assert pair.gates[1].poll() == 1 and pair.pins[1] == [(PUBLIC, 8443)]  # (the one that joined, first)
    assert pair.gates[0].poll() == 1 and pair.pins[0] == [(PUBLIC, 8443)]
    done = json.loads((pair.directory / "approvals" / f"{ident}.done").read_text())
    assert done["decision"] == "allow" and done["reason"] == "opened", done


def test_the_one_that_joined_closes_nothing_and_asks_again_once_the_first_is_gone(tmp_path):
    pair = Pair(tmp_path)
    ident = pair.gates[0].refused(PUBLIC, "tcp", 8443)
    pair.gates[1].refused(PUBLIC, "tcp", 8443)
    pair.gates[1].close()  # (the second connection ended: the first one's question stays open)
    assert pair.files(".done") == []
    pair = Pair(tmp_path / "again")
    ident = pair.gates[0].refused(PUBLIC, "tcp", 8443)
    pair.gates[1].refused(PUBLIC, "tcp", 8443)
    pair.gates[0].close()  # (the first ended unanswered: its question is closed ...)
    assert pair.files(".done") == [f"{ident}.done"]
    assert pair.gates[1].poll() == 0
    again = pair.gates[1].refused(PUBLIC, "tcp", 8443)  # (... and the second asks for itself at its next try)
    assert again not in (None, ident) and len(pair.files(".json")) == 2


def test_a_question_of_another_server_or_session_is_not_joined(tmp_path):
    pair = Pair(tmp_path)
    ident = pair.gates[0].refused(PUBLIC, "tcp", 8443)
    other = sm.Questions(pair.directory, {"server": "playwright", "instance": "playwright", "session": "demo",
                                          "run": "run-1"}, clock=lambda: pair.clock[0])
    gate = sm.Gate(sm.Policy(lambda: {"names": [], "wildcards": [], "nets": []}, kept=lambda: {}), other,
                   lambda addresses, port: True, lambda name: [], None, lambda decisions: None, lambda text: None,
                   lambda: pair.clock[0], "playwright")
    assert gate.refused(PUBLIC, "tcp", 8443) not in (None, ident)


def test_the_web_pages_remembered_table_lists_every_field_sandbox_ai_keeps():
    """What "Allow always" keeps for a server's destination (approved.json's "mcp_egress") was no row of the web
    page's Remembered answers: not seen, not forgettable there. Scanned against approvals.forget's fields."""
    import re
    from test_mcp_session_egress import SANDBOX
    text = (SANDBOX / "approvals_01_questions_store_rules.py").read_text()
    fields = re.findall(r'"([a-z_]+)"', re.search(r'fields = \(("hosts".*?)\)', text, re.S).group(1))
    assert "mcp_egress" in fields
    page = (SANDBOX / "web" / "app.js").read_text()
    for field in fields:
        assert re.search(rf'\["{field}", N_\("(allowed|blocked)"\)\]', page), field
