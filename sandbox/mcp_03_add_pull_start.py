# Part 3 of 6 of sandbox/mcp.py: not a module. mcp.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of mcp.py.
def check_signature(entry, unsigned=False, out=print):
    """Refuse ENTRY unless its catalog is signed by a trusted MCP key (catalog_signature); UNSIGNED takes an
    unsigned one anyway (a catalog of your own, say), never a signature that does not verify. OUT gets the note on
    an unsigned one; add() passes a list and says it once the server is added (an entry refused afterwards, one
    without a digest say, is not "added unsigned")."""
    signature = entry.get("_signature") or {"state": "unsigned", "reason": "no signature was read"}
    if signature["state"] == "good":
        return {"signed_by": signature["signer"]}
    if signature["state"] == "bad":
        raise ValueError(f"{entry.get('name')}: the catalog's signature does not verify ({signature['reason']}); "
                         "nothing of it is used")
    if not unsigned:
        raise ValueError(f"{entry.get('name')}: its catalog is not signed by a trusted key ({signature['reason']}), "
                         "so nobody vouched that it is built from its pinned sources and works with sandbox-ai; "
                         "--unsigned adds it anyway")
    out(f"sandbox-ai mcp: {entry.get('name')}: added unsigned ({signature['reason']})")
    return {"signed_by": None}


_progress = None


def progress_module():
    """progress.py: podman's pull output, bounded and readable (it took minutes in silence)."""
    global _progress
    if _progress is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_progress_for_mcp", HERE / "progress.py")
        with LOADING:
            if _progress is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _progress = loaded
    return _progress


# What Podman says when an image index has no image for this host's processor (a Mac with Apple silicon: arm64)
NO_IMAGE_FOR_HOST = LazyRegex(r"no image found in image index for architecture")
CATALOG_PLATFORM = "linux/amd64"  # what the catalogs' CI builds (mcp_build.PLATFORM)


def pull_image(image, local, out=print, popen=subprocess.Popen):
    """Pull IMAGE for the server LOCAL, what podman does said as it goes (its layers counted, the time it took);
    CalledProcessError when it fails (its last lines said). An image published for linux/amd64 only, on a host of
    another processor (a Mac with Apple silicon), is pulled as that: Podman's machine runs it emulated."""
    progress = progress_module()
    argv = ["podman", "pull", image]
    begun = time.monotonic()
    seen, held = [], []

    def said(line):  # (from its first error on held: not said when the pull is made again for linux/amd64)
        if held or re.search(r"Error:| failed \(exit status", str(line)):
            held.append(line)
        else:
            out(line)
    status = progress.stream(argv, f"pulling the image of {local}", progress.Progress(out=said, prefix="sandbox-ai mcp"),
                             popen=popen, seen=seen)
    LOG.ran("mcp", f"pull the image of {local}", argv, begun, returncode=status)
    again = status != 0 and any(NO_IMAGE_FOR_HOST.search(str(line)) for line in seen)
    for line in [] if again else held:
        out(line)
    if again:
        out(f"sandbox-ai mcp: the image of {local} is published only for {CATALOG_PLATFORM}, not for this processor: "
            "pulled as that (it runs emulated, slower)")
        argv = ["podman", "pull", f"--platform={CATALOG_PLATFORM}", image]
        begun = time.monotonic()
        status = progress.stream(argv, f"pulling the {CATALOG_PLATFORM} image of {local}",
                                 progress.Progress(out=out, prefix="sandbox-ai mcp"), popen=popen)
        LOG.ran("mcp", f"pull the {CATALOG_PLATFORM} image of {local}", argv, begun, returncode=status)
    if status != 0:
        raise subprocess.CalledProcessError(status, argv)


PULL_RESERVE = 256 << 20        # bytes left free beside a pulled image (the running starts write there too)
PULL_UNKNOWN = 1 << 30          # what an image is taken to need when its catalog names no size
PULL_FACTOR = 3                 # an image takes about this many times its rootfs archive (compressed) unpacked
# =1: no room is asked for before a pull (the tests' fake Podman, whose pulls write a line, not an image: the free room
# of the machine's /tmp is not what they are about)
ROOM_CHECK_OFF = "SANDBOX_AI_MCP_NO_ROOM_CHECK"


