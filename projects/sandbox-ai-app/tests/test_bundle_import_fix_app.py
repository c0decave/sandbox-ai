"""The board import's Check names what is missing on the host it imports on (direct-fix round 0.2.87, audit G2): before,
"Missing here (identities): work - sandbox-ai identities add work" was a line to copy. Now "Make what is missing…"
makes what a sandbox-ai command makes without more input (an identity, a pulled image: the plan's "commands") and asks
for a missing secret's value (kept there), then the import is checked again."""
import json
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, widgets  # noqa: E402
from test_board_bundle_app import PLAN, env, recorded  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
VALUE = "tok_typed_and_never_logged"
IMAGE = "docker.io/library/redis@sha256:" + "a" * 64
MISSING = {"secrets": [{"name": "GH", "fix": "sandbox-ai secrets set GH"}],
           "identities": [{"name": "work", "fix": "sandbox-ai identities add work",
                           "commands": [["sandbox-ai", "identities", "add", "work"]]}],
           "images": [{"name": "cache", "fix": f"sandbox-ai images pull {IMAGE} --as cache",
                       "commands": [["sandbox-ai", "images", "pull", IMAGE, "--as", "cache"]]}],
           "vpn": [{"name": "mv", "fix": "sandbox-ai vpn add mv ..."}],
           # (from a bundle: never run - not one of the commands that make what is missing)
           "llm": [{"name": "x", "fix": "x", "commands": [["sandbox-ai", "rm", "-rf", "/"]]}]}


def dialog_checked(recorded, env, missing):  # noqa: F811
    from sandbox_ai_app import bundle_dialogs
    tmp_path, _asked = env
    bundle = tmp_path / "demo.json"
    bundle.write_text("{}")
    dialog = bundle_dialogs.ImportDialog(None, recorded, path=str(bundle))
    recorded.answers.append((0, json.dumps({**PLAN, "problems": [], "missing": missing}), ""))
    dialog.check_button.click()
    return dialog


def test_make_what_is_missing_makes_it_there_asks_the_secret_then_checks_again(qapp, recorded, env, monkeypatch):  # noqa: F811
    kept = []
    monkeypatch.setattr(recorded, "set_secret", lambda name, value, host="local", **kw: kept.append(
        (name, value, host)) or (0, "", ""))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "all")
    monkeypatch.setattr(widgets, "AUTO_SECRET", VALUE)
    dialog = dialog_checked(recorded, env, MISSING)
    assert not dialog.make_button.isHidden()
    recorded.calls.clear()
    dialog.make_button.click()
    commands = [args for args, _input in recorded.calls]
    assert ("identities", "add", "work") in commands and ("images", "pull", IMAGE, "--as", "cache") in commands
    assert not any("rm" in args for args in commands), "only what makes an identity or a pulled image runs"
    assert kept == [("GH", VALUE, "local")]
    assert commands[-1][:2] == ("board", "import") and "--check" in commands[-1], "checked again"
    assert not any(VALUE in " ".join(map(str, args)) for args in commands)


def test_nothing_that_can_be_made_shows_no_button_and_cancel_makes_nothing(qapp, recorded, env, monkeypatch):  # noqa: F811
    dialog = dialog_checked(recorded, env, {"vpn": MISSING["vpn"]})
    assert dialog.make_button.isHidden()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    dialog = dialog_checked(recorded, env, MISSING)
    recorded.calls.clear()
    dialog.make_button.click()
    assert recorded.calls == []
