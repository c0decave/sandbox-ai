#!/usr/bin/env python3
"""Kits, project memory and plugin declarations for agent sandboxes.

A kit is a directory with one subdirectory per agent (claude/, codex/, opencode/, hermes/). Each holds
any of: skills/, agents/, commands/, prompts/ (whatever the agent knows), a memory template
(CLAUDE.md or AGENTS.md), marketplaces.json and hooks/ (the agent's hooks, which run only once
you approved them: see stage_hooks). Every sandbox gets the default kit
(~/.local/share/sandbox-ai/home/AGENT, created from the templates on first use) plus the kits
named with --kit NAME (~/.local/share/sandbox-ai/kits/NAME/AGENT) and --kit-dir DIR (DIR/AGENT).
Entries of all kits are merged; one name from two kits is an error, never silently replaced.
Skills, agents, commands and prompts reach the sandbox as a read-only snapshot.

Project memory (the agent's memory file and Claude's auto memory) lives per project in
~/.local/state/sandbox-ai/memory/PROJECT-HASH/AGENT. The first run of a project takes the memory
template from the kits once; afterwards the file belongs to the project. The sandbox works on a
copy; after the run, what the agent changed goes back to the project's memory, never to a kit.

Standard library only; the launcher passes in its own checks where host paths are involved.
"""
import contextlib
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import stat
import tempfile
import time


def _lazy_regex():
    """LazyRegex (lazyre.py: a pattern compiled at its first use, not at import), the one copy of this process."""
    import sys
    loaded = sys.modules.get("sandbox_ai_lazyre")
    if loaded is None:
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "sandbox_ai_lazyre", os.path.join(os.path.dirname(os.path.realpath(__file__)), "lazyre.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_lazyre", loaded)
    return loaded.LazyRegex


LazyRegex = _lazy_regex()

HERE = Path(__file__).resolve().parent
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
TEMPLATES = HERE / "templates"
# Shipped with sandbox-ai and part of every sandbox: the sandbox-ai skill. An entry of the same name in
# a kit replaces it (unlike two kits, which may not share a name).
BUILTIN = HERE / "builtin"
BUILTIN_LABEL = "built-in"
# Named kits shipped with sandbox-ai (--kit NAME), in BUILTIN_KITS/NAME/AGENT. A kit NAME of the user's
# for the same agent replaces it. Their plugins are installed only on request (plugins claude --kit NAME).
BUILTIN_KITS = BUILTIN / "kits"
# A built-in kit's skills/ beside its agent folders, shared by each agent folder of that kit that holds this marker:
# third-party skills vendored once for Claude Code, Codex and OpenCode (their provenance in the kit's kit.json, their
# review in docs/skills-review.md). Only sandbox-ai's own kits have it; in a kit of yours the marker means nothing.
SHARED_SKILLS_MARKER = ".shared-skills"
# sandbox-ai's own Claude plugin marketplace, mounted read-only at the same place in every Claude sandbox.
MARKETPLACE = HERE / "marketplace"
MARKETPLACE_TARGET = "/sandbox/marketplace"

# Kit directory -> sandbox HOME directory, per agent; all of them read-only in the sandbox.
LAYOUT = {
    "claude": {"skills": ".claude/skills", "agents": ".claude/agents", "commands": ".claude/commands"},
    "codex": {"skills": ".agents/skills", "prompts": ".codex/prompts"},
    "opencode": {"skills": ".config/opencode/skills", "agents": ".config/opencode/agents",
                 "commands": ".config/opencode/commands"},
    # OpenCode 2 reads the same folders of its global configuration as OpenCode 1 (its own HOMEs: never both).
    "opencode2": {"skills": ".config/opencode/skills", "agents": ".config/opencode/agents",
                  "commands": ".config/opencode/commands"},
    # Hermes writes its own skills into ~/.hermes/skills; the kits' are its external skills (hermes.py,
    # skills.external_dirs), where the agent cannot change them.
    "hermes": {"skills": ".agents/skills"},
    # DSH scans ~/.dsh/skills (its own) and the shared agents root ~/.agents/skills (the kits' and the sandbox-ai
    # skill's, read-only).
    "dsh": {"skills": ".agents/skills"},
    # Qwen Code writes its own agents and commands; only the kits' skills are mounted (~/.qwen/skills, read-only).
    "qwen": {"skills": ".qwen/skills"},
    # Goose finds skills in ~/.agents/skills (and ~/.config/goose/skills, its own); the kits' are read-only there.
    "goose": {"skills": ".agents/skills"},
    # OpenHands loads user skills from ~/.agents/skills (and ~/.openhands/skills, its own); the kits' are read-only.
    "openhands": {"skills": ".agents/skills"},
    # nanobot reads skills only from its workspace (~/.nanobot/workspace/skills): the kits' are mounted there,
    # read-only (as Qwen Code's), so nanobot writes no skill of its own in a sandbox.
    "nanobot": {"skills": ".nanobot/workspace/skills"},
    # Letta Code's global skills (~/.letta/skills); its own it learns go into the agent's memory (MemFS) or the
    # project's .agents/skills.
    "letta": {"skills": ".letta/skills"},
    # Pi finds skills in ~/.agents/skills (and ~/.pi/agent/skills, its own); the kits' are read-only there.
    "pi": {"skills": ".agents/skills"},
    # oh-my-pi reads ~/.agents/skills too (its "agents" provider); the kits' are read-only there.
    "omp": {"skills": ".agents/skills"},
    # Mistral Vibe reads ~/.agents/skills too (its global agents skills folder); the kits' are read-only there.
    "vibe": {"skills": ".agents/skills"},
    # ZCode reads ~/.agents/skills too (user skills, beside its own ~/.zcode/skills); the kits' are read-only there.
    "zcode": {"skills": ".agents/skills"},
}
# (name in a kit, sandbox HOME path) of the agent's own memory file.
MEMORY_FILE = {"claude": ("CLAUDE.md", ".claude/CLAUDE.md"), "codex": ("AGENTS.md", ".codex/AGENTS.md"),
               "opencode": ("AGENTS.md", ".config/opencode/AGENTS.md"),
               "opencode2": ("AGENTS.md", ".config/opencode/AGENTS.md"),
               # Hermes' own memory (its memory tool's MEMORY.md), kept per project like the others' memory files.
               "hermes": ("MEMORY.md", ".hermes/memories/MEMORY.md"),
               # DSH's user-global instructions ($DSH_HOME/AGENTS.md); Qwen Code's global context file.
               "dsh": ("AGENTS.md", ".dsh/AGENTS.md"), "qwen": ("QWEN.md", ".qwen/QWEN.md"),
               # Goose's global hints: ~/.config/goose/AGENTS.md, read at every start beside .goosehints.
               "goose": ("AGENTS.md", ".config/goose/AGENTS.md"),
               # OpenHands: a skill without triggers in its user skills (~/.openhands/skills) is in every conversation.
               "openhands": ("AGENTS.md", ".openhands/skills/AGENTS.md"),
               # nanobot's long-term memory (its workspace's memory/MEMORY.md, in its prompt every turn).
               "nanobot": ("MEMORY.md", ".nanobot/workspace/memory/MEMORY.md"),
               # Letta Code's own memory is its MemFS in the HOME (~/.letta/lc-local-backend); sandbox-ai's project
               # notes for it are ~/.letta/AGENTS.md, which the sandbox-ai skill tells it to read and keep.
               "letta": ("AGENTS.md", ".letta/AGENTS.md"),
               # Pi's user instructions (~/.pi/agent/AGENTS.md): Pi reads them at every start in every folder.
               "pi": ("AGENTS.md", ".pi/agent/AGENTS.md"),
               # oh-my-pi's user instructions (~/.omp/agent/AGENTS.md): read at every start in every folder.
               "omp": ("AGENTS.md", ".omp/agent/AGENTS.md"),
               # Mistral Vibe's user-level instructions ($VIBE_HOME/AGENTS.md): in its system prompt of every session.
               "vibe": ("AGENTS.md", ".vibe/AGENTS.md"),
               # ZCode's user instructions (~/.zcode/AGENTS.md): read at every start.
               "zcode": ("AGENTS.md", ".zcode/AGENTS.md")}
# Claude keeps its auto memory per working directory, named after the path with "/" as "-";
# the first workspace is always /work.
AGENT_NAMES = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "opencode2": "OpenCode 2",
               "hermes": "Hermes",
               "dsh": "DeepSeek Harness", "qwen": "Qwen Code", "goose": "Goose",
               "openhands": "OpenHands",
               "nanobot": "nanobot",
               "letta": "Letta Code",
               "pi": "Pi",
               "omp": "oh-my-pi",
               "vibe": "Mistral Vibe",
               "zcode": "ZCode"}
MEMORY_DIRS = {"claude": (".claude/projects/-work/memory",), "codex": (), "opencode": (), "opencode2": (), "hermes": (), "dsh": (),
               "qwen": (), "goose": (), "openhands": (), "nanobot": (), "letta": (),
               "pi": (), "omp": (), "vibe": (), "zcode": ()}
PLUGINS_FILE = "marketplaces.json"
# The agents whose kits name plugins of Claude's marketplaces (NAME@MARKETPLACE), installed by Claude Code into one
# plugin store (plugin_store("claude"), `sandbox-ai plugins AGENT`) and given to each sandbox read-only: Claude Code
# and Codex read the same plugin folders (Codex 0.169.0 takes .codex-plugin/plugin.json, else .claude-plugin/plugin.json:
# codex-rs/exec-server-protocol DISCOVERABLE_PLUGIN_MANIFEST_PATHS), OpenCode 2 a plugin folder's server module.
STORE_AGENTS = ("claude", "codex", "opencode2")

KIT_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
PLUGIN_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
NPM_PLUGIN = r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*(?:@[A-Za-z0-9._^~<>=*+-]{1,64})?"
KIT_FILES, KIT_BYTES, KIT_DEPTH = 5000, 64 << 20, 16
MEMORY_FILES, MEMORY_BYTES = 1000, 16 << 20
TEMPLATE_LIMIT = 1 << 20
DECLARATION_LIMIT = 256 << 10


def data_root():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai"


def state_root():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "sandbox-ai"


def default_home(agent):
    """The default kit of AGENT: part of every sandbox unless --no-default-kit."""
    return data_root() / "home" / agent


def kits_dir():
    return data_root() / "kits"


def plugin_store(agent):
    """HOME of the sandbox that installs AGENT's plugins (sandbox-ai plugins AGENT)."""
    return data_root() / "plugins" / agent


def bad_name(name):
    """Why NAME cannot be a kit entry, or None. Hidden names are skipped without a word."""
    if any(ord(c) < 32 or ord(c) == 127 for c in name):
        return "its name holds control characters"
    if len(name) > 255:
        return "its name is too long"
    return None


def kit_path(name, agent):
    """The kit NAME for AGENT: the user's in the kits directory, else the built-in one of that name."""
    if not re.fullmatch(KIT_NAME, name):
        raise ValueError(f"--kit NAME: 1-64 letters, digits, '_', '.', '-' (not starting with '.' or '-'): {name!r}")
    path = kits_dir() / name / agent
    if not path.is_dir() and (BUILTIN_KITS / name / agent).is_dir():
        return BUILTIN_KITS / name / agent
    return path


def kit_names(root, agent=None):
    try:
        entries = sorted(os.scandir(root), key=lambda e: e.name)
    except OSError:
        return []
    return [e.name for e in entries if re.fullmatch(KIT_NAME, e.name) and e.is_dir()
            and (agent is None or (Path(e.path) / agent).is_dir())]


def builtin_kits(agent):
    """Names of the kits shipped with sandbox-ai for AGENT that no kit of the user's replaces."""
    return [name for name in kit_names(BUILTIN_KITS, agent) if not (kits_dir() / name / agent).is_dir()]


def available_kits(agent=None, builtin=True):
    """Names of the kits in the kits directory (those with a directory for AGENT, if given), and of the
    built-in kits unless BUILTIN is false."""
    own = kit_names(kits_dir(), agent)
    return sorted(set(own) | set(kit_names(BUILTIN_KITS, agent) if builtin else ()))


_DEFAULT_KITS = []


def default_kits():
    """Names of sandbox-ai's built-in kits that every start gets (kit.json "default": "on"): superpowers,
    security-audit and hallmark, for every agent, unless --no-default-kit or --skip-kit NAME."""
    if not _DEFAULT_KITS:
        for name in kit_names(BUILTIN_KITS):
            try:
                with open(BUILTIN_KITS / name / "kit.json", encoding="utf-8") as handle:
                    on = json.load(handle).get("default") == "on"
            except (OSError, ValueError, AttributeError, RecursionError):
                on = False
            if on:
                _DEFAULT_KITS.append(name)
        _DEFAULT_KITS.append(None)  # looked: an empty answer is kept too
    return [name for name in _DEFAULT_KITS if name]


# A kit that brings the same skills as a default kit: given with --kit, that default kit stays out.
REPLACES_DEFAULT = {"superpowers-plugin": "superpowers"}


def default_kit_sources(a):
    """[(label, directory)] of the default kits (default_kits) for this run: not with --no-default-kit, not one
    --skip-kit names, not one --kit names (it comes as that), not one a --kit replaces (REPLACES_DEFAULT), and only
    where the built-in kit has a folder for the agent."""
    if a.no_default_kit:
        return []
    given = set(getattr(a, "kit", ()) or ())
    left_out = set(getattr(a, "skip_kit", ()) or ()) | given | {REPLACES_DEFAULT[n] for n in given if n in REPLACES_DEFAULT}
    return [(f"built-in kit {name}", BUILTIN_KITS / name / a.agent) for name in default_kits()
            if name not in left_out and (BUILTIN_KITS / name / a.agent).is_dir()]


def replaceable(label):
    """A kit entry of LABEL that a later kit may replace (with a note), rather than the two being an error: the
    built-in skill and the default kits'."""
    return label == BUILTIN_LABEL or label.startswith("built-in kit ")


