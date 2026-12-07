"""Review C: the Activity page's "credits used up" notice (creditsNotices in app.js): the provider's own words once,
and gone when a chat request went through again."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_web import FAKE_DOM  # noqa: E402

CREDITS = FAKE_DOM + r"""
context.__events = JSON.parse(process.argv[3]);
const out = {};
for (const name of Object.keys(context.__events)) out[name] = vm.runInContext("creditsNotices(__events[" + JSON.stringify(name) + "])", context);
console.log(JSON.stringify(out));
"""


def event(time, status, url="https://openrouter.ai/api/v1/chat/completions", method="POST", credits=None):
    details = {"url": url, "method": method, "status": status}
    if credits:
        details["llm_credits"] = credits
    return {"time": time, "kind": "network", "summary": "x", "details": details}


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_activity_notice_is_gone_once_a_chat_request_went_through_again(tmp_path):
    spent = {"provider": "openrouter", "status": 402, "text": "Insufficient credits"}
    down = event("2026-12-07T10:00:00Z", 402, credits=spent)
    ok = event("2026-12-07T11:00:00Z", 200)
    cases = {
        "cleared": [down, ok],
        "listing": [down, event("2026-12-07T11:00:00Z", 200, method="GET", url="https://openrouter.ai/api/v1/models")],
        "other host": [down, event("2026-12-07T11:00:00Z", 200, url="https://api.mistral.ai/v1/chat/completions")],
        "failed": [down, event("2026-12-07T11:00:00Z", 500)],
        "before": [ok, down],
        "once more": [down, ok, event("2026-12-07T12:00:00Z", 402, credits=spent)],
        "text": [down]}
    driver = tmp_path / "credits.js"
    driver.write_text(CREDITS)
    run = subprocess.run(["node", str(driver), str(ROOT / "sandbox/web/app.js"), json.dumps(cases)],
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    found = json.loads(run.stdout)
    assert found["cleared"] == []
    assert [len(found[name]) for name in ("listing", "other host", "failed", "before", "once more")] == [1] * 5
    assert "It says: Insufficient credits" in found["text"][0]
