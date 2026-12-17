#!/usr/bin/env python3
"""sandbox-ai bridge: let one running session reach another, in a controlled way.

  sandbox-ai bridge add A B --allow CAP[,CAP...] [--both] [--until T] [--ask each|first|never]
                       [--observer-actions alert,hint,net-cut,pause] [--limit KEY=VALUE ...] [--json] [--dry-run]
  sandbox-ai bridge list [--all] [--hosts] [--json]  the bridges (--all: ended ones too; --hosts: your hosts' too)
  sandbox-ai bridge show [HOST:]ID [--json]     one bridge: its grant, state, counters, newest calls and alerts
  sandbox-ai bridge revoke [HOST:]ID|--all      end it now: both sides lose it at once
  sandbox-ai bridge resume [HOST:]ID            lift a suspension (a kill switch, a canary alarm) once its cause
                                                is gone

A or B may be a session on another host of yours: HOST:NAME, HOST one of `sandbox-ai hosts` (never an SSH address).
That host runs its half of the bridge (`sandbox-ai bridge-stub`, started over SSH; sandbox-ai 0.1.97 or later there):
its side's files, approvals, limits, taint and logs are kept and checked there. Both may be: two sessions of one
host (HOST:A HOST:B) are bridged there (`bridge add A B` on HOST, over SSH: the bridge is that host's, HOST:ID);
sessions of two other hosts (HOST1:A HOST2:B) each get their half on their own host, and this machine passes the
frames between the two halves (sandbox-ai 0.1.98 or later on both). When this machine sleeps or a leg is lost, it
re-establishes the bridge with the same grant once both sessions still run (0.1.99 or later on both; else it ends).

Capabilities (what A may do to B; --both: B the same to A):
  message           send a note to B's agent (B reads it with its bridge's inbox tool)
  ask               ask B's agent a question and wait for its answer (timeout and size limits)
  files:ro:PATH     read files below PATH of B's workspace (PATH relative to it, or as B's agent sees it:
                    /work/PATH; . or /work for all of it)
  files:rw:PATH     write there as well: EVERY write is asked to you, with the diff shown
  watch             observe B: its activity, a summary of its LLM traffic, the changes in its workspace, a snapshot
                    of its terminal (made inside its sandbox); A can raise alerts to you. --observer-actions
                    switches on what A may do besides: hint (a note into B's inbox), net-cut (B's kill switch: only
                    its model API stays reachable), pause (B frozen; only you resume it). Default: alert only.

Each side gets an MCP server bridge-PEER, attached to its running sandbox at once (as `sandbox-ai mcp attach --live`
attaches one): every call goes through the run's relay, is logged there, can be held by rules and asked about, and
content of the peer taints the run that reads it. Only you create, widen or end a bridge; an agent cannot, and a
bridge reaches only its two sessions (never a third through it). A bridge lasts until either session ends (it is not
restored on resume), --until, or revoke; a kill switch or a canary alarm of either side suspends it until you lift
it (bridge resume) or revoke it.

--until: 30m, 2h, 1d, HH:MM (today, or tomorrow once passed) or an ISO time. --ask: what is asked about the calls
that move content across: each (every call), first (the first call of each tool; default), never. Writes are asked
every time whatever --ask says. --limit: rate=N (calls per minute and side, default 60), size=BYTES (one message,
question or answer; 16k), ask-timeout=SECONDS (300), daily=BYTES (volume per day; 64m).
--dry-run: every check and warning of the add, nothing made (the app shows the warnings before it asks you).

See docs/BRIDGE_DESIGN.md. Standard library only.
"""
import argparse
import base64
import collections
import contextlib
import datetime
import difflib
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import stat
import subprocess
import sys
import threading
import time


BRIDGE_PARTS = (
    "bridge_01_state_grant_commands_files.py",
    "bridge_02_broker_command.py",
)


class BridgeParts:
    """This file's code is in parts (BRIDGE_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in BRIDGE_PARTS:
            cls.run_part(file)


BridgeParts.run_all()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
