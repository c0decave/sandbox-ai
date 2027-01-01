"""A part of backend.py (see BACKEND_PARTS: the parts run in its namespace, in order). The second part of SandboxAI:
projects, kits, secrets, settings, remote hosts, checkpoints, storage, defaults, profiles."""
from __future__ import annotations

# What a host's sandbox-ai answers to a command or an option it does not know yet: argparse's usage errors, and its own
# main's "unknown command 'toolchain'" (direct-fix audit 5 F4: an older host's answer to a newer top-level command was
# shown raw) and "unknown option".
TOO_OLD_WORDS = re.compile(r"invalid choice|unrecognized arguments|the following arguments are required|"
                           r"unknown command|unknown option")
# The words host_run and host_test said lately for an SSH failure that has a fix from here ({words: (host, problem)},
# the newest last; hosts.ssh_failure: host-key-changed, key-refused, not-installed): a warning that holds them is the
# fix's question instead (ssh_offer) - in any language, whoever put the message together around them.
SSH_SAID = {}
SSH_SAID_KEPT = 64


def ssh_noted(text, host, problem):
    """TEXT (what host_run, host_test said: HOST's SSH failure PROBLEM) noted for ssh_said. Returns TEXT."""
    text = str(text)
    if text.strip() and problem and isinstance(host, str) and host and host != "local":
        SSH_SAID.pop(text, None)
        SSH_SAID[text] = (host, problem)
        while len(SSH_SAID) > SSH_SAID_KEPT:
            SSH_SAID.pop(next(iter(SSH_SAID)))
    return text


def ssh_said(text):
    """(host, problem) when TEXT holds words ssh_noted noted (the newest first), else None."""
    said = str(text or "")
    for words, found in reversed(list(SSH_SAID.items())):
        if words in said:
            return found
    return None


# The Sessions page asks each session's folder at every look (its row's tooltip): 1500 starts were 1500 session_dir
# calls, Path joins and character checks a look (20 ms of the GUI thread). Kept: {(module, its root, id): folder}, at
# most FOLDERS_KEPT (then begun anew). Performance round 0.2.92 (app pages).
_session_dirs, FOLDERS_KEPT = {}, 4096


def local_session_dir(sessions, name):
    """str(SESSIONS.session_dir(NAME)) (sandbox-ai's sessions module), kept while its root() (XDG_STATE_HOME, HOME)
    stays; raises as session_dir does for a name it does not take."""
    root = getattr(sessions, "root", None)
    key = (id(sessions), root(), name) if callable(root) and isinstance(name, str) else None
    found = _session_dirs.get(key) if key is not None else None
    if found is None:
        found = str(sessions.session_dir(name))
        if key is not None:
            if len(_session_dirs) >= FOLDERS_KEPT:
                _session_dirs.clear()
            _session_dirs[key] = found
    return found


def clean_folder(directory):
    """True when DIRECTORY (a path of this machine or a host's, which may go onto the clipboard) has no control
    character - a line break would paste as a second command in a terminal -, no NUL, no C1 control, no Unicode line
    or paragraph separator."""
    return _clean_folder(directory) if len(directory) <= 1024 else _folder_is_clean(directory)


def _folder_is_clean(directory):
    return not any(unicodedata.category(ch) == "Cc" or ch in "\u2028\u2029" for ch in directory)


_clean_folder = functools.lru_cache(maxsize=4096)(_folder_is_clean)


