"""A section of the Help (help_content.py) and section(), which the parts help_sections_NN_*.py build theirs with. No Qt."""
from __future__ import annotations

from dataclasses import dataclass

from .tours import Text


@dataclass(frozen=True)
class Section:
    id: str
    group: str        # "app" (pages and features of the app) or "concepts" (sandbox-ai itself)
    title: Text
    body: Text        # paragraphs separated by a blank line ("\n\n"); a line starting "- " is a bullet; `x` is code
    cli: tuple = ()   # related commands/options, shown as they are (same in both languages)
    see: tuple = ()   # ids of related sections
    tours: tuple = ()  # tours to start from here (ids listed below)
    # the first view (help_pages.VIEWS): one sentence, the page whose screenshot is shown and the controls numbered
    # on it (attributes of that page as the tours name them: tours.control), the "How do I…" tasks
    summary: Text = None
    shot: str = ""
    callouts: tuple = ()
    tasks: tuple = ()


def section(id, group, title, body, cli=(), see=(), tours=()):  # noqa: A002 - the field's name
    return Section(id, group, Text(*title), Text(*body), tuple(cli), tuple(see), tuple(tours))
