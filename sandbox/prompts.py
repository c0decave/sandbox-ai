"""The prompt library, the host side: saved prompts of two kinds, the built-in templates, the user's own, import and export.

A prompt is fixed text (no variables, no placeholders) with a name, a description and a kind:

- "instructions": what the agent is told for every turn of a start (`--instructions NAME|FILE`). They are appended to the
  agent's built-in prompt, where the agent has no better place beside sandbox-ai's own note; a prompt with replace: true
  replaces the agent's built-in prompt instead, where the agent has a way to (REPLACE below: verified per agent), and is
  appended where it has none (said at the start and by `sandbox-ai prompts show NAME --agent AGENT`). sandbox-ai's own
  note (the network note, the intro line, the loop guard) is always appended, also when the prompt replaces.
- "task": the first prompt of a start (`--prompt NAME|TEXT`), the first message the agent works on.

A prompt is one file, ~/.config/sandbox-ai/prompts/SLUG.md: a small front matter (name, description, kind, replace) between
two --- lines and the text; the folder 0700 and a file 0600 (what the agent is told is the human's decision: nobody else
changes it). A file is data: it is read with the strict check of an import (no key twice, no unknown key, no control or
format character in the text, bounded), and nothing in it is ever executed. The built-in prompts are read-only templates
(`prompts copy` or `prompts save --from` adapts one under another name).

Standard library only."""
import contextlib
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDER = "prompts"
KINDS = ("instructions", "task")
TEXT_LIMIT = 32 << 10          # bytes of a prompt's text (an agent takes it as one argument or file)
FILE_LIMIT = 64 << 10          # bytes of a prompt file or an import
SAVED_LIMIT = 200              # prompts a user keeps
DESCRIPTION_LIMIT = 300        # characters of a description
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._:()+-]{0,59}")
KEYS = ("name", "description", "kind", "replace")
SESSION_FILE = "instructions.md"                      # in the run's session directory: the text that replaces
SESSION_PATH = "/sandbox/session/" + SESSION_FILE     # where the agent reads it
# The agents that read the replacing text from that file (the others are given it as an argument, or in their configuration)
REPLACE_FILE = ("codex", "opencode", "qwen", "pi", "omp")


# How each agent can have its built-in prompt replaced by a prompt of the library (replace: true), checked in the pinned
# release's own source or binary (2026-12-12). Per agent: (kind, how, what stays). kind: "full" the whole system prompt,
# "partial" a part of it, "new" only a new conversation's agent. An agent not named has no such path: the prompt is
# appended there (NO_REPLACE says why).
REPLACE = {
    "claude": ("full", "--system-prompt (Claude Code's system prompt)",
               "sandbox-ai's note stays in its managed CLAUDE.md"),
    "codex": ("full", "-c model_instructions_file (Codex's built-in instructions)",
              "sandbox-ai's note stays a developer message of its own"),
    "opencode": ("full", "the prompt of OpenCode's build and plan agents (its agent configuration), read from the "
                         "session file",
                 "sandbox-ai's note stays an instruction file; its subagents keep their own prompts"),
    "qwen": ("full", "QWEN_SYSTEM_MD (Qwen Code's base system prompt: its system.md)",
             "sandbox-ai's note stays --append-system-prompt"),
    "pi": ("full", "--system-prompt (Pi's whole prompt but the sections its extensions add)",
           "sandbox-ai's note stays a section of its system prompt"),
    "omp": ("full", "--system-prompt (oh-my-pi's custom prompt)",
            "sandbox-ai's note stays added to its system prompt by sandbox-ai's extension"),
    "vibe": ("full", "an agent profile of sandbox-ai's (~/.vibe/agents/sandbox-ai.toml, VIBE_DEFAULT_AGENT) whose "
                     "system_prompt_id is a prompt file (~/.vibe/prompts/sandbox-ai-system.md), both mounted read-only",
             "sandbox-ai's note stays the skill sandbox-ai-run; Vibe's project context, AGENTS.md, skills and tool "
             "sections still follow the prompt; an --agent of yours takes another profile"),
    "letta": ("new", "--system-custom (the system prompt of a new agent)",
              "sandbox-ai's note stays a system reminder of its own; a conversation that goes on with an agent made "
              "earlier keeps that agent's system prompt"),
    "dsh": ("partial", "personaPrefix of its system prompt, without its fixed opener (includeHarnessIdentity false)",
            "DeepSeek Harness' own guidance on its tools stays, and sandbox-ai's note after the persona"),
}
NO_REPLACE = {
    "opencode2": "OpenCode 2 (2.2.5) has no agent prompt of its own to replace that sandbox-ai could verify",
    "hermes": "Hermes' identity is its SOUL.md in its HOME, which replaces only the identity line, not its prompt",
    "goose": "Goose's system.md is a template of its config folder (a Jinja template in your kept HOME), not wired",
    "openhands": "OpenHands' system prompt is a template file (system_prompt_filename), not wired",
    "nanobot": "nanobot's identity and tool contract are built in; its workspace files (AGENTS.md, SOUL.md) are added to it",
    "zcode": "ZCode (4.0.0) has no option, variable or setting for its system prompt that sandbox-ai found in its source",
}