class SandboxAIProjects:
    """Projects, kits, secrets, settings, remote hosts, checkpoints, storage, defaults and profiles of SandboxAI."""

    # -- projects --

    def recent_projects(self):
        """The app's own list of projects, newest first (settings: recent_projects)."""
        value = self.settings().get("recent_projects")
        if not isinstance(value, list):
            return []
        return [p for p in value if isinstance(p, str) and os.path.isabs(p) and "\0" not in p][:RECENT_PROJECTS]

    def remember_project(self, path):
        """PATH becomes the current project (settings: project) and the first of the recent ones."""
        path = os.path.realpath(os.path.expanduser(str(path)))
        data = json_for_change(self.settings_file())
        recent = [path] + [p for p in self.recent_projects() if p != path]
        data["recent_projects"], data["project"] = recent[:RECENT_PROJECTS], path
        # When each was used last (the wizard's list of recent folders says it): only for the folders listed.
        used = data.get("recent_projects_used") if isinstance(data.get("recent_projects_used"), dict) else {}
        used[path] = int(time.time())
        data["recent_projects_used"] = {p: used[p] for p in data["recent_projects"] if isinstance(used.get(p), int)}
        write_private_json(self.settings_file(), data)
        return path

    def recent_folders(self, limit=RECENT_FOLDERS):
        """[(folder, last used: seconds since the epoch or None)] of the project folders used last, newest first, at
        most LIMIT: the workspaces of the kept and running starts (sandbox-ai's registry, as `sandbox-ai list --all`
        has them; nothing is pruned) and the folders opened in this app. Only folders that exist, each once."""
        found = []
        try:
            entries = self.module("starts").entries(True, prune=False)
        except Exception as _exc:  # noqa: BLE001
            # (an older sandbox-ai, a damaged start: the app's own list still counts)
            applog.swallowed("backend", "SandboxAI.recent_folders: an older sandbox-ai, a damaged start: the ap…", _exc)
            entries = []
        for entry in entries if isinstance(entries, list) else []:
            if isinstance(entry, dict) and entry.get("kind") != "mcp":
                when = max((parse_time(entry.get(key)) or 0 for key in ("last_used", "started", "created")),
                           default=0)
                found.append((entry.get("workspace"), when or None))
        used = self.settings().get("recent_projects_used")
        used = used if isinstance(used, dict) else {}
        for path in self.recent_projects():
            when = used.get(path)
            found.append((path, when if isinstance(when, int) and not isinstance(when, bool) else None))
        return merge_recent(found, limit)

    def forget_project(self, path):
        data = json_for_change(self.settings_file())
        data["recent_projects"] = [p for p in self.recent_projects() if p != path]
        if data.get("project") == path:
            data["project"] = ""
        write_private_json(self.settings_file(), data)

    def current_project(self):
        """The project chosen last (settings: project) while it is a folder, else None."""
        value = self.settings().get("project")
        return value if isinstance(value, str) and os.path.isabs(value) and os.path.isdir(value) else None

    def known_projects(self):
        """[(folder, sources)] of the projects this account has, newest first for the app's own list, then by
        name: the app's recent list ("recent"), sandbox-ai's trusted project configurations ("trusted"),
        the sessions ("session"), the running sandboxes ("running"), projects with answers remembered
        "always" ("approvals"), and folders of earlier runs from sandbox-ai's record of what runs exposed
        that have a log folder of their own ("earlier"). Only folders that exist; nothing inside them is read."""
        sources = {}

        def add(path, source):
            if not isinstance(path, (str, os.PathLike)) or not str(path) or "\0" in str(path):
                return
            real = os.path.realpath(os.path.expanduser(str(path)))
            if os.path.isdir(real):
                sources.setdefault(real, set()).add(source)
        for path in self.recent_projects():
            add(path, "recent")
        launcher = self.launcher
        try:
            for key in launcher.trusted_configs():
                add(os.path.dirname(str(key)), "trusted")
        except Exception as _exc:  # noqa: BLE001 - a damaged trust store: the other sources still count
            applog.swallowed("backend", "SandboxAI.known_projects: a damaged trust store: the other sources sti…", _exc)
        try:
            for row in self.sessions():
                add(row[4], "session")
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.known_projects failed (went on without it)", _exc)
        try:
            for record in self.runs().values():
                add(record.get("workspace"), "running")
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.known_projects failed (went on without it)", _exc)
        try:
            for project, _, _ in self.remembered():
                add(project, "approvals")
        except Exception as _exc:  # noqa: BLE001 - older sandbox-ai versions keep no such list
            applog.swallowed("backend", "SandboxAI.known_projects: older sandbox-ai versions keep no such list", _exc)
        try:
            data = json.loads((state_dir() / "exposed.json").read_text())
            for path in data if isinstance(data, list) else []:
                if isinstance(path, str) and os.path.isabs(path) and Path(launcher.default_log_dir(Path(path))).is_dir():
                    add(path, "earlier")
        except (OSError, ValueError, RecursionError, AttributeError):
            pass
        own = [os.path.realpath(p) for p in self.recent_projects()]
        order = {path: index for index, path in enumerate(own)}
        return sorted(sources.items(), key=lambda item: (order.get(item[0], len(order)), Path(item[0]).name.lower(),
                                                         item[0]))

    def project_state(self, directory):
        """(state, path) of DIRECTORY/.sandbox-ai.json: "none", "trusted", "changed" (since trusted),
        "untrusted" or "unreadable"; read with the launcher's bounded reader (no links, no FIFOs)."""
        try:
            review = self.review_project(directory)
        except FileNotFoundError:
            return "none", None
        except (OSError, ValueError) as exc:
            return "unreadable", printable_text(exc)
        return ("trusted" if review.trusted else "changed" if review.changed else "untrusted"), str(review.path)

    def project_kits(self, directory):
        """The kits (--kit) of DIRECTORY's .sandbox-ai.json, trusted or not; [] without one."""
        try:
            review = self.review_project(directory)
        except (OSError, ValueError):
            return []
        values, _ = values_from_argv(self.options(), review.options)
        return list(values.get("--kit", []))

    # -- kits (sandbox-ai kits) --

    def has_kits_command(self):
        try:
            return "kits" in self.module("main").PYTHON_COMMANDS
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.has_kits_command failed (went on without it)", _exc)
            return False

    def kits_inventory(self):
        """`sandbox-ai kits list --json`: every kit (sandbox-ai's own, the default kit, the built-in kits such
        as egm, yours) with what it brings per agent, sandbox-ai's marketplace and the plugin store."""
        status, out, err = self.call("kits", "list", "--json", timeout=60)
        if status != 0:
            raise ValueError((err or out).strip() or f"sandbox-ai kits list: exit status {status}")
        document = json.loads(out)
        if not isinstance(document, dict) or not isinstance(document.get("kits"), list):
            raise ValueError("sandbox-ai kits list --json: not an inventory")
        return document

    def kit_command(self, action, name, *arguments, options=()):
        """`sandbox-ai kits ACTION [OPTIONS] -- NAME ARGUMENTS`: the kit NAME and the values after "--", so
        none of them is taken for an option."""
        if action not in KIT_ACTIONS or not re.fullmatch(KIT_NAME, str(name)):
            return 2, "", "invalid kit or action"
        if any(not isinstance(a, str) or not a or "\0" in a for a in arguments):
            return 2, "", "invalid argument"
        return self.call("kits", action, *options, "--", name, *arguments, timeout=300)

    def source_text(self, name):
        """The text of sandbox-ai's module NAME, read once per version of the file (its mtime and size): the
        capability checks (has_kit_hooks, has_canary_log, ...) ran on the GUI thread at every refresh and read
        files of thousands of lines each time. OSError if it cannot be read."""
        path = self.directory / name
        info = path.stat()
        cache = self.__dict__.setdefault("_source_texts", {})
        key = (str(path), info.st_mtime_ns, info.st_size)
        if cache.get(name, (None,))[0] != key:
            cache[name] = (key, path.read_text())
        return cache[name][1]

    def has_kit_hooks(self):
        """This sandbox-ai's kits carry hooks (sandbox-ai kits add-hook, trust-hooks)."""
        try:
            return "trust-hooks" in self.source_text("kitctl.py")
        except OSError:
            return False

    def has_canary_log(self):
        """This sandbox-ai has `sandbox-ai canaries log` (every canary event with its process and links)."""
        try:
            return "def show_log(" in self.source_text("canary.py")
        except OSError:
            return False

    def canary_log(self, run=None):
        """`sandbox-ai canaries log [-- RUN] --json`: [one run's log] (every run's, without RUN), each with its
        events, the process of each and the tool call, prompt turn and model requests linked to it."""
        status, out, err = self.call("canaries", "log", "--json", *(["--", run] if run else []), timeout=60)
        if status != 0:
            raise ValueError((err or out).strip() or f"sandbox-ai canaries log: exit status {status}")
        document = json.loads(out)
        if isinstance(document, dict):
            document = [document]
        if not isinstance(document, list):
            raise ValueError("sandbox-ai canaries log --json: not a log")
        return document

    # -- reports (sandbox-ai report): runs, statistics, network and the security report as Markdown, HTML or PDF --

    REPORT_FORMATS = ("pdf", "html", "md")

    def has_report(self):
        """This sandbox-ai writes reports (report.py, `sandbox-ai report`)."""
        return (self.directory / "report.py").is_file()

    def report(self, path, kind="pdf", names=(), log_dir=None, parts=True, since=None, traffic=False, host="local"):
        """`sandbox-ai report NAME... -f KIND -o PATH` (or --log-dir DIR for every run of a log folder): one report of
        the starts NAMES (each with its runs and, with PARTS, its MCP servers, helpers and team) written to PATH, from
        SINCE on (10m, 2h, an ISO time) when given; TRAFFIC: with the section on the LLM traffic log (--llm-traffic).
        HOST: the starts of a host of sandbox-ai hosts - the report made there (its logs are there), written to its
        standard output and into PATH here (HTML or Markdown: text over the connection; no log folder).
        Returns PATH; ValueError: not written."""
        if kind not in self.REPORT_FORMATS:
            raise ValueError(f"no report format {kind!r}")
        if host != "local":
            return self.host_report(host, path, kind, names, parts, since, traffic)
        if not valid_directory(path):
            raise ValueError("not an absolute path for the report")
        names = list(names or [])
        if not names and not log_dir:
            raise ValueError("no start and no log folder for the report")
        if any(not valid_run(name) for name in names):
            raise ValueError("invalid start")
        if log_dir is not None and not valid_directory(log_dir):
            raise ValueError("not an absolute path for the log folder")
        args = ["report", "--format", kind, "--output", str(path)]
        if not parts:
            args.append("--no-parts")
        if traffic:
            args.append("--llm-traffic")
        if since:
            if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z:.+ -]{0,39}", str(since)):
                raise ValueError("not a time")
            args += ["--since", str(since)]
        if log_dir is not None:
            args += ["--log-dir", str(log_dir)]
        status, out, err = self.call(*args, "--", *names, timeout=600)
        if status != 0:
            raise ValueError((err or out).strip() or f"sandbox-ai report: exit status {status}")
        return str(path)

    # What a host's report comes back as: text on its standard output; a PDF is rendered here from the data it gathered
    # (`report --json` there, sandbox-ai's own report.render on this machine).
    REMOTE_REPORT_FORMATS = ("pdf", "html", "md")

    def host_report(self, host, path, kind, names, parts=True, since=None, traffic=False, log_dir=None, project=None):
        """report() of the starts NAMES of HOST: `sandbox-ai report -f KIND -- NAME...` there (or --log-dir DIR /
        --project DIR: every run of a log folder or project there), its output written to PATH here (created new or
        replaced, 0600); a PDF: its data (`report --json`) rendered here. ValueError: not made (an older sandbox-ai
        there: the update)."""
        if kind not in self.REMOTE_REPORT_FORMATS:
            raise ValueError(f"a report of another host comes as PDF, HTML or Markdown, not {kind!r}")
        if not valid_directory(path):
            raise ValueError("not an absolute path for the report")
        names = list(names or [])
        where = [("--log-dir", log_dir), ("--project", project)]
        where = [word for flag, folder in where if folder for word in (flag, str(folder))]
        if any(not valid_directory(folder) for folder in where[1::2]) or len(where) > 2:
            raise ValueError("not an absolute path on that host")
        if names and where or not names and not where or any(not valid_run(name) for name in names):
            raise ValueError("invalid start")
        args = ["report", *(["--json"] if kind == "pdf" else ["--format", kind]), *([] if parts else ["--no-parts"]),
                *(["--llm-traffic"] if traffic else [])]
        if since:
            if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z:.+ -]{0,39}", str(since)):
                raise ValueError("not a time")
            args += ["--since", str(since)]
        result = self.host_run(host, *args, *where, *(["--", *names] if names else []), timeout=600, limit=256 << 20)
        status, out, err = result
        if status != 0:
            raise ValueError(self.too_old_text(host, result, ("report",)) or (err or out).strip()[-800:]
                             or f"sandbox-ai report: exit status {status}")
        if not out.strip():
            raise ValueError("the report came back empty")
        content = out.encode("utf-8")
        if kind == "pdf":
            try:
                data = json.loads(out)
            except (ValueError, RecursionError):
                raise ValueError("the report's data came back damaged") from None
            if not isinstance(data, dict) or not isinstance(data.get("title"), str):
                raise ValueError("not the data of a report")
            content = self.module("report").render(data, "pdf")
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(path, flags, 0o600), "wb") as handle:
            handle.write(content)
        return str(path)

    # -- safeguards (sandbox-ai safeguards): what refused or ended something in a run, why, and the fix --

    def has_safeguards(self):
        """This sandbox-ai records its safeguards (safeguards.py: safeguards.jsonl, `sandbox-ai safeguards`)."""
        return (self.directory / "safeguards.py").is_file()

    def safeguards(self, run=None, tail=1000, host="local"):
        """`sandbox-ai safeguards --json`: the records of RUN (of every run: the running ones and the default log
        directories, without RUN), oldest first, at most TAIL; on HOST (a host of sandbox-ai hosts) read there."""
        if run is not None and not valid_run(run):
            raise ValueError("invalid run")
        where = ["--", run] if run else ["--all"]
        args = ("safeguards", "--json", "--tail", str(int(tail)), *where)
        result = self.call(*args, timeout=60) if host == "local" else self.host_run(host, *args, timeout=90)
        status, out, err = result
        if status != 0:
            raise ValueError(self.too_old_text(host, result, ("safeguards",)) or (err or out).strip()
                             or f"sandbox-ai safeguards: exit status {status}")
        records = []
        for line in out.splitlines():
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict):
                records.append(record)
        return records

    def safeguard_kinds(self):
        """{kind: (level, title)} of this sandbox-ai's safeguards ({} for one without them)."""
        if not self.has_safeguards():
            return {}
        return {kind: (spec[0], spec[1]) for kind, spec in self.module("safeguards").KINDS.items()}

    def muted_safeguards(self):
        """The kinds muted in sandbox-ai's defaults file (safeguard_mute): recorded, never announced."""
        document, _ = self.sandbox_defaults()
        value = document.get("safeguard_mute")
        return set(value) if isinstance(value, list) else set()

    def trust_hooks_argv(self, name):
        """`sandbox-ai kits trust-hooks -- NAME`, for a terminal: it shows every hook and the full text of every
        file, and approves only after the human types yes there (never --yes from the app)."""
        if not re.fullmatch(KIT_NAME, str(name)):
            raise ValueError(f"{name!r} is not a kit name")
        return self.command("kits", "trust-hooks", "--", name)

    def has_marketplaces(self):
        """This sandbox-ai lists every marketplace (`sandbox-ai plugins marketplaces`, since 0.1.78)."""
        try:
            return "def marketplaces_cli(" in self.source_text("plugins.py")
        except OSError:
            return False

    def marketplaces(self):
        """`sandbox-ai plugins marketplaces --json` (version 1): every plugin marketplace (sandbox-ai's own, the kits',
        the plugin store's, Claude's and Codex's) with its plugins and their state, OpenCode's npm plugins, each
        agent's about and notes, the kits that can be chosen and the errors of kits. Read only: nothing is fetched,
        run or changed (the agents' own configuration is only read)."""
        status, out, err = self.call("plugins", "marketplaces", "--json", timeout=90)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"sandbox-ai plugins marketplaces: exit status {status}")
        return marketplaces_document(json.loads(out))

    def plugins_argv(self, update=False, kits=(), marketplaces_only=False, agent="claude"):
        """`sandbox-ai plugins claude [--update] [--marketplaces-only] [--kit NAME]...` (built-in kits when this
        sandbox-ai can). --marketplaces-only fetches the kits' marketplaces (their plugin lists) in the plugin store's
        sandbox and installs nothing."""
        return self.command(*self.plugins_args(update=update, kits=kits, marketplaces_only=marketplaces_only,
                                               agent=agent))

    def plugins_args(self, update=False, kits=(), marketplaces_only=False, agent="claude"):
        """The arguments of plugins_argv: `plugins AGENT [--update] [--marketplaces-only] [--kit NAME]...`; AGENT
        "all" (Claude's, Codex's and OpenCode 2's kit plugins, one store) only where this sandbox-ai has it, else
        claude."""
        try:
            source = self.source_text("plugins.py")
        except OSError:
            source = ""
        if agent == "all" and '"all"' not in source:
            agent = "claude"
        argv = ["plugins", agent] + (["--update"] if update else []) + \
            (["--marketplaces-only"] if marketplaces_only else [])
        supports = "--kit" in source
        if supports:
            argv += [token for name in kits if re.fullmatch(KIT_NAME, name) for token in ("--kit", name)]
        return argv

    # -- statistics --

    def statistics_argv(self, directory):
        """`sandbox-ai logs DIR --json`: its "telemetry" and "tool_calls" are what the Statistics page shows."""
        return self.command("logs", str(directory), "--json")

    def statistics(self, directory):
        """logs.telemetry of DIRECTORY plus the MCP servers' tool calls (in this process; the window runs
        statistics_argv in the background instead)."""
        logs = self.module("logs")
        data = logs.telemetry(directory)
        data["tool_calls"] = logs.tool_calls()
        return data

    # -- logins and secrets --

    def login_agents(self):
        """The agents `sandbox-ai login AGENT` takes here (its login.AGENTS: DSH and Goose have none), in the
        launcher's order."""
        try:
            takes = tuple(self.module("login").AGENTS)
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: the three it always had
            applog.swallowed("backend", "SandboxAI.login_agents: an older sandbox-ai: the three it always had", _exc)
            takes = LOGIN_AGENTS
        return tuple(agent for agent in self.agents if agent in takes)

    def no_login_agents(self):
        """The agents with no login of their own that sandbox-ai takes in (the launcher's NO_LOGIN_AGENTS: OMP,
        Goose, OpenHands ...): they get a model only from --llm or --api-key, and a login copied from the host or from
        a session is refused for them."""
        try:
            takes = tuple(self.launcher.NO_LOGIN_AGENTS)
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: the agents it had without a login
            applog.swallowed("backend", "SandboxAI.no_login_agents: an older sandbox-ai: none known", _exc)
            takes = ()
        return tuple(agent for agent in self.agents if agent in takes)

    def login_status(self):
        """[(agent, where, problem, source)] of the agents `sandbox-ai login` takes (login_agents): where "store"
        (sandbox-ai's own login) or "host"; problem None, "missing" or "expired"."""
        launcher, rows = self.launcher, []
        for agent in self.login_agents():
            try:
                where, problem = launcher.login_state(agent)
                source = printable(launcher.auth_sources(agent)[0][0])
            except (OSError, ValueError) as exc:
                where, problem, source = "?", "error", printable_text(exc)
            rows.append((agent, where, problem, source))
        return rows

    def secrets(self):
        """(backend name, [(name, where)]) of the kept secrets: names only, never values."""
        module = self.module("secret_store")
        store = module.store()
        names = set(store.names())
        files = set(module.FileStore().names()) if store.name != "file" else set()
        return store.name, [(name, store.name if name in names else "file") for name in sorted(names | files)]

    # The exit status of `sandbox-ai secrets set` (and of every command that keeps a secret) that found private files
    # without a primary password and nobody to ask (sandbox-ai secret_store.EXIT_NO_PASSWORD).
    NO_PASSWORD = 3
    # What asks the human what to do then: ASKER(host, name) -> ("password", PASSWORD) | ("plain", None) | None
    # (cancelled). The window installs it (secret_ask.install); it blocks the thread that called set_secret until the
    # human has answered, so every place that keeps a secret - a dialog's worker, a page's - asks the same way.
    secret_asker = None

    @classmethod
    def no_primary_password(cls, result):
        """Whether RESULT ((status, out, err) of a command that keeps a secret) is the marked refusal: no primary
        password in the private files there, and the command had no one to ask. An older sandbox-ai (before 2026-12:
        status 1 and the words only) is told by its words."""
        status, out, err = result
        if status == cls.NO_PASSWORD:
            return True
        return status == 1 and "no primary password is set" in f"{err or ''}{out or ''}"

    @staticmethod
    def locked_words(text):
        """Whether TEXT says the encrypted secrets are locked, in any of sandbox-ai's words for it: secret_store's "the
        secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock", the LLM endpoint's "...
        they are locked (nothing here holds the primary password's key): sandbox-ai secrets unlock", the SSH key's
        "... the secrets are locked ...". What a refusal of a start, a dry run or a page's command carries."""
        return bool(text) and LOCKED_WORDS.search(str(text)) is not None

    @classmethod
    def secrets_locked(cls, result):
        """Whether RESULT ((status, out, err) of a command that keeps or reads a secret) says the encrypted store is
        locked (secret_store.Locked: exit status 1 and "the secrets are locked (encrypted with the primary password):
        ... sandbox-ai secrets unlock"): the primary password has to be typed first."""
        status, out, err = result
        return status != 0 and cls.locked_words(f"{err or ''}\n{out or ''}")

    def unlock_for_store(self, host):
        """The unlock the locked question tries with the password typed: PASSWORD -> (words of a failure or None when
        the secrets are unlocked now, whether trying again is pointless: a sandbox-ai on HOST that has no
        `secrets unlock --password-stdin`, said as the update to do). The password never leaves secrets_unlock's
        standard input."""
        def unlock(password):
            result = self.secrets_unlock(password, host)
            if result[0] == 0:
                self.UNLOCKED_AT[host] = time.monotonic()
                return None, False
            old = self.too_old_text(host, result, ("secrets", "unlock", "--password-stdin"))
            if old:
                return old, True
            # ("wrong primary password", "too many wrong passwords: wait N s ...": the CLI's words, without its prefix)
            lines = printable_text(f"{result[2] or ''}{result[1] or ''}".strip()).splitlines()
            words = re.sub(r"^sandbox-ai secrets:\s*", "", lines[-1] if lines else "")
            return (words or f"exit status {result[0]}")[:300], False
        return unlock

    # When each host's secrets were last unlocked here ({host: time.monotonic()}): a store locked again right after
    # (a key nothing can hold) is not asked about a second time (retry_unlocked, unlock_offer.retry_if_locked).
    UNLOCKED_AT = {}
    UNLOCKED_RECENT = 30  # seconds

    @classmethod
    def unlocked_recently(cls, host):
        return time.monotonic() - cls.UNLOCKED_AT.get(host or "local", -cls.UNLOCKED_RECENT) < cls.UNLOCKED_RECENT

    def retry_unlocked(self, host, run):
        """RUN() - a command of a worker thread that a human started, (status, out, err) - and, when it ended because
        the secrets are locked, the question of the unlock (secret_asker, in the dialog that is open or one of its own:
        the primary password typed, `secrets unlock --password-stdin` on HOST) and RUN once more. The result of the
        last run; the question cancelled, a wrong password given up on, nothing to ask with (no window), or the secrets
        unlocked just now and locked again: the refusal as it was. Never for a read that repeats every few seconds."""
        result = run()
        if not self.secrets_locked(result) or self.secret_asker is None or self.unlocked_recently(host):
            return result
        answer = self.secret_asker(host, "", unlock=self.unlock_for_store(host))
        if not answer:
            return result
        if answer[0] == "failed":
            return 2, "", answer[1]
        return run()

    def host_run_unlocking(self, host, *args, **kwargs):
        """host_run() of a command a human started that may read a secret: locked, the unlock is asked (retry_unlocked)."""
        return self.retry_unlocked(host, lambda: self.host_run(host, *args, **kwargs))

    def set_secret(self, name, value, host="local", plain=False, unlocked=False):
        """Keep VALUE as secret NAME with `sandbox-ai secrets set NAME` (on HOST: over SSH), the value on standard
        input - never an argument. Private files without a primary password there: the human is asked (secret_asker:
        set one now, keep it unencrypted, or cancel) and the store is repeated - this call only, whatever else the
        caller did before it (an LLM server added, a profile made) is not done twice. The store locked (a primary
        password is set and not typed yet): the human is asked for it (secret_asker with an unlock: a wrong password
        stays in the question), `secrets unlock --password-stdin` there, and the store is repeated, once. PLAIN:
        unencrypted, chosen. UNLOCKED: the question about the lock was asked already."""
        argv = self.set_secret_argv(name, value, plain)
        if argv is None:  # (why, and the nearest valid name: secret_problem)
            return 2, "", self.secret_problem(name, value)
        if host != "local":
            result = self.host_run(host, *argv[3:], timeout=90, input=value + "\n")
            too_old = self.too_old_text(host, result, ("secrets", "set", "--plain")) if plain else None
            if too_old:  # (--plain is 0.2.76's: an older host says its usage - said as an update to do)
                return 2, "", too_old
        else:
            result = self.call(*argv[3:], input=value + "\n", timeout=60)
        if self.secrets_locked(result) and not unlocked and not plain and self.secret_asker is not None:
            where = host if host != "local" else "this machine"
            answer = self.secret_asker(host, name, unlock=self.unlock_for_store(host))
            if not answer:
                return 1, "", (f"the secrets are locked on {where} (encrypted with the primary password): {name} was "
                               "not kept (the primary password was not typed)")
            if answer[0] == "failed":
                return 2, "", answer[1]
            return self.set_secret(name, value, host, unlocked=True)
        if plain or not self.no_primary_password(result) or self.secret_asker is None:
            return result
        answer = self.secret_asker(host, name)
        if not answer:
            return (self.NO_PASSWORD, "", "no primary password is set for the private files on "
                    f"{host if host != 'local' else 'this machine'}: {name} was not kept (nothing was chosen)")
        kind, password = answer
        if kind == "plain":
            return self.set_secret(name, value, host, plain=True)
        status, out, err = self.secrets_new_password(password, host)
        if status != 0 and "already set" not in f"{err}{out}":
            return status, out, err
        return self.set_secret(name, value, host)

    def host_secrets(self, host, timeout=60):
        """(store, [(name, where)]) of the secrets kept on HOST - names only (`sandbox-ai secrets list` there, its
        table read as the web interface reads it); this machine's from secrets(). ValueError: not answered."""
        if host == "local":
            return self.secrets()
        status, out, err = self.host_run(host, "secrets", "list", timeout=timeout)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        lines, found = out.splitlines(), []
        if lines and lines[0].split() == ["NAME", "STORE"]:
            for line in lines[1:]:
                parts = line.split()
                if len(parts) == 2 and self.secret_name.fullmatch(parts[0]):
                    found.append((parts[0], printable(parts[1])[:32]))
        stores = {where for _, where in found}
        return (stores.pop() if len(stores) == 1 else "?"), found

    def secrets_backend(self, host="local"):
        """Where `sandbox-ai secrets set` keeps a secret on HOST: "keyring" or "file" (`sandbox-ai secrets backend`
        there). ValueError: not answered."""
        status, out, err = self.host_run(host, "secrets", "backend", timeout=60)
        # "file", or since 0.1.98 "file (what protects it)": the first word
        word = (out.strip().splitlines() or [""])[-1].strip().split(" ", 1)[0]
        if status != 0 or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", word):
            raise ValueError(printable_text((err or out).strip())[-300:] or f"exit status {status}")
        return word

    def secrets_protection(self, host="local"):
        """What protects the secrets on HOST (`sandbox-ai secrets status --json` there): {"backend": keyring,
        keychain or file, "password": a primary password is set for the private files, "locked": True, False or
        None (no password), "left": seconds it stays unlocked, "plain": how many are in plain files, "encrypted",
        "plain_choice": plain files are that host's choice (SANDBOX_AI_SECRETS_PLAIN=1 there)}.
        None: the sandbox-ai there knows no primary password (before 0.1.98). ValueError: not answered."""
        status, out, err = self.host_run(host, "secrets", "status", "--json", timeout=60)
        if status == 2 and re.search(r"invalid choice|unrecognized arguments", err or ""):
            return None
        try:
            info = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            info = None
        if not isinstance(info, dict) or not isinstance(info.get("backend"), str):
            raise ValueError(printable_text((err or out).strip())[-300:] or f"exit status {status}")
        plain, left = info.get("plain"), info.get("left")
        return {"backend": printable(info["backend"])[:32], "password": info.get("password") is True,
                "locked": info.get("locked") if isinstance(info.get("locked"), bool) else None,
                "left": left if isinstance(left, int) and not isinstance(left, bool) else None,
                "plain": len(plain) if isinstance(plain, list) else 0,
                "encrypted": info.get("encrypted") if isinstance(info.get("encrypted"), int) else 0,
                "plain_choice": info.get("plain_choice") is True}

    def secrets_unlock(self, password, host="local"):
        """Unlock the encrypted secrets on HOST (`sandbox-ai secrets unlock --password-stdin` there): the primary
        password goes on standard input - over SSH too - never an argument. (status, out, err)."""
        if not isinstance(password, str) or not password or "\n" in password:
            return 2, "", "a primary password is one line"
        return self.host_run(host, "secrets", "unlock", "--password-stdin", timeout=120, input=password + "\n")

    def secrets_lock(self, host="local"):
        """`sandbox-ai secrets lock` on HOST: the key is forgotten there."""
        return self.host_run(host, "secrets", "lock", timeout=60)

    def secrets_new_password(self, password, host="local"):
        """A first primary password for the private files on HOST (`sandbox-ai secrets password set
        --password-stdin`: what is kept there is encrypted, and unlocked); the password on standard input."""
        if not isinstance(password, str) or not password or "\n" in password:
            return 2, "", "a primary password is one line"
        return self.host_run(host, "secrets", "password", "set", "--password-stdin", timeout=240,
                             input=password + "\n")

    # -- the secrets a start names, copied to the host it starts on before it starts (user 2026-12-12: "wenn das Secret
    #    nicht auf dem Host ist, wenn z.B. in der App gestartet wird, dann fragen und kopieren") --

    def start_secret_names(self, host, options):
        """[(name, what names it)] of the secrets a start with OPTIONS (the launcher's options) names, as HOST lists the
        things they name (credrefs.start_secrets: the --llm server's key and header secrets, --secret-env, --api-key,
        --git-token-secret, --mcp-env, the --vpn profile's, --identity's, --publish and --ssh-key's) - names only, never a
        value. What HOST cannot list is left out: its launcher has the last word. Over SSH: never on the GUI thread."""
        credrefs = self.module("credrefs")
        words = [str(word) for word in options if isinstance(word, (str, int)) and not isinstance(word, bool)]
        cache = {}

        def listing(*command):
            if command not in cache:
                cache[command] = self.host_json(host, *command, timeout=60)
            return cache[command]

        def by(command, key):
            def look(name):
                rows = listing(*command)
                return next((row for row in rows if isinstance(row, dict) and row.get(key) == name), None) \
                    if isinstance(rows, list) else None
            return look

        def identity(name):
            known = listing("identities", "list", "--json")
            return known.get(name) if isinstance(known, dict) else None

        def profile(name):  # (a name that could be read as an option is never passed on)
            return self.host_json(host, "vpn", "show", name, "--json", timeout=60) \
                if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name) else None
        return credrefs.start_secrets(words, endpoint=by(("llm", "list", "--json"), "name"), profile=profile,
                                      identity=identity, publish=by(("publish-logins", "list", "--json"), "kind"),
                                      ssh_key=by(("ssh-keys", "list", "--json"), "name"))

    def secrets_on_hosts(self, names, skip=(), wait=25):
        """{name: [hosts of sandbox-ai hosts that keep it]} for the NAMES (other than the hosts in SKIP; a host that does
        not answer within WAIT seconds is left out). Names only."""
        from concurrent.futures import ThreadPoolExecutor, wait as wait_for
        hosts = [host for host in self.remote_hosts() if host not in skip]
        found = {}
        if not names or not hosts:
            return found
        pool = ThreadPoolExecutor(max_workers=min(len(hosts), 6))
        try:
            futures = {pool.submit(self.host_secrets, host, wait): host for host in hosts}
            done, _late = wait_for(futures, timeout=wait + 2)
            for future in done:
                try:
                    kept = {name for name, _ in future.result()[1]}
                except Exception as _exc:  # noqa: BLE001 - a host that does not answer is not listed as keeping it
                    applog.swallowed("backend", "SandboxAI.secrets_on_hosts: a host did not answer", _exc)
                    continue
                for name in names:
                    if name in kept:
                        found.setdefault(name, []).append(futures[future])
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        # (by name: the hosts came in the order they answered - another order, another default, at every ask)
        return {name: sorted(found[name]) for name in found}

    def start_secret_check(self, host, options, saved=None, saved_on=None):
        """What a start with OPTIONS on HOST names that HOST keeps no secret of: {"host", "names": [(name, what)],
        "missing": [(name, what)] of those HOST lacks, "here": [names of the missing this machine keeps] (a start on
        HOST from this machine: `secrets send` copies them), "elsewhere": {name: [other hosts that keep it]} for the
        missing that this machine lacks too}. Names only. ValueError: HOST did not say what it keeps (its launcher then
        says what is missing at the start). SAVED: the name of a kept start of HOST that is resumed or restarted: its
        saved options (`session options`) count too - read on SAVED_ON when it is kept elsewhere (a copy or move of a
        session of this machine to HOST). Over SSH: never on the GUI thread."""
        found = {"host": host, "names": [], "missing": [], "here": [], "elsewhere": {}}
        options = [str(word) for word in options]
        if saved is not None:
            kept = self.session_saved_options(saved_on or host, saved)
            options = [*((kept or {}).get("options") or []), *options]
        names = self.start_secret_names(host, options)
        found["names"] = names
        if not names:
            return found
        listing = self.host_secrets(host)[1]
        kept = {name for name, _ in listing}
        # The private files of HOST locked (user 2026-12-13: "warum wird kein unlock in der app angeboten?"): the start
        # would be refused for its secrets there, so the primary password is asked now - the same question that keeps
        # a secret asks (secret_asker, locked); "unlock": "unlocked", "failed" or "cancelled" (the start is not made).
        in_files = [name for name, what in names if (name, "file") in set(listing)]
        if in_files and self.secret_asker is not None:
            try:
                protection = self.secrets_protection(host)
            except ValueError:
                protection = None
            if protection and protection.get("locked") is True:
                answer = self.secret_asker(host, in_files[0], unlock=self.unlock_for_store(host))
                found["unlock"] = "cancelled" if not answer else "unlocked" if answer[0] == "unlocked" else "failed"
                if answer and answer[0] == "failed":
                    found["unlock_words"] = printable_text(str(answer[1] or ""))[:300]
        missing = [(name, what) for name, what in names if name not in kept]
        found["missing"] = missing
        if not missing:
            return found
        here = kept if host == "local" else {name for name, _ in self.secrets()[1]}
        found["here"] = [name for name, _ in missing if name in here]
        rest = [name for name, _ in missing if name not in here]
        if rest:
            found["elsewhere"] = self.secrets_on_hosts(rest, skip=(host,))
        return found

    def send_secret(self, name, host, plain=False, unlocked=False, replace=False, source=None):
        """This machine's secret NAME kept on HOST as well (`sandbox-ai secrets send NAME HOST --yes`: its value goes over
        SSH on standard input into `secrets set` there, never an argument or a log; the human said yes before this is
        called): (status, out, err). HOST's private files without a primary password, or locked: the human is asked
        as for any secret kept there (secret_asker: set one, keep it unencrypted - PLAIN -, or unlock), and it is sent
        again, once. REPLACE: a secret of that name kept there already gets this value (--replace; asked before).
        SOURCE: the host that keeps it (--from SOURCE: sent from there; HOST may then be "local")."""
        far, named = source not in (None, "local"), r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
        if not self.valid_secret(name) or (far and not (isinstance(source, str) and re.fullmatch(named, source))):
            return 2, "", "invalid name"
        if not (isinstance(host, str) and re.fullmatch(named, host)) or host == (source if far else "local"):
            return 2, "", "a secret is sent to a host of sandbox-ai hosts"
        result = self.call("secrets", "send", name, host, "--yes", *(["--replace"] if replace else []),
                           *(["--plain"] if plain else []), *(["--from", source] if far else []), timeout=180)
        status, out, err = result
        if status == 2 and re.search(r"invalid choice|unrecognized arguments", err or ""):
            from .i18n import tr  # (noted as too old by tr itself: the warning offers the update - too_old_texts)
            return 2, "", tr("This sandbox-ai cannot send a secret to a host yet: update it.")
        if status == 0:
            return result
        said = f"{err or ''}{out or ''}"
        if plain and re.search(r"unrecognized arguments|invalid choice", said):
            # (--plain is 0.2.76's: an older host says its usage - said as the update to do)
            old = self.too_old_text(host, (2, out, err), ("secrets", "set", "--plain"))
            if old:
                return 2, "", old
        if self.secret_asker is None:
            return result
        if self.secrets_locked(result) and not unlocked and not plain:
            where = host if f"{host} did not keep it" in said else source if far else "local"
            answer = self.secret_asker(where, name, unlock=self.unlock_for_store(where))
            if not answer:
                return 1, "", (f"the secrets are locked on {where if where != 'local' else 'this machine'}: {name} was "
                               "not sent")
            if answer[0] == "failed":
                return 2, "", answer[1]
            return self.send_secret(name, host, unlocked=True, replace=replace, source=source)
        if self.no_primary_password(result) and not plain:
            answer = self.secret_asker(host, name)
            if not answer:
                return self.NO_PASSWORD, "", (f"no primary password is set for the private files on {host}: {name} was "
                                              "not sent (nothing was chosen)")
            kind, password = answer
            if kind == "plain":
                return self.send_secret(name, host, plain=True, unlocked=True, replace=replace, source=source)
            made = self.secrets_new_password(password, host)
            if made[0] != 0 and "already set" not in f"{made[2]}{made[1]}":
                return made
            return self.send_secret(name, host, unlocked=True, replace=replace, source=source)
        return result

    def copy_secrets(self, names, host):
        """The secrets NAMES of this machine sent to HOST, one after the other (send_secret): [(name, None when kept there
        now, else why not)]. Never a value."""
        outcome = []
        for name in names:
            status, out, err = self.send_secret(name, host)
            if status == 0:
                outcome.append((name, None))
                continue
            lines = printable_text(f"{err or ''}{out or ''}".strip()).splitlines()
            words = re.sub(r"^sandbox-ai secrets:\s*", "", lines[-1] if lines else f"exit status {status}")
            outcome.append((name, words[:400]))
        return outcome

    def relay_secret(self, source, name, target):
        """The secret NAME kept on host SOURCE sent from there to TARGET (`sandbox-ai secrets send NAME TARGET --yes`
        run on SOURCE: TARGET as SOURCE names it) - the start on TARGET lacks it and this machine does not keep it
        (secret_copy). SOURCE locked: its unlock is asked (host_run_unlocking). (status, out, err); never a value."""
        if not self.valid_secret(name):
            return 2, "", "invalid name"
        if "local" in (source, target) or not all(
                isinstance(host, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", host) for host in (source, target)):
            return 2, "", "a secret is sent from a host of sandbox-ai hosts to another"
        return self.host_run_unlocking(source, "secrets", "send", name, target, "--yes", timeout=180)

    def secret_exists(self, name, host="local"):
        """Whether a secret NAME is kept on HOST (names only are read)."""
        return any(found == name for found, _ in self.host_secrets(host)[1])

    def save_token(self, url, token):
        """Keep a push TOKEN typed in the wizard as sandbox-ai's own wizard does (since 0.1.98): as the secret
        GIT_TOKEN_HOST of sandbox-ai secrets (`secrets set NAME`, the token on its standard input - encrypted by the
        keyring or the primary password); the project file only names it (--git-token-secret URL=NAME). Returns the
        name. ValueError: not kept, with what the command said (locked: "... sandbox-ai secrets unlock"; no primary
        password yet: "... sandbox-ai secrets password set")."""
        if not isinstance(token, str) or not token.strip() or any(ord(c) < 32 or ord(c) == 127 for c in token):
            raise ValueError("a token is one line of printable characters")
        if not re.fullmatch(r"https?://[^\s/]+", str(url)):
            raise ValueError("a Git server is http(s)://[USER@]HOST[:PORT]")
        name = self.module("secret_store").token_secret_name(re.sub(r"^https?://", "", url))
        status, out, err = self.set_secret(name, token.strip())
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return name

    def moved_token(self, path):
        """The secret a token file of the wizard's was moved into (--git-token-file of an older project file), or
        None."""
        return self.module("secret_store").moved_token_name(Path(str(path)).expanduser())

    def valid_secret(self, name, value=None):
        if not isinstance(name, str) or not self.secret_name.fullmatch(name):
            return False
        return value is None or (bool(value) and len(value) <= self.secret_limit
                                 and not any(ord(c) < 32 or ord(c) == 127 for c in value))

    def set_secret_argv(self, name, value, plain=False):
        """argv of `sandbox-ai secrets set NAME` (the value goes on standard input), or None if invalid. PLAIN: the
        private files without a primary password keep it unencrypted (--plain: this command only)."""
        return self.command("secrets", "set", name, *(["--plain"] if plain else [])) \
            if self.valid_secret(name, value) else None

    def delete_secret(self, name, host="local"):
        if not self.valid_secret(name):
            return 2, "", "invalid name"
        if host != "local":
            return self.host_run(host, "secrets", "delete", name, timeout=90)
        return self.call("secrets", "delete", name, timeout=60)

    def start_log(self, host, name, which, since=None, lines=None):
        """One look at the log WHICH (supervisor, launcher, mcp-calls, tor) of the start NAME on HOST, as `sandbox-ai logs
        NAME --WHICH --json --lines N [--since END]` there gives it (bounded there, secrets masked): (status, out, err,
        look) - LOOK {"path", "size", "end", "skipped_bytes", "restarted", "lines", "limit"}, None when it was not
        read (STATUS, OUT and ERR say why)."""
        if which not in ("supervisor", "launcher", "mcp-calls", "tor") or not valid_run(name) or \
                (since is not None and (not isinstance(since, int) or isinstance(since, bool) or since < 0)):
            return 2, "", "invalid start, log or offset", None
        tail = ["--lines", str(LOG_VIEW_LINES if lines is None else int(lines)),
                *([] if since is None else ["--since", str(since)])]
        # (tor's own log is `sandbox-ai tor log`: its look has the shape of the others')
        args = ["tor", "log", "--json", *tail, "--", name] if which == "tor" else \
            ["logs", *([] if which == "launcher" else [name]), f"--{which}", "--json", *tail]
        status, out, err = self.host_run(host, *args, timeout=60)
        if status != 0:
            if which == "tor":  # (its refusals are JSON on stdout: the words of it, as the others' are on stderr)
                try:
                    said = json.loads(out)
                except (ValueError, RecursionError):
                    said = None
                if isinstance(said, dict) and isinstance(said.get("error"), str):
                    err = said["error"]
            return status, out, err, None
        try:
            look = json.loads(out)
        except (ValueError, RecursionError):
            return 1, out, "not JSON", None
        if not isinstance(look, dict) or not isinstance(look.get("lines"), list):
            return 1, out, "not a log look", None
        look["lines"] = [line for line in look["lines"] if isinstance(line, str)][-LOG_VIEW_MOST:]
        return status, out, err, look

    def session_folder(self, instance):
        """The folder a kept start (a session) keeps its state in - named for its id, so a renamed session's is the old
        name's -: on this machine sessions.session_dir, on a host the "directory" its `list --json` says (a path there);
        None for what keeps none, or a host that did not say (an older sandbox-ai)."""
        if getattr(instance, "kind", None) != "session":
            return None
        record = instance.record if isinstance(instance.record, dict) else {}
        directory = None
        if (getattr(instance, "host", "local") or "local") == "local":
            try:
                directory = local_session_dir(self.module("sessions"), instance.ident or instance.name)
            except Exception:  # noqa: BLE001 - not a name sandbox-ai takes: what its record says
                directory = record.get("directory")
        else:
            directory = record.get("directory")
        return directory if isinstance(directory, str) and directory.startswith("/") and clean_folder(directory) \
            else None

    def start_folders(self, instance, scan=None):
        """The folders of the start INSTANCE for the Files page, as `sandbox-ai list --folders --json` on its host lists
        them (its workspaces, its HOME), and its run directory (where its supervisor.log is: a session's or an MCP
        server's state folder, a run's run directory): [{"kind": "workspace"|"home"|"run-dir", "path", "why"}] - PATH
        None with WHY (a code of FOLDER_WHY) where it has none or it is not there. A folder another start was listed
        first for ("also": the ids of the others) is this start's too. SCAN (a FoldersScan): this machine's listing is
        shared with the other starts asked for meanwhile (the Sessions page: one scan for every row chosen in a row).
        ValueError: not read."""
        host = getattr(instance, "host", "local") or "local"
        if host == "local":  # (here: sandbox-ai's own listing, read in this process - no command for it)
            starts = self.module("starts")
            listed = starts.folders() if scan is None else scan.listing(starts.folders)
        else:
            status, out, err = self.host_run(host, "list", "--folders", "--json", timeout=60)
            try:
                listed = json.loads(out) if status == 0 else None
            except (ValueError, RecursionError):
                listed = None
            if not isinstance(listed, list):
                raise ValueError(printable_text((err or out or "").strip()[-300:]) or f"exit status {status}")
        record = instance.record if isinstance(instance.record, dict) else {}
        names = {value for value in (instance.ident, instance.name, instance.run, instance.session,
                                     record.get("id"), record.get("run")) if isinstance(value, str) and value}
        mine = [entry for entry in listed if isinstance(entry, dict) and isinstance(entry.get("path"), str)
                and entry["path"].startswith("/") and "\0" not in entry["path"]
                and (entry.get("id") in names or entry.get("name") in names
                     or (isinstance(entry.get("also"), list)
                         and names.intersection(i for i in entry["also"] if isinstance(i, str))))]
        found = [{"kind": "workspace", "path": entry["path"], "why": None} for entry in mine
                 if entry.get("kind") in ("run", "session")]
        homes = [entry["path"] for entry in mine if entry.get("kind") in ("run-home", "session-home")]
        if homes:
            found.append({"kind": "home", "path": homes[0], "why": None})
        elif instance.kind == "session":
            why = "home-host"
            if host == "local":
                try:
                    directory = self.module("sessions").session_dir(instance.ident or instance.name)
                    why = "home-packed" if self.module("homepack").state(directory) == "packed" else "home-gone"
                except Exception:  # noqa: BLE001 - not known: said as not there
                    why = "home-gone"
            found.append({"kind": "home", "path": None, "why": why})
        else:
            found.append({"kind": "home", "path": None, "why": "home-mcp" if instance.kind == "mcp" else "home-run"})
        if host != "local":
            found.append({"kind": "run-dir", "path": None, "why": "run-dir-host"})
            return found
        directory = None
        try:
            if instance.kind == "session":
                directory = str(self.module("sessions").session_dir(instance.ident or instance.name))
            elif instance.kind == "mcp" and instance.mcp:
                directory = str(self.module("mcp").state_dir(instance.mcp))
            elif isinstance(record.get("directory"), str):
                directory = record["directory"]
        except Exception:  # noqa: BLE001 - not a name sandbox-ai takes: none
            directory = None
        there = bool(directory) and os.path.isdir(directory)
        found.append({"kind": "run-dir", "path": directory if there else None,
                      "why": None if there else "run-dir-gone"})
        return found

    def start_logs_summary(self, host, name):
        """`sandbox-ai logs NAME` on HOST: its blocked egress and file access with the suggestions, as the command
        says them (status, out, err); out at most its last 200000 characters."""
        if not valid_run(name):
            return 2, "", "invalid start"
        status, out, err = self.host_run(host, "logs", name, timeout=180)
        return status, (out or "")[-200_000:], err

    def host_approvals_history(self, host, run=None):
        """The questions of HOST's sandboxes with their answers, as `sandbox-ai approvals history [RUN]` there says
        them (its table, escaped; the newest last). ValueError: not answered."""
        if run is not None and not valid_run(run):
            raise ValueError("invalid run")
        status, out, err = self.host_run(host, "approvals", "history", *([run] if run else []), timeout=60)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return "\n".join(printable(line) for line in out.strip()[-20000:].splitlines())

    # -- files --

    def file_roots(self, extra=()):
        """[(kind, label, path)] of folders the file browser may show: the workspaces and HOME of every
        running sandbox and session that exist on this host, and EXTRA ((kind, label, path) given by the app)."""
        found, seen = [], set()

        def add(kind, label, path):
            if not path:
                return
            path = os.path.realpath(os.path.expanduser(str(path)))
            if path in seen or not os.path.isdir(path):
                return
            seen.add(path)
            found.append((kind, label, path))
        try:
            runs = self.runs()
        except Exception as _exc:  # noqa: BLE001 - the browser shows what it can
            applog.swallowed("backend", "SandboxAI.file_roots: the browser shows what it can", _exc)
            runs = {}
        sessions = self.module("sessions")
        try:
            ids = self.session_ids()  # {name shown: id}: a renamed session keeps its id (its directory)
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: the names are the ids
            applog.swallowed("backend", "SandboxAI.file_roots: an older sandbox-ai: the names are the ids", _exc)
            ids = {}
        names = {key: name for name, key in ids.items()}

        def key_of(name):
            """The id of the session NAME (its name shown, or its id already)."""
            if name in ids:
                return ids[name]
            if name in names:
                return name
            try:
                return sessions.resolve(name) if hasattr(sessions, "resolve") else name
            except ValueError:
                return name
        for name, record in runs.items():
            session = session_of(record)
            shown = names.get(key_of(session), session) if session else None
            add("run", shown or name, record.get("workspace"))
            paths = run_paths(self.launcher, record.get("pid"), info=self.procinfo())
            if session:
                try:
                    add("session-home", shown, sessions.session_dir(key_of(session)) / "home")
                except ValueError:
                    pass
            for workspace in paths["workspaces"]:
                add("run", shown or name, workspace)
            add("run-home", name, paths["state_dir"])
        try:
            rows = sessions.rows()
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.file_roots failed (went on without it)", _exc)
            rows = []
        for row in rows:
            name = row[0]  # the name shown (after a rename); load() and session_dir() take the session's id
            key = key_of(name)
            try:
                data = sessions.load(key)
            except (OSError, ValueError):
                continue
            add("session", name, data.get("workspace"))
            options = paths_from_options(self.launcher, data.get("options", []), data.get("cwd"))
            for workspace in options["workspaces"]:
                add("session", name, workspace)
            try:
                add("session-home", name, sessions.session_dir(key) / "home")
            except ValueError:
                pass
        for kind, label, path in extra:
            add(kind, label, path)
        return found

    def host_file_roots(self, name, timeout=HOST_FOLDERS_WAIT):
        """[(kind, label, path)] of the folders of the running sandboxes and kept sessions on host NAME of `sandbox-ai
        hosts` - their workspaces and HOMEs, as file_roots gives them for this machine, PATH a folder of that host (the
        Files page opens it over the host's SFTP connection) - read with one call there: `sandbox-ai list --folders
        --json` (sandbox-ai 0.1.99 on). None: its sandbox-ai is older and lists no folders (the host's own entry still
        works). ValueError: no answer within TIMEOUT seconds, or not such a list."""
        if not isinstance(name, str) or name == "local" or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name):
            raise ValueError("invalid host")
        status, out, err = self.host_run(name, "list", "--folders", "--json", timeout=timeout)
        if status == 124:
            raise ValueError(f"no answer within {timeout:g} s")
        if status != 0 and "--folders" in (err or "") and ("unrecognized arguments" in err or
                                                            "unrecognised arguments" in err):
            return None
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError(printable_text((err or out).strip()[-1500:]) or f"exit status {status}") from None
        if not isinstance(data, list):
            raise ValueError("not a list of folders")
        found, seen = [], set()
        inside = self.__dict__.setdefault("_host_inside", {})[name] = {}  # (host_sandbox_paths)
        for entry in data:
            if not isinstance(entry, dict) or entry.get("kind") not in HOST_FOLDER_KINDS:
                continue
            path, label = entry.get("path"), entry.get("name")
            if not isinstance(path, str) or not path.startswith("/") or len(path) > 4096 or \
                    any(c in path for c in "\0\n\r"):
                continue
            path = posixpath.normpath(path)
            if path.startswith("//"):
                path = "/" + path.lstrip("/")
            if path in seen:
                continue
            seen.add(path)
            found.append((entry["kind"], printable(label)[:100] if isinstance(label, str) else "", path))
            there = entry.get("sandbox")
            if isinstance(there, str) and there.startswith("/") and len(there) <= 4096 and \
                    not any(c in there for c in "\0\n\r") and len(inside) < HOST_FOLDERS_LIMIT:
                inside[path] = (posixpath.normpath(there), label if entry["kind"] == "run" and valid_run(label)
                                else None)
        return found[:HOST_FOLDERS_LIMIT]

    def host_sandbox_paths(self, name):
        """{folder on host NAME: (its path in the sandbox, the running start whose workspace it is or None)} as that
        host's `list --folders --json` said it last (host_file_roots; sandbox-ai 0.2.87 there): what "Copy path in the
        sandbox" and "Open in the session's browser" need for a host's file. {} before it was read."""
        return dict(self.__dict__.get("_host_inside", {}).get(name) or {})

    def sandbox_paths(self):
        """{host folder (resolved): its path in the sandbox} for the workspaces and HOME of every running sandbox and
        session on this host (sandbox_targets; HOME is SANDBOX_HOME): what the Files page's "Copy path in the
        sandbox" gives. A folder two of them share keeps the first one's."""
        found = {}

        def add(pairs):
            for host, inside in pairs:
                found.setdefault(os.path.realpath(host), inside)

        def ordered(first, others):
            """FIRST (the record's workspace: the one at /work, also when a project file chose it over --workspace)
            and the other workspaces after it, each once."""
            first = os.path.realpath(os.path.expanduser(str(first))) if first else None
            rest = [os.path.realpath(os.path.expanduser(str(w))) for w in others if w]
            return [*([first] if first else []), *(w for w in dict.fromkeys(rest) if w != first)]
        try:
            runs = self.runs()
        except Exception as _exc:  # noqa: BLE001 - what can be read
            applog.swallowed("backend", "SandboxAI.sandbox_paths: what can be read", _exc)
            runs = {}
        sessions = self.module("sessions")
        for record in runs.values():
            paths = run_paths(self.launcher, record.get("pid"), info=self.procinfo())
            add(sandbox_targets(ordered(record.get("workspace"), paths["workspaces"]), paths.get("workspace_names")))
            if paths["state_dir"]:
                add([(paths["state_dir"], SANDBOX_HOME)])
        try:
            rows = sessions.rows()
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.sandbox_paths failed (went on without it)", _exc)
            rows = []
        for row in rows:
            try:
                key = sessions.resolve(row[0]) if hasattr(sessions, "resolve") else row[0]
                data = sessions.load(key)
            except (OSError, ValueError):
                continue
            options = paths_from_options(self.launcher, data.get("options", []), data.get("cwd"))
            add(sandbox_targets(ordered(data.get("workspace"), options["workspaces"]), options["workspace_names"]))
            try:
                add([(sessions.session_dir(key) / "home", SANDBOX_HOME)])
            except ValueError:
                pass
        return found

    def sandbox_folders(self):
        """The folders sandboxes can or could write: the workspaces, HOMEs and rw --mount sources of running
        sandboxes and sessions, sandbox-ai's registry of what earlier runs exposed (exposed_before), and
        what preload_trees() finds without modules."""
        folders = [path for kind, _, path in self.file_roots() if kind in ("run", "run-home", "session", "session-home")]
        folders += self.rw_mounts()
        try:
            folders += [str(p) for p in self.launcher.exposed_before()]
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai: the registry is read directly below
            applog.swallowed("backend", "SandboxAI.sandbox_folders: an older sandbox-ai: the registry is read d…", _exc)
        folders += preload_trees()
        return list(dict.fromkeys(os.path.realpath(f) for f in folders))

    def rw_mounts(self):
        """The rw --mount sources of running sandboxes (their command lines) and sessions (their options)."""
        found = []
        try:
            runs = self.runs()
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.rw_mounts failed (went on without it)", _exc)
            runs = {}
        for record in runs.values():
            found += run_paths(self.launcher, record.get("pid"), info=self.procinfo())["mounts"]
        sessions = self.module("sessions")
        try:
            rows = sessions.rows()
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.rw_mounts failed (went on without it)", _exc)
            rows = []
        for row in rows:
            try:
                data = sessions.load(row[0])
            except (OSError, ValueError):
                continue
            found += paths_from_options(self.launcher, data.get("options", []), data.get("cwd"))["mounts"]
        return found

    def startup_risk(self):
        """InsideSandbox if the app's own files or this sandbox-ai installation lie in a folder sandboxes can
        or could write, else None - decided without loading any sandbox-ai module (see preload_trees)."""
        try:
            check_outside(autostart_paths() + [str(self.directory)], preload_trees())
        except InsideSandbox as exc:
            return exc
        return None

    def autostart_risk(self):
        """Like startup_risk, with everything the loaded modules know (rw mounts, the registry)."""
        try:
            check_outside(autostart_paths() + [str(self.directory)], self.sandbox_folders())
        except InsideSandbox as exc:
            return exc
        return None

    # -- settings --

    def settings_file(self):
        return settings_file()

    def settings(self):
        return app_settings()

    def save_setting(self, key, value):
        self.save_settings({key: value})

    def save_settings(self, values):
        data = json_for_change(self.settings_file())
        changed = {key: value for key, value in values.items() if data.get(key) != value}
        data.update(values)
        try:
            write_private_json(self.settings_file(), data)
        except OSError as exc:
            applog.log("WARNING", "settings", f"{self.settings_file()}: not written ({applog.error_text(exc)}): "
                                              f"{', '.join(map(str, values))}")
            raise
        if changed:  # (the values of settings whose name says secret are not shown)
            applog.log("INFO", "settings", "changed: " + ", ".join(
                f"{key}=" + ("***" if applog.SECRET_OPTION.match(f'--{key}') else applog.redact(repr(value))[:200])
                for key, value in changed.items()))

    # -- other hosts (sandbox-ai hosts): machines whose sandbox-ai this one manages over SSH --

    def hosts_supported(self):
        return (self.directory / "hosts.py").is_file()

    def hosts_file(self):
        """Where sandbox-ai keeps its list of hosts (hosts.config_file: the same rule, without loading hosts.py)."""
        return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "hosts.json"

    def host_entries(self):
        """[{"name", "kind", "ssh", "port", "description", ...}]: this machine ("local") first."""
        return self.module("hosts").entries()

    def host_add(self, name, ssh, port=22, identity="", description="", command="", update_sudo=False):
        """`sandbox-ai hosts add NAME USER@HOST ...`; COMMAND: sandbox-ai's path there if not the usual, UPDATE_SUDO:
        its sandbox-ai is a system installation (updated with sudo)."""
        # (each value joined to its option and the names after "--": a description "-prod" or a key path typed with
        # a leading "-" is never read as an option of its own)
        args = ["hosts", "add", f"--port={int(port)}"]
        if identity:
            args.append(f"--identity={identity}")
        if description:
            args.append(f"--description={description}")
        if command:
            args.append(f"--command={path_value(command, 'sandbox-ai on the host')}")
        if update_sudo:
            args.append("--update-sudo")
        return self.checked(*args, "--", name, ssh, timeout=30)

    def host_set(self, name, update_sudo=None, ssh=None, port=None, identity=None, description=None, command=None):
        """`sandbox-ai hosts set NAME ...`: what is given (not None) changed in place - the address, the port, the key
        ("": the SSH agent's), the description, sandbox-ai's path there ("": the usual) and whether hosts update runs
        its update with sudo. Each value joined to its option (a value starting with "-" is never an option)."""
        args = ["hosts", "set"]
        if ssh is not None:
            args.append(f"--ssh={ssh}")
        if port is not None:
            args.append(f"--port={int(port)}")
        if identity is not None:
            args.append(f"--identity={identity}")
        if description is not None:
            args.append(f"--description={description}")
        if command is not None:
            args.append(f"--command={path_value(command, 'sandbox-ai on the host') if command else ''}")
        if update_sudo is not None:
            args.append(f"--update-sudo={'on' if update_sudo else 'off'}")
        return self.checked(*args, "--", name, timeout=30)

    def host_remove(self, name):
        return self.checked("hosts", "remove", name, timeout=30)

    def host_test(self, name):
        """{"ssh", "version", "doctor", "error", "problem"} of `sandbox-ai hosts test NAME` ("problem": an SSH failure
        with a fix from here, hosts.ssh_failure)."""
        status, out, err = self.call("hosts", "test", name, "--json", timeout=150)
        try:
            result = json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}") from None
        if isinstance(result, dict) and result.get("problem") and isinstance(result.get("error"), str):
            ssh_noted(result["error"], name, result["problem"])  # (its fix is offered: ssh_offer)
        return result

    # -- the fixes of an SSH failure from here (ssh_offer; hosts.ssh_failure): this machine's side of the connection --

    def host_key_review(self, name):
        """What host NAME shows now against the keys known for it (hosts.review_host_key: {"name", "host", "old",
        "new", "known"}), for the human to decide on. ValueError: not read."""
        return self.module("hosts").review_host_key(name)

    def host_key_trust(self, name, seen):
        """Trust what host NAME shows now, for that host only, when it is still what the human saw (SEEN: the
        fingerprints of host_key_review's "new"); its shared connection is closed (hosts.trust_host_key)."""
        result = self.module("hosts").trust_host_key(name, list(seen))
        with self._masters_lock:
            self._masters.clear()
        return result

    def host_key_state(self, name):
        """{"identity", "locked", "public"} of host NAME's key here (hosts.key_state)."""
        return self.module("hosts").key_state(name)

    def host_key_unlock(self, key, passphrase):
        """The key file KEY into the ssh-agent with its PASSPHRASE (asked, never kept; an agent for this app and what
        it starts when none answers: hosts.add_to_agent)."""
        return self.module("hosts").add_to_agent(key, passphrase)

    def host_key_install(self, name, password, create=False):
        """Key login on host NAME: this machine's key put into its authorized_keys over one login with the user's
        PASSWORD there (asked, used for that login only, never kept: hosts.install_key; CREATE: ~/.ssh/id_ed25519
        made first, there is no key yet). Returns the key file."""
        return self.module("hosts").install_key(name, password, create=create)

    def host_run(self, name, *args, timeout=120, input=None, limit=None):
        """(status, out, err) of `sandbox-ai ARGS` on host NAME (this machine for "local"). INPUT, if given, is its
        standard input (a secret's value: never an argument); `sandbox-ai hosts run` hands its own on to ssh. LIMIT: the
        most bytes of output it may print (call()). Through the host's shared SSH connection, as `sandbox-ai hosts run`
        does it (shared_connection). What ssh said when it failed comes clean (ssh_clean)."""
        return self.usage_clean(name, self.ssh_clean(name, self.host_run_raw(
            name, *args, timeout=timeout, input=input, limit=limit)), args)

    def usage_clean(self, name, result, args):
        """RESULT ((status, out, err) of `sandbox-ai ARGS` on host NAME) with the answer of a sandbox-ai that does not
        know the command or an option - argparse's usage and "invalid choice: 'team' (choose from …)", main's
        "unknown command" - as what it means (too_old_error: "The sandbox-ai on NAME does not know `sandbox-ai team
        list` yet …", noted: whatever shows it offers "Update sandbox-ai on NAME"), then what it said in one short
        line (the callers that read "invalid choice", "unrecognized arguments: …" still find it). For every caller
        of host_run: audit r4 P4 - the Teams page, the VPN box and the Secrets backend line showed the usage."""
        status, out, err = result
        if name in (None, "local") or status != 2 or not TOO_OLD_WORDS.search(str(err or "")):
            return result
        try:
            found = self.too_old_error(name, (status, out, err), [str(word) for word in args[:2]
                                                                  if not str(word).startswith("-")] or ["…"])
        except Exception as _exc:  # noqa: BLE001 - said as it came
            applog.swallowed("backend", "SandboxAI.usage_clean: said as it came", _exc)
            found = None
        if found is None:
            return result
        said = next((line.strip() for line in reversed(str(err).splitlines()) if TOO_OLD_WORDS.search(line)), "")
        said = re.sub(r" \(choose from .*$|; see sandbox-ai --help$", "", said)[:200]
        return status, out, f"{found} ({said})"  # (ONE line: a caller that keeps the last line shows it - r5 S5)

    def ssh_clean(self, name, result):
        """RESULT ((status, out, err) of a command on host NAME) with what ssh or the remote shell said, when it failed,
        in a few clean words (hosts.ssh_failure): a changed host key, a refused key, no sandbox-ai there - noted, so
        the warning that shows them offers the fix (ssh_offer); no carriage returns, never cut mid-word (callers keep
        its last 500 characters: ssh's banner was cut mid-word)."""
        status, out, err = result
        if name == "local" or status not in (126, 127, 255):
            return result
        failure = getattr(self.module("hosts"), "ssh_failure", None)
        if callable(failure):
            try:
                problem, text = failure(name, status, out, err)
            except Exception as _exc:  # noqa: BLE001 - said as it came
                applog.swallowed("backend", "SandboxAI.ssh_clean: said as it came", _exc)
                problem, text = None, None
            if problem:
                return status, out, ssh_noted(text, name, problem)
        # (what it printed before it failed too: a page that shows it - Images, Monitor - showed "\x0d": r4 P13)
        return (status, str(out or "").replace("\r\n", "\n").replace("\r", "\n"),
                str(err or "").replace("\r\n", "\n").replace("\r", "\n"))

    def host_run_raw(self, name, *args, timeout=120, input=None, limit=None):
        """host_run, with what ssh said as it said it."""
        no_empty_command(args)
        extra = {**({} if input is None else {"input": input}), **({} if limit is None else {"limit": limit})}
        if name == "local":
            if tuple(args) == ("list", "--json") and input is None and self.run is subprocess.run:
                return self.local_list_json()
            return self.call(*args, timeout=timeout, **extra)
        deadline = time.monotonic() + timeout
        shared = self.shared_connection(name, deadline)
        argv = self.ssh_argv(name, args, control=shared[1] if shared else None)
        if argv is None:
            shared = None
        left = max(1, deadline - time.monotonic()) if shared else timeout
        status, out, err = self.call("hosts", "run", name, "--", *args, timeout=left, argv=argv, **extra)
        if shared is None:
            return status, out, err
        hosts, (entry, control) = self.module("hosts"), shared
        if status == 255 or (status == 124 and not out):
            # As sandbox-ai's own hosts.run: the master may be dead (it still answers -O check): it takes no new
            # sessions, the next command makes a new one; run once more on a connection of its own only when the
            # command never reached the host (the master refused the session) - never a command that may have run.
            self.forget_master(control)
            with contextlib.suppress(Exception):
                hosts.stop_master(entry, control, how="stop")
            if status == 255 and hosts.mux_refused(out, err):
                argv = self.ssh_argv(name, args)
                status, out, err = self.call("hosts", "run", name, "--", *args, argv=argv, timeout=max(
                    deadline - time.monotonic(), min(timeout, getattr(hosts, "CONNECT_TIMEOUT", 10) + 5)), **extra)
        elif "Control socket connect(" in (err or ""):
            self.forget_master(control)  # a socket nobody answers: checked (and cleaned up) at the next command
        elif status not in (124, 127, CANCELLED):
            with self._masters_lock:  # it carried this command: used without a check for MASTER_TRUSTED seconds
                self._masters[str(control)] = time.monotonic()
        return status, out, err

    def local_list_json(self):
        """(status, out, err) of `sandbox-ai list --json` on this machine, run in this process: sandbox-ai's own starts
        module with the arguments the command takes - the same listing, without a Python start (70 ms of a core, and
        `podman pod ps` each time, for the Terminals page's look every few seconds; here Podman's answer is kept a
        while, as for the Sessions page). An older sandbox-ai without the module's main runs the command."""
        try:
            starts = self.module("starts")
            if not callable(getattr(starts, "main", None)):
                raise AttributeError("main")
        except Exception as _exc:  # noqa: BLE001 - the command itself then
            applog.swallowed("backend", "SandboxAI.local_list_json: the command itself then", _exc)
            return self.call("list", "--json", timeout=90)
        said, errors = [], []
        try:
            status = starts.main(["list", "--json"], out=said.append, err=errors.append)
        except SystemExit as exc:
            status = exc.code if isinstance(exc.code, int) else 1
        except Exception as exc:  # noqa: BLE001 - as the command would say it
            return 1, "", f"sandbox-ai list: {exc}"
        return int(status or 0), "".join(f"{line}\n" for line in said), "".join(f"{line}\n" for line in errors)

    def shared_connection(self, name, deadline):
        """(entry, control socket) of host NAME's shared SSH connection (sandbox-ai's hosts module: one ssh master per
        host, ControlPersist), started when needed, or None (switched off, an older sandbox-ai, it could not start:
        the command connects on its own). A read through it costs a session on an open connection - not a TCP
        connection, a key exchange and a login on the host every few seconds. A connection that carried a command
        in the last MASTER_TRUSTED seconds is used without asking it first (`ssh -O check`, a process each time)."""
        if self.run is not subprocess.run:
            return None
        try:
            hosts = self.module("hosts")
            if not all(callable(getattr(hosts, n, None)) for n in
                       ("load", "control_path", "ensure_master", "stop_master", "mux_refused", "argv")) or \
                    "control" not in inspect.signature(hosts.argv).parameters:
                return None
            entry = hosts.load().get(name)
            control = hosts.control_path(entry) if isinstance(entry, dict) else None
            if control is None:
                return None
            with self._masters_lock:
                used = self._masters.get(str(control))
            if used is not None and time.monotonic() - used < MASTER_TRUSTED and control.exists():
                return entry, control
            if not hosts.ensure_master(entry, control, deadline=deadline):
                return None
        except Exception as _exc:  # noqa: BLE001 - the command connects on its own (and says what is wrong)
            applog.swallowed("backend", "SandboxAI.shared_connection: the command connects on its own (and says…", _exc)
            return None
        return entry, control

    def forget_master(self, control):
        with self._masters_lock:
            self._masters.pop(str(control), None)

    def ssh_argv(self, name, args, control=None):
        """The command line `sandbox-ai hosts run NAME -- ARGS` runs (hosts.argv: ssh with the host's settings and the
        remote command; CONTROL: through that shared connection), built here with sandbox-ai's own hosts module: a
        read of another host - the polls ask each host every few seconds - costs an ssh, not two Python starts
        (main.py, hosts.py: about 0.1 s of CPU) on top. None - the command itself runs then - with a runner of the
        tests, an older sandbox-ai, or a host it does not know (its own message says so)."""
        if self.run is not subprocess.run:
            return None
        try:
            hosts = self.module("hosts")
            if not callable(getattr(hosts, "argv", None)):
                return None
            argv = hosts.argv(name, [str(arg) for arg in args], **({"control": control} if control else {}))
        except Exception as _exc:  # noqa: BLE001 - sandbox-ai's own command reports it
            applog.swallowed("backend", "SandboxAI.ssh_argv: sandbox-ai's own command reports it", _exc)
            return None
        return list(argv) if argv and isinstance(argv, (list, tuple)) and all(isinstance(a, str) for a in argv) \
            else None

    def forward_folder(self):
        """(folder, socket) for one forward of a socket on another host to this machine (hosts.forward_folder: a new
        folder, 0700, this user's alone, under sandbox-ai's own private folder - never one a sandbox mounts - and a
        socket path short enough for macOS). ValueError: no such folder, or an older sandbox-ai without forwards."""
        hosts = self.module("hosts")
        if not callable(getattr(hosts, "forward_folder", None)):
            raise ValueError(local_cannot_forward())
        return hosts.forward_folder()

    def forward_argv(self, host, local, remote):
        """The ssh command line that forwards the socket REMOTE on host HOST to the socket LOCAL here (hosts.forward_argv:
        the host's own ssh settings, as every command to it - never another trust decision). ValueError: no such host,
        a path ssh would read differently, an older sandbox-ai."""
        hosts = self.module("hosts")
        if not callable(getattr(hosts, "forward_argv", None)):
            raise ValueError(local_cannot_forward())
        return [str(word) for word in hosts.forward_argv(host, str(local), str(remote))]

    def host_instances(self, name, timeout=60, watch=False, wait=False):
        """The starts on host NAME (`sandbox-ai list --json` there, over SSH) as [Instance] with HOST set: what the
        Sessions page lists beside this account's own.

        WATCH: `list --json --watch` there instead (one SSH command that answers at once with the listing and a
        stamp); WAIT (with WATCH, after a read that gave a stamp): it waits there for a change of the starts, at most
        WATCH_SECONDS - one command per change or per WATCH_SECONDS instead of one every 10 s. A host whose sandbox-ai
        does not know `--watch` is read as before (list_watching(HOST) says which)."""
        if watch and name not in getattr(self, "_list_unknown", set()):
            try:
                return self.watched_instances(name, timeout, wait)
            except ValueError as exc:
                self._list_stamps.pop(name, None)  # (the next read starts at once, without a stamp)
                if not re.search(r"invalid choice|unrecognized arguments", str(exc)):
                    raise
                self._list_unknown = {*getattr(self, "_list_unknown", set()), name}
        data = self.host_json(name, "list", "--json", timeout=timeout)
        return [i for i in (listed_instance(name, entry) for entry in data) if i is not None]

    @property
    def _list_stamps(self):
        stamps = self.__dict__.get("_list_stamps_kept")
        if stamps is None:
            stamps = self.__dict__["_list_stamps_kept"] = {}
        return stamps

    def list_watching(self, name):
        """True while the last read of the starts of host NAME was a `list --json --watch` that gave a stamp: its
        next read can wait there for a change (host_instances(watch=True, wait=True))."""
        return name in self._list_stamps

    def list_changed(self, name):
        """Whether the last watched read of host NAME's starts differed from the one before (True when not known)."""
        return self.__dict__.get("_list_changed", {}).get(name, True)

    def watched_instances(self, name, timeout, wait):
        """[Instance] of `sandbox-ai list --json --watch [--since STAMP --timeout WATCH_SECONDS]` on host NAME; the
        stamp is kept for the next read. ValueError: not answered, or no `--watch` there (the text of the refusal)."""
        stamp = self._list_stamps.get(name) if wait else None
        argv = ["list", "--json", "--watch"]
        if stamp:
            argv += ["--since", stamp, "--timeout", str(WATCH_SECONDS)]
            timeout = max(timeout, WATCH_SECONDS + REMOTE_QUESTION_WAIT)
        data = self.host_json(name, *argv, timeout=timeout)
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list) \
                or not isinstance(data.get("stamp"), str) or not 0 < len(data["stamp"]) <= 64 \
                or not re.fullmatch(r"[0-9a-zA-Z]+", data["stamp"]):
            raise ValueError(f"{name}: not a list of starts")
        self.__dict__.setdefault("_list_changed", {})[name] = data["stamp"] != self._list_stamps.get(name)
        self._list_stamps[name] = data["stamp"]
        return [i for i in (listed_instance(name, entry) for entry in data["entries"]) if i is not None]

    def ended_starts(self, name="local"):
        """The starts that ended on host NAME (this machine for "local"), as `sandbox-ai list --all --json` there lists
        them (stopped MCP servers, kept starts that do not run) - [Instance] keyed ended:HOST:NAME, never equal to a
        key of what runs. ValueError: no answer."""
        data = self.host_json(name, "list", "--all", "--json", timeout=60)
        found = []
        for entry in data if isinstance(data, list) else []:
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or \
                    not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}", entry["name"]):
                continue
            state = str(entry.get("state") or "")
            if state in ("running", "paused", "starting"):
                continue
            kind = entry.get("kind") if entry.get("kind") in ("session", "run", "mcp") else "run"
            ident = start_id(entry)
            found.append(Instance(kind, f"ended:{name}:{ident}", entry["name"], project=str(
                entry.get("workspace") or ""), agent=str(entry.get("agent") or ""),
                started=str(entry.get("started") or ""), state=state or "ended", record=entry, host=name,
                session=entry["name"] if kind == "session" else None, mcp=entry["name"] if kind == "mcp" else None,
                backend=printable(entry.get("backend"))[:20] if isinstance(entry.get("backend"), str) else "",
                ident=ident))
        return found

    def start_history(self, name, host="local"):
        """What happened to the start NAME on HOST: [{"time", "event", "run", ...}] of `sandbox-ai list --history NAME
        --json`. ValueError: not answered."""
        if not valid_run(name):
            raise ValueError("invalid start")
        data = self.host_json(host, "list", "--history", name, "--json", timeout=60)
        if not isinstance(data, list):
            raise ValueError("not a history")
        return [entry for entry in data if isinstance(entry, dict)]

    # --- the workspace checkpoints of a start (sandbox-ai checkpoint) -------------------------------------------------

    def checkpoints_supported(self, host="local"):
        """Whether this sandbox-ai has `sandbox-ai checkpoint` (looked up once; a host's: its version, 0.1.99 on)."""
        if host != "local":
            status = (self.host_statuses(cached=True) or {}).get(host) or {}
            version = str(status.get("version") or "")
            parts = tuple(int(x) for x in re.findall(r"\d+", version)[:3])
            return not parts or parts >= (0, 1, 99)
        known = self.__dict__.get("_checkpoints_supported")
        if known is None:
            known = self.__dict__["_checkpoints_supported"] = (self.directory / "checkpoints.py").is_file()
        return known

    def checkpoints(self, name, host="local"):
        """The checkpoints of the start NAME on HOST, newest first (`sandbox-ai checkpoint list NAME --json`); [] when
        it has none yet. ValueError: not answered."""
        if not valid_run(name):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "checkpoint", "list", name, "--json", timeout=60)
        if status != 0:
            text = (err or out).strip()
            if "has checkpoints" in text:  # (no start of that name has any yet)
                return []
            raise ValueError(printable_text(said_fix.ending(text, f"exit status {status}"))[:1500])
        data = json.loads(out or "[]")
        return [entry for entry in data if isinstance(entry, dict) and isinstance(entry.get("id"), str)
                and CHECKPOINT_ID.fullmatch(entry["id"])] if isinstance(data, list) else []

    def checkpoint_create(self, name, host="local", label=None):
        """A checkpoint of the start NAME's workspaces now (`checkpoint create NAME --json [--label TEXT]`): its
        record. ValueError: not taken (its words)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        if label is not None and (not isinstance(label, str) or len(label) > 500 or any(c in label for c in "\n\r\0")):
            raise ValueError("a label is one line")
        return self.checkpoint_json(host, "checkpoint", "create", name, "--json",
                                    *([f"--label={label}"] if label else []), timeout=CHECKPOINT_SECONDS)

    def checkpoint_diff(self, ident, host="local"):
        """What changed since the checkpoint IDENT (`checkpoint diff ID --json`): {"roots", "counts"}."""
        return self.checkpoint_json(host, "checkpoint", "diff", checkpoint_id(ident), "--json",
                                    timeout=CHECKPOINT_SECONDS)

    def checkpoint_preview(self, ident, host="local", paths=()):
        """What restoring IDENT would change (`checkpoint restore ID --dry-run --json [--path P]...`): nothing is
        written."""
        return self.checkpoint_json(host, "checkpoint", "restore", checkpoint_id(ident), "--dry-run", "--json",
                                    *checkpoint_paths(paths), timeout=CHECKPOINT_SECONDS)

    def checkpoint_restore(self, ident, host="local", paths=()):
        """IDENT put back (`checkpoint restore ID --yes --json [--path P]...`; asked first: checkpoint-restore); a
        checkpoint of the state before is taken first ("before")."""
        return self.checkpoint_json(host, "checkpoint", "restore", checkpoint_id(ident), "--yes", "--json",
                                    *checkpoint_paths(paths), timeout=CHECKPOINT_SECONDS)

    def checkpoint_delete(self, ident, host="local"):
        """The checkpoint IDENT removed (`checkpoint delete ID --yes`; asked first: checkpoint-delete)."""
        status, out, err = self.host_run(host, "checkpoint", "delete", checkpoint_id(ident), "--yes", timeout=300)
        if status != 0:
            text = (err or out).strip()
            raise ValueError(printable_text(said_fix.ending(text, f"exit status {status}"))[:1500])
        return True

    def checkpoint_json(self, host, *args, timeout=120):
        """The JSON object of `sandbox-ai ARGS` on HOST; ValueError with its last words when it failed."""
        status, out, err = self.host_run(host, *args, timeout=timeout)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            text = (err or out).strip()
            raise ValueError(printable_text(said_fix.ending(text, f"exit status {status}"))[:1500])
        return data

    # --- the workspace review after each run, and the MCP tool definitions pinned per project ------------------------

    def workspace_reviews(self, host="local"):
        """What the runs of every project on HOST changed in files the host runs or trusts (`sandbox-ai workspace review
        --all --json`): [{"run", "time", "log_dir", "stored", "changes": [{"workspace", "sandbox", "path", "change",
        "why", "diff", "findings", "restorable", "why_not", "decision"}]}], oldest first. ValueError: not answered."""
        status, out, err = self.host_run(host, "workspace", "review", "--all", "--json", timeout=120)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, list):
            text = (err or out).strip()
            raise ValueError(printable_text(said_fix.ending(text, f"exit status {status}"))[:1500])
        return [item for item in data if isinstance(item, dict) and isinstance(item.get("changes"), list)
                and valid_run(item.get("run")) and absolute_line(item.get("log_dir"))]

    def workspace_review_decide(self, log_dir, run, path, decision, host="local"):
        """Keep (DECISION "keep") the change of PATH in RUN, or restore the file as it was at the start ("restore";
        asked first: workspace-restore) - `sandbox-ai workspace review RUN --log-dir DIR --keep|--restore PATH [--yes]
        --json` on HOST. ValueError: refused (its words)."""
        if decision not in ("keep", "restore"):
            raise ValueError("a decision is keep or restore")
        if not valid_run(run) or not absolute_line(log_dir) or not plain_line(path):
            raise ValueError("invalid run, log folder or path")
        status, out, err = self.host_run(host, "workspace", "review", run, f"--log-dir={log_dir}",
                                         f"--{decision}={path}", *(["--yes"] if decision == "restore" else []),
                                         "--json", timeout=120)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or status != 0:
            failed = data.get("failed") if isinstance(data, dict) else None
            text = (failed[0].get("error") if failed and isinstance(failed[0], dict) else None) or (err or out).strip()
            raise ValueError(printable_text(said_fix.ending(text, f"exit status {status}"))[:1500])
        return data

    def supply_chain_check(self, directory, online=False, host=None):
        """The supply-chain check of DIRECTORY on HOST (this machine: None or "local"): `sandbox-ai supply-chain check DIR
        --json --fail-on never` there, offline; ONLINE (the human's explicit choice: package names and versions go to
        the registries and osv.dev) adds --online. The answer, checked and bounded (parse_supply_chain): {"directory",
        "checked", "online", "files", "packages", "findings", "summary", "notes", "truncated"}. SupplyChainUnavailable:
        the sandbox-ai there has no such command (needs 0.2.71); ValueError: not answered (its words)."""
        host = host or "local"
        if not absolute_line(directory):
            raise ValueError("a project is an absolute path on one line")
        args = ["supply-chain", "check", directory, "--json", "--fail-on", "never"] + (["--online"] if online else [])
        status, out, err = self.host_run(host, *args, timeout=SUPPLY_CHAIN_ONLINE_SECONDS if online else
                                         SUPPLY_CHAIN_SECONDS)
        said = printable_text((err or "").strip() or (out or "").strip())
        if status in (0, 1):  # (1: a finding at or above --fail-on; the JSON is printed all the same)
            return parse_supply_chain(out)
        if "invalid choice: 'supply-chain'" in said or "argument command: invalid choice" in said:
            raise SupplyChainUnavailable()
        raise ValueError(said_fix.ending(said, f"exit status {status}")[:1500])

    # --- a start's agent memory and session files, read only; its folder as one archive (sandbox-ai session) ---------

    def session_inspect_supported(self, host="local"):
        """Whether this sandbox-ai has `sandbox-ai session memory|files|export` (a host's: its version, 0.1.99 on)."""
        if host != "local":
            status = (self.host_statuses(cached=True) or {}).get(host) or {}
            parts = tuple(int(x) for x in re.findall(r"\d+", str(status.get("version") or ""))[:3])
            return not parts or parts >= (0, 1, 99)
        known = self.__dict__.get("_session_inspect_supported")
        if known is None:
            known = self.__dict__["_session_inspect_supported"] = (self.directory / "session_inspect.py").is_file()
        return known

    def tls_debug_here(self):
        """Settings > Privacy: the TLS proxy's debug record is on (tls_debug of this machine's defaults): the Connections
        page offers its TLS proxy pane then."""
        return self.sandbox_defaults()[0].get("tls_debug") is True

    def redact_activity_here(self):
        """Settings > Privacy: Redact the activity records (redact_activity of this machine's defaults)."""
        return self.sandbox_defaults()[0].get("redact_activity") is True

    def host_redaction(self, name, agent):
        """["--redact-activity"] for a start on host NAME when this machine's setting redacts the records and that
        host's launcher takes the option (its kept version is 0.2.76 or later, or its options read already list it): the
        host's own defaults would otherwise decide. [] for this machine (its own start reads the setting itself), for an
        older host (it would refuse the option), and when this machine's setting is off."""
        if name == "local" or not self.redact_activity_here():
            return []
        known = self.cached_launch_options(name, agent)
        if known is not None:
            return [REDACT_OPTION] if REDACT_OPTION in known else []
        try:
            version = (self.host_statuses(cached=True).get(name) or {}).get("version")
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.host_redaction: no status of the host", _exc)
            return []
        parts = tuple(int(x) for x in re.findall(r"\d+", str(version or ""))[:3])
        return [REDACT_OPTION] if parts >= REDACT_SINCE else []

    def hide_secrets_here(self):
        """Settings > Privacy: Hide logins and keys in file views (hide_secrets of this machine's defaults)."""
        return self.sandbox_defaults()[0].get("hide_secrets") is True

    def file_view_json(self, host, *args, timeout=120):
        """checkpoint_json of a file view (`session memory|files`): of another host with --hide-secrets when this
        machine's setting hides logins and keys (this machine's sandbox-ai reads it itself); an older sandbox-ai there
        knows no --hide-secrets - it never lists them - and is asked again without it."""
        if host == "local" or not self.hide_secrets_here():
            return self.checkpoint_json(host, *args, timeout=timeout)
        try:
            return self.checkpoint_json(host, *args, "--hide-secrets", timeout=timeout)
        except ValueError as exc:
            if "--hide-secrets" not in str(exc):
                raise
        return self.checkpoint_json(host, *args, timeout=timeout)

    def session_memory(self, name, host="local", source="auto", file=None, show_secret=False):
        """The agent's memory of the start NAME on HOST (`sandbox-ai session memory NAME --from SOURCE --json [--file
        F [--show-secret]]`): {"source": "home"|"store", "path", "files": [{"name", "size", "modified", "secret"(,
        "text", "binary")}], "notes", "hidden"}. SHOW_SECRET: the text of a file marked as a login or key (asked
        first: show-secret-file). ValueError: not read (its words)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        if source not in ("auto", "home", "store"):
            raise ValueError("invalid source")
        return self.file_view_json(host, "session", "memory", name, f"--from={source}", "--json",
                                   *([f"--file={listed_file(file)}"] if file is not None else []),
                                   *(["--show-secret"] if show_secret and file is not None else []), timeout=120)

    def session_files(self, name, host="local", file=None, full=False, show_secret=False):
        """The agents' session files of the start NAME on HOST (`sandbox-ai session files NAME --json [--file F
        [--full] [--show-secret]]`): {"home", "files": [{"name", "agent", "size", "modified", "format", "verified",
        "secret"}], "hidden"}, with FILE its "messages" [{"role", "time", "text", "tool", "error"}] and "notes".
        SHOW_SECRET: a file marked as a login or key (asked first: show-secret-file). ValueError: not read (its
        words)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        return self.file_view_json(host, "session", "files", name, "--json",
                                   *([f"--file={listed_file(file)}"] if file is not None else []),
                                   *(["--full"] if full and file is not None else []),
                                   *(["--show-secret"] if show_secret and file is not None else []), timeout=300)

    def session_export(self, name, out, include_secrets=False, with_workspace=False, host="local"):
        """The folder of the kept start NAME as a new tar.gz OUT (`sandbox-ai session export NAME OUT
        --json [--include-secrets --yes]`): {"path", "files", "bytes", "left_out": [{"path", "why", "secret"}],
        "secrets_left_out", "include_secrets"}. INCLUDE_SECRETS: its logins and keys too (asked first:
        session-export-secrets). HOST: a start of that host, OUT a new file there (run on the host). ValueError: not
        written (its words)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        if not isinstance(out, str) or not out.startswith("/") or any(c in out for c in "\n\r\0"):
            raise ValueError("choose where the archive is written (a new file, its path in full)")
        return self.checkpoint_json(host or "local", "session", "export", name, "--json",
                                    *(["--include-secrets", "--yes"] if include_secrets else []),
                                    *(["--with-workspace"] if with_workspace else []), "--", out,
                                    timeout=3600)

    def collect(self, host="local", dry_run=True, days=None, caches=False):
        """`sandbox-ai gc [--older-than DAYS] [--caches] [--dry-run] --json` on HOST: {"removed", "leftovers",
        "histories", "skipped", "damaged", "days", "dry_run", "compacted", "caches"}. CACHES: the download caches of
        the stopped kept starts' HOMEs too. ValueError: not answered."""
        if days is not None and not (isinstance(days, int) and not isinstance(days, bool) and 0 <= days <= 36500):
            raise ValueError("invalid number of days")
        data = self.host_json(host, "gc", *([f"--older-than={days}"] if days is not None else []),
                              *(["--caches"] if caches else []), *(["--dry-run"] if dry_run else []), "--json",
                              timeout=300 if dry_run else 1800, strict=not dry_run)  # (compressing gigabytes of
        # logs takes minutes; exit 1: a full disk kept things from going - its words, never "Removed")
        if not isinstance(data, dict):
            raise ValueError("not what sandbox-ai gc says")
        return data

    def collect_as_shown(self, host, shown, caches=False):
        """`sandbox-ai gc` on HOST removing what its dry run SHOWN listed and nothing else: with the same
        --older-than (and --caches), and only when a dry run now still lists exactly that (GcChanged otherwise: a start
        was used or ended meanwhile, keep_days changed). Returns what gc says it removed."""
        days = shown.get("days") if isinstance(shown, dict) else None
        days = days if isinstance(days, int) and not isinstance(days, bool) and days >= 0 else None
        extra = {"caches": True} if caches else {}
        if gc_plan(self.collect(host, True, days=days, **extra)) != gc_plan(shown):
            raise GcChanged(host)
        return self.collect(host, False, days=days, **extra)

    def state_usage(self, host="local"):
        """`sandbox-ai gc --usage --json` on HOST: how big each part of what sandbox-ai keeps there is, the biggest
        items, and what gc would free ({"total", "parts", "podman", "would_free", "scan"}). ValueError: not answered
        (an older sandbox-ai there knows no --usage)."""
        data = self.host_json(host, "gc", "--usage", "--json", timeout=330)
        if not isinstance(data, dict) or not isinstance(data.get("parts"), dict):
            raise ValueError("not what sandbox-ai gc --usage says")
        return data

    def home_details(self, host="local", name=None):
        """`sandbox-ai gc --usage --detail [NAME] --json` on HOST: what is in the kept HOMEs (or NAME's) by kind
        ({"starts", "kinds", "scan"}). ValueError: not answered (an older sandbox-ai there knows no --detail)."""
        data = self.host_json(host, "gc", "--usage", "--detail", *([name] if name else []), "--json", timeout=330)
        if not isinstance(data, dict) or not isinstance(data.get("starts"), list):
            raise ValueError("not what sandbox-ai gc --usage --detail says (sandbox-ai 0.1.98 or later knows it)")
        return data

    def storage_check(self, host="local", name=None, dry_run=False):
        """`sandbox-ai gc --check [--home NAME] [--dry-run] --json` on HOST: the storage check's plan ({"plan":
        [{"kind", "start", "what", "bytes", "estimate", "argv", "command", "safe_running", "checked"}], "total",
        "threshold", "above", "grew", "starts", "said", "notice"}; with NAME that start's storage: "detail", "logs",
        "checkpoints", "compacted", "packed"). Without DRY_RUN the storage rules are applied and the sizes recorded
        (the app's own check). ValueError: not answered (sandbox-ai 0.1.99 or later knows --check)."""
        if name is not None and not valid_run(name):
            raise ValueError("invalid start")
        data = self.host_json(host, "gc", "--check", "--json", *(["--dry-run"] if dry_run else []),
                              *(["--home", name] if name else []), timeout=900)
        if not isinstance(data, dict) or not isinstance(data.get("plan"), list):
            raise ValueError("not what sandbox-ai gc --check says (sandbox-ai 0.1.99 or later knows it)")
        return data

    def storage_report(self, host="local"):
        """`sandbox-ai gc --report --json` on HOST: where the space of the kept starts is, per project and per start,
        by what it is ({"projects": [{"project", "starts", "bytes", "classes", "regenerable"}], "starts": [...],
        "totals", "recommend", "titles", "scan"}). ValueError: not answered (sandbox-ai 0.2.73 or later knows it)."""
        data = self.host_json(host, "gc", "--report", "--json", timeout=330)
        if not isinstance(data, dict) or not isinstance(data.get("projects"), list) \
                or not isinstance(data.get("starts"), list):
            raise ValueError("not what sandbox-ai gc --report says (sandbox-ai 0.2.73 or later knows it)")
        return data

    def storage_apply(self, host, argv):
        """One item of the storage check's plan: its command ARGV (storage_argv: only the gc forms the plan names)
        run on HOST, with --json. What gc says ({} when it says no JSON). ValueError: it failed (its words)."""
        argv = storage_argv(argv)
        status, out, err = self.host_run(host, *argv, "--json", timeout=3600)
        if status != 0:
            raise ValueError(failure_words(err or out) or f"exit status {status}")
        try:
            found = json.loads(out)
        except (ValueError, RecursionError):
            return {}
        return found if isinstance(found, dict) else {}

    def storage_last_check(self):
        """When this machine's last storage check ran (seconds since the epoch; storage.json), or None."""
        try:
            storage = self.module("storage")
            found = storage.read_state(storage.STATE).get("last_check")
            return storage.seconds(found.get("time")) if isinstance(found, dict) else None
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai has no storage.py
            applog.swallowed("backend", "SandboxAI.storage_last_check: none", _exc)
            return None

    def storage_sizes(self):
        """{start id: {"bytes", "growth", "measured", "since"}} of this machine's last storage check (one small file;
        {} before one, or with an older sandbox-ai)."""
        try:
            return self.module("storage").last_sizes()
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai has no storage.py
            applog.swallowed("backend", "SandboxAI.storage_sizes: none (an older sandbox-ai, or not readable)", _exc)
            return {}

    def host_net_options(self, name, command="allow"):
        """The options `sandbox-ai net COMMAND` takes on host NAME (its --help there, parsed), kept per host and
        sandbox-ai version (for NET_OPTIONS_SECONDS without a known version). ValueError: no answer."""
        return self.host_command_options(name, "net", command)

    def host_command_options(self, name, *command, fresh=False):
        """The options `sandbox-ai COMMAND... --help` lists on host NAME, kept per host, command and sandbox-ai version
        (for NET_OPTIONS_SECONDS without a known version); FRESH: asked now. ValueError: no answer."""
        try:
            version = (self.host_statuses(cached=True).get(name) or {}).get("version")
        except Exception as _exc:  # noqa: BLE001
            # (an older sandbox-ai, or no list of hosts: asked every NET_OPTIONS_SECONDS)
            applog.swallowed("backend", "SandboxAI.host_command_options: an older sandbox-ai, or no list of hos…", _exc)
            version = None
        cache = self.__dict__.setdefault("_net_options", {})
        key = (name, *command, version)
        kept = cache.get(key)
        if kept is not None and not fresh and (version or time.time() - kept[0] < NET_OPTIONS_SECONDS):
            return set(kept[1])
        status, out, err = self.host_run(name, *command, "--help", timeout=60)
        found = set(re.findall(r"(?<![\w-])--[a-z0-9][a-z0-9-]*", out)) if status == 0 else set()
        if not found:
            raise ValueError((err or out).strip()[-300:] or f"exit status {status}")
        cache[key] = (time.time(), found)
        return found

    def host_answer(self, host, argv, timeout=60):
        """`sandbox-ai approvals allow|deny ID --scope S [--no-open|--name|--domain D|--yes|--all-of-kind|--host|--keep]`
        (ARGV) on HOST: (status, out, err); each option newer sandbox-ai versions brought only where that host's
        sandbox-ai knows it (else said: update the host - never its "unrecognized arguments")."""
        # (ask-again: the answer taken back - Undo, Ask again - is that host's command too)
        if len(argv) < 2 or argv[0] != "approvals" or argv[1] not in ("allow", "deny", "ask-again"):
            return 2, "", "not an answer"
        try:
            self.require_options(host, ("approvals", argv[1]), [o for o in argv if o in ANSWER_OPTIONS])
        except HostTooOld as exc:
            return 2, "", str(exc)
        return self.host_run(host, *argv, timeout=timeout)

    def host_answer_relaying(self, host, argv, ident, url, timeout=60):
        """host_answer, then - an allowed browser question of another HOST whose page opens here and whose URL sends
        the browser back to the sandbox's loopback (its "callback", approvals list --json) - this machine's one-shot
        catcher for that callback: `sandbox-ai approvals relay ID --url URL --host HOST` here, which forwards the one
        request over the host's SSH connection (`approvals callback ID` there). Its note (or why not: a busy port,
        use the device-code login) is added to the answer's output; the answer stands either way."""
        status, out, err = self.host_answer(host, argv, timeout=timeout)
        if status != 0:
            return status, out, err
        _, said, why = self.call("approvals", "relay", str(ident), "--url", str(url), "--host", str(host),
                                       timeout=30)
        note = (said or why).strip()
        return status, "\n".join(part for part in (out.strip(), note) if part), err

    def require_options(self, host, command, options):
        """Before COMMAND (a tuple of words after sandbox-ai) with OPTIONS that newer sandbox-ai versions brought goes
        to another HOST: HostTooOld when that host's `COMMAND --help` does not list them all - said plainly (update
        the host) instead of its "unrecognized arguments". This machine's sandbox-ai is the app's own: no check.
        When the host's help cannot be read, nothing is said here (the command's own error will be)."""
        options = [o for o in options if o]
        if host == "local" or not options:
            return
        try:
            known = self.host_command_options(host, *command)
        except Exception as _exc:  # noqa: BLE001 - not answered: the command itself goes, and says what is wrong
            applog.swallowed("backend", "SandboxAI.require_options: not answered: the command itself goes, and …", _exc)
            return
        missing = [o for o in options if o not in known]
        if missing:
            # What was kept may be from before an update there (user report 2026-11-23: --toolchain refused on
            # coding-101 just updated): the host is asked once more before a start is refused.
            try:
                known = self.host_command_options(host, *command, fresh=True)
            except Exception as _exc:  # noqa: BLE001 - not answered now: the command itself goes, and says
                applog.swallowed("backend", "SandboxAI.require_options: asked again, not answered", _exc)
                return
            missing = [o for o in options if o not in known]
        if missing:
            raise HostTooOld(host, command, missing)

    def forget_host_options(self, name):
        """What host_command_options kept of host NAME (after its sandbox-ai changed: an update, an installation, an
        uninstall)."""
        for cache in (self.__dict__.get("_net_options") or {}, self.__dict__.get("_launch_options") or {}):
            for key in [key for key in cache if key and key[0] == name]:
                cache.pop(key, None)

    def too_old_text(self, host, result, command):
        """The words of too_old_error, else None."""
        found = self.too_old_error(host, result, command)
        return None if found is None else str(found)

    def too_old_error(self, host, result, command):
        """What to say when the sandbox-ai on HOST answered RESULT ((status, out, err) of `sandbox-ai COMMAND...` there)
        with its usage (`invalid choice`, `unrecognized arguments`, `the following arguments are required`) or its
        main's `unknown command` / `unknown option` (TOO_OLD_WORDS), as an exception to raise (HostTooOld, or a
        ValueError with the words below), else None (this machine, another failure, success). The update from here
        (HostTooOld with this machine's version) only when that host's kept version (hosts list; never asked here:
        pages call this on the window's thread) is older than this machine's or not known (class review R1-5); a host
        of the same or a newer version gets its refusal as it is - never a downgrade advised."""
        if host in (None, "local") or not isinstance(result, tuple) or len(result) != 3 or result[0] != 2:
            return None
        text = f"{result[2] or ''}\n{result[1] or ''}"
        if not TOO_OLD_WORDS.search(text):
            return None
        from .i18n import tr
        try:
            version = self.version()
        except Exception as _exc:  # noqa: BLE001 - not known here: said without it
            applog.swallowed("backend", "SandboxAI.too_old_text: this machine's version is not known", _exc)
            version = "?"
        words = command.split() if isinstance(command, str) else command
        hosts = self.module("hosts")
        try:
            there, there_key = hosts.known_version(host)
            here_key = hosts.version_key(version)
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai, a damaged status file: not known
            applog.swallowed("backend", "SandboxAI.too_old_text: the host's version is not known", _exc)
            there, there_key, here_key = None, None, None
        if not (there_key and here_key) or there_key < here_key:
            return HostTooOld(host, tuple(words), [], needs=version)
        said = next((line.strip() for line in reversed(text.splitlines()) if TOO_OLD_WORDS.search(line)), "")
        said = printable(said.split("error:", 1)[-1].strip())[:300]
        if there_key and here_key and there_key > here_key:
            return ValueError(tr("The sandbox-ai on {host} ({there}) is newer than this machine's ({here}) and refused "
                                 "`sandbox-ai {command}`: {error}. Update this machine.", host=printable(host),
                                 there=printable(there), here=printable(version), command=" ".join(words),
                                 error=said))
        return ValueError(tr("The sandbox-ai on {host} ({there}) refused `sandbox-ai {command}`: {error}",
                             host=printable(host), there=printable(there), command=" ".join(words), error=said))

    def remote_hosts(self):
        """The names of the hosts of `sandbox-ai hosts` other than this machine ([] without hosts)."""
        if not self.hosts_supported():
            return []
        return [e["name"] for e in self.host_entries() if e.get("kind") != "local" and e.get("name") != "local"]

    def host_questions(self, name, timeout=REMOTE_QUESTION_WAIT, watch=False, wait=False):
        """The questions of the sandboxes on host NAME in every state (`sandbox-ai approvals list --state all --json`
        there, over SSH; an older sandbox-ai there, which knows no --state: its open ones) as [RemoteQuestion]; what
        does not look like a question of sandbox-ai is left out. ValueError: no answer. Their time left counts from
        when the read STARTED: that host said "seconds_left" somewhere during the SSH round trip, so a slow read never
        shows more time than there is.

        WATCH: `approvals watch` there instead (one SSH command that answers at once with the listing and a stamp);
        WAIT (with WATCH, after a read that gave a stamp): it waits there for a change of the questions, at most
        WATCH_SECONDS - one command per change or per WATCH_SECONDS instead of one every few seconds. A host whose
        sandbox-ai does not know `watch` is read as before (watching(HOST) says which)."""
        if watch and name not in getattr(self, "_watch_unknown", set()):
            try:
                return self.watched_questions(name, timeout, wait)
            except ValueError as exc:
                self._watch_stamps.pop(name, None)  # (the next read starts at once, without a stamp)
                if not re.search(r"invalid choice|unrecognized arguments", str(exc)):
                    raise
                self._watch_unknown = {*getattr(self, "_watch_unknown", set()), name}
        started = time.time()
        if name in getattr(self, "_states_unknown", set()):
            data = self.host_json(name, "approvals", "list", "--json", timeout=timeout)
        else:
            try:
                data = self.host_json(name, "approvals", "list", "--state", "all", "--json", timeout=timeout)
            except ValueError as exc:
                if not re.search(r"unrecognized arguments|invalid choice", str(exc)):
                    raise
                self._states_unknown = {*getattr(self, "_states_unknown", set()), name}
                data = self.host_json(name, "approvals", "list", "--json", timeout=timeout)
        if not isinstance(data, list):
            raise ValueError(f"{name}: not a list of questions")
        return remote_questions(name, data, self.question_id, read_at=started)

    @property
    def _watch_stamps(self):
        stamps = self.__dict__.get("_watch_stamps_kept")
        if stamps is None:
            stamps = self.__dict__["_watch_stamps_kept"] = {}
        return stamps

    def questions_watched(self, name):
        """True while the last read of host NAME was an `approvals watch` that gave a stamp: its next read can wait
        there for a change (host_questions(watch=True, wait=True)). (Named so: `watching` is the command runner's
        context manager above - 0.2.68 named this one so too and took that one away: every command window failed.)"""
        return name in self._watch_stamps

    def watched_questions(self, name, timeout, wait):
        """[RemoteQuestion] of `sandbox-ai approvals watch --json [--since STAMP --timeout WATCH_SECONDS]` on host NAME;
        the stamp is kept for the next read. ValueError: not answered, or no `watch` there (the text of the refusal)."""
        stamp = self._watch_stamps.get(name) if wait else None
        argv = ["approvals", "watch", "--json"]
        if stamp:
            argv += ["--since", stamp, "--timeout", str(WATCH_SECONDS)]
            timeout = max(timeout, WATCH_SECONDS + REMOTE_QUESTION_WAIT)
        started = time.time()
        data = self.host_json(name, *argv, timeout=timeout)
        ended = time.time()
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list) \
                or not isinstance(data.get("stamp"), str) or not 0 < len(data["stamp"]) <= 64 \
                or not re.fullmatch(r"[0-9a-zA-Z]+", data["stamp"]):
            raise ValueError(f"{name}: not a list of questions")
        self._watch_stamps[name] = data["stamp"]
        # The host listed at the END of its wait: the time left counts from about then (a plain read: from its start).
        return remote_questions(name, data["entries"], self.question_id,
                                read_at=ended - min(1.0, ended - started) if stamp else started)

    def limits_shown(self, run, host="local"):
        """{"memory", "memory_high", "cpus", "pids", "swap", "swap_used", "keep", "kept"} (None: no limit, or not known;
        swap 0: no swap allowed) of the running sandbox RUN on HOST, from `sandbox-ai limits RUN --show --json`; numbers only are
        taken (a sandbox-ai before 0.2.91 says no swap: None). ValueError: not answered."""
        if not valid_run(run):
            raise ValueError("invalid run")
        data = self.host_json(host, "limits", run, "--show", "--json", timeout=60)
        if not isinstance(data, dict):
            raise ValueError("not a list of limits")
        found = {}
        for key, kind in (("memory", int), ("memory_high", int), ("cpus", (int, float)), ("pids", int)):
            value = data.get(key)
            found[key] = value if isinstance(value, kind) and not isinstance(value, bool) and value > 0 else None
        for key in ("swap", "swap_used"):  # (0 is a value here: no swap allowed, none used)
            value = data.get(key)
            found[key] = value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
        # (0.2.92: "keep" - a kept start, whose later starts --keep can give the new limits -, "kept": its saved ones;
        # a sandbox-ai before has neither: None, nothing offered to keep)
        found["keep"] = data["keep"] if isinstance(data.get("keep"), bool) else None
        kept = data.get("kept") if isinstance(data.get("kept"), dict) else {}
        found["kept"] = {key: value for key, value in kept.items() if key in ("memory", "swap", "cpus", "pids")
                         and isinstance(value, str) and re.fullmatch(r"none|[0-9]+(\.[0-9]+)?[kmgtKMGT]?", value)}
        return found

    def review_home(self, name, host="local"):
        """What changed in the start files of the HOME of the kept start NAME on HOST since its last start (`sandbox-ai
        resume NAME --review-home --json`): {"name", "state", "pending", "review": None or {"since", "changes":
        [{"path", "change", ...}], "complete"}}. ValueError: not reviewed (the text of sandbox-ai)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "resume", name, "--review-home", "--json", timeout=120)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return data

    def restore_home(self, name, host="local", paths=()):
        """Put back, in the HOME of the stopped kept start NAME on HOST, the recorded text of its changed start files
        (`sandbox-ai resume NAME --restore-home --yes --json`, PATHS: only these): {"restored": [paths], "skipped":
        [{"path", "reason"}]}. ValueError: nothing put back (the text of sandbox-ai)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        if not all(isinstance(path, str) and path and not path.startswith("-") and "\n" not in path for path in paths):
            raise ValueError("invalid path")
        status, out, err = self.host_run(host, "resume", name, "--restore-home", "--yes", "--json",
                                         *[token for path in paths for token in ("--path", path)], timeout=120)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return data

    def rules_check(self, paths, host="local"):
        """`sandbox-ai rules check FILE... --json` on this machine: {"ok", "rulesets": [{"name", "path", "ok",
        "error"?, "counts"?, "summary"?}]} (a broken file is in the answer, not an error). HOST: the files of that
        host, checked by its sandbox-ai (their paths as that host names them: absolute, or ~/...)."""
        # Absolute: a file name is never read as an option; builtin:NAME is one of sandbox-ai's own rulesets.
        if host not in (None, "", "local"):
            files = [str(path) for path in paths]
            bad = [path for path in files if not re.fullmatch(r"builtin:[a-z0-9-]{1,64}|(/|~/)[^\0\n]{1,4000}", path)]
            if bad:
                raise ValueError(f"not an absolute path on {host}: {bad[0]}")
            status, out, err = self.host_run(host, "rules", "check", "--json", *files, timeout=90)
        else:
            files = [str(path) if re.fullmatch(r"builtin:[a-z0-9-]{1,64}", str(path))
                     else os.path.abspath(os.path.expanduser(str(path))) for path in paths]
            status, out, err = self.call("rules", "check", "--json", *files, timeout=60)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("rulesets"), list):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return data

    def rules_show(self, agent, argv, project=None, host="local"):
        """The rulesets a start of AGENT with the launcher options ARGV (in PROJECT, else the app's folder) would
        have (`sandbox-ai rules show --json`): {"agent", "project_config", "rulesets": [{"name", "from", ...}]}.
        HOST: asked of that host's sandbox-ai (ARGV's paths as that host names them)."""
        if agent not in AGENTS:
            raise ValueError("invalid agent")
        if host not in (None, "", "local"):
            if any("\n" in str(word) or "\0" in str(word) for word in argv):
                raise ValueError("invalid option")
            status, out, err = self.host_run(host, "rules", "show", "--agent", agent, "--json", "--",
                                             *[str(word) for word in argv], timeout=90)
        else:
            status, out, err = self.call("rules", "show", "--agent", agent, "--json",
                                         *(["--project", str(project)] if project else []), "--",
                                         *self.as_given(argv), timeout=60)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("rulesets"), list):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return data

    def rules_reload(self, name, host="local"):
        """The running start NAME on HOST reads its HTTP rules anew (`sandbox-ai rules reload NAME --json`): {"rules":
        [{"name", "http", "kept"}], "reloaded", "not_reloaded"}. ValueError: refused (the text of sandbox-ai)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        status, out, err = self.host_run(host, "rules", "reload", name, "--json", timeout=90)
        try:
            data = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return data

    def host_json(self, name, *args, timeout=120, too_old=False, strict=False):
        """The JSON `sandbox-ai ARGS` prints on host NAME; ValueError with what it said. TOO_OLD: a host's answer that
        it does not know the command or an option yet is HostTooOld (too_old_error: the update from here is offered
        where it is shown), never its raw usage line. STRICT: an exit status but 0 is a failure with its words
        although it printed JSON (gc on a full disk: its JSON, exit 1, the error on stderr - never "Removed")."""
        status, out, err = self.host_run(name, *args, timeout=timeout)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            found = self.too_old_error(name, (status, out, err), args[:2]) if too_old else None
            if found is not None:
                raise found from None
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}") from None
        if status and own_refusal(data):  # (its refusal as JSON, exit 1 - `images --json` without Podman: never the answer)
            raise ValueError(printable_text(data["error"]).strip()[-500:])
        if status and strict:
            raise ValueError(failure_words(err or "") or f"exit status {status}")
        return data

    def host_receive_rules(self, name, rules):
        """The ruleset RULES (a dict: a board's project ruleset) copied to host NAME over its SSH connection
        (`sandbox-ai rules receive --json` there, the ruleset on standard input): the path of the file it is kept in
        there, for that host's --rules. A board start passes --no-config, so the project file there is not read; before, such a
        board was refused for another host (user report 2026-11-29). ValueError with the reason (an older sandbox-ai
        there: the update to do)."""
        text = json.dumps(rules, indent=2, sort_keys=True) + "\n"
        status, out, err = self.host_run(name, "rules", "receive", "--json", timeout=60, input=text)
        try:
            path = json.loads(out).get("path") if status == 0 else None
        except (ValueError, RecursionError, AttributeError):
            path = None
        if isinstance(path, str) and path.startswith("/"):
            return path
        said = (err or out or "").strip()
        if "invalid choice: 'receive'" in said or "argument command: invalid choice" in said:
            from .i18n import tr  # (no Qt)
            raise ValueError(too_old(tr("the sandbox-ai on {host} is too old to take the project's ruleset (0.2.53)",
                                        host=printable(name)), name))
        raise ValueError(said[-500:] or f"exit status {status}")

    def host_terminal(self, name, *args, env=None):
        """argv of `sandbox-ai ARGS` on host NAME in a terminal (ssh -tt for another host); ENV: variables the command
        there gets (hosts.REMOTE_ENV: the start's app tab; the tab asks before a copy: the host passes that on)."""
        no_empty_command(args)
        hosts, asking = self.module("hosts"), getattr(self.module("hosts"), "asking_terminal_env", None)
        env = {**asking(host=name), **(env or {})} if callable(asking) else env
        return list(hosts.argv(name, list(args), tty=True, **({"env": env} if env else {})))

    def host_commands_terminal(self, name, commands):
        """argv of COMMANDS ([[word, ...]], run one after the other while each succeeds) on host NAME in a terminal:
        what a fix needs that only its human can run - sudo asks for the password there (a package, catatonit, sshfs,
        modprobe tun, the IDs of the user, a udev rule), podman machine start, brew install (hosts.PATH_HEAD: found
        on a Mac whose SSH commands get no Homebrew PATH). This machine: /bin/sh -c; another host:
        ssh -tt with its own settings, the script neutral to its login shell (hosts.neutral_command). The commands come
        from that host's own answer (its doctor, its fix plan) and run there only; ValueError for anything that is not
        a short list of plain words."""
        if not isinstance(commands, (list, tuple)) or not commands or len(commands) > 8:
            raise ValueError("no commands to run")
        for command in commands:
            if not isinstance(command, (list, tuple)) or not command or len(command) > 64 or any(
                    not isinstance(word, str) or not word or len(word) > 1000 or re.search(r"[\0\n\r]", word)
                    for word in command):
                raise ValueError("not a command of plain words")
        script = " && ".join(shlex.join(command) for command in commands)
        hosts = self.module("hosts")
        if name in (None, "", "local"):
            # (the usual tool folders first, as on a host: an app started by the desktop has no login shell's PATH)
            return ["/bin/sh", "-c", str(getattr(hosts, "PATH_HEAD", "")) + script]
        entry = hosts.load().get(name)
        if entry is None:
            raise ValueError(f"no host {printable(name)}")
        line = hosts.neutral_command(script) if callable(getattr(hosts, "neutral_command", None)) else \
            f"/bin/sh -c {shlex.quote(script)}"
        return [*hosts.ssh_base(entry, tty=True), line]

    def host_update_supported(self):
        return hasattr(self.module("hosts"), "update")

    def host_statuses(self, refresh=False, cached=True):
        """{name: {"version", "kind", "available", "update", "error", ...} or None} of the hosts' sandbox-ai, as
        `sandbox-ai hosts list` keeps it (CACHED: no SSH at all; else asked when older than 10 minutes, REFRESH:
        now)."""
        hosts = self.module("hosts")
        names = sorted(hosts.load())
        return hosts.statuses(names, refresh=refresh, cached=cached and not refresh) if names else {}

    def host_update_from_here_supported(self):
        """Whether this sandbox-ai updates a host with its own copy (hosts update --from-here, 0.1.78)."""
        update = getattr(self.module("hosts"), "update", None)
        try:
            return update is not None and "from_here" in inspect.signature(update).parameters
        except (TypeError, ValueError):
            return False

    def host_update(self, name, sudo=None, from_here=False, installation=None, allow_downgrade=False):
        """The result of `sandbox-ai hosts update NAME --json` ({"before", "after", "changed", "error",
        "needs_sudo", "needs_password", "notes", "fixed", "installation", "fix"}); SUDO None: the host's own setting.
        FROM_HERE: with this machine's copy, as the same kind of installation (--from-here), instead of the host's
        signed update. INSTALLATION: "user" or "system" (--installation; None: the one the host's commands run).
        ALLOW_DOWNGRADE: a release older than the installed one is taken too (--allow-downgrade, once the human chose
        it after "fix": "downgrade"). Its status is read again by hosts update itself; what was kept of its commands'
        options is dropped."""
        if from_here and name == "local":
            raise ValueError("this machine updates with: sandbox-ai update")
        if from_here and allow_downgrade:
            raise ValueError("--from-here installs this machine's version; --allow-downgrade is for the signed release")
        if installation not in (None, "user", "system"):
            raise ValueError("the installation is user or system")
        args = ["hosts", "update", name, "--json", *(["--sudo"] if sudo else ["--no-sudo"] if sudo is False else []),
                *(["--from-here"] if from_here else []), *(["--installation", installation] if installation else []),
                *(["--allow-downgrade"] if allow_downgrade else [])]
        hosts = self.module("hosts")
        timeout = max(hosts.UPDATE_TIMEOUT, getattr(hosts, "INSTALL_TIMEOUT", 0) if from_here else 0) + 60
        try:
            status, out, err = self.call(*args, timeout=timeout)
        finally:
            self.forget_host_options(name)
        try:
            return json.loads(out)[0]
        except (ValueError, IndexError, KeyError, TypeError, RecursionError):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}") from None

    def host_uninstall_supported(self):
        """Whether this sandbox-ai removes sandbox-ai on a host (hosts uninstall, 0.1.237)."""
        return hasattr(self.module("hosts"), "uninstall")

    def host_uninstall_args(self, name, installation=None, purge=False, secrets=False, mcp_data=False,
                            stop_running=False, remove=False, dry_run=False):
        """The words after `sandbox-ai` of `hosts uninstall NAME ... --json`, every value checked."""
        if not (isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name)) or name == "local":
            raise ValueError("not a host of the list (this machine: sandbox-ai uninstall in a terminal here)")
        if installation not in (None, "user", "system"):
            raise ValueError("the installation is user or system")
        if (secrets or mcp_data) and not purge:
            raise ValueError("--secrets and --mcp-data go with --purge")
        return ["hosts", "uninstall", name, "--json", *(["--installation", installation] if installation else []),
                *(["--purge"] if purge else []), *(["--secrets"] if secrets else []),
                *(["--mcp-data"] if mcp_data else []), *(["--stop-running"] if stop_running else []),
                *(["--remove-from-list"] if remove else []), "--dry-run" if dry_run else "--yes"]

    def host_uninstall_plan(self, name, installation=None, purge=False, secrets=False, mcp_data=False):
        """What `sandbox-ai uninstall` would remove on host NAME (its own table, --dry-run there): the result of
        hosts uninstall --dry-run --json ({"plan", "installation", "sudo", "error"})."""
        status, out, err = self.call(*self.host_uninstall_args(name, installation, purge, secrets, mcp_data,
                                                               dry_run=True), timeout=240)
        try:
            return json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}") from None

    def host_uninstall(self, name, installation=None, purge=False, secrets=False, mcp_data=False, stop_running=False,
                       remove=False):
        """`sandbox-ai hosts uninstall NAME --yes --json ...`: {"removed", "remaining", "sudo", "error",
        "needs_password", "removed_from_list", "output", "notes"}."""
        args = self.host_uninstall_args(name, installation, purge, secrets, mcp_data, stop_running, remove)
        try:
            status, out, err = self.call(*args, timeout=self.module("hosts").UPDATE_TIMEOUT + 60)
        finally:
            self.forget_host_options(name)
        try:
            return json.loads(out)
        except (ValueError, RecursionError):
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}") from None

    def host_uninstall_terminal(self, name, installation=None, purge=False, secrets=False, mcp_data=False,
                                stop_running=False):
        """argv of host NAME's uninstall in a terminal tab, where sudo may ask for its password."""
        return list(self.module("hosts").uninstall_terminal(name, installation, purge, secrets, mcp_data,
                                                            stop_running))

    def host_install_supported(self):
        return hasattr(self.module("hosts"), "install")

    def host_install_args(self, name, mode=None, prefix=None, sudo=None, source="here", version=None):
        """The words after `sandbox-ai` of `hosts install NAME ...`, every value checked: MODE "user" (for the SSH
        user), "system" (for every user under PREFIX; as root, or with sudo) or None (system when the SSH user is
        root); SUDO True/False/None (sandbox-ai decides); SOURCE "here" (this machine's copy) or "download" (the
        signed release, VERSION or the newest). ValueError says what is wrong."""
        if not (isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name)) or name == "local":
            raise ValueError("not a host of the list")
        if mode not in (None, "user", "system"):
            raise ValueError("an installation is for the user or for the system")
        if prefix and (mode != "system" or not valid_directory(prefix)):
            raise ValueError("a prefix is an absolute folder, for a system installation")
        if source not in ("here", "download"):
            raise ValueError("the source is this machine's copy or the signed release")
        if version and (source != "download" or not re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,6}", version)):
            raise ValueError("a version is X.Y.Z, for a download of the signed release")
        args = ["hosts", "install", name]
        args += {"user": ["--user"], "system": ["--system"], None: []}[mode]
        args += [f"--prefix={prefix}"] if prefix else []
        args += ["--sudo"] if sudo is True else ["--no-sudo"] if sudo is False else []
        args += ["--download"] + ([f"--version={version}"] if version else []) if source == "download" else \
            ["--from-here"]
        return args

    def host_install(self, name, mode=None, prefix=None, sudo=None, source="here", version=None):
        """`sandbox-ai hosts install ... --json` on this machine (up to its INSTALL_TIMEOUT): {"name", "before",
        "after", "changed", "mode", "prefix", "sudo", "root", "source", "error", "needs_password", "output",
        "notes"}. ValueError: no such answer."""
        args = self.host_install_args(name, mode, prefix, sudo, source, version)
        timeout = getattr(self.module("hosts"), "INSTALL_TIMEOUT", 900) + 60
        try:
            status, out, err = self.call(*args, "--json", timeout=timeout)
        finally:
            self.forget_host_options(name)  # (another sandbox-ai there now: its commands' options asked anew)
        try:
            result = json.loads(out)
        except (ValueError, RecursionError):
            result = None
        if not isinstance(result, dict):  # refused before it began (an option this sandbox-ai lacks, no such host)
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return result

    def host_install_terminal(self, name, mode=None, prefix=None, sudo=None, source="here", version=None):
        """argv of the same installation in a terminal tab, where sudo on the host may ask for its password."""
        return self.command(*self.host_install_args(name, mode, prefix, sudo, source, version))

    def host_update_terminal(self, name, installation=None, allow_downgrade=False):
        """argv of host NAME's update in a terminal tab, where sudo may ask for its password (INSTALLATION,
        ALLOW_DOWNGRADE: as host_update's)."""
        extra = {"allow_downgrade": True} if allow_downgrade else {}
        if installation is None:
            return list(self.module("hosts").update_terminal(name, **extra))
        return list(self.module("hosts").update_terminal(name, installation_=installation, **extra))

    def checked(self, *args, timeout=120):
        status, out, err = self.call(*args, timeout=timeout)
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return out

    # -- sandbox-ai's own defaults (~/.config/sandbox-ai/defaults.json): what every start uses --

    def telemetry_levels(self):
        """--telemetry's levels in this sandbox-ai, or () when it is older and has no such option."""
        launcher = self.launcher
        if "telemetry" not in getattr(launcher, "DEFAULTS_KEYS", ()):
            return ()
        return tuple(getattr(launcher, "TELEMETRY_LEVELS", ()))

    def sandbox_defaults_file(self):
        return Path(self.launcher.defaults_file())

    # -- extra preset directories (sandbox-ai presets dirs) --

    def has_preset_dirs(self):
        """This sandbox-ai reads presets from extra directories (defaults.json's preset_dirs)."""
        try:
            return "def dirs_main" in self.source_text("presets.py")
        except OSError:
            return False

    def preset_dirs(self):
        """`sandbox-ai presets dirs list --json`: {"dirs": [{path, state, why, presets}], "yours", "builtin", ...}."""
        status, out, err = self.call("presets", "dirs", "list", "--json", timeout=60)
        if status != 0:
            raise ValueError((err or out).strip() or f"sandbox-ai presets dirs list: exit status {status}")
        document = json.loads(out)
        if not isinstance(document, dict) or not isinstance(document.get("dirs"), list):
            raise ValueError("sandbox-ai presets dirs list --json: not a list of directories")
        return document

    def preset_dir_command(self, action, path, writable=False):
        """`sandbox-ai presets dirs add|remove -- PATH`: its checks apply (an absolute directory, never one where
        sandboxes write - WRITABLE: add it all the same, --writable, only after the human's yes to that)."""
        if action not in ("add", "remove") or not isinstance(path, str) or not os.path.isabs(path) or "\0" in path:
            return 2, "", "invalid action or path"
        return self.call("presets", "dirs", action, *(["--writable"] if writable and action == "add" else []), "--",
                         path, timeout=60)

    def sandbox_defaults(self):
        """(document, problem): sandbox-ai's defaults file ({} without it); a broken file is a problem, never
        rewritten by the app."""
        path = self.sandbox_defaults_file()
        try:
            document = json.loads(path.read_text())
        except FileNotFoundError:
            return {}, None
        except (OSError, UnicodeDecodeError, ValueError, RecursionError) as exc:
            return {}, f"{path}: {error_words(exc, named=False)}"
        if not isinstance(document, dict) or document.get("version") != 1:
            return {}, f"{path}: expected an object with \"version\": 1"
        return document, None

    def desktop_notification_levels(self):
        """What the launchers may show on the desktop ("desktop_notifications" in sandbox-ai's defaults): all, alarms,
        none - () for a sandbox-ai without that default (it shows them all)."""
        try:
            return tuple(getattr(self.launcher, "DESKTOP_NOTIFICATIONS", ()))
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.desktop_notification_levels failed (went on without it)", _exc)
            return ()

    def fix_questions_known(self):
        """This sandbox-ai has the fix plan (fixes.py: what a start lacks, offered) and its default fix_questions."""
        try:
            return "fix_questions" in getattr(self.launcher, "DEFAULTS_KEYS", ())
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("backend", "SandboxAI.fix_questions_known failed (went on without it)", _exc)
            return False

    def fix_questions(self):
        """How what a start lacks is asked about: "all" (one question for everything, the default) or "each" (one per
        fix) - sandbox-ai's default fix_questions, which the command line reads too."""
        try:
            value = self.sandbox_defaults()[0].get("fix_questions")
        except Exception as _exc:  # noqa: BLE001 - not read: the default
            applog.swallowed("backend", "SandboxAI.fix_questions: the defaults were not read (all)", _exc)
            value = None
        return value if value in ("all", "each") else "all"

    def host_fix_plan(self, host, agent, argv, timeout=150):
        """What the start `AGENT ARGV` lacks on HOST and what would fix each, as that host's sandbox-ai says it
        (`AGENT ARGV --fix-plan`: fixes.plan_json): {"fixes": [...], "questions", "mode"}, every text printable and
        every command one of sandbox-ai's own (checked_fix_plan). ValueError when the host does not answer one (an
        older sandbox-ai: its start says what is missing itself)."""
        if host != "local":
            self.host_version_known(host)  # (a worker) its own version tells --workspaces-as-given, as for its dry run
        status, out, err = self.host_run(host, agent, *self.host_as_given(host, agent, argv), "--fix-plan",
                                         timeout=timeout)
        if status == 2 and host != "local" and re.search(r"unrecognized arguments|invalid choice", err or ""):
            # An older sandbox-ai there, which does not know --fix-plan or an option of the start: HostTooOld - the
            # prerequisites' question offers its update (sandbox-ai hosts update HOST, run on this machine).
            named = re.search(r"unrecognized arguments: ([^\n]+)", err or "")
            raise HostTooOld(host, (str(agent),), named[1].split()[:8] if named else ["--fix-plan"])
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return checked_fix_plan(out)

    def resume_fix_plan(self, host, name, words=None, timeout=150):
        """What a resume of the stopped kept start NAME on HOST lacks, as that host's sandbox-ai says it (`sandbox-ai
        resume NAME --fix-plan`, 0.2.87; WORDS: the resume's own, resume_args - its options taken, nothing saved): as
        host_fix_plan. HostTooOld for an older sandbox-ai there (its resume asks nothing then: the start says what is
        missing itself); ValueError for a refusal no fix lifts (its text)."""
        if not valid_run(name):
            raise ValueError("invalid start")
        words = list(words) if words else ["resume", name]
        if words[:1] != ["resume"] or name not in words:
            raise ValueError("not a resume of that start")
        status, out, err = self.host_run(host, *words, "--fix-plan", timeout=timeout)
        if status == 2 and re.search(r"unrecognized arguments|invalid choice", err or ""):
            raise HostTooOld(host, ("resume",), ["--fix-plan"])
        if status != 0:
            raise ValueError((err or out).strip()[-500:] or f"exit status {status}")
        return checked_fix_plan(out)

    def save_sandbox_default(self, key, value):
        """Set KEY of sandbox-ai's defaults file to VALUE (None: remove it, sandbox-ai's own default applies);
        the other keys stay. Only keys and values this sandbox-ai accepts: a file it refused would stop every
        start."""
        if key == "safeguard_mute":
            if not self.has_safeguards():
                raise ValueError(local_too_old("safeguard records"))
            if value is not None:
                value = self.module("safeguards").check_mute(value)
        elif key == "desktop_notifications":
            if value is not None and value not in self.desktop_notification_levels():
                raise ValueError(f"this sandbox-ai has no default {key} = {value!r}")
        elif key == "redact_activity":
            # Settings > Privacy: Redact the activity records (a start reads it: runtime.record_text)
            if "redact_activity" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default redact_activity"))
            if value is not None and value is not True:
                raise ValueError("redact_activity is true, or unset (the records keep what the agent sent: the default)")
        elif key in ("response_body_limit", "response_media", "tls_debug"):
            # Settings > Privacy: what the connection log keeps of each answer (the Connections page's Response pane)
            if key not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old(f"default {key}"))
            low, high = getattr(getattr(self.launcher, "RUNTIME", None), "RESPONSE_LIMIT_RANGE", (1, 65536))
            if key == "response_body_limit" and value is not None and (
                    not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high):
                raise ValueError(f"response_body_limit is a number of KiB, {low} to {high}, or unset (512: the default)")
            if key != "response_body_limit" and value is not None and value is not True:
                raise ValueError(f"{key} is true, or unset (false: the default)")
        elif key == "mcp_egress_default":
            # Settings > Privacy: where an MCP server of the network egress-all may go (mcp_egress.settings reads it)
            if "mcp_egress_default" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default mcp_egress_default"))
            if value is not None and value not in MCP_EGRESS_DEFAULTS[1:]:
                raise ValueError("mcp_egress_default is internet, or unset (session: what its session may reach, the default)")
        elif key == "mcp_tls_check":
            # Settings > Privacy: the TLS name check of an MCP server's connections (off: the default)
            if "mcp_tls_check" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default mcp_tls_check"))
            if value is not None and value is not True:
                raise ValueError("mcp_tls_check is true, or unset (off: the default)")
        elif key == "hide_secrets":
            # Settings > Privacy: Hide logins and keys in file views (session_inspect.py reads it)
            if "hide_secrets" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default hide_secrets"))
            if value is not None and value is not True:
                raise ValueError("hide_secrets is true, or unset (listed and marked: the default)")
        elif key.startswith("storage_"):
            # Settings > Storage: the storage check and its rules (storage.py checks each value)
            if key not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("storage check"))
            if value is not None:
                why = self.module("storage").check_value(key, value)
                if why:
                    raise ValueError(why)
        elif key == "prune_caches":
            # Settings > Storage: drop the download caches of a kept start when it ends (starts.prune_at_end)
            if "prune_caches" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default prune_caches"))
            if value is not None and value is not False:
                raise ValueError("prune_caches is false, or unset (the caches are dropped: the default)")
        elif key == "usage_limits":
            # Settings > Usage limits: the limits an account or key has left (limits.py checks the object)
            if "usage_limits" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default usage_limits"))
            if value is not None:
                value = self.module("limits").check_setting(value)
        elif key == "decide":
            # Settings > Privacy: the decisions of every start (untrusted-certs@HOST=allow ...): the launcher's own checks
            if "decide" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default decide"))
            if value is not None:
                value = dict(self.launcher.RUNTIME.decide_settings(value))
        elif key == "upstream_ca":
            # Settings > Privacy: the CA files of servers whose certificate the system does not trust ({HOST: FILE})
            if "upstream_ca" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default upstream_ca"))
            if value is not None:
                runtime = self.launcher.RUNTIME
                if not isinstance(value, dict) or len(value) > runtime.UPSTREAM_CA_ITEMS:
                    raise ValueError("upstream_ca is an object {HOST: FILE}")
                for host, path in value.items():
                    runtime.tls_host(host, "upstream_ca")
                    if not isinstance(path, str) or not os.path.isabs(os.path.expanduser(path)):
                        raise ValueError(f"upstream_ca {host}: the absolute path of the CA's PEM file")
                    runtime.read_upstream_ca(path)  # (it must read: a file that does not stops every start)
        elif key == "agent_intro":
            # Settings > New projects: Tell the agent what its sandbox has (intro.py; the default: true)
            if "agent_intro" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default agent_intro"))
            if value is not None and value is not False:
                raise ValueError("agent_intro is false, or unset (the agent is told: the default)")
        elif key == "keep_at_stop":
            # What a stop does with what the run got that its project file lacks (keep.py: ask, save, off).
            if not self.keep_at_stop_known():
                raise ValueError(local_too_old("default keep_at_stop"))
            if value is not None and value not in KEEP_AT_STOP:
                raise ValueError("keep_at_stop is ask, save or off")
        elif key == "fix_questions":
            # What a start lacks: one question for everything, or one per fix (fixes.QUESTIONS).
            if not self.fix_questions_known():
                raise ValueError(local_too_old("default fix_questions"))
            if value is not None and value not in ("all", "each"):
                raise ValueError("fix_questions is all or each")
        elif key == "privacy_writes":
            # Settings > Privacy: which writes the privacy check's warnings are asked about (agent_sandbox.PRIVACY_WRITES)
            if "privacy_writes" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default privacy_writes"))
            if value is not None and value not in ("every", "publish"):
                raise ValueError("privacy_writes is every or publish")
        elif key == "privacy_rules":
            # Settings > Privacy: the folder of your own privacy rules (privacy.py reads it; every file must read)
            if "privacy_rules" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default privacy_rules"))
            if value is not None:
                if not isinstance(value, str) or not os.path.isabs(os.path.expanduser(value)):
                    raise ValueError("privacy_rules is the absolute path of a folder")
                count, why = self.module("privacy").rules_dir_status(value)
                if why:
                    raise ValueError(why)
        elif key == "ask_timeout":
            # How long a request waits for its answer (agent_sandbox.ASK_TIMEOUT_RANGE): only with this sandbox-ai.
            if "ask_timeout" not in getattr(self.launcher, "DEFAULTS_KEYS", ()):
                raise ValueError(local_too_old("default ask_timeout"))
            low, high = getattr(self.launcher, "ASK_TIMEOUT_RANGE", (5, 3600))
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high):
                raise ValueError(f"ask_timeout is a number of seconds from {low} to {high}")
        elif key == "loop_guard":
            # The loop guard's layers for every LLM server (llm.check_loop: known layers, their types and ranges).
            module = self.module("llm")
            if not hasattr(module, "check_loop"):
                raise ValueError(local_too_old("loop guard layers"))
            if value is not None:
                value = dict(module.check_loop(value, "loop_guard"))
        elif key != "telemetry" or value is not None and (value not in self.telemetry_levels()
                                                           or value not in TELEMETRY_ORDER):  # never on
            raise ValueError(f"this sandbox-ai has no default {key} = {value!r}")
        document, problem = self.sandbox_defaults()
        if problem:
            raise ValueError(problem)
        document = {"version": 1, **document}
        if value is None:
            document.pop(key, None)
        else:
            document[key] = value
        write_private_json(self.sandbox_defaults_file(), document)

    def log_directories(self):
        """Directories that hold sandbox-ai logs: the default ones per project, newest first."""
        root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "logs"
        try:
            found = [p for p in root.iterdir() if p.is_dir()]
        except OSError:
            return []

        def changed(path):
            try:
                return path.stat().st_mtime
            except OSError:  # removed since it was listed
                return 0
        return sorted(found, key=changed, reverse=True)

    # -- profiles --

    def profiles_file(self):
        return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "app" / "profiles.json"

    def profiles(self):
        try:
            data = json.loads(self.profiles_file().read_text())
        except (OSError, ValueError, RecursionError):
            return {}
        return data if isinstance(data, dict) else {}

    def save_profile(self, name, agent, argv, agent_args=(), host=None):
        """HOST: the host of `sandbox-ai hosts` the profile starts on (None: this machine)."""
        profiles = json_for_change(self.profiles_file())
        profiles[name] = {"agent": agent, "options": list(argv), "agent_args": list(agent_args),
                          **({"host": host} if host and host != "local" else {})}
        write_private_json(self.profiles_file(), profiles)

    def delete_profile(self, name):
        profiles = json_for_change(self.profiles_file())
        if profiles.pop(name, None) is not None:
            write_private_json(self.profiles_file(), profiles)
            return True
        return False

    def project_document(self, agent, options, values, agent_args=()):
        """(.sandbox-ai.json document, main workspace) for the form's values: the first workspace is where
        the file lives, further ones are listed; options a project file may not set are left out, and so are values
        it may not hold (--llm-traffic all: PROJECT_REFUSED_VALUES) or that are gone (--telemetry on)."""
        forbidden = set(self.launcher.CONFIG_FORBIDDEN)
        workspaces = [w for value in values.get("--workspace", []) for w in str(value).split(",") if w.strip()]
        kept = {name: value for name, value in values.items()
                if name not in forbidden and not project_refused(name, value) and not retired(name, value)}
        document = {"version": 1, "agent": agent, "options": argv_from_values(options, kept)}
        if workspaces[1:]:
            document["workspaces"] = workspaces[1:]
        if agent_args:
            document["agent_args"] = list(agent_args)
        return document, (workspaces[0] if workspaces else None)

    def create_folders(self, paths, warnings=None):
        """Make each folder of PATHS (with the folders above it) that a start names as its workspace or project
        folder, checked as a start checks a workspace (the launcher's create_workspace: never a file or a link to
        elsewhere in its path). A risk a start would say (a system folder, XDG_RUNTIME_DIR, HOME, sandbox-ai's own
        tree or folders) is yours to take: the folder is made, and the launcher's warning goes into WARNINGS (a
        list) for the app to show. Returns the folders made or there; ValueError with the reason (never a bare
        errno) for the first one refused."""
        create = getattr(self.launcher, "create_workspace", None)
        if create is None:
            raise ValueError("this sandbox-ai cannot create a workspace for the app: create the folder first")
        said = warnings if warnings is not None else []
        made = []
        for path in paths:
            try:
                made.append(str(create(path, warn=said.append)))
            except TypeError:  # a launcher before 0.1.98 (it refuses such a folder itself)
                made.append(str(create(path)))
        return made

    def write_project(self, directory, document):
        """Write DIRECTORY/.sandbox-ai.json and trust exactly the bytes written.

        The workspace is the agent's to write: the file is created as a new file next to the target
        (O_EXCL | O_NOFOLLOW) and renamed over it, so a link the agent planted is never written through,
        and the digest recorded as trusted is that of the bytes the app wrote, not of whatever is there
        when it is read again (a file swapped in meanwhile stays untrusted and the launcher refuses it)."""
        launcher = self.launcher
        name = launcher.CONFIG_NAME
        data = (json.dumps(document, indent=2) + "\n").encode()
        if len(data) > launcher.CONFIG_LIMIT:
            raise ValueError("the configuration is too large")
        directory = os.path.realpath(os.fspath(directory))
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                info = None
            if info is not None and stat.S_ISLNK(info.st_mode):
                raise ValueError(f"{name} in {directory} is a symbolic link; it was not written (remove the link)")
            if info is not None and not stat.S_ISREG(info.st_mode):
                raise ValueError(f"{name} in {directory} is not a regular file; it was not written")
            if info is not None:
                keep_replaced_copy(read_at(fd, name, launcher.CONFIG_LIMIT), data)
            temporary = f".{name}.sandbox-ai-app-{os.getpid()}-{secrets.token_hex(8)}"
            out = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644,
                          dir_fd=fd)
            try:
                view = memoryview(data)
                while view:
                    view = view[os.write(out, view):]
                os.fsync(out)
            except BaseException:
                os.close(out)
                os.unlink(temporary, dir_fd=fd)
                raise
            os.close(out)
            os.replace(temporary, name, src_dir_fd=fd, dst_dir_fd=fd)
        finally:
            os.close(fd)
        path = Path(directory) / name
        try:
            launcher.trust_config(path, digest=hashlib.sha256(data).hexdigest())
        except (OSError, ValueError) as exc:  # (the file is there by now: "not written" would be wrong)
            raise WrittenNotTrusted(f"{path}: {error_words(exc, named=False)}") from exc
        keep_trusted_copy(data)  # what the next change is shown against
        return path

    def trusted_baseline(self, directory):
        """(state, bytes) of the version of DIRECTORY/.sandbox-ai.json trusted last: ("kept", its bytes) from the
        app's copies (or the file itself while it is still exactly the trusted one), ("unknown", None) when another
        version is trusted but the app never saw it, ("none", None) when nothing is trusted for that path. A change
        is shown against this, never against the file in the folder, which whoever can write the folder wrote."""
        launcher = self.launcher
        path = launcher.config_key(Path(directory) / launcher.CONFIG_NAME)
        known = launcher.trusted_configs(note=lambda _line: None).get(str(path))
        if not known:
            return "none", None
        data = trusted_copy(known)
        if data is None:
            try:
                current = launcher.read_config_bytes(path)
            except (OSError, ValueError):
                current = None
            if current is not None and hashlib.sha256(current).hexdigest() == known:
                keep_trusted_copy(current)
                data = current
        return ("kept", data) if data is not None else ("unknown", None)

    def review_project(self, directory):
        """ProjectReview of DIRECTORY/.sandbox-ai.json: read once with the launcher's own bounded reader
        (no links, no FIFOs or devices, at most CONFIG_LIMIT bytes), its digest compared with the trusted
        one, and what the launcher would refuse or what widens the sandbox listed. Nothing is applied here."""
        launcher = self.launcher
        path = launcher.config_key(Path(directory) / launcher.CONFIG_NAME)
        data = launcher.read_config_bytes(path)
        digest = hashlib.sha256(data).hexdigest()
        known = launcher.trusted_configs().get(str(path))
        review = ProjectReview(path, data, digest, trusted=known == digest, changed=bool(known) and known != digest)
        if review.trusted:
            keep_trusted_copy(data)  # the baseline a later change of the file is shown against
        try:
            document = json.loads(data.decode())
        except (ValueError, UnicodeDecodeError, RecursionError):
            review.problems.append("not valid JSON")
            return review
        if not isinstance(document, dict) or document.get("version") != 1:
            review.problems.append("not a version 1 project configuration")
            return review
        unknown = set(document) - set(launcher.CONFIG_KEYS)
        if unknown:
            review.problems.append("unknown keys: " + ", ".join(sorted(printable(k) for k in unknown)))
        for key in ("options", "agent_args", "workspaces"):
            values = document.get(key, [])
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                review.problems.append(f"{key} must be a list of strings")
                return review
        agent = document.get("agent")
        if agent not in self.agents:
            review.problems.append(f"unknown agent {printable(agent)}")
        review.document, review.agent = document, agent if agent in self.agents else None
        try:
            options = launcher.canonical_options(document.get("options", []))
        except (ValueError, SystemExit):
            options = list(document.get("options", []))
        review.options = options
        for value in options:
            if any(value == flag or value.startswith(flag + "=") for flag in launcher.CONFIG_FORBIDDEN):
                review.problems.append(f"option {printable(value)} is not allowed in a project configuration")
        relative = launcher.relative_paths(options) + [
            w for w in document.get("workspaces", []) if not os.path.isabs(os.path.expanduser(w))]
        if relative:
            review.problems.append("relative paths: " + ", ".join(printable(r) for r in relative))
        review.workspaces = list(document.get("workspaces", []))
        review.agent_args = list(document.get("agent_args", []))
        review.widening = [(name, printable(value or "")) for name, value in
                           weakening_options(launcher, document.get("options", []))]
        return review
