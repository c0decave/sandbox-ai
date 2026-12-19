"""The Board's part SSH key (`--ssh-key NAME`, sandbox-ai ssh-keys): one part per key, connected to the agent, going to and
from the command line as the option does; its properties show what the key reaches and how it is used (never the key); a
part without a name or twice is a problem; the safeguard of a circumvention attempt and the part's help are in every language.
Against a stand-in for sandbox-ai (SandboxAI.host_run answers from a table): nothing reaches a host."""
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QComboBox, QLabel  # noqa: E402

from sandbox_ai_app import backend, board as B, board_icons, help_texts, i18n, live_parts, safeguards_view  # noqa: E402
from test_remote_parity import MADE, answer, asked, cleaned, env, sai, synchronous  # noqa: E402,F401
from test_board_devices import board, inspect, no_cache  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
KEYS = [{"name": "deploy", "secret": "DEPLOY_KEY", "targets": ["deploy@www.example.org", "192.0.2.10:2222"], "mode": "mcp",
         "known_hosts": [], "commands": "read-free", "allowlist": [], "transfers": "no-secrets", "max_transfer": 52428800},
        {"name": "agentic", "secret": "AG_KEY", "targets": ["192.0.2.7"], "mode": "agent", "known_hosts": [],
         "commands": "ask-all", "allowlist": [], "transfers": "off", "max_transfer": 1000}]


def test_a_key_part_is_the_option_ssh_key_and_goes_to_and_from_the_command_line(sai):
    board = B.from_argv(sai, "claude", ["--ssh-key", "deploy", "-sy", "db", "--ssh-key", "deploy"])
    nodes = board.of_kind("ssh")
    assert [node.props["name"] for node in nodes] == ["deploy", "db"], "one part per key, named once"
    assert all(board.connected(node) for node in nodes) and nodes[0].title().endswith("deploy")
    assert B.values(board, sai)[1]["--ssh-key"] == ["deploy", "db"]
    argv = B.to_argv(sai, board)
    assert argv.count("--ssh-key") == 2 and B.to_argv(sai, B.from_argv(sai, "claude", argv)) == argv
    assert B.from_argv(sai, "claude", []).of_kind("ssh") == [], "no part where none is named"


def test_a_part_not_connected_is_not_used_and_one_without_a_name_is_a_problem(sai):
    board = B.from_argv(sai, "claude", ["--ssh-key", "deploy"])
    node = board.of_kind("ssh")[0]
    board.edges = {edge for edge in board.edges if node.id not in edge}
    assert "--ssh-key" not in B.values(board, sai)[1]
    board.edges.add((board.first("agent").id, node.id))
    node.props["name"] = ""
    found = B.ssh_key_problems(board)
    assert [(problem.level, problem.node) for problem in found] == [("error", node.id)] and "needs the name" in found[0].text
    node.props["name"] = "Bad Name"
    assert "no name of an SSH key" in B.ssh_key_problems(board)[0].text
    two = B.from_argv(sai, "claude", ["--ssh-key", "deploy"])
    two.add("ssh", name="deploy")
    assert [problem.level for problem in B.ssh_key_problems(two)] == ["warning"]


def test_the_kind_has_its_help_icon_column_and_live_row_in_every_language():
    assert "ssh" in B.KINDS and not B.KINDS["ssh"].single and B.KINDS["ssh"].column == 2
    assert (B.OWNER["--ssh-key"], live_parts.kind_of("--ssh-key")) == ("ssh", "ssh")
    assert board_icons.name_of("ssh") == "ssh", "an icon of its own, not the fallback"
    tip = help_texts.TIPS["kind.ssh"]
    assert "ssh_exec" in tip.does.en and "ssh_exec" in tip.does.de and tip.section == "mcp"
    for language in ("de", "pl", "fi"):
        i18n.set_language(language)
        try:
            assert i18n.tr("SSH key") != "SSH key" and i18n.tr(B.KINDS["ssh"].help) != B.KINDS["ssh"].help
            assert language == "de" or i18n.table(language, "tips")[tip.does.en]  # (the (?) texts: their own file)
            assert i18n.tr(safeguards_view.TITLES["ssh-circumvention"]) != safeguards_view.TITLES["ssh-circumvention"]
        finally:
            i18n.set_language("en")


def test_the_safeguard_kind_of_a_circumvention_attempt_is_titled_and_grouped():
    assert safeguards_view.kind_title("ssh-circumvention") == "the agent tried to get round the rules of an SSH key"
    assert "{count}" in safeguards_view.GROUPED["ssh-circumvention"]


def test_the_keys_of_a_host_come_from_ssh_keys_list(sai):
    answer(sai, ("ssh-keys", "list", "--json"), __import__("json").dumps(KEYS), host="ct1")
    rows = sai.host_ssh_keys("ct1")
    assert [row["name"] for row in rows] == ["deploy", "agentic"] and sai.asked[-1] == ("ct1", ("ssh-keys", "list", "--json"))
    answer(sai, ("ssh-keys", "list", "--json"), "[]", host="ct1")
    assert sai.host_ssh_keys("ct1") == []
    answer(sai, ("ssh-keys", "list", "--json"), "{}", host="ct1")
    with pytest.raises(ValueError):
        sai.host_ssh_keys("ct1")


