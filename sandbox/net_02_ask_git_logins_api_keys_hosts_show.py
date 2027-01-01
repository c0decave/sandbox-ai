# Part 2 of 3 of sandbox/net.py: not a module. net.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of net.py.


def ask(directory, request, timeout=ASK_SECONDS, fds=()):
    """The supervisor's answer to REQUEST on the run's control socket; ValueError when it refuses, does not answer
    (paused, or busy longer than TIMEOUT) or the socket fails. FDS: descriptors handed over with it (SCM_RIGHTS;
    sandbox-ai mcp attach --live hands over an MCP server's socket directory)."""
    marked = directory if (Path(directory) / "paused").exists() else None
    record = None
    if marked is None:
        # A session paused (`sandbox-ai pause NAME`) is marked in its start's folder, not the run's: its supervisor is
        # frozen with it - on Linux a request waited ASK_SECONDS for no answer, through podman machine `podman exec`
        # failed ("cannot create exec session as container ... is paused", live round 6, G4; weekly review
        # 2026-12-27, B22). Its start's paused file says so first, and the resume is offered as below.
        with contextlib.suppress(OSError, ValueError, AttributeError, RecursionError):
            record = json.loads((Path(directory) / "run.json").read_text())
            if isinstance(record.get("start"), str) and \
                    (sessions_module().session_dir(record["start"]) / "paused").exists():
                marked = sessions_module().session_dir(record["start"])
    if marked is not None:
        # (whose paused file says who paused it: the run's own, or its kept start's)
        try:
            record = json.loads((Path(directory) / "run.json").read_text())
            name = launcher().printable(str(label(record.get("run") or Path(directory).name, record)))
            if marked == directory and isinstance(record.get("start"), str) and \
                    not fixes_module().paused_by_canary(directory):
                marked = sessions_module().session_dir(record["start"])
        except (OSError, ValueError, AttributeError, RecursionError):
            name = "NAME"
        # (asked once on a terminal, or the command's --fix: resumed here, and the change goes on - audit r4, Q7)
        if name != "NAME" and fixes_module().resume_offered(
                name, "paused", "go on with the change", directory=marked) and \
                not (Path(directory) / "paused").exists() and not (Path(marked) / "paused").exists():
            return ask(directory, request, timeout, fds)
        # (the app reads these words of the human's pause, live_fixes.PAUSED_SAID; a canary's: its own code)
        raise fixes_module().paused_refusal(marked, name, "change it", subject="the sandbox")
    if sys.platform == "darwin" or os.environ.get(MACHINE_SIDE_ENV) == "1":  # podman machine: in its VM (asked from
        # the Mac, or from the VM by an MCP server's bridge there, which reaches the agent's container as the Mac does)
        if record is None:
            try:
                record = json.loads((Path(directory) / "run.json").read_text())
            except (OSError, ValueError, RecursionError):
                record = {}
        if launcher().machine_record(record):
            return supervisor_up(directory, lambda: ask_machine(directory, record, request, timeout, fds))
    try:
        return supervisor_up(directory, lambda: ask_socket(directory, request, timeout, fds))
    except (OSError, TimeoutError) as exc:  # socket.timeout is an OSError
        raise ValueError(f"the sandbox did not answer ({getattr(exc, 'strerror', None) or exc or 'timed out'}); "
                         "see sandbox-ai net show") from None


def start_going_on(record):
    """The run RECORD (run.json) is one whose start still goes on: its launcher runs, and its kept start's folder
    has no START_DONE yet (sessions.start_done: its terminal was ready once - written at every start's end of
    starting, removed as one begins). A run without a kept start: False (nothing says it is starting). Asked by the
    run's own launcher: False - it asks at its start's end (keep.remember_at_end of a start whose pod was never made)
    and makes no supervisor while it waits (20 s of every failed start: CI #249)."""
    start = record.get("start")
    if not isinstance(start, str) or record.get("pid") == os.getpid() or \
            not alive(record.get("pid"), record.get("pid_start")):
        return False
    try:
        folder = sessions_module().session_dir(start)
        return folder.is_dir() and not (folder / sessions_module().START_DONE).exists()
    except (OSError, ValueError, AttributeError, TypeError):
        return False


class NotUp(ValueError):
    """The run is registered, its supervisor does not listen yet (its control socket is not there, or not up in
    podman machine's VM): its start goes on - its pod, its sandbox, its supervisor - or it has ended."""


def supervisor_up(directory, asking, seconds=None, sleep=time.sleep, clock=time.monotonic):
    """ASKING() (the request to the supervisor of the run in DIRECTORY) - and while it finds no supervisor (NotUp)
    and the run's start still goes on (start_going_on), again every half second, up to SECONDS (STARTING_SECONDS),
    said once on standard error: a start's run is registered before its pod and its supervisor are up
    (launcher.register_run), and a command in that window said "try again once it is up" (weekly review 2026-12-27,
    B22). After the wait: refused with code "starting"; a run whose start is over (or that has none) as before."""
    deadline, said = None, False
    while True:
        try:
            return asking()
        except NotUp:
            try:
                record = json.loads((Path(directory) / "run.json").read_text())
            except (OSError, ValueError, RecursionError):
                record = {}
            if not isinstance(record, dict) or not start_going_on(record):
                raise
            name = launcher().printable(str(label(record.get("run") or Path(directory).name, record)))
            wait = STARTING_SECONDS if seconds is None else seconds
            deadline = clock() + wait if deadline is None else deadline
            if clock() >= deadline:
                error = ValueError(f"{name} is still starting: its supervisor does not answer yet (waited {wait} s); "
                                   "see sandbox-ai list")
                error.code = "starting"
                raise error from None
            if not said:
                print(f"sandbox-ai: {name} is still starting: waiting for its supervisor (up to {wait} s)…",
                      file=sys.stderr, flush=True)
                said = True
            sleep(0.5)


def ask_machine(directory, record, request, timeout, fds=(), runner=None):
    """macOS: REQUEST to the supervisor in podman machine's VM, where its control socket is (a Unix socket does not
    cross the VM's shared folders): runtime.py --internal-control-client through `podman exec`, the request with the
    run's token (runtime.VM_CONTROL_DIR) on its stdin, the answer on its stdout. Descriptors cannot go along."""
    if fds:
        raise ValueError("handing a socket to a running sandbox is not possible on macOS (podman machine's VM does "
                         "not share them); attach the server at the next start instead")
    try:
        token = (Path(directory) / launcher().RUNTIME.EXEC_TOKEN).read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        # (the restart that gives it one, asked once on a terminal, code "restart" for the app and the web - dead-end
        # round R25: before, only "start it again")
        error = ValueError(f"the run has no token for podman exec ({Path(directory) / 'exec.token'}): it was started "
                           "by an older sandbox-ai; a restart gives it one (its conversation continues)")
        start = (record.get("start") or record.get("name")) if isinstance(record, dict) else None
        if isinstance(start, str) and start:
            error.restart = ["resume", start, "--restart"]
        raise error from None
    command = launcher().machine_exec(record, ["--internal-control-client"])
    try:
        done = (runner or subprocess.run)(command, input=json.dumps({**request, "exec_token": token}) + "\n",
                                          capture_output=True, text=True, timeout=timeout + 15, check=False)
    except subprocess.TimeoutExpired:
        raise ValueError("the sandbox did not answer (timed out); see sandbox-ai net show") from None
    except OSError as exc:
        raise ValueError(f"podman exec did not run ({exc.strerror or exc})") from None
    lines = (done.stdout or "").strip().splitlines()
    if done.returncode == launcher().RUNTIME.CONTROL_NOT_UP:  # (as ask_socket says it: supervisor_up waits)
        raise NotUp("the sandbox does not answer yet: its control socket is not there - it is still starting "
                         "(try again once it is up) or has ended (sandbox-ai list)")
    if done.returncode != 0 or not lines:
        why = launcher().printable((done.stderr or "").strip().splitlines()[-1][:300]) if (done.stderr or "").strip() \
            else f"status {done.returncode}"
        raise ValueError(f"the sandbox did not answer through podman machine ({why}); see sandbox-ai net show")
    try:
        result = json.loads(lines[-1])
    except (ValueError, RecursionError):
        raise ValueError("the sandbox's answer was not readable") from None
    if not isinstance(result, dict):
        raise ValueError("the sandbox's answer was not readable")
    if not result.get("ok"):
        raise ValueError(f"the sandbox refused: {result.get('error', 'no answer')}")
    return result


