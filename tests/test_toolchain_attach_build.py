"""`sandbox-ai toolchain attach RUN NAME` of a toolchain its host's store does not have (user report 2026-12-25: a
session on another host, the app showed only "What fixes it (copy these lines)"). The app builds what it needs, and
so does the command: on a terminal it asks once, adds it from the signed catalog, then attaches; --yes does it without
asking; without a terminal and without --yes it refuses with the lines that fix it, naming --yes. Driven through
toolchains.main as `sandbox-ai toolchain attach` runs it, the store an empty one of this test, the fix's command a
stand-in that only records it (no download), the mount itself not done (attach records what it was given).
"""
import importlib.util
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cli(tmp_path, monkeypatch):
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    spec = importlib.util.spec_from_file_location("tcbuild_toolchains", ROOT / "sandbox" / "toolchains.py")
    toolchains = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(toolchains)
    launcher = toolchains.module("agent_sandbox")
    record = {"run": "claude-1", "mode": "medium"}
    monkeypatch.setattr(toolchains.module("net"), "running", lambda: {"claude-1": record})
    monkeypatch.setattr(toolchains.module("net"), "choose", lambda runs, run, command=None: record)
    ran, attached = [], []
    log = tmp_path / "ran.txt"

    def runnable(command):  # the fix's `sandbox-ai toolchain add NAME`, recorded instead of downloaded
        return [sys.executable, "-c", "import sys; open(sys.argv[1], 'a').write(' '.join(sys.argv[2:]) + '\\n')",
                str(log), *command]
    monkeypatch.setattr(launcher.FIXES, "runnable", runnable)
    monkeypatch.setattr(launcher, "fix_questions_default", lambda: "all")
    monkeypatch.setattr(toolchains, "attach", lambda rec, value, **kw: attached.append((rec["run"], value)) or [value])
    # (the signed catalog has it for this machine: nothing fetched)
    monkeypatch.setattr(toolchains, "read_catalog", lambda *a, **k: (
        [{"name": "pyside6", "version": "6.10.1", "arch": toolchains.machine()}], {"state": "good"}, []))

    class CLI:
        def __init__(self):
            self.toolchains, self.launcher, self.attached, self.said = toolchains, launcher, attached, []

        def ran(self):
            return log.read_text().splitlines() if log.exists() else []

        def run(self, *argv, terminal=False, answers=()):
            answers = list(answers)
            monkeypatch.setattr(launcher.FIXES, "on_terminal", lambda: terminal)
            monkeypatch.setattr(launcher.FIXES, "answer", lambda question, read=None: self.said.append(question)
                                or (answers.pop(0) if answers else pytest.fail(f"asked: {question}")))
            return toolchains.main(["attach", *argv], out=self.said.append)
    return CLI()


def test_on_a_terminal_a_yes_adds_the_toolchain_then_attaches_it(cli):
    assert cli.run("claude-1", "pyside6", terminal=True, answers=["y"]) == 0
    assert cli.ran() == ["sandbox-ai toolchain add pyside6"]
    assert cli.attached == [("claude-1", "pyside6")]
    assert sum("[Y]es" in said for said in cli.said) == 1  # asked once


def test_on_a_terminal_a_no_adds_nothing_and_refuses_with_the_fix(cli, capsys):
    assert cli.run("claude-1", "pyside6", terminal=True, answers=["n"]) == 1
    assert cli.ran() == [] and cli.attached == []
    assert "  sandbox-ai toolchain add pyside6" in capsys.readouterr().err


def test_yes_adds_it_without_asking_then_attaches(cli):
    assert cli.run("claude-1", "pyside6", "--yes") == 0  # (no terminal: --yes alone is the consent)
    assert cli.ran() == ["sandbox-ai toolchain add pyside6"]
    assert cli.attached == [("claude-1", "pyside6")]
    assert not any("[Y]es" in said for said in cli.said)


