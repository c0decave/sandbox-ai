#!/usr/bin/env python3
"""The project file (.sandbox-ai.json) for an editor: what is wrong with a text of it, and what can be typed in it.

  check(TEXT)       every problem of TEXT with its line and column: JSON syntax (the first), then the file's structure and
                    what a start checks of it (checked_project_document of agent_sandbox.py: the keys, the agent, the
                    lists of strings, the options one by one - unknown, without its value, with a value it does not take,
                    refused by the launcher's own type or choices, not allowed in a project file, relative paths - the
                    ruleset, mode, canaries, budget, name, MCP servers)
  listing()         the options a project file may hold, each with its help, its value, an example and its group, and the
                    keys of the file with an example - what the completion of the editors offers
  skeleton(AGENT)  the text of a new file
  candidates(OPTION)  names this machine knows for an option's value (LLM servers, MCP servers, kits ...)

`sandbox-ai wizard check FILE|-` and `sandbox-ai wizard options` give the same on the command line (--json: for the app
and the web interface). Nothing here writes a file or trusts one: the editors write, the launcher's trust question is the
launcher's own.

Standard library only; the launcher (agent_sandbox.py) is loaded where its parser is needed.
"""
import argparse
import bisect
import contextlib
import difflib
import importlib.util
import io
import json
import os
import re
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOADING = threading.RLock()
LAUNCHER = None  # the launcher module: use_launcher() hands over one a program has loaded already
MODULES = {}

KEYS = {
    "version": ("the number 1", "1", True),
    "agent": ("the agent this file is for (one start reads one agent's file)", '"claude"', True),
    "options": ("start options, as on the command line: an option, then its value as the next string", '["--allow-host", "example.org"]', False),
    "agent_args": ("what is handed to the agent itself, after --", '["--model", "opus"]', False),
    "workspaces": ("further folders beside this one (absolute, or starting with ~)", '["~/src/lib"]', False),
    "description": ("a line about the project, shown in the app", '"the billing service"', False),
    "mcp_servers": ("MCP servers this project defines, by name", '{"docs": {"command": ["mcp-docs"]}}', False),
    "rules": ("the project's own ruleset (rules for requests and tools)", '{"rules": []}', False),
    "log_debug": ("true: a start keeps a debug log", "true", False),
    "mode": ("the security mode: open, lax, low, medium, high or paranoid", '"high"', False),
    "canaries": ("false, or the categories of decoy files: credentials, home, workspace", '["credentials", "workspace"]', False),
    "name": ("the PROJECT part of the automatic names of its starts", '"billing"', False),
    "keep": ("true: a start keeps its HOME when it ends (resume brings it back)", "true", False),
    "budget": ("the most the model requests of a run may cost, in USD", "5", False),
    "login": ("the named login its starts use (sandbox-ai login AGENT --name NAME), or {AGENT: NAME}", '"work"', False),
}

# What a project file may not set, with what to use instead.
FORBIDDEN_HINTS = {
    "--mode": 'the key "mode" chooses the security mode', "--rules": 'the key "rules" holds the project\'s ruleset',
    "--workspace": 'the key "workspaces" lists further folders (this folder is the first)',
    "--name": "the session's name is chosen at the start", "--project-name": 'the key "name" sets it',
    "--config": "a start names its project file itself", "--no-config": "a start names its project file itself",
}

