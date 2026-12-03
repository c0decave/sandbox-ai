"""`python -I runcached.py SCRIPT ARGS...`: runs the script SCRIPT of this folder as __main__ with ARGS, as
`python -I SCRIPT ARGS...` would (the same interpreter, flags, environment, sys.argv, exit status) - from its cached
bytecode (__pycache__, written by install.sh's compileall or by the first run) instead of compiling the whole file
anew: Python compiles a script it is started with at every start, never caching it (mcp.py 0.13 s, runtime.py 0.45 s)
- what each connection of an MCP server (its watch) and the start of each server (its bridge) waited for. Where the
folder cannot be written and has no bytecode the script compiles as before. The shim is small on purpose."""
import sys


def run(argv):
    from importlib.util import module_from_spec, spec_from_file_location
    path = argv[0]
    script = module_from_spec(spec_from_file_location("__main__", path))
    sys.argv = [path, *argv[1:]]
    sys.modules["__main__"] = script
    script.__spec__.loader.exec_module(script)
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: runcached.py SCRIPT [ARGS...]", file=sys.stderr)
        sys.exit(2)
    sys.exit(run(sys.argv[1:]))
