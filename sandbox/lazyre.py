"""LazyRegex: re.compile(PATTERN, FLAGS) done at the pattern's first use instead of at import.

The host side modules (the launcher's helpers, the commands) hold about a hundred patterns at module level; compiling them
took 12 ms of every start and every command that loads them, and most processes use a few. This is runtime.py's LazyRegex
for the files that are loaded by path beside it (no package): each loads this one once per process (sys.modules
"sandbox_ai_lazyre"). Not for files that run alone in a sandbox (runtime.py, privacy.py ...): they carry their own.

Used as a compiled pattern is: match, search, fullmatch, sub, subn, split, findall, finditer, pattern, flags, groups and
groupindex; the first of them compiles it (re's own cache makes a second compile of the same text cheap) and puts the real
pattern's methods in this object, so that the next use costs what a compiled pattern's does. Not for a pattern that is handed
to re.sub(PATTERN, ...) or isinstance(..., re.Pattern): those take the real one (compiled()). A pattern that does not compile
fails at its first use, not at import (tests/test_performance_core_r2.py compiles every one).
"""
import re


class LazyRegex:
    _METHODS = ("match", "search", "fullmatch", "sub", "subn", "split", "findall", "finditer")

    def __init__(self, pattern, flags=0):
        self._source, self._flags = pattern, flags

    def compiled(self):
        """The real pattern (compiled now when it was not)."""
        found = self.__dict__.get("_real")
        if found is None:
            found = re.compile(self._source, self._flags)
            self.__dict__.update({name: getattr(found, name) for name in self._METHODS},
                                 pattern=found.pattern, flags=found.flags, groups=found.groups,
                                 groupindex=found.groupindex, _real=found)
        return found

    def __getattr__(self, name):
        if name.startswith("_") or name == "compiled":  # (a copy or a pickle looks for __deepcopy__ before __init__ ran)
            raise AttributeError(name)
        return getattr(self.compiled(), name)

    def __repr__(self):
        return f"LazyRegex({self._source!r}, {self._flags!r})"
