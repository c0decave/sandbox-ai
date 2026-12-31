"""Contracts of the 0.2.91 performance + RAM rounds inside the sandbox: the terminal's relays from their own file
(runtime_00_terminal_relay.py, part 0 of runtime.py)."""
import io

from test_agent_sandbox_contracts import rt, scenario  # noqa: F401


def test_terminal_relay_main(scenario, monkeypatch):
    calls, err = [], io.StringIO()
    monkeypatch.setattr(rt, "attach_relay", lambda *a: calls.append(("attach", *a)) or 0)
    monkeypatch.setattr(rt, "shell_relay", lambda *a: calls.append(("shell", *a)) or 0)
    monkeypatch.setattr(rt.sys, "stderr", err)
    if scenario == "happy":  # each relay as runtime.py's entry point of the same name runs it
        assert rt.terminal_relay_main(["--internal-attach-relay", "fd:3"]) == 0
        assert rt.terminal_relay_main(["--internal-shell-relay", "fd:4"]) == 0
        assert calls == [("attach", "fd:3", ["tmux", "attach", "-t", "sandbox"]), ("shell", "fd:4")]
    elif scenario == "sad":  # another entry point is runtime.py's: refused, nothing started
        assert rt.terminal_relay_main(["--internal-bootstrap"]) == 2 and calls == []
        assert "internal entry point" in err.getvalue()
    else:  # the right name with a wrong number of arguments
        assert rt.terminal_relay_main(["--internal-shell-relay"]) == 2
        assert rt.terminal_relay_main(["--internal-attach-relay", "a", "b"]) == 2 and calls == []
