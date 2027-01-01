"""Whether a sandbox still runs when its launcher is gone, and what is left of one that does not.

A run is registered by its launcher (agent_sandbox.py, "the supervisor" on the host): run.json in the run directory
($XDG_RUNTIME_DIR/sandbox-ai/runs/RUN) names its PID. With Podman the sandbox itself is a pod (agent-RUN) that
Podman's conmon keeps; it lives on when the launcher is killed without its cleanup (SIGKILL, the OOM killer, a cgroup
that was stopped). Such a run is "orphaned": its container runs, its control socket has nobody behind it on the
host. Its run directory must stay (it is bound into the sandbox), and it is ended with `sandbox-ai stop NAME`, which
stops its pod, records the end and removes what is left, so that a kept start can be resumed.

A run counts as ended only on positive evidence: its launcher's PID is gone (or another process has it now) where
this process can see the launcher's processes, and, with Podman, no container of its pod runs any more (Podman
answered). Inside a sandbox or container the host's processes are not visible: nothing is decided there.

Standard library only.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import time


def _lazy_regex():
    """LazyRegex (lazyre.py: a pattern compiled at its first use, not at import), the one copy of this process."""
    import sys
    loaded = sys.modules.get("sandbox_ai_lazyre")
    if loaded is None:
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "sandbox_ai_lazyre", os.path.join(os.path.dirname(os.path.realpath(__file__)), "lazyre.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_lazyre", loaded)
    return loaded.LazyRegex


LazyRegex = _lazy_regex()

HERE = Path(__file__).resolve().parent


def launch_log():
    """launchlog.py, the one copy of this process (launcher.log; DEBUG lines with SANDBOX_AI_DEBUG=1)."""
    loaded = sys.modules.get("sandbox_ai_launchlog")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_launchlog", HERE / "launchlog.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = sys.modules.setdefault("sandbox_ai_launchlog", module)
    return loaded


LOG = launch_log()
PODMAN_TIMEOUT = 20
CACHE_SECONDS = 2.0
POD_NAME = LazyRegex(r"agent-[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
RUN_ID = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}")
# sandbox-ai's own pods: agent-AGENT-HEX (a run, a session's run, a VPN's pod) and agent-mcp-NAME (an MCP server);
# newer ones also carry RUN_LABEL. Nothing else is ever removed as a leftover.
OWN_POD = LazyRegex(r"agent-(?:(?:claude|codex|opencode|opencode2|hermes|dsh|qwen|goose|openhands|nanobot|letta|pi)-[0-9a-f]{8,12}|mcp-[A-Za-z0-9_-]{1,32})")
RUN_LABEL = "sandbox-ai.run"
SESSION_LABEL = "sandbox-ai.session"
# Container states in which a sandbox still lives (a paused pod too: `sandbox-ai pause`).
LIVE_STATES = ("running", "paused", "stopping")
# Pod states a leftover may be removed in: nothing of it runs. Never "Created" (a pod a starting launcher made a
# moment ago), "Running", "Degraded" or "Paused".
ENDED_POD_STATES = ("Exited", "Stopped", "Error", "Dead")
RUNNER = subprocess.run
_cache = {}
_hung = {}  # Podman URL ("": the local one): its last listing got no answer in time (timed_out)
_refused = {}  # Podman URL: what it said when its last listing failed (refusal; a full disk said as one)


def podman(url, *args):
    return ["podman", *(["--remote", "--url", url] if url else []), *args]


def inside_sandbox(environ=None, root=Path("/")):
    """This process runs inside a sandbox or a container (sandbox-ai's own: $SANDBOX_AI_RUN; Podman's
    /run/.containerenv, Docker's /.dockerenv): the host's processes are not visible from there."""
    environ = os.environ if environ is None else environ
    return bool(environ.get("SANDBOX_AI_RUN")) or (Path(root) / "run/.containerenv").exists() or \
        (Path(root) / ".dockerenv").exists()


def pid_namespace(proc=Path("/proc")):
    """The PID namespace of this process ("pid:[4026531836]"), or None (no /proc: macOS)."""
    try:
        return os.readlink(Path(proc) / "self/ns/pid")
    except OSError:
        return None


def same_namespace(recorded):
    """RECORDED (a "pid_ns" a launcher wrote) is this process's PID namespace, or was not recorded (older versions)."""
    return not (isinstance(recorded, str) and recorded and recorded != pid_namespace())


def pids_visible(record):
    """Whether a missing launcher PID of RECORD (a run.json) means anything here: the launcher recorded its PID
    namespace and this process is in the same one; for records without one (versions before 0.1.78), this process
    runs outside any sandbox or container."""
    recorded = record.get("pid_ns") if isinstance(record, dict) else None
    if isinstance(recorded, str) and recorded:
        return recorded == pid_namespace()
    return not inside_sandbox()


def pod_of(record):
    """The Podman pod of the run RECORD: its run.json's "pod", else agent-RUN (what every launcher names it);
    None when there is none to name."""
    if not isinstance(record, dict):
        return None
    pod = record.get("pod")
    if isinstance(pod, str) and POD_NAME.fullmatch(pod):
        return pod
    run = record.get("run")
    return f"agent-{run}" if isinstance(run, str) and RUN_ID.fullmatch(run) else None


def pods(url=None, fresh=False, clock=time.monotonic, limit=PODMAN_TIMEOUT):
    """{pod name: {"status", "live": containers of it (not the infra one) that run or are paused, "labels"}} as
    Podman (URL: a Podman service, else the local one) lists them ({} without a podman program), or None when
    Podman does not answer (no service, an error, no answer within LIMIT seconds: timed_out says so). Kept for
    CACHE_SECONDS unless FRESH: a listing looks once."""
    key = url or ""
    hit = _cache.get(key)
    if hit is not None and not fresh and clock() - hit[0] < CACHE_SECONDS:
        return hit[1]
    why = ""
    try:
        _hung.pop(key, None)
        done = RUNNER(podman(url, "pod", "ps", "--format", "json"), capture_output=True, text=True,
                      stdin=subprocess.DEVNULL, timeout=max(1.0, float(limit)), check=False)
        listed = json.loads(done.stdout or "null") if done.returncode == 0 else None
        if done.returncode != 0:
            why = f"exit status {done.returncode}: {LOG.tail(done.stderr)}"
        elif not isinstance(listed, list):  # (it was logged with no reason at all)
            why = f"exit status 0, but no list of pods: {LOG.tail(done.stdout, 200) or 'no output'}"
            listed = None
    except FileNotFoundError:
        listed = []  # no podman here: no pod of it can run (a launcher used this same program)
    except (OSError, ValueError, subprocess.TimeoutExpired, RecursionError) as exc:
        why = LOG.exception_text(exc)
        listed = None
        if isinstance(exc, subprocess.TimeoutExpired):
            _hung[key] = True
    # Polled (the app's listing): said once when Podman stops answering, once when it answers again.
    where = f"Podman at {url}" if url else "Podman"
    answered_before = LOG.state(("podman pod ps", key)) is not False
    LOG.changed(("podman pod ps", key), listed is not None, "liveness",
                (None if answered_before else f"{where} answers podman pod ps again") if listed is not None else
                f"{where} does not answer podman pod ps (whether a run's pod still runs stays unknown): {why}",
                "INFO" if listed is not None else "WARNING")
    found = None
    if isinstance(listed, list):
        found = {}
        for pod in listed:
            if not isinstance(pod, dict) or not isinstance(pod.get("Name"), str):
                continue
            infra = pod.get("InfraId")
            containers = pod.get("Containers") if isinstance(pod.get("Containers"), list) else []
            live = [c for c in containers if isinstance(c, dict) and c.get("Id") != infra
                    and str(c.get("Status", "")).lower() in LIVE_STATES]
            labels = pod.get("Labels") if isinstance(pod.get("Labels"), dict) else {}
            found[pod["Name"]] = {"status": str(pod.get("Status") or ""), "live": len(live), "labels": labels,
                                  "containers": len(containers),
                                  # the names of those that run ("Names": one name; a list in some versions)
                                  "names": [name for c in live for name in (
                                      [c.get("Names")] if isinstance(c.get("Names"), str) else
                                      c.get("Names") if isinstance(c.get("Names"), list) else [])
                                      if isinstance(name, str)]}
    _cache[key] = (clock(), found)
    if found is None:
        _refused[key] = why
    else:
        _refused.pop(key, None)
    return found


def refusal(url=None):
    """What Podman (URL) said when its last listing (pods) failed, "" when it answered."""
    return _refused.get(url or "", "")


def timed_out(url=None):
    """Whether Podman (URL) gave no answer at all to the last listing (pods): it hangs, rather than refusing a moment
    (a locked store answers at once) - asking again only waits once more."""
    return bool(_hung.get(url or ""))


def pod_live(pod, url=None, fresh=False, limit=PODMAN_TIMEOUT):
    """True when a container of POD (not the infra one) runs or is paused, False when none does or there is no
    such pod, None when Podman does not answer (within LIMIT seconds)."""
    found = pods(url, fresh, limit=limit)
    if found is None:
        return None
    return bool(found.get(pod, {}).get("live"))


def container_live(record, name):
    """Whether the container NAME of the run RECORD's pod runs (or is paused) as Podman listed its pods last (pods:
    kept CACHE_SECONDS - a listing's verdict read it already): True, False, or None when Podman does not answer."""
    pod = pod_of(record)
    if pod is None or not isinstance(name, str) or not name:
        return False
    url = record.get("podman_url") if isinstance(record.get("podman_url"), str) else None
    found = pods(url)
    if found is None:
        return None
    return name in (found.get(pod) or {}).get("names", [])


def verdict(record):
    """What became of the run RECORD (a run.json) whose launcher PID is gone: "dead" (ended: its directory may
    go), "orphaned" (its Podman pod still runs a container) or "unknown" (this process cannot tell: inside a
    sandbox, another PID namespace, Podman not answering)."""
    def decided(state, why):
        run = record.get("run") if isinstance(record, dict) else None
        LOG.changed(("verdict", str(run)), state, "liveness", f"the run {run} (its launcher is gone): {state}: {why}",
                    "DEBUG" if state == "unknown" else "INFO")
        return state
    if not pids_visible(record):
        return decided("unknown", "its launcher's processes are not visible from here (another PID namespace, a "
                                  "sandbox)")
    if record.get("backend") != "podman":
        return decided("dead", "Bubblewrap ends with its launcher")
    pod = pod_of(record)
    if pod is None:
        return decided("unknown", "its record names no pod")
    url = record.get("podman_url") if isinstance(record.get("podman_url"), str) else None
    live = pod_live(pod, url)
    if live is None:
        return decided("unknown", "Podman does not answer")
    return decided("orphaned", f"its pod {pod} still runs a container") if live else \
        decided("dead", f"no container of its pod {pod} runs")


def remove_ended_pod(record):
    """Remove the pod of the ended run RECORD if Podman still lists it with nothing of it running (a launcher that
    was killed left it); without --force: a pod with a running container is never removed. True if removed."""
    pod = pod_of(record)
    if record.get("backend") != "podman" or pod is None:
        return False
    url = record.get("podman_url") if isinstance(record.get("podman_url"), str) else None
    found = pods(url)
    info = (found or {}).get(pod)
    if info is None or info["live"] or info["status"] not in ENDED_POD_STATES:
        return False
    try:
        done = LOG.run("liveness", f"remove the pod {pod} of an ended run", podman(url, "pod", "rm", pod),
                       runner=RUNNER, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       timeout=PODMAN_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    _cache.pop(url or "", None)
    if done.returncode == 0:
        LOG.info("liveness", f"removed the pod {pod} its killed launcher left behind")
    return done.returncode == 0


def remove_ended_volumes(record):
    """macOS: remove the Podman volume of Cairn's relay (cairn.relay_volume) of the ended run RECORD - a run with
    --cairn whose sockets were in podman machine's VM (run.json "container") - that its killed launcher left behind;
    without --force: a volume a container still uses stays. True if removed."""
    run = record.get("run")
    if record.get("backend") != "podman" or not record.get("cairn") or not record.get("container") or \
            not isinstance(run, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", run):
        return False
    url = record.get("podman_url") if isinstance(record.get("podman_url"), str) else None
    volume = f"sandbox-ai-cairn-{run}"  # (cairn.relay_volume of a run id this check let through)
    try:
        done = LOG.run("liveness", f"remove the volume {volume} of an ended run", podman(url, "volume", "rm", volume),
                       runner=RUNNER, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       timeout=PODMAN_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


CAIRN_VOLUME_PREFIX = "sandbox-ai-cairn-"  # (cairn.relay_volume)
CAIRN_VOLUME_RUN = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def leftover_cairn_volumes(alive, remove=True, url=None, room=None, stayed=None):
    """`sandbox-ai gc`: the Podman volumes of Cairn's relay (cairn.relay_volume: macOS) of runs that have ended -
    ALIVE(run) False; one it cannot judge (it raises) stays - removed unless REMOVE is False, without --force, which
    Podman refuses while a container uses one (it stays for a later gc). The runs' names. An ended run's cleanup
    (remove_ended_volumes) tries once; a volume Podman refused then (its pod not removed yet, Podman not answering)
    had nothing left to name it once the run's directory went. Podman that does not answer: nothing."""
    try:
        done = RUNNER(podman(url, "volume", "ls", "--format", "{{.Name}}"), capture_output=True, text=True,
                      stdin=subprocess.DEVNULL, timeout=PODMAN_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if done.returncode != 0 or not isinstance(done.stdout, str):
        return []
    found = []
    for name in dict.fromkeys(done.stdout.split()):
        run = name[len(CAIRN_VOLUME_PREFIX):]
        if not name.startswith(CAIRN_VOLUME_PREFIX) or not CAIRN_VOLUME_RUN.fullmatch(run):
            continue
        try:
            if alive(run):
                continue
        except Exception:  # noqa: BLE001 - what cannot be judged is never removed
            continue
        if remove:
            why = podman_attempt(room, podman(url, "volume", "rm", name), f"remove the volume {name} of an ended run")
            if why is not None:
                if stayed is not None:  # (ROOM, STAYED: as remove_pods - a full disk said once, by gc)
                    stayed[f"volume {name}"] = why
                continue  # (a container uses it: a later gc)
        found.append(run)
    return found


TEMPORARY_PREFIX = "agent-sandbox-"  # the launcher's temporary folders (its session's and its proxy's)


def discard(directory):
    """Remove the run directory DIRECTORY of an ended run, its browser directory (RUN.browser), the folder of its
    sandbox browser's VNC socket (RUN.browser-vnc, browser.vnc_dir), that of its Cairn relay (RUN.cairn,
    cairn.relay_dir: the socket and the log of the workers' calls) and its ARTEX folder (RUN.artex,
    artex.console_dir: the console's address and password) beside it, and the temporary folders its run.json
    names (a launcher killed with SIGKILL left them for good: the proxy's proxy.json holds the --api-key keys and the
    Git and LLM tokens in plain text, the session's folder the tokens given at run time)."""
    directory = Path(directory)
    keep_answers(directory)
    try:
        record = json.loads((directory / "run.json").read_text())
    except (OSError, ValueError, RecursionError):
        record = None
    if isinstance(record, dict):
        for key in ("session_dir", "proxy_dir"):
            remove_temporary(record.get(key))
    release_remote(directory.name)
    shutil.rmtree(directory, ignore_errors=True)
    for suffix in (".browser", ".browser-vnc", ".cairn", ".artex"):
        shutil.rmtree(directory.with_name(directory.name + suffix), ignore_errors=True)


def keep_answers(directory):
    """What the run in DIRECTORY asked and what was answered, written to the state directory before the directory goes
    (approvals.keep_ended: the Approvals page's Allowed, Refused and Timed out tabs keep showing the answers of an ended
    run, greyed out - the user, 2026-12-02), unless it has none; never raises: the run's cleanup goes on. The
    launcher keeps them itself when it ends cleanly (agent_sandbox.keep_ended_answers); this is for a run that ended
    without that (its launcher was killed, the machine restarted and its directory is found later)."""
    try:
        if not any(entry.name.endswith((".done", ".state", ".answer")) for entry in os.scandir(directory / "approvals")):
            return None
        spec = importlib.util.spec_from_file_location("sandbox_approvals_for_liveness", HERE / "approvals.py")
        approvals = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(approvals)
        return approvals.keep_ended(directory)
    except FileNotFoundError:  # (it asked nothing: no approvals folder)
        return None
    except Exception as exc:  # noqa: BLE001 - never stops the cleanup of an ended run
        LOG.warning("gc", f"{directory.name}: the answers of the ended run could not be kept", exc)
        return None


def release_remote(run):
    """Unmount the remote folders (sshfs://) of the ended run RUN that its launcher left mounted (killed, or its
    sandbox outlived it): remotefs.release; never raises."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_ai_remotefs_liveness", HERE / "remotefs.py")
        remote = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(remote)
        return remote.release(run)
    except Exception as exc:  # noqa: BLE001 - the run's cleanup goes on (gc tries again)
        LOG.warning("gc", f"{run}: its remote folders (sshfs) could not be unmounted; sandbox-ai gc tries again", exc)
        return []


def remove_temporary(path):
    """Remove PATH when it is one of the launcher's temporary folders: an absolute path to a folder (never a link)
    named agent-sandbox-..., of this user. Anything else a damaged run.json names is left alone."""
    if not isinstance(path, str) or not os.path.isabs(path) or not Path(path).name.startswith(TEMPORARY_PREFIX):
        return
    try:
        info = os.lstat(path)
    except OSError:
        return
    if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid():
        shutil.rmtree(path, ignore_errors=True)


# Why a run's supervisor ended while its sandbox ran on, and what was done about it: written once (the first, most
# precise word wins) by the launcher whose pod Podman could not remove (agent_sandbox.sandbox_outlived), by the
# sandbox's own watch of its launcher (runtime.SUPERVISOR_END: the same name and fields) in the run directory, and by
# the terminal that started a session and reaped its supervisor (sessions.reap_supervisor) in the session directory.
# {"time", "why", "cut": the kill switch's mode that holds now or None, "cut_error", "by", "run", "pod", "status"}.
SUPERVISOR_END = "supervisor-ended.json"
SUPERVISOR_END_LIMIT = 16 << 10
END_TEXT_LIMIT = 400


# Whose record of a gone supervisor wins over another's of the same run in one directory (record_supervisor_end): a
# stop's (it killed the supervisor: the terminal's reaper may see that end first) over the launcher's and the
# terminal's, which win over the sandbox's own watch's (it only saw it gone).
END_RANK = {"stop": 3, "launcher": 2, "terminal": 1, "sandbox": 0}


def record_supervisor_end(directory, why, by, **fields):
    """Keep in DIRECTORY (SUPERVISOR_END) that the run's supervisor ended while its sandbox runs on: WHY, BY whom it
    was seen (launcher, sandbox, terminal, stop), FIELDS (cut, cut_error, run, pod, status). A record that is there
    stays - but one of another run (an earlier run's, written after the launch cleared it), a damaged one, or one of
    the same run by whom END_RANK puts below BY is replaced (read, compared, os.replace). Never through a link; True
    if written. Never raises (a full disk loses it: the terminal still says it)."""
    entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "why": str(why)[:END_TEXT_LIMIT],
             "by": str(by), **{key: value for key, value in fields.items() if value is not None}}
    path = Path(directory) / SUPERVISOR_END
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except FileExistsError:
        there = supervisor_end(directory)
        # (a record without its run - or a writer that does not know it - is not "another run's": first word wins)
        other_run = bool(there and there.get("run") and entry.get("run") and there.get("run") != entry.get("run"))
        if there is not None and not other_run and \
                END_RANK.get(str(there.get("by")), 0) >= END_RANK.get(entry["by"], 0):
            return False
        temporary = path.with_name(f".{SUPERVISOR_END}.{os.getpid()}-{os.urandom(4).hex()}")
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(json.dumps(entry))
            os.replace(temporary, path)
            return True
        except (OSError, ValueError, TypeError):
            try:
                os.unlink(temporary)
            except OSError:
                pass
            return False
    except OSError:
        return False
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(entry))
        return True
    except (OSError, ValueError, TypeError):
        return False


def supervisor_end(directory, run=None):
    """The record of DIRECTORY (record_supervisor_end), or None: read without following a link, at most
    SUPERVISOR_END_LIMIT bytes, only its known fields of plain types (the sandbox's own watch writes it too). RUN: only
    a record of that run (a session's directory outlives its runs)."""
    if not directory:
        return None
    try:
        fd = os.open(Path(directory) / SUPERVISOR_END, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except (OSError, ValueError):
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        raw = os.read(fd, SUPERVISOR_END_LIMIT)
    except OSError:
        return None
    finally:
        os.close(fd)
    try:
        found = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or not isinstance(found.get("why"), str):
        return None
    end = {key: found[key][:END_TEXT_LIMIT] for key in ("time", "why", "cut", "cut_error", "by", "run", "pod")
           if isinstance(found.get(key), str)}
    if isinstance(found.get("status"), int) and not isinstance(found.get("status"), bool):
        end["status"] = found["status"]
    if run is not None and end.get("run") not in (None, run):
        return None
    return end


def end_text(end):
    """What the record END (supervisor_end) says, in words: when the supervisor ended, why, and whether the sandbox's
    network was cut. Control characters escaped."""
    when = str(end.get("time") or "")
    when = when[:16].replace("T", " ") + " UTC" if len(when) >= 16 else "an unknown time"
    text = f"its supervisor ended at {when}: {end.get('why') or 'no reason given'}"
    if end.get("cut"):
        text += f"; the sandbox's network was cut (kill switch {end['cut']})"
    elif end.get("cut_error"):
        text += f"; its network could not be cut ({end['cut_error']})"
    return "".join(c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}"
                   for c in text)


def orphan_text(name, end=None, cause=None):
    """Why the start NAME is orphaned and what to do: CAUSE (endcause.orphan_cause: what ended its supervisor, when,
    and what keeps it from happening again), else its record END (supervisor_end) in words, else the general reason;
    then stop and resume."""
    shown = "".join(c if c.isprintable() else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}"
                    for c in str(name))
    if isinstance(cause, dict) and cause.get("cause"):
        spec = importlib.util.spec_from_file_location("sandbox_ai_endcause_for_liveness", HERE / "endcause.py")
        endcause = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(endcause)
        said = end_text({**(end or {}), **{key: cause[key] for key in ("cut", "cut_error") if cause.get(key)},
                         "time": None if cause.get("when_is_first_seen") else cause.get("when"),
                         "why": f"{cause.get('words')} - {cause.get('evidence')}"})
        if cause.get("when_is_first_seen"):  # (no record has a time: when it was first seen so, the same every look)
            said = said.replace("at an unknown time", endcause.orphan_when(cause), 1)
        return f"{said}. What to do: {endcause.orphan_help(cause, name)}"
    why = end_text(end) if end else ("its supervisor (the launcher on the host) is gone while its pod still runs; "
                                     "approvals, net allow, workspace add and the kill switch do not reach it")
    return f"{why}. Save your work in it, then: sandbox-ai stop {shown}, then: sandbox-ai resume {shown}"


FULL = LazyRegex(r"database or disk is full|no space left on device|disk quota exceeded", re.I)
HELD = LazyRegex(r"removing container ([0-9a-f]{12,64}) from pod[^\n]*dependency exists", re.I)
HELD_MOST = 8  # containers of one pod removed with what depends on them, at most (stop_pod, launcher.run_pod)


def disk_full(said):
    """Whether SAID (what Podman said) is a full disk: Podman cannot write its state (its database), so nothing it
    runs can be stopped or removed until there is room again."""
    return bool(FULL.search(str(said or "")))


def stop_refused(shown, pod, said):
    """What a stop says that could not end the pod POD of SHOWN (stop_pod's SAID): a full disk first, with the fix
    block the app and the web UI run (said_fix: sandbox-ai gc frees what it can, then the stop runs again) - never a
    podman line to copy that fails the same way (the user, 2026-12-27); else Podman's words."""
    words = "".join(c if c.isprintable() else " " for c in str(said or ""))[-600:]
    if disk_full(said):
        return (f"{shown}: the disk is full - Podman cannot write its state, so its pod {pod} cannot be stopped "
                f"({words}). Free space on the host (sandbox-ai gc --check lists what sandbox-ai can free: logs, "
                "leftovers, images, caches)\nWhat fixes it (copy these lines), then run it again:\n  sandbox-ai gc")
    if no_answer(said):  # (never "it still runs": Podman did not say - a busy store, a hung service)
        return (f"{shown}: Podman did not answer in time, so its pod {pod} could not be stopped and whether it "
                f"is running is not known ({words}). Podman is busy or hangs: try it again in a moment")
    return f"{shown}: its pod {pod} could not be stopped ({words or 'it still runs'})"


# One stop (stop_pod) or removal (remove_pod) of a pod has STOP_DEADLINE seconds in all, every step and its retries
# (more when its wait for the agent's own end is longer): below the app's 150 s and the web page's 180 s for a stop.
# Each step had a timeout of its own, and a step Podman did not answer counted as refused, so the next, harder one
# followed: 410 s for one pod of three containers with Podman busy, twice that at a resume (0.2.90 review).
STOP_DEADLINE = 90
KILL_START_SLACK = 5  # seconds a process may have started apart from its container's StartedAt (kill_process)
PROC = Path("/proc")


class NoAnswer(str):
    """What podman_step returns when Podman did not answer in time: nothing harder than the step it did not answer
    follows (a busy Podman is not taken apart; asked once it answers again)."""


NO_ANSWER = NoAnswer("")


class Deadline:
    """The time one stop or removal of a pod has in all: SECONDS from now."""

    def __init__(self, seconds=STOP_DEADLINE, clock=time.monotonic):
        self.clock, self.seconds = clock, float(seconds)
        self.end = clock() + self.seconds

    def left(self):
        return max(0.0, self.end - self.clock())


def deadline_of(given=None, wait=0):
    """GIVEN (a Deadline, or seconds) as a Deadline; None: STOP_DEADLINE, longer by what WAIT (the agent's own end)
    is over sandbox-ai's own 30 s."""
    if isinstance(given, Deadline):
        return given
    return Deadline(STOP_DEADLINE + max(0.0, float(wait) - 30) if given is None else given)


def no_answer(said):
    """Whether SAID (stop_pod's words) says that Podman did not answer in time."""
    return "Podman did not answer" in str(said or "")


def podman_step(url, args, limit, said, why, deadline=None):
    """`podman ARGS` (WHY: for the log) within LIMIT seconds and what DEADLINE leaves: None when it worked, NO_ANSWER
    when Podman did not answer in time (a command that timed out is asked again, after a pause that grows, while
    DEADLINE leaves time - never a harder step instead), else what Podman said on standard error ("" when it did
    not run); its last line is added to SAID."""
    shown = " ".join(args[:2])  # (its step's name in what is said: never a podman line to copy)
    pause = 1.0
    while True:
        left = limit if deadline is None else min(limit, deadline.left())
        if left < 1:
            said.append(f"Podman did not answer in time ({shown})")
            return NO_ANSWER
        try:
            done = LOG.run("liveness", why, podman(url, *args), runner=RUNNER, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=left, check=False)
        except subprocess.TimeoutExpired:
            if deadline is None or deadline.left() < pause + 2:
                said.append(f"Podman did not answer in time ({shown}"
                            + (f", {deadline.seconds:.0f} s in all)" if deadline is not None else ")"))
                return NO_ANSWER
            LOG.warning("liveness", f"podman {shown} did not answer within {left:.0f} s (Podman busy): asked again in "
                                    f"{pause:g} s")
            time.sleep(pause)
            pause = min(pause * 2, 8.0)
            continue
        except OSError as exc:
            said.append(str(exc))
            return ""
        if done.returncode != 0:
            lines = (done.stderr or "").strip().splitlines()
            said.append(lines[-1] if lines else f"exit status {done.returncode} of {shown}")
            return done.stderr or ""
        return None


def containers_of(pod, url=None, limit=PODMAN_TIMEOUT, label=None):
    """[(id, state, pid, started)] of the containers of POD as Podman lists them (`podman ps -a --filter pod=POD`),
    the infra container among them - with LABEL ("NAME=VALUE") those that carry it instead, in POD or not; STARTED:
    its State.StartedAt (Unix seconds) or None. [] when there is none or Podman does not say within LIMIT seconds."""
    wanted = f"label={label}" if label else f"pod={pod}"
    try:
        done = RUNNER(podman(url, "ps", "-a", "--filter", wanted, "--format", "json"), capture_output=True,
                      text=True, stdin=subprocess.DEVNULL, timeout=max(1.0, limit), check=False)
        listed = json.loads(done.stdout or "null") if done.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired, RecursionError):
        return []
    found = []
    for row in listed if isinstance(listed, list) else []:
        ident = row.get("Id") if isinstance(row, dict) else None
        if isinstance(ident, str) and re.fullmatch(r"[0-9A-Za-z]{1,64}", ident):
            if label and row.get("PodName") == pod:
                continue
            pid, started = row.get("Pid"), row.get("StartedAt")
            found.append((ident, str(row.get("State") or ""), pid if isinstance(pid, int) and pid > 1 else None,
                          started if isinstance(started, (int, float)) and started > 0 else None))
    return found


def process_started(pid, proc=PROC):
    """When the process PID started (Unix seconds: /proc/PID/stat field 22, clock ticks after boot, and the boot time,
    /proc/stat btime), or None."""
    try:
        ticks = int((proc / str(int(pid)) / "stat").read_text().rpartition(")")[2].split()[19])
        boot = next(int(line.split()[1]) for line in (proc / "stat").read_text().splitlines()
                    if line.startswith("btime "))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def in_container_cgroup(pid, ident, proc=PROC):
    """Whether the process PID sits in the cgroup of the container IDENT (its full id: libpod-IDENT, the scope Podman
    makes for it - never libpod-conmon-IDENT, its conmon's); False without cgroup information."""
    if not re.fullmatch(r"[0-9a-f]{64}", str(ident or "")):
        return False
    try:
        text = (proc / str(int(pid)) / "cgroup").read_text()
    except (OSError, ValueError):
        return False
    own = re.compile(rf"(?:^|/)libpod-{ident}(?:\.scope)?(?:/|$)")
    return any(own.search(line.split(":", 2)[-1]) for line in text.splitlines() if line.count(":") >= 2)


def kill_process(pid, ident, started, proc=PROC, environ=None):
    """SIGKILL to the process PID of the container IDENT (started at STARTED, its State.StartedAt) that nothing of
    Podman ended (its conmon gone: a process that ignores Podman's kill, a container stuck "stopping") - only when
    all of it holds: this host's Podman (no CONTAINER_HOST or CONTAINER_CONNECTION in ENVIRON; never on a Mac, whose
    containers run in podman machine's VM), a process this user owns, Podman's container= in its environment, in
    the cgroup of that very container (in_container_cgroup), started within KILL_START_SLACK seconds of it (a PID
    Podman's state names may be another process by now). Through a pidfd where there is one: opened first, then
    the process looked at, then signalled - a PID taken by another process meanwhile is never hit. True when it was
    signalled."""
    environ = os.environ if environ is None else environ
    if sys.platform == "darwin" or environ.get("CONTAINER_HOST") or environ.get("CONTAINER_CONNECTION") or \
            not isinstance(started, (int, float)):
        return False
    handle = None
    try:
        pid = int(pid)
        if hasattr(os, "pidfd_open"):
            handle = os.pidfd_open(pid)
        process = proc / str(pid)
        moment = process_started(pid, proc)
        if process.stat().st_uid != os.getuid() or not any(
                entry.startswith(b"container=") for entry in (process / "environ").read_bytes().split(b"\0")) or \
                not in_container_cgroup(pid, ident, proc) or moment is None or \
                abs(moment - started) > KILL_START_SLACK:
            LOG.warning("liveness", f"the process {pid} Podman names for the container {ident} is not that "
                                    "container's (another cgroup, another start time, another user): not killed")
            return False
        if handle is not None and hasattr(signal, "pidfd_send_signal"):
            signal.pidfd_send_signal(handle, signal.SIGKILL)
        else:
            os.kill(pid, signal.SIGKILL)
    except (OSError, ValueError, OverflowError):
        return False
    finally:
        if handle is not None:
            os.close(handle)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and Path(f"/proc/{pid}").exists():
        try:  # (a child of this process - a test's - is a zombie until it is reaped: ended all the same)
            if Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] == "Z":
                break
        except (OSError, IndexError):
            break
        time.sleep(0.05)
    return True


def remove_pod(pod, url=None, said=None, deadline=None):
    """Remove the pod POD with everything of it, whatever stands in the way: `podman pod rm --force`; a container
    outside it that depends on one of it ("dependency exists": that one with what depends on it, then the pod again);
    then - Podman refused for any other reason: a container stuck "stopping", its conmon gone, a lock it cannot free
    (hotfix 0.2.90, the user's orphaned session that could neither be stopped nor started again) - `pod kill`, the
    containers of its run outside it (its run's label: a service's, never another start's), each of its containers
    alone (`rm --force --time 0`; one whose process still runs: that process ended by its PID, kill_process, then
    removed), and the pod once more. All of it within DEADLINE (deadline_of); a step Podman did not answer in time
    ends it there (nothing harder against a busy Podman). True when the pod is gone (or there was none); what Podman
    said goes into SAID."""
    said = [] if said is None else said
    deadline = deadline_of(deadline)
    why = f"remove the pod {pod}"

    def step(*args):
        return podman_step(url, args, PODMAN_TIMEOUT * 3, said, why, deadline)
    removed = step("pod", "rm", "--force", pod)
    gone = set()
    for _ in range(HELD_MOST):  # (Podman names one held container per `pod rm`: each goes, then the pod again)
        held = HELD.search(removed or "")
        if removed is NO_ANSWER or not held or held.group(1) in gone:
            break
        gone.add(held.group(1))
        LOG.warning("liveness", f"the pod {pod} is held by a container that depends on its container {held.group(1)}"
                                f": removing that container with what depends on it, then the pod")
        if step("rm", "--force", "--depend", held.group(1)) is not None:
            break
        removed = step("pod", "rm", "--force", pod)
    if removed is None or "no such pod" in str(removed).lower():
        return True
    if removed is NO_ANSWER or disk_full(removed):  # (Podman busy, or it cannot write its state: nothing below would go
        return False                                 # either - stop_refused says it)
    LOG.warning("liveness", f"podman pod rm --force {pod} failed ({LOG.tail(removed)}): its containers are ended and "
                            "removed one by one, then the pod")
    if step("pod", "kill", "--signal", "KILL", pod) is NO_ANSWER:
        return False
    run = pod[len("agent-"):] if pod.startswith("agent-") else pod  # (its RUN_LABEL: launcher.pod create)
    for ident, _state, _pid, _started in containers_of(pod, url, deadline.left(), label=f"{RUN_LABEL}={run}"):
        if step("rm", "--force", "--time", "0", ident) is NO_ANSWER:  # (its run's own, outside the pod: a service's)
            return False
    for ident, _state, pid, started in containers_of(pod, url, min(PODMAN_TIMEOUT, deadline.left())):
        tried = step("rm", "--force", "--time", "0", ident)
        if tried is NO_ANSWER:
            return False
        if tried is not None and pid and url is None and kill_process(pid, ident, started):
            LOG.warning("liveness", f"the container {ident} of the pod {pod} did not end: its process {pid} was killed")
            if step("rm", "--force", "--time", "0", ident) is NO_ANSWER:
                return False
    removed = step("pod", "rm", "--force", pod)
    return removed is None or "no such pod" in str(removed).lower()


def stop_pod(pod, url=None, wait=30, deadline=None):
    """End the pod POD of an orphaned run: `podman pod stop --time WAIT` (its supervisor gets SIGTERM and ends the
    agent as at any stop), then the pod removed with all of it (remove_pod: what Podman refuses on the way is taken
    apart) - all of it within DEADLINE (deadline_of: STOP_DEADLINE). (whether no container of it runs now, what
    Podman said on the way: "Podman did not answer ... in time" when it did not, no_answer)."""
    said = []
    deadline = deadline_of(deadline, wait)
    stopped = podman_step(url, ("pod", "stop", "--time", str(int(wait)), pod), wait + PODMAN_TIMEOUT, said,
                          f"end the orphaned pod {pod}", deadline)
    removed = stopped is not NO_ANSWER and remove_pod(pod, url, said, deadline)
    _cache.pop(url or "", None)
    live = None if no_answer(said) and not removed else pod_live(pod, url, fresh=True, limit=deadline.left())
    if live is None and deadline.left() >= 2 and not no_answer(said):  # (Podman's store busy a moment: asked once
        time.sleep(1)                                                     # more before anything is said)
        live = pod_live(pod, url, fresh=True, limit=deadline.left())
    if live is None and not no_answer(said):
        said.append("Podman did not answer whether it still runs in time")
    LOG.info("liveness", f"the orphaned pod {pod} is ended" + ("" if removed else " (the pod itself is left: gc "
                                                                                     "removes it)") if live is False
             else f"the orphaned pod {pod} is not ended ({'it runs' if live else 'Podman does not answer'})"
             + (f": {'; '.join(said)}" if said else ""))
    return live is False, "; ".join(said)


def leftover_pods(in_use=(), url=None):
    """sandbox-ai's own pods (OWN_POD names, or RUN_LABEL/SESSION_LABEL) that nothing runs in any more and that no
    start known here uses (IN_USE: pod names): [(name, status)]; None when Podman does not answer. Only pods in an
    ended state (ENDED_POD_STATES): one being created or running is never a leftover."""
    found = pods(url, fresh=True)
    if found is None:
        return None
    return sorted((name, info["status"]) for name, info in found.items()
                  if (OWN_POD.fullmatch(name) or RUN_LABEL in info["labels"] or SESSION_LABEL in info["labels"])
                  and name not in in_use and not info["live"] and info["status"] in ENDED_POD_STATES)


def unknown_live_pods(in_use=(), url=None):
    """sandbox-ai's own pods that still run a container although no start known here uses them (a run whose launcher
    died and whose directory an older version removed): [name]; None when Podman does not answer."""
    found = pods(url)
    if found is None:
        return None
    return sorted(name for name, info in found.items()
                  if (OWN_POD.fullmatch(name) or RUN_LABEL in info["labels"] or SESSION_LABEL in info["labels"])
                  and name not in in_use and info["live"])


def podman_attempt(room, command, what, timeout=PODMAN_TIMEOUT):
    """COMMAND (a Podman removal) run - through ROOM (statedirs.PodmanRoom: on a full disk room is made once, then
    the rest is not tried) when there is one. None when it was done, else what Podman said."""
    def call():
        try:
            done = LOG.run("liveness", what, command, runner=RUNNER, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return str(exc)[-200:] or "Podman did not answer"
        return None if done.returncode == 0 else (
            (done.stderr or "").strip()[-200:] if isinstance(done.stderr, str) else "") or \
            f"exit status {done.returncode}"
    return call() if room is None else room.attempt(call)


def remove_pods(names, url=None, room=None, stayed=None):
    """`podman pod rm NAME` (without --force) for each of NAMES; the names removed. ROOM: a full disk made room for
    once, then not tried further (podman_attempt); STAYED (a dict) gets {"pod NAME": what Podman said}."""
    removed = []
    for name in names:
        why = podman_attempt(room, podman(url, "pod", "rm", name), f"remove the leftover pod {name}",
                             PODMAN_TIMEOUT * 3)
        if why is None:
            removed.append(name)
        elif stayed is not None:
            stayed[f"pod {name}"] = why
    _cache.pop(url or "", None)
    return removed


# --- a supervisor's own systemd unit (0.2.91) -----------------------------------------------------------------------
#
# Orphaned sessions "by chance" (user, 2026-12-28): a supervisor started with setsid stays in the cgroup - the systemd
# unit - of what started it (the desktop app's, a terminal window's scope, an SSH login's session-N.scope, the web
# service). When that unit ends (the app closed, the window closed, systemd-oomd, a restart of the web service),
# systemd kills every process in it, the supervisor too, while the pod (conmon, in Podman's own scope) runs on. So
# each supervisor runs in a transient scope of its own where a systemd manager answers: a scope, not a service -
# systemd-run --scope runs the command in place (the same PID, a child of the start: reaped and watched as before; its
# environment, working folder and log unchanged), and it is no part of the unit it was started from. It ends only
# when it is stopped itself (systemctl stop/kill of it) or its manager ends (a logout without linger: said at the
# start, endcause.logout_ends_sandboxes). Everywhere else (macOS: launchd; a container; no manager) as before.

SUPERVISOR_UNIT = LazyRegex(r"sandbox-ai-supervisor-[A-Za-z0-9][A-Za-z0-9_.-]{0,80}\.scope")
SCOPE_ENV = "SANDBOX_AI_SUPERVISOR_SCOPE"  # "0": no unit of its own (the tests' default: conftest.py)
UNIT_ENV = "SANDBOX_AI_SUPERVISOR_UNIT"  # the unit the supervisor was started in (endcause.start_facts)
STARTER_ENV = "SANDBOX_AI_STARTER_CGROUP"  # the cgroup of what started it (endcause.start_facts)
SYSTEM_MANAGER = Path("/run/systemd/private")  # the system manager's socket (root's supervisors)
# What systemd-run says when it made no scope (the supervisor never ran): then it is started as before.
SCOPE_REFUSED = LazyRegex(r"^(?:Failed to (?:start transient scope unit|connect to (?:the )?bus|create bus "
                          r"connection|find executable)|Unit \S+ (?:already exists|was already loaded))", re.M)
SCOPE_CHECK_TIMEOUT = 5  # seconds the check whether a scope can be made may take (scope_works)
SCOPE_EXEC_WAIT = 10  # seconds systemd-run may take to run the supervisor in its scope (scope_started)
UNIT_TIMEOUT = 15  # seconds systemctl may take to kill what is left in a unit (kill_unit)
UNIT_RUNNER = subprocess.run
_scope_checked = {}


def host_platform():
    return sys.platform


def supervisor_unit(run):
    """The name of the run RUN's own unit (sandbox-ai-supervisor-RUN.scope), or None for a run id that is not one."""
    if not isinstance(run, str) or not RUN_ID.fullmatch(run):
        return None
    unit = f"sandbox-ai-supervisor-{run}.scope"
    return unit if SUPERVISOR_UNIT.fullmatch(unit) else None


def unit_manager(environ=None, platform=None, uid=None, which=shutil.which, system=SYSTEM_MANAGER):
    """The systemd manager a supervisor's unit is asked of: "user" (your user manager: its socket and its bus in
    XDG_RUNTIME_DIR), "system" (root: the system manager), or None - not Linux (macOS: launchd), no systemd-run, no
    manager's socket (a container without systemd, a login without one), or SANDBOX_AI_SUPERVISOR_SCOPE=0. Only
    looks: whether it answers is scope_works'. (A container that runs systemd - an LXC host - has one: used.)"""
    environ = os.environ if environ is None else environ
    platform = host_platform() if platform is None else platform
    uid = os.geteuid() if uid is None else uid
    if not str(platform).startswith("linux") or environ.get(SCOPE_ENV) == "0" or not which("systemd-run"):
        return None
    if uid == 0:
        return "system" if Path(system).exists() else None
    runtime = environ.get("XDG_RUNTIME_DIR")
    if not runtime or not (Path(runtime) / "systemd" / "private").exists():
        return None
    return "user" if (Path(runtime) / "bus").exists() or environ.get("DBUS_SESSION_BUS_ADDRESS") else None


def manager_flags(manager):
    return ["--user"] if manager == "user" else []


def scope_works(manager, runner=None):
    """Whether MANAGER ("user", "system") makes a scope now: `systemd-run --scope -- true`, asked once per manager
    and process (a manager that does not answer within SCOPE_CHECK_TIMEOUT seconds: no)."""
    if manager not in ("user", "system"):
        return False
    if manager not in _scope_checked:
        try:
            done = LOG.run("liveness", "check that a systemd scope can be made",
                           ["systemd-run", *manager_flags(manager), "--scope", "--quiet", "--collect", "--", "true"],
                           runner=runner or UNIT_RUNNER, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=SCOPE_CHECK_TIMEOUT, check=False)
            _scope_checked[manager] = done.returncode == 0
        except (OSError, subprocess.SubprocessError, ValueError):
            _scope_checked[manager] = False
    return _scope_checked[manager]


def scope_prefix(run, manager, description=None):
    """The command prefix that runs a supervisor of the run RUN in its own scope of MANAGER ("user", "system")."""
    unit = supervisor_unit(run)
    if unit is None or manager not in ("user", "system"):
        raise ValueError(f"no supervisor unit for run {run!r} of manager {manager!r}")
    return ["systemd-run", *manager_flags(manager), "--scope", "--quiet", "--collect", f"--unit={unit}",
            f"--description={description or f'sandbox-ai supervisor of run {run}'}", "--"]


def scope_started(process, argv, log_path, offset, proc=Path("/proc"), wait=SCOPE_EXEC_WAIT, cmdline=None):
    """Whether systemd-run (PROCESS, started with ARGV: its own words, "--", the supervisor's) runs the supervisor in
    its scope: True once that PID's arguments are no longer systemd-run's (it ran the supervisor in place); False when
    systemd-run ended saying it made no scope (SCOPE_REFUSED in LOG_PATH after OFFSET: the supervisor never ran) or
    did not get that far within WAIT seconds (killed, still systemd-run) - then the supervisor is started as before.
    A supervisor that ran and ended at once is True: its start says why."""
    own = [os.fsencode(str(arg)) for arg in argv[1:]]  # (argv[0]: as the system ran it - a script's interpreter)
    read = cmdline or (lambda pid: _cmdline(pid, proc))
    deadline = time.monotonic() + wait
    delay = 0.005
    while True:
        found = read(process.pid)
        found = [arg for arg in found or ()]
        found = found[:-1] if found and found[-1] == b"" else found
        if found and found[-len(own):] != own:  # (empty: in its exec, or ended - a zombie)
            return True
        if process.poll() is not None:
            try:
                with open(log_path, "rb") as stream:
                    stream.seek(offset)
                    said = stream.read(8192).decode(errors="replace")
            except OSError:
                said = ""
            return not SCOPE_REFUSED.search(said)
        if time.monotonic() >= deadline:
            process.kill()
            process.wait()
            return False
        time.sleep(delay)
        delay = min(delay * 2, 0.1)


def _cmdline(pid, proc=Path("/proc")):
    try:
        return (Path(proc) / str(int(pid)) / "cmdline").read_bytes().split(b"\0")
    except (OSError, ValueError, TypeError):
        return None


def kill_unit(unit, manager, run, runner=None):
    """Kill what is left in the run RUN's own unit UNIT of MANAGER (a stop whose supervisor had to be killed: what it
    started in its scope): `systemctl [--user] kill --signal=SIGKILL UNIT` - only when UNIT is that run's own
    (supervisor_unit), never another. True if systemctl did it (False: not its unit, gone, no answer)."""
    if manager not in ("user", "system") or not isinstance(unit, str) or unit != supervisor_unit(run):
        return False
    try:
        done = LOG.run("liveness", f"kill what is left in the unit {unit}",
                       ["systemctl", *manager_flags(manager), "kill", "--signal=SIGKILL", "--", unit],
                       runner=runner or UNIT_RUNNER, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       timeout=UNIT_TIMEOUT, check=False, ok=(0, 1, 5))
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return done.returncode == 0