def podman_storage():
    """Podman's image store (podman info: GraphRoot), else None (no Podman, no answer within 30 s)."""
    try:
        found = subprocess.run(["podman", "info", "--format", "{{.Store.GraphRoot}}"], stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    root = (found.stdout or "").strip().splitlines()[-1:] if found.returncode == 0 else []
    return root[0] if root and os.path.isabs(root[0]) else None


def check_pull_room(local, entry):
    """Before `mcp add` pulls the image of catalog ENTRY for LOCAL: a ValueError when Podman's image store (and the
    run directory under XDG_RUNTIME_DIR) has less room than the image needs (PULL_FACTOR times the size of its rootfs
    archive in the catalog, else PULL_UNKNOWN) and PULL_RESERVE more - said with the file system, its free bytes and
    inodes and the size needed. A pull that fills the disk fails half-way (Podman: no space left on device) and takes
    the room every running start writes its logs into with it (user report 2026-11-20). Not asked with
    SANDBOX_AI_MCP_NO_ROOM_CHECK=1 (ROOM_CHECK_OFF)."""
    if os.environ.get(ROOM_CHECK_OFF) == "1":
        return
    size = rootfs_size(entry)
    need = size * PULL_FACTOR if size else PULL_UNKNOWN
    S = statedirs_module()
    paths = [path for path in (podman_storage(), os.environ.get("XDG_RUNTIME_DIR")) if path]
    short = S.space_short(paths[:1], need + PULL_RESERVE, 1000) + S.space_short(paths[1:], PULL_RESERVE, 1000)
    if not short:
        return
    how = (f"about {S.human(need)} ({PULL_FACTOR} times its {S.human(size)} archive in the catalog)" if size else
           f"about {S.human(need)} (its catalog names no size)")
    raise ValueError(f"{local} is not added: not enough room to pull its image, which needs {how}, and "
                     f"{S.human(PULL_RESERVE)} stay free for the running starts: "
                     + "; ".join(text for _, text in short)
                     + ". Free space - sandbox-ai gc --check shows what can go (the app: Storage) - then add it again"
                     " (--no-pull when its image is there already)")


def add_remote(name, url=None, transport="http", login=True, client_id=None, scope=None, out=print,
               client_document=None, offer=None, key=False, header=None):
    """sandbox-ai mcp add NAME --url URL (or a preset of mcp_remote.REMOTE_PRESETS without --url): a remote MCP
    server hosted on the internet, written into mcp.json - nothing pulled, nothing of it runs here but its relay. Its
    login follows (sandbox-ai mcp login NAME): OFFER(NAME) asks it on a terminal and runs it there (its exit status;
    None: nobody asked, or declined - dead-end round R20: it was a line to type), else it is said."""
    R = remote_module()
    if not re.fullmatch(MCP_NAME_PATTERN, name) or name in BUILTIN:
        raise ValueError(f"invalid or reserved server name: {name}")
    preset = R.REMOTE_PRESETS.get(name) if url is None else None
    if url is None and preset is None:
        raise ValueError(f"{name} is no preset of a remote server ({', '.join(R.REMOTE_PRESETS)}): give its URL "
                         "with --url https://HOST/PATH")
    if key and not url:
        raise ValueError(f"{name} is a preset with its own login: --api-key goes with --url")
    # A login is kept as a secret named after the server in capitals, '-' as '_' (MCP_OAUTH_A_B, MCP_KEY_A_B): two
    # names that differ only so would share it - one's login overwritten by, its logout deleting, its relay sending
    # the other's (final review 0.2.91).
    sharing = login_sharing(name)
    if sharing:
        raise ValueError(f"{name} would share its login with the remote server {sharing[0]} (their names differ only "
                         f"in '-', '_' or capitals): give it another name, or remove {sharing[0]} first")
    definition = R.shaped(url or preset["url"], transport=transport if url else preset["transport"],
                          login="key" if key else "oauth" if login and (url or preset["login"] == "oauth") else "none",
                          header=header if key else None,
                          client_id=client_id, scope=scope or (preset or {}).get("scope"), preset=name if preset else None,
                          description=preset["description"] if preset else None, client_document=client_document)
    if sys.platform == "darwin":
        problem = machine_module().unsupported(name, definition)
        if problem:
            raise machine_module().add_refusal(problem, name, fix=launcher().FIXES.fix)
    said = write_definition(name, definition)
    LOG.info("mcp", f"{name} added: {R.label(definition)}")
    out(f"sandbox-ai mcp: {name} added: {R.label(definition)}; " + R.network_text(definition))
    if said:
        out(said)
    if R.needs_key(definition) and (offer is None or offer(name) is None):
        out(f"sandbox-ai mcp: keep its API key once (typed, never shown): sandbox-ai mcp login {name}")
    elif R.needs_login(definition) and (offer is None or offer(name) is None):
        out(f"sandbox-ai mcp: log in to it once (your browser opens): sandbox-ai mcp login {name}")
    return definition


def login_sharing(name):
    """The remote servers of mcp.json other than NAME whose login is kept in NAME's secret (MCP_KEY_/MCP_OAUTH_ and the
    name in capitals, '-' as '_'), sorted: `mcp add` and `mcp import` (copy, a session's copy or move) refuse NAME
    then - one's login would be overwritten by, its logout delete, its relay send the other's."""
    R = remote_module()
    with contextlib.suppress(OSError, ValueError):  # (mcp.json not read: nothing to share a secret with)
        return sorted(other for other, definition in read_config()[1].items() if other != name
                      and is_remote(definition) and R.key_secret(other) == R.key_secret(name))
    return []


def remote_added(name, host=None, read=None, hosts=None, out=print):
    """`mcp login NAME` for a NAME that is not added here (HOST None) or on HOST (sandbox-ai hosts): added right there
    after one question - a remote preset (mcp_remote.REMOTE_PRESETS: elevenlabs) as it is ([Y/n], --fix: yes),
    another name with its https URL asked on this terminal (empty: cancel) - so that the login goes on (dead-end round
    R20). Its definition (here), True (on HOST), None: nobody to ask, or declined. ValueError: the add refused."""
    F, R = launcher().FIXES, remote_module()
    preset = R.REMOTE_PRESETS.get(name)
    where = f" on {host}" if host else ""
    url = None
    if preset:
        if not F.step_asked(f"MCP server {name} is not added{where}: add the remote server {name} ({preset['url']})",
                            ["sandbox-ai", "mcp", "add", name], read=read, terminal=True if read else None):
            return None
    else:
        if read is None and not F.on_terminal():
            return None
        try:
            url = (read or (lambda prompt: (print(prompt, end="", file=sys.stderr, flush=True), input())[1]))(
                f"agent-sandbox: MCP server {name} is not added{where}: its https URL, to add it as a remote server "
                "(empty: cancel): ").strip()
        except EOFError:
            return None
        if not url:
            return None
    if host:
        status, text, err = (hosts or R.hosts_module()).run(host, ["mcp", "add", name, *(["--url", url] if url else [])],
                                                            timeout=120)
        if status != 0:
            raise ValueError(f"{host}: {name} was not added: {(err or text).strip()[-400:] or f'exit status {status}'}")
        for line in (text or "").strip().splitlines()[:4]:
            if "sandbox-ai mcp login" not in line:  # (the login follows right here)
                out(shown_text(line))  # (that host's words: escaped)
        return True
    return add_remote(name, url, out=lambda line: None if "sandbox-ai mcp login" in line else out(line))


def add(name, local=None, mounts=(), env=(), network=None, memory=None, pids=None, catalogs=None,
        pull=True, fetch=None, out=print, vpn=None, unsigned=False, backend=None, cpus=None, tmp=None,
        allow_private=(), allow_tcp=(), built=None, burp=None, probe_url=None, endpoint=None, allow_hosts=(),
        allow_given=None, accept_terms=False, confirm_terms=None, tls_check=None):
    """sandbox-ai mcp add: write the definition of catalog entry NAME into mcp.json, once its catalog's signature
    verified (or UNSIGNED): for Podman its image pulled by digest, for Bubblewrap its rootfs fetched, checked and
    unpacked (BACKEND podman, bwrap or both; default: Podman when it is there or the entry has no rootfs). The limits
    given, else those the entry recommends; a writable folder that is not there yet is created (once all is checked).
    BUILT ({"image", "digest", "record"}: mcp_build.build_and_add, `mcp add --build`): the entry has no image of its
    own, this one was built here from its source - added unsigned ("signed_by": null, "built": RECORD), whatever its
    catalog's signature says of the entry; nothing is pulled. BURP ({"mode", "url", "jar", "edition"}: --burp-*): the
    catalog's Burp in host mode (its default) or container mode (burp.py shaped, then after_add). ENDPOINT ({"url",
    "token_secret"}: --endpoint, --endpoint-token): an endpoint entry - its server runs on a machine of yours, reached
    by the relay at its address (endpoints.py shaped, then after_add: the files of its image, the steps there).
    An entry with license terms (mcp_terms.py) is added only once they are accepted: ACCEPT_TERMS (--accept-terms), its
    variable among ENV, an acceptance kept from before, or CONFIRM_TERMS(text) -> bool (a terminal's question); it is
    then given that variable. One built here (BUILT) was gated by mcp_build.build_and_add already."""
    LOG.info("mcp", f"add asked: {name}" + (f" as {local}" if local else "") + (f", backend {backend}" if backend else ""))
    entries, problems = catalog_entries(catalogs, fetch)
    for problem in problems:
        LOG.warning("mcp", f"catalog not read: {problem}")
        out(f"sandbox-ai mcp: catalog not read: {problem}")
    entry = find_entry(entries, name)
    terms = terms_module().checked(entry)
    if terms is not None and built is None:
        terms_module().gate(terms, entry["name"], env, accept_terms, confirm_terms, out)
        env = terms_module().with_accept(env, terms)
    elif accept_terms and terms is None:
        out(f"sandbox-ai mcp: {entry.get('name')} has no license terms to accept: --accept-terms is not needed")
    unsigned_note = []
    signed = check_signature(entry, unsigned, unsigned_note.append)
    if built is not None:
        # Built here (its catalog lists it, unpublished): the image is nobody's signed one, the note says so.
        entry = {**entry, "kind": "oci", "image": built["image"], "digest": built["digest"]}
        entry.pop("rootfs", None)
        signed, backend, pull = {"signed_by": None}, "podman", False
        unsigned_note = [f"sandbox-ai mcp: {entry.get('name')}: built here from {built['record']['repository']} at "
                         f"{built['record']['commit'][:12]}, not signed (no signature covers this image)"]
    backend = backend or ("podman" if shutil.which("podman") or not entry.get("rootfs") else "bwrap")
    if backend not in ("podman", "bwrap", "both"):
        raise ValueError("--backend is podman, bwrap or both")
    local = local or entry["name"]
    if not re.fullmatch(MCP_NAME_PATTERN, local) or local in BUILTIN:
        raise ValueError(f"invalid or reserved server name: {local}")
    if endpoints_module().is_endpoint_entry(entry) and (allow_private or allow_tcp or allow_hosts or allow_given == "yes"
                                                        or network_value(network) not in (None, "none")):
        # (said before anything else refuses it: it runs no container here, so it has no network of its own)
        raise ValueError(endpoint_refusal(local or entry.get("name"), {"endpoint": "a machine of yours"},
                                          "--network, --allow-private, --allow-tcp, --allow-host and --allow-given"))
    definition = {**definition_from_entry(entry, mounts, env, network, memory, pids, vpn, cpus=cpus, tmp=tmp,
                                          allow_private=allow_private, allow_tcp=allow_tcp, local=local,
                                          allow_hosts=allow_hosts, out=out, tls_check=tls_check),
                  **signed,
                  **({"catalog": entry["_catalog"]} if isinstance(entry.get("_catalog"), str) else {}),
                  **({"built": dict(built["record"])} if built is not None else {})}
    if burp is None and str(entry.get("id") or "") == burp_module().SOURCE:
        burp = {}  # the catalog's Burp: host mode unless container mode is asked for
    if burp is not None:
        definition = validated_image(burp_module().shaped(
            local, definition, burp, entry, out,
            secret_exists=lambda secret: offered_secret_value(secret_value, f"{local}'s Burp licence key")(secret)
            is not None,
            is_own=is_own_folder), entry["name"])
    elif endpoints_module().is_endpoint_entry(entry):
        definition = validated_image(endpoints_module().shaped(local, definition, endpoint or {}, entry),
                                     entry["name"])
    elif endpoint:
        raise ValueError(f"--endpoint and --endpoint-token are for an endpoint entry (one that runs on a machine of "
                         f"yours, such as x64dbg), not {entry.get('name')}")
    if built is not None:
        definition = validated_image(definition, entry["name"])
    if backend in ("bwrap", "both"):
        definition = validated_image({**definition, "rootfs": entry_rootfs(entry, fetch)}, entry["name"])
    if backend == "bwrap":
        definition.pop("image")
        pull = False
    if "endpoint" in definition and (network_value(network) not in (None, "none") or allow_hosts or
                                     allow_given == "yes"):
        # (Burp's host mode, an endpoint entry: no container of it runs here - nothing to give it or release)
        raise ValueError(endpoint_refusal(local, definition, "--network targets, --allow-host and --allow-given"
                                          if network_value(network) == "targets" or allow_hosts or allow_given
                                          else f"--network {network_word(network_value(network))}"))
    if sys.platform == "darwin" and image_kind(definition):
        # Runs in podman machine's VM (mcp_machine.py); what does not run there yet is refused before the download.
        problem = machine_module().unsupported(local, definition, vpn=vpn)
        if problem:
            LOG.warning("mcp", f"add {local}: refused on macOS - {problem}")
            error = machine_module().add_refusal(problem, entry["name"], fix=launcher().FIXES.fix)
            for item in getattr(error, "fixes", [])[:1]:  # (a terminal: asked once, then added there)
                if launcher().FIXES.next_offered(item["title"], item["commands"][0]) == 0:
                    return None
            raise error
    if not (allow_private or allow_tcp or allow_hosts):
        # The target it was given in a variable (-e GITEA_HOST=...): proposed for release (asked on a terminal).
        definition = propose_given(local, definition, entry, out=out, given=allow_given)
    # What its network, limits and folders mean, the risk of a network or folder you chose: notes of an add that
    # works - in launcher.log, said only in debug mode (quiet on success, dead-end round R01; launchlog.note)
    note = LOG.noter(out, area="mcp")
    for line in network_said(local, definition, entry, network):
        note(line)
    recommended = {key: value for key, value in recommended_limits(entry).items()
                   if not {"memory": memory, "cpus": cpus, "pids": pids, "tmp": tmp}[key]}
    if recommended:
        note(f"sandbox-ai mcp: {local} gets the limits its catalog entry recommends: {limits_text(recommended)} "
             f"(sandbox-ai mcp set {local} changes them)")
    if image_kind(definition):  # (a folder you chose with a risk: noted, then added)
        check_image_mounts(local, definition, remember=False, warn=lambda line: note(f"sandbox-ai mcp: warning: {line}"))
    checked_behind_tor(local, definition, vpn, out, entry)
    create_mounts(definition, out, local, create=False)  # (its own folders: nothing in their way, before the pull)
    if pull:
        check_pull_room(local, entry)
        pull_image(definition["image"], local, out)
    create_mounts(definition, out, local)
    if "burp" in definition:  # container mode: your jar into its /burp; host mode: the extension jar, the endpoint
        definition = validated_image(burp_module().after_add(local, definition, out, probe_url=probe_url),
                                     entry["name"])
    elif "endpoint_entry" in definition:  # its files written for the other machine, the steps there, the endpoint
        definition = validated_image(endpoints_module().after_add(
            local, definition, out, secret_value=offered_secret_value(secret_value, f"the token of {local}")),
            entry["name"])
    write_definition(local, definition)
    for line in unsigned_note:
        out(line)
    form = " and ".join(([definition["image"]] if "image" in definition else []) +
                        ([f"rootfs {definition['rootfs']['sha256'][:12]} (Bubblewrap)"] if "rootfs" in definition else []))
    if built is not None:
        form += ", built here, not signed"
    LOG.info("mcp", f"{local} added ({form}; catalog {definition.get('catalog') or 'none'})")
    if definition.get("mounts"):
        note(f"sandbox-ai mcp: {local}'s folders (in its container: on this machine): {folders_text(local, definition)}"
            + (" - the exchange folder is made for each session (the agent has it as /mcp/" + local + "; copy there "
               "what the server shall work on; copies take space on the host's disk), the project's, read-only unless :rw: "
               "--mount /work=workspace" if any(m["host"] == EXCHANGE_HOST for m in definition["mounts"]) else
               " - the start's workspace is bound at each start, in an instance of that workspace's own"
               if any(m["host"] == WORKSPACE_HOST for m in definition["mounts"]) else "")
            + f" (sandbox-ai mcp set {local} --mount TARGET=FOLDER chooses another; TARGET=default the default)")
    out(f"sandbox-ai mcp: {local} added ({form}); use it with --mcp {local}")
    return definition


def network_said(local, definition, entry=None, given=None):
    """What `mcp add` (and `mcp set`) say of the network the server LOCAL gets: where it reaches, a warning where it
    reaches your local network."""
    network = definition.get("network", "none")
    lines = []
    if network == "allowlist":
        lines.append(f"sandbox-ai mcp: {local} reaches only {', '.join(definition.get('hosts', []))} (its catalog "
                     "entry's hosts, nothing else - not your local network, no DNS of its own)")
    elif network == "full" and egress_goes_to_internet(definition):
        lines.append(f"sandbox-ai mcp: WARNING: {local} reaches the whole public internet (egress-all follows your "
                     "default mcp_egress_default internet), whatever its session's allow-list says: an agent that may "
                     f"reach one host can make it send anything anywhere. Keep it to its session: sandbox-ai mcp set "
                     f"{local} --network session")
    elif network == "full":
        why = "--network session" if definition.get("scope") == "session" else \
            "--network egress-all" if network_value(given) == "full" else "its catalog entry asks for it"
        lines.append(f"sandbox-ai mcp: {local} reaches what the session of the agent that uses it may reach, and asks "
                     f"you about anything else (sandbox-ai approvals; {why}); never your local network"
                     + ("; the names of its TLS connections must be ones its session allows (the TLS name check)"
                        if tls_check_on(definition) else ""))
    elif network == "internet":
        lines.append(f"sandbox-ai mcp: WARNING: {local} reaches the whole public internet (--network internet), "
                     "whatever its session's allow-list says: an agent that may reach one host can make it send "
                     f"anything anywhere. Back to the session's own: sandbox-ai mcp set {local} --network session")
    elif network == "targets":
        why = "--network targets" if network_value(given) == "targets" else "its target is your own"
        opened = [*definition.get("allow_hosts", []), *definition.get("allow_private", []),
                  *definition.get("allow_tcp", [])]
        lines.append(f"sandbox-ai mcp: {local} reaches only the targets you release for it ({why}): "
                     + (", ".join(opened) if opened else "none yet") + " - nothing else, no DNS of its own")
        hint = targets_note(entry)
        if hint and not opened:
            lines.append(f"sandbox-ai mcp: {local}: {hint}")
    lines += [f"sandbox-ai mcp: {'' if line.startswith('WARNING: ') else 'warning: '}{line}"
              for line in metadata_said(definition)]
    note = egress_note(local, definition, entry)
    if note:
        warning = network == "lan" or (network != "targets" and (definition.get("allow_private") or
                                                                 definition.get("allow_tcp")))
        lines.append(f"sandbox-ai mcp: {'warning: ' if warning else ''}{note}")
    return lines


def metadata_said(definition):
    """What of DEFINITION's allow_tcp and allow_private names a cloud's metadata service (vpn_runtime.EGRESS_METADATA:
    instance credentials): an ADDRESS:PORT you named (in any notation) and a network you named that holds one are
    opened - a warning of what that hands the server (the user, 2026-12-27 and 2026-12-28: the human decides, as for
    the agent's own --allow-tcp and --allow-net: launcher.metadata_warnings)."""
    rt = egress_module().runtime()
    found = []
    for value in definition.get("allow_tcp", []) or []:
        with contextlib.suppress(ValueError):
            if rt.egress_metadata(rt.egress_endpoint(value)[0]):
                found.append(f"WARNING: {value} is a cloud's metadata service: the server reaches it and can take this "
                             "host's cloud credentials there (its instance role, tokens)")
    for value in definition.get("allow_private", []) or []:
        with contextlib.suppress(ValueError):
            net = rt.egress_network(value)
            held = [str(meta.network_address) for meta in rt.EGRESS_METADATA
                    if net.version == meta.version and net.overlaps(meta)]
            if held:
                found.append(f"WARNING: {value} holds a cloud's metadata service ({', '.join(held)}): the server "
                             "reaches it and can take this host's cloud credentials there (its instance role, tokens)")
    return found


def create_mounts(definition, out=print, name=None, create=True):
    """The writable host folders of DEFINITION that are not there yet, created (mount_host); the folders of server
    NAME's own (own_folder) made 0700 whatever their mode, never through a link (make_own_folder; without CREATE only
    checked); the start's workspace is none of them (bound at each start)."""
    for mount in definition.get("mounts", []):
        if mount["host"] in FOLDER_MARKERS:
            continue
        if name and is_own_folder(name, mount["target"], mount["host"]):
            make_own_folder(name, mount["target"], out, create=create)
        elif create and mount.get("mode") == "rw" and not Path(mount["host"]).exists():
            mount_host(f"{mount['target']}={mount['host']}:rw", mount["host"], "rw", create=True, out=out)


def read_config():
    """(path, document) of the user's mcp.json ({} when there is none)."""
    path = config_file()
    try:
        document = json.loads(path.read_text()) if path.is_file() else {}
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: invalid JSON: {exc}") from None
    if not isinstance(document, dict):
        raise ValueError(f"{path}: MCP servers must be an object of NAME: definition")
    return path, document


_filelock = None


def config_lock():
    """The lock of a read-modify-write of mcp.json (filelock.py, mcp.json.lock): `mcp add` and `mcp set` run side by
    side (the app's MCP page and a terminal) each read the file and wrote it back whole - one change was lost."""
    global _filelock
    if _filelock is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_filelock_for_mcp", HERE / "filelock.py")
        with LOADING:
            if _filelock is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _filelock = loaded
    return _filelock.locked(config_file())


def write_definition(name, definition):
    """DEFINITION as server NAME in the user's mcp.json, replaced in one step (under config_lock: the other servers'
    definitions as they are now). Returns what is said of it, or None: a remote server's API key kept for another
    host than DEFINITION's is deleted first (mcp_remote.key_left_behind)."""
    import tempfile
    settle_exchange()  # (the old defaults first: what is written now is chosen)
    with config_lock():
        path, document = read_config()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        said = remote_module().key_left_behind(name, document.get(name), definition) \
            if is_remote(document.get(name)) else None
        document[name] = definition
        fd, temporary = tempfile.mkstemp(prefix=".mcp-", dir=path.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(document, stream, indent=2)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)  # (a full disk: no .mcp-* file left beside it)
            raise
    return said


SET_KEYS = ("memory", "cpus", "pids", "tmp", "network", "mounts", "env", "vpn", "recommended", "tool_timeout",
            "allow_private", "allow_tcp", "allow_hosts", "tls_check")
# What `mcp set` changes of a container, none of which a server reached at its endpoint has (set_definition).
ENDPOINT_UNUSED = (("memory", "--memory"), ("cpus", "--cpus"), ("pids", "--pids"), ("tmp", "--tmp"),
                   ("recommended", "--recommended"), ("mounts", "--mount"), ("env", "--env"), ("vpn", "--vpn"))


def set_definition(name, changes, entry=None, fetch=None, catalogs=None):
    """(old definition, new definition) of server NAME of the user's mcp.json with CHANGES ({memory, cpus, pids,
    network, mounts: [TARGET=HOST[:ro|rw]], env: [NAME | NAME=VALUE | NAME@SECRET] (all of its variables:
    entry_variables), vpn: PROFILE or None}; a key left out stays as it is; memory,
    cpus or pids None: back to the default), checked as `mcp add` checks them: the mounts and variables against the
    catalog entry (ENTRY, else read from the catalog it was added from), the limits, network and VPN as add takes them.
    Its image, rootfs, signature and catalog stay as they are. Nothing is written or created here (set() does)."""
    if set(changes) - set(SET_KEYS):
        raise ValueError(f"only {', '.join(SET_KEYS)} can be set")
    _path, document = read_config()
    if name not in document:
        if name not in BUILTIN and not name.startswith("team-"):
            error = ValueError(f"MCP server {name} is defined nowhere (not in {config_file()}, not built in, not a "
                               f"team's board): add it with sandbox-ai mcp add {name} (a server of a catalog: "
                               f"sandbox-ai mcp catalog lists them); one a project file's mcp_servers defines is "
                               f"changed there or on the board")
            # (what adds it - its catalog's, a remote preset - for `mcp set`'s offer: dead-end round R30)
            try:
                error.fixes, error.mode = adding_fixes(launcher().parse_args(["codex"]), [name])
            except Exception as exc:  # noqa: BLE001 - only for the offer: the refusal stands without it
                LOG.debug("mcp", f"what adds {name} was not found", exc)
            raise error
        where = "built in" if name in BUILTIN else "a team's board"
        raise ValueError(f"MCP server {name} is not in {config_file()} ({where}): only a server of yours can be set")
    old = validated({name: document[name]}, config_file())[name]
    if old.get("endpoint") and (network_value(changes.get("network")) not in (None, "none") or
                                any(changes.get(key) for key in OPENED_KEYS)):
        raise ValueError(endpoint_refusal(name, old, "--network, --allow-private, --allow-tcp and --allow-host"))
    if old.get("endpoint"):
        # (review 0.2.92 mcp r1: limits, folders, variables and a VPN were written into a remote or endpoint server's
        # definition - "limits now 2g, 2 CPUs" - although no container of it runs to hold them; folders and variables
        # said "add it again")
        unused = [flag for key, flag in ENDPOINT_UNUSED if changes.get(key) not in (None, False, [], "")]
        if unused:
            raise ValueError(f"MCP server {name} is reached at its endpoint ({old.get('endpoint')}): it runs no "
                             f"container here, so {', '.join(unused)} "
                             f"{'do' if len(unused) > 1 else 'does'} not apply - only --tool-timeout can be set")
    new = json.loads(json.dumps(old))
    changes = dict(changes)
    if "tool_timeout" in changes:  # the agents' wait for one of its calls, for a server of either kind
        new.pop("tool_timeout", None)
        timeout = changes.pop("tool_timeout")
        if timeout is not None:
            new["tool_timeout"] = checked_tool_timeout(timeout, "--tool-timeout")
        if not changes:
            return old, (validated_image(new, f"MCP server {name}") if image_kind(old)
                         else validated({name: new}, config_file())[name])
    if changes.pop("recommended", False):
        # The limits its catalog entry recommends, for those not given here as well.
        recommended = recommended_limits(entry or catalog_entry_of(name, old, fetch, catalogs))
        if not recommended:
            raise ValueError(f"MCP server {name}: its catalog entry recommends no limits (the defaults are its own)")
        changes = {**recommended, **changes}
    limits = checked_limits({key: changes[key] for key in LIMIT_KEYS if changes.get(key) not in (None, "")},
                            f"MCP server {name}")
    if not image_kind(old):
        if set(changes) - set(LIMIT_KEYS):
            raise ValueError(f"MCP server {name} runs a command: its network, folders and VPN are its options in "
                             f"{config_file()}; only --memory, --cpus, --pids and --tmp can be set here")
        options = list(old.get("options", []))
        for key in LIMIT_KEYS:
            if key in changes:
                options = without_option(options, LIMIT_OPTIONS[key])
                if key in limits:
                    options += [LIMIT_OPTIONS[key], str(limits[key])]
        new["options"] = options
        new = validated({name: new}, config_file())[name]
        check_tmp_fits(default_limits(new), f"MCP server {name}")
        return old, new
    for key in LIMIT_KEYS:
        if key in changes:
            new.pop(key, None)
            if key in limits:
                new[key] = cpus_number(limits[key]) if key == "cpus" else limits[key]
    if "network" in changes:
        changes = {**changes, "network": network_value(changes["network"])}
        new.pop("scope", None)  # (egress-all follows your default again unless the new choice is session)
        if changes["network"] == SESSION_WORD:
            changes["network"], new["scope"] = "full", "session"
        if changes["network"] not in NETWORKS:
            raise ValueError(f"--network must be {NETWORK_CHOICES_TEXT}")
        new["network"] = changes["network"]
        if changes["network"] != "full":
            new.pop("tls_check", None)  # (the check is for the session's servers)
        new.pop("hosts", None)
        if changes["network"] == "allowlist":
            # Its catalog entry's hosts, as add takes them.
            source = entry or catalog_entry_of(name, old, fetch, catalogs)
            if network_value(source.get("network")) != "allowlist" or not source.get("hosts"):
                raise ValueError(f"MCP server {name}: its catalog entry has no hosts to keep it to: --network "
                                 "egress-all (the internet, not your network) or offline")
            new["hosts"] = [str(host) for host in source["hosts"]]
        if changes["network"] == "none":
            for key in ("allow_private", "allow_tcp"):
                if not changes.get(key):
                    new.pop(key, None)
        if changes["network"] != "targets" and not changes.get("allow_hosts"):
            new.pop("allow_hosts", None)  # (names you released: a targets server's alone)
    for key in ("allow_private", "allow_tcp", "allow_hosts"):
        if key in changes:
            new.pop(key, None)
            if changes[key]:
                new[key] = list(changes[key])
    if "tls_check" in changes:  # True, False; None: back to your default
        new.pop("tls_check", None)
        if changes["tls_check"] is not None:
            if new.get("network") != "full":
                raise ValueError(f"MCP server {name}: --tls-check is for a server of the network egress-all or "
                                 "session (its connections are the session's)")
            new["tls_check"] = changes["tls_check"]
    if "vpn" in changes:
        new.pop("vpn", None)
        if changes["vpn"]:
            launcher().load_vpn_module().check_name(changes["vpn"])
            new["vpn"] = changes["vpn"]
    if "mounts" in changes or "env" in changes:
        entry = entry or catalog_entry_of(name, old, fetch, catalogs)
        if "mounts" in changes:
            # Those given; every other one its default (--no-mounts, none given: no folder at all).
            new["mounts"] = entry_mounts(entry, changes["mounts"], local=name, defaults=bool(changes["mounts"]))
        if "env" in changes:
            # All of its variables (as add takes them): NAME, NAME=VALUE (never for a secret one), NAME@SECRET.
            new = {**{key: value for key, value in new.items() if key not in ENV_KEYS},
                   **entry_variables(entry, changes["env"])}
    return old, validated_image(new, f"MCP server {name}")


def set_changes(a):
    """The CHANGES of set_definition from `mcp set`'s arguments A (a limit given as "default": back to the default)."""
    changes = {}
    for key in LIMIT_KEYS:
        value = getattr(a, key)
        if value is not None:
            changes[key] = None if str(value).strip().lower() == "default" else value
    if a.network:
        changes["network"] = a.network
    if getattr(a, "tls_check", None) is not None:
        changes["tls_check"] = TLS_CHECK_WORDS[a.tls_check]
    allowed = {"allow_private": getattr(a, "allow_private", None), "allow_tcp": getattr(a, "allow_tcp", None),
               "allow_hosts": getattr(a, "allow_host", None)}
    if getattr(a, "no_allow", False):
        if any(values is not None for values in allowed.values()):
            raise ValueError("--no-allow takes your network away again; give it or --allow-private/--allow-tcp/"
                             "--allow-host, not both")
        changes.update(allow_private=[], allow_tcp=[], allow_hosts=[])
    for key, values in allowed.items():
        if values is not None:
            changes[key] = list(values)
    for key, values, none in (("mounts", a.mount, a.no_mounts), ("env", a.env, a.no_env)):
        if values is not None and none:
            raise ValueError(f"--no-{key} takes all of them away; give it or the new ones, not both")
        if values is not None or none:
            changes[key] = list(values or [])
    if a.vpn and a.no_vpn:
        raise ValueError("--vpn PROFILE or --no-vpn, not both")
    if a.vpn or a.no_vpn:
        changes["vpn"] = a.vpn or None
    if getattr(a, "recommended", False):
        changes["recommended"] = True
    if getattr(a, "tool_timeout", None) is not None:
        changes["tool_timeout"] = parse_tool_timeout(a.tool_timeout)
    if not changes:
        raise ValueError("give what to change: --memory, --cpus, --pids, --tmp, --recommended, --network, "
                         "--tls-check, --allow-private, --allow-tcp, --allow-host, --no-allow, --mount, --env, --vpn "
                         "or --tool-timeout")
    return changes


def without_option(options, option):
    """OPTIONS without OPTION (OPTION VALUE and OPTION=VALUE)."""
    kept, skip = [], False
    for token in options:
        if skip:
            skip = False
        elif token == option:
            skip = True
        elif not token.startswith(option + "="):
            kept.append(token)
    return kept


def catalog_entry_of(name, definition, fetch=None, catalogs=None):
    """The catalog entry server NAME was added from (its definition's "source" in its "catalog", or CATALOGS): which
    folders and variables it takes. ValueError when the catalog cannot be read or no longer has it."""
    source = definition.get("source")
    if not isinstance(source, str):
        raise ValueError(f"MCP server {name}: it does not say which catalog entry it is, so the folders and variables "
                         "it takes are not known: add it again (sandbox-ai mcp add)")
    sources = catalogs or ([("c0", definition["catalog"])] if isinstance(definition.get("catalog"), str) else None)
    entries, problems = catalog_entries(sources, fetch)
    bare = source.rpartition(":")[2]
    matches = [entry for _prefix, entry in entries if entry.get("id") == source or entry.get("name") == bare]
    if not matches:
        raise ValueError(f"MCP server {name}: its catalog entry {source} cannot be read now"
                         + (f" ({'; '.join(problems)})" if problems else "") + ": the folders and variables it takes "
                         "are not known")
    # As `mcp add` checked it: a server added from a signed catalog takes the entry only with a good signature by a
    # trusted key again (the catalog may have changed since); one that does not verify never; one added unsigned may
    # stay unsigned.
    check_signature(matches[0], unsigned=not definition.get("signed_by"), out=lambda line: None)
    return matches[0]


def set_server(name, changes, stop_running=False, out=print, fetch=None, catalogs=None, allow_given=None):
    """sandbox-ai mcp set NAME: CHANGES (set_definition) written into mcp.json, a writable folder that is not there yet
    created; its running instances are stopped with STOP_RUNNING (a start that uses it starts it again with these
    settings), else they run on as they are until stopped - a start meanwhile gets an instance of its own with the
    new definition (start_instance). {"server", "changed": [keys], "definition", "running": [instances], "stopped": [...],
    "message"}."""
    old, new = set_definition(name, changes, fetch=fetch, catalogs=catalogs)
    if ("env" in changes or "network" in changes) and not any(key in changes for key in OPENED_KEYS):
        # A variable that names its target given now (-e GITEA_HOST=...): proposed for release.
        new = propose_given(name, new, out=out, given=allow_given)
    changed = sorted(key for key in set(old) | set(new) if old.get(key) != new.get(key))
    result = {"server": name, "changed": changed, "definition": new, "running": [], "stopped": []}
    if not changed:
        result["message"] = f"MCP server {name}: nothing changed"
        out(result["message"])
        return result
    if "vpn" in changed:
        checked_behind_tor(name, new, new.get("vpn"), out)
    note = LOG.noter(out, area="mcp")  # (what it means, a risk you chose: debug mode only - quiet on success, R01)
    if {"network", "hosts", "allow_private", "allow_tcp", "allow_hosts"} & set(changed):
        for line in network_said(name, new, given=new.get("network")):
            note(line)
    if "mounts" in changed and image_kind(new):  # (a folder you chose with a risk: noted, set)
        check_image_mounts(name, new, remember=False, warn=lambda line: note(f"sandbox-ai mcp: warning: {line}"))
    create_mounts(new, out, name)
    write_definition(name, new)
    running = instances(name)
    result["running"] = running
    # (one reached at its endpoint runs no container: no limits to name - review 0.2.92 mcp r2)
    text = f"MCP server {name}: {', '.join(changed)} set" + (
        "" if new.get("endpoint") else f"; limits now {limits_text(default_limits(new))}")
    if "mounts" in changed:
        text += f"; folders now {folders_text(name, new) or 'none'}"
    if running and stop_running:
        for instance in running:
            stop(instance)
        result["stopped"] = running
        text += f". Stopped {', '.join(running)}: the next start that uses it starts it with these settings"
    elif running:
        text += (f". It runs ({', '.join(running)}) as it was until it is stopped; a start meanwhile gets an instance "
                 f"of its own with these settings (sandbox-ai mcp stop {name} ends the old one)")
    result["message"] = text
    out(text)
    return result


def remove_server(name, yes=False, ask=None, out=print):
    """sandbox-ai mcp remove NAME (dead-end round R01: there was no way but editing mcp.json): server NAME taken out of
    your mcp.json - its running instances stopped, the starts that name it detached (a running one live, where it
    can be: its relay closed; every one out of its saved options, whose next start would refuse a server no longer
    defined), a remote server's login deleted here. Asked first: ASK(question) -> bool (a terminal), YES without it;
    neither: refused, nothing changed. {"server", "removed", "stopped": [instances], "detached": [starts],
    "logged_out", "message"}."""
    if not re.fullmatch(MCP_NAME_PATTERN, str(name or "")):
        raise ValueError(f"Invalid MCP server name: {name!r}")
    _, document = read_config()
    if name not in document:
        if name in BUILTIN:
            raise ValueError(f"MCP server {name} is built in: it is in no mcp.json, nothing to remove")
        if name in team_definitions():
            raise ValueError(f"MCP server {name} is a team's board: it goes with its team (sandbox-ai team delete)")
        raise ValueError(f"Unknown MCP server: {name} (sandbox-ai mcp list)")
    try:
        users = serving().get(name, [])
    except (OSError, ValueError):
        users = []
    running = instances(name)
    question = f"Remove the MCP server {name}?" + (
        f" Its running {'instance stops' if len(running) == 1 else 'instances stop'} ({', '.join(running)})."
        if running else "") + (f" {', '.join(map(shown_text, users))} go{'es' if len(users) == 1 else ''} without it."
                               if users else "")
    if not yes:
        if ask is None:
            raise ValueError(f"MCP server {name} is not removed: asked first on a terminal; give --yes to remove it "
                             "without the question")
        if not ask(question):
            return {"server": name, "removed": False, "stopped": [], "detached": [], "logged_out": False,
                    "message": f"MCP server {name} is not removed"}
    detached = []
    for start in users:
        try:
            entry = starts_module().find(start)
            live = entry.get("state") in ("running", "paused") and entry.get("kind") != "mcp"
            try:
                detach(name, start, None, live, out=lambda text: LOG.info("mcp", f"remove {name}: {text}"))
            except ValueError:
                if not live:
                    raise
                detach(name, start, None, False, out=lambda text: LOG.info("mcp", f"remove {name}: {text}"))
            detached.append(start)
        except (OSError, ValueError) as exc:
            LOG.warning("mcp", f"remove {name}: {start} not detached", exc)
            out(f"sandbox-ai mcp: {shown_text(start)} still names {name}: {shown_text(str(exc))}")
    for instance in running:
        with server_lock(instance):
            stop_locked(instance, quiet=True)
    import tempfile
    with config_lock():
        path, document = read_config()
        definition = document.pop(name, None)
        fd, temporary = tempfile.mkstemp(prefix=".mcp-", dir=path.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(document, stream, indent=2)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
    logged_out = False
    if isinstance(definition, dict) and is_remote(definition):
        try:  # (its tokens: revoked where the server offers it, deleted here; an API key deleted here)
            if remote_module().needs_key(definition):
                logged_out = remote_module().forget_key(name)
                said = "its API key deleted" if logged_out else "it had no API key here"
            else:
                said = remote_module().oauth_module().logout(name)
                logged_out = "had no login" not in said
            LOG.info("mcp", f"remove {name}: {said}")
        except (OSError, ValueError) as exc:
            LOG.warning("mcp", f"remove {name}: its login was not deleted", exc)
            out(f"sandbox-ai mcp: the login of {name} is still kept: {shown_text(str(exc))} (sandbox-ai mcp logout "
                f"{name})")
    LOG.info("mcp", f"{name} removed" + (f"; stopped {', '.join(running)}" if running else "")
             + (f"; detached from {', '.join(detached)}" if detached else ""))
    message = f"sandbox-ai mcp: {name} removed"
    out(message)
    return {"server": name, "removed": True, "stopped": running, "detached": detached, "logged_out": logged_out,
            "message": message}


def catalog_label(source):
    """A catalog's name for people, from its URL or path: REPO (github.com/OWNER) for a catalog on GitHub,
    NAME (sandbox-ai's copy) for the copy in sandbox-ai's own tree, else the address itself."""
    source = str(source)
    github = re.fullmatch(r"https://(?:raw\.githubusercontent\.com|github\.com)/([^/]+)/([^/]+)/.*", source)
    if github:
        return f"{github[2]} (github.com/{github[1]})"
    path = Path(source)
    if not source.startswith("https://") and path.name == "catalog.json" and \
            path.parent.name in LOCAL_CATALOGS.values() and path.parent.parent.name == "projects":
        return f"{path.parent.name} (sandbox-ai's copy)"
    return source.removeprefix("https://")


def origin(name, definition):
    """Where server NAME's DEFINITION comes from, for mcp list: {"catalog": a name for people, "catalog_source":
    the catalog's URL or path (None if not from a catalog or not known), "signed": True (its catalog's signature
    verified), False (added --unsigned, or built here), None (not from a catalog, or not known), and for an image built
    here (mcp add --build) "built": {commit, repository, path, archive_sha256, at}}. `mcp add` records the catalog
    since 0.1.78; an image server added before says so."""
    if name in BUILTIN and definition == BUILTIN[name]:
        return {"catalog": "built-in", "catalog_source": None, "signed": None}
    if is_remote(definition):  # (hosted on the internet: sandbox-ai's preset, or a URL you gave)
        preset = definition["remote"].get("preset")
        return {"catalog": f"remote, preset {preset}" if preset else "remote (your URL)", "catalog_source": None,
                "signed": None}
    if not image_kind(definition):
        return {"catalog": "team" if name.startswith("team-") else "own (mcp.json)", "catalog_source": None,
                "signed": None}
    signed = (definition["signed_by"] is not None) if "signed_by" in definition else None
    # Built here (mcp add --build): never signed, whatever is said of it - and said so wherever it is shown.
    built = {"built": dict(definition["built"]), "signed": False} if isinstance(definition.get("built"), dict) else {}
    if isinstance(definition.get("catalog"), str):
        return {"catalog": catalog_label(definition["catalog"]), "catalog_source": definition["catalog"],
                "signed": signed, **built}
    return {"catalog": "unknown (added before 0.1.78)", "catalog_source": None, "signed": signed, **built}


def config_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "mcp.json"


_team = None  # (the folder it was loaded from, team.py)
_team_source = None  # the function that gives team.py where the launcher loaded this module for its run


def team_definitions():
    """{team-NAME: the board of team NAME} of every team (team.py); a team that cannot be read is left out, never
    a reason for another start to fail."""
    global _team
    try:
        with LOADING:
            if _team is None and _team_source is not None:  # (the launcher's run: its starts.py's team.py)
                _team = (HERE, _team_source())
            if _team is None or _team[0] != HERE:  # (team.py once per copy of this file: definitions() runs it each time)
                spec = importlib.util.spec_from_file_location("team_for_mcp", HERE / "team.py")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                _team = (HERE, module)
        return _team[1].definitions()
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def definitions(project=None):
    result = {**BUILTIN, **team_definitions()}
    path = config_file()
    if path.is_file():
        try:
            document = json.loads(path.read_text())
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"{path}: invalid JSON: {exc}") from None
        if isinstance(document, dict) and not exchange_settled():
            document = legacy_exchange(document)[0]  # (until a start or a change settles it on disk: settle_exchange)
        result.update(validated(document, path))
    if project:
        result.update(validated(project.get("mcp_servers", {}), "project configuration"))
    return result


# --- the old default of /work (the start's workspace) is the exchange folder now ---------------------------------------
# (user 2026-12-13: "default is b"): a definition of this machine with /work = @workspace was made by the old default (an
# explicit --mount /work=@workspace could not be told from it, and was no usual thing): it becomes the exchange folder at
# the first start after the update (settle_exchange: the file is rewritten once, the marker file says it is done), said
# once per server ("MCP server X now works on an exchange folder; --mcp-mount X:/work=workspace gives it the project
# again"). Everything chosen after that - `mcp set X --mount /work=workspace` - stays as chosen. A project file's
# definitions are the file author's and are not touched.

def exchange_marker():
    """The file whose existence says the old defaults were settled (settle_exchange)."""
    return config_file().parent / "mcp-exchange-settled"


def exchange_notes_file():
    """The servers whose /work settle_exchange changed and that no start has said so for yet."""
    return config_file().parent / "mcp-exchange-notes.json"


def exchange_settled():
    return exchange_marker().exists()


def legacy_exchange(document):
    """(DOCUMENT with every server's /work that is the start's workspace as the exchange folder, [the names changed])."""
    changed, found = {}, []
    for name, definition in document.items():
        mounts = definition.get("mounts") if isinstance(definition, dict) else None
        if isinstance(mounts, list) and any(isinstance(m, dict) and m.get("target") == WORKSPACE_TARGET
                                            and m.get("host") == WORKSPACE_HOST for m in mounts):
            definition = {**definition, "mounts": [
                {**m, "host": EXCHANGE_HOST, "mode": "rw"} if isinstance(m, dict) and m.get("target") == WORKSPACE_TARGET
                and m.get("host") == WORKSPACE_HOST else m for m in mounts]}
            found.append(name)
        changed[name] = definition
    return changed, found


def write_document(path, document):
    """DOCUMENT as the file PATH, replaced in one step (as write_definition)."""
    import tempfile
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".mcp-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(document, stream, indent=2)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def settle_exchange():
    """Rewrite the user's mcp.json once (under config_lock) with the old default of /work as the exchange folder, write
    the marker and remember the servers it changed (exchange_notes_file), unless that was done before. The names
    changed ([] after the first time)."""
    if exchange_settled():
        return []
    with config_lock():
        if exchange_settled():
            return []
        path, document = read_config()
        document, found = legacy_exchange(document)
        if found:
            write_document(path, document)
            with contextlib.suppress(OSError):
                exchange_notes_file().write_text(json.dumps(found))
        with contextlib.suppress(OSError):
            exchange_marker().parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            exchange_marker().write_text("the old default of /work (the start's workspace) is the exchange folder now\n")
        return found


def exchange_migration_notes(names):
    """[text] for each of NAMES whose /work settle_exchange changed, said once (the name is dropped from the file)."""
    try:
        pending = json.loads(exchange_notes_file().read_text())
    except (OSError, ValueError, RecursionError):
        return []
    if not isinstance(pending, list):
        return []
    said = [name for name in dict.fromkeys(names) if name in pending]
    if said:
        rest = [name for name in pending if name not in said]
        with contextlib.suppress(OSError):
            if rest:
                exchange_notes_file().write_text(json.dumps(rest))
            else:
                exchange_notes_file().unlink()
    return [f"MCP server {name} now works on an exchange folder (/mcp/{name} in your sandbox); --mcp-mount "
            f"{name}:/work=workspace gives it the project again" for name in said]


def pod_name(name):
    """Fixed pod name of MCP server NAME, so a stale pod can be found and removed."""
    return f"agent-mcp-{name}"


# What a server's state needs of the launcher, without loading it (`sandbox-ai list` and `mcp list`, which the app
# asks every few seconds): through the launcher once that is loaded, else the same here (a test keeps both the same).
_procinfo = None


def socket_dir(name):
    """launcher().mcp_socket_dir(NAME): the host directory holding the Unix socket of MCP server NAME."""
    if _launcher is not None:
        return _launcher.mcp_socket_dir(name)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "sandbox-ai" / "mcp" / name / "sock"


def process_cmdline(pid, start, proc):
    """launcher().process_cmdline."""
    global _procinfo
    if _launcher is not None:
        return _launcher.process_cmdline(pid, start, proc)
    if _procinfo is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_procinfo_for_mcp", HERE / "procinfo.py")
        with LOADING:
            if _procinfo is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _procinfo = loaded
    return _procinfo.recorded_cmdline(pid, start, proc)


def state_dir(name):
    return socket_dir(name).parent


def load_state(name):
    """The state of server NAME's sandbox ({} when there is none, or it is damaged: valid JSON of another shape -
    a list, a number - ended `mcp list` for every server, and `mcp stop`, with an AttributeError)."""
    try:
        state = json.loads((state_dir(name) / "mcp.json").read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return state if isinstance(state, dict) else {}


def save_state(name, data):
    import tempfile
    directory = state_dir(name)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".mcp-", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, indent=2)
        os.replace(temporary, directory / "mcp.json")
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)  # (a full disk: no .mcp-* file left in the server's state folder)
        raise


