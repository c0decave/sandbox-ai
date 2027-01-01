# Part 3 of 3 of sandbox/sessions.py: not a module. sessions.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of sessions.py.


def homepack():
    """homepack.py (a HOME gc --pack packed into an archive), loaded once."""
    loaded = sys.modules.get("sandbox_ai_homepack")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_homepack", HERE / "homepack.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_homepack", loaded)
    return loaded


def unpack_home(name, data):
    """Before a kept HOME is used again (a start, resume, --review-home, --restore-home; the caller holds the start's
    lock): a HOME `sandbox-ai gc --pack` packed is unpacked (said), what an interrupted pack or unpack left is
    tidied. ValueError: it could not be unpacked (the archive stays as it was). The record of what was unpacked,
    else None. Never of your own HOME folder (own_home): sandbox-ai packs and moves the HOMEs it made itself."""
    if not keeps_home(data) or own_home(data):
        return None
    packs, directory = homepack(), session_dir(name)
    shown = launcher().printable(display(name, data))
    try:
        found = packs.packed(directory)
        if found is None:
            packs.tidy(directory)
            if packs.state(directory) == "both":
                print(f"agent-sandbox: warning: {shown} has a HOME and also a packed one beside it "
                      f"({directory / packs.META}); the HOME is used, the packed one is left as it is",
                      file=sys.stderr)
            return None
        print(f"agent-sandbox: unpacking the HOME of {shown} (packed by sandbox-ai gc --pack, "
              f"{launcher().printable(found['archive'])}) ...", file=sys.stderr)
        started = time.monotonic()
        found = packs.unpack(directory)
    except (packs.PackError, OSError) as exc:
        raise ValueError(f"the HOME of {shown} is packed and could not be unpacked: {exc}") from None
    LOG.info("session", f"{display(name, data)}: its packed HOME unpacked ({found.get('entries')} entries, "
                        f"{time.monotonic() - started:.1f} s)")
    return found


def storage():
    """storage.py (transcripts gc --compact-transcripts compressed in place), loaded once."""
    loaded = sys.modules.get("sandbox_ai_storage")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_storage", HERE / "storage.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_storage", loaded)
    return loaded


def continuable(name, data):
    """Before the agent continues its last conversation: where only a compacted transcript is left as the newest of
    a conversation (sandbox-ai gc --compact-transcripts never takes the newest; one removed by hand), it is put back
    as it was (storage.ensure_continuable), said. Never fails the start."""
    try:
        restored = storage().ensure_continuable(session_dir(name) / "home")
    except OSError as exc:
        LOG.info("session", f"{display(name, data)}: its compacted transcripts were not looked at: {exc}")
        return []
    for relative in restored:
        print(f"agent-sandbox: {launcher().printable(display(name, data))}: the newest transcript of its conversation "
              f"was compacted; put back as it was: {launcher().printable(relative)}", file=sys.stderr)
    return restored


