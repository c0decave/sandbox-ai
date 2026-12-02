#!/usr/bin/env python3
"""Tor Browser for the sandbox's browser container (`--browser torbrowser`; Containerfile.torbrowser, `sandbox-ai build
torbrowser`): the Tor Project's own build for Linux at the version pinned here, nothing else.

At the image's build it is downloaded from archive.torproject.org (dist.torproject.org second: it keeps only the
newest releases), and only then unpacked into the image when BOTH hold:

  - its SHA-256 is the one pinned here for that architecture (SHA256), and
  - its detached signature (.asc) verifies with gpgv against the Tor Browser Developers signing key committed beside
    this file (torbrowser-signing-key.asc), whose primary key is pinned by its fingerprint (KEY_FINGERPRINT) and
    whose file is pinned by its SHA-256 (KEY_SHA256): gpgv's VALIDSIG must name that primary key.

The key's fingerprint was checked against three independent sources (2026-11-25): the key file of torbrowser-launcher
(the Tor Project's own repository, its GitHub mirror, commit 1ade0acb7a of 2026-08-26 - the file committed here),
the same key in Debian's torbrowser-launcher 0.3.9-2 (deb.debian.org: InRelease signed by Debian's archive key,
Packages and the .deb by their SHA-256) and in Kicksecure's tb-updater (commit afdee2f424, 2026-09-30); Arch's AUR
package tor-browser-bin names the same fingerprint in validpgpkeys. The Tor Project's own page (support.torproject.org,
"How can I verify Tor Browser's signature?") gives it too.

What is unpacked: tor-browser/ only (no absolute path, no "..", no device, no link out of it); then its own tor and its
pluggable transports are removed (TOR_REMOVED): this Tor Browser never starts a tor of its own - it reaches the
internet only through the Tor container's SocksPort (browser_runtime.py: TOR_PROVIDER=none, TOR_SKIP_LAUNCH=1).
A manifest (MANIFEST) says what was installed and how it was checked.

  python3 -I torbrowser_fetch.py install MACHINE DEST   download, check, unpack (MACHINE: uname -m)
  python3 -I torbrowser_fetch.py libraries DEST         the libraries its firefox lacks in this image (ldd), or none
  python3 -I torbrowser_fetch.py pin                    the pin as JSON

Standard library only (and gpgv, Debian's apt depends on it).
"""
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

# The pinned release (checked again 2026-11-28 against archive.torproject.org's listing): 16.0.1, the stable Tor
# Browser for Linux of 2026-11-10 (its archives 2026-11-09, signed 2026-11-10; Firefox ESR 153.7.0) - 18 days old, the
# newest one for Linux released on or before 2026-11-14 (14 days before). 16.0.2 (2026-11-10) is Android only; 16.0.3
# (2026-11-24, Firefox ESR 153.8.0) is younger than 14 days and not taken: whether it fixes a critical issue could not
# be read from here (its advisories' pages do not answer) - look again from 2026-12-08 on.
# 16.0 was the first stable release with an official linux-aarch64 build beside linux-x86_64 (16.0, 2026-11-02;
# 15.0.x had i686 and x86_64 only). Its SHA-256s were written from the archives downloaded on 2026-11-28 from
# archive.torproject.org after their signatures verified with gpgv against the key pinned below (VALIDSIG of the
# primary key, signing subkey 022DA248432D2A0E0F54E65E316C1FACD62D07D9); they equal those Arch's AUR pinned (aur.git
# .SRCINFO, commit aaf69d1427 of 2026-11-10). The build checks both again.
VERSION = "16.0.1"
RELEASED = "2026-11-10"
SHA256 = {"x86_64": "5b36ad610c20c81faa72caf27d1cd3a11f14a327c320b4cec581400016ba78b0",
          "aarch64": "4eea79c87a6741a4777bef7376e374565a941ab3f758bc32bf22425b54170031"}
# The Tor Project's names of the architectures it builds Tor Browser for Linux for (and nothing else: i686 ended with
# 16.0, and no other one is built).
PLATFORMS = {"x86_64": "linux-x86_64", "aarch64": "linux-aarch64"}
MACHINES = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}
# The Tor Browser Developers (signing key) <torbrowser@torproject.org>: primary key 4E2C6E8793298290, signing subkeys
# rotated (2024-07-15: E53D989A... ended; 157432CF78A65729; 2026-08-11: 316C1FACD62D07D9).
KEY_FINGERPRINT = "EF6E286DDA85EA2A4BA7DE684E2C6E8793298290"
KEY_FILE = "torbrowser-signing-key.asc"
KEY_SHA256 = "dec5a4dfb6e6d307b13f231d04334620f3b8f0b2417deadbdd2383af3f5ae418"
MIRRORS = ("https://archive.torproject.org/tor-package-archive/torbrowser/{version}/",
           "https://dist.torproject.org/torbrowser/{version}/")
