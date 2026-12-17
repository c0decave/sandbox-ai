"""Runs a part of a split module in the module's own namespace.

A module of the app that was too long for one file (board_view.py, widgets.py, ...) is a head and parts
(NAME_NN_topic.py) beside it. Each part runs in THE MODULE'S namespace, in order, as if its text stood in the head:
every name is still module.NAME, and a test's monkeypatch.setattr(module, "NAME", ...) reaches the code that moved (a
module of its own would read its own globals). The parts are no modules: nothing imports them, and the walks over the
package's modules skip them (tests/backend_source.py: skipped_in_walks). Their bytecode is cached like an import's."""
from __future__ import annotations

from importlib.machinery import SourceFileLoader
from pathlib import Path


def run_part(namespace, file):
    """Run the part FILE (beside the module of NAMESPACE) in NAMESPACE."""
    path = str(Path(namespace["__file__"]).resolve().with_name(file))
    exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), namespace)
