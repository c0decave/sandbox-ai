"""scripts/release.py: CI before the tag. github-push puts the privacy-checked snapshot on GitHub's main only; the stage
ci waits for its ci.yml and pushes the tag (the same commit) only once that is green - the tag starts release.yml,
which publishes to PyPI by itself, so a red ci.yml never reaches PyPI. --ci-from-main completes a version PyPI
already has although its tag's ci.yml was red: a snapshot of local main onto GitHub's main (the tag stays), its ci.yml
green, the files those of the tag's release.yml. The fakes are tests/test_release_script.py's (nothing here reaches a
real server)."""
import json

from test_release_script import TAG, V, drive, git, output, ref, world  # noqa: F401  (world: the fixture)


def github_tag(w):
    return ref(w.github_repo(), f"refs/tags/{TAG}")


def github_main(w):
    return ref(w.github_repo(), "refs/heads/main")


def state(w):
    return json.loads((w.tmp / "state" / f"{V}.json").read_text())


def tag_pushes(w):
    return [detail for kind, detail in w.events if kind == "git-push" and "github.git" in detail
            and f"refs/tags/{TAG}" in detail]


def legacy_red_tag(w, capsys):
    """0.2.88's state: main and tag pushed at once (the old flow), ci.yml red, release.yml green, PyPI has it."""
    w.ci_outcome["ci.yml"] = "failure"
    w.failed_jobs = [("tests (part 2)", "FAILED tests/test_flaky.py::test_clock - AssertionError", "")]
    assert drive(w) == 1
    snapshot = github_main(w)
    git(w.main, "push", "-q", str(w.github_repo()), f"{snapshot}:refs/tags/{TAG}")
    w.workflow_runs("release.yml", {"head_sha": snapshot})  # (the tag's release.yml ran: green, PyPI has it)
    assert V in w.pypi
    w.failed_jobs = []
    capsys.readouterr()
    return snapshot


def merge_a_fix(w):
    (w.main / "fix.txt").write_text("the flaky test fixed\n")
    git(w.main, "add", "fix.txt")
    git(w.main, "commit", "-q", "-m", "Fix the flaky test")
    return ref(w.main, "refs/heads/main")


# --- the normal flow: ci.yml first ------------------------------------------------------------------------------------

def test_tag_waits_while_ci_yml_is_pending_and_follows_once_it_is_green(world, capsys):  # noqa: F811
    world.pending["ci.yml"] = 3
    assert drive(world) == 0, output(capsys)
    snapshot = github_tag(world)
    assert snapshot and snapshot == github_main(world)
    ci_polls = [(status, tag) for workflow, sha, status, tag in world.polls if workflow == "ci.yml" and sha == snapshot]
    assert [status for status, _ in ci_polls[:4]] == ["in_progress"] * 3 + ["completed"]
    assert all(tag == "" for status, tag in ci_polls if status == "in_progress"), ci_polls
    first_release = next(index for index, poll in enumerate(world.polls) if poll[0] == "release.yml" and poll[2])
    first_green = next(index for index, poll in enumerate(world.polls)
                       if poll[0] == "ci.yml" and poll[2] == "completed")
    assert first_green < first_release and world.polls[first_green][3] == ""
    assert len(tag_pushes(world)) == 1 and tag_pushes(world)[0].endswith(f"{snapshot}:refs/tags/{TAG}")
    assert state(world)["runs"]["ci.yml"] and state(world)["runs"]["release.yml"]


def test_red_ci_yml_keeps_the_tag_off_github_and_pypi_untouched(world, capsys):  # noqa: F811
    world.ci_outcome["ci.yml"] = "failure"
    world.failed_jobs = [("tests (part 1)", "FAILED tests/test_alpha.py::test_one - AssertionError", "")]
    assert drive(world) == 1
    text = output(capsys)
    assert "tests/test_alpha.py::test_one" in text and f"release.py {V} --retag" in text
    assert github_main(world) is not None and github_tag(world) is None
    assert not tag_pushes(world)
    assert V not in world.pypi
    assert not [poll for poll in world.polls if poll[0] == "release.yml" and poll[2]]
    assert "download" not in world.kinds()
    # a second run neither pushes the tag: ci.yml is still red
    assert drive(world) == 1
    assert github_tag(world) is None and V not in world.pypi


