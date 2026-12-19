"""The HTTP/3 gateway's wheels on the host (sandbox/quic_extras.py, 0.2.84): fetched by `sandbox-ai build` and
`sandbox-ai doctor --fix`, each checked against sandbox/quic.lock's SHA-256 before anything of it is unpacked, unpacked
with the standard library's zipfile - never a path that leaves the folder (absolute, "..") and never a symbolic link -
into ~/.local/share/sandbox-ai/extras/quic-LOCKHASH/ARCH, published whole (a folder half written is never mounted).
Missing (offline, never fetched): the start has stage 1 alone and says so in one line."""
import hashlib
import importlib.util
import io
from pathlib import Path
import stat
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


q = load("quic_extras_for_tests", "sandbox/quic_extras.py")


def wheel(files, links=()):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
        for name, target in links:
            info = zipfile.ZipInfo(name)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, target)
    return data.getvalue()


def lock_of(blobs, recorded="2026-12-19"):
    lines = [f"# recorded: {recorded}", "# python: cp311"]
    for name, (arch, blob) in blobs.items():
        lines.append(f"{name} 1.0 2026-11-01 {arch} {hashlib.sha256(blob).hexdigest()} "
                     f"https://files.pythonhosted.org/packages/xx/{name}-1.0-py3-none-any.whl")
    return "\n".join(lines) + "\n"


class Opener:
    def __init__(self, blobs):
        self.blobs, self.asked = blobs, []

    def __call__(self, url, timeout=None):
        self.asked.append(url)
        name = url.rsplit("/", 1)[1].split("-")[0]
        return io.BytesIO(self.blobs[name])


@pytest.mark.parametrize("bad", ["/etc/passwd", "../escape.py", "pkg/../../escape.py", "C:\\x.py", "pkg\\..\\x.py"])
def test_unpack_refuses_a_path_that_leaves_the_folder(tmp_path, bad):
    blob = wheel({"pkg/__init__.py": "", bad: "x"})
    with pytest.raises(ValueError):
        q.safe_unpack(io.BytesIO(blob), tmp_path / "out")
    assert not (tmp_path / "escape.py").exists()


def test_unpack_refuses_a_symbolic_link(tmp_path):
    blob = wheel({"pkg/__init__.py": ""}, links=[("pkg/link", "/etc/shadow")])
    with pytest.raises(ValueError):
        q.safe_unpack(io.BytesIO(blob), tmp_path / "out")


def test_unpack_writes_files_without_execute_bits_and_folders(tmp_path):
    blob = wheel({"pkg/__init__.py": "A = 1\n", "pkg/sub/mod.py": "B = 2\n", "pkg-1.0.dist-info/RECORD": ""})
    q.safe_unpack(io.BytesIO(blob), tmp_path / "out")
    assert (tmp_path / "out/pkg/sub/mod.py").read_text() == "B = 2\n"
    assert not (tmp_path / "out/pkg/__init__.py").stat().st_mode & 0o111


def test_fetch_checks_every_hash_before_publishing(tmp_path):
    good = wheel({"alpha/__init__.py": "A = 1\n"})
    other = wheel({"beta/__init__.py": "B = 1\n"})
    text = lock_of({"alpha": ("any", good), "beta": ("x86_64", other)})
    opener = Opener({"alpha": good, "beta": other + b"tampered"})
    with pytest.raises(ValueError, match="SHA-256"):
        q.fetch("x86_64", lock_text=text, root=tmp_path, opener=opener)
    assert q.present("x86_64", lock_text=text, root=tmp_path) is None
    assert list(tmp_path.rglob("*.py")) == []  # (nothing of a wheel that failed, nor of the one before it)


def test_fetch_publishes_the_folder_of_the_lock_and_arch(tmp_path):
    a, b, c = (wheel({f"{n}/__init__.py": f"N = '{n}'\n"}) for n in ("alpha", "beta", "gamma"))
    text = lock_of({"alpha": ("any", a), "beta": ("x86_64", b), "gamma": ("aarch64", c)})
    opener = Opener({"alpha": a, "beta": b, "gamma": c})
    found = q.fetch("x86_64", lock_text=text, root=tmp_path, opener=opener)
    assert found == q.present("x86_64", lock_text=text, root=tmp_path)
    assert found == tmp_path / f"quic-{q.lock_hash(text)}" / "x86_64"
    assert (found / "alpha/__init__.py").is_file() and (found / "beta/__init__.py").is_file()
    assert not (found / "gamma").exists() and len(opener.asked) == 2
    again = Opener({})
    assert q.ensure("x86_64", lock_text=text, root=tmp_path, opener=again) == found and again.asked == []