def status(name):
    """running: the supervisor of this server is alive (not a reused PID).

    Decided by the supervisor alone: the socket directory is writable by the
    untrusted server, which could otherwise fake being stopped. Once per server while a listing runs (read_once:
    `mcp list` asked it of every server for the starts they serve, then again for each server's row)."""
    return read_once(("status", str(name)), lambda: looked_up_status(name))


def looked_up_status(name):
    """status(NAME), looked up now."""
    state = load_state(name)
    cmdline = process_cmdline(state.get("pid"), state.get("pid_start"), PROC)
    directory = os.fsencode(str(socket_dir(name)))
    return "running" if any(arg == directory or arg == directory + b"/server.sock" for arg in cmdline) else "stopped"


# A line of a server's log that says how its own Tor bootstraps (vpn.mcp_wrapper's "sandbox-ai mcp: vpn: ...", a
# command server's own start "agent-sandbox: vpn: ..."): said by the start that waits for it (wait_for_socket).
TOR_PROGRESS = LazyRegex(r"(?:sandbox-ai mcp|agent-sandbox): (vpn: (?:tor: |Tor bootstrap ).{1,400})")


def wait_for_socket(path, log, process, timeout=READY_TIMEOUT, ready=None, name=None, clock=time.monotonic,
                    sleep=time.sleep, say=None):
    """Until the server's socket PATH is there (READY: macOS, see machine_ready), or the sandbox ended. Past TIMEOUT
    it waits as long as the server's LOG says new lines (progress.StartWatch: a server behind a Tor of its own
    bootstraps for minutes), and what its Tor says of its bootstrap is said here too, as "MCP server NAME: vpn:
    tor: bootstrapped 69% ..." (SAY, default standard error: the start's progress shows it)."""
    progress = progress_module()
    deadline = clock() + timeout
    ready = ready or path.exists
    watch = progress.StartWatch(log, clock, cap=max(progress.START_CAP, timeout))
    position = log.stat().st_size if name and log.exists() else 0
    say = say or (lambda text: print(text, file=sys.stderr, flush=True))

    def relay():
        nonlocal position
        try:
            with open(log, "rb") as stream:
                stream.seek(position)
                chunk = stream.read(1 << 16)
        except OSError:
            return
        complete = chunk[:chunk.rfind(b"\n") + 1]
        position += len(complete)
        for raw in complete.decode(errors="replace").splitlines():
            found = TOR_PROGRESS.fullmatch(raw.strip())
            if found:
                say(f"agent-sandbox: MCP server {progress.shown(name, 80)}: {progress.shown(found[1], 300)}")
    delays = poll_delays()
    while not ready():
        if name:
            relay()
        if process.poll() is not None:
            tail = shown_text(log.read_text(errors="replace")[-3000:]) if log.exists() else ""
            raise RuntimeError(f"MCP server sandbox failed to start (status {process.returncode}):\n{tail}")
        over = watch.over(clock() > deadline)
        if over:
            raise RuntimeError(f"MCP server {name + ' ' if name else ''}did not become ready: {watch.why(over)}; see "
                               f"{log}")
        sleep(next(delays))


