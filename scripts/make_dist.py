#!/usr/bin/env python3
"""Build the release files of sandbox-ai into dist/.

  sandbox-ai-bundle-X.Y.Z.tar.gz   the tree install.sh installs (reproducible: sorted, fixed owner and time)
  sandbox_ai_app-X.Y.Z.tar.gz,     the PyPI package sandbox-ai-app (python -m build; needs the "build" package):
  sandbox_ai_app-X.Y.Z-*.whl       the command line, the web interface and the desktop app (its PySide6: [gui])
  sandbox-ai.pyz                   the command line in one file (python3 sandbox-ai.pyz ...; scripts/make_pyz.py)
  install.sh                       the installer, for curl ... | bash style downloads, with the release keys of
                                   sandbox/release-signers embedded (they check the very first install)
  SHA256SUMS                       checksums of all of the above; install.sh verifies the bundle with it
  SHA256SUMS.sig                   with --sign KEY: the SSH signature over SHA256SUMS (namespace sandbox-ai-release)
  sandbox-ai-videos.tar            with --videos DIR: the videos about the app's pages (optional; the app downloads
                                   it once, checked against the signed SHA256SUMS)

Usage: scripts/make_dist.py [--out DIR] [--allow-dirty] [--skip-python] [--skip-pyz] [--no-isolation] [--add FILE ...]
                             [--videos DIR] [--sign KEY]
       scripts/make_dist.py --sums-only [--out DIR] [--add FILE ...] [--videos DIR] [--sign KEY]

--add copies further release files into DIR before the checksums are made: the AppImages and disk images the
release workflow builds (RELEASING.md). --sums-only keeps DIR as it is and only (re)writes SHA256SUMS (and with
--sign its signature) over every file in it.

--videos takes the folder docs/video/make_video.py --series pages rendered into: its sandbox-ai-app-NN-PAGE-LANG.mp4
and .vtt files (nothing else) go into sandbox-ai-videos.tar - uncompressed (MP4 is compressed already), sorted, with
a fixed owner, mode and time, so one folder always gives the same archive.

--sign takes a private key file (ssh-keygen asks for its passphrase) or the .pub of a key in ssh-agent or on
a FIDO token. The signature must verify against sandbox/release-signers, or the build stops: an install
that trusts this release's keys could not check it otherwise.
"""
import argparse
import gzip
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
EMBEDDED = re.compile(r"(# BEGIN EMBEDDED RELEASE SIGNERS\n)EMBEDDED_SIGNERS='[^']*'\n(# END EMBEDDED RELEASE SIGNERS\n)")


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}", ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def release_keys():
    spec = importlib.util.spec_from_file_location("sandbox_release_keys", ROOT / "sandbox" / "release_keys.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def release_assets():
    """sandbox/release_assets.py: the names of a release's files, in one place."""
    spec = importlib.util.spec_from_file_location("sandbox_release_assets", ROOT / "sandbox" / "release_assets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def version():
    text = (ROOT / "sandbox" / "agent_sandbox.py").read_text()
    match = re.search(r'^__version__ = "([^"]+)"$', text, re.M)
    if not match:
        sys.exit("make_dist: no __version__ in sandbox/agent_sandbox.py")
    return match[1]


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout


APP = "projects/sandbox-ai-app"  # the graphical front end: its own repository inside the checkout
MCP_CATALOG = "projects/sandbox-ai-mcp/catalog.json"  # the MCP servers' catalog, from that repository
# ... with what makes it usable: its signature, and the Bubblewrap form of its servers with its own.
MCP_CATALOG_FILES = (MCP_CATALOG, MCP_CATALOG + ".sig", "projects/sandbox-ai-mcp/rootfs.json",
                     "projects/sandbox-ai-mcp/rootfs.json.sig")
# The videos about the app's pages: the release file and the names of its members (the app's videos.py NAME and
# ARCHIVE: it installs nothing else).
VIDEOS = release_assets().VIDEOS  # sandbox-ai-videos.tar
VIDEO_NAME = re.compile(r"sandbox-ai-app-(\d{2})-([a-z]+)-([a-z]{2})\.(mp4|vtt)")
# Internal notes kept in the checkout that no release file carries (MANIFEST.in excludes them from the sdist too):
# the hosts this checkout's own agent reaches, how the MCP catalog's signing key is handled.
INTERNAL = ("docs/AGENT_HOSTS.md", "docs/MCP_SIGNING_AXROSS.md")


def release_files():
    """Tracked and new, not ignored files; local tool state (.claude/) and the INTERNAL notes never ship. The app's
    files come from its own repository (the checkout's git sees only one directory there)."""
    names = set(git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"))
    if (ROOT / APP / "sandbox_ai_app" / "__main__.py").is_file():
        listed = subprocess.run(["git", "-C", str(ROOT / APP), "ls-files", "-z", "--cached", "--others",
                                 "--exclude-standard"], capture_output=True, text=True, check=True).stdout
        names |= {f"{APP}/{n}" for n in listed.split("\0") if n}
    if (ROOT / MCP_CATALOG).is_file():  # read by sandbox-ai mcp before its published URL
        names |= {name for name in MCP_CATALOG_FILES if (ROOT / name).is_file()}
    return sorted(n for n in names if n and not n.startswith((".claude/", "dist/")) and n not in INTERNAL
                  and (ROOT / n).is_file() and not (ROOT / n).is_symlink())


def source_date():
    if os.environ.get("SOURCE_DATE_EPOCH"):
        return int(os.environ["SOURCE_DATE_EPOCH"])
    try:
        return int(git("log", "-1", "--format=%ct").strip())
    except (subprocess.CalledProcessError, ValueError):
        return 0


def bundle(out, ver):
    path = out / release_assets().bundle(ver)
    top, mtime = f"sandbox-ai-{ver}", source_date()
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        directories = sorted({str(Path(n).parent) for n in release_files()} - {"."})
        for name in ["", *directories]:
            info = tarfile.TarInfo(f"{top}/{name}".rstrip("/"))
            info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, mtime
            tar.addfile(info)
        for name in release_files():
            data = (ROOT / name).read_bytes()
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size, info.mtime = len(data), mtime
            info.mode = 0o755 if os.access(ROOT / name, os.X_OK) else 0o644
            tar.addfile(info, io.BytesIO(data))
    with open(path, "wb") as stream, gzip.GzipFile(fileobj=stream, mode="wb", mtime=mtime, filename="") as gz:
        gz.write(raw.getvalue())
    return path


def videos_archive(folder, out, mtime=None):
    """OUT/sandbox-ai-videos.tar with the series' videos and subtitles of FOLDER (reproducible)."""
    folder = Path(folder)
    try:
        names = sorted(entry.name for entry in os.scandir(folder) if entry.is_file(follow_symlinks=False)
                       and VIDEO_NAME.fullmatch(entry.name))
    except OSError as exc:
        sys.exit(f"make_dist: --videos: {exc}")
    if not any(name.endswith(".mp4") for name in names):
        sys.exit(f"make_dist: --videos: no sandbox-ai-app-NN-PAGE-LANG.mp4 in {folder} (docs/video/make_video.py "
                 "--series pages renders them)")
    mtime = source_date() if mtime is None else mtime
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / VIDEOS
    with tarfile.open(path, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name in names:
            data = (folder / name).read_bytes()
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(data), mtime, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    return path


def embed_signers(installer, keys):
    """install.sh with the release keys in place of its empty EMBEDDED_SIGNERS: they check a first install."""
    lines = release_keys().normalized(keys).rstrip("\n")
    text, count = EMBEDDED.subn(lambda m: f"{m[1]}EMBEDDED_SIGNERS='{lines}'\n{m[2]}", installer)
    if count != 1:
        sys.exit("make_dist: install.sh has no EMBEDDED RELEASE SIGNERS block")
    return text


def sign(out, key, keys):
    """SHA256SUMS.sig; it must verify against the release keys this release ships."""
    rk = release_keys()
    sums = (out / "SHA256SUMS").read_bytes()
    try:
        signature = rk.sign(sums, key)
    except RuntimeError as exc:
        sys.exit(f"make_dist: {exc}")
    verdict, detail = rk.verify(sums, signature, keys)
    if verdict != "good":
        sys.exit(f"make_dist: {detail}. Add the key to sandbox/release-signers first "
                 "(scripts/release_key.sh show >> sandbox/release-signers) and commit it.")
    (out / "SHA256SUMS.sig").write_bytes(signature)
    return detail


RELEASE_FILE = re.compile(r"sandbox[-_]ai.*|SHA256SUMS(\.sig)?|install\.sh|\.[^/]*")  # (a file a build here made, or a dot file)


def check_out_folder(out):
    """Why OUT may not be emptied for the build, or None: the build removes it whole, so it must not be the checkout or
    a folder around it (--out . in the checkout, --out ~), and an existing one holds release files only (--out
    ~/Documents would take them along)."""
    out = Path(out)
    if out == ROOT or out in ROOT.parents or (out / ".git").exists():
        return "the checkout itself or a folder around it would be removed by the build; use a folder of its own (dist/)"
    if out.is_dir():
        strange = sorted(entry.name for entry in out.iterdir()
                         if entry.is_symlink() or not entry.is_file() or not RELEASE_FILE.fullmatch(entry.name))
        if strange:
            return (f"is no release folder (it holds {', '.join(strange[:3])}{', ...' if len(strange) > 3 else ''}) and "
                    "the build removes it whole; use an empty or new folder, or remove it yourself")
    elif out.exists():
        return "is not a folder"
    return None


def checksums(out):
    lines = []
    for path in sorted(out.iterdir()):
        if path.name not in ("SHA256SUMS", "SHA256SUMS.sig") and path.is_file():
            lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    (out / "SHA256SUMS").write_text("".join(lines))
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build sandbox-ai release files")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--allow-dirty", action="store_true", help="Build from uncommitted changes (local tests)")
    parser.add_argument("--skip-python", action="store_true", help="Only bundle, installer and checksums")
    parser.add_argument("--skip-pyz", action="store_true", help="Leave out sandbox-ai.pyz")
    parser.add_argument("--no-isolation", action="store_true",
                        help="Build the PyPI package with the installed setuptools (CI: hash-pinned, "
                             "packaging/requirements-ci.txt) instead of one python -m build would download")
    parser.add_argument("--add", metavar="FILE", type=Path, nargs="+", default=[],
                        help="Further release files (AppImages, disk images) to copy in before the checksums")
    parser.add_argument("--videos", metavar="DIR", type=Path,
                        help="Also pack the videos about the app's pages (make_video.py --series pages) into "
                             f"{VIDEOS}")
    parser.add_argument("--sums-only", action="store_true",
                        help="Build nothing: (re)write SHA256SUMS over the files in --out (and sign it)")
    parser.add_argument("--sign", metavar="KEY", type=Path,
                        help="Sign SHA256SUMS with this SSH key (a private key, or the .pub of a key in ssh-agent)")
    a = parser.parse_args(argv)
    ver = version()
    try:
        keys = release_keys().load()
    except ValueError as exc:
        sys.exit(f"make_dist: {exc}")
    if a.sign and not (a.sign.is_file() or Path(f"{a.sign}.pub").is_file()):
        sys.exit(f"make_dist: --sign: no such key: {a.sign}")
    for extra in a.add:
        if not extra.is_file() or extra.is_symlink() or extra.name in ("SHA256SUMS", "SHA256SUMS.sig"):
            sys.exit(f"make_dist: --add: not a release file: {extra}")
    if not a.sums_only and any(a.out.resolve() in extra.resolve().parents for extra in a.add):
        sys.exit(f"make_dist: --add: files in {a.out} are removed by the build; use --sums-only to keep them")
    if a.sums_only:
        out = a.out.resolve()
        if not out.is_dir():
            sys.exit(f"make_dist: --sums-only: no folder {out}")
        return finish(out, a, keys, ver)
    dirty = [line for line in git("status", "--porcelain").splitlines() if not line[3:].startswith(".claude/")]
    if dirty and not a.allow_dirty:
        sys.exit("make_dist: uncommitted changes; commit them (or pass --allow-dirty for a local test):\n"
                 + "\n".join(dirty[:20]))
    out = a.out.resolve()
    problem = check_out_folder(out)
    if problem:
        sys.exit(f"make_dist: --out {out}: {problem}")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    bundled = bundle(out, ver)
    if not a.skip_pyz:
        load_script("make_pyz").build_pyz(bundled, out / "sandbox-ai.pyz", epoch=source_date())
    (out / "install.sh").write_text(embed_signers((ROOT / "install.sh").read_text(), keys))
    (out / "install.sh").chmod(0o755)
    if not a.skip_python:
        try:
            subprocess.run([sys.executable, "-m", "build", "--sdist", "--wheel", *(["--no-isolation"] if a.no_isolation
                            else []), "--outdir", str(out), str(ROOT)], check=True)
        except (OSError, subprocess.CalledProcessError):
            sys.exit("make_dist: building the PyPI package failed; install the builder with "
                     "`python3 -m pip install build`, or pass --skip-python")
        problem = python_package_problem(out, ver)
        if problem:
            sys.exit(f"make_dist: {problem}")
    return finish(out, a, keys, ver)


PYPI_NAME = release_assets().PYPI_NAME  # the PyPI project (release.yml's job pypi uploads its wheel and sdist)


def python_package_files(ver):
    """The wheel and the sdist of the PyPI package of version VER: what release.yml uploads to PyPI, and what a pip
    installation updates with (release_assets.py)."""
    return (release_assets().wheel(ver), release_assets().sdist(ver))


def python_package_problem(out, ver):
    """What is wrong with the Python packages built into OUT (exactly python_package_files(VER)), or None."""
    built = sorted(path.name for path in Path(out).iterdir()
                   if path.name.endswith(".whl") or (path.name.endswith(".tar.gz")
                                                     and not path.name.startswith("sandbox-ai-bundle-")))
    wanted = sorted(python_package_files(ver))
    if built != wanted:
        return f"the PyPI package should be {' and '.join(wanted)}, the build made: {', '.join(built) or 'nothing'}"
    return None


def finish(out, a, keys, ver):
    """The --add files copied in, the videos packed (--videos), SHA256SUMS over everything in OUT, and its signature
    with --sign."""
    if getattr(a, "videos", None):
        print(f"make_dist: {videos_archive(a.videos, out).name} from {a.videos}", file=sys.stderr)
    for extra in a.add:
        if extra.resolve() != (out / extra.name).resolve():
            shutil.copyfile(extra, out / extra.name)
            if os.access(extra, os.X_OK):
                (out / extra.name).chmod(0o755)
    stale = out / "SHA256SUMS.sig"
    if stale.exists():  # it signed the SHA256SUMS that is rewritten now
        stale.unlink()
    for line in checksums(out):
        print(line, end="")
    if a.sign:
        print(f"make_dist: signed SHA256SUMS with {sign(out, a.sign, keys)} (SHA256SUMS.sig)", file=sys.stderr)
    elif keys:
        print("make_dist: SHA256SUMS is NOT signed, but sandbox/release-signers lists keys: installations refuse "
              "this release until it carries SHA256SUMS.sig (--sign KEY)", file=sys.stderr)
    lacking = release_assets().missing([path.name for path in out.iterdir()], ver, signed=bool(keys))
    if lacking:  # (said, not refused: the packages come from CI, the videos and the signature from the maintainer)
        print(f"make_dist: not a complete release yet, {out} lacks: {', '.join(lacking)} (RELEASING.md; "
              f"scripts/release_check.py {ver} --dir {out} checks the set)", file=sys.stderr)
    print(f"make_dist: sandbox-ai {ver} in {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
