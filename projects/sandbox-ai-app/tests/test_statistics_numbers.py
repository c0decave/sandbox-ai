"""Statistics (user 2026-12-11): the counts - tokens above all - are shown with the thousands separated, so their size
is seen at a glance (12.345.678 in German, 12,345,678 in English); they still sort as numbers."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from sandbox_ai_app import i18n  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the fixtures

DATA = {"requests": 1234567, "processes": 4321, "pushes": {"ok": 1500, "refused": 2},
        "model_calls": {"glm-5.3": 23456}, "tokens": {"input": 12345678, "output": 987654, "cache read": 999},
        "hosts": [["api.example.org", 54321]], "programs": [["git", 1200]], "credentials": [["Authorization api.example.org", 3456]],
        "refused": [["x.example.org:443", 7890]], "tool_calls": {}, "spend": {}}


def column(view, col):
    model = view.model()
    return [model.index(row, col).data() for row in range(model.rowCount())]


@pytest.mark.parametrize("language, mark", [("en", ","), ("de", ".")])
def test_the_statistics_counts_are_grouped_by_thousands(window, language, mark):
    old = i18n.language()
    i18n.set_language(language)
    try:
        page = window.statistics
        page.show_data(DATA)
        tokens = column(page.tables["tokens"], 1)
        assert f"12{mark}345{mark}678" in tokens and f"987{mark}654" in tokens and "999" in tokens, tokens
        assert column(page.tables["models"], 1) == [f"23{mark}456"]
        assert column(page.tables["hosts"], 1) == [f"54{mark}321"]
        assert column(page.tables["programs"], 1) == [f"1{mark}200"]
        assert column(page.tables["refused"], 1) == [f"7{mark}890"]
        assert f"3{mark}456" in column(page.tables["credentials"], 2)
        assert f"1{mark}234{mark}567" in page.summary.text() and f"4{mark}321" in page.summary.text()
        # (still sorted as numbers: 999 below 987,654 below 12,345,678)
        view = page.tables["tokens"]
        view.sortByColumn(1, Qt.SortOrder.AscendingOrder)
        assert column(view, 1)[0] == "999"
    finally:
        i18n.set_language(old)
