"""A part of backend.py (see BACKEND_PARTS: the parts run in its namespace, in order). The third part of SandboxAI:
launching, host variants of the commands, DNS lists, notices, updates, schedules, teams, agents, browser, MCP and
LLM on hosts."""
from __future__ import annotations


class SandboxAIFeatures:
    """Launching and the host variants of the commands, DNS lists, notices, updates, schedules, teams, agents, browser, MCP and LLM of SandboxAI."""

    # -- actions --

    def knows_option(self, option):
        """Whether this machine's launcher takes OPTION (hidden ones too)."""
        return any(option in action.option_strings for action in self.parser_actions())

    def as_given(self, argv):
        """ARGV (a start's options on this machine) with --workspaces-as-given when it names its workspace: the
        workspace chosen in the app is the main one, never a directory with a .sandbox-ai.json the app itself runs
        in (sandbox-ai 0.1.78 makes that one /work otherwise). Not for another host, whose older sandbox-ai may not
        know the option; not when this machine's launcher does not either."""
        argv = list(argv)
        names_workspace = any(word == "--workspace" or word.startswith("--workspace=") for word in argv)
        if names_workspace and AS_GIVEN not in argv and self.knows_option(AS_GIVEN):
            argv.append(AS_GIVEN)
        return argv

    def launch_argv(self, agent, argv, agent_args=(), session=None):
        """The sandbox-ai command line for a start on this machine."""
        extra = ["--session", session] if session else []
        return self.command(agent, *self.as_given(argv), *extra, *(["--", *agent_args] if agent_args else []))

    def dry_run_argv(self, agent, argv):
        return self.command(agent, *self.as_given(argv), "--dry-run")

    def dry_run(self, agent, argv):
        """(plan or None, error text) of a dry run with these options (blocking; the window uses
        dry_run_argv with AsyncCommand and parse_dry_run)."""
        return parse_dry_run(*self.call(agent, *self.as_given(argv), "--dry-run", timeout=60))

    def in_terminal(self, argv, title="sandbox-ai"):
        """argv that runs ARGV in a new terminal window, or None if no terminal emulator is known."""
        preferred = os.environ.get("SANDBOX_AI_TERMINAL")
        # The window stays open after the end, so that a message or an error can be read.
        script = f"{shlex.join(argv)}; status=$?; echo; echo \"[sandbox-ai: exit status $status, press Enter]\"; read _"
        if sys.platform == "darwin":
            return mac_terminal(script, iterm=(preferred or "").lower() in ("iterm", "iterm2", "iterm.app"))
        terminals = ([(preferred, ["-e"])] if preferred else []) + list(TERMINALS)
        for program, before in terminals:
            if program and shutil.which(program):
                if Path(program).name in ONE_ARGUMENT_TERMINALS:  # -e takes the whole command as one string
                    return [program, *before, shlex.join(["sh", "-c", script])]
                return [program, *before, "sh", "-c", script]
        return None

    # == command-line parity on every host (Manage pages, Activity, Statistics, Teams): the parity agent's section ==
    # Each method runs `sandbox-ai ...` on this machine ("local") or a host of `sandbox-ai hosts` (over SSH, through
    # host_run, host_json or host_command); values that go back as arguments are checked first and never read as an
    # option (a "--" before them where the command takes one). Secrets: names only; a value goes on standard input.

    def host_command(self, name, *args):
        """argv of `sandbox-ai ARGS` on host NAME without a terminal (for AsyncCommand, Task and QProcess): this
        machine's sandbox-ai for "local", else `sandbox-ai hosts run NAME -- ARGS` (standard input goes on to ssh)."""
        no_empty_command(args)
        if name == "local":
            return self.command(*args)
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name):
            raise ValueError("invalid host")
        return self.command("hosts", "run", name, "--", *args)

    def host_listing(self, name, *command, timeout=60):
        """[dict] of `sandbox-ai COMMAND --json` on host NAME. ValueError: not answered, or not a list."""
        data = self.host_json(name, *command, "--json", timeout=timeout)
        if not isinstance(data, list):
            raise ValueError("not a list")
        return [entry for entry in data if isinstance(entry, dict)]

    def host_vpn_profiles(self, name):
        if name == "local":
            return self.vpn_profiles()
        return [e for e in self.host_listing(name, "vpn", "list") if isinstance(e.get("profile"), str)]

    def host_git_logins(self, name):
        if name == "local":
            return self.git_logins()
        return [e for e in self.host_listing(name, "git-logins", "list") if isinstance(e.get("url"), str)]

    def host_publish_logins(self, name):
        if name == "local":
            return self.publish_logins()
        return [e for e in self.host_listing(name, "publish-logins", "list") if isinstance(e.get("kind"), str)]

    def host_identities(self, name):
        """{NAME: identity} of `sandbox-ai identities list --json` on host NAME."""
        if name == "local":
            return self.identities()
        data = self.host_json(name, "identities", "list", "--json", timeout=60)
        return {key: entry for key, entry in data.items() if isinstance(entry, dict)} if isinstance(data, dict) else {}

    def host_save_identity(self, host, name, old, new):
        """save_identity on HOST: the steps of identity_steps one after the other; (status, output)."""
        said, steps = [], self.identity_steps(name, old, new)
        for index, step in enumerate(steps):
            status, out, err = self.host_run(host, *step, timeout=90)
            said.append((out + err).strip())
            if status != 0:
                return status, self.identity_failure(name, steps, index, said)
        return 0, "\n".join(part for part in said if part)

    # A line of `sandbox-ai login --status` there: every agent it names (Hermes and Qwen Code too) that this app knows.
    LOGIN_LINE = re.compile(rf"({'|'.join(AGENTS)})\s+(login store|host)\s+(.*?)\s+\((.*)\)\s*")

    def host_login_status(self, name):
        """[(agent, where, problem, source)] as login_status() says them, for host NAME from `sandbox-ai login
        --status` there (its lines read; where "store" or "host", problem None, "missing" or "expired")."""
        if name == "local":
            return self.login_status()
        status, out, err = self.host_run(name, "login", "--status", timeout=90)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        rows = []
        for line in out.splitlines():
            found = self.LOGIN_LINE.fullmatch(line.strip())
            if not found:
                continue
            agent, place, detail, source = found.groups()
            problem = "missing" if detail.startswith("no login") else "expired" if detail.startswith("expired") \
                else None
            rows.append((agent, "store" if place == "login store" else "host", problem, printable(source)[:300]))
        return rows

    def host_logins(self, host):
        """{agent: {"where": "store" or "host", "problem": None, "missing" or "expired"}} of the logins the sandboxes
        of HOST get (`sandbox-ai login --status --json` there; this machine for "local"); an older sandbox-ai's
        answer is read from its lines (host_login_status). ValueError: not answered."""
        status, out, err = self.host_run(host, "login", "--status", "--json", timeout=90)
        data = None
        if status == 0:
            with contextlib.suppress(ValueError, RecursionError):
                data = json.loads(out)
        agents = data.get("agents") if isinstance(data, dict) else None
        if isinstance(agents, dict):
            return {agent: {"where": "store" if entry.get("where") == "store" else "host",
                            "problem": entry.get("problem") if entry.get("problem") in ("missing", "expired") else None}
                    for agent, entry in agents.items() if agent in AGENTS and isinstance(entry, dict)}
        said = (err or out)
        if status != 0 and "--json" not in said and "usage:" not in said:
            raise ValueError(printable_text(said.strip()[-500:]) or f"exit status {status}")
        return {agent: {"where": where, "problem": problem if problem in ("missing", "expired") else None}
                for agent, where, problem, _ in self.host_login_status(host)}

    def session_seen(self, host, name):
        """What is there on HOST under the session name NAME (`sandbox-ai session status NAME --json` there): {"name",
        "agent", "state" (running, paused, stopped, orphaned, damaged), "foreground", "terminal" (ready, starting,
        missing, ended or None), "attachable", "attach_why", "login" (its HOME holds its agent's login), "seen" (its
        one line in words)}, or None when there is no start of that name. An older sandbox-ai (no `session status`)
        is asked for its list (`sandbox-ai list --json`: what runs). ValueError: not answered."""
        if not valid_run(name):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "session", "status", name, "--json", timeout=60)
        said = (err or out)
        if status == 0:
            try:
                data = json.loads(out)
            except (ValueError, RecursionError):
                data = None
            if not isinstance(data, dict):
                raise ValueError("sandbox-ai session status: not an object")
            return seen_facts(data)
        if "No session named" in said:
            return None
        if "invalid choice" in said or "usage:" in said:
            for entry in self.host_json(host, "list", "--json", timeout=60):
                if isinstance(entry, dict) and name in (entry.get("name"), entry.get("id")):
                    return seen_facts({**entry, "foreground": entry.get("kind") == "run"})
            return None
        raise ValueError(printable_text(said_fix.ending(said, f"exit status {status}"))[:1500])

    def local_session_seen(self, name):
        """session_seen for this machine without a process: what the session's own files and its supervisor's entry
        in /proc say (sandbox-ai's sessions module, in this process) - running or paused while its supervisor runs,
        else stopped (whether a pod of it still runs without its supervisor is Podman's to say: the launcher asks at
        the start). For a start in the window's thread: a few small files, never Podman, never SSH. None: no start of
        that name, or one whose record cannot be read (the launcher says what it reads there)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        sessions = self.module("sessions")
        try:
            key = sessions.resolve(name)
            data = sessions.load(key)
            running = bool(sessions.alive(key, data))
            fore = bool(sessions.foreground(data))
            state = "stopped" if not running else \
                "paused" if (sessions.session_dir(key) / "paused").exists() else "running"
            terminal = sessions.terminal_state(key, data) if state == "running" and not fore else (None, "")
            words = sessions.seen_text(key, data, state, terminal) if hasattr(sessions, "seen_text") else ""
            target = self.launcher.AUTH_TARGETS.get(data.get("agent"))
            login = bool(target) and (sessions.session_dir(key) / "home" / target).is_file()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
        return seen_facts({"name": sessions.display(key, data), "agent": data.get("agent"), "state": state,
                           "foreground": fore, "terminal": terminal[0],
                           "attachable": state == "running" and not fore and terminal[0] not in ("missing", "ended"),
                           "attach_why": None, "login": login, "seen": words})

    def host_logged_in(self, host, agents, session=None):
        """The agents of AGENTS whose sandboxes on HOST have a login now (host_logins: none missing or expired) - and
        the agent of the session SESSION there when its HOME holds its own (session_seen): a start of it needs no
        other. ValueError: not answered."""
        if host == "local":
            return self.logged_in_here(agents, session)
        logins = self.host_logins(host)
        found = {agent for agent in agents if agent in logins and logins[agent]["problem"] is None}
        if session and valid_run(session) and set(agents) - found:
            with contextlib.suppress(Exception):  # (not answered: the launcher has the last word)
                seen = self.session_seen(host, session)
                if seen and seen.get("login") and seen.get("agent") in agents:
                    found.add(seen["agent"])
        return found

    def logged_in_here(self, agents, session=None):
        """host_logged_in for this machine without a process: the launcher's own look at each agent's login file
        (login_state: the login store's, else this computer's; none missing or expired) and at the session SESSION's
        own HOME (local_session_seen). For a start in the window's thread: a few small files. An agent whose login
        cannot be told counts as there (the launcher says what is wrong at the start)."""
        launcher, found = self.launcher, set()
        for agent in agents:
            try:
                if launcher.login_state(agent)[1] is None:
                    found.add(agent)
            except Exception as _exc:  # noqa: BLE001 - not told: the launcher has the last word
                applog.swallowed("backend", "SandboxAI.logged_in_here: an agent's login could not be told", _exc)
                found.add(agent)
        if session and valid_run(session) and set(agents) - found:
            seen = self.local_session_seen(session)
            if seen and seen.get("login") and seen.get("agent") in agents:
                found.add(seen["agent"])
        return found

    def session_stop(self, host, name):
        """`sandbox-ai stop NAME` on HOST (asked first: start-stop); ValueError with its last words when it failed."""
        if not valid_run(name):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "stop", name, timeout=150)
        if status != 0:
            text = (err or out).strip()
            raise ValueError(printable_text(said_fix.ending(text, f"exit status {status}"))[:1500])
        return True

    def attach_argv(self, host, name):
        """The command line that brings the terminal of the session NAME on HOST here: `sandbox-ai session attach
        NAME` on this machine, `ssh -tt ... sandbox-ai attach NAME` there."""
        if not valid_run(name):
            raise ValueError("invalid start")
        return self.command("session", "attach", name) if host == "local" else self.host_terminal(host, "attach", name)

    def resume_argv(self, host, name):
        """The same for `sandbox-ai resume NAME` (a paused session continues, its terminal comes here)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        return self.command("resume", name) if host == "local" else self.host_terminal(host, "resume", name)

    def session_logins(self, host="local"):
        """Which login each running or kept session of HOST uses (`sandbox-ai login --status --sessions --json`):
        {"sessions": [{"name", "id", "agent", "state", "source" (store, host, file, session, none), "source_session",
        "login", "problem", "info": {"kind", "account": {"email", "organization", "plan", "account_id", "providers"},
        "expires", "refresh_expires", "last_refresh", "fingerprint"}, "shares_central"}], "central": {agent: info or
        None}} - what each login file says, never a token. ValueError: not read (its words)."""
        data = self.checkpoint_json(host, "login", "--status", "--sessions", "--json", timeout=120)
        if not isinstance(data.get("sessions"), list):
            raise ValueError("sandbox-ai login --status --sessions: not a list of sessions")
        data["sessions"] = [row for row in data["sessions"] if isinstance(row, dict)]
        data["central"] = data.get("central") if isinstance(data.get("central"), dict) else {}
        return data

    def import_session_login(self, host, agent, name, fingerprint, replace=False):
        """The login of the session NAME on HOST as the central login of AGENT (`sandbox-ai login AGENT --from-session
        NAME --yes --expect FINGERPRINT [--replace] --json`): only the login shown (its FINGERPRINT); REPLACE: also over
        a central login of another account. {"imported", "agent", "session", "login", "replaced", "notes"};
        ValueError: not imported (its words)."""
        if agent not in LOGIN_AGENTS_ANYWHERE:
            raise ValueError("unknown agent")
        if not valid_run(name):
            raise ValueError("invalid start")
        if not (isinstance(fingerprint, str) and re.fullmatch(r"[0-9a-f]{8}", fingerprint)):
            raise ValueError("invalid fingerprint")
        return self.checkpoint_json(host, "login", agent, "--from-session", name, "--yes", f"--expect={fingerprint}",
                                    *(["--replace"] if replace else []), "--json", timeout=180)

    def login_argv(self, host, agent, logout=False):
        """`sandbox-ai login AGENT [--logout]` on HOST, for a terminal (the agent's own login asks there)."""
        if agent not in AGENTS or agent not in LOGIN_AGENTS_ANYWHERE:
            raise ValueError("unknown agent")
        return self.host_terminal(host, "login", agent, *(["--logout"] if logout else []))

    # kits and plugins
    def host_kits_inventory(self, name):
        if name == "local":
            return self.kits_inventory()
        document = self.host_json(name, "kits", "list", "--json", timeout=90)
        if not isinstance(document, dict) or not isinstance(document.get("kits"), list):
            raise ValueError("sandbox-ai kits list --json: not an inventory")
        return document

    def host_kit_command(self, host, action, name, *arguments, options=()):
        """kit_command on HOST: `sandbox-ai kits ACTION [OPTIONS] -- NAME ARGUMENTS` there. What came with 0.1.78 (the
        new actions, the default kit's plugins and marketplaces) goes to another host only when its sandbox-ai has
        it; an older one is told to update (said, not sent)."""
        if host == "local":
            return self.kit_command(action, name, *arguments, options=options)
        if action not in KIT_ACTIONS or not re.fullmatch(KIT_NAME, str(name)):
            return 2, "", "invalid kit or action"
        if any(not isinstance(a, str) or not a or "\0" in a for a in arguments):
            return 2, "", "invalid argument"
        if action in KIT_NEW_ACTIONS or (name == "default" and action in KIT_DEFAULT_ACTIONS):
            try:
                self.require_marketplaces(host)
            except HostTooOld as exc:
                return 2, "", str(exc)
        return self.host_run(host, "kits", action, *options, "--", name, *arguments, timeout=300)

    # what the agents on a host have set up themselves (sandbox-ai kits host-list, host-show, host-import)

    def host_agent_parts(self, host):
        """`sandbox-ai kits host-list --json` on HOST: {"agents", "parts", ...}; ValueError with what it said (a host
        before 0.1.98: the update to do). Read only. Over SSH: never on the GUI thread."""
        result = self.host_run(host, "kits", "host-list", "--json", timeout=150)
        document = self.agent_parts_document(host, result, ("kits", "host-list"))
        if not isinstance(document.get("parts"), list) or not isinstance(document.get("agents"), list):
            raise ValueError("sandbox-ai kits host-list --json: not a list of the agents' parts")
        return document

    def host_agent_part(self, host, part):
        """`sandbox-ai kits host-show --json -- PART` on HOST: one part's files, scripts, secret-looking lines (masked),
        text and conversions. Read only."""
        if not isinstance(part, str) or not AGENT_PART.fullmatch(part):
            raise ValueError("not a part's id")
        result = self.host_run(host, "kits", "host-show", "--json", "--", part, timeout=150)
        return self.agent_parts_document(host, result, ("kits", "host-show"))

    def agent_parts_document(self, host, result, command):
        status, out, err = result
        if status != 0:
            raise ValueError(self.too_old_text(host, result, command) or (err or out).strip()[-1500:]
                             or f"exit status {status}")
        try:
            document = json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError(f"sandbox-ai {' '.join(command)}: no JSON") from None
        if not isinstance(document, dict):
            raise ValueError(f"sandbox-ai {' '.join(command)}: not an object")
        return document

    def import_args(self, parts, agents=(), allow_secrets=False, allow_findings=False):
        if not parts or any(not isinstance(p, str) or not AGENT_PART.fullmatch(p) for p in parts):
            raise ValueError("choose the parts to import (their ids)")
        if any(agent not in AGENTS for agent in agents):
            raise ValueError("unknown agent")
        return ([f"--agent={agent}" for agent in dict.fromkeys(agents)]
                + (["--allow-secrets"] if allow_secrets else [])
                + (["--allow-findings"] if allow_findings else []), ["--", *dict.fromkeys(parts)])

    def host_import_parts(self, host, kit, parts, new=False, agents=(), allow_secrets=False, allow_findings=False):
        """`sandbox-ai kits host-import --kit KIT [--new] ... -- PARTS` on HOST: the parts chosen into a kit of yours
        there (the page asked first: kit-add). (status, out, err)."""
        if not re.fullmatch(KIT_NAME, str(kit)) or kit in ("default", "built-in"):
            return 2, "", "invalid kit"
        try:
            options, tail = self.import_args(parts, agents, allow_secrets, allow_findings)
        except ValueError as exc:
            return 2, "", str(exc)
        result = self.host_run(host, "kits", "host-import", f"--kit={kit}", *(["--new"] if new else []), *options,
                               *tail, timeout=300)
        return self.too_old_result(host, result, ("kits", "host-import"))

    def host_import_memory(self, host, project, parts, agents=(), allow_secrets=False, allow_findings=False):
        """`sandbox-ai kits host-import --project DIR ... -- PARTS` on HOST: memory parts into the memory sandbox-ai
        keeps for the project DIR there (the page asked first: memory-add). (status, out, err)."""
        if not isinstance(project, str) or not project.startswith("/") or "\0" in project:
            return 2, "", "the project is an absolute path"
        try:
            options, tail = self.import_args(parts, agents, allow_secrets, allow_findings)
        except ValueError as exc:
            return 2, "", str(exc)
        result = self.host_run(host, "kits", "host-import", f"--project={project}", *options, *tail, timeout=300)
        return self.too_old_result(host, result, ("kits", "host-import"))

    def too_old_result(self, host, result, command):
        text = self.too_old_text(host, result, command)
        return (result[0], result[1], text) if text else result

    def require_marketplaces(self, host):
        """HostTooOld when the sandbox-ai on HOST predates the marketplace browser (0.1.78: `plugins marketplaces`,
        `plugins --marketplaces-only`, kits enable-plugin, disable-plugin, remove-marketplace, import-marketplace and
        the default kit's plugins): its `plugins --help` does not list --marketplaces-only. Over SSH: never on the
        GUI thread."""
        self.require_options(host, ("plugins",), ["--marketplaces-only"])

    def host_marketplaces(self, host):
        """marketplaces() on HOST (`sandbox-ai plugins marketplaces --json` there). HostTooOld: that host's sandbox-ai
        has no marketplace browser yet (update it); ValueError: no answer, or not that document."""
        if host == "local":
            return self.marketplaces()
        self.require_marketplaces(host)
        return marketplaces_document(self.host_json(host, "plugins", "marketplaces", "--json", timeout=90))

    def host_trust_hooks_argv(self, host, name):
        """`sandbox-ai kits trust-hooks -- NAME` on HOST, for a terminal: the review and the yes are there."""
        if host == "local":
            return self.trust_hooks_argv(name)
        if not re.fullmatch(KIT_NAME, str(name)):
            raise ValueError(f"{name!r} is not a kit name")
        return self.host_terminal(host, "kits", "trust-hooks", "--", name)

    def revoke_hooks(self, host, name):
        """`sandbox-ai kits trust-hooks --revoke -- NAME` on HOST: the approval is taken back (nothing is widened)."""
        if not re.fullmatch(KIT_NAME, str(name)):
            return 2, "", "invalid kit"
        return self.host_run(host, "kits", "trust-hooks", "--revoke", "--", name, timeout=120)

    def host_plugins_argv(self, host, update=False, kits=(), marketplaces_only=False):
        """`sandbox-ai plugins claude [--update] [--marketplaces-only] [--kit NAME]...` on HOST, for a terminal (the
        page offers --marketplaces-only only where the host's marketplaces could be read)."""
        if host == "local":
            return self.plugins_argv(update=update, kits=kits, marketplaces_only=marketplaces_only)
        return self.host_terminal(host, "plugins", "claude", *(["--update"] if update else []),
                                  *(["--marketplaces-only"] if marketplaces_only else []),
                                  *[token for kit in kits if re.fullmatch(KIT_NAME, kit) for token in ("--kit", kit)])

    def host_plugins(self, host, update=False, kits=(), marketplaces_only=False, timeout=PLUGINS_WAIT, agent="claude"):
        """(status, out, err) of `sandbox-ai plugins claude [--update] [--marketplaces-only] [--kit NAME]...` on
        HOST, without a terminal: it asks nothing (each step runs in the plugin store's own sandbox); its output comes
        as it is written inside watching() (the Kits page's Task)."""
        if host == "local":
            return self.call(*self.plugins_args(update=update, kits=kits, marketplaces_only=marketplaces_only,
                                                agent=agent), timeout=timeout)
        words = [*(["--update"] if update else []), *(["--marketplaces-only"] if marketplaces_only else []),
                 *[token for kit in kits if re.fullmatch(KIT_NAME, kit) for token in ("--kit", kit)]]
        if agent == "all":  # every agent's kit plugins, as on this machine; a host that knows no `all` yet: claude
            result = self.host_run(host, "plugins", "all", *words, timeout=timeout)
            if not (result[0] == 2 and "invalid choice" in (result[2] or "")):
                return result
        return self.host_run(host, "plugins", "claude", *words, timeout=timeout)

    def plugins_status(self, host):
        """(status, out, err) of `sandbox-ai plugins --status` on HOST: what is declared and what is installed."""
        return self.host_run(host, "plugins", "--status", timeout=120)

    # canaries
    def host_canary_log(self, host, run=None):
        if host == "local":
            return self.canary_log(run)
        if run is not None and not valid_run(run):
            raise ValueError("invalid run")
        document = self.host_json(host, "canaries", "log", "--json", *(["--", run] if run else []), timeout=90)
        document = [document] if isinstance(document, dict) else document
        if not isinstance(document, list):
            raise ValueError("sandbox-ai canaries log --json: not a log")
        return document

    def canary_runs(self, host, timeout=60):
        """[{run, started, status, canaries, events, alerts}] of `sandbox-ai canaries list --json` on HOST."""
        return [e for e in self.host_listing(host, "canaries", "list", timeout=timeout) if isinstance(e.get("run"), str)]

    def canary_run(self, host, run, tokens=False):
        """`sandbox-ai canaries list [--tokens] --json -- RUN` on HOST: the run's canaries and events; the tokens
        masked unless TOKENS (asked first: canary-tokens)."""
        if not valid_run(run):
            raise ValueError("invalid run")
        data = self.host_json(host, "canaries", "list", *(["--tokens"] if tokens else []), "--json", "--", run,
                              timeout=60)
        if not isinstance(data, dict):
            raise ValueError("not a run's canaries")
        return data

    def canary_resume(self, host, run):
        """`sandbox-ai canaries resume -- RUN` on HOST: the sandbox a canary paused goes on (asked first)."""
        if not valid_run(run):
            return 2, "", "invalid run"
        return self.host_run(host, "canaries", "resume", "--", run, timeout=120)

    # DNS blocklists (sandbox-ai dns-lists): ticked, synced and read here or on a host; the hits of a run
    DNS_LIST_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
    DNS_NAME = re.compile(r"(?!-)[A-Za-z0-9_.-]{1,253}")
    DNS_SYNC_WAIT = 900  # seconds one list may take to download, read and sort (a big one, a slow server)

    def has_dns_lists(self):
        """This sandbox-ai has `sandbox-ai dns-lists` (the DNS blocklists you only tick)."""
        return (self.directory / "dns_lists.py").is_file()

    def dns_ids(self, ids):
        """IDS as list ids that go back to sandbox-ai (ValueError: one that is none)."""
        ids = list(dict.fromkeys(ids))
        if any(not isinstance(ident, str) or not self.DNS_LIST_ID.fullmatch(ident) for ident in ids):
            raise ValueError("not the id of a DNS blocklist")
        return ids

    def dns_names(self, names):
        """NAMES as domain names that go back to sandbox-ai, never read as an option (ValueError: one that is none)."""
        names = [str(name).strip().lower().rstrip(".") for name in names]
        if not names or any(not self.DNS_NAME.fullmatch(name) or "." not in name for name in names):
            raise ValueError("not a domain name")
        return list(dict.fromkeys(names))

    def dns_lists_run(self, host, *args, timeout=60):
        """(status, out, err) of `sandbox-ai dns-lists ARGS` on HOST (this machine: "local"); a sandbox-ai that does
        not know the command says so in its err (the update to do)."""
        result = self.host_run(host or "local", "dns-lists", *args, timeout=timeout)
        said = self.too_old_text(host, result, ("dns-lists", *args[:1]))
        if said is None and result[0] == 2 and "invalid choice: 'dns-lists'" in f"{result[2]}{result[1]}":
            said = "This sandbox-ai has no DNS blocklists yet; update it with: sandbox-ai update"
        return (result[0], result[1], said) if said else result

    def dns_lists_json(self, host, *args, timeout=60, failing=False):
        """The JSON `sandbox-ai dns-lists ARGS` prints on HOST. FAILING: also from a command that answers with a
        status of 1 (sync with a list that failed, check with a name that is listed). ValueError: no answer, or what
        sandbox-ai said."""
        status, out, err = self.dns_lists_run(host, *args, timeout=timeout)
        try:
            document = json.loads(out)
        except (ValueError, RecursionError):
            document = None
        if document is not None and (status == 0 or (failing and status == 1)):
            return document
        raise ValueError(printable_text((err or out).strip())[-500:] or f"exit status {status}")

    def dns_catalog(self, host="local"):
        """`sandbox-ai dns-lists catalog --json` on HOST: {"categories": [{id, title, title_de, note, note_de, lists:
        [{id, name, source, homepage, url, format, kind, license, note, note_de, exclusive, recommended, enabled,
        verified}]}], "enabled", "recommended", "exclusive": {group: [ids]}}."""
        document = self.dns_lists_json(host, "catalog", "--json", timeout=60)
        if not isinstance(document, dict) or not isinstance(document.get("categories"), list):
            raise ValueError("sandbox-ai dns-lists catalog --json: not a catalog")
        return document

    def dns_status(self, host="local"):
        """`sandbox-ai dns-lists status --json` on HOST: {"directory", "enabled", "lists": [row of each ticked list:
        id, name, category, kind, enabled, synced, fetched, age_days, stale, entries, bytes, sha256, problem],
        "muted", "stale", "entries", "problems"}."""
        document = self.dns_lists_json(host, "status", "--json", timeout=60)
        if not isinstance(document, dict) or not isinstance(document.get("lists"), list):
            raise ValueError("sandbox-ai dns-lists status --json: not a status")
        return document

    def dns_enable(self, host, ids=(), recommended=False):
        """Tick IDS (or the recommended ones) on HOST: {"enabled": [ids], "replaced": [[old, new, group]]}; a second
        variant of an exclusive group replaces the first there."""
        ids = self.dns_ids(ids)
        if not ids and not recommended:
            raise ValueError("choose the lists to tick")
        return self.dns_lists_json(host, "enable", "--json", *(["--recommended"] if recommended else []),
                                   *(["--", *ids] if ids else []), timeout=60)

    def dns_disable(self, host, ids=(), everything=False):
        """Untick IDS (or every list) on HOST: {"enabled": [ids]}."""
        ids = self.dns_ids(ids)
        if not ids and not everything:
            raise ValueError("choose the lists to untick")
        return self.dns_lists_json(host, "disable", "--json", *(["--all"] if everything else []),
                                   *(["--", *ids] if ids else []), timeout=60)

    def dns_sync(self, host, ids=()):
        """Download the ticked lists (or IDS) on HOST, where they are used: {"synced": [rows], "failed": [{id,
        error}]}. Slow: a big list takes minutes."""
        ids = self.dns_ids(ids)
        return self.dns_lists_json(host, "sync", "--json", *(["--", *ids] if ids else []),
                                   timeout=self.DNS_SYNC_WAIT, failing=True)

    def dns_check(self, host, domains):
        """[{"domain", "lists": [{id, name, category, matched}]}] of the ticked lists that hold each name (looked up on
        HOST, nothing is sent)."""
        document = self.dns_lists_json(host, "check", "--json", "--", *self.dns_names(domains), timeout=60,
                                       failing=True)
        if not isinstance(document, list):
            raise ValueError("sandbox-ai dns-lists check --json: not a list")
        return document

    def dns_exceptions(self, host="local"):
        """[{"project": folder or None (every project), "domain"}] of the exceptions you made, on HOST."""
        document = self.dns_lists_json(host, "list", "--all", "--json", timeout=60)
        if not isinstance(document, list):
            raise ValueError("sandbox-ai dns-lists list --json: not a list")
        return [row for row in document if isinstance(row, dict) and isinstance(row.get("domain"), str)]

    def dns_exception_args(self, command, domains, project):
        if project is not None and not absolute_line(project):
            raise ValueError("a project is an absolute folder")
        return (command, f"--project={project}" if project is not None else "--everywhere", "--",
                *self.dns_names(domains))

    def dns_allow(self, host, domains, project=None):
        """(status, out, err) of `dns-lists allow` on HOST: DOMAINS pass whatever a list says, in every run of PROJECT
        (an absolute folder there) or, without one, of every project (asked first: dns-lists-allow)."""
        try:
            args = self.dns_exception_args("allow", domains, project)
        except ValueError as exc:
            return 2, "", str(exc)
        return self.dns_lists_run(host, *args, timeout=60)

    def dns_forget(self, host, domains, project=None):
        """(status, out, err) of `dns-lists forget` on HOST: the exception for DOMAINS in PROJECT (or everywhere) goes."""
        try:
            args = self.dns_exception_args("forget", domains, project)
        except ValueError as exc:
            return 2, "", str(exc)
        return self.dns_lists_run(host, *args, timeout=60)

    def dns_mute(self, host, ids, muted=True):
        """(status, out, err) of `dns-lists mute|unmute` on HOST: the hits of the lists are recorded, never announced."""
        try:
            ids = self.dns_ids(ids)
        except ValueError as exc:
            return 2, "", str(exc)
        if not ids:
            return 2, "", "choose the lists"
        return self.dns_lists_run(host, "mute" if muted else "unmute", "--", *ids, timeout=60)

    def artex_ssh_hint(self, host, port):
        """The ssh command that tunnels this computer's 127.0.0.1:PORT to ARTEX's console on HOST's
        (hosts.artex_ssh_hint: the host's address, port, key and sandbox-ai's own known_hosts), or None: an older
        sandbox-ai, a host it does not know (review round 4 of 0.2.84: the app said USER@ADDRESS)."""
        try:
            hosts = self.module("hosts")
            hint = hosts.artex_ssh_hint(host, int(port)) if callable(getattr(hosts, "artex_ssh_hint", None)) else None
        except Exception as _exc:  # noqa: BLE001 - the placeholder is said then
            applog.swallowed("backend", "SandboxAI.artex_ssh_hint: the placeholder is said", _exc)
            return None
        return hint if isinstance(hint, str) and hint.startswith("ssh ") and "USER@ADDRESS" not in hint else None

    def artex_console(self, host, start):
        """`sandbox-ai artex console START --json` on HOST: {"url", "user", "password", "container", "run", "name"} of
        the console of the start's ARTEX (--artex), forwarded to that host's 127.0.0.1. ValueError: none there (no
        ARTEX, or its console is not up yet: sandbox-ai's own words), or not such an answer."""
        if not valid_run(start):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host or "local", "artex", "console", start, "--json", timeout=60)
        # Its output holds the password: never in a message (review round 1 of 0.2.84: a list was shown raw, every
        # password in it). What fails is said in sandbox-ai's own words on stderr, or without the output.
        if status != 0:
            raise ValueError(printable_text((err or "").strip())[-500:]
                             or f"sandbox-ai artex console answered no console (exit status {status})")
        try:
            document = json.loads(out)
        except (ValueError, RecursionError):
            document = None
        if isinstance(document, list):
            # An older sandbox-ai on the host printed a list for a name several starts have (or a list of one); a
            # newer one refuses that name (exit status 2). Only the start asked for, by its run first.
            entries = [entry for entry in document if isinstance(entry, dict)]
            chosen = [entry for entry in entries if entry.get("run") == start] or \
                [entry for entry in entries if entry.get("name") == start]
            if len(chosen) > 1:
                runs = ", ".join(printable(str(entry.get("run"))) for entry in chosen)
                raise ValueError(f"several starts are named {printable(start)}; name one by its run: {runs}")
            document = chosen[0] if chosen else None
        if isinstance(document, dict) and document.get("state") == "ended":
            # (an older sandbox-ai on the host answered exit status 0 for an ARTEX that ended: never its dead address)
            log = document.get("log")
            raise ValueError(printable(f"error: {start}: ARTEX ended (exit {document.get('exit')})"
                                       + (f"; its output: {log}" if isinstance(log, str) and log else "")
                                       + "; restart the session for a new ARTEX"))
        if not isinstance(document, dict) or not all(isinstance(document.get(key), str) and document.get(key)
                                                      for key in ("url", "user", "password")) \
                or not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", document["url"]):
            raise ValueError("sandbox-ai artex console gave no console of this start"
                             + (f" ({printable_text(err.strip())[-300:]})" if (err or "").strip() else ""))
        return document

    def dns_hits(self, host, run):
        """`sandbox-ai dns-lists hits RUN --json` on HOST: {"hits": [{host, list, name, category, asker, via, count,
        first, last, run}], "summary": {total, names, lists: [{list, name, category, count, names}], top: [{host,
        count}]}}: the names a run asked for that a ticked list refused."""
        if not valid_run(run):
            raise ValueError("invalid run")
        document = self.dns_lists_json(host, "hits", "--json", "--", run, timeout=90)
        if not isinstance(document, dict) or not isinstance(document.get("hits"), list):
            raise ValueError("sandbox-ai dns-lists hits --json: not hits")
        return document

    def dns_hit_runs(self, host="local"):
        """[{"run", "last", "names", "records"}] of the runs on HOST that have a record of a name on a DNS blocklist,
        the newest first (`sandbox-ai safeguards --all --kind dns-list --json`)."""
        result = self.host_run(host or "local", "safeguards", "--all", "--kind", "dns-list", "--json", "--tail", "5000",
                               timeout=90)
        status, out, err = result
        if status != 0:
            raise ValueError(self.too_old_text(host, result, ("safeguards",)) or printable_text((err or out).strip())[-500:]
                             or f"exit status {status}")
        runs = {}
        for line in out.splitlines():
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(record, dict) or record.get("kind") != "dns-list" or not valid_run(record.get("run")):
                continue
            details = record.get("details") if isinstance(record.get("details"), dict) else {}
            found = runs.setdefault(record["run"], {"run": record["run"], "last": "", "hosts": set(), "records": 0})
            found["last"] = max(found["last"], str(record.get("time") or ""))
            found["hosts"].add(details.get("host") or record.get("target"))
            found["records"] += 1
        running = set()
        if (host or "local") == "local":  # (on a host it is not known here: said as not running)
            try:
                running = set(self.runs())
            except Exception as _exc:  # noqa: BLE001 - the list is shown without which run runs now
                applog.swallowed("backend", "SandboxAI.dns_hit_runs: which run runs now is not known", _exc)
        return sorted(({"run": r["run"], "last": r["last"], "names": len(r["hosts"]), "records": r["records"],
                        "running": r["run"] in running} for r in runs.values()), key=lambda r: r["last"], reverse=True)

    def muted_dns_lists(self):
        """The DNS blocklists muted on this machine (`dns-lists mute`: recorded, never announced); none for a sandbox-ai
        without them. Reads one small file."""
        try:
            return set(self.module("dns_lists").muted_lists())
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai, or a damaged file: nothing muted
            applog.swallowed("backend", "SandboxAI.muted_dns_lists: nothing muted", _exc)
            return set()

    # presets, preset directories and trusted project configurations
    def host_presets(self, host):
        """[document] of `sandbox-ai presets list --json` on HOST: its presets (built-in, from its preset directories
        and its user's), each with "origin" (and "directory" for one of an extra directory). ValueError: not
        answered."""
        data = self.host_json(host, "presets", "list", "--json", timeout=60)
        if not isinstance(data, list):
            raise ValueError("sandbox-ai presets list --json: not a list of presets")
        return [entry for entry in data if isinstance(entry, dict) and isinstance(entry.get("id"), str)
                and re.fullmatch(KIT_NAME, entry["id"])]

    def host_preset(self, host, name):
        """The document of `sandbox-ai presets show --json NAME` on HOST (what it sets, needs and asks for, as it is
        there now). ValueError: no such preset, or not answered."""
        if not (isinstance(name, str) and re.fullmatch(KIT_NAME, name)):
            raise ValueError("not a preset name")
        data = self.host_json(host, "presets", "show", "--json", name, timeout=60)
        if not isinstance(data, dict) or data.get("id") != name:
            raise ValueError(f"sandbox-ai presets show {name}: not that preset")
        return data

    def host_image_variants(self, host):
        """[name] of the image variants on HOST (`sandbox-ai images --json` there: the entries that are variants),
        what --image-variant takes. ValueError: not answered."""
        data = self.host_json(host, "images", "--json", timeout=90)
        if not isinstance(data, list):
            raise ValueError("sandbox-ai images --json: not a list of images")
        # (a name several agents have a variant of is listed as NAME@AGENT: --image-variant takes NAME, the agent's)
        return sorted({str(e["target"]).partition("@")[0] for e in data if isinstance(e, dict) and e.get("variant")
                       and isinstance(e.get("target"), str)
                       and re.fullmatch(KIT_NAME, str(e["target"]).partition("@")[0])})

    def host_agent_images(self, host):
        """[Podman image name] of the agents' images and their variants on HOST (`sandbox-ai images --json` there:
        localhost/claude-sandbox:latest ...), what --image takes. ValueError: not answered."""
        data = self.host_json(host, "images", "--json", timeout=90)
        if not isinstance(data, list):
            raise ValueError("sandbox-ai images --json: not a list of images")
        return sorted({str(e["image"]) for e in data if isinstance(e, dict) and isinstance(e.get("image"), str)
                       and e["image"].strip()})

    START_CHOICES = ("--vpn", "--kit", "--identity", "--mcp", "--image-variant", "--image", "--service",
                     "--secret-env", "--api-key", "--git-token-secret")

    def host_start_choices(self, host):
        """({option: [name]}, {option: problem}) of what HOST has for the Board page's choosers: --vpn its VPN profiles
        (vpn list --json), --kit its kits that are named (kits list --json), --identity its identities (identities
        list --json), --mcp its MCP servers (mcp list --json), --image-variant its image variants and --image the
        agents' images (images --json, read once), --service your images (images list; this machine: their record),
        --secret-env, --api-key and --git-token-secret the names of its secrets (secrets list, read once; never a
        value). A list that could not be read is a problem (its field stays typed in)."""
        secrets_read, images_read = [], []

        def agent_images():
            if not images_read:
                try:
                    images_read.append((self.host_json(host, "images", "--json", timeout=90), None))
                except Exception as exc:  # noqa: BLE001 - said for both options
                    images_read.append((None, exc))
            data, problem = images_read[0]
            if problem is not None:
                raise problem
            if not isinstance(data, list):
                raise ValueError("sandbox-ai images --json: not a list of images")
            return [e for e in data if isinstance(e, dict)]

        def secret_names():
            if not secrets_read:
                try:
                    secrets_read.append(([name for name, _ in self.host_secrets(host)[1]], None))
                except Exception as exc:  # noqa: BLE001 - said for each of the three options
                    secrets_read.append((None, exc))
            names, problem = secrets_read[0]
            if problem is not None:
                raise problem
            return names
        readers = {
            "--vpn": lambda: [e["profile"] for e in self.host_vpn_profiles(host)],
            "--kit": lambda: [k["name"] for k in self.host_kits_inventory(host).get("kits", [])
                              if isinstance(k, dict) and isinstance(k.get("name"), str)
                              and k.get("kind") not in ("always", "default")],
            "--identity": lambda: list(self.host_identities(host)),
            "--mcp": lambda: [row[0] for row in self.host_mcp_servers(host)],
            # (a name several agents have a variant of is listed as NAME@AGENT: --image-variant takes NAME)
            "--image-variant": lambda: [str(e["target"]).partition("@")[0] for e in agent_images()
                                        if e.get("variant") and isinstance(e.get("target"), str)
                                        and re.fullmatch(KIT_NAME, str(e["target"]).partition("@")[0])],
            "--image": lambda: [str(e["image"]) for e in agent_images() if isinstance(e.get("image"), str)],
            "--service": lambda: [str(row["name"]) for row in self.user_images(host)
                                  if isinstance(row, dict) and isinstance(row.get("name"), str)],
            "--secret-env": secret_names, "--api-key": secret_names, "--git-token-secret": secret_names,
        }
        found, problems = {}, {}
        for option, read in readers.items():
            try:
                found[option] = sorted({printable(str(name))[:64] for name in read() if str(name).strip()})
            except Exception as exc:  # noqa: BLE001 - one list not answered: the others are still offered
                problems[option] = printable_text(str(exc))[-300:]
        return found, problems

    def host_preset_dirs(self, host):
        if host == "local":
            return self.preset_dirs()
        document = self.host_json(host, "presets", "dirs", "list", "--json", timeout=60)
        if not isinstance(document, dict) or not isinstance(document.get("dirs"), list):
            raise ValueError("sandbox-ai presets dirs list --json: not a list of directories")
        return document

    def host_preset_dir_command(self, host, action, path):
        """preset_dir_command on HOST (PATH: a directory on that host)."""
        if host == "local":
            return self.preset_dir_command(action, path)
        if action not in ("add", "remove") or not isinstance(path, str) or not path.startswith("/") or "\0" in path:
            return 2, "", "invalid action or path"
        return self.host_run(host, "presets", "dirs", action, "--", path, timeout=60)

    # phone notifications (sandbox-ai notify on this machine or a host): channels with secret names, never a token
    def has_notify(self):
        return (self.directory / "notify.py").is_file()

    def notify_channels(self, host="local"):
        """{"channels": [{name, kind, where, events, when, detail, quiet, rate, secrets, status}], "link", "events",
        "kinds", "default_events"} of `sandbox-ai notify list --json` on HOST. ValueError: not answered."""
        self.require_options(host, ("notify", "list"), ["--json"])
        data = self.host_json(host, "notify", "list", "--json", timeout=60)
        if not isinstance(data, dict) or not isinstance(data.get("channels"), list):
            raise ValueError("not a list of phone channels")
        data["channels"] = [c for c in data["channels"] if isinstance(c, dict) and isinstance(c.get("name"), str)]
        return data

    def notify_add(self, host, fields):
        """`sandbox-ai notify add` on HOST for the channel of FIELDS (notify.json's names), checked first as the
        command checks it (this machine's notify.py: a ValueError before anything runs); (status, out, err).
        Asked first by the caller (notify-add)."""
        args = self.module("notify").add_arguments(fields)
        return self.host_run(host, *args, timeout=60)

    def notify_remove(self, host, name):
        if not (isinstance(name, str) and self.module("notify").NAME.fullmatch(name)):
            return 2, "", "invalid channel name"
        return self.host_run(host, "notify", "remove", name, timeout=60)

    def notify_test(self, host, name):
        """`sandbox-ai notify test NAME` on HOST: a message sent now; (status, out, err) - status 1: not sent (why)."""
        if not (isinstance(name, str) and self.module("notify").NAME.fullmatch(name)):
            return 2, "", "invalid channel name"
        return self.host_run(host, "notify", "test", name, timeout=60)

    def notify_link(self, host, url):
        """`sandbox-ai notify link URL` (the web interface's public address in the messages; None: --none)."""
        if url in (None, ""):
            return self.host_run(host, "notify", "link", "--none", timeout=60)
        try:
            url = self.module("notify").check_link(url)
        except ValueError as exc:
            return 2, "", str(exc)
        return self.host_run(host, "notify", "link", url, timeout=60)

    # scheduled runs (sandbox-ai schedule on this machine or a host): an agent started on a timetable or a trigger
    # the update mode (sandbox-ai update mode): Settings › Updates; this machine's, or a host's
    def has_update_mode(self):
        return (self.directory / "updates.py").is_file()

    def update_status(self, host="local"):
        """`sandbox-ai update mode --json` on HOST: {"mode", "window", "last_check", "result", "next_check",
        "downloaded", "waiting", "rollback", "refused", "manual", ...}. ValueError: not answered."""
        data = self.host_json(host, "update", "mode", "--json", timeout=60)
        if not isinstance(data, dict) or data.get("mode") not in UPDATE_MODES:
            raise ValueError("not an update mode")
        return data

    def set_update_mode(self, mode, window=None, host="local"):
        """`sandbox-ai update mode MODE [--at WINDOW] --json` on HOST (asked first by the caller): what it says now."""
        if mode not in UPDATE_MODES:
            raise ValueError(f"the mode is one of {', '.join(UPDATE_MODES)}")
        status, out, err = self.host_run(host, "update", "mode", mode, *(["--at", window] if window else []),
                                         "--json", timeout=180)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return data

    def update_check_now(self):
        """`sandbox-ai update --check` here: (status, out, err); what it found is kept as the last check."""
        return self.call("update", "--check", timeout=200)

    def update_apply(self, while_running=False):
        """`sandbox-ai update --apply` here: (status, out, err); status 3 (update_busy_reasons): something runs."""
        return self.call("update", "--apply", *(["--while-running"] if while_running else []), timeout=1800)

    def has_update_install(self):
        """Whether this sandbox-ai has `update --install` (it came with package_update.py: the copies that replace
        themselves)."""
        return (self.directory / "package_update.py").is_file()

    def update_install(self, while_running=False):
        """`sandbox-ai update --install` here - the newest signed release downloaded, checked and installed, for every
        kind of copy that replaces itself: (status, out, err); status 3 (update_busy_reasons): something runs."""
        return self.call("update", "--install", *(["--while-running"] if while_running else []), timeout=1900)

    def update_rollback(self, while_running=False):
        """`sandbox-ai update --rollback` here: (status, out, err); status 3: something runs."""
        return self.call("update", "--rollback", *(["--while-running"] if while_running else []), timeout=300)

    def has_schedule(self):
        return (self.directory / "schedule.py").is_file()

    def schedules(self, host="local"):
        """{"schedules": [...], "problems", "timer"} of `sandbox-ai schedule list --json` on HOST. ValueError: not
        answered."""
        data = self.host_json(host, "schedule", "list", "--json", timeout=60)
        if not isinstance(data, dict) or not isinstance(data.get("schedules"), list):
            raise ValueError("not a list of schedules")
        data["schedules"] = [x for x in data["schedules"] if isinstance(x, dict) and isinstance(x.get("name"), str)]
        return data

    def schedule_name(self, name):
        if not (isinstance(name, str) and self.module("schedule").NAME.fullmatch(name)):
            raise ValueError("invalid schedule name")
        return name

    def schedule_history(self, host, name):
        """[run] of `sandbox-ai schedule history NAME --json` on HOST, the newest last."""
        data = self.host_json(host, "schedule", "history", self.schedule_name(name), "--json", timeout=60)
        runs = data.get("runs") if isinstance(data, dict) else None
        return [run for run in runs if isinstance(run, dict)] if isinstance(runs, list) else []

    def schedule_report(self, host, name, run=None):
        """The Markdown of a run of NAME (its summary and the start's report) on HOST: `sandbox-ai schedule report`."""
        name = self.schedule_name(name)
        if run is not None and not self.module("schedule").RUN_ID.fullmatch(str(run)):
            raise ValueError("invalid run")
        status, out, err = self.host_run(host, "schedule", "report", name, *([run] if run else []), timeout=60)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return out

    def schedule_add(self, host, fields):
        """`sandbox-ai schedule add` on HOST for FIELDS (schedule.add_arguments' names), checked first as the command
        checks them (a ValueError before anything runs); (status, out, err). Asked first by the caller."""
        args = self.module("schedule").add_arguments(fields)
        return self.host_run(host, *args, timeout=120)

    def schedule_action(self, host, name, action, keep_history=False):
        """run-now, pause, resume or remove of NAME on HOST: (status, out, err)."""
        if action not in ("run-now", "pause", "resume", "remove"):
            return 2, "", "invalid action"
        try:
            name = self.schedule_name(name)
        except ValueError as exc:
            return 2, "", str(exc)
        return self.host_run(host, "schedule", action, name,
                             *(["--keep-history"] if action == "remove" and keep_history else []), timeout=120)

    def schedule_timer(self, host, on):
        """`sandbox-ai schedule enable` (ON) or `disable` on HOST: the user-level timer there."""
        return self.host_run(host, "schedule", "enable" if on else "disable", timeout=120)

    def trusted_projects(self, host="local"):
        """[{path, digest, state}] of `sandbox-ai wizard trust --list --json` on HOST (state trusted, changed,
        missing or unreadable)."""
        self.require_options(host, ("wizard", "trust"), ["--list", "--json"])
        data = self.host_json(host, "wizard", "trust", "--list", "--json", timeout=60)
        if not isinstance(data, list):
            raise ValueError("not a list of trusted configurations")
        return [e for e in data if isinstance(e, dict) and isinstance(e.get("path"), str)]

    def forget_trusted(self, host, path):
        """`sandbox-ai wizard forget -- PATH` on HOST: the configuration is no longer trusted (asked first)."""
        if not valid_directory(path):
            return 2, "", "invalid path"
        return self.host_run(host, "wizard", "forget", "--", path, timeout=60)

    # the web interface of a host (sandbox-ai web there): its logins, certificate, xterm.js and the service
    def host_web_users(self, host):
        """[(name, since)] of `sandbox-ai web user list` on HOST (names as webui.USER_NAME takes them; any other line
        is left out). ValueError: no answer."""
        status, out, err = self.host_run(host, "web", "user", "list", timeout=60)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        found = []
        for line in out.splitlines():
            name, _, since = line.strip().partition("  since ")
            since, _, flag = since.partition("  (")  # "  (no TOTP)": a login with the password only
            if WEB_USER.fullmatch(name):
                found.append((name, printable(since.strip())[:40] + (" (no TOTP)" if flag.startswith("no TOTP") else "")))
        return found

    def host_web_user_remove(self, host, name):
        """`sandbox-ai web user remove NAME` on HOST (asked first: web-user-remove): its sessions end at their next
        request."""
        if not isinstance(name, str) or not WEB_USER.fullmatch(name):
            return 2, "", "invalid user name"
        return self.host_run(host, "web", "user", "remove", name, timeout=60)

    def host_web_cert(self, host, listen=None, renew=False):
        """`sandbox-ai web cert [--listen ADDRESS:PORT] [--renew]` on HOST: its certificate's path and SHA-256
        fingerprint (made when there is none; RENEW, asked first: web-cert-renew, makes a new one)."""
        if listen is not None and web_listen_problem(listen):
            return 2, "", web_listen_problem(listen)
        return self.host_run(host, "web", "cert", *([f"--listen={listen}"] if listen else []),
                             *(["--renew"] if renew else []), timeout=120)

    def host_web_argv(self, host, action, name=None, listen=None):
        """argv of `sandbox-ai web ...` on HOST for a terminal (ssh -tt for another host): "add" and "reset" a login
        NAME (the password and the TOTP code are typed there, never through the app), "vendor" (xterm.js, pinned and
        checked) and "serve" (the service, on LISTEN; it runs as long as the terminal does)."""
        if action in ("add", "reset"):
            if not isinstance(name, str) or not WEB_USER.fullmatch(name):
                raise ValueError("a user name is 1-32 lowercase letters, digits, '_', '.' or '-', starting with a "
                                 "letter")
            return self.host_terminal(host, "web", "user", action, name)
        if action == "vendor":
            return self.host_terminal(host, "web", "vendor")
        if action == "serve":
            if listen is not None and web_listen_problem(listen):
                raise ValueError(web_listen_problem(listen))
            return self.host_terminal(host, "web", "serve", *([f"--listen={listen}"] if listen else []))
        raise ValueError("not an action of sandbox-ai web")

    def host_web_tunnel_argv(self, host, listen=None, local_port=None):
        """(argv, local port) of an SSH tunnel to the web interface that listens on LISTEN (default WEB_LISTEN) of
        HOST's loopback: `ssh -N -L 127.0.0.1:LOCAL:ADDRESS:PORT` with the host's own SSH settings (its key, port and
        known hosts), for a terminal tab; https://127.0.0.1:LOCAL/ then reaches it from this machine, for as long as
        that tab runs (review 6 N4: the service's own URL named the host's localhost, unreachable from here)."""
        if host == "local":
            raise ValueError("this machine's web interface needs no tunnel")
        listen = listen or WEB_LISTEN
        address, port = web_listen_address(listen), web_listen_port(listen)
        hosts = self.module("hosts")
        entry = hosts.load().get(host)
        if entry is None:
            raise ValueError(f"no host {printable(host)}")
        base = list(hosts.ssh_base(entry, tty=False))
        target = str(address) if not address.is_unspecified else "127.0.0.1"
        target = f"[{target}]" if ":" in target else target
        local_port = local_port or free_local_port(port)
        cut = base.index("--")
        return [*base[:cut], "-N", "-o", "ExitOnForwardFailure=yes", "-L", f"127.0.0.1:{local_port}:{target}:{port}",
                *base[cut:]], local_port

    def host_project_show(self, host, path):
        """`sandbox-ai wizard trust --show --json -- PATH` on HOST: what trusting the project file PATH there would
        trust, nothing trusted - {"path", "digest", "document", "trusted", "trusted_digest", "problem"} as that host's
        sandbox-ai read it once ("error" set and digest None when it could not). HostTooOld where --show is not known
        yet; ValueError for an answer that is not such an object."""
        if not valid_directory(path):
            raise ValueError("invalid path")
        self.require_options(host, ("wizard", "trust"), ["--show", "--json"])
        data = self.host_json(host, "wizard", "trust", "--show", "--json", "--", path, timeout=60)
        sha = re.compile(r"[0-9a-f]{64}")
        if not (isinstance(data, dict) and valid_directory(data.get("path"))
                and (data.get("digest") is None or isinstance(data["digest"], str) and sha.fullmatch(data["digest"]))
                and (data.get("trusted_digest") is None or isinstance(data["trusted_digest"], str)
                     and sha.fullmatch(data["trusted_digest"]))
                and (data.get("document") is None or isinstance(data["document"], dict))):
            raise ValueError("not the answer of sandbox-ai wizard trust --show --json")
        if data.get("digest") is None and not data.get("error"):
            data["error"] = data.get("problem") or "not read"
        return data

    def host_trust_defaults(self, host):
        """The defaults a project file on HOST is measured against ({"mode", "canaries"} as defaults.json has them
        there; {} when that host's `defaults show --json` does not answer): a laxer mode or fewer canaries than its own
        defaults weaken its starts."""
        try:
            data = self.host_json(host, "defaults", "show", "--json", timeout=60)
        except Exception as _exc:  # noqa: BLE001 - not answered: measured against sandbox-ai's own defaults
            applog.swallowed("backend", "SandboxAI.host_trust_defaults: not answered: measured against sandbox-…", _exc)
            return {}
        values = data.get("values") if isinstance(data, dict) and isinstance(data.get("values"), dict) else {}
        return {key: values[key] for key in ("mode", "canaries") if key in values}

    def host_default_values(self, host):
        """{key: value} of the defaults of HOST (`sandbox-ai defaults show --json` there: what a start there does when
        no option says otherwise). ValueError when the host does not answer."""
        data = self.host_json(host, "defaults", "show", "--json", timeout=60)
        values = data.get("values") if isinstance(data, dict) else None
        if not isinstance(values, dict):
            raise ValueError("sandbox-ai defaults show --json: not the defaults")
        return values

    def shown_baseline(self, shown):
        """(state, text) of the version trusted last of the project file SHOWN describes (host_project_show): ("kept",
        its text) from the app's copies (or the file itself while it is exactly the trusted one: kept now), ("unknown",
        None) when another version is trusted there that the app never saw, ("none", None) when nothing is trusted
        for that path. Never the file in the folder, which whoever can write that folder wrote."""
        known = shown.get("trusted_digest")
        if not known:
            return "none", None
        text = shown_copy(known)
        if text is None and known == shown.get("digest") and isinstance(shown.get("document"), dict):
            keep_shown_copy(known, shown["document"])
            text = shown_text(shown["document"])
        return ("kept", text) if text is not None else ("unknown", None)

    def host_project_trust(self, host, path, digest, document=None):
        """`sandbox-ai wizard trust --digest SHA256 -- PATH` on HOST: trusted there only if the file is still exactly
        the version reviewed (its sha256 DIGEST; sandbox-ai refuses it otherwise). DOCUMENT, as shown, is kept as the
        version a later change is shown against. (status, out, err)."""
        if not valid_directory(path) or not (isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
            return 2, "", "invalid path or digest"
        try:
            self.require_options(host, ("wizard", "trust"), ["--digest"])
        except HostTooOld as exc:
            return 2, "", str(exc)
        result = self.host_run(host, "wizard", "trust", f"--digest={digest}", "--", path, timeout=60)
        if result[0] == 0 and document is not None:
            keep_shown_copy(digest, document)
        return result

    # images
    def image_build_argv(self, host, target, extension_only=False, pin=None, uv=None, node=None, variant=False):
        """`sandbox-ai build [--extension-only] [--pin V] [--uv V] [--node IMAGE] [--variant] TARGET` on HOST, for a
        terminal. VARIANT: TARGET is a variant (NAME, or NAME@AGENT where several agents have one of that name) - built
        as one even where its name is a build target too (tor: `build tor` is the Tor VPN's image)."""
        if not isinstance(target, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}(@[a-z]{1,20})?", target):
            raise ValueError("invalid image")
        options = ["--extension-only"] if extension_only else []
        for option, value, pattern in (("--pin", pin, r"[0-9A-Za-z][0-9A-Za-z.+-]{0,63}"),
                                       ("--uv", uv, r"[0-9A-Za-z][0-9A-Za-z._-]{0,63}"),
                                       ("--node", node, r"[A-Za-z0-9][A-Za-z0-9._/:@-]{0,255}")):
            if value:
                if not re.fullmatch(pattern, value):
                    raise ValueError(f"{option}: {value!r}")
                options += [option, value]
        return self.host_terminal(host, "build", *options, *(["--variant"] if variant else []), target)

    # activity and statistics
    def host_activity(self, host, source=(), tail=5000, since=None, kinds=(), grep=None, timeout=120):
        """[record] of `sandbox-ai activity SOURCE --json --tail N [--since T] [--kind K,...] [--grep TEXT]` on HOST
        (the window polls it again to follow a host: ssh hands no stream). ValueError: not answered."""
        args = ["activity", *source, "--json", "--tail", str(int(tail))]
        if since:
            args.append(f"--since={since}")
        if kinds:
            args.append("--kind=" + ",".join(kinds))
        if grep:
            args.append(f"--grep={grep}")
        status, out, err = self.host_run(host, *args, timeout=timeout)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        records = []
        for line in out.splitlines()[-(int(tail) + 10):]:
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict) and isinstance(record.get("kind"), str):
                records.append(record)
        return records

    def host_statistics(self, host, directory=None, project=None):
        """What the Statistics page shows for a log folder on HOST: `sandbox-ai logs DIR --json` (or --project PATH)
        there, its "telemetry" with its "tool_calls"."""
        args = ["logs"]
        if project:
            if not valid_directory(project):
                raise ValueError("invalid project")
            args += ["--project", project]
        elif directory:
            if not valid_directory(directory):
                raise ValueError("invalid directory")
            args.append(directory)
        data = self.host_json(host, *args, "--json", timeout=300)
        if not isinstance(data, dict) or not isinstance(data.get("telemetry"), dict):
            raise ValueError("sandbox-ai logs --json: not a summary")
        found = dict(data["telemetry"])
        found["tool_calls"] = data.get("tool_calls") if isinstance(data.get("tool_calls"), dict) else {}
        return found

    # teams (sandbox-ai team)
    TEAM_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,19}")
    TEAM_AGENT = "(?:" + "|".join(AGENTS) + ")"
    TEAM_LINE = re.compile(rf"([a-z0-9][a-z0-9_-]{{0,19}})\s+((?:{TEAM_AGENT}, )*{TEAM_AGENT})\s+(.*)")
    VPN_PROFILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")  # vpn.PROFILE_NAME
    # a team whose record is damaged: NAME  (damaged)  remove it with: sandbox-ai team delete NAME --yes
    TEAM_DAMAGED_LINE = re.compile(r"([a-z0-9][a-z0-9_-]{0,19})\s+\(damaged\)(?:\s.*)?")

    def teams(self, host="local"):
        """[{name, members, workspace}] of `sandbox-ai team list` on HOST (its lines read); a team whose record is
        damaged as {name, members: [], workspace: "", damaged: True}: shown, so that it can be deleted."""
        status, out, err = self.host_run(host, "team", "list", timeout=60)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        found = []
        for line in out.splitlines():
            match = self.TEAM_LINE.fullmatch(line.strip())
            if match:
                found.append({"name": match[1], "members": match[2].split(", "), "workspace": printable(match[3])})
                continue
            match = self.TEAM_DAMAGED_LINE.fullmatch(line.strip())
            if match:
                found.append({"name": match[1], "members": [], "workspace": "", "damaged": True})
        return found

    def team_show(self, host, name):
        """{name, members, lead, workspace, options, states: {agent: state}, board: {tasks}} of `sandbox-ai team
        show --json -- NAME` on HOST."""
        if not self.TEAM_NAME.fullmatch(str(name)):
            raise ValueError("invalid team")
        data = self.host_json(host, "team", "show", "--json", "--", name, timeout=60)
        if not isinstance(data, dict):
            raise ValueError("not a team")
        return data

    TEAM_MEMBER_FLAGS = {"--model": "--member-model", "--llm": "--member-llm", "--mode": "--member-mode"}

    def team_start_args(self, host, name, agents, workspace, options=(), vpn=None, member_vpn=None,
                        shared_openvpn=False, roles=None, member_options=None, login_question=True):
        """The words of `sandbox-ai team start --agents A,B[,...] --workspace DIR [--vpn PROFILE] [--member-vpn
        AGENT=PROFILE]... [--allow-shared-openvpn] [--role AGENT=TEXT]... [--member-model|--member-llm|--member-mode
        AGENT=VALUE]... NAME [-- OPTIONS]` on HOST: ROLES {agent: text}, MEMBER_OPTIONS {agent: {--model/--llm/--mode:
        value}}. Their values are team start's to check (team.check_roles, check_member_options): only their shape
        here, so that nothing is read as an option. Without LOGIN_QUESTION: --no-login-question (the app asked for
        the members' logins before; only for a team start there that knows it - its dry run says "logins")."""
        if not self.TEAM_NAME.fullmatch(str(name)):
            raise ValueError("a team's name: 1-20 of a-z, 0-9, '_' and '-'")
        agents = list(dict.fromkeys(agents))
        if len(agents) < 2 or any(agent not in AGENTS for agent in agents):
            raise ValueError("two or more agents")
        member_vpn = dict(member_vpn or {})
        if any(p is not None and not self.VPN_PROFILE.fullmatch(str(p)) for p in [vpn, *member_vpn.values()]) \
                or any(agent not in agents for agent in member_vpn):
            raise ValueError("invalid VPN profile")
        vpn_args = [*(["--vpn", vpn] if vpn else []),
                    *[value for agent, profile in member_vpn.items() for value in ("--member-vpn", f"{agent}={profile}")],
                    *(["--allow-shared-openvpn"] if shared_openvpn else [])]
        for agent, text in (roles or {}).items():
            if agent not in agents or not isinstance(text, str) or not text.isprintable():
                raise ValueError("a role is one line of text, for a member of the team")
            if text.strip():
                vpn_args += ["--role", f"{agent}={text.strip()}"]
        for agent, own in (member_options or {}).items():
            if agent not in agents or not isinstance(own, dict) or set(own) - set(self.TEAM_MEMBER_FLAGS):
                raise ValueError("a member's own options are --model, --llm and --mode, for a member of the team")
            for option, value in own.items():
                if not isinstance(value, str) or not value.isprintable():
                    raise ValueError("invalid member option")
                if value.strip():
                    vpn_args += [self.TEAM_MEMBER_FLAGS[option], f"{agent}={value.strip()}"]
        if not valid_directory(workspace):
            raise ValueError("the workspace is an absolute path")
        if any(not isinstance(o, str) or "\0" in o for o in options):
            raise ValueError("invalid option")
        # Each member's start: the team's workspace is the main one (see as_given; on another host where its launcher
        # is known to take the option).
        options = self.host_as_given(host, agents[0], ["--workspace", workspace, *options])[2:]
        return ["team", "start", "--agents", ",".join(agents), "--workspace", workspace, *vpn_args,
                *([] if login_question else ["--no-login-question"]), name, *(["--", *options] if options else [])]

    def team_start_argv(self, host, name, agents, workspace, options=(), vpn=None, member_vpn=None,
                        shared_openvpn=False, roles=None, member_options=None, login_question=True):
        """team_start_args on HOST, for a terminal (each member starts there, one after the other)."""
        return self.host_terminal(host, *self.team_start_args(host, name, agents, workspace, options, vpn, member_vpn,
                                                              shared_openvpn, roles, member_options, login_question))

    def team_check(self, host, name, agents, workspace, options=(), vpn=None, member_vpn=None, shared_openvpn=False,
                   roles=None, member_options=None):
        """`team start ... --dry-run --json` on HOST (team_start_args): every check of team start there, then each
        member's start as the launcher's dry run; nothing is made. {"ok": True, "plan": [...], ...} or {"ok": False,
        "error": why, "code": "exists" or None}. A sandbox-ai there without the dry run (older than 0.1.98) is said
        as such. ValueError: no answer."""
        args = self.team_start_args(host, name, agents, workspace, options, vpn, member_vpn, shared_openvpn, roles,
                                    member_options)
        at = args.index("--") - 1 if "--" in args else len(args) - 1  # NAME: its own options come before it
        args = [*args[:at], "--dry-run", "--json", *args[at:]]
        status, out, err = self.host_run(host, *args, timeout=240)
        try:
            found = json.loads(out)
        except (ValueError, RecursionError):
            found = None
        if isinstance(found, dict) and isinstance(found.get("ok"), bool):
            return found
        said = (err or out).strip()
        if "unrecognized arguments" in said or "invalid choice" in said:
            old = self.too_old_text(host, (status, out, err), ("team", "start", "--dry-run"))  # (its Update offered)
            return {"ok": False, "code": "too-old", "error": old or (local_too_old("team start --dry-run") if host in (
                None, "local") else "the sandbox-ai there is older than 0.1.98: its team start has no dry run")}
        raise ValueError(said[-500:] or f"exit status {status}")

    def team_fix_plan(self, host, name, agents, workspace, options=(), vpn=None, member_vpn=None, shared_openvpn=False,
                      roles=None, member_options=None, timeout=300):
        """What the members' starts of a team start lack on HOST (`team start ... --fix-plan`, 0.2.87: each member's
        launcher --fix-plan, a fix several need listed once): as host_fix_plan. HostTooOld for an older sandbox-ai
        there; ValueError for a refusal no fix lifts (the terminal's start says it)."""
        args = self.team_start_args(host, name, agents, workspace, options, vpn, member_vpn, shared_openvpn, roles,
                                    member_options, False)
        at = args.index("--") - 1 if "--" in args else len(args) - 1  # NAME: its own options come before it
        args = [*args[:at], "--fix-plan", *args[at:]]
        status, out, err = self.host_run(host, *args, timeout=timeout)
        if status == 2 and re.search(r"unrecognized arguments|invalid choice", err or ""):
            raise HostTooOld(host, ("team", "start"), ["--fix-plan"])
        if status != 0:
            try:
                said = json.loads(out).get("error")
            except (ValueError, AttributeError, RecursionError):
                said = None
            raise ValueError(printable_text(str(said or (err or out).strip()[-500:] or f"exit status {status}")))
        return checked_fix_plan(out)

    def team_post(self, host, name, agent, task):
        """`sandbox-ai team post -- NAME AGENT TASK` on HOST: a task for a member, from the human."""
        if not self.TEAM_NAME.fullmatch(str(name)) or agent not in AGENTS:
            return 2, "", "invalid team or agent"
        if not isinstance(task, str) or not task.strip() or "\0" in task:
            return 2, "", "empty task"
        return self.host_run(host, "team", "post", "--", name, agent, task, timeout=60)

    def team_stop(self, host, name, no_keep=False):
        """`sandbox-ai team stop -- NAME` on HOST: every member and the board end (asked first: start-stop). NO_KEEP:
        the Stop question decided what of their runs is saved (stop_keep): the stop saves nothing more."""
        if not self.TEAM_NAME.fullmatch(str(name)):
            return 2, "", "invalid team"
        return self.host_run(host, "team", "stop", *(["--no-keep"] if no_keep else []), "--", name, timeout=300)

    def team_delete(self, host, name):
        """`sandbox-ai team delete --yes -- NAME` on HOST: stopped, its members' HOMEs and its board removed (asked
        first: start-delete)."""
        if not self.TEAM_NAME.fullmatch(str(name)):
            return 2, "", "invalid team"
        return self.host_run(host, "team", "delete", "--yes", "--", name, timeout=300)

    # == agents and teams added while a session runs (docs/AGENTS_LIVE_API.md): `sandbox-ai agents ...`, `team
    # from-session | add-member | remove-member`, each with --json on HOST ==

    TOO_OLD = re.compile(r"invalid choice|unrecognized arguments|the following arguments are required|unknown command")

    def agents_json(self, host, args, timeout=600):
        """`sandbox-ai ARGS` (ending in --json) on HOST: its JSON object when it says "ok": true; AgentsRefused (its
        "error", "code", "restart") when it refuses; HostTooOld for a sandbox-ai there without the command; ValueError
        for anything else, with what it said."""
        status, out, err = self.host_run(host, *args, timeout=timeout)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if isinstance(data, dict) and data.get("ok") is True:
            data["said"] = [printable(line.strip())[:500] for line in (err or "").splitlines() if line.strip()][:10]
            return data
        if isinstance(data, dict) and data.get("ok") is False:
            raise AgentsRefused(printable_text(str(data.get("error") or ""))[:1500] or f"exit status {status}",
                                data.get("code"), data)
        text = (err or out).strip()
        if host != "local" and self.TOO_OLD.search(text):
            raise HostTooOld(host, tuple(args[:2]), [args[1]], needs=self.version() if hasattr(self, "version")
                             else None)
        raise ValueError(printable_text(text[-1500:]) or f"exit status {status}")

    def browser_start(self, host, start, kind=None, control=None):
        """`sandbox-ai browser start START [KIND] [--control C] --json` on HOST (browser_live.py): the sandbox's own
        browser for the running start now. Its JSON when it started; AgentsRefused with its "code" (image-missing with
        "build", restart with "restart") when it refuses; HostTooOld for a sandbox-ai there without the command."""
        if not valid_run(start) or kind not in (None, "chromium", "firefox", "torbrowser") or \
                control not in (None, "human", "agent", "both"):
            raise ValueError("invalid start, browser or control")
        return self.agents_json(host, ["browser", "start", *(["--control", control] if control else []), "--json",
                                       "--", start, *([kind] if kind else [])], timeout=600)

    def browser_stop(self, host, start):
        """`sandbox-ai browser stop START --json` on HOST (browser_live.py): the browser of the running start ended, its
        display's folder removed. Its JSON when it stopped; AgentsRefused when it refuses; HostTooOld for a sandbox-ai
        there without the command."""
        if not valid_run(start):
            raise ValueError("invalid start")
        return self.agents_json(host, ["browser", "stop", "--json", "--", start], timeout=300)

    def browser_open(self, host, start, path):
        """`sandbox-ai browser open START PATH --json` on HOST (browser_live.open_target): PATH - a file or folder of
        one of the start's workspaces, as the host knows it (or an http(s) address) - in the running start's browser.
        Its JSON ({"ok", "path", "url", "notes", "message"}) when it was handed over; AgentsRefused with its "code"
        (no-browser: browser_start gives one; restart-browser: an older browser without the workspace, stop and start it;
        no-workspace; refused) when it refuses; HostTooOld for a sandbox-ai there without the command. PATH goes after
        "--": a name that starts with a dash is a name, never an option; no shell sees it."""
        if not valid_run(start) or not isinstance(path, str) or not path or len(path) > 4000 or \
                any(ord(c) < 32 or ord(c) == 127 for c in path):
            raise ValueError("invalid start or path")
        return self.agents_json(host, ["browser", "open", "--json", "--", start, path], timeout=120)

    def browser_targets(self):
        """[{"start": the session's name, "run", "workspaces": [(host folder, resolved; its path in the sandbox)],
        "browser": {"kind", "control", "files": True (its workspaces are mounted: a file opens there) | False (none:
        "why") | None (an older browser, started without them)} or None (it has none now), "can_start": a browser can
        be added while it runs}] of the sessions running on this machine that can have a browser: Podman, an agent's
        sandbox on this machine's engine, not paused. What the Files page's "Open in the session's browser" offers."""
        found = []
        try:
            runs = self.runs()
            ids = self.session_ids()
        except Exception as _exc:  # noqa: BLE001 - what can be read
            applog.swallowed("backend", "SandboxAI.browser_targets: nothing is offered then", _exc)
            return found
        workspaces = self.module("workspaces")
        for start, run in sorted(runs_of_starts(runs, ids).items()):
            record = runs.get(run)
            if not isinstance(record, dict) or record.get("kind") not in (None, "agent") or \
                    record.get("backend") != "podman" or record.get("podman_url") or run_state(record) != "running":
                continue
            try:
                listed = workspaces.listing(record) if record.get("directory") else \
                    [{"host": record.get("workspace"), "sandbox": "/work", "kind": "dir"}]
            except (OSError, ValueError, KeyError, TypeError):
                listed = [{"host": record.get("workspace"), "sandbox": "/work", "kind": "dir"}]
            pairs = [(os.path.realpath(os.path.expanduser(item["host"])), item["sandbox"]) for item in listed
                     if isinstance(item, dict) and item.get("kind", "dir") == "dir" and isinstance(item.get("host"), str)
                     and isinstance(item.get("sandbox"), str) and item["host"] and item["sandbox"].startswith("/")]
            have = record.get("browser") if isinstance(record.get("browser"), dict) else None
            browser = None
            if have is not None:
                # (None: an older browser, or one of the first build whose record names no host folder: it is restarted)
                mounted = have.get("workspaces") if isinstance(have.get("workspaces"), list) and \
                    isinstance(have.get("workspace_mounts"), list) else None
                browser = {"kind": have.get("kind"), "control": have.get("control"),
                           "files": None if mounted is None else bool(mounted),
                           **({"why": printable(str(have.get("workspaces_why") or ""))[:300]}
                              if mounted is not None and not mounted else {})}
            found.append({"start": start, "run": run, "workspaces": pairs, "browser": browser,
                          "can_start": have is None and "browser" in (record.get("components_live") or [])})
        return found

    def tor_status(self, host, start, circuits=False):
        """`sandbox-ai tor status START [--circuits] --json` on HOST (tor_live.py): what the tor of the running start says
        of itself - {"state": ready|bootstrapping|no-circuits|down, "bootstrap": {"percent", "summary"}, "circuits_built",
        "streams", "version", "traffic", "warnings", "circuits": [{"id", "purpose", "status", "streams", "hops": [{"nickname",
        "fingerprint", "address", "country", "flags"}]}] (with CIRCUITS), "problem" ({"code", "error"}: tor cannot be asked)}.
        Read from tor itself (its control socket, over podman exec on the host that runs it): nothing leaves for an outside
        service. AgentsRefused with its "code" (not-tor, not-running, paused, old-container ...) when it refuses; HostTooOld
        for a sandbox-ai there without the command."""
        if not valid_run(start):
            raise ValueError("invalid start")
        return self.agents_json(host, ["tor", "status", *(["--circuits"] if circuits else []), "--json", "--", start],
                                timeout=90)

    def tor_new_identity(self, host, start):
        """`sandbox-ai tor new-identity START --json` on HOST: tor's SIGNAL NEWNYM; {"ok", "wait", "message"}."""
        if not valid_run(start):
            raise ValueError("invalid start")
        return self.agents_json(host, ["tor", "new-identity", "--json", "--", start], timeout=90)

    def service_add(self, host, start, spec):
        """`sandbox-ai service add START SPEC --json` on HOST (service_live.py): a service (--service SPEC) beside the
        running start now. AgentsRefused with its "code" (restart with "restart") when it refuses."""
        if not valid_run(start) or not isinstance(spec, str) or not spec or len(spec) > 4000 or "\n" in spec:
            raise ValueError("invalid start or service")
        return self.agents_json(host, ["service", "add", "--json", "--", start, spec], timeout=900)

    def mcp_exchange(self, host, start):
        """[{"server", "kind", "path", "agent", "bytes", "complete", "free"}] of the session folders of START's MCP servers
        on HOST (`sandbox-ai mcp exchange START --json`: the exchange folder the agent has as /mcp/NAME, the empty one);
        [] for a start without any or a sandbox-ai there that does not know the command. Texts escaped."""
        if not valid_run(start):
            raise ValueError("invalid start")
        status, out, _err = self.host_run(host, "mcp", "exchange", "--json", "--", start, timeout=120)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        rows = data.get("folders") if isinstance(data, dict) and isinstance(data.get("folders"), list) else []
        found = []
        for row in rows:
            if not isinstance(row, dict) or not re.fullmatch(MCP_NAME, str(row.get("server") or "")) or \
                    row.get("kind") not in ("exchange", "empty"):
                continue
            size, free = row.get("bytes"), row.get("free")
            found.append({"server": row["server"], "kind": row["kind"], "path": printable(str(row.get("path") or "")),
                          "agent": printable(str(row["agent"])) if row.get("agent") else None,
                          "bytes": size if isinstance(size, int) and not isinstance(size, bool) else 0,
                          "complete": row.get("complete") is not False,
                          "free": free if isinstance(free, int) and not isinstance(free, bool) else None})
        return found

    def mcp_exchange_empty(self, host, start, server):
        """`sandbox-ai mcp exchange START NAME --empty --json` on HOST: the folder of START's server NAME emptied (the
        folder stays). {"removed": N}; ValueError with sandbox-ai's reason."""
        if not valid_run(start) or not re.fullmatch(MCP_NAME, str(server or "")):
            raise ValueError("invalid start or server")
        status, out, err = self.host_run(host, "mcp", "exchange", "--empty", "--json", "--", start, server, timeout=300)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise ValueError(printable_text((err or out).strip())[-600:] or f"exit status {status}")
        return {"removed": data.get("removed") if isinstance(data.get("removed"), int) else 0}

    def mcp_change(self, host, start, server, limits=None, mounts=(), keep=False):
        """`sandbox-ai mcp change NAME START [--limits L] [--mount M]... [--keep] --json` on HOST (mcp_change.py): the
        attached server's limits (LIMITS: {memory, cpus, pids, tmp} or its text KEY=VALUE,...) and folders (MOUNTS:
        TARGET=HOST[:ro|rw]) for the running START now - only that start's instance restarts. AgentsRefused with its
        "code" (restart with "restart") when it refuses; HostTooOld for a sandbox-ai there without the command."""
        if isinstance(limits, dict):
            limits = ",".join(f"{key}={limits[key]}" for key in ("memory", "cpus", "pids", "tmp")
                              if str(limits.get(key) or "").strip())
        if not valid_run(start) or not re.fullmatch(MCP_NAME, str(server or "")) or \
                limits and not re.fullmatch(r"(?:memory|cpus|pids|tmp)=[A-Za-z0-9.]{1,20}"
                                            r"(?:,(?:memory|cpus|pids|tmp)=[A-Za-z0-9.]{1,20}){0,3}", limits) or \
                any(not isinstance(m, str) or not m or len(m) > 4000 or "\n" in m or "\0" in m for m in mounts) or \
                not (limits or mounts):
            raise ValueError("invalid start, server, limits or folders")
        words = [*(["--limits", limits] if limits else []), *[w for m in mounts for w in ("--mount", m)],
                 *(["--keep"] if keep else [])]
        return self.agents_json(host, ["mcp", "change", *words, "--json", "--", server, start], timeout=900)

    def service_remove(self, host, start, name):
        """`sandbox-ai service remove START NAME --json` on HOST: a service added while it runs, ended."""
        if not valid_run(start) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}", str(name or "")):
            raise ValueError("invalid start or service")
        return self.agents_json(host, ["service", "remove", "--json", "--", start, name], timeout=300)

    @staticmethod
    def agents_args(start, agent=None, *words):
        if not valid_run(start) or agent is not None and agent not in AGENTS:
            raise ValueError("invalid start or agent")
        return [*words, "--", start, *([agent] if agent is not None else [])]

    def session_parts(self, host, start):
        """`sandbox-ai session parts START --json` on HOST (session_parts.py): what the running start's sandbox has
        now, part by part ({"start", "run", "state", "parts": [{"kind", "option", "how"}], "options", "verdicts",
        "notes"}), every text escaped. HostTooOld for a sandbox-ai there without it; ValueError for anything else."""
        if not valid_run(start):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "session", "parts", start, "--json", timeout=120)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("parts"), list):
            text = (err or out or "").strip()
            if host != "local" and ("invalid choice" in text or self.TOO_OLD.search(text)):
                raise HostTooOld(host, ("session", "parts"), ["parts"], needs=self.version()
                                 if hasattr(self, "version") else None)
            raise ValueError(printable((text.splitlines() or [f"exit status {status}"])[-1])[:500])
        return self.shaped_parts(data, start)

    def session_parts_all(self, host):
        """`sandbox-ai session parts --all --json` on HOST: every running start's parts in one command, as ({start name:
        what session_parts gives}, {start name: why it could not be read}). HostTooOld for a sandbox-ai there without
        `--all`; ValueError for anything else."""
        status, out, err = self.host_run(host, "session", "parts", "--all", "--json", timeout=180)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("starts"), list):
            text = (err or out or "").strip()
            if host != "local" and (re.search(r"unrecognized arguments|invalid choice", text)
                                    or self.TOO_OLD.search(text)):
                raise HostTooOld(host, ("session", "parts", "--all"), ["--all"], needs=self.version()
                                 if hasattr(self, "version") else None)
            raise ValueError(printable((text.splitlines() or [f"exit status {status}"])[-1])[:500])
        found, failed = {}, {}
        for item in data["starts"][:200]:
            if not isinstance(item, dict) or not isinstance(item.get("start"), str):
                continue
            name = printable(item["start"])[:80]
            if isinstance(item.get("parts"), list):
                found[name] = self.shaped_parts(item, name)
            else:
                failed[name] = printable(str(item.get("error") or "no answer"))[:500]
        return found, failed

    def shaped_parts(self, data, start):
        """session parts' DATA (one start) with every text escaped and bounded (session_parts' answer)."""
        def words(value):
            return [printable(str(word))[:2000] for word in value] if isinstance(value, list) and \
                all(isinstance(word, str) for word in value) else None
        parts = [{"kind": printable(str(item.get("kind") or ""))[:40], "option": words(item.get("option")),
                  "how": "added" if item.get("how") == "added" else "start"}
                 for item in data["parts"] if isinstance(item, dict) and words(item.get("option"))]
        verdicts = {}
        for option, verdict in (data.get("verdicts") or {}).items() if isinstance(data.get("verdicts"), dict) else ():
            if isinstance(option, str) and option.startswith("--") and isinstance(verdict, dict) and \
                    verdict.get("verdict") in ("live", "restart"):
                verdicts[option] = {"verdict": verdict["verdict"],
                                    **{key: printable(str(verdict[key]))[:300] for key in ("command", "why")
                                       if isinstance(verdict.get(key), str)}}
        found = {"start": printable(str(data.get("start") or start))[:80], "run": printable(str(data.get("run") or ""))
                 [:80], "state": printable(str(data.get("state") or ""))[:20], "parts": parts,
                 "options": words(data.get("options")) or [], "verdicts": verdicts,
                 "notes": [printable(str(note))[:500] for note in data.get("notes") or [] if isinstance(note, str)][:20]}
        if isinstance(data.get("components"), list):  # (what runs for the start: the Sessions page's part rows, the
            # Operator's header, the Board's Tor row; a sandbox-ai without it sends none and the key stays out)
            found["components"] = [self.session_component(item, words) for item in data["components"][:200]
                                   if isinstance(item, dict)]
        return found

    @staticmethod
    def session_component(item, words):
        """One of session parts' "components" (a part that runs for the start) with every text escaped and bounded:
        {"kind", "name", "state", "fact", "why", "expected", "container", "since", "how", "option", "detail"}."""
        def text(value, limit=300):
            return printable(str(value))[:limit] if isinstance(value, (str, int)) and not isinstance(value, bool) \
                else None
        detail = item.get("detail") if isinstance(item.get("detail"), dict) else {}
        return {"kind": text(item.get("kind"), 40) or "", "name": text(item.get("name"), 200) or "",
                "state": text(item.get("state"), 20) or "", "fact": text(item.get("fact")) or "",
                "why": text(item.get("why")) or "", "expected": item.get("expected") is not False,
                "container": text(item.get("container"), 200), "since": text(item.get("since"), 40),
                "how": item.get("how") if item.get("how") in ("start", "added") else None,
                "option": words(item.get("option")),
                "detail": {text(key, 40): value if isinstance(value, bool) or value is None else
                           [text(v, 100) for v in value[:20]] if isinstance(value, list) else text(value)
                           for key, value in list(detail.items())[:20] if isinstance(key, str)}}

    def agents_list(self, host, start):
        """`sandbox-ai agents list START --json` on HOST: its agents (lead, companions, helpers), its team, what it
        can take ("can")."""
        return self.agents_json(host, ["agents", "list", "--json", *self.agents_args(start)], timeout=120)

    def agents_add(self, host, start, agent, helper=False, dry_run=False, model=None, provider=False, yes=False):
        """`sandbox-ai agents add START AGENT [--helper [--model MODEL | --provider] [--yes]] [--dry-run] --json` on
        HOST (MODEL, PROVIDER: where a helper's model runs in a run with --llm; YES: what was asked is answered)."""
        flags = [*(["--helper"] if helper else []), *(["--model", model] if helper and model else []),
                 *(["--provider"] if helper and provider else []), *(["--yes"] if helper and yes else []),
                 *(["--dry-run"] if dry_run else []), "--json"]
        return self.agents_json(host, ["agents", "add", *flags, *self.agents_args(start, agent)])

    def agents_check(self, host, start, agent):
        """agents_add's dry run (a companion): what it would do and open; nothing is done."""
        return self.agents_add(host, start, agent, dry_run=True)

    def agents_helper_check(self, host, start, agent, model=None, provider=False, yes=False):
        """agents_add's dry run for a helper: every check of its add (the helper's own start's too); nothing is done."""
        return self.agents_add(host, start, agent, True, True, model, provider, yes)

    def team_add_member_check(self, host, team, agent, role=None, own=None, vpn=None, provider=False):
        """team_add_member's dry run: every check and the launcher's dry run of its start; nothing starts."""
        return self.team_add_member(host, team, agent, role, own, vpn, dry_run=True, provider=provider)

    def agents_remove(self, host, start, agent, helper=False):
        """`sandbox-ai agents remove START AGENT [--helper] --json` on HOST."""
        return self.agents_json(host, ["agents", "remove", *(["--helper"] if helper else []), "--json",
                                       *self.agents_args(start, agent)])

    def restart_answers(self, host, command):
        """(the answers of a restart's questions - {"again", "kept"} - that the sandbox-ai on HOST takes with COMMAND
        (mode, mcp, agents: ANSWERS_SINCE), its version) - (None, None) when its version is not known. No SSH: this
        machine's copy (hosts.RESTART_ANSWERS_SINCE: it takes them all; else its version), another host's kept status
        (hosts list). Bug class B2: an older host gets its restart without words it would refuse."""
        try:
            if host == "local":
                if hasattr(self.module("hosts"), "RESTART_ANSWERS_SINCE"):
                    return {"again", "kept"}, None
                version = self.version()
            else:
                version = (self.host_statuses(cached=True).get(host) or {}).get("version")
        except Exception as _exc:  # noqa: BLE001 - no list of hosts, a damaged status: not known
            applog.swallowed("backend", "SandboxAI.restart_answers: the host's version is not known", _exc)
            return None, None
        parts = tuple(int(x) for x in re.findall(r"\d+", str(version or ""))[:3])
        if len(parts) < 3:
            return None, None
        return {kind for kind, since in ANSWERS_SINCE[command].items() if parts >= since}, str(version)

    def restart_answers_checked(self, host, command):
        """restart_answers for a worker (SSH): a kept status that says older and was read longer than STATUS_TTL ago
        is asked again first (hosts.verified_version, through host_run) - the host may have updated itself since (its
        update mode auto, its own update, pip), and an updated host would get its restart without the answers
        (class review R2B-2)."""
        hosts = self.module("hosts")
        if host != "local" and hasattr(hosts, "verified_version"):
            try:
                hosts.verified_version(host, max(ANSWERS_SINCE[command].values()),
                                       command=lambda name, args, timeout: self.host_run(name, *args, timeout=timeout))
            except Exception as _exc:  # noqa: BLE001 - not asked: the kept status decides, as before
                applog.swallowed("backend", "SandboxAI.restart_answers_checked: the host's version was not asked", _exc)
        return self.restart_answers(host, command)

    def takes_open_only(self, host="local"):
        """True when the sandbox-ai on HOST knows `approvals allow|deny --open-only` (r3 M6): the copy that takes every
        answer of a restart (RESTART_ANSWERS_SINCE) - this machine's by its hosts module, another's by its kept
        version. Not known or older: False (the answer goes without it, as before)."""
        taken, _ = self.restart_answers(host, "agents")
        return bool(taken) and "kept" in taken

    def agents_restart_argv(self, host, start, agent, again=()):
        """argv for a terminal of `sandbox-ai agents add START AGENT --restart [AGAIN]` on HOST: the start started again
        with --with AGENT (a restart ends what runs in it: only on the human's word). AGAIN: the answers to what its run
        released for the run and to what you kept 'always' (again_args), asked in the app first."""
        return self.host_terminal(host, "agents", "add", "--restart", *again_args(again),
                                  *self.agents_args(start, agent))

    def agents_swap_check(self, host, start, agent):
        """`sandbox-ai agents swap START AGENT --dry-run --json` on HOST: what replacing the start's own agent by
        AGENT does ("message", "state", "back": AGENT's HOME comes back, "parked_options"), or its refusal."""
        return self.agents_json(host, ["agents", "swap", "--dry-run", "--json", *self.agents_args(start, agent)])

    def agents_swap_argv(self, host, start, agent, again=()):
        """argv for a terminal of `sandbox-ai agents swap START AGENT --yes [AGAIN]` on HOST: the start started again
        with AGENT as its agent (a restart: only on the human's word, asked in the app; AGAIN as agents_restart_argv's)."""
        return self.host_terminal(host, "agents", "swap", "--yes", *again_args(again), *self.agents_args(start, agent))

    AGENT_TERMINALS = (("attach",), ("activity", "--session"))

    def agents_drop_restart_argv(self, host, start, agent):
        """argv for a terminal of `sandbox-ai resume START --restart --drop-option with=AGENT` on HOST: the start
        started again without a companion it was given at the start (a restart ends what runs in it: only on the
        human's word)."""
        if not valid_run(start) or agent not in AGENTS:
            raise ValueError("invalid start or agent")
        return self.host_terminal(host, "resume", "--restart", "--drop-option", f"with={agent}", "--", start)

    def agent_terminal_argv(self, host, words):
        """argv for a terminal of an agent's "terminal" WORDS (agents list/add): `attach START [--agent AGENT]`, or a
        helper's `activity --session START --follow --kind mcp` - only these, their names checked."""
        words = [str(word) for word in words or []]
        if words[:1] == ["attach"] and len(words) in (2, 4) and valid_run(words[1]) and (
                len(words) == 2 or words[2] == "--agent" and words[3] in AGENTS):
            return self.host_terminal(host, "attach", *(words[2:]), "--", words[1])
        if words[:2] == ["activity", "--session"] and len(words) == 6 and valid_run(words[2]) \
                and words[3:] == ["--follow", "--kind", "mcp"]:
            return self.host_terminal(host, *words)
        raise ValueError("not an agent's terminal")

    def team_from_session(self, host, start, name=None):
        """`sandbox-ai team from-session START [--name TEAM] --json` on HOST: the running start leads a new team."""
        if name is not None and not self.TEAM_NAME.fullmatch(str(name)):
            raise ValueError("a team's name: 1-20 of a-z, 0-9, '_' and '-'")
        return self.agents_json(host, ["team", "from-session", *(["--name", name] if name else []), "--json",
                                       *self.agents_args(start)])

    def team_add_member(self, host, team, agent, role=None, own=None, vpn=None, dry_run=False, provider=False,
                        yes=False):
        """`sandbox-ai team add-member TEAM AGENT [--role TEXT] [--model|--llm|--mode VALUE] [--vpn PROFILE]
        [--provider] [--yes] [--dry-run] --no-login-question --json` on HOST (OWN: {"--model"/"--llm"/"--mode": value};
        PROVIDER: its own provider in a team whose lead runs with --llm - asked in the app first; YES: the question its
        dry run named ("asks": another model on the lead's LM Studio) answered in the app)."""
        if not self.TEAM_NAME.fullmatch(str(team)) or agent not in AGENTS:
            raise ValueError("invalid team or agent")
        words = []
        if role is not None and str(role).strip():
            if not str(role).isprintable():
                raise ValueError("a role is one line of text")
            words += ["--role", str(role).strip()]
        for option, value in (own or {}).items():
            if option not in ("--model", "--llm", "--mode") or not isinstance(value, str) or not value.isprintable():
                raise ValueError("a member's own options are --model, --llm and --mode")
            if value.strip():
                words += [option, value.strip()]
        if provider:
            words.append("--provider")
        if yes:
            words.append("--yes")
        if vpn:
            if not self.VPN_PROFILE.fullmatch(str(vpn)):
                raise ValueError("invalid VPN profile")
            words += ["--vpn", vpn]
        return self.agents_json(host, ["team", "add-member", *words, *(["--dry-run"] if dry_run else []),
                                       "--no-login-question", "--json", "--", team, agent])

    def team_remove_member(self, host, team, member, delete_home=False, no_keep=False):
        """`sandbox-ai team remove-member TEAM MEMBER [--delete-home] --json` on HOST: that member stopped, out of the
        team. NO_KEEP: the question decided what of its run is saved (stop_keep): nothing more is."""
        if not self.TEAM_NAME.fullmatch(str(team)) or not (member in AGENTS or valid_run(member)):
            raise ValueError("invalid team or member")
        return self.agents_json(host, ["team", "remove-member", *(["--delete-home"] if delete_home else []),
                                       *(["--no-keep"] if no_keep else []), "--json", "--", team, member],
                                timeout=300)

    # == end of the parity agent's section ==

    # == starts on every host, resume and stop, MCP servers, net keep, privacy check, version, demo device: the
    # start/host agent's section ==
    # Each runs `sandbox-ai ...` on this machine ("local") or a host of `sandbox-ai hosts` (host_run, host_json,
    # host_terminal); every value that goes back as an argument is checked first (start_options.py-like rules of the
    # web interface: absolute paths, names, X.Y.Z) and never read as an option.

    def host_launch_options(self, name, agent, fresh=False):
        """The option strings `sandbox-ai AGENT` takes on host NAME: this machine's from the launcher's own parser,
        another host's from its `sandbox-ai AGENT --help` there (the option lines parsed; kept per host, agent and
        sandbox-ai version, for NET_OPTIONS_SECONDS without a known version; FRESH: asked now). ValueError: no
        answer."""
        if not (isinstance(agent, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", agent)):
            raise ValueError("not an agent")
        if name == "local":
            return {option for action in self.parser_actions() for option in action.option_strings}
        self.host_version_known(name)  # (a worker: SSH is fine here) a host just added says its version first
        try:
            version = (self.host_statuses(cached=True).get(name) or {}).get("version")
        except Exception as _exc:  # noqa: BLE001
            # (an older sandbox-ai, or no list of hosts: asked every NET_OPTIONS_SECONDS)
            applog.swallowed("backend", "SandboxAI.host_launch_options: an older sandbox-ai, or no list of host…", _exc)
            version = None
        cache = self.__dict__.setdefault("_launch_options", {})
        key = (name, agent, version)
        kept = cache.get(key)
        if kept is not None and not fresh and (version or time.time() - kept[0] < NET_OPTIONS_SECONDS):
            return set(kept[1])
        status, out, err = self.host_run(name, agent, "--help", timeout=60)
        found = help_options(out) if status == 0 else set()
        if not found:
            raise ValueError((err or out).strip()[-300:] or f"exit status {status}")
        cache[key] = (time.time(), found)
        return set(found)

    def host_launch_argv(self, name, agent, argv, agent_args=(), session=None):
        """argv of a start on host NAME in a terminal: launch_argv here, `ssh -tt ... sandbox-ai AGENT ...` there."""
        if name == "local":
            return self.launch_argv(agent, argv, agent_args, session)
        if session is not None and not valid_run(session):
            raise ValueError("a session name is letters, digits, '_', '.' or '-'")
        extra = ["--session", session] if session else []
        argv = self.host_as_given(name, agent, argv)
        if REDACT_OPTION not in argv and "--no-redact-activity" not in argv:
            argv = [*argv, *self.host_redaction(name, agent)]  # (this machine's setting reaches the host's start)
        return self.host_terminal(name, agent, *argv, *extra, *(["--", *agent_args] if agent_args else []))

    def cached_launch_options(self, name, agent=None):
        """The options host NAME's launcher takes for AGENT (any agent when None) as host_launch_options last read them,
        or None when not read yet: never asked here (a start in the window's thread must not wait for SSH)."""
        cache = self.__dict__.get("_launch_options", {})
        found = [(kept[0], kept[1]) for key, kept in cache.items()
                 if key[0] == name and (agent is None or key[1] == agent)]
        return set(max(found, key=lambda item: item[0])[1]) if found else None

    def host_version_known(self, name):
        """Ask host NAME for its sandbox-ai version (one short command through its shared SSH connection) when no
        status of it is kept yet (hosts.ask_version); for a worker, never the window's thread."""
        hosts = self.module("hosts")
        if name != "local" and hasattr(hosts, "ask_version"):
            try:
                hosts.ask_version(name, command=lambda host, args, timeout: self.host_run(host, *args, timeout=timeout))
            except Exception as _exc:  # noqa: BLE001 - an older or broken list of hosts: the version stays unknown
                applog.swallowed("backend", "SandboxAI.host_version_known: an older or broken list of hosts: th…", _exc)

    def host_knows_as_given(self, name, agent=None):
        """Host NAME's launcher takes --workspaces-as-given: its kept status names 0.1.78 or later (a small local
        file, no SSH: hosts.knows_workspaces_as_given, as the web asks it). The option is hidden from --help, so its
        options read never tell: the version alone does (review 6 A-N3; class review R1-6). Not known: False."""
        hosts = self.module("hosts")
        try:
            return bool(hasattr(hosts, "knows_workspaces_as_given") and hosts.knows_workspaces_as_given(name))
        except Exception as _exc:  # noqa: BLE001 - no list of hosts, a damaged status file: not known
            applog.swallowed("backend", "SandboxAI.host_knows_as_given: no list of hosts, a damaged status file…", _exc)
            return False

    def host_as_given(self, name, agent, argv):
        """ARGV for a start on host NAME with --workspaces-as-given when it names its workspace and that host's
        launcher is known to take the option (host_knows_as_given: its version as kept): the
        workspace chosen in the app is /work there too, never a project file in the SSH login's directory
        (sandbox-ai 0.1.78). An older host, or one not known yet, gets ARGV as it is (its launcher has no such rule
        or would refuse it)."""
        if name == "local":
            return self.as_given(argv)
        argv = list(argv)
        names_workspace = any(word == "--workspace" or word.startswith("--workspace=") for word in argv)
        if names_workspace and AS_GIVEN not in argv and self.host_knows_as_given(name, agent):
            argv.append(AS_GIVEN)
        return argv

    def host_dry_run(self, name, agent, argv):
        """(plan or None, message) of `sandbox-ai AGENT ARGV --dry-run` on host NAME (nothing starts there)."""
        if name == "local":
            status, out, err = self.call(agent, *self.as_given(argv), "--dry-run", timeout=60)
            if status == 124 and not (out or "").strip():  # (no answer in time: no refusal of the options)
                raise TimeoutError((err or "").strip() or "no answer within 60 s")
            return parse_dry_run(status, out, err)
        self.host_version_known(name)  # (a worker) a host just added: its version first, for host_as_given
        argv = self.host_as_given(name, agent, argv)
        status, out, err = self.host_run(name, agent, *argv, "--dry-run", timeout=90)
        if status == 255 or (status == 124 and not (out or "").strip()):
            # ssh's own failure (not reached, refused, a host key that changed) or nothing in time: no answer of that
            # host's launcher - never shown as its refusal of the options ("The launcher refuses: ssh: connect ...")
            raise HostUnreachable(name, (err or out or "").strip()[-600:] or f"exit status {status}")
        return parse_dry_run(status, out, err)

    def mcp_origins(self):
        """{name: the catalog it was added from, with "signed"/"unsigned"} of this machine's MCP servers
        (mcp.origin); {} for a sandbox-ai that does not record it."""
        mcp = self.module("mcp")
        if not hasattr(mcp, "origin"):
            return {}
        return {name: origin_text(mcp.origin(name, d)) for name, d in mcp.definitions().items()}

    def host_ssh_keys(self, name):
        """[{"name", "targets", "mode", "commands", "transfers", ...}] of the SSH keys of host NAME (`sandbox-ai ssh-keys list
        --json` there; this machine's from sandbox-ai's own module): their records, never a key (only the name of its secret)."""
        if name == "local":
            return [dict(entry) for entry in self.module("ssh_keys").load()]
        rows = self.host_json(name, "ssh-keys", "list", "--json", timeout=60)
        if not isinstance(rows, list):
            raise ValueError("the SSH keys there were not read: not a list")
        return [row for row in rows if isinstance(row, dict) and isinstance(row.get("name"), str)]

    def host_mcp_servers(self, name):
        """[(name, status, the starts it serves, what runs, the catalog it came from)] of the MCP servers defined on
        host NAME (`sandbox-ai mcp list --json` there; this machine's from sandbox-ai's own module)."""
        if name == "local":
            try:
                served = self.mcp_serving()
            except Exception as _exc:  # noqa: BLE001 - the starts could not be read: the servers are listed anyway
                applog.swallowed("backend", "SandboxAI.host_mcp_servers: the starts could not be read: the serv…", _exc)
                served = {}
            try:
                origins = self.mcp_origins()
            except Exception as _exc:  # noqa: BLE001 - the origin is only shown
                applog.swallowed("backend", "SandboxAI.host_mcp_servers: the origin is only shown", _exc)
                origins = {}
            return [(server, state, ", ".join(served.get(server, [])), what, origins.get(server, ""))
                    for server, state, what in self.mcp_servers()]
        data = self.host_json(name, "mcp", "list", "--json", timeout=60)
        if not isinstance(data, list):
            raise ValueError("not a list of MCP servers")
        self.__dict__.setdefault("_mcp_listed", {})[name] = [  # (host_mcp_notes: its problems and recommendations)
            entry for entry in data if isinstance(entry, dict) and re.fullmatch(MCP_NAME, str(entry.get("name") or ""))]
        rows = []
        for entry in data:
            if not isinstance(entry, dict) or not re.fullmatch(MCP_NAME, str(entry.get("name") or "")):
                continue
            serves = entry.get("serves") if isinstance(entry.get("serves"), list) else []
            definition = entry.get("definition") if isinstance(entry.get("definition"), dict) else {}
            rows.append((entry["name"], printable(str(entry.get("status") or ""))[:20],
                         printable(", ".join(str(s) for s in serves))[:300],
                         printable(burp_text(definition) if is_burp(definition) else
                                   endpoint_text(definition) if is_endpoint_server(definition) else
                                   str(entry.get("image") or entry.get("command") or ""))[:300],
                         origin_text(entry) if "catalog" in entry else ""))
        return rows

    def host_mcp_notes(self, name):
        """{server: {"problem": {time, what, why, fix} or None, "below": {key: value}}} of host NAME's MCP servers: what
        ended or failed a server's processes last (mcp.py's watch) and the limits below its catalog's recommendation.
        This machine: sandbox-ai's own module; a host: what its last `mcp list --json` said (host_mcp_servers)."""
        if name == "local":
            mcp = self.module("mcp")
            if not hasattr(mcp, "last_problem"):
                return {}
            found = {}
            try:
                own = set(mcp.read_config()[1])
            except (OSError, ValueError):
                own = set()
            for server, definition in mcp.definitions().items():
                problems = [p for p in (mcp.last_problem(i) for i in mcp.instances(server, include_stopped=True)) if p]
                problem = max(problems, key=lambda p: str(p.get("time") or "")) if problems else None
                below = mcp.below_recommended(definition) if "image" in definition or "rootfs" in definition else {}
                # The newer image its catalog pins (as last read here): Update takes it (sandbox-ai mcp update).
                newer = mcp.newer_pin(definition) if hasattr(mcp, "newer_pin") and server in own else None
                # Its instances that still run the image from before its update: Restart takes the new one.
                older = older_shown(mcp.older_instances(server, definition)) if hasattr(mcp, "older_instances") and \
                    ("image" in definition or "rootfs" in definition) else []
                # The risks of a folder of yours it mounts (`/`, your HOME, sandbox-ai's own folders, sockets, /tmp): the
                # red line of its row - said at its start too, but a log nobody read was the report M1's way
                warnings = [printable_text(text)[:600] for text in mcp.folder_warnings(server, definition)] \
                    if hasattr(mcp, "folder_warnings") and ("image" in definition or "rootfs" in definition) else []
                # What it needs by design that it is not given (frida: a device, onion-search: Tor): a status, no error
                needs = needs_shown(mcp.server_needs(definition)) if hasattr(mcp, "server_needs") else None
                if problem or below or newer or older or warnings or needs:
                    found[server] = {"problem": problem, "below": below, "newer": newer_shown(newer), "older": older,
                                     "warnings": warnings, **({"needs": needs} if needs else {})}
            return found
        found = {}
        for entry in self.__dict__.get("_mcp_listed", {}).get(name, []):
            problem = entry.get("last_problem") if isinstance(entry.get("last_problem"), dict) else None
            below = entry.get("below_recommended") if isinstance(entry.get("below_recommended"), dict) else {}
            newer = newer_shown(entry.get("newer"))
            older = older_shown(entry.get("older"))
            warnings = [printable_text(str(text))[:600] for text in entry.get("folder_warnings") or []
                        if isinstance(text, str)][:10]
            needs = needs_shown(entry.get("needs"))
            if problem or below or newer or older or warnings or needs:
                found[entry["name"]] = {**({"needs": needs} if needs else {}), "problem": {k: printable_text(str(problem.get(k) or ""))[:600]
                                                    for k in ("time", "what", "why", "fix", "log")} if problem else None,
                                        "below": {printable(str(k))[:20]: printable(str(v))[:20] for k, v in below.items()},
                                        "newer": newer, "older": older, "warnings": warnings}
        return found

    def host_burp_extension(self, host, name):
        """`sandbox-ai mcp burp extension --as NAME --json` on HOST: {"path", "sha256", "image"} of the extension jar
        written there for your own Burp; ValueError with what it said when it failed."""
        if not re.fullmatch(MCP_NAME, str(name)):
            raise ValueError("not an MCP server's name")
        status, out, err = self.host_run(host, "mcp", "burp", "extension", "--as", str(name), "--json", timeout=600)
        try:
            found = json.loads(out)
        except (ValueError, RecursionError):
            found = None
        if status != 0 or not isinstance(found, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(found.get("sha256"))):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}"))
        return {key: printable(str(found.get(key) or ""))[:500] for key in ("path", "sha256", "image")}

    def host_mcp_update(self, host, names, unsigned=False):
        """`sandbox-ai mcp update NAMES --yes --json` on HOST (no names: every server of its own from a catalog), asked
        first by the page (mcp-update): the catalogs read again there, each signature checked, the images pulled by
        digest. Its result ({"servers": [...], "updated": [names]}); ValueError with what it said when it failed."""
        names = [str(name) for name in names]
        if not all(re.fullmatch(MCP_NAME, name) for name in names):
            raise ValueError("not an MCP server's name")
        status, out, err = self.host_run(host, "mcp", "update", *names, "--yes", "--json",
                                         *(["--unsigned"] if unsigned else []), timeout=3600)
        try:
            result = json.loads(out)
        except (ValueError, RecursionError):
            result = None
        if status != 0 or not isinstance(result, dict):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}"))
        return result

    def host_mcp_allow(self, host, name, kind, value, keep=False):
        """`sandbox-ai mcp allow NAME --allow-tcp|--allow-host|--allow-private VALUE [--keep] --json` on HOST: a target
        released for the running server now (KEEP: in its definition too, for every start). KIND: tcp (IP:PORT), host
        (NAME:PORT) or network (CIDR). {"instances", "kept", "message"}; ValueError with what it said otherwise."""
        option = mcp_allow_option(kind, value)
        if not re.fullmatch(MCP_NAME, str(name)):
            raise ValueError("not an MCP server's name")
        status, out, err = self.host_run(host, "mcp", "allow", str(name), option, *(["--keep"] if keep else []),
                                         "--json", timeout=120)
        try:
            result = json.loads(out)
        except (ValueError, RecursionError):
            result = None
        if status != 0 or not isinstance(result, dict):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}"))
        return {"instances": [printable(str(n))[:80] for n in result.get("instances") or []],
                "kept": bool(result.get("kept")), "message": printable_text(str(result.get("message") or ""))[:1500]}

    def host_mcp_restart(self, host, name):
        """`sandbox-ai mcp restart NAME --older --json` on HOST, asked first by the page (mcp-instance-restart): each
        instance that runs an older image than its definition names stopped and started again as it was started.
        {"restarted": [...], "not_restarted": [{"instance", "why"}]}; ValueError with what it said when it failed."""
        if not re.fullmatch(MCP_NAME, str(name)):
            raise ValueError("not an MCP server's name")
        status, out, err = self.host_run(host, "mcp", "restart", str(name), "--older", "--json", timeout=900)
        try:
            result = json.loads(out)
        except (ValueError, RecursionError):
            result = None
        if not isinstance(result, dict):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}"))
        return {"restarted": [printable(str(n))[:80] for n in result.get("restarted") or []],
                "not_restarted": [{"instance": printable(str(n.get("instance")))[:80],
                                   "why": printable_text(str(n.get("why") or ""))[:600]}
                                  for n in result.get("not_restarted") or [] if isinstance(n, dict)]}

    def host_mcp_logs(self, host, name, lines=200):
        """The text of `sandbox-ai mcp logs NAME --lines LINES` on HOST: where its logs are, the newest lines of its
        supervisor.log (the server's own error output marked mcp-server:), its failed tool calls with their error
        text, why it ended, what its rules refused (the user, 2026-11-29: no log said why radare2 opened no file).
        ValueError with what it said when it failed (an older sandbox-ai there has no `mcp logs`: mcp show NAME)."""
        if not re.fullmatch(MCP_NAME, str(name)):
            raise ValueError("not an MCP server's name")
        status, out, err = self.host_run(host, "mcp", "logs", str(name), "--lines", str(int(lines)), timeout=60)
        if status != 0:
            said = (err or out).strip()  # (an older sandbox-ai: said as too old, so that its warning offers Update)
            old = self.too_old_text(host, (status, out, err), ("mcp", "logs")) or (local_too_old("mcp logs") if (
                host in (None, "local") and status == 2 and "invalid choice" in said) else None)
            raise ValueError(old or printable_text(said[-1500:] or f"exit status {status}"))
        return printable_text(out[-400000:])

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
        status, out, err = self.host_run(host, "outdated", "--update", "--yes", "--json", *only_words(only),
                                         *(["--restart"] if restart else []), timeout=OUTDATED_UPDATE_SECONDS)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}")) from None
        done = data.get("done") if isinstance(data, dict) and isinstance(data.get("done"), dict) else {}
        return outdated_data(data), [printable_text(str(e))[:600] for e in done.get("errors") or []]

    # everything in one go (sandbox-ai update --all): Settings › Updates, Update everything…
    def has_update_all(self):
        return (self.directory / "update_all.py").is_file()

    def update_all_args(self, hosts=(), newest=False):
        return [*(["--newest"] if newest else []), *([f"--hosts={','.join(hosts)}"] if hosts else [])]

    def update_all_plan(self, hosts=(), newest=False):
        """`sandbox-ai update --all --dry-run --json [--newest] [--hosts=A,B]` here: update_all_data's "plan" (it reads
        the release source, the catalogs and Podman; it changes nothing). ValueError with what it said."""
        status, out, err = self.call("update", "--all", "--dry-run", "--json", *self.update_all_args(hosts, newest),
                                     timeout=1200)
        try:
            return update_all_data(json.loads(out))["plan"]
        except (ValueError, RecursionError):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}")) from None

    def update_all_run(self, hosts=(), newest=False):
        """`sandbox-ai update --all --yes --no-restart --json ...` here, asked first by the caller (its plan shown):
        (update_all_data, exit status). What it says while it runs is its standard error (watching()); the sessions
        on an older image come back in "restart" - the caller asks about them (update_all_restart)."""
        status, out, err = self.call("update", "--all", "--yes", "--no-restart", "--json",
                                     *self.update_all_args(hosts, newest), timeout=8 * 3600)
        try:
            return update_all_data(json.loads(out)), status
        except (ValueError, RecursionError):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}")) from None

    def update_all_restart(self, pending):
        """Each start of PENDING (update_all_data's "restart"."pending") restarted where it runs - `sandbox-ai resume
        NAME --restart`, an MCP server's instances `sandbox-ai mcp restart NAME` -, asked first by the caller:
        [{"name", "host", "ok", "said"}]."""
        done = []
        for entry in pending:
            host = entry.get("host") or "local"
            args = ["mcp", "restart", entry["name"]] if entry.get("kind") == "mcp" else \
                ["resume", "--restart", entry["name"]]
            status, out, err = self.host_run(host, *args, timeout=900)
            done.append({"name": entry["name"], "host": entry.get("host"), "ok": status == 0,
                         "said": "" if status == 0 else printable_text(
                             said_fix.ending(err or out, f"exit status {status}"))[:1500]})
        return done

    def set_outdated_mode(self, category, mode, host="local"):
        """`sandbox-ai defaults set mcp_update_mode|toolchain_update_mode MODE` on HOST, asked first by the caller
        (outdated-mode). ValueError with what it said when it failed."""
        key = OUTDATED_KEYS.get(category)
        if key is None or mode not in OUTDATED_MODES:
            raise ValueError("not an update mode of what runs")
        status, out, err = self.host_run(host, "defaults", "set", key, mode, timeout=60)
        if status != 0:
            raise ValueError(printable_text((err or out).strip()[-600:] or f"exit status {status}"))
        return mode

    def host_mcp_check(self, host, names=()):
        """`sandbox-ai mcp check NAMES --json` on HOST (no names: --all): each server started as a start starts it,
        MCP initialize and tools/list, stopped again. [{"server", "result": "ok" | "failed" | "skipped", "tools",
        "seconds", "reason", "fix", "note", "log"}] (texts printable, bounded); ValueError when it gave no rows."""
        names = [str(name) for name in names]
        if not all(re.fullmatch(MCP_NAME, name) for name in names):
            raise ValueError("not an MCP server's name")
        status, out, err = self.host_run(host, "mcp", "check", *(names or ["--all"]), "--json",
                                         timeout=60 + 200 * max(len(names), 1) if names else 3600)
        try:
            rows = json.loads(out)
        except (ValueError, RecursionError):
            rows = None
        if not isinstance(rows, list):
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}"))
        found = []
        for row in rows:
            if not isinstance(row, dict) or not re.fullmatch(MCP_NAME, str(row.get("server") or "")):
                continue
            result = row.get("result") if row.get("result") in ("ok", "failed", "skipped") else "failed"
            found.append({"server": row["server"], "result": result,
                          "tools": row.get("tools") if isinstance(row.get("tools"), int) else None,
                          "seconds": row.get("seconds") if isinstance(row.get("seconds"), (int, float)) else None,
                          **{key: printable_text(str(row.get(key) or ""))[:1500] or None
                             for key in ("reason", "fix", "note", "log")},
                          **({"needs": needs_shown(row["needs"])} if needs_shown(row.get("needs")) else {})})
        return found

    def host_mcp_selftest(self, host, names=()):
        """`sandbox-ai mcp selftest NAMES --json` on HOST (no names: every server): each server really started, spoken
        MCP to and stopped again. [{"name", "ok", "seconds", "tools", "reason", "fix"}] (texts printable, bounded);
        ValueError when it gave no rows, OlderSandboxAI when HOST's sandbox-ai does not know the command."""
        names = [str(name) for name in names]
        if not all(re.fullmatch(MCP_NAME, name) for name in names):
            raise ValueError("not an MCP server's name")
        status, out, err = self.host_run(host, "mcp", "selftest", *names, "--json",
                                         timeout=120 + 100 * max(len(names), 1) if names else 7200)
        try:
            rows = json.loads(out)
        except (ValueError, RecursionError):
            rows = None
        if not isinstance(rows, list):
            if status == 2 or "invalid choice" in err or "unrecognized arguments" in err:
                raise OlderSandboxAI(host)
            raise ValueError(printable_text((err or out).strip()[-1500:] or f"exit status {status}"))
        found = []
        for row in rows:
            if not isinstance(row, dict) or not re.fullmatch(MCP_NAME, str(row.get("name") or "")):
                continue
            try:  # (what fixes a failed one, as the plan's items: the Test offers them - live_fixes)
                fixes = checked_fix_plan(json.dumps({"fixes": row.get("fixes") or []}))["fixes"]
            except ValueError:
                fixes = []
            found.append({"name": row["name"], "ok": row.get("ok") is True, "fixes": fixes,
                          "tools": row.get("tools") if isinstance(row.get("tools"), int) else None,
                          "seconds": row.get("seconds") if isinstance(row.get("seconds"), (int, float)) else None,
                          **{key: printable_text(str(row.get(key) or ""))[:1500] or None for key in ("reason", "fix")},
                          **({"needs": needs_shown(row["needs"])} if needs_shown(row.get("needs")) else {})})
        return found

    def host_mcp_list(self, name):
        """[{"name", "status", "limits", "instances", "kind", "own", "definition", "builtin_defaults", ...}] of the MCP
        servers of host NAME, as `sandbox-ai mcp list --json` there lists them (this machine: sandbox-ai's own module,
        mcp.server_list); a server without one of these keys comes from an older sandbox-ai. ValueError: not read."""
        if name == "local":
            mcp = self.module("mcp")
            if hasattr(mcp, "server_list"):
                try:
                    served = self.mcp_serving()
                except Exception as _exc:  # noqa: BLE001 - the starts could not be read: the servers are listed anyway
                    applog.swallowed("backend", "SandboxAI.host_mcp_list: the starts could not be read: the ser…", _exc)
                    served = {}
                return mcp.server_list(served)
        data = self.host_json(name, "mcp", "list", "--json", timeout=60)
        if not isinstance(data, list):
            raise ValueError("not a list of MCP servers")
        return [entry for entry in data if isinstance(entry, dict) and re.fullmatch(MCP_NAME, str(entry.get("name")))]

    def host_mcp_catalog(self, name, catalogs=()):
        """([(prefix, entry)], problems) of the MCP catalogs as `sandbox-ai mcp catalog [--catalog SOURCE]...` on host
        NAME lists them (its lines read; an entry: {"name", "network", "hosts", "title", "digest" (only "published" is
        known), "_signature": {"state"}}). This machine without CATALOGS: sandbox-ai's own module (every field)."""
        if name == "local" and not catalogs:
            entries, problems = self.mcp_catalog()
            label = getattr(self.module("mcp"), "catalog_label", None)
            return [(prefix, {**entry, "_catalog_name": printable(label(entry["_catalog"]))[:300]}
                     if label and isinstance(entry.get("_catalog"), str) else entry)
                    for prefix, entry in entries], problems
        # The whole entries as this machine's module gives them (`mcp catalog --json` there, since 0.1.95): Add… shows
        # the same fields for a host's entry - its folders with their container paths and reasons, its variables, its
        # limits. Only a host older than that answers with its lines: the entry's line alone ("_listed").
        args = ("mcp", "catalog", *catalog_options(catalogs))
        status, out, err = self.host_run(name, *args, "--json", timeout=150)
        try:
            document = json.loads(out)
        except (ValueError, RecursionError):
            document = None
        if isinstance(document, dict) and isinstance(document.get("entries"), list):
            found = [entry for entry in (self.remote_catalog_entry(item, catalogs) for item in document["entries"])
                     if entry is not None]
            problems = [printable(str(p))[:600] for p in document.get("problems") or [] if isinstance(p, str)][:20]
            return found, problems
        if status == 2 and re.search(r"unrecognized arguments", err or ""):  # before 0.1.95: its lines
            status, out, err = self.host_run(name, *args, timeout=150)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        found = []
        for line in out.splitlines():
            match = MCP_CATALOG_LINE.fullmatch(line.rstrip())
            if not match:
                continue
            network, _, hosts = match["network"].partition(" ")
            found.append((match["prefix"], {
                "name": match["name"], "network": mcp_network(printable(network)), "hosts": printable(hosts).split(),
                "title": printable(match["title"]), "digest": None if match["unpublished"] else "published",
                "_signature": {"state": {"signed": "good", "SIGNATURE BAD": "bad"}.get(match["signature"], "unsigned")},
                "_listed": True, "_catalog_name": self.catalog_name(match["prefix"], catalogs)}))
        problems = [printable(line)[:600] for line in (err or "").splitlines() if line.strip()][:20]
        return found, problems

    def remote_catalog_entry(self, item, catalogs=()):
        """(prefix, entry) of one entry of `mcp catalog --json` on a host, in the shape this machine's catalog module
        gives (what AddServerDialog reads): its name, title, description, network and hosts, published or not, its
        signature, the variables and folders it takes, the limits it recommends - every text printable and bounded
        (an unsigned catalog of that host is anyone's text), anything else left out. None: not an entry."""
        if not isinstance(item, dict) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", str(item.get("name"))):
            return None
        prefix = str(item.get("prefix") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", prefix):
            return None

        def text(value, limit=300):
            return printable(" ".join(str(value or "").split()))[:limit]
        env = [{"name": v["name"], "description": text(v.get("description"), 500), "secret": v.get("secret") is True,
                "required": v.get("required") is True}
               for v in item.get("env") or [] if isinstance(v, dict) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}",
                                                                                      str(v.get("name")))]
        mounts = [{"target": str(v["target"]), "required": v.get("required") is True,
                   "description": text(v.get("description"))}
                  for v in item.get("mounts") or [] if isinstance(v, dict) and isinstance(v.get("target"), str)
                  and re.fullmatch(r"/[A-Za-z0-9._/-]{0,199}", v["target"])]
        limits = {key: value for key, value in (item.get("limits") or {}).items()
                  if key in ("memory", "cpus", "pids", "tmp") and isinstance(value, (str, int, float))
                  and not isinstance(value, bool) and re.fullmatch(r"[0-9.]{1,10}[kmgKMG]?", str(value))} \
            if isinstance(item.get("limits"), dict) else {}
        signature = {"good": "good", "bad": "bad"}.get(str(item.get("signature")), "unsigned")
        entry = {"name": str(item["name"]), "title": text(item.get("title")),
                 "description": text(item.get("description"), 1000), "network": mcp_network(text(item.get("network") or "none", 20)),
                 "hosts": [text(h, 260) for h in item.get("hosts") or [] if isinstance(h, str)][:32],
                 "digest": "published" if item.get("published") else None, "_signature": {"state": signature},
                 "env": env, "mounts": mounts,
                 "_catalog_name": text(item.get("catalog")) if item.get("catalog") else self.catalog_name(prefix,
                                                                                                       catalogs)}
        if limits:
            entry["limits"] = limits
        terms = item.get("terms")
        if isinstance(terms, dict) and isinstance(terms.get("name"), str) and isinstance(terms.get("url"), str):
            # (the license terms to accept before it is added: the pages say it, the build plan carries the words)
            entry["terms"] = {"name": text(terms["name"], 120), "url": text(terms["url"], 300),
                              "build_only": terms.get("build_only") is True, "accepted": terms.get("accepted") is True}
        if isinstance(item.get("tool_timeout"), int) and not isinstance(item.get("tool_timeout"), bool):
            entry["tool_timeout"] = item["tool_timeout"]
        return prefix, entry

    def catalog_name(self, prefix, catalogs=()):
        """The catalog behind PREFIX of `mcp catalog`'s lines, for people (webui.catalog_name): sandbox-ai-mcp (mcp:),
        axross-mcp-hub (hub:), the Nth of CATALOGS for cN:."""
        try:
            mcp = self.module("mcp")
            label, defaults = mcp.catalog_label, dict(mcp.CATALOGS)
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: the prefix
            applog.swallowed("backend", "SandboxAI.catalog_name: an older sandbox-ai: the prefix", _exc)
            label, defaults = (lambda source: source), {}
        numbered = re.fullmatch(r"c([0-9]{1,2})", str(prefix))
        catalogs = list(catalogs or ())
        if numbered and int(numbered[1]) < len(catalogs):
            return printable(label(str(catalogs[int(numbered[1])])))[:300]
        return printable(label(defaults[prefix]) if prefix in defaults else str(prefix))[:300]

    def host_mcp_targets(self, name):
        """The agent starts on host NAME an MCP server can be attached to: the kept ones (mcp_attach_targets here,
        the sessions of `sandbox-ai list --json` there)."""
        if name == "local":
            return self.mcp_attach_targets()
        return [{"name": i.name, "agent": i.agent, "state": i.state, "mcp": []}
                for i in self.host_instances(name) if i.kind == "session"]

    def host_mcp_attach(self, name, server, start, restart=False, again=()):
        """mcp_attach on host NAME: {"attached", "message", ...}. ValueError: not attached."""
        if name == "local":
            return self.mcp_attach(server, start, restart, again) if again else self.mcp_attach(server, start, restart)
        if not re.fullmatch(MCP_NAME, str(server)) or not valid_run(start):
            raise ValueError("invalid server or start")
        status, out, err = self.host_run(name, "mcp", "attach", server, start, "--json",
                                         *(["--restart", *again_args(again)] if restart else []), timeout=600)
        refused = live_refused(status, out, err)  # (what fixes it there: live_fixes offers it, then attaches again)
        if live_offers(refused):
            raise refused
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            text = printable_text(str(refused) if refused is not None else (err or out).strip()[-1500:])
            raise ValueError(text or "not what sandbox-ai mcp attach says")
        return data

    def host_mcp_attach_live(self, host, start, server=None, helper=None, folder=""):
        """`sandbox-ai mcp attach NAME START --live --json` (or --helper AGENT START) on HOST (mcp_live). FOLDER: what the
        server's /work is for this start (mcp_work_mount: exchange, empty, workspace[:ro|rw] or a folder[:ro|rw]); empty:
        the server's own."""
        return self.mcp_live(host, start, server, helper, mount=folder)

    def host_mcp_detach_live(self, host, start, server=None, helper=None):
        """`sandbox-ai mcp detach NAME START --live --json` (or --helper AGENT START) on HOST (mcp_live)."""
        return self.mcp_live(host, start, server, helper, detach=True)

    def host_mcp_detach(self, host, start, server=None, helper=None):
        """`sandbox-ai mcp detach NAME START --json` (or --helper AGENT START) on HOST: the server out of a stopped or
        paused start's options, for its later starts (mcp_live's answer)."""
        return self.mcp_live(host, start, server, helper, detach=True, live=False)

    def host_mcp_copy(self, source, target, names, **choices):
        """`sandbox-ai mcp copy NAME... --from SOURCE --to TARGET --json` on this machine (mcp_copy_args: the check with
        dry_run, else the copy - asked first by the page - and with attach the start there given them now). Its answer
        {"from", "to", "servers": [plan], "attached", "written", "dry_run"} - also when the check found what TARGET
        cannot take as it is (each server's "problems", with their fixes). ValueError: refused (an older sandbox-ai
        there: the update to do), with sandbox-ai's reason."""
        args = mcp_copy_args(source, target, names, **choices)
        status, out, err = self.call(*args, timeout=3600 if not choices.get("dry_run", True) else 300)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("servers"), list):
            said = printable_text((err or out).strip())
            older = re.search(r"the sandbox-ai on ([a-z0-9][a-z0-9_-]{0,31}) does not know `sandbox-ai (mcp "
                              r"[a-z-]+)[^`]*` yet", said)
            if older:  # the update to do, in the app's words (and language)
                try:
                    version = self.version()
                except Exception as _exc:  # noqa: BLE001 - said without it
                    applog.swallowed("backend", "SandboxAI.host_mcp_copy: this machine's version is not known", _exc)
                    version = "?"
                raise HostTooOld(older[1], tuple(older[2].split()), [], needs=version)
            raise ValueError(said.removeprefix("sandbox-ai mcp: ")[-1500:] or f"exit status {status}")
        data["status"] = status
        data["said"] = [printable(line)[:600] for line in (err or "").splitlines() if line.strip()][-20:]
        return data

    def host_mcp_copy_check(self, source, target, names, **choices):
        """The check of a copy (host_mcp_copy with dry_run): what would be copied and what TARGET cannot take as it is;
        nothing is copied or written anywhere."""
        return self.host_mcp_copy(source, target, names, **{**choices, "dry_run": True})

    def host_mcp_elsewhere(self, target):
        """[(host, [{"name", "kind", "catalog"}], error or None)] of the MCP servers of your own on every host but
        TARGET (this machine and the hosts of `sandbox-ai hosts`): what "From another host…" offers. Each host is asked
        in a thread of its own (`mcp list --json` there); one that does not answer says why."""
        hosts = [host for host in ["local", *self.remote_hosts()] if host != target]
        found = {}

        def read(host):
            try:
                listed = self.host_mcp_list(host)
                found[host] = ([{"name": e["name"], "kind": printable(str(e.get("kind") or ""))[:20],
                                 "catalog": printable(str(e.get("catalog") or ""))[:200]}
                                for e in listed if e.get("own", e.get("catalog") != "built-in")
                                and e.get("catalog") != "built-in" and not str(e["name"]).startswith("team-")], None)
            except Exception as exc:  # noqa: BLE001 - that host's row says why
                found[host] = ([], printable_text(str(exc))[:300])
        threads = [threading.Thread(target=read, args=(host,), name="mcp-elsewhere", daemon=True) for host in hosts]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(120)
        return [(host, *found.get(host, ([], "no answer"))) for host in hosts]

    def mcp_live(self, host, start, server=None, helper=None, detach=False, live=True, mount=""):
        """`sandbox-ai mcp attach NAME START --live --json` (HELPER: --helper AGENT in place of NAME; DETACH: `mcp
        detach ... --live --json`) on HOST: the server into (or out of) the running sandbox of START now, without a
        restart. Its answer ({"server", "start", "attached" or "detached", "agent_restart", "message", ...}) with
        "notes": what it said besides on its error output. ValueError: refused, with sandbox-ai's reason."""
        args = mcp_live_args(start, server, helper, detach, live, mount)
        self.require_options(host, tuple(args[:2]), [o for o in args if o in ("--live", "--helper", "--mount")])
        status, out, err = self.host_run(host, *args, timeout=600)
        data = None
        if status == 0:
            try:
                data = json.loads(out)
            except (ValueError, RecursionError):
                data = None
        refused = None
        if status != 0 and args[:2] == ["kits", "restart-agent"]:  # (refused for workspace changes: its JSON says which)
            with contextlib.suppress(ValueError, RecursionError, TypeError):
                refused = json.loads(out)
        if isinstance(refused, dict) and refused.get("code") == "workspace-changes":
            raise WorkspaceChanged(printable_text(str(refused.get("error") or ""))[:1500], [
                f"{printable(str(item.get('path')))[:300]} ({printable(str(item.get('change')))[:20]})"
                for item in refused.get("changes") or [] if isinstance(item, dict)][:50])
        structured = live_refused(status, out, err)  # (what fixes it: live_fixes offers it, then attaches again)
        if live_offers(structured):
            raise structured
        if not isinstance(data, dict):
            text = (err or out).strip()
            if host != "local" and status == 2 and re.search(
                    r"invalid choice|unrecognized arguments|the following arguments are required", text):
                # an older sandbox-ai there (0.1.77 has no mcp detach): "update it", not its usage (review 6 W-F2)
                raise HostTooOld(host, tuple(args[:2]), [o for o in args if o in ("--live", "--helper")] or
                                 [args[1]])
            # the command's prefix off: "sandbox-ai mcp: " (its errors; every message from 0.1.95 on), "sandbox-mcp: "
            # (the rest, before)
            lines = [re.sub(r"^(?:sandbox-ai mcp|sandbox-mcp): ", "", line)
                     for line in text.splitlines() if line.strip()]
            # each line on its own: a line break stays one (printable would write it as \x0a)
            raise ValueError("\n".join(printable(line) for line in lines[-5:])[-800:] or f"exit status {status}")
        message = data.get("message") if isinstance(data.get("message"), str) else ""
        data["message"] = printable_text(message)[:2000]
        data["notes"] = [printable(line.strip())[:500] for line in (err or "").splitlines()
                         if line.strip() and line.strip() != message.strip()][:10]
        return data

    def host_kits_attach(self, host, args):
        """kits_live_args (`kits attach` or `plugins attach` … --json) on HOST: given to the running start now."""
        return self.kits_live(host, args)

    def host_kits_detach(self, host, args):
        """kits_detach_args (`kits detach` or `plugins detach` … --json) on HOST: taken out of the running start."""
        return self.kits_live(host, args)

    def host_agent_restart(self, host, start, accept=False):
        """`sandbox-ai kits restart-agent START --json` on HOST: its agent started again inside the running sandbox
        (ACCEPT: although its start files changed in the workspace; refused without: WorkspaceChanged)."""
        return self.kits_live(host, restart_agent_args(start, accept=accept))

    def kits_live(self, host, args):
        """`sandbox-ai ARGS` on HOST (kits_live_args, kits_detach_args, restart_agent_args): a kit, skill, command,
        subagent or plugin given to (taken out of) a running start, or its agent started again inside the sandbox. Its
        answer ({"message", "reload": [{"kind", "reload": auto|command|restart|sandbox, "command", "text"}], ...}),
        with "notes": what it said besides. ValueError: refused, with sandbox-ai's reason (an older sandbox-ai there:
        the update to do)."""
        args = list(args)
        if args[:2] not in (["kits", "attach"], ["kits", "detach"], ["kits", "restart-agent"], ["plugins", "attach"],
                            ["plugins", "detach"]) or args[-1] != "--json":
            raise ValueError("not a command for a running start's kits")
        status, out, err = self.host_run(host, *args, timeout=960)
        data = None
        if status == 0:
            try:
                data = json.loads(out)
            except (ValueError, RecursionError):
                data = None
        refused = None
        if status != 0 and args[:2] == ["kits", "restart-agent"]:  # (refused for workspace changes: its JSON says which)
            with contextlib.suppress(ValueError, RecursionError, TypeError):
                refused = json.loads(out)
        if isinstance(refused, dict) and refused.get("code") == "workspace-changes":
            raise WorkspaceChanged(printable_text(str(refused.get("error") or ""))[:1500], [
                f"{printable(str(item.get('path')))[:300]} ({printable(str(item.get('change')))[:20]})"
                for item in refused.get("changes") or [] if isinstance(item, dict)][:50])
        structured = live_refused(status, out, err)  # (paused, a restart, a plugin's hooks to review: live_fixes)
        if live_offers(structured):
            raise structured
        if not isinstance(data, dict):
            text = (err or out).strip()
            if host != "local" and status == 2 and re.search(r"invalid choice|unrecognized arguments", text):
                raise HostTooOld(host, tuple(args[:2]), [args[1]])
            lines = [re.sub(r"^sandbox-ai(?: kits| plugins)?: ", "", line) for line in text.splitlines() if line.strip()]
            head = next((index for index, line in enumerate(lines) if "--allow-findings" in line), None)
            if head is not None:  # (refused for its findings: the line that names the way and the first findings -
                shown = lines[head:head + 16]  # the offer to give it anyway rests on it; user 2026-12-13, bughunter)
                rest = len(lines) - head - len(shown)
                raise ValueError("\n".join(printable(line)[:400] for line in shown)
                                 + (f"\n  ... and {rest} more" if rest > 0 else ""))
            raise ValueError("\n".join(printable(line) for line in lines[-5:])[-800:] or f"exit status {status}")
        message = data.get("message") if isinstance(data.get("message"), str) else ""
        data["message"] = printable_text(message)[:2000]
        data["notes"] = [printable(str(note))[:500] for note in data.get("notes") or [] if isinstance(note, str)][:10]
        data["reload"] = [item for item in data.get("reload") or [] if isinstance(item, dict)][:10]
        return data

    def host_running_starts(self, host):
        """The running kept starts of HOST a kit or plugin can be given to now: [{"name", "agent", "state"}]."""
        return [entry for entry in self.host_mcp_targets(host) if entry.get("state") == "running"]

    def host_llm_endpoints(self, host):
        """The model servers registered on HOST (`sandbox-ai llm list --json` there; this machine: llm_endpoints),
        each checked as the wizard checks this machine's (wizard_llm.parse_endpoints)."""
        if host == "local":
            return self.llm_endpoints()
        from .wizard_llm import parse_endpoints
        status, out, err = self.host_run(host, "llm", "list", "--json", timeout=90)
        if status != 0:
            raise ValueError(printable_text((err or out).strip())[-500:] or f"exit status {status}")
        return parse_endpoints(out)[0]

    def host_llm_models(self, host, name, timeout=60):
        """[model] the server NAME of HOST offers now (`sandbox-ai llm models NAME --json` there, within TIMEOUT
        seconds): each {name, size, loaded, parameters, type, capabilities, families ...} as wizard_llm.parse_models
        checks it. ValueError: not answered (the server is down, say)."""
        from .wizard_llm import models_argv, parse_models
        status, out, err = self.host_run(host, *models_argv(name), timeout=timeout)
        if status != 0:
            raise ValueError(printable_text((err or out).strip())[-500:] or f"exit status {status}")
        return parse_models(out)

    def host_llm_providers(self, host, wait=60):
        """{provider id: {agent: {"api", "status", "note"}}} of the cloud providers HOST's sandbox-ai knows
        (`sandbox-ai llm providers --json` there; wizard_llm.parse_providers checks it): what each agent can do at
        OpenRouter, Mistral and Melious, the reasons included. {} for a sandbox-ai older than 0.2.72 (no such
        command) or one that does not answer: the Model choice then has only its general words."""
        from .wizard_llm import ProvidersTooOld, read_providers
        try:
            found = read_providers(lambda *argv, timeout=60: self.host_run(host, *argv, timeout=min(timeout, wait)))
        except ProvidersTooOld:
            return {}
        except ValueError as exc:
            applog.swallowed("backend", "SandboxAI.host_llm_providers: not answered: the general words", exc)
            return {}
        return {provider["id"]: provider["agents"] for provider in found}

    LLM_MODELS_SECONDS = 15  # a server that has not answered by then is listed without its models (the hint says why)
    LLM_MODELS_AT_ONCE = 8

    def host_llm_servers(self, host, endpoints=None, timeout=None):
        """The model servers of HOST for the Model choice beside the agent: every one `llm list --json` lists there
        (ENDPOINTS: that list, read already), each asked for its models (`llm models NAME --json`) - all of them at
        once (LLM_MODELS_AT_ONCE at a time), each within TIMEOUT seconds (LLM_MODELS_SECONDS; another host's a few
        more for SSH) - so NAME:MODEL is offered for that host's servers, not this machine's. A server that does not
        answer keeps what the list said, with "answered": False and "models_error" (why: the Model choice says it);
        one that answered has "answered": True. Never on the GUI thread (a background call)."""
        from concurrent.futures import ThreadPoolExecutor
        endpoints = [dict(e) for e in (self.host_llm_endpoints(host) if endpoints is None else endpoints)
                     if isinstance(e, dict) and isinstance(e.get("name"), str)]
        if not endpoints:
            return endpoints
        timeout = timeout or (self.LLM_MODELS_SECONDS if host == "local" else self.LLM_MODELS_SECONDS + 10)
        if any(isinstance(e.get("provider"), str) for e in endpoints):
            # (a cloud provider's server: what each agent can do there, with the reasons - Claude Code at Mistral)
            matrix = self.host_llm_providers(host, timeout)  # (within the same wait as the models')
            for endpoint in endpoints:
                if endpoint.get("provider") in matrix:
                    endpoint["provider_agents"] = matrix[endpoint["provider"]]
        # (this machine's too: a server added without --model, e.g. LM Studio on a laptop, listed no models, and only
        # its bare name was offered; one after another with a minute each, a few servers that were down took longer
        # than the whole read may and the choice listed none)
        with ThreadPoolExecutor(max_workers=min(self.LLM_MODELS_AT_ONCE, len(endpoints)),
                                thread_name_prefix="llm-models") as pool:
            asked = [(endpoint, pool.submit(self.host_llm_models, host, endpoint["name"], timeout))
                     for endpoint in endpoints]
            for endpoint, future in asked:
                try:
                    listed = future.result()
                    # (its names for the choice; what is known of each - size, parameters, what it can do - for the
                    # model picker's tags, sorts and filters: wizard_llm.picker_rows)
                    endpoint["models"] = [m["name"] if isinstance(m, dict) else m for m in listed]
                    endpoint["model_info"] = {m["name"]: m for m in listed if isinstance(m, dict)}
                    endpoint["answered"] = True
                except Exception as exc:  # noqa: BLE001 - not answered, whatever the reason: what the list said
                    applog.swallowed("backend", "SandboxAI.host_llm_servers: not answered, whatever the reason: …", exc)
                    endpoint["answered"] = False
                    endpoint["models_error"] = printable_text(str(exc).strip())[-300:] or type(exc).__name__
        return endpoints

    def host_connections(self, host, source, tail=5000, since=None):
        """What the connection proxy of HOST logged for SOURCE (the arguments of `sandbox-ai activity`: a run, --session
        NAME, --log-dir DIR or --project DIR): `activity SOURCE --kind=network --json --tail N` there, each record as
        a connection log's ({"time", "event", "method", "status", "url", "destination", "bytes_in", ...}: what
        summary() shows) with its "summary" and "verdict"."""
        found = []
        for record in self.host_activity(host, source, tail=tail, since=since, kinds=("network",)):
            details = record.get("details") if isinstance(record.get("details"), dict) else {}
            entry = {key: value for key, value in details.items() if isinstance(key, str)}
            if not isinstance(entry.get("event"), str):
                entry["event"] = str(entry.get("verdict") or "")
            entry["time"] = record.get("time") or ""
            entry["summary"] = record.get("summary") or ""
            if not entry.get("url") and not entry.get("destination") and isinstance(entry.get("target"), str):
                entry["host"] = entry["target"]
            found.append(entry)
        return found

    def host_log_summary(self, host, source):
        """`sandbox-ai logs DIR --json` (or `logs --project DIR --json`) on HOST: what its connection logs say in
        short - refusals, their targets, the requests per host (a dict). ValueError: not answered."""
        if len(source) == 2 and source[0] in ("--log-dir", "--project") and valid_directory(source[1]):
            args = ["logs", source[1], "--json"] if source[0] == "--log-dir" else \
                ["logs", f"--project={source[1]}", "--json"]
        else:
            raise ValueError("a log folder or a project folder")
        data = self.host_json(host, *args, timeout=120)
        if not isinstance(data, dict):
            raise ValueError("not what sandbox-ai logs says")
        return data

    def again_list(self, host, name):
        """What the stopped session NAME on HOST had released for the run by its last run and its resume offers again
        (`sandbox-ai keep NAME --last-run --json` there): {"start", "setting" (ask, yes, off), "items": [{"id",
        "kind", "value", "source", "scope", "offered", "why", ...}]}, every text printable. None when that host's
        sandbox-ai has no such option (older than this) or it is no kept session; ValueError for another failure."""
        if not valid_run(name):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "keep", name, "--last-run", "--json", timeout=60)
        if status == 2 and re.search(r"invalid choice|unrecognized arguments|unknown command", (err or "") + (out or "")):
            return None
        if status != 0:
            if "no kept session" in (err or "") or "nothing named" in (err or ""):
                return None
            raise ValueError(printable_text((err or out).strip()[-400:]) or f"exit status {status}")
        found = checked_keep_list(out)
        try:
            setting = json.loads(out).get("setting")
        except (ValueError, AttributeError, RecursionError):
            setting = None
        found["setting"] = setting if setting in ("ask", "yes", "off") else "ask"
        return found

    def kept_list(self, host, name):
        """What was kept 'always' for the project of the session NAME on HOST and whether its next start has it
        (`sandbox-ai keep NAME --kept-always --json` there): {"start", "project", "file", "items": [{"id", "kind",
        "value", "source", "option", "applied", "offered", "why"}]}, every text printable. None when that host's
        sandbox-ai has no such option (older than this: its restart asks nothing, as before) or it is no kept session;
        ValueError for another failure."""
        if not valid_run(name):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "keep", name, "--kept-always", "--json", timeout=60)
        if status == 2 and re.search(r"invalid choice|unrecognized arguments|unknown command", (err or "") + (out or "")):
            return None
        if status != 0:
            if "no kept session" in (err or "") or "nothing named" in (err or ""):
                return None
            raise ValueError(printable_text((err or out).strip()[-400:]) or f"exit status {status}")
        return checked_kept_list(out)

    def keep_list(self, host, name):
        """What the running start NAME on HOST got during its run that its project file lacks (`sandbox-ai keep NAME
        --json` there: its file there): {"start", "project", "can_save", "why", "setting", "items": [...], ...}, every
        text printable (checked_keep_list). None when that host's sandbox-ai has no such command (older than 0.2.18:
        its stop asks nothing, as before) or the start does not run; ValueError for any other failure."""
        if not valid_run(name):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "keep", name, "--json", timeout=90)
        if status == 2 and re.search(r"invalid choice|unrecognized arguments|unknown command", (err or "") + (out or "")):
            return None
        if status != 0:
            if "does not run" in (err or "") or "nothing named" in (err or ""):
                return None
            raise ValueError(printable_text((err or out).strip()[-400:]) or f"exit status {status}")
        return checked_keep_list(out)

    def keep_team_list(self, host, team):
        """What each running member of TEAM on HOST got during its run that the project file lacks (`sandbox-ai keep
        TEAM --team --json` there: the lead first, an item two members got listed once): {(host, member's start):
        listing with its "member"}. None when that host's sandbox-ai has no such command (its team stop asks nothing,
        as before); ValueError for any other failure."""
        if not self.TEAM_NAME.fullmatch(str(team)):
            raise ValueError("invalid team")
        status, out, err = self.host_run(host, "keep", team, "--team", "--json", timeout=150)
        if status == 2 and re.search(r"invalid choice|unrecognized arguments|unknown command", (err or "") + (out or "")):
            return None
        if status != 0:
            raise ValueError(printable_text((err or out).strip()[-400:]) or f"exit status {status}")
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError("not what sandbox-ai keep --team says") from None
        if not isinstance(data, dict) or not isinstance(data.get("members"), list):
            raise ValueError("not what sandbox-ai keep --team says")
        found = {}
        for member in data["members"][:20]:
            listing = checked_keep_list(json.dumps(member))
            if valid_run(listing["start"]):
                listing["member"] = printable(str(member.get("member") or ""))[:40] if isinstance(member, dict) else ""
                found[(host, listing["start"])] = listing
        return found

    def keep_save(self, host, name, ids):
        """`sandbox-ai keep NAME --yes --only ID ...` on HOST: the items IDS (of keep_list) saved into the start's
        project file there (asked first: the Stop question with its list, or the human's keep_at_stop save). The
        result {"project", "saved", "added", "new_file", "notes"}; ValueError when nothing was written."""
        if not valid_run(name):
            raise ValueError("invalid start")
        ids = [i for i in ids if isinstance(i, str) and KEEP_ID.fullmatch(i)]
        if not ids:
            return {"project": None, "saved": [], "added": [], "new_file": False, "notes": []}
        self.require_options(host, ("keep",), ["--only"])  # (HostTooOld is a ValueError: update the host)
        status, out, err = self.host_run(host, "keep", name, "--yes", "--json", *(f"--only={i}" for i in ids),
                                         timeout=90)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if status != 0 or not isinstance(data, dict) or "error" in data:
            said = data.get("error") if isinstance(data, dict) and isinstance(data.get("error"), str) else \
                (err or out).strip()[-400:]
            raise ValueError(printable_text(said) or f"exit status {status}")
        return {"project": printable(data.get("project") or "")[:4096],
                "saved": [printable(i)[:600] for i in data.get("saved") or [] if isinstance(i, str)],
                "added": [printable(a)[:600] for a in data.get("added") or [] if isinstance(a, str)],
                "new_file": data.get("new_file") is True,
                "notes": [printable(n)[:600] for n in data.get("notes") or [] if isinstance(n, str)]}

    def keep_selection(self, host, name):
        """What the running start NAME on HOST got during its run that its project file lacks, to keep a selection of it
        (`sandbox-ai keep NAME --json`, then `keep NAME --yes --only ID`: the Network allowances window): as keep_list.
        ValueError saying to update the host when that host's sandbox-ai has no `keep` or no `--only`; None when the
        start does not run (any more)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        self.require_options(host, ("keep",), ["--only", "--json"])  # (HostTooOld: update the host)
        result = self.host_run(host, "keep", name, "--json", timeout=90)
        too_old = self.too_old_text(host, result, "keep")
        if too_old:
            raise ValueError(too_old)
        status, out, err = result
        if status != 0:
            if "does not run" in (err or "") or "nothing named" in (err or ""):
                return None
            raise ValueError(printable_text((err or out).strip()[-400:]) or f"exit status {status}")
        return checked_keep_list(out)

    def session_saved_options(self, host, name):
        """The saved options of the kept session NAME on HOST (`sandbox-ai session options NAME --json` there):
        {"session", "state", "options": [long forms]}. None when HOST has no session of that name (a run without a
        kept start); ValueError saying to update the host when its sandbox-ai has no such command."""
        if not valid_run(name):
            raise ValueError("invalid session")
        self.require_options(host, ("session", "options"), ["--drop-option"])
        result = self.host_run(host, "session", "options", name, "--json", timeout=60)
        too_old = self.too_old_text(host, result, "session options")
        if too_old:
            raise ValueError(too_old)
        status, out, err = result
        if status != 0:
            if "No session named" in (err or "") or "No session named" in (out or ""):
                return None
            raise ValueError(printable_text((err or out).strip()[-400:]) or f"exit status {status}")
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError("not what sandbox-ai session options says") from None
        options = data.get("options") if isinstance(data, dict) else None
        if not isinstance(options, list) or not all(isinstance(o, str) for o in options):
            raise ValueError("not what sandbox-ai session options says")
        return {"session": printable(str(data.get("session") or name))[:200],
                "state": printable(str(data.get("state") or ""))[:40], "options": [printable(o)[:600] for o in options]}

    def session_drop_options(self, host, name, specs):
        """`sandbox-ai session options NAME --drop-option=SPEC ...` on HOST: the options SPECS (OPTION or OPTION=VALUE,
        without dashes) taken out of the kept session's saved options, for its later starts, without starting it. The
        lines it said (what was dropped); ValueError when nothing changed (also: update the host)."""
        if not valid_run(name):
            raise ValueError("invalid session")
        specs = [str(spec) for spec in specs if isinstance(spec, str) and spec and not spec.startswith("-")
                 and "\n" not in spec and len(spec) <= 640]
        if not specs:
            raise ValueError("nothing to take out")
        self.require_options(host, ("session", "options"), ["--drop-option"])
        result = self.host_run(host, "session", "options", name, *(f"--drop-option={spec}" for spec in specs),
                               "--json", timeout=60)
        too_old = self.too_old_text(host, result, "session options")
        if too_old:
            raise ValueError(too_old)
        status, out, err = result
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if status != 0 or not isinstance(data, dict) or data.get("saved") is not True:
            raise ValueError(printable_text((err or out).strip()[-400:]) or f"exit status {status}")
        return [printable(str(line))[:600] for line in data.get("changes") or [] if isinstance(line, str)]

    def keep_at_stop_known(self):
        """This sandbox-ai has `sandbox-ai keep` and its default keep_at_stop."""
        try:
            return "keep_at_stop" in getattr(self.launcher, "DEFAULTS_KEYS", ())
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.keep_at_stop_known failed (went on without it)", _exc)
            return False

    def keep_at_stop(self):
        """This machine's keep_at_stop: "ask" (the default), "save" or "off" - what a stop does with what the run got
        that its project file lacks (sandbox-ai's default, which the command line and the web interface read too)."""
        try:
            value = self.sandbox_defaults()[0].get("keep_at_stop")
        except Exception as _exc:  # noqa: BLE001 - not read: the default
            applog.swallowed("backend", "SandboxAI.keep_at_stop: the defaults were not read (ask)", _exc)
            value = None
        return value if value in KEEP_AT_STOP else KEEP_AT_STOP[0]

    def net_keep(self, name, run, every=False):
        """`sandbox-ai net show RUN --keep` (EVERY: --keep-all) on host NAME: what the run was given, kept for its
        project's later starts (into its trusted .sandbox-ai.json). (status, out, err)."""
        if not valid_run(run):
            return 2, "", "invalid run"
        try:
            self.require_options(name, ("net", "show"), ["--keep-all" if every else "--keep"])
        except HostTooOld as exc:
            return 2, "", str(exc)
        return self.host_run(name, "net", "show", run, "--keep-all" if every else "--keep", timeout=90)

    def privacy_check(self, name, paths, rules_dir=None, project=None, every=False):
        """`sandbox-ai privacy-check --json ...` on host NAME: ([{"repository", "rules", "scanned", "notes",
        "findings": [{"where", "path", "id", "severity", "reason", "line"}]}], problems: the lines it said on its error
        output, e.g. a repository refused). ValueError: no such answer."""
        status, out, err = self.host_run(name, *privacy_check_args(paths, rules_dir, project, every), timeout=600)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, list):
            raise ValueError((err or out).strip()[-800:] or f"exit status {status}")
        return [entry for entry in data if isinstance(entry, dict)], \
            [printable(line)[:600] for line in (err or "").splitlines() if line.strip()][:40]

    def version_details(self, name="local"):
        """(status, out, err) of `sandbox-ai version --verbose` on host NAME: where it is installed, its release
        keys, whether signed updates are required."""
        return self.host_run(name, "version", "--verbose", timeout=60)

    def host_doctor(self, name, engine="podman"):
        """[{check}] of `sandbox-ai doctor --backend ENGINE --json` on host NAME (the Hosts page's doctor with a
        backend of its choice). ValueError: no answer."""
        if engine not in ("podman", "bwrap", "both"):
            raise ValueError("the backend is podman, bwrap or both")
        status, out, err = self.host_run(name, "doctor", f"--backend={engine}", "--json", timeout=300)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, list):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return [entry for entry in data if isinstance(entry, dict)]

    def live_run(self, host, *args, timeout=600):
        """(status, out, err) of the live action `sandbox-ai ARGS --json` on HOST (its refusal one JSON line on stdout:
        live_refused); a sandbox-ai there without that --json is run as before, without it."""
        status, out, err = self.host_run(host, *args, "--json", timeout=timeout)
        if status == 2 and re.search(r"unrecognized arguments: .*--json", err or ""):
            return self.host_run(host, *args, timeout=timeout)
        return status, out, err

    def root_terminal(self, host, commands):
        """argv of root's COMMANDS (root_fix_commands: a fix's sudo lines) one after the other in a terminal on HOST
        (this machine: sh -c; another host: ssh -tt there, as its sandbox-ai is reached) - sudo asks there."""
        line = " && ".join(shlex.join(command) for command in commands)
        if host == "local":
            return ["sh", "-c", line]
        hosts = self.module("hosts")
        entry = hosts.load().get(host)
        if entry is None or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", str(host)):
            raise ValueError("invalid host")
        return [*hosts.ssh_base(entry, True), line]

    def demo_device(self, name, action, port=None):
        """`sandbox-ai demo-device start [--port PORT]|status|stop` on host NAME (the emulated serial device of the
        hardware-analysis preset). (status, out, err)."""
        return self.host_run(name, *demo_device_args(action, port), timeout=60)


