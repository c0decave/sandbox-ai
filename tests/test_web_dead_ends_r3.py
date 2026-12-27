"""No dead ends in the web interface, round 3 (0.2.87; audits r3-cli-web W1-W11, r3-remote R4, R11, R18, the low
leftovers of round 2): what a host's command refuses for lack of something is fixed from the refusal itself, in a
terminal of that host, and what was asked for runs again - on this machine and on every other host alike.

Every test goes through the service's own routes (Service.handle), its terminal commands (terminal_command) or the
page's script in a fake DOM."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, home, logged_in, run_driver  # noqa: F401 - the fixtures
import test_web as tw

w = tw.w
NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
APP = tw.ROOT / "sandbox" / "web" / "app.js"

LINGER = ("sandbox-ai schedule enable: systemctl --user daemon-reload: Failed to connect to bus: No such file or "
          "directory - no systemd session of your user runs here (a login over SSH without lingering, a container): "
          "the timer needs one\nWhat fixes it (copy these lines), then turn it on again:\n"
          "  sudo loginctl enable-linger dev\n  sudo apt install -y dbus-user-session\n"
          "no systemd session of your user runs here: not done for you - it needs root: on a terminal sandbox-ai "
          "asks first, then runs it (sudo asks for the password itself)\n")
PODMAN = ("sandbox-ai images: podman is not installed here\nWhat fixes it (copy these lines), then run it again:\n"
          "  sudo apt install -y podman\npodman is not installed on this host: not done for you - it needs root: on "
          "a terminal sandbox-ai asks first, then runs it (sudo asks for the password itself)\n")
OWN = ("sandbox-ai mcp: the server needs its image\nWhat fixes it (copy these lines), then run it again:\n"
       "  sandbox-ai build codex\n  sandbox-ai mcp add hub:demo\nOr run it again with --fix: sandbox-ai does it "
       "first, without asking.\n")


def says(logged_in, status, err, out=""):
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (status, out, err)


def remote(monkeypatch, name="ct1"):
    hosts = w.module("hosts")
    monkeypatch.setattr(hosts, "load", lambda path=None: {name: {"ssh": "admin@192.0.2.10", "port": 22}})
    return hosts


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(w, "SAID_FIXES", {})
    monkeypatch.setattr(w, "PASTED_STATES", {})
    monkeypatch.setattr(w, "FIXES_SEEN", {})


# --- W1, W2: a command that lacks a host package or a systemd session names its fix, run in a terminal there ------

def test_the_timer_refused_for_lack_of_a_session_carries_its_fix(logged_in):
    says(logged_in, 1, LINGER)
    got, said = logged_in("POST", "/api/hosts/local/schedules-timer", {"on": True, "confirm": True})
    assert got == 502 and said["code"] == "fix-there", said
    params = said["params"]
    assert params["host"] == "local" and params["steps"] == "0" and w.FIX_ID.fullmatch(params["fix"]), params
    assert "copy these lines" not in said["error"] and "sudo" not in said["error"], "no line to copy in the refusal"
    assert "no systemd session of your user runs here" in said["error"]
    host, argv = w.terminal_command({"host": "local", "kind": "fix-root", "id": params["fix"]})
    assert host == "local" and argv == ["sh", "-c", "sudo loginctl enable-linger dev && sudo apt install -y "
                                                    "dbus-user-session"], argv


def test_a_missing_host_tool_is_fixed_on_the_host_that_lacks_it(logged_in, monkeypatch):
    hosts = remote(monkeypatch)
    says(logged_in, 1, PODMAN.replace("  sudo", "  on ct1: sudo"))  # (as a `hosts run` of that host marks it)
    got, said = logged_in("GET", "/api/hosts/ct1/images")
    assert got == 502 and said["code"] == "fix-there" and said["params"]["host"] == "ct1", said
    host, argv = w.terminal_command({"host": "ct1", "kind": "fix-root", "id": said["params"]["fix"]})
    assert host == "ct1" and argv[0] == "ssh" and hosts.neutral_script(argv[-1]) == "sudo apt install -y podman", argv
    # this machine never runs what another host said
    with pytest.raises(w.Refused) as refused:
        w.terminal_command({"host": "local", "kind": "fix-root", "id": said["params"]["fix"]})
    assert refused.value.code == "doctor-again"


def test_commands_of_sandbox_ais_own_run_as_steps_of_that_hosts_sandbox_ai(logged_in, monkeypatch):
    remote(monkeypatch)
    says(logged_in, 1, OWN)
    got, said = logged_in("GET", "/api/hosts/ct1/mcp")
    assert said["code"] == "fix-there" and said["params"]["steps"] == "2", said
    ident = said["params"]["fix"]
    first = w.terminal_command({"host": "ct1", "kind": "plan-fix", "id": ident, "step": "0"})[1]
    second = w.terminal_command({"host": "ct1", "kind": "plan-fix", "id": ident, "step": "1"})[1]
    assert first[0] == "ssh" and "build" in first[-1] and "codex" in first[-1], first
    assert "hub:demo" in second[-1], second
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "ct1", "kind": "plan-fix", "id": ident, "step": "2"})
    with pytest.raises(w.Refused):  # (root's terminal takes root's commands only)
        w.terminal_command({"host": "ct1", "kind": "fix-root", "id": ident})


@pytest.mark.parametrize("lines", ["  rm -rf /tmp/x\n", "  sudo true\n  curl http://example.invalid/x\n",
                                   "  sandbox-ai build codex\n  sudo true\n", "  sudo 'unclosed\n"])
def test_only_roots_or_sandbox_ais_own_lines_are_a_fix(logged_in, lines):
    says(logged_in, 1, "sandbox-ai images: no\nWhat fixes it (copy these lines), then run it again:\n" + lines)
    got, said = logged_in("GET", "/api/hosts/local/images")
    assert said["code"] == "command-failed", said


def test_a_fix_said_is_never_what_the_browser_sends_and_ages(logged_in, monkeypatch):
    says(logged_in, 1, PODMAN)
    ident = logged_in("GET", "/api/hosts/local/images")[1]["params"]["fix"]
    for bad in ("said:0000000000000000", "", None, "tool:podman"):
        with pytest.raises(w.Refused) as refused:
            w.terminal_command({"host": "local", "kind": "fix-root", "id": bad})
        assert refused.value.code == "doctor-again"
    clock = w.time.monotonic()
    monkeypatch.setattr(w.time, "monotonic", lambda: clock + w.DOCTOR_SEEN_FOR + 5)
    with pytest.raises(w.Refused) as refused:
        w.terminal_command({"host": "local", "kind": "fix-root", "id": ident})
    assert refused.value.code == "doctor-again"


def test_a_plan_read_meanwhile_leaves_a_said_fix_and_the_other_way_round(logged_in):
    says(logged_in, 1, PODMAN)
    ident = logged_in("GET", "/api/hosts/local/images")[1]["params"]["fix"]
    w.FIXES_SEEN["local"] = (w.time.monotonic(), {"tool:uidmap": [["sudo", "apt", "install", "-y", "uidmap"]]}, set())
    assert w.terminal_command({"host": "local", "kind": "fix-root", "id": ident})[1][-1] == "sudo apt install -y podman"
    assert w.terminal_command({"host": "local", "kind": "fix-root", "id": "tool:uidmap"})[1][-1].endswith("uidmap")


THERE_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  context.__opened = [];
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push(params); if (onClose) onClose(); };', context);
  let fixed = 0, tries = 0;
  answer = (method, path, body) => {
    if (path === "/api/hosts/ct1/schedules-timer") {
      tries++;
      if (context.__opened.length < 1) return { __status: 502, __error: "sandbox-ai schedule on ct1: exit status 1: no systemd session of your user runs here", __code: "fix-there", __params: { host: "ct1", command: "sandbox-ai schedule", status: 1, fix: "said:0123456789abcdef", steps: 0, commands: "sudo loginctl enable-linger dev" } };
      return { output: "" };
    }
    if (path === "/api/hosts/ct1/mcp") {
      tries++;
      if (context.__opened.length < 3) return { __status: 502, __error: "the server needs its image", __code: "fix-there", __params: { host: "ct1", command: "sandbox-ai mcp", status: 1, fix: "said:aaaaaaaaaaaaaaaa", steps: 2, commands: "sandbox-ai build codex && sandbox-ai mcp add hub:demo" } };
      return [];
    }
    return { __status: 404 };
  };
  const api = vm.runInContext('api', context), failed = vm.runInContext('failed', context);
  context.__timer = async () => { try { await api("POST", "/api/hosts/ct1/schedules-timer", { on: true, confirm: true }); result.timer = true; } catch (e) { failed("Timer")(e); } };
  vm.runInContext('el("button", { onclick: () => __timer() }, "Timer")', context).fire("click"); await settle();
  const box = document.getElementById("toasts");
  result.first = box.textContent;
  const fix = box.all().find(n => n.tagName === "button" && n.textContent === "Fix it");
  result.title = fix.getAttribute("title");
  fix.fire("click"); await settle();
  result.opened = context.__opened.slice();
  result.tries = tries;
  // sandbox-ai's own commands: one terminal per step, then the same once more
  context.__mcp = async () => { try { await api("GET", "/api/hosts/ct1/mcp"); result.mcp = true; } catch (e) { main.append(vm.runInContext('errorNotice', context)(e)); } };
  vm.runInContext('el("button", { onclick: () => __mcp() }, "MCP")', context).fire("click"); await settle();
  main.all().find(n => n.tagName === "button" && n.textContent === "Fix it").fire("click"); await settle();
  result.steps = context.__opened.slice(1);
  result.none = vm.runInContext('fixOffer(new ApiError(502, "x", null, "fix-there", { host: "ct1" }), () => {})', context);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_fixes_it_in_a_terminal_of_that_host_and_does_it_again(tmp_path):
    result = run_driver(tmp_path, THERE_DRIVER, "fix-there")
    assert "needs something that is not there yet" in result["first"] and "copy" not in result["first"], result
    assert result["title"] == "sudo loginctl enable-linger dev", result
    assert result["opened"] == [{"host": "ct1", "kind": "fix-root", "id": "said:0123456789abcdef"}], result
    assert result["tries"] == 2 and result["timer"] is True, "the timer is turned on once the fix ran"
    assert result["steps"] == [{"host": "ct1", "kind": "plan-fix", "id": "said:aaaaaaaaaaaaaaaa", "step": "0"},
                               {"host": "ct1", "kind": "plan-fix", "id": "said:aaaaaaaaaaaaaaaa", "step": "1"}], result
    assert result["mcp"] is True and result["none"] is None, result


# --- W3: a VPN profile whose secret is not kept: its value field, then the profile again ---------------------------

@pytest.mark.parametrize("said, names", [
    ("sandbox-ai vpn: no secret NOPE_SECRET; keep the account number with: sandbox-ai secrets set NOPE_SECRET", "NOPE_SECRET"),
    ("sandbox-ai vpn: the secret AUTH (the OpenVPN login) is missing; keep it with: sandbox-ai secrets set AUTH", "AUTH")])
def test_a_secret_a_command_names_and_the_host_does_not_keep_is_asked_for(logged_in, said, names):
    says(logged_in, 1, said)
    got, out = logged_in("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "mullvad", "secret": "NOPE_SECRET"})
    assert got == 502 and out["code"] == "secrets-missing", out
    assert out["params"]["names"] == names and out["params"]["host"] == "ct1" and out["params"]["here"] == "", out


def test_a_hint_that_only_mentions_secrets_set_is_no_missing_secret(logged_in):
    says(logged_in, 1, "sandbox-ai vpn: bad profile; see also: sandbox-ai secrets set NAME")
    assert logged_in("GET", "/api/hosts/ct1/vpn")[1]["code"] == "command-failed"


# --- R18: a refusal with the Update button beside it sends nobody to another page ----------------------------------

def test_a_host_too_old_says_no_other_page():
    refused = w.too_old("ct1", "0.1.10", "the fix plan", (0, 2, 87))
    assert refused.code == "host-too-old" and refused.params["host"] == "ct1"
    assert str(refused) == "sandbox-ai 0.1.10 on ct1 does not know the fix plan (it came with 0.2.87)"
    assert "page Hosts" not in w.older_note("ct1", ["--again"]) and "--again" in w.older_note("ct1", ["--again"])


# --- W6: the doctor page runs every fix the doctor gives, on the host it is of -----------------------------------

GUARD = {"status": "warn", "check": "Package guard", "detail": "no copy of the known malicious packages yet",
         "hint": "build it now: sandbox-ai packages update", "group": "System",
         "fix": {"id": "host:Package guard", "kind": "host", "name": "Package guard", "verdict": "offered",
                 "commands": [["sandbox-ai", "packages", "update"]], "needed": False, "terminal": False}}
IDENTITY = {"status": "warn", "check": "Git identity", "detail": "no usable global user.name/user.email",
            "hint": "git config --global user.name ...; needed only for --git-identity", "group": "Project",
            "fix": {"id": "git-identity:Git identity", "kind": "git-identity", "name": "Git identity",
                    "verdict": "offered", "needed": False, "terminal": True,
                    "commands": [["git", "config", "--global", "user.name"], ["git", "config", "--global", "user.email"]]}}
CHECKOUT = {"status": "warn", "check": "sandbox-ai", "detail": "0.2.87, a checkout (/srv/src/sandbox-ai)",
            "hint": "install it (./install.sh --from .) and never use the checkout as a workspace", "group": "System",
            "fix": {"id": "install:checkout", "kind": "install", "name": "checkout", "verdict": "offered",
                    "needed": False, "terminal": True,
                    "commands": [["sh", "/srv/src/sandbox-ai/install.sh", "--from", "/srv/src/sandbox-ai"]]}}


def doctor_seen(logged_in, monkeypatch, host, checks):
    monkeypatch.setattr(w, "DOCTOR_SEEN", {})
    says(logged_in, 1, "", json.dumps(checks))
    assert logged_in("GET", f"/api/hosts/{host}/doctor")[0] == 200


def test_a_doctor_fix_of_sandbox_ais_own_runs_as_that_hosts_sandbox_ai(logged_in, monkeypatch):
    hosts = remote(monkeypatch)
    doctor_seen(logged_in, monkeypatch, "local", [GUARD])
    host, argv = w.terminal_command({"host": "local", "kind": "doctor-fix", "check": "Package guard"})
    assert host == "local" and argv[:2] == ["sh", "-c"], argv
    assert argv[2] == w.shlex.join(hosts.argv("local", ["packages", "update"])), argv
    doctor_seen(logged_in, monkeypatch, "ct1", [GUARD])
    host, argv = w.terminal_command({"host": "ct1", "kind": "doctor-fix", "check": "Package guard"})
    assert host == "ct1" and argv[0] == "ssh" and argv[-1] == hosts.remote_command(hosts.load()["ct1"], ["packages", "update"])


def test_the_git_identity_is_set_with_the_two_values_typed(logged_in, monkeypatch):
    hosts = remote(monkeypatch)
    doctor_seen(logged_in, monkeypatch, "ct1", [IDENTITY])
    query = {"host": "ct1", "kind": "doctor-fix", "check": "Git identity", "name": "Ada O'Example", "email": "ada@example.org"}
    host, argv = w.terminal_command(query)
    assert host == "ct1" and argv[0] == "ssh", argv
    assert hosts.neutral_script(argv[-1]) == ("git config --global user.name 'Ada O'\"'\"'Example' && "
                                              "git config --global user.email ada@example.org"), argv[-1]
    for bad in ({"name": ""}, {"email": ""}, {"name": "a\nb"}, {"email": "x" * 300}, {"name": "-x"}):
        with pytest.raises(w.Refused) as refused:
            w.terminal_command({**query, **bad})
        assert refused.value.status == 400, bad
    # only the doctor's own two commands take a value: never another program's
    evil = {**IDENTITY, "fix": {**IDENTITY["fix"], "commands": [["rm", "-rf"], ["git", "config", "--global", "user.email"]]}}
    doctor_seen(logged_in, monkeypatch, "ct1", [evil])
    with pytest.raises(w.Refused) as refused:
        w.terminal_command(query)
    assert refused.value.code == "doctor-no-fix"


def test_a_checkout_is_installed_from_itself_in_a_terminal_of_its_host(logged_in, monkeypatch):
    doctor_seen(logged_in, monkeypatch, "local", [CHECKOUT])
    host, argv = w.terminal_command({"host": "local", "kind": "doctor-fix", "check": "sandbox-ai"})
    assert argv == ["sh", "-c", "sh /srv/src/sandbox-ai/install.sh --from /srv/src/sandbox-ai"], argv
    for commands in ([["sh", "/srv/x/install.sh", "--from", "/srv/y"]], [["sh", "/srv/x/evil.sh", "--from", "/srv/x"]],
                     [["sh", "install.sh", "--from", "."]], [["bash", "/srv/x/install.sh", "--from", "/srv/x"]],
                     [["sh", "/srv/x/install.sh", "--from", "/srv/x", "--system"]]):
        doctor_seen(logged_in, monkeypatch, "local", [{**CHECKOUT, "fix": {**CHECKOUT["fix"], "commands": commands}}])
        with pytest.raises(w.Refused) as refused:
            w.terminal_command({"host": "local", "kind": "doctor-fix", "check": "sandbox-ai"})
        assert refused.value.code == "doctor-no-fix", commands


def test_the_doctor_gives_a_checkout_its_fix():
    doctor = w.module("doctor")
    status, title, detail, hint = doctor.check_installation()
    fix = doctor.fix_of(status, title, detail, hint)
    root = str(tw.ROOT)
    assert fix["kind"] == "install" and fix["commands"] == [["sh", f"{root}/install.sh", "--from", root]], fix
    assert fix["needed"] is False and fix["verdict"] == "offered", "asked about, never done by --fix alone"


DOCTOR_DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  context.__opened = [];
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push(params); if (onClose) onClose(); };', context);
  let again = 0;
  answer = () => ({ output: "" });
  const checks = vm.runInContext('doctorChecks', context)(JSON.parse(process.env.CHECKS));
  const item = (c) => vm.runInContext('doctorItem', context)(c, "ct1", () => { again++; });
  const names = (node) => node.all().filter(n => n.tagName === "button").map(n => n.textContent);
  const bare = (node) => node.all().filter(n => (n.className || "") === "command-block" && !(n.parent && (n.parent.className || "").split(" ").includes("explain"))).length;
  const guard = item(checks[0]);
  result.guard = [names(guard).includes("Fix it"), bare(guard)];
  guard.all().find(n => n.tagName === "button" && n.textContent === "Fix it").fire("click"); await settle();
  result.guardOpened = context.__opened[0]; result.again = again;
  const identity = item(checks[1]);
  result.identity = [names(identity), bare(identity)];
  const fields = identity.all().filter(n => n.tagName === "input");
  const set = identity.all().find(n => n.tagName === "button" && n.textContent === "Set it");
  set.fire("click"); await settle();
  result.empty = context.__opened.length;
  fields[0].value = "Ada Example"; fields[1].value = "ada@example.org";
  set.fire("click"); await settle();
  result.identityOpened = context.__opened[1]; result.againAfter = again;
  const checkout = item(checks[2]);
  result.checkout = [names(checkout).includes("Fix it"), bare(checkout)];
  checkout.all().find(n => n.tagName === "button" && n.textContent === "Fix it").fire("click"); await settle();
  result.checkoutOpened = context.__opened[2];
  // the page's own action for a hint stays the first choice (the password field, not a terminal)
  const unlock = item(Object.assign({}, checks[0], { check: "Secrets", hint: "sandbox-ai secrets unlock", command: "sandbox-ai secrets unlock", fix: Object.assign({}, checks[0].fix, { commands: [["sandbox-ai", "secrets", "unlock"]] }) }));
  result.unlock = names(unlock);
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_doctor_page_has_a_button_for_every_fix_the_doctor_gives(tmp_path, monkeypatch):
    monkeypatch.setenv("CHECKS", json.dumps([GUARD, IDENTITY, CHECKOUT]))
    result = run_driver(tmp_path, DOCTOR_DRIVER, "doctor-r3")
    assert result["guard"] == [True, 0] and result["guardOpened"] == {"host": "ct1", "kind": "doctor-fix", "check": "Package guard"}, result
    assert result["again"] == 1, "the doctor is read again once the terminal ended"
    assert "Set it" in result["identity"][0] and result["identity"][1] == 0 and result["empty"] == 1, result
    assert result["identityOpened"] == {"host": "ct1", "kind": "doctor-fix", "check": "Git identity", "name": "Ada Example",
                                        "email": "ada@example.org"} and result["againAfter"] == 2, result
    assert result["checkout"] == [True, 0] and result["checkoutOpened"]["check"] == "sandbox-ai", result
    assert "Unlock and go on" in result["unlock"] and "Fix it" not in result["unlock"], result


# --- R4: a toolchain a running sandbox cannot take while it runs (a macOS host): the restart, asked once ----------

RESTART = {"ok": False, "code": "restart", "restart": ["resume", "aud3", "--restart"], "resume": None, "fixes": [],
           "error": "aud3 runs on macOS: a toolchain cannot be mounted into it while it runs. --toolchain cc is kept "
                    "in the session's options: its next start has it - restart it now with: sandbox-ai resume aud3 "
                    "--restart"}
RESTART["refused"] = RESTART["error"]


def test_a_toolchain_only_a_restart_gives_answers_with_the_restart_words(logged_in):
    says(logged_in, 1, "sandbox-ai toolchain: " + RESTART["error"], json.dumps(RESTART) + "\n")
    sent = []
    inner = logged_in.svc.api.runner
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (sent.append(args), inner(host, args))[1]
    got, said = logged_in("POST", "/api/hosts/mac/toolchains/aud3", {"toolchain": "cc", "confirm": True})
    assert sent[-1] == ["toolchain", "attach", "aud3", "cc", "--json"], sent
    assert got == 200 and said["ok"] is False and said["code"] == "restart", said
    assert said["restart"] == ["resume", "aud3", "--restart"], said
    assert "sandbox-ai resume" not in said["error"] and "kept in the session's options" in said["error"], \
        "no command to type in what the page shows"


def test_a_toolchain_attach_on_an_older_host_runs_as_before(logged_in):
    sent = []

    def runner(host, args, timeout=120, input=None):
        sent.append(list(args))
        if "--json" in args:
            return 2, "", "usage: sandbox-ai toolchain attach\nsandbox-ai toolchain: error: unrecognized arguments: --json\n"
        return 0, "cc 14.2 mounted\n", ""
    logged_in.svc.api.runner = runner
    got, said = logged_in("POST", "/api/hosts/ct1/toolchains/web", {"toolchain": "cc", "offline": True, "confirm": True})
    assert got == 200 and said["output"] == "cc 14.2 mounted", said
    assert sent == [["toolchain", "attach", "web", "cc", "--offline", "--json"], ["toolchain", "attach", "web", "cc", "--offline"]]


def test_a_toolchain_that_is_mounted_answers_as_before_and_a_plain_failure_fails(logged_in):
    says(logged_in, 0, "", "cc 14.2 mounted at /opt/toolchains/cc\n")
    got, said = logged_in("POST", "/api/hosts/ct1/toolchains/web", {"toolchain": "cc", "confirm": True})
    assert got == 200 and said == {"output": "cc 14.2 mounted at /opt/toolchains/cc"}, said
    says(logged_in, 1, "sandbox-ai toolchain: boom", "")
    got, said = logged_in("POST", "/api/hosts/ct1/toolchains/web", {"toolchain": "cc", "confirm": True})
    assert got == 502 and said["code"] == "command-failed", said


def test_what_a_live_refusal_lacks_runs_as_steps_in_a_terminal_there(logged_in, monkeypatch):
    remote(monkeypatch)
    refusal = {"ok": False, "code": "fixes", "error": "rust@1.90 is not in the store", "restart": None, "resume": None,
               "fixes": [{"id": "toolchain:rust@1.90", "kind": "toolchain", "missing": "rust@1.90 is not in the store",
                          "title": "add it", "commands": [["sandbox-ai", "toolchain", "add", "rust@1.90"]],
                          "verdict": "offered", "needed": True}]}
    says(logged_in, 1, "", json.dumps(refusal))
    got, said = logged_in("POST", "/api/hosts/ct1/toolchains/web", {"toolchain": "rust@1.90", "confirm": True})
    assert got == 200 and said["code"] == "fixes" and said["steps"] == 1 and "commands" not in json.dumps(said), said
    argv = w.terminal_command({"host": "ct1", "kind": "plan-fix", "id": said["fix"], "step": "0"})[1]
    assert argv[0] == "ssh" and "rust@1.90" in argv[-1], argv
    paused = {"ok": False, "code": "paused", "error": "web is paused", "resume": "web", "restart": None, "fixes": []}
    says(logged_in, 1, "", json.dumps(paused))
    got, said = logged_in("POST", "/api/hosts/ct1/toolchains/web", {"toolchain": "cc", "confirm": True})
    assert said["code"] == "paused" and said["resume"] == "web", said


TOOLCHAIN_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => document.getElementById(id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "mac"; state.page = "logs"; state.hosts = [{ name: "mac", kind: "ssh", ssh: "u@mac.example", port: 22 }];', context);
  context.__opened = [];
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push(params); if (onClose) onClose(); };', context);
  let mode = "restart", attaches = 0, resumed = 0;
  answer = (method, path, sent) => {
    if (path === "/api/hosts/mac/toolchains") return [{ name: "cc", version: "14.2", commands: ["cc"], hosts: [], allow: [] }];
    if (path === "/api/hosts/mac/toolchains/aud3" && method === "GET") return [];
    if (path === "/api/hosts/mac/starts") return [{ name: "aud3", id: "aud3-1", kind: "session", state: "running", directory: "/d" }];
    if (path === "/api/hosts/mac/toolchains/aud3") {
      attaches++;
      if (mode === "restart") return { ok: false, code: "restart", restart: ["resume", "aud3", "--restart"], error: "aud3 runs on macOS: a toolchain cannot be mounted into it while it runs. --toolchain cc is kept in the session's options: its next start has it" };
      if (mode === "paused") { return resumed ? { output: "mounted" } : { ok: false, code: "paused", resume: "aud3", error: "aud3 is paused" }; }
      if (mode === "fixes") return context.__opened.length ? { output: "mounted" } : { ok: false, code: "fixes", fix: "said:bbbbbbbbbbbbbbbb", steps: 1, error: "cc is not in the store" };
    }
    if (path === "/api/hosts/mac/starts/aud3/fix-plan") return { fixes: [], questions: "all", mode: "medium" };
    if (path === "/api/hosts/mac/starts/aud3/resume") { if (!JSON.parse(sent).restart) resumed++; return { output: "started again" }; }
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  vm.runInContext('resourcesCard(__main, { name: "aud3", id: "aud3-1", host: "mac", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = byId("resources-card"), select = byId("tc-choice");
  const give = async () => { select.value = "cc"; select.fire("change"); button(card, "Add toolchain").fire("click"); button(card, "Yes, mount it").fire("click"); await settle(); };
  await give();
  const box = document.getElementById("toasts");
  result.said = box.textContent;
  const restart = box.all().find(n => n.tagName === "button" && n.textContent === "Restart with it");
  result.restart = Boolean(restart);
  restart.fire("click"); await settle();
  result.asked = box.textContent.includes("What runs in it now ends");
  box.all().find(n => n.tagName === "button" && n.textContent === "Yes, restart it").fire("click"); await settle();
  result.resume = posts().filter(p => p[0] === "/api/hosts/mac/starts/aud3/resume").map(p => p[1]);
  mode = "fixes"; await give();
  const fix = box.all().filter(n => n.tagName === "button" && n.textContent === "Fix it").pop();
  fix.fire("click"); await settle();
  result.opened = context.__opened; result.attaches = attaches;
  mode = "paused"; await give();
  const go = box.all().filter(n => n.tagName === "button" && n.textContent === "Resume and go on").pop();
  result.paused = Boolean(go);
  go.fire("click"); await settle();
  result.resumed = resumed; result.after = attaches;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_card_restarts_fixes_or_resumes_for_a_toolchain_then_gives_it(tmp_path):
    result = run_driver(tmp_path, TOOLCHAIN_DRIVER, "toolchain-restart")
    assert "kept in the session's options" in result["said"] and result["restart"] and result["asked"], result
    assert result["resume"][0] == {"restart": True, "restart_with": [], "confirm": True}, result
    assert result["opened"] == [{"host": "mac", "kind": "plan-fix", "id": "said:bbbbbbbbbbbbbbbb", "step": "0"}], result
    assert result["attaches"] == 3, "after the fix the toolchain is given by itself"
    assert result["paused"] and result["resumed"] == 1 and result["after"] == 5, result


# --- W7: a live SSH session is typed into and ended from its row ---------------------------------------------------

def recorded(logged_in):
    sent = []

    def runner(host, args, timeout=120, input=None):
        sent.append((host, list(args), input))
        return 0, "done\n", ""
    logged_in.svc.api.runner = runner
    return sent


def test_a_live_ssh_session_is_ended_after_a_yes_on_its_host(logged_in):
    sent = recorded(logged_in)
    got, said = logged_in("POST", "/api/hosts/ct1/ssh/sessions/web/s0001/end", {})
    assert got == 400 and said["confirm"] == "ssh-session-end" and not sent, said
    got, said = logged_in("POST", "/api/hosts/ct1/ssh/sessions/web/s0001/end", {"confirm": True})
    assert got == 200 and sent == [("ct1", ["ssh-keys", "kill", "web", "s0001"], None)], sent
    for run, session in (("-x", "s0001"), ("web", "--all"), ("web", "s1")):
        assert logged_in("POST", f"/api/hosts/ct1/ssh/sessions/{run}/{session}/end", {"confirm": True})[0] == 400


def test_what_is_typed_into_an_ssh_session_goes_over_standard_input(logged_in):
    sent = recorded(logged_in)
    got, said = logged_in("POST", "/api/hosts/ct1/ssh/sessions/web/s0001/type", {"text": "--help; ls -la", "enter": True})
    assert got == 200 and sent == [("ct1", ["ssh-keys", "inject", "--enter", "--stdin", "web", "s0001"], "--help; ls -la")], sent
    got, said = logged_in("POST", "/api/hosts/ct1/ssh/sessions/web/s0001/type", {"text": "q"})
    assert sent[-1] == ("ct1", ["ssh-keys", "inject", "--stdin", "web", "s0001"], "q")
    for bad in ({}, {"text": ""}, {"text": 5}, {"text": "x" * 5000}, {"text": "a\0b"}, {"text": "x", "enter": "yes"}):
        assert logged_in("POST", "/api/hosts/ct1/ssh/sessions/web/s0001/type", bad)[0] == 400, bad
    assert len(sent) == 2


def test_the_ssh_session_routes_need_a_login():
    svc = tw.service()
    for action in ("end", "type"):
        status, _, body = svc.handle("POST", f"/api/hosts/ct1/ssh/sessions/web/s0001/{action}", tw.HEADERS,
                                     b'{"confirm": true, "text": "x"}', "192.0.2.1")
        assert status in (401, 403), body


SSH_ROWS_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "ssh"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  let lists = 0;
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/ssh/sessions") { lists++; return [{ run: "web", id: "s0001", kind: "shell", user: "u", target: "t.example", live: true, recording: null }, { run: "web", id: "s0002", kind: "exec", user: "u", target: "t.example", live: false, command: "ls" }]; }
    if (path === "/api/policy") return { confirm: { "ssh-session-end": "x" }, order: { mode: [], telemetry: [] }, defaults: {} };
    return { output: "" };
  };
  vm.runInContext('state.policy = { confirm: { "ssh-session-end": "x" } }', context);
  await vm.runInContext('pages.ssh(__main)', context); await settle();
  const rows = main.all().filter(n => n.tagName === "tr");
  const buttons = (row) => row.all().filter(n => n.tagName === "button").map(n => n.textContent);
  const live = rows.find(r => r.textContent.includes("s0001")), ended = rows.find(r => r.textContent.includes("s0002"));
  result.live = buttons(live); result.ended = buttons(ended);
  result.hint = main.textContent.includes("ssh-keys inject") || main.textContent.includes("the app's Sessions page");
  button(live, "Type…").fire("click"); await settle();
  const field = main.all().find(n => n.tagName === "input" && n.id === "ssh-type-text");
  field.value = "uptime";
  button(main, "Send").fire("click"); await settle();
  result.cleared = field.value === "";
  button(live, "End…").fire("click"); await settle();
  result.asked = live.textContent.includes("End the SSH session s0001 of web on ct1?");
  button(live, "Yes, end it").fire("click"); await settle();
  result.posts = posts(); result.lists = lists;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_ssh_page_types_into_and_ends_a_live_session(tmp_path):
    result = run_driver(tmp_path, SSH_ROWS_DRIVER, "ssh-rows")
    # (Watch and Watch and type since weekly review R3-A, B13: the app's own two)
    assert result["live"] == ["Watch", "Watch and type", "Type…", "End…"] and result["ended"] == [], result
    assert result["hint"] is False, "no pointer to the app or a command"
    assert result["posts"] == [["/api/hosts/ct1/ssh/sessions/web/s0001/type", {"text": "uptime", "enter": True}],
                               ["/api/hosts/ct1/ssh/sessions/web/s0001/end", {"confirm": True}]], result
    assert result["cleared"] and result["asked"] and result["lists"] == 2, "the list is read again once it ended"


# --- W8: a run without a budget gets a limit set from its spend panel ----------------------------------------------

def test_a_spend_limit_is_set_for_everything_or_a_project(logged_in):
    sent = recorded(logged_in)
    got, said = logged_in("POST", "/api/hosts/ct1/spend-limit", {"period": "day", "usd": "12.5"})
    assert got == 200 and sent[-1][1] == ["spend", "limit", "set", "--all", "--day", "12.5"], sent
    got, said = logged_in("POST", "/api/hosts/ct1/spend-limit", {"period": "month", "usd": 100, "project": "/home/u/p"})
    assert sent[-1][1] == ["spend", "limit", "set", "--project=/home/u/p", "--month", "100"], sent
    for bad in ({"period": "year", "usd": 1}, {"period": "day", "usd": 0}, {"period": "day", "usd": "x"},
                {"period": "day", "usd": True}, {"period": "day", "usd": 1, "project": "../p"},
                {"period": "day", "usd": 1, "project": "-p"}):
        assert logged_in("POST", "/api/hosts/ct1/spend-limit", bad)[0] == 400, bad
    assert len(sent) == 2


SPEND_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  let refreshed = 0;
  answer = (method, path) => (path === "/api/hosts/ct1/spend/web-1" ? { requests: 3, usd: 0.5, budgets: [] } : { output: "" });
  const panel = vm.runInContext('spendPanel', context)("ct1", "web-1", "web", () => { refreshed++; });
  main.append(panel); await settle();
  result.text = panel.textContent;
  const usd = panel.all().find(n => n.tagName === "input" && n.id === "spend-limit-usd");
  const period = panel.all().find(n => n.tagName === "select" && n.id === "spend-limit-period");
  button(panel, "Set a limit").fire("click"); await settle();
  result.none = posts().length;
  usd.value = "20"; period.value = "month";
  button(panel, "Set a limit").fire("click"); await settle();
  result.posts = posts(); result.refreshed = refreshed;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_spend_panel_sets_a_limit_where_it_said_no_budget(tmp_path):
    result = run_driver(tmp_path, SPEND_DRIVER, "spend-limit")
    assert "sandbox-ai spend limit set" not in result["text"] and "--budget" not in result["text"], result
    assert result["none"] == 0 and result["posts"] == [["/api/hosts/ct1/spend-limit", {"period": "month", "usd": "20"}]], result
    assert result["refreshed"] == 1, result


# --- W5: "Give to a running sandbox…" restarts the chosen sandbox with it ------------------------------------------

def test_a_restart_takes_a_vpn_an_identity_and_a_publish_login():
    assert w.restart_with([["--vpn", "home"], ["--identity", "work"], ["--publish", "pypi"]]) == [
        "--vpn=home", "--identity=work", "--publish=pypi"]
    with pytest.raises(w.Refused):
        w.restart_with([["--identity", "-x"]])


def test_the_resume_route_restarts_with_an_identity(logged_in):
    sent = recorded(logged_in)
    got, said = logged_in("POST", "/api/hosts/ct1/starts/web/resume",
                          {"restart": True, "restart_with": [["--identity", "work"]], "confirm": True})
    assert got == 200, said
    assert [args for _, args, _ in sent if args[:1] == ["resume"]][-1] == ["resume", "--restart", "--identity=work", "web"], sent


GIVE_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  let starts = [{ name: "web", id: "web-1", kind: "session", state: "running", keep: true }, { name: "api", id: "api-1", kind: "session", state: "paused", keep: true },
    { name: "old", id: "old-1", kind: "session", state: "stopped", keep: true }, { name: "mcp-x", kind: "mcp", state: "running" }];
  answer = (method, path) => {
    if (path === "/api/hosts/ct1/starts") return starts;
    if (/\/fix-plan$/.test(path)) return { fixes: [], questions: "all", mode: "medium" };
    return { output: "started again" };
  };
  const cell = vm.runInContext('el("td", { class: "actions" })', context);
  const give = vm.runInContext('notWhileRunning', context)("vpn", "home", "ct1");
  cell.append(give); main.append(cell);
  result.disabled = give.disabled === true || give.getAttribute("disabled") !== undefined;
  give.fire("click"); await settle();
  const select = cell.all().find(n => n.tagName === "select");
  result.offered = select.children.map(o => o.value);
  result.text = cell.textContent;
  select.value = "api";
  button(cell, "Restart with it").fire("click"); await settle();
  result.posts = posts().filter(p => /resume$/.test(p[0]));
  result.back = cell.all().some(n => n.tagName === "button" && n.textContent === "Give to a running sandbox…");
  // nothing runs there: said in place, the button back
  starts = [];
  const other = vm.runInContext('el("td", { class: "actions" })', context);
  const lone = vm.runInContext('notWhileRunning', context)("identities", "work", "ct1");
  other.append(lone); main.append(other);
  lone.fire("click"); await settle();
  result.none = other.textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_give_to_a_running_sandbox_restarts_the_chosen_one_with_it(tmp_path):
    result = run_driver(tmp_path, GIVE_DRIVER, "give-running")
    assert result["disabled"] is False, "a button that only explains is a dead end"
    assert result["offered"] == ["web", "api"], "the kept sessions that run or are paused"
    assert "What runs in it now ends" in result["text"], result
    assert result["posts"] == [["/api/hosts/ct1/starts/api/resume",
                                {"restart": True, "restart_with": [["--vpn", "home"]], "confirm": True}]], result
    assert result["back"] and "No sandbox runs on ct1" in result["none"], result


# --- W9, W10: hints that named another page, a restart or a command are buttons ------------------------------------

SMALL_DRIVER = FAKE_DOM + r"""
const sent = () => calls.map(c => [c.method, c.path, JSON.parse(c.body || "{}")]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  context.__opened = [];
  vm.runInContext('openTerminal = (params, title, onClose) => { globalThis.__opened.push(params); if (onClose) onClose(); };', context);
  answer = () => ({ output: "" });
  const names = (node) => (node ? node.all().filter(n => n.tagName === "button").map(n => n.textContent) : null);
  let again = 0;
  const said = (text) => vm.runInContext('saidOffer', context)(text, "ct1", () => { again++; });
  result.locked = names(said("  FAIL  its key: the secrets are locked (sandbox-ai secrets unlock)"));
  result.key = names(said("  FAIL  no secret OPENAI_KEY; keep it with: sandbox-ai secrets set OPENAI_KEY"));
  const build = said("  FAIL  the image of codex is not built here: sandbox-ai build codex");
  build.all().find(n => n.tagName === "button").fire("click"); await settle();
  result.build = [names(build), context.__opened[0], again];
  result.plain = said("  FAIL  127.0.0.1 port 9: [Errno 111] Connection refused");
  // a secret that stays: removed from where it is said
  const stays = vm.runInContext('secretStays', context)("ct1", "GITEA_TOKEN");
  main.append(stays);
  result.staysText = stays.textContent;
  stays.all().find(n => n.tagName === "button" && n.textContent === "Remove it").fire("click"); await settle();
  result.removed = [sent().filter(x => x[0] === "DELETE"), stays.textContent];
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_what_a_check_says_and_a_secret_that_stays_have_their_buttons(tmp_path):
    result = run_driver(tmp_path, SMALL_DRIVER, "small-r3")
    assert result["locked"][-1] == "Unlock and go on" and result["key"][-1] == "Keep on ct1 and go on", result
    assert result["build"] == [["Build it"], {"kind": "build", "host": "ct1", "target": "codex"}, 1], result
    assert result["plain"] is None
    assert "page Secrets" not in result["staysText"], result
    assert result["removed"][0] == [["DELETE", "/api/hosts/ct1/secrets/GITEA_TOKEN", {"confirm": True}]], result
    assert "was removed again" in result["removed"][1], result


def test_a_gpu_is_given_by_a_restart(logged_in):
    assert w.restart_with([["--gpu", "nvidia"]]) == ["--gpu=nvidia"]


def test_no_text_of_the_page_sends_the_reader_elsewhere_for_what_a_button_does():
    script = APP.read_text()
    for gone in ("add one on the page LLM servers", "add one on the page VPN profiles", "(pause it first)",
                 "remove it on the page Secrets", "(sandbox-ai hosts update).", "set it on the part and start again",
                 "the app's Sessions page", "sandbox-ai spend limit set.\"", 'disabled: "", title: t(NOT_WHILE_RUNNING'):
        assert gone not in script, gone
    form = script[script.index("const valueField = (key, spec) =>"):script.index("const specHint = (spec)")]
    assert 't("Add one…")' in form and 'show(kind === "llm" ? "llm" : "vpn")' in form
    restore = script[script.index("const pausing = s.state === \"running\";"):]
    restore = restore[:restore.index("clear(detail);")]
    assert restore.index("/pause") < restore.index("/restore") < restore.index("resumeStart("), "paused, restored, resumed"
    assert "--gpu=${d.value}" in script and 'restart_with: [["--gpu", gpu[1]]]' in script


# --- W11: a login whose callback the browser of another machine cannot reach: the address it ended on, pasted ------

LOGIN_URL = ("https://auth.example.org/oauth/authorize?response_type=code&redirect_uri=http%3A%2F%2F127.0.0.1%3A1455%2F"
             "auth%2Fcallback&state=S")
LOGIN_QUESTION = {"id": "12-3-4", "kind": "browser", "url": LOGIN_URL,
                  "callback": {"url": "http://127.0.0.1:1455/auth/callback", "port": 1455, "path": "/auth/callback"}}


def test_a_browser_elsewhere_gets_the_paste_field_not_another_login(logged_in, monkeypatch):
    remote(monkeypatch)
    sent = []

    def runner(host, args, timeout=120, input=None):
        sent.append((host, list(args), input))
        if args[:2] == ["approvals", "list"]:
            return 0, json.dumps([LOGIN_QUESTION]), ""
        if args[:2] == ["approvals", "callback"]:
            return 0, json.dumps({"status": 200, "content_type": "text/html", "body": ""}) + "\n", ""
        return 0, "", ""
    logged_in.svc.api.runner = runner
    assert logged_in("GET", "/api/approvals")[0] == 200  # (the page's poll: what it listed last names the callback)
    got, said = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4", {"decision": "allow", "no_open": True})
    assert got == 200 and said["callback"] == {"paste": True, "url": "http://127.0.0.1:1455/auth/callback"}, said
    assert "device" not in said.get("output", "") and not [a for _, a, _ in sent if a[:2] == ["approvals", "relay"]]
    pasted = "http://localhost:1455/auth/callback?code=abc-DEF_123&state=S"
    got, said = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4/callback", {"url": pasted})
    assert got == 200 and said == {"ok": True, "status": 200}, said
    host, args, given = sent[-1]
    assert host == "ct1" and args == ["approvals", "callback", "12-3-4"], sent[-1]
    request = json.loads(given)
    assert request == {"method": "GET", "target": "/auth/callback?code=abc-DEF_123&state=S", "port": 1455,
                       "host": "localhost:1455", "headers": {}, "body": ""}, request
    count = len(sent)
    other = "http://localhost:1455/auth/callback?code=abc&state=ANOTHER"
    got, said = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4/callback", {"url": other})
    assert got == 400 and "state" in said["error"], "the address of another login is not handed over"
    for bad in ("https://localhost:1455/auth/callback?code=x", "http://example.org:1455/auth/callback?code=x",
                "http://localhost/auth/callback?code=x", "http://u:p@localhost:1455/cb?code=x", "", 5,
                "http://localhost:1455/auth/callback?code=x y", "http://localhost:1455/a\\b?code=x"):
        assert logged_in("POST", "/api/hosts/ct1/approvals/12-3-4/callback", {"url": bad})[0] == 400, bad
    assert len(sent) == count
    assert logged_in("POST", "/api/hosts/ct1/approvals/..%2Fx/callback", {"url": pasted})[0] in (400, 404)


def test_a_callback_the_sandbox_refuses_is_said(logged_in):
    says(logged_in, 1, "sandbox-ai approvals: question 12-3-4's callback was relayed already (one request per question)")
    got, said = logged_in("POST", "/api/hosts/ct1/approvals/12-3-4/callback",
                          {"url": "http://127.0.0.1:1455/auth/callback?code=x"})
    assert got == 502 and "relayed already" in said["error"], said


PASTE_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }];', context);
  answer = () => ({ ok: true, status: 200 });
  const box = vm.runInContext('callbackPaste', context)("ct1", "12-3-4", "http://127.0.0.1:1455/auth/callback");
  main.append(box);
  result.text = box.textContent;
  const field = box.all().find(n => n.tagName === "input");
  button(box, "Go on").fire("click"); await settle();
  result.none = posts().length;
  field.value = " http://localhost:1455/auth/callback?code=abc&state=S ";
  button(box, "Go on").fire("click"); await settle();
  result.posts = posts(); result.after = box.textContent;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_takes_the_address_the_browser_ended_on(tmp_path):
    result = run_driver(tmp_path, PASTE_DRIVER, "callback-paste")
    assert "http://127.0.0.1:1455/auth/callback" in result["text"] and "device" not in result["text"], result
    assert result["none"] == 0
    assert result["posts"] == [["/api/hosts/ct1/approvals/12-3-4/callback",
                                {"url": "http://localhost:1455/auth/callback?code=abc&state=S"}]], result
    assert "handed to the sandbox" in result["after"], result
    script = APP.read_text()
    assert "result.callback.paste" in script and "callbackPaste(" in script[script.index("async function approvalAct"):]


