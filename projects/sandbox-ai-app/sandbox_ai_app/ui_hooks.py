"""Names of ui.py that the code split out of it looks up when it runs (not when it is imported).

The windows' code was one module, ui.py, and the tests (and a user's debugging) replace a name of it for a while:
monkeypatch.setattr(ui, "background", fake), ui.AUTO_CLOSE_MS, ui.NetworkDialog. Code that moved into ui_*.py reads the
globals of its new module, which such a patch never reaches. So the names a patch is known to replace are not
imported into the new modules: they are looked up in ui at each call (the functions below), or with late(NAME).
ui.py keeps the real objects, and nothing here is ever the place of a patch.
"""
from __future__ import annotations

import importlib


def late(name):
    """NAME as ui.py has it now: its own object, or what a patch put in its place."""
    return getattr(importlib.import_module(".ui", __package__), name)


def _hook(name):
    def call(*args, **kwargs):
        return late(name)(*args, **kwargs)

    call.__name__ = call.__qualname__ = name
    call.__doc__ = f"ui.{name}, looked up when it is called (see the module's text)."
    return call


background = _hook("background")
ask_first = _hook("ask_first")
inform = _hook("inform")
warn = _hook("warn")
short_notice = _hook("short_notice")
confirm = _hook("confirm")
fill = _hook("fill")
report = _hook("report")
