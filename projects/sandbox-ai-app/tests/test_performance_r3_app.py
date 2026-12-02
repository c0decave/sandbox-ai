"""Performance round 3 of 0.2.54 (the app): board.sensitive without a pathlib object per step, the Sessions page's idle
tick, the connections log's tail, the editor's open, and the refreshes of the Credentials, Kits, MCP and Approvals pages -
the answers are the same as before (compared with the code of before 0.2.54 kept here), the work is counted."""
import os
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import board as B  # noqa: E402
from sandbox_ai_app.i18n import tr  # noqa: E402
from sandbox_ai_app.files import printable  # noqa: E402


def reference_sensitive(path, launcher=None):
    """board.sensitive as it was before 0.2.54 (pathlib all the way)."""
    from sandbox_ai_app import remote_source
    if remote_source.is_remote(str(path)):
        return "warn", tr("a folder of another machine, mounted with sshfs: its files are that machine's, its traffic "
                          "does not pass the sandbox's proxy")
    try:
        resolved = Path(os.path.expanduser(str(path))).absolute().resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        return "warn", tr("a path that cannot be resolved")
    home = Path.home().resolve()
    if resolved == Path("/"):
        return "bad", tr("the whole file system")
    if resolved == home or resolved in home.parents:
        return "bad", tr("your HOME: keys, shell start files, every other project")
    private = []
    if launcher is not None and hasattr(launcher, "private_locations"):
        fixed, program_dirs = launcher.private_locations()
        private = list(fixed) + list(program_dirs)
    for location in private:
        location = Path(location)
        if resolved == location or location in resolved.parents:
            return "bad", tr("settings, keys or programs of the host ({path})", path=printable(location))
        if resolved in location.parents:
            return "bad", tr("contains {path} (settings, keys or programs of the host)", path=printable(location))
    hit = next((part for part in resolved.parts if part in B.SENSITIVE_PARTS), None)
    if hit:
        return "bad", tr("holds {name}: keys or settings", name=printable(hit))
    if resolved.parts[1:2] and resolved.parts[1] in B.SYSTEM_TOPS and home not in resolved.parents:
        return "warn", tr("a system folder")
    try:
        world = resolved.is_dir() and resolved.stat().st_mode & 0o002
    except OSError:
        world = False
    if world or str(resolved) in ("/tmp", "/var/tmp", "/dev/shm"):
        return "warn", tr("a folder every user can write")
    return None


class Locations:
    def __init__(self, fixed, programs):
        self.fixed, self.programs = fixed, programs

    def private_locations(self):
        return self.fixed, self.programs


def test_sensitive_says_what_it_said_before(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "proj" / "sub").mkdir(parents=True)
    (home / ".ssh").mkdir()
    (home / "bin").mkdir()
    (home / "open").mkdir()
    os.chmod(home / "open", 0o777)
    (tmp_path / "elsewhere").mkdir()
    (home / "link").symlink_to(tmp_path / "elsewhere")
    (home / "tohome").symlink_to(home)
    (home / "tossh").symlink_to(home / ".ssh")
    (home / "loop").symlink_to(home / "loop")
    (home / "afile").write_text("x")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(home / "proj")
    paths = [home, home / "proj", home / "proj" / "sub", home / "proj" / ".." / "sub" / "..", home / ".ssh",
             home / ".ssh" / "keys", home / "bin", home / "bin" / "x", home / "open", home / "open" / "new",
             home / "link", home / "tohome", home / "tossh", home / "loop", home / "afile", home / "missing" / "x",
             home.parent, home.parent.parent, "/", "/etc", "/etc/nginx", "/usr", "/rootfs", "/tmp", "/tmp/x", "/var/tmp",
             "/dev/shm", "/proc/1", "sub", ".", "..", "../..", "~", "~/proj", "~/.config/x", "", "a\0b", "sshfs://u@h:/p",
             str(home) + "/", str(home) + "//proj//", "/root/projects/app"]
    launchers = [None, Locations([home / "bin"], [home / "proj" / "sub"]), Locations([tmp_path / "elsewhere"], []),
                 Locations([], [home.parent]), object()]
    for launcher in launchers:
        for path in paths:
            assert B.sensitive(path, launcher) == reference_sensitive(path, launcher), (str(path), launcher)
    # a HOME that is a link, and a HOME under /var, and "/" itself
    (tmp_path / "homelink").symlink_to(home)
    for fake in (tmp_path / "homelink", Path("/var/home/ana"), Path("/")):
        monkeypatch.setenv("HOME", str(fake))
        for path in paths + ["/var/home/ana/code", "/var/lib/x", str(tmp_path / "homelink" / "proj")]:
            assert B.sensitive(path) == reference_sensitive(path), (str(path), str(fake))


