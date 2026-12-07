"""sandbox-ai supply-chain check on hostile input: the project it reads is untrusted (an agent or an attacker wrote
it). Nothing a file holds may hang the check (regex backtracking, quadratic loops, endless or huge files), read outside
the folder, crash it, or put terminal escapes into what it prints; and --online sends nothing private or malformed. A
hang is a failure here: the slow cases run the real command in a child with a timeout."""
import http.client
import importlib.util
import io
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_supply_chain_hostile_under_test", ROOT / "sandbox/supply_chain.py")
sc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sc)

OK_STATUS = {"present": True, "stale": False, "age_days": 1, "problem": None, "generated": "2026-12-04T00:00:00Z"}
SHA = "a" * 40
REGISTRY = "https://registry.npmjs.org"
ESC = "\x1b[31m"


def nothing(ecosystem, name, version):
    return []


def write(root, name, text):
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text, indent=2), errors="surrogateescape")
    return path


def run(root, **more):
    more.setdefault("lookup", nothing)
    more.setdefault("status", OK_STATUS)
    return sc.check(root, **more)


def kinds(report, kind):
    return [f for f in report["findings"] if f["kind"] == kind]


def command(root, tmp_path, seconds=30):
    """The real command on ROOT in a child that is killed after SECONDS: the report, or a failure for a hang."""
    env = {**os.environ, "NO_COLOR": "1", "XDG_DATA_HOME": str(tmp_path / "data")}
    try:
        result = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/supply_chain.py"), "check", str(root),
                                 "--json", "--fail-on", "never"], capture_output=True, text=True, env=env,
                                timeout=seconds)
    except subprocess.TimeoutExpired:
        pytest.fail(f"the check did not finish in {seconds} seconds")
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout)


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(key)
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


# --- nothing hangs --------------------------------------------------------------------------------------------------

def test_a_workflow_line_cannot_make_a_regex_backtrack(tmp_path):
    write(tmp_path, ".github/workflows/ci.yml",
          "on: pull_request_target\njobs:\n  a:\n    steps:\n      - run: " + "curl " * 400000 + "\n"
          "      - with:\n          ref: " + "ref: " * 400000 + "\n")
    command(tmp_path, tmp_path)


def test_a_pnpm_line_cannot_make_the_entry_regex_backtrack(tmp_path):
    write(tmp_path, "pnpm-lock.yaml", "lockfileVersion: '9.0'\npackages:\n  a:" + " " * 2000000 + "x\n"
          "  b" + ":" * 1000000 + "x\n  'c@1.0.0':\n    resolution: {integrity: sha512-x}\n")
    report = command(tmp_path, tmp_path)
    assert "pnpm-lock.yaml" in report["files"]


def test_a_directory_resolution_line_without_the_key_is_not_quadratic(tmp_path):
    write(tmp_path, "pnpm-lock.yaml", "lockfileVersion: '9.0'\npackages:\n  'c@1.0.0':\n    resolution: type: directory "
          + "x" * 3000000 + "\n")
    command(tmp_path, tmp_path)


def test_a_pyproject_with_very_many_dependencies_is_read_in_linear_time(tmp_path):
    pytest.importorskip("tomllib")
    lines = "".join(f'  "pkg{n}==1.0",\n' for n in range(150000))
    write(tmp_path, "pyproject.toml", "[project]\nname = 'x'\nversion = '1'\ndependencies = [\n" + lines + "]\n")
    command(tmp_path, tmp_path)


def test_a_requirements_file_of_millions_of_lines_is_bounded(tmp_path):
    write(tmp_path, "requirements.txt", "a\n" * 3000000)
    report = command(tmp_path, tmp_path)
    assert sum(report["packages"].values()) <= sc.PACKAGES_LIMIT


def test_many_continuation_lines_do_not_pile_up(tmp_path):
    write(tmp_path, "requirements.txt", "evil==1 \\\n" * 600000 + "\n")
    command(tmp_path, tmp_path)


def test_many_unreadable_files_make_a_bounded_number_of_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "FILE_LIMIT", 10)
    for number in range(20000):
        (tmp_path / f"requirements-{number}.txt").write_text("evil==1\nevil==2\n")
    report = run(tmp_path)
    assert len(report["notes"]) <= sc.NOTES_LIMIT + 1


def test_includes_of_endless_names_make_a_bounded_number_of_notes(tmp_path):
    write(tmp_path, "requirements.txt", "".join(f"-r missing{n}.txt\n" for n in range(30000)))
    report = run(tmp_path)
    assert len(report["notes"]) <= sc.NOTES_LIMIT + 1