# --- W4: a VPN configuration or a bridges file of the computer the browser runs on: sent with the request ---------

WG = "[Interface]\nPrivateKey = AAAA\nAddress = 10.0.0.2/32\n[Peer]\nPublicKey = BBBB\nEndpoint = 192.0.2.7:51820\n"


def kept_files(logged_in):
    """A runner that records each call with the content of the file its --wireguard/--openvpn/--bridges or
    --send-file names (read while the command runs: afterwards it is gone)."""
    sent = []

    def runner(host, args, timeout=120, input=None):
        named = [a.partition("=")[2] for a in args if a.startswith(("--wireguard=", "--openvpn=", "--bridges=",
                                                                    "--send-file="))]
        path = tw.Path(named[0])
        sent.append((host, list(args), path.read_text(), oct(path.stat().st_mode & 0o777), path))
        return 0, f"the keys are kept in sandbox-ai secrets (VPN_HOME_KEY); you can delete {path} now\n", ""
    logged_in.svc.api.runner = runner
    return sent


def test_a_configuration_of_the_browsers_computer_is_added_on_this_machine(logged_in):
    sent = kept_files(logged_in)
    got, said = logged_in("POST", "/api/hosts/local/vpn", {"name": "home", "kind": "wireguard", "file_text": WG,
                                                           "file_name": "home.conf"})
    assert got == 200, said
    host, args, text, mode, path = sent[0]
    assert host == "local" and args[:3] == ["vpn", "add", "home"] and args[3] == f"--wireguard={path}", args
    assert text == WG and mode == "0o600" and path.name == "home.conf"
    assert not path.exists() and not path.parent.exists(), "the copy is removed when the command ended"
    assert str(path) not in said["output"] and "home.conf" in said["output"], said


