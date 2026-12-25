#!/usr/bin/env python3
"""SSH as an MCP server: a key the agent never sees (`sandbox-ai ssh-keys`, variant 2; docs/design/ssh-keys.md).

Runs in a container of its own (rootless, read-only root, no capabilities, a network that reaches only the key's
targets; Containerfile.ssh, `sandbox-ai build ssh`) with the private key in memory only - a file in the container's
tmpfs (mode 0400, a directory only this user enters), made from the variable the key came in, which is removed
from this process's environment at once. The agent has tools and no key:

  ssh_targets()                         the targets the key may reach, each with its host key's state
  ssh_pin_host(target, fingerprint)     trust the host key of TARGET (it asks the human: the fingerprint is shown)
  ssh_exec(target, command, timeout)    run COMMAND there: exit status, stdout, stderr (bounded)
  ssh_list(target, remote_path)         a directory listing
  ssh_upload(target, local_path, remote_path)      a file of /work to the target
  ssh_download(target, remote_path, local_path)    a file of the target into /work

Nothing here trusts a host key silently: a target's key is pinned (its --known-host) or pinned here with the human's
answer to a question that shows the fingerprint. Never a public Git host (a push over SSH would skip the privacy
check), never agent forwarding, port forwarding or ProxyCommand (every ssh runs with ClearAllForwardings, no -A,
ProxyCommand none, no configuration file).

The policy of the key is this module's too, as functions of the call, because the gateway of the MCP server
(runtime.py) and this server must judge alike: sandbox-ai's own rules for the gateway (ssh_keys.py) are made from the
same regular expressions (READ_FREE, KEY_LIKE_COMMAND, KEY_LIKE_PATH), and every call is judged here again - what a
rule of the gateway refuses is refused here too (a server run without its gateway is no way round it). A call this
server refuses answers with `sandbox-ai ssh-refused RULE: why` (the gateway records it as `ssh-refused`; three
refusals within ten minutes pause the SSH tools: runtime.SshThrottle).

    python3 -I ssh_mcp.py            (the configuration: SANDBOX_AI_SSH_CONFIG, the key: SANDBOX_AI_SSH_KEY)

Standard library only.
"""
import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time

VERSION = "1.0.0"
SERVER_INFO = {"name": "sandbox-ai-ssh", "version": VERSION}
# The MCP revisions this server answers (docs/design/mcp-protocol-2026.md): the handshake era (initialize: the
# client's version when it is one of these, else the newest) and 2026-07-28, stateless (the version and the client's
# capabilities in each request's params._meta; server/discover). The same lines in mcp_demo.py, agent_mcp.py,
# team_board.py, bridge.py and browser_mcp.py (each runs alone; tests/test_mcp_own_servers_revisions.py holds them
# equal).
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MODERN = ("2026-07-28",)
PROTOCOL = LEGACY[0]
META = "io.modelcontextprotocol/"

KEY_ENV = "SANDBOX_AI_SSH_KEY"        # the private key (its secret of `sandbox-ai secrets`), given by the start
CONFIG_ENV = "SANDBOX_AI_SSH_CONFIG"  # the key's record for this server (JSON; ssh_keys.server_config)
GUARD_ENV = "SANDBOX_AI_SSH_GUARD"    # what an upload is checked against: the run's secrets, token shapes (ssh_keys.guard_variables)
WORK = "/work"                        # the start's workspace
REFUSED = "sandbox-ai ssh-refused"    # the start of the text of a refused call (the gateway counts it)
OUTPUT_LIMIT = 200 << 10              # bytes of stdout and of stderr one call answers with
DEFAULT_MAX_TRANSFER = 50 << 20       # bytes of one transfer
DEFAULT_TIMEOUT, MAX_TIMEOUT = 60, 600
SCAN_SECONDS = 15

# --- the policy: what is read freely, what is a key, who is never a target ----------------------------------------------

# Hosts SSH never goes to: a push over SSH skips the privacy check of the proxy (HTTPS with a Git login is the way
# there). A name below one of them is one of them (ssh.github.com, gist.github.com, altssh.gitlab.com).
PUBLIC_GIT_HOSTS = ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org", "git.sr.ht", "sr.ht", "gitee.com",
                    "ssh.dev.azure.com", "vs-ssh.visualstudio.com", "source.developers.google.com",
                    "git-codecommit.amazonaws.com", "gitea.com", "git.launchpad.net", "salsa.debian.org",
                    "invent.kde.org", "gitlab.gnome.org", "framagit.org", "git.savannah.gnu.org", "dev.azure.com",
                    "huggingface.co")
HOST_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,251}[A-Za-z0-9])?")
USER_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9._-]{0,63}")
# What one word of a command that is read freely may be: letters, digits and the punctuation of paths and options,
# or text in quotes that holds nothing a shell expands. Anything else (; & | < > ` $ ( ) \ { } * ? [ ] # ! or a line
# break) is a chain, a redirect, a substitution or a glob: asked, with the whole command shown.
WORD = r"(?:[A-Za-z0-9_@%+=:,./~-]+|'[^'`$\\\n\r;&|<>(){}*?\[\]#!]*'|\"[^\"`$\\\n\r;&|<>(){}*?\[\]#!]*\")"
# Options that make an allowed command write, run another program or change the system (find -exec, -delete, -fprint;
# git diff --output=FILE; journalctl --vacuum-size, --rotate), as a word of its own or the start of one.
DANGEROUS = (r"-(?:exec|execdir|ok|okdir|delete|fprint0?|fprintf|fls)|--(?:output|vacuum|rotate|flush|sync|"
             r"setup-keys|relinquish|smart-relinquish|update-catalog|ext-diff|textconv|exec-path|upload|"
             r"force)[A-Za-z0-9=_./-]*")