def test_a_fifo_named_like_a_lockfile_is_not_opened(tmp_path):
    os.mkfifo(tmp_path / "package-lock.json")
    os.mkfifo(tmp_path / "requirements.txt")
    assert command(tmp_path, tmp_path, 20)["files"] == []


def test_the_files_read_have_a_total_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "TOTAL_LIMIT", 100)
    for number in range(10):
        write(tmp_path, f"d{number}/requirements.txt", "evil==1\n" + "#" * 40 + "\n")
    report = run(tmp_path)
    assert 1 <= len(report["files"]) <= 3 and any("bytes" in n for n in report["notes"])


def test_the_walk_stops_after_a_number_of_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "ENTRIES_LIMIT", 50)
    for number in range(200):
        (tmp_path / f"file{number}.txt").write_text("x")
    write(tmp_path, "zzz/requirements.txt", "evil==1\n")
    report = run(tmp_path)
    assert any("entries" in n for n in report["notes"])


def test_a_lockfile_read_is_not_kept_in_memory_beyond_small_files(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "CACHE_LIMIT", 10)
    write(tmp_path, "requirements.txt", "x" * 100)
    scan = sc.Scan(tmp_path)
    assert scan.read(str(tmp_path / "requirements.txt")) == "x" * 100
    assert not scan.texts


# --- nothing outside the folder -----------------------------------------------------------------------------------

def test_includes_never_leave_the_folder_or_follow_links(tmp_path):
    outside = tmp_path / "outside"
    write(outside, "secret.txt", "evil==1\n")
    project = tmp_path / "project"
    write(project, "requirements.txt", "-r ../outside/secret.txt\n-r " + str(outside / "secret.txt") + "\n"
          "-r link.txt\n-r linkdir/secret.txt\n--requirement=../outside/secret.txt\n")
    os.symlink(outside / "secret.txt", project / "link.txt")
    os.symlink(outside, project / "linkdir")
    report = run(project, lookup=lambda e, n, v: ["MAL-1"] if n == "evil" else [])
    assert report["summary"]["block"] == 0 and "outside" not in "".join(report["files"])


def test_a_nul_byte_in_a_path_is_not_a_crash(tmp_path):
    write(tmp_path, "requirements.txt", "-r a\x00b.txt\n-e ./x\x00y\nfoo @ file:///a\x00b\n")
    write(tmp_path, "package.json", {"dependencies": {"a": "file:../a\x00b", "b": "link:./x\x00"}})
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {
        "node_modules/a": {"link": True, "resolved": "../a\x00b"}}})
    write(tmp_path, "uv.lock", 'version = 1\n[[package]]\nname = "x"\nversion = "1"\nsource = { directory = "../a" }\n')
    report = run(tmp_path)
    assert report["findings"] is not None


def test_one_file_that_breaks_a_reader_does_not_stop_the_others(tmp_path, monkeypatch):
    def broken(scan, text, rel):
        raise KeyError("boom")
    monkeypatch.setitem(sc.HANDLERS, "Cargo.lock", broken)
    write(tmp_path, "Cargo.lock", "[[package]]\n")
    write(tmp_path, "requirements.txt", "numpy\n")
    report = run(tmp_path)
    assert "requirements.txt" in report["files"] and any("Cargo.lock" in n and "not read" in n for n in report["notes"])


def test_an_unreadable_folder_is_a_usage_error(tmp_path, monkeypatch):
    def refuse(path):
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(os, "scandir", refuse)
    with pytest.raises(ValueError, match="cannot be read"):
        run(tmp_path)


# --- terminal escapes and secrets in what is printed ---------------------------------------------------------------

def test_no_string_of_the_report_holds_a_control_character(tmp_path):
    evil = f"{ESC}evil\u202e"
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {
        f"node_modules/{evil}": {"version": "1.0.0", "resolved": f"https://x.example/{evil}.tgz", "hasInstallScript": True},
        "node_modules/a": {"version": f"1.0\x07", "resolved": "git+ssh://git@x/y.git"}}})
    write(tmp_path, f"requirements-{ESC}.txt", f"{evil}==1\nnumpy @ https://h/{evil}.tgz\n")
    write(tmp_path, ".github/workflows/ci.yml", f"jobs:\n  a:\n    steps:\n      - uses: o/{evil}@v1\n")
    write(tmp_path, f"{ESC}/Cargo.lock", f'[[package]]\nname = "{evil}"\nversion = "1"\nsource = "git+https://x"\n')
    report = run(tmp_path, lookup=lambda e, n, v: [f"MAL-{ESC}"])
    assert report["findings"]
    for text in strings(report):
        assert all(char.isprintable() for char in text), repr(text)


