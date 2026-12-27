"""LIVE-1 (user, 2026-12-25, the German app of 0.2.86): the Approvals page's table of questions showed, for an MCP
server's connection, only "mcp-egress" in the column that says what is asked - no server, no destination. The line
of a question (pages.describe: the table, the answered tabs, the notification, the Operator window, the bulk
answers) had no words for that kind and fell back to the kind's identifier; the same held for every other kind
sandbox-ai asks with and the app had no branch for (mcp-tools, ssh-sign, ssh-pin-host, ssh-legacy-crypto). And what
"Allow always" keeps for such a question (egress:SERVER:DESTINATION:PORT, approved.json's "mcp_egress") was not listed
under Inspection › Remembered at all, so it could not be forgotten there.

No kind reaches a row as its identifier, and every row carries its subject: scanned against the launcher's own list
of kinds (approvals.what) and of remembered fields (approvals.forget)."""
import re
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages  # noqa: E402

from test_approvals_buttons import env, fake_run, page, question  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[3]
EGRESS = {"kind": "mcp-egress", "server": "ffuf", "session": "agent-claude-0a16443c", "name": "example.com",
          "names": ["example.com"], "address": "93.184.216.34", "port": 443, "protocol": "tcp",
          "destination": "example.com:443", "at_address": "93.184.216.34:443"}
# What each kind's question carries (the launcher's approvals.what reads these): the subject a row must show.
SAMPLES = {
    "mcp-egress": (EGRESS, ("ffuf", "example.com:443", "agent-claude-0a16443c")),
    "mcp-tools": ({"kind": "mcp-tools", "server": "ffuf", "list": "tools",
                   "tools": [{"tool": "scan", "change": "changed"}]}, ("ffuf", "scan")),
    "ssh-sign": ({"kind": "ssh-sign", "key": "deploy", "hosts": ["git.example.org"], "user": "git",
                  "hostkey": "SHA256:abc"}, ("deploy", "git.example.org", "git")),
    "ssh-legacy-crypto": ({"kind": "ssh-legacy-crypto", "key": "deploy", "host": "old.example.org", "port": 22,
                           "problem": "no AEAD cipher"}, ("deploy", "old.example.org", "22")),
    "ssh-pin-host": ({"kind": "ssh-pin-host", "key": "deploy", "host": "new.example.org", "port": 22,
                      "keytype": "ssh-ed25519", "fingerprint": "SHA256:def"},
                     ("deploy", "new.example.org", "SHA256:def")),
    "mode": ({"kind": "mode", "was": "open", "mode": "strict"}, ("open", "strict")),
    "connect": ({"kind": "connect", "destination": "203.0.113.7:443"}, ("203.0.113.7:443",)),
    "name": ({"kind": "name", "name": "a.example", "destination": "203.0.113.7:443"}, ("a.example",)),
    "dns": ({"kind": "dns", "name": "a.example"}, ("a.example",)),
    "push": ({"kind": "push", "url": "https://git.example.org/a", "refs": ["refs/heads/main"]},
             ("git.example.org/a",)),
    "http": ({"kind": "http", "method": "POST", "url": "https://api.example.org/x", "rule": "r", "ruleset": "s"},
             ("api.example.org/x",)),
    "mcp": ({"kind": "mcp", "server": "ffuf", "tool": "scan", "arguments": {"a": 1}, "rule": "r", "ruleset": "s"},
            ("ffuf", "scan")),
    "device": ({"kind": "device", "nodes": ["/dev/ttyUSB0"], "rule": "r", "ruleset": "s"}, ("/dev/ttyUSB0",)),
    "canary": ({"kind": "canary", "canary": "aws", "summary": "read"}, ("aws", "read")),
    "tool": ({"kind": "tool", "agent": "claude", "tool": "Bash", "arguments": {"a": 1}, "rule": "r", "ruleset": "s"},
             ("Bash",)),
    "bridge": ({"kind": "bridge", "bridge": "0a1b2c3d", "from": "one", "to": "two", "tool": "read",
                "arguments": "x"}, ("one", "two")),
    "browser": ({"kind": "browser", "url": "https://example.org/login"}, ("example.org/login",)),
}


def launcher_kinds():
    """The kinds sandbox-ai's approvals.what has words for (its source: every `kind == "..."` of that function)."""
    text = "".join((ROOT / "sandbox" / name).read_text() for name in ("approvals_01_questions_store_rules.py",))
    body = text[text.index("\ndef what(question"):]
    body = body[:body.index("\ndef ", 5)]
    return sorted(set(re.findall(r'kind == "([a-z-]+)"', body)))


@pytest.fixture
def german(qapp):
    i18n.set_language("de")
    yield
    i18n.set_language("en")


def test_the_line_of_an_mcp_servers_connection_names_server_destination_and_session(qapp):
    said = pages.describe(EGRESS)
    assert said != "mcp-egress" and "mcp-egress" not in said, said
    assert "ffuf" in said and "example.com:443" in said and "agent-claude-0a16443c" in said, said
    assert "93.184.216.34:443" in said, said  # (the address the name is at)
    alone = pages.describe({**EGRESS, "session": None})
    assert "ffuf" in alone and "example.com:443" in alone and "mcp-egress" not in alone, alone


