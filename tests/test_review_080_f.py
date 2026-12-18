"""Review 0.2.80 (f): what the day's changes left open."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_review_080_runtime as base  # noqa: E402 - the shared address of many sites (Shared) and the proxy before it

rt = base.rt


@base.needs_openssl
@pytest.mark.parametrize("host", ["other.test:", "other.test:099999", "other.test:0", "OTHER.test.:"])
def test_a_host_header_with_a_port_no_parser_of_ours_reads_is_still_a_claim(tmp_path, host):
    shared = base.Shared(tmp_path, {"https": [base.SHARED]})
    try:
        answer = shared.get("example.test", host=host)
        assert answer.startswith(b"HTTP/1.1 403"), answer
        assert shared.served == []
    finally:
        shared.close()


@base.needs_openssl
def test_a_connection_allowed_once_for_a_name_serves_that_name(tmp_path):
    shared = base.Shared(tmp_path, {"https": [base.SHARED], "once": [[base.SHARED, 443]]},
                         asker=lambda kind, details: {"decision": "allow", "scope": "once"})
    try:
        assert shared.get("other.test").endswith(b"site of other.test")
        answer = shared.get("other.test", host="third.test")
        assert answer.startswith(b"HTTP/1.1 403"), answer
        assert shared.served == ["other.test"]
    finally:
        shared.close()


# --- the exchange folder is the agent's to write while it is emptied or removed -------------------------------------------

def exchange():
    import importlib.util
    spec = importlib.util.spec_from_file_location("mcp_exchange_f", ROOT / "sandbox" / "mcp_exchange.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("how", ["empty", "remove"])
def test_a_folder_swapped_for_a_link_while_the_exchange_is_emptied_takes_nothing_outside(tmp_path, how):
    """The agent writes in the exchange folder while `mcp exchange --empty` (or the end of a run) removes it: a folder
    there that it swaps for a link to a folder of the host between the look at it and the listing was listed through
    the link, and what the link named was removed."""
    import subprocess
    x = exchange()
    outside, folder = tmp_path / "outside", tmp_path / "ex"
    (outside / "deep").mkdir(parents=True)
    (outside / "deep" / "keep").write_text("k")
    (outside / "keep").write_text("k")
    folder.mkdir()
    # (the agent, a process of its own: `sub` is a folder, then a link to OUTSIDE, then a folder again ...)
    racer = subprocess.Popen([sys.executable, "-c", """
import os, sys
folder, outside = sys.argv[1:]
sub, spare = os.path.join(folder, "sub"), os.path.join(folder, "spare")
while True:
    try:
        os.rename(sub, spare)
        os.symlink(outside, sub)
        os.unlink(sub)
        os.rename(spare, sub)
    except OSError:
        for name in (sub, spare):
            try:
                os.makedirs(os.path.join(name, "inner"), exist_ok=True)
            except OSError:
                pass