READ_ONLY_COMMANDS = ("ls", "cat", "head", "tail", "grep", "find", "stat", "df", "du", "ps", "uptime", "uname", "id",
                      "whoami", "systemctl status", "journalctl", "git log", "git status", "git diff")


def read_free_pattern(commands=READ_ONLY_COMMANDS, dangerous=True):
    """The regular expression (matched whole) of a command that runs without a question: one of COMMANDS - each
    one word or several, written with single blanks - followed by plain WORDs. DANGEROUS: no word is an option
    that makes it write or run something (DANGEROUS). The gateway's rule is this text."""
    names = "|".join(re.escape(command).replace(r"\ ", " ") for command in commands)
    guard = rf"(?!.*(?: |^)(?:{DANGEROUS})(?: |$))" if dangerous else ""
    return rf"(?:{guard}(?:{names})(?: {WORD})*)"


READ_FREE = read_free_pattern()

# What is a key or holds one (the user's list, 2026-12-10): in a path, any part of it - the .ssh folder, id_*, *.pem,
# *.key, *.p12, .env*, .netrc, .git-credentials, *.kdbx, credentials*, *token*, /etc/shadow, the clouds' credential
# files. SPECIFIC names are refused wherever they stand in a command or a path; the FUZZY ones (credentials*, *token*)
# only as the last part of a path (a word like `token` in `grep token log` is no file).
END = r"(?![A-Za-z0-9_])"  # (the end of a name: what follows is no letter, digit or underscore)
KEY_SPECIFIC = (r"(?:^|/)\.ssh" + END, r"(?:^|/)id_[A-Za-z0-9_.@-]*", r"\.(?:pem|key|p12|pfx|ppk|kdbx|jks|keystore)" + END,
                r"(?:^|/)\.env(?:\.[A-Za-z0-9_.-]+)?" + END, r"(?:^|/)\.(?:netrc|_netrc|git-credentials|npmrc|pypirc|pgpass)" + END,
                r"(?:^|/)etc/(?:shadow|gshadow|ssl/private)" + END, r"(?:^|/)\.aws/(?:credentials|config|sso)",
                r"(?:^|/)\.config/(?:gcloud|gh|hub)" + END, r"(?:^|/)\.(?:azure|kube|gnupg|docker)" + END,
                r"(?:^|/)(?:application_default_credentials|service[-_]account[A-Za-z0-9._-]*)\.json" + END,
                r"(?:^|/)\.vault-token" + END, r"(?:^|/)\.terraform\.d/credentials[A-Za-z0-9._-]*",
                # (the private host keys of the target itself: its public ones, ssh_host_*_key.pub, are no secret)
                r"(?:^|/)ssh_host_[A-Za-z0-9_]+_key(?![A-Za-z0-9_]|\.pub)", r"(?:^|/)\.password-store" + END)
KEY_FUZZY = (r"credentials[A-Za-z0-9._-]*", r"[A-Za-z0-9._-]*token[A-Za-z0-9._-]*")
KEY_LIKE_PATH = "|".join([f"(?:{p})" for p in KEY_SPECIFIC] + [rf"(?:(?:^|/){p}$)" for p in KEY_FUZZY])
# In a whole command (any place of it): the specific ones, found as words of it.
KEY_LIKE_COMMAND = "|".join(f"(?:{p})" for p in KEY_SPECIFIC).replace("(?:^|/)", r"(?:^|[/\s'\"=:~])")

SECRET_SHAPES = (  # (id, regex): what a private key looks like, whatever its file is called
    ("private-key", rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),)


def target_parts(target):
    """(user or None, host, port) of TARGET - [USER@]HOST[:PORT], an address of IPv6 in brackets - or ValueError."""
    text = str(target).strip()
    user = None
    if "@" in text:
        user, _, text = text.rpartition("@")
        if not USER_NAME.fullmatch(user):
            raise ValueError(f"the user name of the target {text!r} is not one")
    port = 22
    if text.startswith("["):
        host, _, rest = text[1:].partition("]")
        if rest and not (rest.startswith(":") and rest[1:].isdigit()):
            raise ValueError(f"not a target: {target!r}")
        port = int(rest[1:]) if rest else 22
    elif text.count(":") == 1:
        host, _, number = text.partition(":")
        if not number.isdigit():
            raise ValueError(f"not a target: {target!r}")
        port = int(number)
    else:
        host = text
    if not 0 < port < 65536 or not host or not (HOST_NAME.fullmatch(host) or ":" in host and re.fullmatch(r"[0-9A-Fa-f:.]+", host)):
        raise ValueError(f"not a target (USER@HOST:PORT; a host name or an address): {target!r}")
    return user, host.lower(), port


def public_git_host(host):
    """The public Git host HOST is (or is below), or None."""
    host = str(host).lower().rstrip(".")
    for known in PUBLIC_GIT_HOSTS:
        if host == known or host.endswith("." + known):
            return known
    return None


def pin_name(host, port):
    """The name known_hosts keeps a host key under (a port other than 22: [HOST]:PORT)."""
    return f"[{host}]:{port}" if port != 22 else host


def key_like_path(path):
    """The reason PATH is refused as a transfer (it is, or is inside, a place of keys and credentials), or None. Both
    ways of writing it are looked at: as given, and with its dots and slashes resolved."""
    text = str(path)
    for form in dict.fromkeys((text, posixpath.normpath(text.replace("\\", "/")), text.lower())):
        found = re.search(KEY_LIKE_PATH, form, re.I)
        if found:
            return f"{text[:200]!r} is a place of keys or credentials ({found.group(0).strip('/')[:40]})"
    return None


