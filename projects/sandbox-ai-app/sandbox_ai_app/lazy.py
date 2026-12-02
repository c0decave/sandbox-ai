"""Names of other modules that load when they are first used, not when the importing module loads.

`from .images_page import ImagesPage` costs the import of that page's module (and what it imports) at the app's
start, though the page is only made after the first paint. `lazy(globals(), "ImagesPage", ".images_page")` leaves a
stand-in under the same name in the module's namespace: it is the class (call it, ask its attributes, `isinstance`),
imports the module on first use and puts the real class in the namespace then - so later uses pay nothing. A name
that something else set meanwhile (a test's patch: monkeypatch.setattr(ui, "ImagesPage", ...)) is never overwritten.
`lazy_module(globals(), "PR", ".presets")` does the same for `from . import presets as PR` (the stand-in answers
every attribute of the module).

Never for a name used as a base class, a decorator, a default argument or any other module-level code: those need
the real object when the module loads.
"""
from __future__ import annotations

import importlib

_OWN = ("_Lazy__space", "_Lazy__name", "_Lazy__module", "_Lazy__attr", "_Lazy__package", "_Lazy__real")


class _Lazy:
    """The stand-in: forwards everything to the real object, which it imports on the first use."""

    def __init__(self, space, name, module, attr, package):
        object.__setattr__(self, "_Lazy__space", space)
        object.__setattr__(self, "_Lazy__name", name)
        object.__setattr__(self, "_Lazy__module", module)
        object.__setattr__(self, "_Lazy__attr", attr)
        object.__setattr__(self, "_Lazy__package", package)
        object.__setattr__(self, "_Lazy__real", None)

    def _resolve(self):
        real = object.__getattribute__(self, "_Lazy__real")
        if real is not None:
            return real
        module = importlib.import_module(self.__module, self.__package)
        attr = self.__attr
        real = module if attr is None else getattr(module, attr)
        object.__setattr__(self, "_Lazy__real", real)
        space = self.__space
        if space.get(self.__name) is self:  # not when it was replaced meanwhile (a test's patch)
            space[self.__name] = real
        return real

    def __getattribute__(self, name):
        if name in _OWN or name == "_resolve":
            return object.__getattribute__(self, name)
        return getattr(object.__getattribute__(self, "_resolve")(), name)

    def __setattr__(self, name, value):
        setattr(self._resolve(), name, value)

    def __delattr__(self, name):
        delattr(self._resolve(), name)

    def __call__(self, *args, **kwargs):
        return self._resolve()(*args, **kwargs)

    def __instancecheck__(self, instance):
        return isinstance(instance, self._resolve())

    def __subclasscheck__(self, subclass):
        return issubclass(subclass, self._resolve())

    def __mro_entries__(self, bases):  # (class X(stand_in): the real class)
        return (self._resolve(),)

    def __repr__(self):
        real = object.__getattribute__(self, "_Lazy__real")
        return f"<lazy {self.__module}{'' if self.__attr is None else '.' + self.__attr}" \
               f"{'' if real is None else ' (loaded)'}>"


def lazy(space, name, module, attr=None):
    """In SPACE (a module's globals()): NAME is MODULE's ATTR (default NAME), imported on first use. MODULE is relative
    to the package of SPACE ('.images_page')."""
    space[name] = _Lazy(space, name, module, attr or name, space.get("__package__"))


def lazy_module(space, name, module):
    """In SPACE: NAME is the module MODULE (relative to the package of SPACE), imported on first use."""
    space[name] = _Lazy(space, name, module, None, space.get("__package__"))