# One example value per option that takes one (what the completion inserts); the others come from EXAMPLE_BY_METAVAR.
EXAMPLES = {
    "--preset": "pypi", "--preset-value": "KEY=VALUE", "--hide": ".env", "--mount": "~/data:/mnt/data:ro",
    "--copy": "~/.gitconfig:.gitconfig", "--state-dir": "~/.local/state/my-project", "--checkpoint-every": "30",
    "--allow-host": "example.org", "--allow-domain": "example.org", "--allow-shared-wildcard": "*.example.org",
    "--allow-net": "10.0.0.0/8", "--allow-tcp": "192.168.1.10:11434", "--allow-udp": "192.0.2.10:161",
    "--allow-host-port": "5432", "--nameserver": "1.1.1.1",
    "--subnet": "10.89.0.0/24", "--subnet6": "fd00:89::/64", "--network": "my-network", "--ip": "10.89.0.10",
    "--ip6": "fd00:89::10", "--vpn": "work", "--vpn-bypass-tcp": "10.0.0.5:22", "--ask-timeout": "120",
    "--allow-http": "api.example.org GET,HEAD /v1/*", "--privacy-rules": "~/privacy", "--no-inspect": "example.org",
    "--upstream-ca": "example.org=~/ca.pem", "--canaries": "credentials,workspace", "--allow-package": "pypi:requests@2.32.3",
    "--package-registry": "nexus.example.org/repository/npm-all=npm",
    "--dns-lists": "ads", "--decide": "new-packages=ask", "--pentest-profile": "recon-passive",
    "--pentest-scope": "*.example.org", "--pentest-rate": "5", "--pentest-window": "2026-12-01T09:00:00+01:00,2026-12-15T18:00:00+01:00",
    "--allow-send": "token@example.org", "--budget": "5", "--identity": "work",
    "--git-token-env": "https://github.com=GITHUB_TOKEN", "--git-token-file": "https://github.com=~/.github-token",
    "--git-token-secret": "https://github.com=github", "--git-credentials": "~/.git-credentials", "--model": "opus",
    "--effort": "high", "--local-config": "~/.claude", "--llm": "lab:qwen2.5-coder", "--use-case": "coding",
    "--llm-models": "all", "--llm-via": "11434", "--llm-param": "temperature=0.2", "--llm-tools": "core",
    "--llm-for": "codex=qwen2.5-coder", "--llm-traffic-limit": "50", "--auth-file": "~/auth.json",
    "--import-codex-auth": "~/.codex/auth.json", "--env": "HTTP_PROXY", "--secret-env": "API_TOKEN=my-secret",
    "--api-key": "api.example.org=EXAMPLE_KEY", "--publish": "npm", "--mcp": "docs", "--mcp-limits": "docs:memory=1g,cpus=1",
    "--mcp-mount": "docs:/data=~/docs:ro", "--mcp-env": "docs:TOKEN=abc", "--mcp-service": "docs:DB=postgres:5432",
    "--helper": "codex", "--ssh-key": "deploy", "--with": "codex", "--kit": "my-kit", "--kit-dir": "~/kits/my-kit",
    "--skip-kit": "default-skills", "--name-style": "project", "--gui-screen": "1280x800x24", "--gui-vnc": "~/vnc",
    "--browser": "chromium", "--browser-profile": "fresh", "--cairn-workers": "claude,codex", "--cairn-origin": "an issue",
    "--cairn-goal": "fix the failing tests", "--cairn-hint": "start with the parser", "--artex-port": "8765",
    "--device": "usb:1234:5678", "--memory": "4g", "--swap": "2g", "--cpus": "2", "--pids": "2048", "--tmp-size": "2g",
    "--image": "my-image", "--image-variant": "node", "--service": "postgres", "--podman-url": "unix:///run/user/1000/podman/podman.sock",
    "--binary": "/usr/bin/podman", "--runtime": "~/runtime", "--toolchain": "node@22", "--log-dir": "~/logs",
    "--hermes-enable": "web", "--qwen-enable": "web", "--goose-enable": "web", "--openhands-enable": "web",
    "--nanobot-enable": "web", "--letta-enable": "web", "--opencode2-enable": "web", "--pi-enable": "web",
    "--omp-enable": "web", "--vibe-enable": "model-catalog",
    "--zcode-enable": "catalog",
}
EXAMPLE_BY_METAVAR = (("HOST", "example.org"), ("DOMAIN", "example.org"), ("CIDR", "10.0.0.0/8"), ("PORT", "8080"),
                      ("DIR", "~/src/lib"), ("FILE", "~/file.json"), ("PATH", "~/data"), ("SIZE", "4g"),
                      ("SECONDS", "60"), ("MINUTES", "30"), ("URL", "https://example.org"), ("NAME", "my-name"),
                      ("N", "2"), ("USD", "5"), ("TEXT", "text"))


