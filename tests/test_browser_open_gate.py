"""The file:// gate of the sandbox's browser (browser_runtime.file_url_path, take_open_request): `sandbox-ai browser open`
and the Files page's "Open in the session's browser" hand the browser a file of the session's workspace as a file:///
URL - and nothing else of the container's file system. The browser container mounts the workspaces read-only at the
paths the agent sees (browser.workspace_mounts); this gate is what stops a request for anything outside them: another
folder of the container (/etc, its profile, its own configuration), a ".." out of the workspace (also written
%2e%2e, with a backslash Chromium reads as a slash, or as an encoded slash), a link in the workspace that points out
of it, NUL and control characters, another host (file://host/...), another scheme. It stands in the runtime (in the
container, where the paths are real: symlinks are resolved there) and again in the launcher (browser.request_open: the
lexical part - the host has no /work)."""
import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("browser_runtime_gate_test", "browser_runtime.py")
B = load("browser_gate_test", "browser.py")
ROOTS = ["/work", "/workspaces/notes"]


def ok(url, roots=ROOTS):
    path, why = rt.file_url_path(url, roots, realpath=lambda p: p)
    assert why is None, why
    return path


def refused(url, roots=ROOTS, realpath=lambda p: p):
    path, why = rt.file_url_path(url, roots, realpath=realpath)
    assert path is None and why, (url, path)
    return why


# --- what is taken ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("url, expected", [
    ("file:///work/report.html", "file:///work/report.html"),
    ("file:///work/a/b/c.txt", "file:///work/a/b/c.txt"),
    ("file:///work", "file:///work"),
    ("file:///work/", "file:///work/"),
    ("file:///workspaces/notes/x.md", "file:///workspaces/notes/x.md"),
    ("file:///work/my%20file.html", "file:///work/my%20file.html"),
    ("file:///work/%C3%A4.html", "file:///work/%C3%A4.html"),
    ("file:///work/a.html#section-2", "file:///work/a.html#section-2"),
    ("file:///work/a.html?x=1&y=2", "file:///work/a.html?x=1&y=2"),
    ("file:///work/a.html?x=1#top", "file:///work/a.html?x=1#top"),
])
def test_a_file_below_a_workspace_is_taken(url, expected):
    """The URL comes back normalised (the decoded path encoded again); a query and a fragment ride along, only the
    path is what the gate looks at."""
    path, why = rt.file_url_path(url, ROOTS, realpath=lambda p: p)
    assert why is None
    assert path == expected


def test_a_fragment_or_query_cannot_hide_a_path():
    """Where the path ends is where the browser says it ends: at the first ? or # - "..", a second path or another file
    after them is the query's or the fragment's text, never a path; before them it is checked."""
    assert ok("file:///work/a.html#/../../etc/passwd").endswith("#/../../etc/passwd")
    assert ok("file:///work/a.html?/../../etc/passwd").endswith("?/../../etc/passwd")
    refused("file:///work/../etc/passwd#x")
    refused("file:///etc/passwd#/work/a.html")
    refused("file:///etc/passwd?/work/a.html")


# --- what is refused ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "file:///etc/passwd",                      # outside every workspace
    "file:///etc/passwd?/work/x",
    "file:///",
    "file:///work2/a.html",                   # a prefix of the name, not a folder below it
    "file:///workspaces/notes2/a",
    "file:///workspaces/other/a",
    "file:///workspaces/a.html",
    "file:///sandbox-browser/config.json",    # the browser's own folder
    "file:///sandbox-browser/profile/Default/Cookies",
    "file:///proc/self/environ",
    "file:///tmp/home/profile/Local%20State",
])
def test_a_path_outside_the_workspaces_is_refused(url):
    refused(url)


@pytest.mark.parametrize("url", [
    "file:///work/../etc/passwd",
    "file:///work/a/../../etc/passwd",
    "file:///work/..",
    "file:///work/../",
    "file:///work/./a.html",
    "file:///work//a.html",
    "file:///work/%2e%2e/etc/passwd",
    "file:///work/%2E%2E/etc/passwd",
    "file:///work/.%2e/etc/passwd",
    "file:///work/%2e%2e%2fetc/passwd",
    "file:///work/..%2fetc/passwd",
    "file:///work/..%2Fetc/passwd",
    "file:///work/a%2fb",
    "file:///work/..%5cetc",
    "file:///work/..\\etc/passwd",
    "file:///work\\..\\etc\\passwd",
    "file:///work/a%5cb",
])
def test_dot_segments_encoded_separators_and_backslashes_are_refused(url):
    """"..", "." and an empty segment however they are written: encoded dots, an encoded slash, a backslash (which
    Chromium reads as a slash in a file URL)."""
    refused(url)