def test_without_a_terminal_it_refuses_with_the_lines_that_fix_it_and_names_yes(cli, capsys):
    assert cli.run("claude-1", "pyside6") == 1
    assert cli.ran() == [] and cli.attached == []
    err = capsys.readouterr().err
    assert "is not in the store" in err and "  sandbox-ai toolchain add pyside6" in err
    assert "Or attach it again with --yes" in err


def test_a_failed_add_is_said_first_and_nothing_is_attached(cli, capsys, monkeypatch):
    monkeypatch.setattr(cli.launcher.FIXES, "runnable", lambda command: [
        sys.executable, "-c", "import sys; print('no toolchain pyside6 in the catalog'); sys.exit(3)"])
    assert cli.run("claude-1", "pyside6", "--yes") == 1
    assert cli.attached == []
    err = capsys.readouterr().err
    tail = err[err.index("sandbox-ai toolchain: "):]
    assert tail.startswith("sandbox-ai toolchain: fix 1/1 failed: sandbox-ai toolchain add pyside6 ended with exit "
                           "status 3") and "no toolchain pyside6 in the catalog" in tail


def test_one_the_catalog_has_not_for_this_machine_is_said_as_that_not_offered(cli, capsys, monkeypatch):
    """pyside6 on a Mac (aarch64: the catalog has it for x86_64 only) - live 2026-12-25: offered, its add then failed.
    Said at once why it cannot be added here; nothing asked, nothing run. A catalog that cannot be read (offline)
    is no reason: the offer stands, the add says what it finds."""
    entry = {"name": "pyside6", "version": "6.10.1", "arch": "x86_64"}
    monkeypatch.setattr(cli.toolchains, "machine", lambda: "aarch64")
    monkeypatch.setattr(cli.toolchains, "read_catalog", lambda *a, **k: ([entry], {"state": "good"}, []))
    assert cli.run("claude-1", "pyside6", terminal=True) == 1  # (asked: pytest.fail)
    err = capsys.readouterr().err
    assert "the catalog has pyside6 for x86_64, not for this machine (aarch64)" in err and "--yes" not in err
    assert cli.ran() == [] and cli.attached == []
    assert cli.toolchains.catalog_refuses(["pyside6"]) == [
        ("pyside6", "the catalog has pyside6 for x86_64, not for this machine (aarch64)")]
    assert cli.toolchains.catalog_refuses(["pyside6"], catalog=lambda: ([{**entry, "arch": "aarch64"}], {}, [])) == []

    def offline():
        raise ValueError("https://...: Network is unreachable")
    monkeypatch.setattr(cli.toolchains, "read_catalog", lambda *a, **k: offline())
    assert cli.toolchains.catalog_refuses(["pyside6"]) == []
    assert cli.run("claude-1", "pyside6", "--yes") == 0 and cli.ran() == ["sandbox-ai toolchain add pyside6"]


# --- --json: the refusal for programs (the app's live actions, audit G1): one JSON object, never a question ------------

def refusal_of(said):
    """The one JSON line `toolchain attach --json` printed on standard output for its refusal."""
    import json
    lines = [line for line in said if line.startswith("{")]
    assert len(lines) == 1, said
    return json.loads(lines[0])


def test_json_gives_the_add_as_a_fix_and_asks_nothing_even_on_a_terminal(cli):
    assert cli.run("claude-1", "pyside6", "--json", terminal=True) == 1  # (asked: pytest.fail)
    assert cli.ran() == [] and cli.attached == []
    data = refusal_of(cli.said)
    assert data["ok"] is False and data["code"] == "fixes" and data["refused"] == data["error"]
    assert "is not in the store" in data["refused"] and "copy these lines" not in data["refused"]
    (item,) = data["fixes"]
    assert item["id"] == "toolchain:pyside6" and item["verdict"] == "offered"
    assert item["commands"] == [["sandbox-ai", "toolchain", "add", "pyside6"]]