DOWNLOAD_LIMIT = 512 << 20  # the archive is about 120 MB
SIGNATURE_LIMIT = 64 << 10
TIMEOUT = 120
TOP = "tor-browser"
# Its own tor and the pluggable transports (lyrebird, conjure, snowflake): never started here, so never in the image.
TOR_REMOVED = ("Browser/TorBrowser/Tor/tor", "Browser/TorBrowser/Tor/PluggableTransports")
MANIFEST = ".sandbox-ai-torbrowser.json"
HERE = Path(__file__).resolve().parent


def platform_of(machine):
    """The Tor Project's platform name (linux-x86_64, linux-aarch64) of MACHINE (uname -m); ValueError for one it ships
    no official Tor Browser for Linux for."""
    arch = MACHINES.get(str(machine).strip().lower())
    if arch is None:
        raise ValueError(f"the Tor Project ships no official Tor Browser for Linux on {machine!r} (only "
                         f"{' and '.join(PLATFORMS)}): --browser torbrowser cannot be built here")
    return arch, PLATFORMS[arch]


def archive_name(arch, version=VERSION):
    return f"tor-browser-{PLATFORMS[arch]}-{version}.tar.xz"


def urls(arch, version=VERSION):
    """[(archive URL, signature URL)] of ARCH's archive, archive.torproject.org first."""
    name = archive_name(arch, version)
    return [(base.format(version=version) + name, base.format(version=version) + name + ".asc") for base in MIRRORS]


# -- the signing key -----------------------------------------------------------------------------------------------

def crc24(data):
    """OpenPGP's CRC-24 of DATA (RFC 4880 6.1): the checksum of an armored block."""
    crc = 0xB704CE
    for byte in data:
        crc ^= byte << 16
        for _ in range(8):
            crc <<= 1
            if crc & 0x1000000:
                crc ^= 0x1864CFB
    return crc & 0xFFFFFF


def dearmor(text):
    """The binary packets of one ASCII-armored public key block TEXT, its CRC-24 checked; ValueError otherwise."""
    lines = text.decode("ascii") if isinstance(text, bytes) else str(text)
    lines = lines.replace("\r\n", "\n").split("\n")
    try:
        begin = lines.index("-----BEGIN PGP PUBLIC KEY BLOCK-----")
        end = lines.index("-----END PGP PUBLIC KEY BLOCK-----", begin)
    except ValueError:
        raise ValueError("not an armored OpenPGP public key block") from None
    body, index = lines[begin + 1:end], 0
    while index < len(body) and body[index].strip() and ":" in body[index]:  # armor headers (Comment: ...)
        index += 1
    payload, checksum = [], None
    for line in body[index:]:
        line = line.strip()
        if not line:
            continue
        if line.startswith("="):
            checksum = line[1:]
            continue
        if not re.fullmatch(r"[A-Za-z0-9+/=]+", line):
            raise ValueError("the key block holds a line that is not base64")
        payload.append(line)
    data = base64.b64decode("".join(payload), validate=True)
    if checksum is not None:
        want = base64.b64decode(checksum, validate=True)
        if len(want) != 3 or int.from_bytes(want, "big") != crc24(data):
            raise ValueError("the key block's checksum (CRC-24) does not match: the file is damaged")
    if not data:
        raise ValueError("the key block is empty")
    return data


def packets(data):
    """(tag, body) of each OpenPGP packet in DATA (old and new formats, no partial lengths: a key has none)."""
    index = 0
    while index < len(data):
        first = data[index]
        index += 1
        if not first & 0x80:
            raise ValueError("not an OpenPGP packet")
        if first & 0x40:
            tag, size = first & 0x3F, data[index]
            index += 1
            if size >= 224 and size != 255:
                raise ValueError("a partial body length in a key")
            if 192 <= size < 224:
                size = ((size - 192) << 8) + data[index] + 192
                index += 1
            elif size == 255:
                size = struct.unpack(">I", data[index:index + 4])[0]
                index += 4
        else:
            tag, kind = (first >> 2) & 0x0F, first & 0x03
            if kind == 3:
                raise ValueError("an indeterminate length in a key")
            width = (1, 2, 4)[kind]
            size = int.from_bytes(data[index:index + width], "big")
            index += width
        if index + size > len(data):
            raise ValueError("a packet runs past the end of the key")
        yield tag, data[index:index + size]
        index += size


def primary_fingerprints(data):
    """The v4 fingerprints of the primary keys (packet tag 6) in DATA, upper-case hex."""
    found = []
    for tag, body in packets(data):
        if tag == 6:
            if not body or body[0] != 4:
                raise ValueError("a primary key that is not a version 4 key")
            found.append(hashlib.sha1(b"\x99" + struct.pack(">H", len(body)) + body).hexdigest().upper())
    return found


