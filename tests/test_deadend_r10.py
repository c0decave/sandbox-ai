"""Dead-end round R10 (0.2.90 gate): images, services, bridges, LLM servers, limits, devices, displays, storage - the
refusals and next steps of this area that ended in a line to type, now offered and done in place (a terminal asks
once; --fix answers for a script; the block of fixes.refusal for the app and the web UI)."""
import importlib.util
import json
import os
from pathlib import Path
import types

import pytest

import test_llm as TL

ROOT = Path(__file__).resolve().parents[1]
llm = TL.llm


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.delenv("SANDBOX_AI_FIX", raising=False)


# --- llm detect: a server found is added right there ---------------------------------------------------------------

def test_llm_detect_adds_the_server_it_found_after_the_yes(monkeypatch):
    """Was: "add one with: sandbox-ai llm add NAME --kind KIND --url URL" - a line to fill in and type. Now each server
    found that no endpoint names is asked about (--fix: yes) and added, its models remembered."""
    server, _ = TL.fake_server("ollama")
    try:
        port = server.server_address[1]
        monkeypatch.setattr(llm, "DETECT_PORTS", (("ollama", port),))
        monkeypatch.setenv("SANDBOX_AI_FIX", "1")
        status, text = TL.run("detect")
        assert status == 0, text
        assert "NAME" not in text and "KIND" not in text
        added = llm.endpoint("ollama")
        assert added["kind"] == "ollama" and added["url"] == f"http://127.0.0.1:{port}"
        assert added["models"] == ["qwen2.5-coder:7b", "llama3.2:3b"]
        # Found again: it is known by its URL, nothing is asked or added twice.
        status, text = TL.run("detect")
        assert status == 0 and "add it with" not in text and sorted(llm.load_store()["endpoints"]) == ["ollama"]
    finally:
        server.shutdown()


def test_llm_detect_without_a_terminal_names_the_whole_command(monkeypatch):
    server, _ = TL.fake_server("ollama")
    try:
        port = server.server_address[1]
        monkeypatch.setattr(llm, "DETECT_PORTS", (("ollama", port),))
        status, text = TL.run("detect")
        assert status == 0
        assert f"add it with: sandbox-ai llm add ollama --kind ollama --url http://127.0.0.1:{port}" in text
        assert llm.load_store()["endpoints"] == {}, "nothing is added unasked"
    finally:
        server.shutdown()


# --- llm models/check/...: the key's secret that is not kept --------------------------------------------------------

def test_llm_models_keeps_the_missing_key_and_goes_on(monkeypatch):
    """Was: "LLM endpoint lm: no secret K; keep one with: sandbox-ai secrets set K" and exit 1 - the line to type,
    then the command again. Now the secret is asked about on the terminal, kept, and the command runs once more."""
    server, seen = TL.fake_server("ollama", key=TL.KEY)
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        assert TL.run("add", "lm", "--kind", "ollama", "--url", url, "--api-key-secret", "LM_KEY")[0] == 0
        fixes = llm.fixes_module()
        offered = []

        def secret_offered(name, what="", **_):
            offered.append(name)
            TL.secret(name, TL.KEY)  # (what `sandbox-ai secrets set NAME` does after the human typed the value)
            return True
        fixes.secret_offered = secret_offered
        monkeypatch.setattr(llm, "fixes_module", lambda: fixes)
        status, text = TL.run("models", "lm")
        assert status == 0, text
        assert offered == ["LM_KEY"] and "qwen2.5-coder:7b" in text
        assert any(auth == f"Bearer {TL.KEY}" for _, _, auth, _ in seen)
    finally:
        server.shutdown()


def test_llm_models_declined_or_for_a_program_stays_refused(monkeypatch):
    server, _ = TL.fake_server("ollama", key=TL.KEY)
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        assert TL.run("add", "lm", "--kind", "ollama", "--url", url, "--api-key-secret", "LM_KEY")[0] == 0
        fixes = llm.fixes_module()
        asked = []
        fixes.secret_offered = lambda name, what="", **_: asked.append(name) or False
        monkeypatch.setattr(llm, "fixes_module", lambda: fixes)
        assert TL.run("models", "lm")[0] == 1 and asked == ["LM_KEY"]
        assert TL.run("models", "lm", "--json")[0] == 1 and asked == ["LM_KEY"], "a program is never asked"
    finally:
        server.shutdown()


