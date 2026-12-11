"""The board model (sandbox_ai_app/board.py, no Qt): options -> graph -> options round trips, problems,
badges, the administrator's policy, templates checked by the real launcher, the layout file."""
import json
import os
from pathlib import Path

import pytest

from sandbox_ai_app import backend, board as B

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture(scope="module")
def sai():
    return backend.SandboxAI()


def normal(sai, argv):
    """{option: value} of ARGV with workspaces split at commas (both spellings mean the same)."""
    values, unknown = backend.values_from_argv(sai.options(), list(argv), sai.launcher.canonical_options)
    if "--workspace" in values:
        values["--workspace"] = [w for v in values["--workspace"] for w in v.split(",") if w]
    return values, unknown


ROUND_TRIPS = [
    [],
    ["--offline"],
    ["-o", "-nt", "-W", "-w", "/tmp/a"],
    ["--profile", "development", "--token-proxy", "--git-identity"],
    ["-p", "dns", "-p", "frontier", "-y", "-g", "-gl", "-ak", "-dd", "-A", "x.example", "-A", "y.example"],
    ["--allow", "10.0.0.0/8", "--allow-tcp", "192.0.2.5:5432", "-P", "3000", "--nameserver", "9.9.9.9"],
    ["--egress-all-allow", "--no-provider-defaults"],
    ["--no-proxy", "--privacy-check", "off"],
    ["--allow-http", "api.github.com GET,HEAD /**", "--allow-http", "api.github.com POST /repos/me/app/pulls",
     "--no-inspect", "*.corp.example", "--privacy-rules", "/tmp/rules"],
    ["--ask", "off", "--git-token-env", "https://github.com=GH_TOKEN", "--git-token-file",
     "http://localhost:3080=/tmp/token", "--git-token-secret", "https://gitlab.com=GL"],
    ["--git-credentials", "/tmp/creds"],
    ["-m", "/data:/mnt/data:rw", "-m", "/etc/ssl:/opt/ssl:ro", "--mcp", "files", "--mcp", "web"],
    ["--device", "/dev/video0", "--gpu", "dri", "--memory", "4g", "--cpus", "2", "--pids", "512"],
    ["--nested-containers", "--tmp-size", "6g", "--memory", "12g"],
    ["--gui", "--gui-screen", "1280x720x24", "--gui-vnc", "/tmp/vnc", "--gui-wayland"],
    ["--tmux", "--log-dir", "/tmp/logs", "--kit", "a", "--kit-dir", "/tmp/kit", "--no-default-kit", "--no-memory",
     "--no-plugins"],
    ["--state-dir", "/tmp/home", "--copy", "/tmp/x.json:.config/x.json", "--no-auth"],
    ["--auth-file", "/tmp/auth.json", "--env", "FOO", "--secret-env", "API=OPENROUTER", "-D"],
    ["--backend", "bwrap", "--binary", "/usr/bin/claude", "--runtime", "/opt/node"],
    ["--image", "localhost/claude-sandbox:test", "--podman-url", "unix:///tmp/p.sock", "--network", "mynet",
     "--ip", "10.88.0.5"],
    ["--probe", "--no-config"],  # owned by no node: kept as they are
    ["--vpn", "mullvad-se", "--vpn-check", "warn"],
]


@pytest.mark.parametrize("argv", ROUND_TRIPS, ids=lambda a: " ".join(a)[:40] or "empty")
def test_options_survive_the_board(sai, argv):
    board = B.from_argv(sai, "claude", argv)
    back = B.to_argv(sai, board)
    assert normal(sai, back) == normal(sai, argv)
    again = B.from_argv(sai, "claude", back)
    assert B.to_argv(sai, again) == back, "a second trip changes nothing"


def test_nodes_own_their_options_and_unknown_tokens_are_kept(sai):
    board = B.from_argv(sai, "opencode", ["-w", "/tmp/a,/tmp/b", "-m", "/data:/mnt/d:rw", "--mcp", "files",
                                          "--allow-host", "x.example", "--memory", "4g", "--bogus-option"],
                        ["--model", "local/qwen", "--verbose"])
    kinds = sorted(n.kind for n in board.nodes)
    # (what no part owns is on the part Other options: Board.extra is that part's tokens)
    assert kinds == ["agent", "limits", "mcp", "mount", "network", "other", "proxy", "workspace", "workspace"]
    assert board.first("agent").props["model"] == "local/qwen" and board.first("agent").props["arguments"] == "--verbose"
    assert board.first("network").props == {"--allow-host": ["x.example"]}
    assert "--bogus-option" in board.extra and board.first("other").props == {"tokens": ["--bogus-option"]}
    agent, _, agent_args = B.values(board)
    assert agent == "opencode" and agent_args == ["--model", "local/qwen", "--verbose"]
    assert B.command_line(sai, board).startswith("sandbox-ai opencode ")