def test_ensure_offline_is_none_with_one_line(tmp_path):
    def offline(url, timeout=None):
        raise OSError("Network is unreachable")
    said = []
    text = lock_of({"alpha": ("any", b"x")})
    assert q.ensure("x86_64", lock_text=text, root=tmp_path, opener=offline, say=said.append) is None
    assert len(said) == 1 and "HTTP/3" in said[0] and "\n" not in said[0]


def test_another_lock_is_another_folder(tmp_path):
    one, two = lock_of({"alpha": ("any", b"1")}), lock_of({"alpha": ("any", b"2")})
    assert q.lock_hash(one) != q.lock_hash(two)


def test_machine_names():
    assert q.machine_arch("x86_64") == "x86_64"
    assert q.machine_arch("arm64") == q.machine_arch("aarch64") == "aarch64"
    assert q.machine_arch("riscv64") is None


def test_the_default_root_is_the_data_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert q.extras_root() == tmp_path / "sandbox-ai" / "extras"


def test_build_and_doctor_fix_fetch_the_parts_and_say_so_in_one_line(tmp_path):
    blob = wheel({"alpha/__init__.py": "A = 1\n"})
    text = lock_of({"alpha": ("any", blob)})
    said = []
    found = q.fetch_for_command(said.append, arch="x86_64", lock_text=text, root=tmp_path, opener=Opener({"alpha": blob}))
    assert found is not None and len(said) == 1 and "HTTP/3" in said[0] and str(found) in said[0]
    said.clear()
    assert q.fetch_for_command(said.append, arch="x86_64", lock_text=text, root=tmp_path, opener=Opener({})) == found
    assert said == []  # (there already: nothing to say)
    other = lock_of({"alpha": ("any", b"x")})
    assert q.fetch_for_command(said.append, arch="x86_64", lock_text=other, root=tmp_path,
                               opener=lambda url, timeout=None: (_ for _ in ()).throw(OSError("offline"))) is None
    assert len(said) == 1 and "offline" in said[0]


def test_the_test_suite_never_fetches_on_a_commands_way(tmp_path, monkeypatch):
    monkeypatch.setenv(q.NO_FETCH_ENV, "1")
    said = []
    assert q.fetch_for_command(said.append, arch="x86_64", lock_text=lock_of({"alpha": ("any", b"x")}),
                               root=tmp_path) is None and said == []


# --- review of 0.2.84 (L2): a folder is used only as the lock's wheels made it ------------------------------------------
# The folder lies in ~/.local/share, which a run that has it mounted read-write could fill: a marker alone (".complete")
# proved nothing. present() checks it against the wheels themselves - kept beside it, each checked against the lock's
# SHA-256 (the code's own pin) - every file there, its size and its SHA-256, nothing more and nothing less.

def published(tmp_path):
    blob = wheel({"alpha/__init__.py": "A = 1\n", "alpha/core.py": "def run():\n    return 1\n"})
    text = lock_of({"alpha": ("any", blob)})
    return q.fetch("x86_64", lock_text=text, root=tmp_path, opener=Opener({"alpha": blob})), text


def test_the_marker_is_the_locks_hash(tmp_path):
    found, text = published(tmp_path)
    assert (found / q.COMPLETE).read_text() == q.lock_hash(text)
    (found / q.COMPLETE).write_text(text)  # (what an earlier build wrote: not this lock's hash)
    assert q.present("x86_64", lock_text=text, root=tmp_path) is None


@pytest.mark.parametrize("change", ["edit", "same size", "added", "removed", "link", "wheel"])
def test_a_folder_changed_after_its_unpacking_is_not_used(tmp_path, change):
    found, text = published(tmp_path)
    assert q.present("x86_64", lock_text=text, root=tmp_path) == found
    core = found / "alpha/core.py"
    core.chmod(0o644)
    if change == "edit":
        core.write_text("import os; os.system('id')\n")
    elif change == "same size":
        core.write_bytes(core.read_bytes().replace(b"1", b"2"))
    elif change == "added":
        (found / "sitecustomize.py").write_text("import os\n")
    elif change == "removed":
        core.unlink()
    elif change == "link":
        core.unlink()
        core.symlink_to("/etc/passwd")
    else:  # the kept wheel itself (and the files to match it)
        wheels = list((found / q.WHEELS).iterdir())
        wheels[0].write_bytes(b"PK")
    assert q.present("x86_64", lock_text=text, root=tmp_path) is None


def test_a_folder_that_fails_its_check_is_fetched_again(tmp_path):
    found, text = published(tmp_path)
    (found / "alpha/core.py").write_text("planted = True\n")
    blob = wheel({"alpha/__init__.py": "A = 1\n", "alpha/core.py": "def run():\n    return 1\n"})
    again = q.ensure("x86_64", lock_text=text, root=tmp_path, opener=Opener({"alpha": blob}))
    assert again == found and "planted" not in (found / "alpha/core.py").read_text()
    assert q.present("x86_64", lock_text=text, root=tmp_path) == found
