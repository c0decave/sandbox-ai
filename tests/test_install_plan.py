"""sandbox-ai install: the plan of a complete installation (user 2026-12-13: "install.sh --full and sandbox-ai setup
--all ... each group choosable, the download/disk size shown FIRST, then built in the background with progress, also on
remote hosts"): the groups (images, mcp, toolchains), --only/--skip, the size and free-space preview with its warning
(never a refusal), the newest toolchain of each name, licenses that are listed but never accepted for the human, the
progress lines (--progress json), the summary with the why of a failure, and a cancel that leaves the rest for the next
run."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

SPEC = importlib.util.spec_from_file_location("sandbox_install_plan_cmd", ROOT / "sandbox" / "install.py")
I = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(I)
PROGRESS = importlib.util.spec_from_file_location("sandbox_transfer_progress_for_plan",
                                                  ROOT / "sandbox" / "transfer_progress.py")
TP = importlib.util.module_from_spec(PROGRESS)
PROGRESS.loader.exec_module(TP)

GB = 10 ** 9
CATALOG = {"entries": [
    {"entry": "mcp:duckduckgo", "prefix": "mcp", "name": "duckduckgo", "title": "DuckDuckGo", "published": True,
     "signature": "good", "env": [], "rootfs_size": 100_000_000, "terms": None},
    {"entry": "mcp:fetch", "prefix": "mcp", "name": "fetch", "title": "Fetch", "published": True,
     "signature": "good", "env": [], "terms": None},
    {"entry": "mcp:codeql", "prefix": "mcp", "name": "codeql", "title": "CodeQL", "published": False,
     "signature": "good", "env": [], "terms": {"build_only": True, "name": "GitHub CodeQL Terms and Conditions",
                                               "url": "https://example.test/codeql", "accepted": False}},
    {"entry": "mcp:licensed", "prefix": "mcp", "name": "licensed", "title": "Licensed", "published": True,
     "signature": "good", "env": [], "rootfs_size": 10_000_000,
     "terms": {"build_only": False, "name": "Some Terms", "url": "https://example.test/terms", "accepted": False}},
    {"entry": "mcp:licensed-before", "prefix": "mcp", "name": "licensed-before", "title": "Licensed before",
     "published": True, "signature": "good", "env": [], "rootfs_size": 10_000_000,
     "terms": {"build_only": False, "name": "Some Terms", "url": "https://example.test/terms", "accepted": True}},
    {"entry": "mcp:brave-search", "prefix": "mcp", "name": "brave-search", "title": "Brave", "published": True,
     "signature": "good", "env": [{"name": "BRAVE_API_KEY", "required": True}], "terms": None}], "problems": []}
TOOLCHAINS = {"toolchains": [
    {"name": "go", "version": "1.27.3", "toolchain": "go", "title": "Go", "size": 48_000_000, "unpacked": 200_000_000,
     "installed": False, "signed": True, "requires": [], "terms": None},
    {"name": "go", "version": "1.26.9", "toolchain": "go@1.26", "title": "Go", "size": 47_000_000,
     "unpacked": 190_000_000, "installed": False, "signed": True, "requires": [], "terms": None},
    {"name": "rust", "version": "1.99.1", "toolchain": "rust", "title": "Rust", "size": 150_000_000,
     "unpacked": 600_000_000, "installed": True, "signed": True, "requires": [], "terms": None},
    {"name": "android-sdk", "version": "37", "toolchain": "android-sdk", "title": "Android SDK", "size": 0,
     "unpacked": 3_000_000_000, "installed": False, "signed": True, "requires": [], "recipe": True,
     "terms": {"id": "android-sdk-license", "title": "Android Software Development Kit License Agreement",
               "by": "Google", "url": "https://developer.android.com/studio/terms",
               "option": "--accept-android-sdk-license"}}]}
IMAGES = [{"Names": ["localhost/claude-sandbox:latest"], "Size": 2 * GB}]


def fake_run(argv, **kwargs):
    words = argv[3:] if argv[:2] == [sys.executable, "-I"] else argv
    answers = {("mcp", "catalog", "--json"): CATALOG, ("mcp", "list", "--json"): [{"name": "fetch"}],
               ("toolchain", "catalog", "--json"): TOOLCHAINS, ("presets", "list", "--json"): [],
               ("packages", "status", "--json"): {"present": False, "problem": None},
               ("podman", "images", "--format", "json"): IMAGES}
    return SimpleNamespace(returncode=0, stdout=json.dumps(answers[tuple(words)]), stderr="")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A Podman store and a toolchain store under tmp_path (free space is real, the paths are ours)."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(I.shutil, "which", lambda name: "/usr/bin/podman" if name == "podman" else None)
    (tmp_path / "storage").mkdir()
    return tmp_path


def run_with_space(store, free=None):
    def run(argv, **kwargs):
        if list(argv[:3]) == ["podman", "info", "--format"]:
            return SimpleNamespace(returncode=0, stdout=f"{store}\n", stderr="")
        return fake_run(argv, **kwargs)
    return run


@pytest.fixture
def found(home):
    return I.listing(run=fake_run)


def rows(found):
    return {row["id"]: row for row in found["items"]}


# -- what each item costs, where it goes ---------------------------------------------------------------------------

def test_every_image_has_an_estimate_and_a_built_one_its_real_size(found):
    launcher = I.launcher()
    table = I.plan_module().IMAGE_SIZES
    wanted = set(launcher.AGENT_TITLES) | set(I.OTHER_IMAGES)
    assert wanted <= set(table), f"images without an estimate: {sorted(wanted - set(table))}"
    by = rows(found)
    codex = by["image:codex"]
    assert codex["estimate"] is True and codex["where"] == "podman"
    assert codex["download"] > 0 and codex["disk"] >= codex["download"] // 2
    claude = by["image:claude"]
    assert claude["installed"] is True and claude["disk"] == 2 * GB and claude["download"] == 0


def test_mcp_sizes_come_from_the_catalog_else_an_estimate(found):
    by = rows(found)
    ddg = by["mcp:duckduckgo"]
    assert ddg["download"] == 100_000_000 and ddg["disk"] == 300_000_000 and ddg["where"] == "podman"
    assert ddg["estimate"] is True, "the image is about three times its rootfs archive"
    fetch = by["mcp:fetch"]
    assert fetch["installed"] is True
    other = I.mcp_items({"entries": [CATALOG["entries"][1]]}, set())[0]
    assert other["estimate"] is True and other["disk"] > 0, "no size in the catalog: the estimate for an unknown one"


def test_toolchain_sizes_are_the_catalogs_and_the_store_is_where_they_go(found):
    go = rows(found)["toolchain:go"]
    assert (go["download"], go["disk"], go["where"], go["estimate"]) == (48_000_000, 248_000_000, "toolchains", False)
    assert rows(found)["toolchain:rust"]["installed"] is True


def test_torbrowser_is_built_only_when_asked(found):
    row = rows(found)["image:torbrowser"]
    assert row["all"] is False
    steps, skipped, _ = I.plan(found, [], every=True, kinds=("images",))
    assert "image:torbrowser" not in [s[0] for s in steps]
    assert any(name == "image:torbrowser" and "only" in why for name, why in skipped)
    steps, _, _ = I.plan(found, ["image:torbrowser"])
    assert [s[0] for s in steps] == ["image:torbrowser"]


# -- the newest toolchain of each name ------------------------------------------------------------------------------

def test_all_takes_the_newest_toolchain_of_each_name_older_lines_only_with_all_versions(found):
    steps, skipped, _ = I.plan(found, [], every=True, kinds=("toolchains",))
    assert [s[0] for s in steps] == ["toolchain:go"], "rust is installed; android-sdk waits for its license"
    assert ("toolchain:go@1.26", "an older line: only with --all-versions") in skipped
    steps, _, _ = I.plan(found, [], every=True, kinds=("toolchains",), all_versions=True)
    assert [s[0] for s in steps] == ["toolchain:go", "toolchain:go@1.26"]
    steps, _, _ = I.plan(found, ["toolchain:go@1.26"])
    assert [s[0] for s in steps] == ["toolchain:go@1.26"], "named: always"


# -- licenses: listed, never accepted for the human --------------------------------------------------------------------

def test_licenses_are_listed_and_only_an_explicit_flag_accepts_them(found):
    by = rows(found)
    assert by["toolchain:android-sdk"]["license"]["url"].startswith("https://developer.android.com")
    assert by["mcp:codeql"]["license"]["name"].startswith("GitHub CodeQL")
    assert by["mcp:licensed-before"]["license"]["accepted"] is True
    steps, skipped, unknown = I.plan(found, [], every=True)
    ids = [s[0] for s in steps]
    assert "toolchain:android-sdk" not in ids and "mcp:codeql" not in ids and "mcp:licensed" not in ids
    why = dict(skipped)
    assert "--accept-license android-sdk" in why["toolchain:android-sdk"]
    assert "https://developer.android.com/studio/terms" in why["toolchain:android-sdk"]
    assert "--accept-license licensed" in why["mcp:licensed"]
    assert "mcp:licensed-before" in ids, "accepted before (kept once per user): no new acceptance needed"
    assert dict(steps)["mcp:licensed-before"] == ["mcp", "add", "licensed-before"]
    assert unknown == []


def test_an_accepted_license_adds_the_commands_own_flag(found):
    steps, skipped, unknown = I.plan(found, [], every=True, accept=["android-sdk", "mcp:licensed", "codeql"])
    commands = dict(steps)
    assert commands["toolchain:android-sdk"] == ["toolchain", "add", "android-sdk", "--accept-android-sdk-license"]
    assert commands["mcp:licensed"] == ["mcp", "add", "licensed", "--accept-terms"]
    assert commands["mcp:codeql"] == ["mcp", "add", "codeql", "--build", "--accept-terms"], \
        "its build question is still asked there: nothing is built unasked"
    assert unknown == []
    _, _, unknown = I.plan(found, [], every=True, accept=["nothing-of-this"])
    assert unknown == ["nothing-of-this"], "a typo is never taken for an acceptance of something else"


def test_a_named_item_with_a_license_is_not_accepted_by_naming_it(found):
    steps, skipped, _ = I.plan(found, ["toolchain:android-sdk"])
    assert steps == [] and any("--accept-license android-sdk" in why for _, why in skipped)
    steps, _, _ = I.plan(found, ["toolchain:android-sdk"], accept=["android-sdk"])
    assert [s[0] for s in steps] == ["toolchain:android-sdk"]


# -- groups, --only, --skip ---------------------------------------------------------------------------------------------

def test_only_and_skip_name_items_by_id_or_by_name(found):
    steps, _, unknown = I.plan(found, [], every=True, kinds=("images", "toolchains"), only=["claude", "codex", "go"])
    assert [s[0] for s in steps] == ["image:codex", "toolchain:go"] and unknown == []
    steps, skipped, _ = I.plan(found, [], every=True, kinds=("images",), skip=["image:codex", "team"])
    names = [s[0] for s in steps]
    assert "image:codex" not in names and "image:team" not in names and "image:opencode" in names
    assert ("image:codex", "skipped by --skip") in skipped
    _, _, unknown = I.plan(found, [], every=True, only=["claude", "nothing-of-this"], skip=["also-not"])
    assert unknown == ["nothing-of-this", "also-not"]


def test_a_bare_name_matches_an_mcp_server_of_any_catalog_and_a_toolchain_of_any_line(found):
    steps, _, _ = I.plan(found, [], every=True, kinds=("toolchains",), only=["go"], all_versions=True)
    assert [s[0] for s in steps] == ["toolchain:go", "toolchain:go@1.26"]
    steps, _, _ = I.plan(found, [], every=True, kinds=("mcp",), only=["duckduckgo"])
    assert [s[0] for s in steps] == ["mcp:duckduckgo"]


# -- free space ------------------------------------------------------------------------------------------------------------

def test_the_free_space_is_where_each_group_goes(home):
    space = I.free_space(run_with_space(home / "storage"))
    assert space["podman"]["path"] == str(home / "storage") and space["podman"]["free"] > 0
    assert space["toolchains"]["path"].endswith("sandbox-ai/toolchains") and space["toolchains"]["free"] > 0
    # (the toolchain store does not exist yet: the space is that of the nearest folder that does)
    assert space["toolchains"]["path"].startswith(str(home / "data"))


def test_no_podman_no_answer_is_not_known_not_zero(home, monkeypatch):
    monkeypatch.setattr(I.shutil, "which", lambda name: None)
    space = I.free_space(fake_run)
    assert space["podman"]["free"] is None and space["podman"]["path"] is None
    assert space["toolchains"]["free"] > 0


def test_a_podman_machine_is_asked_for_its_own_storage(home):
    """macOS: Podman's storage is inside the machine; its free space is read there (podman machine ssh df)."""
    asked = []

    def run(argv, **kwargs):
        asked.append(list(argv))
        if list(argv[:3]) == ["podman", "info", "--format"]:
            return SimpleNamespace(returncode=0, stdout="/var/home/core/.local/share/containers/storage\n", stderr="")
        if list(argv[:3]) == ["podman", "machine", "ssh"]:
            return SimpleNamespace(returncode=0, stdout="      Avail\n 42000000000\n", stderr="")
        return fake_run(argv, **kwargs)
    space = I.free_space(run)
    assert space["podman"]["free"] == 42_000_000_000
    assert space["podman"]["path"] == "/var/home/core/.local/share/containers/storage"
    assert any(argv[:3] == ["podman", "machine", "ssh"] for argv in asked)


