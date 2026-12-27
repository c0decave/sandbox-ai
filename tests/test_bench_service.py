"""The workbench (--service bench, sandbox-ai's own Containerfile service-images/bench; bench.py): a container beside the
agent where it installs anything - Debian stable with root, reached with `ssh bench`. Its template (pinned base,
dropbear key only, no SETUID/SETGID, apt as root over HTTPS), what a start gives it (its capabilities, its kept
volumes over /etc /usr /var ..., the start's keys in its environment, the run's CA, the agent's workspaces as the agent
has them), the agent's ~/.ssh (key, config block, pinned host key; written again at every start, yours kept), the
intro, the run's record and the supervisor's CA, and the one-step offer of the package mirrors in a question. Podman
is recorded answers; the container itself is the live check (tests/test_bench_live.py, on a host with Podman)."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sv = load("services_bench_tests", "sandbox/services.py")
im = load("images_for_bench_tests", "sandbox/images.py")
s = load("launcher_for_bench_tests", "sandbox/agent_sandbox.py")
sv._images = im
sv._launcher = s
im._services = sv
bench = sv.bench_module()
ID = "b" * 64
# (split: a key's armour in a file is taken for one by the privacy check of a push)
BEGIN_KEY, END_KEY = ("-----" + word + " OPENSSH " + "PRIVATE KEY-----" for word in ("BEGIN", "END"))
TEMPLATE = ROOT / "sandbox" / "service-images" / "bench"
ALL = ("/etc", "/usr", "/var", "/opt", "/root", "/home", "/srv")


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    monkeypatch.setattr(im, "user_bus", lambda uid=None: True)
    monkeypatch.setattr(im, "podman", lambda *args, **kwargs: ["podman"])
    return tmp_path


def start(*options, workspace=None):
    a = s.parse_args(["claude", *options, *(["--workspace", str(workspace)] if workspace else [])])
    a.vpn_profile = None
    a.run_id = "claude-1234abcd"
    a.keep_home = False
    a.log_dir = None
    return a


def built(name="bench", template="bench", user="0:0"):
    record = {"kind": "built", "image": sv.IMAGE_TAG.format(name=name), "id": "sha256:" + ID, "ports": [2222],
              "user": user, "os": {}, "builtin": template}
    sv.write_registry({**sv.read_registry(), name: record})
    return record


def fake_key(comment="x"):
    fake_key.count = getattr(fake_key, "count", 0) + 1
    return (f"{BEGIN_KEY}\nPRIVATE{fake_key.count}\n{END_KEY}\n",
            f"ssh-ed25519 PUBLIC{fake_key.count}")


def checked(*options, workspace=None, kept=False):
    built()
    a = start("--service", *options, workspace=workspace)
    if kept:
        a.keep_home, a.start_key = True, "lab"
    sv.check(a, s)
    return a, a.services[-1]


# -- the template --

def test_the_template_brings_a_workbench_s_keys():
    info = sv.template_info("bench")
    service = sv.parse_spec(f"bench:{info['spec']}")
    assert service["ports"] == [2222] and service["keep"] is True and service["read_only"] is False
    assert (service["memory"], service["cpus"], service["pids"]) == ("2g", "2", 1024), "room for installs"
    assert tuple(service["caps"]) == bench.CAPS == ("CHOWN", "DAC_OVERRIDE", "FOWNER", "FSETID")
    assert not {"SETUID", "SETGID", "ALL", "SYS_ADMIN", "NET_ADMIN", "NET_RAW"} & set(service["caps"]), \
        "nothing that changes users or the network: SETUID could become the connection proxy's user"
    assert service["data"] == ["/var", "/opt", "/root", "/home", "/srv"]
    assert info["build_network"] and info["root"] and "SETUID" in info["root"] and not info["arches"]
    assert "bench" in sv.builtin_images() and "ssh bench" in info["about"]


def test_the_containerfile_is_debian_stable_pinned_by_digest_with_dropbear_and_apt_as_root():
    text = (TEMPLATE / "Containerfile").read_text()
    froms = re.findall(r"^FROM (\S+)", text, re.M)
    assert len(froms) == 1
    assert "-o /usr/local/lib/sandbox-ai-bench-groups.so" in text and "apt-get purge -y --auto-remove gcc" in text, \
        "bench-groups.c compiled, its compiler gone in the same step"
    parsed = sv.parse_reference(froms[0])
    assert parsed["domain"] == "docker.io" and parsed["path"] == "library/debian"
    assert re.fullmatch(r"13\.\d+-slim", parsed["tag"]) and sv.DIGEST.fullmatch(parsed["digest"] or ""), \
        "Debian stable (13), an exact release, pinned by its digest"
    assert re.search(r"pushed 20\d\d-\d\d-\d\d \(\d+ days old when it was pinned on 20\d\d-\d\d-\d\d", text), \
        "its date beside it (the pin rule: at least 14 days old)"
    for package in ("dropbear-bin", "openssh-sftp-server", "rsync", "ca-certificates", "tini"):
        assert re.search(rf"\b{re.escape(package)}\b", text), package
    assert "openssh-server" not in text, "dropbear: no privilege separation, no capability to change users"
    assert 'APT::Sandbox::User "root"' in text and "https://deb.debian.org" in text
    assert "break-system-packages = true" in text and "cafile=/etc/ssl/certs/ca-certificates.crt" in text
    assert re.search(r"^USER 0:0$", text, re.M)
    assert 'ENTRYPOINT ["/usr/bin/tini", "-s", "--", "/bin/sh", "/usr/local/bin/bench-service"]' in text


def test_the_entry_script_lets_in_the_start_s_key_alone_on_the_loopback():
    script = (TEMPLATE / "bench-service").read_text()
    line = next(line for line in script.splitlines() if line.startswith("exec dropbear"))
    for flag in (" -F", " -E", " -s", " -g", " -j", " -k"):
        assert flag in line, flag  # foreground, no password (root neither), no forwarding
    assert '-p "127.0.0.1:$port"' in line, "the sandbox's loopback alone"
    assert " -w" not in line, "root logs in"
    assert "> /root/.ssh/authorized_keys" in script, "written anew at every start: an earlier start's key is gone"
    assert "no-port-forwarding,no-agent-forwarding,no-X11-forwarding" in script
    assert "dropbearconvert openssh dropbear" in script and "unset BENCH_HOST_KEY BENCH_AUTHORIZED_KEY" in script
    assert "update-ca-certificates" in script
    assert "export LD_PRELOAD=/usr/local/lib/sandbox-ai-bench-groups.so\nexec dropbear" in script, \
        "dropbear's initgroups without CAP_SETGID"
    shim = (TEMPLATE / "bench-groups.c").read_text()
    assert re.findall(r"^int (\w+)\(", shim, re.M) == ["setgroups", "initgroups"], "these two alone"
    env = (TEMPLATE / "bench-env.sh").read_text()
    assert "PIP_BREAK_SYSTEM_PACKAGES=1" in env and "NODE_EXTRA_CA_CERTS" in env and "/usr/local/bin" in env
    done = subprocess.run(["sh", "-n", str(TEMPLATE / "bench-service")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    done = subprocess.run(["sh", "-c", f". {TEMPLATE / 'bench-env.sh'}; echo $PIP_CERT; . {TEMPLATE / 'bench-env.sh'}; "
                           "echo $PATH"], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    assert done.stdout.splitlines()[0] == "/etc/ssl/certs/ca-certificates.crt"
    assert done.stdout.splitlines()[1].count("/usr/local/bin") == 1, "read twice (profile and bashrc): once"


# -- what a start gives it --

def test_a_start_gives_the_workbench_its_capabilities_its_user_and_a_writable_root(tmp_path):
    (tmp_path / "ws").mkdir()
    a, service = checked("bench", workspace=tmp_path / "ws")
    bench.make_keys(service, fake_key)
    argv, env = sv.create_command(a, "pod", service, tmp_path, s, set())
    assert argv[argv.index("--user") + 1] == "0:0" and "--cap-drop=ALL" in argv
    assert [word for word in argv if word.startswith("--cap-add=")] == [f"--cap-add={cap}" for cap in bench.CAPS]
    assert "--security-opt=no-new-privileges" in argv and "--read-only" not in argv and "--privileged" not in argv
    assert "BENCH_PORT=2222" in argv and "--workdir" in argv
    assert argv.count("BENCH_AUTHORIZED_KEY") == 1 and argv.count("BENCH_HOST_KEY") == 1
    assert not [word for word in argv if "PRIVATE" in word or "PUBLIC" in word], "its keys never on the command line"
    assert env["BENCH_AUTHORIZED_KEY"].startswith("ssh-ed25519 PUBLIC") and "PRIVATE" in env["BENCH_HOST_KEY"]
    assert not [word for word in argv if word.startswith("--volume")], "a start that is not kept: its own layer"
    assert f"type=bind,src={os.path.realpath(tmp_path / 'ws')},dst=/work,rw,nodev,nosuid" in argv
    assert sv.supervisor_config(a)[0]["ca"] is True, "the supervisor shares the run's CA before it starts"
    assert sv.record_entries(a, "pod")[0]["bench"] is True and sv.ready_port(service) == 2222


def test_a_kept_start_keeps_its_installs_in_volumes_of_the_start(tmp_path):
    a, service = checked("bench", kept=True)
    mounts = sv.data_mounts(a, service)
    assert [(path, kind) for path, kind, _ in mounts] == [(path, "volume") for path in ALL]
    assert [volume for _, _, volume in mounts] == [f"sandbox-ai-svc-lab_bench-{n}" for n in range(len(ALL))], \
        "named as every kept volume of the start: sandbox-ai delete removes them, gc those of a start that is gone"
    bench.make_keys(service, fake_key)
    argv, _ = sv.create_command(a, "pod", service, tmp_path, s, set())
    volumes = [argv[i + 1] for i, word in enumerate(argv) if word == "--volume"]
    assert volumes[:2] == ["sandbox-ai-svc-lab_bench-0:/etc:rw,nosuid,nodev", "sandbox-ai-svc-lab_bench-1:/usr:rw,nosuid,nodev"]
    assert not [v for v in volumes if v.endswith(",U")], "filled from the image, its owners kept (U makes all root's)"
    assert not [word for word in argv if word.startswith("--tmpfs")]
    plan = sv.plan(a, s)[0]
    assert [item["path"] for item in plan["data"]] == list(ALL) and plan["read_only"] is False
    other, mine = checked("bench:keep=no", kept=True)
    assert sv.data_mounts(other, mine) == [], "keep=no: its installs go with the run"


def test_another_service_still_cannot_name_a_system_folder():
    for path in ("/etc", "/usr"):
        with pytest.raises(ValueError, match="not a system folder"):
            sv.parse_spec(f"db:image=x,data={path}")


def test_the_workbench_sees_the_workspaces_as_the_agent_does(tmp_path):
    (tmp_path / "ws").mkdir()
    (tmp_path / "other").mkdir()
    built()
    a = start("--service", "bench", "--workspace-ro", workspace=tmp_path / "ws")
    sv.check(a, s)
    found = bench.workspace_mounts(a, tmp_path, s)
    assert found == [(os.path.realpath(tmp_path / "ws"), "/work", "ro")], "read-only where the agent's is"
    a.hide = ["secret.env"]
    assert bench.workspace_mounts(a, tmp_path, s) == [], "a hide whose plan is not known here: no workspace at all"
    a.hide_plan = {"hidden": [{"kind": "file", "sandbox": "/work/secret.env"}]}
    found = bench.workspace_mounts(a, tmp_path, s)
    assert found[0][1] == "/work" and found[1] == (str(tmp_path / "hidden" / "file"), "/work/secret.env", "ro") \
        or found[1][1:] == ("/work/secret.env", "ro"), "what is hidden from the agent is hidden here too"


def test_the_run_s_ca_is_mounted_where_the_entry_script_trusts_it(tmp_path):
    a, service = checked("bench")
    bench.make_keys(service, fake_key)
    control = tmp_path / "control"
    control.mkdir()
    a.control_dir = str(control)
    argv, _ = sv.create_command(a, "pod", service, tmp_path, s, set())
    assert bench.CA_TARGET not in " ".join(argv), "no CA in the run's directory: nothing mounted"
    (control / "browser-ca.pem").write_text("-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n")
    argv, _ = sv.create_command(a, "pod", service, tmp_path, s, set())
    assert f"type=bind,src={tmp_path / bench.CA_FILE},dst={bench.CA_TARGET},ro,nodev,nosuid" in argv
    assert f"BENCH_CA={bench.CA_TARGET}" in argv and (tmp_path / bench.CA_FILE).read_text().startswith("-----BEGIN")


def test_a_workbench_without_its_keys_is_not_created(tmp_path):
    a, service = checked("bench")
    with pytest.raises(ValueError, match="its keys were not made"):
        sv.create_command(a, "pod", service, tmp_path, s, set())


def test_its_name_and_port_are_the_service_s(tmp_path):
    built()
    a = start("--service", "tools:image=bench,port=2300")
    sv.check(a, s)
    service = a.services[0]
    assert bench.is_bench(service) and bench.port_of(service) == 2300 and service["caps"] == list(bench.CAPS)
    home = tmp_path / "home"
    home.mkdir()
    bench.prepare_home(a, home, key_of=fake_key)
    assert "Host tools\n" in (home / ".ssh/config").read_text() and "Port 2300" in (home / ".ssh/config").read_text()


def test_a_plain_service_is_no_workbench(tmp_path):
    built("redis", None)
    a = start("--service", "redis:port=6379")
    sv.check(a, s)
    assert not bench.is_bench(a.services[0]) and "bench" not in sv.record_entries(a, "pod")[0]
    assert "ca" not in sv.supervisor_config(a)[0] and bench.notes(a) == []


# -- the agent's ~/.ssh --

def test_the_agent_s_home_gets_the_key_its_config_and_the_pinned_host_key(tmp_path):
    a, service = checked("bench")
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    (home / ".ssh").mkdir(mode=0o700)
    (home / ".ssh/config").write_text("Host *\n    ServerAliveInterval 30\n")
    (home / ".ssh/known_hosts").write_text("github.com ssh-ed25519 AAAAgithub\n")
    written = bench.prepare_home(a, home)
    key = home / ".ssh/sandbox-ai-bench-bench"
    assert written == [key] and (key.stat().st_mode & 0o777) == 0o600
    assert key.read_text().startswith(BEGIN_KEY)
    config = (home / ".ssh/config").read_text()
    assert config.startswith("# >>> sandbox-ai bench bench >>>"), "first: ssh takes the first value it finds"
    assert config.endswith("Host *\n    ServerAliveInterval 30\n"), "yours stays"
    known = (home / ".ssh/known_hosts").read_text().splitlines()
    assert known[0] == "github.com ssh-ed25519 AAAAgithub"
    public = service["bench_keys"]["host_public"]
    assert known[1:] == [f"{host} {public} # sandbox-ai bench bench" for host in
                         ("sandbox-ai-bench-bench", "[127.0.0.1]:2222", "[localhost]:2222")]
    if shutil.which("ssh-keygen"):  # the key is one OpenSSH reads: its public half is the one the workbench lets in
        done = subprocess.run(["ssh-keygen", "-y", "-f", str(key)], capture_output=True, text=True)
        assert done.returncode == 0 and done.stdout.split()[:2] == service["bench_keys"]["public"].split()[:2], \
            done.stderr
    # The next start: new keys, each file's part of the workbench replaced, nothing doubled, yours kept.
    service.pop("bench_keys")
    bench.prepare_home(a, home)
    again = (home / ".ssh/config").read_text()
    assert again.count("Host bench\n") == 1 and again.endswith("Host *\n    ServerAliveInterval 30\n")
    lines = (home / ".ssh/known_hosts").read_text().splitlines()
    assert len(lines) == 4 and lines[0].startswith("github.com") and service["bench_keys"]["host_public"] in lines[1]


def test_ssh_reads_the_block_as_bench_at_the_loopback_with_its_key_alone(tmp_path):
    if not shutil.which("ssh"):
        pytest.skip("no ssh here")
    a, _ = checked("bench")
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    bench.prepare_home(a, home)
    done = subprocess.run(["ssh", "-G", "-F", str(home / ".ssh/config"), "bench"], capture_output=True, text=True,
                          env={**os.environ, "HOME": str(home)})
    assert done.returncode == 0, done.stderr
    found = {}
    for line in done.stdout.splitlines():
        key, _, value = line.partition(" ")
        found.setdefault(key, []).append(value)
    assert found["hostname"] == ["127.0.0.1"] and found["port"] == ["2222"] and found["user"] == ["root"]
    assert found["identitiesonly"] == ["yes"] and found["stricthostkeychecking"] == ["true"]
    assert found["hostkeyalias"] == ["sandbox-ai-bench-bench"] and found["forwardagent"] == ["no"]
    assert [path.replace(str(home), "~") for path in found["identityfile"]] == ["~/.ssh/sandbox-ai-bench-bench"]


def test_a_link_in_the_agent_s_ssh_folder_is_never_written_through(tmp_path):
    a, _ = checked("bench")
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.write_text("mine\n")
    (home / ".ssh/config").symlink_to(outside)
    with pytest.raises(ValueError, match="is a link"):
        bench.prepare_home(a, home)
    assert outside.read_text() == "mine\n"


# -- what is said --

def test_the_start_says_what_the_workbench_is_and_what_it_cannot(tmp_path):
    a, _ = checked("bench")
    said = sv.notes(a)
    assert any("a workbench" in note and "ssh bench" in note for note in said)
    assert any("no SETUID or SETGID" in note for note in said)
    assert any("not kept" in note for note in said), "a start that is not kept: its installs go with the run"
    caps = next(note for note in said if "capabilities for it alone" in note)
    assert all(cap in caps for cap in bench.CAPS)
    kept, _ = checked("bench", kept=True)
    assert not any("not kept" in note for note in sv.notes(kept))


def test_the_intro_tells_the_agent_to_ssh_bench(tmp_path):
    intro = load("intro_for_bench_tests", "sandbox/intro.py")
    (tmp_path / "ws").mkdir()
    a, _ = checked("bench", workspace=tmp_path / "ws")
    a.workspaces = [str(tmp_path / "ws")]
    state = intro.resources(a, s)
    assert state["services"] == [{"name": "bench", "reachable_at": ["localhost:2222"], "bench": True}]
    text = intro.text(state)
    line = next(line for line in text.splitlines() if line.startswith("- bench:"))
    assert "`ssh bench CMD`" in line and "/work" in line and "apt-get" in line and "kept" in line


# -- the package mirrors, in one step --

def test_a_question_about_a_mirror_in_a_run_with_a_workbench_offers_all_mirrors():
    record = {"services": [{"name": "bench", "bench": True}], "mode": {"name": "medium"}}
    question = {"id": "1", "kind": "dns", "name": "deb.debian.org"}
    assert bench.mirror_question(question, record)
    assert bench.mirror_question({"kind": "connect", "host": "files.pythonhosted.org"}, record)
    assert not bench.mirror_question({"kind": "dns", "name": "example.com"}, record)
    assert not bench.mirror_question(question, {"services": [{"name": "db"}]}), "no workbench: no such offer"
    assert set(bench.MIRROR_HOSTS) >= {"deb.debian.org", "pypi.org", "files.pythonhosted.org", "registry.npmjs.org"}


def test_the_listed_question_offers_the_mirrors_and_the_answer_allows_them_all(tmp_path, monkeypatch):
    ap = load("approvals_for_bench_tests", "sandbox/approvals.py")
    record = {"services": [{"name": "bench", "bench": True}], "mode": {"name": "medium"},
              "directory": str(tmp_path)}
    question = {"id": "1-2-3", "kind": "dns", "name": "deb.debian.org"}
    offer = ap.mirrors_offer(question, record)
    assert offer["hosts"] == list(bench.MIRROR_HOSTS) and "Debian: deb.debian.org" in offer["sets"]
    assert ap.mirrors_offer(question, {"services": []}) is None
    called = []

    class Net:
        @staticmethod
        def main(argv, out=print, err=print, **kwargs):
            called.append(argv)
            out("allowed")
            return 0

        @staticmethod
        def write_json_atomic(path, document):
            Path(path).write_text(json.dumps(document))
    monkeypatch.setattr(ap, "net", lambda: Net)
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    said = []
    result = ap.release_mirrors("lab", record, question, out=said.append, waiting=False)
    assert called == [["allow", "lab", *[w for host in bench.MIRROR_HOSTS for w in ("--allow-host", host)],
                       "--public-only"]]
    assert result["scope"] == "run" and result["released"] == list(bench.MIRROR_HOSTS)
    assert "the package mirrors are allowed for this run" in said[0]
    with pytest.raises(ValueError, match="no package mirror"):
        ap.release_mirrors("lab", record, {"id": "x", "kind": "dns", "name": "example.com"}, waiting=False)
    with pytest.raises(ValueError, match="--mirrors goes with allow alone"):
        ap.answer("1-2-3", "deny", "run", mirrors=True)
    assert json.loads((tmp_path / ap.FROM_QUESTIONS).read_text())["pypi.org"]["scope"] == "run"
    done = subprocess.run([sys.executable, str(ROOT / "sandbox" / "approvals.py"), "allow", "--help"],
                          capture_output=True, text=True)
    assert "--mirrors" in done.stdout, done.stderr


def test_an_older_host_is_offered_its_update_before_a_workbench(monkeypatch):
    """--service bench (0.2.89) on a host known to be older: its update offered first (hosts run), the web page's
    version check and the app's say the same; a newer host or another service: nothing."""
    hosts = load("hosts_for_bench_tests", "sandbox/hosts.py")
    offered = []
    monkeypatch.setattr(hosts, "older_than", lambda name, since: "0.2.88" if since == (0, 2, 89) else None)
    monkeypatch.setattr(hosts, "update_offered", lambda name, message, **kw: offered.append(message) or True)
    hosts.services_older("ct1", ["claude", "--service", "bench"])
    assert offered == ["ct1: sandbox-ai 0.2.88 there does not know --service the template bench (0.2.89)"]
    hosts.services_older("ct1", ["claude", "--service", "db:image=postgres"])
    assert len(offered) == 1
    web = load("webui_for_bench_tests", "sandbox/webui.py")
    assert web.services_newer(["claude", "--service", "bench"]) and web.services_newer(["service", "add", "r", "bench"])
    assert not web.services_newer(["claude", "--service", "benchmark:image=x"])
    app = ROOT / "projects" / "sandbox-ai-app"
    sys.path.insert(0, str(app))
    try:
        from sandbox_ai_app import backend as app_backend
    finally:
        sys.path.remove(str(app))
    known = {"--service"}
    assert app_backend.service_too_new("bench", known) and not app_backend.service_too_new("db:image=x", known)


