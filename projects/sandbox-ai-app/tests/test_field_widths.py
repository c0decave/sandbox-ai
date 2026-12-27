"""Fields of a fixed width show their whole placeholder in every language (class review R5-12): the version field of
the System page ("X.Y.Z (empty: the newest)", 150 px) cut it in German, Polish and Finnish; the Activity page's
"since (10m, 2h, 3d, 14:30)" was borderline. Offscreen, each language at the default font."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import activity_page, i18n, ui  # noqa: E402

from test_host_pages import env, sai  # noqa: E402,F401 - this machine and a host, nothing run


def fits(field):
    return field.width() >= field.fontMetrics().horizontalAdvance(field.placeholderText())


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_a_placeholder_is_never_cut(qapp, sai, language):  # noqa: F811
    i18n.set_language(language)
    try:
        system = ui.SystemPage(sai, lambda argv, title: None)
        activity = activity_page.ActivityPage(sai)
        for page in (system, activity):
            page.resize(1400, 900)
            page.show()
        qapp.processEvents()
        for field in (system.update_version, activity.since):
            assert field.placeholderText()
            assert fits(field), (language, field.placeholderText(), field.width(),
                                 field.fontMetrics().horizontalAdvance(field.placeholderText()))
        activity.stop()
        for page in (system, activity):
            page.close()
            page.deleteLater()
    finally:
        i18n.set_language("en")
