"""The Board's part SSH key (`--ssh-key NAME`, sandbox-ai ssh-keys): one part per key, connected to the agent, going to and
from the command line as the option does; its properties show what the key reaches and how it is used (never the key); a
part without a name or twice is a problem; the safeguard of a circumvention attempt and the part's help are in every language.
Against a stand-in for sandbox-ai (SandboxAI.host_run answers from a table): nothing reaches a host."""
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QComboBox, QLabel, QPushButton  # noqa: E402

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
    assert not any("ssh-keys add NAME" in text for text in texts(board)), "no command to copy: its button"
    assert board.findChild(QPushButton, "ssh_key_add_button") is not None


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
    assert "SSH keys of ct1 could not be read" in shown and "older than 0.2.76" in shown
    update = board.findChild(QPushButton, "update_button")
    assert update is not None and update.text() == "Update sandbox-ai on ct1"  # (the update itself: update_offer)
    assert board.findChild(QPushButton, "ssh_key_add_button") is None
    known_keys(board, [])
    board.ssh_problems.clear()
    inspect(board, "ssh")
    keep = board.findChild(QPushButton, "ssh_key_add_button")
    assert keep is not None and "kept as a secret on ct1, where the start runs" in keep.toolTip()


def fake_key(kind):
    """A fake key file of KIND (its header built here: no key header spelled out for the privacy check of pushes)."""
    dashes = "-" * 5
    return f"{dashes}BEGIN {kind} PRIVATE KEY{dashes}\nZmFrZQ==\n{dashes}END {kind} PRIVATE KEY{dashes}\n"


def test_a_new_key_is_kept_on_the_boards_host_and_the_part_names_it(board, sai, wait, monkeypatch, tmp_path):
    """(user, 2026-12-23: "Wir wollen immer direkt aus der App eine Lösung haben!") Keep a new key…: a key file of
    this computer (its base64: a secret is one line, on standard input) as a secret of ct1, `ssh-keys add` there, and
    the part names the key; a key with a passphrase is refused before anything is sent."""
    from sandbox_ai_app import ssh_key_add, widgets
    known_keys(board, [])
    node = inspect(board, "ssh")
    key = tmp_path / "id_test"
    key.write_text(fake_key("OPENSSH"))
    stored, added = [], []
    monkeypatch.setattr(sai, "set_secret", lambda name, value, host="local", **k: stored.append((name, value, host))
                        or (0, "", ""))
    monkeypatch.setattr(sai, "secret_exists", lambda name, host="local": False)
    real = sai.host_run

    def host_run(host, *args, **kw):
        if args[:2] == ("ssh-keys", "add"):
            added.append((host, *args))
            return 0, "the key web is kept", ""
        return real(host, *args, **kw)
    monkeypatch.setattr(sai, "host_run", host_run)

    def fill(dialog, path=str(key)):
        dialog.name.setText("web")
        dialog.targets.setText("deploy@www.example.org, 192.0.2.10:2222")
        dialog.from_file.setChecked(True)
        dialog.path.setText(path)
        return True
    assert board.add_ssh_key(node.id, "ct1", run=fill)
    assert wait(lambda: added, 20)
    import base64
    assert stored == [("ssh_key_web", base64.b64encode(key.read_bytes()).decode(), "ct1")]
    assert added == [("ct1", "ssh-keys", "add", "web", "--secret", "ssh_key_web", "--for",
                      "deploy@www.example.org,192.0.2.10:2222")]
    assert wait(lambda: board.board.node(node.id).props["name"] == "web", 10)
    locked = tmp_path / "id_locked"
    locked.write_text(fake_key("ENCRYPTED"))
    widgets.SHOWN.clear()
    board.add_ssh_key(node.id, "ct1", run=lambda dialog: fill(dialog, str(locked)))
    assert wait(lambda: any("passphrase" in text for _title, text, _d in widgets.SHOWN), 10)
    assert len(stored) == 1, "nothing sent"
    assert ssh_key_add.secret_for("my-key") == "ssh_key_my_key"
    # its secret there already: asked first (secret-replace); No keeps it
    monkeypatch.setattr(sai, "secret_exists", lambda name, host="local": True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    board.add_ssh_key(node.id, "ct1", run=fill)
    assert wait(lambda: any("is there already on ct1" in text for _title, text, _d in widgets.SHOWN), 10)
    assert len(stored) == 1, "not replaced"


def test_the_artex_part_of_a_start_on_another_host_opens_its_console_from_the_app(board, monkeypatch):
    """Its console is on ct1's 127.0.0.1: the part's Open the console makes the tunnel itself (artex_open; live check
    against a Mac host, 0.2.87) - no ssh -N -L to copy."""
    inspect(board, "artex")
    shown = " ".join(texts(board))
    assert "ssh -N -L" not in shown and "--artex-tunnel" not in shown
    button = board.findChild(QPushButton, "artex_console_button")
    assert button is not None and button.text() == "Open the console"