def poll_delays(first=0.01, cap=0.2):
    """The waits between two looks at a server's socket: FIRST, doubled each time up to CAP, then CAP for good - a
    socket that is there a few ms after the start is seen then, not after a fixed 0.2 s (that fixed wait cost every
    server, up to 0.2 s each, in front of its tools), and a slow server is looked at every 0.2 s as before."""
    delay = min(first, cap)
    while True:
        yield delay
        delay = min(cap, delay * 2)


def machine_ready(name, a, runner=None):
    """macOS: {"ready": probe} for wait_for_socket - the server's socket lies in a Podman volume in podman machine's
    VM (agent_sandbox.mcp_volume), asked for through podman exec into the server's container; {} elsewhere."""
    if not launcher().on_machine(a):
        return {}
    record = {"pod": pod_name(name), "podman_url": a.podman_url}

    def probe():
        command = launcher().machine_exec(record, ["--internal-attach-probe",
                                                   f"{launcher().MCP_SERVE_DIR}/server.sock"], interactive=False)
        try:
            return (runner or subprocess.run)(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                                              check=False).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    return {"ready": probe}


def definition_digest(definition, backend, podman_url=None):
    """Identity of a server instance: everything that decides what it can reach (its tool_timeout is the agents'
    setting, not the server's: a change of it makes no instance of its own)."""
    import hashlib
    definition = {key: value for key, value in definition.items() if key != "tool_timeout"}
    return hashlib.sha256(json.dumps([definition, backend, podman_url], sort_keys=True).encode()).hexdigest()


@contextlib.contextmanager
def server_lock(name, timeout=180):
    """Serialize start and stop of one server: a second agent waits until the first has started it,
    then reuses it, instead of starting another server on the same HOME."""
    if not re.fullmatch(INSTANCE_PATTERN, name):
        raise ValueError(f"Invalid MCP server name: {name!r}")
    directory = state_dir(name)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > deadline:
                    raise ValueError(f"MCP server {name} is busy (being started or stopped); try again") from None
                time.sleep(0.2)
        yield
    finally:
        os.close(fd)


def network_of(definition):
    """(reaches the network, its own VPN profile or None) of the server DEFINITION: an image's "network" and "vpn", a
    command's options (--offline, --vpn), a helper (it reaches its provider; its VPN is the one it is started with)."""
    if image_kind(definition):
        return definition.get("network", "none") != "none", definition.get("vpn")
    if "helper" in definition:
        return True, None
    l = launcher()
    options = l.canonical_options(definition.get("options", []))
    # --offline, or --profile offline (modes.mcp_has_network reads both, as the security modes do).
    return l.MODES.mcp_has_network(definition, l), option_value(options, "--vpn")


class LentVpn(str):
    """The name of the VPN profile a server reaches the network through when it borrows its start's tunnel of it
    (vpn.lends: a WireGuard key, Mullvad's too, or a persistent Tailscale node runs in one sandbox at a time, so the
    start lends its tunnel instead of the server bringing up a second one of the same key). A str: compared, saved
    and shown as the profile's name. LENT_BY: the start's run, None while the start does not run (its checks)."""

    def __new__(cls, profile, lent_by=None):
        value = super().__new__(cls, profile)
        value.lent_by = lent_by
        return value


def lent_of(vpn):
    """(True, the run) for a VPN the server borrows (LentVpn), else (False, None). Told by its kind's name and its
    attribute, not by the class: the launcher and this file are each loaded by path, and another copy of this module
    (the launcher's own) makes its LentVpn - a str with lent_by all the same (a plain str has no such attribute)."""
    if isinstance(vpn, str) and type(vpn).__name__ == "LentVpn" and hasattr(vpn, "lent_by"):
        run = vpn.lent_by
        return True, run if isinstance(run, str) else None
    return False, None


def vpn_conflicts(name, definition, vpn, tor, lent=False):
    """Why the command server NAME cannot be started behind the start's VPN (its own start would refuse it, after the
    agent's start had begun), or None: its own resolvers (--nameserver), with Tor or a lent tunnel (LENT) no
    connection proxy (--no-proxy), with Tor the host's ports without --vpn-bypass-host-ports."""
    if "command" not in definition:
        return None
    options = launcher().canonical_options(definition.get("options", []))
    given = {token.split("=", 1)[0] for token in options}
    if "--nameserver" in given:
        return (f"MCP server {name} names resolvers of its own (--nameserver), which conflicts with the start's "
                f"--vpn {vpn}: drop it from its options (the VPN's resolvers answer)")
    if lent and "--no-proxy" in given:
        return (f"MCP server {name} has --no-proxy, and it reaches the network through the start's tunnel of {vpn}, "
                "lent to it: the connection proxy is what hands its connections to the tunnel's relay. Drop it from "
                "its options")
    if not tor and "--vpn-bypass-tcp" in given:
        return (f"MCP server {name} has --vpn-bypass-tcp, which goes with a Tor profile only, and the start's --vpn "
                f"{vpn} is none: drop it from its options")
    if tor and "--no-proxy" in given:
        return (f"MCP server {name} has --no-proxy, and behind the start's Tor profile {vpn} the connection proxy is "
                "what hands its connections to Tor: drop it from its options")
    if tor and "--vpn-bypass-host-ports" not in given:
        # Host ports the options give outright, or bring along (--llm of this host's loopback, a Git login of a
        # server on localhost): read as its own start reads them.
        ports = []
        try:
            parsed = launcher().parse_args([definition.get("agent", "codex"), *options])
            ports = list(launcher().host_ports(parsed))
        except (SystemExit, ValueError, OSError, KeyError, AttributeError):
            ports = ["?"] if "--allow-host-port" in given else []
        if ports:
            return (f"MCP server {name} reaches the host's ports ({', '.join(map(str, ports))}: --allow-host-port, or "
                    f"what opens one), which lie past the start's Tor profile {vpn}: drop what opens them, or give it "
                    "--vpn-bypass-host-ports if you mean it")
    return None


def server_options(definition, vpn):
    """The options a command server's own start gets: --vpn-bypass-host-ports and --vpn-bypass-tcp only with a VPN
    in front (given to this start, or its own --vpn); without one its start refused them and never came up."""
    options = list(definition.get("options", []))
    if vpn or option_value(launcher().canonical_options(options), "--vpn"):
        return options
    kept, skip = [], False
    for token in options:
        if skip:
            skip = False
            continue
        name = token.split("=", 1)[0]
        if name == "--vpn-bypass-tcp" and "=" not in token:
            skip = True  # its value follows
        if name not in ("--vpn-bypass-host-ports", "--vpn-bypass-tcp"):
            kept.append(token)
    return kept


