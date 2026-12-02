"""The Board's live part ("NAME runs this project now") names the run's security mode as it is now: "high (was
medium at the start)" once `sandbox-ai mode` changed it while it runs."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402
from test_remote_parity import MADE, answer, cleaned, env, sai  # noqa: E402,F401 - shared fixtures
from test_board_devices import RUN, board, inspect, no_cache  # noqa: E402,F401 - the fixtures


def test_the_boards_live_part_names_the_runs_mode_now(board, sai, monkeypatch):  # noqa: F811
    answer(sai, ["devices", "list", RUN, "--json"], [], host="local")
    monkeypatch.setattr(sai, "run_for", lambda path: RUN)
    monkeypatch.setattr(sai, "runs", lambda: {RUN: {"mode": {"name": "high", "started": "medium",
                                                             "restart": ["limits: memory 4g"]}}}, raising=False)
    assert board.host_choice.choose("local")
    board.add_node("workspace", path="/srv/work/project")
    inspect(board)
    texts = [label.text() for label in board.findChildren(QtWidgets.QLabel)]
    assert any(f"{RUN} runs this project now. Security mode: high (was medium at the start)" in text
               for text in texts), [text for text in texts if "runs this project" in text]


def test_a_run_whose_mode_never_changed_says_the_mode(board, sai, monkeypatch):  # noqa: F811
    answer(sai, ["devices", "list", RUN, "--json"], [], host="local")
    monkeypatch.setattr(sai, "run_for", lambda path: RUN)
    monkeypatch.setattr(sai, "runs", lambda: {RUN: {"mode": {"name": "medium"}}}, raising=False)
    assert board.host_choice.choose("local")
    board.add_node("workspace", path="/srv/work/project")
    inspect(board)
    texts = [label.text() for label in board.findChildren(QtWidgets.QLabel)]
    assert any(text.endswith(f"{RUN} runs this project now. Security mode: medium") for text in texts)


def test_run_json_as_a_list_entrys_mode_fields():
    assert backend.mode_entry({"mode": {"name": "medium"}}) == {"mode": "medium", "mode_started": "medium",
                                                                "mode_pending": []}
    assert backend.mode_entry({"mode": {"name": "high", "started": "low", "restart": ["limits"]}}) == {
        "mode": "high", "mode_started": "low", "mode_pending": ["limits"]}
    assert backend.mode_entry(None)["mode"] is None
