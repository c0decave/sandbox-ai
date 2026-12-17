"""The app's English and German texts (i18n.TEXTS) are kept in data modules (sandbox_ai_app/texts/en_de_NN.py), the
added languages' in lang/LANGUAGE_app_NN.py: each at most 3000 lines, merged in order by texts.merge(), which refuses
a key that is in two parts (a Python dict literal keeps the last one silently). The same guard reads every part as
source, where a key written twice inside one part is no error of Python either."""
import ast
import collections
from pathlib import Path

import pytest

from sandbox_ai_app import i18n, texts

PACKAGE = Path(__file__).resolve().parents[1] / "sandbox_ai_app"


def keys_of(path):
    """The keys of the literal dict TEXTS of PATH, in order, repeats included."""
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) and node.targets[0].id == "TEXTS":
            return [key.value for key in node.value.keys]
    raise AssertionError(f"{path.name} has no literal TEXTS")


def part_files(prefix_dir, pattern):
    return sorted((PACKAGE / prefix_dir).glob(pattern))


GROUPS = [("texts", "en_de_[0-9][0-9].py"), ("lang", "pl_app_[0-9][0-9].py"), ("lang", "fi_app_[0-9][0-9].py")]


@pytest.mark.parametrize("folder,pattern", GROUPS)
def test_no_key_is_written_twice_in_the_parts_of_a_table(folder, pattern):
    files = part_files(folder, pattern)
    assert files
    seen = collections.defaultdict(list)
    for path in files:
        assert len(path.read_text(encoding="utf-8").splitlines()) <= 3000, path.name
        for key in keys_of(path):
            seen[key].append(path.name)
    twice = {key[:70]: names for key, names in seen.items() if len(names) > 1}
    assert twice == {}


def test_every_en_de_part_is_in_parts_in_order_and_the_texts_have_both_languages():
    assert list(texts.PARTS) == [path.stem for path in part_files("texts", "en_de_[0-9][0-9].py")]
    assert i18n.TEXTS and all({"en", "de"} <= set(entry) for entry in i18n.TEXTS.values())


def test_a_key_in_two_parts_is_refused_not_overwritten():
    one = {"A": {"en": "a", "de": "a1"}, "B": {"en": "b", "de": "b"}}
    two = {"C": {"en": "c", "de": "c"}, "A": {"en": "a", "de": "a2"}}
    with pytest.raises(ValueError, match="'A' is in first and in second"):
        texts.merge([("first", one), ("second", two)])
    assert texts.merge([("first", one), ("second", {"C": 1})]) == {**one, "C": 1}


def test_the_size_of_the_merge_is_the_sum_of_the_parts():
    import importlib
    parts = [importlib.import_module(f"sandbox_ai_app.texts.{name}").TEXTS for name in texts.PARTS]
    assert len(i18n.TEXTS) == sum(len(part) for part in parts)
    assert len((PACKAGE / "i18n.py").read_text().splitlines()) < 1000, "i18n.py is logic only; the texts are data modules"
