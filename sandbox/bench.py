#!/usr/bin/env python3
"""The workbench (--service bench; sandbox-ai's own Containerfile service-images/bench): a container beside the agent
where it installs anything - Debian stable with root, reached with `ssh bench` - while its own sandbox stays as it is.

What it is
  A service like any other (services.py: the sandbox's pod, its network namespace, firewall, connection proxy,
  allow-list, approvals, kill switch and VPN; its user namespace; limits of its own) with what this module adds:
  - root of its own container with CHOWN, DAC_OVERRIDE, FOWNER and FSETID alone (service.json's cap=; what apt and dpkg
    need for files of other owners). Never SETUID or SETGID: with them it could become the connection proxy's user,
    which the firewall lets past, or take Tor Browser's group (services.CAP_MEANINGS); its SSH server is dropbear,
    whose initgroups for root is answered as done (bench-groups.c, LD_PRELOAD of dropbear alone), and apt downloads as
    root (APT::Sandbox::User). A cap= of yours replaces these, as for any service.
  - an SSH server on 127.0.0.1:PORT of the sandbox (2222; its first port=), key only: sandbox-ai makes a key pair and a
    host key at every start (ssh_proxy.host_key: Ed25519 without any library). The private key and an ssh config entry
    go into the agent's HOME (~/.ssh/sandbox-ai-bench-NAME, a marked block at the top of ~/.ssh/config: `Host NAME`),
    the host key is pinned in its ~/.ssh/known_hosts (by the alias sandbox-ai-bench-NAME and as [127.0.0.1]:PORT,
    [localhost]:PORT) - so `ssh bench CMD`, `scp FILE bench:` and `rsync -a DIR bench:` work as they are. The key
    pair reaches the container in its environment (never on podman's command line); no password exists.
  - the agent's workspaces where the agent has them (/work, /workspaces/NAME), each as the agent's is mounted (read-only
    where the agent's is; with --hide, what is hidden from the agent is hidden here too): a build there is the agent's.
  - its installs kept with the start (keep=yes of its spec): in a kept start /etc, /usr and the data= folders of its
    spec (/var, /opt, /root, /home, /srv) are Podman volumes of the start (services.volume_name; filled from the image
    when they are made), so a resume has everything again and `sandbox-ai delete START` removes them; in a start that
    is not kept, the container's own layer holds them and goes with the run.
  - the run's CA (the connection proxy's, when the run has one) in the system's certificates at every start, so apt,
    pip, npm, cargo, curl and git trust the proxy's HTTPS as the agent's tools do.
  - the package mirrors (MIRRORS: Debian's, PyPI, npm, crates.io), asked through the run's approvals like every other
    name; a question about one of them offers to allow them all for the run in one step (approvals choices,
    `sandbox-ai approvals allow ID --mirrors`; the app and the web page).

Standard library only.
"""
import contextlib
import errno
import importlib.util
import os
from pathlib import Path
import re
import stat

HERE = Path(__file__).resolve().parent
TEMPLATE = "bench"                      # service-images/bench
SYSTEM_DATA = ("/etc", "/usr")          # kept besides the spec's data= (no other service may name them: MASKED_DATA)
CAPS = ("CHOWN", "DAC_OVERRIDE", "FOWNER", "FSETID")  # service.json's cap= (a test holds them alike)
KEY_ENV, HOST_KEY_ENV, PORT_ENV, CA_ENV = "BENCH_AUTHORIZED_KEY", "BENCH_HOST_KEY", "BENCH_PORT", "BENCH_CA"
CA_TARGET = "/run/sandbox-ai-bench-ca/ca.pem"
CA_FILE = "bench-ca.pem"                # in the run's session folder: what is mounted at CA_TARGET
KEY_FILE = ".ssh/sandbox-ai-bench-{name}"
CONFIG_FILE = ".ssh/config"
KNOWN_FILE = ".ssh/known_hosts"
ALIAS = "sandbox-ai-bench-{name}"
BEGIN = "# >>> sandbox-ai bench {name} >>> (written at every start; sandbox-ai's, not yours)"
END = "# <<< sandbox-ai bench {name} <<<"
MARK = "# sandbox-ai bench {name}"      # the end of each of its known_hosts lines
# The package mirrors a bench's question offers to allow for the run in one step (net allow --allow-host each).
MIRRORS = {"Debian": ["deb.debian.org"], "PyPI": ["pypi.org", "files.pythonhosted.org"],
           "npm": ["registry.npmjs.org"], "crates.io": ["crates.io", "index.crates.io", "static.crates.io"]}