def test_two_destinations_of_one_server_are_two_different_lines(qapp):
    """Two rows of one session, one kind, one minute looked the same: the missing subject hid what differed."""
    other = {**EGRESS, "name": "api.example.org", "destination": "api.example.org:443"}
    assert pages.describe(EGRESS) != pages.describe(other)


def test_it_is_said_in_german(german):
    said = pages.describe(EGRESS)
    assert "MCP-Server ffuf" in said and "example.com:443" in said and "mcp-egress" not in said, said
    assert pages.kind_name("mcp-egress") == "Verbindung eines MCP-Servers"
    assert pages.why_asked(EGRESS) and "mcp-egress" not in pages.why_asked(EGRESS)


def test_the_table_of_questions_shows_the_destination_also_once_the_time_ran_out(env, qapp, page, german):
    directory = fake_run(env)
    question(directory, "1763500000-7-1", **EGRESS)
    question(directory, "1763500000-7-2", **{**EGRESS, "name": "api.example.org", "destination": "api.example.org:443"})
    (directory / "1763500000-7-2.state").write_text('{"state": "timeout", "tries": 1}')
    page.poll()
    page.state_tabs.setCurrentIndex([key for key, _ in pages.STATE_TABS].index("all"))
    page.poll()
    rows = [[page.open.item(row, column).text() for column in range(page.open.columnCount())]
            for row in range(page.open.rowCount())]
    assert len(rows) == 2, rows
    for row, destination in zip(sorted(rows, key=lambda r: r[2]), ("api.example.org:443", "example.com:443")):
        assert row[1] == "Verbindung eines MCP-Servers", row
        assert "ffuf" in row[2] and destination in row[2] and row[2] != "mcp-egress", row


@pytest.mark.parametrize("kind", launcher_kinds())
def test_no_kind_reaches_a_row_as_its_identifier_and_every_row_has_its_subject(qapp, kind):
    """The scan: every kind sandbox-ai asks with (approvals.what) has a name in words and a line that carries what
    the question is about - a kind added to the launcher fails here until the app says it."""
    assert kind in SAMPLES, f"a new kind of question ({kind}): say it in pages.describe_rich, add its sample here"
    sample, subjects = SAMPLES[kind]
    name, line = pages.kind_name(kind), pages.describe(sample)
    assert name != kind or kind.isalpha(), name  # (push, canary, device: English words as they are; never mcp-egress)
    assert line.strip() != kind and line.strip(), line
    for subject in subjects:
        assert subject in line, (kind, subject, line)


def test_a_kind_nobody_knows_yet_is_said_with_what_it_carries(qapp):
    """A newer sandbox-ai's kind: never its identifier alone - what the question names (its destination, its
    server), or the sentence its host said."""
    said = pages.describe({"kind": "future-kind", "server": "ffuf", "destination": "example.com:443"})
    assert said != "future-kind" and "ffuf" in said and "example.com:443" in said, said
    assert pages.describe({"kind": "future-kind", "question": "do the new thing with x"}) == "do the new thing with x"


def test_what_allow_always_keeps_for_a_server_is_listed_in_words_and_can_be_forgotten(qapp, german):
    rows = backend.remembered_rows({"/srv/app": {"mcp_egress": ["egress:ffuf:example.com:443",
                                                               "egress:ffuf:[2001:db8::1]:8443"], "hosts": ["a.example"]}})
    assert ("/srv/app", "egress:ffuf:example.com:443", "mcp-egress") in rows, rows
    said = pages.remembered_text("egress:ffuf:example.com:443", "mcp-egress")
    assert "MCP-Server ffuf" in said and "example.com:443" in said and not said.startswith("egress:"), said
    assert "[2001:db8::1]:8443" in pages.remembered_text("egress:ffuf:[2001:db8::1]:8443", "mcp-egress")
    assert pages.remembered_kind("mcp-egress") != "mcp-egress" and "MCP" in pages.remembered_kind("mcp-egress")
    assert pages.remembered_text("egress:x\x1b[0m:example.com:443", "mcp-egress").count("\x1b") == 0


def test_every_field_sandbox_ai_remembers_is_listed_with_a_kind_in_words(qapp):
    """The scan: approvals.forget's fields (what approved.json keeps per project) - each is a row of Inspection ›
    Remembered, with its kind in words."""
    text = (ROOT / "sandbox" / "approvals_01_questions_store_rules.py").read_text()
    fields = re.search(r'fields = \(("hosts".*?)\)', text, re.S).group(1)
    fields = re.findall(r'"([a-z_]+)"', fields)
    assert "mcp_egress" in fields and len(fields) >= 9, fields
    rows = backend.remembered_rows({"/p": {field: ["x"] for field in fields}})
    assert len(rows) == len(fields), (fields, rows)
    for _, _, kind in rows:
        assert pages.remembered_kind(kind) != kind, kind