# What the JSON parser says, in words that tell what to do (the keys are Python's own messages).
SYNTAX_WORDS = {
    "Invalid control character at": "a string is not closed: its closing quote is missing before the end of the line",
    "Unterminated string starting at": "a string is not closed: its closing quote is missing",
    "Expecting value": "a value is missing here (a comma left at the end of a list or object?)",
    "Expecting ',' delimiter": "a comma is missing here, or something is left over",
    "Expecting ':' delimiter": "a colon is missing between a key and its value",
    "Expecting property name enclosed in double quotes": "a key in double quotes is expected here (a comma left at the "
                                                         "end of an object?)",
    "Extra data": "something follows the end of the JSON object",
    "Invalid control character": "a line break or control character inside a string",
}


def use_launcher(module):
    """The launcher module a program has loaded already (the app's): its parser is not built twice."""
    global LAUNCHER
    LAUNCHER = module


def launcher():
    global LAUNCHER
    if LAUNCHER is None:
        with LOADING:
            if LAUNCHER is None:
                spec = importlib.util.spec_from_file_location("agent_sandbox_for_projectfile", HERE / "agent_sandbox.py")
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                LAUNCHER = loaded
    return LAUNCHER


def module(name):
    """sandbox-ai's module NAME (completion, mcp), loaded once."""
    with LOADING:
        if name not in MODULES:
            spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_projectfile", HERE / f"{name}.py")
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            MODULES[name] = loaded
        return MODULES[name]


# -- the text with positions --

class Node:
    """A value of the JSON text with where it stands: KIND "object", "array", "string", "number", "literal"; START and END
    offsets (END exclusive); VALUE for a string, number or literal; ITEMS for an array; PAIRS [(key node, value node)]."""
    __slots__ = ("kind", "start", "end", "value", "items", "pairs")

    def __init__(self, kind, start, end, value=None, items=None, pairs=None):
        self.kind, self.start, self.end, self.value, self.items, self.pairs = kind, start, end, value, items or [], pairs or []


WHITE = " \t\n\r"
NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|NaN|-?Infinity")
LITERALS = ("true", "false", "null")


def tree_of(text):
    """The Node of TEXT, which json.loads has accepted already (so nothing here is checked again)."""
    position = [0]

    def skip():
        while position[0] < len(text) and text[position[0]] in WHITE:
            position[0] += 1

    def value():
        skip()
        start = position[0]
        char = text[start]
        if char == "{":
            position[0] += 1
            pairs = []
            while True:
                skip()
                if text[position[0]] == "}":
                    position[0] += 1
                    break
                if text[position[0]] == ",":
                    position[0] += 1
                    continue
                key = value()
                skip()
                position[0] += 1  # the colon
                pairs.append((key, value()))
            return Node("object", start, position[0], pairs=pairs)
        if char == "[":
            position[0] += 1
            items = []
            while True:
                skip()
                if text[position[0]] == "]":
                    position[0] += 1
                    break
                if text[position[0]] == ",":
                    position[0] += 1
                    continue
                items.append(value())
            return Node("array", start, position[0], items=items)
        if char == '"':
            index = start + 1
            while text[index] != '"':
                index += 2 if text[index] == "\\" else 1
            position[0] = index + 1
            return Node("string", start, position[0], json.loads(text[start:position[0]]))
        found = NUMBER.match(text, start)
        if found:
            position[0] = found.end()
            return Node("number", start, position[0], json.loads(found.group()))
        for word in LITERALS:
            if text.startswith(word, start):
                position[0] = start + len(word)
                return Node("literal", start, position[0], json.loads(word))
        raise ValueError("not a JSON value")
    return value()


def line_starts(text):
    starts, index = [0], text.find("\n")
    while index != -1:
        starts.append(index + 1)
        index = text.find("\n", index + 1)
    return starts


def where(starts, offset):
    """(line, column) 1-based of OFFSET."""
    line = max(0, min(len(starts) - 1, bisect.bisect_right(starts, offset) - 1))
    return line + 1, offset - starts[line] + 1


