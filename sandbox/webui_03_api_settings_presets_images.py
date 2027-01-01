# Part 3 of 5 of sandbox/webui.py: not a module. webui.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of webui.py.
class ApiSettings:
    """Api's actions on defaults, trust, MCP servers, schedules, logins, presets, teams and images (Api inherits them: webui_04_api_starts_agents.py)."""

    def lowered_default(self, host, key, value):
        """Words for how VALUE (None: the default again) lowers KEY from what that host has now, or None."""
        try:
            shown = self.json_of(host, ["defaults", "show", "--json"], 30)
        except Refused as exc:
            return f"{key}: the current value could not be read ({exc})"
        shown = shown if isinstance(shown, dict) else {}
        values = shown.get("values") if isinstance(shown.get("values"), dict) else {}
        if key == "canaries":
            canary = module("canary")
            listed = lambda v: isinstance(v, list) and all(isinstance(item, str) for item in v)  # noqa: E731
            categories = shown["canary_categories"] if listed(shown.get("canary_categories")) and \
                shown["canary_categories"] else list(canary.CATEGORIES)
            default = shown["canary_default"] if listed(shown.get("canary_default")) else \
                list(canary.DEFAULT_CATEGORIES)
            try:
                before = canary_set(values.get("canaries", default), categories)
            except Refused:
                before = set(categories)  # unreadable now: every category counts as planted
            after = canary_set(default if value is None else value, categories)
            fewer = sorted(before - after)
            if not fewer:
                return None
            return ("canaries: no canary files at all" if not after else
                    f"canaries: no {' and '.join(fewer)} canary files any more")
        before = values.get(key)
        if key == "keep_days":
            # Without keep_days the stopped kept starts unused for 90 days go (sandbox-ai gc and its daily pass:
            # starts.DEFAULT_KEEP_DAYS); 0: never. Removed sooner, or at all where they never were, lowers it.
            def effective(days):
                if isinstance(days, bool) or not isinstance(days, int) or days < 0:
                    return 90
                return None if days == 0 else days
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)
                                      or not 0 <= value <= 36500):
                raise Refused(400, "keep_days is a whole number of days (1-36500), or 0: kept starts never expire")
            after, now_ = effective(value), effective(before)
            if after is None or (now_ is not None and after >= now_):
                return None
            shown = f"keep_days {value}" if value is not None else "no keep_days (the default: 90 days)"
            return (f"{shown}: kept starts unused for {after} days are removed" + (" (they never are now)"
                    if now_ is None else f", sooner than now ({now_} days)"))
        if key == "package_min_age_days":
            # The package guard asks before a download of a version younger than this (runtime.PACKAGE_DEFAULTS: 14
            # days without the key; 0: no age check). Fewer days, or none, lowers it.
            def asked_below(days):
                return 14 if isinstance(days, bool) or not isinstance(days, int) or not 0 <= days <= 3650 else days
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)
                                      or not 0 <= value <= 3650):
                raise Refused(400, "package_min_age_days is a whole number of days (0-3650); 0: no age check")
            after, now_ = asked_below(value), asked_below(before)
            if after >= now_:
                return None
            shown = f"package_min_age_days {value}" if value is not None else \
                "no package_min_age_days (the default: 14 days)"
            return (f"{shown}: the package guard " + ("no longer asks about young package versions at all"
                    if after == 0 else f"asks only about package versions younger than {after} days")
                    + f" (now: {now_} days)")
        if key == "decide":
            # One decision per kind of question (--decide): an "allow" that was not there lowers it - every young
            # package, every new package or every push with warnings then passes without a question.
            # (pushes@HOST, a DNS name in lower case, is pushes for one host and the names below it)
            known = module("runtime").decide_known
            if value is not None and (not isinstance(value, dict) or any(not known(k) for k in value) or
                                      any(v not in ("ask", "allow", "deny") for v in value.values())):
                raise Refused(400, "decide is an object of young-packages, new-packages, pushes and pushes@HOST (a "
                                   "DNS name in lower case), each ask, allow or deny")
            was = before if isinstance(before, dict) else {}
            opened = [k for k in (value or {}) if value[k] == "allow" and was.get(k) != "allow"]
            if not opened:
                return None
            return ("decide allow: " + ", ".join(opened) + " pass without a question in every start (each recorded)")
        if key == "packages_sync":
            # off: the copy of the known malicious packages is no longer built or refreshed by itself - it ages
            if value == "off" and before != "off":
                return ("packages_sync off: the copy of the known malicious packages is no longer built at the "
                        "installation nor refreshed once a day; it ages until sandbox-ai packages update")
            return None
        if key == "address_by_name":
            # follow (the default) or verified after ask: an address of a released name passes, no more asked about
            if value in (None, "follow") and before in ("ask", "verified"):
                return ("address_by_name follow: a name you allowed opens every address it points to, on the ports you "
                        "allowed it for (a private address only for a name you gave yourself), without a question")
            if value == "verified" and before == "ask":
                return ("address_by_name verified: an address nobody released passes for a released name once the "
                        "name is proven there, without a question")
            return None
        if key == "mcp_egress_default":
            # internet: an egress-all MCP server reaches the whole public internet, not only what its session may reach
            if value == "internet" and before != "internet":
                return ("mcp_egress_default internet: an MCP server of the network egress-all reaches the whole public "
                        "internet, whatever its session's allow-list says (a server set to session keeps to its "
                        "session); running ones follow at their next connection")
            return None
        if key == "privacy_writes":
            # publish: warnings in the agents' other writes are only logged, no more asked about
            if value == "publish" and before != "publish":
                return ("privacy_writes publish: privacy warnings in writes that are no publishing endpoint's are only "
                        "logged, no longer asked about")
            return None
        if key == "dns_lists":
            # false: no DNS blocklist in a start without --dns-lists, whatever is ticked; a list of ids: those instead
            if value is not None and not (value is False or (isinstance(value, list) and len(value) <= 200 and all(
                    isinstance(item, str) and DNS_LIST_ID.fullmatch(item) for item in value))):
                raise Refused(400, "dns_lists is false (none) or a list of list ids (sandbox-ai dns-lists catalog)")
            if value is False and before is not False:
                return "dns_lists false: a start without --dns-lists enforces no DNS blocklist, whatever you ticked"
            if isinstance(value, list) and before is not False and (
                    not isinstance(before, list) or set(before) - set(value)):
                return "dns_lists: a start without --dns-lists enforces only those lists, not the ones you ticked"
            return None
        if key == "privacy_rules":
            # Your own privacy rules gone, or another folder in their place: the privacy check may find less.
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise Refused(400, "privacy_rules is the absolute path of a folder with your own privacy rules")
            if isinstance(before, str) and before and value != before:
                return (f"privacy_rules {value}: the privacy check uses those rules instead of {before}" if value else
                        f"no privacy_rules: the privacy check no longer uses your own rules in {before}")
            return None
        if key == "log_days":
            # Without log_days the logs older than 30 days go (sandbox-ai gc and its daily pass: statedirs.LOG_DAYS);
            # 0: never. Removed sooner, or at all where they never were, lowers it.
            def kept_for(days):
                if isinstance(days, bool) or not isinstance(days, int) or days < 0:
                    return 30
                return None if days == 0 else days
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)
                                      or not 0 <= value <= 36500):
                raise Refused(400, "log_days is a whole number of days (1-36500), or 0: logs are never removed by age")
            after, now_ = kept_for(value), kept_for(before)
            if after is None or (now_ is not None and after >= now_):
                return None
            shown = f"log_days {value}" if value is not None else "no log_days (the default: 30 days)"
            return (f"{shown}: logs older than {after} days are removed" + (" (they never are now)"
                    if now_ is None else f", sooner than now ({now_} days)"))
        if key == "preset_dirs":
            if value is None:
                return None  # fewer places presets are read from
            if not (isinstance(value, list) and all(isinstance(item, str) for item in value)):
                raise Refused(400, "preset_dirs is a list of directories")
            kept = set(before) if isinstance(before, list) else set()
            added = [item for item in value if item not in kept]
            if added:
                return f"preset_dirs: later starts read presets from {', '.join(added)} too"
            return None
        if key == "desktop_notifications":
            # all > alarms (only a canary's alarm) > none (not even that), as the launchers read it (approvals.shows)
            now = before if before in DESKTOP_NOTIFICATIONS else "all"
            after = "all" if value is None else value
            if DESKTOP_NOTIFICATIONS.index(after) <= DESKTOP_NOTIFICATIONS.index(now):
                return None
            return (f"desktop_notifications {after} instead of {now}: " + (
                "the launchers show nothing on that host's desktop while its app is closed, not even a canary's "
                "alarm" if after == "none" else "only a canary's alarm is shown on that host's desktop while its "
                "app is closed, no question or safeguard"))
        if key == "again_at_resume":
            # yes: what the last run released for the run is released again at every resume without a question
            if value == "yes" and before != "yes":
                return ("again_at_resume yes: at every resume on that host, what the session's last run released for "
                        "the run (hosts, addresses, ports) is released again without a question")
            return None
        if key == "keep_at_stop":
            # save: what a run got is written into its project file at every stop without a question (later starts of
            # that project get it); ask and off write nothing unasked
            if value == "save" and before != "save":
                return ("keep_at_stop save: at every stop on that host, what the run got (hosts allowed, folders, "
                        "devices, MCP servers ...) is saved into its project file without a question")
            return None
        if key in ("file_reads", "connection_bodies", "ask_timeout", "fix_questions"):
            # what the logs keep of reads and downloads, how what a start lacks is asked about (asked either way):
            return None  # no protection either way (all checked above)
        if key.startswith("checkpoint_"):
            return None  # the checkpoints' timing and limits (checked above; turning them off is asked above)
        if key in ("subnet", "subnet6"):
            if value == before:
                return None
            return f"{key}: the network of every later start changes ({json.dumps(before)} -> {json.dumps(value)})"
        order = MODE_ORDER if key == "mode" else TELEMETRY_ORDER
        default = DEFAULT_MODE if key == "mode" else DEFAULT_TELEMETRY
        before, after = values.get(key, default), default if value is None else value
        if key == "telemetry" and before == "on":  # gone since 0.1.95: the launcher ignores it, so it is off
            before = "off"
        if after not in order:
            raise Refused(400, f"{key} is one of {', '.join(order)}")
        if before not in order:
            return f"{key} {after}: the current value is not one of {', '.join(order)}"
        if order.index(after) < order.index(before):
            return f"{key} {after} instead of {before}"
        return None


    # --- the parity actions: every one is the CLI command of the same name on that host --------------------------

    def checked(self, host, args, timeout=60):
        """{"ok": exit status 0, "output"}: a check whose failure is its answer (a missing secret, a preset that
        lacks a value), not an error of the page."""
        status, out, err = self.run(host, args, timeout)
        return {"ok": status == 0, "output": printable((out + err).strip()[-8000:])}

    # project configurations (sandbox-ai wizard trust): trusted exactly as reviewed, by the digest of what was shown
    def projects(self, params, body):
        """sandbox-ai wizard trust --list --json: [{"path", "digest", "state": trusted|changed|missing|unreadable}]."""
        return self.json_of(params["host"], ["wizard", "trust", "--list", "--json"], 30)

    def project_review(self, params, body):
        """sandbox-ai wizard trust PATH --show --json: {"path", "digest", "document", "trusted", "problem"}; nothing
        is trusted. With "marks": what in the document weakens the sandbox (project_marks), for the page to mark."""
        path = clean_path(body.get("path"), "path")
        shown = self.json_of(params["host"], ["wizard", "trust", path, "--show", "--json"], 30)
        if isinstance(shown, dict) and isinstance(shown.get("document"), dict):
            shown["marks"] = self.project_marks(params["host"], shown["document"])
        return shown

    def project_marks(self, host, document):
        """What in the project file DOCUMENT weakens the sandbox, as the launcher judges it (modes.project_marks:
        options read as the launcher reads them, short forms too, every extra workspace and agent argument), measured
        against the security mode and canaries of HOST's defaults (sandbox-ai's own when that host does not say)."""
        try:
            data = self.json_of(host, ["defaults", "show", "--json"], 30)
        except Exception:  # noqa: BLE001 - not answered: measured against sandbox-ai's own defaults
            data = {}
        values = data.get("values") if isinstance(data, dict) and isinstance(data.get("values"), dict) else {}
        launcher = module("agent_sandbox")
        return launcher.MODES.project_marks(launcher, document, {k: values[k] for k in ("mode", "canaries")
                                                                 if k in values})

    def project_trust(self, params, body):
        """sandbox-ai wizard trust PATH --digest SHA256: trusted only if the file is exactly what was reviewed."""
        path, digest = clean_path(body.get("path"), "path"), body.get("digest")
        if not (isinstance(digest, str) and SHA256.fullmatch(digest)):
            raise Refused(400, "digest is the SHA-256 of what was reviewed (64 hex digits)")
        confirmed(body, "project-trust", path)
        return self.done(params["host"], ["wizard", "trust", path, f"--digest={digest}"], 30)

    def project_forget(self, params, body):
        path = clean_path(body.get("path"), "path")
        confirmed(body, "project-forget", path)
        return self.done(params["host"], ["wizard", "forget", path], 30)

    def supply_chain(self, params, body):
        """sandbox-ai supply-chain check PATH --json --fail-on never [--online] on the host: {"path"} of the project's
        folder there, the answer cleaned (clean_supply_chain). Offline it reads files on the host only. {"online":
        true} also sends the packages' names and versions to their registries and to osv.dev, so it needs the
        confirmation (supply-chain-online). Exit status 1 (a finding at the fail level) still has its JSON."""
        host, path = params["host"], clean_path(body.get("path"), "path")
        online = body.get("online", False)
        if not isinstance(online, bool):
            raise Refused(400, "online is true or false")
        if online:
            confirmed(body, "supply-chain-online", path)
        args = ["supply-chain", "check", path, "--json", "--fail-on", "never", *(["--online"] if online else [])]
        with self.supply_lock:  # (each check reads a whole project: many at once would exhaust the host)
            if host in self.supplying:
                raise Refused(409, f"a supply-chain check runs on {host} already: wait for its end", code="busy",
                              params={"host": host})
            self.supplying.add(host)
        try:
            status, out, err = self.run(host, args, 420 if online else 180)
        finally:
            with self.supply_lock:
                self.supplying.discard(host)
        if status == 2 and re.search(r"invalid choice", err or ""):  # (this machine's too: no host to ask the version of)
            raise too_old(host, None, "the supply-chain check (sandbox-ai supply-chain check)", SUPPLY_CHAIN_SINCE)
        if status not in (0, 1):
            raise self.failed(host, args, status, out, err)
        try:
            data = json.loads(out)
        except (ValueError, RecursionError):
            raise self.failed(host, args, status, out, err) from None
        return clean_supply_chain(data)

    # MCP servers (sandbox-ai mcp)
    def mcp_list(self, params, body):
        """sandbox-ai mcp list --json: every defined server, running or not, with the starts it serves."""
        return self.json_of(params["host"], ["mcp", "list", "--json"], 60)

    @staticmethod
    def mcp_server(value):
        if not (isinstance(value, str) and MCP_NAME.fullmatch(value)):
            raise Refused(400, "an MCP server's name is 1-32 letters, digits, '_' or '-', starting with a letter or "
                               "digit")
        return value

    def mcp_start(self, params, body):
        """sandbox-ai mcp start NAME [--backend B] [--vpn PROFILE] [--for START [--restart] --json]: with a start it
        is attached to it as well (asked first: mcp-attach, or mcp-restart with restart)."""
        name = self.mcp_server(params["name"])
        args = ["mcp", "start"]
        backend = body.get("backend")
        if backend not in (None, "", "podman", "bwrap"):
            raise Refused(400, "backend is podman or bwrap")
        args += [f"--backend={backend}"] if backend else []
        if body.get("vpn") not in (None, ""):
            args.append(f"--vpn={vpn_name(body['vpn'])}")
        restart = flag(body, "restart")
        if body.get("for") not in (None, ""):
            start = start_name(body["for"])
            confirmed(body, "mcp-restart" if restart else "mcp-attach", f"{name} to {start}")
            # (its refusal with its fixes, offered on the page - never a line to copy: dead-end round R01)
            return self.answered(self.live_json, params["host"], [*args, f"--for={start}", "--json",
                                                                 *(["--restart"] if restart else []),
                                                                 *restart_words(body, restart), name], 300)
        if restart:
            raise Refused(400, "restart goes with for (a start)")
        restart_words(body, False)  # (an answer to a restart's question, without a start to restart: refused)
        try:  # (--json: its refusal with its fixes, offered on the page - dead-end round R01)
            return self.live_json(params["host"], [*args, "--json", name], 300)
        except Refused as exc:
            if "--json go with --for START" not in str(exc):
                raise
            return self.done(params["host"], [*args, name], 300)  # (a host before 0.2.91: --json only with --for)

    def mcp_copy(self, params, body):
        """sandbox-ai mcp copy NAME... --from HOST --to THIS --json, run on the service's machine (it reaches both
        hosts): {"dry_run": true} checks (what is copied, changed, and what this host cannot take as it is: nothing
        written), else asked first (mcp-copy). The choices that resolve what the check said: "as" (one server), "paths"
        ({OLD: NEW}), "drop_paths", "secrets_later", "pull_image" or "copy_image", "no_vpn", "current_pin",
        "unsigned", "replace", and "attach": a running start of this host to attach them to now."""
        target = host_name(params["host"])
        source = host_name(body.get("from"))
        if source == target:
            raise Refused(400, "copy from another host: from and to are the same")
        names = strings(body.get("names"), "names", 16)
        if not names or not all(MCP_NAME.fullmatch(name) for name in names):
            raise Refused(400, "names: the servers to copy (1-32 letters, digits, '_' or '-' each)")
        flags = ("dry_run", "secrets_later", "pull_image", "copy_image", "no_vpn", "current_pin", "unsigned", "replace")
        if not all(isinstance(body.get(key, False), bool) for key in flags):
            raise Refused(400, f"{', '.join(flags)} are true or false")
        if body.get("pull_image") and body.get("copy_image"):
            raise Refused(400, "pull_image or copy_image: one of them")
        args = ["mcp", "copy", *dict.fromkeys(names), "--from", source, "--to", target, "--json"]
        if body.get("as") not in (None, ""):
            if len(names) != 1 or not (isinstance(body["as"], str) and MCP_NAME.fullmatch(body["as"])):
                raise Refused(400, "as: a new name for the one server copied")
            args.append(f"--as={body['as']}")
        paths = body.get("paths", {})
        if not isinstance(paths, dict) or len(paths) > 16:
            raise Refused(400, "paths: {the source's folder: one of this host}")
        for old, new in paths.items():
            args.append(f"--path={no_dots(host_path(old, 'paths'), 'paths')}={no_dots(host_path(new, 'paths'), 'paths')}")
        for old in strings(body.get("drop_paths", []), "drop_paths", 16):
            args.append(f"--drop-path={no_dots(host_path(old, 'drop_paths'), 'drop_paths')}")
        for key, flag in (("secrets_later", "--secrets-later"), ("pull_image", "--pull-image"),
                          ("copy_image", "--copy-image"), ("no_vpn", "--no-vpn"), ("current_pin", "--current-pin"),
                          ("unsigned", "--unsigned")):
            if body.get(key):
                args.append(flag)
        if body.get("attach") not in (None, ""):
            args.append(f"--attach={start_name(body['attach'])}")
        if body.get("replace"):
            args += ["--replace", "--yes"]  # (asked first here: mcp-copy says so)
        if body.get("dry_run"):
            args.append("--dry-run")
        else:
            confirmed(body, "mcp-copy", f"{', '.join(names)} from {source} to {target}"
                      + (", replacing one of that name" if body.get("replace") else ""))
        return self.json_of(module("hosts").LOCAL, args, timeout=3600)

    def mcp_update(self, params, body):
        """sandbox-ai mcp update [NAME...] --json: {"check": true} says which servers have a newer image (nothing
        changed), else asked first (mcp-update) and done with --yes - the catalogs read again on that host, each
        signature checked there; "names" (none: every server of yours from a catalog), "unsigned" (a server added
        unsigned takes its unsigned catalog's image; the host's security mode still refuses that in high/paranoid)."""
        names = strings(body.get("names", []), "names", 64)
        if not all(MCP_NAME.fullmatch(name) for name in names):
            raise Refused(400, "names: MCP servers' names (1-32 letters, digits, '_' or '-' each)")
        for key in ("check", "unsigned"):
            if not isinstance(body.get(key, False), bool):
                raise Refused(400, f"{key} is true or false")
        args = ["mcp", "update", *dict.fromkeys(names), "--json", *(["--unsigned"] if body.get("unsigned") else [])]
        if body.get("check"):
            return self.json_of(params["host"], [*args, "--check"], 600, ok=(0,))
        confirmed(body, "mcp-update", ", ".join(names) or "every server of yours from a catalog")
        return self.json_of(params["host"], [*args, "--yes"], 3600, ok=(0,))

    def mcp_check(self, params, body):
        """sandbox-ai mcp check [NAME...|--all] --json: "names" (none: every defined server), "vpn" (a VPN or Tor
        profile in front of each server that reaches the network). [{"server", "result": "ok" | "failed" | "skipped",
        "tools", "seconds", "reason", "fix", "note", "log"}] - a failed server is a row, not a failure of the call."""
        names = strings(body.get("names", []), "names", 64)
        if not all(MCP_NAME.fullmatch(name) for name in names):
            raise Refused(400, "names: MCP servers' names (1-32 letters, digits, '_' or '-' each)")
        args = ["mcp", "check", *(dict.fromkeys(names) or ["--all"]), "--json"]
        if body.get("vpn") not in (None, ""):
            args.append(f"--vpn={vpn_name(body['vpn'])}")
        return self.json_of(params["host"], args, 3600, ok=(0, 1))

    def mcp_stop(self, params, body):
        name = self.mcp_server(params["name"])
        confirmed(body, "mcp-stop", name)
        return self.done(params["host"], ["mcp", "stop", name], 120)

    def mcp_remove(self, params, body):
        """sandbox-ai mcp remove NAME --yes --json, asked first (mcp-remove): taken out of that host's mcp.json, its
        running instances stopped, the starts that name it detached (dead-end round R01: there was no way but
        editing the file)."""
        name = self.mcp_server(params["name"])
        confirmed(body, "mcp-remove", name)
        return self.json_of(params["host"], ["mcp", "remove", name, "--yes", "--json"], 300, ok=(0,))

    def mcp_allow(self, params, body):
        """sandbox-ai mcp allow NAME --allow-tcp|--allow-host|--allow-private VALUE [--keep] --json, asked first: the
        target {"kind": tcp|host|network, "value", "keep"} reached by the running server now (keep: at every start);
        {"server", "released", "instances", "kept", "message"}."""
        name = self.mcp_server(params["name"])
        options = {"tcp": "--allow-tcp", "host": "--allow-host", "network": "--allow-private"}
        kind, value = body.get("kind"), body.get("value")
        if kind not in options:
            raise Refused(400, "kind is tcp (IP:PORT), host (NAME:PORT) or network (CIDR)")
        if not (isinstance(value, str) and MCP_TARGET.fullmatch(value.strip())):
            raise Refused(400, "the target is IP:PORT, [IPV6]:PORT, NAME:PORT or a network such as 192.168.1.0/24")
        if not isinstance(body.get("keep", False), bool):
            raise Refused(400, "keep is true or false")
        confirmed(body, "mcp-allow", f"{name}: {value.strip()}")
        return self.json_of(params["host"], ["mcp", "allow", name, f"{options[kind]}={value.strip()}", "--json",
                                             *(["--keep"] if body.get("keep") else [])], 120, ok=(0,))

    def mcp_set(self, params, body):
        """sandbox-ai mcp set NAME ... --json: a server of that host's mcp.json changed for every later start (dead-end
        round R30: the page had no way but `mcp set` on that host). Each key left out (or empty) stays as it is:
        "memory", "cpus", "pids", "tmp" (a value or "default"), "tool_timeout" (seconds or "default"), "network"
        (asked first for lan and internet: mcp-lan, mcp-internet), "allow_tcp", "allow_private", "allow_hosts" (all of
        them, asked first: mcp-allow) or "no_allow", "env" (all of its variables: NAME, NAME=VALUE, NAME@SECRET) or
        "no_env", "mounts" ([{target, host, mode}], all of its folders; a writable folder of yours asked first:
        mcp-writable-mount) or "no_mounts", "vpn" or "no_vpn", "recommended" (its catalog's limits), "stop" (its
        running instances stopped: mcp-stop). {"server", "changed", "definition", "running", "stopped", "message"}."""
        name = self.mcp_server(params["name"])
        args = ["mcp", "set", name]
        for key in ("memory", "tmp"):
            if body.get(key) not in (None, ""):
                value = str(body[key]).strip()
                if value != "default" and not SIZE_VALUE.fullmatch(value):
                    raise Refused(400, f"{key} is a size (512m, 2g) or default")
                args.append(f"--{key}={value}")
        if body.get("cpus") not in (None, ""):
            value = str(body["cpus"]).strip()
            if value != "default" and not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,3})?", value):
                raise Refused(400, "cpus is a number of CPUs (2, 0.5) or default")
            args.append(f"--cpus={value}")
        for key, option, high in (("pids", "--pids", 1000000), ("tool_timeout", "--tool-timeout", 86400)):
            if body.get(key) not in (None, ""):
                value = body[key]
                args.append(f"{option}={'default' if value == 'default' else whole(value, key, 1, high)}")
        if body.get("network") not in (None, ""):
            network = MCP_NETWORK_ALIASES.get(body["network"], body["network"]) if isinstance(body["network"], str) \
                else body["network"]
            if network not in ("none", "full", "session", "internet", "allowlist", "lan", "targets"):
                raise Refused(400, "network is offline, egress-all, session, internet, allowlist, lan or targets")
            if network in ("lan", "internet"):
                confirmed(body, "mcp-" + network, name)
            args.append(f"--network={network}")
        opened = []
        for key, option in (("allow_tcp", "--allow-tcp"), ("allow_private", "--allow-private"),
                            ("allow_hosts", "--allow-host")):
            for value in strings(body.get(key, []), key, 32):
                if not MCP_TARGET.fullmatch(value.strip()):
                    raise Refused(400, f"{key}: IP:PORT, [IPV6]:PORT, NAME:PORT or a network such as 192.168.1.0/24")
                args.append(f"{option}={value.strip()}")
                opened.append(value.strip())
        if opened:
            confirmed(body, "mcp-allow", f"{name}: {', '.join(opened)}")
        writable = []
        if body.get("mounts") not in (None, []):
            mounts = body["mounts"]
            if not isinstance(mounts, list) or len(mounts) > 16:
                raise Refused(400, "mounts is a list of {target, host, mode}")
            for mount in mounts:
                if not isinstance(mount, dict) or set(mount) - {"target", "host", "mode"}:
                    raise Refused(400, "a mount is {target, host, mode: ro or rw}")
                default = mount.get("host") in MCP_WORK_WORDS + ("default",)
                target = clean_path(mount.get("target"), "a mount's target")
                source = mount["host"] if default else clean_path(mount.get("host"), "a mount's host directory")
                mode = mount.get("mode") or "ro"
                if mode not in ("ro", "rw") or "=" in target + source or ":" in target + source:
                    raise Refused(400, "a mount is TARGET=HOST with ro or rw (no '=' or ':' in the paths)")
                if source in MCP_WORK_WORDS and target != "/work":
                    raise Refused(400, f"{source} is a folder of the session for /work only")
                args.append("--mount=" + mcp_mount_word(target, source, mode))
                if mode == "rw" and not default:
                    writable.append(source)
        if writable:
            confirmed(body, "mcp-writable-mount", ", ".join(writable))
        for value in strings(body.get("env", []), "env", 64):
            args.append(f"--env={mcp_env_spec(value)}")
        if body.get("vpn") not in (None, ""):
            args.append(f"--vpn={vpn_name(body['vpn'])}")
        for key, option in (("no_allow", "--no-allow"), ("no_env", "--no-env"), ("no_mounts", "--no-mounts"),
                            ("no_vpn", "--no-vpn"), ("recommended", "--recommended"), ("stop", "--stop")):
            if flag(body, key):
                args.append(option)
        if flag(body, "stop"):
            confirmed(body, "mcp-stop", name)
        if len(args) == 3:
            raise Refused(400, "give what to change: memory, cpus, pids, tmp, tool_timeout, network, allow_*, env, "
                               "mounts, vpn, recommended")
        return self.json_of(params["host"], [*args, "--json"], 300, ok=(0,))

    def mcp_restart(self, params, body):
        """sandbox-ai mcp restart NAME [--older] --json, asked first: each running instance stopped and started again
        as it was started; {"restarted": [...], "not_restarted": [{"instance", "why"}]}."""
        name = self.mcp_server(params["name"])
        if not isinstance(body.get("older", False), bool):
            raise Refused(400, "older is true or false")
        confirmed(body, "mcp-instance-restart", name)
        return self.json_of(params["host"], ["mcp", "restart", name, "--json", *(["--older"] if body.get("older")
                                                                                 else [])], 900, ok=(0, 1))

    def mcp_catalog(self, params, body):
        """sandbox-ai mcp catalog --json [--catalog FILE_OR_URL]...: [{"entry", "prefix", "name", "network", "title",
        "published", "signature", "catalog", "env": [{name, description, secret, required}]}] - the variables each
        entry declares, for the add form; "problems": the catalogs it could not read. A host before 0.1.95 has no
        --json: its lines are read then (mcp_catalog_lines, without variables)."""
        sources = catalog_sources(body)
        try:
            status, out, err = self.run(params["host"], ["mcp", "catalog", "--json", *sources], 120)
        except Refused as exc:
            if exc.code != "host-too-old":
                raise
            return self.mcp_catalog_lines(params, body, sources)
        if status != 0:
            raise self.failed(params["host"], ["mcp", "catalog"], status, out, err)
        try:
            printed = json.loads(out)
        except (ValueError, RecursionError):
            raise self.failed(params["host"], ["mcp", "catalog"], status, out, err) from None
        printed = printed if isinstance(printed, dict) else {}
        entries = []
        for item in printed.get("entries") if isinstance(printed.get("entries"), list) else []:
            if not (isinstance(item, dict) and isinstance(item.get("prefix"), str) and isinstance(item.get("name"), str)
                    and MCP_ENTRY.fullmatch(f"{item['prefix']}:{item['name']}")):
                continue
            hosts = [str(host) for host in item.get("hosts") if isinstance(host, str)] \
                if isinstance(item.get("hosts"), list) else []
            # in the agents' words (offline, egress-all; 2026-11-24)
            network = mcp_network_words(" ".join([str(item.get("network") or "none"), ",".join(hosts)]).strip())
            variables = [{"name": v["name"], "description": printable(" ".join(str(v.get("description") or "")
                                                                              .split()))[:500],
                          "secret": v.get("secret") is True, "required": v.get("required") is True}
                         for v in (item.get("env") if isinstance(item.get("env"), list) else [])
                         if isinstance(v, dict) and isinstance(v.get("name"), str)
                         and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", v["name"])]
            entries.append({"entry": f"{item['prefix']}:{item['name']}", "prefix": item["prefix"],
                            "name": item["name"], "network": printable(network)[:300],
                            "title": printable(" ".join(str(item.get("title") or "").split()))[:300],
                            "published": item.get("published") is True,
                            "signature": item.get("signature") if item.get("signature") in ("good", "bad") else "none",
                            "catalog": printable(item["catalog"])[:300] if isinstance(item.get("catalog"), str)
                            else catalog_name(item["prefix"], body.get("catalogs") or []),
                            "env": variables[:64], **mcp_targets_of(item)})
        problems = printed.get("problems") if isinstance(printed.get("problems"), list) else []
        return {"entries": entries, "problems": [printable(str(line))[:600] for line in problems][:20],
                "output": ""}

    def mcp_catalog_lines(self, params, body, sources):
        """The catalog as a host before 0.1.95 prints it: `mcp catalog`'s lines read as entries without variables."""
        status, out, err = self.run(params["host"], ["mcp", "catalog", *sources], 120)
        if status != 0:
            raise self.failed(params["host"], ["mcp", "catalog"], status, out, err)
        entries = []
        for line in out.splitlines():
            match = MCP_CATALOG_LINE.fullmatch(line.rstrip())
            if match:
                entries.append({"entry": f"{match['prefix']}:{match['name']}", "prefix": match["prefix"],
                                "name": match["name"], "network": mcp_network_words(printable(match["network"])),
                                "title": printable(match["title"]), "published": not match["unpublished"],
                                "signature": {"signed": "good", "SIGNATURE BAD": "bad"}.get(match["signature"],
                                                                                           "none"),
                                "catalog": catalog_name(match["prefix"], body.get("catalogs") or []), "env": []})
        return {"entries": entries, "problems": [printable(line)[:600] for line in (err or "").splitlines()
                                                 if line.strip()][:20],
                "output": printable(out.strip()[-20000:])}

    def mcp_add(self, params, body):
        """sandbox-ai mcp add ENTRY with --as, --mount, --env, --network (offline, egress-all: the internet without your
        local network, allowlist: only the entry's hosts, lan: your network too - asked first: mcp-lan; internet - asked
        first: mcp-internet; session: egress-all kept to its session; none and full taken as offline and egress-all),
        --tls-check (on, off, default), --memory, --pids,
        --catalog, --no-pull, --backend, --unsigned (asked: mcp-unsigned) and --vpn; a writable mount is asked first
        (mcp-writable-mount)."""
        entry = body.get("entry")
        if not (isinstance(entry, str) and MCP_ENTRY.fullmatch(entry)):
            raise Refused(400, "entry is a catalog entry: duckduckgo or hub:binwalk")
        args = ["mcp", "add"]
        if body.get("as") not in (None, ""):
            args.append(f"--as={self.mcp_server(body['as'])}")
        mounts, writable = body.get("mounts", []), []
        if not isinstance(mounts, list) or len(mounts) > 16:
            raise Refused(400, "mounts is a list of {target, host, mode}")
        for mount in mounts:
            if not isinstance(mount, dict) or set(mount) - {"target", "host", "mode"}:
                raise Refused(400, "a mount is {target, host, mode: ro or rw}")
            # HOST default: the folder's default there (/work the exchange folder of the session, else a folder of the
            # server's own, made by sandbox-ai there); for /work also exchange, empty (a folder of the session) and
            # workspace (the project) - no folder of yours, so none that is asked about as writable.
            default = mount.get("host") in MCP_WORK_WORDS + ("default",)
            target = clean_path(mount.get("target"), "a mount's target")
            source = mount["host"] if default else clean_path(mount.get("host"), "a mount's host directory")
            mode = mount.get("mode") or "ro"
            if mode not in ("ro", "rw") or "=" in target + source or ":" in target + source:
                raise Refused(400, "a mount is TARGET=HOST with ro or rw (no '=' or ':' in the paths)")
            if source in MCP_WORK_WORDS and target != "/work":
                raise Refused(400, f"{source} is a folder of the session for /work only")
            args.append("--mount=" + mcp_mount_word(target, source, mode))
            if mode == "rw" and not default:
                writable.append(source)
        for value in strings(body.get("env", []), "env", 64):
            args.append(f"--env={mcp_env_spec(value)}")
        if body.get("network") not in (None, ""):
            # Either words: sent as every sandbox-ai takes them (none, full), the host may be an older one.
            network = MCP_NETWORK_ALIASES.get(body["network"], body["network"]) if isinstance(body["network"], str) \
                else body["network"]
            if network not in ("none", "full", "session", "internet", "allowlist", "lan", "targets"):
                raise Refused(400, "network is offline, egress-all, session, internet, allowlist, lan or targets")
            if network in ("lan", "internet"):
                confirmed(body, "mcp-" + network, entry)
            args.append(f"--network={network}")
        if body.get("tls_check") not in (None, ""):
            if body["tls_check"] not in ("on", "off", "default"):
                raise Refused(400, "tls_check is on, off or default (your default mcp_tls_check)")
            args.append(f"--tls-check={body['tls_check']}")
        if body.get("memory") not in (None, ""):
            if not (isinstance(body["memory"], str) and SIZE_VALUE.fullmatch(body["memory"])):
                raise Refused(400, "memory is a size: 512m, 2g")
            args.append(f"--memory={body['memory']}")
        if body.get("pids") not in (None, ""):
            args.append(f"--pids={whole(body['pids'], 'pids', 1, 1000000)}")
        args += catalog_sources(body)
        if flag(body, "no_pull"):
            args.append("--no-pull")
        if body.get("backend") not in (None, ""):
            if body["backend"] not in ("podman", "bwrap", "both"):
                raise Refused(400, "backend is podman, bwrap or both")
            args.append(f"--backend={body['backend']}")
        if body.get("vpn") not in (None, ""):
            args.append(f"--vpn={vpn_name(body['vpn'])}")
        if flag(body, "unsigned"):
            confirmed(body, "mcp-unsigned", entry)
            args.append("--unsigned")
        if flag(body, "allow_given"):  # (the target named by a variable given: released with it)
            args.append("--allow-given")
        if writable:
            confirmed(body, "mcp-writable-mount", ", ".join(writable))
        build = flag(body, "build")
        if build:
            if flag(body, "no_pull"):
                raise Refused(400, "no_pull is for an image that is pulled; build builds one")
            args = [*args, *self.mcp_build_words(params["host"], args, entry, body)]
        if body.get("confirm") is not True:  # the name it gets: --as, else the entry's own (without its catalog)
            local = body.get("as") or entry.rsplit(":", 1)[-1]
            defined = self.json_of(params["host"], ["mcp", "list", "--json"], 60, ok=(0,))
            if any(isinstance(server, dict) and server.get("name") == local for server in defined or []):
                confirmed(body, "mcp-replace", local)
        # it pulls the image (or builds it): that takes its time
        status, out, err = self.run(params["host"], [*args, entry], 7200 if build else 900)
        if status != 0:
            said = (err or out).strip()
            if not build and "no digest for it yet (not published)" in said:
                # no signed image yet (a pending entry): the page offers to build it from its source (build, asked)
                raise Refused(502, f"sandbox-ai mcp on {params['host']}: {printable(said[-600:])}",
                              code="mcp-unpublished", params={"host": params["host"], "entry": entry})
            if "--unsigned" not in args and MCP_UNSIGNED_HINT in said and "not signed by a trusted key" in said:
                # refused only for its unsigned catalog: the page offers to add it anyway (mcp-unsigned)
                source = MCP_UNSIGNED_SOURCE.search(said)
                raise Refused(502, f"sandbox-ai mcp on {params['host']}: {printable(said[-600:])}",
                              code="mcp-unsigned-catalog",
                              params={"host": params["host"], "entry": entry,
                                      "catalog": source["catalog"] if source else ""})
            raise self.failed(params["host"], args, status, out, err)
        return {"output": printable(out.strip()[-4000:])}

    def mcp_add_remote(self, params, body):
        """sandbox-ai mcp add NAME [--url URL] [--sse] [--no-login] [--oauth-client-id ID] [--oauth-scope SCOPE]
        [--oauth-client-document URL]: a remote MCP server hosted on the internet (its relay reaches it from that
        host, nothing is pulled) - without "url" a preset of that host's sandbox-ai (elevenlabs). A name it has is
        replaced only when confirmed (mcp-replace). {"output", "server", "login"}: "login" true when its OAuth login
        follows (the page opens it in a terminal: mcp-login). Dead-end round R20: neither the page nor the app could
        add one - only `mcp add NAME --url URL` on that host."""
        name = self.mcp_server(body.get("name"))
        args = ["mcp", "add"]
        url = body.get("url")
        if url not in (None, ""):
            if not (isinstance(url, str) and MCP_REMOTE_URL.fullmatch(url.strip())):
                raise Refused(400, "url is the https URL of the remote MCP server (https://HOST/PATH)")
            args.append(f"--url={url.strip()}")
        for key, option in (("sse", "--sse"), ("no_login", "--no-login")):
            if flag(body, key):
                args.append(option)
        for key, option, pattern, what in (
                ("client_id", "--oauth-client-id", MCP_CLIENT_ID, "the OAuth client id: visible characters"),
                ("scope", "--oauth-scope", MCP_SCOPE, "the OAuth scopes, separated by single blanks"),
                ("client_document", "--oauth-client-document", MCP_REMOTE_URL, "an https URL")):
            value = body.get(key)
            if value in (None, ""):
                continue
            value = " ".join(value.split()) if isinstance(value, str) else value
            if not (isinstance(value, str) and pattern.fullmatch(value)):
                raise Refused(400, f"{key} is {what}")
            if url in (None, ""):
                raise Refused(400, f"{key} goes with url (a preset has its own)")
            args.append(f"{option}={value}")
        if body.get("confirm") is not True:
            defined = self.json_of(params["host"], ["mcp", "list", "--json"], 60, ok=(0,))
            if any(isinstance(server, dict) and server.get("name") == name for server in defined or []):
                confirmed(body, "mcp-replace", name)
        result = self.done(params["host"], [*args, name], 120)
        output = result.get("output") or ""
        return {**result, "server": name,
                "login": not flag(body, "no_login") and "sandbox-ai mcp login" in output}

    def mcp_build_words(self, host, args, entry, body):
        """The words `mcp add ARGS ENTRY` gets to build ENTRY from its source (mcp add --build) - once asked: without
        the "commit" and "source_sha256" to build, what would be built is read on HOST (--build-plan: nothing built)
        and refused with it (mcp-build-asked: the page asks, naming the commit, the source archive's SHA-256 and that
        it is added unsigned); with them, exactly that is built (--yes) once confirmed ({"confirm_build": true})."""
        commit, sha256 = body.get("commit"), body.get("source_sha256")
        if isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit) and isinstance(sha256, str) and \
                re.fullmatch(r"[0-9a-f]{64}", sha256):
            confirmed(body, "mcp-build", f"{entry} at the commit {commit} (source archive SHA-256 {sha256})")
            # (an entry with license terms, CodeQL's: built only once they are accepted - {"accept_terms": true} is
            # that yes, kept once for the user on that host; without it `mcp add` refuses and says so)
            return ["--build", f"--commit={commit}", f"--source-sha256={sha256}", "--yes",
                    *(["--accept-terms"] if flag(body, "accept_terms") else [])]
        status, out, err = self.run(host, [*args, "--build-plan", entry], 900)
        if status != 0:
            raise self.failed(host, args, status, out, err)
        try:
            plan = json.loads(out)
        except (ValueError, RecursionError):
            plan = None
        if not isinstance(plan, dict) or not re.fullmatch(r"[0-9a-f]{40}", str(plan.get("commit"))) or \
                not re.fullmatch(r"[0-9a-f]{64}", str(plan.get("archive_sha256"))):
            raise Refused(502, f"sandbox-ai mcp add --build-plan on {host}: not a build plan", code="answer-unreadable",
                          params={"command": "sandbox-ai mcp add --build-plan", "host": host})
        facts = {key: printable(str(plan.get(key) or ""))[:300] for key in
                 ("entry", "repository", "commit", "path", "archive_sha256", "catalog_label", "signature")}
        terms, licence = plan.get("terms"), ""
        if isinstance(terms, dict) and isinstance(terms.get("url"), str) and terms["url"].startswith("https://"):
            # license terms to accept first: their words go with the question (the page shows them, "accept_terms")
            # (params are one-line texts of 300 characters: the summary is in the message)
            said = {key: printable(" ".join(str(terms.get(key) or "").split())) for key in
                    ("name", "url", "file", "summary", "kept_in")}
            facts.update({f"terms_{key}": said[key][:300] for key in ("name", "url", "file", "kept_in")},
                         terms_accepted="yes" if terms.get("accepted") is True else "no")
            licence = ("" if terms.get("accepted") is True else
                       f" License terms - {said['name']} ({said['url']}): {said['summary'][:1500]} Accepting them "
                       f"(send {{\"accept_terms\": true}}) is kept once for your user in {said['kept_in']}.")
        raise Refused(400, f"{facts['entry']} on {host}: built from {facts['repository']} at the commit "
                           f"{facts['commit']} ({facts['path']}, source archive SHA-256 {facts['archive_sha256']}) and "
                           f"added unsigned: {NEEDS_CONFIRM['mcp-build']}: send {{\"confirm_build\": true}} with its "
                           "commit and source_sha256." + licence, confirm="mcp-build", code="mcp-build-asked",
                      params={"host": host, **facts})

    # logins and identities: the token is always a secret of that host, named, never a value here
    # phone notifications (sandbox-ai notify on that host): its channels, by secret names
    def notify_list(self, params, body):
        return self.json_of(params["host"], ["notify", "list", "--json"], 30)

    def notify_add(self, params, body):
        """notify add with a channel's fields (notify.json's names), checked as sandbox-ai checks them before
        anything reaches the host; asked first (notify-add): that host's questions and alarms go to the service it
        names. {"check_only": true}: only checked."""
        notify = module("notify")
        fields = {key: body.get(key) for key in notify.FIELDS if body.get(key) not in (None, "")}
        try:
            args = notify.add_arguments(fields)
            channel = notify.check_channel(fields)
        except (ValueError, TypeError, AttributeError) as exc:
            raise Refused(400, printable(str(exc))[:500]) from None
        if flag(body, "check_only"):
            return {"ok": True}
        confirmed(body, "notify-add", printable(f"{channel['name']}: {notify.where(channel)}")[:300])
        return self.done(params["host"], args, 30)

    @staticmethod
    def notify_name(params):
        name = params["name"]
        if not module("notify").NAME.fullmatch(name):
            raise Refused(400, "a channel's name is letters, digits, _ . - (up to 32)")
        return name

    def notify_remove(self, params, body):
        name = self.notify_name(params)
        confirmed(body, "notify-remove", name)
        return self.done(params["host"], ["notify", "remove", name], 30)

    def notify_test(self, params, body):
        """notify test NAME: {"ok", "output"} - a message that could not be sent is its answer, not an error."""
        return self.checked(params["host"], ["notify", "test", self.notify_name(params)], 60)

    def notify_link(self, params, body):
        """notify link URL (the web interface's public https address in the messages), or --none (url null)."""
        url = body.get("url")
        if url in (None, ""):
            return self.done(params["host"], ["notify", "link", "--none"], 30)
        try:
            url = module("notify").check_link(url)
        except ValueError as exc:
            raise Refused(400, printable(str(exc))[:300]) from None
        return self.done(params["host"], ["notify", "link", url], 30)

    # scheduled runs (sandbox-ai schedule on that host): checked here as the command checks them
    def schedules(self, params, body):
        """schedule list --json: {"schedules": [...], "problems", "timer"}."""
        return self.json_of(params["host"], ["schedule", "list", "--json"], 30, ok=(0,))

    @staticmethod
    def schedule_name(params):
        name = params["name"]
        if not module("schedule").NAME.fullmatch(name):
            raise Refused(400, "a schedule's name is 1-24 lower-case letters, digits, _ and -")
        return name

    def schedule_show(self, params, body):
        return self.json_of(params["host"], ["schedule", "show", self.schedule_name(params), "--json"], 30, ok=(0,))

    def schedule_history(self, params, body):
        return self.json_of(params["host"], ["schedule", "history", self.schedule_name(params), "--json"], 30,
                            ok=(0,))

    def schedule_report(self, params, body):
        """schedule report NAME [RUN]: {"markdown"} - the run's summary and the start's report (.../report/RUN;
        default: the last)."""
        name, run = self.schedule_name(params), params.get("run")
        if run and not module("schedule").RUN_ID.fullmatch(run):
            raise Refused(400, "a run of the schedule's history (YYYYMMDD-hhmmss-xxxx)")
        status, out, err = self.run(params["host"], ["schedule", "report", name, *([run] if run else [])], 60)
        if status != 0:
            raise self.failed(params["host"], ["schedule", "report"], status, out, err)
        return {"markdown": printable(out[-(4 << 20):])}

    def schedule_add(self, params, body):
        """schedule add with the form's fields (schedule.add_arguments: checked as the command checks them); asked
        first (schedule-add): the host starts that agent by itself. {"check_only": true}: only checked."""
        fields = {key: body.get(key) for key in (
            "name", "every", "at", "cron", "on_push", "agent", "options", "agent_args", "prompt", "preset",
            "preset_values", "board", "workdir", "ask", "limit", "missed", "keep_starts", "commit", "push", "notify",
            "replace") if body.get(key) is not None}
        try:
            args = module("schedule").add_arguments(fields)
        except (ValueError, TypeError, AttributeError) as exc:
            raise Refused(400, printable(str(exc))[:500]) from None
        if flag(body, "check_only"):
            return {"ok": True}
        confirmed(body, "schedule-add", printable(f"{fields.get('name')}: {fields.get('agent') or 'board'}, ask "
                                                  f"{fields.get('ask') or 'off'}")[:300])
        return self.done(params["host"], args, 120)

    def schedule_run(self, params, body):
        return self.done(params["host"], ["schedule", "run-now", self.schedule_name(params)], 60)

    def schedule_pause(self, params, body):
        return self.done(params["host"], ["schedule", "pause", self.schedule_name(params)], 30)

    def schedule_resume(self, params, body):
        return self.done(params["host"], ["schedule", "resume", self.schedule_name(params)], 30)

    # (schedule.remove_main: a run of it runs now - its start named when its mark says it)
    SCHEDULE_RUNNING = re.compile(r"a run of (\S+) runs now(?: \(its start ([A-Za-z0-9][A-Za-z0-9_.-]{0,79})\))?: let "
                                  r"it end, or remove it with --stop")

    def schedule_remove(self, params, body):
        """schedule remove NAME [--keep-history] [--stop] (asked first: schedule-remove). A run of it that runs now:
        refused as schedule-running with its start, and with {"stop": true} (the page's Stop the run and remove it,
        its own question) that start is stopped first, its end waited for - dead-end R18."""
        name = self.schedule_name(params)
        stop = flag(body, "stop")
        confirmed(body, "schedule-remove", name + (", stopping the run that runs now" if stop else ""))

        def running(status, out, err):
            found = self.SCHEDULE_RUNNING.search(f"{err}\n{out}")
            if not found or found[1] != name:
                return None
            return Refused(409, f"a run of {name} runs now", code="schedule-running",
                           params={"host": host_name(params["host"]), "name": name, "start": found[2] or ""})
        return self.done(params["host"], ["schedule", "remove", name,
                                          *(["--keep-history"] if flag(body, "keep_history") else []),
                                          *(["--stop"] if stop else [])], 900 if stop else 60, refusal=running)

    def schedule_timer(self, params, body):
        """schedule enable ({"on": true}) or disable: the user-level timer of that host; asked first."""
        on = flag(body, "on")
        confirmed(body, "schedule-timer", "on" if on else "off")
        return self.done(params["host"], ["schedule", "enable" if on else "disable"], 120)

    def git_logins(self, params, body):
        return self.json_of(params["host"], ["git-logins", "list", "--json"], 30)

    @staticmethod
    def login_server_checked(url, kind=None):
        """The server of a Git login (KIND None) or a publish login of KIND checked as sandbox-ai checks it
        (git_server: http(s)://[USER@]HOST[:PORT] without a path, plain http only to this machine; publish:
        https://HOST): 400 with its words otherwise. The page asks this first (check_only), before it stores a
        token for the login: a login refused afterwards would leave that token behind as a secret."""
        try:
            if kind is None:
                module("agent_sandbox").git_server(url, "the Git server")
            elif url is not None:
                module("publish_logins").server_host(kind, url)
        except ValueError as exc:
            raise Refused(400, printable(str(exc))) from None

    def git_login_add(self, params, body):
        """git-logins add --secret NAME [--user USER] URL (asked first: git-login-add). With {"check_only": true}
        only what is sent is checked (the URL as sandbox-ai checks it): nothing runs on the host."""
        url = git_url(body.get("url"))
        args = ["git-logins", "add", f"--secret={secret_name(body.get('secret'))}"]
        if body.get("user") not in (None, ""):
            if not (isinstance(body["user"], str) and LOGIN_USER.fullmatch(body["user"])):
                raise Refused(400, "user is 1-64 letters, digits, '.', '_' or '-'")
            args.append(f"--user={body['user']}")
        self.login_server_checked(url)
        if flag(body, "check_only"):
            # git-logins add replaces the login of that server (the same server as sandbox-ai tells them apart):
            # asked first, as the app asks and as a publish login of that kind is - in the check the page sends
            # before it stores a token and asks git-login-add (whose yes, {"confirm": true}, answers both)
            if body.get("confirm") is not True:
                server = module("agent_sandbox").git_server
                wanted = server(url, "the Git server")["url"]

                def same(entry):
                    with contextlib.suppress(ValueError, TypeError, KeyError):
                        return server(entry["url"], "the Git server")["url"] == wanted
                    return False
                if any(isinstance(entry, dict) and same(entry) for entry in
                       self.json_of(params["host"], ["git-logins", "list", "--json"], 30, ok=(0,)) or []):
                    confirmed(body, "login-replace", wanted)
            return {"ok": True}
        confirmed(body, "git-login-add", url)
        return self.done(params["host"], [*args, url], 30)

    def git_login_remove(self, params, body):
        url = git_url(body.get("url"))
        confirmed(body, "login-remove", url)
        return self.done(params["host"], ["git-logins", "remove", url], 30)

    def git_login_edit(self, params, body):
        """git-logins edit [--url=NEW [--replace]] [--user=USER] [--secret=NAME] -- URL (asked first: login-edit): the
        login for URL changed in place (replace: a login NEW has already goes). With {"check_only": true} only what is sent is checked: nothing runs on the host."""
        url = git_url(body.get("url"))
        args = ["git-logins", "edit"]
        if body.get("new_url") not in (None, ""):
            new = git_url(body.get("new_url"))
            self.login_server_checked(new)
            args.append(f"--url={new}")
            if flag(body, "replace"):  # (a login the new address has already: replaced, after the page's question)
                args.append("--replace")
        if body.get("user") not in (None, ""):
            if not (isinstance(body["user"], str) and LOGIN_USER.fullmatch(body["user"])):
                raise Refused(400, "user is 1-64 letters, digits, '.', '_' or '-'")
            args.append(f"--user={body['user']}")
        if body.get("secret") not in (None, ""):
            args.append(f"--secret={secret_name(body.get('secret'))}")
        if len(args) == 2:
            raise Refused(400, "nothing to change: new_url, user or secret")
        if flag(body, "check_only"):
            return {"ok": True}
        confirmed(body, "login-edit", url)
        return self.done(params["host"], [*args, "--", url], 60)

    def publish_login_edit(self, params, body):
        """publish-logins edit KIND [--secret=NAME] [--url=URL|default] (asked first: login-edit)."""
        kind = publish_kind(params["kind"])
        args = ["publish-logins", "edit"]
        if body.get("secret") not in (None, ""):
            args.append(f"--secret={secret_name(body.get('secret'))}")
        if body.get("url") == "default":
            args.append("--url=default")
        else:
            args += self.publish_url(body)
        if len(args) == 2:
            raise Refused(400, "nothing to change: secret or url (\"default\": the service's public server)")
        if body.get("url") not in (None, "", "default"):
            self.login_server_checked(body["url"], kind)
        confirmed(body, "login-edit", kind)
        return self.done(params["host"], [*args, kind], 60)

    def give_session_login(self, params, body):
        """sandbox-ai login give RUN [AGENT] [--from-session=NAME] --json on that host: an agent login for a sandbox
        that runs there - the central one, or session NAME's. With {"check_only": true} it is only shown (--dry-run:
        whose login it is, what it replaces; never a token); given (asked first: login-give) only with the
        fingerprint that was shown (--yes --expect), "restart": its agent started again inside the sandbox."""
        run = start_name(body.get("run"))
        args = ["login", "give", run]
        if body.get("agent") not in (None, ""):
            if body["agent"] not in LOGIN_AGENTS:
                raise Refused(400, agent_words(LOGIN_AGENTS))
            args.append(body["agent"])
        if body.get("from_session") not in (None, ""):
            args.append(f"--from-session={start_name(body.get('from_session'))}")
        if flag(body, "setup_token"):  # (Claude Code's setup token, kept by login claude --setup-token)
            if body.get("from_session") not in (None, "") or body.get("agent") not in (None, "", "claude"):
                raise Refused(400, "setup_token is Claude Code's: agent claude, no from_session")
            args.append("--setup-token")
        if body.get("login") not in (None, "", "default"):  # (a named login: sandbox-ai login AGENT --name NAME)
            if not (isinstance(body["login"], str) and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,31}", body["login"])
                    and ".." not in body["login"]) or body.get("from_session") not in (None, ""):
                raise Refused(400, "login is the name of a login kept with sandbox-ai login AGENT --name NAME "
                                   "(1-32 of a-z, 0-9, '_', '.', '-'), no from_session with it")
            args.append(f"--name={body['login']}")
        missing = functools.partial(self.give_lacks, host_name(params["host"]), body.get("agent") or "claude")
        if flag(body, "check_only"):
            return self.json_of(params["host"], [*args, "--dry-run", "--json"], 120, ok=(0,), refusal=missing)
        fingerprint = body.get("fingerprint")
        if not (isinstance(fingerprint, str) and re.fullmatch(r"[0-9a-f]{8}", fingerprint)):
            raise Refused(400, "fingerprint is the 8 hex characters the login was shown with")
        confirmed(body, "login-give", f"the login {fingerprint} to {run}")
        return self.json_of(params["host"], [*args, "--yes", f"--expect={fingerprint}",
                                             *(["--restart"] if flag(body, "restart") else []), "--json"], 300,
                            ok=(0,), refusal=missing)

    def unshadow_session_login(self, params, body):
        """sandbox-ai login give RUN [AGENT] --unshadow --yes [--restart] --json on that host (asked first:
        login-unshadow): what in RUN's HOME wins over its login file taken out - never a value shown."""
        run = start_name(body.get("run"))
        args = ["login", "give", run]
        if body.get("agent") not in (None, ""):
            if body["agent"] not in LOGIN_AGENTS:
                raise Refused(400, agent_words(LOGIN_AGENTS))
            args.append(body["agent"])
        confirmed(body, "login-unshadow", f"what wins over the login file of {run}")
        return self.json_of(params["host"], [*args, "--unshadow", "--yes", *(["--restart"] if flag(body, "restart")
                                                                              else []), "--json"], 300, ok=(0,))

    # (session_login.give_source: no central login of that agent, one that is not usable, no Claude setup token)
    GIVE_LACKS = re.compile(r"no Claude setup token is kept|no central (?P<none>[a-z0-9-]{1,20}) login is stored|"
                            r"the central (?P<bad>[a-z0-9-]{1,20}) login is not usable")

    @staticmethod
    def give_lacks(host, agent, status, out, err):
        """The refusal of a `login give` whose login is not there on HOST (dead-end round R18: its words named
        `sandbox-ai login claude --setup-token` to type): login-missing with the AGENT and whether it is the setup
        token - the page makes it right there (a login terminal there, the token typed or made) and shows the give
        again. None: it failed of something else."""
        found = ApiSettings.GIVE_LACKS.search(f"{err}\n{out}")
        if not found:
            return None
        token = not (found["none"] or found["bad"])
        agent = found["none"] or found["bad"] or agent
        if agent not in LOGIN_AGENTS:
            return None
        return Refused(409, "no Claude setup token is kept there" if token else
                       f"no usable central {agent} login is kept there", code="login-missing",
                       params={"host": host, "agent": agent, "setup_token": "1" if token else ""})

    def claude_setup_token(self, params, body):
        """sandbox-ai login claude --setup-token on that host: {"token": TEXT} kept (on its standard input, never an
        argument), {"from_secret": NAME} taken from a secret there, {"forget": true} forgotten (asked first:
        setup-token-forget). A token kept already is replaced only after a yes (setup-token-replace)."""
        args = ["login", "claude", "--setup-token"]
        if flag(body, "forget"):
            confirmed(body, "setup-token-forget", "the Claude setup token")
            return self.done(params["host"], [*args, "--logout"], 60)
        token = body.get("token")
        if isinstance(token, str) and token.strip().startswith("sk-ant-api"):
            # (an API key of the Claude Console where the setup token was asked for: the page offers to keep it as a
            # secret - the name free there - with one button, the value it has; dead-end round R25: before, "secrets
            # set ANTHROPIC_KEY, then --api-key ..." to type)
            taken = {entry["name"] for entry in self.secret_names(params["host"])}
            name = next(name for name in ("ANTHROPIC_KEY", *(f"ANTHROPIC_KEY_{n}" for n in range(2, 100)))
                        if name not in taken)
            raise Refused(400, f"this is an API key of the Claude Console, not a setup token: keep it as the secret "
                               f"{name}, then a start uses it with --api-key api.anthropic.com=ANTHROPIC_API_KEY={name}",
                          code="api-key-not-setup-token", params={"host": params["host"], "name": name})
        if body.get("confirm") is not True:  # (a yes given already: no read first, the one command)
            status, out, _err = self.run(params["host"], ["login", "--status", "--json"], 60)
            try:
                kept = json.loads(out).get("claude_setup_token") if status == 0 else None
            except (ValueError, RecursionError, AttributeError):
                kept = None  # (a status not read: that host's login asks nothing more, it replaces what it keeps)
            if kept:
                confirmed(body, "setup-token-replace",
                          f"the Claude setup token {printable(str(kept.get('fingerprint')))}")
        if body.get("from_secret") not in (None, ""):
            return self.done(params["host"], [*args, f"--from-secret={secret_name(body['from_secret'])}"], 60)
        if not (isinstance(token, str) and 16 <= len(token.strip()) <= 4096
                and not any(ord(c) < 33 or ord(c) > 126 for c in token.strip())):
            raise Refused(400, "a setup token is one word of 16-4096 printable characters (claude setup-token prints it)")
        return self.done(params["host"], args, 60, input=token.strip() + "\n")

    def git_login_check(self, params, body):
        url = body.get("url")
        return self.checked(params["host"], ["git-logins", "check", *([git_url(url)] if url not in (None, "") else [])])

    def publish_logins(self, params, body):
        return self.json_of(params["host"], ["publish-logins", "list", "--json"], 30)

    def login_status(self, params, body):
        """sandbox-ai login --status: which login each agent's sandboxes get on that host."""
        return self.done(params["host"], ["login", "--status"], 30)

    def login_overview(self, params, body):
        """sandbox-ai login --status --json on that host: {"agents", "claude_setup_token", "logins": [every login of
        every agent: where, account as its file says, kind, expiry, fingerprint, use - never a token]}."""
        found = self.json_of(params["host"], ["login", "--status", "--json"], 120, ok=(0,))
        if not isinstance(found, dict):
            raise Refused(502, "sandbox-ai login --status --json: not an object", code="answer-unreadable",
                          params={"command": "sandbox-ai login --status", "host": params["host"]})
        if not isinstance(found.get("logins"), list):  # (an older sandbox-ai there: its agents only, its update offered)
            return {**found, "logins": [], "older": True}
        return found

    def all_login_overview(self, params, body):
        """sandbox-ai login --status --all-hosts --json here: {"hosts": [{host, older, error, code}], "logins": [each
        with its "host"]} - every host asked at once; one that does not answer is named with why."""
        found = self.json_of("local", ["login", "--status", "--all-hosts", "--json"], 300, ok=(0,))
        if not isinstance(found, dict) or not isinstance(found.get("logins"), list):
            raise Refused(502, "sandbox-ai login --status --all-hosts: no list of logins", code="answer-unreadable",
                          params={"command": "sandbox-ai login --status --all-hosts", "host": "local"})
        return found

    def session_logins(self, params, body):
        """sandbox-ai login --status --sessions --json: which login each running or kept session uses (its account as
        the file says, kind, expiry, a fingerprint - never a token)."""
        found = self.json_of(params["host"], ["login", "--status", "--sessions", "--json"], 120, ok=(0,))
        if not isinstance(found, dict) or not isinstance(found.get("sessions"), list):
            raise Refused(502, "sandbox-ai login --status --sessions: not a list of sessions", code="answer-unreadable",
                          params={"command": "sandbox-ai login --status", "host": params["host"]})
        return found

    def import_session_login(self, params, body):
        """sandbox-ai login AGENT --from-session NAME --yes --expect FINGERPRINT [--replace] --json: confirmed
        (login-import), that session's login - the one shown, by its fingerprint - becomes the central login."""
        agent = body.get("agent")
        if agent not in LOGIN_AGENTS:  # (session_login.AGENTS: the agents the central store takes)
            raise Refused(400, agent_words(LOGIN_AGENTS))
        name = start_name(body.get("name"))
        fingerprint = body.get("fingerprint")
        if not (isinstance(fingerprint, str) and re.fullmatch(r"[0-9a-f]{8}", fingerprint)):
            raise Refused(400, "fingerprint is the 8 hex characters the list shows")
        replace = flag(body, "replace")
        confirmed(body, "login-import", f"import the {agent} login of {name}")
        return self.json_of(params["host"], ["login", agent, "--from-session", name, "--yes",
                                             f"--expect={fingerprint}", *(["--replace"] if replace else []), "--json"],
                            180, ok=(0,))

    def publish_kinds(self, params, body):
        return self.done(params["host"], ["publish-logins", "kinds"], 30)

    @staticmethod
    def publish_url(body):
        url = body.get("url")
        if url in (None, ""):
            return []
        if not (isinstance(url, str) and PUBLISH_URL.fullmatch(url)):
            raise Refused(400, "url is https://HOST (another server of that kind; no path)")
        return [f"--url={url}"]

    def publish_login_add(self, params, body):
        """publish-logins add: one that replaces the login of that kind is asked first (login-replace). With
        {"check_only": true} it is checked (its server as sandbox-ai checks it, the replacement asked) and nothing is
        added: the page asks this before it stores the token."""
        kind = publish_kind(body.get("kind"))
        args = ["publish-logins", "add", f"--secret={secret_name(body.get('secret'))}", *self.publish_url(body), kind]
        self.login_server_checked(body.get("url") or None, kind)
        if body.get("confirm") is not True and any(isinstance(entry, dict) and entry.get("kind") == kind for entry in
                                                   self.json_of(params["host"], ["publish-logins", "list", "--json"],
                                                                30, ok=(0,))):
            confirmed(body, "login-replace", kind)
        if flag(body, "check_only"):
            return {"ok": True}
        return self.done(params["host"], args, 30)

    def publish_login_remove(self, params, body):
        kind = publish_kind(params["kind"])
        confirmed(body, "login-remove", kind)
        return self.done(params["host"], ["publish-logins", "remove", kind], 30)

    def publish_login_check(self, params, body):
        kind = body.get("kind")
        return self.checked(params["host"], ["publish-logins", "check",
                                             *([publish_kind(kind)] if kind not in (None, "") else [])])

    def identities(self, params, body):
        return self.json_of(params["host"], ["identities", "list", "--json"], 30)

    def identity_show(self, params, body):
        return self.json_of(params["host"], ["identities", "show", "--json", identity_name(params["name"])], 30)

    @staticmethod
    def identity_fields(body):
        """--name, --email, --description of BODY (each given or not)."""
        args = []
        if body.get("name") not in (None, ""):
            args.append(f"--name={one_line(body['name'], 'name', 100)}")
        if body.get("email") not in (None, ""):
            if not (isinstance(body["email"], str) and EMAIL.fullmatch(body["email"])):
                raise Refused(400, "email is an address: NAME@DOMAIN")
            args.append(f"--email={body['email']}")
        if body.get("description") not in (None, ""):
            args.append(f"--description={one_line(body['description'], 'description', 300)}")
        return args

    def identity_add(self, params, body):
        name = identity_name(body.get("identity"))
        return self.done(params["host"], ["identities", "add", *self.identity_fields(body), name], 30)

    def identity_set(self, params, body):
        name = identity_name(params["name"])
        fields = self.identity_fields(body)
        if not fields:
            raise Refused(400, "nothing to change: give name, email or description")
        return self.done(params["host"], ["identities", "set", *fields, name], 30)

    def identity_login(self, params, body):
        """identities login NAME URL --secret S [--user U] | identities publish NAME KIND --secret S [--url URL]:
        a login only a start with --identity NAME uses."""
        name = identity_name(params["name"])
        secret = f"--secret={secret_name(body.get('secret'))}"
        if params["action"] == "login":
            url = git_url(body.get("url"))
            user = []
            if body.get("user") not in (None, ""):
                if not (isinstance(body["user"], str) and LOGIN_USER.fullmatch(body["user"])):
                    raise Refused(400, "user is 1-64 letters, digits, '.', '_' or '-'")
                user = [f"--user={body['user']}"]
            args, key, what = ["identities", "login", secret, *user, name, url], ("git", "url", url), url
        else:
            kind = publish_kind(body.get("kind"))
            args = ["identities", "publish", secret, *self.publish_url(body), name, kind]
            key, what = ("publish", "kind", kind), kind
        if body.get("confirm") is not True:  # one that replaces a login of the identity is asked first
            identity = self.json_of(params["host"], ["identities", "show", "--json", name], 30, ok=(0,))
            listed = identity.get(key[0]) if isinstance(identity, dict) else None
            if any(isinstance(e, dict) and e.get(key[1]) == key[2] for e in listed or []):
                confirmed(body, "login-replace", f"{what} of {name}")
        return self.done(params["host"], args, 30)

    def identity_logout(self, params, body):
        name = identity_name(params["name"])
        if params["action"] == "logout":
            value = git_url(body.get("url"))
        else:
            value = publish_kind(body.get("kind"))
        confirmed(body, "login-remove", f"{value} of {name}")
        return self.done(params["host"], ["identities", params["action"], name, value], 30)

    def identity_remove(self, params, body):
        name = identity_name(params["name"])
        confirmed(body, "login-remove", name)
        return self.done(params["host"], ["identities", "remove", name], 30)

    def identity_check(self, params, body):
        name = body.get("identity")
        return self.checked(params["host"], ["identities", "check",
                                             *([identity_name(name)] if name not in (None, "") else [])])

    # the network of a run kept for its project's later starts
    def net_keep(self, params, body):
        """sandbox-ai net show NAME --keep | --keep-all: what the run was given into the project's .sandbox-ai.json
        (asked first)."""
        name, every = start_name(params["name"]), flag(body, "all")
        confirmed(body, "net-keep", f"{name}{' (also what approvals opened once or for the run)' if every else ''}")
        return self.done(params["host"], ["net", "show", name, "--keep-all" if every else "--keep"], 60)

    # presets and their directories
    def preset_show(self, params, body):
        name = params["name"]
        if not KIT_NAME.fullmatch(name):
            raise Refused(400, "no such preset", code="no-preset", params={"preset": name})
        return self.json_of(params["host"], ["presets", "show", "--json", name], 30)

    def fix_plan(self, params, body):
        """What a new start lacks on that host and what would fix each (`sandbox-ai AGENT ... --fix-plan`: nothing
        is made): {"fixes": [{id, kind, missing, title, command, duration, unsigned, security, needed, verdict,
        why}], "questions": all|each, "mode"} - the page asks about it before it opens the start's terminal. BODY:
        the form's {agent, name, workspace, options}."""
        team = body.get("team")
        if team is not None:
            # A team's start (dead-end round 2, W3): `team start ... --fix-plan` - what its members' starts lack, as
            # one plan (team.fix_plan_json); TEAM is the query of its terminal (kind team-start), checked as that.
            if not (isinstance(team, dict) and all(isinstance(key, str) and isinstance(value, str)
                                                    for key, value in team.items())):
                raise Refused(400, "team is the team start's query: {team, agents, workspace, options, ...}")
            words = tool_command("team-start", {**team, "host": params["host"]}, self.runner)
            args = [*words[:2], "--fix-plan", *words[2:]]
        else:
            query = {"agent": body.get("agent"), "name": body.get("name") or "",
                     "workspace": body.get("workspace") or "",
                     "options": json.dumps(strings(body.get("options", []), "options"))}
            if not all(isinstance(query[key], str) for key in ("name", "workspace")):
                raise Refused(400, "name and workspace are text")
            args = [*start_args(params["host"], query, self.runner), "--fix-plan"]
        return self.plan_answer(params["host"], args, team=team is not None)

    def resume_fix_plan(self, params, body):
        """What a resume or restart of the kept start NAME lacks on that host (`sandbox-ai resume NAME ... --fix-plan`,
        0.2.87: nothing is saved, made or started), as fix_plan answers of a new start - the page asks about it before
        it resumes. BODY: the resume's own (restart, workspaces, mounts, mcp, restart_with: resume_options; "mode": the
        mode a restart changes to). A plan asks no confirmation: the resume it comes before does. What is offered is
        what a terminal there does (kind "fix": sandbox-ai's own commands of this plan, fix_argv); a change of the
        start's options is yours to make."""
        name = start_name(params["name"])
        asked = {**body, "confirm": True, **{key: True for key in CONFIRM_KEYS.values()}}
        options = self.resume_options(asked, name)
        if body.get("mode") is not None:
            if body["mode"] not in MODE_NAMES:
                raise Refused(400, f"mode is one of {', '.join(MODE_NAMES)}")
            options.append(f"--mode={body['mode']}")
        return self.plan_answer(params["host"], ["resume", *options, name, "--fix-plan"], resume=True, start=name)

    def plan_answer(self, host, args, resume=False, team=False, start=None):
        """The fix plan `sandbox-ai ARGS` prints on HOST, as the page gets it: every text one printable line, never
        a command to run (each fix's own commands stay here, FIXES_SEEN). RESUME: a resume's plan - offered is only
        what fix_argv runs. TEAM: a team start's plan (it takes no --fix-only: the page runs the
        chosen fixes first, "before")."""
        older = newer_needed(host, args)  # (a host whose sandbox-ai has no fix plan yet: said so)
        if older:
            raise older
        # (a team whose member the launcher refuses with nothing to fix: {"fixes": [], "error"}, exit 1 - its
        # terminal says it)
        plan = self.json_of(host, args, 600 if team else 180, ok=(0, 1) if team else (0,))
        if not isinstance(plan, dict) or not isinstance(plan.get("fixes"), list):
            raise Refused(502, f"sandbox-ai on {host}: not a fix plan", code="answer-unreadable",
                          params={"command": "sandbox-ai --fix-plan", "host": host})

        # (each fix's own commands, for one run in a terminal - root's, or sandbox-ai's own before a team's start or a
        # resume: root_argv, plan_fix_argv, fix_argv - never the page's; "here": one this machine does, never run on
        # the host)
        FIXES_SEEN[host] = (time.monotonic(), {
            str(item.get("id")): item["commands"] for item in plan["fixes"][:64]
            if isinstance(item, dict) and isinstance(item.get("commands"), list)},
            {str(item.get("id")) for item in plan["fixes"][:64] if isinstance(item, dict) and item.get("here")})
        if start is not None:
            # (a resume's plan is its start's too: the fix terminal of START runs its commands, never those of the
            # last plan read of that host - another start's, whose fix of the same id names that start; weekly
            # review 2026-12-27 R3-A, B9)
            now = time.monotonic()
            for key in [key for key, seen in FIXES_SEEN.items() if isinstance(key, tuple)
                        and now - seen[0] > DOCTOR_SEEN_FOR]:
                FIXES_SEEN.pop(key, None)
            FIXES_SEEN[(host, start)] = FIXES_SEEN[host]

        def line(value, limit=600):
            return printable(" ".join(str(value if value is not None else "").split()))[:limit]
        fixes = [{"id": line(item.get("id"), 200), "kind": line(item.get("kind"), 40),
                  "missing": line(item.get("missing")), "title": line(item.get("title")),
                  "command": line(item.get("command"), 2000), "duration": line(item.get("duration"), 80),
                  "unsigned": item.get("unsigned") is True, "security": line(item.get("security")),
                  "terminal": item.get("terminal") is True, "needed": item.get("needed") is not False,
                  # (a choice between ways to start: its answers share "choice"; "start": the start as it would be)
                  "choice": line(item.get("choice"), 200), "start": line(item.get("start"), 2000),
                  "verdict": item.get("verdict") if item.get("verdict") in ("offered", "manual", "refused")
                  else "manual", "why": line(item.get("why")),
                  # ("steps": how many commands of sandbox-ai's own it has, each run in a terminal of the page -
                  # kind plan-fix - where the start cannot do it itself: a team's start, an id --fix-only refuses)
                  "steps": plan_fix_steps(item), "members": [line(m, 40) for m in item.get("members") or []
                                                             if isinstance(m, str)][:16]}
                 for item in plan["fixes"][:64] if isinstance(item, dict)]
        raw = {line(item.get("id"), 200): item for item in plan["fixes"][:64] if isinstance(item, dict)}
        # (only an id the terminal's --fix-only takes is one the start can be asked for; another one with commands
        # of sandbox-ai's own runs in a terminal of its own, before the start)
        for item in fixes:
            if item["verdict"] == "offered" and not FIX_ID.fullmatch(item["id"]):
                item["verdict"], item["why"] = "manual", "" if item["steps"] else "run its command yourself"
            elif item["verdict"] == "offered" and resume and (raw[item["id"]].get("options") or not own_fix_commands(
                    raw[item["id"]].get("commands"))):
                # (a resume has no --fix-only: its fixes run as commands; a change of its options is the session's)
                item["verdict"] = "manual"
                item["why"] = "change the start's options" if raw[item["id"]].get("options") else \
                    "run its command yourself"
        answer = {"fixes": fixes, "questions": plan.get("questions") if plan.get("questions") in FIX_QUESTIONS
                  else FIX_QUESTIONS[0], "mode": line(plan.get("mode"), 40)}
        if team:
            answer["before"] = True  # (a team's start takes no --fix-only: the page runs the chosen fixes first)
            if plan.get("error"):
                answer["error"] = line(plan.get("error"), 2000)
        return answer

    def preset_check(self, params, body):
        """sandbox-ai presets check NAME [--value KEY=VALUE]... [--agent AGENT]: what is missing before it starts."""
        name = params["name"]
        if not KIT_NAME.fullmatch(name):
            raise Refused(400, "no such preset", code="no-preset", params={"preset": name})
        values = body.get("values", {})
        if not isinstance(values, dict) or len(values) > 32:
            raise Refused(400, "values is {KEY: VALUE}")
        args = ["presets", "check"]
        for key, value in values.items():
            if not PRESET_KEY.fullmatch(key):
                raise Refused(400, f"no such value: {printable(key)[:64]}", code="unknown-preset-value",
                              params={"preset": name, "value": key})
            if value in (None, ""):
                continue
            args.append(f"--value={key}={one_line(value, key)}")
        agent = body.get("agent")
        if agent not in (None, "", *AGENTS):
            raise Refused(400, agent_words())
        args += [f"--agent={agent}"] if agent else []
        return self.checked(params["host"], [*args, name])

    def preset_dirs(self, params, body):
        return self.json_of(params["host"], ["presets", "dirs", "list", "--json"], 30)

    def preset_dir_add(self, params, body):
        """presets dirs add DIR: later starts read presets from there too (asked first, as preset_dirs is). One that
        sandboxes can write is refused there without --writable: that refusal is the page's question of its own
        (preset-dir-writable: {"confirm_writable": true} adds it all the same - dead-end R14)."""
        directory = clean_path(body.get("directory"), "directory")
        confirmed(body, "defaults-lower", f"preset_dirs: later starts read presets from {directory} too")
        writable = body.get("confirm_writable") is True

        def refusal(status, out, err):
            if writable or "sandbox-ai presets dirs add --writable" not in f"{err}\n{out}":
                return None
            said = printable(f"{err}\n{out}".strip().splitlines()[-1].removeprefix("sandbox-ai presets: ")
                             .split("; to read presets from it all the same", 1)[0])[:600]
            # (asked only on the host's refusal, so not in NEEDS_CONFIRM: the request alone weakens nothing)
            return Refused(400, f"{said}: send {{\"confirm_writable\": true}}", confirm="preset-dir-writable")
        return self.done(params["host"], ["presets", "dirs", "add", *(["--writable"] if writable else []), directory],
                         30, refusal=refusal)

    def preset_dir_remove(self, params, body):
        return self.done(params["host"], ["presets", "dirs", "remove", clean_path(body.get("directory"), "directory")],
                         30)

    # one run's canaries
    @staticmethod
    def canary_run(value):
        if not CANARY_RUN.fullmatch(value):
            raise Refused(400, "a run is 1-81 letters, digits, '_', '.' or '-'")
        return value

    def canary_list(self, params, body):
        """sandbox-ai canaries list RUN --json: its canary files (tokens shortened) and what happened."""
        return self.json_of(params["host"], ["canaries", "list", self.canary_run(params["run"]), "--json"], 60)

    def canary_tokens(self, params, body):
        run = self.canary_run(params["run"])
        confirmed(body, "canary-tokens", run)
        return self.json_of(params["host"], ["canaries", "list", run, "--tokens", "--json"], 60)

    def canary_resume(self, params, body):
        run = self.canary_run(params["run"])
        confirmed(body, "canary-resume", run)
        return self.done(params["host"], ["canaries", "resume", run], 120)

    # a kit, an LLM server, a VPN profile in full
    def kit_show(self, params, body):
        name = params["name"]
        if not KIT_NAME.fullmatch(name):
            raise Refused(400, "no such kit")
        return self.json_of(params["host"], ["kits", "show", "--json", "--", name], 60)

    def llm_show(self, params, body):
        if params["name"].startswith("-"):
            raise Refused(400, "no such server", code="no-server")
        return self.json_of(params["host"], ["llm", "show", params["name"], "--json"], 30)

    def vpn_show(self, params, body):
        # (a profile removed meanwhile: its refusal is said - it was shown as the profile's facts, ok false; r2 F5)
        return self.live_json(params["host"], ["vpn", "show", vpn_name(params["name"]), "--json"], 30)

    VPN_SETTINGS = ("provider", "auth-secret", "account-secret", "auth-key-secret", "exit-node", "login-server",
                    "hostname", "exit-country", "bootstrap-timeout", "bootstrap-attempts", "bootstrap-stall")

    def vpn_set(self, params, body):
        """sandbox-ai vpn set NAME --SETTING=VALUE ... (asked first: vpn-replace): the profile changed in place - the
        settings `vpn show --json` names ("settings"), each one line without a control character; "none" clears one
        (a bootstrap setting: "default"). Its keys are not touched, and no value of a secret is sent: a secret is
        named."""
        name = vpn_name(params["name"])
        settings = body.get("settings")
        if not isinstance(settings, dict) or not settings or set(settings) - set(self.VPN_SETTINGS):
            raise Refused(400, f"settings is an object of {', '.join(self.VPN_SETTINGS)}")
        args = ["vpn", "set"]
        for key in self.VPN_SETTINGS:
            if key in settings:
                value = settings[key]
                if not (isinstance(value, str) and 0 < len(value) <= 300 and value.isprintable()):
                    raise Refused(400, f"{key}: one line of at most 300 characters (\"none\" clears it)")
                args.append(f"--{key}={value}")
        confirmed(body, "vpn-replace", name)
        return self.done(params["host"], [*args, "--", name], 60)

    # logs of a directory or project, the privacy check of repositories, the activity of runs
    def logs_of(self, params, body):
        """sandbox-ai logs --json [--project PROJECT] [DIRECTORY]: one log directory, or a project's (one of them:
        without, sandbox-ai would read the log directory of the directory it runs in, this service's own or the SSH
        login's, which nobody chose)."""
        if all(body.get(key) in (None, "") for key in ("project", "directory")):
            raise Refused(400, "which logs? Name the log directory or the project", code="which-logs")
        args = ["logs", "--json"]
        if body.get("project") not in (None, ""):
            args.append(f"--project={clean_path(body['project'], 'project')}")
        if body.get("directory") not in (None, ""):
            args.append(clean_path(body["directory"], "directory"))
        return self.json_of(params["host"], args, 60)

    def connections_of(self, params, body):
        """sandbox-ai logs [--project PROJECT | DIRECTORY] --connections --wire|--response|--proxy -n COUNT: the newest
        requests of the proxy's newest log there as they went over the wire with their answers (show "wire", the
        default), with the server's answer as parsed (show "response") or the TLS proxy's debug record (show "proxy";
        written only with the default tls_debug): {"records": [...], "note": why there are none, or None}."""
        if all(body.get(key) in (None, "") for key in ("project", "directory")):
            raise Refused(400, "which logs? Name the log directory or the project", code="which-logs")
        export = body.get("export")
        if export is not None and (export not in ("curl", "python", "ruby", "hex") or not isinstance(body.get("id"), str)
                                   or not re.fullmatch(r"\d{1,12}\.\d{1,9}", body["id"])):
            raise Refused(400, "export is curl, python, ruby or hex, with the request's id (CONNECTION.N)")
        shown = body.get("show", "wire")
        if shown not in ("wire", "response", "proxy"):
            raise Refused(400, "show is wire, response or proxy")
        count = body.get("count", 20)
        if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 200:
            raise Refused(400, "count is a number from 1 to 200")
        args = ["logs"]
        if body.get("project") not in (None, ""):
            args.append(f"--project={clean_path(body['project'], 'project')}")
        if body.get("directory") not in (None, ""):
            args.append(clean_path(body["directory"], "directory"))
        if export is not None:  # (Copy as curl / Python / Ruby / hex dump: replay_export.py there; the proxy's credentials stars)
            args += ["--connections", f"--as={export}", f"--id={body['id']}"]
            status, out, err = self.run(params["host"], args, 60)
            if status != 0:
                raise self.failed(params["host"], args, status, out, err)
            return {"export": out, "note": printable(err.strip())[:500] if err.strip() else None}
        args += ["--connections", f"--{shown}", *connection_filters(body), "-n", str(count)]
        status, out, err = self.run(params["host"], args, 60)
        if status != 0:
            raise self.failed(params["host"], args, status, out, err)
        records = []
        for line in out.splitlines():
            try:
                found = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(found, dict):
                records.append(found)
        return {"records": records, "note": printable(err.strip())[:500] if not records and err.strip() else None}

    def privacy_check(self, params, body):
        """sandbox-ai privacy-check --json [--rules-dir DIR] [--project NAME] [--all] PATH...: what the next push of
        each repository would publish that should stay private (nothing is pushed)."""
        paths = [clean_path(value, "a repository") for value in strings(body.get("paths", []), "paths", 32)]
        if not paths:
            raise Refused(400, "paths: the repositories to check (absolute paths on that host)")
        args = ["privacy-check", "--json"]
        if body.get("rules_dir") not in (None, ""):
            args.append(f"--rules-dir={clean_path(body['rules_dir'], 'rules_dir')}")
        if body.get("project") not in (None, ""):
            if not (isinstance(body["project"], str) and KIT_NAME.fullmatch(body["project"])):
                raise Refused(400, "project is the name of a project rule file")
            args.append(f"--project={body['project']}")
        if flag(body, "all"):
            args.append("--all")
        # 0: nothing to keep private, 1: findings, 2: a repository was refused (no rules to check it with: its entry
        # says "checked": false and why in "refused"); any other status is a failure. A list that names no
        # repository checked nothing, whatever the status: never an all-clear (the page says "not checked" for a
        # refused one, and for an entry of an older sandbox-ai that says nothing of it when the status was 2).
        status, out, err = self.run(params["host"], [*args, *paths], 300)
        try:
            found = json.loads(out) if status in (0, 1, 2) else None
        except (ValueError, RecursionError):
            found = None
        if not (isinstance(found, list) and found and all(isinstance(entry, dict) for entry in found)):
            if status not in (0, 1, 2) or found is None and status != 2:
                raise self.failed(params["host"], args, status, out, err)
            raise Refused(502, f"sandbox-ai privacy-check on {params['host']}: nothing was checked: "
                               f"{printable((err or out).strip()[-600:])}", code="nothing-checked",
                          params={"host": params["host"]})
        if status == 2 and not any(entry.get("refused") for entry in found):
            for entry in found:  # an older sandbox-ai: the refused ones are not named, so none is an all-clear
                entry.setdefault("checked", False)
                entry.setdefault("refused", printable((err or "refused").strip()[-300:]))
        return found

    def activity(self, params, body):
        """sandbox-ai activity --json --tail N [--kind K]... [--grep TEXT] [--since TIME] [--session NAME |
        --project PATH | --log-dir DIR | --home DIR] [RUN]: the last events (JSON lines) as {"events": [...]}; the
        page polls it to follow."""
        args = ["activity", "--json", f"--tail={whole(body.get('tail', 200), 'tail', 1, 2000)}"]
        kinds = strings(body.get("kinds", []), "kinds", len(ACTIVITY_KINDS))
        if not set(kinds) <= set(ACTIVITY_KINDS):
            raise Refused(400, f"kinds are {', '.join(ACTIVITY_KINDS)}")
        args += [f"--kind={kind}" for kind in dict.fromkeys(kinds)]
        if body.get("grep") not in (None, ""):
            args.append(f"--grep={one_line(body['grep'], 'grep', 200)}")
        if body.get("since") not in (None, ""):
            if not (isinstance(body["since"], str) and ACTIVITY_SINCE.fullmatch(body["since"])):
                raise Refused(400, "since is 10m, 2h, 3d, 14:30, 2026-11-04 or an ISO time")
            args.append(f"--since={body['since']}")
        # where it is read (one of them; with none, sandbox-ai reads the log directory of the directory it runs in,
        # this service's own or the SSH login's: the page always names one): a session's, a project's default log
        # directory, a log directory, the transcripts of a sandbox HOME
        where = [key for key in ("session", "project", "log_dir", "home") if body.get(key) not in (None, "")]
        if len(where) != 1:  # never the directory this service (or the SSH login) happens to run in
            raise Refused(400, "where to read: one of session, project, log_dir and home")
        if where == ["session"]:
            args.append(f"--session={start_name(body['session'])}")
        elif where:
            option = {"project": "--project", "log_dir": "--log-dir", "home": "--home"}[where[0]]
            args.append(f"{option}={clean_path(body[where[0]], where[0])}")
        if body.get("run") not in (None, ""):
            args.append(self.canary_run(body["run"]) if isinstance(body["run"], str) else self.canary_run(""))
        status, out, err = self.run(params["host"], args, 60)
        if status != 0:
            raise self.failed(params["host"], args, status, out, err)
        events = []
        for line in out.splitlines():
            with contextlib.suppress(ValueError):
                event = json.loads(line)
                if isinstance(event, dict):
                    events.append(event)
        return {"events": events}

    # the version in full, the images, the demo device
    def version_of(self, params, body):
        return self.done(params["host"], ["version", "--verbose"], 30)

    def update_mode(self, params, body):
        """update mode --json: the mode, the last check and what it found (a newer version), the next check, the
        timer, how a copy that does not update itself is updated."""
        return self.json_of(params["host"], ["update", "mode", "--json"], 60, ok=(0,))

    def outdated(self, params, body):
        """sandbox-ai outdated --json: what runs there and has an update, as the catalogs were read last (no
        network); {"items", "count", "read", "modes", "window", "security_mode", ...}."""
        return self.json_of(params["host"], ["outdated", "--json"], 180, ok=(0,))

    def outdated_post(self, params, body):
        """{"refresh": true}: the catalogs read again there (outdated --refresh --json; changes nothing); {"update":
        true} (asked first: outdated-update; "restart": also restart the updated servers' running instances): taken
        now (outdated --update --yes --json --no-images: the images named are built in a terminal of the page - its
        kind outdated-update -, where their progress is seen; no request waits for builds of minutes each)."""
        for key in ("refresh", "update", "restart"):
            if not isinstance(body.get(key, False), bool):
                raise Refused(400, f"{key} is true or false")
        if body.get("refresh") == body.get("update", False):
            raise Refused(400, "refresh or update: one of them")
        if body.get("refresh"):
            return self.json_of(params["host"], ["outdated", "--refresh", "--json"], 600, ok=(0,))
        confirmed(body, "outdated-update", "what runs and has an update")
        return self.json_of(params["host"], ["outdated", "--update", "--yes", "--json",
                                             *(["--restart"] if body.get("restart") else []), "--no-images"],
                            3600, ok=(0, 1))

    def outdated_mode(self, params, body):
        """defaults set mcp_update_mode|toolchain_update_mode MODE, asked first (outdated-mode): "category" (mcp,
        toolchain) and "mode" (off, notify, ask, auto)."""
        category, mode = body.get("category"), body.get("mode")
        if category not in OUTDATED_KEYS:
            raise Refused(400, f"category is one of {', '.join(OUTDATED_KEYS)}")
        if mode not in OUTDATED_MODES:
            raise Refused(400, f"mode is one of {', '.join(OUTDATED_MODES)}")
        confirmed(body, "outdated-mode", f"{OUTDATED_KEYS[category]} {mode}")
        return self.done(params["host"], ["defaults", "set", OUTDATED_KEYS[category], mode], 60)

    def update_mode_set(self, params, body):
        """update mode MODE [--at WINDOW] --json, asked first (update-mode): what that host does by itself."""
        mode, at = body.get("mode"), body.get("at")
        if mode not in UPDATE_MODES:
            raise Refused(400, f"mode is one of {', '.join(UPDATE_MODES)}")
        if at not in (None, "") and (mode != "auto" or not isinstance(at, str) or not UPDATE_WINDOW.fullmatch(at)):
            raise Refused(400, "at is the window of mode auto: HH:MM or HH:MM-HH:MM")
        confirmed(body, "update-mode", mode + (f", window {at}" if at else ""))
        return self.json_of(params["host"], ["update", "mode", mode, *([f"--at={at}"] if at else []), "--json"], 180,
                            ok=(0,))

    def images(self, params, body):
        # (a host without Podman answers its refusal as JSON with its fix: the page offers that fix - the list read
        # as a refusal, never as "No images yet" - dead-end R09)
        return self.live_json(params["host"], ["images", "--json"], 120)

    def demo_status(self, params, body):
        return self.checked(params["host"], ["demo-device", "status"], 30)

    def demo_start(self, params, body):
        port = body.get("port")
        return self.done(params["host"], ["demo-device", "start",
                                          *([f"--port={whole(port, 'port', 1024, 65535)}"] if port not in (None, "")
                                            else [])], 60)

    def demo_stop(self, params, body):
        return self.done(params["host"], ["demo-device", "stop"], 30)

    # teams (sandbox-ai team): one sandbox per agent on a shared workspace, with a task board between them
    @staticmethod
    def team_name(value):
        if not (isinstance(value, str) and TEAM_NAME.fullmatch(value)):
            raise Refused(400, "a team's name is 1-20 of a-z, 0-9, '_' and '-', starting with a letter or digit",
                          code="bad-name", params={"what": "team"})
        return value

    def teams(self, params, body):
        """team list (it has no --json): [{"name", "members", "workspace"}] from its lines, in its order; a team whose
        record is damaged as {"name", "members": [], "workspace": "", "damaged": True} (deleted as any other)."""
        status, out, err = self.run(params["host"], ["team", "list"], 30)
        if status != 0:
            raise self.failed(params["host"], ["team", "list"], status, out, err)
        found = []
        for line in out.splitlines():
            match = team_line().fullmatch(line.rstrip())
            if match:
                found.append({"name": match["name"], "members": match["members"].split(", "),
                              "workspace": printable(match["workspace"].strip())[:4096]})
                continue
            match = TEAM_DAMAGED_LINE.fullmatch(line.rstrip())
            if match:
                found.append({"name": match["name"], "members": [], "workspace": "", "damaged": True})
        return found

    def team_choices(self, params, body):
        """What a new team on that host can have: its members (team.AGENTS) and the host's VPN profiles with their
        type (`vpn list --json` there, as the app's team dialog lists them). A listing that fails is said ("error");
        the team can still start without a VPN."""
        host = host_name(params["host"])
        try:
            profiles = list(team_vpn_profiles(host, lambda name, args, timeout=120, input=None:
                                              self.run(name, args, timeout, input)).values())
            error = None
        except Refused as exc:
            if exc.status != 502:  # no such host, ...: that, not an empty picker
                raise
            profiles, error = [], str(exc)
        return {"agents": list(team_agents()), "profiles": profiles, "error": error}

    def team_show(self, params, body):
        """team show NAME --json: its record, each member's state and the board's tasks."""
        return self.json_of(params["host"], ["team", "show", self.team_name(params["name"]), "--json"], 60, ok=(0,))

    def team_post(self, params, body):
        """team post NAME AGENT TASK: a task for a member, from you (after "--": a task is never an option)."""
        name, agent, task = self.team_name(params["name"]), body.get("agent"), body.get("task")
        if agent not in team_agents():
            raise Refused(400, agent_words(team_agents()))
        if not (isinstance(task, str) and task.strip() and len(task) <= 8000
                and all(c in "\n\t" or c.isprintable() for c in task)):
            raise Refused(400, "the task is text of at most 8000 characters (lines and tabs, no other control "
                               "characters)")
        return self.done(params["host"], ["team", "post", "--", name, agent, task.strip()], 60)

    def team_stop(self, params, body):
        """sandbox-ai team stop NAME (asked first: team-stop). {"keep": {member's start: [ids]}}: the page asked with
        the members' lists (GET .../keep): those items are saved first, each member's (refused: nothing stopped), and
        the stop saves nothing more (--no-keep); without "keep" the host's keep_at_stop decides."""
        name = self.team_name(params["name"])
        confirmed(body, "team-stop", name)
        if body.get("keep") is None:
            return self.done(params["host"], ["team", "stop", name], 300)
        chosen = body["keep"]
        if not isinstance(chosen, dict) or len(chosen) > 20:
            raise Refused(400, "keep is {member's start: [item ids]} of the team's members")
        plan = []
        for start, ids in chosen.items():
            start = start_name(start)
            if not start.startswith(f"{name}-"):
                raise Refused(400, f"keep: {start} is no member of team {name}")
            plan.append((start, keep_ids(ids)))
        if any(ids for _, ids in plan):
            confirmed(body, "net-keep")
        for start, ids in plan:
            if ids:
                self.done(params["host"], ["keep", start, "--yes", *(f"--only={i}" for i in ids)], 90)
        return self.done(params["host"], ["team", "stop", "--no-keep", name], 300)

    def team_keep_list(self, params, body):
        """sandbox-ai keep NAME --team --json: what each running member of the team got during its run that the
        project file lacks (the team's Stop question)."""
        return self.json_of(params["host"], ["keep", self.team_name(params["name"]), "--team", "--json"], 150, ok=(0,))

    def team_delete(self, params, body):
        name = self.team_name(params["name"])
        confirmed(body, "team-delete", name)
        return self.done(params["host"], ["team", "delete", name, "--yes"], 300)

    # the images' extensions and variants (sandbox-ai images): every value checked here as a word of its kind and
    # passed as --flag=VALUE (never read as an option); images.py checks each package, file and fragment again
    @staticmethod
    def image_target(value):
        if not (isinstance(value, str) and BUILD_TARGET.fullmatch(value)):
            raise Refused(400, f"an image is an agent ({', '.join(AGENTS)}) or a variant's name (1-30 of a-z, "
                               "0-9, '_', '.' and '-')", code="bad-name", params={"what": "image"})
        return value

    @staticmethod
    def fragment_of(body):
        """BODY's Containerfile fragment (for standard input: --fragment=-), or None."""
        fragment = body.get("fragment")
        if fragment is None:
            return None
        if not (isinstance(fragment, str) and len(fragment.encode()) <= FRAGMENT_LIMIT and "\0" not in fragment):
            raise Refused(400, f"the fragment is text of at most {FRAGMENT_LIMIT >> 10} KiB")
        return fragment

    def image_show(self, params, body):
        """images extend TARGET --json without a change: its extension as it is (packages, files, fragment,
        findings)."""
        return self.json_of(params["host"], ["images", "extend", self.image_target(params["target"]), "--json"], 60,
                            ok=(0,))

    def image_packages(self, params, body):
        return self.json_of(params["host"], ["images", "packages", self.image_target(params["target"]), "--json"],
                            180, ok=(0,))

    def image_history(self, params, body):
        target = [self.image_target(params["target"])] if params.get("target") else []
        return self.json_of(params["host"], ["images", "history", *target, "--json"], 60, ok=(0,))

    def image_extend(self, params, body):
        """images extend TARGET --add-KIND=PKG --remove-KIND=PKG (apt, npm, pip) --add-file=SRC:TARGET[:MODE]
        --remove-file=TARGET --fragment=- (on standard input) | --clear-fragment --json. A host file built into the
        image is read by every later start of it: asked first (image-file), naming it."""
        target = self.image_target(params["target"])
        args = ["images", "extend", target]
        for kind in IMAGE_KINDS:
            for change in ("add", "remove"):
                for value in strings(body.get(f"{change}_{kind}", []), f"{change}_{kind}", 64):
                    if not IMAGE_PACKAGE.fullmatch(value):
                        raise Refused(400, f"{change}_{kind}: not a package name: {printable(value)[:80]}")
                    args.append(f"--{change}-{kind}={value}")
        files = body.get("add_files", [])
        if not isinstance(files, list) or len(files) > 32:
            raise Refused(400, "add_files is a list of {source, target, mode}")
        shown = []
        for entry in files:
            if not isinstance(entry, dict) or set(entry) - {"source", "target", "mode"}:
                raise Refused(400, "a file is {source: its path on that host, target: its path in the image, mode}")
            source, where = clean_path(entry.get("source"), "a file's source"), clean_path(entry.get("target"),
                                                                                            "a file's target")
            mode = entry.get("mode") or ""
            if ":" in source + where or mode and not (isinstance(mode, str) and IMAGE_MODE.fullmatch(mode)):
                raise Refused(400, "a file is SOURCE:TARGET[:MODE] (no ':' in the paths; MODE like 0644 or 0755)")
            args.append(f"--add-file={source}:{where}{':' + mode if mode else ''}")
            shown.append(f"{source} at {where}")
        for value in strings(body.get("remove_files", []), "remove_files", 32):
            args.append(f"--remove-file={clean_path(value, 'a file in the image')}")
        fragment, clear = self.fragment_of(body), flag(body, "clear_fragment")
        if fragment is not None and clear:
            raise Refused(400, "a fragment or clear_fragment, not both")
        if fragment is not None:
            args.append("--fragment=-")
        if clear:
            args.append("--clear-fragment")
        if len(args) == 3:
            raise Refused(400, "nothing to change", code="nothing-to-change")
        if shown:
            confirmed(body, "image-file", f"{', '.join(shown)} into {target}")
        return self.json_of(params["host"], [*args, "--json"], 120, ok=(0,), input=fragment)

    def image_check(self, params, body):
        """images check TARGET [--fragment=-] --json: its findings and the final Containerfile (exit status 1:
        errors found, which is its answer)."""
        target, fragment = self.image_target(params["target"]), self.fragment_of(body)
        return self.json_of(params["host"], ["images", "check", target, *(["--fragment=-"] if fragment is not None
                                                                          else []), "--json"], 120, ok=(0, 1),
                            input=fragment)

    def image_new(self, params, body):
        """images new NAME --from AGENT [--empty] --json: a variant (localhost/AGENT-sandbox-NAME)."""
        name, agent = self.image_target(body.get("name")), body.get("from")
        if agent not in AGENTS or name in AGENTS:
            raise Refused(400, f"a variant has a name of its own and comes from {', '.join(AGENTS)}")
        return self.json_of(params["host"], ["images", "new", name, f"--from={agent}",
                                             *(["--empty"] if flag(body, "empty") else []), "--json"], 60, ok=(0,))

    def image_recipe(self, params, body):
        """images recipe RECIPE --from AGENT [--as VARIANT] (one of IMAGE_RECIPES): a variant with a ready extension."""
        recipe, agent, variant = body.get("recipe"), body.get("from"), body.get("as")
        if recipe not in IMAGE_RECIPES or agent not in AGENTS:
            raise Refused(400, f"recipe is {' or '.join(IMAGE_RECIPES)}, from {', '.join(AGENTS)}")
        extra = [] if variant in (None, "") else [f"--as={self.image_target(variant)}"]
        return self.done(params["host"], ["images", "recipe", recipe, f"--from={agent}", *extra], 60)

    def image_remove(self, params, body):
        """images remove TARGET [--keep-image]: its extension dropped (a variant's image too, unless kept)."""
        target, keep = self.image_target(params["target"]), flag(body, "keep_image")
        confirmed(body, "image-remove", f"{target}{' (its image is kept)' if keep else ''}")
        return self.done(params["host"], ["images", "remove", target, *(["--keep-image"] if keep else [])], 120)
