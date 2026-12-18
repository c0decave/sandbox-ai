#!/usr/bin/env python3
"""Privacy check: what a push would publish, checked before it is published.

Rules come from three places:

  built-in   credential shapes: private keys, cloud, Git and API tokens (allowed: the whole lines of the built-in
             kit bughunter's secret scanner rules, below its folder only - BUILTIN_ALLOWS; kit trailofbits' placeholder keys, one file; kit osint's AWS test vector, one file)
  derived    what sandbox-ai knows is yours: the host HOME, your git e-mail address, the host name,
             private addresses from --allow-tcp, your own Git servers with their account names, and
             the tokens of --git-token-* and --git-credentials
  your own   global.rules.toml and PROJECT.rules.toml (or .json) in --privacy-rules DIR, by default
             ~/.config/sandbox-ai/privacy; PROJECT is the workspace's directory name. The format is
             the one of scrub_guard: [[pattern]] id, regex, severity ("block" or "warn"), reason;
             [[allow]] id, regex, reason and an optional path_glob. Keep the directory outside every
             workspace: it holds the very strings it forbids.

"What a push would publish" is: commits on local branches that no remote-tracking branch has (the
files they add or change, author, committer and message), staged changes, tracked files changed
in the work tree and untracked files git does not ignore.

  sandbox-ai privacy-check [PATH ...] [--rules-dir DIR] [--all] [--json]
  sandbox-ai privacy-check --text FILE|- [--rules-dir DIR] [--project NAME] [--json]

Exit codes: 0 clean or warnings only, 1 blocking findings, 2 refused (unreadable rules, not a
repository). A rule set that cannot be read is a refusal, never a pass. --json writes one object per
repository: {"repository", "checked", "refused", "rules", "scanned", "notes", "findings"}; a refused one has
"checked": false, "refused": why, and no findings (it was not checked, nothing was found).

The launcher also runs the check after every run (see --privacy-check) and gives the agent
pre-commit and pre-push hooks with the built-in and derived rules; this file is their engine
(``privacy.py hook NAME``). Git runs on the host only with plumbing commands that start no
program from the repository's configuration (no fsmonitor, filters, textconv or hooks).
"""
import argparse
import contextlib
import errno
import fnmatch
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import socket
import stat
import subprocess
import sys
import threading
import urllib.parse

HERE = Path(__file__).resolve().parent
BLOCK, WARN = "block", "warn"
EXIT_CLEAN, EXIT_FINDINGS, EXIT_REFUSED = 0, 1, 2

FILE_LIMIT = 1 << 20       # bytes per file or blob; larger ones are named as skipped
PUSH_FILE_LIMIT = 32 << 20 # the same for the proxy's push check, which refuses what it skips
TOTAL_LIMIT = 256 << 20    # bytes read per repository
FILES_LIMIT = 50000        # work tree files per repository
COMMITS_LIMIT = 1000       # commits per check
RULES_LIMIT = 1 << 20      # bytes per rule file
GIT_TIMEOUT = 300
SHOWN = 20                 # findings printed after a run
TEXT_WIDTH = 160
ZERO = re.compile(r"0+")


class RulesUnavailable(ValueError):
    """No usable rule set, or no usable repository: always a refusal, never a pass."""


# --- rules -----------------------------------------------------------------------------------------

class Record:
    """What @dataclass (eq) made of the five classes below - __eq__ of the fields in order, __repr__ of the fields that are
    shown, no __hash__ (Frozen has one) - without importing dataclasses, which takes inspect, ast and dis with it: 4.7 ms
    of every start and of every hook of a commit."""
    FIELDS = ()  # the fields, in the order of __init__ (the dataclass's)
    HIDDEN = ()  # the fields __repr__ leaves out

    def values(self):
        return tuple(getattr(self, name) for name in self.FIELDS)

    def __eq__(self, other):
        if other.__class__ is not self.__class__:
            return NotImplemented
        return self.values() == other.values()

    def __repr__(self):
        shown = ", ".join(f"{name}={getattr(self, name)!r}" for name in self.FIELDS if name not in self.HIDDEN)
        return f"{self.__class__.__qualname__}({shown})"


class Frozen(Record):
    """A Record whose fields are set once, by __init__ (set_fields), and hashes by them (@dataclass(frozen=True))."""

    def set_fields(self, **values):
        for name, value in values.items():
            object.__setattr__(self, name, value)

    def __hash__(self):
        return hash(self.values())

    def __setattr__(self, name, value):
        if name in self.FIELDS:
            raise AttributeError(f"cannot assign to field {name!r}")
        object.__setattr__(self, name, value)

    def __delattr__(self, name):
        if name in self.FIELDS:
            raise AttributeError(f"cannot delete field {name!r}")
        object.__delattr__(self, name)


class Pattern(Frozen):
    FIELDS = ("id", "regex", "severity", "reason", "secret")

    def __init__(self, id, regex, severity, reason, secret=False):  # secret: the match is masked wherever a line is shown
        self.set_fields(id=id, regex=regex, severity=severity, reason=reason, secret=secret)


class Allow(Frozen):
    FIELDS = ("id", "regex", "reason", "path_glob")

    def __init__(self, id, regex, reason, path_glob=None):  # path_glob: a glob (text) or None
        self.set_fields(id=id, regex=regex, reason=reason, path_glob=path_glob)

    def covers(self, path, line):
        if self.path_glob and not fnmatch.fnmatch(path, self.path_glob):
            return False
        return bool(self.regex.search(line))


class Rules(Record):
    FIELDS = ("patterns", "allows", "sources")

    def __init__(self, patterns=None, allows=None, sources=None):
        self.patterns = [] if patterns is None else patterns
        self.allows = [] if allows is None else allows
        self.sources = [] if sources is None else sources

    def add(self, other):
        self.patterns += other.patterns
        self.allows += other.allows
        self.sources += other.sources
        return self


