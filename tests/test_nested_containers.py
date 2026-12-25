"""--nested-containers (the agent runs containers itself) and --tmp-size (the size of /tmp): the options, the command
line they give the agent's container, where they are refused (Bubblewrap, --podman-url, behind Tor, the strict security
modes, the administrator's policy, no /dev/net/tun), the dry-run plan, the session's configuration and environment,
and the supervisor's part (runtime.py): the agent's user namespace and its ID map, which never maps the proxy's,
PulseAudio's or tor's ID, Firejail's filter, the guard entering the namespace. tests/test_nested_containers_live.py
runs a real sandbox with Podman inside."""
import json
import os
from pathlib import Path
import random
import time

import pytest

import test_feature_matrix as fm
from test_feature_matrix import m  # noqa: F401  (fixture)

s = fm.s
rt = s.RUNTIME
RESERVED = [1, 2, 950, 951, 952, 953]  # the proxy's, PulseAudio's and tor's IDs, Tor Browser's group, the HTTP/3
# gateway's, the session browser's (its sockets are named the browser's in the questions: review D2)
SUBUIDS = [(0, 1000, 1), (1, 100000, 65536)]  # rootless Podman's own map: your user, then 65536 subordinate IDs


@pytest.fixture
def devices(monkeypatch):
    """/dev/fuse and /dev/net/tun as this host had them (the test machine may lack them); returns the set to change."""
    present = set(s.NESTED_DEVICES)
    real = os.path.exists
    monkeypatch.setattr(s.os.path, "exists", lambda path: str(path) in present if str(path) in s.NESTED_DEVICES
                        else real(path))
    return present


def parsed(*options, agent="claude"):
    return s.parse_args([agent, "--no-config", *options])


# --- the options --------------------------------------------------------------------------------------------------

def test_the_options_have_short_forms_topics_and_count_as_weakening():
    a = s.parse_args(["claude", "-ct", "-ts", "6g"])
    assert a.nested_containers is True and a.tmp_size == "6g"
    groups = dict(s.HELP_GROUPS)
    assert "--nested-containers" in groups["Engine"] and "--tmp-size" in groups["Hardware and limits"]
    assert {"--nested-containers", "--tmp-size"} <= s.MODES.WEAKENING_OPTIONS
    assert s.parse_args(["claude"]).nested_containers is False and s.parse_args(["claude"]).tmp_size is None
    text = s.build_parser().format_help()
    assert "-ct, --nested-containers" in text and "-ts, --tmp-size SIZE" in text


def test_the_reserved_ids_are_the_proxys_pulseaudios_and_tors():
    assert s.nested_reserved_ids() == RESERVED
    assert rt.PROXY_UID == 1 and rt.AUDIO_UID == 2 and s.load_vpn_module().runtime().TOR_UID == 950


# --- the command line ---------------------------------------------------------------------------------------------

def test_the_container_gets_setfcap_and_the_devices_and_nothing_without_the_option(devices):
    session, home = Path("/tmp/session"), Path("/tmp/home")
    _, plain = s.pod_commands(parsed(), "agent-x", session, home)
    _, run = s.pod_commands(parsed("--nested-containers"), "agent-x", session, home)
    assert "SETFCAP" not in plain and "/dev/fuse" not in plain and "/dev/net/tun" not in plain
    assert run[run.index("SETFCAP") - 1] == "--cap-add"
    assert run[run.index("/dev/fuse") - 1] == "--device" and run[run.index("/dev/net/tun") - 1] == "--device"
    # Everything else stays as it was: the same capabilities, no privileged mode, seccomp left to Firejail.
    # (the host's folders are nosuid in every run: test_every_host_folder_is_mounted_nosuid_in_a_nested_run)
    stripped = list(run)
    dropin = next(i for i, x in enumerate(stripped) if s.NESTED_CONF_DROPIN in x)  # (the engines' configuration)
    del stripped[dropin - 1:dropin + 1]
    for value in ("SETFCAP", "/dev/fuse", "/dev/net/tun"):
        index = stripped.index(value)
        del stripped[index - 1:index + 1]
    assert stripped == plain
    assert "--privileged" not in run and not any(x.startswith("--security-opt=unmask") for x in run)


def test_without_dev_fuse_the_images_are_stored_by_copying(devices):
    devices.discard("/dev/fuse")
    a = parsed("--nested-containers")
    assert s.nested_devices(a) == ["/dev/net/tun"] and s.nested_storage(a) == "vfs"
    files = s.nested_files(a)
    assert 'driver = "vfs"' in files["containers/storage.conf"] and "fuse-overlayfs" not in files["containers/storage.conf"]
    assert "/dev/fuse" not in s.pod_commands(a, "agent-x", Path("/tmp/s"), Path("/tmp/h"))[1]


def test_the_engines_configuration(devices):
    files = s.nested_files(parsed("--nested-containers"))
    containers, storage = files["containers/containers.conf"], files["containers/storage.conf"]
    # The containers share the agent's network namespace: its firewall and proxy (a bridge would need the
    # sandbox's NET_ADMIN, which the agent has not).
    assert 'netns = "host"' in containers and 'cgroups = "disabled"' in containers
    assert 'cgroup_manager = "cgroupfs"' in containers and "keyring = false" in containers
    assert 'driver = "overlay"' in storage and 'mount_program = "/usr/bin/fuse-overlayfs"' in storage
    assert f'graphroot = "{s.NESTED_GRAPHROOT}"' in storage and s.NESTED_GRAPHROOT.startswith("/tmp/")
    # containers.conf as a drop-in over the image's own (CONTAINERS_CONF would replace it: Podman then missed the
    # distribution's network backend and helper paths, "no such file or directory" in CI); storage.conf replaced.
    assert set(s.NESTED_ENV) == {"CONTAINERS_STORAGE_CONF", "BUILDAH_ISOLATION"} and "CONTAINERS_CONF" not in s.NESTED_ENV
    assert s.NESTED_CONF_DROPIN.startswith("/etc/containers/containers.conf.d/")


