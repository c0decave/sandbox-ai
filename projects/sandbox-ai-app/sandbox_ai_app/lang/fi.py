"""Finnish (Suomi): the app's texts (i18n.TEXTS) - {English key: Finnish}.

Read only when the app is shown in Finnish (i18n.table). A key is the English text exactly as the code
gives it (an app key with its "context|"); a text not here yet is shown in English. Write each entry under
the marker of its chunk (scripts/i18n_chunks/fi/app-NN.json names it): one translator per chunk, no
merge conflicts. Check: python3 scripts/i18n_coverage.py --check (docs/design/i18n-languages.md).

The texts are in the files fi_app_01.py ... fi_app_04.py (each at most 3000 lines, each holding whole chunks under
their markers); this module is all of them in one TEXTS, read when the language is chosen. A key may be in one part
only (texts.merge refuses a second one).
"""

from ..texts import load

PARTS = tuple(f"fi_app_{n:02d}" for n in range(1, 5))
TEXTS = load(__package__, PARTS)
