"""Dead-end round R28 (web, pass 3): what the web interface left without a way on.

- Delete of a session that runs, is paused or orphaned: its row had no Delete at all (Stop, then Delete once the list
  showed it stopped), and a row that showed it stopped while it ran again got "Stop session NAME before deleting it".
  Now Delete… asks once, stops it and deletes it ({"stop": true}, as the app's Delete does since R26), on every host;
  a delete refused because it runs is start-running, and its row asks that one question right there.
- The service reached at an address of this machine it did not know (a Mac's browser at the LAN address of the
  machine: 421 "start the service with --hostname NAME"): the address a connection reached is this machine's own.
- An ended terminal tab (the connection lost: a Mac that slept, a Wi-Fi change, the service restarted): Open again.
- A Mac's browser: Option-drag selects in a terminal whose program takes the mouse (tmux, Claude Code)."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, home, logged_in, run_driver  # noqa: F401 - the fixtures
import test_web as tw

w = tw.w
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
RUNS = (1, "", "agent-sandbox: Stop session web before deleting it\n")


def runner_of(calls, answers):
    """A runner that records each command and answers it from ANSWERS (lists of answers per first two words)."""
    def run(host, args, timeout=120, input=None):
        calls.append((host, list(args)))
        queue = answers.get(tuple(args[:1]), [])
        return queue.pop(0) if queue else (0, "", "")
    return run


# --- Delete of a session that runs --------------------------------------------------------------------------------

def test_a_delete_with_stop_stops_the_session_first_and_deletes_it(logged_in):
    calls = []
    logged_in.svc.api.runner = runner_of(calls, {("delete",): [RUNS, (0, "deleted web\n", "")]})
    status, said = logged_in("POST", "/api/hosts/ct1/starts/web/delete", {"confirm": True, "stop": True})
    assert status == 200, said
    assert [args for _, args in calls] == [["delete", "web", "--yes"], ["stop", "web"], ["delete", "web", "--yes"]]
    assert {host for host, _ in calls} == {"ct1"}, "on the session's own host"


def test_a_delete_with_stop_keeps_the_artex_choice(logged_in):
    calls = []
    logged_in.svc.api.runner = runner_of(calls, {("delete",): [RUNS, (0, "", "")]})
    status, said = logged_in("POST", "/api/hosts/local/starts/web/delete",
                             {"confirm": True, "stop": True, "artex_data": "delete"})
    assert status == 200, said
    assert calls[-1][1] == ["delete", "web", "--yes", "--artex-data", "delete"], calls


def test_a_delete_with_stop_of_one_that_does_not_run_deletes_it_only(logged_in):
    calls = []  # (an orphaned one: delete --yes ends its pod itself; a stopped one: nothing to stop)
    logged_in.svc.api.runner = runner_of(calls, {})
    status, said = logged_in("POST", "/api/hosts/ct1/starts/web/delete", {"confirm": True, "stop": True})
    assert status == 200, said
    assert [args for _, args in calls] == [["delete", "web", "--yes"]]


def test_a_delete_refused_because_it_runs_says_start_running(logged_in):
    calls = []
    logged_in.svc.api.runner = runner_of(calls, {("delete",): [RUNS]})
    status, said = logged_in("POST", "/api/hosts/ct1/starts/web/delete", {"confirm": True})
    assert status == 409 and said["code"] == "start-running", said
    assert said["params"]["name"] == "web" and said["params"]["host"] == "ct1", said
    assert "before deleting it" not in said["error"], "the page's own words, not the line to follow"
    assert [args for _, args in calls] == [["delete", "web", "--yes"]], "nothing stopped unasked"


def test_a_failed_stop_is_said_and_nothing_is_deleted(logged_in):
    calls = []
    logged_in.svc.api.runner = runner_of(calls, {("delete",): [RUNS], ("stop",): [(1, "", "error: podman failed\n")]})
    status, said = logged_in("POST", "/api/hosts/ct1/starts/web/delete", {"confirm": True, "stop": True})
    assert status >= 400 and "podman failed" in said["error"], said
    assert [args for _, args in calls] == [["delete", "web", "--yes"], ["stop", "web"]]


def test_stop_is_a_flag(logged_in):
    status, said = logged_in("POST", "/api/hosts/ct1/starts/web/delete", {"confirm": True, "stop": "yes"})
    assert status == 400, said


ROW = FAKE_DOM + r"""
const buttonIn = (node, text) => node.all().find(n => n.tagName === "button" && n.textContent === text);
const labels = (node) => node.all().filter(n => n.tagName === "button").map(n => n.attributes["aria-label"] || n.textContent);
const START = %s;
const REFUSE = %s;
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.page = "starts"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  let refused = 0;
  answer = (method, path, body) => {
    if (method === "POST" && path.endsWith("/delete") && REFUSE && !JSON.parse(body || "{}").stop && !refused++)
      return { __status: 409, __error: "web runs", __code: "start-running", __params: { host: "ct1", name: "web" } };
    return path.endsWith("/starts") ? [] : { output: "ok" };
  };
  const row = vm.runInContext(`startRow(${JSON.stringify(START)}, [], __main, [])`, context);
  main.append(row);
  result.labels = labels(row);
  const remove = row.all().find(n => n.tagName === "button" && (n.attributes["aria-label"] || "").startsWith("Delete web"));
  if (remove) {
    remove.fire("click"); await settle();
    result.asked = row.textContent;
    const yes = buttonIn(row, "Yes, delete it") || buttonIn(row, "Yes, stop and delete it");
    yes.fire("click"); await settle();
    const again = buttonIn(row, "Yes, stop and delete it");
    if (again) { result.askedAgain = true; again.fire("click"); await settle(); }
  }
  result.posts = calls.filter(c => c.method === "POST").map(c => [c.path, JSON.parse(c.body || "{}")]);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def row_driver(start, refuse=False):
    return ROW % (json.dumps({"host": "ct1", "name": "web", "agent": "claude", "kind": "session", "keep": True,
                              "attachable": True, "workspace": "/w", **start}), json.dumps(refuse))