def test_a_run_stopped_between_the_main_push_and_the_tag_push_continues(world, capsys):  # noqa: F811
    world.interrupt_when = lambda kind, detail: kind == "git-push" and "github.git" in detail and "refs/tags" in detail
    assert drive(world) == 130
    snapshot = github_main(world)
    assert snapshot and github_tag(world) is None
    capsys.readouterr()
    assert drive(world) == 0, output(capsys)
    text = output(capsys)
    assert f"{'github-push':<15} skip" in text
    assert github_tag(world) == snapshot == github_main(world)
    assert world.kinds().count("privacy-check") == 1
    main_pushes = [d for k, d in world.events if k == "git-push" and "github.git" in d and "refs/heads/main" in d]
    assert len(main_pushes) == 1


def test_retag_without_a_github_tag_builds_a_new_main_snapshot(world, capsys):  # noqa: F811
    world.ci_outcome["ci.yml"] = "failure"
    assert drive(world) == 1
    old_snapshot = github_main(world)
    fixed = merge_a_fix(world)
    world.ci_outcome["ci.yml"] = "success"
    capsys.readouterr()
    assert drive(world, "--retag") == 0, output(capsys)
    new_snapshot = github_tag(world)
    assert new_snapshot and new_snapshot != old_snapshot and new_snapshot == github_main(world)
    assert git(world.github_repo(), "rev-list", "--parents", "-n1", new_snapshot).split()[1:] == [old_snapshot]
    assert git(world.github_repo(), "rev-parse", f"{new_snapshot}^{{tree}}") == git(world.main, "rev-parse",
                                                                                      f"{fixed}^{{tree}}")
    assert ref(world.main, f"refs/tags/{TAG}^{{commit}}") == fixed
    assert ref(world.tmp / "gitea.git", f"refs/tags/{TAG}^{{commit}}") == fixed
    assert len(tag_pushes(world)) == 1  # never the red snapshot
    assert V in world.pypi


# --- --ci-from-main ---------------------------------------------------------------------------------------------------

def test_ci_from_main_is_refused_when_pypi_lacks_the_version(world, capsys):  # noqa: F811
    assert drive(world, "--ci-from-main") == 2
    text = output(capsys)
    assert "PyPI" in text and "--retag" in text
    assert not [kind for kind in world.kinds() if kind.startswith(("git-", "bump"))]


def test_a_red_ci_yml_of_a_tag_on_pypi_names_ci_from_main(world, capsys):  # noqa: F811
    world.failed_jobs = [("tests (part 2)", "FAILED tests/test_flaky.py::test_clock - AssertionError", "")]
    legacy_red_tag(world, capsys)
    world.failed_jobs = [("tests (part 2)", "FAILED tests/test_flaky.py::test_clock - AssertionError", "")]
    assert drive(world) == 1
    text = output(capsys)
    assert "test_flaky.py::test_clock" in text and f"release.py {V} --ci-from-main" in text


def test_ci_from_main_completes_from_a_green_main_snapshot(world, capsys):  # noqa: F811
    tag_snapshot = legacy_red_tag(world, capsys)
    release_run = world.runs[("release.yml", tag_snapshot)]["id"]
    fixed = merge_a_fix(world)
    world.ci_outcome["ci.yml"] = "success"
    assert drive(world, "--ci-from-main") == 0, output(capsys)
    text = output(capsys)
    assert github_tag(world) == tag_snapshot  # the tag stays
    assert not tag_pushes(world)
    main = github_main(world)
    assert main != tag_snapshot
    assert git(world.github_repo(), "rev-list", "--parents", "-n1", main).split()[1:] == [tag_snapshot]
    assert git(world.github_repo(), "rev-parse", f"{main}^{{tree}}") == git(world.main, "rev-parse",
                                                                              f"{fixed}^{{tree}}")
    short = git(world.main, "rev-parse", "--short=9", fixed)
    assert git(world.github_repo(), "log", "-1", "--format=%s", main) == f"Main after {V} (snapshot of main {short})"
    assert world.privacy_saw[-1] == [main]
    assert "fix.txt" in text  # the files that differ from the tag's tree
    proof = state(world)["ci_proof"]
    assert proof == {"sha": main, "run": world.runs[("ci.yml", main)]["id"]}
    # the artifacts are release.yml's of the tag
    downloads = [call[1] for call in world.calls if call[0] == "run" and call[1][1:3] == ["run", "download"]]
    assert downloads and all(argv[3] == str(release_run) for argv in downloads)
    assert world.releases["github"][TAG]["draft"] is False and world.releases["gitea"][TAG]["draft"] is False
    # a later run with the flag accepts the proof and changes nothing; without it ci is not done
    before = list(world.events)
    assert drive(world, "--ci-from-main") == 0, output(capsys)
    assert f"{'ci':<15} skip" in output(capsys)
    assert not [k for k, _ in world.events[len(before):] if k.startswith(("git-", "upload", "publish", "download"))]
    assert drive(world, "--status", "--ci-from-main") == 0
    assert drive(world, "--status") == 1


