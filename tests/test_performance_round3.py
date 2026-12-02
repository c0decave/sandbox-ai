"""Performance round 1 of 0.2.54 (the core): what was made faster gives what it gave before, and what was left out of
a start stays out. The runtime's patterns are compiled at their first use (LazyRegex), not at import (12 ms of every
process that loads runtime.py); `inspect` is loaded where it is used."""
import ast
import copy
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "sandbox" / "runtime.py"


def load(name="runtime"):
    spec = importlib.util.spec_from_file_location(f"{name}_for_test_performance_round3", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load()


def lazy_patterns(module):
    """Every LazyRegex a module-level name holds, also inside lists, tuples and dicts."""
    found, seen = [], set()

    def walk(value, depth=0):
        if id(value) in seen or depth > 4:
            return
        seen.add(id(value))
        if isinstance(value, module.LazyRegex):
            found.append(value)
        elif isinstance(value, (list, tuple, set, frozenset)):
            for item in value:
                walk(item, depth + 1)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item, depth + 1)
    for value in list(vars(module).values()):
        walk(value)
    return found


def test_every_pattern_of_the_runtime_compiles_to_what_re_compile_makes():
    patterns = lazy_patterns(rt)
    assert len(patterns) > 100  # (the file holds about 190; a list of them is one name)
    for lazy in patterns:
        real = re.compile(lazy._source, lazy._flags)
        assert lazy.compiled().pattern == real.pattern and lazy.flags == real.flags
        assert lazy.groups == real.groups and lazy.groupindex == real.groupindex


def test_a_module_loaded_compiles_next_to_nothing():
    """The import itself uses (so compiles) at most a few: the 130 compiles of 12 ms are what this guards."""
    fresh = load()
    compiled = [lazy for lazy in lazy_patterns(fresh) if "_real" in lazy.__dict__]
    assert len(compiled) <= 3, [lazy._source for lazy in compiled]


def module_level_compiles(path):
    """(line, name) of every `re.compile(` that runs when the module is imported (not in a function body)."""
    tree = ast.parse(path.read_text())
    found = []

    def walk(node, name):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute) and child.func.attr == "compile" \
                    and isinstance(child.func.value, ast.Name) and child.func.value.id == "re":
                found.append((child.lineno, name))
            walk(child, name)
    for statement in tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        name = statement.targets[0].id if isinstance(statement, ast.Assign) and isinstance(statement.targets[0],
                                                                                           ast.Name) else \
            getattr(statement, "name", f"line {statement.lineno}")
        walk(statement, name)
    return found


def test_no_pattern_of_the_runtime_is_compiled_at_import():
    """A new module-level pattern is a LazyRegex (the class's own re.compile is in a method): re.compile( at the
    top level of runtime.py brings the 12 ms back, a hundredth of it at a time. WebSocketUsage.KEPT is the one
    class-level pattern left (a class attribute read through its class)."""
    assert [(line, name) for line, name in module_level_compiles(RUNTIME) if name != "WebSocketUsage"] == []


def test_a_lazy_pattern_is_used_as_a_compiled_one_is():
    lazy = rt.LazyRegex(r"(?P<word>[a-z]+)-(\d+)", re.I)
    assert "_real" not in lazy.__dict__  # (nothing compiled before the first use)
    assert lazy.match("Ab-12").group("word") == "Ab" and lazy.search("x Ab-12").span() == (2, 7)
    assert lazy.fullmatch("ab-1") and not lazy.fullmatch("ab-1x")
    assert lazy.sub("<>", "a-1 b-2") == "<> <>" and lazy.subn("<>", "a-1 b-2") == ("<> <>", 2)
    assert lazy.split("a-1,b-2") == ["", "a", "1", ",", "b", "2", ""]
    assert lazy.findall("a-1 b-2") == [("a", "1"), ("b", "2")] and [m.group() for m in lazy.finditer("a-1 b-2")] == ["a-1", "b-2"]
    assert lazy.pattern == r"(?P<word>[a-z]+)-(\d+)" and lazy.flags & re.I and lazy.groups == 2
    assert lazy.groupindex == {"word": 1}
    assert lazy.sub.__self__ is lazy.compiled()  # (the real pattern's own methods: no wrapper in the way)
    assert rt.LazyRegex(rb"\x1b\[(\d+)m").sub(b"", b"a\x1b[31mb") == b"ab"