def known_keys(page, rows=KEYS):
    page.ssh_known = {page.host(): rows}
    page.ssh_read_at = {page.host(): time.monotonic()}


def rows_of(page):
    layout = page.inspector
    return [(layout.itemAt(i, layout.ItemRole.LabelRole), layout.itemAt(i, layout.ItemRole.FieldRole))
            for i in range(layout.rowCount())]


def texts(page):
    found = []
    for label, field in rows_of(page):
        for item in (label, field):
            widget = item.widget() if item is not None else None
            if isinstance(widget, QLabel):
                found.append(widget.text())
    return found


def test_the_inspector_chooses_a_key_and_says_what_it_reaches_never_the_key(board):
    known_keys(board)
    node = inspect(board, "ssh")
    assert node.props["name"] == "deploy", "the first key of the host, not on the board yet"
    shown = texts(board)
    assert any("deploy@www.example.org, 192.0.2.10:2222" in text for text in shown)
    assert any("what only reads runs at once" in text for text in shown) and any("no keys, no secrets" in text for text in shown)
    assert not any("DEPLOY_KEY" in text for text in shown), "not even the name of its secret"
    combos = [field.widget() for _, field in rows_of(board) if field is not None and isinstance(field.widget(), QComboBox)]
    assert [combos[0].itemText(i) for i in range(combos[0].count())] == ["deploy", "agentic"]
    combos[0].setCurrentIndex(1)
    combos[0].activated.emit(1)
    assert board.board.node(node.id).props["name"] == "agentic"
    shown = texts(inspect(board, "ssh") and board)
    assert any("mode agent: a key container whose socket the agent's sandbox gets" in text for text in shown)
    assert not any("Commands" == text or "no keys, no secrets" in text for text in shown), "a key container has no commands or transfers of its own"


def test_a_second_part_takes_the_next_key_and_a_host_without_keys_says_how_to_add_one(board):
    known_keys(board)
    board.add_node("ssh")
    board.add_node("ssh")
    assert [n.props["name"] for n in board.board.of_kind("ssh")] == ["deploy", "agentic"]
    known_keys(board, [])
    board.board.of_kind("ssh")[0].props["name"] = "typed-name"
    inspect(board, "ssh")
    assert any("ssh-keys add NAME --secret SECRET --for HOST" in text for text in texts(board))


def test_a_host_without_ssh_keys_commands_is_told_to_update_and_a_host_with_none_where_to_add_one(board, sai, wait):
    """Final review B: the keys of a host before 0.2.76 could not be read, and the part said "Keep a key first" as if there
    were none; a host with none did not say the key is kept on that host."""
    answer(sai, ("ssh-keys", "list", "--json"), "", status=2,
           err="sandbox-ai: error: argument command: invalid choice: 'ssh-keys' (choose from 'list', ...)")
    board.ssh_known, board.ssh_read_at = {}, {}
    board.ssh_keys()
    assert wait(lambda: "ct1" in board.__dict__.get("ssh_problems", {}), 20)
    inspect(board, "ssh")
    shown = " ".join(texts(board))
    assert "SSH keys of ct1 could not be read" in shown and "older than 0.2.76" in shown and "update" in shown.lower()
    assert "Keep a key first" not in shown
    known_keys(board, [])
    board.ssh_problems.clear()
    inspect(board, "ssh")
    assert "kept on ct1, where the start runs" in " ".join(texts(board))


def test_the_artex_part_of_a_start_on_another_host_says_its_console_is_there_behind_an_ssh_tunnel(board, monkeypatch):
    monkeypatch.setattr(board.sai, "artex_ssh_hint", lambda host, port: None)  # (a host sandbox-ai cannot say)
    node = inspect(board, "artex")
    shown = " ".join(texts(board))
    assert "console is on ct1's 127.0.0.1, not this computer's" in shown and "-L 8787:127.0.0.1:8787" in shown
    node.props["--artex-port"] = "9000"
    inspect(board, "artex")
    assert "-L 9000:127.0.0.1:9000" in " ".join(texts(board))
    # Review round 4 of 0.2.84, finding 6: the host's real command (its address, port, key), not USER@ADDRESS.
    monkeypatch.setattr(board.sai, "artex_ssh_hint",
                        lambda host, port: f"ssh -N -L {port}:127.0.0.1:{port} -p 2222 tester@192.0.2.10")
    inspect(board, "artex")
    shown = " ".join(texts(board))
    assert "ssh -N -L 9000:127.0.0.1:9000 -p 2222 tester@192.0.2.10" in shown and "USER@ADDRESS" not in shown, shown