def key_like_command(command):
    """The reason COMMAND prints or reads a key or a credentials file, or None: a word of it that is such a path (the
    specific ones anywhere in it, the fuzzy ones - credentials*, *token* - only as a path with a folder)."""
    text = str(command)
    found = re.search(KEY_LIKE_COMMAND, text, re.I)
    if found:
        shown = found.group(0).strip(" /\"'=:~")[:40]
        return f"the command names a place of keys or credentials ({shown})"
    try:
        words = shlex.split(text)
    except ValueError:
        words = text.split()
    for word in words:
        if ("/" in word or word.startswith((".", "~"))) and key_like_path(word):
            return f"the command names {word[:80]!r}, a place of keys or credentials"
    return None


def safe_command(command, commands="read-free", allowed=()):
    """"allow" for a COMMAND that runs without a question under the policy COMMANDS (ask-all, read-free, allowlist
    with the entries ALLOWED, free), else "ask"."""
    if commands == "free":
        return "allow"
    if commands == "ask-all" or not isinstance(command, str) or not command.strip() or len(command) > 4000:
        return "ask"
    pattern = READ_FREE if commands == "read-free" else read_free_pattern(allowed, dangerous=True) if allowed else None
    if pattern is not None and re.fullmatch(pattern, command):
        return "allow"
    return "ask"


def guard_findings(data, guard):
    """[what] a secret of the run, or a private key, is in DATA (bytes): GUARD {"shapes": [[id, regex]], "forms": [[text,
    id, encoding]]} - the run's secret values in the forms a request carries them (secret_guard)."""
    found = []
    for ident, regex in [*SECRET_SHAPES, *[(i, r.encode() if isinstance(r, str) else r)
                                           for i, r in (guard or {}).get("shapes", [])]]:
        try:
            if re.search(regex, data):
                found.append(f"the shape of a secret ({ident})")
        except re.error:
            continue
    for text, ident, encoding in (guard or {}).get("forms", []):
        if isinstance(text, str) and text and text.encode() in data:
            found.append(f"a secret of the run ({ident}, {encoding})")
    return list(dict.fromkeys(found))[:5]


def private_key_in(data):
    """Whether DATA (bytes) holds a private key's text (the shape of SECRET_SHAPES): what the target printed or sent is
    judged by it, as an upload is - a read that names no key file (`grep -r "" /home/USER`) can still print one."""
    return any(re.search(regex, data) for _ident, regex in SECRET_SHAPES)


def fingerprint(key):
    """SHA256:... of a public KEY (base64, as known_hosts keeps it), as ssh shows it."""
    return "SHA256:" + base64.b64encode(hashlib.sha256(base64.b64decode(key)).digest()).decode().rstrip("=")


def known_host_line(text):
    """(host pattern, keytype, key) of one `HOST KEYTYPE KEY` line, or ValueError."""
    words = str(text).split()
    if len(words) < 3 or len(words) > 4 and not words[3].startswith("#"):
        raise ValueError(f"a known host is `HOST KEYTYPE KEY`, not {str(text)[:60]!r}")
    host, keytype, key = words[0], words[1], words[2]
    if not re.fullmatch(r"(?:\[[A-Za-z0-9._:-]{1,253}\]:[0-9]{1,5}|[A-Za-z0-9._:-]{1,253})", host):
        raise ValueError(f"the host of {str(text)[:60]!r} is not a name, an address or [HOST]:PORT")
    if not re.fullmatch(r"(?:ssh-ed25519|ssh-rsa|ssh-dss|ecdsa-sha2-nistp(?:256|384|521)|sk-ssh-ed25519@openssh\.com|"
                        r"sk-ecdsa-sha2-nistp256@openssh\.com)", keytype):
        raise ValueError(f"the key type {keytype[:40]!r} is not one of OpenSSH's host key types")
    try:
        base64.b64decode(key, validate=True)
    except ValueError:
        raise ValueError(f"the key of {host} is not base64") from None
    return host, keytype, key


def remote_quote(path):
    """PATH for a remote shell: quoted, a leading ~/ left for the shell to expand."""
    text = str(path)
    if text == "~":
        return "~"
    if text.startswith("~/"):
        return "~/" + shlex.quote(text[2:]) if text[2:] else "~/"
    return shlex.quote(text)


# --- the ssh client ---------------------------------------------------------------------------------------------------

# Every option of every call: no configuration file, no agent, no forwarding of any kind, no proxy, no password, no
# trust of a key that is not pinned, no shared connection, nothing from the environment the remote could be sent.
SSH_OPTIONS = ("BatchMode=yes", "StrictHostKeyChecking=yes", "IdentitiesOnly=yes", "IdentityAgent=none",
               "GlobalKnownHostsFile=/dev/null", "ForwardAgent=no", "ForwardX11=no", "ForwardX11Trusted=no",
               "ClearAllForwardings=yes", "PermitLocalCommand=no", "LocalCommand=none", "RemoteCommand=none",
               "ProxyCommand=none", "ProxyJump=none", "ControlMaster=no", "ControlPath=none", "ControlPersist=no",
               "Tunnel=no", "PasswordAuthentication=no", "KbdInteractiveAuthentication=no", "PubkeyAuthentication=yes",
               "GSSAPIAuthentication=no", "HostbasedAuthentication=no", "NumberOfPasswordPrompts=0",
               "VerifyHostKeyDNS=no", "UpdateHostKeys=no", "HashKnownHosts=no", "CanonicalizeHostname=no",
               "EnableEscapeCommands=no", "SendEnv=none", "StreamLocalBindUnlink=no", "LogLevel=ERROR",
               "ServerAliveInterval=15", "ServerAliveCountMax=3", "ConnectTimeout=15", "Compression=no",
               "ObscureKeystrokeTiming=no", "RequestTTY=no")


