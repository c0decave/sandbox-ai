"""sandbox-ai install --list and --plan as a human reads them (cli-tables review 2026-12-30): each kind a section with
a table under a header (ID, STATE in its colour, SIZE right-aligned, WHAT); the plan's groups and steps tables too -
before: hand-padded columns ("{id:<28}") that broke under a long id; --json as it was."""
import json

import pytest

from cli_render_helpers import coloured, plain, terminal, widest
from test_install_cmd import I, fake_run  # noqa: F401


@pytest.fixture(autouse=True)
def podman_here(monkeypatch):
    monkeypatch.setattr(I.shutil, "which", lambda name: "/usr/bin/podman" if name == "podman" else None)


@pytest.mark.parametrize("colour", [False, True])
def test_install_list_is_a_table_per_kind(monkeypatch, colour):
    terminal(monkeypatch, colour)
    lines = []
    assert I.main(["--list"], lines.append, run=fake_run) == 0
    text = "\n".join(lines)
    shown = [plain(line) for line in lines]
    assert "images" in shown and "toolchains" in shown, shown
    headers = [line.split() for line in shown if line.strip().startswith("ID ")]
    assert headers and all(header == ["ID", "STATE", "SIZE", "WHAT"] for header in headers), shown
    claude = next(line for line in shown if line.startswith("  image:claude"))
    assert " installed " in claude and "2.0 GB" in claude
    assert widest(lines) <= 100
    if colour:
        assert coloured(text, "32", "installed") and coloured(text, "36", "images")
    else:
        assert "\x1b" not in text
    lines.clear()
    assert I.main(["--list", "--json"], lines.append, run=fake_run) == 0 and "\x1b" not in "".join(lines)
    json.loads("\n".join(lines))


@pytest.mark.parametrize("colour", [False, True])
def test_install_plan_groups_and_steps_are_tables(monkeypatch, colour):
    terminal(monkeypatch, colour)
    rows = [{"id": "toolchain:a-toolchain-with-a-very-long-name-indeed@1.2.3", "kind": "toolchains", "title": "X",
             "download": 48_000_000, "disk": 248_000_000, "where": "toolchains", "estimate": False},
            {"id": "image:codex", "kind": "images", "title": "Codex", "download": 900_000_000, "disk": 2_000_000_000,
             "where": "podman", "estimate": True}]
    plan = I.plan_module()
    shown = plan.report(rows, [("toolchain:a-toolchain-with-a-very-long-name-indeed@1.2.3", ["toolchain"]),
                               ("image:codex", ["build", "codex"])], [("image:claude", "installed already")], {})
    lines = plan.lines(shown)
    text = [plain(line) for line in lines]
    assert text[0].startswith("sandbox-ai install: 2 to install")
    steps = [line for line in text if line.startswith("  toolchain:") or line.startswith("  image:codex")]
    assert len(steps) == 2 and steps[0].index("48.0 MB") + 7 == steps[1].index("about 900 MB") + 12, steps
    assert any(line.split() == ["ID", "DOWNLOAD", "DISK"] for line in text), text
    assert "  skipped image:claude: installed already" in text
    if not colour:
        assert "\x1b" not in "".join(lines)
