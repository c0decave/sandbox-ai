"""Split out of test_feature_matrix.py: test_feature_matrix_display_policy_llm."""
import json  # noqa: F401
import os  # noqa: F401
import re  # noqa: F401
import stat  # noqa: F401
from pathlib import Path  # noqa: F401
from test_feature_matrix import (  # noqa: F401
    AGENTS, TOKEN, accepts, address, fake_dev, m, provider, s, scenarios, vpn_address,
)
from test_feature_matrix_network_git import (  # noqa: F401
    listed,
)


# --- display: GUI, VNC, Wayland, tmux -------------------------------------------------------------------------

DISPLAY, display = scenarios()


@display
def gui(m):
    plan = m.plan("--gui", "--gui-screen", "800x600x16")
    assert plan["gui"] == {"display": s.GUI_DISPLAY, "screen": "800x600x16", "vnc": False}
    run = m.run("--gui")
    assert json.loads(run.files["gui.json"])["screen"] == "1920x1080x24" and run.env["DISPLAY"] == s.GUI_DISPLAY
    if m.backend == "podman":
        assert "--shm-size=1g" in run.create
    assert "gui.json" not in m.run().files and "DISPLAY" not in m.run().env


@display
def audio_virtual(m):
    """--audio virtual: in the plan, a sink inside the sandbox (audio.json, PULSE_SERVER); none without it."""
    assert m.plan("--audio", "virtual")["audio"] == "virtual" and m.plan()["audio"] is None
    run = m.run("--audio", "virtual")
    assert json.loads(run.files["audio.json"]) == {"kind": "virtual"}
    assert run.env["PULSE_SERVER"] == f"unix:{s.RUNTIME.AUDIO_SOCKET}"
    plain = m.run()
    assert "audio.json" not in plain.files and "PULSE_SERVER" not in plain.env


@display
def gui_vnc(m):
    vnc = m.tmp / "vnc"
    plan = m.plan("--gui-vnc", str(vnc))
    assert plan["gui"]["vnc"] is True  # implies --gui
    run = m.run("--gui-vnc", str(vnc))
    assert m.mount(vnc, s.VNC_DIR) in run.joined and stat.S_IMODE(vnc.stat().st_mode) == 0o700
    m.warned("--gui-vnc", str(m.work / "vnc"), match="--gui-vnc .*VNC socket")  # you decide: given, said


@display
def gui_wayland(m):
    m.refused("--gui-wayland", match="--gui-wayland requires WAYLAND_DISPLAY")
    m.monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-9")
    m.refused("--gui-wayland", match="Wayland socket not found")
    import socket
    sock = socket.socket(socket.AF_UNIX)
    path = Path(os.environ["XDG_RUNTIME_DIR"]) / "wayland-9"
    sock.bind(str(path))
    try:
        run = m.run("--gui-wayland")
        assert run.env["WAYLAND_DISPLAY"] == "wayland-0" and run.env["XDG_RUNTIME_DIR"] == "/run/user/0"
        assert m.mount(path, s.WAYLAND_TARGET) in run.joined and "--gui-wayland gives the agent access" in run.err
    finally:
        sock.close()


@display
def bad_screen(m):
    for value in ("800x600", "8x600x24", "800x600x12"):
        m.refused("--gui-screen", value, match="--gui-screen expects")


@display
def tmux_choice(m):
    assert m.plan()["tmux"] is False  # --no-tmux from the matrix's command line
    assert m.run().config["tmux"] is False
    a = s.parse_args([m.agent, "--backend", m.backend, "--tmux"])
    assert s.resolve_tmux(a) is True


# --- logs ---------------------------------------------------------------------------------------------------

LOGS, logs = scenarios()


@logs
def log_dir(m):
    logs_dir = m.tmp / "logs"
    plan = m.plan("--log-dir", str(logs_dir))
    assert plan["log_dir"] == str(logs_dir) and plan["proxy"]["log_dir"] == str(logs_dir)
    run = m.run("--log-dir", str(logs_dir))
    assert "add @denied4" in run.firewall and run.files["resolv.conf"] == "nameserver 127.0.0.1\n"
    assert run.config["watch"][:2] == ["/work", "/root"]  # file access is logged with an explicit --log-dir
    assert m.mount(logs_dir, s.LOG_DIR) in run.joined


@logs
def default_log_dir_only_for_the_proxy(m):
    run = m.run()
    assert run.config["watch"] == [] and "add @denied4" in run.firewall  # the default directory logs denials
    run = m.run("--no-proxy")
    assert run.a.log_dir is None and "@denied4" not in run.firewall
    assert run.files["resolv.conf"].startswith("# DNS is pinned")


@logs
def log_dir_refusals(m):  # you decide: given, and what the agent can do with the log is said
    m.warned("--log-dir", str(m.work / "logs"), match="--log-dir .*connection log")
    m.warned("--state-dir", str(m.tmp / "state"), "--log-dir", str(m.tmp / "state/logs"),
             match="--log-dir .* a workspace, mount or --state-dir: the agent can read and rewrite")


# --- MCP servers ----------------------------------------------------------------------------------------------

MCP, mcp = scenarios()


@mcp
def mcp_demo(m):
    plan = m.plan("--mcp", "demo")
    assert [{key: entry[key] for key in ("name", "instance", "socket", "own_limits")} for entry in plan["mcp"]] == \
        [{"name": "demo", "instance": "demo", "socket": str(s.mcp_socket_dir("demo") / "server.sock"),
          "own_limits": False}]
    assert plan["mcp"][0]["limits"]["memory"] == "8g" and plan["mcp"][0]["limits"]["pids"] == 4096
    run = m.run("--mcp", "demo", "--mcp", "demo")
    assert m.mcp_started == ["demo"]
    assert (f"src={s.mcp_socket_dir('demo')},dst={s.MCP_UPSTREAM_DIR}/demo" if m.backend == "podman"
            else f"--ro-bind {s.mcp_socket_dir('demo')} {s.MCP_UPSTREAM_DIR}/demo") in run.joined
    command = run.config["command"]
    if m.agent == "claude":
        assert json.loads(command[command.index("--mcp-config") + 1])["mcpServers"]["demo"]["command"] == "python3"
    elif m.agent == "codex":
        assert 'mcp_servers.demo.command="python3"' in command
    else:
        assert json.loads(run.env["OPENCODE_CONFIG_CONTENT"])["mcp"]["demo"]["type"] == "local"