def ssh_argv(target, key_file, known_hosts, remote, binary="ssh"):
    """The argv of one ssh call: TARGET ([USER@]HOST[:PORT]), the key's FILE, the KNOWN_HOSTS file, REMOTE the command
    line the remote shell runs. No -A, no -L -R -D, no -F (no configuration file: -F /dev/null), the user and the port as
    options of their own - and the host after `--`, so that nothing in it is an option."""
    user, host, port = target_parts(target)
    return [binary, "-F", "/dev/null", "-T", "-i", str(key_file), "-p", str(port),
            *(["-l", user] if user else []), "-o", f"UserKnownHostsFile={known_hosts}",
            *[word for option in SSH_OPTIONS for word in ("-o", option)], "--", host, remote]


class Refused(Exception):
    """A call this server will not make: the rule's id and why (a record of the gateway, `ssh-keys log --refused`)."""

    def __init__(self, rule, why):
        super().__init__(why)
        self.rule, self.why = rule, why


class Failed(Exception):
    """A call that failed (not refused): the text goes back as an error of the tool."""


class Result:
    def __init__(self, status, out=b"", err=b"", cut=False, timed_out=False):
        self.status, self.out, self.err, self.cut, self.timed_out = status, out, err, cut, timed_out


class Runner:
    """Runs a program with its input and a bounded output - the seam where tests put a fake (nothing here starts ssh
    in a test). run(argv, stdin=None, timeout, limit) -> Result; save(argv, path, limit, timeout) -> Result: standard
    output into the file PATH, never more than LIMIT bytes (Result.cut: it was more)."""

    def run(self, argv, stdin=None, timeout=DEFAULT_TIMEOUT, limit=OUTPUT_LIMIT, env=None):
        process = subprocess.Popen(argv, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                                   env=env if env is not None else clean_environment())
        pieces = {"out": [], "err": []}
        cut = {"out": False, "err": False}

        def drain(stream, name):
            count = 0
            for chunk in iter(lambda: stream.read(65536), b""):
                if count < limit:
                    pieces[name].append(chunk[:limit - count])
                    count += len(chunk)
                cut[name] = cut[name] or count > limit
        threads = [threading.Thread(target=drain, args=(process.stdout, "out"), daemon=True),
                   threading.Thread(target=drain, args=(process.stderr, "err"), daemon=True)]
        for thread in threads:
            thread.start()
        timed_out = False
        try:
            if stdin is not None:
                with contextlib.suppress(BrokenPipeError, OSError):
                    process.stdin.write(stdin)
                with contextlib.suppress(BrokenPipeError, OSError):
                    process.stdin.close()
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            end(process)
        for thread in threads:
            thread.join(timeout=5)
        return Result(process.returncode, b"".join(pieces["out"]), b"".join(pieces["err"]),
                      cut["out"] or cut["err"], timed_out)

    def save(self, argv, path, limit, timeout=DEFAULT_TIMEOUT):
        # The file is one the caller made (a regular file it holds the folder of): opened here without following a link
        # that has taken its place since (the workspace is the agent's too), before anything is started.
        target = os.fdopen(os.open(path, os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC), "wb")
        process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True, env=clean_environment())
        errors, count, cut = [], [0], False
        reader = threading.Thread(target=lambda: errors.append(process.stderr.read(OUTPUT_LIMIT)), daemon=True)
        reader.start()
        deadline = time.monotonic() + timeout
        with target:
            while True:
                chunk = process.stdout.read(65536)
                if not chunk:
                    break
                count[0] += len(chunk)
                if count[0] > limit:
                    cut = True
                    end(process)
                    break
                target.write(chunk)
                if time.monotonic() > deadline:
                    end(process)
                    break
        timed_out = time.monotonic() > deadline
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=10)
        reader.join(timeout=5)
        return Result(process.returncode, b"", b"".join(errors), cut, timed_out)


SEARCH_PATH = "/usr/local/bin:/usr/bin:/bin"  # where the container's ssh and ssh-keyscan are (a test's fakes: another)


def clean_environment():
    """What a child of this server gets: a path and nothing else (no key, no configuration, no agent socket)."""
    return {"PATH": SEARCH_PATH, "LANG": "C.UTF-8", "HOME": tempfile.gettempdir()}


def end(process):
    for signum in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signum)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=5)
            return


# --- the server -------------------------------------------------------------------------------------------------------

def text_of(data):
    return data.decode("utf-8", "replace")


