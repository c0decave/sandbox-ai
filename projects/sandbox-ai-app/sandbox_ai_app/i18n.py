"""The app's texts: tr("English text", **values) gives the text in the chosen language, with {placeholders} filled
in. No Qt.

English and German are kept in texts/ (en_de_01.py ..., merged into TEXTS here; every entry has both). Polish and
Finnish (ADDED) are kept in files of their own (lang/pl.py, lang/fi.py: {English key: text}, each the merge of
lang/pl_app_01.py ...), read only when that language is chosen; a text they do not have yet is shown in English. The
Help, the (?) texts, the tours and the options' labels have their own files there too (lang/pl_help.py, ...: say()
reads them). docs/design/i18n-languages.md says how a language is filled in.

The language comes from the app's settings ("system", "en", "de", "pl" or "fi"); "system" means
$SANDBOX_AI_APP_LANGUAGE, else the locale ($LC_ALL, $LC_MESSAGES, $LANG, $LANGUAGE): German for de_*, Polish for
pl_*, Finnish for fi_*, English otherwise. A key without an entry is shown as it is (in English); tests make sure
there is none.

A text that counts may be given in an added language as its plural forms: {"one": ..., "few": ..., "many": ...,
"other": ...} (the CLDR categories of plural_category(); "n" names the placeholder that counts, default "count").
"""
from __future__ import annotations

import importlib
import os
import re

from .texts import PARTS, load
from .too_old_texts import TEXTS as TOO_OLD_TEXTS, note as note_too_old

LANGUAGES = ("en", "de", "pl", "fi")  # every language the app can be shown in
BUILT_IN = ("en", "de")  # the languages of TEXTS below: every entry has both
ADDED = ("pl", "fi")  # each in files of its own (lang/), read when it is chosen
NAMES = {"en": "English", "de": "Deutsch", "pl": "Polski", "fi": "Suomi"}  # each in its own language
AREAS = ("app", "help", "tips", "tours", "labels")  # the files of an added language: lang/pl.py, lang/pl_help.py, ...
PLURAL_CATEGORIES = {"en": ("one", "other"), "de": ("one", "other"), "fi": ("one", "other"),
                     "pl": ("one", "few", "many", "other")}
_language = "en"
_added = None  # the app's texts of an added language while it is chosen ({English key: text}), else None
_loaded = {}  # {(language, area): {English key: text}} read so far


CONTEXT = re.compile(r"^[a-z]+\|")  # "tab|Open": a word with its context (tr shows it without)


def N_(text):  # noqa: N802 - the usual name for "translated later"
    """Marks TEXT as translatable where it is defined (tables of titles); tr() translates it when shown."""
    return text


def _locale_language(value):
    code = value.split(":")[0].lower()[:2]
    return code if code in LANGUAGES else "en"


def system_language(environ=None):
    environ = os.environ if environ is None else environ
    if environ.get("SANDBOX_AI_APP_LANGUAGE") in LANGUAGES:
        return environ["SANDBOX_AI_APP_LANGUAGE"]
    for name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        value = environ.get(name)
        if value:
            return _locale_language(value)
    return "en"


def set_language(code):
    """Use CODE ("en", "de", "pl", "fi" or "system") from now on; returns the language chosen. An added language's
    file of the app's texts is read here (once), not when this module is imported."""
    global _language, _added
    _language = code if code in LANGUAGES else system_language()
    _added = table(_language) if _language in ADDED else None
    return _language


def language():
    return _language


def file_name(language, area="app"):
    """The module of LANGUAGE's texts of AREA in lang/: "pl" for the app's, "pl_help" for the Help's."""
    return language if area == "app" else f"{language}_{area}"


def table(language, area="app"):
    """{English key: text} of an added LANGUAGE and AREA (lang/pl.py, lang/pl_help.py ...), read once; {} for a
    language or area that has no file (yet)."""
    key = (language, area)
    if key not in _loaded:
        found = {}
        if language in ADDED and area in AREAS:
            try:
                found = dict(importlib.import_module(f"{__package__}.lang.{file_name(language, area)}").TEXTS)
            except ImportError:
                found = {}
        _loaded[key] = found
    return _loaded[key]


