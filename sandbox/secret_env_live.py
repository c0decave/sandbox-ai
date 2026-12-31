#!/usr/bin/env python3
"""sandbox-ai secrets give RUN NAME --env [--as VARIABLE] [--keep]: a secret as a variable while the sandbox runs.

The real value enters the sandbox as a start with `--secret-env VARIABLE=NAME` puts it there - the human's decision,
with the start's checks and refusals: the variable's name (letters, digits, _; none of the sandbox's own, none the run
has already: its --env, --secret-env, --api-key, a key or variable given while it runs), the administrator's policy
and the security mode of the run (--secret-env), the secret store (the secret must be kept: `sandbox-ai secrets set
NAME`). The limit, said in the output: the running agent's own environment cannot change. New shells get the
variable: every `bash -c` the agent runs and every login shell read /opt/toolchains/env.sh (BASH_ENV, /etc/profile.d,
the toolchains' mechanism), which reads the file this command writes; a shell opened before gets it with
`. /opt/toolchains/env.sh`.

The value is never printed, logged or put on a command line, and the logs redact it as they redact a start's:

1. read from the secret store in this process (launcher.secret_environment, as a start reads --secret-env: its value
   goes into launcher.log's redaction list at once);
2. sent over the run's control socket (only the host's user reaches it) to the supervisor (control op "secret-env":
   the policy and the mode are checked there again), which adds it to every redaction list it has - the process log,
   the attribution of connections and canaries, the MCP relays, the hooks' server (runtime.LIVE_SECRETS);
3. registered with the proxy's secret guard (control op "secret-values", with the Git logins given into the sandbox:
   the whole list), for the hosts the variable's name is at home on (secret_guard.env_hosts) - the guard reports or
   holds it on its way anywhere else, and the proxy's logs never hold it;
4. kept in the run's directory (secret-env.json, 0600: yours, hidden from the agent) - what `revoke` and `secrets list
   --run` read, and what the run's activity log redacts by (activity.Redactor reads it before each batch it writes);
5. only then written for the new shells: secret-env.sh (0600) beside the run's config.json in its session directory,
   where a start puts --secret-env; `sandbox-ai untrusted` reaches neither it nor the variable (its names are in
   secret-env-names.json beside it, left out of its environment as config.json's secret_names).

Each step that fails stops the next: nothing is written for the shells unless every redaction list knows the value.
`sandbox-ai secrets revoke RUN VARIABLE` takes it out of secret-env.sh (new shells go without it); the redaction lists
keep the value until the run ends (one copied before is still redacted). In the start's history, the run's activity
and report (run.json components_added), the NAME only; --keep puts `--secret-env VARIABLE=NAME` (a reference, never
the value) into the project's trusted .sandbox-ai.json, as `secrets give --api-key --keep` does. Everything goes with
the run.

Standard library only.
"""
import argparse
import contextlib
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import threading
import time

HERE = Path(__file__).resolve().parent
COMPONENT = "secret-env"
RECORD_FILE = "secret-env.json"            # in the run's directory: {"version", "given": [entry]} (0600)
SHELL_FILE = "secret-env.sh"               # in the session directory: = runtime.LIVE_SECRET_FILE's name (0600)
NAMES_FILE = "secret-env-names.json"       # in the session directory: = runtime.LIVE_SECRET_NAMES' name
LOCK_FILE = "secret-env.lock"              # in the run's directory: one give or revoke at a time (given_lock)
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
LIMIT = 64                                  # variables given to one run
# What Claude Code takes before its login file (session_login.SHADOW_VARIABLES): said when one is given.
CLAUDE_LOGIN_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")
NEW_SHELLS = ("every `bash -c` the agent runs and every login shell read /opt/toolchains/env.sh; a shell opened "
              "before gets it with: . /opt/toolchains/env.sh")
LIMIT_TEXT = "the running agent's own environment cannot change: it does not have {name}; new shells do"
_modules = {}
LOADING = threading.Lock()


def module(name):
    with LOADING:
        if name not in _modules:
            spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_secret_env", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            _modules[name] = loaded
        return _modules[name]


def net():
    return module("net")


def launcher():
    return net().launcher()


def printable(text):
    return launcher().printable(str(text))


class Refused(ValueError):
    """Nothing was given: CODE (refused, restart, not-running), RESTART: the words of the new start that gives it."""

    def __init__(self, text, code="refused", restart=None):
        super().__init__(text)
        self.code, self.restart = code, restart


