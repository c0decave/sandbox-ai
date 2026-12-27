"""LLM servers, Clone… (user 2026-12-11): a name asked (NAME-2 offered, a free one), `llm clone NAME NEW` on the
host, the copy selected and its Edit… opened; in the right-click menu too; a taken or bad name never runs."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import llm_page, widgets  # noqa: E402
from test_llm_page import LOCAL_SERVER, env, sai  # noqa: E402,F401 - the fixtures


def page_with(sai, names):
    sai.answers[("local", ("llm", "list", "--json"))] = (0, json.dumps([dict(LOCAL_SERVER, name=n) for n in names]), "")
    page = llm_page.LlmPage(sai)
    page.show()
    page.servers.selectRow(0)
    return page


def test_clone_asks_a_free_name_runs_llm_clone_and_opens_the_copys_edit(qapp, sai, monkeypatch):
    page = page_with(sai, ["lm", "lm-2"])
    offered, edited = [], []
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText",
                        lambda *a, **k: offered.append(k.get("text")) or ("lm-copy", True))
    monkeypatch.setattr(page, "edit", lambda: edited.append(widgets.selected_keys(page.servers)))
    sai.answers[("local", ("llm", "clone", "lm", "lm-copy"))] = (0, "lm-copy: a copy of lm", "")
    sai.asked.clear()
    # the list read again after the clone: the copy is there
    sai.answers[("local", ("llm", "list", "--json"))] = (0, json.dumps(
        [dict(LOCAL_SERVER, name=n) for n in ("lm", "lm-2", "lm-copy")]), "")
    page.clone()
    assert offered == ["lm-3"], "the first free NAME-N"
    assert ("llm", "clone", "lm", "lm-copy") in [args for _, args in sai.asked]
    assert edited == [["lm-copy"]]
    assert "lm-copy: a copy of lm." in page.status.text()
    page.close()


@pytest.mark.parametrize("answer", ["lm-2", "--replace", "bad name!", ""])
def test_a_taken_bad_or_empty_name_never_runs(qapp, sai, monkeypatch, answer):
    page = page_with(sai, ["lm", "lm-2"])
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: (answer, True))
    sai.asked.clear()
    page.clone()
    assert not [args for _, args in sai.asked if args[:2] == ("llm", "clone")]
    page.close()


def test_clone_waits_for_one_selected_server(qapp, sai):
    page = page_with(sai, ["lm", "lm-2"])
    assert page.clone_button.isEnabled()
    page.servers.selectAll()
    assert not page.clone_button.isEnabled()
    page.servers.clearSelection()
    assert not page.clone_button.isEnabled()
    page.close()


def test_clone_on_a_host_older_than_the_command_says_to_update_it(qapp, sai, monkeypatch):
    """Review 0.2.77 (hosts): a host without `llm clone` answered with its usage ("invalid choice: 'clone'"); the page
    said that and nothing of what to do - it says to update the host (as the other commands new in a release do)."""
    page = llm_page.LlmPage(sai)
    page.show()
    page.host_box.setCurrentIndex(page.host_box.findData("ct1"))
    page.servers.selectRow(0)
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("gpu-copy", True))
    usage = ("usage: sandbox-ai llm [-h] {list,show,remove,share,add} ...\n"
             "sandbox-ai llm: error: argument command: invalid choice: 'clone' (choose from 'list', 'show')")
    sai.answers[("ct1", ("llm", "clone", "gpu", "gpu-copy"))] = (2, "", usage)
    page.clone()
    text = page.status.text()
    assert "ct1" in text and "invalid choice" not in text, text
    offer = page.status.__dict__.get("update_offer")
    assert offer is not None and offer.isVisibleTo(page) and offer.text() == "Update sandbox-ai on ct1"
    assert page.clone_after is None
    page.close()
