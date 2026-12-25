"""Allow the name at every address (the user's approvals history of 2026-12-21, B2): a name released for the run on a
CDN with rotating addresses was asked about once per new address - 120 questions - although the human had released it
and answered "always": an address far from where the name is pinned or resolves to is never contacted to prove the name,
so Allow the name and Allow always ("every address that proves to be it") ended nothing. The question about such a
name offers one answer that does: the name at every address for the run, each connection still proven by its
certificate. End to end as tests/test_repeat_asks.py (the proxy, the supervisor, approvals.answer)."""
import threading

import test_address_by_name as tb
from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)
import test_allow_always_name as aw
from test_allow_always_name import FIRST, NAME, PINNED, world  # noqa: F401  (fixtures)
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)
from test_repeat_asks import kinds, release_the_name, releasing


class Human(aw.Human):
    """tests/test_allow_always_name.py's human, whose policy may answer ("allow", "run", "every"): the name at every
    address (approvals.answer every_address, what the app's, the web's and the CLI's answer call)."""

    def answer(self, question):
        said = self.policy(question)
        if said is None:  # (left open: nobody answers it)
            return
        decision, scope, *name = said
        every = bool(name) and name[0] == "every"
        try:
            aw.ap.answer(question["id"], decision, scope, runs=self.world.runs, out=self.said.append,
                         resolver=lambda host: list(self.world.resolved), name=bool(name and name[0]),
                         **({"every_address": True} if every else {}))
        except ValueError as exc:
            self.errors.append((question["id"], str(exc)))
        self.answered.append(question["id"])


ROTATING = ["151.101.1.1", "199.232.10.7", "146.75.33.9", "23.45.67.89", "104.18.30.4", "172.66.40.2"]


def test_a_released_name_far_from_its_pins_offers_every_address_and_that_answer_ends_the_questions(world):
    """The telemetry name of the user's history: released (Allow always), then asked once per new CDN address,
    "at an address that did not prove to be it" - Allow always and Allow the name ended nothing, as their buttons
    said they would ("every address that proves to be it"): a far address is never contacted to prove anything. The
    question offers Allow the name at every address (for the run), which ends them: each later address passes where
    its certificate proves the name, one that does not prove it fails closed."""
    run = world(resolved=[FIRST, PINNED])
    for address in ROTATING:
        run.serves[address] = NAME
    run.serves["185.199.108.9"] = aw.OTHER
    human = Human(run, releasing(lambda q: ("allow", "run", "every") if (q.get("name_offer") or {}).get(
        "every_address") else ("allow", "always")))
    asked = release_the_name(run, human)
    assert run.connect(ROTATING[0])
    assert human.wait(asked + 1) and human.errors == [], human.errors
    question = run.questions()[asked]
    assert question["again"]["released"] == "pinned" and question["name_offer"]["every_address"] is True
    done = run.done(question["id"])
    assert done["decision"] == "allow" and done["every_address"] is True and done["name"] == NAME
    for address in ROTATING[1:]:
        assert run.connect(address), address
    assert len(run.questions()) == asked + 1, kinds(run)[asked:]
    records = [r for r in tb.complete_records(run.log.read_text()) if r.get("event") == "http"]
    assert {r["by_name"].get("checked") for r in records[-len(ROTATING) + 1:]} == {"anywhere"}
    # Fail closed: an address whose certificate is another name's.
    assert not run.connect("185.199.108.9")
    # Another name is not covered by it.
    assert not run.connect(ROTATING[1], name=aw.OTHER)


def test_every_address_is_offered_only_where_it_ends_something_and_never_taken_unoffered(world):
    run = world(resolved=[FIRST, PINNED])
    run.serves[ROTATING[0]] = NAME
    human = Human(run, lambda q: ("allow", "run", "every"))
    assert not run.connect(ROTATING[0])  # the first question for the name: no again, no every-address offer
    assert human.wait(1)
    first = run.questions()[0]
    assert "every_address" not in (first.get("name_offer") or {})
    assert human.errors and "every address" in human.errors[0][1]


def test_every_address_covers_the_questions_waiting_at_other_addresses_and_ask_again_takes_it_back(world):
    run = world(resolved=[FIRST, PINNED], timeout=5)
    for address in ROTATING:
        run.serves[address] = NAME
    human = Human(run, releasing(lambda q: None if q.get("address") == ROTATING[1] else ("allow", "run", "every")))
    asked = release_the_name(run, human)
    waiting = []
    thread = threading.Thread(target=lambda: waiting.append(run.connect(ROTATING[1])), daemon=True)
    thread.start()
    assert aw.wait_for(lambda: len(run.questions()) == asked + 1)  # (its destination is read: the next may differ)
    assert run.connect(ROTATING[0])
    thread.join(15)
    assert waiting == [True], "covered by the answer for every address"
    left = run.questions()[asked]
    assert left["address"] == ROTATING[1] and run.done(left["id"])["released"] is True
    answered = run.questions()[asked + 1]
    # (what `sandbox-ai approvals ask-again ID` and the app's Ask again send the supervisor's control socket)
    taken = run.broker.control({"action": "forget", "question": answered["id"]})
    assert any("every other address" in note for note in taken["notes"]), taken
    assert not run.names.every_address(NAME)
    human.stop.set()
    assert not run.connect(ROTATING[2])  # asked again (and nobody answers in time)
    assert run.questions()[-1]["address"] == ROTATING[2]


def test_the_command_line_answers_with_every_address(world, monkeypatch):
    run = world(resolved=[FIRST, PINNED])
    monkeypatch.setattr(aw.ap, "resolve", lambda name: list(run.resolved))
    for address in ROTATING:
        run.serves[address] = NAME
    human = Human(run, releasing(lambda q: None))
    asked = release_the_name(run, human)
    thread = threading.Thread(target=lambda: run.connect(ROTATING[0]), daemon=True)
    thread.start()
    assert aw.wait_for(lambda: len(run.questions()) == asked + 1)
    question = run.questions()[asked]
    said = aw.ap.describe(question)
    assert "use Allow the name at every address to end these questions" in said, said
    listed = [e for e in aw.ap.listed(runs=run.runs) if e["id"] == question["id"]][0]
    assert listed["name_offer"]["every_address"] is True
    assert any(c.get("every_address") and c["enabled"] for c in aw.ap.choices(question, run.record))
    lines = []
    assert aw.ap.main(["allow", question["id"], "--every-address"], out=lines.append) == 0, lines
    thread.join(15)
    assert run.done(question["id"])["every_address"] is True and run.names.every_address(NAME)
    assert run.connect(ROTATING[3]) and len(run.questions()) == asked + 1
