"""The "again" note of a connection question (the user's Approvals page, 2026-12-20, S2/S3/S4): a name the run asked
about before is counted per name and per destination - the same address asked once more says "again at this address",
another address "at another address", each with its own count - and only when the question is really filed; an
address literal (127.0.0.1) is no name; a port a name cannot open says the address has to be allowed. A question that
timed out and is opened again by the client's next try keeps when it was asked first (its countdown runs from the
reopen), and the open questions are listed in the order they were asked - numbers compared as numbers. The supervisor's
side is the real ApprovalBroker (tests/test_release_from_question.py's run), the host's side approvals.questions,
listed and describe."""
import json
import time

import pytest

from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)
from test_release_from_question import ADDRESS, NAME, ap, ask, details, host, question  # noqa: F401  (fixtures)

OTHER = "93.184.216.50"


def answer(host, one, decision="deny", scope="once"):
    ap.answer(one["id"], decision, scope, runs=host["runs"], out=lambda line: None)


def ask_and_get(host, **kwargs):
    thread, _ = ask(host, details(**kwargs))
    return thread, question(host)


def test_the_same_address_asked_again_says_this_address_and_counts_it(host):
    """S2: the same address asked once more is no "other address" (the note said so 66 times)."""
    first, one = ask_and_get(host)
    assert "again" not in one
    answer(host, one)
    first.join(5)
    second, two = ask_and_get(host)
    assert two["again"]["here"] == 2 and two["again"]["addresses"] == 1
    said = ap.describe(two)
    assert f"{NAME} again at this address" in said and "another address" not in said
    assert "(the 2nd question for it at this address)" in said
    answer(host, two)
    second.join(5)
    third, three = ask_and_get(host, address=OTHER)
    assert three["again"]["here"] == 1 and three["again"]["addresses"] == 2 and three["again"]["count"] == 3
    said = ap.describe(three)
    assert f"{NAME} again, at another address: use Allow the name to end these questions" in said
    assert "(the 2nd address for this name)" in said and "release the name" not in said
    answer(host, three)
    third.join(5)


def test_an_address_literal_is_no_name_and_is_never_counted(host):
    """S4: "127.0.0.1 again, at another address ... (the 4th question for this name)" - an address is no name."""
    for _ in range(3):
        thread, one = ask_and_get(host, name=ADDRESS, port=8080, protocol="http")
        assert "again" not in one, one.get("again")
        assert "again" not in ap.describe(one)
        answer(host, one)
        thread.join(5)
    assert ADDRESS not in host["broker"].name_questions


def test_a_question_that_could_not_be_filed_is_not_counted(host, monkeypatch):
    """The count was taken before the question file was written: a question nobody ever saw counted as the 1st."""
    broker, write = host["broker"], host["broker"]._write

    def full_disk(name, data):
        if name.endswith(".json"):
            raise OSError(28, "No space left on device")
        return write(name, data)
    monkeypatch.setattr(broker, "_write", full_disk)
    assert broker.ask("connect", details())["reason"].startswith("could not ask")
    monkeypatch.setattr(broker, "_write", write)
    thread, one = ask_and_get(host, address=OTHER)
    assert "again" not in one, one.get("again")
    answer(host, one)
    thread.join(5)


def test_a_port_a_name_cannot_open_says_the_address_has_to_be_allowed(host):
    """B6: ports 80 and 22 were told to "release the name" - a released name opens HTTPS (port 443) only."""
    first, one = ask_and_get(host, port=80, protocol="http")
    answer(host, one)
    first.join(5)
    second, two = ask_and_get(host, address=OTHER, port=80, protocol="http")
    assert two["again"]["address_only"] is True
    said = ap.describe(two)
    assert f"{NAME} again, at another address: a name opens HTTPS (port 443) only, so this address has to be " \
           "allowed itself" in said
    assert "release the name" not in said and "use Allow the name" not in said
    listed = [entry for entry in ap.listed(runs=host["runs"]) if entry["id"] == two["id"]][0]
    assert listed["again"]["address_only"] is True and listed["again"]["addresses"] == 2
    answer(host, two)
    second.join(5)