@mcp
def mcp_refusals(m):
    m.refused("--mcp", "bad name", match="--mcp NAME")
    # Offline the server is still reached over its socket.
    assert m.plan("--offline", "--mcp", "demo")["mcp"][0]["name"] == "demo"


# --- administrator policy ---------------------------------------------------------------------------------------

POLICY, policy = scenarios()


@policy
def forbid_on_the_command_line(m):
    m.policy(forbid=["--no-proxy", "--privacy-check=off", "--ask=off"], message="see handbook")
    m.refused("--no-proxy", match=r"--no-proxy is not allowed by the administrator's policy .*\(see handbook\)")
    m.refused("--privacy-check", "off", match="--privacy-check=off is not allowed")
    m.refused("--ask", "off", match="--ask=off is not allowed")
    assert m.run("--privacy-check", "always").proxy["push_check"]  # another value is fine


@policy
def forbid_through_short_forms_and_profiles(m):
    m.policy(forbid=["--egress-all-allow", "--dangerously-skip-permissions"])
    m.refused("-E", match="--egress-all-allow is not allowed")
    m.refused("--profile", "egress-all", match="--egress-all-allow is not allowed")
    m.refused("-D", match="--dangerously-skip-permissions is not allowed")


@policy
def forbid_one_preset_leaves_the_others(m):
    """Regression: the presets share one list; forbidding --allow-github refused --allow-pypi too."""
    m.policy(forbid=["--allow-github"])
    assert m.plan("--allow-pypi")["https_hosts"][-2:] == s.PRESETS["pypi"]
    m.refused("--allow-github", match="--allow-github is not allowed")
    m.refused("--profile", "development", match="--allow-github is not allowed")
    m.monkeypatch.setenv("GH_PAT", TOKEN)
    m.refused("--git-token-env", "https://github.com=GH_PAT", match="--allow-github is not allowed")


@policy
def forbid_no_tmux(m):
    """Regression: --no-tmux stores False against the default None and slipped through."""
    m.policy(forbid=["--no-tmux"])
    m.refused(match="--no-tmux is not allowed")  # the matrix's command line has --no-tmux


@policy
def forbid_dns_covers_what_implies_it(m):
    """Regression: --nameserver (and --egress-all-allow) give DNS like --dns, but passed a forbidden --dns."""
    m.policy(forbid=["--dns"])
    for options in (["--dns"], ["--profile", "dns"], ["--nameserver", "9.9.9.9"], ["--egress-all-allow"]):
        m.refused(*options, match="--dns is not allowed")
    assert m.plan()["nameservers"] == []


@policy
def forbid_against_the_project_file(m):
    m.policy(forbid=["--no-proxy", "--allow-host"])
    m.project_file({"options": ["--no-proxy"]})
    m.refused(match="--no-proxy is not allowed")
    m.project_file({"options": ["--allow-host", "example.org"]})
    m.refused(match="--allow-host is not allowed")
    m.project_file({"options": ["--allow-pypi"]})
    assert "pypi.org" in m.plan()["https_hosts"]


@policy
def backends(m):
    m.policy(backends=["podman"])
    if m.backend == "bwrap":
        m.refused(match="The backend bwrap is not allowed")
    else:
        assert m.plan()["backend"] == "podman"


@policy
def network_ceiling(m):
    m.policy(allow_within=["10.0.0.0/8"], allow_hosts=["pypi.org", "files.pythonhosted.org", "*.corp.example"])
    plan = m.plan("--allow", "10.2.0.0/16", "--allow-tcp", "10.0.0.5:5432", "--allow-pypi",
                  "--allow-host", "git.corp.example")
    assert provider(m)[0] in plan["https_hosts"] and "git.corp.example" in plan["https_hosts"]
    m.refused("--allow", "192.0.2.0/24", match="192.0.2.0/24 lies outside the networks")
    m.refused("--allow-tcp", "192.0.2.5:22", match="192.0.2.5 lies outside")
    m.refused("--dns", match="1.1.1.1 lies outside")
    m.refused("--egress-all-allow", match="--egress-all-allow reaches beyond")
    m.refused("--allow-github", match="github.com is not among the hosts")
    m.refused("--frontier", match="is not among the hosts")
    if m.backend == "podman":
        m.refused("--allow-host-port", "3000", match="127.0.0.1 lies outside")
    run = m.run("--allow", "10.2.0.0/16")
    assert run.config["policy"]["allow_within"] == ["10.0.0.0/8"]


# --- project file (.sandbox-ai.json) ------------------------------------------------------------------------------

PROJECT, project = scenarios()


@project
def options_merge_and_the_command_line_adds(m):
    m.project_file({"options": ["--allow-pypi", "--memory", "2g"], "agent_args": ["--from-file"]})
    plan = m.plan("--allow-host", "example.org")
    assert plan["project_config"] == str(m.work / s.CONFIG_NAME)
    assert plan["https_hosts"] == provider(m) + s.PRESETS["pypi"] + ["example.org"]
    assert plan["limits"]["memory"] == "2g" and plan["agent_args"] == ["--from-file"]
    # The command line wins for single values and replaces the agent arguments.
    assert m.plan("--memory", "4g")["limits"]["memory"] == "4g"
    run = m.run(agent_args=["--mine"])
    assert run.config["command"][-1] == "--mine" and "--from-file" not in run.config["command"]
    assert m.plan("--no-config")["project_config"] is None