def sources(a):
    """[(label, directory)] of the kits for this run: the built-in one, the default kits (default_kit_sources), then
    the default kit of the user and the others."""
    agent, result = a.agent, []
    if not a.no_default_kit and (BUILTIN / agent).is_dir():
        result.append((BUILTIN_LABEL, BUILTIN / agent))
    result += default_kit_sources(a)
    if not a.no_default_kit and default_home(agent).is_dir():
        result.append(("home", default_home(agent)))
    for name in dict.fromkeys(a.kit):
        path = kit_path(name, agent)
        if not path.is_dir():
            known = ", ".join(available_kits(agent)) or "none"
            if name in kit_names(BUILTIN_KITS):
                usable = ", ".join(other for other in AGENTS if (BUILTIN_KITS / name / other).is_dir())
                raise ValueError(f"--kit {name}: sandbox-ai's built-in kit {name} is not available for {agent} "
                                 f"(only for {usable})")
            raise ValueError(f"--kit {name}: {path} does not exist (kits for {agent}: {known}); make it with sandbox-ai "
                             f"kits new {name}")
        result.append((f"kit {name}", path))
    for value in dict.fromkeys(a.kit_dir):
        path = Path(os.path.normpath(Path(value).expanduser().absolute())) / agent
        if not path.is_dir():
            raise ValueError(f"--kit-dir {value}: it has no {agent}/ directory")
        result.append((f"kit-dir {value}", path))
    return result


NEEDED_API_KEY = r"([a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?)=([A-Za-z_][A-Za-z0-9_]{0,63})"


def kit_needs(name):
    """What sandbox-ai's built-in kit NAME declares that its skills need from a start (kit.json "needs"):
    {"api_keys": [(HOST, VARIABLE)]} - a key its skills send to HOST, read from VARIABLE, which a start gives as
    `--api-key HOST=VARIABLE` (the key stays out of the sandbox). Empty lists for a kit without a declaration or one
    that cannot be read; a malformed entry is left out."""
    try:
        with open(BUILTIN_KITS / name / "kit.json", encoding="utf-8") as handle:
            needs = json.load(handle).get("needs") or {}
    except (OSError, ValueError, AttributeError, RecursionError):
        needs = {}
    found = []
    for entry in needs.get("api_keys") or [] if isinstance(needs, dict) else []:
        match = re.fullmatch(NEEDED_API_KEY, entry) if isinstance(entry, str) else None
        if match:
            found.append((match.group(1), match.group(2)))
    return {"api_keys": found}


def needs_missing(a, given_keys):
    """[(kit, host, variable)] of the built-in kits the start A names whose API keys (kit_needs) it gives in no way -
    neither --api-key nor --secret-env of that variable: what an --api-key HOST=VARIABLE added gives them."""
    found = []
    secret_env = {value.partition("=")[0] for value in getattr(a, "secret_env", None) or []}
    for name in dict.fromkeys(getattr(a, "kit", None) or []):
        try:
            if kit_path(name, a.agent).parent.parent != BUILTIN_KITS:
                continue
        except ValueError:
            continue
        found += [(name, host, variable) for host, variable in kit_needs(name)["api_keys"]
                  if (host, variable) not in given_keys and variable not in secret_env]
    return found


def needs_notes(a, given_keys, open_hosts):
    """Notes for the built-in kits the start A names (--kit) whose declared needs (kit_needs) it does not give: the
    option to add. GIVEN_KEYS: [(host, variable)] of its --api-key; OPEN_HOSTS: the host names it opens. A kit of the
    user's of the same name (it replaces the built-in one) declares nothing."""
    notes = []
    secret_env = {value.partition("=")[0] for value in getattr(a, "secret_env", None) or []}
    for name in dict.fromkeys(getattr(a, "kit", None) or []):
        try:
            if kit_path(name, a.agent).parent.parent != BUILTIN_KITS:
                continue
        except ValueError:
            continue
        for host, variable in kit_needs(name)["api_keys"]:
            if (host, variable) in given_keys:
                continue
            if variable in secret_env and host in open_hosts:
                continue
            if variable in secret_env:
                notes.append(f"kit {name}: --secret-env {variable} gives its skills the key, but {host} is not open: "
                             f"add --allow-host {host}, or give the key as --api-key {host}={variable} instead (it "
                             "then stays out of the sandbox)")
                continue
            notes.append(f"kit {name}: its skills call {host} with {variable}, which this start does not give: add "
                         f"--api-key {host}={variable} (the agent gets a placeholder, the connection proxy puts the key "
                         f"in on the wire; keep it first: sandbox-ai secrets set {variable})")
    return notes


def shared_skills(root):
    """The skills/ folder ROOT (an agent folder of a built-in kit, BUILTIN_KITS/NAME/AGENT) shares with the kit's
    other agent folders, or None: only a built-in kit's agent folder with the SHARED_SKILLS_MARKER file has one."""
    root = Path(root)
    if root.parent.parent != BUILTIN_KITS or not (root / SHARED_SKILLS_MARKER).is_file():
        return None
    folder = root.parent / "skills"
    return folder if folder.is_dir() and not folder.is_symlink() else None


_listed = __import__("threading").local()  # .folders while listings() holds (shared_folder)


@contextlib.contextmanager
def listings():
    """While it holds, scan lists a built-in kit's shared skills folder (shared_skills) once for all of the kit's
    agents: `kits list` scanned it again for each of them (12 agents: 12 times, half of its time)."""
    before = getattr(_listed, "folders", None)
    _listed.folders = {} if before is None else before
    try:
        yield
    finally:
        _listed.folders = before


def shared_folder(path):
    """[(name, its path, its SKILL.md is a file)] of the shared skills folder PATH, sorted, hidden names left out: listed
    once while listings() holds."""
    folders = getattr(_listed, "folders", None)
    found = folders.get(str(path)) if folders is not None else None
    if found is None:
        found = [(item.name, Path(item.path), (Path(item.path) / "SKILL.md").is_file())
                 for item in sorted(os.scandir(path), key=lambda e: e.name) if not item.name.startswith(".")]
        if folders is not None:
            folders[str(path)] = found
    return found


def scan(agent, kit_sources):
    """What the kits hold for AGENT: {"entries": {kind: {name: (label, path)}}, "memory": (label, path)
    or None, "plugins": [(label, path)], "notes": [...]}. A name in two kits is a ValueError."""
    entries = {kind: {} for kind in LAYOUT[agent]}
    memory, plugins, notes = None, [], []
    memory_name = MEMORY_FILE[agent][0]
    for label, root in kit_sources:
        try:
            children = [(child.name, Path(child.path)) for child in sorted(os.scandir(root), key=lambda e: e.name)]
        except OSError as exc:
            raise ValueError(f"{label}: cannot read {root}: {exc.strerror}") from None
        shared = shared_skills(root)
        if shared is not None and "skills" in entries:
            children.append(("skills", shared))
        for name, path in children:
            if name.startswith("."):
                continue
            if name in entries:
                if not path.is_dir():
                    raise ValueError(f"{label}: {path} must be a directory")
                listed = shared_folder(path) if shared is not None and path == shared else \
                    [(item.name, Path(item.path), None) for item in sorted(os.scandir(path), key=lambda e: e.name)
                     if not item.name.startswith(".")]
                for item, item_path, skill_file in listed:
                    problem = bad_name(item)
                    if problem:
                        notes.append(f"{label}: {name}/ entry skipped: {problem}")
                        continue
                    if item in entries[name] and entries[name][item][0] == BUILTIN_LABEL:
                        notes.append(f"{label}: {name[:-1]} {item} replaces the built-in one")
                    elif item in entries[name] and replaceable(entries[name][item][0]) \
                            and not replaceable(label):
                        notes.append(f"{label}: {name[:-1]} {item} replaces the one of the "
                                     f"{entries[name][item][0]}")
                    elif item in entries[name]:
                        raise ValueError(f"{name[:-1]} {item!r} comes from both {entries[name][item][0]} "
                                         f"and {label}; remove or rename one")
                    if name == "skills" and not (skill_file if skill_file is not None
                                                 else (item_path / "SKILL.md").is_file()):
                        notes.append(f"{label}: skill {item} has no SKILL.md; the agent may ignore it")
                    entries[name][item] = (label, item_path)
            elif name == memory_name:
                if not path.is_file():
                    raise ValueError(f"{label}: {path} must be a file")
                if memory:
                    raise ValueError(f"{memory_name} comes from both {memory[0]} and {label}; keep one")
                memory = (label, path)
            elif name == PLUGINS_FILE:
                plugins.append((label, path))
            elif name == HOOKS_DIR:
                continue  # the kit's hooks: stage_hooks, and only once approved
            else:
                known = ", ".join([*(f"{k}/" for k in LAYOUT[agent]), memory_name, PLUGINS_FILE, f"{HOOKS_DIR}/"])
                notes.append(f"{label}: {name} is not used for {agent} (known: {known})")
    return {"entries": entries, "memory": memory, "plugins": plugins, "notes": notes}


def summary(plan):
    """{kind: [names]} of a scan, for messages and the dry run."""
    return {kind: sorted(items) for kind, items in plan["entries"].items() if items}


# --- skill descriptions: the limit of 1024 characters -----------------------------------------------------------------
#
# A SKILL.md's description may be at most 1024 characters for Codex and OpenCode (the agentskills.io format both follow;
# tests/test_vendored_skills.py holds every shipped skill to it). Claude Code takes longer ones. A vendored file is never
# edited, so where the limit holds the staged copy gets a shortened description (stage(); the kit's own file stays as it
# is). Of the 15 agents only Claude Code is known to accept a long one: for each other agent the limit is assumed -
# Codex and OpenCode enforce it, OpenCode 2 is OpenCode's successor with the same skill loader, the rest follow the
# agentskills.io format or are unknown, and cutting a description is harmless where it was not needed.
SKILL_DESCRIPTION_LIMIT = 1024
NO_DESCRIPTION_LIMIT = ("claude",)
ELLIPSIS = "…"
FRONT_MATTER = LazyRegex(r"\A---[ \t]*\r?\n(.*?\r?\n)---[ \t]*(?:\r?\n|\Z)", re.S)
ABBREVIATION = LazyRegex(r"(?:\be\.g|\bi\.e|\betc|\bvs|\bcf|\bno)\.\Z", re.I)
YAML_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", '"': '"', "/": "/", " ": " ", "e": "\x1b",
                "a": "\a", "b": "\b", "f": "\f", "v": "\v", "N": "\x85", "_": "\xa0", "L": " ", "P": " "}
YAML_ESCAPE = LazyRegex(r"\\(?:([xuU])([0-9A-Fa-f]{2}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{8})|(.))", re.S)


def has_description_limit(agent):
    """True where a skill's description may be at most SKILL_DESCRIPTION_LIMIT characters (every agent but Claude Code)."""
    return agent not in NO_DESCRIPTION_LIMIT


def yaml_double_quoted(raw):
    """The text of a YAML double-quoted scalar whose inside is RAW (lines fold to a space, a blank line is a newline)."""
    text, blanks = "", 0
    for number, part in enumerate(re.split(r"[ \t]*\r?\n[ \t]*", raw)):
        if number and not part:
            blanks += 1
            continue
        text += (("\n" * blanks) if blanks else (" " if number else "")) + part
        blanks = 0

    def escape(match):
        if match.group(2):
            try:
                return chr(int(match.group(2), 16))
            except (ValueError, OverflowError):
                return match.group(0)
        return YAML_ESCAPES.get(match.group(3), match.group(0))
    return YAML_ESCAPE.sub(escape, text)


def read_description(lines):
    """(start, end, text): where a front matter's top-level `description` lies (LINES[start:end]: its first line and
    the indented lines after it) and its value as a YAML loader reads it; None when there is none."""
    for start, line in enumerate(lines):
        found = re.match(r"description[ \t]*:(.*?)(?:\r?\n)?\Z", line, re.S)
        if not found:
            continue
        end = start + 1
        while end < len(lines) and (not lines[end].strip() or lines[end][0] in " \t"):
            end += 1
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1  # blank lines after the value belong to what follows
        first = found.group(1).strip()
        rest = [row.strip() for row in lines[start + 1:end]]
        block = re.fullmatch(r"([>|])[+-]?\d*(?:[ \t]+#.*)?", first)
        if block:
            if block.group(1) == "|":
                return start, end, "\n".join(rest).strip("\n")
            return start, end, re.sub(r" ?\n ?", "\n", " ".join(part if part else "\n" for part in rest)).strip()
        whole = "\n".join([first] + rest).strip()
        if len(whole) > 1 and whole[0] == whole[-1] == '"':
            return start, end, yaml_double_quoted(whole[1:-1])
        if len(whole) > 1 and whole[0] == whole[-1] == "'":
            return start, end, re.sub(r"[ \t]*\n[ \t]*", " ", whole[1:-1]).replace("''", "'")
        return start, end, " ".join(part for part in [first] + rest if part)
    return None


def shorten_description(text, limit=SKILL_DESCRIPTION_LIMIT):
    """TEXT cut to at most LIMIT characters ending in an ellipsis: after the last sentence end that fits (not an
    abbreviation such as "e.g.", and not so early that little is left), else at the last word boundary that fits, else
    hard. TEXT itself when it fits."""
    if len(text) <= limit:
        return text
    window = text[:limit - 1]  # room for the ellipsis
    for match in reversed(list(re.finditer(r"[.!?](?=\s)", text[:limit]))):
        end = match.end()
        if limit // 4 <= end <= limit - 1 and not ABBREVIATION.search(window[:end]):
            return window[:end] + ELLIPSIS
    space = max(window.rfind(" "), window.rfind("\n"), window.rfind("\t"))
    if space > 0 and not text[limit - 1].isspace():
        return window[:space].rstrip(" ,;:\n\t") + ELLIPSIS
    if space > 0:
        return window.rstrip() + ELLIPSIS
    return window + ELLIPSIS


def shorten_skill_description(path, limit=SKILL_DESCRIPTION_LIMIT):
    """Rewrite the description in the front matter of the file PATH (a staged copy) to at most LIMIT characters;
    (length before, length after) when it did, None when it fits or the file has no readable description. The
    description becomes one double-quoted line (valid YAML); every other byte of the file stays."""
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    matter = FRONT_MATTER.match(text)
    if not matter:
        return None
    lines = re.findall(r"[^\n]*\n|[^\n]+", matter.group(1))
    found = read_description(lines)
    if not found or len(found[2]) <= limit:
        return None
    start, end, description = found
    short = shorten_description(description, limit)
    newline = "\r\n" if lines[start].endswith("\r\n") else "\n"
    lines[start:end] = [f"description: {json.dumps(short, ensure_ascii=False)}{newline}"]
    mode = path.stat().st_mode
    path.chmod(mode | 0o200)
    path.write_bytes((text[:matter.start(1)] + "".join(lines) + text[matter.end(1):]).encode("utf-8"))
    path.chmod(mode)
    return len(description), len(short)


