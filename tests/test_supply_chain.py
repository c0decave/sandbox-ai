"""sandbox-ai supply-chain check: the dependency files of a folder read without running anything (npm, PyPI, crates,
Go, GitHub Actions), the offline lookup of known malicious versions, the findings and their severities, --online
(with an injected fetcher: no test touches the network), the output formats and the exit status."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest
from docs_text import docs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_supply_chain_under_test", ROOT / "sandbox/supply_chain.py")
sc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sc)

OK_STATUS = {"present": True, "stale": False, "age_days": 1, "problem": None, "generated": "2026-12-04T00:00:00Z"}
SHA = "a" * 40
REGISTRY = "https://registry.npmjs.org"


def nothing(ecosystem, name, version):
    return []


def malicious(*entries):
    """A lookup that knows ECOSYSTEM:NAME@VERSION (or ECOSYSTEM:NAME: every version) of the given entries."""
    table = dict(entries)

    def lookup(ecosystem, name, version):
        found = []
        if f"{ecosystem}:{name}" in table:
            found.append(table[f"{ecosystem}:{name}"])
        if version and f"{ecosystem}:{name}@{version}" in table:
            found.append(table[f"{ecosystem}:{name}@{version}"])
        return found
    return lookup


def write(root, name, text):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text, indent=2))
    return path


def run(root, **more):
    more.setdefault("lookup", nothing)
    more.setdefault("status", OK_STATUS)
    return sc.check(root, **more)


NEEDS_TOMLLIB = pytest.mark.skipif(sys.version_info < (3, 11), reason="tomllib (Python 3.11+): before it these files are skipped, said in a note")


def kinds(report, kind=None, severity=None):
    return [f for f in report["findings"] if (kind is None or f["kind"] == kind) and
            (severity is None or f["severity"] == severity)]


def one(report, kind, **match):
    found = [f for f in kinds(report, kind) if all(f.get(k) == v for k, v in match.items())]
    assert len(found) == 1, (kind, match, report["findings"])
    return found[0]


def registry_entry(name, version, **more):
    return {"version": version, "resolved": f"{REGISTRY}/{name}/-/{name.split('/')[-1]}-{version}.tgz",
            "integrity": "sha512-x", **more}


# --- npm ----------------------------------------------------------------------------------------------------------

LOCK_V3 = {
    "name": "app", "lockfileVersion": 3, "requires": True,
    "packages": {
        "": {"name": "app", "dependencies": {"left-pad": "1.3.0"}},
        "node_modules/left-pad": registry_entry("left-pad", "1.3.0"),
        "node_modules/esbuild": registry_entry("esbuild", "0.19.0", hasInstallScript=True),
        "node_modules/a/node_modules/@scope/inner": registry_entry("@scope/inner", "2.0.0"),
        "node_modules/noint": {"version": "1.0.0", "resolved": f"{REGISTRY}/noint/-/noint-1.0.0.tgz"},
        "node_modules/fromgit": {"version": "1.0.0", "resolved": "git+ssh://git@github.com/x/fromgit.git#" + SHA},
        "node_modules/fromtar": {"version": "1.0.0", "resolved": "https://example.com/dl/fromtar.tgz",
                                 "integrity": "sha512-x"},
        "node_modules/outside": {"resolved": "../elsewhere/outside", "link": True},
        "node_modules/inside": {"resolved": "packages/inside", "link": True},
    },
}


def test_package_lock_v3_findings(tmp_path):
    write(tmp_path, "package-lock.json", LOCK_V3)
    report = run(tmp_path, lookup=malicious(("npm:left-pad@1.3.0", "MAL-2025-1")))
    assert report["files"] == ["package-lock.json"]
    assert report["packages"]["npm"] == 7          # the root entry and a link inside the folder are none
    bad = one(report, "malicious", package="left-pad")
    assert bad["severity"] == "block" and bad["version"] == "1.3.0" and bad["ecosystem"] == "npm"
    assert "MAL-2025-1" in bad["why"] and bad["file"] == "package-lock.json" and isinstance(bad["line"], int)
    assert bad["fix"] and set(bad) == {"id", "severity", "kind", "ecosystem", "package", "version", "file", "line",
                                       "why", "fix"}
    assert one(report, "install-script", package="esbuild")["severity"] == "note"
    assert one(report, "no-integrity", package="noint")["severity"] == "note"
    assert one(report, "url-source", package="fromgit")["severity"] == "warn"
    assert one(report, "url-source", package="fromtar")["severity"] == "warn"
    assert one(report, "url-source", package="outside")["severity"] == "warn"   # a link out of the folder
    assert {f["package"] for f in kinds(report, "url-source")} == {"fromgit", "fromtar", "outside"}


def test_a_nested_package_name_is_the_last_node_modules_segment(tmp_path):
    write(tmp_path, "package-lock.json", LOCK_V3)
    report = run(tmp_path, lookup=malicious(("npm:@scope/inner@2.0.0", "MAL-9")))
    assert one(report, "malicious", package="@scope/inner")["version"] == "2.0.0"


def test_package_lock_v1_and_shrinkwrap(tmp_path):
    write(tmp_path, "npm-shrinkwrap.json", {
        "name": "app", "lockfileVersion": 1,
        "dependencies": {
            "evil": {"version": "0.0.1", "resolved": f"{REGISTRY}/evil/-/evil-0.0.1.tgz", "integrity": "sha1-abc",
                     "dependencies": {"nested": {"version": "3.0.0", "resolved": f"{REGISTRY}/nested/-/nested-3.0.0.tgz",
                                                 "integrity": "sha1-x"}}},
            "gh": {"version": "github:user/gh#" + SHA},
        }})
    report = run(tmp_path, lookup=malicious(("npm:evil", "MAL-2025-2")))
    assert report["files"] == ["npm-shrinkwrap.json"]
    assert one(report, "malicious", package="evil")["version"] == "0.0.1"
    assert one(report, "url-source", package="gh")
    assert report["packages"]["npm"] == 3


def test_a_damaged_lockfile_is_a_note_not_a_crash(tmp_path):
    write(tmp_path, "package-lock.json", "{not json")
    report = run(tmp_path)
    assert any("package-lock.json" in n for n in report["notes"])
    assert report["summary"] == {"block": 0, "warn": 0, "note": 0} and report["files"] == []


def test_package_json_without_a_lockfile(tmp_path):
    write(tmp_path, "package.json", {
        "name": "app", "dependencies": {"express": "^4.18.0", "exact": "1.2.3", "gh": "github:user/gh",
                                        "url": "https://example.com/x.tgz", "loc": "file:../other",
                                        "inside": "file:./vendor/x"},
        "devDependencies": {"jest": "~29.0.0"}})
    report = run(tmp_path, lookup=malicious(("npm:express", "MAL-3")))
    unpinned = {f["package"] for f in kinds(report, "unpinned")}
    assert {"express", "jest"} <= unpinned and "exact" not in unpinned
    assert all(f["severity"] == "warn" for f in kinds(report, "unpinned"))
    assert one(report, "no-lockfile")["severity"] == "note"
    assert {f["package"] for f in kinds(report, "url-source")} == {"gh", "url", "loc"}
    assert one(report, "malicious", package="express")["version"] is None     # every version is named


def test_package_json_with_a_lockfile_is_pinned_by_it(tmp_path):
    write(tmp_path, "package.json", {"dependencies": {"express": "^4.18.0", "gh": "git+https://github.com/u/r.git"}})
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {}})
    report = run(tmp_path)
    assert not kinds(report, "unpinned") and not kinds(report, "no-lockfile")
    assert one(report, "url-source", package="gh")
    assert report["files"] == ["package-lock.json", "package.json"]


def test_a_lockfile_above_covers_a_workspace_package(tmp_path):
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {}})
    write(tmp_path, "packages/web/package.json", {"dependencies": {"express": "^4"}})
    assert not kinds(run(tmp_path), "unpinned")


PNPM_V9 = """lockfileVersion: '9.0'

