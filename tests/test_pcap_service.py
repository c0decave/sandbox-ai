"""A service with capabilities of its own (--service NAME:cap=CAP[+CAP...]) and sandbox-ai's own packet capture
(--service pcap): cap= gives the service's container alone `podman --cap-add` (after --cap-drop=ALL; the agent's
container never), every Linux capability taken - none refused for what it allows, a name that is none refused with
the near ones - and what each means said once at the start (the run's record, the plan and `sandbox-ai list` name
them); files= mounts a folder of the run on this host into the service (its captures: `sandbox-ai service files|get`);
the template pcap (tcpdump as a user of its own with NET_RAW only, into rotating pcap files of that folder, its BPF
filter from filter=, its size from the setting pcap_limit). Podman is recorded answers; the capture itself is the
live check (tests/test_pcap_live.py, on a host with Podman)."""
import importlib.util
import json
import os
from pathlib import Path
import re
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


sv = load("services_pcap_tests", "sandbox/services.py")
im = load("images_for_pcap_tests", "sandbox/images.py")
s = load("launcher_for_pcap_tests", "sandbox/agent_sandbox.py")
sv._images = im
sv._launcher = s
im._services = sv
ID = "b" * 64
TEMPLATE = ROOT / "sandbox" / "service-images" / "pcap"


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    monkeypatch.setattr(im, "user_bus", lambda uid=None: True)
    monkeypatch.setattr(im, "podman", lambda *args, **kwargs: ["podman"])
    return tmp_path


def start(*options, log_dir=None):
    a = s.parse_args(["claude", *options])
    a.vpn_profile = None
    a.run_id = "claude-1234abcd"
    a.keep_home = False
    a.log_dir = log_dir
    return a


def built(name, template=None, user="10001:10001"):
    record = {"kind": "built", "image": sv.IMAGE_TAG.format(name=name), "id": "sha256:" + ID, "ports": [],
              "user": user, "os": {}, **({"builtin": template} if template else {})}
    sv.write_registry({**sv.read_registry(), name: record})
    return record


# -- cap= --

def test_cap_takes_every_linux_capability_by_its_name_in_any_spelling():
    service = sv.parse_spec("sniff:image=tools,cap=net_raw+CAP_NET_ADMIN+NET_RAW")
    assert service["caps"] == ["NET_RAW", "NET_ADMIN"], "upper case, without CAP_, each once, in the order given"
    assert sv.parse_spec("x:cap=SYS_ADMIN+SYS_PTRACE+BPF+CHECKPOINT_RESTORE")["caps"] == \
        ["SYS_ADMIN", "SYS_PTRACE", "BPF", "CHECKPOINT_RESTORE"]
    assert sv.parse_spec("x:cap=ALL")["caps"] == ["ALL"], "the human decides: everything too"
    assert sv.parse_spec("x")["caps"] == []
    assert len(sv.CAPABILITIES) == 41 and sv.CAPABILITIES[13] == "NET_RAW", "the kernel's list, by number"
    text = sv.spec_text(sv.parse_spec("sniff:image=tools,cap=net_raw+net_admin"))
    assert "cap=NET_RAW+NET_ADMIN" in text and sv.parse_spec(text) == sv.parse_spec("sniff:image=tools,cap=NET_RAW+NET_ADMIN")


@pytest.mark.parametrize("value, near", [("NET_RAWW", "NET_RAW"), ("NETADMIN", "NET_ADMIN"), ("SYS_PTRAC", "SYS_PTRACE")])
def test_a_capability_that_is_none_is_refused_with_the_near_names(value, near):
    with pytest.raises(ValueError) as refused:
        sv.parse_spec(f"x:cap={value}")
    text = str(refused.value)
    assert text.startswith(f"--service x: cap={value} is no Linux capability") and near in text


def test_cap_is_refused_empty_or_with_all_beside_others():
    for value in ("", "+", "NET_RAW+"):
        with pytest.raises(ValueError, match="cap= is CAP"):
            sv.parse_spec(f"x:cap={value}")
    with pytest.raises(ValueError, match="ALL alone"):
        sv.parse_spec("x:cap=ALL+NET_RAW")


