"""Every link into the documentation resolves: a Markdown link `[text](file.md#anchor)` in a Markdown file of the
repository finds its file and its anchor, and so does every `README.md#anchor` / `docs/guide/....md#anchor` that a
source file, a help text or a release note names (the guide replaced the one-file README in 0.2.76: its anchors moved
with their chapters)."""
import re
import subprocess

import pytest

from docs_text import ROOT, anchor_of, anchors_of

LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
NAMED = re.compile(r"((?:[\w./-]*/)?(?:README(?:_DE)?\.md|docs/guide/[\w/.-]+\.md))#([\w%-]+)")


def listed(*patterns):
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", *patterns],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [ROOT / name for name in out.split("\0") if name and (ROOT / name).is_file()]


def markdown_files():
    return [path for path in listed("*.md") if "projects/sandbox-ai-app/" not in str(path)
            and "sandbox/builtin/" not in str(path)]


def check_links(path, root=ROOT):
    """[problem] of the relative links of the Markdown file PATH (outside code blocks and code spans)."""
    problems, fenced = [], False
    own = anchors_of(path.read_text(encoding="utf-8"))
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if fenced:
            continue
        for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
            if re.match(r"[a-z][a-z0-9+.-]*:", target) or target.startswith("<"):
                continue
            where, _, anchor = target.partition("#")
            file = path if not where else (path.parent / where).resolve()
            at = f"{path.relative_to(root)}:{number}: {target}"
            if where and not file.exists():
                problems.append(f"{at}: no such file")
            elif anchor and file.suffix == ".md":
                known = own if file == path else anchors_of(file.read_text(encoding="utf-8"))
                if anchor not in known and anchor.lower() not in known:
                    problems.append(f"{at}: no such anchor")
    return problems


@pytest.mark.parametrize("path", markdown_files(), ids=lambda path: str(path.relative_to(ROOT)))
def test_every_link_of_a_markdown_file_resolves(path):
    problems = check_links(path)
    assert not problems, "\n".join(problems)


def test_the_check_finds_a_broken_anchor_and_a_missing_file(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\n## Two words\n\n[ok](#two-words) [bad](#two) [gone](b.md) [x](c.md#d)\n"
                                   "`[in a code span](nothing.md)`\n")
    (tmp_path / "c.md").write_text("# C\n")
    problems = check_links(tmp_path / "a.md", tmp_path)
    assert len(problems) == 3
    assert "#two: no such anchor" in problems[0] and "b.md: no such file" in problems[1] and "c.md#d" in problems[2]


def test_the_anchors_follow_github_s_rules():
    assert anchor_of("Optionsübersicht") == "optionsübersicht"
    assert anchor_of("The sandbox's isolation") == "the-sandboxs-isolation"
    assert anchor_of("What runs: MCP servers (`sandbox-ai outdated`)") == "what-runs-mcp-servers-sandbox-ai-outdated"
    assert anchors_of("# A\n## A\n```\n# no\n```\n") == {"a", "a-1"}


def test_every_named_anchor_in_the_sources_resolves():
    """`README.md#...` and `docs/guide/....md#...` as the code, the help texts and the notes write them."""
    problems = []
    for path in listed("*.py", "*.json", "*.js", "*.html", "*.md", "*.sh", "*.in"):
        if "tests/golden" in str(path) or path.name == "test_docs_links.py":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for match in NAMED.finditer(text):
            name, anchor = match.groups()
            target = (ROOT / name) if name.startswith(("README", "docs/")) else (path.parent / name).resolve()
            if not target.is_file() or (target.name.startswith("README") and target.parent not in
                                        (ROOT, ROOT / "docs" / "guide", ROOT / "docs" / "guide" / "de")):
                continue  # another project's README
            if anchor not in anchors_of(target.read_text(encoding="utf-8")):
                problems.append(f"{path.relative_to(ROOT)}: {name}#{anchor}")
    assert not problems, "\n".join(problems)
