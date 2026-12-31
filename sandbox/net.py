#!/usr/bin/env python3
"""sandbox-ai net: change what a running sandbox may reach, without restarting it.

  sandbox-ai net list                                  running sandboxes
  sandbox-ai net show [RUN]                            what it may reach and why (its start, the run)
  sandbox-ai net allow [RUN] [--allow-host HOST] [--allow-domain DOMAIN] [--allow-tcp IP:PORT]
                       [--allow-net IP_OR_CIDR]            every port of it (--allow: its older name)
                       [--allow-SET]                       a host set: --allow-github, --allow-pypi ...
                                                           (--allow-domain D: --allow-host D --allow-host '*.D')
                       [--dns] [--nameserver IP]           real DNS lookups (as --dns at the start)
                       [--git-token-secret URL=REF]        a Git login (or --git-token-env, --git-token-file)
                       [--git-token-in-sandbox]            that login where the run's proxy cannot log in
                       [--allow-host-port PORT]            the host's 127.0.0.1:PORT, through a relay
                       [--api-key HOST=NAME[=SECRET]]      an API key the proxy puts in (runs from 0.1.92)
                       [--public-only]                     with --allow-host alone: only each name's public
                                                           addresses (--keep: remembered as an approval)
  sandbox-ai net revoke [RUN] (the same options)       take back what `allow` gave
  sandbox-ai net untaint [RUN]                         take back the run's taint (untrusted content entered it)
  sandbox-ai net resume-writes [RUN]                   lift the pause of its writes and pushes (the privacy
                                                       check refused 3 in 5 minutes)
  sandbox-ai net peek [RUN] [--part agent|artex on|off]
                                                       whose HTTPS and HTTP the proxy reads the name of before it
                                                       asks (default: the agent's, not ARTEX's: its scans see 443/80)
  sandbox-ai net cut [RUN] MODE [--only] | --all-runs MODE
                                                       the kill switch: MODE remote (only the local network and the
                                                       host's ports stay), local (only the internet stays), api (only
                                                       the model API stays), all (nothing); off lifts it. Also cuts
                                                       the run's MCP servers, helpers and team (not with --only)

RUN is the name a sandbox shows to its agent as $SANDBOX_AI_RUN, or the name of its start as `sandbox-ai list`
(ps) shows it, also after a rename; it may be left out
when only one sandbox runs, or only one for the current directory (not for `stop`). Changes last until
the sandbox ends; to keep them, add the same options to its start command or its .sandbox-ai.json. Only
you can make them: the agent cannot reach the control socket. Connections that are already open stay
open, except those a cut forbids: the kill switch closes them, and it never opens anything the run may not reach
otherwise. A sandbox is ended with `sandbox-ai stop NAME` (any start: a run, a session, an MCP server);
`sandbox-ai net stop RUN [--wait SECONDS]` is its older form for a run, kept for scripts and the app.

Standard library only.
"""
import argparse
import contextlib
import fcntl
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import shlex
import signal
import re
import stat
import subprocess
import sys
import threading
import time
import urllib.parse


NET_PARTS = (
    "net_01_runs_cut_orphans_resolve.py",
    "net_02_ask_git_logins_api_keys_hosts_show.py",
    "net_03_relay_parser_keep_main.py",
)


class NetParts:
    """This file's code is in parts (NET_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in NET_PARTS:
            cls.run_part(file)


NetParts.run_all()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