class Server:
    """One key's tools. CONFIG: {"key", "targets": [...], "known_hosts": [...], "commands", "allowlist", "transfers",
    "max_transfer", "guard"}; KEY_FILE: the private key's file (a file of tmpfs, 0400); STATE: the folder of the known
    hosts this run pinned; RUNNER: Runner or a fake; WORK: the workspace."""

    def __init__(self, config, key_file, state, runner=None, work=WORK):
        self.config = config
        self.key_file, self.state, self.runner, self.work = str(key_file), Path(state), runner or Runner(), work
        self.lock = threading.Lock()
        self.targets = {}
        for target in config.get("targets", []):
            user, host, port = target_parts(target)
            if public_git_host(host):
                raise ValueError(f"the target {target} is a public Git host: SSH never goes there")
            self.targets[str(target)] = (user, host, port)
        self.known = self.state / "known_hosts"
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        lines = []
        for entry in config.get("known_hosts", []):
            host, keytype, key = known_host_line(entry)
            lines.append(f"{host} {keytype} {key}")
            for _user, thost, tport in self.targets.values():  # a bare name pins every port of its host's targets
                if host == thost and tport != 22:
                    lines.append(f"{pin_name(thost, tport)} {keytype} {key}")
        self.write_known(lines)
        self.max_transfer = config.get("max_transfer") if isinstance(config.get("max_transfer"), int) \
            and config["max_transfer"] > 0 else DEFAULT_MAX_TRANSFER
        self.commands = config.get("commands") if config.get("commands") in ("ask-all", "read-free", "allowlist",
                                                                              "free") else "read-free"
        self.transfers = config.get("transfers") if config.get("transfers") in ("off", "no-secrets", "free") \
            else "no-secrets"

    def write_known(self, lines):
        with self.lock:
            fd = os.open(self.known, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write("".join(line + "\n" for line in dict.fromkeys(lines)))

    def pinned_lines(self):
        try:
            return [line for line in self.known.read_text().splitlines() if line.strip()]
        except OSError:
            return []

    def is_pinned(self, target):
        _user, host, port = self.targets[target]
        return any(line.split(" ", 1)[0] == pin_name(host, port) for line in self.pinned_lines())

    # ---- checks, in the order the gateway's rules have them (ssh_keys.rules)

    def target_of(self, arguments):
        target = arguments.get("target")
        if not isinstance(target, str) or target not in self.targets:
            listed = ", ".join(self.targets) or "none"
            raise Refused("ssh-target-unknown", f"{str(target)[:100]!r} is not a target of this key (its targets: {listed})")
        _user, host, _port = self.targets[target]
        if public_git_host(host):
            raise Refused("ssh-public-git-host", f"{host} is a public Git host: SSH never goes there (HTTPS with a Git "
                                                 "login does, through the privacy check)")
        return target

    def check_command(self, command):
        if not isinstance(command, str) or not command.strip():
            raise Failed("command must be a non-empty string")
        if len(command) > 8000 or "\0" in command:
            raise Failed("the command is longer than 8000 characters or holds a NUL")
        if self.transfers != "free":
            why = key_like_command(command)
            if why:
                raise Refused("ssh-key-like-command", why)

    def check_path(self, path, what, local=False):
        if not isinstance(path, str) or not path or len(path) > 4096 or "\0" in path:
            raise Failed(f"{what} must be a path")
        if self.transfers == "off":
            raise Refused("ssh-transfers-off", "this key's transfers are off (ssh-keys add --transfers)")
        if self.transfers != "free":
            why = key_like_path(path)
            if why:
                raise Refused("ssh-key-like-path", why)

    def inside_work(self, fd):
        """Whether the open descriptor FD is a file or folder below the workspace - where it really is, whatever links the
        name it was opened by went through since it was looked at (the workspace is the agent's too: it may swap a name
        for a link to the key's file between a check and the open)."""
        root = os.path.realpath(self.work)
        real = os.path.realpath(f"/proc/self/fd/{fd}")
        return real == root or real.startswith(root + os.sep)

    def local_file(self, path, must_exist):
        """The real path of PATH under the workspace (a relative one starts there), or Refused."""
        full = path if path.startswith("/") else posixpath.join(self.work, path)
        resolved = os.path.realpath(full)
        root = os.path.realpath(self.work)
        if resolved != root and not resolved.startswith(root + os.sep):
            raise Refused("ssh-path-outside-workspace", f"{path[:200]!r} is not in the workspace ({self.work})")
        if self.transfers != "free":
            for form in (full, resolved):
                why = key_like_path(form)
                if why:
                    raise Refused("ssh-key-like-path", why)
        if must_exist and not os.path.isfile(resolved):
            raise Failed(f"{path[:200]!r} is not a file of the workspace")
        return resolved

    # ---- ssh

    def ssh(self, target, remote, stdin=None, timeout=DEFAULT_TIMEOUT):
        if not self.is_pinned(target):
            raise Failed(f"the host key of {target} is not pinned: ssh_targets shows its fingerprint, ssh_pin_host(target, "
                         "fingerprint) asks the human to trust it (or the key's --known-host pins it for good)")
        argv = ssh_argv(target, self.key_file, self.known, remote)
        return self.runner.run(argv, stdin=stdin, timeout=timeout)

    def scan(self, target):
        """[(keytype, key)] the target offers (ssh-keyscan: a connection to the target and nothing else)."""
        _user, host, port = self.targets[target]
        argv = ["ssh-keyscan", "-T", str(SCAN_SECONDS), "-p", str(port), "-t", "ed25519,ecdsa,rsa", "--", host]
        done = self.runner.run(argv, timeout=SCAN_SECONDS * 3 + 5)
        keys = []
        for line in text_of(done.out).splitlines():
            words = line.split()
            if len(words) >= 3 and not line.startswith("#"):
                with contextlib.suppress(ValueError):
                    _host, keytype, key = known_host_line(" ".join(words[:3]))
                    keys.append((keytype, key))
        return keys

    # ---- tools

    def render(self, done, shown=True):
        if self.transfers != "free" and (private_key_in(done.out) or private_key_in(done.err)):
            raise Refused("ssh-key-in-output", "what the target printed holds a private key: it is not given to the agent "
                                               "(nothing of that output is shown)")
        out, err = text_of(done.out), text_of(done.err)
        text = (f"exit status: {done.status}\n" if done.status is not None else "") + \
            (f"stdout:\n{out}" if out else "stdout: (empty)") + (f"\nstderr:\n{err}" if err else "")
        if done.cut:
            text += f"\n[output cut at {OUTPUT_LIMIT >> 10} KiB]"
        if done.timed_out:
            text += "\n[the command ran too long and was ended]"
        return {"content": [{"type": "text", "text": text}], "isError": bool(done.status) or done.timed_out,
                "structuredContent": {"exit_status": done.status, "stdout": out, "stderr": err,
                                      "truncated": bool(done.cut), "timed_out": bool(done.timed_out)}}

    def tool_ssh_targets(self, arguments):
        rows = []
        for target, (user, host, port) in self.targets.items():
            row = {"target": target, "host": host, "port": port, "pinned": self.is_pinned(target)}
            if not row["pinned"]:
                try:
                    row["offered"] = [{"type": keytype, "fingerprint": fingerprint(key)} for keytype, key in self.scan(target)]
                except (OSError, ValueError) as exc:
                    row["offered"] = []
                    row["scan_error"] = str(exc)[:200]
            rows.append(row)
        lines = []
        for row in rows:
            state = "host key pinned" if row["pinned"] else "host key NOT pinned" + (
                " (offered: " + ", ".join(f"{k['type']} {k['fingerprint']}" for k in row["offered"]) + ")"
                if row.get("offered") else " (no key was offered: the target may be down)")
            lines.append(f"{row['target']}: {state}")
        text = "\n".join(lines) or "this key has no targets"
        if any(not row["pinned"] for row in rows):
            text += ("\nA target whose host key is not pinned cannot be reached: ask the human to check its fingerprint, "
                     "then call ssh_pin_host(target, fingerprint) with the one they trust.")
        return {"content": [{"type": "text", "text": text}], "isError": False, "structuredContent": {"targets": rows}}

    def tool_ssh_pin_host(self, arguments):
        target = self.target_of(arguments)
        wanted = arguments.get("fingerprint")
        if not isinstance(wanted, str) or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", wanted):
            raise Failed("fingerprint must be a SHA256 fingerprint as ssh_targets shows it (SHA256:...)")
        _user, host, port = self.targets[target]
        found = [(keytype, key) for keytype, key in self.scan(target) if fingerprint(key) == wanted]
        if not found:
            raise Refused("ssh-hostkey-mismatch", f"{target} offers no host key with the fingerprint {wanted} - what you "
                                                  "were shown is not what the target offers now")
        self.write_known([*self.pinned_lines(), *[f"{pin_name(host, port)} {keytype} {key}" for keytype, key in found]])
        return {"content": [{"type": "text", "text": f"the host key of {target} is pinned for this connection: "
                                                     + ", ".join(f"{keytype} {wanted}" for keytype, _ in found)}],
                "isError": False}

    def tool_ssh_exec(self, arguments):
        target = self.target_of(arguments)
        command = arguments.get("command")
        self.check_command(command)
        timeout = arguments.get("timeout", DEFAULT_TIMEOUT)
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= MAX_TIMEOUT:
            raise Failed(f"timeout is a number of seconds, 1 to {MAX_TIMEOUT}")
        return self.render(self.ssh(target, command, timeout=timeout))

    def tool_ssh_list(self, arguments):
        target = self.target_of(arguments)
        path = arguments.get("remote_path", ".")
        if not isinstance(path, str) or not path or len(path) > 4096 or "\0" in path:
            raise Failed("remote_path must be a path")
        return self.render(self.ssh(target, f"ls -la -- {remote_quote(path)}"))

    def tool_ssh_upload(self, arguments):
        target = self.target_of(arguments)
        remote, local = arguments.get("remote_path"), arguments.get("local_path")
        self.check_path(remote, "remote_path")
        self.check_path(local, "local_path", local=True)
        source = self.local_file(local, must_exist=True)
        try:
            fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError as exc:
            raise Failed(f"{local[:200]!r} cannot be read: {exc.strerror}") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or not self.inside_work(fd):
                raise Refused("ssh-path-outside-workspace", f"{local[:200]!r} is not a file of the workspace")
            if self.transfers != "free":
                why = key_like_path(os.path.realpath(f"/proc/self/fd/{fd}"))
                if why:
                    raise Refused("ssh-key-like-path", why)
            size = info.st_size
            if size > self.max_transfer:
                raise Refused("ssh-size-limit", f"{local[:200]!r} is {size} bytes, more than this key's limit of "
                                                f"{self.max_transfer} bytes per transfer (ssh-keys add --max-transfer)")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                data = stream.read(self.max_transfer + 1)
        finally:
            os.close(fd)
        if self.transfers != "free":
            found = guard_findings(data, self.config.get("guard"))
            if found:
                raise Refused("ssh-secret-in-upload", f"{local[:200]!r} holds {', '.join(found)}: a secret never leaves")
        part = f"{remote_quote(remote)}.sandbox-ai-part"
        done = self.ssh(target, f"cat > {part} && mv -f -- {part} {remote_quote(remote)}", stdin=data, timeout=MAX_TIMEOUT)
        if done.status != 0:
            raise Failed(f"the upload failed (exit status {done.status}): {text_of(done.err)[:500]}")
        return {"content": [{"type": "text", "text": f"uploaded {size} bytes to {target}:{remote}"}], "isError": False}

    def tool_ssh_download(self, arguments):
        target = self.target_of(arguments)
        remote, local = arguments.get("remote_path"), arguments.get("local_path")
        self.check_path(remote, "remote_path")
        self.check_path(local, "local_path", local=True)
        destination = self.local_file(local, must_exist=False)
        if not self.is_pinned(target):
            raise Failed(f"the host key of {target} is not pinned: ssh_targets, ssh_pin_host")
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        try:
            folder = os.open(os.path.dirname(destination), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except OSError as exc:
            raise Failed(f"{local[:200]!r}: its folder cannot be opened: {exc.strerror}") from None
        name = os.path.basename(destination)
        partial = name + ".sandbox-ai-part"
        try:
            if not self.inside_work(folder):
                raise Refused("ssh-path-outside-workspace", f"{local[:200]!r} is not in the workspace ({self.work})")
            try:
                found = os.stat(name, dir_fd=folder, follow_symlinks=False)
            except FileNotFoundError:
                found = None
            if found is not None and not stat.S_ISREG(found.st_mode):
                raise Failed(f"{local[:200]!r} is a folder or a link: give the file's name")
            with contextlib.suppress(FileNotFoundError):
                os.unlink(partial, dir_fd=folder)
            os.close(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600,
                             dir_fd=folder))
            done = self.runner.save(ssh_argv(target, self.key_file, self.known, f"cat -- {remote_quote(remote)}"),
                                    f"/proc/self/fd/{folder}/{partial}", self.max_transfer, MAX_TIMEOUT)
            if done.cut:
                raise Refused("ssh-size-limit", f"{remote[:200]!r} is more than this key's limit of {self.max_transfer} "
                                                "bytes per transfer (ssh-keys add --max-transfer); nothing was kept")
            if done.status != 0 or done.timed_out:
                raise Failed(f"the download failed (exit status {done.status}): {text_of(done.err)[:500]}")
            size = os.stat(partial, dir_fd=folder, follow_symlinks=False).st_size
            if self.transfers != "free" and self.holds_private_key(folder, partial):
                raise Refused("ssh-key-in-download", f"{remote[:200]!r} holds a private key: nothing was kept")
            os.replace(partial, name, src_dir_fd=folder, dst_dir_fd=folder)
        except OSError as exc:
            raise Failed(f"the download failed: {exc.strerror}") from None
        finally:
            with contextlib.suppress(OSError):
                os.unlink(partial, dir_fd=folder)
            os.close(folder)
        return {"content": [{"type": "text", "text": f"downloaded {size} bytes from {target}:{remote} to {local}"}],
                "isError": False}

    @staticmethod
    def holds_private_key(folder, name, piece=1 << 20, overlap=128):
        """Whether the file NAME of the open FOLDER holds a private key's text (private_key_in), read in pieces with the end
        of one kept for the next: a key across two reads is found."""
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=folder)
        with os.fdopen(fd, "rb") as stream:
            tail = b""
            while True:
                chunk = stream.read(piece)
                if not chunk:
                    return False
                if private_key_in(tail + chunk):
                    return True
                tail = chunk[-overlap:]

    TOOLS = {"ssh_targets": "tool_ssh_targets", "ssh_pin_host": "tool_ssh_pin_host", "ssh_exec": "tool_ssh_exec",
             "ssh_list": "tool_ssh_list", "ssh_upload": "tool_ssh_upload", "ssh_download": "tool_ssh_download"}

    def call(self, name, arguments):
        """The result of the tool NAME with ARGUMENTS: a refused call answers as an error that says so."""
        if name not in self.TOOLS:
            raise ValueError(f"Unknown tool: {name}")
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be an object")
        try:
            return getattr(self, self.TOOLS[name])(arguments)
        except Refused as refused:
            return {"content": [{"type": "text", "text": f"{REFUSED} {refused.rule}: {refused.why}"}], "isError": True,
                    "structuredContent": {"refused": refused.rule}}
        except (Failed, OSError, ValueError) as exc:
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}