def test_the_question_text_leaves_the_name_offer_and_allow_always_to_their_buttons():
    """F12: the app cuts a cell after 300 characters - the name offer came last, after the again note and Allow
    always, and was never seen. Since r3 M5 the question says what is asked; Allow the name and Allow always say
    what they keep themselves (the app's row and tooltips, the web's buttons, approvals show), so the text stays
    short and its again note is seen."""
    one = {"kind": "connect", "destination": f"{ADDRESS}:443", "address": ADDRESS, "port": 443, "protocol": "tls",
           "host": NAME, "name_offer": {"name": NAME, "proof": "certificate", "claimed": "sni"},
           "again": {"name": NAME, "count": 5, "addresses": 5, "here": 1},
           "remembers": {"tcp": f"{ADDRESS}:443", "host": NAME, "verified": "on connection"}}
    said = ap.describe(one)
    assert "Allow the name:" not in said and "Allow always:" not in said
    assert said.index(" again, at another address") < 200 and len(said) < 300
    assert ap.name_note(one) and ap.always(one), "said by the buttons instead"


def test_an_older_again_without_its_destinations_still_reads_right():
    """A question of an older sandbox-ai ("count" only): counted as before, worded as now."""
    old = {"kind": "connect", "destination": f"{ADDRESS}:443", "address": ADDRESS, "port": 443, "host": NAME,
           "again": {"name": NAME, "count": 4}}
    said = ap.describe(old)
    assert f"{NAME} again, at another address: use Allow the name to end these questions (the 4th question for " \
           "this name)" in said


# --- a question opened again keeps when it was asked; the open ones in the order asked ------------------------

def test_a_reopened_question_keeps_when_it_was_asked_and_counts_down_from_the_reopen(host):
    """S3/E4: the retry of a timed-out question listed it as asked now, with its old ordinal, above newer ones."""
    broker = host["broker"]
    broker.timeout = 6
    thread, one = ask_and_get(host)
    thread.join(15)  # (timed out: nobody answered)
    time.sleep(1.1)
    # On a slow runner seconds pass between the reopen and the look at it (CI, 2026-12-25: "seconds_left >= 2" of 3
    # failed): what is left is compared with what the reopen itself leaves - from the first ask nothing would be.
    reopened = time.time()
    reopen, _ = ask(host, details())
    deadline = time.monotonic() + 5
    listed = []
    while time.monotonic() < deadline:
        listed = [q for _, _, q in ap.questions(host["runs"]) if q["id"] == one["id"] and q.get("state") == "open"]
        if listed and listed[0].get("waiting_since"):
            break
        time.sleep(0.05)
    assert listed, "the question is open again"
    again = listed[0]
    assert again["time"] == one["time"], "asked when it was asked first"
    assert again["waiting_since"] > one["time"]
    from_reopen = 6 - (time.time() - reopened)
    assert ap.question_times(again)["seconds_left"] >= max(1, from_reopen - 2), "the countdown runs from the reopen"
    entry = [e for e in ap.listed(runs=host["runs"]) if e["id"] == one["id"]][0]
    from_reopen = 6 - (time.time() - reopened)
    assert entry["time"] == one["time"] and entry["seconds_left"] >= max(1, from_reopen - 2) and entry["age"] >= 7
    answer(host, again)
    reopen.join(5)


def test_the_open_questions_are_listed_in_the_order_they_were_asked(host):
    """The file names were compared as text: the 10th question of a second before the 9th."""
    approvals = host["approvals"]
    stamp = int(time.time())
    asked = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamp))
    later = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamp + 5))
    for serial, when in ((10, asked), (9, asked), (2, later), (11, asked)):
        ident = f"{stamp}-77-{serial}"
        (approvals / f"{ident}.json").write_text(json.dumps({
            "id": ident, "kind": "connect", "time": when, "timeout": 60, "destination": f"{OTHER}:443",
            "address": OTHER, "port": 443}))
    order = [entry["id"].rsplit("-", 1)[1] for entry in ap.listed(runs=host["runs"])]
    assert order == ["9", "10", "11", "2"]


def test_the_listing_says_how_old_a_question_is_by_its_hosts_clock(host):
    """F10: answered rows of a running sandbox showed "?" as their age on another machine: the host says it."""
    thread, one = ask_and_get(host)
    answer(host, one)
    thread.join(5)
    entry = [e for e in ap.listed("all", runs=host["runs"]) if e["id"] == one["id"]][0]
    assert entry["seconds_left"] is None and isinstance(entry["age"], int) and 0 <= entry["age"] < 30
    assert "age" in ap.WATCH_VOLATILE, "a clock that runs is no change of the questions"