def test_a_configuration_of_the_browsers_computer_is_sent_to_another_host(logged_in, monkeypatch):
    remote(monkeypatch)
    sent = kept_files(logged_in)
    got, said = logged_in("POST", "/api/hosts/ct1/vpn", {"name": "home", "kind": "openvpn", "file_text": "client\n",
                                                         "file_name": "../we ird.ovpn", "secret": "VPN_HOME"})
    assert got == 200, said
    host, args, text, mode, path = sent[0]
    assert host == "local", "sent from the web's machine over the host's SSH connection (hosts run --send-file)"
    assert args == ["hosts", "run", "ct1", f"--send-file={path}", "vpn", "add", "home", f"--openvpn={path}",
                    "--auth-secret=VPN_HOME"], args
    assert text == "client\n" and mode == "0o600" and path.name == "we_ird.ovpn" and not path.exists()


def test_the_bridges_of_the_browsers_computer_go_the_same_way(logged_in, monkeypatch):
    remote(monkeypatch)
    sent = kept_files(logged_in)
    got, said = logged_in("POST", "/api/hosts/ct1/vpn", {"name": "t", "kind": "tor",
                                                         "bridges_text": "obfs4 192.0.2.9:443 AB cert=x iat-mode=0\n"})
    assert got == 200, said
    host, args, text, mode, path = sent[0]
    assert args == ["hosts", "run", "ct1", f"--send-file={path}", "vpn", "add", "t", "--tor", f"--bridges={path}"]
    assert text.startswith("obfs4 ") and mode == "0o600"


