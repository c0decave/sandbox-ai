"""Split out of test_feature_matrix.py: test_feature_matrix_network_git."""
import json  # noqa: F401
import nft_sim  # noqa: F401
import os  # noqa: F401
import types  # noqa: F401
from pathlib import Path  # noqa: F401
from test_feature_matrix import (  # noqa: F401
    GITHUB, TOKEN, accepts, address, fake_dev, m, provider, reached, s, scenarios, without_peek,
)


# --- network presets and allow options ------------------------------------------------------------------

NETWORK, network = scenarios()


def listed(firewall, *names):
    """Every element the start's firewall puts into the sets NAMES (nft_sim.elements)."""
    return [element for name in names for element in nft_sim.elements(firewall, name)]


@network
def defaults(m):
    plan = m.plan()
    assert plan["https_hosts"] == provider(m) and plan["nameservers"] == [] and plan["proxy"]["enabled"]
    run = m.run()
    for host in provider(m):
        assert f"{address(host)} {host}" in run.files["hosts"]
        assert reached(run.firewall, address(host), 443) == "proxy"
        # Port 80 reaches the proxy only, which reads the name it sends before anything is decided (the chain "peek":
        # tests/test_peek_before_asking.py) - never the address itself; the start allows it nothing there.
        assert reached(run.firewall, address(host), 80) == "proxy"
        assert reached(without_peek(run.firewall), address(host), 80) is None
        assert reached(without_peek(run.firewall), address(host), 443) == "proxy"
    assert not listed(run.firewall, "start_dns4", "start_dns6") and "\n  accept\n" not in run.firewall
    assert "redirect to :" in run.firewall  # every TCP connection passes the proxy
    if m.backend == "podman":
        assert run.create[run.create.index("--network") + 1] == s.POD_NETWORK


@network
def killswitch_knows_the_model_api_and_has_its_chain(m):
    """What sandbox-ai net cut needs during the run: the provider's hosts with the addresses the start pinned, the
    host's ports, the cut chain in the firewall, jumped to before anything of the output chain."""
    run = m.run("--allow-pypi")
    killswitch = run.config["killswitch"]
    assert killswitch["api"]["names"] == provider(m) and "pypi.org" not in killswitch["api"]["names"]
    assert killswitch["api"]["https"] == sorted({address(host) for host in provider(m)})
    assert killswitch["api"]["tcp"] == killswitch["api"]["loopback"] == [] and killswitch["host_ports"] == []
    assert killswitch["tor"] is False and killswitch["bypass"] == [] and killswitch["machine_host"] is None
    settings = s.RUNTIME.cut_settings(killswitch)  # as the supervisor takes it
    assert settings["api"]["https"] == killswitch["api"]["https"]
    assert " chain cut {\n }" in run.firewall
    output = run.firewall[run.firewall.index(" chain output {"):]
    assert output.splitlines()[1] == "  jump cut"
    # Without the provider's defaults there is no model API to keep: "api" keeps nothing then.
    assert m.run("--no-provider-defaults").config["killswitch"]["api"]["https"] == []


@network
def offline(m):
    plan = m.plan("--offline")
    assert plan["https_hosts"] == [] and plan["offline"] and not plan["proxy"]["enabled"]
    run = m.run("--offline")
    assert run.proxy is None and run.config["proxy"] is None and not run.config["ask"]
    assert not listed(run.firewall, "start_https4", "start_https6") and "redirect" not in run.firewall
    assert not any(name in run.env for name in s.CA_BUNDLE_VARIABLES)
    if m.backend == "podman":
        assert run.create[run.create.index("--network") + 1] == "none"


@network
def profile_offline_equals_offline(m):
    assert m.plan("--profile", "offline")["https_hosts"] == [] and m.plan("--profile", "offline")["offline"]


@network
def profile_development(m):
    hosts = m.plan("--profile", "development")["https_hosts"]
    assert hosts == list(dict.fromkeys(provider(m) + s.FRONTIER + s.PRESETS["pypi"] + GITHUB))


@network
def profile_frontier_and_flag_agree(m):
    assert m.plan("--profile", "frontier")["https_hosts"] == m.plan("--frontier")["https_hosts"] \
        == list(dict.fromkeys(provider(m) + s.FRONTIER))