# --- limits: the mode's cap, a cgroup that is not delegated, podman machine too small -------------------------------

import test_devices as TD  # noqa: E402 - its fake sandbox processes
d = TD.d


def limits_args(**given):
    return types.SimpleNamespace(**{key: given.get(key) for key in ("memory", "cpus", "pids", "swap")})


def test_limits_above_the_modes_cap_offer_the_laxer_mode_and_go_on(TD_world, monkeypatch, capsys):
    """Was: "--memory 16g: the mode limits it to 4g (security mode high)" and exit 1 - a `sandbox-ai mode ...` to work
    out and type, then the limits again. Now the laxer mode that takes them is offered (`mode` asks its own question),
    and the limits are set in it."""
    proc, record = TD_world
    record = {**record, "start": "web", "mode": {"name": "high"}}
    ran, set_with = [], []
    real = d.set_limits

    def set_limits(found, memory=None, cpus=None, pids=None, out=print, **kwargs):
        if found.get("mode", {}).get("name") == "high":
            return real(found, memory, cpus, pids, out=out, **kwargs)  # (refused by the cap, before anything changes)
        set_with.append((found["run"], memory, cpus, pids))
        return "systemd"
    monkeypatch.setattr(d, "set_limits", set_limits)
    after = {**record, "mode": {"name": "medium"}}
    monkeypatch.setitem(d._modules, "net", types.SimpleNamespace(running=lambda: {"mine": after},
                                                               choose=lambda runs, name, **_: runs["mine"]))
    status = d.limits_set(record, limits_args(memory="16g"), out=lambda line: None, read=lambda prompt: "y",
                          terminal=True, run_command=lambda command, terminal=False: ran.append(command) or (0, []))
    assert status == 0
    assert ran == [["sandbox-ai", "mode", "web", "medium"]]
    assert set_with == [("mine", "16g", None, None)]


def test_limits_above_the_cap_without_a_terminal_say_the_mode_command_as_the_block(TD_world, capsys):
    proc, record = TD_world
    record = {**record, "start": "web", "mode": {"name": "high"}}
    assert d.limits_set(record, limits_args(memory="16g"), out=lambda line: None, terminal=False) == 1
    said = capsys.readouterr().err
    assert "the mode limits it to 4g (security mode high)" in said
    assert "What fixes it (copy these lines), then run it again:\n  sandbox-ai mode web medium" in said
    # Never below the start's floor: none to offer then, the refusal alone.
    floored = {**record, "mode": {"name": "high", "floor": {"mode": "high", "by": "--mode-at-least"}}}
    with pytest.raises(ValueError, match="security mode high") as refused:
        d.limits_set(floored, limits_args(memory="16g"), out=lambda line: None, terminal=False)
    assert "sandbox-ai mode" not in str(refused.value)