def home_review():
    spec = importlib.util.spec_from_file_location("sandbox_home_review_for_sessions", HERE / "home_review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def review_home(name, data):
    """Before a kept HOME starts again: name what changed in its start files since its last start (compared with
    the manifest its launcher recorded then), keep that review for --review-home, and in a terminal let the user
    stop here. Raises ValueError when the user says no. Not for your own HOME folder (own_home): no manifest of it is
    kept in the session's folder."""
    if not keeps_home(data) or own_home(data):
        return None
    unpack_home(name, data)  # (packed by gc --pack: whole again before it is compared and started)
    reviews = home_review()
    review = reviews.compare(session_dir(name) / "home", session_dir(name), with_diffs=True)
    if review is None:
        return None  # started before 0.1.30: no manifest yet (the coming start records one)
    reviews.save_review(session_dir(name), review)
    shown = launcher().printable(display(name, data))
    lines = reviews.notice(review, display(name, data), launcher().printable)
    for line in lines:
        print(f"agent-sandbox: {line}", file=sys.stderr)
    # Not complete (more files than checked) asks too: what was not checked may have changed.
    if (review["changes"] or not review["complete"]) and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            answer = input(f"agent-sandbox: start {shown} anyway? [Y/n] ").strip().lower()
        except EOFError:
            answer = "n"
        if answer in ("n", "no", "nein"):
            raise ValueError(f"{shown} was not started; see the changes with: sandbox-ai resume {shown} "
                             "--review-home")
    return review


def review(name, as_json=False, out=print):
    """What changed in the start files of the HOME of NAME: since its last start (stopped: what the next resume
    will name), or what its latest start found (running or paused)."""
    data = load(name)
    shown = display(name, data)
    if not keeps_home(data) or own_home(data):
        raise ValueError(f"{launcher().printable(shown)} keeps no HOME of its own (" + (
            "its HOME is your own folder" if own_home(data) else "--no-keep") + "): there is nothing to review")
    state = status(name, data)
    if state == "stopped" and homepack().packed(session_dir(name)):
        with session_lock(name):
            unpack_home(name, data)
    reviews = home_review()
    if state == "stopped":
        found = reviews.compare(session_dir(name) / "home", session_dir(name), with_diffs=True)
    else:
        found = reviews.saved_review(session_dir(name))
    if as_json:
        out(json.dumps({"name": shown, "id": name, "state": state, "pending": state == "stopped", "review": found},
                       indent=2))
        return 0
    if state != "stopped":
        out(f"{launcher().printable(shown)} is {state}; what its latest start found:")
    reviews.report(found, shown, launcher().printable, out)
    return 0


def restore_home(name, paths=(), yes=False, as_json=False, out=print, ask=None):
    """sandbox-ai resume NAME --restore-home: put back, in the stopped start's HOME, the text its changed start files
    had at its last start, as its manifest kept it (home_review.restorable: small text files, no keys or tokens;
    links never followed). PATHS: only these. Asked file by file in a terminal (ASK(question) -> answer), or every
    one with YES. Starts nothing."""
    with session_lock(name):
        data = load(name)
        shown = display(name, data)
        printable = launcher().printable
        if not keeps_home(data) or own_home(data):
            raise ValueError(f"{printable(shown)} keeps no HOME of its own (" + (
                "its HOME is your own folder" if own_home(data) else "--no-keep") + "): there is nothing to restore")
        state = status(name, data)
        if state != "stopped" and not as_json and launcher().FIXES.choice_asked(
                f"{printable(shown)} is {state}: stop it now, then restore its HOME"):
            # (asked on a terminal, No first: its agent ends - dead-end round 9, slice 2)
            stop_locked(name, 30)
            data = load(name)
            state = status(name, data)
        if state != "stopped":
            raise ValueError(f"{printable(shown)} is {state}: its agent could write the files again meanwhile; stop it "
                             f"first (sandbox-ai stop {printable(shown)})")
        unpack_home(name, data)
        reviews = home_review()
        home, directory = session_dir(name) / "home", session_dir(name)
        manifest = reviews.load(directory)
        if manifest is None:
            raise ValueError(f"{printable(shown)}: no record of its HOME yet (it is made at every start from version "
                             "0.1.30 on): nothing to restore")
        found = reviews.restorable(reviews.compare(home, directory, with_diffs=True), manifest)
        if paths:
            known = {item["path"] for item in found}
            unknown = [path for path in paths if path not in known]
            if unknown:
                raise ValueError(f"not among the changes of its HOME: {', '.join(printable(p) for p in unknown)} "
                                 f"(see sandbox-ai resume {printable(shown)} --review-home)")
            found = [item for item in found if item["path"] in paths]
        if not yes and any(item["data"] is not None for item in found) and not (
                ask is not None or (sys.stdin.isatty() and sys.stdout.isatty() and not as_json)):
            raise ValueError("--restore-home asks file by file in a terminal; elsewhere add --yes (and --path PATH "
                             "for only some files)")
        ask = ask or (lambda question: input(question))
        folders = {path: entry.get("mode") for path, entry in manifest["files"].items()
                   if isinstance(entry, dict) and entry.get("type") == "dir" and isinstance(entry.get("mode"), int)}
        restored, skipped = [], []
        for item in found:
            path = item["path"]
            if item["data"] is None:
                skipped.append({"path": path, "change": item["change"], "reason": item["why"]})
                continue
            if not yes:
                current = reviews.read_regular(home / path, reviews.TEXT_LIMIT + 1)
                now = current[0].decode("utf-8", "replace") if current else ""
                diff = reviews.differences(now, item["data"].decode("utf-8"), path) or ""
                out(f"== {item['change']} {reviews.shown_path(path, printable)}: back to its text at the last start")
                for line in diff.splitlines()[2:]:
                    out(printable(line))
                try:
                    answer = ask(f"agent-sandbox: put back {reviews.shown_path(path, printable)}? [y/N] ").strip().lower()
                except EOFError:
                    answer = "n"
                if answer not in ("y", "yes", "j", "ja"):
                    skipped.append({"path": path, "change": item["change"], "reason": "not put back (your answer)"})
                    continue
            try:
                reviews.put_back(home, path, item["data"], item["mode"], folders)
            except (OSError, ValueError) as exc:
                reason = (f"a link or no folder on the way: not followed ({exc.strerror})"
                          if isinstance(exc, OSError) and exc.strerror else str(exc))
                skipped.append({"path": path, "change": item["change"], "reason": reason})
                continue
            restored.append(path)
        if restored:
            starts().record(shown, "restore-home", name, current_run(name, data), paths=restored[:50])
        if as_json:
            out(json.dumps({"name": shown, "id": name, "restored": restored, "skipped": skipped}, indent=2))
            return 0
        for path in restored:
            out(f"put back: {reviews.shown_path(path, printable)}")
        for entry in skipped:
            out(f"left as it is: {reviews.shown_path(entry['path'], printable)} ({printable(entry['reason'])})")
        if not found:
            out(f"{printable(shown)}: nothing changed in the watched files of its HOME since its last start")
        return 0


def check_keep_policy(shown):
    """Refuse to bring back a kept HOME when the administrator's policy forbids kept HOMEs (forbid_keep)."""
    policy = launcher().load_policy()
    if policy.get("forbid_keep") is True:
        raise ValueError(f"{shown} has a kept HOME, and the administrator's policy forbids using one (forbid_keep in "
                         f"{launcher().POLICY_FILE}); start anew (its HOME is discarded then), or remove it: "
                         f"sandbox-ai delete {shown} --yes")


def stop(name, timeout=30, by=None, canary=False):
    """Stop the session NAME; BY: what stopped it and why, said at its end (record_stop; default: sandbox-ai stop).
    With BY it is the stop of a restart (resume --restart, mcp attach --restart, agents swap), after which it runs
    on: one a canary paused is the human's answer alone (canary_gate; CANARY: given already). The human's own stop
    (no BY) ends it, which is always allowed."""
    if by is not None:
        canary_gate(name, "stop it and start it again", answered=canary)
    with session_lock(name):
        return stop_locked(name, timeout, by)


STOP_RECORD = "stopped.json"  # in the session's directory: what stopped its current run, and why (record_stop)


def record_stop(name, data, by):
    """Record (STOP_RECORD) that the current run of the session NAME is stopped by BY ("sandbox-ai stop", "sandbox-ai
    mcp attach radare2 web --restart (to start it again with the MCP server radare2)"): its end is said with it - a
    terminal attached to it said only "has ended (exit status 143)" (user report 2026-11-20). Never raises."""
    with contextlib.suppress(OSError, ValueError):
        directory = session_dir(name)
        temporary = directory / f".{STOP_RECORD}.{os.getpid()}"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump({"run": current_run(name, data), "by": launcher().printable(str(by))[:600],
                       "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, stream)
        os.replace(temporary, directory / STOP_RECORD)


def stop_reason(name, data):
    """What stopped the current run of the session NAME (record_stop), else None."""
    try:
        with open(session_dir(name) / STOP_RECORD, "rb") as stream:
            found = json.loads(stream.read(4096))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or found.get("run") != current_run(name, data) or not isinstance(found.get("by"), str):
        return None
    return printable(found["by"])[:600]


SETTLE_LOOK = 5  # seconds each look of podman_settled waits for Podman's answer


def podman_url_of(data):
    return data.get("podman_url") if isinstance(data, dict) and isinstance(data.get("podman_url"), str) else None


def podman_settled(name, data, state, tries=4, sleep=time.sleep):
    """STATE of the session NAME, asked again (up to TRIES times, a second apart, each look SETTLE_LOOK seconds at
    most) while it says "stopped" only because Podman did not answer whether its pod runs (its store locked a moment
    by another podman command): a stop said "is not running" while its orphaned pod ran on (hotfix 0.2.90). Podman
    that gave no answer at all (it hangs, liveness.timed_out) is not asked again: each look waited its whole timeout,
    ~84 s more before anything was said (0.2.90 review)."""
    url = podman_url_of(data)
    while state == "stopped" and tries and lost(name, data) is None and not liveness().timed_out(url):
        tries -= 1
        sleep(1)
        liveness().pods(url, fresh=True, limit=SETTLE_LOOK)  # (status reads this look: kept CACHE_SECONDS)
        state = status(name, data)
    return state


def podman_silent(name, data):
    """The session NAME is "stopped" only because Podman did not answer whether its pod runs: it hung at the last
    look (not asked again: liveness.timed_out), or it still refuses to answer (lost: None)."""
    if data.get("backend") != "podman" or not isinstance(data.get("pod"), str) or ended_run(name, data):
        return False
    return liveness().timed_out(podman_url_of(data)) or lost(name, data) is None


def stop_locked(name, timeout, by=None):
    data = load(name)
    state = podman_settled(name, data, status(name, data))
    shown = launcher().printable(display(name, data))
    if state == "stopped" and podman_silent(name, data):
        # "stopped" only because Podman said nothing of its pod (it hangs, its store stays locked): no "is not
        # running" - its pod may run on (the lead, 2026-12-29)
        pod = launcher().printable(str(data.get("pod")))
        if liveness().disk_full(liveness().refusal(podman_url_of(data))):
            # (a full disk: Podman cannot even list its pods - said as that, with the way on, not "did not answer")
            raise ValueError(f"the disk is full - Podman cannot say whether {shown} runs (its pod {pod}): it was not "
                             "stopped; free space (sandbox-ai gc --check shows what can be freed), then stop it again")
        raise ValueError(f"Podman did not answer whether {shown} runs (its pod {pod}): it was not stopped, and whether it still runs cannot be told; stop it again once Podman "
                         "answers")
    hold_released(name)  # (a relayed move's hold of it ends with its stop: R3-2)
    if state == "stopped":
        print(f"agent-sandbox: session {shown} is not running", file=sys.stderr)
        return 0
    record_stop(name, data, by or f"sandbox-ai stop {display(name, data)}")
    if state == "orphaned":
        return stop_orphaned(name, data, timeout)
    if state == "paused":
        thaw(name, data, ending=True)  # (frozen processes cannot end)
    activity_event(name, "stop")
    starts().record(display(name, data), "stop", name, current_run(name, data))
    # The supervisor forwards SIGTERM and runs the normal cleanup, including
    # pod removal and the Claude credential write-back. State stays on disk.
    # It may end by itself between the look above and the signal: then there is nothing left to stop.
    LOG.info("session", f"{shown}: stop: SIGTERM to its supervisor (PID {data.get('pid')}; it was {state})")
    begun = time.monotonic()
    kill_noted(data["pid"], signal.SIGTERM, f"sandbox-ai stop {display(name, data)}", "its stop")
    with contextlib.suppress(ProcessLookupError):
        os.kill(data["pid"], signal.SIGTERM)
    deadline = time.monotonic() + timeout
    delays = launcher().RUNTIME.poll_delays(0.01, 0.2)  # (ended in a moment: noticed in a moment)
    while alive(name, data) and time.monotonic() < deadline:
        time.sleep(next(delays))
    if alive(name, data):
        LOG.warning("session", f"{shown}: its supervisor did not end within {timeout} s of SIGTERM: killed, its pod "
                               "removed here")
        kill_noted(data["pid"], signal.SIGKILL, f"sandbox-ai stop {display(name, data)}",
                   f"its supervisor did not end within {timeout} s of SIGTERM")
        with contextlib.suppress(ProcessLookupError):
            os.kill(data["pid"], signal.SIGKILL)
        if liveness().kill_unit(data.get("unit"), data.get("unit_manager"), current_run(name, data)):
            LOG.info("session", f"{shown}: what was left in its unit {data['unit']} was killed too")
        print(f"agent-sandbox: session {shown}: its supervisor did not end within {timeout} s: killed; its end "
              "(login write-back, memory, summaries) did not run", file=sys.stderr)
        time.sleep(0.5)
        refused = None
        try:
            clear_stale_pod(name, data, earlier=False)  # only this session's own, labelled pod
        except (ValueError, subprocess.CalledProcessError) as exc:
            LOG.warning("session", f"{shown}: its pod could not be removed", exc)
            refused = exc
        liveness()._cache.clear()
        if lost(name, data) is True:
            # Its pod runs on without the supervisor just killed: it said "stopped" and left it orphaned, with no
            # word of why (hotfix 0.2.90). Why is kept, and the pod is ended as an orphaned one's is - only one this
            # session's directory labelled (a pod of its name that is another's - another state directory's - is
            # never stopped here: said, and left).
            pod = data.get("pod")
            url = data.get("podman_url") if isinstance(data.get("podman_url"), str) else None
            labels = ((liveness().pods(url, fresh=True) or {}).get(pod) or {}).get("labels") or {}
            owner = str((session_dir(name) / "tmux").resolve())
            own = foreground(data) or labels.get(launcher().SESSION_LABEL) == owner
            liveness().record_supervisor_end(
                session_dir(name), f"sandbox-ai stop killed its supervisor (PID {data.get('pid')}) after it did not "
                f"end within {timeout} s of SIGTERM, and its pod was not removed"
                + (f" ({launcher().printable(str(refused))[:300]})" if refused else "")
                + ("" if own else " - the Podman pod of its name is not labelled this session's: left running"),
                "stop", run=current_run(name, data), pod=pod)
            if own:
                return stop_orphaned(name, data, timeout, recorded=True)
            print(f"agent-sandbox: error: session {shown}: its supervisor was killed, but the Podman pod {pod} of its "
                  "name is not labelled this session's (another state directory's): it was not stopped"
                  + (f" ({launcher().printable(str(refused))[:300]})" if refused else ""), file=sys.stderr)
            return 1
        if refused is not None:
            print(f"agent-sandbox: {refused}", file=sys.stderr)
        else:  # (a pod that stays: its agent may run on, and uses its servers)
            starts().end_unused_servers(current_run(name, data))  # (killed: its cleanup did not end its servers)
    LOG.info("session", f"{shown}: stopped after {time.monotonic() - begun:.1f} s")
    print(f"agent-sandbox: session {shown} stopped; state kept in {session_dir(name)}", file=sys.stderr)
    return 0


def stop_orphaned(name, data, timeout=30, recorded=False):
    """End the session NAME whose supervisor is gone while its Podman pod runs on: stop the pod (its supervisor in
    the sandbox gets SIGTERM and ends the agent, as at any stop; after TIMEOUT seconds Podman kills it), remove it,
    record the end (exit.json, history) so that resume works, and remove the run directory left behind. Only the
    pod this session's directory labelled (a session's) or recorded (a task's) is touched. RECORDED: the stop is in
    its history and timeline already (stop_locked's, whose SIGKILL left the pod)."""
    shown = launcher().printable(display(name, data))
    pod, run = data["pod"], current_run(name, data)
    url = parsed(data).podman_url
    found = liveness().pods(url, fresh=True)
    for _ in range(4):  # (its store locked a moment by another podman command: asked again, a second apart -
        if found is not None or liveness().timed_out(url):  # never one that hangs: podman_settled)
            break
        time.sleep(1)
        found = liveness().pods(url, fresh=True, limit=SETTLE_LOOK)
    LOG.info("session", f"{shown}: stop of an orphaned session (its pod {pod})")
    if found is None:
        raise ValueError(f"Podman does not answer: {shown} cannot be stopped now (its pod is {pod})")
    labels = (found.get(pod) or {}).get("labels") or {}
    owner = str((session_dir(name) / "tmux").resolve())
    if pod in found and not foreground(data) and labels.get(launcher().SESSION_LABEL) != owner:
        print(f"agent-sandbox: warning: the Podman pod {pod} does not carry {shown}'s label (another state directory's, "
              "or an older version's); stopping it as you asked", file=sys.stderr)
    if not recorded:
        activity_event(name, "stop")
        starts().record(display(name, data), "stop", name, run)
    print(f"agent-sandbox: {shown} runs without its supervisor; stopping its pod {pod} (up to {timeout:g} s)",
          file=sys.stderr)
    stopped, said = liveness().stop_pod(pod, url, timeout)
    if not stopped:
        raise ValueError(liveness().stop_refused(shown, pod, said))
    try:
        starts().write_exit(name, run, None)
    except OSError as exc:  # (a full disk: its pod is stopped - the rest of its end goes on, said once)
        print(f"agent-sandbox: warning: {shown}'s end could not be recorded (exit.json: "
              f"{exc.strerror or exc}){' - the disk is full' if exc.errno in (28, 122) else ''}; the stop goes on",
              file=sys.stderr)
    starts().record(display(name, data), "exit", name, run, status=None)
    liveness().kill_unit(data.get("unit"), data.get("unit_manager"), run)  # (what its gone supervisor left in it)
    launcher().FIXES.canary_keep(session_dir(name))  # (its end is no answer to a canary: the mark stays)
    (session_dir(name) / "paused").unlink(missing_ok=True)
    left = launcher().runs_dir() / run  # its launcher's run directory, if a killed launcher left it
    if left.is_dir() and not left.is_symlink():
        # What its run released for the run, kept with the session first: its resume offers it again (R2-1).
        with contextlib.suppress(Exception):  # noqa: BLE001 - the stop goes on whatever this does
            keep_module().remember_left(left)
        liveness().discard(left)
    starts().end_unused_servers(run)  # (its launcher is gone: its cleanup did not end its servers)
    print(f"agent-sandbox: session {shown} stopped; state kept in {session_dir(name)}"
          + (f"; continue it with: sandbox-ai resume {shown}" if keeps_home(data) else ""), file=sys.stderr)
    return 0


def machine_of(data):
    """The fix (fixes.py) that makes Podman answer for the session DATA when its machine is not running (a Mac after
    a reboot: launcher.machine_fix), else None."""
    try:
        return launcher().machine_fix(SimpleNamespace(podman_url=data.get("podman_url")))
    except Exception as exc:  # noqa: BLE001 - not told: the refusal as it was
        LOG.debug("session", "whether Podman's machine runs was not told", exc)
        return None


def transfer_running(name):
    """Whether a copy, move or duplicate of the session NAME runs now (transfer_guard.busy)."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - not told: not busy
        return bool(session_state().module("transfer_guard").busy(session_dir(name)))
    return False


def hold_released(name):
    """The stop or resume of the session NAME: a relayed move's hold of it (export --hold) is over - its relay ended
    it, or the human did (transfer_guard.release). Never raises."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - never in the way of the stop or resume
        session_state().module("transfer_guard").release(root(), name)


def transfer_refused(name, data, done):
    """A resume or start of the session NAME (DONE: "resumed", "started") while another process copies, moves or
    duplicates it (transfer_guard.holder): refused - its state is being read, and a move would leave it running here
    and at its target (copy/move review round 3, R3-1). On a terminal that transfer's cancel is offered (No first): it
    ends through its clean-up, then this goes on."""
    guard = session_state().module("transfer_guard")
    other = guard.holder(session_dir(name), theirs=True)
    if other is None:
        return
    shown = launcher().printable(display(name, data))
    what = launcher().printable(str(other.get("what") or "copy or move"))[:80]
    pid = other.get("pid") if isinstance(other.get("pid"), int) and other.get("pid") > 1 else None
    if pid and launcher().FIXES.choice_asked(f"a {what} of {shown} runs (pid {pid}): cancel it, then go on"):
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGTERM)  # (its clean-up gives back what it holds: the pause, the partial files)
        deadline = time.monotonic() + 120
        while guard.holder(session_dir(name), theirs=True) is not None and time.monotonic() < deadline:
            time.sleep(0.2)
        if guard.holder(session_dir(name), theirs=True) is None:
            return
    raise ValueError(f"a {what} of {shown} runs" + (f" (pid {pid})" if pid else "") + f": it is not {done} while its "
                     "state is being read - wait for it to end, or cancel it" + (f" (kill {pid})" if pid else ""))


def delete(name, yes=False, artex_data=None, ask=None, stopped_only=False):
    """Remove the stopped session NAME with its HOME (YES: confirmed). ARTEX's data of it (its findings: the
    session's ARTEX volume) goes only when the human says so: ARTEX_DATA "delete" or "keep" (--artex-data), else
    asked on a terminal (ASK(text) -> answer, for tests), else kept - and said, with how to remove it later.
    STOPPED_ONLY (gc's removals of what it listed as stopped): one that runs, is paused or orphaned now is left as it
    is (ValueError) - never stopped first, as YES alone does with an orphaned one."""
    if artex_data not in (None, "keep", "delete"):
        raise ValueError(f"--artex-data is keep or delete: {artex_data!r}")
    with session_lock(name):
        return delete_locked(name, yes, artex_data, ask, stopped_only)


def delete_locked(name, yes, artex_data=None, ask=None, stopped_only=False):
    data = load(name)
    shown = launcher().printable(display(name, data))
    state = podman_settled(name, data, status(name, data))
    if stopped_only and state != "stopped":
        # (listed "stopped" while Podman did not answer - its store locked by a start beside it -, orphaned now: its
        # pod runs on - gc stopped it and deleted its HOME; review 092 sessions r1)
        raise ValueError(f"{shown} is {state} now: left as it is (only a stopped one is removed here)")
    if state == "orphaned":
        if yes or launcher().FIXES.step_asked(f"{shown} runs on without its supervisor: stop it",
                                              ["sandbox-ai", "stop", shown]):
            stop_orphaned(name, data)  # (--yes: deleting it was confirmed; its pod ended here, under this lock - 0.2.90)
            data = load(name)
            state = status(name, data)
    elif state != "stopped" and launcher().FIXES.choice_asked(f"{shown} is {state}: stop it now, then delete it"):
        # (asked on a terminal, No first: its agent ends - dead-end round R03)
        stop_locked(name, 30)
        data = load(name)
        state = status(name, data)
        yes = True  # (the question named the delete)
    if state != "stopped":
        raise ValueError(f"Stop session {shown} before deleting it")
    found = lost(name, data)
    machine = machine_of(data) if found is None else None
    if machine is not None and launcher().FIXES.step_offered(
            f"Podman does not answer: {machine['missing']}; start it", machine["commands"][0]) == 0:
        found = lost(name, data)  # (a Mac after a reboot: its machine started, asked once - dead-end round R03)
    if found is None:  # "stopped" only because Podman did not say: its pod may still use this HOME
        raise ValueError(f"Podman does not answer: whether {shown} still runs in its pod cannot be told, so it is "
                         "not deleted; try again once Podman answers (or stop it first)"
                         + (f"; {machine['missing']}: {launcher().FIXES.command_text(machine['commands'][0])}"
                            if machine is not None else ""))
    if transfer_running(name):
        raise ValueError(f"A copy, move or duplicate of {shown} runs and reads its HOME: wait for it (or cancel it) "
                         "before deleting it")
    try:
        # Strict for a session that may be Podman's (only those have services; an imported one names no backend
        # yet): an empty answer when Podman does not answer would be taken for "no ARTEX data" - its findings.
        artex = [entry["volume"] for entry in artex_volumes_of(name, strict=data.get("backend") in (None, "podman"))]
    except ValueError as exc:
        raise ValueError(f"Podman did not answer ({exc}): whether {shown} has ARTEX's data (its findings) cannot be "
                         "told, so it is not deleted; try again once Podman answers") from None
    removes = (f"Deleting removes {session_dir(name)}"
               + (f", but not its HOME: that is your own folder ({launcher().printable(own_home(data))})"
                  if own_home(data) else " including its HOME"))
    # (on a terminal asked once, No first - not only "repeat with --yes": dead-end round R03)
    if not yes and not launcher().FIXES.choice_asked(f"{removes}. Delete {shown} now"):
        raise ValueError(removes + "; repeat with --yes"
                         + (f" (ARTEX's data, its findings in the Podman volume {', '.join(artex)}, is kept unless "
                            "you add --artex-data delete)" if artex else ""))
    decision = artex_data
    if artex and decision is None:
        decision = ask_artex_data(shown, artex, ask)
    kept = artex if decision != "delete" else []
    if kept:  # (recorded before anything goes: a new session never gets its key, whatever happens next)
        keep_artex_record(name, display(name, data), kept, shown)
    home = home_dir(name, data)
    remove_session_dir(name)
    if not own_home(data):
        forget_canaries(home)  # (your own folder stays as it is, its canaries' record with it)
    forget_own_memory(data)
    failed = forget_service_volumes(name, keep=kept, delete=artex if decision == "delete" else ())
    left = [volume for volume in artex if volume in failed]
    if left:  # (not removed: kept, recorded and said - never silently left without a record)
        keep_artex_record(name, display(name, data), left, shown)
    for volume in kept + left:
        print(f"agent-sandbox: kept ARTEX's data of {shown} (its findings): the Podman volume {volume}; back it "
              f"up: podman volume export {volume} --output artex-data.tar; remove it: sandbox-ai artex data "
              f"delete {volume} (all kept: sandbox-ai artex data list)", file=sys.stderr)
    starts().end_unused_servers()  # (the servers that were started for it and that nobody else uses)
    starts().record(display(name, data), "delete", name)
    print(f"agent-sandbox: session {shown} deleted", file=sys.stderr)
    return 0


_services_source = None  # the launcher's services.py (load_services_module) when the launcher loaded this module


def services_module():
    if _services_source is not None:
        return _services_source()
    spec = importlib.util.spec_from_file_location("sandbox_services_for_sessions", HERE / "services.py")
    services = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(services)
    return services


def artex_volumes_of(key, strict=False):
    """[{"volume", "key", "state", "owner"}] of the ARTEX data volumes of the start KEY of this sandbox-ai state ([]
    without Podman). When Podman does not answer: [] - or, STRICT, a ValueError that says so."""
    if not shutil.which("podman"):
        return []
    try:
        services = services_module()
        return services.artex_volumes(key, state=services.state_id(root()), strict=strict)
    except Exception as exc:  # noqa: BLE001 - none to ask about, unless it must be known
        if strict:
            raise ValueError(str(exc) or type(exc).__name__) from None
        return []


def artex_volume_session(entry):
    """The session.json of the session whose ARTEX data the volume ENTRY (artex_volumes) is - its key's, made by
    it (OWNER_LABEL: not one an earlier session of that key left) -, else None."""
    try:
        directory = session_dir(entry["key"])
        if not (directory / "session.json").exists():
            return None
        data = load(entry["key"])
    except (OSError, ValueError, KeyError):
        return None
    owner = data.get("volume_id") if isinstance(data.get("volume_id"), str) else None
    return data if entry.get("owner") == owner else None


ARTEX_EMPTY = ("podman run --rm --network none --user 0 -v {volume}:/v --entrypoint find "
               "localhost/sandbox-ai-artex:latest /v -mindepth 1 -delete")  # (artex.IMAGE: find of its Debian)


def artex_left_behind(key, target, host=None, move=False):
    """What a copy or move of the session KEY to HOST (as TARGET), or its duplicate TARGET here (HOST None), says
    about ARTEX's data (its findings, a Podman volume of this machine): it does not go along - the volume holds a
    live PostgreSQL and can be large; carried by hand, with the commands named: ARTEX's own backup, or the volume -
    imported only into an emptied one (`podman volume import` adds to what is there: two PostgreSQL clusters' files
    mixed; review round 4 of 0.2.84). [] without ARTEX's data."""
    printable = launcher().printable
    lines = []
    for volume in [entry["volume"] for entry in artex_volumes_of(key)]:
        there = f" on {printable(host)}" if host else ""
        lines.append(f"ARTEX's data of {printable(display(key, load(key)))} (its findings) is not copied: it stays "
                     f"here in the Podman volume {volume}"
                     + (" until you delete the session here (its delete asks)" if move else "")
                     + f"; {printable(target)}{there} has ARTEX's data of its own. To take it along: ARTEX's own "
                     f"backup (its console's System, Settings, Backup and migration: download it here, restore it in "
                     f"{printable(target)}'s), or the volume: podman volume export {volume} --output artex-data.tar"
                     + (f", copy the file to {printable(host)}" if host else "")
                     + f"; stop {printable(target)}{there} after its first start with ARTEX, empty its volume (an "
                     f"import adds to what is there): {ARTEX_EMPTY.format(volume='VOLUME')}, then: podman volume "
                     f"import VOLUME artex-data.tar (VOLUME: sandbox-ai artex data list"
                     + (f" on {printable(host)})" if host else ")"))
    return lines


def artex_not_exported(key):
    """What `session export` of the session KEY says about ARTEX's data (its findings, a Podman volume of this
    machine): not in the archive, where it stays, how to take it along (review round 4 of 0.2.84). [] without it."""
    printable = launcher().printable
    return [f"ARTEX's data of {printable(display(key, load(key)))} (its findings) is not in the archive: it stays here "
            f"in the Podman volume {volume}. To take it along: podman volume export {volume} --output "
            f"artex-data.tar, or ARTEX's own backup (its console; docs/ARTEX.md, \"Getting its findings out\")"
            for volume in [entry["volume"] for entry in artex_volumes_of(key)]]


def ask_artex_data(shown, volumes, ask=None):
    """keep or delete ARTEX's data VOLUMES of the session SHOWN that is deleted: asked on a terminal (ASK: for
    tests), kept without one - the safe answer (its findings)."""
    if ask is None:
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            return "keep"

        def ask(text):
            print(text, end="", file=sys.stderr, flush=True)
            return sys.stdin.readline()
    listed = ", ".join(volumes)
    text = (f"ARTEX's data of {shown} (its findings, database and skills) is in the Podman volume {listed}; back it "
            f"up first with: podman volume export {volumes[0]} --output artex-data.tar\n"
            "Delete ARTEX's data too? [y/N] ")
    try:
        answer = ask(text)
    except (EOFError, KeyboardInterrupt, OSError):
        return "keep"
    return "delete" if str(answer or "").strip().lower() in ("y", "yes", "j", "ja") else "keep"


def artex_kept_path():
    """Beside the sessions' folder: {volume: {"key", "name", "deleted"}} of ARTEX's data kept after its session was
    deleted (sandbox-ai artex data list names their sessions; new_key never gives a new session such a key, so that
    no new session takes over an old one's findings)."""
    return root().parent / "artex-kept.json"


def artex_kept():
    try:
        found = json.loads(artex_kept_path().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return {volume: entry for volume, entry in found.items() if isinstance(entry, dict)} \
        if isinstance(found, dict) else {}


def artex_kept_lock():
    """The lock of a read-modify-write of artex-kept.json (filelock.py): deletes and `artex data delete` that run at
    the same time (the CLI, the app, the web interface, gc) never lose each other's record."""
    loaded = sys.modules.get("sandbox_ai_filelock")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_filelock", HERE / "filelock.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_filelock", loaded)
    return loaded.locked(artex_kept_path())


def write_artex_kept(found):
    path = artex_kept_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(found, indent=2) + "\n")
        os.replace(temporary, path)
    except OSError:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def keep_artex_record(key, name, volumes, shown=None):
    """VOLUMES (ARTEX's data of the deleted session KEY, called NAME) recorded as kept; a record that cannot be
    written is said (an error: sandbox-ai artex data list still shows the volume, new_key still avoids its key while
    Podman answers). Whether it was written."""
    try:
        with artex_kept_lock():
            found = artex_kept()
            found.update({volume: {"key": key, "name": name, "deleted": now()} for volume in volumes})
            write_artex_kept(found)
        return True
    except (OSError, ValueError) as exc:
        print(f"agent-sandbox: error: the record of ARTEX's data kept of {shown or name} ({', '.join(volumes)}) was "
              f"not written: {getattr(exc, 'strerror', None) or exc} ({artex_kept_path()})", file=sys.stderr)
        return False


def forget_artex_record(volumes):
    """VOLUMES removed from the record of ARTEX's data kept; ValueError when it cannot be written."""
    try:
        with artex_kept_lock():
            found = artex_kept()
            if any(volume in found for volume in volumes):
                write_artex_kept({volume: entry for volume, entry in found.items() if volume not in volumes})
    except OSError as exc:
        raise ValueError(f"the record of ARTEX's data kept ({artex_kept_path()}) was not written: "
                         f"{exc.strerror or exc}") from None


def forget_service_volumes(key, keep=(), delete=()):
    """The data a start's services kept (--service ...,keep=yes: Podman volumes labelled with its key and of this
    sandbox-ai state) goes with it - but the volumes named in KEEP, and never ARTEX's data unless DELETE names it
    (the human said so). Each one not removed is said (an error: Podman's words). The names of those not removed."""
    if not shutil.which("podman"):
        return [*delete]
    failed = []
    try:
        services = services_module()
        removed = services.forget_volumes(key, keep=tuple(keep), delete=tuple(delete),
                                          state=services.state_id(root()), failed=failed)
    except Exception as exc:  # noqa: BLE001 - the start is deleted in any case; a volume left is gc's or yours
        print(f"agent-sandbox: error: its data volumes were not removed ({exc}): sandbox-ai gc removes those of a "
              "--service later; ARTEX's data: sandbox-ai artex data list", file=sys.stderr)
        return [*delete]
    for volume in removed:
        print(f"agent-sandbox: removed the data volume {volume} of its services", file=sys.stderr)
    full = [volume for volume, said in failed if services.DISK_FULL.search(said or "")]
    if full:  # (said once, first: every one fails the same way, the rest was not tried)
        print(f"agent-sandbox: error: the disk is full - Podman cannot write its state: {len(full)} data volume(s) "
              "of its services not removed (sandbox-ai gc removes them once there is room; sandbox-ai gc --check "
              "shows what can be freed)", file=sys.stderr)
    for volume, said in failed:
        if volume not in full:
            print(f"agent-sandbox: error: the data volume {volume} was not removed: {said}", file=sys.stderr)
    return [volume for volume, _ in failed]


def forget_own_memory(data):
    """The agent memory a duplicate of its own (session.json "memory_scope": it works in its original's folder, its memory
    is kept beside the project's) goes with the session; the project's memory stays."""
    scope, workspace = data.get("memory_scope"), data.get("workspace")
    if not (isinstance(scope, str) and isinstance(workspace, str) and os.path.isabs(workspace)):
        return
    try:
        spec = importlib.util.spec_from_file_location("sandbox_kits_for_sessions", HERE / "kits.py")
        kits = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kits)
        folder = kits.memory_store(workspace, data.get("agent") or "claude", scope).parent
        if folder.parent == kits.state_root() / "memory" and not folder.is_symlink():
            shutil.rmtree(folder, onerror=make_writable_and_retry)
    except (OSError, ImportError, AttributeError, ValueError):
        pass  # nothing kept, or no such memory in this version


def forget_canaries(home):
    """The record of a kept HOME's canary files (canary.py keeps it outside the HOME) goes with the HOME."""
    try:
        spec = importlib.util.spec_from_file_location("sandbox_canary_for_sessions", HERE / "canary.py")
        canary = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(canary)
        canary.home_state(home).unlink(missing_ok=True)
    except (OSError, ImportError, AttributeError):
        pass  # nothing recorded, or no canaries in this version


def running_for(directory, proc=None, runner=subprocess.run):
    """The PIDs of the processes whose command line names DIRECTORY's tmux folder (a session's supervisor and what
    it started name it: --tmux-socket-dir), read from /proc, or from ps where there is none (macOS)."""
    wanted, found = os.fsencode(str(Path(directory) / "tmux")), []
    proc = PROC if proc is None else proc
    if proc.is_dir():
        for entry in proc.iterdir():
            if entry.name.isdigit() and int(entry.name) != os.getpid():
                with contextlib.suppress(OSError):
                    if wanted in (entry / "cmdline").read_bytes():
                        found.append(int(entry.name))
        return sorted(found)
    with contextlib.suppress(OSError, subprocess.SubprocessError, ValueError):
        listed = runner(["ps", "-axww", "-o", "pid=,args="], capture_output=True, check=False, timeout=30).stdout
        found = [int(line.split(None, 1)[0]) for line in listed.splitlines()
                 if wanted in line and line.split(None, 1)[0].isdigit() and int(line.split(None, 1)[0]) != os.getpid()]
    return sorted(found)


def kill_noted(pid, sig, who, why, group=False):
    """A kill sandbox-ai sends, kept in kills.jsonl (lifesigns.record_kill: `sandbox-ai why` says it of a supervisor
    that ended so); never in its way."""
    with contextlib.suppress(Exception):  # noqa: BLE001 - a kill's record never holds it up
        launcher().load_lifesigns_module().record_kill(pid, sig, who, why, group)


def end_processes(pids, wait=10.0, who="sandbox-ai delete --damaged"):
    """End the processes PIDS: SIGTERM, and SIGKILL for those still there after WAIT seconds."""
    for pid in pids:
        kill_noted(pid, signal.SIGTERM, who, "a damaged start's process, ended to delete it")
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + wait
    left = list(pids)
    while left and time.monotonic() < deadline:
        time.sleep(0.1)
        left = [pid for pid in left if still_there(pid)]
    for pid in left:
        kill_noted(pid, signal.SIGKILL, who, f"still there {wait:.0f} s after SIGTERM")
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, signal.SIGKILL)