def test_the_plan_warns_when_it_does_not_fit_and_never_refuses(home):
    found = I.listing(run=fake_run)
    space = {"podman": {"path": "/store", "free": 1 * GB, "device": 1},
             "toolchains": {"path": "/tc", "free": 50 * GB, "device": 2}}
    steps, skipped, _ = I.plan(found, [], every=True)
    report = I.report(found, steps, skipped, space)
    assert report["space"]["podman"]["fits"] is False and report["space"]["toolchains"]["fits"] is True
    assert any("Podman" in w and "/store" in w for w in report["warnings"]), report["warnings"]
    assert report["totals"]["images"]["count"] >= 14 and report["totals"]["toolchains"]["count"] == 1


def test_two_places_on_one_device_are_counted_together(home):
    found = I.listing(run=fake_run)
    steps, skipped, _ = I.plan(found, ["toolchain:go", "mcp:duckduckgo"])
    same = {"podman": {"path": "/a", "free": 500_000_000, "device": 7},
            "toolchains": {"path": "/b", "free": 500_000_000, "device": 7}}
    report = I.report(found, steps, skipped, same)
    assert report["space"]["podman"]["fits"] is False, "300 MB + 248 MB do not fit 500 MB on the one disk"
    apart = {"podman": {"path": "/a", "free": 500_000_000, "device": 7},
             "toolchains": {"path": "/b", "free": 500_000_000, "device": 8}}
    assert I.report(found, steps, skipped, apart)["space"]["podman"]["fits"] is True


