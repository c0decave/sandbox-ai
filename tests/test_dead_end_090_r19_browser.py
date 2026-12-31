"""Dead-end round R19 of the 0.2.90 gate (displays): Tor Browser for a start without Tor while no Tor profile is kept
said "make a Tor profile (sandbox-ai vpn add anon --tor), then sandbox-ai resume web --restart ..." - two commands to
type. On a terminal the profile is made after a yes, and the restart behind it is the way on (its own question)."""
import pytest

from test_browser_runtime import L, bl, live, tor_profile  # noqa: F401  (live, tor_profile: fixtures)


def test_tor_browser_without_a_tor_profile_makes_one_after_the_question(live, tor_profile, monkeypatch):  # noqa: F811
    live.make()
    tor_profile.clear()
    made = []
    fixes = L.FIXES
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: (
        made.append(command), tor_profile.update({command[3]: {"name": command[3], "type": "tor", "tor": {}}}),
        (0, []))[-1])
    with pytest.raises(bl.Refused) as refused:
        live.start("torbrowser")
    assert made == [["sandbox-ai", "vpn", "add", "anon", "--tor"]]
    assert refused.value.code == "restart" and refused.value.restart[:5] == ["resume", "web", "--restart", "--vpn",
                                                                            "anon"]
    assert not live.podman.created()


def test_declined_or_without_a_terminal_the_refusal_names_the_profile_to_make(live, tor_profile,  # noqa: F811
                                                                              monkeypatch):
    live.make()
    tor_profile.clear()
    monkeypatch.setattr(L.FIXES, "on_terminal", lambda: True)
    monkeypatch.setattr(L.FIXES, "answer", lambda question, read=None: "n")
    with pytest.raises(bl.Refused, match=r"sandbox-ai vpn add anon --tor") as refused:
        live.start("torbrowser")
    assert refused.value.code == "refused"
