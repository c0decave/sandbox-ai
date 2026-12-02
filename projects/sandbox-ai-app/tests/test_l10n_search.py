"""Sorting and search in the language shown (Polish, Finnish beside English and German): a table's text column sorted
by the human follows the language's alphabet (Polish ł after l, not after z; Finnish å ä ö after z), and the searches
of the app - the Help's, the tours', the presets' - find a text typed without the language's letters ("zrodlo" finds
"źródło", "kaynnista" "käynnistä") and in any case. Byte order stays where names are identifiers (a sandbox's, a
secret's: chosen by sandbox-ai's own rules, sorted as sandbox-ai lists them)."""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import i18n, widgets  # noqa: E402

POLISH = ["zebra", "łoś", "lis", "ćma", "cel", "ąb", "ab", "Żuk", "źdźbło", "osa", "ósemka", "śnieg", "sowa"]
POLISH_ORDER = ["ab", "ąb", "cel", "ćma", "lis", "łoś", "osa", "ósemka", "sowa", "śnieg", "zebra", "źdźbło", "Żuk"]
FINNISH = ["öljy", "äiti", "aamu", "åland", "zeta", "omena", "Ärrä"]
FINNISH_ORDER = ["aamu", "omena", "zeta", "åland", "äiti", "Ärrä", "öljy"]


@pytest.fixture
def language():
    def use(code):
        i18n.set_language(code)
    yield use
    i18n.set_language("en")


def sorted_by_header(table):
    table.sortByColumn(0, QtCore.Qt.SortOrder.AscendingOrder)
    return [table.model().index(row, 0).data() for row in range(table.model().rowCount())]


@pytest.mark.parametrize("many", [False, True])
@pytest.mark.parametrize("code, names, order", [("pl", POLISH, POLISH_ORDER), ("fi", FINNISH, FINNISH_ORDER)])
def test_a_tables_text_column_sorts_by_the_languages_alphabet(qapp, language, many, code, names, order):
    language(code)
    table = widgets.table(["Name"], many=many)
    widgets.fill(table, [[name] for name in names])
    assert sorted_by_header(table) == order
    table.deleteLater()


def test_a_number_column_still_sorts_by_number(qapp, language):
    language("pl")
    table = widgets.table(["Name", "Size"], numeric=[1])
    widgets.fill(table, [["a", 1000], ["b", 20], ["c", 3]])
    table.sortByColumn(1, QtCore.Qt.SortOrder.AscendingOrder)
    assert [table.item(row, 0).text() for row in range(3)] == ["c", "b", "a"]
    assert table.item(2, 1).text() == "1\u00a0000"  # (l10n.number: a no-break space)


def test_the_help_search_finds_a_polish_title_typed_without_its_letters(qapp, language):
    """Polish shown: the Help's index finds a section by its Polish title (it looked in English and German only, and
    in the first view's texts), typed without ą ś ł ("sygnalizacja swietlna") and in capitals."""
    from sandbox_ai_app import help_view
    language("pl")
    page = help_view.HelpPage()
    try:
        page.filter("SYGNALIZACJA swietlna")
        shown = [page.index.item(row).data(QtCore.Qt.ItemDataRole.UserRole) for row in range(page.index.count())
                 if not page.index.item(row).isHidden() and page.index.item(row).data(QtCore.Qt.ItemDataRole.UserRole)]
        assert "llm-traffic-light" in shown, shown
        page.filter("sygnalizacja świetlna")
        assert not page.items["llm-traffic-light"].isHidden()
        page.filter("Połączenia")
        assert not page.items["page-connections"].isHidden()
    finally:
        page.deleteLater()


def test_the_tour_search_takes_a_word_typed_with_or_without_its_marks():
    from sandbox_ai_app import tour_search
    assert {"kaynnista", "kaeynnistae"} <= set(tour_search.words("Käynnistä"))
    assert "zrodlo" in tour_search.words("Źródło") and "lodz" in tour_search.words("ŁÓDŹ")
    assert "koeder" in tour_search.words("Köder")  # (German spelt out, as before)


def test_the_presets_search_folds_case_and_marks(language):
    """The preset gallery's search: a preset's Polish title typed in capitals without its letters finds it."""
    from sandbox_ai_app import l10n, presets
    language("pl")
    found = [preset for preset in presets.PRESETS if any(c in preset.text(preset.title) for c in "ąćęłńóśźż")]
    assert found, "presets with a Polish title"
    for preset in found[:8]:
        typed = l10n.fold(preset.text(preset.title)).upper()
        assert presets.matches(preset, typed), (preset.id, typed)
