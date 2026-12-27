"""Certificates and TLS… (user 2026-12-12: curl -k in a sandbox gave "Connection reset by peer" for a server whose certificate the
system does not trust, and "und es muss auch in der App einstellbar sein"): the window that lifts it for a RUNNING sandbox
(Terminals/Sessions › Network, Network allowances' button, a refused certificate in the Blocked list, the right-click menu of a
Connections record) - allow or deny it per host (approvals kinds RUN untrusted-certs@HOST=VALUE), trust a CA file for a host (net
allow RUN --upstream-ca HOST=FILE), pass a host unopened (net allow RUN --no-inspect HOST), each with --keep for later starts;
and the start form: --upstream-ca in the Connection proxy part, the decision in the decide field."""
import json
import os
import sys
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402

from sandbox_ai_app import approvals_sections as AS, backend, certificates_window as CW, decide_field as DF  # noqa: E402
from test_response_pane_app import answered, choose, env  # noqa: E402,F401 - the Connections page's harness

RUN = "web-1"


class FakeSai:
    """host_run as the window asks it: `approvals kinds RUN --json`, `net show RUN --json`, and the commands it sends."""

    def __init__(self, decide=None, forbidden=(), max_scope="always", tls=None):
        self.decide, self.forbidden, self.max_scope = dict(decide or {}), list(forbidden), max_scope
        self.tls = tls or {}
        self.asked, self.failure = [], None

    def host_run(self, host, *args, timeout=120, **more):
        args = list(args)
        self.asked.append((host, args))
        if args[:2] == ["net", "show"]:
            return 0, json.dumps({"run": RUN, "https": [], "tcp": [], **({"tls": self.tls} if self.tls else {})}), ""
        if args[:2] == ["approvals", "kinds"]:
            words = [a for a in args[3:] if "=" in a]
            if words and self.failure:
                return 1, "", self.failure
            for word in words:
                key, _, value = word.partition("=")
                if value == "default":
                    self.decide.pop(key, None)
                else:
                    self.decide[key] = value
            return 0, json.dumps({"decide": self.decide, "answered": 0, "forbidden": self.forbidden,
                                  "max_scope": self.max_scope}), ""
        if args[:2] in (["net", "allow"], ["net", "revoke"]):
            if self.failure:
                return 1, "", self.failure
            return 0, "", ""
        return 0, "", ""

    def commands(self):
        """What it was told to change: [argv]."""
        return [args for _, args in self.asked if args[:2] in (["net", "allow"], ["net", "revoke"])
                or (args[:2] == ["approvals", "kinds"] and any("=" in a for a in args[3:]))]


@pytest.fixture
def opened(qapp, wait):
    windows = []

    def make(sai=None, host="local", **kwargs):
        sai = sai or FakeSai()
        window = CW.CertificatesWindow(None, sai, host, RUN, **kwargs)
        windows.append(window)
        assert wait(lambda: window.reading is None and sai.asked, 20)
        return window, sai
    yield make
    for window in windows:
        window.timer.stop()
        window.deleteLater()


def test_the_window_lists_what_the_run_decides_and_was_given(opened):
    window, _ = opened(FakeSai(decide={"untrusted-certs@grid.example.org": "allow", "untrusted-certs": "ask", "pushes": "deny"},
                               tls={"no_inspect": ["a.example.org"], "upstream_ca": ["b.example.org"]}))
    assert window.windowTitle() == "Certificates and TLS of web-1"
    assert [window.tabs.tabText(i) for i in range(4)] == ["Untrusted certificates", "Trust a CA", "Pass unopened",
                                                           "Revocation"]
    rows = [(window.cert_tree.topLevelItem(i).text(0), window.cert_tree.topLevelItem(i).text(1))
            for i in range(window.cert_tree.topLevelItemCount())]
    assert rows == [("every host of this run", "Ask"), ("grid.example.org", "Allow")]  # (not the pushes decision)
    assert window.ca_tree.topLevelItem(0).text(0) == "b.example.org"
    assert window.open_tree.topLevelItem(0).text(0) == "a.example.org"


