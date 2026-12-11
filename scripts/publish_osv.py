#!/usr/bin/env python3
"""Publish the signed copy of the known malicious packages as the release `osv-malicious` of a repository.

Usage: scripts/publish_osv.py --source URL [--token-env NAME] [--sign KEY] [--from DUMPS ...] [--work DIR] [--dry-run]

  --source     repository URL, e.g. https://github.com/OWNER/REPO or https://git.example.org/OWNER/sandbox-ai
               (GitHub or Gitea/Forgejo, told apart by the host as scripts/publish_release.py does)
  --token-env  host variable with an access token that may write releases (default: SANDBOX_AI_TOKEN); never printed
  --sign KEY   the release key (a private key file, or the .pub of one in ssh-agent): default
               ~/.config/sandbox-ai/release-key, as make_dist.py --sign
  --from       OSV dumps you fetched (folders, .zip files) instead of downloading them (repeatable)
  --work       where the dumps and the copy are kept (default: a temporary folder, removed afterwards)
  --dry-run    everything but the upload: download, build, sign, check - and say what would go up

What it does, in this order, and stops at the first thing that is wrong (nothing is uploaded then):
  1. downloads OSV's dumps of npm, PyPI, crates.io and Go (osv-vulnerabilities.storage.googleapis.com/ECOSYSTEM/all.zip,
     the same URLs and limits as `sandbox-ai packages sync --osv`; SANDBOX_AI_OSV_DUMPS names a mirror);
  2. builds the copy (`sandbox-ai packages build --from DUMPS --out DIR --sign KEY`: osv-malicious.json, its signature
     in a namespace of its own, and osv-malicious-ECOSYSTEM.list.gz for each) and refuses one with a list that is empty;
  3. checks it the way a client does - `sandbox-ai packages sync --from DIR` into a scratch folder must take it: the
     signature must be a key's of sandbox/release-signers, every list must match its checksum - so a copy a client would
     refuse is never uploaded;
  4. uploads the files as the assets of the release with the tag `osv-malicious` (made when it is missing, replacing the
     assets that are there; the lists first, the manifest last), marked a pre-release and never "Latest" (a rolling data
     release, not a version: `releases/latest` - what every sandbox-ai update asks - is still the newest version).
Clients take it from SOURCE/releases/download/osv-malicious (`sandbox-ai packages update`, the installation, the daily
update): scripts/release_check.py X.Y.Z --source URL fails a release while that copy is missing, not signed or old.
Run it right after a version's files are uploaded (RELEASING.md), and at any time to refresh the copy.
Standard library only (ssh-keygen signs, as for a release).
"""
import argparse
import contextlib
import importlib.util
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
TAG = "osv-malicious"
DEFAULT_KEY = Path("~/.config/sandbox-ai/release-key")
BODY = ("A rolling data release, not a version of sandbox-ai: the signed copy of the known malicious packages (OSV's "
        "MAL-... advisories of npm, PyPI, crates.io and Go) that sandbox-ai's package guard takes - "
        "`sandbox-ai packages update` (the installation and the daily update do it). Signed by a release key; "
        "made {generated}. Every release of sandbox-ai refreshes it (scripts/publish_osv.py).")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def publisher():
    """scripts/publish_release.py: the token handling, the API endpoints, the client and the upload as releases use them."""
    return load(ROOT / "scripts" / "publish_release.py", "sandbox_publish_release_for_osv")


def packages():
    return load(ROOT / "sandbox" / "packages.py", "sandbox_packages_for_publish_osv")


def fail(message):
    sys.exit(f"publish_osv: {message}")


def say(text):
    print(f"publish_osv: {text}", file=sys.stderr)


def download_dumps(pk, folder, fetch=None):
    """OSV's dump of each ecosystem in FOLDER (pk.sync_osv's URLs and limits); the paths."""
    fetch = fetch or pk.fetch
    base = pk.osv_dumps()
    paths = []
    for ours, theirs in pk.OSV_NAMES.items():
        url = f"{base}/{urllib.parse.quote(theirs)}/all.zip"
        say(f"fetching {url}")
        path = Path(folder) / f"{ours}.zip"
        with open(path, "wb") as stream:
            fetch(url, pk.DUMP_LIMIT, stream, progress=pk.progress_lines(ours, lambda line: say(line.strip())))
        paths.append(path)
    return paths


def build_copy(pk, sources, out, key):
    """The signed copy of the dumps SOURCES in OUT (packages build); a list without an entry is refused: a dump that
    did not come whole would publish a copy that misses a whole ecosystem."""
    manifest, files = pk.build([Path(path) for path in sources])
    empty = [name for name, entry in manifest["files"].items() if not entry["entries"]]
    if empty:
        fail(f"no advisory of {', '.join(name[:-5] for name in empty)} in the dumps: a dump that did not come whole? "
             "Nothing is uploaded")
    try:
        pk.write_published(out, manifest, files, key)
    except RuntimeError as exc:
        fail(str(exc))
    return manifest


