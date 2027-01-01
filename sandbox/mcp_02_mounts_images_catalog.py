# Part 2 of 6 of sandbox/mcp.py: not a module. mcp.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of mcp.py.
def mount_records(definition):
    """[{"path", "dev", "ino"}] of an image server's host folders, as image_command mounts them (mounted_host; the
    folder itself, never what a link in its place names)."""
    records = []
    for mount in definition.get("mounts", []):
        path = mounted_host(mount)
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            raise ValueError(f"the folder {mount.get('target')} ({path}) has become a link")
        records.append({"path": str(path), "dev": info.st_dev, "ino": info.st_ino})
    return records


TOR_USERS = {"950", "debian-tor", "tor", "_tor", "toranon"}


_ssh_keys = None


def ssh_keys_module():
    """ssh_keys.py (sandbox-ai ssh-keys): the SSH keys' servers' image fix and the variables of their start."""
    global _ssh_keys
    if _ssh_keys is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_ssh_keys_for_mcp", HERE / "ssh_keys.py")
        with LOADING:
            if _ssh_keys is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _ssh_keys = loaded
    return _ssh_keys


_services = None


def services_module():
    """services.py, loaded once: its image_file reads a file of an image (image_passwd)."""
    global _services
    if _services is None:
        spec = importlib.util.spec_from_file_location("services_for_mcp", HERE / "services.py")
        with LOADING:
            if _services is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _services = loaded
    return _services


def image_passwd(image, run=None):
    """The text of IMAGE's /etc/passwd, read without running anything of the image - as services.image_file reads
    every file of an image nobody reviewed: a container created (never started) without network, the file copied
    out of it as a tar stream read only up to 1 MiB and a header's slack (services.copy_bounded), only one regular
    file taken, the container removed. None when it cannot be read. RUN(command): podman's runner (tests)."""
    runner = None if run is None else (lambda argv, **_kwargs: run(argv))
    return services_module().image_file(image, "/etc/passwd", ["podman"], run=runner)


def passwd_uid(text, user):
    """The uid of USER in the passwd TEXT as the container engine reads it (Go's user package: each line trimmed,
    the first match), or None."""
    for line in (text or "").splitlines():
        fields = line.strip().split(":")
        if len(fields) >= 3 and fields[0].strip() == user:
            try:
                return int(fields[2].strip())
            except ValueError:
                return None
    return None


def check_tor_image_user(name, image, inspect=None, passwd=None):
    """An image server behind a tor profile must not run as tor's own user: the kill switch lets that user's
    packets out past Tor (it shares the VPN container's network namespace). The container cannot become it
    (--cap-drop=ALL, no-new-privileges), so only the image's configured user counts: refused when it is tor's
    uid, one of the usual names for it, or a name the image's own /etc/passwd (PASSWD: its text, read with
    image_passwd) gives that uid; and refused when the uid of a name cannot be found (it could be tor's)."""
    inspect = inspect or (lambda: subprocess.run(["podman", "image", "inspect", "--format", "{{.Config.User}}", image],
                                                 capture_output=True, text=True, timeout=30))
    # A user that cannot be told is refused (it could be tor's): an inspect that failed or timed out (a busy Podman)
    # never lets the server go behind Tor unchecked.
    try:
        result = inspect()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"MCP server {name}: sandbox-ai cannot tell which user its image runs as (podman image "
                         f"inspect: {exc}); behind a tor profile it must know (tor's own uid would pass the kill "
                         "switch): try again") from None
    if result.returncode != 0:
        said = (result.stderr or "").strip()[-300:] or f"exit status {result.returncode}"
        raise ValueError(f"MCP server {name}: sandbox-ai cannot tell which user its image runs as (podman image "
                         f"inspect {image}: {said}); behind a tor profile it must know. Is the image there? Add it "
                         f"again: sandbox-ai mcp add")
    user = (result.stdout or "").strip().split(":", 1)[0]
    refused = (f"MCP server {name}: its image runs as {user!r}, the user tor's kill switch lets out past Tor; it "
               "cannot go behind a tor profile (use an image with another user)")
    if user in TOR_USERS:
        raise ValueError(refused)
    tor_uid = int(launcher().load_vpn_module().runtime().TOR_UID)
    if re.fullmatch(r"[+-]?[0-9]+", user):  # a number as the engine reads it: "0950" is 950
        if int(user) == tor_uid:
            raise ValueError(refused)
        return
    if not user or user == "root":
        return
    text = passwd() if passwd is not None else image_passwd(image)
    uid = passwd_uid(text, user)
    if uid is None:
        raise ValueError(f"MCP server {name}: its image runs as {user!r}, whose uid its /etc/passwd does not say; "
                         "behind a tor profile the uid must be known (tor's own, 950, would pass the kill switch)")
    if uid == tor_uid:
        raise ValueError(refused.replace(f"{user!r}", f"{user!r} (uid {uid})", 1))


def tor_environment():
    """What a program behind Tor is told (an MCP server's container, a command server's or agent's sandbox): that it
    runs behind Tor, and the network tor maps .onion names into (its VirtualAddrNetworkIPv4); never set otherwise."""
    return launcher().load_vpn_module().tor_environment()


LIMIT_FLAGS = {"memory": "--memory", "cpus": "--cpus", "pids": "--pids"}  # (as a start's options name them)


def unenforced_limits():
    """([memory, cpus, pids: those of an image server's container that rootless Podman cannot set on this host], why
    or None), decided as for the agent's own pod (agent_sandbox.enforced_limits), a service's (services.enforceable)
    and a Bubblewrap server's scope (mcp_rootfs.limits_prefix): without a systemd user session Podman runs on
    cgroupfs, which sets none; else a controller systemd does not delegate to this user cannot be set (unknown: all
    asked for). On a Mac podman machine's VM sets them (its own systemd)."""
    if sys.platform != "linux":
        return [], None
    l = launcher()
    if not l.user_manager_running():
        return list(LIMIT_KEYS_ORDER), ("no systemd user session (rootless Podman runs on cgroupfs, which sets no "
                                        "limits; `loginctl enable-linger` or a desktop login provides one)")
    controllers = l.delegated_controllers()
    if controllers is None:
        return [], None
    names = getattr(l, "CGROUP_CONTROLLERS", {"memory": "memory", "cpus": "cpu", "pids": "pids"})
    missing = [key for key in LIMIT_KEYS_ORDER if names.get(key) not in controllers]
    if not missing:
        return [], None
    return missing, (f"the {', '.join(names[key] for key in missing)} controller{'s are' if len(missing) > 1 else ' is'} "
                     "not delegated to your user (systemd: Delegate=yes in user@.service; see sandbox-ai doctor)")


LIMIT_KEYS_ORDER = ("memory", "cpus", "pids")


def unenforced_text(name):
    """"MCP server NAME: its limits --memory ... are not enforced here (WHY)" or None (unenforced_limits)."""
    missing, why = unenforced_limits()
    if not missing:
        return None
    flags = [LIMIT_FLAGS[key] for key in missing]
    listed = flags[0] if len(flags) == 1 else ", ".join(flags[:-1]) + " and " + flags[-1]
    return (f"MCP server {name}: its limit{'s' if len(flags) > 1 else ''} {listed} "
            f"{'are' if len(flags) > 1 else 'is'} not enforced here ({why}); its /tmp stays bounded")


def seccomp_profile_file():
    """The file of the image servers' system call filter (runtime.mcp_seccomp_profile: no user namespace in a server's
    container), in sandbox-ai's data folder - on macOS in the HOME, which the podman machine has at the same path -
    named by its content's digest and written anew when it is not exactly that (a link there is replaced, never
    followed). None when SANDBOX_AI_SYSCALL_FILTER=off (Podman's own filter then), or when it cannot be written (said:
    the servers start with Podman's own)."""
    if os.environ.get(launcher().SYSCALL_FILTER_ENV) == "off":
        return None
    import hashlib  # (here: a polled `mcp list --json` loads no hashlib - test_performance_imports_083)
    data = (json.dumps(launcher().RUNTIME.mcp_seccomp_profile(), indent=1, sort_keys=True) + "\n").encode()
    folder = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "seccomp"
    path = folder / f"mcp-{hashlib.sha256(data).hexdigest()[:16]}.json"
    try:
        with contextlib.suppress(OSError):
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            with os.fdopen(fd, "rb") as stream:
                if stream.read(len(data) + 1) == data:
                    return path
        folder.mkdir(mode=0o755, parents=True, exist_ok=True)
        temporary = folder / f".{path.name}.{os.getpid()}.{os.urandom(4).hex()}"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
        return path
    except OSError as exc:
        LOG.warning("mcp", f"the MCP servers' filter of user namespaces could not be written to {folder} "
                    f"({exc.strerror or exc}): they start with Podman's own filter")
        return None


def image_command(plan, engine="podman"):
    """The podman command that runs one instance of an image server (one per connection), from its network PLAN
    (server_network: the definition - an instance's with its limits - and its one network option). The network
    option comes from the plan alone."""
    definition, network = checked_plan(plan, "image")
    limits = default_limits(definition)
    flags = [flag.replace(",size=64m,", f",size={limits['tmp']},") if flag.startswith(TMP_FOLDERS) else flag
             for flag in RUN_FLAGS]
    # --init is the host's catatonit as PID 1 (it holds the MCP pipes at /proc/1/fd and reaps the server's children):
    # not where the server is PID 1 itself ("pid1": "server"), not where the host has none and the image's ENTRYPOINT
    # is an init of its own; refused where neither is there (image_init).
    if not image_init(plan.get("server") or "?", definition):
        flags.remove("--init")
    if definition.get("tmp_exec") is True:  # (its signed entry: helpers it runs from /tmp; nosuid, nodev stay)
        flags = [flag.replace(",noexec,", ",exec,") if flag.startswith("--tmpfs=/tmp:") else flag for flag in flags]
    # Only the limits rootless Podman can set here (unenforced_limits): one it cannot set makes it refuse the
    # container, and every connection ended before the server could answer (the user, 2026-11-23).
    skipped = unenforced_limits()[0]
    profile = seccomp_profile_file()  # no user namespace in the container (security review 2026-12-21, G-04)
    flags += [f"--security-opt=seccomp={profile}"] if profile else []
    command = [engine, "run", *flags, *([f"--pids-limit={limits['pids']}"] if "pids" not in skipped else []),
               # No swap beyond the memory: Podman's default is as much again (security review 2026-12-21, R8-04).
               *([f"--memory={limits['memory']}", f"--memory-swap={limits['memory']}"] if "memory" not in skipped else [])]
    if "cpus" not in skipped:
        # Never more than the engine has (podman machine's VM on macOS): Podman refuses that (a catalog's 2 on a
        # machine with one CPU).
        command.append(f"--cpus={min(float(limits['cpus']), float(engine_cpus())):g}")
    command.append(network)
    if plan.get("vpn") and plan.get("vpn_type") == "tor":
        # Behind Tor (and only there): the server is told so, and which addresses tor gives .onion names, so that a
        # fetcher that refuses private targets takes those (an onion service) and says why it refuses others.
        command += [f"--env={key}={value}" for key, value in tor_environment().items()]
    for name in definition.get("env", []):
        command.append(f"--env={name}")  # the value comes from the environment, never the command line
    if definition.get("mounts"):
        command.append("--user=0:0")  # the mounted files belong to you, who are root in rootless podman
        for mount in definition["mounts"]:
            host = mounted_host(mount)
            # `bind`, not Podman's default rbind: what is mounted below the folder (/proc, /sys, /dev, another disk) never
            # comes along (security report M1, 2026-12-13: a server given the host's / had all of it recursively)
            command.append(f"--volume={host}:{mount['target']}:{mount.get('mode', 'ro')},bind")
    egress = plan.get("egress") or {}
    if egress.get("kind") in egress_module().PINNED:
        # Its names: only its pinned hosts (the guard, or its VPN container, writes them before each connection).
        command.append(f"--volume={egress['hosts_file']}:/etc/hosts:ro")
    if egress.get("kind") == "session" and not plan.get("vpn"):
        # Its only resolver: the stub the guard's watch runs in its namespace (mcp_session_egress.py). Behind a VPN
        # its network is the VPN container's (no --dns there): that table redirects its lookups to the stub.
        command.append(f"--dns={egress_module().SESSION_DNS}")
    return [*command, definition["image"]]


def read_source(source, fetch=None):
    """The bytes of SOURCE: an https URL or a file (at most CATALOG_LIMIT + 1)."""
    if source.startswith("https://"):
        return (fetch or fetch_catalog)(source)
    return Path(os.path.expanduser(source)).read_bytes()[:CATALOG_LIMIT + 1]


CATALOG_SECONDS = 60  # seconds a catalog's whole download may take (its socket waits 30 s for each piece)


def fetch_catalog(url, seconds=None, opener=None):
    """The bytes of the catalog at URL (at most CATALOG_LIMIT + 1), closed after: one deadline for the whole
    download - a server that drips a byte every few seconds held `mcp catalog` (and the app's page) for as long as it
    liked, the socket's timeout being that of each read - TimeoutError when it is over. A redirect to plain http is
    refused (the signature protects a signed catalog only). OPENER: urllib's, with its own TLS context."""
    return rootfs_module().read_https(url, CATALOG_LIMIT, timeout=30, opener=opener,
                                      seconds=CATALOG_SECONDS if seconds is None else seconds)


