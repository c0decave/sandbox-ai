#!/usr/bin/env python3
"""Publish the signed copy of the known malicious packages as the release `osv-malicious` of a repository.

Usage: scripts/publish_osv.py --source URL [--token-env NAME] [--sign KEY] [--from DUMPS ...] [--datadog DIR | --no-datadog]
                              [--work DIR] [--dry-run] [--allow-shrink]

  --source     repository URL, e.g. https://github.com/OWNER/REPO or https://git.example.org/OWNER/sandbox-ai
               (GitHub or Gitea/Forgejo, told apart by the host as scripts/publish_release.py does)
  --token-env  host variable with an access token that may write releases (default: SANDBOX_AI_TOKEN); never printed
  --sign KEY   the release key (a private key file, or the .pub of one in ssh-agent): default
               ~/.config/sandbox-ai/release-key, as make_dist.py --sign
  --from       OSV dumps you fetched (folders, .zip files) instead of downloading them (repeatable)
  --datadog    a folder with Datadog's manifests you fetched (npm.json, pypi.json) instead of downloading them
  --no-datadog OSV's advisories alone
  --work       where the dumps and the copy are kept (default: a temporary folder, removed afterwards)
  --dry-run    everything but the upload: download, build, sign, check - and say what would go up
  --allow-shrink  publish a copy with a list much smaller than the published one's (else refused)

What it does, in this order, and stops at the first thing that is wrong (nothing is uploaded then):
  1. downloads OSV's dumps of npm, PyPI, crates.io, Go, RubyGems, NuGet, Maven and Packagist
     (osv-vulnerabilities.storage.googleapis.com/ECOSYSTEM/all.zip, the same URLs and limits as `sandbox-ai packages sync
     --osv`; SANDBOX_AI_OSV_DUMPS names a mirror) and the npm and PyPI manifests of Datadog's
     malicious-software-packages-dataset (github.com/DataDog/malicious-software-packages-dataset, Apache-2.0: used with
     attribution - the copy's manifest, THIRD-PARTY.md and the docs name it; SANDBOX_AI_DATADOG_DATASET names a mirror),
     over HTTPS, at build time: nothing of them is kept in this repository;
  2. builds the copy twice from the same advisories: format 2 (osv-malicious-2.json, its signature in a namespace of its
     own, osv-malicious-2-ECOSYSTEM.list.gz for each of the eight ecosystems: version ranges, Datadog's entries marked
     DATADOG where OSV has none for the same versions - a compromised package's versions only, a package made to be
     malware whole) and format 1 (osv-malicious.json, osv-malicious-ECOSYSTEM.list.gz: npm, PyPI, crates.io and Go as
     clients until 0.2.86 read them, OSV's MAL- advisories alone) - and refuses a copy that is implausibly small: a
     list that is empty or below its floor (FLOORS), a Datadog manifest that is no manifest or tiny, a list less than
     half of the published one's;
  3. checks both the way a client does - `sandbox-ai packages sync --from DIR` into a scratch folder must take each:
     the signature must be a key's of sandbox/release-signers, every list must match its checksum - so a copy a client
     would refuse is never uploaded;
  4. uploads the files as the assets of the release with the tag `osv-malicious` (made when it is missing, replacing the
     assets that are there; the lists first, the manifests last), marked a pre-release and never "Latest" (a rolling data
     release, not a version: `releases/latest` - what every sandbox-ai update asks - is still the newest version).
Clients take it from SOURCE/releases/download/osv-malicious (`sandbox-ai packages update`, the installation, the daily
update): scripts/release_check.py X.Y.Z --source URL fails a release while that copy is missing, not signed or old.
Run it right after a version's files are uploaded (RELEASING.md), and at any time to refresh the copy.
Standard library only (ssh-keygen signs, as for a release).
"""
import argparse
import contextlib
import importlib.util
import json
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
        "MAL-... advisories of npm, PyPI, crates.io, Go, RubyGems, NuGet, Maven and Packagist, and for npm and PyPI the "
        "entries of Datadog's malicious-software-packages-dataset, Apache-2.0) that sandbox-ai's package guard takes - "
        "`sandbox-ai packages update` (the installation and the daily update do it). Signed by a release key; "
        "made {generated}. osv-malicious-2.* is the copy of sandbox-ai 0.2.87 and later; osv-malicious.* the one "
        "older versions read (npm, PyPI, crates.io, Go; OSV alone). Every release of sandbox-ai refreshes it "
        "(scripts/publish_osv.py).")
DATADOG = "https://raw.githubusercontent.com/DataDog/malicious-software-packages-dataset/main"
DATADOG_ENV = "SANDBOX_AI_DATADOG_DATASET"    # a mirror of the dataset of your own (https, or http to this machine)
DATADOG_ECOSYSTEMS = ("npm", "pypi")          # samples/ECOSYSTEM/manifest.json: {name: null (whole) | [versions]}
DATADOG_LIMIT = 256 << 20
DATADOG_SOURCE = "Datadog malicious-software-packages-dataset (github.com/DataDog/malicious-software-packages-dataset, Apache-2.0)"
# The fewest entries a list of a published copy may have (2026-12-25 the lists held: see docs/guide/security.md): a
# dump that did not come whole, or whose layout changed, never replaces the published copy. Maven's and NuGet's
# advisories of this kind are few.
FLOORS = {"npm": 100000, "pypi": 5000, "crates": 10, "go": 10, "rubygems": 100, "nuget": 50, "maven": 1,
          "packagist": 1}