@project
def file_offline_against_command_line_allow(m):
    m.project_file({"options": ["--offline"]})
    assert m.plan()["offline"] is True
    m.refused("--allow-host", "example.org", match="--offline conflicts")
    m.project_file({"options": ["--no-proxy"]})
    m.refused("--token-proxy", match="--token-proxy needs the connection proxy")


@project
def auth_choice_of_the_command_line_replaces_the_files(m):
    login = m.private_file("login.json", '{"fixture": "file"}')
    m.project_file({"options": ["--auth-file", str(login)]})
    assert m.plan()["auth_mode"] == "file" and m.plan()["auth_file"] == str(login)
    assert m.plan("--no-auth")["auth_mode"] == "none"
    other = m.private_file("other.json", '{"fixture": "other"}')
    assert m.plan("--auth-file", str(other))["auth_file"] == str(other)
    target = s.AUTH_TARGETS[m.agent]
    copied = m.plan("--copy", f"{other}:{target}")
    assert copied["auth_mode"] == "manual" and copied["auth_file"] is None
    m.project_file({"options": ["--no-auth"]})
    assert m.plan("--copy-auth")["auth_mode"] == "copy"
    # Two choices on the command line are still one too many.
    m.refused("--copy-auth", "--auth-file", str(other), match="Choose one of")
    run = m.run("--auth-file", str(other))
    assert run.auth == ('{"fixture": "other"}', 0o600)
    assert m.run().auth is None  # the file's --no-auth


@project
def import_codex_auth_is_opencode_only(m):
    codex = m.private_file("codex-auth.json", json.dumps({"tokens": {}}))
    if m.agent != "opencode":
        m.refused("--import-codex-auth", str(codex), match="--import-codex-auth is supported only for OpenCode")
        m.project_file({"options": ["--import-codex-auth", str(codex)]})
        m.refused(match="--import-codex-auth is supported only for OpenCode")
    else:
        m.project_file({"options": ["--no-auth"]})
        assert m.plan("--import-codex-auth", str(codex))["auth_mode"] == "codex_import"


@project
def refused_files(m):
    path = m.project_file({"options": ["--allow-pypi"]}, trust=False)
    m.refused(match="is not trusted")
    s.trust_config(path)
    path.write_text(path.read_text().replace("pypi", "github"))
    m.refused(match="changed since it was trusted")
    for options, message in ((["--session", "x"], "option --session is not allowed"),
                             (["--workspace", "/elsewhere"], "option --workspace is not allowed"),
                             (["--state-dir", "relative"], "use absolute paths"),
                             (["--dry-run"], "option --dry-run is not allowed")):
        m.project_file({"options": options})
        m.refused(match=message)
    other = next(agent for agent in AGENTS if agent != m.agent)
    m.project_file({"agent": other})
    m.refused(match=f"is for {other}")
    path.unlink()
    m.refused(match="trusted project configuration .* is missing")


@project
def file_workspaces_and_kits(m):
    extra = m.tmp / "lib"
    extra.mkdir()
    m.project_file({"workspaces": [str(extra)], "options": ["--no-memory", "--no-default-kit"]})
    plan = m.plan()
    # (each folder with its own mode: e0ebca1e0 - the intro and the plan said read-write for every folder)
    assert plan["workspaces"] == [{"host": str(m.work), "sandbox": "/work", "mode": "rw"},
                                  {"host": str(extra), "sandbox": "/workspaces/lib", "mode": "rw"}]
    assert plan["kits"]["memory"] is None and plan["kits"]["sources"] == []
    run = m.run()
    assert m.mount(extra, "/workspaces/lib") in run.joined


# --- workspaces, files and the agent's own options ------------------------------------------------------------

AGENT, agent_options = scenarios()


@agent_options
def workspaces_and_mounts(m):
    data = m.tmp / "data"
    data.mkdir()
    run = m.run("--workspace-ro", "--mount", f"{data}:/opt/data:ro")
    assert run.config["watch"] == [] and m.plan("--workspace-ro")["workspace_mode"] == "ro"
    if m.backend == "podman":
        assert f"src={m.work},dst=/work,ro" in run.joined and f"src={data},dst=/opt/data,ro" in run.joined
    else:
        assert f"--ro-bind {m.work} /work" in run.joined and f"--ro-bind {data} /opt/data" in run.joined
    m.refused("--mount", f"{data}:/work:rw", match="Use --workspace to mount /work")
    m.refused("--mount", f"{data}:/etc/x:ro", match="Mount destinations must be under /work, /mnt or /opt")
    m.refused("--workspace", f"{m.work},{m.work / 'sub'}", match="Workspaces must not overlap")


@agent_options
def package_outside_agent_trees(m):
    """Review finding (HIGH): started from sandbox-ai.pyz or the AppImage, the package file and its unpacked copy in a
    workspace, an rw mount or --state-dir let the agent rewrite what runs next on the host: you decide - given, said."""
    package = m.work / "sandbox-ai.pyz"
    package.write_bytes(b"#!/bin/sh\n")
    copy = s.HERE.parent  # the launcher's own tree stands for the copy (it must hold the launcher)
    m.monkeypatch.setenv("SANDBOX_AI_PACKAGE", str(package))
    m.monkeypatch.setenv("SANDBOX_AI_PACKAGE_COPY", str(copy))
    m.warned(match="contains .*sandbox-ai.pyz")
    elsewhere = m.tmp / "bin"
    package.rename(elsewhere / "sandbox-ai.pyz")
    m.monkeypatch.setenv("SANDBOX_AI_PACKAGE", str(elsewhere / "sandbox-ai.pyz"))
    assert m.plan()["workspace"] == str(m.work)
    m.warned("--mount", f"{elsewhere}:/opt/tools:rw", match="--mount .* contains .*sandbox-ai.pyz")
    m.warned("--state-dir", str(copy / "state"), match="--state-dir .* lies in .*the copy sandbox-ai runs in")
    cache = m.tmp / "host" / ".cache" / "sandbox-ai"  # where the copies live (review finding): said
    (cache / "pyz").mkdir(parents=True)
    m.warned("--mount", f"{cache}:/mnt/c:rw", match=r"\.cache/sandbox-ai")
    m.warned("--mount", f"{cache / 'pyz'}:/mnt/c:rw", match=r"lies in .*\.cache/sandbox-ai")


