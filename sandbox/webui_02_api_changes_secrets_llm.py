# Part 2 of 5 of sandbox/webui.py: not a module. webui.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of webui.py.
# The web interface's heartbeat as a watcher of the questions (review 2026-12-21 r3 M1): kept fresh by the service for
# WEB_HOLD seconds after a page last asked for them, not only at each request - a page in a background tab is woken
# once a minute at most (Chrome's throttling), and the launcher's boxes came back for 45 s of every minute.
WEB_HOLD = 150  # seconds
WEB_WATCH = {"asked": None, "thread": None}
WEB_WATCH_LOCK = threading.Lock()


def keep_web_watching(now=None):
    """One refresh of the web's heartbeat while a page asked within WEB_HOLD seconds (NOW: time.monotonic()); False
    once none did (the heartbeat then goes stale)."""
    now = time.monotonic() if now is None else now
    asked = WEB_WATCH["asked"]
    if asked is None or now - asked > WEB_HOLD:
        return False
    with contextlib.suppress(OSError):  # a state directory that cannot be written: the launcher asks too
        module("approvals").heartbeat("web")
    return True


def web_watched():
    """A page asked for this machine's questions now: the heartbeat at once, and a thread that keeps it fresh."""
    with WEB_WATCH_LOCK:
        WEB_WATCH["asked"] = time.monotonic()
        keep_web_watching()
        thread = WEB_WATCH["thread"]
        if thread is None or not thread.is_alive():
            def keep():
                while keep_web_watching():
                    time.sleep(module("approvals").WATCHER_REFRESH)
            WEB_WATCH["thread"] = threading.Thread(target=keep, name="web-watching", daemon=True)
            WEB_WATCH["thread"].start()