DATADOG_FLOORS = {"npm": 10000, "pypi": 500}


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


def datadog_base():
    chosen = os.environ.get(DATADOG_ENV)
    return packages().check_url(chosen) if chosen else DATADOG


def read_datadog(data, ecosystem):
    """Datadog's manifest of ECOSYSTEM in DATA (bytes) as {name: None | [versions]}; stops when it is no such
    manifest or implausibly small (a page of an error, a file cut short)."""
    try:
        document = json.loads(data)
    except (ValueError, RecursionError, UnicodeError):
        document = None
    if not isinstance(document, dict) or len(document) < DATADOG_FLOORS.get(ecosystem, 1) or not all(
            isinstance(name, str) and (versions is None or (isinstance(versions, list) and versions and all(
                isinstance(version, str) for version in versions))) for name, versions in document.items()):
        fail(f"Datadog's manifest of {ecosystem} is not one (a JSON object NAME: null or [VERSIONS], at least "
             f"{DATADOG_FLOORS.get(ecosystem, 1)} names): nothing is uploaded")
    return document


def download_datadog(pk, folder=None, fetch=None):
    """{ecosystem: {name: None | [versions]}} of Datadog's manifests: downloaded (their own repository over HTTPS, or
    the mirror SANDBOX_AI_DATADOG_DATASET names), or read from FOLDER (npm.json, pypi.json)."""
    found = {}
    for ecosystem in DATADOG_ECOSYSTEMS:
        if folder is not None:
            path = Path(folder) / f"{ecosystem}.json"
            if not path.is_file():
                fail(f"--datadog: no {path}")
            data = path.read_bytes()
        else:
            url = f"{datadog_base()}/samples/{ecosystem}/manifest.json"
            say(f"fetching {url}")
            try:
                data = (fetch or pk.fetch)(url, DATADOG_LIMIT)
            except (ValueError, OSError) as exc:
                fail(f"Datadog's manifest of {ecosystem} could not be fetched ({exc}): nothing is uploaded "
                     "(--no-datadog publishes OSV's advisories alone)")
        found[ecosystem] = read_datadog(data, ecosystem)
    return found


def merge_datadog(pk, entries, dataset):
    """Add Datadog's entries (DATASET: download_datadog's) to ENTRIES ({ecosystem: [(name, advisory, versions)]}), each
    marked DATADOG and only where OSV does not say the same already: a package OSV lists whole is not listed again;
    a package made to be malware (null) that OSV lists for some versions only is listed whole; of a compromised
    package's versions those no advisory of OSV holds - never the package whole: its other versions are clean.
    Returns {ecosystem: {"dataset", "in_osv", "added", "whole", "versions", "unreadable"}}."""
    rt = pk.runtime()
    numbers = {}
    for ecosystem, names in dataset.items():
        known = {}
        for name, _, versions in entries.get(ecosystem, []):
            known.setdefault(name, []).append(versions)
        count = {"dataset": len(names), "in_osv": 0, "added": 0, "whole": 0, "versions": 0, "unreadable": 0}
        for given, versions in sorted(names.items()):
            name = rt.package_name(ecosystem, given)
            if not name:
                count["unreadable"] += 1
                continue
            have = known.get(name, [])
            if any(listed is None for listed in have):
                count["in_osv"] += 1
                continue
            if versions is None:
                entries.setdefault(ecosystem, []).append((name, rt.PACKAGE_DATADOG, None))
                count["added"], count["whole"] = count["added"] + 1, count["whole"] + 1
                continue
            kept = {rt.package_version(ecosystem, version) for version in versions} - {None}
            left = {version for version in kept
                    if not any(rt.PackageVersions.listed(ecosystem, version, listed) for listed in have)}
            if not kept:
                count["unreadable"] += 1
            elif not left:
                count["in_osv"] += 1
            elif len(left) <= pk.VERSIONS_LIMIT:
                entries.setdefault(ecosystem, []).append((name, rt.PACKAGE_DATADOG, left))
                count["added"], count["versions"] = count["added"] + 1, count["versions"] + len(left)
            else:
                count["unreadable"] += 1
        numbers[ecosystem] = count
    return numbers


def published_entries(pk, source):
    """{ecosystem: entries} of the copy SOURCE publishes now (its newest format's manifest, read without a check: only
    its numbers are compared), or {} when there is none or it cannot be read."""
    with contextlib.suppress(ValueError, OSError, RuntimeError, KeyError, TypeError):
        read, _ = pk.source_reader(pk.default_source(source), timeout=pk.UPDATE_TIMEOUT)
        for shape in sorted(pk.FORMATS, reverse=True):
            with contextlib.suppress(pk.NotPublished):
                manifest = pk.checked_manifest(read(pk.PUBLISHED[shape][0], pk.MANIFEST_LIMIT), source)
                return {name[:-5]: entry.get("entries") or 0 for name, entry in manifest["files"].items()}
    return {}


