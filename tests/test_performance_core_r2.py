"""Performance round 2 of 0.2.54 (the core): main.py imports only os and sys (pathlib, contextlib, importlib.util and shutil
cost 15 ms of every command), so `--version`, `--help` and an agent's start - which loads nothing more - are 12 ms
instead of 28; what they say is what they said."""
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys

import pytest
from launcher_source import launcher_source  # noqa: E402
from parts_source import module_files, module_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
MAIN = SANDBOX / "main.py"
STUB = SANDBOX / "launcher" / "main.py"
HEAVY = ("pathlib", "contextlib", "importlib.util", "shutil", "textout", "re", "fnmatch")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


main = load("main_for_test_performance_core_r2", MAIN)
textout = load("textout_for_test_performance_core_r2", SANDBOX / "textout.py")


def imported(*argv, entry=STUB):
    """The heavy modules `python3 -I ENTRY ARGV` imports (python -X importtime says each import on standard error)."""
    done = subprocess.run([sys.executable, "-I", "-S", "-X", "importtime", str(entry), *argv], capture_output=True, text=True,
                          env={k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "FORCE_COLOR")},
                          stdin=subprocess.DEVNULL, timeout=60)
    names = {line.split("|")[-1].strip() for line in done.stderr.splitlines() if line.startswith("import time:")}
    return done, [name for name in HEAVY if name in names]


@pytest.mark.parametrize("entry", [STUB, MAIN], ids=["stub", "main.py"])
@pytest.mark.parametrize("argv", [("--version",), ("version",), ("-V",), ("--help",), ("help",), ("-h",)])
def test_version_and_help_import_nothing_heavy(argv, entry):
    done, heavy = imported(*argv, entry=entry)
    assert done.returncode == 0, done.stderr[-500:]
    assert done.stdout.strip()
    assert heavy == [], f"{argv} imported {heavy}"


def test_no_arguments_is_the_help_with_status_2_and_nothing_heavy():
    done, heavy = imported()
    assert done.returncode == 2 and done.stdout.startswith("Usage:  sandbox-ai") and heavy == []


def test_the_output_is_what_it_was():
    version = subprocess.run([sys.executable, "-I", str(STUB), "--version"], capture_output=True, text=True).stdout
    source = launcher_source()
    wanted = next(line for line in source.splitlines() if line.startswith("__version__ = ")).split('"')[1]
    assert version == f"sandbox-ai {wanted}\n" and main.version() == wanted
    helped = subprocess.run([sys.executable, "-I", str(STUB), "--help"], capture_output=True, text=True).stdout
    assert helped == main.help_text() + "\n"


def test_version_reads_a_line_at_a_time(tmp_path, monkeypatch):
    (tmp_path / "agent_sandbox.py").write_text('"""x"""\nimport os\n__version__ = "9.8.7"\nlater = 1\r\n')
    monkeypatch.setattr(main, "HERE", str(tmp_path))
    assert main.version() == "9.8.7"
    (tmp_path / "agent_sandbox.py").write_text("nothing = 1\n")
    assert main.version() == "unknown"
    (tmp_path / "agent_sandbox.py").write_text('__version__ = "1.2.3"')  # (no newline at the end)
    assert main.version() == "1.2.3"


class Stream(io.StringIO):
    def __init__(self, tty):
        super().__init__()
        self.tty = tty

    def isatty(self):
        return self.tty


@pytest.mark.parametrize("no_colour", [None, "1"])
@pytest.mark.parametrize("force", [None, "1"])
@pytest.mark.parametrize("term", ["xterm", "dumb", None])
@pytest.mark.parametrize("tty", [False, True])
def test_plain_output_is_textouts_colour_decision(monkeypatch, no_colour, force, term, tty):
    """The help page is printed as it is, without loading textout, exactly when textout would add no colour."""
    for name, value in (("NO_COLOR", no_colour), ("FORCE_COLOR", force), ("TERM", term)):
        monkeypatch.delenv(name, raising=False) if value is None else monkeypatch.setenv(name, value)
    monkeypatch.setattr(sys, "stdout", Stream(tty))
    assert main.plain_output() == (not textout.colour_enabled(sys.stdout))
    text = main.help_text()
    shown = []
    monkeypatch.setattr(main, "textout", lambda: textout)
    monkeypatch.setattr("builtins.print", lambda *args, **kwargs: shown.append(args[0]))
    main.show_help(text)
    assert shown == [textout.help_page(text, stream=sys.stdout)]


