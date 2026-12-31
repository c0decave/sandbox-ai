"""Dead-end round R14 in the app: a preset folder sandboxes can write is the human's choice - asked, then added with
--writable on the host chosen (it was refused after the app's own question, the way on only on the command line)."""
import os

import pytest

from sandbox_ai_app import backend

needs_sai = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                               reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

REFUSAL = ("sandbox-ai presets: /srv/p/team cannot hold presets: it lies in /srv/p, a folder sandboxes could write in "
           "an earlier run (an agent must not write what it is started with); to read presets from it all the same: "
           "sandbox-ai presets dirs add --writable /srv/p/team\n")


@pytest.fixture
def qt(qapp, tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    from sandbox_ai_app import widgets
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    return backend.SandboxAI()


@needs_sai
@pytest.mark.parametrize("host", ["local", "ct1"])
def test_a_preset_folder_sandboxes_can_write_is_asked_and_added_with_writable(qt, monkeypatch, host):
    from sandbox_ai_app import settings
    sai = qt
    monkeypatch.setattr(settings, "background", lambda job, **k: k["done"](job(), None))
    dirs = settings.PresetDirs(sai)
    monkeypatch.setattr(dirs, "host", lambda: host)
    monkeypatch.setattr(dirs, "refresh", lambda: None)
    sent = []

    def command(action, path, writable=False):
        sent.append((action, path, writable))
        return (0, "preset directory /srv/p/team added\n", "") if writable else (1, "", REFUSAL)
    monkeypatch.setattr(sai, "preset_dir_command", command)
    monkeypatch.setattr(sai, "host_preset_dir_command", lambda name, *a, **k: command(*a, **k))
    asked, warned = [], []
    monkeypatch.setattr(settings, "ask_first", lambda parent, action, *a, **k: asked.append(action) or True)
    monkeypatch.setattr(settings, "warn", lambda *a, **k: warned.append(a))
    monkeypatch.setattr(settings, "short_notice", lambda *a, **k: None)
    dirs.run("add", "/srv/p/team")
    assert asked == ["preset-dir-writable"] and not warned
    assert sent == [("add", "/srv/p/team", False), ("add", "/srv/p/team", True)]
    assert backend.needs_confirm("preset-dir-writable", None), "asked first: it is the human's choice"
    # Any other refusal is shown as it was, nothing asked.
    asked.clear()
    monkeypatch.setattr(sai, "preset_dir_command", lambda *a, **k: (1, "", "sandbox-ai presets: /x: not a directory"))
    monkeypatch.setattr(sai, "host_preset_dir_command", lambda *a, **k: (1, "", "sandbox-ai presets: /x: not a directory"))
    dirs.run("add", "/x")
    assert not asked and warned and "not a directory" in warned[-1][2]


def test_the_backend_passes_writable_only_to_an_add():
    sai = backend.SandboxAI()
    called = []
    sai.call = lambda *args, timeout=None: called.append(args) or (0, "", "")
    sai.host_run = lambda host, *args, timeout=None: called.append((host, *args)) or (0, "", "")
    sai.preset_dir_command("add", "/srv/p", True)
    sai.preset_dir_command("remove", "/srv/p", True)
    sai.host_preset_dir_command("ct1", "add", "/srv/p", True)
    assert called == [("presets", "dirs", "add", "--writable", "--", "/srv/p"), ("presets", "dirs", "remove", "--", "/srv/p"),
                      ("ct1", "presets", "dirs", "add", "--writable", "--", "/srv/p")]


def test_a_toolchain_kept_for_the_restart_with_podman_restarts_with_podman(qapp, monkeypatch):
    """toolchain attach into a Bubblewrap sandbox this host cannot run it in: kept, its refusal's restart words name
    --backend podman - the app's Restart passes them on (it restarted with the same backend, refused again)."""
    import json
    from sandbox_ai_app import ui_sessions_live as U
    said = ("sandbox-ai toolchain: claude-1 runs with Bubblewrap: odd 1 needs libz.so.9 ... --toolchain odd is kept "
            "in the session's options: its next start has it - restart it now with: sandbox-ai resume claude-5 "
            "--restart --backend podman\n")
    answer = json.dumps({"ok": False, "refused": said, "code": "restart",
                         "restart": ["resume", "claude-5", "--restart", "--backend", "podman"]})
    restarted = []

    class Page:
        sai = None

        def restart_agent(self, host, start, title, options=()):
            restarted.append((host, start, tuple(options)))

        def update_buttons(self):
            pass
    monkeypatch.setattr(U, "ask_first", lambda *a, **k: True)
    U.SessionLiveMixin.toolchain_attached(Page(), "local", "claude-1", "odd", "Toolchain", (1, answer + "\n", said),
                                          None)
    assert restarted == [("local", "claude-5", ("--backend", "podman"))]