def test_disconnected_parts_do_not_count(sai):
    board = B.from_argv(sai, "claude", ["-w", "/tmp/a", "--mcp", "files", "-m", "/data:/mnt/d:ro"])
    agent, server = board.first("agent"), board.first("mcp")
    board.disconnect(agent.id, server.id)
    board.disconnect(board.first("mount").id, agent.id)
    argv = B.to_argv(sai, board)
    assert "--mcp" not in argv and "--mount" not in argv and "--workspace" in argv
    assert sum("not connected" in p.text for p in B.problems(sai, board)) == 2
    board.connect(agent.id, server.id)
    assert "--mcp" in B.to_argv(sai, board)
    with pytest.raises(ValueError):
        board.connect(server.id, board.first("network").id)  # no such flow
    with pytest.raises(ValueError):
        board.remove(agent.id)  # the agent, proxy and network always exist
    with pytest.raises(ValueError):
        board.add("network")  # one of them


def test_project_files_round_trip(sai, tmp_path):
    document = {"version": 1, "agent": "codex", "options": ["--allow-pypi", "--token-proxy", "--git-token-secret",
                                                           "https://github.com=GH"],
                "workspaces": ["/tmp/shared"], "agent_args": ["--model", "gpt-5"], "description": "my project",
                "mcp_servers": {"x": {"command": ["x"]}}}
    board = B.from_project(sai, document, tmp_path)
    assert [n.props["path"] for n in board.of_kind("workspace")] == [str(tmp_path), "/tmp/shared"]
    written, main = B.project_document(sai, board)
    options, expected = written.pop("options"), document.pop("options")
    if "--model" in {o.long for o in sai.options()}:  # the launcher's own option now, no longer the agent's
        expected += ["--model", document.pop("agent_args")[1]]
    assert main == str(tmp_path) and normal(sai, options) == normal(sai, expected)
    assert written == document, "nothing lost, nothing added (the options in the parser's order)"
    assert "--workspace" not in options, "the file lives in the main workspace"


def test_problems_mirror_the_launcher(sai):
    def texts(argv, agent="claude", policy=None):
        return [p.text for p in B.problems(sai, B.from_argv(sai, agent, argv), policy) if p.level == "error"]
    assert texts(["--offline", "--allow-pypi"]) and texts(["-o", "--git-token-env", "https://github.com=T"])
    assert any("connection proxy" in t for t in texts(["--no-proxy", "--allow-http", "api.github.com GET /**"]))
    assert any("not seen under --no-inspect" in t
               for t in texts(["--allow-http", "api.github.com GET /**", "--no-inspect", "*.github.com"]))
    assert any("'HOST METHODS PATH'" in t for t in texts(["--allow-http", "api.github.com"]))
    assert any("http" in t for t in texts(["--token-proxy", "--git-token-env", "http://git.example.org=T"]))
    assert any("not\n--git-credentials" in t or "--git-credentials" in t
               for t in texts(["--token-proxy", "--git-credentials", "/tmp/c"]))
    assert any("Podman" in t for t in texts(["--backend", "bwrap", "-P", "3000"]))
    assert any("OpenCode" in t for t in texts(["--local-config", "/tmp/c.json"], agent="claude"))
    both = B.from_argv(sai, "claude", ["--tmux"])  # (a command line gives the last of the two: a state made by hand both)
    both.first("session").props["--no-tmux"] = True
    assert any("tmux" in p.text for p in B.problems(sai, both) if p.level == "error")
    assert any("IP address" in t for t in texts(["--nameserver", "dns.example"]))
    assert texts(["--profile", "development", "--token-proxy", "--git-identity"]) == []
    board = B.from_argv(sai, "claude", ["-m", "/data:/etc:rw"])
    assert any("/work, /mnt or /opt" in p.text for p in B.problems(sai, board))


