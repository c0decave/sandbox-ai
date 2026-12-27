"""The folders of the target host, listed for the page that asks where a session's folders go there (0.2.87, review
2: the web's card had fields only - a place on another machine had to be known by heart and typed). The host answers
`session import - --place --json` with {"list": PATH}: the sub-folders of PATH (of the nearest folder that exists,
for a place that is not made yet), names only, nothing made or changed; what the web asks of it is checked as data."""
import importlib.util
import io
import json
import os
from pathlib import Path

import pytest

SANDBOX = Path(__file__).resolve().parents[1] / "sandbox"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def folders():
    return load("transfer_folders")


def test_the_host_lists_the_folders_of_a_path_and_nothing_else(folders, tmp_path):
    for name in ("b", "A", "c d", ".hidden"):
        (tmp_path / "top" / name).mkdir(parents=True)
    (tmp_path / "top" / "file.txt").write_text("x")
    answer = folders.place({"folders": [], "list": str(tmp_path / "top")}, home=str(tmp_path))
    listing = answer["listing"]
    assert listing == {"path": str(tmp_path / "top"), "parent": str(tmp_path), "folders": [".hidden", "A", "b", "c d"],
                       "more": False, "problem": None}, listing
    assert sorted(os.listdir(tmp_path / "top")) == [".hidden", "A", "b", "c d", "file.txt"], "nothing was made"


def test_a_place_not_made_yet_lists_the_nearest_folder_that_exists_and_no_path_lists_home(folders, tmp_path):
    (tmp_path / "top" / "x").mkdir(parents=True)
    listing = folders.place({"list": str(tmp_path / "top" / "new" / "deeper")}, home=str(tmp_path))["listing"]
    assert listing["path"] == str(tmp_path / "top") and listing["folders"] == ["x"], listing
    listing = folders.place({"list": ""}, home=str(tmp_path))["listing"]
    assert listing["path"] == str(tmp_path) and listing["folders"] == ["top"], listing
    assert folders.place({"list": "/"}, home=str(tmp_path))["listing"]["parent"] is None
    assert "listing" not in folders.place({"folders": []}, home=str(tmp_path)), "only when it is asked for"


def test_a_folder_that_cannot_be_read_says_why_and_odd_names_are_data(folders, tmp_path, monkeypatch):
    (tmp_path / "top" / "ok").mkdir(parents=True)
    (tmp_path / "top" / "new\nline").mkdir()
    (tmp_path / "top" / "to-file").symlink_to("/etc/hostname")
    (tmp_path / "top" / "to-dir").symlink_to(tmp_path)
    listing = folders.place({"list": str(tmp_path / "top")}, home=str(tmp_path))["listing"]
    assert listing["folders"] == ["ok", "to-dir"], "a name with a line break cannot be a place (a_path); a link to a file is none"

    def refuse(path):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(folders.os, "scandir", refuse)
    listing = folders.place({"list": str(tmp_path / "top")}, home=str(tmp_path))["listing"]
    assert listing["folders"] == [] and "Permission denied" in listing["problem"], listing


def test_many_folders_are_cut_and_said_and_a_request_of_another_shape_is_refused(folders, tmp_path, monkeypatch):
    monkeypatch.setattr(folders, "LISTED", 3)
    for number in range(5):
        (tmp_path / f"d{number}").mkdir()
    listing = folders.place({"list": str(tmp_path)}, home=str(tmp_path))["listing"]
    assert listing["folders"] == ["d0", "d1", "d2"] and listing["more"] is True
    for bad in ("relative", "/a\nb", 7, ["/x"], "/" + "x" * 5000):
        with pytest.raises(ValueError):
            folders.place({"list": bad}, home=str(tmp_path))


def test_the_command_answers_the_listing_on_standard_output(folders, tmp_path):
    (tmp_path / "one").mkdir()
    said = []
    assert folders.run_place(said.append, io.StringIO(json.dumps({"list": str(tmp_path)}))) == 0
    assert json.loads(said[0])["listing"]["folders"] == ["one"]


def test_what_a_host_answers_is_read_as_data(folders):
    read = folders.listing_of
    good = {"listing": {"path": "/home/u", "parent": "/home", "folders": ["a", "b"], "more": False, "problem": None}}
    assert read(good) == good["listing"]
    assert read({"listing": {"path": "/home/u", "parent": "rel", "folders": ["a", 7, "x/y", "..", "", "n\x1b[31m", "ok"],
                             "more": 1, "problem": "no\x1b[0m"}}) == {
        "path": "/home/u", "parent": None, "folders": ["a", "ok"], "more": True, "problem": "no?[0m"}
    for bad in (None, [], {}, {"listing": []}, {"listing": {"path": "rel", "folders": []}},
                {"listing": {"path": "/x", "folders": "abc"}}):
        assert read(bad) is None, bad
    many = {"listing": {"path": "/x", "folders": [f"d{n}" for n in range(5000)]}}
    assert len(read(many)["folders"]) == folders.LISTED and read(many)["more"] is True
