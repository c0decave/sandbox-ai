"""hosts.py, part 1 (run in its namespace, see HOSTS_PARTS): every sandbox-ai on a host, its kept status and its update."""

# --- every sandbox-ai on a host: install.sh's (the user's own, a system one), pip, pipx, a package ------------
#
# One shell script over SSH (no sandbox-ai needed there, python3 is - install.sh's own requirement): the command a
# terminal there finds (the user's login shell, interactive: `$SHELL -lic 'command -v sandbox-ai'`, which reads
# ~/.bashrc and its PATH block), the one the app's commands run (OWN_COMMAND), and every sandbox-ai in ~/.local/bin,
# ~/.bin, the user's install.sh data folder, /usr/local/bin, /usr/bin and on PATH: an install.sh installation by its
# folder (DATA/versions/X, the version read from its file), any other by its own `version --verbose`.
INSTALLATIONS_PY = r"""
import json, os, re, subprocess, sys
home = os.path.expanduser("~")
data = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
names = [n for n in sys.argv[1:4] if n.startswith("/")]
names += [os.path.join(home, ".local/bin/sandbox-ai"), os.path.join(home, ".bin/sandbox-ai"),
          os.path.join(data, "sandbox-ai/current/sandbox-ai"), "/usr/local/bin/sandbox-ai", "/usr/bin/sandbox-ai"]
names += [os.path.join(d, "sandbox-ai") for d in os.environ.get("PATH", "").split(":") if d.startswith("/")]
found, seen = [], {}
for name in names:
    if not (os.path.isfile(name) and os.access(name, os.X_OK)):
        continue
    real = os.path.realpath(name)
    match = re.fullmatch(r"(/.*)/versions/([^/]+)/sandbox-ai", real)
    key = match.group(1) if match else real
    if key in seen:
        seen[key]["links"].append(name)
        continue
    item = {"links": [name], "real": real, "data": None, "tree": os.path.dirname(real), "version": None,
            "verbose": None}
    if match:
        item["data"] = match.group(1)
        try:
            with open(os.path.join(item["tree"], "sandbox", "agent_sandbox.py")) as stream:
                for line in stream:
                    if line.startswith("__version__ = "):
                        item["version"] = line.split('"')[1]
                        break
        except (OSError, IndexError, UnicodeDecodeError):
            pass
    else:
        try:
            item["verbose"] = subprocess.run([name, "version", "--verbose"], capture_output=True, text=True,
                                             stdin=subprocess.DEVNULL, timeout=30).stdout[:4000]
        except (OSError, subprocess.SubprocessError):
            pass
    seen[key] = item
    found.append(item)
uid = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4].isdigit() else str(os.getuid())
print(json.dumps({"uid": int(uid), "home": home, "terminal": sys.argv[1], "commands": sys.argv[2],
                  "plain": sys.argv[3], "installations": found}))
"""
INSTALLATIONS_SH = (
    'own="$HOME/.local/bin/sandbox-ai"; plain=$(command -v sandbox-ai 2>/dev/null); '
    'if [ -x "$own" ]; then commands=$own; else commands=$plain; fi; '
    'login=${SHELL:-}; case $login in */bash|*/zsh|*/ksh|*/mksh|*/dash|*/sh) ;; '
    '*) login=$(command -v bash 2>/dev/null) ;; esac; terminal=; '
    # (the login shell gets the PATH the SSH command came with: hosts.PATH_HEAD put ~/.local/bin at its end, and
    # install.sh's block in ~/.bashrc then left it there - behind a system installation, which this said a terminal
    # runs; a host whose /etc/profile sets PATH anew, as Debian's, hid it)
    'lpath=$PATH; case $lpath in *":$HOME/.local/bin") lpath=${lpath%":$HOME/.local/bin"} ;; esac; '
    'if [ -n "$login" ]; then t=; command -v timeout >/dev/null 2>&1 && t="$(command -v timeout) 20"; '
    "terminal=$(PATH=$lpath $t \"$login\" -lic 'printf \"\\nSANDBOX_AI_FOUND=%s\\n\" \"$(command -v sandbox-ai)\"' "
    "</dev/null 2>/dev/null | sed -n 's/^SANDBOX_AI_FOUND=//p' | tail -n 1); fi; "
    'case $terminal in /*) ;; *) terminal= ;; esac; '
    'exec python3 -I -c "$py" "$terminal" "$commands" "$plain" "$(id -u)"')


def installation_of(item):
    """{"kind", "version", "path", "prefix", "data", "links", "executable"} of one sandbox-ai the probe found: an
    install.sh installation (kind user or system, EXECUTABLE its own DATA/current/sandbox-ai), else what its
    `version --verbose` said (pip, package, checkout, unknown)."""
    if item.get("data"):
        info = installation(f"sandbox-ai {item.get('version') or '?'}\ninstalled in: {item.get('tree')}\n")
        executable = f"{item['data']}/current/sandbox-ai"
        info.update(data=item["data"], executable=executable if EXECUTABLE.fullmatch(executable) else None)
    else:
        # (a wrapper that runs an install.sh installation says that one's place: named, never run as one here)
        info = installation(item.get("verbose") or "")
        info.update(data=None, executable=None)
    info["links"] = [printable(link) for link in item.get("links") or [] if isinstance(link, str)][:8]
    info["version"] = printable(info["version"]) if info.get("version") else None
    info["path"] = printable(info["path"]) if info.get("path") else printable(item.get("real") or "") or None
    return {key: info.get(key) for key in ("kind", "version", "path", "prefix", "data", "links", "executable",
                                           "package")}