@agent_options
def environment_variables(m):
    m.monkeypatch.setenv("MATRIX_VALUE", "visible")
    run = m.run("--env", "MATRIX_VALUE")
    assert run.env["MATRIX_VALUE"] == "visible" and run.config["secret_names"] == ["MATRIX_VALUE"]
    assert "visible" not in json.dumps(m.plan("--env", "MATRIX_VALUE"))
    m.refused("--env", "PATH", match="Sandbox-owned variable cannot be overridden: PATH")
    m.refused("--env", "MATRIX_UNSET", match="Host variable is not set")


def own_command(command):
    """The agent's own command of a sandbox's COMMAND: without what sandbox-ai runs before it at a start (/bin/sh -c
    LINES AGENT ARGS: with_start_prelude - Codex's device sign-in where the sandbox has no login)."""
    return command[3:] if command[:2] == ["/bin/sh", "-c"] and command[2].rstrip().endswith('exec "$0" "$@"') \
        else command


@agent_options
def dangerously_skip_permissions(m):
    run = m.run("-D")
    assert own_command(run.config["command"])[1:1 + len(s.DANGER_ARGS[m.agent])] == s.DANGER_ARGS[m.agent]
    assert all(run.env[k] == v for k, v in s.DANGER_ENV[m.agent].items())
    if m.agent == "codex":
        # The bypass replaces Codex's own sandbox switch.
        assert "--dangerously-bypass-approvals-and-sandbox" in run.config["command"]
        assert "danger-full-access" not in run.config["command"]
    plain = m.run()
    assert not any(flag in plain.config["command"] for flag in s.DANGER_ARGS[m.agent])
    assert (own_command(plain.config["command"])[1:3] == ["--sandbox", "danger-full-access"]) == (m.agent == "codex")
    # An interactive Codex start with nothing else configured for its login: its device sign-in first, where the
    # sandbox then has none; every other agent's command is the agent's own.
    assert (plain.config["command"][:2] == ["/bin/sh", "-c"] and "login --device-auth" in plain.config["command"][2]) \
        == (m.agent == "codex")
    assert own_command(m.run("--no-auth").config["command"]) == m.run("--no-auth").config["command"]


@agent_options
def local_config_is_opencode_only(m):
    config = m.private_file("opencode.json", json.dumps({"provider": {}}))
    if m.agent != "opencode":
        m.refused("--local-config", str(config), match="--local-config requires OpenCode")
        return
    plan = m.plan("--local-config", str(config), "--allow-tcp", "192.0.2.20:11434")
    assert plan["https_hosts"] == [] and plan["allow_tcp"] == ["192.0.2.20:11434"]  # no cloud provider
    run = m.run("--local-config", str(config), "--allow-tcp", "192.0.2.20:11434")
    assert run.env["OPENCODE_CONFIG"] == "/root/.config/opencode/opencode.jsonc"
    assert ".config/opencode/opencode.jsonc" in run.home_files


@agent_options
def image_binary_and_runtime(m):
    run = m.run("--image", "localhost/custom:1")
    other = next(agent for agent in AGENTS if agent != m.agent)
    if m.backend == "podman":
        assert "localhost/custom:1" in run.command and own_command(run.config["command"])[0] == m.agent
        assert m.run("--binary", "/opt/agent/bin/x").config["command"][0] == "/opt/agent/bin/x"
        m.refused("--runtime", "/opt", match="--runtime applies only to bwrap")
    else:
        # bwrap runs the host's executable, found on PATH and resolved.
        assert own_command(run.config["command"])[0] == str(m.tmp / "bin" / m.agent)
        assert m.run("--binary", other).config["command"][0] == str(m.tmp / "bin" / other)


# --- the sandbox's own network: --subnet, --subnet6, defaults.json, the policy's subnet_within -----------------

SUBNET, subnet = scenarios()


def defaults_json(document):
    path = Path(os.environ["HOME"]) / ".config/sandbox-ai/defaults.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **document}))
    return path


def network_value(run):
    return run.create[run.create.index("--network") + 1]


