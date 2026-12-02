"""What a language needs besides its words: numbers, sizes, dates and times as each language of the app writes them,
and text folded for a search. Every number, size and date the app shows goes through here (widgets.number,
widgets.local_time and files.size_text are these), never through a format of its own (f"{n:,}", "%.1f",
strftime("%Y-%m-%d")): tests/test_l10n_formats.py finds a place that formats by hand.

  English   12,345   1.5   1.5 KiB   2026-11-26 10:00   11-26 10:00
  German    12.345   1,5   1,5 KiB   26.11.2026 10:00   26.11. 10:00
  Polish    12 345   1,5   1,5 KiB   26.11.2026 10:00   26.11. 10:00   (a no-break space between the thousands)
  Finnish   12 345   1,5   1,5 KiB   26.11.2026 10:00   26.11. 10:00

English keeps the app's ISO dates (as before: the logs and sandbox-ai's own output write them so). Times are 24 h
in every language. Without Qt: the command line's helpers (backend, files) use it too.
"""
from __future__ import annotations

import time
import unicodedata

from . import i18n

# (the decimal mark, the thousands separator) of each language
MARKS = {"en": (".", ","), "de": (",", "."), "pl": (",", "\u00a0"), "fi": (",", "\u00a0")}
# (a date, a day of this year, the time) of each language: strftime's patterns
DATES = {"en": ("%Y-%m-%d", "%m-%d", "%H:%M"), "de": ("%d.%m.%Y", "%d.%m.", "%H:%M"),
         "pl": ("%d.%m.%Y", "%d.%m.", "%H:%M"), "fi": ("%d.%m.%Y", "%d.%m.", "%H:%M")}
UNITS = {True: ("B", "KiB", "MiB", "GiB", "TiB"), False: ("B", "KB", "MB", "GB", "TB")}


def marks(language=None):
    return MARKS.get(language or i18n.language(), MARKS["en"])


def _marked(text, language=None):
    """TEXT written by Python ("12,345.5") with LANGUAGE's marks."""
    point, group = marks(language)
    return text.replace(",", "\0").replace(".", point).replace("\0", group)


def number(value, language=None):
    """12,345 or 12.345 (German) or 12 345 (Polish, Finnish): thousands separated; a fraction with one decimal."""
    if isinstance(value, float) and not value.is_integer():
        return _marked(f"{value:,.1f}", language)
    return _marked(f"{int(value):,}", language)


def decimal(value, places=1, trim=False, language=None):
    """VALUE with PLACES decimals and the language's decimal mark ("1.5" / "1,5"), its thousands not separated (a
    measure beside a unit: "1234.5 MB"). TRIM: without needless zeros ("1.50" -> "1.5", "2.0" -> "2")."""
    try:
        text = f"{float(value):.{max(0, int(places))}f}"
    except (TypeError, ValueError, OverflowError):
        return str(value)
    if trim and "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("-0", "nan", "inf", "-inf"):
        text = {"-0": "0"}.get(text, text)
    return text.replace(".", marks(language)[0])


def general(value, language=None):
    """VALUE as short as it is ("{:g}": 2, 0.5, 1.25) with the language's decimal mark - a limit, a speed, a factor."""
    try:
        return f"{float(value):g}".replace(".", marks(language)[0])
    except (TypeError, ValueError, OverflowError):
        return str(value)


def size(value, binary=True, places=1, language=None):
    """VALUE in bytes: "1.5 KiB", "1 GiB" (binary, without a needless .0), or with BINARY False "1.5 MB" (powers of
    1000); the language's decimal mark ("1,5 KiB")."""
    try:
        amount = float(value or 0)
    except (TypeError, ValueError, OverflowError):
        return str(value)
    step, units = (1024 if binary else 1000), UNITS[bool(binary)]
    for unit in units:
        if abs(amount) < step or unit == units[-1]:
            if unit == "B":
                return f"{int(amount)} B"
            return f"{decimal(amount, places, trim=binary, language=language)} {unit}"
        amount /= step
    return str(value)


def _local(moment):
    try:
        return time.localtime(float(moment))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _format(pattern, moment):
    local = _local(moment)
    if local is None:
        return ""
    try:
        return time.strftime(pattern, local)
    except (ValueError, OverflowError):
        return ""


def clock(moment, seconds=False, language=None):
    """The time of MOMENT (seconds since 1970), local: "10:00" or "10:00:05"."""
    return _format(DATES.get(language or i18n.language(), DATES["en"])[2] + (":%S" if seconds else ""), moment)


def date(moment, language=None):
    """The date of MOMENT, local: "2026-11-26" (English), "26.11.2026" (German, Polish, Finnish)."""
    return _format(DATES.get(language or i18n.language(), DATES["en"])[0], moment)


def date_time(moment, seconds=False, language=None):
    """The date and time of MOMENT, local: "2026-11-26 10:00", "26.11.2026 10:00"."""
    day, clock_pattern = (DATES.get(language or i18n.language(), DATES["en"])[i] for i in (0, 2))
    return _format(f"{day} {clock_pattern}" + (":%S" if seconds else ""), moment)


def day_time(moment, seconds=False, language=None):
    """The day (without its year) and time of MOMENT, local: "11-26 10:00", "26.11. 10:00"."""
    day, clock_pattern = (DATES.get(language or i18n.language(), DATES["en"])[i] for i in (1, 2))
    return _format(f"{day} {clock_pattern}" + (":%S" if seconds else ""), moment)


# Letters NFKD does not take apart: their base letter for a search
BASE = str.maketrans({"ł": "l", "đ": "d", "ø": "o", "ħ": "h", "ı": "i", "ŀ": "l", "æ": "ae", "œ": "oe", "þ": "th"})


def fold(text):
    """TEXT as a search compares it: lower case in every language (casefold: "STRASSE" and "straße", "ĄĆĘ" and "ąćę"),
    the accents and marks of its letters dropped ("źródło" -> "zrodlo", "käynnistä" -> "kaynnista", "Köder" ->
    "koder", "Łódź" -> "lodz"). A search folds both what is typed and what it searches, so typing without the
    letters of a language finds the texts with them, and typing them finds them too."""
    text = unicodedata.normalize("NFKD", str(text).casefold()).translate(BASE)
    return "".join(c for c in text if not unicodedata.combining(c))