""", str(folder), str(outside)])
    try:
        import time
        deadline = time.monotonic() + 2.5
        while not (folder / "sub").exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        while time.monotonic() < deadline:
            try:
                x.empty_folder(folder) if how == "empty" else x.remove_tree(folder / "sub")
            except (OSError, ValueError):
                pass  # (a folder filled again while it is removed is no finding)
            assert (outside / "keep").exists() and (outside / "deep" / "keep").exists()
    finally:
        racer.kill()
        racer.wait(5)


def test_a_folder_nested_deeper_than_python_recurses_is_removed(tmp_path):
    import os
    x = exchange()
    folder = tmp_path / "ex"
    folder.mkdir()
    fd = os.open(folder, os.O_RDONLY)
    try:
        for _ in range(1500):  # (the agent's: mkdir -p a/a/a/...)
            os.mkdir("a", dir_fd=fd)
            below = os.open("a", os.O_RDONLY, dir_fd=fd)
            os.close(fd)
            fd = below
        os.close(os.open("file", os.O_WRONLY | os.O_CREAT, 0o600, dir_fd=fd))
    finally:
        os.close(fd)
    assert x.empty_folder(folder) == 1 and list(folder.iterdir()) == []


def test_a_folder_without_any_right_is_removed_and_a_link_is_never_a_folder(tmp_path):
    x = exchange()
    folder, outside = tmp_path / "ex", tmp_path / "outside"
    (folder / "closed" / "inner").mkdir(parents=True)
    (folder / "closed" / "inner" / "f").write_text("f")
    outside.mkdir()
    (outside / "keep").write_text("k")
    (folder / "closed" / "link").symlink_to(outside)
    (folder / "closed" / "inner").chmod(0)
    (folder / "closed").chmod(0)
    assert x.empty_folder(folder) == 1 and list(folder.iterdir()) == [] and (outside / "keep").exists()
    (tmp_path / "link").symlink_to(outside)
    with pytest.raises(ValueError):
        x.empty_folder(tmp_path / "link")
    x.remove_tree(tmp_path / "link")
    assert not (tmp_path / "link").is_symlink() and (outside / "keep").exists()


# --- a session folder's last component is the agent's to replace: never resolved through a link -----------------------

def test_a_session_folder_that_became_a_link_is_not_what_the_server_is_given(tmp_path, monkeypatch):
    """The exchange folder lies in the folder the agent has as /mcp: between its making and the server's start (a server
    attached to a running start) the agent can put a link to a folder of the host in its place. The start resolved the
    path through it - the record the bridge compares each connection with (mount_records) and the container's volume
    were the link's target, for as long as the server ran."""
    import test_mcp_exchange as base_exchange
    m = base_exchange.m
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    base_exchange.write_config({"r2": base_exchange.definition()})
    a = base_exchange.start(tmp_path, run="codex-abc")
    mounts = m.start_folders(a, "r2", m.definitions()["r2"])
    m.make_workspace_folders("r2", a, mounts, say=lambda text, loud: None)
    definition = m.start_definition("r2", a)[1]
    folder = Path(mounts["/work"]["host"])
    assert folder.is_dir() and definition["mounts"][0]["host"] == str(folder)
    records = m.mount_records(definition)
    assert [(r["path"], r["ino"]) for r in records] == [(str(folder.parent.resolve() / folder.name), folder.stat().st_ino)]
    assert f"--volume={records[0]['path']}:/work:rw,bind" in m.image_command(m.server_network("r2", definition))
    outside = tmp_path / "outside"
    outside.mkdir()
    folder.rmdir()
    folder.symlink_to(outside)
    with pytest.raises(ValueError, match="link"):
        m.mount_records(definition)
    with pytest.raises(ValueError, match="link"):
        m.image_command(m.server_network("r2", definition))
    # a folder of yours may be a link of yours, as before
    (tmp_path / "mine").symlink_to(outside)
    own = {**definition, "mounts": [{"target": "/work", "host": str(tmp_path / "mine"), "mode": "ro"}]}
    assert m.mount_records(own)[0]["path"] == str(outside.resolve())


@base.needs_openssl
def test_a_host_with_a_port_that_is_none_is_asked_about_on_an_address_the_human_opened(tmp_path):
    asked = []

    def asker(kind, details):
        asked.append((kind, details.get("name")))
        return {"decision": "deny", "scope": "once", "reason": "no"}
    shared = base.Shared(tmp_path, {"tcp": [[base.SHARED, 443]]}, asker=asker)
    try:
        answer = shared.get("example.test", host="third.test:")
        assert answer.startswith(b"HTTP/1.1 403") and asked == [("name", "third.test")] and shared.served == []
    finally:
        shared.close()


# --- --hide: a moved hidden file stays hidden at every later start, not only the next -------------------------------------

def test_a_hidden_file_the_agent_moved_is_hidden_at_every_later_start(tmp_path):
    """The memory kept the path the file was found at after the move as its path - which the glob does not match, so
    the start after the next took the entry for a --hide the human dropped and the file was readable."""
    import importlib.util
    import os
    spec = importlib.util.spec_from_file_location("hide_f", ROOT / "sandbox" / "hide.py")
    hide = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hide)
    workspace, root, globs = tmp_path / "ws", tmp_path / "memory", ["config/*.json"]
    (workspace / "config").mkdir(parents=True)
    (workspace / "config" / "a.json").write_text("secret")

    def start(globs=globs):
        plan = hide.plan([(workspace, "/work")], globs, root)
        hide.remember(root, [workspace], plan["hidden"])
        return [item["path"] for item in plan["hidden"]]
    assert start() == ["config/a.json"]
    os.rename(workspace / "config", workspace / "cfg2")                      # the agent, during the run
    assert start() == ["cfg2/a.json"]
    assert start() == ["cfg2/a.json"] and start() == ["cfg2/a.json"]        # and at every start after
    os.rename(workspace / "cfg2", workspace / "node_modules")               # moved again
    assert start() == ["node_modules/a.json"] and start() == ["node_modules/a.json"]
    assert start(["other/*.json"]) == []                                    # the human dropped that --hide: forgotten
    assert start() == []
    os.rename(workspace / "node_modules", workspace / "config")
    assert start() == ["config/a.json"]


# --- the SSH proxy's question relay writes into the container's folder: never through a link there ---------------------

