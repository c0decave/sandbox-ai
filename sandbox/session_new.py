#!/usr/bin/env python3
"""A new sandbox - or a preset - from the settings of a session that runs or is kept.

  sandbox-ai session new-from NAME [--name NEW] [--without-workspaces | --workspace DIR ...] [--start] [--json]
                              [--host HOST]
  sandbox-ai session preset NAME --as PRESET_ID [--title TEXT] [--description TEXT] [--category ID]
                              [--without-workspaces] [--replace] [--json] [--host HOST]

What a session started with is what its next start would take (sessions.transfer_plan: its saved options, what its
trusted project file adds, its MCP servers, toolchains, kits, limits, workspaces ...). These two commands take that
and make something new of it; neither touches the session, its HOME, its conversation or its memory (that is
`session duplicate`).

  new-from  The command line of a NEW session with the same settings: its own name (--name, else NAME-2, NAME-3 ...),
            its own HOME, a conversation of its own. It has the code workspaces of NAME, or - --without-workspaces -
            none (it then works in the folder you start it in), or the folders of --workspace DIR (repeatable; they
            replace NAME's). The project file is not read again: its settings are in the command line (--no-config).
            --start starts it. Options that belong to the run NAME had are left out and said: its name, its sockets, its
            pod, its HOME folder; a VPN lent by another run refuses (a lent tunnel is that run's).
  preset    A preset of yours (~/.config/sandbox-ai/presets/PRESET_ID.json, outside every workspace) from the same
            start: every folder - the workspaces (unless --without-workspaces), the mounts, the MCP servers' folders -
            becomes a value of the preset ({workspace}, {mount} ...) with the path of this machine as its default, so
            that it starts as it is here and asks for another folder elsewhere. A ruleset (--rules FILE, or the
            project file's own) is kept beside it (PRESET_ID.rules.json). Never in it: logins and everything else a
            preset may not set, a value that looks like a credential (a secret is named, never given), the agent's own
            first task; what is left out is said and noted in the preset.

Both work on a host of `sandbox-ai hosts` (--host HOST): the session there, the new session or preset there.

Standard library only.
"""
import importlib.util
import json
import os
import secrets
from pathlib import Path
import re
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
# What belongs to the run a session had, not to its settings: never carried into a new start.
LENT = "--vpn-lent-by"  # a VPN tunnel another run lent: that run's, not a setting
WORKSPACE_OPTIONS = ("--workspace", "--workspace-name", "--workspace-ro", "--workspaces-as-given")
# Options whose value is a folder of this machine the preset offers as a value of its own; --copy is a file.
FILE_OPTIONS = ("--copy",)
CATEGORY_DEFAULT = "other"
START_SECONDS = 1500
NAME_LIMIT = 36


def load_module(name, key):
    """HERE/NAME.py, loaded once under KEY."""
    loaded = sys.modules.get(key)
    if loaded is None:
        spec = importlib.util.spec_from_file_location(key, HERE / name)
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault(key, loaded)
    return loaded


# Options that belong to the old run (source_plan leaves them out).
BOUND = ("--session", "--name", "--project-name", "--config", "--no-config", "--dry-run", "--probe", "--state-dir",
         "--fix", "--fix-only", "--fix-plan") + tuple(  # ... and the launcher's own options of one start (R1-3)
    option for option in load_module("hidden_options.py", "sandbox_ai_hidden_options").INTERNAL_OPTIONS
    if option != LENT)


def presets_module():
    return load_module("presets.py", "sandbox_ai_presets_for_session_new")


def privacy_module():
    return load_module("privacy.py", "sandbox_ai_privacy_for_session_new")


def pairs(launcher, options):
    """[[flag, value or None, attached]] of launcher OPTIONS (canonical): --flag=value is ATTACHED, --flag value is
    two words for the flags that take one."""
    actions = launcher.option_actions()
    found, index = [], 0
    options = [str(option) for option in options]
    while index < len(options):
        word = options[index]
        if word.startswith("--") and "=" in word:
            flag, _, value = word.partition("=")
            found.append([flag, value, True])
        elif word.startswith("-") and word in actions and actions[word].nargs != 0 and index + 1 < len(options):
            found.append([word, options[index + 1], False])
            index += 1
        else:
            found.append([word, None, False])
        index += 1
    return found


