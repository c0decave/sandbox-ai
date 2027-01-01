#!/usr/bin/env python3
"""sandbox-ai's CPU limit as a CPU count for the agent's tools (user 2026-12-31).

`--cpus N` (and `sandbox-ai limits RUN --cpus N` while it runs) is a CFS quota: nproc, os.cpu_count, `make
-j$(nproc)`, GOMAXPROCS, the JVM and the BLAS libraries see every CPU of the host and start that many workers, which
the quota then holds back. So a start tells them the limit as a count, ceil(N) and at least 1 (--cpus 1.5: 2) - no
cpuset (that would pin the sandbox to some CPUs and starve the others sharing them):

- the environment of the start (Podman's --env, Bubblewrap's --setenv): VARIABLES each set to the count, MAKEFLAGS
  -jN, JAVA_TOOL_OPTIONS with -XX:ActiveProcessorCount=N appended to yours, SANDBOX_AI_CPUS the limit as given.
  coreutils' nproc prints OMP_NUM_THREADS when it is set, so `make -j$(nproc)` follows. A variable you set
  yourself (--env, --secret-env; JAVA_TOOL_OPTIONS naming its own ActiveProcessorCount) stays yours;
- the session directory's SHELL_FILE, read by every new shell (/opt/toolchains/env.sh: BASH_ENV, a login shell's
  profile): after `limits --cpus N` the shells and commands started from then on get the new count. A process that
  runs keeps its environment (said by `limits`). The file changes only what sandbox-ai set: a variable that holds
  another value (yours, or one a process changed) stays; `--cpus none` takes sandbox-ai's ones away again.
  OWN_FILE beside it keeps the names you set at the start (a later `limits` leaves them alone too).

Standard library only.
"""
import json
import math
import os
from pathlib import Path
import re

# Each takes the count as it is (each documented by its tool: OpenMP and coreutils' nproc, Intel MKL, OpenBLAS,
# numexpr, Go, Cargo, CMake's --build, uv, Python 3.13's os.cpu_count).
VARIABLES = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_MAX_THREADS", "GOMAXPROCS",
             "CARGO_BUILD_JOBS", "CMAKE_BUILD_PARALLEL_LEVEL", "UV_CONCURRENT_BUILDS", "PYTHON_CPU_COUNT")
MAKE, JAVA, MARK = "MAKEFLAGS", "JAVA_TOOL_OPTIONS", "SANDBOX_AI_CPUS"
JAVA_OPTION = "-XX:ActiveProcessorCount="
NAMES = (*VARIABLES, MAKE, JAVA, MARK)
SHELL_FILE = "cpus.sh"        # in the session directory: /sandbox/session/cpus.sh in the sandbox
OWN_FILE = "cpus-own.json"    # in the session directory: {"own": [names you set at the start]}
SANDBOX_FILE = "/sandbox/session/" + SHELL_FILE
LIMIT = re.compile(r"[0-9]+(?:\.[0-9]{1,2})?")


def count(cpus):
    """The whole CPUs a limit of CPUS ("1.5", 2, "none", None) gives the tools: ceil, at least 1; None without one."""
    text = str(cpus).strip().lower() if cpus is not None else "none"
    if text == "none" or not LIMIT.fullmatch(text) or float(text) <= 0:
        return None
    return max(1, math.ceil(float(text)))


def limit_text(cpus):
    """CPUS as SANDBOX_AI_CPUS says it: "1.5", "2" (no "2.0"); None without a limit."""
    if count(cpus) is None:
        return None
    value = float(str(cpus).strip())
    return str(int(value)) if value == int(value) else f"{value:g}"


def environment(cpus, env=None):
    """{name: value} to put into a start's environment for the limit CPUS, beside ENV (what the start already gives
    the agent: your --env, --secret-env ...): a name ENV has stays as it is, but JAVA_TOOL_OPTIONS, whose
    -XX:ActiveProcessorCount is appended to yours (unless yours names one). {} without a limit."""
    env = env or {}
    n = count(cpus)
    if n is None:
        return {}
    found = {name: str(n) for name in VARIABLES if name not in env}
    if MAKE not in env:
        found[MAKE] = f"-j{n}"
    java = env.get(JAVA) or ""
    if JAVA_OPTION not in java:
        found[JAVA] = f"{java} {JAVA_OPTION}{n}".strip()
    found[MARK] = limit_text(cpus)
    return found


def own_names(env):
    """The names of NAMES that ENV (the start's environment before environment()) holds: yours, never changed."""
    return sorted(name for name in NAMES if name in (env or {}) and name not in (JAVA, MARK))