@subnet
def subnet_moves_only_the_sandbox(m):
    plan = m.plan("--subnet", "10.20.0.0/24")
    assert plan["sandbox_network"]["ipv4"] == {"subnet": "10.20.0.0/24", "address": "10.20.0.100",
                                               "gateway": "10.20.0.2", "dns": "10.20.0.3", "from": "--subnet"}
    run, plain = m.run("--subnet", "10.20.0.0/24"), m.run()
    if m.backend == "podman":
        assert network_value(run) == s.POD_NETWORK + ",-a,10.20.0.100,-n,24,-g,10.20.0.2,--dns-forward,10.20.0.3"
    else:
        assert "--cidr=10.20.0.0/24" in run.slirp and not any("--cidr" in part for part in plain.slirp)
    assert "sandbox network --subnet 10.20.0.0/24: the sandbox 10.20.0.100, gateway 10.20.0.2" in run.err
    # Nothing else follows the sandbox's address: the firewall, the proxy's redirect (to loopback), the resolver
    # files and what the proxy allows are those of a start without --subnet.
    # (but for slirp4netns's gateway, this host's loopback, kept hidden where it is now: launcher.host_hidden)
    hidden = (lambda text: text.replace("{ 10.20.0.2 } jump hidden", "{ 10.0.2.2 } jump hidden")) \
        if m.backend == "bwrap" else (lambda text: text)
    assert hidden(run.firewall) == plain.firewall and "redirect to :" in run.firewall
    own = re.compile(r" agent-[a-z]+-[0-9a-f]+")  # (the run's own host name differs from run to run)
    for name in ("resolv.conf", "nsswitch.conf", "hosts"):
        assert own.sub("", run.files[name]) == own.sub("", plain.files[name]), name
    assert {**run.proxy["allow"], "hidden": None} == {**plain.proxy["allow"], "hidden": None}
    assert run.proxy["allow"]["hidden"] == (["10.20.0.2"] if m.backend == "bwrap" else plain.proxy["allow"]["hidden"])
    # (only the name-follow's "own" names it: the sandbox's own network, never followed to)
    follow = dict(run.config.get("follow") or {})
    assert follow.pop("own", None) == ["10.20.0.0/24"] and (plain.config.get("follow") or {}).get("own") == []
    config = {**run.config, "follow": follow}
    assert "10.20.0" not in hidden(run.firewall) + json.dumps({**run.proxy, "allow": {**run.proxy["allow"], "hidden": 0}}) + \
        json.dumps(config)
    assert run.run_record["subnets"] == ["10.20.0.0/24"] and plain.run_record["subnets"] == []


@subnet
def default_layout_per_backend(m):
    network = m.plan()["sandbox_network"]
    if m.backend == "podman":
        assert network == {"ipv4": {"subnet": None, "from": "the host's addresses (pasta)"},
                           "ipv6": {"subnet": None, "from": "the host's addresses (pasta)"}}
    else:
        assert network["ipv4"]["subnet"] == "10.0.2.0/24" and network["ipv6"]["subnet"] == "fd00::/64"
    assert m.plan("--offline")["sandbox_network"] is None


@subnet
def subnet6_is_podman_only(m):
    if m.backend == "bwrap":
        m.refused("--subnet6", "fd20::/64", match=r"slirp4netns \(bwrap\) has no IPv6 option")
        return
    run = m.run("--subnet6", "fd20::/64")
    assert network_value(run) == s.POD_NETWORK + ",-a,fd20::100,-g,fd20::2"  # pasta: IPv6 is always a /64
    both = network_value(m.run("--subnet", "10.20.0.0/24", "--subnet6", "fd20::/64", "--allow-host-port", "3000"))
    assert "-T,3000" in both and "-a,10.20.0.100,-n,24,-g,10.20.0.2,-a,fd20::100,-g,fd20::2" in both


@subnet
def subnet_refusals(m):
    m.refused("--offline", "--subnet", "10.20.0.0/24", match="--offline conflicts")
    m.refused("--subnet", "192.168.0.0/16", match="overlaps 192.168.1.0/24, a network this host routes to")
    m.refused("--subnet", "10.20.0.0/26", match="/8 to /25")
    m.refused("--subnet", "8.8.8.0/24", match="not a private range")
    m.refused("--subnet", "127.0.0.0/8", match="loopback")
    m.refused("--subnet", "10.20.0.100/24", match="give the network address, 10.20.0.0/24")
    m.refused("--subnet", "fd20::/64", match="an IPv4 network")
    if m.backend == "podman":
        m.refused("--network", "lab", "--subnet", "10.20.0.0/24", match="with --network the Podman network decides")
        m.refused("--subnet6", "fd17:625c:f037:2::/64", match="a network this host routes to")


@subnet
def subnet_cannot_hide_allowed_destinations(m):
    """An allowed address inside the sandbox's own network would reach its gateway or DNS forwarder instead
    (slirp4netns's gateway leads to the host): refused, however the address came in."""
    for options, message in ((["--allow", "10.0.0.0/8"], "--allow 10.0.0.0/8 lies inside"),
                             (["--allow-tcp", "10.20.0.2:22"], "--allow-tcp 10.20.0.2:22 lies inside"),
                             (["--nameserver", "10.20.0.2"], "the nameserver 10.20.0.2 lies inside")):
        m.refused("--subnet", "10.20.0.0/24", *options, match=message)
    # A name that resolves into it at the start (a pinned host's address).
    m.monkeypatch.setattr(s, "resolve_hosts", lambda hosts: {h: ["10.20.0.7"] for h in hosts})
    m.monkeypatch.setattr(s, "resolve_pod_hosts", lambda a, hosts: {h: ["10.20.0.7"] for h in hosts})
    m.refused("--subnet", "10.20.0.0/24", match=r"10.20.0.7 \(an allowed host's address\) lies inside")


@subnet
def nameserver_at_the_dns_forwarder(m):
    """.3 is the backend's DNS forwarder to the host's resolvers (slirp4netns's own, pasta's --dns-forward)."""
    run = m.run("--subnet", "10.20.0.0/24", "--nameserver", "10.20.0.3")
    assert run.files["resolv.conf"] == "nameserver 10.20.0.3\n"
    assert accepts(run.firewall, "10.20.0.3", 53, "udp")
    if m.backend == "podman":
        assert network_value(run).endswith(",--dns-forward,10.20.0.3")


@subnet
def user_defaults_file(m):
    path = defaults_json({"subnet": "10.30.0.0/24", "subnet6": "fd30::/64"})
    network = m.plan()["sandbox_network"]
    assert network["ipv4"]["subnet"] == "10.30.0.0/24" and network["ipv4"]["from"] == str(path)
    # slirp4netns cannot move IPv6: the default is left out on bwrap, without an error.
    assert network["ipv6"]["subnet"] == ("fd30::/64" if m.backend == "podman" else "fd00::/64")
    assert m.plan("--subnet", "10.31.0.0/24")["sandbox_network"]["ipv4"]["subnet"] == "10.31.0.0/24"
    assert m.plan("--offline")["sandbox_network"] is None  # no network to give it to
    if m.backend == "podman":
        assert m.plan("--network", "lab")["sandbox_network"] is None
    # A default that clashes with this run's destinations is refused, naming where it came from.
    m.refused("--allow-tcp", "10.30.0.9:22", match=f"--subnet 10.30.0.0/24 \\(from {path}\\)")
    path.write_text(json.dumps({"version": 1, "subnet": "8.8.8.0/24"}))
    m.refused(match="not a private range")


