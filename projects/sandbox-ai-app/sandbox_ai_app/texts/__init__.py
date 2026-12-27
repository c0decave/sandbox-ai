"""The app's English and German texts (i18n.TEXTS), kept in data modules of at most 3000 lines each:
texts/en_de_01.py, en_de_02.py ... each a literal dict TEXTS = {English key: {"en": ..., "de": ...}}.

i18n.py merges them in the order of PARTS. A key may be in one part only: merge() refuses a second one (a Python
dict literal would keep the last silently). tests/test_i18n_parts.py also reads every part as source, where a key
written twice inside one part is no error of Python either. New texts go into the part whose section they belong to
(or the last one, while it is under 3000 lines); a new part is added to PARTS.
"""
import importlib

PARTS = ('en_de_01', 'en_de_02', 'en_de_03', 'en_de_04', 'en_de_05', 'en_de_06', 'en_de_07', 'en_de_08', 'en_de_09', 'en_de_10', 'en_de_11', 'en_de_12', 'en_de_13', 'en_de_14', 'en_de_15', 'en_de_16')


def merge(parts):
    """One dict of PARTS ([(name, dict)]); ValueError naming the key and both parts for a key that is in two."""
    merged = {}
    owner = {}
    for name, table in parts:
        for key, value in table.items():
            if key in merged:
                raise ValueError(f"the key {key[:80]!r} is in {owner[key]} and in {name}: write it once")
            merged[key] = value
            owner[key] = name
    return merged


def load(package, names):
    """The merged TEXTS of the modules NAMES of PACKAGE ("sandbox_ai_app.texts", "sandbox_ai_app.lang")."""
    return merge([(name, importlib.import_module(f"{package}.{name}").TEXTS) for name in names])