def test_apply_sends_the_decision_and_keep_adds_the_flag(opened, wait):
    window, sai = opened()
    window.cert_host.setText("Lab.Example.test")
    assert window.cert_value.currentData() == "allow" and window.cert_apply.isEnabled()
    window.cert_apply.click()
    assert wait(lambda: sai.commands(), 20)
    assert sai.commands() == [["approvals", "kinds", RUN, "untrusted-certs@lab.example.test=allow", "--json"]]
    assert wait(lambda: not window.working and window.cert_tree.topLevelItemCount() == 1, 20)
    assert "Done" in window.message.text()
    window.cert_keep.setChecked(True)
    window.cert_host.setText("")
    window.cert_value.setCurrentIndex(window.cert_value.findData("ask"))
    window.cert_apply.click()
    assert wait(lambda: len(sai.commands()) == 2, 20)
    assert sai.commands()[1] == ["approvals", "kinds", RUN, "untrusted-certs=ask", "--keep", "--json"]


def test_back_to_the_default_takes_a_setting_away(opened, wait):
    window, sai = opened(FakeSai(decide={"untrusted-certs@grid.example.org": "allow"}))
    window.cert_tree.setCurrentItem(window.cert_tree.topLevelItem(0))
    assert window.cert_remove.isEnabled()
    window.cert_remove.click()
    assert wait(lambda: sai.commands(), 20)
    assert sai.commands() == [["approvals", "kinds", RUN, "untrusted-certs@grid.example.org=default", "--json"]]
    assert wait(lambda: window.cert_tree.topLevelItemCount() == 0, 20)


def test_a_bad_host_is_not_sent(opened):
    window, sai = opened()
    for bad in ("not a host", "https://x.example", "-x.example", "x.example/path"):
        window.cert_host.setText(bad)
        assert not window.cert_apply.isEnabled(), bad
    window.cert_host.setText("")
    assert window.cert_apply.isEnabled()  # (empty: the whole run)


def test_the_policy_greys_what_it_forbids_with_why(opened):
    window, _ = opened(FakeSai(forbidden=["untrusted-certs"]))
    enabled = [window.cert_value.model().item(i).isEnabled() for i in range(window.cert_value.count())]
    assert [window.cert_value.itemData(i) for i in range(window.cert_value.count())] == ["deny", "ask", "allow", "allow-logins"]
    assert enabled == [True, False, False, False]
    assert window.cert_value.currentData() == "deny"
    assert "forbids loosening" in window.cert_value.itemData(2, Qt.ItemDataRole.ToolTipRole)
    window2, _ = opened(FakeSai(max_scope="once"))
    assert [window2.cert_value.model().item(i).isEnabled() for i in range(3)] == [True, False, False]
    window3, _ = opened(FakeSai(max_scope="run"))
    assert not window3.cert_keep.isEnabled()  # (nothing is kept for later starts under a policy that approves for the run)


def test_trust_a_ca_and_pass_unopened_send_the_net_commands(opened, wait, tmp_path, monkeypatch):
    from sandbox_ai_app import certificates_window
    asked = []  # (each loosens the run's network: asked first - net-allow - and here said yes to)
    monkeypatch.setattr(certificates_window, "ask_first", lambda *args, **kw: asked.append(args[1]) or True)
    window, sai = opened(FakeSai(tls={"no_inspect": ["u.example.org"], "upstream_ca": ["c.example.org"]}))
    ca = tmp_path / "ca.pem"
    ca.write_text("x")
    window.ca_host.setText("Grid.Example.org")
    assert not window.ca_apply.isEnabled()  # (a file is needed too)
    window.ca_file.setText(str(ca))
    window.ca_keep.setChecked(True)
    window.ca_apply.click()
    assert wait(lambda: sai.commands(), 20)
    assert sai.commands()[0] == ["net", "allow", RUN, "--upstream-ca", f"grid.example.org={ca}", "--keep"]
    assert wait(lambda: not window.working, 20)
    window.open_host.setText("*.corp.example.org")
    window.open_apply.click()
    assert wait(lambda: len(sai.commands()) == 2, 20)
    assert sai.commands()[1] == ["net", "allow", RUN, "--no-inspect", "*.corp.example.org"]
    assert asked == ["net-allow", "net-allow"]
    assert wait(lambda: not window.working, 20)
    window.ca_tree.setCurrentItem(window.ca_tree.topLevelItem(0))
    window.ca_remove.click()
    assert wait(lambda: len(sai.commands()) == 3, 20)
    assert sai.commands()[2] == ["net", "revoke", RUN, "--upstream-ca", "c.example.org"]
    assert wait(lambda: not window.working, 20)
    window.open_tree.setCurrentItem(window.open_tree.topLevelItem(0))
    window.open_remove.click()
    assert wait(lambda: len(sai.commands()) == 4, 20)
    assert sai.commands()[3] == ["net", "revoke", RUN, "--no-inspect", "u.example.org"]