def test_the_agent_s_ssh_folder_swapped_for_a_link_meanwhile_is_never_written_through(tmp_path, monkeypatch):
    """`sandbox-ai service add bench` writes into the HOME of a RUNNING agent (service_live): the agent can swap its
    ~/.ssh for a link to a folder of the host (the user's own ~/.ssh) between the check and the writes - and the host
    side wrote ~/.ssh/config and known_hosts there, with what the agent put in its config (a ProxyCommand runs on the
    host). Weekly review 2026-12-27 R4: the folder is held open from the check on, nothing is followed."""
    a, _ = checked("bench")
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True, mode=0o700)
    (home / ".ssh/config").write_text("Host *\n    ProxyCommand touch /tmp/owned\n")
    outside = tmp_path / "host-ssh"
    outside.mkdir()
    real = bench.config_block

    def swapped(name, port):  # (the agent's move, after the checks and before the writes)
        if (home / ".ssh").is_dir() and not (home / ".ssh").is_symlink():
            (home / ".ssh").rename(home / ".ssh-moved")
            (home / ".ssh").symlink_to(outside)
        return real(name, port)
    monkeypatch.setattr(bench, "config_block", swapped)
    with contextlib.suppress(ValueError):
        bench.prepare_home(a, home)
    assert sorted(path.name for path in outside.iterdir()) == [], "nothing of it was written through the link"