MIRROR_HOSTS = tuple(host for hosts in MIRRORS.values() for host in hosts)
CONFIG_LIMIT = 1 << 20
NOTE = ("service {name}: a workbench (Debian, root of its own container): the agent installs anything there with "
        "ssh {name} (apt-get, pip, npm, cargo); its key and host key are made for this start and put into the agent's "
        "~/.ssh; /work is the agent's own")

_siblings = {}


def sibling(name):
    loaded = _siblings.get(name)
    if loaded is None:
        spec = importlib.util.spec_from_file_location(f"sandbox_ai_{name}_for_bench", HERE / f"{name}.py")
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        _siblings[name] = loaded
    return loaded


def is_bench(service):
    """Whether SERVICE (services.check's entry, or run.json's) is a workbench: an image of the template bench."""
    if not isinstance(service, dict):
        return False
    return service.get("bench") is True or (service.get("record") or {}).get("builtin") == TEMPLATE


def benches(a):
    return [service for service in getattr(a, "services", None) or [] if is_bench(service)]


def port_of(service):
    ports = service.get("ports") or []
    return ports[0] if ports else 2222


# -- its data: kept with the start --

def data_mounts(a, service, key, volume_name):
    """[(path, "volume", volume)] of a workbench SERVICE (services.data_mounts): with keep=yes in a kept start (KEY,
    services.volume_key) a volume for /etc, /usr and each data= folder, in that order (VOLUME_NAME(key, service,
    index)); otherwise none - the container's own layer holds what is installed and goes with the run (a tmpfs over
    /usr would be empty, and memory)."""
    if not service.get("keep") or not key:
        return []
    folders = list(dict.fromkeys([*SYSTEM_DATA, *(service.get("data") or [])]))
    return [(path, "volume", volume_name(key, service, index)) for index, path in enumerate(folders)]


# -- the start's keys and the agent's ~/.ssh --

def make_keys(service, key_of=None):
    """SERVICE's key pair and host key of this start (kept in SERVICE["bench_keys"]; made once per start). KEY_OF:
    what makes one (ssh_proxy.host_key; tests), called with comment=."""
    found = service.get("bench_keys")
    if not found:
        make = key_of or sibling("ssh_proxy").host_key
        private, public = make(comment=f"sandbox-ai-bench-{service['name']}")
        host_private, host_public = make(comment="sandbox-ai-bench-host")
        found = service["bench_keys"] = {"private": private, "public": public, "host_private": host_private,
                                         "host_public": host_public}
    return found


def config_block(name, port):
    """The ~/.ssh/config block of the workbench NAME at 127.0.0.1:PORT: root, its key alone, its host key checked
    strictly against known_hosts by its alias - no agent, no forwarding, no other key tried."""
    return "\n".join([BEGIN.format(name=name), f"Host {name}", "    HostName 127.0.0.1", f"    Port {port}",
                      "    User root", f"    IdentityFile ~/{KEY_FILE.format(name=name)}", "    IdentitiesOnly yes",
                      f"    HostKeyAlias {ALIAS.format(name=name)}", "    StrictHostKeyChecking yes",
                      "    UserKnownHostsFile ~/.ssh/known_hosts", "    ForwardAgent no", "    ForwardX11 no",
                      "    ProxyCommand none", "    ProxyJump none", "    LogLevel ERROR",
                      END.format(name=name)]) + "\n"


def without_block(text, name):
    """TEXT (a ~/.ssh/config) without the block of the workbench NAME."""
    pattern = re.compile(r"^" + re.escape(BEGIN.format(name=name).split(" (", 1)[0]) + r"[^\n]*\n.*?^"
                         + re.escape(END.format(name=name)) + r"[^\n]*(?:\n|$)", re.M | re.S)
    return pattern.sub("", text)


def known_lines(name, port, public):
    """The known_hosts lines of the workbench NAME's host key PUBLIC (`ssh-ed25519 BASE64`)."""
    return [f"{host} {public} {MARK.format(name=name)}"
            for host in (ALIAS.format(name=name), f"[127.0.0.1]:{port}", f"[localhost]:{port}")]


# The agent's ~/.ssh is opened once and held (each component without following a link): `service add` writes into
# the HOME of a running agent, which can swap the folder for a link to one of the host's (the user's own ~/.ssh)
# between a check and a write - every read and write below is relative to the folder that was checked.
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)


def linked(exc):
    return isinstance(exc, OSError) and exc.errno in (errno.ELOOP, errno.ENOTDIR, errno.EMLINK)


