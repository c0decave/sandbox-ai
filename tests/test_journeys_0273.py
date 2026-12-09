"""Review 5 of 0.2.73: the parts of the release in journeys, through the real entry point (./sandbox-ai) with only
Podman, tmux and ssh faked (live_fakes.py): a kept session with a big HOME through gc --report, the start's end, a copy to
a host and a resume there; a new sandbox and a preset from a session, started as a dry run."""
import json

import pytest

from live_fakes import Host

MEMORY = "# memory\n- the user prefers short answers\n"
CONVERSATION = {
    ".claude/projects/-work/abc.jsonl": '{"type": "user", "message": "hello"}\n',
    ".claude/projects/-work/memory/MEMORY.md": MEMORY,
    ".claude/settings.json": "{}",
    ".cache/pip/wheels/big.whl": "w" * 3000,
    ".cache/ms-playwright/chromium/chrome": "c" * 1000,
    ".npm/_cacache/content-v2/x": "n" * 500,
    ".cache/huggingface/hub/model.bin": "m" * 2000,
    ".local/share/uv/python/cpython-3.12/bin/python3": "p" * 1500,
    "project/node_modules/lib/index.js": "j" * 100,
    "project/main.py": "print(1)\n",
}


def home_of(host, name="s1"):
    return host.home / ".local/state/sandbox-ai/sessions" / name / "home"


def files(home):
    return {str(path.relative_to(home)) for path in home.rglob("*") if path.is_file()}


@pytest.fixture
def two(tmp_path):
    here, there = Host(tmp_path / "here"), Host(tmp_path / "there")
    started = here.run("claude", "--name", "s1", env={"FAKE_PODMAN_RUN": "0:0",
                                                      "FAKE_PODMAN_WRITE_HOME": json.dumps(CONVERSATION)})
    assert started.returncode == 0, started.stderr
    return here, there


def test_a_big_kept_home_through_the_start_end_gc_report_and_a_copy_to_a_host(two):
    here, there = two
    kept = files(home_of(here))
    # the start's end dropped the download caches and nothing else: models, toolchains and build output stay for gc
    assert not {name for name in kept if name.startswith((".cache/pip", ".npm/_cacache"))}
    assert ".cache/ms-playwright/chromium/chrome" in kept, "the test tools' browsers are a toolchain: kept"
    assert {".cache/huggingface/hub/model.bin", ".local/share/uv/python/cpython-3.12/bin/python3",
            "project/node_modules/lib/index.js", ".claude/projects/-work/memory/MEMORY.md",
            ".claude/projects/-work/abc.jsonl", "project/main.py"} <= kept
    report = here.run("gc", "--report", "--json")
    assert report.returncode == 0, report.stderr
    found = json.loads(report.stdout)
    assert found["totals"]["classes"]["precious"] > 0 and [item["name"] for item in found["starts"]] == ["s1"]
    assert {"models", "toolchains", "build"} <= set(found["totals"]["classes"]), found["totals"]
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    copied = here.run("session", "copy", "s1", "ct1", f"--map={here.workspace}={there.workspace}", timeout=600)
    text = copied.stdout + copied.stderr
    assert "was imported on ct1 as s1" in text, text
    arrived = files(home_of(there))
    # what matters arrived, byte for byte; build output is left out as the caches are; models and toolchains go along
    assert (home_of(there) / ".claude/projects/-work/memory/MEMORY.md").read_text() == MEMORY
    assert {".claude/projects/-work/abc.jsonl", ".claude/settings.json", "project/main.py",
            ".cache/huggingface/hub/model.bin", ".local/share/uv/python/cpython-3.12/bin/python3"} <= arrived
    assert "project/node_modules/lib/index.js" not in arrived
    assert "regenerable not copied" in text


def test_a_new_sandbox_and_a_preset_from_a_session_start_as_dry_runs(tmp_path):
    here = Host(tmp_path / "here")
    (tmp_path / "apks").mkdir()
    (tmp_path / "second").mkdir()
    (tmp_path / "other").mkdir()
    started = here.run("claude", "--name", "s1", "--mount", f"{tmp_path}/apks:/mnt/apks:ro", "--workspace",
                       f"{here.workspace},{tmp_path}/second", env={"FAKE_PODMAN_RUN": "0:0"})
    assert started.returncode == 0, started.stderr
    for extra, workspaces in (([], 2), (["--without-workspaces"], 0), (["--workspace", str(tmp_path / "other")], 1)):
        made = here.run("session", "new-from", "s1", "--json", *extra)
        assert made.returncode == 0, made.stderr
        plan = json.loads(made.stdout)
        assert len(plan["workspaces"]) == workspaces and plan["problems"] == []
        dry = here.run(*plan["command"], "--dry-run")
        assert dry.returncode == 0, dry.stderr
    assert here.run("session", "preset", "s1", "--as", "my-s1").returncode == 0
    checked = here.run("presets", "check", "my-s1")
    assert checked.returncode == 0 and "ready" in checked.stdout, checked.stdout + checked.stderr
    dry = here.run("claude", "--preset", "my-s1", "--dry-run", "--name", "s3")
    assert dry.returncode == 0, dry.stderr
    # a folder of the maker's machine that is not there: named, with what to do - not a refusal of a path far above
    (tmp_path / "apks").rmdir()
    dry = here.run("claude", "--preset", "my-s1", "--dry-run", "--name", "s3")
    assert dry.returncode != 0 and "--preset-value apks=PATH" in dry.stderr, dry.stderr