def still_there(pid):
    """PID still runs (not ended, not only a zombie where /proc tells; macOS: os.kill's word)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    with contextlib.suppress(OSError, IndexError):
        return (PROC / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    return True


def delete_damaged(name, yes=False, proc=None):
    """`sandbox-ai delete NAME --damaged [--yes]`: the directory of the session NAME whose session.json cannot be
    read (starts lists it as damaged), removed with what is in it - its HOME too (YES: confirmed). Never a link, and
    never while a process still names its tmux folder (its supervisor may run on: end that first). The one command
    for it on every host (the app ran `rm -r` in a terminal there)."""
    directory = session_dir(name)
    shown = launcher().printable(str(name))
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"{shown}: {launcher().printable(str(directory))} is no directory of a start")
    running = running_for(directory, proc)
    if running and launcher().FIXES.choice_asked(
            f"{shown} is damaged, but a process still runs for it (PID {', '.join(map(str, running[:5]))}): end it now"):
        # (asked on a terminal, No first; SIGTERM, then what is left after 10 s SIGKILL - dead-end round R03)
        end_processes(running)
        running = running_for(directory, proc)
    if running:
        raise ValueError(f"{shown} is damaged, but a process still runs for it (PID "
                         f"{', '.join(map(str, running[:5]))}): end it first (kill PID), then delete it")
    removes = (f"Deleting removes {launcher().printable(str(directory))} including its HOME (its session.json "
               "cannot be read: nothing of it is kept)")
    if not yes and not launcher().FIXES.choice_asked(f"{removes}. Delete it now"):  # (dead-end round R03)
        raise ValueError(removes + "; repeat with --yes")
    remove_session_dir(name)
    print(f"agent-sandbox: the damaged start {shown} was deleted ({launcher().printable(str(directory))})",
          file=sys.stderr)
    return 0


def remove_session_dir(name):
    """The directory of the session NAME removed with what is in it (read-only folders made writable); a tree deeper
    than Python's recursion limit - the agent can leave one in its HOME - is removed without recursion."""
    try:
        shutil.rmtree(session_dir(name), onerror=make_writable_and_retry)
    except RecursionError:
        homepack().rmtree_deep(session_dir(name))