def installations(name, path=None, runner=subprocess.run, control=None):
    """{"installations": [installation_of ..., "terminal": a terminal there runs it, "commands": the app's commands
    run it], "terminal", "commands": the sandbox-ai each one finds, "differ": both found and not the same one,
    "uid", "error"} of host NAME (one SSH command, INSTALLATIONS_SH; CONTROL: through the host's shared connection,
    remote_shell)."""
    result = {"installations": [], "terminal": None, "commands": None, "differ": False, "uid": None, "error": None}
    entry = load(path).get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    script = f"py={shlex.quote(INSTALLATIONS_PY)}; {INSTALLATIONS_SH}"
    if entry.get("command"):  # (the host's own command: what the app's commands run)
        script = script.replace('if [ -x "$own" ]; then commands=$own; else commands=$plain; fi',
                                f"commands={command_word(entry['command'])}", 1)
    status, out, err = remote_shell(entry, script, timeout=CONNECT_TIMEOUT + 60, runner=runner,
                                    **({"control": control} if control is not None else {}))
    try:
        found = json.loads(out.decode("utf-8", "replace")) if status == 0 else None
    except (ValueError, RecursionError):
        found = None
    if not isinstance(found, dict) or not isinstance(found.get("installations"), list):
        result["error"] = failure(status, "", err) if status != 0 else "the host's answer was not understood"
        return result
    result["uid"] = found.get("uid") if isinstance(found.get("uid"), int) else None
    items = [item for item in found["installations"][:16] if isinstance(item, dict)]

    def owner(command):
        """The item of the probe a found COMMAND (a path) runs, by its links (or its folder)."""
        if not isinstance(command, str) or not command.startswith("/"):
            return None
        for index, item in enumerate(items):
            if command in (item.get("links") or []) or command == item.get("real"):
                return index
        return None
    terminal, commands = owner(found.get("terminal")), owner(found.get("commands"))
    for index, item in enumerate(items):
        info = installation_of(item)
        info["terminal"], info["commands"] = index == terminal, index == commands
        result["installations"].append(info)
    for key, command in (("terminal", found.get("terminal")), ("commands", found.get("commands"))):
        result[key] = printable(command) if isinstance(command, str) and command else None
    result["differ"] = terminal is not None and commands is not None and terminal != commands
    return result


def installations_text(found, running=None):
    """The other installations of a host beside the one RUNNING (its version) in a few words: "; system 0.1.236",
    and a warning when a terminal there runs another one than the app's commands."""
    items = (found or {}).get("installations") or []
    if not isinstance(items, list):
        return ""
    words = [f"{printable(item.get('kind') or '?')} {printable(item.get('version') or '?')}"
             for item in items if isinstance(item, dict) and not item.get("commands")]
    text = "".join(f"; {word}" for word in words)
    if (found or {}).get("differ"):
        terminal = next((item for item in items if isinstance(item, dict) and item.get("terminal")), {})
        commands = next((item for item in items if isinstance(item, dict) and item.get("commands")), {})
        text += (f"; a terminal there runs {printable(terminal.get('kind') or '?')} "
                 f"{printable(terminal.get('version') or '?')}, the app's commands "
                 f"{printable(commands.get('kind') or '?')} {printable(commands.get('version') or running or '?')}")
    return text


def chosen_installation(found, kind, name="the host"):
    """The installation of FOUND (installations()) of KIND: "user", "system" (the first one), or a data folder; a
    ValueError naming those there are when there is none."""
    items = [item for item in (found or {}).get("installations") or [] if isinstance(item, dict)]
    for item in items:
        if item.get("executable") and (item.get("kind") == kind or item.get("data") == kind):
            return item
    there = ", ".join(f"{printable(item.get('kind'))} {printable(item.get('version') or '?')} "
                      f"({printable(item.get('path') or '?')})" for item in items) or "none"
    raise ValueError(f"{name} has no install.sh installation of the kind {printable(kind)} (there: {there})")


def not_updatable(name, info):
    """Why the sandbox-ai of host NAME (INSTALLATION info) is not updated over SSH, with the way to do it, or None."""
    where = printable(info.get("path") or "?")
    if info.get("self_update") and info["kind"] in ("pip", "package"):
        return None  # (its own `sandbox-ai update` replaces it with the release's file, signed)
    if info["kind"] == "checkout":
        # (its own `sandbox-ai update --yes` does both there - git pull --ff-only, ./install.sh --from . -: run, never
        # "update it with git there" as a line to copy; live audit r6, G10)
        return None
    if info["kind"] == "pip":
        return (f"{name}: sandbox-ai there is a pip installation that does not replace itself (0.1.98 or older, or "
                f"in a folder its user cannot write): pip install -U sandbox-ai-app there, or {INSTALL_HINT}")
    if info["kind"] == "package":
        return (f"{name}: sandbox-ai there runs from a package ({printable(info.get('package'))}) that does not "
                "replace itself (0.1.98 or older, or its file is not writable there): download the new one from "
                f"the release page there, or {INSTALL_HINT}")
    return None