class ApiChanges:
    """Api's actions that change a sandbox that runs (network, workspaces, devices, VPN, secrets, kits) and the LLM servers (Api inherits them: webui_04_api_starts_agents.py)."""

    @staticmethod
    def team_of(value):
        if not (isinstance(value, str) and TEAM_NAME.fullmatch(value)):
            raise Refused(400, "a team's name: 1-20 of a-z, 0-9, '_' and '-'")
        return value

    def team_from_session(self, params, body):
        """sandbox-ai team from-session START [--name TEAM] --json: the running start leads a new team (asked first:
        team-from-session)."""
        start = start_name(params["name"])
        name = self.team_of(body["name"]) if body.get("name") not in (None, "") else None
        confirmed(body, "team-from-session", start)
        return self.agents_json(params["host"], ["team", "from-session", *(["--name", name] if name else []),
                                                 "--json", "--", start], 900)

    def team_add_member(self, params, body):
        """sandbox-ai team add-member TEAM AGENT [--role TEXT] [--model|--llm|--mode VALUE] [--vpn PROFILE]
        [--dry-run] --no-login-question --json: {"agent", "role", "model", "llm", "mode", "vpn", "dry_run"}. Its dry
        run is a read; the add is asked first: team-member-add."""
        team, agent = self.team_of(params["team"]), self.agent_of(body)
        words = []
        role = body.get("role")
        if role not in (None, ""):
            if not isinstance(role, str) or not role.isprintable() or len(role) > 1000:
                raise Refused(400, "role is one line of text (at most 1000 characters)")
            words += ["--role", role.strip()]
        for key in ("model", "llm", "mode"):
            value = body.get(key)
            if value in (None, ""):
                continue
            if not (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@+,=-]{0,199}", value)):
                raise Refused(400, f"{key}: letters, digits and . _ : / @ + , = -")
            words += [f"--{key}", value]
        vpn = body.get("vpn")
        if vpn not in (None, ""):
            words += ["--vpn", vpn_name(vpn)]
        dry_run = body.get("dry_run", False)
        if not isinstance(dry_run, bool):
            raise Refused(400, "dry_run is true or false")
        if not dry_run:
            confirmed(body, "team-member-add", f"{agent} to team {team}")
        return self.agents_json(params["host"], ["team", "add-member", *words, *(["--dry-run"] if dry_run else []),
                                                 "--no-login-question", "--json", "--", team, agent], 900)

    def team_remove_member(self, params, body):
        """sandbox-ai team remove-member TEAM MEMBER [--delete-home] --json (asked first: team-member-remove)."""
        team, member = self.team_of(params["team"]), body.get("member")
        if member not in AGENTS:
            member = start_name(member) if isinstance(member, str) else self.agent_of(body, "member")
        delete_home = body.get("delete_home", False)
        if not isinstance(delete_home, bool):
            raise Refused(400, "delete_home is true or false")
        confirmed(body, "team-member-remove", f"{member} from team {team}")
        return self.agents_json(params["host"], ["team", "remove-member", *(["--delete-home"] if delete_home else []),
                                                 "--json", "--", team, member], 300)

    def plugins_status(self, params, body):
        """sandbox-ai plugins --status: what the kits declare and what is installed, as it says it."""
        return self.done(params["host"], ["plugins", "--status"], 120)

    def mcp_detach(self, params, body):
        """sandbox-ai mcp detach NAME START --json (or --helper AGENT START): the server out of a kept start's options,
        so that its later starts go without it; for a start that does not run now (stopped or paused: a paused one's
        relay stays until it ends). Asked first: mcp-detach."""
        start = start_name(params["name"])
        server, shown = self.live_server(body)
        confirmed(body, "mcp-detach", f"{shown} from {start}")
        return self.json_of(params["host"], ["mcp", "detach", *server, start, "--json"], timeout=120)

    # the network of a running sandbox (sandbox-ai net), and the presets to start from
    def net_show(self, params, body):
        return self.json_of(params["host"], ["net", "show", start_name(params["name"]), "--json"], 30)

    def blocked(self, params, body):
        """sandbox-ai approvals blocked NAME --json on its host: what the running start refused, newest first."""
        return self.json_of(params["host"], ["approvals", "blocked", start_name(params["name"]), "--json"], 60)

    def net_change(self, params, body):
        """sandbox-ai net allow|revoke NAME with what BODY names; each value is checked and passed as --flag=VALUE,
        so nothing in it is read as another option. A Git login names where its token is (a variable or a secret
        of that host), never the token."""
        op = body.get("op")
        if op not in ("allow", "revoke"):
            raise Refused(400, "op is allow or revoke")
        args = ["net", op, start_name(params["name"])]
        shared = {}
        for value in net_items(body, "allow_host"):
            if not (NET_HOST.fullmatch(value) or NET_WILDCARD.fullmatch(value)):
                raise Refused(400, f"not a host name or *.DOMAIN.TLD: {printable(value)}")
            risk = shared_risk(value) if op == "allow" and value.startswith("*.") else None
            if risk:  # below a shared service: only after its own confirmation, then as that confirmation
                shared[value.lower()] = risk
                args.append(f"--allow-shared-wildcard={value}")
            else:
                args.append(f"--allow-host={value}")
        if shared:  # asked by itself (its own key): the net-allow yes is not this one
            confirmed(body, "shared-wildcard", "; ".join(risk[0] for risk in shared.values()), code="shared-wildcard",
                      params={"wildcards": ", ".join(shared),
                              "suffix": ", ".join(sorted({risk[1] for risk in shared.values()}))})
        for value in net_items(body, "allow_tcp"):
            if not NET_TCP.fullmatch(value):
                raise Refused(400, f"IP:PORT or [IPv6]:PORT: {printable(value)}")
            args.append(f"--allow-tcp={value}")
        inspect = net_items(body, "no_inspect")  # take back --no-inspect HOST given during the run (revoke only)
        if inspect and op != "revoke":
            raise Refused(400, "no_inspect is for revoke: inspect HOST again")
        for value in inspect:
            if not (NET_HOST.fullmatch(value) or NET_WILDCARD.fullmatch(value)):
                raise Refused(400, f"not a host name or *.DOMAIN.TLD: {printable(value)}")
            args.append(f"--no-inspect={value.lower()}")
        # a CA of yours given during the run for a server, taken back by the server's name (revoke only: the CA
        # file of an allow is read on that host, never sent through here - dead-end R09: "on that host: sandbox-ai
        # net revoke")
        ca = net_items(body, "upstream_ca")
        if ca and op != "revoke":
            raise Refused(400, "upstream_ca is for revoke: a CA of yours is given on that host (net allow --upstream-ca)")
        for value in ca:
            if not NET_HOST.fullmatch(value):
                raise Refused(400, f"not a host name: {printable(value)}")
            args.append(f"--upstream-ca={value.lower()}")
        for value in net_items(body, "allow_udp"):  # (through the proxy's UDP relay, every datagram recorded)
            if not NET_UDP.fullmatch(value):
                raise Refused(400, f"IP:PORT, [IPv6]:PORT or IP:FIRST-LAST: {printable(value)}")
            args.append(f"--allow-udp={value}")
        ports = body.get("host_ports", [])
        if not isinstance(ports, list) or len(ports) > 16 or not all(
                isinstance(p, int) and not isinstance(p, bool) and 1 <= p <= 65535 for p in ports):
            raise Refused(400, "host_ports is a list of at most 16 ports")
        args += [f"--allow-host-port={port}" for port in ports]
        for value in net_items(body, "allow"):
            args.append(f"--allow={ip_value(value, 'allow', network=True)}")
        presets = strings(body.get("presets", []), "presets", len(NET_PRESETS))
        if not set(presets) <= set(NET_PRESETS):
            raise Refused(400, f"presets are {', '.join(NET_PRESETS)}")
        args += [f"--allow-{preset}" for preset in dict.fromkeys(presets)]
        if body.get("dns") is True:
            args.append("--dns")
        for value in net_items(body, "nameservers", 8):
            args.append(f"--nameserver={ip_value(value, 'a nameserver')}")
        login = body.get("git_login")
        if login is not None:
            if not (isinstance(login, dict) and login.get("kind") in ("env", "secret", "file")
                    and isinstance(login.get("url"), str) and NET_GIT_URL.fullmatch(login["url"])
                    and isinstance(login.get("ref"), str)
                    and (NET_REF.fullmatch(login["ref"]) if login["kind"] != "file" else login["ref"].startswith("/"))):
                raise Refused(400, "git_login is {url: http(s)://[USER@]HOST[:PORT], kind: env|secret|file, ref: NAME "
                                   "or, for a file, its absolute path on that host}")
            if login["kind"] == "file":
                clean_path(login["ref"], "the token file")
            args.append(f"--git-token-{login['kind']}={login['url']}={login['ref']}")
            if login.get("in_sandbox") is True and op == "allow":
                # A run whose proxy cannot log in (no proxy, --no-inspect, an older start): the login into the
                # sandbox's session directory instead, where the agent can read the token - only on the human's
                # word (the page asks, naming it), never by default.
                args.append("--git-token-in-sandbox")
        key = body.get("api_key")
        if key is not None and op == "revoke":
            # A key given during the run taken back by the variable it was given as (net revoke --api-key NAME: its
            # host and secret are not read, the page sends the row as it listed it).
            if not (isinstance(key, dict) and isinstance(key.get("name"), str) and NET_REF.fullmatch(key["name"])):
                raise Refused(400, "api_key is {name: the variable the key was given as}, for revoke")
            args.append(f"--api-key={key['name']}")
        elif key is not None:  # a secret of that host as an API key the run's proxy puts in for HOST (never the key)
            if not (isinstance(key, dict) and isinstance(key.get("host"), str)
                    and NET_HOST.fullmatch(key["host"]) and "." in key["host"]
                    and isinstance(key.get("name"), str) and NET_REF.fullmatch(key["name"])
                    and isinstance(key.get("secret"), str) and NET_REF.fullmatch(key["secret"])):
                raise Refused(400, "api_key is {host: a host name, name: the variable, secret: a secret of that "
                                   "host}, for allow ({name} alone for revoke)")
            args.append(f"--api-key={key['host']}={key['name']}={key['secret']}")
        if len(args) == 3:
            raise Refused(400, "nothing to change", code="nothing-to-change")
        if flag(body, "keep"):
            if op != "allow":
                raise Refused(400, "keep is for allow (net show --keep keeps what the run was given)")
            args.append("--keep")
        if op == "allow":
            confirmed(body, "net-allow", f"{' '.join(args[3:])} for {args[2]}")
        if "--keep" in args:  # and written into the project's .sandbox-ai.json for every later start of it
            confirmed(body, "net-keep", f"{' '.join(a for a in args[3:] if a != '--keep')} for {args[2]}")
        # (what a running sandbox cannot take while it runs - the restart that gives it, a pause - comes back as the
        # launcher's own refusal with its restart or resume, and the page offers that: dead-end round R06)
        found = self.live_answer(params["host"], args, 60)
        if found.get("ok") is not False:  # (net allow --json: {"ok": true, "output"} - its words, as without it)
            with contextlib.suppress(ValueError, RecursionError, AttributeError):
                said = json.loads(found.get("output") or "")
                if isinstance(said, dict) and said.get("ok") is True:
                    found = {**found, "output": printable(str(said.get("output") or ""))[-4000:]}
        return found

    def net_resume_writes(self, params, body):
        """sandbox-ai net resume-writes NAME: the pause of the run's writes lifted (asked first)."""
        name = start_name(params["name"])
        confirmed(body, "net-resume-writes", name)
        return self.done(params["host"], ["net", "resume-writes", name], 60)

    def net_peek(self, params, body):
        """sandbox-ai net peek NAME --part PART on|off: whose HTTPS and HTTP the run's proxy reads the name of before it
        asks (the agent's, ARTEX's). Nothing to confirm: either way nothing passes that is not asked about."""
        name = start_name(params["name"])
        if body.get("part") not in ("agent", "artex") or not isinstance(body.get("on"), bool):
            raise Refused(400, "part is agent or artex, on is true or false")
        return self.done(params["host"], ["net", "peek", name, "--part", body["part"], "on" if body["on"] else "off"],
                         60)

    def net_cut(self, params, body):
        """sandbox-ai net cut NAME MODE --json: the kill switch of a running start - remote, local, api or all cut it
        (at once, nothing to confirm: it only takes away), off lifts the cut (it gives back only what the run may
        reach). Dead-end round R15: the page had no kill switch, its Blocked list named `net cut RUN off` to type."""
        name = start_name(params["name"])
        mode = body.get("mode")
        if mode not in ("remote", "local", "api", "all", "off"):
            raise Refused(400, "mode is remote, local, api, all or off")
        return self.json_of(params["host"], ["net", "cut", name, mode, "--json"], 60)

    def net_untaint(self, params, body):
        """sandbox-ai net untaint NAME: the run's taint taken back (asked first)."""
        name = start_name(params["name"])
        confirmed(body, "net-untaint", name)
        return self.done(params["host"], ["net", "untaint", name], 60)

    # a running start's security mode (sandbox-ai mode NAME [MODE] on its host; sandbox/mode_cmd.py says what its
    # JSON holds). Stricter is applied at once; a laxer mode - found by the command's own dry run, a read - and a
    # restart need {"confirm": true}: the page asks first, naming what opens and what a restart ends.
    def mode_json(self, host, args, timeout):
        """The object `sandbox-ai mode ... --json` printed on HOST (a change it refused is one too: "refused" says
        why); a failure with its words otherwise - a sandbox-ai without the command: update it."""
        status, out, err = self.run(host, args, timeout)
        try:
            found = json.loads(out)
        except (ValueError, RecursionError):
            found = None
        if isinstance(found, dict) and not isinstance(found.get("error"), str):
            return found
        if "unknown command" in (err or "") and "mode" in (err or ""):
            # (its update offered right there - host-too-old - and the change sent again after it)
            raise too_old(host, module("hosts").known_version(host)[0],
                          "the security mode of a running sandbox (sandbox-ai mode)")
        raise self.failed(host, args, status, out, err)

    def mode_show(self, params, body):
        """sandbox-ai mode NAME --json: the mode now, the one of its start, what it can change to."""
        return self.mode_json(params["host"], ["mode", start_name(params["name"]), "--json"], 60)

    def mode_change(self, params, body):
        """sandbox-ai mode NAME MODE: {"mode", "dry_run": only say what would change, "restart": keep it in the
        start's options and start again, "drop": saved options the restart leaves out (those the new mode refuses)}.
        Without "dry_run" and "confirm" the change is planned first (the command's own dry run): one that is laxer or
        opens something needs {"confirm": true}, and so does a restart."""
        name, mode = start_name(params["name"]), body.get("mode")
        if mode not in MODE_NAMES:
            raise Refused(400, f"mode is one of {', '.join(MODE_NAMES)}")
        restart, dry = body.get("restart", False), body.get("dry_run", False)
        if not isinstance(restart, bool) or not isinstance(dry, bool):
            raise Refused(400, "restart and dry_run are true or false")
        drops = body.get("drop", [])
        if not (isinstance(drops, list) and len(drops) <= 32
                and all(isinstance(d, str) and MODE_DROP.fullmatch(d) for d in drops)) or (drops and not restart):
            raise Refused(400, "drop: start options by name (allow-host, mount=/a:/b:rw), with restart")
        host = params["host"]
        if not restart:
            restart_words(body, False)  # (an answer to a restart's question, with no restart: refused)
        if dry:
            return self.mode_json(host, ["mode", name, mode, "--dry-run", "--json"], 150)
        if restart:
            confirmed(body, "mode-restart", f"{name} with the security mode {mode}")
        elif body.get("confirm") is not True:  # (confirmed: the human said yes to it, laxer or not - no plan needed)
            plan = self.mode_json(host, ["mode", name, mode, "--dry-run", "--json"], 150)
            if plan.get("refused"):
                return plan  # (below a floor, nothing to plan with: said, nothing done)
            if plan.get("confirm"):
                opens = "; ".join(str(item.get("text")) for item in plan.get("opens") or [] if isinstance(item, dict))
                confirmed(body, "mode-laxer", f"{name}: {mode} instead of {printable(str(plan.get('was')))}"
                          + (f", which opens: {printable(opens)[:600]}" if opens else ""))
        args = ["mode", name, mode, "--yes",
                *(["--restart", *[f"--drop-option={d}" for d in drops], *restart_words(body, True)] if restart else []),
                "--json"]
        return self.answered(self.mode_json, host, args, 660 if restart else 150)

    # Pentest Mode of a running start (sandbox-ai pentest NAME on|off|status on its host; sandbox/pentest_mode.py says
    # what its JSON holds): on needs {"confirm": true} (the page asks once, naming it), a restart for the rest too.
    def pentest_show(self, params, body):
        """sandbox-ai pentest NAME status --json: on or off, what waits for a restart."""
        return self.mode_json(params["host"], ["pentest", start_name(params["name"]), "status", "--json"], 60)

    def pentest_change(self, params, body):
        """sandbox-ai pentest NAME on|off [--restart]: {"on": true|false, "restart": also restart it for what only a new
        start sets}. On is confirmed first ({"confirm": true}); a restart so too."""
        name, on, restart = start_name(params["name"]), body.get("on"), body.get("restart", False)
        if not isinstance(on, bool) or not isinstance(restart, bool):
            raise Refused(400, "on and restart are true or false")
        if on:
            confirmed(body, "pentest-mode", name)
        if restart:
            confirmed(body, "mode-restart", f"{name} for Pentest Mode")
        args = ["pentest", name, "on" if on else "off", *(["--yes"] if on else []), *(["--restart"] if restart else []),
                "--json"]
        return self.mode_json(params["host"], args, 660 if restart else 150)

    # what a running sandbox is given while it runs: host directories (sandbox-ai workspace), devices (sandbox-ai
    # devices) and its resource limits (sandbox-ai limits); each with that command's checks on its host. What widens
    # the sandbox (a writable directory, a device, a forced removal that leaves open files usable) needs
    # {"confirm": true}: the page asks first, naming the host.
    def workspaces(self, params, body):
        return self.json_of(params["host"], ["workspace", "list", start_name(params["name"]), "--json"], 30)

    def workspace_add(self, params, body):
        """sandbox-ai workspace add NAME PATH [--name=AS] [--ro]: PATH, an absolute directory or regular file on that
        host ("path"; "directory" as before), mounted at /workspaces/AS (default: its own name) in the running
        sandbox. AS: 1-64 letters, digits, '_', '.' or '-', starting with a letter or digit (the command's --name)."""
        name = start_name(params["name"])
        if ("path" in body) == ("directory" in body):
            raise Refused(400, "path is the directory or file on that host (or directory, as before; not both)")
        what = "path" if "path" in body else "directory"
        # A folder of another machine (sshfs://...): that host mounts it with sshfs, then adds it as a folder.
        path = remote_source(body.get(what), what) or no_dots(host_path(body.get(what), what), what)
        read_only = body.get("read_only", False)
        if not isinstance(read_only, bool):
            raise Refused(400, "read_only is true or false")
        given = body.get("name")
        if given in (None, ""):
            named = []
        elif isinstance(given, str) and WORKSPACE_AS.fullmatch(given):
            named = [f"--name={given}"]
        else:
            raise Refused(400, "name is 1-64 letters, digits, '_', '.' or '-', starting with a letter or digit")
        if not read_only:
            confirmed(body, "workspace-writable", path)
        # (what a running sandbox cannot take - a restart is needed, it is paused - comes back as the launcher's own
        # refusal with its restart or resume, and the page offers that: never a command to type - live audit r6, G5)
        return self.live_answer(params["host"], ["workspace", "add", name, path, *named,
                                                 *(["--ro"] if read_only else [])], 120)

    def workspace_remove(self, params, body):
        """sandbox-ai workspace remove NAME DIR|NAME [--force]: a workspace added during the run (its path in the
        sandbox, its host directory, or its name below /workspaces)."""
        name = start_name(params["name"])
        value, force = body.get("workspace"), body.get("force", False)
        if remote_source(value, "workspace"):
            value = remote_source(value, "workspace")
        elif isinstance(value, str) and value.startswith("/"):
            no_dots(host_path(value, "workspace"), "workspace")
        elif not (isinstance(value, str) and WORKSPACE_NAME.fullmatch(value) and value.strip() == value):
            raise Refused(400, "workspace is its path (in the sandbox or on the host) or its name below /workspaces")
        if not isinstance(force, bool):
            raise Refused(400, "force is true or false")
        if force:
            confirmed(body, "workspace-force", value)
        return self.done(params["host"], ["workspace", "remove", name, value, *(["--force"] if force else [])], 120)

    def devices(self, params, body):
        return self.json_of(params["host"], ["devices", "list", start_name(params["name"]), "--json"], 30)

    def device_scan(self, params, body):
        """sandbox-ai devices scan --json on that host: {"devices": [{"kind", "value", "option", "label", "nodes",
        "refused", "note", ...}], "notes"} - what the page offers to add (that host's devices, never this one's)."""
        return self.json_of(params["host"], ["devices", "scan", "--json"], 60, ok=(0,))

    def device_add(self, params, body):
        """sandbox-ai devices add NAME DEVICE: with --device's checks and the run's device rules there (an "ask"
        rule waits up to a minute for an answer in Approvals)."""
        name, device = start_name(params["name"]), device_value(body.get("device"))
        confirmed(body, "device-add", device)
        return self.done(params["host"], ["devices", "add", name, device], DEVICE_ADD_TIMEOUT)

    def device_remove(self, params, body):
        name, device = start_name(params["name"]), body.get("device")
        if not (isinstance(device, str) and DEVICE_ID.fullmatch(device)):
            device = device_value(device)
        return self.done(params["host"], ["devices", "remove", name, device], 60)

    def install_list(self, params, body):
        """sandbox-ai install --list --json on that host: {"items": [{"id", "kind", "title", "installed", "size",
        "note", "pending", "all", "needs"?}], "problems": [...]} (the catalogs are read there, over the network)."""
        return self.json_of(params["host"], ["install", "--list", "--json"], 300, ok=(0,))

    def toolchains(self, params, body):
        """sandbox-ai toolchain list --json on that host: its store ([{"name", "version", "commands", "hosts",
        "allow", "signed_by", "used_by", ...}]) - what a running start there can be given."""
        return self.json_of(params["host"], ["toolchain", "list", "--json"], 30)

    def run_toolchains(self, params, body):
        """sandbox-ai toolchain list --run NAME --json: the running start's toolchains ("source": start or added)."""
        return self.json_of(params["host"], ["toolchain", "list", "--run", start_name(params["name"]), "--json"], 30)

    def toolchain_attach(self, params, body):
        """sandbox-ai toolchain attach NAME TOOLCHAIN [--offline]: one of that host's store, mounted read-only into
        the running start; its registries are opened as `net allow` opens hosts (the run's mode decides)."""
        name, toolchain = start_name(params["name"]), toolchain_value(body.get("toolchain"))
        offline = body.get("offline", False)
        if not isinstance(offline, bool):
            raise Refused(400, "offline is true or false")
        confirmed(body, "toolchain-add", toolchain)
        # (--json: what it refuses comes with what fixes it - only a restart gives it on a macOS host, live audit r3,
        # R4 - and the page does that right there: live_answer)
        return self.live_answer(params["host"], ["toolchain", "attach", name, toolchain,
                                                 *(["--offline"] if offline else [])], 300)

    def live_answer(self, host, args, timeout=120):
        """A live action `sandbox-ai ARGS --json` on HOST for the page: {"output"} when it was done; what it refused
        as the launcher's own JSON (live_refusal: {"ok": false, "error", "code": restart|paused|fixes|refused,
        "restart", "resume"}) - the error without a command to type, and for "fixes" of sandbox-ai's own commands
        "fix" and "steps": the terminal steps of the page (plan-fix; the commands stay here, SAID_FIXES). A host
        whose sandbox-ai does not know --json there yet: the command as before."""
        status, out, err = self.run(host, [*args, "--json"], timeout)
        if status == 2 and "--json" in str(err) and "unrecognized arguments" in str(err):
            return self.done(host, args, timeout)
        if status == 0:
            said = launcher_warnings(f"{err}\n{out}")
            return {"output": printable(out.strip()[-4000:]), **({"warnings": said} if said else {})}
        try:
            found = json.loads((out.strip().splitlines() or [""])[-1])
        except (ValueError, RecursionError):
            found = None
        if not (isinstance(found, dict) and found.get("ok") is False and isinstance(found.get("error"), str)):
            raise self.failed(host, args, status, out, err)
        # (a live attach to a start that is stopped: the page resumes it and attaches again - start-stopped; r5, U4)
        if found.get("code") in (None, "refused") and NOT_RUNNING_SAID.search(found["error"]):
            raise self.failed(host, args, status, "", found["error"])
        said = re.split(r"(?: - |: |; )?(?:restart it now with|resume it first|start it again first)?:? ?sandbox-ai ",
                        found["error"], maxsplit=1)[0].rstrip(" :;-(")
        answer = {"ok": False, "error": printable(said)[:2000],
                  "code": found.get("code") if found.get("code") in ("restart", "paused", "fixes", "refused")
                  else "refused", "restart": None, "resume": None}
        words = found.get("restart")
        if isinstance(words, list) and all(isinstance(word, str) and word.isprintable() for word in words):
            answer["restart"] = words[:20]
        if isinstance(found.get("resume"), str) and START_NAME.fullmatch(found["resume"]):
            answer["resume"] = found["resume"]
        fix = live_fix(found) if answer["code"] == "fixes" else None
        if fix:
            # (sandbox-ai's own commands: plan-fix steps; a host package - sshfs for sshfs://, root's command where
            # sudo asks - the fix-root terminal of that host, r8 W8-4: it was a toast with no button. Then the same
            # again; the commands stay here.)
            ident, commands, steps = fix
            remember_said(host, ident, commands)
            answer["fix"], answer["steps"] = ident, steps
            if not steps:
                answer["root"] = True
        return answer

    def toolchain_detach(self, params, body):
        name, toolchain = start_name(params["name"]), toolchain_value(body.get("toolchain"))
        force = body.get("force", False)
        if not isinstance(force, bool):
            raise Refused(400, "force is true or false")
        if force:
            confirmed(body, "toolchain-force", toolchain)

        def refusal(status, out, err):
            # (one given at the start: out of the session's options now, the restart without it offered - the
            # page's "Restart" - never its line to copy; dead-end R05)
            said = f"{err}\n{out}"
            match = TOOLCHAIN_RESTART.search(said)
            if match is None:
                return None
            session = match[1]
            return Refused(409, printable(said[:match.start()].strip().rsplit("\n", 1)[-1].removeprefix(
                "sandbox-ai toolchain: ").rstrip(" -"))[:600], code="restart-needed", params={
                "host": host_name(params["host"]), "name": session,
                "restart": json.dumps(["resume", session, "--restart"])})
        return self.done(params["host"], ["toolchain", "detach", name, toolchain, *(["--force"] if force else [])], 150,
                         refusal=refusal)

    def limits(self, params, body):
        """sandbox-ai limits NAME --show --json: {"memory": bytes, "memory_high": bytes, "cpus": N, "pids": N, "swap":
        bytes, "swap_used": bytes, "keep": bool, "kept": {...}}, each null without a limit (swap 0: none allowed; swap
        and swap_used: 0.2.91; keep - a kept start - and kept, its saved limits: 0.2.92)."""
        return self.json_of(params["host"], ["limits", start_name(params["name"]), "--show", "--json"], 30)

    def set_limits(self, params, body):
        """sandbox-ai limits NAME --memory=SIZE --swap=SIZE --cpus=N --pids=N [--keep] (each one given or not; swap 0:
        no swap; {"keep": true}: for its later starts too). A limit above the current one (limits --show, read first unless the request is confirmed) or none (no
        limit) needs {"confirm": true}: a huge value is no limit either. The security mode's cap is kept by the
        command; a host before 0.2.91 has no --swap (NEWER: its update offered)."""
        name = start_name(params["name"])
        args, values = ["limits", name], {}
        for key in ("memory", "swap", "cpus", "pids"):
            value = body.get(key)
            if value in (None, ""):
                continue
            if not (isinstance(value, str) and LIMIT_VALUE.fullmatch(value)):
                raise Refused(400, f"{key} is none or a number (with k, m, g or t for a size), e.g. 8g, 1.5, 4096")
            args.append(f"--{key}={value}")
            values[key] = value
        if not values:
            raise Refused(400, "nothing to change: give memory, swap, cpus or pids")
        keep = body.get("keep", False)  # (its later starts too: limits --keep, 0.2.92)
        if not isinstance(keep, bool):
            raise Refused(400, "keep is true or false")
        if keep:
            args.append("--keep")
        if body.get("confirm") is not True:
            removed = [key for key, value in values.items() if value == "none"]
            if removed:
                confirmed(body, "limits-raise", f"none takes the {' and '.join(removed)} limit away")
            raised = self.raised_limits(params["host"], name, values)
            if raised:
                confirmed(body, "limits-raise", raised)
        return self.done(params["host"], args, 60)

    def raised_limits(self, host, name, values):
        """What of VALUES ({key: "8g" | "1.5" | "4096"}) is above the start's current limits, as words (None: none
        is); the current limits unreadable: all of it is (it cannot be told)."""
        try:
            current = self.json_of(host, ["limits", name, "--show", "--json"], 30)
        except Refused as exc:
            return f"the current limits could not be read ({exc})"
        if not isinstance(current, dict):
            return "the current limits could not be read"
        above = []
        for key, value in values.items():
            now = current.get(key)
            if now is None:
                continue  # no limit now: any number is one
            if isinstance(now, bool) or not isinstance(now, (int, float)):
                return f"the current {key} limit could not be read"
            if limit_number(key, value) > now:
                above.append(f"{key} {value} is above the current {key} limit")
        return "; ".join(above) or None

    # the SSH proxy's sessions (sandbox-ai ssh-keys): every value checked here as the command takes it
    def ssh_sessions(self, params, body):
        """ssh-keys sessions [RUN] --json: the sessions of the running sandbox RUN with an SSH proxy (live ones from the
        proxy), or of the only one that runs; the recordings of an ended run need its name."""
        run = params.get("run")
        if run is not None and not SSH_RUN.fullmatch(run):
            raise Refused(400, "a run is 1-128 letters, digits, '_', '.' or '-'")
        return self.json_of(params["host"], ["ssh-keys", "sessions", *([run] if run else []), "--json"], 60, ok=(0,))

    def ssh_recording(self, params, body):
        """ssh-keys replay RUN SESSION --json: a recorded shell or command (asciicast v2: header, [seconds, code, text])."""
        run, session = params.get("run"), params.get("session")
        if not (isinstance(run, str) and SSH_RUN.fullmatch(run)) or not (isinstance(session, str) and SSH_SESSION.fullmatch(session)):
            raise Refused(400, "run: a run's name; session: s0001 ...")
        return self.json_of(params["host"], ["ssh-keys", "replay", run, session, "--json"], 60, ok=(0,))

    def ssh_session_of(self, params):
        run, session = params.get("run"), params.get("session")
        if not (isinstance(run, str) and SSH_RUN.fullmatch(run)) or not (isinstance(session, str) and SSH_SESSION.fullmatch(session)):
            raise Refused(400, "run: a run's name; session: s0001 ...")
        return run, session

    def ssh_session_end(self, params, body):
        """ssh-keys kill RUN SESSION: the live session ends at once (asked first: ssh-session-end) - audit r3, W7."""
        run, session = self.ssh_session_of(params)
        confirmed(body, "ssh-session-end", f"{session} of {run}")
        return self.done(params["host"], ["ssh-keys", "kill", run, session], 60)

    def ssh_session_type(self, params, body):
        """ssh-keys inject [--enter] --stdin RUN SESSION: {"text"} typed into the live session (recorded as a human's),
        {"enter": true}: and Enter after it. The text goes over standard input, never as a word of the command."""
        run, session = self.ssh_session_of(params)
        text, enter = body.get("text"), body.get("enter", False)
        if not (isinstance(text, str) and 0 < len(text) <= 4096 and "\0" not in text) or not isinstance(enter, bool):
            raise Refused(400, "text: what to type (up to 4096 characters); enter: true or false")
        return self.done(params["host"], ["ssh-keys", "inject", *(["--enter"] if enter else []), "--stdin", run, session],
                         60, input=text)

    # session bridges (sandbox-ai bridge): every value checked here as the command takes it, nothing an option
    def bridges(self, params, body):
        """bridge list --hosts --json: this host's bridges and those of its own hosts, each once (HOST:ID)."""
        return self.json_of(params["host"], ["bridge", "list", "--hosts", "--json"], 150, ok=(0,))

    def bridge_show(self, params, body):
        return self.json_of(params["host"], ["bridge", "show", bridge_id(params["id"]), "--json"], 150, ok=(0,))

    def bridge_add(self, params, body):
        """bridge add A B --allow ... --json (dry_run: --dry-run, nothing made, no confirmation needed). A and B: a
        session of that host, or HOST:NAME of one of its hosts (both of one host: made there; of two: relayed)."""
        a, b = (bridge_session(body.get(side), side.upper()) for side in ("a", "b"))
        caps = strings(body.get("allow"), "allow", 64)
        if not caps or any(not BRIDGE_CAP.fullmatch(cap) for cap in caps):
            raise Refused(400, "allow: message, ask, watch, files:ro:PATH or files:rw:PATH (a path without a comma "
                               "or a control character)")
        args = ["bridge", "add", a, b, "--allow=" + ",".join(caps)]
        if body.get("both") is True:
            args.append("--both")
        until = body.get("until")
        if until not in (None, ""):
            if not (isinstance(until, str) and BRIDGE_UNTIL.fullmatch(until.strip())):
                raise Refused(400, "until: 30m, 2h, 1d, HH:MM or an ISO time")
            args.append(f"--until={until.strip()}")
        ask = body.get("ask", "first")
        if ask not in ("each", "first", "never"):
            raise Refused(400, "ask: each, first or never")
        args.append(f"--ask={ask}")
        actions = body.get("observer_actions")
        if actions is not None:
            if not (isinstance(actions, list) and all(x in ("alert", "hint", "net-cut", "pause") for x in actions)):
                raise Refused(400, "observer_actions: some of alert, hint, net-cut, pause")
            args.append("--observer-actions=" + ",".join(dict.fromkeys(actions)))
        limits = body.get("limits") or {}
        if not isinstance(limits, dict) or any(key not in ("rate", "size", "ask-timeout", "daily") or
                                               not (isinstance(value, str) and BRIDGE_LIMIT.fullmatch(value))
                                               for key, value in limits.items()):
            raise Refused(400, "limits: rate, size, ask-timeout, daily, each a number (k, m, g for sizes)")
        args += [f"--limit={key}={value}" for key, value in limits.items()]
        if body.get("dry_run") is True:
            return self.json_of(params["host"], [*args, "--dry-run", "--json"], 150, ok=(0,))
        confirmed(body, "bridge-add", f"{a} -> {b}")
        return self.json_of(params["host"], [*args, "--json"], 240, ok=(0,))

    def bridge_action(self, params, body):
        ident, action = bridge_id(params["id"]), params["action"]
        confirmed(body, f"bridge-{action}", ident)
        return self.done(params["host"], ["bridge", action, ident], 150)

    # VPN profiles (sandbox-ai vpn): a profile names the secret that holds its key; the web never carries a key
    def vpn_list(self, params, body):
        return self.json_of(params["host"], ["vpn", "list", "--json"], 30)

    def vpn_add(self, params, body):
        name, kind = body.get("name"), body.get("kind")
        if not (isinstance(name, str) and VPN_NAME.fullmatch(name)):
            raise Refused(400, "a profile name is 1-32 lower-case letters, digits, '_' or '-'")
        if kind not in ("wireguard", "openvpn", "mullvad", "tailscale", "tor"):
            raise Refused(400, "kind is wireguard, openvpn, mullvad, tailscale or tor")
        args = ["vpn", "add", name]
        # A file of the computer the browser runs on (file_text: the configuration, bridges_text: Tor's bridge lines)
        # goes with the request and is sent on to that host (sent_file) - no path there to carry it to first (W4).
        sent = [key for key in ("file_text", "bridges_text") if body.get(key) is not None]
        for key in sent:
            if not (isinstance(body[key], str) and body[key].strip() and "\0" not in body[key]):
                raise Refused(400, f"{key} is the file's text")
        if "file_text" in sent and (kind not in ("wireguard", "openvpn") or body.get("file") not in (None, "")):
            raise Refused(400, "file_text is a WireGuard or OpenVPN configuration, in place of file")
        if kind in ("wireguard", "openvpn") and "file_text" in sent:
            args.append(f"--{kind}={SENT_FILE}")
        elif kind in ("wireguard", "openvpn"):
            path = body.get("file")
            if not (isinstance(path, str) and path.startswith("/") and "\0" not in path and len(path) < 4096):
                raise Refused(400, "file is the configuration's absolute path on that host (or file_text: its text)")
            args.append(f"--{kind}={path}")
        else:
            args.append(f"--{kind}")
        secret = body.get("secret")
        if kind == "mullvad" and secret is None:  # without it the command asks for the account number with getpass
            raise Refused(400, "a Mullvad profile names the secret with its account number")
        if secret is not None:
            option = {"openvpn": "--auth-secret", "mullvad": "--account-secret", "tailscale": "--auth-key-secret"}.get(kind)
            if option is None or not (isinstance(secret, str) and NET_REF.fullmatch(secret)):
                raise Refused(400, "secret names a secret of sandbox-ai on that host (not for WireGuard)")
            args.append(f"{option}={secret}")
        for key, option, kinds, pattern in (("location", "--location", ("mullvad",), VPN_LOCATION),
                                            ("exit_node", "--exit-node", ("tailscale",), NET_HOST),
                                            ("login_server", "--login-server", ("tailscale",), VPN_LOGIN_SERVER)):
            value = body.get(key)
            if value is not None:
                if kind not in kinds or not (isinstance(value, str) and pattern.fullmatch(value)):
                    raise Refused(400, f"{key} does not fit this profile")
                args.append(f"{option}={value}")
        args += self.vpn_options(kind, body)
        if sent:
            given = body.get("file_name") if sent[0] == "file_text" else "bridges.txt"
            return self.sent_file(params["host"], args, body[sent[0]], given, 180)
        return self.done(params["host"], args, 180)

    def sent_file(self, host, args, text, name, timeout):
        """done() of `sandbox-ai ARGS` on HOST, where the word SENT_FILE (alone or after an option's "=") names a
        file with TEXT: kept private on this machine for the command's time (a new folder of ours, mode 0600, removed
        afterwards) and, for another host, sent over its SSH connection (`hosts run HOST --send-file`, which keeps
        it there as privately and removes it too). NAME: what the browser called it (its last part, made harmless)."""
        import shutil
        import tempfile
        name = name if isinstance(name, str) else ""
        kept = re.sub(r"[^A-Za-z0-9._-]", "_", name.replace("\\", "/").rpartition("/")[2])[-100:].lstrip(".-") or "file"
        local = module("hosts").LOCAL
        folder = tempfile.mkdtemp(prefix="sandbox-ai-web-")
        path = os.path.join(folder, kept)
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as stream:
                stream.write(text)
            named = [path if word == SENT_FILE else word[:-len(SENT_FILE)] + path if word.endswith("=" + SENT_FILE)
                     else word for word in args]
            there = host_name(host) != local
            status, out, err = self.run(local, ["hosts", "run", host_name(host), f"--send-file={path}", *named]
                                        if there else named, timeout)
            out, err = (said.replace(path, kept) for said in (out or "", err or ""))
            if status != 0:
                raise self.failed(host, [word.replace(path, kept) for word in named], status, out, err)
            result = {"output": printable(out.strip()[-4000:])}
            said = launcher_warnings(f"{err}\n{out}")
            if said:
                result["warnings"] = said
            return result
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @staticmethod
    def vpn_options(kind, body):
        """The further options of vpn add, each only for the kinds that have it: resolvers, check URLs, the
        provider, a replacement (force), OpenVPN's split, Mullvad's IPv6 choices, Tailscale's node name, ephemeral
        nodes and tailnet range, Tor's bridges, exit countries and SOCKS port (which passes the proxy by: asked)."""
        args = []
        for value in strings(body.get("dns", []), "dns", 8):
            args.append(f"--dns={ip_value(value, 'a resolver')}")
        for value in strings(body.get("check_urls", []), "check_urls", 8):
            if not (value.startswith("https://") and value.isprintable() and " " not in value and len(value) <= 2048):
                raise Refused(400, "a check URL is https://...")
            args.append(f"--check-url={value}")
        if body.get("provider") not in (None, ""):
            if not (isinstance(body["provider"], str) and PROVIDER.fullmatch(body["provider"])):
                raise Refused(400, "provider is a name of lower-case letters, digits, '_' or '-'")
            args.append(f"--provider={body['provider']}")
        switches = {"no_dns_probe": ("--no-dns-probe", None), "force": ("--force", None),
                    "split": ("--split", "openvpn"), "no_ipv6": ("--no-ipv6", "mullvad"),
                    "endpoint_ipv6": ("--endpoint-ipv6", "mullvad"), "ephemeral": ("--ephemeral", "tailscale"),
                    "socks": ("--socks", "tor")}
        for key, (option, only) in switches.items():
            if flag(body, key):
                if only and kind != only:
                    raise Refused(400, f"{key} is for {only}")
                if key == "socks":
                    confirmed(body, "vpn-socks", str(body.get("name")))
                if key == "force":
                    confirmed(body, "vpn-replace", str(body.get("name")))
                args.append(option)
        if body.get("hostname") not in (None, ""):
            if kind != "tailscale" or not (isinstance(body["hostname"], str) and TS_HOSTNAME.fullmatch(body["hostname"])):
                raise Refused(400, "hostname is a Tailscale node's name (lower-case letters, digits and '-')")
            args.append(f"--hostname={body['hostname']}")
        for value in strings(body.get("tailnet_allow", []), "tailnet_allow", 16):
            if kind != "tailscale":
                raise Refused(400, "tailnet_allow is for tailscale")
            args.append(f"--tailnet-allow={ip_value(value, 'tailnet_allow', network=True)}")
        bridges, bridge_secret = body.get("bridges"), body.get("bridge_secret")
        text = body.get("bridges_text")
        if bridges not in (None, "") or bridge_secret not in (None, "") or body.get("exit_country") not in (None, "") \
                or text is not None:
            if kind != "tor":
                raise Refused(400, "bridges, bridge_secret and exit_country are for tor")
        if sum(value not in (None, "") for value in (bridges, bridge_secret, text)) > 1:
            raise Refused(400, "bridges (a file there), bridges_text (its text) or bridge_secret (a secret's name): one")
        if text is not None:
            args.append(f"--bridges={SENT_FILE}")
        if bridges not in (None, ""):
            args.append(f"--bridges={clean_path(bridges, 'bridges')}")
        if bridge_secret not in (None, ""):
            args.append(f"--bridge-secret={secret_name(bridge_secret)}")
        if body.get("exit_country") not in (None, ""):
            if not (isinstance(body["exit_country"], str) and TOR_COUNTRIES.fullmatch(body["exit_country"])):
                raise Refused(400, "exit_country is a country code, or several: de or de,nl")
            args.append(f"--exit-country={body['exit_country']}")
        return args

    def vpn_check(self, params, body):
        return self.done(params["host"], ["vpn", "check", vpn_name(params["name"])], 180)

    def vpn_remove(self, params, body):
        name = vpn_name(params["name"])
        confirmed(body, "vpn-remove", name)
        return self.done(params["host"], ["vpn", "remove", name], 60)

    # the canary log (sandbox-ai canaries log): every event, by which process, next to the agent's tool call and
    # model requests; redacted there, and the run's tokens never in it
    def canaries(self, params, body):
        run = params.get("run")
        if run is not None and not (CANARY_RUN.fullmatch(run)):
            raise Refused(400, "a run is 1-81 letters, digits, '_', '.' or '-'")
        document = self.json_of(params["host"], ["canaries", "log", *([run] if run else []), "--json"], 60)
        return [document] if run else document

    # the workspace review after each run (sandbox-ai workspace review): every project's runs, each change with its
    # diff, findings, whether its before-state was kept and what was decided; Keep, and Restore (confirmed)
    def workspace_reviews(self, params, body):
        return self.json_of(params["host"], ["workspace", "review", "--all", "--json"], 120, ok=(0,))

    @staticmethod
    def review_target(body):
        """(log folder, run, path) of a Keep or Restore: the review's log folder, its run id, the file as the review
        names it (its path in the sandbox)."""
        run = body.get("run")
        if not (isinstance(run, str) and REVIEW_RUN.fullmatch(run)):
            raise Refused(400, "a run is 1-128 letters, digits, '_', '.' or '-' (sandbox-ai workspace review lists them)")
        return clean_path(body.get("log_dir"), "log_dir"), run, one_line(body.get("path"), "a path", 4096)

    def workspace_review_keep(self, params, body):
        """sandbox-ai workspace review RUN --log-dir DIR --keep PATH --json: the change is recorded as wanted."""
        log_dir, run, path = self.review_target(body)
        return self.json_of(params["host"], ["workspace", "review", run, f"--log-dir={log_dir}", f"--keep={path}",
                                             "--json"], 120, ok=(0,))

    def workspace_review_restore(self, params, body):
        """sandbox-ai workspace review RUN --log-dir DIR --restore PATH --yes --json: confirmed (workspace-restore),
        the file put back as it was at the start from its kept before-state (an added one removed)."""
        log_dir, run, path = self.review_target(body)
        confirmed(body, "workspace-restore", f"restore {path}")
        return self.json_of(params["host"], ["workspace", "review", run, f"--log-dir={log_dir}", f"--restore={path}",
                                             "--yes", "--json"], 120, ok=(0,))

    # the MCP tool definitions pinned per project (sandbox-ai mcp tools)
    def mcp_tool_pins(self, params, body):
        return self.json_of(params["host"], ["mcp", "tools", "--all", "--json"], 60, ok=(0,))

    def pin_target(self, body):
        return self.mcp_server(body.get("server")), clean_path(body.get("project"), "project")

    def mcp_tool_pin(self, params, body):
        """sandbox-ai mcp tools NAME --project DIR --json: the pinned definitions, the list seen last, what differs."""
        server, project = self.pin_target(body)
        return self.json_of(params["host"], ["mcp", "tools", server, "--json", f"--project={project}"], 60, ok=(0,))

    def mcp_tool_repin(self, params, body):
        """sandbox-ai mcp tools NAME --repin: confirmed (mcp-pin-repin); where the list holds hidden text, the page
        asks with the findings (pin_findings: mcp-pin-findings) and sends it again with "force" (--force)."""
        server, project = self.pin_target(body)
        confirmed(body, "mcp-pin-repin", f"re-pin {server}")
        force = body.get("force", False)
        if not isinstance(force, bool):
            raise Refused(400, "force is true or false")
        if force:
            confirmed(body, "mcp-pin-findings", f"pin {server} with what the hidden-text checker found")
        return self.json_of(params["host"], ["mcp", "tools", server, "--repin", *(["--force"] if force else []),
                                             "--json", f"--project={project}"], 60, ok=(0,), refusal=pin_findings)

    def mcp_tool_forget(self, params, body):
        """sandbox-ai mcp tools NAME --forget: confirmed (mcp-pin-forget)."""
        server, project = self.pin_target(body)
        confirmed(body, "mcp-pin-forget", f"forget the pin of {server}")
        return self.json_of(params["host"], ["mcp", "tools", server, "--forget", "--json", f"--project={project}"], 60,
                            ok=(0,))

    # what the safeguards refused or ended (sandbox-ai safeguards): why, the process, the command that would allow
    # it; redacted there (no secret values), the newest SAFEGUARDS_TAIL of every run or of one
    def safeguards(self, params, body):
        run = params.get("run")
        if run is not None and not CANARY_RUN.fullmatch(run):
            raise Refused(400, "a run is 1-81 letters, digits, '_', '.' or '-'")
        args = ["safeguards", "--json", "--tail", str(SAFEGUARDS_TAIL), *(["--", run] if run else ["--all"])]
        status, out, err = self.run(params["host"], args, 60)
        if status != 0:
            raise Refused(502, f"sandbox-ai safeguards on {params['host']}: exit status {status}: "
                               f"{printable((err or out).strip()[-600:])}", code="command-failed",
                          params={"command": "sandbox-ai safeguards", "host": params["host"], "status": status})
        records = []
        for line in out.splitlines():
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict):
                records.append(record)
        return records

    # the DNS blocklists (sandbox-ai dns-lists on that host)
    def dns_lists(self, params, body):
        """{"catalog": the categories with their lists and ticks, "status": the ticked lists' copies, "exceptions":
        yours}: dns-lists catalog, status and list --all, all --json."""
        host = params["host"]
        return {"catalog": self.json_of(host, ["dns-lists", "catalog", "--json"], 60, ok=(0,)),
                "status": self.json_of(host, ["dns-lists", "status", "--json"], 60, ok=(0,)),
                "exceptions": self.json_of(host, ["dns-lists", "list", "--all", "--json"], 60, ok=(0,))}

    def dns_list_ids(self, body, key="ids", needed=True):
        ids = body.get(key)
        if not isinstance(ids, list) or (needed and not ids) or len(ids) > 200 or \
                not all(isinstance(i, str) and DNS_LIST_ID.fullmatch(i) for i in ids):
            raise Refused(400, f"{key} is a list of list ids (sandbox-ai dns-lists catalog)")
        return ids

    def dns_lists_enable(self, params, body):
        """dns-lists enable: ids, or {"recommended": true}; a second variant of an exclusive group replaces the first."""
        if body.get("recommended") is True:
            args = ["--recommended"]
        else:
            args = self.dns_list_ids(body)
        return self.json_of(params["host"], ["dns-lists", "enable", *args, "--json"], 60, ok=(0,))

    def dns_lists_disable(self, params, body):
        args = ["--all"] if body.get("all") is True else self.dns_list_ids(body)
        return self.json_of(params["host"], ["dns-lists", "disable", *args, "--json"], 60, ok=(0,))

    def dns_lists_sync(self, params, body):
        """dns-lists sync [ids]: downloads the lists on that host (minutes for the big ones); a list that failed is in
        "failed" - the answer is the result either way."""
        ids = self.dns_list_ids(body, needed=False) if "ids" in body else []
        return self.json_of(params["host"], ["dns-lists", "sync", *ids, "--json"], 1800, ok=(0, 1))

    def dns_lists_mute(self, params, body):
        ids = self.dns_list_ids(body)
        verb = "unmute" if body.get("muted") is False else "mute"
        return self.done(params["host"], ["dns-lists", verb, *ids], 60)

    def dns_name(self, body):
        names = body.get("names")
        if not isinstance(names, list) or not names or len(names) > 50 or \
                not all(isinstance(n, str) and DNS_NAME.fullmatch(n.strip().lower()) for n in names):
            raise Refused(400, "names is a list of domain names")
        where = ["--everywhere"] if body.get("everywhere") is True else []
        project = body.get("project")
        if project is not None and not where:
            if not isinstance(project, str) or not project.startswith("/") or len(project) > 4096 or "\0" in project:
                raise Refused(400, "project is the absolute path of the project's folder")
            where = ["--project", project]
        return [n.strip().lower() for n in names], where

    def dns_lists_allow(self, params, body):
        """dns-lists allow NAME... [--project DIR | --everywhere]: your exception, which passes whatever a list says."""
        names, where = self.dns_name(body)
        confirmed(body, "dns-lists-allow", f"{', '.join(names)} passes whatever a DNS blocklist says")
        return self.done(params["host"], ["dns-lists", "allow", *names, *where], 60)

    def dns_lists_forget(self, params, body):
        names, where = self.dns_name(body)
        return self.done(params["host"], ["dns-lists", "forget", *names, *where], 60)

    def dns_lists_hits(self, params, body):
        """dns-lists hits RUN --json: the names the run asked for that a ticked list refused, and their summary."""
        run = params["run"]
        if not CANARY_RUN.fullmatch(run):
            raise Refused(400, "a run is 1-81 letters, digits, '_', '.' or '-'")
        return self.json_of(params["host"], ["dns-lists", "hits", run, "--json"], 60, ok=(0,))

    # -- the package guard's host side (sandbox-ai packages on that host; audit r4, V4: it had no page) ----------------
    def packages(self, params, body):
        """{"status": the offline copy of the known malicious packages (its age, source, signature, entries per
        ecosystem, format, the daily refresh), "allowed": {project: [specs], "*": [those of every project]}}:
        packages status and list --all, both --json. Read only."""
        host = params["host"]
        return {"status": self.json_of(host, ["packages", "status", "--json"], 120, ok=(0,)),
                "allowed": self.json_of(host, ["packages", "list", "--all", "--json"], 60, ok=(0,))}

    def packages_update(self, params, body):
        """packages update --json: the copy built or refreshed on that host now (the signed copy, else OSV's dumps:
        minutes) - its new status; what failed, with the command's words."""
        return self.json_of(params["host"], ["packages", "update", "--json"], 3600, ok=(0,))

    @staticmethod
    def package_specs(body):
        specs = body.get("specs")
        if not isinstance(specs, list) or not specs or len(specs) > 50 or \
                not all(isinstance(spec, str) and PACKAGE_SPEC.fullmatch(spec) for spec in specs):
            raise Refused(400, "specs is a list of ECOSYSTEM:NAME[@VERSION] (npm:left-pad@1.3.0, pypi:requests; "
                               f"the ecosystem one of {', '.join(PACKAGE_ECOSYSTEMS)})", code="bad-package")
        return specs

    def packages_check(self, params, body):
        """packages check SPEC... --json: [{"spec", "checked", "malicious": [advisories]}] - looked up in that host's
        copy, nothing is sent anywhere (its exit status says the same as the list: 1 malicious, 2 not checked)."""
        return self.json_of(params["host"], ["packages", "check", *self.package_specs(body), "--json"], 60,
                            ok=(0, 1, 2))

    def package_where(self, body):
        """--everywhere, or --project DIR, of an allow or a forget as BODY names it."""
        if body.get("everywhere") is True:
            return ["--everywhere"]
        project = body.get("project")
        if not isinstance(project, str) or not project.startswith("/") or len(project) > 4096 or "\0" in project:
            raise Refused(400, "project is the absolute path of the project's folder (or everywhere: true)")
        return ["--project", no_dots(clean_path(project, "the project"), "the project")]

    # (packages.main: "SPEC is on the list of known malicious packages (ADVISORIES): an allow-list never covers it")
    PACKAGE_MALICIOUS = re.compile(r"sandbox-ai packages: (\S{1,300}) is on the list of known malicious packages "
                                   r"\(([^\n)]{1,400})\)")

    def packages_allow(self, params, body):
        """packages allow SPEC... --project DIR | --everywhere (an exact version there): asked first (package-allow).
        One that host lists as known malicious is refused with its advisory (package-malicious): an allow-list never
        covers it - nothing to confirm past."""
        specs, where = self.package_specs(body), self.package_where(body)
        confirmed(body, "package-allow", ", ".join(specs))
        host = params["host"]

        def refusal(status, out, err):
            found = self.PACKAGE_MALICIOUS.search(str(err or ""))
            return Refused(409, f"{printable(found[1])} is on the list of known malicious packages "
                                f"({printable(found[2])}): an allow-list never covers it", code="package-malicious",
                           params={"host": host, "spec": printable(found[1]),
                                   "advisories": printable(found[2])}) if found else None
        return self.done(host, ["packages", "allow", *specs, *where], 60, refusal=refusal)

    def packages_forget(self, params, body):
        specs, where = self.package_specs(body), self.package_where(body)
        return self.done(params["host"], ["packages", "forget", *specs, *where], 60)

    # -- the prompt library of that host (sandbox-ai prompts; audit r3, R11: the web had none of it) -----------------
    @staticmethod
    def prompt_name(value):
        if not (isinstance(value, str) and PROMPT_NAME.fullmatch(value) and value.strip() == value):
            raise Refused(400, "a prompt's name: letters, digits, spaces and . _ : ( ) + - (60 at most), starting "
                               "with a letter or digit", code="bad-name", params={"what": "prompt"})
        return value

    def prompts(self, params, body):
        """prompts list --json: [{"name", "kind", "description", "replace", "builtin", ...}], the built-in templates
        and that host's own."""
        return self.json_of(params["host"], ["prompts", "list", "--json"], 60, ok=(0,))

    def prompt_show(self, params, body):
        """prompts show NAME --json [--agent AGENT]: one prompt in full (its text), and where that agent reads it."""
        agent = body.get("agent")
        if agent not in (None, "") and agent not in AGENTS:
            raise Refused(400, agent_words(AGENTS))
        return self.json_of(params["host"], ["prompts", "show", self.prompt_name(body.get("name")), "--json",
                                             *(["--agent", agent] if agent else [])], 60, ok=(0,))

    def prompt_save(self, params, body):
        """prompts save NAME --kind KIND [--description TEXT] [--replaces-builtin|--appends] [--force] --file -: the
        text on the command's standard input (never an argument). Over a prompt of that name: asked first
        (prompt-replace; the command refuses it without --force, which the page reads as that question)."""
        name, kind, text = self.prompt_name(body.get("name")), body.get("kind"), body.get("text")
        if kind not in PROMPT_KINDS:
            raise Refused(400, f"kind is {' or '.join(PROMPT_KINDS)}")
        if not isinstance(text, str) or not text.strip() or len(text.encode()) > PROMPT_TEXT_LIMIT:
            raise Refused(400, f"text is the prompt's text (at most {PROMPT_TEXT_LIMIT} bytes)")
        description, replaces, force = body.get("description") or "", flag(body, "replace"), flag(body, "force")
        if not isinstance(description, str) or len(description) > 300 or not description.isprintable():
            raise Refused(400, "description is one line (300 characters at most)")
        if force:
            confirmed(body, "prompt-replace", name)
        host = host_name(params["host"])

        def refusal(status, out, err):  # (prompts.save: "... is kept already ...": Replace it, right there)
            return Refused(409, f"a prompt {name} is kept on {host} already", code="prompt-there",
                           params={"host": host, "name": name}) if "is kept already" in str(err) else None
        return self.done(host, ["prompts", "save", name, "--kind", kind,
                                *([f"--description={description}"] if description else []),
                                "--replaces-builtin" if replaces else "--appends", *(["--force"] if force else []),
                                "--file", "-"], 60, input=text, refusal=refusal)

    def prompt_delete(self, params, body):
        name = self.prompt_name(body.get("name"))
        confirmed(body, "prompt-delete", name)
        return self.done(params["host"], ["prompts", "delete", name], 60)

    def monitor(self, params, body):
        """What runs on the host now, as its collectors recorded it (sandbox-ai top --json --no-measure: nothing is
        measured for the page, no sleep): runs with their project, sample, spark and warnings; the host's totals."""
        return self.json_of(params["host"], ["top", "--json", "--no-measure"], 60, ok=(0,))

    def usage_limits(self, params, body):
        """sandbox-ai llm limits --json on the host: the accounts with a plan login's windows too, the usage model of
        each (a bar per window at the configured warn share) and the settings. Read only: it asks no provider (that is
        `llm limits --poll`) and the page never holds a key. It says 1 without a limit seen and prints the JSON."""
        return self.json_of(params["host"], ["llm", "limits", "--json"], 60, ok=(0, 1))

    def monitor_usage(self, params, body):
        """The window SINCE (1-999 minutes, hours or days) of the host's series: per run its averages, peaks, totals and
        series (at most 240 points), the idle runs, the warnings, the host's (sandbox-ai stats usage)."""
        since = params["since"]
        return self.json_of(params["host"], ["stats", "usage", "--since", since, "--json", "--series", "--by", "run"],
                            90, ok=(0,))

    def spend_run(self, params, body):
        """sandbox-ai spend run NAME --json: the cost of its model requests so far, tokens, its budgets and how much of
        each is used, whether a request was refused."""
        return self.json_of(params["host"], ["spend", "run", start_name(params["name"]), "--json"], 60, ok=(0,))

    def spend_raise(self, params, body):
        """sandbox-ai spend raise NAME USD: the running start may spend USD more than its budgets (its refused requests
        go again). Needs {"confirm": true}."""
        name = start_name(params["name"])
        usd = body.get("usd")
        if isinstance(usd, str):
            try:
                usd = float(usd.strip().removeprefix("$"))
            except ValueError:
                usd = None
        if isinstance(usd, bool) or not isinstance(usd, (int, float)) or not 0 < usd <= 1_000_000:
            raise Refused(400, "usd is a number of USD above 0 (at most 1000000)")
        amount = f"{usd:.6f}".rstrip("0").rstrip(".")
        confirmed(body, "spend-raise", f"USD {amount} more for {name}")
        return self.done(params["host"], ["spend", "raise", name, amount], 60)

    def spend_limit(self, params, body):
        """sandbox-ai spend limit set (--all | --project DIR) (--day | --month) USD: a limit of that host, for every
        run together or the runs of the project {"project"} (a folder there), per {"period"} day or month. It holds
        for every start from then on (a run that runs keeps the budgets it started with) - audit r3, W8."""
        period, usd = body.get("period"), body.get("usd")
        if period not in ("day", "month"):
            raise Refused(400, "period is day or month")
        if isinstance(usd, str):
            try:
                usd = float(usd.strip().removeprefix("$"))
            except ValueError:
                usd = None
        if isinstance(usd, bool) or not isinstance(usd, (int, float)) or not 0 < usd <= 1_000_000:
            raise Refused(400, "usd is a number of USD above 0 (at most 1000000)")
        amount = f"{usd:.6f}".rstrip("0").rstrip(".")
        scope = "--all" if body.get("project") in (None, "") else f"--project={clean_path(body['project'], 'project')}"
        return self.done(params["host"], ["spend", "limit", "set", scope, f"--{period}", amount], 60)

    def presets(self, params, body):
        return self.json_of(params["host"], ["presets", "list", "--json"], 30)

    def cloud_models(self, params, body):
        """sandbox-ai models --json of the host: each agent's cloud models with their effort levels (the table its
        launcher refuses an --effort by), for the start form's Model and Effort choices."""
        return self.json_of(params["host"], ["models", "--json"], 30, ok=(0,))

    def preset_categories(self, params, body):
        """sandbox-ai presets categories --json of the host: the categories its presets are listed under, in order, with
        English and German titles and descriptions (an older sandbox-ai has none: the page keeps its own list)."""
        return self.json_of(params["host"], ["presets", "categories", "--json"], 30, ok=(0,))

    # secrets (sandbox-ai secrets) of a host: their names and where each is kept, never a value. A value is sent
    # once, as {"secret": VALUE} (a field the audit log leaves out), to `secrets set NAME` on its standard input as
    # the command reads it (one line): never on a command line, in a response or in a log.
    def secret_names(self, host):
        status, out, err = self.run(host, ["secrets", "list"], 30)
        if status != 0:
            raise self.failed(host, ["secrets", "list"], status, out, err)
        found, lines = [], out.splitlines()
        if not lines or lines[0].split() != ["NAME", "STORE"]:
            return found  # "no secrets" (the command's table has its header first)
        for line in lines[1:]:
            parts = line.split()
            if len(parts) == 2 and NET_REF.fullmatch(parts[0]):
                found.append({"name": parts[0], "store": printable(parts[1])[:32]})
        return found

    def secrets(self, params, body):
        return self.secret_names(params["host"])

    def secret_set(self, params, body):
        name, value = secret_name(params["name"]), body.get("secret")
        if not (isinstance(value, str) and 0 < len(value) <= 8192 and not any(ord(c) < 32 or ord(c) == 127
                                                                               for c in value)):
            raise Refused(400, "the value is one line of 1-8192 characters")
        if body.get("confirm") is not True and any(entry["name"] == name for entry in
                                                   self.secret_names(params["host"])):
            confirmed(body, "secret-replace", name)
        return self.done(params["host"], ["secrets", "set", name], 60, input=value + "\n")

    def secret_delete(self, params, body):
        name = secret_name(params["name"])
        confirmed(body, "secret-delete", name)
        return self.done(params["host"], ["secrets", "delete", name], 30)

    def secret_rename(self, params, body):
        """sandbox-ai secrets rename OLD NEW (asked first: secret-rename): another name for the secret, carried
        through what that host's sandbox-ai keeps (logins, identities, VPN profiles, trusted project files, kept
        starts); what still names the old one is in the answer. The value is never read here."""
        old, new = secret_name(params["name"]), secret_name(body.get("new"))
        if old == new:
            raise Refused(400, "new is another name")
        confirmed(body, "secret-rename", f"{old} to {new}")
        return self.done(params["host"], ["secrets", "rename", old, new], 120)

    def secret_send(self, params, body):
        """sandbox-ai secrets send NAME TARGET --yes [--from SOURCE] [--as=NAME] [--replace] on that host (asked first: secret-send;
        with replace: secret-replace too): its secret NAME kept on TARGET, another host of its `sandbox-ai hosts`, as
        well - the value goes from that host's store over SSH on standard input, never through this service."""
        name = secret_name(params["name"])
        target = host_name(body.get("host"))
        source = body.get("from")
        if source not in (None, ""):
            # (a secret another host keeps, to TARGET - this machine too: secrets send --from, a pipe of this machine)
            source = host_name(source)
            if params["host"] != "local" or source in ("local", target):
                raise Refused(400, "from is another host of sandbox-ai hosts that keeps the secret, asked of this "
                                   "machine (hosts/local)")
        elif target == "local":
            raise Refused(400, "host is another host of sandbox-ai hosts")
        args = ["secrets", "send", name, target, "--yes", *(["--from", source] if source else [])]
        if body.get("as") not in (None, ""):
            args.append(f"--as={secret_name(body.get('as'))}")
        confirmed(body, "secret-send", f"{name} to {target}")
        if flag(body, "replace"):
            confirmed(body, "secret-replace", f"{name} on {target}")
            args.append("--replace")
        try:
            return self.done(params["host"], args, 180)
        except Refused as exc:
            # "TARGET did not keep it: ... the secrets are locked ...": the store that is locked is TARGET's, not the
            # one the secret was just read from. Sent from this machine, TARGET is a host of this service: Unlock…
            # there. Sent from another host, it is a name of that host's list: no unlock this service can do.
            if exc.code == "secrets-locked" and source and f"on {source}: " in str(exc):
                exc.params["host"] = source  # (--from: the store that is locked is the one the secret is read from)
            elif exc.code == "secrets-locked" and f"{target} did not keep it: " in str(exc):
                if params["host"] == module("hosts").LOCAL:
                    exc.params["host"] = target
                else:
                    exc.code = "command-failed"
            raise

    # The primary password of a host's private files (docs/SECRETS_DESIGN.md): what protects its secrets, and the
    # unlock step. The password is sent once, as {"password": TEXT} (a field the audit log leaves out), over this
    # service's HTTPS, and goes to `secrets unlock --password-stdin` there on its standard input (over SSH for
    # another host): never on a command line, in a response or in a log. Changing or removing it is the command
    # line's: it takes the current password and decrypts or rewrites everything.
    def secrets_protection(self, params, body):
        info = self.json_of(params["host"], ["secrets", "status", "--json"], 30, ok=(0,))
        if not isinstance(info, dict):
            raise Refused(502, "sandbox-ai secrets status: not understood", code="answer-unreadable",
                          params={"command": "sandbox-ai secrets status", "host": params["host"]})
        plain = info.get("plain")
        left = info.get("left")
        return {"backend": printable(str(info.get("backend")))[:32], "protection": printable(str(info.get("protection")))[:32],
                "password": info.get("password") is True, "locked": info.get("locked") if isinstance(
                    info.get("locked"), bool) else None,
                "left": left if isinstance(left, int) and not isinstance(left, bool) else None,
                "plain": len(plain) if isinstance(plain, list) else 0,
                "encrypted": info.get("encrypted") if isinstance(info.get("encrypted"), int) else 0,
                "kdf": printable(str(info["kdf"]))[:80] if info.get("kdf") else None,
                "plain_choice": info.get("plain_choice") is True}

    @staticmethod
    def primary_password(body, least=1):
        value = body.get("password")
        if not (isinstance(value, str) and least <= len(value) <= 1024 and not any(ord(c) < 32 or ord(c) == 127
                                                                                   for c in value)):
            raise Refused(400, f"the primary password is one line of {max(least, 1)}-1024 characters")
        return value

    def secrets_unlock(self, params, body):
        host, password = host_name(params["host"]), self.primary_password(body)
        args = ["secrets", "unlock", "--password-stdin"]
        if body.get("for") not in (None, ""):
            if not (isinstance(body["for"], str) and re.fullmatch(r"[1-9][0-9]{0,6}[smhd]", body["for"])):
                raise Refused(400, "for: a duration such as 30m, 8h or 2d")
            args += ["--for", body["for"]]
        wait = self.unlock_limiter.wait(host)
        if wait > 0:
            raise Refused(429, f"too many wrong primary passwords for {host}: wait {int(wait) + 1} s",
                          code="too-many-passwords", params={"host": host, "seconds": int(wait) + 1})
        status, out, err = self.run(host, args, 60, input=password + "\n")
        if status != 0 and "too many wrong passwords" in err:  # (the host's own count: its seconds as it said them)
            said = re.search(r"wait (\d{1,7}) s", err)
            raise Refused(429, printable(err.strip()[-300:]), code="too-many-passwords",
                          params={"host": host, **({"seconds": int(said.group(1))} if said else {})})
        if status != 0 and "wrong primary password" in err:
            self.unlock_limiter.failed(host)
            raise Refused(403, f"wrong primary password for the secrets of {host}", code="wrong-password",
                          params={"host": host})
        if status != 0:
            raise self.failed(host, args, status, out, err)
        self.unlock_limiter.succeeded(host)
        return {"output": printable(out.strip()[-1000:])}

    def secrets_lock(self, params, body):
        return self.done(params["host"], ["secrets", "lock"], 30)

    def secrets_password(self, params, body):
        """A first primary password for the host's private files (it encrypts what is there, and unlocks)."""
        password = self.primary_password(body, least=8)
        return self.done(params["host"], ["secrets", "password", "set", "--password-stdin"], 120,
                         input=password + "\n")

    # kits (sandbox-ai kits): every change is that command on the host, so its checks apply (a skill folder is a
    # real folder with SKILL.md, nothing followed, limits, a note when it lies where sandboxes can write; built-in
    # kits read-only); the values come after "--", never read as options
    def kits(self, params, body):
        return self.json_of(params["host"], ["kits", "list", "--json"], 60)

    def marketplaces(self, params, body):
        """Every plugin marketplace on that host (sandbox-ai plugins marketplaces --json): sandbox-ai's own, the
        kits', the plugin store's and those Claude, Codex and OpenCode know there, with each plugin's state. Read
        only: nothing is fetched or run there."""
        return self.json_of(params["host"], ["plugins", "marketplaces", "--json"], 60, ok=(0,))

    def kit_new(self, params, body):
        """{name, agents?, from?}: FROM a built-in kit (or one of yours) - the new kit starts as its copy (kits new
        --from), so a built-in kit's part can be taken out of the copy that replaces it."""
        origin = ["--from", kit_name(body.get("from"))] if body.get("from") not in (None, "") else []
        return self.done(params["host"], ["kits", "new", *kit_agents(body), *origin, "--",
                                          kit_name(body.get("name"))], 120)

    def kit_change(self, params, body):
        """add-skill {path, as?, agents?, replace?}, new-skill {skill, description?, agents?}, add-plugin {plugin, agent?,
        source?}, add-marketplace {marketplace, source, agent?}, remove-skill {skill, agents?}, remove-plugin
        {plugin, agent?}; with "create": true the kit is created first (sandbox-ai kits new), so what is added to
        a built-in kit's selection lands in a new kit of yours. enable-plugin, disable-plugin {plugin, agent?},
        remove-marketplace {marketplace, with_plugins?}, import-marketplace {marketplace, from?: claude|codex,
        with_plugins?}. The plugin and marketplace actions also take the kit "default" (the default kit, part of
        every sandbox)."""
        action = params["action"]
        if action not in KIT_ACTIONS:
            raise Refused(404, "no such action", code="no-action")
        name = params["name"] if params["name"] == "default" and action in KIT_DEFAULT_ACTIONS \
            else kit_name(params["name"])
        options, values = [], []
        if action == "add-skill":
            values = [host_path(body.get("path"), "path")]
            if body.get("as") not in (None, ""):
                options.append(f"--as={kit_name(body['as'], 'as')}")
            options += kit_agents(body)
            if body.get("replace") not in (None, False, True):
                raise Refused(400, "replace is true or false")
            if body.get("replace") is True:  # (a skill of that name in the kit: replaced after the page's question)
                options.append("--replace")
        elif action in ("new-skill", "remove-skill"):
            skill = body.get("skill")
            pattern = KIT_SKILL if action == "new-skill" else KIT_NAME
            if not (isinstance(skill, str) and pattern.fullmatch(skill)):
                raise Refused(400, "a skill's name is 1-64 lower-case letters, digits and '-'" if action == "new-skill"
                              else "no such skill")
            values = [skill]
            options += kit_agents(body)
            if action == "new-skill" and body.get("description") not in (None, ""):
                options.append(f"--description={one_line(body['description'], 'description')}")
        elif action in ("add-plugin", "remove-plugin", "enable-plugin", "disable-plugin"):
            plugin = body.get("plugin")
            if not (isinstance(plugin, str) and KIT_PLUGIN.fullmatch(plugin)):
                raise Refused(400, "a plugin is NAME@MARKETPLACE (Claude) or an npm package (OpenCode)")
            values = [plugin]
            options += kit_agents(body, many=False)
            if action == "add-plugin" and body.get("source") not in (None, ""):
                options.append(f"--source={one_line(body['source'], 'source', 2048)}")
        elif action == "add-hook":  # a hook script, a hooks.json or an OpenCode plugin module (a file on that host)
            values = [clean_path(body.get("file"), "file")]
            options += kit_agents(body)
            if body.get("as") not in (None, ""):
                if not (isinstance(body["as"], str) and HOOK_FILE.fullmatch(body["as"])):
                    raise Refused(400, "as is a file name: letters, digits, '_', '.' or '-'")
                options.append(f"--as={body['as']}")
            if body.get("event") not in (None, ""):
                if not (isinstance(body["event"], str) and HOOK_EVENT.fullmatch(body["event"])):
                    raise Refused(400, "event is a hook event: PreToolUse, PostToolUse, Stop, ...")
                options.append(f"--event={body['event']}")
            if body.get("matcher") not in (None, ""):
                options.append(f"--matcher={one_line(body['matcher'], 'matcher', 200)}")
            if body.get("timeout") not in (None, ""):
                options.append(f"--timeout={whole(body['timeout'], 'timeout', 1, 3600)}")
            if body.get("replace") not in (None, False, True):
                raise Refused(400, "replace is true or false")
            if body.get("replace") is True:  # (a hook of that name in the kit: replaced after the page's question)
                options.append("--replace")
        elif action == "remove-hook":
            hook = body.get("file")
            if not (isinstance(hook, str) and HOOK_FILE.fullmatch(hook)):
                raise Refused(400, "file is the hook's file name in the kit")
            values = [hook]
            options += kit_agents(body)
        elif action in ("remove-marketplace", "import-marketplace"):
            values = [kit_name(body.get("marketplace"), "a marketplace's name")]
            if body.get("with_plugins") not in (None, False, True):
                raise Refused(400, "with_plugins is true or false")
            if body.get("with_plugins") is True:
                options.append("--with-plugins")
            if action == "import-marketplace" and body.get("from") not in (None, ""):
                if body["from"] not in ("claude", "codex"):
                    raise Refused(400, "from is claude or codex (OpenCode has no marketplaces)")
                options.append(f"--from={body['from']}")
        else:  # add-marketplace
            values = [kit_name(body.get("marketplace"), "a marketplace's name"),
                      one_line(body.get("source"), "source", 2048)]
            options += kit_agents(body, many=False)
        if body.get("create") not in (None, False, True):
            raise Refused(400, "create is true or false")
        if body.get("create") is True and name == "default":
            raise Refused(400, "the default kit is never created here (a start, or its first change, creates it)")
        if action in KIT_NARROWS:
            confirmed(body, "kit-remove", f"{values[0]} from {name}")
        elif action in KIT_WIDENS:
            confirmed(body, "kit-add", f"{' '.join(values[:1])} to {name}")
        first = ""
        if body.get("create") is True:
            status, out, err = self.run(params["host"], ["kits", "list", "--json"], 60)
            try:
                existing = {kit.get("name") for kit in json.loads(out).get("kits", []) if kit.get("kind") == "user"}
            except (ValueError, AttributeError, RecursionError):
                existing = set()
            if name not in existing:
                first = self.done(params["host"], ["kits", "new", "--", name], 60)["output"] + "\n"
        def hook_there(status, out, err):
            # (kits add-hook: "kit NAME already has the hook FILE for AGENTS; give --replace ..." - Replace it on the
            # page, then the same with replace - dead-end R18)
            found = KIT_HOOK_THERE.search(f"{err}\n{out}") if action == "add-hook" else None
            if not found:
                return None
            return Refused(409, f"the kit {name} has a hook {found[1]} already ({found[2]})", code="hook-there",
                           params={"host": host_name(params["host"]), "kit": name, "file": found[1],
                                   "agents": found[2]})
        result = self.done(params["host"], ["kits", action, *options, "--", name, *values], 300, refusal=hook_there)
        return {"output": first + result["output"]}

    # what the agents on that host have set up themselves (sandbox-ai kits host-list, host-show: read only), and the
    # parts chosen copied into a kit or a project's memory there (host-import, with its checks: nothing followed out of
    # an agent's folder, secret-looking lines refused unless allow_secrets, hooks never imported)
    def agent_parts(self, params, body):
        return self.json_of(params["host"], ["kits", "host-list", "--json"], 150, ok=(0,))

    def agent_part(self, params, body):
        return self.json_of(params["host"], ["kits", "host-show", "--json", "--", agent_part_id(params["id"])], 150,
                            ok=(0,))

    def agent_parts_import(self, params, body):
        """{parts: [ID...], kit: NAME, new?: bool} or {parts, project: DIR}; agents?: [AGENT...], allow_secrets?: bool,
        allow_findings?: bool (the hidden-text checker's). Only the parts named are imported."""
        parts = strings(body.get("parts"), "parts", 200)
        if not parts:
            raise Refused(400, "parts: the ids of the parts chosen (nothing is imported without a choice)")
        parts = [agent_part_id(part) for part in parts]
        options = []
        if (body.get("kit") in (None, "")) == (body.get("project") in (None, "")):
            raise Refused(400, "give kit (a kit of yours) or project (a project's folder on that host)")
        for key in ("new", "allow_secrets", "allow_findings"):
            if body.get(key) not in (None, False, True):
                raise Refused(400, f"{key} is true or false")
        if body.get("kit") not in (None, ""):
            kit = kit_name(body.get("kit"))
            confirmed(body, "kit-add", f"{', '.join(parts[:3])} to {kit}")
            options += [f"--kit={kit}", *(["--new"] if body.get("new") is True else [])]
        else:
            project = clean_path(body.get("project"), "project")
            confirmed(body, "memory-add", f"{', '.join(parts[:3])} to the memory of {project}")
            options.append(f"--project={project}")
        agents = strings(body.get("agents", []), "agents", len(AGENTS))
        if not all(agent in AGENTS for agent in agents):
            raise Refused(400, "an " + agent_words())
        options += [f"--agent={agent}" for agent in dict.fromkeys(agents)]
        if body.get("allow_secrets") is True:
            options.append("--allow-secrets")
        if body.get("allow_findings") is True:
            options.append("--allow-findings")
        return self.done(params["host"], ["kits", "host-import", *options, "--", *parts], 300)

    def kit_delete(self, params, body):
        name = kit_name(params["name"])
        confirmed(body, "kit-delete", name)
        return self.done(params["host"], ["kits", "delete", "--yes", "--", name], 60)

    # approvals
    @staticmethod
    def watching(names):
        """A page asks for the questions of NAMES (every 5 s): when this machine is one of them, the service keeps
        the heartbeat of a watcher meanwhile (approvals.heartbeat), so the launcher leaves its questions to the
        page (one prompt per question); it goes stale 15 s after the last page stopped asking."""
        if module("hosts").LOCAL in names:
            web_watched()  # (kept fresh while a page asked within WEB_HOLD: a background tab, r3 M1)

    def approvals(self, params, body):
        self.watching([params["host"]])
        return self.json_of(params["host"], ["approvals", "list", "--json"], 30)

    def host_questions(self, name, state="open"):
        """NAME's questions in STATE (open; "all": also those timed out, allowed and refused - a host whose sandbox-ai
        is older than 0.1.98 lists its open ones only); a browser question of a host whose sandbox-ai is known to be
        older than 0.1.78 carries "host_too_old" (its version): it cannot be allowed without opening a browser there
        (--no-open), so the page says to update it instead of opening the link here first."""
        args = ["approvals", "list", "--json"]
        if state != "open" and not newer_needed(name, ["approvals", "list", "--state", state]):
            args += ["--state", state]
        listed = self.json_of(name, args, APPROVALS_HOST_SECONDS)
        if not isinstance(listed, list):
            raise Refused(502, f"sandbox-ai approvals on {name}: not a list of questions", code="answer-unreadable",
                          params={"command": "sandbox-ai approvals list", "host": name})
        older = newer_needed(name, ["approvals", "allow", "-", "--no-open"])
        questions = [question for question in listed if isinstance(question, dict)]
        for question in questions:
            if older and question.get("kind") == "browser":
                question["host_too_old"] = older.params["version"]
        return questions

    def all_approvals(self, params, body):
        """The open questions of every host (this machine and each of `sandbox-ai hosts`), asked at once:
        {"questions": [{"host", ...the question}], "errors": {host: why}, "age": {host: seconds}, "seen": {host:
        Unix time}}. A host that does not answer within APPROVALS_HOST_SECONDS is named in errors; the others are
        listed all the same. At most one request is in flight per host: one still asking is given with its last
        list (at most FanOut.KEEP seconds old). "age" is how long ago each host's list was read: its seconds_left
        were counted then (the page subtracts the age, so a slow host does not make the others' countdowns late).
        A damaged hosts.json is named in errors ("hosts.json"); this machine is asked all the same."""
        names, errors = host_names()
        self.watching(names)
        found = self.approvals_fanout.gather(names, APPROVALS_HOST_SECONDS)
        questions, age, seen = [], {}, {}
        for name in names:
            info = found[name]
            if "error" in info:
                errors[name] = info["error"]
                continue
            questions += [{**question, "host": name} for question in info["result"]]
            age[name] = round(info["age"], 3)
            seen[name] = round(info["seen"], 3)
        return {"questions": questions, "errors": errors, "age": age, "seen": seen}

    def all_approvals_states(self, params, body):
        """The questions of every host in every state (the Approvals page's tabs), as all_approvals gives the open ones."""
        names, errors = host_names()
        self.watching(names)
        found = self.approvals_all_fanout.gather(names, APPROVALS_HOST_SECONDS)
        questions, age, seen = [], {}, {}
        for name in names:
            info = found[name]
            if "error" in info:
                errors[name] = info["error"]
                continue
            questions += [{**question, "host": name} for question in info["result"]]
            age[name] = round(info["age"], 3)
            seen[name] = round(info["seen"], 3)
        return {"questions": questions, "errors": errors, "age": age, "seen": seen}

    def ask_again(self, params, body):
        """sandbox-ai approvals ask-again ID: what the run decided about question ID is forgotten, its next request
        asked anew (one still open says so)."""
        ident = params["id"]
        if not APPROVAL_ID.fullmatch(ident):
            raise Refused(400, "no such question", code="question-gone")
        self.approvals_all_fanout.forget(params["host"])
        return self.done(params["host"], ["approvals", "ask-again", ident], 60)

    def approval_keep(self, params, body):
        """The package guard's or the secret guard's question ID of the run {"run"} allowed in every run of its project:
        the command that question names (read on the host, never the page's: guard_allow_argv) with --project the
        folder of that run (its list entry); asked first."""
        host, ident, run = params["host"], params["id"], body.get("run")
        if not APPROVAL_ID.fullmatch(ident) or not (isinstance(run, str) and 0 < len(run) <= 128 and run.isprintable()):
            raise Refused(400, "no such question", code="question-gone")
        listed = self.json_of(host, ["approvals", "list", "--json"], 30)
        question = next((q for q in (listed if isinstance(listed, list) else []) if isinstance(q, dict)
                         and q.get("id") == ident and q.get("run") == run), None)
        if question is None:
            raise Refused(404, "that question is not open any more", code="question-gone")
        guard = question.get("package") if isinstance(question.get("package"), dict) else \
            question.get("secret") if isinstance(question.get("secret"), dict) else {}
        argv = guard_allow_argv(guard.get("allow"))
        workspace = next((entry.get("workspace") for entry in self.host_starts(host)
                          if entry.get("run") == run or entry.get("name") == run), None)
        if not (isinstance(workspace, str) and workspace.startswith("/")):
            raise Refused(409, f"the project of {printable(run)} is not known on {host}: allow it for this run",
                          code="project-unknown", params={"run": run, "host": host})
        confirmed(body, "approval-keep", f"{' '.join(argv[2:])} in every run of {workspace}")
        return self.done(host, [*argv, "--project", clean_path(workspace, "the project")], 60)

    def answer(self, params, body):
        """allow or deny a question with a scope - an open one, one nobody answered in time (still open) or one
        answered already (the run's decision changed). Answered at once, as clicked: no confirmation, not even for
        "always" (the page offers to undo it); "no_open": true allows a browser question without opening the browser
        on that host (the user opened its link)."""
        ident = params["id"]
        if not APPROVAL_ID.fullmatch(ident):
            raise Refused(400, "no such question", code="question-gone")
        decision, scope, no_open = body.get("decision"), body.get("scope"), body.get("no_open", False)
        # "all_of_kind": this answer for every question of its kind in the run (approvals allow|deny ID --all-of-kind)
        all_of_kind = body.get("all_of_kind", False)
        if not isinstance(all_of_kind, bool) or all_of_kind and scope not in (None, "run"):
            raise Refused(400, "all_of_kind is true or false, and holds for the run (scope run)")
        # With it: "host" - only the push's host (pushes@HOST: --host), "keep" - also into the project file (--keep)
        host_only, keep = body.get("host", False), body.get("keep", False)
        if not isinstance(host_only, bool) or not isinstance(keep, bool) or (host_only or keep) and not all_of_kind \
                or keep and not host_only:
            raise Refused(400, "host and keep are true or false, go with all_of_kind, and keep with host")
        name = body.get("name", False)  # a connection question's NAME, not only its address (approvals allow --name)
        # Its DOMAIN and every name below it (approvals allow --domain DOMAIN): asked first on the page (net-allow);
        # below a shared service its risk too (shared-wildcard), then sent with --yes.
        domain = body.get("domain")
        # Every port of its address (approvals allow --address: net allow --allow-net ADDRESS): asked first (net-allow)
        address = body.get("address", False)
        if decision not in ("allow", "deny"):
            raise Refused(400, "decision is allow or deny")
        if not isinstance(name, bool) or name and decision != "allow":
            raise Refused(400, "name is true or false, and only for an allow")
        # The NAME at every address for the run (approvals allow --every-address): where the question offers it.
        every_address = body.get("every_address", False)
        if not isinstance(every_address, bool) or every_address and (not name or scope not in (None, "run", "always")):
            raise Refused(400, "every_address is true or false, and goes with name for the run")
        if all_of_kind and (name or body.get("domain") is not None or body.get("no_open")):
            raise Refused(400, "all_of_kind answers a whole kind: no name, domain or no_open with it")
        if domain is not None and (not isinstance(domain, str) or not NET_HOST.fullmatch(domain) or "." not in domain
                                   or len(domain) > 253 or decision != "allow" or name or no_open):
            raise Refused(400, "domain is a domain name such as example.com, only for an allow, without name")
        if not isinstance(address, bool) or address and (decision != "allow" or name or domain is not None or all_of_kind
                                                          or no_open or scope not in (None, "run", "always")):
            raise Refused(400, "address is true or false, only for an allow for the run or always, alone")
        # Every package mirror for the run (approvals allow --mirrors): a question about one in a run with a workbench.
        mirrors = body.get("mirrors", False)
        if not isinstance(mirrors, bool) or mirrors and (decision != "allow" or name or domain is not None or address
                                                         or all_of_kind or no_open):
            raise Refused(400, "mirrors is true or false, only for an allow, alone")
        extra = ["--mirrors"] if mirrors else []
        # A lookup whose name points only at non-public addresses (the LAN, this host, a VPN): opened only once the
        # human said yes to it (approvals allow --private) - the page asks when sandbox-ai refused it (private_address).
        private = body.get("private", False)
        if not isinstance(private, bool) or private and decision != "allow":
            raise Refused(400, "private is true or false, and only for an allow")
        if private:
            confirmed(body, "net-allow", "addresses of this host, your network or a VPN for the question's sandbox")
            extra += ["--private"]
        if address:
            confirmed(body, "net-allow", "every port of the question's address for its sandbox")
            extra = ["--address"]
        if domain is not None:
            domain = domain.lower()
            confirmed(body, "net-allow", f"{domain} and every name below it for the question's sandbox")
            risk = shared_risk("*." + domain)
            if risk:
                confirmed(body, "shared-wildcard", risk[0], code="shared-wildcard",
                          params={"wildcards": "*." + domain, "suffix": risk[1]})
            extra = ["--domain", domain, *(["--yes"] if risk else [])]
        if scope not in (None, "once", "run", "always"):
            raise Refused(400, "scope is once, run or always")
        if not isinstance(no_open, bool) or no_open and decision != "allow":
            raise Refused(400, "no_open is true or false, and only for an allow")
        # "open_only": a row the page shows open - answered elsewhere meanwhile, it is not changed from here ("no open
        # question"), where that host's sandbox-ai knows --open-only (r3 M6); else the answer goes as before.
        open_only = body.get("open_only", False)
        if not isinstance(open_only, bool):
            raise Refused(400, "open_only is true or false")
        extra += ["--open-only"] if open_only and takes_open_only(params["host"]) else []
        callback = self.login_callback(params["host"], ident) if decision == "allow" and no_open else None
        self.approvals_all_fanout.forget(params["host"])  # (the page reads that host's list anew)
        # An "always" waits up to approvals.VERIFY_WAIT for the sandbox before it is remembered; the call (over ssh,
        # perhaps, with a name to resolve) must outlast that clearly, or the "always" is lost.
        result = self.done(params["host"], ["approvals", decision, ident, *(["--scope", scope] if scope else []),
                                            *(["--no-open"] if no_open else []), *(["--name"] if name else []),
                                            *(["--every-address"] if every_address else []),
                                            *(["--all-of-kind"] if all_of_kind else []),
                                            *(["--host"] if host_only else []), *(["--keep"] if keep else []),
                                            *extra],
                           module("approvals").VERIFY_WAIT + 60, refusal=private_address)
        if callback and not loopback_address(getattr(REQUEST, "address", None)):
            # The browser runs on another machine than this web interface: no catcher can start for it - the page
            # asks for the address the browser ended on and hands it over (login_callback_paste), no other login.
            result["callback"] = {"paste": True, "url": printable(callback["callback"]["url"])[:300]}
            found = module("oauth_relay").callback_target(callback["url"])
            while len(PASTED_STATES) >= 64:
                PASTED_STATES.pop(next(iter(PASTED_STATES)))
            PASTED_STATES[(host_name(params["host"]), ident)] = (found or {}).get("state")
        elif callback:
            note = self.relay_callback(params["host"], ident, callback["url"])
            result["output"] = "\n".join(part for part in (result.get("output"), note) if part)
        # Allowed, but its name does not exist: the question is closed (denied for the run) - the page says so in
        # one line, not as "allowed" (approvals.close_missing).
        closed = module("approvals").closed_note(result.get("output")) if decision == "allow" else None
        if closed:
            result["closed"] = printable(closed[:600])
        return result

    def login_callback(self, host, ident):
        """Browser question IDENT of HOST (its "url", its "callback") when it sends the browser back to the sandbox's loopback (its
        "callback": approvals list --json), else None: from the page's last read of HOST's questions, else - for a
        browser on this machine, where the catcher can start - read now (before the answer: then it is listed no
        more)."""
        cached = self.approvals_fanout.cached(host_name(host))
        listed = cached.get("result") if cached else None
        if not any(isinstance(q, dict) and q.get("id") == ident for q in listed or []):
            if not loopback_address(getattr(REQUEST, "address", None)):
                return None
            try:
                listed = self.json_of(host, ["approvals", "list", "--json"], APPROVALS_HOST_SECONDS)
            except Refused:
                return None
        for question in listed if isinstance(listed, list) else []:
            if isinstance(question, dict) and question.get("id") == ident and question.get("kind") == "browser" \
                    and isinstance(question.get("callback"), dict) and isinstance(question.get("url"), str) \
                    and isinstance(question["callback"].get("url"), str):
                return question
        return None

    def login_callback_paste(self, params, body):
        """The address the browser of another machine ended on after the login of browser question ID (its callback
        to the sandbox's loopback, which that browser cannot reach), handed to HOST's sandbox as the one request it
        is: `sandbox-ai approvals callback ID` there, which checks port and path against the question."""
        ident = params["id"]
        if not APPROVAL_ID.fullmatch(ident):
            raise Refused(400, "a question's id is 1-128 letters, digits, '_', '.', ':' or '-'")
        relay = module("oauth_relay")
        url = body.get("url")
        target = relay.loopback_callback(url)
        if target is None:
            raise Refused(400, "url is the address the browser ended on: http://127.0.0.1|localhost|[::1]:PORT/PATH")
        parts = urllib.parse.urlsplit(url)
        # The login's own state, as the catcher of a browser on this machine asks for it (the question's URL named
        # it when it was allowed from here): an address of another login is not handed over.
        state = PASTED_STATES.get((host_name(params["host"]), ident))
        if state and [v for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if k == "state"] != [state]:
            raise Refused(400, "that address is not this login's (its state differs): paste the address the browser "
                               "ended on after this login")
        shown = "[::1]" if target["host"] == "::1" else target["host"]
        request = {"method": "GET", "target": target["path"] + (f"?{parts.query}" if parts.query else ""),
                   "port": target["port"], "host": f"{shown}:{target['port']}", "headers": {}, "body": ""}
        args = ["approvals", "callback", ident]
        status, out, err = self.run(params["host"], args, 60, input=json.dumps(request))
        if status != 0:
            raise self.failed(params["host"], args, status, out, err)
        try:
            answer = json.loads((out or "").strip().splitlines()[-1])
            code = answer["status"] if isinstance(answer, dict) and isinstance(answer.get("status"), int) else None
        except (ValueError, IndexError, KeyError, RecursionError):
            code = None
        return {"ok": code is not None and code < 400, "status": code}

    def relay_callback(self, host, ident, url):
        """After "Open" of a browser question whose login returns to the sandbox's loopback: where the browser runs
        on this machine (the page's client is this machine's loopback), the one-shot catcher starts here
        (`sandbox-ai approvals relay`, forwarding to HOST's sandbox, over SSH for another host)."""
        hosts = module("hosts")
        status, out, err = self.run(hosts.LOCAL, ["approvals", "relay", ident, "--url", url,
                                                  *([] if host == hosts.LOCAL else ["--host", host])], 30)
        return printable((out or err).strip()[-600:]) or f"the callback is not relayed (exit status {status})"

    def approvals_history(self, params, body):
        """sandbox-ai approvals history [RUN]: the questions with their answers (the command's table)."""
        run = params.get("run")
        if run is not None and not CANARY_RUN.fullmatch(run):
            raise Refused(400, "a run is 1-81 letters, digits, '_', '.' or '-'")
        args = ["approvals", "history", *([run] if run else [])]
        status, out, err = self.run(params["host"], args, 60)
        if status != 0:
            raise self.failed(params["host"], args, status, out, err)
        return {"output": printable(out.strip()[-20000:])}  # the newest answers last: those are kept

    def remembered(self, params, body):
        """sandbox-ai approvals remembered --json: {project: {"hosts", "tcp", "blocked_hosts", "blocked_tcp",
        "details"}}."""
        found = self.json_of(params["host"], ["approvals", "remembered", "--json"], 30)
        if not isinstance(found, dict):
            raise Refused(502, "sandbox-ai approvals remembered: not an object", code="answer-unreadable",
                          params={"command": "sandbox-ai approvals remembered", "host": params["host"]})
        return found

    def forget(self, params, body):
        """sandbox-ai approvals forget PROJECT ENTRY: one remembered answer forgotten (asked first)."""
        project = no_dots(host_path(body.get("project"), "project"), "project")
        entry = body.get("entry")
        if not (isinstance(entry, str) and REMEMBERED_ENTRY.fullmatch(entry)):
            raise Refused(400, "entry is a host name, IP:PORT, mcp:SERVER:METHOD[@HOST], privacy:RULE@HOST or "
                               "push:RULE@REPOSITORY, as remembered lists it")
        confirmed(body, "approval-forget", f"{entry} for {project}")
        return self.done(params["host"], ["approvals", "forget", project, entry], 30)

    # the doctor and the logs
    def doctor(self, params, body):
        backend = params.get("backend")
        if backend is not None and backend not in DOCTOR_BACKENDS:
            raise Refused(400, f"the backend is {', '.join(DOCTOR_BACKENDS)}")
        return self.doctor_of(params["host"], 120, [f"--backend={backend}"] if backend else [])

    def doctor_of(self, host, timeout, extra=()):
        """`sandbox-ai doctor --json` on HOST: its list of checks; from an older sandbox-ai that answers with text
        (or has no --json yet: then its plain `doctor`), that text as one string, which the page shows as it is.
        EXTRA: --backend=BACKEND (doctor/BACKEND)."""
        status, out, err = self.run(host, ["doctor", "--json", *extra], timeout)
        try:
            results = json.loads(out)
        except (ValueError, RecursionError):
            pass
        else:
            if isinstance(results, list):  # (its fixes: what a Fix button may run there, doctor_fix_argv)
                results = [machine_fix(check) for check in results]
                DOCTOR_SEEN[host] = (time.monotonic(), results)
            return results
        if status != 0 and not out.strip() and "--json" in (err or ""):  # argparse: unrecognized arguments: --json
            status, out, err = self.run(host, ["doctor", *extra], timeout)
        text = printable(out.rstrip()[-20000:]) if out.strip() and status in (0, 1) else ""
        if not text:
            raise self.failed(host, ["doctor"], status, out, err)
        return text

    # LLM servers (sandbox-ai llm)
    def llm(self, params, body):
        return self.json_of(params["host"], ["llm", "list", "--json"], 30)

    def llm_models_of_url(self, params, body):
        """sandbox-ai wizard models --kind KIND --url URL [--ca FILE | --ca-of NAME] [--api-key-secret NAME] --json:
        what a server at that URL lists, before anything is registered (the page's "Test connection"; CA_OF: the CA
        an edited server keeps, by its name). Nothing is stored on the
        host; the key is named, never sent (the command reads that secret there), and no header secret goes with it,
        so a server that wants one of those answers as it answers an anonymous caller. The command refuses to send the
        key over plain http to a public address, as `llm add` does, unless insecure_http (confirmed as llm-insecure)."""
        kind, url = llm_kind(body.get("kind")), body.get("url")
        if not (isinstance(url, str) and LLM_URL.fullmatch(url)):
            raise Refused(400, "url is http(s)://HOST[:PORT][/PREFIX]", code="bad-url")
        args = ["wizard", "models", f"--kind={kind}", f"--url={url}"]
        if body.get("ca") not in (None, ""):
            args.append(f"--ca={clean_path(body['ca'], 'ca')}")
        elif body.get("ca_of") not in (None, ""):
            # an edited server's own CA, which the form cannot send again: named, read on that host
            if not (isinstance(body["ca_of"], str) and MCP_NAME.fullmatch(body["ca_of"])):
                raise Refused(400, "ca_of is the name of an LLM server (1-32 letters, digits, '_' or '-')")
            args.append(f"--ca-of={body['ca_of']}")
        if body.get("api_key_secret") not in (None, ""):
            args.append(f"--api-key-secret={secret_name(body['api_key_secret'])}")
            if flag(body, "insecure_http"):
                confirmed(body, "llm-insecure", printable(url)[:200])
                args.append("--insecure-http")
        if flag(body, "status"):  # what it has loaded and uses now too: {"models": [...], "status": {...}}
            args.append("--status")
        return self.json_of(params["host"], [*args, "--json"], 60)

    def llm_providers(self, params, body):
        """sandbox-ai llm providers --json on the host: OpenRouter, Mistral and Melious as presets - their URL, key
        secret, data note and what each agent can do there (ok, note or no, with the note). A host's sandbox-ai
        before 0.2.72 has none: said as host-too-old (this machine's too, which the version check does not cover)."""
        host = params["host"]
        status, out, err = self.run(host, ["llm", "providers", "--json"], 30)
        if status == 2 and re.search(r"invalid choice|unrecognized arguments", err or ""):
            raise too_old(host_name(host), None, "the cloud providers (llm providers)", CLOUD_PROVIDERS_SINCE)
        try:
            return json.loads(out)
        except (ValueError, RecursionError):
            raise self.failed(host, ["llm", "providers"], status, out, err) from None

    def add_llm(self, params, body):
        name, kind, url, model = (body.get(k) for k in ("name", "kind", "url", "model"))
        provider = body.get("provider")
        if provider not in (None, ""):
            # A cloud provider's preset: sandbox-ai fills the kind, URL, Anthropic API and key secret; a URL or secret
            # named here replaces the preset's. The kind and the Anthropic flag are the preset's, never sent.
            if not (isinstance(name, str) and name and len(name) <= 2048 and not name.startswith("-")):
                raise Refused(400, "name is needed")
            args = ["llm", "add", name, "--provider", llm_provider(provider)]
            if url not in (None, ""):
                if not (isinstance(url, str) and len(url) <= 2048 and not url.startswith("-")):
                    raise Refused(400, "url is http(s)://HOST[:PORT][/PREFIX]", code="bad-url")
                args += ["--url", url]
        else:
            if not all(isinstance(v, str) and v and len(v) <= 2048 and not v.startswith("-") for v in (name, kind, url)):
                raise Refused(400, "name, kind and url are needed")
            args = ["llm", "add", name, "--kind", kind, "--url", url]
        if isinstance(model, str) and model:
            if model.startswith("-"):
                raise Refused(400, "a model does not start with '-'")
            args += ["--model", model]
        key = body.get("api_key_secret")
        if key not in (None, ""):  # the NAME of the secret (sandbox-ai secrets there) that holds the key, never a key
            args.append(f"--api-key-secret={secret_name(key)}")
        headers = body.get("header_secrets", [])
        if not isinstance(headers, list) or len(headers) > 8:
            raise Refused(400, "header_secrets is a list of {header, secret}")
        for entry in headers:  # a header the proxy adds with a secret's value: the secret's NAME, never the value
            if not (isinstance(entry, dict) and set(entry) <= {"header", "secret"} and isinstance(entry.get("header"), str)
                    and HEADER_NAME.fullmatch(entry["header"])):
                raise Refused(400, "a header secret is {header: NAME, secret: SECRET}")
            args.append(f"--header-secret={entry['header']}={secret_name(entry.get('secret'))}")
        if body.get("ca") not in (None, ""):
            args.append(f"--ca={clean_path(body['ca'], 'ca')}")
        if body.get("vpn") not in (None, ""):
            args.append(f"--vpn={vpn_name(body['vpn'])}")
        if flag(body, "anthropic") and provider in (None, ""):
            args.append("--anthropic")
        translate = body.get("translate")
        if translate not in (None, ""):  # how Claude Code's and Codex's APIs reach the server (llm add --translate)
            if translate not in ("auto", "always", "never"):
                raise Refused(400, "translate is auto, always or never")
            args.append(f"--translate={translate}")
        memory = body.get("memory_gb")
        if memory not in (None, ""):  # the server's memory for what fits it (0: forgotten)
            if isinstance(memory, bool) or not isinstance(memory, (int, float)) or not (memory == 0 or
                                                                                        1 <= memory <= 65536):
                raise Refused(400, "memory_gb is the server's memory in GB, 1 to 65536 (0 forgets it)")
            args.append(f"--memory={memory:g}")
        if flag(body, "replace"):
            confirmed(body, "llm-replace", printable(name)[:64])
            args.append("--replace")
        if flag(body, "insecure_http"):
            confirmed(body, "llm-insecure", f"{name} at {printable(url)[:200]}")
            args.append("--insecure-http")
        return self.done(params["host"], args, 60)

    def llm_status(self, params, body):
        """sandbox-ai llm status [NAME] --json on the host: what each server (or NAME) has loaded and uses now, as its
        API reports it. It says 1 when a server did not answer and prints the JSON all the same: that JSON counts."""
        name = params.get("name")
        if name is not None and (name.startswith("-") or not MCP_NAME.fullmatch(name)):
            raise Refused(400, "no such server", code="no-server")
        return self.json_of(params["host"], ["llm", "status", *([name] if name else []), "--json"], 60)

    def llm_recommend(self, params, body):
        """sandbox-ai llm recommend --json on the host: per use case of the local-model research its best tested
        choice from the models of that host's servers (what is loaded, what fits), else the nearest, with why; every
        server asked once (a few seconds each)."""
        return self.json_of(params["host"], ["llm", "recommend", "--json"], 120, ok=(0,))

    def llm_models(self, params, body):
        if params["name"].startswith("-"):
            raise Refused(400, "no such server", code="no-server")
        return self.json_of(params["host"], ["llm", "models", params["name"], "--json"], 60)

    def check_llm(self, params, body):
        name = params["name"]
        agent = body.get("agent")
        if agent not in (None, *AGENTS) or name.startswith("-"):
            raise Refused(400, agent_words())
        status, out, err = self.run(params["host"], ["llm", "check", name, *(["--agent", agent] if agent else [])],
                                    90)
        return {"ok": status == 0, "output": printable((out + err).strip()[-4000:])}

    def share_llm(self, params, body):
        """For all hosts: {"shared": true, "key_to": [HOST]} runs `llm share NAME --key-to HOST,...` (none: --no-key)
        on the host - the entry copied to every host of its sandbox-ai hosts, the key only to KEY_TO -, {"shared":
        false} `llm unshare NAME` (llm-unshare, confirmed first). A host that gets the key and did not have it from
        this share before (llm show --json says whom it goes to now; not read for a confirmed request) is confirmed
        first (llm-share-key). Answers
        {"ok", "output"}: a host that did not answer is said in the output, the share stands."""
        name = params["name"]
        if name.startswith("-") or not MCP_NAME.fullmatch(name):
            raise Refused(400, "no such server", code="no-server")
        shared = body.get("shared")
        if not isinstance(shared, bool):
            raise Refused(400, "shared is true or false")
        if not shared:
            confirmed(body, "llm-unshare", printable(name)[:64])
            args = ["llm", "unshare", name]
        else:
            hosts = module("hosts")
            key_to = body.get("key_to", [])
            if not isinstance(key_to, list) or len(key_to) > 64 or any(
                    not (isinstance(h, str) and hosts.NAME.fullmatch(h)) or h == hosts.LOCAL for h in key_to):
                raise Refused(400, "key_to is a list of hosts of that host's sandbox-ai hosts")
            key_to = sorted(set(key_to))
            before = []
            if key_to and body.get("confirm") is not True:  # (confirmed: whoever gets it now was asked about)
                status, out, _ = self.run(params["host"], ["llm", "show", name, "--json"], 30)
                with contextlib.suppress(ValueError, TypeError, AttributeError):
                    before = list((json.loads(out).get("shared") or {}).get("key_to") or []) if status == 0 else []
            new = [h for h in key_to if h not in before]
            if new:
                confirmed(body, "llm-share-key", f"{printable(name)[:64]} to {', '.join(new)}")
            args = ["llm", "share", name, *(["--key-to", ",".join(key_to)] if key_to else ["--no-key"])]
        status, out, err = self.run(params["host"], args, 600)
        if status != 0 and not out.strip():
            raise self.failed(params["host"], args, status, out, err)
        return {"ok": status == 0, "output": printable((out + err).strip()[-4000:])}

    def remove_llm(self, params, body):
        if params["name"].startswith("-"):
            raise Refused(400, "no such server", code="no-server")
        confirmed(body, "llm-remove", printable(params["name"])[:64])
        return self.done(params["host"], ["llm", "remove", params["name"]], 30)

    # sandbox-ai's defaults (defaults.json) on the host: the agents' telemetry, the mode, canaries
    def defaults(self, params, body):
        return self.json_of(params["host"], ["defaults", "show", "--json"], 30)

    def set_default(self, params, body):
        """defaults set KEY VALUE (as JSON) or unset KEY (null), for the keys the launcher knows (DEFAULT_KEYS; any
        other is refused). Any step down in protection from what `defaults show` says on that host now (read first,
        unless the request is confirmed) needs {"confirm": true}: the mode (MODE_ORDER), the agents' telemetry
        (TELEMETRY_ORDER), fewer canary categories (false, [] or ["none"]: no canary files; the categories are the
        host's own), a keep_days lower than now or one where there was none (kept starts are removed sooner), more
        preset directories (they change what a start reads), another subnet. Unset is a change to sandbox-ai's own
        default, compared the same way."""
        key, value = body.get("key"), body.get("value")
        if key not in DEFAULT_KEYS:
            raise Refused(400, f"no such key: the keys are {', '.join(DEFAULT_KEYS)}")
        if key == "decide" and value is not None:  # (a host that cannot take it is told to update before anything is asked)
            old = newer_needed(params["host"], ["defaults", "set", "decide", json.dumps(value)])
            if old is not None:
                raise old
        if key == "canaries" and value is not None and not (
                value is False or isinstance(value, str)
                or isinstance(value, list) and all(isinstance(item, str) for item in value)):
            raise Refused(400, "canaries is false, a list of categories, all or none")
        if key == "telemetry" and value is not None and value not in TELEMETRY_ORDER:
            raise Refused(400, "telemetry is off or strict: the agents' telemetry is always off (there is no on)")
        if key == "redact_activity" and value is not None and not isinstance(value, bool):
            raise Refused(400, "redact_activity is true or false (true: the records of the connection log, the LLM "
                               "traffic, the MCP calls, the processes and the Activity are redacted; false, the "
                               "default: they keep what the agent sent and received)")
        if key == "pentest_profile" and value is not None and not (
                isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._:()+-]{0,59}", value)):
            raise Refused(400, "pentest_profile is the name of a pentest profile (sandbox-ai approvals profiles list): "
                               "letters, digits, spaces and . _ : ( ) + -")
        if key == "usage_limits" and value is not None:
            try:  # (the launcher's own check: an object it refuses would stop every start there)
                module("limits").check_setting(value, "usage_limits")
            except ValueError as exc:
                raise Refused(400, str(exc)) from None
        if key == "response_body_limit" and value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 65536):
            raise Refused(400, "response_body_limit is a number of KiB, 1 to 65536 (the answer body the connection log "
                               "keeps of each request; the default 512)")
        if key == "tcp_capture_limit" and value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 65536):
            raise Refused(400, "tcp_capture_limit is a number of KiB, 0 to 65536 (what the proxy keeps of each direction "
                               "of a connection that is no HTTP; 0: nothing; the default 256)")
        if key in ("response_media", "tls_debug") and value is not None and not isinstance(value, bool):
            raise Refused(400, f"{key} is true or false (response_media: true stores images, video and audio answers in "
                               "the connection log, false - the default - keeps only their type, size and SHA-256; "
                               "tls_debug: true adds the TLS proxy's debug record to the log, false - the default - "
                               "none)")
        if key == "hide_secrets" and value is not None and not isinstance(value, bool):
            raise Refused(400, "hide_secrets is true or false (true: logins and keys are left out of the file views)")
        if key == "prune_caches" and value is not None and not isinstance(value, bool):
            raise Refused(400, "prune_caches is true or false (false: the download caches of a kept HOME are not "
                               "dropped by themselves)")
        if key == "instructions" and value is not None and not (
                isinstance(value, str) and value.strip() and len(value) <= 4096):
            raise Refused(400, "instructions is the name of a prompt of the library (sandbox-ai prompts list) or the "
                               "absolute path of a .md file")
        if key == "agent_intro" and value is not None and not isinstance(value, bool):
            raise Refused(400, "agent_intro is true or false (false: a start tells its agent nothing about what its "
                               "sandbox has)")
        if key == "name_style" and value is not None and value not in NAME_STYLES:
            raise Refused(400, f"name_style is {' or '.join(NAME_STYLES)}")
        if key == "desktop_notifications" and value is not None and value not in DESKTOP_NOTIFICATIONS:
            raise Refused(400, f"desktop_notifications is {', '.join(DESKTOP_NOTIFICATIONS)}")
        if key == "llm_traffic" and value is not None and value not in LLM_TRAFFIC_MODES:
            raise Refused(400, f"llm_traffic is {', '.join(LLM_TRAFFIC_MODES)}")
        if key == "llm_traffic_limit" and value is not None and not (
                isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 64):
            raise Refused(400, "llm_traffic_limit is a number of MiB from 1 to 64")
        if key == "pcap_limit" and value is not None and not (
                isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 1 << 20):
            raise Refused(400, "pcap_limit is a number of MiB from 1 to 1048576 (the pcap service's files together)")
        if key == "budget" and value is not None and not (
                isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1_000_000):
            raise Refused(400, "budget is a number of USD from 0 to 1000000 (a start's --budget; sandbox-ai spend)")
        if key == "login" and value is not None and not all(
                isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,31}", name) and ".." not in name
                for name in (value.values() if isinstance(value, dict) else [value])):
            raise Refused(400, "login is a login name (sandbox-ai login AGENT --name NAME), or {\"AGENT\": \"NAME\"}")
        if key == "file_reads" and value is not None and value not in FILE_READS:
            raise Refused(400, f"file_reads is {', '.join(FILE_READS)}")
        if key == "connection_bodies" and value is not None and value not in CONNECTION_BODIES:
            raise Refused(400, f"connection_bodies is {' or '.join(CONNECTION_BODIES)}")
        if key == "fix_questions" and value is not None and value not in FIX_QUESTIONS:
            raise Refused(400, f"fix_questions is {' or '.join(FIX_QUESTIONS)}")
        if key == "privacy_writes" and value is not None and value not in PRIVACY_WRITES:
            raise Refused(400, f"privacy_writes is {' or '.join(PRIVACY_WRITES)}")
        if key == "address_by_name" and value is not None and value not in ADDRESS_BY_NAME:
            raise Refused(400, f"address_by_name is {' or '.join(ADDRESS_BY_NAME)}")
        if key == "mcp_egress_default" and value is not None and value not in MCP_EGRESS_DEFAULTS:
            raise Refused(400, f"mcp_egress_default is {' or '.join(MCP_EGRESS_DEFAULTS)}")
        if key == "mcp_tls_check" and value is not None and not isinstance(value, bool):
            raise Refused(400, "mcp_tls_check is true or false (true: an egress-all MCP server's TLS connections must "
                               "name a host its session allows)")
        if key == "packages_sync" and value is not None and value not in PACKAGES_SYNC:
            raise Refused(400, f"packages_sync is {' or '.join(PACKAGES_SYNC)}")
        if key == "images_refresh" and value is not None and value not in IMAGES_REFRESH:
            raise Refused(400, f"images_refresh is {' or '.join(IMAGES_REFRESH)}")
        if key == "keep_at_stop" and value is not None and value not in KEEP_AT_STOP:
            raise Refused(400, f"keep_at_stop is {', '.join(KEEP_AT_STOP)}")
        if key == "again_at_resume" and value is not None and value not in AGAIN_AT_RESUME:
            raise Refused(400, f"again_at_resume is {', '.join(AGAIN_AT_RESUME)}")
        if key == "ask_timeout" and value is not None and not (
                isinstance(value, int) and not isinstance(value, bool) and 5 <= value <= 3600):
            raise Refused(400, "ask_timeout is a number of seconds from 5 to 3600")
        if key == "loop_guard" and value is not None:
            # The launcher's own check (llm.check_loop): a value it refuses would stop every start on that host.
            try:
                module("llm").check_loop(value, "the default")
            except (ValueError, TypeError, AttributeError) as exc:
                raise Refused(400, str(exc) if "loop_guard" in str(exc) else f"loop_guard: {exc}") from None
        if key.startswith("checkpoint_") and value is not None:
            # The launcher's own check (checkpoints.check_setting): a value it refuses would stop every start there.
            try:
                module("checkpoints").check_setting(key, value, "the default")
            except ValueError as exc:
                raise Refused(400, str(exc)) from None
        if key == "checkpoint_start" and value is False:  # no checkpoint at a start: what an agent does stays
            confirmed(body, "defaults-lower", "checkpoint_start false: no checkpoint of the workspaces when a start "
                                              "begins (an agent's changes cannot be undone)")
        if key.startswith("storage_") and value is not None:
            # The launcher's own check (storage.check_value): a value it refuses would stop every start there.
            why = module("storage").check_value(key, value)
            if why:
                raise Refused(400, why)
        if key in OUTDATED_KEYS.values() and value is not None:
            if value not in OUTDATED_MODES:
                raise Refused(400, f"{key} is {', '.join(OUTDATED_MODES)}")
            if value == "auto":  # (it takes updates by itself: asked as /outdated-mode asks it)
                confirmed(body, "outdated-mode", f"{key} auto")
        if key == "safeguard_mute" and value is not None and not (
                isinstance(value, list) and all(isinstance(item, str) for item in value)):
            raise Refused(400, "safeguard_mute is a list of kinds (sandbox-ai safeguards kinds)")
        # How starts are named, which safeguard warnings pop up and how a local model is kept from looping protect
        # nothing (the safeguards still refuse, and every record stays listed): no step down to confirm. Fewer desktop
        # notifications are one (lowered_default): "none" silences a canary's alarm while the app is closed.
        # (agent_intro: telling the agent what its sandbox has, or not, opens and closes nothing)
        # (hide_secrets: hiding logins and keys in the file views protects; listing them again, the default, shows a
        # file's name, size and date only - its text is asked for each time: nothing to confirm either way)
        # (the storage settings: when the check runs, what it says, and its rules - each opt-in, each action of a
        # rule logged and said: no protection lowered)
        # (pentest_profile: the profile every start applies - allowing everything is one step, the user's rule for the
        # pentest profiles: no question; the administrator's forbid_decide still holds at the start)
        # (decide: an allow there is the human's own choice, the same step as the default pentest profile - no
        # nanny, the user 2026-12-12: no question; the answer carries a "note" that says what it loosens)
        if body.get("confirm") is not True and key not in ("name_style", "safeguard_mute", "loop_guard",
                                                           "hide_secrets", "agent_intro", "prune_caches",
                                                           "redact_activity", "usage_limits",
                                                           "response_body_limit", "response_media",
                                                           "tls_debug", "tcp_capture_limit", "pentest_profile", "instructions", "decide",
                                                           "mcp_egress_default", "mcp_tls_check") \
                and not key.startswith("storage_"):
            weakest = {"mode": MODE_ORDER[0]}.get(key)
            if weakest is not None and value == weakest or key == "canaries" and no_canaries(value):
                confirmed(body, "defaults-lower", f"{key} {json.dumps(value)}")  # the weakest there is: not read first
            lowered = self.lowered_default(params["host"], key, value)
            if lowered:
                confirmed(body, "defaults-lower", lowered)
        # (mcp_egress_default internet: your own choice, said with its warning and not asked - no nanny; the check:
        # nothing to say either way)
        loosens = self.lowered_default(params["host"], key, value) if key in ("decide", "mcp_egress_default") else None
        if value is None:
            result = self.done(params["host"], ["defaults", "unset", key], 30)
        else:
            result = self.done(params["host"], ["defaults", "set", key, json.dumps(value)], 30)
        if loosens:
            result["note"] = loosens  # (said, not asked)
        return result