# --- the one place that gives an MCP server its network --------------------------------------------------------
#
# server_network() decides it for every kind of server and every way one comes up (a start's --mcp, a helper, mcp
# start [--vpn] [--for], mcp attach [--live], a team's member, a restart, a server shared by several starts); every
# command that starts a server takes the plan it returns (image_command, connection_command, the launcher's
# options) and nothing else names a network. tests/test_mcp_vpn.py holds every path, server kind and VPN kind to it
# and checks that no other code in this file builds a network option. After the start verify_network() proves what
# the plan asked for (vpn.check_vpn_container, vpn.check_pod_vpn) and stops a server that does not have it.

PLAN_KINDS = ("image", "command", "helper")

# How the signed catalogs' servers fare behind a Tor profile. Tor is transparent there: every TCP connection goes to
# tor's TransPort, which accepts it at once and only then has an exit try the destination; every lookup on port 53
# goes to tor's DNSPort, which answers A, AAAA and PTR questions only; UDP, ICMP and raw sockets do not get past the
# kill switch. A server that only speaks TCP (HTTPS APIs, browsers, whatweb, WHOIS, MTProto) works; one that needs
# other DNS record types works in part; one that judges a port by whether its connection is accepted (a port scan)
# would only be told lies. Every server of both catalogs is held to this in tests/test_mcp_tor_matrix.py. Keyed by
# the catalog entry's id (a definition's "source"); a catalog entry's own "tor" ({"support": "limited"|"no", "note":
# TEXT}) is taken over this table when it has one. Not listed: works behind Tor (or reaches no network at all).
TOR_LIMITS = {
    "hub:nmap": ("no", "its connect scans would see every port open: tor's TransPort accepts each connection before "
                       "an exit tries the target, so every port state it reported through Tor would be wrong"),
    "hub:nuclei": ("limited", "HTTP templates work; DNS templates of record types other than A, AAAA and PTR get no "
                              "answer (tor's resolver answers only those), and templates of the network protocol see "
                              "every port open (tor's TransPort accepts each connection first)"),
    "hub:dnstwist": ("limited", "only A and AAAA lookups work (tor's resolver answers A, AAAA and PTR only): its MX "
                                "and NS checks get no answer, and a scan of hundreds of permutations through Tor is "
                                "slow"),
    "mcp:osint-mcp": ("limited", "dns_lookup of record types other than A, AAAA and PTR (MX, TXT, NS, SOA, CAA ...), "
                                 "email_security and the DNS parts of recon_domain and compare_domains get no answer: "
                                 "tor's resolver answers A, AAAA and PTR only; RDAP, crt.sh, Wayback, RIPEstat, "
                                 "InternetDB, HTTP headers and TLS work"),
    "mcp:openosint": ("limited", "search_dns gets no answer for MX, NS, TXT, CNAME, SOA and DMARC (tor's resolver "
                                 "answers A, AAAA and PTR only); WHOIS and the web lookups work, though some services "
                                 "refuse Tor exits"),
    "mcp:searxng": ("limited", "SEARXNG_URL must be reachable from a Tor exit: a public instance or an .onion "
                               "address; one in your local network or on this host cannot be reached through Tor"),
}
TOR_SUPPORT = ("yes", "limited", "no")


def tor_support(definition, entry=None):
    """(support, note) of the server DEFINITION (or catalog ENTRY) behind a Tor profile: ("yes", "") when it works
    there; ("limited", NOTE) when some of its tools do not; ("no", WHY) when it cannot work behind Tor at all
    (TOR_LIMITS, or the catalog entry's own "tor")."""
    own = (entry or {}).get("tor") if isinstance(entry, dict) else None
    if isinstance(own, dict) and own.get("support") in TOR_SUPPORT:
        return own["support"], shown_text(str(own.get("note") or ""))[:600]
    source = str((entry or {}).get("id") or (definition or {}).get("source") or "")
    return TOR_LIMITS.get(source, ("yes", ""))


def tor_problem(name, definition, profile_name, entry=None):
    """None, or why the server NAME (DEFINITION) cannot work behind the Tor profile PROFILE_NAME (ValueError's
    text); a server that works in part is said by tor_note."""
    support, why = tor_support(definition, entry)
    if support != "no":
        return None
    return (f"MCP server {name} cannot work behind the Tor profile {profile_name}: {why}. Use it without Tor, or "
            f"behind a VPN profile that is no Tor profile")


def tor_note(name, definition, entry=None):
    """What does not work of the server NAME behind Tor ("" when everything does)."""
    support, note = tor_support(definition, entry)
    return f"MCP server {name} behind Tor: {note}" if support == "limited" and note else ""


def checked_behind_tor(name, definition, vpn, out, entry=None):
    """mcp add --vpn and mcp set --vpn: a server that cannot work behind a Tor profile VPN is refused, one that works
    in part is added with what does not work said (OUT)."""
    if not vpn:
        return
    try:
        kind = launcher().load_vpn_module().load_profile(vpn).get("type")
    except (OSError, ValueError):
        return  # (no such profile: the server's start says so)
    if kind != "tor":
        return
    problem = tor_problem(name, definition, vpn, entry)
    if problem:
        LOG.warning("mcp", f"refused: {problem}")
        raise ValueError(problem)
    note = tor_note(name, definition, entry)
    if note:
        LOG.info("mcp", note)
        out(f"sandbox-ai mcp: {note}")


def server_kind(definition):
    return "helper" if "helper" in definition else "image" if image_kind(definition) \
        else "command"


def server_network(name, definition, vpn=None, vpn_module=None):
    """The network plan of the MCP server NAME (DEFINITION) started behind VPN (the start's VPN, vpn_for_servers, or
    mcp start --vpn; None: only what the definition says): {"server", "kind" (PLAN_KINDS), "reaches" (the network at
    all), "vpn" (the profile it leaves through, or None), "vpn_type", "own" (that VPN is the definition's own),
    "definition" (as started: with the VPN, an image server in its Podman form), "network" (an image server's
    connections: its one podman --network option), "vpn_container" (theirs), "launcher" (what a command server's or
    helper's launcher gets for it), "lent" (VPN is a LentVpn: the start's tunnel, borrowed - an image server's VPN
    container and a command server's or helper's launcher borrow it from "lent_by", the start's run)}. ValueError for
    a server that would reach the network outside that VPN: a VPN for a server without network, a server under
    Bubblewrap only, a profile that is no way out (vpn.egress_problem), a borrowed tunnel of a profile not lent."""
    l = launcher()
    if vpn is not None and isinstance(definition, dict) and definition.get("endpoint"):
        # (mcp start --vpn P of a remote server: "runs under Bubblewrap only ... add its Podman form" - review 0.2.92
        # launcher r2, G3; as mcp set --vpn says it since mcp r1)
        raise ValueError(f"MCP server {name} is reached at its endpoint ({definition['endpoint']}): it runs no "
                         "container here, so --vpn does not apply - start it without --vpn")
    kind = server_kind(definition)
    reaches, own = network_of(definition)
    chosen = vpn if vpn is not None else own
    lent, lent_by = lent_of(vpn)
    if chosen is not None and vpn_module is None:
        vpn_module = l.load_vpn_module()  # (once; VPN_MODULE where the caller has it already)
    if vpn is not None:
        vpn_module.check_name(vpn)
    plan = {"server": name, "kind": kind, "reaches": bool(reaches), "vpn": chosen, "vpn_type": None,
            "own": chosen is not None and chosen == own and vpn in (None, own) and not lent, "definition": definition,
            "network": None, "vpn_container": None, "launcher": [], "lent": lent, "lent_by": lent_by, "egress": None}
    if lent and not reaches:
        raise ValueError(f"MCP server {name} reaches no network: it borrows no tunnel")
    if lent_by is not None:
        vpn_module.check_run(lent_by)
    if kind == "image":
        if definition.get("service_link") and (chosen is not None and reaches or "image" not in definition):
            # (link_problems said it before the start; here for every other way a server comes up)
            raise ValueError(f"MCP server {name} is linked to the service {definition['service_link']['service']} "
                             "of its start (--mcp-service): a link is made for its Podman containers, not under "
                             "Bubblewrap and not behind a VPN, where its connections share one network namespace")
        if chosen is not None:
            if "image" not in definition:
                raise ValueError(f"MCP server {name} runs under Bubblewrap only, where no VPN can be put in front of "
                                 f"it: with the VPN {chosen} it would leave from your own address. Add its Podman form "
                                 "(sandbox-ai mcp add ... --backend podman)")
            # Its Podman form: the VPN is a container's network namespace (a rootfs beside it is not used).
            podman_form = {key: value for key, value in definition.items() if key != "rootfs"}
            plan["definition"] = validated_image({**podman_form, "vpn": chosen}, f"MCP server {name}")
            plan["vpn_container"] = vpn_module.mcp_container(name)
            plan["network"] = f"--network=container:{plan['vpn_container']}"
        else:
            # full: pasta without the host's loopback or forwarded ports, as the agents' own sandboxes.
            plan["network"] = f"--network={l.POD_NETWORK}" if reaches else "--network=none"
        # What it reaches through that network (mcp_egress.py): the internet, not your network - or only its hosts,
        # or your network too where you chose it. Behind a VPN its VPN container loads the rules.
        plan["egress"] = egress_of(name, plan["definition"], None if chosen is not None else l.POD_NETWORK)
    elif vpn is not None:
        # Behind the start's VPN (or mcp start --vpn): a failed check stops the server, whatever its options say;
        # behind the start's tunnel, lent: borrowed from the start's run (a server's options cannot name that).
        plan["launcher"] = ["--vpn", str(vpn), "--vpn-check", "stop",
                            *(["--vpn-lent-by", lent_by] if lent_by is not None else [])]
    if chosen is not None and reaches:
        try:
            profile = vpn_module.load_profile(chosen)
        except (OSError, ValueError) as exc:
            if lent:
                raise ValueError(f"MCP server {name}: the VPN profile {chosen} of the start's tunnel: {exc}") from None
            LOG.debug("mcp", f"{name}: the VPN profile {chosen} is not read here (its own start refuses it)", exc)
            profile = None  # a missing or damaged profile: the VPN's own start refuses it (nothing starts)
        if profile is not None:
            plan["vpn_type"] = profile.get("type")
            problem = vpn_module.egress_problem(profile, name)
            if problem:
                raise ValueError(problem)
            if lent and not vpn_module.lends(profile):
                raise ValueError(f"MCP server {name}: a start does not lend its tunnel of {chosen} "
                                 f"({profile.get('type')}): the server brings up one of its own")
            if plan["vpn_type"] == "tor":
                # A server that cannot work behind Tor is refused, not started broken (TOR_LIMITS); what does not
                # work of one that works in part is said when it starts (begin_running).
                problem = tor_problem(name, definition, chosen)
                if problem:
                    raise ValueError(problem)
                plan["tor_note"] = tor_note(name, definition)
    return plan


def egress_of(name, definition, network=None):
    """The egress of the image server NAME (DEFINITION) for its plan (mcp_egress.egress_config), or None without
    network; NETWORK: its connections' podman network option (without a VPN)."""
    return egress_module().egress_config(definition, state_dir(name) / "egress-hosts", network, server=name,
                                         state=state_dir(name), session=definition.get("session"),
                                         vpn=network is None)


def checked_plan(plan, kind):
    """(definition, network option) of PLAN, a plan of server_network for a server of KIND; ValueError for anything
    else - a definition handed in without its plan, or a plan whose VPN its network option does not carry."""
    if not isinstance(plan, dict) or plan.get("kind") != kind or "definition" not in plan:
        raise ValueError(f"an MCP server's command is built from its network plan (mcp.server_network), "
                         f"not from {type(plan).__name__}")
    if plan.get("lent") and (not plan.get("vpn") or not isinstance(plan.get("lent_by"), str)):
        # Borrowed from a start that does not run (its checks, a stopped start): nothing to borrow from yet.
        raise ValueError(f"MCP server {plan.get('server')} borrows the tunnel of its start's --vpn {plan.get('vpn')}, "
                         "which lends it only while it runs: the server comes up with that start")
    network = plan.get("network")
    if kind == "image":
        behind = f"--network=container:{plan.get('vpn_container')}"
        if plan.get("vpn") and network != behind or not plan.get("vpn") and network not in (
                "--network=none", f"--network={launcher().POD_NETWORK}") \
                or plan["definition"].get("vpn") != plan.get("vpn"):
            raise ValueError(f"MCP server {plan.get('server')}: its network plan does not hold ({network})")
        wanted = egress_of(plan.get("server"), plan["definition"], None if plan.get("vpn") else
                           launcher().POD_NETWORK) if plan.get("reaches") else None
        if plan.get("egress") != wanted:
            # A server with network reaches it through its egress rules or not at all.
            raise ValueError(f"MCP server {plan.get('server')}: its network plan does not hold (its egress)")
    elif plan.get("vpn") and not plan.get("own") and plan.get("launcher") != [
            "--vpn", plan["vpn"], "--vpn-check", "stop", *(["--vpn-lent-by", plan.get("lent_by")] if plan.get("lent")
                                                           else [])]:
        raise ValueError(f"MCP server {plan.get('server')}: its network plan does not hold (behind {plan['vpn']})")
    return plan["definition"], network


def connection_command(plan, engine="podman"):
    """What the bridge runs for each connection of an image server: its podman run line (image_command), behind a
    VPN through vpn.py's guard, which creates the container in the checked VPN container's namespace (by ID) and
    starts it only then (vpn.mcp_guard); with network but no VPN through mcp_egress.py's guard, which creates it,
    loads its egress rules into its namespace and starts it only then."""
    command = image_command(plan, engine)
    link = plan["definition"].get("service_link")
    if link and not plan["vpn"]:
        # Its link to one port of one service of its start, opened by the guard before the server runs (mcp_link.py);
        # without network the guard loads no rules, its namespace stays one without network.
        config = {**(plan.get("egress") or {"kind": "none", "network": "none"}),
                  "link": {"service": link["service"], "port": link["port"], "run": link["run"]}}
        return [sys.executable, "-I", str(HERE / "mcp_egress.py"), "--internal-egress-guard",
                egress_module().encoded(config), "--", *command]
    if not plan["vpn"]:
        if not plan.get("egress"):
            return command  # (no network)
        # The rules in its namespace before it runs (mcp_egress.guard): the internet, not your network.
        return [sys.executable, "-I", str(HERE / "mcp_egress.py"), "--internal-egress-guard",
                egress_module().encoded(plan["egress"]), "--", *command]
    return [sys.executable, "-I", str(HERE / "vpn.py"), "--internal-mcp-guard", plan["vpn_container"], "--", *command]


def verify_network(name, plan, a, podman_url=None, run=None):
    """After the start of the server NAME (and before one running is used again): what PLAN asked for, proven
    with Podman - an image server's VPN container runs with its kill switch (each connection is checked again by
    vpn.mcp_guard), a command server's or helper's pod has its VPN container with the kill switch, and the server's
    container shares its network namespace (vpn.check_pod_vpn). ValueError when not. Nothing to prove without a
    VPN (no network, or the network the plan gives it)."""
    if not plan.get("vpn") or not plan.get("reaches"):
        return
    vpn_module = launcher().load_vpn_module()
    if plan["kind"] == "image":
        vpn_module.check_vpn_container(["podman"], plan.get("vpn_container") or vpn_module.mcp_container(name),
                                       plan["vpn"], run)
        return
    podman = launcher().podman_command(SimpleNamespace(podman_url=podman_url if podman_url is not None
                                                       else getattr(a, "podman_url", None)))
    vpn_module.check_pod_vpn(podman, pod_name(name), plan["vpn"], run)