def tool_list(targets):
    """The tools the agent sees: their names and schemas are the contract of the gateway's rules."""
    # (the same text for every key: the tools of a project are pinned by their definitions, so that a change of a key's
    # targets must not change them - ssh_targets lists the targets)
    target = {"type": "string", "description": "One of the key's targets exactly as ssh_targets lists it (USER@HOST:PORT)"}
    return [
        {"name": "ssh_targets", "description": "The targets this key may reach, each with whether its host key is pinned "
                                               "(and the fingerprints it offers when it is not).",
         "inputSchema": {"type": "object", "properties": {}}},
        {"name": "ssh_pin_host", "description": "Trust the host key of a target whose key is not pinned: asks the human, who "
                                                "sees the fingerprint. Give the fingerprint ssh_targets showed.",
         "inputSchema": {"type": "object", "required": ["target", "fingerprint"],
                         "properties": {"target": target, "fingerprint": {"type": "string",
                                                                          "description": "SHA256:... as ssh_targets shows it"}}}},
        {"name": "ssh_exec", "description": "Run a command on a target; returns its exit status, stdout and stderr (bounded). "
                                            "What only reads runs at once; the rest is asked first.",
         "inputSchema": {"type": "object", "required": ["target", "command"],
                         "properties": {"target": target, "command": {"type": "string", "description": "The command line the remote shell runs"},
                                        "timeout": {"type": "integer", "minimum": 1, "maximum": MAX_TIMEOUT,
                                                    "description": f"Seconds (default {DEFAULT_TIMEOUT})"}}}},
        {"name": "ssh_list", "description": "List a directory on a target (ls -la).",
         "inputSchema": {"type": "object", "required": ["target"],
                         "properties": {"target": target, "remote_path": {"type": "string", "description": "A directory (default: the login folder)"}}}},
        {"name": "ssh_upload", "description": "Send a file of the workspace (/work) to a target. Keys and credentials never go "
                                              "(.ssh, id_*, *.pem, .env ...), nor a file with a secret in it, nor more than the "
                                              "key's size limit.",
         "inputSchema": {"type": "object", "required": ["target", "local_path", "remote_path"],
                         "properties": {"target": target, "local_path": {"type": "string", "description": "A file in /work"},
                                        "remote_path": {"type": "string", "description": "Where it goes on the target"}}}},
        {"name": "ssh_download", "description": "Fetch a file of a target into the workspace (/work). Keys and credentials are "
                                                "never fetched, nor more than the key's size limit.",
         "inputSchema": {"type": "object", "required": ["target", "remote_path", "local_path"],
                         "properties": {"target": target, "remote_path": {"type": "string", "description": "A file on the target"},
                                        "local_path": {"type": "string", "description": "Where it goes in /work"}}}}]