class Problems:
    """The problems found in TEXT, each with its place."""

    def __init__(self, text):
        self.text, self.starts, self.found = text, line_starts(text), []

    def add(self, start, end, message, severity="error", path=""):
        end = max(end, start)
        line, column = where(self.starts, start)
        end_line, end_column = where(self.starts, end)
        entry = {"severity": severity, "message": message, "line": line, "column": column, "end_line": end_line,
                 "end_column": end_column, "offset": start, "end": end, "path": path}
        if entry not in self.found:
            self.found.append(entry)

    def node(self, node, message, severity="error", path=""):
        self.add(node.start, node.end, message, severity, path)


def near(word, choices):
    found = difflib.get_close_matches(str(word), list(choices), 1, 0.6)
    return f" (did you mean {found[0]}?)" if found else ""


def plain(value):
    return json.dumps(value, ensure_ascii=False)


# -- the file's structure --

def check(text, remote=False):
    """{"ok": bool (no error; warnings may be), "errors": [...], "warnings": [...], "problems": [all, in order]}: each
    problem {"severity", "message", "line", "column", "end_line", "end_column", "offset", "end", "path"} (offsets are
    characters of TEXT, lines and columns count from 1). REMOTE: the file is another machine's: what depends on this
    machine's files (a path option's own check) is left out."""
    launcher_ = launcher()
    problems = Problems(text)
    if len(text.encode("utf-8", "replace")) > launcher_.CONFIG_LIMIT:
        problems.add(0, 0, f"the file is longer than {launcher_.CONFIG_LIMIT} bytes: a start does not read it")
    try:
        document = json.loads(text)
        # (the walk too: from Python 3.12 on json.loads reads thousands of levels, which this module's own walk does not)
        root = tree_of(text)
    except json.JSONDecodeError as exc:
        end = min(len(text), exc.pos + 1)
        problems.add(exc.pos, end, f"not valid JSON: {SYNTAX_WORDS.get(exc.msg, exc.msg)}")
        return result(problems)
    except RecursionError:
        problems.add(0, 0, "not valid JSON: nested too deep")
        return result(problems)
    if not isinstance(document, dict):
        problems.node(root, "a project file is one JSON object: { \"version\": 1, \"agent\": ... }")
        return result(problems)
    pairs = {}
    for key, value in root.pairs:
        if key.value in pairs:
            problems.node(key, f"the key {plain(key.value)} is there twice: the last one counts", "warning")
        pairs[key.value] = value
    keys = {key.value: key for key, _value in root.pairs}
    brace = Node("object", root.start, root.start + 1)
    for name, key in keys.items():
        if name not in launcher_.CONFIG_KEYS:
            problems.node(key, f"unknown key {plain(name)}{near(name, launcher_.CONFIG_KEYS)}: the keys are "
                          + ", ".join(sorted(launcher_.CONFIG_KEYS)), path=name)
    if "version" not in pairs:
        problems.node(brace, 'missing "version": 1')
    elif pairs["version"].kind != "number" or document["version"] != 1 or isinstance(document["version"], bool):
        problems.node(pairs["version"], 'the version is 1: "version": 1', path="version")
    agents = sorted(launcher_.AGENT_PROGRAMS)
    if "agent" not in pairs:
        problems.node(brace, f'missing "agent": one of {", ".join(agents)}')
    elif document["agent"] not in agents or pairs["agent"].kind != "string":
        problems.node(pairs["agent"], f"the agent is one of {', '.join(agents)}, not {plain(document['agent'])}"
                      + (near(document["agent"], agents) if isinstance(document["agent"], str) else ""), path="agent")
    strings_ok = {}
    for name in ("options", "agent_args", "workspaces"):
        node = pairs.get(name)
        if node is None:
            continue
        if node.kind != "array":
            problems.node(node, f"{name} is a list of strings: [\"...\", \"...\"]", path=name)
            continue
        strings_ok[name] = True
        for index, item in enumerate(node.items):
            if item.kind != "string":
                strings_ok[name] = False
                problems.node(item, f"{name} holds strings only, not {plain(item.value) if item.kind != 'object' and item.kind != 'array' else item.kind}",
                              path=f"{name}[{index}]")
    if strings_ok.get("options"):
        check_options(problems, pairs["options"], remote)
    if strings_ok.get("workspaces"):
        for index, item in enumerate(pairs["workspaces"].items):
            if not os.path.isabs(os.path.expanduser(item.value)):
                problems.node(item, f"use an absolute path (or ~/...), not {plain(item.value)}", path=f"workspaces[{index}]")
            if "," in item.value:
                problems.node(item, "a workspace cannot contain a comma", path=f"workspaces[{index}]")
    if "description" in pairs and pairs["description"].kind != "string":
        problems.node(pairs["description"], "the description is a string", path="description")
    if "mode" in pairs:
        try:
            launcher_.MODES.check_name(document["mode"], "mode")
        except ValueError as exc:
            problems.node(pairs["mode"], str(exc).partition(": ")[2] or str(exc), path="mode")
    guarded(problems, pairs, "rules", lambda value: launcher_.RUNTIME.Ruleset.validated(value, "rules"), launcher_)
    for name in ("log_debug", "keep"):
        if name in pairs and not isinstance(document[name], bool):
            problems.node(pairs[name], f"{name} is true or false", path=name)
    if "canaries" in pairs:
        value = document["canaries"]
        if not (value is False or isinstance(value, list)):
            problems.node(pairs["canaries"], "canaries is false or a list of categories (credentials, home, workspace)",
                          path="canaries")
        else:
            guarded(problems, pairs, "canaries", lambda value: launcher_.load_canary_module().parse_categories(value, "canaries"),
                    launcher_)
    guarded(problems, pairs, "budget", lambda value: launcher_.budget_usd(value, "budget"), launcher_)
    if "login" in pairs and launcher_.login_setting_problem(document["login"]):
        problems.node(pairs["login"], launcher_.login_setting_problem(document["login"]), path="login")
    if "name" in pairs and not (isinstance(document["name"], str) and re.fullmatch(launcher_.SESSION_NAME, document["name"])):
        problems.node(pairs["name"], "the name is 1-40 letters, digits, '_', '.' or '-', starting with a letter or digit",
                      path="name")
    if "mcp_servers" in pairs:
        if pairs["mcp_servers"].kind != "object":
            problems.node(pairs["mcp_servers"], "mcp_servers is an object: its servers by name", path="mcp_servers")
        else:
            guarded(problems, pairs, "mcp_servers", lambda value: module("mcp").validated(value, "mcp_servers"), launcher_)
    return result(problems)