def words(found):
    """The words of PAIRS' form (pairs)."""
    out = []
    for flag, value, attached in found:
        if value is None:
            out.append(flag)
        elif attached:
            out.append(f"{flag}={value}")
        else:
            out += [flag, value]
    return out


def source_plan(s, name, send_rules=None):
    """(key, display name, agent, options without what belongs to the old run, agent arguments, [what was left out],
    [problems]) of the session NAME: sessions.transfer_plan's, the naming and run-bound options taken out."""
    key = s.resolve(name)
    data = s.load(key)
    agent, options, agent_args, problems = s.transfer_plan(key, send_rules=send_rules)
    launcher = s.launcher()
    kept, dropped = [], []
    for flag, value, attached in pairs(launcher, launcher.canonical_options(list(options))):
        if flag == LENT:
            problems = [*problems, f"its VPN is lent by another run ({LENT}): that run's tunnel is not a setting; start "
                                   "the new sandbox with a VPN profile of its own (--vpn NAME)"]
        elif flag in BOUND:
            if flag not in ("--workspaces-as-given", "--no-config"):
                dropped.append(flag)
        else:
            kept.append([flag, value, attached])
    folder = data.get("workspace") if isinstance(data, dict) else None
    if isinstance(folder, str) and (folder.startswith("/") or "://" in folder) and "," not in folder and \
            not any(item[0] in ("--workspace", "--workspace-name") for item in kept):
        # (started in its folder with no --workspace: that folder was its /work; named, so that the new sandbox does not
        # work wherever this command happens to run)
        kept.insert(0, ["--workspace", folder, False])
    return key, s.display(key, data), agent, kept, list(agent_args), dropped, [str(p) for p in problems]


def without_workspaces(options):
    """OPTIONS (pairs) without the workspaces of the old start (their names, their read-only switch)."""
    return [item for item in options if item[0] not in WORKSPACE_OPTIONS]


def workspace_folders(options):
    """The folders of the --workspace options in PAIRS, in order."""
    return [part for flag, value, _ in options if flag == "--workspace" for part in str(value).split(",") if part]


def taken(s, name):
    """Whether a session called NAME exists (or its id is taken)."""
    try:
        s.resolve(name)
        return True
    except ValueError:
        return (s.root() / name).exists() or (s.root() / name).is_symlink()


def free_name(s, base):
    """BASE-2, BASE-3 ... the first name of a session that is not there."""
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(base)).strip("-_.") or "session"
    for number in range(2, 1000):
        suffix = f"-{number}"
        candidate = stem[:NAME_LIMIT - len(suffix)] + suffix
        if not taken(s, candidate):
            return candidate
    raise ValueError("no free name for the new session: give one with --name")


def check_folders(folders):
    """The absolute, existing folders of FOLDERS (--workspace DIR); ValueError for one that is not."""
    found = []
    for folder in folders:
        if "," in folder:  # (--workspace takes DIR[,DIR...]: this would start as two other folders)
            raise ValueError(f"--workspace {folder!r}: a folder with a comma in its path cannot be a workspace (the "
                             "launcher reads a comma as the end of a folder)")
        path = Path(os.path.expanduser(folder))
        if any(ord(c) < 32 for c in folder):
            raise ValueError(f"--workspace {folder!r}: no control character in a folder's path")
        if load_module("remotefs.py", "sandbox_ai_remotefs_for_session_new").is_remote(folder):
            found.append(folder)  # (a folder of another machine: the start mounts it)
            continue
        if not path.is_absolute():
            raise ValueError(f"--workspace {folder!r}: an absolute path of an existing folder")
        if not path.is_dir():
            # (a folder you name that is not there is made when the new sandbox starts - nothing is made by a plan -,
            # if it can be: the one that stops it is named)
            why = load_module("transfer_guard.py", "sandbox_ai_transfer_guard").folder_problem(path, True)
            if why:
                raise ValueError(f"--workspace {folder}: {why}")
        found.append(str(path))
    return found