def ssh_proxy():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ssh_proxy_f", ROOT / "sandbox" / "ssh_proxy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_answer_of_a_question_is_never_written_through_a_link_the_container_left(tmp_path):
    """The container writes in its folder of questions; the launcher wrote the answer's temporary file there under a
    name the container knows, with open(..., "w"): a link of that name to a file of the host, and the host's file was
    overwritten with the answer."""
    import json
    import os
    P = ssh_proxy()
    own, shared, victim = tmp_path / "own", tmp_path / "shared", tmp_path / "victim"
    own.mkdir()
    shared.mkdir()
    victim.write_text("the host's file")
    relay = P.QuestionRelay(own, shared)
    (own / "100-7-1.json").write_text(json.dumps({"id": "100-7-1", "kind": "ssh-pin-host", "host": "h.example.org"}))
    for name in (".100-7-1.answer.relay", "100-7-1.answer"):
        os.symlink(victim, own / name)
    relay.step()
    [carried] = shared.glob("*.json")
    (shared / f"{carried.stem}.answer").write_text(json.dumps({"decision": "allow"}))
    relay.step()
    assert victim.read_text() == "the host's file"
    assert not (own / "100-7-1.answer").is_symlink()
    assert json.loads((own / "100-7-1.answer").read_text()) == {"decision": "allow"}


