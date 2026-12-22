"""Minimal stand-in for pyblish_lite, which needs Qt.

The Node Manager imports every plugin that it ships with, so this has to be importable
even when Pyblish isn't being used. Only used without Houdini (see tests/conftest.py).
"""


class settings(object):
    """Stand-in for pyblish_lite.settings."""

    WindowTitle = None
    WindowSize = None


def show():
    """Tests that launch the UI must patch it."""
    raise NotImplementedError("pyblish_lite.show must be patched.")
