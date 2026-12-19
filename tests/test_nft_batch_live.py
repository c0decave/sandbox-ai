"""A firewall with thousands of allowed addresses in the kernel (0.2.83): tests/nft_batch_probe.py loads the sandbox's
firewall as the bootstrap loads it - the table, then the addresses in calls of bounded size - in a network namespace of
its own and tries TCP connections, then changes it as a run does (3000 addresses allowed, half of them taken back, a
stricter security mode, the kill switch) with the real nft. Before 0.2.83 a long allow-list was one rule for each address,
one batch of hundreds of kilobytes: nft sent it in one netlink message, and where the socket's buffer cannot be raised
(SO_SNDBUFFORCE needs CAP_NET_ADMIN in the initial user namespace: a rootless container has none) it failed with
"netlink: Error: Could not process rule: Message too long" and the session could not be resumed.

Run in up to three ways: as root of a network namespace (`unshare --net` as root, or through sudo), as root of a user
namespace of an unprivileged user (`unshare --user --map-root-user --net`: no CAP_NET_ADMIN in the initial namespace - the
case of a rootless container; tests/nft_namespaces.py tells the two apart), and - in CI - from the report of the probe
run in a debian:bookworm container (SANDBOX_AI_NFT_PROBE_OUT: the nftables of the images, 1.0.6). The CI job sets
SANDBOX_AI_CI_REQUIRE_USERNS: a namespace that cannot be made is a failure there, not a skipped line. The control (the
old form of the same list in one batch) is only reported, as a warning with what nft said: it is the evidence of the
cause, not a promise about every kernel. Needs nft, ip and a namespace with CAP_NET_ADMIN; skipped without them."""
import json
import os
from pathlib import Path
import subprocess
import sys
import warnings

import pytest

import nft_namespaces

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tests" / "nft_batch_probe.py"
LAUNCHER = ROOT / "sandbox" / "agent_sandbox.py"
CONTAINER = "bookworm nft 1.0.6"  # the report of the probe run in a debian:bookworm container (the images' nftables)
CONTAINER_OUT = "SANDBOX_AI_NFT_PROBE_OUT"  # a folder with probe.json and probe.err of that run (the CI job makes them)
PREFIXES = nft_namespaces.prefixes()  # {"namespace": root of a network namespace, "user namespace": an unprivileged user's own}
NONE = "none here"


def test_the_ci_job_ran_both_namespaces():
    """Where the job asks for both (SANDBOX_AI_CI_REQUIRE_USERNS: it lets unprivileged user namespaces be made), a run
    that cannot be made is a failure, not a skipped line - the rootless case is what the sets were made for."""
    absent = nft_namespaces.missing(PREFIXES)
    assert not absent, (f"no {' and no '.join(absent)} here: on ubuntu-24.04 `sudo sysctl -w "
                        "kernel.apparmor_restrict_unprivileged_userns=0` allows a user namespace")


def container_run():
    """(stdout, stderr) the probe left in the folder CONTAINER_OUT names (run by the job in a debian:bookworm container: the
    nftables of every image, 1.0.6, which the runner's own nft is not), or None."""
    folder = os.environ.get(CONTAINER_OUT)
    if not folder:
        return None
    return (Path(folder) / "probe.json").read_text(), (Path(folder) / "probe.err").read_text()


@pytest.fixture(scope="module", params=[*sorted(PREFIXES), *([CONTAINER] if os.environ.get(CONTAINER_OUT) else [])] or [NONE])
def report(request):
    if request.param == NONE:
        pytest.skip("needs nft, ip and a network namespace with CAP_NET_ADMIN")
    if request.param == CONTAINER:
        out, err = container_run()
        assert out.strip(), f"the probe in the bookworm container said nothing: {err}"
        done = subprocess.CompletedProcess([], 0, out, err)
    else:
        done = subprocess.run([*PREFIXES[request.param], sys.executable, "-I", str(PROBE), str(LAUNCHER)],
                              capture_output=True, text=True, timeout=900)
    assert done.returncode == 0, done.stderr
    # nft took every rule as it is: the start loads the file as it is (load_firewall), and a change of the run that nft
    # refused in part would be loaded again without the rules that only record (GATE_RECORD_WARNING): not here
    assert "this nft refused the rules that record" not in done.stderr, done.stderr
    return json.loads(done.stdout)["report"]