def make_writable_and_retry(function, path, _):
    """rmtree helper: the agent may have left read-only directories (e.g. Go's module cache)."""
    parent = os.path.dirname(path)
    for target in (parent, path):
        try:
            if not os.path.islink(target):
                os.chmod(target, 0o700)
        except OSError:
            pass
    function(path)


def listing():
    """Every session as a dict: name, agent, backend, status, workspace, created and started (its last start, or
    None) - a damaged one (its session.json not read) with "?" and "-"."""
    result = []
    if root().is_dir():
        for directory in sorted(root().iterdir()):
            # Its record read once for prune's look and the row (it was read twice: 100 sessions, 200 reads a look).
            try:
                data, failed = json.loads((directory / "session.json").read_text()), None
            except (OSError, ValueError, RecursionError) as exc:
                data, failed = None, exc
            try:
                if failed is None and prune(directory.name, data=data):
                    continue
            except ValueError:
                pass  # not a session's id: shown as damaged below if it holds a session.json
            try:
                if failed is not None:
                    raise failed
                started = data.get("started")
                result.append({"name": display(directory.name, data), "agent": data["agent"],
                               "backend": data["backend"], "status": status(directory.name, data),
                               "workspace": data["workspace"], "created": data["created"],
                               "started": started if isinstance(started, str) else None})
            except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
                if (directory / "session.json").exists():
                    LOG.changed(("session damaged", directory.name), True, "session",
                                f"{directory.name}: listed as damaged: its session.json is not read", "WARNING")
                    LOG.debug("session", f"{directory.name}: why", exc)
                    result.append({"name": directory.name, "agent": "?", "backend": "?", "status": "damaged",
                                   "workspace": "-", "created": "-", "started": None})
    return result


def rows():
    """[name, agent, backend, status, workspace, created] of every session (listing(); the app reads these)."""
    return [[entry["name"], entry["agent"], entry["backend"], entry["status"], entry["workspace"], entry["created"]]
            for entry in listing()]


SESSION_ORDER = {"running": 0, "paused": 1, "orphaned": 1, "stopped": 2, "damaged": 3}


