"""What there is to translate, area by area, and the checks every language file must pass. No Qt.

The app's texts are kept in English and German (i18n.TEXTS, the Help's and the tours' Text pairs, the options'
labels); an added language (i18n.ADDED: Polish, Finnish) has one file per area in lang/ ({English key: text}):

  app     lang/pl.py         the keys of i18n.TEXTS ("context|" included, as tr() is given them)
  help    lang/pl_help.py    the Help's sections (help_content.py, help_pages.py): titles, first views, steps, and
                             each paragraph of a section's details on its own (split at blank lines)
  tips    lang/pl_tips.py    the (?) texts and the columns' and settings' explanations (help_texts.py)
  tours   lang/pl_tours.py   the area tours and the task tours (tours.py)
  labels  lang/pl_labels.py  the options' labels (labels.py)

A text of an area that is a key of i18n.TEXTS (a (?) built from it, a guided tour's step) is translated once, in
lang/pl.py; a text without words (a command, a placeholder alone: worded()) is not listed: it is shown as it is.
scripts/i18n_coverage.py reports what is translated and writes what is missing in chunks for the translators
(docs/design/i18n-languages.md); tests/test_i18n_languages.py runs problems() for every language.
"""
from __future__ import annotations

import dataclasses
import hashlib
import importlib
import re

from . import i18n

# The modules whose Text pairs make each area (their module-level tables, walked).
AREA_MODULES = {"help": ("help_content", "help_pages"), "tips": ("help_texts",), "tours": ("tours",)}
CHUNK_SIZE = 400  # about this many entries per chunk file
# The number of chunks of each area: fixed, so an entry stays in its chunk while texts are added and translated
# (an entry's chunk is a hash of its key). About total / CHUNK_SIZE when they were set (2026-11-26).
CHUNKS = {"app": 20, "help": 4, "tips": 1, "tours": 1, "labels": 1, "web": 7}
PLACEHOLDER = re.compile(r"\{(\w*)[^{}]*\}")
TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]*)?>")
COUNTED = re.compile(r"\{(\w+)\}[^{}]{0,30}?\w\((?:e?s)\)")  # "{count} item(s)", "{files} file(s)"
# Placeholders that are numbers by their name ("{count} requests", "{seconds} seconds"): a hint to the translator
COUNT_NAMES = {"count", "n", "number", "total", "days", "hours", "minutes", "seconds", "files", "folders", "runs",
               "items", "commits", "errors", "warnings", "bytes", "tokens", "calls", "lines", "entries", "processes"}
PLURAL_KEYS = {"n", "zero", "one", "two", "few", "many", "other"}


def placeholders(text):
    return sorted(PLACEHOLDER.findall(text))


def shown(key):
    """KEY as English shows it: without its "context|"."""
    return i18n.CONTEXT.sub("", key, count=1)


def _texts(value, seen):
    """Every tours.Text reachable from VALUE (dataclasses, tuples, lists, dicts)."""
    if id(value) in seen:
        return
    seen.add(id(value))
    if hasattr(value, "en") and hasattr(value, "de") and isinstance(getattr(value, "en"), str):
        yield value
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        for field in dataclasses.fields(value):
            yield from _texts(getattr(value, field.name), seen)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _texts(item, seen)
    elif isinstance(value, (tuple, list)):
        for item in value:
            yield from _texts(item, seen)


def units(english, german):
    """The (English, German) units a pair is translated in: a text of several lines (the Help's paragraphs and
    bullets) each line on its own (i18n.say() looks them up so); German "" when it has another number of lines."""
    if "\n" in english:
        lines, german_lines = english.split("\n"), german.split("\n")
        if len(lines) != len(german_lines):
            german_lines = [""] * len(lines)
        return [pair for pair in zip(lines, german_lines) if pair[0].strip()]
    return [(english, german)]


# (a path, an address, a file or host name: a "/" or "@" in the word, or a dot INSIDE it - a word that only ends in
# a full stop is a word: "Saved.", "Undone." were left out as paths until 2026-11-26)
NOTHING_TO_SAY = re.compile(r"\{[^{}]*\}|`[^`]*`|--?[\w-]+|\S*[/@]\S*|\S*\w\.\w\S*")


def worded(english):
    """Whether ENGLISH has words to translate: not a command ("$ sandbox-ai ..."), not only placeholders, `code`,
    options, paths and numbers. A text whose German is its English ("Teams", "Host") is listed all the same: another
    language may need its own word."""
    text = shown(english)
    return not text.startswith("$ ") and re.search(r"[^\W\d_]{2,}", NOTHING_TO_SAY.sub(" ", text)) is not None