def test_a_cgroup_not_delegated_is_written_as_root_after_the_yes(TD_world, tmp_path, monkeypatch, capsys):
    """Was: "could not change the limits in DIR: Permission denied (is the cgroup delegated to you? a systemd user
    session does that)" - nothing to do there. Now root writes them: one sudo line, asked on a terminal and run
    there (sudo asks for the password itself); the app and the web UI get it as the block they run."""
    proc, record = TD_world
    finder = lambda r: d.sandbox_processes(r, proc)  # noqa: E731
    cgroup = tmp_path / "cg" / TD.record_cgroup(proc, record).lstrip("/")
    cgroup.mkdir(parents=True)
    (cgroup / "memory.max").write_text("max")
    monkeypatch.setattr(d.shutil, "which", lambda name: None)  # (no systemctl: the cgroup files)

    class Denied(type(Path())):
        def write_text(self, *args, **kwargs):
            raise PermissionError(13, "Permission denied")
    real = d.set_limits

    def denied(found, memory=None, cpus=None, pids=None, out=print, **kwargs):
        return real(found, memory, cpus, pids, out=out, finder=finder, cgroup_root=Denied(tmp_path / "cg"), **kwargs)
    monkeypatch.setattr(d, "set_limits", denied)
    ran, lines = [], []
    status = d.limits_set(record, limits_args(memory="2g"), out=lines.append, read=lambda prompt: "y", terminal=True,
                          run_command=lambda command, terminal=False: ran.append(command) or (0, []))
    assert status == 0, capsys.readouterr().err
    assert ran and ran[0][:3] == ["sudo", "sh", "-c"]
    assert f"printf %s {2 << 30} > {cgroup / 'memory.max'}" in ran[0][3]
    assert lines[-1].startswith("limits of mine: --memory 2g")
    # Without a terminal: the block of the sudo line, for the app and the web UI.
    assert d.limits_set(record, limits_args(memory="2g"), out=lines.append, terminal=False) == 1
    said = capsys.readouterr().err
    assert "the cgroup is not delegated to your user" in said and "What fixes it (copy these lines)" in said
    assert "  sudo sh -c " in said and "is the cgroup delegated to you" not in said


def test_a_podman_machine_too_small_is_enlarged_after_the_yes_and_the_limits_set_again(TD_world, monkeypatch):
    """macOS: `limits --memory 32g` above podman machine's memory said "What fixes it (copy these lines), then start
    the sandbox again: podman machine stop ..." on a terminal too. Now asked there (No first: its stop ends every
    sandbox, named), done, the start resumed and its limits set again."""
    proc, record = TD_world
    record = {**record, "start": "web"}
    item = d.module("fixes").fix("engine", "machine-size", "this sandbox asks for 32 GiB of memory, more than podman "
                                 "machine m has (8 GiB, 4 CPUs)", "enlarge podman machine m to 36 GiB and 4 CPUs",
                                 [["podman", "machine", "stop", "m"], ["podman", "machine", "set", "--memory",
                                                                       "36864", "--cpus", "4", "m"],
                                  ["podman", "machine", "start", "m"]], needed=False,
                                 security="it stops podman machine: every sandbox on this Mac ends (running now: web)")
    calls = []

    def set_limits(found, memory=None, cpus=None, pids=None, out=print, room=None, **kwargs):
        calls.append(found["run"])
        if room is not None and len(calls) == 1:
            room.append(item)  # (the limit holds in the container, the VM is smaller: machine_set_limits)
        return "podman"
    monkeypatch.setattr(d, "set_limits", set_limits)
    monkeypatch.setitem(d._modules, "net", types.SimpleNamespace(
        appearing=lambda name, seconds, again=None: {**record, "run": "mine2"}, RESUME_SECONDS=1))
    ran = []
    answers = iter(["y", "y"])
    status = d.limits_set(record, limits_args(memory="32g"), out=lambda line: None, read=lambda prompt: next(answers),
                          terminal=True, run_command=lambda command, terminal=False: ran.append(command) or (0, []))
    assert status == 0
    assert ran[:3] == item["commands"] and ran[3] == ["sandbox-ai", "resume", "web"]
    assert calls == ["mine", "mine2"]  # the limits again on the run that started anew


def test_a_podman_machine_too_small_declined_keeps_the_block(TD_world, monkeypatch, capsys):
    proc, record = TD_world
    item = d.module("fixes").fix("engine", "machine-size", "this sandbox asks for 32 GiB of memory, more than podman "
                                 "machine m has", "enlarge it", [["podman", "machine", "stop", "m"]], needed=False,
                                 security="it stops podman machine")
    monkeypatch.setattr(d, "set_limits", lambda found, *a, room=None, **k: room.append(item) or "podman")
    ran = []
    assert d.limits_set(record, limits_args(memory="32g"), out=lambda line: None, read=lambda prompt: "",
                        terminal=True, run_command=lambda command, terminal=False: ran.append(command) or (0, [])) == 0
    assert ran == [], "No is the default: the stop ends every sandbox"
    assert "What fixes it (copy these lines), then start the sandbox again:\n  podman machine stop m" in \
        capsys.readouterr().err


