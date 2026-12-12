"""macOS' file system folds case: in an install.sh installation the folder `packaging/` and the marker `PACKAGING`
of the packages (.pyz, AppImage, the app) are one name there. The marker is read as a file everywhere; a folder under
that name (what a Mac's `tree/PACKAGING` is) must read as "no marker", never break the installation's kind
(review of install, packaging, update and macOS, 2026-12-11)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_for_case_folding", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def installed_tree(tmp_path):
    tree = tmp_path / "data" / "sandbox-ai" / "versions" / "1.2.3"
    (tree / "sandbox").mkdir(parents=True)
    (tree / "install.sh").write_text("#!/bin/sh\n")
    return tree


def test_a_packaging_folder_is_no_package_marker(tmp_path):
    tree = installed_tree(tmp_path)
    (tree / "PACKAGING").mkdir()  # (on a Mac the bundle's packaging/ folder answers to this name)
    updates = load("updates")
    info = updates.installation(tree / "sandbox")
    assert info["kind"] == "user" and info["package"] is None, info


def test_the_other_readers_of_the_marker_agree(tmp_path, monkeypatch):
    tree = installed_tree(tmp_path)
    (tree / "PACKAGING").mkdir()
    main = load("main")
    monkeypatch.setattr(main, "here", lambda: tree / "sandbox", raising=False)
    assert main.packaging() is None