@subnet
def project_file_sets_the_subnet(m):
    m.project_file({"options": ["--subnet", "10.40.0.0/24"]})
    assert m.plan()["sandbox_network"]["ipv4"]["subnet"] == "10.40.0.0/24"
    assert m.plan("--subnet", "10.41.0.0/24")["sandbox_network"]["ipv4"]["subnet"] == "10.41.0.0/24"
    # The file cannot use its own subnet to swallow an address it allows.
    m.project_file({"options": ["--subnet", "10.40.0.0/24", "--allow", "10.40.0.0/16"]})
    m.refused(match="--allow 10.40.0.0/16 lies inside")


@subnet
def policy_default_and_ceiling(m):
    m.policy(subnet="10.200.0.0/24", subnet_within=["10.200.0.0/16"])
    network = m.plan()["sandbox_network"]["ipv4"]
    assert network["subnet"] == "10.200.0.0/24" and network["from"].startswith("the administrator's policy")
    assert m.plan("--subnet", "10.200.9.0/24")["sandbox_network"]["ipv4"]["subnet"] == "10.200.9.0/24"
    m.refused("--subnet", "10.20.0.0/24", match="lies outside the networks the administrator's policy allows")
    run = m.run()
    if m.backend == "podman":
        assert "-a,10.200.0.100,-n,24,-g,10.200.0.2" in network_value(run)
    else:
        assert "--cidr=10.200.0.0/24" in run.slirp
    # Neither a project file nor your defaults widen it.
    m.project_file({"options": ["--subnet", "10.20.0.0/24"]})
    m.refused(match="--subnet 10.20.0.0/24 lies outside")
    m.project_file({"options": []})
    path = defaults_json({"subnet": "172.20.0.0/16"})
    m.refused(match=f"--subnet 172.20.0.0/16 \\(from {path}\\) lies outside")


@subnet
def policy_forbids_choosing(m):
    m.policy(forbid=["--subnet"], subnet="10.200.0.0/24")
    assert m.plan()["sandbox_network"]["ipv4"]["subnet"] == "10.200.0.0/24"  # the policy's own is no choice
    m.refused("--subnet", "10.200.0.0/24", match="--subnet is not allowed")
    m.project_file({"options": ["-sn", "10.201.0.0/24"]})  # the short form too
    m.refused(match="--subnet is not allowed")


@subnet
def remembered_approval_inside_the_subnet_is_skipped(m):
    approved = Path(os.environ["HOME"]) / ".config/sandbox-ai/approved.json"
    approved.parent.mkdir(parents=True)
    approved.write_text(json.dumps({str(m.work): {"hosts": [], "tcp": ["10.20.0.9:8443", "192.0.2.9:8443"]}}))
    approved.chmod(0o600)
    plan = m.plan("--subnet", "10.20.0.0/24")
    assert plan["allow_tcp"] == ["192.0.2.9:8443"]
    assert "not applied, inside the sandbox's own network: 10.20.0.9:8443" in m.run("--subnet", "10.20.0.0/24").err


# --- LLM servers (--llm NAME[:MODEL]) ---------------------------------------------------------------------------

LLM, llm_case = scenarios()
LLM_KEY = "sk-matrix-llm-key-0123456789abcdef"
PLACEHOLDER = "sandbox-ai-llm-key-placeholder"


def llm_endpoint(m, name="gpu", **record):
    """An endpoint in the host's store as `sandbox-ai llm add` keeps it, its key in the secret store (files)."""
    m.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    module = s.load_llm_module()
    store = module.load_store()
    store["endpoints"][name] = {"kind": "ollama", "url": "http://10.0.0.5:11434", "model": "qwen3:8b",
                                "api_key_secret": "LLM_KEY", **record}
    module.save_store(store)
    module.load_secret_store_module().FileStore().set("LLM_KEY", LLM_KEY)
    return module


@llm_case
def llm_opens_exactly_its_server(m):
    llm_endpoint(m)
    plan = m.plan("--llm", "gpu", "--no-provider-defaults")
    assert plan["https_hosts"] == [] and plan["allow_tcp"] == ["10.0.0.5:11434"] and plan["auth_mode"] == "none"
    assert plan["llm"]["opens"] == "10.0.0.5:11434" and plan["llm"]["key_secret"] == "LLM_KEY"
    run = m.run("--llm", "gpu", "--no-provider-defaults")
    assert accepts(run.firewall, "10.0.0.5", 11434) and not listed(run.firewall, "start_https4", "start_https6")
    assert run.proxy["allow"]["https"] == [] and run.proxy["allow"]["tcp"] == [["10.0.0.5", 11434]]
    # Without --no-provider-defaults the agent's provider stays reachable as well.
    assert m.plan("--llm", "gpu")["https_hosts"] == provider(m)


@llm_case
def llm_key_stays_with_the_proxy(m):
    llm_endpoint(m, headers={"CF-Access-Client-Secret": "LLM_KEY"})
    plan = m.plan("--llm", "gpu")
    run = m.run("--llm", "gpu")
    entry = run.proxy["llm"][0]
    assert entry["key"] == LLM_KEY and entry["headers"] == [["CF-Access-Client-Secret", LLM_KEY]]
    assert entry["addresses"] == ["10.0.0.5"] and entry["placeholder"] == PLACEHOLDER
    for where in (json.dumps(run.config), run.err, json.dumps(plan), "\n".join(run.home_text.values()),
                  run.files["hosts"], run.firewall):
        assert LLM_KEY not in where
    assert PLACEHOLDER in json.dumps(run.config["env"]) + "\n".join(run.home_text.values())