@pytest.fixture
def TD_world(tmp_path):
    return TD_world_of(tmp_path)


def TD_world_of(tmp_path):
    proc, session = tmp_path / "proc", tmp_path / "session"
    session.mkdir()
    (session / "config.json").write_text('{"run": "mine"}')
    pod = "/user.slice/user-1000.slice/user@1000.service/user.slice/libpod_pod_abc.slice"
    TD.fake_process(proc, 100, 1, 10, f"{pod}/libpod-sup.scope", config='{"run": "mine"}')
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    return proc, {"run": "mine", "backend": "podman", "session_dir": str(session), "directory": str(run_dir)}


# --- demo-device: running on another port ----------------------------------------------------------------------------

def free_ports(count):
    import socket
    held = [socket.socket() for _ in range(count)]
    for one in held:
        one.bind(("127.0.0.1", 0))
    ports = [one.getsockname()[1] for one in held]
    for one in held:
        one.close()
    return ports


def test_demo_device_on_another_port_is_moved_after_the_yes(monkeypatch, capsys):
    """Was: "the demo device runs already on port A; stop it first" - a stop to type, then the start again. Now asked
    (--fix: yes), stopped and started on the port asked for; without anyone to ask the stop is the block to run
    (the app's and the web UI's button)."""
    dd = load("sandbox_ai_demo_device_r10", "sandbox/demo_device.py")
    first, second = free_ports(2)
    try:
        assert dd.main(["start", "--port", str(first)]) == 0
        said = capsys.readouterr().out
        assert said.strip() == f"demo device SB-42 on 127.0.0.1:{first} (PID {dd.running()['pid']})", \
            "quiet on success: how a sandbox reaches it is a debug note"
        assert dd.main(["start", "--port", str(second)]) == 1
        err = capsys.readouterr().err
        assert "stop it first" not in err
        assert "What fixes it (copy these lines), then run it again:\n  sandbox-ai demo-device stop" in err
        assert dd.running()["port"] == first
        monkeypatch.setenv("SANDBOX_AI_FIX", "1")
        assert dd.main(["start", "--port", str(second)]) == 0
        assert dd.running()["port"] == second
    finally:
        dd.main(["stop"])


# --- browser start on an orphaned start ------------------------------------------------------------------------------

from test_browser_runtime import bl, live  # noqa: E402,F401 - the running session's fixture


def test_a_browser_for_an_orphaned_start_is_its_restart(live):
    """Was: "stop it (sandbox-ai stop web) and resume it with the browser: sandbox-ai resume web --browser ..." - code
    not-running, two commands to type. resume ends the orphaned pod itself and starts it with the option: now code
    restart with those words (a terminal's question, the app's and the web UI's restart button)."""
    live.make(record={"orphaned": True, "orphaned_why": "its launcher was killed"})
    with pytest.raises(bl.Refused, match="its launcher was killed") as caught:
        live.start()
    assert caught.value.code == "restart"
    assert caught.value.restart[:2] == ["resume", "web"] and "--browser" in caught.value.restart
    assert "stop it" not in str(caught.value)
    assert not live.podman.created()


# --- gc --check: the plan's commands --------------------------------------------------------------------------------

starts = load("sandbox_starts_r10", "sandbox/starts.py")


def test_gc_check_does_what_is_chosen_right_there():
    """Was: "the command of each (run it to apply it ...)" and the lines - to copy one by one. Now a terminal is asked
    which (numbers, a: all, Enter: none) and each chosen one runs right here (it shows and asks itself)."""
    plan = [{"argv": ["gc", "--caches", "--home", "web"], "command": "sandbox-ai gc --caches --home web"},
            {"argv": ["gc", "--pack", "old"], "command": "sandbox-ai gc --pack old"},
            {"argv": ["gc", "--images", "old"], "command": "sandbox-ai gc --images old"}]
    ran = []

    def run(command, terminal=False):
        ran.append((command, terminal))
        return 0, []
    assert starts.check_offered({"plan": plan}, read=lambda prompt: "3 1", terminal=True, run_command=run) == 0
    assert ran == [(["sandbox-ai", "gc", "--images", "old"], True), (["sandbox-ai", "gc", "--caches", "--home", "web"],
                                                                     True)]
    ran.clear()
    assert starts.check_offered({"plan": plan}, read=lambda prompt: "a", terminal=True, run_command=run) == 0
    assert [command[2] for command, _ in ran] == ["--caches", "--pack", "--images"]
    ran.clear()
    assert starts.check_offered({"plan": plan}, read=lambda prompt: "", terminal=True, run_command=run) is None
    assert starts.check_offered({"plan": plan}, terminal=False, run_command=run) is None and ran == []
    failing = lambda command, terminal=False: (3, [])  # noqa: E731
    assert starts.check_offered({"plan": plan[:1]}, read=lambda prompt: "1", terminal=True, run_command=failing) == 3


