"""Performance round 3 of 0.2.54 (the core): a Tab press (`sandbox-ai __complete`) reads the snapshot of the command's parser
that the last one kept (completion.snapshot_of: $XDG_CACHE_HOME/sandbox-ai/completion, keyed by the files of sandbox/), runs
without launcher.log's bookkeeping (main.complete_unlogged) and imports neither argparse nor pathlib: 75-210 ms became
19. What it answers is what it answered - the corpus below, 3000 command lines, was compared byte for byte with the answers
of the code before the round (once, by hand) and now with the answers from the real parsers."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
STUB = SANDBOX / "launcher" / "main.py"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


c = load("completion_for_test_performance_core_r3", SANDBOX / "completion.py")
main = load("main_for_test_performance_core_r3", SANDBOX / "main.py")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data"),
                      ("XDG_CACHE_HOME", "cache"), ("XDG_RUNTIME_DIR", "run")):
        (tmp_path / sub).mkdir(mode=0o700)
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SANDBOX_AI_NO_DEPRECATION", "1")
    monkeypatch.delenv("SANDBOX_AI_DEBUG", raising=False)
    monkeypatch.setitem(c.CACHE, "on", True)
    return tmp_path


def cached_files(home):
    folder = home / "cache" / "sandbox-ai" / "completion"
    return sorted(path.name for path in folder.glob("*")) if folder.is_dir() else []


# --- the answers are the answers of the real parser ---------------------------------------------------------------

BASE = [[""], ["cl"], ["claude", "--mo"], ["claude", "--mode", ""], ["claude", "--mode", "h"], ["claude", "--mode=p"],
        ["claude", "--backend", ""], ["claude", "-w", ""], ["claude", "--rules", ""], ["claude", "--", ""],
        ["net", ""], ["net", "allow", "--allow-g"], ["doctor", "--"], ["llm", "recommend", "--use-case", ""],
        ["claude", "--with", "hermes,q"], ["claude", "--with", "hermes,"], ["--no-color", "net", ""], ["--color", ""],
        ["--"], ["completion", ""], ["completion", "install", "bash", "z"], ["build", ""], ["build", "--"],
        ["update", "mode", ""], ["nothing", ""], ["ps", "--color", ""], ["list", "--color="], ["claude", "--decide", ""],
        ["plugins", "marketplaces", ""], ["login", "give", ""], ["login", "give", "--"], ["net", "cut", "web", ""],
        ["images", "extend", ""], ["mode", ""], ["mode", "--"], ["workspace", "add", ""], ["approvals", "kinds", ""]]
COMMANDS = ("claude", "pi", "net", "kits", "llm", "mcp", "approvals", "session", "list", "images", "login", "secrets",
            "workspace", "toolchain", "checkpoint", "mode", "spend", "board", "dns-lists", "packages", "team")


def corpus():
    """Command lines from the parsers themselves: each command and subcommand with nothing, with "--" and with each
    option that takes a value, the value empty and after "="."""
    import argparse
    lines = [list(words) for words in BASE]
    for command in COMMANDS:
        lines += [[command, ""], [command, "--"]]
        parser = c.parser_of(command)
        assert parser is not None, command
        todo, seen = [(None, parser)], set()
        while todo:
            sub, current = todo.pop()
            if id(current) in seen:
                continue
            seen.add(id(current))
            before = [command, *([sub] if sub else [])]
            lines += [[*before, ""], [*before, "--"]]
            for action in current._actions:
                if isinstance(action, argparse._SubParsersAction):
                    todo += list(action.choices.items())
                elif action.option_strings and action.nargs != 0 and not c.is_flag(action):
                    option = ([o for o in action.option_strings if o.startswith("--")] or action.option_strings)[0]
                    lines += [[*before, option, ""], [*before, f"{option}="]]
    return lines


def answers(lines):
    return [(words, c.complete(words)) for words in lines]


def test_the_answers_with_the_cache_cold_and_warm_are_those_of_the_real_parsers(home, monkeypatch):
    lines = corpus()
    assert len(lines) > 700
    real = {}

    def real_parser(command):  # (what complete read before this round: the parser itself, built once here)
        if command not in real:
            real[command] = c.parser_of(command)
        return real[command]
    with monkeypatch.context() as patched:
        patched.setattr(c, "snapshot_of", real_parser)
        patched.setattr(c, "command_names", lambda: tuple(c.commands()))
        wanted = answers(lines)
    assert cached_files(home) == []
    assert answers(lines) == wanted, "cold"
    kept = cached_files(home)
    assert "commands.bin" in kept and "parser-claude.bin" in kept and "parser-images.bin" not in kept, kept
    assert not [name for name in kept if name.endswith(".tmp")]
    assert answers(lines) == wanted, "warm"
    assert cached_files(home) == kept
    monkeypatch.setitem(c.CACHE, "on", False)
    assert answers(lines[:60]) == wanted[:60], "off"
    assert len([words for words, found in wanted if found]) > 300


def test_a_revived_snapshot_is_provided_for_as_the_real_parser_is():
    """provider() and value_candidates() say the same of every action of every command and subcommand, cached or not."""
    import argparse
    seen = 0
    for command in ("claude", "net", "kits", "llm", "approvals", "mcp", "session", "secrets"):
        real = c.parser_of(command)
        revived = c.revive(c.snapshot(real))

        def walk(sub, one, two):
            nonlocal seen
            assert len(one._actions) == len(two._actions)
            for a, b in zip(one._actions, two._actions):
                assert c.provider(command, sub, a) == c.provider(command, sub, b), (command, sub, a.option_strings, a.dest)
                assert c.kinds_of(a) == c.kinds_of(b) and c.path_typed(a) == c.path_typed(b)
                assert (a.option_strings, a.nargs, a.dest) == (list(b.option_strings), b.nargs, b.dest)
                if a.option_strings and not c.is_sub(a):
                    option = a.option_strings[-1]
                    if option not in c.VALUES:  # (those ask for names: the same, but it takes a while)
                        assert c.value_candidates(a, option) == c.value_candidates(b, option)
                seen += 1
                if isinstance(a, argparse._SubParsersAction):
                    assert list(a.choices) == list(b.choices)
                    for name in a.choices:
                        walk(name, a.choices[name], b.choices[name])
        walk(None, real, revived)
    assert seen > 600


def test_the_snapshot_is_plain_data_that_marshal_keeps():
    import marshal
    data = c.snapshot(c.parser_of("kits"))
    assert marshal.loads(marshal.dumps(data)) == data


# --- the snapshot is used for the same files of sandbox/ only ----------------------------------------------------------

@pytest.fixture
def copy_of_the_tree(tmp_path):
    """sandbox/ with its own completion.py and agent_sandbox.py (the rest linked): a tree to change."""
    tree = tmp_path / "tree" / "sandbox"
    tree.mkdir(parents=True)
    for entry in SANDBOX.iterdir():
        if entry.name == "__pycache__":
            continue
        if entry.name in ("completion.py", "agent_sandbox.py") or entry.name.startswith("launcher_"):  # (and its parts)
            shutil.copy2(entry, tree / entry.name)
        else:
            (tree / entry.name).symlink_to(entry)
    return tree


def test_a_changed_file_makes_the_snapshot_stale_at_once(copy_of_the_tree, home):
    copy = load("completion_in_a_copy", copy_of_the_tree / "completion.py")
    assert copy.HERE_TEXT == str(copy_of_the_tree)
    assert copy.complete(["claude", "--zz-new"]) == []
    assert "parser-claude.bin" in cached_files(home)
    assert copy.complete(["claude", "--zz-new"]) == []  # (from the snapshot)
    anchor = '    p.add_argument("--version", action="version"'
    source = next(path for path in sorted(copy_of_the_tree.glob("launcher_[0-9][0-9]_*.py")) if anchor in path.read_text())
    text = source.read_text()
    assert text.count(anchor) == 1
    source.write_text(text.replace(anchor, '    p.add_argument("--zz-new-option", action="store_true", help="x")\n' + anchor))
    assert copy.complete(["claude", "--zz-new"]) == ["--zz-new-option"]
    assert copy.complete(["claude", "--zz-new"]) == ["--zz-new-option"]  # (and kept again)
    # an edit that keeps the size and puts the modification time back is another fingerprint as well (the change time
    # cannot be put back; Python's own bytecode of it would be as stale, so the parser is not asked here)
    before = copy.fingerprint()
    stamp = source.stat()
    source.write_text(source.read_text().replace("--zz-new-option", "--zz-new-optiox"))
    os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert source.stat().st_size == stamp.st_size and source.stat().st_mtime_ns == stamp.st_mtime_ns
    assert copy.fingerprint() != before


def test_a_file_added_or_removed_in_the_tree_is_a_new_fingerprint(copy_of_the_tree):
    copy = load("completion_in_a_copy2", copy_of_the_tree / "completion.py")
    before = copy.fingerprint()
    assert before is not None and copy.fingerprint() == before
    (copy_of_the_tree / "new_module.py").write_text("x = 1\n")
    added = copy.fingerprint()
    assert added != before
    (copy_of_the_tree / "new_module.py").unlink()
    assert copy.fingerprint() not in (None, added)  # (the folder's own time moved on)
    assert copy.fingerprint()[:4] == before[:4]
    (copy_of_the_tree / "__pycache__").mkdir(exist_ok=True)
    (copy_of_the_tree / "__pycache__" / "x.pyc").write_bytes(b"x")
    assert "__pycache__" not in [entry[0] for entry in copy.fingerprint()[-1]]


def test_another_python_or_place_is_another_fingerprint(monkeypatch):
    one = c.fingerprint()
    monkeypatch.setattr(c.sys, "version", "9.9.9 other")
    assert c.fingerprint() != one
    monkeypatch.undo()
    monkeypatch.setattr(c, "HERE_TEXT", str(SANDBOX / "launcher"))
    assert c.fingerprint() != one


def test_no_fingerprint_no_snapshot(home, monkeypatch):
    monkeypatch.setattr(c, "fingerprint", lambda: None)
    assert c.complete(["claude", "--mod"]) == ["--mode", "--mode-at-least", "--model"]
    assert cached_files(home) == []


# --- what is kept is trusted when it is ours and nobody else's to change ------------------------------------------------

def test_a_damaged_foreign_or_writable_file_is_not_used_and_is_made_anew(home, monkeypatch):
    assert c.complete(["net", "al"]) == ["allow"]
    file = home / "cache" / "sandbox-ai" / "completion" / "parser-net.bin"
    good = file.read_bytes()
    for damage in (b"", b"not marshal at all", good[:40], good[:-5] + b"\0\0\0\0\0"):
        file.write_bytes(damage)
        os.chmod(file, 0o600)
        assert c.complete(["net", "al"]) == ["allow"]
        assert file.read_bytes() == good, "made anew"
    os.chmod(file, 0o666)  # (writable by others)
    file.write_bytes(b"x" * 10)
    os.chmod(file, 0o666)
    assert c.read_cache("parser-net", c.fingerprint()) is None
    assert c.complete(["net", "al"]) == ["allow"] and file.read_bytes() == good
    monkeypatch.setattr(c.os, "geteuid", lambda: os.getuid() + 1)  # (not ours)
    assert c.read_cache("parser-net", c.fingerprint()) is None


def test_another_shape_is_not_used(home):
    import marshal
    assert c.complete(["net", "al"]) == ["allow"]
    file = home / "cache" / "sandbox-ai" / "completion" / "parser-net.bin"
    now = c.fingerprint()
    for kept in (("parser-net", now, "a string"), ("parser-kits", now, ()), ("parser-net", "older", ()), "text",
                 ("parser-net", now, ((("_StoreAction",), ("--x",), None),))):
        file.write_bytes(marshal.dumps(kept))
        os.chmod(file, 0o600)
        assert c.complete(["net", "al"]) == ["allow"], kept


def test_a_link_in_the_place_of_the_file_is_not_followed(home, tmp_path):
    folder = home / "cache" / "sandbox-ai" / "completion"
    assert c.complete(["net", "al"]) == ["allow"]
    other = tmp_path / "elsewhere.bin"
    shutil.move(folder / "parser-net.bin", other)
    (folder / "parser-net.bin").symlink_to(other)
    assert c.read_cache("parser-net", c.fingerprint()) is None


def test_no_place_for_the_cache_is_no_harm(home):
    (home / "cache").chmod(0o500)
    try:
        assert c.complete(["net", "al"]) == ["allow"]
        assert c.complete(["claude", "--mode", "h"]) == ["high"]
    finally:
        (home / "cache").chmod(0o700)
    (home / "cache" / "sandbox-ai").write_text("a file where the folder should be")
    assert c.complete(["net", "al"]) == ["allow"]


def test_a_written_file_is_whole_and_private(home):
    c.complete(["kits", ""])
    folder = home / "cache" / "sandbox-ai" / "completion"
    assert (folder.stat().st_mode & 0o777) == 0o700
    for path in folder.iterdir():
        assert (path.stat().st_mode & 0o777) == 0o600 and not path.name.endswith(".tmp")


def test_the_cache_folder_follows_xdg_cache_home_and_home(monkeypatch, tmp_path):
    assert c.cache_folder() == str(tmp_path / "cache" / "sandbox-ai" / "completion")
    monkeypatch.delenv("XDG_CACHE_HOME")
    assert c.cache_folder() == str(tmp_path / ".cache" / "sandbox-ai" / "completion")


def test_a_command_that_reads_your_state_is_never_kept(home):
    (home / "config" / "sandbox-ai" / "images" / "recipes").mkdir(parents=True)
    c.complete(["images", "extend", ""])
    assert not [name for name in cached_files(home) if "images" in name]
    assert "images" in c.UNCACHED


def test_a_name_that_is_no_command_is_never_a_file_name(home):
    for word in ("../x", "a/b", "ä", "", ".."):
        assert c.complete([word, ""]) == [c.FILES]
    assert cached_files(home) in ([], ["commands.bin"])


# --- every command: only the tree decides its parser --------------------------------------------------------------

WATCH = r'''
import importlib.util, json, os, sys
root = sys.argv[1]
spec = importlib.util.spec_from_file_location("compl", root + "/sandbox/completion.py")
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
here, prefixes = c.HERE_TEXT, (sys.base_prefix, sys.prefix, sys.exec_prefix, "/usr/lib", "/lib")
current, found = [None], {}
def hook(event, args):
    where = None
    if event == "open" and isinstance(args[0], (str, bytes)):
        where = os.fsdecode(args[0])
        if where.endswith(".pyc") or ".pyc." in where or where.startswith(("/proc/", "/dev/")):
            return
        if os.path.dirname(where) == here:  # a file of the tree: its mtime, ctime and size are the fingerprint's
            return
    elif event in ("os.listdir", "os.scandir", "glob.glob") and args and isinstance(args[0], (str, bytes)):
        where = os.fsdecode(args[0])
    elif event in ("subprocess.Popen", "os.system", "socket.connect"):
        where = event
    if where and not where.startswith(prefixes) and current[0]:
        found.setdefault(current[0], set()).add(f"{event} {where}")
sys.addaudithook(hook)
snapshots = {}
for command in sorted(c.commands()):
    current[0] = command
    parser = c.parser_of(command)
    current[0] = None
    if parser is not None and command not in c.UNCACHED:
        snapshots[command] = repr(c.snapshot(parser))
print(json.dumps({"reads": {k: sorted(v) for k, v in found.items()}, "snapshots": snapshots}))
'''


def run_watch(env_changes, home):
    env = {**{k: v for k, v in os.environ.items() if not k.startswith(("SANDBOX_AI", "XDG_"))},
           "HOME": str(home), "XDG_CACHE_HOME": str(home / "cache"), **env_changes}
    done = subprocess.run([sys.executable, "-I", "-c", WATCH, str(ROOT)], capture_output=True, text=True, env=env,
                          stdin=subprocess.DEVNULL, timeout=600)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.splitlines()[-1])


def test_only_the_commands_in_uncached_read_more_than_the_tree_and_none_has_another_parser_in_another_state(tmp_path):
    """The parser of a command that opens, lists or runs nothing outside the files of sandbox/ (and the standard library)
    is the same whatever you have and set (the second run has defaults, presets, kits, a server, recipes and options of the
    environment); a command that does is in UNCACHED."""
    empty = tmp_path / "empty"
    full = tmp_path / "full"
    for path in (empty, full):
        path.mkdir()
    config = full / ".config" / "sandbox-ai"
    (config / "images" / "recipes" / "mine").mkdir(parents=True)
    (config / "mcp.json").write_text(json.dumps({"tools": {"command": ["python3", "-V"]}}))
    (config / "defaults.json").write_text(json.dumps({"mode": "high", "agent_intro": False, "budget": 5}))
    (config / "presets").mkdir()
    (config / "presets" / "mine.json").write_text(json.dumps({"allow_host": ["example.org"]}))
    (config / "kits" / "mine").mkdir(parents=True)
    first = run_watch({}, empty)
    second = run_watch({"HOME": str(full), "XDG_CONFIG_HOME": str(full / ".config"), "SANDBOX_AI_EXPERIMENTAL": "1",
                        "SANDBOX_AI_INTRO": "0", "SANDBOX_AI_MODE": "paranoid", "LANG": "de_DE.UTF-8", "TERM": "dumb",
                        "SANDBOX_AI_PYTHON": sys.executable}, full)
    for run in (first, second):
        assert set(run["reads"]) == set(c.UNCACHED), run["reads"]
    assert set(first["snapshots"]) == set(second["snapshots"]) and len(first["snapshots"]) > 50
    different = [command for command in first["snapshots"] if first["snapshots"][command] != second["snapshots"][command]]
    assert not different, different


# --- a Tab press: nothing loaded that it does not need --------------------------------------------------------------

FORBIDDEN = {"argparse", "pathlib", "json", "importlib.util", "runpy", "re", "subprocess", "shutil", "tempfile", "hashlib",
             "contextlib", "textwrap", "gettext", "locale", "threading", "socket", "ssl", "fcntl", "datetime"}


def press(words, home, extra=None, entry=STUB, imports=False):
    env = {**{k: v for k, v in os.environ.items() if not k.startswith(("SANDBOX_AI", "XDG_", "NO_COLOR", "FORCE_COLOR"))},
           "HOME": str(home), "XDG_CACHE_HOME": str(home / "cache"), "XDG_STATE_HOME": str(home / "state"),
           "XDG_CONFIG_HOME": str(home / "config"), "XDG_DATA_HOME": str(home / "data"), **(extra or {})}
    flags = ["-X", "importtime"] if imports else []
    return subprocess.run([sys.executable, "-I", "-S", *flags, str(entry), "__complete", "--", *words], capture_output=True,
                          text=True, env=env, stdin=subprocess.DEVNULL, timeout=300)


def imported(done):
    return {line.split("|")[-1].strip() for line in done.stderr.splitlines() if line.startswith("import time:")}


@pytest.mark.parametrize("words", [["claude", "--mod"], ["claude", "--mode", ""], ["net", ""], ["list", "--"],
                                   ["mcp", "add", "--"], [""], ["cl"], ["kits", "show", "--"], ["--"]])
def test_a_warm_tab_press_imports_none_of_what_a_parser_needs(words, home):
    cold = press(words, home)
    assert cold.returncode == 0, cold.stderr[-500:]
    assert cached_files(home) or words == ["--"]  # (sandbox-ai's own options: nothing to keep)
    warm = press(words, home, imports=True)
    assert warm.returncode == 0 and warm.stdout == cold.stdout
    assert imported(warm) & FORBIDDEN == set(), imported(warm) & FORBIDDEN
    wanted = c.complete(words)
    assert warm.stdout.splitlines() == wanted


def test_the_press_through_main_py_gives_the_same_lines(home):
    one = press(["net", "cut", ""], home, entry=SANDBOX / "main.py")
    two = press(["net", "cut", ""], home, entry=STUB)
    assert one.stdout == two.stdout == "\n".join(c.CUT_MODES) + "\n"


def test_a_press_is_logged_when_it_is_asked_to_be_or_a_failure_is_on_record(home):
    plain = press(["net", "al"], home)
    assert plain.stdout == "allow\n" and not (home / "state" / "sandbox-ai" / "launcher.log").exists()
    debug = press(["net", "al"], home, {"SANDBOX_AI_DEBUG": "1"})
    assert debug.stdout == "allow\n"
    log = home / "state" / "sandbox-ai" / "launcher.log"
    assert log.is_file() and "sandbox-ai __complete" in log.read_text()
    log.unlink()
    states = home / "state" / "sandbox-ai" / "launcher.states.json"
    states.write_text(json.dumps({json.dumps(["command failed", "__complete -- net x"]): {"v": "1: boom", "t": 1}}))
    after_failure = press(["net", "al"], home)
    assert after_failure.stdout == "allow\n"  # (run logged, as every command: a success notes "ok" for its own line)


def test_complete_unlogged_says_when_launcher_log_is_not_needed(home, monkeypatch):
    assert main.complete_unlogged() is True  # (no state file)
    states = home / "state" / "sandbox-ai"
    states.mkdir(parents=True)
    (states / "launcher.states.json").write_text('{"x": 1}')
    assert main.complete_unlogged() is True
    (states / "launcher.states.json").write_text('{"[\\"command failed\\", \\"list\\"]": {"v": "1: x", "t": 1}}')
    assert main.complete_unlogged() is False
    (states / "launcher.states.json").write_text("{}")
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    assert main.complete_unlogged() is False
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "")
    assert main.complete_unlogged() is True
    (states / "launcher.states.json").chmod(0)
    if os.geteuid() != 0:
        assert main.complete_unlogged() is True  # (unreadable: the logged path notes nothing either)


def test_a_press_that_raises_runs_again_logged(home, monkeypatch):
    calls = []

    def run(path, args):
        calls.append(path)
        if len(calls) == 1:
            raise RuntimeError("first")
        return 0
    monkeypatch.setattr(main, "run_script", run)
    monkeypatch.setattr(main, "logged_command", lambda command, rest, call: call())
    assert main.main(["__complete", "--", "net", "a"]) == 0 and len(calls) == 2


def test_completion_imports_nothing_at_load_and_still_has_path_and_here():
    done = subprocess.run([sys.executable, "-I", "-S", "-c", (
        "import sys\nfrom _frozen_importlib import module_from_spec\nfrom _frozen_importlib_external import spec_from_file_location\n"
        f"spec = spec_from_file_location('c', {str(SANDBOX / 'completion.py')!r})\n"
        "m = module_from_spec(spec); spec.loader.exec_module(m)\n"
        "assert not {'argparse', 'pathlib', 'runpy'} & set(sys.modules), sorted(sys.modules)\n"
        "assert m.HERE == m.Path(m.HERE_TEXT) and m.HERE.name == 'sandbox' and 'pathlib' in sys.modules\n"
        "try:\n    m.nothing\nexcept AttributeError as exc:\n    print('ok', exc)\n")], capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout.startswith("ok"), done.stderr


def test_new_module_runs_a_file_as_importlib_util_does(tmp_path):
    (tmp_path / "thing.py").write_text("VALUE = __name__\n")
    made = main.new_module("a_thing", str(tmp_path / "thing.py"))
    assert made.__name__ == "a_thing" and not hasattr(made, "VALUE")
    made.__spec__.loader.exec_module(made)
    assert made.VALUE == "a_thing" and made.__file__ == str(tmp_path / "thing.py")


# --- `completion bash|zsh|fish`: the script, without the parser or the log ----------------------------------------------

@pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
def test_the_script_of_a_shell_is_printed_without_argparse(shell, home):
    done = subprocess.run([sys.executable, "-I", "-S", "-X", "importtime", str(STUB), "completion", shell],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120,
                          env={**os.environ, "XDG_STATE_HOME": str(home / "state"), "HOME": str(home)})
    assert done.returncode == 0 and done.stdout == c.SCRIPTS[shell]
    assert imported(done) & FORBIDDEN == set()
    assert c.main([shell]) == 0


def test_only_the_scripts_and_the_tab_press_skip_the_log(monkeypatch):
    seen = []
    monkeypatch.setattr(main, "complete_unlogged", lambda: True)
    monkeypatch.setattr(main, "run_script", lambda path, args: seen.append(("run", args)) or 0)
    monkeypatch.setattr(main, "logged_command", lambda command, rest, call: seen.append(("logged", rest)) or call())
    for argv in (["completion", "bash"], ["__complete", "--", "net", ""]):
        seen.clear()
        assert main.main(argv) == 0
        assert [kind for kind, _ in seen] == ["run"], argv
    for argv in (["completion", "install"], ["completion", "bash", "--no-rc"], ["completion", "install", "bash"],
                 ["completion"], ["completion", "tcsh"]):
        seen.clear()
        main.main(argv)
        assert seen[0][0] == "logged", argv  # (install writes files and can fail: logged as every command)
    monkeypatch.setattr(main, "complete_unlogged", lambda: False)
    seen.clear()
    main.main(["completion", "bash"])
    assert seen[0][0] == "logged"


# --- a start: what it no longer loads, and loads once -------------------------------------------------------------------

@pytest.fixture(scope="module")
def launcher():
    return load("agent_sandbox_for_test_performance_core_r3", SANDBOX / "agent_sandbox.py")


def test_building_the_parser_loads_no_help_style_and_the_help_is_laid_out_as_before(launcher, monkeypatch):
    def refuse():
        raise AssertionError("helpstyle loaded while the parser is built")
    monkeypatch.setattr(launcher, "load_helpstyle", refuse)
    parser = launcher.build_parser("claude")
    assert parser.formatter_class is launcher.HelpFormatter
    monkeypatch.undo()
    text = parser.format_help()
    assert text.startswith("Usage:  sandbox-ai claude [OPTIONS] [-- AGENT ARGS]") and "--workspace DIR[,DIR...]" in text
    assert type(parser._get_formatter()).__module__ != "argparse"  # (helpstyle's)
    bad = launcher.build_parser()
    with pytest.raises(ValueError, match="metavar"):  # (the check argparse makes at add_argument still holds)
        bad.add_argument("--x", nargs=2, metavar=("A", "B", "C"))


@pytest.mark.parametrize("workspaces, mounts, named, remote", [
    ([], [], [], False), (["/tmp/x"], ["/a:/mnt/a:ro"], ["code=/tmp/y"], False),
    (["sshfs://h/x"], [], [], True), (["SSHFS://h/x"], [], [], True), (["/tmp"], ["nfs://s/e:/mnt/e:ro"], [], True),
    (["/tmp"], [], ["code=smb://s/share"], True), (["sshfs:/h/x"], [], [], False), (["x/sshfs://h/x"], [], [], False),
    (["Nfs://s/e"], [], [], True), ([" sshfs://h/x"], [], [], False), (["ftp://h/x"], ["/a:/mnt/a:rw"], [], False)])
def test_remotefs_is_loaded_only_for_a_remote_folder(launcher, monkeypatch, workspaces, mounts, named, remote):
    remotefs = load("remotefs_for_test_performance_core_r3", SANDBOX / "remotefs.py")
    a = SimpleNamespace(workspaces=list(workspaces), mount=list(mounts), workspace_name=list(named), agent="claude",
                        pod_name=None)
    wanted = any(remotefs.is_remote(value) for value in [*workspaces, *mounts, *(n.partition("=")[2] for n in named)])
    assert wanted is remote
    loads = []
    monkeypatch.setattr(launcher, "load_remotefs_module", lambda: loads.append(1) or remotefs)
    if remote:
        monkeypatch.setattr(remotefs, "parse", lambda value: (_ for _ in ()).throw(KeyError("stop")))
        with pytest.raises(KeyError):
            launcher.plan_remote_mounts(a)
        assert loads == [1]
    else:
        assert launcher.plan_remote_mounts(a) == [] and loads == []
        assert a.remote_mounts == [] and a.remote_given == {}


def test_the_launcher_loads_mcp_py_once_per_run_and_a_test_gets_one_each_time(launcher, monkeypatch):
    assert launcher.RUN_MODULES is None  # (not run as __main__)
    one, two = launcher.load_mcp_module(), launcher.load_mcp_module()
    assert one is not two and one._launcher is not None
    monkeypatch.setattr(launcher, "RUN_MODULES", {})
    first = launcher.load_mcp_module()
    assert launcher.load_mcp_module() is first and first._launcher.AUTH_TARGETS == launcher.AUTH_TARGETS


def test_intro_asks_the_running_launcher_for_mcp_py_not_a_second_launcher(monkeypatch):
    intro = load("intro_for_test_performance_core_r3", SANDBOX / "intro.py")
    asked = []

    class Mcp:
        @staticmethod
        def definitions(project=None):
            return {}
    # (as launcher_namespace() hands it to intro: each folder's own mode included - r8's read-only intro fix)
    launcher = SimpleNamespace(workspace_targets=lambda a: [("/x", "/work")], parse_mount=lambda value: None,
                               workspace_mode=lambda a, index: "ro" if a.workspace_ro else "rw",
                               strict_mode=lambda a: False, devices=lambda a: [],
                               dns_lists_plan=lambda a: {"settings": None}, load_mcp_module=lambda: asked.append(1) or Mcp)
    monkeypatch.setattr(intro, "module", lambda name: (_ for _ in ()).throw(AssertionError(f"module({name})")))
    a = SimpleNamespace(agent="claude", mcp=["tools", "tools", "other"], mcp_socket_dir=None, mount=[], services=[],
                        workspace_ro=False, toolchain_plan=None, gpu=None, offline=False, mcp_mount=[])
    found = intro.resources(a, launcher)
    assert [item["name"] for item in found["mcp"]] == ["tools", "other"] and asked == [1]  # (once for both servers)
    plain = SimpleNamespace(**{k: v for k, v in vars(launcher).items() if k != "load_mcp_module"})
    monkeypatch.undo()
    monkeypatch.setattr(intro, "module", lambda name: Mcp)
    assert [item["name"] for item in intro.resources(a, plain)["mcp"]] == ["tools", "other"]  # (no loader: its own)


def test_mcp_py_loads_team_py_once_per_folder(monkeypatch, tmp_path):
    mcp = load("mcp_for_test_performance_core_r3", SANDBOX / "mcp.py")
    loads = []
    real = mcp.importlib.util.spec_from_file_location

    def counting(name, location, *args, **kwargs):
        if name == "team_for_mcp":
            loads.append(str(location))
        return real(name, location, *args, **kwargs)
    monkeypatch.setattr(mcp.importlib.util, "spec_from_file_location", counting)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert mcp.team_definitions() == mcp.team_definitions() == {} and len(loads) == 1
    other = tmp_path / "sandbox"
    other.mkdir()
    (other / "team.py").write_text("def definitions():\n    return {'team-x': {'command': ['x']}}\n")
    monkeypatch.setattr(mcp, "HERE", other)  # another folder: its team.py
    assert mcp.team_definitions() == {"team-x": {"command": ["x"]}} and len(loads) == 2
    assert mcp.team_definitions() == {"team-x": {"command": ["x"]}} and len(loads) == 2
    (other / "team.py").write_text("def definitions():\n    raise ValueError('damaged')\n")
    mcp._team = None
    assert mcp.team_definitions() == {}  # (a team that cannot be read is left out, as before)


# --- a listing: mcp.py only when an MCP server has left a state directory ---------------------------------------------

def test_a_listing_loads_mcp_py_only_for_a_server_that_left_a_state_directory(home, monkeypatch):
    starts = load("starts_for_test_performance_core_r3", SANDBOX / "starts.py")
    asked = []

    class Mcp:
        @staticmethod
        def status(name):
            return "running" if name == "up" else "stopped"
    monkeypatch.setattr(starts, "module", lambda name: asked.append(name) or Mcp)
    assert starts.mcp_entries() == {} and asked == []  # (no folder)
    root = home / "state" / "sandbox-ai" / "mcp"
    root.mkdir(parents=True)
    assert starts.mcp_entries() == {} and asked == []  # (a folder without a server)
    (root / "empty").mkdir()
    assert starts.mcp_entries() == {} and asked == []  # (a server's folder without its mcp.json: nothing to ask)
    for name in ("up", "down"):
        (root / name).mkdir()
        (root / name / "mcp.json").write_text(json.dumps({"backend": "podman", "pid": 5}))
    found = starts.mcp_entries()
    assert list(found) == ["up"] and found["up"]["state"] == "running" and found["up"]["pid"] == 5 and asked == ["mcp"]
    assert sorted(starts.mcp_entries(True)) == ["down", "up"] and asked == ["mcp", "mcp"]  # (once for each listing)
