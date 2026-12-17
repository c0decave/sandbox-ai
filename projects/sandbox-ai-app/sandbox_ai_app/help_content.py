"""The Help area's sections: every page and feature of the app and the platform's concepts, in English and German.
No Qt. help_view.py shows them; tests check that every section has both languages.

Every section is shown in one pattern (help_pages.py has its first view): one sentence of what it is for, a
screenshot of its page with numbered callouts at the real controls, "How do I…" in short steps, then the details
below - the body here - folded away (a line "## Heading" starts a fold of its own), the commands, related sections."""
from __future__ import annotations

import importlib
from dataclasses import replace

from .help_section import Section, section  # noqa: F401 - help_content.Section and .section, as they were
from .tours import Text  # noqa: F401

# The sections are data modules (help_sections_NN_*.py, each a tuple SECTIONS), merged here in this order: the order of
# the Help. An id may be in one part only (merge() refuses a second one; a tuple of calls would keep both silently).
HELP_SECTION_PARTS = ("help_sections_01_pages", "help_sections_02_more_pages", "help_sections_03_concepts",
                      "help_sections_04_agents_features")


def merge(parts):
    """One tuple of the sections of PARTS ([(name, tuple)]); ValueError naming the id and both parts for an id in two."""
    merged, owner = [], {}
    for name, found in parts:
        for item in found:
            if item.id in owner:
                raise ValueError(f"the section {item.id!r} is in {owner[item.id]} and in {name}: write it once")
            owner[item.id] = name
            merged.append(item)
    return tuple(merged)


SECTIONS = merge([(name, importlib.import_module(f"{__package__}.{name}").SECTIONS) for name in HELP_SECTION_PARTS])


def folds(body):
    """BODY (a section's body in one language) as [(heading or "", text)]: a line "## Heading" starts a fold."""
    found, heading, lines = [], "", []
    for line in body.split("\n"):
        if line.startswith("## "):
            if "\n".join(lines).strip():
                found.append((heading, "\n".join(lines).strip()))
            heading, lines = line[3:].strip(), []
        else:
            lines.append(line)
    if "\n".join(lines).strip() or not found:
        found.append((heading, "\n".join(lines).strip()))
    return found


def _with_view(found):
    from .help_pages import VIEWS
    view = VIEWS.get(found.id)
    if view is None:
        return found
    return replace(found, summary=view.summary, shot=view.shot, callouts=view.callouts, tasks=view.tasks)


SECTIONS = tuple(_with_view(s) for s in SECTIONS)
BY_ID = {s.id: s for s in SECTIONS}