def test_the_capabilities_go_to_the_service_s_container_alone(config, tmp_path):
    built("tools")
    a = start("--service", "sniff:image=tools,cap=NET_RAW+NET_ADMIN")
    sv.check(a, s)
    argv, _ = sv.create_command(a, "agent-claude-1234abcd", a.services[0], tmp_path, s, set())
    assert "--cap-drop=ALL" in argv and "--security-opt=no-new-privileges" in argv
    assert argv.index("--cap-add=NET_RAW") > argv.index("--cap-drop=ALL")
    assert "--cap-add=NET_ADMIN" in argv and "--privileged" not in argv
    plain = start("--service", "other:image=tools")
    sv.check(plain, s)
    argv, _ = sv.create_command(plain, "pod", plain.services[0], tmp_path, s, set())
    assert not [word for word in argv if word.startswith("--cap-add")], "without cap=: none, as before"


def test_the_agent_s_container_gets_no_capability_of_a_service(config, tmp_path, monkeypatch):
    """The agent's own podman run: the supervisor's own capabilities (CAPS, which Firejail drops for the agent),
    never one of a service's cap= - its run line does not look at the services at all."""
    from launcher_source import launcher_source
    code = re.sub(r"#[^\n]*", "", launcher_source().split("def pod_commands", 1)[1].split("\ndef ", 1)[0])
    # (NET_RAW of the start's own mode open - Pentest Mode's restart, the user 2026-12-30 - never of a service)
    assert [" ".join(found.split()) for found in re.findall(r"for cap in ([^:]+):", code)] == [
        'CAPS + (["NET_BIND_SERVICE"] if a.log_dir else []) + ( ["NET_RAW"] if isolation_config(a).get("raw_sockets") '
        'else [])']
    assert "service" not in code.replace("--service", ""), "nothing of a service in the agent's run line"
    assert "NET_RAW" not in s.CAPS, "the agent's supervisor has no packet socket either"


def test_each_capability_is_said_once_with_what_it_means(config, tmp_path):
    built("tools")
    a = start("--service", "sniff:image=tools,cap=NET_ADMIN+NET_RAW+SYS_ADMIN+SETUID")
    sv.check(a, s)
    notes = [note for note in sv.notes(a) if "NET_ADMIN" in note]
    assert len(notes) == 1, notes
    note = notes[0]
    assert "for it alone" in note and "firewall" in note and "kill switch" in note
    assert "NET_RAW" in note and "past" in note, "raw packets past the firewall"
    assert "SYS_ADMIN" in note and "SETUID" in note and "proxy" in note.split("SETUID", 1)[1]
    for cap in sv.CAPABILITIES:
        assert sv.cap_meaning(cap) and "\n" not in sv.cap_meaning(cap) and len(sv.cap_meaning(cap)) < 160, cap
    assert sv.cap_meaning("ALL")
    row = sv.plan(a, s)[0]
    assert row["capabilities"] == ["NET_ADMIN", "NET_RAW", "SYS_ADMIN", "SETUID"]
    assert sv.record_entries(a, "pod")[0]["caps"] == ["NET_ADMIN", "NET_RAW", "SYS_ADMIN", "SETUID"]
    plain = start("--service", "other:image=tools")
    sv.check(plain, s)
    assert sv.plan(plain, s)[0]["capabilities"] == [] and sv.record_entries(plain, "pod")[0]["caps"] == []
    assert not [note for note in sv.notes(plain) if "capabilit" in note]


def test_list_shows_the_capabilities_and_files_of_a_service():
    st = load("starts_for_pcap_tests", "sandbox/starts.py")
    found = st.record_services({"services": [{"name": "pcap", "image": "pcap", "ports": [], "container": "c",
                                             "caps": ["NET_RAW", "bogus;rm"], "files": "/logs/service-files/x"},
                                            {"name": "db", "image": "redis", "ports": [6379]}]})
    assert found[0]["caps"] == ["NET_RAW"] and found[0]["files"] == "/logs/service-files/x"
    assert found[1]["caps"] == [] and found[1]["files"] is None


# -- files= --

