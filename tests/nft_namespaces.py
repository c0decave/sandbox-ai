"""The two network namespaces tests/test_nft_batch_live.py runs its probe in, and how they are told apart: the root of a
network namespace (a sandbox that has CAP_NET_ADMIN: `unshare --net` as root, or through sudo) and root of a USER
namespace that an unprivileged user makes (`unshare --user --map-root-user --net`: no CAP_NET_ADMIN in the initial
namespace, as in a rootless container - the case the sets were made for). Standard library only; RUN, WHICH and EUID
are the seams of tests/test_nft_namespaces.py."""
import os
import shutil
import subprocess

REQUIRE = "SANDBOX_AI_CI_REQUIRE_USERNS"  # set by the CI job: a missing user-namespace run fails there instead of vanishing
USER = ["unshare", "--user", "--map-root-user", "--net"]


def works(prefix, run=subprocess.run):
    """Whether a command run behind PREFIX can make a link (CAP_NET_ADMIN in its network namespace)."""
    try:
        done = run([*prefix, "ip", "link", "add", "d0", "type", "dummy"], capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def tools(which=shutil.which):
    return all(which(name) for name in ("unshare", "nft", "ip"))


def root_namespace(run=subprocess.run, which=shutil.which, euid=os.geteuid):
    """The prefix that makes root of a network namespace of the real root (never a user namespace), or None."""
    if not tools(which):
        return None
    candidates = [["unshare", "--net"]] if euid() == 0 else []
    if which("sudo"):
        candidates.append(["sudo", "-n", "unshare", "--net"])
    return next((prefix for prefix in candidates if works(prefix, run)), None)


def user_namespace(run=subprocess.run, which=shutil.which):
    """The prefix that makes root of a user namespace with a network namespace of its own, or None (no `unshare`, or
    the kernel or its AppArmor refuses an unprivileged user one)."""
    return list(USER) if tools(which) and works(USER, run) else None


def prefixes(run=subprocess.run, which=shutil.which, euid=os.geteuid):
    """{"namespace": prefix, "user namespace": prefix} of those that can be made here."""
    found = {"namespace": root_namespace(run, which, euid), "user namespace": user_namespace(run, which)}
    return {name: prefix for name, prefix in found.items() if prefix}


def missing(found, environ=None):
    """What the CI job (REQUIRE set) needs and is not there: the names of the runs that are missing; none elsewhere."""
    if not (os.environ if environ is None else environ).get(REQUIRE):
        return []
    return [name for name in ("namespace", "user namespace") if name not in found]
