#!/usr/bin/env python3
"""sandbox-ai toolchain: build tools (Go, Rust, a JDK, Node, Python ...) mounted read-only into a sandbox.

  sandbox-ai toolchain catalog [--json] [--catalog FILE_OR_URL]
                                              what the signed catalog offers for this machine, every version
  sandbox-ai toolchain add NAME[@VERSION] [--unsigned] [--catalog FILE_OR_URL] [--accept-android-sdk-license]
                                              download it, check it, unpack it into the store (beside the other
                                              versions of NAME there)
  sandbox-ai toolchain list [--run RUN] [--json]
                                              the store (with the running sandboxes that use each); --run: a
                                              running sandbox's toolchains
  sandbox-ai toolchain show NAME[@VERSION] [--json]
                                              its manifest: commands, variables, hosts, what it needs, its sources
  sandbox-ai toolchain remove NAME[@VERSION]  out of the store (refused while a running sandbox uses it)
  sandbox-ai toolchain update [NAME[@LINE]...] [--check] [--yes] [--keep] [--unsigned] [--json]
                                              the newest version of each installed line (jdk 17.0.20 -> 17.0.21),
                                              beside the old one, which goes once no sandbox mounts it
  sandbox-ai toolchain attach [RUN] NAME[@VERSION] [--offline]
                                              mount it into the running sandbox, its commands on PATH
  sandbox-ai toolchain detach [RUN] NAME [--force]
                                              take it out again

At a start: sandbox-ai AGENT --toolchain NAME[@VERSION] (repeatable; in .sandbox-ai.json among its "options").

Versions: the store keeps several versions of a toolchain side by side. NAME alone is its newest (in the store; for
`add`, in the catalog); NAME@VERSION is that version, or the newest whose version starts with VERSION up to a '.',
'+', '-' or '_' - a major or a line: jdk@17 (17.0.21+9), python@3.12, node@22, go@1.26. One version of a toolchain
per sandbox (each is mounted at /opt/toolchains/NAME): two of one name at a start, or an attach of another version
than the one attached, are refused with the reason. A toolchain another requires is its newest, unless the start
names a version of it.

A toolchain is one archive of the files of one prefix and its manifest, an entry of the signed catalog
(toolchains.json of sandbox-ai-mcp, signed as its MCP catalog is: sandbox/mcp-signers). `add` takes an entry only
from a catalog whose signature verifies (--unsigned: one of an unsigned catalog of your own, said at every start;
never one whose signature is bad), checks the archive against the entry's SHA-256 before anything of it is unpacked
and unpacks it without trusting it (mcp_rootfs.unpack) into ~/.local/share/sandbox-ai/toolchains/SHA256/, read-only.

A toolchain nobody but its publisher may pass on (android-sdk: Google's license forbids redistributing the Android
SDK) has no archive in the catalog but a signed recipe ("recipes": toolchain_recipes.py): `add` says the license and
asks (--accept-android-sdk-license for a script; never asked in the security modes high and paranoid), fetches each
file from its publisher, holds it to the recipe's size and hashes and builds the tree in the store of this machine.

In the sandbox it is mounted read-only (nosuid, nodev) at /opt/toolchains/NAME. /opt/toolchains itself is a folder
of the run's session directory on the host, read-only in the sandbox: sandbox-ai writes one small wrapper per
command into its bin/ (first on the agent's PATH) and the toolchains' variables into env.sh. RUN as for
`sandbox-ai net`. `attach` runs nothing in the sandbox: a helper of your own user enters the sandbox's user
namespace, clones the store's tree (open_tree), makes the clone read-only (mount_setattr; Linux 5.12) and moves it
onto the mount point in each of the sandbox's own mount namespaces (move_mount), the agent's under Firejail
included. The registries a toolchain names are opened as `sandbox-ai net allow` opens hosts (the run's security
mode decides: high and paranoid keep them closed, the toolchain is mounted all the same); --offline opens none.
`detach` removes the wrappers, then unmounts strictly (refused while a process of the sandbox runs from it or has
a file of it open; --force detaches it anyway). A toolchain given at the start stays for the run.
docs/TOOLCHAINS_DESIGN.md has the format, the checks and the threat model.

Standard library only.
"""
import argparse
import contextlib
import difflib
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
PROC = Path("/proc")
MOUNT = "/opt/toolchains"          # in the sandbox: the session's folder, read-only
BIN = MOUNT + "/bin"               # first on the agent's PATH (runtime.py: TOOLCHAINS_BIN)
ENV_FILE = MOUNT + "/env.sh"       # the toolchains' variables, for a shell to read (BASH_ENV, profile.d)
# The secrets given while the sandbox runs (`sandbox-ai secrets give RUN NAME --env`: 0600 beside the run's config.json,
# = runtime.LIVE_SECRET_FILE), read by every shell that reads env.sh after them; out of reach of `sandbox-ai untrusted`.
SECRET_ENV_FILE = "/sandbox/session/secret-env.sh"
CPUS_FILE = "/sandbox/session/cpus.sh"  # the CPU limit as a count for new shells (= cpu_count.SANDBOX_FILE)
PROFILE_TARGET = "/etc/profile.d/sandbox-ai-toolchains.sh"  # Podman: a login shell's PATH (/etc/profile resets it)
SANDBOX_HOME = "/root"             # every sandbox's HOME
SCHEMA = "sandbox-ai-toolchains"
CATALOG = "https://raw.githubusercontent.com/c0decave/sandbox-ai-mcp/main/toolchains.json"
LOCAL_CATALOGS_VARIABLE = "SANDBOX_AI_LOCAL_CATALOGS"  # as mcp.py: =1 the copy in this tree, =FOLDER its checkout
CATALOG_LIMIT = 2 << 20
ARCHIVE_LIMIT = 2 << 30            # bytes of an archive (a release asset's limit)
RESERVE = 256 << 20                # bytes left free beside a toolchain that is added

