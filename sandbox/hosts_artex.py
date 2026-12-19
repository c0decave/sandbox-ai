"""ARTEX's words in `sandbox-ai hosts run` (split from hosts.py, which is at its size limit): which of a start's own
words ask for ARTEX, its console port, --artex-tunnel, and a free local port for the console's tunnel. The standard
library only; hosts.py loads this file from beside it."""
import socket


def artex_tunnel_option(words):
    """(whether --artex-tunnel was given, the rest) of the words after `hosts run NAME`: --artex-tunnel among the
    leading options (before the start's own words)."""
    words, found, index = list(words), False, 0
    while index < len(words):
        word = words[index]
        if word == "--artex-tunnel":
            found = True
            del words[index]
        elif word == "--llm-tunnel":
            index += 2
        elif word.startswith("--llm-tunnel="):
            index += 1
        else:
            break
    return found, words


def artex_start(args):
    """A start of ARGS with --artex (its own words: never those after its own --, the agent's)."""
    own = args[:args.index("--")] if "--" in args else args
    return any(word in ("--artex", "-ax", "--preset=artex-pentest", "-ps=artex-pentest")
               or word in ("--preset", "-ps") and index + 1 < len(own) and own[index + 1] == "artex-pentest"
               for index, word in enumerate(own))


def artex_port_of(args):
    """--artex-port's value in a start's ARGS, or None."""
    own = args[:args.index("--")] if "--" in args else args
    for index, word in enumerate(own):
        if word in ("--artex-port", "-xp") and index + 1 < len(own) and own[index + 1].isdigit():
            return int(own[index + 1])
        if word.startswith("--artex-port=") and word.partition("=")[2].isdigit():
            return int(word.partition("=")[2])
    return None


def local_port_for(port):
    """PORT when this computer's 127.0.0.1:PORT is free, else a free one."""
    for wanted in (port, 0):
        probe = socket.socket()
        try:
            probe.bind(("127.0.0.1", wanted))
            return probe.getsockname()[1]
        except OSError:
            continue
        finally:
            probe.close()
    raise ValueError("no free port of 127.0.0.1 here")