@NODE
@pytest.mark.parametrize("state", ["running", "paused", "orphaned"])
def test_a_session_that_runs_has_delete_which_stops_it_after_one_question(tmp_path, state):
    result = run_driver(tmp_path, row_driver({"state": state}), f"delete-{state}")
    assert any(label.startswith("Delete web on ct1") for label in result["labels"]), result["labels"]
    assert "stop" in result["asked"].lower() and "ct1" in result["asked"], result["asked"]
    assert result["posts"] == [["/api/hosts/ct1/starts/web/delete", {"confirm": True, "stop": True}]], result["posts"]


@NODE
def test_a_running_session_with_artex_data_deletes_both_after_one_question(tmp_path):
    driver = row_driver({"state": "running", "artex": True}).replace(
        '(n.attributes["aria-label"] || "").startsWith("Delete web")', 'n.textContent === "Delete with ARTEX\'s data…"').replace(
        'buttonIn(row, "Yes, delete it")', 'buttonIn(row, "Yes, delete both")')
    result = run_driver(tmp_path, driver, "delete-artex")
    assert result["posts"] == [["/api/hosts/ct1/starts/web/delete",
                                {"confirm": True, "artex_data": "delete", "stop": True}]], result["posts"]


@NODE
def test_a_stopped_row_whose_session_runs_again_asks_to_stop_it_right_there(tmp_path):
    result = run_driver(tmp_path, row_driver({"state": "stopped"}, refuse=True), "delete-stale")
    assert result.get("askedAgain"), "the refusal's one question in the row"
    assert result["posts"] == [["/api/hosts/ct1/starts/web/delete", {"confirm": True}],
                               ["/api/hosts/ct1/starts/web/delete", {"confirm": True, "stop": True}]], result["posts"]


@NODE
def test_an_mcp_server_row_has_no_delete(tmp_path):
    result = run_driver(tmp_path, row_driver({"state": "running", "kind": "mcp", "keep": False}), "delete-mcp")
    assert not any(label.startswith("Delete web") for label in result["labels"]), result["labels"]


# --- the service reached at an address of this machine it was not told -----------------------------------------

@pytest.mark.parametrize("sockname, host", [(("192.0.2.7", 8443), "192.0.2.7:8443"),
                                            (("::ffff:192.0.2.7", 8443, 0, 0), "192.0.2.7:8443"),
                                            (("fd00::7", 8443, 0, 0), "[fd00::7]:8443"),
                                            (("fe80::7%en0", 8443, 0, 4), "[fe80::7]:8443")])
def test_the_address_a_connection_reached_is_a_name_of_the_service(sockname, host):
    svc = w.Service({"localhost:8443"})
    assert not svc.host_ok({"Host": host})
    svc.reached_at(sockname)
    assert svc.host_ok({"Host": host}), svc.names
    assert not svc.host_ok({"Host": "evil.example:8443"}), "a name stays refused: DNS rebinding comes with one"
    assert not svc.host_ok({"Host": "192.0.2.8:8443"}), "only the address reached"


def test_an_unspecified_address_is_never_a_name():
    svc = w.Service({"localhost:8443"})
    svc.reached_at(("0.0.0.0", 8443))
    svc.reached_at(("not an address", 8443))
    assert svc.names == {"localhost:8443"}


def test_the_mdns_name_of_this_machine_is_one_of_its_names(monkeypatch):
    monkeypatch.setattr(w.socket, "gethostname", lambda: "nas")
    monkeypatch.setattr(w.socket, "getfqdn", lambda: "nas")
    names, with_port = w.service_names("0.0.0.0", 8443, [])
    assert "nas.local:8443" in with_port, with_port
    assert "nas.local" not in w.service_names("127.0.0.1", 8443, [])[0], "listening on loopback: no LAN name"


