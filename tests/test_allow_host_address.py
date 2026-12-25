"""An address given as a host name (--allow-host 192.0.2.7: at the start - its options, a project file, a preset, the
app's and the web interface's start - and in `sandbox-ai net allow` - the app's and the web interface's release
dialogs run it) opens HTTPS (port 443) only, as for a name: a port scan of it was asked about every other port,
and nothing had said so (user 2026-12-21: "ich habe ips freigegeben TROTZDEM muss ich einzelne port connections
freigeben"). Never silent now: one short line says that 443 alone is open and gives the forms for every port."""
import pytest

import test_feature_matrix as fm
import test_net as tn
from test_net import no_login_runtime, sandbox  # noqa: F401  (fixtures)

s = fm.s
NOTE = ("--allow-host 192.0.2.7 opens HTTPS (port 443) only; every port: --allow-net 192.0.2.7 (one port: "
        "--allow-tcp 192.0.2.7:PORT)")


def test_the_start_says_an_address_as_a_host_opens_443_only(capsys):
    s.validate(s.parse_args(["claude", "--no-config", "--allow-host", "example.org,192.0.2.7"]))
    err = capsys.readouterr().err
    assert f"agent-sandbox: note: {NOTE}" in err
    assert err.count("opens HTTPS (port 443) only") == 1, "a name is no address: nothing said of example.org"


def test_a_name_alone_says_nothing(capsys):
    s.validate(s.parse_args(["claude", "--no-config", "--allow-host", "example.org"]))
    assert "opens HTTPS (port 443) only" not in capsys.readouterr().err


def test_net_allow_says_an_address_as_a_host_opens_443_only(sandbox):  # noqa: F811
    status, lines = tn.run_net(["allow", "--allow-host", "192.0.2.7"])
    assert status == 0, lines
    assert any(line.endswith(f"note: {NOTE}") for line in lines), lines
    # (the supervisor took it as the start does: HTTPS of the address - it refused it as a name to follow before)
    assert sandbox["network"].allows("192.0.2.7", 443) and not sandbox["network"].allows("192.0.2.7", 22)
    status, lines = tn.run_net(["allow", "--allow-host", "example.org"])
    assert status == 0 and not any("opens HTTPS (port 443) only" in line for line in lines), lines