def guarded(problems, pairs, name, check_value, launcher_):
    """check_value(the key's value), whose ValueError and the launcher's own errors are the message at the key's value."""
    if name not in pairs:
        return
    node = pairs[name]
    try:
        value = json.loads(problems.text[node.start:node.end])
        check_value(value)
    except (ValueError, argparse.ArgumentTypeError, getattr(launcher_.RUNTIME, "RuleError", ValueError), TypeError,
            RecursionError) as exc:
        message = str(exc)
        problems.node(node, message.partition(f"{name}: ")[2] or message, path=name)


def result(problems):
    found = sorted(problems.found, key=lambda entry: (entry["offset"], entry["severity"] != "error"))
    errors = [entry for entry in found if entry["severity"] == "error"]
    return {"ok": not errors, "errors": errors, "warnings": [entry for entry in found if entry["severity"] != "error"],
            "problems": found}


# -- the options, one by one --

def option_table():
    """{every option string: its argparse action}, as the launcher's parser has them."""
    return launcher().option_actions()


def takes_value(action):
    return action.nargs != 0


def optional_value(action):
    return action.nargs == "?"


def looks_like_option(token):
    return token.startswith("-") and not re.fullmatch(r"-\d[\d.]*", token) and token != "-"


def long_name(action):
    return next((name for name in action.option_strings if name.startswith("--")), action.option_strings[0])


