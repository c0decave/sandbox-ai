"""C5 (dead-end audit r2; the decision of this round): a fix that needs root is no longer only printed on a terminal -
the command line asks once and then runs the shown `sudo ...` line itself; sudo asks for the password itself
(sandbox-ai never reads, keeps or pipes one). Without a terminal, and under --fix without the fix named, it stays the
printed lines; a program (--fix-plan, --json) still gets it as manual."""
import importlib.util
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


f = load("sudo_asked_fixes", "fixes.py")
APT = ("apt", ["sudo", "apt", "install", "-y"])


def runner(ran, status=0):
    def run(command, terminal=False):
        ran.append((command, terminal))
        return status, []
    return run


def test_on_a_terminal_the_sudo_line_is_asked_about_once_and_run_there():
    tool, ran, asked = f.tool_fix(["podman"], manager=APT), [], []
    assert f.rooted(tool) and tool["verdict"] == "manual"

    def read(question):
        asked.append(question)
        return "y"
    done = f.resolve("Podman is not installed", [tool], terminal=True, read=read, run_command=runner(ran),
                     out=lambda text: None)
    assert done == [tool["id"]] and len(asked) == 1
    assert ran == [(["sudo", "apt", "install", "-y", "podman"], True)]  # (this terminal: sudo asks there itself)


def test_a_bare_enter_runs_nothing_as_root():
    """Audit r3, C15: Enter was a yes to a list with `sudo ...` lines. It takes a typed y now - for the list's one
    question, for a fix asked on its own, and when a sudo line is only one of several fixes."""
    tool, image, ran, asked = f.tool_fix(["podman"], manager=APT), f.fix("image", "claude", "the image is not built", "build it", [["sandbox-ai", "build", "claude"]]), [], []

    def enter(question):
        asked.append(question)
        return ""
    for fixes in ([tool], [image, tool]):
        with pytest.raises(ValueError, match="sudo apt install -y podman"):
            f.resolve("not there", fixes, terminal=True, read=enter, run_command=runner(ran), out=lambda text: None)
        assert ran == [] and "[N]o (sudo: type y)" in asked[-1]
    offered = f.with_root(f.judge([tool], "medium"), True)
    assert f.ask(offered, "each", read=enter, out=lambda text: None) == [] and "[y/N]" in asked[-1]
    assert f.ask(offered, "each", read=lambda q: "y", out=lambda text: None) == offered
    # without a sudo line Enter stays the yes it was
    done = f.resolve("not there", [image], terminal=True, read=enter, run_command=runner(ran), out=lambda text: None)
    assert done == [image["id"]] and "[Y]es, all" in asked[-1]


def test_declined_or_without_a_terminal_it_stays_the_printed_line():
    tool, ran = f.tool_fix(["podman"], manager=APT), []
    for kwargs in ({"terminal": True, "read": lambda question: "n"}, {"terminal": False}):
        with pytest.raises(ValueError, match="sudo apt install -y podman"):
            f.resolve("Podman is not installed", [tool], run_command=runner(ran), out=lambda text: None, **kwargs)
    assert ran == []


def test_fix_alone_never_runs_sudo_only_the_fix_named_does_and_only_on_a_terminal():
    tool, ran = f.tool_fix(["podman"], manager=APT), []
    for terminal in (True, False):  # (--fix, --yes: no opt-in to a sudo line)
        with pytest.raises(ValueError, match="sudo apt install -y podman"):
            f.resolve("Podman is not installed", [tool], fix_all=True, terminal=terminal, run_command=runner(ran),
                      read=lambda question: pytest.fail("asked"), out=lambda text: None)
    with pytest.raises(ValueError):  # (named, but nobody there to type a password)
        f.resolve("Podman is not installed", [tool], only=[tool["id"]], terminal=False, run_command=runner(ran),
                  out=lambda text: None)
    assert ran == []
    done = f.resolve("Podman is not installed", [tool], only=[tool["id"]], terminal=True, run_command=runner(ran),
                     read=lambda question: pytest.fail("asked"), out=lambda text: None)
    assert done == [tool["id"]] and ran == [(["sudo", "apt", "install", "-y", "podman"], True)]


