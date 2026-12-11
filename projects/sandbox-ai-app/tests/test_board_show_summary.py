"""Board review (is a setup SHOWN as it starts): the line a part shows under its title says what its options say - a
network part that lets the agent reach every destination never says "the agent's provider only"."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, board as B, board_view as BV  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def sai():
    return backend.SandboxAI()


def network_line(sai, argv):
    return BV.summary(B.from_argv(sai, "claude", argv).first("network"), "claude")


@pytest.mark.parametrize("argv, shown", [
    (["--egress-all-allow"], "every destination"),
    (["--allow", "10.0.0.0/8"], "10.0.0.0/8"),
    (["--allow-tcp", "192.0.2.5:22"], "192.0.2.5:22"),
    (["--allow-host-port", "3000"], "localhost:3000"),
    (["--dns"], "--dns"),
    (["--frontier"], "--frontier"),
    (["--nameserver", "9.9.9.9"], "--nameserver 9.9.9.9"),
    (["--allow-shared-wildcard", "x.example"], "--allow-shared-wildcard x.example"),
    (["--network", "mynet"], "--network mynet"),
    (["--allow-host", "a.example", "--allow-host", "b.example"], "a.example, b.example"),
])
def test_the_network_part_names_what_it_lets_through(sai, argv, shown):
    assert shown in network_line(sai, argv)


def test_the_network_part_says_provider_only_only_when_nothing_else_is_set(sai):
    assert network_line(sai, []) == "the agent's provider only"