def check_options(problems, node, remote):
    """The tokens of the "options" list NODE, walked as the launcher walks them."""
    launcher_ = launcher()
    actions = option_table()
    names = sorted({long_name(action) for action in actions.values()})
    tokens = node.items
    index, clean = 0, True
    relative = launcher_.PATH_OPTIONS
    while index < len(tokens):
        token = tokens[index]
        text, path = token.value, f"options[{index}]"
        index += 1
        if text == "--":
            problems.node(token, 'the agent\'s own arguments go in "agent_args", not after -- in the options', path=path)
            clean = False
            break
        if not text.startswith("-") or text == "-":
            problems.node(token, f"{plain(text)} is no option: a value follows its option, and each option starts with -- "
                          "(a value without its option has been left over)", path=path)
            clean = False
            continue
        name, equals, attached = text.partition("=")
        name = launcher_.OPTION_ALIASES.get(name, name)
        action = actions.get(name)
        if action is None and not text.startswith("--"):
            try:  # a bundle of short flags, or a short one with its value attached (-Dn, -w/dir)
                expanded = launcher_.canonical_options([text])
            except (ValueError, SystemExit, KeyError, IndexError):
                expanded = []
            if expanded and expanded[0] != text and all(part in actions for part in expanded[:1]):
                if len(expanded) == 1 and takes_value(actions[expanded[0]]) and not optional_value(actions[expanded[0]]):
                    pass  # its value is the next string
                else:
                    continue
                action = actions[expanded[0]]
        if action is None:
            problems.node(token, f"unknown option {plain(name)}{near(name, names)}", path=path)
            clean = False
            if not equals and index < len(tokens) and not looks_like_option(tokens[index].value):
                index += 1  # (its value, if it has one: not said again as a value without its option)
            continue
        long = long_name(action)
        refused = next((flag for flag in launcher_.CONFIG_FORBIDDEN if long == flag or name == flag), None)
        if refused:
            hint = FORBIDDEN_HINTS.get(refused)
            problems.node(token, f"{long} is not allowed in a project file" + (f": {hint}" if hint else ""), path=path)
            clean = False
        if action.help == argparse.SUPPRESS and not refused:
            problems.node(token, f"{long} is an internal option: a start accepts it, nothing documents it", "warning", path=path)
        if not takes_value(action):
            if equals:
                problems.node(token, f"{long} takes no value: remove ={attached}", path=path)
                clean = False
            continue
        if equals:
            value, value_node, value_path = attached, token, path
        else:
            following = tokens[index] if index < len(tokens) else None
            if following is not None and not looks_like_option(following.value):
                value, value_node, value_path = following.value, following, f"options[{index}]"
                index += 1
            elif optional_value(action):
                continue  # the bare form: --browser alone is --browser=chromium
            else:
                what = f" ({action.metavar})" if isinstance(action.metavar, str) else ""
                problems.node(token, f"{long} needs a value{what}: put it in the next string, or write {long}=VALUE",
                              path=path)
                clean = False
                continue
        clean = check_value(problems, long, action, value, value_node, remote, value_path, relative) and clean
    if clean:
        whole(problems, node, tokens)


def check_value(problems, long, action, value, value_node, remote, path, path_options):
    """The value VALUE of the option LONG by what the launcher takes of it: its choices, its type, a path made absolute.
    False when it is refused."""
    launcher_ = launcher()
    if long == "--llm-traffic" and value == "all":
        problems.node(value_node, "--llm-traffic all is not allowed in a project file: only your command line or "
                      "~/.config/sandbox-ai/defaults.json records the cloud providers' traffic", path=path)
        return False
    if action.choices and value not in action.choices:
        problems.node(value_node, f"{long}: {plain(value)} is not one of {', '.join(map(str, action.choices))}"
                      + near(value, [str(choice) for choice in action.choices]), path=path)
        return False
    if action.type is not None and not (remote and long in path_options):
        try:
            action.type(value)
        except argparse.ArgumentTypeError as exc:
            problems.node(value_node, str(exc) or f"{long}: {plain(value)} is not a valid value", path=path)
            return False
        except (ValueError, TypeError, OSError) as exc:
            problems.node(value_node, f"{long}: {plain(value)}: {exc}" if str(exc) else f"{long}: {plain(value)} is not a valid value",
                          path=path)
            return False
    if long in path_options:
        try:
            part = path_options[long](value)
        except (ValueError, TypeError):
            part = value
        if part and not os.path.isabs(os.path.expanduser(part)):
            problems.node(value_node, f"{long}: use an absolute path (or ~/...), not {plain(part)}: a relative one would "
                          "resolve against wherever the launcher starts", path=path)
            return False
    return True