@pytest.mark.parametrize("url", [
    "file:///work/a%00.html",
    "file:///work/a\x00.html",
    "file:///work/a\n.html",
    "file:///work/a%0a.html",
    "file:///work/a%0d%0a",
    "file:///work/a%1b[2J",
    "file:///work/a\x1b[2J",
    "file:///work/a%7f",
    "file:///work/a b.html",                  # a raw space: encoded, or not a URL
    "file:///work/a\t.html",
    "file:///work/ä.html",               # not ASCII: percent-encoded only
    "file:///work/%ff%fe.html",               # not UTF-8
    "file:///work/%zz",
    "file:///work/%",
    "file:///work/%4",
])
def test_nul_control_characters_and_broken_encodings_are_refused(url):
    refused(url)


@pytest.mark.parametrize("url", [
    "file://localhost/work/a.html",
    "file://host/work/a.html",
    "file://work/a.html",
    "file:/work/a.html",
    "file:work/a.html",
    "FILE:///work/a.html",
    "file:///work/a.html\n",
    " file:///work/a.html",
    "javascript:alert(1)",
    "data:text/html,<script>1</script>",
    "chrome://settings",
    "about:blank",
    "view-source:file:///work/a.html",
    "blob:file:///work/a",
    "ftp://x/work/a",
    "/work/a.html",
    "",
    "file://",
    "file:///" + "a" * 5000,
])
def test_only_a_plain_file_url_without_a_host_is_taken(url):
    refused(url)


def test_no_root_means_nothing_is_taken():
    """A browser started by an older sandbox-ai (or with no workspace mounted) has no roots: no file at all."""
    assert "no workspace" in refused("file:///work/a.html", roots=[])
    refused("file:///work/a.html", roots=None)


@pytest.mark.parametrize("root", ["/", "", "work", "/work/../etc", "/work/", "//work", "/work//x", "/./work", None, 7])
def test_a_root_that_is_not_a_plain_absolute_folder_is_no_root(root):
    """The roots are the configuration's (the launcher's, written for the container), but the gate trusts none that
    could widen it: "/" would allow everything, a relative or unnormalised one is dropped."""
    assert rt.open_roots({"workspaces": [root]}) == []
    refused("file:///etc/passwd", roots=rt.open_roots({"workspaces": [root]}))
    refused("file:///work/a.html", roots=rt.open_roots({"workspaces": [root]}))


def test_the_roots_of_the_configuration():
    assert rt.open_roots({"workspaces": ["/work", "/workspaces/a", "/", "x", "/work"]}) == ["/work", "/workspaces/a"]
    assert rt.open_roots({}) == [] and rt.open_roots({"workspaces": "/work"}) == []
    assert rt.open_roots({"workspaces": {"/work": 1}}) == []


# --- links --------------------------------------------------------------------------------------------------------------

def test_a_link_in_the_workspace_that_points_out_of_it_is_refused(tmp_path):
    """The runtime resolves the path where it is real (the container's): a link the agent made in the workspace to
    /etc/passwd, to the browser's profile, or to a folder out of it is refused; one to another file of the
    workspace is fine."""
    work = tmp_path / "work"
    work.mkdir()
    (work / "real.html").write_text("<p>ok</p>")
    (work / "inside").symlink_to(work / "real.html")
    (work / "out").symlink_to("/etc/passwd")
    (work / "outdir").symlink_to("/etc")
    (work / "relative-out").symlink_to("../../../etc/passwd")
    (work / "chain").symlink_to(work / "out")
    (work / "sub").mkdir()
    (work / "sub" / "up").symlink_to("..")
    roots = [str(work)]
    base = "file://" + str(work)
    assert rt.file_url_path(f"{base}/inside", roots)[1] is None
    assert rt.file_url_path(f"{base}/real.html", roots)[1] is None
    assert rt.file_url_path(f"{base}/sub/up/real.html", roots)[1] is None  # (a link inside, to the workspace itself)
    for name in ("out", "outdir/passwd", "relative-out", "chain"):
        path, why = rt.file_url_path(f"{base}/{name}", roots)
        assert path is None and "outside" in why, (name, why)


def test_a_workspace_that_is_itself_a_link_is_judged_by_where_it_is(tmp_path):
    """The mount point is a real folder in the container, but a root that is a link (a test, a misconfiguration) is
    compared by its resolved path, so a file below it still counts as below it."""
    real = tmp_path / "real"
    real.mkdir()
    (real / "a.html").write_text("x")
    link = tmp_path / "link"
    link.symlink_to(real)
    assert rt.file_url_path(f"file://{link}/a.html", [str(link)])[1] is None


def test_a_file_that_is_not_there_is_the_browsers_error_not_an_escape(tmp_path):
    """A name that does not exist is not refused: the browser says so itself (the path is still below a root)."""
    work = tmp_path / "work"
    work.mkdir()
    assert rt.file_url_path(f"file://{work}/missing.html", [str(work)])[1] is None


# --- take_open_request: the request file ---------------------------------------------------------------------------------

