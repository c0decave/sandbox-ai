"""The fakes of the pages for tests that call a row builder unbound.

ui.SandboxesPage.start_row is called with a fake in the tests that check one cell of one row: that needs no page, no
window and no list of starts. Every new self.<something> in start_row broke all of those tests at once, each with its
own copy of the fake (folder_of, the session folder of 0.2.83, was the latest). The fake lives here once, and
test_row_fakes.py fails as soon as start_row reads something it does not have."""
from types import SimpleNamespace


def sandboxes_page(**over):
    """A fake of ui.SandboxesPage for start_row: no host is stale, nobody asks, no current project, no session folder,
    no bridge. OVER replaces single attributes (sandboxes_page(stale=lambda i: 3.0))."""
    fake = {"stale": lambda i: None, "is_asking": lambda i: False, "mine": lambda i: False, "remote_seen": {},
            "remote_problems": {}, "ended_time": lambda i: "", "folder_of": lambda i: None, "bridges_box": None}
    fake.update(over)
    return SimpleNamespace(**fake)