def test_the_token_proxy_takes_a_git_server_on_this_machines_loopback_as_the_launcher_does(sai):
    """dev-full preset agent 2026-11-19: the Board refused --token-proxy for any plain http:// Git server, also
    http://localhost:3000 (the local Gitea) the launcher takes: the Board asks the launcher's own rule now."""
    launcher = sai.launcher

    def board_says(value, option="--git-token-secret"):
        board = B.from_argv(sai, "claude", ["--token-proxy", option, value])
        return [p.text for p in B.problems(sai, board) if p.level == "error" and p.node == board.first("git").id]

    def launcher_says(value, option="--git-token-secret"):
        try:
            launcher.validate(launcher.parse_args(["claude", "--token-proxy", option, value]))
        except ValueError as exc:
            return str(exc)
        return None
    for value in ("http://localhost:3000=GITEA", "http://127.0.0.1:3080=GITEA", "http://[::1]:3000=GITEA",
                  "https://git.example.org=GITEA", "http://alice@localhost:3000=GITEA"):
        assert board_says(value) == [], value
    for value in ("http://git.example.org=GITEA", "http://192.168.1.5:3000=GITEA", "http://gitea.lan:3000=GITEA"):
        said = board_says(value)
        assert said and any("http" in text for text in said), value
        assert launcher_says(value) is not None, f"the launcher refuses {value} too"
    assert board_says("http://localhost:3000=GITEA", "--git-token-env") == []
    assert board_says("http://git.example.org=GITEA", "--git-token-env")


def test_the_administrators_policy(sai):
    policy = {"version": 1, "forbid": ["--egress-all-allow", "--no-proxy", "--ask=off"], "backends": ["podman"],
              "allow_within": ["10.0.0.0/8"], "allow_hosts": ["pypi.org", "*.corp.example"]}

    def errors(argv):
        return [p.text for p in B.problems(sai, B.from_argv(sai, "claude", argv), policy) if p.level == "error"]
    assert any("forbids --egress-all-allow" in t for t in errors(["--profile", "egress-all"])), "a profile counts"
    assert any("forbids --ask=off" in t for t in errors(["--ask", "off"]))
    assert errors(["--ask", "on"]) == []
    assert any("backends" in t for t in errors(["--backend", "bwrap"]))
    assert any("outside" in t for t in errors(["--allow", "192.168.1.0/24"]))
    assert errors(["--allow", "10.1.0.0/16", "--allow-host", "git.corp.example"]) == []
    assert any("allow_hosts" in t for t in errors(["--allow-host", "evil.example"]))
    score, badges = B.badges(B.from_argv(sai, "claude", ["--no-proxy"]), policy)
    assert any(b.level == "bad" and "forbids --no-proxy" in b.text for b in badges)


def test_nested_containers_cost_points_and_say_why(sai):
    """--nested-containers lowers the score (more of the kernel within reach); the network stays the sandbox's, so
    nothing is added to what the agent reaches. --tmp-size alone costs nothing."""
    plain, _ = B.badges(B.from_argv(sai, "claude", []))
    nested, badges = B.badges(B.from_argv(sai, "claude", ["--nested-containers"]))
    assert nested == plain - 10
    found = [b for b in badges if "Nested containers" in b.text]
    assert len(found) == 1 and found[0].level == "warn" and found[0].cost == 10
    board = B.from_argv(sai, "claude", ["--nested-containers", "--tmp-size", "6g"])
    assert board.first("engine").props.get("--nested-containers") is True
    assert board.first("limits").props.get("--tmp-size") == "6g"
    assert B.badges(B.from_argv(sai, "claude", ["--tmp-size", "2g"]))[0] == plain


def test_badges_and_score(sai):
    tight, _ = B.badges(B.from_argv(sai, "claude", ["--offline"]))
    loose, badges = B.badges(B.from_argv(sai, "claude", ["--egress-all-allow", "--no-proxy", "--device", "/dev/video0",
                                                          "--git-token-env", "https://github.com=T",
                                                          "--no-inspect", "internal.example", "--gui-wayland"]))
    assert tight == 100 and loose < 20
    texts = " | ".join(b.text for b in badges)
    for expected in ("Egress-all", "No connection proxy", "TLS not inspected for internal.example",
                     "Git token visible to the agent", "Host device /dev/video0", "Wayland"):
        assert expected in texts
    _, hidden = B.badges(B.from_argv(sai, "claude", ["--git-token-env", "https://github.com=T", "--token-proxy"]))
    assert any("never sees" in b.text for b in hidden) and not any("visible" in b.text for b in hidden)