def test_credentials_in_a_url_are_not_repeated_in_the_report(tmp_path):
    login = "user:s3cr3t" + "-token" + chr(64)               # (built here: no credentials in a URL in this file)
    write(tmp_path, "requirements.txt", "git+https://" + login + "github.com/o/r.git#egg=foo\n"
          "bar @ https://" + login + "example.com/bar.tgz\n")
    write(tmp_path, "package.json", {"dependencies": {"c": "git+https://" + login + "github.com/o/c.git"}})
    report = run(tmp_path)
    assert report["findings"] and "s3cr3t" not in json.dumps(report)


# --- real formats: the cases a first reading got wrong ----------------------------------------------------------------

def test_npm_workspace_members_are_not_registry_packages(tmp_path):
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {
        "": {"name": "root", "workspaces": ["packages/*"]},
        "packages/app": {"name": "private-app", "version": "1.0.0", "dependencies": {"left-pad": "1.3.0"}},
        "node_modules/private-app": {"resolved": "packages/app", "link": True},
        "node_modules/left-pad": {"version": "1.3.0", "resolved": f"{REGISTRY}/left-pad/-/left-pad-1.3.0.tgz",
                                  "integrity": "sha512-x"}}})
    seen = []
    report = run(tmp_path, lookup=lambda e, n, v: seen.append(n) or [])
    assert seen == ["left-pad"] and not kinds(report, "no-integrity")


def test_npm_aliases_name_the_package_behind_them(tmp_path):
    write(tmp_path, "package-lock.json", {"lockfileVersion": 1, "dependencies": {
        "fancy": {"version": "npm:real-pkg@1.2.3", "resolved": f"{REGISTRY}/real-pkg/-/real-pkg-1.2.3.tgz",
                  "integrity": "sha512-x"}}})
    write(tmp_path, "yarn.lock", '# yarn lockfile v1\n\n"fancy@npm:real-two@^1.0.0":\n  version "1.2.4"\n'
          f'  resolved "{REGISTRY}/real-two/-/real-two-1.2.4.tgz#abc"\n  integrity sha512-x\n')
    seen = []
    report = run(tmp_path, lookup=lambda e, n, v: seen.append((n, v)) or [])
    assert ("real-pkg", "1.2.3") in seen and ("real-two", "1.2.4") in seen
    assert not kinds(report, "url-source")


def test_cargo_lock_version_1_checksums_are_in_metadata(tmp_path):
    write(tmp_path, "Cargo.lock", '[[package]]\nname = "serde"\nversion = "1.0.0"\n'
          'source = "registry+https://github.com/rust-lang/crates.io-index"\n\n[metadata]\n'
          '"checksum serde 1.0.0 (registry+https://github.com/rust-lang/crates.io-index)" = "abc"\n')
    assert not kinds(run(tmp_path), "no-integrity")


def test_old_poetry_locks_keep_their_hashes_in_metadata(tmp_path):
    pytest.importorskip("tomllib")
    write(tmp_path, "poetry.lock", '[[package]]\nname = "Requests"\nversion = "2.0.0"\n\n[metadata]\nlock-version = "1.1"\n'
          '[metadata.files]\nrequests = [\n    {file = "r.whl", hash = "sha256:abc"},\n]\n')
    assert not kinds(run(tmp_path), "no-integrity")


def test_a_go_replace_by_another_module_names_that_module(tmp_path):
    write(tmp_path, "go.mod", "module m\n\nrequire github.com/a/b v1.0.0\n\nreplace github.com/a/b => github.com/fork/b v1.0.1\n")
    write(tmp_path, "go.sum", "github.com/fork/b v1.0.1 h1:x=\n")
    seen = []
    report = run(tmp_path, lookup=lambda e, n, v: seen.append((n, v)) or [])
    assert seen == [("github.com/fork/b", "v1.0.1")] and not kinds(report, "no-integrity")


def test_uv_registry_host_is_compared_as_a_host(tmp_path):
    pytest.importorskip("tomllib")
    write(tmp_path, "uv.lock", 'version = 1\n[[package]]\nname = "a"\nversion = "1.0"\n'
          'source = { registry = "https://pypi.org.evil.example/simple" }\n')
    assert sc.online_candidates(sc_scan(tmp_path))[0] == []


def sc_scan(root):
    scan = sc.Scan(Path(root))
    for path, handler in sc.discover(scan):
        sc.handle(scan, path, handler)
    return scan


