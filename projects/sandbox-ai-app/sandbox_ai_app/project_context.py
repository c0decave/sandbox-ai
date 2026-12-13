"""Where the cursor is in a project file (.sandbox-ai.json) and what can be typed there: the logic of the project file
editor's Ctrl+Space help and of its help pane, without Qt (project_editor.py is the window).

The text up to the cursor is read as JSON by a small scanner that never fails (the text is half typed): it knows which
containers the cursor is in, the key a list belongs to, the strings the list holds already and whether the cursor is in a
string. From that:

- in the object's key position: the keys of the file (version, agent, options ...);
- in the "options" list: an option - or, right after one that takes a value, that option's value (its choices, the
  names this machine has, an example);
- as the value of agent, mode and canaries: their words.

An item that is chosen replaces the whole string the cursor is in (its quotes too) and comes with the part to select
afterwards - the example value, to be typed over - so `"--allow-host", "example.org"` is one choice. The data - the
options with help and example, the keys - is sandbox-ai's own (projectfile.listing(): `sandbox-ai wizard options`).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

OPTION_LISTS = ("options",)  # the lists whose strings are start options (agent_args are the agent's own words)
VALUE_KEYS = {"agent": "agents", "mode": "modes", "canaries": "categories"}  # key -> listing's word list
SEPARATE = ", "


@dataclass
class Context:
    """kind: "key" (a key of the file), "option" (an item of options), "value" (the value of OPTION), "key-value" (the value
    of KEY), "none". PREFIX: what is typed of the string so far; START, END: what a choice replaces (the string with its
    quotes when the cursor is in one, else the cursor); LITERAL: the whole string the cursor is in, when it is in one;
    LEAD: what a choice starts with where the previous item has no comma after it; KEYS_PRESENT: the keys the file has."""
    kind: str = "none"
    prefix: str = ""
    start: int = 0
    end: int = 0
    literal: str | None = None
    in_string: bool = False
    lead: str = ""
    option: str | None = None
    key: str | None = None
    keys_present: set = field(default_factory=set)
    options_present: list = field(default_factory=list)
    agent: str | None = None


def unescaped(raw):
    try:
        return json.loads(f'"{raw}"')
    except (ValueError, RecursionError):
        return raw


def literal_end(text, start):
    """The offset after the closing quote of the string that opens at START, or None (not closed on its line)."""
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == '"':
            return index + 1
        if char == "\n":
            return None
        index += 1
    return None


class Frame:
    __slots__ = ("kind", "key", "expect_key", "last_key", "done", "items", "keys")

    def __init__(self, kind, key=None):
        self.kind, self.key = kind, key
        self.expect_key, self.last_key, self.done = kind == "object", None, False
        self.items = []  # an array's strings so far
        self.keys = set()  # an object's keys so far


def scan(text, offset):
    """(frames, string start or None) at OFFSET of TEXT: the containers the cursor is in and the string it is in."""
    frames, index, string_start = [], 0, None
    limit = min(offset, len(text))
    while index < limit:
        char = text[index]
        if string_start is not None:
            if char == "\\":
                index += 2
                continue
            if char == '"':
                value = unescaped(text[string_start + 1:index])
                top = frames[-1] if frames else None
                if top is not None and top.kind == "object" and top.expect_key:
                    top.last_key, top.expect_key = value, False
                    top.keys.add(value)
                elif top is not None and top.kind == "array":
                    top.items.append(value)
                    top.done = True
                elif top is not None:
                    top.done = True
                string_start = None
            elif char == "\n":
                string_start = None  # (a string does not go on past its line: the scanner starts afresh)
            index += 1
            continue
        if char == '"':
            string_start = index
        elif char in "{[":
            top = frames[-1] if frames else None
            key = top.last_key if top is not None and top.kind == "object" else top.key if top is not None else None
            frames.append(Frame("object" if char == "{" else "array", key))
        elif char in "}]":
            if frames:
                frames.pop()
            if frames:
                frames[-1].done = True
        elif char == ",":
            if frames:
                top = frames[-1]
                top.done = False
                if top.kind == "object":
                    top.expect_key, top.last_key = True, None
        elif char == ":":
            if frames and frames[-1].kind == "object":
                frames[-1].expect_key = False
        elif not char.isspace() and frames:
            frames[-1].done = True  # (a number, true, false, null)
        index += 1
    return frames, string_start


def agent_of(text):
    """The file's "agent", read loosely from its text (the file may not parse yet)."""
    found = re.search(r'"agent"\s*:\s*"([A-Za-z0-9_-]*)"', text)
    return found.group(1) if found else None