# The first release without the old single commands (claude-sandbox, codex-sandbox, ...): the installer of a
# sandbox-ai before it requires them in every tree it installs, so its own `update` refuses every release from this one
# on ("not a sandbox-ai tree: claude-sandbox missing"; said after its try: which release it takes is its own business,
# an older one it may still install). This machine's copy (--from-here) brings the new installer.
NEW_LAYOUT = (0, 1, 92)
OLD_LAYOUT_REFUSAL = re.compile(r"not a sandbox-ai tree: (?:claude|codex|opencode)-sandbox|not a sandbox-ai tree: "
                                r"sandbox-(?:session|mcp|wizard|build-image)")


def old_layout_hint(name, before):
    """Why host NAME's own update cannot install the releases since NEW_LAYOUT, and the way that works."""
    key, since = version_key(before), ".".join(map(str, NEW_LAYOUT))
    who = (f"sandbox-ai {printable(before)} on {name} is older than {since}" if key and key < NEW_LAYOUT
           else f"the installer of sandbox-ai on {name} is older than {since}")
    return (f"{who}: its installer still requires the old single commands (claude-sandbox "
            f"...), which the releases since then no longer have, so its own update refuses them; update it with this "
            f"machine's copy instead: sandbox-ai hosts update {name} --from-here")


# What a checkout's `sandbox-ai update` says before it does anything (main.py); alone - with no step's exit status -
# it is one that does not update itself yet.
CHECKOUT_UNASKED = re.compile(r"it is a git checkout; update it with git")


def update_args(info, version=None, allow_downgrade=False):
    """`sandbox-ai update ...` for an installation (INSTALLATION info): the same kind of installation as before
    (a user one stays the user's, even for root; a system one keeps its prefix). ALLOW_DOWNGRADE: an older release
    than the one installed is taken too (its own --allow-downgrade)."""
    if version is not None and not VERSION.fullmatch(version):
        raise ValueError("--version expects X.Y.Z")
    if info["kind"] == "checkout":
        if version is not None or allow_downgrade:
            raise ValueError(f"{'--version' if version is not None else '--allow-downgrade'} is for a release: a "
                             "checkout follows its branch (its own update: git pull --ff-only, then ./install.sh "
                             "--from .)")
        return ["update", "--yes"]  # (unasked: nobody answers a question over SSH)
    mode = (["--user"] if info["kind"] == "user" else ["--system", "--prefix", info["prefix"]]
            if info["kind"] == "system" else [])
    return ["update", *(["--version", version] if version else []), *(["--allow-downgrade"] if allow_downgrade else []),
            *mode]


# What a host's own update says when it refuses a release older than the one installed (install.sh, package_update):
# its --allow-downgrade, which `hosts update` hands on (review 0.2.92 hosts r1, F1: an option hosts update lacked).
DOWNGRADE_REFUSED = "--allow-downgrade installs it anyway"


def not_installed(status, err):
    """Whether a remote command's (STATUS, ERR) says the shell found no sandbox-ai there (sh: exec: ...: not found;
    macOS's sh: 126 for a --command path that is no file)."""
    return status in (126, 127) and bool(re.search(r"sandbox-ai[^\n]*(?:not found|No such file)", err or ""))


def host_status(name, path=None, runner=subprocess.run, check=True):
    """{"name", "version", "kind", "path", "prefix", "available", "update", "error", "fixed", "checked",
    "installations", "differ", "missing"}: the sandbox-ai of host NAME (the one its commands run), every installation
    there (installations(): which one a terminal there runs, "differ" when that is another one) and, with CHECK,
    whether a newer release is there (its own `update --check`: the release it would install, checked as it would
    check it). "missing": the host answers but has no sandbox-ai where its commands look."""
    result = {"name": name, "version": None, "kind": None, "path": None, "prefix": None, "available": None,
              "update": None, "update_mode": None, "outdated": None, "updating": None, "error": None, "fixed": [],
              "checked": int(time.time()),
              "installations": None, "differ": False, "missing": False}
    shared, probe = shared_probe(name, path, runner, result["fixed"])
    status, out, err, fixed, _ = run_fixing(name, ["version", "--verbose"], path=path, runner=runner,
                                            **({"shared": shared} if shared is not None else {}))
    result["fixed"] += fixed
    if status != 255 or probe is not None:
        try:
            found = probe.result() if probe is not None else installations(name, path, runner)
        except Exception as exc:  # noqa: BLE001 - only more to say: the version stands without it
            LOG.debug("hosts", f"{name}: its installations were not read: {exc}")
            found = {"error": str(exc)}
        if status != 255 and not found.get("error"):
            result["installations"], result["differ"] = found["installations"], found["differ"]
    if status != 0:
        result["missing"] = not_installed(status, err)
        result["problem"] = "not-installed" if result["missing"] else ssh_problem(status, err)
        result["error"] = (f"no sandbox-ai there (install it: sandbox-ai hosts install {name})" if result["missing"]
                           else failure(status, out, err, name=name))
        return result
    info = installation(out)
    result.update({key: info.get(key) for key in ("version", "kind", "path", "prefix", "update_mode", "outdated",
                                                   "updating")})
    if not check or info["kind"] == "checkout" or (info["kind"] == "pip" and not info.get("self_update")):
        return result
    # As your user `update --check` of a system installation reads none (it would install for you): only the
    # newest release it names counts; the installed version is the one --verbose said.
    status, out, err = run(name, ["update", "--check"], timeout=120, path=path, runner=runner)
    found = re.search(r"^available: (\S+)", out, re.M)
    if found and VERSION.fullmatch(found.group(1)):
        result["available"] = found.group(1)
        if version_key(result["version"]) and version_key(result["available"]):
            # (an update only of a release signed by a key the host trusts - what its update would take; a host
            # too old to say a signature is taken at its word; a host newer than the newest release has nothing to
            # update, and says so)
            line = re.search(r"^signature: (.*)$", out, re.M)
            signed = line is None or line.group(1).startswith("good")
            result["update"] = signed and version_key(result["available"]) > version_key(result["version"])
            result["ahead"] = version_key(result["version"]) > version_key(result["available"])
    else:
        result["error"] = "update check: " + failure(status, out, err)
    return result


