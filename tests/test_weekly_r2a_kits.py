"""Weekly review R2-A, B5 (class-review/weekly-2026-12-27/R2-A.md): "Restart with it" carries the kit. A kit attached
to a running start that was started without any kit (or by an older sandbox-ai) is refused with the restart that
gives it; those words were `resume NAME --restart` - the restart kept the start's options, so it came back without
the kit and the attach was refused again. Through the launcher's own attach and ./sandbox-ai kits attach --json."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_kits_live import L, live, run_cli  # noqa: E402,F401


def test_the_restart_a_kit_attach_names_carries_the_kit(live):
    live.make(record={"kits_live": None})
    try:
        L.attach("web", kit="default", out=live.out)
    except ValueError as exc:
        assert getattr(exc, "restart", None) == ["resume", "web", "--restart", "--kit", "default"], vars(exc)
        assert getattr(exc, "code", None) == "restart"
    else:
        raise AssertionError("attached to a start that takes nothing while it runs")


def test_a_skill_attach_names_the_plain_restart(live):
    """A skill of a folder is no kit of the start: its restart stays the plain one (and says to attach again)."""
    live.make(record={"kits_live": None})
    folder = live.tmp / "skills" / "fresh"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: fresh\ndescription: a fresh skill\n---\nDo it.\n")
    try:
        L.attach("web", skill=str(folder), out=live.out)
    except ValueError as exc:
        assert getattr(exc, "restart", None) == ["resume", "web", "--restart"], vars(exc)
    else:
        raise AssertionError("attached")


def test_e2e_kits_attach_json_names_the_restart_with_the_kit(live):
    live.make("e2e", real_process=True, record={"kits_live": None})
    done = run_cli("kits", "attach", "e2e", "default", "--json")
    assert done.returncode == 1, done.stderr
    line = json.loads(done.stdout.strip().splitlines()[-1])
    assert line["code"] == "restart" and line["restart"] == ["resume", "e2e", "--restart", "--kit", "default"], line
