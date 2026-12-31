"""Dead-end round R08 (0.2.90 gate): sandbox-ai's own refusals met from the app's pages B that said a command to
type - now a structured fix the app, the web UI and a terminal offer in place."""
import pytest

import test_browser_runtime as T
from test_browser_runtime import ALL_LIMITS, L, NS, bl, live  # noqa: F401 - the running session's fixture
from test_service_runtime import sl, svc  # noqa: F401 - service_live and its fixture


def test_removing_a_service_of_the_start_itself_offers_the_restart_without_it(svc):
    """Was: "the service cache is one of web's start: it ends with the start (to start without it: sandbox-ai resume
    web --restart --drop-option service=VALUE, its value as the start's options have it)" - code "refused", a command
    to complete by hand. Now code "restart" with the words: the app's restart question, a terminal's (restart_offered)."""
    svc.make(options=("--backend", "podman", "--service", "cache:image=redis,port=6379"),
             record={"services": [{"name": "cache", "ports": [6379], "container": "agent-session-web-service-cache"}]})
    with pytest.raises(bl.Refused, match="ends with the start") as caught:
        sl.remove("web", "cache", run=svc.podman)
    assert caught.value.code == "restart"
    assert caught.value.restart == ["resume", "web", "--restart", "--drop-option",
                                    "service=cache:image=redis,port=6379"]
    assert "VALUE" not in str(caught.value), "never a placeholder to fill in"
    assert not any(call[:1] == ["rm"] for call in svc.podman.calls)


def test_a_service_of_a_start_that_is_no_kept_session_says_it_ends_with_it(svc):
    svc.make(options=("--backend", "podman", "--service", "other:image=redis"),
             record={"services": [{"name": "cache", "ports": [6379], "container": "agent-session-web-service-cache"}]})
    with pytest.raises(bl.Refused, match="ends with the start") as caught:
        sl.remove("web", "cache", run=svc.podman)
    assert caught.value.code == "refused" and "VALUE" not in str(caught.value)