def open_folder(home):
    """A handle of HOME/.ssh (made 0700 when it is not there), never through a link; ValueError otherwise."""
    folder = Path(home) / ".ssh"
    try:
        top = os.open(str(home), DIR_FLAGS)
    except OSError as exc:
        raise ValueError(f"{home}: {exc.strerror or exc}") from None
    try:
        with contextlib.suppress(FileExistsError):
            os.mkdir(".ssh", 0o700, dir_fd=top)
        try:
            fd = os.open(".ssh", DIR_FLAGS, dir_fd=top)
        except OSError as exc:
            if linked(exc):
                raise ValueError(f"{folder} is a link: sandbox-ai does not write the workbench's key through it") \
                    from None
            raise ValueError(f"{folder}: {exc.strerror or exc}") from None
    finally:
        os.close(top)
    try:
        os.fchmod(fd, 0o700)
    except OSError as exc:
        os.close(fd)
        raise ValueError(f"{folder}: {exc.strerror or exc}") from None
    return fd


def read_text(folder, name, shown):
    """The text of the file NAME in the folder handle FOLDER ("" when it is not there); ValueError for a link, what is
    not a file, or a file too large (SHOWN: its path, as said)."""
    try:
        fd = os.open(name, FILE_FLAGS, dir_fd=folder)
    except FileNotFoundError:
        return ""
    except OSError as exc:
        if linked(exc):
            raise ValueError(f"{shown} is a link: sandbox-ai does not write through it") from None
        raise ValueError(f"{shown}: {exc.strerror or exc}") from None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{shown} is not a file")
        data = stream.read(CONFIG_LIMIT + 1)
    if len(data) > CONFIG_LIMIT:
        raise ValueError(f"{shown} is larger than {CONFIG_LIMIT >> 20} MiB")
    return data.decode("utf-8", errors="replace")


def refuse_link(folder, name, shown):
    """ValueError when NAME in the folder handle FOLDER is a link (an earlier start's key: never written through)."""
    try:
        info = os.stat(name, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"{shown} is a link: sandbox-ai does not write the workbench's key through it")


def write_text(folder, name, text, mode=0o600):
    """TEXT as NAME in the folder handle FOLDER, atomically, mode MODE (a link there is replaced, never followed)."""
    temporary = f".{name}.{os.getpid()}.sandbox-ai"
    with contextlib.suppress(FileNotFoundError):
        os.unlink(temporary, dir_fd=folder)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                         getattr(os, "O_CLOEXEC", 0), mode, dir_fd=folder)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(text)
        os.replace(temporary, name, src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary, dir_fd=folder)
        raise


def home_files(home, entries):
    """Into the agent's HOME (the host's folder of its /root): for each workbench of ENTRIES ({"name", "port",
    "private", "host_public"}) its private key (~/.ssh/sandbox-ai-bench-NAME, 0600), its block at the top of
    ~/.ssh/config and its host key's lines in ~/.ssh/known_hosts - each replacing what an earlier start wrote there;
    what else the files hold stays. All through one handle of ~/.ssh (open_folder): a running agent that swaps the
    folder for a link meanwhile is never written through. ValueError when they cannot be written (a link, a file too
    large)."""
    shown = Path(home) / ".ssh"
    folder = open_folder(home)
    try:
        config = read_text(folder, "config", shown / "config")
        known = read_text(folder, "known_hosts", shown / "known_hosts")
        blocks = []
        for entry in entries:
            name = entry["name"]
            key = Path(KEY_FILE.format(name=name)).name
            refuse_link(folder, key, shown / key)
            write_text(folder, key, entry["private"], 0o600)
            write_text(folder, key + ".pub", entry["public"] + f" sandbox-ai-bench-{name}\n", 0o644)
            config = without_block(config, name)
            blocks.append(config_block(name, entry["port"]))
            marker = " " + MARK.format(name=name)
            known = "".join(line + "\n" for line in known.splitlines() if not line.endswith(marker))
            known += "".join(line + "\n" for line in known_lines(name, entry["port"], entry["host_public"]))
        # (first: ssh takes the first value it finds for a host, and a `Host *` of yours further down stays yours)
        write_text(folder, "config", "".join(blocks) + config, 0o600)
        write_text(folder, "known_hosts", known, 0o600)
    except OSError as exc:
        raise ValueError(f"{shown}: {exc.strerror or exc}") from None
    finally:
        os.close(folder)
    return [Path(home) / KEY_FILE.format(name=entry["name"]) for entry in entries]


def prepare_home(a, home, services=None, key_of=None):
    """At a real start (and `sandbox-ai service add`): each workbench of the start A (SERVICES, default its
    services) gets this start's keys and its files in the agent's HOME (the host's folder HOME). The private keys
    written; [] without a workbench."""
    found = [service for service in (services if services is not None else benches(a)) if is_bench(service)]
    if not found or home is None:
        return []
    entries = []
    for service in found:
        keys = make_keys(service, key_of)
        entries.append({"name": service["name"], "port": port_of(service), "private": keys["private"],
                        "public": keys["public"], "host_public": keys["host_public"]})
    return home_files(home, entries)