def make_folders(folders):
    """The folders of FOLDERS (check_folders') that are not there made now (with their parents), for a start."""
    for folder in folders:
        if folder.startswith("/") and not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)


def new_plan(s, name, new_name=None, with_workspaces=True, workspaces=()):
    """What `session new-from` makes of the session NAME: {"from", "agent", "name", "options", "agent_args",
    "command", "line", "workspaces", "with_workspaces", "dropped", "problems", "paths"}. COMMAND is the launcher's
    words (agent first), LINE the command line as typed. ValueError when the session is not there or WORKSPACES or
    NEW_NAME are not usable."""
    if new_name is not None and not re.fullmatch(s.launcher().SESSION_NAME, str(new_name)):
        raise ValueError(f"not a session name: {s.launcher().printable(new_name)}")
    if new_name is not None and taken(s, new_name):
        raise ValueError(f"a session called {new_name} is there already: give another name (--name)")
    key, shown, agent, options, agent_args, dropped, problems = source_plan(s, name)
    chosen = check_folders(workspaces)
    if not with_workspaces or chosen:
        options = without_workspaces(options)
    if chosen:
        options = [["--workspace", ",".join(chosen), False], *options]
    new_name = new_name or free_name(s, shown)
    flat = words(options)
    command = [agent, "--session", new_name, "--no-config", *flat, *(["--", *agent_args] if agent_args else [])]
    return {"from": shown, "agent": agent, "name": new_name, "options": flat, "agent_args": agent_args,
            "command": command, "line": "sandbox-ai " + shlex.join(command),
            "workspaces": workspace_folders(options), "with_workspaces": bool(with_workspaces or chosen),
            "dropped": sorted(dict.fromkeys(dropped)), "problems": problems,
            "paths": s.option_paths(flat)}


def start_command(s, plan):
    """The process that starts the new session of PLAN: python3 -I LAUNCHER words."""
    return [sys.executable, "-I", str(s.launcher().launcher_script()), *plan["command"]]