def test_files_mounts_a_folder_of_the_run_on_this_host(config, tmp_path):
    built("tools")
    logs = tmp_path / "logs"
    a = start("--service", "sniff:image=tools,files=/out", log_dir=logs)
    sv.check(a, s)
    service = a.services[0]
    folder = sv.files_dir(a, service)
    assert folder.parent == logs / "service-files" / "claude-1234abcd" and folder.name.startswith("sniff-")
    assert sv.files_dir(a, service) == folder, "one folder for the service's whole run"
    argv, _ = sv.create_command(a, "pod", service, tmp_path, s, set())
    assert f"type=bind,src={folder},dst=/out,rw,nodev,nosuid" in " ".join(argv)
    assert sv.record_entries(a, "pod")[0]["files"] == str(folder)
    sv.make_files_dir(folder)
    assert folder.is_dir() and (folder.stat().st_mode & 0o777) == 0o777, "the service's own user writes there"
    assert (folder.parent.stat().st_mode & 0o777) == 0o700 and (folder.parent.parent.stat().st_mode & 0o777) == 0o700
    note = next(note for note in sv.notes(a) if "files" in note and "sniff" in note)
    assert str(folder) in note and "sandbox-ai service files" in note
    with pytest.raises(ValueError, match="files= is an absolute path"):
        sv.parse_spec("x:files=/etc")
    with pytest.raises(ValueError, match="once"):
        sv.parse_spec("x:files=/a,files=/b")
    with pytest.raises(ValueError, match="data= too"):
        sv.parse_spec("x:files=/a,data=/a")


def test_files_without_a_log_directory_go_to_the_state_folder(config, tmp_path):
    built("tools")
    a = start("--service", "sniff:image=tools,files=/out")
    sv.check(a, s)
    folder = sv.files_dir(a, a.services[0])
    assert folder.parent == tmp_path / "state" / "sandbox-ai" / "service-files" / "claude-1234abcd"


def test_filter_is_the_pcap_service_s_key(config, tmp_path):
    built("tools")
    with pytest.raises(ValueError, match="filter= is the pcap service's"):
        sv.check(start("--service", "x:image=tools,filter=tcp port 443"), s)
    built("pcap", "pcap")
    a = start("--service", "pcap:filter=tcp port 443 and not host 10.0.0.1")
    sv.check(a, s)
    argv, _ = sv.create_command(a, "pod", a.services[0], tmp_path, s, set())
    assert "--env" in argv and "PCAP_FILTER=tcp port 443 and not host 10.0.0.1" in argv
    with pytest.raises(ValueError, match="filter="):
        sv.parse_spec("pcap:filter=tcp\x01")


# -- the template pcap --

def test_the_pcap_template_brings_its_keys():
    info = sv.template_info("pcap")
    service = sv.parse_spec(f"pcap:{info['spec']}")
    assert service["caps"] == ["NET_RAW"], "tcpdump needs NET_RAW alone: -i any, no promiscuous mode"
    assert service["files"] == "/pcap" and service["ports"] == [] and info["build_network"]
    assert "pcap" in sv.builtin_images() and not info["arches"]


def test_the_pcap_containerfile_is_pinned_and_runs_as_a_user_of_its_own():
    text = (TEMPLATE / "Containerfile").read_text()
    froms = re.findall(r"^FROM (\S+)", text, re.M)
    assert froms == ["docker.io/library/debian:12.12-slim"], "an exact release: pinned by digest when it is built"
    assert re.search(r"\btcpdump=4\.99\.3-1\b", text) and re.search(r"\blibpcap0\.8=1\.10\.3-1\b", text)
    assert "tshark" not in text.split("\nFROM", 1)[1].split("RUN", 1)[1].split("\n\n")[0], "tcpdump alone: small"
    user = re.findall(r"^USER (\S+)", text, re.M)
    assert user and user[-1] != "0:0" and not user[-1].startswith("0") and user[-1].split(":")[0] not in \
        ("1", "2", "950", "951", "952", "953")
    assert re.search(r'^ENTRYPOINT \["/bin/sh", "/usr/local/bin/pcap-service"\]', text, re.M)
    assert "exec tcpdump" in (TEMPLATE / "pcap-service").read_text(), "PID 1: it handles SIGTERM itself"
    script = (TEMPLATE / "pcap-service").read_text()
    assert "-i any" in script and " -p" in script and "-U" in script and '"$PCAP_FILTER"' in script
    assert "-C " in script and "-W " in script and "umask 022" in script
    # a restart (sandbox-ai service restart) begins files of its own: the ones before it are never overwritten
    assert re.search(r'out="/pcap/capture-\$\(date -u \+%Y%m%d-%H%M%S\)\.pcap"', script) and '-w "$out"' in script
    assert "setcap" not in text, "no file capabilities: no-new-privileges would drop them; Podman's ambient set"