def verified_or_stopped(name, plan, a, podman_url=None):
    """verify_network for the server NAME that was just started: one that does not have its VPN is stopped, and
    the start is refused."""
    try:
        verify_network(name, plan, a, podman_url)
    except ValueError as exc:
        LOG.warning("mcp", f"{name}: stopped again - it does not run behind the VPN {plan['vpn']}", exc)
        stop_locked(name)
        raise ValueError(f"MCP server {name} was stopped: it does not run behind the VPN {plan['vpn']} as it must "
                         f"({exc})") from None


def vpn_for_servers(a, names, profile_type=None):
    """{name: the VPN to start the server NAME behind for this start, or None (none needed: its own, or no network)}
    for a start A with --vpn: the servers reach the network behind the start's VPN too - a server outside it (its
    own sandbox, its own network) reached the internet from your address while the agent went through the VPN
    (a Tor start's browser server showed your own IP). A server with a VPN of its own keeps it; with a Tor profile
    it must be Tor too. ValueError for a server that would leave outside Tor. PROFILE_TYPE: the start's profile type
    (read when not given).

    A profile that runs in one sandbox at a time (vpn.lends: a WireGuard key, Mullvad's too, a persistent Tailscale
    node) is never brought up twice: a server behind the start's, or whose own definition names that same profile,
    borrows the start's tunnel (a LentVpn, the start's run) - one key, one tunnel, the agent and its servers behind
    it. A server whose own definition names another profile keeps a tunnel of its own of that one."""
    if not getattr(a, "vpn", None):
        return {name: None for name in names}
    servers = {**definitions(getattr(a, "project_document", None)), **(getattr(a, "helper_definitions", None) or {})}
    vpn_module = launcher().load_vpn_module()
    profile = getattr(a, "vpn_profile", None) or vpn_module.load_profile(a.vpn)
    profile_type = profile_type or profile.get("type")
    lent = LentVpn(a.vpn, getattr(a, "run_id", None)) if vpn_module.lends(profile) else None
    found = {}
    for name in names:
        definition = servers.get(name)
        if definition is None:
            found[name] = None  # (unknown: ensure_running says so)
            continue
        reaches, own = network_of(definition)
        if not reaches:
            found[name] = None
        elif own:
            if profile_type == "tor" and own != a.vpn:
                try:
                    own_type = vpn_module.load_profile(own).get("type")
                except (OSError, ValueError):
                    own_type = None
                if own_type != "tor":
                    raise ValueError(f"MCP server {name} reaches the network through the VPN {own}, not through Tor: "
                                     f"with --vpn {a.vpn} (Tor) every connection must go through Tor. Give it a Tor "
                                     f"profile (sandbox-ai mcp add {name} ... --vpn {a.vpn}) or start without it")
            # Its own profile is the start's, which runs once at a time: the start's tunnel, borrowed (not the same
            # key twice); another profile of its own: a tunnel of its own of that one.
            found[name] = lent if lent is not None and own == a.vpn else None
            conflict = vpn_conflicts(name, definition, a.vpn, False, lent=True) if found[name] else None
            if conflict:
                raise ValueError(conflict)
        else:
            if "rootfs" in definition and "image" not in definition:
                raise ValueError(f"MCP server {name} reaches the network and runs under Bubblewrap only, where no VPN "
                                 f"can be put in front of it: with --vpn {a.vpn} it would leave from your own address. "
                                 "Add its Podman form, or start without it")
            conflict = vpn_conflicts(name, definition, a.vpn, profile_type == "tor", lent=lent is not None)
            if conflict:
                raise ValueError(conflict)
            found[name] = lent if lent is not None else a.vpn
        if lent_of(found[name])[0] and server_kind(definition) == "image" and getattr(a, "podman_url", None) and \
                not launcher().on_machine(a):  # (on macOS a catalog server is refused anyway: start_problems)
            # (its bridge and VPN container run with this host's Podman; the start's tunnel is lent on the other)
            raise ValueError(f"MCP server {name} is a catalog server, whose containers run with this host's Podman, "
                             f"and the start's tunnel of {a.vpn} is lent on the engine of --podman-url: it cannot "
                             f"borrow it. Give it another profile (sandbox-ai mcp set {name} --vpn OTHER) or start "
                             "without --podman-url")
        if reaches:
            # What its start would refuse (a profile that is no way out, a VPN its form cannot take): refused now,
            # before the agent's start has begun.
            server_network(name, definition, found[name], vpn_module)
    return found


def held_elsewhere(name, plan, vpn_module=None):
    """Why the server NAME cannot bring up the tunnel of its own its PLAN asks for (server_network), or None: its
    profile runs in one sandbox at a time (vpn.sharing "once") and another sandbox holds it now (the lock its own VPN
    container would take: refused there too, but late, inside the server's start). A start's own servers borrow its
    tunnel instead (vpn_for_servers); this names the holder and that way."""
    if not plan.get("vpn") or not plan.get("reaches") or plan.get("lent"):
        return None
    vpn_module = vpn_module or launcher().load_vpn_module()
    try:
        profile = {"name": str(plan["vpn"]), **vpn_module.load_profile(plan["vpn"])}
        if vpn_module.sharing(profile) != "once":
            return None
        holder = vpn_module.profile_holder(profile)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None  # (its own start says why: its VPN container takes the profile's lock, or is refused)
    if holder is None:
        return None
    why, fix = vpn_module.sharing_text(profile)
    return (f"MCP server {name} would bring up a tunnel of its own of the VPN profile {plan['vpn']}, which is in use "
            f"by {holder}: {why}. A start's own MCP servers share its tunnel instead - start it with that start "
            f"(sandbox-ai mcp start {server_of(name)} --for START, or sandbox-ai mcp attach {server_of(name)} START "
            f"--live), or give it another profile (sandbox-ai mcp start {server_of(name)} --vpn OTHER; {fix})")


def server_vpn(a, name, explicit=None):
    """The VPN to start the server NAME behind for the start A (vpn_for_servers), with EXPLICIT (mcp start --vpn)
    in its place where given: with a Tor start that one must be a Tor profile too; the start's own profile where
    it lends its tunnel is that tunnel, borrowed (vpn_for_servers). ValueError where the server would leave outside
    the start's VPN."""
    behind = vpn_for_servers(a, [name]).get(name)
    if explicit is None or explicit == behind:
        return behind
    if getattr(a, "vpn", None) and explicit == a.vpn:
        vpn_module = launcher().load_vpn_module()
        profile = getattr(a, "vpn_profile", None) or vpn_module.load_profile(a.vpn)
        if vpn_module.lends(profile):
            return LentVpn(a.vpn, getattr(a, "run_id", None))
    if getattr(a, "vpn", None):
        vpn_module = launcher().load_vpn_module()
        kinds = {}
        for profile in (a.vpn, explicit):
            try:
                kinds[profile] = vpn_module.load_profile(profile).get("type")
            except (OSError, ValueError):
                kinds[profile] = None
        if kinds[a.vpn] == "tor" and kinds[explicit] != "tor":
            raise ValueError(f"--vpn {explicit} is not a Tor profile, and the start goes through Tor (--vpn {a.vpn}): "
                             f"MCP server {name} would leave outside Tor. Leave --vpn out, or name a Tor profile")
    return explicit


def check_running_vpn(name, vpn):
    """A server NAME (an instance: instance_of) that runs already, but not behind VPN (the one the start puts it
    behind, or the one of its own definition: ensure_running hands that in too), is refused: it would serve the start
    from outside that VPN. Nothing to check for VPN None or a server that does not run. An instance that borrows a
    start's tunnel (its state's "lent_by") serves that start alone: never one behind another tunnel (another run's,
    or one of its own) - and for a VPN borrowed (LentVpn) only that run's instance counts (the start gets its own)."""
    lent, run = lent_of(vpn)
    if vpn is not None and status(name) == "running" and load_state(name).get("lent_by") not in (None, run):
        raise stop_first(f"MCP server {name} is running behind the tunnel of the run {load_state(name)['lent_by']}, "
                         f"lent to it, which is not this one's way out; stop it first: sandbox-ai mcp stop {name}",
                         name)
    if lent and load_state(name).get("lent_by") is None:
        return  # (not the start's own instance: that one is NAME.HASH of its run - ensure_running)
    if vpn is not None and status(name) == "running" and load_state(name).get("vpn") != vpn:
        raise stop_first(f"MCP server {name} is running without the VPN {vpn}"
                         + (f" (it runs behind {load_state(name)['vpn']})" if load_state(name).get("vpn") else "")
                         + f"; stop it first: sandbox-ai mcp stop {name}", name)


def vpn_starts_reaching(instance, runs=None):
    """[(run name, VPN profile, VPN type)] of the running agent starts with a VPN that reach the MCP server instance
    INSTANCE (run.json: mcp_servers, mcp_instances; a live attach records itself there too). RUNS: net.running()."""
    runs = net_module().running() if runs is None else runs
    found = []
    for run, record in runs.items():
        if not isinstance(record, dict) or record.get("kind") != "agent" or not record.get("vpn_profile"):
            continue
        instances_ = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        reached = {instances_.get(name, name) for name in record.get("mcp_servers") or [] if isinstance(name, str)}
        if instance in reached:
            found.append((str(record.get("name") or run), str(record["vpn_profile"]),
                          record.get("vpn_type") or None))
    return found


def check_vpn_starts(instance, plan, runs=None):
    """Before the server INSTANCE is started (anew: it did not run, or it lost its socket or its VPN): a running start
    behind a VPN that reaches it would reach the new one too - on macOS its socket is in the same Podman volume, and
    the next connection of that start goes to whatever serves there - so it must come up behind a VPN as well, behind
    Tor for a Tor start. A start without one (or mcp start without --vpn) that finds such a server gone is refused:
    it would bring it back outside the running start's VPN, from your own address."""
    if not plan.get("reaches"):
        return
    for run, profile, kind in vpn_starts_reaching(instance, runs):
        if plan.get("vpn") is None or kind == "tor" and plan.get("vpn_type") != "tor":
            server = server_of(instance)
            through = f"through {plan['vpn']} ({plan.get('vpn_type') or 'its type unknown'})" if plan.get("vpn") \
                else "without a VPN"
            error = ValueError(
                f"MCP server {instance} serves the running start {shown_text(run)} behind "
                f"{'Tor' if kind == 'tor' else 'the VPN'} {profile}, and would come up {through} now: that start "
                f"would reach it there. Start it behind {profile} (sandbox-ai mcp start {server} --vpn {profile}), "
                f"or end {shown_text(run)} first (sandbox-ai stop {shown_text(run)})")
            try:  # (that start offered - the terminal, the app and the web ask and do it: dead-end round R01)
                error.fixes = [launcher().FIXES.fix(
                    "mcp", server, f"the MCP server {instance} is not running behind {profile}",
                    f"start it behind {profile}, as {shown_text(run)} reaches it",
                    [["sandbox-ai", "mcp", "start", server, "--vpn", profile]], duration="seconds",
                    choice=f"mcp-vpn-start:{instance}", ident=f"mcp-start-vpn:{instance}")]
            except Exception as exc:  # noqa: BLE001 - only for the offer: the refusal stands as it is without it
                LOG.debug("mcp", f"the start of {instance} behind {profile} was not offered", exc)
            raise error


def start_servers(a):
    """{name: definition} of every server the start A can name (definitions(), its project's, its helpers')."""
    return {**definitions(getattr(a, "project_document", None)), **(getattr(a, "helper_definitions", None) or {})}


# --- the DNS blocklists of a start reach its servers (sandbox-ai dns-lists; 0.2.54) --------------------------------

def start_gave_dns_setting(a):
    """The start A gave a DNS blocklist setting: --dns-lists, --no-dns-lists or your defaults' dns_lists."""
    return not (getattr(a, "dns_lists", None) is None and not getattr(a, "no_dns_lists", False)
                and getattr(a, "dns_lists_default", None) is None)


def start_dns_allow_words(a):
    """--dns-lists-allow NAME for each exception of the start A (`dns-lists allow`: everywhere and for its project):
    those are keyed on the start's workspace, which a server's sandbox (a workspace of its own) never matches (review
    2026-12-02 r4-5). [] where the start has none or its lists were not read."""
    try:
        names = launcher().dns_lists_plan(a).get("exceptions") or []
    except Exception as exc:  # noqa: BLE001 - the lists are not read: the server's own plan holds (the start says it)
        LOG.debug("mcp", "the DNS exceptions of the start were not read for its MCP servers", exc)
        return []
    return [word for name in names for word in ("--dns-lists-allow", str(name))]


def start_dns_words(a):
    """The options that give the servers of the start A the DNS blocklists the start enforces: --dns-lists ID for each
    list, or --no-dns-lists where it enforces none - [] where the start gave no setting (--dns-lists, --no-dns-lists,
    your defaults' dns_lists) or enforces the very lists you ticked: a server's own sandbox enforces those anyway.
    One setting for the whole start."""
    if not start_gave_dns_setting(a):
        return []
    try:
        plan = launcher().dns_lists_plan(a)
    except Exception as exc:  # noqa: BLE001 - the lists are not read: the server's own default holds (the start says it)
        LOG.debug("mcp", "the DNS blocklists of the start were not read for its MCP servers", exc)
        return []
    ids = [str(ident) for ident in plan.get("ids") or []]
    if sorted(ids) == sorted(plan.get("ticked") or []):
        return []
    return [word for ident in ids for word in ("--dns-lists", ident)] or ["--no-dns-lists"]


def without_dns_options(options, setting=True):
    """OPTIONS (a server's own, as written) without its DNS blocklist options (--dns-lists ID, --no-dns-lists, their
    short forms, and --dns-lists-allow NAME, which only the start hands on): where the start gives its setting, the
    server's own gives way. SETTING False: only --dns-lists-allow goes (a server's own exceptions are never taken)."""
    canonical, kept, skip = launcher().canonical_options([str(word) for word in options]), [], False
    for word in canonical:
        if skip:
            skip = False
        elif word == "--dns-lists-allow" or (setting and word == "--dns-lists"):
            skip = True
        elif word.startswith("--dns-lists-allow=") or (setting and (word.startswith("--dns-lists=")
                                                                    or word == "--no-dns-lists")):
            continue
        else:
            kept.append(word)
    return kept


def with_start_dns(a, definition):
    """The command server DEFINITION as the start A runs it: its options with the start's DNS blocklist setting
    (start_dns_words; the server's own gives way). Another setting is another definition - an instance of its own
    (start_instance) - never the one that runs for starts with another. An image server, a helper (helper_command takes
    the setting itself) and a team's board are left as they are."""
    if "command" not in definition or "helper" in definition or image_kind(definition):
        return definition
    words, allow = start_dns_words(a), start_dns_allow_words(a)
    own = definition.get("options") or []
    if not start_gave_dns_setting(a) and not allow and not any(
            str(word).startswith("--dns-lists-allow") for word in own):
        return definition
    # Where the start gave a setting, the server's own DNS options give way whatever it is - also when it is the lists
    # you ticked, which the server enforces by default (review 2026-12-02 r4-5); the exceptions only the start hands on.
    kept = without_dns_options(own, setting=start_gave_dns_setting(a))
    return {**definition, "options": [*kept, *words, *allow]}


def dns_lists_image_note(name, a):
    """What a start says of the image server NAME where DNS blocklists are enforced, else None: a catalog image has
    no DNS stub or proxy of its own - its namespace holds an nftables table and the hosts pinned for it - so the
    lists do not see its lookups."""
    try:
        plan = launcher().dns_lists_plan(a)
    except Exception as exc:  # noqa: BLE001 - nothing known of the lists: nothing said
        LOG.debug("mcp", "the DNS blocklists of the start were not read for an image server", exc)
        return None
    if not plan.get("settings"):
        return None
    return (f"MCP server {name} is a container image: it is not checked against the DNS blocklists of this start (it "
            "has no DNS stub or proxy of its own; its network is an nftables table with the hosts pinned for it). "
            "A server defined with a command is checked.")


