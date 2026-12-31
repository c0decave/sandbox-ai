#!/usr/bin/env python3
"""ARTEX's data goes along with a copy, move or duplicate of its session (copy/move review round 3, R2-7: ARTEX is a
customer project's - its findings, the PostgreSQL, its stores and skills in the session's Podman volume, were left
behind with eight commands to type).

  - send(S, NAME, SINK): `podman volume export` of the session's ARTEX volume into SINK, the session held still
    meanwhile (a running one paused: ARTEX runs in its pod, its PostgreSQL writes nothing while it is frozen).
  - receive(S, NAME, SOURCE): that data as the volume of the stopped session NAME here - made with its own labels (its
    key, this sandbox-ai state, its owner: services.artex_volume uses only a volume whose labels say it is this
    session's), filled by `podman volume import`, never into one that is there already.
  - `sandbox-ai artex data send SESSION` (to standard output) and `... receive SESSION` (from standard input): the
    two ends over SSH - a copy or move to a host, a relay between two hosts. An older sandbox-ai at either end knows
    neither (hosts.too_old_there: its version, never the words alone - weekly review B2): its update offered, else said
    as before.

Before the session's first start where it arrives, so that ARTEX starts on its own findings. Standard library only."""
import contextlib
import re
import shutil
import subprocess
import threading

CHUNK = 1 << 20
SECONDS = 7200       # the whole volume, at most
NONE = 3             # send's exit status when the session has no ARTEX data (nothing is written)


def printable(s, text):
    return s.launcher().printable(str(text))


def services(s):
    return s.services_module()


def podman(s):
    return services(s).images_module().podman()


def volume_of(s, key):
    """The volume of ARTEX's data of the session KEY here, else None (none, or Podman does not answer)."""
    names = [entry["volume"] for entry in s.artex_volumes_of(key)]
    return names[0] if names else None