def test_a_lazy_pattern_that_does_not_compile_fails_at_its_first_use_with_re_errors_error():
    lazy = rt.LazyRegex("(unclosed")
    with pytest.raises(re.error):
        lazy.search("x")
    with pytest.raises(re.error):
        lazy.search("x")  # (again: nothing half made is kept)
    assert "_real" not in lazy.__dict__


def test_a_lazy_pattern_has_no_other_attribute_and_copies():
    lazy = rt.LazyRegex("a+")
    with pytest.raises(AttributeError):
        lazy.no_such_thing
    with pytest.raises(AttributeError):
        lazy._private
    assert "a+" in repr(lazy)
    for copied in (copy.copy(lazy), copy.deepcopy(lazy)):
        assert copied.search("baab").group() == "aa"
    lazy.search("a")
    assert copy.deepcopy(lazy).sub("", "baab") == "bb"


def run_python(code, *args, **env):
    out = subprocess.run([sys.executable, "-I", "-c", code, *args], capture_output=True, text=True, timeout=120,
                         env={**os.environ, **env})
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_the_runtime_loads_neither_inspect_nor_the_parser_of_source_code():
    """`inspect` (5 ms, with ast, dis and tokenize) is imported where a callable's signature is read."""
    loaded = run_python("import importlib.util, json, sys\n"
                        "spec = importlib.util.spec_from_file_location('rt', sys.argv[1])\n"
                        "module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)\n"
                        "print(json.dumps([name for name in ('inspect', 'ast', 'dis', 'tokenize') if name in sys.modules and name not in before]))",
                        str(RUNTIME))
    assert loaded == []


def test_a_gateway_still_reads_whether_its_asker_takes_a_late_answer():
    seen = rt.McpGateway({"server": "s"}, out=None, asker=lambda kind, details, late=None: {}, plain=True)
    assert seen.asker_late is True
    assert rt.McpGateway({"server": "s"}, out=None, asker=lambda kind, details: {}, plain=True).asker_late is False
    assert rt.McpGateway({"server": "s"}, out=None, plain=True).asker_late is False


def test_the_version_loads_none_of_our_modules():
    """sandbox-ai --version: main.py alone (30 ms); no launcher, no runtime."""
    loaded = run_python(
        "import importlib.util, json, os, sys\n"
        "loaded, real = [], importlib.util.spec_from_file_location\n"
        "importlib.util.spec_from_file_location = lambda name, location=None, *a, **k: (\n"
        "    loaded.append(os.path.basename(str(location))), real(name, location, *a, **k))[1]\n"
        "spec = real('probe_main', sys.argv[1]); module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)\n"
        "try:\n    module.main(['--version'])\nexcept SystemExit:\n    pass\n"
        "print(json.dumps(loaded))", str(ROOT / "sandbox" / "main.py"))
    assert loaded == []