def whole(problems, node, tokens):
    """The options as one command line to the launcher's own parser: a refusal that no single option shows (two that
    exclude each other). Said at the list."""
    launcher_ = launcher()
    parser = launcher_.shared_parser()
    quiet = io.StringIO()
    try:
        with contextlib.redirect_stderr(quiet), contextlib.redirect_stdout(io.StringIO()):
            parser.parse_args(["claude", *launcher_.canonical_options([token.value for token in tokens])])
    except SystemExit:
        message = quiet.getvalue().strip().splitlines()[-1:] or ["the launcher refuses these options"]
        problems.node(node, "the launcher refuses these options: " + re.sub(r"^\S+: error: ", "", message[0]), path="options")
    except (ValueError, TypeError, argparse.ArgumentError) as exc:
        problems.node(node, f"the launcher refuses these options: {exc}", path="options")


# -- what can be typed --

def kind_of(action):
    """How a value is given: "flag", "choices", "names" (this machine knows some: candidates()), "path" or "free"."""
    if not takes_value(action):
        return "flag"
    if action.choices:
        return "choices"
    try:
        found = module("completion").provider("", None, action)
    except Exception:  # noqa: BLE001 - what the completion cannot say: typed freely
        found = None
    return found if found in ("names", "path", "free") else "free"


def example_of(action, long):
    """One value that is valid for the option: its own example, one of its choices, or one of its value's shape."""
    if long in EXAMPLES:
        return EXAMPLES[long]
    if action.choices:
        return str(next(iter(action.choices)))
    metavar = action.metavar if isinstance(action.metavar, str) else ""
    upper = metavar.upper()
    for part, example in EXAMPLE_BY_METAVAR:
        if part in upper:
            return example
    return ""


def listing():
    """{"options": [...], "keys": [...], "agents": [...]}: each option {"name", "short" (list), "aliases", "group", "help",
    "value" (METAVAR or None), "optional_value", "kind", "choices", "repeatable", "example" (a value, "" for a flag),
    "tokens" (what is typed: ["--allow-host", "example.org"]), "agents" (the agent this one is only for, or None)}; each
    key {"name", "help", "example" (the JSON of its value), "required"}. Only what a project file may hold."""
    launcher_ = launcher()
    parser = launcher_.shared_parser()
    forbidden = set(launcher_.CONFIG_FORBIDDEN)
    options, seen = [], set()
    for group in parser._action_groups:
        for action in group._group_actions:
            if not action.option_strings or id(action) in seen:
                continue
            seen.add(id(action))
            long = long_name(action)
            if action.help == argparse.SUPPRESS or long in forbidden or isinstance(action, (argparse._HelpAction, argparse._VersionAction)):
                continue
            kind = kind_of(action)
            example = "" if kind == "flag" else example_of(action, long)
            text = " ".join(str(action.help or "").split())
            options.append({
                "name": long, "short": [name for name in action.option_strings if not name.startswith("--")],
                "aliases": [name for name in action.option_strings if name.startswith("--") and name != long],
                "group": group.title or "", "help": text,
                "value": (str(action.metavar).strip("'") if isinstance(action.metavar, str) else
                          (action.dest.upper() if kind != "flag" else None)),
                "optional_value": optional_value(action), "kind": kind,
                "choices": [str(choice) for choice in action.choices] if action.choices else [],
                "repeatable": isinstance(action, (argparse._AppendAction, argparse._ExtendAction, argparse._AppendConstAction))
                or type(action).__name__ == "ListOption",
                "example": example, "tokens": [long, example] if kind != "flag" else [long],
                "agents": next((agent for agent in sorted(launcher_.AGENT_PROGRAMS) if long == f"--{agent}-enable"), None)})
    keys = [{"name": name, "help": help_text, "example": example, "required": required}
            for name, (help_text, example, required) in KEYS.items()]
    try:
        categories = list(launcher_.load_canary_module().CATEGORIES)
    except (AttributeError, OSError, ImportError):
        categories = ["credentials", "home", "workspace"]
    return {"options": options, "keys": keys, "agents": sorted(launcher_.AGENT_PROGRAMS),
            "modes": list(launcher_.MODES.NAMES), "categories": categories}


