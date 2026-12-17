"""The source of sandbox_ai_app/backend.py for the tests that read it as text or as a tree.

backend.py is the module's head and a loader; its code is in the parts backend_NN_*.py, which run in its namespace
(BACKEND_PARTS in backend.py). SandboxAI is assembled from three mixins. The tests that look at "the class SandboxAI" or
"what backend defines" read them here as one: backend_tree() is the tree the single file had (the mixins' bodies in the
class SandboxAI, the parts' module-level code in order)."""
import ast
import inspect
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "sandbox_ai_app"
PART = re.compile(r"backend(_\d\d_.*)?(\.py)?")
MIXINS = ("SandboxAICore", "SandboxAIProjects", "SandboxAIFeatures")


# The other modules of the app that are a head and parts beside it (part_loader.py): the module's name.
SPLIT_MODULES = {"board_view": "BOARD_VIEW_PARTS", "widgets": "WIDGETS_PARTS",
                 "files_page": "FILES_PAGE_PARTS",
                 "board": "BOARD_PARTS", "pages": "PAGES_PARTS"}  # module -> its tuple of parts
SPLIT_PART = re.compile(r"(%s)_\d\d_.*(\.py)?" % "|".join(SPLIT_MODULES))


def is_part_file(name):
    """A part of a split module other than backend (board_view_01_frame.py, ...): code run in its head's namespace."""
    return bool(SPLIT_PART.fullmatch(name))


def head_of(name):
    """The file a source file's code belongs to: board_view_01_frame.py -> board_view.py; any other name as it is. For a
    test that keys a rule by file name (a part's code is its head's)."""
    match = SPLIT_PART.fullmatch(name)
    return f"{match.group(1)}.py" if match else name


def files_of(name):
    """The files of the code of NAME ("board_view.py"): the head, then its parts in order (one file for any other name)."""
    stem = name[:-3] if name.endswith(".py") else name
    parts = sorted(PACKAGE.glob(f"{stem}_[0-9][0-9]_*.py")) if stem in SPLIT_MODULES else []
    return [PACKAGE / f"{stem}.py", *parts]


def skipped_in_walks(name):
    """THE rule for a walk over the package's modules (pkgutil, glob): backend.py's parts and the parts of every other
    split module are no modules (nothing imports them), so such a walk skips them."""
    return is_backend_file(name) or is_part_file(name)


def is_backend_file(name):
    """backend.py or one of its parts (by file name, or module name without .py)."""
    return bool(PART.fullmatch(name))


def backend_files():
    """backend.py, then its parts in order."""
    return [PACKAGE / "backend.py", *sorted(PACKAGE.glob("backend_[0-9][0-9]_*.py"))]


def backend_text():
    return "".join(path.read_text() for path in backend_files())


def backend_tree():
    """One module tree of all the files: the three mixins' bodies are the body of the class SandboxAI."""
    body, mixins = [], []
    for path in backend_files():
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.ClassDef) and node.name in MIXINS:
                mixins.append(node)
            else:
                body.append(node)
    assembled = next(node for node in body if isinstance(node, ast.ClassDef) and node.name == "SandboxAI")
    assembled.body = [assembled.body[0]] + [item for mixin in mixins for item in mixin.body
                                            if not (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant))]
    return ast.Module(body=body, type_ignores=[])


def class_source(cls):
    """inspect.getsource(cls) for a class of the app. A class of a split module is run from a part, and inspect looks for
    it in the head (OSError): its text is read from the module's files, with the mixins it is made of (a class that has no
    base of its own, such as BoardPage's BoardFrame) - as the single file had it all in the class."""
    stem = cls.__module__.rpartition(".")[2]
    if stem not in SPLIT_MODULES:
        return inspect.getsource(cls)
    found = {}
    for path in files_of(stem):
        text = path.read_text()
        for node in ast.parse(text).body:
            if isinstance(node, ast.ClassDef):
                found[node.name] = (text, node)
    text, node = found[cls.__name__]
    pieces = [ast.get_source_segment(text, node)]
    for base in node.bases:
        if isinstance(base, ast.Name) and base.id in found and not found[base.id][1].bases:
            pieces.append(ast.get_source_segment(*found[base.id]))
    return "\n".join(pieces)


def mixin_owner(name):
    """The class of the head that a mixin of a split module is a base of (FilesPageFrameMixin -> FilesPage); any other
    name as it is. For a test that names the class a frame belongs to (a frame in a part has the mixin's name)."""
    for module in SPLIT_MODULES:
        for node in ast.parse((PACKAGE / f"{module}.py").read_text()).body:
            if isinstance(node, ast.ClassDef) and any(isinstance(base, ast.Name) and base.id == name for base in node.bases):
                return node.name
    return name