READ_TRIES = 3  # reads of a catalog's file (the catalog, rootfs.json, their signatures) before it counts as unread
READ_RETRY_SECONDS = 2  # seconds before the next read, times the reads so far


def passing(exc):
    """Whether reading a file failed for a moment - a dropped connection, a busy server (429, 5xx: GitHub's raw files
    in CI 2026-12-26 answered "Backend.max_conn reached" now and then), a timeout - and not because it is not there
    (404, 403, 410, no such file), which is read once (mcp_rootfs.passing: the toolchains' and rootfs reads too)."""
    return rootfs_module().passing(exc)


def read_again(source, fetch=None):
    """read_source(SOURCE, FETCH), read again up to READ_TRIES times when it fails for a moment (passing). A FETCH
    that hands out what was downloaded already (downloaded's: read again there) is read once."""
    if getattr(fetch, "read_again", False):
        return read_source(source, fetch)
    for attempt in range(1, READ_TRIES + 1):
        try:
            return read_source(source, fetch)
        except Exception as exc:  # noqa: BLE001 - raised as it is unless it passes
            if attempt == READ_TRIES or not passing(exc):
                raise
        time.sleep(READ_RETRY_SECONDS * attempt)


def read_signature(source, fetch=None):
    """The bytes of SOURCE.sig (read_again)."""
    return read_again(source + ".sig", fetch)


_keys = None


def release_keys():
    global _keys
    if _keys is None:
        spec = importlib.util.spec_from_file_location("release_keys_for_mcp", HERE / "release_keys.py")
        with LOADING:  # published only once loaded: another thread never sees a half-made module
            if _keys is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _keys = loaded
    return _keys


def catalog_signature(source, data, fetch=None, keys=None):
    """{"state": "good", "signer": FINGERPRINT} when SOURCE.sig is an SSH signature over DATA by a key of
    sandbox/mcp-signers (namespace sandbox-ai-mcp), {"state": "unsigned"|"bad", "reason"} otherwise. The signature
    says the catalog's servers were built from their pinned sources, audited and checked with sandbox-ai under
    Podman and Bubblewrap; it covers every image digest and rootfs hash in it."""
    k = release_keys()
    try:
        trusted = k.load(ring=k.MCP) if keys is None else keys
    except ValueError as exc:
        return {"state": "bad", "reason": str(exc)}
    try:
        signature = read_signature(source, fetch)
    except Exception as exc:  # noqa: BLE001 - not there, not reachable: unsigned, which add refuses unless asked
        gone = isinstance(exc, FileNotFoundError) or getattr(exc, "code", None) == 404
        return {"state": "unsigned", "reason": f"{source}.sig cannot be read" + ("" if gone else f" ({exc})")}
    if not trusted:
        return {"state": "unsigned", "reason": f"no MCP signing key is trusted yet ({k.MCP['signers']})"}
    try:
        verdict, detail = k.verify(data, signature, trusted, ring=k.MCP, what="catalog.json")
    except RuntimeError as exc:  # no ssh-keygen
        return {"state": "unsigned", "reason": str(exc)}
    return {"state": "good", "signer": detail} if verdict == "good" else {"state": "bad", "reason": detail}


def read_catalog(source, fetch=None, signature=False):
    """Entries of an MCP catalog (axross-mcp-catalog schema, version 1) from a file or https URL; with SIGNATURE
    (entries, catalog_signature)."""
    data = read_again(source, fetch)
    if len(data) > CATALOG_LIMIT:
        raise ValueError(f"{source}: larger than {CATALOG_LIMIT >> 20} MiB")
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError(f"{source}: not JSON") from None
    if not isinstance(document, dict) or document.get("schema") != "axross-mcp-catalog" or \
            document.get("version") != 1 or not isinstance(document.get("entries"), list):
        raise ValueError(f"{source}: not an MCP catalog (schema axross-mcp-catalog, version 1)")
    entries = [entry for entry in document["entries"] if well_formed(entry)]
    return (entries, catalog_signature(source, data, fetch)) if signature else entries


def well_formed(entry):
    """A catalog ENTRY whose fields have the types the listing and `mcp add` read: a name, texts where texts are
    expected, lists of texts or objects (a list as a name, or a number as its hosts, ended `mcp catalog` and
    `mcp add` with a traceback for every catalog). One that is not is left out."""
    def texts(value):
        return isinstance(value, list) and all(isinstance(item, str) for item in value)

    def objects(value, key):
        return isinstance(value, list) and all(isinstance(item, dict) and isinstance(item.get(key), str)
                                               for item in value)
    return isinstance(entry, dict) and isinstance(entry.get("name"), str) \
        and all(isinstance(entry[key], str) for key in ("id", "title", "kind", "image", "digest", "network")
                if entry.get(key) is not None) \
        and texts(entry.get("hosts", [])) and objects(entry.get("mounts", []), "target") \
        and objects(entry.get("env", []), "name") and isinstance(entry.get("limits", {}), dict)


def read_sidecar(source, signature, fetch=None):
    """({name: rootfs entry}, {name: limits}, problem or None) of rootfs.json beside catalog SOURCE: sandbox-ai's own
    part of the catalog - the Bubblewrap form of the servers (archive URL, SHA-256, entrypoint, user, workdir, env)
    and, optionally, the limits a server needs ("limits": {NAME: {"memory": "2g", "cpus": 2, "pids": 512}}, which
    `mcp add` takes). A file of its own, since axross reads the catalog and takes no keys it does not know; signed like
    it (rootfs.json.sig). Used only when its signature is as good as the catalog's: a signed catalog takes only a
    signed rootfs.json."""
    if not source.endswith("catalog.json"):
        return {}, {}, None
    path = source[:-len("catalog.json")] + "rootfs.json"
    try:
        data = read_again(path, fetch)
    except Exception:  # noqa: BLE001 - no rootfs.json: the catalog's servers are for Podman only
        return {}, {}, None
    own = catalog_signature(path, data, fetch)
    if own["state"] == "bad" or signature["state"] == "good" and own["state"] != "good":
        return {}, {}, f"{path}: not used ({own.get('reason', 'not signed like its catalog')})"
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        return {}, {}, f"{path}: not JSON"
    if not isinstance(document, dict) or document.get("version") != 1 or not isinstance(document.get("rootfs"), dict):
        return {}, {}, f"{path}: expected {{\"version\": 1, \"rootfs\": {{NAME: ...}}}}"
    limits = document.get("limits") if isinstance(document.get("limits"), dict) else {}
    return ({name: entry for name, entry in document["rootfs"].items() if isinstance(entry, dict)},
            {name: entry for name, entry in limits.items() if isinstance(entry, dict)}, None)


LOCAL_CATALOGS_VARIABLE = "SANDBOX_AI_LOCAL_CATALOGS"  # =1: the copies in sandbox-ai's own tree (development);
# =FOLDER (absolute): the checkouts FOLDER/sandbox-ai-mcp and FOLDER/axross-mcp-hub (a catalog's own git checkout, which
# mcp add --build builds a pending entry from, at its commit)


def default_catalogs(root=None, environ=None):
    """CATALOGS: the published, signed catalogs. The copy in sandbox-ai's own tree (projects/NAME/catalog.json, a
    development checkout's) only with SANDBOX_AI_LOCAL_CATALOGS=1 (=FOLDER: FOLDER/NAME/catalog.json, the catalogs'
    own checkouts): an installation carried such a copy, old and unsigned, and took it before the published one -
    every entry was "not signed by a trusted key". A copy's signature is checked as the published one's."""
    environ = os.environ if environ is None else environ
    root = Path(root) if root else Path(__file__).resolve().parent.parent
    wanted = environ.get(LOCAL_CATALOGS_VARIABLE) or ""
    local_wanted = wanted == "1" or os.path.isabs(wanted)
    folder = Path(wanted) if os.path.isabs(wanted) else root / "projects"
    chosen = []
    for prefix, url in CATALOGS:
        local = folder / LOCAL_CATALOGS.get(prefix, "") / "catalog.json"
        chosen.append((prefix, str(local) if local_wanted and prefix in LOCAL_CATALOGS and local.is_file() else url))
    return chosen


def downloaded(sources, fetch=None):
    """FETCH (read_source's) for the catalogs SOURCES: what catalog_entries downloads of each - the catalog, its
    signature, its rootfs.json and that one's signature - downloaded at once, each in a thread of its own, and then
    handed out as if downloaded then (the same bytes, or the same exception). One after the other they took eight
    round trips (570 ms here, seconds through Tor or a VPN); a URL not downloaded here is downloaded when asked for."""
    urls = []
    for _, source in sources:
        if source.startswith("https://"):
            urls += [source, source + ".sig"]
            if source.endswith("catalog.json"):
                rootfs = source[:-len("catalog.json")] + "rootfs.json"
                urls += [rootfs, rootfs + ".sig"]
    urls = list(dict.fromkeys(urls))
    results = {}
    if fetch is None and urls:
        # One TLS context for all, as urllib makes one per connection (the system's CAs, the host name checked): made
        # in eight threads at once, OpenSSL's locks spun for 1.4 s of CPU time.
        import ssl
        context = ssl.create_default_context()
        context.set_alpn_protocols(["http/1.1"])
        opener = rootfs_module().https_opener(context)

        def fetch(url):
            return fetch_catalog(url, opener=opener)

    def download(url):
        try:
            results[url] = (True, read_again(url, fetch))
        except Exception as exc:  # noqa: BLE001 - raised again where the URL is read, as it would have been
            results[url] = (False, exc)
    threads = [threading.Thread(target=download, args=(url,), name="mcp-catalog", daemon=True) for url in urls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    def handed_out(url):
        if url not in results:
            return read_again(url, fetch)
        ok, value = results[url]
        if not ok:
            raise value
        return value
    handed_out.read_again = True  # (read again above already)
    return handed_out


def os_reason(exc):
    """What went wrong of an OSError EXC in words ("No such file or directory"; a download's reason), without Python's
    "[Errno N]" and the path said again."""
    reason = getattr(exc, "reason", None)
    if reason is not None:
        return str(getattr(reason, "strerror", None) or reason)
    return exc.strerror or str(exc)


def catalog_entries(sources=None, fetch=None):
    """[(prefix, entry)] of all catalogs; unreachable ones are reported, not fatal."""
    found, problems = [], []
    sources = list(sources or default_catalogs())
    fetch = downloaded(sources, fetch)
    for prefix, source in sources:
        try:
            entries, signature = read_catalog(source, fetch, signature=True)
            rootfs, limits, problem = read_sidecar(source, signature, fetch)
            if problem:
                problems.append(problem)
            # The limits an entry recommends: its own "limits" (a catalog axross does not read), else rootfs.json's.
            found += [(prefix, {**entry, "_signature": signature, "_catalog": source,
                                **({"rootfs": rootfs[entry.get("name")]} if entry.get("name") in rootfs else {}),
                                **({"limits": limits[entry.get("name")]} if entry.get("name") in limits
                                   and "limits" not in entry else {})})
                      for entry in entries]
        except OSError as exc:
            if getattr(exc, "code", None) == 404:  # urllib's HTTPError
                problems.append(f"{source}: not published there (yet); pass --catalog FILE_OR_URL")
            else:
                problems.append(f"{source}: {os_reason(exc)}")
        except ValueError as exc:
            problems.append(f"{source}: {exc}")
    remember_recommended(found)
    remember_catalog_env(found)
    return found, problems


def recommended_file():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "sandbox-ai" / "mcp-recommended.json"


def catalog_env_file():
    return recommended_file().with_name("mcp-catalog-env.json")


def remember_catalog_env(found):
    """The variables each entry of FOUND (catalog_entries) declares - whether required, whether a secret - and its
    catalog's signature, kept by catalog and entry (catalog_env_file): a start asks whether a variable a definition
    needs is optional in its catalog (catalog_optional) without reading the catalog (no network at a start). An
    entry of a catalog whose signature does not verify is forgotten."""
    try:
        path = catalog_env_file()
        known = json.loads(path.read_text()) if path.is_file() else {}
        known = known if isinstance(known, dict) else {}
    except (OSError, ValueError, RecursionError):
        known = {}
    changed = False
    for _prefix, entry in found:
        catalog, ident = entry.get("_catalog"), entry.get("id") or entry.get("name")
        if not isinstance(catalog, str) or not isinstance(ident, str):
            continue
        state = (entry.get("_signature") or {}).get("state")
        if state not in ("good", "unsigned"):
            changed |= isinstance(known.get(catalog), dict) and known[catalog].pop(ident, None) is not None
            continue
        env = {v["name"]: {"required": v.get("required") is not False, "secret": v.get("secret") is not False}
               for v in entry.get("env", []) if isinstance(v, dict) and isinstance(v.get("name"), str)
               and ENV_NAME.fullmatch(v["name"])}
        kept = {"signature": state, "env": env}
        # What it pins now (its image's digest, its rootfs's SHA-256): `mcp list`, `mcp show`, doctor and a start
        # say when a definition runs another one than its catalog pins (newer_pin; mcp update takes it).
        kept.update({key: value for key, value in catalog_pin(entry).items() if value})
        # Its network and hosts too: `mcp list` and doctor tell a full server of an allowlist entry to switch to
        # its hosts without reading the catalog (cached_entry).
        if network_value(entry.get("network")) in ("none", "full", "allowlist"):
            kept["network"] = network_value(entry["network"])
            kept["hosts"] = []
            for host in [host for host in entry.get("hosts") or [] if isinstance(host, str)][:HOSTS_LIMIT]:
                with contextlib.suppress(ValueError):
                    egress_module().runtime().egress_host(host)
                    kept["hosts"].append(host)
            if own_target_entry(entry):  # (mcp list and doctor tell an egress-all one to switch: cached_entry)
                kept[TARGETS_KEY] = {"note": targets_note(entry) or ""}
                with contextlib.suppress(ValueError, TypeError, AttributeError, KeyError):
                    kept[TARGETS_KEY]["from"] = checked_target_specs(entry[TARGETS_KEY]["from"])
        if not isinstance(known.get(catalog), dict):
            known[catalog] = {}
        if known[catalog].get(ident) != kept:
            known[catalog][ident] = kept
            changed = True
    if changed:
        with contextlib.suppress(OSError):
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            write_private(path, known)


# --- a newer image of a catalog server (mcp update; the user, 2026-11-23: "add mcp update") ----------------------------
#
# A definition keeps the digest it was added with: the signed catalog pins a newer image of the same server (rebuilt,
# with new mount points or fixes), and the definition ran the old one until it was added again. Whenever a catalog is
# read (mcp catalog, add, update, the app's and the web's catalog) what it pins is kept here (remember_catalog_env);
# `mcp list`, `mcp show`, doctor and a start compare a definition with it without the network (newer_pin), and
# `mcp update [NAME...]` takes it - its signature checked again, everything else of the definition kept.

def catalog_pin(entry):
    """{"image": REF@DIGEST or None, "rootfs": SHA-256 or None}: what catalog ENTRY pins now."""
    digest, image = entry.get("digest"), entry.get("image")
    rootfs = entry.get("rootfs") if isinstance(entry.get("rootfs"), dict) else {}
    sha = rootfs.get("sha256")
    return {"image": f"{image}@{digest}" if isinstance(image, str) and isinstance(digest, str)
            and re.fullmatch(r"sha256:[0-9a-f]{64}", digest) and IMAGE_REPOSITORY.fullmatch(image) else None,
            "rootfs": sha if isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha) else None}