# --- MCP --------------------------------------------------------------------------------------------------------------

def negotiated(params):
    """The version of an initialize with PARAMS: the client's when this server knows it, else its newest."""
    asked = params.get("protocolVersion")
    return asked if asked in LEGACY else PROTOCOL


def modern_request(method, params):
    """Whether a request is of 2026-07-28 or later: its version in params._meta (server/discover always is)."""
    meta = params.get("_meta")
    return method == "server/discover" or (method != "initialize" and isinstance(meta, dict)
                                           and META + "protocolVersion" in meta)


def modern_error(params):
    """The JSON-RPC error for a 2026-07-28 request this server cannot serve, or None: its _meta must name the version
    and the client's capabilities (-32602), the version one this server speaks (-32022, with the versions it does)."""
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    version = meta.get(META + "protocolVersion")
    if not isinstance(version, str) or not isinstance(meta.get(META + "clientCapabilities"), dict):
        return {"code": -32602, "message": "Invalid params: a request of MCP 2026-07-28 names its protocolVersion and "
                                           "clientCapabilities in params._meta"}
    if version not in MODERN:
        return {"code": -32022, "message": "Unsupported protocol version",
                "data": {"supported": [*MODERN, *LEGACY], "requested": version[:40]}}
    return None


def modern_result(method, result, server_info, ttl_ms):
    """RESULT of a 2026-07-28 request: its resultType, the server's identity in _meta, the caching hints of a list."""
    result = {"resultType": "complete", **result, "_meta": {META + "serverInfo": server_info}}
    if method in ("tools/list", "server/discover"):
        result.update(ttlMs=ttl_ms, cacheScope="private")
    return result