def imports_of(path):
    """The module names the top level of a file imports (not those inside a function body)."""
    names = []
    tree = ast.parse(path.read_text())
    for statement in tree.body:
        for node in ast.walk(statement) if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef,
                                                                       ast.ClassDef)) else ():
            if isinstance(node, ast.Import):
                names += [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names.append(node.module)
    return names


@pytest.mark.parametrize("file, heavy", [("privacy.py", "typing"), ("checkpoints.py", "concurrent.futures"),
                                         ("agent_sandbox.py", "uuid"), ("runtime.py", "inspect")])
def test_a_module_of_every_start_does_not_import_what_only_some_calls_need(file, heavy):
    """typing (2 ms), concurrent.futures (3 ms), uuid (7 ms with platform) and inspect (5 ms with ast) each cost a
    start what a few calls need: imported there, or not used (a run's name is os.urandom's hex, uuid4's too)."""
    assert heavy not in imports_of(ROOT / "sandbox" / file)
    if heavy == "uuid":  # (also not inside a function a start runs)
        assert "import uuid" not in (ROOT / "sandbox" / file).read_text()


def test_the_privacy_rules_load_by_path_and_an_allow_without_a_glob_is_as_before():
    """dataclasses looks the module of a string annotation up in sys.modules, where a file loaded by path is not: the
    glob's annotation is not a string."""
    privacy = load("privacy")
    allow = privacy.Allow("id", re.compile("x"), "why")
    assert allow.path_glob is None and allow.covers("a/b", "an x here") and not allow.covers("a/b", "none")
    glob = privacy.Allow("id", re.compile("x"), "why", "*.md")
    assert glob.covers("a.md", "x") and not glob.covers("a.txt", "x")


DRY_RUN = r"""
import json, os, sys
before = set(sys.modules)  # (what the interpreter and its .pth files loaded: not the start's)
os.environ["SANDBOX_AI_NO_UPDATE_HINT"] = "1"
sys.argv = [sys.argv[1], "claude", "--dry-run", "--workspace", sys.argv[2]]
try:  # (as the stub's own file runs: runpy would import pkgutil, and typing with it)
    exec(compile(open(sys.argv[0]).read(), sys.argv[0], "exec"), {"__name__": "__main__", "__file__": sys.argv[0]})
except SystemExit as exc:
    status = exc.code
else:
    status = 0
heavy = [name for name in ("uuid", "platform", "typing", "concurrent.futures", "logging", "secrets") if name in sys.modules and name not in before]
sys.stderr.write(json.dumps({"status": status, "heavy": heavy}) + "\n")
"""


def test_a_dry_run_start_loads_none_of_the_modules_it_does_not_need(tmp_path):
    work = tmp_path / "ws"
    work.mkdir()
    env = {**os.environ, "HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
           "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_RUNTIME_DIR": str(tmp_path / "run"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache")}
    for name in ("home", "run"):
        (tmp_path / name).mkdir(mode=0o700)
    out = subprocess.run([sys.executable, "-I", "-c", DRY_RUN, str(ROOT / "sandbox/launcher/agent_sandbox.py"),
                          str(work)], capture_output=True, text=True, timeout=120, env=env)
    report = json.loads(out.stderr.strip().splitlines()[-1])
    if report["status"] not in (0, None):
        pytest.skip(f"no dry run on this machine: {out.stderr[-300:]}")
    # (secrets: starts.py's names; 1 ms next to hashlib. Not counted: what importlib.util loads by itself - typing
    # in Python 3.9, through importlib.abc; CI 2026-12-02)
    base = subprocess.run([sys.executable, "-I", "-S", "-c", "import importlib.util, sys; print(sorted(sys.modules))"],
                          capture_output=True, text=True, timeout=60).stdout
    assert {name for name in report["heavy"] if f"'{name}'" not in base} <= {"secrets"}, report


# --- the command line's entry runs main.py from its cached bytecode (launcher/main.py) ----------------------------

FAKE_MAIN = r'''
import json, os, sys
print(json.dumps({"name": __name__, "file": __file__, "argv": sys.argv, "isolated": sys.flags.isolated,
                  "main": sys.modules["__main__"].__file__ == __file__, "path": sys.path}), flush=True)
if sys.argv[1:2] == ["exit"]:
    sys.exit(int(sys.argv[2]))
if sys.argv[1:2] == ["text"]:
    sys.exit("sandbox-ai: said as Python says it")
if sys.argv[1:2] == ["raise"]:
    raise ValueError("boom")
'''


@pytest.fixture
def entry_copy(tmp_path):
    tree = tmp_path / "copy"
    (tree / "sandbox" / "launcher").mkdir(parents=True)
    (tree / "sandbox" / "main.py").write_text(FAKE_MAIN)
    shutil.copy(ROOT / "sandbox" / "launcher" / "main.py", tree / "sandbox" / "launcher" / "main.py")
    shutil.copy(ROOT / "sandbox-ai", tree / "sandbox-ai")
    shutil.copy(ROOT / "sandbox" / "cli.py", tree / "sandbox" / "cli.py")
    return tree


def run_python_file(path, *args):
    done = subprocess.run([sys.executable, "-I", str(path), *args], capture_output=True, text=True, timeout=120)
    return done.returncode, done.stdout, done.stderr



@pytest.mark.parametrize("args", [("exit", "3"), ("exit", "0"), ("text",), ("raise",), ("plain", "--flag", "x y")])
def test_the_entry_stub_runs_main_as_its_script_would(entry_copy, args):
    direct = run_python_file(entry_copy / "sandbox" / "main.py", *args)
    stub = run_python_file(entry_copy / "sandbox" / "launcher" / "main.py", *args)
    assert direct[0] == stub[0] and direct[1] == stub[1]  # status and what main.py printed (its argv, __name__, __file__)
    assert direct[2].strip().splitlines()[-1:] == stub[2].strip().splitlines()[-1:]
    seen = json.loads(stub[1])
    assert seen["name"] == "__main__" and seen["main"] and seen["isolated"] == 1
    assert seen["argv"][0] == seen["file"] == str(entry_copy / "sandbox" / "main.py")
    assert str(entry_copy) not in " ".join(seen["path"])  # -I: neither folder is on sys.path
    assert (entry_copy / "sandbox" / "__pycache__").is_dir()  # the bytecode the next command runs from


def test_the_sandbox_ai_script_runs_the_stub_when_it_is_there_and_main_when_it_is_not(entry_copy):
    run = subprocess.run(["bash", str(entry_copy / "sandbox-ai"), "exit", "5", "a b"], capture_output=True, text=True,
                         timeout=120)
    assert run.returncode == 5
    assert json.loads(run.stdout)["argv"] == [str(entry_copy / "sandbox" / "main.py"), "exit", "5", "a b"]
    assert (entry_copy / "sandbox" / "__pycache__").is_dir()  # (the stub ran: main.py was loaded, so cached)
    (entry_copy / "sandbox" / "launcher" / "main.py").unlink()
    shutil.rmtree(entry_copy / "sandbox" / "__pycache__")
    run = subprocess.run(["bash", str(entry_copy / "sandbox-ai"), "exit", "6"], capture_output=True, text=True, timeout=120)
    assert run.returncode == 6 and not (entry_copy / "sandbox" / "__pycache__").exists()  # (the script itself)


def test_the_pip_entry_point_runs_the_stub_when_it_is_there_and_main_when_it_is_not(entry_copy, monkeypatch):
    spec = importlib.util.spec_from_file_location("cli_for_test_round3", entry_copy / "sandbox" / "cli.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    seen = []
    monkeypatch.setattr(cli.os, "execv", lambda path, argv: seen.append(argv))
    monkeypatch.setattr(cli.sys, "argv", ["sandbox-ai", "list", "--json"])
    cli.main()
    assert seen[-1][1:] == ["-I", str(entry_copy / "sandbox" / "launcher" / "main.py"), "list", "--json"]
    (entry_copy / "sandbox" / "launcher" / "main.py").unlink()
    cli.main()
    assert seen[-1][1:] == ["-I", str(entry_copy / "sandbox" / "main.py"), "list", "--json"]


def test_the_real_stub_prints_what_the_script_prints():
    script = run_python_file(ROOT / "sandbox" / "main.py", "--version")
    stub = run_python_file(ROOT / "sandbox" / "launcher" / "main.py", "--version")
    assert script == stub and script[1].startswith("sandbox-ai ")
    assert run_python_file(ROOT / "sandbox" / "main.py", "nonsense")[:1] == run_python_file(
        ROOT / "sandbox" / "launcher" / "main.py", "nonsense")[:1] == (2,)