IMAGE_REPOSITORY = LazyRegex(r"[a-z0-9][a-z0-9._-]*(?::[0-9]{1,5})?(?:/[a-z0-9][a-z0-9._-]*)+")


def newer_pin(definition, entry=None):
    """{"image": [ITS, THE CATALOG'S] where they differ, "rootfs": [...] likewise, "signed": whether the catalog's
    signature verified (by a trusted key)} when the catalog entry DEFINITION was added from (ENTRY: as read now; else
    as its catalog was last read here, nothing downloaded) pins another image or rootfs than DEFINITION runs; None
    when it pins the same, is not known, or the definition is no catalog server's. A rootfs only where the definition
    has one; an image only where it has one (a Bubblewrap-only server's rootfs alone)."""
    if not isinstance(definition, dict) or not isinstance(definition.get("source"), str):
        return None
    if entry is not None:
        pin, signed = catalog_pin(entry), (entry.get("_signature") or {}).get("state") == "good"
    else:
        catalog, source = definition.get("catalog"), definition.get("source")
        if not isinstance(catalog, str):
            return None
        try:
            known = json_read_once(catalog_env_file())
        except (OSError, ValueError, RecursionError):
            return None
        entries = known.get(catalog) if isinstance(known, dict) else None
        cached = entries.get(source) if isinstance(entries, dict) else None
        if not isinstance(cached, dict) or cached.get("signature") not in ("good", "unsigned"):
            return None
        pin = {"image": cached.get("image"), "rootfs": cached.get("rootfs")}
        signed = cached.get("signature") == "good"
    if definition.get("signed_by") and not signed:
        return None  # (a signed server takes only a signed entry - update_plan: a pin nobody verified is no newer one)
    found = {}
    if isinstance(definition.get("image"), str) and isinstance(pin.get("image"), str) and \
            pin["image"] != definition["image"]:
        found["image"] = [definition["image"], pin["image"]]
    have = (definition.get("rootfs") or {}).get("sha256") if isinstance(definition.get("rootfs"), dict) else None
    if isinstance(have, str) and isinstance(pin.get("rootfs"), str) and pin["rootfs"] != have:
        found["rootfs"] = [have, pin["rootfs"]]
    return {**found, "signed": signed} if found else None


def short_pin(value):
    """The digest of an image REF@sha256:HEX (or a rootfs's SHA-256) as people compare them: its first 12."""
    return str(value).rpartition("@sha256:")[2][:12] if "@sha256:" in str(value) else str(value)[:12]


def newer_text(name, newer):
    """What is said of server NAME whose catalog pins NEWER (newer_pin): its image and the newer one, the command."""
    parts = []
    if "image" in newer:
        parts.append(f"image {short_pin(newer['image'][0])} -> {short_pin(newer['image'][1])}")
    if "rootfs" in newer:
        parts.append(f"rootfs {short_pin(newer['rootfs'][0])} -> {short_pin(newer['rootfs'][1])}")
    return (f"MCP server {name}: its {'signed ' if newer['signed'] else 'unsigned '}catalog pins a newer "
            f"{' and '.join(parts)}: sandbox-ai mcp update {name}" + ("" if newer["signed"] else " --unsigned")
            + " (its folders, variables, limits and network stay)")


def updated_definition(name, old, entry, fetch=None, rootfs=True):
    """Server NAME's definition OLD with what catalog ENTRY pins now: its image (the catalog's digest), and where it
    has one its rootfs (fetched, checked against the catalog's SHA-256 and unpacked with ROOTFS; else only named),
    what the image says of itself (pid1, tmp_exec), an allowlist server's hosts (what the new image reaches), and
    who signed it. Its folders, variables, limits, network, VPN and tool timeout stay as they are."""
    new = json.loads(json.dumps(old))
    pin = catalog_pin(entry)
    if "image" in old:
        if not pin["image"]:
            raise ValueError(f"MCP server {name}: its catalog entry pins no image (not published)")
        new["image"] = pin["image"]
        new.pop("built", None)  # (built here once: now the catalog's own image)
    if "rootfs" in old and pin["rootfs"] and pin["rootfs"] != old["rootfs"].get("sha256"):
        new["rootfs"] = entry_rootfs(entry, fetch) if rootfs else {**old["rootfs"], "sha256": pin["rootfs"]}
    for key in ("pid1", "tmp_exec"):
        new.pop(key, None)
        if key in entry:
            new[key] = entry[key]
    if old.get("network") == "allowlist" and entry.get("network") == "allowlist" and entry.get("hosts"):
        new["hosts"] = [str(host) for host in entry["hosts"]]
    if isinstance(entry.get("rules"), dict):  # its own rules as the catalog signs them now
        new["own_rules"] = checked_own_rules(entry["rules"], str(entry.get("name")))
    if isinstance(old.get("endpoint_entry"), dict) and isinstance(entry.get("endpoint"), dict):
        new["endpoint_entry"] = {**old["endpoint_entry"],
                                 "files": [dict(item) for item in entry["endpoint"].get("files") or []]}
    return new


def update_plan(names=(), fetch=None, catalogs=None, unsigned=False, mode=None):
    """[{"server", "state" (newer, current, refused, unknown), "image": [old, new] or None, "rootfs": likewise,
    "signed_by", "hosts": [added, removed] or None, "why", "entry"}] of the servers NAMES of your mcp.json (none: all
    of them that came from a catalog): each catalog read once (CATALOGS: these instead of each definition's own), its
    signature checked as `mcp add` checks it - a signed server takes only an entry signed by a trusted key; one added
    unsigned takes an unsigned entry with UNSIGNED, never in the security modes high and paranoid (MODE)."""
    _path, document = read_config()
    wanted = list(dict.fromkeys(names)) or sorted(document)
    unknown = [name for name in wanted if name not in document]
    if unknown:
        raise ValueError(f"no MCP server {', '.join(unknown)} in {config_file()} (sandbox-ai mcp list shows yours; a "
                         "built-in one or a team's board has no catalog image to update)")
    servers = validated({name: document[name] for name in wanted}, config_file())
    read = {}

    def entries_of(source):
        if source not in read:
            read[source] = catalog_entries(catalogs or [("c0", source)], fetch)
        return read[source]
    rows = []
    for name in wanted:
        definition = servers[name]
        row = {"server": name, "state": "unknown", "image": None, "rootfs": None, "signed_by": None, "hosts": None,
               "why": "", "entry": None}
        rows.append(row)
        source, catalog = definition.get("source"), definition.get("catalog")
        if not image_kind(definition) or not isinstance(source, str):
            row["why"] = "not a catalog server (its own definition: nothing to take from a catalog)"
            continue
        if not isinstance(catalog, str) and not catalogs:
            row["why"] = "its catalog is not recorded (added before 0.1.78): add it again, or give --catalog"
            continue
        entries, problems = entries_of(catalog if isinstance(catalog, str) else "")
        bare = source.rpartition(":")[2]
        matches = [entry for _prefix, entry in entries if entry.get("id") == source or entry.get("name") == bare]
        if not matches:
            row["why"] = f"its catalog entry {source} cannot be read now" + (f" ({'; '.join(problems)})"
                                                                             if problems else "")
            continue
        entry = matches[0]
        row["entry"] = entry
        signature = entry.get("_signature") or {"state": "unsigned", "reason": "no signature was read"}
        if signature["state"] == "bad":
            row.update(state="refused", why=f"its catalog's signature does not verify ({signature['reason']}): "
                                            "nothing of it is taken")
            continue
        if signature["state"] != "good":
            if definition.get("signed_by"):
                row.update(state="refused", why=f"it was added from a signed catalog, and the catalog read now is not "
                                                f"signed by a trusted key ({signature['reason']})")
                continue
            if mode in ("high", "paranoid"):
                row.update(state="refused", why=f"its catalog is not signed ({signature['reason']}): the security "
                                                f"mode {mode} takes nothing unsigned (the mode medium does, with "
                                                "--unsigned)")
                continue
            if not unsigned:
                row.update(state="refused", why=f"its catalog is not signed by a trusted key ({signature['reason']}): "
                                                "--unsigned takes its image anyway, as it was added")
                continue
        newer = newer_pin(definition, entry)
        row["signed_by"] = signature.get("signer") if signature["state"] == "good" else None
        if newer is None:
            row.update(state="current", why="it runs the image its catalog pins")
            continue
        row.update(state="newer", image=newer.get("image"), rootfs=newer.get("rootfs"))
        if definition.get("network") == "allowlist" and entry.get("network") == "allowlist":
            have, now = set(definition.get("hosts") or []), [str(h) for h in entry.get("hosts") or []]
            if set(now) != have:
                row["hosts"] = [sorted(set(now) - have), sorted(have - set(now))]
    return rows


def plan_line(row):
    """One line of `mcp update` (--check) for ROW of update_plan."""
    name = row["server"]
    if row["state"] != "newer":
        return f"  {name}: {row['state']} - {row['why']}"
    parts = []
    if row["image"]:
        parts.append(f"image {short_pin(row['image'][0])} -> {short_pin(row['image'][1])} ({row['image'][1]})")
    if row["rootfs"]:
        parts.append(f"rootfs {short_pin(row['rootfs'][0])} -> {short_pin(row['rootfs'][1])}")
    said = f"  {name}: " + "; ".join(parts) + (f"; signed by {row['signed_by'][:16]}" if row["signed_by"]
                                               else "; UNSIGNED (--unsigned)")
    if row["hosts"]:
        added, removed = row["hosts"]
        said += "; its hosts change: " + ", ".join([*(f"+{h}" for h in added), *(f"-{h}" for h in removed)])
    return said


def take_update(row, fetch=None, pull=True, out=print):
    """What `mcp update` does for ROW ("newer", of update_plan): the definition of the server with what its catalog
    entry pins now (updated_definition; its folders, variables, limits, network and VPN kept), the image pulled by
    its digest first (PULL; a failed pull raises CalledProcessError and leaves the definition as it was), then
    written. Returns the new definition, None where another start took it meanwhile."""
    name = row["server"]
    with config_lock():
        old = validated({name: read_config()[1][name]}, config_file())[name]
    new = updated_definition(name, old, row["entry"], fetch)
    new["signed_by"] = row["signed_by"] if row["signed_by"] else None
    new = validated_image(new, f"MCP server {name}")
    if new == old:
        return None
    if pull and "image" in new and new["image"] != old.get("image"):
        check_pull_room(name, row["entry"])
        pull_image(new["image"], name, out)
    write_definition(name, new)
    LOG.info("mcp", f"{name} updated: {old.get('image')} -> {new.get('image')}"
                    + (f", rootfs {new['rootfs']['sha256'][:12]}" if "rootfs" in new else ""))
    refresh_burp_jar(name, old, new, out)
    if "endpoint_entry" in new and old.get("image") != new.get("image"):
        out(f"sandbox-ai mcp: {name}: its image carries new files for your machine - sandbox-ai mcp endpoint {name} "
            "files writes them; copy them there again (until then it runs the files it has)")
    row["old"] = old
    return new


def auto_updatable(definition):
    """Whether server DEFINITION may be updated by a start by itself: added from a catalog entry whose signature
    checked (signed_by), never one built here (mcp add --build), with an image (or a rootfs) its catalog pins."""
    return isinstance(definition, dict) and bool(definition.get("signed_by")) and "built" not in definition \
        and isinstance(definition.get("source"), str) and image_kind(definition)