def description_notes(agent, plan):
    """For the dry run: a note for each skill of PLAN whose description a start shortens for AGENT (staged copies only)."""
    notes = []
    if not has_description_limit(agent):
        return notes
    for name, (label, source) in sorted(plan["entries"].get("skills", {}).items()):
        try:
            text = (Path(source) / "SKILL.md").read_bytes().decode("utf-8")
            matter = FRONT_MATTER.match(text)
            found = read_description(re.findall(r"[^\n]*\n|[^\n]+", matter.group(1))) if matter else None
        except (OSError, UnicodeDecodeError):
            continue
        if found and len(found[2]) > SKILL_DESCRIPTION_LIMIT:
            notes.append(shortened_note(label, name, len(found[2]), SKILL_DESCRIPTION_LIMIT, "will be shortened to at most"))
    return notes


def shortened_note(label, name, before, after, verb="shortened to"):
    return (f"{label}: skill {name}: description of {before} characters {verb} {after} at install "
            f"(the limit of this agent; the kit's file keeps the full text)")


def shorten_staged_skill(folder, name, label, notes):
    """The staged skill FOLDER (a copy, never the kit's own file): its SKILL.md description cut to the limit, with a note."""
    skill = folder / "SKILL.md"
    if folder.is_dir() and not folder.is_symlink() and skill.is_file() and not skill.is_symlink():
        done = shorten_skill_description(skill)
        if done:
            notes.append(shortened_note(label, name, done[0], done[1]))


def stage(agent, plan, staging, check, every_kind=False):
    """Copy the kits' entries to STAGING (a fresh launcher-owned directory), one directory per kind;
    returns [(staged directory, sandbox path)] to mount read-only, and notes. EVERY_KIND: every kind of the agent's
    LAYOUT gets its directory and mount, an empty one where the kits have none - the place `sandbox-ai kits attach`
    copies a skill, subagent or command into while the sandbox runs (kits_live.py): the agent sees it there at once,
    read-only, as the rest of the snapshot.

    CHECK(path, label) raises for a host path the agent could change, and for a symlink a sandbox may have planted.
    A kit entry that is a symlink is followed one link at a time, every link on the way and the target checked
    (checked_target); below an entry nothing is followed (copy_tree); more than KIT_FILES files, KIT_BYTES bytes or
    KIT_DEPTH levels are errors."""
    mounts, notes, budget = [], [], {"files": 0, "bytes": 0}
    for kind, items in plan["entries"].items():
        if not items and not every_kind:
            continue
        target = staging / kind
        target.mkdir(mode=0o755)
        for name, (label, source) in items.items():
            copy_tree(source, target / name, check, label, budget, notes)
            if kind == "skills" and has_description_limit(agent):
                shorten_staged_skill(target / name, name, label, notes)
        mounts.append((target, f"/root/{LAYOUT[agent][kind]}"))
    return mounts, notes


COMPANION_SKILL = "sandbox-ai-{agent}"  # the sandbox-ai skill of an agent beside the lead (--with AGENT)


def companion_skill_text(text, agent):
    """The built-in sandbox-ai skill TEXT of AGENT as COMPANION_SKILL: its front matter's name, and a description that
    says whose it is (a skill's name is its folder's: the loaders refuse another)."""
    name = COMPANION_SKILL.format(agent=agent)
    head, sep, rest = text.partition("\n---\n")
    if not text.startswith("---\nname: sandbox-ai\n") or not sep:
        raise ValueError(f"the built-in sandbox-ai skill of {agent} has no front matter")
    head = head.replace("\nname: sandbox-ai\n", f"\nname: {name}\n", 1).replace(
        "\ndescription: ", f"\ndescription: For {AGENT_NAMES[agent]} (beside the sandbox's own agent, --with {agent}): ",
        1)
    return head + sep + rest


def stage_companion_skills(lead, companions, staging, staged):
    """The built-in sandbox-ai skill of each agent in the sandbox beside the LEAD (--with: COMPANIONS), where that agent
    reads its skills (LAYOUT). A companion shares the lead's HOME and gets no kit of its own: without this it read no
    sandbox-ai skill at all (Codex beside Claude Code: nothing in ~/.agents/skills) or only the lead's, written for
    another agent (Codex beside Goose) - skill audit 2026-12-29. It is COMPANION_SKILL (companion_skill_text: its name
    and description say whose), never a second `sandbox-ai`: several agents read more than their own folder (OpenCode
    and Goose ~/.claude/skills too, Qwen Code ~/.agents/skills), where one name twice would leave it to the loader's
    order which agent's text wins. STAGED: [(staged directory, sandbox path)] of the lead's stage(); a skills folder
    there (or made here for an earlier companion) gets it beside the others; a folder nobody fills is made in STAGING
    (companion-AGENT/skills). Returns the [(staged directory, sandbox path)] that are new, to be mounted read-only
    like STAGED."""
    folders = {dest: Path(source) for source, dest in staged if Path(source).name == "skills"}
    added = []
    for agent in dict.fromkeys(companions):
        source = BUILTIN / agent / "skills" / "sandbox-ai" / "SKILL.md"
        if agent == lead or "skills" not in LAYOUT.get(agent, {}) or not source.is_file():
            continue
        dest = f"/root/{LAYOUT[agent]['skills']}"
        folder = folders.get(dest)
        if folder is None:
            folder = staging / f"companion-{agent}" / "skills"
            folder.mkdir(mode=0o755, parents=True)
            folders[dest] = folder
            added.append((folder, dest))
        name = COMPANION_SKILL.format(agent=agent)
        if (folder / name).exists():
            continue
        text = companion_skill_text(source.read_text(encoding="utf-8"), agent)
        (folder / name).mkdir(mode=0o755)
        (folder / name / "SKILL.md").write_text(text, encoding="utf-8")
        (folder / name / "SKILL.md").chmod(0o644)
    return added


def fd_path(fd, fallback):
    """Where the open file FD really is (Linux: /proc/self/fd; macOS: F_GETPATH), else FALLBACK."""
    try:
        return Path(os.readlink(f"/proc/self/fd/{fd}"))
    except OSError:
        pass
    getpath = getattr(fcntl, "F_GETPATH", None)
    if getpath is not None:
        try:
            return Path(fcntl.fcntl(fd, getpath, bytes(1024)).split(b"\0", 1)[0].decode())
        except (OSError, UnicodeDecodeError):
            pass
    return Path(fallback)


def link_hops(path, limit=40):
    """(where PATH leads, [(link, target)]): PATH resolved one readlink at a time, like the kernel does, with every
    symlink met on the way in order: the path's own folders that are links, the links their targets go through, and
    so on. Each LINK is where that link really lies (the folders before it already resolved), so a link an agent
    planted in a folder it can write is seen wherever the chain passes it. A missing part ends the walk (the rest is
    taken as written); more than LIMIT links is a ValueError (a loop)."""
    current, hops = Path("/"), []
    pending = list(reversed(Path(path).expanduser().absolute().parts[1:]))  # ".." kept: taken where it is met
    while pending:
        part = pending.pop()
        if part in ("", "."):
            continue
        if part == "..":
            current = current.parent
            continue
        candidate = current / part
        try:
            target = os.readlink(candidate)
        except OSError:  # not a link, or missing: taken as it is
            current = candidate
            continue
        hops.append((candidate, target))
        if len(hops) > limit:
            raise ValueError(f"{path}: more than {limit} symlinks on the way (a loop?)")
        if os.path.isabs(target):
            current = Path("/")
        pending.extend(reversed(Path(target).parts[1 if os.path.isabs(target) else 0:]))
    return current, hops


def checked_target(source, label, check):
    """Where SOURCE leads (link_hops), after CHECK(path, label) passed for SOURCE as given, for every symlink on the
    way (where it lies: a link in a folder a sandbox can or could write may have been planted there by an agent, to
    make the user's own link reach another host folder) and for the target. ValueError for a loop."""
    resolved, hops = link_hops(source)
    check(source, label)
    for link, _ in hops:
        if link != source:
            check(link, f"{label}, on the way to {source}")
    if resolved != source:
        check(resolved, label)
    return resolved