def with_start_session(a, definition):
    """The image server DEFINITION with network "full" as the start A runs it: its "session" (the start whose agent it
    serves), so that its network is what that session may reach and a question for the rest (mcp_session_egress.py).
    Another session is another definition - an instance of its own (start_instance) - whose decisions are its own.
    A server started on its own (no start), and every other network, is left as it is."""
    if network_value(definition.get("network")) != "full" or not image_kind(definition):
        return definition
    kind, key = exchange_key(a)
    if kind is None:
        return definition
    return {**definition, "session": {"key": key, "kind": kind}}


def start_definition(name, a, servers=None):
    """(instance, definition, digest) of server NAME as the start A runs it: instance_for its --mcp-limits,
    --mcp-mount and --mcp-env (NAME, or NAME.HASH), the definition with them, and the digest of what decides what it
    can reach (definition_digest of it with the gateway's rules of A's rulesets, A's backend). ValueError: NAME is not
    defined, or what the start asks for it is not valid."""
    servers = start_servers(a) if servers is None else servers
    if name not in servers:
        raise ValueError(f"Unknown MCP server: {name}; defined: {', '.join(sorted(servers))}; add it with sandbox-ai "
                         "mcp add NAME (sandbox-ai mcp catalog lists the catalogs' servers)")
    limits, mounts = start_change(a, name)
    mounts = start_folders(a, name, servers[name], mounts)
    instance, definition = instance_for(name, servers[name], limits, mounts, start_env(a).get(name))
    definition = with_start_dns(a, definition)  # (the start's DNS blocklists: another setting, another definition)
    definition, link, _note = linked(name, a, definition)
    definition = with_start_session(a, definition)
    gateway = launcher().mcp_gateway(a, name, None, definition=definition)  # (only its rules count for the digest)
    digest = definition_digest({**definition, "gateway": gateway["rules"]} if gateway else definition,
                               a.backend, a.podman_url)
    if link is not None:  # (the run's own: its service is that run's)
        instance = linked_instance(name, digest, link["run"])
    return instance, definition, digest


def separable(name, definition):
    """Whether server NAME (DEFINITION) may run in an instance of a start's own: not a helper (one per start, by its
    own name) and not a team's board (one board the team's members share)."""
    return "helper" not in definition and not name.startswith("team-")


def own_instance(name, digest):
    """NAME.HASH of the instance of server NAME for a start whose definition (its DIGEST, start_definition) differs
    from the one NAME runs with."""
    import hashlib
    return f"{name}.{hashlib.sha256(str(digest).encode()).hexdigest()[:8]}"


def start_instance(name, a, servers=None, lent_by=None, stop=False):
    """(instance, definition, digest, note) of server NAME for the start A (start_definition), where an instance of
    the same name runs with another definition or other rules already (another project's server of this name, a
    definition changed by mcp set, another ruleset): an instance of its own for this start, NAME.HASH of what it runs
    - the one running serves its starts on, unchanged, and nothing of it reaches this start. NOTE says so (None: the
    instance is the start's as it is). ValueError for a helper or a team's board (one of each runs) and for an unknown
    server. LENT_BY (the run whose tunnel it borrows, vpn_for_servers): always an instance of that run's own,
    NAME.HASH of the run too - it serves that run alone and goes with it (stop_lent), and no other start, another
    tunnel behind it, ever reaches it (a helper is its start's own already, by its name). STOP: a helper or a team's
    board that no running start reaches is stopped here (ensure_running, begin_running: the start itself); without it
    this only looks and says in NOTE what the start would do (start_problems: the dry run, --fix-plan, the checks of a
    restart or of a swap - review 2026-12-02 r3-4: commit 19fb9514 stopped it in those too)."""
    instance, definition, digest = start_definition(name, a, servers)
    if definition.get("service_link"):
        # Linked to a service of this run: an instance of that run alone, whatever else runs (linked_instance).
        if lent_by is not None:
            raise ValueError(f"MCP server {name} is linked to a service (--mcp-service) and would borrow the start's "
                             "tunnel: a link is not made behind a VPN")
        if status(instance) == "running" and load_state(instance).get("definition") != digest:
            raise stop_first(f"MCP server {instance} is running with a different definition or other rules; stop it "
                             f"first: sandbox-ai mcp stop {instance}", instance)
        return instance, definition, digest, None
    if lent_by is not None:
        launcher().load_vpn_module().check_run(lent_by)
        if "helper" in definition:
            return instance, definition, digest, None
        if not separable(name, definition):
            raise ValueError(f"MCP server {name} is a team's board, which reaches no network: it borrows no tunnel")
        return own_instance(name, f"{digest}|lent-by:{lent_by}"), definition, digest, None
    if status(instance) != "running" or load_state(instance).get("definition") == digest:
        return instance, definition, digest, None
    if not separable(name, definition):
        # One of it runs (a helper, a team's board). Left running by a start that ended (user report 2026-12-01: a
        # session's own board after its run had ended), no running start reaches it: stopped, and started anew for
        # this start. A running start that uses it keeps it: refused, naming that start and both ways out.
        users = board_users(name, instance, a)
        what = "a helper" if "helper" in definition else "a team's board"
        if not users and not stop:
            return instance, definition, digest, (
                f"MCP server {instance} runs with another definition or other rules and no running start reaches it "
                f"any more (left by a start that ended): it would be stopped and started anew as this start has it")
        if not users:
            with server_lock(instance):
                users = board_users(name, instance, a)  # (a start may have come to use it meanwhile)
                if not users:
                    stop_locked(instance, quiet=True)
            if not users:
                LOG.info("mcp", f"{instance}: stopped - it ran with another definition and no running start reached it")
                return instance, definition, digest, (
                    f"MCP server {instance} ran with another definition or other rules and no running start reaches it "
                    f"any more (left by a start that ended): it was stopped and starts again as this start has it")
        printable = shown_text
        shown = ", ".join(printable(user) for user in users)
        # (the board's stop offered as the fix - the start, the app and the web ask and do it: dead-end round R01)
        raise stop_first(f"MCP server {instance} is running with a different definition or other rules, and {what} "
                         f"runs once: {shown} use{'s' if len(users) == 1 else ''} it now. Stop "
                         + ("that start" if len(users) == 1 else "those starts") + " first ("
                         + "; ".join(f"sandbox-ai stop {printable(user)}" for user in users)
                         + f"), then start again - or stop the board for all of them: sandbox-ai mcp stop {instance}",
                         instance)
    own = own_instance(name, digest)
    if status(own) == "running" and load_state(own).get("definition") != digest:
        raise stop_first(f"MCP server {own} is running with a different definition or other rules; stop it first: "
                         f"sandbox-ai mcp stop {own}", own)
    return own, definition, digest, (
        f"MCP server {instance} runs with another definition or other rules (another project's server of that name, a "
        f"definition changed since it started, or other MCP rules): this start gets an instance of its own, {own}; "
        f"the running one serves its starts on (sandbox-ai mcp stop {instance} ends it)")


def board_users(name, instance, a):
    """The names of the running (or orphaned: serving_runs) starts that reach INSTANCE of the server NAME - not the run
    of the start A itself that is started again over it (a restart stops that one first: it is no reason to refuse)."""
    own = getattr(a, "start_key", None) or getattr(a, "start_id", None)
    users = []
    for run, record in sorted(serving_runs(name).items()):
        chosen = record.get("mcp_instances") if isinstance(record.get("mcp_instances"), dict) else {}
        if chosen.get(name, name) != instance:
            continue
        if isinstance(own, str) and own and record.get("start") == own:
            continue
        users.append(str(record.get("name") or record.get("run") or run))
    return users


