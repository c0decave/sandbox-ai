"""The SSH proxy's image not built (or built from other files) refuses the start WITH its fix (direct-fix round
0.2.87, audit 3 G14): ssh_keys.image_fix - sandbox-ai build ssh - offered like every other image a start lacks, in
the start's fix plan too (late_fixes), not only "build it once: sandbox-ai build ssh" as text."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_image_fix_test", ROOT / f"sandbox/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


proxy = load("ssh_proxy")
L = SimpleNamespace(podman_command=lambda a, *args: ["podman", *args])
A = SimpleNamespace(ssh_proxy_members=[{"key": "lab", "record": {}}])


def answer(stdout, status=0):
    return lambda *args, **kw: SimpleNamespace(returncode=status, stdout=stdout, stderr="")


@pytest.mark.parametrize("run", [answer("", 125), answer("sha256:" + "a" * 64 + " ssh oldhash")],
                         ids=["not built", "other files"])
def test_the_refusal_carries_the_build_as_its_fix(run):
    with pytest.raises(ValueError) as caught:
        proxy.prepare(A, L, run)
    assert "sandbox-ai build ssh" in str(caught.value)
    fixes = caught.value.fixes
    assert [item["commands"] for item in fixes] == [[["sandbox-ai", "build", "ssh"]]]
    assert fixes[0]["verdict"] == "offered" and fixes[0]["id"] == "image:ssh" and fixes[0]["network"]
    assert proxy.ready_fixes(A, L, run) == fixes


def test_a_built_image_lacks_nothing():
    built = answer("sha256:" + "a" * 64 + " ssh " + proxy.sibling("ssh_keys").build_hash())
    assert proxy.ready_fixes(A, L, built) == []
    assert proxy.prepare(A, L, built) == "a" * 64


def test_the_start_plan_lists_it_with_the_services():
    launcher = (ROOT / "sandbox/launcher_09_manifests_presets_errors.py").read_text()
    body = launcher[launcher.index("def late_fixes("):launcher.index("def llm_fix(")]
    assert "load_ssh_proxy_module().ready_fixes(" in body