def test_a_refusal_of_the_command_is_said_and_nothing_is_claimed_done(opened, wait):
    window, sai = opened()
    sai.failure = "the administrator's policy forbids loosening untrusted-certs (forbid_decide)"
    window.cert_host.setText("grid.example.org")
    window.cert_apply.click()
    assert wait(lambda: not window.working, 20)
    assert window.message.text().startswith("Not done:") and "forbid_decide" in window.message.text()


def test_it_goes_to_the_hosts_command_line_and_ends_with_the_run(opened, wait):
    alive = {"yes": True}
    window, sai = opened(host="lab", alive=lambda: alive["yes"])
    assert all(host == "lab" for host, _ in sai.asked) and window.windowTitle().endswith("on lab")
    alive["yes"] = False
    window.tick()
    assert window.ended and "has ended" in window.notice.text() and not window.cert_apply.isEnabled()


def test_a_preselect_chooses_the_tab_the_host_the_value_and_keep(opened):
    window, _ = opened(preselect={"tab": "ca", "host": "grid.example.org", "value": "allow", "keep": True})
    assert window.tabs.currentIndex() == 1
    assert window.ca_host.text() == window.cert_host.text() == window.open_host.text() == "grid.example.org"
    assert window.cert_keep.isChecked() and window.cert_value.currentData() == "allow"


def test_the_blocked_list_offers_the_lifts_of_a_refused_certificate(opened, wait, monkeypatch):
    sai = FakeSai()
    section = AS.BlockedSection(sai, type("Header", (), {"runs": {}, "records": lambda self: [], "run": lambda self: None,
                                                        "remote_target": lambda self: None})())
    entry = {"run": RUN, "kind": "certificate", "what": "connection to grid.example.org: the certificate is not trusted "
             "(self-signed)", "time": "2026-12-12T10:00:00Z", "count": 1, "mirrored": True, "certificate_host": "grid.example.org",
             "certificate_why": "self-signed", "actions": ["allow-guard", "trust-ca", "pass-unopened"],
             "guard": {"category": "untrusted-certs", "host": "grid.example.org", "value": "allow",
                       "key": "untrusted-certs@grid.example.org"}}
    section.entries = [entry]
    section.show_entries()
    section.table.selectRow(0)
    assert section.allow_guard.isEnabled() and section.trust_ca.isEnabled() and section.pass_unopened.isEnabled()
    assert not section.allow_run.isEnabled()
    assert "Allow this…" in AS.why_text(entry) and "Trust a CA…" in AS.why_text(entry) and "self-signed" in AS.why_text(entry)
    opened_with = []
    monkeypatch.setattr(CW, "open_window", lambda parent, sai_, host, run, **kw: opened_with.append((host, run, kw)))
    for button, tab in ((section.allow_guard, "certificates"), (section.trust_ca, "ca"), (section.pass_unopened, "unopened")):
        button.click()
        host, run, kwargs = opened_with[-1]
        assert (host, run) == ("local", RUN) and kwargs["preselect"]["tab"] == tab
        assert kwargs["preselect"]["host"] == "grid.example.org"
    assert AS.kind_label("certificate") == "An untrusted certificate"
    assert {"certificate"} <= {kind for kinds, _ in AS.blocked_filters() if kinds for kind in kinds}
    always = {"run": RUN, "kind": "certificate", "what": "x", "time": "t", "count": 1, "mirrored": False,
              "certificate_why": "expired", "actions": []}
    assert "always checked" in AS.why_text(always) or "this host is always checked" in AS.why_text(always)