def test_a_browser_at_an_address_of_this_machine_gets_the_page(home, monkeypatch):  # noqa: F811
    """End to end: the service listens on every address; a browser at 127.0.0.2 (an address of this machine the
    service did not name; a Mac's browser at the machine's LAN address alike) gets the page, not 421."""
    import socket
    import ssl
    import threading
    if not shutil.which("openssl"):
        pytest.skip("needs openssl")
    probe = socket.socket()
    try:
        probe.bind(("127.0.0.2", 0))
    except OSError:
        pytest.skip("no 127.0.0.2 here")
    finally:
        probe.close()
    tw.add_user()
    started, holder = threading.Event(), {}
    thread = threading.Thread(target=w.serve, kwargs={"listen": "0.0.0.0:0", "out": lambda line: None,
                                                      "ready": lambda srv: (holder.update(server=srv), started.set())},
                              daemon=True)
    thread.start()
    assert started.wait(30)
    port = holder["server"].server_address[1]
    context = ssl.create_default_context()
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE

    def get(name):
        with socket.create_connection(("127.0.0.2", port), timeout=30) as raw, \
                context.wrap_socket(raw, server_hostname="localhost") as sock:
            sock.sendall(f"GET / HTTP/1.1\r\nHost: {name}\r\nConnection: close\r\n\r\n".encode())
            data = b""
            while chunk := sock.recv(65536):
                data += chunk
        return int(data.split(b" ", 2)[1])
    try:
        assert get(f"127.0.0.2:{port}") == 200
        assert get(f"evil.example:{port}") == 421
    finally:
        holder["server"].shutdown()


# --- terminals: an ended tab opened again; a Mac's Option-drag selects ------------------------------------------

TERMINAL = FAKE_DOM + r"""
Object.assign(context, { __URLSearchParams: URLSearchParams, __TextEncoder: TextEncoder, __TextDecoder: TextDecoder });
vm.runInContext(`
  var __sockets = [], __options = [];
  URLSearchParams = __URLSearchParams; TextEncoder = __TextEncoder; TextDecoder = __TextDecoder;
  getComputedStyle = () => ({ getPropertyValue: () => "monospace" });
  window.addEventListener = () => {}; window.removeEventListener = () => {};
  window.Terminal = class { constructor(options) { __options.push(options); this.cols = 80; this.rows = 24; }
    loadAddon() {} open() {} write() {} onData() {} onResize() {} focus() {} dispose() {} };
  WebSocket = class { constructor(url) { this.url = url; this.readyState = 0; __sockets.push(this); } send() {} close() {} };
  state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1";
  state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];
`, context);
answer = (method, path) => path.endsWith("/starts") ? [] : {};
(async () => {
  const KIND = %s;
  vm.runInContext(`openTerminal({ kind: "${KIND}", name: "web", host: "ct1" }, "web")`, context);
  await settle();
  const first = vm.runInContext("__sockets[0]", context);
  first.onopen();
  first.onclose({ code: 1006, reason: "" });  // the connection lost (the Mac slept, the Wi-Fi changed)
  await settle();
  vm.runInContext('show("terminals")', context);
  await settle();
  const buttons = body.all().filter(n => n.tagName === "button").map(n => n.textContent);
  const again = body.all().find(n => n.tagName === "button" && n.textContent === "Open again");
  if (again) { again.fire("click"); await settle(); }
  const sockets = vm.runInContext("__sockets.map(s => s.url)", context);
  console.log(JSON.stringify({ buttons, sockets, options: vm.runInContext("__options[0]", context),
                               tabs: vm.runInContext("state.terminals.map(t => [t.title, t.closed])", context) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
@pytest.mark.parametrize("kind", ["attach", "shell"])
def test_an_ended_terminal_tab_is_opened_again_from_the_tab(tmp_path, kind):
    result = run_driver(tmp_path, TERMINAL % json.dumps(kind), f"terminal-again-{kind}")
    assert "Open again" in result["buttons"], result["buttons"]
    assert len(result["sockets"]) == 2 and f"kind={kind}" in result["sockets"][1], result["sockets"]
    assert "name=web" in result["sockets"][1] and "host=ct1" in result["sockets"][1]
    assert [closed for _, closed in result["tabs"]] == [False], "the ended tab gives way to the new one"


@NODE
def test_a_new_start_s_ended_terminal_is_not_started_again_by_itself(tmp_path):
    result = run_driver(tmp_path, TERMINAL % json.dumps("start"), "terminal-again-start")
    assert "Open again" not in result["buttons"], "that would make a second start"


@NODE
def test_option_drag_selects_on_a_mac_where_the_program_takes_the_mouse(tmp_path):
    result = run_driver(tmp_path, TERMINAL % json.dumps("attach"), "terminal-mac")
    assert result["options"].get("macOptionClickForcesSelection") is True, result["options"]
    assert not result["options"].get("macOptionIsMeta"), "Option types @, | and [ on a Mac's German keyboard"
