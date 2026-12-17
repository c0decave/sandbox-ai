#!/usr/bin/env python3
"""How far each added language (Polish, Finnish) is translated, area by area, and what is still missing - written in
chunks for the translators (docs/design/i18n-languages.md).

  python3 scripts/i18n_coverage.py                 report, check, and write the missing entries into
                                                   scripts/i18n_chunks/LANGUAGE/AREA-NN.json
  python3 scripts/i18n_coverage.py --check         report and check only (exit 1 on a problem)
  python3 scripts/i18n_coverage.py --language pl   only Polish

The areas: the app's texts (lang/pl.py, in parts: lang/pl_app_01.py ...), its Help (lang/pl_help.py), its (?) texts (lang/pl_tips.py), its tours
(lang/pl_tours.py), the options' labels (lang/pl_labels.py) - all in projects/sandbox-ai-app/sandbox_ai_app/lang/ -
and the web interface's texts (sandbox/web/lang/pl.js). A problem is a translation whose key is not an English text
(an orphan), whose {placeholders} or `code` are not its English text's, that is empty, has HTML where the English
has none, or plural forms the language does not have (sandbox_ai_app/i18n_catalog.py check()). Missing entries are
not a problem: they are shown in English until they are translated.

An entry's chunk never changes (a hash of its key, i18n_catalog.chunk_of): a chunk file lists what is missing in
it now, a chunk translated whole has no file. The (?) texts need PySide6 (the app's tips are built from the board's
parts): without it that area is left out of the report, said so. Standard library otherwise.
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "projects" / "sandbox-ai-app"
WEB = ROOT / "sandbox" / "web"
CHUNK_DIR = ROOT / "scripts" / "i18n_chunks"


def app_modules():
    """The app's i18n and i18n_catalog, imported without the rest of the app (no Qt)."""
    sys.path.insert(0, str(APP))
    sys.dont_write_bytecode = True  # nothing written into the app's tree
    try:
        from sandbox_ai_app import i18n, i18n_catalog  # noqa: PLC0415 - the app is not on the path otherwise
    finally:
        sys.path.remove(str(APP))
    return i18n, i18n_catalog


def js_table(text, opening):
    """The object literal after OPENING in TEXT (i18n.js's TEXTS, a lang/*.js file), read as JSON: comment lines of
    their own and a trailing comma are allowed."""
    body = text.split(opening, 1)[1]
    body = body.rsplit("\n}", 1)[0]
    body = "\n".join(line for line in body.splitlines() if not line.strip().startswith("//"))
    body = re.sub(r",\s*$", "", body.strip())
    return json.loads("{" + body + "}")


def web_texts():
    """{key: German} of the web interface (sandbox/web/i18n.js)."""
    return {key: entry.get("de", "") for key, entry in
            js_table((WEB / "i18n.js").read_text(encoding="utf-8"), "const TEXTS = {").items()}


def shown_path(path):
    """PATH relative to the checkout where it lies in it."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def web_file(language):
    return WEB / "lang" / f"{language}.js"


def web_table(language):
    """{English key: text} of LANGUAGE's web file, {} when there is none."""
    path = web_file(language)
    if not path.exists():
        return {}
    return js_table(path.read_text(encoding="utf-8"), f'addLanguage("{language}", {{')


def area_file(i18n, language, area):
    if area == "web":
        return web_file(language)
    return APP / "sandbox_ai_app" / "lang" / f"{i18n.file_name(language, area)}.py"


def chunk_file(i18n, catalog, language, area, chunk):
    """The file a chunk's marker is in: the app's texts are in lang/pl_app_01.py ... (parts of lang/pl.py), the
    others in their one file."""
    if area == "app":
        marker = catalog.marker(area, chunk)
        for path in sorted((APP / "sandbox_ai_app" / "lang").glob(f"{language}_app_[0-9][0-9].py")):
            if any(line.strip() == marker for line in path.read_text(encoding="utf-8").splitlines()):
                return path
    return area_file(i18n, language, area)


