"""A question's right-click menu releases more (user 2026-11-28: "rechte maustaste auf die anfrage: alle ips zu namen
freigeben, alle ips zu domain / subdomain freigeben, freigabe hinzufuegen"): Release more - All addresses of NAME
(what the Allow the name button does: one entry), The domain DOMAIN and every name below it (one per level), Add a
release… (the Allow… dialog, filled in) - on the Approvals page, in the Questions window and the Operator's Approvals
pane; each entry sends exactly what `sandbox-ai approvals allow` takes for it (checked with the real command line's
parser); a question about a name asked about before says so and counts."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import approvals_sections, backend, i18n, pages, ui, widgets  # noqa: E402
from test_approvals_buttons import env, fake_run, page, question, select  # noqa: E402,F401  (fixtures)

NAME = "a.b.cdn.example.com"
OFFERED = {"kind": "connect", "destination": "93.184.216.34:443", "address": "93.184.216.34", "port": 443,
           "protocol": "tls", "host": NAME, "name_offer": {"name": NAME, "proof": "certificate", "claimed": "sni"}}
CLAIMED = {"kind": "connect", "destination": "93.184.216.34:443", "address": "93.184.216.34", "port": 443,
           "protocol": "tls", "host": NAME}  # no offer: only the agent's word
BARE = {"kind": "connect", "destination": "192.0.2.7:8443", "address": "192.0.2.7", "port": 8443}
SHARED = {**CLAIMED, "host": "x.someone.github.io"}


def menu(page):
    return [(text.strip(), enabled) for text, enabled in widgets.menu_entries(widgets.menu_of(page.open))]


def group(page):
    """Release more's entries, as the menu shows them (their own submenus' after them)."""
    found = widgets.menu_entries(widgets.menu_of(page.open))
    start = [text for text, _ in found].index("Release more")
    entries = []
    for text, enabled in found[start + 1:]:
        if not text.startswith("  "):
            break
        entries.append((text[2:], enabled))
    return entries


def sent_to(page, monkeypatch):
    """What sandbox-ai is called with (SandboxAI.call), answered as done."""
    calls = []
    monkeypatch.setattr(page.sai, "call", lambda *argv, timeout=None, **kw: calls.append(list(argv)) or
                        (0, "codex-1: released example.com and every name below it (Allow for this run)\n"
                            "  its connection went on (released meanwhile: a.b.cdn.example.com (*.example.com))", ""))
    return calls


def parsed_by_the_command_line(page, argv, monkeypatch):
    """ARGV (["approvals", ...]) through the real `sandbox-ai approvals` command line: what approvals.answer gets."""
    module = page.sai.module("approvals")
    got = []
    monkeypatch.setattr(module, "questions", lambda runs=None, answered=False, late=False: [
        ("opencode-1", {}, {"id": argv[2], "kind": "connect", "host": NAME, "state": "open", **OFFERED})])
    monkeypatch.setattr(module, "answer", lambda ident, decision, scope, **kw: got.append(
        (ident, decision, scope, kw.get("name", False), kw.get("domain"), callable(kw.get("confirm")))))
    assert module.main(argv[1:], out=lambda line: None) == 0
    return got


def test_the_menu_of_a_question_whose_name_can_be_proven(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-1-1", **OFFERED)
    page.poll()
    select(page, "1763600000-1-1")
    texts = [text for text, _ in menu(page)]
    # Where the Allow the name button's entry stood (after the three allows): Release more, then the denials.
    assert texts[:4] == ["Allow once", "Allow for this run", "Allow always", "Release more"]
    assert group(page) == [
        (f"All addresses of {NAME}", True), ("  Once (this connection)", True), ("  For this run", True),
        ("  Always", True),
        ("The domain b.cdn.example.com and every name below it", True), ("  For this run", True), ("  Always", True),
        ("The domain cdn.example.com and every name below it", True), ("  For this run", True), ("  Always", True),
        ("The domain example.com and every name below it", True), ("  For this run", True), ("  Always", True),
        ("Every port of 93.184.216.34", True), ("  For this run", True), ("  Always", True),
        ("Add a release…", True)]
    assert "Allow the name for this run" not in texts, "one entry for the name: not the button's menu again"


@pytest.mark.parametrize("scope", ["once", "run", "always"])
def test_all_addresses_of_the_name_is_what_allow_the_name_sends(env, qapp, page, wait, monkeypatch, scope):
    directory = fake_run(env)
    question(directory, "1763600000-2-1", **OFFERED)
    page.poll()
    select(page, "1763600000-2-1")
    calls = sent_to(page, monkeypatch)
    page.act_name(scope, page.current())
    assert wait(lambda: calls and not page.answers)
    assert calls[0] == ["approvals", "allow", "1763600000-2-1", "--scope", scope, "--name", "--open-only"]
    assert parsed_by_the_command_line(page, calls[0], monkeypatch) == [
        ("1763600000-2-1", "allow", scope, True, None, False)]
    page.name_actions[scope].trigger()  # (the button's menu: the same)
    assert wait(lambda: len(calls) == 2 and not page.answers) and calls[1] == calls[0]


@pytest.mark.parametrize("scope", ["run", "always"])
def test_the_domain_is_asked_first_and_sends_what_the_command_line_takes(env, qapp, page, wait, monkeypatch, scope):
    directory = fake_run(env)
    question(directory, "1763600000-3-1", **OFFERED)
    page.poll()
    select(page, "1763600000-3-1")
    calls = sent_to(page, monkeypatch)
    page.release_domain(page.current(), "example.com", scope)
    assert wait(lambda: calls and not page.answers)
    assert calls[0] == ["approvals", "allow", "1763600000-3-1", "--scope", scope, "--domain", "example.com"]
    assert parsed_by_the_command_line(page, calls[0], monkeypatch) == [
        ("1763600000-3-1", "allow", scope, False, "example.com", True)]
    asked = widgets.SHOWN[-1]
    assert "Every name below example.com" in str(asked) and "as its connection proves it (HTTPS, port 443)" in \
        str(asked)
    if scope == "always":
        assert ".sandbox-ai.json (--allow-domain example.com)" in str(asked)
    assert "Released:" in page.message.text() and "Its connection went on." in page.message.text()


def test_a_domain_below_a_shared_service_is_asked_twice_and_confirmed(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-4-1", **SHARED)
    page.poll()
    select(page, "1763600000-4-1")
    assert ("The domain someone.github.io and every name below it", True) in group(page)
    assert ("The domain github.io and every name below it", True) not in group(page)
    calls = sent_to(page, monkeypatch)
    before = len(widgets.SHOWN)
    page.release_domain(page.current(), "someone.github.io", "run", "github.io")
    assert wait(lambda: calls and not page.answers)
    assert len(widgets.SHOWN) == before + 2 and "a shared service where anyone can rent a name" in str(
        widgets.SHOWN[-1])
    assert calls[0][-3:] == ["--domain", "someone.github.io", "--yes"]


def test_a_name_only_claimed_is_released_for_the_run_or_always_never_once(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-5-1", **CLAIMED)
    page.poll()
    select(page, "1763600000-5-1")
    entries = dict(group(page))
    assert entries["  Once (this connection)"] is False and entries["  For this run"] is True
    action = next(a for a in widgets.menu_of(page.open).actions() if a.text() == "Release more").menu().actions()[0]
    once, run = action.menu().actions()[:2]
    assert "never once" in once.toolTip()
    assert "passes only where it proves the name" in run.toolTip()
    assert page.allow_name_button.isEnabled(), "the button too: for the run or always"
    assert not page.name_actions["once"].isEnabled()
    calls = sent_to(page, monkeypatch)
    run.trigger()
    assert wait(lambda: calls and not page.answers)
    assert calls[0] == ["approvals", "allow", "1763600000-5-1", "--scope", "run", "--name"]


def test_a_bare_address_offers_only_add_a_release(env, qapp, page, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-6-1", **BARE)
    page.poll()
    select(page, "1763600000-6-1")
    assert group(page) == [("All addresses of the name", False), ("The domain and every name below it", False),
                           ("Every port of 192.0.2.7", True), ("  For this run", True), ("  Always", True),
                           ("Add a release…", True)]
    action = next(a for a in widgets.menu_of(page.open).actions() if a.text() == "Release more").menu().actions()[0]
    assert "names no host name" in action.toolTip()
    wanted = []
    page.release_wanted.connect(lambda host, run, prefill: wanted.append((host, run, prefill)))
    page.add_release(page.current())
    assert wanted == [("local", "opencode-1", {"tcp": ["192.0.2.7:8443"]})]


def test_add_a_release_fills_the_allow_dialog_in(env, qapp, page):
    directory = fake_run(env)
    question(directory, "1763600000-7-1", **OFFERED)
    page.poll()
    select(page, "1763600000-7-1")
    wanted = []
    page.release_wanted.connect(lambda host, run, prefill: wanted.append((host, run, prefill)))
    page.add_release(page.current())
    assert wanted == [("local", "opencode-1", {"hosts": [NAME]})]
    dialog = ui.NetworkDialog(None, {}, "Allow for opencode-1", supported={"--allow-domain", "--keep"},
                              prefill=wanted[0][2])
    try:
        assert dialog.arguments() == ["--allow-host", NAME] and dialog.domains.text() == ""
    finally:
        dialog.deleteLater()


def test_the_window_opens_the_allow_dialog_for_the_questions_run(qapp, monkeypatch):
    opened = []
    page = ui.SandboxesPage.__new__(ui.SandboxesPage)
    monkeypatch.setattr(ui.SandboxesPage, "network", lambda self, op, target=None, prefill=None: opened.append(
        (op, target, prefill)))
    ui.SandboxesPage.release_for(page, "local", "opencode-1", {"tcp": ["192.0.2.7:8443"]})
    assert opened == [("allow", ("local", "opencode-1"), {"tcp": ["192.0.2.7:8443"]})]


def test_the_questions_window_has_release_more(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-8-1", **OFFERED)
    page.poll()
    window = pages.QuestionsWindow(page)
    try:
        window.show_questions()
        texts = [text.strip() for text, _ in widgets.menu_entries(widgets.menu_of(window.table))]
        assert texts[:4] == ["Allow once", "Allow for this run", "Allow always", "Release more"]
        assert "The domain example.com and every name below it" in texts and "Add a release…" in texts
        calls = sent_to(page, monkeypatch)
        window.act_name("always", window.current())
        assert wait(lambda: calls and not page.answers)
        assert calls[0] == ["approvals", "allow", "1763600000-8-1", "--scope", "always", "--name", "--open-only"]
    finally:
        window.deleteLater()


def test_an_answered_question_releases_its_name_and_domain_too(env, qapp, page, wait, monkeypatch):
    directory = fake_run(env)
    question(directory, "1763600000-9-1", done={"decision": "deny", "scope": "run", "reason": "answered"}, **CLAIMED)
    page.state_tabs.setCurrentIndex([key for key, _ in pages.STATE_TABS].index("refused"))
    page.poll()
    select(page, "1763600000-9-1")
    entries = dict(group(page))
    assert entries["  Once (this connection)"] is False and entries["  For this run"] is True
    calls = sent_to(page, monkeypatch)
    page.release_domain(page.current(), "cdn.example.com", "run")
    assert wait(lambda: calls and not page.answers)
    assert calls[0] == ["approvals", "allow", "1763600000-9-1", "--scope", "run", "--domain", "cdn.example.com"]


def test_a_name_asked_about_again_says_so_and_counts(qapp):
    again = {**CLAIMED, "again": {"name": NAME, "count": 4}}
    assert f"({NAME} again, at another address: use Allow the name to end these questions) (the 4th question for " \
           "this name)" in pages.describe(again)  # (an older sandbox-ai's count: its questions for the name)
    released = {**CLAIMED, "again": {"name": NAME, "count": 2, "released": "*.example.com"}}
    assert "did not prove to be it: the name is released) (the 2nd question for this name)" in pages.describe(released)
    assert "question for this name" not in pages.describe({**CLAIMED, "again": {"name": NAME, "count": 1}})
    for language, said in (("de", "(die 4. Rückfrage zu diesem Namen)"), ("pl", "4."), ("fi", "4.")):
        i18n.set_language(language)
        try:
            assert said in pages.describe(again)
        finally:
            i18n.set_language("en")
    remote = backend.RemoteQuestion("ct1", {"id": "1-1-1", "kind": "connect", "question": "x", "claimed": NAME,
                                            "domains": [{"domain": "example.com", "shared": None},
                                                        {"domain": "evil.org", "shared": None}],
                                            "again": {"name": NAME, "count": 3}})
    assert backend.claimed_name(remote) == NAME and remote["domains"] == [{"domain": "example.com", "shared": None}]
    assert backend.again_of(remote) == {"name": NAME, "count": 3, "addresses": 1, "here": 1, "address_only": False,
                                        "released": False, "legacy": True}


def test_allowed_now_names_what_came_from_a_question_and_revokes_it(qapp):
    rows = approvals_sections.allowed_rows({
        "https": [{"address": "93.184.216.50", "names": ["example.com"]}],
        "host_wildcards": ["*.example.com", "*.start.example"], "added_wildcards": ["*.example.com"],
        "from_questions": {"example.com": {"question": "1-1-1", "scope": "run", "domain": "example.com"},
                           "*.example.com": {"question": "1-1-1", "scope": "run", "domain": "example.com"}}})
    assert [(r["destination"], r["kind"], r["revoke"]) for r in rows] == [
        ("example.com", "HTTPS (port 443), released from a question", ["--allow-domain", "example.com"]),
        ("*.example.com", "example.com and below, released from a question", ["--allow-domain", "example.com"]),
        ("*.start.example", "host wildcard", None)]  # (its start's: stays until the run ends)


def test_every_new_text_is_in_every_language(qapp):
    for key in ("Release more", "All addresses of {name}", "The domain {domain} and every name below it",
                "Add a release…", "Once (this connection)", "For this run", "Always", "(the {nth} question for "
                "this name)", "({name} again, at another address: use Allow the name to end these questions)",
                "example.com and below, released from a question".replace("example.com", "{domain}")):
        assert i18n.TEXTS[key]["de"] and i18n.TEXTS[key]["de"] != key
        for language in i18n.ADDED:
            assert i18n.table(language).get(key), (language, key)


def test_a_kept_domain_is_listed_under_remembered_and_forgotten_there(qapp):
    rows = backend.remembered_rows({"/srv/app": {"hosts": ["a.org"], "kept_domains": ["domain:example.com"]}})
    assert ("/srv/app", "domain:example.com", "domain") in rows
    assert i18n.TEXTS["allowed: a domain and every name below it (project file)"]["de"]


def test_a_gate_question_names_what_the_runs_dns_answered_as_a_hint(qapp):
    """A SYN gate question for an address the run's own DNS answered lately names the name(s) - escaped, as a hint, not
    a proof; no name: the address only (decision 2026-12-14)."""
    asked = {**BARE, "dns_hint": {"names": ["api.example.org", "x.example.org\x1b[2J\u202e"], "more": 2}}
    said = pages.describe(asked)
    assert "(from this run's DNS: api.example.org, x.example.org\\x1b[2J\\u202e and 2 more; a hint, not a proof)" in said
    assert all(c.isprintable() for c in said)
    assert "from this run's DNS: api.example.org; a hint" in pages.describe(
        {**BARE, "dns_hint": {"names": ["api.example.org"], "more": 0}})
    assert "DNS" not in pages.describe(BARE)
    for bad in ("x", {"names": []}, {"names": ["a"] * 4}, {"names": ["a"], "more": True}, {"names": [3]}):
        assert "DNS" not in pages.describe({**BARE, "dns_hint": bad})
    for language, said in (("de", "(aus dem DNS dieses Laufs: api.example.org; ein Hinweis, kein Beweis)"),
                           ("pl", "(z DNS tego uruchomienia: api.example.org; wskazówka, nie dowód)"),
                           ("fi", "(tämän ajon DNS:stä: api.example.org; vihje, ei todiste)")):
        i18n.set_language(language)
        try:
            assert said in pages.describe({**BARE, "dns_hint": {"names": ["api.example.org"], "more": 0}})
        finally:
            i18n.set_language("en")
    remote = backend.RemoteQuestion("ct1", {"id": "1-1-1", "kind": "connect", "question": "x",
                                            "dns_hint": {"names": ["api.example.org"], "more": 1}})
    assert remote["dns_hint"] == {"names": ["api.example.org"], "more": 1}
    assert "dns_hint" not in backend.RemoteQuestion("ct1", {"id": "1-1-2", "kind": "connect", "question": "x",
                                                           "dns_hint": {"names": "no"}})
