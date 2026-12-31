"""Copy/move review round 2 (2026-12-29), C6/C7 on the web interface's To host… card: imported at the target but not
started there (its start failed, or the connection ended before it could be told whether it was kept) - a refusal the
page fixes: "Start it there" runs the same copy or move with --finish (started there, a move then stops it at its
host; nothing is sent again)."""
from test_web import FAKE_DOM, logged_in, run_driver, w  # noqa: F401
from test_web_session_transfer import NODE, PLAN, ran, two_hosts  # noqa: F401

FAILED = ("sandbox-ai session move: web was imported on ct2 as w2, but its start there failed (exit 1):\n"
          "  agent-sandbox: the pod could not be made\n"
          "  start it there and finish the move: sandbox-ai session move ct1:web ct2 --as w2 --finish\n")
UNTOLD = ("sandbox-ai session copy: the connection to ct2 ended (exit status 255) while the state was on its way, and "
          "ct2 does not answer now: whether it kept web cannot be told yet (an import keeps a session only complete, "
          "or nothing); on ct1 the session is as it was\n")


def test_imported_but_not_started_is_a_refusal_the_page_can_finish(two_hosts):
    two_hosts.runner.answers[("session", "move")] = (1, "", FAILED)
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "as": "w2", "move": True,
                                                                           "confirm": True})
    assert status == 502 and out["code"] == "imported-not-started", out
    assert out["params"] == {"host": "ct2", "name": "w2"}, out
    two_hosts.runner.answers[("session", "copy")] = (1, "", UNTOLD)
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "confirm": True})
    assert out["code"] == "imported-not-started" and out["params"] == {"host": "ct2", "name": "web"}, out


def test_finish_runs_the_same_move_with_finish_and_sends_nothing_again(two_hosts):
    two_hosts.runner.answers[("session", "move")] = (0, "sandbox-ai session move: web runs on ct2 as w2\n", "")
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer",
                            {"to": "ct2", "as": "w2", "move": True, "finish": True, "with_workspace": True,
                             "delete_source": True, "confirm": True})
    assert status == 200, out
    assert ran(two_hosts)[-1] == ("local", ["session", "move", "ct1:web", "ct2", "--as", "w2", "--finish",
                                            "--delete-source"]), ran(two_hosts)
    status, out = two_hosts("POST", "/api/hosts/ct1/starts/web/transfer", {"to": "ct2", "finish": True})
    assert status == 400 and out.get("code") == "confirm-needed", "asked first, as every copy or move"