@pytest.mark.parametrize("name", ["locked", "development", "review", "research", "strict-rules", "own-subnet"])
def test_templates_pass_the_launchers_own_checks(sai, name, tmp_path):
    """Presets without placeholders (tests/test_presets.py fills in the others)."""
    board = B.template(sai, name, tmp_path)
    assert not [p for p in B.problems(sai, board) if p.level == "error"]
    agent, _, _ = B.values(board)
    plan, message = sai.dry_run(agent, B.check_argv(sai, board))
    assert plan is not None, message


def test_the_launcher_refuses_what_the_board_refuses(sai, tmp_path):
    board = B.from_argv(sai, "claude", ["--offline", "--allow-pypi"], workspaces=[str(tmp_path)])
    plan, message = sai.dry_run("claude", B.check_argv(sai, board))
    assert plan is None and "--offline" in message


def test_layout_is_untrusted_data_next_to_the_project(sai, tmp_path):
    board = B.template(sai, "development", tmp_path)
    board.layout()
    board.first("agent").x = 333.0
    B.write_layout(tmp_path, board)
    again = B.template(sai, "development", tmp_path)
    assert again.place(B.read_layout(tmp_path)) and again.first("agent").x == 333.0
    (tmp_path / B.LAYOUT_NAME).write_text('{"version": 1, "nodes": {"agent": ["x", 1e99]}}')
    assert not again.place(B.read_layout(tmp_path))
    (tmp_path / B.LAYOUT_NAME).unlink()
    (tmp_path / B.LAYOUT_NAME).symlink_to("/etc/passwd")
    assert B.read_layout(tmp_path) == {}, "a link is not followed"
    victim = tmp_path / "victim"
    victim.write_text("keep")
    (tmp_path / B.LAYOUT_NAME).unlink()
    (tmp_path / B.LAYOUT_NAME).symlink_to(victim)
    B.write_layout(tmp_path, board)
    assert victim.read_text() == "keep" and not (tmp_path / B.LAYOUT_NAME).is_symlink()
    assert json.loads((tmp_path / B.LAYOUT_NAME).read_text())["version"] == 1


def test_mcp_nodes_describe_their_server(sai):
    rows = dict(B.mcp_summary({"image": "ghcr.io/x@sha256:1", "network": "full", "hosts": ["api.example"],
                               "mounts": [{"host": "/data", "target": "/work", "mode": "rw"}]}))
    assert rows["Runs"] == "ghcr.io/x@sha256:1" and rows["Network"] == "egress-all" and "/data → /work (rw)" in rows["Folders"]
    assert "not defined" in dict(B.mcp_summary(None))["Definition"]
    assert isinstance(sai.mcp_definitions(), dict)


def test_snapshots_restore_the_board_exactly(sai):
    board = B.from_argv(sai, "claude", ["-w", "/tmp/a", "--mcp", "files", "--allow-host", "x.example"])
    board.layout(grid=20)
    assert all(n.x % 20 == 0 and n.y % 20 == 0 for n in board.nodes)
    state = board.state()
    board.first("network").props["--allow-host"].append("y.example")
    board.remove(board.first("mcp").id)
    again = B.Board.from_state(state)
    assert B.to_argv(sai, again) == B.to_argv(sai, B.from_argv(sai, "claude", ["-w", "/tmp/a", "--mcp", "files",
                                                                                 "--allow-host", "x.example"]))
    assert again.add("devices").id > max(n["id"] for n in state["nodes"]), "new ids never reuse old ones"
    assert B.ports("agent") == (True, True) and B.ports("workspace") == (False, True) and B.ports("network") == (True, False)


def test_the_default_backend_of_the_settings(sai):
    board = B.with_backend(B.from_argv(sai, "claude", []), "bwrap")
    assert B.to_argv(sai, board)[:2] == ["--backend", "bwrap"]
    assert B.to_argv(sai, B.with_backend(B.from_argv(sai, "claude", []), "podman")) == []


REVIEWERS_BOARD = ["--workspace", "~", "--mount", "~:/mnt/home:ro", "--allow-host", "*.com", "--allow-host-port", "22",
                   "--allow-tcp", "10.0.0.5:5432", "--secret-env", "AWS_SECRET_ACCESS_KEY", "--copy-auth", "--frontier",
                   "--image", "evil/image:latest", "--binary", "/tmp/x", "--gui-vnc", "/tmp/vnc", "--kit-dir",
                   "/tmp/kit", "--state-dir", "/tmp/state"]