def auto_update(names, out=print, say=print, fetch=None, mode=None, pull=True):
    """The start's own update (the user, 2026-12-03: MCP servers are updated automatically at the start): of the
    servers NAMES of your mcp.json that are auto_updatable and whose catalog (as last read here) pins a newer image,
    each is taken as `mcp update NAME --yes` takes it - the catalog read again, its signature checked, the image
    pulled by its digest (OUT: the pull's progress), everything else of the definition kept - and said in one line
    (SAY): server, old -> new image. A running instance of it serves its starts on with the old image and the start
    gets an instance of its own (start_instance: another definition, NAME.HASH); that is said too. What does not
    work (no network, registry down, the signature not good any more) never fails the start: it goes on with the
    image it has, the old hint line said with why. The tools of the new image are pinned as before (mcp_pins): a
    changed tool is asked at its first connection, nothing is approved here. Returns the names updated."""
    try:
        mine = validated(read_config()[1], config_file())
    except (OSError, ValueError):
        return []
    updated = []
    for name in dict.fromkeys(names):
        definition = mine.get(name)
        newer = newer_pin(definition) if auto_updatable(definition) else None
        if not newer or not newer["signed"]:
            continue
        try:
            row = update_plan([name], fetch=fetch, mode=mode)[0]
            if row["state"] != "newer":
                if row["state"] == "refused":
                    say(newer_text(name, newer) + f" - not updated now: {row['why']}")
                continue
            new = take_update(row, fetch, pull, out)
        except Exception as exc:  # noqa: BLE001 - offline, registry down, a bad signature: the start goes on as it was
            LOG.warning("mcp", f"{name}: the update at the start did not happen", exc)
            say(newer_text(name, newer) + f" - not updated now: {exc}")
            continue
        if new is None:
            continue
        old = row["old"]
        parts = []
        if old.get("image") != new.get("image"):
            parts.append(f"image {short_pin(old.get('image'))} -> {short_pin(new.get('image'))}")
        if (old.get("rootfs") or {}).get("sha256") != (new.get("rootfs") or {}).get("sha256"):
            parts.append(f"rootfs {short_pin((old.get('rootfs') or {}).get('sha256'))} -> "
                         f"{short_pin((new.get('rootfs') or {}).get('sha256'))}")
        running = instances(name)
        say(f"MCP server {name}: updated at the start to the newer image its signed catalog pins ("
            + " and ".join(parts) + "; its folders, variables, limits and network stay; sandbox-ai defaults set "
            "mcp_auto_update false keeps what runs)"
            + (f"; {', '.join(running)} run{'s' if len(running) == 1 else ''} for other starts with the old one "
               "until restarted (sandbox-ai mcp restart " + name + "), this start gets an instance of its own"
               if running else ""))
        updated.append(name)
    return updated


def update_servers(names=(), check=False, yes=False, pull=True, unsigned=False, mode=None, stop_running=False,
                   out=print, ask=None, fetch=None, catalogs=None, restart=False):
    """sandbox-ai mcp update [NAME...]: the servers of yours whose catalog pins a newer image (update_plan) get it -
    each image pulled by its digest (PULL), a rootfs fetched and checked - with everything else of their definition
    kept; asked first (ASK(question) -> bool; None: on a terminal, else refused without YES). CHECK: only said. Their
    running instances run on as they were until stopped (STOP_RUNNING: stopped now); a start meanwhile gets an
    instance of its own with the new image; RESTART: restarted now in place (restart_instances: the starts they serve
    reach the new image at their next connection). Burp in host mode: the extension jar of the new image written
    for your Burp (load it there again). {"servers": [row without its entry], "updated": [names], "stopped": [...],
    "restarted": [...], "not_restarted": [{"instance", "why"}]}"""
    if restart and stop_running:
        raise ValueError("--stop ends the running instances, --restart starts them again with the new image: choose one")
    rows = update_plan(names, fetch=fetch, catalogs=catalogs, unsigned=unsigned, mode=mode)
    shown = [{key: value for key, value in row.items() if key != "entry"} for row in rows]
    result = {"servers": shown, "updated": [], "stopped": [], "restarted": [], "not_restarted": []}
    newer = [row for row in rows if row["state"] == "newer"]
    for row in rows:
        if row["state"] != "newer" and (names or row["state"] in ("refused",)):
            out(plan_line(row))
    if not newer:
        out("sandbox-ai mcp: " + ("every server of yours runs the image its catalog pins" if not names else
                                  "nothing to update"))
        return result
    out(f"sandbox-ai mcp: {len(newer)} server{'s' if len(newer) > 1 else ''} of yours with a newer image of its "
        "catalog (their folders, variables, limits and network stay):")
    for row in newer:
        out(plan_line(row))
    if check:
        return result
    if not yes:
        if ask is None and not sys.stdin.isatty():
            raise ValueError("nothing updated: asked first on a terminal; give --yes to update without the question "
                             "(sandbox-ai mcp update --check lists what would change)")
        question = f"Update {', '.join(row['server'] for row in newer)} now (each image pulled by its digest)?"
        if not (ask or launcher_ask)(question):
            out("sandbox-ai mcp: nothing updated")
            return result
    for row in newer:
        name = row["server"]
        new = take_update(row, fetch, pull, out)
        if new is None:
            continue
        result["updated"].append(name)
        running = instances(name)
        if running and restart:
            done = restart_instances(name, out=out)
            result["restarted"] += done["restarted"]
            result["not_restarted"] += done["not_restarted"]
        elif running and stop_running:
            for instance in running:
                stop(instance)
            result["stopped"] += running
            out(f"sandbox-ai mcp: {name} updated; stopped {', '.join(running)}: the next start that uses it starts "
                "the new image")
        elif running:
            out(f"sandbox-ai mcp: {name} updated; it runs ({', '.join(running)}) with the old image until it is "
                f"restarted (sandbox-ai mcp restart {name}) or stopped (sandbox-ai mcp stop {name}); a start "
                "meanwhile gets an instance of the new one")
        else:
            out(f"sandbox-ai mcp: {name} updated ({short_pin(new.get('image') or new['rootfs']['sha256'])})")
    return result


def refresh_burp_jar(name, old, new, out=print):
    """After `mcp update` of Burp in host mode (NEW: its definition now): the extension jar of the new image written
    for your Burp (burp.extension), said with what to do in Burp; a failure is said, never an error of the update."""
    B = burp_module()
    if not B.is_burp(new) or new["burp"].get("mode") != "host" or old.get("image") == new.get("image"):
        return None
    try:
        written = B.extension(new)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        out(f"sandbox-ai mcp: {name}: the extension jar of the new image was not written ({exc}): sandbox-ai mcp burp "
            f"extension --as {name}")
        return None
    out(f"sandbox-ai mcp: {name}: the extension jar of the new image is written for your Burp: {written['path']} "
        f"(SHA-256 {written['sha256'][:16]}...): in Burp, Extensions, remove the old one and Add this file again")
    return written


# --- an instance that runs an older image, restarted in place (mcp restart, mcp update --restart) ----------------------
#
# A running instance keeps what it was started with: after `mcp update` (or `mcp set`) its supervisor still starts
# each connection's container from the old image. `mcp list`, `mcp show`, the app and `sandbox-ai outdated` say so
# (older_instances); `mcp restart NAME` stops each running instance and starts it again under the same instance name,
# as its start started it (that start's options, its VPN), so the start's sandbox - which has the instance's socket
# folder bound, kept in place by emptied() - reaches the new image at its next connection.

RESTART_EFFECT = ("its open MCP connections end now (a tool call under way fails); each start it serves reaches the "
                  "new image with its next connection to it - Claude Code: /mcp, Reconnect; Codex and OpenCode when "
                  "the agent starts again (sandbox-ai kits restart-agent START in its sandbox, or sandbox-ai resume "
                  "START --restart)")


def older_instances(name, definition=None, running=None):
    """[{"instance", "runs", "defined"}]: the running instances of server NAME (RUNNING: instances(NAME), when known)
    whose image (a Bubblewrap instance: its rootfs's SHA-256) is another than DEFINITION (default: its definition now)
    names - started before it was updated."""
    definition = definitions().get(name) if definition is None else definition
    if not isinstance(definition, dict):
        return []
    found = []
    for instance in instances(name) if running is None else running:
        state = load_state(instance)
        if isinstance(state.get("rootfs"), str) and isinstance(definition.get("rootfs"), dict):
            runs, defined = state["rootfs"], definition["rootfs"].get("sha256")
        elif isinstance(state.get("image"), str) and isinstance(definition.get("image"), str):
            runs, defined = state["image"], definition["image"]
        else:
            continue
        if runs != defined:
            found.append({"instance": instance, "runs": runs, "defined": defined})
    return found


def older_text(name, older):
    """What is said of server NAME whose instances OLDER (older_instances) run an older image than it defines."""
    labels = ", ".join(item["instance"] for item in older)
    item = older[0]
    return (f"MCP server {name}: {labels} run{'s' if len(older) == 1 else ''} {short_pin(item['runs'])}, its "
            f"definition names {short_pin(item['defined'])} (updated since it started): sandbox-ai mcp restart "
            f"{name}")


def restart_instances(name, out=print, only_older=False):
    """Each running instance of server NAME (ONLY_OLDER: those that run an older image, older_instances) stopped and
    started again as it was started, under its own instance name: for a start (its mcp.json's started_for) with that
    start's options; on its own (mcp start) with its backend and VPN. One that borrows a run's tunnel is left (it
    comes up again with that run's next start). {"restarted": [...], "not_restarted": [{"instance", "why"}]}."""
    if name not in definitions():
        raise ValueError(f"no MCP server {name}; sandbox-ai mcp list shows them")
    chosen = [item["instance"] for item in older_instances(name)] if only_older else instances(name)
    result = {"restarted": [], "not_restarted": []}
    if not chosen:
        out(f"sandbox-ai mcp: {name}: " + ("no instance of it runs an older image" if only_older else
                                           "no instance of it runs"))
        return result
    for instance in chosen:
        state = load_state(instance)
        if state.get("lent_by"):
            why = (f"it borrows the tunnel of the run {state['lent_by']}: it gets the new image with that start's "
                   "next start")
            result["not_restarted"].append({"instance": instance, "why": why})
            out(f"sandbox-ai mcp: {instance} not restarted: {why}")
            continue
        try:
            a, vpn = restart_arguments(instance, state)
        except (ValueError, KeyError, OSError) as exc:
            why = f"how it was started cannot be told again ({exc}): stop it (sandbox-ai mcp stop {instance})"
            result["not_restarted"].append({"instance": instance, "why": why})
            out(f"sandbox-ai mcp: {instance} not restarted: {why}")
            continue
        with server_lock(instance):
            stop_locked(instance, quiet=True)
            try:
                ensure_running_locked(name, a, vpn, instance)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                LOG.warning("mcp", f"{instance}: stopped for its restart, and its new start failed", exc)
                why = (f"stopped, and its new start failed ({exc}); the starts it served reach it again once it "
                       f"runs: sandbox-ai mcp start {name}")
                result["not_restarted"].append({"instance": instance, "why": why})
                out(f"sandbox-ai mcp: {instance}: {why}")
                continue
        LOG.info("mcp", f"{instance}: restarted ({load_state(instance).get('image') or load_state(instance).get('rootfs')})")
        result["restarted"].append(instance)
    if result["restarted"]:
        out(f"sandbox-ai mcp: restarted {', '.join(result['restarted'])}: {RESTART_EFFECT}")
    return result


def restart_arguments(instance, state):
    """(launcher arguments, VPN) to start INSTANCE again as STATE (its mcp.json) says it was started: for a kept start
    (started_for) that start's own, checked as its next start checks them; else a server started on its own."""
    started_for = state.get("started_for") if isinstance(state.get("started_for"), dict) else {}
    vpn = state.get("vpn") if isinstance(state.get("vpn"), str) else None
    if isinstance(started_for.get("start"), str):
        sessions = starts_module().module("sessions")
        # For the run it serves, while that runs: that run's own project file, as its start read it (started_project).
        record = net_module().running().get(started_for["run"]) if isinstance(started_for.get("run"), str) else None
        a = start_arguments(sessions.load(started_for["start"]), run=record)
        if isinstance(started_for.get("run"), str):
            a.run_id = started_for["run"]
        a.started_for = started_for
        return a, vpn
    backend = "bwrap" if state.get("backend") == "bwrap" else "podman"
    a = launcher().parse_args(["codex", "--backend", backend])
    a.mcp_workspace = None
    if isinstance(state.get("podman_url"), str):
        a.podman_url = state["podman_url"]
    return a, vpn


def configured_mode():
    """The security mode of your defaults (defaults.json "mode"), else medium."""
    with contextlib.suppress(OSError, ValueError, RecursionError, AttributeError):
        mode = json.loads(Path(launcher().defaults_file()).read_text()).get("mode")
        if mode in ("open", "lax", "low", "medium", "high", "paranoid"):
            return mode
    return "medium"


def launcher_ask(question):
    """QUESTION on the terminal, yes or no (no by default)."""
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes", "j", "ja")


