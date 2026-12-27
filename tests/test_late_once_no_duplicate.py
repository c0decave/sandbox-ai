"""Approvals review 2026-12-21 r2 I3: a late "Allow once" was taken out of the late list before the thread that
finishes it kept the grant for the next try; a try in between filed a second question for what was just answered.
That try waits for the grant instead."""
import json
import threading

import test_approve_names as tn
from test_approve_names import broker

ADDRESS = "192.0.2.9"
DETAILS = {"destination": f"{ADDRESS}:8443", "address": ADDRESS, "port": 8443, "protocol": "tcp"}


def test_a_try_while_a_late_allow_once_is_being_finished_takes_it_and_files_nothing(tmp_path):
    network = tn.Network()
    b = broker(tmp_path, network)
    b.directory.mkdir(parents=True, exist_ok=True)
    key = b.key("connect", DETAILS)
    slot = b.slot("connect", DETAILS, key)
    waiting = {"id": "1766300000-1-1", "slot": slot, "key": key, "kind": "connect", "details": DETAILS, "tries": 1,
               "attempt": {"event": threading.Event(), "answer": None}}
    b.late[slot] = waiting
    (b.directory / "1766300000-1-1.answer").write_text(json.dumps({"decision": "allow", "scope": "once"}))
    finishing, go = threading.Event(), threading.Event()
    real = b._finish

    def slow(*args, **kwargs):  # (the window: the late list no longer has it, the grant is not kept yet)
        finishing.set()
        go.wait(5)
        return real(*args, **kwargs)
    b._finish = slow
    b.late_thread = threading.Thread(target=b._late_loop, daemon=True)
    b.late_thread.start()
    assert finishing.wait(5)
    found = {}
    asking = threading.Thread(target=lambda: found.update(answer=b.ask("connect", dict(DETAILS), wait=False)))
    asking.start()
    asking.join(0.3)
    go.set()
    asking.join(5)
    assert found["answer"] is not None and found["answer"]["decision"] == "allow", found
    assert [p.name for p in b.directory.glob("*.json")] == [], "no second question"