def _lazy_regex():
    """LazyRegex (lazyre.py: a pattern compiled at its first use, not at import), the one copy of this process."""
    import sys
    loaded = sys.modules.get("sandbox_ai_lazyre")
    if loaded is None:
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "sandbox_ai_lazyre", os.path.join(os.path.dirname(os.path.realpath(__file__)), "lazyre.py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded = sys.modules.setdefault("sandbox_ai_lazyre", loaded)
    return loaded.LazyRegex


LazyRegex = _lazy_regex()

NAME = LazyRegex(r"[a-z][a-z0-9-]{0,31}")
RESERVED = frozenset({"bin"})      # /opt/toolchains/bin is the wrappers' folder
VERSION = LazyRegex(r"[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}")
COMMAND = LazyRegex(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}")
VARIABLE = LazyRegex(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
SHA256 = LazyRegex(r"[0-9a-f]{64}")
SONAME = LazyRegex(r"lib[A-Za-z0-9_+.-]{1,60}\.so(?:\.[0-9]{1,5}){0,3}")
GLIBC = LazyRegex(r"([0-9]{1,2})\.([0-9]{1,3})")
HOST = LazyRegex(r"(?:\*\.)?(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}"
                  r"[A-Za-z0-9])?")
PRESET = LazyRegex(r"[a-z0-9][a-z0-9-]{0,31}")
ARCHES = ("x86_64", "aarch64")
TEXT_KEYS = ("title", "description", "license", "homepage")
KEYS = frozenset({"name", "version", "arch", "url", "sha256", "size", "unpacked", "commands", "env", "caches",
                  "hosts", "allow", "needs", "requires", "sources", "recipe", *TEXT_KEYS})
RECIPES_LIMIT = 256                # entries of a catalog's "recipes"
# Variables no toolchain sets (each with why). A toolchain's env goes into the agent's own environment at a start
# and into env.sh, which every `bash -c` of the agent reads (BASH_ENV): one of these would steer code the toolchain
# does not ship - the agent, sandbox-ai's hooks in it (/usr/bin/python3 -I /sandbox/runtime.py), its shells, git,
# the image's interpreters - or the sandbox itself. A toolchain's own programs do what it ships anyway.
ENV_REFUSALS = (
    (r"(?:LD_|DYLD_|MALLOC_).*|GCONV_PATH|LOCPATH|GLIBC_TUNABLES|NLSPATH|LANG|LANGUAGE|LC_.*|HOSTALIASES|"
     r"RES_OPTIONS|LOCALDOMAIN|RESOLV_HOST_CONF",
     "it decides which code and which files the loader and the C library take for every process"),
    (r"PYTHON.*|PERL5.*|PERLLIB|RUBY.*|NODE_.*|BUN_.*|DENO_.*|JAVA_TOOL_OPTIONS|_JAVA_OPTIONS|JDK_JAVA_OPTIONS|"
     r"CLASSPATH|LUA_.*|PHPRC|PHP_INI_SCAN_DIR|(?i:npm_config_(?:script_shell|node_options|userconfig|globalconfig|"
     r"strict_ssl|cafile|ca|onload_script|shell|git))|PIP_CONFIG_FILE|PIP_TRUSTED_HOST|PIP_CERT|PIP_CLIENT_CERT",
     "it decides what an interpreter or a package tool of the image loads, runs or trusts"),
    (r"BASH_.*|ENV|ZDOTDIR|PROMPT_COMMAND|PS[1-4]|IFS|SHELLOPTS|BASHOPTS|CDPATH|GLOBIGNORE|FPATH",
     "it decides what a shell reads and runs first"),
    (r"PATH|EDITOR|VISUAL|PAGER|MANPAGER|LESSOPEN|LESSCLOSE|BROWSER|SUDO_ASKPASS|SSH_.*",
     "it names a program other programs start"),
    (r"GIT_.*", "it decides git's hooks, configuration and programs"),
    (r"HOME|USER|SHELL|TERM|TERMINFO|TERMINFO_DIRS|TMUX.*|XDG_.*|SANDBOX_AI_.*|AGENT_SANDBOX_.*|CLAUDE_.*|"
     r"ANTHROPIC_.*|CODEX_.*|OPENAI_.*|OPENCODE_.*|QWEN_.*|GEMINI_.*|HERMES_.*|DSH_.*|DEEPSEEK_.*|PI_.*|LETTA_.*|"
     r"GOOSE_.*|OPENHANDS_.*|OH_.*|NANOBOT_.*|MCP_.*",
     "it belongs to the sandbox, or decides where sandbox-ai and the agents read their configuration and hooks"),
    (r"(?i:https?_proxy|all_proxy|no_proxy|ftp_proxy|socks_proxy)|SSL_CERT_FILE|SSL_CERT_DIR|CURL_CA_BUNDLE|"
     r"REQUESTS_CA_BUNDLE|SSLKEYLOGFILE|OPENSSL_.*|CURL_HOME|WGETRC|GNUPGHOME",
     "it decides where connections go, what they trust or where their keys are written"),
)
ENV_REFUSED = LazyRegex("|".join(f"(?:{pattern})" for pattern, _ in ENV_REFUSALS))
# The one exception: PYTHONPATH as one folder of the toolchain's own tree (pyside6: {prefix}/python), so that the
# Python packages a toolchain ships are importable in the python3 on PATH and in a virtual environment. The tree is
# the signed, read-only one; any other value - a folder the sandbox can write, a list - stays refused, and so does
# every other PYTHON* variable. sandbox-ai's own hooks run python3 -I, which does not read it.
PYTHON_PATH = LazyRegex(r"\{prefix\}(?:/[A-Za-z0-9_+@-][A-Za-z0-9._+@-]*)+")
LIMITS = {"commands": 256, "env": 32, "caches": 16, "hosts": 64, "allow": 8, "libraries": 32, "requires": 4,
          "sources": 64}
# What sandbox-ai's own agent images have (Debian bookworm: node:lts-bookworm-slim, with openssl): what a
# toolchain's "needs" is checked against under Podman. An image of your own is not known (a note instead of a check).
# The second group is of their GUI base (Containerfile.*: libglib2.0-0, libegl1, libgl1, libx11-6, libfontconfig1,
# libxkbcommon0, libdbus-1-3 and what curl and FreeType bring): what Qt's libraries load (pyside6, qt). The third is
# of the runtime libraries Playwright's Chromium needs, which the same base installs (libnss3, libnspr4, libasound2,
# libatk1.0-0, libatk-bridge2.0-0, libatspi2.0-0, libgbm1, libxcomposite1, libxdamage1, libxext6, libxfixes3,
# libxrandr2, libxcb1; libexpat1 and libudev1 come with fontconfig and util-linux): what chrome-headless-shell of the
# toolchain security loads. The fourth is of X libraries Blender loads (toolchain art-blender): libxi6, libxrender1,
# libsm6 and libice6, which the same base installs by name. The fifth is of Debian's Essential packages, in every
# image: libtinfo.so.6 (bash) for Erlang/OTP, libgmp.so.10 (coreutils) for GHC's runtime. The sixth is what Swift's
# SwiftPM, sourcekit-lsp and docc load: libcurl (curl), libuuid (Essential), libxml2 and libsqlite3 (named in every
# agent image).
OWN_IMAGE = {"glibc": "2.36", "libraries": frozenset({"libgcc_s.so.1", "libstdc++.so.6", "libatomic.so.1",
                                                     "libz.so.1", "libssl.so.3", "libcrypto.so.3",
                                                     "libzstd.so.1", "libglib-2.0.so.0", "libgthread-2.0.so.0",
                                                     "libEGL.so.1", "libGL.so.1", "libX11.so.6",
                                                     "libfontconfig.so.1", "libfreetype.so.6", "libxkbcommon.so.0",
                                                     "libbrotlicommon.so.1", "libbrotlidec.so.1",
                                                     "libgssapi_krb5.so.2", "libdbus-1.so.3",
                                                     "libgobject-2.0.so.0", "libgio-2.0.so.0", "libnspr4.so",
                                                     "libnss3.so", "libnssutil3.so", "libatk-1.0.so.0",
                                                     "libatk-bridge-2.0.so.0", "libatspi.so.0", "libasound.so.2",
                                                     "libgbm.so.1", "libXcomposite.so.1", "libXdamage.so.1",
                                                     "libXext.so.6", "libXfixes.so.3", "libXrandr.so.2",
                                                     "libxcb.so.1", "libexpat.so.1", "libudev.so.1",
                                                     "libXi.so.6", "libXrender.so.1", "libSM.so.6", "libICE.so.6",
                                                     "libtinfo.so.6", "libgmp.so.10", "libuuid.so.1",
                                                     "libsqlite3.so.0", "libxml2.so.2", "libcurl.so.4"})}
# glibc's own libraries: never named in "needs.libraries" (the floor covers them).
GLIBC_LIBRARIES = frozenset({"libc.so.6", "libm.so.6", "libdl.so.2", "libpthread.so.0", "librt.so.1",
                             "libutil.so.1", "libresolv.so.2", "libanl.so.1", "libmvec.so.1",
                             "ld-linux-x86-64.so.2", "ld-linux-aarch64.so.1"})
STATES = ("attached", "removed")
SYS_MOVE_MOUNT = 429
MOVE_MOUNT_F_EMPTY_PATH, MOVE_MOUNT_T_EMPTY_PATH = 0x4, 0x40
CLONE_NEWNS, CLONE_NEWUSER = 0x00020000, 0x10000000
MNT_DETACH, UMOUNT_NOFOLLOW = 2, 8
UNSURE = 4  # the helper's exit status when an attach failed and could not be taken out again everywhere
BUSY = 5    # the helper's exit status when the kernel refuses the unmount: something of the sandbox holds the tree
PROFILE_TEXT = ("# sandbox-ai: the toolchains' commands on a login shell's PATH (sandbox-ai toolchain)\n"
                f'case ":${{PATH}}:" in *:{BIN}:*) ;; *) PATH="{BIN}:${{PATH}}"; export PATH ;; esac\n'
                f"[ -r {ENV_FILE} ] && . {ENV_FILE}\n")
_modules = {}


def noted(out=print):
    """OUT for a note of what worked (launchlog.note: always in launcher.log, said by OUT only in debug mode -
    --debug, SANDBOX_AI_DEBUG; a front end's debug setting: SANDBOX_AI_NOTES)."""
    return module("launchlog").load().noter(out)


def module(name):
    if name not in _modules:
        spec = importlib.util.spec_from_file_location(f"sandbox_{name}_for_toolchains", HERE / f"{name}.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _modules[name] = loaded
    return _modules[name]


def shown(value, limit=300):
    """VALUE as it may be printed: everything outside printable ASCII escaped (a catalog's text included)."""
    text = str(value)[:limit]
    return "".join(c if " " <= c <= "~" else c.encode("unicode_escape").decode("ascii") for c in text)


# --- the manifest: an entry of the catalog --------------------------------------------------------------------


def machine(value=None):
    """This machine's architecture as the catalog names it (x86_64, aarch64), or the raw name."""
    import platform  # (2 ms: only a command that asks for the machine's name)
    value = (value or platform.machine()).lower()
    return {"amd64": "x86_64", "x64": "x86_64", "arm64": "aarch64"}.get(value, value)


def spec(value):
    """(name, version or None) of NAME[@VERSION]."""
    name, at, version = str(value).partition("@")
    if not NAME.fullmatch(name) or name in RESERVED:
        raise ValueError(f"a toolchain's name is a lower-case letter, then at most 31 lower-case letters, digits or "
                         f"'-' (not {', '.join(sorted(RESERVED))}): {shown(name)!r}")
    if at and not VERSION.fullmatch(version):
        raise ValueError(f"{name}@{shown(version)}: a version is 1-64 letters, digits, '.', '+', '_' or '-'")
    return name, (version if at else None)


def below_prefix(value, top="the toolchain's prefix"):
    """VALUE (a path of a manifest) as a path below TOP, or ValueError."""
    path = PurePosixPath(str(value))
    if not isinstance(value, str) or not value or path.is_absolute() or len(value) > 512 or \
            any(part in ("", ".", "..") for part in path.parts) or not re.fullmatch(r"[A-Za-z0-9._+@/-]+", value):
        raise ValueError(f"{shown(value)!r} is no path below {top}")
    return path.as_posix()


def refused_variable(name, value=None):
    """Why no toolchain may set the variable NAME (to VALUE: None for a cache's folder), or None. A variable of
    telemetry (telemetry_guard: named for it, or an opt-out) only with sandbox-ai's own value. PYTHONPATH only as one
    folder of the toolchain's own tree (PYTHON_PATH)."""
    if name == "PYTHONPATH" and value is not None and PYTHON_PATH.fullmatch(value):
        return None
    for pattern, why in ENV_REFUSALS:
        if re.fullmatch(pattern, name):
            return why
    guard = module("telemetry_guard")
    pinned = guard.accepted()
    if (name in pinned or guard.telemetry_name(name)) and (value is None or pinned.get(name) != value):
        return "telemetry is always off in sandbox-ai (only its own opt-out value is taken)"
    return None


def env_problem(entry):
    """"a toolchain may not set NAME: why" for the first variable of ENTRY's env or caches no toolchain sets, or
    None."""
    named = [*((key, value) for key, value in (entry.get("env") or {}).items()),
             *((key, None) for key in (entry.get("caches") or {}))]
    for key, value in named:
        why = refused_variable(str(key), value)
        if why:
            return f"a toolchain may not set {shown(key)}: {why}"
    return None


def glibc_tuple(value):
    match = GLIBC.fullmatch(str(value)) if isinstance(value, str) else None
    return (int(match[1]), int(match[2])) if match else None


def texts(value, pattern, limit, what, where):
    if not isinstance(value, list) or len(value) > limit or not all(
            isinstance(item, str) and pattern.fullmatch(item) for item in value):
        raise ValueError(f"{where}: {what}")
    return list(dict.fromkeys(value))


def validated(entry, where="toolchain", keep_refused=False):
    """The manifest ENTRY with every value checked (a new dict of the known keys), or ValueError. Nothing of it is
    trusted before: it becomes paths, wrapper scripts, allowed hosts and mounts. KEEP_REFUSED (the store's own
    entries, added by a sandbox-ai before a variable was refused): one that sets such a variable is taken with
    "refused" (why) - listed and removable, never mounted (chosen, start_plan, attach refuse it)."""
    if not isinstance(entry, dict):
        raise ValueError(f"{where}: an entry is an object")
    unknown = sorted(set(entry) - KEYS - {key for key in entry if key.startswith("_")})
    if unknown:
        raise ValueError(f"{where}: unknown key {shown(unknown[0])!r}")
    name, version = entry.get("name"), entry.get("version")
    if not isinstance(name, str) or not NAME.fullmatch(name) or name in RESERVED:
        raise ValueError(f"{where}: name must be a lower-case letter, then lower-case letters, digits or '-' "
                         f"(at most 32; not {', '.join(sorted(RESERVED))})")
    where = f"{where}: {name}"
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError(f"{where}: version must be 1-64 letters, digits, '.', '+', '_' or '-'")
    if entry.get("arch") not in ARCHES:
        raise ValueError(f"{where}: arch is one of {', '.join(ARCHES)}")
    made = entry.get("recipe")
    url = entry.get("url", "" if made is not None else None)
    if made is not None and url:
        raise ValueError(f"{where}: it is a recipe, not an archive: it has no url")
    if made is None and (not isinstance(url, str) or len(url) > 2048 or any(c <= " " or c > "~" for c in url) or
                         not (url.startswith("https://") or url.startswith("/") or url.startswith("file:///"))):
        raise ValueError(f"{where}: url must be an https URL (or a local file of a catalog of your own)")
    if not isinstance(entry.get("sha256"), str) or not SHA256.fullmatch(entry["sha256"]):
        raise ValueError(f"{where}: sha256 must be 64 hex digits")
    result = {"name": name, "version": version, "arch": entry["arch"], "url": url, "sha256": entry["sha256"]}
    if made is not None:
        # Built on this machine (toolchain_recipes.py): the recipe's own SHA-256 names its tree, as an archive's does.
        recipes = module("toolchain_recipes")
        result["recipe"] = recipes.validated(made, f"{where}: recipe")
        if recipes.digest(name, version, entry["arch"], result["recipe"]) != entry["sha256"]:
            raise ValueError(f"{where}: sha256 is not its recipe's (a recipe changed under its name)")
    for key in ("size", "unpacked"):
        value = entry.get(key, 0)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 16 << 30:
            raise ValueError(f"{where}: {key} must be a number of bytes")
        result[key] = value
    for key in TEXT_KEYS:
        value = entry.get(key, "")
        if not isinstance(value, str) or len(value) > 1000:
            raise ValueError(f"{where}: {key} must be a text")
        result[key] = value
    commands = entry.get("commands")
    if not isinstance(commands, dict) or not commands or len(commands) > LIMITS["commands"] or not all(
            isinstance(key, str) and COMMAND.fullmatch(key) for key in commands):
        raise ValueError(f"{where}: commands must map command names (letters, digits, '.', '_', '+', '-') to files "
                         "below the prefix")
    try:
        result["commands"] = {key: below_prefix(value) for key, value in sorted(commands.items())}
    except ValueError as exc:
        raise ValueError(f"{where}: commands: {exc}") from None
    env = entry.get("env", {})
    if not isinstance(env, dict) or len(env) > LIMITS["env"] or not all(
            isinstance(key, str) and VARIABLE.fullmatch(key) and isinstance(value, str) and len(value) <= 1024
            and all(" " <= c <= "~" for c in value) for key, value in env.items()):
        raise ValueError(f"{where}: env must map variable names to printable text")
    caches = entry.get("caches", {})
    if not isinstance(caches, dict) or len(caches) > LIMITS["caches"] or not all(
            isinstance(key, str) and VARIABLE.fullmatch(key) for key in caches):
        raise ValueError(f"{where}: caches must map variable names to folders below the sandbox's HOME")
    problem = env_problem({"env": env, "caches": caches})
    if problem and not keep_refused:
        raise ValueError(f"{where}: {problem}")
    if set(env) & set(caches):
        raise ValueError(f"{where}: {sorted(set(env) & set(caches))[0]} is in env and in caches")
    for key, value in env.items():
        rest = value.replace("{prefix}", "")
        if "{" in rest or "}" in rest:
            raise ValueError(f"{where}: env {key}: only {{prefix}} may stand in braces")
    result["env"] = dict(sorted(env.items()))
    try:
        result["caches"] = {key: below_prefix(value, "the sandbox's HOME") for key, value in sorted(caches.items())}
    except ValueError as exc:
        raise ValueError(f"{where}: caches: {exc}") from None
    result["hosts"] = texts(entry.get("hosts", []), HOST, LIMITS["hosts"],
                            "hosts must be host names (or *.DOMAIN)", where)
    result["allow"] = texts(entry.get("allow", []), PRESET, LIMITS["allow"],
                            "allow must name presets (github, pypi, npm ...)", where)
    needs = entry.get("needs", {})
    if not isinstance(needs, dict) or set(needs) - {"glibc", "libraries"}:
        raise ValueError(f"{where}: needs is {{glibc, libraries}}")
    floor = needs.get("glibc")
    if floor is not None and glibc_tuple(floor) is None:
        raise ValueError(f"{where}: needs.glibc must be a version such as 2.28 (or null: no C library needed)")
    libraries = texts(needs.get("libraries", []), SONAME, LIMITS["libraries"],
                      "needs.libraries must be library names such as libstdc++.so.6", where)
    result["needs"] = {"glibc": floor, "libraries": libraries}
    result["requires"] = texts(entry.get("requires", []), NAME, LIMITS["requires"],
                               "requires must name toolchains", where)
    if name in result["requires"]:
        raise ValueError(f"{where}: it requires itself")
    sources = entry.get("sources", [])
    if not isinstance(sources, list) or len(sources) > LIMITS["sources"] or not all(
            isinstance(item, dict) and isinstance(item.get("url"), str) and len(item["url"]) <= 2048
            and isinstance(item.get("sha256"), str) and SHA256.fullmatch(item["sha256"])
            and isinstance(item.get("signature", ""), str) and len(item.get("signature", "")) <= 300
            for item in sources):
        raise ValueError(f"{where}: sources must be a list of {{url, sha256[, signature]}}")
    result["sources"] = [{"url": item["url"], "sha256": item["sha256"],
                          **({"signature": item["signature"]} if item.get("signature") else {})} for item in sources]
    if problem:
        result["refused"] = problem
    return result


# --- the catalog and its signature ----------------------------------------------------------------------------


def default_catalog(root=None, environ=None):
    """The published, signed catalog; the copy of a development checkout only with SANDBOX_AI_LOCAL_CATALOGS (as
    mcp.default_catalogs: its signature is checked like the published one's)."""
    environ = os.environ if environ is None else environ
    root = Path(root) if root else HERE.parent
    wanted = environ.get(LOCAL_CATALOGS_VARIABLE) or ""
    folder = Path(wanted) if os.path.isabs(wanted) else root / "projects"
    local = folder / "sandbox-ai-mcp" / "toolchains.json"
    return str(local) if (wanted == "1" or os.path.isabs(wanted)) and local.is_file() else CATALOG


CATALOG_SECONDS = 60  # seconds a catalog's whole download may take (its socket waits 30 s for each piece)


def fetch_catalog(url, seconds=None, opener=None):
    """The bytes of the catalog at URL (at most CATALOG_LIMIT + 1) under one deadline - a server that drips a byte every
    few seconds held `toolchain` for as long as it liked, the socket's timeout being that of each read - TimeoutError
    when it is over; a redirect to plain http is refused (the signature protects a signed catalog only)
    (mcp_rootfs.read_https, as the MCP catalog)."""
    return module("mcp_rootfs").read_https(url, CATALOG_LIMIT, timeout=30, opener=opener,
                                           seconds=CATALOG_SECONDS if seconds is None else seconds)


def read_source(source, fetch=None):
    """The bytes of SOURCE: an https URL or a file (at most CATALOG_LIMIT + 1); an https read that fails for a moment
    is made again (mcp_rootfs.again: a busy GitHub answered 503 in CI, as for the MCP catalog - 89992cfca)."""
    if source.startswith("https://"):
        return module("mcp_rootfs").again(fetch or fetch_catalog, source)
    if "://" in source and not source.startswith("file://"):
        raise ValueError(f"{shown(source)}: a catalog is an https URL or a file")
    path = source[len("file://"):] if source.startswith("file://") else source
    with open(os.path.expanduser(path), "rb") as stream:
        return stream.read(CATALOG_LIMIT + 1)


def catalog_signature(source, data, fetch=None, keys=None):
    """{"state": "good", "signer": FINGERPRINT} when SOURCE.sig is an SSH signature over DATA by a key of
    sandbox/mcp-signers (namespace sandbox-ai-mcp: the MCP catalog's own trust), else {"state": "unsigned"|"bad",
    "reason"}. It covers every archive's SHA-256 and every manifest."""
    k = module("release_keys")
    try:
        trusted = k.load(ring=k.MCP) if keys is None else keys
    except ValueError as exc:
        return {"state": "bad", "reason": str(exc)}
    try:
        signature = read_source(source + ".sig", fetch)
    except Exception:  # noqa: BLE001 - not there, not reachable: unsigned, which add refuses unless asked
        return {"state": "unsigned", "reason": f"{source}.sig cannot be read"}
    if not trusted:
        return {"state": "unsigned", "reason": f"no signing key is trusted yet ({k.MCP['signers']})"}
    try:
        verdict, detail = k.verify(data, signature, trusted, ring=k.MCP, what="toolchains.json")
    except RuntimeError as exc:  # no ssh-keygen
        return {"state": "unsigned", "reason": str(exc)}
    return {"state": "good", "signer": detail} if verdict == "good" else {"state": "bad", "reason": detail}


def read_catalog(source=None, fetch=None, keys=None):
    """(entries, signature, problems) of the catalog SOURCE: the well-formed entries of every architecture, each
    with "_signature" and "_catalog"; an entry that is not is named in PROBLEMS and left out."""
    source = source or default_catalog()
    try:
        data = read_source(source, fetch)
    except OSError as exc:
        if getattr(exc, "code", None) == 404:
            raise ValueError(f"{source}: not published there (yet); pass --catalog FILE_OR_URL") from None
        reason = getattr(exc, "reason", None)
        raise ValueError(f"{source}: {getattr(reason, 'strerror', None) or reason or exc.strerror or exc}") from None
    if len(data) > CATALOG_LIMIT:
        raise ValueError(f"{source}: larger than {CATALOG_LIMIT >> 20} MiB")
    try:
        document = json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError(f"{source}: not JSON") from None
    if not isinstance(document, dict) or document.get("schema") != SCHEMA or document.get("version") != 1 or \
            not isinstance(document.get("toolchains"), list):
        raise ValueError(f"{source}: not a toolchain catalog (schema {SCHEMA}, version 1)")
    signature = catalog_signature(source, data, fetch, keys)
    entries, problems = [], []
    # "recipes": the toolchains built on this machine (toolchain_recipes.py), signed with the others. A list of its
    # own: a sandbox-ai from before them reads "toolchains" alone and is not told of entries it cannot take.
    recipes = document.get("recipes") if isinstance(document.get("recipes"), list) else []
    listed = [(f"entry {index + 1}", entry) for index, entry in enumerate(document["toolchains"][:1024])] + \
        [(f"recipe {index + 1}", entry) for index, entry in enumerate(recipes[:RECIPES_LIMIT])]
    for label, entry in listed:
        try:
            if label.startswith("recipe") and not (isinstance(entry, dict) and isinstance(entry.get("recipe"), dict)):
                raise ValueError(f"{label}: an entry of \"recipes\" has a recipe")
            entries.append({**validated(entry, label), "_signature": signature, "_catalog": source})
        except ValueError as exc:
            problems.append(f"{source}: {exc}: left out")
    with contextlib.suppress(OSError):
        remember_catalog(source, entries, signature)
    return entries, signature, problems


# --- what the catalog was last read to have (sandbox-ai outdated, toolchain update) ------------------------------------
#
# Each read of a catalog keeps what it offers - name, version, architecture, SHA-256, a recipe - with its signature's
# verdict (a catalog whose signature does not verify is forgotten): `sandbox-ai outdated`, doctor and the app say which
# installed toolchain has a newer version of its line, or a rebuilt one, without the network.

def catalog_cache_file():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "sandbox-ai" / "toolchain-catalog.json"


def read_cache():
    try:
        known = json.loads(catalog_cache_file().read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    return known if isinstance(known, dict) else {}


def remember_catalog(source, entries, signature, clock=time.time):
    """What the catalog SOURCE offers (ENTRIES of read_catalog, its SIGNATURE) kept for cached_catalog; a catalog whose
    signature does not verify is forgotten."""
    known = read_cache()
    if signature.get("state") not in ("good", "unsigned"):
        if known.pop(source, None) is None:
            return
    else:
        known[source] = {"read": int(clock()), "signature": {key: signature.get(key) for key in ("state", "signer",
                                                                                                 "reason")},
                         "entries": [{"name": e["name"], "version": e["version"], "arch": e["arch"],
                                      "sha256": e["sha256"], "recipe": bool(e.get("recipe"))} for e in entries][:2048]}
    path = catalog_cache_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as stream:
        json.dump(known, stream)
    os.replace(temporary, path)


def cached_catalog(source=None):
    """(entries, read): what the catalog SOURCE (default: the published one) offered when it was last read here -
    each {"name", "version", "arch", "sha256", "recipe", "_signature"} - and when (epoch seconds); ([], None) when it
    was not read yet."""
    source = source or default_catalog()
    found = read_cache().get(source)
    if not isinstance(found, dict) or not isinstance(found.get("entries"), list):
        return [], None
    signature = found.get("signature") if isinstance(found.get("signature"), dict) else {"state": "unsigned"}
    entries = [{**entry, "_signature": signature, "_catalog": source} for entry in found["entries"]
               if isinstance(entry, dict) and isinstance(entry.get("name"), str) and
               isinstance(entry.get("version"), str) and VERSION.fullmatch(entry["version"]) and
               SHA256.fullmatch(str(entry.get("sha256")))]
    return entries, found.get("read") if isinstance(found.get("read"), int) else None


# --- a newer version of an installed line (toolchain update, sandbox-ai outdated) ---------------------------------------
#
# A line is what --toolchain NAME@LINE picks: jdk@17, python@3.12, node@22. The catalog's own versions of a name say
# how many leading numbers make one (the fewest that tell them apart: jdk 21/17/11 - one, python 3.14/3.13 - two);
# a name of one version there has its patch level as the line (zig 0.17.x, dotnet 10.0.x). A newer version of the
# line replaces the one installed (beside it; the old one goes once no sandbox mounts it); another line is never
# taken by itself (a new major is a choice: sandbox-ai toolchain add NAME@LINE). The same version with another
# SHA-256 is a rebuild (a recipe changed, an archive built again): taken in place once no sandbox mounts it.

def numbers(version):
    return [int(part) for part in re.findall(r"[0-9]+", version)]


def line_width(versions, installed_version=None):
    """How many leading numbers make a line among VERSIONS (one name's catalog versions): the fewest that tell them
    apart; for a single version the numbers of INSTALLED_VERSION but its last and its build (at least one)."""
    versions = sorted(set(versions))
    if len(versions) > 1:
        longest = max(len(numbers(version)) for version in versions)
        for width in range(1, longest + 1):
            if len({tuple(numbers(version)[:width]) for version in versions}) == len(versions):
                return width
        return longest
    # (its build or revision after a '+' or '-' is no part of it: jdk 17.0.21+9 is of the line 17.0, cc 0.17.1-1 of 0.17)
    given = re.split(r"[+-]", installed_version or (versions[0] if versions else ""), maxsplit=1)[0]
    return max(1, len(numbers(given)) - 1)


def same_line(a, b, width):
    return numbers(a)[:width] == numbers(b)[:width]


def line_of(version, width):
    """The start of VERSION that names its line of WIDTH numbers (17.0.21+9, 1: "17"; 3.12.16, 2: "3.12")."""
    found = list(re.finditer(r"[0-9]+", version))
    return version[:found[width - 1].end()] if 0 < width <= len(found) else version


def line_target(version, sha256, entries):
    """The catalog entry of ENTRIES (one name's, this machine's) an installed VERSION (with SHA256) is updated to, and
    how: ("newer", entry) - the newest of its line that is newer; ("rebuilt", entry) - the same version with another
    SHA-256; (None, None) - nothing to take."""
    width = line_width([entry["version"] for entry in entries], version)
    same = [entry for entry in entries if entry["version"] == version]
    newer = [entry for entry in entries if same_line(entry["version"], version, width)
             and version_key(entry["version"]) > version_key(version)]
    if newer:
        return "newer", max(newer, key=lambda entry: version_key(entry["version"]))
    if same and same[0]["sha256"] != sha256:
        return "rebuilt", same[0]
    return None, None


def update_plan(names=(), entries=None, found=None, unsigned=False, mode=None, arch=None, runs=None):
    """[{"toolchain", "name", "version", "to", "state" (newer, rebuilt, current, refused, unknown), "why", "signed_by",
    "entry", "used_by"}]: each installed line (its newest version in the store; NAMES: only these, NAME or NAME@LINE)
    against the catalog's ENTRIES (read_catalog's; else what it was last read to have, cached_catalog). A signed
    toolchain takes only an entry signed by a trusted key; one added unsigned an unsigned entry with UNSIGNED, never in
    the security modes high and paranoid (MODE); a bad signature never."""
    found = installed() if found is None else found
    arch = arch or machine()
    entries = cached_catalog()[0] if entries is None else entries
    wanted = [spec(value) for value in names]
    unknown = [name for name, _ in wanted if name not in found]
    if unknown:
        raise ValueError(f"no toolchain {', '.join(unknown)} in the store (sandbox-ai toolchain list)")
    rows = []
    for name, versions in sorted(found.items()):
        here = [entry for entry in entries if entry["name"] == name and entry["arch"] == arch]
        width = line_width([entry["version"] for entry in here] or list(versions), None)
        heads = {}
        for version in sorted(versions, key=version_key):
            if versions[version].get("superseded_by"):
                continue  # (replaced already; it goes once no sandbox mounts it: remove_superseded)
            heads[tuple(numbers(version)[:width])] = version
        for version in sorted(heads.values(), key=version_key):
            if wanted and not any(name == want and (at is None or selects(at, version)) for want, at in wanted):
                continue
            have = versions[version]
            row = {"toolchain": f"{name}@{version}", "name": name, "version": version, "to": None,
                   "line": f"{name}@{line_of(version, line_width([e['version'] for e in here], version))}"
                   if here else f"{name}@{version}",
                   "state": "unknown", "why": "", "signed_by": have.get("signed_by"), "entry": None, "used_by": []}
            rows.append(row)
            if not here:
                row["why"] = "not in the catalog (as it was last read here)" if entries else                     "the catalog was not read yet (sandbox-ai outdated --refresh)"
                continue
            how, entry = line_target(version, have["sha256"], here)
            if entry is None:
                row.update(state="current", why="the newest version of its line")
                continue
            row.update(to=entry["version"], entry=entry)
            signature = entry.get("_signature") or {"state": "unsigned", "reason": "no signature was read"}
            if signature.get("state") == "bad":
                row.update(state="refused", why="its catalog's signature does not verify: nothing of it is taken")
                continue
            if signature.get("state") != "good":
                if have.get("signed_by"):
                    row.update(state="refused", why="it was added from a signed catalog, and the catalog read now is "
                                                    "not signed by a trusted key")
                    continue
                if mode in ("high", "paranoid"):
                    row.update(state="refused", why=f"its catalog is not signed: the security mode {mode} takes "
                                                    "nothing unsigned")
                    continue
                if not unsigned:
                    row.update(state="refused", why="its catalog is not signed by a trusted key: --unsigned takes it, "
                                                    "as it was added")
                    continue
            row["state"] = how
            row["why"] = (f"{entry['version']} is the newest of its line" if how == "newer" else
                          f"the catalog's {version} was built again (another SHA-256)")
            if how == "rebuilt":
                row["used_by"] = users_of(have["sha256"], runs)
    return rows


def plan_text(row):
    """One line of `toolchain update` (--check) for ROW of update_plan."""
    if row["state"] == "newer":
        return f"  {row['name']} {row['version']} -> {row['to']} (the newest of its line)"
    if row["state"] == "rebuilt":
        return f"  {row['name']} {row['version']}: rebuilt in the catalog (another SHA-256)"
    return f"  {row['name']} {row['version']}: {row['state']} - {row['why']}"


def update(names=(), catalog=None, check=False, yes=False, unsigned=False, keep=False, out=print, ask=None,
           fetch=None, opener=None, keys=None, mode=None, accepted=False, terminal=None, read=None, runs=None):
    """`toolchain update [NAME...]`: each installed line whose catalog (read now, its signature checked as add checks
    it) has a newer version of it gets that version, beside the old one; the old one is removed once no running
    sandbox mounts it (now, or later by remove_superseded; KEEP: never). A rebuilt version is taken in place, only while
    no sandbox mounts it. Asked first (ASK(question) -> bool; None: on a terminal, else refused without YES); CHECK:
    only said. {"toolchains": [rows without their entry], "updated": [NAME@VERSION], "removed": [...], "kept": [...]}"""
    mode = mode or default_mode()
    entries, _, problems = read_catalog(catalog, fetch, keys)
    for problem in problems:
        out(f"sandbox-ai toolchain: {shown(problem, 500)}")
    rows = update_plan(names, entries, unsigned=unsigned, mode=mode, runs=runs)
    result = {"toolchains": [{key: value for key, value in row.items() if key != "entry"} for row in rows],
              "updated": [], "removed": [], "kept": []}
    for row in rows:
        if row["state"] in ("refused", "unknown") or (names and row["state"] == "current"):
            out(plan_text(row))
    todo = [row for row in rows if row["state"] in ("newer", "rebuilt")]
    if not todo:
        out("sandbox-ai toolchain: every toolchain in the store is the newest of its line")
        result["removed"] = remove_superseded(out=out, runs=runs)
        return result
    out(f"sandbox-ai toolchain: {len(todo)} with a newer version of its line in the catalog:")
    for row in todo:
        out(plan_text(row))
    if check:
        return result
    if not yes:
        if ask is None and not sys.stdin.isatty():
            raise ValueError("nothing updated: asked first on a terminal; give --yes to update without the question "
                             "(sandbox-ai toolchain update --check lists what would change)")
        question = f"Update {', '.join(row['toolchain'] for row in todo)} now (each download checked)?"
        if not (ask or (lambda text: input(f"{text} [y/N] ").strip().lower() in ("y", "yes", "j", "ja")))(question):
            out("sandbox-ai toolchain: nothing updated")
            return result
    for row in todo:
        entry, name, version = row["entry"], row["name"], row["version"]
        if row["state"] == "rebuilt":
            using = users_of(installed()[name][version]["sha256"], runs)
            if using:
                out(f"sandbox-ai toolchain: {name} {version} waits: mounted in {', '.join(map(shown, using))} (taken "
                    "once no sandbox mounts it)")
                result["kept"].append(row["toolchain"])
                continue
            old_sha = installed()[name][version]["sha256"]
        before = (installed().get(name, {}).get(version) or {}).get("terms") or {}
        terms = module("toolchain_recipes").terms_of(entry) if entry.get("recipe") else None
        agreed = accepted or ("earlier" if terms and before.get("id") == terms.get("id") else False)
        install(entry, unsigned, out, opener, agreed, mode, terminal, read, given=f"{name}@{entry['version']}")
        result["updated"].append(f"{name}@{entry['version']}")
        if row["state"] == "rebuilt":
            with store_lock():
                if not any(other["sha256"] == old_sha for vs in installed().values() for other in vs.values()):
                    module("mcp_rootfs").remove(tree(old_sha))
            out(f"sandbox-ai toolchain: {name} {version} rebuilt (its new tree in the store)")
            continue
        out(f"sandbox-ai toolchain: {name} {version} -> {entry['version']}")
        if keep:
            result["kept"].append(row["toolchain"])
            continue
        with store_lock():
            found = installed()
            if version in found.get(name, {}):
                found[name][version]["superseded_by"] = entry["version"]
                save_installed(found)
        result["removed"] += remove_superseded(out=out, runs=runs, only=[(name, version)])
        if (name, version) not in [tuple(item.split("@", 1)) for item in result["removed"]]:
            result["kept"].append(row["toolchain"])
    return result


def remove_superseded(out=print, runs=None, only=None):
    """The versions an update replaced (their "superseded_by") removed from the store where no running sandbox mounts
    them (ONLY: these (name, version)); one that is mounted stays and is said. [NAME@VERSION removed]."""
    removed = []
    for name, versions in sorted(installed().items()):
        for version, entry in sorted(versions.items()):
            if not entry.get("superseded_by") or (only is not None and (name, version) not in only):
                continue
            using = users_of(entry["sha256"], runs)
            if using:
                out(f"sandbox-ai toolchain: {name} {version} stays while {', '.join(map(shown, using))} mounts it "
                    f"(replaced by {entry['superseded_by']}; removed by the next update once no sandbox mounts it)")
                continue
            remove(f"{name}@{version}", out=out, runs=runs)
            removed.append(f"{name}@{version}")
    return removed


def version_key(version):
    """VERSION for ordering: its numbers first (1.25.4 before 1.9), then its text."""
    return [int(part) for part in re.findall(r"[0-9]+", version)][:8], version


def selects(wanted, version):
    """Whether NAME@WANTED picks VERSION: the version itself, or one that starts with WANTED up to a '.', '+', '-' or
    '_' (17 picks 17.0.21+9, 3.12 picks 3.12.16; 1.2 does not pick 1.26.0)."""
    return version == wanted or (version.startswith(wanted) and version[len(wanted)] in ".+-_")


def picked(versions, wanted=None):
    """The version of VERSIONS that NAME@WANTED takes: without WANTED the newest; WANTED itself; else the newest that
    WANTED selects (a major or a line: jdk@17, python@3.12). None when there is none."""
    versions = list(versions)
    if wanted is not None:
        versions = [wanted] if wanted in versions else [version for version in versions if selects(wanted, version)]
    return max(versions, key=version_key) if versions else None


def selector(name, version, versions):
    """What --toolchain takes for NAME VERSION among VERSIONS (the others of NAME): NAME for the newest, else the
    shortest NAME@START that picks it (jdk@17, python@3.12), else NAME@VERSION."""
    versions = {*versions, version}
    if picked(versions) == version:
        return name
    for index, char in enumerate(version):
        if char in ".+-_" and picked(versions, version[:index]) == version:
            return f"{name}@{version[:index]}"
    return f"{name}@{version}"


def newest_first(versions):
    return sorted(versions, key=version_key, reverse=True)


def find_entry(entries, name, version=None, arch=None, problems=()):
    """The entry NAME (VERSION - itself, or the newest it selects: jdk@17 -, else its newest) for ARCH (this machine's)
    of ENTRIES, or ValueError saying why. PROBLEMS (read_catalog's): an entry of NAME that was left out is in the
    catalog and this sandbox-ai cannot use it - said as that, with what helps, not as "no toolchain NAME"."""
    arch = arch or machine()
    named = [entry for entry in entries if entry["name"] == name]
    if not named:
        left = re.compile(r": (?:entry|recipe) \d+: " + re.escape(name) + r": (.*): left out\Z", re.S)
        why = next((match[1] for match in map(left.search, problems) if match), None)
        if why:
            newer = ValueError(f"{name} is in the catalog, but this sandbox-ai cannot use its entry ({why}). A newer "
                               "sandbox-ai may: sandbox-ai update")
            newer.update = True  # (main offers the update, then the command again - dead-end r9)
            raise newer
        names = sorted({entry["name"] for entry in entries})
        close = difflib.get_close_matches(name, names, n=3, cutoff=0.6)  # (a name typed slightly off: said first)
        raise ValueError(f"no toolchain {name} in the catalog (it has: {', '.join(names) or 'none'}"
                         + (f"; closest: {', '.join(close)})" if close else ")"))
    here = [entry for entry in named if entry["arch"] == arch]
    if not here:
        raise ValueError(f"the catalog has {name} for {', '.join(sorted({e['arch'] for e in named}))}, not for this "
                         f"machine ({arch})")
    at = picked([entry["version"] for entry in here], version)
    if at is None:
        raise ValueError(f"the catalog has {name} {', '.join(newest_first({e['version'] for e in here}))}, not "
                         f"{shown(version)}")
    return next(entry for entry in here if entry["version"] == at)


def check_signature(entry, unsigned=False, out=print):
    """Refuse ENTRY unless its catalog is signed by a trusted key; UNSIGNED takes one of an unsigned catalog (your
    own), never one whose signature does not verify. The signer's fingerprint, or None (added unsigned)."""
    signature = entry.get("_signature") or {"state": "unsigned", "reason": "no signature was read"}
    if signature["state"] == "good":
        return signature["signer"]
    if signature["state"] == "bad":
        raise ValueError(f"{entry['name']}: the catalog's signature does not verify ({signature['reason']}); nothing "
                         "of it is used")
    if not unsigned:
        raise ValueError(f"{entry['name']}: its catalog is not signed by a trusted key ({signature['reason']}), so "
                         "nobody vouched that it is built from its pinned sources and works with sandbox-ai; "
                         "--unsigned adds it anyway")
    out(f"sandbox-ai toolchain: {entry['name']}: added unsigned ({signature['reason']})")
    return None


# --- what a toolchain needs from the system ------------------------------------------------------------------


def host_glibc():
    """(major, minor) of this host's glibc, or None (another C library, or not told)."""
    try:
        text = os.confstr("CS_GNU_LIBC_VERSION") or ""
    except (ValueError, OSError, AttributeError):
        return None
    match = re.fullmatch(r"glibc ([0-9]+)\.([0-9]+)(?:\..*)?", text.strip())
    return (int(match[1]), int(match[2])) if match else None


LIBRARY_DIRS = ("/lib64", "/usr/lib64", "/lib", "/usr/lib", "/usr/local/lib", "/usr/local/lib64")


def library_dirs(root=Path("/")):
    """The folders the host's loader searches: the standard ones, the multiarch ones, /etc/ld.so.conf's."""
    found = [root / path.lstrip("/") for path in LIBRARY_DIRS]
    for base in ("lib", "usr/lib"):
        with contextlib.suppress(OSError):
            found += [entry for entry in sorted((root / base).iterdir())
                      if entry.name.endswith("-linux-gnu") and entry.is_dir()]
    files = [root / "etc/ld.so.conf"]
    with contextlib.suppress(OSError):
        files += sorted((root / "etc/ld.so.conf.d").glob("*.conf"))
    for file in files[:64]:
        with contextlib.suppress(OSError, UnicodeDecodeError):
            for line in file.read_text().splitlines()[:256]:
                line = line.strip()
                if line.startswith("/"):
                    found.append(root / line.lstrip("/"))
    return list(dict.fromkeys(found))


def host_has_library(name, root=Path("/")):
    return any((directory / name).exists() for directory in library_dirs(root))


class Problem(str):
    """Why a toolchain cannot run here (needs_problem), with what makes it run: LIBRARIES the agent's image lacks (its
    extension's Debian packages bring them: debian_package), PODMAN True where Podman's image has what this host
    lacks (Bubblewrap runs the host's own /usr)."""
    libraries = ()
    podman = False


def problem(text, libraries=(), podman=False):
    found = Problem(text)
    found.libraries, found.podman = tuple(libraries), bool(podman)
    return found


# The Debian package of a library where it is not Debian's rule (policy 8.1: the library's name and its soname's
# version, a hyphen between when the name ends in a digit) in bookworm, sandbox-ai's images' release.
DEBIAN_PACKAGES = {"libjpeg.so.62": "libjpeg62-turbo", "libGLU.so.1": "libglu1-mesa", "libnss3.so": "libnss3",
                   "libnssutil3.so": "libnss3", "libsmime3.so": "libnss3", "libnspr4.so": "libnspr4",
                   "libplc4.so": "libnspr4", "libplds4.so": "libnspr4", "libpython3.11.so.1.0": "libpython3.11"}


def debian_package(library):
    """The Debian package that brings LIBRARY (a soname such as libXtst.so.6: libxtst6), or None."""
    if library in DEBIAN_PACKAGES:
        return DEBIAN_PACKAGES[library]
    match = re.fullmatch(r"(lib[A-Za-z0-9_+.-]*?[A-Za-z0-9+])\.so\.([0-9]+(?:\.[0-9]+)*)", str(library))
    if not match:
        return None
    name = match[1].lower().replace("_", "-")
    return f"{name}{'-' if name[-1].isdigit() else ''}{match[2]}"


def needs_problem(entry, backend, own_image=True, glibc=host_glibc, has_library=host_has_library, probe=None):
    """(why ENTRY cannot run in a sandbox of BACKEND here - a Problem -, a note or None): under Bubblewrap the host's
    glibc and libraries are the sandbox's; under Podman sandbox-ai's own images are known (OWN_IMAGE), an image of
    your own (OWN_IMAGE False) is not - a note then. PROBE(libraries): those of LIBRARIES the agent's image really
    lacks (its extension may bring what OWN_IMAGE has not), None when it cannot be looked at."""
    name, needs = f"{entry['name']} {entry['version']}", entry.get("needs") or {}
    floor, libraries = glibc_tuple(needs.get("glibc")), list(needs.get("libraries") or [])
    if entry.get("arch") != machine():
        return f"{name} is built for {entry.get('arch')}, this machine is {machine()}", None
    if backend == "podman":
        if not own_image:
            wanted = ([f"glibc {needs['glibc']} or newer"] if floor else []) + libraries
            return None, (f"{name} needs {', '.join(wanted)} in the image; an image of your own is not checked"
                          if wanted else None)
        have = glibc_tuple(OWN_IMAGE["glibc"])
        if floor and floor > have:
            return (f"{name} needs glibc {needs['glibc']} or newer, sandbox-ai's images have {OWN_IMAGE['glibc']}",
                    None)
        missing = [library for library in libraries if library not in OWN_IMAGE["libraries"]]
        lacking = probe(missing) if missing and probe is not None else None
        if lacking is not None:  # (the image itself, extended with the packages that bring them)
            missing = [library for library in missing if library in lacking]
        where = "the agent's image does" if lacking is not None else "sandbox-ai's images do"
        return (problem(f"{name} needs {', '.join(missing)}, which {where} not have", missing) if missing else None,
                None)
    have = glibc()
    if floor and have is None:
        return problem(f"{name} needs glibc {needs['glibc']} or newer; this host's C library is not glibc (with "
                       "Bubblewrap the sandbox runs the host's own /usr): use Podman", podman=True), None
    if floor and have < floor:
        return problem(f"{name} needs glibc {needs['glibc']} or newer, this host has {have[0]}.{have[1]} (with "
                       f"Bubblewrap the sandbox runs the host's own /usr): use Podman, whose image has "
                       f"{OWN_IMAGE['glibc']}", podman=True), None
    missing = [library for library in libraries if not has_library(library)]
    if missing:
        return problem(f"{name} needs {', '.join(missing)}, which this host does not have (with Bubblewrap the "
                       "sandbox runs the host's own /usr): install it, or use Podman", podman=True), None
    return None, None


IMAGE_PROBE = ('c=$( (ldconfig -p || /sbin/ldconfig -p) 2>/dev/null); for l; do printf "%s\\n" "$c" '
               '| grep -q "^[[:space:]]*$l " || echo "$l"; done')


def image_lacks(podman, image, libraries, run=subprocess.run, container=None):
    """[those of LIBRARIES the image IMAGE lacks] - its loader's cache read in a throwaway container of it, without
    network; CONTAINER: in that running container instead (a live attach: what it was started from) - or None when it
    cannot be read (the image not built, no Podman). PODMAN: the podman command line."""
    libraries = [library for library in libraries if SONAME.fullmatch(str(library))]
    if not libraries:
        return []
    how = ["exec", container, "/bin/sh"] if container else \
        ["run", "--rm", "--pull=never", "--network=none", "--user=0:0", "--entrypoint=/bin/sh", image]
    try:
        result = run([*podman, *how, "-c", IMAGE_PROBE, "sh", *libraries], capture_output=True, text=True,
                     timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return [line.strip() for line in (result.stdout or "").splitlines() if line.strip() in libraries]


# --- the store ------------------------------------------------------------------------------------------------


def store():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "sandbox-ai" / "toolchains"


def tree(sha256):
    if not SHA256.fullmatch(str(sha256)):
        raise ValueError("a toolchain's tree is named by its SHA-256 (64 hex digits)")
    return store() / sha256


@contextlib.contextmanager
def store_lock():
    directory = store()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def installed():
    """{name: {version: manifest}} of the store (installed.json): only entries that are well-formed and whose tree
    is there; "signed_by" (a key's fingerprint, or None: added unsigned) and "added" with each."""
    try:
        data = json.loads((store() / "installed.json").read_text())
    except (OSError, ValueError, RecursionError):
        return {}
    found = {}
    toolchains = data.get("toolchains") if isinstance(data, dict) else None
    for name, versions in (toolchains if isinstance(toolchains, dict) else {}).items():
        if not isinstance(versions, dict):
            continue
        for version, entry in versions.items():
            try:
                checked = validated({key: value for key, value in entry.items() if key in KEYS}, "installed.json",
                                    keep_refused=True)
            except (ValueError, AttributeError):
                continue
            if checked["name"] != name or checked["version"] != version or not tree(checked["sha256"]).is_dir():
                continue
            signer, terms = entry.get("signed_by"), entry.get("terms")
            found.setdefault(name, {})[version] = {
                **checked, "signed_by": signer if isinstance(signer, str) else None,
                "added": entry.get("added") if isinstance(entry.get("added"), str) else None,
                # (a toolchain built here: the license that was accepted for it, when and how)
                **({"terms": {key: str(terms.get(key) or "")[:80] for key in ("id", "how", "accepted")}}
                   if isinstance(terms, dict) else {}),
                # (replaced by a newer version of its line: removed once no sandbox mounts it, remove_superseded)
                **({"superseded_by": entry["superseded_by"]} if isinstance(entry.get("superseded_by"), str)
                   and VERSION.fullmatch(entry["superseded_by"]) else {}),
                "path": str(tree(checked["sha256"]))}
    return found


def save_installed(found):
    path = store() / "installed.json"
    document = {"version": 1, "toolchains": {name: {version: {key: value for key, value in entry.items()
                                                              if key != "path"}
                                                    for version, entry in versions.items()}
                                             for name, versions in found.items() if versions}}
    temporary = path.with_name(".installed.json")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as stream:
        json.dump(document, stream, indent=1)
    os.replace(temporary, path)


def chosen(found, name, version=None, usable=True):
    """The installed entry NAME (VERSION - itself, or the newest it selects: jdk@17 -, else its newest), or ValueError
    naming the command that adds it. USABLE: one that sets a variable no toolchain sets (unusable) is refused, naming
    the command that removes it."""
    versions = found.get(name) or {}
    at = picked(versions, version)
    if at is None and version is not None:
        have = f" (installed: {', '.join(sorted(versions, key=version_key))})" if versions else ""
        raise ValueError(f"the toolchain {name} {shown(version)} is not in the store{have}: sandbox-ai toolchain add "
                         f"{name}@{shown(version)}")
    if at is None:
        raise ValueError(f"the toolchain {name} is not in the store: sandbox-ai toolchain add {name}")
    entry = versions[at]
    if usable:
        unusable(entry)
    return entry


def unusable(entry, what=""):
    """ValueError when ENTRY sets a variable no toolchain sets (env_problem: also one handed in unchecked)."""
    problem = entry.get("refused") or env_problem(entry)
    if problem:
        label = f"{entry.get('name')} {entry.get('version')}"
        raise ValueError(f"{shown(label)}{what}: {problem}" + (
            " - detach it first (sandbox-ai toolchain detach RUN NAME)" if what else
            f" - it is not mounted; remove it (sandbox-ai toolchain remove {shown(entry.get('name'))}@"
            f"{shown(entry.get('version'))}) or add a version that sets none"))


def case_sensitive(directory):
    """Whether DIRECTORY's file system tells Name from name (macOS's usually does not)."""
    with tempfile.NamedTemporaryFile(prefix=".CaseProbe-", dir=directory) as probe:
        other = Path(probe.name).with_name(Path(probe.name).name.lower())
        return other.name == Path(probe.name).name or not other.exists()


def open_archive(url, timeout=120):
    """The response for the https address URL: a redirect goes on only to https, one to plain http is a ValueError before
    that address is asked (toolchain_recipes.open_download)."""
    return module("toolchain_recipes").open_download(url, timeout)


def archive_seconds(source, limit):
    """What the whole download from the open SOURCE may take (toolchain_recipes.download_seconds)."""
    return module("toolchain_recipes").download_seconds(source, limit)


def download(url, sha256, target, opener=None, limit=ARCHIVE_LIMIT, progress=None, seconds=None):
    """The archive URL (https, or a local file) written to the file TARGET while it is hashed: never held in
    memory, within one deadline (SECONDS, else archive_seconds of its declared size): a server that drips a byte every
    few seconds held `toolchain add` for as long as it liked - TimeoutError (TARGET is removed). ValueError unless its
    SHA-256 is SHA256 (TARGET is removed then); its size."""
    digest, size = hashlib.sha256(), 0
    if url.startswith("https://"):
        source = module("mcp_rootfs").again(opener or open_archive, url)  # (a busy server's 503: asked again)
        final = getattr(source, "geturl", lambda: url)()
        if not str(final).startswith("https://"):
            raise ValueError(f"{url}: redirected to {shown(final)}, which is not https: not downloaded")
    elif url.startswith("/") or url.startswith("file:///"):
        source = open(url[len("file://"):] if url.startswith("file://") else url, "rb")
    else:
        raise ValueError(f"{shown(url)}: a toolchain comes from an https URL or a local file")
    try:
        with source, open(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600),
                          "wb") as stream:
            began = time.monotonic()
            seconds = archive_seconds(source, limit) if seconds is None else seconds
            while True:
                chunk = module("toolchain_recipes").next_piece(source, began, seconds, url)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ValueError(f"{url}: larger than {limit >> 30} GiB")
                digest.update(chunk)
                stream.write(chunk)
                if progress:
                    progress(size)
        if digest.hexdigest() != sha256:
            raise ValueError(f"{url}: SHA-256 {digest.hexdigest()}, the signed catalog says {sha256}: not used")
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(target)
        raise
    return size


def python_path_problem(entry, target):
    """Why the folder ENTRY puts on Python's module path (env PYTHONPATH={prefix}/FOLDER) in its tree TARGET cannot be
    used, or None: it must be a folder of the tree, and nothing in it may be named as a module of Python's standard
    library, sitecustomize or usercustomize - every Python process of the sandbox would load it instead of its own
    (the catalog's build refuses such a tree too: checked again here, on what was unpacked)."""
    value = (entry.get("env") or {}).get("PYTHONPATH")
    if value is None:
        return None
    if not PYTHON_PATH.fullmatch(str(value)):
        return f"env PYTHONPATH is {shown(value)}: only one folder of the toolchain's own tree"
    folder = Path(target) / str(value)[len("{prefix}/"):]
    if folder.is_symlink() or not folder.is_dir():
        return f"env PYTHONPATH names {shown(value)}, which is no folder of its tree"
    standard = set(getattr(sys, "stdlib_module_names", ())) | {"os", "sys", "site", "json", "re", "io", "abc", "ssl",
                                                                "types", "typing", "codecs", "encodings", "importlib",
                                                                "collections", "subprocess", "sitecustomize",
                                                                "usercustomize"}
    shadows = sorted(item.name for item in folder.iterdir() if item.name.split(".")[0] in standard)
    if shadows:
        return (f"{shown(value)} holds {', '.join(shown(name, 60) for name in shadows[:5])}: Python's own module of that "
                "name (or one that runs at every start of Python) would be replaced in every Python of the sandbox")
    return None


def default_mode(launcher=None):
    """The security mode of a command that is no start: "mode" of your defaults (defaults.json), never below the
    administrator's min_mode; medium without either. Without a LAUNCHER of its own and without a policy file it loads
    the launcher not at all (configio.py, modes.py): it only loads for a policy to judge (load_policy)."""
    light = launcher is None and module("configio").no_policy_file()
    if light:
        reader, modes, defaults = module("configio"), module("modes"), module("configio").defaults_file
    else:
        launcher = launcher or module("agent_sandbox")
        reader, modes, defaults = launcher, launcher.MODES, launcher.defaults_file
    name = modes.DEFAULT
    try:
        document = json.loads(reader.read_config_bytes(defaults(), 1 << 16).decode())
        if isinstance(document, dict) and document.get("mode") in modes.NAMES:
            name = document["mode"]
    except (OSError, ValueError, RecursionError, AttributeError):
        pass
    if light:
        return name
    try:
        floor = launcher.load_policy().get("min_mode")
    except ValueError:
        floor = None
    return floor if floor in modes.NAMES and modes.rank(floor) > modes.rank(name) else name


def install(entry, unsigned=False, out=print, opener=None, accepted=False, mode=None, terminal=None, read=None,
            given=None):
    """ENTRY (of read_catalog) into the store: its signature checked, its archive downloaded and checked against its
    SHA-256, unpacked without trusting it (mcp_rootfs.unpack), every command's file found in the tree. The installed
    entry; one that is there already is only named. An entry with a "recipe" is built here instead
    (toolchain_recipes.build: each download from its publisher, held to the recipe's size and hashes), after the
    license it names was accepted - ACCEPTED (its --accept-... option), or a yes on this terminal (TERMINAL, READ: for
    tests), never asked in the modes high and paranoid (MODE). GIVEN: the value it was asked for by (NAME, NAME@17)."""
    rootfs = module("mcp_rootfs")
    signer = check_signature(entry, unsigned, out)
    label = f"{entry['name']} {entry['version']}"
    made, agreed = entry.get("recipe"), None
    if made:
        recipes = module("toolchain_recipes")
        terms = recipes.terms_of(entry)
        if terms:
            how = recipes.accept(terms, f"the toolchain {label}", "sandbox-ai toolchain add "
                                 + (given or f"{entry['name']}@{entry['version']}"), accepted, mode, terminal, read,
                                 lambda text: out(f"sandbox-ai toolchain: {text}"))
            agreed = {"id": terms["id"], "how": how, "accepted": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    with store_lock():
        found = installed()
        target = tree(entry["sha256"])
        if not target.is_dir():
            largest = max((size for _, size in recipes.downloads(entry)), default=0) if made else entry.get("size", 0)
            wanted = largest + entry.get("unpacked", 0) + RESERVE
            free = shutil.disk_usage(store()).free
            if wanted > RESERVE and free < wanted:
                raise ValueError(f"{label} needs {wanted >> 20} MiB in {store()} (its archive, its files and a "
                                 f"reserve); {free >> 20} MiB are free")
            if made:
                fetched = recipes.downloads(entry)
                out(f"sandbox-ai toolchain: building {label} on this machine: {len(fetched)} "
                    f"download{'s' if len(fetched) != 1 else ''} of its publisher "
                    f"({sum(size for _, size in fetched) >> 20} MiB), each checked against the recipe")
                recipes.build(entry, target, out, opener, case_sensitive=case_sensitive(store()))
            else:
                out(f"sandbox-ai toolchain: downloading {label}"
                    + (f" ({entry['size'] >> 20} MiB)" if entry.get("size") else "") + f" from {shown(entry['url'])}")
                archive = store() / f".download-{os.getpid()}-{entry['sha256'][:12]}"
                with contextlib.suppress(OSError):
                    os.unlink(archive)
                download(entry["url"], entry["sha256"], archive, opener)
                try:
                    out(f"sandbox-ai toolchain: unpacking {label}")
                    notes = []
                    with open(archive, "rb") as stream:
                        rootfs.unpack(stream, target, case_sensitive=case_sensitive(store()), notes=notes)
                    for note in notes:
                        out(f"sandbox-ai toolchain: {note}")
                finally:
                    with contextlib.suppress(OSError):
                        os.unlink(archive)
        missing = [path for path in entry["commands"].values() if not (target / path).is_file()]
        if missing:
            if not any(target == tree(other["sha256"]) for versions in found.values() for other in versions.values()):
                rootfs.remove(target)
            raise ValueError(f"{label}: its {'tree' if made else 'archive'} has no {missing[0]}, which its manifest "
                             "names as a command: not added")
        python_problem = python_path_problem(entry, target)
        if python_problem:
            if not any(target == tree(other["sha256"]) for versions in found.values() for other in versions.values()):
                rootfs.remove(target)
            raise ValueError(f"{label}: {python_problem}: not added")
        record = {**{key: value for key, value in entry.items() if key in KEYS}, "signed_by": signer,
                  "added": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **({"terms": agreed} if agreed else {})}
        found.setdefault(entry["name"], {})[entry["version"]] = record
        save_installed(found)
    return {**record, "path": str(target)}


def add(value, catalog=None, unsigned=False, out=print, fetch=None, opener=None, keys=None, accepted=False,
        mode=None, terminal=None, read=None):
    """`toolchain add NAME[@VERSION]`: the entry and the toolchains it requires, installed. ACCEPTED, MODE, TERMINAL,
    READ: how the license of one that is built here is accepted (install)."""
    name, version = spec(value)
    entries, _, problems = read_catalog(catalog, fetch, keys)
    for problem in problems:
        out(f"sandbox-ai toolchain: {shown(problem, 500)}")
    done, pending = [], [(name, version)]
    while pending:
        wanted, at = pending.pop(0)
        if wanted in [entry["name"] for entry in done]:
            continue
        entry = find_entry(entries, wanted, at, problems=problems)
        have = installed().get(wanted, {}).get(entry["version"])
        if have and have["sha256"] == entry["sha256"]:
            out(f"{wanted} {entry['version']} is in the store already")
            done.append(have)
        else:
            done.append(install(entry, unsigned, out, opener, accepted, mode, terminal, read,
                                given=str(value) if wanted == name else wanted))
            given = selector(wanted, entry["version"], installed().get(wanted) or {})
            out(f"added {wanted} {entry['version']} ({', '.join(entry['commands'])}): sandbox-ai AGENT --toolchain "
                f"{given}, or into a running sandbox: sandbox-ai toolchain attach RUN {given}")
            others = newest_first(set(installed().get(wanted) or {}) - {entry["version"]})
            if others:
                out(f"  the store has {wanted} {', '.join(others)} too: one version of it per sandbox, NAME alone is "
                    "the newest")
        required = [other for other in entry["requires"] if other not in [e["name"] for e in done]]
        if required:  # (said before they are downloaded: never a download nobody asked for without a word)
            out(f"{wanted} requires the toolchain{'s' if len(required) > 1 else ''} {' and '.join(required)}: "
                f"{'they are' if len(required) > 1 else 'it is'} added too")
        pending += [(other, None) for other in entry["requires"]]
    return done


def users_of(sha256, runs=None, records=False):
    """The names of the running sandboxes that have the tree SHA256 mounted; RECORDS: [(name, record, how it came:
    "added" during the run or "start")]."""
    net = module("net")
    runs = net.running() if runs is None else runs
    found = []
    for run, record in runs.items():
        held = [entry for entry in load(record) if entry.get("sha256") == sha256 and entry.get("state") == "attached"]
        if held:
            found.append((str(record.get("name") or run), record, "added" if held[0].get("source") == "added"
                          else "start"))
    return found if records else [name for name, _record, _how in found]


def remove(value, out=print, runs=None):
    """`toolchain remove NAME[@VERSION]`: every version of NAME, or the one; refused while a sandbox uses one."""
    name, version = spec(value)
    with store_lock():
        found = installed()
        versions = found.get(name) or {}
        taken = sorted(versions, key=version_key) if version is None else [version] if version in versions else \
            sorted((at for at in versions if selects(version, at)), key=version_key)
        if not taken:
            have = f" (it has {name} {', '.join(newest_first(versions))})" if versions else ""
            raise ValueError(f"the toolchain {shown(value)} is not in the store{have}; sandbox-ai toolchain list shows "
                             "the store")
        for at in taken:
            entry = versions[at]
            using = users_of(entry["sha256"], runs, records=True)
            if using:
                error = ValueError(f"{name} {at} is mounted in {', '.join(shown(run) for run, _, _ in using)}: detach "
                                   f"it there (sandbox-ai toolchain detach RUN {name}) or stop the sandbox first")
                error.holders = using  # (main asks once and detaches it there - or stops what got it at its start)
                raise error
            del versions[at]
            save_installed(found)
            if not any(other["sha256"] == entry["sha256"] for all_versions in found.values()
                       for other in all_versions.values()):
                module("mcp_rootfs").remove(tree(entry["sha256"]))
            out(f"removed {name} {at} from the store")


# --- the session's folder: the wrappers and the variables ------------------------------------------------------


def session_folder(session_dir):
    """The host's folder mounted at /opt/toolchains: toolchains/ of the run's session directory."""
    return Path(session_dir) / "toolchains"


def expanded(value, name):
    return value.replace("{prefix}", f"{MOUNT}/{name}")


def variables(entry):
    """[(variable, value for a shell: quoted, ${HOME} left to it)] of ENTRY: its env, then its caches (in HOME)."""
    name = entry["name"]
    lines = [(key, shlex.quote(expanded(value, name))) for key, value in entry.get("env", {}).items()
             if not refused_variable(key, value)]
    lines += [(key, '"${HOME}"/' + shlex.quote(path)) for key, path in entry.get("caches", {}).items()
              if not refused_variable(key)]
    return lines


def environment(entries):
    """{variable: value} of ENTRIES for the agent's environment at a start (the first toolchain that names a variable
    keeps it); the caches below the sandbox's HOME. A variable no toolchain sets is never among them (start_plan
    refuses such an entry before; this holds without it)."""
    env = {}
    for entry in entries:
        for key, value in entry.get("env", {}).items():
            if not refused_variable(key, value):
                env.setdefault(key, expanded(value, entry["name"]))
        for key, path in entry.get("caches", {}).items():
            if not refused_variable(key):
                env.setdefault(key, f"{SANDBOX_HOME}/{path}")
    return env


def default_lines(entry):
    return [f'[ -n "${{{key}+x}}" ] || export {key}={value}' for key, value in variables(entry)]


def wrapper(entry, command):
    """The wrapper of COMMAND: the toolchain's variables where they are not set, then the program itself (by its
    path, so that it finds its own files and sees its own name)."""
    name = entry["name"]
    program = shlex.quote(f"{MOUNT}/{name}/{entry['commands'][command]}")
    return "\n".join(["#!/bin/sh", f"# sandbox-ai: {command} of the toolchain {name} {entry['version']}",
                      *default_lines(entry), f'exec {program} "$@"', ""])


def commands_of(entries):
    """({command: entry} - the first toolchain that names a command keeps it -, notes on the others)."""
    owners, notes = {}, []
    for entry in entries:
        for command in entry["commands"]:
            if command in owners:
                other = owners[command]
                notes.append(f"{command} stays {other['name']}'s; {entry['name']}'s is "
                             f"{MOUNT}/{entry['name']}/{entry['commands'][command]}")
            else:
                owners[command] = entry
    return owners, notes


def write_file(path, text, mode):
    """TEXT at PATH, replaced in one step (a process that reads it sees the old or the new, never half)."""
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as stream:
        stream.write(text)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def write_session(folder, entries):
    """FOLDER (session_folder) for the attached ENTRIES, in their order: bin/ with one wrapper per command, env.sh,
    profile.sh, and an empty folder NAME as each mount point. Wrappers of what is no longer attached go; a mount
    point stays (something may still be mounted on it). The notes on commands two toolchains name."""
    folder = Path(folder)
    for directory in (folder, folder / "bin"):
        directory.mkdir(mode=0o755, exist_ok=True)
        os.chmod(directory, 0o755)
    for entry in entries:
        (folder / entry["name"]).mkdir(mode=0o755, exist_ok=True)
    owners, notes = commands_of(entries)
    wanted = {command: wrapper(entry, command) for command, entry in owners.items()}
    for path in sorted((folder / "bin").iterdir()):
        if path.name not in wanted:
            with contextlib.suppress(OSError):
                path.unlink()
    for command, text in wanted.items():
        path = folder / "bin" / command
        try:
            same = path.read_text() == text
        except (OSError, UnicodeDecodeError):
            same = False
        if not same:
            write_file(path, text, 0o755)
    lines = ["# sandbox-ai: the attached toolchains' variables, read by new shells (sandbox-ai toolchain)",
             f'case ":${{PATH}}:" in *:{BIN}:*) ;; *) PATH="{BIN}:${{PATH}}"; export PATH ;; esac']
    for entry in entries:
        lines += [f"# {entry['name']} {entry['version']}", *default_lines(entry)]
    lines += ["# the CPU limit as a count (sandbox-ai limits RUN --cpus N: cpu_count.py)",
              f"[ -r {CPUS_FILE} ] && . {CPUS_FILE}",
              "# the secrets given while it runs (sandbox-ai secrets give RUN NAME --env), last: they win",
              f"[ -r {SECRET_ENV_FILE} ] && . {SECRET_ENV_FILE}"]
    write_file(folder / "env.sh", "\n".join(lines) + "\n", 0o644)
    profile = folder / "profile.sh"
    if not profile.is_file() or profile.read_text() != PROFILE_TEXT:
        # Written once and in place: Podman mounts this very file at PROFILE_TARGET (a replaced file would not show).
        with open(profile, "w") as stream:
            stream.write(PROFILE_TEXT)
        os.chmod(profile, 0o644)
    return notes


# --- a start: --toolchain -------------------------------------------------------------------------------------


def resolved(values, found=None):
    """The installed entries of the --toolchain VALUES and of what they require, each name once, in the order given,
    a required one before the one that needs it. The version a value picks (NAME: the newest, NAME@VERSION) is the one
    of NAME, also where a toolchain requires it; two values that pick two versions of one toolchain - they would share
    its mount point - are refused."""
    found = installed() if found is None else found
    result, given = [], {}
    for value in values:
        name, version = spec(value)
        entry = chosen(found, name, version)
        if name in given and given[name][1]["version"] != entry["version"]:
            raise ValueError(f"--toolchain {given[name][0]} ({name} {given[name][1]['version']}) and {value} "
                             f"({name} {entry['version']}): one version of a toolchain per sandbox (both would be "
                             f"{MOUNT}/{name})")
        given[name] = (value, entry)

    def take(value, needed_by=None, seen=()):
        name, version = spec(value)
        if name in seen:
            raise ValueError(f"the toolchains {' and '.join(seen)} require each other")
        try:
            entry = given[name][1] if name in given else chosen(found, name, version)
        except ValueError as exc:
            raise ValueError(f"{exc}" + (f" ({needed_by} requires it)" if needed_by else "")) from None
        if any(other["name"] == name for other in result):
            return
        for required in entry["requires"]:
            take(required, name, (*seen, name))
        result.append(entry)
    for value in values:
        take(value)
    return result


def missing(values, found=None):
    """The --toolchain VALUES (NAME[@VERSION]) that are not in the store, and what the installed ones require that
    is not, each once as `toolchain add` takes it - what a start offers to add (fixes.py). A value that is no
    toolchain's name is left to resolved(), which says why."""
    found = installed() if found is None else found
    lacking, seen = [], set()

    def look(value):
        if value in seen:
            return
        seen.add(value)
        try:
            name, version = spec(value)
        except ValueError:
            return
        versions = found.get(name) or {}
        at = picked(versions, version)
        if at is None:
            lacking.append(str(value))
            return
        entry = versions[at]
        for other in entry.get("requires") or []:
            look(other)
    for value in values:
        look(value)
    return lacking


def start_plan(values, backend, own_image=True, strict=False, offline=False, mode=None, found=None, presets=(),
               glibc=host_glibc, has_library=host_has_library, policy_refuses=None, probe=None):
    """What the start does with --toolchain VALUES: {"entries": [the installed entries], "hosts": [...],
    "presets": [...] (opened with them), "closed": [...] (hosts and presets left closed), "notes": [...]}.
    ValueError for one that is not in the store or cannot run here. STRICT (the modes high and paranoid) and OFFLINE
    (--toolchain-offline, --offline) open nothing. PRESETS: the launcher's own (an unknown name is left out).
    POLICY_REFUSES(kind, value) ("host", NAME or "preset", NAME): True for what the administrator's policy does not
    take (its ceiling, an option it forbids) - left closed as well, said in a note. PROBE: needs_problem's. A refusal
    for what the image or the host lacks carries the Problem's "libraries" and "podman" (the launcher's fixes)."""
    entries, notes = resolved(values, found), []
    for entry in entries:
        unusable(entry)
    for entry in entries:
        why, note = needs_problem(entry, backend, own_image, glibc, has_library, probe)
        if why:
            error = ValueError(f"--toolchain {entry['name']}: {why}")
            error.libraries, error.podman = getattr(why, "libraries", ()), getattr(why, "podman", False)
            raise error
        if note:
            notes.append(f"note: toolchain {note}")
        if not entry.get("signed_by"):
            notes.append(f"warning: the toolchain {entry['name']} {entry['version']} was added unsigned: nobody "
                         "vouched for what it runs in the sandbox")
    hosts = list(dict.fromkeys(host for entry in entries for host in entry["hosts"]))
    wanted = list(dict.fromkeys(preset for entry in entries for preset in entry["allow"]))
    unknown = [preset for preset in wanted if presets and preset not in presets]
    wanted = [preset for preset in wanted if preset not in unknown]
    for preset in unknown:
        notes.append(f"note: a toolchain names the preset {preset}, which this sandbox-ai does not have: left out")
    closed = []
    if (strict or offline) and (hosts or wanted):
        closed = [*hosts, *(f"--allow-{preset}" for preset in wanted)]
        why = f"security mode {mode}" if strict else "offline"
        names = ", ".join(entry["name"] for entry in entries if entry["hosts"] or entry["allow"])
        notes.append(f"note: {why}: the registries of {names} stay closed ({', '.join(closed)})"
                     + (": a connection there is asked or refused as the mode does with any other" if strict else ""))
        hosts, wanted = [], []
    elif policy_refuses is not None and (hosts or wanted):
        # The administrator's policy binds every way of opening a host (its ceiling, a forbidden --allow-host or
        # --allow-PRESET): what it does not take stays closed - the toolchain is mounted all the same.
        held = [host for host in hosts if policy_refuses("host", host)] + \
            [f"--allow-{preset}" for preset in wanted if policy_refuses("preset", preset)]
        if held:
            hosts = [host for host in hosts if host not in held]
            wanted = [preset for preset in wanted if f"--allow-{preset}" not in held]
            closed = held
            notes.append(f"note: the administrator's policy: the registries {', '.join(held)} of the toolchains "
                         "stay closed (a connection there is asked or refused as the policy and the mode decide)")
    if not (strict or offline) and (hosts or wanted):
        names = ", ".join(entry["name"] for entry in entries if entry["hosts"] or entry["allow"])
        opened = ", ".join([*hosts, *(f"--allow-{preset}" for preset in wanted)])
        notes.append(f"note: the registries of {names} are opened: {opened} (--toolchain-offline keeps them "
                     "closed)")
    return {"entries": entries, "hosts": hosts, "presets": wanted, "closed": closed, "notes": notes}


def start_mounts(entries):
    """[(the store's tree, its place in the sandbox)] of a start's toolchains (read-only)."""
    return [(tree(entry["sha256"]), f"{MOUNT}/{entry['name']}") for entry in entries]


def plan_shown(plan):
    """A start's toolchains as the dry-run plan and run.json show them."""
    return [{"name": entry["name"], "version": entry["version"], "sha256": entry["sha256"],
             "sandbox": f"{MOUNT}/{entry['name']}", "mode": "ro", "commands": sorted(entry["commands"]),
             "signed_by": entry.get("signed_by")} for entry in plan["entries"]] if plan else []


# --- the run's toolchains: toolchains.json, toolchains.jsonl ---------------------------------------------------


def registry(record):
    return Path(record["directory"]) / "toolchains.json"


@contextlib.contextmanager
def locked(record):
    fd = os.open(Path(record["directory"]) / "toolchains.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW
                 | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def load(record):
    """[{"name", "version", "sha256", "source" (start, added), "state", "since", "manifest", "opened"}]."""
    try:
        data = json.loads(registry(record).read_text())
    except (OSError, ValueError, RecursionError, KeyError, TypeError):
        return []
    entries = data.get("toolchains") if isinstance(data, dict) else None
    return [entry for entry in entries if isinstance(entry, dict) and entry.get("state") in STATES
            and isinstance(entry.get("name"), str) and isinstance(entry.get("manifest"), dict)] \
        if isinstance(entries, list) else []


def save(record, entries):
    path = registry(record)
    temporary = path.with_name(".toolchains.json")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as stream:
        json.dump({"version": 1, "toolchains": entries}, stream)
    os.replace(temporary, path)


def registered(entry, source, opened=()):
    # (without a recipe's steps and texts: the run needs what is mounted, not how it was built)
    manifest = {key: value for key, value in entry.items() if key in KEYS and key != "recipe"}
    return {"name": entry["name"], "version": entry["version"], "sha256": entry["sha256"], "source": source,
            "state": "attached", "since": time.time(), "manifest": manifest, "signed_by": entry.get("signed_by"),
            "opened": list(opened)}


def record_start(directory, plan, log_dir=None, run=None):
    """The start's toolchains into the run's registry (the launcher, once the run's directory is there), and into
    toolchains.jsonl of its log directory: what was mounted, and which registries were opened or left closed."""
    if plan and plan["entries"]:
        entries = [registered(entry, "start") for entry in plan["entries"]]
        save({"directory": str(directory)}, entries)
        record = {"log_dir": str(log_dir) if log_dir else None, "run": run}
        for entry in entries:
            log(record, "start", entry)
        if plan.get("hosts") or plan.get("presets") or plan.get("closed"):
            log(record, "open" if not plan.get("closed") else "closed", None,
                names=[entry["name"] for entry in entries], hosts=plan.get("hosts") or None,
                presets=plan.get("presets") or None, closed=plan.get("closed") or None)


def attached(record):
    return [entry for entry in load(record) if entry["state"] == "attached"]


def log(record, event, entry=None, **fields):
    """One line of toolchains.jsonl in the run's log directory (none without one)."""
    directory = record.get("log_dir")
    if not directory:
        return
    line = {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, "run": record.get("run")}
    if entry:
        line.update(name=entry.get("name"), version=entry.get("version"), sha256=entry.get("sha256"),
                    source=entry.get("source"), signed_by=entry.get("signed_by"))
    line.update({key: value for key, value in fields.items() if value is not None})
    try:
        fd = os.open(Path(directory) / "toolchains.jsonl", os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW
                     | os.O_CLOEXEC, 0o600)
        with open(fd, "a") as stream:
            stream.write(json.dumps(line) + "\n")
    except OSError:
        pass


# --- the namespace helper (runs in a process of its own: setns needs a single thread) ---------------------------


def identity(path):
    """[device, inode] of the folder PATH itself (never through a link)."""
    info = os.lstat(path)
    return [info.st_dev, info.st_ino]


def mount_point(name, base_identity):
    """(fd of /opt/toolchains, fd of /opt/toolchains/NAME) in the current mount namespace, neither through a link.
    /opt/toolchains must be the session's folder (BASE_IDENTITY: device, inode): a sandbox started before toolchains
    has none, and nothing else is ever mounted on."""
    try:
        base = module("procinfo").open_path(MOUNT, os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise OSError(errno.ENOENT, f"the sandbox has no {MOUNT} of its own (started by a sandbox-ai without "
                                    "toolchains?): restart it with --toolchain") from None
    try:
        info = os.fstat(base)
        if [info.st_dev, info.st_ino] != list(base_identity):
            raise OSError(errno.ESTALE, f"{MOUNT} in the sandbox is not the folder of its session: nothing is "
                                        "mounted there (restart it with --toolchain)")
        target = module("procinfo").open_path(name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=base)
    except BaseException:
        os.close(base)
        raise
    return base, target


def covered(target, placeholder):
    """Something is mounted on the mount point: what opens there is not the session's empty folder (PLACEHOLDER)."""
    info = os.fstat(target)
    return [info.st_dev, info.st_ino] != list(placeholder)


def mount_at(c, name, tree_fd, base_identity, placeholder):
    ws = module("workspaces")
    base, target = mount_point(name, base_identity)
    try:
        if covered(target, placeholder):
            raise OSError(errno.EBUSY, f"{MOUNT}/{name} is mounted in the sandbox already")
        ws.check(c.syscall(SYS_MOVE_MOUNT, tree_fd, b"", target, b"", MOVE_MOUNT_F_EMPTY_PATH
                           | MOVE_MOUNT_T_EMPTY_PATH), f"mount {MOUNT}/{name}")
    finally:
        os.close(target)
        os.close(base)


def unmount_at(c, name, base_identity, placeholder, force=False):
    """Unmount /opt/toolchains/NAME of the current mount namespace: strictly first (the kernel refuses while a
    process runs from it or holds a file of it), FORCE detaches it then."""
    ws = module("workspaces")
    for _ in range(8):  # (an attach never stacks two; were there more, each goes)
        base, target = mount_point(name, base_identity)
        try:
            busy = covered(target, placeholder)
        finally:
            os.close(target)
            os.close(base)
        if not busy:
            return
        path = f"{MOUNT}/{name}".encode()
        if c.umount2(path, UMOUNT_NOFOLLOW) < 0:
            import ctypes  # (2 ms: only a detach that meets a busy mount)
            code = ctypes.get_errno()
            if code != errno.EBUSY:
                ctypes.set_errno(code)
                ws.check(-1, f"unmount {MOUNT}/{name}")
            if not force:
                raise BlockingIOError(errno.EBUSY, f"{MOUNT}/{name} is in use in the sandbox (a process runs from "
                                                   "it or has a file of it open): --force detaches it anyway")
            ws.check(c.umount2(path, MNT_DETACH | UMOUNT_NOFOLLOW), f"unmount {MOUNT}/{name}")


def helper(request, proc=PROC, c=None):
    """In this (fresh, single-threaded) process: enter the user namespace of REQUEST's "user", then mount "source"
    (op add: the store's tree, still "identity") read-only at /opt/toolchains/"name", or unmount it there (op
    remove), in the mount namespace of every pid of "targets". "starts": the processes' start times when they were
    found (a PID that names another process now is refused). An add that fails in one namespace is taken out of
    those it reached (exit status UNSURE when that fails too)."""
    ws = module("workspaces")
    c = c or ws.libc()
    op, name, targets = request["op"], request["name"], [int(pid) for pid in request["targets"]]
    if op not in ("add", "remove") or not NAME.fullmatch(str(name)) or name in RESERVED:
        raise OSError(errno.EINVAL, "not a toolchain request")
    user_pid, starts = int(request["user"]), request.get("starts") or {}
    user = os.open(Path(proc) / str(user_pid) / "ns" / "user", os.O_RDONLY | os.O_CLOEXEC)
    namespaces = [os.open(Path(proc) / str(pid) / "ns" / "mnt", os.O_RDONLY | os.O_CLOEXEC) for pid in targets]
    for pid in [user_pid, *targets]:  # after the namespaces were opened: what the descriptors hold is that process's
        if ws.start_time(pid, proc) is None or ws.start_time(pid, proc) != starts.get(str(pid)):
            raise OSError(errno.ESRCH, f"process {pid} of the sandbox is gone (its PID may name another process "
                                       "now): try again")
    ws.check(c.setns(user, CLONE_NEWUSER), "enter the sandbox's user namespace")
    trees = []
    if op == "add":
        # A mount namespace of our own, owned by the sandbox's user namespace, may clone the host's folder; each
        # namespace needs a clone of its own. Read-only, nosuid, nodev (workspaces.clone: without mount_setattr,
        # nothing).
        ws.check(c.unshare(CLONE_NEWNS), "a private mount namespace")
        trees = [ws.clone(c, request["source"], request["identity"], "ro") for _ in namespaces]
    reached = []
    try:
        for index, fd in enumerate(namespaces):
            ws.check(c.setns(fd, CLONE_NEWNS), "enter a mount namespace of the sandbox")
            if op == "add":
                mount_at(c, name, trees[index], request["base"], request["placeholder"])
            else:
                unmount_at(c, name, request["base"], request["placeholder"], bool(request.get("force")))
            reached.append(index)
    except OSError as exc:
        if op != "add" or not reached:
            raise
        failed = False
        for index in reached:
            try:
                ws.check(c.setns(namespaces[index], CLONE_NEWNS), "enter a mount namespace of the sandbox")
                unmount_at(c, name, request["base"], request["placeholder"], True)
            except OSError:
                failed = True
        if failed:
            raise ws.Unsure(exc.errno or errno.EIO, f"{exc.strerror or exc}; and it could not be taken out again of "
                                                    "every mount namespace it reached") from None
        raise
    return 0


def run_helper(op, found, name, source=None, tree_identity=None, base=None, placeholder=None, force=False,
               proc=PROC, runner=None):
    """Run helper() in a process of its own; (status, error text). Only the sandbox's own mount namespaces (never
    one the agent made), each PID with its start time."""
    ws = module("workspaces")
    targets = ws.own_namespaces(found, proc)
    if not targets:
        return 1, "no mount namespace of the sandbox found"
    starts = {str(pid): ws.start_time(pid, proc) for pid in [found["user"], *targets]}
    gone = [pid for pid, value in starts.items() if value is None]
    if gone:
        return 1, f"process {gone[0]} of the sandbox is gone (has it ended?)"
    request = {"op": op, "user": found["user"], "name": name, "targets": targets, "source": source,
               "identity": tree_identity, "base": base, "placeholder": placeholder, "force": force, "starts": starts}
    command = [sys.executable, "-I", str(Path(__file__)), "--internal-helper", json.dumps(request)]
    try:
        result = (runner or subprocess.run)(command, capture_output=True, text=True, timeout=60,
                                            stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return UNSURE if op == "add" else 1, "the helper did not finish within 60 s"
    return result.returncode, result.stderr.strip()[-500:]


def helper_main(argument):
    try:
        return helper(json.loads(argument))
    except BlockingIOError as exc:
        print(exc.strerror or str(exc), file=sys.stderr)
        return BUSY
    except OSError as exc:
        print(exc.strerror or str(exc), file=sys.stderr)
        return UNSURE if isinstance(exc, module("workspaces").Unsure) else 1


# --- attach, detach, list ---------------------------------------------------------------------------------------


def finder_default(record):
    return module("devices").sandbox_processes(record)


def check_policy(launcher=None):
    launcher = launcher or module("agent_sandbox")
    if any(str(entry).split("=", 1)[0] == "--toolchain" for entry in launcher.load_policy().get("forbid", [])):
        raise ValueError(f"--toolchain is not allowed by the administrator's policy ({launcher.POLICY_FILE})")


def open_network(record, hosts, presets, out=print, net_main=None):
    """Open HOSTS and PRESETS for the running sandbox as `sandbox-ai net allow` does (its checks: the run's security
    mode, the administrator's policy, the supervisor's own); True when they are open."""
    if not hosts and not presets:
        return True
    net_main = net_main or module("net").main
    argv = ["allow", str(record.get("run")), *(part for host in hosts for part in ("--allow-host", host)),
            *(f"--allow-{preset}" for preset in presets)]
    # (its refusal said with OUT too: "the reason above" is there for the app, which shows no standard error)
    return net_main(argv, out=out, brief=True, prog="toolchain attach", err=lambda line: out(f"  {line}")) == 0


def session_of(record):
    return module("workspaces").session_of(record)


def keep(record, value, add=True):
    """--toolchain VALUE in the saved options of the run's session (a restart starts with it), or taken out again."""
    name = session_of(record)
    if name is None:
        return False
    sessions = module("sessions")
    with sessions.session_lock(name):
        data = sessions.load(name)
        options = list(data.get("options", []))
        pairs = [i for i in range(len(options) - 1) if options[i] == "--toolchain"
                 and options[i + 1].partition("@")[0] == value.partition("@")[0]]
        if add and not pairs:
            options += ["--toolchain", value]
        elif not add and pairs:
            del options[pairs[-1]:pairs[-1] + 2]
        else:
            return bool(pairs) and add
        data["options"] = options
        sessions.save(name, data)
    return True


def refuse_live(record, value, why, keeper=keep, backend=None):
    """Refuse a live attach to RECORD that only a restart can give (WHY), keeping --toolchain VALUE in the run's
    session so that its next start has it: the restart is all that is left to do (BACKEND: the restart with it, the
    backend that runs it - Podman where Bubblewrap cannot; resume takes the launcher's options)."""
    session = session_of(record)
    if session and keeper(record, value):
        words = ["resume", session, "--restart", *(["--backend", backend] if backend else [])]
        error = ValueError(f"{shown(record.get('run'))} {why}. --toolchain {value} is kept in the session's options: "
                           f"its next start has it - restart it now with: sandbox-ai {' '.join(map(shown, words))}")
        error.code, error.restart = "restart", words  # (--json: live_refusal)
        raise error
    raise ValueError(f"{shown(record.get('run'))} {why}: start it with --toolchain {value} (sandbox-ai resume NAME "
                     f"--restart --toolchain {value})")


def catalog_refuses(values, catalog=None):
    """[(value, why)] of the toolchains VALUES (NAME[@VERSION], not in the store) that the signed catalog has not for
    this machine - another architecture only, another version, or not at all: `toolchain add` would refuse them, so
    they are said as that, not offered. [] when the catalog cannot be read (offline): the add then says it."""
    if not values:
        return []
    try:
        entries, _signature, problems = (catalog or read_catalog)()
    except (ValueError, OSError):
        return []
    refused = []
    for value in values:
        try:
            find_entry(entries, *spec(value), problems=problems)
        except ValueError as exc:
            refused.append((value, str(exc)))
    return refused


def attach_offered(record, value, offline=False, out=print, launcher=None, read=None, terminal=None, yes=False,
                   as_json=False, **kwargs):
    """`toolchain attach RUN VALUE` as typed: a toolchain (or one it requires) that is not in the store is offered
    to be added from the signed catalog first (fixes.py, as a start offers it: asked once on a terminal, your
    fix_questions; YES (--yes): added without asking; elsewhere refused with the command and --yes), then attached
    (user report 2026-12-25: the app builds what it needs - on the run's host). AS_JSON (--json): never asked - the
    refusal keeps its fixes for the program that reads it. READ, TERMINAL: for tests."""
    launcher = launcher or module("agent_sandbox")
    try:
        lacking = missing([value])
    except ValueError:
        lacking = []
    refused = catalog_refuses(lacking)
    if refused:  # (pyside6 on a Mac: the catalog has it for x86_64 only - no question whose add can only fail)
        raise ValueError("; ".join(f"the toolchain {shown(item)} is not in the store, and it cannot be added on this "
                                   f"host: {why}" for item, why in refused))
    if lacking:
        error = ValueError(f"the toolchain {', '.join(lacking)} is not in the store: sandbox-ai toolchain add "
                           f"{' '.join(lacking)}")
        error.fixes = [launcher.toolchain_fix(item) for item in lacking]
        if as_json and not yes:  # (--json: nobody is asked - the refusal goes out with its fixes, live_refusal)
            raise error
        launcher.offer_fixes(error, mode=record.get("mode") if isinstance(record.get("mode"), str) else None,
                             about=f"toolchain attach {value}", again="attach it again", terminal=terminal,
                             read=read, yes=yes, flag="--yes")
        out("sandbox-ai toolchain: what the attach lacked is there now: it goes on")
    return attach(record, value, offline=offline, out=out, launcher=launcher, **kwargs)


def live_probe(record, launcher):
    """needs_problem's PROBE for the running sandbox RECORD of Podman (on this host): what its container lacks."""
    if record.get("backend") != "podman" or record.get("podman_url") or not shutil.which("podman"):
        return None
    try:
        container = launcher.run_container(record)
    except (AttributeError, ValueError):
        return None
    return lambda libraries: image_lacks(["podman"], None, libraries, container=container)


def attach(record, value, offline=False, out=print, runner=None, finder=finder_default, found=None, launcher=None,
           net_main=None, glibc=host_glibc, has_library=host_has_library, own_image=None, keeper=keep, probe=None):
    """`toolchain attach RUN NAME[@VERSION]`: the installed toolchain (and what it requires) mounted into the running
    sandbox RECORD, its commands on PATH, its registries opened. The names attached."""
    launcher = launcher or module("agent_sandbox")
    check_policy(launcher)
    name, version = spec(value)
    plan = resolved([value], found)
    folder = session_folder(record.get("session_dir", ""))
    if launcher.machine_record(record):
        refuse_live(record, value, "runs in podman machine's VM: a toolchain cannot be mounted into it while it runs",
                    keeper)
    if record.get("podman_url"):
        refuse_live(record, value, "runs on another Podman service (--podman-url): a toolchain cannot be mounted "
                    "into it while it runs", keeper)
    if not (folder / "bin").is_dir():
        refuse_live(record, value, f"was started by a sandbox-ai without toolchains (it has no {MOUNT})", keeper)
    have = attached(record)
    target = next(entry for entry in plan if entry["name"] == name)
    wanted = [entry for entry in plan if not any(other["name"] == entry["name"] for other in have)]
    for entry in wanted:
        unusable(entry)
    for other in have:  # one attached by a sandbox-ai before a variable was refused: env.sh is written anew below
        unusable(other.get("manifest") or {}, " (attached)")
    for other in have:
        if other["name"] == name and other["version"] == target["version"]:
            raise ValueError(f"{name} {other['version']} is attached to {shown(record.get('run'))} already")
        if other["name"] == name:
            error = ValueError(f"{name} {other['version']} is attached to {shown(record.get('run'))}, not "
                               f"{shown(value)}: one version of a toolchain per sandbox (both would be "
                               f"{MOUNT}/{name}) - detach it first (sandbox-ai toolchain detach "
                               f"{shown(record.get('run'))} {name})")
            # (what detaches it, as a fix: --json gives it to the app, which detaches and attaches again - audit G7)
            fixes = getattr(launcher, "FIXES", None) or module("fixes")
            error.fixes = [fixes.fix(
                "toolchain", name, f"{name} {other['version']} is attached already (one version per sandbox)",
                f"detach {name} {other['version']} first", [["sandbox-ai", "toolchain", "detach",
                                                             str(record.get("run")), name]],
                duration="seconds", ident=f"toolchain-detach:{name}")]
            error.detach = {"name": name, "force": False, "question": f"detach {name} {other['version']} from "
                            f"{shown(record.get('run'))} and attach {shown(value)} instead"}
            raise error
    if own_image is None:
        own_image = not record.get("custom_image")
    if probe is None and own_image:
        probe = live_probe(record, launcher)
    for entry in wanted:
        problem, note = needs_problem(entry, record.get("backend"), own_image, glibc, has_library, probe)
        if problem:
            log(record, "refuse", {**entry, "source": "added"}, reason=problem)
            if getattr(problem, "libraries", ()):
                # (its image gets them only by a new start - which offers the image extended and built: kept in the
                # session's options, its restart offered; dead-end R05)
                refuse_live(record, value, f"runs an image without {', '.join(problem.libraries)}, which "
                            f"{entry['name']} needs", keeper)
            if getattr(problem, "podman", False) and record.get("backend") == "bwrap":
                # (Bubblewrap runs this host's own /usr: only Podman's image runs it - kept, the restart with Podman
                # offered, which offers Podman's install where it is not; dead-end R14: it was "use Podman" alone)
                refuse_live(record, value, f"runs with Bubblewrap: {problem}", keeper, backend="podman")
            raise ValueError(problem)
        if note:
            out(f"  note: {note}")
        if not entry.get("signed_by"):
            out(f"  warning: {entry['name']} {entry['version']} was added unsigned: nobody vouched for what it runs "
                "in the sandbox")
    processes = finder(record)
    if not processes:
        raise ValueError("the sandbox's processes were not found (has it ended?)")
    done = []
    with locked(record):
        entries = load(record)
        for entry in wanted:
            if any(other["name"] == entry["name"] and other["state"] == "attached" for other in entries):
                continue
            source = tree(entry["sha256"])
            point = folder / entry["name"]
            point.mkdir(mode=0o755, exist_ok=True)
            if point.is_symlink() or any(point.iterdir()):
                raise ValueError(f"{point} is not the empty folder a toolchain is mounted on")
            status, error = run_helper("add", processes, entry["name"], str(source), identity(source),
                                       identity(folder), identity(point), runner=runner)
            if status:
                log(record, "error", {**entry, "source": "added"}, reason=error)
                failed = ValueError(f"could not attach {entry['name']}: {error or 'the helper failed'}"
                                    + ("; it may still be mounted in a part of the sandbox: sandbox-ai toolchain "
                                       f"detach {shown(record.get('run'))} {entry['name']} --force"
                                       if status == UNSURE else ""))
                if status == UNSURE:  # (main asks for the forced detach and does it - dead-end r9)
                    failed.detach = {"name": entry["name"], "force": True, "question": f"detach what is left of "
                                     f"{entry['name']} in {shown(record.get('run'))} now (--force)"}
                raise failed
            item = registered(entry, "added")
            entries = [other for other in entries if other["name"] != entry["name"]] + [item]
            save(record, entries)
            log(record, "attach", item)
            done.append(item)
        if not done:
            raise ValueError(f"{name} is attached to {shown(record.get('run'))} already")
        active = [entry["manifest"] for entry in entries if entry["state"] == "attached"]
        for note in write_session(folder, active):
            out(f"  note: {note}")
    for item in done:
        entry = item["manifest"]
        out(f"attached {entry['name']} {entry['version']} to {shown(record.get('run'))} at {MOUNT}/{entry['name']}, "
            f"read-only: {', '.join(sorted(entry['commands']))}")
    hosts = list(dict.fromkeys(host for item in done for host in item["manifest"]["hosts"]))
    presets = [preset for preset in dict.fromkeys(p for item in done for p in item["manifest"]["allow"])
               if preset in launcher.PRESETS]
    if hosts or presets:
        shown_hosts = ", ".join([*hosts, *(f"--allow-{preset}" for preset in presets)])
        if offline:  # (what --offline means: a note of what worked)
            noted(out)(f"  --offline: its registries stay closed ({shown_hosts})")
        elif open_network(record, hosts, presets, out, net_main):
            with locked(record):
                entries = load(record)
                for entry in entries:
                    if entry["state"] == "attached" and entry["name"] in [item["name"] for item in done]:
                        entry["opened"] = [*entry["manifest"]["hosts"],
                                           *(f"--allow-{p}" for p in entry["manifest"]["allow"] if p in presets)]
                save(record, entries)
            log(record, "open", None, names=[item["name"] for item in done], hosts=hosts, presets=presets)
            out(f"  opened its registries: {shown_hosts} (take them back: sandbox-ai net revoke)")
        else:
            log(record, "closed", None, names=[item["name"] for item in done], hosts=hosts, presets=presets)
            out(f"  its registries stay closed ({shown_hosts}): what the sandbox may reach did not change (the "
                "reason above); the toolchain is mounted and works without them")
    # What was kept and where to look: notes of what worked (launcher.log; said in debug mode only).
    if keeper(record, value):
        noted(out)("  kept in the session's options: a restart starts with it")
    noted(out)("  commands the agent starts from now on find it; a shell that is open reads its variables with: "
               f". {ENV_FILE}")
    module("intro").refreshed(record, out)  # /sandbox/session/INTRO.md names it (a run with an intro)
    return [item["name"] for item in done]


def detach(record, value, force=False, out=print, runner=None, finder=finder_default, keeper=keep):
    """`toolchain detach RUN NAME`: the wrappers first (nothing new starts from it), then the unmount."""
    name, _ = spec(value)
    with locked(record):
        entries = load(record)
        matches = [entry for entry in entries if entry["name"] == name and entry["state"] == "attached"]
        if not matches:
            raise ValueError(f"{name} is not attached to {shown(record.get('run'))}")
        entry = matches[0]
        if entry.get("source") != "added":
            # (it leaves the session's options, and the restart that is then all that is left is offered - main;
            # dead-end R05: it was a refusal without a way on)
            session = session_of(record)
            if session and keeper(record, name, False):
                error = ValueError(f"{name} was given at the start of {shown(record.get('run'))} and stays for this "
                                   f"run; it is out of the session's options now: its next start is without it - "
                                   f"restart it now with: sandbox-ai resume {shown(session)} --restart")
                error.code, error.restart = "restart", ["resume", session, "--restart"]
                raise error
            raise ValueError(f"{name} was given at the start of {shown(record.get('run'))} and stays for the run "
                             "(toolchains attached during the run can be detached)")
        needing = [other["name"] for other in entries if other["state"] == "attached"
                   and name in (other["manifest"].get("requires") or [])]
        if needing:
            error = ValueError(f"{', '.join(needing)} requires {name}: detach it first")
            error.needing = needing  # (main asks once and detaches them first - dead-end R05)
            raise error
        processes = finder(record)
        if not processes:
            raise ValueError("the sandbox's processes were not found (has it ended?)")
        folder = session_folder(record["session_dir"])
        rest = [other["manifest"] for other in entries if other["state"] == "attached" and other is not entry]
        write_session(folder, rest)
        status, error = run_helper("remove", processes, name, base=identity(folder),
                                   placeholder=identity(folder / name), force=force, runner=runner)
        if status:
            # Still mounted: its commands come back (nothing is half-detached).
            write_session(folder, [other["manifest"] for other in entries if other["state"] == "attached"])
            log(record, "error", entry, reason=error)
            raise ValueError(f"could not detach {name}: {error or 'the helper failed'}")
        entry.update(state="removed", since=time.time())
        save(record, entries)
    with contextlib.suppress(OSError):
        (folder / name).rmdir()
    log(record, "detach", entry, force=force or None)
    keeper(record, name, False)
    out(f"detached {name} from {shown(record.get('run'))}"
        + (f"; the hosts opened with it stay open until the run ends (sandbox-ai net revoke "
           f"{shown(record.get('run'))} ...)" if entry.get("opened") else ""))
    module("intro").refreshed(record, out)


def run_listing(record):
    """A running sandbox's toolchains as `toolchain list --run RUN --json` shows them."""
    return [{"name": entry["name"], "version": entry["version"], "source": entry.get("source"),
             "state": entry["state"], "sandbox": f"{MOUNT}/{entry['name']}", "sha256": entry["sha256"],
             "commands": sorted(entry["manifest"].get("commands") or {}), "opened": entry.get("opened") or [],
             "signed_by": entry.get("signed_by"),
             "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(entry.get("since") or 0))}
            for entry in load(record) if entry["state"] == "attached"]


def store_listing(found=None, runs=None):
    """The store as `toolchain list --json` shows it: one item per installed version, with the running sandboxes
    that have it mounted."""
    found = installed() if found is None else found
    if runs is None:
        try:
            runs = module("net").running()
        except Exception:  # noqa: BLE001 - the store is listed all the same
            runs = {}
    return [{"name": name, "version": version, "toolchain": selector(name, version, versions), "arch": entry["arch"],
             "title": entry["title"],
             "description": entry["description"], "license": entry["license"], "sha256": entry["sha256"],
             "size": entry["unpacked"] or entry["size"], "commands": sorted(entry["commands"]),
             "hosts": entry["hosts"], "allow": entry["allow"], "needs": entry["needs"],
             "requires": entry["requires"], "signed_by": entry.get("signed_by"), "added": entry.get("added"),
             "used_by": users_of(entry["sha256"], runs), "refused": entry.get("refused"),
             "recipe": bool(entry.get("recipe")), "terms": terms_shown(entry)}
            for name, versions in sorted(found.items())
            for version, entry in sorted(versions.items(), key=lambda item: version_key(item[0]))]


def signature_problem(signature):
    """(what is said, [fixes]) of a catalog SIGNATURE ({"state", "reason"}) that is not good - why its toolchains are
    not offered, and what makes the check possible: ssh-keygen installed (a fix of root's, shown: fixes.tool_fix).
    A .sig not reachable, no trusted key, or a bad signature: said; read again later or update sandbox-ai there
    (audit 5 F1/F2: the whole catalog went without a word). ("", []) for a good one."""
    if (signature or {}).get("state") == "good":
        return "", []
    reason = str((signature or {}).get("reason") or "not signed")
    said = f"its signature cannot be verified ({reason}): its toolchains are not offered"
    if "ssh-keygen" in reason:
        return said, [module("fixes").tool_fix(["ssh-keygen"], "ssh-keygen is not installed on this host, so the "
                                                               "signed catalogs cannot be checked")]
    if "no signing key is trusted" in reason:
        return said + " - a newer sandbox-ai brings the keys (sandbox-ai update)", []
    if "cannot be read" in reason:
        return said + " - read it again once the network reaches it", []
    return said, []


def elsewhere(entries, arch=None):
    """[{"name", "arch": [...]}] of the catalog's toolchains it has only for other machines than this one (ARCH):
    said by the listing, never silently left out (audit 5 F3: pyside6 on an arm64 Mac)."""
    arch = arch or machine()
    here = {entry["name"] for entry in entries if entry["arch"] == arch}
    found = {}
    for entry in entries:
        if entry["name"] not in here:
            found.setdefault(entry["name"], set()).add(entry["arch"])
    return [{"name": name, "arch": sorted(arches)} for name, arches in sorted(found.items())]


def catalog_listing(entries, found=None, arch=None):
    """The catalog as `toolchain catalog --json` shows it: the entries of this machine's architecture, newest
    version of a name first, with whether each is in the store and whether its catalog is signed. "toolchain": what
    `toolchain add` and --toolchain take for it (jdk for the newest, jdk@17 for an older line)."""
    found = installed() if found is None else found
    arch = arch or machine()
    rows = []
    here = [entry for entry in entries if entry["arch"] == arch]
    for entry in sorted(here, key=lambda e: (e["name"], [-n for n in version_key(e["version"])[0]])):
        have = found.get(entry["name"], {}).get(entry["version"])
        versions = {*(e["version"] for e in here if e["name"] == entry["name"]), *(found.get(entry["name"]) or {})}
        rows.append({"name": entry["name"], "version": entry["version"],
                     "toolchain": selector(entry["name"], entry["version"], versions), "arch": entry["arch"],
                     "title": entry["title"], "description": entry["description"], "license": entry["license"],
                     "homepage": entry["homepage"], "size": entry["size"], "unpacked": entry["unpacked"],
                     "commands": sorted(entry["commands"]), "hosts": entry["hosts"], "allow": entry["allow"],
                     "needs": entry["needs"], "requires": entry["requires"],
                     "signed": (entry.get("_signature") or {}).get("state") == "good",
                     "installed": bool(have and have["sha256"] == entry["sha256"]),
                     # built on this machine from its publisher's downloads, after its license was accepted
                     "recipe": bool(entry.get("recipe")), "terms": terms_shown(entry)})
    return rows


def terms_shown(entry):
    """{"id", "title", "by", "url", "option"[, "accepted", "how"]} of the license a toolchain built on this machine
    asks you to accept (or that was accepted for it), or None."""
    terms = module("toolchain_recipes").terms_of(entry) if entry.get("recipe") else None
    if not terms:
        return None
    agreed = entry.get("terms") if isinstance(entry.get("terms"), dict) else {}
    return {**{key: terms[key] for key in ("id", "title", "by", "url", "option")},
            **{key: agreed[key] for key in ("accepted", "how") if agreed.get(key)}}


def built_here_lines(rows):
    """What the catalog's table says below it of the toolchains that are built on this machine."""
    lines = []
    for row in rows:
        if row.get("recipe") and not any(line.startswith(f"{row['name']} is ") for line in lines):
            terms = row.get("terms")
            lines.append(f"{row['name']} is built on this machine from its publisher's downloads (a signed recipe, "
                         "no archive of ours)" + (
                             f": it is under the {terms['title']} ({terms['url']}), which you accept when you add "
                             f"it - asked on a terminal, or sandbox-ai toolchain add {row['name']} {terms['option']}"
                             if terms else ""))
    return lines


def table(rows, out, right=()):
    """ROWS (the first: the headers) as textout's grid at the left edge: the sizes right-aligned, the last column
    wrapped at the terminal's width, "yes" and "NO" in their state's colour."""
    t = module("textout")
    t.grid(rows[0], [[t.state(cell) if cell in ("yes", "NO") else cell for cell in row] for row in rows[1:]],
           right=right, out=out, indent=0)


def size_shown(value):
    """VALUE bytes as every command says a size ("2.8 GiB", "48.3 MiB": textout.size_text - "2827 MiB" before)."""
    return module("textout").size_text(value) if value else "-"


def needs_shown(needs, requires=(), brief=False):
    """What an entry needs of the host (glibc, libraries) and the toolchains it requires (added with it); BRIEF: more
    than 3 libraries as their count (a table's cell)."""
    libraries = list(needs.get("libraries") or [])
    if brief and len(libraries) > 3:
        libraries = [f"{len(libraries)} libraries"]
    parts = ([f"glibc {needs['glibc']}+"] if needs.get("glibc") else []) + libraries
    host = ", ".join(parts) or ("" if requires else "nothing but the kernel")
    others = f"the toolchain{'s' if len(requires) > 1 else ''} {', '.join(requires)}" if requires else ""
    return "; ".join(part for part in (host, others) if part)


def show_lines(entry):
    """`toolchain show`'s lines: its name, version and machine as the heading, then its fields aligned (a long one
    wrapped at the terminal's width) - before: "  key: value" lines of every width."""
    t = module("textout")
    lines = [t.style(f"{entry['name']} {entry['version']} ({entry['arch']})", "accent")
             + (f"  {shown(entry['title'])}" if entry.get("title") else "")]
    if entry.get("description"):
        t.paragraph(shown(entry["description"], 1000), out=lines.append, indent=2)
    signer = entry.get("signed_by") or (entry.get("_signature") or {}).get("signer")
    unsigned = "nobody (added unsigned)" if "path" in entry else "nobody: its catalog is not signed by a trusted key"
    fields = [("licence", f"{shown(entry.get('license') or '-')}   {shown(entry.get('homepage') or '')}".rstrip()),
              ("in the sandbox", f"{MOUNT}/{entry['name']} (read-only)"),
              ("commands", ", ".join(f"{command} ({path})" for command, path in entry["commands"].items())),
              ("variables", ", ".join([*(f"{key}={expanded(value, entry['name'])}" for key, value in entry["env"].items()),
                                       *(f"{key}=~/{path}" for key, path in entry["caches"].items())]) or "none"),
              ("opens", ", ".join([*entry["hosts"], *(f"--allow-{preset}" for preset in entry["allow"])]) or "nothing"),
              ("needs", needs_shown(entry["needs"])
               + (f"; the toolchains {', '.join(entry['requires'])}" if entry["requires"] else "")),
              *([("archive", t.home_short(shown(entry["url"])))] if not entry.get("recipe") else
                [("archive", "none: built on this machine from its publisher's downloads (a signed recipe):"),
                 *(("", f"{shown(url)} ({size} bytes)") for url, size in module("toolchain_recipes").downloads(entry))]),
              ("sha256", entry["sha256"] + (" (of the recipe)" if entry.get("recipe") else "")),
              ("signed by", signer or t.style(unsigned, "warn"))]
    terms = terms_shown(entry)
    if terms:
        fields.append(("license", f"{terms['title']} ({terms['url']}), " + (
            f"accepted {terms['accepted']} ({'with ' + terms['option'] if terms.get('how') == 'option' else 'asked'})"
            if terms.get("accepted") else f"accepted when you add it (asked, or {terms['option']})")))
    if "path" in entry:
        fields.append(("store", t.home_short(entry["path"])))
    for source in entry.get("sources") or []:
        fields.append(("from", f"{shown(source['url'])} sha256 {source['sha256']}"
                               + (f" ({shown(source['signature'])})" if source.get("signature") else "")))
    t.fields(fields, out=lines.append)
    return lines


# --- command line ---------------------------------------------------------------------------------------------


def help_style(prog):
    """The layout of this command's help, the one of every command with subcommands (helpstyle.py)."""
    loaded = sys.modules.get("sandbox_ai_helpstyle")
    if loaded is None:
        spec_ = importlib.util.spec_from_file_location("sandbox_ai_helpstyle", HERE / "helpstyle.py")
        loaded = importlib.util.module_from_spec(spec_)
        spec_.loader.exec_module(loaded)
        sys.modules["sandbox_ai_helpstyle"] = loaded
    return loaded.CommandsFormatter(prog)


HELP_EPILOG = """Steps:
  1. sandbox-ai toolchain catalog                what there is for this machine (every version)
  2. sandbox-ai toolchain add NAME               download, check, keep it (+ what it needs)
     NAME@VERSION: another version (jdk@17, python@3.12), kept beside the others;
     android-sdk (a license): --accept-android-sdk-license
  3. sandbox-ai AGENT --toolchain NAME           a start with it (repeatable)
  4. sandbox-ai toolchain attach RUN NAME        or into a sandbox that runs, without a restart
  5. sandbox-ai toolchain detach RUN NAME        out of it again (--force while it is in use)

What keeps it safe: only an entry of the signed catalog (--unsigned: one of your own, said at every start), its
archive checked against the entry's SHA-256 before it is unpacked; read-only at /opt/toolchains/NAME, its commands
first on the agent's PATH. Its registries are opened as `sandbox-ai net allow` opens hosts (not in high and
paranoid; --offline: none).

How it works inside (the format, the checks, the threat model): docs/TOOLCHAINS_DESIGN.md."""


def parser():
    parser = argparse.ArgumentParser(prog="sandbox-ai toolchain", description=__doc__.split("\n\n")[0],
                                     formatter_class=help_style, epilog=HELP_EPILOG)
    commands = parser.add_subparsers(dest="command", required=True)
    catalog = commands.add_parser("catalog", help="what the signed catalog offers for this machine")
    catalog.add_argument("--json", action="store_true", help="as JSON")
    catalog.add_argument("--catalog", metavar="FILE_OR_URL", help="another catalog (its signature is checked too)")
    adder = commands.add_parser("add", help="download a toolchain, check it, unpack it into the store")
    adder.add_argument("name", metavar="NAME[@VERSION]")
    adder.add_argument("--catalog", metavar="FILE_OR_URL", help="another catalog (its signature is checked too)")
    adder.add_argument("--unsigned", action="store_true",
                       help="take an entry of a catalog that is not signed by a trusted key (never one whose "
                            "signature is bad)")
    adder.add_argument("--accept-android-sdk-license", action="store_true",
                       help="for android-sdk, which is built on this machine from Google's downloads: you accept the "
                            "Android Software Development Kit License Agreement "
                            "(https://developer.android.com/studio/terms) - without it the question is asked on a "
                            "terminal, never in the modes high and paranoid")
    lister = commands.add_parser("list", help="the store; --run: a running sandbox's toolchains")
    lister.add_argument("--run", metavar="RUN", nargs="?", const="", help="the toolchains of a running sandbox")
    lister.add_argument("--json", action="store_true", help="as JSON")
    shower = commands.add_parser("show", help="a toolchain's manifest: commands, variables, hosts, needs, sources")
    shower.add_argument("name", metavar="NAME[@VERSION]")
    shower.add_argument("--json", action="store_true", help="as JSON")
    shower.add_argument("--catalog", metavar="FILE_OR_URL", help="another catalog (for one not in the store)")
    remover = commands.add_parser("remove", help="take a toolchain out of the store")
    remover.add_argument("name", metavar="NAME[@VERSION]")
    updater = commands.add_parser("update", help="the newest version of each installed line (signature checked)",
                                  description="Each installed line (jdk@17, python@3.12, node@22) whose catalog - read "
                                              "now, its signature checked as add checks it - has a newer version of "
                                              "it gets that version beside the old one; the old one is removed once "
                                              "no running sandbox mounts it. Another line is never taken by itself "
                                              "(sandbox-ai toolchain add NAME@LINE). Asked first.")
    updater.add_argument("names", nargs="*", metavar="NAME[@LINE]", help="these (default: every installed line)")
    updater.add_argument("--check", action="store_true", help="only say what would change")
    updater.add_argument("-y", "--yes", action="store_true", help="without the question (scripts)")
    updater.add_argument("--keep", action="store_true", help="keep the replaced versions in the store")
    updater.add_argument("--catalog", metavar="FILE_OR_URL", help="another catalog (its signature is checked too)")
    updater.add_argument("--unsigned", action="store_true",
                         help="a toolchain added unsigned: take its unsigned catalog's newer version (never in the "
                              "security modes high and paranoid; never one whose signature is bad)")
    updater.add_argument("--accept-android-sdk-license", action="store_true",
                         help="for android-sdk: you accept its license (asked otherwise, unless it was accepted for "
                              "the version it replaces)")
    updater.add_argument("--json", action="store_true", help="as JSON")
    attacher = commands.add_parser("attach", help="mount a toolchain into a running sandbox, its commands on PATH")
    attacher.add_argument("args", nargs="+", metavar="[RUN] NAME[@VERSION]")
    attacher.add_argument("--offline", action="store_true", help="do not open its registries")
    attacher.add_argument("--yes", "-y", action="store_true",
                          help="one that is not in the store is added from the signed catalog first, without asking "
                               "(asked on a terminal otherwise)")
    attacher.add_argument("--json", action="store_true",
                          help="a refusal as one JSON object on standard output, with what fixes it (for programs)")
    detacher = commands.add_parser("detach", help="take a toolchain out of a running sandbox again")
    detacher.add_argument("args", nargs="+", metavar="[RUN] NAME")
    detacher.add_argument("--force", action="store_true",
                          help="also while a process of the sandbox runs from it or has a file of it open")
    return parser


def newer_offered(argv, what="a newer sandbox-ai brings what this one lacks"):
    """The update a refusal or a listing names ("a newer sandbox-ai ...: sandbox-ai update"): sandbox-ai's own signed
    update asked once on a terminal and run here, then `toolchain ARGV` again in the updated one. Its exit status;
    None when nobody was asked or it was declined (dead-end r9)."""
    fixes = module("fixes")
    updated = fixes.next_offered(f"{what}: update it", ["sandbox-ai", "update"])
    if updated is None:
        return None
    return updated or fixes.run_one(["sandbox-ai", "toolchain", *argv], True)[0]


def main(argv, out=print):
    args = parser().parse_args(argv)
    try:
        if args.command == "catalog":
            entries, signature, problems = read_catalog(args.catalog)
            rows = catalog_listing(entries)
            if args.json:
                said, fixes = signature_problem(signature)
                out(json.dumps({"toolchains": rows, "signature": signature, "problems": problems,
                                "arch": machine(), "elsewhere": elsewhere(entries),
                                "signature_problem": said, "signature_fixes": fixes}, indent=2))
                return 0
            for problem in problems:
                print(f"sandbox-ai toolchain: {shown(problem, 500)}", file=sys.stderr)
            state = f"signed by {signature['signer']}" if signature["state"] == "good" else \
                f"NOT signed by a trusted key ({signature.get('reason')})"
            module("textout").paragraph(f"the catalog is {state}", "ok" if signature["state"] == "good" else "bad", out)
            if "no signing key is trusted" in str(signature.get("reason") or "") and newer_offered(argv) is not None:
                return 0  # (a newer sandbox-ai brings the keys: updated after one question, the catalog shown again)
            if not rows:
                out(f"it has no toolchain for this machine ({machine()})")
                return 0
            # (NEEDS - a list of libraries, 300 characters for qt - in short, and left out where the terminal is too
            #  narrow for it: the table ran to 370 of 80 columns; toolchain show NAME says it whole; cli review R5)
            headers, cells = module("textout").fit_columns(["NAME", "VERSION", "SIZE", "NEEDS", "IN STORE", "COMMANDS"], [
                [row["toolchain"], row["version"], size_shown(row["unpacked"] or row["size"]),
                 needs_shown(row["needs"], row.get("requires"), brief=True),
                 "yes" if row["installed"] else "-", ", ".join(row["commands"][:8])
                 + (" ..." if len(row["commands"]) > 8 else "")] for row in rows], [3])
            table([headers, *cells], out, right=(2,))
            t = module("textout")
            for line in built_here_lines(rows):
                t.paragraph(line, out=out)
            other = elsewhere(entries)
            if other:  # (never silently left out: what this machine cannot have, and where it is)
                t.paragraph("only for other machines: " + ", ".join(f"{item['name']} ({', '.join(item['arch'])})"
                                                                    for item in other), "muted", out)
            older = next((row for row in rows if "@" in row["toolchain"]), None)
            if older:
                t.paragraph(f"NAME is what `sandbox-ai toolchain add` and --toolchain take: {older['name']} for its "
                            f"newest, {older['toolchain']} for {older['version']}", "muted", out)
            return 0
        if args.command == "add":
            add(args.name, args.catalog, args.unsigned, out=out, accepted=args.accept_android_sdk_license,
                mode=default_mode())
            return 0
        if args.command == "remove":
            try:
                remove(args.name, out=out)
            except ValueError as exc:
                # (mounted in a running sandbox: asked once - No first, it takes the commands away there - then
                # detached there, or that sandbox stopped where it came with its start, and removed; dead-end R05)
                holders = getattr(exc, "holders", None)
                stops = [run for run, _record, how in holders or [] if how == "start"]
                runs = ", ".join(shown(run) for run, _, _ in holders or [])
                if not holders or not module("fixes").choice_asked(
                        f"detach it from {runs}" + (f" (stops {', '.join(map(shown, stops))}: given at its start)"
                                                    if stops else "") + ", then remove it"):
                    raise
                print(f"sandbox-ai toolchain: {shown(str(exc), 4000)}", file=sys.stderr)
                for run, record, how in holders:
                    if how == "added":
                        detach(record, spec(args.name)[0], out=out)
                    elif module("fixes").run_one(["sandbox-ai", "stop", run], True)[0] != 0:
                        raise ValueError(f"{shown(run)} was not stopped: {spec(args.name)[0]} stays in the store") \
                            from None
                remove(args.name, out=out)
            return 0
        if args.command == "update":
            say = (lambda text: print(text, file=sys.stderr)) if args.json else out
            result = update(args.names, args.catalog, check=args.check, yes=args.yes, unsigned=args.unsigned,
                            keep=args.keep, out=say, accepted=args.accept_android_sdk_license)
            if args.json:
                out(json.dumps(result, indent=2))
            return 0
        if args.command == "show":
            name, version = spec(args.name)
            try:
                entry = chosen(installed(), name, version, usable=False)
            except ValueError:
                listed, _, problems = read_catalog(args.catalog)
                entry = find_entry(listed, name, version, problems=problems)
            out(json.dumps({key: value for key, value in entry.items() if not key.startswith("_")}, indent=2)
                if args.json else "\n".join(show_lines(entry)))
            return 0
        net = module("net")
        if args.command == "list" and args.run is None:
            rows = store_listing()
            if args.json:
                out(json.dumps(rows, indent=2))
            elif not rows:
                out(module("textout").style("no toolchain is in the store (sandbox-ai toolchain catalog, then: "
                                            "sandbox-ai toolchain add NAME)", "muted"))  # (muted: review R4)
            else:
                table([["NAME", "VERSION", "SIZE", "SIGNED", "USED BY", "COMMANDS"], *(
                    [row["toolchain"], row["version"], size_shown(row["size"]), "yes" if row["signed_by"] else "NO",
                     ", ".join(map(shown, row["used_by"])) or "-", ", ".join(row["commands"][:8])
                     + (" ..." if len(row["commands"]) > 8 else "")] for row in rows)], out, right=(2,))
            for row in rows:
                if row["refused"]:
                    module("textout").paragraph(
                        f"refused: {row['name']} {row['version']}: {row['refused']} - not mounted; sandbox-ai "
                        f"toolchain remove {row['name']}@{row['version']}", "bad", out)
            return 0
        if args.command == "list":
            runs = net.running()
            if args.json and not args.run and not runs:
                out("[]")
                return 0
            record = net.choose(runs, args.run or None, command="toolchain list")
            rows = run_listing(record)
            if args.json:
                out(json.dumps(rows, indent=2))
            elif not rows:
                out(f"no toolchain is attached to {shown(record.get('run'))}")
            else:
                table([["NAME", "VERSION", "GIVEN", "AT", "COMMANDS"], *(
                    [row["name"], row["version"], "at the start" if row["source"] == "start" else "during the run",
                     row["sandbox"], ", ".join(row["commands"][:8]) + (" ..." if len(row["commands"]) > 8 else "")]
                    for row in rows)], out)
            return 0
        if len(args.args) > 2:
            raise ValueError(f"give [RUN] NAME{'[@VERSION]' if args.command == 'attach' else ''}")
        run, value = args.args if len(args.args) == 2 else (None, args.args[0])
        try:
            record = net.choose(net.running(), run, command=f"toolchain {args.command}")
        except ValueError as exc:
            if not (args.command == "attach" and args.json):
                raise
            # (a RUN that does not run: the refusal as JSON too - it printed nothing on standard output; audit r2, C17)
            print(f"sandbox-ai toolchain: {shown(str(exc), 4000)}", file=sys.stderr)
            return module("agent_sandbox").live_refused(exc, out=out)
        if args.command == "attach":
            try:
                try:
                    attach_offered(record, value, offline=args.offline, out=out, yes=args.yes, as_json=args.json)
                except ValueError as exc:
                    # (another version attached, or a mount left half: its detach asked - No first, it takes the
                    # commands away from the running sandbox - and done here, then the attach again; dead-end r9)
                    detaching = getattr(exc, "detach", None)
                    if args.json or not detaching or not module("fixes").choice_asked(detaching["question"]):
                        raise
                    print(f"sandbox-ai toolchain: {shown(str(exc), 4000)}", file=sys.stderr)
                    detach(record, detaching["name"], force=detaching["force"], out=out)
                    attach_offered(record, value, offline=args.offline, out=out, yes=args.yes, as_json=args.json)
            except ValueError as exc:
                if not args.json:
                    raise
                mode = record.get("mode") if isinstance(record.get("mode"), str) else None
                print(f"sandbox-ai toolchain: {shown(str(exc), 4000)}", file=sys.stderr)
                return module("agent_sandbox").live_refused(exc, mode=mode, out=out)
        else:
            try:
                detach(record, value, force=args.force, out=out)
            except ValueError as exc:
                # (what requires it: asked once - No first - and detached first, then it; dead-end R05)
                needing = getattr(exc, "needing", None)
                if not needing or not module("fixes").choice_asked(
                        f"detach {', '.join(needing)} first, then {spec(value)[0]}"):
                    raise
                for other in needing:
                    detach(record, other, force=args.force, out=out)
                detach(record, value, force=args.force, out=out)
        return 0
    except BrokenPipeError:
        raise  # (the reader of the output went - toolchain catalog | head: the dispatcher ends it without a word)
    except (ValueError, OSError) as exc:
        print(f"sandbox-ai toolchain: {exc}", file=sys.stderr)
        if getattr(exc, "update", False) and not getattr(args, "json", False):
            status = newer_offered(argv)
            return 1 if status is None else status
        # (only a restart gives it: asked on a terminal and done here - audit r2, C14)
        status = None if getattr(args, "json", False) else module("fixes").restart_offered(exc)
        return 1 if status is None else status


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--internal-helper":
        sys.exit(helper_main(sys.argv[2]))
    sys.exit(main(sys.argv[1:]))