def list_sessions(out=print, trunc=True):
    """`sandbox-ai session list`: a table as `docker ps` lays one out - running sessions first, the newest first;
    STARTED and CREATED as how long ago, the workspace with ~ for your HOME, cut to the terminal's width from the
    left (TRUNC False: whole, wrapped); the status coloured on a terminal only."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_textout_for_sessions", HERE / "textout.py")
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    found = sorted(listing(), key=lambda e: (SESSION_ORDER.get(str(e["status"]).split()[0] if e["status"] else "", 9),
                                             -(t.utc_seconds(e["started"] or e["created"]) or 0), str(e["name"])))
    # The workspace last: it is the longest. The status in the colour of its state word (textout.STATES: the same
    # word looks the same in every command's table - before: a map of this table's own).
    # A terminal too narrow for every column: BACKEND, then CREATED left out (sandbox-ai list's way, fit_columns); the
    # workspace keeps ~/ and its last folder (path_shortened, as sandbox-ai list cuts it) - it was cut from the left
    # ("…ess-the-awesome-way") and its row ran past 80 columns (cli review R5).
    headers, rows = ["NAME", "AGENT", "STATUS", "STARTED", "CREATED", "BACKEND", "WORKSPACE"], [
        [printable(e["name"]), printable(str(e["agent"])),
         t.style(e["status"], t.STATE_KIND.get(e["status"].split()[0] if e["status"] else "", "muted")),
         t.ago(e["started"]), t.ago(e["created"]), printable(str(e["backend"] or "-")),  # (an imported one: none yet)
         printable(t.home_short(str(e["workspace"])))] for e in found]
    if trunc and rows:
        headers, rows = t.fit_columns(headers, rows, [5, 4])
    t.table(headers, rows, out, indent=0, truncate="middle" if trunc else None,
            empty="No sessions. Start one with: sandbox-ai AGENT --session NAME (sandbox-ai list shows every start)")
    return 0


# -- a session to another host: its configuration copied there, started again --

_hosts = None


def hosts():
    """hosts.py (sandbox-ai hosts: SSH to the other machines)."""
    global _hosts
    if _hosts is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_hosts_for_sessions", HERE / "hosts.py")
        with LOADING:
            if _hosts is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _hosts = loaded
    return _hosts


def other_host(host):
    """HOST as `session copy|move NAME HOST` takes it: a host of sandbox-ai hosts, never this machine (hosts.run takes
    "local" for it: the session would be imported on itself - a move would stop the original after it - and the
    state a copy leaves out, logins and caches, would be lost by --replace). ValueError otherwise."""
    if host in (None, "", hosts().LOCAL):
        raise ValueError("HOST is another host of sandbox-ai hosts (sandbox-ai hosts list), not this machine: a "
                         "second session here is: sandbox-ai session duplicate NAME NEW")
    return host


def parse_maps(maps):
    """[(local prefix, remote prefix)] of --map LOCAL=REMOTE (absolute paths), the longest prefix first."""
    pairs = []
    for value in maps:
        local, equals, remote = str(value).partition("=")
        if not equals or not local.startswith("/") or not remote.startswith("/"):
            raise ValueError(f"--map takes LOCAL=REMOTE, both absolute paths: {launcher().printable(value)}")
        pairs.append((local.rstrip("/") or "/", remote.rstrip("/") or "/"))
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


def mapped(path, maps):
    for local, remote in maps:
        if path == local or path.startswith(local.rstrip("/") + "/"):
            return remote + path[len(local):] if local != "/" else remote.rstrip("/") + path
    return path


def path_getters():
    """{option: VALUE -> the host path in it} of the options whose value names a folder or file of this machine: the
    launcher's PATH_OPTIONS (--workspace's list of folders is split: value_paths), -w, --workspace-name NAME=DIR and
    a preset's folder (--preset-value KEY=/PATH), an MCP server's (--mcp-mount), the browser's profile folder
    (--browser-profile DIR; fresh and session are none). (--workspace-ro is a switch: it names
    no folder.)"""
    getters = dict(launcher().PATH_OPTIONS)
    getters.update({"-w": str, "--workspace-name": lambda v: v.partition("=")[2],
                    "--preset-value": lambda v: v.partition("=")[2] if v.partition("=")[2].startswith("/") else "",
                    "--mcp-mount": mcp_mount_host,
                    "--browser-profile": lambda v: "" if v in ("", "fresh", "session") else v})
    return getters


def mcp_mount_host(value):
    """The host folder of --mcp-mount NAME:TARGET=HOST[:ro|rw]; "" for a word (default, exchange, empty, workspace, or
    @word: no folder of this machine)."""
    host = value.partition("=")[2]
    host = host[:-3] if host.endswith((":ro", ":rw")) else host
    return "" if host.lstrip("@") in ("default", "exchange", "empty", "workspace") else host


WORKSPACE_LISTS = ("--workspace", "-w")  # DIR[,DIR...]


def value_paths(name, value, getters):
    """The host paths in VALUE of option NAME: every folder of a --workspace list, else the one its getter finds."""
    if name in WORKSPACE_LISTS:
        return [part for part in value.split(",") if part]
    try:
        part = getters[name](value)
    except (TypeError, ValueError, IndexError):
        return []
    return [str(part)] if part else []


def mapped_value(name, value, maps, getters):
    """VALUE of option NAME with each host path in it moved by MAPS (the rest of the value as it is)."""
    if name in WORKSPACE_LISTS:
        return ",".join(mapped(part, maps) if part else part for part in value.split(","))
    paths = value_paths(name, value, getters)
    if not paths:
        return value
    part = paths[0]
    if name == "--mcp-mount":  # NAME:TARGET=HOST[:ro|rw]: only what follows the first "="
        head, equals, tail = value.partition("=")
        return head + equals + mapped(part, maps) + tail[len(part):]
    if value.startswith(part):
        return mapped(part, maps) + value[len(part):]
    if value.endswith(part):
        return value[:len(value) - len(part)] + mapped(part, maps)
    return value.replace(part, mapped(part, maps), 1)


def option_values(options, getters):
    """[(index of the value in OPTIONS, option, value, attached)] of the options of GETTERS: VALUE is the next word
    (ATTACHED False) or what follows OPTION= (True)."""
    found, pending = [], None
    for index, value in enumerate(map(str, options)):
        if pending is not None:
            found.append((index, pending, value, False))
            pending = None
        elif value in getters:
            pending = value
        elif "=" in value and value.split("=", 1)[0] in getters:
            name, inner = value.split("=", 1)
            found.append((index, name, inner, True))
    return found


def map_options(options, maps):
    """OPTIONS with every host path of their path options (path_getters: each folder of a --workspace list too)
    moved by MAPS."""
    getters = path_getters()
    result = [str(value) for value in options]
    for index, name, value, attached in option_values(result, getters):
        moved = mapped_value(name, value, maps, getters)
        result[index] = f"{name}={moved}" if attached else moved
    return result


def option_paths(options):
    """The absolute host paths the launcher OPTIONS name (path_getters: each folder of a --workspace list), in their
    order, each once: what a copy to another host may need moved (--map)."""
    getters, found = path_getters(), []
    for _, name, value, _ in option_values(options, getters):
        for part in value_paths(name, value, getters):
            part = part.rstrip("/") or part
            if part.startswith("/") and "\n" not in part and part not in found:
                found.append(part)
    return found


def plan_json(name, maps=()):
    """`session plan NAME --json`: what a copy of NAME to another host would start with ({"agent", "options",
    "agent_args", "paths", "rules", "problems"}) - for the app and the web, which never change directory in their own
    process to read it. A copy sends its rulesets along (receive_rules): a --rules file of this machine is in "rules",
    not in "paths" (nothing to place there), and the project's own ruleset is no problem (class review round 2,
    R2A-1); OPTIONS stay as saved (a host reads them for a session of its own: remote_session)."""
    agent, options, agent_args, _ = transfer_plan(name, maps)
    problems = transfer_plan(name, maps, lambda rules: "-")[3]  # (read and checked as a copy does; nothing is sent)
    rules = [value for flag, value in option_pairs(options, "--rules") if not value.startswith("builtin:")]
    # (its folders as this machine has them and this user's HOME: what a relayed copy asks the target about -
    # transfer_folders.py)
    folders = session_state().module("transfer_folders")
    here = sys.modules.get(__name__) or SimpleNamespace(**globals())
    return {"agent": agent, "options": options, "agent_args": agent_args,
            "paths": option_paths(drop_option(options, "--rules")), "rules": rules,
            "problems": [str(p) for p in problems],
            "folders": folders.named(here, load(name), transfer_plan(name)[1]),
            "homes": folders.homes(),
            "origin": session_state().module("transfer_places").origin_of(resolve(name), load(name)),
            "approvals": session_state().plan_approvals(name),
            # (what goes along beside: the project's MCP servers - their export documents, which a relay's target is
            # asked about - and its ruleset; transfer_mcp.py)
            **along_of(here, name),
            # (the schedules of its workspace: a relayed copy adds them at the target - transfer_schedules.py)
            "schedules": session_state().module("transfer_schedules").of_workspace(load(name).get("workspace")),
            # (ARTEX's data, its findings: a relay sends it along with `artex data send` - artex_carry.py)
            "artex": bool(artex_volumes_of(resolve(name)))}


def along_of(here, name):
    """{"along": [lines], "mcp": {server: export document}, "project": its label} of session NAME's plan."""
    tm = session_state().module("transfer_mcp")
    found = tm.of_session(here, resolve(name))
    return {"along": tm.notes(found), "mcp": found["documents"], "project": found["project"]}


def option_pairs(options, flag):
    """[(FLAG, value)] of each FLAG VALUE and FLAG=VALUE in OPTIONS (canonical launcher options), in their order."""
    found, index = [], 0
    while index < len(options):
        name, equals, value = str(options[index]).partition("=")
        if name == flag:
            if not equals:
                value = str(options[index + 1]) if index + 1 < len(options) else ""
                index += 1
            found.append((flag, value))
        index += 1
    return found


def transfer_plan(name, maps=(), send_rules=None):
    """(agent, options, agent arguments, problems) a copy of session NAME starts with on another host: its saved
    options with what its trusted project file added (the copy passes --no-config: the other host's file of that
    folder, if any, is not read - exactly this configuration starts), host paths moved by MAPS, and the agent's own
    options of its first start (not a task or prompt: that is not run again). PROBLEMS: what cannot go along.
    SEND_RULES(rules): the path the project's own ruleset was kept at on the other host (receive_rules: sent over
    SSH), given there as --rules; without it (an export), that ruleset is a problem."""
    data = load(name)
    l = launcher()
    argv = [data["agent"], *run_options(data)]
    problems, document = [], None
    try:
        with in_directory(data["cwd"]):
            a = l.parse_args(argv)
            _, document = l.load_project_config(a)
            if document:
                argv = l.merge_config(argv, a, document)
    except (OSError, ValueError, SystemExit) as exc:
        problems.append(f"the session's configuration cannot be read here: {exc}")
    # The project's own MCP servers its start names go along (transfer_mcp.py: registered there, or carried in an
    # archive and registered by its import) - only one that cannot be carried at all is a problem (user 2026-12-28:
    # "DAS ist doch KEIN Grund warum nicht verschoben werden kann").
    if isinstance(document, dict) and document.get("mcp_servers"):
        problems += session_state().module("transfer_mcp").of_session(
            sys.modules.get(__name__) or SimpleNamespace(**globals()), name)["problems"]
    sent = []
    if isinstance(document, dict) and document.get("rules") and send_rules is not None and not problems:
        # (sent only to a copy that can go: nothing is sent for one that is refused anyway; an archive carries it -
        # transfer_mcp.packed - and its import keeps it)
        try:
            sent = ["--rules", send_rules(document["rules"])]
        except ValueError as exc:
            problems.append(f"the project's own ruleset (.sandbox-ai.json \"rules\") could not be copied there: {exc}")
    options, agent_args = split_argv(argv)
    options = [value for value in l.canonical_options(options) if value not in ("--no-config",)]
    # A HOME folder of yours (--state-dir) is this machine's and is not copied (as no session's HOME is): the copy
    # keeps a HOME of its own there.
    options = drop_option(options, "--state-dir")
    if send_rules is not None and not problems:
        options = sent_rule_files(options, send_rules, problems, data.get("cwd") or "/")
    return data["agent"], map_options(options, parse_maps(maps)) + sent, leading_options(data["agent"],
                                                                                  data.get("agent_args") or []), problems


def sent_rule_files(options, send_rules, problems, cwd):
    """OPTIONS with each --rules FILE of this machine sent along by SEND_RULES (receive_rules: its path there in its
    place): a Board start's ruleset is such a file (--no-config, --rules ~/.config/sandbox-ai/app/rules/HASH.json) -
    this machine's path went to the other host as it was, and no host has it (review 2026-12-21). One that cannot be
    read or is no ruleset is a problem (PROBLEMS); builtin: rulesets are every host's own."""
    l, kept, index = launcher(), [], 0
    while index < len(options):
        token = options[index]
        flag, equals, value = token.partition("=")
        if flag != "--rules":
            kept.append(token)
            index += 1
            continue
        if not equals:
            value = options[index + 1] if index + 1 < len(options) else ""
            index += 1
        index += 1
        if value.startswith("builtin:"):
            kept += ["--rules", value]
            continue
        path = os.path.join(cwd, os.path.expanduser(value))
        try:
            l.read_ruleset(path, value)  # (checked as the launcher reads it: a regular file, a valid ruleset)
            with open(path, encoding="utf-8") as stream:
                document = json.loads(stream.read(l.CONFIG_LIMIT + 1))
            kept += ["--rules", send_rules(document)]
        except (OSError, ValueError, RecursionError) as exc:
            problems.append(f"its ruleset {l.printable(value)} cannot go along: {l.printable(str(exc))}")
            kept += ["--rules", value]
    return kept


def receive_rules(host, rules, run, out=print):
    """The path on HOST of the ruleset RULES, sent over SSH (`sandbox-ai rules receive --json` there, the ruleset on
    standard input; RUN: hosts.run's form): kept there as a file of that user's, for --rules (user report 2026-11-29:
    the project's ruleset held only on this machine). ValueError with the reason (an older sandbox-ai there)."""
    text = json.dumps(rules, indent=2, sort_keys=True) + "\n"
    status, stdout, stderr = run(host, ["rules", "receive", "--json"], input=text, timeout=60)
    if hosts().too_old_there(host, status, stdout, stderr) and hosts().update_offered(
            host, f"{launcher().printable(host)}: its sandbox-ai is too old for the project's ruleset (sandbox-ai rules "
                  "receive, 0.2.53)", again="send the ruleset"):
        status, stdout, stderr = run(host, ["rules", "receive", "--json"], input=text, timeout=60)  # (r8 C8-4)
    try:
        path = json.loads(stdout).get("path") if status == 0 else None
    except (ValueError, RecursionError, AttributeError):
        path = None
    if not isinstance(path, str) or not path.startswith("/"):
        said = (stderr or stdout or "").strip()
        if hosts().too_old_there(host, status, stdout, stderr):  # (its version, never the words alone: B2)
            raise hosts().too_old_error(host, f"the sandbox-ai on {launcher().printable(host)} is too old for it "
                                            f"(sandbox-ai rules receive, 0.2.53): update it (sandbox-ai hosts update "
                                            f"{launcher().printable(host)})")
        raise ValueError(launcher().printable(said[-300:]) or f"exit status {status}")
    out(f"sandbox-ai session copy: the project's ruleset was copied to {launcher().printable(host)} "
        f"({launcher().printable(path)}): the copy gets it as --rules")
    return path