def test_gc_check_says_no_note_on_rules_unless_debug(monkeypatch):
    """Quiet on success (user 2026-12-28): "no storage rules are set (...in your defaults)" was a line of every check."""
    result = {"total": 0, "threshold": 5 << 30, "seconds": 0.01, "starts": [], "plan": [], "grew": [],
              "rules": {"settings": {}, "actions": []}, "notice": ""}
    lines = []
    monkeypatch.delenv("SANDBOX_AI_DEBUG", raising=False)
    monkeypatch.delenv("SANDBOX_AI_NOTES", raising=False)
    starts.show_check(result, out=lines.append, colour=False)
    assert not any("storage rules" in line for line in lines)
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    lines.clear()
    starts.show_check(result, out=lines.append, colour=False)
    assert any("no storage rules are set" in line for line in lines)


# --- llm share of a server on this machine's loopback ---------------------------------------------------------------

def test_llm_share_of_a_loopback_server_moves_it_to_the_lan_address_after_the_yes(monkeypatch, capsys):
    """Was: "... add the server with its LAN address (sandbox-ai llm add here --replace --url http://ADDRESS:11434,
    the server listening there)" - an address to find, a line to fill in (and `llm detect` registers what it finds on
    127.0.0.1). Now, where the server answers at this machine's LAN address too, that is asked once (--fix: yes), the
    URL changed and the share goes on; the app and the web UI get the share with --fix as the block they run."""
    share = llm.share_module()
    monkeypatch.setattr(llm, "lan_address", lambda: "192.168.1.20")
    monkeypatch.setattr(share, "answers_at", lambda address, port, timeout=5: (address, port) == ("192.168.1.20",
                                                                                                  11434))
    assert TL.run("add", "here", "--kind", "ollama", "--url", "http://127.0.0.1:11434")[0] == 0
    status, _ = TL.run("share", "here", "--no-key")
    err = capsys.readouterr().err
    assert status == 1 and "ADDRESS" not in err
    assert "the server answers at this machine's LAN address too (http://192.168.1.20:11434)" in err
    assert "What fixes it (copy these lines), then see it shared:\n  sandbox-ai llm share here --fix --no-key" in err
    assert llm.endpoint("here")["url"] == "http://127.0.0.1:11434", "nothing changed unasked"
    monkeypatch.setenv("SANDBOX_AI_FIX", "1")
    status, text = TL.run("share", "here", "--no-key")
    assert "here: its URL is http://192.168.1.20:11434 now" in text
    assert llm.endpoint("here")["url"] == "http://192.168.1.20:11434"
    assert "is this machine's loopback" not in capsys.readouterr().err


def test_llm_share_of_a_loopback_server_that_listens_there_only_says_its_setting(monkeypatch, capsys):
    share = llm.share_module()
    monkeypatch.setattr(llm, "lan_address", lambda: "192.168.1.20")
    monkeypatch.setattr(share, "answers_at", lambda address, port, timeout=5: False)
    monkeypatch.setenv("SANDBOX_AI_FIX", "1")
    assert TL.run("add", "here", "--kind", "lmstudio", "--url", "http://127.0.0.1:1234")[0] == 0
    assert TL.run("share", "here")[0] == 1
    err = capsys.readouterr().err
    assert "does not answer at this machine's LAN address 192.168.1.20:1234" in err
    assert "LM Studio: Serve on Local Network" in err and "ADDRESS" not in err
    assert llm.endpoint("here")["url"] == "http://127.0.0.1:1234"