# Credential shapes. The fixtures in the tests are assembled at run time, so that no scanner takes
# them for real keys; keep it that way.
BUILTIN = [
    ("private-key", r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----", BLOCK, "private key material"),
    ("aws-access-key-id", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", BLOCK, "AWS access key id"),
    ("github-token", r"\bgh[pousr]_[A-Za-z0-9]{20,}", BLOCK, "GitHub token"),
    ("github-fine-grained-token", r"\bgithub_pat_[A-Za-z0-9_]{22,}", BLOCK, "GitHub fine-grained token"),
    ("gitlab-token", r"\bglpat-[A-Za-z0-9_-]{20,}", BLOCK, "GitLab token"),
    ("anthropic-api-key", r"\bsk-ant-[A-Za-z0-9_-]{20,}", BLOCK, "Anthropic API key"),
    ("openai-api-key", r"\bsk-(?!ant-)(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}", BLOCK, "OpenAI-style API key"),
    ("slack-token", r"\bxox[abposr]-[A-Za-z0-9-]{10,}", BLOCK, "Slack token"),
    ("google-api-key", r"\bAIza[0-9A-Za-z_-]{35}(?![0-9A-Za-z_-])", BLOCK, "Google API key"),
    ("stripe-secret-key", r"\b[rs]k_live_[0-9A-Za-z]{20,}", BLOCK, "Stripe secret key"),
    ("npm-token", r"\bnpm_[A-Za-z0-9]{36}\b", BLOCK, "npm token"),
    ("pypi-token", r"\bpypi-AgE[A-Za-z0-9_-]{50,}", BLOCK, "PyPI token"),
    ("huggingface-token", r"\bhf_[A-Za-z0-9]{34,}\b", BLOCK, "Hugging Face token"),
    ("password-in-url", r"\b[a-z][a-z0-9+.-]*://[^\s/:@'\"<>]+:[^\s/@'\"<>]{6,}@[^\s/'\"<>]+", WARN,
     "user and password in a URL"),
]


# Invisible and bidirectional characters in what is published (Trojan Source, GlassWorm's variation selectors,
# ASCII smuggled in tag characters): a warning, shown escaped. A copy of lint.PUSH_REGEX (the hidden-text checker,
# which this file cannot import: it runs alone in the sandbox's hooks and in the proxy); tests/test_hidden_text.py
# keeps both the same.
HIDDEN_UNICODE = (r"(?<![\U0001F3F4\U000E0000-\U000E007F])[\U000E0000-\U000E007F]"
                  r"|[\u200b\u2060-\u2064\u180e\u115f\u1160\u3164\uffa0\u202a-\u202e\u2066-\u2069]"
                  r"|(?<=.)\ufeff|[\U000E0100-\U000E01EF]|[\ufe00-\ufe0f]{2,}")
HIDDEN_ID = "hidden-unicode"
HIDDEN_REASON = "invisible or bidirectional characters (the text reads otherwise than it displays)"
_HIDDEN = re.compile(HIDDEN_UNICODE)


# Files a push publishes that run or are trusted elsewhere - in CI, in the editors and agents of whoever checks the
# repository out: a warning, by the file's path (the part of the workspace review that travels with the repository).
TRUSTED_PATH = re.compile(r"(?:^|/)(?:\.github/workflows/|\.github/actions/|\.gitlab-ci\.yml$|\.circleci/|"
                          r"\.vscode/(?:tasks|launch|settings|extensions)\.json$|\.devcontainer/|\.idea/runConfigurations/|"
                          r"\.claude/settings[^/]*\.json$|\.mcp\.json$|\.cursor/mcp\.json$|\.envrc$|\.husky/|"
                          r"\.pre-commit-config\.yaml$|\.gitattributes$|\.gitmodules$)")
TRUSTED = Pattern("host-trusted-file", TRUSTED_PATH, WARN,
                  "a file that runs or is trusted where the repository is checked out (a CI workflow, an editor task, "
                  "agent settings, Git attributes): look at the change before it is published")


def trusted_path(path, where):
    """A warning about PATH (a file a push publishes) when it is one of TRUSTED_PATH's."""
    return [Finding(where, path, TRUSTED, path)] if TRUSTED_PATH.search(path) else []


# What the built-in rules themselves allow: the built-in kit bughunter vendors a secret scanner, whose own rules ARE
# these shapes (its regexes of private key headers, a table of them, a placeholder service-account key, the AWS
# documentation's example key id). The hook in the sandbox knows only the built-in rules - your own rule files never
# enter the sandbox -, so without these sandbox-ai's own repository could not be pushed from a sandbox (user
# 2026-12-02). Each covers WHOLE lines (an allow skips its line for every rule: a token or key appended to one stays
# blocked) and only below the kit's folder; a real key's header line, a real service-account key, the example id in any
# other line stay blocked there too. tests/test_bughunter_privacy.py pins them. (Written so that no scanner takes these
# lines for a key either: [ ] for a space, the example id in two pieces.)
BUGHUNTER = "sandbox/builtin/kits/bughunter/**"
BUILTIN_ALLOWS = [
    ("bughunter-scanner-key-rules",
     r'^\s*\("[A-Z_]+",\s*SEV_CRITICAL,\s*"private_key",\s*r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"\),\s*$',
     "the kit bughunter's secret scanner: its rules for private key headers, no key"),
    ("bughunter-scanner-key-table",
     r"^\| \d+ \| [A-Za-z ]+ \| `-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----` \| \*\*CRITICAL\*\* \| "
     r"private_key \|\s*$",
     "the kit bughunter's table of its secret scanner's rules, no key"),
    ("bughunter-placeholder-key", r'^\s*"private_key": "-----BEGIN PRIVATE[ ]KEY-----\.\.\.",?\s*$',
     "a placeholder in the kit bughunter's service-account example (the key elided), no key"),
    ("bughunter-aws-example-id", r'^\s*echo "AKIA' r'IOSFODNN7EXAMPLE" \| python3 secret_scan\.py\s*$',
     "the AWS documentation's example key id, the kit bughunter's scanner's usage line"),
]


# The built-in kit trailofbits: its firebase-apk-scanner reference writes the Google API key shape with placeholders
# (AIza and X's) and one invented example key; the scanner would block them. Whole lines of that one file only;
# tests/test_trailofbits_privacy.py pins them. (Written in pieces so that no scanner takes this file for a key.)
TRAILOFBITS_FILE = "sandbox/builtin/kits/trailofbits/skills/firebase-apk-scanner/references/vulnerabilities.md"
TRAILOFBITS_ALLOWS = [
    ("trailofbits-placeholder-key-url",
     r'^\s*"https://identitytoolkit\.googleapis\.com/v1/accounts:signUp\?key=AIza' r'X{35}"\s*$',
     "a placeholder Google API key (AIza and X's) in the kit trailofbits' Firebase reference, no key"),
    ("trailofbits-placeholder-key-header", r'^curl -H "x-goog-api-key: AIza' r'X{35}" \\\s*$',
     "a placeholder Google API key in the kit trailofbits' Firebase reference, no key"),
    ("trailofbits-example-key", r"^Example: AIza" r"SyA1B2C3D4E5F6G7H8I9J0K1L2M3N4O5P6Q\s*$",
     "the invented example key beside the Google API key shape in the kit trailofbits' Firebase reference, no key"),
]


# The built-in kit osint: cloud-saas-exposure writes the example key id of a published AWS account-id decoding (a test
# vector, not a credential) in three lines. Whole lines of that one file only; tests/test_osint_privacy.py pins them.
# (Written in pieces so that no scanner takes this file for a key.)
OSINT_FILE = "sandbox/builtin/kits/osint/skills/cloud-saas-exposure/SKILL.md"
OSINT_ALLOWS = [
    ("osint-aws-test-vector-usage", r'^\s*echo "ASIA' r'Y34FZKBOKMUTVV7A" \| python3 aws_account_decode\.py\s*$',
     "the AWS account-id decoding's published test-vector key id, in the kit osint's cloud-saas-exposure usage line"),
    ("osint-aws-test-vector-result", r"^ASIA" r"Y34FZKBOKMUTVV7A -> 609629065308\s*$",
     "the AWS account-id decoding's published test vector and its result, in the kit osint's cloud-saas-exposure"),
    ("osint-aws-test-vector-prompt",
     r'^6\. \*"Decode the AWS account ID from `ASIA' r'Y34FZKBOKMUTVV7A`\."\* .{1,6} §7\.3.§7\.5, test vector `609629065308`\.\s*$',
     "the AWS account-id decoding's published test-vector key id, in the kit osint's cloud-saas-exposure self-test list"),
]


def builtin_rules():
    rules = Rules(sources=["built-in"])
    for id_, regex, severity, reason in BUILTIN:
        rules.patterns.append(Pattern(id_, re.compile(regex), severity, reason, secret=True))
    for id_, regex, reason in BUILTIN_ALLOWS:
        rules.allows.append(Allow(id_, re.compile(regex), reason, BUGHUNTER))
    for id_, regex, reason in TRAILOFBITS_ALLOWS:
        rules.allows.append(Allow(id_, re.compile(regex), reason, TRAILOFBITS_FILE))
    for id_, regex, reason in OSINT_ALLOWS:
        rules.allows.append(Allow(id_, re.compile(regex), reason, OSINT_FILE))
    rules.patterns.append(Pattern(HIDDEN_ID, _HIDDEN, WARN, HIDDEN_REASON))
    return rules


def parse_rules(document, origin):
    """Rules from a parsed TOML or JSON document in scrub_guard's format; RulesUnavailable if unusable."""
    if not isinstance(document, dict):
        raise RulesUnavailable(f"{origin}: expected a table of rules")
    unknown = set(document) - {"meta", "pattern", "allow", "exclude"}
    if unknown:
        raise RulesUnavailable(f"{origin}: unknown section(s) {sorted(unknown)}; "
                               "expected pattern, allow, exclude and meta")
    rules = Rules(sources=[origin])
    for kind in ("pattern", "allow", "exclude"):
        entries = document.get(kind, [])
        if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
            raise RulesUnavailable(f"{origin}: {kind} must be a list of tables ([[{kind}]])")
    for entry in document.get("pattern", []):
        _require(entry, ("id", "regex", "severity", "reason"), origin, "pattern")
        if entry["severity"] not in (BLOCK, WARN):
            raise RulesUnavailable(f"{origin}: pattern {entry['id']!r} has unknown severity {entry['severity']!r}")
        if not isinstance(entry.get("secret", False), bool):
            raise RulesUnavailable(f"{origin}: pattern {entry['id']!r}: secret must be true or false")
        rules.patterns.append(Pattern(str(entry["id"]), _compile(entry, origin, "pattern"), entry["severity"],
                                      str(entry["reason"]), entry.get("secret", False)))
    for entry in document.get("allow", []):
        _require(entry, ("id", "regex", "reason"), origin, "allow")
        glob = entry.get("path_glob")
        if glob is not None and not isinstance(glob, str):
            raise RulesUnavailable(f"{origin}: allow {entry['id']!r}: path_glob must be a string")
        rules.allows.append(Allow(str(entry["id"]), _compile(entry, origin, "allow"), str(entry["reason"]), glob))
    for entry in document.get("exclude", []):
        # Only the export of scrub_guard leaves these files out; a push publishes them all the same.
        _require(entry, ("id", "path_glob", "reason"), origin, "exclude")
    return rules


def _require(entry, keys, origin, kind):
    for key in keys:
        if key not in entry:
            raise RulesUnavailable(f"{origin}: {kind} is missing {key!r}: {entry.get('id', entry)!r}")
    if not isinstance(entry.get("regex", ""), str):
        raise RulesUnavailable(f"{origin}: {kind} {entry['id']!r}: regex must be a string")


def _compile(entry, origin, kind):
    try:
        return re.compile(entry["regex"])
    except re.error as exc:
        raise RulesUnavailable(f"{origin}: {kind} {entry['id']!r} has an uncompilable regex: {exc}") from None


RULE_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)


def alias_target(path):
    """The file a symlink PATH stands for, when it is an alias in the same folder (scrub_guard's way of giving a project
    the rules of another: PROJECT-public.rules.toml -> PROJECT.rules.toml): a bare name there, itself no symlink.
    RulesUnavailable for any other link (one out of the folder would let whoever made it choose the rules)."""
    try:
        target = os.readlink(path)
    except OSError as exc:
        raise RulesUnavailable(f"{path}: cannot read: {exc.strerror}") from None
    if "/" in target or target in ("", ".", "..") or not re.fullmatch(r"[^/]+\.rules\.(?:toml|json)", target):
        raise RulesUnavailable(f"{path}: cannot read: it is a symlink out of its folder (only a link to another "
                               "rule file in the same folder is read)")
    return Path(path).with_name(target)


def read_rule_file(path):
    """The rules in PATH (.toml or .json). A symlink is followed only as an alias in the same folder (alias_target),
    never further; RulesUnavailable when unusable."""
    path = Path(path)
    try:
        fd = os.open(path, RULE_FILE_FLAGS)
    except OSError as exc:
        if exc.errno != errno.ELOOP:
            raise RulesUnavailable(f"{path}: cannot read: {exc.strerror}") from None
        target = alias_target(path)
        try:
            fd = os.open(target, RULE_FILE_FLAGS)
        except OSError as again:
            reason = "it links to a symlink" if again.errno == errno.ELOOP else again.strerror
            raise RulesUnavailable(f"{path}: cannot read: {reason}") from None
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise RulesUnavailable(f"{path}: not a regular file")
        data = stream.read(RULES_LIMIT + 1)
    if len(data) > RULES_LIMIT:
        raise RulesUnavailable(f"{path}: larger than {RULES_LIMIT >> 20} MiB")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise RulesUnavailable(f"{path}: not UTF-8") from None
    if path.suffix == ".json":
        try:
            document = json.loads(text)
        except (ValueError, RecursionError) as exc:
            raise RulesUnavailable(f"{path}: invalid JSON: {exc}") from None
    else:
        toml = _toml_module()
        if toml is None:
            raise RulesUnavailable(f"{path}: reading TOML needs Python 3.11 or the tomli package; "
                                   f"or write the same rules as {path.with_suffix('.json').name}")
        try:
            document = toml.loads(text)
        except Exception as exc:  # noqa: BLE001 - tomllib and tomli raise their own error types
            raise RulesUnavailable(f"{path}: malformed TOML: {exc}") from None
    return parse_rules(document, str(path))


def _toml_module():
    for name in ("tomllib", "tomli"):
        try:
            return importlib.import_module(name)
        except ImportError:
            continue
    return None


def default_rules_dir():
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "sandbox-ai" / "privacy"


DEFAULTS_KEY = "privacy_rules"  # defaults.json: the rules folder of every start without --privacy-rules


def defaults_rules_dir():
    """The folder `sandbox-ai defaults set privacy_rules DIR` names, or None (no defaults file, no such key, or a file
    that cannot be read: a start says that one's fault itself)."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    try:
        document = json.loads((config / "sandbox-ai" / "defaults.json").read_text())
    except (OSError, ValueError, RecursionError):
        return None
    value = document.get(DEFAULTS_KEY) if isinstance(document, dict) else None
    return Path(os.path.normpath(Path(value).expanduser())) if isinstance(value, str) and value.strip() else None


def chosen_rules_dir(given=None):
    """(folder or None, where it comes from) of your own rules: GIVEN (--privacy-rules, --rules-dir), else the defaults'
    privacy_rules, else the built-in folder when it exists."""
    if given:
        return Path(os.path.normpath(Path(given).expanduser().absolute())), "--privacy-rules"
    configured = defaults_rules_dir()
    if configured is not None:
        return configured, f"defaults {DEFAULTS_KEY}"
    default = default_rules_dir()
    return (default, "the built-in default folder") if default.is_dir() else (None, "none")


def rules_dir_status(rules_dir):
    """(rule files, None) when every rule file in RULES_DIR reads (global and every project's), else (count, why)."""
    rules_dir = Path(rules_dir).expanduser()
    if not rules_dir.is_dir():
        return 0, f"{rules_dir} does not exist" if not os.path.lexists(rules_dir) else f"{rules_dir} is not a folder"
    try:
        files = sorted(name for name in os.listdir(rules_dir) if re.fullmatch(r"[^/]+\.rules\.(?:toml|json)", name))
    except OSError as exc:
        return 0, f"{rules_dir}: {exc.strerror}"
    for name in files:
        try:
            read_rule_file(rules_dir / name)
        except RulesUnavailable as exc:
            return len(files), str(exc)
    return len(files), None


def user_rules(rules_dir, project):
    """Your own rules: RULES_DIR/global.rules.* and RULES_DIR/PROJECT.rules.*; both are optional."""
    rules = Rules()
    if rules_dir is None:
        return rules
    rules_dir = Path(rules_dir).expanduser()
    if not rules_dir.is_dir():
        raise RulesUnavailable(f"privacy rules directory {rules_dir} does not exist")
    stems = ["global"] + ([project] if project and project not in ("global", ".", "..") and "/" not in project else [])
    for stem in stems:
        found = [rules_dir / f"{stem}.rules.{suffix}" for suffix in ("toml", "json")
                 if os.path.lexists(rules_dir / f"{stem}.rules.{suffix}")]
        if len(found) > 1:
            raise RulesUnavailable(f"{rules_dir}: both {found[0].name} and {found[1].name}; keep one")
        if found:
            rules.add(read_rule_file(found[0]))
    return rules


# --- rules derived from what sandbox-ai knows ------------------------------------------------------

PUBLIC_GIT_HOSTS = {"github.com", "gitlab.com", "codeberg.org", "bitbucket.org", "gitea.com", "git.sr.ht",
                    "ssh.dev.azure.com", "dev.azure.com", "huggingface.co"}
PRIVATE_SUFFIXES = (".local", ".lan", ".internal", ".intranet", ".corp", ".home", ".localdomain", ".home.arpa",
                    ".test", ".localhost")
GENERIC_HOSTNAMES = {"localhost", "linux", "arch", "archlinux", "debian", "ubuntu", "fedora", "nixos", "manjaro",
                     "kali", "mint", "pop-os", "raspberrypi", "desktop", "laptop", "host", "server", "workstation",
                     "computer", "pc", "toolbox", "container", "sandbox"}
GENERIC_USERS = {"git", "oauth2", "oauth", "x-access-token", "x-token-auth", "token", "user", "admin", "root",
                 "api", "bot", "ci", "gitea", "forgejo", "gitlab", "github", "pat", "private-token"}


DOCUMENTATION = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24",
                                                  "2001:db8::/32")]


