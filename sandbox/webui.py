#!/usr/bin/env python3
"""sandbox-ai web: the web interface, beside the desktop app. One service manages this machine and every host of
`sandbox-ai hosts` over SSH: starts and sessions with their terminals, approvals, the doctor, logs, LLM servers and
the defaults of each host.

  sandbox-ai web user add NAME          a login: a password (12 characters or more) and a TOTP app
  sandbox-ai web user list | remove NAME | reset NAME
  sandbox-ai web serve [--listen ADDRESS:PORT] [--hostname NAME]... [--cert FILE --key FILE]
  sandbox-ai web cert [--renew]         the service's certificate and its SHA-256 fingerprint

Only HTTPS: at the first start the service makes a certificate of its own (openssl), whose fingerprint it prints;
your browser asks once whether to trust it. It listens on 127.0.0.1:8443 unless --listen says otherwise (to reach
it from elsewhere: --listen 0.0.0.0:8443, or an SSH tunnel, or a reverse proxy of yours).

Every login needs the password and a current TOTP code (a code is accepted once). Failed logins slow down per
address, per address and user, and per user (that one never keeps the right password and code out). A session lives
30 minutes without use (the page's background polls are none; typing in a terminal is use) and 12 hours at most, in
memory only; its cookie is HttpOnly, Secure, SameSite=Strict. Every change needs the session's CSRF token and a same-origin request; the Host
header must be one of the service's names. Every action is written to the audit log
(~/.local/state/sandbox-ai/web/audit.jsonl). The browser gets JSON from a fixed set of actions, each run as
`sandbox-ai ARGS` with its arguments quoted one by one (locally, or over SSH: hosts.py); nothing it sends becomes
a shell command. No sandbox can reach the service: the launcher refuses --allow-host-port for its port.

What ends, removes or weakens something needs {"confirm": true} in the request, by one table (NEEDS_CONFIRM, served
as GET /api/policy: the page asks for exactly these); a default or a limit counts as weakened by any step down from
what its host has now (defaults show, limits --show). Each answer says how long the session lives without use
(X-Session-Idle-Left): the page warns two minutes before. The questions and the starts of every host are asked at
once with at most one request in flight per host (GET /api/approvals, GET /api/starts). A secret's value goes once,
on standard input, to `secrets set` there: never on a command line, in a response or in the audit log.

Standard library only (openssl for the certificate).
"""
import argparse
import base64
import concurrent.futures
import contextlib
import errno
import functools
import fcntl
import getpass
import hashlib
import hmac
import http.server
import importlib.util
import io
import ipaddress
import json
import os
from pathlib import Path
import pty
import re
import secrets
import select
import shlex
import signal
import socket
import ssl
import stat
import struct
import subprocess
import sys
import termios
import threading
import time
import urllib.parse

HERE = Path(__file__).resolve().parent


WEBUI_PARTS = (
    "webui_01_users_pages_checks.py",
    "webui_02_api_changes_secrets_llm.py",
    "webui_03_api_settings_presets_images.py",
    "webui_04_api_starts_agents.py",
    "webui_05_server_handler_cli.py",
)


class WebuiParts:
    """This file's code is in parts (WEBUI_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in WEBUI_PARTS:
            cls.run_part(file)


WebuiParts.run_all()


if __name__ == "__main__":
    sys.exit(main())
