"""The fake of the Sandboxes page covers what its row builder reads.

A test that calls ui.SandboxesPage.start_row unbound passes a fake for the page. A new self.<something> in start_row
made every such test fail with an AttributeError instead of saying what was missing; this one names it. What start_row
passes its self on to (SandboxesPage.helper(self, ...), a function of ui.py called with self) runs on the fake too: what
THAT reads on it is named as well. A method called as self.helper(...) is the fake's own stub (the fake has it, or the
first check says so): what the real one reads is not run, so it is not asked of the fake."""
import ast
import inspect
import textwrap

import page_stubs


def callee(func, owner, module):
    """The function a call's FUNC names where it is one of the class OWNER's (Class.method, type(self).method,
    self.__class__.method) or of MODULE (a name), else None."""
    if isinstance(func, ast.Name):
        return getattr(module, func.id, None) if inspect.isfunction(getattr(module, func.id, None)) else None
    if isinstance(func, ast.Attribute):
        base = func.value
        by_class = (isinstance(base, ast.Name) and base.id == owner.__name__) or (isinstance(base, ast.Attribute)
                                                                                 and base.attr == owner.__name__)
        by_type = (isinstance(base, ast.Call) and isinstance(base.func, ast.Name) and base.func.id == "type") or \
                  (isinstance(base, ast.Attribute) and base.attr == "__class__")
        found = getattr(owner, func.attr, None) if by_class or by_type else None
        return found if inspect.isfunction(found) else None
    return None


def self_names(function, owner, module, param=None, seen=None):
    """The names FUNCTION reads on its page (its first parameter, or PARAM): self.x and getattr(self, "x", ...), and
    what the functions it hands the page to read on it in turn (callee)."""
    seen = set() if seen is None else seen
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    param = param or next(a.arg for a in tree.body[0].args.args)
    if (function, param) in seen:
        return set()
    seen.add((function, param))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == param:
            names.add(node.attr)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr" \
                and node.args and isinstance(node.args[0], ast.Name) and node.args[0].id == param \
                and len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
            names.add(node.args[1].value)
        if isinstance(node, ast.Call):
            handed = [i for i, arg in enumerate(node.args) if isinstance(arg, ast.Name) and arg.id == param]
            target = callee(node.func, owner, module) if handed else None
            if target is not None:
                inner = [a.arg for a in ast.parse(textwrap.dedent(inspect.getsource(target))).body[0].args.args]
                for index in handed:
                    if index < len(inner):
                        names |= self_names(target, owner, module, inner[index], seen)
    return names


def test_the_fake_of_the_sandboxes_page_has_everything_its_row_reads():
    from sandbox_ai_app import ui
    missing = sorted(self_names(ui.SandboxesPage.start_row, ui.SandboxesPage, ui) - set(vars(page_stubs.sandboxes_page())))
    assert not missing, f"page_stubs.sandboxes_page() is missing what start_row reads: {missing}"


def test_what_a_helper_that_gets_the_page_reads_is_asked_of_the_fake_too():
    import types
    source = (
        "class Page:\n"
        "    def row(self, i):\n"
        "        a = self.direct\n"
        "        b = Page.helper(self, i)\n"
        "        c = type(self).other(self)\n"
        "        d = free(i, self)\n"
        "        e = self.stubbed(i)\n"
        "        return getattr(self, 'late', None)\n"
        "    def helper(self, i):\n"
        "        return self.in_helper + self.again(i)\n"
        "    def other(page):\n"
        "        return page.in_other\n"
        "    def stubbed(self, i):\n"
        "        return self.not_run\n"
        "    def again(self, i):\n"
        "        return Page.helper(self, i)\n"  # (a cycle ends)
        "def free(i, page):\n"
        "    return page.in_free\n")
    module = types.ModuleType("fake_ui")
    exec(compile(source, "fake_ui.py", "exec"), module.__dict__)  # noqa: S102 - a test's own source
    # (inspect.getsource needs a file: the functions are given their source here)
    import linecache
    linecache.cache["fake_ui.py"] = (len(source), None, source.splitlines(True), "fake_ui.py")
    for function in (module.Page.row, module.Page.helper, module.Page.other, module.Page.stubbed, module.Page.again, module.free):
        function.__code__ = function.__code__.replace(co_filename="fake_ui.py")
    assert self_names(module.Page.row, module.Page, module) == {
        "direct", "stubbed", "late", "in_helper", "again", "in_other", "in_free"}
    assert "not_run" not in self_names(module.Page.row, module.Page, module)


def test_the_fake_builds_a_row(qapp):
    from sandbox_ai_app import backend, ui
    start = backend.Instance("run", "run:web", "web", run="web", project="/w", agent="claude", backend="podman",
                             started="", state="running", proxy=True, record={})
    row = ui.SandboxesPage.start_row(page_stubs.sandboxes_page(), start)
    assert row["cells"][1] == "web" and row["cells"][6] == "running" and row["color"] == "ok"


def test_the_row_of_a_kept_session_with_a_folder_builds_its_tooltip_on_the_fake(qapp):
    """folder_of of the fake says none (a row of a run); a kept session's row reads it for the tooltip: the fake builds that
    row too."""
    from sandbox_ai_app import backend, ui
    session = backend.Instance("session", "session:s-1", "web", session="web", state="stopped", ident="s-1", record={})
    row = ui.SandboxesPage.start_row(page_stubs.sandboxes_page(folder_of=lambda i: "/s/sessions/s-1"), session)
    assert "/s/sessions/s-1" in (row["tip"] or "")
