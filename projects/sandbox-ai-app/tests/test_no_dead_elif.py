"""No if/elif chain of the app tests the same value twice (0.2.82's CI: the usage bars' merge added a second
`elif key == "monitor":` to MainWindow's page wiring above the old one, which was never reached any more - Go to
Terminals and Go to Sessions of the Monitor's runs were "Not available here"). Every module, every chain: a branch
`NAME == CONSTANT` after one with the same NAME and CONSTANT is dead code."""
import ast
import pathlib

PACKAGE = pathlib.Path(__file__).resolve().parent.parent / "sandbox_ai_app"


def compared(test):
    """(name, constant) of `name == "constant"` (also `name.attr == ...`), else None."""
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq) and \
            isinstance(test.comparators[0], ast.Constant) and isinstance(test.left, (ast.Name, ast.Attribute)):
        return ast.unparse(test.left), test.comparators[0].value
    return None


def dead_branches(source, filename="<source>"):
    found, inner = [], set()
    for node in ast.walk(ast.parse(source, filename)):
        if not isinstance(node, ast.If) or id(node) in inner:
            continue
        seen, branch = {}, node
        while isinstance(branch, ast.If):
            inner.add(id(branch))
            what = compared(branch.test)
            if what is not None:
                if what in seen:
                    found.append((filename, branch.lineno, f"{what[0]} == {what[1]!r}", seen[what]))
                seen.setdefault(what, branch.lineno)
            branch = branch.orelse[0] if len(branch.orelse) == 1 and isinstance(branch.orelse[0], ast.If) else None
    return found


def test_the_finder_finds_a_second_branch_of_the_same_value():
    assert dead_branches('if key == "a":\n    x = 1\nelif key == "b":\n    x = 2\nelif key == "a":\n    x = 3\n') == \
        [("<source>", 5, "key == 'a'", 1)]
    assert dead_branches('if key == "a":\n    pass\nif key == "a":\n    pass\n') == []  # (two chains)


def test_no_chain_of_the_app_has_a_branch_it_never_reaches():
    found = [hit for path in sorted(PACKAGE.rglob("*.py"))
             for hit in dead_branches(path.read_text(encoding="utf-8"), path.name)]
    assert not found, found