def test_unknown_free_space_warns_nothing_false(home):
    found = I.listing(run=fake_run)
    steps, skipped, _ = I.plan(found, ["image:codex"])
    report = I.report(found, steps, skipped, {"podman": {"path": None, "free": None, "device": None},
                                              "toolchains": {"path": "/x", "free": 10 ** 12, "device": 3}})
    assert report["space"]["podman"]["fits"] is None
    assert not any("does not fit" in w for w in report["warnings"])


# -- the commands: --plan, --groups, --list's space -------------------------------------------------------------------------

def test_plan_json_has_the_steps_with_their_sizes_the_totals_and_the_space(home):
    lines = []
    status = I.main(["--plan", "--groups", "toolchains,mcp", "--json"], lines.append,
                    run=run_with_space(home / "storage"))
    assert status == 0
    report = json.loads("\n".join(lines))
    assert [s["id"] for s in report["steps"]] == ["toolchain:go", "mcp:duckduckgo", "mcp:licensed-before"]
    go = report["steps"][0]
    assert go["command"] == ["sandbox-ai", "toolchain", "add", "go"] and go["download"] == 48_000_000
    assert report["totals"]["toolchains"] == {"count": 1, "download": 48_000_000, "disk": 248_000_000,
                                              "estimate": False}
    assert report["totals"]["mcp"]["estimate"] is True and report["totals"]["mcp"]["count"] == 2
    assert report["total"]["download"] == 158_000_000
    assert set(report["space"]) == {"podman", "toolchains"}
    assert {s["id"] for s in report["skipped"]} >= {"toolchain:go@1.26", "toolchain:android-sdk", "mcp:codeql"}