def option_words(listing):
    """{every spelling of an option: its entry} of a listing: long names, aliases and short forms."""
    table = {}
    for entry in listing.get("options", []):
        for name in (entry["name"], *entry.get("aliases", []), *entry.get("short", [])):
            table[name] = entry
    return table


def pending_option(items, table):
    """The option among ITEMS (the strings of options so far) that still waits for its value, or None."""
    waiting = None
    for item in items:
        if waiting is not None:
            waiting = None
            continue
        if not isinstance(item, str) or not item.startswith("-") or "=" in item:
            continue
        entry = table.get(item)
        if entry is not None and entry.get("kind") != "flag" and not entry.get("optional_value"):
            waiting = entry["name"]
    return waiting


def context_at(text, offset, listing):
    """The Context of the cursor at OFFSET of TEXT, by the LISTING of projectfile.listing()."""
    offset = max(0, min(offset, len(text)))
    frames, string_start = scan(text, offset)
    result = Context(start=offset, end=offset, agent=agent_of(text))
    if string_start is not None:
        result.in_string = True
        result.prefix = unescaped(text[string_start + 1:offset])
        result.start = string_start
        end = literal_end(text, string_start)
        result.end = end if end is not None and end >= offset else offset
        closed = end if end is not None and end >= offset else None
        result.literal = unescaped(text[string_start + 1:(closed - 1) if closed else offset])
    if not frames:
        return result
    top = frames[-1]
    # (a string whose scan is not finished is not yet one of the frame's items)
    if top.kind == "object" and len(frames) == 1:
        result.keys_present = set(top.keys)
        if top.expect_key or (not result.in_string and top.done):
            result.kind = "key"
            result.key = None
            if not result.in_string and top.done and not top.expect_key:
                result.lead = ",\n  "
        elif top.last_key in VALUE_KEYS:
            result.kind, result.key = "key-value", top.last_key
        return result
    if top.kind == "array" and len(frames) == 2 and top.key in OPTION_LISTS:
        table = option_words(listing)
        result.options_present = [item for item in top.items if isinstance(item, str)]
        waiting = pending_option(top.items, table)
        if not result.in_string and top.done:
            result.lead = SEPARATE
        if waiting is not None:
            result.kind, result.option = "value", waiting
        else:
            result.kind = "option"
        return result
    if top.kind == "array" and len(frames) == 2 and top.key in VALUE_KEYS:
        result.kind, result.key = "key-value", top.key
        if not result.in_string and top.done:
            result.lead = SEPARATE
    return result


def quoted(value):
    return json.dumps(value, ensure_ascii=False)


@dataclass
class Item:
    """One choice: LABEL (what the list shows), HELP (a line), INSERT (the text that replaces the string), SELECT (start,
    end) inside INSERT to select afterwards (the example, to be typed over), ENTRY (the listing's entry) and KIND."""
    label: str
    help: str
    insert: str
    select: tuple | None = None
    entry: dict | None = None
    kind: str = "option"
    example: str = ""
    name: str = ""


def matches(prefix, names):
    """Whether any of NAMES starts with PREFIX (case-insensitive; the dashes of an option are optional in a prefix that
    has none: `al` finds --allow-host)."""
    want = prefix.strip().lower()
    for name in names:
        low = name.lower()
        if low.startswith(want) or (not want.startswith("-") and low.lstrip("-").startswith(want)):
            return True
    return False


def option_item(entry, lead=""):
    tokens = entry["tokens"]
    insert = lead + ", ".join(quoted(token) for token in tokens)
    select = None
    if len(tokens) == 2 and tokens[1]:
        start = len(lead) + len(quoted(tokens[0])) + 2 + 1
        select = (start, start + len(quoted(tokens[1])) - 2)
    shorts = " ".join(entry.get("short", []))
    label = entry["name"] + (f" {entry['value']}" if entry.get("value") else "") + (f"  ({shorts})" if shorts else "")
    return Item(label, entry.get("help", ""), insert, select, entry, "option", entry.get("example", ""), entry["name"])