def _add(found, english, german):
    for en, de in units(english, german):
        if worded(en) and en not in i18n.TEXTS and en not in found:
            found[en] = de


def entries(area):
    """{English key: German} of AREA, in the order of its source (the German shows the translator how it reads)."""
    if area == "app":
        return {key: entry["de"] for key, entry in i18n.TEXTS.items() if worded(entry["en"])}
    found = {}
    if area == "labels":
        from . import labels  # noqa: PLC0415 - read when asked
        for en, de in labels.OPTION_LABELS.values():
            _add(found, en, de)
        return found
    for name in AREA_MODULES[area]:
        module = importlib.import_module(f"{__package__}.{name}")
        seen = set()
        for attribute, value in vars(module).items():
            if attribute.startswith("__") or isinstance(value, type) or callable(value) and not isinstance(value, dict):
                continue
            for text in _texts(value, seen):
                _add(found, text.en, text.de or "")
    return found


def chunk_of(area, key):
    """The chunk (1 ...) of KEY in AREA: a hash of the key, so it never moves."""
    digest = hashlib.sha256(f"{area}\0{key}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % CHUNKS[area] + 1


def marker(area, chunk):
    """The comment line in a language's file under which a chunk's entries are written (one translator per chunk:
    their changes never meet in a merge)."""
    return f"# == {area}-{chunk:02d} =="


def counted(english):
    """The placeholders that count in ENGLISH ("{count} item(s)", "{count} requests": ["count"]): a text whose
    words follow a number may need its plural forms in another language (i18n.plural_form). Only words on the same
    line count: a placeholder on a line of its own ("in:\n{folders}\n") is a list, whatever its name."""
    named = {name for name in COUNT_NAMES if re.search(r"\{" + name + r"\}[ \u00a0]+[^\W\d_]", english)}
    return sorted(set(COUNTED.findall(english)) | named)


def check(language, area, translations, english):
    """The problems of TRANSLATIONS ({key: text}) of LANGUAGE in AREA against ENGLISH ({key: English}): a key that
    is not English's (an orphan: its English changed or went), placeholders other than English's, an empty text,
    HTML where English has none, a "context|" left in, `code` that is not English's, plural forms that are not
    the language's."""
    problems = []
    categories = set(i18n.PLURAL_CATEGORIES.get(language, ("one", "other")))
    for key, text in translations.items():
        if key not in english:
            problems.append(f"{language} {area}: not an English text (orphan): {key[:90]!r}")
            continue
        source = shown(english[key])
        forms = text if isinstance(text, dict) else {"other": text}
        if isinstance(text, dict):
            if area not in ("app", "web"):
                problems.append(f"{language} {area}: plural forms only in the app's and the web's texts: {key[:90]!r}")
            wrong = set(text) - PLURAL_KEYS
            missing = (categories | {"other"}) - set(text)
            if wrong or missing:
                problems.append(f"{language} {area}: plural forms {sorted(wrong)} not known, {sorted(missing)} "
                                f"missing: {key[:90]!r}")
            if text.get("n", "count") not in placeholders(source):
                problems.append(f"{language} {area}: the count {text.get('n', 'count')!r} is not a placeholder of "
                                f"{key[:90]!r}")
            forms = {k: v for k, v in text.items() if k != "n"}
        for form in forms.values():
            if not isinstance(form, str) or not form.strip():
                problems.append(f"{language} {area}: empty: {key[:90]!r}")
                continue
            if placeholders(form) != placeholders(source):
                problems.append(f"{language} {area}: placeholders {placeholders(form)} where English has "
                                f"{placeholders(source)}: {key[:90]!r}")
            if TAG.search(form) and not TAG.search(source):
                problems.append(f"{language} {area}: HTML where English has none: {key[:90]!r}")
            if i18n.CONTEXT.match(form):
                problems.append(f"{language} {area}: a \"context|\" left in: {key[:90]!r}")
            if area != "web" and sorted(re.findall(r"`[^`]*`", form)) != sorted(re.findall(r"`[^`]*`", source)):
                problems.append(f"{language} {area}: `code` other than English's: {key[:90]!r}")
    return problems


def problems(language):
    """Every problem of LANGUAGE's files (all areas of the app)."""
    found = []
    for area in i18n.AREAS:
        english = {key: entry["en"] for key, entry in i18n.TEXTS.items()} if area == "app" else \
            {key: key for key in entries(area)}
        found += check(language, area, i18n.table(language, area), english)
    return found