def request(folder, text):
    (Path(folder) / rt.OPEN_REQUEST).write_bytes(text if isinstance(text, bytes) else text.encode())


def test_a_file_request_is_taken_with_the_roots_and_removed(tmp_path, capsys):
    request(tmp_path, "file:///work/a.html\n")
    assert rt.take_open_request(tmp_path, ROOTS) == "file:///work/a.html"
    assert not (tmp_path / rt.OPEN_REQUEST).exists()
    request(tmp_path, "https://example.org/x\n")
    assert rt.take_open_request(tmp_path, ROOTS) == "https://example.org/x"
    assert rt.take_open_request(tmp_path, ROOTS) is None  # nothing there
    assert capsys.readouterr().err == ""


def test_a_file_request_without_roots_is_refused_and_said(tmp_path, capsys):
    """take_open_request(folder) as before takes http(s) only; a file URL is dropped, and the container's log says why
    (the launcher refuses first: this is the second gate)."""
    request(tmp_path, "file:///work/a.html\n")
    assert rt.take_open_request(tmp_path) is None
    assert "no workspace" in capsys.readouterr().err
    assert not (tmp_path / rt.OPEN_REQUEST).exists()


@pytest.mark.parametrize("text", [b"file:///etc/passwd\n", b"file:///work/../etc/passwd\n", b"file:///work/a\x00\n",
                                  b"file:///work/a\nfile:///etc/passwd\n", b"file:///work/a.html\r\n--user-data-dir=/x",
                                  b"-file:///work/a", b"--new-window file:///work/a", b"file:///work/a.html file:///etc/x",
                                  b"javascript:alert(1)\n"])
def test_a_bad_file_request_is_dropped_and_removed(tmp_path, text, capsys):
    request(tmp_path, text)
    assert rt.take_open_request(tmp_path, ROOTS) is None
    assert not (tmp_path / rt.OPEN_REQUEST).exists()


def test_a_request_that_is_a_link_is_never_followed(tmp_path):
    secret = tmp_path / "secret"
    secret.write_text("file:///work/a.html\n")
    (tmp_path / rt.OPEN_REQUEST).symlink_to(secret)
    assert rt.take_open_request(tmp_path, ROOTS) is None
    assert secret.exists() and not (tmp_path / rt.OPEN_REQUEST).exists()


# --- the launcher's second look -------------------------------------------------------------------------------------------

def test_the_launcher_checks_again_before_it_writes(tmp_path):
    """browser.request_open: a file URL is written only with roots, and only when the same gate takes it (its lexical
    part: the host has no /work)."""
    B.request_open(tmp_path, "file:///work/a.html", ROOTS)
    assert (tmp_path / B.OPEN_REQUEST).read_text() == "file:///work/a.html\n"
    (tmp_path / B.OPEN_REQUEST).unlink()
    for url, roots in (("file:///etc/passwd", ROOTS), ("file:///work/../etc/passwd", ROOTS),
                       ("file:///work/a%00", ROOTS), ("file:///work/a.html", None), ("file:///work/a.html", []),
                       ("file://host/work/a", ROOTS)):
        with pytest.raises(ValueError):
            B.request_open(tmp_path, url, roots)
        assert not (tmp_path / B.OPEN_REQUEST).exists(), (url, roots)


def test_a_web_address_still_needs_no_roots(tmp_path):
    B.request_open(tmp_path, "http://127.0.0.1:8080/x")
    assert (tmp_path / B.OPEN_REQUEST).read_text() == "http://127.0.0.1:8080/x\n"
    with pytest.raises(ValueError, match="http"):
        B.request_open(tmp_path, "javascript:alert(1)")


def test_the_gates_of_the_launcher_and_the_runtime_are_one_function(monkeypatch):
    """The launcher does not restate the gate: it loads the runtime's own file and asks it (request_open, open_file_url):
    a gate that said yes to everything there would be what the launcher asks - and writes."""
    gate = B.file_gate()
    assert Path(gate.__file__).resolve() == ROOT / "sandbox" / "browser_runtime.py"
    assert gate is B.file_gate() and callable(gate.file_url_path)
    asked = []

    def permissive(url, roots, realpath=None):
        asked.append((url, list(roots or [])))
        return "file:///anything", None
    monkeypatch.setattr(gate, "file_url_path", permissive)
    folder = Path(os.environ.get("TMPDIR", "/tmp"))
    import tempfile
    with tempfile.TemporaryDirectory(dir=folder) as made:
        B.request_open(made, "file:///etc/passwd", ["/work"])
        assert (Path(made) / B.OPEN_REQUEST).read_text() == "file:///anything\n"
    assert asked == [("file:///etc/passwd", ["/work"])]
    with pytest.raises(ValueError):  # (open_file_url asks it too, then looks at the host: nothing is at /anything)
        B.open_file_url("file:///etc/passwd", [("/nonexistent-host-folder", "/work")])
    assert len(asked) == 2 and asked[1][1] == ["/work"]