def run_new_from(s, a, out=print):
    """`session new-from`: the plan printed (as JSON, or as the command line), started with --start."""
    workspaces = list(a.workspace or [])
    if workspaces and a.without_workspaces:
        raise ValueError("--without-workspaces and --workspace: --workspace DIR already replaces the workspaces of "
                         "the session; one of them")
    si = s.session_inspect()
    if not si.local_host(a.host):
        args = ["new-from", a.name, *(["--name", a.new_name] if a.new_name else []),
                *(["--without-workspaces"] if a.without_workspaces else []),
                *[word for folder in workspaces for word in ("--workspace", folder)],
                *(["--start"] if a.start else [])]
        plan = si.remote(a.host, args, timeout=START_SECONDS if a.start else 120)
    else:
        if a.new_name is not None and not a.json and taken(s, a.new_name) and \
                re.fullmatch(s.launcher().SESSION_NAME, str(a.new_name)):
            # (the name given is a session's already: the next free one offered, asked once - dead-end round R22)
            other = free_name(s, a.new_name)
            if s.launcher().FIXES.step_asked(f"a session called {a.new_name} is there already: name the new one "
                                             f"{other}", ["sandbox-ai", "session", "new-from", a.name, "--name", other]):
                a.new_name = other
        plan = new_plan(s, a.name, a.new_name, not a.without_workspaces, workspaces)
        plan["started"] = False
        # (a session a canary paused: its settings may start a run of their own - said, and asked before a start)
        canary = s.session_state().module("transfer_canary")
        said = canary.fresh(s, s.resolve(a.name), a.start and not plan["problems"])
        if said is not None:
            plan["canary"] = said
            print(f"sandbox-ai session new-from: {canary.note(plan['from'], said)}", file=sys.stderr)
        if plan["problems"]:
            # (said on standard error in either form, as `session plan` does: a host's answer carries it as the reason)
            for problem in plan["problems"]:
                print(f"sandbox-ai session new-from: {problem}", file=sys.stderr)
            if a.json:
                out(json.dumps(plan, indent=2))
            return 1
        if a.start:
            make_folders(plan["workspaces"])
            result = subprocess.run(start_command(s, plan), stdin=subprocess.DEVNULL if a.json else None,
                                    capture_output=a.json, text=True, timeout=START_SECONDS, check=False)
            if result.returncode != 0:
                tail = ((result.stderr or "") + (result.stdout or "")).strip().splitlines()[-12:]
                raise ValueError(f"the new sandbox did not start (exit status {result.returncode})"
                                 + "".join(f"\n  {line}" for line in tail))
            plan["started"] = True
    if a.json:
        out(json.dumps(plan, indent=2))
        return 1 if plan.get("problems") else 0
    for line in si.answer_lines(a.host, "new-from", new_lines, plan):
        out(line)
    if not plan.get("problems") and not plan.get("started") and not a.start:
        # (started right here, asked once on a terminal - dead-end round 9, slice 2: "run that line, or add --start")
        started = s.launcher().FIXES.next_offered("start it", [
            "sandbox-ai", "session", "new-from", a.name, *(["--name", a.new_name] if a.new_name else []),
            *(["--without-workspaces"] if a.without_workspaces else []),
            *[word for folder in workspaces for word in ("--workspace", folder)],
            *([] if si.local_host(a.host) else ["--host", a.host]), "--start"])
        if started is not None:
            return started
    if plan.get("started") and plan.get("name") and (not si.local_host(a.host) or running(s, plan["name"])):
        # (it runs in the background: attached right here, asked once on a terminal - not "sandbox-ai attach NEW")
        attached = s.launcher().FIXES.next_offered(f"attach to {plan['name']}", [
            "sandbox-ai", *([] if si.local_host(a.host) else ["hosts", "run", a.host, "--"]), "attach",
            str(plan["name"])])
        if attached is not None:
            return attached
    return 1 if plan.get("problems") else 0


def running(s, name):
    """Whether the session NAME of this machine runs (one that ended at once is not offered an attach)."""
    try:
        return s.status(name, s.load(name)) == "running"
    except (OSError, ValueError):
        return False


def new_lines(plan):
    """The words `session new-from` says of PLAN."""
    where = ("with the workspaces " + ", ".join(plan["workspaces"])) if plan.get("workspaces") else \
        "without workspaces (it works in the folder it is started in)"
    lines = [f"A new sandbox from {plan['from']} ({plan['agent']}), {where}:", "", f"  {plan['line']}"]
    if plan.get("dropped"):
        lines += ["", "left out, as they belong to the run of " + plan["from"] + ": " + ", ".join(plan["dropped"])]
    if plan.get("started"):
        lines += ["", f"started: {plan['name']} (sandbox-ai attach {plan['name']})"]
    elif not plan.get("problems"):
        lines += ["", "not started: run that line, or add --start"]
    return lines


# --- a preset of yours -----------------------------------------------------------------------------------------------

def folder_label(flag, value):
    if flag == "--mount":
        target = value.partition(":")[2].split(":", 1)[0]
        return f"Folder mounted at {target}" if target else "Folder mounted"
    if flag == "--mcp-mount":
        server, _, rest = value.partition(":")
        return f"Folder of the MCP server {server} ({rest.partition('=')[0]})"
    return {"--workspace": "Workspace", "--workspace-name": "Workspace", "--copy": "File copied into HOME",
            "--kit-dir": "Folder of kits", "--log-dir": "Folder of the logs", "--runtime": "Runtime folder",
            "--gui-vnc": "Folder of the VNC socket", "--privacy-rules": "Folder of the privacy check's rules",
            "--browser-profile": "Browser profile folder"}.get(flag, f"Folder of {flag}")