@network
def profile_dns(m):
    plan = m.plan("--profile", "dns")
    assert plan["nameservers"] == s.DEFAULT_NAMESERVERS and plan["https_hosts"] == provider(m)
    run = m.run("--profile", "dns")
    assert all(accepts(run.firewall, ns, 53, "udp") for ns in s.DEFAULT_NAMESERVERS)
    assert run.files["resolv.conf"] == "".join(f"nameserver {ns}\n" for ns in s.DEFAULT_NAMESERVERS)


@network
def nameserver_replaces_defaults(m):
    run = m.run("--dns", "--nameserver", "9.9.9.9")
    assert run.files["resolv.conf"] == "nameserver 9.9.9.9\n"
    assert accepts(run.firewall, "9.9.9.9", 53) and "1.1.1.1" not in run.firewall


@network
def egress_all(m):
    plan = m.plan("--profile", "egress-all")
    assert plan["egress_all_allow"] and plan["nameservers"] == s.DEFAULT_NAMESERVERS
    run = m.run("--egress-all-allow")
    assert "\n  accept\n" in run.firewall and run.proxy["allow"]["all"] is True


@network
def presets(m):
    for preset in sorted(s.PRESETS):
        option = f"--allow-{preset}"
        assert m.plan(option)["https_hosts"] == list(dict.fromkeys(provider(m) + s.PRESETS[preset])), option


@network
def explicit_only(m):
    plan = m.plan("--no-provider-defaults", "--allow-host", "example.org")
    assert plan["https_hosts"] == ["example.org"]
    run = m.run("--no-provider-defaults", "--allow-host", "example.org")
    assert accepts(run.firewall, address("example.org"), 443)
    assert not any(address(h) in run.firewall for h in provider(m) if address(h) != address("example.org"))


@network
def allow_networks_and_tcp(m):
    run = m.run("--allow", "10.1.2.0/24", "--allow-tcp", "192.0.2.7:5432", "--allow-tcp", "[2001:db8::7]:22")
    assert accepts(run.firewall, "10.1.2.9", 1234) and not accepts(run.firewall, "10.1.3.9", 1234)
    assert accepts(run.firewall, "192.0.2.7", 5432) and not accepts(run.firewall, "192.0.2.7", 5433)
    assert accepts(run.firewall, "2001:db8::7", 22) and not accepts(run.firewall, "2001:db8::7", 23)
    assert run.proxy["allow"]["nets"] == ["10.1.2.0/24"]
    assert run.proxy["ssh"]["allowed_tcp"] == [["192.0.2.7", 5432], ["2001:db8::7", 22]]


@network
def host_port_is_podman_only(m):
    if m.backend == "bwrap":
        m.refused("--allow-host-port", "11434", match="--allow-host-port needs the Podman backend")
        return
    run = m.run("--allow-host-port", "11434", "--allow-host-port", "3080")
    network_value = run.create[run.create.index("--network") + 1]
    assert "-T,3080,-T,11434" in network_value and "-T,none" not in network_value
    assert "tcp dport != { 3080, 11434 } return" in run.firewall
    assert "127.0.0.1:3080 in the sandbox reaches port 3080" in run.err


@network
def named_network_and_static_ip(m):
    if m.backend == "bwrap":
        m.refused("--network", "lab", "--ip", "10.89.0.5", match="apply only to Podman")
        return
    run = m.run("--network", "lab", "--ip", "10.89.0.5", "--ip6", "fd00::5")
    assert run.create[run.create.index("--network") + 1] == "lab"
    assert run.create[run.create.index("--ip") + 1] == "10.89.0.5" and "--ip6" in run.create
    m.refused("--network", "lab", "--allow-host-port", "8080", match="--allow-host-port needs the Podman backend")


@network
def static_ip_needs_network(m):
    m.refused("--ip", "10.89.0.5", match="Static IP requires --network")
    m.refused("--network", "host", match="Use a named Podman network, not a special network mode")