def test_a_folder_that_became_sensitive_is_seen_at_the_next_look(tmp_path, monkeypatch):
    """Nothing is remembered between two calls: the link, the mode and HOME are looked at again each time."""
    home = tmp_path / "home"
    (home / "proj").mkdir(parents=True)
    (home / ".ssh").mkdir()
    (tmp_path / "other").mkdir()
    monkeypatch.setenv("HOME", str(home))
    work = home / "proj" / "work"
    work.symlink_to(tmp_path / "other")
    assert B.sensitive(work) is None
    work.unlink()
    work.symlink_to(home / ".ssh")  # the same path, now a folder of keys
    assert B.sensitive(work)[0] == "bad"
    work.unlink()
    work.mkdir()
    assert B.sensitive(work) is None
    os.chmod(work, 0o777)  # ... and now every user can write it
    assert B.sensitive(work)[0] == "warn"
    os.chmod(work, 0o700)
    assert B.sensitive(work) is None
    monkeypatch.setenv("HOME", str(work))  # HOME moved onto it
    assert B.sensitive(work)[0] == "bad"


def test_sensitive_builds_no_pathlib_object_without_a_launcher(tmp_path, monkeypatch):
    """Measured with 120 workspaces: ~50 us a folder, mostly Path objects (the Board looks at each folder at every
    refresh); now one realpath and one stat."""
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "p").mkdir()
    deep = str(tmp_path / "p" / "q")
    made = []
    init = Path.__init__
    monkeypatch.setattr(Path, "__init__", lambda self, *a, **k: made.append(1) or init(self, *a, **k))
    assert B.sensitive(deep) is None
    assert B.sensitive("/etc/x")[0] == "warn"
    assert not made, len(made)


def test_an_icon_button_set_to_its_text_again_asks_for_no_new_layout(qapp):
    """Measured on the Sessions page, idle: every 3 s update_credentials_button set the button's text again;
    IconButton.apply_text called updateGeometry each time, the page was laid out again and ~130 widgets repainted
    (500 paint events in 12 s). Now an unchanged text and look touch nothing."""
    from sandbox_ai_app import button_icons
    asked = []
    button = button_icons.IconButton("restart", "Secrets and logins…")
    updated = button.updateGeometry
    button.updateGeometry = lambda: asked.append(1) or updated()
    for _ in range(3):
        button.setText("Secrets and logins…")
    assert not asked
    assert button.label == "Secrets and logins…"
    shown = button_icons._SHOWN[0]
    try:
        button_icons.set_texts_shown(not shown)  # the setting changes the look: the page lays it out again
        button.apply_text()
        assert asked
        assert (button.text() == button.label) == (not shown)
        asked.clear()
        button.setText("Other…")
        assert button.label == "Other…" and (button.text() == "Other…") == (not shown)
        assert bool(asked) == (not shown)  # (with the texts hidden, nothing on the button changed)
    finally:
        button_icons.set_texts_shown(shown)


def reference_read_connections(path, limit=5000, max_bytes=16 << 20, since=None, track=False):
    """backend.read_connections as it was before 0.2.54 (an uncompressed log): the whole tail read and split."""
    import json
    fd = os.open(path, os.O_RDONLY)
    appended = False
    try:
        info = os.fstat(fd)
        size = info.st_size
        start = max(0, size - max_bytes)
        if track and since is not None and since[0] == info.st_ino and start <= since[1] <= size:
            start, appended = since[1], True
        os.lseek(fd, start, os.SEEK_SET)
        data = os.read(fd, size - start)
    finally:
        os.close(fd)
    end = start + len(data)
    if track:
        complete = data.rfind(b"\n") + 1
        data, end = data[:complete], start + complete
    lines = data.split(b"\n")
    if start > 0 and lines and not appended:
        lines = lines[1:]
    records = []
    for line in reversed(lines):
        if len(records) >= limit:
            break
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(record, dict):
            records.append(record)
    if track:
        return records[::-1], (info.st_ino, end), appended
    return records[::-1]