# --- images extend of a variant that is not there --------------------------------------------------------------------

def test_images_extend_of_a_new_name_asks_its_agent_creates_it_and_extends(tmp_path, monkeypatch, capsys):
    """Was: "no variant foo; create it with: sandbox-ai images new foo --from AGENT" - an agent to fill in, a line to
    type, then the extend again. Now a terminal is asked which agent's variant it is to be; it is created and the
    extend goes on."""
    im = load("images_r10", "sandbox/images.py")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(im, "user_bus", lambda uid=None: True)
    fixes = im.fixes_module()
    answers = []
    fixes.on_terminal = lambda: True
    fixes.answer = lambda question, read=None: answers.append(question) or "claude"
    monkeypatch.setattr(im, "fixes_module", lambda: fixes)
    monkeypatch.setattr(fixes, "next_offered", lambda *a, **k: None)  # (its build afterwards: not asked here)
    lines = []
    assert im.main(["extend", "foo", "--add-os", "curl"], out=lines.append) == 0
    assert "which agent" in answers[0] and "claude" in answers[0]
    assert ("foo", "claude") in im.variants()
    assert "changed: +apt curl" in lines
    # Declined (Enter): nothing is created, the refusal stands.
    fixes.answer = lambda question, read=None: ""
    assert im.main(["extend", "bar", "--add-os", "curl"], out=lines.append) == 1
    assert ("bar", "claude") not in im.variants()
    # Not for a command that only reads or removes: check, remove say the refusal.
    asked = []
    fixes.answer = lambda question, read=None: asked.append(question) or "claude"
    assert im.main(["remove", "baz"], out=lines.append) == 1 and asked == []


# --- images build-image of a Containerfile an agent could have written ------------------------------------------------

def test_build_image_of_an_agent_writable_file_asks_the_humans_yes_and_builds(monkeypatch, capsys):
    """Was: "... Review it (the Containerfile and every file it copies), then build with --trust-agent-written" - the
    command to type again with the option. Now a terminal asks the human's yes (No first; never --fix's) and builds."""
    sv = load("services_r10", "sandbox/services.py")
    calls = []

    def build(*args, trust_agent_written=False, **kwargs):
        calls.append(trust_agent_written)
        if not trust_agent_written:
            error = ValueError("the Containerfile is in a tree a sandbox can write: an agent could have changed it")
            error.agent_written = True
            raise error
        return "tools", {"image": "localhost/tools"}
    monkeypatch.setattr(sv, "build", build)
    fixes = sv.fixes_module()
    questions = []
    fixes.choice_asked = lambda question, read=None, terminal=None: questions.append(question) or True
    monkeypatch.setattr(sv, "fixes_module", lambda: fixes)
    assert sv.main(["build-image", "tools", "--file", "Containerfile"]) == 0
    assert calls == [False, True] and "reviewed" in questions[0]
    fixes.choice_asked = lambda question, read=None, terminal=None: False
    calls.clear()
    assert sv.main(["build-image", "tools", "--file", "Containerfile"]) == 1 and calls == [False]
    assert "can write" in capsys.readouterr().err
    with pytest.raises(ValueError, match="can write"):  # (a program: the refusal as it is, never asked)
        sv.main(["build-image", "tools", "--file", "Containerfile", "--json"])


# --- service get over a file that is there ---------------------------------------------------------------------------

import test_service_files_runtime as TSF  # noqa: E402
from test_service_files_runtime import svc  # noqa: E402,F401 - the running session with the pcap service's image


