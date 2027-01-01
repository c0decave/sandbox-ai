"""A part of backend.py (see BACKEND_PARTS: the parts run in its namespace, in order). The first part of SandboxAI:
the calls of the command, sessions, MCP servers, logins, bridges, approvals, devices, modes."""
from __future__ import annotations


def read_or_empty(path):
    """PATH's text, or "" when it cannot be read (gone, unreadable, no file)."""
    try:
        return path.read_text()
    except (OSError, UnicodeDecodeError):
        return ""


# Called with (args, exit status) after each SandboxAI.call (in the thread that ran it): what follows a command of
# the app whatever started it (image_changes: a build ended, the pages that show images read again).
COMMAND_ENDED = []
LOOK = threading.local()  # .records: the session records of the look of instances() on this thread (session_record)


def json_failure_left_out(result):
    """RESULT ((status, out, err) of a sandbox-ai command) without the shared answer of a failing --json command on
    standard output ({"ok": false, "error": ..., "status": N}: main.json_failure, 0.2.92) - the app's readers take
    standard output whatever the status and say standard error's words when it holds no JSON; that answer only
    repeats them (as sandbox-ai's hosts.json_failure_left_out)."""
    status, out, err = result
    text = out if isinstance(out, str) else ""
    if not status or not text.startswith('{"ok": false, "error": ') or text.count("\n") > 1:
        return result
    try:
        found = json.loads(text)
    except (ValueError, RecursionError):
        return result
    if isinstance(found, dict) and set(found) == {"ok", "error", "status"} and found["ok"] is False and \
            found["status"] == status and isinstance(found["error"], str):
        return status, "", err
    return result


REFUSAL_KEYS = frozenset({"ok", "error", "refused", "code", "restart", "resume", "fixes", "canary", "status"})


def own_refusal(data):
    """Whether DATA (the JSON a failing `sandbox-ai ... --json` printed) is its refusal, not an answer: {"ok": false,
    "error": ...} with nothing but a refusal's keys (launcher.live_refusal's, `images --json` without Podman) - a
    reader that takes it as the list or the record it asked for read "nothing there" (web-r2's class)."""
    return isinstance(data, dict) and data.get("ok") is False and isinstance(data.get("error"), str) and \
        bool(data["error"].strip()) and set(data) <= REFUSAL_KEYS


DISK_FULL_LINE = re.compile(r"no space left on (?:the )?device|disk quota exceeded|database or disk is full|"
                            r"\bthe disk is full\b|a file system (?:sandbox-ai|Podman) writes is full", re.I)


def failure_words(text, most=500):
    """What a failed command said, MOST characters of it: from its line of a full disk on where it has one (gc says
    it first; a tail would cut it off and no Free space… is offered), else its end."""
    text = printable_text(str(text or "")).strip()
    found = DISK_FULL_LINE.search(text)
    if found:
        return text[text.rfind("\n", 0, found.start()) + 1:][:most]
    return text[-most:]