def host_kind(host):
    """"loopback", "private", "public" (a known Git host) or "custom" for a Git server's host name."""
    host = host.lower().strip("[]").rstrip(".")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
        return "loopback"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        if address.is_loopback:
            return "loopback"
        return "private" if address.is_private or address.is_link_local else "custom"
    if host in PUBLIC_GIT_HOSTS:
        return "public"
    if "." not in host or host.endswith(PRIVATE_SUFFIXES):
        return "private"
    return "custom"


def _word(text, case=True):
    """TEXT as a whole word: not part of a longer name, path segment or number."""
    body = re.escape(text)
    if not case:
        body = f"(?i:{body})"
    return rf"(?<![A-Za-z0-9_.-]){body}(?![A-Za-z0-9_-])"


def _address(text):
    return rf"(?<![0-9A-Za-z.:]){re.escape(text)}(?![0-9A-Za-z]|\.[0-9]|:[0-9A-Fa-f]*:)"


def host_context():
    """What the host itself tells about you: HOME, git e-mail address and host name."""
    homes = []
    for home in (str(Path.home()), os.path.realpath(Path.home())):
        if home not in homes and home.count("/") >= 2:
            homes.append(home)
    return {"homes": homes, "email": host_git_value("user.email"), "hostname": socket.gethostname(),
            "addresses": [], "servers": [], "tokens": []}


def host_git_value(key):
    """KEY from the host's global git configuration, or None."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        result = subprocess.run(["git", "config", "--global", "--get", key], capture_output=True, text=True,
                                timeout=10, stdin=subprocess.DEVNULL, cwd=Path.home(), env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    value = result.stdout.strip() if result.returncode == 0 else ""
    return value or None


def derived_rules(context):
    """Rules for what CONTEXT (see host_context) names as yours. Tokens are matched literally and never shown."""
    rules = Rules(sources=["derived"])

    def add(id_, regex, severity, reason, secret=False):
        rules.patterns.append(Pattern(id_, re.compile(regex), severity, reason, secret))

    for home in context.get("homes", []):
        add("host-home", re.escape(home) + r"(?![A-Za-z0-9._-])", BLOCK,
            "your host HOME: it names your account and the layout of your machine")
    email = context.get("email") or ""
    if "@" in email and "noreply" not in email.lower():
        add("git-email", f"(?i:{re.escape(email)})", WARN,
            "your git e-mail address; on GitHub, a noreply address keeps it private")
    hostname = (context.get("hostname") or "").lower()
    if len(hostname) >= 4 and hostname not in GENERIC_HOSTNAMES and re.fullmatch(r"[a-z0-9.-]+", hostname):
        add("host-name", _word(hostname, case=False), WARN, "the name of your machine")
    for value in dict.fromkeys(context.get("addresses", [])):
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            continue
        if (address.is_private or address.is_link_local) and not address.is_loopback \
                and not any(address in network for network in DOCUMENTATION):
            add("private-address", _address(str(address)), BLOCK, "a host on your private network (--allow-tcp)")
    for server in context.get("servers", []):
        host, port, user = str(server.get("host") or ""), server.get("port"), server.get("user")
        kind = host_kind(host) if host else "public"
        if kind == "public":
            continue  # an account on a public host is a public identity
        if kind == "loopback" and port:
            add("own-git-server", rf"(?:localhost|127\.0\.0\.1|\[::1\]):{int(port)}(?![0-9])", WARN,
                "your own Git server on this machine")
        elif kind in ("private", "custom"):
            add("own-git-server", _word(host.lower(), case=False), BLOCK if kind == "private" else WARN,
                f"your own Git server {host}")
        if user and len(user) >= 3 and user.lower() not in GENERIC_USERS:
            add("own-git-account", _word(user, case=False), BLOCK, f"your account name on your Git server {host}")
    for token in dict.fromkeys(context.get("tokens", [])):
        if len(token) >= 8:
            add("own-token", re.escape(token), BLOCK, "one of your Git tokens or passwords", secret=True)
    return rules


def private_hosts(context):
    """Hosts of your own Git servers: a push there is not a publication."""
    return sorted({str(s["host"]).lower() for s in context.get("servers", [])
                   if s.get("host") and host_kind(str(s["host"])) != "public"})


def rules_document(rules):
    """RULES as a JSON-able document (for the hooks in the sandbox); secrets stay marked."""
    return {"pattern": [{"id": p.id, "regex": p.regex.pattern, "severity": p.severity, "reason": p.reason,
                         "secret": p.secret} for p in rules.patterns],
            "allow": [{"id": a.id, "regex": a.regex.pattern, "reason": a.reason,
                       **({"path_glob": a.path_glob} if a.path_glob else {})} for a in rules.allows]}


# --- remotes ---------------------------------------------------------------------------------------

def remote_host(url):
    """Host of a Git remote URL, or None for a local path or file:// URL."""
    url = url.strip()
    if "://" in url:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme == "file":
            return None
        try:
            return parsed.hostname
        except ValueError:
            return None
    # scp-like syntax: [user@]host:path, where host has no slash
    match = re.fullmatch(r"(?:[^@/]+@)?(\[[^\]]+\]|[^:/]+):(?!//).*", url)
    if match and not url.startswith(("/", ".")):
        return match[1].strip("[]")
    return None