# == a live action's refusal with its structure (sandbox-ai's --json of mcp/kits/plugins/toolchain attach, workspace
# add, devices add: launcher.live_refusal) - the app's live_fixes.py offers what fixes it, then does the action again ==

LIVE_CODES = ("fixes", "paused", "restart", "refused", "canary-paused")


def live_refused(status, out, err=""):
    """The refusal a live action printed on standard output OUT - one JSON line {"ok": false, "refused", "code",
    "restart", "resume", "fixes"} - as an AgentsRefused: CODE (LIVE_CODES), RESTART (checked words after sandbox-ai or
    None), RESUME (the start to resume first, checked, or None), FIXES (checked_fix_plan's: a fix a host's answer names
    that is not sandbox-ai's own is never offered). None for a success or an answer without that structure (an older
    sandbox-ai: the caller says its text as before)."""
    if status == 0:
        return None
    data = None
    for line in reversed([line for line in str(out or "").strip().splitlines() if line.strip()][-6:]):
        with contextlib.suppress(ValueError, RecursionError):
            found = json.loads(line)
            if isinstance(found, dict) and found.get("ok") is False and isinstance(found.get("refused"), str):
                data = found
                break
    if data is None:
        return None
    code = data.get("code") if data.get("code") in LIVE_CODES else "refused"
    try:
        fixes = tuple(checked_fix_plan(json.dumps({"fixes": data.get("fixes") or []}))["fixes"])
    except ValueError:
        fixes = ()
    restart = data.get("restart")
    restart = [str(word) for word in restart][:32] if isinstance(restart, list) and restart and all(
        isinstance(word, str) and "\n" not in word and "\0" not in word for word in restart) else None
    resume = data.get("resume") if isinstance(data.get("resume"), str) and valid_run(data.get("resume")) else None
    text = printable_text(str(data.get("refused") or ""))[:1500] or printable_text(str(err or "")).strip()[-800:]
    error = AgentsRefused(text or f"exit status {status}", code, {"restart": restart})
    error.fixes, error.resume = fixes, resume
    error.canary = printable_text(str(data.get("canary") or ""))[:300]  # (canary-paused: what the canary met)
    return error


