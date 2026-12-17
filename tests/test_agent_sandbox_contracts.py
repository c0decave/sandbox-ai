"""Happy/sad/edge contracts for every launcher function.

Only OS/process boundaries are mocked. Filesystem copies, pipes, validation,
configuration serialization and security decisions use the implementation.
The separate live suite proves the actual namespace and model boundaries.
"""
import types
import argparse
import copy
import ast
import base64
import contextlib
import errno
import fcntl
import hashlib
import io
import gzip
import importlib.util
import ipaddress
import json
from types import SimpleNamespace
import os
from pathlib import Path
import re
import shlex
import signal
import shutil
import ctypes
import socket
import stat
import struct
import subprocess
import sys
import ssl
import threading
import time
import tempfile
import zlib
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.9 and 3.10: the same parser as a package
    import tomli as tomllib
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402
from runtime_source import runtime_files, runtime_source; import launcher_source  # noqa: E402,E702


home_guard.ensure()  # tests write logins: never into the real HOME, also when conftest.py was not run


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_contracts", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)


class Both:
    """Patch target for names the launcher re-exports from runtime.py: sets them in both modules.

    __dict__ is the launcher's, so pytest's monkeypatch records and restores the real old value."""
    __slots__ = ("module",)

    def __init__(self, module):
        object.__setattr__(self, "module", module)

    @property
    def __dict__(self):
        return vars(self.module)

    def modules(self):
        return (self.module, self.module.RUNTIME)

    def __getattr__(self, name):
        return getattr(self.module, name)

    def __setattr__(self, name, value):
        for module in self.modules():
            setattr(module, name, value)

    def __delattr__(self, name):
        for module in self.modules():
            if name in vars(module):
                delattr(module, name)


sr = Both(s)
SPEC.loader.exec_module(s)


@pytest.fixture(params=["happy", "sad", "edge"])
def scenario(request):
    return request.param


@pytest.fixture(autouse=True)
def isolated_host(tmp_path, monkeypatch):
    host = tmp_path / "host"
    host.mkdir()
    monkeypatch.setenv("HOME", str(host))
    for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME",
                 "XDG_CONFIG_HOME", "TERM"):
        monkeypatch.delenv(name, raising=False)


REAL_PROFILE_ACCOUNT = s.claude_profile_account
FIXTURE_ACCOUNT = ("account-fixture", "organization-fixture")


@pytest.fixture(autouse=True)
def one_claude_account(monkeypatch):
    """Anthropic names one account for every fixture token: the launcher asks it before a sandbox's Claude login
    goes back to its source. The tests of that account check replace it; nothing here asks the real one."""
    monkeypatch.setattr(s, "claude_profile_account", lambda token, timeout=None: FIXTURE_ACCOUNT)


def states():
    before = {"mnt": "mnt:[10]", "pid": "pid:[11]"}
    current = dict(mnt="mnt:[12]", pid="pid:[13]", CapEff="0", CapPrm="0",
                   CapBnd="0", CapInh="0", CapAmb="0", NoNewPrivs="1", Seccomp="2")
    return before, current


def collect_warnings(monkeypatch):
    """[text] of every warning the launcher says from now on (warner: about a host path you chose)."""
    said = []
    monkeypatch.setattr(s, "warner", lambda warn=None: warn or said.append)
    return said


def load_module(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def contract_modules():
    """Every other file of contracts (this file's own are in globals()): the contracts are spread over
    tests/test_agent_sandbox_contracts_NN_topic.py (the file that was 29674 lines) and ..._083.py."""
    names = sorted(path.stem for path in Path(__file__).resolve().parent.glob("test_agent_sandbox_contracts_*.py"))
    return [importlib.import_module(name) for name in names]


def test_contract_manifest_covers_every_launcher_function():
    """New production functions must get the same three contract scenarios."""
    functions = set()
    for source in (*launcher_source.launcher_files(), *runtime_files()):  # (the launcher and runtime.py, with their parts)
        functions |= {n.name for n in ast.parse(source.read_text()).body if isinstance(n, ast.FunctionDef)}
    for function in sorted(functions):
        contract = globals().get("test_" + function) or next(
            (getattr(module, "test_" + function) for module in contract_modules() if hasattr(module, "test_" + function)), None)
        assert callable(contract), "Missing happy/sad/edge contract for " + function
        assert "scenario" in contract.__code__.co_varnames[:contract.__code__.co_argcount]


# --- connection proxy (runtime.py) and its launcher side -------------------------------------------

rt = s.RUNTIME


# --- the administrator's policy -------------------------------------------------------------------


def policy_file(tmp_path, document, monkeypatch, owner=0, mode=0o644):
    """A policy file as root would own it (os.lstat/os.stat report OWNER and MODE)."""
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(document))
    real_lstat, real_stat = os.lstat, os.stat

    def fake(function):
        def call(target, *args, **kwargs):
            info = function(target, *args, **kwargs)
            if Path(target) in (path, path.parent):
                values = list(info)
                values[stat.ST_UID], values[stat.ST_MODE] = owner, (info.st_mode & ~0o7777) | mode
                return os.stat_result(values)
            return info
        return call
    monkeypatch.setattr(s.os, "lstat", fake(real_lstat))
    monkeypatch.setattr(s.os, "stat", fake(real_stat))
    return path


# (shadowed, as it was: pentest_contracts.bind() below replaces it with its own contract of this name)
def test_agent_environment(scenario, monkeypatch):
    monkeypatch.setenv("CONTRACT_VALUE", "fixture-value")
    options = ["--env", "CONTRACT_VALUE"]
    if scenario == "edge":
        options += ["--local-config", "/example/config.jsonc"]
    args = s.parse_args(["opencode", *options])
    if scenario == "sad":
        monkeypatch.delenv("CONTRACT_VALUE")
        with pytest.raises(KeyError):
            s.agent_environment(args)
    else:
        env = s.agent_environment(args)
        assert env["CONTRACT_VALUE"] == "fixture-value"
        assert (env.get("OPENCODE_DISABLE_PROJECT_CONFIG") == "1") == (scenario == "edge")


# --- the DNS blocklists (sandbox-ai dns-lists): their contracts are in tests/dns_lists_contracts.py ----------------

import dns_lists_contracts  # noqa: E402

dns_lists_contracts.bind(globals())

# --- the agent's window and the untrusted commands' HOME after the pentest of 2026-12-10: tests/pentest_contracts.py --

import pentest_contracts  # noqa: E402

pentest_contracts.bind(globals())