def test_the_firewall_with_thousands_of_addresses_is_loaded_in_calls_that_fit(report):
    assert report["addresses"] > 3000 and report["pairs"] == 400
    assert report["start calls"] > 10 and report["start largest call"] < 64 * 1024, report
    assert report["start tcp4 elements"] == 400  # (every pair is in the kernel's set)


def test_a_pair_or_a_network_waits_for_the_proxys_dial_and_answers_as_the_target_did(report):
    """Dial first in the kernel (review of ARTEX r2, finding 1): nothing dialed yet, the SYN of a pair's or the network's
    port is held (an allowed name's HTTPS is not); once the proxy's dial answered - here as the supervisor puts it into
    the probe sets - a closed port is a reset, an unreachable one EHOSTUNREACH, one without an answer stays held."""
    assert report["start, nothing dialed"] == {"pair": "held", "network 198.51.100.77:25": "held",
                                               "listed v4 443": "proxy"}, report["start, nothing dialed"]
    assert report["start, dialed"] == {"closed": "closed", "unreachable": "unreachable", "network, closed": "closed",
                                       "not answered": "held"}, report["start, dialed"]


def test_the_listed_addresses_reach_the_proxy_and_nothing_next_to_them_does(report):
    # (the pairs and the network's port: dialed and found open - an "open" answer for the pair's address at another
    # port and for the address past the network opened nothing)
    found = report["start"]
    refused = {"listed, other port", "next to a listed v4", "unlisted v6", "pair, its address elsewhere",
               "past the network 198.51.100.200:25"}
    assert {name for name, outcome in found.items() if outcome == "proxy"} == set(found) - refused, found
    assert {found[name] for name in refused} == {"refused"}, found


def test_what_a_run_allows_in_thousands_and_takes_back_is_what_the_kernel_lets_through(report):
    assert report["run allowed"] == {"first": "proxy", "last": "proxy", "other port": "refused", "not allowed": "refused",
                                     "the start's own": "proxy"}, report["run allowed"]
    assert report["run revoked"] == {"revoked first": "refused", "revoked last of them": "refused", "kept": "proxy",
                                     "kept last": "proxy", "the start's own": "proxy"}, report["run revoked"]


def test_a_stricter_mode_and_the_kill_switch_with_their_sets_in_the_kernel(report):
    # (what the mode took away is dropped at the mode chain, as it was: the client's SYN is not answered)
    assert report["mode"] == {"kept by the mode": "proxy", "taken by the mode": "held", "run allowed, kept": "proxy",
                              "network taken": "held"}, report["mode"]
    # (the network's port: still open in the probe sets - the mode held it, and gives it back as it was)
    assert report["mode back"] == {"taken by the mode": "proxy", "network": "proxy"}, report["mode back"]
    assert report["cut api"] == {"the provider": "proxy", "another listed": "refused", "the run's": "refused"}
    assert report["cut all"] == {"the provider": "refused"}
    assert report["cut off"] == {"the provider": "proxy", "another listed": "proxy"}


def test_adjacent_addresses_and_networks_in_an_interval_set_and_taking_one_of_them_back(report):
    """What the sim cannot say: the kernel's interval sets hold neighbours (single addresses one after another, two
    networks that touch) as separate elements, and `delete element` of one of them takes that one and not its
    neighbours (typical of a CDN's block, and of a revoke)."""
    assert report["adjacent allowed"] == {"first": "proxy", "middle": "proxy", "last": "proxy", "net low": "proxy",
                                          "net high": "proxy", "past": "refused"}, report["adjacent allowed"]
    assert report["adjacent revoked"] == {"first": "proxy", "revoked": "refused", "revoked last": "refused",
                                          "after them": "proxy", "last": "proxy", "net low": "refused",
                                          "net high": "proxy", "just before them": "proxy"}, report["adjacent revoked"]


def test_the_old_form_of_the_same_list_in_one_batch_is_reported(report):
    """Not an assertion about every kernel: whether nft took one rule for each address in one batch where this runs, and
    what it said if not - the evidence for the cause (a batch above the socket's buffer: Message too long)."""
    control = report["control one rule each"]
    warnings.warn(f"control (one rule for each of {control['rules']} addresses, {control['bytes']} bytes, one batch): "
                  f"{'refused: ' + control['stderr'].strip() if control['returncode'] else 'loaded'}")