def test_service_get_over_a_file_there_is_replaced_after_the_yes(svc, tmp_path, monkeypatch):
    """Was: "PATH is there already: give another --to" - the command again with another option. Now a terminal is
    asked (No first) and the file replaced; without one, or declined, it stays and the refusal stands."""
    folder = TSF.T.Path(TSF.added(svc)["files"])
    (folder / "capture.pcap0").write_bytes(b"new capture")
    name = f"{folder.name}/capture.pcap0"
    target = tmp_path / "out"
    target.mkdir()
    (target / "capture.pcap0").write_bytes(b"old")
    fixes = TSF.sl.launcher().FIXES
    monkeypatch.setattr(fixes, "choice_asked", lambda question, read=None, terminal=None: False)
    with pytest.raises(ValueError, match="there already"):
        TSF.sl.get("web", name, str(target), out=lambda line: None)
    assert (target / "capture.pcap0").read_bytes() == b"old"
    asked = []
    monkeypatch.setattr(fixes, "choice_asked", lambda question, read=None, terminal=None: asked.append(question) or True)
    TSF.sl.get("web", name, str(target), out=lambda line: None)
    assert (target / "capture.pcap0").read_bytes() == b"new capture" and "replace it" in asked[0]


# --- bridge add of a session that is stopped ------------------------------------------------------------------------

def test_bridge_add_of_a_stopped_session_starts_it_again_after_the_yes(monkeypatch):
    """Was: "web does not run (stopped): a bridge joins running sessions" - a resume to type, then the add again. Now a
    terminal is asked (--fix: yes), the start resumed, and the bridge's side is the run it has then."""
    b = load("bridge_r10", "sandbox/bridge.py")
    state = {"state": "stopped"}
    record = {"run": "web-1", "name": "web", "kind": "agent", "mcp_live": True, "directory": "/tmp/r10-web",
              "agent": "claude", "pid": 1, "pid_start": 2}
    entry = lambda: {"name": "web", "kind": "session", "state": state["state"], "run": "web-1"}  # noqa: E731
    starts = types.SimpleNamespace(find_awake=lambda name, what: entry())
    resumed = []

    def resume_offered(name, kind, then, **_):
        resumed.append((name, kind, then))
        state["state"] = "running"
        return True
    net = b.module("net")
    monkeypatch.setitem(b._modules, "starts", starts)
    monkeypatch.setattr(b.module("fixes"), "resume_offered", resume_offered)
    monkeypatch.setattr(net, "running", lambda: {"web-1": record} if state["state"] == "running" else {})
    monkeypatch.setattr(net, "appearing", lambda name, seconds, again=None, sleep=None: record)
    monkeypatch.setattr(net, "run_paused", lambda found: False)
    side = b.find_side("web")
    assert resumed == [("web", "stopped", "add the bridge")]
    assert side["run"] == "web-1" and side["name"] == "web"
    # Declined (or nobody to ask): the refusal as it was.
    state["state"] = "stopped"
    monkeypatch.setattr(b.module("fixes"), "resume_offered", lambda *a, **k: False)
    with pytest.raises(ValueError, match="does not run \\(stopped\\)"):
        b.find_side("web")


# --- artex console of a start that runs without ARTEX ---------------------------------------------------------------

def test_artex_console_of_a_start_without_artex_offers_its_restart_with_it(tmp_path, monkeypatch):
    """Was: "no running start with ARTEX's console named web (start one with --artex)" - a start to make by hand. Now,
    where the start of that name runs without ARTEX, its restart with --artex is asked (No first: its conversation
    continues) and run here."""
    artex = load("artex_r10", "sandbox/artex.py")
    runs = tmp_path / "runs"
    (runs / "web-1").mkdir(parents=True)
    (runs / "web-1" / "run.json").write_text(json.dumps({"run": "web-1", "start": "web", "name": "web",
                                                         "kind": "agent", "pid": os.getpid()}))
    monkeypatch.setattr(artex, "run_alive", lambda record: True)
    offered = []
    monkeypatch.setattr(artex, "restart_offered", lambda name, more=(): offered.append((name, list(more))) or 0)
    assert artex.console_command(["console", "web"], out=lambda line: None, runs=runs) == 0
    assert offered == [("web", ["--artex"])]
    assert artex.console_command(["console", "web", "--json"], out=lambda line: None, runs=runs) == 1
    assert artex.console_command(["console", "other"], out=lambda line: None, runs=runs) == 1
    assert len(offered) == 1, "a program, or a name nothing runs under, is never asked"
