"""Disk-full audit 2027-01-01 (the web page): a host's full disk is said once, as that, with its storage check
offered right there. `gc --json` that exits 1 on a full disk (its JSON printed, its words on stderr) was read as an
answer - "Cleaned up", "Applied 1 item(s)" while nothing went; a stop refused on a full disk said "needs something
that is not there yet" and offered `sandbox-ai gc` in a terminal."""
import json
from pathlib import Path

from test_web import logged_in, w  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
FULL_GC = "error: the disk is full - Podman cannot even write its lists: 6 pod(s) not removed\n  nothing here could be freed"


def test_gc_that_failed_on_a_full_disk_is_no_success(logged_in):
    logged_in.runner.answers[("gc", "--json")] = (1, json.dumps({"dry_run": False, "disk_full": {"still_full": True}}),
                                                  FULL_GC)
    logged_in.runner.answers[("gc",)] = (1, json.dumps({"dry_run": False}), FULL_GC)
    status, body = logged_in("POST", "/api/hosts/local/gc/apply", {"argv": ["gc"], "confirm": True})
    assert status == 507 and body["code"] == "disk-full", body
    assert body["error"].startswith("error: the disk is full") and body["params"]["host"] == "local"
    status, body = logged_in("POST", "/api/hosts/local/gc", {"confirm": True})
    assert status == 507 and body["code"] == "disk-full", body


def test_a_stop_refused_on_a_full_disk_is_the_disk_full_code_not_a_fix_to_type():
    said = ("q1: the disk is full - Podman cannot write its state, so its pod agent-x cannot be stopped (Error: "
            "no space left on device). Free space on the host\nWhat fixes it (copy these lines), then run it again:\n"
            "  sandbox-ai gc")
    code, params = w.failure_code(["stop", "q1"], 1, said, "ct1")
    assert code == "disk-full" and params["host"] == "ct1" and "What fixes it" not in params["said"]
    assert w.failure_code(["gc"], 1, "an image is in use by a container") is None


def test_the_page_offers_the_storage_check_and_stops_at_a_full_disk():
    text = (ROOT / "sandbox/web/app.js").read_text()
    assert "diskFullOffer(e)" in text and '"disk-full": N_(' in text
    apply = text[text.index('hostPath("/gc/apply", host)') - 600:text.index('hostPath("/gc/apply", host)') + 600]
    assert 'e.code === "disk-full"' in apply and "if (done) toast(\"success\"" in apply
    for language in ("de", "pl", "fi"):
        table = (ROOT / "sandbox" / "web" / ("i18n.js" if language == "de" else f"lang/{language}.js")).read_text()
        for words in ("The disk of {host} is full.", "Free space on {host}…"):
            assert f'"{words}"' in table, (language, words)


def test_login_and_actions_go_on_when_the_audit_log_and_users_json_cannot_be_written(monkeypatch):
    """On a full disk the web's audit log (and users.json's TOTP counter) could not be written: every login failed
    with a 500 - the storage check behind it out of reach. The login goes on; the code stays used once."""
    import errno
    from test_web import add_user, login, service
    secret = add_user()
    svc = service()

    def full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device", "/home/alice/.local/state/sandbox-ai/web/audit.jsonl")
    monkeypatch.setattr(w, "audit_write", full)
    monkeypatch.setattr(w, "save_users", full)
    status, headers, body = login(svc, secret)
    assert status == 200 and body.get("csrf"), body
    status, _, body = login(svc, secret)  # (the same code again: refused, though users.json kept no counter)
    assert status == 401, body
