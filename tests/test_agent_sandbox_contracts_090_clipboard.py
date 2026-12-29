"""Contracts of the 0.2.90 clipboard hotfix: the tmux options given again at every attach."""
from test_agent_sandbox_contracts import rt, scenario  # noqa: F401


def test_tmux_options_again(scenario):
    if scenario == "happy":  # an appended array value: at a fixed index, so giving it again changes nothing
        assert rt.tmux_options_again(("set-option", "-sa", "terminal-features", ",*:clipboard"), first=7) == (
            "set-option", "-s", "terminal-features[7]", "*:clipboard")
    elif scenario == "sad":  # nothing to rewrite: everything else stays as it is
        assert rt.tmux_options_again(("set-option", "-s", "set-clipboard", "on", ";")) == (
            "set-option", "-s", "set-clipboard", "on", ";")
    else:  # two appends: one index each, in order; the shipped list keeps its length
        again = rt.tmux_options_again(("set-option", "-sa", "a", ",x", ";", "set-option", "-sa", "b", "y"), first=1)
        assert again == ("set-option", "-s", "a[1]", "x", ";", "set-option", "-s", "b[2]", "y")
        assert len(rt.TMUX_ATTACH_OPTIONS) == len(rt.TMUX_OPTIONS) and "-sa" not in rt.TMUX_ATTACH_OPTIONS
        assert rt.TMUX_ATTACH_OPTIONS[:3] == ("set-option", "-so", rt.TMUX_OPTIONS_MARK)  # (only a server unmarked)