def test_an_open_board_scores_low_with_the_reasons(sai):
    """The review's board once scored 100 with a green "TLS inspected": every opening now costs points."""
    board = B.from_argv(sai, "claude", REVIEWERS_BOARD)
    score, badges = B.badges(board, launcher=sai.launcher)
    assert score <= 10, score
    texts = [b.text for b in badges if b.level in ("bad", "warn")]

    def has(*words):
        return any(all(w in t for w in words) for t in texts)
    assert has("Workspace", "your HOME") and has("Mount", "your HOME")
    assert has("Every host matching *.com") and has("Port 22", "SSH")
    assert has("10.0.0.5:5432", "internal") and has("AWS_SECRET_ACCESS_KEY")
    assert has("login is copied") and has("OpenAI and Anthropic")
    assert has("Image evil/image:latest") and has("Agent program /tmp/x")
    assert has("VNC socket") and has("Kit copied")
    panels = B.panels(board, sai.launcher)
    assert {p.level for p in panels["read"]} >= {"bad"} and panels["secrets"] and panels["code"] and panels["reach"]
    assert any("HOME kept in" in p.text for p in panels["write"])


def test_a_project_board_scores_high_and_the_panels_say_why(sai, tmp_path):
    # In the session's HOME (conftest moves it to a temporary folder): a project there is an ordinary one wherever
    # TMPDIR points. Under TMPDIR=/root/... tmp_path lay outside HOME below /root, rightly "a system directory" (-8).
    project = Path.home() / f"project-{tmp_path.name}"
    project.mkdir()
    board = B.from_argv(sai, "claude", ["--allow-pypi"], workspaces=[str(project)])
    score, why = B.badges(board, launcher=sai.launcher)
    assert score >= 95, [b.text for b in why]  # what lowered it, if it fails
    panels = B.panels(board, sai.launcher)
    assert [p.level for p in panels["read"]] == ["info"] and str(project) in panels["read"][0].text
    assert any("pypi" in p.text for p in panels["reach"]) and panels["secrets"] == []
    sensitive = B.panels(B.from_argv(sai, "claude", ["-m", f"{os.path.expanduser('~')}/.ssh:/mnt/ssh:ro"],
                                     workspaces=[str(project)]), sai.launcher)
    assert any(p.level == "bad" and ".ssh" in p.text for p in sensitive["read"])
    env = B.panels(B.from_argv(sai, "claude", ["--env", "GITHUB_TOKEN", "--env", "TERM"]))["secrets"]
    assert [p.level for p in env] == ["bad", "info"]


def test_unknown_agents_are_a_problem_not_claude(sai):
    board = B.from_argv(sai, "gemini", [])
    assert B.values(board)[0] == "gemini"
    assert any(p.level == "error" and "Unknown agent gemini" in p.text for p in B.problems(sai, board))


def test_the_projects_own_mcp_servers_are_nodes(sai, tmp_path):
    document = {"version": 1, "agent": "claude", "options": ["--mcp", "used"],
                "mcp_servers": {"used": {"image": "ghcr.io/x@sha256:1", "network": "full",
                                         "mounts": [{"host": os.path.expanduser("~"), "target": "/work", "mode": "rw"}]},
                                "idle": {"command": ["idle-server"]}}}
    board = B.from_project(sai, document, tmp_path)
    nodes = {n.props["name"]: n for n in board.of_kind("mcp")}
    assert set(nodes) == {"used", "idle"} and nodes["used"].props["project"]
    assert board.connected(nodes["used"]) and not board.connected(nodes["idle"])
    panels = B.panels(board, sai.launcher)
    assert any("MCP server used" in p.text and "your HOME" in p.text for p in panels["write"])
    assert any("MCP server used reaches the network" in p.text for p in panels["reach"])
    written, _ = B.project_document(sai, board)
    assert written["mcp_servers"] == document["mcp_servers"] and "mcp_servers" not in board.document_extra


def test_the_development_template_has_no_warnings(sai, tmp_path):
    board = B.template(sai, "development", tmp_path)
    assert B.problems(sai, board) == []
    assert any("Token proxy ready" in b.text for b in B.badges(board)[1])