@network
def offline_conflicts(m):
    for options in (["--allow-host", "example.org"], ["--allow-github"], ["--allow", "10.0.0.0/8"],
                    ["--allow-tcp", "192.0.2.1:22"], ["--dns"], ["--nameserver", "9.9.9.9"], ["--egress-all-allow"],
                    ["--frontier"], ["--profile", "development"], ["--allow-host-port", "3000"]):
        m.refused("--offline", *options, match="--offline conflicts with network permissions")
    # The profile is --offline too.
    m.refused("--profile", "offline", "--allow-pypi", match="--offline conflicts")


@network
def invalid_values(m):
    m.refused("--allow-host", "exa!mple.org", match="Invalid hostname")
    # several items in one value (commas, spaces): one bad item refuses the option and is named
    m.refused("--allow-host", "pypi.org exa!mple.org", match="exa!mple.org")
    m.refused("--allow-tcp", "192.0.2.1", match="--allow-tcp expects IP:PORT")
    m.refused("--nameserver", "fe80::1%eth0", match="scope ID")


# --- connection proxy -------------------------------------------------------------------------------------

PROXY, proxy = scenarios()


@proxy
def proxy_on_by_default(m):
    run = m.run()
    assert run.proxy["port"] == s.PROXY_PORT and run.proxy["push_check"] and run.proxy["no_inspect"] == []
    assert run.config["proxy"]["log"].startswith("connections-") and "push.json" in run.proxy_files
    assert all(run.env[name] == str(s.CA_DIR / "bundle.pem") for name in s.CA_BUNDLE_VARIABLES)
    assert run.env["NODE_EXTRA_CA_CERTS"] == str(s.CA_DIR / "ca.pem")
    assert str(s.PROXY_DIR) in run.joined
    # The connection log goes to the per-project default outside the workspace.
    assert run.a.log_dir.is_relative_to(Path(os.environ["HOME"]) / ".local/state/sandbox-ai/logs")


@proxy
def no_proxy(m):
    plan = m.plan("--no-proxy")
    assert not plan["proxy"]["enabled"] and plan["proxy"]["log_dir"] is None and plan["log_dir"] is None
    run = m.run("--no-proxy")
    assert run.proxy is None and "redirect" not in run.firewall and str(s.PROXY_DIR) not in run.joined
    assert not run.config["ask"] and "BROWSER" not in run.env and not any(n in run.env for n in s.CA_BUNDLE_VARIABLES)
    # Pushes are then checked by the agent's hooks only.
    assert ("core.hooksPath", s.PRIVACY_HOOKS) in git_config(run.env)


