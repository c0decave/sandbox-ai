"""Live bug 2026-12-26 (the user): "in terminals 'neu starten' nimmt KEIN neues claude image". A restart takes whatever
image carries the start's name (a new pod and container each run, `podman run --pull=never NAME`: shown live on a
Mac with a retagged image). What made the "new" image old was the build:

- 0.2.87 builds Claude Code, Codex and OpenCode at the release sandbox-ai reviewed (R3-3: 2.1.337), while the images
  built before carried a newer one (`latest` then: 2.1.346). A rebuild went silently OLDER - the restart then showed
  the older Claude Code. A rebuild keeps the newer version of the image there (said in one line); --pin goes older.
- A session with --with runs on the team image, which `build claude` never built: its restart stayed on the old
  Claude Code. Building claude, codex or opencode builds the team images that are there as well.
- `list --json` says which image a running start runs on ("image", from its run.json).

Each through the real ./sandbox-ai with the fake Podman of live_fakes (its image store and its labels)."""
import json
from pathlib import Path
import re

import pytest

import live_fakes as F

ROOT = Path(__file__).resolve().parents[1]
VERSION = "sandbox-ai.agent-version"


def reviewed(agent, file=None):
    text = (ROOT / "sandbox" / f"Containerfile.{file or agent}").read_text()
    return re.search(rf"^ARG {agent.upper()}_VERSION=(\S+)$", text, re.M).group(1)


def bump(version, by=9):
    major, minor, patch = version.split(".")
    return f"{major}.{minor}.{int(patch) + by}"


def older(version):
    major, minor, patch = version.split(".")
    return f"{major}.{minor}.{max(int(patch) - 9, 0)}" if int(patch) else f"{major}.{int(minor) - 1}.999"


def build_arg(call, name):
    found = [call[i + 1] for i, word in enumerate(call[:-1]) if word == "--build-arg" and call[i + 1].startswith(name)]
    return found[-1].partition("=")[2] if found else None


def tagged(call):
    return [call[i + 1] for i, word in enumerate(call[:-1]) if word == "--tag"]


@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


@pytest.mark.parametrize("agent", ["claude", "codex", "opencode"])
def test_a_rebuild_never_goes_older_than_the_image_there(host, agent):
    newer = bump(reviewed(agent))
    host.add_image(f"localhost/{agent}-sandbox:latest", f"localhost/{agent}-sandbox:base",
                   labels={VERSION: newer, "sandbox-ai.role": ""})
    done = host.run("build", agent)
    assert done.returncode == 0, done.stderr
    (call,) = [c for c in host.builds() if f"localhost/{agent}-sandbox:base" in tagged(c)]
    assert build_arg(call, f"{agent.upper()}_VERSION=") == newer, call
    assert f"{VERSION}={newer}" in call
    said = [line for line in done.stderr.splitlines() if f"{agent} -> {newer}" in line]
    assert said and "kept" in said[0] and reviewed(agent) in said[0], done.stderr  # (one line: why, and how to go older)
    assert host.images()[f"localhost/{agent}-sandbox:latest"]["labels"][VERSION] == newer


def test_a_rebuild_takes_the_reviewed_release_when_the_image_there_is_older(host):
    host.add_image("localhost/claude-sandbox:latest", "localhost/claude-sandbox:base",
                   labels={VERSION: older(reviewed("claude"))})
    done = host.run("build", "claude")
    assert done.returncode == 0, done.stderr
    (call,) = [c for c in host.builds() if "localhost/claude-sandbox:base" in tagged(c)]
    assert build_arg(call, "CLAUDE_VERSION=") == reviewed("claude")
    assert "kept" not in done.stderr


def test_pin_still_builds_an_older_release_on_purpose(host):
    host.add_image("localhost/claude-sandbox:latest", "localhost/claude-sandbox:base",
                   labels={VERSION: bump(reviewed("claude"))})
    done = host.run("build", "--pin", reviewed("claude"), "claude")
    assert done.returncode == 0, done.stderr
    (call,) = [c for c in host.builds() if "localhost/claude-sandbox:base" in tagged(c)]
    assert build_arg(call, "CLAUDE_VERSION=") == reviewed("claude")


