"""SIGINT given back to a test run that started with it ignored (a shell's `&`, a CI step): `timeout --signal=INT` then
ends the run with pytest's summary and the names of the tests that hung, and the tests' own children inherit a normal
Ctrl-C again. Loaded by both conftest files (and as a plugin: `-p sigint_restore`)."""
import signal
import threading

if threading.current_thread() is threading.main_thread() and signal.getsignal(signal.SIGINT) == signal.SIG_IGN:
    signal.signal(signal.SIGINT, signal.default_int_handler)