def cached_entry(definition):
    """{"network", "hosts"} of the catalog entry DEFINITION was added from, as that catalog was last read here
    (catalog_env_file; nothing is downloaded), or None."""
    catalog, source = definition.get("catalog"), definition.get("source")
    if not isinstance(catalog, str) or not isinstance(source, str):
        return None
    try:
        known = json_read_once(catalog_env_file())
    except (OSError, ValueError, RecursionError):
        return None
    entries = known.get(catalog) if isinstance(known, dict) else None
    entry = entries.get(source) if isinstance(entries, dict) else None
    if not isinstance(entry, dict) or entry.get("signature") not in ("good", "unsigned") or "network" not in entry:
        return None
    return {"network": network_value(entry["network"]), "hosts": list(entry.get("hosts") or []),
            **({TARGETS_KEY: entry[TARGETS_KEY]} if isinstance(entry.get(TARGETS_KEY), dict) else {})}


def catalog_optional(definition, variable):
    """True when the catalog entry DEFINITION was added from declares VARIABLE optional and no secret (explicitly:
    "required": false, "secret": false), as that catalog was last read here (catalog_env_file; nothing is
    downloaded) - and, for a definition added from a signed catalog, signed by a trusted key then too. A definition
    added before 0.1.95 made such a variable required (`mcp add --env NAME`): it is left out when it has no value."""
    catalog, source = definition.get("catalog"), definition.get("source")
    if not isinstance(catalog, str) or not isinstance(source, str):
        return False
    try:
        known = json_read_once(catalog_env_file())
    except (OSError, ValueError, RecursionError):
        return False
    entries = known.get(catalog) if isinstance(known, dict) else None
    entry = entries.get(source) if isinstance(entries, dict) else None
    if not isinstance(entry, dict) or entry.get("signature") not in ("good", "unsigned") or \
            (definition.get("signed_by") and entry.get("signature") != "good"):
        return False
    declared = entry.get("env", {}).get(variable) if isinstance(entry.get("env"), dict) else None
    return isinstance(declared, dict) and declared.get("required") is False and declared.get("secret") is False


def remember_recommended(found):
    """The limits the entries of FOUND (catalog_entries) recommend, kept by catalog and entry (recommended_file): `mcp
    list` compares a definition with them without reading the catalog again (it is asked every few seconds)."""
    try:
        path = recommended_file()
        known = json.loads(path.read_text()) if path.is_file() else {}
        known = known if isinstance(known, dict) else {}
    except (OSError, ValueError, RecursionError):
        known = {}
    changed = False
    for _prefix, entry in found:
        catalog, ident = entry.get("_catalog"), entry.get("id") or entry.get("name")
        if not isinstance(catalog, str) or not isinstance(ident, str):
            continue
        limits = recommended_limits(entry)
        if known.get(catalog, {}).get(ident) != limits:
            known.setdefault(catalog, {})[ident] = limits
            changed = True
    if changed:
        with contextlib.suppress(OSError):
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            write_private(path, known)


def below_recommended(definition):
    """{key: the catalog's value} of the limits DEFINITION has below what its catalog entry recommends (as its catalog
    was last read here: recommended_file), {} when none or not known."""
    catalog, ident = definition.get("catalog"), definition.get("source")
    try:
        known = json_read_once(recommended_file())
        wanted = known.get(catalog, {}).get(ident) if isinstance(known, dict) else None
        wanted = checked_limits(wanted) if isinstance(wanted, dict) else {}
    except (OSError, ValueError, AttributeError, RecursionError):
        return {}
    have = default_limits(definition) or {}
    below = {}
    for key, value in wanted.items():
        mine = have.get(key)
        if mine in (None, "none"):
            continue
        number = size_mib if key in ("memory", "tmp") else float
        try:
            if number(mine) is not None and number(value) is not None and number(mine) < number(value):
                below[key] = value
        except (TypeError, ValueError):
            continue
    return below


def find_entry(entries, name):
    """The entry NAME (or PREFIX:NAME) names; ambiguity is an error."""
    prefix, _, bare = name.rpartition(":")
    matches = [(p, e) for p, e in entries if e.get("name") == bare and (not prefix or p == prefix
                                                                        or e.get("id") == name)]
    if not matches:
        raise ValueError(f"no catalog entry {name}; see sandbox-ai mcp catalog")
    if len(matches) > 1:
        each = ", ".join(f"sandbox-ai mcp add {p}:{bare} for the one of {catalog_label(e.get('_catalog') or p)}"
                         for p, e in matches)
        raise ValueError(f"{name} is in several catalogs: {', '.join(p + ':' + bare for p, _ in matches)}; name the "
                         f"one you want - {each}")
    return matches[0][1]


MOUNT_HELP = ("--mount TARGET=HOST[:ro|rw]: TARGET is the folder inside the server's container, HOST the folder on "
              "this machine (read-only unless :rw; a writable one that is not there yet is created; HOST default: the "
              "folder's default - /work an exchange folder of the session that uses the server, any other a folder "
              "of the server's own; for /work also exchange, empty - a folder only the server sees - or workspace, "
              "the start's project: read-only unless :rw)")
START_MOUNT_HELP = ("--mcp-mount NAME:TARGET=HOST[:ro|rw]: TARGET is the folder inside the server NAME's container, HOST "
                    "the folder on this machine (read-only unless :rw; a writable one that is not there yet is created); for "
                    "/work also exchange (the default: a folder of the session, the agent's /mcp/NAME), empty (only "
                    "the server sees it) or workspace (the start's project: read-only unless :rw)")


def this_machine():
    """"this machine (NAME)": where `mcp add` runs is said by its name too - run on another host (sandbox-ai hosts run,
    the app's or the web's Add on a host), "this machine" alone was read as the machine the human sat at (user report
    2026-11-19: "the app tries to create the folder locally, not on the remote host")."""
    import socket
    try:
        name = "".join(c for c in socket.gethostname() if c.isprintable() and not c.isspace())[:64]
    except OSError:
        name = ""
    return f"this machine ({name})" if name else "this machine"


# Where a sandbox sees its folders (agent_sandbox: the workspace at /work, the others at /workspaces/NAME): a HOST
# folder of `mcp add --mount` given as one of these, and not there, is the agent's view of a folder (an agent that
# told the human the command wrote its own /work; user report 2026-11-20: "--mount /work=/work:rw: /work is not there
# and cannot be created (/ is not a folder you can write)").
SANDBOX_PLACES = ("/work", "/workspaces")


def running_workspaces():
    """[(start name, its main workspace on this machine)] of the starts running here (their run.json), at most 5; []
    when none can be read. Plain reads: said in a refusal, no Podman asked."""
    found = []
    try:
        directories = net_module().run_dirs()
    except Exception:  # noqa: BLE001 - only a hint
        return []
    for directory in directories:
        try:
            entries = sorted(Path(directory).iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                record = json.loads((entry / "run.json").read_text())
                os.kill(int(record["pid"]), 0)
            except (OSError, ValueError, RecursionError, KeyError, TypeError):
                continue
            workspace, name = record.get("workspace"), record.get("name") or record.get("start") or entry.name
            if isinstance(workspace, str) and os.path.isabs(workspace) and record.get("kind", "agent") == "agent" \
                    and (str(name), workspace) not in found:
                found.append((str(name), workspace))
    return found[:5]


def sandbox_path_hint(value, path):
    """" HOST is a folder of this machine ...": what is said of the --mount VALUE whose HOST folder PATH is not there
    when PATH is where a sandbox sees a folder (SANDBOX_PLACES) - with the workspaces of the starts running here as the
    fix, read-only unless VALUE asked for writable; "" for any other PATH."""
    text = str(path)
    place = next((place for place in SANDBOX_PLACES if text == place or text.startswith(place + "/")), None)
    if place is None:
        return ""
    # A folder of this machine below the place that is there (a /work of its own, its project's folders in it): PATH
    # is a folder of this machine's own tree, made like any other - only one whose nearest folder that is there is the
    # place itself (or above it) reads like a sandbox's view.
    there = Path(text).parent
    while not there.exists() and there != there.parent:
        there = there.parent
    if str(there).startswith(place + "/"):
        return ""
    printable = shown_text
    target = str(value).partition("=")[0]
    starts = running_workspaces()
    # Read-only, as the catalogs' analysis servers want their folder (radare2, binwalk: "read-only is enough"); :rw
    # stays the human's choice.
    fix = ("; ".join(f"{printable(name)}: --mount {printable(target)}={printable(folder)}:ro"
                     for name, folder in starts) if starts else
           f"--mount {printable(target)}=/path/of/your/project:ro on this machine")
    return (f" HOST is a folder of {this_machine()}, not a path inside a sandbox: {printable(text)} is where a sandbox "
            "sees its workspace (an agent that wrote the command gave its own view of the folder). Give the folder on "
            f"this machine that the sandbox shows there - " + ("the workspace of the start running here: " if starts
                                                               else "") + fix
            + (" (read-only is enough to analyze it; :rw only where the server must write)"
               if str(value).endswith(":rw") else ""))


# The folders every server's image has for mounts (the user, 2026-11-22): a HOST naming one of them was meant as a
# folder of the container.
CONTAINER_FOLDERS = ("/work", "/work_ro", "/work_rw", "/app", "/srv")


def container_side_hint(value, host):
    """A sentence for --mount VALUE whose HOST (the right side) is one of CONTAINER_FOLDERS, the folders of the server's
    container: the right side is a folder of this machine; '' otherwise."""
    folder = os.path.normpath(host or "")
    if folder not in CONTAINER_FOLDERS:
        return ""
    target = str(value).partition("=")[0]
    return (f" {folder} reads like a folder of the server's container, but the right side of = is a folder on "
            f"{this_machine()}, the left side ({shown_text(target)}) the folder in the container: to fill the container's "
            f"{folder}, give --mount {folder}=/a/folder/here" + (":rw" if str(value).endswith(":rw") else "") + ".")


# --- folder defaults (user 2026-11-22: "alle mcp server sollten bzgl. /work pfad defaults haben, sodass sie simpel und
# fast hinzugefügt werden können"): `mcp add NAME` needs no --mount. A folder the catalog entry declares and --mount
# leaves out gets its default, with the mode the entry declares (declared_mode: read-only unless it says the server
# writes there):
#   /work           WORKSPACE_HOST ("@workspace" in the definition, "the start's workspace"): the first workspace of the
#                   start that uses the server, bound at each start (start_folders) in an instance of that workspace's
#                   own (instance_for: NAME.HASH of the folder). A running server is shared by its starts, so one bound to
#                   a workspace serves only starts of that very workspace: one project's files never reach another
#                   project's agent, and NAME itself never runs bound (image_command refuses the marker).
#   any other one   a folder of the server's own, own_folders_root()/NAME/TARGET under sandbox-ai's data directory, made
#                   0700 at add (make_own_folder: never through a symbolic link; its warning of sandbox-ai's own folders
#                   is not said of it). A server bound to the start's workspace mounts each workspace's own instead
#                   (workspace_folder: .workspaces/KEY/TARGET below it): its instances never share one (security
#                   review 2026-11-22: binwalk's /out held one project's extracted files for another's agent).
# --mount TARGET=HOST wins; --mount TARGET=default (add, set) is the default again.

WORKSPACE_HOST = "@workspace"
DEFAULT_HOST = "default"
WORKSPACE_TARGET = "/work"
# /work is one of four (user 2026-12-13, after the security report M1: "we use a and b and this has to be choosen by
# start of mcp server, default is b with the warning of diskspace usage"; mcp_exchange.py): EXCHANGE_HOST, the
# default - an empty folder of the session that the server has as /work and the agent as /mcp/SERVER; EMPTY_HOST - the
# same, only the server sees it; WORKSPACE_HOST - the start's project, only where chosen; a folder of yours (never
# mounted recursively). The first two are markers like the third: resolved at each start (start_folders).
EXCHANGE_HOST = "@exchange"
EMPTY_HOST = "@empty"
FOLDER_MARKERS = (WORKSPACE_HOST, EXCHANGE_HOST, EMPTY_HOST)
SESSION_MARKERS = (EXCHANGE_HOST, EMPTY_HOST)  # (a folder of the session: made for it, removed with it)


def folder_word(host):
    """"workspace", "exchange" or "empty" for a marker HOST (or its word), else None (a folder, default, anything)."""
    word = exchange_module().word_of(host) if isinstance(host, str) else None
    return word


def marker_of(word):
    """The marker (FOLDER_MARKERS) of a folder WORD, as a definition keeps it."""
    return "@" + word


_exchange = None


def exchange_module():
    """mcp_exchange.py (the words, sizes and free space of the exchange folder), loaded once."""
    global _exchange
    if _exchange is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_exchange_for_mcp", HERE / "mcp_exchange.py")
        with LOADING:
            if _exchange is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _exchange = loaded
    return _exchange


def own_folders_root():
    """Where the servers' own folders are: sandbox-ai's data directory's mcp-folders/ (one folder per server below)."""
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "mcp-folders"


def folder_slug(target):
    """The name of the own folder for TARGET (/out: out; /a/b: a__b; never a dot file's name)."""
    slug = str(target).strip("/").replace("/", "__")
    return "_" + slug if not slug or slug.startswith(".") else slug


def own_folder(name, target):
    """The folder of server NAME's own for its TARGET (its default for a folder other than /work)."""
    return own_folders_root() / server_of(name) / folder_slug(target)


WORKSPACES_FOLDER = ".workspaces"  # below a server's own folders: one folder per workspace (never a slug: no dot)


def workspace_key(workspace):
    """The name of WORKSPACE's folders below a server's own (its resolved path's digest)."""
    import hashlib
    return hashlib.sha256(str(workspace).encode("utf-8", "surrogateescape")).hexdigest()[:16]


def workspace_folder(name, target, workspace):
    """Server NAME's own folder for TARGET as an instance bound to the start's WORKSPACE has it: one of that
    workspace's own (start_folders) - never the one the instances of other workspaces write."""
    return own_folders_root() / server_of(name) / WORKSPACES_FOLDER / workspace_key(workspace) / folder_slug(target)


def is_own_folder(name, target, host):
    """Whether HOST is server NAME's own folder for TARGET (own_folder)."""
    return isinstance(host, str) and host not in FOLDER_MARKERS and \
        os.path.normpath(os.path.expanduser(host)) == os.path.normpath(own_folder(name, target))


def is_workspace_folder(name, target, host):
    """Whether HOST is server NAME's own folder for TARGET as an instance bound to a workspace has it
    (workspace_folder, of whichever workspace)."""
    if not isinstance(host, str) or host in FOLDER_MARKERS:
        return False
    path = Path(os.path.normpath(os.path.expanduser(host)))
    key = path.parent.name
    return path.name == folder_slug(target) and len(key) == 16 and all(c in "0123456789abcdef" for c in key) \
        and path.parent.parent == Path(os.path.normpath(own_folders_root() / server_of(name) / WORKSPACES_FOLDER))


def managed_folder(name, target, host):
    """Server NAME's own folder for TARGET as it resolves, when HOST is exactly that folder - its own (own_folder) or
    a workspace's (workspace_folder: .workspaces/KEY/SLUG) - named by sandbox-ai's data directory as this
    environment names it or as it resolves (a HOME behind a link, a definition written under the other spelling);
    None for anything else: sandbox-ai's data directory itself, mcp-folders, the server's folder, another server's
    or another target's folder. What check_image_mounts says nothing of as "sandbox-ai's own folder": a folder
    sandbox-ai made for that server alone, 0700, never through a link (make_own_folder), which holds nothing
    sandbox-ai reads - its approvals, rules, trust store, logins and records are elsewhere and are not below it."""
    if not isinstance(host, str) or host in FOLDER_MARKERS or not isinstance(target, str):
        return None
    given = Path(os.path.normpath(os.path.expanduser(host)))
    named = own_folders_root().parent
    try:
        real = named.resolve()
    except (OSError, RuntimeError):
        real = Path(os.path.normpath(named))
    slug, key = folder_slug(target), given.parent.name
    below = Path(own_folders_root().name) / server_of(name)
    for data in dict.fromkeys([Path(os.path.normpath(named)), real]):
        if given == data / below / slug:
            return real / below / slug
        if given == data / below / WORKSPACES_FOLDER / key / slug and len(key) == 16 and \
                all(c in "0123456789abcdef" for c in key):
            return real / below / WORKSPACES_FOLDER / key / slug
    return None


def shared_folder(workspace):
    """What WORKSPACE (a start's first workspace) is when it is no folder of one project but one your other programs
    share - "the root directory", "your HOME directory", "the temporary directory", "XDG_RUNTIME_DIR" (the folder
    itself, or one that holds it) - else None. Such a workspace is yours to give the agent (the launcher says its
    risk); it is never what an MCP server gets by default (start_folders)."""
    import tempfile
    try:
        workspace = Path(workspace).resolve()
    except (OSError, RuntimeError):
        return None
    shared = {Path("/"): "the root directory", Path.home(): "your HOME directory",
              Path(tempfile.gettempdir()): "the temporary directory", Path("/tmp"): "the temporary directory",
              Path("/var/tmp"): "the temporary directory", Path("/dev/shm"): "the shared memory directory"}
    if os.environ.get("XDG_RUNTIME_DIR"):
        shared[Path(os.environ["XDG_RUNTIME_DIR"])] = "XDG_RUNTIME_DIR"
    for path, label in shared.items():
        try:
            path = path.resolve()
        except (OSError, RuntimeError):
            continue
        if workspace == path or workspace in path.parents:
            return label if workspace == path else f"a folder that holds {label}"
    return None


def make_own_folder(name, target, out=None, create=True, workspace=None):
    """Server NAME's own folder for TARGET (WORKSPACE: the one of that workspace, workspace_folder), made 0700 with
    CREATE (OUT says so; else only checked): each folder from own_folders_root() down opened without following a
    symbolic link (O_NOFOLLOW) and checked to be a folder of yours, so that nothing is made behind a link planted
    there. sandbox-ai's data directory itself is taken as it is (it may be a link of yours to another disk).
    ValueError says what is in the way."""
    path = own_folder(name, target) if workspace is None else workspace_folder(name, target, workspace)
    base = own_folders_root().parent
    parts = [own_folders_root().name, server_of(name),
             *([WORKSPACES_FOLDER, workspace_key(workspace)] if workspace is not None else []), folder_slug(target)]
    if create:
        try:
            base.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError as exc:
            raise ValueError(f"MCP server {name}: its own folder for {target} cannot be made ({base}: "
                             f"{exc.strerror or exc})") from None
    elif not base.is_dir():
        return path  # (made at add: nothing of it there yet, nothing in the way)
    made = False
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    owner = os.fstat(fd).st_uid  # (whose sandbox-ai's data directory is: each folder below is that user's too)
    try:
        here = base
        for part in parts:
            here = here / part
            made = False
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                    made = True
                except FileExistsError:
                    pass
            try:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                return path  # (only checked: the rest is made at add)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise ValueError(f"MCP server {name}: its own folder for {target} is not made: {here} is a "
                                     "symbolic link or no folder (never followed); remove it, or give the folder: "
                                     f"--mount {target}=FOLDER") from None
                raise ValueError(f"MCP server {name}: its own folder for {target}: {here}: {exc.strerror or exc}") \
                    from None
            os.close(fd)
            fd = child
            if os.fstat(fd).st_uid != owner:
                raise ValueError(f"MCP server {name}: its own folder for {target} is not made: {here} belongs to "
                                 f"another user than {base}; give the folder: --mount {target}=FOLDER")
            if made:
                os.fchmod(fd, 0o700)
    finally:
        os.close(fd)
    if made:
        (out or print)(f"sandbox-ai mcp: created {path} (the folder of {name}'s own for {target})")
    return path


