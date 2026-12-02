"""The Board's Toolchains part and its first setup explain themselves (todos.txt 2026-11-24, "board:"): "wieso steht da
zweimal nebeneinander toolchains ohne ihre registries? die erklärung auch im wizard wozu das ueberhaupt ist, ist
komplett unklar bitte ueberarbeiten ... Immer KURZ und PRÄGNANT erklären."

- A yes/no question of the first setup names its choice once: its check box, not a heading with the same words above
  it (as the properties' row does since 2026-11-24).
- The wizard says in short sentences what a toolchain brings (the compiler) and what its registry is (where its
  packages come from - crates.io, Maven Central ...), and what happens with the box ticked and not ticked.
"""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QCheckBox, QLabel  # noqa: E402

from sandbox_ai_app import backend, guide, guide_view, i18n, labels  # noqa: E402
from sandbox_ai_app import board as B  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def language():
    yield i18n.set_language
    i18n.set_language("en")


def page_texts(widget):
    page = widget.parentWidget()
    return [label.text() for label in page.findChildren(QLabel) if not label.isHidden()]


@pytest.mark.parametrize("code", ["en", "de"])
def test_a_yes_no_question_names_its_choice_once(qapp, language, code):
    language(code)
    for kind in B.KINDS:
        node = B.Node("n1", kind, {"agent": "claude"} if kind == "agent" else {})
        dialog = guide_view.NodeGuide(node, [])
        try:
            for question, widget in dialog.inputs.values():
                if isinstance(widget, QCheckBox):
                    assert widget.text() not in page_texts(widget), (kind, widget.text())
                    assert i18n.tr(question.help) in page_texts(widget), "its explanation stays on the page"
        finally:
            dialog.deleteLater()


def sentences(text):
    return [part for part in text.replace(" - ", ". ").split(". ") if part.strip()]


@pytest.mark.parametrize("code", ["en", "de"])
def test_the_toolchains_setup_says_what_a_toolchain_and_its_registry_are(qapp, language, code):
    language(code)
    intro = i18n.tr(B.KINDS["toolchains"].help)
    asked = {question.key: question for question in guide.questions("toolchains")}
    offline = asked["--toolchain-offline"]
    box, why = i18n.tr(offline.label), i18n.tr(offline.help)
    compiler = {"en": "compiler", "de": "Compiler"}[code]
    assert compiler in intro and "crates.io" in intro, intro
    assert len(intro) <= 280, (len(intro), intro)
    # what the registry is, with examples, and what happens ticked and not ticked
    assert "crates.io" in why and "Maven Central" in why, why
    ticked, unticked = {"en": ("Ticked", "Unticked"), "de": ("Angehakt", "Nicht angehakt")}[code]
    assert ticked in why and unticked in why, why
    assert len(why) <= 240 and len(sentences(why)) <= 4, (len(why), why)
    # the check box says what it does without the page around it ("their" of what?)
    assert box == {"en": "Keep the package registries closed",
                   "de": "Paket-Registrys geschlossen halten"}[code]
    assert labels.label("--toolchain-offline") == box, "the properties' row says the same"
    which = i18n.tr(asked["--toolchain"].help)
    assert len(which) <= 220, (len(which), which)
