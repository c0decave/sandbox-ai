#!/usr/bin/env python3
"""sandbox-ai activity: what the agents did in a sandbox, as one timeline.

  sandbox-ai activity [RUN]                 a run's activity (running or ended)
  sandbox-ai activity --session NAME        a named session's activity
  sandbox-ai activity --project PATH        every run of a project (its default log directory)
  sandbox-ai activity --log-dir DIR         every run that logged into DIR
  sandbox-ai activity --home DIR            read the agents' transcripts in a sandbox HOME directly
  sandbox-ai activity --runs                the runs a log directory holds

  --follow (-f) shows new events as they come, --since TIME and --kind KIND narrow the timeline, -v adds
  each event's details, --json prints JSON lines.

While a sandbox runs, its launcher collects the timeline into activity.jsonl in the run's log directory: the
agents' own transcripts in the sandbox HOME (Claude Code, Codex, OpenCode) and sandbox-ai's own logs (file
changes, refused and allowed connections, approvals, the session's start, pause, resume and end). It reads
them once more when the agent has ended, before a throwaway HOME is deleted.

Everything in a sandbox HOME is written by the agent: it is read without following a symbolic link, in
bounded amounts, and parsed as untrusted data. Tokens, keys and passwords in commands and arguments are
redacted (the patterns of the connection log, and the values of --env and --secret-env); environment
values are never copied. Standard library only.
"""
import argparse
import contextlib
from collections import deque
import hashlib
import importlib.util
import json
import math
import mmap
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import sys
import tempfile
import threading
import time


ACTIVITY_PARTS = (
    "activity_01_records_parsers_sources.py",
    "activity_02_collector_reading_cli.py",
)


class ActivityParts:
    """This file's code is in parts (ACTIVITY_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in ACTIVITY_PARTS:
            cls.run_part(file)


ActivityParts.run_all()


if __name__ == "__main__":
    sys.exit(main())