def keyring(path=None):
    """The binary keyring of the committed key file (KEY_FILE beside this file): its SHA-256 the pinned one, one
    primary key, the pinned fingerprint. ValueError otherwise."""
    path = Path(path or HERE / KEY_FILE)
    text = path.read_bytes()
    if hashlib.sha256(text).hexdigest() != KEY_SHA256:
        raise ValueError(f"{path.name} is not the signing key file pinned here (its SHA-256 differs)")
    data = dearmor(text)
    if primary_fingerprints(data) != [KEY_FINGERPRINT]:
        raise ValueError(f"{path.name} does not hold exactly the Tor Browser Developers' key {KEY_FINGERPRINT}")
    return data


# -- the checks ----------------------------------------------------------------------------------------------------

def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_sha256(path, arch):
    found = sha256_of(path)
    if found != SHA256[arch]:
        raise ValueError(f"{Path(path).name}: SHA-256 {found}, pinned {SHA256[arch]}: not the release pinned here")
    return found


def verify_signature(archive, signature, ring, run=subprocess.run):
    """ARCHIVE's detached SIGNATURE verified by gpgv against the keyring file RING: a good signature (GOODSIG, or
    EXPKEYSIG of a subkey that has expired since) whose VALIDSIG names the pinned primary key; never a revoked key or
    a bad one. Returns the signing (sub)key's fingerprint; ValueError otherwise."""
    with tempfile.TemporaryDirectory(prefix="gpgv-") as home:
        done = run(["gpgv", "--homedir", home, "--status-fd", "1", "--keyring", str(ring), str(signature),
                    str(archive)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    status = [line.split() for line in (done.stdout or "").splitlines() if line.startswith("[GNUPG:] ")]
    words = {line[1] for line in status if len(line) > 1}
    bad = words & {"BADSIG", "ERRSIG", "REVKEYSIG", "NO_PUBKEY", "NODATA", "FAILURE"}
    valid = [line for line in status if len(line) >= 12 and line[1] == "VALIDSIG"]
    if done.returncode != 0 or bad or not words & {"GOODSIG", "EXPKEYSIG"} or not valid:
        why = ", ".join(sorted(bad)) or (done.stderr or "").strip()[-300:] or f"gpgv exit status {done.returncode}"
        raise ValueError(f"{Path(archive).name}: its signature does not verify with the Tor Browser Developers' "
                         f"key: {why}")
    if any(line[11].upper() != KEY_FINGERPRINT for line in valid):
        raise ValueError(f"{Path(archive).name}: signed by another key than the Tor Browser Developers' "
                         f"({KEY_FINGERPRINT})")
    return valid[0][2].upper()


# -- the download and the archive ----------------------------------------------------------------------------------

def download(url, target, limit, opener=urllib.request.urlopen):
    """URL into the file TARGET, at most LIMIT bytes (more: ValueError); https only."""
    if not url.startswith("https://"):
        raise ValueError(f"not an https URL: {url}")
    written = 0
    with opener(url, timeout=TIMEOUT) as answer, open(target, "wb") as out:
        for chunk in iter(lambda: answer.read(1 << 20), b""):
            written += len(chunk)
            if written > limit:
                raise ValueError(f"{url}: larger than {limit >> 20} MiB")
            out.write(chunk)
    return written


def fetch(arch, directory, opener=urllib.request.urlopen):
    """(archive, signature) of ARCH in DIRECTORY, from the first mirror that has both. ValueError when none does."""
    directory = Path(directory)
    archive, signature = directory / archive_name(arch), directory / (archive_name(arch) + ".asc")
    failures = []
    for url, sig_url in urls(arch):
        try:
            download(sig_url, signature, SIGNATURE_LIMIT, opener)
            download(url, archive, DOWNLOAD_LIMIT, opener)
            return archive, signature
        except (OSError, ValueError) as exc:  # (urllib's errors are OSErrors)
            failures.append(f"{url}: {exc}")
    raise ValueError("Tor Browser could not be downloaded: " + "; ".join(failures))


def safe_member(member):
    """MEMBER of the archive may be unpacked: a file, folder or link inside tor-browser/, a link pointing inside."""
    path = PurePosixPath(member.name)
    if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != TOP:
        return False
    if not (member.isfile() or member.isdir() or member.issym()):
        return False
    if member.issym():
        target = PurePosixPath(member.linkname)
        if target.is_absolute():
            return False
        depth = len(path.parts) - 1
        for part in target.parts:
            depth += -1 if part == ".." else 0 if part == "." else 1
            if depth < 1:
                return False
    return True


def unpack(archive, dest):
    """ARCHIVE's tor-browser/ into DEST (made here, must not exist): every member checked first (safe_member), the
    modes kept without set-ID bits, owned by root. ValueError for an archive that holds anything else."""
    dest = Path(dest)
    with tarfile.open(archive, "r:xz") as tar:
        members = tar.getmembers()
        wrong = [m.name for m in members if not safe_member(m)]
        if wrong:
            raise ValueError(f"the archive holds what is not unpacked: {', '.join(wrong[:5])}")
        staging = Path(tempfile.mkdtemp(prefix=".torbrowser-", dir=dest.parent))
        try:
            for member in members:
                member.mode &= 0o755
                member.uid = member.gid = 0
                member.uname = member.gname = "root"
                if hasattr(tarfile, "data_filter"):  # (Python 3.12+, 3.11.4+: its own checks besides ours)
                    tar.extract(member, staging, set_attrs=member.isfile() or member.isdir(), filter="data")
                else:
                    tar.extract(member, staging, set_attrs=member.isfile() or member.isdir())
            (staging / TOP).rename(dest)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return dest


def remove_own_tor(dest):
    """Its own tor and pluggable transports out of DEST (TOR_REMOVED): [what was removed]."""
    removed = []
    for relative in TOR_REMOVED:
        path = Path(dest) / relative
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
            removed.append(relative)
        elif path.exists() or path.is_symlink():
            path.unlink()
            removed.append(relative)
    return removed


def install(machine, dest, opener=urllib.request.urlopen, run=subprocess.run, key_file=None, work=None):
    """The pinned Tor Browser for MACHINE into DEST: downloaded, its SHA-256 and signature checked, unpacked, its own
    tor removed, MANIFEST written. Returns the manifest."""
    arch, platform = platform_of(machine)
    ring_data = keyring(key_file)
    with tempfile.TemporaryDirectory(prefix="torbrowser-", dir=work) as directory:
        archive, signature = fetch(arch, directory, opener)
        digest = check_sha256(archive, arch)
        ring = Path(directory) / "tor-browser-developers.gpg"
        ring.write_bytes(ring_data)
        subkey = verify_signature(archive, signature, ring, run)
        unpack(archive, dest)
    removed = remove_own_tor(dest)
    manifest = {"version": VERSION, "released": RELEASED, "platform": platform, "sha256": digest,
                "signing_key": KEY_FINGERPRINT, "signing_subkey": subkey, "removed": removed}
    (Path(dest) / MANIFEST).write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def browser_binaries(dest):
    """The ELF files of DEST/Browser whose libraries must resolve: firefox (or firefox.real) and libxul.so."""
    found = []
    for name in ("firefox.real", "firefox", "libxul.so"):
        path = Path(dest) / "Browser" / name
        if path.is_file() and not path.is_symlink():
            with open(path, "rb") as stream:
                if stream.read(4) == b"\x7fELF":
                    found.append(path)
    return found


def missing_libraries(dest, run=subprocess.run):
    """[library] the browser's binaries need and this system does not have (ldd: "not found"); ValueError when there is
    no binary to ask about."""
    binaries = browser_binaries(dest)
    if not binaries:
        raise ValueError(f"no firefox binary in {dest}/Browser")
    missing = []
    for binary in binaries:
        done = run(["ldd", str(binary)], capture_output=True, text=True, timeout=60,
                   env={**os.environ, "LD_LIBRARY_PATH": str(Path(dest) / "Browser")})
        for line in (done.stdout or "").splitlines():
            if "not found" in line:
                missing.append(line.split()[0])
    return sorted(set(missing))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["pin"] and len(argv) == 1:
        print(json.dumps({"version": VERSION, "released": RELEASED, "sha256": SHA256, "platforms": PLATFORMS,
                          "signing_key": KEY_FINGERPRINT, "mirrors": list(MIRRORS)}, indent=1))
        return 0
    if argv[:1] == ["install"] and len(argv) == 3:
        try:
            manifest = install(argv[1], argv[2])
        except ValueError as exc:
            print(f"torbrowser: {exc}", file=sys.stderr)
            return 1
        print(f"torbrowser: Tor Browser {manifest['version']} ({manifest['platform']}) installed: SHA-256 "
              f"{manifest['sha256']} as pinned, signed by {manifest['signing_subkey']} (a subkey of "
              f"{KEY_FINGERPRINT}); removed: {', '.join(manifest['removed']) or 'nothing'}")
        return 0
    if argv[:1] == ["libraries"] and len(argv) == 2:
        try:
            missing = missing_libraries(argv[1])
        except ValueError as exc:
            print(f"torbrowser: {exc}", file=sys.stderr)
            return 1
        if missing:
            print("torbrowser: libraries missing for Tor Browser: " + ", ".join(missing), file=sys.stderr)
            return 1
        print("torbrowser: every library of Tor Browser is there")
        return 0
    print("usage: torbrowser_fetch.py install MACHINE DEST | libraries DEST | pin", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
