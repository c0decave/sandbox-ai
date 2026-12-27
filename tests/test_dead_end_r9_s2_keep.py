"""Dead-end round 9, slice 2: `sandbox-ai keep NAME` on a terminal asks to save the ticked ones right there (as its
stop asks), instead of "save the ticked ones: sandbox-ai keep NAME --yes" to copy; without a terminal that line
stays."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_keep import keep, project, run  # noqa: E402,F401  (fixtures)
from test_net import fake_resolver, net, no_login_runtime, sandbox  # noqa: E402,F401  (fixtures)


def test_keep_on_a_terminal_asks_to_save_the_ticked_ones_and_saves_them(keep, run, monkeypatch):
    (run["dir"] / "devices.json").write_text(json.dumps(["/dev/ttyUSB0"]))
    lines = []
    assert keep.main(["codex-1234abcd"], out=lines.append) == 0  # (no terminal: listed, the line)
    assert "save the ticked ones: sandbox-ai keep" in lines[-1] and project(run)["options"] == []
    asked = []
    monkeypatch.setattr(keep, "terminal", lambda: True)
    monkeypatch.setattr(keep, "input", lambda question: asked.append(question) or "n", raising=False)
    lines.clear()
    assert keep.main(["codex-1234abcd"], out=lines.append) == 0
    assert asked and asked[0].startswith("Save the ticked ones into ") and asked[0].endswith("[Y/n/choose] ")
    assert project(run)["options"] == [] and "nothing saved" in lines
    monkeypatch.setattr(keep, "input", lambda question: asked.append(question) or "", raising=False)
    assert keep.main(["codex-1234abcd"], out=lines.append) == 0
    assert "/dev/ttyUSB0" in json.dumps(project(run)["options"])
    assert not any("sandbox-ai keep codex-1234abcd --yes" in line for line in lines)