# --- what was given ------------------------------------------------------------------------------------------------

def record_path(record):
    return Path(record["directory"]) / RECORD_FILE


def given(record):
    """[{"name", "secret", "value", "since", "revoked"}] of the run RECORD: every variable given while it runs (a
    revoked one too: its value stays known to the redaction lists)."""
    try:
        data = json.loads(record_path(record).read_text())
    except (OSError, ValueError, RecursionError, KeyError, TypeError):
        return []
    entries = data.get("given") if isinstance(data, dict) else None
    return [entry for entry in entries or [] if isinstance(entry, dict) and isinstance(entry.get("name"), str)
            and NAME.fullmatch(entry["name"]) and isinstance(entry.get("value"), str)] \
        if isinstance(entries, list) else []


def shown(record):
    """given() without the values: what `secrets list --run` and the app show."""
    return [{"name": entry["name"], "secret": entry.get("secret"), "since": entry.get("since"),
             "revoked": bool(entry.get("revoked"))} for entry in given(record)]


def write_private(path, text, mode=0o600):
    """TEXT into PATH (yours, MODE), written whole and renamed into place: a reader never sees half of it."""
    # (a name of its own each time: one left behind by a killed process of the same PID never refuses a later write)
    temporary = path.with_name(f".{path.name}.{os.getpid()}-{os.urandom(4).hex()}")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), mode)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def shell_text(entries):
    lines = ["# sandbox-ai: the secrets given while the sandbox runs (sandbox-ai secrets give RUN NAME --env), read by "
             "/opt/toolchains/env.sh"]
    lines += [f"export {entry['name']}={shlex.quote(entry['value'])}" for entry in entries if not entry.get("revoked")]
    return "\n".join(lines) + "\n"


def write(record, entries):
    """ENTRIES as the run's record, then for the shells (their names first): see the module's text."""
    session = Path(record["session_dir"])
    if not net().ours(Path(record["directory"])) or not net().ours(session):
        raise ValueError("the run's directories are gone or not yours")
    write_private(record_path(record), json.dumps({"version": 1, "given": entries}))
    write_private(session / NAMES_FILE, json.dumps({"names": sorted({entry["name"] for entry in entries})}), 0o644)
    write_private(session / SHELL_FILE, shell_text(entries))


# --- the checks of a start -----------------------------------------------------------------------------------------

def taken(record):
    """The variables the run has already: its start's --env, --secret-env, --api-key (run.json start_options), the API
    keys and the variables given while it runs (not revoked)."""
    names = set()
    words = record.get("start_options") if isinstance(record.get("start_options"), list) else []
    for index, word in enumerate(words):
        option, _, value = str(word).partition("=")
        if option in ("--env", "--secret-env", "--api-key", "-e"):
            value = value or (str(words[index + 1]) if index + 1 < len(words) else "")
            names.add(value.split("=")[1] if option == "--api-key" and "=" in value else value.split("=")[0])
    with contextlib.suppress(Exception):
        names |= {entry["name"] for entry in net().added_api_keys(record)}
    names |= {entry["name"] for entry in given(record) if not entry.get("revoked")}
    return names


def target(start):
    """(entry, record): the running agent start START and its run; Refused when it cannot take a variable now."""
    entry = module("starts").find_awake(start, "the variable")
    name = printable(entry["name"])
    if entry.get("kind") == "mcp":
        raise Refused(f"{name} is an MCP server's sandbox: a variable is for an agent's start")
    if entry.get("state") == "paused":  # (the human's pause or a canary's: fixes.paused_refusal)
        paused = module("fixes").paused_refusal(entry.get("directory"), name)
        raise Refused(str(paused), paused.code)
    record = net().running().get(entry.get("run") or "")
    if record is None or entry.get("state") != "running":
        raise Refused(f"{name} does not run: its next start gets the variable with --secret-env", "not-running")
    if record.get("kind", "agent") != "agent":
        raise Refused(f"{name} is no agent's sandbox")
    if not isinstance(record.get("session_dir"), str) or not record.get("directory"):
        raise Refused(f"{name}: its run names no session directory (an older sandbox-ai started it)")
    return entry, record


def restart_words(entry, spec):
    return ["resume", entry["name"], "--restart", "--secret-env", spec]


