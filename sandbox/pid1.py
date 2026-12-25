#!/usr/bin/env python3
"""sandbox-ai's own init: PID 1 of the containers sandbox-ai runs from its own images (the browser's, Cairn's).

    python3 -I pid1.py PROGRAM [ARGUMENT...]

Podman's --init puts the HOST's catatonit into a container as its PID 1, so a host without that package could not
start them ("lookup init binary: exec: "catatonit": executable file not found in $PATH"). These containers bring
their Python with their image and get this file mounted read-only beside their runtime at every start, so nothing of
the host is needed and no image has to be rebuilt for it. What an init does, and nothing else: it starts PROGRAM as
its one child, passes the signals it gets on to it (PID 1 has no default actions: without this `podman stop` would
wait for its timeout), reaps every process that ends - also those handed to PID 1 when their parent went, which would
stay as zombies otherwise - and ends with PROGRAM's exit status (128 + N for one ended by signal N) as soon as PROGRAM
ends; the kernel then ends what is left in the container. Once PROGRAM is started it holds no capability of its own
(drop_capabilities): passing signals to its child of the same user and reaping need none - a container that has some
has them for PROGRAM (the browser's runtime: to run the browser as its own user).

Standard library only.
"""
import errno
import os
import signal
import sys

# Passed on to the program: what ends, interrupts or tells a process something. Never SIGCHLD (ours: a child ended),
# SIGKILL and SIGSTOP (not catchable), nor the faults of this process itself.
FORWARDED = tuple(getattr(signal, name) for name in (
    "SIGTERM", "SIGINT", "SIGHUP", "SIGQUIT", "SIGUSR1", "SIGUSR2", "SIGWINCH", "SIGCONT", "SIGALRM", "SIGPIPE")
    if hasattr(signal, name))


CAP_SETPCAP = 8
PR_CAPBSET_DROP = 24
CAPABILITY_VERSION_3 = 0x20080522  # _LINUX_CAPABILITY_VERSION_3: two 32-bit words for each set
CAPABILITY_SETS = ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")


def capability_sets(status="/proc/self/status"):
    """{"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb": bits} of this process, as its STATUS says them ({} where it
    cannot be read)."""
    found = {}
    try:
        with open(status) as stream:
            for line in stream:
                name, _, value = line.partition(":")
                if name in CAPABILITY_SETS:
                    found[name] = int(value.strip(), 16)
    except (OSError, ValueError):
        return {}
    return found


def drop_capabilities(status="/proc/self/status", libc=None):
    """Every capability of this process gone: its bounding set emptied while it may (CAP_SETPCAP: nothing it starts
    later can gain one either) and its own sets cleared (capset: permitted, effective, inheritable - and with them the
    ambient set). Nothing done, nothing loaded, where it holds none of its own (a container with --cap-drop=ALL). Its
    sets afterwards (capability_sets); OSError when the kernel refused."""
    held = capability_sets(status)
    if held and not any(held.get(name) for name in ("CapInh", "CapPrm", "CapEff", "CapAmb")):
        return held
    import ctypes

    class Header(ctypes.Structure):
        _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]

    class Data(ctypes.Structure):
        _fields_ = [("effective", ctypes.c_uint32), ("permitted", ctypes.c_uint32), ("inheritable", ctypes.c_uint32)]
    libc = libc or ctypes.CDLL(None, use_errno=True)
    if held.get("CapEff", -1) >> CAP_SETPCAP & 1:
        for cap in range(64):
            if held.get("CapBnd", -1) >> cap & 1 and libc.prctl(PR_CAPBSET_DROP, cap, 0, 0, 0) != 0:
                if ctypes.get_errno() != errno.EINVAL:  # (EINVAL: past the kernel's last capability)
                    raise OSError(ctypes.get_errno(), f"capability {cap} stays in the bounding set")
    if libc.capset(ctypes.byref(Header(CAPABILITY_VERSION_3, 0)), (Data * 2)()) != 0:
        raise OSError(ctypes.get_errno(), "its capabilities could not be cleared")
    return capability_sets(status)


def exit_status(status):
    """A shell's exit status of a wait status: the program's own, or 128 + N when signal N ended it."""
    if os.WIFSIGNALED(status):
        return 128 + os.WTERMSIG(status)
    return os.WEXITSTATUS(status) if os.WIFEXITED(status) else 1


def main(argv):
    if not argv:
        print("pid1: usage: pid1.py PROGRAM [ARGUMENT...]", file=sys.stderr)
        return 2
    child = [None]

    def forward(number, _frame):
        if child[0] is not None:
            try:
                os.kill(child[0], number)
            except ProcessLookupError:
                pass
    for number in FORWARDED:  # (before the fork: a signal in between is not lost, it reaches the child when it is known)
        signal.signal(number, forward)
    pid = os.fork()
    if pid == 0:
        for number in FORWARDED:
            signal.signal(number, signal.SIG_DFL)
        try:
            os.execvp(argv[0], argv)
        except OSError as exc:
            print(f"pid1: {argv[0]}: {exc.strerror}", file=sys.stderr)
            os._exit(127 if isinstance(exc, FileNotFoundError) else 126)
    child[0] = pid
    try:
        drop_capabilities()
    except Exception as exc:  # (anything: an init never ends for it - its child runs on all the same)
        print(f"pid1: its capabilities stay ({exc})", file=sys.stderr)
    while True:
        try:
            ended, status = os.wait()
        except ChildProcessError:  # (nothing left at all: the program was reaped by someone else)
            return 1
        if ended == pid:
            return exit_status(status)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
