"""A sandbox that keeps working at its limits (user 2026-12-30): memory, swap or CPU at 80 % or more of its limit for
most of the last 10 minutes, 95 % critical - what `sandbox-ai list --json` says of a running start ("load", from the
system monitor's collector on the start's own host: load_watch.py). The Sessions page's row and a terminal tab say
it; Raise limit… opens the Limits dialog with the suggested value filled in - the human chooses, nothing is raised
by itself. Plain data in, plain text out: no widgets here."""
from __future__ import annotations

import re

from . import l10n
from .files import printable
from .i18n import N_, tr

GIB = 1 << 30
RESOURCES = ("memory", "swap", "cpu")
WORDS = {"memory": N_("memory"), "swap": N_("swap"), "cpu": N_("CPU")}
OPTIONS = {"--memory": "memory", "--swap": "swap", "--cpus": "cpus"}  # (the Limits dialog's keys)
VALUE = re.compile(r"none|[0-9]+(\.[0-9]+)?[kmgtKMGT]?")


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def load_of(record):
    """The load entries of a start's RECORD (list --json "load"), each {"resource", "level", "percent", "limit",
    "argv"} checked as data; [] for none (an older sandbox-ai's record has none)."""
    found = []
    load = record.get("load") if isinstance(record, dict) else None
    for entry in load if isinstance(load, list) else []:
        if not isinstance(entry, dict) or entry.get("resource") not in RESOURCES:
            continue
        percent, limit = number(entry.get("percent")), number(entry.get("limit"))
        if percent is None or limit is None:
            continue
        argv = entry.get("argv")
        found.append({"resource": entry["resource"], "level": "critical" if entry.get("level") == "critical"
                      else "warning", "percent": percent, "limit": limit,
                      # (a kept start's ends in --keep: its later starts too, 0.2.92)
                      "argv": [str(word) for word in argv] if isinstance(argv, list) and (
                          len(argv) == 4 or len(argv) == 5 and argv[4] == "--keep")
                      and all(isinstance(word, str) for word in argv) else None})
    return found


def word(resource):
    return tr(WORDS.get(resource, "?"))


def state_words(load):
    """"memory 97 %, CPU 86 %": what the row's state says after "at limit"."""
    return ", ".join(f"{word(entry['resource'])} {entry['percent']:.0f} %" for entry in load)


def level(load):
    """The row's colour: "bad" at 95 % (critical), "warn" at 80 %, None for no load."""
    if not load:
        return None
    return "bad" if any(entry["level"] == "critical" for entry in load) else "warn"


def limit_text(resource, limit):
    if resource == "cpu":
        return tr("{count} CPUs", count=l10n.general(limit))
    return f"{l10n.decimal(limit / GIB, 1)} GiB"


def suggested(load):
    """{"memory": "12g", "swap": "3g", "cpus": "4"}: the values the warnings suggest (their limits command), for the
    Limits dialog's fields - the human may change each before anything is sent."""
    found = {}
    for entry in load:
        argv = entry.get("argv") or []
        if len(argv) in (4, 5) and argv[0] == "limits" and argv[2] in OPTIONS and VALUE.fullmatch(argv[3]):
            found[OPTIONS[argv[2]]] = argv[3]
    return found


def lines(load, name):
    """One line per resource at its limit: "web works at 97 % of its memory limit (8.0 GiB)"."""
    return [tr("{name} works at {percent} % of its {resource} limit ({limit})", name=printable(name),
               percent=f"{entry['percent']:.0f}", resource=word(entry["resource"]),
               limit=limit_text(entry["resource"], entry["limit"])) for entry in load]


def tip(load, name):
    """The tooltip lines of a start at its limits: each resource, then Raise limit… (its right click)."""
    if not load:
        return ""
    return "\n".join([*lines(load, name), tr("Raise limit…") + ": " +
                      tr("A higher limit for the rest of its run (sandbox-ai limits): you choose the value")])