def live_offers(refused):
    """Whether the live refusal REFUSED (live_refused's, or None) names a way on - fixes, a resume, a restart: raised
    as it is then; a plain refusal is said as before (its text, the findings' offer of kits attach and all)."""
    return refused is not None and (refused.code != "refused" or bool(refused.fixes))


class LiveDone(tuple):
    """(status, out, err) of a live action that was done, with FIXES: what it said besides that fixes something for it
    (devices add --json: the udev rule of a node your user cannot open)."""
    fixes = ()


def live_done(status, out, err):
    """(status, out, err) of a live action run with --json (live_run): done, its JSON answer {"ok": true, "fixes"} is
    read - OUT is then what it said (its error output), FIXES its checked fixes (LiveDone); anything else as it is."""
    if status != 0:
        return status, out, err
    try:
        data = json.loads(out)
    except (ValueError, RecursionError):
        return status, out, err
    if not isinstance(data, dict) or data.get("ok") is not True:
        return status, out, err
    try:
        fixes = tuple(checked_fix_plan(json.dumps({"fixes": data.get("fixes") or []}))["fixes"])
    except ValueError:
        fixes = ()
    done = LiveDone((0, err or "", ""))
    done.fixes = fixes
    return done


# The first words of a fix that is root's (fixes.tool_fix, the udev rule): run only in a terminal on its host, where
# sudo asks for the password - never in the background, never anything else a host's answer names.
ROOT_FIX_WORDS = ("sudo", "brew")


def root_fix_commands(item):
    """The commands of the fix ITEM (checked_fix_plan's, "manual") when each is one of root's a terminal may run (its
    first word in ROOT_FIX_WORDS, every word printable, no line break), else None."""
    commands = [list(command) for command in item.get("commands") or []]
    if not commands or len(commands) > 8:
        return None
    for command in commands:
        if not command or command[0] not in ROOT_FIX_WORDS or len(command) < 2 or any(
                not isinstance(word, str) or "\n" in word or "\0" in word or word != printable(word)
                or len(word) > 2000 for word in command):
            return None
    return commands
