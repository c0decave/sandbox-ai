"""Review B of 0.2.75: commands that act for ANOTHER host must send that host exactly what was asked - and nothing that
names a host again (its own hosts list would be asked) or a path of this machine.

Each test is a regression of a defect found by reading the code for places that check or use this machine where the
other host was meant (fake hosts: runners that only record what they were asked; no network, no SSH)."""
import importlib.util
import subprocess
import json
from pathlib import Path

import pytest

import test_session_state as ts
from test_session_state import isolated, st  # noqa: F401 - the session folders in a temporary place
from test_llm_share import add_server, server, world  # noqa: F401 - hosts as users of their own
from test_mcp_copy import OWN_IMAGE, mc, mcp_key, two, write_config  # noqa: F401 - two hosts in one process
from test_board_bundle import here  # noqa: F401 - a machine of its own for a bundle

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_llm_review_b", ROOT / "sandbox/llm.py")
llm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(llm)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")


class Hosts:
    asked = []

    @staticmethod
    def run(host, argv, timeout=None):
        Hosts.asked.append((host, argv))
        return 0, "ok\n", ""

    run_reached = run  # (one named host is reached with the connection's fix offered: hosts.run_reached)

    @staticmethod
    def run_updated(host, argv, again=None, timeout=None, **kwargs):  # (too old there: its update offered - r9 s5a)
        return Hosts.run(host, argv, timeout)


@pytest.mark.parametrize("spelling", [["--host", "box"], ["--host=box"], ["-H", "box"], ["-Hbox"], ["--hos", "box"],
                                       ["--ho=box"]])
def test_llm_recommend_on_a_host_never_sends_the_host_option_there(spelling, monkeypatch):
    """`llm recommend -H box` was sent on as `llm recommend -H box`: the host looked for a host named box in ITS OWN
    list (an error, or - when its list has one of that name - another machine's answer, or a loop back here). Only
    `--host` spelled in full was taken out (monitor's top/stats had the same, fixed before: abbreviations)."""
    Hosts.asked = []
    monkeypatch.setattr(llm, "load_hosts_module", lambda: Hosts)
    lines = []
    assert llm.main(["recommend", *spelling, "--use-case", "coding", "--json"], out=lines.append) == 0
    assert [host for host, _ in Hosts.asked] == ["box"]
    sent = Hosts.asked[0][1]
    assert sent[:2] == ["llm", "recommend"]
    assert not any(word.startswith(("-H", "--ho")) for word in sent), sent
    assert "box" not in sent, sent
    assert "--use-case" in " ".join(sent) and "--json" in sent, sent


# --- session copy / move: HOST is ANOTHER host ----------------------------------------------------------------------

def test_session_copy_and_move_refuse_this_machine_as_the_host(tmp_path, st):
    """`session move work local` ran this machine's own sandbox-ai as the 'host': the session was imported on itself
    (or, with --replace, deleted and re-imported without the logins and caches the copy leaves out) and, for a move,
    stopped here. The host is another host of sandbox-ai hosts; this machine's own copy is `session duplicate`."""
    ts.make_session(tmp_path)
    calls = []

    def run(host, args, timeout=120):
        calls.append((host, args))
        return 0, "usage", ""
    for command in (lambda host: st.transfer(ts.m, "work", host, move=True, replace=True, run=run, out=print),
                    lambda host: ts.m.copy_to_host("work", host, replace=True, run=run, out=print)):
        for host in ("local", "", None):
            with pytest.raises(ValueError, match="another host"):
                command(host)
    assert calls == [], "nothing was asked of anyone"


# --- llm share: two machines with the same host name -------------------------------------------------------------------

def test_two_machines_with_the_same_host_name_do_not_share_one_origin(monkeypatch):
    """A copy of a shared LLM server on a host is marked "managed from ORIGIN" and is replaced or removed by whoever
    says that ORIGIN. The origin was the machine's host name: two LXC containers both called "ubuntu" (or two Macs)
    shared one origin - the second one's `llm share lms` replaced the first one's copy on the host, its `llm unshare`
    removed it. The name is now made unique once (kept in llm-shares.json, as before)."""
    import socket
    share = llm.share_module()
    monkeypatch.setattr(socket, "gethostname", lambda: "ubuntu")
    first, second = {}, {}
    one, two = share.origin_name(first), share.origin_name(second)
    assert one != two, "the same host name is no identity"
    assert one.startswith("ubuntu") and share.ORIGIN.fullmatch(one) and share.ORIGIN.fullmatch(two)
    assert share.origin_name(first) == one and first["origin"] == one, "kept: it is made once"
    kept = {"origin": "ubuntu"}  # (a file of an earlier version: its copies on the hosts carry that name)
    assert share.origin_name(kept) == "ubuntu"