def test_plan_text_says_the_sizes_first_and_the_warning(home):
    lines = []
    assert I.main(["--plan", "--groups", "images,toolchains"], lines.append, run=run_with_space(home / "storage")) == 0
    text = "\n".join(lines)
    assert "images" in text and "toolchains" in text and "download" in text and "free" in text
    assert text.index("images") < text.index("image:codex"), "the totals come before the single items"


def test_an_all_run_says_the_plan_first_then_builds_and_a_small_disk_does_not_stop_it(home, monkeypatch):
    monkeypatch.setattr(I, "free_space", lambda run=None: {"podman": {"path": "/s", "free": 1, "device": 1},
                                                           "toolchains": {"path": "/t", "free": 1, "device": 2}})
    lines, calls = [], []
    status = I.main(["--all", "--groups", "toolchains"], lines.append, run=fake_run,
                    call=lambda argv: calls.append(argv[3:]) or 0)
    assert status == 0 and calls == [["toolchain", "add", "go"]]
    first_step = next(i for i, line in enumerate(lines) if "[1/1]" in line)
    assert any("download" in line for line in lines[:first_step]), "the sizes are said before the first step"
    assert any("not enough" in line.lower() or "does not fit" in line.lower() for line in lines[:first_step])


def test_the_groups_are_checked_and_each_kind_still_works(home):
    lines = []
    assert I.main(["--plan", "--groups", "nothing"], lines.append, run=fake_run) == 2
    assert I.main(["--plan", "--groups", "images", "--kind", "mcp", "--json"], lines.append,
                  run=run_with_space(home / "storage")) == 0
    report = json.loads("\n".join(lines))
    assert {s["id"].split(":")[0] for s in report["steps"]} == {"image", "mcp"}


