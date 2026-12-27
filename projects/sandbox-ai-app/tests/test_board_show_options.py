"""Board review (is a setup SHOWN as it starts), every option of the launcher: each action of the launcher's own parser,
in each spelling (short, long, `--option=value`, a bare optional value), goes argv -> board -> the board's start, and
the launcher reads that start as the same namespace. An option no part owns is in Other options, never gone.

The options are taken from the parser's actions, so one added to the launcher is covered without a line here."""
import contextlib
import io
import os
import random

import pytest

from sandbox_ai_app import backend, board as B

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def sai():
    return backend.SandboxAI()


# -- two switches of one setting: the launcher takes the last one given --

@pytest.mark.parametrize("argv, shown", [(["--no-intro", "--intro"], "--intro"), (["--intro", "--no-intro"], "--no-intro"),
                                         (["-ni", "-in"], "--intro"), (["--no-tmux", "--tmux"], "--tmux"),
                                         (["--tmux", "--no-tmux"], "--no-tmux")])
def test_flags_that_undo_each_other_are_shown_as_the_last_one_given(sai, argv, shown):
    board = B.from_argv(sai, "claude", argv)
    _, found, _ = B.values(board, sai)
    held = {name for name in ("--intro", "--no-intro", "--tmux", "--no-tmux") if found.get(name)}
    assert held == {shown}, (argv, held)
    assert not [p for p in B.problems(sai, board) if "both required" in p.text]


# -- every option of the launcher's parser --

def parse(sai, agent, argv):
    err = io.StringIO()
    tail = []
    if "--" in argv:
        position = argv.index("--")
        argv, tail = argv[:position], argv[position + 1:]
    try:
        with contextlib.redirect_stderr(err):
            namespace = sai.launcher.build_parser(agent).parse_args([agent, *argv])
    except SystemExit:
        return None
    namespace.agent_args = tail
    return vars(namespace)


SAMPLES = {"workspace": "/tmp/pa", "mount": "/tmp/m1:/mnt/m1:ro", "memory": "2g", "cpus": "2", "pids": "100",
           "tmp_size": "64m", "device": "/dev/video0", "allow_tcp": "192.0.2.5:22", "allow_host_port": "3000",
           "decide": "pushes=deny", "allow_http": "api.example.com GET /x", "secret_env": "A=B",
           "api_key": "api.example.com=KEY", "copy": "/tmp/a:.b", "rules": "/tmp/r.json", "service": "db=postgres",
           "toolchain": "python", "publish": "8080:80", "checkpoint_every": "5", "ask_timeout": "30", "budget": "3",
           "llm_traffic_limit": "100", "companions": "codex", "env": "FOO", "mcp_limits": "m1:memory=1g",
           "mcp_env": "m1:A=b", "mcp_service": "m1:db"}
# (a second value for the repeatable options whose values are not "the first one plus x")
SECOND = {"workspace": ("/tmp/pa", "/tmp/pb"), "mount": ("/tmp/m1:/mnt/m1:ro", "/tmp/m2:/mnt/m2:rw"),
          "device": ("/dev/video0", "/dev/video1"), "decide": ("pushes=deny", "pushes@example.com=allow"),
          "allow_tcp": ("192.0.2.5:22", "192.0.2.6:23"), "allow_host_port": ("3000", "3001"),
          "allow_http": ("api.example.com GET /x", "api.example.com POST /y"), "secret_env": ("A=B", "C=D"),
          "api_key": ("api.example.com=KEY", "other.example.com=KEY2"), "copy": ("/tmp/a:.b", "/tmp/c:.d"),
          "rules": ("/tmp/r.json", "/tmp/s.json"), "service": ("db=postgres", "cache=redis"),
          "toolchain": ("python", "go"), "publish": ("8080:80", "8081:81"), "env": ("FOO", "BAR"),
          "mcp_limits": ("m1:memory=1g", "m2:pids=64"), "mcp_env": ("m1:A=b", "m1:C=d"),
          "mcp_service": ("m1:db", "m2:db"), "kit": ("base", "web"), "allow_host": ("a.example", "b.example"),
          "no_inspect": ("a.example", "b.example"), "nameserver": ("9.9.9.9", "1.1.1.1"),
          "allow_domain": ("a.example", "b.example"), "allow": ("10.0.0.0/8", "192.0.2.1")}
# (they read or change what is started, or are no start of a board)
SKIPPED = {"help", "version", "preset", "preset_value", "config", "dry_run", "fix", "fix_only", "fix_plan",
           "last_config", "probe"}


