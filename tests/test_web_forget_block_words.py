"""Review 2026-12-21 r5 I2 on the web: Forget of a "blocked always" entry says that a running sandbox keeps refusing
it until it ends (its blocked lists are read at its start), as the app says."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_forget_of_a_block_says_a_running_sandbox_keeps_refusing_it():
    script = (ROOT / "sandbox/web/app.js").read_text()
    start = script.index('verb === "blocked"')
    block = script[start:script.index("\n", script.index("? t(", start))]
    assert "a running one keeps refusing it until it ends" in block, block