def test_a_name_that_is_not_known_is_refused_before_anything_runs(home):
    called = []
    assert I.main(["--all", "--only", "nothing-of-this"], lambda line: None, run=fake_run,
                  call=lambda argv: called.append(argv) or 0) == 2
    assert called == []


def test_list_json_carries_the_space_for_the_app(home):
    lines = []
    assert I.main(["--list", "--json"], lines.append, run=run_with_space(home / "storage")) == 0
    listed = json.loads("\n".join(lines))
    assert listed["space"]["podman"]["free"] > 0 and "toolchains" in listed["space"]
    assert all(("download" in row and "disk" in row and "where" in row) for row in listed["items"])


# -- running: progress, the why of a failure, a cancel --------------------------------------------------------------------

def test_a_failure_says_why_and_the_summary_lists_it(home):
    lines = []

    def call(argv):
        return 1 if argv[3:5] == ["toolchain", "add"] else 0
    status = I.main(["--all", "--groups", "toolchains"], lines.append, run=fake_run, call=call)
    assert status == 1
    summary = [line for line in lines if line.startswith("sandbox-ai install: 0 installed, ")]
    assert len(summary) == 1 and summary[0].endswith("1 failed: toolchain:go")
    assert "  failed toolchain:go: exit status 1" in lines


def test_json_progress_has_one_event_per_step_and_the_childs_lines(home, capsys):
    """--progress json: standard error carries {"event": ...} lines (transfer_progress.parse reads them); a child's
    output is read, not printed, and its last line is the why of a failure."""
    outputs = {"go": (0, ["downloading go", "checked sha256"]),
               "duckduckgo": (1, ["pulling", "Error: no space left on device"]), "licensed-before": (0, [""])}

    def capture(argv, on_line):
        name = argv[5]
        status, said = outputs[name]
        for line in said:
            on_line(line)
        return status, said[-1]
    status = I.main(["--all", "--groups", "toolchains,mcp", "--progress", "json"], lambda line: None,
                    run=fake_run, capture=capture)
    err = capsys.readouterr().err.splitlines()
    events = [TP.parse(line) for line in err]
    events = [e for e in events if e]
    assert status == 1
    phases = [e for e in events if e["event"] == "phase"]
    assert [(e["step"], e["steps"], e["id"]) for e in phases] == [(1, 3, "toolchain:go"), (2, 3, "mcp:duckduckgo"),
                                                                  (3, 3, "mcp:licensed-before")]
    assert (phases[0]["download"], phases[0]["disk"]) == (48_000_000, 248_000_000)
    said = [e["text"] for e in events if e["event"] == "progress"]
    assert "downloading go" in said and "Error: no space left on device" in said
    last = events[-1]
    assert last["event"] == "done" and last["ok"] is False
    assert last["done"] == ["toolchain:go", "mcp:licensed-before"] and last["failed"] == [{"id": "mcp:duckduckgo",
                                                                    "why": "Error: no space left on device"}]
    assert "toolchain:go" not in [s["id"] for s in last["skipped"]]