def forms_of(action):
    """The spellings one option is given in: each short and long form, `--option=value`, a bare optional value."""
    longs = [name for name in action.option_strings if name.startswith("--")]
    if action.nargs == 0:
        return [[name] for name in action.option_strings]
    values = [str(c) for c in action.choices] if action.choices else [SAMPLES.get(action.dest, f"v_{action.dest}")]
    forms = []
    for value in values[:3]:
        for name in action.option_strings:
            forms.append([name, value])
            if name in longs:
                forms.append([f"{name}={value}"])
    if action.nargs == "?":
        forms.append([longs[-1]])
    if type(action).__name__ in ("_AppendAction", "ListOption") and not action.choices:
        # a repeatable option given twice (what the launcher keeps both of), and one value that holds a comma
        first, second = SECOND.get(action.dest, (values[0], values[0] + "x"))
        forms.append([longs[-1], first, longs[-1], second])
        forms.append([action.option_strings[0], first, action.option_strings[0], second])
    return forms


def option_actions(sai):
    """Every option of the human's: the launcher's own options of one start (backend.INTERNAL_OPTIONS, its list) never
    stay on a board and never go with its start (test_host_internal_options)."""
    sai.parser_actions()
    return [a for a in sai.launcher.build_parser("claude")._actions
            if a.option_strings and a.dest not in SKIPPED and a.option_strings[-1] not in backend.INTERNAL_OPTIONS]


def differences(before, after):
    return {k: (v, after.get(k)) for k, v in before.items() if k != "no_config" and v != after.get(k)
            and not (isinstance(v, list) and sorted(map(str, v)) == sorted(map(str, after.get(k) or [])))}


def test_every_option_of_the_launcher_comes_back_as_the_same_start(sai):
    """For every action of the launcher's parser, in every spelling: argv -> board -> the board's start gives the
    launcher the same namespace (a part's setting or Other options: never gone)."""
    wrong, checked = [], 0
    for action in option_actions(sai):
        for argv in forms_of(action):
            before = parse(sai, "claude", argv)
            if before is None:
                continue  # (a sample the launcher itself refuses: no start)
            board = B.from_argv(sai, "claude", argv)
            after = parse(sai, "claude", B.launcher_argv(sai, board, local=False))
            if after is None:
                wrong.append((argv, "the board's start is refused"))
                continue
            if differences(before, after):
                wrong.append((argv, differences(before, after)))
            checked += 1
    assert not wrong, wrong[:5]
    assert checked > 400


def test_options_of_several_kinds_given_together_arrive_as_given(sai):
    rng = random.Random(7)
    pool = [rng.choice(forms_of(action)) for action in option_actions(sai)]
    wrong = []
    for _ in range(600):
        argv = [token for form in rng.sample(pool, rng.randint(2, 8)) for token in form]
        tail = rng.choice([[], ["fix it", "-p", "a b"]])
        before = parse(sai, "claude", argv + (["--", *tail] if tail else []))
        if before is None:
            continue
        board = B.from_argv(sai, "claude", argv, tail)
        agent, found, agent_args = B.values(board, sai)
        out = B.launcher_argv(sai, board, local=False) + (["--", *agent_args] if agent_args else [])
        after = parse(sai, "claude", out)
        if after is None or differences(before, after):
            wrong.append((argv, tail, None if after is None else differences(before, after)))
    assert not wrong, wrong[:3]


# -- a mount as the launcher reads it --

@pytest.mark.parametrize("value, fields", [
    ("sshfs://me@lab.example/data:/mnt/d:ro", ("sshfs://me@lab.example/data", "/mnt/d", "ro")),
    ("sshfs://me@lab.example:2222/data:/mnt/d:rw", ("sshfs://me@lab.example:2222/data", "/mnt/d", "rw")),
    ("sshfs://me@[::1]/data:/mnt/d:ro", ("sshfs://me@[::1]/data", "/mnt/d", "ro")),
    ("/a:b/c:/mnt/x:ro", ("/a:b/c", "/mnt/x", "ro")),
    # a remote mount without its mode is one the launcher refuses: shown whole, not cut into wrong fields
    ("sshfs://me@lab.example/data:/mnt/d", ("sshfs://me@lab.example/data:/mnt/d", "", "ro")),
    ("sshfs://me@lab.example/data", ("sshfs://me@lab.example/data", "", "ro")),
])
def test_a_mount_is_cut_into_its_fields_as_the_launcher_cuts_it(sai, value, fields):
    board = B.from_argv(sai, "claude", ["--mount", value])
    assert [(n.props["source"], n.props["dest"], n.props["mode"]) for n in board.of_kind("mount")] == [fields]
    assert not board.extra
