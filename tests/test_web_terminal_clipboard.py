"""The web page's terminal and a program's copy (OSC 52), as the desktop app's tab has it (the user, 2026-12-28: the
Copy to the clipboard bar did not come): the page asks in one row over the terminal - Copy to the clipboard first
(Return copies), Always for this tab, Ignore - and its terminals' attach and shell pass a clipboard text on (here and
on a host: the filter of the sandbox's output, runtime.TerminalFilter, held every copy back)."""
import shutil
import threading
import time

import pytest

from test_web import FAKE_DOM, ROOT, home, logged_in, run_driver, w  # noqa: F401
from test_web_bug_hunt_secrets import ScriptedSocket

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


@pytest.fixture
def a_host(logged_in):
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    return logged_in


def known(monkeypatch, version):
    hosts = w.module("hosts")
    key = hosts.version_key(version) if version else None
    monkeypatch.setattr(hosts, "known_version", lambda name, path=None: (version, key) if version else (None, None))


@pytest.mark.parametrize("query", [{"kind": "attach", "name": "web"}, {"kind": "shell", "name": "web"}])
def test_a_terminal_of_a_host_passes_a_copy_on(a_host, monkeypatch, query):
    monkeypatch.delenv("SANDBOX_AI_TERMINAL_FILTER", raising=False)
    monkeypatch.setattr(w, "newer_needed", lambda host, args: None)
    known(monkeypatch, "0.2.80")
    host, argv = w.terminal_command({"host": "ct1", **query})
    assert host == "ct1" and argv[0] == "ssh" and "export SANDBOX_AI_TERMINAL_FILTER=clipboard; " in argv[-1], argv
    monkeypatch.setenv("SANDBOX_AI_TERMINAL_FILTER", "strict")  # (a choice of the service's environment stays)
    assert "export SANDBOX_AI_TERMINAL_FILTER=strict; " in w.terminal_command({"host": "ct1", **query})[1][-1]
    monkeypatch.setenv("SANDBOX_AI_TERMINAL_FILTER", "x; rm -rf /")  # (none of the filter's: strict, never a word)
    assert "export SANDBOX_AI_TERMINAL_FILTER=strict; " in w.terminal_command({"host": "ct1", **query})[1][-1]


@pytest.mark.parametrize("version", [None, "0.2.79", "0.1.190"])
def test_a_host_that_may_not_know_the_clipboard_filter_is_not_sent_it(a_host, monkeypatch, version):
    """A sandbox-ai before 0.2.80 reads an unknown filter value as "strict", which also holds back the terminal's
    answers to a program's queries (a crossterm agent hangs): "clipboard" goes only to a host known to take it - none
    of a version not known (0.2.90 review M3)."""
    monkeypatch.delenv("SANDBOX_AI_TERMINAL_FILTER", raising=False)
    monkeypatch.setattr(w, "newer_needed", lambda host, args: None)
    known(monkeypatch, version)
    for query in ({"kind": "attach", "name": "web"}, {"kind": "shell", "name": "web"}):
        assert "SANDBOX_AI_TERMINAL_FILTER" not in w.terminal_command({"host": "ct1", **query})[1][-1]
    monkeypatch.setenv("SANDBOX_AI_TERMINAL_FILTER", "strict")  # (a choice every version knows: passed on)
    assert "export SANDBOX_AI_TERMINAL_FILTER=strict; " in w.terminal_command({"host": "ct1", "kind": "attach",
                                                                             "name": "web"})[1][-1]


def test_a_terminal_of_this_machine_passes_a_copy_on(tmp_path, monkeypatch):
    monkeypatch.delenv("SANDBOX_AI_TERMINAL_FILTER", raising=False)
    seen = tmp_path / "filter"
    ws = ScriptedSocket([])
    ws.receive = lambda: (time.sleep(0.1), (8, b""))[1] if seen.exists() else (time.sleep(0.1) or (9, b""))
    done = threading.Thread(target=w.bridge, args=(ws, ["sh", "-c", f"printenv SANDBOX_AI_TERMINAL_FILTER > {seen}; "
                                                                    "sleep 5"]), daemon=True)
    done.start()
    done.join(30)
    assert seen.read_text().strip() == "clipboard"


