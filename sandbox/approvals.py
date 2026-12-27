#!/usr/bin/env python3
"""sandbox-ai approvals: answer what running sandboxes ask.

  sandbox-ai approvals [list] [--state open|timeout|allowed|refused|all] [--json] [--no-ended]
                                                 the questions of every running sandbox (default: the open ones);
                                                 answered ones also of runs that ended (30 days), marked ended
  sandbox-ai approvals show ID                   one question in full: a tool call's arguments as it will send them
  sandbox-ai approvals allow ID [--scope once|run|always] [--no-open]   (any question: open, timed out, answered)
  sandbox-ai approvals allow ID --name [--scope once|run|always]    a connection's NAME: every address that proves it
  sandbox-ai approvals allow ID --domain [DOMAIN] [--scope run|always] [--yes]
                                                 its DOMAIN and every name below it (as net allow --allow-domain)
  sandbox-ai approvals allow ID --mirrors          a question about a package mirror in a run with a workbench
                                                 (--service bench): every mirror (Debian, PyPI, npm, crates.io) for
                                                 the run, in one step
  sandbox-ai approvals deny ID [--scope run|once]
  sandbox-ai approvals allow|deny --all [--run RUN] [--only ID,...] [--scope once|run|always] [--json]
                                                 every open question of RUN (else of every sandbox), each answered as
                                                 allow|deny ID answers it (a canary's alarm, a page to open and a known
                                                 malicious package are left to you on an allow); counted
  sandbox-ai approvals allow|deny ID --all-of-kind   this answer for every question of its kind in this run (the open
                                                 ones, and the rest of the run: young-packages, new-packages, pushes)
  sandbox-ai approvals allow ID --all-of-kind --host [--keep]   a push's (or write's) host only: pushes@HOST; --keep also
                                                 writes --decide pushes@HOST=allow into the run's project file
  sandbox-ai approvals kinds [RUN] [CATEGORY=ask|allow|deny ...] [--keep] [--json]   the run's decisions per kind
                                                 (pushes@HOST=...: one host), or set them; --keep: into the project file
  sandbox-ai approvals profile [RUN] [NAME] [--scope P] [--rate N] [--window F,U] [--off] [--dry-run] [--keep] [--json]
                                                 the run's pentest profile: apply NAME (a named set of decisions with a
                                                 scope, a rate limit per target host and an engagement window; the diff
                                                 says what changes), change its scope/rate/window, take it off, or show it
  sandbox-ai approvals profiles list|show|save|delete|export|import ...   the built-in profiles and your own
  sandbox-ai approvals history [RUN]             questions and their answers
  sandbox-ai approvals remembered [--json]        what was allowed "always", per project
  sandbox-ai approvals forget PROJECT ENTRY       forget one of them (a host name, IP:PORT, privacy:RULE@HOST,
                                                 domain:DOMAIN: out of the project file ...)
  sandbox-ai approvals blocked [RUN] [--json]     what a running sandbox refused, newest first: why, and what to do
  sandbox-ai approvals decided [RUN] [--json]     the decisions a running sandbox remembers for the run
  sandbox-ai approvals ask-again ID               forget what the run decided about question ID: asked again

A sandbox asks (with --ask, the default) when its agent connects to a destination the options do not
allow, looks up a name they do not pin, pushes commits the privacy check has warnings about, or sends a
request an "ask" rule holds - or downloads a package the package guard holds (sandbox-ai packages: a version
younger than the minimum age, a brand-new name; a known malicious version, which an answer allows for that one
download at most); an MCP server asks about tool calls its rules hold; a device rule asks before a
device is attached (`sandbox-ai devices add`, --device, a replug). The request waits up to 60 seconds for the
answer (--ask-timeout SECONDS; a canary's 5 minutes; a request to open a URL in your browser waits until it is
answered or the run ends). Scopes: once (this connection), run (until the
sandbox ends), always (also every later start of this project; kept in
~/.config/sandbox-ai/approved.json). A name allowed after a lookup is reached by the agent's next try
(for lookups once means run: the name stays pinned); only its public addresses are opened. A deny counts
for the rest of the run (--scope once: the agent may ask again). A question nobody answers in time is no decision:
that try fails ("not answered yet - the human may still allow it; retry later"), and the question stays open, listed
as timed out (list --state timeout): answered later, its answer counts at once for the request's next try (a name is
pinned for the run), and the next try waits for the same question again - nothing is refused at once for being
unanswered. On a question answered already, allow ID (--scope run by default) and deny ID change what the run
decided, for the rest of it, and ask-again ID forgets it; allow ID --scope always on a privacy warning
remembers that rule's id to that host for the project (privacy:RULE@HOST: its later starts pass that warning to that
host without a question; never the whole rule set, never another host); on another request or
MCP tool call it writes an exception rule into the ruleset that held it (yours in place; a preset's or someone else's
as a copy of your own), on a connection it keeps the address in the project (net allow --keep), on a lookup the name as an answer to the open question does (approved.json; only public addresses, then and at later starts). The name in a connection question is the
one the agent sends: what is allowed is the address, and "always" keeps the name only when the sandbox
proved it (its own pin, or the real server's certificate on the approved connection); the question says
which it will be. Where the name can be proven, the question offers the NAME too (--name): allowed for the run it is
released as --allow-host NAME is (pinned, its addresses opened), and every other address of it passes without a
question once it proves to be NAME (address_by_name: its certificate, or the host's resolver where the proxy does not
open the connection); always also keeps the name for the project. A wildcard is never offered as an answer: --domain
[DOMAIN] (the human's own choice, the app's right-click menu Release more) releases the claimed name's domain and every
name below it as `net allow RUN --allow-domain DOMAIN` does (always: --keep, the project file), and --name on a name
the agent only claims releases it for the run or always as `net allow --allow-host NAME --public-only` does; the
waiting connection goes on where the release covers it (a name only where the connection proves it). A question
about a name asked about before in the run says so and counts per address ("NAME again, at another address: ...",
"NAME again at this address: ...").

One question, one prompt: while the desktop app or the web interface (`sandbox-ai web`, with a page open) watches
the questions, it says so with a heartbeat in ~/.local/state/sandbox-ai/approvals-watchers/PID.json, and the
launcher shows no notification of its own - for a question, a browser request, a safeguard that refused or ended
something, a limit reached (no buttons, no plain notification either): the watcher shows it, or keeps it on its
pages. A canary's alarm is always shown. A heartbeat older than 15 seconds,
or of a process that is gone, counts no more.

One answer for a whole kind: a question of the package guard about a young version or a brand-new name, and a push (or
a publishing write) with privacy warnings, is one of three kinds (young-packages, new-packages, pushes). "Allow all of
this kind in this run" (allow|deny ID --all-of-kind, the buttons of the app and the web interface) answers it, the
other open questions of its kind and every later one of the run the same way, without a question and recorded - what
`--decide CATEGORY=allow|deny` does from the start; `approvals kinds RUN CATEGORY=ask` takes it back. A known malicious
package version is no kind: its question is always its own, and an allow never covers more than that one download.
The administrator's policy that approves at most once holds an "allow all" back.

One host's pushes, never asked: `--decide pushes@HOST=allow|deny|ask` (a DNS name in lower case; HOST and the names
below it, a push's repository or a publishing write's host) wins over `pushes` for its host. A push question offers it
as one more answer, "Allow pushes to HOST without asking (this project)" (allow ID --all-of-kind --host --keep): the
decision for the run, and `--decide pushes@HOST=allow` written into the run's project file (trusted as written; the
administrator's policy must approve always), so that the project's later starts never ask. `approvals kinds RUN
pushes@HOST=allow --keep` does the same by hand. Blocking findings, the logins and the network rules hold as before.

A sandbox started with --ask allow asks nobody: every question is answered "allow" at once, for the run (or the
narrower scope the administrator's policy and the run's security mode allow; never "always"), by the launcher on
the host (auto_answer), and recorded like your answer ("allowed automatically (--ask allow)" in approvals history,
the connection log and sandbox-ai logs). Not questions, so not answered: what rules deny, the privacy check's
blocking findings, what you blocked always. A canary's alarm (a decoy file read: the sandbox is paused) and a
browser request whose URL carries a canary token of the run still go to you; a lookup no answer may allow (a name
with a canary token, one outside the policy, one with no public address, a run that approves only once) is
refused at once.

Standard library only.
"""
import argparse
import atexit
import collections
import contextlib
import errno
import fcntl
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.parse


APPROVALS_PARTS = (
    "approvals_01_questions_store_rules.py",
    "approvals_02_answers_notifications.py",
    "approvals_03_browser_guard_profiles_cli.py",
)


class ApprovalsParts:
    """This file's code is in parts (APPROVALS_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in APPROVALS_PARTS:
            cls.run_part(file)


ApprovalsParts.run_all()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