def remote_is_public(url, own_hosts=()):
    """A remote outside this machine, your private network and your own Git servers."""
    host = remote_host(url)
    if not host:
        return False
    host = host.lower()
    if host in {h.lower() for h in own_hosts}:
        return False
    return host_kind(host) in ("public", "custom")


# --- git -------------------------------------------------------------------------------------------

class Git:
    """Git plumbing for one repository. On the host (HOST=True) the environment carries no GIT_* variable
    and no command starts a program the repository's configuration names."""

    def __init__(self, repo, host=True):
        self.repo, self.host = Path(os.path.abspath(repo)), host

    def command(self):
        """(git command prefix, environment) for this repository."""
        env = dict(os.environ)
        if self.host:
            env = {k: v for k, v in env.items() if not k.startswith("GIT_")}
        # Replacement objects and grafts would let the repository show the check other commits than a push
        # sends. No transport at all: a missing object must never make Git fetch it (partial clones run the
        # remote's configured upload-pack command, a program the repository names).
        env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C", "GIT_GRAFT_FILE": os.devnull,
                    "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "sandbox-ai-none"})
        command = ["git", "--no-pager", "--no-replace-objects", "-c", "core.fsmonitor=false",
                   "-c", "core.hooksPath=/dev/null", "-c", "protocol.allow=never",
                   "-c", "core.alternateRefsCommand=", "-c", "core.sshCommand=false"]
        if self.host:
            command += ["-C", str(self.repo), "--work-tree", str(self.repo)]
        return command, env

    def __call__(self, *args, data=None, check=True):
        command, env = self.command()
        try:
            result = subprocess.run([*command, *args], input=data, capture_output=True, env=env,
                                    timeout=GIT_TIMEOUT, stdin=None if data is not None else subprocess.DEVNULL)
        except FileNotFoundError:
            raise RulesUnavailable("git is not installed") from None
        except subprocess.TimeoutExpired:
            raise RulesUnavailable(f"{self.repo}: git {args[0]} took longer than {GIT_TIMEOUT} s") from None
        if check and result.returncode != 0:
            message = result.stderr.decode(errors="replace").strip().splitlines()
            raise RulesUnavailable(f"{self.repo}: git {args[0]} failed: {message[-1] if message else result.returncode}")
        return result

    def out(self, *args, **kwargs):
        return self(*args, **kwargs).stdout


def is_repository(path):
    return os.path.lexists(Path(path) / ".git")


def remotes(git):
    """{name: [url, ...]} from the repository's configuration (url and pushurl)."""
    result = git("config", "-z", "--get-regexp", r"^remote\..*\.(url|pushurl)$", check=False)
    found = {}
    for entry in result.stdout.decode(errors="replace").split("\0"):
        key, _, value = entry.partition("\n")
        if key.startswith("remote.") and value:
            found.setdefault(key[len("remote."):].rsplit(".", 1)[0], []).append(value)
    return found


def object_hash(git):
    result = git("rev-parse", "--show-object-format", check=False)
    return hashlib.sha256 if result.stdout.strip() == b"sha256" else hashlib.sha1


def blob_id(data, hasher):
    return hasher(b"blob %d\0" % len(data) + data).hexdigest()


def tree_entries(git, *args):
    """{path: (mode, object id)} from ls-files -s (stage 0) or ls-tree -r."""
    entries = {}
    for record in git.out(*args).split(b"\0"):
        if not record:
            continue
        meta, _, path = record.partition(b"\t")
        fields = meta.split()
        if args[0] == "ls-files":
            mode, oid, stage = fields
            if stage != b"0":
                continue
        else:
            mode, _, oid = fields
        entries[path.decode(errors="surrogateescape")] = (mode.decode(), oid.decode())
    return entries


def commits(git, revisions):
    """Commit ids of REVISIONS (rev-list arguments), newest first; (ids, truncated)."""
    # Commit ids on stdin (^id for excluded ones): a remote with tens of thousands of refs would not fit on a
    # command line. Options such as --remotes stay there, wrapped in --not when they exclude.
    options, ids_in, excluded = [], [], False
    for revision in revisions:
        if revision == "--not":
            excluded = not excluded
        elif revision.startswith("-"):
            options += ["--not", revision, "--not"] if excluded else [revision]
        else:
            ids_in.append(("^" if excluded else "") + revision)
    ids = git.out("rev-list", f"--max-count={COMMITS_LIMIT + 1}", *options, "--stdin",
                  data="".join(f"{r}\n" for r in ids_in).encode()).decode().split()
    return ids[:COMMITS_LIMIT], len(ids) > COMMITS_LIMIT


def commit_metadata(git, ids):
    """[(id, author, committer, message)] of IDS."""
    if not ids:
        return []
    raw = git.out("log", "--no-walk=unsorted", "--stdin", "--no-show-signature",
                  "--format=%H%x00%an <%ae>%x00%cn <%ce>%x00%B%x00", data="\n".join(ids).encode() + b"\n")
    fields = raw.decode(errors="replace").split("\0")
    return [(fields[i].strip(), fields[i + 1], fields[i + 2], fields[i + 3])
            for i in range(0, len(fields) - 3, 4)]


def lines_of(contents, oid):
    """The lines of blob OID in CONTENTS, as scan_text's KNOWN."""
    text = decode(contents.get(oid, b"")) if oid else None
    return frozenset(text.split("\n")) if text else frozenset()


def changed_blobs(git, ids):
    """[(blob id, previous blob id or None, path, commit id)] that the commits IDS add or change (merges
    against each parent, so that what a merge itself brings in is seen; no submodules)."""
    if not ids:
        return []
    raw = git.out("diff-tree", "--stdin", "-r", "-m", "-z", "--root", "--no-renames",
                  data="\n".join(ids).encode() + b"\n")
    tokens, found, current, index = raw.split(b"\0"), [], None, 0
    while index < len(tokens):
        token = tokens[index]
        if token.startswith(b":"):
            fields = token[1:].split()
            path = tokens[index + 1].decode(errors="surrogateescape") if index + 1 < len(tokens) else ""
            index += 2
            if len(fields) >= 5 and fields[4][:1] in (b"A", b"M", b"T") and fields[1] != b"160000":
                before = None if ZERO.fullmatch(fields[2].decode()) or fields[0] == b"160000" else fields[2].decode()
                found.append((fields[3].decode(), before, path, current))
            continue
        if token.strip():
            current = token.strip().decode()
        index += 1
    return found


def read_blobs(git, ids, budget, limit=None):
    """{blob id: bytes} for IDS up to LIMIT (default FILE_LIMIT) each; (contents, skipped ids). BUDGET is a
    [bytes left] list. A larger blob that starts like binary data is given as its start only."""
    limit = FILE_LIMIT if limit is None else limit
    ids = list(dict.fromkeys(ids))
    if not ids:
        return {}, []
    sizes = {}
    for line in git.out("cat-file", "--batch-check", data="\n".join(ids).encode() + b"\n").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] == b"blob":
            sizes[parts[0].decode()] = int(parts[2])
    wanted, skipped, contents = [], [], {}
    for oid in ids:
        size = sizes.get(oid)
        if size is None:
            continue
        if size > limit or size > budget[0]:
            head = blob_head(git, oid)
            if b"\0" in head:
                contents[oid] = head  # binary: nothing to read in it (decode() skips it)
            else:
                skipped.append(oid)
            continue
        budget[0] -= size
        wanted.append(oid)
    if wanted:
        raw, position = git.out("cat-file", "--batch", data="\n".join(wanted).encode() + b"\n"), 0
        while position < len(raw):
            end = raw.index(b"\n", position)
            header = raw[position:end].split()
            size = int(header[2])
            contents[header[0].decode()] = raw[end + 1:end + 1 + size]
            position = end + 1 + size + 1
    return contents, skipped


def blob_head(git, oid, size=8000):
    """The first SIZE bytes of blob OID (enough to tell binary from text, as Git does), without reading
    the rest of a large blob."""
    command, env = git.command()
    try:
        process = subprocess.Popen([*command, "cat-file", "blob", oid], stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=env)
    except FileNotFoundError:
        raise RulesUnavailable("git is not installed") from None
    timer = threading.Timer(GIT_TIMEOUT, process.kill)  # an object swapped for a FIFO must not hang the check
    timer.start()
    try:
        head = process.stdout.read(size)
    finally:
        timer.cancel()
        process.kill()
        process.wait()
    return head


DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


class OpenFolders:
    """The folders below ROOT_FD opened so far (each by its name from the one above, never through a link), so that
    the many files of one folder cost one opening of its way, not one each. At most LIMIT stay open."""
    LIMIT = 64

    def __init__(self, root_fd):
        self.root, self.open = root_fd, {}

    def get(self, parts):
        """The descriptor of the folder PARTS ([names]) below the root, or None below a symlink or when missing.
        The caller does not close it."""
        if not parts:
            return self.root
        key = "/".join(parts)
        found = self.open.get(key)
        if found is not None:
            return found
        above = self.get(parts[:-1])
        if above is None:
            return None
        try:
            found = os.open(parts[-1], DIR_FLAGS, dir_fd=above)
        except OSError:
            return None
        if len(self.open) >= self.LIMIT:
            self.close()
        self.open[key] = found
        return found

    def close(self):
        for fd in self.open.values():
            with contextlib.suppress(OSError):
                os.close(fd)
        self.open = {}


