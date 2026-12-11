"""Where the documentation lives: the short README.md / README_DE.md, and the guide behind it (docs/guide/*.md in
English, docs/guide/de/*.md in German). Tests that look for a sentence, an option or a command "in the README" look in
`docs(name)`: the README and its guide together."""
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
GUIDE = {"en": ROOT / "docs" / "guide", "de": ROOT / "docs" / "guide" / "de"}
README = {"en": "README.md", "de": "README_DE.md"}


def guide_files(lang):
    """The guide's pages of LANG, sorted; the index (README.md of the folder) first."""
    return sorted(GUIDE[lang].glob("*.md"), key=lambda path: (path.name != "README.md", path.name))


def docs(name):
    """The text of NAME; for README.md and README_DE.md the README and every page of its guide, in one."""
    if name in README.values():
        lang = "de" if name == README["de"] else "en"
        return "\n".join(path.read_text(encoding="utf-8") for path in [ROOT / name, *guide_files(lang)])
    return (ROOT / name).read_text(encoding="utf-8")


def anchor_of(heading):
    """GitHub's anchor of a Markdown heading's text."""
    heading = re.sub(r"`", "", heading)
    heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    heading = re.sub(r"<[^>]+>", "", heading).strip().lower()
    out = []
    for char in heading:
        if char.isalnum() or char in "-_":
            out.append(char)
        elif char == " ":
            out.append("-")
        elif unicodedata.category(char).startswith("M"):
            out.append(char)
    return "".join(out)


def anchors_of(text):
    """The set of anchors of a Markdown text: its headings (outside code blocks; GitHub numbers repeats -1, -2) and
    its `<a id="...">` tags."""
    found, seen, fenced = set(), {}, False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = re.match(r"#{1,6} (.*)", line)
        if match:
            base = anchor_of(match[1])
            count = seen.get(base, 0)
            seen[base] = count + 1
            found.add(base if count == 0 else f"{base}-{count}")
        found.update(re.findall(r'<a id="([^"]+)"', line))
    return found
