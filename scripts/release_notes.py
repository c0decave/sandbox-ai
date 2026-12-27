#!/usr/bin/env python3
"""The text of a release page: what is new, which file is for whom, how to install, start and update.

    python3 scripts/release_notes.py [--version X.Y.Z] [--source URL] > notes.md

The highlights come from docs/releases/vX.Y.Z.md when it exists (written with the release); everything else is the
same for every release and names the files make_dist.py and release.yml build. release.yml passes the text to
`gh release create --notes-file`, publish_release.py to Gitea/Forgejo. Standard library only.
"""
import argparse
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = "https://github.com/c0decave/sandbox-ai"
GITHUB_LIMIT = 125_000  # characters of a release's body: GitHub refuses more (and Linux an argument over 128 KiB)

def release_assets():
    """sandbox/release_assets.py: the release's files, in one place."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_release_assets_for_notes",
                                                  ROOT / "sandbox" / "release_assets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def files(version):
    """The release files, in the order of the table: (file name, who it is for) - every one of release_assets.py."""
    assets = release_assets()
    return [(entry["name"], entry["for"]) for entry in assets.artifacts(version)] + [
        (assets.SUMS, "the checksums of every file above"),
        (assets.SIGNATURE, "the signature of SHA256SUMS by a release key: `sandbox-ai update`, install.sh and the app "
                           "accept a release only with it")]


def version_of(root=ROOT):
    text = (root / "sandbox" / "agent_sandbox.py").read_text()
    return re.search(r'^__version__ = "([^"]+)"', text, re.MULTILINE).group(1)


def highlights(version, root=ROOT):
    """The release's own notes (docs/releases/vX.Y.Z.md without its first heading), or None."""
    path = root / "docs" / "releases" / f"v{version}.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    # (a hidden <!-- covered: ... --> block names the merges for release.py's check: not for the page)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines).strip() or None


def notes(version, source=DEFAULT_SOURCE, root=ROOT):
    """Short on purpose: what is new, how to install and update, the files. Details live in the guide."""
    download = f"{source}/releases/download/v{version}"
    latest = f"{source}/releases/latest/download"
    parts = [f"# sandbox-ai {version}", "",
             "Run **Claude Code, Codex and OpenCode** in verified sandboxes with a default-deny network and an "
             "approval for everything else.", ""]
    new = highlights(version, root)
    if new:
        parts += ["## What is new", "", new, ""]
    parts += ["## Install", "", "```bash",
              f"curl -fsSL {latest}/install.sh | bash   # Linux and macOS, recommended",
              "sandbox-ai doctor                    # names what is missing",
              "sandbox-ai build claude              # or codex, opencode",
              "sandbox-ai login claude",
              "sandbox-ai claude -w ~/src/myproject",
              "```", "",
              f"- **AppImage** (Linux): `chmod +x sandbox-ai-x86_64.AppImage`, then run it "
              "(without FUSE: `--appimage-extract-and-run`).",
              "- **macOS app**: drag `sandbox-ai.app` from the `.dmg` to Applications; not notarised: "
              "Privacy & Security > **Open Anyway**.",
              "- **PyPI**: `pipx install sandbox-ai-app`; with the desktop app: `pip install 'sandbox-ai-app[gui]'`.",
              "- **One file** (Python 3.9+): `./sandbox-ai.pyz doctor`.",
              "- In the app: **Help → Tours**.", "",
              "## Update", "",
              "`sandbox-ai update` (signed; `--check`, `--rollback`) or in the app **Settings › Updates**. "
              "PyPI: `pipx upgrade sandbox-ai-app`. Other hosts: `sandbox-ai hosts update NAME`.", "",
              "## Files", "", "| File | For |", "|---|---|"]
    for name, purpose in files(version):
        parts.append(f"| [`{name}`]({download}/{name}) | {purpose} |")
    parts += ["", "```bash",
              f"curl -fLO {download}/SHA256SUMS",
              "sha256sum --ignore-missing -c SHA256SUMS     # macOS: shasum -a 256 --ignore-missing -c SHA256SUMS",
              "```", "",
              f"More: [README]({source}#readme) · [Guide]({source}/blob/v{version}/docs/guide/README.md) · "
              f"[Quickstart]({source}/blob/v{version}/QUICKSTART.md)", ""]
    return "\n".join(parts)


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--version", help="default: __version__ of sandbox/agent_sandbox.py")
    parser.add_argument("--source", default=DEFAULT_SOURCE, help=f"the repository's URL (default {DEFAULT_SOURCE})")
    args = parser.parse_args(argv)
    version = args.version or version_of(root)
    text = notes(version, args.source.rstrip("/"), root=root)
    if len(text) > GITHUB_LIMIT:
        print(f"release_notes: the page has {len(text):,} characters, a release page has at most {GITHUB_LIMIT:,} "
              f"(GitHub refuses more): shorten docs/releases/v{version}.md", file=sys.stderr)
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
