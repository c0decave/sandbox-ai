"""Happy/sad/edge contracts of the launcher functions of performance round p2 of 0.2.92 (the start): the allowed
names' lookup in Podman's network begun before the start's checks (lookup_ahead), what it asks (lookup_groups,
lookup_key), taken where the start asks the same (taken_lookup) and else waited for (settle_lookup). The structural
guards: tests/test_perf_092_start_p2.py."""
import threading
import types

import pytest

from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def start(*options):
    a = s.parse_args(["claude", *options])
    a.tmux = False  # (in the foreground: resolve_tmux's answer without a terminal)
    return a


@pytest.fixture
def asked(monkeypatch):
    """[(the options it was asked with, [names])] of every lookup in Podman's network (resolve_pod_hosts, faked:
    each name has 192.0.2.1)."""
    found = []

    def resolve(a, names, image=None):
        found.append((a, list(names)))
        return {name: ["192.0.2.1"] for name in names}
    monkeypatch.setattr(s, "resolve_pod_hosts", resolve)
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    return found


def test_lookup_groups(scenario, monkeypatch):
    a = start()
    allowed = s.allowed_hosts(a)
    if scenario == "happy":  # every allowed name wanted, nothing remembered, no LLM server
        assert s.lookup_groups(a) == (allowed, [], [])
    elif scenario == "sad":  # remembered names apart (one no longer allowed is not asked)
        a.remembered_hosts = [allowed[1], "gone.example"]
        assert s.lookup_groups(a) == ([name for name in allowed if name != allowed[1]], [allowed[1]], [])
    else:  # the --llm server's names, not asked for (nor its module loaded) without LLM
        a.llm = "lab"
        monkeypatch.setattr(s, "load_llm_module", lambda: types.SimpleNamespace(pinned_names=lambda b: ["llm.lan"]))
        assert s.lookup_groups(a)[2] == ["llm.lan"]
        monkeypatch.setattr(s, "load_llm_module", lambda: pytest.fail("loaded"))
        assert s.lookup_groups(a, llm=False)[2] == []


def test_lookup_key(scenario):
    a, groups = start(), (["api.example"], [], [])
    if scenario == "happy":  # the same start, the same names: the same key, lists or tuples alike
        assert s.lookup_key(a, groups) == s.lookup_key(start(), (("api.example",), (), ()))
    elif scenario == "sad":  # other names, another image, network or Podman: another key
        key = s.lookup_key(a, groups)
        assert s.lookup_key(a, (["other.example"], [], [])) != key
        for name, value in (("image", "localhost/other:latest"), ("network", "mine"),
                            ("podman_url", "unix:///run/other.sock")):
            b = start()
            setattr(b, name, value)
            assert s.lookup_key(b, groups) != key, name
    else:  # no --network: Podman's own (POD_NETWORK), as resolve_pod_hosts asks
        assert s.lookup_key(a, groups)[2] == s.POD_NETWORK


def test_lookup_ahead(scenario, asked, monkeypatch):
    if scenario == "happy":  # a start in the foreground: every name asked at once, of a copy of its options
        a = start()
        early = s.lookup_ahead(a)
        lookup = early["result"]()
        assert lookup(s.allowed_hosts(a)) == {name: ["192.0.2.1"] for name in s.allowed_hosts(a)}
        assert len(asked) == 1 and asked[0][1] == s.allowed_hosts(a) and asked[0][0] is not a
        assert early["key"] == s.lookup_key(a, s.lookup_groups(a))
    elif scenario == "sad":  # where the start looks nothing up there itself
        for change in ({"backend": "bwrap"}, {"vpn": "wg0"}, {"dry_run": True}, {"fix_plan": True}, {"tmux": True},
                       {"session": "named"}, {"offline": True}):
            a = start()
            for name, value in change.items():
                setattr(a, name, value)
            assert s.lookup_ahead(a) is None, change
        monkeypatch.setattr(s.os, "geteuid", lambda: 0)
        assert s.lookup_ahead(start()) is None  # (root: refused below)
        assert asked == []
    else:  # a name that is no host name: validate refuses it, nothing is asked of DNS for it
        a = start()
        a.allow_host = ["bad_name!"]
        assert s.lookup_ahead(a) is None and asked == []


class Client:
    """The lookup's podman client as settle_lookup sees it: running until killed."""

    def __init__(self, running=True):
        self.running, self.killed = running, False

    def poll(self):
        return None if self.running else 0

    def kill(self):
        self.killed, self.running = True, False


def test_settle_lookup(scenario, monkeypatch):
    removed = []
    monkeypatch.setattr(s, "remove_lookup", lambda a, name: removed.append(name))
    if scenario == "happy":  # waited for, its answer unused; STOP (Ctrl+C): its client ended, its container removed
        done = threading.Event()
        assert s.settle_lookup({"result": done.set}) is None and done.is_set()
        client = Client()
        early = {"result": lambda: pytest.fail("waited for"),
                 "target": {"a": None, "lock": threading.Lock(), "process": client, "name": "sandbox-ai-lookup-1-a"}}
        assert s.settle_lookup(early, stop=True) is None and client.killed and removed == ["sandbox-ai-lookup-1-a"]
        assert early["target"]["stopped"]  # (one not begun yet begins no more)
    elif scenario == "sad":  # its failure is the start's no longer; one that ended by itself is not removed
        def failing():
            raise RuntimeError("podman went")
        assert s.settle_lookup({"result": failing}) is None
        ended = Client(running=False)
        assert s.settle_lookup({"target": {"lock": threading.Lock(), "process": ended, "name": "x"}}, stop=True) \
            is None and not ended.killed and removed == []
    else:  # none begun; Ctrl+C while it is waited for is the human's; stopped before its client was made
        assert s.settle_lookup(None) is None and s.settle_lookup(None, stop=True) is None

        def interrupted():
            raise KeyboardInterrupt
        with pytest.raises(KeyboardInterrupt):
            s.settle_lookup({"result": interrupted})
        target = {"lock": threading.Lock()}
        assert s.settle_lookup({"target": target}, stop=True) is None and target["stopped"] and removed == []


def test_taken_lookup(scenario, asked):
    a = start()
    groups = s.lookup_groups(a)
    if scenario == "happy":  # the checks changed nothing of it: taken, what it asks later asked with A itself
        early = s.lookup_ahead(a)
        assert s.taken_lookup(a, early, groups) is early["result"] and early["target"]["a"] is a
    elif scenario == "sad":  # the checks changed its names: waited for (no lookup outlives the start), not taken
        early = s.lookup_ahead(a)
        a.allow_host = [*a.allow_host, "more.example"]
        assert s.taken_lookup(a, early, s.lookup_groups(a)) is None
        assert len(asked) == 1 and "more.example" not in asked[0][1]
    else:  # none begun
        assert s.taken_lookup(a, None, groups) is None and asked == []
