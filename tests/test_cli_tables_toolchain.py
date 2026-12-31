"""sandbox-ai toolchain as a human reads it (cli-tables review 2026-12-30, slice D): catalog and list as textout's grid
(the size right-aligned, "yes"/"NO" in their state's colour, the long notes wrapped), show a heading with its fields
aligned - before: the module's own ljust table and "  key: value" lines of every width."""
import pytest

from cli_render_helpers import coloured, plain, widest
from test_toolchains import catalog, data_home, entry, run_cli, signing_key  # noqa: F401


def env_of(tmp_path, data_home, colour, columns=100):  # noqa: F811
    (tmp_path / "runtime").mkdir(mode=0o700, exist_ok=True)
    return {"XDG_DATA_HOME": str(data_home), "XDG_STATE_HOME": str(tmp_path / "state"), "HOME": str(tmp_path),
            "XDG_RUNTIME_DIR": str(tmp_path / "runtime"), "COLUMNS": str(columns),
            **({"FORCE_COLOR": "1", "NO_COLOR": ""} if colour else {"NO_COLOR": "1", "FORCE_COLOR": ""})}


@pytest.mark.parametrize("colour", [False, True])
def test_catalog_list_and_show(tmp_path, data_home, colour):  # noqa: F811
    source = catalog(tmp_path, [entry(tmp_path)])
    env = env_of(tmp_path, data_home, colour)
    shown = run_cli("catalog", "--catalog", source, env=env).stdout
    lines = [plain(line) for line in shown.splitlines()]
    assert lines[0].startswith("the catalog is NOT signed by a trusted key")  # (its reason wrapped below it)
    head = next(index for index, line in enumerate(lines) if line.startswith("NAME"))
    assert lines[head].split() == ["NAME", "VERSION", "SIZE", "NEEDS", "IN", "STORE", "COMMANDS"]
    row = lines[head + 1]
    assert row.split()[:2] == ["go", "1.25.4"] and row.split()[-3:] == ["-", "go,", "gofmt"]
    assert row.index("100 B") == lines[head].index("SIZE") - 1  # right-aligned (textout.size_text, as everywhere)
    assert run_cli("add", "go", "--catalog", source, "--unsigned", env=env).returncode == 0
    listed = run_cli("list", env=env).stdout
    rows = [plain(line) for line in listed.splitlines()]
    assert rows[0].split() == ["NAME", "VERSION", "SIZE", "SIGNED", "USED", "BY", "COMMANDS"]
    assert rows[1].split()[:2] == ["go", "1.25.4"] and " NO " in rows[1]
    text = run_cli("show", "go", env=env).stdout
    fields = [plain(line) for line in text.splitlines()]
    assert fields[0] == "go 1.25.4 (x86_64)  Go" or fields[0].startswith("go 1.25.4 (")
    keyed = [line for line in fields if line.startswith("  ") and not line.startswith("   ")]
    starts = {line[2:].split("  ")[0].strip(): len(line) - len(line[2:].split("  ", 1)[1].lstrip()) for line in keyed
              if "  " in line[2:]}
    assert {"in the sandbox", "commands", "opens", "needs", "sha256", "signed by", "store"} <= set(starts)
    assert len(set(starts.values())) == 1, starts  # every value starts in one column
    assert any(line.startswith("  store") and line.endswith("data/sandbox-ai/toolchains/" + line.split("/")[-1])
               for line in fields)
    # (left out: the signature's reason and the store, paths that do not break)
    assert widest(lines[head:] + rows + [line for line in fields if not line.startswith("  store")]) <= 100
    if colour:
        assert coloured(shown, "31", "the catalog is NOT signed") and coloured(listed, "90", "NO")  # (STATES: no)
        assert coloured(text, "33", "nobody (added unsigned)")
    else:
        assert "\x1b" not in shown + listed + text