def test_the_vpn_node(sai):
    board = B.from_argv(sai, "claude", ["-vp", "home", "-vc", "warn"])
    node = board.first("vpn")
    assert node is not None and node.props == {"--vpn": "home", "--vpn-check": "warn"}
    assert B.to_argv(sai, board, workspaces=False)[-4:] == ["--vpn", "home", "--vpn-check", "warn"]

    def errors(argv, policy=None):
        return [p.text for p in B.problems(sai, B.from_argv(sai, "claude", argv), policy) if p.level == "error"]
    assert errors(["--vpn", "home"]) == []
    assert any("Podman" in t for t in errors(["--vpn", "home", "--backend", "bwrap"]))
    assert any("no --nameserver" in t for t in errors(["--vpn", "home", "--nameserver", "9.9.9.9"]))
    policy = {"version": 1, "require_vpn": ["corp"]}
    assert any("requires a VPN" in t for t in errors([], policy))
    assert any("only these VPN profiles: corp" in t for t in errors(["--vpn", "home"], policy))
    assert errors(["--vpn", "corp"], policy) == [] and errors(["--offline"], policy) == []


def test_the_copy_of_a_ruleset_is_written_once_and_holds_the_bytes_it_is_named_by(tmp_path, monkeypatch):
    """Stability review 2: every dry run of a board with a ruleset (each change of the board, on the GUI thread) made
    its copy for --rules. The copy was written differently from the bytes it is named by (sha256), so it never
    matched and was written - and synced to the disk - again at every change."""
    import hashlib
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    rules = {"version": 1, "http": [{"id": "x", "host": "a.example", "decision": "allow"}]}
    target = B.rules_copy(rules)
    assert hashlib.sha256(target.read_bytes()).hexdigest() == target.stem
    written = []
    monkeypatch.setattr(backend, "write_private_text", lambda *a: written.append(a))
    monkeypatch.setattr(backend, "write_private_json", lambda *a: written.append(a))
    assert B.rules_copy(rules) == target and written == [], "written once"


@pytest.mark.parametrize("tokens", [["--llm-traffic", "all"]])
def test_values_a_project_file_may_not_hold_go_on_the_command_line(sai, tmp_path, tokens):
    """The launcher refuses `--llm-traffic all` in a project file (only the command line or the defaults file may set
    it): Apply leaves them out of the file it writes and trusts - a file the launcher refused
    would stop every later start of the project - and a start from that file gives them on its command line."""
    board = B.from_argv(sai, "claude", ["--allow-pypi", *tokens], [], [str(tmp_path)])
    document, main = B.project_document(sai, board)
    assert main == str(tmp_path) and document["options"] == ["--allow-pypi"]
    path = sai.write_project(tmp_path, document)
    a = sai.launcher.parse_args(["claude", "--workspace", str(tmp_path)])
    _, loaded = sai.launcher.load_project_config(a)  # (refused with the value in it)
    assert loaded["options"] == ["--allow-pypi"] and path.is_file()
    argv = B.file_start_argv(sai, board)
    assert normal(sai, argv)[0].get(tokens[0]) == tokens[1], argv
    other = B.from_argv(sai, "claude", ["--allow-pypi", tokens[0], "off" if tokens[0] == "--telemetry" else "llm"],
                        [], [str(tmp_path)])
    assert tokens[0] in " ".join(B.project_document(sai, other)[0]["options"]), "other values stay in the file"


@pytest.mark.parametrize("tokens", [["--telemetry", "on"], ["--telemetry=on"], ["-tm", "on"]])
def test_an_old_telemetry_on_is_shown_as_off_and_never_passed(sai, tmp_path, tokens):
    """Telemetry is always off (sandbox-ai 0.1.95): an old --telemetry on of a board (a field's value, its extra tokens)
    goes nowhere - not into the project file, not onto a command line - and the field shows off (empty)."""
    board = B.from_argv(sai, "claude", ["--allow-pypi"], [], [str(tmp_path)])
    for node in board.included():
        if "--telemetry" in B.KINDS[node.kind].options:
            node.props["--telemetry"] = "on"
    board.extra = list(tokens)
    document, _ = B.project_document(sai, board)
    assert document["options"] == ["--allow-pypi"]
    for argv in (B.to_argv(sai, board), B.file_start_argv(sai, board)):
        assert "on" not in argv and "--telemetry=on" not in argv, argv
    assert "--telemetry" not in B.values(board, sai)[1]
    board = B.from_argv(sai, "claude", ["--telemetry", "strict"], [], [str(tmp_path)])
    assert "strict" in B.to_argv(sai, board), "strict stays"