def spoken(language):
    """Whether the app may have said something in LANGUAGE in this run: English and German (every entry has both),
    an added language once its texts were read (table)."""
    return language not in ADDED or (language, "app") in _loaded


def plural_category(language, count):
    """The CLDR plural category of COUNT in LANGUAGE: "one" or "other" (English, German, Finnish), "one", "few",
    "many" or "other" (Polish: 1 plik, 2-4 pliki, 5 plików, 22 pliki, 12 plików; "other" for fractions). COUNT may
    be a number or a number as text ("1,234" / "1.234" / "1 234")."""
    if isinstance(count, str):
        digits = re.sub(r"[\s,.'\u00a0\u202f]", "", count)
        if not digits.isdigit():
            return "other"
        count = int(digits)
    if isinstance(count, bool) or not isinstance(count, (int, float)):
        return "other"
    if isinstance(count, float) and not count.is_integer():
        return "other"
    n = abs(int(count))
    if language == "pl":
        if n == 1:
            return "one"
        if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
            return "few"
        return "many"
    return "one" if n == 1 else "other"


def plural_form(forms, values, language=None):
    """The form of FORMS ({"one": ..., "few": ..., "other": ...}, "n": the placeholder that counts) for the count
    in VALUES; "other" when that is missing."""
    count = values.get(forms.get("n") or "count")
    return forms.get(plural_category(language or _language, count)) or forms.get("other") or ""


def _finish(text, values, language):
    if isinstance(text, dict):
        text = plural_form(text, values, language)
    text = CONTEXT.sub("", text, count=1)
    return text.format(**values) if values else text


def tr(key, **values):
    """KEY in the language chosen. "tab|Open" is "Open" with a context, for a word that needs another German word
    there (Offen, not Öffnen); English shows it without the "tab|" (as the web interface's i18n.js does). In an
    added language a text it does not have yet is the English one."""
    entry = TEXTS.get(key)
    if _added is None:
        text = entry.get(_language) or entry["en"] if entry else key
    else:
        text = _added.get(key) or (entry["en"] if entry else key)
    text = _finish(text, values, _language)
    if key in TOO_OLD_TEXTS:  # (a sandbox-ai too old for it: noted, so whatever shows the text offers its update)
        note_too_old(key, values, text)
    return text


def text_in(language, key, **values):
    """tr() in LANGUAGE (None: the app's) - the Help shown in another language than the app's."""
    language = language or _language
    if language == _language:
        return tr(key, **values)
    entry = TEXTS.get(key)
    if language in ADDED:
        text = table(language).get(key) or (entry["en"] if entry else key)
    else:
        text = (entry.get(language) or entry["en"]) if entry else key
    return _finish(text, values, language)


def texts_of(language):
    """{English text: text} of LANGUAGE's Help, (?) texts, tours and options' labels together, read once."""
    key = (language, "texts")
    if key not in _loaded:
        merged = {}
        for area in AREAS[1:]:
            merged.update(table(language, area))
        _loaded[key] = merged
    return _loaded[key]


def lines_in(language, english):
    """ENGLISH (a text of the Help, a (?), a tour) in an added LANGUAGE: its own translation, else that of each of
    its lines (the Help's paragraphs and bullets: i18n_catalog.units()), else the English."""
    found = texts_of(language).get(english) or table(language).get(english)
    if isinstance(found, str) and found:
        return found
    if "\n" in english:
        return "\n".join(lines_in(language, line) if line.strip() else line for line in english.split("\n"))
    return english


def say(text, language=None):
    """TEXT (a pair of English and German: tours.Text, or a tuple) in LANGUAGE (None: the app's); in an added
    language its translation, else the English."""
    en, de = (text.en, text.de) if hasattr(text, "en") else (text[0], text[1])
    language = language or _language
    if language == "de":
        return de or en
    if language in ADDED:
        return lines_in(language, en)
    return en


TEXTS = load(f"{__package__}.texts", PARTS)  # the data modules of texts/: English and German of every entry