def test_the_drop_in_is_mounted_read_only_over_the_images_own_configuration(devices, tmp_path):
    session = tmp_path / "session"
    _, run = s.pod_commands(parsed("--nested-containers"), "agent-x", session, tmp_path / "home")
    assert f"type=bind,src={session / 'containers' / 'containers.conf'},dst={s.NESTED_CONF_DROPIN},ro,nodev,nosuid" \
        in run
    _, plain = s.pod_commands(parsed(), "agent-x", session, tmp_path / "home")
    assert not any(s.NESTED_CONF_DROPIN in x for x in plain)


# --- --tmp-size ---------------------------------------------------------------------------------------------------

def tmpfs_options(run):
    return [x for x in run if x.startswith(("--tmpfs=/tmp:", "--tmpfs=/var/tmp:"))]


def test_tmp_size_sets_both_tmpfs_and_the_default_is_half_the_memory(monkeypatch):
    monkeypatch.setattr(s, "enforced_limits", lambda a: ({"memory": "8g"}, []))
    _, run = s.pod_commands(parsed(), "agent-x", Path("/tmp/s"), Path("/tmp/h"))
    assert tmpfs_options(run) == [f"--tmpfs=/tmp:rw,nosuid,nodev,size={4 << 30}",
                                  f"--tmpfs=/var/tmp:rw,nosuid,nodev,size={4 << 30}"]
    _, run = s.pod_commands(parsed("--tmp-size", "6g"), "agent-x", Path("/tmp/s"), Path("/tmp/h"))
    assert tmpfs_options(run) == [f"--tmpfs=/tmp:rw,nosuid,nodev,size={6 << 30}",
                                  f"--tmpfs=/var/tmp:rw,nosuid,nodev,size={6 << 30}"]
    # Also where the memory limit is not enforced (no systemd user session): the size asked for holds.
    monkeypatch.setattr(s, "enforced_limits", lambda a: ({}, []))
    assert s.tmp_mount_size(parsed("--tmp-size", "512m")) == f",size={512 << 20}"
    assert s.tmp_mount_size(parsed()) == ""


@pytest.fixture
def host_of_16g(monkeypatch):
    """This host: 16 GiB of memory, a local engine."""
    monkeypatch.setattr(s, "host_memory", lambda path=None: 16 << 30)
    monkeypatch.setattr(s, "local_engine", lambda a: True)


@pytest.mark.parametrize("options,message", [
    (["--tmp-size", "12"], "at least 16m"),
    (["--tmp-size", "16777215"], "at least 16m"),
    (["--tmp-size", "lots"], "a size such as 6g or 512m, or a number of bytes"),
    (["--tmp-size", "1.5g"], "a size such as 6g or 512m, or a number of bytes"),
    (["--tmp-size", "5g"], r"more than half the memory limit 8g: /tmp and /var/tmp each get it"),
    (["--tmp-size", "12g", "--memory", "16g"], "more than half the memory limit 16g"),
    (["--tmp-size", "4294967297"], "more than half the memory limit 8g"),  # bytes: one more than 4g
    (["--tmp-size", "5g", "--memory", "none"], r"more than a quarter of this host's memory \(16384 MiB"),
    (["--tmp-size", "2g", "--backend", "bwrap"], "needs the Podman backend"),
])
def test_tmp_size_refusals(options, message, host_of_16g):
    with pytest.raises(ValueError, match=message):
        s.check_tmp_size(parsed(*options))


def test_tmp_size_within_half_the_memory_bytes_included(host_of_16g):
    """/tmp and /var/tmp each get --tmp-size: together they stay within the memory limit (the host's half with
    --memory none). A number without a unit is bytes."""
    for options in (["--tmp-size", "4g"], ["--tmp-size", "8g", "--memory", "16g"], ["--tmp-size", "4g", "--memory",
                    "none"], ["--tmp-size", "16m"], ["--tmp-size", str(16 << 20)], ["--tmp-size", str(4 << 30)]):
        s.check_tmp_size(parsed(*options))
    assert s.tmp_mount_size(parsed("--tmp-size", str(1 << 30))) == f",size={1 << 30}"


def test_without_a_memory_limit_each_tmpfs_gets_a_quarter_of_the_host(host_of_16g, monkeypatch):
    assert s.tmp_mount_size(parsed("--memory", "none")) == f",size={4 << 30}"
    monkeypatch.setattr(s, "host_memory", lambda path=None: None)  # unreadable: the kernel's default
    assert s.tmp_mount_size(parsed("--memory", "none")) == ""
    meminfo = Path(__file__).resolve().parent / "golden"  # any directory: not a meminfo
    assert s.host_memory(meminfo) is None


# --- refusals -----------------------------------------------------------------------------------------------------

def test_refused_with_bubblewrap_podman_url_tor_and_without_a_tun_device(devices):
    with pytest.raises(ValueError, match="needs the Podman backend"):
        s.check_nested(parsed("--nested-containers", "--backend", "bwrap"))
    with pytest.raises(ValueError, match="--podman-url"):
        s.check_nested(parsed("--nested-containers", "--podman-url", "unix:///tmp/p.sock"))
    tor = parsed("--nested-containers")
    tor.vpn, tor.vpn_profile = "anon", {"type": "tor"}
    with pytest.raises(ValueError, match=r"refused behind Tor \(--vpn anon\)"):
        s.check_nested(tor)
    wireguard = parsed("--nested-containers")
    wireguard.vpn, wireguard.vpn_profile = "corp", {"type": "wireguard"}
    s.check_nested(wireguard)  # its kill switch knows the VPN's packets by a mark the agent cannot set
    devices.discard("/dev/net/tun")
    with pytest.raises(ValueError, match="needs /dev/net/tun"):
        s.check_nested(parsed("--nested-containers"))
    s.check_nested(parsed())  # without the option nothing is checked


def test_a_start_behind_tor_is_refused_after_the_vpns_own_check(m, devices, monkeypatch):
    if m.backend != "podman":
        m.refused("--nested-containers", match="needs the Podman backend")
        return

    def tor_profile(a):
        a.vpn_profile = {"type": "tor"}
    monkeypatch.setattr(m.vpn, "validate", tor_profile)
    m.refused("--nested-containers", match="refused behind Tor")


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_the_strict_modes_refuse_it(m, mode, devices):
    m.refused("--mode", mode, "--nested-containers",
              match=rf"--nested-containers widens the security mode {mode} .*choose a laxer mode: --mode medium")


