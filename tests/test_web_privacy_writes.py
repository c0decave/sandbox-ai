"""The web interface and privacy_writes (2026-11-27): the default of a host (every | publish; publish is asked first:
warnings of the agents' other writes are then only logged), a privacy warning allowed always listed and forgotten
under Remembered (privacy:RULE@HOST), and the pause of a start's writes lifted (POST .../net/NAME/resume-writes:
sandbox-ai net resume-writes NAME there, asked first; an older host is told it needs a newer sandbox-ai)."""
import test_web as tw
from test_web import logged_in  # noqa: F401  (a fixture)

w = tw.w


def test_privacy_writes_is_a_default_whose_publish_is_asked_first(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "privacy_writes", "value": "sometimes"})
    assert status == 400 and "privacy_writes is every or publish" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "privacy_writes", "value": "publish"})
    assert status == 400 and out.get("confirm") == "defaults-lower" and "only logged" in out["error"]
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "privacy_writes", "value": "publish",
                                                               "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "privacy_writes",
                                                                    "\"publish\""])
    status, out = logged_in("POST", "/api/hosts/ct1/defaults", {"key": "privacy_writes", "value": "every"})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["defaults", "set", "privacy_writes",
                                                                    "\"every\""])
    assert "privacy_writes" in w.DEFAULT_KEYS and w.PRIVACY_WRITES == ("every", "publish")


def test_the_pause_is_lifted_asked_first(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/net/web/resume-writes", {})
    assert status == 400 and out.get("confirm") == "net-resume-writes"
    status, out = logged_in("POST", "/api/hosts/ct1/net/web/resume-writes", {"confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["net", "resume-writes", "web"])


def test_a_privacy_warning_allowed_always_is_forgotten_by_its_entry(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/remembered/forget", {
        "project": "/home/u/web", "entry": "privacy:ticket@api.github.com", "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1] == ("ct1", ["approvals", "forget", "/home/u/web",
                                                                    "privacy:ticket@api.github.com"])
    status, out = logged_in("POST", "/api/hosts/ct1/remembered/forget", {
        "project": "/home/u/web", "entry": "privacy:ticket@*.github.com", "confirm": True})
    assert status == 400


def test_an_older_host_is_told_it_needs_a_newer_sandbox_ai():
    needed = [entry for entry in w.NEWER if entry[0] == (0, 2, 24)]
    assert needed and needed[0][2](["defaults", "set", "privacy_writes", "\"publish\""])
    assert needed[0][2](["net", "resume-writes", "web"]) and not needed[0][2](["net", "untaint", "web"])
