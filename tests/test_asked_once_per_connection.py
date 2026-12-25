"""One question for one connection (the user 2026-12-24): the SYN gate asks about a connection before it sent a byte
("address only"); once the human allowed that address for the run, the connection that came named its server - and was
asked about again, for that name (a new name on an address you opened, the proxy's name_gate). An address allowed by a
question that showed no name is the human's for any name there; one allowed by a question that showed a name still asks
about another name (one address serves many sites). End to end as tests/test_repeat_asks.py."""
import threading

from test_address_by_name import pki, stop_what_tests_left  # noqa: F401  (fixtures)
import test_allow_always_name as aw
from test_allow_always_name import NAME, Human, wait_for, world  # noqa: F401  (fixtures)
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)
from test_repeat_asks import kinds

NOWHERE = "203.0.113.7"   # nobody allowed it


def test_an_address_opened_without_a_name_is_not_asked_again_for_the_name_its_connection_sends(world):
    """The SYN gate's question ("address only": no byte was sent yet) answered for the run: the connection that then
    comes names a server - not a second question (the user 2026-12-24: two questions for one connection)."""
    run = world(resolved=[aw.FIRST, aw.PINNED])
    run.serves[NOWHERE] = NAME
    human = Human(run, lambda q: ("allow", "run"))
    # (what SynWatch asks for a socket waiting in SYN_SENT: the destination, no name)
    run.broker.ask("connect", {"destination": f"{NOWHERE}:443", "address": NOWHERE, "port": 443, "protocol": "tcp"},
                   wait=False)
    assert human.wait(1) and wait_for(lambda: run.network.allows(NOWHERE, 443))
    for _ in range(3):
        assert run.connect(NOWHERE)
    run.connect(NOWHERE, name=aw.OTHER)  # (another name: the answer did not show one - covered too, not asked)
    assert kinds(run) == [("connect", NOWHERE, None)], kinds(run)


def test_an_address_opened_with_a_name_still_asks_about_another_name_there(world):
    run = world(resolved=[aw.FIRST, aw.PINNED])
    run.serves[NOWHERE] = NAME
    human = Human(run, lambda q: ("allow", "run"))
    assert run.connect(NOWHERE)
    assert human.wait(1)
    threading.Thread(target=lambda: run.connect(NOWHERE, name=aw.OTHER), daemon=True).start()
    assert wait_for(lambda: len(run.questions()) == 2)
    assert kinds(run)[1] == ("name", NOWHERE, aw.OTHER)