def checked(entry, record, secret, variable):
    """The start's checks for --secret-env VARIABLE=SECRET on the running RECORD: Refused for what a start refuses."""
    l = launcher()
    for part in (secret, variable):
        if not NAME.fullmatch(part):
            raise Refused(f"--secret-env expects NAME or NAME=SECRET (letters, digits, _): {printable(part)!r}")
    if variable in l.SANDBOX_OWNED:
        raise Refused(f"Sandbox-owned variable cannot be overridden: {variable}")
    if variable in taken(record):
        raise Refused(f"the run has the variable {variable} already (its start's, or given while it runs)")
    if len([e for e in given(record) if not e.get("revoked")]) >= LIMIT:
        raise Refused(f"at most {LIMIT} variables are given to a run while it runs")
    try:
        forbidden = set(l.load_policy().get("forbid") or [])
    except (OSError, ValueError, AttributeError):
        forbidden = set()
    if "--secret-env" in forbidden:
        raise Refused("--secret-env is forbidden by the administrator's policy")
    mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
    if "--secret-env" in (mode.get("refuses") or []):
        raise Refused(f"--secret-env widens the security mode {mode.get('name')} of this run")


# --- give and revoke -----------------------------------------------------------------------------------------------

@contextlib.contextmanager
def given_lock(record):
    """One give or revoke of the run RECORD at a time (LOCK_FILE in its directory): each reads what was given, checks
    and writes it whole - two at once kept only the later one's list (the other variable gone from new shells and its
    value from the activity log's redaction)."""
    fd = os.open(Path(record["directory"]) / LOCK_FILE, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def give(start, secret, variable=None, keep=False, asker=None):
    """See the module's text. The result ({"start", "name", "secret", "kept", "message", "notes"}: never the value);
    Refused or ValueError when nothing was given."""
    entry, record = target(start)
    with given_lock(record):
        return give_locked(entry, record, secret, variable, keep, asker)


def give_locked(entry, record, secret, variable=None, keep=False, asker=None):
    variable = variable or secret
    spec = variable if variable == secret else f"{variable}={secret}"
    checked(entry, record, secret, variable)
    if keep:  # (checked before anything changes: a refused --keep gives nothing)
        try:
            net().keep_in_project(record, ["--secret-env", spec], write=False)
        except ValueError as exc:
            raise Refused(str(exc)) from None
    l, ask = launcher(), asker or net().ask
    try:  # the start's own reading (its value into launcher.log's redaction list at once)
        value = l.secret_environment(argparse.Namespace(secret_env=[spec]))[variable]
    except ValueError as exc:
        raise Refused(str(exc)) from None
    if "\0" in value or not value:
        raise Refused(f"the secret {secret} is empty or holds a NUL byte: no variable can carry it")
    try:  # (1) every redaction list of the supervisor
        ask(record["directory"], {"op": "secret-env", "values": [value]})
    except ValueError as exc:
        if str(exc).startswith(("op must be", "unknown op")):  # (a supervisor before 0.2.52: its own words only)
            words = restart_words(entry, spec)
            raise Refused(f"{printable(entry['name'])} was started by a sandbox-ai that cannot take a variable while "
                          f"it runs: restart it with it (its conversation continues): sandbox-ai {shlex.join(words)}",
                          "restart", words) from None
        raise Refused(str(exc)) from None
    new = {"name": variable, "secret": secret, "value": value, "since": int(time.time()), "revoked": True}
    entries = [e for e in given(record) if e["name"] != variable or e.get("value") != value] + [new]
    notes = []
    # (2) the run's own record, not given yet (revoked: no shell reads it): the activity log redacts it from now on
    write_private(record_path(record), json.dumps({"version": 1, "given": entries}))
    if record.get("proxy"):  # (3) the proxy's secret guard: told, or nothing is given to the shells
        if not net().register_sandbox_logins(record, asker=ask):
            # (out of the run's record again: it was never given - the supervisor's lists keep it, harmless)
            write_private(record_path(record), json.dumps({"version": 1, "given": entries[:-1]}))
            raise Refused(f"the secret guard of {printable(entry['name'])} could not be told the value: the variable "
                          "was not given to its shells")
        guard = l.load_secret_guard_module()
        if guard.value_entry("env:x", "", value) is None:
            notes.append(f"the secret guard does not look for {variable}: a value of fewer than {guard.VALUE_MIN} or "
                         f"more than {guard.VALUE_MAX} characters is not told from ordinary traffic")
    new["revoked"] = False
    try:
        write(record, entries)  # (4) for the new shells
    except (OSError, ValueError) as exc:
        # (a step that failed midway - the disk full: the record said given, the shells' file was not written: back to
        # "not given", so that it is listed as such and a second try is not refused as "the run has it already")
        new["revoked"] = True
        with contextlib.suppress(OSError, ValueError):
            write_private(record_path(record), json.dumps({"version": 1, "given": entries}))
        raise Refused(f"the variable {variable} was not given to {printable(entry['name'])}: its files for new shells "
                      f"could not be written ({printable(exc)})") from None
    kept = False
    if keep:  # (the variable is given: a project file that cannot be written does not undo it, and says so)
        try:
            kept = bool(net().keep_in_project(record, ["--secret-env", spec])[1])
        except (OSError, ValueError) as exc:
            notes.append(f"not kept for the project's later starts: {printable(exc)}")
    if variable in CLAUDE_LOGIN_VARIABLES and record.get("agent", entry.get("agent")) == "claude":
        # (auth review R2, l4mp3: a token given this way was what Claude Code used, and nothing said so)
        notes.append(f"Claude Code takes {variable} before its login file: a Claude Code started in a new shell uses "
                     f"it (sandbox-ai login --status shows it; sandbox-ai login give {printable(entry['name'])} claude "
                     "takes it back)")
    note = f"--secret-env {variable}" + (f" (the secret {secret})" if secret != variable else "")
    added_entry(record, variable, spec)
    note_event(entry, record, "component-add", note)
    with contextlib.suppress(Exception):
        module("intro").refresh(record)
    name = printable(entry["name"])
    message = (f"{name} has the variable {variable} for new shells from now on (the value of the secret {secret}, "
               f"not shown): {NEW_SHELLS}. The limit: {LIMIT_TEXT.format(name=variable)}. Its logs redact the value; "
               f"take it back from new shells: sandbox-ai secrets revoke {name} {variable}")
    if kept:
        message += f"\n  kept for the project's later starts (its .sandbox-ai.json, a reference): --secret-env {spec}"
    return {"start": entry["name"], "name": variable, "secret": secret, "kept": kept, "message": message,
            "notes": notes}


def revoke(start, name, asker=None):
    """VARIABLE NAME (or every variable given of the secret NAME) out of the new shells of START: see the module's
    text. The result ({"start", "names", "message"}); Refused when nothing of that name was given."""
    entry, record = target(start)
    with given_lock(record):
        return revoke_locked(entry, record, name)


def revoke_locked(entry, record, name):
    entries = given(record)
    names = [e["name"] for e in entries if not e.get("revoked") and e["name"] == name] or \
        [e["name"] for e in entries if not e.get("revoked") and e.get("secret") == name]
    if not names:
        raise Refused(f"no variable {printable(name)} was given to {printable(entry['name'])} while it runs "
                      f"(sandbox-ai secrets list --run {printable(entry['name'])})")
    for item in entries:
        if item["name"] in names:
            item["revoked"] = True
    write(record, entries)
    for variable in names:
        note_event(entry, record, "component-remove", f"--secret-env {variable}")
    with contextlib.suppress(Exception):
        module("intro").refresh(record)
    shown_names = ", ".join(names)
    return {"start": entry["name"], "names": names,
            "message": f"new shells of {printable(entry['name'])} go without {shown_names} from now on; a shell that "
                       "has it keeps it until it ends, and its logs go on redacting the value"}


# --- the start's history, the run's activity, report and options -------------------------------------------------

def note_event(entry, record, event, note):
    starts = module("starts")
    with contextlib.suppress(Exception):
        starts.record(entry["name"], event, entry["id"], record.get("run"), component=COMPONENT, note=note, by="human")
    with contextlib.suppress(Exception):
        module("activity").component_event(record, event, f"{COMPONENT}: {note}")


def added_entry(record, variable, spec):
    """run.json "components_added": the variable's NAME (what report shows; keep never offers a secret)."""
    starts = module("starts")
    path = Path(record["directory"]) / "run.json"
    with contextlib.suppress(Exception):
        current = starts.read_json(path) or {}
        added = [item for item in current.get("components_added") or [] if isinstance(item, dict)
                 and not (item.get("component") == COMPONENT and item.get("name") == variable)]
        starts.rewrite_json(path, {"components_added": added + [{"component": COMPONENT, "name": variable,
                                                                 "option": ["--secret-env", spec],
                                                                 "since": int(time.time())}]})