@llm_case
def llm_agent_configuration(m):
    llm_endpoint(m)
    run = m.run("--llm", "gpu:qwen3-coder:30b")
    if m.agent == "claude":
        assert run.env["ANTHROPIC_BASE_URL"] == "http://10.0.0.5:11434" and run.env["ANTHROPIC_API_KEY"] == ""
        assert run.env["ANTHROPIC_AUTH_TOKEN"] == PLACEHOLDER and run.env["ANTHROPIC_MODEL"] == "qwen3-coder:30b"
        assert json.loads(run.home_text[".claude/settings.json"])["skipWebFetchPreflight"] is True
        assert json.loads(run.home_text[".claude.json"])["hasCompletedOnboarding"] is True
    elif m.agent == "codex":
        profile = run.home_text[".codex/sandbox-ai-llm.config.toml"]
        assert 'base_url = "http://10.0.0.5:11434/v1"' in profile and 'model = "qwen3-coder:30b"' in profile
        # A server of your own: the provider waits an hour for a long prefill (llm.LOCAL_WAIT).
        assert "\nstream_idle_timeout_ms = 3600000\n" in profile.partition("[model_providers.")[2].partition("\n[")[0]
        assert run.config["command"][1:3] == ["--profile", "sandbox-ai-llm"] and run.env["SANDBOX_AI_LLM_KEY"] == PLACEHOLDER
    else:
        config = json.loads(run.home_text[".config/opencode/sandbox-ai-llm.json"])
        assert run.env["OPENCODE_CONFIG"] == "/root/.config/opencode/sandbox-ai-llm.json"
        # A server of your own: an hour for the response headers and each chunk, no limit for the whole request.
        assert config["provider"]["llm-gpu"]["options"] == {"baseURL": "http://10.0.0.5:11434/v1", "apiKey": PLACEHOLDER,
                                                            "timeout": False, "headerTimeout": 3_600_000,
                                                            "chunkTimeout": 3_600_000}
        assert config["model"] == "llm-gpu/qwen3-coder:30b"
    assert not any(s.AUTH_TARGETS[m.agent] == name for name in run.home_files)  # no cloud login handed over


@llm_case
def llm_claude_needs_the_anthropic_api(m):
    llm_endpoint(m, kind="openai-compatible", url="https://gw.example.org")
    if m.agent == "claude":
        # (a server without the Messages API: the connection proxy translates - unless that is switched off)
        # (translation off: said in a WARNING, the start goes on, nothing is translated)
        assert m.plan("--llm", "gpu", "--llm-translate", "never")["llm"]["translation"] is None
        assert m.plan("--llm", "gpu")["llm"]["translation"] == {"api": "anthropic-messages", "to": "openai-chat",
                                                                "policy": "auto"}
        llm_endpoint(m, kind="openai-compatible", url="https://gw.example.org", anthropic=True)
        assert m.plan("--llm", "gpu")["llm"]["translation"] is None
    assert m.plan("--llm", "gpu")["llm"]["api"] == {"claude": "anthropic-messages", "codex": "openai-responses",
                                                    "opencode": "openai-chat"}[m.agent]


@llm_case
def llm_at_openrouter(m):
    """OpenRouter as `sandbox-ai llm add openrouter -k openai-compatible -u https://openrouter.ai/api/v1 -s SECRET -m
    MODEL` keeps it (the help's section OpenRouter): only openrouter.ai, only below /api; Codex and OpenCode at
    https://openrouter.ai/api/v1, Claude Code (OpenRouter's Anthropic-compatible API, with or without -a) at
    https://openrouter.ai/api; the key stays with the proxy."""
    record = {"kind": "openai-compatible", "url": "https://openrouter.ai/api", "model": "anthropic/claude-sonnet-4.5"}
    llm_endpoint(m, name="openrouter", **record)  # (0.2.72: Claude Code works without -a: OpenRouter's host says it has the API)
    plan = m.plan("--llm", "openrouter", "--no-provider-defaults")
    assert plan["https_hosts"] == ["openrouter.ai"] and plan["llm"]["http_rule"] == "openrouter.ai * /api/**"
    assert plan["llm"]["agent_url"] == ("https://openrouter.ai/api" if m.agent == "claude"
                                        else "https://openrouter.ai/api/v1")
    run = m.run("--llm", "openrouter", "--no-provider-defaults")
    if m.agent == "claude":
        assert run.env["ANTHROPIC_BASE_URL"] == "https://openrouter.ai/api"
        assert run.env["ANTHROPIC_MODEL"] == "anthropic/claude-sonnet-4.5"
    assert run.proxy["llm"][0]["key"] == LLM_KEY and LLM_KEY not in json.dumps(run.config)


@llm_case
def llm_name_is_pinned_on_its_port(m):
    name = "llm.example.org"
    llm_endpoint(m, url=f"https://{name}:8443/team")
    run = m.run("--llm", "gpu", "--no-provider-defaults")
    assert f"{address(name)} {name}" in run.files["hosts"] and name in run.config["pinned"]
    assert accepts(run.firewall, address(name), 8443) and not listed(run.firewall, "start_https4", "start_https6")
    rule = run.proxy["http_rules"][0]
    assert rule["host"] == name and rule["path"] == "/team/**" and rule["addresses"] == [address(name)]
    assert run.proxy["llm"][0]["prefix"] == "/team" and run.proxy["llm"][0]["addresses"] == [address(name)]
    # A name that resolves to a public address gets no plain http.
    llm_endpoint(m, url=f"http://{name}:8000")
    m.refused("--llm", "gpu", match=f"plain http to {address(name)}")