def ask_socket(directory, request, timeout, fds=()):
    import socket
    path = Path(directory) / "control.sock"
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(timeout)
        # Through the directory's descriptor: socket paths are limited to 107 bytes, a HOME may be longer.
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            client.connect(f"/proc/self/fd/{fd}/control.sock")
        except FileNotFoundError:
            # (registered, its supervisor not listening yet - a start still coming up - or gone since: supervisor_up)
            raise NotUp(f"the sandbox does not answer yet: its control socket {path} is not there - it is still "
                             "starting (try again once it is up) or has ended (sandbox-ai list)") from None
        except OSError as exc:
            raise ValueError(f"the sandbox does not answer on {path}: {exc.strerror or exc}") from None
        finally:
            os.close(fd)
        data = json.dumps(request).encode() + b"\n"
        if fds:  # the descriptors go with the first byte; the rest as usual
            sent = socket.send_fds(client, [data], list(fds))
            if sent < len(data):  # never an empty send: the supervisor may have answered and closed already
                client.sendall(data[sent:])
        else:
            client.sendall(data)
        answer = b""
        while not answer.endswith(b"\n"):
            chunk = client.recv(65536)
            if not chunk:
                break
            answer += chunk
    result = json.loads(answer or b"{}")
    if not result.get("ok"):
        raise ValueError(f"the sandbox refused: {result.get('error', 'no answer')}")
    return result


GIT_KINDS = ("env", "file", "secret")


GIT_LOGINS_FILE = "git-logins.json"  # in the run's directory: the Git logins its proxy was given during the run


def sandbox_git_logins(record):
    """[{"url", "user", "token"}] of the Git logins given into the sandbox during the run (the session directory's
    file, which the sandbox's Git helper reads - and its agent can)."""
    try:
        data = json.loads((Path(record["session_dir"]) / launcher().RUNTIME_GIT_TOKENS).read_text())
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return []
    logins = data.get("logins") if isinstance(data, dict) else None
    return [entry for entry in logins if isinstance(entry, dict) and isinstance(entry.get("url"), str)] \
        if isinstance(logins, list) else []


def proxy_git_file(record):
    """The run's list of the Git logins its proxy was given during the run, on the host (its run directory: yours,
    hidden from the agent, as api-keys.json): what `revoke` and a later `give` start from. The proxy gets the logins
    from the supervisor."""
    directory = record.get("directory")
    return Path(directory) / GIT_LOGINS_FILE if isinstance(directory, str) and directory else None


def proxy_git_logins(record):
    """[{"url", "user", "host", "port", "loopback", "token"}] of the Git logins the run's proxy was given during
    the run."""
    path = proxy_git_file(record)
    try:
        data = json.loads(path.read_text()) if path else {}
    except (OSError, ValueError, RecursionError):
        return []
    logins = data.get("logins") if isinstance(data, dict) else None
    return [entry for entry in logins if isinstance(entry, dict) and isinstance(entry.get("url"), str)] \
        if isinstance(logins, list) else []


def git_logins(record):
    """[{"url", "user", "token", "where"}] of every Git login given during the run: "where" is "proxy" (the run's
    connection proxy logs in on the wire: no token in the sandbox) or "sandbox" (the session directory's file for
    the sandbox's Git helper, which the agent can read: only where the proxy cannot log in)."""
    return [{**entry, "where": "proxy"} for entry in proxy_git_logins(record)] + \
        [{**entry, "where": "sandbox"} for entry in sandbox_git_logins(record)]


def proxy_login_refusal(record, credential):
    """Why the run's connection proxy cannot log in to CREDENTIAL's server with a login given now (None: it can):
    the run has no proxy, was started by a sandbox-ai whose supervisor hands no login to it, or does not open that
    server's requests (--no-inspect)."""
    l = launcher()
    if not record.get("proxy"):
        return "it runs without the connection proxy (--no-proxy)"
    if not record.get("proxy_git_logins") or proxy_git_file(record) is None:
        return "it was started by an older sandbox-ai, whose proxy takes no login during the run"
    if not credential["loopback"] and any(l.host_matches_any(credential["host"], value)
                                          for value in record.get("no_inspect") or []):
        return f"it was started with --no-inspect {credential['host']}: its proxy does not open that server's requests"
    return None