def test_the_administrators_policy_can_forbid_it(m, devices):
    m.policy(forbid=["--nested-containers"])
    m.refused("--nested-containers", match=r"--nested-containers is not allowed by the administrator's policy")
    m.policy(forbid=["--tmp-size"])
    m.refused("--tmp-size", "2g", match=r"--tmp-size is not allowed by the administrator's policy")


# --- a whole start (the backend a recorder) -----------------------------------------------------------------------

def test_a_start_hands_the_supervisor_the_namespace_and_the_agent_the_engines(m, devices):
    if m.backend != "podman":
        m.refused("--nested-containers", match="needs the Podman backend")
        return
    plain = m.run()
    assert "nested" not in plain.config and "CONTAINERS_STORAGE_CONF" not in plain.env and plain.containers == {}
    run = m.run("--nested-containers", "--tmp-size", "3g")
    assert run.config["nested"] == {"reserved": RESERVED, "writable": ["/work", "/root"]}
    assert {key: run.env[key] for key in s.NESTED_ENV} == s.NESTED_ENV
    assert set(run.containers) == {"containers.conf", "storage.conf"}
    assert 'netns = "host"' in run.containers["containers.conf"]
    assert "SETFCAP" in run.command and "/dev/net/tun" in run.command
    assert f"--tmpfs=/tmp:rw,nosuid,nodev,size={3 << 30}" in run.command
    assert "--nested-containers: the agent may run containers" in run.err
    # The firewall and the proxy are the same as without it: nothing is opened for the containers.
    assert run.firewall == plain.firewall


def test_the_dry_run_plan_shows_it(m, devices):
    if m.backend != "podman":
        assert m.plan()["nested_containers"] is None and m.plan()["tmp_size"] is None
        return
    plain = m.plan()
    assert plain["nested_containers"] is None and plain["tmp_size"] == 4 << 30  # half of the default 8g
    plan = m.plan("--nested-containers", "--tmp-size", "3g")
    nested = plan["nested_containers"]
    assert plan["tmp_size"] == 3 << 30
    assert nested["reserved_ids"] == RESERVED and nested["capabilities_added"] == ["SETFCAP"]
    assert nested["devices"] == ["/dev/fuse", "/dev/net/tun"] and nested["storage"]["driver"] == "overlay"
    assert "mount" in nested["seccomp"] and "ptrace" not in nested["seccomp"]
    assert nested["environment"] == s.NESTED_ENV and "firewall" in nested["network"]


# --- the supervisor: the agent's user namespace -------------------------------------------------------------------

def covered(extents, side):
    """The IDs a map covers inside (SIDE 0) or outside (SIDE 1)."""
    return {value for extent in extents for value in range(extent[side], extent[side] + extent[2])}


def test_the_id_map_of_the_agents_namespace():
    extents = rt.nested_id_map(SUBUIDS, RESERVED)
    # 0 stays the agent (your user on the host); the reserved IDs inside are the two IDs above "nobody"; 950 to 953
    # are not mapped (no third spare ID); every other ID up to nobody is itself.
    assert extents == [(0, 0, 1), (1, 65535, 2), (3, 3, 947), (954, 954, 64581)]
    assert rt.id_map_text(extents) == "0 0 1\n1 65535 2\n3 3 947\n954 954 64581\n"
    outside = covered(extents, 1)
    assert not outside & set(RESERVED) and 65534 in outside and 0 in outside
    assert covered(extents, 0) == set(range(65535)) - {950, 951, 952, 953}


def test_the_reserved_ids_are_never_mapped_whatever_the_sandboxs_map():
    rng = random.Random(1234)
    for _ in range(300):
        own, inside = [(0, 1000, 1)], 1
        for _ in range(rng.randint(0, 4)):
            count = rng.randint(1, 70000)
            own.append((inside, 200000 + inside, count))
            inside += count + rng.choice([0, 0, 5])
        reserved = rng.sample(range(1, 70000), rng.randint(0, 5)) + RESERVED
        extents = rt.nested_id_map(own, reserved)
        sandbox = covered([(i, i, c) for i, _, c in own], 1)
        outside, inner = covered(extents, 1), covered(extents, 0)
        assert not outside & set(reserved), (own, reserved)
        assert outside <= sandbox  # only IDs the sandbox has
        assert len(outside) == len(inner) == sum(c for _, _, c in extents)  # one to one
        assert (0, 0, 1) == extents[0] or extents[0][:2] == (0, 0)
        assert all(not rt.mapped_outside(extents, r) for r in reserved)


def test_a_map_without_root_is_refused():
    with pytest.raises(RuntimeError, match="maps no root"):
        rt.nested_id_map([(1, 100000, 65536)], RESERVED)
    assert rt.parse_id_map("         0       1000          1\n         1     100000      65536\n") == SUBUIDS


def test_firejails_filter_lets_the_engines_mount_and_keeps_the_rest_blocked(monkeypatch):
    monkeypatch.setattr(rt.subprocess, "run", lambda *a, **kw: type("R", (), {"stdout": ""})())
    plain, nested = rt.firejail_command({}), rt.firejail_command({}, nested=True)
    assert "--seccomp" in plain and rt.NESTED_SECCOMP not in plain
    assert "--seccomp" not in nested and rt.NESTED_SECCOMP in nested
    assert [x for x in nested if x != rt.NESTED_SECCOMP] == [x for x in plain if x != "--seccomp"]
    released = rt.NESTED_SECCOMP.partition("=")[2].split(",")
    assert all(name.startswith("!") for name in released)  # exceptions to Firejail's default list, nothing else
    assert {"!mount", "!umount2", "!pivot_root"} <= set(released)
    for kept in ("ptrace", "keyctl", "bpf", "init_module", "kexec_load", "process_vm_readv", "userfaultfd"):
        assert f"!{kept}" not in released
    assert "--caps.drop=all" in nested and "--nonewprivs" in nested


