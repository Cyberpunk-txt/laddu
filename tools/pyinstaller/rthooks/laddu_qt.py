"""Only the GUI and offline GUI check need PyInstaller's Qt bootstrap."""

import sys

if "--gui" in sys.argv[1:] or sys.argv[1:] == ["--check"]:
    import pyi_rth_pyside6  # noqa: F401
