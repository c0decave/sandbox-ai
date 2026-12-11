"""The records of the supervisor (the process log, the MCP calls, the hooks) with redact_activity off (the default): the
values of the run's secrets and its canary tokens are masked in every form a command line or a call carries them -
plain, URL-encoded, JSON-escaped, hex, base64 (a Basic login's `user:SECRET` among them) - as the connection log
masks them (SecretGuard.forms_text; canary.forms). Review 2026-12-11 (final A): they were masked in their plain form
only (and an MCP call's in the JSON-escaped one), and the canary tokens not at all."""
import base64
import importlib.util
import json
from pathlib import Path
import sys
import urllib.parse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_redact_activity as tr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
rt = tr.rt
SECRET = "Sup3r" + "SecretValue-9x"           # (put together: no file of this repository holds a credential)
CANARY = tr.CANARY


def canary_module():
    spec = importlib.util.spec_from_file_location("canary_for_forms", ROOT / "sandbox" / "canary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def encoded(value):
    basic = base64.b64encode(f"deploy:{value}".encode()).decode()
    return {"plain": value, "basic": basic, "url": urllib.parse.quote(value + " &=/"), "json": json.dumps(value + '"\\')[1:-1],
            "hex": value.encode().hex(), "b64": base64.b64encode(value.encode()).decode()}


def test_the_forms_are_those_of_the_connection_log():
    canary = canary_module()
    for value in (SECRET, CANARY, "a/b+c==d%e 9876"):
        assert set(rt.secret_forms(value)) == set(canary.forms(value)) | {value}


def test_a_value_is_masked_in_every_form_by_the_supervisors_lists():
    values = rt.redaction_values([SECRET, "short", CANARY, 5])
    assert len(values) == len(set(values)) and [len(v) for v in values] == sorted((len(v) for v in values), reverse=True)
    # (longest first: a form never half hides another)
    assert SECRET in values and CANARY in values and "short" not in values
    for form in encoded(SECRET).values():
        masked = form
        for value in values:
            masked = masked.replace(value, "[redacted]")
        assert "[redacted]" in masked and len(masked.replace("[redacted]", "")) <= len(form) // 2, (form, masked)


@pytest.mark.parametrize("kind", ["basic", "url", "hex", "b64", "json"])
def test_the_process_log_masks_every_form_of_a_registered_secret_off(tmp_path, monkeypatch, kind):
    form = encoded(SECRET)[kind]
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path / "log")
    (tmp_path / "log").mkdir()
    proc = tmp_path / "proc"
    (proc / "7").mkdir(parents=True)
    (proc / "7" / "stat").write_text("7 (x) S 1 " + " ".join(["0"] * 17) + " 100 0 0")
    (proc / "7" / "cmdline").write_bytes(b"\0".join([b"curl", b"-H", f"X-Login: {form}".encode(), b"https://x.test/"]) + b"\0")
    rt.set_activity_redaction(False)

    class Stop:
        calls = 0

        def wait(self, interval):
            Stop.calls += 1
            return Stop.calls > 1
    rt.process_logger(Stop(), proc=proc, secret_values=rt.redaction_values([SECRET]))
    command = json.loads((tmp_path / "log/processes.jsonl").read_text().splitlines()[0])["command"]
    assert form not in " ".join(command) if isinstance(command, list) else form not in command


def test_the_canary_tokens_are_masked_in_the_process_log_off(tmp_path, monkeypatch):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path / "log")
    (tmp_path / "log").mkdir()
    proc = tmp_path / "proc"
    (proc / "7").mkdir(parents=True)
    (proc / "7" / "stat").write_text("7 (x) S 1 " + " ".join(["0"] * 17) + " 100 0 0")
    (proc / "7" / "cmdline").write_bytes(b"\0".join([b"curl", f"https://x.test/?k={CANARY}".encode()]) + b"\0")
    rt.set_activity_redaction(False)

    class Stop:
        calls = 0

        def wait(self, interval):
            Stop.calls += 1
            return Stop.calls > 1
    cfg = {"secret_names": [], "masked_values": [CANARY]}
    rt.process_logger(Stop(), proc=proc, secret_values=rt.masked_values(cfg, {}))
    assert CANARY not in (tmp_path / "log/processes.jsonl").read_text()


def test_the_supervisor_masks_the_start_secrets_and_the_canary_tokens_it_is_given():
    cfg = {"secret_names": ["API_PASSWORD", "UNSET"], "masked_values": [CANARY, 7, "tiny"]}
    values = rt.masked_values(cfg, {"API_PASSWORD": SECRET, "OTHER": "never-this-one-here"})
    assert SECRET in values and CANARY in values and base64.b64encode(SECRET.encode()[:18]).decode() in values and "never-this-one-here" not in values
    assert rt.masked_values({}, {}) == []


def test_an_mcp_call_log_masks_a_registered_secret_in_every_form_off():
    rt.set_activity_redaction(False)
    gate = rt.McpGateway({"server": "x"}, out=open("/dev/null", "w"), plain=True, values=rt.redaction_values([SECRET]))  # noqa: SIM115
    for form in encoded(SECRET).values():
        shown = gate.hidden(json.dumps({"header": f"Authorization: Basic {form}", "q": form}))
        assert form not in shown and SECRET not in shown


def test_a_secret_given_while_the_run_goes_on_is_masked_in_every_form_too():
    live = rt.LiveSecrets()
    holder = rt.RedactedValues(())
    live.hold(holder)
    live.add([SECRET])
    for form in (encoded(SECRET)["b64"], encoded(SECRET)["hex"], encoded(SECRET)["url"]):
        masked = form
        for value in holder.values:
            masked = masked.replace(value, "[redacted]")
        assert "[redacted]" in masked and len(masked.replace("[redacted]", "")) <= len(form) // 2


def test_the_start_hands_the_canary_tokens_to_the_supervisor(monkeypatch):
    launcher = tr.launcher
    monkeypatch.setattr(launcher, "canary_token_values", lambda a: [CANARY])
    a = launcher.parse_args(["claude"])
    source = Path(launcher.__file__).read_text()
    assert '"masked_values": canary_token_values(a)' in source
    assert launcher.canary_token_values(a) == [CANARY]


@pytest.mark.parametrize("patterns", [False, True])
@pytest.mark.parametrize("kind", ["basic", "url", "hex", "json"])
def test_the_timeline_masks_every_form_of_a_secret_and_of_a_canary_token_either_way(patterns, kind):
    activity = tr.activity
    for secret in (SECRET, CANARY):
        form = encoded(secret)[kind]
        event = activity.raw("tool", "curl", details={"command": f"curl https://x.test/?login={form}"})
        record = activity.finalize(event, "run-1", "box", "claude", activity.Redactor([SECRET, CANARY], patterns=patterns))
        shown = json.dumps(record)
        assert form not in shown and "[redacted]" in shown, (kind, patterns)