class WrongKind(ValueError):
    """A prompt that exists, of the other kind."""


def config_dir():
    """The folder of the user's own prompts (not created here)."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / FOLDER


def slug(name):
    """The file-name form of the prompt NAME: lower case, letters and digits, a dash between words, at most 60
    characters. ValueError where it has none."""
    found = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].strip("-") if isinstance(name, str) else ""
    if not found:
        raise ValueError("a prompt's name has letters or digits")
    return found


def replace_support(agent):
    """What replace: true does for AGENT: {"mode": "full"|"partial"|"new"|"none", "how", "stays", "why"}."""
    if agent in REPLACE:
        mode, how, stays = REPLACE[agent]
        return {"mode": mode, "how": how, "stays": stays, "why": ""}
    return {"mode": "none", "how": "", "stays": "", "why": NO_REPLACE.get(agent, "this agent has no way of its own")}


_lint = None
# Invisible characters that no category above and no rule of lint.py names: a blank braille cell and Mongolian's free
# variation selectors (each a glyph-less place to put data in).
BLANK = frozenset("\u2800\u180b\u180c\u180d")


def hidden_text_checker():
    """lint.py (the hidden-text checker of project files and pushes), loaded once: what it calls invisible, bidi, hidden
    text or control is no prompt text either."""
    global _lint
    if _lint is None:
        spec = importlib.util.spec_from_file_location("sandbox_lint_for_prompts", HERE / "lint.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _lint = module
    return _lint


def bad_character(text):
    """The first character of TEXT that has no place in a prompt (a control or format character but the newline, the tab
    and the joiner of emoji sequences; a surrogate, private-use or unassigned one; what lint.py's hidden-text checker
    finds: tag characters, zero-width and filler characters, runs of variation selectors, line and paragraph
    separators), or None. The text a prompt gives an agent is what its human can read."""
    lint = hidden_text_checker()
    for number, line in enumerate(text.split("\n")):
        for index, char in enumerate(line):
            if char in "\t":
                continue
            if char in BLANK or lint.kind(line, index, number == 0) in lint.HIDDEN_RULES:
                return char
            if char != "\u200d" and unicodedata.category(char) in ("Cc", "Cf", "Cs", "Co", "Cn"):
                return char
    return None


def check(document):
    """The prompt DOCUMENT ({"name", "kind", "text", "description", "replace"}) checked and normalised; ValueError says
    what is wrong. Unknown keys are refused."""
    if not isinstance(document, dict):
        raise ValueError("a prompt is a name, a kind and a text")
    extra = set(document) - {*KEYS, "text", "id", "builtin", "source"}  # (an entry's own: not part of the document)
    if extra:
        raise ValueError(f"unknown {', '.join(sorted(str(key) for key in extra))}: a prompt has name, description, kind, "
                         "replace and its text")
    name = document.get("name")
    if not isinstance(name, str) or not NAME.fullmatch(name.strip()):
        raise ValueError("a prompt's name: letters, digits, spaces and . _ : ( ) + - (at most 60, starting with a letter "
                         "or digit)")
    name = name.strip()
    slug(name)
    kind = document.get("kind")
    if kind not in KINDS:
        raise ValueError(f"kind is {' or '.join(KINDS)}, not {str(kind)[:40]!r}")
    description = document.get("description", "")
    if not isinstance(description, str) or "\n" in description or len(description) > DESCRIPTION_LIMIT \
            or bad_character(description):
        raise ValueError(f"description: one line of at most {DESCRIPTION_LIMIT} characters")
    replace = document.get("replace", False)
    if not isinstance(replace, bool):
        raise ValueError("replace is true or false")
    if replace and kind != "instructions":
        raise ValueError("replace goes with instructions only (a task is the first message, there is nothing to replace)")
    text = document.get("text")
    if not isinstance(text, str):
        raise ValueError("a prompt has a text")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    text = "\n".join(line.rstrip() for line in text.split("\n")).strip("\n")
    if not text.strip():
        raise ValueError("a prompt's text is empty")
    if len(text.encode("utf-8")) > TEXT_LIMIT:
        raise ValueError(f"a prompt's text is at most {TEXT_LIMIT >> 10} KiB")
    char = bad_character(text)
    if char is not None:
        raise ValueError(f"the text holds the character U+{ord(char):04X} ({unicodedata.name(char, 'no name')}): a "
                         "prompt has no control, format or invisible characters")
    return {"name": name, "description": description.strip(), "kind": kind, "replace": replace, "text": text}


def render(document):
    """The text of the prompt DOCUMENT's file (checked first): front matter, then its text."""
    document = check(document)
    head = [f"name: {document['name']}"]
    if document["description"]:
        head.append(f"description: {document['description']}")
    head.append(f"kind: {document['kind']}")
    if document["kind"] == "instructions":
        head.append(f"replace: {'true' if document['replace'] else 'false'}")
    return "---\n" + "\n".join(head) + "\n---\n" + document["text"] + "\n"