ABSENT = ()  # remote_session: the host said it has no session of that name


def remote_session(host, name, run):
    """The saved options of session NAME on HOST (`sandbox-ai session plan NAME --json` there); ABSENT when the
    host says it has none of that name; None when that could not be told (SSH failed, an older sandbox-ai there has
    no `session plan`, an answer that cannot be read) - then a session of that name may well be there."""
    status, stdout, stderr = run(host, ["session", "plan", name, "--json"], timeout=60)
    if status != 0:
        return ABSENT if "No session named" in (stderr or "") + (stdout or "") else None
    try:
        plan = json.loads(stdout)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(plan, dict) or not isinstance(plan.get("options"), list):
        return None
    return [str(value) for value in plan["options"]]


def uses_host_login(agent, options):
    """A start with OPTIONS gets the login of the host it runs on (the launcher's auth_mode auto or copy): not with
    --no-auth, --auth-file, --local-config, --llm ... (those bring their own, or need none)."""
    l = launcher()
    try:
        a = l.parse_args([agent, *options])
        return l.auth_mode(a) in ("auto", "copy") and not a.local_config
    except (SystemExit, ValueError, OSError, KeyError, AttributeError):
        return False


def login_warning(host, agent, run):
    """What `sandbox-ai login --status` on HOST says of AGENT's login when it is missing or expired there (the
    sandboxes of HOST get its own login: logins are not copied), as a warning with the way to log in there; else
    None (logged in, or not known: an older sandbox-ai there, SSH failed)."""
    status, stdout, _ = run(host, ["login", "--status", "--json"], timeout=60)
    if status != 0:
        return None
    try:  # (its JSON: the table of every login is no line per agent any more - login_overview.py)
        found = json.loads(stdout).get("agents", {}).get(agent, {}).get("problem")
        problem = {"missing": "no", "expired": "an expired"}.get(found)
    except (ValueError, RecursionError, AttributeError):  # (an answer in lines: an older sandbox-ai's)
        line = next((line for line in (stdout or "").splitlines() if line.split()[:1] == [agent]), "")
        problem = "no" if "no login" in line else "an expired" if "expired" in line else None
    if problem is None:
        return None
    shown = launcher().printable(host)
    return (f"{shown} has {problem} {launcher().printable(agent)} login for its sandboxes (logins are not copied): log "
            f"in there once, in a terminal: sandbox-ai hosts run {shown} login {launcher().printable(agent)} (kept for "
            "all its sandboxes); else the agent asks for a login in the session")


def check_warnings(stderr):
    """The launcher's own warnings in what the dry run on the other host said (the start goes on with them)."""
    return [launcher().printable(line.split("warning:", 1)[1].strip())
            for line in (stderr or "").splitlines() if "warning:" in line][:12]


def copy_to_host(name, host, new_name=None, maps=(), move=False, start=True, run=None, out=print, replace=False,
                 progress=None, fix=False, plan_folders=False, place_ask=None):
    """Session NAME to HOST (a host of sandbox-ai hosts): its configuration checked there (a dry run with exactly
    those options), then started there as a session of its own (NEW_NAME, else the same name); MOVE stops this
    one afterwards (its HOME stays here until it is deleted). A session of that name there already would be resumed
    with its own options instead: refused, unless REPLACE (it is deleted there first, its HOME there too). A start
    there that fails leaves no session there (a new try starts afresh, with the folders as mapped then). Logins and
    the session's HOME are not copied: the other host uses its own (sandbox-ai login there). PROGRESS:
    transfer_progress.Progress (checking, starting, done). The exit status."""
    progress = progress or session_state().module("transfer_progress").Progress("none")
    progress.steps = ["checking", "starting"] if start else ["checking"]
    status = 1
    guard = session_state().module("transfer_guard")
    try:  # (one transfer of a session at a time: never beside a copy or move with its state - R3-10)
        with guard.transfer_lock(session_dir(name), f"{'move' if move else 'copy'} to {launcher().printable(host)} "
                                 "(its configuration)") if not plan_folders else contextlib.nullcontext():
            status = copy_to_host_steps(name, host, new_name, maps, move, start, run, out, replace, progress, fix,
                                        plan_folders, place_ask)
    finally:
        progress.finish(status == 0)
    return status


def secrets_lacking(host, options, run, source=None):
    """[(secret, what names it, whether this machine keeps it)] of the secrets OPTIONS name that HOST keeps none of
    (hosts.missing_secrets over RUN: names only). Empty when nothing can be read: the launcher there has the last
    word. SOURCE: the host the session is on (a relay) - "keeps it" is then that host's, not this machine's."""
    try:
        here = None
        if source:
            store = session_state().module("secret_store")
            here = store.remote_names(type("Hosts", (), {"run": staticmethod(run)}), source)
        return hosts().missing_secrets(host, list(options), here=here, via=run)
    except Exception as exc:  # noqa: BLE001 - not answered: the check there says what is missing
        LOG.debug("session", f"session copy: the secrets of the start were not looked at on {host}: "
                             f"{launcher().printable(exc)}")
        return []


def secrets_there(out, command, host, lacking, move, fix=False, source=None):
    """The secrets LACKING (secrets_lacking) on HOST before a copy or move goes on: offered (hosts.secret_fixes - one
    this machine keeps is sent after a yes of its own, one nobody keeps is typed and kept there), then looked at
    again. True when the host keeps them all now; else it is said as before (say_lacking), with what brings each."""
    h = hosts()
    try:
        h.fix_there(host, f"sandbox-ai session {command}: {launcher().printable(host)} keeps no secret this start "
                    "names", h.secret_fixes(host, lacking, **({"source": source} if source else {})), fix=fix,
                    again=f"{command} it again", flag=None)
    except ValueError as exc:
        if launcher().FIXES.on_terminal():  # (asked and declined, or a fix failed: its words)
            out(str(exc))
            return False
        if fix:  # (done without asking and it failed: why - a locked store, no primary password there - comes first)
            out(str(exc))
        say_lacking(out, command, launcher().printable(host), lacking, move, source)
        return False
    return True


def lacking_there(out, command, host, start, run, fix=False, dry_run=None):
    """After HOST refused the dry run of START (the agent, its options): what it lacks there (hosts.there_plan: that
    host's own fix plan), asked about once and made THERE (hosts.fix_there). True: made - the check runs again.
    False: the host named nothing sandbox-ai can make (its refusal is said by the caller). ValueError: declined, or
    no terminal and no --fix - the commands, each for this machine (sandbox-ai hosts run HOST -- ...). DRY_RUN: the
    standard output of the refused dry run there, where the caller ran it (else it is run)."""
    h = hosts()
    fixes, mode = h.there_plan(host, start, via=run, dry_run=dry_run)
    if not fixes:
        return False
    there = launcher().printable(host)
    return bool(h.fix_there(host, f"sandbox-ai session {command}: {there} lacks what this start needs; nothing was "
                            f"{'moved' if command == 'move' else 'copied'}", fixes, mode=mode, fix=fix,
                            again=f"{command} it again"))


def say_lacking(out, command, there, lacking, move, source=None):
    """What a copy or move says of the secrets LACKING (secrets_lacking) on the host THERE: each one with what brings
    it, then that nothing was started there. SOURCE: the host that keeps them (a relay), not this machine."""
    keeper = launcher().printable(source) if source else "this machine"
    for secret, what, kept in lacking:
        out(f"sandbox-ai session {command}: {there} keeps no secret {secret} ({what}); " + (
            f"{keeper} does: sandbox-ai secrets send {secret} {there}" + (f" --from {keeper}" if source else "")
            if kept else f"neither does {keeper}: sandbox-ai hosts run {there} -- secrets set {secret}"))
    out(f"sandbox-ai session {command}: nothing was started on {there}" + ("; nothing was stopped here" if move else "")
        + f" - bring the secrets there, then {command} again")


