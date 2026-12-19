"""CI 15 and 16 of 0.2.84, the ARTEX flow's live step "nmap -sT from ARTEX": the target's closed port was "filtered", not
"closed", and the proxy had no record of a dial of it when the step looked. Not the SYN gate's timing (CI 16 had the
20 ms look) and not the firewall (test_allow_own_address.py): the proxy's own dial of the closed port never got an
answer its kernel takes. The runner's pasta (Ubuntu 24.04: passt 0.0~git20240220) answers a connection the host refuses
with a TCP RST WITHOUT the ACK flag; a socket in SYN_SENT drops such a reset (RFC 9293 3.10.7.3; Linux
tcp_rcv_synsent_state_process: "no ACK in the segment ... drop"), so the dial waited PROBE_TIMEOUT (5 s) and ended
"filtered" - never reported, the client's SYN stayed dropped, and the record came after the step had read the log.
pasta fixed it in 2025_01_21 (passt db2c91ae, "tcp: Set ACK flag on *all* RST segments, even for client in SYN-SENT
state"); every pasta before it makes each closed port of the host's own address - and every closed port pasta's host
side is refused - look filtered, with or without the proxy.

So a sandbox on pasta's network gets the fixed pasta's reset: the table "agent_sandbox_rst" (runtime.pasta_rst_text)
sets ACK on a bare RST that comes in from pasta's link, before conntrack sees it - its acknowledgement number is
already the SYN's (the fix's own words). Loaded apart from the firewall and best effort (runtime.pasta_rst_start): an
nft that refuses it costs the run nothing but a warning."""
import inspect
import io
import subprocess
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402
import test_feature_matrix as F  # noqa: E402

s = F.s
rt = s.RUNTIME


def arriving(flags, iif="eth0", proto="tcp"):
    """A segment from the network to the sandbox (pasta's answer to the proxy's SYN to 198.51.100.7:46173)."""
    return nft_sim.Packet(dst="10.231.0.100", proto=proto, dport=40000, sport=46173, iif=iif, tcp_flags=set(flags))


def test_pastas_bare_reset_gets_its_ack_before_conntrack_and_nothing_else_is_touched():
    for form in rt.PASTA_RST_FORMS:
        table = nft_sim.Ruleset(rt.pasta_rst_text(form))
        assert table.hooks == {"prerouting": ("filter", "prerouting", -300)}  # (conntrack is at -200)
        bare = arriving({"rst"})
        assert table.verdict(bare, hook="prerouting") == "accept" and bare.tcp_flags == {"rst", "ack"}, form
        for flags, iif, proto in [({"rst", "ack"}, "eth0", "tcp"), ({"syn", "ack"}, "eth0", "tcp"),
                                  ({"ack"}, "eth0", "tcp"), ({"fin", "rst"}, "eth0", "tcp"),
                                  ({"rst"}, "lo", "tcp"),  # (the sandbox's own: the kernel's, with its ACK)
                                  (set(), "eth0", "udp")]:
            packet = arriving(flags, iif, proto)
            assert table.verdict(packet, hook="prerouting") == "accept" and packet.tcp_flags == flags, (form, flags)
        # (its own table: the sandbox's firewall, its chains and their changes during the run are not touched)
        assert f"table inet {rt.PASTA_RST_TABLE} {{" in rt.pasta_rst_text(form) and "agent_sandbox {" not in \
            rt.pasta_rst_text(form)


def fake_nft(refuse=()):
    calls = []

    def run(argv, input=None, **kwargs):
        calls.append((argv, input))
        refused = any(f"set {form}\n" in input for form in refuse)
        return types.SimpleNamespace(returncode=1 if refused else 0, stdout="",
                                     stderr="Error: syntax error, unexpected '|'\n" if refused else "")
    return run, calls


def test_a_form_nft_refuses_tries_the_next_and_none_taken_is_said():
    run, calls = fake_nft()
    assert rt.load_pasta_rst(run) is None and len(calls) == 1 and calls[0][0] == ["nft", "-f", "-"]
    run, calls = fake_nft(refuse=rt.PASTA_RST_FORMS[:1])
    assert rt.load_pasta_rst(run) is None and [text for _, text in calls] == [rt.pasta_rst_text(form)
                                                                             for form in rt.PASTA_RST_FORMS]
    run, calls = fake_nft(refuse=rt.PASTA_RST_FORMS)
    assert "syntax error" in rt.load_pasta_rst(run) and len(calls) == len(rt.PASTA_RST_FORMS)


def test_the_supervisor_loads_it_where_the_start_asks_and_a_refusal_is_a_warning():
    run, calls = fake_nft()
    rt.pasta_rst_start({}, run=run)
    assert calls == []
    rt.pasta_rst_start({"pasta_rst": True}, run=run)
    assert len(calls) == 1
    run, calls = fake_nft(refuse=rt.PASTA_RST_FORMS)
    said = io.StringIO()
    rt.pasta_rst_start({"pasta_rst": True}, run=run, err=said)
    text = said.getvalue()
    assert text.startswith("agent-sandbox: warning:") and "closed port" in text and "filtered" in text, text
    # (after the firewall, before anything of the run connects: the proxy starts later)
    source = inspect.getsource(rt.inner_bootstrap)
    assert source.index("load_firewall(FIREWALL_FILE") < source.index("pasta_rst_start(cfg)") < \
        source.index("start_proxy(")


def test_e2e_a_start_on_pastas_network_asks_for_it_and_other_networks_do_not(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    seen = m.run()
    assert s.pod_network(seen.a).startswith("pasta:") and seen.config.get("pasta_rst") is True
    seen = m.run("--network", "lab")
    assert "pasta_rst" not in seen.config


def test_e2e_the_artex_flows_start_has_it(tmp_path, monkeypatch, capsys):
    """The start of the live step: -ps artex-pentest, mode=all, its target this computer's own address (a network of
    its own, still pasta's)."""
    m = F.make_matrix("codex", "podman", tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(F.s, "host_addresses", lambda *args, **kwargs: ["198.51.100.7"])
    own = F.s.load_artex_module()
    monkeypatch.setattr(own, "image_state", lambda a, l=None, run=None: ("b" * 64, own.build_hash()))
    monkeypatch.setattr(F.s, "load_artex_module", lambda: own)
    seen = m.run("--ask", "off", "-ps", "artex-pentest", "--preset-value", "target=198.51.100.7",
                 "--preset-value", "port=37089", "--preset-value", "port2=42759", "--preset-value", "mode=all")
    assert seen.a.subnet and seen.config.get("pasta_rst") is True


def test_bwrap_and_a_vpn_run_have_none(tmp_path, monkeypatch, capsys):
    m = F.make_matrix("codex", "bwrap", tmp_path, monkeypatch, capsys)
    assert "pasta_rst" not in m.run().config
    podman = types.SimpleNamespace(backend="podman", vpn=None)
    monkeypatch.setattr(s, "pod_network", lambda a: "pasta:--no-map-gw")
    assert s.pasta_rst(podman) is True
    assert s.pasta_rst(types.SimpleNamespace(backend="podman", vpn="lab")) is False  # (the tunnel's resets: its own)
    monkeypatch.setattr(s, "pod_network", lambda a: "none")
    assert s.pasta_rst(podman) is False