@contextlib.contextmanager
def git_logins_lock(record):
    """The run's lock for the Git logins its proxy was given (read, give and keep as one step)."""
    fd = os.open(Path(record["directory"]) / "git-logins.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def write_proxy_git_logins(record, entries, options=()):
    """Give the run's proxy ENTRIES (the whole list of the logins given during the run) through its supervisor
    (control op "git-logins": the proxy runs as a user of its own, which reads them in its run directory - no token
    enters the sandbox), then keep the list here: 0600, written whole and renamed into place. Both go when the run
    ends. OPTIONS: the --git-token-* options of this command (the supervisor holds them to the policy too)."""
    path = proxy_git_file(record)
    if path is None or not ours(path.parent):
        raise ValueError("the run's directory is gone or not yours")
    try:
        ask(record["directory"], {"op": "git-logins", "options": sorted(options), "git_logins": [
            {key: entry[key] for key in ("host", "port", "user", "loopback", "token")} for entry in entries]})
    except ValueError as exc:
        if "op" in str(exc) and "allow" in str(exc):  # a supervisor that knows no "git-logins"
            raise ValueError(f"{launcher().printable(record.get('run', '?'))} takes no Git login for its proxy during "
                             "the run: it was started by an older sandbox-ai; start it again, or give the login "
                             "into the sandbox (--git-token-in-sandbox: the agent can read the token)") from None
        raise
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{os.urandom(4).hex()}")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump({"version": 1, "logins": entries}, stream)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def write_git_logins(record, logins):
    """Replace the Git logins given INTO THE SANDBOX with LOGINS: a file of yours (0600) in the run's session
    directory, written whole and renamed into place, so the sandbox's helper never reads half of it. The agent can
    read it: only for a run whose proxy cannot log in, and only when the human said so (--git-token-in-sandbox). The
    session directory goes when the run ends, and the logins with it."""
    directory = Path(record["session_dir"])
    if not ours(directory):
        raise ValueError(f"the run's session directory {directory} is gone or not yours")
    target = directory / launcher().RUNTIME_GIT_TOKENS
    temporary = directory / f".{launcher().RUNTIME_GIT_TOKENS}.{os.getpid()}-{os.urandom(4).hex()}"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump({"version": 1, "logins": logins}, stream)
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def secret_env_module():
    """secret_env_live.py (the secrets given as variables while a sandbox runs), loaded by path once."""
    loaded = sys.modules.get("sandbox_ai_secret_env_live")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_secret_env_live", HERE / "secret_env_live.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_secret_env_live", loaded)
    return loaded


def register_sandbox_logins(record, asker=None):
    """The Git logins given INTO the sandbox (its agent can read their tokens) and the secrets given as variables
    (secrets give --env) registered with the run's secret
    guard: the whole list, through the supervisor (control op "secret-values"), so that the proxy reports - or, where
    the run says so, holds - such a token on its way to another host than its own. True if the run took them; False
    for a run without the connection proxy or of a sandbox-ai older than the secret guard (nothing looks there).
    No token is printed or kept anywhere else for it."""
    guard = launcher().load_secret_guard_module()
    values = []
    for entry in sandbox_git_logins(record):
        host = (urllib.parse.urlsplit(entry["url"]).hostname or "").lower()
        value = guard.value_entry(f"git-login:{host}", f"the Git login for {host} (given into the sandbox)",
                                  entry.get("token"), guard.server_hosts(host)) if host else None
        if value is not None:
            values.append(value)
    # The secrets given as variables while it runs (sandbox-ai secrets give RUN NAME --env, secret_env_live.py): as a
    # start registers --secret-env, for the hosts the variable's name is at home on; a revoked one stays registered.
    for entry in secret_env_module().given(record):
        value = guard.value_entry(f"env:{entry['name']}", f"the value of {entry['name']} (secrets give --env)",
                                  entry["value"], guard.env_hosts(entry["name"]))
        if value is not None and all(item["id"] != value["id"] or item["value"] != value["value"] for item in values):
            values.append(value)
    try:
        (asker or ask)(record["directory"], {"op": "secret-values", "values": guard.added_entries(values)})
    except (ValueError, KeyError):
        return False
    return True


def api_keys_file(record):
    """The run's list of the API keys given during the run, on the host (its run directory: yours, hidden from the
    agent): what `revoke` and a later `allow` start from. The proxy gets the keys from the supervisor."""
    directory = record.get("directory")
    return Path(directory) / "api-keys.json" if isinstance(directory, str) and directory else None


def added_api_keys(record):
    """[{host, port, name, placeholder, key}] given during the run."""
    path = api_keys_file(record)
    try:
        data = json.loads(path.read_text()) if path else {}
    except (OSError, ValueError, RecursionError):
        return []
    entries = data.get("api_keys") if isinstance(data, dict) else None
    return [e for e in entries if isinstance(e, dict) and isinstance(e.get("name"), str)] \
        if isinstance(entries, list) else []


@contextlib.contextmanager
def api_keys_lock(record):
    """The run's lock for its API keys (a file of its own: hosts_lock is taken inside the network change)."""
    fd = os.open(Path(record["directory"]) / "api-keys.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def restart_refusal(message, record, options):
    """The refusal MESSAGE whose fix is a new start of the run RECORD with the start OPTIONS (what this command would
    have given it during the run): its .restart - the words after sandbox-ai, `resume START --restart OPTIONS` - which
    net's main offers on a terminal (fixes.restart_offered: asked once, the start run right here); round 9: "start it
    again with ..." was only named. No .restart for a run of no kept start."""
    error = ValueError(message)
    start = record.get("start") or record.get("name") if isinstance(record, dict) else None
    if isinstance(start, str) and start and options:
        error.restart = ["resume", start, "--restart", *[str(word) for word in options]]
    return error


def write_api_keys(record, entries):
    """Give the run's proxy ENTRIES (the whole list) through its supervisor (control op "api-keys": the proxy runs
    as a user of its own, which reads them in its run directory), then keep the list here: 0600, written whole and
    renamed into place. Both go when the run ends."""
    path = api_keys_file(record)
    if path is None or not ours(path.parent):
        raise ValueError("the run's directory is gone or not yours")
    try:  # (the name of each key's secret stays here: the proxy gets what it puts in, no more)
        ask(record["directory"], {"op": "api-keys", "api_keys": [{k: v for k, v in entry.items() if k != "secret"}
                                                                 for entry in entries]})
    except ValueError as exc:
        if "op" in str(exc) and "allow" in str(exc):  # a supervisor before 0.1.92 knows no "api-keys"
            raise restart_refusal(f"{launcher().printable(record.get('run', '?'))} takes no API key during the run: "
                                  "it was started by a sandbox-ai older than 0.1.92; start it again with --api-key",
                                  record, [word for entry in entries if isinstance(entry, dict) for word in (
                                      "--api-key", "=".join(str(entry[key]) for key in ("host", "name", "secret")
                                                            if entry.get(key)))]) from None
        raise
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{os.urandom(4).hex()}")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump({"version": 1, "api_keys": entries}, stream)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def api_key_requests(args, record):
    """[(host, NAME, SECRET)] of --api-key, checked as a start checks them: well-formed, not a variable of the
    sandbox's own, the policy's forbid, a run whose proxy takes keys during the run. For revoke only NAME counts."""
    l = launcher()
    if "--api-key" in (l.load_policy().get("forbid") or []):
        raise ValueError("--api-key is forbidden by the administrator's policy")
    if args.command == "revoke":
        names = [value.split("=")[1] if "=" in value else value for value in args.api_key]
        given = {entry["name"] for entry in added_api_keys(record)}
        missing = [name for name in names if name not in given]
        if missing:
            raise ValueError(f"no API key {', '.join(missing)} was given during this run")
        return [(None, name, None) for name in names]
    keys = l.api_key_values(argparse.Namespace(api_key=args.api_key))
    run = l.printable(record.get("run", args.run))
    again = [word for value in args.api_key for word in ("--api-key", value)]
    if not record.get("proxy") or api_keys_file(record) is None:
        raise restart_refusal(f"{run} takes no API key during the run: it runs without the connection proxy (which "
                              "puts keys in on the wire); start it again with --api-key", record, again)
    version = re.findall(r"\d+", str(record.get("version") or "0"))
    if tuple(int(v) for v in version[:3]) < (0, 1, 92):
        # Refused before anything changes (its supervisor knows no "api-keys"; the host would be opened for nothing).
        raise restart_refusal(f"{run} takes no API key during the run: it was started by a sandbox-ai older than "
                              "0.1.92; start it again with --api-key", record, again)
    uninspected = [host for host, _, _ in keys
                   if any(l.host_matches_any(host, value) for value in record.get("no_inspect") or [])]
    if uninspected:
        raise ValueError(f"--api-key: {run} was started with --no-inspect {uninspected[0]}: the proxy does not open its "
                         "requests, so a key would never be put in")
    names = [name for _, name, _ in keys]
    for _, name, _ in keys:
        if names.count(name) > 1:
            raise ValueError(f"--api-key: the variable {name} is given twice")
        if name in l.SANDBOX_OWNED:
            raise ValueError(f"Sandbox-owned variable cannot be overridden: {name}")
    return keys


def git_requests(args):
    """[(kind, credential)] of the --git-token-* options (credential: launcher().git_token_credential)."""
    found = []
    for kind in GIT_KINDS:
        for value in getattr(args, f"git_token_{kind}", None) or []:
            found.append((kind, launcher().git_token_credential(value, kind)))
    urls = [credential["url"] for _, credential in found]
    duplicate = next((url for url in urls if urls.count(url) > 1), None)
    if duplicate:
        raise ValueError(f"{duplicate} is given twice")
    return found


def named_token_files(values):
    """The --git-token-file values (URL=FILE) with FILE as the file it names from here: a relative path is this
    command's, and what is said ("start with: ...") and kept (--keep, the project file) is read by a start in
    another directory. A path with ~ stays (the start expands it)."""
    found = []
    for value in values or []:
        url, sep, file = str(value).partition("=")
        if sep and file and not file.startswith("~") and not os.path.isabs(file):
            file = os.path.abspath(file)
        found.append(f"{url}{sep}{file}")
    return found


def run_trees(record):
    """The host folders the agent of the run RECORD can write, as its start recorded them (run.json
    "workspace_checks": its workspaces, rw mounts and HOME) and as they were added since (workspace add)."""
    checks = record.get("workspace_checks") if isinstance(record.get("workspace_checks"), dict) else {}
    found = [entry.get("host") for entry in checks.get("workspaces") or [] if isinstance(entry, dict)]
    found += list(checks.get("trees") or [])
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        found += [entry.get("host") for entry in load_workspaces_module().added_workspaces(record)]
    return [Path(tree) for tree in dict.fromkeys(found) if isinstance(tree, str) and os.path.isabs(tree)]


def check_token_file(record, path):
    """A --git-token-file given during the run, held as a start holds it (the launcher's check_host_source): on a
    way through a link in a folder a sandbox could write it is refused (an agent may have planted the link, and the
    file it leads to would be read and written into the sandbox's git-tokens.json); inside a folder the agent can
    change it is given, with the start's warning."""
    l = launcher()
    trees = list(dict.fromkeys([*run_trees(record), *l.exposed_before()]))
    l.check_host_source(None, path, "--git-token-file", trees)


def git_network(args, logins):
    """Open what each login's server needs, as at the start: github.com its host set, another HTTPS server its name
    (TCP/443; another port needs --allow-tcp). A server on the host's loopback is reached only if the run forwards
    its port (--allow-host-port at the start): notes for those."""
    notes = []
    for _, credential in logins:
        if credential["loopback"]:
            if credential["port"] not in (getattr(args, "allow_host_port", None) or []) and \
                    isinstance(getattr(args, "allow_host_port", None), list) and fixes_module().choice_asked(
                        f"{credential['url']} is on the host's loopback: relay its port {credential['port']} to the "
                        "sandbox too (--allow-host-port)"):
                args.allow_host_port.append(credential["port"])  # (round 9: what the note named, done here)
            elif credential["port"] not in (getattr(args, "allow_host_port", None) or []):
                notes.append(f"{credential['url']} is on the host's loopback: the sandbox reaches it if it was started "
                             f"with --allow-host-port {credential['port']} (or a login for it), or relay it now: "
                             f"sandbox-ai net allow --allow-host-port {credential['port']}")
        elif credential["url"] == "https://github.com":
            if "github" not in args.presets:
                args.presets.append("github")
        elif credential["port"] != 443:
            notes.append(f"{credential['url']}: port {credential['port']} needs --allow-tcp as well")
        elif credential["host"] not in args.allow_host:
            args.allow_host.append(credential["host"])
    return notes


def remembered(record):
    """{host: {"addresses": [...], "lines": [[address, host], ...]}} of the names allowed during the run;
    "lines" are the /etc/hosts entries this command added (not those the sandbox started with)."""
    try:
        data = json.loads((Path(record["directory"]) / "names.json").read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def update_hosts(record, names, remove=()):
    """Add NAMES ({host: addresses}) to the sandbox's /etc/hosts and drop what was added for the hosts in
    REMOVE; the file is changed in place, so the sandbox sees it at once. Under the run's lock: answers to lookups
    below a wildcard arrive in threads of their own, beside `net allow`."""
    with hosts_lock(record):
        return update_hosts_locked(record, names, remove)


@contextlib.contextmanager
def hosts_lock(record):
    fd = os.open(Path(record["directory"]) / "names.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def update_hosts_locked(record, names, remove=()):
    """update_hosts under its lock. On a full disk (ENOSPC, a quota) nothing is half done: names.json - what lets a
    name be taken back - is replaced whole, before the hosts file with what is added and after it without what is
    dropped, and the hosts file gets its room first (reserve_room: a cut last line pinned a shortened name)."""
    hosts_file = Path(record["session_dir"]) / "hosts"
    names_file = Path(record["directory"]) / "names.json"
    added = remembered(record)
    kept = json.loads(json.dumps(added))  # (what it was: the removed ones still in it until the hosts file is done)
    dropped = {tuple(line) for host in remove for line in added.pop(host, {}).get("lines", [])}
    lines = [line for line in hosts_file.read_text().splitlines() if tuple(line.split()[:2]) not in dropped]
    known = {tuple(line.split()[:2]) for line in lines}
    for host, addresses in names.items():
        entry = added.setdefault(host, {"addresses": [], "lines": []})
        # A name allowed again may have new addresses: all of them are kept.
        entry["addresses"] = sorted(set(entry["addresses"]) | set(addresses))
        for address in addresses:
            if (address, host) not in known:
                lines.append(f"{address} {host}")
                known.add((address, host))
                entry["lines"].append([address, host])
                kept.setdefault(host, {"addresses": [], "lines": []})["lines"].append([address, host])
    original = remembered(record) if names else None
    if names:  # (recorded before it is there: a name in the hosts file can always be taken back by name)
        kept.update({host: {**kept.get(host, {"lines": []}), "addresses": added[host]["addresses"]} for host in names
                     if host in added})  # (a name whose addresses the file has already: no line of its own)
        replace_json(names_file, kept)
    try:
        rewrite_in_place(hosts_file, ("\n".join(lines) + "\n").encode())  # (bound to the sandbox's /etc/hosts)
    except OSError:
        if original is not None:  # (not added after all: its record as it was - where that fits)
            with contextlib.suppress(OSError):
                replace_json(names_file, original)
        raise
    replace_json(names_file, added)
    return added


def replace_json(target, value):
    """VALUE as JSON into TARGET, replaced whole (a temporary file beside it, removed when it fails)."""
    import tempfile
    fd, temporary = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps(value))
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def rewrite_in_place(path, content):
    """PATH's content CONTENT, in the same file (a bind mount sees it at once), never cut short: its room is taken
    first (posix_fallocate - a full disk fails there, with nothing changed); a write that fails after all puts back
    what was there (which fits)."""
    fd = os.open(path, os.O_RDWR | getattr(os, "O_CLOEXEC", 0))
    try:
        old = b""
        while True:
            chunk = os.pread(fd, 1 << 16, len(old))
            if not chunk:
                break
            old += chunk
        reserve_room(fd, len(content))
        try:
            write_at(fd, content)
            os.ftruncate(fd, len(content))
        except OSError:
            with contextlib.suppress(OSError):
                write_at(fd, old)
                os.ftruncate(fd, len(old))
            raise
    finally:
        os.close(fd)


def reserve_room(fd, size):
    """SIZE bytes of the file FD allocated now: ENOSPC or a quota raises before anything is written; a file system
    (or system: macOS) without fallocate is written as before."""
    import errno
    allocate = getattr(os, "posix_fallocate", None)
    if allocate is None or size <= 0:
        return
    try:
        allocate(fd, 0, size)
    except OSError as exc:
        if exc.errno in (errno.ENOSPC, errno.EDQUOT):
            raise
    except ValueError:
        pass


def write_at(fd, content):
    done = 0
    while done < len(content):
        done += os.pwrite(fd, content[done:], done)


def bare(net):
    """An address without its /32 or /128; other networks stay CIDR."""
    try:
        network = ipaddress.ip_network(net, strict=False)
    except ValueError:
        return str(net)
    return str(network.network_address) if network.prefixlen == network.max_prefixlen else str(network)


def address_sort(value):
    try:
        network = ipaddress.ip_network(value, strict=False)
        return (network.version, network.network_address.packed, network.prefixlen)
    except ValueError:
        return (9, str(value).encode(), 0)


def tainted_text(state):
    """One line about a taint state: since when, from where."""
    if not isinstance(state, dict) or not state.get("tainted"):
        return "not tainted"
    source = state.get("source") if isinstance(state.get("source"), dict) else {}
    rule = f", rule {source['rule']} of {source.get('ruleset', '?')}" if source.get("rule") else ""
    more = int(state.get("sources", 1)) - 1 if isinstance(state.get("sources"), int) else 0
    return f"tainted since {state.get('since', '?')} by {source.get('what', '?')}{rule}" + \
        (f" (and {more} later source{'s' if more != 1 else ''})" if more > 0 else "")


REACH_KINDS = {"preset": "HTTPS", "https": "HTTPS", "wildcard": "HTTPS *.", "tcp": "TCP", "udp": "UDP (relayed, recorded)",
               "network": "all ports",
               "host-port": "host port", "dns": "DNS", "everything": "everything", "nothing": "nothing"}


def unresolved_mark(value):
    """How a name that did not resolve at the start is marked (VALUE: its {"error", "text"}): "not resolved yet" -
    it is looked up when the agent asks for it - or "does not exist" (NXDOMAIN: not looked up again in the run)."""
    return "does not exist" if isinstance(value, dict) and value.get("error") == "no_name" else "not resolved yet"


def resolved_since(started, names):
    """STARTED (run.json "reach") without the marks of names that did not resolve at the start but are pinned now
    (NAMES: what was allowed during the run - the lookup the agent asked for, answered on the host)."""
    if not isinstance(started, list):
        return started
    pinned = {str(name) for name, entry in (names or {}).items() if isinstance(entry, dict) and entry.get("addresses")}
    fresh = []
    for entry in started:
        if isinstance(entry, dict) and entry.get("unresolved"):
            entry = dict(entry)
            marks = entry["unresolved"]
            if entry.get("kind") == "https":
                if entry.get("what") in pinned:
                    entry.pop("unresolved")
            elif isinstance(marks, dict):
                left = {host: value for host, value in marks.items() if host not in pinned}
                if left:
                    entry["unresolved"] = left
                else:
                    entry.pop("unresolved")
        fresh.append(entry)
    return fresh


def started_rows(started):
    """The rows of what a run may reach from its start (run.json "reach", agent_sandbox.reach): KIND, SOURCE, HOLDS
    FOR, WHAT - a preset or the provider's hosts as its name and the names it opens; a name that did not resolve at
    the start marked (unresolved_mark)."""
    l, rows = launcher(), []
    for entry in started:
        if not isinstance(entry, dict):
            continue
        what = str(entry.get("what") or "")
        hosts = [str(h) for h in entry.get("hosts") or [] if isinstance(h, str)]
        marks = entry.get("unresolved")
        if isinstance(marks, dict) and entry.get("kind") == "https" and "error" in marks:
            what = f"{what} ({unresolved_mark(marks)})"
        elif isinstance(marks, dict):
            hosts = [f"{host} ({unresolved_mark(marks[host])})" if host in marks else host for host in hosts]
        if entry.get("source") == "provider":
            what = ", ".join(hosts)
        elif hosts:
            what = f"{what}: {', '.join(hosts)}"
        rows.append([REACH_KINDS.get(entry.get("kind"), str(entry.get("kind"))), l.printable(l.reach_source_text(entry)),
                     str(entry.get("scope") or "this start"), l.printable(what)])
    return rows


TITLE_OF = {"host": "host", "domain": "domain", "address": "address", "network": "network", "host-port": "host port",
            "dns": "DNS", "tls": "TLS exception", "decision": "decision", "pentest": "security test setting",
            "preset": "preset"}  # (what kept_always.TITLES says)


def run_kept(record):
    """What was kept 'always' for the project of the run RECORD and whether it has it (kept_always.of_run), for `net
    show`; [] where it cannot be read (never a reason to refuse the listing)."""
    try:
        L = launcher()
        return L.load_kept_module().of_run(L.launcher_namespace(), record)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, SystemExit):
        return []


def host_kinds_of(hosts):
    """{NAME: {"category", "service"}} for the names among HOSTS that sandbox/host_kinds.json knows - what each is
    (telemetry, ads, ...), a label beside it in what a run may reach; nothing reads it for a decision. {} where the
    runtime has no such list."""
    found = {}
    try:
        runtime = launcher().RUNTIME
        for host in hosts:
            kind = runtime.host_kind(str(host).removeprefix("*.")) if isinstance(host, str) else None
            if kind:
                found[host] = kind
    except Exception:  # noqa: BLE001 - a label is never worth a failure of what it labels
        return {}
    return found


def kind_tag_of(kinds, name):
    """" [telemetry (Sentry)]" after NAME where KINDS (host_kinds_of) knows what it is, else ""."""
    label = launcher().RUNTIME.kind_label(kinds.get(name)) if kinds.get(name) else ""
    return f" [{printable(label)}]" if label else ""


# How an address became a followed name's (runtime FOLLOW_PROOFS), as net show says it.
FOLLOW_PROOF_TEXT = {"pinned": "pinned", "stub": "its DNS answer", "resolver": "this computer's resolver"}


def followed_rows(value):
    """The supervisor's "follow" (NameFollow.shown) as checked rows: [{"name", "ports", "explicit", "pinned",
    "followed": [{"address", "proof"}]}]; anything malformed left out (an older supervisor sends none)."""
    rows = []
    for entry in value if isinstance(value, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        rows.append({"name": entry["name"], "ports": [p for p in entry.get("ports") or [] if isinstance(p, int)],
                     "explicit": entry.get("explicit") is True,
                     "pinned": [str(a) for a in entry.get("pinned") or [] if isinstance(a, str)],
                     "followed": [{"address": str(f["address"]), "proof": str(f.get("proof") or "")}
                                  for f in entry.get("followed") or [] if isinstance(f, dict) and f.get("address")]})
    return rows

def show(result, out=print, names=None, run=None, as_json=False, logins=(), wildcards=(), api_keys=(), title=None,
         hints=True, started=None, mode=None, from_questions=None, added_wildcards=None, variables=(), kept=()):
    """What the run may reach and why: STARTED (run.json "reach": what its start opened, each with its source; None
    for a run of an older sandbox-ai, which did not record it), then what was allowed during the run, grouped by
    kind; HTTPS addresses under the names they were allowed for (from `net allow --allow-host`, presets and approved
    lookups; never looked up anew: a name the agent chose may carry data). HINTS: how to lift the cut, untaint and
    take back (not for an orphaned run: refused). FROM_QUESTIONS (approvals.released_from_questions): what was released
    from a question's right-click menu (a name; a domain and its *.DOMAIN), said so. ADDED_WILDCARDS: the wildcards
    added during the run (net revoke takes them back), for --json. VARIABLES (given_variables): the secrets given as
    variables while it runs, by name. KEPT (run_kept): what was kept "always" for the project and whether this run has
    it."""
    names = names or {}
    from_questions = from_questions or {}
    started = resolved_since(started, names)  # a name pinned since its start: no longer marked
    by_address = {}
    for host, entry in names.items():
        for address in entry.get("addresses", []) if isinstance(entry, dict) else []:
            by_address.setdefault(bare(address), set()).add(host)
    nets = sorted({bare(n) for n in result.get("nets", [])}, key=address_sort)
    https = sorted({bare(n) for n in result.get("https", [])}, key=address_sort)
    tcp = sorted({(bare(a), int(p)) for a, p in result.get("tcp", [])}, key=lambda ap: (address_sort(ap[0]), ap[1]))
    # (UDP targets of the run: through the proxy's UDP relay, each datagram recorded - --allow-udp)
    udp = sorted({(bare(a), int(p)) for a, p in result.get("udp", []) or []}, key=lambda ap: (address_sort(ap[0]), ap[1]))
    dns = sorted({bare(n) for n in result.get("dns", [])}, key=address_sort)
    relayed = sorted({int(p) for p in result.get("host_ports", []) if isinstance(p, int)})
    taint = result.get("taint") if isinstance(result.get("taint"), dict) else None
    pause = result.get("privacy_pause") if isinstance(result.get("privacy_pause"), dict) else None
    # whose HTTPS and HTTP the proxy reads the name of first (net peek; none: --address-by-name ask, an older run)
    peek = {k: v for k, v in result["peek"].items() if k in ("agent", "artex") and isinstance(v, bool)} \
        if isinstance(result.get("peek"), dict) else None
    # The decisions per kind of question that pass or refuse without a question (--decide, approvals kinds).
    decide = {str(k): str(v) for k, v in (result.get("decide") or {}).items() if isinstance(v, str)} \
        if isinstance(result.get("decide"), dict) else None
    git = [shown_login(entry) for entry in logins]  # never the token
    keys = [{"name": e.get("name"), "host": e.get("host"), "port": e.get("port"), "placeholder": e.get("placeholder"),
             "secret": e.get("secret")} for e in api_keys]  # never the key
    cut = cut_label(result.get("cut"))
    risky = shared_of(wildcards)  # below a shared service: anyone can rent a name there (marked as a risk)
    # Opened because a name released for the run proved to be served there (address_by_name): listed apart, never
    # among what you released.
    by_name = [{"address": bare(e["address"]), "port": int(e["port"]),
                "names": [str(n) for n in e.get("names", []) if isinstance(n, str)]}
               for e in result.get("by_name", []) or [] if isinstance(e, dict) and e.get("address") and
               isinstance(e.get("port"), int)]
    # (a name `net allow` pinned just now: the supervisor answered before /etc/hosts had it)
    follow = [{**e, "pinned": e["pinned"] or sorted(str(a) for a in (names.get(e["name"]) or {}).get("addresses", []))}
              if isinstance(names.get(e["name"]), dict) else e for e in followed_rows(result.get("follow"))]
    tls = result.get("tls") if isinstance(result.get("tls"), dict) else None
    kinds = host_kinds_of({*(h for hosts in by_address.values() for h in hosts), *wildcards,
                           *(n for e in by_name for n in e["names"]),
                           *(v for v in from_questions if isinstance(v, str))})
    if as_json:
        out(json.dumps({"run": run, "cut": cut, "all_ports": nets, "dns": dns,
                        **({"kinds": kinds} if kinds else {}),
                        **({"tls": {"no_inspect": [str(h) for h in tls.get("no_inspect") or []],
                                    "upstream_ca": [str(h) for h in tls.get("upstream_ca") or []]}} if tls else {}),
                        # the security mode now, and the one of its start (sandbox-ai mode changes it while it runs)
                        **({"mode": {key: mode.get(key) for key in ("name", "started", "changed", "restart")
                                     if mode.get(key) is not None}} if isinstance(mode, dict) and mode.get("name")
                           else {}),
                        **({"started": [e for e in started if isinstance(e, dict)]} if isinstance(started, list) else {}),
                        **({"taint": taint} if taint is not None else {}),
                        **({"privacy_pause": pause} if pause is not None else {}),
                        **({"peek": peek} if peek is not None else {}),
                        **({"decide": decide} if decide else {}),
                        "host_wildcards": list(wildcards),
                        **({"shared_wildcards": risky} if risky else {}),
                        **({"added_wildcards": list(added_wildcards)} if added_wildcards else {}),
                        **({"from_questions": from_questions} if from_questions else {}),
                        "git": git, "api_keys": keys, **({"variables": list(variables)} if variables else {}),
                        **({"kept": list(kept)} if kept else {}),
                        "host_ports": relayed,
                        "https": [{"address": a, "names": sorted(by_address.get(a, []))} for a in https],
                        "tcp": [{"address": a, "port": p, "names": sorted(by_address.get(a, []))} for a, p in tcp],
                        **({"udp": [{"address": a, "port": p} for a, p in udp]} if udp else {}),
                        "by_name": by_name, **({"follow": follow} if follow else {})},
                       indent=2))
        return
    t = textout()
    if isinstance(mode, dict) and mode.get("name"):
        changed = isinstance(mode.get("started"), str) and mode["started"] != mode["name"]
        out(t.style(f"  security mode: {mode_text({'mode': mode}, long=True)}", "warn" if changed else "muted"))
        if changed and hints:  # what the table below lists is the start's: the mode now may have taken of it
            out(t.style("  what its start opened (below) holds as far as the mode now allows it: sandbox-ai mode "
                        f"{printable(run) if run else '[RUN]'} {printable(str(mode['name']))} --dry-run says what "
                        "it closes", "muted"))
        out("")
    if cut:
        out(t.style(f"  kill switch: {cut}: {'; '.join(CUT_TEXT[part] for part in cut.split('+'))}", "warn"))
        if hints:
            out(t.style(f"  lift it: sandbox-ai net cut {printable(run) if run else '[RUN]'} off", "muted"))
        out("")
    if taint is not None:
        line = printable(tainted_text(taint))
        out(t.style(f"  untrusted content: {line}", "warn" if taint.get("tainted") else "muted"))
        if taint.get("tainted") and hints:
            out(t.style(f"  take it back: sandbox-ai net untaint {printable(run) if run else '[RUN]'}", "muted"))
        out("")
    if decide:
        out(t.style("  decided without a question: " + ", ".join(f"{printable(k)}={printable(v)}"
                                                                  for k, v in decide.items()), "warn"))
        if hints:
            out(t.style("  every one is recorded; change it: sandbox-ai approvals kinds "
                        f"{printable(run) if run else '[RUN]'} CATEGORY=ask (proxy-requests, relays, exfil: =deny; "
                        "embedded-urls: =report; test-actions: =none)", "muted"))
            attack = ("xss", "sqli", "path-traversal", "command-injection", "destructive-http", "destructive-sql")
            if any(str(k).partition("@")[0].partition(":")[0] in attack or (str(k).partition("@")[0] == "test-actions" and any(
                    item in str(v).split(",") or v == "all" for item in attack)) for k, v in decide.items()):
                out(t.style("  the security test patterns (xss, sqli, destructive-sql ...) named here are looked for in the "
                            "agent's requests; sandbox-ai approvals kinds "
                            f"{printable(run) if run else '[RUN]'} KIND=default stops that, KIND@HOST=allow lets it pass",
                            "muted"))
        out("")
    if tls:
        out(t.style("  TLS settings of this run: " + "; ".join(part for part in (
            f"passes unopened: {printable(', '.join(map(str, tls.get('no_inspect') or [])))}" if tls.get("no_inspect") else "",
            f"CA of yours checked for: {printable(', '.join(map(str, tls.get('upstream_ca') or [])))}"
            if tls.get("upstream_ca") else "") if part), "warn"))
        if hints:
            out(t.style(f"  take them back: sandbox-ai net revoke {printable(run) if run else '[RUN]'} --no-inspect HOST "
                        "--upstream-ca HOST", "muted"))
        out("")
    if pause is not None:
        out(t.style(f"  writes paused by the privacy check until {printable(str(pause.get('until', '?')))}: writes "
                    "or pushes refused in a row; every write and push it covers is refused until then", "warn"))
        if hints:
            out(t.style(f"  lift it: sandbox-ai net resume-writes {printable(run) if run else '[RUN]'}", "muted"))
        out("")
    if peek:
        out(t.style("  the name before the question: " + ", ".join(
            f"{'ARTEX' if part == 'artex' else part} {'on' if on else 'off'}" for part, on in peek.items()), "muted"))
        out("")
    total = len(nets) + len(https) + len(tcp) + len(udp) + len(dns) + len(relayed)
    if isinstance(started, list):
        t.section(f"{title or (printable(run) if run else 'this sandbox')}: what it may reach from its start", out,
                  note="each with its source; the administrator's policy, the security mode and the kill switch "
                       "can only narrow it")
        t.table(["KIND", "SOURCE", "HOLDS FOR", "WHAT"], started_rows(started), out,
                empty="nothing: no network (or nothing it was started with)")
        out("")
    if kept:
        t.section("Kept 'always' for this project", out,
                  note="its project file (net allow --keep, Allow always) and approved.json; a start that reads no "
                       "project file (--no-config, another --config, --last-config) lacks the file's: --take-kept")
        t.table(["WHAT", "KEPT IN", "THIS RUN", "WHY NOT"],
                [[f"{TITLE_OF.get(item['kind'], item['kind'])} {printable(str(item['value']))}", item["source"],
                  "yes" if item.get("has") else "no" if item.get("has") is False else "unknown",
                  printable(item.get("why") or "-")] for item in kept], out)
        out("")
    if git:
        t.section("Git logins added during this run", out,
                  note="its proxy logs in on the wire; a token \"in the sandbox\" is readable by the agent")
        t.table(["SERVER", "USER", "TOKEN"], [[printable(entry["url"]), printable(str(entry.get("user") or "")),
                                                "in the sandbox" if entry.get("in_sandbox") else "with the proxy"]
                                               for entry in git], out)
        out("")
    if keys:
        t.section("API keys given during this run", out,
                  note="the proxy puts each in on the wire for HTTPS requests to its host; the agent sends the "
                       "placeholder")
        t.table(["VARIABLE", "HOST", "SECRET"], [[printable(str(e["name"])), printable(str(e["host"] or "")),
                                                   printable(str(e.get("secret") or "-"))] for e in keys], out)
        out("")
    if variables:
        t.section("Variables given during this run", out,
                  note="secrets given to its new shells as environment variables (the agent can read them); "
                       f"sandbox-ai secrets revoke {printable(run) if run else '[RUN]'} NAME takes one back")
        t.table(["VARIABLE", "SECRET"], [[printable(str(e["name"])), printable(str(e.get("secret") or "-"))]
                                         for e in variables], out)
        out("")
    if wildcards:
        t.section("Host wildcards", out, note="every name below them is opened as it is looked up")
        if risky:  # the risk you confirmed, said again wherever the run's wildcards are shown
            t.table(["WILDCARD", "RISK"], [[printable(w), f"below the shared service {printable(risky[w])}: any "
                                            "server anyone rents there" if w in risky else "-"] for w in wildcards],
                    out)
        else:
            t.table(["WILDCARD"], [[printable(w) + kind_tag_of(kinds, w)] for w in wildcards], out)
        out("")
    if from_questions:
        t.section("Released from a question", out, note="its right-click menu (approvals allow ID --name, --domain); "
                                                         "sandbox-ai net revoke takes it back")
        t.table(["RELEASED", "QUESTION", "HOLDS FOR"],
                [[f"{printable(entry['domain'])} and below" if entry.get("domain") else printable(value),
                  printable(str(entry.get("question", "?"))),
                  "always (the project file)" if entry.get("scope") == "always" and entry.get("domain") else
                  "always (approved.json)" if entry.get("scope") == "always" else "this run"]
                 for value, entry in from_questions.items() if not value.startswith("*.")], out)
        out("")
    if follow:
        t.section("Names that follow their addresses", out,
                  note="every address a name you allowed points to opens on its ports (private ones only for a name "
                       "you gave yourself); taken back with the name; off: --address-by-name verified")
        t.table(["NAME", "PORTS", "ADDRESSES"],
                [[printable(e["name"]) + kind_tag_of(kinds, e["name"]), ", ".join(map(str, e["ports"])) or "-",
                  "\u2192 " + (", ".join([*e["pinned"], *(f"{f['address']} ({FOLLOW_PROOF_TEXT.get(f['proof'], 'followed')})"
                                                          for f in e["followed"])]) or "none yet") + ", followed"]
                 for e in follow], out)
        out("")
    if by_name:
        t.section("Passed by name (not released by you)", out,
                  note="addresses of a released name that proved to be it (its certificate, or the host's resolver); "
                       "each connection there proves its name again; off: --address-by-name ask")
        t.table(["ADDRESS", "PORT", "NAME"], [[printable(e["address"]), str(e["port"]),
                                              ", ".join(printable(n) + kind_tag_of(kinds, n) for n in e["names"])]
                                             for e in by_name], out)
        out("")
    t.section(f"{title or (printable(run) if run else 'this sandbox')}: allowed during this run", out,
              note=f"{total} destination{'s' if total != 1 else ''}, added with `sandbox-ai net allow` or approvals")
    if not total:
        out("  nothing beyond its start options")
        if started is None:
            out(t.style("  its start's own allowances are not recorded: it was started by an older sandbox-ai (its "
                        "start command names them)", "muted"))
        return
    if https:
        out("")
        t.section("HTTPS (TCP 443)", out)
        groups = {}
        for address in https:
            key = ", ".join(sorted(printable(h) + kind_tag_of(kinds, h) for h in by_address.get(address, []))) or "(no name)"
            groups.setdefault(key, []).append(address)
        rows = []
        for key in sorted(groups, key=lambda k: (k == "(no name)", k)):
            v4 = [a for a in groups[key] if ":" not in a]
            v6 = [a for a in groups[key] if ":" in a]
            rows.append([key, str(len(v4)), str(len(v6)), "  ".join(v4 + v6)])
        t.table(["NAME", "IPv4", "IPv6", "ADDRESSES"], rows, out)
    if tcp:
        out("")
        t.section("TCP", out)
        t.table(["ADDRESS", "PORT", "NAME"],
                [[a, str(p), ", ".join(sorted(printable(h) + kind_tag_of(kinds, h) for h in by_address.get(a, []))) or "-"]
                 for a, p in tcp], out)
    if udp:
        out("")
        t.section("UDP (relayed, recorded)", out, note="through the connection proxy's UDP relay: every datagram is in "
                                                       "the connection log (sandbox-ai logs --connections)")
        t.table(["ADDRESS", "PORT"], [[a, str(p)] for a, p in udp], out)
    if relayed:
        out("")
        t.section("Host ports (relayed)", out, note="the host's 127.0.0.1:PORT, through the connection proxy")
        t.table(["PORT"], [[str(p)] for p in relayed], out)
    if dns:
        out("")
        t.section("DNS (port 53)", out, note="the sandbox's lookups go to these nameservers; each one is logged")
        t.table(["NAMESERVER"], [[n] for n in dns], out)
    if nets:
        out("")
        t.section("All ports and protocols", out)
        t.table(["NETWORK", "NAME"],
                [[n, ", ".join(sorted(printable(h) + kind_tag_of(kinds, h) for h in by_address.get(n, []))) or "-"]
                 for n in nets], out)
    out("")
    if hints:
        out(t.style(f"  take back: sandbox-ai net revoke {printable(run) if run else '[RUN]'} --allow-host NAME | "
                    "--allow-domain DOMAIN | --allow-tcp IP:PORT | --allow-tcp NAME:PORT | --allow-udp IP:PORT | "
                    "--allow IP_OR_CIDR | --dns" + (" | --allow-host-port PORT" if relayed else ""), "muted"))


def show_orphan(record, out=print, as_json=False):
    """`net show NAME` for the orphaned run RECORD (orphan_record), marked as such: what its sandbox's supervisor
    answers on its control socket, else what its run directory recorded (the names allowed and their addresses, the
    kill switch, logins and keys given), said as such. ValueError when its run directory is gone (nothing is left)."""
    name = str((record.get("orphan") or {}).get("name") or record.get("run"))
    why = str(record.get("orphaned_why") or "")
    if not record.get("directory"):
        raise ValueError(f"{printable(name)} is orphaned and its run directory is gone: nothing of what was allowed "
                         f"during its run is left to show; {printable(why)}")
    names = remembered(record)
    try:
        result, answered, silent = ask(record["directory"], {"op": "show"}, timeout=CUT_SECONDS), True, None
    except ValueError as exc:
        result, answered, silent = {"cut": cut_state(record["directory"]), "https": sorted(
            {address for entry in names.values() if isinstance(entry, dict)
             for address in entry.get("addresses", []) if isinstance(address, str)})}, False, str(exc)
    given = {"names": names, "run": record.get("run"), "logins": git_logins(record),
             "wildcards": run_wildcards(record), "api_keys": added_api_keys(record), "title": who(record),
             "hints": False, "started": record.get("reach")}
    if as_json:
        shown = []
        show(result, shown.append, as_json=True, **given)
        out(json.dumps({**json.loads("\n".join(shown)), "orphaned": True, "orphaned_why": why, "answered": answered},
                       indent=2))
        return 0
    t = textout()
    out(t.style(f"{printable(name)} is orphaned: ", "bad") + printable(why))
    if not answered:
        out(t.style(f"its supervisor did not answer ({printable(silent)}): what its run directory recorded", "warn"))
    out("")
    show(result, out, **given)
    return 0


def process_state(pid):
    """(state letter, start time) of PID (/proc/PID/stat; sysctl on macOS: procinfo.py), or None if gone."""
    return launcher().procinfo().state(pid, PROC)


def started_at(pid):
    """Seconds since the epoch at which PID started."""
    found = launcher().procinfo().started_epoch(pid, PROC)
    if found is None:
        raise ValueError("cannot tell when this process started (no btime in /proc/stat)")
    return found


def launcher_process(record):
    """(PID, start ticks) of the launcher RECORD registered, after checking that the PID still is that
    launcher: this user's, of the recorded start time (or, for records without one, started no later
    than the registration) and running agent_sandbox.py. ValueError otherwise."""
    import calendar
    name, pid = record.get("run"), record.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 1:
        raise ValueError(f"{name}: its record names no usable PID")
    owner = launcher().procinfo().owner(pid, PROC)
    if owner is None:
        raise ValueError(f"{name} has ended (PID {pid} is gone)")
    if owner != os.getuid():
        raise ValueError(f"PID {pid} of {name} belongs to another user; not stopping it")
    start = record.get("pid_start")
    if start is not None:
        if not isinstance(start, int) or isinstance(start, bool):
            raise ValueError(f"{name}: its record has an unusable pid_start; not stopping PID {pid}")
        cmdline = launcher().process_cmdline(pid, start, PROC)
        if not cmdline:
            raise ValueError(f"PID {pid} is not the launcher of {name} any more (another process has that PID now); "
                             "not stopping it")
    else:
        try:
            registered = calendar.timegm(time.strptime(str(record.get("started")), "%Y-%m-%dT%H:%M:%SZ"))
        except ValueError:
            raise ValueError(f"{name}: its record has no start time to check PID {pid} against; not stopping it") from None
        cmdline = launcher().process_cmdline(pid, None, PROC)
        state = process_state(pid)
        if state is None or started_at(pid) > registered + START_SLACK:
            raise ValueError(f"PID {pid} started after {name} registered: it is another process now; not stopping it")
        start = state[1]
    if not any(arg.endswith(b"agent_sandbox.py") for arg in cmdline):
        raise ValueError(f"PID {pid} does not run a sandbox-ai launcher (no agent_sandbox.py in its command line); "
                         "not stopping it")
    return pid, start


def ended(pid, start):
    state = process_state(pid)
    return state is None or state[1] != start or state[0] in ("Z", "X")


def terminate(pid, start):
    """SIGTERM to PID if it still is the process started at START (through a pidfd where there is one, so a
    PID reused meanwhile is never hit)."""
    pidfd = None
    if hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal"):
        try:
            pidfd = os.pidfd_open(pid)
        except ProcessLookupError:
            return
        except OSError:
            pidfd = None  # no pidfd support (old kernel, seccomp): the plain signal below
    try:
        if ended(pid, start):
            return
        if pidfd is not None:
            signal.pidfd_send_signal(pidfd, signal.SIGTERM)
        else:
            os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    finally:
        if pidfd is not None:
            os.close(pidfd)