def test_a_program_still_gets_it_as_manual_and_what_is_run_says_sudo():
    tool = f.tool_fix(["podman"], manager=APT)
    (item,) = f.plan_json([tool], "medium", "all")["fixes"]
    assert item["verdict"] == "manual" and item["why"] == f.ROOT_WHY
    (offered,) = f.with_root([tool], True)
    assert offered["verdict"] == "offered" and offered["terminal"] and "sudo" in offered["security"]
    assert "SECURITY: runs with sudo" in f.what(offered)
    assert f.with_root([tool], False) == [tool] and f.with_root([tool], True, fix_all=True) == [tool]
    nothing = f.fix("mcp", "x", "the MCP server x is not added", "define it yourself", manual="no catalog lists it")
    assert not f.rooted(nothing) and f.with_root([nothing], True) == [nothing]  # (manual for another reason: stays)


def test_a_package_manager_without_root_is_asked_about_the_same_way_and_says_no_sudo():
    """Live on the Mac (2026-12-25): `brew install podman` was said to need root. It needs none - a host package all
    the same: asked about on a terminal, never by --fix alone."""
    tool, ran = f.tool_fix(["podman"], manager=("brew", ["brew", "install"])), []
    assert tool["verdict"] == "manual" and tool["why"] == f.PACKAGE_WHY and "root" not in tool["why"]
    (offered,) = f.with_root([tool], True)
    assert offered["verdict"] == "offered" and "sudo" not in offered["security"]
    with pytest.raises(ValueError, match="brew install podman"):
        f.resolve("Podman is not installed", [tool], fix_all=True, terminal=True, run_command=runner(ran),
                  read=lambda question: pytest.fail("asked"), out=lambda text: None)
    f.resolve("Podman is not installed", [tool], terminal=True, read=lambda question: "", run_command=runner(ran),
              out=lambda text: None)
    assert ran == [(["brew", "install", "podman"], True)]


def test_a_fix_with_a_root_line_among_others_runs_all_of_them_in_order():
    item = f.fix("host", "subids", "no IDs", "give your user IDs",
                 [["sudo", "usermod", "--add-subuids", "100000-165535", "u"], ["podman", "system", "migrate"]],
                 manual=f.ROOT_WHY)
    ran = []
    f.resolve("no IDs", [item], terminal=True, read=lambda question: "y", run_command=runner(ran),
              out=lambda text: None)
    assert [command[0] for command, _ in ran] == ["sudo", "podman"]


def test_the_doctor_asks_about_what_needs_root_and_fix_alone_leaves_it():
    doctor = load("sudo_asked_doctor", "doctor.py")
    fixes = doctor.fixes()
    tool, ran, asked = fixes.tool_fix(["podman"], manager=APT), [], []

    def read(question):
        asked.append(question)
        return "y"
    assert doctor.fixed([tool], False, True, read=read, run_command=runner(ran)) == [tool["id"]]
    assert ran == [(["sudo", "apt", "install", "-y", "podman"], True)] and len(asked) == 1
    ran.clear()
    assert not doctor.fixed([tool], True, False, run_command=runner(ran)) and ran == []  # (--fix, no terminal)
    assert not doctor.fixed([tool], True, True, read=lambda q: pytest.fail("asked"), run_command=runner(ran))
    assert ran == []  # (--fix on a terminal: what needs root is not its to run unasked, and --fix asks nothing needed)
    assert "asks, then runs them with sudo" in "\n".join(doctor.fix_lines([tool]))


def test_update_of_a_system_installation_is_run_with_sudo_when_asked(monkeypatch):
    main = load("sudo_asked_main", "main.py")
    ran, asked = [], []
    assert main.sudo_update(["--check"], terminal=False, run=ran.append) is None and ran == []
    assert main.sudo_update([], terminal=True, read=lambda question: "n", run=ran.append) is None and ran == []
    assert main.sudo_update([], terminal=True, read=lambda question: "", run=ran.append) is None and ran == []
    status = main.sudo_update(["--newest"], terminal=True, read=lambda question: asked.append(question) or "y",
                              run=lambda words: ran.append(words) or 0)
    assert status == 0 and ran[0][0] == "sudo" and ran[0][-2:] == ["update", "--newest"]
    assert "sudo asks for the password itself" in asked[0] and "[y/N]" in asked[0]  # (Enter runs nothing as root)