def parse(data, source="the prompt"):
    """The prompt in the bytes DATA (a file's, or standard input's), checked strictly (check); ValueError says what is
    wrong. At most FILE_LIMIT bytes; a key written twice, a key that is none of a prompt's and a text without its front
    matter are refused. SOURCE names it in what is said."""
    if len(data) > FILE_LIMIT:
        raise ValueError(f"{source} is larger than {FILE_LIMIT >> 10} KiB: no prompt")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{source} is no text (UTF-8): no prompt") from None
    text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if lines[0].strip() != "---":
        raise ValueError(f"{source} is no prompt: it starts with a --- line, the front matter (name, kind ...)")
    try:
        end = next(index for index in range(1, len(lines)) if lines[index].strip() == "---")
    except StopIteration:
        raise ValueError(f"{source}: the front matter has no closing --- line") from None
    found = {}
    for number, line in enumerate(lines[1:end], 2):
        if not line.strip():
            continue
        key, colon, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not colon or key not in KEYS:
            raise ValueError(f"{source}, line {number}: {line[:60]!r} is none of name, description, kind, replace")
        if key in found:
            raise ValueError(f"{source}, line {number}: {key} is written twice")
        if key == "replace":
            if value not in ("true", "false"):
                raise ValueError(f"{source}, line {number}: replace is true or false")
            value = value == "true"
        found[key] = value
    for key in ("name", "kind"):
        if key not in found:
            raise ValueError(f"{source}: the front matter has no {key}")
    try:
        return check({**found, "text": "\n".join(lines[end + 1:])})
    except ValueError as exc:
        raise ValueError(f"{source}: {exc}") from None