def copy_tree(source, target, check, label, budget, notes):
    """Copy the kit entry SOURCE to TARGET. The entry itself may be a symlink the user made (to a skill in a Git
    checkout, say): it is resolved one link at a time, every link on the way and the target checked
    (checked_target), and the target is opened and must be where the check found it. Below it the walk goes from
    directory handle to directory handle with nothing followed as a symlink (O_NOFOLLOW, each handle compared with
    what was listed by st_dev/st_ino), so that somebody who can change that checkout (an agent working in it) cannot
    make the copy reach any other host file: not by re-pointing a link on the way (refused by CHECK), and not by
    swapping a folder for a symlink while the copy runs. Symlinks, FIFOs, sockets and devices below the entry are
    skipped with a note."""
    try:
        resolved = checked_target(source, label, check)
    except ValueError as exc:
        if "symlinks on the way" not in str(exc):
            raise
        notes.append(f"{label}: {source} skipped: looping symlink")
        return
    try:
        listed = os.lstat(resolved)
    except FileNotFoundError:
        notes.append(f"{label}: {source} skipped: dangling symlink")
        return
    except OSError as exc:
        notes.append(f"{label}: {source} skipped: {exc.strerror}")
        return
    if not (stat.S_ISDIR(listed.st_mode) or stat.S_ISREG(listed.st_mode)):
        notes.append(f"{label}: {source} skipped: not a regular file or directory")
        return
    try:
        fd = os.open(resolved, os.O_RDONLY | os.O_NOCTTY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except OSError as exc:
        notes.append(f"{label}: {source} skipped: {'swapped for a symlink' if exc.errno == errno.ELOOP else exc.strerror}")
        return
    try:
        info = os.fstat(fd)
        # A folder above it swapped for a link meanwhile: opened elsewhere than where the check found it.
        if fd_path(fd, resolved) != resolved or (info.st_dev, info.st_ino) != (listed.st_dev, listed.st_ino):
            notes.append(f"{label}: {source} skipped: changed while it was copied")
        elif stat.S_ISDIR(info.st_mode):
            copy_dir_at(fd, target, label, budget, notes, source, 0)
        else:
            copy_file_at(fd, info, target, label, budget, source)
    finally:
        os.close(fd)


def copy_file_at(fd, info, target, label, budget, shown):
    """Copy the open regular file FD (INFO: its fstat) to TARGET, counted against BUDGET."""
    budget["files"] += 1
    budget["bytes"] += info.st_size
    if budget["files"] > KIT_FILES or budget["bytes"] > KIT_BYTES:
        raise ValueError(f"The kits hold more than {KIT_FILES} files or {KIT_BYTES >> 20} MiB; "
                         f"the last one counted was {shown} ({label})")
    left = info.st_size
    with os.fdopen(os.dup(fd), "rb") as src, open(target, "xb") as dst:
        while left > 0:  # never more than it had when counted (a file that grows meanwhile is cut there)
            chunk = src.read(min(left, 1 << 20))
            if not chunk:
                break
            dst.write(chunk)
            left -= len(chunk)
    # Scripts in skills stay executable; nothing else is writable in the sandbox anyway.
    target.chmod(0o755 if info.st_mode & 0o111 else 0o644)


def copy_dir_at(directory, target, label, budget, notes, shown, depth):
    """Copy the open directory DIRECTORY to TARGET; every child is opened relative to it, never through a
    symlink, and must be what the listing saw (st_dev/st_ino), else it is skipped (it was swapped meanwhile)."""
    if depth >= KIT_DEPTH:
        raise ValueError(f"{label}: {shown} is nested deeper than {KIT_DEPTH} directories")
    target.mkdir(mode=0o755)
    for name in sorted(os.listdir(directory)):
        path = Path(shown) / name
        problem = bad_name(name)
        if problem:
            notes.append(f"{label}: {path} skipped: {problem}")
            continue
        try:
            listed = os.stat(name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            continue  # removed meanwhile
        if stat.S_ISLNK(listed.st_mode):
            notes.append(f"{label}: {path} skipped: a symlink below a kit entry is not followed (the copy is a "
                         "snapshot of the entry's own files)")
            continue
        if not (stat.S_ISDIR(listed.st_mode) or stat.S_ISREG(listed.st_mode)):
            notes.append(f"{label}: {path} skipped: not a regular file or directory")
            continue
        flags = DIR_FLAGS if stat.S_ISDIR(listed.st_mode) else \
            os.O_RDONLY | os.O_NOCTTY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
        try:
            fd = os.open(name, flags, dir_fd=directory)
        except OSError as exc:
            notes.append(f"{label}: {path} skipped: changed while it was copied ("
                         f"{'now a symlink' if exc.errno == errno.ELOOP else exc.strerror})")
            continue
        try:
            info = os.fstat(fd)
            if (info.st_dev, info.st_ino) != (listed.st_dev, listed.st_ino) or \
                    stat.S_IFMT(info.st_mode) != stat.S_IFMT(listed.st_mode):
                notes.append(f"{label}: {path} skipped: changed while it was copied")
                continue
            if stat.S_ISDIR(info.st_mode):
                copy_dir_at(fd, target / name, label, budget, notes, path, depth + 1)
            else:
                copy_file_at(fd, info, target / name, label, budget, path)
        finally:
            os.close(fd)


def ensure_default_home(agent):
    """Create the default kit of AGENT from the templates if it does not exist; True if created.
    An existing one is never changed, so a deleted example stays deleted."""
    target = default_home(agent)
    if target.exists() or target.is_symlink() or not (TEMPLATES / agent).is_dir():
        return False
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{agent}-", dir=target.parent))
    try:
        shutil.copytree(TEMPLATES / agent, staging / agent, symlinks=False)
        try:
            os.rename(staging / agent, target)
        except OSError:
            if target.exists():
                return False  # created meanwhile by another start
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return True


# --- project memory --------------------------------------------------------------------------------
#
# The sandbox HOME is the agent's: during a run, and between runs of a persistent HOME, it can turn
# any directory into a symlink, also while we are copying. All memory I/O therefore goes through
# directory file descriptors, each component opened with O_NOFOLLOW: a swapped component fails
# instead of leading out of the HOME. The same code serves the project's store, which is ours.

DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
MEMORY_ENTRIES = 20000   # files, directories and skipped entries walked per collect, against slow DoS
MEMORY_NOTES = 20
# In a project's memory store made by `sandbox-ai kits host-import --project` before the project's first start: the kits'
# memory template is still due at that start (memory_prepare), as for a store that does not exist yet.
SEED_MARKER = ".seed-template"


def memory_store(project, agent, scope=None):
    """Where the memory of PROJECT (its first workspace) is kept for AGENT. SCOPE: the memory of one session of the
    project that is its own (a duplicate that works in the same folder as its original: its memory goes on beside the
    original's, never into it); None: the project's, which every other start of the folder shares."""
    project = Path(project)
    key = os.fsencode(str(project)) + (b"\0session:" + os.fsencode(str(scope)) if scope else b"")
    digest_ = hashlib.sha256(key).hexdigest()[:12]
    return state_root() / "memory" / f"{(project.name or 'root')[:64]}-{digest_}" / agent


def memory_paths(agent):
    """[(sandbox HOME path, is directory)] that make up AGENT's memory."""
    return [(MEMORY_FILE[agent][1], False), *((path, True) for path in MEMORY_DIRS[agent])]


@contextlib.contextmanager
def locked(directory):
    """Exclusive lock for one project's memory: two sandboxes of a project never merge at once."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(directory / ".lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def parts_of(relative):
    relative = PurePosixPath(relative)
    if relative.is_absolute() or not relative.parts or any(p in (".", "..") for p in relative.parts):
        raise ValueError(f"Invalid memory path: {relative}")
    return relative.parts


def open_dir(root, parts, create=False):
    """File descriptor of ROOT/PARTS with no component followed as a symlink; missing directories are
    created (mode 0700) with CREATE, else None is returned. ValueError for a symlink or a non-directory."""
    fd = os.open(root, DIR_FLAGS)
    try:
        for part in parts:
            try:
                following = os.open(part, DIR_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    os.close(fd)
                    return None
                os.mkdir(part, 0o700, dir_fd=fd)
                following = os.open(part, DIR_FLAGS, dir_fd=fd)
            except OSError:
                raise ValueError(f"{'/'.join(parts)}: {part} is a symlink or not a directory") from None
            os.close(fd)
            fd = following
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_at(directory_fd, name, limit):
    """(bytes, None) of the regular file NAME in DIRECTORY_FD, else (None, why); never follows a symlink."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0),
                     dir_fd=directory_fd)
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, "symlink" if exc.errno == errno.ELOOP else exc.strerror
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None, "not a regular file"
        if info.st_size > limit:
            return None, f"larger than {limit >> 20} MiB"
        with os.fdopen(os.dup(fd), "rb") as stream:
            return stream.read(limit + 1), None
    finally:
        os.close(fd)


def read_regular(path, limit, exact=False):
    """Bytes of the regular file PATH (its last component not followed), or None; for launcher-owned paths. EXACT:
    PATH is a resolved path (checked_target), and its folder must still be there when it is opened (not swapped for a
    symlink meanwhile), else ValueError."""
    path = Path(path)
    try:
        directory = os.open(path.parent, DIR_FLAGS & ~os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        if exact and fd_path(directory, path.parent) != path.parent:
            raise ValueError(f"{path} changed while it was read (a folder on its way was replaced)")
        data, why = read_at(directory, path.name, limit)
    finally:
        os.close(directory)
    if why and why.startswith("larger"):
        raise ValueError(f"{path} is {why}")
    return data


def collect(root, agent):
    """({HOME path: bytes}, notes, complete) of AGENT's memory below ROOT (a sandbox HOME or a store).
    Symlinks and special files are skipped with a note. Past MEMORY_FILES files or MEMORY_BYTES the rest
    is left out and COMPLETE is False, so that callers never take a missing file for a deleted one."""
    files, notes, state = {}, [], {"bytes": 0, "entries": 0, "complete": True}

    def note(text):
        if len(notes) < MEMORY_NOTES:
            notes.append(text)
        elif len(notes) == MEMORY_NOTES:
            notes.append("further entries skipped without a note")

    def full(relative, size):
        if len(files) >= MEMORY_FILES or state["bytes"] + size > MEMORY_BYTES:
            if state["complete"]:
                note(f"memory larger than {MEMORY_FILES} files or {MEMORY_BYTES >> 20} MiB; "
                     f"{relative} and later files left out")
            state["complete"] = False
            return True
        return False

    def take(directory_fd, name, relative):
        data, why = read_at(directory_fd, name, MEMORY_BYTES)
        if data is None:
            if why:
                note(f"{relative} skipped: {why}")
        elif not full(relative, len(data)):
            files[str(relative)] = data
            state["bytes"] += len(data)

    def walk(parent_fd, name, relative, depth):
        try:
            fd = os.open(name, DIR_FLAGS, dir_fd=parent_fd)
        except FileNotFoundError:
            return
        except OSError:
            note(f"{relative} skipped: symlink or not a directory")
            return
        try:
            with os.scandir(fd) as entries:
                children = sorted(entries, key=lambda e: e.name)
            for entry in children:
                state["entries"] += 1
                if state["entries"] > MEMORY_ENTRIES:
                    if state["complete"]:
                        note(f"memory has more than {MEMORY_ENTRIES} entries; the rest is left out")
                    state["complete"] = False
                    return
                child = relative / entry.name
                if bad_name(entry.name):
                    note(f"{child} skipped: {bad_name(entry.name)}")
                elif entry.is_symlink():
                    note(f"{child} skipped: symlink")
                elif entry.is_dir(follow_symlinks=False):
                    if depth >= KIT_DEPTH:
                        note(f"{child} skipped: nested too deep")
                    else:
                        walk(fd, entry.name, child, depth + 1)
                else:
                    take(fd, entry.name, child)
        finally:
            os.close(fd)

    for relative, directory in memory_paths(agent):
        parts = parts_of(relative)
        try:
            parent = open_dir(root, parts[:-1])
        except ValueError as exc:
            note(str(exc))
            continue
        if parent is None:
            continue
        try:
            if directory:
                walk(parent, parts[-1], PurePosixPath(relative), 0)
            else:
                take(parent, parts[-1], PurePosixPath(relative))
        finally:
            os.close(parent)
    return files, notes, state["complete"]


def write_at(root, relative, data):
    """Atomically make ROOT/RELATIVE a private file with DATA (parents created, mode 0700). A symlink
    there is replaced, never followed; a directory there is a ValueError, never removed."""
    parts = parts_of(relative)
    parent = open_dir(root, parts[:-1], create=True)
    try:
        temporary = f".memory-{os.getpid()}-{hashlib.sha256(os.urandom(16)).hexdigest()[:12]}"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            os.replace(temporary, parts[-1], src_dir_fd=parent, dst_dir_fd=parent)
        except BaseException as exc:
            with contextlib.suppress(OSError):
                os.unlink(temporary, dir_fd=parent)
            if isinstance(exc, OSError) and exc.errno in (errno.EISDIR, errno.ENOTEMPTY, errno.EEXIST):
                raise ValueError(f"{relative}: a directory of that name exists") from None
            raise
    finally:
        os.close(parent)


def remove_tree_at(parent_fd, name):
    """Remove NAME in PARENT_FD and, for a directory, everything below it; symlinks are unlinked."""
    try:
        os.unlink(name, dir_fd=parent_fd)
        return
    except FileNotFoundError:
        return
    except (IsADirectoryError, PermissionError):
        pass
    try:
        fd = os.open(name, DIR_FLAGS, dir_fd=parent_fd)
    except FileNotFoundError:
        return
    try:
        with os.scandir(fd) as entries:
            names = [entry.name for entry in entries]
        for child in names:
            remove_tree_at(fd, child)
    finally:
        os.close(fd)
    os.rmdir(name, dir_fd=parent_fd)


def remove_at(root, relative, tree=True):
    """Remove ROOT/RELATIVE (a whole directory only with TREE); a missing path is fine."""
    parts = parts_of(relative)
    parent = open_dir(root, parts[:-1])
    if parent is None:
        return
    try:
        if tree:
            remove_tree_at(parent, parts[-1])
        else:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(parts[-1], dir_fd=parent)
    finally:
        os.close(parent)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pending_path(store, home):
    """Record of a run that has not saved its memory yet, per store and HOME."""
    key = hashlib.sha256(os.fsencode(str(home))).hexdigest()[:12]
    return store.parent / f".pending-{store.name}-{key}.json"


def memory_prepare(agent, project, home, template=None, check=None, persistent=False, scope=None):
    """Put the project's memory into the sandbox HOME; returns (manifest, seeded label or None, store, notes).

    The manifest {HOME path: sha256} is what memory_save() compares against after the run. The first run
    of a project creates its store from the kit's memory template (checked with CHECK(path, label) like
    every kit file: checked_target). A PERSISTENT HOME whose last run never saved its memory (crash, failed save) is
    saved first, so that its changes are not overwritten."""
    store = memory_store(project, agent, scope)
    seeded, notes, data = None, [], None
    if template:
        label, path = template
        resolved = checked_target(path, label, check or (lambda *_: None))
        data = read_regular(resolved, TEMPLATE_LIMIT, exact=True)
        if data is None:
            raise ValueError(f"{label}: {path} is not a regular file")
    with locked(store.parent):
        if store.is_symlink():
            raise ValueError(f"{store} is a symlink; refusing to use it")
        pending = pending_path(store, home)
        if pending.is_file() and not pending.is_symlink():
            try:
                record = json.loads(read_regular(pending, 4 << 20) or b"null")
            except (ValueError, RecursionError):
                record = None
            if persistent and isinstance(record, dict) and record.get("home") == str(home) \
                    and isinstance(record.get("manifest"), dict) and store.is_dir():
                changed, more = save_locked(agent, store, home, record["manifest"])
                notes += [f"kept {changed} file(s) a previous run of this HOME had not saved"] if changed else []
                notes += more
            pending.unlink()
        for stale in store.parent.glob(f".pending-{store.name}-*.json"):
            with contextlib.suppress(OSError, ValueError):
                record = json.loads(read_regular(stale, 4 << 20) or b"null")
                if not isinstance(record, dict) or not Path(str(record.get("home"))).is_dir():
                    stale.unlink()
        if not store.exists():
            store.mkdir(mode=0o700)
            if data is not None:
                write_at(store, MEMORY_FILE[agent][1], data)
                seeded = template[0]
        elif os.path.lexists(store / SEED_MARKER):
            # `sandbox-ai kits host-import --project` made the store before the project's first start: the template is
            # still due (unless a memory file was imported, which is then the project's own).
            if data is not None and read_store_file(store, MEMORY_FILE[agent][1]) is None:
                write_at(store, MEMORY_FILE[agent][1], data)
                seeded = template[0]
            remove_at(store, SEED_MARKER, tree=False)
        files, more, _ = collect(store, agent)
        notes += more
        # A reused HOME (--state-dir) may hold an older copy: the store is the authority.
        for relative, _ in memory_paths(agent):
            remove_at(home, relative)
        for relative, content in files.items():
            write_at(home, relative, content)
        manifest = {relative: digest(content) for relative, content in files.items()}
        record = json.dumps({"home": str(home), "manifest": manifest}).encode()
        fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(record)
    return manifest, seeded, store, notes


def read_store_file(store, relative):
    """The bytes of STORE/RELATIVE (nothing followed), or None."""
    parts = parts_of(relative)
    try:
        fd = open_dir(store, parts[:-1])
    except ValueError:
        return None
    if fd is None:
        return None
    try:
        return read_at(fd, parts[-1], MEMORY_BYTES)[0]
    finally:
        os.close(fd)


def save_locked(agent, store, home, manifest):
    """memory_save() with the project's lock held."""
    files, notes, complete = collect(home, agent)
    if store.is_symlink() or not store.is_dir():
        raise ValueError(f"{store} is missing or a symlink; the memory of this run was not saved")
    stored, _, stored_complete = collect(store, agent)
    count, size, changed = len(stored), sum(map(len, stored.values())), 0
    for relative, data in files.items():
        if manifest.get(relative) == digest(data) or stored.get(relative) == data:
            continue
        new_count = count + (relative not in stored)
        new_size = size + len(data) - len(stored.get(relative, b""))
        if new_count > MEMORY_FILES or new_size > MEMORY_BYTES:
            notes.append(f"{relative} not kept: the project memory is full "
                         f"({MEMORY_FILES} files, {MEMORY_BYTES >> 20} MiB)")
            continue
        try:
            write_at(store, relative, data)
        except (OSError, ValueError) as exc:
            notes.append(f"{relative} not kept: {exc}")
            continue
        count, size, changed = new_count, new_size, changed + 1
    if complete and stored_complete:
        # A file this run deleted goes, unless another sandbox changed it meanwhile.
        for relative, known in manifest.items():
            if relative not in files and relative in stored and digest(stored[relative]) == known:
                try:
                    remove_at(store, relative, tree=False)
                    changed += 1
                except (OSError, ValueError) as exc:
                    notes.append(f"{relative} not removed: {exc}")
    return changed, notes


def memory_save(agent, project, home, manifest, scope=None):
    """Take what the agent changed in its memory back into the project's store: (changed count, notes).
    Only files this run changed are written and only files it deleted are removed, so a second
    sandbox of the same project that saved meanwhile keeps its own changes."""
    store = memory_store(project, agent, scope)
    with locked(store.parent):
        changed, notes = save_locked(agent, store, home, manifest)
        pending = pending_path(store, home)
        if pending.is_file() and not pending.is_symlink():
            pending.unlink()
    return changed, notes


# --- plugin declarations ---------------------------------------------------------------------------

def check_source(name, source):
    """A marketplace source as Claude's extraKnownMarketplaces takes it; ValueError if unsupported."""
    if not isinstance(source, dict) or not isinstance(source.get("source"), str):
        raise ValueError(f"marketplace {name}: \"source\" must be an object with a \"source\" kind")
    kind = source["source"]
    allowed = {"github": {"repo"}, "git": {"url"}, "url": {"url"}, "directory": {"path"}}
    if kind not in allowed or set(source) - allowed[kind] - {"source"}:
        raise ValueError(f"marketplace {name}: supported sources are github (repo), git (url), url (url) "
                         f"and sandbox-ai's own directory ({MARKETPLACE_TARGET})")
    for key in allowed[kind]:
        if not isinstance(source.get(key), str):
            raise ValueError(f"marketplace {name}: {kind} needs \"{key}\"")
    if kind == "github" and (not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", source["repo"])
                             or any(part in (".", "..") for part in source["repo"].split("/"))):
        raise ValueError(f"marketplace {name}: repo must be OWNER/REPO")
    if kind in ("git", "url") and not re.fullmatch(r"https://[A-Za-z0-9.-]{1,253}(?::[0-9]{1,5})?(?:/[^\s]*)?",
                                                     source["url"]):
        raise ValueError(f"marketplace {name}: url must be https://HOST/...")
    if kind == "directory" and source["path"] != MARKETPLACE_TARGET:
        raise ValueError(f"marketplace {name}: a directory source can only be sandbox-ai's own "
                         f"({MARKETPLACE_TARGET}); publish others on a Git server")
    return source


def source_host(source):
    """Host a marketplace source is fetched from, or None (github: the GitHub preset; directory: local)."""
    if source["source"] in ("git", "url"):
        return re.match(r"https://([A-Za-z0-9.-]+)", source["url"])[1].lower()
    return None


def source_argument(source):
    """The argument of `claude plugin marketplace add` for SOURCE."""
    return source[{"github": "repo", "git": "url", "url": "url", "directory": "path"}[source["source"]]]


def read_declaration(label, path, check=None):
    """The JSON object of a kit's marketplaces.json PATH; with CHECK (the launcher's, as for kit entries) the way to
    it is checked link by link (checked_target)."""
    resolved = checked_target(Path(path), label, check or (lambda *_: None))  # a refusal says why
    try:
        data = read_regular(resolved, DECLARATION_LIMIT, exact=True)
        document = json.loads(data) if data is not None else None
    except (OSError, ValueError, RecursionError):
        document = None
    if not isinstance(document, dict):
        raise ValueError(f"{label}: {path} must hold a JSON object")
    return document


def declarations(agent, plugin_files, with_disabled=False, check=None):
    """({marketplace name: source}, [plugin ids], notes) of the marketplaces.json files of the kits.
    Claude, Codex and OpenCode 2 (STORE_AGENTS): marketplaces + "NAME@MARKETPLACE" plugins, from sandbox-ai's plugin
    store; OpenCode: npm plugin names; the other agents: none (a note).
    "plugins" lists what a kit enables, "disabled" what it keeps declared but off; of the kits in PLUGIN_FILES'
    order, the last that names a plugin decides (a kit given with --kit after the default kit can turn one of the
    default kit's plugins off, or on again). WITH_DISABLED: every declared plugin, off or on (what the plugin
    store installs). CHECK: as for read_declaration."""
    marketplaces, origins, plugins, notes = {}, {}, {}, []
    for label, path in plugin_files:
        document = read_declaration(label, path, check)
        unknown = set(document) - {"marketplaces", "plugins", "disabled", "$comment"}
        if unknown:
            raise ValueError(f"{label}: {path}: unknown keys {sorted(unknown)} (known: marketplaces, plugins, "
                             "disabled)")
        listed, off = document.get("plugins", []), document.get("disabled", [])
        for key, value in (("plugins", listed), ("disabled", off)):
            if not isinstance(value, list) or not all(isinstance(p, str) for p in value):
                raise ValueError(f"{label}: {path}: \"{key}\" must be a list of strings")
        both = sorted(set(listed) & set(off))
        if both:
            raise ValueError(f"{label}: {path}: {', '.join(both)} both in \"plugins\" and in \"disabled\"; keep one")
        declared = document.get("marketplaces", {})
        if not isinstance(declared, dict):
            raise ValueError(f"{label}: {path}: \"marketplaces\" must be an object")
        if agent not in STORE_AGENTS and agent != "opencode":
            if listed or declared or off:
                notes.append(f"{label}: plugins and marketplaces are not supported for "
                             f"{AGENT_NAMES[agent]} yet; ignored")
            continue
        if agent == "opencode":
            if declared:
                notes.append(f"{label}: OpenCode has no marketplaces; \"marketplaces\" ignored")
            for plugin, enabled in [(p, True) for p in listed] + [(p, False) for p in off]:
                if not re.fullmatch(NPM_PLUGIN, plugin):
                    raise ValueError(f"{label}: {plugin!r} is not an npm package name (optionally @VERSION)")
                plugins[plugin] = enabled
            continue
        for name, entry in declared.items():
            if not re.fullmatch(PLUGIN_NAME, name):
                raise ValueError(f"{label}: invalid marketplace name {name!r}")
            if not isinstance(entry, dict) or set(entry) - {"source"}:
                raise ValueError(f"{label}: marketplace {name} must be {{\"source\": {{...}}}}")
            source = check_source(name, entry.get("source"))
            if name in marketplaces and marketplaces[name] != source:
                raise ValueError(f"marketplace {name} comes from both {origins[name]} and {label} with different "
                                 "sources; keep one")
            marketplaces[name], origins[name] = source, label
        for plugin, enabled in [(p, True) for p in listed] + [(p, False) for p in off]:
            if not re.fullmatch(f"{PLUGIN_NAME}@{PLUGIN_NAME}", plugin):
                raise ValueError(f"{label}: plugin {plugin!r} must be NAME@MARKETPLACE")
            plugins[plugin] = enabled
    chosen = [plugin for plugin, enabled in plugins.items() if enabled or with_disabled]
    for plugin in list(chosen):
        if agent in STORE_AGENTS and plugin.split("@")[1] not in marketplaces:
            notes.append(f"plugin {plugin} skipped: no kit declares marketplace {plugin.split('@')[1]}")
            chosen.remove(plugin)
    return marketplaces, chosen, notes


def all_plugin_files(agent, builtin=()):
    """marketplaces.json of the default kit and of every kit: what `sandbox-ai plugins` installs. A
    built-in kit only when named in BUILTIN (its plugins may come from far away, e.g. GitHub)."""
    files = []
    if (default_home(agent) / PLUGINS_FILE).is_file():
        files.append(("home", default_home(agent) / PLUGINS_FILE))
    for name in available_kits(agent, builtin=False):
        path = kits_dir() / name / agent / PLUGINS_FILE
        if path.is_file():
            files.append((f"kit {name}", path))
    for name in dict.fromkeys(builtin):
        if name not in kit_names(BUILTIN_KITS, agent):
            raise ValueError(f"--kit {name}: no built-in kit of that name for {agent} "
                             f"(built-in: {', '.join(kit_names(BUILTIN_KITS, agent)) or 'none'})")
        if name in builtin_kits(agent) and (BUILTIN_KITS / name / agent / PLUGINS_FILE).is_file():
            files.append((f"built-in kit {name}", BUILTIN_KITS / name / agent / PLUGINS_FILE))
    return files


def install_command(plugins, agent="claude"):
    """The command that installs PLUGINS (missing ones): `sandbox-ai plugins claude`, with --kit NAME
    for each built-in kit (not replaced by the user's) that declares one of them."""
    words = ["sandbox-ai", "plugins", agent]
    for name in builtin_kits(agent):
        document = read_store_json(BUILTIN_KITS / name / agent / PLUGINS_FILE) or {}
        listed = document.get("plugins") if isinstance(document.get("plugins"), list) else []
        if set(listed) & set(plugins):
            words += ["--kit", name]
    return " ".join(words)


def read_store_json(path):
    try:
        data = read_regular(path, 4 << 20)
        document = json.loads(data) if data is not None else None
    except (OSError, ValueError, RecursionError):
        document = None
    return document if isinstance(document, dict) else None


def plugin_dir(agent="claude"):
    """STORE/.claude/plugins of the plugin store, or None if missing or if any part below the store's
    root is a symlink (the store's own sandbox could have planted one pointing at a host directory)."""
    current = plugin_store(agent)
    for part in (None, ".claude", "plugins"):
        current = current / part if part else current
        if current.is_symlink() or not current.is_dir():
            return None
    return current


def installed(agent="claude"):
    """({marketplace name: entry}, {plugin id: entries}) in the plugin store; empty when there is none."""
    plugins = plugin_dir(agent)
    if plugins is None:
        return {}, {}
    known = read_store_json(plugins / "known_marketplaces.json") or {}
    document = read_store_json(plugins / "installed_plugins.json") or {}
    entries = document.get("plugins") if isinstance(document.get("plugins"), dict) else {}
    return ({k: v for k, v in known.items() if isinstance(v, dict) and re.fullmatch(PLUGIN_NAME, k)},
            {k: v for k, v in entries.items() if re.fullmatch(f"{PLUGIN_NAME}@{PLUGIN_NAME}", k)})


def describe(agent, label, directory):
    """One line on what the kit DIRECTORY holds for AGENT: "2 skills (a, b); CLAUDE.md; marketplaces.json"."""
    plan = scan(agent, [(label, directory)])
    parts = [f"{len(names)} {kind} ({', '.join(names)})" for kind, names in summary(plan).items()]
    parts += [MEMORY_FILE[agent][0]] if plan["memory"] else []
    parts += [PLUGINS_FILE] if plan["plugins"] else []
    return "; ".join(parts) or "empty"


# --- hooks: kits may carry the agent's hooks; they run only once the user approved them ------------------------
#
# AGENT/hooks/ in a kit. For Claude Code, Codex, Qwen Code, Hermes, Letta Code and Goose: hooks.json, the "hooks"
# object of Claude Code's settings ({"hooks": {EVENT: [{"matcher": ..., "hooks": [{"type": "command", "command": ...,
# "timeout": ...}]}]}}), and the files its commands run, named ${HOOK_DIR}/FILE (Hermes gets them as its shell hooks,
# under its own event names: HERMES_EVENTS). For OpenCode, OpenCode 2, Pi and oh-my-pi: plugin modules at the top and their
# helper files - OpenCode's plugins (*.js, *.mjs, *.ts), OpenCode 2's V2 plugins ({id, setup} as the default export)
# and Pi's and oh-my-pi's extensions (a default export function(pi)), the last three .js or .mjs, loaded by
# sandbox-ai's plugin or extension after its rule check (and checked again after them). DeepSeek Harness, OpenHands and nanobot run no kit
# hooks (NO_HOOKS says why). A run copies the folder, hashes the copy and installs its hooks as the agent's managed
# configuration (next to the rule hooks, after them) only if the user approved exactly that content with
# `sandbox-ai kits trust-hooks`, recorded in trust_file(): outside every tree a sandbox can write. Any change, by
# anyone, takes the approval away until it is given again. A symlink or a special file makes a folder's hooks
# unusable: they would run something else than what was reviewed.

HOOKS_DIR = "hooks"
HOOKS_FILE = "hooks.json"
HOOK_DIR_VARIABLE = "${HOOK_DIR}"
HOOK_FILES, HOOK_BYTES, HOOK_DEPTH, HOOK_HANDLERS = 200, 8 << 20, 8, 100
HOOK_EVENT = LazyRegex(r"[A-Z][A-Za-z]{2,39}")
HOOK_TIMEOUT_LIMIT = 600
# Events the agents are known to run hooks for; another name is kept, with a note (a newer agent may know it).
HOOK_EVENTS = {
    "claude": ("PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest", "UserPromptSubmit",
               "Notification", "Stop", "SubagentStart", "SubagentStop", "PreCompact", "SessionStart", "SessionEnd"),
    "codex": ("PreToolUse", "PostToolUse", "PermissionRequest", "UserPromptSubmit", "SessionStart", "SessionEnd",
              "Stop", "SubagentStart", "SubagentStop", "PreCompact", "PostCompact"),
    # Qwen Code 0.29.5: packages/core/src/hooks/types.ts, HookEventName (FileChanged since 0.27.0).
    "qwen": ("PreToolUse", "PostToolUse", "PostToolUseFailure", "PostToolBatch", "Notification", "UserPromptSubmit",
             "UserPromptExpansion", "SessionStart", "Stop", "MessageDisplay", "SubagentStart", "SubagentStop",
             "PreCompact", "PostCompact", "SessionEnd", "SessionDelete", "PermissionRequest", "PermissionDenied",
             "StopFailure", "TodoCreated", "FileChanged"),
    # Letta Code 0.34.36: src/hooks/types.ts.
    "letta": ("PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest", "UserPromptSubmit",
              "Notification", "Stop", "SubagentStop", "PreCompact", "SessionStart", "SessionEnd"),
    # Goose 1.57.0: crates/goose/src/hooks/mod.rs, HookEvent.
    "goose": ("PreToolUse", "PreToolUseResult", "PostToolUse", "PostToolUseFailure", "SessionStart", "SessionEnd",
              "UserPromptSubmit", "BeforeReadFile", "AfterFileEdit", "BeforeShellExecution", "AfterShellExecution",
              "Stop"),
}
# Hermes v0.22.5's shell hooks under Claude Code's names (agent/shell_hooks.py, hermes_cli/plugins.py VALID_HOOKS):
# an event without one here never runs in Hermes, so a kit's hooks.json naming it is an error for Hermes.
HERMES_EVENTS = {"PreToolUse": "pre_tool_call", "PostToolUse": "post_tool_call", "SessionStart": "on_session_start",
                 "SessionEnd": "on_session_end", "SubagentStart": "subagent_start", "SubagentStop": "subagent_stop"}
HOOK_EVENTS["hermes"] = tuple(HERMES_EVENTS)
PLUGIN_SUFFIXES = (".js", ".mjs", ".ts")
# How each agent takes a kit's hooks: "json" (hooks.json and the files it runs), "modules" (plugin modules at the top
# of the folder, MODULE_SUFFIXES). The others take none: NO_HOOKS says what their reviewed release lacks.
HOOK_STYLES = {"claude": "json", "codex": "json", "qwen": "json", "hermes": "json", "letta": "json", "goose": "json",
               "opencode": "modules", "opencode2": "modules", "pi": "modules", "omp": "modules"}
MODULE_SUFFIXES = {"opencode": PLUGIN_SUFFIXES, "opencode2": (".js", ".mjs"), "pi": (".js", ".mjs"),
                 "omp": (".js", ".mjs")}
NO_HOOKS = {
    "dsh": "DeepSeek Harness 0.2.1-rc.5 runs hooks only through Cordis plugins; its Claude Code hook bridge "
           "(dsh-hooks-claude-code) is experimental and not in the reviewed release's image",
    "openhands": "OpenHands' agent server 1.58.1 takes hooks only with each conversation from its client (the "
                 "Canvas sends the project's .openhands/hooks.json, which the agent can write); there is no layer a "
                 "start can install",
    "nanobot": "nanobot 0.4.0 has hooks only for Python programs that use its SDK (AgentHook), none a configuration "
               "or a start can install",
    "vibe": "Mistral Vibe 3.2.1 reads hooks only from hooks.toml files of the user's home and of the project (the "
            "agent can change both) and from plugins; there is no layer a start can install",
    "zcode": "ZCode 4.0.0 reads hooks only from its configuration files of the user's home and of the project (the "
             "agent can change both; a project's need a trust step) and from plugins; there is no layer a start can "
             "install",
}
TRUST_VERSION = 1


def trust_file():
    """Where the approvals of kit hooks are kept: with your rules, outside every sandbox."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "trusted-hooks.json"


def hook_tree(directory, limits=None, keep=(), links=False):
    """{"files": [{"path", "size", "sha256", "executable"}], "sha256", "errors", "data", "kept"} of the hooks folder
    DIRECTORY, read through directory descriptors (nothing followed). "sha256" covers every file's path, content and
    executable bit, and is None once there is an error; "data": the bytes of the top-level hooks.json, if any;
    "kept": {path: bytes} of the files KEEP names. LIMITS: (files, bytes, depth), by default a kit's. LINKS: a
    symlink is no error but part of the content (its target, never followed; a plugin's node_modules/.bin)."""
    max_files, max_bytes, max_depth = limits or (HOOK_FILES, HOOK_BYTES, HOOK_DEPTH)
    files, errors, state = [], [], {"bytes": 0, "data": None, "kept": {}}
    try:
        top = os.open(directory, DIR_FLAGS)
    except OSError as exc:
        why = "a symlink" if exc.errno in (errno.ELOOP, errno.ENOTDIR) and os.path.islink(directory) else exc.strerror
        return {"files": [], "sha256": None, "errors": [f"{directory}: {why}"], "data": None, "kept": {}}

    def walk(fd, relative, depth):
        with os.scandir(fd) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            shown = relative + name
            problem = bad_name(name)
            if problem:
                errors.append(f"{shown}: {problem}")
                continue
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError as exc:
                errors.append(f"{shown}: {exc.strerror}")
                continue
            if stat.S_ISLNK(info.st_mode) and links:
                target = os.readlink(name, dir_fd=fd)
                files.append({"path": shown, "size": 0, "link": target, "executable": False,
                              "sha256": hashlib.sha256(b"link:" + os.fsencode(target)).hexdigest()})
                if len(files) > max_files:
                    raise ValueError(f"more than {max_files} files")
            elif stat.S_ISLNK(info.st_mode):
                errors.append(f"{shown} is a symlink: hooks run only from files of their own, which were reviewed")
            elif stat.S_ISDIR(info.st_mode):
                if depth + 1 >= max_depth:
                    errors.append(f"{shown}: nested deeper than {max_depth} folders")
                    continue
                child = os.open(name, DIR_FLAGS, dir_fd=fd)
                try:
                    walk(child, shown + "/", depth + 1)
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                data, why = read_at(fd, name, max_bytes)
                if data is None:
                    errors.append(f"{shown}: {why or 'gone while reading'}")
                    continue
                state["bytes"] += len(data)
                files.append({"path": shown, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                              "executable": bool(info.st_mode & 0o111)})
                if shown == HOOKS_FILE:
                    state["data"] = data
                if shown in keep:
                    state["kept"][shown] = data
                if len(files) > max_files or state["bytes"] > max_bytes:
                    raise ValueError(f"more than {max_files} files or {max_bytes >> 20} MiB")
            else:
                errors.append(f"{shown}: not a regular file or folder (FIFO, socket or device)")
    try:
        walk(top, "", 0)
    except (OSError, ValueError) as exc:
        errors.append(str(exc) if isinstance(exc, ValueError) else f"{directory}: {exc.strerror}")
    finally:
        os.close(top)
    listing = json.dumps([[f["path"], f["executable"], f["sha256"]] for f in files]).encode()
    return {"files": files, "sha256": None if errors else hashlib.sha256(listing).hexdigest(), "errors": errors,
            "data": state["data"], "kept": state["kept"]}


def hook_groups(agent, document):
    """The hook definitions DOCUMENT (hooks.json: {"hooks": {EVENT: [group]}} or {EVENT: [group]}) checked and in
    their normal form {EVENT: [{"matcher"?, "hooks": [{"type": "command", "command", "timeout"?}]}]}, and notes."""
    if isinstance(document, dict) and set(document) <= {"hooks", "description", "$comment"} and "hooks" in document:
        document = document["hooks"]
    if not isinstance(document, dict):
        raise ValueError(f"{HOOKS_FILE}: an object of EVENT: [groups], as under \"hooks\" in Claude Code's settings")
    groups, notes, count = {}, [], 0
    for event, entries in document.items():
        if not isinstance(event, str) or not HOOK_EVENT.fullmatch(event):
            raise ValueError(f"{HOOKS_FILE}: {str(event)[:60]!r} is not an event name (PreToolUse, Stop, ...)")
        if event not in HOOK_EVENTS.get(agent, ()):
            notes.append(f"{event} is not an event {agent} is known to run hooks for")
        if not isinstance(entries, list):
            raise ValueError(f"{HOOKS_FILE}: {event} is a list of groups {{\"matcher\", \"hooks\"}}")
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) - {"matcher", "hooks"} or \
                    not isinstance(entry.get("hooks"), list) or not entry["hooks"]:
                raise ValueError(f"{HOOKS_FILE}: {event}: a group is {{\"matcher\": ..., \"hooks\": [...]}}")
            matcher = entry.get("matcher")
            if matcher is not None and (not isinstance(matcher, str) or len(matcher) > 200 or not matcher.isprintable()):
                raise ValueError(f"{HOOKS_FILE}: {event}: \"matcher\" is one line of at most 200 characters")
            handlers = []
            for handler in entry["hooks"]:
                count += 1
                if count > HOOK_HANDLERS:
                    raise ValueError(f"{HOOKS_FILE}: more than {HOOK_HANDLERS} hooks")
                if not isinstance(handler, dict) or handler.get("type") != "command" or \
                        set(handler) - {"type", "command", "timeout"}:
                    raise ValueError(f"{HOOKS_FILE}: {event}: only {{\"type\": \"command\", \"command\", \"timeout\"}} "
                                     "hooks run from a kit")
                command, timeout = handler.get("command"), handler.get("timeout")
                if not isinstance(command, str) or not command.strip() or len(command) > 4000 or \
                        any(ord(c) < 32 and c != "\t" or 0xD800 <= ord(c) <= 0xDFFF for c in command):
                    raise ValueError(f"{HOOKS_FILE}: {event}: \"command\" is one line of at most 4000 characters")
                if timeout is not None and (isinstance(timeout, bool) or not isinstance(timeout, int)
                                            or not 1 <= timeout <= HOOK_TIMEOUT_LIMIT):
                    raise ValueError(f"{HOOKS_FILE}: {event}: \"timeout\" is 1 to {HOOK_TIMEOUT_LIMIT} seconds")
                handlers.append({"type": "command", "command": command,
                                 **({"timeout": timeout} if timeout is not None else {})})
            groups.setdefault(event, []).append({**({"matcher": matcher} if matcher is not None else {}),
                                                 "hooks": handlers})
    return groups, notes


def read_hooks(agent, directory):
    """What the hooks folder DIRECTORY holds for AGENT: {"path", "files", "sha256", "groups" (HOOK_STYLES "json"),
    "plugins" (HOOK_STYLES "modules"), "hooks" (one line per hook: event, matcher, command, the folder's files it
    runs), "notes", "errors"}. Hooks with errors never run and cannot be approved."""
    tree = hook_tree(directory)
    result = {"path": str(directory), "files": tree["files"], "sha256": tree["sha256"], "groups": {},
              "plugins": [], "hooks": [], "notes": [], "errors": list(tree["errors"])}
    names = [f["path"] for f in tree["files"]]
    style = HOOK_STYLES.get(agent)
    if style is None:  # no hook of the agent's a start can install: never run
        if names or tree["data"] is not None:
            result["errors"].append(f"hooks are not supported for {AGENT_NAMES[agent]}: "
                                    f"{NO_HOOKS.get(agent, 'its reviewed release has no hooks')}")
            result["sha256"] = None
        return result
    if style == "modules":
        suffixes = MODULE_SUFFIXES[agent]
        result["plugins"] = [name for name in names if "/" not in name and name.endswith(suffixes)]
        result["hooks"] = [{"plugin": name, "files": [name]} for name in result["plugins"]]
        if names and not result["plugins"]:
            result["errors"].append(f"no plugin module ({', '.join(suffixes)}) at the top of the folder")
        if result["errors"]:
            result["sha256"] = None
        return result
    if tree["data"] is None:
        if names or not tree["errors"]:
            result["errors"].append(f"no {HOOKS_FILE} at the top of the folder: it says which hooks run")
        return result
    try:
        document = json.loads(tree["data"].decode("utf-8"))
        result["groups"], result["notes"] = hook_groups(agent, document)
        if agent == "hermes":  # an event Hermes has no shell hook for would never run: not one to approve
            unknown = [event for event in result["groups"] if event not in HERMES_EVENTS]
            if unknown:
                raise ValueError(f"{HOOKS_FILE}: {unknown[0]} is no event Hermes runs shell hooks for (it has "
                                 f"{', '.join(HERMES_EVENTS)})")
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        result["errors"].append(str(exc) if isinstance(exc, ValueError) and HOOKS_FILE in str(exc)
                                else f"{HOOKS_FILE} is not valid JSON ({exc})")
        result["sha256"] = None
        return result
    for event, entries in result["groups"].items():
        for entry in entries:
            for handler in entry["hooks"]:
                runs = [name for name in names if name != HOOKS_FILE and f"{HOOK_DIR_VARIABLE}/{name}" in handler["command"]]
                result["hooks"].append({"event": event, "matcher": entry.get("matcher"), "command": handler["command"],
                                        "timeout": handler.get("timeout"), "files": runs})
    if result["errors"]:
        result["sha256"] = None
    return result


# --- the hooks of Claude plugins -----------------------------------------------------------------------------
#
# A plugin's hooks (hooks/hooks.json, or "hooks" in .claude-plugin/plugin.json) do not run while the agent's
# managed hooks are on (allowManagedHooksOnly). Approved like a kit's hooks (`sandbox-ai plugins claude
# trust-hooks PLUGIN`: the SHA-256 of the plugin's whole installed folder, which its commands may use), they
# join the managed configuration after the rule and kit hooks, with ${CLAUDE_PLUGIN_ROOT} set as Claude Code
# sets it for a plugin's own hooks. Without managed hooks they run as Claude Code runs them, as before.

PLUGIN_ROOT_VARIABLE = "${CLAUDE_PLUGIN_ROOT}"
PLUGIN_CACHE = PurePosixPath("/root/.claude/plugins/cache")  # where the plugin store's cache is in every sandbox
PLUGIN_LIMITS = (20000, 256 << 20, 32)  # files, bytes, depth of a plugin's folder (node_modules included)
PLUGIN_HOOKS_FILE = "hooks/hooks.json"
PLUGIN_MANIFEST = ".claude-plugin/plugin.json"
PLUGIN_KNOWN_VARIABLES = {PLUGIN_ROOT_VARIABLE, "${CLAUDE_PROJECT_DIR}", "$CLAUDE_PROJECT_DIR", "$CLAUDE_PLUGIN_ROOT"}


def plugin_trust_key(plugin):
    """What an approval records as the "kit" of PLUGIN's hooks."""
    return f"plugin:{plugin}"


def plugin_install(plugin, entries, store=None):
    """(host folder, sandbox folder) of PLUGIN as installed_plugins.json lists it (ENTRIES), or None. The path
    must lie in the cache (the store's sandbox could have written anything there)."""
    store = store or plugin_dir("claude")
    if store is None or not isinstance(entries, list):
        return None
    for entry in entries:
        path = entry.get("installPath") if isinstance(entry, dict) else None
        if not isinstance(path, str):
            continue
        sandbox = PurePosixPath(path)
        try:
            relative = sandbox.relative_to(PLUGIN_CACHE)
        except ValueError:
            continue
        if not relative.parts or any(part in ("", ".", "..") or bad_name(part) for part in relative.parts) \
                or path != os.path.normpath(path):
            continue
        return store / "cache" / Path(*relative.parts), str(sandbox)
    return None


def read_plugin_hooks(plugin, host_root, sandbox_root):
    """PLUGIN's hooks in its installed folder HOST_ROOT (SANDBOX_ROOT in the sandbox): like read_hooks, with
    "plugin" and the commands made to run as managed hooks (${CLAUDE_PLUGIN_ROOT} replaced and exported)."""
    tree = hook_tree(host_root, PLUGIN_LIMITS, keep=(PLUGIN_HOOKS_FILE, PLUGIN_MANIFEST), links=True)
    result = {"plugin": plugin, "path": str(host_root), "files": tree["files"], "sha256": tree["sha256"],
              "groups": {}, "hooks": [], "notes": [], "errors": list(tree["errors"]),
              "declared": os.path.lexists(Path(host_root) / PLUGIN_HOOKS_FILE)}
    documents = []
    try:
        if PLUGIN_HOOKS_FILE in tree["kept"]:
            documents.append((PLUGIN_HOOKS_FILE, json.loads(tree["kept"][PLUGIN_HOOKS_FILE].decode("utf-8"))))
        manifest = json.loads(tree["kept"][PLUGIN_MANIFEST].decode("utf-8")) if PLUGIN_MANIFEST in tree["kept"] else {}
        declared = manifest.get("hooks") if isinstance(manifest, dict) else None
        result["declared"] = result["declared"] or declared is not None
        for value in (declared if isinstance(declared, list) else [declared] if declared is not None else []):
            if isinstance(value, dict):
                documents.append((PLUGIN_MANIFEST, value))
                continue
            name = os.path.normpath(value[2:] if isinstance(value, str) and value.startswith("./") else str(value))
            listed = {f["path"]: f for f in tree["files"]}
            if name == PLUGIN_HOOKS_FILE and PLUGIN_HOOKS_FILE in tree["kept"]:
                continue  # the default file, named once more
            if name not in listed or "link" in listed[name] or name.startswith(".."):
                raise ValueError(f"{PLUGIN_MANIFEST}: hooks {str(value)[:80]!r} is no file of the plugin")
            data, why = read_at_path(host_root, name)
            if data is None or hashlib.sha256(data).hexdigest() != listed[name]["sha256"]:
                raise ValueError(f"{name}: {why or 'changed while it was read'}")
            documents.append((name, json.loads(data.decode("utf-8"))))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        result["errors"].append(f"its hook definitions cannot be read: {exc}")
    for name, document in documents:
        try:
            groups, notes = hook_groups("claude", document)
        except ValueError as exc:
            result["errors"].append(f"{name}: {str(exc).replace(HOOKS_FILE + ': ', '')}")
            continue
        result["notes"] += notes
        for event, entries in groups.items():
            for entry in entries:
                handlers = []
                for handler in entry["hooks"]:
                    command = handler["command"]
                    unknown = sorted(set(re.findall(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?", command))
                                     - PLUGIN_KNOWN_VARIABLES - {"$" + v for v in ("HOME", "PATH", "PWD")})
                    if unknown:
                        result["notes"].append(f"{event}: its command uses {', '.join(unknown)}, which Claude Code "
                                               "may set only for a plugin's own hooks")
                    result["hooks"].append({"event": event, "matcher": entry.get("matcher"), "command": command,
                                            "timeout": handler.get("timeout")})
                    handlers.append({**handler, "command": f"export CLAUDE_PLUGIN_ROOT={shlex.quote(sandbox_root)}; "
                                                           + command.replace(PLUGIN_ROOT_VARIABLE, sandbox_root)})
                result["groups"].setdefault(event, []).append({**entry, "hooks": handlers})
    if result["errors"]:
        result["sha256"] = None
    return result


def read_at_path(root, relative):
    """(bytes, None) of the file RELATIVE in ROOT, every folder on the way opened without following a link;
    (None, why) when that cannot be."""
    parts = PurePosixPath(relative).parts
    try:
        fd = os.open(root, DIR_FLAGS)
    except OSError as exc:
        return None, exc.strerror
    try:
        for part in parts[:-1]:
            child = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        return read_at(fd, parts[-1], HOOK_BYTES)
    except OSError as exc:
        return None, exc.strerror
    finally:
        os.close(fd)


def copy_plugin(source, target, limits=PLUGIN_LIMITS):
    """Copy a plugin's installed folder SOURCE to TARGET (new) through directory descriptors, as hook_tree reads it
    with LINKS: regular files with their executable bit, folders, and a symlink as a symlink (its target, never
    followed); a bad name, a special file or a folder too deep is left out (the copy's hash then differs from the
    approved one). ValueError beyond LIMITS (files, bytes, depth)."""
    max_files, max_bytes, max_depth = limits
    budget = {"files": 0, "bytes": 0}

    def walk(source_fd, target_fd, depth):
        with os.scandir(source_fd) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            if bad_name(name):
                continue
            info = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode) or stat.S_ISREG(info.st_mode):
                budget["files"] += 1
                if budget["files"] > max_files:
                    raise ValueError(f"more than {max_files} files")
            if stat.S_ISLNK(info.st_mode):
                os.symlink(os.readlink(name, dir_fd=source_fd), name, dir_fd=target_fd)
            elif stat.S_ISDIR(info.st_mode) and depth + 1 < max_depth:
                os.mkdir(name, 0o755, dir_fd=target_fd)
                child, copy = os.open(name, DIR_FLAGS, dir_fd=source_fd), os.open(name, DIR_FLAGS, dir_fd=target_fd)
                try:
                    walk(child, copy, depth + 1)
                finally:
                    os.close(child)
                    os.close(copy)
            elif stat.S_ISREG(info.st_mode):
                data, _ = read_at(source_fd, name, max_bytes)
                if data is None:
                    continue
                budget["bytes"] += len(data)
                if budget["bytes"] > max_bytes:
                    raise ValueError(f"more than {max_bytes >> 20} MiB")
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=target_fd)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    os.fchmod(stream.fileno(), 0o755 if info.st_mode & 0o111 else 0o644)
    Path(target).mkdir(mode=0o755, parents=True)
    source_fd = os.open(source, DIR_FLAGS)
    try:
        target_fd = os.open(target, DIR_FLAGS)
        try:
            walk(source_fd, target_fd, 0)
        finally:
            os.close(target_fd)
    finally:
        os.close(source_fd)


def checked_copy(info, copy, read):
    """INFO (read from the plugin store, approved) once more from a copy of its folder at COPY (copy_plugin), READ(
    copy) -> the copy's info: what runs is the copy, judged by its own hash - the store can change after the check
    (the store's own sandbox writes there, an update installs into it), and a change then reaches no sandbox. A copy
    that fails, or whose hash differs from INFO's (a change while it was made), is not trusted."""
    try:
        copy_plugin(info["path"], copy)
    except (OSError, ValueError) as exc:
        Path(copy).mkdir(mode=0o755, parents=True, exist_ok=True)
        return {**info, "sha256": None, "trusted": False, "errors": [f"not copied for the run: {exc}"]}
    again = read(copy)
    errors = list(again["errors"])
    if not errors and again["sha256"] != info["sha256"]:
        errors.append("it changed while it was copied for the run: start again (and review it again if you did not "
                      "change it)")
    return {**info, **again, "sha256": again["sha256"] if not errors else None, "errors": errors,
            "trusted": info["trusted"] and not errors, "copy": str(copy)}


def stage_plugin_hooks(plugins, installed_plugins, store=None, records=None, staging=None, target_root=None):
    """The hooks of the run's PLUGINS (ids) as INSTALLED_PLUGINS lists them: [{"plugin", "label", "kit",
    "trusted", "groups", "hooks", "notes", "errors", "sha256"}], only plugins with hooks. STAGING (a start): each
    approved plugin's folder is copied to STAGING/N and read again from there (checked_copy), its hooks run from that
    copy, TARGET_ROOT/N in the sandbox (${CLAUDE_PLUGIN_ROOT}) - never from the live store."""
    records = trust_records() if records is None else records
    staged = []
    for plugin in plugins:
        where = plugin_install(plugin, installed_plugins.get(plugin), store)
        if where is None:
            continue
        info = read_plugin_hooks(plugin, *where)
        if not info["declared"]:
            continue  # a plugin without hooks: nothing to approve
        info = {**info, "label": f"plugin {plugin}", "kit": plugin_trust_key(plugin),
                "trusted": hooks_trusted("claude", info["sha256"], plugin_trust_key(plugin), records)}
        if staging is not None and info["trusted"]:
            number = len(staged) + 1
            info = checked_copy(info, Path(staging) / str(number),
                                lambda copy: read_plugin_hooks(plugin, copy, f"{target_root}/{number}"))
        staged.append(info)
    return staged


# --- Codex and OpenCode 2: the same plugin folders, read as each of them reads them ---------------------------------
#
# Codex 0.169.0 (codex-rs/core-plugins: loader.rs, manifest.rs, store.rs; codex-rs/utils/plugins: plugin_namespace.rs)
# loads a plugin named in its configuration ([plugins."NAME@MARKETPLACE"] enabled) from
# CODEX_HOME/plugins/cache/MARKETPLACE/NAME/VERSION. Its manifest: plugin.json at the root when it names an Agent
# Plugins $schema (then no hooks and no apps), else the first of .codex-plugin/, .claude-plugin/, .cursor-plugin/
# plugin.json. It brings skills ("skills", default skills/), hooks ("hooks": a path, paths, an object or objects,
# which replace the default hooks/hooks.json; run with PLUGIN_ROOT, CLAUDE_PLUGIN_ROOT, PLUGIN_DATA and
# CLAUDE_PLUGIN_DATA set), MCP servers ("mcpServers": a path or an object, default .mcp.json) and apps (ChatGPT
# connectors: "apps", default .app.json). Plugin hooks do not run while allow_managed_hooks_only holds
# (codex-rs/hooks/src/engine/discovery.rs); a plugin's MCP servers are off when a requirement lists none for it
# (core/src/config/mod.rs filter_plugin_mcp_servers_by_requirements).
#
# OpenCode 2.2.5 (packages/core/src/config/plugin/source.ts, plugin/supervisor.ts, packages/plugin/src/host.ts) loads
# a configured local plugin from a directory: through its package.json "exports" when the package names itself and
# maps them, else its server or index module; the module's default export {id, setup} gets the whole plugin context
# (tools and their hooks, skills, sessions, MCP servers, shell) in OpenCode 2's own process. So such a plugin is code
# that runs as the agent: it runs only once approved, like a kit's hook module.

CODEX_PLUGIN_CACHE = PurePosixPath("/root/.codex/plugins/cache")
CODEX_LOCAL_VERSION = "local"
CODEX_PLUGIN_DATA = PurePosixPath("/root/.codex/plugins/data")  # Codex's PLUGIN_DATA: NAME-MARKETPLACE below it
CODEX_MANIFESTS = (".codex-plugin/plugin.json", ".claude-plugin/plugin.json", ".cursor-plugin/plugin.json")
CODEX_AGENT_MANIFEST = "plugin.json"
AGENT_PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/"
CODEX_HOOK_VARIABLES = ("PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "PLUGIN_DATA", "CLAUDE_PLUGIN_DATA")
# Marketplace names Codex keeps for its own (codex-rs/core-plugins: is_reserved_marketplace_name - OpenAI's
# marketplaces and the remote ones of remote.rs).
CODEX_RESERVED_MARKETPLACE = LazyRegex(r"openai-.*|created-by-me-remote|workspace-directory"
                                        r"|workspace-shared-with-me(?:-private|-unlisted)?")
OPENCODE2_PLUGINS = PurePosixPath("/sandbox/plugins")  # OpenCode 2's plugin folders: MARKETPLACE/NAME below it
# The extensions Bun resolves a module path without one to (packages/plugin/src/host.ts: resolveModule).
OPENCODE2_MODULE_SUFFIXES = (".tsx", ".ts", ".jsx", ".js", ".mjs", ".cjs")


def sandbox_root(agent, plugin, claude_root):
    """Where AGENT's sandbox finds PLUGIN (NAME@MARKETPLACE), installed by Claude at CLAUDE_ROOT. Codex: its cache
    folder of the plugin, version "local" - the version Codex takes whatever other versions lie beside it
    (codex-rs/core-plugin-common installed.rs: active_plugin_version), so none planted there replaces it."""
    name, marketplace = plugin.split("@")
    if agent == "codex":
        return str(CODEX_PLUGIN_CACHE / marketplace / name / CODEX_LOCAL_VERSION)
    if agent == "opencode2":
        return str(OPENCODE2_PLUGINS / marketplace / name)
    return str(claude_root)


def codex_manifest(kept):
    """(relative path of the manifest Codex reads, its JSON object or None, "agent" or "legacy") from KEPT ({path:
    bytes} of the candidates), or (None, None, None) when Codex finds none."""
    data = kept.get(CODEX_AGENT_MANIFEST)
    if data is not None:
        try:
            document = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            document = None
        schema = document.get("$schema") if isinstance(document, dict) else None
        if isinstance(schema, str) and schema.startswith(AGENT_PLUGIN_SCHEMA):
            return CODEX_AGENT_MANIFEST, document, "agent"
    for relative in CODEX_MANIFESTS:
        if relative in kept:
            try:
                document = json.loads(kept[relative].decode("utf-8"))
            except (UnicodeDecodeError, ValueError, RecursionError):
                document = None
            return relative, document if isinstance(document, dict) else None, "legacy"
    return None, None, None


def codex_hook_documents(manifest, files, host_root):
    """[(where, hooks object)] of the hooks Codex loads from a legacy plugin with MANIFEST: the manifest's "hooks"
    (a ./path, ./paths, an object or a list of objects: {"hooks": {EVENT: [...]}}), else hooks/hooks.json."""
    declared = manifest.get("hooks") if isinstance(manifest, dict) else None
    paths, inline = [], None
    if isinstance(declared, str):
        paths = [declared]
    elif isinstance(declared, list) and declared and all(isinstance(v, dict) for v in declared):
        inline = declared
    elif isinstance(declared, list) and all(isinstance(v, str) for v in declared):
        paths = declared
    elif isinstance(declared, dict):
        inline = [declared]
    if inline is not None:
        return [("plugin.json", entry.get("hooks") if isinstance(entry.get("hooks"), dict) else {})
                for entry in inline]
    chosen = [path[2:] for path in paths if path.startswith("./") and len(path) > 2]
    if not chosen:  # nothing usable named: the default file, as Codex falls back to it
        chosen = [PLUGIN_HOOKS_FILE] if PLUGIN_HOOKS_FILE in files else []
    documents = []
    for name in chosen:
        name = os.path.normpath(name)
        if name not in files or "link" in files[name] or name.startswith(".."):
            raise ValueError(f"hooks {name[:80]!r} is no file of the plugin")
        data, why = read_at_path(host_root, name)
        if data is None or hashlib.sha256(data).hexdigest() != files[name]["sha256"]:
            raise ValueError(f"{name}: {why or 'changed while it was read'}")
        document = json.loads(data.decode("utf-8"))  # a HooksFile: {"hooks": {EVENT: [...]}}
        documents.append((name, document.get("hooks") if isinstance(document, dict) and
                          isinstance(document.get("hooks"), dict) else {}))
    return documents


def codex_mcp_names(manifest, files, host_root):
    """The names of the MCP servers a legacy plugin declares ("mcpServers": a ./path or an object; else .mcp.json)."""
    declared = manifest.get("mcpServers") if isinstance(manifest, dict) else None
    document = None
    if isinstance(declared, dict):
        document = declared
    else:
        name = declared[2:] if isinstance(declared, str) and declared.startswith("./") else ".mcp.json"
        name = os.path.normpath(name)
        if name in files and "link" not in files[name]:
            data, _ = read_at_path(host_root, name)
            try:
                document = json.loads(data.decode("utf-8")) if data is not None else None
            except (UnicodeDecodeError, ValueError, RecursionError):
                document = {"(unreadable)": {}}
    if not isinstance(document, dict):
        return []
    servers = document.get("mcpServers") if isinstance(document.get("mcpServers"), dict) else document
    return sorted(str(name)[:64] for name in servers)[:50]


def read_codex_plugin(plugin, host_root, sandbox_root_path):
    """PLUGIN as Codex 0.169.0 reads its installed folder HOST_ROOT (SANDBOX_ROOT_PATH in the sandbox): like
    read_plugin_hooks (hooks with their variables set as Codex sets them, ready to run as managed hooks), and "mcp"
    (the names of its MCP servers), "apps" (it declares ChatGPT apps), "manifest", "format"."""
    keep = (CODEX_AGENT_MANIFEST, *CODEX_MANIFESTS)
    tree = hook_tree(host_root, PLUGIN_LIMITS, keep=keep, links=True)
    result = {"plugin": plugin, "path": str(host_root), "files": tree["files"], "sha256": tree["sha256"],
              "groups": {}, "hooks": [], "notes": [], "errors": list(tree["errors"]), "declared": False,
              "mcp": [], "apps": False, "manifest": None, "format": None}
    files = {f["path"]: f for f in tree["files"]}
    relative, manifest, kind = codex_manifest(tree["kept"])
    result["manifest"], result["format"] = relative, kind
    if relative is None:
        result["errors"].append("no plugin manifest Codex reads (.codex-plugin/plugin.json, .claude-plugin/"
                                "plugin.json, .cursor-plugin/plugin.json)")
        result["sha256"] = None
        return result
    name, marketplace = plugin.split("@")
    data_root = str(CODEX_PLUGIN_DATA / f"{name}-{marketplace}")
    try:
        result["mcp"] = codex_mcp_names(manifest if kind == "legacy" else None, files, host_root)
        if kind == "legacy":
            declared_apps = manifest.get("apps") if isinstance(manifest, dict) else None
            result["apps"] = isinstance(declared_apps, str) or ".app.json" in files
            documents = codex_hook_documents(manifest, files, host_root)
        else:
            documents = []  # an Agent Plugin brings no hooks to Codex
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        result["errors"].append(f"its hook definitions cannot be read: {exc}")
        documents = []
    exports = "; ".join(f"export {variable}={shlex.quote(value)}" for variable, value in (
        ("PLUGIN_ROOT", sandbox_root_path), ("CLAUDE_PLUGIN_ROOT", sandbox_root_path),
        ("PLUGIN_DATA", data_root), ("CLAUDE_PLUGIN_DATA", data_root)))
    for where, document in documents:
        try:
            groups, notes = hook_groups("codex", {"hooks": document} if document else {})
        except ValueError as exc:
            result["errors"].append(f"{where}: {str(exc).replace(HOOKS_FILE + ': ', '')}")
            continue
        result["notes"] += notes
        for event, entries in groups.items():
            for entry in entries:
                handlers = []
                for handler in entry["hooks"]:
                    command = handler["command"]
                    result["hooks"].append({"event": event, "matcher": entry.get("matcher"), "command": command,
                                            "timeout": handler.get("timeout")})
                    for variable, value in (("PLUGIN_ROOT", sandbox_root_path), ("CLAUDE_PLUGIN_ROOT",
                                                                                   sandbox_root_path),
                                            ("PLUGIN_DATA", data_root), ("CLAUDE_PLUGIN_DATA", data_root)):
                        command = command.replace("${" + variable + "}", value)
                    handlers.append({**handler, "command": f"{exports}; {command}"})
                result["groups"].setdefault(event, []).append({**entry, "hooks": handlers})
    result["declared"] = bool(result["hooks"])  # a plugin with errors is not given at all (codex_plugins)
    if result["errors"]:
        result["sha256"] = None
    return result


def opencode2_entry(files, kept):
    """(the module OpenCode 2.2.5 loads from a plugin folder, None) or (None, why): packages/plugin/src/host.ts
    resolve() - a package.json that names the package and maps "exports" ("./server" or "." to a file), else the
    folder's server module, else its index module."""
    manifest = None
    if "package.json" in kept:
        try:
            manifest = json.loads(kept["package.json"].decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            manifest = None  # OpenCode 2 counts it as missing
    if isinstance(manifest, dict) and isinstance(manifest.get("name"), str) and "exports" in manifest:
        exports = manifest["exports"]
        target = exports if isinstance(exports, str) else (
            next((exports[key] for key in ("./server", ".") if isinstance(exports, dict) and key in exports), None))
        if not isinstance(target, str) or not target.startswith("./"):
            return None, ("its package.json maps \"exports\" in a way sandbox-ai does not resolve (only a file for "
                          "\"./server\" or \".\"): which module OpenCode 2 would load cannot be checked")
        name = os.path.normpath(target[2:])
        if name not in files or "link" in files[name]:
            return None, f"its package.json exports {target[:80]!r}, which is no file of the plugin"
        return name, None
    for stem in ("server", "index"):
        found = [stem + suffix for suffix in OPENCODE2_MODULE_SUFFIXES if stem + suffix in files]
        if stem in files or any(path.startswith(stem + "/") for path in files):
            return None, f"its {stem} is a folder or a file without an extension: not a module sandbox-ai checks"
        if len(found) > 1:
            return None, f"it has {', '.join(found)}: which one OpenCode 2 loads depends on Bun's order"
        if found:
            if "link" in files[found[0]]:
                return None, f"{found[0]} is a symlink"
            return found[0], None
    return None, "no server or index module at its top: not an OpenCode 2 plugin"


def read_opencode2_plugin(plugin, host_root, sandbox_root_path):
    """PLUGIN's installed folder HOST_ROOT as OpenCode 2 loads it from SANDBOX_ROOT_PATH: {"plugin", "path", "files",
    "sha256" (the whole folder: what an approval covers), "entry", "hooks" (one line: the module), "notes", "errors",
    "declared": True}. The whole plugin is code in OpenCode 2's process: it is approved as a whole."""
    tree = hook_tree(host_root, PLUGIN_LIMITS, keep=("package.json",), links=True)
    result = {"plugin": plugin, "path": str(host_root), "sandbox_path": sandbox_root_path, "files": tree["files"],
              "sha256": tree["sha256"], "entry": None, "hooks": [], "notes": [], "errors": list(tree["errors"]),
              "declared": True, "groups": {}}
    files = {f["path"]: f for f in tree["files"]}
    entry, why = opencode2_entry(files, tree["kept"])
    if why:
        result["errors"].append(why)
    else:
        result["entry"] = entry
        result["hooks"] = [{"plugin": entry, "files": [entry]}]
    if result["errors"]:
        result["sha256"] = None
    return result


def read_store_plugin(agent, plugin, host_root, claude_root):
    """PLUGIN (installed by Claude at CLAUDE_ROOT in its sandbox, HOST_ROOT here) as AGENT reads it."""
    where = sandbox_root(agent, plugin, claude_root)
    if agent == "codex":
        return read_codex_plugin(plugin, host_root, where)
    if agent == "opencode2":
        return read_opencode2_plugin(plugin, host_root, where)
    return read_plugin_hooks(plugin, host_root, where)


def stage_store_plugins(agent, plugins, installed_plugins, store=None, records=None, staging=None):
    """Codex's and OpenCode 2's view of the run's PLUGINS (ids) as INSTALLED_PLUGINS lists them: [{read_store_plugin's
    keys, "host_root", "label", "kit", "trusted"}], every installed one (a plugin without hooks has nothing to
    approve: "trusted" is then True for Codex). STAGING (a start): an approved plugin with hooks (Codex) or code
    (OpenCode 2) is copied to STAGING/N and read again from there (checked_copy); "host_root" is then the copy, which
    the sandbox gets in the store's place - never the live store."""
    records = trust_records() if records is None else records
    staged = []
    for plugin in plugins:
        where = plugin_install(plugin, installed_plugins.get(plugin), store)
        if where is None:
            continue
        info = read_store_plugin(agent, plugin, *where)
        approved = hooks_trusted(agent, info["sha256"], plugin_trust_key(plugin), records)
        info = {**info, "host_root": str(where[0]), "label": f"plugin {plugin}", "kit": plugin_trust_key(plugin),
                "trusted": approved}
        if staging is not None and approved and info.get("declared") and info.get("hooks"):
            copy = Path(staging) / str(len(staged) + 1)
            info = checked_copy(info, copy, lambda folder: read_store_plugin(agent, plugin, folder, where[1]))
            info["host_root"] = str(copy)
        staged.append(info)
    return staged


def trust_records(path=None):
    """The approvals in PATH (trust_file()): [{"agent", "sha256", "kit", "path", "time", "hooks"}]."""
    path = Path(path or trust_file())
    try:
        data = read_regular(path, 4 << 20)
        document = json.loads(data) if data else {}
    except (OSError, ValueError, RecursionError):
        return []
    records = document.get("hooks") if isinstance(document, dict) else None
    return [r for r in records if isinstance(r, dict) and isinstance(r.get("agent"), str)
            and isinstance(r.get("sha256"), str)] if isinstance(records, list) else []


def hooks_trusted(agent, sha, kit, records=None):
    """True if the user approved hooks of exactly this content (SHA, from read_hooks) for AGENT in exactly this KIT
    (trust_argument: a kit's name, `default` or a --kit-dir folder). The same content in another kit, a project's
    --kit-dir say, is not approved by it: each kit is reviewed and approved for itself."""
    if not sha or not kit:
        return False
    return any(r["agent"] == agent and r["sha256"] == sha and r.get("kit") == kit
               for r in (trust_records() if records is None else records))


def change_trust(agent, info, kit, approve=True, path=None):
    """Record (APPROVE) or take back the approval of the hooks INFO (read_hooks) of KIT for AGENT; returns the
    records. Taking back drops every approval of that kit for AGENT, whatever its content."""
    path = Path(path or trust_file())
    if approve and not info.get("sha256"):
        raise ValueError("these hooks cannot be approved: " + "; ".join(info.get("errors") or ["nothing to approve"]))
    with locked(path.parent):
        records = [r for r in trust_records(path) if not (r["agent"] == agent and r.get("kit") == kit)]
        if approve:
            records.append({"agent": agent, "sha256": info["sha256"], "kit": kit, "path": info["path"],
                            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "hooks": [h.get("plugin") or f"{h['event']} {h.get('matcher') or '*'}: {h['command']}"
                                      for h in info["hooks"]][:100]})
        write_at(path.parent, path.name, (json.dumps({"version": TRUST_VERSION, "hooks": records}, indent=2)
                                          + "\n").encode())
    return records


def copy_hooks(source, target):
    """Copy the hooks folder SOURCE to TARGET (new) through directory descriptors: nothing followed, symlinks and
    special files left out (read_hooks of the copy then reports them missing)."""
    budget = {"files": 0, "bytes": 0}

    def walk(source_fd, target_fd, depth):
        with os.scandir(source_fd) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            if bad_name(name):
                continue
            info = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode) and depth + 1 < HOOK_DEPTH:
                os.mkdir(name, 0o755, dir_fd=target_fd)
                child, copy = os.open(name, DIR_FLAGS, dir_fd=source_fd), os.open(name, DIR_FLAGS, dir_fd=target_fd)
                try:
                    walk(child, copy, depth + 1)
                finally:
                    os.close(child)
                    os.close(copy)
            elif stat.S_ISREG(info.st_mode):
                data, _ = read_at(source_fd, name, HOOK_BYTES)
                if data is None:
                    continue
                budget["files"] += 1
                budget["bytes"] += len(data)
                if budget["files"] > HOOK_FILES or budget["bytes"] > HOOK_BYTES:
                    raise ValueError(f"more than {HOOK_FILES} files or {HOOK_BYTES >> 20} MiB")
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=target_fd)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    os.fchmod(stream.fileno(), 0o755 if info.st_mode & 0o111 else 0o644)
    Path(target).mkdir(mode=0o755, parents=True)
    source_fd, target_fd = os.open(source, DIR_FLAGS), os.open(target, DIR_FLAGS)
    try:
        walk(source_fd, target_fd, 0)
    finally:
        os.close(source_fd)
        os.close(target_fd)


def kit_hook_sources(agent, kit_sources):
    """[(label, hooks folder)] of the kits of a run that have hooks for AGENT."""
    found = []
    for label, root in kit_sources:
        folder = Path(root) / HOOKS_DIR
        if os.path.lexists(folder):
            found.append((label, folder))
    return found


def trust_argument(label, folder):
    """What `sandbox-ai kits trust-hooks` takes for the kit LABEL: its name, `default`, or its folder."""
    if label.startswith("kit "):
        return label[4:]
    if label == "home":
        return "default"
    if label.startswith("built-in kit "):
        return label[len("built-in kit "):]
    return str(Path(folder).parent.parent)


def stage_hooks(agent, kit_sources, staging, target_root, records=None):
    """Copy the hooks folder of every kit of a run (AGENT/hooks) to STAGING/N, read the copy and check its approval:
    [{"kit", "label", "source", "staged", "target" (TARGET_ROOT/N in the sandbox), "sha256", "trusted", "groups"
    (with ${HOOK_DIR} replaced by TARGET), "plugins", "hooks", "errors"}]. Only the copy is judged and run, so a
    change after the copy reaches no sandbox."""
    records = trust_records() if records is None else records
    staged = []
    for number, (label, folder) in enumerate(kit_hook_sources(agent, kit_sources), 1):
        copy, target = Path(staging) / str(number), f"{target_root}/{number}"
        errors = []
        try:
            copy_hooks(folder, copy)
        except (OSError, ValueError) as exc:
            errors.append(f"not copied: {exc}")
            copy.mkdir(mode=0o755, parents=True, exist_ok=True)
        info = read_hooks(agent, copy)
        source = read_hooks(agent, folder)  # what the copy left out (symlinks, special files) counts against it
        info["errors"] = list(dict.fromkeys(errors + source["errors"] + info["errors"]))
        if info["errors"]:
            info["sha256"] = None
        groups = {event: [{**entry, "hooks": [{**handler, "command": handler["command"].replace(HOOK_DIR_VARIABLE,
                                                                                                    target)}
                                               for handler in entry["hooks"]]}
                          for entry in entries] for event, entries in info["groups"].items()}
        kit = trust_argument(label, folder)
        staged.append({"kit": kit, "label": label, "source": str(folder),
                       "staged": str(copy), "target": target, "sha256": info["sha256"],
                       "trusted": hooks_trusted(agent, info["sha256"], kit, records), "groups": groups,
                       "plugins": info["plugins"], "hooks": info["hooks"], "notes": info["notes"],
                       "errors": info["errors"]})
    return staged