def value_name(base, taken_names):
    """A value's name from BASE (the folder's name): lower-case letters, digits and _, unique among TAKEN_NAMES."""
    stem = re.sub(r"[^a-z0-9_]+", "_", base.lower()).strip("_")
    if not stem or not stem[0].isalpha():
        stem = "folder" + (f"_{stem}" if stem else "")
    stem = stem[:28]
    name, number = stem, 2
    while name in taken_names:
        name, number = f"{stem[:26]}_{number}", number + 1
    taken_names.add(name)
    return name


def with_values(s, options, keep_folders=True):
    """(OPTIONS (pairs) with each folder of this machine written as {value}, {value: spec} with its path as default).
    Each path is one value, whichever options name it."""
    getters = s.path_getters()
    swap, values, names = {}, {}, set()
    out = []
    for flag, value, attached in options:
        if value is None or flag not in getters and flag not in s.WORKSPACE_LISTS:
            out.append([flag, value, attached])
            continue
        paths = [path for path in s.value_paths(flag, value, getters) if path.startswith("/")]
        for path in paths:
            if path in swap:
                continue
            name = value_name("workspace" if flag == "--workspace" else os.path.basename(path.rstrip("/")), names)
            swap[path] = name
            label = folder_label(flag, value)
            if flag == "--workspace" and name != "workspace":
                label = f"Another workspace: {os.path.basename(path.rstrip('/'))}"
            values[name] = {"label": label[:120], "kind": "file" if flag in FILE_OPTIONS else "folder",
                            **({"default": path} if keep_folders else {})}
        maps = [(path, "{" + name + "}") for path, name in sorted(swap.items(), key=lambda item: -len(item[0]))]
        out.append([flag, s.mapped_value(flag, value, maps, getters) if paths else value, attached])
    return out, values


def looks_secret(text):
    """Why TEXT looks like a credential (privacy.py's built-in shapes), else None."""
    for _key, regex, _severity, reason in privacy_module().BUILTIN:
        if re.search(regex, str(text)):
            return reason
    return None


def preset_start(s, name, with_workspaces=True):
    """(agent, options as pairs, values, rules (a ruleset document or None), notes, left out, problems) of the preset
    of session NAME."""
    presets = presets_module()
    launcher = s.launcher()
    captured = []
    refused = set(presets.refused_flags("yours"))
    key, shown, agent, options, agent_args, dropped, problems = source_plan(
        s, name, send_rules=lambda rules: captured.append(rules) or "\0rules")
    if not with_workspaces:
        options = without_workspaces(options)
    left, notes, rules, kept = [], [], captured[0] if captured else None, []
    for flag, value, attached in options:
        if value == "\0rules":
            continue
        if flag == "--rules" and value is not None and not str(value).startswith("builtin:"):
            path = Path(os.path.expanduser(value))
            try:
                rules = json.loads(path.read_text(encoding="utf-8"))
                launcher.RUNTIME.Ruleset.validated(rules, str(path))
            except (OSError, ValueError, RecursionError) as exc:
                problems.append(f"its ruleset {value} cannot be kept in the preset: {exc}")
            continue
        if flag == "--rules":
            left.append(f"{flag} {value}")
            notes.append(f"The session started with --rules {value}: a preset may not set it; start with it too.")
        elif flag in refused or flag == "--copy" and value is not None and launcher.copies_credential(value):
            left.append(flag + (" (a login)" if flag in presets.REFUSED else ""))
            notes.append(f"Left out, as a preset may not set it: {flag}.")
        elif value is not None and looks_secret(value):
            left.append(f"{flag} (a value that looks like a credential)")
            notes.append(f"Left out, as its value looks like a credential: {flag} (keep secrets in sandbox-ai "
                         "secrets and name them).")
        else:
            kept.append([flag, value, attached])
    for flag, value, _ in kept:
        if value is not None and presets.PLACEHOLDER.search(str(value)):
            problems.append(f"{flag} holds a word in braces ({presets.PLACEHOLDER.search(str(value))[0]}) that a "
                            "preset would read as one of its values")
    options, values = with_values(s, kept)
    if agent_args:
        # (named, never a credential: an option's value that looks like one is said as "...")
        shown_args = [("..." if looks_secret(word) else word) for word in agent_args]
        notes.append("The session's own agent options (" + shlex.join(shown_args) + ") are not part of a preset.")
    registered = [value for flag, value, _ in options if value and flag in ("--vpn", "--llm", "--identity",
                                                                             "--image-variant")]
    if registered:
        notes.append("Registered on this computer by name (another one needs them too): "
                     + ", ".join(dict.fromkeys(registered)) + ".")
    if values and any("default" in spec for spec in values.values()):
        notes.append("This preset holds paths of this computer as the defaults of its folders: give others for another "
                     "project or computer (--preset-value NAME=PATH).")
    return agent, options, values, rules, notes, sorted(dict.fromkeys(left + dropped)), [str(p) for p in problems], \
        shown