class FakeLibc:
    def __init__(self, setns=0, unshare=0):
        self.calls, self._setns, self._unshare = [], setns, unshare

    def setns(self, fd, kind):
        self.calls.append(("setns", kind))
        return self._setns

    def unshare(self, kind):
        self.calls.append(("unshare", kind))
        return self._unshare

    def mount(self, source, target, fstype, flags, data):
        self.calls.append(("mount", os.fsdecode(source), os.fsdecode(target), fstype, flags.value, data))
        return 0


def fake_proc(tmp_path, uid_map, gid_map=None):
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "self" / "uid_map").write_text(uid_map)
    (proc / "self" / "gid_map").write_text(gid_map or uid_map)
    return proc


def test_the_guard_enters_the_namespace_and_checks_its_map(tmp_path):
    userns = tmp_path / "userns"
    userns.write_text("")
    good = rt.id_map_text(rt.nested_id_map(SUBUIDS, RESERVED))
    libc = FakeLibc()
    run = tmp_path / "run"
    run.mkdir()
    present = tmp_path / "sys"
    (present / "fs" / "cgroup").mkdir(parents=True)
    rt.enter_nested_userns(RESERVED, userns, libc, fake_proc(tmp_path / "good", good),
                           run_dirs=(str(run / "libpod"), str(run / "containers" / "storage")), sys_root=present,
                           mqueue=tmp_path / "no-mqueue")
    # Podman's run state exists before its first command (`podman import -` wrote into a missing /run/libpod).
    assert (run / "libpod").is_dir() and (run / "containers" / "storage").is_dir()
    assert rt.NESTED_RUN_DIRS == ("/run/libpod", "/run/containers/storage")
    # Its own user namespace first, then a mount namespace and an IPC namespace of it (where the engines may mount,
    # mqueue included).
    assert libc.calls == [("setns", rt.CLONE_NEWUSER), ("unshare", rt.CLONE_NEWNS),
                          ("unshare", rt.CLONE_NEWIPC)]  # (a /sys there already, no /dev/mqueue to mount on)
    with pytest.raises(RuntimeError, match=r"maps the reserved IDs \[1, 2, 950, 951, 952, 953\]"):
        rt.enter_nested_userns(RESERVED, userns, FakeLibc(), fake_proc(tmp_path / "all", "0 0 65537\n"))
    with pytest.raises(RuntimeError, match=r"gid_map maps the reserved IDs \[950\]"):
        rt.enter_nested_userns(RESERVED, userns, FakeLibc(), fake_proc(tmp_path / "gid", good, good + "950 950 1\n"))
    with pytest.raises(OSError, match="cannot enter the agent's user namespace"):
        rt.enter_nested_userns(RESERVED, userns, FakeLibc(setns=-1), fake_proc(tmp_path / "fail", good))
    with pytest.raises(OSError, match="no mount namespace of the agent's own"):
        rt.enter_nested_userns(RESERVED, userns, FakeLibc(unshare=-1), fake_proc(tmp_path / "nomount", good))
    # A map that names a reserved ID stops it before any mount namespace is made.
    refused = FakeLibc()
    with pytest.raises(RuntimeError):
        rt.enter_nested_userns(RESERVED, userns, refused, fake_proc(tmp_path / "early", "0 0 3\n"))
    assert refused.calls == [("setns", rt.CLONE_NEWUSER)]


def test_the_agent_gets_an_ipc_namespace_of_its_own_where_mqueue_can_be_mounted(tmp_path, capsys):
    """crun mounts mqueue for a container ("mount `mqueue` to `dev/mqueue`: Operation not permitted" on GitHub's
    runner): the kernel lets only a holder of CAP_SYS_ADMIN in the user namespace that owns the IPC namespace do that,
    and the sandbox's IPC namespace is the pod's. The guard gives the agent one of its own user namespace (stricter,
    too: no System V IPC shared with the supervisor) and a fresh mqueue at /dev/mqueue for it."""
    userns = tmp_path / "userns"
    userns.write_text("")
    good = rt.id_map_text(rt.nested_id_map(SUBUIDS, RESERVED))
    present = tmp_path / "sys"
    (present / "fs" / "cgroup").mkdir(parents=True)
    mqueue = tmp_path / "mqueue"
    mqueue.mkdir()
    libc = FakeLibc()
    rt.enter_nested_userns(RESERVED, userns, libc, fake_proc(tmp_path / "p1", good), run_dirs=(), sys_root=present,
                           mqueue=mqueue)
    flags = rt.MS_NOSUID | rt.MS_NODEV | rt.MS_NOEXEC
    assert libc.calls == [("setns", rt.CLONE_NEWUSER), ("unshare", rt.CLONE_NEWNS), ("unshare", rt.CLONE_NEWIPC),
                          ("mount", "mqueue", str(mqueue), b"mqueue", flags, None)]
    assert rt.CLONE_NEWIPC == 0x08000000

    class NoIpc(FakeLibc):  # an IPC namespace that cannot be had: said, and the run goes on (containers may fail)
        def unshare(self, kind):
            self.calls.append(("unshare", kind))
            return -1 if kind == rt.CLONE_NEWIPC else 0
    refused = NoIpc()
    rt.enter_nested_userns(RESERVED, userns, refused, fake_proc(tmp_path / "p2", good), run_dirs=(), sys_root=present,
                           mqueue=mqueue)
    assert [call[0] for call in refused.calls] == ["setns", "unshare", "unshare"], "no mqueue mount without it"
    assert "no IPC namespace of its own" in capsys.readouterr().err

    class NoMount(FakeLibc):  # mqueue that cannot be mounted: the old one stays, the run goes on
        def mount(self, *args):
            self.calls.append(("mount",))
            return -1
    rt.enter_nested_userns(RESERVED, userns, NoMount(), fake_proc(tmp_path / "p3", good), run_dirs=(),
                           sys_root=present, mqueue=mqueue)
    assert "no mqueue of its own" in capsys.readouterr().err


