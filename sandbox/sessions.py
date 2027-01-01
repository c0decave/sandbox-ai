#!/usr/bin/env python3
"""Detachable sandbox sessions: start, attach, pause, resume, stop.

Every interactive start is one (named automatically, or with --name/--session). A session runs the normal
launcher as a background supervisor. Inside the sandbox the guard starts a detached tmux session (windows
"agent" and "shell"), so terminals can attach and detach while the agent keeps working; closing the terminal
detaches.
State lives in $XDG_STATE_HOME/sandbox-ai/sessions/ID (ID: the session's first name; after a rename,
session.json's "name" is its name):

  session.json     agent, launcher options, name, supervisor PID, pod name
  home/            persistent sandbox HOME (--state-dir), when the session keeps it ("keep")
  tmux/            tmux socket directory, bound at /sandbox/tmux
  supervisor.log   launcher output
  paused           present while the session is frozen
  exit.json        run, exit status and end of its last run (written by the launcher)

A session that does not keep its HOME is removed once it has ended; its history stays (starts.py).
"""
import argparse
import contextlib
import errno
import fcntl
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
from types import SimpleNamespace
import threading


SESSIONS_PARTS = (
    "sessions_01_records_launch_reap.py",
    "sessions_02_start_attach_resume_swap.py",
    "sessions_03_stop_delete_list_transfer_cli.py",
)


class SessionsParts:
    """This file's code is in parts (SESSIONS_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in SESSIONS_PARTS:
            cls.run_part(file)


SessionsParts.run_all()


if __name__ == "__main__":
    try:
        sys.exit(cli(sys.argv[1:]))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        line = f"sandbox-ai session: {exc}"
        if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EDQUOT):
            try:  # (a full disk: what could not be written, which file system, the fix - not "[Errno 28] ...")
                line = f"sandbox-ai session: {launcher().full_text(exc) or exc}"
            except Exception:  # noqa: BLE001 - the words only: Python's own then
                pass
        try:  # (the reason of a start that failed red and bold on a terminal: textout)
            spec = importlib.util.spec_from_file_location("sandbox_ai_textout_session", HERE / "textout.py")
            textout = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(textout)
            line = textout.message(line, stream=sys.stderr, error=True)
        except (OSError, ImportError, AttributeError, ValueError):
            pass
        print(line, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt as exc:
        # A transfer ended by SIGTERM or SIGHUP (the app's Cancel, a closed terminal; transfer_guard.Interrupted) has
        # cleaned up: its pause is undone, its partial files and its connection are gone.
        ended = type(exc).__name__ == "Interrupted"
        print(f"sandbox-ai session: {exc if ended and str(exc) else 'interrupted'}: what it made is removed, the "
              "session is thawed", file=sys.stderr)
        sys.exit(143 if ended else 130)