def handle(server, message):
    """One JSON-RPC message in, the reply (or None for a notification) out."""
    method, ident = message.get("method"), message.get("id")
    if ident is None:
        return None
    params = message.get("params")
    params = params if isinstance(params, dict) else {}
    modern = modern_request(method, params)
    if modern and modern_error(params):
        return {"jsonrpc": "2.0", "id": ident, "error": modern_error(params)}
    if method == "initialize":
        result = {"protocolVersion": negotiated(params), "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}
    elif method == "server/discover":
        result = {"supportedVersions": [*MODERN, *LEGACY], "capabilities": {"tools": {}}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tool_list(list(server.targets))}
    elif method == "tools/call":
        try:
            result = server.call(params.get("name"), params.get("arguments") or {})
        except (OSError, ValueError) as exc:
            result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": modern_result(method, result, SERVER_INFO, 3600000)
            if modern else result}


def serve(server, stdin=sys.stdin, stdout=sys.stdout):
    """stdio transport: one JSON-RPC message per line, answered in turn."""
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            reply = handle(server, message) if isinstance(message, dict) else {
                "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()


def key_text(value):
    """The private key's text of a secret's VALUE. A secret is one line (sandbox-ai secrets: no line break), so a key is
    kept as the base64 of its file (`base64 < KEYFILE | tr -d '\\n' | sandbox-ai secrets set NAME`) - or as its text with the line
    breaks written `\\n`; a value of several lines is taken as it is. ValueError for what is no private key, or one with a
    passphrase (nobody could type it)."""
    value = str(value or "").strip()
    text = None
    if "PRIVATE KEY" in value and "\n" in value:
        text = value
    elif value.startswith("-----BEGIN") and "\\n" in value:
        text = value.replace("\\n", "\n")
    elif value and "PRIVATE KEY" not in value:
        try:
            decoded = base64.b64decode(value, validate=True).decode("utf-8")
        except (ValueError, UnicodeError):
            decoded = ""
        text = decoded if "PRIVATE KEY" in decoded else None
    if not text or "PRIVATE KEY" not in text:
        raise ValueError("the key is not given, or is not a private key (OpenSSH or PEM, the base64 of its file in the secret: "
                         "base64 < KEYFILE | tr -d '\\n' | sandbox-ai secrets set NAME)")
    if re.search(r"BEGIN ENCRYPTED PRIVATE KEY|Proc-Type: 4,ENCRYPTED", text):
        raise ValueError("a key with a passphrase cannot be used here (no one to ask): make one without")
    return text.replace("\r\n", "\n").rstrip("\n") + "\n"


def take_key(environ, directory):
    """The private key from ENVIRON's KEY_ENV (key_text) into a file of DIRECTORY (mode 0400, made new, never through a
    link) - and out of the environment. Returns its path. ValueError for a value that is no usable private key."""
    value = environ.pop(KEY_ENV, None)
    text = key_text(value)
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "key"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, "w") as stream:
        stream.write(text)
    return path


def main(environ=None):
    environ = os.environ if environ is None else environ
    try:
        config = json.loads(environ.get(CONFIG_ENV) or "{}")
        if not isinstance(config, dict):
            raise ValueError("the configuration is not an object")
        guard = environ.pop(GUARD_ENV, None)  # (a guard that cannot be read ends the start: an upload is never unchecked)
        if guard:
            config["guard"] = json.loads(guard)
        base = Path(tempfile.mkdtemp(prefix="sandbox-ai-ssh-"))
        os.chmod(base, 0o700)
        key = take_key(environ, base)
        server = Server(config, key, base / "state")
    except (ValueError, OSError, RecursionError) as exc:
        print(f"ssh_mcp.py: {exc}", file=sys.stderr)
        return 2
    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, lambda number, _frame: sys.exit(128 + number))
    try:
        serve(server)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
