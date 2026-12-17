#!/usr/bin/env python3
"""Give the web interface's language file the texts the app's has already: a web text whose English key is also a
key of the app's table (about 1250 of them) is said the same way in both, so it is translated once, in the app's
file (projects/sandbox-ai-app/sandbox_ai_app/lang/LANGUAGE_app_NN.py), and copied here under its chunk's marker in
sandbox/web/lang/LANGUAGE.js. Run it after the app's chunks of a language are translated:

    python3 scripts/i18n_web_from_app.py pl fi

It runs scripts/i18n_coverage.py for the missing web entries, writes those the app has, and replaces a web entry
that says a shared text differently (the app's wins). Check afterwards: python3 scripts/i18n_coverage.py --check.
"""
import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "projects" / "sandbox-ai-app" / "sandbox_ai_app" / "lang"
WEB = ROOT / "sandbox" / "web" / "lang"


def app_table(language):
    """{English key: translation} of the app's files (lang/LANGUAGE_app_NN.py: a literal dict named TEXTS each)."""
    found = {}
    for path in sorted(APP.glob(f"{language}_app_[0-9][0-9].py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "TEXTS" for t in node.targets):
                found.update(ast.literal_eval(node.value))
    if not found:
        raise SystemExit(f"{language}_app_NN.py has no TEXTS")
    return found


def line_of(key, value):
    return f"  {json.dumps(key, ensure_ascii=False)}: {json.dumps(value, ensure_ascii=False)},"


def copy(language):
    table = app_table(language)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "i18n_coverage.py"), "--language", language],
                   check=True, stdout=subprocess.DEVNULL)
    path = WEB / f"{language}.js"
    lines = path.read_text(encoding="utf-8").split("\n")
    # a web entry that says a shared text differently: the app's wins
    replaced = 0
    for index, line in enumerate(lines):
        text = line.strip()
        if not text.startswith('"') or '": ' not in text:
            continue
        try:
            key, value = next(iter(json.loads("{" + text.rstrip(",") + "}").items()))
        except ValueError:
            continue
        if key in table and table[key] != value:
            lines[index] = line_of(key, table[key])
            replaced += 1
    added = 0
    for chunk in sorted((ROOT / "scripts" / "i18n_chunks" / language).glob("web-*.json")):
        data = json.loads(chunk.read_text(encoding="utf-8"))
        marker = data["marker"]
        new = [line_of(entry["key"], table[entry["key"]]) for entry in data["entries"] if entry["key"] in table]
        if not new:
            continue
        at = next(i for i, line in enumerate(lines) if line.strip() == marker)
        lines[at + 1:at + 1] = new
        added += len(new)
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"{language}: {added} web texts taken from the app's file, {replaced} made the same as the app's")


if __name__ == "__main__":
    for name in sys.argv[1:] or ["pl", "fi"]:
        copy(name)