def test_json_with_yes_adds_and_attaches_as_yes_does(cli):
    assert cli.run("claude-1", "pyside6", "--json", "--yes") == 0
    assert cli.ran() == ["sandbox-ai toolchain add pyside6"] and cli.attached == [("claude-1", "pyside6")]


def test_json_says_a_restart_with_its_words(cli, monkeypatch):
    """Kept for the next start (a Mac's VM): code restart with the restart's words (the app offers that restart)."""
    def restart_only(record, value, **kw):
        cli.toolchains.refuse_live(record, value, "runs in podman machine's VM", keeper=lambda record, value: True)
    monkeypatch.setattr(cli.toolchains, "missing", lambda values, found=None: [])
    monkeypatch.setattr(cli.toolchains, "session_of", lambda record: "s1")
    monkeypatch.setattr(cli.toolchains, "attach", restart_only)
    assert cli.run("claude-1", "pyside6", "--json") == 1
    data = refusal_of(cli.said)
    assert data["code"] == "restart" and data["restart"] == ["resume", "s1", "--restart"] and data["fixes"] == []
    assert "restart it now with: sandbox-ai resume s1 --restart" in data["refused"]


def test_another_version_attached_carries_its_detach_as_a_fix(cli, monkeypatch, tmp_path):
    """jdk 21 attached, jdk@17 asked for: one version per sandbox - its detach is an offered fix (the app detaches,
    then attaches again), not only the words "detach it first"."""
    spec = importlib.util.spec_from_file_location("tcbuild_toolchains_real", ROOT / "sandbox" / "toolchains.py")
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)  # (the fixture's toolchains.attach only records)
    launcher = t.module("agent_sandbox")
    (tmp_path / "session" / "bin").mkdir(parents=True)
    monkeypatch.setattr(t, "check_policy", lambda launcher: None)
    monkeypatch.setattr(t, "resolved", lambda values, found=None: [{"name": "jdk", "version": "17.0.1"}])
    monkeypatch.setattr(t, "session_folder", lambda directory: tmp_path / "session")
    monkeypatch.setattr(t, "attached", lambda record: [{"name": "jdk", "version": "21.0.9"}])
    monkeypatch.setattr(t, "unusable", lambda entry, where="": None, raising=False)
    monkeypatch.setattr(launcher, "machine_record", lambda record: False)
    with pytest.raises(ValueError, match="detach it first") as refused:
        t.attach({"run": "claude-1"}, "jdk@17", launcher=launcher)
    (item,) = refused.value.fixes
    assert item["id"] == "toolchain-detach:jdk" and item["verdict"] == "offered"
    assert item["commands"] == [["sandbox-ai", "toolchain", "detach", "claude-1", "jdk"]]


def test_catalog_says_why_it_offers_nothing_and_what_is_for_other_machines(cli, monkeypatch):
    """Audit 5 F1/F3: an unverifiable signature dropped the whole catalog with "In a terminal: ..."; the arm64 Mac
    never heard of pyside6. `toolchain catalog --json` names both, and the fix that makes the check possible."""
    t = cli.toolchains
    said, fixes = t.signature_problem({"state": "unsigned", "reason": "signatures need ssh-keygen (OpenSSH 8.1)"})
    assert "cannot be verified" in said and fixes[0]["kind"] == "tool" and fixes[0]["name"] == "ssh-keygen"
    assert t.signature_problem({"state": "good"}) == ("", [])
    assert "sandbox-ai update" in t.signature_problem({"state": "unsigned", "reason": "no signing key is trusted "
                                                                                       "yet (x)"})[0]
    entries = [{"name": "pyside6", "arch": "x86_64"}, {"name": "rust", "arch": "aarch64"},
               {"name": "rust", "arch": "x86_64"}]
    assert t.elsewhere(entries, arch="aarch64") == [{"name": "pyside6", "arch": ["x86_64"]}]
    assert t.elsewhere(entries, arch="x86_64") == []
