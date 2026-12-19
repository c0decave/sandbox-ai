"""ARTEX's console in the web interface (review round 1 of 0.2.84, finding 20): the app showed a running start's ARTEX
console - its address, user and password - the web interface did not. Its Starts page has it now, behind the same
login: GET .../artex gives the address and user, never the password; the password only on request (POST
.../artex/password: the page's Show password), never in a refusal or a log line."""
import json
from pathlib import Path

import test_web as tw
from test_web import logged_in  # noqa: F401  (a fixture)

ROOT = Path(__file__).resolve().parents[1]
CONSOLE = {"run": "codex-1", "name": "web", "url": "http://127.0.0.1:8790", "user": "ARTEX",
           "password": "pw-0123456789abcdef", "container": "c", "data": "session",
           "volume": "sandbox-ai-svc-web_artex-0"}


def test_the_console_is_the_hosts_own_and_its_password_only_on_request(logged_in):
    logged_in.runner.answers[("artex", "console")] = (0, json.dumps(CONSOLE), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/artex")
    assert status == 200, out
    assert logged_in.runner.calls[-1] == ("ct1", ["artex", "console", "web", "--json"])
    assert out["console"]["url"] == "http://127.0.0.1:8790" and out["console"]["user"] == "ARTEX"
    assert out["console"]["volume"] == "sandbox-ai-svc-web_artex-0"
    assert "pw-0123456789abcdef" not in json.dumps(out), "never the password in the listing"
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/artex/password", {})
    assert status == 200 and out == {"password": "pw-0123456789abcdef"}


def test_no_console_says_the_hosts_words_and_never_the_answer(logged_in):
    said = "sandbox-ai artex: web: ARTEX is starting (its database, then its console); ask again in a moment"
    logged_in.runner.answers[("artex", "console")] = (1, "", said)
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/artex")
    assert status == 200 and out == {"console": None, "said": said}
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/artex/password", {})
    assert status == 404 and "starting" in out["error"]
    other = {**CONSOLE, "run": "codex-2", "password": "pw-other-0123456789"}
    logged_in.runner.answers[("artex", "console")] = (0, json.dumps([CONSOLE, other]), "")  # an older host's list
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/artex")
    assert status == 200 and out["console"] is None and "codex-1" in out["said"] and "codex-2" in out["said"]
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/artex/password", {})
    assert status == 404 and "pw-" not in json.dumps(out)
    status, out = logged_in("GET", "/api/hosts/ct1/starts/codex-2/artex")
    assert status == 200 and out["console"]["run"] == "codex-2", "an older host's list: the start's own entry"
    logged_in.runner.answers[("artex", "console")] = (1, json.dumps(CONSOLE), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/artex/password", {})
    assert status == 404 and "pw-" not in json.dumps(out)


def test_the_page_offers_it_for_a_running_start_with_artex_and_reveals_the_password_on_click():
    script = (ROOT / "sandbox/web/app.js").read_text()
    assert "/artex/password`" in script and "function artexCard(" in script
    card = script[script.index("function artexCard("):]
    card = card[:card.index("\n}\n")]
    assert 'api("POST", hostPath(`/starts/${encodeURIComponent(s.name)}/artex/password`' in card
    assert "Show password" in card and "Hide password" in card
    assert "console.log" not in card
    row = script[script.index("function startRow("):]
    assert "artexCard(main, s)" in row[:row.index("\n}\n")]


def test_r4_1_an_ended_artex_is_said_never_its_dead_console(logged_in):
    """Review round 4 of 0.2.84, finding 1: the page took an ARTEX that ended for a running one (its state dropped).
    sandbox-ai says it (exit status 1, the error first): the page shows those words; an older host's answer with
    "state": "ended" is said as an error too, never its address or password."""
    said = ("sandbox-ai artex: error: web: ARTEX ended (exit 69: its database, PostgreSQL, ended); its output: "
            "/logs/service-artex-codex-1.log; restart the session for a new ARTEX")
    logged_in.runner.answers[("artex", "console")] = (1, json.dumps({**CONSOLE, "state": "ended"}), said)
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/artex")
    assert status == 200 and out == {"console": None, "said": said}
    ended = {**CONSOLE, "state": "ended", "exit": 69, "log": "/logs/service-artex-codex-1.log"}
    logged_in.runner.answers[("artex", "console")] = (0, json.dumps(ended), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/artex")
    assert status == 200 and out["console"] is None, out
    assert out["said"].startswith("error: web: ARTEX ended (exit 69") and "/logs/service-artex-codex-1.log" in \
        out["said"] and "restart the session" in out["said"], out
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/artex/password", {})
    assert status == 404 and "pw-" not in json.dumps(out)


def test_r4_1_the_card_shows_an_error_of_the_host_as_an_error():
    script = (ROOT / "sandbox/web/app.js").read_text()
    card = script[script.index("function artexCard("):]
    card = card[:card.index("\n}\n")]
    assert '/\\berror:/.test(said) ? "notice error" : "notice warn"' in card, "an ended ARTEX: an error, not a warning"


def test_r4_7_for_this_machine_the_card_never_offers_a_tunnel_to_local():
    """Review round 4 of 0.2.84, finding 7: for the host "local" the card said "local's 127.0.0.1" and offered
    `hosts run local --artex-tunnel`, which hosts run refuses. This machine has its own text."""
    script = (ROOT / "sandbox/web/app.js").read_text()
    card = script[script.index("function artexCard("):]
    card = card[:card.index("\n}\n")]
    assert 's.host === "local"' in card or "s.host === 'local'" in card
    assert "The console is on 127.0.0.1 of the computer sandbox-ai's web interface runs on" in card
    texts = (ROOT / "sandbox/web/i18n.js").read_text()
    assert "\"The console is on 127.0.0.1 of the computer sandbox-ai's web interface runs on" in texts
    for lang in ("pl", "fi"):
        assert "The console is on 127.0.0.1 of the computer sandbox-ai's web interface runs on" in \
            (ROOT / f"sandbox/web/lang/{lang}.js").read_text(), lang
