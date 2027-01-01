"""Happy/sad/edge contracts of the runtime functions of performance round p2 of 0.2.92 (the proxy): where the secret
guard takes a request to go (secret_where), and the shared unpack of a gzip or deflate body it searches with the
canary search (secret_follow). The structural guards: tests/test_perf_092_proxy_p2.py."""
from pathlib import Path
import sys
import types

from test_agent_sandbox_contracts import s, scenario  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_egress_dlp import PROVIDER, settings  # noqa: E402


def test_secret_where(scenario):
    rt = s.RUNTIME
    guard = rt.SecretGuard(settings())
    if scenario == "happy":  # a server as the proxy verified it: its host, at home there
        assert rt.secret_where(guard, "Paste.Example.") == ("paste.example", False, "paste.example")
    elif scenario == "sad":  # a Host header naming another server: nothing at home, not the provider's conversation
        assert rt.secret_where(guard, PROVIDER, claim="other.example") == (PROVIDER, False, "")
    else:  # the run's provider (the model's context), an address in one form
        assert rt.secret_where(guard, PROVIDER) == (PROVIDER, True, PROVIDER)
        assert rt.secret_where(guard, "[::1]:8443")[0] == "::1"


def test_secret_follow(scenario):
    rt = s.RUNTIME
    guard = rt.SecretGuard(settings())
    server = types.SimpleNamespace(secret_guard=guard)
    if scenario == "happy":  # a gzip body: one unpack for both, the guard's search following it
        unpack = rt.secret_follow(server, [("Content-Encoding", "x-gzip")], "paste.example")
        assert isinstance(unpack, rt.SharedUnpack) and not unpack.led
        assert (unpack.follower.packed, unpack.follower.host, unpack.follower.context) == ("gzip", "paste.example", False)
    elif scenario == "sad":  # no guard, an inactive one, a body it cannot undo (br) or none packed: none
        assert rt.secret_follow(types.SimpleNamespace(secret_guard=None), [("Content-Encoding", "gzip")], "h") is None
        assert rt.secret_follow(server, [("Content-Encoding", "br")], "h") is None
        assert rt.secret_follow(server, [], "h") is None
        idle = rt.SecretGuard({"values": [], "shapes": []})
        assert not idle.active and rt.secret_follow(types.SimpleNamespace(secret_guard=idle),
                                                    [("Content-Encoding", "gzip")], "h") is None
    else:  # deflate to the provider through another Host header: searched as secret_request would
        unpack = rt.secret_follow(server, [("Content-Encoding", "deflate")], PROVIDER, "other.example")
        assert (unpack.follower.packed, unpack.follower.host, unpack.follower.context) == ("deflate", "", False)