def verify_copy(pk, out, scratch, keys=None):
    """A client's own check of the copy in OUT: packages sync --from OUT into SCRATCH must take it (the signature by a
    key of sandbox/release-signers, every list its checksum). The status of what it took; stops when it is refused."""
    try:
        return pk.sync(str(out), Path(scratch) / "osv-malicious", keys=keys, out=lambda line: None)
    except (ValueError, OSError, RuntimeError) as exc:
        fail(f"a client would refuse this copy ({exc}): nothing is uploaded")


def release_files(out):
    """The files of the copy to upload, the lists first and the manifest - what a client reads first - last."""
    out = Path(out)
    lists = sorted(out.glob("osv-malicious-*.list.gz"))
    return [*lists, out / "osv-malicious.json.sig", out / "osv-malicious.json"]


def upload(pr, client, kind, api, uploads, files, generated):
    """The assets FILES of the release TAG: made when missing - a pre-release, never Latest - and the assets of the same
    names replaced."""
    release = pr.find_release(client, api, TAG)
    marks = {"prerelease": True, "draft": False, **({"make_latest": "false"} if kind == "github" else {})}
    body = BODY.format(generated=generated)
    if release is None:
        release = client.request("POST", f"{api}/releases", {"tag_name": TAG, "name": "OSV malicious packages (rolling)",
                                                             "body": body, **marks})
        if release is None:
            fail(f"cannot create the release {TAG} at this source")
        say(f"created the release {TAG} (a pre-release, never Latest)")
    else:
        changed = client.request("PATCH", f"{api}/releases/{release['id']}", {"body": body, **marks})
        if changed is None:
            fail(f"cannot change the release {TAG} at this source")
        release = {**release, **changed}
    existing = {asset["name"]: asset["id"] for asset in release.get("assets", []) if isinstance(asset, dict)}
    for path in files:
        if path.name in existing:
            client.request("DELETE", f"{api}/releases/assets/{existing[path.name]}" if kind == "github"
                           else f"{api}/releases/{release['id']}/assets/{existing[path.name]}")
        if kind == "github":
            client.request("POST", f"{uploads}/releases/{release['id']}/assets?name={urllib.parse.quote(path.name)}",
                           path.read_bytes(), "application/octet-stream")
        else:
            data, content_type = pr.multipart("attachment", path)
            client.request("POST", f"{api}/releases/{release['id']}/assets?name={urllib.parse.quote(path.name)}",
                           data, content_type)
        say(f"uploaded {path.name}")
    return release


def main(argv=None, fetch=None, keys=None):
    parser = argparse.ArgumentParser(description="Publish the signed copy of the known malicious packages as the "
                                                 "release osv-malicious")
    parser.add_argument("--source", required=True)
    parser.add_argument("--token-env", default="SANDBOX_AI_TOKEN")
    parser.add_argument("--sign", metavar="KEY", type=Path)
    parser.add_argument("--from", dest="origin", metavar="DUMPS", action="append", type=Path,
                        help="OSV dumps you fetched (folders, .zip files) instead of downloading them")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="Everything but the upload")
    a = parser.parse_args(argv)
    pr, pk = publisher(), packages()
    token = os.environ.get(a.token_env)
    if not a.dry_run and (not token or not re.fullmatch(r"[A-Za-z0-9_.~+/=-]{8,512}", token)):
        fail(f"set {a.token_env} to an access token that may write releases")
    key = a.sign or DEFAULT_KEY.expanduser()
    if not (key.is_file() or Path(f"{key}.pub").is_file()):
        fail(f"no release key {key}: --sign KEY (make_dist.py's key)")
    kind, api, uploads = pr.endpoints(a.source)  # (refuses a plain-http remote host: the token is never sent there)
    for path in a.origin or []:
        if not path.exists():
            fail(f"--from: no such file or folder: {path}")
    with contextlib.ExitStack() as stack:
        work = a.work
        if work is None:
            work = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="sandbox-ai-osv-")))
        work.mkdir(parents=True, exist_ok=True)
        dumps = a.origin or download_dumps(pk, work, fetch)
        out = Path(work) / "published"
        shutil.rmtree(out, ignore_errors=True)
        manifest = build_copy(pk, dumps, out, key)
        info = verify_copy(pk, out, Path(work) / "check", keys)
        say(f"the copy: {info['total']} entries ({', '.join(f'{n} {c}' for n, c in sorted(info['entries'].items()))}), "
            f"made {info['generated']}, signed by {info['signer']}; a client takes it")
        files = release_files(out)
        if a.dry_run:
            say(f"--dry-run: would upload {', '.join(path.name for path in files)} to the release {TAG} of {a.source}")
            return 0
        upload(pr, pr.Client(token), kind, api, uploads, files, manifest["generated"])
    say(f"published: {a.source.rstrip('/')}/releases/download/{TAG}/osv-malicious.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