def test_ci_from_main_pushes_nothing_when_github_main_has_the_tree(world, capsys):  # noqa: F811
    legacy_red_tag(world, capsys)
    merge_a_fix(world)
    world.ci_outcome["ci.yml"] = "success"
    world.fail["upload-github-draft"] = (1, "draft broke")
    assert drive(world, "--ci-from-main") == 1
    main = github_main(world)
    pushes = len([kind for kind in world.kinds() if kind == "git-push"])
    state_file = world.tmp / "state" / f"{V}.json"
    data = json.loads(state_file.read_text())
    del data["ci_proof"]  # (the proof lost: the stage ci runs again)
    state_file.write_text(json.dumps(data))
    capsys.readouterr()
    assert drive(world, "--ci-from-main") == 0, output(capsys)
    assert github_main(world) == main
    assert len([kind for kind in world.kinds() if kind == "git-push"]) == pushes
    assert state(world)["ci_proof"]["sha"] == main


def test_ci_from_main_with_red_main_ci_stops_with_the_failures(world, capsys):  # noqa: F811
    tag_snapshot = legacy_red_tag(world, capsys)
    merge_a_fix(world)
    world.failed_jobs = [("tests (part 4)", "FAILED tests/test_gamma.py::test_three - AssertionError", "")]
    assert drive(world, "--ci-from-main") == 1
    text = output(capsys)
    assert "tests (part 4)" in text and "tests/test_gamma.py::test_three" in text
    assert "--ci-from-main" in text
    assert github_tag(world) == tag_snapshot and github_main(world) != tag_snapshot
    assert "ci_proof" not in state(world)
    assert "download" not in world.kinds()


def test_ci_from_main_needs_a_green_release_yml_of_the_tag(world, capsys):  # noqa: F811
    tag_snapshot = legacy_red_tag(world, capsys)
    world.runs[("release.yml", tag_snapshot)].update(conclusion="failure", _conclusion="failure")
    merge_a_fix(world)
    assert drive(world, "--ci-from-main") == 2
    assert "release.yml" in output(capsys)
    assert github_main(world) == tag_snapshot


def test_ci_from_main_needs_main_to_contain_the_tag(world, capsys):  # noqa: F811
    legacy_red_tag(world, capsys)
    side = git(world.main, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "a commit main lacks")
    git(world.main, "tag", "-f", "-a", TAG, "-m", "elsewhere", side)
    assert drive(world, "--ci-from-main") == 2
    assert "contain" in output(capsys)


def test_ci_from_main_and_retag_exclude_each_other(world, capsys):  # noqa: F811
    try:
        code = drive(world, "--ci-from-main", "--retag")
    except SystemExit as exc:
        code = exc.code
    assert code == 2


def test_a_run_once_seen_is_followed_by_its_id_when_the_listing_leaves_it_out(world, capsys):  # noqa: F811
    """GitHub's listing by commit left a queued ci.yml out now and then (2026-12-27: "#246 queued", "not started",
    then "no run of ci.yml ... after 20 min"): a run once seen is asked for by its id, never "not started" again."""
    world.pending["ci.yml"] = 4
    world.hidden["ci.yml"] = 2
    assert drive(world) == 0, output(capsys)
    lines = [line for line in output(capsys).splitlines() if "ci: " in line]
    started = next(index for index, line in enumerate(lines) if "ci.yml #" in line)
    assert not any("ci.yml not started" in line for line in lines[started:]), lines
