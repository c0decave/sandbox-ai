"""Performance round 5 of 0.2.69, the app's own start: what the window's start no longer does twice or for nothing.

- The launcher's option parser is built once for parser_actions() and canonical_options() together (20 ms each).
- A model drop-down without a model in it (no server registered) is not marked with traffic lights, and the profiles
  table (read and checked whole: 65 ms) is not loaded for it."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_the_launchers_parser_is_built_once_for_the_actions_and_the_canonical_options(monkeypatch):
    sai = backend.SandboxAI()
    built = []
    original = sai.launcher.build_parser
    monkeypatch.setattr(sai.launcher, "build_parser", lambda *a: built.append(1) or original(*a))
    assert sai.parser_actions() and sai.canonical_options(["-w", "/x", "--gui"])
    assert sai.canonical_options(["-w", "/y"]) == ["--workspace", "/y"]
    assert len(built) == 1, "one parser for both"


def test_a_combo_without_models_does_not_load_the_profiles_table(qapp, monkeypatch):
    from sandbox_ai_app import model_profile, model_profile_view as MPV
    combo = QtWidgets.QComboBox()
    combo.addItem("The agent's own provider", "")
    combo.addItem("server", "lmstudio")  # (a server's name alone: no model)
    loaded = []
    monkeypatch.setattr(model_profile, "table", lambda sai: loaded.append(1))
    MPV.mark_combo(combo, backend.SandboxAI())
    assert not loaded


def test_a_combo_with_a_model_still_asks_for_the_table(qapp, monkeypatch):
    from sandbox_ai_app import model_profile, model_profile_view as MPV
    combo = QtWidgets.QComboBox()
    combo.addItem("server:model", "lmstudio:some-model")
    loaded = []
    monkeypatch.setattr(model_profile, "table", lambda sai: loaded.append(1))
    MPV.mark_combo(combo, backend.SandboxAI())
    assert loaded