class SandboxAICore:
    """One sandbox-ai installation."""

    def host_logged_in(self, host, agents, session=None, named=None):
        """The agents of AGENTS whose sandboxes on HOST have a login now (host_logins: none missing or expired) - and
        the agent of the session SESSION there when its HOME holds its own (session_seen): a start of it needs no
        other. NAMED: {agent: NAME} of a start's --login NAME - that named login counts, never the unnamed one (auth
        review R3). ValueError: not answered."""
        named = {agent: name for agent, name in (named or {}).items() if name and name != "default"}
        if host == "local":
            return self.logged_in_here(agents, session, named)
        logins = self.host_logins(host)
        found = {agent for agent in agents if agent not in named and agent in logins
                 and logins[agent]["problem"] is None}
        if named:
            with contextlib.suppress(Exception):  # (not answered: the launcher has the last word)
                kept = self.host_json(host, "login", "--status", "--json", timeout=90).get("named") or {}
                found |= {agent for agent, name in named.items() if agent in agents and name in (kept.get(agent) or [])}
        if session and valid_run(session) and set(agents) - found:
            with contextlib.suppress(Exception):  # (not answered: the launcher has the last word)
                seen = self.session_seen(host, session)
                if seen and seen.get("login") and seen.get("agent") in agents:
                    found.add(seen["agent"])
        return found

    def logged_in_here(self, agents, session=None, named=None):
        """host_logged_in for this machine without a process: the launcher's own look at each agent's login file
        (login_state: the login store's, else this computer's; none missing or expired) and at the session SESSION's
        own HOME (local_session_seen). For a start in the window's thread: a few small files. An agent whose login
        cannot be told counts as there (the launcher says what is wrong at the start)."""
        launcher, found = self.launcher, set()
        named = {agent: name for agent, name in (named or {}).items() if name and name != "default"}
        for agent in agents:
            try:
                if agent in named:  # (a start's --login NAME: that named login, kept - never the unnamed one)
                    if launcher.store_login(agent, named[agent]):
                        found.add(agent)
                elif launcher.login_state(agent)[1] is None:
                    found.add(agent)
            except Exception as _exc:  # noqa: BLE001 - not told: the launcher has the last word
                applog.swallowed("backend", "SandboxAI.logged_in_here: an agent's login could not be told", _exc)
                found.add(agent)
        if session and valid_run(session) and set(agents) - found:
            seen = self.local_session_seen(session)
            if seen and seen.get("login") and seen.get("agent") in agents:
                found.add(seen["agent"])
        return found

    def __init__(self, directory=None, runner=subprocess.run):
        self.directory = Path(directory) if directory else locate()
        self.run = runner
        self._modules = {}
        self._modules_lock = threading.RLock()  # pages load modules from several threads at once
        self._processes, self._signal_lock = set(), threading.RLock()  # commands of call() not yet reaped
        self._closing = False  # stop_commands(closing=True): the app quits, a command that begins later ends at once
        self._questions_lock = threading.Lock()  # the window scans in a thread and, after an answer, directly
        self._canonical = {}  # canonical_options(): {tuple of tokens: their canonical form}
        self._canonical_parser, self._canonical_lock = None, threading.Lock()  # (launcher, its parser), built once
        self._masters, self._masters_lock = {}, threading.Lock()  # control socket -> when it last carried a command

    # -- modules and commands --

    def module(self, name):
        """sandbox-ai's module NAME, loaded once (check and load under one lock: background calls of several
        pages may ask for the same module at the same moment)."""
        with self._modules_lock:
            if name not in self._modules:
                spec = importlib.util.spec_from_file_location(f"sandbox_ai_app_{name}", self.directory / f"{name}.py")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                if name == "presets" and hasattr(module, "EXPOSED_BEFORE"):
                    # Extra preset directories where sandboxes wrote are skipped: the launcher knows where.
                    module.EXPOSED_BEFORE = self.launcher.exposed_before
                if name == "liveness" and isinstance(getattr(module, "CACHE_SECONDS", None), (int, float)):
                    # The app asks every sandboxes_interval (3 s): a Podman listing (`podman pod ps`, a Go program
                    # that may start Podman's service) is kept a little longer than one look; an action's own
                    # look asks afresh (forget_pods).
                    module.CACHE_SECONDS = max(module.CACHE_SECONDS, PODS_CACHE_SECONDS)
                elif name != "liveness" and hasattr(module, "_liveness"):
                    # One Podman listing for net (runs whose launcher is gone) and sessions (stopped Podman
                    # sessions), as sandbox-ai's own starts.py shares it: half the `podman pod ps` per look.
                    module._liveness = self.module("liveness")
                self._modules[name] = module
            return self._modules[name]

    def forget_module(self, name):
        """Load sandbox-ai's module NAME afresh at its next use (after an update of this machine's sandbox-ai)."""
        with self._modules_lock:
            self._modules.pop(name, None)

    def end_launcher(self, pid):
        """End the launcher PID that has not registered (end_launcher: SIGTERM, its own stop). ValueError: not one."""
        return end_launcher(pid, self.agents, info=self.procinfo())

    def procinfo(self):
        """sandbox-ai's procinfo.py on macOS (no /proc there: sysctl), None elsewhere or with a sandbox-ai too old to
        have it: /proc is read then, as always."""
        if sys.platform != "darwin":
            return None
        try:
            return self.module("procinfo")
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: what /proc would say (nothing on a Mac)
            applog.swallowed("backend", "SandboxAI.procinfo: an older sandbox-ai: what /proc would say (nothing…", _exc)
            return None

    def forget_pods(self):
        """The next look asks Podman afresh (after an action: what it changed is shown at once)."""
        cache = getattr(self._modules.get("liveness"), "_cache", None)
        if isinstance(cache, dict):
            cache.clear()

    @property
    def launcher(self):
        return self.module("agent_sandbox")

    def projectfile(self):
        """sandbox-ai's projectfile.py - the checks of a project file's text and the data of its editor's completion
        (`sandbox-ai wizard check|options`) - with the launcher this app has loaded as its parser (built once); None for a
        sandbox-ai that has none yet (an older one)."""
        try:
            module = self.module("projectfile")
        except (OSError, ImportError, SyntaxError):
            return None
        if getattr(module, "LAUNCHER", None) is None and hasattr(module, "use_launcher"):
            module.use_launcher(self.launcher)
        return module

    def shared_wildcards(self, values):
        """{"*.DOMAIN": (the risk in words, the shared suffix)} of those of VALUES (host names and wildcards) below a
        shared service, where anyone can rent a name (sandbox-ai's runtime.shared_wildcard: the Public Suffix List,
        read once - in the background, BLOCKING_SAI). What sandbox-ai refuses always, or an older one without the
        check, is left out: the command says why."""
        runtime = self.launcher.RUNTIME
        found = {}
        for value in values:
            wildcard = str(value).strip().lower()
            if not wildcard.startswith("*."):
                continue
            try:
                shared = runtime.shared_wildcard(wildcard)
                risk = runtime.shared_wildcard_risk(wildcard) if shared else None
            except (ValueError, AttributeError):
                continue
            if shared and risk:
                found[wildcard] = (risk, shared)
        return found

    CANONICAL_KEPT = 4000  # option lists canonical_options() remembers

    def canonical_options(self, tokens):
        """The launcher's canonical_options(TOKENS) (short forms as long ones), remembered per TOKENS: the launcher
        builds its whole option parser at every call, and a catalogue of presets asks once per preset - on the GUI
        thread too (the gallery, the settings, the wizard), each time it is shown."""
        key = tuple(tokens)
        found = self._canonical.get(key)
        if found is None:
            launcher = self.launcher
            # The launcher's parser built once: canonical_options() only reads its options, and asks for it by
            # build_parser() - here, for that call, the one built before (the app's own copy of the module; one
            # call at a time).
            with self._canonical_lock:
                parser, original = self.launcher_parser(), launcher.build_parser
                launcher.build_parser = lambda: parser
                try:
                    found = tuple(launcher.canonical_options(list(key)))
                finally:
                    launcher.build_parser = original
            if len(self._canonical) >= self.CANONICAL_KEPT:
                self._canonical.clear()
            self._canonical[key] = found
        return list(found)

    def command(self, *args):
        """argv of a sandbox-ai command, run with this Python like the installed entry points. Never one whose command
        is an empty word (NoAgent)."""
        no_empty_command(args)
        return [sys.executable, "-I", str(self.directory / "main.py"), *args]

    _watch = threading.local()  # what watching() set for the calls of the current thread

    @contextlib.contextmanager
    def watching(self, output=None, cancelled=None, errors_only=False):
        """While in it, every call() of this thread (also inside host_run, host_kit_command, host_install, ...) hands
        what its command writes to OUTPUT(text) as it comes (stdout and stderr, decoded; ERRORS_ONLY: stderr, for a
        command whose stdout is --json), and ends the command with everything it started once CANCELLED() is true: it
        then returns (CANCELLED, out, err + "cancelled"). How a page's Task shows a long command's progress and offers
        Cancel, without a terminal."""
        previous = getattr(self._watch, "value", None)
        self._watch.value = (output, cancelled, errors_only)
        try:
            yield
        finally:
            self._watch.value = previous

    def call(self, *args, timeout=120, input=None, argv=None, limit=None):
        """(exit status, stdout, stderr) of a sandbox-ai command that does not need a terminal; INPUT, if
        given, is its standard input (how secrets are passed: never as an argument). The command leads a
        process group of its own, so stop_commands() (when the app quits) and a timeout end it with all it
        started. Its lead is reaped only under the signal lock: while a group is signalled, its number cannot
        have been given to another group. Inside watching(): its output is handed on as it comes, and it is
        ended when cancelled. ARGV: the command line that does what `sandbox-ai ARGS` would (host_run's ssh), run
        instead of it; it is never given with a runner of the tests. LIMIT: the most bytes of output (both streams) it may
        print - past that it is ended and its status is CUT (what a sandbox's process prints is the agent's to choose).
        Each command is logged (logged_call)."""
        began = time.monotonic()
        result = self._call(*args, timeout=timeout, input=input, argv=argv, limit=limit)
        try:
            self.logged_call(argv, args, result, time.monotonic() - began, timeout)
        except Exception:  # noqa: BLE001 - a log line never changes a command's outcome
            pass
        from . import ran  # (the host it ran on travels with what it said: ran.py - whatever shows it fixes it there)
        result = ran.note(ran.host_of_args(args), json_failure_left_out(result))
        if result[0] == 2 and result.ran_on == "local":  # (this machine's launcher does not know it: audit r5 S4)
            result = ran.Result(self.usage_here(args, result), "local")
        if result[0] != 0:  # (a refusal that names what fixes it: kept for whoever shows its words - said_fix.py)
            from . import said_fix
            said_fix.note(result, result.ran_on)
        for hook in COMMAND_ENDED:  # (what follows a command of the app: image_changes - the pages read again)
            try:
                hook(args, result[0])
            except Exception:  # noqa: BLE001 - a follower never changes a command's outcome
                pass
        return result

    def usage_here(self, args, result):
        """RESULT ((status, out, err) of `sandbox-ai ARGS` on this machine) with the answer of a launcher that does
        not know the command or an option the app sent - its main's "unknown command 'team'; see sandbox-ai --help",
        argparse's "invalid choice: 'team'" for a command word, "unrecognized arguments: --json" for an option sent -
        as what it means: this machine's sandbox-ai is older than the app (noted by tr: whatever shows it offers
        "Update sandbox-ai", then what failed again), on ONE line with what it said, short - a consumer that keeps
        the last line or the first 300 characters shows it too (audit r5 S4: plain boxes with OK only; only a
        host's answer was read). A usage error that is no missing command (a value refused, an argument missing)
        stays as it is."""
        status, out, err = result
        said = str(err or "")
        if status != 2 or not TOO_OLD_WORDS.search(said):
            return result
        try:
            line = next((line.strip() for line in reversed(said.splitlines()) if TOO_OLD_WORDS.search(line)), "")
            sent = [str(word) for word in args]
            choice = re.search(r"invalid choice: '([^']*)'", line)
            unknown = re.search(r"unrecognized arguments: (.*)$", line)
            lacks = "unknown command" in line or "unknown option" in line \
                or choice is not None and choice[1] in sent[:3] and not re.search(r"argument -", line) \
                or unknown is not None and any(word.startswith("-") and word.split("=")[0] in [
                    one.split("=")[0] for one in sent] for word in unknown[1].split())
            if not lacks:
                return result
            from .i18n import tr
            words = [word for word in sent[:2] if not word.startswith("-")] or ["…"]
            found = tr("This machine's sandbox-ai does not know `sandbox-ai {command}` yet: it needs a newer version.",
                       command=printable(" ".join(words)))
            short = printable(re.sub(r" \(choose from .*$|; see sandbox-ai --help$", "", line))[:200]
            return status, out, f"{found} ({short})"
        except Exception as _exc:  # noqa: BLE001 - said as it came
            applog.swallowed("backend", "SandboxAI.usage_here: said as it came", _exc)
            return result

    def logged_call(self, argv, args, result, seconds, timeout):
        """One command of call() in the log: its command line (secrets masked: applog.argv_text; a secret goes as
        standard input, never in it), how long it took, its exit status and, when it failed, the tail of its error
        output. A success at DEBUG; a failure at INFO once per change of what it said (a poll that fails every few
        seconds the same way: then at DEBUG); a timeout at WARNING."""
        status, _out, err = result
        key = ("command", tuple(str(a) for a in args[:3]))
        if status == 0 and not applog.in_work() and not applog.debug_wanted() and applog.last_change(key) in (None, 0):
            return  # (a read that went well, every few seconds: nothing to write, nothing worked out for it)
        shown = applog.argv_text(["sandbox-ai", *args]) + (" (its ssh command line run directly)" if argv else "")
        took = applog.seconds(seconds)
        if status == 0:
            if applog.last_change(key) not in (None, 0):  # it failed before: that it works again is said once
                applog.changed(key, "INFO", "command", f"exit status 0 again after {took}: {shown}", same=0)
            else:  # (a human's action at INFO: its command and outcome are what the log is read for)
                applog.log("INFO" if applog.in_work() else "DEBUG", "command", f"exit status 0 after {took}: {shown}")
            return
        why = applog.tail(err)
        said = f"{'cancelled' if status == CANCELLED else f'exit status {status}'} after {took}: {shown}" + \
            (f"\n{why}" if why else "")
        if status == 124:
            applog.log("WARNING", "command", f"no answer within {timeout:g} s: {shown}" + (f"\n{why}" if why else ""))
            return
        if applog.in_work():
            applog.log("WARNING", "command", said)
            return
        applog.changed(key, "INFO", "command", said, quiet="DEBUG", same=(status, why))

    def _call(self, *args, timeout=120, input=None, argv=None, limit=None):
        output, cancelled, errors_only = getattr(self._watch, "value", None) or (None, None, False)
        if cancelled is not None and cancelled():
            return CANCELLED, "", "cancelled"
        if self.run is not subprocess.run:  # a runner given for tests
            streams = {"input": input} if input is not None else {"stdin": subprocess.DEVNULL}
            try:
                result = self.run(self.command(*args), capture_output=True, text=True, timeout=timeout, **streams)
            except subprocess.TimeoutExpired:
                return 124, "", f"sandbox-ai {' '.join(args[:2])}: no answer within {timeout} s"
            said = (result.stderr or "") if errors_only else (result.stdout or "") + (result.stderr or "")
            if output is not None and said:
                output(said)
            return result.returncode, result.stdout, result.stderr
        try:
            try:
                process = subprocess.Popen(argv or self.command(*args), stdin=subprocess.PIPE if input is not None
                                           else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                           start_new_session=True)
            except OSError:
                if not argv:
                    raise
                # (ssh not found, say: sandbox-ai's own command says so in its words)
                process = subprocess.Popen(self.command(*args), stdin=subprocess.PIPE if input is not None else
                                           subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                           start_new_session=True)
        except OSError as exc:
            return 127, "", f"sandbox-ai {' '.join(args[:2])}: {error_words(exc)}"
        with self._signal_lock:
            self._processes.add(process)
            closing = self._closing
        if closing:  # it began after the app closed its commands (a read handed to a thread just before): ended now
            self.end_groups([process], grace=0)
        # Its output is read in this thread (no reader threads: closing a pipe under a blocked read() never
        # returns, and a descendant that left the group - a daemon, ssh, dbus - may keep the pipes open).
        pipes = Pipes(process, None if input is None else str(input).encode(), output, errors_only, limit)
        deadline = time.monotonic() + timeout
        timed_out, stopped = False, closing
        try:
            if not pipes.pump(deadline, cancelled):  # still open past the deadline (or cancelled, or cut): end the
                stopped = pipes.cancelled            # group, take what is left
                timed_out = not stopped and not pipes.cut
                self.end_groups([process])
                if not pipes.cut:
                    pipes.pump(time.monotonic() + DRAIN)
        finally:
            pipes.close()
        while True:
            with self._signal_lock:
                if lead_exited(process):
                    process.wait()
                    self._processes.discard(process)
                    break
            if not timed_out and not stopped and not pipes.cut:  # it closed its output but goes on
                if cancelled is not None and cancelled():
                    stopped = True
                    self.end_groups([process])
                elif time.monotonic() > deadline:
                    timed_out = True
                    self.end_groups([process])
            time.sleep(0.02)
        text = pipes.text()
        if pipes.cut:
            return CUT, text[0], text[1] + f"sandbox-ai {' '.join(args[:2])}: more than {limit} bytes of output"
        if stopped:
            return CANCELLED, text[0], text[1] + "cancelled"
        if timed_out:
            return 124, text[0], text[1] + f"sandbox-ai {' '.join(args[:2])}: no answer within {timeout} s"
        return process.returncode, text[0], text[1]

    def end_groups(self, processes, grace=3):
        """End the process groups PROCESSES lead: SIGTERM to all, one wait of at most GRACE seconds while
        any of them has a process left, then SIGKILL to every group - also where the lead has exited (its
        children may live on). Only groups whose lead is still unreaped are signalled (a zombie keeps the
        number), and nothing is reaped meanwhile (the lock). The number of groups signalled."""
        with self._signal_lock:
            live = [process for process in processes if process in self._processes and process.returncode is None]
            for process in live:
                signal_group(process.pid, signal.SIGTERM)
            deadline = time.monotonic() + grace
            info = self.procinfo()
            while time.monotonic() < deadline and any(group_alive(process.pid, info=info) for process in live):
                time.sleep(0.05)
            for process in live:
                signal_group(process.pid, signal.SIGKILL)
        return len(live)

    def stop_commands(self, grace=3, closing=False):
        """End every command of call() that still runs, with the processes it started, within GRACE seconds
        (see end_groups); the number ended. CLOSING (the app quits): a command that begins later is ended at once."""
        with self._signal_lock:
            self._closing = self._closing or closing
            running = list(self._processes)
        return self.end_groups(running, grace)

    def version(self):
        return self.launcher.__version__

    def check_version(self):
        """None if this sandbox-ai has what the app needs, else a message (for an old installation)."""
        try:
            version = self.version()
        except Exception as exc:  # noqa: BLE001 - a launcher that does not even load
            return f"sandbox-ai in {self.directory} cannot be loaded: {exc}"
        missing = []
        for name, attributes in REQUIRED.items():
            if not (self.directory / f"{name}.py").is_file():
                missing.append(f"{name}.py")
                continue
            try:
                module = self.module(name)
            except Exception as _exc:  # noqa: BLE001
                applog.swallowed("backend", "SandboxAI.check_version failed (went on without it)", _exc)
                missing.append(f"{name}.py")
                continue
            missing += [f"{name}.{attribute}" for attribute in attributes if not hasattr(module, attribute)]
        if missing and not newer(version, MIN_VERSION) and version != MIN_VERSION:
            return (f"The app needs sandbox-ai {MIN_VERSION} or newer; found {version} in {self.directory} "
                    f"(missing: {', '.join(missing[:6])}). Update it with: sandbox-ai update")
        if missing:
            return f"sandbox-ai {version} in {self.directory} lacks {', '.join(missing[:6])}"
        return None

    # -- what sandbox-ai itself defines --

    def parser_actions(self):
        """The launcher parser's actions, built once per launcher (building it takes about 10 ms, and the window
        asked for it eight times while it was built)."""
        launcher = self.launcher
        cached = getattr(self, "_parser_actions", None)
        if cached is None or cached[0] is not launcher:
            cached = self._parser_actions = (launcher, tuple(self.launcher_parser()._actions))
            take_hidden(launcher, cached[1])  # (the launcher's own options: its list, R1-3)
        return cached[1]

    def launcher_parser(self):
        """The launcher's option parser, built once per launcher (parser_actions and canonical_options read the same
        one: each build is 20 ms of the window's start)."""
        launcher = self.launcher
        built = self.__dict__.get("_launcher_parser")
        if built is None or built[0] is not launcher:
            built = self.__dict__["_launcher_parser"] = (launcher, launcher.build_parser())
        return built[1]

    @property
    def agents(self):
        for action in self.parser_actions():
            if action.dest == "agent" and action.choices:
                return tuple(action.choices)
        return AGENTS

    @property
    def question_id(self):
        return self.module("approvals").ID

    @property
    def secret_name(self):
        return self.module("secret_store").NAME

    @property
    def secret_limit(self):
        return self.module("secret_store").LIMIT

    def nearest_secret(self, name):
        """The valid secret name nearest to NAME, as sandbox-ai finds it (secret_store.nearest_name: every other
        character a _, a leading digit after a _, cut to 64 characters), or None (0.2.91)."""
        nearest = getattr(self.module("secret_store"), "nearest_name", None)
        if nearest is not None:
            return nearest(name)
        if not isinstance(name, str) or not name:  # (a sandbox-ai of before 0.2.91 beside the app: the same rule)
            return None
        fixed = re.sub(r"[^A-Za-z0-9_]", "_", name)
        return (f"_{fixed}" if fixed[0].isdigit() else fixed)[:64]

    def secret_problem(self, name, value=None):
        """Why NAME (and VALUE) is not what `secrets set` takes, in sandbox-ai's words: why a name is not valid, with
        its nearest valid one; "" when both are."""
        if not (isinstance(name, str) and self.secret_name.fullmatch(name)):
            rule = getattr(self.module("secret_store"), "NAME_RULE", "a secret's name becomes an environment variable: "
                           "letters, digits and _ only, at most 64 characters, not starting with a digit")
            nearest = self.nearest_secret(name)
            return f"{name!r} is not a valid secret name: {rule}" + (f" - use {nearest} instead" if nearest else "")
        if not self.valid_secret(name, value):
            return f"the value must be one line of 1-{self.secret_limit} characters, without control characters"
        return ""

    @property
    def approval_seconds(self):
        """How long a request waits for its answer: your default (sandbox-ai's defaults: ask_timeout), else
        runtime.APPROVAL_SECONDS, read from the file (importing the runtime takes most of a second). A question says its
        own (its "timeout"): this is only for one that does not."""
        if not hasattr(self, "_approval_seconds"):
            names = ("runtime.py", *sorted(p.name for p in self.directory.glob("runtime_[0-9][0-9]_*.py")))  # (its parts)
            found = next(filter(None, (re.search(r"^APPROVAL_SECONDS = ([0-9]+)", read_or_empty(self.directory / n),
                                                 re.M) for n in names)), None)  # (lazily; an unreadable one: passed)
            self._approval_seconds = int(found[1]) if found else 60
        try:
            mine = self.sandbox_defaults()[0].get("ask_timeout")
        except Exception as _exc:  # noqa: BLE001 - the built-in default then
            applog.swallowed("backend", "SandboxAI.approval_seconds: defaults not readable", _exc)
            mine = None
        return mine if isinstance(mine, int) and not isinstance(mine, bool) and mine > 0 else self._approval_seconds

    # -- options --

    def options(self):
        """[Option] of the launcher, from its own parser: whatever the launcher offers, the app offers."""
        result = []
        for action in self.parser_actions():
            if not action.option_strings or action.help == argparse.SUPPRESS:
                continue
            long = long_name(action)
            if long is None or long in HIDDEN:
                continue
            short = next((o for o in action.option_strings if not o.startswith("--")), "")
            result.append(Option.from_action(action, long, short))
        return result

    def taken_options(self):
        """[Option] of every option the launcher takes: options() and those it leaves out of its --help on purpose
        (--workspace-name NAME=DIR, which `sandbox-ai workspace add --name` keeps; what only its own starts pass) -
        what a preset may name without being "unknown" (presets.from_document). Only --help and --version left out."""
        result = []
        for action in self.parser_actions():
            long = long_name(action)
            if long is None or long in ("--help", "--version"):
                continue
            short = next((o for o in action.option_strings if not o.startswith("--")), "")
            result.append(Option.from_action(action, long, short))
        return result

    def presets(self):
        return dict(self.launcher.PRESETS)

    # -- state --

    def runs(self):
        """{run: record} of the sandboxes running now (the registry of `sandbox-ai net`). Within a look of instances()
        the orphaned ones (their launcher gone, their pod on) go into LOOK.orphans on the way (orphan_browser)."""
        orphans = getattr(LOOK, "orphans", None)
        return self.module("net").running(orphans) if isinstance(orphans, dict) else self.module("net").running()

    def orphan_browser(self, name, ids):
        """The browser of the orphaned session NAME ({name: id} IDS), as `sandbox-ai list --json` names it there
        (starts.orphan_browser): its run's record among LOOK.orphans (this look's), while its browser's container
        runs (liveness.container_live: the pod listing the look's verdict read) - or None. Check s3 of 2027-01-01: an
        orphaned session's browser ran on, and once its tab was closed it could not be opened again."""
        orphans = getattr(LOOK, "orphans", None)
        run = runs_of_starts(orphans, ids).get(name) if orphans else None
        record = orphans.get(run) if run else None
        browser = record.get("browser") if isinstance(record, dict) else None
        if not isinstance(browser, dict) or not isinstance(browser.get("container"), str):
            return None
        try:
            live = self.module("net").liveness().container_live(record, browser["container"])
        except Exception as exc:  # noqa: BLE001 - (an older sandbox-ai, a damaged record: a look never fails for it)
            applog.swallowed("backend", f"orphan_browser {name}", exc)
            return None
        return browser if live else None

    def sessions(self):
        """[[name, agent, backend, status, workspace, created]] of the named sessions."""
        return self.module("sessions").rows()

    def session_runs(self):
        """{run id: session name} of the current run of each session (the run its timeline and canaries are kept
        under), {} for a sandbox-ai that cannot say."""
        found = {}
        try:
            sessions = self.module("sessions")
            for row in sessions.rows():
                try:
                    key = sessions.resolve(row[0])
                    found[sessions.current_run(key, sessions.load(key))] = row[0]
                except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
                    continue
        except Exception as _exc:  # noqa: BLE001 - the page lists what it can
            applog.swallowed("backend", "SandboxAI.session_runs: the page lists what it can", _exc)
        return found

    def session_terminal(self, ident):
        """{"terminal": "ready"|"starting"|"missing"|"ended", "terminal_log": the end of its supervisor.log (missing and
        ended only: no terminal, or its tmux session has ended)} of
        the running session IDENT (sessions.terminal_state: files only); {} for a sandbox-ai without it."""
        sessions = self.module("sessions")
        if not hasattr(sessions, "terminal_state"):
            return {}
        try:
            state, tail = sessions.terminal_state(ident, sessions.load(ident))
        except (OSError, ValueError, KeyError, TypeError):
            return {}
        key = "terminal_log" if state in ("missing", "ended") else "terminal_step"
        return {"terminal": state, **({key: printable(tail)[-2000:]} if tail else {})}

    def session_transfer_supported(self):
        """Whether this sandbox-ai has `session copy|move NAME HOST` (a session to another host)."""
        sessions = self.module("sessions")
        return hasattr(sessions, "copy_to_host") and hasattr(sessions, "plan_json")

    def session_replace_supported(self):
        """Whether this sandbox-ai's session copy|move has --replace (a session of that name there deleted first)."""
        return hasattr(self.module("sessions"), "remote_session")

    def session_transfer_plan(self, name, host="local"):
        """(host paths, problems, what goes along) of session NAME's copy to another host (`sandbox-ai session plan NAME --json`, a
        process of its own: reading the plan changes directory, which in this process would move every thread's):
        the absolute folders and files of this machine its options name, with what its trusted project file adds -
        each one a candidate for --map - and what cannot go along (sandbox-ai session copy refuses then). ValueError:
        no such session, or an answer that is not a plan."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", str(name)):
            raise ValueError(f"not a session: {printable(name)}")
        # (HOST: a session of that host - its plan read there, the folders are that host's)
        status, out, err = self.host_run(host or "local", "session", "plan", str(name), "--json", timeout=60)
        if status != 0:
            lines = (err or out or "").strip().splitlines()
            raise ValueError(printable(lines[-1] if lines else f"sandbox-ai session plan: exit {status}")[:300])
        try:
            plan = json.loads(out)
            paths, problems = plan["paths"], plan["problems"]
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            raise ValueError(f"sandbox-ai session plan: not a plan ({exc})") from None
        if not (isinstance(paths, list) and isinstance(problems, list)):
            raise ValueError("sandbox-ai session plan: not a plan")
        # (what goes along beside its folders - the project's MCP servers, registered there, and its ruleset: said as
        # such, never as a problem; an older sandbox-ai names none)
        along = plan.get("along") if isinstance(plan.get("along"), list) else []
        return ([str(p) for p in paths if isinstance(p, str)], [str(p) for p in problems],
                [str(line) for line in along if isinstance(line, str)][:20])

    def transfer_fix_plan(self, name, host, maps=(), source="local"):
        """What session NAME lacks on HOST before a copy or move there (direct-fix round 0.2.87): what it starts with
        there (`sandbox-ai session plan NAME --map LOCAL=REMOTE... --json`: its agent and options, folders moved by
        MAPS [(local, remote)]) asked of that host as a start (`AGENT --no-config OPTIONS --fix-plan`, host_fix_plan:
        the copy passes --no-config). ValueError / HostTooOld as host_fix_plan."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", str(name)):
            raise ValueError(f"not a session: {printable(name)}")
        words = [f"--map={local}={remote}" for local, remote in maps if "=" not in str(local)]
        # (SOURCE: the host the session is on - its plan is read there)
        status, out, err = self.host_run(source or "local", "session", "plan", str(name), *words, "--json", timeout=60)
        try:
            plan = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            plan = None
        if not isinstance(plan, dict) or not isinstance(plan.get("agent"), str) or \
                not isinstance(plan.get("options"), list):
            raise ValueError(printable_text((err or out or "").strip()[-300:]) or "sandbox-ai session plan: not a plan")
        return self.host_fix_plan(host, plan["agent"], ["--no-config", *[str(word) for word in plan["options"]]])

    def session_places_supported(self):
        """Whether this sandbox-ai plans a copy's folders on the target host first (`--plan-folders`, 0.2.87)."""
        return (self.directory / "transfer_folders.py").is_file()

    def session_folder_plan(self, name, host, maps=(), with_workspace=False, new_name=None, source=None,
                            replace=False):
        """Where the folders of session NAME go on HOST, asked of that host before anything is sent (`sandbox-ai
        session copy [SOURCE:]NAME HOST [--map=…]... [--with-workspace] --plan-folders`, which sends and changes
        nothing): {"host", "home", "known", "folders": [{"path", "there", "action", "sure", "why", ...}]} - THERE the
        place proposed for PATH (the same path when it can be used or made there). NEW_NAME, REPLACE: as the copy
        will run - the host answers with the place an earlier run of the same copy made ("again": its files there
        are replaced), never a second folder beside it. ValueError: refused, or no plan."""
        words = session_transfer_args("copy", name, host, new_name, maps, False, bool(replace),
                                      **({"source": source} if source not in (None, "", "local") else {}))
        status, out, err = self.call(*words, *(["--with-workspace"] if with_workspace else []), "--plan-folders",
                                     timeout=90)
        try:
            plan = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            plan = None
        if not isinstance(plan, dict) or not isinstance(plan.get("folders"), list):
            lines = (err or out or "").strip().splitlines()
            raise ValueError(printable(lines[-1] if lines else "sandbox-ai session copy --plan-folders: not a plan")[:300])
        plan["folders"] = [f for f in plan["folders"] if isinstance(f, dict) and isinstance(f.get("path"), str)
                           and isinstance(f.get("there"), str)]
        return plan

    def session_copy(self, name, host, new_name=None, maps=(), check=False, replace=False, **state):
        """`sandbox-ai session copy NAME HOST [--as NEW] [--map=LOCAL=REMOTE]... [--check] [--replace]` (STATE:
        state_words - its state along, or --config-only): the state sent and checked on HOST over SSH (or only a dry
        run there), then the start there (minutes, at most; an archive of its HOME may take longer). (status, out,
        err)."""
        return self.call(*session_transfer_args("copy", name, host, new_name, maps, check, replace, **state),
                         timeout=TRANSFER_SECONDS + (STATE_SECONDS if state.get("state") else 0))

    def session_move(self, name, host, new_name=None, maps=(), check=False, replace=False, **state):
        """`sandbox-ai session move ...`: as session_copy, then the session here is stopped (its HOME stays)."""
        return self.call(*session_transfer_args("move", name, host, new_name, maps, check, replace, **state),
                         timeout=TRANSFER_SECONDS + (STATE_SECONDS if state.get("state") else 0))

    def session_progress_supported(self):
        """Whether this sandbox-ai says how far a copy or move is (`--progress json`: transfer_progress.py, 0.2.73)."""
        return (self.directory / "transfer_progress.py").is_file()

    def progress_event(self, line):
        """The event ({"event", "phase", ...}) one line of `--progress json` is, else None (any other line)."""
        try:
            return self.module("transfer_progress").parse(line)
        except Exception as _exc:  # noqa: BLE001 - not there: every line is output
            applog.swallowed("backend", "progress_event: transfer_progress.py cannot be loaded", _exc)
            return None

    def session_finish_supported(self):
        """Whether this sandbox-ai's session copy|move finishes what an earlier one imported there and did not start
        (--finish, 0.2.91)."""
        return (self.directory / "transfer_finish.py").is_file()

    def session_delete_source_supported(self):
        """Whether this sandbox-ai's session move deletes the session it leaves behind on request (--delete-source,
        0.2.87)."""
        return hasattr(self.module("session_state"), "source_after_move")

    def session_state_supported(self):
        """Whether this sandbox-ai carries a session's state: session copy|move with it, duplicate, import (0.1.193)."""
        return (self.directory / "session_state.py").is_file()

    def session_state_json(self, *args, timeout=None, host="local", source=None):
        """The JSON object `sandbox-ai ARGS` prints; ValueError with the end of what it said when it failed (several
        lines: an import lists what it asks). HOST: run there (`sandbox-ai hosts run`); SOURCE: a file of this machine
        that is its standard input there, byte for byte (an archive for `session import -`: hosts.run_with_file)."""
        timeout = timeout or TRANSFER_SECONDS + STATE_SECONDS
        if host in (None, "local"):
            status, out, err = self.call(*args, timeout=timeout)
        elif source is not None:
            if not self.valid_host_name(host):
                raise ValueError("invalid host")
            status, out, err = self.ssh_clean(host, self.module("hosts").run_with_file(host, list(args), source,
                                                                                       timeout=timeout))
        else:
            status, out, err = self.host_run(host, *args, timeout=timeout)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            lines = [line for line in (err or out or "").strip().splitlines() if line.strip()]
            raise ValueError(printable_text("\n".join(lines[-12:]) if lines else f"exit status {status}")[:3000])
        return data

    def session_duplicate(self, name, new_name, **state):
        """`sandbox-ai session duplicate NAME NEW --json` (STATE: state_words' with_workspace, include_secrets, grant):
        a second session of this machine from the state of NAME, not started. Its import's result; ValueError."""
        for value in (name, new_name):
            if not isinstance(value, str) or not SESSION_NAME.fullmatch(value):
                raise ValueError("a session's name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or "
                                 "digit")
        folder, host = state.pop("folder", None), state.pop("host", "local")
        if folder and not (isinstance(folder, str) and folder.startswith("/") and "\n" not in folder):
            raise ValueError("the folder of the duplicate is an absolute path")
        return self.session_state_json("session", "duplicate", name, new_name, "--json",
                                       *(["--folder", folder] if folder else []), *state_words(True, **state), host=host)

    def session_import(self, path, new_name=None, maps=(), check=False, replace=False, grant=False,
                       no_workspace=False, yes=False, checked=None, host="local"):
        """`sandbox-ai session import PATH --json ...` (session_import_args): with CHECK what it would start with -
        {"options", "asked", "approvals", "warnings", "manifest_sha256", ...} - nothing kept; else the session made
        (CHECKED: only the archive a check looked at, checked_archive of its answer). HOST: a session of that host
        from this machine's archive PATH (`session import -` there, the archive its standard input). ValueError."""
        args = session_import_args(path, new_name, maps, check, replace, grant, no_workspace, yes, checked)
        if host in (None, "local"):
            return self.session_state_json(*args)
        if not os.path.isfile(args[-1]):
            raise ValueError(f"no archive {printable(args[-1])}")
        return self.session_state_json(*args[:-1], "-", host=host, source=args[-1])

    @staticmethod
    def valid_host_name(name):
        """Whether NAME may go to `sandbox-ai hosts run` as a host's name (never read as an option)."""
        return isinstance(name, str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name))

    def session_new_supported(self, host="local"):
        """Whether the sandbox-ai of HOST has `session new-from` and `session preset` (0.2.73 on)."""
        if host != "local":
            status = (self.host_statuses(cached=True) or {}).get(host) or {}
            parts = tuple(int(x) for x in re.findall(r"\d+", str(status.get("version") or ""))[:3])
            return not parts or parts >= (0, 2, 73)
        return (self.directory / "session_new.py").is_file()

    def session_new_from(self, name, host="local", new_name=None, workspaces=(), without_workspaces=False,
                         start=False):
        """`sandbox-ai session new-from NAME --json [--name NEW] [--without-workspaces | --workspace DIR ...] [--start]`
        on HOST: a new sandbox with the settings of the session NAME - {"from", "agent", "name", "options",
        "agent_args", "command", "line", "workspaces", "with_workspaces", "dropped", "problems", "started"}; START
        starts it there. An answer with problems (a lent VPN, the project's own MCP servers) is returned with them (the
        command's exit status 1); ValueError for what it could not say (its words)."""
        if not isinstance(name, str) or not name or name.startswith("-"):
            raise ValueError("invalid session")
        if new_name is not None and not SESSION_NAME.fullmatch(str(new_name)):
            raise ValueError("a session's name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or "
                             "digit")
        folders = [str(folder) for folder in workspaces]
        if any(not os.path.isabs(folder) and "://" not in folder or "\n" in folder for folder in folders):
            raise ValueError("a workspace is the absolute path of a folder")
        if folders and without_workspaces:
            raise ValueError("a workspace folder replaces the session's: not both")
        args = ["session", "new-from", name, "--json", *(["--name", new_name] if new_name else []),
                *(["--without-workspaces"] if without_workspaces else []),
                *[word for folder in folders for word in ("--workspace", folder)], *(["--start"] if start else [])]
        status, out, err = self.host_run(host, *args, timeout=NEW_FROM_SECONDS if start else 150)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if isinstance(data, dict) and isinstance(data.get("problems"), list):
            return data
        lines = [line for line in (err or out or "").strip().splitlines() if line.strip()]
        raise ValueError(printable_text("\n".join(lines[-12:]) if lines else f"exit status {status}")[:3000])

    def board_bundle_supported(self):
        """Whether this sandbox-ai has `sandbox-ai board export|import` (a board or session as one file); looked up
        once (the Sessions page asks at every change of the selection)."""
        known = self.__dict__.get("_bundle_supported")
        if known is None:
            known = self.__dict__["_bundle_supported"] = (self.directory / "board_bundle.py").is_file()
        return known

    def board_export(self, out, session=None, board=None, host="local", images=False):
        """`sandbox-ai board export (--session NAME | --board -) OUT [--images] [--host HOST] --json`: the bundle of
        session SESSION (of HOST) or of the board document BOARD (a dict, given on standard input), written to OUT
        here. (status, out, err)."""
        args = board_export_args(out, session, board is not None, host, images)
        return self.call(*args, timeout=BUNDLE_SECONDS, input=None if board is None else json.dumps(board))

    def board_import(self, path, host="local", check=True, **choices):
        """`sandbox-ai board import PATH --json (--check | --yes) ...` (board_import_args): its plan (CHECK: nothing
        written) or what it wrote, as a dict (the plan's JSON, "status" its exit status); ValueError when it gave no
        plan (its words)."""
        status, out, err = self.call(*board_import_args(path, host, check=check, **choices), timeout=BUNDLE_SECONDS)
        try:
            plan = json.loads(out)
        except (ValueError, RecursionError):
            plan = None
        if not isinstance(plan, dict) or not isinstance(plan.get("problems"), list):
            lines = (err or out or "").strip().splitlines()
            raise ValueError(printable(lines[-1] if lines else f"sandbox-ai board import: exit {status}")[:600])
        return {**plan, "status": status, "said": printable_text(err or "")[-4000:]}

    def session_ids(self):
        """{name: id} of the named sessions: the id is the session's directory, which stays when it is renamed. The
        MCP servers each one's options name are kept on the way (session_servers: one read of each session.json)."""
        sessions = self.module("sessions")
        servers = self.__dict__["_session_servers"] = {}
        starts = self.__dict__["_session_starts"] = {}
        records = self.__dict__["_session_records"] = {}  # (each session.json as read here: session_record)
        if not hasattr(sessions, "display") or not hasattr(sessions, "root"):
            return {}
        found, root = {}, sessions.root()
        if not root.is_dir():
            return found
        for directory in root.iterdir():
            try:
                with open(directory / "session.json", "rb") as stream:
                    data = json.loads(stream.read(1 << 20))
            except (OSError, ValueError, RecursionError):
                continue
            if valid_run(directory.name):
                found[sessions.display(directory.name, data)] = directory.name
                if isinstance(data, dict):
                    records[directory.name] = data
                    servers[directory.name] = mcp_option_names(data.get("options"))
                    options, arguments = data.get("options"), data.get("agent_args", [])
                    if data.get("agent") in self.agents and isinstance(options, list) and isinstance(arguments, list) \
                            and all(isinstance(v, str) for v in options + arguments):
                        starts[directory.name] = (data["agent"], list(options), list(arguments))
        return found

    def session_start(self, ident):
        """(agent, launcher options, agent arguments) session IDENT was created with, as session_ids last read them
        (the Board page shows them for its project), or None."""
        return self.__dict__.get("_session_starts", {}).get(ident)

    def session_options(self, ident):
        """The launcher options of session IDENT: as session_start has them, else - a session the listing has not
        read yet - from its own file now (small; [] when it cannot be read)."""
        start = self.session_start(ident)
        if start is not None:
            return list(start[1])
        try:
            data = self.module("sessions").load(ident)
        except Exception as exc:  # a session gone meanwhile, a damaged file: no options
            applog.swallowed("backend", f"session_options {ident}", exc)
            return []
        options = data.get("options") if isinstance(data, dict) else None
        return [str(option) for option in options] if isinstance(options, list) else []

    @staticmethod
    def session_record(sessions, ident):
        """The session.json of session IDENT as sessions.load gives it (ValueError: damaged): within a look of
        instances() as session_ids read it in that look (LOOK.records: instances() read every record three times more
        for its row - 100 sessions, 300 reads every few seconds), else read now."""
        records = getattr(LOOK, "records", None)
        data = records.get(ident) if records else None
        if isinstance(data, dict) and callable(getattr(sessions, "shape_problem", None)):
            if sessions.shape_problem(data):
                raise ValueError(f"the record of session {ident} is damaged")
            return data
        return sessions.load(ident)

    def session_exit(self, ident):
        """The exit status of the last run of session IDENT (its exit.json, sessions.exit_status), or None."""
        sessions = self.module("sessions")
        try:
            status = sessions.exit_status(ident, self.session_record(sessions, ident))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
        return status if isinstance(status, int) and not isinstance(status, bool) else None

    def session_servers(self, ident):
        """The MCP servers the options of session IDENT name (its later starts reach them), as session_ids last read
        them: what a stopped or paused session offers to Remove MCP server… (review 6 A-N2)."""
        return list(self.__dict__.get("_session_servers", {}).get(ident, []))

    def mcp_servers(self):
        """[(name, status, what)] of the defined MCP servers (Burp: its mode and edition, burp_text)."""
        mcp = self.module("mcp")
        return [(name, mcp.status(name), burp_text(d) if is_burp(d) else endpoint_text(d) if is_endpoint_server(d) else
                 remote_text(d) if is_remote_server(d) else d["image"] if "image" in d else
                 " ".join(d.get("command", [])))
                for name, d in sorted(mcp.definitions().items())]

    def mcp_serving(self):
        """{server: [start names]}: the agent starts that reach each MCP server now or at their next start ({} for
        a sandbox-ai that cannot attach servers to starts)."""
        mcp = self.module("mcp")
        return mcp.serving() if hasattr(mcp, "serving") else {}

    def mcp_attach_supported(self):
        return hasattr(self.module("mcp"), "attach")

    def mcp_attach_targets(self):
        """[{"name", "state", "agent", "mcp"}] of the agent starts an MCP server can be attached to: the kept
        ones (a run without a kept start keeps nothing to start again with)."""
        starts = self.module("starts").entries(True, prune=False)
        return [entry for entry in starts if entry.get("kind") != "mcp" and entry.get("directory")
                and entry.get("state") != "damaged"]

    def mcp_attach(self, name, start, restart=False, again=()):
        """The result of `sandbox-ai mcp attach NAME START --json [--restart [AGAIN]]` ({"attached", "message", ...});
        AGAIN: the words of the question about what the run released for the run (again_args)."""
        status, out, err = self.call("mcp", "attach", name, start, "--json",
                                     *(["--restart", *again_args(again)] if restart else []), timeout=600)
        refused = live_refused(status, out, err)  # (what fixes it, for live_fixes: never a refusal read as done)
        if live_offers(refused):
            raise refused
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):  # (a plain refusal's JSON, exit 1: never the answer - app2 r3, as on a host)
            text = str(refused) if refused is not None else (err or out).strip()[-500:]
            raise ValueError(printable_text(text) or f"exit status {status}")
        return data

    def mcp_definitions(self):
        """{name: definition} of the MCP servers this user defined (mcp.json) and the built-in ones."""
        return self.module("mcp").definitions()

    def mcp_tool_budget(self, model, servers, project=None):
        """The MCP tools MODEL would see with the MCP servers SERVERS (names) in PROJECT (the first workspace) against
        the budget of its class (sandbox-ai's mcp_budget.start_report: each server's pin, else its catalog's list),
        or None: an older sandbox-ai without it, or profiles or definitions that cannot be read. Reads files."""
        try:
            budget = self.module("mcp_budget")
            table = self.module("model_profiles").load()
            definitions = self.mcp_definitions()
        except (OSError, ValueError, AttributeError) as exc:
            applog.swallowed("backend", "mcp_tool_budget: an older or damaged sandbox-ai counts no MCP tools", exc)
            return None
        return budget.start_report(model, list(servers or []), project, definitions, table)

    def mcp_catalog(self):
        """([(prefix, entry)], problems) of the MCP catalogs (an entry's network as MCP_NETWORKS has it)."""
        entries, problems = self.module("mcp").catalog_entries()
        return [(prefix, {**entry, "network": mcp_network(entry["network"])} if isinstance(entry, dict) and isinstance(
            entry.get("network"), str) else entry) for prefix, entry in entries], problems

    def user_images(self, host="local"):
        """[{name, kind, image, ref, digest, user, ports, os, unchecked, used_by, base_problem ...}] of your images
        (sandbox-ai images pull|build-image): here read from their record (no Podman call), on another host its
        `sandbox-ai images list --json`. [] for a sandbox-ai without them; ValueError when a host does not answer."""
        if host == "local":
            try:
                module = self.module("services")
            except Exception as _exc:  # noqa: BLE001 - an older or unreadable installation has none
                applog.swallowed("backend", "SandboxAI.user_images: an older or unreadable installation has none", _exc)
                return []
            if not hasattr(module, "listing"):
                return []
            damaged = {}
            try:
                rows = module.listing(check=False, damaged=damaged)
            except TypeError:  # (a sandbox-ai before 0.1.99: a damaged record made the whole list fail)
                rows = module.listing(check=False)
            for line in module.damaged_note(damaged) if damaged and hasattr(module, "damaged_note") else ():
                applog.log("WARNING", "backend", line)
            return [row for row in rows if isinstance(row, dict)]
        return self.host_listing(host, "images", "list")

    def service_templates(self, host="local"):
        """[{template, description, image, built}] of sandbox-ai's own Containerfiles for services on HOST (`sandbox-ai
        images templates`: images build-image NAME --builtin TEMPLATE; showcase-web): here read from this
        installation, on another host from its own sandbox-ai (its templates may differ). [] for a sandbox-ai without
        them (an older host); ValueError when a host does not answer."""
        if host == "local":
            try:
                module = self.module("services")
            except Exception as _exc:  # noqa: BLE001 - an older or unreadable installation has none
                applog.swallowed("backend", "SandboxAI.service_templates: an older installation has none", _exc)
                return []
            if not hasattr(module, "templates"):
                return []
            return [row for row in module.templates() if isinstance(row, dict)]
        try:
            rows = self.host_listing(host, "images", "templates")
        except ValueError as exc:
            if "invalid choice" in str(exc):
                return []  # (an older sandbox-ai there: none of its own)
            raise
        return [row for row in rows if isinstance(row.get("template"), str) and isinstance(row.get("image"), str)]

    def variant_bases(self, host="local"):
        """{variant: your image it is built on} of the image variants (sandbox-ai images new NAME --base IMAGE); here
        read from their files, on another host from `sandbox-ai images --json`."""
        if host != "local":
            return {str(row["target"]): str(row["base_image"]) for row in self.host_listing(host, "images")
                    if row.get("base_image") and row.get("target")}
        try:
            images = self.module("images")
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.variant_bases failed (went on without it)", _exc)
            return {}
        found = {}
        for name, _agent in images.variants() if hasattr(images, "variants") else []:
            try:
                base = images.load(name, strict=False)[0].get("base")
            except (ValueError, OSError):
                continue
            if isinstance(base, str) and base:
                found[name] = base
        return found

    def doctor(self, backend="podman"):
        return self.module("doctor").checks(backend)

    def listing(self, *command, strict=False):
        """[dict] of `sandbox-ai COMMAND --json` (a list of objects), [] when this sandbox-ai cannot say. STRICT: a
        command that failed is a ValueError in its words, never "none" (its file damaged: app2 r3)."""
        status, out, err = self.call(*command, "--json", timeout=60)
        if status != 0:
            if strict:
                raise ValueError(printable_text(said_fix.ending(err or out, f"exit status {status}"))[:1500])
            return []
        try:
            data = json_part(out)
        except ValueError:
            return []
        return [entry for entry in data if isinstance(entry, dict)] if isinstance(data, list) else []

    def vpn_profiles(self):
        """[{profile, type, provider, ...}] of `sandbox-ai vpn list --json` (no keys: the profiles name them)."""
        return [e for e in self.listing("vpn", "list") if isinstance(e.get("profile"), str)]

    def git_logins(self):
        """[{url, user, secret}] of `sandbox-ai git-logins list --json` (secret names, never tokens)."""
        return [e for e in self.listing("git-logins", "list", strict=True) if isinstance(e.get("url"), str)]

    def publish_logins(self):
        """[{kind, host, secret}] of `sandbox-ai publish-logins list --json` (secret names, never tokens)."""
        return [e for e in self.listing("publish-logins", "list", strict=True) if isinstance(e.get("kind"), str)]

    # -- identities (sandbox-ai identities) --

    def has_identities(self):
        return (self.directory / "identities.py").is_file()

    def identities(self):
        """{NAME: identity} of `sandbox-ai identities list --json` (names, addresses, servers, secret names; no
        token), {} when this sandbox-ai has none or cannot say."""
        status, out, _ = self.call("identities", "list", "--json", timeout=60)
        if status != 0:
            return {}
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            return {}
        return {name: entry for name, entry in data.items() if isinstance(entry, dict)} if isinstance(data, dict) else {}

    # The server of each kind of publish login when no own one is named (sandbox-ai publish_logins.KINDS).
    PUBLISH_HOSTS = {"pypi": "upload.pypi.org", "testpypi": "test.pypi.org", "npm": "registry.npmjs.org",
                     "crates": "crates.io", "gitlab": "gitlab.com", "github": "api.github.com"}
    # The secret a token typed for a publish login is kept as, unless another name is given.
    PUBLISH_SECRETS = {"pypi": "PYPI_TOKEN", "testpypi": "TESTPYPI_TOKEN", "npm": "NPM_TOKEN", "crates": "CARGO_TOKEN",
                       "gitlab": "GITLAB_TOKEN", "github": "GITHUB_TOKEN"}

    @classmethod
    def token_secret_name(cls, kind=None, url=None):
        """The secret name offered for a token typed for a login: PUBLISH_SECRETS of a publish KIND, GIT_TOKEN_<HOST>
        for a Git login to URL (its host in capitals, other characters as _)."""
        if kind:
            return cls.PUBLISH_SECRETS.get(kind) or (re.sub(r"[^A-Z0-9]+", "_", str(kind).upper()).strip("_")[:50]
                                                     or "PUBLISH") + "_TOKEN"
        host = urllib.parse.urlsplit(str(url or "")).hostname or ""
        tail = re.sub(r"[^A-Z0-9]+", "_", host.upper()).strip("_")[:50]
        return f"GIT_TOKEN_{tail}" if tail else "GIT_TOKEN"

    @staticmethod
    def login_steps(command, add_args, secret, value=None):
        """[(arguments, standard input)] of a Git or publish login whose token is VALUE (typed; None: SECRET is kept
        already): `secrets set SECRET` with VALUE on standard input first, then `COMMAND ADD_ARGS` (which names
        --secret SECRET) - so the login never names a secret that is not there. The value is never an argument."""
        steps = [(["secrets", "set", secret], value + "\n")] if value else []
        return steps + [([command, *add_args], None)]

    def login_url_problem(self, command, values):
        """Why sandbox-ai would refuse the server of a Git or publish login (VALUES: {url, kind}), checked as its
        `git-logins add` / `publish-logins add` check it, before anything is kept; None when it would take it. The
        dialog says it and stays open: no token is stored for a login that is then refused."""
        url = (values.get("url") or "").strip()
        try:
            if command == "git-logins":
                if not url:
                    return "give the server's address: https://HOST[:PORT]"
                self.launcher.git_server(url, "the Git server")
            elif command == "publish-logins" and url:
                self.module("publish_logins").server_host(values.get("kind"), url)
        except ValueError as exc:
            return printable_text(str(exc))
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai without the check: its add says it
            applog.swallowed("backend", "SandboxAI.login_url_problem: an older sandbox-ai without the check: it…", _exc)
            return None
        return None

    def remove_orphan_secret(self, name, host="local"):
        """The secret NAME the app kept a moment ago for a login or profile that was then refused, removed again (it
        did not exist before): the words that say whether that worked - and, when not, that it stays and how to
        remove it."""
        status, out, err = self.delete_secret(name, host)
        if status == 0:
            return f"(the secret {name} kept for it was removed again)"
        return (f"(the secret {name} kept for it stays - it could not be removed: "
                f"{printable_text(((err or '') + (out or '')).strip())[-200:]}; Credentials › Secrets removes it)")

    def add_login(self, host, command, add_args, secret, value=None, existed=None):
        """login_steps on HOST, one after the other: (status, out, err) of the first that failed, or of the add. A
        token typed for a secret that did not exist before (EXISTED False) is removed again when the add fails: no
        orphan secret stays behind a login that was refused."""
        if command not in ("git-logins", "publish-logins") or not self.valid_secret(secret, value):
            return 2, "", "invalid login or secret"
        said, result = [], (0, "", "")
        for args, stdin in self.login_steps(command, add_args, secret, value):
            if args[0] == "secrets":
                result = self.set_secret(secret, value, host)
            else:
                result = self.host_run(host, *args, timeout=90)
            said.append(((result[1] or "") + (result[2] or "")).strip())
            if result[0] != 0:
                if args[0] != "secrets" and value and existed is False:
                    said.append(self.remove_orphan_secret(secret, host))
                return result[0], "", "\n".join(part for part in said if part)
        return 0, "\n".join(part for part in said if part), ""

    @staticmethod
    def identity_steps(name, old, new):
        """The `sandbox-ai identities` argument lists that turn identity NAME from OLD (None: not there yet) into
        NEW ({name, email, description, git: [{url, user, secret}], publish: [{kind, host, secret, url?}]}):
        add or set, then the logins that went away, then the new or changed ones. Every value is one argument, never
        read as an option: the options first, then "--", then the identity's name and the URL or kind (the command line
        checks each again)."""
        steps = []
        fields = []
        for key in ("name", "email", "description"):
            value = (new.get(key) or "").strip()
            if old is None and not value:
                continue
            if old is not None and value == (old.get(key) or ""):
                continue
            fields += [f"--{key}={value}"]
        if old is None:
            steps.append(["identities", "add", *fields, "--", name])
        elif fields:
            steps.append(["identities", "set", *fields, "--", name])
        old_git = {e["url"]: e for e in (old or {}).get("git", [])}
        new_git = {e["url"]: e for e in new.get("git", []) if e.get("url")}
        for url in old_git.keys() - new_git.keys():
            steps.append(["identities", "logout", "--", name, url])
        for url, entry in new_git.items():
            if old_git.get(url) != {"url": url, "user": entry.get("user") or "x-access-token", "secret": entry["secret"]}:
                steps.append(["identities", "login", f"--secret={entry['secret']}",
                              f"--user={entry.get('user') or 'x-access-token'}", "--", name, url])
        old_pub = {e["kind"]: e for e in (old or {}).get("publish", [])}
        new_pub = {e["kind"]: e for e in new.get("publish", []) if e.get("kind")}
        for kind in old_pub.keys() - new_pub.keys():
            steps.append(["identities", "unpublish", "--", name, kind])
        for kind, entry in new_pub.items():
            before = old_pub.get(kind)
            host = urllib.parse.urlsplit(entry["url"]).hostname if entry.get("url") else SandboxAI.PUBLISH_HOSTS.get(kind)
            if before is None or before.get("secret") != entry["secret"] or before.get("host") != host:
                steps.append(["identities", "publish", f"--secret={entry['secret']}",
                              *([f"--url={entry['url']}"] if entry.get("url") else []), "--", name, kind])
        return steps

    @staticmethod
    def step_words(step):
        """What one of identity_steps' argument lists does, for what a half-saved identity says: "login
        https://github.com", "add" (the subcommand and what it names after "--"; never a secret, which a step
        carries by its name in an option only)."""
        named = step[step.index("--") + 2:] if "--" in step else []
        return " ".join([step[1], *named])

    def identity_failure(self, name, steps, failed, said):
        """The output SAID of identity_steps STEPS that stopped at index FAILED, with a line that says what was
        saved before it and what was not (the steps run one after the other: a failed one left the identity half
        saved, and its output alone never said so)."""
        words = [self.step_words(step) for step in steps]
        parts = [f"the identity {name} is saved only in part"]
        if failed:
            parts.append("done: " + ", ".join(words[:failed]))
        parts.append("failed: " + words[failed])
        if failed + 1 < len(words):
            parts.append("not run: " + ", ".join(words[failed + 1:]))
        return "\n".join([*(part for part in said if part), "(" + "; ".join(parts) + ")"])

    def save_identity(self, name, old, new):
        """Run identity_steps one after the other; (status, output) of the first that failed - with what was saved
        before it and what was not - or (0, output)."""
        said, steps = [], self.identity_steps(name, old, new)
        for index, step in enumerate(steps):
            status, out, err = self.call(*step, timeout=60)
            said.append((out + err).strip())
            if status != 0:
                return status, self.identity_failure(name, steps, index, said)
        return 0, "\n".join(part for part in said if part)

    VPN_KINDS = ("wireguard", "openvpn", "mullvad", "tailscale")

    def vpn_add_argv(self, name, kind, file=None, secret=None, location=None, exit_node=None, login_server=None):
        """The arguments of `sandbox-ai vpn add` for a profile, every value checked (none of them can be read as an
        option); keys and passwords are not among them: a SECRET names where sandbox-ai keeps one."""
        if not (isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", name)):
            raise ValueError("a profile name is 1-32 lower-case letters, digits, '_' or '-'")
        if kind not in self.VPN_KINDS:
            raise ValueError("the kind is wireguard, openvpn, mullvad or tailscale")
        args = ["vpn", "add", name]
        if kind in ("wireguard", "openvpn"):
            if not (isinstance(file, str) and os.path.isabs(os.path.expanduser(file))):
                raise ValueError("the configuration is a file with its absolute path")
            args.append(f"--{kind}={os.path.expanduser(file)}")
        else:
            args.append(f"--{kind}")
        if secret:
            if not self.valid_secret(secret):
                raise ValueError(self.secret_problem(secret))
            option = {"openvpn": "--auth-secret", "mullvad": "--account-secret", "tailscale": "--auth-key-secret"}.get(kind)
            if option is None:
                raise ValueError("a WireGuard configuration holds its own key: no secret")
            args.append(f"{option}={secret}")
        for value, option, kinds, pattern in ((location, "--location", ("mullvad",), r"[a-z]{2}(?:-[a-z0-9-]{1,20})?"),
                                              (exit_node, "--exit-node", ("tailscale",), r"[A-Za-z0-9][A-Za-z0-9.:-]{0,252}"),
                                              (login_server, "--login-server", ("tailscale",), r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/?")):
            if value:
                if kind not in kinds or not re.fullmatch(pattern, value):
                    raise ValueError(f"{option} does not fit this profile: {value!r}")
                args.append(f"{option}={value}")
        return args

    def vpn_add(self, name, kind, secret_value=None, existed=None, **fields):
        """Add a VPN profile; SECRET_VALUE (a key or password typed in the app) is kept as the secret fields["secret"]
        with `sandbox-ai secrets set` (standard input), never passed on a command line - BEFORE `vpn add`: a profile
        never names a key that was not kept (a locked store or one without a primary password asks, set_secret). A
        profile refused removes the key again when the secret was not there before (EXISTED False)."""
        args = self.vpn_add_argv(name, kind, **fields)
        if secret_value and not fields.get("secret"):
            raise ValueError("a typed key or password needs the name of the secret to keep it as")
        if secret_value:
            status, out, err = self.set_secret(fields["secret"], secret_value)
            if status != 0:
                return status, out, err
        status, out, err = self.call(*args, timeout=180)
        if status != 0 and secret_value and existed is False:
            err = f"{(err or out).strip()}\n{self.remove_orphan_secret(fields['secret'])}".strip()
            out = ""
        return status, out, err

    def vpn_remove(self, name):
        return self.call("vpn", "remove", name, timeout=60)

    def vpn_check(self, name):
        return self.call("vpn", "check", name, timeout=180)

    def llm_endpoints(self):
        """[{name, kind, url, vpn, model, ...}] of `sandbox-ai llm list --json` (keys stay in sandbox-ai secrets)."""
        return [e for e in self.listing("llm", "list") if isinstance(e.get("name"), str)]

    # -- tunnels to an LLM server a host cannot reach (sandbox-ai llm tunnel): made after a question, one per start --

    def llm_tunnel_offer(self, host, name):
        """{"state", "reason", "server", ...} of `sandbox-ai llm tunnel NAME HOST --check --json`: whether host HOST
        reaches the shared server NAME itself ("direct"), not but this machine does ("possible": a tunnel can be
        offered), "unreachable", "forbidden" (the policy), "unsupported" (https, a VPN profile), "none" (not shared) or
        "unknown" (HOST did not answer). ValueError: this sandbox-ai cannot say."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", str(name)) or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", str(host)):
            raise ValueError("not a server's or a host's name")
        status, out, err = self.call("llm", "tunnel", name, host, "--check", "--json", timeout=90)
        try:
            found = json_part(out)
        except ValueError:
            found = None
        if status != 0 or not isinstance(found, dict) or not isinstance(found.get("state"), str):
            raise ValueError(printable_text((err or out or "no answer").strip()[-300:]))
        return found

    def llm_tunnels(self):
        """[{id, name, host, port, server, run, since, state, reconnects}] of `sandbox-ai llm tunnels --json`."""
        return [e for e in self.listing("llm", "tunnels") if isinstance(e.get("id"), str)]

    def llm_tunnel_close(self, ident):
        """`sandbox-ai llm tunnels --close ID`: the tunnel's process is told to end."""
        return self.call("llm", "tunnels", "--close", ident, timeout=30)

    def open_llm_tunnel(self, name, host, run, timeout=90):
        """A tunnel to the server NAME for the start RUN on HOST (the question was answered with a yes): `sandbox-ai llm
        tunnel NAME HOST --yes --run RUN --json` held as a process of this app, until it says it is open; an
        LlmTunnel (port, ident, close()). ValueError: why it could not be made. It ends with the run (the command
        watches the host's list), when closed, and with the app (stop_commands)."""
        import select
        for value in (name, host, run):
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", str(value)):
                raise ValueError("not a name that can be passed on")
        try:
            process = subprocess.Popen(self.command("llm", "tunnel", name, host, "--yes", "--run", run, "--json"),
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       start_new_session=True)
        except OSError as exc:
            raise ValueError(printable_text(exc)) from None
        with self._signal_lock:
            self._processes.add(process)
            closing = self._closing
        if closing:  # (as in _call: the app closed its commands meanwhile)
            self.end_groups([process], grace=0)
        tunnel = LlmTunnel(self, process)
        deadline, said = time.monotonic() + timeout, b""
        while time.monotonic() < deadline and process.poll() is None and b"\n" not in said:
            ready, _, _ = select.select([process.stdout], [], [], 0.2)
            if ready:
                chunk = os.read(process.stdout.fileno(), 4096)
                if not chunk:
                    break
                said += chunk
        try:
            found = json.loads(said.split(b"\n", 1)[0].decode(errors="replace"))
        except (ValueError, RecursionError):
            found = None
        if not isinstance(found, dict) or found.get("ok") is not True or not isinstance(found.get("port"), int):
            err = b""
            if process.poll() is not None:  # (it ended: what it said; one still running is ended, its words are none)
                with contextlib.suppress(OSError, ValueError):
                    err = process.stderr.read() or b""
            tunnel.close()
            raise ValueError(printable_text((err.decode(errors="replace") or said.decode(errors="replace") or
                                             "no answer").strip()[-300:]))
        tunnel.port, tunnel.ident = found["port"], str(found.get("id") or "")
        return tunnel

    def open_artex_tunnel(self, host, port, timeout=30, connect=None):
        """An SSH tunnel from this computer's 127.0.0.1 to ARTEX's console on HOST's 127.0.0.1:PORT (what `hosts run
        HOST --artex-tunnel -- artex console START` makes in a terminal), held as a process of this app until it is
        closed or the app ends (stop_commands): `ssh -N -L 127.0.0.1:LOCAL:127.0.0.1:PORT` with the host's own settings
        (its key, port and known hosts), LOCAL the same port when free here. An LlmTunnel whose port is LOCAL, once
        LOCAL accepts a connection; ValueError with ssh's words when it ends first or nothing answers in TIMEOUT."""
        import socket
        if host in (None, "", "local") or not isinstance(port, int) or not 0 < port < 65536:
            raise ValueError("a host and the console's port there")
        hosts = self.module("hosts")
        entry = hosts.load().get(host)
        if entry is None:
            raise ValueError(f"no host {printable(host)}")
        local = free_local_port(port)
        base = list(hosts.ssh_base(entry, tty=False))
        cut = base.index("--")
        argv = [*base[:cut], "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ControlMaster=no", "-o", "ControlPath=none",
                "-L", f"127.0.0.1:{local}:127.0.0.1:{port}", *base[cut:]]
        try:
            process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                       start_new_session=True)
        except OSError as exc:
            raise ValueError(printable_text(exc)) from None
        with self._signal_lock:
            self._processes.add(process)
            closing = self._closing
        tunnel = LlmTunnel(self, process)
        tunnel.port, tunnel.ident = local, f"artex:{host}:{port}"
        if closing:  # (as in _call: the app closed its commands meanwhile - this ssh would outlive it)
            self.end_groups([process], grace=0)
            tunnel.close()
            raise ValueError("the app is closing")
        connect = connect or (lambda: socket.create_connection(("127.0.0.1", local), timeout=1).close())
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and process.poll() is None:
            try:
                connect()
                return tunnel
            except OSError:
                time.sleep(0.2)
        err = b""
        if process.poll() is not None:
            with contextlib.suppress(OSError, ValueError):
                err = process.stderr.read() or b""
        tunnel.close()
        raise ValueError(printable_text(err.decode(errors="replace").strip()[-300:])
                         or f"no tunnel to {printable(host)}:{port} within {timeout} s")

    # -- approvals --

    def questions(self, answered=False, runs=None):
        """[(run, record, question)] of the running sandboxes (open ones unless ANSWERED)."""
        return self.module("approvals").questions(self.live_runs() if runs is None else runs, answered=answered)

    def bridge_runs(self):
        """{"bridge-ID": record} of the session bridges whose broker asks (sandbox-ai bridge: a call across a bridge,
        every write with its diff); {} with a sandbox-ai that has none. Files only, never raises."""
        try:
            approvals = self.module("approvals")
            return approvals.bridge_runs() if hasattr(approvals, "bridge_runs") else {}
        except Exception:  # noqa: BLE001 - no bridges known
            return {}

    def asking_runs(self, runs=None, bridges=None):
        """[(name, record)] of everything whose questions the Approvals page lists: the running sandboxes (RUNS:
        live_runs()), the session bridges (BRIDGES: bridge_runs()) and the state directory of each MCP server that
        runs - its gateway's tool-call questions, which `sandbox-ai approvals list` lists too (approvals.asking_runs;
        the page did not, so a tool call allowed there was in no tab: user 2026-12-01). A list, not a dict: an MCP
        server's own sandbox registers as run mcp-NAME and its state directory is called mcp-NAME as well, one
        would hide the other. The same folder once. Only the state directory of a server that runs: what a run
        asked is kept while it runs, as a sandbox's questions are."""
        runs = self.live_runs() if runs is None else runs
        bridges = (self.bridge_runs() if bridges is None else bridges) or {}
        mcp = {}
        try:
            approvals = self.module("approvals")
            if runs and hasattr(approvals, "mcp_runs"):
                mcp = {name: record for name, record in approvals.mcp_runs().items() if name in runs}
        except Exception as _exc:  # noqa: BLE001 - no MCP state directory known: the sandboxes' own questions
            applog.swallowed("backend", "SandboxAI.asking_runs: no MCP state directory read", _exc)
        found, seen = [], set()
        for name, record in (*runs.items(), *mcp.items(), *bridges.items()):
            folder = os.path.realpath(str(record.get("directory") or ""))
            if folder not in seen:
                seen.add(folder)
                found.append((name, record))
        return found

    # -- session bridges (sandbox-ai bridge): read from its files, changed only through the command --

    def bridge_supported(self):
        """Whether this sandbox-ai has `sandbox-ai bridge` (bridge.py beside the launcher)."""
        return (self.directory / "bridge.py").is_file()

    def bridges(self, include_all=False):
        """[{id, state, a, b, a_run, b_run, a_to_b, b_to_a, observer_actions, ask, until, calls, warnings, reason}] of
        `sandbox-ai bridge list --json` (ALL: ended ones too), read from its files with sandbox-ai's own module (no
        process, no Podman: the Sessions page reads them with every look); [] with a sandbox-ai that has none."""
        if not self.bridge_supported():
            return []
        rows = self.module("bridge").listing(include_all)
        return [row for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)]

    @staticmethod
    def bridge_add_args(a, b, allow, both=False, until=None, ask="first", observer_actions=None, limits=()):
        """The words of `sandbox-ai bridge add A B --allow ...` (no --json, no --dry-run). ValueError for a name or a
        value that would be read as an option. A or B may be HOST:NAME: a session of a host of `sandbox-ai hosts`."""
        for value in (a, b):
            if not isinstance(value, str) or not re.fullmatch(
                    r"(?:[a-z0-9][a-z0-9_-]{0,31}:)?[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
                raise ValueError(f"not a session's name: {value!r}")
        caps = [str(cap) for cap in allow]
        if not caps or any(not cap or cap.startswith("-") or "," in cap or any(c < " " for c in cap) for cap in caps):
            raise ValueError("choose at least one capability")
        args = ["bridge", "add", a, b, "--allow", ",".join(caps)]
        if both:
            args.append("--both")
        if until:
            args.append(f"--until={until}")
        if ask:
            args.append(f"--ask={ask}")
        if observer_actions is not None:
            args.append("--observer-actions=" + ",".join(observer_actions))
        for key, value in limits:
            args.append(f"--limit={key}={value}")
        return args

    def bridge_json(self, *args, timeout=120):
        """The JSON document `sandbox-ai ARGS --json` says; ValueError with its message when it refuses."""
        status, out, err = self.call(*args, "--json", timeout=timeout)
        if status != 0:
            raise ValueError(printable_text((err or out).strip()[-1500:]) or f"exit status {status}")
        return json_part(out)

    def bridge_plan(self, args):
        """What `sandbox-ai bridge add ... --dry-run` says of the bridge ARGS (bridge_add_args): its grants and every
        warning (the egress direction, a whole workspace, agents that read MCP servers only at their start). Nothing
        is made. ValueError: refused (a session that does not run, one bridged already, a path outside ...)."""
        return self.bridge_json(*args, "--dry-run", timeout=90)

    def bridge_add(self, args):
        """`sandbox-ai bridge add ...` (asked first by the page: bridge-add): the bridge made, {id, state, grants,
        warnings, notes, ...}."""
        return self.bridge_json(*args, timeout=90)

    def host_bridges(self, name, timeout=60):
        """The bridges of host NAME (`sandbox-ai bridge list --json` there, over SSH), as this machine shows them
        (bridges.from_host: "host", its own sessions HOST:NAME). ValueError: no answer."""
        from . import bridges as BR
        rows = self.host_json(name, "bridge", "list", "--json", timeout=timeout)
        if not isinstance(rows, list):
            raise ValueError(f"{name}: not a list of bridges")
        return BR.from_host(rows, name)

    def bridge_show(self, ident):
        """`sandbox-ai bridge show ID --json` (HOST:ID: one of that host's): its record, newest calls and alerts."""
        return self.bridge_json("bridge", "show", valid_bridge_id(ident), timeout=120)

    def bridge_revoke(self, ident):
        """`sandbox-ai bridge revoke ID` (asked first by the page: bridge-revoke)."""
        return self.checked("bridge", "revoke", valid_bridge_id(ident), timeout=120)

    def bridge_resume(self, ident):
        """`sandbox-ai bridge resume ID` (asked first by the page: bridge-resume)."""
        return self.checked("bridge", "resume", valid_bridge_id(ident), timeout=120)

    def ssh_proxy_supported(self):
        """Whether this sandbox-ai has the SSH proxy (ssh_proxy.py beside the launcher: `sandbox-ai ssh-keys sessions`)."""
        return (self.directory / "ssh_proxy.py").is_file()

    def ssh_sessions(self, host="local"):
        """[{"id", "kind", "target", "user", "command", "started", "ended", "live", "status", "reason", "bytes_in",
        "bytes_out", "recording", "run", "name"}] of the SSH sessions of the running sandboxes that have an SSH proxy (a key
        of mode proxy): live ones from the proxy's control socket, else what its recordings say (the registry's files and
        the socket only: no Podman, the Sessions page reads them with every look); [] with a sandbox-ai that has none.
        HOST: the sandboxes of that host (`sandbox-ai ssh-keys sessions --json` there, each row with its "host"; a
        sandbox-ai there that does not name the run of a session yet lists none)."""
        if host not in (None, "local"):
            rows = self.host_json(host, "ssh-keys", "sessions", "--json", timeout=30)
            return [{**row, "host": host} for row in (rows if isinstance(rows, list) else [])
                    if isinstance(row, dict) and row.get("id") and row.get("run")]
        if not self.ssh_proxy_supported():
            return []
        proxy = self.module("ssh_proxy")
        rows = []
        for found in proxy.running_runs(self.live_runs()):
            try:
                items = proxy.live_sessions(found)
            except (OSError, ValueError):
                items = proxy.sessions_of(found["ssh_proxy"]["recordings"])
            rows += [{**item, "run": found["run"], "name": found["name"]} for item in items if isinstance(item, dict)]
        return rows

    def ssh_control(self, run, request):
        """The proxy's answer (a dict, "ok" or "error") to REQUEST ({"op": "inject"|"kill", "session": ...}) for the running
        sandbox RUN; OSError when its control socket is not there."""
        proxy = self.module("ssh_proxy")
        found = proxy.choose_run(proxy.running_runs(self.live_runs()), run)
        with proxy.link_for(found) as link:
            return link.request(request)

    def ssh_on_host(self, host, *words, input=None):
        """`sandbox-ai ssh-keys WORDS` on HOST for a session there (inject, kill): RUN and SESSION are plain names, never
        read as an option; ValueError with what it said."""
        for word in words[1:3]:
            if not isinstance(word, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", word):
                raise ValueError("not a run or a session")
        status, out, err = self.host_run(host, "ssh-keys", *words, timeout=30, input=input)
        if status != 0:
            said = (err or out or "").strip()
            raise ValueError(said.removeprefix("sandbox-ai ssh-keys: ")[-500:] or f"exit status {status}")
        return {"ok": True}

    def ssh_inject(self, run, session, text, host="local"):
        """Type TEXT into the live SSH session SESSION of RUN (marked as the human's in the recording); ValueError says why
        not. HOST: a sandbox of that host (`ssh-keys inject RUN SESSION --stdin` there: the text on standard input)."""
        if host not in (None, "local"):
            return self.ssh_on_host(host, "inject", run, session, "--stdin", input=text)
        import base64
        answer = self.ssh_control(run, {"op": "inject", "session": session, "data": base64.b64encode(text.encode()).decode()})
        if not answer.get("ok"):
            raise ValueError(str(answer.get("error") or "the proxy refused"))
        return answer

    def ssh_kill(self, run, session, host="local"):
        """End the live SSH session SESSION of RUN (asked first by the page: ssh-session-end); ValueError says why not. HOST: a
        sandbox of that host (`ssh-keys kill RUN SESSION` there)."""
        if host not in (None, "local"):
            return self.ssh_on_host(host, "kill", run, session)
        answer = self.ssh_control(run, {"op": "kill", "session": session})
        if not answer.get("ok"):
            raise ValueError(str(answer.get("error") or "the proxy refused"))
        return answer

    def live_runs(self):
        """{run: record} of the sandboxes whose launcher runs, as runs() lists them, without what runs() does about a
        run whose launcher is gone (asking Podman whether its pod still runs, removing the directories of one that
        ended; runs() leaves such a run out too): only the registry's files and /proc, so the approvals' scan (on the
        GUI thread too, every second) never waits for Podman."""
        net = self.module("net")
        if not hasattr(net, "run_dirs") or not hasattr(net, "alive"):  # an older sandbox-ai: its running() is this
            return net.running()
        runs = {}
        for directory in net.run_dirs():
            try:
                entries = sorted(directory.iterdir())
            except OSError:
                continue
            for entry in entries:
                try:
                    record = json.loads((entry / "run.json").read_text())
                except (OSError, ValueError, RecursionError):  # (damaged: nested beyond what Python reads)
                    continue
                if not isinstance(record, dict) or not net.alive(record.get("pid"), record.get("pid_start")):
                    continue
                record["directory"] = str(entry)
                runs.setdefault(record.get("run", entry.name), record)
        return runs

    def describe(self, question):
        return printable(self.module("approvals").describe(question))

    def approvals_snapshot(self, runs=None, wait=None):
        """(open, answered) [(run, record, question)] of every running sandbox, read through a cache: a
        question file is parsed once (it never changes after it was written), its .answer and .done
        are looked up in the folder listing; only answered ones carry "result". WAIT: seconds to wait at
        most for a scan running in another thread (a stuck one must not block the window): TimeoutError."""
        if not self._questions_lock.acquire(timeout=-1 if wait is None else wait):
            raise TimeoutError("the questions are being read already")
        try:
            if not hasattr(self, "_questions"):
                self._questions = QuestionCache(self.question_id)
            return self._questions.scan(self.live_runs() if runs is None else runs)
        finally:
            self._questions_lock.release()

    def ended_questions(self):
        """[(run, {}, RemoteQuestion)] of the answers of this machine's runs that ended (sandbox-ai's approvals.ended_listed:
        written when a run ends, kept 30 days; the Approvals page's answered tabs show them greyed out, user 2026-12-02),
        as rows of the page: no run record is left, the question's "sandbox" says which one it was, with the session's name.
        Read again only when the files of the store changed (the page scans every second). [] with a sandbox-ai that
        keeps none."""
        try:
            approvals = self.module("approvals")
            if not hasattr(approvals, "ended_listed"):
                return []
            store = approvals.ended_store()
            signature = tuple(approvals.ended_files(store)) if store is not None else ()
            kept = getattr(self, "_ended", None)
            if kept is not None and kept[0] == signature:
                return kept[1]
            rows = [(question.get("run", ""), {}, question) for question in remote_questions(
                "", approvals.ended_listed("all") if signature else [], self.question_id)]
            self._ended = (signature, rows)
            return rows
        except Exception as exc:  # noqa: BLE001 - none shown, said in the log
            applog.swallowed("backend", "SandboxAI.ended_questions", exc)
            return []

    def watcher_heartbeat(self, on=True):
        """The app watches the questions and notifies of them itself (ON): its heartbeat (approvals.heartbeat("app"))
        tells the launchers to show no notification of their own, so each question has one prompt, the app's. OFF:
        the heartbeat goes (the app quits, or its notifications were switched off). False with a sandbox-ai that has
        no heartbeats (its launcher notifies as before). Never raises."""
        try:
            approvals = self.module("approvals")
            if not hasattr(approvals, "heartbeat"):
                return False
            approvals.heartbeat("app") if on else approvals.end_heartbeat()
            return True
        except Exception as _exc:  # noqa: BLE001 - a heartbeat that cannot be written: the launcher notifies as before
            applog.swallowed("backend", "SandboxAI.watcher_heartbeat: a heartbeat that cannot be written: the l…", _exc)
            return False

    def domain_levels(self, question):
        """[(domain, shared suffix or None)] a release from connection QUESTION may name ("The domain D and every
        name below it": sandbox-ai's approvals.domain_levels - another host's as it listed them), [] for none."""
        if isinstance(question, RemoteQuestion):
            return [(level["domain"], level.get("shared")) for level in question.get("domains") or []]
        name = claimed_name(question)
        if name is None:
            return []
        try:
            return [(level["domain"], level.get("shared")) for level in self.module("approvals").domain_levels(name)]
        except Exception as exc:  # noqa: BLE001 - none offered (said in the log)
            applog.swallowed("backend", "domain_levels", exc)
            return []

    def kind_host(self, question):
        """The host a push or a publishing write QUESTION can be allowed for without asking (pushes@HOST: the third
        answer of its kind), or None: another host's as it listed it, else sandbox-ai's own reading of the question."""
        if isinstance(question, RemoteQuestion):
            return next((c["host"] for c in question.get("kind_choices") or [] if c.get("host")), None)
        try:
            return self.module("approvals").question_host(question) if question.get("category") == "pushes" else None
        except Exception as exc:  # noqa: BLE001 - an older sandbox-ai: none offered
            applog.swallowed("backend", "kind_host", exc)
            return None

    def answer(self, ident, decision, scope="once", name=False, domain=None, yes=False, all_of_kind=False, open_only=False,
               keep_host=False, every_address=False, address=False, mirrors=False, private=False):
        """Answer question IDENT through `sandbox-ai approvals allow|deny --scope SCOPE` - an open one, one nobody
        answered in time, or one answered already (the run's decision changed; SCOPE None: sandbox-ai's default, for
        the run); DECISION "ask-again": `sandbox-ai approvals ask-again` (what the run decided is forgotten). Deny
        "always" blocks it for the project (refused at every later start without a question). Scopes wider than the
        administrator's max_approval_scope are refused here already (sandbox-ai refuses them too). NAME: a connection
        question's NAME is allowed, not only its address (--name: every address that proves to be it). DOMAIN: its
        domain and every name below it (--domain DOMAIN; YES: a shared service's risk confirmed, --yes). ALL_OF_KIND:
        this answer for every question of its kind in the run (--all-of-kind: young-packages, new-packages, pushes):
        for the run, an allow or a deny, nothing else with it. KEEP_HOST (an allow of a push's kind): only for the
        push's host (--host: pushes@HOST) and kept in the project file (--keep): later starts never ask. OPEN_ONLY (a
        row shown open): --open-only where this copy knows it - answered elsewhere meanwhile, nothing changes (r3 M6).
        EVERY_ADDRESS (with NAME, for the run): the name at every address (--every-address), where the question offers
        it. ADDRESS: every port of a connection question's address (--address: net allow --allow-net ADDRESS), run or
        always. MIRRORS (an allow for the run, alone): every package mirror its workbench question offers
        (--mirrors). PRIVATE (an allow of a lookup whose name points only at non-public addresses: the LAN, this host,
        a VPN): those opened all the same, the human's choice (--private)."""
        if private and decision != "allow":
            return 2, "", "invalid question or answer"
        if mirrors and (decision != "allow" or scope != "run" or name or domain or all_of_kind or every_address
                        or address or keep_host):
            return 2, "", "invalid question or answer"
        if keep_host and (not all_of_kind or decision != "allow"):
            return 2, "", "invalid question or answer"
        if address and (decision != "allow" or scope not in ("run", "always") or name or domain or all_of_kind
                        or every_address):
            return 2, "", "invalid question or answer"
        if every_address and (not name or decision != "allow" or scope not in ("run", "always")):
            return 2, "", "invalid question or answer"
        if not self.question_id.fullmatch(str(ident)) or decision not in ("allow", "deny", "ask-again") or \
                scope not in (*SCOPES, None) or (name or domain) and decision != "allow" or name and domain or \
                domain is not None and not HOST_NAME.fullmatch(str(domain)) or \
                all_of_kind and (decision == "ask-again" or scope not in ("run", None) or name or domain):
            return 2, "", "invalid question or answer"
        if decision == "ask-again":
            return self.call("approvals", "ask-again", ident, timeout=60)
        # The policy caps allows only (as sandbox-ai does): a deny, also Block always, is never refused for its scope.
        if decision == "allow" and scope is not None and SCOPES.index(scope) > SCOPES.index(self.max_scope()):
            return 2, "", f"the administrator's policy allows answers up to {self.max_scope()!r}"
        return self.call("approvals", decision, ident, *(["--scope", scope] if scope else []),
                         *(["--name"] if name else []), *(["--every-address"] if every_address else []),
                         *(["--domain", domain] if domain else []), *(["--address"] if address else []),
                         *(["--mirrors"] if mirrors else []),
                         *(["--yes"] if domain and yes else []), *(["--all-of-kind"] if all_of_kind else []),
                         *(["--host", "--keep"] if keep_host else []), *(["--private"] if private else []),
                         *(["--open-only"] if open_only and self.takes_open_only("local") else []), timeout=90)

    def answer_all(self, decision, scope=None, run=None, host="local", ids=None):
        """`sandbox-ai approvals allow|deny --all [--run RUN] [--scope SCOPE] --json` on HOST (this machine: here, else
        over SSH): every open question of the sandbox RUN, else of every sandbox, answered as one by one; (status,
        out, err), out the JSON (answer_report). A host whose sandbox-ai does not know --all says to update it (a
        status 2 and the update to do). Scopes wider than the policy's max_approval_scope are refused here already.
        IDS: only these questions (--only: the ones the human was shown and confirmed; one that came in after stays
        open - the agent makes them at will)."""
        if decision not in ("allow", "deny") or scope not in (*SCOPES, None) or run is not None and not valid_run(run):
            return 2, "", "invalid answer"
        if ids is not None and (not ids or not all(isinstance(i, str) and re.fullmatch(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}", i)
                                                   for i in ids)):
            return 2, "", "invalid answer"
        if decision == "allow" and host == "local" and scope is not None and \
                SCOPES.index(scope) > SCOPES.index(self.max_scope()):
            return 2, "", f"the administrator's policy allows answers up to {self.max_scope()!r}"
        argv = ["approvals", decision, "--all", *(["--run", run] if run else []), *(["--scope", scope] if scope else []),
                *(["--only", ",".join(dict.fromkeys(ids))] if ids is not None else []), "--json"]
        if host == "local":
            return self.call(*argv, timeout=300)
        return self.host_answer(host, argv, timeout=300)

    def block_new(self, run, on=True, host="local"):
        """`sandbox-ai approvals kinds RUN young-packages=deny new-packages=deny pushes=deny --json` (ON: refused without
        a question from now on, the open questions of those kinds answered deny), or =ask (OFF: asked again) on HOST:
        (status, out, err)."""
        if not valid_run(run):
            return 2, "", "invalid sandbox"
        argv = ["approvals", "kinds", run, *[f"{kind}={'deny' if on else 'ask'}" for kind in BLOCK_KINDS], "--json"]
        return self.call(*argv, timeout=120) if host == "local" else self.host_run(host, *argv, timeout=120)

    # -- administrator policy --

    def policy(self):
        """(policy, problem, text, path) of the administrator's policy (/etc/sandbox-ai/policy.json): the
        policy as the launcher reads it ({} without one), why it stops every start (None if it does not),
        the file as it is (for display; None without one)."""
        launcher = self.launcher
        path = Path(getattr(launcher, "POLICY_FILE", "/etc/sandbox-ai/policy.json"))
        try:
            text = path.read_text(errors="replace")[:65536]
        except FileNotFoundError:
            text = None
        except OSError as exc:
            text = f"({exc.strerror})"
        if not hasattr(launcher, "load_policy"):
            return {}, None, text, path
        try:
            return launcher.load_policy(), None, text, path
        except ValueError as exc:
            return {}, str(exc), text, path

    def forbidden(self):
        """{option: forbidden value or None (any use)} of the policy's "forbid" list."""
        return forbidden_of(self.policy()[0])

    def host_policy(self, name):
        """The administrator's policy of host NAME as its launcher applies it (`sandbox-ai policy show --json` there,
        over SSH): {"policy": {...}, "error": why its launcher refuses the file or None, "path": ...}. A slow call:
        only from a background thread. ValueError: no answer, or a sandbox-ai there too old to have the command
        (0.2.76) - such a host's launcher decides at the start."""
        status, out, err = self.host_run(name, "policy", "show", "--json", timeout=60)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("policy"), dict):
            said = (err or out or "").strip()
            if "unknown command 'policy'" in said or "invalid choice: 'policy'" in said:
                from .i18n import tr  # (no Qt)
                raise ValueError(too_old(tr("the sandbox-ai on {host} is too old to tell its policy (0.2.76)",
                                            host=printable(name)), name))
            raise ValueError(said[-300:] or f"exit status {status}")
        return {"policy": data["policy"], "error": data.get("error") if isinstance(data.get("error"), str) else None,
                "path": data.get("path") if isinstance(data.get("path"), str) else None}

    def max_scope(self):
        """The widest answer the policy allows: "once", "run" or "always"."""
        scope = self.policy()[0].get("max_approval_scope", "always")
        return scope if scope in SCOPES else "always"

    def remembered(self):
        """[(project, entry, kind)] of what was allowed or blocked "always" (approvals.remembered: read from
        the file, valid entries only); kind: "host", "tcp", "mcp-request", "privacy-warning", "push-warning",
        "domain", "blocked-host" or
        "blocked-tcp". Older sandbox-ai
        versions lack it: AttributeError."""
        return remembered_rows(self.module("approvals").remembered())

    def approved_signature(self):
        """(mtime, size) of sandbox-ai's file of approvals kept always, None when there is none (or it cannot be
        read): a list of them is read again when it changed."""
        try:
            stat = self.module("approvals").approved_file().stat()
        except (OSError, AttributeError):
            return None
        return stat.st_mtime_ns, stat.st_size

    def kept_always_questions(self):
        """{project: {question ids}} whose answers the project still keeps "always" (approvals.kept_always_questions),
        read again only when its file changed. Older sandbox-ai versions lack it: AttributeError."""
        approvals = self.module("approvals")
        reader = approvals.kept_always_questions
        try:
            stat = approvals.approved_file().stat()
            signature = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            return {}
        cached = getattr(self, "_kept_always", None)
        if cached and cached[0] == signature:
            return cached[1]
        kept = reader()
        self._kept_always = (signature, kept)
        return kept

    def host_remembered(self, name):
        """remembered() of host NAME: `sandbox-ai approvals remembered --json` there, over SSH. ValueError: no
        answer (or a sandbox-ai there too old to list them)."""
        data = self.host_json(name, "approvals", "remembered", "--json", timeout=60)
        if not isinstance(data, dict):
            raise ValueError(f"{name}: not a list of remembered answers")
        return remembered_rows(data)

    def forget_remembered(self, project, entry, host="local"):
        """`sandbox-ai approvals forget PROJECT ENTRY` (on HOST): the project's sandboxes ask again for ENTRY."""
        if not all(isinstance(v, str) and v and "\0" not in v and not v.startswith("-") and len(v) <= 4096
                   for v in (project, entry)):
            return 2, "", "invalid project or entry"
        return self.host_run(host, "approvals", "forget", project, entry, timeout=60)

    def run_log(self, run, record):
        """The newest connections log of the run RUN (record: its run.json), in the default log directory of
        its workspace (a run with --log-dir elsewhere has none here), or None."""
        workspace = record.get("workspace") if isinstance(record, dict) else None
        if not workspace or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", str(run)):
            return None
        directory = Path(self.launcher.default_log_dir(Path(workspace)))
        try:
            logs = sorted(p for p in directory.glob(f"connections-*-{run}.jsonl") if not p.is_symlink())
        except OSError:
            return None
        return logs[-1] if logs else None

    def question_context(self, run, record, question, recent=5):
        """What is already known about QUESTION, for the human (reads the run's log: call it in a thread).
        Nothing is resolved or fetched: the name in a question is the agent's (it may carry data, e.g.
        <secret>.attacker.example), and looking it up before the human allows it would send it out anyway.
        dns: {"name"}; connect: {"address", "port", "protocol", "host" (named by the agent, not verified)};
        both: "recent", the run's last RECENT log records to that address or name, as summary() rows."""
        kind = question.get("kind")
        context = {"kind": kind}
        if kind == "dns":
            name = str(question.get("name", ""))
            context["name"] = name
            wanted = {name}
        elif kind == "connect":
            for key in ("address", "port", "protocol", "host"):
                context[key] = question.get(key)
            wanted = {str(question.get("destination", ""))} | ({str(question["host"])} if question.get("host") else set())
        else:
            return context
        path = self.run_log(run, record)
        records = read_connections(path) if path else []
        matching = [r for r in records if wanted & {str(r.get("destination", "")), str(r.get("host", "")),
                                                    url_host(r.get("url"))}]
        context["recent"] = [summary(r) for r in matching[-recent:]]
        context["log"] = str(path) if path else None
        return context

    # -- devices and limits of a running sandbox (sandbox-ai devices / limits) --

    def devices_added(self, run):
        """The devices added to the running sandbox RUN during its run (devices.added; not those given at the
        start). Older sandbox-ai versions lack it: AttributeError."""
        record = self.runs().get(run)
        return list(self.module("devices").added(record)) if record else []

    def device_check(self, value):
        """(resolved path, notes) of a device for a running sandbox: the launcher's --device checks and the
        administrator's policy (devices.checked_device); ValueError says why it is refused."""
        found = self.module("devices").checked_device(value)
        if len(found) == 3:  # (entries, notes, USB device facts) since 0.1.76: the nodes it gives, then the notes
            entries, notes, _device = found
            paths = [str(entry.get("path")) for entry in entries if isinstance(entry, dict) and entry.get("path")]
            shown = value if not paths or paths == [value] else f"{value} ({', '.join(paths)})"
            return shown, list(notes)
        return found

    def device_candidates(self, root=Path("/dev")):
        """[(path, refused: why or None, note or None)] of the devices under ROOT a sandbox could be given:
        character devices and the directories passed whole (bus/usb, dri, snd), each with the launcher's own
        refusal (DEVICE_REFUSED) or warning (DEVICE_WARN)."""
        launcher = self.launcher
        refused = getattr(launcher, "DEVICE_REFUSED", [])
        warned = getattr(launcher, "DEVICE_WARN", [])
        found = []
        names = list(getattr(launcher, "DEVICE_DIRS", ("bus/usb", "dri", "snd")))
        try:
            for entry in sorted(os.scandir(root), key=lambda e: e.name):
                try:
                    if stat.S_ISCHR(entry.stat(follow_symlinks=False).st_mode):
                        names.append(entry.name)
                except OSError:
                    continue
        except OSError:
            pass
        for below in dict.fromkeys(names):
            if not (root / below).exists():
                continue
            why = next((reason for pattern, reason in refused if re.fullmatch(pattern, below)), None)
            note = next((reason for pattern, reason in warned if re.fullmatch(pattern, below)), None)
            found.append((str(root / below), why, note))
        return found

    def add_device(self, run, path, host="local"):
        """`sandbox-ai devices add RUN PATH` (on HOST): the device until the sandbox ends (own process group)."""
        if not valid_run(run) or not valid_device(path):
            return 2, "", "invalid run or device"
        # (--json: a refusal with its structure, and on success the udev rule of a node your user cannot open as a
        # fix - live_done; live_fixes offers it)
        return live_done(*self.live_run(host, "devices", "add", run, path, timeout=120))

    def remove_device(self, run, path, host="local"):
        """`sandbox-ai devices remove RUN DEVICE` (on HOST): DEVICE a device added during the run, or its id (as
        `devices list --json` gives it)."""
        if not valid_run(run) or not (valid_device(path) or re.fullmatch(r"[0-9]{1,9}", str(path))):
            return 2, "", "invalid run or device"
        return self.host_run(host, "devices", "remove", run, path, timeout=120)

    # -- build toolchains (sandbox-ai toolchain): the store, the signed catalog, a running sandbox's --

    def host_toolchains(self, host="local"):
        """{"installed": [row], "catalog": [row], "signed": bool, "problem": text or None} of HOST: its store
        (`toolchain list --json`) and what the signed catalog offers its machine (`toolchain catalog --json`; not
        read: "problem" says why, the store is listed all the same). HostTooOld: a sandbox-ai without toolchains
        there; ValueError: the store was not read."""
        installed = self.host_json(host, "toolchain", "list", "--json", timeout=60, too_old=True)
        if not isinstance(installed, list):
            raise ValueError("not a list of toolchains")
        rows = [row for row in installed if isinstance(row, dict) and valid_toolchain(row.get("name"))
                and isinstance(row.get("version"), str)]
        catalog, signed, problem, more = [], False, None, {"unverified": 0, "fixes": [], "elsewhere": [], "arch": ""}
        try:
            found = self.host_json(host, "toolchain", "catalog", "--json", timeout=90)
            catalog = [row for row in found.get("toolchains", []) if isinstance(row, dict)
                       and valid_toolchain(row.get("name")) and isinstance(row.get("version"), str)]
            signed = (found.get("signature") or {}).get("state") == "good"
            if not signed:
                problem = printable_text(str((found.get("signature") or {}).get("reason") or "not signed"))[:300]
                # (never silently empty - audit 5 F1: how many it has, and what makes the check possible there)
                more["unverified"] = len(catalog)
                with contextlib.suppress(ValueError):
                    more["fixes"] = checked_fix_plan(json.dumps({"fixes": found.get("signature_fixes") or []}))[
                        "fixes"]
            # (what the catalog has only for other machines: said as that - audit 5 F3)
            more["elsewhere"] = [{"name": item["name"], "arch": [printable(str(a))[:20] for a in item.get("arch")
                                                                 or []][:8]}
                                 for item in found.get("elsewhere") or [] if isinstance(item, dict)
                                 and valid_toolchain(item.get("name"))][:64]
            more["arch"] = printable(str(found.get("arch") or ""))[:20]
        except (ValueError, OSError, AttributeError) as exc:
            problem = error_words(exc)[-300:]
        return {"installed": rows, "catalog": catalog if signed else [], "signed": signed, "problem": problem, **more}

    def toolchains_of_run(self, run, host="local"):
        """[row] of the toolchains of the running sandbox RUN on HOST (`toolchain list --run RUN --json`): "name",
        "version", "source" (start, added), "commands". ValueError: not answered."""
        if not valid_run(run):
            raise ValueError("invalid run")
        data = self.host_json(host, "toolchain", "list", "--run", run, "--json", timeout=60, too_old=True)
        if not isinstance(data, list):
            raise ValueError("not a list of toolchains")
        return [row for row in data if isinstance(row, dict) and valid_toolchain(row.get("name"))]

    def toolchain_add(self, name, host="local", accept=None):
        """`sandbox-ai toolchain add NAME` on HOST: from the signed catalog into its store (a download). ACCEPT: the
        option that accepts the license of one that is built there from its publisher's downloads (a catalog row's
        "terms" "option": --accept-android-sdk-license) - given only after the human said yes to that license."""
        if not valid_toolchain(name):
            return 2, "", "invalid toolchain"
        if accept is not None and accept not in LICENSE_OPTIONS:
            return 2, "", "invalid license option"
        return self.host_run(host, "toolchain", "add", name, *([accept] if accept else []), timeout=3600)

    def toolchain_attach(self, run, name, host="local", offline=False):
        """`sandbox-ai toolchain attach RUN NAME` on HOST: mounted read-only into the running sandbox."""
        if not valid_run(run) or not valid_toolchain(name):
            return 2, "", "invalid run or toolchain"
        return self.live_run(host, "toolchain", "attach", run, name, *(["--offline"] if offline else []), timeout=300)

    def toolchain_detach(self, run, name, host="local", force=False):
        """`sandbox-ai toolchain detach RUN NAME [--force]` on HOST."""
        if not valid_run(run) or not valid_toolchain(name):
            return 2, "", "invalid run or toolchain"
        return self.host_run(host, "toolchain", "detach", run, name, *(["--force"] if force else []), timeout=150)

    def host_devices_added(self, host, run):
        """[(id, what)] of the devices added to the running sandbox RUN on HOST during its run and not removed
        (`sandbox-ai devices list RUN --json` there): what a removal is chosen from. ValueError: not answered."""
        if not valid_run(run):
            raise ValueError("invalid run")
        data = self.host_json(host, "devices", "list", run, "--json", timeout=60)
        if not isinstance(data, list):
            raise ValueError("not a list of devices")
        found = []
        for entry in data:
            if not isinstance(entry, dict) or entry.get("source") != "added" or entry.get("state") == "removed" or \
                    not re.fullmatch(r"[0-9]{1,9}", str(entry.get("id"))):
                continue
            nodes = [printable(n)[:200] for n in entry.get("nodes") or [] if isinstance(n, str)][:10]
            what = printable(entry.get("value"))[:200] if isinstance(entry.get("value"), str) else "?"
            found.append((str(entry["id"]), f"{what} ({', '.join(nodes)})" if nodes else what))
        return found

    def device_scan(self, host="local"):
        """The devices of HOST a sandbox could be given (`sandbox-ai devices scan --json` there, over SSH for another
        host - never this machine's for a host): [{"kind", "value", "option", "label", "nodes", "usb", "links",
        "refused", "note"}], every text escaped, every value one --device or --gpu takes. ValueError: not answered (an
        older sandbox-ai there: DeviceScanMissing)."""
        status, out, err = self.host_run(host, "devices", "scan", "--json", timeout=60)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            text = (err or out).strip()
            if status != 0 and re.search(r"invalid choice: '?scan'?", text):
                raise DeviceScanMissing(text[-300:]) from None
            raise ValueError(text[-500:] or f"exit status {status}") from None
        entries = data.get("devices") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise ValueError("not a list of devices")
        found = []
        for entry in entries[:DEVICE_SCAN_LIMIT]:
            if not isinstance(entry, dict) or entry.get("kind") not in DEVICE_SCAN_KINDS or \
                    not isinstance(entry.get("value"), str):
                continue
            option = "--gpu" if entry.get("option") == "--gpu" else "--device"
            value = entry["value"]
            if (option == "--gpu" and value not in GPU_KINDS) or (option == "--device" and not valid_device(value)):
                continue
            text = {key: printable(entry[key])[:500] if isinstance(entry.get(key), str) else None
                    for key in ("label", "usb", "product", "refused", "note")}
            found.append({"kind": entry["kind"], "value": value, "option": option,
                          "label": text["label"] or value, "usb": text["usb"], "product": text["product"],
                          "refused": text["refused"], "note": text["note"],
                          "nodes": [printable(n)[:300] for n in entry.get("nodes") or [] if isinstance(n, str)][:16],
                          "links": [printable(n)[:300] for n in entry.get("links") or [] if isinstance(n, str)][:8]})
        return found

    def devices_listed(self, run, host="local"):
        """The devices of the running sandbox RUN on HOST, given at the start or added (`sandbox-ai devices list RUN
        --json` there): [{"id", "value", "source", "state", "nodes", "device"}], the text escaped. ValueError: not
        answered."""
        if not valid_run(run):
            raise ValueError("invalid run")
        data = self.host_json(host, "devices", "list", run, "--json", timeout=60)
        if not isinstance(data, list):
            raise ValueError("not a list of devices")
        found = []
        for entry in data[:DEVICE_SCAN_LIMIT]:
            if not isinstance(entry, dict):
                continue
            device = entry.get("device") if isinstance(entry.get("device"), dict) else {}
            found.append({"id": str(entry.get("id")) if re.fullmatch(r"[0-9]{1,9}", str(entry.get("id"))) else None,
                          "value": printable(entry.get("value"))[:300] if isinstance(entry.get("value"), str) else "",
                          "source": "added" if entry.get("source") == "added" else "start",
                          "state": printable(entry.get("state"))[:40] if isinstance(entry.get("state"), str) else "",
                          "nodes": [printable(n)[:300] for n in entry.get("nodes") or [] if isinstance(n, str)][:16],
                          "usb": printable(device.get("usb"))[:20] if isinstance(device.get("usb"), str) else None,
                          "product": printable(device.get("product"))[:100] if isinstance(device.get("product"), str)
                          else None})
        return found

    def host_workspaces(self, host, run):
        """The workspaces of the running sandbox RUN on HOST (`sandbox-ai workspace list RUN --json` there), as
        workspaces() gives this machine's: [{host, sandbox, mode, source, note}], the text fields escaped. ValueError:
        not answered."""
        if not valid_run(run):
            raise ValueError("invalid run")
        data = self.host_json(host, "workspace", "list", run, "--json", timeout=60)
        if not isinstance(data, list):
            raise ValueError("not a list of workspaces")
        return [{**{key: printable(entry[key])[:1000] for key in ("host", "sandbox", "mode", "source", "note",
                                                                  "remote")
                    if isinstance(entry.get(key), str)},
                 **({"kind": entry["kind"]} if entry.get("kind") in ("dir", "file") else {}),
                 **({"named": entry["named"]} if isinstance(entry.get("named"), bool) else {})}
                for entry in data if isinstance(entry, dict)]

    # -- workspaces of a running sandbox (sandbox-ai workspace) --

    def workspaces(self, run):
        """The workspaces of the running sandbox RUN: [{host, sandbox, mode, source ("start" or "added"), kept,
        since}] (workspaces.listing). Older sandbox-ai versions lack it: AttributeError (or ImportError)."""
        record = self.runs().get(run)
        return list(self.module("workspaces").listing(record)) if record else []

    def add_workspace(self, run, directory, read_only=False, name=None, host="local"):
        """`sandbox-ai workspace add RUN DIR|FILE [--ro] [--name NAME]`: a folder (or one regular file) at
        /workspaces/NAME until the sandbox ends (a folder is kept for a restart of a session; NAME with it). The
        launcher does every check of a start (scope, private places, the policy). DIRECTORY may be a folder of
        another machine (sshfs://...: remote_source.valid_source): that host mounts it with sshfs first."""
        if not valid_run(run) or not (valid_directory(directory) or valid_remote(directory)):
            return 2, "", "invalid run or directory"
        if name and not valid_workspace_name(name):
            return 2, "", "invalid workspace name"
        try:
            self.require_options(host, ("workspace", "add"), ["--name"] if name else [])
        except HostTooOld as exc:
            return 2, "", str(exc)
        return self.live_run(host, "workspace", "add", run, str(directory), *(["--ro"] if read_only else []),
                             *([f"--name={name}"] if name else []), timeout=120)

    def remove_workspace(self, run, value, force=False, host="local"):
        """`sandbox-ai workspace remove RUN DIR|NAME [--force]`: refused while a process in the sandbox uses it,
        unless FORCE (detached lazily)."""
        if not valid_run(run) or not valid_directory(value) and not valid_remote(value) and \
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", str(value)):
            return 2, "", "invalid run or workspace"
        return self.host_run(host, "workspace", "remove", run, str(value), *(["--force"] if force else []),
                             timeout=120)

    def set_limits(self, run, memory=None, cpus=None, pids=None, host="local", swap=None, keep=False):
        """`sandbox-ai limits RUN --memory/--swap/--cpus/--pids` (a value of "none": no limit; --swap 0: no swap) for
        the rest of the run, with KEEP (--keep) for its later starts too. A host whose sandbox-ai has no --swap yet
        (before 0.2.91) or no --keep (before 0.2.92) is said so, with its update (HostTooOld), not its "unrecognized
        arguments"."""
        if not valid_run(run):
            return 2, "", "invalid run"
        argv = []
        for option, value in (("--memory", memory), ("--swap", swap), ("--cpus", cpus), ("--pids", pids)):
            if value not in (None, ""):
                if not re.fullmatch(r"none|[0-9]+(\.[0-9]+)?[kmgtKMGT]?", str(value)):
                    return 2, "", f"invalid value for {option}: {value}"
                argv += [option, str(value)]
        if not argv:
            return 2, "", "nothing to change"
        try:
            self.require_options(host, ("limits",), [*(["--swap"] if swap not in (None, "") else []),
                                                     *(["--keep"] if keep else [])])
        except HostTooOld as exc:
            return 2, "", str(exc)
        return self.host_run(host, "limits", run, *argv, *(["--keep"] if keep else []), timeout=120)

    def run_for(self, workspace):
        """The name of a running sandbox whose main workspace is WORKSPACE, or None."""
        if not workspace:
            return None
        real = os.path.realpath(os.path.expanduser(str(workspace)))
        try:
            runs = self.runs()
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.run_for failed (went on without it)", _exc)
            return None
        return next((name for name, record in runs.items()
                     if os.path.realpath(str(record.get("workspace", ""))) == real), None)

    # -- every sandbox-ai instance of this account --

    def net_options(self, command="allow"):
        """The option strings `sandbox-ai net COMMAND` takes in this installation (--dns, --allow-host-port and the
        --git-token-* logins came in later versions)."""
        try:
            parser = self.module("net").parser()
        except Exception as _exc:  # noqa: BLE001 - an old or damaged installation
            applog.swallowed("backend", "SandboxAI.net_options: an old or damaged installation", _exc)
            return set()
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction) and command in action.choices:
                return {option for sub in action.choices[command]._actions for option in sub.option_strings}
        return set()

    def net_commands(self):
        """The subcommands of `sandbox-ai net` this installation has (e.g. "stop" since the app's 0.2 era)."""
        try:
            parser = self.module("net").parser()
        except Exception as _exc:  # noqa: BLE001 - an old or damaged installation: nothing beyond what it lists
            applog.swallowed("backend", "SandboxAI.net_commands: an old or damaged installation: nothing beyond…", _exc)
            return set()
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                return set(action.choices)
        return set()

    def foreground_start(self, name, ident=None):
        """True if the kept start NAME runs (or ran) in the foreground of its own terminal (--no-tmux, a task):
        no tmux, nothing to attach to. False when sandbox-ai cannot say (older versions: every session had tmux).
        IDENT: its id when known (session_ids): its own record is read, not every start's to find it by name."""
        try:
            sessions = self.module("sessions")
            if ident and valid_run(ident):
                return bool(sessions.foreground(self.session_record(sessions, ident)))
            return bool(sessions.foreground(sessions.load(sessions.resolve(name))))
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai, or a damaged start: as before
            applog.swallowed("backend", "SandboxAI.foreground_start: an older sandbox-ai, or a damaged start: a…", _exc)
            return False

    def instances(self, proc=Path("/proc")):
        """Every sandbox-ai instance running on this account, and every session (also stopped ones), as
        [Instance]: the run registry (`sandbox-ai net list`: one-off runs, sessions and MCP servers that run,
        whoever started them - the command line, another copy of the app, a script), the named sessions
        (sessions.rows), the MCP servers whose supervisor runs, and launcher processes of this user that
        have not registered (yet: a sandbox being set up, or a sandbox-ai too old to register). Read with
        sandbox-ai's own modules and /proc; nothing is started or signalled."""
        problems = []
        LOOK.orphans = {}  # (the runs whose launcher is gone and whose pod runs: an orphaned session's browser)
        try:
            runs = self.runs()
        except Exception as exc:  # noqa: BLE001 - the page shows what it can, and why
            runs, problems = {}, problems + [str(exc)]
        try:
            rows = self.sessions()
        except Exception as exc:  # noqa: BLE001
            rows, problems = [], problems + [str(exc)]
        try:
            mcp = self.module("mcp")
            servers = {}
            for name in sorted(mcp.definitions()):
                # Its running instances: NAME, and NAME.HASH of the starts with limits of their own (--mcp-limits).
                running = mcp.instances(name) if hasattr(mcp, "instances") else \
                    [name] if mcp.status(name) == "running" else []
                servers.update({instance: mcp.load_state(instance) for instance in running})
        except Exception as exc:  # noqa: BLE001 - e.g. a damaged mcp.json
            servers, problems = {}, problems + [str(exc)]
        kept = self.__dict__.get("_session_records")
        try:
            ids = self.session_ids()
        except Exception as _exc:  # noqa: BLE001 - keyed by name then (an older sandbox-ai)
            applog.swallowed("backend", "SandboxAI.instances: keyed by name then (an older sandbox-ai)", _exc)
            ids = {}
        # What session_ids read just now (never an earlier look's), for this look's rows: session_record, on this
        # thread only.
        read = self.__dict__.get("_session_records")
        LOOK.records = read if ids and read is not kept and isinstance(read, dict) else {}
        try:
            return self.instances_found(runs, rows, servers, ids, problems, proc)
        finally:
            LOOK.records = LOOK.orphans = None

    def instances_found(self, runs, rows, servers, ids, problems, proc):
        """instances(), once read: the rows of every start, MCP server and launcher (LOOK.records: this look's)."""
        found = []
        by_session = runs_of_starts(runs, ids)
        sizes = self.storage_sizes()  # (each start's size at the last storage check: the Size column)
        used = set()
        for row in rows:
            name, agent, engine, state, workspace, created = (list(row) + [""] * 6)[:6]
            run = by_session.get(name)
            record = runs.get(run, {}) if run else {}
            used.add(run)
            ident = ids.get(name, name)  # its directory: a renamed session keeps its row and its tab
            if not run:  # not running: what it keeps for its later starts (start_tree.reached: "mcp")
                record = {"mcp": self.session_servers(ident)}
                if state == "stopped":  # how its last run ended (a failed one keeps its tab: ui.sync_tabs)
                    status = self.session_exit(ident)
                    if status is not None:
                        record["status"] = status
            if state == "running":  # its terminal there yet, still starting, or none (terminal_state)
                record = {**record, **self.session_terminal(ident)}
            elif state in ("paused", "stopped", "orphaned"):
                # whose pause: a canary's is resumed only by the human's answer (canary_pause) - also after a stop,
                # which leaves the canary's mark on the start (listed "stopped; a canary had paused it")
                with contextlib.suppress(Exception):
                    record = {**record, **paused_by(self.module("sessions").session_dir(ident))}
                if state == "orphaned":  # (whether a resume continues it: its HOME kept - list --json "keep")
                    with contextlib.suppress(Exception):  # (a record that cannot be read: no keep, Resume stays off - never the whole list lost)
                        sessions = self.module("sessions")
                        record = {**record, "keep": bool(sessions.keeps_home(self.session_record(sessions, ident)))}
                    browser = self.orphan_browser(name, ids)  # (its browser on: it can be opened again, as there)
                    if browser is not None:
                        record = {**record, "browser": browser}
            if isinstance(sizes.get(ident), dict):
                record = {**record, "storage": sizes[ident]}
            found.append(Instance("session", f"session:{ident}", name, run=run, session=name, project=workspace,
                                  agent=agent, backend=engine, started=record.get("started") or created, state=state,
                                  proxy=record.get("proxy") if run else None, pid=record.get("pid"), record=record,
                                  foreground=self.foreground_start(name, ids.get(name)), ident=ident,
                                  created=created if isinstance(created, str) else ""))
        by_pid = {record.get("pid"): run for run, record in runs.items()
                  if isinstance(record, dict) and record.get("kind") == "mcp" and record.get("pid")}
        for name, state in servers.items():
            # Its run: mcp-NAME with Podman; with Bubblewrap the launcher names it AGENT-xxxx, found by its PID (as
            # sandbox-ai list finds it): never a "run" of its own beside the server, with a tab of its own.
            run = f"mcp-{name}" if f"mcp-{name}" in runs else by_pid.get(state.get("pid")) if state.get("pid") else None
            record = dict(runs.get(run, {})) if run else {}
            used.add(run)
            # Whom it was started for (mcp.json, since 0.1.78): the Sessions page shows it below that start
            # (start_tree.owners); "owner_recorded": the key is there (None: started on its own).
            record.update({"started_for": state.get("started_for"), "owner_recorded": "started_for" in state})
            found.append(Instance("mcp", f"mcp:{name}", name, run=run, mcp=name, project=record.get("workspace", ""),
                                  agent="mcp", backend=state.get("backend") or record.get("backend", ""),
                                  started=state.get("started") or record.get("started", ""), state="running",
                                  proxy=record.get("proxy") if run else None, pid=state.get("pid"), record=record))
        for name, record in runs.items():
            if name in used:
                continue
            session = session_of(record)
            kind = "session" if session else "mcp" if name.startswith("mcp-") or record.get("kind") == "mcp" else "run"
            server = (name[4:] if name.startswith("mcp-") else name) if kind == "mcp" else None
            found.append(Instance(kind, f"run:{name}", session or server or name, run=name,
                                  session=session, mcp=server,
                                  project=record.get("workspace", ""), agent=record.get("agent", ""),
                                  backend=record.get("backend", ""), started=record.get("started", ""),
                                  state=run_state(record), proxy=record.get("proxy"), pid=record.get("pid"),
                                  record={**record, **paused_by(record.get("directory"))}
                                  if run_state(record) == "paused" else record))
        known = {str(i.pid) for i in found if i.pid} | {str(state.get("pid")) for state in servers.values()}
        info = self.procinfo()
        for pid, agent, argv, cwd in launcher_processes(self.agents, proc, info):
            if str(pid) in known:
                continue
            paths = paths_from_options(self.launcher, argv, cwd)
            project = paths["workspaces"][0] if paths["workspaces"] else cwd
            options = argv[:argv.index("--")] if "--" in argv else argv
            # An MCP server's (or a helper's) launcher that has not registered yet: it belongs to the start that is
            # starting it (start_tree.owners, by the time).
            server = any(o == "--mcp-socket-dir" or o.startswith("--mcp-socket-dir=") for o in options)
            found.append(Instance("unregistered", f"pid:{pid}", f"pid {pid}", project=project or "", agent=agent,
                                  backend=option_value(argv, "--backend") or "",
                                  started=process_started(pid, proc, info) or "",
                                  state="starting", pid=pid, record={"mcp_server": True} if server else None))
        self.add_team_leads(found)
        return found, problems

    def add_team_leads(self, found):
        """The members of a team (sandbox-ai team: a start that reaches the board team-NAME) learn their lead's
        start ("lead" in their record, as sandbox-ai list --json says it): the Sessions page shows them below it,
        and they open no tab of their own. Read from the team's record; nothing for the lead itself, or when there
        is no record (an older sandbox-ai, a damaged one)."""
        leads = {}
        for instance in found:
            if instance.kind not in ("session", "run") or not isinstance(instance.record, dict):
                continue
            record = instance.record
            names = [n for key in ("mcp_servers", "mcp") for n in (record.get(key) if isinstance(record.get(key), list)
                                                                   else [])]
            for name in dict.fromkeys(n for n in names if isinstance(n, str) and n.startswith("team-")):
                team = name[len("team-"):]
                if team not in leads:
                    try:
                        data = self.module("team").load(team)
                        leads[team] = f"{team}-{data['lead']}"
                    except Exception as _exc:  # noqa: BLE001
                        # (no team of that name, a damaged record, an older sandbox-ai)
                        applog.swallowed("backend", "SandboxAI.add_team_leads: no team of that name, a damaged …", _exc)
                        leads[team] = None
                lead = leads[team]
                if lead and lead != instance.name and instance.name.startswith(f"{team}-"):
                    instance.record = {**record, "lead": lead}
                    break

    def stop_run(self, run):
        """`sandbox-ai net stop RUN`: SIGTERM to the launcher of a one-off run, which cleans up and ends."""
        if not valid_run(run):
            return 2, "", "invalid run"
        return self.call("net", "stop", run, timeout=90)

    def stop_mcp(self, name):
        if not valid_run(name):
            return 2, "", "invalid name"
        return self.call("mcp", "stop", name, timeout=300)

    # -- the kill switch (sandbox-ai net cut) --

    def cut_supported(self):
        """Whether this sandbox-ai has the kill switch (sandbox-ai net cut, 0.1.94)."""
        return "cut" in self.net_commands()

    def cut_run(self, run, mode, host="local"):
        """`sandbox-ai net cut RUN MODE --json` on HOST (the run with its MCP servers, helpers and team): (status,
        out, err); the JSON report on stdout says each run's result (cut_report)."""
        if not valid_run(run) or mode not in CUT_MODES:
            return 2, "", "invalid run or mode"
        return self.host_run(host, "net", "cut", run, mode, "--json", timeout=CUT_WAIT)

    # -- the security mode of a running sandbox (sandbox-ai mode) --

    def mode_show(self, run, host="local"):
        """`sandbox-ai mode RUN --json` on HOST: {"name", "mode", "started", "changed", "floor", "live", "live_why",
        "restartable", "restart_why", "pending", "modes": [{"name", "summary", "direction", "refused"}]} - the mode
        now, the mode of its start, and what it can change to. ValueError says why not (mode_answer)."""
        if not valid_run(run):
            raise ValueError("invalid run")
        return mode_answer(self.host_run(host, "mode", run, "--json", timeout=MODE_WAIT), host)

    def mode_plan(self, run, mode, host="local"):
        """`sandbox-ai mode RUN MODE --dry-run --json` on HOST: the change as it would be (nothing is changed) -
        {"was", "mode", "direction", "refused", "confirm", "opens", "closes", "reset", "live", "restart", "drop",
        "can_live", "live_why", "can_restart", "restart_why"}; sandbox/mode_cmd.py describes each. ValueError says why
        there is no plan."""
        if not valid_run(run) or mode not in MODE_NAMES:
            raise ValueError("invalid run or mode")
        return mode_answer(self.host_run(host, "mode", run, mode, "--dry-run", "--json", timeout=MODE_WAIT), host)

    def mode_set(self, run, mode, restart=False, drop=(), host="local", again=()):
        """`sandbox-ai mode RUN MODE --yes [--restart [--drop-option NAME ...] [AGAIN]] --json` on HOST: the change made -
        the part that holds at once, and with RESTART the start again with the mode kept in its options (DROP: saved
        options left out, those the new mode refuses; AGAIN: the answer about what the run released for the run,
        again_args). The answer as mode_plan's, with "applied": {"live",
        "restart"}, "restart_error" and "notes". The human's yes is the caller's to get first (a laxer mode opens
        something: ModeDialog). ValueError says why nothing was done."""
        if not valid_run(run) or mode not in MODE_NAMES:
            raise ValueError("invalid run or mode")
        drops = [str(name) for name in drop if re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}(=.{1,500})?", str(name))]
        extra = ["--restart", *[part for name in drops for part in ("--drop-option", name)], *again_args(again)] \
            if restart else []
        return mode_answer(self.host_run(host, "mode", run, mode, "--yes", *extra, "--json",
                                         timeout=MODE_RESTART_WAIT if restart else MODE_WAIT), host,
                           refusals=True)

    def pentest_set(self, run, on, host="local", restart=False):
        """`sandbox-ai pentest RUN on|off [--yes] [--restart] --json` on HOST (sandbox/pentest_mode.py): Pentest Mode
        switched on (every restriction lifted while it runs) or off (what the run had before) - {"on", "held":
        [{"what", "why"}], "restart": [{"key", "text"}] what waits for a restart, "applied": {"live", "restart"},
        "restart_error", "refused"}. The human's yes is the caller's to get first. ValueError says why nothing was done."""
        if not valid_run(run) or not isinstance(on, bool):
            raise ValueError("invalid run")
        return mode_answer(self.host_run(host, "pentest", run, "on" if on else "off", *(["--yes"] if on else []),
                                         *(["--restart"] if restart else []), "--json",
                                         timeout=MODE_RESTART_WAIT if restart else MODE_WAIT), host, refusals=True)

    def cut_every_host(self, mode):
        """The emergency stop (MODE "all") or Lift every cut ("off") on this machine and on every host of `sandbox-ai
        hosts`, the hosts read afresh (not what a page saw last: right after the start it has seen none). A list of
        hosts that cannot be read is said as the result of "hosts" (this machine is cut all the same)."""
        try:
            hosts, problem = list(self.remote_hosts()), None
        except Exception as exc:  # noqa: BLE001 - this machine is cut regardless; the list's failure is said
            hosts, problem = [], str(exc) or type(exc).__name__
        found = self.cut_everywhere(mode, ["local", *hosts])
        if problem is not None:
            found["sandbox-ai hosts"] = (1, "", f"the list of hosts could not be read: {problem}")
        return found

    def cut_everywhere(self, mode, hosts=("local",)):
        """`sandbox-ai net cut --all-runs MODE --json` on each of HOSTS at once (the emergency stop must not wait for
        one host after another): {host: (status, out, err)}; a host that fails or does not answer says so."""
        if mode not in CUT_MODES:
            raise ValueError("invalid mode")
        found, threads = {}, []

        def one(host):
            try:
                found[host] = self.host_run(host, "net", "cut", "--all-runs", mode, "--json", timeout=CUT_WAIT)
            except Exception as exc:  # noqa: BLE001 - one host's failure is its own result
                found[host] = (1, "", str(exc))
        for host in dict.fromkeys(hosts):
            thread = threading.Thread(target=one, args=(host,), daemon=True)
            thread.start()
            threads.append((host, thread))
        for host, thread in threads:
            thread.join(CUT_WAIT + 30)
            found.setdefault(host, (124, "", "no answer in time"))
        return found

    def host_connection_records(self, host, source, count=300):
        """The newest COUNT records of the newest connection log of SOURCE on HOST as its proxy recorded them - request,
        answer, the TLS proxy's debug record (`sandbox-ai logs SOURCE --connections --parsed -n COUNT` there): what
        the Connections page shows of a chosen request. SOURCE: the arguments of `sandbox-ai activity` (a run,
        --session NAME, --log-dir DIR, --project DIR). ValueError: not answered."""
        source = list(source)
        if len(source) == 2 and source[0] == "--project" and valid_directory(source[1]):
            where = [f"--project={source[1]}"]
        elif len(source) == 2 and source[0] == "--log-dir" and valid_directory(source[1]):
            where = [source[1]]
        elif source and valid_run(source[-1]) and (len(source) == 1 or source[:-1] == ["--session"]):
            where = [source[-1]]
        else:
            raise ValueError("a start, a session, a log folder or a project folder")
        status, out, err = self.host_run(host, "logs", *where, "--connections", "--parsed", "-n", str(int(count)),
                                         timeout=150, limit=64 << 20)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        records = []
        for line in out.splitlines():
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict):
                records.append(record)
        return records

    def trust_project(self, review):
        """Trust exactly the bytes shown in REVIEW (if the file changed since, the launcher refuses it)."""
        if review.problems:
            raise ValueError("this configuration cannot be used: " + "; ".join(review.problems))
        self.launcher.trust_config(review.path, digest=review.digest)
        keep_trusted_copy(review.data)

    # what runs and has an update (sandbox-ai outdated): Settings › Updates, the status line, the Hosts page
    def has_outdated(self):
        return (self.directory / "outdated.py").is_file()

    def outdated(self, host="local", refresh=False, check=False, only=None):
        """`sandbox-ai outdated --json` on HOST ([--refresh]: the catalogs read now; [--check]: the background run -
        read at most every 6 hours, each mode's notice, an update of mode auto in its window; ONLY: [--only=KINDS]):
        outdated_data of what it printed. ValueError: not answered; HostTooOld: HOST has no --only yet."""
        self.require_options(host, ("outdated",), ["--only"] if only else [])
        args = ["outdated", "--json", *(["--refresh"] if refresh else ["--check"] if check else []), *only_words(only)]
        return outdated_data(self.host_json(host, *args, timeout=900 if refresh or check else 180))

    def outdated_update(self, host="local", restart=False, only=None):
        """`sandbox-ai outdated --update --yes --json [--restart] [--only=KINDS]` on HOST, asked first:
        what runs and has an update taken now, each image listed built again (minutes each: what the builds say comes
        on standard error - shown inside watching()). (outdated_data of the list read again, with "done"; [error]);
        ValueError when it printed nothing."""
        self.require_options(host, ("outdated",), ["--only"] if only else [])
        # (--background: a process of its own there, only followed by this call - a closed window, the app ended or
        # an ssh that dropped never end it; open_outdated follows it again. A host before it: as before)
        status, out, err = self.host_run(host, "outdated", "--update", "--yes", "--json", *only_words(only),
                                         *(["--restart"] if restart else []),
                                         *(["--background"] if self.knows_outdated_follow(host) else []),
                                         timeout=OUTDATED_UPDATE_SECONDS)
        return self.outdated_done(status, out, err)

    def knows_outdated_follow(self, host="local"):
        """True when HOST's sandbox-ai runs an update in the background and follows one (outdated --background,
        --follow): this machine's always; a host whose help cannot be read: False (sent as before)."""
        if host == "local":
            return True
        try:
            return {"--background", "--follow", "--stop"} <= self.host_command_options(host, "outdated")
        except Exception as _exc:  # noqa: BLE001 - not answered: the update goes as before
            applog.swallowed("backend", "SandboxAI.knows_outdated_follow: not answered: the update goes as before", _exc)
            return False

    def outdated_follow(self, host="local"):
        """`sandbox-ai outdated --follow --json` on HOST: the update that runs there (another window's, the app's
        before a restart, a terminal's) followed to its end - what it says on standard error (watching()), then as
        outdated_update: (outdated_data with "done", [error])."""
        status, out, err = self.host_run(host, "outdated", "--follow", "--json", timeout=OUTDATED_UPDATE_SECONDS)
        return self.outdated_done(status, out, err)

    def outdated_stop(self, host="local"):
        """`sandbox-ai outdated --stop --json` on HOST: the update that runs there in the background ended (Cancel)."""
        status, out, err = self.host_run(host, "outdated", "--stop", "--json", timeout=120)
        if status != 0:
            raise ValueError(printable_text((err or out).strip()[-600:] or f"exit status {status}"))

    def outdated_done(self, status, out, err):
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}")) from None
        done = data.get("done") if isinstance(data, dict) and isinstance(data.get("done"), dict) else {}
        return outdated_data(data), [printable_text(str(e))[:600] for e in done.get("errors") or []]

    # --- the MCP tool definitions pinned per project (sandbox-ai mcp tools): listed, shown, re-pinned, forgotten ---

    def mcp_tool_pins(self, host="local"):
        """The MCP tool definitions pinned for every project on HOST (`sandbox-ai mcp tools --all --json`): [{"project",
        "server", "tools", "pinned", "how", "seen", "differs"}]. ValueError: not answered."""
        status, out, err = self.host_run(host, "mcp", "tools", "--all", "--json", timeout=60)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, list):
            text = (err or out).strip()
            raise ValueError(printable_text(said_fix.ending(text, f"exit status {status}"))[:1500])
        return [entry for entry in data if isinstance(entry, dict) and isinstance(entry.get("server"), str)
                and re.fullmatch(MCP_NAME, entry["server"])]

    def mcp_tool_pin(self, project, server, host="local"):
        """SERVER's pin for PROJECT with the list seen last and how it differs (`mcp tools NAME --project DIR --json`):
        {"server", "pinned", "how", "tools": {name: {"digest", "definition"}}, "seen", "changes"} or None."""
        status, out, err = self.host_run(host, "mcp", "tools", self.pin_server(server), "--json",
                                         f"--project={self.pin_project(project)}", timeout=60)
        try:
            data = json.loads(out) if status == 0 else ValueError
        except (ValueError, RecursionError):
            data = ValueError
        if data is ValueError or not (data is None or isinstance(data, dict)):
            text = (err or out).strip()
            raise ValueError(printable_text(said_fix.ending(text, f"exit status {status}"))[:1500])
        return data

    def mcp_pin_change(self, project, server, action, host="local", force=False):
        """Re-pin SERVER for PROJECT to the list seen last (ACTION "repin"; asked first: mcp-pin-repin; FORCE: even
        with findings of the hidden-text checker, asked first: mcp-pin-findings) or drop its pin (ACTION "forget";
        asked first: mcp-pin-forget) on HOST. PinFindings: refused for findings; ValueError: refused (its words)."""
        if action not in ("repin", "forget") or force and action != "repin":
            raise ValueError("re-pin or forget")
        status, out, err = self.host_run(host, "mcp", "tools", self.pin_server(server), f"--{action}",
                                         *(["--force"] if force else []), "--json",
                                         f"--project={self.pin_project(project)}", timeout=60)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if status != 0 and isinstance(data, dict) and data.get("pinned") is False and \
                isinstance(data.get("findings"), list):
            raise PinFindings(data["findings"])
        if status != 0:
            data = None
        if not isinstance(data, dict):
            text = (err or out).strip()
            raise ValueError(printable_text("\n".join(text.splitlines()[-12:]) if text else f"exit status {status}")
                             [:2000])
        return data

    @staticmethod
    def pin_server(server):
        if not isinstance(server, str) or not re.fullmatch(MCP_NAME, server):
            raise ValueError("invalid MCP server name")
        return server

    @staticmethod
    def pin_project(project):
        if not absolute_line(project):
            raise ValueError("a project is an absolute folder")
        return project
