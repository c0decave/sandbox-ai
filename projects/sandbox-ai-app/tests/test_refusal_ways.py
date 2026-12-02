"""The ways out of a launcher's refusal under the Board (user, 2026-11-27, in the app: "Der Launcher lehnt ab:
--allow-domain glama.ai with --dns or --nameserver ..." - "hm WAS ist das Problem?"): the launcher's dry run hands the
refusal's own fixes (sandbox/fixes.py) on its standard output; the Board shows one button per way to start that it can
apply (Start without real DNS, Open names their connection proves), the way that is yours to take (Release the hosts
one by one…) shows the field where you do it, and Start's "Not started" names the parts the refusal is about and
offers the same ways."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, board as B, prerequisites, widgets  # noqa: E402

from test_board_view import page  # noqa: E402,F401
from test_projects import env, make_window, project, window  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
OPTIONS = ["--allow-domain", "glama.ai", "--dns", "--address-by-name", "ask"]


@pytest.fixture
def refused(page, tmp_path):  # noqa: F811
    """The real launcher's dry run of a start with the domain, real DNS and address_by_name ask: its refusal."""
    plan, message = page.sai.dry_run("claude", ["--no-config", "--workspace", str(tmp_path), *OPTIONS])
    assert plan is None and isinstance(message, backend.Refusal), message
    return message


def board_with_them(page):  # noqa: F811
    network = page.board.first("network") or page.board.add("network")
    network.props["--allow-domain"] = ["glama.ai"]
    network.props["--dns"] = True
    proxy = page.board.first("proxy") or page.board.add("proxy")
    proxy.props["--address-by-name"] = "ask"
    return network, proxy


def checked(page, message):  # noqa: F811
    page.check_token = getattr(page, "check_token", 0)
    page.check_running, page.check_pending = True, False
    page.checking_state = page.board.state()
    page.checked(page.check_token, (None, message), None)  # (host_dry_run's answer)


def test_the_dry_run_hands_the_refusals_ways_out(refused):
    assert "cannot be combined with --dns while address_by_name is ask" in refused
    ways = {way["id"]: way for way in refused.fixes}
    assert ways["option:without-real-dns"]["options"] == {"add": [], "remove": ["--nameserver"], "flags": ["--dns"]}
    assert ways["option:address-by-name-verified"]["security"]
    assert ways["option:hosts-by-name"]["verdict"] == "manual"
    # An older launcher, or a refusal without fixes: the words alone, as before.
    assert backend.parse_dry_run(1, "", "agent-sandbox: no")[1].fixes == ()
    assert backend.parse_dry_run(1, "not json\n", "agent-sandbox: no")[1] == "agent-sandbox: no"


def test_each_way_is_a_button_and_the_first_takes_real_dns_off_the_board(page, qapp, refused, monkeypatch):  # noqa: F811
    network, _proxy = board_with_them(page)
    checked(page, refused)
    shown = [button.text() for button in page.way_buttons if not button.isHidden()]
    assert shown == ["Start without real DNS", "Open names their connection proves", "Release the hosts one by one…"]
    page.take_way(0)
    assert not page.board.first("network").props.get("--dns")
    assert page.board.first("network").props.get("--allow-domain") == ["glama.ai"]


def test_the_security_relevant_way_is_asked_first(page, qapp, refused, monkeypatch):  # noqa: F811
    board_with_them(page)
    checked(page, refused)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.take_way(1)
    assert page.board.first("proxy").props.get("--address-by-name") == "ask", "declined: nothing changes"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    checked(page, refused)
    page.take_way(1)
    agent, argv, _ = B.start_argv(page.sai, page.board)
    assert "verified" in " ".join(argv) and "ask" not in " ".join(argv).split("--address-by-name", 1)[1][:6]


def test_a_way_of_an_older_board_is_never_taken(page, qapp, refused, monkeypatch):  # noqa: F811
    board_with_them(page)
    checked(page, refused)
    page.change("an edit", lambda: page.board.add("limits"))
    page.take_way(0)
    assert page.board.first("network").props.get("--dns")


def test_not_started_names_the_parts_and_offers_the_ways(page, qapp, refused, monkeypatch):  # noqa: F811
    board_with_them(page)
    checked(page, refused)
    page.launcher_refusal = (str(refused).splitlines()[-1].replace("agent-sandbox: ", "", 1), page.board.state(),
                             page.host())
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "0")
    assert page.start_refused(False, None, recheck=False) is True
    title, text, _ = widgets.SHOWN[-1]
    assert title == "Not started" and "cannot be combined with --dns" in text
    assert "About: Network (--allow-host, --allow-domain, --dns, --nameserver), Connection proxy (--address-by-name)" \
        in text
    assert not page.board.first("network").props.get("--dns")


def test_a_way_changes_the_start_line_as_the_launcher_does():
    assert prerequisites.changed_options(["--dns", "--workspace", "/w", "--nameserver", "9.9.9.9"], [],
                                         ["--nameserver"], ["--dns"]) == ["--workspace", "/w"]
    way = {"id": "option:x", "verdict": "manual", "choice": "c", "why": "the hosts are yours: --allow-host api.x"}
    assert B.way_options(way) == ["--allow-host"]
    offered = {"id": "option:y", "verdict": "offered", "choice": "c", "options": {"add": ["--a"], "remove": []}}
    other = {"id": "option:z", "verdict": "manual", "choice": "d"}
    assert B.refusal_ways([offered, way, other]) == [offered, way]
    checked_plan = backend.checked_fix_plan(json.dumps({"fixes": [{**offered, "options": {
        "add": [], "remove": ["--nameserver"], "flags": ["--dns", "dns"]}}]}))
    assert checked_plan["fixes"][0]["options"] is None, "a flag must be an option"