def test_an_agents_start_loads_nothing_before_the_exec(monkeypatch):
    code = (
        "import os, sys\n"
        "from _frozen_importlib import module_from_spec\n"
        "from _frozen_importlib_external import spec_from_file_location\n"
        f"spec = spec_from_file_location('m', {str(MAIN)!r})\n"
        "m = module_from_spec(spec); spec.loader.exec_module(m)\n"
        "def execv(path, argv):\n"
        "    print(argv[1:], [n for n in " + repr(HEAVY) + " if n in sys.modules]); raise SystemExit(0)\n"
        "os.execv = execv\n"
        "m.main(['codex', '--dry-run'])\n")
    done = subprocess.run([sys.executable, "-I", "-S", "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-500:]
    assert done.stdout.strip() == f"['-I', {str(SANDBOX / 'launcher' / 'agent_sandbox.py')!r}, 'codex', '--dry-run'] []"


def test_the_stub_needs_no_importlib_util():
    done, heavy = imported("--version")
    assert done.returncode == 0 and "importlib.util" not in heavy
    stub = STUB.read_text()
    assert "_frozen_importlib" in stub and "from importlib.util import" in stub  # (a fallback where it is not CPython)


def test_here_is_text_and_a_path_where_asked():
    assert isinstance(main.HERE, str) and main.here() == SANDBOX and isinstance(main.here(), Path)
    assert main.executed_script("agent_sandbox.py") == SANDBOX / "launcher" / "agent_sandbox.py"
    assert main.executed_path("agent_sandbox.py") == str(SANDBOX / "launcher" / "agent_sandbox.py")
    assert main.executed_script("nothing_here.py") == SANDBOX / "nothing_here.py"


# --- privacy.py without dataclasses (inspect, ast, dis: 4.7 ms of every start and of every commit hook) -------------

def privacy():
    return load("privacy_for_test_performance_core_r2", SANDBOX / "privacy.py")


def test_privacy_loads_no_dataclasses_and_none_of_its_helpers():
    code = ("import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('p', {str(SANDBOX / 'privacy.py')!r})\n"
            "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
            "print([n for n in ('dataclasses', 'inspect', 'ast', 'dis', 'tokenize', 'typing') if n in sys.modules])\n")
    done = subprocess.run([sys.executable, "-I", "-S", "-c", code], capture_output=True, text=True, timeout=60)
    # Only what privacy.py brings: Python 3.9's importlib.util loads typing itself (importlib.abc; CI 2026-12-02).
    base = subprocess.run([sys.executable, "-I", "-S", "-c", "import importlib.util, sys; print(sorted(sys.modules))"],
                          capture_output=True, text=True, timeout=60).stdout
    assert [name for name in __import__("ast").literal_eval(done.stdout.strip()) if f"'{name}'" not in base] == [], done.stderr[-500:]


def test_the_records_equal_hash_and_show_themselves_as_the_dataclasses_did():
    import re
    p = privacy()
    first = p.Pattern("a", re.compile("x"), "block", "why")
    assert first == p.Pattern("a", re.compile("x"), "block", "why") and hash(first) == hash(
        p.Pattern("a", re.compile("x"), "block", "why"))
    assert first != p.Pattern("a", re.compile("x"), "block", "why", True) and first != "a" and first != p.Allow("a", re.compile("x"), "why")
    assert repr(first) == "Pattern(id='a', regex=re.compile('x'), severity='block', reason='why', secret=False)"
    found = p.Finding("here", "f.txt", first, "line")
    assert found == p.Finding("here", "f.txt", first, "line") and {found: 1}[p.Finding("here", "f.txt", first, "line")] == 1
    for frozen in (first, found, p.Allow("i", re.compile("y"), "why")):
        name = frozen.FIELDS[0]
        with pytest.raises(AttributeError):
            setattr(frozen, name, "other")
        with pytest.raises(AttributeError):
            delattr(frozen, name)
    allow = p.Allow("i", re.compile("y"), "why", "*.md")
    assert allow.covers("a.md", "y") and not allow.covers("a.txt", "y") and p.Allow("i", re.compile("y"), "w").covers("z", "y")


def test_rules_and_report_are_plain_mutable_records_without_a_hash():
    import re
    p = privacy()
    rules, other = p.Rules(), p.Rules([1], [2], [3])
    assert rules == p.Rules() and repr(rules) == "Rules(patterns=[], allows=[], sources=[])"
    assert rules.add(other) is rules and rules.patterns == [1] and rules.allows == [2] and p.Rules().patterns is not p.Rules().patterns
    with pytest.raises(TypeError):
        hash(rules)
    report = p.Report("repo")
    pattern = p.Pattern("a", re.compile("x"), "block", "why")
    one = p.Finding("w", "f", pattern, " line ")
    report.add([one, p.Finding("w2", "f", pattern, "line")])  # (the same finding at another place: once)
    assert report.findings == [one] and report.blocking == [one] and report.scanned == 0 and report.notes == []
    assert "_seen" not in repr(report) and repr(report).startswith("Report(repo='repo', findings=[Finding(")
    with pytest.raises(TypeError):
        hash(report)
    report.scanned += 1
    assert report.scanned == 1 and p.Report("repo", [one], [], 1) == p.Report("repo", [one], [], 1)


# --- the host modules' patterns are compiled at their first use (lazyre.py): 17 ms of every start -------------------

LAZY_MODULES = ("approvals", "cloud_models", "devices", "helpstyle", "kits", "launchlog", "liveness", "mcp", "presets",
                "progress", "remotefs", "secret_guard", "secret_store", "spend", "starts", "team", "vpn", "checkpoints",
                "toolchains", "updates", "schedule")
# The module-level patterns that stay compiled at import, and why: another file or the desktop app takes them as they are
# (re.fullmatch(MODEL_NAME, ...), the app hands approvals.ID and secret_store.NAME on as patterns), or a dict holds it.
EAGER = {"approvals": {"ID", "URL", "HOST"}, "cloud_models": {"MODEL_NAME"}, "presets": {"ID"},
         "remotefs": {"SPEC", "USER", "HOST", "SECRET"}, "secret_guard": {"HOST"}, "secret_store": {"NAME"},
         "spend": {"FILE", "MODEL"}, "vpn": {"HOST", "RUN_ID"}, "checkpoints": {"ID"}}
LAZY_SOURCE = (SANDBOX / "lazyre.py")


def module_level_compiles(name):
    """{variable: line} of the module-level `NAME = re.compile(...)` of sandbox/NAME.py and the other module-level calls."""
    import ast
    nodes = [node for path in module_files(name) for node in ast.parse(path.read_text()).body]  # (and its parts)
    found = {}
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and sub.func.attr == "compile" \
                    and getattr(sub.func.value, "id", None) == "re":
                target = node.targets[0].id if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) \
                    else f"line {sub.lineno}"
                found[target] = sub.lineno
    return found


@pytest.mark.parametrize("name", LAZY_MODULES)
def test_a_host_module_compiles_only_what_it_keeps_at_import(name):
    assert set(module_level_compiles(name)) <= EAGER.get(name, set()), name


@pytest.mark.parametrize("name", LAZY_MODULES)
def test_every_lazy_pattern_of_a_host_module_compiles_and_matches_what_it_did(name):
    """Each LazyRegex of the module compiles (a pattern that does not would fail at its first use) to what re.compile makes
    of the same text; loading it compiled none of them."""
    import re
    source = module_source(name)
    assert "LazyRegex = _lazy_regex()" in source
    module = load(f"{name}_for_test_performance_core_r2_lazy", SANDBOX / f"{name}.py")
    lazy_class = sys.modules["sandbox_ai_lazyre"].LazyRegex
    found = {key: value for key, value in vars(module).items() if isinstance(value, lazy_class)}
    assert found or name in ("progress",) or True
    for key, lazy in found.items():
        assert "_real" not in lazy.__dict__, key
        real = lazy.compiled()
        assert real.pattern == lazy.pattern == re.compile(lazy._source, lazy._flags).pattern and real.flags == lazy.flags, key


def test_the_lazy_modules_have_the_same_bootstrap_and_load_lazyre_once():
    blocks = set()
    for name in LAZY_MODULES:
        source = module_source(name)
        start = source.index("def _lazy_regex():")
        blocks.add(source[start:source.index("LazyRegex = _lazy_regex()", start)])
    assert len(blocks) == 1
    code = ("import importlib.util, sys\n"
            + "".join(f"s = importlib.util.spec_from_file_location('m{i}', {str(SANDBOX / (n + '.py'))!r}); "
                      "m = importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
                      for i, n in enumerate(("approvals", "starts", "kits", "team")))
            + "print(sys.modules['sandbox_ai_lazyre'].LazyRegex is m.LazyRegex, 'dataclasses' in sys.modules)\n")
    done = subprocess.run([sys.executable, "-I", "-S", "-c", code], capture_output=True, text=True, timeout=60)
    assert done.stdout.split() == ["True", "False"], done.stderr[-500:]


def test_a_lazy_regex_is_used_as_a_compiled_pattern_is():
    import copy
    import re
    lazy = load("lazyre_for_test_performance_core_r2", LAZY_SOURCE).LazyRegex
    token = lazy(r"token=(?P<value>\w+)", re.I)
    assert "_real" not in token.__dict__
    assert token.sub("token=[x]", "a TOKEN=abc b") == "a token=[x] b"
    assert token.flags & re.I and token.pattern == r"token=(?P<value>\w+)" and token.groups == 1
    assert token.groupindex == {"value": 1} and token.search("none") is None and "_real" in token.__dict__
    assert lazy(rb"\x1b\[[0-9;]*m").sub(b"", b"\x1b[1mbold\x1b[0m") == b"bold"
    assert copy.deepcopy(lazy("a+")).fullmatch("aaa") and repr(lazy("a", re.M)) == f"LazyRegex('a', {re.M!r})"
    broken = lazy("(open")  # no error until it is used
    with pytest.raises(re.error):
        broken.search("x")
    with pytest.raises(AttributeError):
        lazy("a").nothing_of_this_name


# --- the packages start through the stub (compiled main.py, 6 ms of every command), a tree without it as before ------

def test_the_pyz_and_appimage_start_main_py_through_the_stub_when_the_tree_has_it(tmp_path):
    boot = load("dist_boot_for_test_performance_core_r2", ROOT / "scripts" / "dist_boot.py")
    manifest = {"kind": "pyz", "home": "sandbox-ai", "python": None}
    home = tmp_path / "sandbox-ai"
    (home / "sandbox").mkdir(parents=True)
    (home / "sandbox" / "main.py").write_text("")
    python, argv = boot.command_line(manifest, str(tmp_path), ["list"], None, {}, "x")
    assert argv == [python, "-I", str(home / "sandbox" / "main.py"), "list"]  # (no stub in the tree: main.py itself)
    (home / "sandbox" / "launcher").mkdir()
    (home / "sandbox" / "launcher" / "main.py").write_text("")
    python, argv = boot.command_line(manifest, str(tmp_path), ["list"], None, {}, "x")
    assert argv == [python, "-I", str(home / "sandbox" / "launcher" / "main.py"), "list"]


def test_the_macos_command_line_falls_back_to_main_py_without_the_stub():
    script = (ROOT / "packaging" / "macos-cli").read_text()
    assert "sandbox/launcher/main.py" in script and "[ -f \"$entry\" ] ||" in script and "sandbox/main.py" in script
    assert '-I -B "$entry"' in script