def test_read_connections_gives_what_it_gave_before(tmp_path, monkeypatch):
    import json
    import random
    from sandbox_ai_app import backend
    monkeypatch.setattr(backend, "LOG_BLOCK", 97)  # (many blocks, lines that cross them)
    rng = random.Random(7)
    pieces = []
    for n in range(300):
        kind = rng.random()
        if kind < 0.7:
            pieces.append(json.dumps({"n": n, "t": "x" * rng.randint(0, 150), "u": "ä€"}, ensure_ascii=rng.random() < .5).encode())
        elif kind < 0.78:
            pieces.append(b"{broken " + b"y" * rng.randint(0, 40))
        elif kind < 0.82:
            pieces.append(b"[1, 2]")  # (JSON, no object)
        elif kind < 0.86:
            pieces.append(b"")
        elif kind < 0.9:
            pieces.append(b"\xef\xbb\xbf" + json.dumps({"n": n, "bom": 1}).encode())  # (a byte-order mark)
        elif kind < 0.94:
            pieces.append(b'{"n": ' + str(n).encode() + b', "bad": "\xff\xfe"}')  # (not UTF-8)
        else:
            pieces.append(b"  " + json.dumps({"n": n, "indented": 1}).encode() + b"\r")
    for tail in (b"\n", b"", b'{"n": 9999, "part'):  # a complete last line, no newline, a line being written
        log = tmp_path / f"connections-{len(tail)}.jsonl"
        log.write_bytes(b"\n".join(pieces) + tail)
        size = log.stat().st_size
        for limit in (1, 7, 5000):
            for max_bytes in (0, 50, 301, 4096, size - 1, size, 1 << 20):
                got = backend.read_connections(log, limit=limit, max_bytes=max_bytes)
                assert got == reference_read_connections(log, limit, max_bytes), (limit, max_bytes, len(tail))
                got = backend.read_connections(log, limit=limit, max_bytes=max_bytes, track=True)
                want = reference_read_connections(log, limit, max_bytes, track=True)
                assert got == want, (limit, max_bytes, len(tail))
                for offset in (0, 5, size // 2, size - 3, size):  # appended since a position of an earlier look
                    since = (log.stat().st_ino, offset)
                    got = backend.read_connections(log, limit=limit, max_bytes=max_bytes, track=True, since=since)
                    assert got == reference_read_connections(log, limit, max_bytes, since, True), (limit, max_bytes, offset)
    empty = tmp_path / "connections-empty.jsonl"
    empty.write_bytes(b"")
    assert backend.read_connections(empty) == [] == reference_read_connections(empty)
    assert backend.read_connections(empty, track=True)[0] == []


def test_read_connections_reads_only_the_blocks_its_records_come_from(tmp_path):
    """Measured on a 49 MB log of small records: the last 16 MiB were read and cut into ~37,000 lines for 5,000
    records; now the blocks from the end until the records are in."""
    import json
    from sandbox_ai_app import backend
    log = tmp_path / "connections-big.jsonl"
    line = json.dumps({"n": 1, "text": "x" * 200}) + "\n"
    log.write_text(line * 80_000)  # ~17 MB
    reads = []
    pread = os.pread
    import pytest as _pytest
    with _pytest.MonkeyPatch.context() as mp:
        mp.setattr(os, "pread", lambda fd, n, offset: reads.append(n) or pread(fd, n, offset))
        found = backend.read_connections(log, limit=500)
    assert len(found) == 500
    assert sum(reads) <= 2 * backend.LOG_BLOCK, reads


def reference_text_warning(text):
    from sandbox_ai_app import file_editor as FE
    found = FE.INVISIBLE.search(text) or FE.CONTROL.search(text)
    if not found:
        return ""
    return tr("Careful: this text holds invisible, direction-changing or control characters (the first: U+{code} "
              "at character {at}); what is shown may differ from what tools read. The hex editor shows every byte.",
              code=f"{ord(found.group()):04X}", at=found.start() + 1)


def test_text_warning_says_what_it_said_before_and_a_clean_text_takes_one_pass(monkeypatch):
    import random
    from sandbox_ai_app import file_editor as FE
    rng = random.Random(3)
    odd = [chr(c) for c in (*range(0, 9), 11, *range(14, 32), 127, 0x80, 0x9f, 0x200b, 0x200f, 0x202a, 0x202e, 0x2060,
                            0x2064, 0x2066, 0x2069, 0x061c, 0xfeff)]
    fine = ["a", "b", " ", "\n", "\t", "\r", "\x0c", "ä", "€", "é", "漢", "😀", "\xa0", " ", "\x20", "Z", "~"]
    for _ in range(400):
        pieces = [rng.choice(fine) for _ in range(rng.randint(0, 60))]
        for _ in range(rng.choice((0, 0, 1, 2, 3))):
            pieces.insert(rng.randint(0, len(pieces)), rng.choice(odd))
        text = "".join(pieces)
        assert FE.text_warning(text) == reference_text_warning(text), repr(text)
    for char in odd:  # each one alone, in ASCII text and in other text
        for text in ("x" + char + "y", "ä" + char + "ö", char):
            assert FE.text_warning(text) == reference_text_warning(text) != "", repr(text)
    for char in fine:
        assert FE.text_warning("a" + char) == reference_text_warning("a" + char) == ""
    searched = []
    for name in ("INVISIBLE", "CONTROL"):
        real = getattr(FE, name)

        class Spy:
            def search(self, text, real=real, name=name):
                searched.append(name)
                return real.search(text)
        monkeypatch.setattr(FE, name, Spy())
    assert FE.text_warning("clean ascii text\n" * 100) == "" and FE.text_warning("saubere Zeichen äöü €\n" * 100) == ""
    assert not searched  # (the two searches are for a text that has something)
    assert FE.text_warning("a\x00b") != "" and searched