def test_the_decide_field_knows_the_kind_and_keeps_its_words():
    assert DF.GUARD_VALUES["untrusted-certs"] == ("deny", "ask", "allow", "allow-logins")
    assert DF.GUARD_LAX["untrusted-certs"] == ("ask", "allow", "allow-logins")
    assert DF.read("untrusted-certs@lab.example.test=allow") == ("untrusted-certs@lab.example.test", "allow")
    assert DF.read("untrusted-certs=maybe") is None
    assert DF.hosted(["untrusted-certs@lab.example.test=allow", "young-packages=deny"]) == [
        "untrusted-certs@lab.example.test=allow"]
    assert DF.loosens("untrusted-certs@x.example.org", "allow") and not DF.loosens("untrusted-certs", "deny")


def test_the_model_here_is_the_one_of_sandbox_ai(qapp):
    here = os.environ.get("SANDBOX_AI_HOME")
    if not here:
        pytest.skip("set SANDBOX_AI_HOME")
    sys.path.insert(0, str(Path(here) / "sandbox"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_runtime_certificates_app", Path(here) / "sandbox/runtime.py")
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    assert CW.KIND in runtime.GUARD_VALUES and tuple(v for v, _ in CW.VALUES) == runtime.GUARD_VALUES[CW.KIND]
    assert CW.LAX == runtime.GUARD_LAX[CW.KIND]
    assert DF.GUARD_VALUES["untrusted-certs"] == runtime.GUARD_VALUES["untrusted-certs"]
    assert DF.GUARD_LAX["untrusted-certs"] == runtime.GUARD_LAX["untrusted-certs"]


def test_the_decide_field_edits_the_hosts_whose_untrusted_certificate_is_allowed(qapp):
    """The start form and the Board's Approvals part: one host per line is --decide untrusted-certs@HOST=allow; the other words of
    the field (a push to a host, a host that is denied) stay as they are; a line that is no host is said and left out."""
    field = DF.DecideField()
    field.set_value(["untrusted-certs@a.example.org=allow", "pushes@github.com=allow", "young-packages=deny",
                     "untrusted-certs@b.example.org=deny"])
    assert field.certs.toPlainText() == "a.example.org"
    assert field.value() == ["young-packages=deny", "pushes@github.com=allow", "untrusted-certs@b.example.org=deny",
                             "untrusted-certs@a.example.org=allow"]
    field.certs.setPlainText("Lab.Example.test\nx.example.org\nhttps://bad.example.org\n\nlab.example.test")
    assert field.value()[-2:] == ["untrusted-certs@lab.example.test=allow", "untrusted-certs@x.example.org=allow"]
    assert not field.certs_note.isHidden() and "https://bad.example.org" in field.certs_note.text()
    changes = []
    field.changed.connect(lambda: changes.append(1))
    field.certs.setPlainText("c.example.org")
    assert changes and field.certs_note.isHidden()
    assert DF.cert_hosts(["untrusted-certs@c.example.org=allow", "untrusted-certs@c.example.org=allow"]) == ["c.example.org"]


def test_settings_keep_the_defaults_decide_and_upstream_ca(tmp_path):
    """Settings > Privacy: the hosts whose untrusted certificate is allowed (the default decide, its other decisions stay) and the
    CA files of hosts (the default upstream_ca): checked as the launcher checks them - a file that does not read stops no start."""
    import importlib.util
    import subprocess
    from sandbox_ai_app import backend
    here = os.environ.get("SANDBOX_AI_HOME")
    if not here:
        pytest.skip("set SANDBOX_AI_HOME")
    sys.path.insert(0, str(Path(here) / "sandbox"))
    spec = importlib.util.spec_from_file_location("sandbox_launcher_certificates_app", Path(here) / "sandbox/agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    stored = tmp_path / "defaults.json"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout",
                    str(tmp_path / "k"), "-out", str(tmp_path / "ca.pem"), "-days", "3", "-subj", "/CN=App test CA"],
                   check=True, capture_output=True)
    fake = type("Fake", (), {"launcher": launcher, "sandbox_defaults_file": lambda self: stored,
                             "sandbox_defaults": lambda self: (json.loads(stored.read_text()) if stored.exists() else {}, None)})()

    def save(key, value):
        backend.SandboxAI.save_sandbox_default(fake, key, value)
    save("decide", {"pushes": "deny", "untrusted-certs@grid.example.org": "allow"})
    save("upstream_ca", {"grid.example.org": str(tmp_path / "ca.pem")})
    assert json.loads(stored.read_text()) == {"version": 1, "decide": {"pushes": "deny", "untrusted-certs@grid.example.org": "allow"},
                                              "upstream_ca": {"grid.example.org": str(tmp_path / "ca.pem")}}
    for bad in ({"untrusted-certs@Bad Host": "allow"}, {"untrusted-certs@x.example.org": "block"}, {"nonsense": "allow"}):
        with pytest.raises(ValueError):
            save("decide", bad)
    for bad in ({"grid.example.org": "relative.pem"}, {"grid.example.org": str(tmp_path / "missing.pem")},
                {"bad host": str(tmp_path / "ca.pem")}, ["x"]):
        with pytest.raises(ValueError):
            save("upstream_ca", bad)
    save("upstream_ca", None)
    assert "upstream_ca" not in json.loads(stored.read_text())


# --- the right-click menu of a Connections record whose server certificate was not trusted ---

def test_a_record_with_an_untrusted_certificate_offers_the_lifts(qapp, env, monkeypatch):
    """Connections: right click a refused certificate (or a request on a connection to such a server): allow it (this run, this
    run and keep), trust a CA for the host, pass the host unopened - each opens Certificates and TLS… on its tab, the run of the log
    and the host chosen; any other record offers none."""
    from sandbox_ai_app import backend, certificates_window, widgets
    from sandbox_ai_app.ui import ConnectionsPage
    opened = []
    monkeypatch.setattr(certificates_window, "open_window", lambda parent, sai, host, run, **kw: opened.append((host, run, kw)))
    pages = []

    def entries_of(record, run="web-1"):
        """The menu entries of a fresh Connections page holding RECORD alone, chosen (the log's run: RUN)."""
        page = ConnectionsPage(backend.SandboxAI())
        pages.append(page)
        monkeypatch.setattr(page, "log_run_name", lambda: run)
        choose(page, qapp, record)
        return page, page.certificate_menu_entries()
    failed = {"time": "2026-12-12T10:00:00Z", "event": "tls-upstream-failed", "host": "Grid.Example.org", "failure": "certificate",
              "mirrored": True, "why": "self-signed", "destination": "203.0.113.7:443"}
    page, entries = entries_of(failed)
    texts = [entry[0] for entry in entries if entry]
    assert texts == ["Allow untrusted certificate for grid.example.org (this run)",
                     "Allow untrusted certificate for grid.example.org (this run and keep)",
                     "Trust a CA for grid.example.org…", "Pass grid.example.org unopened…"]
    assert all(entry[1] for entry in entries if entry)
    for entry in entries:
        if entry:
            entry[3]()
    assert [(run, kw["preselect"]["tab"], kw["preselect"]["host"], kw["preselect"]["value"], kw["preselect"]["keep"])
            for _, run, kw in opened] == [("web-1", "certificates", "grid.example.org", "allow", False),
                                          ("web-1", "certificates", "grid.example.org", "allow", True),
                                          ("web-1", "ca", "grid.example.org", None, False),
                                          ("web-1", "unopened", "grid.example.org", None, False)]
    assert widgets.menu_of(page.table) is not None  # (the menu builds: its entries, then Copy)
    # a request on a connection to such a server carries what the proxy recorded; one to a server that verified, nothing
    _, shown = entries_of(answered(host="grid.example.org", upstream_certificate={"verified": False, "why": "expired",
                                                                                    "mirrored": True}))
    assert len([e for e in shown if e]) == 4
    assert entries_of(answered())[1] == []
    # refused for good (the model provider, a host with a key: not mirrored): nothing to lift from here
    assert entries_of({**failed, "mirrored": False})[1] == []
    # no run known for the log: the entries are off
    assert [e[1] for e in entries_of(failed, run=None)[1] if e] == [False] * 4
    for each in pages:
        each.deleteLater()


# --- revocation: the CA is asked whether a verified certificate was withdrawn (revocation@HOST=soft|hard|off) ---

def test_the_revocation_tab_lists_its_own_decisions_only(opened):
    window, _ = opened(FakeSai(decide={"revocation": "soft", "revocation@grid.example.org": "hard",
                                       "untrusted-certs@grid.example.org": "allow"}))
    rows = [(window.rev_tree.topLevelItem(i).text(0), window.rev_tree.topLevelItem(i).text(1))
            for i in range(window.rev_tree.topLevelItemCount())]
    assert rows == [("every host of this run", "Soft (unknown passes, recorded)"),
                    ("grid.example.org", "Hard (unknown fails)")]
    assert window.cert_tree.topLevelItemCount() == 1  # (the untrusted certificates keep theirs)


def test_hard_fail_for_a_host_is_sent_and_kept_on_request(opened, wait):
    window, sai = opened()
    window.rev_host.setText("Lab.Example.test")
    assert window.rev_value.currentData() == "hard" and window.rev_apply.isEnabled()
    window.rev_keep.setChecked(True)
    window.rev_apply.click()
    assert wait(lambda: sai.commands(), 20)
    assert sai.commands() == [["approvals", "kinds", RUN, "revocation@lab.example.test=hard", "--keep", "--json"]]
    assert wait(lambda: not window.working and window.rev_tree.topLevelItemCount() >= 1, 20)
    window.rev_tree.setCurrentItem(window.rev_tree.topLevelItem(window.rev_tree.topLevelItemCount() - 1))
    window.rev_remove.click()
    assert wait(lambda: len(sai.commands()) == 2, 20)
    assert sai.commands()[1][:4] == ["approvals", "kinds", RUN, "revocation@lab.example.test=default"]


def test_the_policy_holds_off_back_for_the_revocation_check(opened):
    window, _ = opened(FakeSai(forbidden=["revocation"]))
    index = window.rev_value.findData("off")
    assert not window.rev_value.model().item(index).isEnabled()
    assert window.rev_value.model().item(window.rev_value.findData("hard")).isEnabled()  # (tightening is never held)
    window.rev_value.setCurrentIndex(index)
    assert not window.rev_apply.isEnabled()  # (what the policy holds back cannot be applied)
    window.rev_value.setCurrentIndex(window.rev_value.findData("hard"))
    assert window.rev_apply.isEnabled()


def test_the_decide_field_knows_the_revocation_kind_as_the_runtime_does():
    import importlib.util
    root = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location("rt_for_revocation", root / "sandbox" / "runtime.py")
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    assert DF.GUARD_VALUES["revocation"] == rt.GUARD_VALUES["revocation"] == ("soft", "hard", "off")
    assert DF.GUARD_LAX["revocation"] == rt.GUARD_LAX["revocation"]
    assert DF.hosted_key("revocation@grid.example.org") and CW.REVOCATION in rt.DECIDE_CATEGORIES


def test_a_loosening_applies_at_once_without_a_question(opened, wait, monkeypatch):
    """The user (2026-12-13, no nanny): "Apply now" with Allow for untrusted certificates - every host of the run too - or
    Off for the revocation check is sent at once; no confirmation in between (review 0.2.78 d had added one)."""
    from sandbox_ai_app import certificates_window
    asked = []
    monkeypatch.setattr(certificates_window, "ask_first", lambda *args, **kw: asked.append(args[1]) or True,
                        raising=False)
    window, sai = opened()
    assert window.cert_value.currentData() == "allow" and not window.cert_host.text()
    window.cert_apply.click()
    assert wait(lambda: any("untrusted-certs=allow" in c for cmd in sai.commands() for c in cmd), 20)
    assert wait(lambda: not window.working, 20)
    window.rev_value.setCurrentIndex(window.rev_value.findData("off"))
    window.rev_apply.click()
    assert wait(lambda: any("revocation=off" in c for cmd in sai.commands() for c in cmd), 20)
    assert not [a for a in asked if a == "net-allow"], "no question before a loosening"


def test_browse_for_a_run_on_another_host_chooses_the_ca_file_on_that_host(opened, monkeypatch):
    """Class review round 2 (R2A-2): Browse… opened this machine's file dialog for a run on another host, and its
    path went to that host in `net allow --upstream-ca HOST=PATH` - not there, or another file of that path trusted
    there. A run on another host chooses from that host's folders (remote_chooser), its path there."""
    from sandbox_ai_app import remote_chooser, state
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName",
                        lambda *a, **k: pytest.fail("this machine's file dialog for a run on h1"))
    monkeypatch.setattr(state, "choose_path", lambda *a, **k: pytest.fail("this machine's file dialog for h1"))
    chosen = []
    monkeypatch.setattr(remote_chooser, "choose_file", lambda parent, host, title, key="file", start="", sai=None,
                        name_filter="": chosen.append((host, key)) or "/etc/pki/lab-ca.pem")
    window, _ = opened(host="h1")
    assert "h1" in window.ca_file.placeholderText()
    window.browse()
    assert chosen == [("h1", "ca")] and window.ca_file.text() == "/etc/pki/lab-ca.pem"