def test_the_pcap_service_s_limit_is_the_setting_pcap_limit(config, tmp_path):
    built("pcap", "pcap")
    a = start("--service", "pcap")
    sv.check(a, s)
    argv, _ = sv.create_command(a, "pod", a.services[0], tmp_path, s, set())
    assert "PCAP_FILE_MB=10" in argv and "PCAP_FILES=10" in argv, "the default: 100 MiB in 10 files"
    (tmp_path / "config" / "sandbox-ai").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "sandbox-ai" / "defaults.json").write_text(json.dumps({"version": 1, "pcap_limit": 500}))
    argv, _ = sv.create_command(a, "pod", a.services[0], tmp_path, s, set())
    assert "PCAP_FILE_MB=50" in argv
    (tmp_path / "config" / "sandbox-ai" / "defaults.json").write_text(json.dumps({"version": 1, "pcap_limit": 3}))
    argv, _ = sv.create_command(a, "pod", a.services[0], tmp_path, s, set())
    assert "PCAP_FILE_MB=1" in argv and "PCAP_FILES=3" in argv
    assert "--cap-add=NET_RAW" in argv and "--user" in argv and argv[argv.index("--user") + 1] == "10001:10001"


def test_pcap_limit_is_a_setting_of_its_own():
    cio = load("configio_for_pcap_tests", "sandbox/configio.py")
    dc = load("defaults_for_pcap_tests", "sandbox/defaults_cmd.py")
    assert "pcap_limit" in cio.DEFAULTS_KEYS and dc.BUILTIN["pcap_limit"] == sv.PCAP_LIMIT_DEFAULT == 100
    path = Path(os.environ["XDG_CONFIG_HOME"]) / "sandbox-ai" / "defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    a = s.parse_args(["claude"])
    for wrong in (0, -1, "10", True, 1 << 30):
        path.write_text(json.dumps({"version": 1, "pcap_limit": wrong}))
        with pytest.raises(ValueError, match="pcap_limit is a number of MiB"):
            s.load_user_defaults(a)
    path.write_text(json.dumps({"version": 1, "pcap_limit": 2048}))
    assert s.load_user_defaults(a)["pcap_limit"] == 2048


def test_a_missing_pcap_image_is_offered_with_what_its_capability_means(config):
    with pytest.raises(ValueError) as refused:
        sv.check(start("--service", "pcap"), s)
    fixes = refused.value.fixes
    assert fixes and fixes[0]["commands"] == [["sandbox-ai", "images", "build-image", "pcap", "--builtin", "pcap"]]
    assert "NET_RAW" in fixes[0]["security"]


# -- cmd= and entrypoint= --

def test_cmd_and_entrypoint_replace_the_image_s_own_word_by_word_without_a_shell(config, tmp_path):
    built("tools")
    a = start("--service", "x:image=tools,entrypoint=/bin/sh -c,cmd='echo $HOME; id' --x \"a b\"")
    sv.check(a, s)
    service = a.services[0]
    assert service["entrypoint"] == ["/bin/sh", "-c"] and service["cmd"] == ["echo $HOME; id", "--x", "a b"]
    argv, _ = sv.create_command(a, "pod", service, tmp_path, s, set())
    assert argv[argv.index("--entrypoint") + 1] == '["/bin/sh", "-c"]'
    assert argv[-4:] == [ID, "echo $HOME; id", "--x", "a b"], "after the image, each word an argument of its own"
    again = sv.parse_spec(sv.spec_text(service))
    assert again["cmd"] == service["cmd"] and again["entrypoint"] == service["entrypoint"]
    assert sv.plan(a, s)[0]["command"] == service["cmd"]
    for wrong in ("cmd=", "cmd='open", "entrypoint=a\x01"):
        with pytest.raises(ValueError, match="is a command line"):
            sv.parse_spec(f"x:{wrong}")
    plain = start("--service", "y:image=tools")
    sv.check(plain, s)
    argv, _ = sv.create_command(plain, "pod", plain.services[0], tmp_path, s, set())
    assert argv[-1] == ID and "--entrypoint" not in argv


# -- the state of the services --

