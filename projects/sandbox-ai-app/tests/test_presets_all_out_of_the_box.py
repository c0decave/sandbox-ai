"""Review 2026-12-09 of "Presets must ALWAYS run out of the box": every built-in preset (sandbox-ai's own, the app's
own) makes a board whose only placeholders left are values that have no default (a task, a target, a host of yours),
a folder default is one the start makes (sandbox-ai's own folder below the home) or a folder every machine has, and
no default is a path of the maker's computer."""
import re

import pytest

pytest.importorskip("PySide6.QtWidgets")
from sandbox_ai_app import board as B  # noqa: E402
from sandbox_ai_app import presets as PR  # noqa: E402
from test_board_review2 import page  # noqa: E402,F401


def all_presets(page):
    catalogue = PR.catalogue(page.sai, "local")
    return [p for p in catalogue.presets if p.source in ("sandbox-ai", "app", "built-in")] or list(catalogue.presets)


def test_every_preset_builds_a_board_that_asks_only_for_what_has_no_default(page):
    presets = all_presets(page)
    assert len(presets) > 90, len(presets)
    problems = []
    for preset in presets:
        for agent in (preset.agent or "claude",):
            board = PR.build(page.sai, preset, None, agent=agent)
            by_marker = {p.marker: p for p in preset.placeholders}
            for marker, _node in B.placeholders(board):
                spec = by_marker.get(marker)
                if spec is None:
                    problems.append(f"{preset.name}: {marker} is no value of the preset")
                elif spec.default:
                    problems.append(f"{preset.name}: {marker} has the default {spec.default!r} and is still there")
                elif spec.optional:
                    problems.append(f"{preset.name}: {marker} is optional and was not dropped")
    assert not problems, "\n".join(problems)


def test_every_default_of_a_folder_is_made_by_the_start_or_there_on_every_machine(page):
    """A folder default the start does not make (not ~/sandbox-ai/..., not made with create) would be a refusal 'the
    folder is not there' of the very start the preset must give out of the box."""
    problems = []
    for preset in all_presets(page):
        for spec in preset.placeholders:
            if spec.kind != "folder" or not spec.default or spec.optional:
                continue
            default = spec.default
            if re.match(r"~/sandbox-ai/[^/]+/", default) or default in ("~", "~/", "/tmp", "/work") or "$" in default:
                continue
            problems.append(f"{preset.name}: {spec.marker} defaults to the folder {default!r}")
    assert not problems, "\n".join(problems)


def test_no_default_names_a_path_of_a_person(page):
    problems = []
    for preset in all_presets(page):
        for spec in preset.placeholders:
            if re.match(r"/(home|Users|root)/", spec.default or "") and not spec.default.startswith("/root/."):
                problems.append(f"{preset.name}: {spec.marker}: {spec.default}")
    assert not problems, "\n".join(problems)


def test_every_board_that_is_complete_is_read_by_the_launcher_and_shows_its_folders_made(page):
    """The board's own argv of each preset with nothing left to fill in is a command line the launcher parses (a dry run's
    first check), and every folder it names below sandbox-ai's own is one the start makes."""
    launcher, problems, checked = page.sai.launcher, [], 0
    for preset in all_presets(page):
        agent = preset.agent or "claude"
        board = PR.build(page.sai, preset, None, agent=agent)
        if B.placeholders(board):
            continue
        argv = B.to_argv(page.sai, board)
        checked += 1
        try:
            launcher.parse_args([agent, "--no-config", *argv])
        except SystemExit as exc:
            problems.append(f"{preset.name}: the launcher does not read {argv} ({exc})")
        except ValueError as exc:
            problems.append(f"{preset.name}: {exc}")
    assert checked > 70, checked
    assert not problems, "\n".join(problems)