COPY_DRIVER = FAKE_DOM + r"""
(async () => {
  const written = [], said = [];
  Object.assign(context, { atob, TextDecoder, Uint8Array });
  context.navigator = { clipboard: { writeText: async (text) => { written.push(text); } } };
  vm.runInContext("say = (text) => globalThis.__said.push(text);", Object.assign(context, { __said: said }));
  const box = document.createElement("div");
  const entry = { box, term: { focus() {} } };
  context.__entry = entry;
  const b64 = (text) => Buffer.from(text, "utf8").toString("base64");
  const ask = (payload) => vm.runInContext(`terminalCopy(__entry, ${JSON.stringify(payload)})`, context);
  const result = {};
  ask("c;?");  // a read: never answered, nothing asked
  ask("c;not base64!");
  result.nothing = box.children.length;
  ask("c;" + b64("claude's selection ✓"));
  const bar = box.children[0];
  result.text = bar.textContent;
  result.buttons = bar.all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.focused = globalThis.focused && globalThis.focused.textContent;
  // Return at once (a key the human typed for the terminal: detail 0) does not copy; after a moment it does.
  globalThis.focused.fire("click", { detail: 0 });
  result.early = written.length;
  vm.runInContext("__now += 700", context);
  globalThis.focused.fire("click", { detail: 0 });
  await settle();
  result.written = [...written];
  result.gone = box.children.length;
  ask("c;" + b64("second"));
  box.children[0].all().find(n => n.textContent === "Ignore").fire("click", { detail: 1 });
  await settle();
  result.ignored = [written.length, box.children.length];
  ask("c;" + b64("third"));
  box.children[0].all().find(n => n.textContent === "Always for this tab").fire("click", { detail: 1 });
  await settle();
  ask("c;" + b64("fourth"));  // (always: no question)
  await settle();
  result.always = [...written];
  result.left = box.children.length;
  result.said = said;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_page_asks_in_one_row_and_copies_after_a_yes(tmp_path):
    out = run_driver(tmp_path, COPY_DRIVER, "copy")
    assert out["nothing"] == 0
    assert "20 characters" in out["text"] and "claude's selection ✓" in out["text"]
    assert out["buttons"] == ["Copy to the clipboard", "Always for this tab", "Ignore"]
    assert out["focused"] == "Copy to the clipboard"
    assert out["early"] == 0 and out["written"] == ["claude's selection ✓"] and out["gone"] == 0
    assert out["ignored"] == [1, 0]
    assert out["always"] == ["claude's selection ✓", "third", "fourth"] and out["left"] == 0
    assert "Copied 20 characters" in out["said"]


def test_the_page_registers_its_osc52_handler_with_xterm():
    text = (ROOT / "sandbox" / "web" / "app.js").read_text()
    assert "registerOscHandler(52, (data) => { terminalCopy(entry, data); return true; })" in text


PREVIEW_DRIVER = FAKE_DOM + r"""
(async () => {
  const written = [];
  Object.assign(context, { atob, TextDecoder, Uint8Array });
  context.navigator = { clipboard: { writeText: async (text) => { written.push(text); } } };
  vm.runInContext("say = () => {};", context);
  const box = document.createElement("div");
  context.__entry = { box, term: { focus() {} } };
  const b64 = (text) => Buffer.from(text, "utf8").toString("base64");
  const result = {};
  vm.runInContext(`terminalCopy(__entry, ${JSON.stringify("c;" + b64("ls -l\nrm -rf ~\x1b[31m\x07\x85x\u202Eevil\u200Bz"))})`, context);
  const bar = box.children[0];
  result.text = bar.all().find(n => n.tagName === "span").textContent;
  result.title = bar.attributes.title || bar.title;
  // a key typed at the bar 500 ms in: Return 300 ms later (800 ms after the question) does not copy yet
  vm.runInContext("__now += 500", context);
  bar.fire("keydown", { key: "a" });
  vm.runInContext("__now += 300", context);
  globalThis.focused.fire("click", { detail: 0 });
  await settle();
  result.early = written.length;
  vm.runInContext("__now += 400", context);
  globalThis.focused.fire("click", { detail: 0 });
  await settle();
  result.written = written.length;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@NODE
def test_the_copy_bar_shows_what_is_copied_and_a_key_typed_at_it_moves_the_choice_on(tmp_path):
    """The bar's preview showed line breaks as spaces and control characters raw (a hidden newline, an escape
    sequence, a bidi override turned text around): now as the app's preview - ⏎, ␛, control pictures, ⟨U+202E⟩ - and
    a key typed at the bar moves the moment Return may copy on (it was set once) (0.2.90 review M2)."""
    out = run_driver(tmp_path, PREVIEW_DRIVER, "preview")
    assert "ls -l⏎rm -rf ~␛[31m␇�x⟨U+202E⟩evil⟨U+200B⟩z" in out["text"], out["text"]
    assert "\n" not in out["text"] and "\x1b" not in out["text"] and "\u202e" not in out["text"]
    assert "\u202e" not in (out["title"] or "") and "\x1b" not in (out["title"] or "")
    assert out["early"] == 0 and out["written"] == 1, out