def test_a_name_that_stands_for_another_machine_now_gets_the_copy_too(world, server):
    """What a share kept of each host - its copy is there, its digest - was kept by the host's NAME: ct1 edited (the
    web's host edit) to be another machine stayed "in sync" and the other machine never got the server, whether or not
    its key was meant for it. The state is kept with the address it was made for."""
    add_server(world, server)
    world.host("ct1")
    world.host("other", add=False)
    assert world.run("llm", "share", "lms", "--no-key").returncode == 0
    assert world.shares()["shares"]["lms"]["hosts"]["ct1"]["address"] == "admin@ct1:22"
    assert "lms" not in world.store("other")
    hosts_file = world.homes["local"] / ".config/sandbox-ai/hosts.json"
    hosts = json.loads(hosts_file.read_text())
    hosts["hosts"]["ct1"]["ssh"] = "admin@other"
    hosts_file.write_text(json.dumps(hosts))
    assert world.run("llm", "sync").returncode == 0
    assert world.store("other")["lms"]["shared_from"] == world.shares()["origin"], "the other machine got its copy"
    assert world.shares()["shares"]["lms"]["hosts"]["ct1"]["address"] == "admin@other:22"


def test_an_image_made_for_another_processor_is_not_sent_or_pulled_to_a_host_that_cannot_run_it(two, monkeypatch):
    """mcp copy checked the target's Podman for the image's presence and said nothing of the processor: an amd64 image
    of a laptop sent (--copy-image) or pulled (--pull-image) to an arm64 host failed only at the first start. The
    export names the image's architecture; the plan made on the target compares it with that host's own."""
    mcp_copy = mc
    with two.on("laptop"):
        write_config({"own": {"image": OWN_IMAGE}})
        monkeypatch.setattr(mcp_copy.shutil, "which", lambda name: "/usr/bin/podman")
        monkeypatch.setattr(mcp_copy.m, "image_present", lambda image, run=None: True)
        asked = []

        def podman(argv, **kwargs):
            asked.append(argv[-2])
            return subprocess.CompletedProcess(argv, 0, stdout="amd64\n" if "Architecture" in argv[-2] else "123\n")
        exported = mcp_copy.image_facts(OWN_IMAGE, podman)
        assert exported["arch"] == "amd64" and exported["size"] == 123
    with two.on("laptop"):
        document = mcp_copy.export("own")
    document["image"] = exported
    with two.on("host1"):
        monkeypatch.setattr(mcp_copy.m, "image_present", lambda image, run=None: False)
        monkeypatch.setattr(mcp_copy, "host_architecture", lambda: "arm64")
        for options in ({}, {"pull_image": True}):
            plan = mcp_copy.plan_import(document, **options)
            assert [p["kind"] for p in plan["problems"]] == ["image-arch"] or "image-arch" in [
                p["kind"] for p in plan["problems"]], plan["problems"]
        monkeypatch.setattr(mcp_copy, "host_architecture", lambda: "amd64")
        assert "image-arch" not in [p["kind"] for p in mcp_copy.plan_import(document)["problems"]]
        monkeypatch.setattr(mcp_copy, "host_architecture", lambda: None)  # (another processor: not known)
        assert "image-arch" not in [p["kind"] for p in mcp_copy.plan_import(document)["problems"]]


def test_a_home_made_for_another_processor_is_said_when_it_is_imported(tmp_path, st, monkeypatch):
    """A session's HOME holds what the agent installed in its sandbox (uv's own Pythons, ~/.cargo/bin, node's binaries:
    they go along, as gc keeps them): programs of the machine that made the archive. Copied from an x86_64 laptop to an
    aarch64 host they are the wrong ones, and nothing said so. The manifest names the processor; the import says it."""
    import platform
    ts.make_session(tmp_path)
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    result, out = ts.export(st, tmp_path)
    assert ts.members(out)["work/manifest.json"] and json.loads(ts.members(out)["work/manifest.json"])["machine"] \
        == "amd64"
    same = st.import_archive(ts.m, out, "same", check=True)
    assert not [w for w in same["warnings"] if "processor" in w]
    monkeypatch.setattr(platform, "machine", lambda: "aarch64")
    other = st.import_archive(ts.m, out, "other", check=True)
    said = [w for w in other["warnings"] if "processor" in w]
    assert len(said) == 1 and "amd64" in said[0] and "arm64" in said[0], other["warnings"]