def test_progress_text_is_the_terminal_run_as_before(home):
    lines = []
    status = I.main(["--all", "--groups", "toolchains", "--progress", "text"], lines.append, run=fake_run,
                    call=lambda argv: 0)
    assert status == 0 and any("[1/1] toolchain:go: done" in line for line in lines)


def test_a_cancel_stops_the_step_leaves_the_rest_and_a_second_run_does_it(home):
    lines = []

    def call(argv):
        if argv[3:6] == ["mcp", "add", "duckduckgo"]:
            raise I.Cancelled(signal.SIGTERM)
        return 0
    status = I.main(["--all", "--groups", "toolchains,mcp"], lines.append, run=fake_run, call=call)
    assert status == 128 + signal.SIGTERM
    assert any("cancelled" in line for line in lines)
    assert any("not run" in line and "mcp:duckduckgo" in line for line in lines)
    assert any(line.startswith("sandbox-ai install: 1 installed") for line in lines)



def test_a_signal_between_two_steps_is_a_cancel_too(home):
    """Review 0.2.80 (e): a signal that came after one step's last line and before the next step's first (the handler
    raises where the program is) left the loop as an error: a traceback, no summary, no "not run"."""
    class Rows(dict):
        seen = 0

        def get(self, key, default=None):
            Rows.seen += 1
            if Rows.seen == 2:  # (before the second step begins)
                raise I.Cancelled(signal.SIGINT)
            return {}
    outcome = {}
    done, failed = I.install([("toolchain:go", ["toolchain", "add", "go"]), ("mcp:fetch", ["mcp", "add", "fetch"])],
                             out=lambda line: None, call=lambda argv: 0, rows=Rows(x={}), outcome=outcome)
    assert done == ["toolchain:go"] and failed == []
    assert outcome["cancelled"] == signal.SIGINT and outcome["not_run"] == ["mcp:fetch"]


def test_a_closed_progress_stream_is_a_cancel(home, monkeypatch):
    class Closed:
        def write(self, text):
            raise BrokenPipeError()

        def flush(self):
            pass
    monkeypatch.setattr(I.sys, "stderr", Closed())
    called = []
    status = I.main(["--all", "--groups", "toolchains", "--progress", "json"], lambda line: None, run=fake_run,
                    capture=lambda argv, on_line: called.append(argv) or (0, ""))
    assert status == 128 + signal.SIGPIPE and called == [], "nobody reads the progress: nothing is started"


def test_the_signal_handler_ends_the_child_and_raises_cancelled(home):
    """A real child (a shell that sleeps) is ended with its group when SIGTERM comes to the installer."""
    argv = [sys.executable, "-c",
            "import os, signal, subprocess, sys, time\n"
            "sys.path.insert(0, %r)\n"
            "import install as I\n"
            "child = subprocess.Popen(['sleep', '60'], start_new_session=True)\n"
            "I.CHILDREN.append(child)\n"
            "signal.signal(signal.SIGTERM, I.on_signal)\n"
            "os.kill(os.getpid(), signal.SIGTERM)\n"
            "time.sleep(5)\n" % str(ROOT / "sandbox")]
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    assert proc.returncode != 0 and "Cancelled" in proc.stderr, proc.stderr[-400:]


# -- through the real entry point ------------------------------------------------------------------------------------------------