def declared_mode(entry, mount):
    """The mode catalog ENTRY declares for its folder MOUNT: its "mode"; else what its words say - the --mount TARGET=
    DIR:ro|rw they show, "writable" in its description, "writable TARGET" in the entry's - else read-only."""
    if mount.get("mode") in ("ro", "rw"):
        return mount["mode"]
    target = re.escape(str(mount.get("target") or ""))
    own_words, entry_words = str(mount.get("description") or ""), str(entry.get("description") or "")
    for text in (own_words, entry_words):
        shown = re.search(r"--mount\s+" + target + r"=[^\s:;,)]*:(ro|rw)\b", text)
        if shown:
            return shown.group(1)
    if re.search(r"\bwritable\b", own_words, re.IGNORECASE) or \
            re.search(r"\bwritable\s+" + target + r"(?![\w/.-])", entry_words, re.IGNORECASE):
        return "rw"
    return "ro"


def default_mount(entry, name, mount):
    """{target, host, mode}: the default of catalog ENTRY's folder MOUNT for the server NAME (see above)."""
    target = mount["target"]
    if target == WORKSPACE_TARGET:  # (the exchange folder of the session: it is writable, whatever the entry says)
        return {"target": target, "host": EXCHANGE_HOST, "mode": "rw"}
    return {"target": target, "host": str(own_folder(name, target)), "mode": declared_mode(entry, mount)}


def folder_default(name, mount):
    """"exchange", "empty", "workspace", "own" or None: what the folder MOUNT of server NAME is."""
    if mount.get("host") in FOLDER_MARKERS:
        return mount["host"][1:]
    return "own" if is_own_folder(name, mount.get("target"), mount.get("host")) else None


def folders_of(name, definition):
    """[{target, host, mode, default, shown}] of server NAME's folders: SHOWN as people read it ("the start's
    workspace (read-only)", "its own folder PATH (writable)", "PATH (read-only)")."""
    found = []
    for mount in definition.get("mounts", []) if isinstance(definition.get("mounts"), list) else []:
        if not isinstance(mount, dict):
            continue
        mode, default = mount.get("mode", "ro"), folder_default(name, mount)
        where = ("the start's workspace" if default == "workspace" else
                 "an exchange folder of the session (/mcp/" + server_of(name) + " in the agent's sandbox)"
                 if default == "exchange" else "an empty folder of the session (only the server sees it)"
                 if default == "empty" else
                 f"its own folder {mount.get('host')}" if default == "own" else str(mount.get("host")))
        found.append({"target": mount.get("target"), "host": mount.get("host"), "mode": mode, "default": default,
                      "shown": f"{where} ({'writable' if mode == 'rw' else 'read-only'})"})
    return found


def folders_text(name, definition):
    """"/work: the start's workspace (read-only); /out: its own folder PATH (writable)", "" without folders."""
    return "; ".join(f"{folder['target']}: {folder['shown']}" for folder in folders_of(name, definition))


def start_workspace(a):
    """The first workspace of the start A on this machine, resolved (what its agent sees at /work): a.mcp_workspace
    where it was set (None: the start has none - `mcp start NAME` on its own), else a.workspaces[0]; None for a
    remote one not mounted yet or a relative path."""
    if hasattr(a, "mcp_workspace"):
        given = a.mcp_workspace
        return given if isinstance(given, str) and os.path.isabs(given) else None
    workspaces = getattr(a, "workspaces", None) or []
    first = workspaces[0] if workspaces else getattr(a, "workspace", None)
    if not isinstance(first, str) or "://" in first:
        return None
    path = os.path.expanduser(first)
    if not os.path.isabs(path):
        return None
    try:
        return str(Path(path).resolve())
    except (OSError, RuntimeError):
        return None


def exchange_key(a):
    """(kind, key) of the start A as its session folders (exchange_base) are named: ("start", the kept start's id -
    a session's, a kept task's) where it is kept, else ("run", the run's id); (None, None) where A is neither (a server
    started on its own: `mcp start NAME`)."""
    given = getattr(a, "started_for", None) if isinstance(getattr(a, "started_for", None), dict) else {}
    plain = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
    for kind, key in (("start", given.get("start") or getattr(a, "start_key", None) or getattr(a, "start_id", None)),
                      ("run", given.get("run") or getattr(a, "run_id", None))):
        if isinstance(key, str) and plain.fullmatch(key):
            return kind, key
    return None, None


def exchange_base(a):
    """The host folder that holds the session folders of the start A (exchange/SERVER, empty/SERVER below it), None for
    a start that has no id (exchange_key): a kept start's own - exchange/ in the session's directory, so that it is
    kept while the session is kept and removed with it - else one of the run (the state directory's exchange/RUN,
    removed at the end of the run, remove_exchange)."""
    kind, key = exchange_key(a)
    if kind == "start":
        with contextlib.suppress(ValueError, OSError):
            return launcher().load_sessions_module().session_dir(key) / "mcp-folders"
    if key is None:
        return None
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange" / key


def session_folder(a, name, kind):
    """The host folder of server NAME's /work for the start A, KIND "exchange" (the agent's /mcp/NAME too) or "empty"
    (only the server's): exchange_base()/KIND/NAME. ValueError for a start that has none."""
    base = exchange_base(a)
    if base is None:
        raise ValueError(f"MCP server {name} works on a folder of the session that uses it ({kind}), so it starts "
                         f"with such a start: a start with --mcp {name}, or sandbox-ai mcp start {name} --for START; "
                         f"for a folder of its own: sandbox-ai mcp set {name} --mount /work=FOLDER")
    return base / kind / server_of(name)


