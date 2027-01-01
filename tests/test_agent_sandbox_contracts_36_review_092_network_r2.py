"""Happy/sad/edge contracts of the runtime functions of review 0.2.92 network r2: what a request body the canary
search cannot read all of gets (canary_unread_found: an encoding the proxy cannot undo, a gzip stream that breaks)."""
from test_agent_sandbox_contracts import s, scenario  # noqa: F401
from test_agent_sandbox_contracts_07_load_ssh_key import canary_server

import pytest


def test_canary_unread_found(scenario):
    server, _ = canary_server()
    headers = [["Content-Encoding", "gzip"]]
    entry = {}
    if scenario == "happy":  # the run blocks: refused, said unread (and broken)
        with pytest.raises(s.RUNTIME.CanaryRefused) as refused:
            s.RUNTIME.canary_unread_found(server, headers, entry, "h", broken=True)
        assert refused.value.hit == {"canary": None, "encoding": "gzip (broken)", "where": "body", "unread": True}
        assert entry == {"canary_unread": "gzip (broken)"}
    elif scenario == "sad":  # the run does not block: recorded, nothing raised
        server._canary = (*s.RUNTIME.canary_matchers(server)[:2], False, set())
        s.RUNTIME.canary_unread_found(server, [["Content-Encoding", "br"]], entry, "h")
        assert entry == {"canary_unread": "br"}
    else:  # on its way to the model provider: never held
        server._canary = (*s.RUNTIME.canary_matchers(server)[:3], {"h"})
        s.RUNTIME.canary_unread_found(server, headers, entry, "H", broken=True)
        assert entry["canary_unread"] == "gzip (broken)"