def test_the_plan_through_sandbox_ai_with_no_podman(tmp_path):
    tools = tmp_path / "bin"
    tools.mkdir()
    for name, path in (("python3", sys.executable), ("readlink", shutil.which("readlink"))):
        (tools / name).symlink_to(path)
    env = {**os.environ, "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "TMPDIR": str(tmp_path), "PATH": str(tools)}
    bash = shutil.which("bash")
    run = subprocess.run([bash, str(ROOT / "sandbox-ai"), "install", "--plan", "--groups", "images", "--json"],
                         capture_output=True, text=True, timeout=120, env=env)
    assert run.returncode == 0, run.stderr
    report = json.loads(run.stdout)
    assert report["totals"]["images"]["count"] >= 14 and report["total"]["download"] > 0
    assert report["space"]["podman"]["free"] is None, "no Podman: not known"
    run = subprocess.run([bash, str(ROOT / "sandbox-ai"), "install", "--help"], capture_output=True, text=True,
                         timeout=60, env=env)
    for word in ("--plan", "--groups", "--only", "--skip", "--all-versions", "--accept-license", "--progress"):
        assert word in run.stdout, word


# -- where the sizes come from -------------------------------------------------------------------------------------------------

def load_mcp():
    spec = importlib.util.spec_from_file_location("sandbox_mcp_for_install_plan", ROOT / "sandbox" / "mcp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mcp_catalog_json_names_the_rootfs_size_the_plan_reads():
    m = load_mcp()
    entry = {"name": "binwalk", "title": "binwalk", "digest": "sha256:" + "a" * 64, "env": [],
             "rootfs": {"size": 123_456_789}, "_signature": {"state": "good"}}
    assert m.catalog_json("mcp", entry)["rootfs_size"] == 123_456_789
    assert m.catalog_json("mcp", {**entry, "rootfs": {"size": "big"}})["rootfs_size"] is None
    assert m.catalog_json("mcp", {**entry, "rootfs": {"size": True}})["rootfs_size"] is None
    assert m.catalog_json("mcp", {k: v for k, v in entry.items() if k != "rootfs"})["rootfs_size"] is None


def test_the_plans_factors_are_the_pull_checks(home):
    """An MCP server's image is about three times its rootfs archive: the number `mcp add` checks the room with."""
    m = load_mcp()
    plan = I.plan_module()
    assert plan.MCP_FACTOR == m.PULL_FACTOR and plan.MCP_UNKNOWN[1] == m.PULL_UNKNOWN
    toolchains = importlib.util.spec_from_file_location("sandbox_toolchains_for_plan_test",
                                                        ROOT / "sandbox" / "toolchains.py")
    module = importlib.util.module_from_spec(toolchains)
    toolchains.loader.exec_module(module)
    assert plan.free_space(run_with_space(home / "storage"), str(module.store()))["toolchains"]["path"] == str(module.store())
    assert I.toolchain_store() == str(module.store()), "the store the toolchain command writes to"


def test_the_list_shows_the_estimate_of_what_is_not_there_yet(home):
    lines = []
    assert I.main(["--list", "--kind", "images"], lines.append, run=fake_run) == 0
    codex = next(line for line in lines if line.startswith("  image:codex"))
    assert "~1.2 GB" in codex
    claude = next(line for line in lines if line.startswith("  image:claude"))
    assert "2.0 GB" in claude and "~" not in claude


def test_a_group_whose_sizes_nobody_knows_says_so_not_zero_bytes_and_an_empty_bracket():
    """Review 0.2.80 (e): `install --plan --groups data` said "0 B to download, 0 B on disk" and "0 B disk  ()" for the
    package guard's copy, whose download is some hundred MB that no catalog names."""
    rows = [{"id": "data:malicious-packages", "kind": "data", "title": "t", "download": None, "disk": None,
             "where": "state", "estimate": False},
            {"id": "toolchain:go", "kind": "toolchains", "title": "Go", "download": 48_000_000, "disk": 248_000_000,
             "where": "toolchains", "estimate": False}]
    import re
    plan = I.plan_module()
    only = plan.report(rows, [("data:malicious-packages", ["packages", "update"])], [], {})
    text = "\n".join(plan.lines(only))
    assert "0 B" not in text and "()" not in text, text
    assert "1 to install (size not known)" in text and re.search(r"data\s+1  size not known", text), text
    both = plan.report(rows, [("data:malicious-packages", ["packages", "update"]), ("toolchain:go", ["toolchain"])],
                       [], {})
    text = "\n".join(plan.lines(both))
    assert "2 to install: 48.0 MB to download, 248 MB on disk" in text, text
    assert re.search(r"data\s+1  size not known", text) and "()" not in text, text
    assert "(the toolchain store)" in text