def test_the_state_of_each_service_as_podman_has_it():
    st = load("service_state_tests", "sandbox/service_state.py")
    rows = [{"Names": ["agent-r-service-db"], "State": "running"},
            {"Names": ["agent-r-service-web"], "State": "running"},
            {"Names": ["agent-r-service-pcap"], "State": "exited", "ExitCode": 2},
            {"Names": ["agent-r-service-new"], "State": "created"}]
    calls = []

    def podman(argv, **kwargs):
        calls.append(argv)
        if argv[1] == "ps":
            assert "label=sandbox-ai.service" in argv
            return subprocess.CompletedProcess(argv, 0, json.dumps(rows), "")
        assert argv[1:4] == ["logs", "--tail", "3"] and argv[-1] == "agent-r-service-pcap"
        return subprocess.CompletedProcess(argv, 0, b"one\n", b"tcpdump: any: You don't have permission\n")
    directory = Path(os.environ["XDG_STATE_HOME"]) / "run"
    directory.mkdir()
    (directory / "services-ready.json").write_text(json.dumps({"ready": ["db"]}))
    record = {"directory": str(directory), "services": [
        {"name": "db"}, {"name": "web"}, {"name": "pcap"}, {"name": "new"}, {"name": "gone"},
        {"name": "late", "live": True}, {"name": "again", "restarting": True}]}
    services = [{"name": name, "container": f"agent-r-service-{name}"}
                for name in ("db", "web", "pcap", "new", "gone", "late", "again")]
    rows.append({"Names": ["agent-r-service-late"], "State": "running"})
    rows.append({"Names": ["agent-r-service-again"], "State": "running"})
    st.annotate([(services, record)], run=podman)
    states = {item["name"]: (item["state"], item["exit"]) for item in services}
    assert states == {"db": ("ready", None), "web": ("starting", None), "pcap": ("exited", 2),
                      "new": ("starting", None), "gone": ("gone", None), "late": ("ready", None),
                      "again": ("restarting", None)}
    assert services[2]["last"] == "one / tcpdump: any: You don't have permission"
    assert len([c for c in calls if c[1] == "ps"]) == 1, "one podman ps for all"
    st.annotate([(services, record)], run=lambda argv, **kw: subprocess.CompletedProcess(argv, 125, "", "locked"))
    assert {item["state"] for item in services} == {"unknown"}


def test_the_listing_says_a_service_that_ended():
    st = load("starts_text_for_pcap_tests", "sandbox/starts.py")
    text = st.services_text({"services": [{"name": "db", "ports": [5432], "state": "ready"},
                                          {"name": "pcap", "ports": [], "state": "exited", "exit": 1}]})
    assert text == "services: db:5432, pcap exited 1 (unchecked images)"


def test_a_start_with_the_new_keys_on_an_older_host_offers_its_update_first(monkeypatch):
    """hosts run HOST AGENT --service pcap (or cap= files= filter= cmd= entrypoint=) on a host whose sandbox-ai is
    known to be older than 0.2.89: its update offered before the start (its parser there would only refuse the keys);
    declined: refused, naming the update. A newer host, or none of these keys: nothing asked."""
    hosts = load("hosts_for_pcap_tests", "sandbox/hosts.py")
    offered = []
    monkeypatch.setattr(hosts, "older_than", lambda name, since: "0.2.88" if since == (0, 2, 89) else None)
    monkeypatch.setattr(hosts, "update_offered", lambda name, message, **kw: offered.append(message) or True)
    hosts.services_older("ct1", ["claude", "--service", "pcap:filter=tcp port 443", "--service=db:image=x,cap=NET_RAW"])
    assert offered == ["ct1: sandbox-ai 0.2.88 there does not know --service cap= filter= the template pcap (0.2.89)"]
    monkeypatch.setattr(hosts, "update_offered", lambda name, message, **kw: False)
    with pytest.raises(ValueError, match=r"update it \(sandbox-ai hosts update ct1\)"):
        hosts.services_older("ct1", ["claude", "--service", "db:image=x,cmd=redis-server"])
    hosts.services_older("ct1", ["claude", "--service", "db:image=postgres,port=5432"])  # (nothing new: not asked)
    monkeypatch.setattr(hosts, "older_than", lambda name, since: None)
    hosts.services_older("ct1", ["claude", "--service", "pcap"])
