"""Happy/sad/edge contracts of the launcher functions of performance round p1 of 0.2.92 (the start): whether a start
looks at its image being outdated (refresh_image), image_refresh.py as a start loads it (load_refresh_module), a new
session's question for ARTEX's volumes asked ahead (prefetch_new_key). The structural guards:
tests/test_perf_092_start_p1.py."""
import sys
import threading
import types

from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def test_refresh_image(scenario, monkeypatch):
    monkeypatch.delenv(s.AUTO_BUILD_OFF, raising=False)
    a = s.parse_args(["claude"])
    if scenario == "happy":  # the agent's own image
        assert s.refresh_image(a) == a.image == "localhost/claude-sandbox:latest"
    elif scenario == "sad":  # a dry run, another Podman, no automatic builds: not looked at
        a.dry_run = True
        assert s.refresh_image(a) is None
        a.dry_run, a.podman_url = False, "unix:///elsewhere.sock"
        assert s.refresh_image(a) is None
        a.podman_url = None
        monkeypatch.setenv(s.AUTO_BUILD_OFF, "1")
        assert s.refresh_image(a) is None
    else:  # an image not the agent's own, and none
        a.image = "docker.io/library/debian:12"
        assert s.refresh_image(a) is None
        a.image = None
        assert s.refresh_image(a) is None


def test_load_refresh_module(scenario, monkeypatch):
    alias = "sandbox_ai_images_for_image_refresh"
    monkeypatch.delitem(sys.modules, alias, raising=False)
    if scenario == "happy":  # its look ahead and its check; outside a run its images.py is its own
        refresh = s.load_refresh_module()
        assert callable(refresh.look_ahead) and callable(refresh.start_check) and alias not in sys.modules
    elif scenario == "sad":  # in a run: the run's images.py (services.py's), not a copy of its own
        images = types.ModuleType("images_of_the_run")
        monkeypatch.setattr(s, "RUN_MODULES", {})
        monkeypatch.setattr(s, "load_services_module", lambda: types.SimpleNamespace(images_module=lambda: images))
        s.load_refresh_module()
        assert sys.modules[alias] is images
    else:  # a copy of its own for each start: its state is read anew
        assert s.load_refresh_module() is not s.load_refresh_module()


def test_prefetch_new_key(scenario, monkeypatch):
    asked = threading.Event()
    monkeypatch.setattr(s, "load_sessions_module", lambda: types.SimpleNamespace(artex_volume_keys=asked.set))
    a = s.parse_args(["claude"])
    a.tmux = True  # (a detachable start, as resolve_tmux makes it on a terminal)
    if scenario == "happy":  # a new session of a launcher that runs as the program: asked now
        monkeypatch.setattr(s, "RUN_MODULES", {})
        assert s.prefetch_new_key(a) is True and asked.wait(10)
    elif scenario == "sad":  # called by a test or another program (its sessions.py is not the start's): nothing asked
        monkeypatch.setattr(s, "RUN_MODULES", None)
        assert s.prefetch_new_key(a) is False and not asked.is_set()
    else:  # --session NAME (its key resolved, maybe no new one), a dry run, --fix-plan, a start in the foreground
        monkeypatch.setattr(s, "RUN_MODULES", {})
        for change in ({"session": "named"}, {"dry_run": True}, {"fix_plan": True}, {"tmux": False}):
            b = s.parse_args(["claude"])
            b.tmux = True
            for key, value in change.items():
                setattr(b, key, value)
            assert s.prefetch_new_key(b) is False, change
        assert not asked.is_set()
