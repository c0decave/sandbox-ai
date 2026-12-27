import sys

# Never import from the current directory: the app is often started from a workspace, which the agent
# writes (a planted PySide6.py or sandbox_ai_app/ there would run with your rights).
from .startdir import prepare as _prepare  # noqa: E402

_prepare()  # (startdir.prepare: never the current folder on the import path; a gone one is no error)

from .main import main  # noqa: E402

sys.exit(main())
