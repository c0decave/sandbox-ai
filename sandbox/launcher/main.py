"""The command line's entry as a process of its own: `python3 -I .../sandbox/launcher/main.py ARGS` runs sandbox/main.py
as __main__ in this process, as `python3 -I sandbox/main.py ARGS` does - with its arguments, exit status and signals -
but from its cached bytecode (__pycache__): a script Python runs itself is compiled anew every time, about 6 ms of
every sandbox-ai command (the app and the web interface run one every few seconds). The `sandbox-ai` script and the
pip entry point (cli.py) run this file where it is; a copy without it runs main.py itself."""
import os
import sys

try:  # (what importlib.util re-exports: its import is contextlib, functools, collections - 3 ms)
    from _frozen_importlib import module_from_spec
    from _frozen_importlib_external import spec_from_file_location
except ImportError:  # not CPython
    from importlib.util import module_from_spec, spec_from_file_location

TARGET = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "main.py")
spec = spec_from_file_location("__main__", TARGET)
entry = module_from_spec(spec)
sys.argv[0] = TARGET  # what main.py sees is what it saw as a script of its own
sys.modules["__main__"] = entry
spec.loader.exec_module(entry)