def test_a_bundle_image_of_another_processor_is_a_problem_of_the_import_that_would_load_it(here, monkeypatch):
    """`board export --images` saves the images of this machine; the entry names their processor, and the import on a
    machine of another one says that the image does not run there (it is loaded only with --images)."""
    import test_board_bundle as tb
    bb = tb.bb
    data = tb.oci_archive([tb.OWN_IMAGE])
    parts = tb.bundle_of([])["parts"]
    parts["mcp"] = [tb.own_server()]
    entry = {**tb.image_entry(tb.OWN_IMAGE, "mcp:own", data), "arch": "amd64"}
    document = tb.bundle_of(["--mcp", "own"], images=[entry], parts=parts)
    monkeypatch.setattr(bb.mcp_copy(), "host_architecture", lambda: "arm64")
    received = tb.received_with(document, data)
    try:
        loading = bb.plan_import(received, bb.Choices(images=True), secrets=set())
        assert any(p["kind"] == "image-arch" and "amd64" in p["text"] and "arm64" in p["text"]
                   for p in loading["problems"]), loading["problems"]
        plain = bb.plan_import(received, bb.Choices(), secrets=set())
        assert not any(p["kind"] == "image-arch" for p in plain["problems"]), "not loaded: nothing to refuse"
        monkeypatch.setattr(bb.mcp_copy(), "host_architecture", lambda: "amd64")
        assert not any(p["kind"] == "image-arch" for p in bb.plan_import(
            received, bb.Choices(images=True), secrets=set())["problems"])
    finally:
        received.close()


def test_an_exported_image_names_its_processor_and_a_bundle_names_no_other_than_two(here, monkeypatch, tmp_path):
    """The export side of the 0.2.76 review (c3588bd5e): `board export --images` asks Podman for each saved image's
    processor and writes it into the entry (the import on another machine compares it); a bundle whose entry names
    any other processor is not described as an export describes one."""
    import test_board_bundle as tb
    bb = tb.bb
    parts = tb.bundle_of([])["parts"]
    parts["mcp"] = [tb.own_server()]
    bundle = tb.bundle_of(["--mcp", "own"], parts=parts)
    monkeypatch.setattr(bb.mcp_copy(), "spool_folder", lambda: str(tmp_path))

    def podman(command, **options):
        if command[1] == "save":
            options["stdout"].write(b"archive")
            return subprocess.CompletedProcess(command, 0, b"", b"")
        assert command[:3] == ["podman", "image", "inspect"] and command[-1] == OWN_IMAGE, command
        return subprocess.CompletedProcess(command, 0, "arm64\n", "")

    saved, folder = bb.save_images(bundle, out=lambda text: None, run=podman)
    try:
        assert bundle["images"][0]["arch"] == "arm64" and saved[0][2] is bundle["images"][0]
    finally:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
    assert bb.checked_bundle({**bundle, "images": [{**bundle["images"][0], "arch": "arm64"}]})
    with pytest.raises(ValueError, match="not described as an export describes one"):
        bb.checked_bundle({**bundle, "images": [{**bundle["images"][0], "arch": "sparc"}]})


# --- top --host HOST --watch -----------------------------------------------------------------------------------------------

def test_top_watch_on_a_host_looks_again_and_again_instead_of_one_command_that_never_ends(monkeypatch):
    """`top --host box --watch` sent the whole command (with --watch: it never ends) over SSH, whose answer is read at
    the end only and cut at 120 s: nothing was ever shown, then 'no answer within 120 s'. Each look is one short
    command there, every S seconds here."""
    spec = importlib.util.spec_from_file_location("sandbox_monitor_review_b", ROOT / "sandbox/monitor.py")
    monitor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(monitor)
    asked, slept = [], []

    def on_host(host, argv, out=print, err=None):
        asked.append((host, argv))
        out(f"look {len(asked)}")
        return 0

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 2:
            raise KeyboardInterrupt
    monkeypatch.setattr(monitor, "on_host", on_host)
    lines = []
    assert monitor.top_main(["--host", "box", "--watch", "3", "--sort", "mem"], out=lines.append, sleep=sleep,
                            clear=lambda: lines.append("--clear--")) == 0
    assert asked == [("box", ["top", "--sort", "mem"])] * 2 and slept == [3.0, 3.0]
    assert lines == ["--clear--", "look 1", "--clear--", "look 2"]
    asked.clear()
    slept.clear()
    lines.clear()
    assert monitor.top_main(["--hos=box", "--json", "--watch"], out=lines.append, sleep=sleep) == 0
    assert asked == [("box", ["top", "--json"])] * 2 and slept == [5.0, 5.0] and "--clear--" not in lines


# --- a version of a host that was remembered is said to be remembered -----------------------------------------------------

def test_a_remembered_old_version_of_a_host_is_said_to_be_one_that_can_be_read_again(monkeypatch):
    """mcp copy refused a host as too old from the version `hosts list` found LAST (never asked now): a host that
    updated itself since (its own update mode) stayed refused, and nothing said the version was an old reading."""
    spec = importlib.util.spec_from_file_location("sandbox_mcp_copy_review_b", ROOT / "sandbox/mcp_copy.py")
    mc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mc)

    class Hosts:
        LOCAL = "local"

        @staticmethod
        def older_than(name, since, path=None, verify=False):
            return "0.1.90"

        @staticmethod
        def update_offered(name, message, again=None, **kwargs):  # (nobody to ask here: the refusal stands - r8 C8-4)
            return False
    monkeypatch.setattr(mc, "_hosts", Hosts)
    with pytest.raises(mc.TooOld, match=r"as sandbox-ai hosts list last found it.*hosts list --refresh"):
        mc.check_version("box")