importers:
  .:
    dependencies:
      left-pad:
        specifier: 1.3.0
        version: 1.3.0

packages:

  left-pad@1.3.0:
    resolution: {integrity: sha512-abc}

  '@scope/pkg@2.0.0(react@18.0.0)':
    resolution: {integrity: sha512-def}
    requiresBuild: true

  noint@1.0.0:
    resolution: {tarball: https://example.com/noint-1.0.0.tgz}

  foo@https://codeload.github.com/u/foo/tar.gz/abcdef:
    resolution: {tarball: https://codeload.github.com/u/foo/tar.gz/abcdef}
    version: 1.0.0

snapshots:

  left-pad@1.3.0: {}
"""


def test_pnpm_lock_v9(tmp_path):
    write(tmp_path, "pnpm-lock.yaml", PNPM_V9)
    report = run(tmp_path, lookup=malicious(("npm:left-pad@1.3.0", "MAL-4")))
    assert one(report, "malicious", package="left-pad")["file"] == "pnpm-lock.yaml"
    assert one(report, "install-script", package="@scope/pkg")["version"] == "2.0.0"
    assert one(report, "url-source", package="foo")
    assert report["packages"]["npm"] == 4


def test_pnpm_lock_v5_keys(tmp_path):
    write(tmp_path, "pnpm-lock.yaml", """lockfileVersion: 5.4

packages:

  /left-pad/1.3.0:
    resolution: {integrity: sha512-abc}
    dev: false

  /@scope/pkg/2.0.0_react@18.0.0:
    resolution: {integrity: sha512-def}
    requiresBuild: true
    dev: false
""")
    report = run(tmp_path, lookup=malicious(("npm:@scope/pkg@2.0.0", "MAL-5")))
    assert one(report, "malicious", package="@scope/pkg")["version"] == "2.0.0"
    assert report["packages"]["npm"] == 2


YARN_V1 = '''# yarn lockfile v1


"@scope/pkg@^1.0.0", "@scope/pkg@^1.1.0":
  version "1.1.0"
  resolved "https://registry.yarnpkg.com/@scope/pkg/-/pkg-1.1.0.tgz#abc"
  integrity sha512-abc

left-pad@^1.3.0:
  version "1.3.0"
  resolved "https://registry.yarnpkg.com/left-pad/-/left-pad-1.3.0.tgz#abc"

fromgit@user/fromgit#master:
  version "1.0.0"
  resolved "https://codeload.github.com/user/fromgit/tar.gz/abc"
'''


def test_yarn_lock_v1(tmp_path):
    write(tmp_path, "yarn.lock", YARN_V1)
    report = run(tmp_path, lookup=malicious(("npm:left-pad@1.3.0", "MAL-6")))
    assert one(report, "malicious", package="left-pad")["line"] == 9
    assert one(report, "no-integrity", package="left-pad")
    assert one(report, "url-source", package="fromgit")
    assert report["packages"]["npm"] == 3


YARN_BERRY = '''# This file is generated by running "yarn install" inside your project.

__metadata:
  version: 6
  cacheKey: 8

"left-pad@npm:^1.3.0":
  version: 1.3.0
  resolution: "left-pad@npm:1.3.0"
  checksum: abc
  languageName: node
  linkType: hard

"nocheck@npm:^1.0.0":
  version: 1.0.0
  resolution: "nocheck@npm:1.0.0"
  languageName: node
  linkType: hard

"fromgit@https://github.com/u/fromgit.git#commit=abc":
  version: 1.0.0
  resolution: "fromgit@https://github.com/u/fromgit.git#commit=abc"
  checksum: abc
  languageName: node
  linkType: hard

"app@workspace:.":
  version: 0.0.0-use.local
  resolution: "app@workspace:."
  languageName: unknown
  linkType: soft
'''


def test_yarn_lock_berry(tmp_path):
    write(tmp_path, "yarn.lock", YARN_BERRY)
    report = run(tmp_path, lookup=malicious(("npm:left-pad@1.3.0", "MAL-7")))
    assert one(report, "malicious", package="left-pad")
    assert one(report, "no-integrity", package="nocheck")
    assert one(report, "url-source", package="fromgit")
    assert report["packages"]["npm"] == 3          # the workspace is none


# --- PyPI ---------------------------------------------------------------------------------------------------------

def test_requirements_pinned_unpinned_and_urls(tmp_path):
    write(tmp_path, "requirements.txt", """# a comment
requests==2.32.0 --hash=sha256:aaa --hash=sha256:bbb
Flask_Login>=0.6  # a range
numpy
rich[extras]==13.0.0 ; python_version >= "3.9"
mypkg @ https://example.com/mypkg-1.0.tar.gz
git+https://github.com/u/r.git#egg=r
-e ../outside
-e ./inside
./vendor/wheel.whl
-r base.txt
--index-url https://pypi.org/simple
""")
    write(tmp_path, "base.txt", "urllib3==2.0.0\nbad-pkg==0.1\n")
    report = run(tmp_path, lookup=malicious(("pypi:bad-pkg@0.1", "MAL-8"), ("pypi:flask-login", "MAL-88")))
    assert report["files"] == ["base.txt", "requirements.txt"]
    assert {f["package"] for f in kinds(report, "unpinned")} == {"flask-login", "numpy"}
    assert one(report, "malicious", package="bad-pkg")["file"] == "base.txt"
    assert one(report, "malicious", package="flask-login")["version"] is None
    urls = {f["package"] for f in kinds(report, "url-source")}
    assert {"mypkg", "r", "../outside"} <= urls
    assert not urls & {"./inside", "inside", "./vendor/wheel.whl"}


def test_requirements_hashes_mode_notes_pins_without_a_hash(tmp_path):
    write(tmp_path, "requirements.txt", "requests==2.32.0 \\\n    --hash=sha256:aaa\nurllib3==2.0.0\n")
    report = run(tmp_path)
    assert [f["package"] for f in kinds(report, "no-integrity")] == ["urllib3"]
    write(tmp_path, "requirements.txt", "requests==2.32.0\nurllib3==2.0.0\n")
    assert not kinds(run(tmp_path), "no-integrity")


def test_requirements_include_outside_the_folder_is_not_read(tmp_path):
    outer = tmp_path / "outer"
    project = outer / "project"
    write(outer, "secret.txt", "evil==1.0\n")
    write(project, "requirements.txt", "-r ../secret.txt\n-r requirements.txt\nrequests==1.0\n")
    report = run(project, lookup=malicious(("pypi:evil", "MAL-9")))
    assert not kinds(report, "malicious")
    assert any("secret.txt" in n and "outside" in n for n in report["notes"])
    assert report["files"] == ["requirements.txt"]


def test_requirements_files_in_a_requirements_folder_and_by_name(tmp_path):
    write(tmp_path, "requirements-dev.txt", "pytest==8.0.0\n")
    write(tmp_path, "requirements/base.txt", "django==5.0\n")
    write(tmp_path, "notes.txt", "not==a-requirements-file\n")
    report = run(tmp_path)
    assert report["files"] == ["requirements-dev.txt", "requirements/base.txt"]
    assert report["packages"]["pypi"] == 2


@NEEDS_TOMLLIB
def test_poetry_lock(tmp_path):
    write(tmp_path, "poetry.lock", '''# This file is automatically @generated by Poetry
[[package]]
name = "Requests"
version = "2.32.0"
description = ""
files = [
    {file = "requests-2.32.0.tar.gz", hash = "sha256:abc"},
]

[[package]]
name = "nohash"
version = "1.0"
files = []

[[package]]
name = "fromgit"
version = "1.0"

[package.source]
type = "git"
url = "https://github.com/u/fromgit.git"
reference = "main"

[[package]]
name = "localpkg"
version = "1.0"

[package.source]
type = "directory"
url = "../localpkg"
''')
    report = run(tmp_path, lookup=malicious(("pypi:requests@2.32.0", "MAL-10")))
    assert one(report, "malicious", package="requests")
    assert one(report, "no-integrity", package="nohash")
    assert one(report, "url-source", package="fromgit") and one(report, "url-source", package="localpkg")
    assert report["packages"]["pypi"] == 4


@NEEDS_TOMLLIB
def test_uv_lock(tmp_path):
    write(tmp_path, "uv.lock", '''version = 1

[[package]]
name = "requests"
version = "2.32.0"
source = { registry = "https://pypi.org/simple" }
sdist = { url = "https://files.pythonhosted.org/x.tar.gz", hash = "sha256:abc", size = 1 }

[[package]]
name = "nohash"
version = "1.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "fromgit"
version = "1.0"
source = { git = "https://github.com/u/fromgit.git?rev=abc#abc" }

[[package]]
name = "app"
version = "0.1.0"
source = { editable = "." }
''')
    report = run(tmp_path, lookup=malicious(("pypi:requests@2.32.0", "MAL-11")))
    assert one(report, "malicious", package="requests")
    assert one(report, "no-integrity", package="nohash")
    assert one(report, "url-source", package="fromgit")
    assert not [f for f in report["findings"] if f["package"] == "app"]
    assert report["packages"]["pypi"] == 3


def test_pipfile_lock(tmp_path):
    write(tmp_path, "Pipfile.lock", {
        "_meta": {}, "default": {
            "requests": {"version": "==2.32.0", "hashes": ["sha256:abc"]},
            "nohash": {"version": "==1.0"},
            "fromgit": {"git": "https://github.com/u/fromgit.git", "ref": "abc"},
            "loc": {"path": "../loc"}},
        "develop": {"pytest": {"version": "==8.0.0", "hashes": ["sha256:abc"]}}})
    report = run(tmp_path, lookup=malicious(("pypi:pytest@8.0.0", "MAL-12")))
    assert one(report, "malicious", package="pytest")
    assert one(report, "no-integrity", package="nohash")
    assert one(report, "url-source", package="fromgit") and one(report, "url-source", package="loc")


@NEEDS_TOMLLIB
def test_pyproject_dependencies(tmp_path):
    write(tmp_path, "pyproject.toml", '''[project]
name = "app"
dependencies = ["requests>=2", "pinned==1.0", "fromurl @ https://example.com/x.whl"]

[project.optional-dependencies]
dev = ["pytest"]
''')
    report = run(tmp_path)
    assert {f["package"] for f in kinds(report, "unpinned")} == {"requests", "pytest"}
    assert one(report, "url-source", package="fromurl")
    assert one(report, "no-lockfile")
    write(tmp_path, "uv.lock", "version = 1\n")
    again = run(tmp_path)
    assert not kinds(again, "unpinned") and not kinds(again, "no-lockfile")


def test_pyproject_without_tomllib_is_skipped_with_a_note(tmp_path, monkeypatch):
    write(tmp_path, "pyproject.toml", '[project]\ndependencies = ["requests"]\n')
    write(tmp_path, "poetry.lock", '[[package]]\nname = "x"\nversion = "1"\n')
    monkeypatch.setattr(sc, "tomllib", None)
    report = run(tmp_path)
    assert not report["findings"] and report["files"] == []
    assert any("tomllib" in n and "pyproject.toml" in n and "poetry.lock" in n for n in report["notes"])


# --- crates and Go ------------------------------------------------------------------------------------------------

CARGO_LOCK = '''# This file is automatically @generated by Cargo.
version = 3

[[package]]
name = "serde"
version = "1.0.200"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "abc"

[[package]]
name = "nosum"
version = "0.1.0"
source = "registry+https://github.com/rust-lang/crates.io-index"

[[package]]
name = "fromgit"
version = "0.2.0"
source = "git+https://github.com/u/fromgit?rev=abc#abc"

[[package]]
name = "app"
version = "0.1.0"
dependencies = [
 "serde",
]
'''


def test_cargo_lock(tmp_path):
    write(tmp_path, "Cargo.lock", CARGO_LOCK)
    report = run(tmp_path, lookup=malicious(("crates:serde@1.0.200", "MAL-13")))
    assert one(report, "malicious", package="serde")["line"] == 4
    assert one(report, "no-integrity", package="nosum")
    assert one(report, "url-source", package="fromgit")
    assert report["packages"]["crates"] == 3


def test_go_mod_and_sum(tmp_path):
    write(tmp_path, "go.mod", '''module example.com/app

go 1.22

require (
	github.com/evil/Mod v1.0.1
	github.com/x/y v1.2.3 // indirect
	github.com/nosum/pkg v0.1.0
)

require github.com/single/line v2.0.0+incompatible

replace github.com/x/y => ../local/y
replace github.com/a/b => ./third_party/b
replace github.com/c/d => github.com/c/d-fork v1.0.0
''')
    write(tmp_path, "go.sum", """github.com/evil/Mod v1.0.1 h1:abc=
github.com/evil/Mod v1.0.1/go.mod h1:abc=
github.com/x/y v1.2.3 h1:abc=
github.com/single/line v2.0.0+incompatible h1:abc=
""")
    report = run(tmp_path, lookup=malicious(("go:github.com/evil/Mod@v1.0.1", "MAL-14")))
    assert one(report, "malicious", package="github.com/evil/Mod")["version"] == "v1.0.1"
    assert one(report, "no-integrity", package="github.com/nosum/pkg")
    assert one(report, "url-source", package="github.com/x/y")
    assert not [f for f in kinds(report, "url-source") if f["package"] == "github.com/a/b"]
    assert report["packages"]["go"] == 4


def test_go_sum_alone(tmp_path):
    write(tmp_path, "go.sum", "github.com/evil/Mod v1.0.1 h1:abc=\ngithub.com/evil/Mod v1.0.1/go.mod h1:abc=\n")
    report = run(tmp_path, lookup=malicious(("go:github.com/evil/Mod@v1.0.1", "MAL-14")))
    assert len(kinds(report, "malicious")) == 1 and report["packages"]["go"] == 1


# --- GitHub Actions -----------------------------------------------------------------------------------------------

WORKFLOW = f"""name: ci
on:
  pull_request_target:
    branches: [main]
permissions: write-all
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          ref: ${{{{ github.event.pull_request.head.sha }}}}
      - uses: actions/setup-node@{SHA}  # v4
      - uses: ./.github/actions/local
      - uses: docker://alpine@sha256:{"b" * 64}
      - uses: docker://alpine:3.19
      - uses: "owner/repo/sub@main"
      # - uses: commented/out@v1
      - run: curl -fsSL https://example.com/install.sh | sh
      - run: |
          wget -qO- https://example.com/x | sudo bash
          echo fine
"""


def test_workflow_findings(tmp_path):
    write(tmp_path, ".github/workflows/ci.yml", WORKFLOW)
    report = run(tmp_path)
    assert report["files"] == [".github/workflows/ci.yml"]
    unpinned = {f["package"] for f in kinds(report, "ci-unpinned")}
    assert unpinned == {"actions/checkout@v4", "docker://alpine:3.19", "owner/repo/sub@main"}
    assert all(f["severity"] == "warn" and f["ecosystem"] == "github-actions" for f in kinds(report, "ci-unpinned"))
    assert [f["line"] for f in kinds(report, "ci-pipe-to-shell")] == [19, 21]
    assert all(f["severity"] == "warn" for f in kinds(report, "ci-pipe-to-shell"))
    assert one(report, "ci-pr-target-checkout")["severity"] == "block"
    assert one(report, "ci-pr-target-checkout")["line"] == 12
    assert one(report, "ci-write-all")["severity"] == "note"
    assert report["packages"]["github-actions"] == 5      # the actions it uses (a local one is none)


def test_a_pull_request_target_workflow_without_a_head_checkout_is_fine(tmp_path):
    write(tmp_path, ".github/workflows/label.yaml", f"""on: pull_request_target
jobs:
  label:
    steps:
      - uses: actions/labeler@{SHA}
""")
    report = run(tmp_path)
    assert not report["findings"]


# --- the offline copy, limits, the walk ---------------------------------------------------------------------------

def test_a_missing_or_old_copy_of_the_malicious_packages_is_said(tmp_path):
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {}})
    missing = run(tmp_path, status={"present": False, "problem": None})
    assert "sandbox-ai packages update" in one(missing, "offline-copy")["fix"]
    assert one(missing, "offline-copy")["severity"] == "note"
    old = run(tmp_path, status={**OK_STATUS, "stale": True, "age_days": 40})
    assert "40 days" in one(old, "offline-copy")["why"]
    broken = run(tmp_path, status={**OK_STATUS, "problem": "missing: npm.list"})
    assert "missing: npm.list" in one(broken, "offline-copy")["why"]
    assert not kinds(run(tmp_path), "offline-copy")


def test_the_walk_skips_dependency_folders_and_git(tmp_path):
    write(tmp_path, "node_modules/x/package-lock.json", LOCK_V3)
    write(tmp_path, ".git/package-lock.json", LOCK_V3)
    write(tmp_path, ".venv/requirements.txt", "evil==1\n")
    write(tmp_path, "sub/dir/requirements.txt", "evil==1\n")
    assert run(tmp_path)["files"] == ["sub/dir/requirements.txt"]


def test_bounds_on_file_size_file_count_and_findings(tmp_path, monkeypatch):
    write(tmp_path, "requirements.txt", "evil==1\n" + "x" * 200)
    monkeypatch.setattr(sc, "FILE_LIMIT", 100)
    report = run(tmp_path)
    assert report["files"] == [] and any("requirements.txt" in n and "larger" in n for n in report["notes"])
    monkeypatch.setattr(sc, "FILE_LIMIT", 1 << 20)
    for number in range(5):
        write(tmp_path, f"d{number}/requirements.txt", "evil==1\n")
    monkeypatch.setattr(sc, "FILES_LIMIT", 3)
    report = run(tmp_path)
    assert len(report["files"]) == 3 and any("3 files" in n for n in report["notes"])
    monkeypatch.setattr(sc, "FILES_LIMIT", 500)
    monkeypatch.setattr(sc, "FINDINGS_LIMIT", 2)
    write(tmp_path, "many/requirements.txt", "\n".join(f"p{n}" for n in range(10)))
    report = run(tmp_path)
    assert len(report["findings"]) == 2 and any("more findings" in n for n in report["notes"])
    assert sum(report["summary"].values()) > 2


def test_symlinked_files_are_not_followed(tmp_path):
    outside = tmp_path / "outside"
    write(outside, "requirements.txt", "evil==1\n")
    project = tmp_path / "project"
    project.mkdir()
    os.symlink(outside / "requirements.txt", project / "requirements.txt")
    os.symlink(outside, project / "linked")
    assert run(project)["files"] == []


def test_the_text_read_in_all_is_bounded_not_only_each_file(tmp_path, monkeypatch):
    """Review 3: 500 files of 32 MiB each were 16 GiB of text kept in memory (a hostile project: sparse files)."""
    for number in range(6):
        write(tmp_path, f"d{number}/requirements.txt", "evil==1\n" + "# " + "x" * 100 + "\n")
    monkeypatch.setattr(sc, "TOTAL_LIMIT", 300)
    report = run(tmp_path)
    assert 0 < len(report["files"]) < 6 and any("bytes: the rest of the folder was not read" in n for n in report["notes"])


def test_a_file_swapped_for_a_link_or_a_pipe_after_the_look_is_not_opened(tmp_path):
    """The look (lstat) and the open were two steps: a link or a pipe put in between was followed or blocked forever."""
    write(tmp_path / "outside", "requirements.txt", "evil==1\n")
    os.symlink(tmp_path / "outside" / "requirements.txt", tmp_path / "requirements.txt")
    scan = sc.Scan(tmp_path)
    real_lstat = os.lstat
    os.lstat = lambda path, *a, **k: os.stat(path) if str(path).endswith("requirements.txt") else real_lstat(path)
    try:  # (the look sees a regular file: the open must still refuse the link)
        assert scan.read(str(tmp_path / "requirements.txt")) is None
    finally:
        os.lstat = real_lstat
    fifo = tmp_path / "fifo" / "requirements.txt"
    fifo.parent.mkdir()
    os.mkfifo(fifo)
    os.lstat = lambda path, *a, **k: os.stat(tmp_path / "outside" / "requirements.txt") \
        if str(path) == str(fifo) else real_lstat(path)
    try:
        started = time.monotonic()
        assert sc.Scan(tmp_path).read(str(fifo)) is None and time.monotonic() - started < 5
    finally:
        os.lstat = real_lstat


def test_a_finding_of_the_listing_has_bounded_fields_and_no_password_of_a_url(tmp_path):
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {
        "": {"name": "app"},
        "node_modules/leaky": {"version": "1.0.0", "resolved": "https://" + "user:" + "s3cret-token" + "@files.example/leaky-1.0.0.tgz"}}})
    write(tmp_path, ".github/workflows/ci.yml", "jobs:\n  a:\n    steps:\n      - uses: " + "x" * 50000 + "\n")
    report = run(tmp_path)
    assert "s3cret-token" not in json.dumps(report) and "files.example" in json.dumps(report)
    assert all(len(f["package"]) <= 300 and len(f["why"]) <= 2000 and len(f["fix"]) <= 2000 for f in report["findings"])


def test_a_workflow_line_of_a_million_marks_does_not_hold_the_check_for_minutes(tmp_path):
    write(tmp_path, ".github/workflows/ci.yml", "on: pull_request_target\n" + "ref: " * 120000 + "\n")
    started = time.monotonic()
    run(tmp_path)
    assert time.monotonic() - started < 10


def test_a_folder_that_is_not_one(tmp_path):
    with pytest.raises(ValueError, match="not a folder"):
        run(tmp_path / "missing")


def test_findings_are_sorted_by_severity_and_numbered(tmp_path):
    write(tmp_path, "package-lock.json", LOCK_V3)
    report = run(tmp_path, lookup=malicious(("npm:left-pad@1.3.0", "MAL-1")))
    order = [f["severity"] for f in report["findings"]]
    assert order == sorted(order, key=("block", "warn", "note").index)
    assert [f["id"] for f in report["findings"]] == [f"SC{n:03d}" for n in range(1, len(order) + 1)]
    assert report["summary"] == {s: order.count(s) for s in ("block", "warn", "note")}


def test_the_real_lookup_reads_the_offline_lists(tmp_path):
    copy = tmp_path / "copy"
    copy.mkdir()
    (copy / "npm.list").write_bytes(b"evil\tMAL-1\t0.0.1,0.0.2\nwholly-bad\tMAL-2\t*\n")
    project = tmp_path / "project"
    write(project, "package-lock.json", {"lockfileVersion": 3, "packages": {
        "node_modules/evil": registry_entry("evil", "0.0.2"),
        "node_modules/wholly-bad": registry_entry("wholly-bad", "9.9.9"),
        "node_modules/evil-ok": registry_entry("evil-ok", "0.0.3"),
        "node_modules/evil-old": registry_entry("evil", "0.0.3")}})
    report = sc.check(project, copy=copy)
    assert sorted(f["package"] for f in kinds(report, "malicious")) == ["evil", "wholly-bad"]
    assert "MAL-2" in one(report, "malicious", package="wholly-bad")["why"]
    assert kinds(report, "offline-copy")           # no manifest in the copy folder: said


# --- --online -----------------------------------------------------------------------------------------------------

def online_tree(root):
    write(root, "package-lock.json", {"lockfileVersion": 3, "packages": {
        "node_modules/left-pad": registry_entry("left-pad", "1.3.0"),
        "node_modules/fresh": registry_entry("fresh", "2.0.0"),
        "node_modules/ghost": registry_entry("ghost", "1.0.0"),
        "node_modules/internal": {"version": "1.0.0", "resolved": "https://npm.corp.example/internal/-/internal-1.0.0.tgz",
                                  "integrity": "x"}}})
    write(root, "requirements.txt", "requests==2.32.0\n")


NOW = 1_800_000_000


def iso(days_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - days_ago * 86400))


class Fetcher:
    def __init__(self, osv=None, vulns=None):
        self.calls = []
        self.osv = osv or {}
        self.vulns = vulns or {}

    def __call__(self, url, body=None):
        self.calls.append((url, body))
        if url == "https://api.osv.dev/v1/querybatch":
            results = []
            for query in body["queries"]:
                key = (query["package"]["ecosystem"], query["package"]["name"], query["version"])
                results.append({"vulns": [{"id": i} for i in self.osv.get(key, [])]})
            return {"results": results}
        if url.startswith("https://api.osv.dev/v1/vulns/"):
            return self.vulns[url.rsplit("/", 1)[1]]
        if url == f"{REGISTRY}/left-pad":
            return {"time": {"1.3.0": iso(900)}}
        if url == f"{REGISTRY}/fresh":
            return {"time": {"2.0.0": iso(3)}}
        if url == f"{REGISTRY}/ghost":
            raise sc.NotFound(url)
        if url == "https://pypi.org/pypi/requests/2.32.0/json":
            return {"urls": [{"upload_time_iso_8601": iso(100)}]}
        raise AssertionError(f"unexpected request {url}")


def test_online_young_new_and_vulnerable(tmp_path):
    online_tree(tmp_path)
    fetcher = Fetcher(osv={("npm", "left-pad", "1.3.0"): ["GHSA-1111-2222-3333", "GHSA-4444-5555-6666"],
                           ("npm", "fresh", "2.0.0"): ["MAL-2026-77"]},
                      vulns={"GHSA-1111-2222-3333": {"id": "GHSA-1111-2222-3333", "summary": "bad",
                                                     "database_specific": {"severity": "CRITICAL"}},
                             "GHSA-4444-5555-6666": {"id": "GHSA-4444-5555-6666", "summary": "meh",
                                                     "database_specific": {"severity": "LOW"}},
                             "MAL-2026-77": {"id": "MAL-2026-77", "summary": "Malicious code in fresh"}})
    report = run(tmp_path, online=True, fetcher=fetcher, now=NOW, min_age_days=14)
    assert report["online"] is True
    young = one(report, "young", package="fresh")
    assert young["severity"] == "warn" and "3 days" in young["why"] and "14" in young["why"]
    assert one(report, "new", package="ghost")["severity"] == "warn"
    assert sorted(f["severity"] for f in kinds(report, "vulnerable") if f["package"] == "left-pad") == ["block", "warn"]
    assert one(report, "malicious", package="fresh")["severity"] == "block"      # an advisory MAL-... online
    assert not [f for f in report["findings"] if f["package"] == "requests"]
    urls = [url for url, _ in fetcher.calls]
    assert not any("internal" in url for url in urls)
    assert not any("internal" in json.dumps(body) for _, body in fetcher.calls if body)
    assert any("private" in n and "not sent" in n for n in report["notes"])


def test_online_failures_are_notes(tmp_path):
    online_tree(tmp_path)

    def broken(url, body=None):
        raise OSError("no route to host")
    report = run(tmp_path, online=True, fetcher=broken, now=NOW)
    assert not kinds(report, "young") and any("no route to host" in n for n in report["notes"])


def test_online_other_registries(tmp_path):
    write(tmp_path, "Cargo.lock", CARGO_LOCK.split("[[package]]\nname = \"nosum\"")[0])
    write(tmp_path, "go.mod", "module m\n\nrequire github.com/Mixed/Case v1.0.0\n")
    seen = []

    def fetcher(url, body=None):
        seen.append(url)
        if "osv.dev" in url:
            return {"results": [{} for _ in body["queries"]]}
        if url == "https://crates.io/api/v1/crates/serde/1.0.200":
            return {"version": {"created_at": iso(2)}}
        if url == "https://proxy.golang.org/github.com/!mixed/!case/@v/v1.0.0.info":
            return {"Version": "v1.0.0", "Time": iso(500)}
        raise AssertionError(url)
    report = run(tmp_path, online=True, fetcher=fetcher, now=NOW)
    assert one(report, "young", package="serde")
    assert not kinds(report, "new")


def test_offline_never_touches_the_network(tmp_path, monkeypatch):
    online_tree(tmp_path)

    def refuse(*args, **kwargs):
        raise AssertionError("the network was used")
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    report = run(tmp_path)
    assert report["online"] is False and not kinds(report, "young")


def test_the_default_fetcher_uses_urllib_with_a_timeout(monkeypatch):
    seen = {}

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake(request, timeout=None):
        seen.update(url=request.full_url, timeout=timeout, data=request.data, method=request.get_method(),
                    agent=request.get_header("User-agent"))
        if request.full_url.endswith("/missing"):
            raise urllib.error.HTTPError(request.full_url, 404, "no", {}, None)
        return Answer(b'{"ok": true}')
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    assert sc.fetch_json(f"{REGISTRY}/x") == {"ok": True}
    assert seen["timeout"] and seen["method"] == "GET" and "sandbox-ai" in seen["agent"]
    assert sc.fetch_json("https://api.osv.dev/v1/querybatch", {"queries": []}) == {"ok": True}
    assert seen["method"] == "POST" and json.loads(seen["data"]) == {"queries": []}
    with pytest.raises(sc.NotFound):
        sc.fetch_json(f"{REGISTRY}/missing")


# --- the command --------------------------------------------------------------------------------------------------

def command(argv, monkeypatch, lookup=nothing, **more):
    lines = []
    monkeypatch.setattr(sc, "default_lookup", lambda copy=None: lookup)
    monkeypatch.setattr(sc, "offline_status", lambda copy=None: OK_STATUS)
    code = sc.main(["check", *argv], out=lines.append, **more)
    return code, "\n".join(lines)


def test_json_output_and_exit_status(tmp_path, monkeypatch, capsys):
    write(tmp_path, "package-lock.json", LOCK_V3)
    code, text = command([str(tmp_path), "--json"], monkeypatch, lookup=malicious(("npm:left-pad@1.3.0", "MAL-1")))
    assert code == 1
    data = json.loads(text)
    assert list(data) == ["version", "directory", "checked", "online", "files", "packages", "findings", "summary",
                          "notes"]
    assert data["version"] == 1 and data["directory"] == str(tmp_path.resolve()) and data["online"] is False
    assert data["checked"].endswith("Z") and data["summary"]["block"] == 1
    assert capsys.readouterr().out == ""


def test_fail_on(tmp_path, monkeypatch):
    write(tmp_path, "requirements.txt", "numpy\n")                   # one warn, no block
    assert command([str(tmp_path)], monkeypatch)[0] == 0
    assert command([str(tmp_path), "--fail-on", "warn"], monkeypatch)[0] == 1
    assert command([str(tmp_path), "--fail-on", "never"], monkeypatch, lookup=malicious(("pypi:numpy", "MAL-1")))[0] == 0
    assert command([str(tmp_path), "--fail-on", "block"], monkeypatch, lookup=malicious(("pypi:numpy", "MAL-1")))[0] == 1


def test_the_default_folder_is_the_current_one(tmp_path, monkeypatch):
    write(tmp_path, "requirements.txt", "numpy==1.0\n")
    monkeypatch.chdir(tmp_path)
    code, text = command(["--json"], monkeypatch)
    assert code == 0 and json.loads(text)["directory"] == str(tmp_path.resolve())


def test_usage_errors_exit_2(tmp_path, monkeypatch, capsys):
    assert command([str(tmp_path / "missing")], monkeypatch)[0] == 2
    assert "not a folder" in capsys.readouterr().err
    for argv in (["check", "--fail-on", "sometimes"], ["check", "a", "b"], ["bogus"]):
        with pytest.raises(SystemExit) as exc:
            sc.main(argv, out=lambda line: None)
        assert exc.value.code == 2
    assert sc.main([], out=lambda line: None) == 2


def test_the_text_output_groups_by_severity_and_prints_untrusted_text_safely(tmp_path, monkeypatch):
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {
        "node_modules/ev\u202eil\x1b[31m": registry_entry("x", "1.0.0"),
        "node_modules/plain": {"version": "1.0.0", "resolved": "git+https://example.com/p.git#abc"}}})
    code, text = command([str(tmp_path)], monkeypatch, lookup=lambda e, n, v: ["MAL-1"] if n.startswith("ev") else [])
    assert code == 1
    assert "\x1b" not in text and "\u202e" not in text
    assert text.index("BLOCK") < text.index("WARN") and "malicious" in text and "url-source" in text
    assert text.rstrip().splitlines()[-1].startswith("supply-chain: 1 block, 1 warn")
    assert "MAL-1" in text


def test_a_clean_folder(tmp_path, monkeypatch):
    write(tmp_path, "requirements.txt", "requests==2.32.0\n")
    code, text = command([str(tmp_path)], monkeypatch)
    assert code == 0 and "no findings" in text and "0 block, 0 warn, 0 note" in text


def test_a_folder_without_dependency_files_says_so(tmp_path, monkeypatch):
    code, text = command([str(tmp_path)], monkeypatch)
    assert code == 0 and "no dependency files" in text


def test_online_says_what_it_sends_before_it_sends(tmp_path, monkeypatch):
    online_tree(tmp_path)
    order, lines = [], []
    inner = Fetcher()

    def fetcher(url, body=None):
        order.append("fetch")
        return inner(url, body)

    def out(line):
        order.append("say")
        lines.append(line)
    monkeypatch.setattr(sc, "default_lookup", lambda copy=None: nothing)
    monkeypatch.setattr(sc, "offline_status", lambda copy=None: OK_STATUS)
    sc.main(["check", str(tmp_path), "--online"], out=out, fetcher=fetcher)
    said = "\n".join(lines)
    assert "package names and versions" in said and "osv.dev" in said and "registry.npmjs.org" in said
    notice = next(i for i, line in enumerate(lines) if "package names and versions" in line)
    assert order[:notice + 1].count("fetch") == 0 and "fetch" in order
    lines.clear()
    sc.main(["check", str(tmp_path), "--online", "--json"], out=lines.append, fetcher=Fetcher())
    json.loads("\n".join(lines))                  # JSON mode: stdout stays one JSON document


def test_the_command_runs_through_the_dispatcher(tmp_path):
    write(tmp_path, "requirements.txt", "numpy\n")
    env = {**os.environ, "NO_COLOR": "1", "XDG_DATA_HOME": str(tmp_path / "data")}
    result = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "supply-chain", "check",
                             str(tmp_path), "--json"], capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["summary"]["warn"] == 1 and any(f["kind"] == "offline-copy" for f in data["findings"])


def test_help_names_the_options():
    result = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/main.py"), "supply-chain", "check", "--help"],
                            capture_output=True, text=True, env={**os.environ, "NO_COLOR": "1"}, timeout=120)
    assert result.returncode == 0
    for word in ("--json", "--online", "--fail-on", "osv.dev"):
        assert word in result.stdout, word


def test_the_command_is_listed_documented_and_released():
    main = importlib.util.spec_from_file_location("sandbox_main_for_supply_chain", ROOT / "sandbox/main.py")
    loaded = importlib.util.module_from_spec(main)
    main.loader.exec_module(loaded)
    assert loaded.PYTHON_COMMANDS["supply-chain"] == ("supply_chain.py",)
    assert "supply-chain" in [word for _, entries in loaded.HELP for name, _ in entries for word in name.split(", ")]
    for name, heading in (("README.md", "### Supply chain check"), ("README_DE.md", "### Lieferketten-Prüfung")):
        text = docs(name)
        assert heading in text and text.count("sandbox-ai supply-chain check [") >= 2, name
    assert "supply-chain" in (ROOT / "docs/releases/v0.2.71.md").read_text()


def test_the_offline_lookup_reads_version_ranges_and_names_datadogs_entries(tmp_path):
    """Review O6 (2026-12-25): the copy's format 2 has ranges (">=1.95.6 <1.95.8") and entries of Datadog's dataset;
    the check reads both - a version outside the range is not on the list."""
    (tmp_path / "npm.list").write_bytes(b"@solana/web3.js\tMAL-2024-1\t>=1.95.6 <1.95.8\n"
                                        b"dd-only\tDATADOG\t*\nleft-pad\tMAL-2025-2\t1.3.1\n")
    lookup = sc.default_lookup(tmp_path)
    assert lookup("npm", "@solana/web3.js", "1.95.7") == ["MAL-2024-1"]
    assert lookup("npm", "@solana/web3.js", "1.98.0") == [] and lookup("npm", "@solana/web3.js", "1.95.8") == []
    assert lookup("npm", "@solana/web3.js", None) == []  # (no version: only what is malicious as a whole)
    assert lookup("npm", "left-pad", "1.3.1") == ["MAL-2025-2"] and lookup("npm", "left-pad", "1.3.0") == []
    assert lookup("npm", "dd-only", "0.0.1") == ["DATADOG"]
    deps = [sc.Dep("npm", "dd-only", "0.0.1", "package-lock.json", 3)]
    found = sc.dep_findings(sc.Scan(tmp_path) if hasattr(sc, "Scan") else None, deps, lookup)
    assert "Datadog's malicious-software-packages-dataset" in found[0]["why"] and "osv.dev" not in found[0]["why"]