def test_pull_request_target_is_a_trigger_not_a_word(tmp_path):
    write(tmp_path, ".github/workflows/a.yml", "on: pull_request  # not pull_request_target\njobs:\n  a:\n    steps:\n"
          "      - uses: actions/checkout@" + SHA + "\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}\n")
    assert not kinds(run(tmp_path), "ci-pr-target-checkout")


def test_a_pull_request_target_workflow_that_checks_out_the_head_by_git(tmp_path):
    write(tmp_path, ".github/workflows/a.yml", "on:\n  pull_request_target:\n    types: [opened]\njobs:\n  a:\n    steps:\n"
          "      - run: git fetch origin ${{ github.event.pull_request.head.sha }} && git checkout FETCH_HEAD\n"
          "      - uses: actions/checkout@" + SHA + "\n        with:\n          ref: ${{ github.event.pull_request.merge_commit_sha }}\n")
    assert len(kinds(run(tmp_path), "ci-pr-target-checkout")) == 2


def test_workflow_uses_forms(tmp_path):
    write(tmp_path, ".github/workflows/a.yml", "jobs:\n  a:\n    uses: o/r/.github/workflows/x.yml@main\n  b:\n    steps:\n"
          f"      - uses: ./local\n      - uses: docker://alpine@sha256:{'b' * 64}\n      - uses: docker://alpine:3.19\n"
          f"      - uses: o/r/sub/dir@{SHA}\n      - uses: 'o/q@v2' # comment\n")
    unpinned = sorted(f["package"] for f in kinds(run(tmp_path), "ci-unpinned"))
    assert unpinned == ["docker://alpine:3.19", "o/q@v2", "o/r/.github/workflows/x.yml@main"]


# --- --online ------------------------------------------------------------------------------------------------------------

def test_a_private_index_in_one_requirements_file_covers_the_files_it_includes(tmp_path):
    write(tmp_path, "requirements.txt", "-r base.txt\n--extra-index-url https://pip.corp.example/simple\n")
    write(tmp_path, "base.txt", "internal-lib==1.0.0\n")
    write(tmp_path, "requirements-dev.txt", "other==2.0.0\n")
    assert sc.online_candidates(sc_scan(tmp_path))[0] == []


def test_a_private_npm_registry_in_npmrc_is_never_asked(tmp_path):
    write(tmp_path, ".npmrc", "@corp:registry=https://npm.corp.example/\n")
    write(tmp_path, "package.json", {"dependencies": {"@corp/secret": "1.2.3", "left-pad": "1.3.0"}})
    names = [d.name for d in sc.online_candidates(sc_scan(tmp_path))[0]]
    assert names == ["left-pad"]
    write(tmp_path, ".npmrc", "registry=https://npm.corp.example/\n")
    assert sc.online_candidates(sc_scan(tmp_path))[0] == []


def test_poetry_and_uv_private_sources_are_never_asked(tmp_path):
    pytest.importorskip("tomllib")
    write(tmp_path, "pyproject.toml", '[project]\nname = "x"\nversion = "1"\ndependencies = ["internal==1.0.0", "requests==2.0.0"]\n'
          '[tool.uv.sources]\ninternal = { index = "corp" }\n'
          '[tool.poetry.dependencies]\npython = "^3.9"\nprivate = { version = "1.0.0", source = "corp" }\n')
    names = sorted(d.name for d in sc.online_candidates(sc_scan(tmp_path))[0])
    assert names == ["requests"]
    write(tmp_path, "pyproject.toml", '[project]\nname = "x"\nversion = "1"\ndependencies = ["requests==2.0.0"]\n'
          '[[tool.poetry.source]]\nname = "corp"\nurl = "https://pypi.corp.example/simple"\n')
    assert sc.online_candidates(sc_scan(tmp_path))[0] == []


def test_online_sends_only_well_formed_names_and_versions(tmp_path):
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {
        "node_modules/ok": {"version": "1.0.0", "resolved": f"{REGISTRY}/ok/-/ok-1.0.0.tgz", "integrity": "x"},
        "node_modules/" + "a" * 5000: {"version": "1.0.0", "resolved": f"{REGISTRY}/a/-/a-1.0.0.tgz", "integrity": "x"},
        "node_modules/../../x": {"version": "1.0.0", "resolved": f"{REGISTRY}/a/-/a-1.0.0.tgz", "integrity": "x"},
        "node_modules/odd": {"version": "1.0/../../x", "resolved": f"{REGISTRY}/a/-/a-1.0.0.tgz", "integrity": "x"},
        "node_modules/ctl": {"version": "1.0\n.0", "resolved": f"{REGISTRY}/a/-/a-1.0.0.tgz", "integrity": "x"}}})
    asked = []

    def fetcher(url, body=None):
        asked.append((url, body))
        return {"results": [{} for _ in (body or {}).get("queries", [])], "time": {}}
    run(tmp_path, online=True, fetcher=fetcher)
    queries = [q for url, body in asked if body for q in body["queries"]]
    assert [q["package"]["name"] for q in queries] == ["ok"]
    assert all("ok" in url for url, body in asked if not body)