def shared_probe(name, path, runner, fixed):
    """(the control socket, the installations probe asked through it in a thread of its own: a Future) of host NAME
    when its shared connection answers or was started just now - its key files made private first, as run_fixing
    makes them (FIXED: what changed, added to) - else (None, None): no shared connection (switched off, it could not
    start, a runner of the caller's own, this machine), so nothing is asked beside the version. A host the master
    reached is asked the probe anyway (host_status: after any answer but SSH's 255); beside the version it costs no
    wait and no login of its own."""
    entry = None if name == LOCAL or runner is not subprocess.run else load(path).get(name)
    control = control_path(entry) if entry else None
    if control is None:
        return None, None
    more, _ = protect_keys(entry)
    fixed += more
    if not ensure_master(entry, control, deadline=time.monotonic() + 30):
        return None, None
    probe = concurrent.futures.Future()

    def ask():
        try:
            probe.set_result(installations(name, path, runner, control=control))
        except BaseException as exc:  # noqa: BLE001 - said where the result is read
            probe.set_exception(exc)
    threading.Thread(target=ask, name=f"hosts-probe-{name}", daemon=True).start()
    return control, probe


def keep_status(name, path=None, runner=subprocess.run, newest=False):
    """Host NAME's status read again now and kept (after an update, an installation or an uninstall: the Hosts page
    and hosts list --cached show the version there at once, never an empty column): its version and installations;
    whether an update is there from its last update check (NEWEST: the newest release was just installed); the
    update check itself waits for the next hosts list after STATUS_TTL. The status, or None for a host not listed."""
    entry = load(path).get(name)
    if entry is None:
        return None
    before = load_statuses().get(name) or {}
    result = host_status(name, path, runner, check=False)
    available = before.get("available") if isinstance(before.get("available"), str) else None
    if newest and version_key(result["version"]) and (not version_key(available) or
                                                      version_key(result["version"]) > version_key(available)):
        available = result["version"]
    if version_key(result["version"]) and version_key(available):
        result["available"] = available
        result["update"] = version_key(available) > version_key(result["version"])
        result["ahead"] = version_key(result["version"]) > version_key(available)
    with status_lock():  # (hosts update --jobs N, the app, the web: each host's status kept, none lost to another's)
        kept = load_statuses()
        kept[name] = {**result, "ssh": entry["ssh"], "port": entry["port"]}
        save_statuses(kept)
    return result


STATUS_LOCK = threading.RLock()
_status_lock_depth = threading.local()


@contextlib.contextmanager
def status_lock():
    """Hold the lock for a read-modify-write of hosts-status.json: STATUS_LOCK (this process's threads) and an flock
    on hosts-status.json.lock beside it (the other processes: the app, the web interface, hosts update), so that no
    write puts back a status read before another's was kept (R2B-5). Reentrant in a thread; held only around the
    read and the write, never across SSH. A cache: without the lock file (no folder) it goes on unlocked."""
    with STATUS_LOCK:
        depth = getattr(_status_lock_depth, "value", 0)
        fd = None
        if not depth:
            try:
                path = status_file()
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(path.with_name(path.name + ".lock"),
                             os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o600)
                fcntl.flock(fd, fcntl.LOCK_EX)
            except OSError:
                if fd is not None:
                    os.close(fd)
                fd = None
        _status_lock_depth.value = depth + 1
        try:
            yield
        finally:
            _status_lock_depth.value = depth
            if fd is not None:
                os.close(fd)  # (and with it the lock)


def status_file():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "sandbox-ai" / "hosts-status.json"


