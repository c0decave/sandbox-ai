"""A host that does not answer for a reason the app can fix has that fix where it is said (round-3 audit A3).

The Sessions page said "{host}: no answer (…)" in its summary (an ElidedLabel: no fix button), greyed every button
of the host's starts with "{host} does not answer…" and showed the reason in the row's tooltip; the fix was on the
Hosts page. Now the summary has the fix's button beside it (and in its context menu), the greyed buttons stay enabled
and ask the fix on a click, and the row's right click has the fix first."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QHBoxLayout, QWidget  # noqa: E402

from sandbox_ai_app import backend, ssh_offer, update_offer, widgets  # noqa: E402
from test_remote_parity import MADE, cleaned, env, sai, sandboxes  # noqa: E402,F401 - the fixtures


class Sai:
    directory = "/nonexistent"

    def secrets_unlock(self, *_):
        return 0, "", ""

    def host_key_review(self, *_):
        return {}

    def host_entries(self):
        return [{"name": "local", "kind": "local"}, {"name": "lab", "kind": "ssh", "ssh": "admin@192.0.2.10"}]


@pytest.fixture
def row(qapp, monkeypatch):
    monkeypatch.setattr(backend, "TOO_OLD_SAID", {})
    monkeypatch.setattr(backend, "SSH_SAID", {})
    page = QWidget()
    page.sai, page.read = Sai(), []
    page.refresh = lambda: page.read.append(1)
    layout = QHBoxLayout(page)
    page.label = widgets.ElidedLabel(about=30)
    layout.addWidget(page.label)
    page.show()
    yield page
    page.close()
    page.deleteLater()


def test_an_elided_label_offers_the_update_of_what_its_whole_text_says(row, monkeypatch):
    ran = []
    monkeypatch.setattr(update_offer, "run", lambda parent, sai, host, then=None, from_here=False:
                        ran.append((host, then)) or True)
    row.label.setText("lab: too old", whole="lab: too old\n" + backend.too_old("the sandbox-ai of lab is older", "lab"))
    offer = row.label.__dict__.get("update_offer")
    assert offer is not None and not offer.isHidden() and offer.text() == "Update sandbox-ai on lab"
    assert row.label.fix_entry()[0] == "Update sandbox-ai on lab"
    offer.click()
    assert ran and ran[0][0] == "lab"
    ran[0][1]()
    assert row.read == [1]
    row.label.setText("fine")
    assert offer.isHidden() and row.label.fix_entry() is None


def test_an_elided_label_offers_the_ssh_fix(row, monkeypatch):
    offered = []
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai, host, problem, then=None:
                        offered.append((host, problem)))
    row.label.setText(backend.ssh_noted("lab: no answer", "lab", "host-key-changed") + " (ssh said so)")
    fix = row.label.__dict__.get("ssh_fix")
    assert fix is not None and not fix.isHidden() and fix.text() == "Trust the new key…"
    fix.click()
    assert offered == [("lab", "host-key-changed")]


def test_the_sessions_page_offers_the_fix_of_a_host_that_does_not_answer(sandboxes, sai, monkeypatch, qapp):
    page, instance = sandboxes
    monkeypatch.setattr(backend, "SSH_SAID", {})
    offered = []
    monkeypatch.setattr(ssh_offer, "offer", lambda parent, sai, host, problem, then=None:
                        offered.append((host, problem, then)))
    monkeypatch.setattr(sai, "host_key_review", lambda *a, **k: {}, raising=False)
    page.remote_names = ["ct1"]
    page.remote_flight["ct1"] = 7
    error = ValueError("the SSH host key of ct1 changed (it is not the one sandbox-ai knows): hosts test ct1")
    assert page.host_problem_fix("ct1", error) == ("ssh", "host-key-changed")
    # (audit r4 P13: a host that is not reached has a fix too - tested again, else its Hosts page; none without ssh's
    # own words for it)
    assert page.host_problem_fix("ct1", ValueError("ssh: connect to host 192.0.2.10 port 22: timed out")) == \
        ("ssh", "unreachable")
    assert page.host_problem_fix("ct1", ValueError("exit status 1: no such session")) is None
    page.remote_problems["ct1"] = str(error)
    page.remote_fixes["ct1"] = page.host_problem_fix("ct1", error)
    page.instances = {instance.key: instance}
    page.update_buttons() if hasattr(page, "update_buttons") else None
    page.remote_buttons(instance) if hasattr(page, "remote_buttons") else None
    why = page.cut_why(instance)
    assert "ct1 does not answer." in why and ssh_offer.problem_of(why) == ("ct1", "host-key-changed")
    stop = page.stop_button
    widgets.set_enabled(stop, False, page.unanswered("ct1", "ct1 does not answer (last seen 5 s ago): its state now "
                                                            "is not known."))
    assert stop.isEnabled() and widgets.fix_of(stop) is not None and stop.property("fix") == "true"
    widgets.fix_of(stop)()
    assert [(host, problem) for host, problem, _then in offered] == [("ct1", "host-key-changed")]
    entry = page.host_fix_entry("ct1")
    assert entry[0] == "Trust the new key…" and entry[1] is True
    entry[3]()
    assert len(offered) == 2
    page.remote_fixes.pop("ct1")
    assert page.host_fix_entry("ct1") is None
    widgets.set_enabled(stop, False, page.unanswered("ct1", "ct1 does not answer, plainly."))
    assert not stop.isEnabled(), "nothing here fixes a host that is off: greyed as before"
