"""scripts/release.py: where the release's files go. CI's AppImages and disk images, the bundle, the videos and the
check's unpacked copies are several GB, and release_check runs the AppImages: a temp_root in memory (tmpfs - it
counts against the machine's memory, and 0.2.85/0.2.86 stopped at "2.3 GB free under /tmp/claude-0, 6 GB needed")
or mounted noexec (0.2.86: "[Errno 13] Permission denied" running the AppImage under /var/tmp) is no place for them.
The run takes a folder on disk beside its state instead and says so (weekly review R3-D, B17). The fakes are
tests/test_release_script.py's."""
from pathlib import Path

from test_release_script import OLD, V, drive, git, output, release, world  # noqa: F401  (world: the fixture)


def mounts_with(path, fstype, options="rw,nosuid,nodev"):
    return lambda: [("/", "ext4", ["rw", "relatime"]), (str(path), fstype, options.split(","))]


def make_dist_out(w):
    for kind, argv in w.calls:
        if kind == "run" and any(str(word).endswith("make_dist.py") for word in argv) and "--out" in argv:
            return Path(argv[argv.index("--out") + 1])
    raise AssertionError("make_dist.py did not run")


def test_a_temp_root_in_memory_is_replaced_by_a_folder_on_disk(world, capsys, monkeypatch):
    monkeypatch.setattr(release, "read_mounts", mounts_with(world.tmp / "tmp", "tmpfs"))
    assert drive(world) == 0, output(capsys)
    text = output(capsys)
    out = make_dist_out(world)
    assert world.tmp / "tmp" not in out.parents, out
    assert world.tmp / "state" in out.parents, out
    assert f"temp_root {world.tmp / 'tmp'} is in memory (tmpfs)" in text
    assert "set temp_root to a folder on disk" in text


def test_a_noexec_temp_root_is_replaced_too(world, capsys, monkeypatch):
    monkeypatch.setattr(release, "read_mounts", mounts_with(world.tmp / "tmp", "ext4", "rw,nosuid,nodev,noexec"))
    assert drive(world) == 0, output(capsys)
    assert world.tmp / "state" in make_dist_out(world).parents
    assert "is mounted noexec" in output(capsys)


def test_a_temp_root_on_disk_stays(world, capsys, monkeypatch):
    monkeypatch.setattr(release, "read_mounts", lambda: [("/", "ext4", ["rw"])])
    assert drive(world) == 0, output(capsys)
    assert world.tmp / "tmp" in make_dist_out(world).parents
    assert "set temp_root to a folder on disk" not in output(capsys)


def test_the_later_of_two_mounts_on_one_point_counts():
    rows = [("/", "ext4", ["rw"]), ("/var/tmp", "ext4", ["rw"]), ("/var/tmp", "tmpfs", ["rw", "noexec"])]
    assert release.place_problem(Path("/var/tmp/x/y"), rows) == "in memory (tmpfs)"
    assert release.place_problem(Path("/var/tmpfoo"), rows) is None
    assert release.place_problem(Path("/anything"), []) is None  # (no mount table: macOS)


def test_the_real_mount_table_is_read_without_error():
    rows = release.read_mounts()
    assert all(isinstance(point, str) and isinstance(options, list) for point, _, options in rows)


# --- the release note against the merges when the work branch is below the version (weekly review R3-D, B17) -------
# 0.2.89 is released from work/0.2.87, which has a note of its own (docs/releases/v0.2.87.md): the branch counted as an
# "earlier version's branch" and covered every merge of its own, so the check named none (hollow).

def merge_into(repo, branch, into, file):
    git(repo, "checkout", "-q", "-b", branch)
    (repo / file).write_text(f"{branch}\n")
    git(repo, "add", file)
    git(repo, "commit", "-q", "-m", f"{branch}: its change")
    git(repo, "checkout", "-q", into)
    git(repo, "merge", "-q", "--no-ff", "-m", f"Merge {branch}: its change", branch)


def test_a_work_branch_below_the_version_does_not_cover_its_own_merges(world, capsys):
    lower = f"work/{OLD}"
    git(world.worktree, "branch", "-m", f"work/{V}", lower)
    merge_into(world.worktree, "fix/unsaid", lower, "unsaid.txt")
    assert drive(world, "--from-branch", lower) == 1
    text = output(capsys)
    error = text[text.index("ERROR"):]
    assert f"docs/releases/v{V}.md" in error and "fix/unsaid" in error, error
    assert "bump" not in world.kinds()
    note = world.worktree / "docs" / "releases" / f"v{V}.md"
    note.write_text(note.read_text() + "- What fix/unsaid brought.\n")
    git(world.worktree, "commit", "-q", "-am", "Release note: fix/unsaid")
    assert drive(world, "--from-branch", lower) == 0, output(capsys)


def test_a_merge_of_main_into_the_work_branch_brings_nothing_to_say(world, capsys):
    """main after the last release (its CI fixes) merged into the work branch: on main already, nothing to name."""
    (world.main / "ci-fix.txt").write_text("a CI fix after the release\n")
    git(world.main, "add", "ci-fix.txt")
    git(world.main, "commit", "-q", "-m", "CI: a fix after the release")
    git(world.worktree, "merge", "-q", "--no-ff", "-m", f"Merge branch 'main' into work/{V}", "main")
    assert drive(world) == 0, output(capsys)