def preset_document(s, name, ident, title=None, description=None, category=None, with_workspaces=True):
    """(the preset document of session NAME, its ruleset or None, what was left out, [problems], display name)."""
    presets = presets_module()
    if not presets.ID.fullmatch(ident):
        raise ValueError("a preset's id is lower-case letters, digits and -, at most 64")
    for label, text in (("--title", title), ("--description", description)):
        if text is not None and any(ord(c) < 32 or ord(c) == 127 for c in str(text)):
            raise ValueError(f"{label}: one line of text, no control character")
    agent, options, values, rules, notes, left, problems, shown = preset_start(s, name, with_workspaces)
    document = {"format": presets.FORMAT, "version": 1, "id": ident, "title": (title or ident)[:80],
                "description": description or f"The settings of the session {shown} ({agent})"
                + ("" if with_workspaces else ", without its workspaces") + ", made by sandbox-ai session preset.",
                "category": category or CATEGORY_DEFAULT, "agents": [agent], "options": words(options),
                **({"values": values} if values else {}), **({"rules": f"{ident}.rules.json"} if rules else {}),
                **({"notes": notes} if notes else {})}
    return document, rules, left, problems, shown


def preset_dir():
    return presets_module().user_dir()


def write_private(path, text, replace):
    """TEXT written to PATH atomically, private (0600); an existing file is refused unless REPLACE."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (path.exists() or path.is_symlink()) and not replace:
        raise ValueError(f"{path} is there already: another id (--as), or --replace")
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def make_preset(s, name, ident, title=None, description=None, category=None, with_workspaces=True, replace=False):
    """`session preset` on this machine: the preset written; {"id", "path", "rules", "agent", "options", "values",
    "left_out", "notes"}. ValueError with the reason when it cannot be made (nothing is written then)."""
    presets = presets_module()
    document, rules, left, problems, shown = preset_document(s, name, ident, title, description, category,
                                                              with_workspaces)
    if problems:
        raise ValueError("; ".join(problems))
    found = presets.problems(document, ident, origin="yours")
    if found:
        raise ValueError("; ".join(found))
    directory = preset_dir()
    path = directory / f"{ident}.json"
    if rules is not None:
        write_private(directory / f"{ident}.rules.json", json.dumps(rules, indent=2) + "\n", replace)
    write_private(path, json.dumps(document, indent=2) + "\n", replace)
    return {"id": ident, "path": str(path), "from": shown, "agent": document["agents"][0],
            "options": document["options"], "values": document.get("values", {}),
            "rules": str(directory / f"{ident}.rules.json") if rules is not None else None, "left_out": left,
            "notes": document.get("notes", [])}


PRESET_THERE = " is there already: another id (--as), or --replace"  # (write_private's words, here or a host's)


def run_preset(s, a, out=print):
    si = s.session_inspect()
    try:
        if not si.local_host(a.host):
            args = ["preset", a.name, "--as", a.ident, *(["--title", a.title] if a.title else []),
                    *(["--description", a.description] if a.description else []),
                    *(["--category", a.category] if a.category else []),
                    *(["--without-workspaces"] if a.without_workspaces else []),
                    *(["--replace"] if a.replace else [])]
            result = si.remote(a.host, args)
        else:
            result = make_preset(s, a.name, a.ident, a.title, a.description, a.category, not a.without_workspaces,
                                 a.replace)
    except ValueError as exc:
        # (a preset of yours of that id: on a terminal asked once - No first, the one there goes - and written right
        # here, instead of "another id (--as), or --replace" to type again: dead-end round R22)
        if PRESET_THERE not in str(exc) or a.replace or a.json or not s.launcher().FIXES.choice_asked(
                f"a preset of yours called {a.ident} is there already: replace it with this one"):
            raise
        a.replace = True
        return run_preset(s, a, out)
    if a.json:
        out(json.dumps(result, indent=2))
        return 0
    for line in si.answer_lines(a.host, "preset", preset_lines, result):
        out(line)
    return 0


def preset_lines(result):
    lines = [f"The preset {result['id']} of yours, from {result['from']}: {result['path']}"]
    values = result.get("values") or {}
    for name, spec in values.items():
        lines.append(f"  value {name}: {spec.get('label', name)}" + (f" (default {spec['default']})" if "default" in
                                                                      spec else ""))
    if result.get("left_out"):
        lines.append("  left out: " + ", ".join(result["left_out"]))
    lines.append(f"  start with it: sandbox-ai {result['agent']} --preset {result['id']}")
    return lines


def add_parsers(commands):
    """The subcommands new-from and preset of `sandbox-ai session`."""
    new = commands.add_parser(
        "new-from", help="A new sandbox with the settings of a session (its own HOME and conversation)",
        description="The command line of a new session with the settings of NAME - its agent, options, what its "
                    "project file adds, MCP servers, toolchains, kits, limits - with its code workspaces or without "
                    "them. Not its HOME or conversation (session duplicate). Printed; --start starts it.")
    new.add_argument("name", help="a session (sandbox-ai list)")
    new.add_argument("--name", dest="new_name", metavar="NEW", help="the new session's name (default: NAME-2, ...)")
    new.add_argument("--without-workspaces", action="store_true",
                     help="not NAME's workspaces: the new sandbox works in the folder it is started in")
    new.add_argument("--workspace", action="append", metavar="DIR",
                     help="a workspace for the new sandbox, instead of NAME's (repeatable)")
    new.add_argument("--start", action="store_true", help="start it (a start in a terminal attaches to it)")
    new.add_argument("--json", action="store_true", help="what it is, as JSON (for scripts and the desktop app)")
    new.add_argument("--host", metavar="HOST", help="a session of this host of sandbox-ai hosts (over SSH): the new "
                                                    "one is there")
    made = commands.add_parser(
        "preset", help="A preset of yours from the settings of a session (its folders as values)",
        description="Write a preset of yours (~/.config/sandbox-ai/presets) from the start of NAME: its folders "
                    "become values with this machine's paths as defaults, a ruleset is kept beside it; logins, "
                    "credentials and what a preset may not set are left out and noted.")
    made.add_argument("name", help="a session (sandbox-ai list)")
    made.add_argument("--as", dest="ident", required=True, metavar="PRESET_ID",
                      help="the preset's id (lower-case letters, digits, -)")
    made.add_argument("--title", metavar="TEXT", help="its title (default: the id)")
    made.add_argument("--description", metavar="TEXT", help="what it is for (default: a line naming the session)")
    made.add_argument("--category", metavar="ID", help="its category (sandbox-ai presets categories; default other)")
    made.add_argument("--without-workspaces", action="store_true",
                      help="no workspaces in the preset (its folders other than the workspaces stay)")
    made.add_argument("--replace", action="store_true", help="replace a preset of yours of that id")
    made.add_argument("--json", action="store_true", help="what was written, as JSON")
    made.add_argument("--host", metavar="HOST", help="a session of this host of sandbox-ai hosts: the preset is "
                                                     "written there")