def send(s, name, sink):
    """ARTEX's data of the session NAME into SINK (a binary stream). The bytes written; None when it has none.
    ValueError: Podman's refusal."""
    key = s.resolve(name)
    volume = volume_of(s, key)
    if volume is None:
        return None
    total = 0
    with s.session_state().snapshot(s, key):  # (paused for the moment when it runs; one held for a move stays so)
        process = subprocess.Popen([*podman(s), "volume", "export", volume], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        said = []
        reader = threading.Thread(target=lambda: said.append(process.stderr.read(8192)), daemon=True)
        reader.start()
        try:
            while chunk := process.stdout.read(CHUNK):
                sink.write(chunk)
                total += len(chunk)
            sink.flush()
        except BaseException:
            process.kill()  # (the other end is gone, or a cancel: never a volume export left running)
            raise
        finally:
            process.stdout.close()
            status = process.wait()
            reader.join(timeout=10)
    if status != 0:
        words = (said[0] if said else b"").decode("utf-8", "replace").strip()[-300:]
        raise ValueError(f"podman volume export {volume}: {printable(s, words) or f'exit status {status}'}")
    return total


def target_volume(s, key):
    """The name of the volume ARTEX's data of the session KEY is kept in (services.volume_name of its service)."""
    return services(s).volume_name(re.sub(r"[^A-Za-z0-9_.-]", "-", str(key))[:64], {"name": "artex"}, 0)


def receive(s, name, source):
    """ARTEX's data read from SOURCE (a binary stream, send's) as the volume of the stopped session NAME here. The
    volume's name. ValueError: it runs, it has ARTEX's data already, Podman refused - nothing of it is left."""
    key = s.resolve(name)
    data = s.load(key)
    shown = printable(s, s.display(key, data))
    state = s.status(key, data)
    if state != "stopped":
        raise ValueError(f"{shown} is {state}: ARTEX's data goes into a stopped session only (its start reads it)")
    sv, pm = services(s), podman(s)
    volume = target_volume(s, key)
    exists = subprocess.run([*pm, "volume", "exists", volume], stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=60).returncode
    if exists == 0:
        raise ValueError(f"{shown} has ARTEX's data of its own already (the Podman volume {volume}): nothing was "
                         f"changed - back it up: podman volume export {volume} --output artex-data.tar")
    if exists != 1:
        raise ValueError(f"Podman did not answer whether the volume {volume} is there: nothing was changed")
    owner = data.get("volume_id") if isinstance(data.get("volume_id"), str) else None
    labels = [f"{sv.VOLUME_LABEL}={key}", f"{sv.STATE_LABEL}={sv.state_id(s.root())}",
              *([f"{sv.OWNER_LABEL}={owner}"] if owner else [])]
    made = subprocess.run([*pm, "volume", "create", *[word for label in labels for word in ("--label", label)],
                           volume], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if made.returncode != 0:
        raise ValueError(f"the volume {volume} for ARTEX's data: {printable(s, made.stderr.strip()[-300:])}")
    try:
        process = subprocess.Popen([*pm, "volume", "import", volume, "-"], stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        total = 0
        try:
            while chunk := source.read(CHUNK):
                process.stdin.write(chunk)
                total += len(chunk)
        finally:
            with contextlib.suppress(OSError):
                process.stdin.close()
            said = process.stderr.read(8192).decode("utf-8", "replace").strip()
            status = process.wait(timeout=SECONDS)
        if status != 0 or not total:
            raise ValueError(f"podman volume import {volume}: "
                             + (printable(s, said[-300:]) or f"exit status {status}" if total else "nothing arrived"))
        with contextlib.suppress(OSError):
            (s.session_dir(key) / sv.ARTEX_MARK).write_text(volume + "\n")
    except BaseException:
        subprocess.run([*pm, "volume", "rm", volume], stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        raise
    return volume


def here(s, key, new_key):
    """A duplicate's: ARTEX's data of the session KEY copied into the new session NEW_KEY's own volume. Its volume, or
    None when KEY has none."""
    if volume_of(s, key) is None:
        return None
    import os
    reader, writer = os.pipe()
    failed = []

    def produce():
        try:
            with os.fdopen(writer, "wb") as sink:
                send(s, key, sink)
        except BaseException as exc:  # noqa: BLE001 - said by the caller
            failed.append(exc)
    thread = threading.Thread(target=produce, daemon=True)
    thread.start()
    try:
        with os.fdopen(reader, "rb") as source:
            made = receive(s, new_key, source)
    except BaseException:
        thread.join(timeout=60)
        if failed:
            raise failed[0] from None
        raise
    thread.join(timeout=60)
    if failed:
        raise failed[0]
    return made


def to_host(s, key, host, target, run_stream, out, command, fix=False, hooks=None, timeout=SECONDS):
    """A copy or move of the session KEY that is imported on HOST as TARGET: its ARTEX data sent there (`artex data
    receive` there), before its first start there - a sandbox-ai there too old to take it is updated first (asked on
    a terminal, FIX without asking; HOOKS: transfer_parts.update_there's). True: it went along (said by OUT); False:
    it did not - said, and the caller says how to take it along by hand; None: it has none."""
    if volume_of(s, key) is None:
        return None
    there, shown = printable(s, host), s.display(key, s.load(key))

    def sent():
        try:
            return run_stream(host, ["artex", "data", "receive", target], lambda stream: send(s, key, stream),
                              timeout=timeout, idle=600)
        except (OSError, ValueError) as exc:
            return 1, "", str(exc)
    status, stdout, stderr = sent()
    older = status != 0 and s.hosts().too_old_there(host, status, stdout, stderr)
    if older:
        with contextlib.suppress(ValueError):  # (declined, or nobody to ask: said below as before)
            if s.session_state().module("transfer_parts").update_there(
                    s, host, f"sandbox-ai session {command}: the sandbox-ai on {there} is older and does not take "
                    f"ARTEX's data of {printable(s, shown)} along", command, fix, hooks):
                status, stdout, stderr = sent()
                older = status != 0 and s.hosts().too_old_there(host, status, stdout, stderr)
    return said(s, out, command, shown, there, target, status, stdout, stderr, older)


def said(s, out, command, shown, there, target, status, stdout, stderr, older=False):
    """What the copy or move says of ARTEX's data that was sent to THERE as TARGET's (STATUS of its receive; OLDER:
    the sandbox-ai there is older and lacks the receive - hosts.too_old_there)."""
    shown, words = printable(s, shown), " ".join(f"{stdout or ''} {stderr or ''}".split())
    if status == 0:
        out(f"sandbox-ai session {command}: ARTEX's data of {shown} (its findings) went along: {printable(s, target)} "
            f"on {there} starts with it")
        return True
    if older:
        out(f"sandbox-ai session {command}: warning: ARTEX's data of {shown} did not go along: the sandbox-ai on "
            f"{there} is older and does not take it (sandbox-ai hosts update {there})")
    else:
        out(f"sandbox-ai session {command}: warning: ARTEX's data of {shown} did not go along: "
            f"{printable(s, words[-300:]) or f'exit status {status}'}")
    return False


def relayed(s, source, name, target, wanted, argv, popen, out, command, here_, there):
    """A relay's: ARTEX's data of NAME on SOURCE sent to TARGET as WANTED's (`artex data send` there piped into
    `artex data receive` here or there), before its first start there. As to_host; None when it has none (or SOURCE
    says nothing of it: an older sandbox-ai). Asked only when SOURCE's plan says it has some ("artex")."""
    sender = popen(argv(source, ["artex", "data", "send", name]), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                   stderr=subprocess.PIPE, start_new_session=True)
    first = sender.stdout.read(1)
    if not first:
        sent = sender.stderr.read(8192).decode("utf-8", "replace")
        status = sender.wait()
        if status == NONE or status != 0 and "no ARTEX data" in sent or s.hosts().too_old_there(source, status, "",
                                                                                                    sent):
            return None  # (none - or a source too old to say: as before, nothing said of it)
        return said(s, out, command, name, there, wanted, status, "", f"on {here_}: {sent}")
    receiver = popen(argv(target, ["artex", "data", "receive", wanted]), stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        receiver.stdin.write(first)
        shutil.copyfileobj(sender.stdout, receiver.stdin, CHUNK)
    except OSError:
        pass  # (the receiver ended early: its words say why)
    finally:
        with contextlib.suppress(OSError):
            receiver.stdin.close()
        receiver.stdin = None  # (written and closed: communicate only reads what it says)
    stdout, stderr = receiver.communicate(timeout=SECONDS)
    sender.wait(timeout=60)
    status = receiver.returncode or sender.returncode
    stdout = stdout.decode("utf-8", "replace")
    stderr = stderr.decode("utf-8", "replace") or sender.stderr.read(8192).decode("utf-8", "replace")
    return said(s, out, command, name, there, wanted, status, stdout, stderr,
                status != 0 and s.hosts().too_old_there(target, receiver.returncode, stdout, stderr))