def areas(i18n, catalog):
    """{area: ({key: English}, {key: German to translate from}, None or why it is left out)}."""
    found = {}
    for area in i18n.AREAS:
        try:
            german = catalog.entries(area)
        except ImportError as error:
            found[area] = ({}, {}, f"needs {error.name or error} (run it with the app's Python)")
            continue
        english = {key: entry["en"] for key, entry in i18n.TEXTS.items()} if area == "app" else \
            {key: key for key in german}
        found[area] = (english, german, None)
    web = web_texts()
    shown = {key: catalog.shown(key) for key in web}
    found["web"] = (shown, {key: de for key, de in web.items() if catalog.worded(shown[key])}, None)
    return found


def table_of(i18n, language, area):
    return web_table(language) if area == "web" else i18n.table(language, area)


def chunk_entries(catalog, area, missing, english):
    """[{chunk, entries}] of MISSING ({key: German}), each entry with what a translator needs."""
    chunks = {}
    for key, german in missing.items():
        entry = {"key": key, "en": catalog.shown(english[key])}
        if german:
            entry["de"] = german
        if catalog.i18n.CONTEXT.match(key):
            entry["context"] = key.split("|", 1)[0]
        counts = catalog.counted(english[key])
        if counts:
            entry["counts"] = counts
        chunks.setdefault(catalog.chunk_of(area, key), []).append(entry)
    return chunks


def main(argv):
    parser = argparse.ArgumentParser(description="Coverage of the added languages; writes the missing entries.")
    parser.add_argument("--check", action="store_true", help="report and check only, write nothing")
    parser.add_argument("--language", action="append", help="only this language (pl, fi); repeatable")
    args = parser.parse_args(argv)
    i18n, catalog = app_modules()
    languages = args.language or list(i18n.ADDED)
    unknown = [code for code in languages if code not in i18n.ADDED]
    if unknown:
        parser.error(f"not an added language: {', '.join(unknown)} (known: {', '.join(i18n.ADDED)})")
    found = areas(i18n, catalog)
    problems = []
    for language in languages:
        written = set()
        print(f"{language} ({i18n.NAMES[language]}):")
        for area, (english, german, left_out) in found.items():
            if left_out:
                print(f"  {area:7} left out: {left_out}")
                continue
            translations = table_of(i18n, language, area)
            problems += catalog.check(language, area, translations, english)
            done = sum(1 for key in german if key in translations)
            share = 100.0 * done / len(german) if german else 100.0
            print(f"  {area:7} {done:5} / {len(german):5} translated ({share:5.1f} %)"
                  f"   {shown_path(area_file(i18n, language, area))}")
            if args.check:
                continue
            missing = {key: de for key, de in german.items() if key not in translations}
            for chunk, items in sorted(chunk_entries(catalog, area, missing, english).items()):
                path = CHUNK_DIR / language / f"{area}-{chunk:02d}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({
                    "language": language, "area": area, "chunk": chunk,
                    "file": shown_path(chunk_file(i18n, catalog, language, area, chunk)),
                    "marker": catalog.marker(area, chunk).replace("#", "//") if area == "web"
                    else catalog.marker(area, chunk),
                    "missing": len(items), "entries": items}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
                written.add(path.name)
        if not args.check and (CHUNK_DIR / language).is_dir():
            for old in (CHUNK_DIR / language).glob("*.json"):  # a chunk translated whole: no file
                if old.name not in written and not any(area_left and old.name.startswith(f"{area}-")
                                                       for area, (_e, _g, area_left) in found.items()):
                    old.unlink()
            print(f"  missing entries: {shown_path(CHUNK_DIR / language)}/ ({len(written)} chunk files)")
    for problem in problems:
        print(f"problem: {problem}", file=sys.stderr)
    if problems:
        print(f"{len(problems)} problem(s): fix them in the files named (docs/design/i18n-languages.md)",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