def test_a_sent_file_is_checked_and_its_refusal_names_the_host(logged_in, monkeypatch):
    remote(monkeypatch)
    sent = kept_files(logged_in)
    for body in ({"name": "a", "kind": "wireguard", "file_text": WG, "file": "/etc/x.conf"},
                 {"name": "a", "kind": "wireguard", "file_text": ""}, {"name": "a", "kind": "wireguard", "file_text": 5},
                 {"name": "a", "kind": "mullvad", "secret": "M", "file_text": WG},
                 {"name": "a", "kind": "wireguard", "file_text": WG, "bridges_text": "x"},
                 {"name": "a", "kind": "tor", "bridges_text": "x", "bridge_secret": "TOR_B"},
                 {"name": "a", "kind": "wireguard", "file_text": "a\0b"}):
        assert logged_in("POST", "/api/hosts/ct1/vpn", body)[0] == 400, body
    assert not sent
    says(logged_in, 1, "sandbox-ai vpn: the secrets are locked (sandbox-ai secrets unlock)")
    got, said = logged_in("POST", "/api/hosts/ct1/vpn", {"name": "a", "kind": "wireguard", "file_text": WG})
    assert got == 502 and said.get("params", {}).get("host") == "ct1", said


VPN_FILE_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
const byId = (id) => main.all().find(n => n.id === id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh" }]; state.page = "vpn";', context);
  answer = (method) => (method === "GET" ? [] : { output: "ok" });
  await vm.runInContext("pages.vpn(__main)", context); await settle();
  const add = () => main.all().find(n => n.tagName === "button" && n.textContent === "Add profile").fire("click");
  byId("vpn-name").value = "home";
  result.shown = [byId("vpn-file-here").hidden, byId("vpn-bridges-here").hidden, byId("vpn-file-here").getAttribute("type")];
  byId("vpn-file").value = "/etc/typed.conf";
  byId("vpn-file-here").files = [{ name: "home.conf", text: async () => "[Interface]\n" }];
  add(); await settle();
  byId("vpn-name").value = "home"; byId("vpn-kind").value = "tor"; byId("vpn-kind").fire("change");  // (drawn anew)
  result.tor = [byId("vpn-file-here").hidden, byId("vpn-bridges-here").hidden];
  byId("vpn-bridges-here").files = [{ name: "b.txt", text: async () => "obfs4 x\n" }];
  add(); await settle();
  result.posts = posts();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_vpn_form_takes_a_file_of_this_computer(tmp_path):
    result = run_driver(tmp_path, VPN_FILE_DRIVER, "vpn-file")
    assert result["shown"] == [False, True, "file"] and result["tor"] == [True, False], result
    assert result["posts"] == [
        ["/api/hosts/ct1/vpn", {"name": "home", "kind": "wireguard", "file_text": "[Interface]\n",
                                "file_name": "home.conf"}],
        ["/api/hosts/ct1/vpn", {"name": "home", "kind": "tor", "bridges_text": "obfs4 x\n"}]], result


# --- R11: what the page had no action for at all: the version before, the rulesets checked -----------------------

def test_the_version_before_is_taken_in_a_terminal_of_that_host(logged_in, monkeypatch):
    hosts = remote(monkeypatch)
    for host in ("local", "ct1"):
        got, argv = w.terminal_command({"host": host, "kind": "update-rollback"})
        assert got == host and argv == hosts.argv(host, ["update", "--rollback"], tty=True), argv
        got, argv = w.terminal_command({"host": host, "kind": "update-rollback", "running": "1"})
        assert argv == hosts.argv(host, ["update", "--rollback", "--while-running"], tty=True), argv
    with pytest.raises(w.Refused):
        w.terminal_command({"host": "ct1", "kind": "update-rollback", "running": "yes"})


def test_the_rulesets_are_checked_on_the_host(logged_in):
    sent = []
    logged_in.svc.api.runner = lambda host, args, timeout=120, input=None: (
        sent.append((host, list(args))) or (1, json.dumps({"rulesets": [{"path": "/p/.sandbox-ai.json", "ok": False,
                                                                        "problems": ["rule 2: no such verb"]}],
                                                           "ok": False}), ""))
    got, said = logged_in("POST", "/api/hosts/ct1/rules-check", {"project": "/home/dev/src/p"})
    assert got == 200 and said["ok"] is False and said["rulesets"][0]["problems"], said
    assert sent[-1] == ("ct1", ["rules", "check", "--json", "--project=/home/dev/src/p"])
    assert logged_in("POST", "/api/hosts/ct1/rules-check", {})[0] == 200
    assert sent[-1] == ("ct1", ["rules", "check", "--json"])
    assert logged_in("POST", "/api/hosts/ct1/rules-check", {"project": "relative"})[0] == 400


R11_DRIVER = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh", ssh: "dev@192.0.2.10" }];', context);
  const opened = [];
  context.openTerminal = (params, title) => { opened.push(params); };
  vm.runInContext('openTerminal = globalThis.openTerminal;', context);
  answer = (method, path) => (path.endsWith("/rules-check") ? { ok: false, rulesets: [{ path: "/p/.sandbox-ai.json", ok: false, problems: ["rule 2: no such verb"] }] }
    : path.endsWith("/projects") ? [{ path: "/p/.sandbox-ai.json", state: "trusted" }] : method === "GET" ? [] : {});
  vm.runInContext('state.page = "projects";', context);
  await vm.runInContext("pages.projects(__main)", context); await settle();
  main.all().find(n => n.id === "project-path").value = "/p/.sandbox-ai.json";
  button(main, "Check rulesets").fire("click"); await settle();
  result.posts = posts(); result.text = main.textContent;
  const box = vm.runInContext('rollbackOffer', context)("ct1");
  main.append(box);
  box.all().find(n => n.tagName === "input").checked = true;
  button(box, "Yes, go back").fire("click"); await settle();
  result.opened = opened;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_checks_rulesets_and_goes_back_a_version(tmp_path):
    result = run_driver(tmp_path, R11_DRIVER, "r11")
    assert ["/api/hosts/ct1/rules-check", {"project": "/p"}] in result["posts"], result
    assert "rule 2: no such verb" in result["text"], result
    assert result["opened"] == [{"host": "ct1", "kind": "update-rollback", "running": "1"}], result
    script = APP.read_text()
    assert "rollbackOffer(h.name," in script, "the Hosts page's row offers it"
