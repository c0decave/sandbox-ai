"""The faked launcher of the round-6 tests: SandboxAI._call answers per host with the real launcher's words and exit
statuses (locked: status 1; too old: argparse's usage with status 2 on a host, "unknown command" with status 2 here;
the "copy these lines" block; a canary's pause), records what was asked of which host, and a fix that ran - `secrets
unlock`, the update, `canaries resume` - makes that host answer well from then on."""
import json
import time

from sandbox_ai_app import backend, widgets

LOCKED = "sandbox-ai: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock\n"
OLD_HOST = ("usage: sandbox-ai [-h] command ...\nsandbox-ai: error: argument command: invalid choice: 'checkpoint' "
            "(choose from 'list', 'stop')\n")
OLD_HERE = "sandbox-ai: unknown command 'checkpoint'; see sandbox-ai --help\n"
REFUSED = "sandbox-ai: /dev/net/tun is not there"
BLOCK = REFUSED + "\nWhat fixes it (copy these lines), then run it again:\n  sudo modprobe tun\n"
WHAT = "credentials/aws opened by cat (pid 4711)"
CANARY = (f"sandbox-ai: web1 is paused by a canary (a planted credential was read or sent: {WHAT}): to resume it is "
          "your answer alone, never a flag's or a script's - asked on a terminal; or continue it first with: "
          "sandbox-ai canaries resume web1 (end it instead: sandbox-ai stop web1)\n")
# (round 7: the same refusal of a start that STOPPED with the canary's mark - "was paused", and what clears it)
CANARY_WAS = (f"sandbox-ai: web1 was paused by a canary (a planted credential was read or sent: {WHAT}): to start "
              "it again is your answer alone, never a flag's or a script's - asked on a terminal; or answer the "
              "canary first with: sandbox-ai canaries resume web1 (remove it instead: sandbox-ai delete web1)\n")
HOSTS = [{"name": "local", "kind": "local"}, {"name": "h1", "kind": "ssh", "ssh": "admin@192.0.2.10"}]


def where(args):
    """(host, words) of `sandbox-ai ARGS` of this machine."""
    if args[:2] == ("hosts", "run") and len(args) > 3:
        return args[2], tuple(args[4:] if args[3] == "--" else args[3:])
    if args[:2] == ("hosts", "update") and len(args) > 2:
        return args[2], ("update",)
    return "local", tuple(args)


def refusal(mode, host):
    return {"locked": (1, "", LOCKED), "too-old": (2, "", OLD_HERE if host == "local" else OLD_HOST),
            "block": (1, "", BLOCK), "canary": (1, "", CANARY), "canary-was": (1, "", CANARY_WAS)}[mode]


class Launcher:
    """SAI's commands faked: MODES {host: mode} ("ok" where not named); ANSWER(host, words) gives what a command
    that is not refused says (None: status 0 and "{}"); REFUSES(host, words): whether the mode's refusal meets it
    (default: every command but the fixes)."""

    def __init__(self, monkeypatch, sai, modes=None, answer=None, refuses=None):
        self.modes, self.asked, self.answer, self.refuses = dict(modes or {}), [], answer, refuses
        monkeypatch.setattr(sai, "host_entries", lambda: list(HOSTS), raising=False)
        monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_AT", {})
        monkeypatch.setattr(backend.SandboxAI, "UNLOCKED_RECENT", 0)
        launcher = self

        def fake(self_, *args, timeout=120, input=None, argv=None, limit=None):
            return launcher.call(*args)
        monkeypatch.setattr(type(sai), "_call", fake)

    def call(self, *args):
        host, words = where(tuple(str(arg) for arg in args))
        self.asked.append((host, words))
        mode = self.modes.get(host, "ok")
        if words[:2] == ("secrets", "unlock"):
            if mode == "locked":
                self.modes[host] = "ok"
            return 0, "", ""
        if words[:1] == ("update",):
            if mode == "too-old":
                self.modes[host] = "ok"
            return 0, json.dumps({"ok": True, "updated": True}), ""
        if words[:2] == ("canaries", "resume"):
            if mode in ("canary", "canary-was"):
                self.modes[host] = "ok"
            return 0, "", ""
        if mode != "ok" and (self.refuses is None or self.refuses(host, words)):
            return refusal(mode, host)
        said = self.answer(host, words) if self.answer is not None else None
        return said if said is not None else (0, "{}", "")

    def sent(self, *words, host=None):
        """What was asked that begins with WORDS (of HOST, else of any)."""
        return [(at, said) for at, said in self.asked if said[:len(words)] == words and host in (None, at)]


def wait(qapp, condition, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.005)
    qapp.processEvents()
    return bool(condition())


def settle(qapp, seconds=0.1):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)


def password(monkeypatch, word="primary-1"):
    """The primary password's question is answered with WORD (the real unlock runs with it)."""
    monkeypatch.setattr(widgets, "ask_password", lambda *args, **kw: word)


def fix_button(holder, *names):
    """The visible fix buttons in HOLDER (Unlock…, Update…, Run in a terminal…, a notice's own)."""
    from PySide6.QtWidgets import QPushButton
    names = names or ("unlock_button", "update_button", "update_offer_button", "own_fix_button", "ssh_fix_button")
    return [button for button in holder.findChildren(QPushButton)
            if button.objectName() in names and button.isVisibleTo(holder) and button.isEnabled()]


class Asks:
    """widgets.ask_first answered for the tests: every question recorded ((action, text)); the canary's own question
    (canary-resume) answered with CANARY, any other with yes."""

    def __init__(self, monkeypatch, *modules, canary=True):
        self.asked, self.canary = [], canary

        def ask_first(parent, action, title, text, accept, *more, **named):
            self.asked.append((action, str(text)))
            return self.canary if action == "canary-resume" else True
        monkeypatch.setattr(widgets, "ask_first", ask_first)
        for module in modules:
            if hasattr(module, "ask_first"):
                monkeypatch.setattr(module, "ask_first", ask_first)

    def of(self, action):
        return [text for asked, text in self.asked if asked == action]


def canary_listed(host, name="web1", run=None):
    """The start NAME on HOST was last listed as paused by a canary (canary_pause.note of its entry)."""
    from sandbox_ai_app import canary_pause
    canary_pause.note(backend.Instance("session", f"session:{name}", name, run=run or f"codex-{name}", session=name,
                                       agent="codex", state="paused", host=host,
                                       record={"kind": "session", "state": "paused", "paused_by": "canary",
                                               "canary": WHAT}))