def load_statuses():
    try:
        fd = os.open(status_file(), os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            data = json.loads(stream.read(LIMIT).decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return {}
    return {name: value for name, value in data.items() if isinstance(value, dict)} if isinstance(data, dict) else {}


def save_statuses(data):
    path = status_file()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".hosts-status-", dir=path.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(data, stream, indent=1)
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
    except OSError:
        pass  # a cache: without it the hosts are asked again next time


def statuses(names, refresh=False, cached=False, path=None, runner=subprocess.run, jobs=8):
    """{name: host_status} of the hosts NAMES, asked at most every STATUS_TTL seconds (REFRESH: now; CACHED: never,
    None for a host not asked yet), several at a time."""
    hosts, kept, now = load(path), load_statuses(), time.time()
    found, todo = {}, []
    for name in names:
        entry, old = hosts.get(name), kept.get(name)
        valid = (entry is not None and isinstance(old, dict) and old.get("ssh") == entry["ssh"]
                 and old.get("port") == entry["port"] and isinstance(old.get("checked"), (int, float)))
        if valid and (cached or (not refresh and 0 <= now - old["checked"] < STATUS_TTL)):
            found[name] = old
        elif cached or entry is None:
            found[name] = None
        else:
            todo.append(name)
    if todo:
        asked = {}
        with concurrent.futures.ThreadPoolExecutor(max(1, min(jobs, len(todo)))) as pool:
            for name, result in zip(todo, pool.map(lambda n: host_status(n, path, runner), todo)):
                asked[name] = {**result, "ssh": hosts[name]["ssh"], "port": hosts[name]["port"]}
        # Written into the file as it is now, not the one read before the asking (seconds, an unreachable host's
        # timeout): a status another kept meanwhile (an update of that host, in its own process) stays (R2B-5).
        with status_lock():
            now_kept, listed = load_statuses(), load(path)
            for name, value in asked.items():
                current, before = now_kept.get(name), kept.get(name)
                if isinstance(current, dict) and current != before and isinstance(current.get("checked"), (int, float)) \
                        and current.get("ssh") == value["ssh"] and current.get("port") == value["port"] \
                        and current["checked"] >= value.get("checked", 0):
                    found[name] = current
                else:
                    found[name] = now_kept[name] = value
            save_statuses({name: value for name, value in now_kept.items() if name in listed})
    return found


def status_age(name, path=None):
    """Seconds since host NAME's kept version was read (its status's "checked", or "version_checked" when only the
    version was asked again: ask_version), or None when no status of it is kept."""
    entry, kept = load(path).get(name), load_statuses().get(name)
    if entry is None or not isinstance(kept, dict) or kept.get("ssh") != entry["ssh"] \
            or kept.get("port") != entry["port"]:
        return None
    times = [kept.get(field) for field in ("checked", "version_checked")
             if isinstance(kept.get(field), (int, float))]
    return time.time() - max(times) if times else None


def verified_version(name, since, path=None, command=None):
    """(the version text, its key) of the sandbox-ai on host NAME as known_version, but a kept version older than
    SINCE that was read longer than STATUS_TTL ago is asked again now (ask_version, refresh): a host updates itself
    (its update mode auto, its own update, pip) without this machine's status knowing (R2B-2). For a worker or a
    request's thread (SSH), never a window's. A host that does not answer keeps its kept version and is asked again
    only STATUS_TTL after this attempt (version_asked: not one SSH timeout per gate of every request)."""
    version, key = known_version(name, path)
    if key and key < tuple(since) and name != LOCAL:
        age = status_age(name, path)
        if age is not None and not 0 <= age < STATUS_TTL and asked_recently(name) is False:
            return ask_version(name, path, command, refresh=True)
    return version, key


def asked_recently(name):
    """Whether host NAME's version was asked less than STATUS_TTL ago (whatever came of it); else (False) the attempt
    starting now is kept as its status's version_asked. None: no status of it is kept."""
    with status_lock():
        kept = load_statuses()
        entry = kept.get(name)
        if not isinstance(entry, dict):
            return None
        asked, now = entry.get("version_asked"), time.time()
        if isinstance(asked, (int, float)) and 0 <= now - asked < STATUS_TTL:
            return True
        entry["version_asked"] = int(now)
        save_statuses(kept)
        return False


def forget_status(name):
    with status_lock():
        kept = load_statuses()
        if kept.pop(name, None) is not None:
            save_statuses(kept)


def status_text(info):
    """One short column for hosts list: the version, whether an update is there, and the host's own update mode
    (sandbox-ai update mode there; 0.1.122 on)."""
    if not info:
        return "?"
    version = printable(info.get("version") or "?")
    others = installations_text(info, info.get("version"))
    if not info.get("version"):
        if info.get("missing"):
            return "not installed" + others
        return "unreachable" if info.get("error") else "?"
    mode = f"; updates: {info['update_mode']}" if info.get("update_mode") in UPDATE_MODES else ""
    if isinstance(info.get("outdated"), int) and info["outdated"] > 0:  # (sandbox-ai hosts run NAME -- outdated)
        mode += f"; outdated: {info['outdated']}"
    # (the kind of installation is named when there are several: which one this is)
    kind = f" ({info['kind']})" if info.get("kind") in ("user", "system") and others else ""
    if info.get("kind") in ("checkout", "pip", "package"):
        return f"{version} ({info['kind']}){mode}{others}"
    if info.get("update"):
        return f"{version}{kind}, update: {printable(info.get('available'))}{mode}{others}"
    if info.get("ahead"):
        return f"{version}{kind}, newer than the newest release {printable(info.get('available'))}{mode}{others}"
    if info.get("update") is False:
        return f"{version}{kind}, up to date{mode}{others}"
    return f"{version}{kind}, update unknown{mode}{others}"


UPDATE_MODES = ("off", "notify", "download", "auto")  # updates.py MODES: a host's own update mode


def update_mode(name, mode, at=None, path=None, runner=subprocess.run):
    """Host NAME's own update mode (`sandbox-ai update mode MODE [--at WINDOW] --json` there, as its SSH user: its
    timer runs as that user): {"name", "mode", "error", "status"} - status: what `update mode --json` said there."""
    if mode not in UPDATE_MODES:
        raise ValueError(f"--mode is one of {', '.join(UPDATE_MODES)}")
    if at is not None and (mode != "auto" or not re.fullmatch(r"[0-9]{2}:[0-9]{2}(-[0-9]{2}:[0-9]{2})?", at)):
        raise ValueError("--at HH:MM[-HH:MM] is the window of --mode auto")
    status, out, err = run(name, ["update", "mode", mode, *(["--at", at] if at else []), "--json"], timeout=180,
                           path=path, runner=runner)
    result = {"name": name, "mode": None, "error": None, "status": None}
    try:
        found = json.loads(out) if status == 0 else None
    except (ValueError, RecursionError):  # (deep nesting from the host: damaged too)
        found = None
    if isinstance(found, dict) and found.get("mode") in UPDATE_MODES:
        result.update(mode=found["mode"], status={key: found.get(key) for key in (
            "mode", "window", "kind", "manual", "last_check", "next_check", "timer", "installed")})
        with status_lock():  # (another process's status kept meanwhile stays: R2B-5; review 0.2.92 hosts r1, F4)
            kept = load_statuses()
            if name in kept and isinstance(kept[name], dict):
                kept[name]["update_mode"] = found["mode"]
                save_statuses(kept)
    elif status == 2 and ("Usage: install.sh" in (err or "") or "unknown" in (err or "")):
        result["error"] = (f"{name}: the sandbox-ai there has no update mode yet (0.1.122 or later): update it first "
                           f"(sandbox-ai hosts update {name})")
    else:
        result["error"] = f"{name}: " + failure(status, out, err)
    return result


def update(name, version=None, sudo=None, path=None, runner=subprocess.run, from_here=False, terminal=False,
           installation_=None, fix=False, allow_downgrade=False):
    """Update sandbox-ai on host NAME with its own `sandbox-ai update` (install.sh's signed update), as the same
    kind of installation. SUDO (None: the host's update_sudo): as `sudo -n`, which never asks for a password.
    {"name", "before", "after", "changed", "kind", "installation", "sudo", "error", "needs_sudo", "needs_password",
    "output", "notes", "fixed"}; "needs_password": sudo wants one (update_terminal asks in a terminal);
    "installation": {"kind", "path", "prefix"} of the one updated. FROM_HERE: this machine's copy of sandbox-ai is
    installed there instead (hosts install), as the same kind of installation (the user's own, or for every user in
    its prefix): for a host that cannot reach the release server, or before a release is published. INSTALLATION_:
    "user", "system" (or an installation's data folder) of installations(): that one, run by its own command; None:
    the one the host's commands run (OWN_COMMAND: the user's own first, as a terminal there finds it). "fix": what
    the update lacks, done with FIX (hosts update --fix): "checkout" (a checkout too old to pull itself: git pull
    --ff-only and ./install.sh --from . there, over this connection), "from-here" (no release to take, or an
    installer too old for it: this machine's copy) - never a line to copy (dead-end audit r8, C8-3). ALLOW_DOWNGRADE:
    a release older than the installed one is taken too (its own update's --allow-downgrade; "fix": "downgrade" when
    it refused one without)."""
    entry = {} if name == LOCAL else load(path).get(name)
    if entry is None:
        raise ValueError(f"no host {printable(name)}; see: sandbox-ai hosts list")
    result = {"name": name, "before": None, "after": None, "changed": False, "kind": None, "installation": None,
              "sudo": False, "error": None, "needs_sudo": False, "needs_password": False, "output": "", "notes": [],
              "fixed": []}
    executable = None
    if installation_ is not None:
        if name == LOCAL:
            raise ValueError("this machine updates the installation it runs from: sandbox-ai update")
        found = installations(name, path, runner)
        if found["error"]:
            result["error"] = found["error"]
            return result
        try:
            executable = chosen_installation(found, installation_, name)["executable"]
        except ValueError as exc:
            result["error"] = str(exc)
            return result
    status, out, err, result["fixed"], warnings = run_fixing(name, ["version", "--verbose"], path=path, runner=runner,
                                                             executable=executable)
    result["notes"] += warnings
    if status != 0:
        result["error"] = (f"no sandbox-ai there to update: install it (sandbox-ai hosts install {name})"
                           if not_installed(status, err) else failure(status, out, err))
        return result
    info = installation(out)
    result["before"], result["kind"] = info["version"], info["kind"]
    result["installation"] = {key: info.get(key) for key in ("kind", "path", "prefix")}
    why = not_updatable(name, info)
    if why:
        result["error"] = why
        return result
    if from_here:
        if name == LOCAL:
            raise ValueError("--from-here is for another host (this machine updates with: sandbox-ai update)")
        if version is not None or allow_downgrade:
            raise ValueError(f"--from-here installs this machine's version; "
                             f"{'--version' if version is not None else '--allow-downgrade'} is for the signed release")
        here = module_version()
        if version_key(info["version"]) and version_key(here) and version_key(info["version"]) > version_key(here):
            result["error"] = (f"{name} runs sandbox-ai {info['version']}, newer than this machine's {here}: not "
                               f"downgraded (its own update: sandbox-ai hosts update {name})")
            return result
        if info["kind"] in ("pip", "package"):
            what = "a pip installation" if info["kind"] == "pip" else f"a package ({printable(info.get('package'))})"
            result["error"] = (f"{name}: sandbox-ai there is {what}, which --from-here does not replace (it installs "
                               f"with install.sh): its own signed update is sandbox-ai hosts update {name}; to move "
                               f"it to install.sh's installation: sandbox-ai hosts install {name}")
            return result
        mode = "system" if info["kind"] == "system" else "user"
        done = install(name, mode, info.get("prefix") if mode == "system" else None,
                       (bool(entry.get("update_sudo")) or None) if sudo is None else sudo, "here", None, path, runner,
                       terminal=terminal)
        result.update(sudo=done.get("sudo", False), error=done.get("error"), output=done.get("output", ""),
                      needs_password=done.get("needs_password", False), after=done.get("after"),
                      changed=bool(done.get("after")) and done.get("after") != result["before"],
                      from_here=True, mode=mode, prefix=done.get("prefix") or (info.get("prefix") if mode == "system" else None))
        result["notes"] += ["from this machine's copy (hosts install --from-here)", *done.get("notes", [])]
        return result
    args = update_args(info, version, allow_downgrade)
    use_sudo = bool(entry.get("update_sudo")) if sudo is None else bool(sudo)
    if use_sudo and str(entry.get("ssh", "")).startswith("root@"):
        use_sudo = False
        result["notes"].append("without sudo: the SSH user is root")
    if use_sudo and info["kind"] == "user":
        use_sudo = False
        result["notes"].append("without sudo: the installation there is the user's own (as root it would become "
                               "root's)")
    if use_sudo and info["kind"] == "checkout":
        use_sudo = False
        result["notes"].append("without sudo: a git checkout is its user's to pull")
    result["sudo"] = use_sudo
    status, out, err = run(name, args, timeout=UPDATE_TIMEOUT, path=path, runner=runner,
                           sudo="batch" if use_sudo else None, executable=executable)
    said = f"{err}\n{out}"
    result["output"] = printable(said.strip()[-3000:])
    if status != 0:
        if use_sudo and any(text in said for text in SUDO_PASSWORD):
            result["needs_password"] = True
            result["error"] = (f"sudo on {name} wants a password, and nothing here asks for one: update it in a "
                               f"terminal (sandbox-ai hosts update {name} --sudo, there), or allow it without one "
                               "(sudoers NOPASSWD for sandbox-ai's update)")
        elif use_sudo and any(text in said for text in SUDO_REFUSED):
            result["error"] = f"{name}: this user may not use sudo there: {printable(said.strip()[-300:])}"
        elif info["kind"] == "system" and not use_sudo and ("needs root" in said or "Permission denied" in said):
            result["needs_sudo"] = True
            result["error"] = (f"the installation in {printable(info['prefix'])}/lib/sandbox-ai on {name} belongs to "
                               f"root: update it with --sudo (or for good: sandbox-ai hosts set {name} --update-sudo "
                               "on)")
        elif OLD_LAYOUT_REFUSAL.search(said):
            result["error"] = f"{failure(status, out, err)}; {old_layout_hint(name, result['before'])}"
            result["fix"] = "from-here"
        elif info["kind"] == "checkout" and CHECKOUT_UNASKED.search(said) and "exit status" not in said:
            # (before its `update --yes` did both: it only said its two lines, and nothing ran there - done from here,
            # over this connection: r8 C8-3, it was a line to type there)
            result["fix"] = "checkout"
            if fix:
                return checkout_update(name, result, info.get("path"), path, runner, executable)
            result["error"] = (f"{name}: sandbox-ai {printable(info['version'])} there is a git checkout "
                               f"({printable(info.get('path') or '?')}) too old to update its checkout by itself: "
                               "nothing was changed there")
        elif DOWNGRADE_REFUSED in said and not allow_downgrade:
            result["fix"] = "downgrade"
            result["error"] = (f"{failure(status, out, err).replace(DOWNGRADE_REFUSED, '').rstrip(' ;.')}; sandbox-ai "
                               f"hosts update {name}{f' --version {version}' if version else ''} --allow-downgrade "
                               "installs it anyway")
        else:
            result["error"] = failure(status, out, err)
            if "no published release" in said or RELEASE_UNREACHED.search(said) or \
                    (status == 2 and "invalid choice: 'update'" in said):
                # Nothing to download yet (or the host cannot reach the release server), or a sandbox-ai without its
                # own update: this machine's copy (hosts update --from-here).
                result["fix"] = "from-here"
                result["error"] += "; this machine's copy can update it (--from-here)"
        if fix and result.get("fix") == "from-here" and name != LOCAL and version is None:
            done = update(name, None, sudo, path, runner, from_here=True, terminal=terminal, installation_=installation_)
            done["notes"] = [f"its own update: {printable(result['error'])}", *done.get("notes", [])]
            return done
        return result
    return finish_update(name, result, path, runner, newest=version is None, executable=executable)


# What install.sh (and a package's own update) says when the host cannot reach the release server: the copy of this
# machine needs none (dead-end round R23: "not updated" with nothing offered).
RELEASE_UNREACHED = re.compile(r"(?:install\.sh|sandbox-ai update): cannot reach [A-Za-z0-9.-]+(?::[0-9]+)?: ")


def checkout_update(name, result, folder, path=None, runner=subprocess.run, executable=None):
    """RESULT of the update of host NAME whose sandbox-ai is a git checkout in FOLDER too old to update itself: what its
    own `update --yes` does now (git pull --ff-only, then ./install.sh --from FOLDER), run there over SSH."""
    if not (isinstance(folder, str) and folder.startswith("/") and "\n" not in folder):
        result["error"] = f"{name}: the folder of its checkout is not known"
        return result
    quoted = shlex.quote(folder)
    status, out, err = remote_shell(load(path)[name], f"git -C {quoted} pull --ff-only && bash {quoted}/install.sh "
                                    f"--from {quoted}", timeout=UPDATE_TIMEOUT, runner=runner)
    said = f"{err}\n{out.decode('utf-8', 'replace') if isinstance(out, bytes) else out}"
    result["output"] = printable(said.strip()[-3000:])
    result["notes"].append(f"its checkout: git pull --ff-only, then ./install.sh --from {printable(folder)}")
    if status != 0:
        result["error"] = f"{name}: the update of its checkout ended with exit status {status}: " \
                          f"{printable(said.strip().splitlines()[-1] if said.strip() else '')}"
        return result
    result["error"] = None
    return finish_update(name, result, path, runner, newest=True, executable=executable)


def finish_update(name, result, path=None, runner=subprocess.run, newest=False, executable=None):
    """RESULT with the version host NAME has now ("after", "changed"; EXECUTABLE: of that installation); its status
    is read again and kept (keep_status; NEWEST: the newest release was installed): the Hosts page and hosts list
    show the new version at once."""
    status, out, err = run(name, ["--version"], timeout=30, path=path, runner=runner, executable=executable)
    found = VERSION.search(out) if status == 0 else None
    result["after"] = found.group(0) if found else None
    result["changed"] = bool(result["after"]) and result["after"] != result["before"]
    where = result.get("installation") or {}
    if result["changed"] and str(where.get("path") or "").endswith(f"/versions/{result['before']}"):
        # (an install.sh installation: the new version's folder, not the one before - review 0.2.92 hosts r1, F6)
        where["path"] = where["path"][:-len(str(result["before"]))] + result["after"]
    if status != 0:
        result["error"] = "updated, but the version could not be read afterwards: " + failure(status, out, err)
    refresh_status(name, path, runner, newest)
    return result


def refresh_status(name, path=None, runner=subprocess.run, newest=False):
    """keep_status after a change on host NAME; when that cannot be read, the kept status is forgotten (asked anew
    by the next hosts list) - never left as it was before the change."""
    try:
        if keep_status(name, path, runner, newest) is not None:
            return
    except Exception as exc:  # noqa: BLE001 - the change stands; its status is asked anew next time
        LOG.debug("hosts", f"{name}: its status was not read again: {exc}")
    forget_status(name)


def update_terminal(name, version=None, path=None, runner=subprocess.run, installation_=None, allow_downgrade=False):
    """argv of the update of host NAME in a terminal, where sudo may ask for the password (ssh -tt ... sudo);
    INSTALLATION_, ALLOW_DOWNGRADE: as update's."""
    executable = None
    if installation_ is not None:
        found = installations(name, path, runner)
        if found["error"]:
            raise ValueError(found["error"])
        executable = chosen_installation(found, installation_, name)["executable"]
    status, out, err = run(name, ["version", "--verbose"], timeout=30, path=path, runner=runner,
                           executable=executable)
    if status != 0:
        raise ValueError(failure(status, out, err))
    info = installation(out)
    why = not_updatable(name, info)
    if why:
        raise ValueError(why)
    return argv(name, update_args(info, version, allow_downgrade), tty=True, path=path,
                sudo="prompt" if info["kind"] not in ("user", "checkout") else None, executable=executable)