def test_online_tolerates_a_vulnerability_detail_that_is_gone(tmp_path):
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": {
        "node_modules/ok": {"version": "1.0.0", "resolved": f"{REGISTRY}/ok/-/ok-1.0.0.tgz", "integrity": "x"}}})

    def fetcher(url, body=None):
        if body:
            return {"results": [{"vulns": [{"id": "GHSA-xxxx"}]}]}
        if "/vulns/" in url:
            raise sc.NotFound(url)
        return {"time": {"1.0.0": "2020-01-01T00:00:00Z"}}
    report = run(tmp_path, online=True, fetcher=fetcher, now=1.6e9 + 10 ** 8)
    assert [f["kind"] for f in report["findings"] if f["kind"] == "vulnerable"] == ["vulnerable"]


def test_online_stops_osv_batches_at_the_deadline(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "OSV_BATCH", 1)
    monkeypatch.setattr(sc, "ONLINE_DEADLINE", -1)
    packages = {f"node_modules/p{n}": {"version": "1.0.0", "resolved": f"{REGISTRY}/p{n}/-/p{n}-1.0.0.tgz",
                                        "integrity": "x"} for n in range(5)}
    write(tmp_path, "package-lock.json", {"lockfileVersion": 3, "packages": packages})
    asked = []
    report = run(tmp_path, online=True, fetcher=lambda url, body=None: asked.append(url) or {"results": [{}]})
    assert not asked and any("seconds" in n for n in report["notes"])


def answer_of(data, chunks=None):
    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False
    return Answer(data)


def test_the_default_fetcher_turns_hostile_answers_into_value_or_os_errors(monkeypatch):
    deep = b"[" * 200000 + b"]" * 200000
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: answer_of(deep))
    with pytest.raises(ValueError):
        sc.fetch_json(f"{REGISTRY}/x")
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: answer_of(b"\xff\xfe"))
    with pytest.raises(ValueError):
        sc.fetch_json(f"{REGISTRY}/x")

    class Cut(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, size=-1):
            raise http.client.IncompleteRead(b"x")
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: Cut())
    with pytest.raises(OSError):
        sc.fetch_json(f"{REGISTRY}/x")


def test_the_default_fetcher_refuses_an_answer_over_the_limit_and_a_slow_one(monkeypatch):
    monkeypatch.setattr(sc, "ANSWER_LIMIT", 100)
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: answer_of(b'["' + b"a" * 500 + b'"]'))
    with pytest.raises(ValueError, match="larger"):
        sc.fetch_json(f"{REGISTRY}/x")
    monkeypatch.setattr(sc, "ANSWER_LIMIT", 1 << 20)
    clock = itertools.count(0, 100)
    monkeypatch.setattr(sc.time, "monotonic", lambda: next(clock))

    class Slow(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, size=-1):
            return b" "
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=None: Slow())
    with pytest.raises(OSError, match="slow"):
        sc.fetch_json(f"{REGISTRY}/x")


# --- what a tool reads, the check reads ---------------------------------------------------------------------------------

def test_a_requirements_file_in_utf16_and_a_json_file_with_a_byte_order_mark_are_read(tmp_path):
    (tmp_path / "requirements.txt").write_bytes(b"\xff\xfe" + "evil==1.0\n".encode("utf-16-le"))
    (tmp_path / "package-lock.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"lockfileVersion": 3, "packages": {
        "node_modules/evil": {"version": "1.0.0", "resolved": f"{REGISTRY}/evil/-/evil-1.0.0.tgz",
                              "integrity": "x"}}}).encode())
    report = run(tmp_path, lookup=lambda e, n, v: ["MAL-1"] if n == "evil" else [])
    assert sorted(f["ecosystem"] for f in kinds(report, "malicious")) == ["npm", "pypi"]


def test_the_command_exits_2_for_a_folder_it_cannot_read(tmp_path, monkeypatch, capsys):
    def refuse(path):
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(os, "scandir", refuse)
    assert sc.main(["check", str(tmp_path)], out=lambda line: None) == 2
    assert "cannot be read" in capsys.readouterr().err