def candidates(option):
    """The names this machine has for the value of OPTION (an LLM server for --llm, a kit for --kit ...), sorted; [] where
    it knows none. Nothing is asked of the network or of a keyring."""
    try:
        completion = module("completion")
        provider = completion.VALUES.get(option)
        found = provider() if provider is not None else []
    except Exception:  # noqa: BLE001 - names are an extra: none rather than a failure
        found = []
    return [name for name in (found or []) if isinstance(name, str) and not name.startswith("__")]


def skeleton(agent="claude"):
    """The text of a new project file for AGENT."""
    return json.dumps({"version": 1, "agent": agent, "options": []}, indent=2) + "\n"


def lines(report, name="project file"):
    """The problems of a check() REPORT as the lines `NAME:LINE:COLUMN: severity: message`."""
    return [f"{name}:{entry['line']}:{entry['column']}: {entry['severity']}: {entry['message']}"
            for entry in report["problems"]]


def check_command(path, remote=False, as_json=False, stdin=None, out=None):
    """`sandbox-ai wizard check [--remote] [--json] FILE|-`: 0 when the file has no error, 1 when it has, 2 unreadable."""
    out = out or sys.stdout
    try:
        data = (stdin or sys.stdin).read() if str(path) == "-" else Path(path).expanduser().read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"sandbox-ai wizard check: {exc}", file=sys.stderr)
        return 2
    report = check(data, remote=remote)
    if as_json:
        print(json.dumps(report, indent=2), file=out)
    else:
        for line in lines(report, "stdin" if str(path) == "-" else str(path)):
            print(line, file=out)
        if report["ok"]:
            print("ok" + (f" ({len(report['warnings'])} warnings)" if report["warnings"] else ""), file=out)
    return 0 if report["ok"] else 1


def options_command(prefix="", values=None, as_json=False, out=None):
    """`sandbox-ai wizard options [PREFIX] [--values OPTION] [--json]`: the options (and keys) a project file may hold whose
    name starts with PREFIX, each with its help and an example; --values: the names this machine has for OPTION's value."""
    out = out or sys.stdout
    if values is not None:
        found = candidates(values)
        print(json.dumps(found, indent=2) if as_json else "\n".join(found), file=out)
        return 0
    data = listing()
    wanted = prefix.lower()
    data["options"] = [entry for entry in data["options"]
                       if not wanted or any(name.startswith(wanted) for name in [entry["name"], *entry["aliases"], *entry["short"]])]
    data["keys"] = [entry for entry in data["keys"] if not wanted or entry["name"].startswith(wanted.lstrip("-"))]
    if as_json:
        print(json.dumps(data, indent=2), file=out)
        return 0
    t = module("textout")
    say = lambda line: print(line, file=out)  # noqa: E731
    colour = t.colour_enabled(out)
    # (each option's name bold, its help wrapped at the terminal's width under it, its example dimmed - before: one
    # line of up to 400 characters each)
    for entry in data["options"]:
        say(t.style(f"{entry['name']}{' ' + entry['value'] if entry['value'] else ''}", "bold", colour))
        t.paragraph(entry["help"], out=say, indent=4, colour=colour)
        t.paragraph(f"e.g. {json.dumps(entry['tokens'])}", "muted", say, indent=4, colour=colour)
    for entry in data["keys"]:
        say(t.style(entry["name"], "bold", colour))
        t.paragraph(entry["help"], out=say, indent=4, colour=colour)
        t.paragraph(f"e.g. \"{entry['name']}\": {entry['example']}", "muted", say, indent=4, colour=colour)
    return 0
