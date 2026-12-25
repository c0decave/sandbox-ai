"""Allow the name at every address (the user's approvals history 2026-12-21, B2: a released name on a CDN with rotating
addresses asked 120 times, Allow always and Allow the name ended nothing): where sandbox-ai offers it (name_offer
"every_address": the name is released and still asks at a far address), the Allow the name menu has the one answer that
ends those questions - sent as approvals allow ID --name --every-address for the run, here and to another host; its
tooltip says honestly what it gives away; the again note points to it, in the app's language. Nowhere else."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import backend, i18n, pages  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)

NAME = "cdn.example.com"
RELEASED = {"kind": "connect", "destination": "151.101.1.1:443", "address": "151.101.1.1", "port": 443,
            "protocol": "tls", "host": NAME,
            "name_offer": {"name": NAME, "proof": "certificate", "claimed": "sni", "every_address": True},
            "again": {"name": NAME, "count": 7, "addresses": 7, "here": 1, "released": "pinned"}}
PLAIN = {**RELEASED, "name_offer": {"name": NAME, "proof": "certificate", "claimed": "sni"},
         "again": {"name": NAME, "count": 2, "addresses": 2, "here": 1}}


def answers_to(page, monkeypatch):
    calls = []

    def answer(ident, decision, scope="once", name=False, open_only=False, every_address=False):
        calls.append((ident, decision, scope, name, every_address))
        return 0, "done", ""
    monkeypatch.setattr(page.sai, "answer", answer)
    return calls


def test_the_name_at_every_address_is_one_click_where_it_is_offered(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-1-1", **RELEASED)
    page.poll()
    calls = answers_to(page, monkeypatch)
    select(page, "1763600000-1-1")
    action = page.name_actions["every"]
    assert action.text() == "Allow the name at every address" and action.isVisible() and action.isEnabled()
    assert "the agent picks the address (not checked before the connection)" in action.toolTip()
    assert "certificate" in action.toolTip()
    action.trigger()
    assert wait(lambda: calls and not page.answers)
    assert calls == [("1763600000-1-1", "allow", "run", True, True)]


def test_not_offered_before_the_name_is_released(env, qapp, page, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-2-1", **PLAIN)
    page.poll()
    select(page, "1763600000-2-1")
    assert not page.name_actions["every"].isVisible() and not page.name_actions["every"].isEnabled()
    assert page.name_actions["run"].isEnabled()
    assert pages.name_refused(page, page.current(), "every") == "Offered where the name keeps asking at new addresses."


def test_the_again_note_points_to_it_in_every_language(qapp):
    said = pages.describe(RELEASED)
    assert "the name is released; use Allow the name at every address to end these questions" in said
    assert "use Allow the name at every address" not in pages.describe(PLAIN)
    for language, word in (("de", "Namen an jeder Adresse erlauben"), ("pl", "Zezwól na nazwę pod każdym adresem"),
                           ("fi", "Salli nimi jokaisessa osoitteessa")):
        i18n.set_language(language)
        try:
            assert word in pages.describe(RELEASED), language
            assert pages.tr("Allow the name at every address") == word
        finally:
            i18n.set_language("en")


def test_another_hosts_question_keeps_the_offer_and_is_answered_there_with_it(env, qapp, page, wait, monkeypatch):
    remote = backend.RemoteQuestion("ct1", {"id": "1763600000-3-1", "run": "codex-1", "question": "connect to x",
                                            "state": "open", "max_scope": "always", **RELEASED})
    assert remote["name_offer"]["every_address"] is True and backend.every_address_offer(remote)
    shaky = backend.RemoteQuestion("ct1", {**remote, "name_offer": {**RELEASED["name_offer"], "every_address": "yes"}})
    assert not backend.every_address_offer(shaky)
    sent = []
    monkeypatch.setattr(page.sai, "host_answer", lambda host, argv, timeout=None: sent.append((host, argv)) or
                        (0, "done", ""))
    monkeypatch.setattr(page.sai, "takes_open_only", lambda host: False, raising=False)
    page.questions[("ct1", "codex-1", "1763600000-3-1")] = ("codex-1", remote, "ct1")
    page.answer("allow", "run", entry=("codex-1", remote, "ct1"), name=True, every_address=True)
    assert wait(lambda: sent)
    assert sent[0] == ("ct1", ["approvals", "allow", "1763600000-3-1", "--scope", "run", "--name", "--every-address"])


def test_the_backend_sends_every_address_only_with_the_name_for_the_run(env, qapp):
    sai = backend.SandboxAI()
    sent = []
    sai.call = lambda *argv, **kwargs: sent.append(argv) or (0, "", "")
    assert sai.answer("1763600000-4-1", "allow", "run", name=True, every_address=True) == (0, "", "")
    assert "--every-address" in sent[-1] and "--name" in sent[-1]
    assert sai.answer("1763600000-4-1", "allow", "once", name=True, every_address=True)[0] == 2
    assert sai.answer("1763600000-4-1", "allow", "run", every_address=True)[0] == 2