# --- allow-logins (user 2026-12-25): logins and keys to an unverified server, and the model provider named -----------------

def test_the_decide_field_keeps_allow_logins():
    assert DF.read("untrusted-certs=allow-logins") == ("untrusted-certs", "allow-logins")
    assert DF.read("untrusted-certs@api.example.org=allow-logins") == ("untrusted-certs@api.example.org", "allow-logins")
    assert DF.loosens("untrusted-certs", "allow-logins")
    assert DF.hosted(["untrusted-certs@lab.example.test=allow-logins"]) == ["untrusted-certs@lab.example.test=allow-logins"]


def test_allow_logins_is_offered_asked_first_and_its_warning_shown(opened, wait, monkeypatch):
    from sandbox_ai_app import certificates_window
    asked = []
    monkeypatch.setattr(certificates_window, "ask_first", lambda *args, **kw: asked.append((args[1], args[3])) or True)
    sai = FakeSai(decide={"untrusted-certs@grid.example.org": "allow-logins"})
    real = sai.host_run

    def host_run(host, *args, **kwargs):  # (the run says what now goes to an unverified server)
        status, out, err = real(host, *args, **kwargs)
        if list(args[:2]) == ["approvals", "kinds"] and any("allow-logins" in a for a in args):
            document = json.loads(out)
            document["warnings"] = ["untrusted-certs@lab.example.test=allow-logins: the proxy adds logins and keys"]
            out = json.dumps(document)
        return status, out, err
    sai.host_run = host_run
    window, _ = opened(sai)
    assert window.cert_value.findData("allow-logins") >= 0
    assert window.cert_tree.topLevelItem(0).text(1) == "Allow, with logins and keys"
    window.cert_host.setText("lab.example.test")
    window.cert_value.setCurrentIndex(window.cert_value.findData("allow-logins"))
    window.cert_apply.click()
    assert wait(lambda: sai.commands(), 20)
    assert sai.commands()[-1] == ["approvals", "kinds", RUN, "untrusted-certs@lab.example.test=allow-logins", "--json"]
    assert asked and asked[0][0] == "net-allow" and "logins and keys" in asked[0][1]
    assert wait(lambda: not window.working and "logins and keys" in window.message.text(), 20)


def test_allow_logins_is_held_back_by_the_policy_like_allow(opened):
    window, _ = opened(FakeSai(forbidden=["untrusted-certs"]))
    index = window.cert_value.findData("allow-logins")
    assert not window.cert_value.model().item(index).isEnabled()