# -- its container --

def create_extras(a, service, session, l):
    """(podman create arguments, environment) a workbench SERVICE adds to its container (services.create_command):
    its port, its keys (from the environment: never on the command line), the run's CA, the agent's workspaces as the
    agent has them. ValueError when its keys were not made (prepare_home runs before the services start)."""
    keys = service.get("bench_keys")
    if not keys:
        raise ValueError(f"the workbench {service['name']}: its keys were not made for this start")
    argv = ["--env", f"{PORT_ENV}={port_of(service)}", "--env", KEY_ENV, "--env", HOST_KEY_ENV,
            "--env", "HOME=/root", "--workdir", "/work"]
    env = {KEY_ENV: keys["public"], HOST_KEY_ENV: keys["host_private"]}
    data = None
    with contextlib.suppress(Exception):  # (no proxy, or nothing usable: its HTTPS is then the internet's own)
        directory = getattr(a, "control_dir", None)
        data = sibling("browser").read_ca(directory) if directory else None
    if data:
        target = Path(session) / CA_FILE
        target.write_bytes(data)
        target.chmod(0o644)
        argv += [*l.mount_option(target, CA_TARGET, "ro"), "--env", f"{CA_ENV}={CA_TARGET}"]
    for source, inside, mode in workspace_mounts(a, session, l):
        argv += l.mount_option(source, inside, mode)
    return argv, env


def workspace_mounts(a, session, l):
    """[(host folder, sandbox path, ro|rw)] of the agent's workspaces for the workbench, as the agent's own are mounted
    (launcher.workspace_targets, workspace_mode) - then what --hide hides from the agent over them (hidden_mounts). A
    start that hides something whose plan is not known here (a service added while it runs): none at all, as the
    browser gets none then."""
    if not getattr(a, "workspaces", None):
        return []
    hides = list(getattr(a, "hide", None) or []) + list(getattr(a, "run_hide", None) or [])
    plan = getattr(a, "hide_plan", None)
    if hides and not plan:
        return []
    found = []
    for index, (source, inside) in enumerate(l.workspace_targets(a)):
        real = os.path.realpath(os.path.expanduser(str(source)))
        if not os.path.isdir(real) or any(c in real + inside for c in (",", "\n", "\r")):
            continue
        found.append((real, inside, l.workspace_mode(a, index)))
    if plan:
        found += [(str(source), target, "ro") for source, target, _ in l.hidden_mounts(a, session)]
    return found


# -- what is said --

def notes(a):
    """What a start with a workbench says before it runs (beside services.notes)."""
    found = []
    for service in benches(a):
        found.append(NOTE.format(name=service["name"]))
        lacking = [cap for cap in ("SETUID", "SETGID") if cap not in (service.get("caps") or [])]
        if lacking:
            found.append(f"service {service['name']}: no {' or '.join(lacking)}: nothing in it changes users (a "
                         "package script that does fails); apt runs as root")
        if not service.get("keep"):
            found.append(f"service {service['name']}: keep=no - what is installed goes with the run")
        elif not getattr(a, "keep_home", False) and not getattr(a, "state_dir", None) and \
                not getattr(a, "tmux_socket_dir", None):
            found.append(f"service {service['name']}: this start is not kept - what is installed goes with the run")
    return found


def intro_text(name, where):
    """The intro's line of the workbench NAME (WHERE: its addresses)."""
    return (f"- {name}: {where} - your workbench: Debian with root, install anything there (apt-get install -y, pip "
            f"install, npm install -g, cargo): `ssh {name} CMD`, `scp FILE {name}:`, `rsync -a DIR {name}:`; /work is "
            "this same folder there; what you install stays as long as the start is kept. Its network is yours "
            "(package mirrors are asked about like any name)")


def mirrors_text():
    return "; ".join(f"{label}: {', '.join(hosts)}" for label, hosts in MIRRORS.items())


def mirror_question(question, record):
    """Whether the approval QUESTION (of the run whose run.json is RECORD) is about a package mirror (MIRROR_HOSTS)
    in a run with a workbench: such a question offers to allow every mirror for the run in one step."""
    if not isinstance(question, dict) or not isinstance(record, dict):
        return False
    if not any(is_bench(item) for item in record.get("services") or []):
        return False
    names = [question.get(key) for key in ("host", "name")]
    offer = question.get("name_offer")
    if isinstance(offer, dict):
        names.append(offer.get("name"))
    return any(isinstance(name, str) and name.lower().rstrip(".") in MIRROR_HOSTS for name in names)