def test_the_containers_conf_keeps_a_private_ipc_namespace_and_says_why(devices):
    containers = s.nested_files(parsed("--nested-containers"))["containers/containers.conf"]
    assert 'ipcns = "private"' in containers and "mqueue" in containers


def test_x_without_mit_shm_for_an_agent_with_an_ipc_namespace_of_its_own(devices):
    """Xvfb's shared memory is System V IPC of the sandbox's namespace, which the nested agent's X clients no longer
    reach: the display offers no MIT-SHM then (clients draw through the socket), as for the browser's display."""
    assert s.gui_config(parsed("--nested-containers", "--gui"))["no_shm"] is True
    assert "no_shm" not in s.gui_config(parsed("--gui"))


def test_the_live_test_names_the_runners_mqueue_refusal_as_a_known_limitation():
    """tests/test_nested_containers_live.py: a container run that crun refuses with the mqueue EPERM - while the agent
    has an IPC namespace of its own - is skipped with that reason (the CI job "nested" takes that one skip as a
    warning: that runner cannot run it); any other failure stays a failure."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("nested_live_for_unit_test",
                                                  Path(__file__).resolve().parent / "test_nested_containers_live.py")
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    refused = "failed:Error: crun: mount `mqueue` to `dev/mqueue`: Operation not permitted: OCI permission denied"
    reason = live.known_limitation({"run": refused, "ipc": "own"})
    assert reason and reason.startswith(live.KNOWN_LIMITATION) and "mqueue" in reason
    assert live.known_limitation({"run": refused, "ipc": "shared"}) is None, "only once sandbox-ai did its part"
    assert live.known_limitation({"run": "hello", "ipc": "own"}) is None
    assert live.known_limitation({"run": "failed:Error: no such file or directory", "ipc": "own"}) is None
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
    nested = workflow[workflow.index("\n  nested:"):]
    nested = nested[:nested.index("\n  services:")]
    assert live.KNOWN_LIMITATION in nested and "::warning" in nested, "the job takes exactly that skip"


def test_the_supervisor_makes_the_namespace_keeps_it_and_hides_a_fresh_proc(tmp_path, monkeypatch):
    """nested_setup with a fake libc and /proc: the child unshares, the maps are written to its /proc entries, its
    namespace is bound to NESTED_USERNS; proc and sysfs are mounted below NESTED_HIDDEN, then covered."""
    proc = fake_proc(tmp_path, rt.id_map_text(SUBUIDS))
    monkeypatch.setattr(rt, "NESTED_DIR", tmp_path / "nested")
    monkeypatch.setattr(rt, "NESTED_USERNS", tmp_path / "nested" / "userns")
    monkeypatch.setattr(rt, "NESTED_HIDDEN", tmp_path / "nested" / "hidden")
    real_fork = os.fork
    children = []

    def fork():
        pid = real_fork()
        if pid:
            children.append(pid)
            (proc / str(pid) / "ns").mkdir(parents=True)
        return pid
    monkeypatch.setattr(rt.os, "fork", fork)
    libc = FakeLibc()
    rt.nested_setup(RESERVED, libc, proc)
    pid = children[0]
    expected = rt.id_map_text(rt.nested_id_map(SUBUIDS, RESERVED))
    assert (proc / str(pid) / "uid_map").read_text() == expected == (proc / str(pid) / "gid_map").read_text()
    mounts = [call for call in libc.calls if call[0] == "mount"]
    nested = tmp_path / "nested"
    assert mounts[0] == ("mount", str(proc / str(pid) / "ns" / "user"), str(nested / "userns"), None, rt.MS_BIND,
                         None)
    hidden = nested / "hidden"
    flags = rt.MS_NOSUID | rt.MS_NODEV | rt.MS_NOEXEC
    assert mounts[1] == ("mount", "proc", str(hidden / "proc"), b"proc", flags, None)
    assert mounts[2] == ("mount", "sysfs", str(hidden / "sys"), b"sysfs", flags | rt.MS_RDONLY, None)
    # Last: the tmpfs over them (read-only, mode 000), so that the agent sees neither.
    assert mounts[3] == ("mount", "tmpfs", str(hidden), b"tmpfs", flags | rt.MS_RDONLY, b"size=4k,mode=000")
    assert len(mounts) == 4


def test_the_supervisor_stops_when_the_namespace_cannot_be_made(tmp_path, monkeypatch):
    proc = fake_proc(tmp_path, rt.id_map_text(SUBUIDS))
    monkeypatch.setattr(rt, "NESTED_DIR", tmp_path / "nested")
    monkeypatch.setattr(rt, "NESTED_USERNS", tmp_path / "nested" / "userns")
    with pytest.raises(RuntimeError, match="could not be made"):
        rt.nested_setup(RESERVED, FakeLibc(unshare=-1), proc)


def test_the_guard_enters_it_only_for_a_nested_start(tmp_path, monkeypatch):
    entered, executed = [], []
    config = tmp_path / "config.json"
    monkeypatch.setattr(rt, "SESSION_CONFIG", config)
    monkeypatch.setattr(rt, "verify_inner", lambda before, current: None)
    monkeypatch.setattr(rt, "enter_nested_userns", lambda reserved: entered.append(reserved))
    monkeypatch.setattr(rt.os, "chdir", lambda path: None)
    monkeypatch.setattr(rt.os, "execvpe", lambda cmd, args, env: executed.append(args))
    for nested in (None, {"reserved": RESERVED}):
        config.write_text(rt.json.dumps({"probe": False, "env": {}, "command": ["claude"], "tmux": None,
                                         **({"nested": nested} if nested else {})}))
        rt.inner_guard({})
    assert entered == [RESERVED] and executed == [["claude"], ["claude"]]


def test_the_supervisor_calls_it_before_firejail_and_firejail_gets_the_filter():
    """inner_bootstrap's order, read from its source: the namespace first (a child is forked while no thread runs),
    Firejail's command with the nested filter."""
    import ast
    import inspect
    import textwrap
    source = inspect.getsource(rt.inner_bootstrap)
    assert source.index("nested_setup(") < source.index("namespace_state()") < source.index("start_loggers(")
    # (by its arguments, not its text: other keywords may follow - shutdown=, since sessions end with their guard)
    calls = [node for node in ast.walk(ast.parse(textwrap.dedent(source))) if isinstance(node, ast.Call)
             and getattr(node.func, "id", None) == "firejail_command"]
    assert len(calls) == 1, "Firejail's command is made once"
    nested = {k.arg: ast.unparse(k.value) for k in calls[0].keywords}.get("nested")
    assert nested == "bool(nested)", "the nested filter goes to Firejail whenever the run is nested"