def read_in(root_fd, relative, limit, folders=None):
    """(bytes, None) of the regular file ROOT/RELATIVE, else (None, why); no component is followed as a symlink,
    so a link the agent planted cannot lead out of the workspace. FOLDERS (OpenFolders of ROOT_FD): the folders
    of earlier files stay open for the next ones."""
    parts = relative.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None, "invalid path"
    own = folders is None
    folders = OpenFolders(root_fd) if own else folders
    try:
        fd = folders.get(parts[:-1])
        if fd is None:
            return None, "below a symlink or missing"
        try:
            file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0),
                              dir_fd=fd)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                return None, "symlink"
            return None, "missing" if exc.errno == errno.ENOENT else exc.strerror
        with os.fdopen(file_fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                return None, "not a regular file"
            if info.st_size > limit:
                return None, "too large"
            return stream.read(limit + 1), None
    finally:
        if own:
            folders.close()


# --- scanning --------------------------------------------------------------------------------------

class Finding(Frozen):
    FIELDS = ("where", "path", "pattern", "line")

    def __init__(self, where, path, pattern, line):
        self.set_fields(where=where, path=path, pattern=pattern, line=line)

    def render(self, rules):
        return f"{self.where} [{self.pattern.id}] {self.pattern.severity}: {self.pattern.reason} | " \
               f"{shown(self.line, rules)}"


def shown(line, rules):
    """LINE as it may be printed: every secret match masked, control characters dropped, shortened."""
    for pattern in rules.patterns:
        if pattern.secret:
            line = pattern.regex.sub(f"[{pattern.id}]", line)
    line = _HIDDEN.sub(lambda m: "".join(f"\\u{ord(c):04x}" if ord(c) <= 0xFFFF else f"\\U{ord(c):08x}"
                                         for c in m.group()), line)
    line = "".join(c if c.isprintable() else " " for c in line.strip())
    return line if len(line) <= TEXT_WIDTH else line[:TEXT_WIDTH - 1] + "…"


def decode(data):
    """Text of DATA, or None for a binary file."""
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


def scan_text(text, rules, path, where, known=frozenset()):
    """Findings in TEXT; WHERE(line number) names the place. Lines in KNOWN, those of the version before,
    are skipped: they are published already, or reported where that version is checked."""
    findings = []
    # The allows of this PATH (their path_glob is asked once, not for every line): Allow.covers' answers.
    allows = [allow.regex.search for allow in rules.allows
              if not allow.path_glob or fnmatch.fnmatch(path, allow.path_glob)]
    for number, line in enumerate(text.split("\n"), 1):
        if not line or line in known:
            continue
        line = line[:-1] if line.endswith("\r") else line  # (a CRLF file: a rule's $ holds at the line's end there too)
        if not line or any(search(line) for search in allows):
            continue
        for pattern in rules.patterns:
            if pattern.regex.search(line):
                findings.append(Finding(where(number), path, pattern, line))
    return findings


class Report(Record):
    FIELDS, HIDDEN = ("repo", "findings", "notes", "scanned", "_seen"), ("_seen",)

    def __init__(self, repo, findings=None, notes=None, scanned=0, _seen=None):
        self.repo = repo
        self.findings = [] if findings is None else findings
        self.notes = [] if notes is None else notes
        self.scanned = scanned
        self._seen = set() if _seen is None else _seen

    def add(self, findings):
        for finding in findings:
            key = (finding.path, finding.pattern.id, finding.line.strip())
            if key not in self._seen:
                self._seen.add(key)
                self.findings.append(finding)

    @property
    def blocking(self):
        return [f for f in self.findings if f.pattern.severity == BLOCK]


def scan_commits(git, rules, revisions, report, budget, limit=None):
    """Author, committer, message and changed files of the commits REVISIONS selects."""
    limit = FILE_LIMIT if limit is None else limit
    ids, truncated = commits(git, revisions)
    if truncated:
        report.notes.append(f"only the newest {COMMITS_LIMIT} commits were checked")
    for oid, author, committer, message in commit_metadata(git, ids):
        short = oid[:10]
        labels = {1: f"commit {short} author", 2: f"commit {short} committer"}
        text = f"{author}\n{committer}\n{message}"
        report.add(scan_text(text, rules, "", lambda n, s=short, l=labels: l.get(n, f"commit {s} message")))
    if ids:
        # Header lines beyond author and committer (extra headers, mergetag, gpgsig) are published too.
        raw = git.out("cat-file", "--batch", data="".join(f"{oid}\n" for oid in ids).encode())
        position = 0
        while position < len(raw):
            end = raw.index(b"\n", position)
            oid, _, size = raw[position:end].decode().split()
            body = raw[end + 1:end + 1 + int(size)]
            position = end + 1 + int(size) + 1
            headers = body.split(b"\n\n", 1)[0].decode("utf-8", "replace").splitlines()
            extra = [line for line in headers if not line.startswith(("tree ", "parent ", "author ", "committer "))]
            if extra:
                report.add(scan_text("\n".join(extra), rules, "", lambda n, s=oid[:10]: f"commit {s} header"))
    changes = changed_blobs(git, ids)
    names = sorted({(path, commit) for _, _, path, commit in changes})
    for path, commit in names:
        report.add(scan_text(path, rules, path, lambda n, c=commit[:10], p=path: f"file name {p} (commit {c})"))
        report.add(trusted_path(path, f"file name {path} (commit {commit[:10]})"))
    contents, skipped = read_blobs(git, [oid for change in changes for oid in change[:2] if oid], budget, limit)
    seen = set()
    for oid, before, path, commit in changes:
        # Once per path, not once per content: an allow limited to paths (the built-in kit's, a rule file's
        # path_glob) covered the same lines at every other path the same content was pushed to, when the allowed path
        # came first (review 2026-12-02 r5-2).
        if (oid, before, path) in seen:
            continue
        seen.add((oid, before, path))
        if oid in skipped:
            report.notes.append(f"{path} (commit {commit[:10]}) not checked: larger than {limit >> 20} MiB "
                                "or over the size budget")
            continue
        text = decode(contents.get(oid, b""))
        if text is None:
            continue
        report.scanned += 1
        report.add(scan_text(text, rules, path, lambda n, p=path, c=commit[:10]: f"{p}:{n} (commit {c})",
                             lines_of(contents, before)))
    return ids


def staged_changes(git):
    """{path: (blob id in the index, blob id in HEAD or None)} of what the next commit changes."""
    has_head = git("rev-parse", "--verify", "-q", "HEAD^{commit}", check=False).returncode == 0
    index = tree_entries(git, "ls-files", "-s", "-z")
    head = tree_entries(git, "ls-tree", "-r", "-z", "--full-tree", "HEAD") if has_head else {}
    return index, {path: (oid, head[path][1] if path in head and head[path][0] != "160000" else None)
                   for path, (mode, oid) in index.items()
                   if mode != "160000" and head.get(path, (None, None))[1] != oid}


def scan_staged(git, rules, report, budget, label=" (staged)"):
    index, staged = staged_changes(git)
    contents, skipped = read_blobs(git, [oid for pair in staged.values() for oid in pair if oid], budget)
    for path, (oid, before) in staged.items():
        if oid is not None and oid != before:
            report.add(trusted_path(path, f"file name {path}{label}"))
        text = decode(contents.get(oid, b"")) if oid not in skipped else None
        if text is not None:
            report.scanned += 1
            report.add(scan_text(text, rules, path, lambda n, p=path: f"{p}:{n}{label}", lines_of(contents, before)))
    return index


def scan_repository(repo, rules, everything=False):
    """What the next push of REPO would publish, on the host (see the module docstring).
    EVERYTHING: every tracked and untracked file of the work tree, whatever changed."""
    repo = Path(repo)
    git = Git(repo)
    if not is_repository(repo):
        raise RulesUnavailable(f"{repo} is not a Git repository")
    git("rev-parse", "--git-dir")
    report, budget = Report(str(repo)), [TOTAL_LIMIT]
    scan_commits(git, rules, ["--branches", "--not", "--remotes"], report, budget)
    index = scan_staged(git, rules, report, budget)
    hasher = object_hash(git)
    untracked = [p for p in git.out("ls-files", "-z", "-o", "--exclude-standard").decode(
        errors="surrogateescape").split("\0") if p]
    candidates = [(path, index[path][1]) for path in index if index[path][0] not in ("160000", "120000")]
    candidates += [(path, None) for path in untracked]
    if len(candidates) > FILES_LIMIT:
        report.notes.append(f"only {FILES_LIMIT} of {len(candidates)} work tree files were checked")
    changed = []
    root = os.open(repo, DIR_FLAGS)
    folders = OpenFolders(root)
    try:
        for path, oid in candidates[:FILES_LIMIT]:
            if budget[0] <= 0:
                report.notes.append("size budget used up; the rest of the work tree was not checked")
                break
            data, why = read_in(root, path, FILE_LIMIT, folders)
            if data is None:
                if why == "too large":
                    report.notes.append(f"{path} not checked: larger than {FILE_LIMIT >> 20} MiB")
                continue
            budget[0] -= len(data)
            if oid is not None and not everything and blob_id(data, hasher) == oid:
                continue  # as in the index: covered by the commits and the staged changes
            changed.append((path, oid, data))
    finally:
        folders.close()
        os.close(root)
    # A changed file is checked for what is new against its version in the index.
    contents = {} if everything else read_blobs(git, [oid for _, oid, _ in changed if oid], budget)[0]
    for path, oid, data in changed:
        text = decode(data)
        if text is None:
            continue
        report.scanned += 1
        label = "untracked" if oid is None else "not staged"
        report.add(trusted_path(path, f"file name {path} ({label})"))
        report.add(scan_text(text, rules, path, lambda n, p=path, l=label: f"{p}:{n} ({l})",
                             lines_of(contents, oid)))
    return report


def format_report(report, rules, limit=SHOWN):
    lines = [finding.render(rules) for finding in report.findings[:limit]]
    if len(report.findings) > limit:
        lines.append(f"... and {len(report.findings) - limit} more")
    return lines + [f"note: {note}" for note in report.notes[:limit]]


def summary(report):
    blocking = len(report.blocking)
    warnings = len(report.findings) - blocking
    return f"{blocking} blocking, {warnings} warning(s)"


# --- after a run (called by the launcher) ----------------------------------------------------------

def check_after_run(workspaces, rules_for, own_hosts, mode, out):
    """Report findings of every Git workspace in WORKSPACES ([(host path, project name)]); MODE "public"
    checks only workspaces with a public remote, "always" every one. RULES_FOR(project) gives the rules.
    OUT(line) prints. Never raises: a failed check is reported, the run's exit status is kept."""
    for path, project in workspaces:
        try:
            if not is_repository(path):
                continue
            git = Git(path)
            public = [url for urls in remotes(git).values() for url in urls if remote_is_public(url, own_hosts)]
            if mode == "public" and not public:
                continue
            rules = rules_for(project)
            report = scan_repository(path, rules)
            if not report.findings:
                continue
            target = f" (remote {remote_host(public[0])})" if public else ""
            out(f"{path}{target}: {summary(report)} in what the next push would publish:")
            for line in format_report(report, rules):
                out(f"  {line}")
            out(f"check again with: sandbox-ai privacy-check {path}")
        except Exception as exc:  # noqa: BLE001 - whatever the agent left in the repository
            out(f"{path}: could not check: {exc}")


# --- hooks in the sandbox --------------------------------------------------------------------------

HOOK_NAMES = ("pre-commit", "pre-push")
HOOK_SCRIPT = """#!/bin/sh
# sandbox-ai privacy check; afterwards the repository's own {name} hook runs, if there is one.
exec python3 -I {engine} hook {name} "$@"
"""


def write_hooks(directory, engine_path, rules, own_hosts):
    """DIRECTORY/{privacy.py, hook.json, hooks/pre-commit, hooks/pre-push} for the sandbox, which sees
    DIRECTORY as ENGINE_PATH's parent."""
    hooks = directory / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    (directory / "privacy.py").write_bytes(Path(__file__).read_bytes())
    (directory / "hook.json").write_text(json.dumps({"rules": rules_document(rules), "own_hosts": own_hosts}))
    for name in HOOK_NAMES:
        script = hooks / name
        script.write_text(HOOK_SCRIPT.format(name=name, engine=engine_path))
        script.chmod(0o755)
    for path in (directory / "privacy.py", directory / "hook.json"):
        path.chmod(0o644)
    for path in (directory, hooks):
        path.chmod(0o755)


def own_hook(git, name):
    """The repository's own hook NAME (core.hooksPath of the repository or the user, else .git/hooks)."""
    configured = None
    for scope in ("--local", "--global"):
        result = git("config", scope, "--get", "core.hooksPath", check=False)
        if result.returncode == 0 and result.stdout.strip():
            configured = result.stdout.decode().strip()
            break
    if configured:
        directory = Path(os.path.expanduser(configured))
        if not directory.is_absolute():
            directory = Path(git.out("rev-parse", "--show-toplevel").decode().strip()) / directory
    else:
        # Not --git-path hooks: that answers with core.hooksPath, which is ours in the sandbox.
        directory = Path(git.out("rev-parse", "--git-common-dir").decode().strip()) / "hooks"
    hook = directory / name
    if hook.resolve().parent == HERE / "hooks":
        return None
    return hook if hook.is_file() and os.access(hook, os.X_OK) else None


def run_hook(name, args, stdin=sys.stdin.buffer, err=sys.stderr):
    """The hook NAME in the sandbox: pre-commit warns, pre-push to a public remote refuses blocking findings."""
    git = Git(".", host=False)
    data = stdin.read() if name == "pre-push" else b""
    try:
        config = json.loads((HERE / "hook.json").read_text())
        rules = builtin_rules().add(parse_rules(config["rules"], "derived"))
        status = (check_staged if name == "pre-commit" else check_push)(git, rules, args, data, config, err)
    except Exception as exc:  # noqa: BLE001 - a check that cannot run must not wave a push through
        print(f"sandbox-ai privacy: the check failed: {exc}", file=err)
        status = 1 if name == "pre-push" and args[1:2] and remote_is_public(args[1]) else 0
    if status:
        return status
    hook = own_hook(git, name)
    if hook is None:
        return 0
    return subprocess.run([str(hook), *args], input=data).returncode


def check_staged(git, rules, args, data, config, err):
    report = Report(".")
    scan_staged(git, rules, report, [TOTAL_LIMIT], label="")
    if report.findings:
        print("sandbox-ai privacy: the staged changes hold what should not become public:", file=err)
        for line in format_report(report, rules):
            print(f"  {line}", file=err)
        print("The commit goes ahead; a push of it to a public remote will be refused. Remove these, or ask "
              "the user whether they are meant to be published.", file=err)
    return 0


def check_push(git, rules, args, data, config, err):
    url = args[1] if len(args) > 1 else ""
    if not remote_is_public(url, config.get("own_hosts", [])):
        return 0
    local, remote = [], []
    for line in data.decode(errors="replace").splitlines():
        fields = line.split()
        if len(fields) != 4 or ZERO.fullmatch(fields[1]):
            continue  # a deletion publishes nothing
        local.append(fields[1])
        if not ZERO.fullmatch(fields[3]) and git("cat-file", "-e", f"{fields[3]}^{{commit}}",
                                                 check=False).returncode == 0:
            remote.append(fields[3])
    if not local:
        return 0
    report = Report(".")
    scan_commits(git, rules, [*local, "--not", "--remotes", *remote], report, [TOTAL_LIMIT])
    if not report.findings:
        return 0
    blocking = bool(report.blocking)
    print(f"sandbox-ai privacy: this push to {remote_host(url)} would publish "
          f"{'what must stay private' if blocking else 'what may be private'}:", file=err)
    for line in format_report(report, rules):
        print(f"  {line}", file=err)
    if blocking:
        print("Push refused. Remove these from the commits (rewrite them before pushing), or ask the user "
              "whether they are meant to be published.", file=err)
        return 1
    return 0


# --- push check in the sandbox's connection proxy --------------------------------------------------
#
# The proxy sees every Git push over HTTP(S), also one that skips the hooks (--no-verify, another
# core.hooksPath). It sends the push's ref updates here; this process finds the pushed commits in the
# workspaces and checks what the remote does not have yet. Whatever cannot be checked is refused.

CANARY_PREFIX = "canary-"


def canary_rules(config):
    """Rules for the canary tokens of the run (push.json "canaries": [{"id", "tokens"}], the launcher's canary.py),
    matched literally and never shown."""
    rules = Rules(sources=["canaries"])
    for entry in config.get("canaries") or []:
        for token in entry.get("tokens", []) if isinstance(entry, dict) else []:
            if isinstance(token, str) and len(token) >= 8:
                rules.patterns.append(Pattern(f"{CANARY_PREFIX}{entry.get('id')}", re.compile(re.escape(token)), BLOCK,
                                              "a canary token: a decoy credential sandbox-ai planted for this run",
                                              secret=True))
    return rules


def push_verdict(config, request):
    """{"ok": bool, "message": str} for one push: REQUEST holds the remote's "url", the "commands"
    [[old, new, ref]] and the commit ids the remote "advertised" (it has those already). The run's canary
    tokens are looked for in pushes to every remote: "canary" lists the canaries found, and such a push is
    refused unless push.json says "canary_block": false - "without_canary" then is the verdict as it would be without that
    (the proxy lets it pass where the run's canaries=report decides: canary_push_decided)."""
    url = str(request.get("url", ""))
    public = config.get("mode") == "always" or remote_is_public(url, config.get("own_hosts", []))
    if not public and not canary_rules(config).patterns:
        return {"ok": True, "message": "not a public remote"}
    verdict = push_findings(config, request, url, public)
    verdict = with_push_options(config, request, url, public, verdict)
    canaries = verdict.pop("canaries", [])
    if not canaries:
        return verdict
    if config.get("canary_block", True) is not False:
        return {"ok": False, "canary": canaries, "message": f"this push to {remote_host(url)} carries canary tokens "
                "(decoy credentials planted in this sandbox: " + ", ".join(canaries) + "); it is refused",
                "without_canary": {**verdict, "canary": canaries}}
    return {**verdict, "canary": canaries}


PUSH_OPTIONS_LIMIT = 100  # push options (git push -o) one push may carry; a push with more is refused


def with_push_options(config, request, url, public, verdict):
    """VERDICT of the commits with the push options (git push -o) checked as well: a forge publishes them (GitLab's
    merge_request.title and .description). For a public remote they meet the built-in privacy rules, for every
    remote the run's canaries. More than PUSH_OPTIONS_LIMIT options are refused, not checked in part."""
    options = [str(option) for option in request.get("push_options") or [] if isinstance(option, str)]
    if not options:
        return verdict
    if len(options) > PUSH_OPTIONS_LIMIT:
        return {"ok": False, "canaries": verdict.get("canaries", []), "message":
                f"this push to {remote_host(url)} has {len(options)} push options (git push -o); the privacy check "
                f"reads at most {PUSH_OPTIONS_LIMIT}, so it is refused. Push with fewer options."}
    rules = (builtin_rules() if public else Rules()).add(canary_rules(config))
    report = Report("push options")
    report.add(scan_text("\n".join(options), rules, "", lambda number: f"push option {number}"))
    found = [f for f in report.findings if f.pattern.id.startswith(CANARY_PREFIX)]
    canaries = sorted(set(verdict.get("canaries", [])) | {f.pattern.id[len(CANARY_PREFIX):] for f in found})
    report.findings = [f for f in report.findings if f not in found]
    verdict = {**verdict, "canaries": canaries}
    if not public or not report.findings:
        return verdict
    lines = [f"push options: {line}" for line in format_report(report, rules)]
    options_rules = {finding.pattern.id for finding in report.findings}
    if report.blocking:
        return {"ok": False, "blocking": True, "canaries": canaries, "message": "\n".join(
            [f"this push to {remote_host(url)} would publish what must stay private in its push options:", *lines,
             "Leave these out of git push -o, or ask the user whether they are meant to be published."])}
    message = verdict.get("message", "")
    return {**verdict, "warnings": True,
            "rules": sorted(set(verdict.get("rules", ())) | options_rules),
            "message": "\n".join(([] if message in ("clean", "") else [message]) + lines)}


def push_findings(config, request, url, public):
    """push_verdict's check of the commits: with the privacy rules for a PUBLIC remote, else the canary rules
    alone (a private remote is no publication; then only what was checked counts)."""
    updates = [(str(new), str(ref)) for old, new, ref in request.get("commands", []) if not ZERO.fullmatch(str(new))]
    if not updates:
        return {"ok": True, "message": "nothing but deletions"}
    if any(not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", new) for new, _ in updates):
        return {"ok": False, "message": "the push names commits in an unknown format"}
    advertised = [str(oid) for oid in request.get("advertised", []) if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", str(oid))]
    remaining, lines, blocking, incomplete, canaries = dict(updates), [], False, [], set()
    rules_found = set()  # the ids of the rules whose warnings are in the push (the question "Allow always" binds to them)
    for workspace in config.get("workspaces", []):
        if not remaining:
            break
        git = Git(workspace["path"])
        if not is_repository(workspace["path"]):
            continue
        found = present(git, list(remaining))
        if not found:
            continue
        rules = (builtin_rules().add(parse_rules(workspace["rules"], "derived")) if public else Rules()).add(
            canary_rules(config))
        report = Report(workspace["path"])
        known = sorted(set(present(git, advertised).values()))
        scan_commits(git, rules, [*sorted(set(found.values())), "--not", *known], report, [TOTAL_LIMIT],
                     PUSH_FILE_LIMIT)
        for oid, commit in found.items():
            tag, depth = oid, 0
            while tag != commit and depth < 32:  # annotated tags, also tags of tags: every message is published
                text = decode(git.out("cat-file", "tag", tag)) or ""
                report.add(scan_text(text, rules, "", lambda n, o=tag: f"tag {o[:10]}"))
                target = re.match(r"object ([0-9a-f]+)\ntype (\w+)", text)
                if not target or target[2] != "tag":
                    break
                tag, depth = target[1], depth + 1
            remaining.pop(oid, None)
        found = [f for f in report.findings if f.pattern.id.startswith(CANARY_PREFIX)]
        canaries |= {f.pattern.id[len(CANARY_PREFIX):] for f in found}
        report.findings = [f for f in report.findings if f not in found]
        if not public:
            continue
        if report.notes:
            # What was not read cannot be called clean.
            incomplete += [f"{workspace['path']}: {note}" for note in report.notes]
        if report.findings:
            blocking |= bool(report.blocking)
            rules_found |= {finding.pattern.id for finding in report.findings}
            lines += [f"{workspace['path']}: {line}" for line in format_report(report, rules)]
    if not public:
        return {"ok": True, "message": "not a public remote", "canaries": sorted(canaries)}
    if remaining:
        refs = ", ".join(sorted(set(remaining.values())))
        return {"ok": False, "message": f"the commits for {refs} are in no workspace, so they cannot be checked; "
                                        "push from /work or /workspaces/NAME", "canaries": sorted(canaries)}
    if incomplete and not blocking:
        return {"ok": False, "message": "\n".join(["this push cannot be checked completely, so it is refused:",
                                                   *incomplete, "Push it from the host after checking it with "
                                                   "`sandbox-ai privacy-check`, or ask the user."]),
                "canaries": sorted(canaries)}
    if blocking:  # ("blocking": the proxy's throttle counts it, runtime.PrivacyThrottle)
        return {"ok": False, "blocking": True, "message": "\n".join([
            f"this push to {remote_host(url)} would publish what must stay private:", *lines,
            "Remove these from the commits (rewrite them), or ask the user whether they are meant to be published."]),
            "canaries": sorted(canaries)}
    return {"ok": True, "message": "\n".join(lines) if lines else "clean", "warnings": bool(lines),
            "canaries": sorted(canaries), **({"rules": sorted(rules_found)} if lines and rules_found else {})}


def present(git, oids):
    """{oid: commit id} of the OIDS this repository has, annotated tags peeled to their commit."""
    if not oids:
        return {}
    data = "".join(f"{oid}^{{commit}}\n" for oid in oids).encode()
    answer = git.out("cat-file", "--batch-check=%(objectname) %(objecttype)", data=data).decode().splitlines()
    return {oid: line.split()[0] for oid, line in zip(oids, answer) if line.endswith(" commit")}


ADDED_PUSH = "push-added.json"  # beside push.json: workspaces added during the run (sandbox-ai workspace add)
ADDED_PATH = re.compile(r"/workspaces/[^/\0]{1,255}")


def added_workspaces(config_path):
    """[{"path", "rules"}] of the workspaces added during the run, read for every push (written on the host by
    `sandbox-ai workspace add` and `remove`, never by the agent: the directory is mounted read-only and hidden).
    Anything unreadable adds nothing: their commits are then in no workspace, and the push is refused."""
    try:
        data = json.loads((Path(config_path).parent / ADDED_PUSH).read_text())
    except (OSError, ValueError, RecursionError):
        return []
    entries = data.get("workspaces") if isinstance(data, dict) else None
    return [{"path": e["path"], "rules": e["rules"]} for e in entries if isinstance(e, dict)
            and isinstance(e.get("path"), str) and ADDED_PATH.fullmatch(e["path"]) and isinstance(e.get("rules"), dict)
            ] if isinstance(entries, list) else []


# --- what is published through an API (the proxy's publish check, the agent's pre-check) ------------------------
#
# An issue, a comment, a release, a file written through the contents API, a package's README: text that is
# published without a push. The proxy takes it out of the request (runtime.publish_texts) and sends it here, to the
# process that has the rules; the answer names each finding's rule id, severity, reason and the line of the text -
# and, for the human's question alone, the line itself (masked where a rule is secret). A destination is checked
# exactly as a push to it would be (push_verdict): with mode "always" every one, else a public or custom host that is
# none of your own Git servers.

TEXT_FINDINGS = 50   # findings one answer names at most (the rest are counted)


def text_rule_sets(config):
    """[Rules] a published text is checked with: each workspace's (built-in, derived and your own for its project, as
    its pushes are), each set once; without a workspace, "publish_rules" (built-in, derived and your global rules)."""
    documents, sets = [], []
    for workspace in config.get("workspaces", []):
        document = workspace.get("rules") if isinstance(workspace, dict) else None
        if isinstance(document, dict) and document not in documents:
            documents.append(document)
    if not documents and isinstance(config.get("publish_rules"), dict):
        documents.append(config["publish_rules"])
    for document in documents:
        sets.append(parse_rules(document, "rules"))
    if not sets:
        sets.append(builtin_rules())
    return sets


def text_checked(config, host):
    """A text on its way to HOST is checked: as a push to it would be (mode "always": every host)."""
    host = str(host or "").lower().strip("[]").rstrip(".")
    return bool(host) and (config.get("mode") == "always" or remote_is_public(f"https://{host}/",
                                                                              config.get("own_hosts", [])))


def scan_texts(pieces, rule_sets):
    """Findings in PIECES ([{"label", "path", "text"}]: what a request publishes, each named by where it is in the
    request) with each of RULE_SETS (a line is found when one set finds it, with that set's allows): [{"label",
    "line", "id", "severity", "reason", "shown"}], each (label, line, id) once. Lines as scrub_guard counts them
    (str.splitlines: CR, CRLF, LF and the Unicode separators)."""
    found, seen = [], set()
    for rules in rule_sets:
        for piece in pieces:
            label, path = str(piece.get("label") or "text"), str(piece.get("path") or "")
            text = piece.get("text")
            if not isinstance(text, str):
                continue
            for number, line in enumerate(text.splitlines(), 1):
                if not line.strip() or any(allow.covers(path, line) for allow in rules.allows):
                    continue
                for pattern in rules.patterns:
                    if (label, number, pattern.id) in seen or not pattern.regex.search(line):
                        continue
                    seen.add((label, number, pattern.id))
                    found.append({"label": label, "line": number, "id": pattern.id, "severity": pattern.severity,
                                  "reason": pattern.reason, "shown": shown(line, rules)})
    return found


def text_verdict(config, request):
    """{"checked": bool, "findings": [...], "more": N} for REQUEST {"host", "texts": [pieces]} (scan_texts); "checked"
    False when the destination is one a push to would not be checked (nothing is scanned then). Without "texts" it
    answers only whether HOST is checked."""
    host = request.get("host")
    if request.get("precheck"):
        checked = True  # the agent's own question: as a public destination is checked
    else:
        checked = text_checked(config, host)
    if not checked or "texts" not in request:
        return {"checked": checked, "findings": []}
    pieces = [piece for piece in request.get("texts") or [] if isinstance(piece, dict)]
    found = scan_texts(pieces, text_rule_sets(config))
    found.sort(key=lambda f: (f["severity"] != BLOCK, f["label"], f["line"]))
    return {"checked": True, "findings": found[:TEXT_FINDINGS], **({"more": len(found) - TEXT_FINDINGS}
                                                                    if len(found) > TEXT_FINDINGS else {})}


def answer_request(config, request):
    """push_verdict for a push, text_verdict for a text ("texts", "host" or "precheck" in REQUEST)."""
    if any(key in request for key in ("texts", "host", "precheck")) and "commands" not in request:
        return text_verdict(config, request)
    return push_verdict(config, request)


def answered(config, request):
    """answer_request's answer, or the refusal of a check that could not run."""
    try:
        return answer_request(config, request)
    except Exception as exc:  # noqa: BLE001 - a check that cannot run refuses the push
        return {"ok": False, "checked": True, "error": str(exc), "message": f"the privacy check failed: {exc}"}


def ended_how(status):
    """os.waitpid's STATUS as words: "SIGKILL", "exit 3"."""
    if os.WIFSIGNALED(status):
        number = os.WTERMSIG(status)
        try:
            return signal.Signals(number).name
        except ValueError:
            return f"signal {number}"
    return f"exit {os.waitstatus_to_exitcode(status)}"


def answered_apart(config, request):
    """answered() in a child of its own: a check that is killed (the memory limit's SIGTERM, the OOM killer, both
    meet the process that reads the pushed commits) refuses this one request, and the server - which the proxy cannot
    start again - answers the next. Only a complete answer of a child that ended by itself is taken."""
    read, write = os.pipe()
    pid = os.fork()
    if pid == 0:  # the child: its answer on the pipe, then gone (os._exit: nothing of the server's is flushed)
        code = 1
        try:
            # A SIGTERM ends the check (the memory limit's): never the ignoring a parent left it (inherited across
            # fork and exec - CI 2026-12-02: the killed check answered "ok"); a handler of the server's neither.
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            os.close(read)
            with os.fdopen(write, "wb") as out:
                out.write(json.dumps(answered(config, request)).encode())
            code = 0
        finally:
            os._exit(code)
    os.close(write)
    with os.fdopen(read, "rb") as stream:
        data = stream.read()
    _, status = os.waitpid(pid, 0)
    why = None
    if os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0:
        try:
            answer = json.loads(data)
            if isinstance(answer, dict):
                return answer
        except (ValueError, RecursionError):
            pass
        why = "it gave no complete answer"
    why = why or f"it ended ({ended_how(status)}) before it answered"
    if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
        why += "; when a check keeps ending, the sandbox's memory is likely full"
    return {"ok": False, "checked": True, "error": why,
            "message": f"the privacy check of this request failed: {why}; nothing was published - try again"}


def serve(config_path, stdin=sys.stdin, stdout=sys.stdout, apart=False):
    """Answer push checks and text checks, one JSON request per line, until stdin closes. APART: each check in a
    child of its own (answered_apart), as the proxy's checker runs."""
    config = json.loads(Path(config_path).read_text())
    started = [w.get("path") for w in config.get("workspaces", [])]
    for line in stdin:
        try:
            added = [w for w in added_workspaces(config_path) if w["path"] not in started]
            config_now = dict(config, workspaces=[*config.get("workspaces", []), *added])
            request = json.loads(line)
        except Exception as exc:  # noqa: BLE001 - a check that cannot run refuses the push
            answer = {"ok": False, "checked": True, "error": str(exc),
                      "message": f"the privacy check failed: {exc}"}
        else:
            answer = (answered_apart if apart else answered)(config_now, request)
        stdout.write(json.dumps(answer) + "\n")
        stdout.flush()
    return 0


# --- command line ----------------------------------------------------------------------------------

def project_context(path, notes):
    """Host values plus those of PATH's trusted project configuration (.sandbox-ai.json)."""
    context = host_context()
    config = Path(path) / ".sandbox-ai.json"
    if not config.is_file():
        return context, None
    try:
        spec = importlib.util.spec_from_file_location("sandbox_agent_sandbox", HERE / "agent_sandbox.py")
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        agent = json.loads(config.read_text()).get("agent")
        argv = [agent, "--workspace", str(path)]
        a = launcher.parse_args(argv)
        _, document = launcher.load_project_config(a)
        if document:
            a = launcher.parse_args(launcher.merge_config(argv, a, document))
        derived = launcher.privacy_context(a)
        return derived, a.privacy_rules
    except Exception as exc:  # noqa: BLE001 - untrusted, missing variables, another layout
        notes.append(f"{config}: not used ({exc}); only the host's own values are derived")
        return context, None


def check_command(argv):
    parser = argparse.ArgumentParser(prog="sandbox-ai privacy-check",
                                     description="Show what the next push of a repository would publish that "
                                                 "should stay private.")
    parser.add_argument("paths", nargs="*", default=["."], metavar="PATH", help="Git repositories (default: .)")
    parser.add_argument("-r", "--rules-dir", type=Path, help="your own rules (default: --privacy-rules of the project, "
                                                       f"else the defaults' {DEFAULTS_KEY}, else {default_rules_dir()} "
                                                       "if it exists)")
    parser.add_argument("-p", "--project", help="name of the project rule file (default: the directory name)")
    parser.add_argument("-a", "--all", action="store_true", help="every tracked and untracked file, also unchanged ones")
    parser.add_argument("-j", "--json", action="store_true", help="findings as JSON")
    parser.add_argument("-t", "--text", metavar="FILE", help="check a text (FILE, or - for standard input) as an "
                                                             "issue or comment the agent publishes would be checked")
    args = parser.parse_args(argv)
    if args.text is not None:
        return check_text_command(args)
    status, results = EXIT_CLEAN, []
    for value in args.paths:
        path = Path(value).expanduser().resolve()
        notes = []
        try:
            context, configured = project_context(path, notes)
            rules_dir = args.rules_dir or configured or chosen_rules_dir()[0]
            rules = builtin_rules().add(derived_rules(context)).add(user_rules(rules_dir, args.project or path.name))
            report = scan_repository(path, rules, everything=args.all)
        except RulesUnavailable as exc:
            print(f"sandbox-ai privacy-check: REFUSED: {exc}", file=sys.stderr)
            status = max(status, EXIT_REFUSED)
            if args.json:  # in the JSON too: no front end may take a repository not checked for "nothing found"
                results.append({"repository": str(path), "checked": False, "refused": str(exc), "rules": [],
                                "scanned": 0, "notes": notes, "findings": []})
            continue
        report.notes[:0] = notes
        if report.blocking:
            status = max(status, EXIT_FINDINGS)
        if args.json:
            results.append({"repository": str(path), "checked": True, "refused": None, "rules": rules.sources,
                            "scanned": report.scanned,
                            "notes": report.notes,
                            "findings": [{"where": f.where, "path": f.path, "id": f.pattern.id,
                                          "severity": f.pattern.severity, "reason": f.pattern.reason,
                                          "line": shown(f.line, rules)} for f in report.findings]})
            continue
        print(f"{path}: {summary(report)} (rules: {', '.join(rules.sources)}; {report.scanned} file(s) checked)")
        for line in format_report(report, rules, limit=len(report.findings)):
            print(f"  {line}")
    if args.json:
        print(json.dumps(results, indent=2))
    return status


TEXT_FILE_LIMIT = 4 << 20  # bytes of a text `privacy-check --text` reads


def text_findings_lines(findings):
    """FINDINGS (scan_texts) as the pre-check prints them: "LINE: [ID] severity: reason" (no matched text)."""
    return [f"{f['line']}: [{f['id']}] {f['severity']}: {f['reason']}" for f in findings]


def check_text_command(args):
    """privacy-check --text FILE|-: the text checked as a published one is (scan_texts), with the built-in, derived and
    your own rules (global, and --project's or the current directory's project file). Exit codes as for repositories;
    the human's view shows each matching line too (masked where a rule is secret)."""
    try:
        if args.text == "-":
            data = sys.stdin.buffer.read(TEXT_FILE_LIMIT + 1)
        else:
            with open(Path(args.text).expanduser(), "rb") as stream:
                data = stream.read(TEXT_FILE_LIMIT + 1)
        if len(data) > TEXT_FILE_LIMIT:
            raise RulesUnavailable(f"the text is larger than {TEXT_FILE_LIMIT >> 20} MiB")
        cwd = Path.cwd()
        context, configured = project_context(cwd, [])
        rules_dir = args.rules_dir or configured or chosen_rules_dir()[0]
        rules = builtin_rules().add(derived_rules(context)).add(user_rules(rules_dir, args.project or cwd.name))
    except (OSError, RulesUnavailable) as exc:
        print(f"sandbox-ai privacy-check: REFUSED: {getattr(exc, 'strerror', None) or exc}", file=sys.stderr)
        return EXIT_REFUSED
    found = scan_texts([{"label": "text", "path": "", "text": data.decode("utf-8", "replace")}], [rules])
    if args.json:
        print(json.dumps({"text": args.text, "checked": True, "rules": rules.sources, "findings": [
            {"line": f["line"], "id": f["id"], "severity": f["severity"], "reason": f["reason"], "shown": f["shown"]}
            for f in found]}, indent=2))
    else:
        blocking = sum(f["severity"] == BLOCK for f in found)
        print(f"{args.text}: {blocking} blocking, {len(found) - blocking} warning(s) "
              f"(rules: {', '.join(rules.sources)})")
        for line, finding in zip(text_findings_lines(found), found):
            print(f"  {line} | {finding['shown']}")
    return EXIT_FINDINGS if any(f["severity"] == BLOCK for f in found) else EXIT_CLEAN


def main(argv):
    if argv[:1] == ["hook"] and len(argv) >= 2 and argv[1] in HOOK_NAMES:
        return run_hook(argv[1], argv[2:])
    if argv[:1] == ["check"]:
        return check_command(argv[1:])
    if argv[:1] == ["serve"] and len(argv) == 2:
        return serve(argv[1], apart=True)
    return check_command(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