def test_building_claude_builds_the_team_images_there_too(host):
    """A --with session runs on the team image: `build claude` (the Images page's, update --all's, outdated --update's)
    builds the team base and every team image with layers that is there, with the Claude Code it just built."""
    newer = bump(reviewed("claude"))
    host.add_image("localhost/claude-sandbox:latest", "localhost/claude-sandbox:base", labels={VERSION: newer})
    host.add_image("localhost/team-sandbox:latest", labels={"sandbox-ai.role": "team",
                                                             "sandbox-ai.claude-version": older(newer)})
    done = host.run("build", "claude")
    assert done.returncode == 0, done.stderr
    team = [c for c in host.builds() if "localhost/team-sandbox:latest" in tagged(c)]
    assert len(team) == 1, done.stderr
    assert build_arg(team[0], "CLAUDE_VERSION=") == newer and f"sandbox-ai.claude-version={newer}" in team[0]
    assert any("team" in line and "--with" in line for line in done.stderr.splitlines()), done.stderr
    assert host.images()["localhost/team-sandbox:latest"]["labels"]["sandbox-ai.claude-version"] == newer


def test_building_claude_without_a_team_image_builds_no_team(host):
    done = host.run("build", "claude")
    assert done.returncode == 0, done.stderr
    assert not [c for c in host.builds() if "localhost/team-sandbox:latest" in tagged(c)]


def test_building_claude_and_team_together_builds_the_team_once(host):
    host.add_image("localhost/team-sandbox:latest", labels={"sandbox-ai.role": "team"})
    done = host.run("build", "claude", "team")
    assert done.returncode == 0, done.stderr
    assert len([c for c in host.builds() if "localhost/team-sandbox:latest" in tagged(c)]) == 1, done.stderr


def test_the_team_build_never_goes_older_than_the_team_image_there(host):
    newer = bump(reviewed("codex", "team"))
    host.add_image("localhost/team-sandbox:latest", labels={"sandbox-ai.role": "team",
                                                             "sandbox-ai.codex-version": newer})
    done = host.run("build", "team")
    assert done.returncode == 0, done.stderr
    (call,) = [c for c in host.builds() if "localhost/team-sandbox:latest" in tagged(c)]
    assert build_arg(call, "CODEX_VERSION=") == newer and f"sandbox-ai.codex-version={newer}" in call
    assert build_arg(call, "CLAUDE_VERSION=") in (None, reviewed("claude", "team"))


def test_list_json_says_which_image_a_running_start_runs_on(host, tmp_path):
    """The run's image (run.json "image", written by the launcher with the image it starts): `list --json` names it,
    so the app and the web can say what a restart got."""
    runs = Path(host.env["XDG_RUNTIME_DIR"]) / "sandbox-ai" / "runs" / "claude-0a1b2c3d"
    runs.mkdir(parents=True)
    import os
    import subprocess
    sleeper = subprocess.Popen(["sleep", "60"])
    try:
        record = {"run": "claude-0a1b2c3d", "agent": "claude", "backend": "podman", "workspace": str(host.workspace),
                  "pid": sleeper.pid, "name": "plain", "kind": "agent", "image": "localhost/team-sandbox:latest",
                  "pid_ns": os.readlink("/proc/self/ns/pid")}
        spec = __import__("importlib.util").util.spec_from_file_location("launcher_for_rsimg",
                                                                          ROOT / "sandbox" / "agent_sandbox.py")
        launcher = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        record["pid_start"] = launcher.process_start(sleeper.pid)
        (runs / "run.json").write_text(json.dumps(record))
        done = host.run("list", "--json")
        assert done.returncode == 0, done.stderr
        rows = [row for row in json.loads(done.stdout) if row.get("run") == "claude-0a1b2c3d"]
        assert rows and rows[0].get("image") == "localhost/team-sandbox:latest", done.stdout
    finally:
        sleeper.kill()
        sleeper.wait()


def test_the_run_record_names_the_image_the_run_starts(tmp_path, monkeypatch):
    """register_run (the launcher's run.json) records the image the start runs on: the default name, an --image."""
    import importlib.util
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    spec = importlib.util.spec_from_file_location("launcher_for_rsimg_record", ROOT / "sandbox" / "agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    for argv, image in ((["claude"], "localhost/claude-sandbox:latest"),
                        (["claude", "--image", "localhost/mine:2"], "localhost/mine:2")):
        a = launcher.parse_args([*argv, "--workspace", str(tmp_path / "app")])
        launcher.validate(a)
        run = f"claude-{abs(hash(image)) % 0xffffffff:08x}"
        record = json.loads((launcher.register_run(a, run, tmp_path / "session") / "run.json").read_text())
        assert record["image"] == image