def image_present(image, run=subprocess.run):
    """Whether Podman of this host has IMAGE (`podman image exists`: a server's containers run it with --pull=never);
    None when that cannot be said (no Podman, no answer; SANDBOX_AI_MCP_NO_IMAGE_CHECK=1: not asked - the tests' made-up
    images)."""
    if os.environ.get("SANDBOX_AI_MCP_NO_IMAGE_CHECK") == "1" or not shutil.which("podman"):
        return None
    try:
        return LOG.run("mcp", f"is the server image {image} there", ["podman", "image", "exists", image], runner=run,
                       ok=(0, 1), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=30, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None  # (its line in launcher.log says why)


IMAGE_FRESH = 60.0  # seconds: an answer "it is there" of a start's own check is used again by that start's servers


def image_there_before(a, clock=time.monotonic):
    """present(image) for ensure_running_locked of the start A: True for an image the start's own check (start_problems,
    through the start's present function) found there within IMAGE_FRESH seconds - a start with three image servers
    asked Podman for each image a second time, one server after another, milliseconds after it had been asked at
    once - else image_present asks (an image that was not there, or was not asked, a server started on its own: mcp
    start, mcp attach, mcp check)."""
    known = getattr(a, "mcp_images_there", None)

    def present(image):
        found = known.get(image) if isinstance(known, dict) else None
        if found is not None and 0 <= clock() - found <= IMAGE_FRESH:
            return True
        return image_present(image)
    return present


def gone_image_fix(name, image, signed=False, project=False, built=False, mode=None):
    """The fix (fixes.py) for the image IMAGE of the MCP server NAME that Podman no longer has. One pinned by its
    digest is pulled again by that digest: SIGNED (added from a catalog whose signature verified, in your mcp.json) -
    the very image that was added, its signature checked then, offered in every mode; otherwise (added unsigned, or
    PROJECT: a project file names the server, whatever it says of a signature) UNSIGNED - offered, but in the modes
    high and paranoid only shown with its command (fixes.STRICT: never pulled by an offer or --fix there). One BUILT
    here, or named by a tag, is shown with how it is added again."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_fixes_for_mcp", HERE / "fixes.py")
    fixes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixes)
    missing = f"the image of the MCP server {name} ({image}) is not in Podman's store"
    if re.search(r"@sha256:[0-9a-f]{64}$", str(image)) and not built:
        # (sandbox-ai's own command, which the app and the web interface run on the host as a button - `podman pull`
        # was only shown there: pull_again)
        pull = [["sandbox-ai", "mcp", "pull", str(name), "--image", str(image)]]
        if signed and not project:
            return fixes.fix("mcp-image", name, missing, "pull it again by its digest (the very image that was added "
                             "from a signed catalog; its signature was checked then)", pull, duration="a download")
        whose = "a project file names it" if project else "the image that was added unsigned"
        manual = (f"not offered in the security mode {mode}: nobody vouched for this image ({whose}); pull it "
                  f"yourself if you mean it, or start in the mode {fixes.LAXER}" if mode in fixes.STRICT else "")
        return fixes.fix("mcp-image", name, missing, f"pull it again by its digest ({whose}: nobody vouched for it)",
                         pull, duration="a download", unsigned=True, manual=manual)
    return fixes.fix("mcp-image", name, missing, "add it again",
                     [["sandbox-ai", "mcp", "remove", name], ["sandbox-ai", "mcp", "add", name]],
                     manual="it was built here or named by a tag: which image it is again is yours to say (sandbox-ai "
                            "mcp add NAME --build builds one its catalog has no signed image of)")


def pull_again(name, image=None, out=print, present=None):
    """`sandbox-ai mcp pull NAME [--image REF@sha256:DIGEST]`: the image of the MCP server NAME pulled again by its
    digest, once Podman lost it (gone_image_fix: what a start lacks) - IMAGE that one (the start's own, a project
    file's server), else NAME's of your mcp.json. Nothing for one there already. ValueError: no such server, or an
    image not pinned by its digest (a tag or one built here: added again, never pulled by this);
    CalledProcessError when the pull fails."""
    if image is None:
        definition = definitions().get(name)
        if not isinstance(definition, dict):
            raise ValueError(f"Unknown MCP server: {name} (sandbox-ai mcp list)")
        image = definition.get("image")
        if is_endpoint(definition) or not image_kind(definition):
            # (review 0.2.92 mcp r1: a remote, endpoint or command server was told to be removed and added again,
            # which a remote server of your URL cannot be - it has no image to pull)
            out(f"sandbox-ai mcp: {name} has no image to pull (" + (
                f"reached at its endpoint {definition.get('endpoint')}" if is_endpoint(definition)
                else "a command server: no image of its own") + ")")
            return 0
    if not re.fullmatch(r"[^\s@]{1,400}@sha256:[0-9a-f]{64}", str(image or "")):
        raise ValueError(f"MCP server {name}: its image {image or '(none)'} is not pinned by its digest - it is never "
                         f"pulled by this; add it again (sandbox-ai mcp remove {name} && sandbox-ai mcp add {name})")
    if (present or image_present)(image) is True:
        out(f"sandbox-ai mcp: the image of {name} is there already ({image})")
        return 0
    pull_image(image, name, out=out)
    out(f"sandbox-ai mcp: the image of {name} was pulled again by its digest ({image})")
    return 0


def server_engine(definition, a):
    """"bwrap" or "podman": how a start A runs the image server DEFINITION - Bubblewrap when its backend is bwrap and
    the rootfs is there, or when there is only the rootfs."""
    return "bwrap" if "rootfs" in definition and (getattr(a, "backend", None) == "bwrap" or "image" not in definition) \
        else "podman"


def runnable_problems(name, definition, a, given=None, present=None):
    """([problem], [fix]) of what would end every connection of the image server NAME (DEFINITION, as the start A runs
    it; GIVEN: its definition as defined, for whose word its image is) before it could answer: its image not in
    Podman's store (its containers run with --pull=never; the fix pulls it again by its digest, gone_image_fix), no
    init for its containers (Podman's --init without the host's catatonit, an image without an init of its own:
    image_init), its rootfs gone. The checks of a start (start_problems) and of every other way a server is started
    or reused (ensure_running: mcp start, mcp start --for, mcp attach --live, mcp check) - one that skipped them let
    each connection end with "ended before it answered"."""
    present = present or image_present
    given = definition if given is None else given
    problems, fixes = [], []
    if (not image_kind(definition)) or is_endpoint(definition):
        # (a server reached at its endpoint - Burp in host mode - runs no container: nothing of this applies)
        return problems, fixes
    if server_engine(definition, a) == "podman":
        there = present(definition["image"])
        if there is False:
            problems.append(f"MCP server {name}: its image {definition['image']} is not there (its containers are not "
                            f"pulled at a start): podman pull {definition['image']}, or add it again (sandbox-ai mcp "
                            "add)")
            # Signed only as your mcp.json has it from a verified catalog: a project file's server of the name (it
            # wins over yours) is someone else's word, whatever "signed_by" it claims.
            project = getattr(a, "project_document", None)
            named = name in ((project.get("mcp_servers") or {}) if isinstance(project, dict) else {})
            fixes.append(ssh_keys_module().image_fix(name) if definition.get("ssh_key") else
                         gone_image_fix(name, definition["image"], signed=origin(name, given)["signed"] is True,
                                        project=named, built="built" in given, mode=getattr(a, "mode", None)))
            if definition.get("ssh_key"):
                problems[-1] = (f"MCP server {name}: the image of the SSH key's server is not built yet: sandbox-ai build "
                                "ssh (Debian's OpenSSH client and Python, nothing else)")
        else:
            try:  # (Podman's --init needs the host's catatonit: said here, before anything is started)
                image_init(name, definition)
            except ValueError as exc:
                problems.append(str(exc))
    elif not Path(str(definition["rootfs"].get("path", ""))).is_dir():
        problems.append(f"MCP server {name}: its rootfs is gone ({definition['rootfs'].get('path')}); add it again: "
                        "sandbox-ai mcp add ... --backend bwrap")
    return problems, fixes


def offered_secret_value(secret_value, what):
    """SECRET_VALUE as a function of a secret's name - and where there is none, that secret asked for once on a
    terminal and kept right there (fixes.secret_offered: its value typed, never shown), then read again; WHAT: who
    wants it, in words (dead-end r9 s5a: its `sandbox-ai secrets set NAME` was a line to type, then the command
    again)."""
    def value(name):
        found = secret_value(name)
        if found is None and launcher().FIXES.secret_offered(name, what):
            found = secret_value(name)
        return found
    return value


def stop_first(text, instance):
    """The refusal TEXT of a start whose MCP server INSTANCE runs already, but not as this start needs it (another
    definition, other rules, another VPN): with the fix that stops it (fixes.py) - a choice, never taken by --fix,
    the starts that use it lose it - so that the start, the app and the web offer it instead of only naming
    `sandbox-ai mcp stop` (dead-end audit r2, C21)."""
    error = ValueError(text)
    try:
        error.fixes = [launcher().FIXES.fix(
            "mcp", instance, f"the MCP server {instance} runs, but not as this start needs it",
            "stop it; this start then starts it as it needs it", [["sandbox-ai", "mcp", "stop", instance]],
            duration="seconds", security="the starts that use it now lose it",
            choice=f"mcp-running:{instance}", ident=f"mcp-stop:{instance}")]
    except Exception as exc:  # noqa: BLE001 - only for the offer: the refusal stands as it is without it
        LOG.debug("mcp", f"the stop of {instance} was not offered", exc)
    return error


def refused_with(problems, fixes, about):
    """The ValueError a start that is refused for PROBLEMS raises, with FIXES (fixes.py) for what offers them
    (attach_offered, the app's Preparing tab)."""
    error = ValueError(problems_text(problems, about))
    if fixes:
        error.fixes = list(fixes)
    return error


def readonly_project_notes(a, name, definition):
    """[note] where the start A mounts its project read-only (--workspace-ro, -W) and the server NAME (DEFINITION, as
    the start runs it) mounts that project writable (:rw): said, never capped or refused - the human said :rw, and
    the agent can write the project through that server. [] otherwise."""
    if not getattr(a, "workspace_ro", False):
        return []
    roots = []
    for workspace in getattr(a, "workspaces", None) or []:
        with contextlib.suppress(OSError, RuntimeError, TypeError):
            roots.append(Path(os.path.expanduser(workspace)).resolve())
    for mount in definition.get("mounts", []) if isinstance(definition.get("mounts"), list) else []:
        if not isinstance(mount, dict) or mount.get("mode") != "rw" or mount.get("host") in FOLDER_MARKERS:
            continue
        with contextlib.suppress(OSError, RuntimeError, TypeError):
            host = Path(str(mount.get("host"))).resolve()
            if any(host == root or host.is_relative_to(root) for root in roots):
                return [f"note: the agent's project is read-only (-W) but MCP server {server_of(name)} mounts it "
                        f"writable (:rw): the agent can write the project through that server"]
    return []


def start_problems(a, names, servers=None, present=None, fixes=None):
    """([problem], {name: instance}, [note]) of the --mcp servers NAMES of the start A, each checked before anything
    is made or started, every problem with its fix and all of them at once (a start used to fail on the first one,
    late, after its workspace and session were made - and again on the next): what the start asks for them
    (--mcp-limits, --mcp-mount, --mcp-env), their folders (there, or creatable when writable) and the administrator's
    policy, their variables and secrets (run_variables), their image (there: Podman runs it with --pull=never;
    PRESENT(image) -> True, False or None, default image_present) or rootfs, their VPN (their own profile there, the
    start's VPN in front: vpn_for_servers), macOS (no image server yet), and an instance of the same name running with
    another definition (start_instance: an instance of the start's own, said in a note; a helper's or a team's board
    is a problem). The instances: those that are not NAME. Names not in SERVERS are left to the caller (unknown)."""
    with contextlib.suppress(OSError, ValueError):
        settle_exchange()  # (the first start after the update: /work of the old default is the exchange folder)
    servers = start_servers(a) if servers is None else servers
    present = present or image_present
    problems, found, notes = [], {}, []
    notes += exchange_migration_notes(names)
    with contextlib.suppress(ValueError):
        notes += wildcard_notes(a, servers)
    wanted = {}
    for key, parse in (("limits", start_limits), ("mounts", lambda a: start_mounts(a, servers)), ("env", start_env)):
        try:
            wanted[key] = parse(a)
        except ValueError as exc:
            problems.append(str(exc))
            wanted[key] = {}
    l = launcher()
    vpn_module = None
    try:
        links = start_links(a)
    except ValueError:
        links = {}  # (link_problems says what is wrong with it)
    for name in dict.fromkeys(names):
        if name not in servers:
            continue
        own_problems = []
        try:
            _instance, definition = instance_for(name, servers[name], wanted["limits"].get(name),
                                                 start_folders(a, name, servers[name], wanted["mounts"].get(name)),
                                                 wanted["env"].get(name))
            if wanted["mounts"].get(name):
                check_start_mounts(a, {name: servers[name]})
        except ValueError as exc:
            problems.append(str(exc))
            if fixes is not None:  # (a read-only folder that is not there: made, empty, as the sandbox's --mount's is)
                fixes.extend(getattr(exc, "fixes", None) or [])
            continue
        if image_kind(definition):
            if l.on_machine(a):  # (podman machine's VM is its Linux host: what does not run there yet is said)
                reaches = network_value(definition.get("network", "none")) != "none"
                unsupported = machine_module().unsupported(
                    name, definition, vpn=getattr(a, "vpn", None) if reaches else None,
                    local_arch=machine_module().image_arch(definition["image"]) if "image" in definition and
                    machine_module().emulation_problem(name, definition) else None)
                if unsupported:
                    own_problems.append(unsupported)
                    if fixes is not None:  # (its own VPN taken away: offered - dead-end round R01)
                        fixes.extend(machine_module().unsupported_fixes(
                            name, definition, getattr(a, "vpn", None) if reaches else None, l.FIXES.fix))
            for mount in definition.get("mounts", []):
                with contextlib.suppress(KeyError):
                    if is_workspace_folder(name, mount["target"], mount["host"]) or is_session_folder(mount["host"]):
                        continue  # (a folder of that workspace's own, or the session's: made before its instance starts)
                    try:
                        mount_host(f"{mount['target']}={mount['host']}:{mount.get('mode', 'ro')}", mount["host"],
                                   mount.get("mode", "ro"))
                    except ValueError as exc:
                        own_problems.append(f"MCP server {name}: {exc} (sandbox-ai mcp set {name} --mount ...)")
                        if fixes is not None:  # (user 2026-12-14: offered made, empty, as a start's --mcp-mount's is
                            fixes.extend(getattr(exc, "fixes", None) or [])  # - not only said)
            if not own_problems:  # (the folders there: the host-path policy its start holds them to, read-only too;
                try:                # a risk you chose is said here, before anything is made - as a note too, which the
                    # start's log, the app and the web show (a warning of the launcher's log alone was seen by nobody)
                    check_image_mounts(name, definition, remember=False,
                                       warn=lambda text: notes.append(f"warning: {text}"))
                except ValueError as exc:
                    own_problems.append(str(exc))
            try:
                check_image_policy(name, definition)
            except ValueError as exc:
                own_problems.append(str(exc))
            own_problems += run_variables(name, definition, notes=notes)[1]
            if is_remote(definition):  # (hosted on the internet: its login, offered right there - in a browser)
                problem = remote_module().start_problem(name, definition)
                if problem:
                    own_problems.append(problem)
                    if fixes is not None and "secrets unlock" not in problem:
                        fixes.append(remote_module().login_fix(name, l.FIXES, definition))
                    elif fixes is not None and all(item.get("id") != "secrets:unlock" for item in fixes):
                        # (its login kept in locked secrets: unlocked right there, the password asked in this
                        # terminal - dead-end round R20: "sandbox-ai secrets unlock" to type)
                        fixes.append(l.FIXES.unlock_fix())
            elif is_endpoint(definition) and not endpoint_listening(definition["endpoint"],
                                                                    lan=endpoints_module().is_lan(definition)):
                # Reached at its endpoint from this host (Burp in host mode, x64dbg in your VM): no image runs. It may
                # come up later - a note, not a problem: the relay connects when the agent does.
                notes.append(f"MCP server {name}: nothing answers on {definition['endpoint']} yet - " + (
                    f"start x64dbg with its MCP plugin in your VM (sandbox-ai mcp endpoint {name} check)"
                    if "endpoint_entry" in definition else
                    "start your Burp with the MCP extension enabled (sandbox-ai mcp burp check)"))
            if definition.get("endpoint_token") and secret_value(definition["endpoint_token"]) is None:
                own_problems.append(f"MCP server {name}: its token is not set: sandbox-ai secrets set "
                                    f"{definition['endpoint_token']} (the token of {endpoints_module().label(definition)})")
                if fixes is not None:  # (kept right there, its value typed: the start's fix plan - dead-end r9 s5a)
                    fixes.append(l.FIXES.secret_fix(definition["endpoint_token"], f"the token of {name}"))
            found_problems, found_fixes = runnable_problems(name, definition, a, servers[name], present)
            own_problems += found_problems
            if fixes is not None:  # (what makes it: fixes.py - offered with everything else the start lacks)
                fixes += found_fixes
        notes += readonly_project_notes(a, name, definition)
        agent = definition.get("agent", "codex")
        if "command" in definition and getattr(a, "backend", None) == "podman" and agent in l.AUTH_TARGETS and \
                not any(str(option).split("=", 1)[0] in ("--image", "--image-variant", "-i", "-iv")
                        for option in definition.get("options") or []) and \
                present(f"localhost/{agent}-sandbox:latest") is False:
            # A command server (demo, a team's board) runs in an agent's image, codex unless it names another:
            # missing, its sandbox failed later with Podman's bare "image exists" status.
            own_problems.append(f"MCP server {name}: it runs in the image of {agent} (localhost/{agent}-sandbox:"
                                f"latest), which is not built here: sandbox-ai build {agent}")
            if fixes is not None:  # (built after a yes, then the server started - dead-end audit r4, Q4)
                given = l.parse_args([agent, "--backend", "podman"])
                given.podman_url = getattr(a, "podman_url", None)
                fixes.append(l.image_fix_item(given, agent, f"localhost/{agent}-sandbox:latest"))
        own_vpn = network_of(definition)[1]
        if own_vpn and not getattr(a, "vpn", None):
            try:
                vpn_module = vpn_module or l.load_vpn_module()
                vpn_module.load_profile(own_vpn)
            except (OSError, ValueError) as exc:
                own_problems.append(f"MCP server {name}: its VPN: {exc}")
                # (the profile's own fixes offered - a Tor profile of that name, yours shown: dead-end round R01;
                # not on a Mac, where a server behind a VPN does not run yet: there it is offered without it)
                if fixes is not None and not l.on_machine(a):
                    fixes.extend(getattr(exc, "fixes", None) or [])
        behind = None
        if getattr(a, "vpn", None):
            try:
                # Behind the start's VPN; where that runs once at a time (WireGuard, Mullvad, a persistent Tailscale
                # node) the start's own tunnel, borrowed - its instance is the run's own, chosen when it starts.
                behind = vpn_for_servers(a, [name]).get(name)
            except (OSError, ValueError) as exc:
                own_problems.append(str(exc))
                if fixes is not None:  # (the start's VPN profile that is not there: what makes it, once)
                    fixes += [item for item in getattr(exc, "fixes", None) or []
                              if item["id"] not in {other["id"] for other in fixes}]
        if not own_problems and lent_of(behind)[0]:
            notes.append(f"MCP server {name} reaches the network through the start's tunnel of {a.vpn}, lent to it "
                         "(one key, one tunnel: no second tunnel of the same profile); it comes up once that tunnel "
                         "is up, and stops with the start")
        elif not own_problems:
            try:
                instance, _definition, _digest, note = start_instance(name, a, servers, stop=False)  # (looks only)
            except ValueError as exc:
                own_problems.append(str(exc))
            else:
                if instance != name:
                    found[name] = instance
                if note:
                    notes.append(note)
        problems += own_problems
        if name in links and not own_problems:  # (--mcp-service: the human's own value of its variable wins: said)
            try:
                note = linked(name, a, start_definition(name, a, servers)[1])[2]
            except ValueError as exc:
                problems.append(str(exc))
            else:
                if note:
                    notes.append(note)
    problems += link_problems(a, names, servers)
    return list(dict.fromkeys(problems)), found, notes


def problems_text(problems, about="the MCP servers of this start"):
    """What a start with PROBLEMS (start_problems) is told: the one problem, else each on a line of its own after how
    many there are (with ABOUT: "this start" when others than its MCP servers' are among them) - none of them is a
    reason to try one at a time."""
    if len(problems) == 1:
        return problems[0]
    return (f"{len(problems)} problems with {about} (nothing was started or made; fix them, then start again):\n"
            + "\n".join(f"  - {problem}" for problem in problems))


def remember_instance(a, name, instance):
    """The instance of server NAME the start A reaches (its socket is mounted, its record names it): a.mcp_instances."""
    found = dict(getattr(a, "mcp_instances", None) or {})
    if instance == name:
        found.pop(name, None)
    else:
        found[name] = instance
    with contextlib.suppress(AttributeError):
        a.mcp_instances = found


def ensure_running(name, a, vpn=None):
    """Start the server sandbox for NAME unless it already runs; returns 'running' or 'started'. VPN (sandbox-ai
    mcp start --vpn) puts that VPN profile in front for this start, whatever the definition says. The instance is
    start_instance's: NAME, NAME.HASH for a start with limits, folders or variables of its own, or one of its own
    where NAME runs with another definition; behind the start's tunnel, borrowed (a LentVpn), the run's own."""
    instance, _definition, _digest, note = start_instance(name, a, lent_by=lent_run(name, vpn), stop=True)
    if note and (getattr(a, "mcp_instances", None) or {}).get(name) != instance:
        print(f"agent-sandbox: {note}", file=sys.stderr)  # (the start's check said it already otherwise)
    remember_instance(a, name, instance)
    with server_lock(instance):
        return ensure_running_locked(name, a, vpn, instance)


def lent_run(name, vpn):
    """The run whose tunnel the server NAME borrows behind VPN (LentVpn), None for any other VPN; ValueError for a
    tunnel borrowed from a start that does not run (nothing lends it yet)."""
    lent, run = lent_of(vpn)
    if lent and run is None:
        raise ValueError(f"MCP server {name} borrows the tunnel of its start's --vpn {vpn}, which lends it only while "
                         "it runs: the server comes up with that start")
    return run


def begin_running(name, a, vpn=None):
    """ensure_running without its wait: the server for NAME started (unless it runs) and left starting; the function
    returned waits until it is ready (its socket, its network checked, "started" said) and returns 'running' or
    'started'. The server's lock is held until then: a start begins each of its servers, then waits for them, so that
    their sandboxes come up side by side instead of one after another."""
    instance, _definition, _digest, note = start_instance(name, a, lent_by=lent_run(name, vpn), stop=True)
    if note and (getattr(a, "mcp_instances", None) or {}).get(name) != instance:
        print(f"agent-sandbox: {note}", file=sys.stderr)  # (the start's check said it already otherwise)
    remember_instance(a, name, instance)
    held = contextlib.ExitStack()
    held.enter_context(server_lock(instance))
    try:
        outcome = ensure_running_locked(name, a, vpn, instance, wait=False)
    except BaseException:
        held.close()
        raise

    def ready():
        with held:
            return outcome() if callable(outcome) else outcome
    return ready


def gateway_arguments(gateway):
    """--gateway CONFIG for the relay (runtime.py --internal-mcp-serve), or nothing without rules."""
    import base64
    if gateway is None:
        return []
    encoded = base64.urlsafe_b64encode(json.dumps(gateway, separators=(",", ":")).encode()).decode()
    if len(encoded) > GATEWAY_LIMIT:
        raise ValueError(f"The MCP rules for {gateway['server']} are larger than {GATEWAY_LIMIT >> 10} KiB")
    return ["--gateway", encoded]