def build_copy(pk, sources, out, key, dataset=None, before=None, allow_shrink=False):
    """The signed copy of the dumps SOURCES in OUT, in both formats (format 2 with Datadog's entries DATASET, format 1
    as older clients read it): {format: manifest}, and the numbers of the merge. A copy that is implausibly small is
    refused - a list below its floor (FLOORS), or less than half of the published one's (BEFORE: published_entries) -
    a dump that did not come whole would publish a copy that misses packages or a whole ecosystem."""
    try:
        entries, legacy = pk.read_dumps([Path(path) for path in sources])
    except ValueError as exc:
        fail(f"{exc}: nothing is uploaded")
    numbers = merge_datadog(pk, entries, dataset) if dataset else {}
    generated = pk.stamp()
    manifests = {}
    for shape, listed in ((pk.FORMAT, entries), (1, legacy)):
        manifest, files = pk.make_copy(listed, generated, format=shape,
                                       sources={"datadog": DATADOG_SOURCE} if dataset and shape != 1 else None)
        low = [f"{name[:-5]} {entry['entries']} (at least {FLOORS[name[:-5]]})"
               for name, entry in manifest["files"].items() if entry["entries"] < FLOORS.get(name[:-5], 1)]
        if low:
            fail(f"too few advisories in the dumps: {', '.join(low)} - no advisory of an ecosystem, or a dump that did "
                 "not come whole? Nothing is uploaded")
        small = None if allow_shrink else pk.shrunk(manifest, before)
        if small:
            fail(f"the copy is implausibly small beside the published one ({small}): nothing is uploaded "
                 "(--allow-shrink publishes it all the same)")
        try:
            pk.write_published(out, manifest, files, key)
        except RuntimeError as exc:
            fail(str(exc))
        manifests[shape] = manifest
    return manifests, numbers


def verify_copy(pk, out, scratch, keys=None):
    """A client's own check of the copy in OUT: packages sync --from OUT into SCRATCH must take it (the signature by a
    key of sandbox/release-signers, every list its checksum) - in this client's format and in format 1, as a client
    until 0.2.86 asks for it. The status of what this client took; stops when either is refused."""
    try:
        pk.sync(str(out), Path(scratch) / "format-1" / "osv-malicious", keys=keys, out=lambda line: None, only=1)
        return pk.sync(str(out), Path(scratch) / "osv-malicious", keys=keys, out=lambda line: None)
    except (ValueError, OSError, RuntimeError) as exc:
        fail(f"a client would refuse this copy ({exc}): nothing is uploaded")


def release_files(out):
    """The files of the copy to upload, the lists first and the manifests - what a client reads first - last."""
    out = Path(out)
    lists = sorted(out.glob("osv-malicious-*.list.gz"))
    return [*lists, out / "osv-malicious-2.json.sig", out / "osv-malicious.json.sig", out / "osv-malicious-2.json",
            out / "osv-malicious.json"]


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
    parser.add_argument("--datadog", metavar="DIR", type=Path,
                        help="Datadog's manifests you fetched (npm.json, pypi.json) instead of downloading them")
    parser.add_argument("--no-datadog", action="store_true", help="OSV's advisories alone")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="Everything but the upload")
    parser.add_argument("--allow-shrink", action="store_true",
                        help="Publish a copy with a list much smaller than the published one's")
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
        dataset = None if a.no_datadog else download_datadog(pk, a.datadog, fetch)
        out = Path(work) / "published"
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(Path(work) / "check", ignore_errors=True)
        manifests, numbers = build_copy(pk, dumps, out, key, dataset, published_entries(pk, a.source), a.allow_shrink)
        manifest = manifests[pk.FORMAT]
        info = verify_copy(pk, out, Path(work) / "check", keys)
        say(f"the copy: {info['total']} entries ({', '.join(f'{n} {c}' for n, c in sorted(info['entries'].items()))}), "
            f"made {info['generated']}, signed by {info['signer']}; a client takes it")
        for ecosystem, count in sorted(numbers.items()):
            say(f"Datadog's dataset, {ecosystem}: {count['dataset']} names, {count['in_osv']} in OSV already, "
                f"{count['added']} added ({count['whole']} whole packages, {count['versions']} versions of "
                f"compromised ones), {count['unreadable']} not kept")
        old = sum(entry["entries"] for entry in manifests[1]["files"].values())
        say(f"format 1 beside it, for sandbox-ai until 0.2.86: {old} entries (npm, PyPI, crates.io, Go; OSV alone)")
        files = release_files(out)
        if a.dry_run:
            say(f"--dry-run: would upload {', '.join(path.name for path in files)} to the release {TAG} of {a.source}")
            return 0
        upload(pr, pr.Client(token), kind, api, uploads, files, manifest["generated"])
    say(f"published: {a.source.rstrip('/')}/releases/download/{TAG}/osv-malicious-2.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