def test_a_host_that_restricts_user_namespaces_is_named_with_the_way_out(tmp_path, monkeypatch, devices):
    restriction = tmp_path / "apparmor_restrict_unprivileged_userns"
    monkeypatch.setattr(s, "USERNS_RESTRICTION", restriction)
    monkeypatch.setattr(s, "local_engine", lambda a: True)
    a = parsed("--nested-containers")
    assert len(s.nested_notes(a)) == 2  # no such file: no restriction
    restriction.write_text("0\n")
    assert len(s.nested_notes(a)) == 2
    restriction.write_text("1\n")
    notes = s.nested_notes(a)
    assert len(notes) == 3 and "sysctl -w kernel.apparmor_restrict_unprivileged_userns=0" in notes[2]
    assert s.nested_notes(parsed()) == []



# --- what one of the agent's other IDs leaves in the host's folders ---------------------------------------------

def test_every_host_folder_is_mounted_nosuid_in_a_nested_run(devices, tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    options = ("--mount", f"{data}:/mnt/data:rw", "--workspace", str(tmp_path / "w"))
    (tmp_path / "w").mkdir()
    _, plain = s.pod_commands(parsed(*options), "agent-x", tmp_path / "session", tmp_path / "home")
    _, run = s.pod_commands(parsed(*options, "--nested-containers"), "agent-x", tmp_path / "session",
                            tmp_path / "home")
    binds = [x for x in run if x.startswith("type=bind,")]
    assert binds and all(x.endswith(",nosuid") and ",nodev" in x for x in binds)
    # Since 0.1.121 in every run (security review SAI-06): a setuid file in a folder of yours gives nothing inside,
    # whoever made it.
    plain_binds = [x for x in plain if x.startswith("type=bind,")]
    assert plain_binds and all(x.endswith(",nosuid") and ",nodev" in x for x in plain_binds)
    assert any(x.endswith(",dst=/mnt/data,rw,nodev,nosuid") for x in binds), binds


def test_the_folders_given_back_are_the_writable_ones(tmp_path):
    data, ro = tmp_path / "data", tmp_path / "ro"
    data.mkdir()
    ro.mkdir()
    a = parsed("--nested-containers", "--mount", f"{data}:/mnt/data:rw", "--mount", f"{ro}:/mnt/ro:ro")
    a.workspaces = [str(tmp_path / "w"), str(tmp_path / "x")]
    assert s.nested_writable(a) == ["/work", "/workspaces/x", "/mnt/data", "/root"]
    a.workspace_ro = True  # every workspace read-only: only the rw mount and HOME
    assert s.nested_writable(a) == ["/mnt/data", "/root"]
    a.tmux_socket_dir = tmp_path / "tmux"
    assert s.nested_writable(a)[-1] == s.TMUX_DIR


def owned(real, owners):
    """lstat that presents the paths in OWNERS ({path: (uid, gid, mode or None, ctime or None)}) so."""
    def lstat(path):
        info = real(path)
        if str(path) not in owners:
            return info
        uid, gid, mode, ctime = owners[str(path)]
        values = list(info)
        values[4], values[5] = uid, gid
        if mode is not None:
            values[0] = (info.st_mode & ~0o7777) | mode
        if ctime is not None:
            values[9] = ctime
        return os.stat_result(values)
    return lstat


OTHER = 4242424  # an ID no test runner has


def test_the_supervisor_gives_back_what_other_ids_left(tmp_path):
    work = tmp_path / "work"
    (work / "sub").mkdir(parents=True)
    for name in ("mine", "theirs", "setuid", "old", "sub/deep"):
        (work / name).write_text("x")
    (work / "link").symlink_to("/etc/passwd")
    now = time.time()
    owners = {str(work / "theirs"): (100999, 100999, None, None),
              str(work / "setuid"): (1000, 0, 0o4755, None),  # setuid to one of your subordinate IDs
              str(work / "old"): (5000, 5000, None, now - 3600),  # there before the run: left alone
              str(work / "sub"): (0, 33, None, None),  # only the group: given back too
              str(work / "sub" / "deep"): (7, 7, 0o2755, None),
              str(work / "link"): (9, 9, None, None)}
    calls = []
    me = (os.getuid(), os.getgid())  # whoever runs the tests stands for the sandbox's root
    owners = {path: (uid if uid != 0 else OTHER, gid if gid != 0 else OTHER, mode, ctime) if (uid, gid) != (0, 0)
              else (*me, mode, ctime) for path, (uid, gid, mode, ctime) in owners.items()}
    found = rt.give_back([str(work)], now - 60, lstat=owned(os.lstat, owners), owner=me,
                         lchown=lambda path, uid, gid: calls.append(("chown", path, uid, gid)),
                         chmod=lambda path, mode: calls.append(("chmod", path, mode)))
    chowned = sorted(c[1] for c in calls if c[0] == "chown")
    assert chowned == sorted(str(work / n) for n in ("theirs", "setuid", "sub", "sub/deep", "link"))
    assert all(c[2:] == me for c in calls if c[0] == "chown")
    assert sorted((c[1], c[2]) for c in calls if c[0] == "chmod") == [(str(work / "setuid"), 0o755),
                                                                      (str(work / "sub" / "deep"), 0o755)]
    assert found["count"] == 5 and found["failed"] == 0 and found["complete"] and len(found["paths"]) == 5


def test_a_give_back_that_fails_or_has_too_much_says_so(tmp_path, capsys):
    work = tmp_path / "work"
    work.mkdir()
    for index in range(30):
        (work / f"f{index}").write_text("")
    owners = {str(work / f"f{index}"): (OTHER, OTHER, None, None) for index in range(30)}

    def refuse(path, uid, gid):
        if path.endswith("f3"):
            raise PermissionError("read-only")
    me = (os.getuid(), os.getgid())
    found = rt.give_back([str(work), str(tmp_path / "missing")], 0, lstat=owned(os.lstat, owners), lchown=refuse,
                         chmod=lambda *a: None, owner=me)
    # The folder itself is the runner's own: only the 30 files count (29 given back, 1 refused).
    assert found["count"] == 29 and found["failed"] == 1 and len(found["paths"]) == rt.GIVE_BACK_NAMED
    logs = tmp_path / "logs"
    logs.mkdir()
    rt.report_given_back(found, logs)
    said = capsys.readouterr().err
    assert "29 files and folders the run left owned by other IDs" in said and "1 could not be" in said and " ..." in said
    assert json.loads((logs / "nested-owners.json").read_text())["count"] == 29
    partial = rt.give_back([str(work)], 0, lstat=owned(os.lstat, owners), lchown=lambda *a: None,
                           chmod=lambda *a: None, limit=5, owner=me)
    assert partial["complete"] is False
    rt.report_given_back({"count": 0, "paths": [], "failed": 0, "complete": True})
    assert capsys.readouterr().err == ""  # nothing left: nothing said


def test_the_supervisor_gives_back_after_the_agent_ended():
    import inspect
    source = inspect.getsource(rt.inner_bootstrap)
    assert source.index("return wait_child(child)") < \
        source.index("give_back([*nested.get(\"writable\", []), *added_writable()], began)")
    assert source.index("began = time.time()") < source.index("nested_setup(")


def test_workspaces_added_during_the_run_are_given_back_too(tmp_path):
    """sandbox-ai workspace add mounts a host folder (or file) nosuid during a nested run: the end of the run gives
    back there too, since it was added - only where /workspaces/NAME is still a writable mount point."""
    base = tmp_path / "workspaces"
    base.mkdir()
    for name in ("added", "file", "ro", "planted", "gone", "removed"):
        (base / name).mkdir() if name != "file" else (base / name).write_text("x")
    (base / "link").symlink_to(tmp_path)
    mounted = {str(base / n) for n in ("added", "file", "ro", "removed", "link")}
    real = os.lstat

    def lstat(path):  # the mounted ones are another file system than the tmpfs /workspaces
        info = real(path)
        if str(path) in mounted:
            values = list(info)
            values[2] = info.st_dev + 1
            return os.stat_result(values)
        return info

    class Vfs:
        def __init__(self, flag):
            self.f_flag = flag

    def statvfs(path):
        return Vfs(os.ST_RDONLY if str(path).endswith("/ro") else 0)

    now = time.time()
    entries = [{"sandbox": str(base / "added"), "mode": "rw", "state": "attached", "since": now - 100},
               {"sandbox": str(base / "file"), "mode": "rw", "state": "attached", "since": now - 50, "kind": "file"},
               {"sandbox": str(base / "ro"), "mode": "rw", "state": "attached", "since": now},  # read-only now
               {"sandbox": str(base / "planted"), "mode": "rw", "state": "attached", "since": now},  # no mount
               {"sandbox": str(base / "link"), "mode": "rw", "state": "attached", "since": now},
               {"sandbox": str(base / "gone"), "mode": "rw", "state": "removed", "since": now},
               {"sandbox": str(base / "removed"), "mode": "ro", "state": "attached", "since": now},
               {"sandbox": str(base / ".." / "x"), "mode": "rw", "state": "attached", "since": now},
               {"sandbox": "/etc", "mode": "rw", "state": "attached", "since": now},
               {"sandbox": str(base / "added"), "mode": "rw", "state": "attached", "since": True}, "nonsense"]
    registry = tmp_path / "workspaces.json"
    registry.write_text(json.dumps({"version": 1, "workspaces": entries}))
    found = rt.added_writable(registry, base, lstat=lstat, statvfs=statvfs)
    assert found == [(str(base / "added"), now - 102), (str(base / "file"), now - 52)]
    assert rt.added_writable(tmp_path / "missing.json", base) == []
    registry.write_text("[]")
    assert rt.added_writable(registry, base) == []

    # give_back takes each with its own since, and a single file as a root.
    (base / "added" / "theirs").write_text("x")
    (base / "added" / "old").write_text("x")
    owners = {str(base / "added" / "theirs"): (OTHER, OTHER, 0o4755, None),
              str(base / "added" / "old"): (OTHER, OTHER, None, now - 200),  # before it was added: left alone
              str(base / "file"): (OTHER, OTHER, None, None)}
    calls = []
    me = (os.getuid(), os.getgid())
    result = rt.give_back([*found, str(base / "link")], now - 3600, lstat=owned(os.lstat, owners), owner=me,
                          lchown=lambda path, uid, gid: calls.append(("chown", path)),
                          chmod=lambda path, mode: calls.append(("chmod", path, mode)))
    assert sorted(c[1] for c in calls if c[0] == "chown") == [str(base / "added" / "theirs"), str(base / "file")]
    assert [c for c in calls if c[0] == "chmod"] == [("chmod", str(base / "added" / "theirs"), 0o755)]
    assert result["count"] == 2


def test_the_plan_names_the_nosuid_mounts_and_the_give_back(devices):
    plan = s.nested_plan(parsed("--nested-containers"))
    assert "nosuid" in plan["host_folders"] and plan["given_back"]["paths"] == ["/work", "/root"]
    assert "podman unshare chown -R 0:0" in plan["given_back"]["what"]
    assert any("given back to you" in note for note in s.nested_notes(parsed("--nested-containers")))


def test_the_live_test_asks_for_pasta_where_the_podman_inside_has_it():
    """tests/test_nested_containers_live.py (CI: nested) fails when slirp4netns is unavailable, and when pasta is,
    from Podman 4.4 on (Debian bookworm's 4.3 has no pasta mode as root); its script tries one port per attempt."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("nested_live", Path(__file__).resolve().parent /
                                                  "test_nested_containers_live.py")
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    assert not live.pasta_supported("4.3.1") and live.pasta_supported("4.4.0") and live.pasta_supported("5.4.2")
    assert not live.pasta_supported("unknown") and not live.pasta_supported(None)
    assert live.ATTEMPTS == ("agent", "shared", "user1", "slirp4netns", "pasta")
    for name in live.ATTEMPTS:
        assert f"PORT_{name}" in live.SCRIPT, name
    assert live.results("RESULT shared refused\nnoise\nRESULT pasta unavailable: no such mode\n") == \
        {"shared": "refused", "pasta": "unavailable: no such mode"}


def test_the_supervisor_gives_back_to_the_sandboxs_root_by_default(tmp_path):
    """In the sandbox the supervisor's 0:0 is your user and group on the host, whatever their numbers; a file of
    another ID goes to 0:0 there. Here: one file presented as owned by OTHER, everything else as 0:0."""
    (tmp_path / "f").write_text("")
    real = os.lstat

    def lstat(path):
        values = list(real(path))
        values[4], values[5] = (OTHER, OTHER) if str(path).endswith("/f") else (0, 0)
        return os.stat_result(values)
    calls = []
    found = rt.give_back([str(tmp_path)], 0, lstat=lstat, lchown=lambda *a: calls.append(a), chmod=lambda *a: None)
    assert calls == [(str(tmp_path / "f"), 0, 0)] and found["count"] == 1


def test_the_agent_gets_a_sys_with_cgroups_where_firejail_left_none(tmp_path, capsys):
    """Inside Firejail the sandbox has no /sys at all, and Podman's first step, statfs("/sys/fs/cgroup"), failed with a
    bare "no such file or directory" before every command (CI, round 2). The guard makes one in the agent's own mount
    namespace: a tmpfs, fs/cgroup in it with the cgroup2 file system of a cgroup namespace of the agent's own, all
    read-only."""
    root = tmp_path / "sys"
    root.mkdir()
    libc = FakeLibc()
    assert rt.nested_sys(libc, root) == "cgroup2"
    flags = rt.MS_NOSUID | rt.MS_NODEV | rt.MS_NOEXEC
    assert libc.calls == [
        ("mount", "tmpfs", str(root), b"tmpfs", flags, b"mode=0755,size=64k"),
        ("unshare", rt.CLONE_NEWCGROUP),
        ("mount", "cgroup2", str(root / "fs" / "cgroup"), b"cgroup2", flags | rt.MS_RDONLY, None),
        ("mount", "none", str(root), None, rt.MS_REMOUNT | rt.MS_BIND | rt.MS_RDONLY | flags, None)]
    assert (root / "fs" / "cgroup").is_dir()
    # A /sys of its own already (a sandbox outside Firejail's way): left as it is.
    again = FakeLibc()
    assert rt.nested_sys(again, root) == "present" and again.calls == []
    # No cgroup namespace to be had: the folder alone (statfs then finds the tmpfs, Podman takes it as cgroup v1).
    bare = tmp_path / "bare"
    bare.mkdir()
    assert rt.nested_sys(FakeLibc(unshare=-1), bare) == "empty" and (bare / "fs" / "cgroup").is_dir()


def test_a_sys_that_cannot_be_made_is_said_and_the_run_goes_on(tmp_path, capsys):
    class NoMount(FakeLibc):
        def mount(self, *args):
            return -1
    userns = tmp_path / "userns"
    userns.write_text("")
    good = rt.id_map_text(rt.nested_id_map(SUBUIDS, RESERVED))
    missing = tmp_path / "no-sys"
    missing.mkdir()
    rt.enter_nested_userns(RESERVED, userns, NoMount(), fake_proc(tmp_path / "p", good), run_dirs=(),
                           sys_root=missing)
    assert "no /sys for the containers" in capsys.readouterr().err


def test_it_starts_without_an_opt_in_or_a_not_live_tested_note(devices, monkeypatch, capsys):
    """Choosing the option starts it - never an opt-in (no SANDBOX_AI_EXPERIMENTAL any more, not in the environment,
    the help or the CI job), and no "not live-tested yet" note, help word or dry-run flag (the user, 2026-11-22)."""
    monkeypatch.delenv("SANDBOX_AI_EXPERIMENTAL", raising=False)
    s.check_nested(parsed("--nested-containers"))
    assert capsys.readouterr().err == ""
    s.check_nested(parsed())  # without the option nothing is said either
    assert capsys.readouterr().err == ""
    assert not hasattr(s, "experimental") and not hasattr(s, "EXPERIMENTAL_ENV")
    assert "live-tested" not in s.option_actions()["--nested-containers"].help.lower()
    assert "SANDBOX_AI_EXPERIMENTAL" not in s.option_actions()["--nested-containers"].help
    assert "experimental" not in s.nested_plan(parsed("--nested-containers"))
    assert not any("live-tested" in note for note in s.nested_notes(parsed("--nested-containers")))
    ci = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml").read_text()
    assert "SANDBOX_AI_EXPERIMENTAL" not in ci


def test_a_host_without_a_tun_device_is_a_fix_of_the_plan_with_root_s_command(devices):
    """/dev/net/tun missing is something the host lacks, not only a refusal: the start's plan (--fix-plan, the app's
    Fix all) lists it with the command that gives it - root's, shown and never run - instead of a start that ends with
    it after everything else was fixed (user, 2026-11-30: "or that sandbox-ai can fix them directly on asking")."""
    devices.discard("/dev/net/tun")
    with pytest.raises(s.FIXES.Missing, match="needs /dev/net/tun") as caught:
        s.check_nested(parsed("--nested-containers"))
    [item] = caught.value.fixes
    assert item["id"] == "host:net-tun" and item["verdict"] == "manual" and item["needed"], item
    assert item["commands"][0] == ["sudo", "modprobe", "tun"] and "never runs sudo" in item["why"], item
    assert "modules-load.d" in item["why"] and "/dev/net/tun" in item["missing"], item
    with pytest.raises(ValueError, match="sudo modprobe tun"):  # (said as before where nothing offers fixes)
        s.check_nested(parsed("--nested-containers"))  # (a Missing is a ValueError with the same words)