def copy_to_host_steps(name, host, new_name, maps, move, start, run, out, replace, progress, fix=False,
                       plan_folders=False, place_ask=None):
    other_host(host)
    run = run or hosts().run_reached  # (the connection's fix offered on the way: audit r4, Q5)
    printable = launcher().printable
    shown = printable(display(name, load(name)))
    target = new_name or display(name, load(name))
    there = printable(host)
    if not re.fullmatch(launcher().SESSION_NAME, str(target)):
        raise ValueError(f"not a session name: {printable(target)}")
    here = sys.modules.get(__name__) or SimpleNamespace(**globals())
    # (--config-only starts a run of its own there from its settings: one a canary paused is said, and asked about
    # before that start - transfer_canary.fresh; live round 7, H4)
    marked = session_state().module("transfer_canary").fresh(here, name, start)
    if marked is not None:
        out(f"sandbox-ai session copy: {session_state().module('transfer_canary').note(shown, marked)}")
    progress.phase("checking", f"checking it on {there}")
    # Where its folders go there (transfer_folders.py): one that cannot lie at its path there gets a place below that
    # user's HOME, asked once - nothing of them is sent with --config-only: a workspace that is nowhere there is made.
    cannot = transfer_plan(name, maps, lambda rules: "-")[3]  # (what cannot go along: said before the host is asked)
    for problem in cannot:
        out(f"sandbox-ai session copy: {problem}")
    if cannot:
        return 1
    arranged = session_state().folders_there(here, name, load(name), host, list(maps), False, run,
                                             "move" if move else "copy", there, out, place_ask, plan_folders,
                                             can_send=False)
    if isinstance(arranged, int):
        return arranged
    maps = arranged[0]
    agent, options, agent_args, problems = transfer_plan(name, maps, lambda rules: receive_rules(host, rules, run,
                                                                                              out))
    if problems:
        for problem in problems:
            out(f"sandbox-ai session copy: {problem}")
        return 1
    # The secrets its options name that the host keeps none of (an --llm server's key, --secret-env, ...): said with
    # what brings each one, before anything is checked or started there (review 2026-12-21 R1-2).
    # (a locked store there is opened first: a secret brought there goes into it)
    if not session_state().module("transfer_parts").store_open(
            type("Sessions", (), {"hosts": staticmethod(hosts), "launcher": staticmethod(launcher)}), host, options,
            run, out, "move" if move else "copy", move=move):
        return 1
    lacking = secrets_lacking(host, options, run)
    if lacking and not secrets_there(out, "move" if move else "copy", host, lacking, move, fix):
        return 1
    # (its kits go along too: a start there that names one would be refused, or get an empty kit of that name)
    session_state().module("transfer_parts").send_kits(hosts().LOCAL, host, options, run, out,
                                                       "move" if move else "copy", printable,
                                                       offer=hosts().update_offered,
                                                       older=hosts().too_old_there)
    # (the project's own MCP servers: registered there before its check - a check alone plans them: transfer_mcp)
    along = session_state().module("transfer_mcp").carry(here, name, host, maps, run, out, "move" if move else "copy",
                                                         move, fix, check=not start)
    if along is None:
        return 1
    options = along.options(options)
    existing = remote_session(host, target, run)
    there_already = isinstance(existing, list)
    if existing is None:
        out(f"sandbox-ai session copy: warning: whether {there} has a session {printable(target)} already could not "
            "be told (an older sandbox-ai there, or SSH failed); one there would be resumed with its own options, and "
            "it is never deleted by this copy")
    if there_already and not replace and not launcher().FIXES.choice_asked(
            f"{there} has a session {printable(target)} already (its own saved options): replace it - deleted there "
            "first, its HOME there too"):  # (asked on a terminal, No first - dead-end round 9, slice 2)
        out(f"sandbox-ai session copy: {there} has a session {printable(target)} already; a start of that name would "
            f"resume it with its own saved options ({printable(shlex.join(existing)) or 'none'}), not these. Choose "
            "another name there (--as NAME), or replace it (--replace: it is deleted there first, its HOME there too)")
        return 1
    replace = replace or there_already
    check = [agent, "--dry-run", "--no-config", *options]
    status, stdout, stderr = run(host, check, timeout=180)
    # (LISTED: what it lacks there was listed and asked about - its login among them: not asked about again)
    listed = status not in (0, 124, 127, 255) and lacking_there(out, "move" if move else "copy", host,
                                                                [agent, "--no-config", *options], run, fix,
                                                                dry_run=stdout or "")
    if listed:
        status, stdout, stderr = run(host, check, timeout=180)  # (what it lacked is there now: checked again)
    if status in (124, 127, 255):  # (hosts.run: SSH failed, no ssh, no answer - nothing was checked there)
        what, hint = session_state().module("transfer_parts").unreached(
            hosts(), there, status, stderr, "did not answer the check within 180 s")
        out(f"sandbox-ai session copy: {what}: nothing was copied")
        for line in (stderr or stdout or "").strip().splitlines()[-6:]:
            out(f"  {printable(line)}")
        out(f"  {hint}")
        return 1
    if status != 0:
        out(f"sandbox-ai session copy: {shown} cannot start on {there} as it is:")
        for line in (stderr or stdout or "").strip().splitlines()[-12:]:
            # (the host's own commands, written as this machine types them: audit r4, Q13)
            out(f"  {session_state().module('transfer_parts').for_here(printable(line), there)}")
        out("  (folders of this machine that lie elsewhere there: --map LOCAL=REMOTE)")
        return 1
    login = login_warning(host, agent, run) if uses_host_login(agent, options) else None
    if login and not listed and launcher().FIXES.next_offered(
            f"log {printable(agent)} in on {there} (kept for all its sandboxes)",
            ["sandbox-ai", "hosts", "run", host, "--", "login", agent]) == 0:
        login = None  # (logged in there right here, on this terminal - dead-end round 9, slice 2)
    for warning in ([login] if login else []) + check_warnings(stderr):
        out(f"sandbox-ai session copy: warning: {session_state().module('transfer_parts').for_here(warning, there)}")
    if not start:
        out(f"sandbox-ai session copy: {shown} can start on {there} (checked, not started)"
            + (f"; its session {printable(target)} there is replaced (--replace)" if there_already else ""))
        return 0
    if replace and existing is not ABSENT:
        status, stdout, stderr = run(host, ["session", "delete", target, "--yes"], timeout=120)
        if status != 0 and re.search(r"Stop session .* before deleting it", (stderr or "") + (stdout or "")):
            # It runs there: stopped there after one question (--replace deletes it anyway), then deleted.
            h = hosts()
            h.fix_there(host, f"sandbox-ai session copy: the session {printable(target)} on {there} runs: it is "
                        "stopped before it is replaced", [launcher().FIXES.fix(
                            "host", target, f"on {there}: the session {printable(target)} still runs",
                            "stop it there", [["sandbox-ai", "hosts", "run", host, "--", "stop", target]],
                            duration="seconds")], fix=fix, again="copy it again")
            status, stdout, stderr = run(host, ["session", "delete", target, "--yes"], timeout=120)
        if status != 0 and not (existing is None and "No session named" in (stderr or "") + (stdout or "")):
            out(f"sandbox-ai session copy: the session {printable(target)} on {there} could not be replaced "
                f"(exit {status}; a running one is stopped first: sandbox-ai hosts run {there} stop "
                f"{printable(target)}):")
            for line in (stderr or stdout or "").strip().splitlines()[-6:]:
                out(f"  {printable(line)}")
            return 1
        out(f"sandbox-ai session copy: the session {printable(target)} on {there} was deleted (--replace)")
    command = [agent, "--session", target, "--no-config", *options, *(["--", *agent_args] if agent_args else [])]
    progress.phase("starting", f"starting it on {there}")
    status, stdout, stderr = run(host, command, timeout=900)
    if status != 0:
        out(f"sandbox-ai session copy: the start on {there} failed (exit {status}):")
        for line in (stderr or stdout or "").strip().splitlines()[-12:]:  # (its commands, typed here: C4)
            out(f"  {session_state().module('transfer_parts').for_here(printable(line), there)}")
        # Only a session this copy made: the host said before that it had none of that name (one it could not say
        # anything about may be an older session of its own, which a delete would take with its HOME).
        if status not in (124, 255) and (existing is ABSENT or replace):
            # What an older sandbox-ai there kept of a start that failed: removed, so that the next try starts
            # afresh with its options (one that ran, or runs, is refused by delete and stays).
            removed, _, _ = run(host, ["session", "delete", target, "--yes"], timeout=120)
            if removed == 0:
                out(f"sandbox-ai session copy: the half-made session {printable(target)} on {there} was removed; "
                    "a new try starts afresh")
        return status or 1
    out(f"sandbox-ai session copy: {shown} runs on {launcher().printable(host)} as {launcher().printable(target)} "
        f"(attach: sandbox-ai hosts run {launcher().printable(host)} -- session attach {launcher().printable(target)})")
    for line in artex_left_behind(name, target, host, move):
        out(f"sandbox-ai session copy: warning: {line}")
    # (the schedules of its workspace: added there, paused here by a move - transfer_schedules.py)
    workspace = load(name).get("workspace")
    timed = session_state().module("transfer_schedules")
    timed.carry(here, timed.of_workspace(workspace), hosts().LOCAL, host, maps, move, run, out,
                "move" if move else "copy", "here", there, fix, ask=place_ask, workspaces=[workspace])
    if move:
        try:
            stop(name)
        except (ValueError, OSError) as exc:  # (it runs there: said, with what stops it here - copy review R2)
            out(f"sandbox-ai session move: {shown} runs on {there} as {printable(target)}, but it could not be stopped "
                f"here ({printable(exc)[:300]}): " + launcher().FIXES.command_text(session_state().module(
                    "transfer_finish").finish_words(here, display(name, load(name)), host, target, True)))
            return 1
        out(f"sandbox-ai session copy: {shown} stopped here; its HOME stays until: sandbox-ai session delete {shown}")
    session_state().module("transfer_parts").attach_offered(here, host, target, there)
    return 0


class LauncherVersion(argparse._VersionAction):
    """-V/--version: sandbox-ai's version, from the launcher, which is loaded only when it is asked for (a listing
    loads none)."""

    @property
    def version(self):
        return f"sandbox-ai {launcher().__version__}"

    @version.setter
    def version(self, value):
        pass


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


def session_inspect():
    """session_inspect.py (session memory, files, export), loaded once."""
    loaded = sys.modules.get("sandbox_ai_session_inspect")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_inspect", HERE / "session_inspect.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_session_inspect", loaded)
    return loaded


def session_parts():
    """session_parts.py (what a running start's sandbox has now, part by part), loaded once."""
    loaded = sys.modules.get("sandbox_ai_session_parts")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_parts", HERE / "session_parts.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_session_parts", loaded)
    return loaded


def session_state():
    """session_state.py (a session's state exported, imported, duplicated, copied or moved), loaded once."""
    loaded = sys.modules.get("sandbox_ai_session_state")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_state", HERE / "session_state.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_session_state", loaded)
    return loaded


def session_new():
    """session_new.py (a new sandbox, or a preset, from a session's settings), loaded once."""
    loaded = sys.modules.get("sandbox_ai_session_new")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_session_new", HERE / "session_new.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_session_new", loaded)
    return loaded


# The subcommands of `session` whose parsers this file makes alone: one of them asked for, the others are not made
# (copy, move and those of session_state, session_inspect, session_parts and session_new - their modules, tarfile and
# gzip loaded for them: `session status NAME --json`, which the app asks of a host, 51 -> 40 ms, 23 -> 18 MiB;
# performance round 0.2.92 cli p2). A subcommand is chosen by its exact name: the others never change how it reads.
PLAIN_COMMANDS = ("list", "attach", "pause", "resume", "stop", "delete", "status", "plan", "options")


def cli_parser(argv=()):
    """The parser of `sandbox-ai session`: every subcommand's, or - ARGV's first word one of PLAIN_COMMANDS - those
    of this file alone (the same parse of ARGV)."""
    plain = bool(argv) and argv[0] in PLAIN_COMMANDS
    p = argparse.ArgumentParser(prog="sandbox-ai session", formatter_class=help_style,
                                description="Manage named sandbox sessions (the older form of sandbox-ai list, attach, "
                                            "pause, resume, stop and delete), copy, move or duplicate one with its "
                                            "state (to another host, or here), export it into an archive and import "
                                            "one, make a new sandbox or a preset of yours from a session's "
                                            "settings, and read a start's agent memory and session files. "
                                            "Start one with: sandbox-ai AGENT --session NAME [options]")
    p.add_argument("-V", "--version", action=LauncherVersion)
    commands = p.add_subparsers(dest="command", required=True)
    listed = commands.add_parser("list", help="Show sessions and their status")
    listed.add_argument("--no-trunc", "--wide", dest="no_trunc", action="store_true",
                        help="nothing shortened: a long workspace wraps instead of being cut to the terminal's width "
                             "with …")
    for command, text in [("attach", "Attach this terminal (detach again with Ctrl-b d)"),
                          ("pause", "Freeze every process of a running session"),
                          ("resume", "Thaw a paused session, or restart a stopped one"),
                          ("stop", "Stop a session; its state is kept"), ("delete", "Remove a stopped session")]:
        sub = commands.add_parser(command, help=text)
        sub.add_argument("name")
        if command == "delete":
            sub.add_argument("-y", "--yes", action="store_true", help="Confirm removal of the session's HOME")
            sub.add_argument("--artex-data", choices=("keep", "delete"),
                             help="ARTEX's data of the session (its findings, a Podman volume): keep it or delete it "
                                  "too, without asking (default: asked on a terminal, else kept)")
        if command == "resume":
            add_again_options(sub)
            add_kept_options(sub)
            sub.add_argument("--fix-plan", action="store_true",
                             help="print as JSON what its resume lacks and what would fix each (as a start's "
                                  "--fix-plan); nothing is made or started")
    for command, text in [] if plain else [
            ("copy", "A session with its state to another host (sandbox-ai hosts), continued there"),
            ("move", "As copy, then stop the session here (its HOME stays until it is deleted)")]:
        sub = commands.add_parser(command, help=text, description=(
            "Take the session with its state - its configuration, HOME and the agent's session files (the agent "
            "continues its conversation there), its memory, checkpoints and network approvals (granted again only "
            "with --grant-approvals) - to a host of sandbox-ai hosts over SSH, check it there (sandbox-ai session "
            "import, a dry run first) and start it there. A running session is paused for the snapshot; "
            + ("a move stops it here once it runs there." if command == "move" else "a copy thaws it right after.")
            + " Logins and keys only with --include-secrets (asked). --config-only: only its configuration, "
              "started afresh there (as before 0.1.193). HOST:NAME takes a session of another host - to a third "
              "host, or to this machine (local) - through this machine: neither host needs the other's key."))
        sub.add_argument("name", metavar="[HOST:]NAME",
                         help="a session of this machine; HOST:NAME: a session of that host, relayed by this machine "
                              "(its export there piped into the import at the target)")
        sub.add_argument("host", help="a host of sandbox-ai hosts; with HOST:NAME also local (this machine)")
        sub.add_argument("--as", dest="new_name", metavar="NAME", help="the session's name there (default: the same)")
        sub.add_argument("--map", action="append", default=[], metavar="LOCAL=REMOTE",
                         help="a folder of this machine that lies elsewhere there (repeatable)")
        sub.add_argument("--check", action="store_true", help="only check that it can start there")
        if command == "move":
            sub.add_argument("--delete-source", action="store_true",
                             help="delete the session here, its HOME too, once it runs there (its state arrived "
                                  "complete: every file is checked there); without it a terminal is asked at the "
                                  "end, No first, and a script leaves it stopped here")
        sub.add_argument("--plan-folders", action="store_true",
                         help="only print, as JSON, where each of its folders would go there (asked of that host: a "
                              "folder that cannot lie at its path there gets a place below that user's HOME); "
                              "nothing is asked, made or sent")
        sub.add_argument("--replace", action="store_true",
                         help="a session of that name there is deleted first (its HOME there too); without, it is "
                              "refused")
        sub.add_argument("--fix", action="store_true",
                         help="what the other host lacks for its start (an identity, a toolchain, an MCP server) is "
                              "made there without asking first (a secret is sent only after its own question)")
        sub.add_argument("--finish", action="store_true",
                         help="what an earlier " + command + " imported there and did not start (its start there "
                              "failed, or the connection ended): started there now" + (
                                  ", then the session is stopped where it was (--delete-source: deleted)"
                                  if command == "move" else "") + "; nothing is sent again")
        sub.add_argument("--config-only", action="store_true",
                         help="only its configuration, started afresh there: no HOME, memory, checkpoints or "
                              "approvals (the agent begins a new conversation)")
        sub.add_argument("--via-file", action="store_true",
                         help="write the state into an archive on this machine first, then send it (the room for it is "
                              "measured first; the session stays paused only while it is written). Default: the state "
                              "is packed and sent in one pass, nothing is kept here")
        session_state().add_state_options(sub)
    shown = commands.add_parser("status", help="What is there under a name now: its agent, state, supervisor, "
                                               "terminal")
    shown.add_argument("name")
    shown.add_argument("--json", action="store_true", help="as JSON (for scripts and the desktop app)")
    plan = commands.add_parser("plan", help="What a copy of a session to another host starts with (JSON)")
    plan.add_argument("name")
    plan.add_argument("--map", action="append", default=[], metavar="LOCAL=REMOTE", help="a folder of this machine that lies elsewhere there: LOCAL=REMOTE (repeatable)")
    plan.add_argument("--json", action="store_true", help="(the only output there is)")
    saved = commands.add_parser("options", help="A session's saved options; --drop-option takes one out without "
                                                "starting it", description=(
        "The options a session starts with (in their long forms; what its project file sets is not among them). "
        "--drop-option OPTION[=VALUE] takes every value of a list option out (--allow-host), or the one VALUE "
        "(--drop-option allow-host=example.org), a flag or a preset (--allow-pypi), or sends a single-valued one "
        "back to its default - kept for its later starts, as sandbox-ai resume NAME --drop-option does, but the "
        "session is not started (a running one runs on with what it has). --dry-run only says what would change."))
    saved.add_argument("name")
    saved.add_argument("--drop-option", action="append", default=[], metavar="OPTION[=VALUE]",
                       help="take an option out of its saved options (repeatable)")
    saved.add_argument("--dry-run", action="store_true", help="say what would change; save nothing")
    saved.add_argument("--json", action="store_true", help="as JSON (for scripts and the desktop app)")
    if not plain:
        session_inspect().add_parsers(commands)  # memory, files, export: read only (session_inspect.py)
        session_parts().add_parser(commands)  # parts: what a running start's sandbox has now (session_parts.py)
        session_state().add_parsers(commands)  # import, duplicate (session_state.py)
        session_new().add_parsers(commands)  # new-from, preset: a new sandbox or a preset from a session's settings
    return p