def git_config(env):
    """The GIT_CONFIG_* entries of ENV, in order: [(key, value)]."""
    return [(env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"]) for i in range(int(env.get("GIT_CONFIG_COUNT", 0)))]


@proxy
def no_inspect(m):
    run = m.run("--no-inspect", "Example.ORG", "--no-inspect", "*.corp.example")
    assert run.proxy["no_inspect"] == ["example.org", "*.corp.example"]
    assert m.plan("--no-inspect", "example.org")["proxy"]["no_inspect"] == ["example.org"]


@proxy
def no_inspect_of_a_public_git_host_needs_privacy_check_off(m):
    m.refused("--no-inspect", "github.com", match="would let pushes to github.com pass unchecked")
    m.refused("--no-inspect", "*.gitlab.com", match="gitlab.com")
    run = m.run("--no-inspect", "github.com", "--privacy-check", "off")
    assert run.proxy["no_inspect"] == ["github.com"] and not run.proxy["push_check"]
    assert "push.json" not in run.proxy_files and not run.proxy["ssh"]["block"]


@proxy
def allow_http_rules(m):
    run = m.run("--allow-host", "api.example.org", "--allow-http", "api.example.org GET,HEAD /repos/**")
    rule = run.proxy["http_rules"][0]
    assert rule["host"] == "api.example.org" and rule["methods"] == ["GET", "HEAD"]
    assert rule["addresses"] == [address("api.example.org")]


@proxy
def proxy_only_options_without_proxy(m):
    for switch in (["--no-proxy"], ["--offline"]):
        m.refused(*switch, "--allow-http", "example.org GET /", match="--allow-http needs the connection proxy")
        m.refused(*switch, "--token-proxy", match="--token-proxy needs the connection proxy")


@proxy
def privacy_check_modes(m):
    for mode, push in (("public", True), ("always", True), ("off", False)):
        run = m.run("--privacy-check", mode)
        assert run.proxy["push_check"] is push and run.proxy["ssh"]["block"] is push
        assert (("core.hooksPath", s.PRIVACY_HOOKS) in git_config(run.env)) is push
        assert ("push.json" in run.proxy_files) is push and (run.push or {}).get("mode") == (mode if push else None)


# --- approvals (--ask) -------------------------------------------------------------------------------------

APPROVALS, approvals = scenarios()
# Threads of every start that ask nothing: the memory watch, the safeguards, the system monitor's sampler
# (monitor.Recorder.loop), the workspaces' start checkpoint (checkpoints.Pending.checkpoint) and the watch of its
# network helper (endcause.EndWatch.watch_end: why the run ended).
# (watch_claude_login: a Claude run's login sync, also for a login given while it runs - login give, auth R3 0.2.91)
# (run: launcher_03.in_background's thread - the allowed names' lookup begun while the start's checks run: perf start p2)
ASKS_NOTHING = ("watch_memory", "watch_pins", "safeguards", "loop", "checkpoint", "watch_end", "limits",
                "watch_claude_login", "run")


@approvals
def ask_on_by_default(m):
    run = m.run()
    assert run.config["ask"] is True and run.config["ask_max_scope"] == "always"
    assert run.env["BROWSER"] == "/sandbox/session/bin/xdg-open" and run.env["PATH"].startswith("/sandbox/session/bin:")
    assert run.bin == sorted([s.PRIVACY_HELPER, *s.BROWSER_SHIMS])
    assert {"watch", "serve_browser"} <= set(m.threads)
    assert str(s.BROWSER_DIR) in run.joined


@approvals
def ask_off(m):
    run = m.run("--ask", "off")
    # No approval watchers; the threads are the canaries' (on by default) and the activity timeline's (the default
    # log directory is used).
    # (the memory watch runs as always: it asks nothing)
    threads = [name for name in m.threads if name not in ASKS_NOTHING]
    assert run.config["ask"] is False and "BROWSER" not in run.env and threads == ["follow", "collect"]
    assert run.proxy is not None  # the proxy still runs; it just refuses instead of asking
    assert str(s.BROWSER_DIR) not in run.joined


@approvals
def no_questions_without_the_proxy(m):
    for options in (["--no-proxy"], ["--offline"]):
        run = m.run(*options)
        assert run.config["ask"] is False and set(m.threads) - set(ASKS_NOTHING) == {"follow"}, options  # the canaries' only


@approvals
def remembered_approvals_join_the_options(m):
    approved = Path(os.environ["HOME"]) / ".config/sandbox-ai/approved.json"
    approved.parent.mkdir(parents=True)
    approved.write_text(json.dumps({str(m.work): {"hosts": ["remembered.example"], "tcp": ["192.0.2.9:8443"]}}))
    approved.chmod(0o600)
    plan = m.plan()
    assert "remembered.example" in plan["https_hosts"] and "192.0.2.9:8443" in plan["allow_tcp"]
    # Approved, not chosen: no SSH there.
    run = m.run()
    assert run.proxy["ssh"]["allowed_tcp"] == [] and "allowed because you approved them always" in run.err
    # Below "always" the policy keeps them out.
    m.policy(max_approval_scope="run")
    assert "remembered.example" not in m.plan()["https_hosts"]
    assert m.run().config["ask_max_scope"] == "run"


# --- Git tokens, --token-proxy and identity ---------------------------------------------------------------

GIT, git = scenarios()


@git
def token_env_in_the_sandbox(m):
    m.monkeypatch.setenv("GH_PAT", TOKEN)
    plan = m.plan("--git-token-env", "https://github.com=GH_PAT")
    assert plan["git_credentials"] == [{"url": "https://github.com", "user": "x-access-token", "env": "GH_PAT"}]
    assert set(GITHUB) <= set(plan["https_hosts"])  # implied --allow-github
    run = m.run("--git-token-env", "https://github.com=GH_PAT")
    assert run.env["SANDBOX_GIT_TOKEN_0"] == run.env["GH_TOKEN"] == TOKEN
    # The run's helper for logins added during the run comes first; the start's login after it (and wins).
    keys = [key for key, _ in git_config(run.env)]
    assert keys[:2] == ["credential.helper", "credential.https://github.com.helper"] and run.proxy["git_tokens"] == []
    assert TOKEN not in run.err and TOKEN not in json.dumps(plan)


@git
def token_proxy_keeps_the_token_out(m):
    m.monkeypatch.setenv("GH_PAT", TOKEN)
    run = m.run("--git-token-env", "https://github.com=GH_PAT", "--token-proxy")
    assert TOKEN not in json.dumps(run.config) and "GH_TOKEN" not in run.env
    assert not any(key.startswith("SANDBOX_GIT_TOKEN") for key in run.env)
    assert run.proxy["git_tokens"] == [{"host": "github.com", "port": 443, "user": "x-access-token", "loopback": False,
                                        "token": TOKEN}]
    assert TOKEN not in "\n".join(run.home_files) and TOKEN not in run.err


def git_login(m, url, secret="GITEA", token=TOKEN, user="alice"):
    """A login of sandbox-ai git-logins with its token in the secrets (files)."""
    m.monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    if token is not None:
        s.load_secret_store_module().store().set(secret, token)
    assert s.load_git_logins_module().main(["add", url, "--secret", secret, "--user", user], out=lambda line: None) == 0


@git
def git_logins_reach_the_proxy_never_the_agent(m):
    """sandbox-ai git-logins: every run's proxy adds them; the agent's sandbox holds no token, no helper for it."""
    git_login(m, "http://localhost:3080")
    plan = m.plan("--allow-host-port", "3080") if m.backend == "podman" else m.plan()
    assert plan["git_logins"] == [{"url": "http://localhost:3080", "user": "alice"}]
    run = m.run(*(["--allow-host-port", "3080"] if m.backend == "podman" else []))
    assert run.proxy["git_tokens"] == [{"host": "localhost", "port": 3080, "user": "alice", "loopback": True,
                                        "token": TOKEN}]
    assert TOKEN not in json.dumps(run.config) and TOKEN not in run.err and TOKEN not in "\n".join(run.home_files)
    assert not any(key.startswith("SANDBOX_GIT_TOKEN") for key in run.env)
    # Off for a start, or without the proxy: nothing.
    assert m.run("--git-logins", "off").proxy["git_tokens"] == []
    assert m.plan("--no-proxy")["git_logins"] == []


@git
def an_identity_replaces_the_default_logins_and_commit_name(m):
    """--identity NAME: its commit name and address, its Git logins instead of git-logins', its publish logins;
    an identity without logins has none at all (an investigation's sandbox carries none of your accounts)."""
    git_login(m, "https://github.com", secret="GH_DEFAULT", token="ghp_" + "d" * 36)  # the identity default
    store = s.load_secret_store_module().store()
    store.set("GH_C0DECAVE", "ghp_" + "c" * 36)
    store.set("PYPI_C0DECAVE", "pypi-c0decave-token")
    m.monkeypatch.setattr(s, "_identities_module", None)
    module = s.load_identities_module()
    for argv in (["add", "c0decave", "--name", "dash", "--email", "c0decave@users.noreply.github.com"],
                 ["login", "c0decave", "https://github.com", "--secret", "GH_C0DECAVE", "--user", "c0decave"],
                 ["publish", "c0decave", "pypi", "--secret", "PYPI_C0DECAVE"], ["add", "investigation"]):
        assert module.main(argv, out=lambda line: None) == 0
    run = m.run("--identity", "c0decave", "--publish", "pypi")
    pairs = {run.env[f"GIT_CONFIG_KEY_{i}"]: run.env[f"GIT_CONFIG_VALUE_{i}"]
             for i in range(int(run.env["GIT_CONFIG_COUNT"]))}
    assert pairs["user.name"] == "dash" and pairs["user.email"] == "c0decave@users.noreply.github.com"
    assert [(t["host"], t["user"], t["token"]) for t in run.proxy["git_tokens"]] == [
        ("github.com", "c0decave", "ghp_" + "c" * 36)]  # the identity's, not default's
    assert [(e["host"], e["key"]) for e in run.proxy["api_keys"]] == [("upload.pypi.org", "pypi-c0decave-token")]
    assert "ghp_" not in json.dumps(run.env) and "pypi-c0decave-token" not in json.dumps(run.env)
    plan = m.plan("--identity", "c0decave")
    assert plan["identity"] == {"name": "c0decave", "commit_name": "dash",
                                "commit_email": "c0decave@users.noreply.github.com", "git": ["https://github.com"],
                                "publish": ["pypi"]}
    assert plan["git_logins"] == [{"url": "https://github.com", "user": "c0decave"}]
    # The investigation's sandbox: no login at all, though default has one.
    bare = m.run("--identity", "investigation")
    assert bare.proxy["git_tokens"] == [] and "user.name" not in json.dumps(bare.env)
    m.refused("--identity", "investigation", "--publish", "pypi",
              match="identity investigation has no login for it; add one with: sandbox-ai identities publish")
    # Without --identity: default, as before.
    assert [t["user"] for t in m.run().proxy["git_tokens"]] == ["alice"]
    m.refused("--identity", "nobody", match="no such identity")
    m.refused("--identity", "c0decave", "--git-identity", match="drop --git-identity")


@git
def a_start_option_wins_over_git_logins_for_its_server(m):
    git_login(m, "https://github.com", secret="GH_LOGIN", token="ghp_" + "b" * 36)
    git_login(m, "https://git.example.org", secret="OTHER", token="glpat-" + "c" * 20)
    m.monkeypatch.setenv("GH_PAT", TOKEN)
    run = m.run("--git-token-env", "https://github.com=GH_PAT", "--allow-host", "git.example.org")
    # github.com: the start's token, for the agent (as before); git.example.org: the login, in the proxy.
    assert run.env["SANDBOX_GIT_TOKEN_0"] == TOKEN
    assert [(t["host"], t["token"]) for t in run.proxy["git_tokens"]] == [("git.example.org", "glpat-" + "c" * 20)]


@git
def a_login_whose_secret_is_missing_is_left_out_and_said(m):
    git_login(m, "https://git.example.org", secret="NOT_KEPT", token=None)
    run = m.run("--allow-host", "git.example.org")
    assert run.proxy["git_tokens"] == [] and "no secret NOT_KEPT" in run.err


@git
def token_file_other_host(m):
    token = m.private_file("token", TOKEN + "\n")
    plan = m.plan("--git-token-file", f"https://git.example.org={token}")
    assert "git.example.org" in plan["https_hosts"] and plan["git_credentials"][0]["file"] == str(token)
    loose = m.private_file("loose", TOKEN, mode=0o644)
    m.refused("--git-token-file", f"https://git.example.org={loose}", match="must belong to you and be private")


@git
def token_proxy_refusals(m):
    m.monkeypatch.setenv("GITEA", TOKEN)
    m.refused("--git-token-env", "http://git.example.org=GITEA", match="plain http would send the token unencrypted")
    # Plain http is for the host's loopback only (Podman); there the proxy adds the token to that port only.
    if m.backend == "podman":
        run = m.run("--token-proxy", "--git-token-env", "http://localhost:3080=GITEA")
        assert run.proxy["git_tokens"] == [{"host": "localhost", "port": 3080, "user": "x-access-token",
                                            "loopback": True, "token": TOKEN}] and TOKEN not in json.dumps(run.env)
    else:
        m.refused("--token-proxy", "--git-token-env", "http://localhost:3080=GITEA", match="only the Podman backend")
    login = ":".join(("alice", TOKEN))  # git-credential-store line: https://USER:TOKEN@HOST
    credentials = m.private_file("git-credentials", f"https://{login}@git.example.org\n")
    m.refused("--token-proxy", "--git-credentials", str(credentials), match="not --git-credentials")
    m.refused("--no-proxy", "--token-proxy", "--git-token-env", "https://github.com=GITEA",
              match="needs the connection proxy")
    m.refused("--offline", "--git-token-env", "https://github.com=GITEA", match="Git tokens need network access")
    m.refused("--git-token-env", "https://github.com=MISSING_VARIABLE", match="Host variable is not set")


@git
def loopback_token_needs_podman_pasta(m):
    m.monkeypatch.setenv("GITEA", TOKEN)
    if m.backend == "bwrap":
        m.refused("--git-token-env", "http://localhost:3080=GITEA", match="only the Podman backend")
        return
    plan = m.plan("--git-token-env", "http://localhost:3080=GITEA")
    assert plan["host_ports"] == [3080]  # implied --allow-host-port
    m.refused("--network", "lab", "--git-token-env", "http://localhost:3080=GITEA", match="only the Podman backend")


@git
def git_identity(m):
    gitconfig = Path(os.environ["HOME"]) / ".gitconfig"
    gitconfig.write_text("[user]\n\tname = Ada Matrix\n\temail = ada@example.org\n")
    run = m.run("--git-identity")
    pairs = {run.env[f"GIT_CONFIG_KEY_{i}"]: run.env[f"GIT_CONFIG_VALUE_{i}"]
             for i in range(int(run.env["GIT_CONFIG_COUNT"]))}
    assert pairs["user.name"] == "Ada Matrix" and pairs["user.email"] == "ada@example.org"
    assert m.plan("--git-identity")["git_identity"] is True
    gitconfig.write_text("")
    m.refused("--git-identity", match="host git has no usable user.name")


def kept(store):
    """The secret store's stand-in with the store's own signature: the start's check before it runs reads with
    get(NAME, ask=False) and knows a locked store by LOCKED_SAID (late_fixes; dead-end audit r4, Q1 and Q3)."""
    return types.SimpleNamespace(get=lambda name, ask=True: store.get(name), LOCKED_SAID="the secrets are locked")


@git
def secrets_from_the_keyring(m):
    store = {"gh": TOKEN, "api": "s3cr3t-value"}
    m.monkeypatch.setattr(s, "load_secret_store_module", lambda: kept(store))
    run = m.run("--git-token-secret", "https://github.com=gh", "--secret-env", "API_KEY=api")
    assert run.env["GH_TOKEN"] == TOKEN and run.env["API_KEY"] == "s3cr3t-value"
    assert "API_KEY" in run.config["secret_names"] and "s3cr3t-value" not in run.err
    assert m.plan("--git-token-secret", "https://github.com=gh")["git_credentials"][0]["secret"] == "gh"
    proxied = m.run("--git-token-secret", "https://github.com=gh", "--token-proxy")
    assert "GH_TOKEN" not in proxied.env and proxied.proxy["git_tokens"][0]["token"] == TOKEN
    m.refused("--git-token-secret", "https://github.com=missing", match="no secret missing")
    m.refused("--secret-env", "HOME", match="Sandbox-owned variable")


@git
def api_keys_stay_out_of_the_sandbox(m):
    """--api-key: the agent sees a placeholder, the proxy's own config holds the key, the host is opened."""
    store = {"DEVTO_API_KEY": "devto-s3cr3t-value", "medium": "medium-s3cr3t-value"}
    m.monkeypatch.setattr(s, "load_secret_store_module", lambda: kept(store))
    run = m.run("--api-key", "dev.to=DEVTO_API_KEY", "--api-key", "api.medium.com=MEDIUM_TOKEN=medium")
    assert run.env["DEVTO_API_KEY"] == "sandbox-ai-api-key-placeholder-DEVTO_API_KEY"
    assert run.env["MEDIUM_TOKEN"] == "sandbox-ai-api-key-placeholder-MEDIUM_TOKEN"
    assert "devto-s3cr3t-value" not in json.dumps(run.env) and "devto-s3cr3t-value" not in run.err
    assert [(e["host"], e["key"]) for e in run.proxy["api_keys"]] == [("dev.to", "devto-s3cr3t-value"),
                                                                      ("api.medium.com", "medium-s3cr3t-value")]
    plan = m.plan("--api-key", "dev.to=DEVTO_API_KEY")
    assert "dev.to" in plan["https_hosts"]
    assert plan["api_keys"] == [{"host": "dev.to", "variable": "DEVTO_API_KEY", "secret": "DEVTO_API_KEY"}]
    assert "devto-s3cr3t-value" not in json.dumps(plan)
    m.refused("--api-key", "dev.to=MISSING", match="no secret MISSING")
    m.refused("--api-key", "192.0.2.1=DEVTO_API_KEY", match="--api-key expects")
    m.refused("--api-key", "dev.to=DEVTO_API_KEY", "--no-inspect", "dev.to", match="drop --no-inspect dev.to")
    m.refused("--api-key", "dev.to=PATH", match="Sandbox-owned variable")


@git
def publish_with_logins_that_stay_out(m):
    """--publish pypi,npm,github: the hosts open, the tools' variables hold placeholders, the proxy holds the tokens,
    npm gets its configuration, and every publishing request is asked (the ruleset "publish")."""
    m.monkeypatch.setattr(s, "_publish_logins_module", None)
    module = s.load_publish_logins_module()
    module.save([{"kind": "pypi", "host": "upload.pypi.org", "secret": "PYPI_TOKEN"},
                 {"kind": "npm", "host": "registry.npmjs.org", "secret": "NPM_SECRET"},
                 {"kind": "github", "host": "api.github.com", "secret": "GH_PUB"}])
    store = {"PYPI_TOKEN": "pypi-s3cr3t-value", "NPM_SECRET": "npm_s3cr3t-value", "GH_PUB": "ghp_s3cr3t-value"}
    m.monkeypatch.setattr(s, "load_secret_store_module", lambda: kept(store))
    run = m.run("--publish", "pypi,npm", "--publish", "github")
    assert run.env["TWINE_PASSWORD"] == run.env["UV_PUBLISH_TOKEN"] == "sandbox-ai-publish-placeholder-pypi"
    assert run.env["GH_TOKEN"] == "sandbox-ai-publish-placeholder-github" and run.env["TWINE_USERNAME"] == "__token__"
    assert run.files["npmrc"] == "//registry.npmjs.org/:_authToken=${NPM_TOKEN}\n"
    assert run.env["NPM_CONFIG_GLOBALCONFIG"] == "/sandbox/session/npmrc"
    assert "s3cr3t" not in json.dumps(run.env) and "s3cr3t" not in run.err
    keys = {(e["host"], e["key"], bool(e.get("basic"))) for e in run.proxy["api_keys"]}
    assert keys == {("upload.pypi.org", "pypi-s3cr3t-value", True), ("registry.npmjs.org", "npm_s3cr3t-value", False),
                    ("api.github.com", "ghp_s3cr3t-value", False), ("uploads.github.com", "ghp_s3cr3t-value", False)}
    plan = m.plan("--publish", "pypi")
    assert "upload.pypi.org" in plan["https_hosts"] and "s3cr3t" not in json.dumps(plan)
    assert plan["publish"] == [{"kind": "pypi", "hosts": ["upload.pypi.org"], "secret": "PYPI_TOKEN",
                                "variables": sorted(module.KINDS["pypi"]["env"])}]
    publish = next(r for r in plan["rulesets"] if r["name"] == "publish")
    assert publish["http"] == ["publish-pypi-1"]
    plain = m.plan()
    assert plain["publish"] == [] and "upload.pypi.org" not in plain["https_hosts"]  # only when the start says so
    m.refused("--publish", "crates", match="--publish crates: no login")
    m.refused("--publish", "docker", match="no kind 'docker'")
    m.refused("--publish", "pypi", "--no-inspect", "upload.pypi.org", match="drop --no-inspect upload.pypi.org")
    store.pop("NPM_SECRET")
    m.refused("--publish", "npm", match="no secret NPM_SECRET")


@git
def model_and_effort_in_the_agents_own_words(m):
    """--model and --effort: the agent's own arguments (Claude --effort, Codex model_reasoning_effort), in the
    plan, refused where the agent has no such level."""
    run = m.run("--model", "opus" if m.agent == "claude" else "gpt-5-codex" if m.agent == "codex" else "ollama/qwen3")
    command = run.config["command"]
    assert command[command.index("--model") + 1] in ("opus", "gpt-5-codex", "ollama/qwen3")
    if m.agent == "opencode":
        m.refused("--effort", "high", match="sets its effort per model")
        return
    run = m.run("--effort", "high")
    command = run.config["command"]
    tail = command[command.index("high") - 1:][:2] if m.agent == "claude" else \
        command[command.index("model_reasoning_effort=high") - 1:][:2]
    assert tail == (["--effort", "high"] if m.agent == "claude" else ["-c", "model_reasoning_effort=high"])
    plan = m.plan("--model", "x1", "--effort", "medium")
    assert plan["model"] == "x1" and plan["effort"] == "medium"
    m.refused("--effort", "turbo", match=f"--effort for {m.agent} is one of")