def test_the_relay_keeps_no_more_ids_than_a_proxy_ever_asks(tmp_path):
    import json
    P = ssh_proxy()
    own, shared = tmp_path / "own", tmp_path / "shared"
    own.mkdir()
    shared.mkdir()
    relay = P.QuestionRelay(own, shared)
    for round_ in range(P.QUESTIONS_SEEN // 100 + 3):
        for number in range(100):
            (own / f"{round_}-1-{number}.json").write_text(json.dumps({"kind": "other"}))
        relay.step()
        for path in own.glob("*.json"):
            path.unlink()
    assert len(relay.seen) <= P.QUESTIONS_SEEN


def test_a_host_of_thousands_of_digits_is_read_without_an_error():
    """int() refuses a decimal text of more than 4300 digits (ValueError): a question whose URL has such a host - an
    address the run may reach with a request target of digits right after it - ended what describes the question."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("approvals_f", ROOT / "sandbox" / "approvals.py")
    approvals = importlib.util.module_from_spec(spec)
    sys.modules["approvals_f"] = approvals
    spec.loader.exec_module(approvals)
    digits = "9" * 5000
    assert approvals.ipv4_of(digits) is None and approvals.ipv4_of("192.0.2." + digits) is None
    assert approvals.url_host(f"http://192.0.2.1{digits}/x") == "192.0.2.1" + digits
    assert approvals.phone_words({"kind": "http", "method": "GET", "url": f"https://192.0.2.1{digits}"})[1].startswith("GET 192.0.2.1999")
    assert approvals.ipv4_of("0" * 5000 + "1") == "0.0.0.1" and approvals.ipv4_of("0x" + "0" * 5000 + "7f000001") == "127.0.0.1"
    assert approvals.ipv4_of("2130706433") == "127.0.0.1" and approvals.ipv4_of("4294967296") is None


def test_the_plan_names_no_empty_place_for_a_group_without_one():
    import importlib.util
    spec = importlib.util.spec_from_file_location("install_plan_f", ROOT / "sandbox" / "install_plan.py")
    plan = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plan)
    rows = [{"id": "data:lists", "kind": "data", "where": "state", "download": None, "disk": None},
            {"id": "image:x", "kind": "images", "where": "podman", "download": 5, "disk": 7, "estimate": True}]
    text = plan.lines(plan.report(rows, [("data:lists", ["x"]), ("image:x", ["y"])], [], {}))
    assert not any("()" in line for line in text), text
    assert any(line.rstrip().endswith("(Podman's image store)") for line in text)


# --- watch_terminal: a secret the terminal wrapped is masked as one that fits a line ---------------------------------------

def test_a_secret_the_terminal_wrapped_is_masked_for_the_observer(tmp_path):
    import importlib.util
    import shutil
    import subprocess
    import time
    if not shutil.which("tmux"):
        pytest.skip("needs tmux")
    modules = {}
    for name in ("bridge", "activity"):
        spec = importlib.util.spec_from_file_location(f"{name}_f", ROOT / "sandbox" / f"{name}.py")
        modules[name] = importlib.util.module_from_spec(spec)
        sys.modules[f"{name}_f"] = modules[name]
        spec.loader.exec_module(modules[name])
    bridge, activity = modules["bridge"], modules["activity"]
    secret = "s3cr3t-" + "0123456789abcdefghij" * 5      # 107 characters: three lines of a window 40 wide
    run = tmp_path / "run"
    run.mkdir()
    assert activity.keep_observer_secrets(run, [secret])
    socket_name = f"rev80f-{tmp_path.name[-20:]}"
    tmux = ["tmux", "-L", socket_name, "-f", "/dev/null"]
    subprocess.run([*tmux, "new-session", "-d", "-s", "sandbox", "-n", "agent", "-x", "40", "-y", "12",
                    f"printf '%s\\n' 'token: {secret}'; sleep 60"], check=True, timeout=20)
    try:
        argv = bridge.capture_argv(0)
        assert argv[0] == "tmux"
        output = b""
        for _ in range(50):
            output = subprocess.run([*tmux, *argv[1:]], capture_output=True, timeout=20).stdout
            if b"token:" in output:
                break
            time.sleep(0.1)
        text = bridge.terminal_text(output)
        shown = activity.observer_redactor(run)(text, limit=len(text) + 1)
        assert "token:" in shown and "0123456789" not in shown and "[redacted]" in shown, shown
    finally:
        subprocess.run([*tmux, "kill-server"], capture_output=True, timeout=20)


def test_a_file_is_moved_aside_in_the_home_only_never_through_a_link_the_agent_left(tmp_path):
    """A kept HOME is the agent's: with .local a link to a folder of the host, the look at .local/share went through it
    and a file called share (or state) there was renamed."""
    import test_mcp_exchange as base_exchange
    s = base_exchange.s
    home, outside = tmp_path / "home", tmp_path / "outside"
    home.mkdir()
    outside.mkdir()
    (outside / "share").write_text("the host's file")
    (outside / "state").write_text("the host's file")
    (home / ".local").symlink_to(outside)
    (home / ".cache").write_text("a file where a folder is needed")
    lines = s.move_aside_files(home)
    assert sorted(path.name for path in outside.iterdir()) == ["share", "state"]
    assert len(lines) == 1 and (home / ".cache.moved-1").read_text() == "a file where a folder is needed"
    # (a file in the HOME's own folder is still moved aside)
    (home / ".local").unlink()
    (home / ".local").mkdir()
    (home / ".local" / "share").write_text("x")
    assert len(s.move_aside_files(home)) == 1 and (home / ".local" / "share.moved-1").exists()


# --- a client that speaks late names a server as one that speaks at once ------------------------------------------------

def late_request(shared, name, wait, host=None):
    """As Shared.get, but the client says nothing for WAIT seconds after it connected (longer than the proxy waits
    for a client's first bytes before it takes the server to speak first)."""
    import socket
    import ssl
    import time
    context = ssl.create_default_context(cafile=str(shared.ca))
    with socket.create_connection(("127.0.0.1", shared.proxy.port)) as raw:
        time.sleep(wait)
        with context.wrap_socket(raw, server_hostname=name) as tls:
            tls.sendall(f"GET / HTTP/1.1\r\nHost: {host or name}\r\nConnection: close\r\n\r\n".encode())
            data = b""
            while True:
                chunk = tls.recv(65536)
                if not chunk:
                    return data
                data += chunk


@base.needs_openssl
def test_a_client_that_names_its_server_late_meets_the_same_rule(tmp_path):
    """The name was judged from the first bytes the proxy waited a second for; a client that said nothing for that
    second and sent its ClientHello then was never asked for its name: any site of the address was reached."""
    import ssl
    shared = base.Shared(tmp_path, {"https": [base.SHARED]})
    try:
        wait = rt.PEEK_TIMEOUT + 0.5
        assert late_request(shared, "example.test", wait).endswith(b"site of example.test")  # a host of the run, late
        with pytest.raises((ssl.SSLError, OSError)):
            late_request(shared, "other.test", wait)
        assert shared.served == ["example.test"]
        denied = shared.denied()
        assert denied and "other.test is none of them" in denied[-1]["reason"]
        answer = late_request(shared, "example.test", wait, host="other.test")
        assert answer.startswith(b"HTTP/1.1 403") and shared.served == ["example.test"]
    finally:
        shared.close()


@base.needs_openssl
def test_a_late_name_on_an_address_the_human_opened_is_asked_about(tmp_path):
    asked = []

    def asker(kind, details):
        asked.append((kind, details.get("name")))
        return {"decision": "deny", "scope": "once", "reason": "no"}
    shared = base.Shared(tmp_path, {"tcp": [[base.SHARED, 443]]}, asker=asker)
    try:
        # (refused, and said to the client: user 2026-12-18 - never a bare close a tester takes for the target's answer)
        answer = late_request(shared, "third.test", rt.PEEK_TIMEOUT + 0.5)
        assert answer.startswith(b"HTTP/1.1 403") and b"sandbox-ai: refused: " in answer and b"third.test" in answer
        assert asked == [("name", "third.test")] and shared.served == []
    finally:
        shared.close()