def quoted(value):
    return "'" + str(value).replace("'", "'\"'\"'") + "'"


def shell_text(cpus, own=()):
    """SHELL_FILE for the limit CPUS (None or "none": no limit), the names OWN left out: POSIX sh, sourced by every
    new shell, no program run. Where the shell's SANDBOX_AI_CPUS already is the limit it does nothing; else the
    variables that hold what the earlier limit gave (SANDBOX_AI_CPUS: ceil of it) get the new count, those without a
    value get it where there was none before (or an unknown one), and --cpus none unsets sandbox-ai's ones."""
    n, mark = count(cpus), limit_text(cpus) or "none"
    lines = ["# sandbox-ai: the CPU limit as a count for the tools of new shells (sandbox-ai limits RUN --cpus N);",
             "# a process that runs keeps its own environment. Only what sandbox-ai set changes.",
             f'if [ "${{{MARK}-}}" != {quoted(mark)} ]; then',
             f"  _sai_was=${{{MARK}-}}; _sai_old=",
             '  case $_sai_was in',
             "    ''|none|*[!0-9.]*|*.*.*|.*|0[0-9]*) ;;",
             '    *.*) _sai_old=${_sai_was%%.*}'
             '; case ${_sai_was#*.} in *[1-9]*) _sai_old=$(( ${_sai_old:-0} + 1 )) ;; esac'
             '; [ "${_sai_old:-0}" != 0 ] || _sai_old=1 ;;',
             '    *) [ "$_sai_was" = 0 ] || _sai_old=$_sai_was ;;',
             '  esac']

    def one(name, old, new):
        if new is None:
            return f'  if [ -n "$_sai_old" ] && [ "${{{name}-}}" = "{old}" ]; then unset {name}; fi'
        return (f'  if [ -z "$_sai_old" ]; then [ -n "${{{name}+x}}" ] || export {name}={quoted(new)}; '
                f'elif [ "${{{name}-}}" = "{old}" ]; then export {name}={quoted(new)}; fi')
    for name in VARIABLES:
        if name not in own:
            lines.append(one(name, "$_sai_old", None if n is None else str(n)))
    if MAKE not in own:
        lines.append(one(MAKE, "-j$_sai_old", None if n is None else f"-j{n}"))
    option = JAVA_OPTION
    lines += [f"  _sai_j=${{{JAVA}-}}",
              f'  if [ -n "$_sai_old" ]; then case $_sai_j in "{option}$_sai_old") _sai_j= ;; '
              f'*" {option}$_sai_old") _sai_j=${{_sai_j% {option}$_sai_old}} ;; esac; fi']
    if n is not None:
        lines.append(f'  case $_sai_j in *{option}*) ;; *) _sai_j="${{_sai_j:+$_sai_j }}{option}{n}" ;; esac')
    lines += [f'  if [ "$_sai_j" != "${{{JAVA}-}}" ]; then if [ -n "$_sai_j" ]; then export {JAVA}="$_sai_j"; '
              f"else unset {JAVA}; fi; fi",
              f"  export {MARK}={quoted(mark)}",
              "  unset _sai_was _sai_old _sai_j",
              "fi"]
    return "\n".join(lines) + "\n"


def write_text(path, text):
    """TEXT into PATH (0644: the sandbox reads it), written whole and renamed into place, never through a link."""
    path = Path(path)
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644), "w") as stream:
        stream.write(text)
    os.chmod(temporary, 0o644)
    os.replace(temporary, path)


def write_start(session, cpus, env):
    """At a start: OWN_FILE (the names ENV, the start's environment, holds of yours) in the session directory
    SESSION, and SHELL_FILE for its limit CPUS where it has one."""
    session = Path(session)
    own = own_names(env)
    write_text(session / OWN_FILE, json.dumps({"own": own}))
    if count(cpus) is not None:
        write_text(session / SHELL_FILE, shell_text(cpus, own))


def write_live(session, cpus):
    """`sandbox-ai limits RUN --cpus CPUS`: SHELL_FILE for the new limit in the session directory SESSION, the names
    of OWN_FILE left out. False where the folder is not there (an old run's record without one)."""
    session = Path(session)
    if not session.is_dir():
        return False
    try:
        own = json.loads((session / OWN_FILE).read_text())["own"]
        own = [name for name in own if name in NAMES] if isinstance(own, list) else []
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        own = []
    write_text(session / SHELL_FILE, shell_text(cpus, own))
    return True