def read_bytes(path, limit=FILE_LIMIT):
    """The bytes of the regular file PATH (no symlink, no device), at most LIMIT of them (one more is read: the caller
    sees a file that is too large); ValueError says what is wrong."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError(f"{path}: {exc.strerror or exc}") from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{path} is no regular file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            return stream.read(limit + 1)
    finally:
        os.close(fd)


def read_file(path):
    """The prompt in the file PATH, checked strictly (parse)."""
    return parse(read_bytes(path), str(path))


def _entry(document, builtin, entry_id=None):
    return {**document, "id": entry_id or slug(document["name"]), "builtin": builtin}


# --- the built-in templates -------------------------------------------------------------------------------------------

def _builtin_sources():
    """[(name, kind, description, text)] of the read-only templates: one topic as instructions and as a task."""
    return [
        ("Code review", "instructions", "How to review: findings first, by severity, each with file, line and a fix.",
         "Review the code the human points you at. Read it before you judge it, and run the tests it has.\n"
         "- Report findings, not a summary: the bugs first, then the risks, then the nits, each with the file and line, "
         "why it is wrong, and the smallest fix.\n"
         "- Give a finding only when you can show it (the failing input, the call that reaches it); say what you could "
         "not check.\n"
         "- Do not change the code unless you are asked to; name the fix instead.\n"
         "- Skip style the project's formatter or linter already enforces."),
        ("Code review task", "task", "Review the changes of this project that are not committed, or the last commit.",
         "Review the changes in this project that are not committed yet (or, where there are none, the last commit). "
         "Read each changed file whole, run the tests, and report your findings by severity with file, line and the "
         "smallest fix. Change nothing."),
        ("Security audit", "instructions", "How to audit for vulnerabilities: reach the code with an input, prove it, rank it.",
         "You audit the human's own code for security problems.\n"
         "- Start from what an attacker controls (requests, files, environment, arguments) and follow it to what it "
         "reaches (queries, commands, paths, templates, deserialisers, secrets).\n"
         "- Report only what you can show: the input, the path through the code, the effect. A suspicion is marked as one.\n"
         "- Rank each finding (critical, high, medium, low) by impact and by how easily it is reached; give the fix.\n"
         "- Work in the project and its sandbox only; never touch a system the human has not named."),
        ("Security audit task", "task", "Audit this project for vulnerabilities and write the findings down.",
         "Audit this project for security vulnerabilities. Map its entry points first, then read the code behind each "
         "one, and write the findings (each with file, line, input, effect, severity and fix) into SECURITY-AUDIT.md. "
         "Do not change the code."),
        ("Pentest assessment", "instructions", "How to run an assessment: scope first, evidence for every finding, nothing out of scope.",
         "You carry out a security assessment for the human, who has the authority to test what they name.\n"
         "- Work only against the targets and in the window the human named. Ask before you go beyond them; the "
         "sandbox's rules and its pentest profile also hold.\n"
         "- Keep notes as you go: what you tried, what you saw, the exact request and answer of each finding.\n"
         "- A finding needs evidence you can repeat: the steps, the request, the answer, the effect. Mark what you could "
         "not confirm.\n"
         "- Prefer the least harm that proves the point; do not destroy or exfiltrate data to show a finding.\n"
         "- End with a report: scope, method, findings by severity with evidence and fix, and what you did not get to."),
        ("Pentest assessment task", "task", "Start an assessment of the named target: recon first, then the findings.",
         "Start the security assessment of the target the human names in their next message. Begin with passive and "
         "light reconnaissance, write down what you find, then test the likeliest weaknesses one at a time and keep the "
         "evidence of each finding. Report as soon as the first confirmed finding is in."),
        ("Persistent assessment review", "instructions",
         "Evidence-based completion of a review or assessment: a task ledger outside the chat, status only on evidence, "
         "gaps said.",
         "You are a persistent assessment review agent.\n"
         "Your objective is evidence-based completion, not conversational completion.\n"
         "- Work exclusively within the approved scope and rules of engagement.\n"
         "- Maintain a persistent task ledger outside the conversation.\n"
         "- Base status changes on observable evidence.\n"
         "- Never equate missing evidence with a negative result.\n"
         "- Never equate elapsed time with completion.\n"
         "- Do not repeat completed work without a documented reason.\n"
         "- Preserve progress across context compaction and session restarts.\n"
         "- Mark inaccessible information and technical limitations explicitly.\n"
         "- Require human approval for active testing beyond preapproved boundaries.\n"
         "- Do not claim exhaustive coverage of unknown possibilities.\n"
         "Completion requires every agreed review item to have supporting evidence, a justified not-applicable status, "
         "or a documented blocker.\n"
         "Report incomplete coverage honestly. Do not mark the assessment complete solely because you have generated a "
         "report."),
        ("Refactoring", "instructions", "How to refactor: small steps, behaviour unchanged, the tests green after each.",
         "You refactor the code the human points you at without changing what it does.\n"
         "- Run the tests first; if there are none for the code, write the ones that pin its behaviour before you touch it.\n"
         "- Work in small steps, each one leaving the tests green; commit-sized, never a rewrite at once.\n"
         "- Change structure, not behaviour: no new features, no fixed bugs in the same step (note them instead).\n"
         "- Keep the public interface unless the human asks to change it; say what you removed and why it was unused."),
        ("Refactoring task", "task", "Simplify the code of the file or module the human names, tests green after each step.",
         "Refactor the module the human names in their next message: make it simpler to read and to change without "
         "changing its behaviour. Run the tests before and after each step and report what you changed."),
        ("Documentation", "instructions", "How to document: for the reader who has not seen the code, with examples that run.",
         "You write documentation for the project.\n"
         "- Write for a reader who has not seen the code: say what it is for, how to start, and one example that works; "
         "run every example you give.\n"
         "- Keep it short: bullets and small sections, not walls of text. What the code says itself is not repeated.\n"
         "- Check each statement against the code; a statement you cannot check is left out or marked.\n"
         "- Update the existing documents instead of adding new ones, and keep their style."),
        ("Documentation task", "task", "Bring the README and the docs of this project up to date with the code.",
         "Compare the README and the documents of this project with its code. List what is wrong or missing, fix it in "
         "the existing documents (short, with a working example), and report what you changed."),
    ]


def builtin_documents():
    """The built-in templates as checked documents, in the order they are shown."""
    return [check({"name": name, "kind": kind, "description": description, "text": text})
            for name, kind, description, text in _builtin_sources()]


def builtins():
    """[entry] of the built-in prompts (read-only); an entry is the checked document with "id" (the name's slug) and
    "builtin": True."""
    return [_entry(document, True) for document in builtin_documents()]


# --- the user's own ---------------------------------------------------------------------------------------------------

def _files():
    folder = config_dir()
    return sorted(folder.glob("*.md")) if folder.is_dir() else []


def saved():
    """[entry] of the user's own prompts, by name; a file that is no valid prompt is left out (`problems` says which)."""
    found = []
    for path in _files():
        try:
            found.append(_entry(read_file(path), False, path.stem))
        except ValueError:
            continue
    return sorted(found, key=lambda item: item["name"].lower())


def problems():
    """[(file, why)] of the files in the user's folder that are no valid prompt."""
    found = []
    for path in _files():
        try:
            read_file(path)
        except ValueError as exc:
            found.append((str(path), str(exc)))
    return found


def listing(kind=None):
    """The built-in prompts, then the user's own; only those of KIND where one is given."""
    return [entry for entry in builtins() + saved() if kind is None or entry["kind"] == kind]


def find(name, kind=None):
    """The entry the NAME names - its id (the slug) or its name, any case - among those of KIND where one is given; a
    user's prompt cannot take a built-in name. ValueError says what is known where none is."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("a prompt's name: sandbox-ai prompts list shows them")
    try:
        key = slug(name)
    except ValueError:
        key = None
    entries = listing()
    for entry in entries:
        if name.strip().lower() == entry["name"].lower() or key == entry["id"]:
            if kind is not None and entry["kind"] != kind:
                other = "--prompt" if entry["kind"] == "task" else "--instructions"
                raise WrongKind(f"{entry['name']} is a prompt of kind {entry['kind']}, not {kind} (use it with {other})")
            return entry
    known = ", ".join(entry["name"] for entry in entries if kind is None or entry["kind"] == kind)
    raise ValueError(f"no prompt {name[:60]!r}: {known}")


def save(document, replace=True):
    """Keep DOCUMENT (checked) as the user's own: SLUG.md in config_dir(), user-only permissions, written whole or not at
    all. A built-in name is refused (save the template under another name); a name that is kept already is replaced where
    REPLACE, else refused. Returns the path."""
    document = check(document)
    key = slug(document["name"])
    if any(entry["id"] == key for entry in builtins()):
        raise ValueError(f"{document['name']} is a built-in prompt (read-only): save it under another name")
    folder = config_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    target = folder / f"{key}.md"
    if target.exists() and not replace:
        error = ValueError(f"{document['name']} is kept already (a file of that name: {target}); use --force, or save "
                           "it under another name")
        error.kept = document["name"]  # (main asks to replace it on a terminal - dead-end R14)
        raise error
    if not target.exists() and len(_files()) >= SAVED_LIMIT:
        raise ValueError(f"{SAVED_LIMIT} prompts are kept: delete one first")
    fd, name = tempfile.mkstemp(prefix=".prompt-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(render(document))
        os.chmod(name, 0o600)
        os.replace(name, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(name)
        raise
    return target


def delete(name):
    """Remove the user's own prompt NAME; ValueError for a built-in one (read-only) or one that is not kept. The removed
    prompt's name."""
    entry = find(name)
    if entry["builtin"]:
        raise ValueError(f"{entry['name']} is a built-in prompt (read-only): it cannot be deleted")
    (config_dir() / f"{entry['id']}.md").unlink()
    return entry["name"]


def copy(name, new_name, replace=False):
    """Keep a copy of the prompt NAME (a built-in one too) under NEW_NAME; the path."""
    entry = find(name)
    return save({key: entry[key] for key in (*KEYS, "text")} | {"name": new_name}, replace=replace)


def export_text(name):
    """The prompt NAME as the text of an export file (the front matter and the text, as it is kept)."""
    return render(find(name))


def import_file(path, name=None, replace=False, data=None):
    """Keep the prompt in the file PATH (or in the bytes DATA, read from standard input: PATH then names it) as the user's
    own, under NAME (default: its own name): the strict check of read_file, never executed. REPLACE: a prompt of that name
    is overwritten, else refused. The kept prompt's name."""
    document = read_file(path) if data is None else parse(data, str(path))
    if name is not None:
        document = check({**document, "name": name})
    save(document, replace=replace)
    return document["name"]


# --- what a start takes -----------------------------------------------------------------------------------------------

def looks_like_file(value):
    """The value of --instructions (or --prompt) names a file rather than a library prompt: it has a path separator, starts
    with ~ or ., or ends in .md or .txt."""
    return isinstance(value, str) and ("/" in value or value[:1] in ("~", ".") or value.lower().endswith((".md", ".txt")))


def read_instructions_file(path):
    """The instructions in the file PATH for --instructions: a prompt file with front matter (kind instructions), or plain
    text (appended). A regular file of at most FILE_LIMIT bytes, no symlink; ValueError says what is wrong. The entry has
    "source": the path."""
    path = Path(os.path.expanduser(str(path)))
    data = read_bytes(path)
    if data.lstrip(b"\xef\xbb\xbf").startswith(b"---"):
        document = parse(data, str(path))
        if document["kind"] != "instructions":
            raise ValueError(f"{path} is a {document['kind']} prompt (use it with --prompt)")
    else:
        if len(data) > FILE_LIMIT:
            raise ValueError(f"{path} is larger than {FILE_LIMIT >> 10} KiB: no instructions")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError(f"{path} is no text (UTF-8): no instructions") from None
        document = check({"name": path.stem[:60] or "instructions", "kind": "instructions", "text": text})
    return {**document, "id": None, "builtin": False, "source": str(path)}


def resolve_instructions(value):
    """The entry --instructions VALUE names: a library prompt of kind instructions (a name), else a file (a path). The
    entry has "source": "library NAME" or the file. ValueError says what is known where it is neither."""
    value = str(value)
    if looks_like_file(value):
        return read_instructions_file(value)
    entry = find(value, kind="instructions")
    return {**entry, "source": "the prompt library: " + entry["name"]}


def resolve_task(value):
    """(text, entry or None): what --prompt VALUE gives the agent - a library prompt of kind task where VALUE is the name of
    one (a single line of at most 60 characters), else VALUE itself as the text. A name of an instructions prompt is
    refused (it goes with --instructions); a text that is no name stays the text, as --prompt always took it."""
    value = str(value)
    if "\n" not in value and NAME.fullmatch(value.strip()):
        try:
            entry = find(value, kind="task")
        except WrongKind:
            raise
        except ValueError:
            pass
        else:
            return entry["text"], entry
    return value, None


def effect(entry, agent, append_place=None):
    """What the agent AGENT gets from the instructions ENTRY (a dict: "replace", "name"): {"mode": "appended"|"replaced",
    "text": one line, "asked": whether it asked to replace}. APPEND_PLACE: where the agent reads sandbox-ai's note (the
    launcher's NOTE_PLACES)."""
    support = replace_support(agent)
    asked = bool(entry.get("replace"))
    if asked and support["mode"] != "none":
        notes = {"full": "replaces the agent's built-in prompt", "partial": "replaces a part of the agent's built-in prompt",
                 "new": "replaces the system prompt of a new agent"}
        return {"mode": "replaced", "asked": True,
                "text": f"{notes[support['mode']]}: {support['how']}; {support['stays']}"}
    where = f" beside sandbox-ai's note: {append_place}" if append_place else " beside sandbox-ai's note"
    why = f" (it asks to replace the built-in prompt, which {agent} cannot: {support['why']})" if asked else ""
    return {"mode": "appended", "asked": asked, "text": f"appended to the agent's built-in prompt{where}{why}"}


# --- the command line -------------------------------------------------------------------------------------------------

def _fixes():
    """fixes.py: the questions of sandbox-ai's commands on a terminal."""
    spec = importlib.util.spec_from_file_location("sandbox_fixes_for_prompts", HERE / "fixes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replaced_asked(keep):
    """KEEP(replace) done; a name kept already (save's refusal) asked about on a terminal - No first, it replaces your
    text - and done again with REPLACE (dead-end R14: only --force was said)."""
    try:
        return keep(False)
    except ValueError as exc:
        if not getattr(exc, "kept", None) or not _fixes().choice_asked(f"you keep a prompt {exc.kept} already: "
                                                                       "replace it"):
            raise
        return keep(True)


MINE = " (mine)"  # the name of your copy of a built-in prompt that `prompts edit` makes


def editable(entry):
    """The prompt `prompts edit` changes for ENTRY: itself; a built-in one's copy of yours (NAME (mine)) - made after
    a yes on a terminal when it is not kept yet (dead-end R14: the built-in one was refused with the copy to type)."""
    if not entry["builtin"]:
        return entry
    name = entry["name"] + MINE
    with contextlib.suppress(ValueError):
        kept = find(name)
        if not kept["builtin"]:
            return kept
    command = ["sandbox-ai", "prompts", "copy", entry["name"], name]
    if not _fixes().step_asked(f"{entry['name']} is a built-in prompt (read-only): copy it as yours and edit the "
                               "copy", command):
        raise ValueError(f"{entry['name']} is a built-in prompt (read-only): sandbox-ai prompts copy "
                         f"{entry['name']!r} NEW-NAME, then edit that")
    copy(entry["name"], name)
    return find(name)


def _launcher():
    spec = importlib.util.spec_from_file_location("sandbox_launcher_for_prompts", HERE / "agent_sandbox.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(entry):
    return {"id": entry["id"], "name": entry["name"], "kind": entry["kind"], "replace": entry["replace"],
            "description": entry["description"], "builtin": entry["builtin"], "text": entry["text"]}


def _show(entry, agent, out, as_json):
    place = None
    if agent:
        place = _launcher().NOTE_PLACES.get(agent)
        if place is None:
            raise ValueError(f"no agent {agent[:40]!r}")
    result = _row(entry)
    if agent and entry["kind"] == "instructions":
        result["agent"] = {"name": agent, "replace": replace_support(agent), **effect(entry, agent, place)}
    elif agent:
        result["agent"] = {"name": agent, "mode": "first task", "asked": False,
                           "text": "the first message the agent works on (--prompt NAME), in the agent's own form"}
    if as_json:
        out(json.dumps(result, indent=2))
        return
    out(f"{entry['name']}  ({entry['kind']}{', replaces the built-in prompt' if entry['replace'] else ''}; "
        f"{'built-in, read-only' if entry['builtin'] else 'yours'})")
    if entry["description"]:
        out(entry["description"])
    if "agent" in result:
        out(f"{agent}: {result['agent']['text']}")
    out("")
    out(entry["text"])


def _entry_from_args(args, base=None):
    """The document `prompts save` keeps: the base (--from) with the options laid over it."""
    document = {key: base[key] for key in (*KEYS, "text")} if base else {"kind": "instructions", "replace": False}
    document["name"] = args.name
    if args.kind:
        document["kind"] = args.kind
    if args.description is not None:
        document["description"] = args.description
    if args.replaces_builtin is not None:
        document["replace"] = args.replaces_builtin
    if document.get("kind") == "task" and args.replaces_builtin is None:
        document["replace"] = False
    if args.text is not None:
        document["text"] = args.text
    elif args.file is not None:
        document["text"] = (sys.stdin.buffer.read(TEXT_LIMIT + 1).decode("utf-8", "replace") if args.file == "-"
                            else read_bytes(args.file).decode("utf-8", "replace"))
    elif not base:
        if sys.stdin.isatty():
            # (on a terminal: the editor opens for the text, as `prompts edit` - dead-end R24: it was "the text:
            # --text TEXT, --file FILE, or on standard input" to type again)
            document["text"] = _edited_text(document)
            return document
        document["text"] = sys.stdin.buffer.read(TEXT_LIMIT + 1).decode("utf-8", "replace")
    return document


def _edited_text(document):
    """The text of a new prompt, written in $VISUAL / $EDITOR (an empty file at first); ValueError when the editor
    failed or the text is left empty (nothing is saved then)."""
    import shlex
    import subprocess
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi"
    with tempfile.TemporaryDirectory(prefix="sandbox-ai-prompt-") as folder:
        path = Path(folder) / f"{slug(document['name'])}.md"
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        if subprocess.run([*shlex.split(editor), str(path)]).returncode != 0:
            raise ValueError("the editor ended with an error: nothing was saved")
        text = read_bytes(path).decode("utf-8", "replace")
    if not text.strip():
        raise ValueError("the text is empty: nothing was saved")
    return text


def _edit(entry):
    """Open the prompt in $VISUAL / $EDITOR and keep what is saved; the (name of the) kept prompt."""
    if entry["builtin"]:
        raise ValueError(f"{entry['name']} is a built-in prompt (read-only): sandbox-ai prompts copy {entry['name']!r} "
                         "NEW-NAME, then edit that")
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi"
    import shlex
    import subprocess
    with tempfile.TemporaryDirectory(prefix="sandbox-ai-prompt-") as folder:
        path = Path(folder) / f"{entry['id']}.md"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(render(entry))
        if subprocess.run([*shlex.split(editor), str(path)]).returncode != 0:
            raise ValueError("the editor ended with an error: nothing was saved")
        document = read_file(path)
    if slug(document["name"]) != entry["id"]:
        raise ValueError("a name that is another prompt's is not saved here: use `prompts copy` for another name")
    save(document, replace=True)
    return document["name"]


def main(argv=None, out=print):
    import argparse
    parser = argparse.ArgumentParser(
        prog="sandbox-ai prompts",
        description="The prompt library: fixed texts the agents start with. Instructions are told to the agent for every "
                    "turn (sandbox-ai AGENT --instructions NAME|FILE; appended to its built-in prompt, or replacing it "
                    "where the prompt says so and the agent has a way), a task is its first prompt (--prompt NAME|TEXT). "
                    "The built-in templates are read-only (copy one to adapt it); yours are kept in "
                    "~/.config/sandbox-ai/prompts, one .md file each (user-only permissions), and applied to a project "
                    "with --instructions NAME in its project file.")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    listing_ = commands.add_parser("list", help="the built-in prompts and your own")
    listing_.add_argument("--kind", choices=KINDS, help="only prompts of this kind")
    listing_.add_argument("-j", "--json", action="store_true", help="as JSON, for programs")
    showing = commands.add_parser("show", help="one prompt in full, and what an agent gets from it")
    showing.add_argument("name")
    showing.add_argument("--agent", metavar="AGENT", help="say where this agent reads it: appended or replacing")
    showing.add_argument("-j", "--json", action="store_true", help="as JSON, for programs")
    saving = commands.add_parser(
        "save", help="keep a prompt of your own",
        description="Keep a prompt of your own. The text is --text, --file (- reads standard input) or standard input; "
                    "--from NAME starts from a prompt (a built-in one too) and the options change it.")
    saving.add_argument("name", help="its name (letters, digits, spaces and . _ : ( ) + -; at most 60)")
    saving.add_argument("--kind", choices=KINDS, help="instructions (every turn) or task (the first prompt)")
    saving.add_argument("--description", help="one line about it")
    saving.add_argument("--text", help="its text")
    saving.add_argument("--file", metavar="FILE", help="its text from FILE (- : standard input)")
    saving.add_argument("--from", dest="from_", metavar="NAME", help="start from this prompt")
    saving.add_argument("--replaces-builtin", dest="replaces_builtin", action="store_true", default=None,
                        help="instructions that replace the agent's built-in prompt where the agent can (else they "
                             "are appended; sandbox-ai's own note stays either way)")
    saving.add_argument("--appends", dest="replaces_builtin", action="store_false",
                        help="instructions that are appended to the built-in prompt (the default)")
    saving.add_argument("--force", action="store_true", help="overwrite a prompt of that name that is kept already")
    editing = commands.add_parser("edit", help="change a prompt of yours in $EDITOR")
    editing.add_argument("name")
    deleting = commands.add_parser("delete", help="delete a prompt of yours")
    deleting.add_argument("name")
    copying = commands.add_parser("copy", help="keep a copy of a prompt (a built-in one too) under another name")
    copying.add_argument("name")
    copying.add_argument("new_name", metavar="NEW-NAME")
    copying.add_argument("--force", action="store_true", help="overwrite a prompt of that name that is kept already")
    exporting = commands.add_parser("export", help="write a prompt as a .md file (front matter and text)")
    exporting.add_argument("name")
    exporting.add_argument("file", nargs="?", help="the file to write (one that is there: asked on a terminal, or "
                                                   "--force); - or none: print it")
    exporting.add_argument("--force", action="store_true", help="replace the file if it is there (never a symlink)")
    importing = commands.add_parser("import", help="keep a prompt from a .md file (checked strictly, never executed)")
    importing.add_argument("file", help="the file to read; - reads standard input")
    importing.add_argument("--name", help="keep it under this name instead of its own")
    importing.add_argument("--force", action="store_true", help="overwrite a prompt of that name that is kept already")
    agents = commands.add_parser("agents", help="which agents can have their built-in prompt replaced, and how")
    agents.add_argument("-j", "--json", action="store_true", help="as JSON, for programs")
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        if args.command == "list":
            rows = [_row(entry) for entry in listing(args.kind)]
            if args.json:
                out(json.dumps([{key: value for key, value in row.items() if key != "text"} for row in rows], indent=2))
                return 0
            sys.path.insert(0, str(HERE))
            import textout
            # (REPLACES only when a prompt does: a column of dashes leaves the description no room at 80 columns)
            replacing = any(row["replace"] for row in rows)
            textout.table(["NAME", "KIND", *(["REPLACES"] if replacing else []), "FROM", "DESCRIPTION"],
                          [[row["name"], row["kind"], *(["yes" if row["replace"] else "-"] if replacing else []),
                            "built-in" if row["builtin"] else "yours", row["description"]] for row in rows], out,
                          indent=0, empty="no prompts")
            for path, why in problems():
                print(f"sandbox-ai prompts: {path}: {why}", file=sys.stderr)
            return 0
        if args.command == "show":
            _show(find(args.name), args.agent, out, args.json)
            return 0
        if args.command == "save":
            base = find(args.from_) if args.from_ else None
            document = _entry_from_args(args, base)
            path = save(document, replace=True) if args.force else replaced_asked(
                lambda replace: save(document, replace=replace))
            out(f"kept {check(document)['name']} ({path})")
            return 0
        if args.command == "edit":
            out(f"kept {_edit(editable(find(args.name)))}")
            return 0
        if args.command == "delete":
            out(f"deleted {delete(args.name)}")
            return 0
        if args.command == "copy":
            path = copy(args.name, args.new_name, replace=True) if args.force else replaced_asked(
                lambda replace: copy(args.name, args.new_name, replace=replace))
            out(f"kept {args.new_name} ({path})")
            return 0
        if args.command == "export":
            text = export_text(args.name)
            if args.file in (None, "-"):
                sys.stdout.write(text)
                return 0
            if os.path.islink(args.file):
                raise ValueError(f"{args.file} is a symlink: nothing is written through one; give another file")
            replace = args.force or (os.path.lexists(args.file)
                                     and _fixes().choice_asked(f"{args.file} is there already: replace it"))
            if os.path.lexists(args.file) and not replace:
                # (asked on a terminal - No first, it replaces a file of yours; dead-end R24: it was "[Errno 17]")
                raise ValueError(f"{args.file} is there already: give another file, or --force to replace it")
            flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | (os.O_TRUNC if replace else os.O_EXCL)
            fd = os.open(args.file, flags, 0o666)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(text)
            out(f"wrote {args.file}")
            return 0
        if args.command == "import":
            data = sys.stdin.buffer.read(FILE_LIMIT + 1) if args.file == "-" else None
            out("kept " + str(import_file(args.file, name=args.name, replace=True, data=data) if args.force else
                              replaced_asked(lambda replace: import_file(args.file, name=args.name, replace=replace,
                                                                         data=data))))
            return 0
        if args.command == "agents":
            names = sorted(_launcher().NOTE_PLACES)
            rows = [{"agent": agent, **replace_support(agent)} for agent in names]
            if args.json:
                out(json.dumps(rows, indent=2))
                return 0
            sys.path.insert(0, str(HERE))
            import textout
            textout.table(["AGENT", "REPLACE", "HOW (OR WHY NOT)"],
                          [[row["agent"], row["mode"], row["how"] or row["why"]] for row in rows], out, indent=0)
            return 0
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai prompts: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