def start_folders(a, name, definition, mounts=None):
    """{target: {host, mode}}: the folders the start A gives server NAME (DEFINITION) - MOUNTS (its --mcp-mount for
    NAME; None: none) and each folder the definition binds to a marker (FOLDER_MARKERS) that MOUNTS does not name, the
    markers MOUNTS names resolved too: the exchange folder (the default: session_folder, writable, the agent's
    /mcp/NAME as well), the empty one (only the server's), or the first workspace of A (start_workspace). The project
    takes the mode the start gives it - `workspace` without a mode is read-only (parse_start_mount), never the
    definition's - and only a definition's own @workspace the start does not name keeps the mode it was stored with. A server bound so runs one instance per workspace or session, and its own folders (own_folder)
    are that workspace's too (workspace_folder): what it writes for one project never reaches another project's start
    through them. MOUNTS where nothing is bound. ValueError where a folder is bound and A is no start with a
    workspace, or a session."""
    given = mounts or {}
    marked = {mount["target"]: mount["host"] for mount in definition.get("mounts", []) if isinstance(mount, dict)
              and mount.get("host") in FOLDER_MARKERS and mount.get("target") not in given}
    marked.update({target: chosen["host"] for target, chosen in given.items() if chosen.get("host") in FOLDER_MARKERS})
    if not marked:
        return mounts
    kept = {target: chosen for target, chosen in given.items() if target not in marked}
    workspace = start_workspace(a)
    needs_workspace = [target for target, marker in marked.items() if marker == WORKSPACE_HOST]
    if needs_workspace and workspace is None:
        raise ValueError(f"MCP server {name} works on the workspace of the start that uses it ({', '.join(needs_workspace)}: "
                         "the start's workspace), so it starts with such a start: a start with --mcp "
                         f"{name}, or sandbox-ai mcp start {name} --for START; for a folder of its own: sandbox-ai mcp "
                         f"set {name} --mount {needs_workspace[0]}=FOLDER")
    own = {}
    if workspace is not None:
        own = {mount["target"]: {"host": str(workspace_folder(name, mount["target"], workspace)), "mode": None}
               for mount in definition.get("mounts", []) if isinstance(mount, dict)
               and mount.get("target") not in given and is_own_folder(name, mount.get("target"), mount.get("host"))}
    resolved = {}
    for target, marker in marked.items():
        if marker in SESSION_MARKERS:
            kind = marker[1:]
            resolved[target] = {"host": str(session_folder(a, name, kind)), "mode": "rw", "folder": kind}
            continue
        mode = (given.get(target) or {}).get("mode")
        shared = shared_folder(workspace)
        if shared:
            # (2026-11-29: "MCP server cfr: mount /work /tmp is or holds /tmp/sandbox-ai-1000, sandbox-ai's SSH
            # connections" - cfr's default /work, bound to a start whose workspace was the temporary directory.) A
            # default never hands a server what your other programs share: its /work is a folder of its own for that
            # workspace then (made before it starts, empty), said with where it is and how to give it another one. A
            # folder you give it (--mcp-mount, mcp set --mount) is yours to choose, as before.
            resolved[target] = {"host": str(workspace_folder(name, target, workspace)), "mode": mode, "project": True}
            # (not what the server was set up to get: a problem for you to resolve, said always)
            launcher().warner()(launcher().Problem(
                f"MCP server {name}: its {target} is the start's workspace by default, and this start's "
                f"({workspace}) is {shared}, which your other programs share: it gets a folder of its own instead "
                f"({resolved[target]['host']}: put there what it shall work on), or give it one: --mcp-mount "
                f"{name}:{target}=FOLDER"))
        else:
            resolved[target] = {"host": workspace, "mode": mode, "project": True}  # (project: with_mounts)
    return {**kept, **own, **resolved}


def start_exchange_folders(a):
    """{server: host folder} of the exchange folders the start A gives its MCP servers (--mcp; each one's definition,
    or its --mcp-mount NAME:/work=exchange): what the agent's sandbox mounts one by one at /mcp/SERVER, on its /mcp
    (the launcher's exchange_mounts). The agent writes in /mcp, and a server's container is started for each connection
    with the folder's path. The bridge looks at the folder before each (runtime.mounts_changed: a link, another
    folder - refused), but Podman resolves the path again some hundred milliseconds later, and the agent, who opens the
    connection, chooses the moment: a name it could rename it would replace by a link to a folder of yours right after
    the look, and that connection's /work would be that folder (review 0.2.80 e). A mount point is renamed and removed
    by nobody inside the sandbox. {} for a start with none, and for a server whose folders cannot be told (its start
    says why)."""
    found = {}
    try:
        servers = start_servers(a)
    except (ValueError, OSError):
        return found
    for name in dict.fromkeys(str(n) for n in getattr(a, "mcp", None) or []):
        definition = servers.get(name)
        if not isinstance(definition, dict) or not isinstance(definition.get("mounts"), list):
            continue
        try:
            given = start_change(a, name)[1] or {}
            for mount in definition["mounts"]:  # (as start_folders resolves them: the start's word, else the definition's)
                if isinstance(mount, dict) and ((given.get(mount.get("target")) or {}).get("host")
                                                or mount.get("host")) == EXCHANGE_HOST:
                    found[server_of(name)] = session_folder(a, name, "exchange")
        except (ValueError, OSError):
            continue
    return found


def is_session_folder(host):
    """Whether HOST is a folder sandbox-ai makes for a session's server (exchange_base: SESSIONS/KEY/mcp-folders/KIND/NAME
    of a kept start, or exchange/RUN/KIND/NAME of the state directory), exactly - named by the state directory as this
    environment names it or as it resolves. What check_image_mounts says nothing of: it is no risk you chose, and made
    for that server alone."""
    if not isinstance(host, str) or host in FOLDER_MARKERS or not os.path.isabs(host):
        return False
    path = Path(os.path.normpath(host))
    if len(path.parents) < 5 or path.parent.name not in ("exchange", "empty"):
        return False
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"
    roots = [state / "exchange"]
    with contextlib.suppress(Exception):
        roots.append(launcher().load_sessions_module().root())
    for root in roots:
        for named in dict.fromkeys([Path(os.path.normpath(root)), Path(os.path.normpath(root)).resolve()]):
            if root == roots[0] and path.parents[2] == named or root != roots[0] and path.parents[3] == named \
                    and path.parents[1].name == "mcp-folders":
                return True
    return False


def make_session_folder(name, given):
    """The folder GIVEN ({host, folder}: session_folder) of server NAME made 0700 (its parents too), empty, where it is
    not there yet; ValueError where it is a link or no folder - the agent writes in the exchange folder's parent
    (its /mcp) and could have put a link there that the server's mount would follow. The path."""
    path = Path(given["host"])
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"MCP server {name}: {path} (its exchange folder of this session) is a link or no folder - "
                         "something put it there; remove it (sandbox-ai never follows it)")
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"MCP server {name}: its exchange folder {path} cannot be made: {exc.strerror or exc}") from None
    return path


def exchange_note(name, path, free=None):
    """(text, loud) the start says of server NAME's exchange folder PATH (mcp_exchange.disk_note): where it is, how the
    agent reaches it, and the space free on its disk."""
    x = exchange_module()
    return x.disk_note(server_of(name), path, x.free_bytes(path) if free is None else free)


def make_workspace_folders(name, a, mounts, say=None):
    """The folders of the start A among MOUNTS (start_folders' for server NAME) that sandbox-ai makes before its instance
    starts: the session's (exchange, empty: 0700, empty, said with the free space of its disk - SAY(text, loud),
    default: stderr, a warning where it is low) and the own folders of the workspace of A (0700, never through a
    link: make_own_folder)."""
    workspace = start_workspace(a)
    for target, given in (mounts or {}).items():
        if given.get("folder") in ("exchange", "empty"):
            path = make_session_folder(name, given)
            if given["folder"] == "exchange":
                text, loud = exchange_note(name, path)
                if say is not None:
                    say(text, loud)
                elif loud:  # (its disk is low: a problem, always said)
                    launcher().warner()(launcher().Problem(text))
                else:  # (where it is: a note, said in debug mode)
                    launcher().LOG.note(text, lambda said: print(f"agent-sandbox: {said}", file=sys.stderr))
            continue
        if workspace and given.get("host") == str(workspace_folder(name, target, workspace)):
            make_own_folder(name, target, out=lambda line: None, workspace=workspace)


def mount_exchange_live(record, a, name, out=print):
    """SERVER's exchange folder of the start A (exchange_base) mounted at /mcp/SERVER in the running sandbox RECORD - for
    a server attached while it runs (attach_live, mcp_change.change): the folder is made by the server's own start
    (make_workspace_folders), the agent's /mcp is a read-only folder of mount points and cannot be given it any other
    way (mcp_exchange.attach_live). Nothing where the server works on another folder; a folder the start mounted
    already stays as it is. Never raises: what cannot be mounted is said in one line (the server works all the same;
    the agent has the folder after a restart of the start). "mounted" or None."""
    server = server_of(name)
    try:
        base = exchange_base(a)
        if base is None or not (base / "exchange" / server).is_dir():
            return None
        if launcher().machine_record(record) or record.get("podman_url"):
            raise ValueError("it runs in podman machine's VM or on another Podman service: a folder cannot be mounted "
                             "into it while it runs")
        return exchange_module().attach_live(record, base, server)
    except (OSError, ValueError, RuntimeError) as exc:
        out(f"  the agent's /mcp/{server} is not mounted while it runs ({shown_text(str(exc))}): the exchange folder "
            "is there for the server; the agent has it after a restart of the start (sandbox-ai resume NAME --restart)")
        return None


def remove_exchange(a):
    """The session folders of the start A that has no session of its own (exchange_base: the state directory's
    exchange/RUN), removed - at the end of its run. A kept start's are in its session's directory, which goes with it.
    The folder removed, or None."""
    kind, key = exchange_key(a)
    base = exchange_base(a)
    if kind != "run" or base is None or not base.is_dir() or base.is_symlink():
        return None
    exchange_module().remove_tree(base)
    return base


EXCHANGE_SHOWN = 200  # folders of one start and kind that `mcp exchange` lists (exchange_rows)


def exchange_rows(start=None, server=None):
    """[{"start", "server", "kind", "path", "agent", "bytes", "complete", "free"}] of the session folders (exchange: the
    agent's /mcp/SERVER, empty: only the server's) that exist: each kept start's (its directory's mcp-folders/) and each
    run's (the state directory's exchange/RUN); START: only that start's (a name or an id of `sandbox-ai list`), SERVER:
    only that server's. "bytes" what the files take (complete False: counted only up to a limit), "free" the bytes free
    on its disk. ValueError for a start that is not there."""
    import heapq
    x = exchange_module()
    # (the sessions module as `sandbox-ai list` has it: the launcher is loaded only where it needs it - `mcp exchange`
    # loaded it, and the runtime with it, to find the start directories: 46 -> 25 MiB)
    sessions = starts_module().module("sessions")
    places = []  # (start name, base)
    if start is not None:
        try:
            key = sessions.resolve(start)
            places.append((str(start), sessions.session_dir(key) / "mcp-folders"))
        except ValueError:
            run = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange" / \
                str(start)
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", str(start)) or not run.is_dir():
                raise ValueError(f"No start called {shown_text(str(start))} (sandbox-ai list)") from None
            places.append((str(start), run))
    else:
        try:
            for directory in sorted(sessions.root().iterdir()):
                if directory.is_dir() and not directory.is_symlink() and (directory / "mcp-folders").is_dir():
                    try:
                        label = sessions.display(directory.name, sessions.load(directory.name))
                    except (OSError, ValueError, TypeError):
                        label = directory.name  # (a damaged record: its folders are there all the same)
                    places.append((label, directory / "mcp-folders"))
        except OSError:
            pass
        runs = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange"
        try:
            places += [(entry.name, entry) for entry in sorted(runs.iterdir()) if entry.is_dir() and not entry.is_symlink()]
        except OSError:
            pass
    found = []
    for name, base in places:
        for kind in ("exchange", "empty"):
            try:
                if server is not None:  # (the one asked for, whatever else is there)
                    folders = [base / kind / server] if re.fullmatch(MCP_NAME_PATTERN, str(server)) else []
                else:
                    # (the agent makes folders in its /mcp as it likes: the first EXCHANGE_SHOWN names, never all of
                    # a hundred thousand with their sizes)
                    with os.scandir(base / kind) as entries:
                        folders = [base / kind / entry for entry in heapq.nsmallest(
                            EXCHANGE_SHOWN, (entry.name for entry in entries))]
                folders = [path for path in folders if path.is_dir() and not path.is_symlink()]
            except OSError:
                continue
            for path in folders:
                size, complete = x.folder_size(path)
                found.append({"start": name, "server": path.name, "kind": kind, "path": str(path),
                              "agent": x.agent_path(path.name) if kind == "exchange" else None, "bytes": size,
                              "complete": complete, "free": x.free_bytes(path)})
    return found


def exchange_cli(a):
    """`sandbox-ai mcp exchange [START [NAME]] [--empty] [--json]`: the session folders of the MCP servers (exchange_rows)
    with their sizes; with --empty (START and NAME given) the folder of that server emptied - the folder itself stays."""
    x = exchange_module()
    rows = exchange_rows(a.start, a.server)
    if a.empty:
        if not a.start or not a.server:
            raise ValueError("--empty takes the start and the server: sandbox-ai mcp exchange START NAME --empty")
        if not rows:
            raise ValueError(f"{shown_text(a.start)} has no folder of {shown_text(a.server)} (sandbox-ai mcp exchange "
                             f"{shown_text(a.start)})")
        removed = sum(x.empty_folder(row["path"]) for row in rows)
        if a.json:
            print(json.dumps({"emptied": [row["path"] for row in rows], "removed": removed}, indent=2))
        else:
            print(f"sandbox-ai mcp: {shown_text(a.server)}'s folder of {shown_text(a.start)} is empty now ({removed} "
                  "entries removed)")
        return 0
    if a.json:
        print(json.dumps({"folders": rows}, indent=2))
        return 0
    for row in rows:
        left = f", {x.size_text(row['free'])} free on its disk" if row["free"] is not None else ""
        where = f"the agent's {row['agent']}" if row["agent"] else "only the server sees it"
        print(f"{shown_text(row['start'])}: {shown_text(row['server'])} {row['kind']} {row['path']} - "
              f"{'' if row['complete'] else 'at least '}{x.size_text(row['bytes'])} ({where}{left})")
    counts = collections.Counter((row["start"], row["kind"]) for row in rows)
    for (name, kind), count in sorted(counts.items()):
        if count >= EXCHANGE_SHOWN and not a.server:
            print(f"sandbox-ai mcp: {shown_text(name)}: only the first {EXCHANGE_SHOWN} {kind} folders are listed "
                  f"(sandbox-ai mcp exchange {shown_text(name)} NAME shows one)")
    if not rows:
        print("sandbox-ai mcp: no exchange or empty folders (a server's /work is one of them by default)")
        print("  sandbox-ai mcp set NAME --mount /work=exchange|empty|workspace|FOLDER")
    return 0