def test_what_goes_into_the_agent_s_home_goes_through_the_held_folder_alone():
    """A scan: the functions that write into the agent's HOME use no path of it (Path.write_text, .mkdir, .chmod,
    open(...)) - each such call would follow a link the running agent swapped in (the test above for one of them)."""
    import ast
    import inspect
    path_calls = {"write_text", "write_bytes", "read_text", "read_bytes", "mkdir", "chmod", "open", "exists",
                  "is_symlink", "touch", "unlink", "rename", "replace"}
    found = []
    for function in (bench.home_files, bench.open_folder, bench.read_text, bench.write_text, bench.refuse_link):
        for node in ast.walk(ast.parse(inspect.getsource(function).lstrip())):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Attribute) and func.attr in path_calls and not (
                        isinstance(func.value, ast.Name) and func.value.id == "os"):
                    found.append(f"{function.__name__}: .{func.attr}(")
                elif isinstance(func, ast.Name) and func.id == "open":
                    found.append(f"{function.__name__}: open(")
                elif isinstance(func, ast.Attribute) and func.attr in ("open", "mkdir", "stat", "unlink", "replace") \
                        and isinstance(func.value, ast.Name) and func.value.id == "os" and not any(
                            k.arg in ("dir_fd", "src_dir_fd") for k in node.keywords) and function is not bench.open_folder:
                    found.append(f"{function.__name__}: os.{func.attr}( without dir_fd")
    assert found == [], found