def key_item(entry, lead=""):
    insert = f'{lead}"{entry["name"]}": {entry["example"]}'
    start = len(lead) + len(entry["name"]) + 4
    return Item(entry["name"], entry.get("help", ""), insert, (start, len(insert)), entry, "key", entry["example"],
                entry["name"])


def items_for(context, listing, names=None):
    """[Item] to offer at CONTEXT, from the LISTING; NAMES: {option: [names this machine has]} of what was read."""
    names = names or {}
    found = []
    prefix = context.prefix if context.in_string else ""
    if context.kind == "key":
        for entry in listing.get("keys", []):
            if entry["name"] in context.keys_present or not matches(prefix, [entry["name"]]):
                continue
            found.append(key_item(entry, context.lead))
    elif context.kind == "option":
        table = option_words(listing)
        present = {table[item]["name"] for item in context.options_present if item in table}
        for entry in listing.get("options", []):
            if entry["name"] in present and not entry.get("repeatable"):
                continue
            only = entry.get("agents")
            if only and context.agent and only != context.agent:
                continue  # (--hermes-enable is no help in a file made for Codex)
            if matches(prefix, [entry["name"], *entry.get("aliases", [])]):
                found.append(option_item(entry, context.lead))
        found.sort(key=lambda item: item.name)
    elif context.kind == "value":
        entry = option_words(listing).get(context.option)
        if entry is not None:
            seen = []
            for value in [*(entry.get("choices") or []), *names.get(entry["name"], []), entry.get("example") or ""]:
                if value and value not in seen and value.lower().startswith(prefix.lower()):
                    seen.append(value)
            for value in seen:
                text = quoted(value)
                example = value == entry.get("example") and value not in (entry.get("choices") or [])
                found.append(Item(value, (f"{entry['name']}: " + entry.get("help", "")) if not example else
                                  "(an example)", context.lead + text, (len(context.lead) + 1, len(context.lead) + len(text) - 1)
                                  if example else None, entry, "value", entry.get("example", ""), value))
    elif context.kind == "key-value":
        for value in listing.get(VALUE_KEYS.get(context.key, ""), []):
            if value.lower().startswith(prefix.lower()):
                found.append(Item(value, "", context.lead + quoted(value), None, None, "value", "", value))
    return found


def help_at(text, offset, listing):
    """The entry the cursor is on, for the help pane: {"title", "text", "example", "group", "kind"} or None. On an option's
    string: the option; on its value: the option it belongs to; on a key: the key."""
    for where in (offset, offset - 1):
        if where < 0:
            continue
        context = context_at(text, where, listing)
        if not context.in_string or context.literal is None:
            continue
        word = context.literal
        if context.kind in ("option", "value"):
            table = option_words(listing)
            name = word.split("=", 1)[0] if context.kind == "option" else context.option
            entry = table.get(name)
            if entry is not None:
                return {"kind": "option", "title": entry["name"] + (f" {entry['value']}" if entry.get("value") else ""),
                        "text": entry.get("help", ""), "example": ", ".join(quoted(t) for t in entry["tokens"]),
                        "group": entry.get("group", ""), "choices": entry.get("choices", []),
                        "short": entry.get("short", []), "aliases": entry.get("aliases", []),
                        "repeatable": bool(entry.get("repeatable")), "value": entry.get("value")}
        elif context.kind == "key":
            entry = next((key for key in listing.get("keys", []) if key["name"] == word), None)
        elif context.kind == "key-value":
            entry = next((key for key in listing.get("keys", []) if key["name"] == context.key), None)
        else:
            entry = None
        if entry is not None and "example" in entry and context.kind in ("key", "key-value"):
            return {"kind": "key", "title": entry["name"], "text": entry.get("help", ""),
                    "example": f'"{entry["name"]}": {entry["example"]}', "group": "", "choices": [], "short": [],
                    "aliases": [], "repeatable": False, "value": None}
    return None
