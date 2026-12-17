"""The two runs of tests/test_nft_batch_live.py really differ (review of 0.2.83): "namespace" is the root of a network
namespace, "user namespace" an unprivileged user's own user namespace - before, both were the unprivileged one where
that works, and the second vanished without a word where it does not. In CI a missing run fails."""
import types

import nft_namespaces as N


class Machine:
    """A host: which commands exist, who runs, and which prefixes can make a link."""

    def __init__(self, euid=1000, tools=("unshare", "nft", "ip", "sudo"), allowed=()):
        self.euid, self.tools, self.allowed, self.ran = euid, tools, [list(a) for a in allowed], []

    def which(self, name):
        return f"/usr/bin/{name}" if name in self.tools else None

    def run(self, command, **kwargs):
        self.ran.append(command)
        ok = any(command[:len(prefix)] == prefix for prefix in self.allowed)
        return types.SimpleNamespace(returncode=0 if ok else 1)

    def prefixes(self):
        return N.prefixes(self.run, self.which, lambda: self.euid)


def test_a_user_with_both_gets_two_different_runs():
    found = Machine(allowed=[N.USER, ["sudo", "-n", "unshare", "--net"]]).prefixes()
    assert found == {"namespace": ["sudo", "-n", "unshare", "--net"], "user namespace": N.USER}
    assert "--user" not in found["namespace"] and "sudo" not in found["user namespace"]


def test_root_is_the_root_of_the_namespace_and_the_user_namespace_is_still_its_own():
    found = Machine(euid=0, allowed=[["unshare", "--net"], N.USER]).prefixes()
    assert found == {"namespace": ["unshare", "--net"], "user namespace": N.USER}


def test_where_the_user_namespace_is_refused_only_the_root_one_is_left_and_ci_says_so(monkeypatch):
    found = Machine(allowed=[["sudo", "-n", "unshare", "--net"]]).prefixes()
    assert list(found) == ["namespace"]
    assert N.missing(found, {}) == []  # (elsewhere that is a plain absence)
    assert N.missing(found, {N.REQUIRE: "1"}) == ["user namespace"]
    assert N.missing(Machine(allowed=[N.USER]).prefixes(), {N.REQUIRE: "1"}) == ["namespace"]
    assert N.missing(Machine(allowed=[N.USER, ["sudo", "-n", "unshare", "--net"]]).prefixes(), {N.REQUIRE: "1"}) == []


def test_without_the_tools_there_is_nothing():
    assert Machine(tools=("sudo",), allowed=[N.USER]).prefixes() == {}
    assert Machine(allowed=[]).prefixes() == {}