def sweep_exchange(live=(), older=3600, now=None):
    """The run's exchange folders of the state directory that no run of LIVE (run ids) uses any more and that nobody made
    within OLDER seconds (a start in the middle of starting has not registered its run yet), removed: a start that was
    killed, or whose sandbox outlived its launcher, left its folder. The names removed."""
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai" / "exchange"
    removed, now = [], time.time() if now is None else now
    try:
        entries = sorted(root.iterdir())
    except OSError:
        return removed
    for entry in entries:
        if entry.name in live or entry.is_symlink() or not entry.is_dir():
            continue
        with contextlib.suppress(OSError):
            if now - entry.stat().st_mtime < older:
                continue
            exchange_module().remove_tree(entry)
            removed.append(entry.name)
    return removed


def creatable(path):
    """Whether the folder PATH (not there) could be made: its first existing parent a folder you can write."""
    parent = Path(path).parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    return parent.is_dir() and os.access(parent, os.W_OK | os.X_OK)


def mount_host(value, host, mode, create=False, out=None, option="--mount"):
    """The folder HOST (of --mount VALUE) on this machine, resolved: a folder that is there; for MODE rw one that is
    not there yet is created with CREATE (0700, its parents as needed; OUT says so), else only checked to be creatable.
    ValueError where it is no folder, a read-only one is missing, or it cannot be created. OPTION: how VALUE was
    given (--mount of mcp add/set, a start's --mcp-mount NAME:TARGET=HOST), named so in what is said."""
    help_text = MOUNT_HELP if option == "--mount" else START_MOUNT_HELP
    if not host or not os.path.isabs(os.path.expanduser(host)):
        raise ValueError(f"{option} {value}: HOST must be an absolute folder of this machine (or ~/...). {help_text}")
    path = Path(os.path.expanduser(host)).resolve()
    if path.exists():
        if not path.is_dir():
            raise ValueError(f"{option} {value}: {path} on {this_machine()} is not a folder. {help_text}")
        return path
    # (one of sandbox-ai's own folders in your HOME - ~/sandbox-ai/PRESET/NAME, a preset's default folder - is made
    # like a writable one, whatever its mode: the launcher's managed_source)
    if mode != "rw" and launcher().managed_source(host) is None:
        hint = sandbox_path_hint(value, path)
        container = container_side_hint(value, host)
        text = (f"{option} {value}: the folder {path} is not there on {this_machine()}; a read-only folder "
                f"must be there (a writable one, :rw, is created)." + (hint or container + f" {help_text}"))
        if hint or container or not creatable(path):
            raise ValueError(text)
        # (user 2026-12-09, a preset's folder: what the start lacks is offered and made - the folder, empty - as the
        # sandbox's own --mount is (mount_fix); never a path of the sandbox's own, never where it cannot be made, a
        # name that reads like a file only shown. The path as written, not resolved: `folder create` refuses a
        # dangling link, and must not be handed where it leads.)
        given = os.path.abspath(os.path.expanduser(host))
        name = PurePosixPath(given)
        manual = ("its name reads like a file's: which of the two it is, is yours to say"
                  if name.suffix or name.name.startswith(".") else "")
        fixes = launcher().FIXES
        title = "make it: a folder (mkdir) or a file (touch)" if manual else "make it, empty (a folder of yours, 0700)"
        command = [["mkdir", "-p", given]] if manual else [["sandbox-ai", "folder", "create", "--", given]]
        raise fixes.Missing(text, [fixes.fix("folder", given,
                                             f"the folder {shown_text(given)} of {option} {shown_text(value)} is not "
                                             "there", title, command, duration="seconds", manual=manual)])
    parent = path.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
        raise ValueError(f"{option} {value}: {path} is not there on {this_machine()} and cannot be created ({parent} is "
                         "not a folder you can write)." + (sandbox_path_hint(value, path)
                                                           or container_side_hint(value, host) + f" {help_text}"))
    if create:
        try:
            path.mkdir(mode=0o700, parents=True)
        except OSError as exc:
            raise ValueError(f"{option} {value}: {path} cannot be created: {exc.strerror or exc}") from None
        (out or print)(f"sandbox-ai mcp: created {path}")
    return path


def chosen_folder(value, target, word, mode, option):
    """{target, host: the marker, mode} of the folder WORD (exchange, empty, workspace; or @word) chosen for TARGET by
    VALUE (OPTION: how it was given); MODE None where the value names none. The exchange and the empty folder are
    /work's and writable (the server and the agent put files there); only the project's takes a mode, and without
    one it is read-only whatever the entry or the definition declares (user 2026-12-15: writable only with an
    explicit :rw). ValueError says what is wrong."""
    marker = marker_of(folder_word(word))
    if marker in SESSION_MARKERS:
        if target != WORKSPACE_TARGET:
            raise ValueError(f"{option} {shown_value(value)}: {folder_word(word)} is a folder of the session for "
                             f"/work only (the server's other folders are its own, or a folder of yours)")
        if mode:
            raise ValueError(f"{option} {shown_value(value)}: {folder_word(word)} takes no :ro or :rw - the server "
                             "and the agent write there")
        return {"target": target, "host": marker, "mode": "rw"}
    return {"target": target, "host": marker, "mode": mode or "ro"}


def entry_mounts(entry, mounts, create=False, out=None, local=None, defaults=True):
    """[{target, host, mode}] of the --mount TARGET=HOST[:ro|rw] values MOUNTS for catalog ENTRY (as the server LOCAL,
    default: the entry's name): only the targets it takes, each once; the host folders checked (mount_host: a writable
    one created with CREATE); HOST default: that folder's default (default_mount), @workspace: the start's workspace.
    With DEFAULTS every folder the entry declares and MOUNTS leaves out gets its default (in the entry's order);
    without, a required one left out is refused (mcp set --no-mounts)."""
    local = local or entry.get("name")
    known = {m.get("target"): m for m in entry.get("mounts", []) if isinstance(m, dict)}
    given = {}
    for value in mounts:
        target, sep, rest = value.partition("=")
        explicit = rest.endswith((":ro", ":rw"))
        host, _, mode = rest.rpartition(":") if explicit else (rest, "", "ro")
        if not sep or target not in known:
            raise ValueError(f"{MOUNT_HELP}. {entry['name']} takes "
                             + (", ".join(t for t in known if t) or "no folders") + f", not {shown_value(value)}")
        if target in given:
            raise ValueError(f"--mount {target}: given twice")
        if host == DEFAULT_HOST or folder_word(host):
            if host == DEFAULT_HOST:
                folder = default_mount(entry, local, known[target])
                # (the default of /work is the exchange folder, always writable: a :ro or :rw that older forms add to
                # `default` means nothing for it and is not an error)
                given[target] = {**folder, "mode": mode if explicit and folder["host"] not in SESSION_MARKERS
                                 else folder["mode"]}
            else:
                given[target] = chosen_folder(value, target, host, mode if explicit else None, "--mount")
            continue
        path = mount_host(value, host, mode or "ro", create, out)
        given[target] = {"target": target, "host": str(path), "mode": mode or "ro"}
    if defaults:
        for target, mount in known.items():
            if target not in given and isinstance(target, str) and MOUNT_TARGET.fullmatch(target) \
                    and ".." not in target.split("/"):
                given[target] = default_mount(entry, local, mount)
    missing = [t for t, m in known.items() if m.get("required") and t not in given]
    if missing:
        raise ValueError(f"{entry['name']} needs --mount {missing[0]}=HOST (HOST: a folder on this machine)")
    return [given[target] for target in known if target in given]


def recommended_limits(entry):
    """The limits catalog ENTRY recommends (its "limits", or rootfs.json's for it: catalog_entries), checked; {} when
    it names none or ones that are not valid (a server is added with the defaults then)."""
    try:
        return checked_limits(entry.get("limits") or {}, f"{entry.get('name')}: limits")
    except ValueError:
        return {}


def cpus_number(text):
    """A CPU limit (checked_cpus's text) as the number a definition keeps: 2, 1.5."""
    number = float(text)
    return int(number) if number.is_integer() else number


def definition_from_entry(entry, mounts=(), env=(), network=None, memory=None, pids=None, vpn=None, cpus=None,
                          create=False, out=None, tmp=None, allow_private=(), allow_tcp=(), local=None,
                          allow_hosts=(), tls_check=None):
    """A definition for ENTRY with the folders, variables and network given on the command line; the limits given, else
    those the entry recommends (recommended_limits), else none (the defaults). CREATE: a writable folder that is not
    there yet is created (mount_host). NETWORK: the entry's own unless given (an allowlist entry: only its hosts; one
    whose target is your own, own_target_entry: targets); ALLOW_PRIVATE, ALLOW_TCP: parts of your network opened to
    it (--allow-private, --allow-tcp); ALLOW_HOSTS: names a targets server reaches (--allow-host). LOCAL: the server's
    name (its own folders' names; default: the entry's). NETWORK "session": egress-all kept to the session (scope);
    TLS_CHECK: the check of the names its connections say for this server (None: your default decides)."""
    digest, image = entry.get("digest"), entry.get("image")
    if entry.get("kind") != "oci" or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        error = ValueError(f"{entry.get('name')}: the catalog has no digest for it yet (not published): sandbox-ai "
                           f"mcp add {entry.get('name')} --build builds it here from its reviewed source and adds it "
                           "unsigned (asked first)")
        error.code = "build"  # (`mcp add` on a terminal goes on into that build's question: audit r2, C18)
        raise error
    wanted = network_value(entry.get("network", "none"))  # (a catalog in the new words too)
    if wanted == "full" and own_target_entry(entry):
        wanted = "targets"  # (its target is yours: only what you release, never the whole internet)
    network = wanted if network is None else network_value(network)
    scope = None
    if network == SESSION_WORD:
        network, scope = "full", "session"
    if network not in NETWORKS:
        raise ValueError(f"--network must be {NETWORK_CHOICES_TEXT}")
    if tls_check is not None and network != "full":
        raise ValueError(f"{entry.get('name')}: --tls-check is for a server of the network egress-all or session "
                         "(its connections are the session's)")
    if network == "allowlist" and (wanted != "allowlist" or not entry.get("hosts")):
        raise ValueError(f"{entry.get('name')}: its catalog entry has no hosts to keep it to (network "
                         f"{network_word(wanted)}): give --network egress-all (the internet, not your network) or "
                         "offline")
    limits = {**recommended_limits(entry),
              **checked_limits({key: value for key, value in (("memory", memory), ("cpus", cpus), ("pids", pids),
                                                              ("tmp", tmp)) if value}, "--memory/--cpus/--pids/--tmp")}
    # --env NAME (required as the entry says, else optional), NAME=VALUE (never for a secret), NAME@SECRET; a required
    # one not given is declared by its own name (said here: where its value comes from when the server starts)
    variables = entry_variables(entry, env, declare_required=True)
    named = {parse_env_spec(spec, "--env", check=False)[0] for spec in env or ()}
    for item in entry.get("env", []) if isinstance(entry.get("env"), list) else []:
        name = item.get("name") if isinstance(item, dict) else None
        if isinstance(name, str) and item.get("required") and name not in named and out is not None:
            out(f"{entry.get('name')}: {name} is read from your environment, else from the secret {name} of "
                f"sandbox-ai secrets, when the server starts (sandbox-ai secrets set {name}; --env {name}@SECRET "
                "names another secret)")
    definition = {"image": f"{image}@{digest}", "network": network,
                  "mounts": entry_mounts(entry, mounts, create, out, local=local), **variables,
                  "description": str(entry.get("title") or entry.get("name")),
                  "source": str(entry.get("id") or entry.get("name"))}
    if isinstance(entry.get("rules"), dict):  # the entry's own rules for its tools, signed with the catalog
        definition["own_rules"] = checked_own_rules(entry["rules"], str(entry.get("name")))
    if "memory" in limits:
        definition["memory"] = limits["memory"]
    if "cpus" in limits:
        definition["cpus"] = cpus_number(limits["cpus"])
    if "pids" in limits:
        definition["pids"] = limits["pids"]
    if "tmp" in limits:
        definition["tmp"] = limits["tmp"]
    if network == "allowlist":
        definition["hosts"] = [str(host) for host in entry.get("hosts") or []]
    if allow_private:
        definition["allow_private"] = list(allow_private)
    if allow_tcp:
        definition["allow_tcp"] = list(allow_tcp)
    if allow_hosts:
        if network != "targets":
            raise ValueError(f"{entry.get('name')}: --allow-host names a target of a server with --network targets; "
                             "give the others --allow-tcp IP:PORT")
        definition["allow_hosts"] = list(allow_hosts)
    if vpn:
        definition["vpn"] = vpn
    if entry_tool_timeout(entry) is not None:
        definition["tool_timeout"] = entry_tool_timeout(entry)
    if "pid1" in entry:  # checked with the rest (validated_image): a value that is not "server" is refused
        definition["pid1"] = entry["pid1"]
    if "tmp_exec" in entry:  # checked with the rest: only true is taken
        definition["tmp_exec"] = entry["tmp_exec"]
    if scope:
        definition["scope"] = scope
    if tls_check is not None:
        definition["tls_check"] = tls_check
    return validated_image(definition, entry["name"])