def filed(host, ident, **fields):
    """A question file as the supervisor writes it (no supervisor waits for it)."""
    question = {"id": ident, "kind": "connect", "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "timeout": 60, "destination": f"{ADDRESS}:443", "address": ADDRESS, "port": 443, "protocol": "tls",
                "host": NAME, **fields}
    (host["approvals"] / f"{ident}.json").write_text(json.dumps(question))
    return question


@pytest.mark.parametrize("released", [True, False])
def test_a_question_closed_by_a_release_is_listed_as_such(host, released):
    """F9: a question a release closed meanwhile ("released": true in its .done) was listed as a human's answer."""
    one = filed(host, f"{int(time.time())}-78-1")
    done = {"decision": "allow", "scope": "run", "reason": "released meanwhile: its address", "id": one["id"],
            **({"released": True} if released else {})}
    (host["approvals"] / f"{one['id']}.done").write_text(json.dumps(done))
    entry = [e for e in ap.listed("all", runs=host["runs"]) if e["id"] == one["id"]][0]
    assert entry["result"].get("released") is (True if released else None)
    stored = ap.ended_entry({**entry, "run": "codex-1"}, "2026-12-20T10:00:00Z")
    assert stored["result"].get("released") is (True if released else None)


def test_the_listing_carries_what_another_machine_needs_to_say_a_question_in_its_language(host):
    """F11: the app said another host's and an ended run's questions in that host's English: the fields it needs."""
    one = filed(host, f"{int(time.time())}-79-1", destination=f"{ADDRESS}:8443", port=8443,
                https_only="example.org")
    entry = [e for e in ap.listed(runs=host["runs"]) if e["id"] == one["id"]][0]
    assert entry["protocol"] == "tls" and entry["claimed"] == NAME and entry["destination"] == f"{ADDRESS}:8443"
    assert entry["https_only"] == "example.org"
    stored = ap.ended_entry({**entry, "state": "refused", "run": "codex-1"}, "2026-12-20T10:00:00Z")
    assert stored["protocol"] == "tls" and stored["https_only"] == "example.org"
    dns = filed(host, f"{int(time.time())}-79-2", kind="dns", name="pypi.org")
    entry = [e for e in ap.listed(runs=host["runs"]) if e["id"] == dns["id"]][0]
    assert entry["name"] == "pypi.org"
    assert ap.ended_entry({**entry, "state": "allowed", "run": "codex-1"})["name"] == "pypi.org"


# --- the desktop notification offers the name first from the second question for it (F12) ----------------------

def notification_actions(monkeypatch, question_):
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    monkeypatch.setattr(ap, "shows", lambda alarm=False: True)
    commands = []

    def runner(command, **kwargs):
        commands.append(command)
        return type("Done", (), {"stdout": ""})()
    ap.desktop_question("sandbox-ai asks: codex-1", "x", "1-1-1", runner=runner, question=question_, record={},
                        answer_with=lambda *a, **k: None)
    return [part.split("=", 1)[1] for part in commands[0] if part.startswith("--action=")]


def test_the_notification_offers_the_name_first_from_the_second_question(monkeypatch):
    named = {"kind": "connect", "destination": f"{ADDRESS}:443", "address": ADDRESS, "port": 443, "protocol": "tls",
             "host": NAME, "name_offer": {"name": NAME, "proof": "certificate", "claimed": "sni"}}
    first = notification_actions(monkeypatch, named)
    assert first[0].startswith("run="), first
    again = notification_actions(monkeypatch, {**named, "again": {"name": NAME, "count": 2, "addresses": 2,
                                                                   "here": 1}})
    assert again[0].startswith("name-run="), again
    assert any(action.startswith("run=") for action in again), "this address only stays offered"


def test_the_listing_keeps_the_name_an_answer_allowed(host):
    """Review r2 (app #7): "Allow the name for this run" and "Allow for this run" both read "allowed (for this run)" on
    another machine and for an ended run: the listing drops the name the answer allowed (its .done's "name")."""
    one = filed(host, f"{int(time.time())}-80-1")
    done = {"decision": "allow", "scope": "run", "reason": "answered", "id": one["id"], "name": NAME}
    (host["approvals"] / f"{one['id']}.done").write_text(json.dumps(done))
    entry = [e for e in ap.listed("all", runs=host["runs"]) if e["id"] == one["id"]][0]
    assert entry["result"].get("name") == NAME
    stored = ap.ended_entry({**entry, "run": "codex-1"}, "2026-12-20T10:00:00Z")
    assert stored["result"].get("name") == NAME