@llm_case
def llm_on_the_hosts_loopback(m):
    llm_endpoint(m, url="http://localhost:11434")
    if m.backend == "bwrap":
        m.refused("--llm", "gpu", match="only the Podman backend")
        return
    plan = m.plan("--llm", "gpu")
    assert plan["host_ports"] == [11434] and plan["llm"]["agent_url"].startswith("http://127.0.0.1:11434")
    run = m.run("--llm", "gpu")
    assert run.proxy["llm"][0]["addresses"] == ["127.0.0.1"] and "tcp dport != { 11434 } return" in run.firewall


@llm_case
def llm_killswitch_keeps_exactly_the_server(m):
    """sandbox-ai net cut RUN api: the supervisor learns the --llm server as the start opened it - its address and
    port, or the host's port it listens on - and the provider's hosts only while the run reaches them."""
    llm_endpoint(m)
    killswitch = m.run("--llm", "gpu", "--no-provider-defaults").config["killswitch"]
    assert killswitch["api"] == {"https": [], "tcp": [["10.0.0.5", 11434]], "loopback": [], "names": []}
    killswitch = m.run("--llm", "gpu").config["killswitch"]
    assert killswitch["api"]["tcp"] == [["10.0.0.5", 11434]] and killswitch["api"]["names"] == provider(m)
    if m.backend == "podman":
        llm_endpoint(m, url="http://localhost:11434")
        killswitch = m.run("--llm", "gpu", "--no-provider-defaults").config["killswitch"]
        assert killswitch["api"]["loopback"] == [11434] and killswitch["host_ports"] == [11434]
        assert killswitch["api"]["tcp"] == []


@llm_case
def llm_refusals(m):
    llm_endpoint(m)
    m.refused("--llm", "gpu", "--no-proxy", match="drop --no-proxy")
    m.refused("--llm", "gpu", "--offline", match="--offline conflicts|drop --offline")
    m.refused("--llm", "nope", match="no LLM endpoint nope")
    m.refused("--llm", "gpu:bad model", match="--llm expects NAME")
    llm_endpoint(m, api_key_secret="MISSING")
    m.refused("--llm", "gpu", match="no secret MISSING")
    llm_endpoint(m, model=None, api_key_secret=None)
    m.refused("--llm", "gpu", match="name a model")
    assert m.plan("--llm", "gpu:m", "--no-proxy")["proxy"]["enabled"] is False  # no key: no proxy needed
    if m.agent == "codex":
        m.refused("--llm", "gpu:m", "--", "--profile", "x", match="drop -p/--profile")
    if m.agent == "opencode":
        config = m.private_file("oc.json", "{}")
        m.refused("--llm", "gpu:m", "--local-config", str(config), match="drop --local-config")
    if m.agent == "claude":
        m.monkeypatch.setenv("ANTHROPIC_MODEL", "x")
        m.refused("--llm", "gpu:m", "--env", "ANTHROPIC_MODEL", match="--llm sets ANTHROPIC_MODEL")


@llm_case
def llm_policy_and_project_file(m):
    llm_endpoint(m)
    m.project_file({"options": ["--llm", "gpu:from-the-file", "--no-provider-defaults"]})
    plan = m.plan()
    assert plan["llm"]["model"] == "from-the-file" and plan["https_hosts"] == []
    assert m.plan("--llm", "gpu:mine")["llm"]["model"] == "mine"  # the command line wins
    m.policy(forbid=["--llm"])
    m.refused(match="--llm is not allowed by the administrator's policy")
    m.policy(allow_within=["192.168.0.0/16"], allow_hosts=["*.corp.example"])
    m.refused("--no-config", "--llm", "gpu", match="10.0.0.5 lies outside the networks")
    llm_endpoint(m, url="https://llm.example.org:8443")
    m.refused("--no-config", "--llm", "gpu", match="llm.example.org is not among the hosts")
    llm_endpoint(m, url="https://llm.corp.example:8443")
    assert m.plan("--no-config", "--llm", "gpu")["llm"]["opens"].startswith("llm.corp.example:8443")


@llm_case
def llm_behind_its_vpn(m):
    """An endpoint added with --vpn: --llm starts the sandbox behind that VPN, and the server's name is resolved
    through the tunnel (a name only the VPN's resolver knows works), pinned and opened on its port alone."""
    m.vpn_profile()
    name = "llm.corp.example"
    llm_endpoint(m, url=f"https://{name}:8443", vpn="corp")
    if m.backend == "bwrap":
        m.refused("--llm", "gpu", match=r"--vpn corp \(from --llm gpu\) needs the Podman backend")
        return
    plan = m.plan("--llm", "gpu")
    assert plan["vpn"]["profile"] == "corp" and plan["llm"]["vpn"] == "corp"
    record = m.fake_vpn()
    run = m.run("--llm", "gpu", "--no-provider-defaults")
    assert "--llm gpu is reached through the VPN profile corp: the sandbox starts behind it" in run.err
    _, data = record.containers[0]
    assert data["resolve"] == [name]  # through the tunnel, not by the host
    assert f"{vpn_address(name)} {name}" in run.files["hosts"] and address(name) not in run.files["hosts"]
    assert accepts(run.firewall, vpn_address(name), 8443) and not listed(run.firewall, "start_https4", "start_https6")
    assert run.proxy["llm"][0]["addresses"] == [vpn_address(name)]
    # The same --vpn given as well is fine; another one is refused: a sandbox has one VPN.
    assert m.plan("--llm", "gpu", "--vpn", "corp")["vpn"]["profile"] == "corp"
    m.refused("--llm", "gpu", "--vpn", "home", match="this start has --vpn home; a sandbox has one VPN")
    m.policy(forbid=["--vpn"])
    m.refused("--llm", "gpu", match="--vpn is not allowed by the administrator's policy .*; --llm gpu is reached "
                                    "through it")
    m.policy(require_vpn=["corp"])
    assert m.plan("--llm", "gpu")["vpn"]["profile"] == "corp"  # the endpoint's VPN satisfies the policy
