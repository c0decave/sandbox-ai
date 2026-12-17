"""The board: one sandbox as a graph of nodes and edges. No Qt.

A node stands for a part of the sandbox - the agent, a workspace, a mount, the network, the connection
proxy, approvals and rulesets, Git, an MCP server, an LLM server, a VPN, devices, limits, the display, the
session, logs, kits, HOME and login, the engine - and owns launcher options. The board turns into launcher options (and a project file) and back,
so it means exactly what the command line means: nothing is lost on the way (options no node owns, and
tokens the parser does not know, are kept in Board.extra), and the launcher itself has the last word
(launcher_argv() is checked with a dry run, which the window runs in the background).

Edges show the flow: a workspace or mount gives the agent its files, the agent's connections pass the proxy
on their way to the network, the agent talks to its MCP servers and its LLM server, and the settings nodes
configure the agent. Workspaces, mounts and MCP servers count only while they are connected to the agent.

A board made from a preset may hold placeholders, values written <KIND:NAME> (a VPN profile, an LLM server,
an MCP server, a folder ...): problems() lists each as an error until fill() replaces it.

The board also explains itself: problems() lists what the launcher or the administrator's policy would
refuse (and what makes no sense), badges() what weakens the sandbox, with a score from 0 to 100.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import errno
import ipaddress
import itertools
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shlex
import stat
import weakref

from . import applog
from . import backend
from . import bridges as BR
from . import llm_params as LP
from . import remote_source
from .files import printable, printable_text
from .i18n import N_, tr

from .part_loader import run_part


# -- the rest of this module is in parts (BOARD_PARTS, beside it) --
# board.py was one file of 3863 lines; since 0.2.83 its code is in board_NN_*.py. Each part runs in
# THIS module's namespace, in order, as if its text stood here: every name is still board.NAME, and a test's
# monkeypatch.setattr(board, "NAME", ...) reaches the code that moved (a module of its own would read its own globals).

BOARD_PARTS = (
    "board_01_model.py",
    "board_02_arguments.py",
    "board_03_problems.py",
    "board_04_capabilities.py",
)

for _part in BOARD_PARTS:
    run_part(globals(), _part)
