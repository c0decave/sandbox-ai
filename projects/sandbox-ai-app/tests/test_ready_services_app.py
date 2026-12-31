"""The ready services (--service postgres, redis ...: sandbox-ai's own Containerfiles with "ready" in images templates)
in the app, offscreen: the start form's --service chooser has them as a section (name, version, what it is; a second of
a kind named apart: postgres2:postgres), the Board's image chooser lists them first with their release, and the rows
the backend reads for a host are its templates' ready ones (an older host: none, the free spec stays)."""
from types import SimpleNamespace

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import board_view as BV, ready_services as RS  # noqa: E402

ROWS = [{"template": "redis", "image": "redis", "ready": True, "version": "7.4.12", "about": "key-value store",
         "variables": ["REDIS_URL"]},
        {"template": "pcap", "image": "pcap", "about": "tcpdump"},
        {"template": "postgres", "image": "postgres", "ready": True, "version": "17.11",
         "about": "relational SQL database", "variables": ["DATABASE_URL", "PGHOST"]}]


def test_ready_rows_labels_and_lines():
    assert [row["template"] for row in RS.ready_rows(ROWS)] == ["postgres", "redis"]
    assert RS.ready_rows(None) == [] and RS.ready_rows([{"template": "x"}]) == []
    assert RS.label(ROWS[2]) == "postgres 17.11 · relational SQL database"
    assert "DATABASE_URL, PGHOST" in RS.tooltip(ROWS[2])
    assert RS.ready_line("postgres") == "postgres"
    assert RS.ready_line("postgres", ["postgres", "x:image=y"]) == "postgres2:postgres"
    assert RS.ready_line("postgres", ["postgres", "postgres2:postgres"]) == "postgres3:postgres"


def test_the_start_forms_service_chooser_offers_the_ready_services(qapp):
    from sandbox_ai_app import ui
    field = ui.ListField(choices=True, option="--service")
    field.ready = RS.ready_rows(ROWS)
    field.set_choices(["mine"], "local")
    actions = field.pick.menu().actions()
    texts = [action.text() for action in actions]
    assert texts[0] == "mine" and "Ready services" in texts
    assert "postgres 17.11 · relational SQL database" in texts and "redis 7.4.12 · key-value store" in texts
    postgres = next(action for action in actions if action.text().startswith("postgres "))
    assert "DATABASE_URL" in postgres.toolTip()
    postgres.trigger()
    postgres.trigger()
    assert field.value() == ["postgres", "postgres2:postgres"]
    field.set_choices([], "local")  # none of yours: the ready ones still, then where one of yours is added
    texts = [action.text() for action in field.pick.menu().actions()]
    assert "Ready services" in texts and "Your images" in texts and texts[-1].endswith("add one…")
    field.deleteLater()


def test_the_boards_image_chooser_lists_the_ready_services_first_with_their_release(qapp):
    board = SimpleNamespace(user_images=[], user_images_failed=False, host=lambda: "local",
                            host_words=lambda: "this computer",
                            image_templates={row["template"]: row for row in ROWS})
    board.offered_templates = lambda: BV.BoardPage.offered_templates(board)
    combo = QtWidgets.QComboBox()
    combo.setEditable(True)
    BV.BoardPage.fill_image_combo(board, combo, "")
    items = [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]
    named = [data for _text, data in items if data in ("postgres", "redis", "pcap")]
    assert named == ["postgres", "redis", "pcap"], "the ready ones first"
    assert ("postgres 17.11 · relational SQL database · ready, built when needed", "postgres") in items
    assert any(text.startswith("pcap · sandbox-ai's own") for text, _ in items)


def test_the_start_choices_of_a_host_carry_its_ready_services(monkeypatch):
    from sandbox_ai_app import backend
    sai = backend.SandboxAI()
    for name in ("user_images", "host_mcp_servers", "host_kits", "host_identities", "host_vpn_profiles"):
        if hasattr(sai, name):
            monkeypatch.setattr(sai, name, lambda *a, **k: [])
    monkeypatch.setattr(sai, "service_templates", lambda host="local": ROWS)
    found, _problems = sai.host_start_choices("local")
    assert [row["template"] for row in found[RS.READY]] == ["postgres", "redis"]
    monkeypatch.setattr(sai, "service_templates", lambda host="local": (_ for _ in ()).throw(ValueError("old")))
    found, _problems = sai.host_start_choices("local")
    assert RS.READY not in found, "an older host: none offered, the rest still"
