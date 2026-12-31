"""User 2026-12-26 ("wann wird ein neues claude image generell genommen? im idealfall immer wenn ein neues vorhanden
ist"): a running session keeps the image it was started with - never restarted unasked -, but `sandbox-ai list`
says which run on an older image than the one their name has now ("older_image": true in --json, a line below the
table) and how to take the new one (resume NAME --restart). Through the listing's own entry (st.main) with a fake
podman on PATH (podman ps / podman images as JSON)."""
import json
import os
import stat

import pytest

from test_starts import isolated, register, st  # noqa: F401

NEW_ID, OLD_ID = "a" * 64, "b" * 64


@pytest.fixture
def podman(tmp_path, monkeypatch):
    """A fake podman whose `ps` says the pod agent-web runs claude's image by OLD_ID (and agent-new by NEW_ID), whose
    `images` names NEW_ID localhost/claude-sandbox:latest. Every call logged."""
    bin_dir, log = tmp_path / "bin", tmp_path / "podman.log"
    bin_dir.mkdir()
    containers = [{"PodName": "agent-web", "Image": "localhost/claude-sandbox:latest", "ImageID": OLD_ID[:12]},
                  {"PodName": "agent-web", "Image": "localhost/podman-pause:latest", "ImageID": "c" * 12,
                   "IsInfra": True},
                  {"PodName": "agent-new", "Image": "localhost/claude-sandbox:latest", "ImageID": NEW_ID}]
    images = [{"Names": ["localhost/claude-sandbox:latest"], "Id": NEW_ID}]
    script = bin_dir / "podman"
    script.write_text(f"""#!/bin/sh
echo "$*" >> {log}
case "$1" in
  ps) echo '{json.dumps(containers)}' ;;
  images) echo '{json.dumps(images)}' ;;
  *) echo '[]' ;;
esac
""")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    st.module("image_refresh")._marks.clear()
    return log


def listing(argv):
    lines = []
    assert st.main(["list", *argv], out=lines.append) == 0
    return lines


def test_list_json_marks_the_running_session_on_an_older_image(podman):
    register("claude-0000aaaa", name="web", pod="agent-web")
    register("claude-1111bbbb", name="fresh", pod="agent-new")
    found = {e["name"]: e for e in json.loads("\n".join(listing(["--json"])))}
    assert found["web"].get("older_image") is True
    assert "older_image" not in found["fresh"]


def test_list_says_below_the_table_how_to_take_the_newer_image(podman):
    register("claude-0000aaaa", name="web", pod="agent-web")
    said = [line for line in listing(["-nc"]) if "older image" in line]
    # (one short line since the CLI tables A of 0.2.91: "a newer one is there" left out - "older" says it)
    assert len(said) == 1 and said[0].startswith("web runs on an older image: ")
    assert "sandbox-ai resume web --restart" in said[0] or "sandbox-ai stop web" in said[0], said


def test_list_watch_carries_the_mark_too(podman):
    register("claude-0000aaaa", name="web", pod="agent-web")
    lines = []
    assert st.main(["list", "--json", "--watch", "--timeout", "0"], out=lines.append) == 0
    (entry,) = [e for e in json.loads("\n".join(lines))["entries"] if e["name"] == "web"]
    assert entry["older_image"] is True


def test_nothing_running_asks_podman_nothing(podman):
    assert listing(["--json"]) == ["[]"] and not podman.exists()