def cli(argv):
    a = cli_parser(argv).parse_args(argv)
    here = sys.modules.get(__name__) or SimpleNamespace(**globals())  # (loaded by path in tests: not registered)
    damaged = damaged_gate(a)
    if damaged is not None:
        return damaged
    if a.command == "export":
        return session_state().run_export(here, a)
    if a.command == "import":
        return session_state().run_import(here, a, argv=argv)
    if a.command == "duplicate":
        return session_state().run_duplicate(here, a)
    if a.command == "new-from":
        return session_new().run_new_from(here, a)
    if a.command == "preset":
        return session_new().run_preset(here, a)
    if a.command in ("memory", "files"):
        return session_inspect().run(a)
    if a.command == "parts":
        return session_parts().run(a)
    if a.command == "list":
        return list_sessions(trunc=not a.no_trunc)
    if a.command == "plan":
        print(json.dumps(plan_json(resolve(a.name), a.map), indent=2))
        return 0
    if a.command == "status":
        return show_status(resolve(a.name), a.json)
    if a.command == "options":
        return session_options(a.name, a.drop_option, a.dry_run, a.json)
    if a.command in ("copy", "move") and a.name.startswith(f"{hosts().LOCAL}:"):
        a.name = a.name.partition(":")[2]  # (local:NAME - this machine named as the host: a session of this machine)
    if a.command in ("copy", "move") and a.finish:
        given = [option for option, on in (("--check", a.check), ("--plan-folders", a.plan_folders),
                                           ("--config-only", a.config_only), ("--via-file", a.via_file),
                                           ("--replace", a.replace), ("--with-workspace", a.with_workspace),
                                           ("--include-secrets", a.include_secrets),
                                           ("--grant-approvals", a.grant_approvals)) if on]
        if given:
            raise ValueError(f"--finish starts what is there already, nothing is sent: not with {', '.join(given)}")
        return session_state().module("transfer_finish").finish(
            here, a.name, a.host, a.new_name, a.map, move=a.command == "move",
            delete_source=getattr(a, "delete_source", False), fix=a.fix)
    if a.command == "copy" and ":" not in a.name and a.host in ("", hosts().LOCAL) and not (
            a.check or a.plan_folders or a.config_only):
        status = duplicate_offered(a)
        if status is not None:
            return status
    if a.command in ("copy", "move") and ":" in a.name:
        # HOST:NAME - a session of another host, to a host or to this machine: relayed by this machine.
        source, _, name = a.name.partition(":")
        refused = [option for option, given in (("--config-only", a.config_only), ("--via-file", a.via_file)) if given]
        if refused:
            raise ValueError(f"a session of another host ({launcher().printable(source)}:...) goes with its state, streamed: "
                             f"not with {', '.join(refused)}")
        return session_state().relay(here, source, name, a.host, a.new_name, a.map, move=a.command == "move",
                                     check=a.check, replace=a.replace, include_secrets=a.include_secrets,
                                     with_workspace=a.with_workspace, checkpoints=not a.no_checkpoints,
                                     grant=a.grant_approvals, yes=a.yes, include_caches=a.include_caches,
                                     progress=session_state().progress_of(a), plan_folders=a.plan_folders,
                                     fix=a.fix, delete_source=getattr(a, "delete_source", False))
    if a.command in ("copy", "move"):
        if a.config_only:
            state_only = [option for option, given in (("--with-workspace", a.with_workspace),
                                                       ("--no-checkpoints", a.no_checkpoints),
                                                       ("--include-caches", a.include_caches),
                                                       ("--via-file", a.via_file),
                                                       ("--include-secrets", a.include_secrets),
                                                       ("--grant-approvals", a.grant_approvals),
                                                       # (its HOME, the conversation, would be nowhere else)
                                                       ("--delete-source", getattr(a, "delete_source", False)))
                          if given]
            if state_only:
                raise ValueError(f"--config-only copies no state: not with {', '.join(state_only)}")
            return copy_to_host(resolve(a.name), a.host, a.new_name, a.map, move=a.command == "move",
                                start=not a.check, replace=a.replace, progress=session_state().progress_of(a),
                                fix=a.fix, plan_folders=a.plan_folders)
        return session_state().transfer(here, a.name, a.host, a.new_name, a.map, move=a.command == "move",
                                        check=a.check, replace=a.replace, include_secrets=a.include_secrets,
                                        with_workspace=a.with_workspace, checkpoints=not a.no_checkpoints,
                                        grant=a.grant_approvals, yes=a.yes, include_caches=a.include_caches,
                                        via_file=a.via_file, progress=session_state().progress_of(a), fix=a.fix,
                                        plan_folders=a.plan_folders,
                                        delete_source=getattr(a, "delete_source", False))
    key = resolve(a.name)
    if a.command == "delete":
        return delete(key, a.yes, a.artex_data)
    if a.command == "stop":  # what it got during its run, into its project file: asked or as your keep_at_stop says
        keep_module().at_stop(key)
    if a.command == "resume" and a.fix_plan:
        try:
            print(json.dumps(resume_fix_plan(key), indent=1))
        except ValueError as exc:  # (a refusal no fix lifts: as JSON too, {"fixes": [], "error"} - audit r2, C17)
            print(json.dumps({"fixes": [], "error": launcher().printable(str(exc))}, indent=1))
            raise
        return 0
    if a.command == "resume":
        choice = kept_choice(a)
        return resume(key, again=again_choice(a), **({"take_kept": choice} if choice is not None else {}))
    return {"attach": attach, "pause": pause, "stop": stop}[a.command](key)


def damaged_gate(a, out=print):
    """A `session` command (A: its arguments) for a start whose session.json cannot be read (starts lists it as
    damaged): said as the top-level commands say it - not json's "Expecting property name ..." - and its removal, the
    one thing left, asked on a terminal (starts.damaged_end_asked, No first) and done; `session delete` removes it,
    `session status --json` says {"state": "damaged"}. None: no such start, or not damaged (dead-end round R12)."""
    name = getattr(a, "name", None)
    if a.command in ("list", "import") or not isinstance(name, str) or ":" in name:
        return None
    try:
        key = resolve(name)
    except ValueError:
        return None
    try:
        json.loads((session_dir(key) / "session.json").read_text())
        return None
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        pass
    shown, directory = launcher().printable(name), session_dir(key)
    if a.command == "status" and getattr(a, "json", False):
        out(json.dumps({"name": name, "id": key, "state": "damaged", "directory": str(directory),
                        "attachable": False}, indent=2))
        return 0
    if a.command == "status":
        out(f"{shown}: damaged - its session.json cannot be read")
        return 0
    if a.command == "delete":
        return delete_damaged(key, a.yes)
    if starts().damaged_end_asked(shown, directory, f"session {a.command}"):
        return delete_damaged(key, True)
    raise ValueError(f"{shown} is damaged (see {launcher().printable(str(directory))}/session.json): session "
                     f"{a.command} cannot use it; remove it with: sandbox-ai delete {shown} --damaged --yes")


def duplicate_offered(a):
    """`session copy NAME local`: a second session here is a duplicate - on a terminal offered once (--as NAME, else
    the first free NAME-2, NAME-3 ...) and run right here with the copy's state options; its exit status, None when
    nobody was asked or it was declined (the refusal stands: other_host) - dead-end round R03."""
    key = resolve(a.name)
    new = a.new_name
    if not new:
        taken = starts().names_taken()
        new = next((f"{a.name}-{n}" for n in range(2, 1000) if f"{a.name}-{n}" not in taken
                    and re.fullmatch(SESSION_NAME, f"{a.name}-{n}")), None)
    if not new:
        return None
    command = ["sandbox-ai", "session", "duplicate", display(key, load(key)), new,
               *[word for value in a.map for word in ("--map", value)],
               *(["--with-workspace"] if a.with_workspace else []), *(["--no-checkpoints"] if a.no_checkpoints else []),
               *(["--include-caches"] if a.include_caches else []),
               *(["--include-secrets"] if a.include_secrets else []),
               *(["--grant-approvals"] if a.grant_approvals else []), *(["--yes"] if a.yes else [])]
    return launcher().FIXES.step_offered(f"this machine is no other host: a second session here is a duplicate - "
                                         f"make it as {launcher().printable(new)}", command)


def add_again_options(sub):
    """--again, --again-only ID, --no-again of a resume (sandbox-ai resume, session resume)."""
    sub.add_argument("--again", action="store_true",
                     help="release again for this run what its last run released for the run and the stop did not "
                          "save (hosts, names, addresses, ports), without the question")
    sub.add_argument("--again-only", action="append", default=[], metavar="ID",
                     help="release again only this item (its id from sandbox-ai keep NAME --last-run; repeatable); "
                          "the others are forgotten")
    sub.add_argument("--no-again", action="store_true",
                     help="release none of them again, and forget them")


def add_kept_options(sub):
    """--take-kept, --no-take-kept of a resume: what you kept 'always' in the project file that this start does not read."""
    sub.add_argument("--take-kept", action="store_true",
                     help="take in what you kept 'always' for the project (net allow --keep, Allow always) that this "
                          "start does not read - one started with --no-config or another --config, or --last-config "
                          "-, for this start only; without it a terminal is asked, a script is told what is lacking")
    sub.add_argument("--no-take-kept", action="store_true", help="start without it and without asking")


def kept_choice(a):
    """What --take-kept and --no-take-kept say (True, False, None: asked): ValueError for both."""
    if a.take_kept and a.no_take_kept:
        raise ValueError("--take-kept and --no-take-kept: one of them")
    return True if a.take_kept else False if a.no_take_kept else None


def again_choice(a):
    """What --again, --again-only and --no-again say (keep.again_at_resume's CHOICE)."""
    given = [flag for flag, on in (("--again", a.again), ("--again-only", bool(a.again_only)),
                                   ("--no-again", a.no_again)) if on]
    if len(given) > 1:
        raise ValueError(f"{' and '.join(given)}: one of them")
    return True if a.again else list(a.again_only) if a.again_only else False if a.no_again else None


def keep_module():
    """keep.py, loaded by path (what a start got during its run, saved into its project file at its stop)."""
    spec = importlib.util.spec_from_file_location("sandbox_keep_for_sessions", HERE / "keep.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded
