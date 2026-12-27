"""Review 2026-12-21 r3 M1: a web page in a background tab is woken once a minute at most (Chrome's intensive
throttling), while the heartbeat counts for 15 s: the launcher's boxes came back for 45 s of every minute while the
page was open. The service keeps the web's heartbeat fresh for a while after a page last asked."""
import test_web as tw

w = tw.w


def test_the_heartbeat_holds_between_the_polls_of_a_throttled_page(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    approvals = w.module("approvals")
    monkeypatch.setattr(w, "WEB_WATCH", {"asked": None, "thread": None})
    monkeypatch.setattr(approvals, "WATCHER_REFRESH", 0.05)
    w.web_watched()
    asked = w.WEB_WATCH["asked"]
    assert approvals.watched()
    # a minute later, no page asked meanwhile: still watched (the service refreshed it)
    assert w.keep_web_watching(now=asked + 60) and approvals.watched()
    # long after the last page: it stops, and goes stale
    assert not w.keep_web_watching(now=asked + w.WEB_HOLD + 1)
    w.WEB_WATCH["asked"] = None
    w.WEB_WATCH["thread"].join(5)
    assert not w.WEB_WATCH["thread"].is_alive()
    approvals.end_heartbeat()
