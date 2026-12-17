"""help_content.py was one module of 8041 lines (a tuple of 97 section() calls); since 0.2.83 its sections are data
modules help_sections_NN_*.py (each a tuple SECTIONS), merged by help_content.merge() in the order of
HELP_SECTION_PARTS - the way i18n.py merges texts/ (tests/test_i18n_parts.py). An id may be in one part only."""
import ast

import pytest

from backend_source import PACKAGE
from sandbox_ai_app import help_content, help_section

PARTS = sorted(PACKAGE.glob("help_sections_[0-9][0-9]_*.py"))


def test_the_parts_are_exactly_the_files_next_to_help_content_in_order():
    assert [path.stem for path in PARTS] == list(help_content.HELP_SECTION_PARTS)


def test_every_part_and_the_head_are_under_the_size_guard():
    for path in [PACKAGE / "help_content.py", PACKAGE / "help_section.py", *PARTS]:
        assert len(path.read_text().splitlines()) <= 3000, path.name


def test_a_part_is_data_only_a_tuple_of_sections_and_its_import():
    for path in PARTS:
        body = ast.parse(path.read_text()).body
        kinds = [type(node).__name__ for node in body]
        assert kinds == ["Expr", "ImportFrom", "ImportFrom", "Assign"], (path.name, kinds)
        assert body[3].targets[0].id == "SECTIONS" and isinstance(body[3].value, ast.Tuple)
        assert all(isinstance(item, ast.Call) and item.func.id == "section" for item in body[3].value.elts), path.name


def test_the_sections_are_those_of_the_parts_in_order_with_no_id_twice():
    import importlib
    own = [item for name in help_content.HELP_SECTION_PARTS
           for item in importlib.import_module(f"sandbox_ai_app.{name}").SECTIONS]
    ids = [item.id for item in own]
    assert len(ids) == len(set(ids)) == len(help_content.SECTIONS) == 97
    assert [item.id for item in help_content.SECTIONS] == ids
    assert help_content.BY_ID["page-launch"] is help_content.SECTIONS[0]
    assert help_content.SECTIONS[-1].id == "releases-update"


def test_merge_refuses_a_section_that_is_in_two_parts():
    one = help_section.section("x", "app", ("A", "A"), ("b", "b"))
    with pytest.raises(ValueError, match="'x' is in first and in second"):
        help_content.merge([("first", (one,)), ("second", (one,))])
    assert help_content.merge([("first", (one,))]) == (one,)


def test_section_and_section_class_stay_reachable_as_help_content_names():
    assert help_content.Section is help_section.Section and help_content.section is help_section.section
